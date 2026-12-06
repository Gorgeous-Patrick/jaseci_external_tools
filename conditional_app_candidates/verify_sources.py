"""Offline provenance/contract validation; does not run upstream or Jac apps."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


def verify(root: Path) -> dict:
    root = root.resolve()

    def local(path: str) -> Path:
        value = (root / path).resolve()
        if not value.is_relative_to(root):
            raise ValueError(f"Source escapes candidate package: {path}")
        return value

    sources = json.loads((root / "sources.json").read_text())
    catalog = json.loads((root / "catalog.json").read_text())
    files = {}
    for repo, metadata in sources["repositories"].items():
        sha = metadata["sha"]
        if len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha):
            raise ValueError(f"Unpinned source: {repo}")
        for entry in metadata["files"]:
            content = local(entry["path"]).read_bytes()
            if len(content) != entry["bytes"] or hashlib.sha256(content).hexdigest() != entry["sha256"]:
                raise ValueError(f"Source changed: {entry['path']}")
            if entry["path"] in files:
                raise ValueError(f"Duplicate source: {entry['path']}")
            files[entry["path"]] = (repo, sha, entry, content)

    ids = set()
    evidence_count = 0
    for workload in catalog["workloads"]:
        key = workload["id"]
        if key in ids:
            raise ValueError(f"Duplicate workload: {key}")
        ids.add(key)
        contract = json.loads(local(f"workloads/{key}/contract.json").read_text())
        if workload != contract:
            raise ValueError(f"Contract/catalog disagreement: {key}")
        if workload["status"] != "source_verified_port_pending" or any(
            workload[field] for field in ("jac_port", "native_correctness", "performance_measured", "core_paper_dataset")
        ):
            raise ValueError(f"Research-stage status changed; update verification scope: {key}")
        for evidence in workload["evidence"]:
            repo, sha, entry, content = files[evidence["path"]]
            start, end = evidence["lines"]
            if (evidence["repo"], evidence["commit"], evidence["sha256"]) != (repo, sha, entry["sha256"]):
                raise ValueError(f"Evidence identity mismatch: {key}")
            if not 1 <= start <= end <= len(content.decode().splitlines()):
                raise ValueError(f"Invalid source range: {key}")
            if evidence["url"] != f"{entry['url']}#L{start}-L{end}":
                raise ValueError(f"Evidence URL mismatch: {key}")
            evidence_count += 1

    registry = json.loads((root.parent / "benchmark_candidates.json").read_text())
    indexed = [row["candidate_id"] for row in registry["apps"] if row.get("candidate_id") in ids]
    if len(indexed) != len(ids) or set(indexed) != ids:
        raise ValueError("Root app catalog missing or duplicating a candidate")
    return {
        "passed": True,
        "scope": "offline_source_and_contract_integrity_only",
        "repositories": len(sources["repositories"]),
        "source_files": len(files),
        "source_bytes": sum(len(row[3]) for row in files.values()),
        "workloads": len(ids),
        "source_ranges": evidence_count,
        "jac_apps_run": 0,
        "database_jobs": 0,
        "performance_claims": 0,
    }


if __name__ == "__main__":
    print(json.dumps(verify(Path(__file__).parent), indent=2))
