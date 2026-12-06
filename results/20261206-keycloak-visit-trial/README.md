# Keycloak visit rewrite trial — pre-OpenMRS checkpoint

The isolated visit variant preserves the tested business results but does not
produce SQLRegion fusion. All 18 cells / 540 business requests passed semantics
and state checks; TTG Base and Adaptive are about 9.9 times the variant Off time.
This is a negative result, not a recommended replacement for the original app.

See reports/CONCLUSION-zh.md and reports/case-results.csv. Harness and report
files are byte-exact workspace copies. Absolute receipt paths refer to the
original workspace. Harness copies depend on earlier workspace helpers and the
frozen runtime; they are provenance, not a standalone installed runner.
Large raw archives remain in their original owned storage, not in this commit.
Runtime baseline: jac-ttg 7845d76f3. No OpenMRS/compiler changes are included.
