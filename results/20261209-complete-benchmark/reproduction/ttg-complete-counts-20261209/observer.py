"""Count-only resolver/frame capture adapter for a coordinated OFF window.

The caller supplies already imported runtime modules. Importing this file does
not import Jac or patch production code. All hooks are reversible wrappers.
"""
from __future__ import annotations

from contextlib import contextmanager
import contextvars
import dis
import functools
import hashlib
import inspect
import os
import sys
import threading
from collections import Counter
from types import FunctionType
from uuid import UUID


_ACTIVE_ACCESS = contextvars.ContextVar("complete_count_active_access", default=None)


def _uuid_text(value):
    if type(value) is UUID:
        return str(value)
    if type(value) is str:
        return value
    return None


def _cache_key_fields(key, epoch_id):
    """Read only the exact native resolver key passed to cache_get."""
    if type(key) is not tuple or len(key) != 4 or key[0] != "ttg_compiled_pairs_v1":
        return dict(key_status="unsupported", origin_ids=[], actor_id=None,
                    epoch_id=epoch_id, native_shape_key=None)
    origins, shape, actor = key[1], key[2], key[3]
    if type(origins) not in (tuple, list):
        return dict(key_status="unsupported", origin_ids=[], actor_id=None,
                    epoch_id=epoch_id, native_shape_key=None)
    origin_ids = [_uuid_text(value) for value in origins]
    if any(value is None for value in origin_ids):
        return dict(key_status="unsupported", origin_ids=[], actor_id=None,
                    epoch_id=epoch_id, native_shape_key=None)
    return dict(key_status="exact", origin_ids=origin_ids,
                actor_id=_uuid_text(actor), epoch_id=epoch_id,
                native_shape_key=shape if type(shape) is str else None)


class CountObserver:
    """Observe one logical resolver call and its nested exact cache keys."""

    def __init__(self, planner, session_class, *, background_run_class=None, max_events=250000):
        if type(max_events) is not int or max_events < 1:
            raise ValueError("max_events must be a positive integer")
        self.planner = planner
        self.session_class = session_class
        self.background_run_class = background_run_class
        self.max_events = max_events
        self.events = []
        self.dropped = 0
        self._dropped_by_workflow = {}
        self._seq = 0
        self._access_seq = 0
        self._frame_seq = 0
        self._lock = threading.RLock()
        self._context = contextvars.ContextVar(f"complete_count_scope_{id(self)}", default=None)
        self._scope_started = {}
        self._scope_completed = {}
        self._epochs = {}
        self._epoch_refs = []
        self._frame_ids = {}
        self._position_maps = {}
        self._installed = []
        self._alias_changes = []
        self._owned_profile_callbacks = set()
        self._active = False

    def _emit(self, row):
        with self._lock:
            self._seq += 1
            row = dict(seq=self._seq, pid=os.getpid(), thread=threading.get_ident(), **row)
            if len(self.events) < self.max_events:
                self.events.append(row)
            else:
                self.dropped += 1
                workflow_id = row.get("workflow_id")
                self._dropped_by_workflow[workflow_id] = self._dropped_by_workflow.get(workflow_id, 0) + 1
        return row

    def _epoch(self, cache):
        key = id(cache)
        found = self._epochs.get(key)
        if found is not None and found[0] is cache:
            return found[1]
        # BlockBindings records id(epoch) as epoch_token. Keep that exact
        # process-local identity so the offline join can compare it.
        value = str(key)
        self._epochs[key] = (cache, value)
        self._epoch_refs.append(cache)  # Prevent object-id reuse during this capture.
        return value

    @staticmethod
    def _under_business_root(filename, roots):
        try:
            candidate = os.path.realpath(filename)
            for root in roots:
                real_root = os.path.realpath(root)
                if os.path.commonpath((candidate, real_root)) == real_root:
                    return True
        except (OSError, ValueError):
            return False
        return False

    def _instruction_position(self, code, offset):
        positions = self._position_maps.get(code)
        if positions is None:
            positions = {}
            # Include inline CACHE offsets: a suspended caller may report
            # f_lasti at one of those slots while a nested resolver runs.
            for instruction in dis.get_instructions(code, show_caches=True):
                position = getattr(instruction, "positions", None)
                positions[instruction.offset] = (
                    getattr(position, "lineno", None),
                    getattr(position, "end_lineno", None),
                    getattr(position, "col_offset", None),
                    getattr(position, "end_col_offset", None),
                    instruction.opname,
                )
            if len(self._position_maps) >= 256:
                self._position_maps.pop(next(iter(self._position_maps)))
            self._position_maps[code] = positions
        return positions.get(offset, (None, None, None, None, None))

    def _frame(self, caller, identity):
        frame = caller
        saw_jac = False
        positionless_business_frame = None
        while frame is not None:
            filename = frame.f_code.co_filename
            if type(filename) is str and filename.endswith(".jac"):
                saw_jac = True
                if self._under_business_root(filename, identity["business_source_roots"]):
                    code = frame.f_code
                    line, end_line, column, end_column, _ = self._instruction_position(code, frame.f_lasti)
                    source_line = line if type(line) is int else frame.f_lineno
                    if type(source_line) is not int or type(column) is not int:
                        if positionless_business_frame is None:
                            positionless_business_frame = dict(
                                source_file=os.path.realpath(filename),
                                function=code.co_qualname, source_line=source_line,
                                source_column=None, source_end_line=end_line,
                                source_end_column=end_column,
                                instruction_offset=frame.f_lasti)
                        frame = frame.f_back
                        continue
                    flags = code.co_flags
                    if flags & (inspect.CO_GENERATOR | inspect.CO_ASYNC_GENERATOR):
                        return dict(invocation_id=None, read_site_id=None,
                                    source_file=os.path.realpath(filename),
                                    function=code.co_qualname, source_line=source_line,
                                    source_column=column, source_end_line=end_line,
                                    source_end_column=end_column,
                                    instruction_offset=frame.f_lasti,
                                    frame_status="unsupported_suspended_generator",
                                    frame_identity_method=None)
                    tid = threading.get_ident()
                    key = id(frame)
                    workflow_id = identity["workflow_id"]
                    with self._lock:
                        active = self._frame_ids.setdefault(tid, {})
                        token = active.get(key)
                        if token is not None and token[0] is not frame:
                            # Strong references below make this impossible in
                            # normal operation; keep the failure explicit.
                            token = None
                        if token is not None and token[2] not in (None, workflow_id):
                            return dict(invocation_id=None, read_site_id=None,
                                source_file=os.path.realpath(filename),
                                function=code.co_qualname, source_line=source_line,
                                source_column=column, source_end_line=end_line,
                                source_end_column=end_column,
                                instruction_offset=frame.f_lasti,
                                frame_status="frame_scope_conflict",
                                frame_identity_method=None)
                        if token is None:
                            self._frame_seq += 1
                            invocation_id = f"{os.getpid()}:frame:{self._frame_seq}"
                            method = "lazy_frame_identity"
                        else:
                            invocation_id = token[1]
                            method = token[3]
                        # Keep the live frame strongly referenced until its
                        # workflow scope closes, preventing id reuse. When the
                        # profile callback missed a worker thread, this exact
                        # caller frame supplies the invocation identity.
                        active[key] = (frame, invocation_id, workflow_id, method)
                    site = "\0".join((os.path.realpath(filename), code.co_qualname,
                                        str(code.co_firstlineno), str(source_line), str(column),
                                        str(end_line), str(end_column), str(frame.f_lasti)))
                    return dict(invocation_id=invocation_id,
                                read_site_id=hashlib.sha256(site.encode()).hexdigest(),
                                source_file=os.path.realpath(filename), function=code.co_qualname,
                                source_line=source_line, source_column=column,
                                source_end_line=end_line, source_end_column=end_column,
                                instruction_offset=frame.f_lasti, frame_status="tracked",
                                frame_identity_method=method)
            frame = frame.f_back
        return dict(invocation_id=None, read_site_id=None, source_file=None, function=None,
                    source_line=None, source_column=None, source_end_line=None,
                    source_end_column=None, instruction_offset=None,
                    frame_identity_method=None,
                    frame_status=("business_frame_position_unavailable"
                                  if positionless_business_frame is not None else
                                  "jac_frames_outside_business_roots"
                                  if saw_jac else "no_jac_frame"),
                    **(positionless_business_frame or {}))

    def _profile(self, frame, event, arg):
        filename = frame.f_code.co_filename
        if not (type(filename) is str and filename.endswith(".jac")):
            return
        tid = threading.get_ident()
        active = self._frame_ids.setdefault(tid, {})
        key = id(frame)
        if event == "call":
            flags = frame.f_code.co_flags
            # Ordinary generators/async generators are left ungrouped. A
            # coroutine keeps one token across await suspension/resumption.
            if flags & (0x20 | 0x200):
                return
            if flags & 0x80:
                prior = active.get(key)
                if prior is not None and prior[0] is frame:
                    return
            with self._lock:
                self._frame_seq += 1
                token = f"{os.getpid()}:frame:{self._frame_seq}"
            scope = self._context.get()
            workflow_id = scope.get("workflow_id") if scope is not None else None
            active[key] = (frame, token, workflow_id, "profile_callback_frame")
        elif event == "return":
            token = active.get(key)
            if token is not None and token[0] is frame:
                if (frame.f_code.co_flags & 0x80
                        and self._instruction_position(frame.f_code, frame.f_lasti)[4]
                        in ("YIELD_VALUE", "YIELD_FROM")):
                    return
                active.pop(key, None)

    @contextmanager
    def workflow_scope(self, identity):
        """Wrap the actual request dispatch in its serving thread.

        T3 should call this around each HTTP operation; it supplies stable
        workflow/operation IDs and the controller's receipt fields.
        """
        required = ("case_id", "app", "scale", "repeat_id", "process_id",
                    "workflow_id", "operation_id", "policy_mode", "fixture_sha256",
                    "input_fingerprint", "business_source_roots")
        if any(identity.get(key) is None for key in required):
            raise ValueError("workflow_scope requires complete workflow/operation identity")
        if identity["policy_mode"] not in ("off", "base", "adaptive"):
            raise ValueError("count-only policy_mode must be off, base or adaptive")
        roots = identity["business_source_roots"]
        if (type(roots) is not list or not roots
                or any(type(root) is not str or not os.path.isabs(root) for root in roots)):
            raise ValueError("business_source_roots must be nonempty absolute paths")
        for field in ("fixture_sha256", "input_fingerprint"):
            if type(identity[field]) is not str or not identity[field]:
                raise ValueError(f"workflow_scope requires nonempty {field}")
        if self._context.get() is not None:
            raise RuntimeError("nested count-observer workflow scopes are unsupported")
        token = self._context.set(dict(identity))
        with self._lock:
            self._scope_started.setdefault(identity["workflow_id"], []).append(identity["operation_id"])
        old_profile = sys.getprofile()
        chained_profile = old_profile if old_profile not in self._owned_profile_callbacks else None

        def chained(frame, event, arg):
            self._profile(frame, event, arg)
            if chained_profile is not None:
                chained_profile(frame, event, arg)

        self._owned_profile_callbacks.add(chained)
        sys.setprofile(chained)
        try:
            yield
        finally:
            sys.setprofile(old_profile)
            self._owned_profile_callbacks.discard(chained)
            with self._lock:
                for tid, active_frames in list(self._frame_ids.items()):
                    for frame_id, frame_token in list(active_frames.items()):
                        if frame_token[2] == identity["workflow_id"]:
                            active_frames.pop(frame_id, None)
                    if not active_frames:
                        self._frame_ids.pop(tid, None)
                self._scope_completed.setdefault(identity["workflow_id"], []).append(identity["operation_id"])
            self._context.reset(token)

    def _logical_wrapper(self, old):
        @functools.wraps(old)
        def call(mem, *args, **kwargs):
            if _ACTIVE_ACCESS.get() is not None:
                return old(mem, *args, **kwargs)
            identity = self._context.get()
            if identity is None:
                return old(mem, *args, **kwargs)
            caller = sys._getframe(1)
            with self._lock:
                self._access_seq += 1
                access_id = f"{os.getpid()}:access:{self._access_seq}"
            row = dict(kind="native_access", access_id=access_id,
                       resolver_seam=old.__name__, **identity,
                       **self._frame(caller, identity),
                       cache_keys=[], non_path_cache_probes=0, status="pending")
            # Count-only exact native query origins. These are not cache-hit
            # labels and do not add query calls or affect the native result.
            from uuid import UUID
            q=args[0] if args else kwargs.get('q')
            origins=getattr(q,'origin',None)
            values=[]
            if type(origins) in (list,tuple):
                for origin in origins:
                    uid=origin if type(origin)is UUID else getattr(origin,'id',None)
                    if type(uid)is not UUID:uid=getattr(getattr(origin,'__jac__',None),'id',None)
                    if type(uid)is not UUID:values=None;break
                    values.append(str(uid))
            else:values=None
            row['native_query_origins']=values
            row = self._emit(row)
            access_token = _ACTIVE_ACCESS.set(row)
            try:
                result = old(mem, *args, **kwargs)
                row["status"] = "returned"
                return result
            except BaseException as exc:
                row["status"] = "error"
                row["error_type"] = type(exc).__name__
                raise
            finally:
                _ACTIVE_ACCESS.reset(access_token)
        return call

    def _cache_get_wrapper(self, old):
        @functools.wraps(old)
        def call(mem, key):
            access = _ACTIVE_ACCESS.get()
            key_row = None
            if access is not None:
                if type(key) is tuple and key and key[0] == "ttg_compiled_pairs_v1":
                    key_row = _cache_key_fields(key, self._epoch(mem._query_cache))
                else:
                    # Payload/ordinary SQL-cache probes are nested work, not
                    # separate path Access identities.
                    access["non_path_cache_probes"] += 1
            try:
                result = old(mem, key)
            except BaseException:
                if key_row is not None:
                    key_row["lookup_result_non_none"] = None
                    key_row["lookup_status"] = "error"
                    access["cache_keys"].append(key_row)
                raise
            if key_row is not None:
                # This is only the observed native cache lookup result. It does
                # not prove background publication or worker service.
                key_row["lookup_result_non_none"] = result is not None
                key_row["lookup_status"] = "returned"
                access["cache_keys"].append(key_row)
            return result
        return call

    def _background_close_wrapper(self, old):
        @functools.wraps(old)
        def call(run, *args, **kwargs):
            identity = self._context.get()
            registry = getattr(run, "block_bindings", None)
            snapshot, status = None, "registry_unavailable"
            if registry is not None:
                try:
                    snapshot = registry.snapshot()
                    status = "captured"
                except BaseException as exc:
                    status = "snapshot_error:" + type(exc).__name__
            event = dict(kind="sql_block_snapshot", snapshot_status=status,
                         snapshot=snapshot)
            if identity is not None:
                event.update(identity)
            else:
                event["workflow_id"] = None
            self._emit(event)  # Snapshot before close drains/invalidates the owner registry.
            return old(run, *args, **kwargs)
        return call

    def _wrap(self, owner, name, builder, *, repair_jac_aliases=False):
        old = getattr(owner, name)
        new = functools.wraps(old)(builder(old))
        setattr(owner, name, new)
        self._installed.append((owner, name, old, new))
        if repair_jac_aliases:
            for value in list(vars(owner).values()):
                if type(value) is FunctionType and value.__globals__.get(name) is old:
                    value.__globals__[name] = new
                    self._alias_changes.append((value.__globals__, name, old, new))

    def install(self):
        if self._active:
            raise RuntimeError("observer already installed")
        # Count at the outer native resolver seam so topology-only and
        # pure-memory branches are included. Internal resolver calls and
        # _sql_pairs/cache probes remain subordinate to this one logical ID.
        for name in ("resolve_query", "resolve_query_edges", "resolve_query_count",
                     "resolve_query_exists", "resolve_query_prefix", "_sql_pairs"):
            self._wrap(self.planner, name, self._logical_wrapper, repair_jac_aliases=True)
        self._wrap(self.session_class, "query_cache_get", self._cache_get_wrapper)
        if self.background_run_class is not None:
            self._wrap(self.background_run_class, "close", self._background_close_wrapper)
        self._active = True
        return self

    def seal_workflow(self, identity, *, receipt_passed, correctness_passed,
                      expected_operation_ids, observed_operation_ids,
                      block_snapshots=None, member_proofs=None, block_capture_complete=False,
                      member_map_complete=False):
        """Return capture-v1 input. Registry snapshots remain separate evidence."""
        workflow_id = identity["workflow_id"]
        rows = [row for row in self.events if row.get("workflow_id") == workflow_id]
        accesses = [row for row in rows if row.get("kind") == "native_access"]
        snapshot_rows = [row for row in rows if row.get("kind") == "sql_block_snapshot"]
        if block_snapshots is None and snapshot_rows:
            captured = [row["snapshot"] for row in snapshot_rows
                        if row.get("snapshot_status") == "captured" and row.get("snapshot") is not None]
            block_snapshots = captured if captured else None
        scoped = self._scope_completed.get(workflow_id, [])
        complete = (Counter(scoped) == Counter(expected_operation_ids)
                    and Counter(self._scope_started.get(workflow_id, [])) == Counter(scoped)
                    and self._dropped_by_workflow.get(workflow_id, 0) == 0
                    and all(row.get("status") in ("returned", "error") for row in accesses))
        workflow = dict(
            **{key: identity[key] for key in ("case_id", "app", "scale", "repeat_id", "process_id", "workflow_id",
                                               "policy_mode", "fixture_sha256", "input_fingerprint",
                                               "business_source_roots")},
            expected_operation_ids=list(expected_operation_ids),
            observed_operation_ids=list(observed_operation_ids),
            scoped_operation_ids=list(scoped),
            receipt_passed=bool(receipt_passed), correctness_passed=bool(correctness_passed),
            native_accesses=accesses, native_capture_complete=complete,
            intra_groups=None, intra_capture_complete=False,
            sql_blocks=None,
            sql_block_snapshots=block_snapshots,
            block_snapshot_statuses=[row.get("snapshot_status") for row in snapshot_rows],
            member_proofs=member_proofs or [],
            member_map_complete=bool(member_map_complete),
            block_capture_complete=bool(block_capture_complete and block_snapshots is not None
                                        and member_map_complete
                                        and (not snapshot_rows or all(
                                            row.get("snapshot_status") == "captured"
                                            for row in snapshot_rows))),
            provenance_refs=[],
        )
        return workflow

    def export_raw(self):
        """Return a stopped server-side capture without client acceptance claims.

        The controller joins its HTTP receipt and oracle results offline. This
        method is intentionally separate from seal_workflow(), which is only
        for in-process callers that already possess those receipts.
        """
        with self._lock:
            return dict(
                schema="ttg-complete-counts-observer-raw-v1",
                server_pid=os.getpid(),
                events=list(self.events),
                event_count=self._seq,
                dropped=self.dropped,
                dropped_by_workflow=dict(self._dropped_by_workflow),
                scope_started={key: list(value) for key, value in self._scope_started.items()},
                scope_completed={key: list(value) for key, value in self._scope_completed.items()},
            )

    def uninstall(self):
        if not self._active:
            return
        for namespace, name, old, new in reversed(self._alias_changes):
            if namespace.get(name) is new:
                namespace[name] = old
        for owner, name, old, new in reversed(self._installed):
            if getattr(owner, name, None) is new:
                setattr(owner, name, old)
        self._alias_changes.clear()
        self._installed.clear()
        self._active = False


def install(planner_module, session_class, *, background_run_class=None, max_events=250000):
    return CountObserver(planner_module, session_class, background_run_class=background_run_class,
                         max_events=max_events).install()
