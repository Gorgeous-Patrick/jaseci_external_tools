# Odoo phantom BOM: optimized read-only Jac port

Pinned Odoo18.0 commit `33254ef596a7a05235c1bc287f840663c2220120`.
`UPSTREAM.json` binds `preload_phantom_boms`, `explode`, `_skip_bom_line`;
additional exact predicate is `_skip_for_no_variant` in the SAME pinned file.
Upstream LICENSE/COPYRIGHT are retained.

**The existing optimization is preserved.** Root lines are loaded together;
component products are loaded with a vector-origin graph Access. Each BFS
frontier uses ONE `eligible -> HasBOM` graph Access, then batched lines and
component products. Positive AND absent-BOM cache entries are shared across
the entire explosion. The DFS list-prefix expansion uses only these caches;
there is no per-line BOM database lookup. Diagnostic frontier keys are sorted
within each batch, without claiming ORM SQL row-order equivalence.

Read scope: one active product-specific phantom BOM per component product,
same company/picking context, no template fallback/ambiguous BOM precedence,
no inherited model overrides. The explicitly selected root BOM may be normal
and support two root product variants. Normal/inactive component BOMs are
negative-cached rather than expanded. Service products are excluded from BOM
lookup, as in upstream `_bom_find`. Valid BOM graphs are acyclic.

Variant predicates use actual line attribute tokens and current parent product
values, not a precomputed skip flag. Always/dynamic attributes are a supported
single-value-per-attribute subset; `no_variant` requires an actual matching
never-attribute value if present on a line. This preserves the pinned
`_skip_for_no_variant` behavior in this domain, including absent values.

Quantities/UOM: positive binary-exact fixture quantities and compatible unit
categories. `uom_reference_units` means base units per one local unit (inverse
of Odoo's factor convention); conversion is ratio-of-units, no rounding for
phantom conversion, UP rounding for leaves. This is not a claim about every
floating-point epsilon corner or other UOM categories. The independent oracle
uses Fraction arithmetic; Jac uses exact-in-domain binary float arithmetic.

BOM/line order is sequence then ID. Repeated leaves retain path occurrences;
normalization reports the actual parent product/line context and quantities.
`preload_batches` and `bom_query_batches` are logical graph-Access batches,
NOT SQL statement, send/Ready or TCP counts. Native instrumentation owns those
later measurements. There is no manufactured N+1 baseline.

`moderate`3 levels, `larger`5 with shared leaves and inactive/normal/service
controls. Three operations: red, blue, red+`finish:matte`; quantity2.
Fixtures are constructed loads, not Odoo production databases or official scale.

API matches the OFBiz sibling: `prepare_case(case_id,scale,seed,directory)`;
`adapter(case_id='odoo_phantom_bom',scale='moderate',seed=42)` with
`.operations/.setup/.compare/.verify`. Caller owns auth, modes, local Jac,
remote PG and all timing. Existing full physical/owner/topology verification
is reused; setup and inspection stay outside business measurement.

No suitability classification or native/performance claim precedes actual checks.
