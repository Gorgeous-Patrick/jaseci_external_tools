"""Regression for count attribution in pre-existing asyncio.to_thread workers."""
from __future__ import annotations

import asyncio
import faulthandler
import os
from pathlib import Path
import tempfile
import threading
import types
import unittest
from uuid import UUID

from observer import CountObserver


ACTOR = UUID("00000000-0000-0000-0000-0000000000a1")
ORIGIN = UUID("00000000-0000-0000-0000-000000000001")


class WorkerFrameCaptureTests(unittest.TestCase):
    def test_existing_thread_gets_lazy_frame_identity_from_copied_scope(self):
        faulthandler.dump_traceback_later(8, repeat=False)
        class FakeSession:
            def __init__(self):
                self._query_cache = {}

            def query_cache_get(self, key):
                return ("cached",)

        planner = types.SimpleNamespace()

        def sql_pairs(mem, origins, query, upto, probability=None):
            key = ("ttg_compiled_pairs_v1", tuple(origins), "worker-shape", ACTOR)
            return mem.query_cache_get(key)

        def resolve_query(mem, query):
            return planner._sql_pairs(mem, (ORIGIN,), query, 1)

        planner._sql_pairs = sql_pairs
        planner.resolve_query = resolve_query
        for name in ("resolve_query_edges", "resolve_query_count", "resolve_query_exists",
                     "resolve_query_prefix"):
            setattr(planner, name, lambda *args, **kwargs: [])

        observer = CountObserver(planner, FakeSession).install()
        session = FakeSession()
        identity = dict(
            case_id="jdrive255", app="jdrive", scale="255", repeat_id=0,
            process_id=os.getpid(), workflow_id="worker-frame-wf", operation_id="op-0",
            policy_mode="base", fixture_sha256="fixture-sha", input_fingerprint="input-v1",
            business_source_roots=[],
        )

        with tempfile.TemporaryDirectory(prefix="ttg-count-worker-frame-") as temp:
            source_root = Path(temp).resolve()
            identity["business_source_roots"] = [str(source_root)]
            source = """\
def twice(planner, mem, query):
    planner.resolve_query(mem, query)
    planner.resolve_query(mem, query)

def leaf(planner, mem, query):
    planner.resolve_query(mem, query)

def sequential(planner, mem, query):
    leaf(planner, mem, query)
    leaf(planner, mem, query)

def recursive(planner, mem, query, depth):
    planner.resolve_query(mem, query)
    if depth:
        recursive(planner, mem, query, depth - 1)
"""
            namespace = {}
            exec(compile(source, str(source_root / "server.jac"), "exec"), namespace)

            async def run_case():
                # Warm asyncio's default executor before the workflow scope.
                worker_before = await asyncio.to_thread(threading.get_ident)
                print("worker_warmed", worker_before, flush=True)

                def invoke_in_worker():
                    print("worker_invoke", threading.get_ident(), flush=True)
                    copied_scope = observer._context.get()
                    worker_id = threading.get_ident()
                    namespace["twice"](planner, session, object())
                    namespace["sequential"](planner, session, object())
                    namespace["recursive"](planner, session, object(), 2)
                    stored = observer._frame_ids.get(worker_id, {})
                    return worker_id, copied_scope, dict(stored)

                with observer.workflow_scope(identity):
                    print("scope_enter", flush=True)
                    worker_id, copied_scope, retained_frames = await asyncio.to_thread(
                        invoke_in_worker)
                    print("worker_done", worker_id, flush=True)
                    self.assertEqual(worker_id, worker_before)
                    self.assertEqual(copied_scope["workflow_id"], identity["workflow_id"])
                    # One twice() frame, two sequential leaf() frames, three recursive()
                    # frames. Strong references remain until this workflow closes.
                    self.assertEqual(len(retained_frames), 6)
                    self.assertTrue(all(value[0] is not None for value in retained_frames.values()))
                    self.assertEqual({value[3] for value in retained_frames.values()},
                                     {"lazy_frame_identity"})

            try:
                asyncio.run(run_case())
                faulthandler.cancel_dump_traceback_later()
                rows = [row for row in observer.events if row.get("kind") == "native_access"]
                self.assertEqual(len(rows), 7)
                self.assertEqual(rows[0]["invocation_id"], rows[1]["invocation_id"])
                self.assertNotEqual(rows[2]["invocation_id"], rows[3]["invocation_id"])
                self.assertEqual(len({row["invocation_id"] for row in rows[4:]}), 3)
                self.assertEqual(len({row["invocation_id"] for row in rows}), 6)
                self.assertTrue(all(row["frame_identity_method"] == "lazy_frame_identity"
                                    for row in rows))
                self.assertTrue(all(row.get("read_site_id") for row in rows))
                self.assertTrue(all(type(row.get("source_line")) is int
                                    and type(row.get("source_column")) is int
                                    for row in rows))
                self.assertNotEqual(rows[0]["read_site_id"], rows[1]["read_site_id"])
                self.assertEqual(observer._frame_ids, {})
                self.assertIsNone(asyncio.run(asyncio.to_thread(observer._context.get)))
            finally:
                observer.uninstall()


if __name__ == "__main__":
    unittest.main()
