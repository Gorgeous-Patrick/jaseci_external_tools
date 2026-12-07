# OpenMRS concept-set expansion

**适合性更新（2026-12-07）：适合 TTG。** 用户已确认将本读取路径纳入适合应用；moderate/larger 已完成 Off/Base/Adaptive、每模式三进程的原版移植验证，目录为 1 SQLBlock / 1 SQLRegion。Adaptive 提速、Base 变慢均保留；不代表整个 OpenMRS 或任意规模均提速。

Pinned contract: ../../conditional_app_candidates/workloads/openmrs_concept_set/contract.json.
OpenMRS commit 9119330f2d6fe27c7ca4a2881f749093a26efdbc,
ConceptServiceImpl.getConceptsByConceptSet/explodeConceptSetHelper and
HibernateConceptDAO.getConceptSetsByConcept. Source/license files remain in the
pinned candidate library; these are constructed dictionaries, not patient data.

The business return is the ordered concepts occurrence list. Additional
expanded, member_rows and membership_lookups fields are diagnostic output,
not upstream return fields; their construction is common work in all modes.
Ordinary recursive calls preserve depth-first append-before-recursion order;
a FIFO visit would change the result. A native set tracks expanded IDs.
Shared/cyclic occurrences are still appended; retired concepts are not filtered.
ConceptMember nodes represent the DAO ConceptSet rows.

The declared exact-order subset has unique sort_weight per parent. The code
sorts only that weight, without an invented upstream tie-breaker. Validation
rejects tied-weight fixtures rather than claiming a deterministic Java result.

| scale | Concept nodes | membership rows | all nodes | edges |
|---|---:|---:|---:|---:|
| small | 22 | 23 | 45 | 47 |
| moderate | 190 | 191 | 381 | 383 |
| larger | 766 | 767 | 1533 | 1535 |

Each fixture has an empty set, retired members, a shared subset and a cycle.
Operations: expand_root/set:0, expand_shared/set:1, expand_leaf/leaf:0.
No expansion decision or closure is precomputed.

Import conditional_business_suite.openmrs_concept_set.prepare with
jaseci_external_tools on PYTHONPATH. adapter(app="openmrs_concept_set",
scale="moderate", seed=42) returns a bound adapter. prepare_case(app,scale,seed,
directory) returns source_dir/environment/fixture_metadata/operations;
setup(client), compare(client,operation,envelope,context=None), and
verify(client,context,phase) use the existing strict single-report client API.
The harness resolves target_key through setup's mapping and owns auth, DB,
runtime, configuration and timing.

The oracle uses an explicit event stack over fixture rows. Full-state checking
reuses the physical-node/edge/owner/direction checks through the copied
native_suite helper. Preparation does not import Jac. Pure test command:
PYTHONPATH=jaseci_external_tools python3 -B -m unittest
conditional_business_suite.openmrs_concept_set.test_suite -v.

Compiler/native acceptance and SQLBlock/SQLRegion coverage are separate evidence.
No compiler feature or business algorithm is changed to force admission.
