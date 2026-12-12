"""Thin reuse of the accepted native Jac benchmark, without DB lifecycle actions.

The outer comparison controller owns PostgreSQL, authentication, process order,
timeouts and source binding. Importing this file does not import Jac, compile an
application, connect to a database, or start any service.
"""
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
EXEC = ROOT / 'reproduction/ttg-cost-model-accuracy-20261203/execution'
ACCEPTED = ROOT / 'reproduction/ttg-complete-benchmark-20261209'
EXTERNAL = ROOT / 'jaseci_external_tools'


def ref(path):
    path = Path(path).resolve()
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def _module(name, path):
    if name in sys.modules:
        module = sys.modules[name]
        assert Path(module.__file__).resolve() == Path(path).resolve()
        return module
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def bind_case(case_id, seed=42):
    import importlib
    assert seed == 42
    for path in (ROOT, EXTERNAL, EXEC):
        if str(path) not in sys.path: sys.path.insert(0, str(path))
    parts=case_id.split('/')
    assert parts[-1]=='larger'
    if parts[0]=='deep':
        assert len(parts)==3
        from deep_visit_suite.prepare import adapter
        return adapter(parts[1],'larger',seed),parts[1],'deep'
    assert len(parts)==2 and parts[0] in ('openmrs_concept_set','keycloak_attribute_inheritance','erpnext_cost_rollup','openfga_check')
    module=importlib.import_module('conditional_business_suite.'+parts[0]+'.prepare')
    return module.adapter(parts[0],'larger',seed),parts[0],'conditional'


def prepare_case(case_id, directory, seed=42):
    directory=Path(directory).resolve()
    assert directory.name.startswith('formal-fixture-') and not directory.exists()
    bound,app,family=bind_case(case_id,seed)
    raw=bound.prepare_case(app,'larger',seed,directory)
    accepted=_module('_reformulator_accepted_adapters',EXEC/'adapters.py')
    return accepted.Prepared(dict(case_id=case_id,app=app,family=family,scale='larger'),
        directory,raw['environment'],raw['fixture_metadata'],raw['operations'],
        bound.setup,bound.verify,lambda client,op,envelope,context:bound.compare(client,op,envelope))


def mode_settings(mode):
    """Current Base/Adaptive flags; not the superseded Beta admission mode."""
    if mode not in ('off', 'base', 'adaptive', 'adaptive-wait'):
        raise ValueError(mode)
    return dict(topology_index=True, prefetch_limit=2048, prefetch_workers=1,
                cross_root_resolve=True, async_prefetch='thread',
                prefetching='none' if mode == 'off' else 'ttg_dependency',
                ttg_fused_sql=mode != 'off', ttg_background_sql=mode != 'off',
                ttg_prefetch_model='always', ttg_sqlregion_prediction=mode in ('adaptive','adaptive-wait'),
                ttg_block_wait=mode == 'adaptive-wait')


def write_mode_config(path, mode, jwt_secret):
    """Fresh private config. Reuse one NEW case JWT across that case's arms."""
    path = Path(path)
    assert len(jwt_secret) >= 32
    lines = ['[project]', 'name="visitweave-block-wait"',
             'entry-point="server.jac"', '[run]']
    lines += [key + '=' + json.dumps(value) for key, value in mode_settings(mode).items()]
    lines += ['[serve]', 'profile=false', '[scale.jwt]',
              'secret=' + json.dumps(jwt_secret), 'algorithm="HS256"', 'exp_delta_days=1']
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        stream.write('\n'.join(lines) + '\n')
    return path


def activate_config(source_dir, path, allowed_configs):
    path = Path(path).resolve()
    allowed = {Path(p).resolve() for p in allowed_configs}
    assert path in allowed
    link = Path(source_dir) / 'jac.toml'
    if link.is_symlink():
        assert link.resolve() in allowed
        link.unlink()
    else:
        assert not link.exists()
    link.symlink_to(path)


def make_version_plan(template, runtime_source, cache_root):
    """Reuse exact native wire/job/control observers from a bound prior plan.

    This returns a dictionary; the caller must write/hash it before start().
    No old reservation/database/context/source fixture is copied.
    """
    if isinstance(template, (str, Path)):
        template = json.loads(Path(template).read_text())
    names = ('launch_argv', 'python_paths', 'observer_installers', 'control_module',
             'metrics_source', 'environment')
    value = {key: deepcopy(template[key]) for key in names}
    cache_root = Path(cache_root).resolve()
    value['environment'].update(
        TTG_RUNTIME_SOURCE=str(Path(runtime_source).resolve()),
        TTG_RUNTIME_CACHE=str(cache_root / 'runtime'),
        TTG_CACHE_DIR=str(cache_root / 'compiler'),
        TMPDIR=str(cache_root / 'tmp'))
    value['service_entrypoint'] = ref(ACCEPTED / 'serve.py')
    return value


def make_server(sample, version_plan, prepared, database, remote, route, children):
    """Existing native server; remote only needs connection_url/reservation."""
    sys.path.insert(0, str(EXEC))
    # Existing FormalServer uses the execution directory's 'run' support module.
    # Fail explicitly if a controller previously imported an unrelated run.py.
    existing = sys.modules.get('run')
    if existing is not None:
        assert Path(existing.__file__).resolve() == (EXEC / 'run.py').resolve()
    from formal_server import FormalServer
    return FormalServer(Path(sample), version_plan, prepared, database, remote, route, children)


def login(client, auth, register=False):
    if register:
        client.post('/user/register', dict(
            identities=[dict(type='username', value=auth['username'])],
            credential=dict(type='password', password=auth['password'])))
    value = client.post('/user/login', dict(
        identity=dict(type='username', value=auth['username']),
        credential=dict(type='password', password=auth['password'])))
    client.token = value.get('data', value)['token']


def run_workflows(server, prepared, context, *, cold=1, warmup=2, evaluation=3,
                  check=None, progress=None):
    """HTTP read-all-body timer + excluded JSON parse/oracle/postresponse drain.

    Counts are explicit caller inputs. Returned rows retain every request and
    postresponse drain. No output is silently dropped or retried here.
    """
    assert cold >= 0 and warmup >= 0 and evaluation > 0
    workflows = []
    for wi in range(cold + warmup + evaluation):
        phase = 'cold' if wi < cold else 'warmup' if wi < cold + warmup else 'evaluation'
        requests = []
        for op in prepared.operations:
            if check is not None:
                check()
            envelope = prepared.invoke(server.client, op, context, phase=phase)
            prepared.compare(server.client, op, envelope, context)
            row = server.client.requests[-1]
            requests.append(dict(request_id=row['request'], operation_id=op['op_id'],
                http_ms=row['http_e2e_ms'], business_oracle_passed=True,
                post_response_drain=row['post_response_drain'],
                post_response_drain_wall_ms=(row['drain_end_ns']-row['drain_start_ns'])/1e6))
        workflows.append(dict(index=wi, phase=phase, business_requests=requests,
                              total_http_ms=sum(row['http_ms'] for row in requests)))
        if progress is not None:
            progress(workflows)
    return workflows


def _write(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n')


def compile_catalog(prepared, version_plan, output, *, timeout, check=None):
    """Actual compiler helper, outside the business timer. Caller serializes it."""
    output = Path(output)
    assert not output.exists()
    argv = version_plan['launch_argv'] + [str(ACCEPTED / 'catalog.py'),
        '--source', str(prepared.source_dir / 'server.jac'), '--output', str(output)]
    for name in sorted(({op['walker'] for op in prepared.operations} | set(prepared.fixture_metadata.get('catalog_helper_walkers', [])))):
        argv += ['--walker', name]
    if check is not None:
        check()
    with output.with_suffix('.log').open('x') as stream:
        result = subprocess.run(argv, env=dict(os.environ, **version_plan['environment']),
                                stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
    assert result.returncode == 0, 'Native compiler catalog failed; see preserved log'
    value = json.loads(output.read_text())
    assert value['passed']
    return ref(output)


def provision(remote, version_plan, prepared, sample, database, *, route, children,
              version_plan_ref, configs, auth, admin, check=None):
    """Create/seed ONE new case DB and stop this task-owned PG afterwards.

    admin(action, database, log_path) is supplied by the task controller so this
    function never reads an old study's credentials or reservation. admin must
    target the same task-owned remote instance as remote.rpc().
    """
    sample = Path(sample)
    sample.mkdir(mode=0o700)
    assert sample.name.startswith('formal-provision-')
    status = remote.rpc('status', record=False)
    assert status['pg_status'] == 3 and not status['pidfile_exists']
    activate_config(prepared.source_dir, configs['off'], configs.values())
    server = None
    result = {'passed': False, 'database': database, 'stage': 'provision'}
    try:
        if check is not None: check()
        remote.rpc('start', record=False)
        if check is not None: check()
        admin('create', database, sample / 'admin-create.log')
        if check is not None: check()
        server = make_server(sample, version_plan, prepared, database, remote, route, children)
        server.start({'plan': version_plan_ref})
        login(server.client, auth, register=True)
        context = prepared.setup(server.client)
        validation = prepared.verify(server.client, context, 'setup_verify')
        result.update(passed=True, setup_validation=validation)
        return context
    except BaseException as error:
        result['error'] = type(error).__name__ + ': ' + str(error)
        raise
    finally:
        cleanup_errors = []
        try:
            if server is not None: server.stop()
        except BaseException as error:
            cleanup_errors.append('server: ' + type(error).__name__ + ': ' + str(error))
        try:
            result['stopped'] = remote.rpc('stop', record=False)
        except BaseException as error:
            cleanup_errors.append('PG: ' + type(error).__name__ + ': ' + str(error))
        result['cleanup_errors'] = cleanup_errors
        if cleanup_errors: result['passed'] = False
        _write(sample / 'provision-result.json', result)
        if cleanup_errors and sys.exc_info()[0] is None:
            raise RuntimeError('Provision cleanup failed; see provision-result.json')


def _summarize(sample, version_plan, prepared, mode, ids, catalog):
    """Use the accepted metrics and evidence functions without changing counters."""
    metrics_ref = version_plan['metrics_source']
    assert ref(metrics_ref['path']) == metrics_ref
    # Its accounting imports are supplied by the bound observer Python paths.
    for path in reversed(version_plan['python_paths']):
        if path not in sys.path: sys.path.insert(0, path)
    metrics_module = _module('_reformulator_accepted_metrics', Path(metrics_ref['path']))
    sys.path.insert(0, str(ACCEPTED))
    evidence_module = _module('_reformulator_accepted_evidence', ACCEPTED / 'run.py')
    metrics = metrics_module.summarize(sample, 'off' if mode == 'off' else 'always',
                                       version_plan['_comparison_database'])
    evidence = evidence_module.business_evidence(sample, metrics, ids, mode,
        prepared.case['case_id'], catalog, ({op['walker'] for op in prepared.operations} | set(prepared.fixture_metadata.get('catalog_helper_walkers', []))))
    return metrics, evidence


def run_one_cell(remote, version_plan, prepared, sample, database, *, mode, route,
                 children, version_plan_ref, configs, auth, context, admin,
                 catalog_ref, counts, cell, check=None):
    """Native Off/Adaptive cell with the accepted restart and verification order.

    One cold + explicit warmup/evaluation workflows. Before measuring: fresh Off
    preverification and ANALYZE, stop app/owned PG, restart PG, fresh business
    process. The preserved auth token avoids adding a warm-up login DB query
    after the final restart. Postverify is a separate Off process. The caller
    supplies pilot-derived process/HTTP deadlines via its guards and client.
    """
    assert mode in ('off', 'base', 'adaptive')
    assert set(counts) == {'cold', 'warmup', 'evaluation'}
    sample = Path(sample); sample.mkdir(mode=0o700)
    assert sample.name.startswith('formal-cell-')
    assert ref(catalog_ref['path']) == catalog_ref
    catalog = json.loads(Path(catalog_ref['path']).read_text())
    status = remote.rpc('status', record=False)
    assert status['pg_status'] == 3 and not status['pidfile_exists']
    summary = dict(passed=False, cell=cell, mode=mode, database=database,
                   started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                   catalog=catalog_ref, source=prepared.public_metadata(), workflows=[])
    server = None
    try:
        if check is not None: check()
        activate_config(prepared.source_dir, configs['off'], configs.values())
        remote.rpc('start', record=False)
        if check is not None: check()
        server = make_server(sample, version_plan, prepared, database, remote, route, children)
        server.start({'plan': version_plan_ref})
        login(server.client, auth)
        prepared.verify(server.client, context, 'pre_verify')
        if check is not None: check()
        admin('analyze', database, sample / 'analyze.log')
        server.stop()
        before = remote.rpc('stop', record=False)
        if check is not None: check()
        activate_config(prepared.source_dir, configs[mode], configs.values())
        after = remote.rpc('start', record=False)
        _write(sample / 'restart.json', dict(before=before, after=after,
            no_inspection_after_restart=True, OS_cache_cleared=False))
        if check is not None: check()
        server.start({'plan': version_plan_ref})
        summary['business_pid'] = server.process.pid
        def progress(rows):
            summary['workflows'] = rows
            _write(sample / 'workflow-progress.json', rows)
        summary['workflows'] = run_workflows(server, prepared, context, **counts,
                                            check=check, progress=progress)
        server.stop()
        activate_config(prepared.source_dir, configs['off'], configs.values())
        if check is not None: check()
        server.start({'plan': version_plan_ref})
        prepared.verify(server.client, context, 'post_verify')
        server.stop()
        remote.rpc('stop', record=False)
        ids = [r['request_id'] for w in summary['workflows'] for r in w['business_requests']]
        metric_plan = dict(version_plan, _comparison_database=database)
        metrics, evidence = _summarize(sample, metric_plan, prepared, mode, ids, catalog)
        if mode == 'off':
            assert all(r['post_response_drain']['observed_pool_futures'] == 0
                       for w in summary['workflows'] for r in w['business_requests'])
        wait_rows=[]
        for scope in evidence.get('native_scopes', []):
            bg=scope['summary']['fusion'].get('background_sql')
            if bg is not None:
                expected=cell['arm']=='jac-adaptive-wait'
                assert bg.get('block_wait_enabled') is expected, 'Native wait setting mismatch'
                wait_rows.append(dict(request_id=scope['origin_request_id'], **{
                    key:bg.get(key) for key in ('block_wait_enabled','block_wait_count',
                    'block_wait_ns','block_wait_ready','block_wait_fallback')}))
        if mode!='off':
            assert wait_rows, 'Missing native block wait setting evidence'
        summary['block_wait_evidence']=wait_rows
        _write(sample / 'metrics.json', metrics)
        _write(sample / 'block-evidence.json', evidence)
        summary.update(passed=evidence['mechanism']['passed'],
            metrics=ref(sample / 'metrics.json'), block_evidence=ref(sample / 'block-evidence.json'),
            request_role_counts=evidence['request_role_counts'], mechanism=evidence['mechanism'],
            business_request_metrics=[r for r in metrics['request_metrics']
                                      if str(r['server_generation']) == '2'],
            native_and_physical_oracles_passed=True,
            instrumentation='Accepted wire/job observation included in HTTP; JSON parse, oracle and drain outside HTTP. SENT statements and ReadyForQuery are separate metrics; neither is relabeled RTT.')
        assert summary['passed']
        return summary
    except BaseException as error:
        summary.update(passed=False, error=type(error).__name__ + ': ' + str(error))
        raise
    finally:
        cleanup_errors = []
        try:
            if server is not None: server.stop()
        except BaseException as error:
            cleanup_errors.append('server: ' + type(error).__name__ + ': ' + str(error))
        try:
            summary['stopped'] = remote.rpc('stop', record=False)
        except BaseException as error:
            cleanup_errors.append('PG: ' + type(error).__name__ + ': ' + str(error))
        summary['cleanup_errors'] = cleanup_errors
        if cleanup_errors: summary['passed'] = False
        summary['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        _write(sample / 'summary.json', summary)
        if cleanup_errors and sys.exc_info()[0] is None:
            raise RuntimeError('Native cell cleanup failed; see summary.json')
