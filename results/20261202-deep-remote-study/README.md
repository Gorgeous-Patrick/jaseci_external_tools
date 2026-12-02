# Deep visits and TPC-H with remote PostgreSQL

Measured on 2026-12-02: free-threaded Jac runs locally; a dedicated PostgreSQL
18.6 instance runs on clarity1 through an owned SSH forward. The new applications
are in [`../../deep_visit_suite`](../../deep_visit_suite), and the adapted 22-query
TPC-H workload, fixtures and independent SQL references are in
[`../../deep_visit_tpch`](../../deep_visit_tpch).

## Results

* [Final 67-page report](ttg-deep-remote-study.pdf)
* [All 192 planned policy cells, CSV](table.csv)
* `export/results.json.gz`: full accepted sample vectors and evidence references.
* `report/final-inputs.json.gz`: final slide inputs, including both investigations.

All 42 runnable case/scale groups completed three variants, each with one excluded
warmup and five measured repeats: **756 accepted workflows = 126 warmups + 630
measurements**, with 126 separate correctness identities (60 unchanged deep-app
identities carried; 66 fresh TPC-H identities). All original SF 0.001 TPC-H cells
(66 policy cells) remain explicitly invalid with null times: the pinned PartSupp
fixture has duplicate primary keys. No deduplication or comparator waiver was used.
SF 0.01 passed all 22 queries. No previous timing samples are pooled.

Conservative HTTP medians exceed Off in 41/42 runnable cases; the four-statements-
removed variant exceeds Off in 42/42. The sole lower Conservative median is
NetworkFaults larger (~0.26%); this is not a statistical significance claim.

The FlowAudit retained compiled plan excludes the main recursive work: foreground
path/payload queries remain unchanged and entry prefetch adds work (slides 63–64).
TPC-H Q8 has the largest Conservative/Off median ratio, **3.034×**: 16.075 vs
5.298 seconds. All five repeats retain the same foreground SQL fingerprint/text
multiplicities after excluding three snapshot exports, while Conservative adds
4,316–5,709 background SQL statements (slide 67). These observations do not assign
causal CPU or network milliseconds, prove timely cache hits, or establish the
same cause for every application.

Across all 756 primary workflows **including warmups**, the audited totals are
1,476 HTTP requests, 4,544,577 SQL statements sent/completed, zero statement
errors/skips, and 3,439,290 actual send/Sync/Ready cycles. An exchange includes
database execution and client processing; it is not a pure network RTT or TCP
packet count. Original bind parameter values were not retained.

## Method and variant caveat

The variants are Off, Conservative, and Conservative with four worker statements
removed: lock timeout, READ ONLY, snapshot import, and worker PID SELECT.
BEGIN remains. The removal variant does not share the foreground snapshot;
single-user fixture correctness does not establish concurrent-write equivalence.

Each sample imports/restores the same data, verifies state and runs ANALYZE before
the final dedicated PostgreSQL restart. Jac restarts too. Business requests run
without an intervening state inspection; post-verification is outside the clock.
PostgreSQL restart does **not** clear the OS page cache. All variants use the
declared common cache paths and measurement instrumentation. Failed, superseded
and invalid attempts are preserved separately from accepted measurements.

The frozen sweep exited with a final **cleanup-only** assertion after all 756
samples completed: it required a `templates-v1` receipt for the new `templates-v5`
TPC-H template. Original source and failure remain intact. The separate reviewed
`cleanup_templates_only_v2.py` verified 20 already absent templates and deleted
only the remaining successful template. PostgreSQL and the study SSH forward are
stopped. Failed/unlisted and superseded database evidence was protected.

## Package integrity and execution dependencies

Run the offline byte-integrity check from any directory:

```sh
python3 verify.py
```

`manifest.json` hashes every package file except itself. `source-map.json` maps
copied files to original workspace paths and hashes; gzip members decompress to
the original bytes. Reviews, plans, stop/cleanup receipts and selected diagnostic
records are included. The 15.2 GB raw evidence, whole runtime trees, compiler
caches, preview PNGs, database directories and private authentication state remain
outside this package. Their original references are provenance, not a claim that
all referenced files are bundled or paths are portable.

The archived scripts are **workspace-bound**, not a fresh-clone benchmark launcher.
Their original invocation was:

```sh
python3 -B reproduction/ttg-deep-remote-20261202/sweep_v5.py \
  --plan project-notes/measurements/ttg-deep-remote-20261202/plan-v5/plan.json \
  --output project-notes/measurements/ttg-deep-remote-20261202/sweep-v5
```

Do not rerun in that completed namespace. Changing only `--output` is insufficient:
case/template/private paths, hashes, ports and owners are bound inside the plan;
successful templates have been cleaned. Independent execution requires a new
namespace and plan, fresh provisioning and correctness, compatible CPython 3.14.6
free-threaded/Jac infrastructure, and newly supplied credentials. Never replace
the frozen runtime with an arbitrary installed Jac.

`source/` includes the study scripts, report renderer, application checks, and the
borrowed batching, observation, HTTP and free-threaded launcher helpers. Plan/carry
builders still require their historical checkpoint lineage and are preserved as
source, not claimed as standalone bootstrap tools. Production `jac-ttg` remained
at `f4d819c52500ddae4df853d97c948bb0b048a178`. Runtime manifests are under
`evidence/runtime-{before,fixed}`; the preceding experiment's patches are also
available in `../20261202-recipe-prefetch-overhead/runtime-deltas/`.

No live database passwords, private contexts/JWTs, SSH private keys or PGDATA are
included. Literal development fixture credentials in source are not deployment
credentials.
