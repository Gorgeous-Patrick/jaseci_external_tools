"""Focused source/catalog/runtime proof-map tests; no Jac import or compiler."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from hashlib import sha256

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "ttg-complete-counts-20261207"))

from member_proofs import (bind_catalog_source, build_member_proofs, runtime_stats_key,
                           source_binding, validated_intraprocedural_site_map)
from member_proofs_query_locations_v2 import build_member_proofs as build_member_proofs_v2
from analyze import infer_intraprocedural_groups


class MemberProofTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / "server.jac"
        self.source.write_text("walker Main { can read with Root entry { here -> Item; } }\n")
        self.source_ref = source_binding(self.source)
        self.member = dict(member_id="rule-1", rule_id="rule-1",
                           native_shape_key="compiler-digest:rule-1", required=True,
                           line=1, column=21, ability="entry")
        self.descriptor = dict(source_key="walker-source-key", block_id="tree:test",
                               kind="output_tree", certificate_key="cert-1",
                               ability="entry", members=[self.member])
        self.descriptor["member_ids"] = ["rule-1"]
        self.stats_key = runtime_stats_key(self.descriptor)
        self.snapshot = dict(truncated=False, dropped_bindings=0, dropped_entries=0,
            templates=[dict(block_id="tree:test", stats_key=self.stats_key,
                kind="output_tree", certificate_key="cert-1",
                members=[dict(member_id="rule-1", native_shape_key="compiler-digest:rule-1",
                              required=True)])], instances=[])
        catalog = dict(passed=True, source=str(self.source.resolve()),
            source_sha256=self.source_ref["sha256"], walkers=[dict(walker="Main",
            walker_role="business_entry", catalog_sha256="compiled-catalog-hash",
            blocks=[dict(block_id="tree:test", descriptor=self.descriptor)])])
        self.catalog_path = self.root / "catalog.json"
        self.catalog_path.write_text(json.dumps(catalog, sort_keys=True))
        self.catalog_ref = dict(path=str(self.catalog_path),
            sha256=sha256(self.catalog_path.read_bytes()).hexdigest())
        self.catalog = catalog

    def tearDown(self):
        self.tmp.cleanup()

    def _access(self, **updates):
        row = dict(access_id="a1", read_site_id="site-exact",
                   source_file=str(self.source.resolve()), source_line=1,
                   source_column=21, function="Main.entry", frame_status="tracked",
                   invocation_id="invoke-1", cache_keys=[dict(
                       key_status="exact", native_shape_key="different-runtime-key")])
        row.update(updates)
        return row

    def test_unique_catalog_member_maps_from_source_position_not_cache_shape(self):
        result = build_member_proofs(self.catalog, [self.snapshot], [self._access()],
                                     source_ref=self.source_ref, catalog_ref=self.catalog_ref)
        self.assertTrue(result["member_map_complete"])
        self.assertEqual(result["matched_read_sites"], 1)
        proof = result["member_proofs"][0]
        self.assertEqual((proof["member_id"], proof["rule_id"], proof["read_site_id"]),
                         ("rule-1", "rule-1", "site-exact"))
        self.assertEqual(proof["proof_kind"], "compiled_call_rule")

    def test_position_or_ability_mismatch_never_emits_proof(self):
        for changed in ({"source_column": 20}, {"source_column": 22},
                        {"function": "Main.other"},
                        {"source_file": str(self.root / "other.jac")}):
            result = build_member_proofs(self.catalog, [self.snapshot],
                [self._access(**changed)], source_ref=self.source_ref,
                catalog_ref=self.catalog_ref)
            self.assertEqual(result["member_proofs"], [])
            self.assertTrue(result["member_map_complete"])

    def _visit_target_catalog_ref(self, statement_column=21):
        row = dict(block_id="tree:test", member_id="rule-1",
            certificate_key="cert-1", evidence_method="compiler_ast",
            source_file=self.source_ref["path"], source_sha256=self.source_ref["sha256"],
            line=1, column=25, ability="entry", location_kind="visit_target_loc",
            statement_line=1, statement_column=statement_column)
        self.catalog["walkers"][0]["blocks"][0]["member_source_map"] = [row]
        self.catalog_path.write_text(json.dumps(self.catalog, sort_keys=True))
        return dict(path=str(self.catalog_path),
                    sha256=sha256(self.catalog_path.read_bytes()).hexdigest())

    def test_visit_target_query_column_matches_actual_access(self):
        catalog_ref = self._visit_target_catalog_ref()
        result = build_member_proofs_v2(self.catalog, [self.snapshot],
            [self._access(source_column=25)], source_ref=self.source_ref,
            catalog_ref=catalog_ref)
        self.assertEqual(result["matched_read_sites"], 1)
        self.assertEqual(result["member_proofs"][0]["source_column"], 25)

    def test_visit_target_map_rejects_statement_coordinate_mismatch(self):
        catalog_ref = self._visit_target_catalog_ref(statement_column=20)
        with self.assertRaisesRegex(ValueError, "does not bind the original descriptor statement"):
            build_member_proofs_v2(self.catalog, [self.snapshot],
                [self._access(source_column=25)], source_ref=self.source_ref,
                catalog_ref=catalog_ref)

    def test_declared_helper_catalog_rows_are_ignored_not_promoted(self):
        helper = json.loads(json.dumps(self.catalog["walkers"][0]))
        helper["walker"] = "SetupHelper"
        helper["walker_role"] = "source_declared_helper_or_setup"
        self.catalog["walkers"].append(helper)
        self.catalog_path.write_text(json.dumps(self.catalog, sort_keys=True))
        self.catalog_ref["sha256"] = sha256(self.catalog_path.read_bytes()).hexdigest()
        result = build_member_proofs(self.catalog, [self.snapshot], [self._access()],
            source_ref=self.source_ref, catalog_ref=self.catalog_ref)
        self.assertTrue(result["member_map_complete"])
        self.assertEqual(result["matched_read_sites"], 1)

    def test_helper_only_catalog_cannot_prove_business_template(self):
        self.catalog["walkers"][0]["walker_role"] = "source_declared_helper_or_setup"
        self.catalog_path.write_text(json.dumps(self.catalog, sort_keys=True))
        self.catalog_ref["sha256"] = sha256(self.catalog_path.read_bytes()).hexdigest()
        result = build_member_proofs(self.catalog, [self.snapshot], [self._access()],
            source_ref=self.source_ref, catalog_ref=self.catalog_ref)
        self.assertFalse(result["member_map_complete"])
        self.assertEqual(result["member_proofs"], [])

    def test_runtime_template_must_match_exact_compiler_stats_identity(self):
        bad = json.loads(json.dumps(self.snapshot))
        bad["templates"][0]["members"][0]["native_shape_key"] = "other"
        result = build_member_proofs(self.catalog, [bad], [self._access()],
            source_ref=self.source_ref, catalog_ref=self.catalog_ref)
        self.assertFalse(result["member_map_complete"])
        self.assertEqual(result["member_proofs"], [])

    def test_source_or_catalog_mutation_rejects_mapping(self):
        self.source.write_text(self.source.read_text() + "// changed\n")
        with self.assertRaisesRegex(ValueError, "source hash changed"):
            build_member_proofs(self.catalog, [self.snapshot], [self._access()],
                source_ref=self.source_ref, catalog_ref=self.catalog_ref)

    def test_bind_catalog_source_preserves_exact_compiled_path_and_hash(self):
        unbound = dict(self.catalog)
        unbound.pop("source_sha256")
        bound = bind_catalog_source(unbound, self.source_ref)
        self.assertEqual(bound["source_sha256"], self.source_ref["sha256"])
        self.assertEqual(bound["source_ref"], self.source_ref)
        self.assertNotIn("source_sha256", unbound)

    def test_hash_bound_imported_impl_file_can_prove_exact_readsite(self):
        impl = self.root / "server.impl.jac"
        impl.write_text("impl Main.entry { here -> Item; }\n")
        impl_ref = source_binding(impl)
        self.descriptor["members"][0].pop("rule_id")
        self.catalog["walkers"][0]["blocks"][0]["member_source_map"] = [dict(
            block_id="tree:test", member_id="rule-1",
            certificate_key="cert-1", evidence_method="compiler_ast",
            source_file=impl_ref["path"], source_sha256=impl_ref["sha256"],
            line=1, column=21, ability="entry")]
        bound = bind_catalog_source(self.catalog, self.source_ref,
                                    [self.source_ref, impl_ref])
        self.catalog_path.write_text(json.dumps(bound, sort_keys=True))
        catalog_ref = dict(path=str(self.catalog_path),
                           sha256=sha256(self.catalog_path.read_bytes()).hexdigest())
        access = self._access(source_file=impl_ref["path"], source_line=1,
                              source_column=21)
        result = build_member_proofs(bound, [self.snapshot], [access],
                                     source_ref=self.source_ref,
                                     catalog_ref=catalog_ref)
        self.assertTrue(result["member_map_complete"])
        self.assertEqual(result["matched_read_sites"], 1)
        self.assertEqual(result["member_proofs"][0]["proof_kind"], "unique_source_site")
        self.assertEqual(result["member_proofs"][0]["source_ref"], impl_ref["path"])
        self.assertEqual(result["member_proofs"][0]["source_sha256"], impl_ref["sha256"])

    def test_secondary_file_needs_exact_compiler_map_and_hash(self):
        impl = self.root / "server.impl.jac"
        impl.write_text("impl Main.entry { here -> Item; }\n")
        impl_ref = source_binding(impl)
        bound = bind_catalog_source(self.catalog, self.source_ref,
                                    [self.source_ref, impl_ref])
        self.catalog_path.write_text(json.dumps(bound, sort_keys=True))
        catalog_ref = dict(path=str(self.catalog_path),
                           sha256=sha256(self.catalog_path.read_bytes()).hexdigest())
        result = build_member_proofs(bound, [self.snapshot],
            [self._access(source_file=impl_ref["path"], source_line=1,
                          source_column=21)], source_ref=self.source_ref,
            catalog_ref=catalog_ref)
        self.assertFalse(result["member_map_complete"])
        self.assertEqual(result["member_proofs"], [])

    def test_secondary_source_hash_is_checked_before_catalog_binding(self):
        impl = self.root / "server.impl.jac"
        impl.write_text("impl Main.entry { here -> Item; }\n")
        stale = source_binding(impl)
        impl.write_text(impl.read_text() + "// changed\n")
        with self.assertRaisesRegex(ValueError, "source hash changed"):
            bind_catalog_source(self.catalog, self.source_ref,
                               [self.source_ref, stale])

    def test_ambiguous_member_coordinate_keeps_sites_unmapped(self):
        second = dict(self.member, member_id="rule-2", rule_id="rule-2")
        self.descriptor["members"].append(second)
        # The runtime template must contain both exact members too.
        self.snapshot["templates"][0]["members"].append(dict(
            member_id="rule-2", native_shape_key="compiler-digest:rule-2", required=True))
        self.snapshot["templates"][0]["stats_key"] = runtime_stats_key(self.descriptor)
        self.descriptor["member_ids"].append("rule-2")
        self.catalog["walkers"][0]["blocks"][0]["descriptor"] = self.descriptor
        self.catalog_path.write_text(json.dumps(self.catalog, sort_keys=True))
        self.catalog_ref["sha256"] = sha256(self.catalog_path.read_bytes()).hexdigest()
        result = build_member_proofs(self.catalog, [self.snapshot], [self._access()],
            source_ref=self.source_ref, catalog_ref=self.catalog_ref)
        self.assertFalse(result["member_map_complete"])
        self.assertEqual(result["member_proofs"], [])

    def test_recursive_member_without_rule_location_stays_unknown(self):
        member = dict(member_id="1", native_shape_key="source-digest:1", required=True)
        descriptor = dict(source_key="recursive-source", block_id="call-block:test",
            kind="finite", certificate_key="recursive-cert", ability="_helper",
            members=[member])
        descriptor["member_ids"] = ["1"]
        snapshot = dict(truncated=False, dropped_bindings=0, dropped_entries=0,
            templates=[dict(block_id=descriptor["block_id"],
                stats_key=runtime_stats_key(descriptor), kind="finite",
                certificate_key="recursive-cert", members=[member])], instances=[])
        self.catalog["walkers"][0]["blocks"] = [dict(
            block_id=descriptor["block_id"], descriptor=descriptor)]
        self.catalog["walkers"][0]["recursive_calls"] = {"_helper": dict(
            source_digest="recursive-cert", helper_name="_helper", rules=[dict(rule_id=1)])}
        self.catalog_path.write_text(json.dumps(self.catalog, sort_keys=True))
        self.catalog_ref["sha256"] = sha256(self.catalog_path.read_bytes()).hexdigest()
        result = build_member_proofs(self.catalog, [snapshot], [self._access()],
            source_ref=self.source_ref, catalog_ref=self.catalog_ref)
        self.assertFalse(result["member_map_complete"])
        self.assertEqual(result["member_proofs"], [])

    def test_actual_nested_catalog_block_map_binds_recursive_rule_certificate(self):
        member = dict(member_id="1", native_shape_key="source-digest:1", required=True)
        descriptor = dict(source_key="recursive-source", block_id="call-block:test",
            kind="finite", certificate_key="recursive-cert", ability="_helper",
            members=[member])
        descriptor["member_ids"] = ["1"]
        snapshot = dict(truncated=False, dropped_bindings=0, dropped_entries=0,
            templates=[dict(block_id=descriptor["block_id"],
                stats_key=runtime_stats_key(descriptor), kind="finite",
                certificate_key="recursive-cert", members=[member])], instances=[])
        self.catalog["walkers"][0]["blocks"] = [dict(
            block_id=descriptor["block_id"], descriptor=descriptor)]
        self.catalog["walkers"][0]["blocks"][0]["member_source_map"] = [dict(
            block_id=descriptor["block_id"], member_id="1", rule_id=1,
            certificate_key="recursive-cert", evidence_method="compiler_ast",
            source_file=self.source_ref["path"], source_sha256=self.source_ref["sha256"],
            line=1, column=21, ability="_helper")]
        self.catalog_path.write_text(json.dumps(self.catalog, sort_keys=True))
        self.catalog_ref["sha256"] = sha256(self.catalog_path.read_bytes()).hexdigest()
        result = build_member_proofs(self.catalog, [snapshot],
            [self._access(function="Main._helper")], source_ref=self.source_ref,
            catalog_ref=self.catalog_ref)
        self.assertTrue(result["member_map_complete"])
        proof, = result["member_proofs"]
        self.assertEqual(proof["proof_kind"], "compiled_call_rule")
        self.assertEqual((proof["rule_id"], proof["certificate_key"]),
                         ("1", "recursive-cert"))


class IntraInvocationProofTests(unittest.TestCase):
    def test_explicit_source_oracle_map_groups_only_same_real_invocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "server.jac"
            source.write_text("walker Main {}\n")
            receipt = root / "oracle-map.json"
            sref = source_binding(source)
            receipt.write_text(json.dumps(dict(schema="ttg-counts-intraprocedural-map-v1",
                status="validated", source_sha256=sref["sha256"], sites=[dict(
                    read_site_id="site-a", group_key="Main:compatible-read-set",
                    compatibility_certificate="cert", status="certified",
                    evidence_method="validated_source_oracle",
                    source_sha256=sref["sha256"], source_file=sref["path"],
                    source_line=1, source_column=1) ]), sort_keys=True))
            pref = dict(path=str(receipt), sha256=sha256(receipt.read_bytes()).hexdigest())
            rows = validated_intraprocedural_site_map(source_ref=sref, provenance_ref=pref)
            accesses = [dict(access_id="a1", read_site_id="site-a", invocation_id="call-1"),
                        dict(access_id="a2", read_site_id="site-a", invocation_id="call-2")]
            groups, remaining = infer_intraprocedural_groups(accesses, rows)
            self.assertEqual(len(groups), 2)
            self.assertEqual({g["invocation_id"] for g in groups}, {"call-1", "call-2"})
            self.assertEqual(remaining, [])

    def test_unvalidated_or_wrong_hash_map_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "server.jac"
            source.write_text("walker Main {}\n")
            receipt = root / "oracle-map.json"
            sref = source_binding(source)
            receipt.write_text(json.dumps(dict(schema="ttg-counts-intraprocedural-map-v1",
                status="pending", source_sha256=sref["sha256"], sites=[])))
            pref = dict(path=str(receipt), sha256=sha256(receipt.read_bytes()).hexdigest())
            with self.assertRaisesRegex(ValueError, "validated map"):
                # A map cannot be elevated by a caller-supplied row; the bound
                # receipt itself must carry validated status.
                validated_intraprocedural_site_map(source_ref=sref, provenance_ref=pref)


if __name__ == "__main__":
    unittest.main()
