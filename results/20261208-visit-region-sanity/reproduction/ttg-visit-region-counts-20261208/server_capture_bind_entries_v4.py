"""Server-side count capture hooks for the isolated 34-workflow diagnostic.

This wraps ServingApp.dispatch outside the normal request-context middleware,
so the observer scope remains active through the handler and context teardown.
The client controls each operation identity through a private sample-local
metadata file keyed to the existing X-TTG-Perf-Request ID. No body or token is
read or copied here.
"""
from __future__ import annotations

import atexit
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import threading

HERE = Path(__file__).resolve().parent
_observer = None
_finished = False
_finish_lock = threading.Lock()


def _load_count_observer():
    path = HERE / 'observer_bind_entries_capture_v4.py'
    spec = importlib.util.spec_from_file_location('_ttg_complete_counts_bind_capture_v4', path)
    if spec is None or spec.loader is None:
        raise ImportError('Unable to bind exact count observer source')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def install():
    global _observer
    if _observer is not None:
        raise RuntimeError('Count observer already installed in this server process')

    planner = importlib.import_module('jaclang.data.query_planner')
    Session = importlib.import_module('jaclang.server.session').Session
    BackgroundSQLRun = importlib.import_module('jaclang.runtime.ttg_access_plan').BackgroundSQLRun
    ServingApp = importlib.import_module('jaclang.server.serving.app').ServingApp
    count_module = _load_count_observer()
    _observer = count_module.install(planner, Session,
                                     background_run_class=BackgroundSQLRun)

    # Preserve the existing job observer/drain seam and copy only immutable
    # public identifiers. This is submission provenance, never a cache hit.
    access_plan=importlib.import_module('jaclang.runtime.ttg_access_plan')
    original_submit=access_plan.background_job_submitted
    def submitted(future,event):
        result=original_submit(future,event)
        identity=_observer._context.get()
        if identity is not None:
            _observer._emit(dict(kind='visit_job_submitted',**identity,
                job={k:event.get(k) for k in ('job_id','sql_region_id','sql_region_instance_id','sql_block_id','sql_block_instance_id')}))
        return result
    access_plan.background_job_submitted=submitted

    original_dispatch = ServingApp.dispatch

    async def count_scoped_dispatch(app, request):
        path = getattr(getattr(request, 'url', None), 'path', '')
        request_id = request.headers.get('X-TTG-Perf-Request')
        if request.method != 'POST' or not str(path).startswith('/walker/') or not request_id:
            return await original_dispatch(app, request)

        sample = Path(os.environ['TTG_PERF_DIR'])
        generation = os.environ['TTG_PERF_SERVER_GENERATION']
        identity_path = sample / f'count-current-identity-g{generation}.json'
        if sample.is_symlink() or identity_path.is_symlink():
            raise RuntimeError('Count identity path must not contain a symlink')
        if not identity_path.exists():
            return await original_dispatch(app, request)
        if not sample.is_dir():
            raise RuntimeError('Count identity path must be an owned regular file')
        identity_path = identity_path.resolve(strict=True)
        if identity_path.parent != sample.resolve(strict=True):
            raise RuntimeError('Count identity path escaped the active sample')
        row = json.loads(identity_path.read_text())
        if row.get('http_request_id') != request_id:
            return await original_dispatch(app, request)
        identity = row.get('identity')
        if type(identity) is not dict:
            raise ValueError('Matching count request lacks identity metadata')
        if row.get('server_generation') != generation:
            raise ValueError('Count identity generation does not match active server')
        with _observer.workflow_scope(identity):
            # This encloses request-context middleware teardown, so
            # BackgroundSQLRun.close sees the active operation identity.
            return await original_dispatch(app, request)

    ServingApp.dispatch = count_scoped_dispatch
    atexit.register(export_raw)
    return _observer


def export_raw():
    """Write observer-only data once; controller/oracle receipt stays separate."""
    global _finished
    with _finish_lock:
        if _finished or _observer is None:
            return None
        _finished = True
        raw = _observer.export_raw()
        # Setup/provision processes have no scoped count data and need no raw
        # observer artifact. The business controller stores its receipt apart.
        if not raw['events'] and not raw['scope_started']:
            return None
        sample = Path(os.environ['TTG_PERF_DIR']).resolve(strict=True)
        generation = os.environ['TTG_PERF_SERVER_GENERATION']
        target = sample / f'count-observer-raw-g{generation}.json'
        if target.exists() or target.is_symlink():
            raise FileExistsError('Count raw export already exists; preserving prior bytes')
        commit = target.with_name(target.name + '.complete.json')
        if commit.exists() or commit.is_symlink():
            raise FileExistsError('Count raw commit receipt already exists; preserving prior bytes')
        payload = (json.dumps(raw, sort_keys=True, separators=(',', ':')) + '\n').encode()
        payload_sha = hashlib.sha256(payload).hexdigest()
        temp = target.with_name(target.name + '.partial')
        commit_temp = commit.with_name(commit.name + '.partial')
        if temp.exists() or temp.is_symlink() or commit_temp.exists() or commit_temp.is_symlink():
            raise FileExistsError('Count raw export has an unresolved partial from an earlier attempt')
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream:
            stream.write(payload.decode())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, target)
        dir_fd = os.open(sample, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
        commit_payload = (json.dumps(dict(
            schema='ttg-complete-counts-raw-export-commit-v1',
            export_passed=raw.get('bind_attempt_capture_passed') is True,
            raw_name=target.name,
            raw_sha256=payload_sha,
            server_pid=os.getpid(),
        ), sort_keys=True, separators=(',', ':')) + '\n').encode()
        fd = os.open(commit_temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(commit_payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(commit_temp, commit)
        # All request handling and the raw export are complete. Restore outer
        # wrappers first, then bind capture, then the unchanged base observer.
        _observer.uninstall()
        return str(target)
