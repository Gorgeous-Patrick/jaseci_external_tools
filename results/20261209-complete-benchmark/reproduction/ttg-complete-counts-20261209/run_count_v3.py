"""Run a matched Off/Base count-only stage with the accepted Dec 7 lifecycle."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXEC = ROOT / 'reproduction/ttg-cost-model-accuracy-20261203/execution'
COMPLETE = ROOT / 'reproduction/ttg-complete-experiment-20261207'
sys.path[:0] = [str(EXEC), str(HERE), str(COMPLETE)]

# FormalServer imports `run.Server` under that exact canonical name. Bind the
# accepted execution helper first so this resolves to its Server implementation.
import importlib.util
_run_spec = importlib.util.spec_from_file_location('run', EXEC / 'run.py')
if _run_spec is None or _run_spec.loader is None:
    raise ImportError('Cannot bind the accepted execution Server module')
_run_module = importlib.util.module_from_spec(_run_spec)
sys.modules['run'] = _run_module
_run_spec.loader.exec_module(_run_module)

import registry
from controller_receipt import make_receipt
from remote import RemoteOwned
# ``formal_server`` imports ``run.Server``. Keep this canonical module pinned to
# the accepted execution runner above; never let the sibling count runner be
# imported as ``run`` through COMPLETE/HERE path ordering.
from run import admin, checked, free_port, ref, write
from formal_server import FormalServer
from archive_counts_v2 import preserve as preserve_cell
from release_cell import release as release_cell

_modes_spec = importlib.util.spec_from_file_location('ttg_count_modes', COMPLETE / 'modes.py')
if _modes_spec is None or _modes_spec.loader is None:
    raise ImportError('Cannot bind the accepted Off/Base config helper')
_modes_module = importlib.util.module_from_spec(_modes_spec)
_modes_spec.loader.exec_module(_modes_module)
mode_settings = _modes_module.mode_settings
_proofs_spec = importlib.util.spec_from_file_location(
    'ttg_count_member_proofs', HERE / 'member_proofs.py')
if _proofs_spec is None or _proofs_spec.loader is None:
    raise ImportError('Cannot bind the hash-checked count member proof mapper')
_proofs_module = importlib.util.module_from_spec(_proofs_spec)
sys.modules[_proofs_spec.name] = _proofs_module
_proofs_spec.loader.exec_module(_proofs_module)
_analyze_spec = importlib.util.spec_from_file_location(
    'ttg_count_analyze', HERE / 'analyze.py')
if _analyze_spec is None or _analyze_spec.loader is None:
    raise ImportError('Cannot bind the exact count analyzer source')
_analyze_module = importlib.util.module_from_spec(_analyze_spec)
sys.modules[_analyze_spec.name] = _analyze_module
_analyze_spec.loader.exec_module(_analyze_module)
_intra_path = ROOT / 'reproduction/ttg-complete-report-20261207/infer_intra_dynamic.py'
_intra_spec = importlib.util.spec_from_file_location('ttg_count_strict_intra', _intra_path)
if _intra_spec is None or _intra_spec.loader is None:
    raise ImportError('Cannot bind the strict intraprocedural count postprocessor')
_intra_module = importlib.util.module_from_spec(_intra_spec)
_intra_spec.loader.exec_module(_intra_module)


def tree_bytes(path):
    path = Path(path)
    if not path.exists():
        return 0
    total = 0
    for child in path.rglob('*'):
        try:
            if not child.is_symlink() and child.is_file():
                total += child.stat().st_size
        except FileNotFoundError:
            continue
    return total


def require_capacity(plan, root):
    limits = plan['resources']
    snapshot_dir = Path(plan['source_freeze']['path']).parent
    plan_metadata_dir = Path(plan['plan_metadata_dir'])
    used = tree_bytes(root) + tree_bytes(snapshot_dir) + tree_bytes(plan_metadata_dir)
    base = Path(plan['staging_base']).resolve()
    if base != Path('/run/user') / str(os.getuid()) or Path(root).resolve().parent != base:
        raise RuntimeError('Count staging root is outside the exact current-user tmpfs')
    tmp_free = shutil.disk_usage(base).free
    available = int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines()
                         if line.startswith('MemAvailable:'))) * 1024
    if used > limits['tmpfs_file_cap']:
        raise RuntimeError('Count total tmpfs file cap exceeded')
    remaining = limits['tmpfs_file_cap'] - used
    if tmp_free < remaining + limits['tmpfs_free_headroom']:
        raise RuntimeError('Count tmpfs headroom exhausted')
    if available < remaining + limits['process_rss_reserve'] + limits['helper_rss_reserve'] + limits['memavailable_headroom']:
        raise RuntimeError('Count MemAvailable reserve exhausted')
    workspace_free = shutil.disk_usage(ROOT).free
    if workspace_free <= limits['disk_floor'] + limits['source_proof_workspace_cap']:
        raise RuntimeError('Count workspace disk floor/source-proof reserve exhausted')
    if tree_bytes(HERE) > limits['source_proof_workspace_cap']:
        raise RuntimeError('Count source/proof workspace cap exceeded')
    if tree_bytes(root / 'cache') > limits['cache_cap']:
        raise RuntimeError('Count compiler/runtime cache cap exceeded')
    sample = plan.get('_active_sample')
    if sample and tree_bytes(sample) > limits['per_cell_raw_cap']:
        raise RuntimeError('Count active-cell raw cap exceeded')
    active_path = Path(sample).resolve() if sample else None
    retained = 0
    for cell_dir in root.glob('formal-cell-*'):
        if not cell_dir.is_dir() or cell_dir.resolve() == active_path:
            continue
        retained += tree_bytes(cell_dir)
        retained += tree_bytes(root / (cell_dir.name + '-archive'))
    if retained > limits['retained_status_maps_cap']:
        raise RuntimeError('Count retained summary/map cap exceeded')
    misc = tree_bytes(root / 'private') + tree_bytes(root / 'tmp')
    misc += sum(path.stat().st_size for path in root.iterdir()
                if path.is_file() and not path.is_symlink())
    misc += sum(tree_bytes(path) for path in root.glob('formal-fixture-count-*') if path.is_dir())
    misc += sum(tree_bytes(path) for path in root.glob('formal-provision-count-*') if path.is_dir())
    if misc > limits['misc_private_proof_cap']:
        raise RuntimeError('Count misc/private/fixture proof cap exceeded')
    for archive in Path(root).glob('formal-cell-*-archive/*.tar.xz'):
        try:
            if archive.stat().st_size > limits['per_cell_archive_cap']:
                raise RuntimeError('Count local archive cap exceeded')
        except FileNotFoundError:
            pass
    return dict(tmpfs_used_including_snapshot=used, tmpfs_free=tmp_free,
                MemAvailable=available, remaining_file_allowance=remaining)


class CapacityGuard:
    def __init__(self, plan, children):
        self.plan, self.children = plan, children
        self.error = None
        self.active_sample = None
        self.done = threading.Event()
        self.deadline = time.monotonic() + plan['declared']['native_deadline_seconds']

    def check(self):
        if self.error:
            raise RuntimeError(self.error)
        if time.monotonic() >= self.deadline:
            raise TimeoutError('Declared count-stage deadline')
        plan = dict(self.plan, _active_sample=self.active_sample)
        require_capacity(plan, Path(self.plan['RAM_root']))

    def watch(self):
        while not self.done.wait(2):
            try:
                self.check()
            except BaseException as error:
                self.error = f'{type(error).__name__}: {error}'
                for child in list(self.children):
                    if child.poll() is None:
                        child.terminate()
                return

    def require_ok(self):
        self.check()


def private_write(path, text):
    path = Path(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())


def login(client, auth, register=False):
    if register:
        client.post('/user/register', dict(
            identities=[dict(type='username', value=auth['username'])],
            credential=dict(type='password', password=auth['password'])))
    result = client.post('/user/login', dict(
        identity=dict(type='username', value=auth['username']),
        credential=dict(type='password', password=auth['password'])))
    client.token = result.get('data', result)['token']


def activate(app, configs, mode):
    path = Path(app) / 'jac.toml'
    if path.is_symlink():
        if path.resolve() not in {Path(value).resolve() for value in configs.values()}:
            raise RuntimeError('Refusing an unowned Jac config symlink')
        path.unlink()
    elif path.exists():
        raise RuntimeError('Refusing to replace a non-symlink Jac config')
    path.symlink_to(configs[mode])


def make_configs(root, app_index, case_id, modes):
    result = {}
    private_dir = Path(root) / 'private'
    jwt_secret = secrets.token_hex(32)
    for mode in modes:
        path = private_dir / f'config-{app_index}-{mode}.toml'
        settings = mode_settings(mode)
        text = ['[project]', 'name = "ttg-complete-counts-20261207"',
                'entry-point = "server.jac"', '[run]']
        text.extend(f'{key} = {json.dumps(value)}' for key, value in settings.items())
        text.extend(['[serve]', 'profile = false', '[scale.jwt]',
                     f'secret = {json.dumps(jwt_secret)}',
                     'algorithm = "HS256"', 'exp_delta_days = 1'])
        private_write(path, '\n'.join(text) + '\n')
        result[mode] = path
    return result


def _successful(value, label):
    if value is False or isinstance(value, dict) and value.get('passed') is False:
        raise AssertionError(f'{label} failed')


def _catalog_source_refs(prepared, app, entry_path):
    """Bind entry plus prepared Jac files proven against adapter source SHAs.

    The compiler catalog is rooted at server.jac, but an imported Jac impl can
    own the actual walker/read coordinate. Include another prepared file only
    when its bytes and basename match one explicit adapter source reference.
    """
    raw_app, raw_entry = Path(app), Path(entry_path)
    if raw_entry.is_symlink():
        raise ValueError('Catalog entry source cannot be a symlink')
    app = raw_app.resolve(strict=True)
    entry = raw_entry.resolve(strict=True)
    if entry.parent != app or entry.name != 'server.jac':
        raise ValueError('Catalog entry must be the exact prepared server.jac')
    result = [registry.source_ref(entry)]
    declared = prepared.fixture_metadata.get('sources', [])
    if type(declared) is not list:
        raise ValueError('Prepared adapter source references are malformed')
    declared_by_name = {}
    for item in declared:
        if (type(item) is dict and type(item.get('path')) is str
                and type(item.get('sha256')) is str):
            declared_by_name.setdefault(Path(item['path']).name, []).append(item)
    for path in sorted(app.rglob('*.jac')):
        if path.is_symlink():
            continue
        if path.resolve(strict=True) == entry:
            continue
        actual = registry.source_ref(path)
        matches = [item for item in declared_by_name.get(path.name, [])
                   if item['sha256'] == actual['sha256']]
        if len(matches) > 1:
            raise ValueError(f'A prepared Jac file has ambiguous source provenance: {path.name}')
        if len(matches) == 1:
            result.append(actual)
    return result


def _compile_catalog(plan, prepared, app, sample):
    path = Path(sample) / 'compiled-catalog.json'
    walkers = {operation['walker'] for operation in prepared.operations}
    walkers.update(prepared.fixture_metadata.get('catalog_helper_walkers', []))
    if not walkers:
        raise ValueError('Prepared app has no declared business or helper walkers')
    argv = list(plan['launch_argv']) + [str(checked(plan['catalog_source'])),
        '--source', str(Path(app) / 'server.jac'), '--output', str(path)]
    for walker in sorted(walkers):
        argv.extend(['--walker', walker])
    with (Path(sample) / 'catalog.log').open('x') as stream:
        completed = subprocess.run(argv, cwd=app,
            env=dict(os.environ, **plan['environment']),
            stdout=stream, stderr=subprocess.STDOUT, timeout=600)
    if completed.returncode != 0:
        raise RuntimeError('Actual Jac catalog compiler failed; preserving its log')
    catalog = json.loads(path.read_text())
    if catalog.get('passed') is not True:
        raise ValueError('Compiler catalog has no success receipt')
    rows = {row['walker'] for row in catalog.get('walkers', [])}
    if not walkers <= rows:
        raise ValueError('Actual operation/helper walker missing from compiled catalog')
    source_ref = registry.source_ref(Path(app) / 'server.jac')
    source_refs = _catalog_source_refs(prepared, app, Path(app) / 'server.jac')
    catalog = _proofs_module.bind_catalog_source(catalog, source_ref, source_refs)
    write(path, catalog)
    return path, catalog, walkers


def _map_member_proofs(raw_path, catalog, catalog_path, source_path, workflow_id,
                       sample):
    """Run the frozen source/member/read-site mapper after HTTP has stopped."""
    raw = json.loads(Path(raw_path).read_text())
    events = [row for row in raw.get('events', [])
              if row.get('workflow_id') == workflow_id]
    snapshots = [row['snapshot'] for row in events
                 if row.get('kind') == 'sql_block_snapshot'
                 and row.get('snapshot_status') == 'captured'
                 and isinstance(row.get('snapshot'), dict)]
    accesses = [row for row in events if row.get('kind') == 'native_access']
    source_ref = registry.source_ref(source_path)
    catalog_ref = ref(catalog_path)
    try:
        mapped = _proofs_module.build_member_proofs(
            catalog, snapshots, accesses, source_ref=source_ref,
            catalog_ref=catalog_ref)
        result = dict(schema='ttg-count-member-proofs-result-v1',
            workflow_id=workflow_id, passed=True, **mapped)
    except Exception as error:
        # Preserve a precise mapping failure separately from the valid count
        # capture. This can never be promoted to a bound inter-group claim.
        result = dict(schema='ttg-count-member-proofs-result-v1',
            workflow_id=workflow_id, passed=False, member_proofs=[],
            member_map_complete=False, matched_read_sites=0,
            runtime_template_count=None, catalog_block_count=None,
            source_ref=source_ref, catalog_ref=catalog_ref,
            mapping_error=f'{type(error).__name__}: {error}')
    path = Path(sample) / 'member-proofs.json'
    write(path, result)
    return result, ref(path), len(accesses)


def _workflow_operations(prepared, workflow):
    operations = []
    for ordinal, source in enumerate(prepared.operations):
        operation_id = f"{prepared.case['case_id']}::op-{ordinal:02d}"
        operations.append((operation_id, source))
    if [item[0] for item in operations] != workflow['expected_operation_ids']:
        raise ValueError('Prepared operation order changed after workflow identity was bound')
    return operations


def _cell(plan_path, plan, cell, prepared, context, database, configs,
          catalog_path, remote, route, route_path, children, guard, remote_initial):
    cell_id, case_id, mode = cell['cell_id'], cell['case_id'], cell['policy_mode']
    root = Path(plan['RAM_root'])
    app = Path(prepared.source_dir)
    sample = root / cell_id
    sample.mkdir(mode=0o700)
    guard.active_sample = sample
    shutil.copyfile(catalog_path, sample / 'compiled-catalog.json')
    # Every suite returns Prepared, but only the historical current-app adapter
    # writes this optional file itself. Bind the public metadata of the actual
    # prepared object uniformly, without requiring an adapter-specific sidecar.
    write(sample / 'accuracy-prepared.json', prepared.public_metadata())
    write(sample / 'public-run-settings.json', mode_settings(mode))
    workflow_id = f"{case_id}::{mode}::count-only-0"
    server = FormalServer(sample, plan, prepared, database, remote, route, children)
    operation_receipts, correctness = [], {}
    workflow = None
    try:
        guard.require_ok()
        write(root / 'active.json', dict(cell=cell, status='started', passed=False,
                                        sample=str(sample)))
        write(root / 'activity.json', dict(owner=route['owner'], active_cell=cell_id))
        remote.rpc('start', record=False)
        activate(app, configs, mode)
        guard.require_ok()
        server.start(dict(plan=ref(plan_path), capture=True))
        login(server.client, context['auth'])
        process_id = server.process.pid
        workflow = registry.workflow_metadata(
            prepared, policy_mode=mode, repeat_id='count-only-0',
            process_id=process_id, workflow_id=workflow_id,
            source_reuse_receipt_ref=plan['source_reuse_receipt_ref'])
        _successful(prepared.verify(server.client, context, 'pre_verify'),
                    'pre-business state oracle')
        for operation_id, operation in _workflow_operations(prepared, workflow):
            guard.require_ok()
            request_id = registry.next_http_request_id(server.client)
            identity_ref = registry.write_dispatch_identity(
                sample, workflow=workflow, operation_id=operation_id,
                http_request_id=request_id)
            envelope = prepared.invoke(server.client, operation, context, phase='workflow')
            comparison = prepared.compare(server.client, operation, envelope, context)
            if comparison is False or isinstance(comparison, dict) and comparison.get('passed') is False:
                raise AssertionError('Original app operation oracle rejected the response')
            correctness[operation_id] = True
            record = server.client.requests[-1]
            if record.get('request') != request_id:
                raise RuntimeError('HTTP request identity changed after count dispatch binding')
            receipt_path = sample / f"controller-operation-{len(operation_receipts):02d}.json"
            operation_receipt = dict(operation_id=operation_id,
                http_request_id=request_id, response_completed=record.get('response_completed'),
                http_status=record.get('http_status'), parse_status=record.get('parse_status'),
                drain_status=record.get('drain_status'),
                post_response_drain=record.get('post_response_drain'),
                receipt_ref=record.get('raw_response'), dispatch_identity_ref=identity_ref)
            write(receipt_path, operation_receipt)
            operation_receipt['receipt_ref'] = ref(receipt_path)
            operation_receipts.append(operation_receipt)
        server.stop()  # The process publishes raw data and its success marker at exit.
        raw_path = sample / f'count-observer-raw-g{server.client.generation}.json'
        raw_ref = ref(raw_path)
        proof = {}
        count_analysis = None
        if mode != 'off':
            proof, proof_ref, read_count = _map_member_proofs(
                raw_path, json.loads((sample / 'compiled-catalog.json').read_text()),
                sample / 'compiled-catalog.json', app / 'server.jac',
                workflow_id, sample)
        else:
            proof_ref, read_count = None, None
        receipt = make_receipt(workflow, operation_receipts,
            correctness_by_operation=correctness, raw_capture_ref=raw_ref,
            catalog_ref=ref(sample / 'compiled-catalog.json'), member_proofs_ref=proof_ref,
            member_map_complete=proof.get('member_map_complete') is True)
        if receipt.get('complete') is not True:
            raise AssertionError('Count workflow receipt incomplete; preserving raw evidence')
        raw_export = json.loads(raw_path.read_text())
        proof_arg = ({workflow_id: proof.get('member_proofs', [])} if mode != 'off' else {})
        capture = _analyze_module.normalize_raw_capture(raw_export, [receipt],
            member_proofs_by_workflow=proof_arg,
            member_map_complete_by_workflow=({workflow_id: proof.get('member_map_complete') is True}
                                             if mode != 'off' else {}))
        analyzed = _analyze_module.analyze_capture(capture)
        # analyze_capture exports the frozen public shape {rows, ...}; keep the
        # workflow row from that schema (the former key was never exported).
        count_analysis = analyzed['rows'][0]
        count_analysis_path = sample / 'count-analysis.json'
        write(count_analysis_path, count_analysis)
        intra_analysis = None
        if mode != 'off':
            native_workflow = capture['workflows'][0]
            blocks = (_analyze_module.normalize_block_snapshots(
                native_workflow['sql_block_snapshots'], proof.get('member_proofs', []),
                member_map_complete=proof.get('member_map_complete') is True)
                if native_workflow.get('sql_block_snapshots') else dict(templates=[]))
            intra_analysis = _intra_module.derive(
                dict(native_workflow, complete=receipt.get('complete') is True),
                native_workflow['native_accesses'],
                count_analysis.get('dynamic_sqlblock_groups') or [],
                blocks['templates'], proof.get('member_proofs', []))
            write(sample / 'intra-analysis.json', intra_analysis)
        receipt_path = sample / 'workflow-controller-receipt.json'
        write(receipt_path, receipt)
        remote.rpc('stop', record=False)

        # Verify unchanged fixture state after the captured workflow using an
        # unscoped Off process generation; it cannot inherit the count scope.
        remote.rpc('start', record=False)
        activate(app, configs, 'off')
        guard.require_ok()
        server.start(dict(plan=ref(plan_path), capture=False))
        login(server.client, context['auth'])
        post = prepared.verify(server.client, context, 'post_verify')
        _successful(post, 'post-workflow state oracle')
        server.stop()
        remote.rpc('stop', record=False)

        summary = dict(passed=True, cell=cell, database=database,
            native_and_physical_oracles_passed=True,
            prepared=ref(sample / 'accuracy-prepared.json'),
            compiled_catalog=ref(sample / 'compiled-catalog.json'),
            workflow=receipt, workflow_ref=ref(receipt_path),
            member_proofs=(proof_ref if mode != 'off' else None),
            member_map_complete=(proof.get('member_map_complete') is True if mode != 'off' else None),
            member_mapping_passed=(proof.get('passed') is True if mode != 'off' else None),
            member_mapping_error=proof.get('mapping_error') if mode != 'off' else None,
            count_analysis=(ref(count_analysis_path) if count_analysis_path.exists() else None),
            native_access_count=(count_analysis.get('native_accesses') if count_analysis else None),
            native_access_vector_sha256=count_analysis.get('native_access_vector_sha256'),
            strict_intra=(dict(
                status=intra_analysis.get('status'),
                groups=intra_analysis.get('intra_groups'),
                singleton_accesses=intra_analysis.get('intra_uncovered_accesses'),
                unknown_accesses=intra_analysis.get('intra_unknown_accesses'),
                effective_units=intra_analysis.get('intra_effective_units'),
                analysis_ref=ref(sample / 'intra-analysis.json'),
                source_ref=ref(_intra_path)) if intra_analysis is not None else None),
            bound_inter_group_count=(count_analysis.get('inter_groups') if count_analysis else None),
            dynamic_sqlblocks=(count_analysis.get('dynamic_sqlblocks') if count_analysis else None),
            dynamic_sqlblock_status=(count_analysis.get('dynamic_sqlblock_status') if count_analysis else None),
            dynamic_uncovered_native_accesses=(count_analysis.get('dynamic_uncovered_native_accesses')
                                                if count_analysis else None),
            state_oracles=dict(pre=True, post=True),
            source_reuse_receipt_ref=plan['source_reuse_receipt_ref'],
            count_claim='Count-only observation; no timing comparison.')
        summary['specialized_visit_count_proof'] = dict(status='not_applicable', reason='Ordinary recursive helpers use the complete passive bind stream and native demands in post-stop analysis; capped registry snapshots remain explicitly capped.')
        write(sample / 'summary.json', summary)
        write(sample / 'closed.json', dict(owner=remote.reservation['owner'],
            sample=str(sample.resolve()), measurement_finished=True,
            services_stopped=server.process is None, HTTP_active=False))
        write(root / 'activity.json', dict(owner=route['owner'], active_cell=None))
        archive_dir = root / (cell_id + '-archive')

        def before_transfer(size):
            guard.require_ok()
            capacity = remote.capacity()
            limits = plan['resources']
            if size > limits['per_cell_archive_cap']:
                raise RuntimeError('Count per-cell archive cap exceeded')
            if capacity['archive_bytes'] - remote_initial['archive_bytes'] + size > limits['remote_archive_cap']:
                raise RuntimeError('Count cumulative remote archive cap exceeded')
            if capacity['PG_bytes'] - remote_initial['PG_bytes'] > limits['remote_PG_delta_cap']:
                raise RuntimeError('Count remote PG cap exceeded')
            if capacity['free_bytes'] - size < limits['remote_free_floor']:
                raise RuntimeError('Count remote free-space floor would be crossed')

        archive = preserve_cell(sample, sample / 'closed.json',
            plan['reservation']['path'], archive_dir,
            max_archive_bytes=plan['resources']['per_cell_archive_cap'],
            remote_floor_bytes=plan['resources']['remote_free_floor'],
            before_transfer=before_transfer)
        archive_receipt_path = archive_dir / 'verified.json'
        release_receipt = None
        if plan.get('release_verified_new_duplicates') is True:
            release_receipt = release_cell(sample, archive_receipt_path, root,
                remote.reservation['owner'], root=root, cell_id=cell_id)
            write(sample / 'release-receipt.json', release_receipt)
        guard.active_sample = None
        capacity = remote.capacity()
        if capacity['archive_bytes'] - remote_initial['archive_bytes'] > plan['resources']['remote_archive_cap']:
            raise RuntimeError('Count remote archive cap exceeded after transfer')
        if capacity['PG_bytes'] - remote_initial['PG_bytes'] > plan['resources']['remote_PG_delta_cap']:
            raise RuntimeError('Count remote PG cap exceeded after cell')
        if capacity['free_bytes'] <= plan['resources']['remote_free_floor']:
            raise RuntimeError('Count remote free-space floor crossed')
        guard.require_ok()
        write(root / 'activity.json', dict(owner=route['owner'], active_cell=None))
        mapping_sanity_passed = not (case_id == 'jdrive255' and mode == 'base') or (
            proof.get('passed') is True and proof.get('member_map_complete') is True
            and count_analysis.get('native_accesses') is not None
            and count_analysis.get('native_accesses') > 0
            and count_analysis.get('dynamic_sqlblocks') == 1
            and count_analysis.get('dynamic_sqlblock_status') ==
                'runtime_observed_validated_native_demand'
            and count_analysis.get('dynamic_uncovered_native_accesses') == 0)
        return dict(cell_id=cell_id, case_id=case_id, policy_mode=mode,
            passed=True, summary=ref(sample / 'summary.json'),
            archive=ref(archive_receipt_path),
            release_receipt=(ref(sample / 'release-receipt.json') if release_receipt else None),
            jdrive_mapping_sanity_passed=mapping_sanity_passed,
            jdrive_mapping_diagnostic=(dict(member_map_complete=proof.get('member_map_complete'),
                mapping_error=proof.get('mapping_error'), native_access_count=(
                    count_analysis.get('native_accesses') if count_analysis else None),
                dynamic_sqlblocks=(count_analysis.get('dynamic_sqlblocks') if count_analysis else None),
                dynamic_sqlblock_status=(count_analysis.get('dynamic_sqlblock_status')
                                         if count_analysis else None),
                dynamic_uncovered_native_accesses=(
                    count_analysis.get('dynamic_uncovered_native_accesses') if count_analysis else None))
                if case_id == 'jdrive255' and mode == 'base' else None))
    except BaseException as error:
        write(root / f'{cell_id}-failure.json', dict(passed=False, cell=cell,
            error=f'{type(error).__name__}: {error}', sample=str(sample),
            workflow_id=workflow_id, raw_candidate=str(sample / 'count-observer-raw-g1.json')))
        raise
    finally:
        if server.process is not None:
            server.stop()
        try:
            remote.rpc('stop', record=False)
        finally:
            guard.active_sample = None
            write(root / 'activity.json', dict(owner=route['owner'], active_cell=None))


def _case(plan_path, plan, case_id, case_index, remote, route, route_path,
          children, guard, remote_initial, existing_rows):
    planned_modes = [cell['policy_mode'] for cell in plan['cells'] if cell['case_id'] == case_id]
    carried = {(row['case_id'], row['policy_mode']) for row in existing_rows}
    expected_case_rows = {(case_id, mode) for mode in planned_modes}
    if carried:
        if carried != expected_case_rows:
            raise ValueError('Carry must contain the complete matched Off/Base pair')
        return list(existing_rows)
    root = Path(plan['RAM_root'])
    app_name = f'formal-fixture-count-{case_index:02d}'
    app = root / app_name
    prepared = registry.prepare(case_id, app, seed=plan['fixture_seed'])
    for relative, expected in plan['expected_prepared_files'][case_id].items():
        checked(expected)
        if ref(app / relative)['sha256'] != expected['sha256']:
            raise ValueError('Prepared count app/fixture differs from performance binding: ' + relative)
    cache = root / 'cache' / f'case-{case_index:02d}'
    cache.mkdir(parents=True, mode=0o700)
    (app / '.jac').symlink_to(cache)
    configs = make_configs(root, case_index, case_id, plan['modes'])
    activate(app, configs, 'off')
    catalog_sample = root / f'formal-provision-count-{case_index:02d}'
    catalog_sample.mkdir(mode=0o700)
    guard.require_ok()
    catalog_path, catalog, walkers = _compile_catalog(plan, prepared, app, catalog_sample)
    shutil.copyfile(catalog_path, app / 'compiled-catalog.json')
    database = 'accuracy_' + secrets.token_hex(12)

    # One fresh database and actor per case; Off/Base use the exact same
    # prepared fixture and read-only state, with independent server processes.
    guard.require_ok()
    remote.rpc('start', record=False)
    guard.require_ok()
    admin(plan, route_path, 'create', database, catalog_sample / 'admin-create.log')
    provision = FormalServer(catalog_sample, plan, prepared, database, remote, route, children)
    auth = dict(username='count_' + secrets.token_hex(8), password=secrets.token_hex(20))
    context = None
    try:
        guard.require_ok()
        provision.start(dict(plan=ref(plan_path), capture=False))
        login(provision.client, auth, register=True)
        context = prepared.setup(provision.client)
        _successful(prepared.verify(provision.client, context, 'setup_verify'), 'setup state oracle')
        admin(plan, route_path, 'analyze', database, catalog_sample / 'admin-analyze.log')
    finally:
        provision.stop()
        remote.rpc('stop', record=False)
    if not isinstance(context, dict):
        raise TypeError('Adapter setup must return a private mapping object')
    context = dict(context)
    context.pop('token', None)
    context['auth'] = auth

    rows = []
    for cell in [cell for cell in plan['cells'] if cell['case_id'] == case_id]:
        rows.append(_cell(plan_path, plan, cell, prepared, context, database,
                          configs, catalog_path, remote, route, route_path,
                          children, guard, remote_initial))
    return rows


def run(plan_path):
    plan_path = Path(plan_path).resolve(strict=True)
    plan = json.loads(plan_path.read_text())
    if plan.get('schema') != 'ttg-complete-counts-plan-v1' or plan.get('ready') is not True:
        raise ValueError('A reviewed ready count plan is required')
    source_file = json.loads(checked(plan['sources']).read_text())['files']
    for item in source_file:
        checked(item)
    root = Path(plan['RAM_root']).resolve()
    base = Path(plan['staging_base']).resolve()
    if base != Path('/run/user') / str(os.getuid()) or root.parent != base:
        raise ValueError('Count plan has an invalid current-user RAM namespace')
    if root.exists():
        raise FileExistsError(root)
    root.mkdir(mode=0o700)
    for name in ('cache', 'private', 'tmp'):
        (root / name).mkdir(mode=0o700)
    remote = RemoteOwned(plan['reservation']['path'])
    status = remote.rpc('status', record=False)
    if status['pg_status'] != 3 or status['pidfile_exists'] or status.get('pid') is not None:
        raise RuntimeError('Owned clarity1 PostgreSQL must be stopped before count run')
    children = []
    guard = CapacityGuard(plan, children)
    guard.require_ok()
    original_popen = subprocess.Popen

    def tracked(*args, **kwargs):
        process = original_popen(*args, **kwargs)
        children.append(process)
        return process

    subprocess.Popen = tracked
    watcher = threading.Thread(target=guard.watch, name='count-capacity-watch', daemon=True)
    watcher.start()
    route = dict(local_port=free_port(), owner=remote.reservation['owner'])
    route_path = root / 'route.json'
    write(route_path, route)
    tunnel_log = (root / 'tunnel.log').open('x')
    tunnel = None
    index = dict(passed=False, plan=ref(plan_path), rows=list(plan.get('carry_rows', [])),
        all_evidence_preserved_losslessly=True, no_DROP=True,
        timing_comparison='not_measured', active=None)
    write(root / 'activity.json', dict(owner=route['owner'], active_cell=None))
    try:
        tunnel = subprocess.Popen(remote.tunnel_argv(route['local_port']),
            stdout=tunnel_log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 30
        while True:
            guard.require_ok()
            if tunnel.poll() is not None:
                raise RuntimeError('Owned SSH tunnel exited before readiness')
            try:
                with socket.create_connection(('127.0.0.1', route['local_port']), timeout=1):
                    break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Owned SSH forward did not become ready')
                time.sleep(.1)
        remote_initial = remote.capacity()
        carried = {(row['case_id'], row['policy_mode']) for row in index['rows']}
        expected = {(cell['case_id'], cell['policy_mode']) for cell in plan['cells']}
        if carried - expected:
            raise ValueError('Count carry contains cells outside the new plan')
        for case_index, case_id in enumerate(plan['cases']):
            guard.require_ok()
            case_rows = _case(plan_path, plan, case_id, case_index, remote,
                route, route_path, children, guard, remote_initial,
                [row for row in index['rows'] if row.get('case_id') == case_id])
            for row in case_rows:
                if not any(existing.get('cell_id') == row.get('cell_id') for existing in index['rows']):
                    index['rows'].append(row)
                write(root / 'index.json', index)
                print(json.dumps(dict(completed=len(index['rows']),
                    planned=len(expected), cell=row['cell_id'], passed=row['passed'])), flush=True)
                if (plan.get('stage') == 'jdrive-sanity'
                        and row.get('jdrive_mapping_sanity_passed') is False):
                    index['jdrive_mapping_failure'] = row.get('jdrive_mapping_diagnostic')
                    write(root / 'index.json', index)
                    raise RuntimeError('JDrive bound-group sanity failed; full34 stage remains unlaunched')
        if {(row['case_id'], row['policy_mode']) for row in index['rows']} != expected:
            raise ValueError('Final count cell set does not match the frozen plan')
        index['passed'] = True
    except BaseException as error:
        index['error'] = f'{type(error).__name__}: {error}'
        raise
    finally:
        guard.done.set()
        watcher.join(timeout=5)
        cleanup_errors = []
        for process in children:
            # The SSH tunnel is deliberately kept open until after the owned
            # PostgreSQL stop RPC; waiting for it here caused a recorded
            # TimeoutExpired even though it was later terminated and exited 0.
            if process is tunnel:
                continue
            try:
                if process is not tunnel and process.poll() is None:
                    process.terminate()
                process.wait(timeout=90)
            except Exception as error:
                cleanup_errors.append(type(error).__name__)
        try:
            stopped = remote.rpc('stop', record=False)
        except Exception as error:
            stopped = None
            cleanup_errors.append(type(error).__name__)
        if tunnel is not None and tunnel.poll() is None:
            tunnel.terminate()
        if tunnel is not None:
            try:
                tunnel.wait(timeout=30)
            except Exception as error:
                cleanup_errors.append(type(error).__name__)
        tunnel_log.close()
        subprocess.Popen = original_popen
        mismatches = []
        for item in source_file:
            try:
                checked(item)
            except Exception:
                mismatches.append(item['path'])
        final_status = remote.rpc('status', record=False)
        index.update(stopped=stopped, final_status=final_status,
            owned_processes=[dict(pid=p.pid, exit_code=p.returncode) for p in children],
            tunnel_exit=None if tunnel is None else tunnel.returncode,
            source_after_passed=not mismatches, source_mismatches=mismatches,
            cleanup_errors=cleanup_errors, guard_error=guard.error,
            no_DROP=True, timing_comparison='not_measured')
        if cleanup_errors or mismatches or guard.error or final_status['pg_status'] != 3:
            index['passed'] = False
        write(root / 'index-final.json', index)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    run(parser.parse_args().plan)
