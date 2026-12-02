# Frozen global producer v2 — plan3 shape binding

`export_to_report_v2.py` is the authoritative source producer. V1 remains an
unexecuted draft. **V2 has not been imported/tested/executed during the sweep**;
source readiness is not numeric-export acceptance. Do not run until t3's explicit
accepted/stopped quiet handoff. No new approval layer is introduced.

Bound plan: `Eremote/plan-v3/plan.json`, SHA
`80c1bf41c6327e5a3532cbef6cf7279667639de546d9713543257682771f4b76`.
Carry receipt: `Eremote/correctness6-carry-v3.json`, SHA
`b38242d098e1d21111ecdef20e502344d5ad420b4608812efea50f11b6f89506`.
These are six correctness rows only, from the two explicitly approved old
indexes (watershed moderate and TPC-H Q17 SF .01); no old primary timing.

The authoritative sweep file is `Eremote/sweep-v3/index.json`; it does not need
to exist during source authoring. Its `stages` list supplies explicit
`{case,stage,index:{path,sha256}}` references. No separate user-authored stage map,
directory glob or guessed sample path is required. The exact approved carry map
in plan3 supplies the old correctness indexes, preserving old plan/source refs.
All other correctness and primary refs come only from the final sweep index.

After explicit quiet, the concrete command is:

```sh
python3 -B reproduction/ttg-deep-report-20261202/export_to_report_v2.py \
  --plan project-notes/measurements/ttg-deep-remote-20261202/plan-v3/plan.json \
  --inventory project-notes/measurements/ttg-deep-remote-20261202/plan-v3/inventory.json \
  --sweep-index project-notes/measurements/ttg-deep-remote-20261202/sweep-v3/index.json \
  --metadata project-notes/measurements/ttg-deep-report-20261202/pending-inputs-v2/pending-inputs.json \
  --output project-notes/measurements/ttg-deep-report-20261202/global-export-v1 \
  --quiet
```

The `EXPORT-ADAPTER-DRAFT.md` field mapping remains exact: saved
`metrics.primary.HTTP_sum_ms`/`HTTP_ms`, literal `sql_*` and statement status
counts, real `wait_cycles`, protocol sum/union and actual perRPC times. In v2,
the explicit sweep replaces the draft stage-map argument. All 192 cells/66
invalid-null outcomes and all metric repeat vectors remain in JSON/CSV.

Per-variant correctness failures, all measured/warmup failures and original
summary/error/runtime/config refs are retained. A five-success vector does not
make a cell `complete` if a warmup failed, parent stage is incomplete or source
after failed. Partial measured n1/n2/n3/n4 is retained; attempted/failed rows are
separate. If a controller infrastructure exception leaves a failing sample
unindexed, counts are explicitly **known indexed attempts**, with
`indexed_attempt_count_complete=false`; the failing parent sweep/stage is
retained and no missing per-variant cause or zero-attempt claim is invented.

The source reads **saved summaries and metrics only**. It does not read raw SQL,
events, calls, packet payload, trace archives, secrets or private actor contexts.
Accepted actual deep correctness operations populate native-depth proof refs;
other depths stay expected. Runtime identities/config come from final plan and
actual saved summaries. Separate diagnostics stay empty until later accepted
inputs exist. No CPU/RTT/hit/usefulness explanation is synthesized.

Final renderer adaptation must retain the producer's `failed_business`,
`partial_primary` and `not_run` states; those literal outcomes may not be hidden
to satisfy the earlier render template. This is export-to-report source work,
not a new benchmark, timing gate, native test or runtime/app edit.
