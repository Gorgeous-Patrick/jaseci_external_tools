# Manuscript suggestions

## Workload selection and migration methodology

We selected read paths in which objects returned by one lookup determine subsequent data accesses. We traced eight open-source operations to their service and storage interfaces and implemented restricted projections in Jac. Our suite contains application-derived kernels and application-inspired variants. The ports retain selected business decisions, such as stopping at an inherited attribute or expanding a concept set only once. We represent entities and relationships as graph objects in PostgreSQL. This mapping can turn a foreign key already present in a row into a separate relationship lookup. We generate deterministic fixtures, scale database volume with additional instances, and validate outputs against workload-specific reference implementations. We measure grouped reads, protocol completions, and execution time separately. Comparisons across Jac configurations use the same application code and inputs.

## Compact migration table

| Origin | Evaluated kernel | Main qualification |
|---|---|---|
| DayTrader | Portfolio valuation | Direct-style lookup, 100 holdings over 50 quotes |
| OpenMRS | Ordered set expansion | Member-to-concept lookup replaces a stored key |
| Keycloak | Custom attribute inheritance | Fixed group order and long chains, different caches |
| ERPNext | Unit operating cost rollup | Staged aggregation, zero quantities outside document validation |
| OpenFGA | Permission check | Serial fixed-model search, separate tuple targets |
| Atlas | Output lineage | Productive processes, graph backend replaced |
| TYPO3 | Hierarchical menu | Explicit ancestor reads, partial active-state semantics |
| Contao | Restricted navigation | Local permissions, explicit descendant probe |

## Limitations and threats to validity

These measurements characterize the migrated implementations. The original systems may batch or cache reads, return target identifiers with relationship records, or explore alternatives concurrently. Replacing these mechanisms can change both the number and the ordering of dependent requests. The JavaScript and Jac versions can share such changes even when they agree on outputs. Fixed request sequences and synthetic graphs also constrain branch frequencies and the value of prefetching. Our experiments establish performance on these fixtures. Estimating speedups for upstream deployments would require validation against their actual execution plans, configurations, and request distributions.

## Naming

Use **eight workloads based on open-source operations** as the collective label. Use **application-derived kernels** for the restricted portfolio, concept, attribute, lineage, and ordinary menu reads. Until the documented gaps are addressed, describe ERPNext as a **unit-cost arithmetic kernel with synthetic boundary inputs**, OpenFGA as an **application-inspired serial authorization search**, and Contao as a **local-permission navigation variant**. Reserve **real-world** for the provenance of the original operations. Name comparison arms **Jac Off**, **VisitWeave Base**, **VisitWeave Adaptive**, **Assume One**, **Sequelize**, and **Reformulator on the JavaScript port**. Identify the timing metric as client protocol time and the counting unit as a PostgreSQL ReadyForQuery completion.
