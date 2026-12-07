from __future__ import annotations

import contextvars
import threading
import sys
import tempfile
import types
import unittest
from uuid import UUID
from pathlib import Path

from observer_bind_entries_v4 import install, positionless_entry_frame
from observer_bind_entries_capture_v4 import install as install_composed
from observer import CountObserver


class FakeObserver:
    max_events = 250_000

    def __init__(self):
        self._context = contextvars.ContextVar("bind-test", default=None)
        self._lock = threading.RLock()
        self._seq = 0

    def _frame(self, caller, identity):
        return dict(invocation_id="frame-1", read_site_id="site-1",
                    frame_status="tracked", function="Main.entry")

    def _epoch(self, cache):
        return str(id(cache))


class BindEntryTests(unittest.TestCase):
    def setUp(self):
        self.old_method = getattr(type(self), "_bind_sql_block", None)
        self.observer = FakeObserver()
        self.calls = []
        self.epoch = object()
        self.descriptor = dict(block_id="b1", source_key="s1", kind="finite",
            certificate_key="cert", members=[dict(member_id="m1", native_shape_key="shape")])

        class Run:
            def __init__(inner):
                inner.mem = types.SimpleNamespace(_query_cache=self.epoch)

            def _bind_sql_block(inner, graph, projection, scope, origin, actor):
                self.calls.append((graph, projection, scope, origin, actor))
                if projection.get("decline"):
                    return None
                return types.SimpleNamespace(instance_id="instance-1",
                    template=types.SimpleNamespace(stats_key="stats-1", member_ids=("m1",)),
                    epoch=inner.mem._query_cache,
                    origin=self.calls[-1][3], actor=self.calls[-1][4],
                    scope_key=str(id(self.calls[-1][2])))

        self.Run = Run
        self.capture = install(self.observer, Run)

    def tearDown(self):
        self.capture.uninstall()

    def _invoke(self, projection=None):
        token = self.observer._context.set(dict(workflow_id="wf-1", operation_id="op-1",
            case_id="case", policy_mode="base", fixture_sha256="fixture",
            input_fingerprint="input", business_source_roots=["/app"]))
        try:
            run = self.Run()
            graph = types.SimpleNamespace(access_plan={"sql_blocks": {"b1": self.descriptor}})
            scope = object()
            origin = UUID("00000000-0000-0000-0000-000000000001")
            actor = UUID("00000000-0000-0000-0000-000000000002")
            result = run._bind_sql_block(graph, projection or {"sql_block_id": "b1"},
                                         scope, origin, actor)
            return result, graph, scope, origin, actor
        finally:
            self.observer._context.reset(token)

    def test_accepted_attempt_calls_original_once_and_freezes_exact_bind_identity(self):
        result, graph, scope, origin, actor = self._invoke()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(result.instance_id, "instance-1")
        graph.access_plan["sql_blocks"]["b1"]["members"][0]["member_id"] = "mutated"
        event, = self.capture.export()["events"]
        self.assertEqual(event["post"]["status"], "accepted_binding")
        self.assertEqual(event["post"]["returned_instance_id"], "instance-1")
        self.assertEqual(event["pre"]["descriptor"]["members"][0]["member_id"], "m1")
        self.assertEqual(event["pre"]["origin_id"], str(origin))
        self.assertEqual(event["pre"]["actor_id"], str(actor))
        self.assertEqual(event["pre"]["scope_key"], str(id(scope)))
        self.assertEqual(event["pre"]["operation_id"], "op-1")
        self.assertEqual(event["pre"]["template"]["block_id"], "b1")
        self.assertEqual(event["post"]["origin_id"], str(origin))
        self.assertEqual(event["post"]["actor_id"], str(actor))
        self.assertEqual(event["post"]["scope_key"], str(id(scope)))
        self.assertEqual(event["post"]["epoch_id"], event["pre"]["epoch_id"])
        self.assertEqual(event["pre"]["native_event_sequence_before"], 0)

    def test_pre_capture_failure_does_not_skip_or_change_original_bind(self):
        class BadGraph:
            @property
            def access_plan(self):
                raise RuntimeError("capture-only failure")

        token = self.observer._context.set(dict(workflow_id="wf", operation_id="op",
            case_id="case", policy_mode="base", fixture_sha256="fixture",
            input_fingerprint="input", business_source_roots=["/app"]))
        try:
            run = self.Run()
            scope = object()
            origin = UUID("00000000-0000-0000-0000-000000000001")
            actor = UUID("00000000-0000-0000-0000-000000000002")
            result = run._bind_sql_block(BadGraph(), {"sql_block_id": "b1"},
                                         scope, origin, actor)
        finally:
            self.observer._context.reset(token)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(result.instance_id, "instance-1")
        exported = self.capture.export()
        self.assertEqual(exported["capture_errors"], 1)
        self.assertFalse(exported["complete"])
        self.assertEqual(exported["events"][0]["pre"]["capture_status"],
                         "pre_capture_error")

    def test_declined_return_is_preserved_and_attempt_cap_is_explicit(self):
        self.capture.uninstall()
        self.capture = install(self.observer, self.Run, max_attempts=1)
        result, *_ = self._invoke({"sql_block_id": "b1", "decline": True})
        self.assertIsNone(result)
        result2, *_ = self._invoke()
        self.assertEqual(result2.instance_id, "instance-1")
        self.assertEqual(len(self.calls), 2)
        exported = self.capture.export()
        self.assertEqual(exported["recorded_attempts"], 1)
        self.assertEqual(exported["dropped_attempts"], 1)
        self.assertFalse(exported["complete"])
        self.assertEqual(exported["events"][0]["post"]["status"], "declined")


class CompositionTests(unittest.TestCase):
    def test_original_observer_installs_once_and_raw_export_contains_bind_rows(self):
        class Planner:
            def resolve_query(*args, **kwargs): return None
            def resolve_query_edges(*args, **kwargs): return None
            def resolve_query_count(*args, **kwargs): return 0
            def resolve_query_exists(*args, **kwargs): return False
            def resolve_query_prefix(*args, **kwargs): return None
            def _sql_pairs(*args, **kwargs): return []

        class Session:
            def query_cache_get(self, key): return None

        class Run:
            def __init__(self):
                self.mem = types.SimpleNamespace(_query_cache=object())
                self.closed = False

            def close(self):
                self.closed = True

            def _bind_sql_block(self, graph, projection, scope, origin, actor):
                return types.SimpleNamespace(instance_id="instance-composed",
                    template=types.SimpleNamespace(stats_key="stats", member_ids=("m",)),
                    epoch=self.mem._query_cache, origin=origin, actor=actor,
                    scope_key=str(id(scope)))

        originals = (Planner.resolve_query, Session.query_cache_get,
                     Run.close, Run._bind_sql_block)
        composed = install_composed(Planner, Session, background_run_class=Run)
        try:
            observer = composed._observer
            token = observer._context.set(dict(workflow_id="wf", operation_id="op",
                case_id="c", policy_mode="base", fixture_sha256="f",
                input_fingerprint="i", business_source_roots=["/app"]))
            try:
                graph = types.SimpleNamespace(access_plan={"sql_blocks": {"b": {
                    "source_key": "s", "block_id": "b", "kind": "finite",
                    "certificate_key": "cert", "members": [dict(
                        member_id="m", native_shape_key="shape", required=True)]}}})
                result = Run()._bind_sql_block(graph, {"sql_block_id": "b"}, object(),
                    UUID("00000000-0000-0000-0000-000000000011"),
                    UUID("00000000-0000-0000-0000-000000000012"))
                self.assertEqual(result.instance_id, "instance-composed")
            finally:
                observer._context.reset(token)
            raw = composed.export_raw()
            self.assertTrue(raw["bind_attempt_capture_passed"])
            self.assertEqual(raw["sql_block_bind_attempts"]["recorded_attempts"], 1)
            self.assertTrue(composed.validate_raw(raw))
        finally:
            composed.uninstall()
        self.assertIs(Planner.resolve_query, originals[0])
        self.assertIs(Session.query_cache_get, originals[1])
        self.assertIs(Run.close, originals[2])
        self.assertIs(Run._bind_sql_block, originals[3])


class PositionlessEntryFrameTests(unittest.TestCase):
    def test_lazy_entry_token_matches_later_positioned_native_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "synthetic_business.jac"
            source_path.write_text("walker Main {}\n")
            observer = CountObserver(None, None)
            identity = dict(workflow_id="wf-positionless",
                            business_source_roots=[tmp])
            position_calls = []

            def instruction_position(code, offset):
                if code.co_filename == str(source_path):
                    position_calls.append(offset)
                    if len(position_calls) == 1:
                        return None, None, None, None, "CACHE"
                    return 1, 1, 0, 8, "LOAD_FAST"
                return None, None, None, None, None

            observer._instruction_position = instruction_position
            namespace = {"sys": sys, "observer": observer, "identity": identity,
                         "positionless_entry_frame": positionless_entry_frame}
            code = compile(
                "def entry():\n"
                "    frame = sys._getframe()\n"
                "    bind_frame = positionless_entry_frame(observer, frame, identity)\n"
                "    native_frame = observer._frame(frame, identity)\n"
                "    return bind_frame, native_frame\n",
                str(source_path), "exec")
            exec(code, namespace)
            bind_frame, native_frame = namespace["entry"]()
            self.assertEqual(bind_frame["frame_status"], "entry_frame_position_unavailable")
            self.assertIsNone(bind_frame["read_site_id"])
            self.assertIsNone(bind_frame["source_column"])
            self.assertEqual(native_frame["frame_status"], "tracked")
            self.assertIsNotNone(native_frame["read_site_id"])
            self.assertEqual(bind_frame["invocation_id"], native_frame["invocation_id"])
            self.assertEqual(bind_frame["frame_identity_method"], "lazy_frame_identity")


if __name__ == "__main__":
    unittest.main()
