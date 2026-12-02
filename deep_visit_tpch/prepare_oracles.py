"""Recompute all 22 ordered SQL references on each immutable DBGEN fixture."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from .oracle import generate_answers as oracle
from .oracle.compare import compare, order_key

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build(scale):
    fixture = HERE / "fixtures" / scale
    inherited = json.loads((fixture / "inherited-fixture-manifest.json").read_text())
    for filename, digest in inherited["table_sha256"].items():
        assert sha(fixture / "tables" / filename) == digest, filename
    out = fixture / "oracles-v1"
    out.mkdir(exist_ok=False)
    oracle.DATA_DIR = fixture / "tables"
    db = sqlite3.connect(":memory:")
    try:
        for ddl, _, _ in oracle.SCHEMA.values():
            db.execute(ddl)
        counts = {}
        for table, (_, filename, columns) in oracle.SCHEMA.items():
            oracle.load_tbl(db, table, filename, columns)
            counts[table] = db.execute("SELECT count(*) FROM " + table).fetchone()[0]
        assert counts == inherited["counts"]
        oracle.create_indexes(db)
        queries = oracle.build_queries()
        assert set(queries) == set(range(1, 23))
        cases = []
        for number in range(1, 23):
            sql, params = queries[number]
            rows = db.execute(sql, params).fetchall()
            columns = oracle.QUERY_COLUMNS[number]
            boundary = None
            limit = re.search(r"\s+LIMIT\s+(\d+)\s*;?\s*$", sql, re.I)
            if limit and rows and len(rows) == int(limit[1]):
                full_sql = sql[:limit.start()]
                all_rows = db.execute(full_sql, params).fetchall()
                last = order_key(number, dict(zip(columns, rows[-1])))
                eligible = [row for row in all_rows
                            if order_key(number, dict(zip(columns, row))) == last]
                boundary = {"limit": int(limit[1]), "eligible_rows": eligible,
                            "complete_boundary_bucket": True,
                            "uncapped_sql_sha256": hashlib.sha256(full_sql.encode()).hexdigest()}
            reference = {"columns": columns, "rows": rows, "boundary_ties": boundary,
                         "source": "Pinned independent SQL on exact DBGEN tables",
                         "null_equals_zero": False}
            # This validates the reference representation, not Jac execution.
            compare(number, [dict(zip(columns, row)) for row in rows], reference)
            result = out / f"q{number}.expected.json"
            result.write_text(json.dumps(reference, indent=2) + "\n")
            sql_path = out / f"q{number}.reference.sql"
            sql_path.write_text(sql + "\n")
            cases.append({"query": number, "parameters": params, "rows": len(rows),
                          "has_null": any(v is None for row in rows for v in row),
                          "expected": result.name, "expected_sha256": sha(result),
                          "sql": sql_path.name, "sql_sha256": sha(sql_path)})
        manifest = {"scale": scale, "scale_factor": inherited["scale_factor"],
                    "fixture_seed": inherited["fixture_seed"], "counts": counts,
                    "tables": inherited["table_sha256"], "cases": cases,
                    "oracle_sha256": sha(HERE / "oracle/generate_answers.py"),
                    "comparator_sha256": sha(HERE / "oracle/compare.py"),
                    "builder_sha256": sha(__file__), "native_acceptance": "pending"}
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        return {"scale": scale, "queries": 22, "counts": counts,
                "empty": [c["query"] for c in cases if c["rows"] == 0],
                "contains_null": [c["query"] for c in cases if c["has_null"]]}
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scales", nargs="+", choices=("sf0001", "sf001"),
                        default=["sf0001", "sf001"])
    args = parser.parse_args()
    for selected in args.scales:
        print(json.dumps(build(selected)), flush=True)
