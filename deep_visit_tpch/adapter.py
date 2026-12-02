"""Thin workload interface for the study-owned local HTTP/remote PG controller."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import shutil

from .oracle.compare import compare as compare_rows
from .state_oracle import expected_state

HERE = Path(__file__).resolve().parent
SCALES = ("sf0001", "sf001")


def reference(path):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def catalog():
    return json.loads((HERE / "queries.json").read_text())


@lru_cache(maxsize=2)
def fixture_state(scale):
    return expected_state(HERE / "fixtures" / scale)


def read_evidence(value, state_store):
    path = Path(value["path"]).resolve()
    if not path.is_relative_to(state_store):
        raise AssertionError("TPC-H evidence escaped its owned state store")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != value["sha256"]:
        raise AssertionError("TPC-H state evidence hash mismatch")
    return json.loads(raw)


def prepare_case(case_id, scale, seed, directory, state_store=None):
    if scale not in SCALES:
        raise ValueError(f"Unknown TPC-H scale {scale}")
    entry = next((row for row in catalog() if row["case_id"] == case_id), None)
    if entry is None:
        raise ValueError(f"Unknown TPC-H query {case_id}")
    number = int(case_id.split("Q")[1])
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    state_store = Path(state_store).resolve() if state_store else directory / "_state"
    state_store.mkdir(parents=True, exist_ok=True)
    owner = state_store / "owner.json"
    declaration = {"kind": "ttg-deep-tpch-state-evidence-v1", "path": str(state_store)}
    if owner.exists():
        if json.loads(owner.read_text()) != declaration:
            raise AssertionError("TPC-H evidence store has a different owner")
    else:
        if any(state_store.iterdir()):
            raise AssertionError("Unowned nonempty TPC-H evidence store")
        with owner.open("x") as handle:
            json.dump(declaration, handle, sort_keys=True)
    for source in sorted((HERE / "app").iterdir()):
        if source.is_file() and source.suffix in (".jac", ".py"):
            destination = directory / source.name
            if destination.exists():
                raise FileExistsError(destination)
            shutil.copyfile(source, destination)
    fixture = HERE / "fixtures" / scale
    oracle_path = fixture / "oracles-v1" / f"q{number}.expected.json"
    expected = json.loads(oracle_path.read_text())
    manifest_path = fixture / "oracles-v1/manifest.json"
    fixture_manifest = json.loads(manifest_path.read_text())
    for filename, digest in fixture_manifest["tables"].items():
        if reference(fixture / "tables" / filename)["sha256"] != digest:
            raise AssertionError("TPC-H fixture changed: " + filename)
    state = fixture_state(scale)

    def verify(client, context, phase):
        observed = client.one_report(client.walker("SuiteInspect", {}, phase=phase))
        actual_state = read_evidence(observed["state"], state_store)
        if actual_state != state:
            # Persist the complete witness before rejecting the measurement.
            witness = directory / ("state-mismatch-" + str(len(list(directory.glob("state-mismatch-*")))) + ".json")
            witness.write_text(json.dumps({"phase": phase, "expected": state,
                                           "actual": observed}, indent=2) + "\n")
            raise AssertionError("TPC-H typed graph/FK/root state mismatch")
        if observed["root"] != context["root"]:
            raise AssertionError("TPC-H actor root changed")
        identities = read_evidence(observed["identities"], state_store)
        if set(identities) != {row["id"] for row in actual_state["nodes"]}:
            raise AssertionError("TPC-H identity evidence does not cover the full graph")
        if "identities_sha256" in context and context["identities_sha256"] != observed["identities"]["sha256"]:
            raise AssertionError("TPC-H persisted node identities changed")
        context["identities_sha256"] = observed["identities"]["sha256"]
        return observed

    def setup(client):
        root = client.one_report(client.walker("SuiteRoot", {}, phase="setup"))
        result = client.one_report(client.walker("LoadFixture", {"directory": str(fixture / "tables")},
                                                phase="setup"))
        if result != {"ok": True}:
            raise AssertionError("TPC-H fixture import did not succeed")
        context = {"root": root, "fixture": str(fixture), "case_id": case_id}
        verify(client, context, "setup_verify")
        return context

    def compare(actual, reference_value, context):
        return compare_rows(number, actual, reference_value)

    source_refs = [reference(p) for p in sorted((HERE / "app").iterdir())
                   if p.is_file() and p.suffix in (".jac", ".py")]
    return {
        "source_dir": directory,
        "environment": {"TTG_TPCH_STATE_STORE": str(state_store)},
        "fixture_metadata": {
            "family": "tpch", "case_id": case_id, "scale": scale,
            "scale_factor": fixture_manifest["scale_factor"],
            "fixture_seed": fixture_manifest["fixture_seed"],
            "controller_seed_not_used_for_dbgen": seed,
            "counts": fixture_manifest["counts"],
            "fixture_manifest": reference(manifest_path),
            "oracle": reference(oracle_path), "sources": source_refs,
            "adapter": reference(__file__),
            "comparator": reference(HERE / "oracle/compare.py"),
            "scope": "One procedural Jac query; SQL reference outside measurement; not a TPC-H qualification score",
        },
        "setup": setup,
        "operations": [{"op_id": case_id, "walker": entry["walker"], "body": entry["body"],
                        "reference": expected, "compare": compare}],
        "verify": verify,
    }
