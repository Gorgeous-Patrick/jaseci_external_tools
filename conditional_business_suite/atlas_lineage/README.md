# Apache Atlas dataset lineage subset

This is a new read-subroutine port of Apache Atlas, not an Atlas server or a
claim that all Atlas APIs were migrated. The pinned upstream is
[`apache/atlas@22797f8164eec37b847b2abd0c5729d133245e86`](https://github.com/apache/atlas/tree/22797f8164eec37b847b2abd0c5729d133245e86),
Apache-2.0. `provenance.json`, `LICENSE.upstream`, and `upstream/` retain exact
source locations, Git blob identities, SHA-256 hashes, and original license
headers. The migrated functions are `EntityLineageService.getLineageInfoV2`,
`traverseEdges`, `addEdgeToResult`, and `processEdge`; the relation equality
contract comes from `AtlasLineageInfo.LineageRelation`.

## Fixed public operation and restrictions

The source API is `GET /v2/lineage/{guid}?direction=OUTPUT&depth=0` with a Dataset
root, `atlas.lineage.query.use.gremlin=false`,
`atlas.lineage.on.demand.enabled=false`, and `atlas.lineage.max.node.count=9000`.
The service converts public depth 0 to -1 and decrements on recursion, so this
means unbounded hops. Dataset visitation, recorded before adjacency reads,
terminates cycles. The source reads incoming `__Process.inputs` edges and then
outgoing `__Process.outputs` edges. Both native edge types physically point
from Process to Dataset. It emits both relations before testing the destination
visited set, preserving back edges and self-loop relationships in results.

The declared fixture domain is immutable, active, fully visible entities with
unique business GUIDs, valid endpoints, productive processes (at least one input
and output), and one relationship per process/label/dataset pair. Every entity
GUID is one-to-one with its physical node identity. Inputs and outputs carry
the actual relationship GUID and endpoint GUID fields; there are no transitive
edges, cached traversal decisions, depths, or expected results in the database.
Invalid fixtures fail preparation; runtime behavior for missing entities,
nonproductive processes, unsupported types, or authorization failures is not
claimed. No process-root, positive-depth, INPUT/BOTH, on-demand, Gremlin,
concurrent-mutation, or result-cap behavior is benchmarked.

The source's nominal node cap actually tests relation-set size `> 9000` before
adding a relation. Fixtures contain fewer than 1024 relationships, so it never
binds. They do not emulate or change that boundary. Header projection is exactly
`guid`, `typeName`, `name`, `attributes.qualifiedName`, and `status`; classifications,
labels, meanings, display enrichment, and authorization scrubbing are excluded.
This is a projected map/set semantic comparison, not full Atlas JSON parity.

## Code-shape migration and ordering

`app/server.jac` stores Dataset and Process as nodes and the two Atlas relationship
labels as typed edges with real fields. Dataset entry checks a request-local
visited set, then visits incoming input edges plus their process endpoints.
Process entry visits outgoing output edges plus their dataset endpoints. Edge
entry handlers collect their actual relation fields. This uses two adjacency
read sites and no reified relationship nodes or extra connector traversals.
Process entries are allowed to repeat when a process has multiple reached
inputs. There is no process-level cache or precomputed traversal.

Jac visits schedule FIFO rather than Java recursive DFS. This preserves the
lineage map/set for the declared unbounded, immutable, below-cap domain only;
it does not preserve probe order, Java call counts, or positive-depth semantics.
The productive-process restriction makes input-edge emission upon edge entry
equivalent to the source emission inside its first successful output iteration.
Visited state is fresh per request; ordinary native object/query caches remain.

`app/assemble.py` performs only outer output normalization: a GUID-keyed entity
map and a set of `(fromEntityId,toEntityId,relationshipId)` triples. Input
relations normalize Dataset -> Process; output relations Process -> Dataset.
No output order is promised by upstream HashMap/HashSet. Sorted serialization is
common to all comparison modes and not a new traversal ordering contract.
An isolated root has its request GUID but empty entity and relation collections.

`oracle.py` independently validates raw fixture records and executes upstream-style
iterative DFS with an iterator stack, marking datasets before descent and
emitting actual input/output relationship pairs before the visited test. It
uses no Jac/importer/assembler code or native UUID mapping and never supplies
runtime control data. The extra test-only FIFO model checks the migration's
set/map equivalence; it is not the reference used by the adapter.

## Adapter and physical state

Use `conditional_business_suite.atlas_lineage.prepare.adapter(app='atlas_lineage',
scale='larger', seed=42)`; supported scales are `small` and `larger`.
`prepare_case(app, scale, seed, directory)` returns `source_dir`, `environment`,
`fixture_metadata`, and three `operations`: `cyclic_root`, `alternate_scc`,
`isolated`. All target `AtlasLineageRead`, with empty request bodies and the
appropriate `target_key`. Inherited `setup(client)` returns authenticated root
and fresh native node UUID mapping. `verify(client, context, phase)` checks all
physical node fields/owners and all edge endpoints/types/fields/owners before
and after execution; `compare(client, operation, envelope, context=None)` checks
exact normalized output against the independent oracle.

| Scale | Dataset nodes | Process nodes | Lineage edges | Setup edges |
|---|---:|---:|---:|---:|
| small | 9 | 12 | 25 | 1 |
| larger | 65 | 96 | 193 | 1 |

The two strongly connected components are joined only main -> alternate. A
separate process creates main0 -> main0, and one process has two distinct inputs.
Root and alternate-root operations therefore exercise different closures.
Only a typed `SuiteEntry` connects the authenticated root to main0. There are
no GenericEdges. All custom anchors have module `server`; Root is builtin.
Business UUIDs are deterministic fixture attributes; physical native UUIDs
are freshly allocated by the normal importer. `expected.json` is setup-side
comparison data and is not imported or read by the application.

## Evidence boundary

`test_fixture.py` supplies pure Python structural, termination, DFS/FIFO output,
ordering, header-projection, and malformed-fixture checks. These do not replace
native database parity. Compiler catalog admission and measured performance
must be reported from actual later receipts. In particular,
`visit_dependencies` may already support cyclic traversal: this application's
success alone cannot attribute a speedup to an `output_tree` cycle repair.
Preserve the actual catalog route, SQLBlock count, edge-handler participation,
and any declined reasons. Do not rewrite the graph shape merely to force fusion.

The initial frozen `source-v1` compiler check is now recorded in
`checks/receipt.json` and `checks/compile-v1/`: compilation succeeds, but both
business walkers have **zero SQLBlocks and zero SQLRegions**. The actual visit
certificate callback declines the collector with `Ambiguous visit dependency
dispatch`: the current grammar recognizes node handlers, while this port has
two real edge handlers. Both graph-query AST sites also have `edges_only=true`,
which the visit and finite grammars reject. The wrapper separately declines
`Unproved visit expression: Call`. No supported business fusion or cycle-fix
benefit is established. Four pure tests pass; native database parity and timing
remain the parent experiment driver's responsibility.

## Current suitability: accepted (2026-12-14)

The user explicitly classified this declared lineage subset as suitable for
VisitWeave. The earlier zero-block check above remains historical evidence.
With the passive typed-edge visit compiler repair, the unchanged collector now
has one SQLBlock template and zero SQLRegions. Edge callbacks still execute
natively; this is deterministic fusion, not a conditional-prediction result.

The clarity1 larger short test accepted all 12 cells / 198 business HTTP
requests, including output and physical-state checks. Main evaluation uses
three fresh processes per mode, one cold + two warmup + three measured
three-request workflows. Off / Base-with-wait / Adaptive-with-wait means are
719.020 / 217.970 / 218.347 ms per workflow. SQL statements are 611 / 65 / 65;
protocol Ready cycles are 611 / 45 / 45. The isolated request regresses from
8.891 ms to 15.331 / 15.312 ms; it remains included.

Registration: `../../benchmark_candidates.json`. Compact actual evidence:
`checks/edge-visit-v1/`; full report and reproduction sources are preserved in
the runtime repository at `benchmarks/ttg-sql/atlas-edge-visit-20261214/`.
Only the existing declared subset is accepted, not the entire upstream service.
No fixture, business source, or oracle was changed to obtain fusion.
