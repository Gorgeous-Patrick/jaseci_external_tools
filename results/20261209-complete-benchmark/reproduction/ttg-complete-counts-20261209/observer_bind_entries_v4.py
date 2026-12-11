"""Additive, bounded capture of BackgroundSQLRun SQLBlock bind attempts.

Bind attempts are provenance only. They become dynamic SQLBlocks only after a
separate exact native-Access/source-member join proves actual demand.
"""
from __future__ import annotations

import functools
import json
import sys
import threading
from uuid import UUID


MAX_BIND_ATTEMPTS = 250_000


def _primitive_uuid(value):
    if type(value) is UUID:
        return str(value)
    if type(value) is str:
        return value
    return None


def _json_copy(value):
    try:
        return json.loads(json.dumps(value, sort_keys=True, separators=(",", ":")))
    except (TypeError, ValueError, OverflowError):
        return None


def positionless_entry_frame(observer, caller, identity):
    """Assign the observer's normal lazy frame token without inventing a site.

    This is used only when the frozen observer's _frame raises TypeError and an
    exact business Jac frame has no instruction column. A later native Access
    at the same live frame can reuse this invocation token and supply its own
    source-backed read-site proof.
    """
    frame = caller
    candidate = None
    roots = identity.get("business_source_roots")
    if type(roots) is not list:
        return None
    while frame is not None:
        code = frame.f_code
        filename = code.co_filename
        if (type(filename) is str and filename.endswith(".jac")
                and observer._under_business_root(filename, roots)):
            line, end_line, column, end_column, _ = observer._instruction_position(
                code, frame.f_lasti)
            source_line = line if type(line) is int else frame.f_lineno
            if type(source_line) is not int or type(column) is not int:
                candidate = (frame, end_line, end_column)
                break
            # A fully positioned frame would have been returned by the frozen
            # _frame method; do not guess which outer frame caused its failure.
            return None
        frame = frame.f_back
    if candidate is None:
        return None

    frame, end_line, end_column = candidate
    code = frame.f_code
    filename = code.co_filename
    flags = code.co_flags
    if flags & (0x20 | 0x200):  # generator or async generator: identity unknown
        return dict(invocation_id=None, read_site_id=None,
            source_file=__import__("os").path.realpath(filename),
            function=code.co_qualname, source_line=None, source_column=None,
            source_end_line=None, source_end_column=None,
            instruction_offset=frame.f_lasti,
            frame_status="unsupported_suspended_generator",
            frame_identity_method=None)

    import os
    import threading
    tid = threading.get_ident()
    key = id(frame)
    workflow_id = identity["workflow_id"]
    with observer._lock:
        active = observer._frame_ids.setdefault(tid, {})
        token = active.get(key)
        if token is not None and token[0] is not frame:
            token = None
        if token is not None and token[2] not in (None, workflow_id):
            return dict(invocation_id=None, read_site_id=None,
                source_file=os.path.realpath(filename), function=code.co_qualname,
                source_line=None, source_column=None, source_end_line=None,
                source_end_column=None, instruction_offset=frame.f_lasti,
                frame_status="frame_scope_conflict", frame_identity_method=None)
        if token is None:
            observer._frame_seq += 1
            invocation_id = f"{os.getpid()}:frame:{observer._frame_seq}"
            method = "lazy_frame_identity"
        else:
            invocation_id, method = token[1], token[3]
        active[key] = (frame, invocation_id, workflow_id, method)
    return dict(invocation_id=invocation_id, read_site_id=None,
        source_file=os.path.realpath(filename), function=code.co_qualname,
        source_line=None, source_column=None, source_end_line=None,
        source_end_column=None, instruction_offset=frame.f_lasti,
        frame_status="entry_frame_position_unavailable",
        frame_identity_method=method)


class BindEntryCapture:
    def __init__(self, observer, background_run_class, *, max_attempts=MAX_BIND_ATTEMPTS):
        if type(max_attempts) is not int or not 1 <= max_attempts <= MAX_BIND_ATTEMPTS:
            raise ValueError("max_attempts must be in 1..250000")
        if max_attempts > getattr(observer, "max_events", MAX_BIND_ATTEMPTS):
            raise ValueError("bind-attempt limit cannot exceed the observer event cap")
        if not callable(getattr(observer, "_frame", None)) or not callable(
                getattr(observer, "_epoch", None)):
            raise TypeError("the installed count observer must expose frame and epoch identity helpers")
        old = getattr(background_run_class, "_bind_sql_block", None)
        if not callable(old):
            raise TypeError("BackgroundSQLRun must define _bind_sql_block")
        self.observer = observer
        self.background_run_class = background_run_class
        self.max_attempts = max_attempts
        self._old = old
        self._lock = threading.RLock()
        self._attempts = 0
        self._dropped = 0
        self._capture_errors = 0
        self._error_types = {}
        self._encoded = []
        self._active = False
        self._wrapper = None

    @staticmethod
    def _descriptor(run, graph, projection):
        block_id = projection.get("sql_block_id") if type(projection) is dict else None
        access_plan = getattr(graph, "access_plan", None)
        if type(access_plan) is not dict:
            return block_id, None, None
        descriptors = access_plan.get("sql_blocks")
        if type(descriptors) is not dict:
            return block_id, None, None
        descriptor = descriptors.get(block_id) if block_id is not None else None
        descriptor = _json_copy(descriptor) if type(descriptor) is dict else None
        template = None
        if descriptor is not None:
            template = {key: descriptor.get(key) for key in (
                "source_key", "block_id", "kind", "certificate_key", "members")}
        return block_id, descriptor, template

    def _pre(self, run, graph, projection, scope, origin, actor):
        identity = self.observer._context.get()
        if type(identity) is not dict:
            return None
        caller = sys._getframe(2)
        try:
            frame = self.observer._frame(caller, identity)
        except TypeError as exc:
            frame = positionless_entry_frame(self.observer, caller, identity)
            if frame is None:
                self._capture_error("frame", exc)
                frame = {"frame_capture_status": type(exc).__name__}
        except BaseException as exc:
            self._capture_error("frame", exc)
            frame = {"frame_capture_status": type(exc).__name__}
        try:
            epoch = self.observer._epoch(run.mem._query_cache)
        except BaseException as exc:
            self._capture_error("epoch", exc)
            epoch = None
        with self.observer._lock:
            native_event_sequence_before = self.observer._seq
        block_id, descriptor, template = self._descriptor(run, graph, projection)
        scope_key = str(id(scope))
        return dict(workflow_identity=_json_copy(identity),
            business_frame=_json_copy(frame),
            operation_id=identity.get("operation_id"),
            projection_sql_block_id=block_id,
            descriptor=descriptor, template=template,
            origin_id=_primitive_uuid(origin), actor_id=_primitive_uuid(actor),
            epoch_id=epoch, scope_key=scope_key,
            native_event_sequence_before=native_event_sequence_before)

    def _capture_error(self, label, exc):
        with self._lock:
            self._capture_errors += 1
            key = label + ":" + type(exc).__name__
            self._error_types[key] = self._error_types.get(key, 0) + 1

    def _store(self, event):
        try:
            encoded = json.dumps(event, sort_keys=True, separators=(",", ":"))
        except BaseException as exc:
            self._capture_error("serialize", exc)
            return
        with self._lock:
            self._encoded.append(encoded)

    @staticmethod
    def _post(result):
        if result is None:
            return dict(status="declined", returned_instance_id=None,
                        template_key=None, member_ids=None)
        try:
            bound_id = object.__getattribute__(result, "instance_id")
            template = object.__getattribute__(result, "template")
            template_key = object.__getattribute__(template, "stats_key")
            members = object.__getattribute__(template, "member_ids")
            epoch = object.__getattribute__(result, "epoch")
            origin = object.__getattribute__(result, "origin")
            actor = object.__getattribute__(result, "actor")
            scope_key = object.__getattribute__(result, "scope_key")
            member_ids = list(members) if type(members) in (tuple, list) else None
            if type(bound_id) is not str or type(template_key) is not str:
                raise TypeError("returned bound identity is not a string")
            return dict(status="accepted_binding", returned_instance_id=bound_id,
                template_key=template_key, member_ids=member_ids,
                origin_id=_primitive_uuid(origin), actor_id=_primitive_uuid(actor),
                epoch_id=str(id(epoch)), scope_key=scope_key)
        except (AttributeError, TypeError):
            return dict(status="returned_unidentified", returned_instance_id=None,
                        template_key=None, member_ids=None)

    def install(self):
        if self._active:
            raise RuntimeError("bind-entry capture is already installed")
        old = self._old

        @functools.wraps(old)
        def call(run, graph, projection, scope, origin, actor):
            try:
                pre = self._pre(run, graph, projection, scope, origin, actor)
            except BaseException as exc:
                # Observation must never prevent the original bind/decline.
                self._capture_error("pre", exc)
                pre = dict(capture_status="pre_capture_error",
                    error_type=type(exc).__name__, origin_id=_primitive_uuid(origin),
                    actor_id=_primitive_uuid(actor), scope_key=str(id(scope)))
            if pre is None:
                return old(run, graph, projection, scope, origin, actor)
            with self._lock:
                self._attempts += 1
                attempt_seq = self._attempts
                should_record = len(self._encoded) < self.max_attempts
                if not should_record:
                    self._dropped += 1
            if not should_record:
                return old(run, graph, projection, scope, origin, actor)
            try:
                result = old(run, graph, projection, scope, origin, actor)
            except BaseException as exc:
                event = dict(kind="sql_block_bind_attempt", attempt_seq=attempt_seq,
                    pre=pre, post=dict(status="raised", exception_type=type(exc).__name__))
                self._store(event)
                raise
            try:
                post = self._post(result)
                if result is not None and post["status"] == "returned_unidentified":
                    self._capture_error("post_identity",
                        TypeError("returned bound identity unavailable"))
            except BaseException as exc:
                self._capture_error("post", exc)
                post = dict(status="returned_unidentified", returned_instance_id=None,
                    template_key=None, member_ids=None, capture_error=type(exc).__name__)
            event = dict(kind="sql_block_bind_attempt", attempt_seq=attempt_seq,
                         pre=pre, post=post)
            self._store(event)
            return result

        self._wrapper = call
        setattr(self.background_run_class, "_bind_sql_block", call)
        self._active = True
        return self

    def export(self):
        """Return detached JSON rows and explicit cap status for offline joins."""
        with self._lock:
            rows = [json.loads(row) for row in self._encoded]
            dropped = self._dropped
            attempts = self._attempts
            capture_errors = self._capture_errors
            error_types = dict(self._error_types)
        return dict(schema="ttg-sqlblock-bind-attempts-v3", events=rows,
            recorded_attempts=len(rows), total_attempts=attempts,
            dropped_attempts=dropped, capture_errors=capture_errors,
            capture_error_types=error_types,
            complete=(dropped == 0 and capture_errors == 0))

    def uninstall(self):
        if not self._active:
            return
        if getattr(self.background_run_class, "_bind_sql_block", None) is self._wrapper:
            setattr(self.background_run_class, "_bind_sql_block", self._old)
        self._active = False


def install(observer, background_run_class, *, max_attempts=MAX_BIND_ATTEMPTS):
    """Install a reversible bind seam beside the unchanged CountObserver."""
    return BindEntryCapture(observer, background_run_class,
                            max_attempts=max_attempts).install()
