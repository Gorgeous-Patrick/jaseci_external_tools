# Conditional business ports: measured coverage (2026-12-06)

All five ports passed native business-result and full physical-state checks in
Off, TTG Base and TTG Adaptive on clarity1 PostgreSQL with local Jac runtime.
These are constructed `moderate` fixtures of the documented upstream subsets,
not production-scale performance claims. See each port README for exclusions.

No port generated a conditional SQLRegion in this run. They are **not yet
validated as demonstrations of conditional fusion benefit**. General workload
suitability remains unclassified; successful migration does not imply compiler
coverage or a performance improvement.

| Port | Static SQLBlocks / SQLRegions | Base / Off time | Adaptive / Off time | Current coverage |
|---|---:|---:|---:|---|
| OpenMRS concept sets | 0 / 0 | 0.9964 | 0.9792 | No certified block in the measured walker |
| Keycloak attribute inheritance | 1 / 0 | 1.0634 | 1.0407 | Partial finite-block coverage, no conditional region |
| Keycloak composite roles | 0 / 0 | 1.0410 | 1.0402 | No certified block in the measured walker |
| OFBiz manufacturing BOM | 1 / 0 | 1.2600 | 1.2722 | Partial finite-block coverage, slower than Off |
| Odoo phantom BOM | 2 / 0 | 1.7067 | 1.6674 | Partial finite-block coverage, slower than Off |

Ratios greater than 1 mean slower. Each point averages three evaluation
workflow totals within each fresh process and then three process means. The
workflow operation counts are 3, 5, 4, 3 and 3 respectively. Cold and two warmup
workflows are excluded from this primary statistic. These short fixed-fixture
repeats do not establish statistical equivalence or model accuracy. Static
block counts do not count dynamic invocations, background jobs, or cache hits.
Both TTG arms use Always block admission; Adaptive additionally enables the
conditional-region predictor where a compiler certificate exists.

Workspace evidence: `project-notes/measurements/ttg-conditional-ablation-20261206/remaining-summary-analysis-v1/`
contains exact CSV vectors, summary hashes, actual job/publication counters and
the Chinese report. The original import-failed harness attempt remains recorded;
18 complete JDrive/DayTrader cells were carried and all 45 port cells ran fresh.
No failed or partial port run is included in these points.

Source-shape explanation:
`project-notes/measurements/ttg-conditional-prediction-20261206/source-certificate-shape-note.md`.
Current homogeneous single-hop `visit` region certification does not cover
arbitrary recursive helpers, heterogeneous paths, visited sets or short-circuit
returns. No rejection-code trace was captured, so the source note does not
invent per-walker compiler rejection reasons.
