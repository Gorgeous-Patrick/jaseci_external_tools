# Deep visit suite v1

Ten NEW read-only Jac analytics apps. No existing `app_suite` or runtime files are edited. Every app performs native visit → typed handler → visit, typed edge traversal, admission filtering and domain-specific reductions. They are benchmark apps, not claims of complete production products.

## Generic runner interface

Add `jaseci_external_tools` to Python's module path (no Jac import):

```python
from deep_visit_suite import catalog, adapter
a = adapter(app, scale, seed=42)
prepared = a.prepare_case(app, scale, 42, empty_owned_directory)
# runner: apply prepared["environment"], select frozen runtime/config and authenticate
ctx = a.setup(client)
a.verify(client, ctx, "before")
# runner: ANALYZE, stop local server, restart ONLY owned remote PG, restart local server
for operation in a.operations:
    envelope = client.walker(operation["walker"], operation["body"])
    evidence = a.compare(client, operation, envelope)  # outside measurement
a.verify(client, ctx, "after")
# runner can restart server and verify unchanged state/IDs again outside clock
```

`client.token` is the authenticated primary actor. `client.walker(name, body, target=None)` returns the unchanged parsed wire envelope. `client.one_report(envelope)` requires exactly one report, unwrapping `data` if present. The runner owns HTTP, timing, trace instrumentation, remote DB, config, runtime identity and failure preservation.

`prepare_case` requires an empty owned directory and returns `source_dir`, `fixture`, `fixture_metadata`, `operations`, `environment` and `source_sha256`. It copies `server.jac` + `native_seed.py` and writes `dataset/fixture.json` + `expected.json`; it does not import Jac or initialize a database. It deliberately does not emit `jac.toml` or choose a policy.

Setup uses `SuiteRoot`, then `SuiteImport({roots:{"user:0":actual_root}})` to bind exactly one authenticated actor. It returns logical-key → native-UID mapping. Setup is performed once in a fresh dedicated database; it is not idempotent and must never be counted as a business operation.

Each app has exactly three read business operations: its named reader with `threshold` 10, 25 and 50. The threshold affects a domain count reduction; edge admission predicates remain in the real Jac graph access. Reports contain domain metrics, complete FIFO `trace` (logical key, actual handler name, level), `visited` and `max_depth`. They contain no generated UUIDs, so exact equality requires no numeric tolerance or UUID substitution.

`SuiteInspect(mapping)` reads every actual node/type/field and actual stored typed edges. Bound `verify` enforces exact state/topology before/after/restart. It does not repair or overwrite native data. No post-restart pre-business inspection is permitted by the measurement contract because it would rewarm graph data.

Inspection v2 also reads all physical non-Root node IDs/types/owners and every stored edge's source, target, type, undirected flag and owner. It requires exactly the mapped fixture nodes, directed actor-owned domain edges, and one directed actor-owned GenericEdge from the authenticated Root to the fixture entry. Unmapped domain nodes/edge endpoints, extra root attachments, foreign owners and changed direction flags fail. Runtime/auth Root anchors are listed separately and the authenticated actor Root must be present; other Root anchor inventory is not claimed to be application data.

## Fixture and depth semantics

`moderate` / `larger` are deterministic proposed sizes; final timing release follows native correctness/capacity preflight. Every initial graph is a directed rooted ordered tree. Type recurrence (e.g. Batch → Process → Input → Batch) uses distinct node instances and is not an instance cycle. There are no parallel edges/shared targets; the validator rejects them rather than pretending duplicate/cycle behavior was measured. Repeated business values do not collapse distinct logical nodes. Native cycle/duplicate semantics outside these fixed fixtures are not claimed.

Homogeneous recursion includes Reach, Part, Team, Module, Ward and Task handlers. Heterogeneous chains differ in topology and reductions: manufacturing provenance, inter-site fault routes, cited legal cases and cascaded energy feeders. Supply/Legal/Energy branch at different phases; Network has a deep route plus side racks; Clinical combines nested wards and patient/test fan-out.

Stored `level` is not accepted alone as depth proof. `oracle.walk` derives every path from fixture edges, applying independent domain transition/predicate rules. `depth_evidence(fixture, actual_report)` first checks the entire native FIFO key/handler trace, then supplies a deepest real graph path and handler chain. Until that native result is supplied, all depth metadata is explicitly **fixture/oracle expectation**, not actual activation evidence.

Every size includes pruned branches with retained stored descendants and terminal empty branches; exact outputs exclude filtered descendants. The pure checks also exercise empty root admission and repeated-value control cases. Native execution of those controls is not claimed by the DB-free tests. No app/size is dropped for zero TTG activation or slowdown.

`oracle.py` contains independent Python transition and reduction definitions; it does not import Jac, generated source, compiler certificates, SQL or TTG plans. `write_apps.py` is an excluded offline materializer; measured app source is the resulting explicit `apps/<app>/server.jac`.
