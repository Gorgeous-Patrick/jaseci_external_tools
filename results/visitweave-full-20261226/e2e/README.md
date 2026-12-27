# VisitWeave 大库完整实验 · 2026-12-26

## 第一批交付 · 已验收的端到端延迟

21 个 workload 共用 19 份 5–10 GB 的数据库镜像。两个读写变体各自与母应用共用一份数据库。应用和 PostgreSQL 分机直连，关闭 prepared statements 和按 origin 扩大的查询缓存，保留原生缓存，VW 开启等待点。沿用 post4、Atlas 修复及容量 16384。所有 Jac 模式使用同版行校验与键准备代码，只有 Base 在可证明仅覆盖一个 Access 的检查点走原生读取。逻辑分组与后台任务计数分开。

84 个预检进程不纳入统计。252 个正式独立进程，每进程依次执行 1 次冷启动、2 次预热和 8 次评估。按完整 workflow 汇总 HTTP 耗时，评估阶段先求进程均值，再对 3 个进程等权平均。响应后的 drain 单列。下表单位为 ms/workflow。

| Workload | Off | Base | Adaptive | Assume One |
|---|---:|---:|---:|---:|
| jdrive | 247.08 | 114.15 | 114.27 | 112.02 |
| daytrader | 139.26 | 84.13 | 80.65 | 83.77 |
| watershed_reaches | 2831.55 | 1312.41 | 1299.68 | 1298.26 |
| assembly_bom | 1452.47 | 703.42 | 692.62 | 686.04 |
| escalation_org | 437.34 | 290.27 | 289.64 | 288.57 |
| curriculum_modules | 2087.59 | 1510.24 | 1511.51 | 1504.63 |
| clinical_rounds | 632.62 | 474.04 | 452.39 | 455.50 |
| supply_provenance | 1872.53 | 899.18 | 899.25 | 896.01 |
| network_faults | 863.18 | 414.39 | 414.00 | 416.75 |
| legal_evidence | 1293.10 | 595.18 | 579.41 | 577.62 |
| energy_distribution | 2353.97 | 1335.82 | 1333.01 | 1330.88 |
| incident_causality | 770.28 | 362.44 | 362.46 | 364.34 |
| openmrs_concept_set | 1943.77 | 2284.47 | 1014.15 | 1023.95 |
| keycloak_attribute_inheritance | 1753.04 | 1826.51 | 1016.76 | 1025.61 |
| erpnext_cost_rollup | 1316.38 | 667.07 | 657.90 | 655.59 |
| openfga_check | 3131.23 | 3128.94 | 1716.60 | 1354.13 |
| atlas_lineage | 323.64 | 214.44 | 213.91 | 210.34 |
| jdrive_rw | 345.78 | 163.24 | 157.36 | 157.79 |
| openfga_rw | 1912.24 | 2007.06 | 983.34 | 763.98 |
| typo3_menu | 503.49 | 522.75 | 370.92 | 550.49 |
| contao_navigation | 702.35 | 713.85 | 553.15 | 691.43 |

[组均值及范围](results/e2e.csv) · [正式进程](results/e2e-process.csv) · [逐请求](results/operations.csv) · [运行配置](e2e-config.json) · [归档摘要](e2e-receipts.csv) · [规模](workloads.csv)

归档表的 entry、resume、after 为 Base 跳过的钩子次数，finite 是子集。它们不能代替动态 SQLBlock 或 SQLRegion 计数。E2E 中的协议计数用于核验；Client Protocol Time 及分类交换数须使用独立测量。

本目录按新轮次逐批交付。主实验中的计数、预测、利用率、协议专项、外部对照及补充实验待交付。此前各批数据未混入本轮。
