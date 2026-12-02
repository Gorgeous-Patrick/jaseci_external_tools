# FlowAudit admission failure — bounded source / retained-plan explanation

Scope: **watershed_reaches / larger / Conservative / measured repeat 0**, plus
the frozen compiler/runtime source. This does not assign the same exact cause to
all ten apps or isolate milliseconds of CPU/network cost. Benchmark unchanged.
No imports, compilation, tests, DB, raw SQL/event scan or new experiment ran.

## Concrete conclusion

The retained **actual measured-case** compiled artifact contains only a useful
Root-entry background demand. `reach` has no demands, no resumed region, no
recursive certificate and no Visit-site fallback. Thus all 783 native Reach
activations retain native graph reads; the three HTTP requests each enqueue
only the root path. This is a compiler/admission capability gap, not an observed
failure of worker SQL or evidence that the typed Feeds relation itself cannot
be queried by SQL.

The actual artifact is
`Eremote/primary-v5/watershed_reaches-larger/watershed_reaches-larger-conservative-measured-0/.jac/cache/8da416284d41e7af/server.509a1e99.cpython-314.jir`.
A single `strings` read of this retained 34,018-byte artifact saved the embedded
FlowAudit plan in `serialized-plan-readable.txt`. It is a readable string
excerpt, not an imported/unpickled/compiled object or a purported standalone JSON
file (the binary container may leave trailing string-marker text).

Actual excerpt, abbreviated without changing values:

```text
access_plan.abilities.reach:
  trigger: Reach
  demands: []
  rejections: [{line:19,
    reason:"Unresolved receiver/method: self . trace . append",calls:[]}]
  resumed_regions: []
background_sql.programs:
  start:-1: Root -> Reach, open==True, finite SQL templates
  reach:-1: {trigger:"Reach",demands:[]}
  finish:-1: {trigger:"Root",demands:[]}
sql_templates: {sites:[],batch:{},linear:{},native:{}}
interability_regions.regions: {}
points: []
events[15]: {kind:"barrier",ability:"reach",line:23,
             targets:["Reach"],hop_chain:[]}
```

## Why each existing admission route fails

1. **Recursive output-tree certificate:**
   `runtime/ttg_dependencies.jac:1182–1217` passes the **whole walker arch** to
   `compile_effect_certificate`. `runtime/ttg_output_tree.py:65–68` returns None
   unless the arch has exactly one entry ability. This walker has Root `start`
   and Reach `reach`, so it fails that check immediately. `tree_proofs=0` is
   therefore absence of a compiled tree offer, not evidence that runtime tree
   row/effect validation was attempted and failed.

2. **Ordinary Access prefix / resumed regions:**
   Jac source line19 is `self.trace.append(...)`. The frozen AccessCompiler
   cannot resolve that list method as an admitted declared callee
   (`ttg_access_plan.py:251–270`), matching the plan's exact recorded rejection.
   Its prefix stops there (`:310–365`). Suffix analysis only retains demands
   with `scheduling == 'ordinary_access'` (`:427–429`), so the later Visit does
   not become a resumed Access region. The artifact confirms none exists.

3. **Separate bounded linear recurrence:**
   `_background_chain` (`ttg_access_plan.py:747–805`) admits scalar assignments,
   selected branches/report/disengage and one Visit, not the trace-append
   expression statement. It returns None on that effect. Independently, its
   final shape test (`:795–797`) rejects hop predicates; `open==True` is such a
   predicate. These are restrictions of this linear certificate, not a claim
   that every SQL path compiler rejects Boolean node predicates.

4. **Native Visit-site fallback:**
   The frozen dependency graph builder (`ttg_dependencies.jac:739–749`) marks
   any Visit trailer containing `FilterCompr.compares` unsafe, emitting a
   **barrier**, not a Visit. The actual `reach` line23 event is exactly barrier
   event15 with empty hop_chain. `compile_background_sql`
   (`ttg_access_plan.py:824–828`) searches for a matching `e.kind == 'visit'`;
   therefore it never creates a `reach:visit:*` fallback. `points=[]` and the
   absence of such programs in the retained artifact close this link.

5. **Actual owner admission:**
   `BackgroundSQLRun.enqueue` (`ttg_access_plan.py:1434–1448`) selects the entry
   program and available tree certificate; an empty program with no tree
   increments `native_declines` and returns. The actual artifact's
   `reach:-1.demands=[]` / empty tree regions match **783 declines per HTTP**,
   one per visited Reach. This attribution is now backed by the actual compiled
   plan, rather than inferred solely from the counter. Root `start:-1` remains
   eligible because ordinary AccessCompiler can build its finite typed/filter
   query without a Visit graph event; hence the asymmetry.

## Measured evidence and limits

Saved counter witness `Eremote/deep10-preliminary-v1/representative-counter-witness.json`:
foreground ordinary paths **2352** and payload reads **1281** remain unchanged
versus Off across the three-request workflow. Conservative adds three foreground
snapshot exports, three background path reads, three background payload reads
and setup/cleanup. Each HTTP records enqueued1/completed1/published_path1,
native_declines783, tree_proofs0, tree_declines0, worker_errors0. Main separately
checked all three saved submitting-region events: they identify `FlowAudit`,
`start`, `-1`, not `reach`.

The source / actual-plan evidence establishes why the deep recursive work is not
being prefetched and why the measured work includes extra setup without fewer
foreground path/payload calls in this witness. It does **not** prove a pure RTT,
CPU cause, cache timeliness cause, or all-ten exact mechanism. No app/runtime
change or favorable-case replacement is proposed inside the frozen benchmark.

Paths above prefixed `Eremote` resolve to
`project-notes/measurements/ttg-deep-remote-20261202`; runtime source resolves to
`reproduction/ttg-recipe-no-setup-20261202/runtime-before-overlay/jac/jaclang`.
Hashes are retained in the adjacent manifest. Source-only diagnosis now stopped.
