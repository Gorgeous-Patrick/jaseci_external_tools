"""Validate pinned relational PK/FK identity without repairing or filtering rows."""
import hashlib
import json
from pathlib import Path
import sqlite3

from .oracle import generate_answers as oracle

HERE = Path(__file__).resolve().parent
KEYS = {
    'region': ('r_regionkey',), 'nation': ('n_nationkey',),
    'supplier': ('s_suppkey',), 'customer': ('c_custkey',),
    'part': ('p_partkey',), 'partsupp': ('ps_partkey', 'ps_suppkey'),
    'orders': ('o_orderkey',), 'lineitem': ('l_orderkey', 'l_linenumber'),
}
FOREIGN_KEYS = (
    ('nation', ('n_regionkey',), 'region', ('r_regionkey',)),
    ('supplier', ('s_nationkey',), 'nation', ('n_nationkey',)),
    ('customer', ('c_nationkey',), 'nation', ('n_nationkey',)),
    ('partsupp', ('ps_partkey',), 'part', ('p_partkey',)),
    ('partsupp', ('ps_suppkey',), 'supplier', ('s_suppkey',)),
    ('orders', ('o_custkey',), 'customer', ('c_custkey',)),
    ('lineitem', ('l_orderkey',), 'orders', ('o_orderkey',)),
    ('lineitem', ('l_partkey', 'l_suppkey'), 'partsupp', ('ps_partkey', 'ps_suppkey')),
)


def validate(scale):
    fixture = HERE / 'fixtures' / scale
    manifest = json.loads((fixture / 'inherited-fixture-manifest.json').read_text())
    tables = {}
    for filename, digest in manifest['table_sha256'].items():
        observed = hashlib.sha256((fixture / 'tables' / filename).read_bytes()).hexdigest()
        if observed != digest:
            raise AssertionError('Pinned fixture hash mismatch: ' + filename)
        tables[filename] = observed
    db = sqlite3.connect(':memory:')
    oracle.DATA_DIR = fixture / 'tables'
    try:
        for table, (ddl, filename, columns) in oracle.SCHEMA.items():
            db.execute(ddl)
            oracle.load_tbl(db, table, filename, columns)
        primary = {}
        for table, columns in KEYS.items():
            group = ','.join(columns)
            count = db.execute('SELECT count(*) FROM ' + table).fetchone()[0]
            duplicate = db.execute(f'SELECT {group},count(*) FROM {table} GROUP BY {group} HAVING count(*)>1').fetchall()
            nulls = db.execute(f'SELECT count(*) FROM {table} WHERE ' + ' OR '.join(c + ' IS NULL' for c in columns)).fetchone()[0]
            primary[table] = dict(rows=count, unique_keys=count-sum(r[-1]-1 for r in duplicate),
                                  null_key_rows=nulls, duplicate_groups=duplicate)
            assert count == manifest['counts'][table]
        foreign = []
        for child, cols, parent, targets in FOREIGN_KEYS:
            condition = ' AND '.join('c.'+a+'=p.'+b for a, b in zip(cols, targets))
            orphan = db.execute(f'SELECT count(*) FROM {child} c WHERE NOT EXISTS (SELECT 1 FROM {parent} p WHERE {condition})').fetchone()[0]
            foreign.append(dict(child=child, columns=cols, parent=parent, target_columns=targets, orphan_rows=orphan))
        passed = all(not v['duplicate_groups'] and not v['null_key_rows'] for v in primary.values()) and all(v['orphan_rows']==0 for v in foreign)
        return dict(scale=scale, scale_factor=manifest['scale_factor'], valid=passed,
                    table_sha256=tables, primary_keys=primary, foreign_keys=foreign,
                    disposition='eligible_for_native_correctness' if passed else 'invalid_fixture',
                    rows_modified=0, native_query_acceptance=False)
    finally:
        db.close()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = dict(source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  fixtures=[validate(s) for s in ('sf0001', 'sf001')])
    with args.output.open('x') as handle:
        json.dump(result, handle, indent=2)
        handle.write('\n')
    print(json.dumps([dict(scale=v['scale'], valid=v['valid']) for v in result['fixtures']]))
