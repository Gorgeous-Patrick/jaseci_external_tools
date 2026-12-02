# Ten new deep-visit Jac apps — source handoff, 2026-12-02

Study objective/ownership: [ttg-deep-remote-20261202.md](ttg-deep-remote-20261202.md). Jac remains **local**, PostgreSQL is owned remotely by t3 on clarity1. This owner created apps/fixtures/reference/depth validation only; no runtime changes, existing app-suite edits, agents or database jobs.

Immutable checkpoint: [manifest](measurements/ttg-deep-apps-20261202/checkpoint-v1/manifest.json), SHA `9ce8482913383de858da02c60ee1dc175d592196153f24ee4f5b4bf597b83f6f`. [Catalog and twenty fixture identities](measurements/ttg-deep-apps-20261202/checkpoint-v1/catalog.json), SHA `57820ffbcc865c5cec2ccecd41837a7511dd4de001535b38a11098c5ab748f28`. Source and expected-output copies are below the same checkpoint. **Native acceptance is pending**; these counts/depths are fixture/oracle expectations, not runtime activation results.

| Fixed app | Structural/business distinction | Initial nodes moderate / larger | Expected visited depth moderate / larger |
| --- | --- | ---: | ---: |
| watershed_reaches | Binary homogeneous Reach recursion; open tributary flow and high-flow reduction | 127 / 1023 | 7 / 10 |
| assembly_bom | Ternary recursive Part hierarchy, terminal Material consumption; overhead and mass separated | 94 / 850 | 5 / 7 |
| escalation_org | Deep delegated Team spine, closed side teams and employed Staff; budget versus payroll | 76 / 224 | 17 / 49 |
| curriculum_modules | Binary Module recursion with Lesson/Exercise fan-out; hours, minutes, points | 279 / 1143 | 7 / 9 |
| clinical_rounds | Nested Ward spine plus Room/Patient/Test fan-out; capacities, acuity and test readings | 127 / 337 | 10 / 20 |
| supply_provenance | Branching Batch → Process → Input → Batch plus Certificate; units, energy, volume, certification | 92 / 764 | 14 / 23 |
| network_faults | Long Site → Rack → Device → Link → Site route with side racks/devices; power, risk, latency | 88 / 264 | 32 / 96 |
| legal_evidence | Cited Case → Hearing → Exhibit → Citation → Case branching; hearing time and evidence reductions | 90 / 762 | 16 / 28 |
| energy_distribution | Substation → Feeder → Substation branching plus Meter leaves; capacity, loss, demand | 217 / 889 | 11 / 15 |
| incident_causality | Task homogeneous spine/subtasks plus Checkpoint corrective tasks and Event leaves | 59 / 183 | 14 / 36 |

Homogeneous recursive handlers genuinely include Reach, Part, Team, Module, Ward and Task. Heterogeneous type recurrence connects distinct instances: every fixed instance graph is an ordered rooted tree, not a graph cycle. Several small but deep cases intentionally distinguish depth from total node count. No renamed JDrive source was used. These are read-only analytical benchmark apps rather than full CRUD/UI products.

Every scale includes stored pruned subtrees and terminal empty branches. Repeated domain values remain separate keyed nodes. No shared-target/parallel-edge/cycle behavior is claimed; fixture validation rejects those shapes under this fixed contract. Empty-root admission is checked by pure controls; native control results must be labelled separately if later executed.

Sources: `jaseci_external_tools/deep_visit_suite/apps/<app>/server.jac`; package API in `prepare.py`, domain graph builders in `fixtures.py`, independent oracle in `oracle.py`, excluded import/inspection helper in `native_seed.py`. [Full interface contract](../jaseci_external_tools/deep_visit_suite/CONTRACT.md). Offline `reproduction/ttg-deep-apps-20261202/write_apps.py` writes explicit app sources before compilation; the oracle never imports the generator, SQL or TTG certificates.

T3's agreed interface is `from deep_visit_suite import adapter; a = adapter(app, scale, 42)`. `a.prepare_case(app, scale, 42, empty_directory)` returns source directory, fixture metadata, operations and environment. The runner authenticates the sole primary actor, then `a.setup(client)` calls SuiteRoot and SuiteImport. Three business reads use the app-specific walker with thresholds 10, 25, 50. `a.reference(op)` gives exact expected output; `a.compare(client, op, wire_envelope)` checks every FIFO key/handler/level and returns a deepest actual graph-path witness. `a.verify(client, context, phase)` compares all actual fields and typed edges before/after/restart, outside timing. Config, runtime/cache, remote lifecycle, measurement and failure preservation belong to t3.

Stored levels are not standalone depth evidence: the oracle independently traverses fixture edges/predicates, reconstructs the root-to-deepest path and requires the **entire actual native FIFO trace** to agree. Every generated report includes the real handler's name and logical key. All three business responses are exact comparisons, with no tolerance, UUID collision or set-order relaxation.

Checks completed: seven DB/runtime-free tests pass (twenty deterministic fixtures, exact hand-built domain reductions, empty/pruned controls, repeated values, rejection of truncated/reordered depth traces and full-state verification). Ten prepared Jac sources pass the real FT compiler against immutable CLEAN manifest `d4ca7e4396a384ed1847318ecc7ac7321058c3ab09e4fe366e6470312e7665ba`, using t3's approved existing compiler/runtime caches. Initial failed source-check logs are preserved: only keyword escapes for `flow`, `test`, `case` were required. The second check uses prepared copies with the actual helper present. Remaining generic/graph-filter type warnings are recorded, not hidden. No runtime/compiler features were changed to obtain a pass.

The catalog is fixed independently of timing. Proposed moderate/larger fixture identities are copied now; final size/timing release follows native correctness and capacity preflight. All app/scale/policy outcomes, including unsupported cases, zero TTG activation, failures and regressions, remain in inventory. T3/t4/main received the immutable handoff. No owner compilation or other job remains running.

## Narrow inspection correction v2

Reviewer D1 correctly found that v1 inspection filtered both edge endpoints through the domain mapping and omitted direction flags, so it did not check the actor-Root attachment. V1 is preserved. The authoritative next native source handoff is [checkpoint v2](measurements/ttg-deep-apps-20261202/checkpoint-v2/manifest.json), SHA `88ee36143915a3566fb1e54e0b020b72890dbfda44fa86159e55c6353a4d56cd`.

V2 reads all physical non-Root node IDs/types/owners and every stored edge's endpoints, type, `undirected` and `root_id`. It requires exactly the mapped fixture nodes owned by the primary actor, all expected directed actor-owned domain edges and exactly one directed actor-owned GenericEdge from that actor Root to the fixture entry. Extra/unmapped nodes or endpoints, extra/missing root links, changed direction or foreign ownership fail. Auth/runtime Root rows are listed separately; the actor Root must exist, and unrelated Root-anchor inventory is not claimed as domain state.

Eight pure tests pass, including actual inspection-helper execution against a fake store and verifier negatives for each gap. All ten Jac business sources, fixture bodies and independent oracle are unchanged; the ten real compiler checks carry. Only the Python inspection/verification helper, focused tests and contract changed. T3 was notified before its native smoke to copy v2 helpers. Native evidence remains pending; no runtime features or DB jobs were added.
