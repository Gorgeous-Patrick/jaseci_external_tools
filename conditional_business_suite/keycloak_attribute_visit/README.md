# Keycloak attribute inheritance: visit rewrite

This is an isolated source variant of `keycloak_attribute_inheritance`. It
reuses that app's exact fixture generator, independent Python oracle, native
full-state importer/verifier, pinned Keycloak contract, and five operations.
The only business-source change is replacing recursive `group_values` calls
with a nested `_GroupValues` walker that visits the already-validated
`ParentGroup` result.

The ordered user-group loop remains sequential: non-aggregate resolution stops
at the first group with a match. Within a group, a local match stops ancestry
unless aggregation is requested; aggregation visits every actual non-null
parent and unions the returned values. User-local results still return a list
with the same duplicates and position order. Parent edge cardinality and the
actual nullable `parent_key` are checked before visiting. `group_entries`,
`parent_reads`, and `user_attribute_rows` remain diagnostics checked against the
unchanged oracle.

API: `conditional_business_suite.keycloak_attribute_visit.prepare.adapter(app="keycloak_attribute_visit", scale="moderate", seed=42)`;
`prepare_case`, `setup`, `compare`, `verify`, and five operations match the
existing harness contract.

## Measured trial status — not recommended as an optimization

Dec6 original-versus-visit trial: 18 cells / 540 business requests, all result,
diagnostic trace and full-state checks passed. Six pure adapter tests and both
actual compiler catalog checks passed. Original fixture, expected outputs,
operations, native importer and oracle were unchanged/byte-equivalent.
This is fixed-fixture evidence, not a general semantic-equivalence proof.

Mean evaluation workflow HTTP times (five operations, mean of three process
means): original Off/Base/Adaptive =669.518/717.394/760.612 ms;
visit Off/Base/Adaptive =667.506/6622.933/6618.742 ms.
The rewrite's Off ratio is0.996995, but its Base/Off ratio is9.921914 and
Adaptive/Off is9.915634. All unfavorable results are retained.

Original catalog: AttributeRead1 SQLBlock,0 SQLRegions. Visit catalog:
AttributeRead1 plus _GroupValues1 SQLBlock,0 SQLRegions in either walker.
Static block presence did not yield whole-chain fusion. Across all cold/warm/
evaluation requests and three process repeats, Base enqueue counters increased
from72 (original) to2635 (visit); Adaptive from72 to2626. Runtime region traces
were zero throughout. Counts are distinct from evaluation HTTP times and do not
constitute a causal timing decomposition or a model-accuracy result.

This variant is retained for investigation, not promoted over the original.
Workspace report: project-notes/measurements/ttg-keycloak-visit-trial-20261206/
(RESULTS-zh.md, case-results.csv, operation-results.csv, stopped-v1.json).
No runtime/compiler implementation was changed for the trial.
