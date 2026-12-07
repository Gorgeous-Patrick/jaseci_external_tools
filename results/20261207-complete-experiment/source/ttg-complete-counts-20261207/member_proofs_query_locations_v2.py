"""Fail-closed joins from compiled SQLBlock members to observed read sites.

This module consumes the compiler's existing ``catalog.py`` rows, the exact
BlockBindings snapshot, and resolver events from ``observer.py``. It does not
infer dynamic groups from templates or compare descriptor digests with native
cache-key digests. A catalog/source coordinate becomes a proof only when it
selects one member and one actual resolver read site. The analyzer then counts
distinct bound instances with actual native demand as SQLBlocks; this module's
template/member proofs or activation rows are never counted as units.
"""
from __future__ import annotations

from hashlib import sha256
import os
import json
from pathlib import Path


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _source_path(value: str | os.PathLike) -> str:
    path = Path(value)
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"source is not a regular file: {path}")
    return str(path.resolve())


def source_binding(path: str | os.PathLike) -> dict:
    """Return the immutable path/hash pair required to interpret catalog lines."""
    resolved = _source_path(path)
    return {"path": resolved, "sha256": sha256(Path(resolved).read_bytes()).hexdigest()}


def _snapshot_member_signature(descriptor: dict) -> tuple:
    members = descriptor.get("members")
    _need(type(members) is list and members, "compiled descriptor has no members")
    result = []
    ids = set()
    for member in members:
        _need(type(member) is dict, "compiled member must be an object")
        member_id, shape = member.get("member_id"), member.get("native_shape_key")
        required = member.get("required", True)
        _need(type(member_id) is str and member_id, "compiled member lacks member_id")
        _need(type(shape) is str and shape, "compiled member lacks descriptor shape")
        _need(type(required) is bool, "compiled member required flag is not bool")
        _need(member_id not in ids, "compiled descriptor repeats member_id")
        ids.add(member_id)
        result.append((member_id, shape, required))
    return tuple(result)


def _snapshot_template_signature(template: dict) -> tuple:
    members = template.get("members")
    _need(type(members) is list and members, "runtime template has no members")
    normalized = []
    for member in members:
        _need(type(member) is dict, "runtime member must be an object")
        member_id, shape = member.get("member_id"), member.get("native_shape_key")
        required = member.get("required", True)
        _need(type(member_id) is str and member_id, "runtime member lacks member_id")
        _need(type(shape) is str and shape, "runtime member lacks descriptor shape")
        _need(type(required) is bool, "runtime member required flag is not bool")
        normalized.append((member_id, shape, required))
    return tuple(normalized)


def runtime_stats_key(descriptor: dict) -> str:
    """Reproduce SQLBlockTemplate.stats_key from its public frozen fields."""
    import json

    identity = [descriptor.get("source_key"), descriptor.get("block_id"),
                descriptor.get("kind"), descriptor.get("certificate_key"),
                list(_snapshot_member_signature(descriptor))]
    if not all(type(x) is str and x for x in identity[:3]):
        raise ValueError("compiled SQLBlock descriptor lacks source/block/kind identity")
    if identity[2] == "output_tree" and not identity[3]:
        raise ValueError("output_tree descriptor lacks certificate identity")
    blob = json.dumps(identity, separators=(",", ":")).encode()
    return sha256(blob).hexdigest()


def _flatten_catalog(catalog: dict) -> list[dict]:
    _need(type(catalog) is dict and catalog.get("passed") is True,
          "compiled catalog is not a successful catalog.py result")
    walkers = catalog.get("walkers")
    _need(type(walkers) is list, "compiled catalog lacks walker rows")
    flattened = []
    for walker in walkers:
        _need(type(walker) is dict and type(walker.get("walker")) is str,
              "catalog walker row is malformed")
        role = walker.get("walker_role")
        _need(role in ("business_entry", "source_declared_helper_or_setup"),
              "catalog walker has an unknown role")
        # Catalogs deliberately include every declared helper/setup walker.
        # They are retained in the hash-bound catalog but are not candidates
        # for a business demand unless a future explicit call-site proof joins
        # them. Active runtime templates must match a business-entry descriptor.
        if role != "business_entry":
            continue
        blocks = walker.get("blocks")
        _need(type(blocks) is list, "catalog walker lacks SQLBlock list")
        for row in blocks:
            descriptor = row.get("descriptor") if type(row) is dict else None
            _need(type(descriptor) is dict, "catalog block descriptor is malformed")
            _need(descriptor.get("block_id") == row.get("block_id"),
                  "catalog block id does not match its descriptor")
            member_source_map = row.get("member_source_map", [])
            _need(type(member_source_map) is list,
                  "catalog block member source map must be a list")
            member_ids = {member.get("member_id") for member in descriptor.get("members", [])
                          if type(member) is dict}
            mapped_member_ids = set()
            for source_row in member_source_map:
                _need(type(source_row) is dict
                      and source_row.get("block_id") == row.get("block_id"),
                      "catalog member source row belongs to a different block")
                member_id = source_row.get("member_id")
                _need(type(member_id) is str and member_id in member_ids,
                      "catalog member source row is not a descriptor member")
                _need(member_id not in mapped_member_ids,
                      "catalog block repeats a member source map row")
                _need(source_row.get("certificate_key") == descriptor.get("certificate_key")
                      and source_row.get("evidence_method") == "compiler_ast",
                      "catalog member source row is not bound to its compiler certificate")
                mapped_member_ids.add(member_id)
            flattened.append({"walker": walker["walker"], "descriptor": descriptor,
                              "catalog_sha256": walker.get("catalog_sha256"),
                              "member_source_map": member_source_map,
                              "source": catalog.get("source"),
                              "source_sha256": catalog.get("source_sha256")})
    return flattened


def _checked_source_refs(source_refs: list[dict]) -> dict[str, dict]:
    _need(type(source_refs) is list and source_refs,
          "at least one hash-bound source file is required")
    checked = {}
    for ref in source_refs:
        _need(type(ref) is dict and type(ref.get("path")) is str
              and type(ref.get("sha256")) is str,
              "source file path and hash binding are required")
        path = _source_path(ref["path"])
        _need(path == ref["path"], "source path must be canonical")
        digest = sha256(Path(path).read_bytes()).hexdigest()
        _need(digest == ref["sha256"], f"source hash changed: {path}")
        _need(path not in checked, "source file list repeats a path")
        checked[path] = dict(path=path, sha256=digest)
    return checked


def bind_catalog_source(catalog: dict, source_ref: dict,
                        source_refs: list[dict] | None = None) -> dict:
    """Bind the catalog entry and any explicitly supplied prepared Jac files.

    ``source_ref`` is the compiler entry (normally ``server.jac``). Additional
    files are never inferred from a directory: callers must provide each exact
    prepared path and its checked SHA, such as JDrive's imported
    ``server.impl.jac``.
    """
    _need(type(catalog) is dict and catalog.get("passed") is True,
          "compiled catalog is not successful")
    _need(type(source_ref) is dict and type(source_ref.get("path")) is str
          and type(source_ref.get("sha256")) is str, "source hash binding is required")
    path = _source_path(source_ref["path"])
    _need(path == source_ref["path"] and catalog.get("source") is not None
          and str(Path(catalog["source"]).resolve()) == path,
          "catalog and prepared source paths differ")
    digest = sha256(Path(path).read_bytes()).hexdigest()
    _need(digest == source_ref["sha256"], "prepared source hash changed after compilation")
    refs = list(source_refs) if source_refs is not None else [dict(source_ref)]
    if not any(type(ref) is dict and ref.get("path") == path for ref in refs):
        refs.insert(0, dict(source_ref))
    checked = _checked_source_refs(refs)
    _need(checked[path]["sha256"] == digest,
          "compiled entry source differs from its per-file binding")
    bound = dict(catalog)
    existing = bound.get("source_sha256")
    _need(existing in (None, digest), "catalog is already bound to another source hash")
    bound["source_sha256"] = digest
    bound["source_ref"] = dict(source_ref)
    bound["source_refs"] = list(checked.values())
    return bound


def _function_matches(function: object, ability: object) -> bool:
    if type(function) is not str or type(ability) is not str or not ability:
        return False
    # The generated Python qualname can be ``walker.ability`` or just the
    # ability name. Require an exact final component; no substring matching.
    return function.rsplit(".", 1)[-1] == ability


def build_member_proofs(catalog: dict, snapshots: list[dict], accesses: list[dict],
                        *, source_ref: dict, catalog_ref: dict,
                        member_source_map_ref: dict | None = None) -> dict:
    """Bind observed accesses to unique compiled members.

    The active Python code generator copies Jac ``loc.col_start`` directly to
    Python ``col_offset``. The proof therefore requires exact line and column
    equality; it does not try alternate offsets. The codegen contract is
    documented in ``compiler/backends/py/impl/jcir_gen_pass.impl.jac`` and
    ``compiler/backends/py/codegen_shim.jac``.

    ``member_map_complete`` is true only when every runtime template resolves
    to exactly one byte-bound catalog descriptor and every member has a unique
    compiled source coordinate. Dynamic native accesses may still be
    uncovered; that is a demand/result fact, not a failed static member map.
    """
    _need(type(snapshots) is list and snapshots, "need a captured runtime snapshot")
    _need(type(accesses) is list, "access events must be a list")
    _need(type(source_ref) is dict and type(source_ref.get("path")) is str
          and type(source_ref.get("sha256")) is str, "source hash binding is required")
    _need(type(catalog_ref) is dict and type(catalog_ref.get("sha256")) is str
          and type(catalog_ref.get("path")) is str, "catalog hash reference is required")
    source_path = _source_path(source_ref["path"])
    _need(source_path == source_ref["path"], "source path must be canonical")
    actual_sha = sha256(Path(source_path).read_bytes()).hexdigest()
    _need(actual_sha == source_ref["sha256"], "business source hash changed")
    refs = catalog.get("source_refs", [dict(source_ref)])
    source_by_path = _checked_source_refs(refs)
    _need(source_by_path.get(source_path, {}).get("sha256") == actual_sha,
          "compiled entry source is absent from the per-file bindings")
    catalog_path = _source_path(catalog_ref["path"])
    catalog_sha = sha256(Path(catalog_path).read_bytes()).hexdigest()
    _need(catalog_sha == catalog_ref["sha256"], "compiled catalog hash changed")
    persisted_catalog = json.loads(Path(catalog_path).read_text())
    _need(persisted_catalog == catalog,
          "in-memory compiler catalog differs from the hash-bound artifact")
    compiled = _flatten_catalog(catalog)
    mapped_ref = None
    if member_source_map_ref is not None:
        _need(type(member_source_map_ref) is dict
              and type(member_source_map_ref.get("path")) is str
              and type(member_source_map_ref.get("sha256")) is str,
              "member source-map sidecar reference is malformed")
        map_path = _source_path(member_source_map_ref["path"])
        map_sha = sha256(Path(map_path).read_bytes()).hexdigest()
        _need(map_path == member_source_map_ref["path"]
              and map_sha == member_source_map_ref["sha256"],
              "member source-map sidecar hash mismatch")
        sidecar = json.loads(Path(map_path).read_text())
        _need(type(sidecar) is dict
              and sidecar.get("schema") == "ttg-count-member-source-map-v1"
              and sidecar.get("catalog_ref") == dict(catalog_ref),
              "member source map is not bound to this exact catalog")
        sidecar_sources = _checked_source_refs(sidecar.get("source_refs"))
        _need(all(source_by_path.get(path) == ref
                  for path, ref in sidecar_sources.items()),
              "member source map uses files outside the catalog's bound sources")
        by_block = {}
        for row in sidecar.get("members", []):
            _need(type(row) is dict and type(row.get("walker")) is str
                  and type(row.get("block_id")) is str
                  and type(row.get("member_id")) is str,
                  "member source map row lacks catalog identity")
            by_block.setdefault((row["walker"], row["block_id"]), []).append(row)
        for block in compiled:
            extra = by_block.pop((block["walker"], block["descriptor"]["block_id"]), [])
            if extra:
                existing = block["member_source_map"]
                _need(not existing, "catalog and sidecar both provide member source maps")
                block["member_source_map"] = extra
        _need(not by_block, "member source map references an unselected catalog block")
        mapped_ref = dict(member_source_map_ref)
    _need(catalog.get("source") is not None
          and str(Path(catalog["source"]).resolve()) == source_path,
          "catalog was not compiled from the bound business source")
    _need(catalog.get("source_sha256") == actual_sha,
          "catalog does not carry the bound source hash")

    templates = {}
    for snap in snapshots:
        _need(type(snap) is dict and snap.get("truncated") is False
              and snap.get("dropped_bindings", 0) == 0
              and snap.get("dropped_entries", 0) == 0,
              "runtime block snapshot is incomplete")
        for template in snap.get("templates", []):
            key = template.get("stats_key")
            _need(type(key) is str and key, "runtime template lacks stats_key")
            if key in templates:
                _need(templates[key] == template, "runtime stats_key has conflicting templates")
            templates[key] = template

    selected = {}
    member_map_complete = True
    for key, runtime in templates.items():
        candidates = []
        for row in compiled:
            desc = row["descriptor"]
            if desc.get("block_id") != runtime.get("block_id"):
                continue
            if runtime_stats_key(desc) != key:
                continue
            if (desc.get("kind") != runtime.get("kind")
                    or desc.get("certificate_key") != runtime.get("certificate_key")
                    or _snapshot_member_signature(desc) != _snapshot_template_signature(runtime)):
                continue
            candidates.append(row)
        if len(candidates) != 1:
            member_map_complete = False
        else:
            selected[key] = candidates[0]

    proofs_by_tuple = {}
    coordinate_members = {}
    for template_key, compiled_row in selected.items():
        desc = compiled_row["descriptor"]
        for member in desc["members"]:
            rule_rows = [row for row in compiled_row["member_source_map"]
                         if type(row) is dict
                         and row.get("block_id") == desc.get("block_id")
                         and row.get("member_id") == member.get("member_id")
                         and row.get("certificate_key") == desc.get("certificate_key")
                         and row.get("evidence_method") == "compiler_ast"]
            rule_row = rule_rows[0] if len(rule_rows) == 1 else None
            if len(rule_rows) > 1:
                member_map_complete = False
                continue
            ability = member.get("ability", (rule_row or {}).get("ability", desc.get("ability")))
            line = member.get("line", (rule_row or {}).get("line"))
            jac_column = member.get("column", (rule_row or {}).get("column"))
            if type(line) is not int or type(jac_column) is not int:
                member_map_complete = False
                continue
            if type(ability) is not str or not ability:
                member_map_complete = False
                continue
            if rule_row is not None and rule_row.get("location_kind") == "visit_target_loc":
                _need(rule_row.get("statement_line") == line
                      and rule_row.get("statement_column") == jac_column,
                      "Visit target map does not bind the original descriptor statement")
                _need(type(rule_row.get("line")) is int and rule_row["line"] > 0
                      and type(rule_row.get("column")) is int and rule_row["column"] > 0,
                      "Visit target map lacks exact AST query coordinates")
                line, jac_column = rule_row["line"], rule_row["column"]
            rule_id = member.get("rule_id", (rule_row or {}).get("rule_id"))
            member_source = (rule_row or {}).get("source_file", member.get("source_file"))
            member_sha = (rule_row or {}).get("source_sha256", member.get("source_sha256"))
            if member_source is None:
                # A single-file compiler result has an unambiguous source.
                # Multi-file catalogs must carry an explicit member file map;
                # line/column alone cannot select server.jac vs server.impl.jac.
                if len(source_by_path) == 1:
                    member_source = source_path
                    member_sha = actual_sha
                else:
                    member_map_complete = False
                    continue
            if type(member_source) is not str:
                member_map_complete = False
                continue
            member_source = os.path.realpath(member_source)
            source_binding_for_member = source_by_path.get(member_source)
            if (source_binding_for_member is None or type(member_sha) is not str
                    or source_binding_for_member["sha256"] != member_sha):
                member_map_complete = False
                continue
            if rule_row is not None:
                _need(rule_row.get("source_file") == member_source
                      and rule_row.get("source_sha256") == member_sha,
                      "compiler rule source map is not bound to a prepared source file")
                if rule_id is not None:
                    _need(str(rule_id) == str(member.get("member_id")),
                          "compiler source map rule does not match descriptor member")
            coordinate = (member_source, line, jac_column, ability)
            coordinate_members.setdefault(coordinate, []).append((template_key, member, rule_id))
    for rows in coordinate_members.values():
        if len(rows) != 1:
            member_map_complete = False

    proofs = []
    for access in accesses:
        site = access.get("read_site_id")
        source = access.get("source_file")
        line, column = access.get("source_line"), access.get("source_column")
        function = access.get("function")
        if (type(site) is not str or not site or type(source) is not str
                or os.path.realpath(source) not in source_by_path
                or type(line) is not int or type(column) is not int):
            continue
        source = os.path.realpath(source)
        candidates = []
        for (member_source, member_line, member_col, ability), pairs in coordinate_members.items():
            if (member_source == source and member_line == line and member_col == column
                    and _function_matches(function, ability)):
                candidates.extend(pairs)
        # A read-site alias across more than one member is not a proof.
        if len(candidates) != 1:
            continue
        template_key, member, rule_id = candidates[0]
        desc = selected[template_key]["descriptor"]
        proof = dict(template_key=template_key, member_id=member["member_id"],
                     proof_kind="unique_source_site", read_site_id=site,
                     provenance_ref=catalog_ref["path"], certificate_key=desc.get("certificate_key"),
                     source_sha256=source_by_path[source]["sha256"],
                     source_ref=source, catalog_sha256=catalog_sha,
                     source_line=line, source_column=column)
        # A rule identity is useful when present, but its descriptor shape
        # remains in a different identity domain from native cache keys.
        if rule_id is not None:
            proof["proof_kind"] = "compiled_call_rule"
            proof["rule_id"] = str(rule_id)
        marker = (template_key, member["member_id"], site)
        if marker not in proofs_by_tuple:
            proofs_by_tuple[marker] = proof
            proofs.append(proof)
        if mapped_ref is not None:
            proof["member_source_map_ref"] = mapped_ref["path"]
    mapped_access_ids = []
    for access in accesses:
        source = access.get("source_file")
        source = os.path.realpath(source) if type(source) is str else None
        matches = [proof for proof in proofs
                   if proof.get("read_site_id") == access.get("read_site_id")
                   and proof.get("source_ref") == source
                   and proof.get("source_line") == access.get("source_line")
                   and proof.get("source_column") == access.get("source_column")]
        if len(matches) == 1 and type(access.get("access_id")) is str:
            mapped_access_ids.append(access["access_id"])
    access_ids = [row.get("access_id") for row in accesses]
    unmapped_access_ids = sorted(set(access_ids) - set(mapped_access_ids),
                                 key=lambda value: str(value))
    return dict(member_proofs=proofs, member_map_complete=member_map_complete,
                matched_read_sites=len(proofs), mapped_accesses=len(mapped_access_ids),
                all_accesses_mapped=(len(mapped_access_ids) == len(accesses)
                                     and len(set(access_ids)) == len(access_ids)),
                unmapped_access_ids=unmapped_access_ids,
                runtime_template_count=len(templates),
                catalog_block_count=len(compiled), catalog_ref=dict(catalog_ref),
                source_ref={"path": source_path, "sha256": actual_sha},
                member_source_map_ref=mapped_ref,
                position_rule="same Jac source line and exact direct codegen column equality; exact ability qualname suffix")


def validated_intraprocedural_site_map(*, source_ref: dict,
                                       provenance_ref: dict) -> list[dict]:
    """Validate explicit compiler/source-oracle same-call site groupings.

    The current checkpoint compiler catalog has no strict native-call fusion
    certificate field. Therefore this reads an independently validated
    source/oracle grouping receipt (schema
    ``ttg-counts-intraprocedural-map-v1``). ``infer_intraprocedural_groups``
    later combines only observed Accesses with the same actual invocation_id.
    """
    _need(type(source_ref) is dict and type(source_ref.get("path")) is str
          and type(source_ref.get("sha256")) is str, "source binding is required")
    _need(type(provenance_ref) is dict and type(provenance_ref.get("path")) is str
          and type(provenance_ref.get("sha256")) is str,
          "validated source/oracle receipt is required")
    source_path = _source_path(source_ref["path"])
    _need(source_path == source_ref["path"]
          and sha256(Path(source_path).read_bytes()).hexdigest() == source_ref["sha256"],
          "intraprocedural source hash mismatch")
    prov_path = _source_path(provenance_ref["path"])
    _need(sha256(Path(prov_path).read_bytes()).hexdigest() == provenance_ref["sha256"],
          "intraprocedural proof receipt hash mismatch")
    receipt = json.loads(Path(prov_path).read_text())
    _need(type(receipt) is dict
          and receipt.get("schema") == "ttg-counts-intraprocedural-map-v1"
          and receipt.get("status") == "validated"
          and receipt.get("source_sha256") == source_ref["sha256"],
          "intraprocedural receipt is not a validated map for this source")
    site_rows = receipt.get("sites")
    _need(type(site_rows) is list, "validated receipt lacks sites")
    result, seen = [], set()
    for row in site_rows:
        _need(type(row) is dict and row.get("status") == "certified"
              and row.get("evidence_method") in ("compiler_source_map", "validated_source_oracle"),
              "site lacks strict intraprocedural evidence")
        _need(row.get("source_sha256") == source_ref["sha256"],
              "site row is not bound to the business source")
        _need(type(row.get("source_file")) is str
              and os.path.realpath(row["source_file"]) == source_path
              and type(row.get("source_line")) is int and row["source_line"] > 0
              and type(row.get("source_column")) is int and row["source_column"] > 0,
              "certified site lacks exact business source coordinates")
        site, group, cert = row.get("read_site_id"), row.get("group_key"), row.get("compatibility_certificate")
        _need(type(site) is str and site and type(group) is str and group
              and type(cert) is str and cert, "certified site lacks exact group identity")
        marker = (site, group, cert)
        _need(marker not in seen, "duplicate certified source-site grouping")
        seen.add(marker)
        result.append(dict(read_site_id=site, group_key=group,
                           compatibility_certificate=cert, status="certified",
                           provenance_ref=provenance_ref["path"],
                           evidence_method=row["evidence_method"]))
    return result
