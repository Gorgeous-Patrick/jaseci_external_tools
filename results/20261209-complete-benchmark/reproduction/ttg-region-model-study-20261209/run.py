"""Dec6 Deep-only three-mode native sanity; no new business waits or policy."""
import argparse
from collections import Counter, defaultdict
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
EXEC = HERE.parent / 'ttg-cost-model-accuracy-20261203/execution'
sys.path.insert(0, str(EXEC))
from suite_adapters import prepare, ref
from remote import RemoteOwned
from run import admin, free_port, write, checked, load
from formal_server import FormalServer
from modes import mode_settings
from archive_current import preserve as preserve_cell
from release_cell import release as release_cell
from mechanism import certified_recursive_capabilities, recursive_activity


def tree(path):
    total = 0
    for p in Path(path).rglob('*'):
        try:
            if not p.is_symlink() and p.is_file():
                total += p.stat().st_size
        except FileNotFoundError:
            # The main thread can release a verified redundant regular file.
            continue
    return total


def require_capacity(plan, root):
    r=plan['resources']
    # The source snapshot and its binding metadata live next to source_freeze,
    # outside RAM_root. Charge that directory once as well.
    files=tree(root)+tree(Path(plan['source_freeze']['path']).parent)
    staging_base = Path(plan['staging_base']).resolve()
    assert staging_base == Path('/run/user') / str(os.getuid())
    assert Path(root).resolve().parent == staging_base
    ram_free=shutil.disk_usage(staging_base).free
    available=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines()
                       if x.startswith('MemAvailable:')))*1024
    assert files<=r['tmpfs_file_cap'], 'Dec6 total tmpfs file cap (includes source snapshot once)'
    remaining=r['tmpfs_file_cap']-files
    assert ram_free>=remaining+r['tmpfs_free_headroom'], 'Dec6 tmpfs headroom after remaining file allowance'
    assert available>=remaining+r['process_rss_reserve']+r['helper_rss_reserve']+r['memavailable_headroom'], 'Dec6 MemAvailable reserve'
    return dict(tmpfs_used_including_snapshot=files,tmpfs_free=ram_free,MemAvailable=available,
                remaining_tmpfs_allowance=remaining)


class Guard:
    def __init__(self, plan, children):
        self.plan, self.children = plan, children
        self.error = None
        self.active_sample = None
        self.done = threading.Event()
        self.deadline = time.monotonic() + plan['declared']['native_deadline_seconds']

    def check(self):
        if self.error:
            raise RuntimeError(self.error)
        p = self.plan['resources']; root = Path(self.plan['RAM_root'])
        assert time.monotonic() < self.deadline, 'Declared stage native deadline'
        assert tree(root) <= p['tmpfs_file_cap'], 'NEW RAM file cap'
        assert tree(root / 'cache') <= p['cache_cap'], 'NEW cache cap'
        sample = self.active_sample
        if sample is not None:
            assert tree(sample)<=p['per_cell_raw_cap'], 'Dec6 per-cell raw cap'
        archives=list(Path(root).glob('formal-cell-*-archive/*.tar.xz'))
        for archive in archives:
            try:
                assert archive.stat().st_size <= p['per_cell_archive_cap'], 'Dec6 local archive cap'
            except FileNotFoundError:
                continue
        assert tree(HERE) <= p['source_proof_workspace_cap'], 'NEW source/proof cap'
        assert shutil.disk_usage(HERE).free > p['disk_floor'], 'NEW sanity disk floor'
        require_capacity(self.plan, root)

    def watch(self):
        while not self.done.wait(2):
            try:
                self.check()
            except BaseException as error:
                self.error = type(error).__name__ + ': ' + str(error)
                for child in list(self.children):
                    if child.poll() is None:
                        child.terminate()
                return

    def require_ok(self):
        self.check()


def private(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        stream.write(data)


def login(client, auth, register=False):
    if register:
        client.post('/user/register', dict(identities=[dict(type='username', value=auth['username'])],
                                          credential=dict(type='password', password=auth['password'])))
    result = client.post('/user/login', dict(identity=dict(type='username', value=auth['username']),
                                            credential=dict(type='password', password=auth['password'])))
    client.token = result.get('data', result)['token']


def activate(app, configs, mode):
    path = app / 'jac.toml'
    if path.is_symlink():
        assert path.resolve() in configs.values()
        path.unlink()
    else:
        assert not path.exists()
    path.symlink_to(configs[mode])


def business_evidence(sample, metrics, ids, mode, case_id, catalog_data, business_walkers):
    """Actual native modes, jobs and wire batches; no publication == hit claim."""
    ids = set(ids)
    outcomes = [e for e in metrics['native_outcomes']
                if str(e['server_generation']) == '2' and e['origin_request_id'] in ids]
    if mode != 'off':
        assert {e['origin_request_id'] for e in outcomes} == ids
        assert all(e['summary']['fusion']['effective_mode'] == 'background_sql' for e in outcomes)
    else:
        assert all(e['summary']['fusion'].get('effective_mode') not in
                   ('background_sql', 'background_sql_probability') for e in outcomes)
    if mode != 'off':
        assert {e['origin_request_id'] for e in outcomes} == ids, 'Missing TTG native scope'
    else:
        # Off has no dependency outcome callback by design. Its evidence is
        # the real mode configuration, complete HTTP/foreground records and
        # the independently captured absence of background work.
        assert not outcomes, 'Off unexpectedly emitted a TTG native scope'
    for outcome in outcomes:
        fusion = outcome['summary']['fusion']
        assert not outcome['summary'].get('errors'), 'Native observer reports errors'
        if mode != 'off':
            assert fusion['ttg_mode'] == mode
            assert fusion['region_prediction_enabled'] is (mode == 'adaptive')
    jobs = []
    for path in sample.glob('server-*.events.jsonl'):
        for line in path.read_text().splitlines():
            e = json.loads(line)
            if str(e['server_generation']) == '2' and e.get('origin_request_id') in ids and e['kind'] == 'background_sql_job':
                jobs.append(e)
    from accounting import purpose
    role_counts = defaultdict(Counter)
    def statement(rid, role, sql):
        role_counts[(rid, role)]['SENT'] += 1
        role_counts[(rid, role)]['purpose:' + purpose(sql)] += 1
    for path in sample.glob('live-wire-*.api.jsonl'):
        for line in path.read_text().splitlines():
            e = json.loads(line)
            if str(e['server_generation']) == '2' and e.get('origin_request_id') in ids:
                key = (e['origin_request_id'], e['role'])
                role_counts[key]['Ready'] += e['ready_messages']
                statement(*key, e['sql'])
    batches = []
    for path in sample.glob('live-wire-*.batch.jsonl'):
        for line in path.read_text().splitlines():
            e = json.loads(line); identity = e['identity']; event = e['event']
            if (str(identity['server_generation']) == '2' and identity.get('origin_request_id') in ids
                    and event['phase'] == 'ready'):
                statements = event['statements']
                key = (identity['origin_request_id'], identity['role'])
                role_counts[key]['Ready'] += event['ready_count']
                for s in statements:
                    statement(*key, s['pos_sql'])
                if identity['role'] != 'background_prefetch':
                    continue
                batches.append(dict(request_id=identity['origin_request_id'], backend_pid=e['backend_pid'],
                    connection_id=event['connection_id'], batch_id=event['batch_id'],
                    sendall_count=event['sendall_count'], sync_count=event['sync_count'], ready_count=event['ready_count'],
                    statements=[dict(sql=s['pos_sql'], status=s['status']) for s in statements]))
    if mode == 'off':
        assert not jobs and not batches
    scopes = []
    for outcome in outcomes:
        bg = outcome['summary']['fusion'].get('background_sql', {})
        assert bg.get('worker_errors', 0) == 0, 'Worker failure; preserve evidence'
        scopes.append(dict(request_id=outcome['origin_request_id'],
            counts={k:v for k,v in bg.items() if type(v) in (bool,int,float)},
            region_traces=bg.get('sql_regions', []), call_traces=bg.get('recursive_calls', [])))
    capabilities = certified_recursive_capabilities(catalog_data, business_walkers)
    recursion = recursive_activity(dict(scopes=scopes, job_events=jobs), capabilities)
    return dict(native_scopes=outcomes, job_events=jobs, background_batches=batches,
        request_role_counts=[dict(request_id=rid,role=role,counts=dict(counts))
                            for (rid,role),counts in sorted(role_counts.items())],
        mechanism=dict(passed=True,scopes=scopes,
            native_declines_total=sum(r['counts'].get('native_declines',0) for r in scopes),
            recursive_activity=recursion),
        actual_mode=mode, actual_background_zero=not jobs and not batches,
        disclosure='Catalog capability, submission, completion, publication and consumption are separate. Zero activation is retained; no speedup/fusion inferred.')


def run(planpath):
    planpath = Path(planpath).resolve(); plan = json.loads(planpath.read_text())
    assert plan['ready']
    sources = json.loads(checked(plan['sources']).read_text())['files']
    for source in sources:
        checked(source)
    version_plans = {name: json.loads(checked(value['plan']).read_text()) for name, value in plan['versions'].items()}
    version_refs = {name: value['plan'] for name, value in plan['versions'].items()}
    root = Path(plan['RAM_root'])
    staging_base = Path(plan['staging_base']).resolve()
    assert staging_base == Path('/run/user') / str(os.getuid())
    assert root.resolve().parent == staging_base
    assert not root.exists(); root.mkdir(mode=0o700)
    for name in ('cache', 'private', 'tmp'):
        (root / name).mkdir(mode=0o700)
    remote = RemoteOwned(plan['reservation']['path'])
    status = remote.rpc('status', record=False)
    assert status['pg_status'] == 3 and not status['pidfile_exists']
    children = []; guard = Guard(plan, children)
    original_popen = subprocess.Popen

    def tracked(*args, **kwargs):
        process = original_popen(*args, **kwargs); children.append(process); return process

    subprocess.Popen = tracked
    watcher = threading.Thread(target=guard.watch, daemon=True); watcher.start()
    route = dict(local_port=free_port(), owner=remote.reservation['owner'])
    routepath = root / 'route.json'; write(routepath, route)
    log = (root / 'tunnel.log').open('x'); tunnel = None
    assert plan['release_verified_new_duplicates'] is True
    index = dict(passed=False, plan=ref(planpath), rows=list(plan['carry_rows']), all_originals_retained=False,
                 all_evidence_preserved_losslessly=True)
    active = None
    write(root/'activity.json',dict(owner=route['owner'],active_cell=None))
    try:
        tunnel = subprocess.Popen(remote.tunnel_argv(route['local_port']), stdout=log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 30
        while True:
            guard.require_ok(); assert tunnel.poll() is None
            try:
                with socket.create_connection(('127.0.0.1', route['local_port']), timeout=1):
                    break
            except OSError:
                if time.monotonic() > deadline:
                    raise TimeoutError('Tunnel readiness')
                time.sleep(.1)
        remote_initial = remote.capacity()
        if plan.get('SQL_semantic_helper') is not None:
            helper = checked(plan['SQL_semantic_helper'])
            preflight = root / 'sql-preflight'; preflight.mkdir()
            database = 'accuracy_' + secrets.token_hex(12)
            receipt = dict(passed=False, helper=ref(helper), database=database,
                           no_business_apps_launched=True, credentials_not_printed=True)
            try:
                guard.require_ok(); remote.rpc('start', record=False); guard.require_ok()
                admin(plan, routepath, 'create', database, preflight / 'admin.log')
                guard.require_ok()
                environment = dict(os.environ, **version_plans['candidate']['environment'],
                                   JAC_DB_URL=remote.connection_url(route['local_port'], database))
                with (preflight / 'helper.log').open('x') as stream:
                    result = subprocess.run(plan['launch_argv'] + [str(helper), '--output', str(preflight / 'result.json')],
                        env=environment, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
                receipt['helper_exit'] = result.returncode
                assert result.returncode == 0, 'Actual dependency SQL helper failed; preserved before any business app'
                receipt['result'] = ref(preflight / 'result.json')
                receipt['passed'] = True
            finally:
                receipt['stopped'] = remote.rpc('stop', record=False)
                write(preflight / 'receipt.json', receipt)
            status = remote.rpc('status', record=False)
            assert status['pg_status'] == 3 and not status['pidfile_exists']
            index['SQL_semantic_preflight'] = ref(preflight / 'receipt.json')
        for ci, case in enumerate(plan['cases']):
            if case in plan['carry_cases']:
                continue
            guard.require_ok()
            app = root / ('formal-fixture-access-' + str(ci))
            prepared = prepare(case, app, state_store=app / 'state-store')
            write(app / 'formal-fixture-owner.json', dict(owner=route['owner'], source_dir=str(app), new_formal_only=True))
            caches = {}
            for version in plan['versions']:
                cache = root / 'cache' / version / ('app-' + str(ci))
                cache.mkdir(parents=True); caches[version] = cache
            def select_cache(version):
                link = app / '.jac'
                if link.is_symlink():
                    assert link.resolve() in caches.values(); link.unlink()
                else:
                    assert not link.exists()
                link.symlink_to(caches[version])
            select_cache('candidate')
            auth = dict(username='accessdeps_' + secrets.token_hex(8), password=secrets.token_hex(20))
            jwt = secrets.token_hex(32); configs = {}
            for mode in plan['modes']:
                path = root / 'private' / (str(ci) + '-' + mode + '.toml'); configs[mode] = path
                settings = mode_settings(mode)
                text = ['[project]', 'name="ttg-access-dependencies"', 'entry-point="server.jac"', '[run]']
                text += [k + ' = ' + json.dumps(v) for k, v in settings.items()]
                text += ['[serve]', 'profile=false', '[scale.jwt]', 'secret=' + json.dumps(jwt), 'algorithm="HS256"', 'exp_delta_days=1']
                private(path, '\n'.join(text) + '\n')
            private(root / 'private' / ('auth-' + str(ci) + '.json'), json.dumps(auth))
            activate(app, configs, 'off')
            catalogs = {}
            for version in plan['versions']:
                select_cache(version)
                catalogpath = app / ('catalog-' + version + '.json')
                argv = plan['launch_argv'] + [str(HERE / 'catalog.py'), '--source', str(app / 'server.jac'), '--output', str(catalogpath)]
                operation_walkers = {op['walker'] for op in prepared.operations}
                helper_walkers = set(prepared.fixture_metadata.get('catalog_helper_walkers', []))
                for walker in sorted(operation_walkers | helper_walkers):
                    argv += ['--walker', walker]
                with (app / ('catalog-' + version + '.log')).open('x') as stream:
                    guard.require_ok()
                    subprocess.run(argv, env=dict(os.environ, **version_plans[version]['environment']), stdout=stream, stderr=subprocess.STDOUT, check=True)
                guard.require_ok()
                assert json.loads(catalogpath.read_text())['passed']
                catalog_data = json.loads(catalogpath.read_text())
                requested = operation_walkers | helper_walkers
                selected = [r for r in catalog_data['walkers'] if r['walker'] in requested]
                assert {r['walker'] for r in selected} == requested, 'An actual requested walker is missing from the compiler catalog'
                catalogs[version] = catalogpath
            select_cache('candidate')
            provision = root / ('formal-provision-access-' + str(ci)); provision.mkdir()
            database = 'accuracy_' + secrets.token_hex(12)
            guard.require_ok(); remote.rpc('start', record=False); guard.require_ok()
            admin(plan, routepath, 'create', database, provision / 'admin.log')
            guard.require_ok()
            server = FormalServer(provision, version_plans['candidate'], prepared, database, remote, route, children)
            guard.require_ok()
            server.start(dict(plan=version_refs['candidate'])); login(server.client, auth, True)
            context = prepared.setup(server.client); prepared.verify(server.client, context, 'setup_verify')
            server.stop(); remote.rpc('stop', record=False)
            private(root / 'private' / ('context-' + str(ci) + '.json'), json.dumps(context))
            for cell in [c for c in plan['cells'] if c['case_id'] == case]:
                guard.require_ok(); activate(app, configs, 'off')
                version = cell['version']; cell_plan = version_plans[version]
                select_cache(version); catalogpath = catalogs[version]
                sample = root / cell['cell_id']; sample.mkdir()
                guard.active_sample = sample
                active = dict(cell=cell, passed=False, status='started', summary=str(sample / 'summary.json'))
                write(root / 'active.json', active)
                write(root/'activity.json',dict(owner=route['owner'],active_cell=cell['cell_id']))
                guard.require_ok(); remote.rpc('start', record=False); guard.require_ok()
                server = FormalServer(sample, cell_plan, prepared, database, remote, route, children)
                guard.require_ok()
                server.start(dict(plan=version_refs[version])); guard.require_ok(); login(server.client, auth)
                prepared.verify(server.client, context, 'pre_verify'); guard.require_ok()
                admin(plan, routepath, 'analyze', database, sample / 'analyze.log')
                guard.require_ok()
                server.stop(); before = remote.rpc('stop', record=False); guard.require_ok()
                activate(app, configs, cell['mode']); guard.require_ok(); after = remote.rpc('start', record=False); guard.require_ok()
                write(sample / 'restart.json', dict(before=before, after=after, no_inspection_after_restart=True, OS_cache_cleared=False))
                ids = []; workflows = []
                guard.require_ok(); server.start(dict(plan=version_refs[version])); guard.require_ok()
                for wi in range(plan['declared']['workflows_per_process']):
                    phase = 'cold' if wi < plan['declared']['cold'] else 'warmup' if wi < plan['declared']['cold'] + plan['declared']['warmup'] else 'evaluation'
                    receipts = []
                    for op in prepared.operations:
                        guard.require_ok()
                        value = prepared.invoke(server.client, op, context, phase=phase)
                        prepared.compare(server.client, op, value, context)
                        record = server.client.requests[-1]
                        ids.append(record['request'])
                        receipts.append(dict(request_id=record['request'], operation_id=op['op_id'],
                            http_ms=record['http_e2e_ms'], business_oracle_passed=True,
                            post_response_drain=record['post_response_drain']))
                    workflows.append(dict(index=wi, phase=phase, business_requests=receipts,
                                          total_http_ms=sum(r['http_ms'] for r in receipts)))
                    write(sample / 'workflow-progress.json', workflows)
                server.stop()
                captures=list(sample.glob('region-predictions.json'))
                assert len(captures)==1, 'Exactly one generation-2 prediction ledger required'
                capture=json.loads(captures[0].read_text())
                assert capture['integrity']['passed'], capture['integrity']
                assert any(e['kind']=='estimate' for e in capture['events']), 'No actual model estimates'
                assert any(e['kind']=='native_labels' for e in capture['events']), 'No actual native labels'
                del capture
                activate(app, configs, 'off'); guard.require_ok()
                guard.require_ok(); server.start(dict(plan=version_refs[version])); prepared.verify(server.client, context, 'post_verify'); guard.require_ok(); server.stop()
                remote.rpc('stop', record=False)
                metrics = load('_effects_metrics', checked(plan['metrics_source'])).summarize(sample, 'off' if cell['mode'] == 'off' else 'always', database)
                evidence = business_evidence(sample, metrics, ids, cell['mode'], case,
                                             json.loads(catalogpath.read_text()),
                                             ({op['walker'] for op in prepared.operations}
                                              | set(prepared.fixture_metadata.get('catalog_helper_walkers', []))))
                catalog_data=json.loads(catalogpath.read_text())
                visit_blocks=[b for w in catalog_data['walkers'] for b in w['blocks']
                              if b['block_id'].startswith('visit-block:')]
                if case in ('erpnext_cost_rollup/larger','openfga_check/larger'):
                    assert visit_blocks, 'The requested visit dependency certificate was not emitted'
                    conditional=any(r.get('kind')=='conditional_visit_graph'
                        for w in catalog_data['walkers'] for r in w['regions'].values())
                    scopes=evidence['mechanism']['scopes']
                    submitted=[e['native_event'] for e in evidence['job_events'] if e['phase']=='submitted']
                    if cell['mode']!='off' and (not conditional or cell['mode']=='adaptive'):
                        assert len(submitted)==len(ids), 'Expected one whole block/region job per native request'
                        assert sum(s['counts']['completed'] for s in scopes)>0, 'No actual whole-result publication'
                    if conditional and cell['mode']=='adaptive':
                        traces=[t for s in scopes for t in s['region_traces']]
                        assert len(traces)==len(ids) and all(not t['censored'] and t['trained']>0 for t in traces), 'Native visit feedback incomplete'
                        if plan['declared']['warmup']:
                            assert any(max(e.get('visit_samples',{}).values(),default=0)>=16 for e in submitted), 'No learned transition used after repeated workflow'
                    evidence['mechanism']['visit_dependencies']=dict(
                        certified_blocks=len(visit_blocks),conditional_region=conditional,
                        actual_submitted_instances=len(submitted),
                        actual_region_instances=len({e['sql_region_instance_id'] for e in submitted if e.get('sql_region_instance_id')}),
                        native_feedback_checked=conditional and cell['mode']=='adaptive')
                elif case.startswith('deep/'):
                    business_names={op['walker'] for op in prepared.operations}
                    for w in catalog_data['walkers']:
                        if w['walker'] in business_names:assert len(w['blocks'])==1, 'Deep lost its single certified block'
                if cell['mode'] == 'off':
                    assert all(r['post_response_drain']['observed_pool_futures'] == 0
                               for w in workflows for r in w['business_requests'])
                write(sample / 'metrics.json', metrics); write(sample / 'block-evidence.json', evidence)
                summary = dict(prediction_capture=ref(captures[0]), passed=evidence['mechanism']['passed'], cell=cell, workflows=workflows, catalog=ref(catalogpath),
                    database=database, source=prepared.public_metadata(), metrics=ref(sample / 'metrics.json'),
                    block_evidence=ref(sample / 'block-evidence.json'), native_and_physical_oracles_passed=True,
                    request_role_counts=evidence['request_role_counts'],
                    mechanism=evidence['mechanism'],
                    business_request_metrics=[r for r in metrics['request_metrics'] if str(r['server_generation']) == '2'],
                    instrumentation='Common real wire/job counters and compact block catalogs; no production or benchmark wait added; post-response drain separate.')
                write(sample / 'summary.json', summary)
                if not summary['passed']:
                    raise AssertionError('Native results/timings retained; certified prefetch mechanism failed')
                closed = dict(owner=remote.reservation['owner'], sample=str(sample.resolve()),
                    measurement_finished=True, services_stopped=server.process is None,
                    HTTP_active=False, summary=ref(sample/'summary.json'))
                write(sample/'closed.json', closed)
                write(root/'activity.json',dict(owner=route['owner'],active_cell=None))
                archive_dir=root/(sample.name+'-archive')
                def before_transfer(n):
                    guard.require_ok()
                    cap=remote.capacity(); resources=plan['resources']
                    assert n<=resources['per_cell_archive_cap']
                    assert cap['archive_bytes']-remote_initial['archive_bytes']+n<=resources['remote_archive_cap']
                    assert cap['PG_bytes']-remote_initial['PG_bytes']<=resources['remote_PG_delta_cap']
                    assert cap['free_bytes']-n>=resources['remote_free_floor']
                archive=preserve_cell(sample, sample/'closed.json', plan['reservation']['path'], archive_dir,
                    max_archive_bytes=plan['resources']['per_cell_archive_cap'],
                    remote_floor_bytes=plan['resources']['remote_free_floor'],
                    before_transfer=before_transfer)
                archive_path=archive_dir/'verified.json'
                release_receipt=release_cell(sample,archive_path,root,remote.reservation['owner'],
                    root=root,cell_id=cell['cell_id'])
                write(sample/'release-receipt.json',release_receipt)
                guard.active_sample = None
                write(root/'activity.json',dict(owner=route['owner'],active_cell=None))
                capacity = remote.capacity()
                assert capacity['PG_bytes'] - remote_initial['PG_bytes'] <= plan['resources']['remote_PG_delta_cap']
                assert capacity['archive_bytes']-remote_initial['archive_bytes']<=plan['resources']['remote_archive_cap']
                assert capacity['free_bytes'] > plan['resources']['remote_free_floor']
                retained = sum(tree(p) for p in root.glob('formal-cell-*') if p.is_dir())
                assert retained <= plan['resources']['retained_status_maps_cap'], 'Retained cell evidence cap'
                guard.require_ok()
                index['rows'].append(dict(cell_id=cell['cell_id'], passed=True,
                    summary=ref(sample/'summary.json'), archive=ref(archive_path),
                    release=ref(sample/'release-receipt.json')))
                write(root/'index.json', index); active=None
                print(json.dumps(dict(completed=len(index['rows']), total=len(plan['cells']), cell=cell['cell_id'],
                    mechanism_passed=True, native_declines=evidence['mechanism']['native_declines_total'])), flush=True)
        index['passed'] = True
    except BaseException as error:
        index['error'] = type(error).__name__ + ': ' + str(error)
        index['active_failed'] = active
        raise
    finally:
        guard.done.set(); watcher.join(timeout=3); errors = []
        for child in children:
            try:
                if child is not tunnel:
                    if child.poll() is None:
                        child.terminate()
                    child.wait(timeout=90)
            except Exception as error:
                errors.append(type(error).__name__)
        try:
            stop = remote.rpc('stop', record=False)
        except Exception as error:
            stop = None; errors.append(type(error).__name__)
        if tunnel is not None:
            if tunnel.poll() is None:
                tunnel.terminate()
            tunnel.wait(timeout=30)
        log.close(); subprocess.Popen = original_popen
        mismatches = []
        for source in sources:
            try:
                checked(source)
            except Exception:
                mismatches.append(source['path'])
        index.update(stopped=stop, tunnel_exit=None if tunnel is None else tunnel.returncode,
            owned_processes=[dict(pid=p.pid, exit_code=p.returncode) for p in children],
            source_after_passed=not mismatches, source_mismatches=mismatches,
            cleanup_errors=errors, guard_error=guard.error, no_DROP=True)
        if errors or mismatches or guard.error:
            index['passed'] = False
        write(root / 'index-final.json', index)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--plan', required=True, type=Path)
    run(p.parse_args().plan)
