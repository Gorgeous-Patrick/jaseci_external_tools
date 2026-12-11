# 完整实验中文报告：性能、动态融合数量与模型诊断

主性能16个case、144个进程单元已完成；数据库在clarity1，本机运行Jac。模式为Off、TTG Base、TTG Adaptive。每模式3个新进程，各运行1 cold、2 warmup、3 evaluation完整工作流。主值先平均每进程3个evaluation工作流HTTP总时长，再对3进程等权平均。图中点是进程均值，不是置信区间。

本轮保留兼容的历史完成数据，未为同一配置重复取更好结果。Deep10、ERPNext、OpenFGA沿用已完成阶段；JDrive、DayTrader、OpenMRS、Keycloak使用新36单元。源码、fixture、编译产物与原始摘要兼容性审计另存；不声称所有数据在同一天或完全相同编译器源码下重新运行。

## 图1：HTTP端到端性能

[PDF](http-e2e.pdf) · [PNG](http-e2e.png) · [CSV](performance.csv)

| 应用 | Off ms | Base ms | Adaptive ms | Base相对Off | Adaptive相对Off |
|---|---:|---:|---:|---:|---:|
| deep/watershed_reaches/larger | 5794.26 | 1233.57 | 1185.48 | -78.71% | -79.54% |
| deep/assembly_bom/larger | 2834.44 | 655.47 | 677.18 | -76.87% | -76.11% |
| deep/escalation_org/larger | 878.09 | 298.05 | 281.48 | -66.06% | -67.94% |
| deep/curriculum_modules/larger | 3832.25 | 1365.87 | 1367.40 | -64.36% | -64.32% |
| deep/clinical_rounds/larger | 1186.99 | 462.09 | 449.32 | -61.07% | -62.15% |
| deep/supply_provenance/larger | 4036.03 | 869.22 | 824.50 | -78.46% | -79.57% |
| deep/network_faults/larger | 1898.51 | 457.73 | 428.95 | -75.89% | -77.41% |
| deep/legal_evidence/larger | 2897.46 | 587.91 | 583.69 | -79.71% | -79.86% |
| deep/energy_distribution/larger | 5082.60 | 1255.14 | 1211.36 | -75.31% | -76.17% |
| deep/incident_causality/larger | 1788.13 | 383.20 | 396.89 | -78.57% | -77.80% |
| erpnext_cost_rollup/larger | 2822.58 | 704.71 | 710.71 | -75.03% | -74.82% |
| openfga_check/larger | 6280.06 | 6611.76 | 1967.36 | +5.28% | -68.67% |
| jdrive255 | 429.52 | 156.68 | 130.24 | -63.52% | -69.68% |
| daytrader/holdings100 | 250.15 | 103.64 | 103.47 | -58.57% | -58.64% |
| openmrs_concept_set/larger | 4312.95 | 5767.16 | 973.14 | +33.72% | -77.44% |
| keycloak_attribute_inheritance/larger | 3483.01 | 15974.71 | 1574.71 | +358.65% | -54.79% |

负百分比表示更快。Base的Keycloak退化必须保留，不能以Adaptive结果替代：Base约4.59倍Off，Adaptive约快54.79%。新Keycloak机制证据显示大量逐origin小任务没有减少前台SQL；详细分操作表及可实施修复方案见下面链接。OpenMRS Base也有退化，不能未经独立诊断就把所有原因等同。

## 图2：动态Access、严格过程内组、动态SQLBlock

[PDF](access-groups.pdf) · [PNG](access-groups.png) · [CSV](dynamic-counts.csv)

每行是一份完整诊断工作流，数量是实际动态执行，不能读成静态模板数、SQL条数或RTT。严格过程内基线仅合并同一次调用中连续、经成员证明兼容的读取，不跨函数/ability/visit/递归调用。斜线是未合并的单例读取，数值以“证明组 + 单例”显示；缺少证据保持未知，不能当成零。它是保守分组基线，不代表已经运行了另一个过程内SQL实现。

12个历史计数经当前业务字节、fixture、输入fingerprint及完整catalog相同核验后复用；OpenMRS/Keycloak因catalog变化重新捕获；ERPNext/OpenFGA沿用对应已完成计数。Base作为主计数图来源，Adaptive/Off结果与实际提交SQLRegion/job另存count-summary.json。SQLRegion覆盖多个动态SQLBlock时，不能把它们改成一个SQLBlock。

## 模型是否准确、是否开销太大

预测诊断为OpenMRS、Keycloak、OpenFGA各3个Adaptive进程，固定1 cold、16 warmup、8 evaluation。只评价真实预测产生后才发生的原生源激活，缺失和冷启动单独记录。有效cohort的次数MSE分别约0.005195、0.020339、0.080282；同cohort恒定预测1分别约0.005222、0.021661、0.100471。OpenFGA相对该简单参考改善更明显，另外两个改善较小。均值接近真实次数不等于模型在所有条件下准确；没有直接测量完整SQL前沿累计期望。

固定skip的27进程对照中，Shadow−Stub的平均HTTP增量为OpenMRS −21.55ms（−0.50%）、Keycloak +46.83ms（+1.26%）、OpenFGA +37.25ms（+0.60%）；三个重复差值有正有负。所有前台指纹匹配且后台任务/SQL为零。该结果不支持把Keycloak Base数倍退化简单归因于模型计算；但它只是在固定skip、短历史下的条件增量，绝不是完整Adaptive的纯CPU开销。

## 证据、边界和具体下一步

1. 保留所有进程值、冷/预热数据、慢结果和失败尝试；n=3只支持描述性比较。固定构造fixture不是生产分布，也不是3份独立数据集。
2. HTTP包含共同观测成本；响应后drain另记。PostgreSQL重启不等于清空操作系统页缓存。SENT/Ready不是RTT。
3. 当前测量版本没有为掩盖退化修改Base或加等待。建议仅对编译器证明整个Base有效范围只有一个立即读取、没有其它确定后续成员的情况，在昂贵任务准备前跳过后台提交；保留SQLBlock和原生读取。不能按第一个Access提前量否决大block，也不能按应用名硬编码。
4. 可证明的属性空集条件可考虑NOT EXISTS确定性融合；需要权限、过滤、父键、顺序与异常语义证明。以上修复尚未实装或测得收益。

[Keycloak新实测与原因](../ttg-keycloak-base-diagnosis-20261209/REPORT-new-measurement-zh.md) · [完整方法](../ttg-keycloak-base-diagnosis-20261209/METHODS-zh.md) · [预测图与报告](../ttg-keycloak-base-diagnosis-20261209/prediction-v1/REPORT-zh.md) · [固定动作开销图与报告](../ttg-keycloak-base-diagnosis-20261209/overhead-v1/REPORT-zh.md)


## 动态数量补充说明

下表是独立计数工作流的实际提交量，不是主性能evaluation的平均任务数。普通递归实现未提供单独region_instance_id时，使用带非空sql_region_id的实际唯一job_id计数；显式实例字段计数另存。不能把缺失字段解释成没有SQLRegion。

| 应用 | Base region任务 | Adaptive region任务 | Base全部任务 | Adaptive全部任务 |
|---|---:|---:|---:|---:|
| erpnext_cost_rollup/larger | 0 | 0 | 3 | 3 |
| keycloak_attribute_inheritance/larger | 0 | 14 | 291 | 18 |
| openfga_check/larger | 0 | 4 | 0 | 4 |
| openmrs_concept_set/larger | 0 | 3 | 261 | 3 |

OpenMRS的完整有限块包含根读取及数据依赖成员。绑定发生在调用者，实际读取发生在被调用helper；离线分析用实际callee调用身份、唯一根读取、同操作/actor/epoch/origin的绑定证据和编译器origin_rule依赖证明连接，不能要求caller与callee帧相等，也不能用模板总数替代动态执行。五项针对性纯测试通过，包含同origin两次调用计为两个执行及模糊根拒绝。

Keycloak有5个原生读取没有当前catalog成员证明，明确计作未覆盖单例，不能冒充已证明SQLBlock。

## 最终完成状态

主性能144个进程单元、预测9个进程、固定skip开销27个进程均已完成；最终16行动态计数已生成，12行兼容历史计数复用、ERPNext/OpenFGA既有计数及OpenMRS/Keycloak新捕获均保留来源。最新Keycloak控制器实际退出0，三模式全部通过；源码前后相同、owned PostgreSQL停止、服务和隧道退出。计数重试的前缀检查、后处理假设和容量停止记录全部保留，失败部分未混入统计。上述完成不等于已实现报告建议的生产修复。

[源码兼容审计](evidence/performance-source-compatibility.json) · [历史计数复用审计](evidence/count-reuse.json) · [计数证明与脚本无损包](count-proof-and-scripts.tar.gz)
