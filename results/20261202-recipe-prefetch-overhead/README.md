# RecipePantry prefetch overhead and four-command removal

Measured on 2026-12-02. Each workflow contains the same 19 business HTTP
requests. Production runtime: `jac-ttg` commit
`f4d819c52500ddae4df853d97c948bb0b048a178`. Experimental runtime changes are
isolated snapshots; the production checkout was unchanged.

## Fresh comparison with TTG Off

Three separate correctness workflows, three excluded warmups, and five fresh
measured workflows per variant, with rotated ordering:

| Median | TTG Off | Conservative, current | Conservative, four commands removed |
|---|---:|---:|---:|
| Sum of 19 HTTP response times (ms) | 203.270427 | 214.232947 | 215.421847 |
| SQL statements sent, including control statements | 364 | 828 | 618 |
| Actual SQL send-to-Ready exchanges | 364 | 485 | 478 |

The removal variant's median HTTP time is 5.98% above Off, with 31.32% more
exchanges. Off varied from 190.665808 to 282.479322 ms; all five observations,
including the slow observation, are retained. These are descriptive n=5 results,
not a statistical significance claim. See `off-comparison/export-v1/`.

## What was removed

The experiment removes four worker setup statements: `SET LOCAL lock_timeout`,
`SET TRANSACTION READ ONLY`, `SET TRANSACTION SNAPSHOT`, and
`SELECT pg_backend_pid()`. `BEGIN ISOLATION LEVEL SERIALIZABLE` remains.
Both comparison variants record the real backend PID from connection startup;
the experimental worker reads that field instead of issuing a PID query.

Foreground snapshot export, prestarted worker pool, connection pooling,
queries, payload loading, cancellation/epoch checks, and batched
`ROLLBACK`/`DISCARD ALL` cleanup remain. **The experimental worker does not import
the foreground snapshot.** Passing the single-user fixture is not evidence of
equivalent behavior under concurrent writes. This is a performance experiment,
not a production recommendation.

In the preceding independent two-variant n=5 round, current/removal HTTP medians
were 219.530785/218.277724 ms; SQL counts 824/621; exchanges 480/479. The first
PantryBoard batch decreased from eight statements to four with identical path
row counts (3, 2, 0), and its median send-to-Ready interval fell from 2.041168 to
1.843485 ms. Those observations are retained under `no-setup/`; they are not
pooled with the newer Off comparison.

## Observation-cost diagnostic

Before the removal experiment, nine separate workflows compared three sampling
regimes (three repeats each). Median HTTP sums were 221.842313 ms with the common
SQL/GIL instrumentation, 223.968870 ms with additional small stage spans, and
335.172240 ms with stage spans plus the full timeliness observer. The control is
not completely uninstrumented; scheduling and query counts also changed, so the
difference is not a fixed-work per-hook overhead estimate.

For the first PantryBoard job with small spans, median binding was 0.086845 ms,
connection acquisition 0.040788 ms (reused, no new socket), and submit-to-first
path-cache publication 4.033291 ms. Publication began about 0.604 ms after the
foreground Meal query started. The publication timestamp is the first cache put
for the job, not specifically the Meal key. Nested spans overlap. Send-to-Ready
includes database execution and client decoding/callbacks, not pure network RTT.
See `stage-cost/analysis-v1/`.

## Package contents and verification

The three studies retain **44 accepted workflows** (836 business HTTP requests)
in distinct scopes: nine observation diagnostics; two correctness plus twelve
primary workflows for removal; three correctness plus eighteen primary
workflows for the Off comparison. All owned servers and clusters stopped.

* `*/source/`: original study scripts, with original workspace paths unchanged.
* `*/provenance/`: plans, indices, lifecycle records, acceptance/metric references,
  source manifests and compressed full source-file hash maps.
* `*/cases.tar.xz`: byte-preserved selected case evidence: SQL/event/stage traces,
  request times, semantic/state/GIL proofs, fixture/results and application source.
* `runtime-deltas/`: exact baseline-to-experiment patches and full runtime
  manifest references. Only three runtime source files differ in the removal
  snapshot; production sources were not edited.
* `source-map.json`: original paths, hashes and packaged file/archive locations.
* `manifest.json`: hashes of all package files except the manifest itself.

Run the stdlib-only package/readback check from any directory:

```sh
python3 verify.py
```

Archives deliberately omit compiler caches, database directories and server logs.
Original case seals still list those omitted files; the selected archived members
are checked against the original seals, not presented as complete case copies.
Full runtime trees and transitive harness dependencies remain in the original
workspace. This package supports offline inspection of the measured evidence;
it is not a standalone benchmark rerun distribution. Raw originals are retained.
No previous results were overwritten or pooled.
