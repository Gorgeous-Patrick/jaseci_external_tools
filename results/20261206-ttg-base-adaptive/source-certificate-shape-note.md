# Conditional traversal ports versus the current SQLRegion certificate

**Scope.** This is a source-only explanation of catalog eligibility. It does not
change the frozen applications or runtime, and it does not interpret native
outcomes. The current compact catalogs report OpenMRS `0 SQLBlocks / 0 SQLRegions`,
Keycloak composite roles `0 / 0`, and Keycloak attribute inheritance `1 / 0`.
Those are emitted-catalog counts, not application-correctness results.

## What the certificate currently accepts

The SQLRegion path is deliberately narrower than “recursive graph traversal.”
`_background_chain` accepts exactly one Jac `VisitStmt` in the ability body;
the visit must be a fixed one-hop path from `here`, without predicates or queue
insertion. Its surrounding body is restricted to scalar/private state updates,
scalar branches, reports, and disengage. See
[`ttg_access_plan.py`](../../../jac-ttg/jac/jaclang/runtime/ttg_access_plan.py:836)
and the checks at lines 851–894. The catalog then emits a region only for a
main-ability program with one demand and `region_templates`; it models one
homogeneous self-transition whose SQL expands complete one-hop blocks and gates
only the next origin. See
[`ttg_sqlregion.py`](../../../jac-ttg/jac/jaclang/runtime/ttg_sqlregion.py:146).

None of these three ports expresses its traversal as that direct one-`visit`
shape. They use ordinary helper calls and graph-query expressions. The emitted
zero-region count therefore means no matching conditional-region certificate
was produced. It does **not** mean the business behavior is incorrect, that no
ordinary query can be compiled, or that a later implementation could never
support the behavior. The compact counts do not carry per-walker rejection
reasons, so this note does not assign an unobserved compiler rejection code.

## Source shapes

- **OpenMRS concept sets.** `ConceptSetRead` calls the ordinary recursive helper
  `expand`. Each expansion queries `Concept -> HasMember -> ConceptMember`,
  loops over membership rows, queries `ConceptMember -> MemberConcept ->
  Concept`, appends every occurrence, and recurses only when the returned
  child’s actual `is_set` field is true. A visited set prevents repeated
  expansion. This alternates two edge/query shapes around a membership node and
  places the recursive call inside a per-member data-dependent branch; it is
  not a single homogeneous one-hop VisitStmt. See
  [`server.jac`](../../../jaseci_external_tools/conditional_business_suite/openmrs_concept_set/app/server.jac:14).
- **Keycloak composite roles.** `HasRole` delegates to recursive `search`. It
  queries `Composite` for the current role, checks every direct child for the
  target before descending, then performs a second child loop and recurses only
  for children whose own `Composite` query is nonempty. The visited set and
  early return are part of the result semantics. Although the recursive edge
  is the same `Composite` relation, the helper has multiple query sites and
  nested, data-dependent checks rather than one direct VisitStmt transition.
  See [`server.jac`](../../../jaseci_external_tools/conditional_business_suite/keycloak_composite_roles/app/server.jac:11).
- **Keycloak attribute inheritance.** `AttributeRead` first queries local
  attributes and may return immediately. Otherwise it iterates group
  memberships; `group_values` queries attributes filtered by the requested
  name, and queries `ParentGroup` only when no value was found or aggregation
  is requested and the actual nullable parent key is present. The helper
  recurses up that parent relation; non-aggregate lookup can stop at the first
  group with a value, while aggregate lookup continues. This combines distinct
  `HasAttribute`, `MemberOf`, and `ParentGroup` relations with value-dependent
  branching and short-circuiting. Its one cataloged SQLBlock is compatible with
  a finite query artifact; it is not evidence of a recursive SQLRegion
  certificate. See
  [`server.jac`](../../../jaseci_external_tools/conditional_business_suite/keycloak_attribute_inheritance/app/server.jac:16).

## Evidence bindings

The port source hashes reviewed here are OpenMRS
`3096b1df31b62adf1290827a5d90292d53f5e6156109df3d23d01879a36ab810`, attributes
`39c330ec2294015dac851f614063085f70af757dcc4ac8d5df089848ef92f5c5`, and roles
`99d193c28ff5b8c7c7a01819ced85853becbd1f24a9ac6e56aeec913a9c762c2`. The
certificate source hashes are `ttg_access_plan.py`
`089b7a2048ea94c76e64ab0b6d815c28d310c7ff19639a182d3fc881540f45fb` and
`ttg_sqlregion.py`
`6fe65f92cd627ced64656ae91e3971bb05f9cdfb7621b70f5fdf47232977f199`.

Successful Jac source checks and the separate native correctness results do
not establish SQLRegion eligibility. Conversely, absence of a certificate is
not an application correctness failure or a measured performance conclusion.
