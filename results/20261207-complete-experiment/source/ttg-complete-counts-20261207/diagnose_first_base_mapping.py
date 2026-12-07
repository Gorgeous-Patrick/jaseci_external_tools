"""Bounded offline diagnosis for the first full34-v2 watershed Base cell.

This is intentionally a one-cell diagnostic. It reads the stopped index and
retained metadata, restores only the exact raw/proof/controller members listed
as release candidates, and runs the frozen normalizer/analyzer. It never
starts a runtime, compiler, database, or benchmark.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys


REPO = Path("/home/baichuan/jaseci")
INDEX = Path("/run/user/1007/ttg-cost-model-accuracy-20261203-conditional-ablation-DEEP-complete-count-full34-v2/index-final.json")
CASE = "deep/watershed_reaches/larger"
MODE = "base"


def file_ref(path: Path) -> dict:
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"not a regular evidence file: {path}")
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(block)
            h.update(block)
    return {"path": str(path.resolve(strict=True)), "sha256": h.hexdigest(), "bytes": size}


def read_json_ref(value: dict) -> tuple[dict, dict]:
    actual = file_ref(Path(value["path"]))
    if actual["sha256"] != value.get("sha256"):
        raise ValueError(f"SHA mismatch: {value['path']}")
    return json.loads(Path(actual["path"]).read_text()), actual


def write_new(path: Path, value: dict) -> dict:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")
    return file_ref(path)


def _assert_frozen_python_sources(plan: dict) -> None:
    sources, _ = read_json_ref(plan["sources"])
    by_path = {row["path"]: row for row in sources.get("files", [])}
    for relative in (
        "reproduction/ttg-complete-counts-20261207/analyze.py",
        "reproduction/ttg-complete-counts-20261207/member_proofs.py",
        "reproduction/ttg-complete-counts-20261207/observer.py",
    ):
        path = str(REPO / relative)
        expected = by_path.get(path)
        if expected is None or file_ref(Path(path))["sha256"] != expected["sha256"]:
            raise ValueError(f"offline analyzer is not the capture-frozen source: {relative}")


def _make_exact_restore_inputs(index: dict, row: dict, summary: dict,
                               restore_root: Path) -> tuple[dict, list[dict], dict]:
    archive_receipt, archive_ref = read_json_ref(row["archive"])
    release_receipt, release_ref = read_json_ref(row["release_receipt"])
    journal_path = Path(release_receipt["journal"])
    journal = json.loads(journal_path.read_text())
    if (journal.get("sample") != str(Path(row["summary"]["path"]).parent)
            or journal.get("cell_id") != row.get("cell_id")
            or journal.get("owner") is None):
        raise ValueError("release journal does not bind the exact selected cell")
    if (release_receipt.get("local_archive_deleted") is not True
            or release_receipt.get("remote_archive_retained") is not True):
        raise ValueError("release receipt does not describe the expected remote-only archive")

    controller_ref = summary.get("workflow_ref")
    proofs_ref = summary.get("member_proofs")
    if not all(type(x) is dict and type(x.get("path")) is str
               and type(x.get("sha256")) is str for x in (controller_ref, proofs_ref)):
        raise ValueError("summary lacks exact controller/proof refs")
    candidates = journal.get("candidates")
    if type(candidates) is not list:
        raise ValueError("release journal lacks its exact candidate allowlist")
    by_path = {entry.get("path"): entry for entry in candidates
               if type(entry) is dict and type(entry.get("path")) is str}
    raw_candidates = [entry for entry in candidates
                      if Path(entry.get("path", "")).name == "count-observer-raw-g1.json"]
    if len(raw_candidates) != 1:
        raise ValueError("release allowlist does not identify exactly one raw g1 member")
    requested = [dict(path=raw_candidates[0]["path"],
                       sha256=raw_candidates[0]["sha256"],
                       bytes=raw_candidates[0]["bytes"])]
    for ref in (proofs_ref, controller_ref):
        candidate = by_path.get(ref["path"])
        if (candidate is None or candidate.get("sha256") != ref["sha256"]
                or type(candidate.get("bytes")) is not int):
            raise ValueError(f"summary artifact is not an exact release candidate: {ref['path']}")
        requested.append(dict(path=ref["path"], sha256=ref["sha256"],
                              bytes=candidate["bytes"]))
    if len({x["path"] for x in requested}) != 3:
        raise ValueError("restore request is not exactly three distinct release candidates")

    restore_map = dict(path=archive_receipt["restore_map"],
                       sha256=archive_receipt["manifest_sha256"])
    # The release journal's candidate set is the allowlist. The restore helper
    # additionally needs a bounded shared-dependency ref; this cell has none.
    shared_ref = write_new(restore_root / "shared-dependencies.json", {"refs": []})
    allowlist = dict(schema="ttg-one-cell-bounded-restore-v1",
        plan=index["plan"], sample=journal["sample"], restore_map=restore_map,
        shared_dependencies={"path": shared_ref["path"], "sha256": shared_ref["sha256"]},
        archive_receipt=row["archive"],
        release_receipt_ref=release_ref,
        release_journal_ref=file_ref(journal_path), requested_refs=requested)
    allowlist_ref = write_new(restore_root / "restore-allowlist.json", allowlist)
    return allowlist_ref, requested, archive_receipt


def _compact_raw(raw: dict, controller: dict) -> dict:
    events = raw.get("events", [])
    accesses = [r for r in events if r.get("kind") == "native_access"]
    snapshots = [r for r in events if r.get("kind") == "sql_block_snapshot"]
    return dict(schema=raw.get("schema"), server_pid=raw.get("server_pid"),
        event_count=raw.get("event_count"), actual_events=len(events), dropped=raw.get("dropped"),
        accesses=len(accesses), frame_statuses=_counts(r.get("frame_status") for r in accesses),
        frame_methods=_counts(r.get("frame_identity_method") for r in accesses),
        read_sites=len({r.get("read_site_id") for r in accesses}),
        invocation_ids=len({r.get("invocation_id") for r in accesses}),
        snapshot_events=len(snapshots), snapshot_statuses=_counts(r.get("snapshot_status") for r in snapshots),
        controller_workflow_id=controller.get("workflow_id"),
        expected_operations=controller.get("expected_operation_ids"),
        observed_operations=controller.get("observed_operation_ids"),
        receipt_passed=controller.get("receipt_passed"),
        correctness_passed=controller.get("correctness_passed"))


def _counts(values) -> dict:
    out = {}
    for value in values:
        key = str(value)
        out[key] = out.get(key, 0) + 1
    return out


def _key_instance_match_counts(accesses: list[dict], instances: list[dict],
                               activations: list[dict]) -> dict:
    """Expose exact actor/epoch/origin join stages without weakening joins."""
    rows = [key for access in accesses for key in access.get("cache_keys", [])
            if key.get("key_status") == "exact"]
    actor_any = epoch_any = actor_epoch_same = origin_actor_epoch = 0
    for key in rows:
        actor_any += any(instance.get("actor_id") == key.get("actor_id")
                         for instance in instances)
        epoch_any += any(instance.get("epoch_id") == key.get("epoch_id")
                         for instance in instances)
        matching = [instance for instance in instances
                    if instance.get("actor_id") == key.get("actor_id")
                    and instance.get("epoch_id") == key.get("epoch_id")]
        actor_epoch_same += bool(matching)
        origins = set(key.get("origin_ids", []))
        if origins and any(
                activation.get("origin_id") in origins
                and activation.get("actor_id") == key.get("actor_id")
                and activation.get("epoch_id") == key.get("epoch_id")
                and any(instance.get("instance_id") == activation.get("instance_id")
                        for instance in matching)
                for activation in activations):
            origin_actor_epoch += 1
    return dict(exact_key_rows=len(rows), key_rows_actor_match_any_instance=actor_any,
        key_rows_epoch_match_any_instance=epoch_any,
        key_rows_actor_epoch_match_same_instance=actor_epoch_same,
        key_rows_origin_actor_epoch_match_activation=origin_actor_epoch)


def _compact_catalog(catalog: dict) -> dict:
    blocks = catalog.get("blocks", [])
    return dict(schema=catalog.get("schema"), block_count=len(blocks),
        blocks=[dict(block_id=row.get("block_id"), kind=row.get("kind"),
            source_key=row.get("source_key"), member_count=len(row.get("members", [])),
            member_source_map_count=len(row.get("member_source_map", [])),
            member_source_map=row.get("member_source_map", [])) for row in blocks])


def main() -> dict:
    index, index_ref = read_json_ref({"path": str(INDEX),
        "sha256": hashlib.sha256(INDEX.read_bytes()).hexdigest()})
    plan, _ = read_json_ref(index["plan"])
    _assert_frozen_python_sources(plan)
    matches = [row for row in index.get("rows", [])
               if row.get("case_id") == CASE and row.get("policy_mode") == MODE]
    if len(matches) != 1:
        raise ValueError("stopped index does not have exactly one selected watershed Base row")
    row = matches[0]
    if row.get("passed") is not True:
        raise ValueError("selected business workflow did not pass")
    summary, summary_ref = read_json_ref(row["summary"])
    catalog, catalog_ref = read_json_ref(summary["compiled_catalog"])
    if summary.get("member_map_complete") is not True:
        raise ValueError("selected summary no longer reports complete member map")
    if summary.get("dynamic_sqlblocks") != 0 or summary.get("dynamic_uncovered_native_accesses") != summary.get("native_access_count"):
        raise ValueError("selected row is not the stated all-uncovered diagnostic")

    owner = None
    release_receipt, _ = read_json_ref(row["release_receipt"])
    journal = json.loads(Path(release_receipt["journal"]).read_text())
    owner = journal.get("owner")
    if type(owner) is not str or not owner:
        raise ValueError("release journal lacks owner identity")
    restore_root = Path("/run/user/1007") / (
        f"ttg-cost-model-accuracy-20261203-{owner[:8]}-formal-analysis-watershed-v2-mapdiag-inputs-v2")
    if restore_root.exists() or restore_root.is_symlink():
        raise FileExistsError(restore_root)
    restore_root.mkdir(mode=0o700)
    allowlist_ref, requested, archive_receipt = _make_exact_restore_inputs(
        index, row, summary, restore_root)

    exec_dir = REPO / "reproduction/ttg-cost-model-accuracy-20261203/execution"
    counts_dir = REPO / "reproduction/ttg-complete-counts-20261207"
    sys.path.insert(0, str(exec_dir))
    sys.path.insert(0, str(counts_dir))
    from formal_restore_runuser_v1 import restore_refs
    materialized = sum(item["bytes"] for item in requested)
    max_archive_bytes = archive_receipt["archive_bytes"]
    max_total = max_archive_bytes + materialized + 1024 * 1024
    staging = Path("/run/user/1007") / (
        f"ttg-cost-model-accuracy-20261203-{owner[:8]}-formal-analysis-watershed-v2-mapdiag")
    restored = restore_refs({k: allowlist_ref[k] for k in ("path", "sha256")}, requested, staging,
        max_archive_bytes=max_archive_bytes,
        max_materialized_bytes=materialized,
        max_total_staging_bytes=max_total,
        transfer_timeout_seconds=1800)
    restored_by_original = {entry["original_ref"]["path"]: entry["restored_ref"]
                            for entry in restored["restored"]}
    proof_ref = summary["member_proofs"]
    controller_ref = summary["workflow_ref"]
    raw_original = next(item for item in requested
                        if Path(item["path"]).name == "count-observer-raw-g1.json")
    raw_ref = {"path": raw_original["path"], "sha256": raw_original["sha256"]}
    actual_refs = [raw_ref, proof_ref, controller_ref]
    if any(ref["path"] not in restored_by_original for ref in actual_refs):
        raise ValueError("bounded restore did not return every requested original ref")
    raw = json.loads(Path(restored_by_original[raw_ref["path"]]["path"]).read_text())
    old_proofs = json.loads(Path(restored_by_original[proof_ref["path"]]["path"]).read_text())
    controller = json.loads(Path(restored_by_original[controller_ref["path"]]["path"]).read_text())
    if controller.get("raw_capture_ref", {}).get("path") != raw_ref["path"] or controller.get("raw_capture_ref", {}).get("sha256") != raw_ref["sha256"]:
        raise ValueError("workflow receipt does not bind the exact restored raw artifact")
    if controller.get("member_proofs_ref") != proof_ref or controller.get("catalog_ref") != summary["compiled_catalog"]:
        raise ValueError("workflow receipt proof/catalog refs differ from the retained summary")

    from analyze import analyze_capture, normalize_block_snapshots, normalize_raw_capture
    workflow_id = controller["workflow_id"]
    accesses = [event for event in raw.get("events", [])
                if event.get("kind") == "native_access" and event.get("workflow_id") == workflow_id]
    snapshots = [event["snapshot"] for event in raw.get("events", [])
                 if event.get("kind") == "sql_block_snapshot"
                 and event.get("workflow_id") == workflow_id
                 and event.get("snapshot_status") == "captured"
                 and type(event.get("snapshot")) is dict]
    proof_rows = old_proofs.get("member_proofs")
    if type(proof_rows) is not list:
        raise ValueError("restored proof artifact lacks a member_proofs list")
    proof_complete = old_proofs.get("member_map_complete") is True
    capture = normalize_raw_capture(raw, [controller],
        member_proofs_by_workflow={workflow_id: proof_rows},
        member_map_complete_by_workflow={workflow_id: proof_complete})
    analysis = analyze_capture(capture)
    analyzed = analysis["rows"][0]
    block_data = normalize_block_snapshots(snapshots, proof_rows,
        member_map_complete=proof_complete) if snapshots else None

    # Compact diagnostic of the analyzer's exact member/read-site join stages.
    by_template_member = {}
    for proof in proof_rows:
        by_template_member.setdefault((proof.get("template_key"), proof.get("member_id")), []).append(proof)
    site_hits = sum(any(p.get("read_site_id") == access.get("read_site_id")
                        for rows in by_template_member.values() for p in rows)
                    for access in accesses)
    access_keys = [key for access in accesses for key in access.get("cache_keys", [])]
    exact_keys = [key for key in access_keys if key.get("key_status") == "exact"]
    origins = {origin for key in exact_keys for origin in key.get("origin_ids", [])}
    snapshot_origins = {activation.get("origin_id") for activation in (block_data or {}).get("activations", [])}
    proof_site_values = {p.get("read_site_id") for p in proof_rows}
    source_line_counts = _counts((p.get("source_line"), p.get("source_column")) for p in proof_rows)
    diagnostic = dict(schema="ttg-full34-v2-first-base-mapping-diagnostic-v1",
        passed=True,
        index_ref=index_ref, plan_ref=index["plan"], cell_id=row["cell_id"],
        summary_ref=summary_ref, catalog_ref=catalog_ref,
        release_receipt_ref=row["release_receipt"],
        release_journal_ref=file_ref(Path(release_receipt["journal"])),
        exact_requested_restore_refs=requested,
        restore_receipt_ref={"path": str(staging / "restore-receipt.json"),
            "sha256": file_ref(staging / "restore-receipt.json")["sha256"]},
        raw=_compact_raw(raw, controller), catalog=_compact_catalog(catalog),
        saved_proofs=dict(member_map_complete=old_proofs.get("member_map_complete"),
            matched_read_sites=old_proofs.get("matched_read_sites"),
            mapped_accesses=old_proofs.get("mapped_accesses"),
            all_accesses_mapped=old_proofs.get("all_accesses_mapped"),
            member_proof_count=len(proof_rows), proof_read_sites=len(proof_site_values),
            proof_source_coordinates=source_line_counts),
        join=dict(captured_accesses=len(accesses), exact_cache_key_rows=len(exact_keys),
            access_origins=len(origins), activation_origins=len(snapshot_origins),
            origins_missing_activation=len(origins - snapshot_origins),
            origins_missing_access=len(snapshot_origins - origins),
            accesses_with_any_proof_readsite=site_hits,
            proof_readsite_count=len(proof_site_values),
            snapshot_count=len(snapshots),
            templates=len((block_data or {}).get("templates", [])),
            instances=len((block_data or {}).get("instances", [])),
            activations=len((block_data or {}).get("activations", [])),
            key_instance_match=_key_instance_match_counts(accesses,
                (block_data or {}).get("instances", []),
                (block_data or {}).get("activations", []))),
        normalized=dict(native_capture_complete=capture["workflows"][0]["native_capture_complete"],
            block_capture_complete=capture["workflows"][0]["block_capture_complete"],
            member_map_complete=capture["workflows"][0]["member_map_complete"]),
        analyzer=dict(native_accesses=analyzed.get("native_accesses"),
            dynamic_sqlblocks=analyzed.get("dynamic_sqlblocks"),
            dynamic_sqlblock_status=analyzed.get("dynamic_sqlblock_status"),
            dynamic_uncovered_native_accesses=analyzed.get("dynamic_uncovered_native_accesses"),
            ambiguous_origins=len(analyzed.get("ambiguous_inter_access_origins") or [])),
        first_access=(None if not accesses else {k: accesses[0].get(k) for k in (
            "access_id", "seq", "operation_id", "read_site_id", "frame_status",
            "frame_identity_method", "source_file", "function", "source_line",
            "source_column", "invocation_id", "cache_keys")}))
    output_ref = write_new(staging / "mapping-diagnostic.json", diagnostic)
    diagnostic["output_ref"] = output_ref
    print(json.dumps(diagnostic, indent=2, sort_keys=True))
    return diagnostic


if __name__ == "__main__":
    main()
