# Local Jac / remote PostgreSQL report inputs v1

Source preparation only until t3's accepted export + explicit quiet. No plots,
imports of Jac/matplotlib, raw scans or fake measurements belong to assembly.
The final renderer uses the copied accepted white `Deck` primitives.

`inputs.json` has schema `ttg-deep-remote-report-v1` and these fields:

- `frozen`, `accepted`, `quiet`: all true for actual render; false in the owned
  pending template. The renderer refuses pending input. `execution_date`,
  `baseline_commit`, `sample_regime` are source/accepted metadata.
- `evidence`: named `{path,sha256}` refs to accepted source, plan, runtime,
  source-after, restart/reset lifecycle, semantic, export, independent review,
  diagnostics and relocation artifacts. No credentials/private connection URLs.
- `topology`: literal local Jac and remote PG hosts/routes, version and actual
  remote lifecycle receipts. First-use host-key trust is not independently
  authenticated; PG restart does not clear OS storage cache.
- `variants`: exactly `off`, `conservative`, `four_removed`; stable labels,
  runtime-manifest refs and exact configuration. Third variant removes ONLY
  `SET LOCAL lock_timeout`, `SET TRANSACTION READ ONLY`,
  `SET TRANSACTION SNAPSHOT`, `SELECT pg_backend_pid()` from worker setup;
  BEGIN stays. Experimental snapshot semantics are disclosed prominently.
- `apps`: fixed ten app metadata from checkpoint v2 catalog `087b2c99`, with
  concrete Jac handler/edge/predicate descriptions and scale counts. All depth
  fields from that source are `oracle_expected_*`. Optional accepted
  `native_depth` attaches actual complete-FIFO-trace review + witness paths.
  Depth L counts visited domain nodes; it is L−1 domain edges, excludes Root and
  is not host call-stack depth.
- `tpch`: all 22 identities and both copied DBGEN scales `.001` / `.01`, source,
  exact counts, independent SQL oracle and strict comparison refs. Q6/Q14/Q17/Q19
  NULL aggregate repairs are app semantic repairs, not runtime optimizations.
- `cases`: **all** intended deep app/scale and TPCH query/scale identities in
  fixed plan order. Each has `{case_id,family,app,scale,title,expected_HTTP}`.
  Expected candidate matrix is 20 deep workflow + 44 TPCH single-query cases;
  final plan metadata is authoritative, failed/unsupported cases are retained.
- `cells`: one row per intended case × variant, including terminal failures.
  `{case_id,variant,status,n,metrics,refs}`. `status` is one of `complete`,
  `timeout`, `unsupported`, `failed_correctness`, `failed_infrastructure`,
  `not_run_after_failure`, `pending`. Terminal `n` and observed samples remain
  literal; unmeasured metric is null/absent, never zero. No success-only pruning.
- `metrics`: statistics `{n,values,median,min,max}` from accepted native records.
  Full repeat vectors retained. Keys: `HTTP_response_sum_ms`, `business_requests`,
  `data_SQL`, `control_SQL`, `total_SQL_SENT`, `send_ready_exchanges`,
  `SQL_completed`, `SQL_error`, `SQL_skipped`, `first_HTTP_ms`,
  `later_HTTP_sum_ms`, `DB_sum_ms`, `DB_union_ms`.
  The first/later fields are per-workflow n5 vectors from actual perRPC wall:
  first business HTTP duration and sum of remaining business HTTP durations.
  For one-query TPCH there is no later request; null rather than invented zero.
  SQL SENT includes skipped commands sent before error, distinct from execution.
  Data/control lexical classification unchanged; purpose categories orthogonal.
- `samples`: accepted primary records with sample/variant/repeat identity,
  measured/warmup status, every RPC `{ordinal,path,start_ns,end_ns,wall_ms}`, literal
  SQL SENT/status counts and unique legacy/batch intervals or exact artifact refs.
  Statements within a batch have null per-statement wall; count one batch span.
- `diagnostics`: **separate** accepted diagnostic findings, or empty. Each names
  case/variant/sample scope, concrete measured observation, source interpretation,
  limitations and evidence refs. No wall-minus-DB CPU inference, pure RTT claim,
  publication-as-hit or assumed unsupported-to-general-speedup inference.

Measured `cells`, `samples` and diagnostics remain unset in source preparation.
Proposed sizes are not silently final until accepted plan/native/capacity binding.
Final build requires export/review/quiet refs; no rendering is authorized solely
by this contract or a pending file. Main/t4 perform actual visual/numeric review.
