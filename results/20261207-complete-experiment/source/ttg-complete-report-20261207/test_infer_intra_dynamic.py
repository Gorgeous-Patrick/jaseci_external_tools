"""Pure synthetic regressions for dynamic SQLBlock/invocation intersection."""
import unittest
import hashlib

from infer_intra_dynamic import derive


def _proof(template, member, site, certificate):
    return dict(template_key=template, member_id=member, read_site_id=site,
                proof_kind="unique_source_site", certificate_key=certificate,
                source_sha256=hashlib.sha256(("source-" + template).encode()).hexdigest(),
                catalog_sha256=hashlib.sha256(("catalog-" + template).encode()).hexdigest(),
                provenance_ref="member-map-" + template)


def _access(access_id, seq, invocation, site, origin="origin-0"):
    return dict(access_id=access_id, seq=seq, invocation_id=invocation,
                read_site_id=site, status="returned",
                cache_keys=[dict(key_status="exact", origin_ids=[origin])])


def _template(template_key="template-1", block_id="block-1", kind="output_tree",
              certificate="tree-cert", member_ids=("A", "B")):
    return dict(template_key=template_key, block_id=block_id, kind=kind,
                source_key="source-key-" + template_key,
                certificate_key=certificate,
                members=[dict(member_id=member) for member in member_ids])


def _group(group_id, template_key, block_id, access_ids, member_ids,
           origins=("origin-0",)):
    return dict(dynamic_sqlblock_id=group_id, template_key=template_key,
                block_id=block_id, native_access_ids=list(access_ids),
                origin_ids=list(origins), member_ids=list(member_ids),
                evidence_method="runtime_observed_native_demand")


def _workflow(**overrides):
    result = dict(workflow_id="wf-1", complete=True,
                  native_capture_complete=True, block_capture_complete=True,
                  member_map_complete=True)
    result.update(overrides)
    return result


class DynamicIntraIntersectionTests(unittest.TestCase):
    def test_jdrive_386_accesses_become_193_frame_local_units(self):
        accesses = []
        origins = []
        for index in range(193):
            origin = f"origin-{index}"
            origins.append(origin)
            accesses.extend([
                _access(f"a{index}-1", index * 2 + 1, f"frame-{index}", "site-A", origin),
                _access(f"a{index}-2", index * 2 + 2, f"frame-{index}", "site-B", origin),
            ])
        block = _group("tree-instance", "template-1", "block-1",
                       [row["access_id"] for row in accesses], ["A", "B"], origins)
        result = derive(_workflow(), accesses, [block], [_template()],
                        [_proof("template-1", "A", "site-A", "tree-cert"),
                         _proof("template-1", "B", "site-B", "tree-cert")])
        self.assertEqual(result["native_accesses"], 386)
        self.assertEqual(result["intra_groups"], 193)
        self.assertEqual(result["intra_uncovered_accesses"], 0)
        self.assertEqual(result["intra_unknown_accesses"], 0)
        self.assertEqual(result["intra_effective_units"], 193)
        self.assertTrue(all(len(group["access_ids"]) == 2 for group in result["groups"]))

    def test_parent_child_parent_accesses_do_not_merge_across_child(self):
        accesses = [_access("a1", 1, "parent", "site-A"),
                    _access("a2", 2, "child", "site-B"),
                    _access("a3", 3, "parent", "site-A")]
        block = _group("tree-instance", "template-1", "block-1",
                       ["a1", "a2", "a3"], ["A", "B"])
        result = derive(_workflow(), accesses, [block], [_template()],
                        [_proof("template-1", "A", "site-A", "tree-cert"),
                         _proof("template-1", "B", "site-B", "tree-cert")])
        self.assertEqual(result["intra_groups"], 0)
        self.assertEqual(result["intra_uncovered_accesses"], 3)
        self.assertEqual([unit["access_id"] for unit in result["singleton_units"]],
                         ["a1", "a2", "a3"])

    def test_different_dynamic_blocks_split_even_in_same_invocation(self):
        accesses = [_access("a1", 1, "frame-1", "site-A"),
                    _access("a2", 2, "frame-1", "site-B")]
        groups = [_group("dynamic-1", "template-1", "block-1", ["a1"], ["A"]),
                  _group("dynamic-2", "template-2", "block-2", ["a2"], ["B"])]
        templates = [_template("template-1", "block-1", member_ids=("A",)),
                     _template("template-2", "block-2", member_ids=("B",))]
        proofs = [_proof("template-1", "A", "site-A", "tree-cert"),
                  _proof("template-2", "B", "site-B", "tree-cert")]
        result = derive(_workflow(), accesses, groups, templates, proofs)
        self.assertEqual(result["intra_groups"], 0)
        self.assertEqual(result["intra_uncovered_accesses"], 2)
        self.assertEqual(result["intra_effective_units"], 2)

    def test_singleton_fallback_is_one_native_unit_not_zero(self):
        result = derive(_workflow(), [_access("a1", 1, "frame-1", "site-X")],
                        [], [], [])
        self.assertEqual(result["intra_groups"], 0)
        self.assertEqual(result["intra_uncovered_accesses"], 1)
        self.assertEqual(result["intra_effective_units"], 1)
        self.assertEqual(result["singleton_units"][0]["status"], "native_singleton_unmerged")

    def test_missing_invocation_stays_explicit_unknown(self):
        accesses = [_access("a1", 1, None, "site-A")]
        block = _group("tree-instance", "template-1", "block-1", ["a1"], ["A"])
        template = _template(member_ids=("A",))
        result = derive(_workflow(), accesses, [block], [template],
                        [_proof("template-1", "A", "site-A", "tree-cert")])
        self.assertEqual(result["intra_groups"], 0)
        self.assertEqual(result["intra_uncovered_accesses"], 0)
        self.assertEqual(result["intra_unknown_accesses"], 1)
        self.assertIsNone(result["intra_effective_units"])
        self.assertEqual(result["singleton_units"][0]["status"], "unknown_native_unit")

    def test_finite_descriptor_without_certificate_key_uses_exact_catalog_binding(self):
        accesses = [_access("a1", 1, "frame-1", "site-A"),
                    _access("a2", 2, "frame-1", "site-B")]
        template = _template(kind="finite", certificate=None)
        block = _group("finite-instance", "template-1", "block-1", ["a1", "a2"], ["A", "B"])
        proofs = [_proof("template-1", "A", "site-A", None),
                  _proof("template-1", "B", "site-B", None)]
        result = derive(_workflow(), accesses, [block], [template], proofs)
        self.assertEqual(result["intra_groups"], 1)
        self.assertEqual(result["intra_effective_units"], 1)
        self.assertIsNone(result["groups"][0]["compatibility_certificate"])
        self.assertIn(hashlib.sha256(b"catalog-template-1").hexdigest(),
                      result["groups"][0]["readunit_identity"])


if __name__ == "__main__":
    unittest.main()
