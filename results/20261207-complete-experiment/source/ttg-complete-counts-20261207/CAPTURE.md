# Graph 1 capture and count rules

This folder contains only graph-1 analysis/capture preparation. It does not run
the apps or alter runtime code. Existing source/oracle arithmetic in
`reproduction/ttg-access-fusion-census-20261205/derive.py` and its saved
`details.json` is reusable as **inferred** evidence, subject to matching the
new case, scale, fixture, and accepted workflow. Its intra column is an ideal
source-level grouping; it is not an executed strict-intra arm. A reusable
compiler description is an **SQLBlock template**. An **SQLBlock** is one
dynamic native-demand read unit: separate starts of one template at three
origins are three SQLBlocks, while one whole-tree instance spanning three
origins is one SQLBlock. Templates remain supplemental and never equal a
dynamic count.

## Required capture join

For each complete accepted workflow, keep one row keyed by
`case_id, app, scale, repeat_id, process_id, workflow_id, policy_mode`. The
count-only design is one matched `off` and one `base` workflow per case. Bind
both to the same fixture SHA, input fingerprint, and ordered operation IDs;
both workflows must independently pass their complete receipt and oracle.
This is a count diagnostic and makes no timing claim. In `off`, the dynamic
SQLBlock count is unknown because prefetch/BlockBindings binding is inactive;
registry absence does not mean zero dynamic units.
Preserve its exact
declared and observed operation IDs. A workflow is complete only if every
declared operation has a successful receipt and correctness/oracle result.
Sum operation counts only after this check; do not fill incomplete workflows.

1. **Logical native Access:** wrap `resolve_query`, `resolve_query_edges`,
   `resolve_query_count`, `resolve_query_exists`, and `resolve_query_prefix`.
   `_sql_pairs` is a fallback logical seam for direct calls only. A context-local
   guard makes nested public resolvers and `_sql_pairs` one event. This includes
   `_resolve_pairs` topology-cache and pure-memory branches that bypass
   `_sql_pairs`. Each event has an `access_id`, operation, actual
   invocation/frame ID, source read-site ID, and nested exact native key
   observations when available. Other nested cache probes are separate
   subordinate metadata, not extra Accesses. This is not SQL or wire count.
   Each workflow supplies explicit absolute business source roots bound to the
   frozen app manifest. Attribute the nearest Jac frame beneath one of those
   roots. Runtime Jac frames outside them are never labeled as app frames. If
   no eligible frame exists, keep the Access count but leave invocation and
   source-site attribution unknown.
2. **Strict intra group:** assign Access IDs to a group only when a source/compiler
   compatibility proof confirms safe grouping inside one exact function/ability
   invocation. Record that invocation ID and proof reference. Every other Access
   remains in `intra_native_remaining`; no cross-call, visit, or recursion join.
3. **Dynamic SQLBlock:** capture the reusable SQLBlock template, bound
   instance, activation, and job/publication events as separate streams. Add a
   member-proof map from the frozen compiler certificate/source map. The
   analyzer joins actual Access key origins and Jac read-site IDs to activation
   members. Validate actor/epoch, origin, member and certificate provenance;
   use scope when it is directly available, and leave the join unresolved when
   multiple same-scope candidates remain. Count each `(workflow_id,
   instance_id)` once if and only if at least one native-demand join validates.
   Export per-workflow dynamic SQLBlock rows with their member Access IDs and
   origins, plus the exact uncovered native Access IDs. Keep activation count,
   bound candidates, submitted jobs, publications, runtime-seen template
   descriptions, and complete compiled-template inventory as separate fields.

   For the live Base registry, the source path is
   `state.ctx.mem._ttg_background_sql.block_bindings.snapshot()`. Prefer the
   reversible `BackgroundSQLRun.close` wrapper: snapshot immediately before
   calling the original close exactly once. `close()` drains, invalidates, and
   clears `mem._ttg_background_sql`; taking the snapshot first preserves the
   bound instance and original epoch token. If there is no registry (Off) or no
   active workflow scope, record that fact rather than synthesizing an empty
   snapshot. Client receipt/oracle status is attached after the response and is
   not inferred by this server-side hook.

The native-member-demand link is essential: activation rows alone are planner
provenance, not proof that any Access occurred. For an `output_tree`, multiple
origin activations may belong to one bound instance; retain all activations but
count the validated dynamic SQLBlock once. Separate finite starts at different
origins are separate dynamic SQLBlocks. If no direct validated link is
available, leave the dynamic count and uncovered list unknown instead of
inferring them from an activation or template count. A complete binding
capture with no valid demand joins is a measured zero and lists every native
Access as uncovered; a missing Off registry is not that case.

Do not compare a recursive-call descriptor's `source_digest:rule_id` member
token directly to the native cache-key shape string. That identity relationship
is established through the exact compiled rule and source-site map. Likewise,
if two output-tree aliases remain possible for one observed read site, retain
the Access as uncovered rather than choosing an alias.

The observer records the Jac code object's instruction offset and Python source
position (line and column range) alongside the opaque read-site ID. Build the
member-proof map from the exact compiled catalog/certificate plus the frozen
code/source map, binding the coordinate convention and source hash. The
descriptor's line/column alone is not a proof; if it maps to multiple members
or cannot be reconciled to the observed instruction, leave the demand uncovered.

An inferred dynamic SQLBlock value is allowed only when the source/oracle
reconstruction derives unique workflow-scoped bound-instance equivalence keys
from the exact descriptor kind and origin/scope rules. The analyzer requires
one unique derived key per inferred dynamic SQLBlock. A static template count
by itself cannot populate that value.

New reports use `dynamic_sqlblocks`, `dynamic_sqlblock_groups`,
`dynamic_uncovered_native_accesses`, and
`dynamic_uncovered_native_access_ids`. The legacy `inter_groups` fields are
compatibility aliases. Call reusable descriptions SQLBlock templates, not
SQLBlocks.

The `capture-contract.json` file is the machine-readable field contract used by
`analyze.py`. Source/oracle reconstruction may be exported in parallel as
inferred values with its own method and references. Never overwrite or pool it
with runtime-observed values.

## Server and controller handoff

The server does not know whether the client later accepted the oracle. At
shutdown or after the final operation, call `observer.export_raw()` once and
persist its raw events, operation-scope counters, and drop counts. Do not add a
control endpoint. Persist controller receipts separately with one row per
workflow containing the exact identity, fixture/input/source-root fingerprints,
declared and observed operation IDs, and receipt/oracle booleans. The offline
join is `normalize_raw_capture(raw_export, controller_receipts,
member_proofs_by_workflow=..., member_map_complete_by_workflow=...)`, followed
by `analyze_capture(...)`. Identity mismatches fail closed; missing receipts,
scopes, snapshots, member proofs, or capped events remain incomplete/unknown.
The final join is produced after the HTTP responses, never inferred in the
server process.
