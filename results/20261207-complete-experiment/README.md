# Complete TTG experiment checkpoint

[Chinese report, figures and CSV](delivery-v1/README-zh.md). 17 cases, 153 accepted performance cells and 34 selected count workflows. Local runtime / clarity1 PostgreSQL. All regressions retained.

This package preserves final public deliverables and count proof archive, not private DB credentials or all remote raw archives. Original absolute paths and hashes remain in evidence records; package-manifest.json binds these copies. Source postprocessors are under source/. The two figures use separate performance and count captures.

[BOM slowdown source/counter investigation](bom-diagnosis-v1/REPORT-zh.md). Runtime checkpoint: `f95b54626`; targeted precommit tests: 5 native-call +14 row-validation +7 compiler checks passed (26 total). No new performance or DB run for this diagnosis.
