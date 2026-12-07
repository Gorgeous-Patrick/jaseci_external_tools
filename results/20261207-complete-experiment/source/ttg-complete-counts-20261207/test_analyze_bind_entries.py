"""Pure tests for native-demand joins over SQLBlock bind-attempt evidence."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from analyze_bind_entries import candidate_id, derive_join, derive_single_member_entries
from member_proofs import runtime_stats_key


ACTOR = "00000000-0000-0000-0000-000000000011"
EPOCH = "123456"
ORIGIN = "00000000-0000-0000-0000-000000000021"


def descriptor(block_id="finite-read", member_id="m0", *, kind="finite",
               certificate="cert-1", ability="Read.walk"):
    return dict(source_key="source-1", block_id=block_id, kind=kind,
        certificate_key=certificate, ability=ability,
        members=[dict(member_id=member_id, native_shape_key="shape:" + member_id,
                      required=True, rule_id=member_id)])


def proof(desc, site):
    return dict(template_key=runtime_stats_key(desc), member_id=desc["members"][0]["member_id"],
        proof_kind="unique_source_site", provenance_ref="catalog:sha",
        certificate_key=desc["certificate_key"], read_site_id=site,
        source_ref="/app/server.jac", source_sha256="a" * 64,
        source_line=10, source_column=20, catalog_sha256="catalog-sha")


def template(desc):
    key = runtime_stats_key(desc)
    return dict(template_key=key, stats_key=key, block_id=desc["block_id"],
        kind=desc["kind"], certificate_key=desc["certificate_key"],
        source_key=desc["source_key"], members=desc["members"])


def attempt(desc, *, invocation="frame-1", origin=ORIGIN, actor=ACTOR,
            epoch=EPOCH, operation="op-1", scope="scope-1", before=5,
            status="accepted_binding", attempt_seq=1, returned_id=None):
    key = runtime_stats_key(desc)
    cid = candidate_id(key, scope, epoch, actor, origin, desc["kind"])
    pre = dict(descriptor=desc, projection_sql_block_id=desc["block_id"],
        workflow_identity=dict(workflow_id="wf-1"),
        business_frame=dict(invocation_id=invocation, frame_status="tracked",
                            source_file="/app/server.jac", function=desc["ability"]),
        operation_id=operation, actor_id=actor, epoch_id=epoch, origin_id=origin,
        scope_key=scope, native_event_sequence_before=before)
    if status == "accepted_binding":
        post = dict(status=status, returned_instance_id=returned_id or cid,
            template_key=key, member_ids=[m["member_id"] for m in desc["members"]],
            actor_id=actor, epoch_id=epoch, origin_id=origin, scope_key=scope)
    else:
        post = dict(status="declined")
    return dict(attempt_seq=attempt_seq, pre=pre, post=post)


def access(access_id, site, *, invocation="frame-1", origin=ORIGIN,
           actor=ACTOR, epoch=EPOCH, operation="op-1", seq=10):
    return dict(access_id=access_id, seq=seq, status="returned",
        read_site_id=site, invocation_id=invocation, frame_status="tracked",
        source_file="/app/server.jac", source_line=10, source_column=20,
        function="Read.walk", operation_id=operation,
        cache_keys=[dict(key_status="exact", origin_ids=[origin],
                         actor_id=actor, epoch_id=epoch,
                         native_shape_key="native-shape")])


def run_join(accesses, attempts, descs, proofs, conditional=None):
    descriptors = {}
    templates = []
    for desc in descs:
        key = runtime_stats_key(desc)
        descriptors.setdefault(key, []).append(desc)
        templates.append(template(desc))
    return derive_join(accesses, attempts, descriptors, templates, proofs,
                       conditional or {})


class BindEntryJoinTests(unittest.TestCase):
    def test_accepted_and_declined_attempts_count_only_with_native_demand(self):
        desc = descriptor()
        key = runtime_stats_key(desc)
        site = "site-1"
        p = proof(desc, site)
        for status, expected_identity, expected_bound in (
                ("accepted_binding", "accepted_binding", True),
                ("declined", "cap_declined_candidate", False)):
            with self.subTest(status=status):
                joined = run_join([access("a1", site)],
                    [attempt(desc, status=status)], [desc], [p])
                self.assertEqual(len(joined["groups"]), 1)
                group, = joined["groups"]
                self.assertEqual(group["template_key"], key)
                self.assertEqual(group["entry_identity_evidence"], expected_identity)
                self.assertEqual(group["actual_binding"], expected_bound)
                self.assertEqual(joined["uncovered_access_ids"], [])

        no_demand = run_join([], [attempt(desc)], [desc], [p])
        declined_no_demand = run_join([], [attempt(desc, status="declined")], [desc], [p])
        self.assertEqual(no_demand["groups"], [])
        self.assertEqual(declined_no_demand["groups"], [])

    def test_repeated_bound_identity_across_frames_is_one_semantic_read_unit(self):
        desc = descriptor()
        site = "site-repeat"
        proofs = [proof(desc, site)]
        attempts = [attempt(desc, invocation="frame-a", before=2, attempt_seq=1),
                    attempt(desc, invocation="frame-b", before=8, attempt_seq=2)]
        accesses = [access("a1", site, invocation="frame-a", seq=4),
                    access("a2", site, invocation="frame-b", seq=10)]
        joined = run_join(accesses, attempts, [desc], proofs)
        self.assertEqual(len(joined["groups"]), 1)
        self.assertEqual(set(joined["groups"][0]["native_access_ids"]), {"a1", "a2"})
        self.assertEqual(joined["groups"][0]["dynamic_sqlblock_id"],
            candidate_id(runtime_stats_key(desc), "scope-1", EPOCH, ACTOR, ORIGIN, "finite"))

    def test_conditional_entry_requires_same_frame_and_prior_root_demand(self):
        root = descriptor("call-root", "0", ability="GroupValues")
        continuation = descriptor("call-root:continuation", "1", ability="GroupValues")
        root_site, cont_site = "root-site", "continuation-site"
        proofs = [proof(root, root_site), proof(continuation, cont_site)]
        attempts = [attempt(root, invocation="frame-1", before=4)]
        accesses = [access("root-access", root_site, invocation="frame-1", seq=6),
                    access("continuation-access", cont_site, invocation="frame-1", seq=9)]
        rule = {(runtime_stats_key(continuation), "1"): {
            "certificate_key": "cert-1", "root_block_id": "call-root"}}
        joined = run_join(accesses, attempts, [root, continuation], proofs, rule)
        self.assertEqual(len(joined["groups"]), 2)
        derived, = [g for g in joined["groups"]
                    if g["entry_identity_evidence"] == "conditional_compiler_native_entry"]
        self.assertFalse(derived["actual_binding"])
        self.assertEqual(derived["native_access_ids"], ["continuation-access"])
        self.assertEqual(joined["uncovered_access_ids"], [])

    def test_conditional_entry_rejects_cross_frame_epoch_and_pre_bind_access(self):
        root = descriptor("call-root", "0", ability="GroupValues")
        continuation = descriptor("call-root:continuation", "1", ability="GroupValues")
        root_site, cont_site = "root-site", "continuation-site"
        proofs = [proof(root, root_site), proof(continuation, cont_site)]
        root_attempt = attempt(root, invocation="frame-1", before=5)
        root_access = access("root-access", root_site, invocation="frame-1", seq=7)
        rule = {(runtime_stats_key(continuation), "1"): {
            "certificate_key": "cert-1", "root_block_id": "call-root"}}
        bad_accesses = [
            access("continuation-access", cont_site, invocation="frame-2", seq=9),
            access("continuation-access", cont_site, invocation="frame-1", epoch="999", seq=9),
            access("continuation-access", cont_site, invocation="frame-1", seq=4),
        ]
        for bad in bad_accesses:
            with self.subTest(invocation=bad["invocation_id"],
                              epoch=bad["cache_keys"][0]["epoch_id"], seq=bad["seq"]):
                joined = run_join([root_access, bad], [root_attempt],
                    [root, continuation], proofs, rule)
                self.assertEqual(len(joined["groups"]), 1)
                self.assertEqual(joined["groups"][0]["block_id"], "call-root")
                self.assertEqual(joined["uncovered_access_ids"], ["continuation-access"])

    def test_wrong_accepted_instance_id_is_rejected(self):
        desc = descriptor()
        with self.assertRaises(AssertionError):
            run_join([access("a1", "site-1")],
                [attempt(desc, returned_id="wrong-instance")], [desc], [proof(desc, "site-1")])

class SingleMemberDemandTests(unittest.TestCase):
    """A proven one-member block is identified by each actual native demand.

    This deliberately does not require cache-origin or registry-bind evidence:
    OpenMRS/Keycloak resolver reads can be exact native demands without either.
    """

    def setUp(self):
        self.desc = descriptor("single-read", "only", kind="finite")
        self.key = runtime_stats_key(self.desc)
        self.template = template(self.desc)
        self.site = "unique-site"
        self.proof = proof(self.desc, self.site)

    def run_single(self, accesses, proofs=None, templates=None):
        return derive_single_member_entries(
            accesses,
            [self.template] if templates is None else templates,
            [self.proof] if proofs is None else proofs,
            "wf-1",
        )

    def test_same_origin_repeated_native_reads_are_distinct_units(self):
        accesses = [
            dict(access("a1", self.site, seq=1), cache_keys=[]),
            dict(access("a2", self.site, seq=2), cache_keys=[]),
            dict(access("a3", self.site, seq=3), cache_keys=[]),
        ]
        result = self.run_single(accesses)
        self.assertEqual(len(result["groups"]), 3)
        self.assertEqual(
            {g["native_access_ids"][0] for g in result["groups"]},
            {"a1", "a2", "a3"},
        )
        self.assertTrue(all(g["origin_ids"] == [] for g in result["groups"]))
        self.assertEqual(result["uncovered_access_ids"], [])

    def test_ambiguous_source_proof_is_unknown_not_a_group(self):
        second_desc = descriptor("other-single-read", "other-member")
        second = proof(second_desc, self.site)
        result = self.run_single(
            [dict(access("ambiguous", self.site), cache_keys=[])],
            proofs=[self.proof, second],
            templates=[self.template, template(second_desc)],
        )
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["unknowns"][0]["access_id"], "ambiguous")
        self.assertEqual(result["uncovered_access_ids"], ["ambiguous"])

    def test_unmatched_native_access_remains_uncovered(self):
        result = self.run_single(
            [dict(access("unmatched", "different-site"), cache_keys=[])])
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["uncovered_access_ids"], ["unmatched"])

    def test_multi_member_template_is_not_counted_by_single_member_rule(self):
        multi = descriptor("multi-read", "first")
        multi["members"].append(dict(member_id="second", native_shape_key="shape:second",
                                     required=True, rule_id="second"))
        multi_template = template(multi)
        result = self.run_single(
            [dict(access("multi", self.site), cache_keys=[])],
            proofs=[proof(multi, self.site)], templates=[multi_template])
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["uncovered_access_ids"], ["multi"])


if __name__ == "__main__":
    unittest.main()
