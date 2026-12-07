"""Bind a bounded Off/Base count-only stage to the accepted Dec 7 runtime.

The builder is metadata-only. It supports a two-cell JDrive sanity stage and a
later 34-cell registry stage, including a bounded continuation from a stopped
full34 attempt when only exact complete Off/Base case pairs are carried.
Runtime bytes are reused only after exact live/snapshot checks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXEC = ROOT / 'reproduction/ttg-cost-model-accuracy-20261203/execution'
COMPLETE = ROOT / 'reproduction/ttg-complete-experiment-20261207'
sys.path.insert(0, str(EXEC))
from remote import RemoteOwned

import registry


def ref(path):
    path = Path(path).resolve(strict=True)
    return dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def checked(value):
    assert ref(value['path']) == value, value['path']
    return Path(value['path'])


def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')


def tree_bytes(path):
    total = 0
    for item in Path(path).rglob('*'):
        if item.is_file() and not item.is_symlink():
            total += item.stat().st_size
    return total


def runtime_files(runtime_root):
    rows = []
    for path in runtime_root.rglob('*'):
        relative = path.relative_to(runtime_root)
        if any(part in ('__pycache__', '.jac', 'tests', 'examples') for part in relative.parts):
            continue
        if not (relative.parts[0] == 'jaclang' or
                len(relative.parts) == 1 and path.suffix == '.py'):
            continue
        if path.is_file():
            if path.is_symlink():
                raise ValueError(f'Runtime source symlink: {path}')
            rows.append(path)
    return sorted(rows)


def continuation_rows(index_path, parent, source_reuse_receipt_ref,
                      baseline_jdrive_rows):
    """Validate and return only exact completed whole-case pairs from a stop.

    A failed controller index is eligible only when its failure is the known
    incomplete-receipt boundary after the preceding complete cases. The
    expected set is explicit: the two already-proven JDrive rows, all ten Deep
    larger rows, and DayTrader holdings100. In particular, no OpenMRS partial
    row can enter the continuation.
    """
    index_path = Path(index_path).resolve(strict=True)
    index = json.loads(index_path.read_text())
    old_plan_ref = index.get('plan')
    old_plan_path = checked(old_plan_ref)
    old_plan = json.loads(old_plan_path.read_text())
    if (old_plan.get('ready') is not True or old_plan.get('stage') != 'full34'
            or old_plan.get('source_freeze') != parent.get('source_freeze')
            or old_plan.get('reservation') != parent.get('reservation')
            or old_plan.get('source_reuse_receipt_ref') != source_reuse_receipt_ref):
        raise ValueError('Continuation index is not bound to the same accepted runtime and owner')
    all_pairs = {(case, mode) for case in registry.COUNT_CASES
                 for mode in registry.COUNT_MODES}
    if ({(row.get('case_id'), row.get('policy_mode')) for row in old_plan.get('cells', [])}
            != all_pairs or len(old_plan.get('cells', [])) != len(all_pairs)):
        raise ValueError('Continuation parent did not bind the exact 34-cell registry')
    jdrive_pairs = {('jdrive255', mode) for mode in registry.COUNT_MODES}
    if ({(row.get('case_id'), row.get('policy_mode'))
         for row in old_plan.get('carry_rows', [])} != jdrive_pairs):
        raise ValueError('Continuation parent must retain exactly the separately proven JDrive pair')

    error = index.get('error')
    if (index.get('passed') is not False
            or error != 'AssertionError: Count workflow receipt incomplete; preserving raw evidence'):
        raise ValueError('Continuation index is not the known incomplete-receipt stop')
    stopped = index.get('stopped')
    if (type(stopped) is not dict or stopped.get('passed') is not True
            or stopped.get('action') != 'stop'
            or index.get('source_after_passed') is not True
            or index.get('source_mismatches') not in (None, [])
            or index.get('guard_error') is not None
            or index.get('tunnel_exit') != 0
            or index.get('cleanup_errors') != []):
        raise ValueError('Continuation stop/source/cleanup proof is incomplete')
    reservation = json.loads(checked(parent['reservation']).read_text())
    if stopped.get('owner') != reservation.get('owner'):
        raise ValueError('Continuation stopped receipt has a different remote owner')
    for edge in ('before', 'after'):
        state = stopped.get(edge)
        if (type(state) is not dict or state.get('pg_status') != 3
                or state.get('pidfile_exists') is not False or state.get('pid') is not None):
            raise ValueError(f'Continuation PostgreSQL {edge} stop proof is incomplete')
    final_status = index.get('final_status')
    if (type(final_status) is not dict or final_status.get('passed') is not True
            or final_status.get('owner') != reservation.get('owner')
            or final_status.get('pg_status') != 3
            or final_status.get('pidfile_exists') is not False
            or final_status.get('pid') is not None):
        raise ValueError('Continuation final PostgreSQL status proof is incomplete')
    processes = index.get('owned_processes')
    if type(processes) is not list:
        raise ValueError('Continuation lacks the owned-child exit inventory')
    child_exits = {}
    for process in processes:
        if (type(process) is not dict or type(process.get('pid')) is not int
                or type(process.get('exit_code')) is not int):
            raise ValueError('Continuation has a malformed owned-child exit row')
        prior = child_exits.setdefault(process['pid'], process['exit_code'])
        if prior != process['exit_code']:
            raise ValueError('Continuation has conflicting owned-child exit statuses')
    if not child_exits or any(code != 0 for code in child_exits.values()):
        raise ValueError('Continuation has an owned child that did not exit cleanly')
    if (index.get('all_evidence_preserved_losslessly') is not True
            or index.get('no_DROP') is not True):
        raise ValueError('Continuation does not preserve its prior evidence')

    expected_cases = set(registry.DEEP_CASES) | {'jdrive255', 'daytrader/holdings100'}
    expected_pairs = {(case, mode) for case in expected_cases for mode in registry.COUNT_MODES}
    rows = index.get('rows')
    identities = ([(row.get('case_id'), row.get('policy_mode')) for row in rows]
                  if type(rows) is list else [])
    if (len(identities) != len(expected_pairs) or len(set(identities)) != len(expected_pairs)
            or set(identities) != expected_pairs
            or any(row.get('passed') is not True for row in rows)):
        raise ValueError('Continuation must contain exactly 24 successful complete-case rows')

    baseline = {(row['case_id'], row['policy_mode']): row for row in baseline_jdrive_rows}
    summaries = {}
    for row in rows:
        summary_ref, archive_ref = row.get('summary'), row.get('archive')
        summary_path, archive_path = checked(summary_ref), checked(archive_ref)
        summary = json.loads(summary_path.read_text())
        archive_receipt = json.loads(archive_path.read_text())
        workflow = summary.get('workflow', {})
        mode, case_id = row['policy_mode'], row['case_id']
        if (summary.get('passed') is not True
                or summary.get('state_oracles') != dict(pre=True, post=True)
                or workflow.get('complete') is not True
                or workflow.get('receipt_passed') is not True
                or workflow.get('correctness_passed') is not True
                or workflow.get('policy_mode') != mode
                or workflow.get('case_id') != case_id
                or archive_receipt.get('passed') is not True):
            raise ValueError(f'Continuation {case_id}/{mode} lacks complete oracle/archive evidence')
        summaries[(case_id, mode)] = (summary_ref, archive_ref, workflow)

    pair_fields = ('fixture_sha256', 'input_fingerprint', 'expected_operation_ids',
                   'business_source_roots', 'business_source_refs',
                   'source_reuse_receipt_ref')
    for case_id in expected_cases:
        off = summaries[(case_id, 'off')]
        base = summaries[(case_id, 'base')]
        if any(off[2].get(field) is None or off[2].get(field) != base[2].get(field)
               for field in pair_fields):
            raise ValueError(f'Continuation {case_id} Off/Base fixture or input identity differs')
        if off[2].get('case_id') != case_id or base[2].get('case_id') != case_id:
            raise ValueError(f'Continuation {case_id} pair receipt identity differs')

    continuation_index_ref = ref(index_path)
    continuation_plan_ref = old_plan_ref
    continued = []
    for row in rows:
        identity = (row['case_id'], row['policy_mode'])
        summary_ref, archive_ref, _ = summaries[identity]
        if identity in jdrive_pairs:
            original = baseline[identity]
            if original.get('summary') != summary_ref or original.get('archive') != archive_ref:
                raise ValueError('Continuation changed the separately proven original JDrive evidence')
            carried = dict(original)
        else:
            carried = dict(row, carry_kind='whole_case_continuation',
                original_summary_ref=summary_ref, original_archive_ref=archive_ref)
        carried['continuation_index_ref'] = continuation_index_ref
        carried['continuation_plan_ref'] = continuation_plan_ref
        continued.append(carried)
    refs = [continuation_index_ref, continuation_plan_ref]
    # These references were already hash-checked by checked() above.
    refs.extend(value for pair in summaries.values() for value in pair[:2])
    return continued, refs, expected_cases


def build(*, parent_path, stopped_path, reuse_path, output, stage='jdrive-sanity',
          namespace_version='v1', carry_index_path=None, carry_reanalysis_path=None,
          continuation_index_path=None,
          ready=False):
    parent_path, stopped_path, reuse_path = map(
        lambda p: Path(p).resolve(strict=True), (parent_path, stopped_path, reuse_path))
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(output)
    if stage not in ('jdrive-sanity', 'full34'):
        raise ValueError(stage)
    if namespace_version not in ('v1', 'v2', 'v3'):
        raise ValueError('Count RAM namespace version must be an explicit supported version')
    parent = json.loads(parent_path.read_text())
    stopped = json.loads(stopped_path.read_text())
    reuse = json.loads(reuse_path.read_text())
    if not parent.get('ready') or stopped.get('passed') is not True:
        raise ValueError('Accepted runtime parent and stopped proof are required')
    if stopped.get('plan') != ref(parent_path) or stopped.get('controller_exit_code') != 0:
        raise ValueError('Stopped proof does not bind the accepted parent plan and exit')
    if stopped.get('source_after_passed') is not True:
        raise ValueError('Parent source stop proof failed')
    if reuse.get('passed') is not True or reuse.get('runtime_byte_maps_equal') is not True:
        raise ValueError('Exact selected workload source-reuse receipt is required')
    accepted = checked(parent['source_freeze'])
    freeze = json.loads(accepted.read_text())
    live_root = ROOT / 'jac-ttg/jac'
    if Path(freeze['live_source']).resolve() != live_root.resolve():
        raise ValueError('Parent runtime snapshot points at a different source tree')
    original = {row['live']['path']: row for row in freeze['files']}
    live = runtime_files(live_root)
    if {str(path) for path in live} != set(original):
        raise ValueError('Current effective runtime inventory differs from the accepted snapshot')
    for path in live:
        row = original[str(path)]
        if ref(path) != row['live'] or ref(row['snapshot']['path']) != row['snapshot']:
            raise ValueError(f'Current runtime no longer matches accepted snapshot: {path}')

    staging_base = Path(parent['staging_base']).resolve(strict=True)
    if staging_base != Path('/run/user') / str(os.getuid()):
        raise ValueError('Use the accepted current-user persistent tmpfs')
    if output.parent.resolve() != staging_base:
        raise ValueError('Plan metadata output must be a direct child of the owned staging tmpfs')
    remote = RemoteOwned(parent['reservation']['path'])
    status = remote.rpc('status', record=False)
    if status['pg_status'] != 3 or status['pidfile_exists'] or status.get('pid') is not None:
        raise RuntimeError('Owned clarity1 PostgreSQL must be stopped before plan binding')
    remote_capacity = remote.capacity()

    cells = [('jdrive255', 'off'), ('jdrive255', 'base')] if stage == 'jdrive-sanity' else [
        (case, mode) for case in registry.COUNT_CASES for mode in registry.COUNT_MODES]
    if stage == 'full34' and len(cells) != 34:
        raise AssertionError('Frozen registry does not produce 34 unique workflows')
    if len({(case, mode) for case, mode in cells}) != len(cells):
        raise AssertionError('Duplicate planned count cell')

    carry_rows = []
    carry_refs = []
    if stage == 'jdrive-sanity' and (carry_index_path or carry_reanalysis_path):
        raise ValueError('The JDrive sanity stage cannot carry earlier cells')
    if stage != 'full34' and continuation_index_path is not None:
        raise ValueError('Only full34 may continue a stopped registry stage')
    if stage == 'full34':
        if carry_index_path is None or carry_reanalysis_path is None:
            raise ValueError('Full34 requires the exact two-cell JDrive index and additive proof receipt')
        carry_index_path = Path(carry_index_path).resolve(strict=True)
        carry_reanalysis_path = Path(carry_reanalysis_path).resolve(strict=True)
        carry_index = json.loads(carry_index_path.read_text())
        reanalysis = json.loads(carry_reanalysis_path.read_text())
        carry_plan_ref = carry_index.get('plan')
        if type(carry_plan_ref) is not dict:
            raise ValueError('JDrive carry index has no bound source plan')
        carry_plan_path = checked(carry_plan_ref)
        carry_plan = json.loads(carry_plan_path.read_text())
        if (carry_plan.get('ready') is not True or carry_plan.get('stage') != 'jdrive-sanity'
                or carry_plan.get('source_freeze') != parent.get('source_freeze')
                or carry_plan.get('reservation') != parent.get('reservation')):
            raise ValueError('JDrive carry was not captured under the same accepted runtime and owner')
        if (carry_index.get('source_after_passed') is not True
                or carry_index.get('guard_error') is not None
                or carry_index.get('final_status', {}).get('pg_status') != 3
                or carry_index.get('final_status', {}).get('pid') is not None
                or carry_index.get('tunnel_exit') != 0):
            raise ValueError('JDrive carry source/stop proof is incomplete')
        old_rows = carry_index.get('rows')
        expected_pair = {('jdrive255', 'off'), ('jdrive255', 'base')}
        if (type(old_rows) is not list
                or {(r.get('case_id'), r.get('policy_mode')) for r in old_rows} != expected_pair
                or len(old_rows) != 2 or any(r.get('passed') is not True for r in old_rows)):
            raise ValueError('Only the exact complete successful JDrive Off/Base pair may carry')
        if (reanalysis.get('schema') != 'ttg-count-jdrive-additive-reanalysis-v1'
                or reanalysis.get('passed') is not True
                or reanalysis.get('original_index_ref') != ref(carry_index_path)
                or reanalysis.get('original_plan_ref') != carry_plan_ref
                or reanalysis.get('off_summary_ref') is None
                or reanalysis.get('base_summary_ref') is None
                or reanalysis.get('raw_restore_receipt_ref') is None
                or reanalysis.get('catalog_ref') is None
                or reanalysis.get('member_source_map_ref') is None
                or reanalysis.get('base_member_proofs_ref') is None
                or reanalysis.get('normalized_capture_ref') is None
                or reanalysis.get('analysis_ref') is None
                or reanalysis.get('fixture_and_operation_pair_match') is not True
                or reanalysis.get('member_map_complete') is not True
                or reanalysis.get('native_accesses', 0) <= 0
                or reanalysis.get('dynamic_sqlblocks') != 1
                or reanalysis.get('dynamic_sqlblock_status') !=
                    'runtime_observed_validated_native_demand'
                or reanalysis.get('dynamic_uncovered_native_accesses') != 0):
            raise ValueError('JDrive carry lacks the exact additive bound dynamic-SQLBlock proof')
        for field in ('off_summary_ref', 'base_summary_ref', 'raw_restore_receipt_ref',
                      'catalog_ref', 'member_source_map_ref', 'base_member_proofs_ref',
                      'normalized_capture_ref', 'analysis_ref'):
            checked(reanalysis[field])
        reanalysis_ref = ref(carry_reanalysis_path)
        summaries = {}
        for row in old_rows:
            summary_ref = row.get('summary')
            archive_ref = row.get('archive')
            summary_path, archive_path = checked(summary_ref), checked(archive_ref)
            summary = json.loads(summary_path.read_text())
            archive_receipt = json.loads(archive_path.read_text())
            workflow = summary.get('workflow', {})
            mode = row['policy_mode']
            if (summary.get('passed') is not True
                    or summary.get('state_oracles') != dict(pre=True, post=True)
                    or workflow.get('complete') is not True
                    or workflow.get('receipt_passed') is not True
                    or workflow.get('correctness_passed') is not True
                    or workflow.get('policy_mode') != mode
                    or workflow.get('case_id') != 'jdrive255'
                    or archive_receipt.get('passed') is not True):
                raise ValueError('Carried JDrive row lacks its original business/oracle/archive receipts')
            summaries[mode] = (summary_ref, archive_ref, summary, workflow)
        off = summaries['off'][3]
        base = summaries['base'][3]
        if any(off.get(k) != base.get(k) for k in (
                'fixture_sha256', 'input_fingerprint', 'expected_operation_ids',
                'business_source_roots', 'business_source_refs', 'source_reuse_receipt_ref')):
            raise ValueError('Original JDrive Off/Base pair does not bind the same fixture and ordered inputs')
        if reanalysis.get('off_summary_ref') != summaries['off'][0] or reanalysis.get('base_summary_ref') != summaries['base'][0]:
            raise ValueError('Additive JDrive mapping proof does not bind the exact original summaries')
        for row in old_rows:
            summary_ref, archive_ref, _, _ = summaries[row['policy_mode']]
            # Preserve the original row, including its historical mapper error.
            # The additive proof is a separate field and never rewrites summary.json.
            carry_rows.append(dict(**row, carry_kind='additive_postprocess_only',
                carry_index_ref=ref(carry_index_path),
                carry_reanalysis_ref=reanalysis_ref,
                original_summary_ref=summary_ref, original_archive_ref=archive_ref,
                historical_jdrive_mapping_sanity_passed=row.get('jdrive_mapping_sanity_passed'),
                additive_jdrive_dynamic_proof_ref=reanalysis['base_member_proofs_ref']))
        carry_refs = [ref(carry_index_path), reanalysis_ref, carry_plan_ref,
                      *[summaries[m][0] for m in ('off', 'base')],
                      *[summaries[m][1] for m in ('off', 'base')],
                      reanalysis['raw_restore_receipt_ref'], reanalysis['catalog_ref'],
                      reanalysis['member_source_map_ref'], reanalysis['base_member_proofs_ref'],
                      reanalysis['normalized_capture_ref'], reanalysis['analysis_ref']]

    continued_case_ids = set()
    if continuation_index_path is not None:
        if stage != 'full34' or not carry_rows:
            raise ValueError('A full34 continuation requires the independently validated JDrive proof')
        continued_rows, continuation_refs, continued_case_ids = continuation_rows(
            continuation_index_path, parent, ref(reuse_path), carry_rows)
        carry_rows = continued_rows
        carry_refs.extend(continuation_refs)

    MiB, GiB = 1024**2, 1024**3
    # Prospective stop bounds. The 118 MiB accepted runtime snapshot is already
    # on this tmpfs, so it is charged as existing usage in the one-GiB cap.
    resources = dict(
        disk_floor=128 * MiB,
        source_proof_workspace_cap=8 * MiB,
        tmpfs_file_cap=(GiB if stage == 'jdrive-sanity' else 2 * GiB),
        runtime_snapshot_cap=128 * MiB,
        cache_cap=(128 * MiB if stage == 'jdrive-sanity' else 256 * MiB),
        retained_status_maps_cap=(64 * MiB if stage == 'jdrive-sanity' else 512 * MiB),
        per_cell_raw_cap=256 * MiB,
        per_cell_archive_cap=16 * MiB,
        misc_private_proof_cap=(128 * MiB if stage == 'jdrive-sanity' else 512 * MiB),
        plan_metadata_cap=8 * MiB,
        tmpfs_free_headroom=GiB,
        process_rss_reserve=4 * GiB,
        helper_rss_reserve=GiB,
        memavailable_headroom=GiB,
        remote_PG_delta_cap=GiB,
        remote_archive_cap=(32 * MiB if stage == 'jdrive-sanity' else 34 * 16 * MiB),
        remote_free_floor=10 * GiB,
    )
    charged = sum(resources[key] for key in (
        'runtime_snapshot_cap', 'cache_cap', 'retained_status_maps_cap',
        'per_cell_raw_cap', 'per_cell_archive_cap', 'misc_private_proof_cap',
        'plan_metadata_cap'))
    # The snapshot cap is a ceiling, but only its exact current size is charged
    # in the staging calculation below.
    if charged > resources['tmpfs_file_cap']:
        raise ValueError('Prospective tmpfs component caps exceed total file cap')
    disk_free = shutil.disk_usage(ROOT).free
    tmpfs_free = shutil.disk_usage(staging_base).free
    mem_available = int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines()
                             if line.startswith('MemAvailable:'))) * 1024
    snapshot_bytes = int(freeze['snapshot_bytes'])
    source_freeze_dir_bytes = tree_bytes(accepted.parent)
    if source_freeze_dir_bytes > resources['runtime_snapshot_cap']:
        raise RuntimeError('Existing frozen runtime directory exceeds its bound allowance')
    prospective = (source_freeze_dir_bytes + resources['cache_cap']
                   + resources['retained_status_maps_cap']
                   + resources['per_cell_raw_cap'] + resources['per_cell_archive_cap']
                   + resources['misc_private_proof_cap'] + resources['plan_metadata_cap'])
    if prospective > resources['tmpfs_file_cap']:
        raise ValueError('Prospective count stage file allowance exceeds cap')
    remaining = resources['tmpfs_file_cap'] - prospective
    capacity_failures = []
    if disk_free <= resources['disk_floor'] + resources['source_proof_workspace_cap']:
        capacity_failures.append('workspace_floor')
    if tmpfs_free <= prospective + resources['tmpfs_free_headroom']:
        capacity_failures.append('tmpfs_headroom')
    mem_need = (prospective + resources['process_rss_reserve']
                + resources['helper_rss_reserve'] + resources['memavailable_headroom'])
    if mem_available <= mem_need:
        capacity_failures.append('MemAvailable')
    if remote_capacity['free_bytes'] <= (resources['remote_free_floor']
            + resources['remote_PG_delta_cap'] + resources['remote_archive_cap']):
        capacity_failures.append('remote_free_floor')
    if ready and capacity_failures:
        raise RuntimeError('Native-ready capacity failed: ' + ','.join(capacity_failures))

    ram_suffix = (f'jdrive-{namespace_version}' if stage == 'jdrive-sanity'
                  else f'full34-{namespace_version}')
    ram_root = staging_base / (
        'ttg-cost-model-accuracy-20261203-conditional-ablation-DEEP-complete-count-'
        + ram_suffix)
    if ram_root.exists():
        raise FileExistsError(ram_root)
    if ram_root.parent != staging_base:
        raise AssertionError('Count RAM root escaped exact owned staging base')

    parent_sources = json.loads(checked(parent['sources']).read_text())['files']
    source_paths = {Path(row['path']) for row in parent_sources}
    source_paths.update((HERE / name for name in (
        'plan_count.py', 'run_count.py', 'registry.py', 'serve_count.py',
        'server_capture.py', 'controller_receipt.py', 'observer.py',
            'member_proofs.py', 'test_member_proofs.py', 'test_worker_frame_capture.py', 'analyze.py',
        'formal_restore_runuser_v1.py',
        'capture-contract.json', 'CAPTURE.md')))
    source_paths.update((COMPLETE / name for name in (
        'run.py', 'suite_adapters.py', 'modes.py', 'catalog.py',
        'archive_current.py', 'release_cell.py')))
    source_paths.add(ROOT / 'reproduction/ttg-counts-source-map-20261207/recursive_member_map.py')
    source_paths.add(ROOT / 'reproduction/ttg-complete-report-20261207/infer_intra_dynamic.py')
    source_paths.update((EXEC / name for name in (
        'run.py', 'client.py', 'admin.py', 'remote.py', 'remote_agent.py',
        'archive_transfer.py', 'formal_server.py', 'adapters.py')))
    source_paths.update((EXEC / name for name in ('formal_restore.py', 'formal_retention.py')))
    source_paths.update(Path(row['snapshot']['path']) for row in freeze['files'])
    source_paths.update((parent_path, stopped_path, reuse_path))
    source_paths.update(Path(row['path']) for row in carry_refs)
    source_paths.add(ROOT / 'project-notes/measurements/ttg-complete-experiment-20261207/count-terminal-drain-repair-v1.json')
    source_paths.add(HERE / 'test_controller_receipt.py')
    source_rows = [ref(path) for path in sorted(source_paths) if path.is_file()]
    if len(source_rows) != len(source_paths):
        raise RuntimeError('A source-closure path is missing; no partial plan created')
    output.mkdir(mode=0o700, parents=True)
    sources_path = output / 'sources.json'
    write_new(sources_path, dict(files=source_rows, source_reuse_receipt=ref(reuse_path)))
    cells_out = [dict(cell_id=(f'formal-cell-dec7-missing-count-{stage}-{index:02d}-'
                              f"{case.replace('/', '-')}-{mode}"),
                      case_id=case, policy_mode=mode, mode=mode, index=index)
                 for index, (case, mode) in enumerate(cells)]
    plan = {key: parent[key] for key in ('reservation', 'launch_argv', 'python_paths',
            'observer_installers', 'control_module')}
    env = dict(parent['environment'])
    env.update(TTG_RUNTIME_SOURCE=env['TTG_RUNTIME_SOURCE'],
               TTG_RUNTIME_CACHE=str(ram_root / 'cache/runtime'),
               TTG_CACHE_DIR=str(ram_root / 'cache/compiler'),
               TMPDIR=str(ram_root / 'tmp'), PYTHONDONTWRITEBYTECODE='1')
    plan.update(
        schema='ttg-complete-counts-plan-v1', ready=bool(ready and not capacity_failures), stage=stage,
        namespace_version=namespace_version,
        RAM_root=str(ram_root), staging_base=str(staging_base), environment=env,
        plan_metadata_dir=str(output), capacity_passed=not capacity_failures,
        capacity_failures=capacity_failures,
        source_freeze=parent['source_freeze'], sources=ref(sources_path),
        runtime_snapshot_bytes=snapshot_bytes, runtime_snapshot_reused=True,
        cases=list(dict.fromkeys(case for case, _ in cells)), cells=cells_out,
        carry_rows=carry_rows, carry_refs=carry_refs,
        continuation_case_ids=sorted(continued_case_ids),
        continuation_index=(ref(continuation_index_path)
                            if continuation_index_path is not None else None),
        modes=list(registry.COUNT_MODES), fixture_seed=42,
        source_reuse_receipt_ref=ref(reuse_path),
        service_entrypoint=ref(HERE / 'serve_count.py'),
        catalog_source=ref(COMPLETE / 'catalog.py'),
        count_observer_source=ref(HERE / 'observer.py'),
        controller_receipt_source=ref(HERE / 'controller_receipt.py'),
        registry_source=ref(HERE / 'registry.py'),
        member_map=dict(complete=False, method='not supplied; inter groups remain unknown'),
        resources=resources,
        actual_capacity=dict(disk_free=disk_free, tmpfs_free=tmpfs_free,
            MemAvailable=mem_available, remote=remote_capacity, owned_status=status,
            snapshot_bytes=snapshot_bytes,
            existing_frozen_directory_bytes=source_freeze_dir_bytes,
            prospective_files=prospective,
            remaining_file_allowance=remaining,
            tmpfs_cushion=tmpfs_free - prospective - resources['tmpfs_free_headroom'],
            MemAvailable_cushion=mem_available - mem_need,
            workspace_cushion=disk_free - resources['disk_floor'] - resources['source_proof_workspace_cap'],
            remote_cushion=remote_capacity['free_bytes'] - resources['remote_free_floor']
                - resources['remote_PG_delta_cap'] - resources['remote_archive_cap']),
        declared=dict(cells=len(cells_out),
            cases=len(list(dict.fromkeys(case for case, _ in cells))), workflows_per_cell=1,
            new_cells=len(cells_out)-len(carry_rows),
            operations_per_workflow='exact Prepared.operations order',
            business_http='sum of actual adapter operations in planned cells',
            native_deadline_seconds=(1800 if stage == 'jdrive-sanity' else 7200),
            cold=1, warmup=0, evaluation=0,
            no_performance_claim=True, no_runtime_waits=True, no_DROP=True),
        raw_observer=dict(max_events=250000, require_commit_receipt=True,
            require_zero_dropped=True, background_observer='plan-bound installer precedes count observer'),
        primary='Count-only matched Off/Base logical Access vectors; no timing comparison.',
        release_verified_new_duplicates=True,
        all_evidence_preserved_losslessly=True,
        parent_plan=ref(parent_path), parent_stopped=ref(stopped_path),
        source_reuse=ref(reuse_path),
        provenance=dict(runtime_snapshot=parent['source_freeze'],
            source_reuse_receipt=ref(reuse_path), count_sources=ref(sources_path)))
    plan_path = output / 'plan.json'
    write_new(plan_path, plan)
    write_new(output / 'manifest.json', dict(passed=True, native_launched=False,
        plan=ref(plan_path), sources=ref(sources_path), stage=stage,
        cells=len(cells_out), capacity=plan['actual_capacity']))
    print(json.dumps(dict(passed=True, native_launched=False, ready=bool(ready),
        plan=ref(plan_path), sources=ref(sources_path), cells=len(cells_out),
        capacity=plan['actual_capacity'])), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent', type=Path, required=True)
    parser.add_argument('--stopped', type=Path, required=True)
    parser.add_argument('--reuse', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('jdrive-sanity', 'full34'), default='jdrive-sanity')
    parser.add_argument('--namespace-version', choices=('v1', 'v2', 'v3'), default='v1')
    parser.add_argument('--carry-index', type=Path)
    parser.add_argument('--carry-reanalysis', type=Path)
    parser.add_argument('--continuation-index', type=Path)
    parser.add_argument('--ready', action='store_true')
    args = parser.parse_args()
    build(parent_path=args.parent, stopped_path=args.stopped, reuse_path=args.reuse,
          output=args.output, stage=args.stage, namespace_version=args.namespace_version,
          carry_index_path=args.carry_index, carry_reanalysis_path=args.carry_reanalysis,
          continuation_index_path=args.continuation_index,
          ready=args.ready)
