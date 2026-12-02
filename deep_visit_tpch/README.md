# Procedural Jac TPC-H: remote PostgreSQL study

This package adapts all 22 existing Jac TPC-H walkers for the December 2026
local-Jac/clarity1-PostgreSQL comparison. It is a research workload, not an
official TPC-H qualification or throughput score.

`adapter.prepare_case(case_id, scale, seed, directory)` supplies the shared
runner's setup, single-query operation, strict answer comparison, and complete
typed-graph verification callbacks. `catalog()` lists all 22 query identities.
Each query/scale/variant/repeat is an independent sample. Database restart/reset,
HTTP clocks, runtime selection, SQL tracing and lifecycle ownership belong to
the shared runner, not to these walkers.

The two fixtures are the existing deterministic DBGEN SF 0.001 and SF 0.01
tables, copied byte for byte with their original manifests. The DBGEN built-in
seed vector is retained; the controller's generic seed argument does not rewrite
these fixtures.

Native preflight rejected SF 0.001: its 800 PartSupp rows contain only 700
distinct `(ps_partkey, ps_suppkey)` keys. No rows are removed or merged. All 66
planned query/variant cells at that scale remain `invalid_fixture`, with null
timings. SF 0.01 passes all eight primary-key/null checks and eight foreign-key
checks, including the composite LineItem→PartSupp relation; its 22 queries remain
in scope for native correctness. The full read-only receipt is
`project-notes/measurements/ttg-deep-tpch-20261202/fixture-integrity-v1.json`
in the parent workspace. This is a fixture validity result, not a query failure
or an optimization result. The original small tables and their SQL references
are retained unchanged.

Reference answers are regenerated from the pinned independent SQL implementation:

```bash
# Run from the jaseci_external_tools repository root, once into new output dirs.
python3 -m deep_visit_tpch.prepare_oracles
```

The comparator preserves columns, duplicate cardinality, NULL values, declared
ORDER BY and legal boundary ties. Integer IDs/counts are exact; floating results
use the inherited strict absolute 1e-6 / relative 1e-9 contract. The weaker
historical `verify_answers.py` is not the acceptance oracle.

`provenance/source-import-v1.json` records the inherited source and table bytes.
The inherited Q7/Q8/Q9 integer-year and Q16/Q21 filtering/counting repairs remain.
`provenance/null-aggregate-repair-v1.patch` additionally repairs Q6, Q14, Q17 and
Q19 empty aggregate outputs: a SQL NULL is distinct from zero and an empty result
list. These are app compatibility/semantic changes, not TTG runtime tuning.

`SuiteInspect` is an untimed helper. It compares every domain node, typed FK edge,
root attachment and persistent identity against an independent relational-table
projection. Run setup and pre-state inspection before the final database restart;
do not warm the graph with an inspection between restart and the timed query.

Offline reference generation and source checks do not constitute native or
performance acceptance. The new study's result manifests record actual execution,
failures, timeouts, source revisions and the three runtime variants separately.
