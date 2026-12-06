# OFBiz manufacturing BOM: read-only Jac port

Pinned upstream: Apache OFBiz `60ca334481a9a83f94ec9b58eb81b9bae6719068`.
`UPSTREAM.json` binds the original `BOMNode.loadChildren`, `isWarehouseManaged`
and configurator boundary. Upstream license and notice are retained.

This is a faithful **nonvirtual, no substitution/configurator/custom estimate
service** subset. It constructs the manufacturing explosion and normalized
preorder breakdown only; it does not create production runs or modify stock.
Products, ProductAssoc and ProductFacility remain separate persistent graph
records. No fixture stores the eventual warehouse decision or descendant list.

- Association reads filter `MANUF_COMPONENT`, inclusive from-date and exclusive
  through-date, then order by sequence and component product ID. Date values
  are deterministic integer ticks; absent bounds map to +/-1000000. Only the
  declared99/100/101 requests are used; this is not timezone/Timestamp testing.
- Each child is emitted even when warehouse-managed. WIP never stops for
  facilities. Ordinary products stop if ANY facility has BOTH numeric target
  fields present; **0.0 counts as present**. This is not quantity-on-hand.
- A request-local facility cache preserves the upstream cached related lookup.
  Child Product and association reads remain genuine graph Access operations.
- Explicit DFS frames preserve immediate recursive order. Shared products keep
  separate path occurrences and multiplied quantities; no global DISTINCT.
- Quantity/scrap fixtures use binary-exact values. Scrap strictly between
  -100 and100 becomes1+p/100; endpoints/outside/missing values fall back to1.
  This does not claim arbitrary Decimal precision or service equivalence.

`moderate` uses3 levels, `larger`5, branching3 plus shared/boundary controls.
These are constructed stress fixtures, not production data or official scales.
The three operations are `OfbizExplode` at99/100/101, quantity2.

API: module `prepare_case(case_id,scale,seed,directory)` and
`adapter(case_id='ofbiz_manufacturing_bom',scale='moderate',seed=42)`.
The adapter supplies `.operations`, `.setup(client)`,
`.compare(client,operation,envelope,context=None)` and
`.verify(client,context,phase)`. JWT/context remain caller-private.
Preparation only writes a NEW empty case directory. It sets `TTG_DATASET`,
never policy/runtime/config/DB. SuiteRoot/Import/Inspect are excluded setup.
The copied accepted native inspector checks ALL physical nodes, ownership,
directed edges and exactly one actor-root link; independent Python record
oracles check report order/quantities/types before and after each workflow.

No compiler suitability, native correctness or speedup is asserted here.
Checks and immutable source bindings are delivered separately by the owner.
