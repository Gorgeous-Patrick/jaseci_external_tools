# Global export producer — source-only draft

Owner t13, script `export_to_report_v1.py`. No execution/import/test/render while
t3's timing window is active. Final producer freeze waits only for actual plan3
and R1/R2/R3 index shapes from t3; no extra benchmark/review gate is introduced.

## Exact saved field mapping (plan-v2 frozen producer)

| Report field | `metrics.json.primary` field |
| --- | --- |
| HTTP_response_sum_ms | HTTP_sum_ms |
| business_requests | HTTP_requests |
| first_HTTP_ms | first_HTTP_ms, checked against HTTP_ms[0] |
| later_HTTP_sum_ms | later_HTTP_sum_ms; null for one-HTTP TPC-H |
| data_SQL / control_SQL / other_SQL | sql_data / sql_control / sql_other |
| total_SQL_SENT | sql_statements_sent |
| send_ready_exchanges | wait_cycles |
| SQL_completed / SQL_error / SQL_skipped | statements_completed / statements_error / statements_skipped |
| DB_sum_ms / DB_union_ms | protocol_sum_ns / protocol_union_ns divided by 1e6 |

All raw accounting numbers remain in per-sample `primary`; actual RPC records
retain saved `http_e2e_ms`, start/end/drain times, path, phase, generation and
all literal accounting fields. No raw SQL/calls/events/batch sidecars are read.
The complete saved `request_metrics` list retains setup/verify outside business
statistics. Data + control + **other** = TOTAL SENT per sample; other is not
silently discarded, and separate medians need not add.

## Input binding

The command takes final `--plan`, `--inventory`, explicit `--stage-map`, pending
`--metadata` and new `--output`, plus `--quiet` only after the stopped handoff.
There is no live tree scan or inference from directory names.

Stage map shape:

```json
{
  "schema": "ttg-deep-stage-map-v1",
  "quiet": true,
  "execution_date": "actual execution date",
  "plan": {"path": "...", "sha256": "..."},
  "inventory": {"path": "...", "sha256": "..."},
  "cases": {
    "actual plan case.key": {
      "correctness": {"path": ".../index.json", "sha256": "..."},
      "primary": {"path": ".../index.json", "sha256": "..."},
      "correctness_carry": {"path": "approved carry receipt if needed", "sha256": "..."}
    }
  },
  "diagnostics": []
}
```

Missing stages stay absent, with literal controller inventory disposition if
provided, otherwise `not_run` (no invented failure cause). Explicit approved old
correctness carries retain their old index/plan/source lineage; no old primary
timings are pooled. Extra reference fields such as `files_checked` are preserved
as source metadata but path/hash comparisons do not require full-dict equality.

## Outcome and n rules

All 64 cases × three modes produce 192 cells. All 66 initial sf0001 cells remain
`invalid_fixture`, n=0 and every measurement null, never query failure/dedup.
Correctness timeout/business/infrastructure failures stay per variant and retain
their original status/error/summary/plan. No correctness failure becomes a
successful empty or a native wrong-answer claim without the actual cause.

`n` counts actual accepted **measured** rows with saved metrics; retain partial
n1/n2/n3/n4 vectors. Separate attempted/failed measured and failed-warmup counts
and every failed summary keep failures visible. A saved metric from an unaccepted
row remains evidence, not promoted into accepted primary stats. Thus n=0 with
three failed attempts is visibly different from zero attempted workflows.

`complete` requires all five accepted measured observations plus complete,
source-after-bound parent stage, and no failed warmup for that variant. Otherwise
use terminal native failure or `partial_primary`/`not_run`; never relabel a
partial prefix as complete n5, and never erase its real n to zero.

CSV retains medians, min/max and JSON repeat vectors; JSON/report input retains
full sample refs and all perRPC metadata. Existing renderer statuses must accept
`partial_primary`, `failed_business`, `not_run` in the eventual final adaptation;
no render source is changed merely to conceal incomplete results.

Outputs: `results.json`, `table.csv`, `report-inputs.json`, `manifest.json`.
No raw SQL reconstruction, native execution, remote commands, new gate,
standalone benchmark or synthetic measured data is part of this producer.
