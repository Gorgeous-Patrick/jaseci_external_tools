"""Exercise actual fixture loader with fake persistence, plus independent SQL projection.

No Jac runtime, PostgreSQL connection, or benchmark is started. Recorded Q10
text reconstruction is a diagnostic regression, not native query acceptance.
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from dataclasses import make_dataclass
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "jaseci_external_tools/deep_visit_tpch"
sys.path.insert(0, str(ROOT / "jaseci_external_tools"))
from deep_visit_tpch.state_oracle import expected_state
from deep_visit_tpch.oracle.compare import compare


class Persistence:
    nodes = []
    links = []

    @classmethod
    def save(cls, node):
        cls.nodes.append(node)

    @classmethod
    def object_ref(cls, node):
        return str(next(i for i, value in enumerate(cls.nodes) if value is node))

    @classmethod
    def connect(cls, source, target, kind=None):
        cls.links.append((source, target, kind))

    @staticmethod
    def root():
        return "actor-root"

    @staticmethod
    def get_context():
        return SimpleNamespace(diagnostics=[])


sys.modules["jaclang"] = SimpleNamespace(JacRuntimeInterface=Persistence)
spec = importlib.util.spec_from_file_location("tested_fixture_loader", PACKAGE / "app/fixture_loader.py")
loader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loader)
TYPES = dict(region="Region", nation="Nation", supplier="Supplier", customer="Customer",
             part="Part", partsupp="PartSupp", orders="Order", lineitem="LineItem")
NODES = {table: make_dataclass(TYPES[table], [(name, object) for name in columns.split()])
         for table, columns in loader.COLUMNS.items()}
EDGES = {name: name for name in ("nation", "supplier", "customer", "part_ps", "supplier_ps",
                               "orders", "lineitem", "line_ps")}


def fixture(directory, last_text):
    directory.mkdir()
    for table, columns in loader.COLUMNS.items():
        values = ["1" if name in loader.INTS else "1.25" if name in loader.FLOATS
                  else "  text with edge spaces  " for name in columns.split()]
        values[-1] = last_text
        (directory / (table + ".tbl")).write_text("|".join(values) + "|\n")


def load(directory):
    Persistence.nodes = []
    Persistence.links = []
    return loader.load_tables(str(directory), NODES, EDGES)


def ref(path):
    return dict(path=str(path.resolve()), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def run(output):
    checks = []
    with tempfile.TemporaryDirectory(prefix="tpch-varchar-check-") as temporary:
        root = Path(temporary)
        for i, text in enumerate(("  comment with spaces  ", "", "   ")):
            case = root / str(i)
            case.mkdir()
            fixture(case / "tables", text)
            result = load(case / "tables")
            assert result["counts"] == {table: 1 for table in TYPES}
            assert len(Persistence.links) == 10
            expected = expected_state(case)
            for row in expected["nodes"]:
                node = next(node for node in Persistence.nodes if type(node).__name__ == row["type"])
                assert {name: getattr(node, name) for name in row["fields"]} == row["fields"]
                assert getattr(node, loader.COLUMNS[row["id"].split(":")[0]].split()[-1]) == text
            assert any(value.startswith("  ") and value.endswith("  ")
                       for row in expected["nodes"] for value in row["fields"].values()
                       if isinstance(value, str))
            checks.append(dict(name="actual_loader_and_independent_state_text_" + str(i), passed=True))
        directory = root / "0/tables"
        customer = directory / "customer.tbl"
        original = customer.read_text()
        customer.write_text(original + original)
        try:
            load(directory)
        except ValueError as error:
            assert "Duplicate customer key" in str(error)
        else:
            raise AssertionError("Duplicate key accepted")
        checks.append(dict(name="duplicate_key_still_rejected", passed=True))
        customer.write_text(original)
        region = directory / "region.tbl"
        region.write_text("1|too-few|\n")
        try:
            load(directory)
        except ValueError as error:
            assert "Malformed region fixture row" in str(error)
        else:
            raise AssertionError("Malformed row accepted")
        checks.append(dict(name="malformed_row_still_rejected", passed=True))

    # Use saved OFF response and independently read original customer text.
    response = ROOT / "project-notes/measurements/ttg-deep-remote-20261202/correctness-v4/tpch-Q10-sf001/tpch-Q10-sf001-off-correctness-0/response-body-2-1.bin.gz"
    oracle = PACKAGE / "fixtures/sf001/oracles-v1/q10.expected.json"
    actual = json.loads(gzip.decompress(response.read_bytes()))["data"]["reports"][0]
    reference = json.loads(oracle.read_text())
    try:
        compare(10, actual, reference)
    except AssertionError as error:
        assert "Semantic values" in str(error)
    else:
        raise AssertionError("Original stripped result unexpectedly accepted")
    checks.append(dict(name="strict_comparator_rejects_recorded_stripping", passed=True))
    customer_table = PACKAGE / "fixtures/sf001/tables/customer.tbl"
    rows = {int(values[0]): dict(zip(loader.COLUMNS["customer"].split(), values))
            for values in (line.removesuffix("|").split("|") for line in customer_table.read_text().splitlines())}
    reconstructed = [dict(row) for row in actual]
    changed = 0
    for row in reconstructed:
        for name, value in list(row.items()):
            if name in rows[row["c_custkey"]] and isinstance(value, str):
                original = rows[row["c_custkey"]][name]
                changed += original != value
                row[name] = original
    assert changed == 5
    compare(10, reconstructed, reference)
    checks.append(dict(name="recorded_Q10_original_text_reconstruction_matches_strict_oracle", passed=True,
                       changed_text_fields=changed, native_acceptance=False))
    result = dict(passed=True, checks=checks, PostgreSQL_connections=0, Jac_runtime_imports=0,
                  sources=[ref(Path(__file__)), ref(PACKAGE / "app/fixture_loader.py"),
                           ref(PACKAGE / "state_oracle.py"), ref(PACKAGE / "oracle/compare.py")],
                  response=ref(response), oracle=ref(oracle), customer_table=ref(customer_table))
    assert not output.exists()
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(dict(passed=True, checks=len(checks), receipt=ref(output))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    run(parser.parse_args().output)
