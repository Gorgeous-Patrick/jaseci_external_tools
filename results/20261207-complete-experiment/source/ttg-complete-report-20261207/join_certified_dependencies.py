"""Offline join for certified child-read members of recursive SQLBlocks.

This postprocessor extends only already-linked runtime SQLBlock groups. It
does not create a block from a publication, template, or source declaration.
The additional member is accepted only when its compiled certificate names
rule 0 as its nonconditional parent, and the observed native Access belongs to
the same operation and helper frame as the uniquely linked rule-0 Access.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json


class JoinError(ValueError):
    pass


def _index(rows, field, label):
    if type(rows) is not list:
        raise JoinError(f"{label} must be a list")
    out = {}
    for row in rows:
        if type(row) is not dict:
            raise JoinError(f"{label} row must be an object")
        value = row.get(field)
        if type(value) is not str or not value or value in out:
            raise JoinError(f"{label} has missing or duplicate {field}")
        out[value] = row
    return out


def _catalog_document(catalog):
    """Accept a caller-verified {document, catalog_ref} envelope only."""
    if (type(catalog) is not dict or type(catalog.get("document")) is not dict
            or type(catalog.get("catalog_ref")) is not dict):
        raise JoinError("catalog must include its caller-verified catalog_ref")
    ref = catalog["catalog_ref"]
    if (type(ref.get("path")) is not str or not ref["path"]
            or type(ref.get("sha256")) is not str or len(ref["sha256"]) != 64):
        raise JoinError("catalog_ref requires path and SHA-256")
    return catalog["document"], ref


def _catalog_blocks(catalog):
    if type(catalog.get("walkers")) is not list:
        raise JoinError("catalog.walkers is required")
    rows = []
    for walker in catalog["walkers"]:
        if type(walker) is not dict:
            continue
        recursive = walker.get("recursive_calls")
        if type(recursive) is not dict:
            continue
        for helper, cert in recursive.items():
            if type(cert) is not dict or type(cert.get("rules")) is not list:
                continue
            for block in walker.get("blocks", []):
                if type(block) is not dict or type(block.get("descriptor")) is not dict:
                    continue
                desc = block["descriptor"]
                if (desc.get("certificate_key") != cert.get("source_digest")
                        or desc.get("block_id") != cert.get("sql_block_id")):
                    continue
                rows.append(dict(walker=walker, helper=helper, cert=cert,
                                 block=block, descriptor=desc))
    return rows


def _proofs_by_template(member_proofs, catalog_ref):
    if type(member_proofs) is dict:
        proof_ref = member_proofs.get("catalog_ref")
        if proof_ref != catalog_ref:
            raise JoinError("member-proof catalog_ref differs from caller-verified catalog")
        member_proofs = member_proofs.get("member_proofs")
    if type(member_proofs) is not list:
        raise JoinError("member_proofs must be a proof list or bound proof document")
    result = defaultdict(list)
    for proof in member_proofs:
        if type(proof) is dict:
            result[(proof.get("template_key"), str(proof.get("member_id")))].append(proof)
    return result


def _exact_member_proof(access, proof_rows, template, member, rule_row, cert, catalog_ref):
    matches = []
    for proof in proof_rows.get((template.get("template_key"), str(member.get("member_id"))), []):
        if (proof.get("proof_kind") != "compiled_call_rule"
                or str(proof.get("rule_id")) != str(rule_row.get("rule_id"))
                or proof.get("certificate_key") != cert.get("source_digest")
                or proof.get("catalog_sha256") != catalog_ref.get("sha256")
                or proof.get("provenance_ref") != catalog_ref.get("path")
                or proof.get("read_site_id") != access.get("read_site_id")
                or proof.get("source_sha256") != rule_row.get("source_sha256")
                or proof.get("source_ref") != rule_row.get("source_file")
                or proof.get("source_line") != rule_row.get("line")
                or proof.get("source_column") != rule_row.get("column")):
            continue
        matches.append(proof)
    return matches


def _key_identity(access):
    keys = access.get("cache_keys")
    if type(keys) is not list or not keys:
        return None
    identities, origins = set(), []
    for key in keys:
        if type(key) is not dict or key.get("key_status") != "exact":
            return None
        actor, epoch = key.get("actor_id"), key.get("epoch_id")
        ids = key.get("origin_ids")
        if (type(actor) is not str or not actor or type(epoch) is not str or not epoch
                or type(ids) is not list or not ids
                or any(type(item) is not str or not item for item in ids)
                or len(ids) != len(set(ids))):
            return None
        identities.add((actor, epoch))
        origins.extend(ids)
    if len(identities) != 1 or len(origins) != len(set(origins)):
        return None
    actor, epoch = next(iter(identities))
    return actor, epoch, tuple(origins)


def _function_matches(access, helper):
    function = access.get("function")
    return type(function) is str and function.rsplit(".", 1)[-1] == helper


def _descriptor_stats_key(descriptor):
    members = descriptor.get("members")
    if type(members) is not list:
        return None
    identity = [descriptor.get("source_key"), descriptor.get("block_id"),
                descriptor.get("kind"), descriptor.get("certificate_key"),
                [(m.get("member_id"), m.get("native_shape_key"), m.get("required", True))
                 for m in members if type(m) is dict]]
    if len(identity[4]) != len(members):
        return None
    return sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()


def derive(accesses, dynamic_groups, normalized_blocks, member_proofs, catalog):
    """Join certified child reads into existing root-linked dynamic groups.

    `normalized_blocks` is the result of ``normalize_block_snapshots``. The
    return value contains copied/extended groups, all still-uncovered Access
    IDs, explicit rejected candidate reasons, and the exact dependency joins.
    """
    access_by_id = _index(accesses, "access_id", "accesses")
    group_rows = deepcopy(dynamic_groups)
    _index(group_rows, "dynamic_sqlblock_id", "dynamic_groups")
    if type(normalized_blocks) is not dict:
        raise JoinError("normalized_blocks must be an object")
    if normalized_blocks.get("capture_complete") is not True:
        grouped = {aid for row in group_rows for aid in row.get("native_access_ids", [])}
        return dict(groups=group_rows,
                    uncovered_access_ids=sorted(set(access_by_id) - grouped),
                    dependency_joins=[],
                    unknowns=[dict(reason="block_capture_incomplete")])

    catalog_doc, catalog_ref = _catalog_document(catalog)
    templates = _index(normalized_blocks.get("templates"), "template_key", "templates")
    instances = _index(normalized_blocks.get("instances"), "instance_id", "instances")
    proofs = _proofs_by_template(member_proofs, catalog_ref)
    catalog_rows = _catalog_blocks(catalog_doc)
    catalog_hash = catalog_ref["sha256"]

    # Resolve existing root-linked groups to one exact recursive certificate.
    roots = []
    unknowns = []
    for group in group_rows:
        instance_id = group["dynamic_sqlblock_id"]
        instance = instances.get(instance_id)
        if instance is None:
            continue
        template = templates.get(instance.get("template_key"))
        if (template is None or group.get("template_key") != instance.get("template_key")
                or group.get("block_id") != template.get("block_id")):
            continue
        candidates = [row for row in catalog_rows
                      if row["descriptor"].get("block_id") == template.get("block_id")
                      and row["descriptor"].get("certificate_key") == template.get("certificate_key")
                      and row["cert"].get("source_digest") == template.get("certificate_key")]
        if len(candidates) != 1:
            continue
        bound = candidates[0]
        desc, cert = bound["descriptor"], bound["cert"]
        template_members = template.get("members")
        runtime_member_ids = ([str(m.get("member_id")) for m in template_members]
                              if type(template_members) is list and all(type(m) is dict for m in template_members)
                              else None)
        descriptor_member_ids = desc.get("member_ids")
        if (desc.get("kind") != "finite" or template.get("kind") != "finite"
                or type(runtime_member_ids) is not list
                or runtime_member_ids != descriptor_member_ids
                or desc.get("members") != template_members
                or _descriptor_stats_key(desc) != template.get("template_key")):
            continue
        rule_map = {}
        for row in bound["block"].get("member_source_map", []):
            if type(row) is dict and row.get("certificate_key") == cert.get("source_digest"):
                rule_map.setdefault(str(row.get("rule_id")), []).append(row)
        rule0s = [r for r in rule_map.get("0", [])
                  if r.get("origin_rule") is None and r.get("conditional_transition") is False]
        rule1s = [r for r in rule_map.get("1", [])
                  if str(r.get("origin_rule")) == "0" and r.get("conditional_transition") is False]
        if len(rule0s) != 1 or len(rule1s) != 1:
            continue
        r0, r1 = rule0s[0], rule1s[0]
        cert_rules = {str(r.get("rule_id")): r for r in cert.get("rules", []) if type(r) is dict}
        if (not {"0", "1"} <= set(cert_rules)
                or cert_rules["0"].get("origin_rule") is not None
                or str(cert_rules["1"].get("origin_rule")) != "0"
                or cert_rules["1"].get("conditional_transition") is not False):
            continue
        members = {str(m.get("member_id")): m for m in template.get("members", [])}
        if not {"0", "1"} <= set(members):
            continue
        root_accesses = []
        for access_id in group.get("native_access_ids", []):
            access = access_by_id.get(access_id)
            if access is None or access.get("status") != "returned":
                continue
            if not _function_matches(access, bound["helper"]):
                continue
            if len(_exact_member_proof(access, proofs, template, members["0"], r0, cert, catalog_ref)) == 1:
                root_accesses.append(access)
        if len(root_accesses) != 1:
            continue
        root = root_accesses[0]
        identity = _key_identity(root)
        if (identity is None or len(identity[2]) != 1
                or identity[2][0] != instance.get("bound_origin_id")
                or identity[0] != instance.get("actor_id")
                or identity[1] != instance.get("epoch_id")
                or type(root.get("operation_id")) is not str
                or type(root.get("invocation_id")) is not str
                or type(root.get("seq")) is not int):
            continue
        roots.append(dict(group=group, instance=instance, template=template, bound=bound,
                          rule1=r1, member1=members["1"], root=root,
                          actor=identity[0], epoch=identity[1], origin=identity[2][0],
                          operation_id=root["operation_id"], invocation_id=root["invocation_id"],
                          seq=root["seq"], catalog_sha256=catalog_hash))

    # A frame must have exactly one root-linked actual instance. Never use
    # publication/coverage-origin lists as a substitute for this linkage.
    roots_by_frame = defaultdict(list)
    for root in roots:
        roots_by_frame[(root["operation_id"], root["invocation_id"])].append(root)
    for frame, rows in list(roots_by_frame.items()):
        if len(rows) != 1:
            unknowns.append(dict(reason="ambiguous_root_instance", operation_id=frame[0],
                                 invocation_id=frame[1], dynamic_sqlblock_ids=sorted(
                                     r["group"]["dynamic_sqlblock_id"] for r in rows)))
            roots_by_frame.pop(frame)

    existing_accesses = {aid for group in group_rows for aid in group.get("native_access_ids", [])}
    dependency_joins = []
    # Candidate children are recognized only by the exact compiled member-1
    # proof for a frame's own certificate and member template.
    for access_id, access in access_by_id.items():
        if access_id in existing_accesses or access.get("status") != "returned":
            continue
        matches = []
        for root in roots:
            if (root["operation_id"] != access.get("operation_id")
                    or root["invocation_id"] != access.get("invocation_id")
                    or not _function_matches(access, root["bound"]["helper"])):
                continue
            proof_matches = _exact_member_proof(access, proofs, root["template"],
                                                root["member1"], root["rule1"], root["bound"]["cert"],
                                                catalog_ref)
            if len(proof_matches) == 1:
                matches.append(root)
        frame_key = (access.get("operation_id"), access.get("invocation_id"))
        frame_roots = roots_by_frame.get(frame_key, [])
        if len(matches) != 1 or len(frame_roots) != 1 or matches[0] is not frame_roots[0]:
            # Leave unrelated reads alone; report only reads with an exact
            # candidate proof whose frame/instance linkage failed.
            possible = [r for r in roots if _function_matches(access, r["bound"]["helper"])
                        and len(_exact_member_proof(access, proofs, r["template"], r["member1"],
                                                    r["rule1"], r["bound"]["cert"], catalog_ref)) == 1]
            if possible:
                unknowns.append(dict(access_id=access_id,
                                     reason="cross_operation_or_frame_or_ambiguous_root"))
            continue
        root = matches[0]
        identity = _key_identity(access)
        if (identity is None or identity[0] != root["actor"] or identity[1] != root["epoch"]
                or type(access.get("seq")) is not int or access["seq"] <= root["seq"]):
            unknowns.append(dict(access_id=access_id, reason="actor_epoch_or_order_mismatch"))
            continue
        # A single invocation has exactly one rule-0 read. This is the
        # certified dependency anchor; a recursive callee has another frame.
        frame_rule0 = [a for a in accesses
                       if a.get("operation_id") == root["operation_id"]
                       and a.get("invocation_id") == root["invocation_id"]
                       and _function_matches(a, root["bound"]["helper"])
                       and len(_exact_member_proof(a, proofs, root["template"],
                                                   {"member_id": "0"},
                                                   next(r for r in root["bound"]["block"].get("member_source_map", [])
                                                        if str(r.get("rule_id")) == "0"),
                                                   root["bound"]["cert"], catalog_ref)) == 1]
        if len(frame_rule0) != 1 or frame_rule0[0].get("access_id") != root["root"].get("access_id"):
            unknowns.append(dict(access_id=access_id, reason="root_read_not_unique_in_frame"))
            continue
        origins = list(identity[2])
        join = dict(access_id=access_id, root_access_id=root["root"]["access_id"],
                    dynamic_sqlblock_id=root["group"]["dynamic_sqlblock_id"],
                    template_key=root["template"]["template_key"],
                    block_id=root["template"]["block_id"], member_id="1", rule_id="1",
                    certificate_key=root["bound"]["cert"]["source_digest"],
                    operation_id=root["operation_id"], invocation_id=root["invocation_id"],
                    actor_id=root["actor"], epoch_id=root["epoch"],
                    parent_origin_id=root["origin"], child_origin_ids=origins,
                    source_read_site_id=access.get("read_site_id"),
                    catalog_sha256=root["catalog_sha256"],
                    evidence="same_frame_compiled_origin_rule")
        group = root["group"]
        group["native_access_ids"] = sorted(set(group.get("native_access_ids", [])) | {access_id})
        group["origin_ids"] = sorted(set(group.get("origin_ids", [])) | set(origins))
        group["member_ids"] = sorted(set(group.get("member_ids", [])) | {"1"})
        group.setdefault("dependency_joins", []).append(join)
        dependency_joins.append(join)
        existing_accesses.add(access_id)

    uncovered = sorted(set(access_by_id) - existing_accesses)
    return dict(groups=group_rows, uncovered_access_ids=uncovered,
                dependency_joins=dependency_joins, unknowns=unknowns)
