"""JS/Sequelize cell driver sharing the native fixture and verification protocol.

No database action occurs on import. The parent controller owns the dedicated
remote instance, source binding, rotated schedule and resource/deadline guard.
"""
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.error
import urllib.request
from uuid import UUID

import jac_side

HERE = Path(__file__).resolve().parent


def _write(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n')


def _free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def _get_json(port, path, timeout=60):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=timeout) as response:
        assert response.status == 200
        return json.loads(response.read())


def _jdrive_compare(prepared, envelope, context):
    """Business-only comparison; no fabricated Jac transport metadata.

    UUID strings are normalized because node-postgres emits hyphenated UUIDs
    while Jac jid emits 32 hex digits. All remaining values and order are exact.
    """
    path = jac_side.ROOT / 'reproduction/ttg-sqlblock-performance-20261203/jdrive_fixture.py'
    spec = importlib.util.spec_from_file_location('_comparison_jdrive_expected', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fixture = json.loads((prepared.source_dir / 'dataset/fixture.json').read_text())
    expected = module.jdrive_expected(fixture, context['mapping'])['reports']
    assert set(envelope) == {'reports'} and len(envelope['reports']) == 1
    report = envelope['reports'][0]
    assert set(report) == {'id', 'entries'}
    actual = {'id': UUID(report['id']).hex, 'entries': []}
    for row in report['entries']:
        assert set(row) == {'id', 'name', 'depth', 'path'}
        actual['entries'].append(dict(row, id=UUID(row['id']).hex))
    assert [actual] == expected, 'JS JDrive business output differs from native edge-derived oracle'


class JSProcess:
    def __init__(self, sample, *, app_directory, workload, actor, jwt_secret, expected_token,
                 database_url, children, node='node', environment=None,
                 server_source=None, startup_timeout=300, request_timeout=300,
                 control_timeout=60):
        self.sample = Path(sample)
        self.port = _free_port()
        self.node = node
        self.children = children
        self.server_source = Path(server_source or HERE / 'js/server.js').resolve()
        self.environment = dict(os.environ, **(environment or {}), DATABASE_URL=database_url)
        self.startup_timeout = startup_timeout
        self.request_timeout = request_timeout
        self.control_timeout = control_timeout
        self.process = None
        self.log = None
        self.requests = []
        self.config = dict(app_directory=str(Path(app_directory).resolve()), workload=workload,
                           actor=str(UUID(actor)), jwt_secret=jwt_secret,
                           expected_token=expected_token, port=self.port)

    def start(self, check=None):
        assert self.process is None
        private = self.sample / 'private'
        private.mkdir(mode=0o700)
        config_path = private / 'js-config.json'
        fd = os.open(config_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream:
            json.dump(self.config, stream)
        self.environment['VW_SERVICE_CONFIG'] = str(config_path)
        self.log = (self.sample / 'js-server.log').open('x')
        if check is not None: check()
        argv = [self.node, str(self.server_source)]
        self.process = subprocess.Popen(argv, env=self.environment,
            stdout=self.log, stderr=subprocess.STDOUT, cwd=self.config['app_directory'])
        self.children.append(self.process)
        _write(self.sample / 'js-process.json', dict(pid=self.process.pid, argv=argv,
            started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            app_directory=self.config['app_directory'], server_source=jac_side.ref(self.server_source),
            port=self.port, credentials_omitted=True))
        deadline = time.monotonic() + self.startup_timeout
        while time.monotonic() < deadline:
            if check is not None: check()
            if self.process.poll() is not None:
                raise RuntimeError('JS server exited before readiness; log preserved')
            try:
                value = _get_json(self.port, '/ready', timeout=1)
                assert value['ready'] and value['pid'] == self.process.pid
                return
            except (OSError, urllib.error.URLError):
                time.sleep(.1)
        raise TimeoutError('JS server startup exceeded declared timeout')

    def metrics(self):
        return _get_json(self.port, '/metrics', self.control_timeout)

    def request(self, body, token, *, phase, operation_id):
        rid = 'js:' + str(len(self.requests))
        data = json.dumps(body).encode()
        request = urllib.request.Request(f'http://127.0.0.1:{self.port}/workflow',
            data=data, headers={'Content-Type': 'application/json', 'X-Request-ID': rid,
                                'Authorization': 'Bearer ' + token})
        row = dict(request_id=rid, phase=phase, operation_id=operation_id, input=body,
                   response_completed=False, business_oracle_passed=False)
        wall_start = time.time(); start = time.perf_counter_ns()
        try:
            try:
                with urllib.request.urlopen(request, timeout=self.request_timeout) as response:
                    raw = response.read(); status = response.status
            except urllib.error.HTTPError as error:
                raw = error.read(); status = error.code
            end = time.perf_counter_ns()
            row.update(start_ns=start, end_ns=end, http_ms=(end-start)/1e6,
                       wall_start=wall_start, wall_end=time.time(), status=status,
                       response_completed=True)
            body_path = self.sample / ('js-response-' + rid.replace(':', '-') + '.bin')
            body_path.write_bytes(raw)
            row['raw_response'] = dict(jac_side.ref(body_path), bytes=len(raw))
            # The completed-body timer stops before all parsing/control/oracle work.
            envelope = json.loads(raw)
            control_start = time.perf_counter_ns()
            metrics = self.metrics()
            control_end = time.perf_counter_ns()
            assert metrics['pending'] == 0 and metrics['background_jobs'] == 0
            observed = [r for r in metrics['records'] if r['request'] == rid]
            assert len(observed) == 1
            observed = observed[0]
            assert observed['pending_queries'] == 0
            row.update(server_record=observed,
                post_response_drain=dict(pending=0, observed_pool_futures=0, background_jobs=0,
                    control_ms=(control_end-control_start)/1e6,
                    scope='Post-response observation only; JS awaited all business promises before response.'),
                post_response_drain_wall_ms=(control_end-control_start)/1e6,
                sql_driver_calls=len(observed['queries']),
                sql_command_results=sum(len(q.get('results', [])) for q in observed['queries']),
                ready_for_query_messages=observed['ready_for_query'],
                database_received_bytes=observed['database_received_bytes'])
            assert status == 200 and observed['passed'] and not envelope.get('error')
            assert all(q.get('error') is None and q.get('elapsed_ms') is not None
                       for q in observed['queries'])
            return envelope, row
        except BaseException as error:
            row.update(error=type(error).__name__ + ': ' + str(error),
                       elapsed_until_failure_ms=(time.perf_counter_ns()-start)/1e6)
            raise
        finally:
            self.requests.append(row)
            with (self.sample / 'js-http-receipts.jsonl').open('a') as stream:
                stream.write(json.dumps(row) + '\n')
            _write(self.sample / 'js-requests.json', self.requests)

    def stop(self):
        if self.process is None: return
        process = self.process
        if process.poll() is None:
            process.terminate()
        code = process.wait(timeout=90)
        self.log.close(); self.process = None
        _write(self.sample / 'js-stopped.json', dict(pid=process.pid, exit_code=code,
            finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            sequelize_close_acknowledged=code == 0))
        assert code == 0, 'JS shutdown failed; preserve all evidence'


def run_one_cell(remote, version_plan, prepared, sample, database, *, arm, route,
                 children, version_plan_ref, configs, auth, context, admin,
                 app_directory, workload, jwt_secret, counts, cell, check=None,
                 node='node', environment=None, server_source=None,
                 startup_timeout=300, request_timeout=300, control_timeout=60):
    """New JS process, identical shared fixture, native pre/post full-state oracle.

    The parent must supply the original or tool-generated app_directory and bind
    its provenance. This function never synthesizes or edits transformed code.
    """
    assert arm in ('sequelize_original', 'reformulator')
    assert workload == prepared.case['case_id']
    assert set(counts) == {'cold', 'warmup', 'evaluation'}
    assert counts['cold'] >= 0 and counts['warmup'] >= 0 and counts['evaluation'] > 0
    sample = Path(sample); sample.mkdir(mode=0o700)
    assert sample.name.startswith('formal-cell-')
    status = remote.rpc('status', record=False)
    assert status['pg_status'] == 3 and not status['pidfile_exists']
    summary = dict(passed=False, arm=arm, cell=cell, database=database,
        source=prepared.public_metadata(), app_directory=str(Path(app_directory).resolve()),
        started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), workflows=[])
    native = js = None
    try:
        if check is not None: check()
        jac_side.activate_config(prepared.source_dir, configs['off'], configs.values())
        remote.rpc('start', record=False)
        if check is not None: check()
        native = jac_side.make_server(sample, version_plan, prepared, database, remote, route, children)
        native.start({'plan': version_plan_ref})
        jac_side.login(native.client, auth)
        prepared.verify(native.client, context, 'pre_verify')
        if check is not None: check()
        admin('analyze', database, sample / 'analyze.log')
        native.stop()
        before = remote.rpc('stop', record=False)
        if check is not None: check()
        after = remote.rpc('start', record=False)
        _write(sample / 'restart.json', dict(before=before, after=after,
            no_inspection_after_restart=True, OS_cache_cleared=False))
        js = JSProcess(sample, app_directory=app_directory, workload=workload,
            actor=context['root'], jwt_secret=jwt_secret, expected_token=native.client.token,
            database_url=remote.connection_url(route['local_port'], database), children=children,
            node=node, environment=environment, server_source=server_source,
            startup_timeout=startup_timeout, request_timeout=request_timeout,
            control_timeout=control_timeout)
        js.start(check)
        summary['business_pid'] = js.process.pid
        total = sum(counts.values())
        for wi in range(total):
            phase = ('cold' if wi < counts['cold'] else 'warmup'
                     if wi < counts['cold'] + counts['warmup'] else 'evaluation')
            rows = []
            for op in prepared.operations:
                if check is not None: check()
                from suite_bridge import request_body, compare
                body=request_body(workload,op,context)
                envelope,row=js.request(body,native.client.token,phase=phase,operation_id=op['op_id'])
                compare(workload,envelope,op,context)
                row['business_oracle_passed'] = True
                rows.append(row)
                _write(sample / 'js-requests.json', js.requests)
            summary['workflows'].append(dict(index=wi, phase=phase, business_requests=rows,
                total_http_ms=sum(r['http_ms'] for r in rows)))
            _write(sample / 'workflow-progress.json', summary['workflows'])
        metrics = js.metrics()
        assert metrics['pending'] == 0 and metrics['background_jobs'] == 0
        assert len(metrics['records']) == total * len(prepared.operations)
        _write(sample / 'js-metrics.json', metrics)
        js.stop()
        if check is not None: check()
        native.start({'plan': version_plan_ref})
        prepared.verify(native.client, context, 'post_verify')
        native.stop()
        remote.rpc('stop', record=False)
        summary.update(passed=True, native_and_physical_oracles_passed=True,
            metrics=jac_side.ref(sample / 'js-metrics.json'), requests=jac_side.ref(sample / 'js-requests.json'),
            instrumentation='HTTP until complete response body. Parse/oracle/metrics inspection excluded. All SQL promises awaited before response; no JS background worker. Driver query calls, command results, ReadyForQuery messages and received bytes reported separately, never renamed RTT.',
            uuid_comparison='UUID string representation normalized only; remaining output fields/order exact.')
        return summary
    except BaseException as error:
        summary.update(passed=False, error=type(error).__name__ + ': ' + str(error))
        raise
    finally:
        import sys
        cleanup_errors = []
        for name, server in (('JS', js), ('Jac verifier', native)):
            try:
                if server is not None: server.stop()
            except BaseException as error:
                cleanup_errors.append(name + ': ' + type(error).__name__ + ': ' + str(error))
        try:
            summary['stopped'] = remote.rpc('stop', record=False)
        except BaseException as error:
            cleanup_errors.append('PG: ' + type(error).__name__ + ': ' + str(error))
        summary['cleanup_errors'] = cleanup_errors
        if cleanup_errors: summary['passed'] = False
        summary['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        _write(sample / 'summary.json', summary)
        if cleanup_errors and sys.exc_info()[0] is None:
            raise RuntimeError('JS cell cleanup failed; see summary.json')
