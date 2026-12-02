# Resume producer v3 — SOURCE ONLY during capture t70

Authoritative source is now `export_to_report_v3.py`. Prior producer v2/source
checkpoint remains immutable; no exports were run from it. This revision changes
only resume plan/carry/explicit Q5 exclusion binding, not metric arithmetic or
outcome aggregation. It is not imported, tested, executed or rendered while the
sole capture/DB window is active.

- Final resume plan: `Eremote/plan-v4/plan.json`, SHA
  `19aef83e6b6a5fe0307cca87e99dc78c11465ccef497ec0b74e873d9fd25a0c5`.
- Correctness carry receipt: `Eremote/correctness75-carry-v4.json`, SHA
  `00b85a5f6a49afd35901ade2c4591b9b90020a5cd9d34af8ba5238a397fde037`.
  Exactly **25 whole completed groups / 75 rows**, correctness only. Includes all
  Deep10 groups and Q1–Q4/Q17 SF .01. Prior index/plan lineage is retained exactly.
- Journal: `Eremote/sweep-v4/index.json.stages` with explicit per-stage index refs.
  Remaining native groups live under `correctness-v4`, fresh primary groups under
  `primary-v4`; no implicit glob or old-primary timing carry.
- Entire old Q5 group stays excluded, including two prior accepted variants.
  `controlled-stop-v1/Q5-final-disposition-v2.json`, SHA
  `02b1795e2c0c986b57d74d798072e91ecea9ac7ce8a49244767e5eb7c558d8e0`:
  **accounting-aborted; NOT runtime/query failure**. The prior partial index is
  preserved as external excluded evidence, never merged into cells or samples.

Everything else from PRODUCER-v2.md carries: 192 cells, all66 invalid-fixture
nulls, exact saved-metric field mapping, partial real n, failed attempts and warmup
status, actual RPC/SQL/Ready values, approved correctness lineage, no raw SQL.
Saved metric schema/values did not change in indexed offline join repair.

After explicit final stopped handoff, source validation and export use:

```sh
python3 -B reproduction/ttg-deep-report-20261202/export_to_report_v3.py \
  --plan project-notes/measurements/ttg-deep-remote-20261202/plan-v4/plan.json \
  --inventory project-notes/measurements/ttg-deep-remote-20261202/plan-v4/inventory.json \
  --sweep-index project-notes/measurements/ttg-deep-remote-20261202/sweep-v4/index.json \
  --metadata project-notes/measurements/ttg-deep-report-20261202/pending-inputs-v2/pending-inputs.json \
  --output project-notes/measurements/ttg-deep-report-20261202/global-export-v1 \
  --quiet
```

This is not permission to execute during timing. T3 owns the sole native/remote
window; no imports, producer checks, export, rendering or heavy reads until its
explicit stopped/quiet handback. No benchmark or new gate is introduced.
