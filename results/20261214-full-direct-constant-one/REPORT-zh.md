# VisitWeave 完整实验：直连数据库、等待点与 constant-one 消融（2026-12-14）

## 执行结论

本轮已完成，不是正在运行的中间结果。18 个应用的 Off / Base / Adaptive / Adaptive constant-one 主实验全部完成；补齐动态计数、四个应用的预测诊断、DSpace 低继续率专项和新 DSpace 外部对照。372 个原生应用进程单元全部接纳，3,690 个业务 workflow、10,738 次业务 HTTP；最终专用 PostgreSQL 已停止，所有任务拥有的子进程已退出。未删除变慢样本、未以结果调参、未重新启动旧数据库。

主要结论：

- Deep10、DayTrader、JDrive、ERPNext、Atlas 的 Base/Adaptive 仍明显快于 Off。
- OpenMRS、Keycloak、OpenFGA 的 Adaptive 明显快于 Off；Base 对 Keycloak、OpenFGA 分别约慢 4.6%、7.4%。
- **新 DSpace 是实测反例：混合负载 Adaptive 比 Off 慢约 37%，constant-one 慢约 23%。低继续率专项同样没有提速。** 因而这次不能宣称 learned 比 always-one 运行更快，更不能挑选该应用作为支持这一性能主张的正例。
- 预测诊断显示 learned 的同 cohort 计数 MSE 更低，但预测质量与执行收益是两个问题。DSpace 暴露了 root 任务准入和 conditional-region 等待绑定的缺口。

## 图和原始口径

全部主图保留原来的绘图函数、配色和布局，仅更新数据及必要的应用/度量标签。

1. [动态 Access / 严格过程内分组 / 动态 SQLBlock + 回退](figures/access-fusion.pdf) · [PNG](figures/access-fusion.png)。每应用一个完整 workflow；动态实例，不是静态模板。
2. [Jac workflow HTTP E2E](figures/e2e-workflows.pdf) · [PNG](figures/e2e-workflows.png)。只画 Off、Base、Adaptive。
3. [条件执行次数预测 MSE](figures/recursive-call-prediction.pdf) · [PNG](figures/recursive-call-prediction.png)。同一有效标签 cohort 对比 learned 与常数 1。
4. [五组 PostgreSQL 协议交换堆叠](figures/database-exchanges.pdf) · [PNG](figures/database-exchanges.png)。Sequelize / Reformulator / Jac Off / Base / Adaptive。
5. 额外 [实际执行 constant-one 消融](figures/estimator-ablation.pdf) · [PNG](figures/estimator-ablation.png)。不是把离线预测误差当作性能。

机器可读数据、逐进程向量、逐 workflow 延迟、观察事件、SQL 形状及分类说明在 `evidence/`；图形重建脚本在 `scripts/`。`FINAL-VALIDATION.json` 重新计算全部 72 个四臂主点和 216 个进程均值，并独立重放 90 个 SQL 柱位的分类和聚合。四张主图已经逐张查看。

## 环境、协议与正确性

应用运行在 clarity3，PostgreSQL 在 clarity1，直连 `141.212.48.139:55436`；SSH 仅用于管理专用实例。所有新数据使用本轮 owner `9bfd05f5-6eee-4e5a-b4d9-49c8a0476a15`，每应用一个独立数据库。没有使用 DB SSH 隧道。PostgreSQL 二进制固定为 `linux-amd64-18.6.0` 目录；专用配置 shared_buffers=64MB、max_connections=30。具体配置及安装路径由冻结源码和 owner receipt 绑定。

VisitWeave runtime commit 为 `3dceeed7f3b6be94f941a51d017447ab95cce758`；使用 CPython 3.14.6 free-threaded 启动器，fixture seed42。只改变四臂声明的配置；保留拓扑索引、原请求缓存和正常对象机制。后台 `prefetch_workers=1`、`prefetch_limit=2048`。Base 关闭 SQLRegion prediction；Adaptive 开启；constant-one 将实际传入 SQL 的期望次数系数设为 1，底层学习和反馈仍执行，不是关闭整个模型的开销实验。该系数是站点执行次数的数学期望，不是任意多 successor 下归一化的概率。

Base/两个 Adaptive 的 `ttg_block_wait=true`，Off=false。**开关开启不等于所有 helper region 都进入等待点**，见后面的源码与实测事件分析。性能结论描述当前实现，不将其包装成完全阻塞批处理系统。

每 cell 新应用进程/model/pool；每应用共用固定 fixture DB，cell 前完整物理 preverify + ANALYZE，停止本轮专用 PG 并重启，再启动新业务进程。主实验每臂 C=3，每进程 cold1、warmup2、evaluation8；pilot 每臂单独进程 cold1/warmup1/eval2。按冻结顺序轮换臂。冷启动和 warmup 保留但不混入主点；OS 文件缓存未强制清空，不能称完全冷缓存。

主点 = 每 workflow 所有业务 HTTP 时间之和 → 每进程 8 个 eval workflow 的算术均值 → 3 个进程等权算术均值。范围为三个进程均值的 min/max，不是置信区间。同进程请求不当作独立样本。各应用操作数不同（例如 Deep workflow 有 3 次 HTTP），因此不能跨应用直接拿 ms/request 混算。

服务、原生输出 oracle、完整物理节点/类型/字段/owner/边及方向检查均保留。每次响应后的 drain 单独计时，等待后台结束并验证零 pending future；SQL 统计包含前台和 drain 完成前的后台工作。完整 SQL/body 记录、压缩归档成员 SHA 和独立读回均保留。普通 compact/job/wire 观测开销包含在测量中；主 E2E 没有使用临时 latency_probe 热路径计时器或预测诊断 observer。

| 阶段 | cell | workflow | 业务 HTTP | 结果 |
|---|---:|---:|---:|---|
| 全18应用 pilot + main | 288 | 2664 | 7844 | 全部接纳 |
| DSpace mostly_local 专项 | 16 | 316 | 316 | 全部接纳 |
| Off/Base 动态计数 + 双估计器诊断 | 60 | 636 | 2356 | 全部接纳 |
| DSpace JS/原 Reformulator | 8 | 74 | 222 | 全部接纳 |
| 合计 | 372 | 3690 | 10738 | 0 原生失败 cell |

## 主结果（毫秒 / 完整 workflow）

One 表示实际执行 constant-one。末列为 One/learned−1，负值表示这次 One 更快。全部进程向量在 `evidence/current-e2e-performance.json`，不作显著性推断。

| 应用 | Off | Base | Adaptive | One | Off/Adaptive | One vs Adaptive |
|---|---|---|---|---|---|---|
| dspace_admin_inheritance | 388.84 | 401.53 | 532.53 | 477.98 | 0.73× | -10.2% |
| daytrader | 162.39 | 83.16 | 83.35 | 76.24 | 1.95× | -8.5% |
| jdrive | 287.60 | 108.65 | 108.42 | 111.02 | 2.65× | +2.4% |
| watershed_reaches | 3600.36 | 1235.85 | 1229.97 | 1226.80 | 2.93× | -0.3% |
| assembly_bom | 1790.01 | 643.43 | 644.03 | 649.12 | 2.78× | +0.8% |
| escalation_org | 592.38 | 281.67 | 284.88 | 271.41 | 2.08× | -4.7% |
| curriculum_modules | 2752.60 | 1430.37 | 1419.14 | 1422.35 | 1.94× | +0.2% |
| clinical_rounds | 886.83 | 420.62 | 425.19 | 433.44 | 2.09× | +1.9% |
| supply_provenance | 2589.10 | 839.73 | 830.98 | 830.68 | 3.12× | -0.0% |
| network_faults | 1173.47 | 408.23 | 407.18 | 391.69 | 2.88× | -3.8% |
| legal_evidence | 1774.02 | 548.73 | 543.49 | 546.61 | 3.26× | +0.6% |
| energy_distribution | 3126.62 | 1258.32 | 1259.99 | 1265.29 | 2.48× | +0.4% |
| incident_causality | 1068.33 | 337.36 | 335.35 | 324.83 | 3.19× | -3.1% |
| erpnext_cost_rollup | 1731.28 | 665.11 | 660.26 | 642.65 | 2.62× | -2.7% |
| openmrs_concept_set | 2863.15 | 2620.66 | 946.56 | 939.70 | 3.02× | -0.7% |
| keycloak_attribute_inheritance | 2217.02 | 2318.86 | 1067.96 | 1064.01 | 2.08× | -0.4% |
| openfga_check | 3821.96 | 4102.93 | 1681.23 | 1399.81 | 2.27× | -16.7% |
| atlas_lineage | 483.90 | 210.42 | 213.78 | 221.62 | 2.26× | +3.7% |

## SQL 语句和协议交换不能混用

下表每格为 **PostgreSQL 协议交换 / SQL SENT 语句**，都按完整 workflow 聚合。Ready 边界可能对应包含多个语句的一次发送；这是可观察的协议交换计数，不是 TCP 包数，也不是直接测得的物理网络 RTT。一条取关系同时带属性的 SQL 被划为 combined；同批 control+data 交换只能计一次，按其数据含义分类，不能再重复加 control。

| 应用 | Off 交换/SQL | Base 交换/SQL | Adaptive 交换/SQL | One 交换/SQL |
|---|---|---|---|---|
| dspace_admin_inheritance | 422.00 / 422.00 | 425.00 / 446.00 | 592.25 / 1036.17 | 502.08 / 949.50 |
| daytrader | 163.00 / 163.00 | 14.00 / 21.00 | 14.00 / 21.00 | 14.00 / 21.00 |
| jdrive | 302.00 / 302.00 | 15.00 / 22.00 | 15.00 / 22.00 | 15.00 / 22.00 |
| watershed_reaches | 3657.00 / 3657.00 | 42.00 / 63.00 | 42.00 / 63.00 | 42.00 / 63.00 |
| assembly_bom | 1758.00 / 1758.00 | 42.00 / 63.00 | 42.00 / 63.00 | 42.00 / 63.00 |
| escalation_org | 612.00 / 612.00 | 42.00 / 63.00 | 42.00 / 63.00 | 42.00 / 63.00 |
| curriculum_modules | 2619.00 / 2619.00 | 42.00 / 63.00 | 42.00 / 63.00 | 42.00 / 63.00 |
| clinical_rounds | 894.00 / 894.00 | 42.00 / 63.00 | 42.00 / 63.00 | 42.00 / 63.00 |
| supply_provenance | 2829.00 / 2829.00 | 42.00 / 63.00 | 42.00 / 63.00 | 42.00 / 63.00 |
| network_faults | 1245.00 / 1245.00 | 42.00 / 63.00 | 42.00 / 63.00 | 42.00 / 63.00 |
| legal_evidence | 1953.00 / 1953.00 | 42.00 / 63.00 | 42.00 / 63.00 | 42.00 / 63.00 |
| energy_distribution | 3249.00 / 3249.00 | 42.00 / 63.00 | 42.00 / 63.00 | 42.00 / 63.00 |
| incident_causality | 1194.00 / 1194.00 | 42.00 / 63.00 | 42.00 / 63.00 | 42.00 / 63.00 |
| erpnext_cost_rollup | 1807.00 / 1807.00 | 234.04 / 255.04 | 232.38 / 253.38 | 229.04 / 250.04 |
| openmrs_concept_set | 3094.00 / 3094.00 | 3129.42 / 4756.21 | 423.17 / 437.17 | 424.83 / 438.83 |
| keycloak_attribute_inheritance | 2527.00 / 2527.00 | 3081.29 / 4763.21 | 891.08 / 1017.08 | 890.75 / 1016.75 |
| openfga_check | 4282.00 / 4282.00 | 4282.00 / 4282.00 | 779.08 / 802.83 | 517.42 / 539.67 |
| atlas_lineage | 611.00 / 611.00 | 45.00 / 65.00 | 45.00 / 65.00 | 45.00 / 65.00 |

后台成本没有隐藏：`current-operation-means.csv`、E2E JSON 和逐请求 CSV 保留 drain 时间；上述 SQL 包括前后台。drain 控制 RPC 时间不是纯 worker CPU 或 worker wall。completed-event payload 数仅描述成功发出完成事件的任务，不能代表所有后台对象加载；取消任务可能在 load_full 后才检查取消。因此本轮不提供无法可靠核算的全系统 payload bytes 或“未完成即未读取”结论。

## 动态分组含义与计数

同一有限模板在三个 origin 各发生一次计三个动态 block；一个已绑定 traversal block 覆盖多个访问 origin 仍计该实例一次。SQLRegion、模板、worker job 与动态 SQLBlock 是不同量。计数图使用 **动态 block + 未覆盖 Access 的 singleton 回退**，CSV 同时保留纯 block 数，不能把两列混为一谈。严格 intra 基线只合并同一实际 ability/function invocation 内连续且证明相容的访问，不跨 visit/调用/递归；这是保守分组，不是其替代 SQL 的性能实测。

| 应用 | 原生 Access | intra有效单元 | 动态block | 未覆盖singleton | inter有效单元 |
|---|---|---|---|---|---|
| dspace_admin_inheritance/larger | 201 | 201 | 201 | 0 | 201 |
| daytrader/holdings100 | 101 | 101 | 1 | 0 | 1 |
| jdrive255 | 193 | 193 | 1 | 0 | 1 |
| deep/watershed_reaches/larger | 2352 | 2352 | 3 | 0 | 3 |
| deep/assembly_bom/larger | 1149 | 576 | 3 | 0 | 3 |
| deep/escalation_org/larger | 291 | 147 | 3 | 0 | 3 |
| deep/curriculum_modules/larger | 1377 | 1020 | 3 | 0 | 3 |
| deep/clinical_rounds/larger | 432 | 384 | 3 | 0 | 3 |
| deep/supply_provenance/larger | 1515 | 1020 | 3 | 0 | 3 |
| deep/network_faults/larger | 693 | 693 | 3 | 0 | 3 |
| deep/legal_evidence/larger | 1041 | 1041 | 3 | 0 | 3 |
| deep/energy_distribution/larger | 1776 | 1074 | 3 | 0 | 3 |
| deep/incident_causality/larger | 678 | 294 | 3 | 0 | 3 |
| erpnext_cost_rollup/larger | 1107 | 1107 | 3 | 0 | 3 |
| openmrs_concept_set/larger | 1531 | 1531 | 384 | 1147 | 1531 |
| keycloak_attribute_inheritance/larger | 1661 | 1661 | 1656 | 5 | 1661 |
| openfga_check/larger | 3453 | 3453 | 3453 | 0 | 3453 |
| atlas_lineage/larger | 194 | 194 | 3 | 0 | 3 |

Off/Base 的原生 Access 序列逐项相等。ERPNext/Atlas 的旧后处理只接受每操作一次 registry close 且依赖 path cache key，不能覆盖嵌套 collector、纯内存和 typed-edge resolver。修正仅在停止后的分析：保留全部 close，按同一调用帧、前置实际 accepted bind、actor/epoch/scope、完整 activation、源码位置和 catalog hash 关联真实 Access。树实例的 root 不必等于当前 entry origin；没有制造 cache key。每应用三个操作对应三个动态 tree block。负面检查验证错误 invocation/source/actor、缺 activation 或截断会拒绝。原失败分析及原始 capture 不覆盖。

## Cost model：能说明什么

预测诊断为独立捕获：OpenMRS、Keycloak、OpenFGA、DSpace × learned/one ×3进程，共24；cold1/warmup16/eval8。**warmup 与主 E2E 的2不同，不能把它当成主性能单元的同步准确率。** 主 MSE 图使用 learned 运行中同一有效预测+原生标签，常数1是同 cohort 参考；另外实际 one 执行臂的 effective coefficient、标签、误差也完整导出。

| 应用 | 进程N | 有效标签数（相关） | unknown | learned MSE | 同cohort常数1 MSE |
|---|---|---|---|---|---|
| openmrs_concept_set | 3 | 9192 | 72 | 0.005195 | 0.005222 |
| keycloak_attribute_inheritance | 3 | 19944 | 96 | 0.020339 | 0.021661 |
| openfga_check | 3 | 91728 | 96 | 0.080282 | 0.100471 |
| dspace_admin_inheritance | 3 | 3432 | 72 | 0.249871 | 0.552448 |

标签数不是独立重复数。缺预测/不完整标签不填0；保留 unknown。模型预测 native visit site 执行次数，不预测整个请求因果收益或 CPU 成本。较低 MSE 只能支持该计数目标更贴近标签；不能单独支持预取有益、开销小或 admission 最优。

## 新 DSpace 及低继续率反例

上游 DSpace/DSpace commit `1937b97687fc9d59062391364027cfb4fcc17863`，BSD-3-Clause，迁移 `AuthorizeServiceImpl.isAdmin(Context,EPerson,DSpaceObject)` 的只读 Community ADMIN 继承子集。声明限制：固定非系统管理员 EPerson、用户 policy、固定逻辑日期、每 Community 至多一个父组且无环；每请求共享正/负授权缓存。Group/admin快速路径及其他对象类型不在声称范围。原 Java 和许可证保留在 app/upstream。

构造的 larger seed42 有 131 Community、131 Policy、3 Batch，总265节点/342边。Batch/ChecksCommunity 是声明的请求编排，不声称上游有此批量REST。`mostly_local` 64目标中62直接授权、2需父组；两个 control 操作各8目标、4跳链。policy/user/date 判断仍在业务运行时执行，没有预存结论。nullable date 只改成 flag+整数的可逆表示，独立 oracle、reference cache trace、Jac 和 JS native/fullstate 均验证。

主 workflow 混合三个操作，共享模型context只含 user/today，未含操作、origin、depth或cache状态；因此其均值约0.45不是 mostly_local 独立的0.03。为防止事后选择，专项协议在读取主实验结果前已经冻结，完整fixture不变，只反复执行既有 mostly_local；结果不替换主实验。

| 专项模式 | HTTP ms | 3进程均值范围 | 协议交换 | SQL SENT | 响应后drain ms |
|---|---|---|---|---|---|
| off | 144.229 | 142.033–146.397 | 147.000 | 147.000 | 2.230 |
| base | 159.069 | 155.535–164.486 | 148.000 | 155.000 | 4.601 |
| adaptive | 316.139 | 311.215–321.488 | 306.667 | 645.000 | 17.790 |
| adaptive-one | 313.313 | 311.857–314.299 | 300.167 | 616.333 | 16.770 |

专项模型实际学到约0.02962（实际参数范围0.02872–0.03030），one 的实际有效参数恒为1；这不是模型没有接入。事件统计如下，每次请求包含64个目标：

| 模式 | 提交job | started job | completed事件job | completed事件payload loads |
|---|---|---|---|---|
| adaptive | 65.000 | 48.792 | 1.500 | 65.000 |
| adaptive-one | 65.000 | 45.208 | 1.458 | 65.375 |
| base | 1.000 | 1.000 | 1.000 | 64.000 |
| off | 0.000 | 0.000 | 0.000 | 0.000 |

明确的执行机制原因：

1. SQL 权重阈值约束继续展开的 origin，而不是决定是否启动每个 helper root job。即使学到0.03，Adaptive/One都平均提交65个job（outer1+helper64），不能只用“低预测会少干活”推断成本。
2. 原生提交事件显示 helper 带 SQLRegion ID、没有 SQLBlock ID。`ttg_access_plan.py:2194` 仅在 `block_wait && bound_block != None` 时登记 wait_keys；`_bind_sql_block` 在 projection无block_id时返回None，`wait_for_query` 要求 exact wait key。故此 helper 不因全局 wait=true 就受到该等待点覆盖。
3. 很多任务已经启动/import，但没有 completed 事件；worker 在 `load_full` 后还可能取消。不能把未完成数转成“没有查询/没有payload”，也不能把多个重叠 scope 计数相加。协议统计已包含这些工作。

可执行的后续修复方向（本轮未实施，避免结果后调优）：为 conditional-region 建立精确 demand key 的等待/取消登记；提交前以真实需求与可用缓存决定 root job 是否必要；对 root 启动成本做准入而不仅控制SQL继续深度；纯字段条件如可证明等价再下推SQL。每项应单独消融，验证减少提交/协议交换且语义不变。当前证据不足以把37%变慢全部定量分摊为某一个原因，也不以笼统“线程抢资源”代替证据。

## 外部对照与公平性

DSpace JS/Sequelize 与实际原版 Reformulator 输出均通过输出和完整数据库状态检查。原工具实际运行成功，**generated_changed=false**，两组主评估均210协议交换/workflow（201关系+属性、3独立payload、6control）。本例是原工具对所测形态未改变代码，不等于证明该方法原则上不能优化整个DSpace。

Reformulator artifact `edf4bb3d88e6cac2acb133266667a5d5c067bd68`；analysis `0814180fc00794495f4027d2dd569cb199d9e28c`；transform `3b3e0985879072e6f9b9d15ab542d6dc030b677e`。构建只固定TypeScript4.7.4及lockfile，未修改QL/重写算法。Node18.20.8、CodeQL2.3.4，Sequelize/pg精确依赖见package-lock。没有手写批量查询冒充工具输出。

堆叠图其余17应用的JS数据复用已完成的参考批次，逐应用重新核对 fixture、操作、schema、physical types及程序语义；每柱保留source_batch，不混历史延迟到新Jac E2E。10个Deep Reformulator转换语义失败保留N/A，原Sequelize仍实测；不是0次访问，也不是用失败证明VisitWeave快。数据库schema沿用Jac物理存储与普通兼容view，JS关系查询同时载属性，Jac常拆ID/payload，这部分差异不是纯编译器融合能力。跨语言的绝对比较必须保留运行时、payload及cache机制限制。

## 失败与版本化修复

本轮372个实际cell均成功，但准备/后处理不是零错误，全部保存：

- DSpace第一版nullable date使helper不被编译器接受；可逆flag表示在正式捕获前修正并验证，旧源码/产物保留。
- 预测导出只比较ref字典时把可选bytes字段误判不等；v2按SHA及声明bytes检查，未改预测数据。
- DSpace JS冷启动首次请求74个驱动query invocation、76个语句/Ready：两次SET调用各包含两条SET。v2仅接受精确冷请求/SQL形状，warm/eval仍严格1:1；原错误验证保留，无性能重跑/样本丢弃。
- count分析的嵌套close、tree root/current-origin及memory singleton兼容修复如上；失败结果保留，不改原始Access。
- SQL抽取碰到旧128MiB派生输出cap即停止。新前瞻512MiB派生+512MiB交付预算、2GiB磁盘floor重新记录；不改native/唯一archive预算。compose第一次重复以exclusive方式写stacks.csv失败，v2把主/全臂输出各写一次，原产物保留。
- job日志先前未解包native_event的读者错误已修正；没有completed不等于没有payload的解释已经更正。重复事件及重叠scope不累加。

## 复现、完整性和下一步

本地证据根为 `project-notes/measurements/visitweave-full-direct-20261214`。四个冻结计划分别在 `plan-v1`、`dspace-focus-plan-v1`、`supplement-plan-v1`、`external-dspace-v1`。每个cell的唯一lossless tar、member-map、SHA/readback journal保留；private凭据不入公共归档。派生portable包不是全量raw备份，原始归档索引单独保存。

先读取各计划和本报告；**不能直接重用已存在的owner/output运行**。新采集应以新的owner/namespace和fresh capacity重建计划，保持相同fixture/config/counts。完整命令保存在计划、session receipts、控制日志与源码PROTOCOL。停止后重建图可直接运行：

```bash
python3 -B scripts/rebuild_current_four_figures.py
# 从portable SQL形状/计数重新自动分类（输出到新目录）
python3 -B scripts/plot_database_exchanges.py   --input evidence/current-database-exchanges.jsonl.gz --output reclassified-new
```

本轮源码入口：`reproduction/visitweave-full-direct-20261214/run_suite.py`；`visitweave-full-figures-20261214` 内focus/supplement/capture/analysis/exchanges/delivery；`visitweave-dspace-external-20261214/run_external.py`；精确后处理命令见 `REPRODUCE.md`。所有派生结果保留其输入SHA。最后读回专用owner为PG3/noPID，本地仍高于2GiBfloor，未触碰无关进程/旧DB。

论文可支持：固定构造负载下跨visit融合的动态读取组减少与端到端收益；条件执行次数模型的同cohort误差；同条件执行constant-one的实际消融。不能支持：所有程序/真实DSpace生产分布的泛化、learned普遍快于one、预测准确即收益准确、完全消除所有SQL控制交换、N/A代表方法理论不支持或SOTA结论。
