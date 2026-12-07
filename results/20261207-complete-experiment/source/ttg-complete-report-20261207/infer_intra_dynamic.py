"""Conservative strict-intra grouping from observed dynamic SQLBlock partitions.

This offline postprocessor never infers from static templates, same-frame
assumptions, or source statement counts. It accepts only native Access IDs
already linked by the count analyzer to a runtime-demanded SQLBlock, with a
hash/provenance-bound template and unique member/read-site proofs. It then
intersects those Accesses with the actual invocation IDs and observed sequence.

Grouping is limited to consecutive native Access events with the same exact
invocation and same compatible dynamic SQLBlock read unit. A change of
invocation, block, or an unproven Access ends the current run. Runs of one
remain explicit singleton native units. This is a conservative observed
partition, not an optimal grouping or alternate-SQL performance estimate.

Input JSON schema (one accepted complete workflow):
  workflow: {workflow_id, complete, native_capture_complete,
             block_capture_complete, member_map_complete}
  native_accesses: observer Access rows (access_id, seq, invocation_id,
                   read_site_id, cache_keys, ...)
  dynamic_sqlblock_groups: validated analyzer rows with
      dynamic_sqlblock_id, template_key, block_id, native_access_ids,
      origin_ids, member_ids, evidence_method
  templates: normalized descriptors with template_key, block_id,
      source_key, kind, certificate_key, members[{member_id, ...}]
  member_proofs: validated analyzer proof rows with template_key, member_id,
      read_site_id, certificate_key, source_sha256, catalog_sha256,
      provenance_ref, proof_kind

The CLI reads only the explicitly supplied JSON and writes one JSON result.
No runtime, database, SQL, performance, or raw observer files are imported.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path


SCHEMA = "ttg-dynamic-sqlblock-intra-intersection-v1"
VALID_PROOF_KINDS = {"compiled_call_rule", "unique_source_site", "native_shape_key"}


class InputError(ValueError):
    """Input cannot support a safe partition."""


def _is_sha256(value):
    if type(value) is not str or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _unique(rows, key, label):
    result = {}
    for row in rows:
        value = row.get(key) if type(row) is dict else None
        if type(value) is not str or not value:
            raise InputError(f"{label} row lacks {key}")
        if value in result:
            raise InputError(f"duplicate {label} identity: {value}")
        result[value] = row
    return result


def _proof_index(member_proofs):
    result = defaultdict(list)
    for proof in member_proofs:
        if type(proof) is not dict:
            raise InputError("member proof must be an object")
        key = (proof.get("template_key"), proof.get("member_id"))
        if not all(type(value) is str and value for value in key):
            raise InputError("member proof lacks template/member identity")
        result[key].append(proof)
    return result


def _has_bound_proof(proof, certificate_key):
    return (
        proof.get("proof_kind") in VALID_PROOF_KINDS
        and type(proof.get("read_site_id")) is str and bool(proof["read_site_id"])
        and proof.get("certificate_key") == certificate_key
        and _is_sha256(proof.get("source_sha256"))
        and _is_sha256(proof.get("catalog_sha256"))
        and type(proof.get("provenance_ref")) is str and bool(proof["provenance_ref"])
    )


def _access_has_origin(access, origin_ids):
    keys = access.get("cache_keys")
    if type(keys) is not list or not keys:
        return False
    found = set()
    for key in keys:
        if type(key) is not dict or key.get("key_status") != "exact":
            continue
        origins = key.get("origin_ids")
        if type(origins) is list:
            found.update(origin for origin in origins if type(origin) is str)
    return bool(found.intersection(origin_ids))


def _certify_dynamic_group(group, templates, proofs_by_member, access_by_id):
    """Return a read-unit token and its per-Access proof, or a decline reason."""
    if group.get("evidence_method") != "runtime_observed_native_demand":
        return None, {}, "dynamic_demand_not_runtime_validated"
    template_key = group.get("template_key")
    template = templates.get(template_key)
    if template is None:
        return None, {}, "template_descriptor_missing"
    block_id = group.get("block_id")
    if not block_id or block_id != template.get("block_id"):
        return None, {}, "block_identity_mismatch"
    certificate_key = template.get("certificate_key")
    if type(template.get("kind")) is not str or not template["kind"]:
        return None, {}, "template_kind_missing"
    kind = template["kind"]
    if kind == "output_tree" and (type(certificate_key) is not str or not certificate_key):
        return None, {}, "tree_certificate_missing"
    if certificate_key is not None and (type(certificate_key) is not str or not certificate_key):
        return None, {}, "certificate_identity_invalid"
    if certificate_key is None and kind != "finite":
        return None, {}, "uncertified_nonfinite_readunit"

    member_ids = group.get("member_ids")
    access_ids = group.get("native_access_ids")
    origin_ids = group.get("origin_ids")
    if (type(member_ids) is not list or not member_ids
            or any(type(value) is not str or not value for value in member_ids)
            or len(member_ids) != len(set(member_ids))):
        return None, {}, "dynamic_member_partition_invalid"
    if (type(access_ids) is not list or not access_ids
            or any(type(value) is not str or value not in access_by_id for value in access_ids)
            or len(access_ids) != len(set(access_ids))):
        return None, {}, "dynamic_access_partition_invalid"
    if (type(origin_ids) is not list or not origin_ids
            or any(type(value) is not str or not value for value in origin_ids)
            or len(origin_ids) != len(set(origin_ids))):
        return None, {}, "dynamic_origin_partition_invalid"

    members = template.get("members")
    if type(members) is not list:
        return None, {}, "template_members_missing"
    template_member_ids = [m.get("member_id") for m in members if type(m) is dict]
    if (len(template_member_ids) != len(members)
            or any(type(value) is not str or not value for value in template_member_ids)
            or len(template_member_ids) != len(set(template_member_ids))
            or not set(member_ids) <= set(template_member_ids)):
        return None, {}, "dynamic_members_not_in_template"

    matched_member_by_access = {}
    for access_id in access_ids:
        access = access_by_id[access_id]
        read_site = access.get("read_site_id")
        matched = []
        for member_id in member_ids:
            for proof in proofs_by_member.get((template_key, member_id), []):
                if proof.get("read_site_id") == read_site and _has_bound_proof(proof, certificate_key):
                    matched.append((member_id, proof))
        if len(matched) != 1:
            return None, {}, "access_to_member_proof_missing_or_ambiguous"
        if not _access_has_origin(access, set(origin_ids)):
            return None, {}, "access_origin_does_not_match_dynamic_partition"
        matched_member_by_access[access_id] = matched[0]
    if {member for member, _ in matched_member_by_access.values()} != set(member_ids):
        return None, {}, "dynamic_member_set_differs_from_access_proofs"

    catalog_hashes = {proof.get("catalog_sha256")
                      for _, proof in matched_member_by_access.values()}
    if len(catalog_hashes) != 1:
        return None, {}, "member_proofs_do_not_share_one_catalog"
    if certificate_key is None and kind != "finite":
        return None, {}, "finite_descriptor_kind_unverified"
    readunit_identity = (f"certificate:{certificate_key}" if certificate_key is not None
                         else f"finite:{template_key}:{block_id}:{next(iter(catalog_hashes))}")
    token = (group["dynamic_sqlblock_id"], template_key, block_id, readunit_identity)
    return token, matched_member_by_access, None


def derive(workflow: dict, native_accesses: list, dynamic_sqlblock_groups: list,
           templates: list, member_proofs: list) -> dict:
    """Derive consecutive same-invocation intersections, fail-closed per unit."""
    if type(workflow) is not dict:
        raise InputError("workflow identity/status must be an object")
    workflow_id = workflow.get("workflow_id")
    if type(workflow_id) is not str or not workflow_id:
        raise InputError("workflow_id is required")
    inputs = {"native_accesses": native_accesses,
              "dynamic_sqlblock_groups": dynamic_sqlblock_groups,
              "templates": templates, "member_proofs": member_proofs}
    for field, value in inputs.items():
        if type(value) is not list:
            raise InputError(f"{field} must be a list")

    # Without complete workflow/access capture there is no valid denominator.
    if (workflow.get("complete") is not True
            or workflow.get("native_capture_complete") is not True):
        return dict(schema=SCHEMA, workflow_id=workflow_id, status="unknown",
                    native_accesses=None, intra_groups=None,
                    intra_uncovered_accesses=None, groups=[], singleton_units=[],
                    reason="workflow_or_native_access_capture_incomplete")

    access_by_id = _unique(native_accesses, "access_id", "native Access")
    template_by_key = _unique(templates, "template_key", "template")
    _unique(dynamic_sqlblock_groups, "dynamic_sqlblock_id", "dynamic SQLBlock")
    proofs_by_member = _proof_index(member_proofs)
    access_claims = defaultdict(list)
    invalid_group_reasons = {}
    token_by_access = {}
    member_by_access = {}
    block_proof_by_token = {}

    if workflow.get("block_capture_complete") is True:
        for group in dynamic_sqlblock_groups:
            token, member_map, reason = _certify_dynamic_group(
                group, template_by_key, proofs_by_member, access_by_id)
            if reason:
                invalid_group_reasons[group["dynamic_sqlblock_id"]] = reason
                continue
            block_proof_by_token[token] = {
                "certificate_key": template_by_key[token[1]].get("certificate_key"),
                "readunit_identity": token[3],
                "template_key": token[1],
                "block_id": token[2],
                "provenance_refs": sorted({proof["provenance_ref"]
                                           for _, proof in member_map.values()}),
                "source_hashes": sorted({proof["source_sha256"]
                                         for _, proof in member_map.values()}),
                "catalog_hashes": sorted({proof["catalog_sha256"]
                                          for _, proof in member_map.values()}),
            }
            for access_id, member_proof in member_map.items():
                access_claims[access_id].append(token)
                member_by_access.setdefault(access_id, []).append(member_proof)

    conflict_ids = {access_id for access_id, tokens in access_claims.items() if len(tokens) != 1}
    for access_id, tokens in access_claims.items():
        if len(tokens) == 1:
            token_by_access[access_id] = tokens[0]

    sequence_values = [row.get("seq") for row in native_accesses]
    ordered = all(type(value) is int and value > 0 for value in sequence_values)
    ordered = ordered and len(sequence_values) == len(set(sequence_values))
    sequence_reason = None if ordered else "missing_or_ambiguous_access_sequence"
    events = sorted(native_accesses, key=lambda row: row["seq"]) if ordered else list(native_accesses)

    groups = []
    singleton_units = []
    run = []
    run_token = None
    run_invocation = None

    def flush_run():
        nonlocal run, run_token, run_invocation
        if not run:
            return
        if len(run) >= 2 and run_token is not None:
            ordinal = len(groups) + 1
            proof = block_proof_by_token[run_token]
            groups.append(dict(
                group_id=f"{workflow_id}:intra:{ordinal}",
                invocation_id=run_invocation,
                dynamic_sqlblock_id=run_token[0],
                template_key=run_token[1],
                block_id=run_token[2],
                compatibility_certificate=proof["certificate_key"],
                readunit_identity=proof["readunit_identity"],
                access_ids=[row["access_id"] for row in run],
                member_ids=[member_by_access[row["access_id"]][0][0] for row in run],
                sequence_start=run[0]["seq"],
                sequence_end=run[-1]["seq"],
                provenance_refs=proof["provenance_refs"],
                source_hashes=proof["source_hashes"],
                catalog_hashes=proof["catalog_hashes"],
                evidence_method="runtime_observed_native_access_intersected_with_certified_dynamic_readunit"))
        else:
            row = run[0]
            access_id = row["access_id"]
            if sequence_reason:
                reason = sequence_reason
            elif access_id in conflict_ids:
                reason = "access_claimed_by_multiple_dynamic_sqlblocks"
            elif row.get("invocation_id") is None:
                reason = "invocation_unobserved"
            elif access_id not in token_by_access:
                reason = "no_unique_compatible_dynamic_readunit_proof"
            else:
                reason = "singleton_run_after_invocation_or_readunit_boundary"
            unknown = reason in {"missing_or_ambiguous_access_sequence", "invocation_unobserved"}
            singleton_units.append(dict(access_id=access_id, invocation_id=row.get("invocation_id"),
                                        sequence=row.get("seq"),
                                        dynamic_sqlblock_id=(token_by_access.get(access_id) or [None])[0],
                                        status="unknown_native_unit" if unknown else "native_singleton_unmerged",
                                        reason=reason))
        run = []
        run_token = None
        run_invocation = None

    for row in events:
        access_id = row["access_id"]
        invocation = row.get("invocation_id")
        token = token_by_access.get(access_id)
        eligible = ordered and type(invocation) is str and bool(invocation) and token is not None
        if not eligible:
            flush_run()
            run = [row]
            run_token = None
            run_invocation = invocation if type(invocation) is str else None
            flush_run()
            continue
        if run and (run_token != token or run_invocation != invocation):
            flush_run()
        if not run:
            run_token = token
            run_invocation = invocation
        run.append(row)
    flush_run()

    partitioned_accesses = [access_id for group in groups for access_id in group["access_ids"]]
    partitioned_accesses.extend(unit["access_id"] for unit in singleton_units)
    if len(partitioned_accesses) != len(native_accesses) or set(partitioned_accesses) != set(access_by_id):
        raise InputError("derived groups and singleton units do not exactly partition native Accesses")

    unknown_count = sum(unit["status"] == "unknown_native_unit" for unit in singleton_units)
    fallback_count = len(singleton_units) - unknown_count
    status = "complete" if workflow.get("block_capture_complete") is True else "partial"
    if invalid_group_reasons or conflict_ids or sequence_reason or unknown_count:
        status = "partial"
    return dict(
        schema=SCHEMA,
        workflow_id=workflow_id,
        status=status,
        native_accesses=len(native_accesses),
        intra_groups=len(groups),
        intra_uncovered_accesses=fallback_count,
        intra_unknown_accesses=unknown_count,
        intra_effective_units=(len(groups) + fallback_count if unknown_count == 0 else None),
        groups=groups,
        singleton_units=singleton_units,
        invalid_dynamic_groups=invalid_group_reasons,
        conflicting_access_ids=sorted(conflict_ids),
        sequence_order_status="complete" if ordered else "unknown",
        dynamic_group_count_input=len(dynamic_sqlblock_groups)
            if workflow.get("block_capture_complete") is True else None,
        notes=[
            "Only consecutive Access events with the same invocation and certified dynamic read unit are grouped.",
            "A transition to another observed invocation or any unproven Access splits a run.",
            "Known singleton fallbacks remain native units; missing frame/order evidence stays unknown.",
            "This is not an optimal grouping or SQL performance estimate.",
        ])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_json", type=Path, help="One validated complete workflow bundle")
    parser.add_argument("output_json", type=Path, help="New output path; existing files are not replaced")
    args = parser.parse_args()
    raw = args.input_json.read_bytes()
    payload = json.loads(raw)
    result = derive(payload.get("workflow"), payload.get("native_accesses"),
                    payload.get("dynamic_sqlblock_groups"), payload.get("templates"),
                    payload.get("member_proofs"))
    result["input_ref"] = {"path": str(args.input_json.resolve()),
                           "sha256": hashlib.sha256(raw).hexdigest()}
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    with args.output_json.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps({"output": str(args.output_json.resolve()),
                      "sha256": hashlib.sha256(args.output_json.read_bytes()).hexdigest(),
                      "workflow_id": result["workflow_id"],
                      "status": result["status"]}, sort_keys=True))


if __name__ == "__main__":
    main()
