# Final plan5 producer v4 — SOURCE ONLY during capture t74

Authoritative producer source is now `export_to_report_v4.py`; all prior source
versions/checkpoints remain unchanged and unexecuted. Only plan/carry/projection
lineage binding changes here. Saved metric arithmetic/status aggregation remains
the same. No imports, checks, exports or rendering run during capture.

- Plan5: `Eremote/plan-v5/plan.json`, SHA
  `b88f677ede4f44109701ce47641d1b8cbdc55b27f7ee41556186a67e543a4521`.
- Carry receipt: `Eremote/deep60-carry-v5.json`, SHA
  `230abd647acc6afc79ae079a8e2ea10cbc0cb8b1e6ddff04d45af9dd61b4e3e9`.
  Exactly **20 whole Deep10 correctness groups / 60 rows only**. No old TPC-H
  correctness or primary timing can enter through this carry map.
- Journal: `Eremote/sweep-v5/index.json.stages`; fresh TPC-H correctness under
  `correctness-v5`, all fresh primary under `primary-v5`.
- TPC-H VARCHAR-preserving source checkpoint v3: SHA
  `57de1a3d549ff2f8fb92b1c0febb590d4c0975ea31242f04ee9d625c5af2b82a`.
  Query/comparator/table semantics otherwise remain frozen as owned by main.

Every prior TPC-H success/failure/preflight from v1/v3/v4 is retained externally
as **superseded_projection**, not accepted or pooled into new cells/samples.
That includes the legitimate Q10 whitespace mismatch attempts. The entire old
Q5 partial also remains unpooled; it was accounting-aborted, not a query/runtime
failure. Only fresh plan5 TPC-H indexes supply new correctness/primary outcomes.

All 192 intended cells and 66 initial invalid-fixture nulls remain. The invalid
sf0001 fixture is not repaired/deduplicated by the VARCHAR correction. Exact n,
partial prefixes, failed attempts/warmups, first/later HTTP and SQL SENT/status/
Ready arithmetic retain the previous documented contract.

Concrete invocation after final explicit stopped/audit-quiet handoff:

```sh
python3 -B reproduction/ttg-deep-report-20261202/export_to_report_v4.py \
  --plan project-notes/measurements/ttg-deep-remote-20261202/plan-v5/plan.json \
  --inventory project-notes/measurements/ttg-deep-remote-20261202/plan-v5/inventory.json \
  --sweep-index project-notes/measurements/ttg-deep-remote-20261202/sweep-v5/index.json \
  --metadata project-notes/measurements/ttg-deep-report-20261202/pending-inputs-v2/pending-inputs.json \
  --output project-notes/measurements/ttg-deep-report-20261202/global-export-v1 \
  --quiet
```

Source-only freeze is not execution/numeric acceptance. T3 owns the sole native
and remote window. No producer import/test/export/render/raw reads are permitted
by this source update during capture; validation and assembly follow the already
authorized stopped handoff. No new benchmark, runtime change or gate is added.
