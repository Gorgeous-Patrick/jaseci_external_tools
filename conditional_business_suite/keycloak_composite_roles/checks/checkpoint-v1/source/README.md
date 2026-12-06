# Keycloak composite-role containment

Pinned contract: ../../conditional_app_candidates/workloads/keycloak_composite_roles/contract.json.
Keycloak26 commit 632f214aa2d668e8b59920c3dfcc449da68254a4,
RoleAdapter.hasRole/isComposite/getCompositesStream and
KeycloakModelUtils.searchFor. This ports containment, not login or role mutation.

The equality shortcut performs no graph read. search checks visited, records
the role, and obtains its actual Composite relation. Empty relations stop;
direct membership is tested before any recursive branch. Each anyMatch branch
checks its actual child relation before recursion. Leaves therefore do not
enter recursive visited state. Shared nodes and cycles retain this order.
There is NO stored isComposite boolean, transitive closure or answer.

The returned relation is reused for isComposite and the following stream, as an
ORM collection can be; no extra SQL wait is inserted. The child guard followed
by search can repeat a native query key and use normal caching. The port declares
ordinal order; upstream HashSet order is unspecified. Reachability equivalence
is claimed, not Java probe-count equality. visited/composite_checks are extra
diagnostic output common to all modes.

| scale | graph roles + outside target | Composite edges | total edges |
|---|---:|---:|---:|
| small | 32 | 32 | 33 |
| moderate | 256 | 256 | 257 |
| larger | 1024 | 1024 | 1025 |

Each fixture includes a shared diamond and cycle. Four operations retain direct
equality, early direct child, nested descendant and an absent outside target.
UUIDs belong to native setup; logical keys and fixture/seed are policy-independent.

Import conditional_business_suite.keycloak_composite_roles.prepare.
adapter(app="keycloak_composite_roles",scale="moderate",seed=42) exposes
prepare_case(app,scale,seed,directory), setup(client),
compare(client,operation,envelope,context=None), verify(client,context,phase).
target_key role:0 binds through setup mapping; target_role requests containment.
The harness owns DB/auth/runtime/modes and timing.

The oracle uses explicit DFS frames for diagnostic ordering and a separate BFS
for the boolean. Pure tests: PYTHONPATH=jaseci_external_tools python3 -B -m unittest
conditional_business_suite.keycloak_composite_roles.test_suite -v.
The copied setup helper checks physical node/edge direction/owner state.
Compiler/native evidence and unsupported richer recursion are separate; the
business algorithm is not rewritten to suit the compiler.
