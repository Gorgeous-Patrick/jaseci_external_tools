"""Focused fixtures for certified recursive child-read joins."""
import unittest
import hashlib
import json

from join_certified_dependencies import derive


CERT = "cert-123"
BLOCK = "call-block-123"
_members = [("0", CERT + ":0", True), ("1", CERT + ":1", True)]
TEMPLATE = hashlib.sha256(json.dumps(
    ["source-123", BLOCK, "finite", CERT, _members], separators=(",", ":")
).encode()).hexdigest()
CATALOG_SHA = "a" * 64
CATALOG_PATH = "/fixture/compiled-catalog.json"
ACTOR = "actor-1"
EPOCH = "epoch-1"
ROOT = "root-1"


def _rule(rule_id, origin_rule, line, site):
    return dict(rule_id=rule_id, origin_rule=origin_rule,
                conditional_transition=False, source_type="Concept",
                source_file="/fixture/server.jac", source_sha256="source-sha",
                line=line, column=9, read_site_id=site)


def _access(aid, seq, op, frame, line, site, origin, *, epoch=EPOCH, actor=ACTOR):
    return dict(access_id=aid, seq=seq, operation_id=op, invocation_id=frame,
                source_line=line, function="ConceptSetRead.expand", read_site_id=site,
                status="returned", cache_keys=[dict(key_status="exact", actor_id=actor,
                    epoch_id=epoch, origin_ids=[origin])])


def _inputs(children=("child-a", "child-b")):
    r0, r1 = _rule(0, None, 22, "site-root"), _rule(1, 0, 25, "site-child")
    member_rows = [dict(block_id=BLOCK, certificate_key=CERT, **r) for r in (r0, r1)]
    cert = dict(source_digest=CERT, sql_block_id=BLOCK, helper_name="expand",
                rules=[dict(rule_id=0, origin_rule=None, conditional_transition=False),
                       dict(rule_id=1, origin_rule=0, conditional_transition=False)])
    descriptor = dict(source_key="source-123", block_id=BLOCK, kind="finite", certificate_key=CERT,
                      member_ids=["0", "1"],
                      members=[dict(member_id="0", native_shape_key=CERT + ":0", required=True),
                               dict(member_id="1", native_shape_key=CERT + ":1", required=True)])
    catalog_doc = dict(walkers=[dict(name="ConceptSetRead",
        recursive_calls={"expand": cert}, blocks=[dict(block_id=BLOCK, descriptor=descriptor,
                                                        member_source_map=member_rows)])])
    template = dict(template_key=TEMPLATE, block_id=BLOCK, kind="finite",
                    certificate_key=CERT,
                    members=descriptor["members"])
    instance = dict(instance_id="instance-1", template_key=TEMPLATE, scope_id="scope-1",
                    actor_id=ACTOR, epoch_id=EPOCH, bound_origin_id=ROOT)
    root = _access("root-access", 1, "op-1", "frame-1", 22, "site-root", ROOT)
    accesses = [root]
    proofs = []
    for rid, site, line in (("0", "site-root", 22), ("1", "site-child", 25)):
        proofs.append(dict(template_key=TEMPLATE, member_id=rid, rule_id=rid,
            proof_kind="compiled_call_rule", certificate_key=CERT, read_site_id=site,
            source_ref="/fixture/server.jac", source_sha256="source-sha",
            catalog_sha256=CATALOG_SHA, source_line=line, source_column=9,
            provenance_ref=CATALOG_PATH))
    for ix, child in enumerate(children):
        accesses.append(_access(f"child-access-{ix}", ix + 2, "op-1", "frame-1",
                                25, "site-child", child))
    group = dict(dynamic_sqlblock_id="instance-1", template_key=TEMPLATE,
                 block_id=BLOCK, kind="finite", evidence_method="runtime_observed_native_demand",
                 native_access_ids=["root-access"], origin_ids=[ROOT], member_ids=["0"])
    blocks = dict(capture_complete=True, templates=[template], instances=[instance], activations=[],
                  member_proofs=proofs)
    proof_doc = dict(member_proofs=proofs,
                     catalog_ref=dict(path=CATALOG_PATH, sha256=CATALOG_SHA))
    catalog = dict(document=catalog_doc,
                   catalog_ref=dict(path=CATALOG_PATH, sha256=CATALOG_SHA))
    return accesses, [group], blocks, proof_doc, catalog


class CertifiedDependencyJoinTests(unittest.TestCase):
    def test_two_child_origins_join_to_same_certified_parent_instance(self):
        args = _inputs()
        result = derive(*args)
        self.assertEqual(result["uncovered_access_ids"], [])
        self.assertEqual(len(result["dependency_joins"]), 2)
        self.assertEqual({j["child_origin_ids"][0] for j in result["dependency_joins"]},
                         {"child-a", "child-b"})
        self.assertEqual(result["groups"][0]["dynamic_sqlblock_id"], "instance-1")
        self.assertEqual(result["groups"][0]["native_access_ids"],
                         ["child-access-0", "child-access-1", "root-access"])
        self.assertEqual(result["groups"][0]["member_ids"], ["0", "1"])

    def test_cross_frame_child_is_not_joined(self):
        args = _inputs(children=())
        args[0].append(_access("foreign-frame", 2, "op-1", "frame-2", 25,
                               "site-child", "child-a"))
        result = derive(*args)
        self.assertEqual(result["dependency_joins"], [])
        self.assertEqual(result["uncovered_access_ids"], ["foreign-frame"])

    def test_cross_operation_child_is_not_joined(self):
        args = _inputs(children=())
        args[0].append(_access("foreign-op", 2, "op-2", "frame-1", 25,
                               "site-child", "child-a"))
        result = derive(*args)
        self.assertEqual(result["dependency_joins"], [])
        self.assertEqual(result["uncovered_access_ids"], ["foreign-op"])

    def test_epoch_mismatch_is_not_joined(self):
        args = _inputs(children=())
        args[0].append(_access("wrong-epoch", 2, "op-1", "frame-1", 25,
                               "site-child", "child-a", epoch="epoch-2"))
        result = derive(*args)
        self.assertEqual(result["dependency_joins"], [])
        self.assertEqual(result["uncovered_access_ids"], ["wrong-epoch"])

    def test_wrong_certificate_stays_uncovered(self):
        args = _inputs(children=())
        args[3]["member_proofs"][1]["certificate_key"] = "other-cert"
        args[0].append(_access("wrong-cert", 2, "op-1", "frame-1", 25,
                               "site-child", "child-a"))
        result = derive(*args)
        self.assertEqual(result["dependency_joins"], [])
        self.assertEqual(result["uncovered_access_ids"], ["wrong-cert"])

    def test_ambiguous_root_group_is_not_joined(self):
        args = _inputs(children=("child-a",))
        duplicate = dict(args[1][0], dynamic_sqlblock_id="instance-2",
                         native_access_ids=["root-access"])
        args[1].append(duplicate)
        args[2]["instances"].append(dict(args[2]["instances"][0], instance_id="instance-2"))
        result = derive(*args)
        self.assertEqual(result["dependency_joins"], [])
        self.assertEqual(result["uncovered_access_ids"], ["child-access-0"])
        self.assertIn("ambiguous_root_instance", {u["reason"] for u in result["unknowns"]})

    def test_actual_normalizer_template_shape_uses_member_list_not_top_level_ids(self):
        args = _inputs(children=("child-a", "child-b"))
        self.assertNotIn("member_ids", args[2]["templates"][0])
        result = derive(*args)
        self.assertEqual(len(result["dependency_joins"]), 2)

    def test_missing_catalog_reference_fails_closed(self):
        args = _inputs(children=("child-a",))
        args = list(args)
        args[4] = args[4]["document"]
        with self.assertRaises(ValueError):
            derive(*args)


if __name__ == "__main__":
    unittest.main()
