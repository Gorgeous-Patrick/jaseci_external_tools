"""Focused pure tests for frame attribution and block-instance counting."""
from __future__ import annotations

import asyncio
import sys
import types
import unittest
import os
from uuid import UUID

from analyze import (analyze_workflow, infer_intraprocedural_groups,
                     normalize_raw_capture, validate_off_base_pairs)
from observer import CountObserver


ACTOR = "00000000-0000-0000-0000-0000000000a1"
ROOT = "00000000-0000-0000-0000-000000000001"
CHILD = "00000000-0000-0000-0000-000000000002"
GRANDCHILD = "00000000-0000-0000-0000-000000000003"


def _workflow(accesses, snapshot, proofs, *, member_map_complete=True):
    return dict(
        case_id="fixture", app="test", scale="small", repeat_id=0,
        process_id=10, workflow_id="wf-1", policy_mode="base",
        fixture_sha256="fixture-sha", input_fingerprint="input-v1",
        business_source_roots=[os.getcwd()], expected_operation_ids=["op-1"],
        observed_operation_ids=["op-1"], receipt_passed=True, correctness_passed=True,
        native_accesses=accesses, native_capture_complete=True,
        intra_groups=None, intra_capture_complete=False,
        sql_block_snapshots=[snapshot], member_proofs=proofs,
        member_map_complete=member_map_complete, block_capture_complete=True,
    )


def _snapshot(kind="output_tree", members=None, instances=None):
    members = members or [dict(member_id="rule-7", native_shape_key="source-digest:rule-7", rule_id="rule-7")]
    instances = instances or [dict(instance_id="instance-1", template_key="tk-1",
        scope_key="scope-1", actor=ACTOR, epoch_token=1234, origin=ROOT,
        activations=[dict(origin=ROOT, member_ids=[m["member_id"] for m in members]),
                     dict(origin=CHILD, member_ids=[m["member_id"] for m in members])])]
    return dict(version=1, truncated=False, dropped_bindings=0, dropped_entries=0,
        templates=[dict(block_id="b1", stats_key="tk-1", kind=kind,
                        certificate_key="cert-1", members=members)], instances=instances)


def _access(access_id, origin, *, site="site-7", shape="actual-native-cache-shape"):
    return dict(access_id=access_id, workflow_id="wf-1", operation_id="op-1",
        invocation_id=f"frame-{access_id}", read_site_id=site,
        cache_keys=[dict(key_status="exact", origin_ids=[origin], actor_id=ACTOR,
                         epoch_id="1234", native_shape_key=shape)])


def _proof(member_id="rule-7", site="site-7"):
    return dict(template_key="tk-1", member_id=member_id, proof_kind="compiled_call_rule",
        provenance_ref="compiled-map:sha256:abc", certificate_key="cert-1",
        rule_id=member_id, read_site_id=site)


class BlockJoinTests(unittest.TestCase):
    def test_intra_inference_stays_inside_exact_call_frame(self):
        accesses = [
            dict(access_id="a1", invocation_id="call-1", read_site_id="site-a"),
            dict(access_id="a2", invocation_id="call-1", read_site_id="site-b"),
            dict(access_id="a3", invocation_id="call-2", read_site_id="site-a"),
            dict(access_id="a4", invocation_id=None, read_site_id="site-c"),
        ]
        site_map = [
            dict(read_site_id="site-a", group_key="same-plan", status="certified",
                 compatibility_certificate="safe-1"),
            dict(read_site_id="site-b", group_key="same-plan", status="certified",
                 compatibility_certificate="safe-1"),
            dict(read_site_id="site-c", group_key="unsafe", status="unsupported",
                 compatibility_certificate=None),
        ]
        groups, remaining = infer_intraprocedural_groups(accesses, site_map)
        self.assertEqual(len(groups), 2)
        self.assertEqual({tuple(g["access_ids"]) for g in groups},
                         {("a1", "a2"), ("a3",)})
        self.assertEqual(remaining, ["a4"])

    def test_tree_many_origins_count_one_bound_instance_not_activations(self):
        snapshot = _snapshot()
        snapshot["instances"][0]["activations"].append(
            dict(origin=GRANDCHILD, member_ids=["rule-7"]))
        row = analyze_workflow(_workflow([_access("a1", ROOT), _access("a2", CHILD),
                                          _access("a3", GRANDCHILD)], snapshot, [_proof()]))
        self.assertEqual(row["native_accesses"], 3)
        self.assertEqual(row["inter_groups"], 1)
        self.assertEqual(row["activation_count"], 3)
        self.assertEqual(row["bound_instance_count"], 1)
        self.assertEqual(row["static_template_count"], 1)
        self.assertEqual(row["inter_native_remaining"], 0)
        self.assertEqual(row["dynamic_sqlblocks"], 1)
        self.assertEqual(row["dynamic_sqlblock_groups"][0]["origin_ids"],
                         [ROOT, CHILD, GRANDCHILD])
        self.assertEqual(row["dynamic_sqlblock_groups"][0]["native_access_ids"],
                         ["a1", "a2", "a3"])
        self.assertEqual(row["dynamic_uncovered_native_accesses"], 0)

    def test_recursive_descriptor_rule_proof_does_not_compare_cache_shape_strings(self):
        access = _access("a1", CHILD, shape="compiled-query-shape-9")
        row = analyze_workflow(_workflow([access], _snapshot(), [_proof()]))
        self.assertEqual(row["inter_groups"], 1)
        self.assertEqual(row["inter_native_remaining"], 0)

    def test_ambiguous_tree_aliases_remain_uncovered(self):
        members = [
            dict(member_id="loop-rule", native_shape_key="digest:loop", rule_id="loop-rule"),
            dict(member_id="visit-rule", native_shape_key="digest:visit", rule_id="visit-rule"),
        ]
        snap = _snapshot(members=members)
        proofs = [_proof("loop-rule"), _proof("visit-rule")]
        row = analyze_workflow(_workflow([_access("a1", CHILD)], snap, proofs))
        self.assertEqual(row["inter_groups"], 0)
        self.assertEqual(row["inter_native_remaining"], 1)
        self.assertEqual(len(row["ambiguous_inter_access_origins"]), 1)

    def test_activation_alone_is_not_a_dynamic_group(self):
        access = _access("a1", CHILD)
        access["cache_keys"] = []
        row = analyze_workflow(_workflow([access], _snapshot(), [_proof()]))
        self.assertEqual(row["activation_count"], 2)
        self.assertEqual(row["inter_groups"], 0)
        self.assertEqual(row["inter_native_remaining"], 1)
        self.assertEqual(row["dynamic_sqlblocks"], 0)
        self.assertEqual(row["dynamic_sqlblock_groups"], [])
        self.assertEqual(row["dynamic_uncovered_native_access_ids"], ["a1"])

    def test_separate_finite_starts_at_two_origins_are_two_dynamic_units(self):
        snapshot = _snapshot(kind="finite", instances=[
            dict(instance_id="finite-root", template_key="tk-1", scope_key="scope-1",
                 actor=ACTOR, epoch_token=1234, origin=ROOT,
                 activations=[dict(origin=ROOT, member_ids=["rule-7"])]),
            dict(instance_id="finite-child", template_key="tk-1", scope_key="scope-1",
                 actor=ACTOR, epoch_token=1234, origin=CHILD,
                 activations=[dict(origin=CHILD, member_ids=["rule-7"])]),
            dict(instance_id="finite-grandchild", template_key="tk-1", scope_key="scope-1",
                 actor=ACTOR, epoch_token=1234, origin=GRANDCHILD,
                 activations=[dict(origin=GRANDCHILD, member_ids=["rule-7"])])])
        row = analyze_workflow(_workflow([_access("a1", ROOT), _access("a2", CHILD),
                                          _access("a3", GRANDCHILD)],
                                         snapshot, [_proof()]))
        self.assertEqual(row["dynamic_sqlblocks"], 3)
        self.assertEqual({g["dynamic_sqlblock_id"] for g in row["dynamic_sqlblock_groups"]},
                         {"finite-root", "finite-child", "finite-grandchild"})

    def test_missing_member_map_keeps_inter_count_unknown(self):
        row = analyze_workflow(_workflow([_access("a1", CHILD)], _snapshot(), [_proof()],
                                         member_map_complete=False))
        self.assertIsNone(row["inter_groups"])
        self.assertIsNone(row["inter_native_remaining"])
        self.assertIsNone(row["dynamic_sqlblocks"])
        self.assertIsNone(row["dynamic_uncovered_native_accesses"])
        self.assertEqual(row["dynamic_sqlblock_status"], "capture_unavailable")

    def test_strict_intra_group_cannot_cross_invocations(self):
        workflow = _workflow([_access("a1", ROOT), _access("a2", CHILD)], _snapshot(), [_proof()])
        workflow["intra_capture_complete"] = True
        workflow["intra_groups"] = [dict(group_id="g1", invocation_id="frame-a1",
            access_ids=["a1", "a2"], compatibility_certificate="cert", status="validated")]
        with self.assertRaisesRegex(ValueError, "crosses"):
            analyze_workflow(workflow)

    def test_off_base_pair_requires_same_fixture_inputs_and_complete_workflows(self):
        base = _workflow([_access("a1", ROOT)], _snapshot(), [_proof()])
        base.update(complete=True, policy_mode="base")
        off = dict(base, workflow_id="wf-off", policy_mode="off",
                   sql_blocks=None, sql_block_snapshots=None,
                   block_capture_complete=False, member_map_complete=False)
        rows = [analyze_workflow(off), analyze_workflow(base)]
        paired = validate_off_base_pairs(rows)
        self.assertTrue(paired[0]["matched"])
        self.assertIsNone(paired[0]["off_inter_groups"])
        self.assertEqual(paired[0]["base_inter_groups"], 1)
        self.assertIsNone(paired[0]["off_dynamic_sqlblocks"])
        self.assertEqual(paired[0]["base_dynamic_sqlblocks"], 1)
        self.assertEqual(paired[0]["off_dynamic_sqlblock_status"],
                         "binding_unavailable_policy_off")
        self.assertEqual(paired[0]["timing_comparison"], "not_measured")
        self.assertTrue(paired[0]["access_vectors_equal"])

        changed = dict(base, workflow_id="wf-base-other", input_fingerprint="different")
        invalid = validate_off_base_pairs([rows[0], analyze_workflow(changed)])[0]
        self.assertFalse(invalid["matched"])
        self.assertIn("mismatch:input_fingerprint", invalid["reasons"])

        changed_site_access = _access("a1", ROOT, site="site-changed")
        changed_site = dict(base, workflow_id="wf-base-site", native_accesses=[changed_site_access])
        changed_pair = validate_off_base_pairs([rows[0], analyze_workflow(changed_site)])[0]
        self.assertTrue(changed_pair["matched"])
        self.assertFalse(changed_pair["access_vectors_equal"])

        cached_access = _access("a1", ROOT)
        cached_access["cache_keys"][0]["lookup_result_non_none"] = True
        cached_access["cache_keys"][0]["lookup_status"] = "returned"
        cached_base = analyze_workflow(dict(base, workflow_id="wf-base-cache",
                                            native_accesses=[cached_access]))
        cache_pair = validate_off_base_pairs([rows[0], cached_base])[0]
        self.assertTrue(cache_pair["access_vectors_equal"])
        self.assertEqual(cache_pair["base_native_path_cache_non_none"], 1)

    def test_raw_server_events_join_separate_controller_receipt(self):
        identity = dict(case_id="fixture", app="test", scale="small", repeat_id=0,
            process_id=10, workflow_id="wf-raw", policy_mode="off",
            fixture_sha256="fixture-sha", input_fingerprint="input-v1",
            business_source_roots=[os.getcwd()])
        raw = {"schema": "ttg-complete-counts-observer-raw-v1", "events": [
            dict(kind="native_access", **identity, operation_id="op-1", access_id="a1",
                 resolver_seam="resolve_query", status="returned", cache_keys=[]),
        ], "server_pid": 10, "event_count": 1, "dropped": 0, "dropped_by_workflow": {},
            "scope_started": {"wf-raw": ["op-1"]},
            "scope_completed": {"wf-raw": ["op-1"]}}
        raw["events"][0]["pid"] = 10
        receipt = dict(identity, expected_operation_ids=["op-1"],
                       observed_operation_ids=["op-1"], receipt_passed=True,
                       correctness_passed=True)
        normalized = normalize_raw_capture(raw, [receipt])
        row = analyze_workflow(normalized["workflows"][0])
        self.assertEqual(row["native_accesses"], 1)
        self.assertTrue(normalized["workflows"][0]["native_capture_complete"])
        self.assertIsNone(row["inter_groups"])
        self.assertTrue(row["complete"])

        base_identity = dict(identity, workflow_id="wf-base", policy_mode="base")
        base_raw = {"schema": "ttg-complete-counts-observer-raw-v1", "server_pid": 10,
            "events": [dict(kind="native_access", **base_identity, operation_id="op-1",
                             access_id="a-base", pid=10, resolver_seam="resolve_query",
                             status="returned", cache_keys=[]),
                       dict(kind="sql_block_snapshot", **base_identity, operation_id="op-1",
                            pid=10, snapshot_status="captured", snapshot={"version": 1,
                            "truncated": False, "dropped_bindings": 0, "dropped_entries": 0,
                            "templates": [], "instances": []})],
            "event_count": 2, "dropped": 0, "dropped_by_workflow": {},
            "scope_started": {"wf-base": ["op-1"]},
            "scope_completed": {"wf-base": ["op-1"]}}
        base_receipt = dict(base_identity, expected_operation_ids=["op-1"],
                            observed_operation_ids=["op-1"], receipt_passed=True,
                            correctness_passed=True)
        base_capture = normalize_raw_capture(base_raw, [base_receipt])
        base_row = analyze_workflow(base_capture["workflows"][0])
        self.assertFalse(base_capture["workflows"][0]["block_capture_complete"])
        self.assertIsNone(base_row["inter_groups"])


class ResolverObserverTests(unittest.TestCase):
    def test_nested_resolvers_one_access_with_frame_and_exact_key(self):
        actor = UUID(ACTOR)
        origin = UUID(ROOT)

        class FakeSession:
            def __init__(self):
                self._query_cache = {}

            def query_cache_get(self, key):
                return None

        session = FakeSession()
        query = object()
        planner = types.SimpleNamespace()

        def _sql_pairs(mem, origins, q, upto, probability=None):
            mem.query_cache_get(("ttg_compiled_pairs_v1", origins, "native-shape", actor))
            return ([], [])

        def resolve_query_count(mem, q):
            planner._sql_pairs(mem, [origin], q, 1)
            return 0

        def resolve_query(mem, q):
            return []  # Pure-memory/empty result path: no _sql_pairs.

        def resolve_query_edges(mem, q):
            return []  # Topology-only path: no _sql_pairs.

        def resolve_query_exists(mem, q):
            return bool(planner.resolve_query(mem, q))

        def resolve_query_prefix(mem, q, upto):
            return []  # _topology_node_ids supplied the result.

        planner._sql_pairs = _sql_pairs
        planner.resolve_query_count = resolve_query_count
        planner.resolve_query = resolve_query
        planner.resolve_query_edges = resolve_query_edges
        planner.resolve_query_exists = resolve_query_exists
        planner.resolve_query_prefix = resolve_query_prefix
        observer = CountObserver(planner, FakeSession).install()
        identity = dict(case_id="fixture", app="test", scale="small", repeat_id=0,
                        process_id=10, workflow_id="wf-1", operation_id="op-1",
                        policy_mode="base", fixture_sha256="fixture-sha",
                        input_fingerprint="input-v1", business_source_roots=[os.getcwd()])
        try:
            with observer.workflow_scope(identity):
                code = compile("def handler(planner, mem, query):\n    return planner.resolve_query_count(mem, query)\n",
                               "fixture.jac", "exec")
                namespace = {}
                exec(code, namespace)
                self.assertEqual(namespace["handler"](planner, session, query), 0)
            rows = [r for r in observer.events if r.get("kind") == "native_access"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["status"], "returned")
            self.assertEqual(rows[0]["frame_status"], "tracked")
            self.assertTrue(rows[0]["invocation_id"])
            self.assertEqual(rows[0]["cache_keys"][0]["origin_ids"], [ROOT])
            self.assertEqual(rows[0]["cache_keys"][0]["native_shape_key"], "native-shape")
            self.assertFalse(rows[0]["cache_keys"][0]["lookup_result_non_none"])
            self.assertIsInstance(rows[0]["instruction_offset"], int)
            self.assertIsInstance(rows[0]["source_column"], int)
        finally:
            observer.uninstall()

    def test_exact_native_cache_lookup_is_once_and_empty_tuple_is_non_none(self):
        actor, origin = UUID(ACTOR), UUID(ROOT)
        empty_value = tuple()

        class FakeSession:
            def __init__(self):
                self._query_cache = {}
                self.calls = 0
            def query_cache_get(self, key):
                self.calls += 1
                return empty_value

        planner = types.SimpleNamespace()
        key = ("ttg_compiled_pairs_v1", (origin,), "shape", actor)
        planner._sql_pairs = lambda mem, *args, **kwargs: mem.query_cache_get(key)
        for name in ("resolve_query", "resolve_query_edges", "resolve_query_count",
                     "resolve_query_exists", "resolve_query_prefix"):
            setattr(planner, name, lambda *args, **kwargs: [])
        observer = CountObserver(planner, FakeSession).install()
        session = FakeSession()
        identity = dict(case_id="fixture", app="test", scale="small", repeat_id=0,
            process_id=10, workflow_id="wf-cache", operation_id="op-cache",
            policy_mode="base", fixture_sha256="fixture-sha", input_fingerprint="input-v1",
            business_source_roots=[os.getcwd()])
        try:
            with observer.workflow_scope(identity):
                code = compile("def handler(planner, mem): return planner._sql_pairs(mem)\n",
                               "cache_fixture.jac", "exec")
                ns = {}
                exec(code, ns)
                result = ns["handler"](planner, session)
            self.assertIs(result, empty_value)
            self.assertEqual(session.calls, 1)
            event = next(r for r in observer.events if r.get("kind") == "native_access")
            self.assertEqual(len(event["cache_keys"]), 1)
            self.assertTrue(event["cache_keys"][0]["lookup_result_non_none"])
            self.assertEqual(event["cache_keys"][0]["lookup_status"], "returned")
        finally:
            observer.uninstall()

    def test_block_registry_is_snapshotted_before_close_original_once(self):
        class FakeSession:
            def __init__(self):
                self._query_cache = {}
            def query_cache_get(self, key):
                return None

        marker = {"instances": [{"instance_id": "before-close"}]}
        class FakeRegistry:
            def snapshot(self):
                return marker
        class FakeBackgroundRun:
            def __init__(self):
                self.block_bindings = FakeRegistry()
                self.close_calls = 0
            def close(self, scope_complete=True):
                self.close_calls += 1
                self.block_bindings = None
                return "closed"

        planner = types.SimpleNamespace()
        for name in ("resolve_query", "resolve_query_edges", "resolve_query_count",
                     "resolve_query_exists", "resolve_query_prefix", "_sql_pairs"):
            setattr(planner, name, lambda *args, **kwargs: [])
        observer = CountObserver(planner, FakeSession, background_run_class=FakeBackgroundRun).install()
        identity = dict(case_id="fixture", app="test", scale="small", repeat_id=0,
            process_id=10, workflow_id="wf-close", operation_id="op-close",
            policy_mode="base", fixture_sha256="fixture-sha", input_fingerprint="input-v1",
            business_source_roots=[os.getcwd()])
        run = FakeBackgroundRun()
        try:
            with observer.workflow_scope(identity):
                self.assertEqual(run.close(), "closed")
            self.assertEqual(run.close_calls, 1)
            event = next(r for r in observer.events if r.get("kind") == "sql_block_snapshot")
            self.assertEqual(event["snapshot_status"], "captured")
            self.assertEqual(event["snapshot"], marker)
            self.assertEqual(event["workflow_id"], "wf-close")
        finally:
            observer.uninstall()

    def test_overlapping_async_dispatch_scopes_do_not_chain_profile_twice(self):
        class FakeSession:
            def __init__(self):
                self._query_cache = {}
            def query_cache_get(self, key):
                return None

        planner = types.SimpleNamespace()
        planner.resolve_query = lambda mem, query: []
        for name in ("resolve_query_edges", "resolve_query_count", "resolve_query_exists",
                     "resolve_query_prefix", "_sql_pairs"):
            setattr(planner, name, lambda *args, **kwargs: [])
        observer = CountObserver(planner, FakeSession).install()
        code = compile("async def dispatch(planner, mem):\n    await pause()\n    planner.resolve_query(mem, object())\n",
                       os.path.join(os.getcwd(), "async_app", "server.jac"), "exec")
        namespace = {"pause": lambda: asyncio.sleep(0)}
        exec(code, namespace)

        async def run_one(workflow_id):
            identity = dict(case_id="fixture", app="test", scale="small", repeat_id=0,
                process_id=10, workflow_id=workflow_id, operation_id="op-1",
                policy_mode="off", fixture_sha256="fixture-sha", input_fingerprint="input-v1",
                business_source_roots=[os.getcwd()])
            with observer.workflow_scope(identity):
                await namespace["dispatch"](planner, FakeSession())

        async def run_both():
            await asyncio.gather(run_one("wf-a"), run_one("wf-b"))

        try:
            asyncio.run(run_both())
        finally:
            observer.uninstall()
        rows = [row for row in observer.events if row.get("kind") == "native_access"]
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["workflow_id"] for row in rows}, {"wf-a", "wf-b"})
        self.assertTrue(all(row["frame_status"] == "tracked" for row in rows))

    def test_public_boundaries_count_bypasses_and_deduplicate_nested_calls(self):
        actor = UUID(ACTOR)
        origin = UUID(ROOT)

        class FakeSession:
            def __init__(self):
                self._query_cache = {}

            def query_cache_get(self, key):
                return None

        session = FakeSession()
        planner = types.SimpleNamespace()

        def _sql_pairs(mem, origins, q, upto, probability=None):
            mem.query_cache_get(("ttg_compiled_pairs_v1", origins, "shape", actor))
            return ([], [])

        def resolve_query(mem, q):
            return []  # Models a pure-memory or topology result.

        def resolve_query_edges(mem, q):
            return []  # Models the _topology_node_ids fast path.

        def resolve_query_count(mem, q):
            planner._sql_pairs(mem, [origin], q, 1)
            return 0

        def resolve_query_exists(mem, q):
            return bool(planner.resolve_query(mem, q))

        def resolve_query_prefix(mem, q, upto):
            return []  # Topology-only prefix; no _sql_pairs call.

        planner._sql_pairs = _sql_pairs
        planner.resolve_query = resolve_query
        planner.resolve_query_edges = resolve_query_edges
        planner.resolve_query_count = resolve_query_count
        planner.resolve_query_exists = resolve_query_exists
        planner.resolve_query_prefix = resolve_query_prefix
        observer = CountObserver(planner, FakeSession).install()
        handler_code = compile(
            "def dispatch(planner, mem, q, op):\n"
            "    if op == 'count': return planner.resolve_query_count(mem, q)\n"
            "    if op == 'exists': return planner.resolve_query_exists(mem, q)\n"
            "    if op == 'prefix': return planner.resolve_query_prefix(mem, q, 1)\n"
            "    if op == 'edges': return planner.resolve_query_edges(mem, q)\n"
            "    return planner.resolve_query(mem, q)\n",
            "public_resolvers.jac", "exec")
        namespace = {}
        exec(handler_code, namespace)
        try:
            for op in ("count", "exists", "prefix", "edges", "memory"):
                identity = dict(case_id="fixture", app="test", scale="small", repeat_id=0,
                    process_id=10, workflow_id="wf-public", operation_id=op,
                    policy_mode="off", fixture_sha256="fixture-sha",
                    input_fingerprint="input-v1", business_source_roots=[os.getcwd()])
                with observer.workflow_scope(identity):
                    namespace["dispatch"](planner, session, object(), op)
            rows = [r for r in observer.events if r.get("kind") == "native_access"]
            self.assertEqual(len(rows), 5)
            self.assertEqual([r["resolver_seam"] for r in rows], [
                "resolve_query_count", "resolve_query_exists", "resolve_query_prefix",
                "resolve_query_edges", "resolve_query"])
            self.assertTrue(all(r["frame_status"] == "tracked" for r in rows))
            self.assertEqual(len(rows[0]["cache_keys"]), 1)
            self.assertTrue(all(not r["cache_keys"] for r in rows[1:]))
        finally:
            observer.uninstall()

    def test_runtime_jac_frame_is_never_mislabeled_as_business_source(self):
        class FakeSession:
            def __init__(self):
                self._query_cache = {}
            def query_cache_get(self, key):
                return None

        planner = types.SimpleNamespace()
        planner.resolve_query = lambda mem, query: []
        for name in ("resolve_query_edges", "resolve_query_count", "resolve_query_exists",
                     "resolve_query_prefix", "_sql_pairs"):
            setattr(planner, name, lambda *args, **kwargs: [])
        observer = CountObserver(planner, FakeSession).install()
        identity = dict(case_id="fixture", app="test", scale="small", repeat_id=0,
            process_id=10, workflow_id="wf-runtime", operation_id="op-runtime",
            policy_mode="off", fixture_sha256="fixture-sha", input_fingerprint="input-v1",
            business_source_roots=[os.path.join(os.getcwd(), "business_app")])
        try:
            with observer.workflow_scope(identity):
                runtime_code = compile(
                    "def runtime_call(planner, mem): return planner.resolve_query(mem, object())\n",
                    "/tmp/ttg-runtime/query_planner.impl.jac", "exec")
                ns = {}
                exec(runtime_code, ns)
                ns["runtime_call"](planner, FakeSession())
            row = next(r for r in observer.events if r.get("kind") == "native_access")
            self.assertEqual(row["frame_status"], "jac_frames_outside_business_roots")
            self.assertIsNone(row["invocation_id"])
            self.assertIsNone(row["read_site_id"])
            self.assertIsNone(row["source_file"])
        finally:
            observer.uninstall()

    def test_nearest_eligible_business_frame_skips_intervening_runtime_jac(self):
        class FakeSession:
            def __init__(self):
                self._query_cache = {}
            def query_cache_get(self, key):
                return None

        planner = types.SimpleNamespace()
        planner.resolve_query = lambda mem, query: []
        for name in ("resolve_query_edges", "resolve_query_count", "resolve_query_exists",
                     "resolve_query_prefix", "_sql_pairs"):
            setattr(planner, name, lambda *args, **kwargs: [])
        observer = CountObserver(planner, FakeSession).install()
        app_root = os.path.join(os.getcwd(), "conditional_app")
        identity = dict(case_id="fixture", app="test", scale="small", repeat_id=0,
            process_id=10, workflow_id="wf-nested", operation_id="op-nested",
            policy_mode="base", fixture_sha256="fixture-sha", input_fingerprint="input-v1",
            business_source_roots=[app_root])
        try:
            with observer.workflow_scope(identity):
                runtime_code = compile(
                    "def runtime_call(planner, mem): return planner.resolve_query(mem, object())\n",
                    "/tmp/ttg-runtime/query_planner.impl.jac", "exec")
                runtime_ns = {}
                exec(runtime_code, runtime_ns)
                app_code = compile(
                    "def handler(runtime_call, planner, mem): return runtime_call(planner, mem)\n",
                    os.path.join(app_root, "server.jac"), "exec")
                app_ns = {}
                exec(app_code, app_ns)
                app_ns["handler"](runtime_ns["runtime_call"], planner, FakeSession())
            row = next(r for r in observer.events if r.get("kind") == "native_access")
            self.assertEqual(row["frame_status"], "tracked")
            self.assertEqual(row["source_file"], os.path.realpath(os.path.join(app_root, "server.jac")))
            self.assertTrue(row["invocation_id"])
            self.assertTrue(row["read_site_id"])
            self.assertIsInstance(row["instruction_offset"], int)
            self.assertIsInstance(row["source_column"], int)
        finally:
            observer.uninstall()


if __name__ == "__main__":
    unittest.main()
