# VisitWeave measurements, 2026-12-23

These are the numerical records for the 21-workload rerun. Each file listed in
SHA256SUMS is byte-identical to the corresponding entry in the research
delivery manifest (SHA-256 7c5fb76302978ec6963a689da8bd8173d63c48a9f6aaa12683ad690cbe098ca9).
Run the following from the parent of this directory with Python 3.10 or later.

    python3 scripts/verify.py

The verifier needs only the standard library. It checks hashes, recomputes
workflow and process averages, checks grouping totals and cross-checks the
paired protocol exports. The archive includes derived measurements and
process records. It excludes the private deployment inventory, raw database
images, machine paths, full SQL traces and per-run administrative logs.
References to excluded audit inputs in the original validation receipts
identify the source of the receipts. They are not verifier dependencies.

## Which tables to use

* current-large-db/workload-sizes/workloads.csv gives actual database bytes,
  graph size and selected component counts. There are 19 databases. JDrive
  and OpenFGA each share their database with a read/write variant.
* current-large-db/graph-counts/graph-counts.csv records dynamic grouping
  of the same reads at different scopes. A singleton block can be a region.
  Background starts in regions/ are separate measurements.
* current-large-db/results/e2e.csv covers four Jac modes. workflows.csv
  includes one cold, two warmup and eight evaluation workflows in each
  fresh process. Use the mean of eight evaluation times per process, then
  the arithmetic mean over three processes. operations.csv is finer grained.
* current-large-db/results/dbtime.csv and exchanges.csv cover six arms.
  Client protocol time is the union of measured protocol intervals,
  including overlapping work once. PostgreSQL duration is a separate sum.
  ReadyForQuery messages measure completed protocol exchanges. Counts of
  SQL statements can differ. Use the paired six-arm measurements for this
  comparison, including for Jac. The separate E2E experiment has different
  instrumentation.
* 2026-12-23-deep-dbtime/deep10/ records the paired run for ten recursive
  workloads. Both JS arms use the same helper-extracted input before and
  after running Reformulator. all21/ combines those ten with the remaining
  eleven. Four CSVs are intentionally mirrored from current-large-db/results/
  to preserve the original two exports. The verifier checks their equality.
  These are the same observations and must not be pooled twice.
* current-large-db/results/prediction.csv compares count MSE on five
  workloads. usage-eval-workflows.csv distinguishes prefetched units P,
  demand D, their intersection and actual use U. An undefined ratio stays
  undefined. U/P differs from demand coverage and from U/D.
* current-large-db/supplemental/ contains the database size, request size
  and added RTT sweeps. Each group has three process observations and uses
  three evaluation workflows per process. The 405 observations include 45
  reused from this round. See process.csv for the reuse indicator.
* current-large-db/audit/validation.json records 1,610 fresh executions
  including pilots (1,025 primary, 180 paired Deep, 405 supplemental).
  The supplemental fresh count includes 45 pilots and 360 main executions.
  Reuse does not add fresh executions.

The Jac source revision recorded in current-e2e-verification.json is
dd5985001e852ffa4cb39d0e43b1916ba4f5be2f. The executed system also used
the frozen runtime, post4 overlay and Atlas typed-edge correction. Prepared
statements were disabled. A checkout of the Jac commit alone does not
reconstruct that configuration.
