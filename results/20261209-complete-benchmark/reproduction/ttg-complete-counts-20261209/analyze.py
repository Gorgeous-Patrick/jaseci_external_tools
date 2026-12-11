"""Validate and aggregate graph-1 workflow count captures.

This is an offline adapter. It does not read benchmark raw files implicitly
or run workloads. Dynamic SQLBlock counts are distinct demand-linked runtime
instances; reusable compiler descriptions and activations are not units.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from hashlib import sha256


def _require(value, message):
    if not value:
        raise ValueError(message)


def _unique(rows, field, label):
    values = [row.get(field) for row in rows]
    _require(all(type(value) is str and value for value in values), f"{label}: missing {field}")
    _require(len(values) == len(set(values)), f"{label}: duplicate {field}")
    return {value: row for value, row in zip(values, rows)}


def _identity_fields(row):
    return (row.get("scope_id"), row.get("actor_id"), row.get("epoch_id"))


def normalize_block_snapshots(snapshots, member_proofs, *, member_map_complete=False):
    """Convert bounded BlockBindings summaries without treating activations as groups."""
    if type(snapshots) is dict:
        snapshots = [snapshots]
    _require(type(snapshots) is list and snapshots, "block snapshots must be a nonempty list")
    _require(type(member_proofs) is list, "member proofs must be a list")
    templates, instances, activations = {}, {}, []
    complete = True
    for snapshot in snapshots:
        _require(type(snapshot) is dict, "block registry snapshot must be an object")
        if (snapshot.get("truncated") is not False
                or snapshot.get("dropped_bindings", 0)
                or snapshot.get("dropped_entries", 0)):
            complete = False
        for template in snapshot.get("templates", []):
            key = template.get("stats_key")
            _require(type(key) is str and key, "block template lacks stats_key")
            normalized = dict(template_key=key, block_id=template.get("block_id"),
                              kind=template.get("kind"), certificate_key=template.get("certificate_key"),
                              members=template.get("members", []))
            if key in templates:
                _require(templates[key] == normalized, "template key has conflicting descriptors")
            else:
                templates[key] = normalized
        for instance in snapshot.get("instances", []):
            instance_id = instance.get("instance_id")
            _require(type(instance_id) is str and instance_id, "bound instance lacks instance_id")
            _require(instance_id not in instances, "duplicate bound instance across registry snapshots")
            instances[instance_id] = dict(
                instance_id=instance_id, template_key=instance.get("template_key"),
                scope_id=instance.get("scope_key"), actor_id=instance.get("actor"),
                epoch_id=str(instance.get("epoch_token")), bound_origin_id=instance.get("origin"))
            for activation in instance.get("activations", []):
                activations.append(dict(
                    instance_id=instance_id, origin_id=activation.get("origin"),
                    member_ids=activation.get("member_ids", []),
                    scope_id=instance.get("scope_key"), actor_id=instance.get("actor"),
                    epoch_id=str(instance.get("epoch_token"))))
    return dict(templates=list(templates.values()), instances=list(instances.values()),
                activations=activations, member_proofs=member_proofs,
                capture_complete=complete and member_map_complete is True,
                member_map_complete=member_map_complete is True,
                registry_snapshot_count=len(snapshots))


def _workflow_complete(workflow):
    expected = workflow.get("expected_operation_ids")
    observed = workflow.get("observed_operation_ids")
    if type(expected) is not list or type(observed) is not list:
        return False
    return (Counter(expected) == Counter(observed)
            and workflow.get("receipt_passed") is True
            and workflow.get("correctness_passed") is True)


def _access_vector(accesses, operation_ids):
    """Stable semantic projection; drops process-local Access/frame/epoch IDs."""
    order = {operation_id: index for index, operation_id in enumerate(operation_ids)}
    by_operation = {operation_id: [] for operation_id in operation_ids}
    frame_ordinals = {operation_id: {} for operation_id in operation_ids}
    for row in accesses:
        op = row.get("operation_id")
        if op not in by_operation:
            return None
        invocation = row.get("invocation_id")
        ordinals = frame_ordinals[op]
        if invocation is None:
            frame = None
        else:
            if invocation not in ordinals:
                ordinals[invocation] = len(ordinals)
            frame = ordinals[invocation]
        cache_keys = []
        for key in row.get("cache_keys", []):
            cache_keys.append({field: key.get(field) for field in (
                "key_status", "origin_ids", "actor_id", "native_shape_key")})
        by_operation[op].append({
            "resolver_seam": row.get("resolver_seam"),
            "read_site_id": row.get("read_site_id"),
            "frame_status": row.get("frame_status"),
            "source_file": row.get("source_file"),
            "function": row.get("function"),
            "source_line": row.get("source_line"),
            "source_column": row.get("source_column"),
            "source_end_line": row.get("source_end_line"),
            "source_end_column": row.get("source_end_column"),
            "invocation_ordinal": frame,
            "status": row.get("status"),
            "cache_keys": cache_keys,
        })
    return [{"operation_id": op, "accesses": by_operation[op]}
            for op in operation_ids]


def _vector_sha(vector):
    if vector is None:
        return None
    blob = json.dumps(vector, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return sha256(blob).hexdigest()


def _inferred(workflow, name):
    inferred = workflow.get("inferred_counts") or {}
    _require(type(inferred) is dict, "inferred_counts must be an object")
    source = inferred.get(name)
    if source is None and name == "dynamic_sqlblocks":
        source = inferred.get("inter_groups")  # read-only v1 compatibility
    if source is None:
        return None, None, [], None
    _require(type(source) is dict, f"inferred {name} must be an object")
    value, method, refs = source.get("value"), source.get("method"), source.get("provenance_refs")
    basis = source.get("basis")
    _require(type(value) is int and value >= 0, f"inferred {name} must be a nonnegative integer")
    _require(method in ("source_oracle_inferred", "analyzer_inferred"),
             f"inferred {name} has an invalid evidence method")
    _require(type(basis) is str and basis and basis != "static_catalog",
             f"inferred {name} needs a non-catalog derivation basis")
    _require(type(refs) is list and refs, f"inferred {name} needs provenance refs")
    dynamic_keys = source.get("dynamic_instance_keys")
    if name in ("inter_groups", "dynamic_sqlblocks"):
        _require(basis == "source_oracle_bound_instance_semantics",
                 "inferred dynamic SQLBlocks need bound-instance semantics")
        _require(type(dynamic_keys) is list and len(dynamic_keys) == len(set(dynamic_keys))
                 and len(dynamic_keys) == value,
                 "inferred dynamic SQLBlocks need one unique derived instance key per unit")
    return value, method, refs, basis


def _validate_intra(accesses, groups):
    access_by_id = _unique(accesses, "access_id", "native accesses")
    group_by_id = _unique(groups, "group_id", "intra groups")
    grouped = set()
    methods = set()
    for group in group_by_id.values():
        _require(group.get("status") == "validated", "intra group is not validated")
        _require(type(group.get("compatibility_certificate")) is str
                 and group["compatibility_certificate"], "intra group lacks compatibility proof")
        method = group.get("evidence_method", "runtime_observed")
        _require(method in ("runtime_observed", "analyzer_inferred"), "invalid intra evidence method")
        methods.add(method)
        invocation = group.get("invocation_id")
        _require(type(invocation) is str and invocation, "intra group lacks invocation identity")
        members = group.get("access_ids")
        _require(type(members) is list and members, "intra group has no Access members")
        _require(len(members) == len(set(members)), "duplicate Access in intra group")
        for access_id in members:
            _require(access_id in access_by_id, "intra group references unknown Access")
            _require(access_by_id[access_id].get("invocation_id") == invocation,
                     "intra group crosses an ability/function invocation")
            _require(access_id not in grouped, "Access assigned to multiple intra groups")
            grouped.add(access_id)
    _require(len(methods) <= 1, "mixed intra group evidence methods")
    return group_by_id, grouped, next(iter(methods), None)


def infer_intraprocedural_groups(accesses, read_site_map):
    """Group actual Access events only within their exact invocation frame.

    The read-site map must be frozen source/compiler evidence. Missing,
    ambiguous, or uncertified sites remain native rather than being grouped.
    """
    access_by_id = _unique(accesses, "access_id", "native accesses")
    _require(type(read_site_map) is list, "read-site map must be a list")
    by_site = {}
    for row in read_site_map:
        _require(type(row.get("read_site_id")) is str and row["read_site_id"],
                 "read-site map entry lacks identity")
        by_site.setdefault(row["read_site_id"], []).append(row)
    grouped = {}
    remaining = set()
    for access_id, access in access_by_id.items():
        invocation = access.get("invocation_id")
        sites = by_site.get(access.get("read_site_id"), [])
        certified = [row for row in sites if row.get("status") == "certified"
                     and row.get("compatibility_certificate") and row.get("group_key")]
        if len(certified) != 1 or not invocation:
            remaining.add(access_id)
            continue
        site = certified[0]
        key = (invocation, site["group_key"], site["compatibility_certificate"])
        grouped.setdefault(key, []).append(access_id)
    groups = [dict(group_id=f"{invocation}:{group_key}", invocation_id=invocation,
                   access_ids=access_ids, compatibility_certificate=certificate,
                   status="validated", evidence_method="analyzer_inferred")
              for (invocation, group_key, certificate), access_ids in grouped.items()]
    return groups, sorted(remaining)


def _proof_matches(access, key_row, member, template, proof):
    if (proof.get("template_key") != template.get("template_key")
            or proof.get("member_id") != member.get("member_id")
            or type(proof.get("provenance_ref")) is not str
            or not proof["provenance_ref"]):
        return False
    kind = proof.get("proof_kind")
    if kind == "native_shape_key":
        # Compare only when the frozen member proof says the runtime cache
        # shape and descriptor shape use the same identity domain.
        return (proof.get("native_shape_key") == member.get("native_shape_key")
                == key_row.get("native_shape_key"))
    if kind == "compiled_call_rule":
        member_rule = member.get("rule_id", member.get("member_id"))
        return (str(member_rule) == str(proof.get("rule_id"))
                and template.get("certificate_key") == proof.get("certificate_key")
                and access.get("read_site_id") == proof.get("read_site_id"))
    if kind == "unique_source_site":
        return access.get("read_site_id") == proof.get("read_site_id")
    return False


def _derive_member_demands(workflow_id, accesses, templates, instances, activations, member_proofs):
    """Join native demands to dynamic SQLBlock instances; templates are not units."""
    access_by_id = _unique(accesses, "access_id", "native accesses")
    template_by_id = _unique(templates, "template_key", "SQLBlock templates")
    instance_by_id = _unique(instances, "instance_id", "bound SQLBlock instances")
    proof_rows = {}
    for proof in member_proofs:
        _require(proof.get("template_key") in template_by_id, "member proof references unknown template")
        proof_rows.setdefault((proof.get("template_key"), proof.get("member_id")), []).append(proof)
    activation_rows = {}
    for activation in activations:
        instance_id = activation.get("instance_id")
        _require(instance_id in instance_by_id, "activation references unknown bound instance")
        _require(type(activation.get("origin_id")) is str and activation["origin_id"],
                 "activation lacks origin")
        member_ids = activation.get("member_ids")
        _require(type(member_ids) is list and member_ids, "activation lacks members")
        _require(len(member_ids) == len(set(member_ids)), "activation repeats a member")
        instance = instance_by_id[instance_id]
        _require(instance.get("template_key") in template_by_id, "instance references unknown template")
        template_members = {m["member_id"] for m in template_by_id[instance["template_key"]].get("members", [])}
        _require(set(member_ids) <= template_members, "activation member is outside template")
        _require(_identity_fields(activation) == _identity_fields(instance),
                 "activation scope/actor/epoch differs from bound instance")
        activation_rows.setdefault(instance_id, []).append(activation)

    linked_access_origins = set()
    linked_instances = set()
    group_demands = {}
    ambiguous = []
    unmatched_accesses = set()
    for access_id, access in access_by_id.items():
        matched_origins = set()
        # A resolver call can have more than one origin. Count the Access once,
        # but validate each origin/member join independently.
        for key_row in access.get("cache_keys", []):
            origins = key_row.get("origin_ids")
            _require(type(origins) is list and len(origins) == len(set(origins)),
                     "cache-key origins must be a unique list")
            for origin in origins:
                candidates = set()
                for instance_id, instance in instance_by_id.items():
                    if (instance.get("actor_id") != key_row.get("actor_id")
                            or instance.get("epoch_id") != key_row.get("epoch_id")):
                        continue
                    if (key_row.get("scope_id") is not None
                            and instance.get("scope_id") != key_row["scope_id"]):
                        continue
                    template = template_by_id.get(instance.get("template_key"))
                    if template is None:
                        continue
                    if template.get("kind") != "output_tree" and instance.get("bound_origin_id") != origin:
                        continue
                    for activation in activation_rows.get(instance_id, []):
                        if (activation.get("origin_id") != origin
                                or activation.get("actor_id") != key_row.get("actor_id")
                                or activation.get("epoch_id") != key_row.get("epoch_id")):
                            continue
                        for member in template.get("members", []):
                            if member.get("member_id") not in activation.get("member_ids", []):
                                continue
                            for proof in proof_rows.get((template["template_key"], member.get("member_id")), []):
                                if _proof_matches(access, key_row, member, template, proof):
                                    candidates.add((instance_id, member.get("member_id")))
                if len(candidates) == 1:
                    instance_id, member_id = next(iter(candidates))
                    matched_origins.add(origin)
                    linked_instances.add(instance_id)
                    demand = group_demands.setdefault(instance_id, {
                        "native_access_ids": set(), "origin_ids": set(), "member_ids": set()})
                    demand["native_access_ids"].add(access_id)
                    demand["origin_ids"].add(origin)
                    demand["member_ids"].add(member_id)
                elif len(candidates) > 1:
                    ambiguous.append(dict(access_id=access_id, origin_id=origin,
                                          candidates=sorted(candidates)))
        access_origins = {origin for key_row in access.get("cache_keys", [])
                          for origin in key_row.get("origin_ids", [])}
        linked_access_origins.update((access_id, origin) for origin in matched_origins)
        if (not access_origins or access_origins - matched_origins
                or any(row.get("key_status") != "exact" for row in access.get("cache_keys", []))):
            unmatched_accesses.add(access_id)
    dynamic_groups = []
    for instance_id in sorted(linked_instances):
        instance = instance_by_id[instance_id]
        template = template_by_id[instance["template_key"]]
        demand = group_demands[instance_id]
        dynamic_groups.append(dict(
            dynamic_sqlblock_id=instance_id,
            template_key=instance["template_key"],
            block_id=instance.get("block_id", template.get("block_id")),
            kind=template.get("kind"),
            native_access_ids=sorted(demand["native_access_ids"]),
            origin_ids=sorted(demand["origin_ids"]),
            member_ids=sorted(demand["member_ids"]),
            evidence_method="runtime_observed_native_demand"))
    return (template_by_id, instance_by_id, activation_rows, linked_access_origins,
            linked_instances, ambiguous, unmatched_accesses, dynamic_groups)


def analyze_workflow(workflow):
    """Return one normalized row; input is one complete or partial workflow.

    Observed counts are null if their capture stream is missing/truncated. A
    present, empty, validated stream is a measured zero.
    """
    required = ("case_id", "app", "scale", "repeat_id", "process_id", "workflow_id",
                "policy_mode", "fixture_sha256", "input_fingerprint", "business_source_roots")
    _require(all(workflow.get(key) is not None for key in required), "workflow identity incomplete")
    _require(type(workflow["process_id"]) is int and workflow["process_id"] > 0,
             "process_id must be the actual positive server PID")
    _require(workflow["policy_mode"] in ("off", "base", "adaptive"), "invalid count-only policy_mode")
    _require(type(workflow["business_source_roots"]) is list and workflow["business_source_roots"]
             and all(type(root) is str and Path(root).is_absolute()
                     for root in workflow["business_source_roots"]),
             "business_source_roots must be nonempty absolute paths")
    accesses = workflow.get("native_accesses")
    intra = workflow.get("intra_groups")
    blocks = workflow.get("sql_blocks")
    if blocks is None and workflow.get("sql_block_snapshots") is not None:
        blocks = normalize_block_snapshots(workflow["sql_block_snapshots"],
                                           workflow.get("member_proofs", []),
                                           member_map_complete=workflow.get("member_map_complete", False))
    observed_access = accesses is not None and workflow.get("native_capture_complete") is True
    observed_intra = intra is not None and workflow.get("intra_capture_complete") is True
    observed_blocks = (type(blocks) is dict and blocks.get("capture_complete") is True
                       and workflow.get("block_capture_complete") is True)

    native_count = intra_count = dynamic_sqlblock_count = None
    native_inferred, native_inferred_method, native_inferred_refs, native_inferred_basis = _inferred(workflow, "native_accesses")
    intra_inferred, intra_inferred_method, intra_inferred_refs, intra_inferred_basis = _inferred(workflow, "intra_groups")
    intra_remaining_inferred, intra_remaining_method, intra_remaining_refs, intra_remaining_basis = _inferred(
        workflow, "intra_native_remaining")
    dynamic_inferred, dynamic_inferred_method, dynamic_inferred_refs, dynamic_inferred_basis = _inferred(
        workflow, "dynamic_sqlblocks")
    intra_remaining = dynamic_uncovered = None
    activation_count = bound_instance_count = runtime_template_count = None
    compiled_template_count = None
    dynamic_sqlblock_groups = None
    dynamic_uncovered_ids = None
    dynamic_status = ("binding_unavailable_policy_off" if workflow["policy_mode"] == "off"
                      else "capture_unavailable")
    if observed_access:
        accesses_by_id = _unique(accesses, "access_id", "native accesses")
        native_count = len(accesses_by_id)
    path_key_rows = [key for access in (accesses or []) for key in access.get("cache_keys", [])]
    native_path_cache_lookups = (len(path_key_rows) if observed_access else None)
    native_path_cache_non_none = (sum(key.get("lookup_result_non_none") is True
                                       for key in path_key_rows) if observed_access else None)
    if observed_intra and observed_access:
        groups, grouped, group_method = _validate_intra(accesses, intra)
        intra_count = len(groups)
        intra_remaining = native_count - len(grouped)
    if observed_blocks and observed_access:
        templates, instances, activations, member_proofs = (
            blocks.get("templates"), blocks.get("instances"),
            blocks.get("activations"), blocks.get("member_proofs"))
        _require(all(type(x) is list for x in (templates, instances, activations, member_proofs)),
                 "SQLBlock capture streams must be lists")
        (template_by_id, instance_by_id, activation_rows, linked, linked_instances,
         ambiguous, unmatched_accesses, dynamic_sqlblock_groups) = _derive_member_demands(
            workflow["workflow_id"], accesses, templates, instances, activations, member_proofs)
        dynamic_sqlblock_count = len(linked_instances)
        dynamic_uncovered = len(unmatched_accesses)
        dynamic_uncovered_ids = sorted(unmatched_accesses)
        dynamic_status = "runtime_observed_validated_native_demand"
        activation_count = len(activations)
        bound_instance_count = len(instance_by_id)
        runtime_template_count = len(template_by_id)
    if type(workflow.get("static_catalog")) is list and workflow.get("static_catalog_complete") is True:
        # Reusable compiler descriptions are templates, never dynamic units.
        compiled_template_count = len(_unique(workflow["static_catalog"], "template_key", "static catalog"))
    if dynamic_sqlblock_count is None and dynamic_inferred is not None:
        dynamic_sqlblock_count = dynamic_inferred
        dynamic_status = dynamic_inferred_method
        dynamic_sqlblock_groups = workflow.get("inferred_counts", {}).get(
            "dynamic_sqlblock_groups", workflow.get("inferred_counts", {}).get("inter_group_rows"))
        dynamic_uncovered = workflow.get("inferred_counts", {}).get(
            "dynamic_uncovered_native_accesses")
        dynamic_uncovered_ids = workflow.get("inferred_counts", {}).get(
            "dynamic_uncovered_native_access_ids")

    row = {key: workflow[key] for key in required}
    expected = workflow.get("expected_operation_ids")
    observed = workflow.get("observed_operation_ids")
    row.update(
        expected_operation_ids=expected,
        observed_operation_ids=observed,
        complete=_workflow_complete(workflow),
        native_accesses=native_count,
        native_path_cache_lookups=native_path_cache_lookups,
        native_path_cache_non_none=native_path_cache_non_none,
        native_access_vector_sha256=(_vector_sha(_access_vector(accesses, expected))
                                     if observed_access and type(expected) is list else None),
        native_method="runtime_observed" if observed_access else "unknown",
        native_accesses_inferred=native_inferred,
        native_inferred_method=native_inferred_method,
        native_inferred_basis=native_inferred_basis,
        native_inferred_provenance_refs=native_inferred_refs,
        intra_groups=intra_count,
        intra_native_remaining=intra_remaining,
        intra_method=("runtime_observed_validated_invocation_groups"
                      if group_method == "runtime_observed" else
                      "analyzer_inferred_certified_invocation_groups"
                      if group_method == "analyzer_inferred" else
                      workflow.get("intra_capture_method", "unknown"))
            if intra_count is not None else "unknown",
        intra_groups_inferred=intra_inferred,
        intra_inferred_method=intra_inferred_method,
        intra_inferred_basis=intra_inferred_basis,
        intra_inferred_provenance_refs=intra_inferred_refs,
        intra_native_remaining_inferred=intra_remaining_inferred,
        intra_remaining_inferred_method=intra_remaining_method,
        intra_remaining_inferred_basis=intra_remaining_basis,
        intra_remaining_inferred_provenance_refs=intra_remaining_refs,
        dynamic_sqlblocks=dynamic_sqlblock_count,
        dynamic_sqlblock_groups=dynamic_sqlblock_groups,
        dynamic_sqlblock_status=dynamic_status,
        dynamic_uncovered_native_accesses=dynamic_uncovered,
        dynamic_uncovered_native_access_ids=dynamic_uncovered_ids,
        # Compatibility aliases. New reports use dynamic_sqlblocks and
        # dynamic_uncovered_native_accesses, never the old inter-group labels.
        inter_groups=dynamic_sqlblock_count,
        inter_native_remaining=dynamic_uncovered,
        inter_method=dynamic_status,
        inter_groups_inferred=dynamic_inferred,
        inter_inferred_method=dynamic_inferred_method,
        inter_inferred_basis=dynamic_inferred_basis,
        inter_inferred_provenance_refs=dynamic_inferred_refs,
        ambiguous_inter_access_origins=(ambiguous if observed_blocks and observed_access else None),
        activation_count=activation_count,
        bound_instance_count=bound_instance_count,
        sqlblock_template_count=compiled_template_count,
        runtime_template_descriptors_seen=runtime_template_count,
        compiled_sqlblock_template_count=compiled_template_count,
        static_template_count=runtime_template_count,
        provenance_refs=workflow.get("provenance_refs", []),
        status="complete" if _workflow_complete(workflow) else "partial",
    )
    return row


def validate_off_base_pairs(workflows):
    """Return matched diagnostic pairs; never compares timing or fills missing cells."""
    _require(type(workflows) is list, "workflow rows must be a list")
    grouped = {}
    for workflow in workflows:
        key = (workflow.get("case_id"), workflow.get("app"), workflow.get("scale"),
               workflow.get("repeat_id"))
        grouped.setdefault(key, []).append(workflow)
    result = []
    for key, rows in sorted(grouped.items(), key=lambda item: tuple(map(str, item[0]))):
        by_mode = {}
        for row in rows:
            mode = row.get("policy_mode")
            if mode in ("off", "base"):
                by_mode.setdefault(mode, []).append(row)
        off_rows, base_rows = by_mode.get("off", []), by_mode.get("base", [])
        reasons = []
        if len(off_rows) != 1 or len(base_rows) != 1:
            reasons.append("requires_exactly_one_off_and_one_base_workflow")
        if len(off_rows) == 1 and len(base_rows) == 1:
            off, base = off_rows[0], base_rows[0]
            for field in ("fixture_sha256", "input_fingerprint", "expected_operation_ids",
                          "business_source_roots"):
                if off.get(field) != base.get(field):
                    reasons.append(f"mismatch:{field}")
            if off.get("complete") is not True or base.get("complete") is not True:
                reasons.append("incomplete_workflow")
        else:
            off = off_rows[0] if len(off_rows) == 1 else None
            base = base_rows[0] if len(base_rows) == 1 else None
        result.append(dict(case_id=key[0], app=key[1], scale=key[2], repeat_id=key[3],
                           off_workflow_id=off.get("workflow_id") if off else None,
                           base_workflow_id=base.get("workflow_id") if base else None,
                           matched=not reasons, reasons=reasons,
                           off_native_accesses=off.get("native_accesses") if off else None,
                           base_native_accesses=base.get("native_accesses") if base else None,
                           off_native_path_cache_non_none=off.get("native_path_cache_non_none") if off else None,
                           base_native_path_cache_non_none=base.get("native_path_cache_non_none") if base else None,
                           off_access_vector_sha256=off.get("native_access_vector_sha256") if off else None,
                           base_access_vector_sha256=base.get("native_access_vector_sha256") if base else None,
                           access_vectors_equal=(off.get("native_access_vector_sha256")
                                                 == base.get("native_access_vector_sha256")
                                                 if off and base and off.get("native_access_vector_sha256")
                                                 and base.get("native_access_vector_sha256") else None),
                           off_dynamic_sqlblocks=off.get("dynamic_sqlblocks") if off else None,
                           base_dynamic_sqlblocks=base.get("dynamic_sqlblocks") if base else None,
                           off_dynamic_sqlblock_status=off.get("dynamic_sqlblock_status") if off else "missing",
                           base_dynamic_sqlblock_status=base.get("dynamic_sqlblock_status") if base else "missing",
                           base_dynamic_sqlblock_groups=base.get("dynamic_sqlblock_groups") if base else None,
                           base_dynamic_uncovered_native_accesses=(
                               base.get("dynamic_uncovered_native_accesses") if base else None),
                           # Legacy count aliases retained for old readers.
                           off_inter_groups=off.get("dynamic_sqlblocks") if off else None,
                           base_inter_groups=base.get("dynamic_sqlblocks") if base else None,
                           timing_comparison="not_measured"))
    return result


def normalize_raw_capture(raw_export, controller_receipts, *,
                          member_proofs_by_workflow=None,
                          member_map_complete_by_workflow=None):
    """Join server events to separate controller receipts without inventing status."""
    _require(type(raw_export) is dict
             and raw_export.get("schema") == "ttg-complete-counts-observer-raw-v1",
             "unsupported observer raw export")
    server_pid = raw_export.get("server_pid")
    _require(type(server_pid) is int and server_pid > 0,
             "raw observer export must bind the actual positive server PID")
    _require(type(controller_receipts) is list, "controller receipts must be a list")
    proof_map_supplied = member_proofs_by_workflow is not None
    member_proofs_by_workflow = member_proofs_by_workflow or {}
    member_map_complete_by_workflow = member_map_complete_by_workflow or {}
    receipts = _unique(controller_receipts, "workflow_id", "controller receipts")
    raw_events = raw_export.get("events")
    _require(type(raw_events) is list, "raw observer events must be a list")
    raw_by_workflow = {}
    identity_fields = ("case_id", "app", "scale", "repeat_id", "process_id", "workflow_id",
                       "policy_mode", "fixture_sha256", "input_fingerprint", "business_source_roots")
    for event in raw_events:
        _require(event.get("pid") == server_pid,
                 "raw observer event PID differs from raw export server PID")
        workflow_id = event.get("workflow_id")
        if workflow_id is None:
            continue  # Unscoped close/status rows cannot be attached to a workflow.
        _require(workflow_id in receipts, "raw event has no controller workflow receipt")
        receipt = receipts[workflow_id]
        for field in identity_fields:
            if field in event:
                _require(event.get(field) == receipt.get(field),
                         f"raw event/controller identity mismatch: {field}")
        raw_by_workflow.setdefault(workflow_id, []).append(event)

    workflows = []
    for workflow_id, receipt in receipts.items():
        required = identity_fields + ("expected_operation_ids", "observed_operation_ids",
                                      "receipt_passed", "correctness_passed")
        _require(all(receipt.get(field) is not None for field in required),
                 "controller workflow receipt is incomplete")
        _require(type(receipt["expected_operation_ids"]) is list
                 and all(type(op) is str and op for op in receipt["expected_operation_ids"]),
                 "expected operation IDs must be a list of nonempty strings")
        _require(type(receipt["observed_operation_ids"]) is list,
                 "observed operation IDs must be a list")
        _require(receipt.get("policy_mode") in ("off", "base", "adaptive"), "invalid receipt policy_mode")
        _require(type(receipt.get("process_id")) is int and receipt["process_id"] == server_pid,
                 "controller process_id must equal the actual raw server PID")
        events = raw_by_workflow.get(workflow_id, [])
        accesses = [event for event in events if event.get("kind") == "native_access"]
        close_events = [event for event in events if event.get("kind") == "sql_block_snapshot"]
        expected = receipt["expected_operation_ids"]
        started = raw_export.get("scope_started", {}).get(workflow_id, [])
        completed = raw_export.get("scope_completed", {}).get(workflow_id, [])
        dropped = raw_export.get("dropped_by_workflow", {}).get(workflow_id, 0)
        scope_complete = (Counter(started) == Counter(expected)
                          and Counter(completed) == Counter(started))
        native_complete = (scope_complete and dropped == 0
                           and all(row.get("status") in ("returned", "error") for row in accesses))
        captured_snapshots = [event["snapshot"] for event in close_events
                              if event.get("snapshot_status") == "captured"
                              and event.get("snapshot") is not None]
        close_ops = [event.get("operation_id") for event in close_events]
        block_complete = (receipt["policy_mode"] == "base"
                          and Counter(close_ops) == Counter(expected)
                          and all(event.get("snapshot_status") == "captured"
                                  for event in close_events)
                          and dropped == 0
                          and proof_map_supplied
                          and workflow_id in member_proofs_by_workflow
                          and member_map_complete_by_workflow.get(workflow_id) is True)
        provenance_refs = list(receipt.get("provenance_refs", []))
        for field in ("raw_capture_ref", "catalog_ref", "member_proofs_ref",
                      "source_reuse_receipt_ref"):
            if receipt.get(field) is not None:
                provenance_refs.append(dict(kind=field, ref=receipt[field]))
        if receipt.get("business_source_refs"):
            provenance_refs.append(dict(kind="business_source_refs",
                                        refs=receipt["business_source_refs"]))
        workflows.append(dict(
            **{field: receipt[field] for field in identity_fields},
            expected_operation_ids=list(expected),
            observed_operation_ids=list(receipt["observed_operation_ids"]),
            receipt_passed=bool(receipt["receipt_passed"]),
            correctness_passed=bool(receipt["correctness_passed"]),
            native_accesses=accesses,
            native_capture_complete=native_complete,
            intra_groups=receipt.get("intra_groups"),
            intra_capture_complete=receipt.get("intra_capture_complete") is True,
            intra_capture_method=receipt.get("intra_capture_method", "unknown"),
            sql_block_snapshots=captured_snapshots if captured_snapshots else None,
            member_proofs=member_proofs_by_workflow.get(workflow_id, []),
            member_map_complete=member_map_complete_by_workflow.get(workflow_id) is True,
            block_capture_complete=block_complete,
            block_snapshot_statuses=[event.get("snapshot_status") for event in close_events],
            static_catalog=receipt.get("static_catalog"),
            static_catalog_complete=receipt.get("static_catalog_complete") is True,
            inferred_counts=receipt.get("inferred_counts"),
            provenance_refs=provenance_refs,
            raw_event_count=len(events),
            status="complete" if receipt["receipt_passed"] and receipt["correctness_passed"]
                and Counter(expected) == Counter(receipt["observed_operation_ids"]) else "partial",
        ))
    return {"schema": "ttg-complete-counts-capture-v1", "workflows": workflows}


def analyze_capture(capture):
    _require(capture.get("schema") == "ttg-complete-counts-capture-v1", "unsupported capture schema")
    workflows = capture.get("workflows")
    _require(type(workflows) is list, "capture workflows must be a list")
    rows = [analyze_workflow(workflow) for workflow in workflows]
    keys = [(r["case_id"], r["repeat_id"], r["policy_mode"], r["workflow_id"]) for r in rows]
    _require(len(keys) == len(set(keys)), "duplicate case/repeat/workflow row")
    return {"schema": "ttg-complete-counts-export-v1", "rows": rows,
            "matched_off_base_pairs": validate_off_base_pairs(rows)}


def main(input_path, output_path):
    capture = json.loads(Path(input_path).read_text())
    result = analyze_capture(capture)
    Path(output_path).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("capture")
    parser.add_argument("output")
    args = parser.parse_args()
    main(args.capture, args.output)
