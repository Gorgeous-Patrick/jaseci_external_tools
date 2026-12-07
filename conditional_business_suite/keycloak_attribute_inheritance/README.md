# Keycloak attribute inheritance

**适合性更新（2026-12-07）：适合 TTG。** 用户已确认将本读取路径纳入适合应用；已完成 Off/Base/Adaptive、每模式三进程的原版移植验证。已测规模：moderate；实际目录 3 SQLBlock / 1 SQLRegion。此标记限于该读取路径及已测 fixture，不代表整个上游系统或所有模式均提速；Base 变慢结果保留。Keycloak composite roles 不因本标记自动升级。

Pinned contract: ../../conditional_app_candidates/workloads/keycloak_attribute_inheritance/contract.json.
Keycloak26 commit 632f214aa2d668e8b59920c3dfcc449da68254a4,
KeycloakModelUtils.resolveAttribute and GroupAdapter. This ports the read
resolver, not login, token issuance or writes.

Attributes are separate nodes, read by an actual named HasAttribute Access.
Nonaggregation returns the user's local LIST immediately, including duplicate
values. Otherwise groups are searched in declared port_order; the first nonempty
group result stops a nonaggregating lookup. Aggregation unions all groups and
ancestors. Group results use set semantics with sorted JSON encoding. Shared
ancestors are revisited across groups, as in the source resolver.

Group.parent_key is the actual nullable parent foreign key. Validation proves
edge/FK agreement. ParentGroup is read only if values are empty or aggregation
is requested AND the FK is nonnull; a root has no fake parent lookup.
No continue flag or inherited answer is stored. Cyclic parent fixtures are
rejected: the upstream entrypoint assumes an acyclic hierarchy.

Upstream group order is unspecified. Ascending port_order declares one stream;
results/probe counts are not claimed identical to every Java iteration.
Attribute position declares a reproducible user LIST order. Extra group_entries,
parent_reads and user_attribute_rows reports are common diagnostic work.

| scale | groups/user | private chain depth | Group nodes | total nodes | edges |
|---|---:|---:|---:|---:|---:|
| small | 2 | 4 | 9 | 23 | 24 |
| moderate | 4 | 16 | 65 | 83 | 86 |
| larger | 8 | 48 | 385 | 411 | 418 |

Long/deep cases are constructed stress fixtures, not typical deployments.
Five operations: local, near (first parent), distant, absent, aggregate. First four resolve
with aggregate=false; the final operation resolves shared with true.
Hit positions and all inputs are fixed before timing.

Import conditional_business_suite.keycloak_attribute_inheritance.prepare.
adapter(app="keycloak_attribute_inheritance",scale="moderate",seed=42);
prepare_case(app,scale,seed,directory), setup(client),
compare(client,operation,envelope,context=None), verify(client,context,phase)
match the existing suite. target_key user:0 binds through setup mapping.
The harness owns runtime/modes/DB/authentication and execution.

The independent oracle scans flat rows and iterative parent chains. Native
full-state checks cover domain nodes, edge direction and ownership. Pure tests:
PYTHONPATH=jaseci_external_tools python3 -B -m unittest
conditional_business_suite.keycloak_attribute_inheritance.test_suite -v.
Pure oracle evidence is separate from compiler/native acceptance; no suitability
or performance claim follows from this port.
