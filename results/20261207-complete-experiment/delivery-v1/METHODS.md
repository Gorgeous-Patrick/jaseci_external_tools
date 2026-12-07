# Methods and evidence status

## Workload and provenance

The frozen selection (051a) contains 17 fixed cases: 14 core workloads and 3
conditional candidates. It uses only the larger Deep scale, JDrive's 255-folder
fixture, and DayTrader's 100-holding/50-symbol fixture. The selected fixture
and business source are held constant across mode/repeat cells; the three
process repeats are not independent draws of applications or datasets.

The Jac runtime ran locally in its free-threaded build. PostgreSQL ran on the
dedicated clarity1 host (PostgreSQL 18.6, as recorded by the retained environment
receipt). Each case used its owned database with exact state verification;
the same case state was reused across its mode/repeat cells. PostgreSQL was
restarted between independent cells, which resets server buffers but does not
clear the operating-system page cache. No equalized cold-OS-cache claim is
made. Common source and compiler cache paths were reused; each cell started a
fresh business process and model state.

## Performance schedule and estimator

The performance matrix has 17 cases × 3 modes × 3 fresh process repeats = 153
accepted process cells. Each process runs one cold workflow, two warmup
workflows, and three evaluation workflows. Each workflow contains the case's
declared business operations.

For each evaluation workflow, operation HTTP durations are summed. Within a
process, the three evaluation workflow sums are averaged. The primary case/mode
point is the arithmetic mean of the three process means. Process-level points,
paired repeat ratios, and ranges remain in the performance CSV; repeated
workflows inside one process are correlated observations, not additional
independent repeats. Cold and warmup costs are reported separately.

Request HTTP timing includes the common observer and mode-specific online work.
Post-response drain is outside the HTTP interval and is retained separately.
PostgreSQL restart is not an operating-system cache flush.

## Mode definitions

All modes use the same topology index, prefetch limit (2048), one prefetch
worker, cross-root resolution, and thread-based async prefetch setting.

- **Off:** prefetching disabled; fused SQL and background SQL disabled.
- **TTG Base:** dependency prefetch enabled, fused SQL and background SQL
  enabled, admission model set to `always`, SQLRegion prediction disabled.
- **TTG Adaptive:** same settings as Base, with SQLRegion prediction enabled.

Both TTG arms use the Always block-admission policy in this experiment. The
Base/Adaptive contrast evaluates expected-visit prediction for conditional
SQLRegion extension. It does not evaluate the older Beta-based block-admission
policy. End-to-end results alone do not establish prediction calibration.

## Native Accesses, strict intra groups, and dynamic SQLBlocks

The count workflow is a separate 34-workflow Off/Base diagnostic (17 cases ×
two modes), not a subset or relabeling of the 153 performance cells. A native Access is one observed
logical resolver call. It is not a SQL statement, cache hit, or network
round-trip.

Strict intra groups require actual Access IDs in one exact Jac function/ability
invocation and a validated compatibility proof. The recursive additive map
intersects those calls with a proven dynamic SQLBlock member partition, and
groups only consecutive Accesses with the same invocation and certified
read-unit. A transition to another observed invocation or block splits the
run. Uncovered reads remain singleton native units; missing invocation/order
evidence stays unknown. A singleton is not represented as zero groups or zero
work.

A whole-tree SQLBlock count requires an actual bound runtime instance joined
to native Access demand with exact catalog, member, and identity evidence.
For certified single-member finite blocks, one returned native Access with
one exact, unique compiled-member proof counts as one block execution.
Multi-member finite blocks instead require a complete dependency/member join
to the same execution; their members are not counted as separate blocks.
That count does not require a registry instance or worker job; a pure-memory
result or a registry-cap decline does not erase the proven Access/member
execution. Neither count represents SQL statements or completed workers.
Reusable templates, activations, submissions, and completed jobs remain
separate evidence types. The Off registry is inactive, so its whole-tree
instance count is unknown rather than zero. Missing member proof or a failed
Access-to-member join does not mean the native Access did not occur: retain it
as a native fallback unit. Do not describe an unmapped access as an
unsupported runtime descriptor unless compiled and runtime evidence establish
that conclusion.

The candidate-app count summary is therefore reported as two components:
certified observed dynamic block/member units plus native fallback Accesses.
The current completed count record reports Keycloak composite roles 0 + 3,069, OFBiz
manufacturing BOM 3 + 1,194, and Odoo phantom BOM 3 + 57. These are conservative
observed group/fallback counts, not suitability verdicts. In particular, the
Keycloak roles catalog has a static descriptor but no mapped member proof or
captured runtime template; its zero certified units does not prove that the
descriptor is unsupported. OFBiz has a source-site proof for three accesses;
the rest remain fallback. Odoo has two source-site proofs covering six
accesses, but only three accesses joined to dynamic units; its remaining
accesses stay fallback. The completed compact summaries and exact catalog and
proof references are the provenance for these values; static catalog rows are
never substituted for runtime counts.

The selected 34-workflow count export keeps the original 17-case Off/Base
denominator. Two fresh Keycloak attribute count-only workflows replace the
older Keycloak pair; the old failed pair remains preserved as excluded
evidence. The accepted CSV is
`project-notes/measurements/ttg-complete-experiment-20261207/count-delivery-v1/dynamic-counts.csv`
(SHA-256 `9dbe3bdd658b3a03798df00e3caa23edaaa5514cd6c2cb4782614f0ba7cca4e6`),
and its evidence index is
`project-notes/measurements/ttg-complete-experiment-20261207/count-delivery-v1/evidence-index.json`
(digest prefix `bda72d2f`; the final delivery index binds its complete digest and
all per-workflow references). No failed pair is pooled with the replacements.

For Keycloak attribute inheritance, 1,661 native Accesses produce 1,661
strict-intra effective units, of which 1,656 are exact, unique finite-member
executions and five remain native fallbacks. The member-proof count is per
actual Access; it does not infer descendant origins or count registry rows.
This finite-member result must not be described as 1,656 whole-tree runtime
instances.

OpenMRS required a separate, source-certified dependency join because the
second recursive query reads child origins derived from the first query, not
the helper's root origin. The accepted offline join uses the exact compiled
rule (`origin_rule=0`), member/read-site proof, operation, helper invocation,
actor, epoch, and uniquely root-linked runtime instance. It extended existing
groups only. The accepted result is 1,531 native Accesses, 574 strict intra
units (572 groups plus two singletons), 384 dynamic groups, 1,147 certified
child-read joins, and zero uncovered/unknown Accesses. This is count
provenance, not a timing result. The bounded source and focused test record are
`reproduction/ttg-complete-report-20261207/join_certified_dependencies.py`
(SHA-256 `010b0c97b882bff5701d59c1a03ee592255db71763f1871d4f7961f9bf51b30b`)
and its eight passing pure tests. The accepted result manifest is
`/run/user/1007/ttg-final-count-remaining-analysis-v1/manifest.json` (SHA-256
`f14e9e67eaeb6ad2da07c438485b1e90d63e526ddd2fb3bd617ec05eb2232986`).

The bounded `BlockBindings` registry is production policy state, not an
unbounded count ledger. If its capacity makes a whole-tree snapshot incomplete,
that snapshot cannot support a zero or complete whole-tree count, and the
production capacity must not be raised just to improve reporting. A separate
count-only supplement must keep attempted logical entries distinct from
returned bindings and native activations, using exact template/member,
origin, actor, epoch, scope, and the registry's existing deduplication
identity. A capacity-declined attempt alone is not an observed group, job,
fetch, or SQL execution. For single-member finite blocks, the accepted count instead comes
from the exact unique Access/member proof described above, including accesses
that did not launch a worker or SQL statement. Overflow or missing proof stays
unknown/fallback and never completes an incomplete registry snapshot.

For Keycloak attributes, the earlier runtime snapshot ended with an incomplete
snapshot error and is preserved as superseded evidence. Two fresh count-only
workflows replace the old Keycloak pair within the selected 34-workflow count
set; the failed pair is preserved but excluded. Their exact per-Access member
proof produces the finite-execution result above, without claiming a complete
whole-tree registry count.

The postprocessor's effective strict-intra units are certified groups plus
remaining singleton Accesses. Dynamic SQLBlock groups and uncovered native
Accesses are likewise displayed as separate components; the certified block
count remains visible. These are conservative observed partitions, not an
optimal grouping, an alternate-SQL execution, or evidence of speedup.

## Evidence status and limitations

Performance delivery v2 is accepted for all 153 cells. Count-only evidence is
separate. The corrected OpenMRS join, fresh Keycloak finite-member proofs, and
candidate summaries above are accepted count evidence. Earlier failed joins
and incomplete whole-tree snapshots are preserved but never interpreted as
zero Accesses or zero finite-member executions. The final per-case CSV retains
certified block/member units, native fallbacks, and unknowns as separate
components.

Three process repeats support descriptive summaries only. The fixed fixtures
do not support population claims about independently sampled datasets. End-to-
end timing differences do not identify CPU cost or establish that grouping,
SQLRegion prediction, or any one mechanism caused a change. No confidence
interval, equivalence claim, or universal speedup claim is made here.
