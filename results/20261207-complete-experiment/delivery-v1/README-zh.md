# TTG 完整实验：结果与方法（2026-12-07）

本轮结果覆盖 **17 个固定场景 × 3 模式 × 3 独立进程 = 153 个性能单元**。旧的 117 个单元经过源码、fixture、输入、模式和计时协议核验后复用，缺失 36 个单元补跑；没有为了挑选更好的时间而重复已有有效单元。数据库运行在 **clarity1**，Jac runtime 在本机。

## 两张图与数据

- [HTTP 端到端性能图（PDF）](../performance-delivery-v2/http-e2e.pdf) · [PNG](../performance-delivery-v2/http-e2e.png) · [完整性能 CSV](../performance-delivery-v2/performance.csv)
- [动态读取计数图（PDF）](../count-delivery-v1/dynamic-counts.pdf) · [PNG](../count-delivery-v1/dynamic-counts.png) · [计数 CSV](../count-delivery-v1/dynamic-counts.csv)
- [详细方法](METHODS.md) · [逐 workflow 时间](../performance-delivery-v2/all-workflows.csv)
- [计数证据索引](../count-delivery-v1/evidence-index.json) · [无损证明包](../count-delivery-v1/count-proof-bundle.tar.gz) · [逐文件 SHA 与恢复映射](../count-delivery-v1/count-proof-restoration-map.json)

图中保留所有变慢结果。核心适合集合为 Deep10、JDrive、DayTrader、OpenMRS concept-set、Keycloak attributes；Keycloak roles、OFBiz、Odoo 是候选诊断场景，没有因结果不佳而删除。只有 larger Deep；没有 Wikipedia、条件链或 moderate 混入主图。

## 性能结果

单位为 **ms / 完整 workflow**，不是单个 HTTP 请求。每个进程先运行 1 个 cold、2 个 warmup、3 个 evaluation workflow；先对进程内三个 evaluation 的 HTTP 总和取均值，再对三个进程取算术平均。括号为相对 Off 的变化，负数更快；完整三进程向量保留在 CSV 中。

| 场景 | Off | TTG Base | TTG Adaptive |
|---|---:|---:|---:|
| watershed reaches (L) | 5,771.81 | 1,200.83 (-79.19%) | 1,167.91 (-79.77%) |
| assembly bom (L) | 2,872.15 | 655.19 (-77.19%) | 677.69 (-76.40%) |
| escalation org (L) | 874.21 | 284.15 (-67.50%) | 278.30 (-68.17%) |
| curriculum modules (L) | 3,549.24 | 1,384.30 (-61.00%) | 1,380.83 (-61.09%) |
| clinical rounds (L) | 1,106.04 | 446.46 (-59.63%) | 440.92 (-60.14%) |
| supply provenance (L) | 3,702.95 | 841.39 (-77.28%) | 836.88 (-77.40%) |
| network faults (L) | 1,664.99 | 417.43 (-74.93%) | 408.36 (-75.47%) |
| legal evidence (L) | 2,544.04 | 573.04 (-77.48%) | 570.90 (-77.56%) |
| energy distribution (L) | 4,529.67 | 1,241.66 (-72.59%) | 1,217.82 (-73.11%) |
| incident causality (L) | 1,580.91 | 360.38 (-77.20%) | 355.98 (-77.48%) |
| JDrive 255 folders | 437.81 | 134.83 (-69.20%) | 134.37 (-69.31%) |
| DayTrader 100 holdings / 50 symbols | 245.86 | 92.93 (-62.20%) | 102.29 (-58.40%) |
| openmrs-concept-set (L) | 4,381.08 | 5,412.81 (+23.55%) | 989.61 (-77.41%) |
| keycloak-attribute-inheritance (L) | 3,697.24 | 16,143.44 (+336.63%) | 1,543.75 (-58.25%) |
| keycloak composite roles (L) | 4,666.93 | 4,852.47 (+3.98%) | 4,618.48 (-1.04%) |
| ofbiz manufacturing bom (L) | 3,207.72 | 3,285.41 (+2.42%) | 3,211.57 (+0.12%) |
| odoo phantom bom (L) | 1,265.19 | 1,435.68 (+13.48%) | 1,436.00 (+13.50%) |

## 动态计数怎么读

计数是独立的 Off/Base 诊断，不混入性能时间。最终选择每个场景一对完整 workflow，共 34 个。Keycloak 属性继承使用两次新增的成功计数采集替换其早期截断证明；历史成功数据、失败尝试和错误回执均保留。

- **Access** 是实际逻辑 resolver 调用，包括纯内存和缓存路径，不等同于 SQL 语句或网络 RTT。
- **过程内读取单元**只允许同一次 ability/function 调用内部、连续且有编译器兼容证明的访问合并；跨调用或跨递归不能合并。没有合并证明的访问各算一个原生单元。
- **动态 SQLBlock**按实际访问与编译器成员证明关联，不按静态模板、worker job 或有容量限制的注册表条目数计数。一个完整递归树读取单元可以跨多个节点；重复的单成员有限 block 访问分别算执行。计数不会因为某次读取未发 SQL 就消失。
- 图中的实色是已证明分组，斜线部分是尚未关联到融合组的原生单例。二者之和是有效读取单元；“0 个融合组”不是“0 次读取”，也不是证明编译器永远无法支持该应用。

| 场景 | 实际 Access | 严格过程内有效单元 | 动态 SQLBlock | 原生回退单例 |
|---|---:|---:|---:|---:|
| watershed reaches (L) | 2,352 | 2,352 | 3 | 0 |
| assembly bom (L) | 1,149 | 576 | 3 | 0 |
| escalation org (L) | 291 | 147 | 3 | 0 |
| curriculum modules (L) | 1,377 | 1,020 | 3 | 0 |
| clinical rounds (L) | 432 | 384 | 3 | 0 |
| supply provenance (L) | 1,515 | 1,020 | 3 | 0 |
| network faults (L) | 693 | 693 | 3 | 0 |
| legal evidence (L) | 1,041 | 1,041 | 3 | 0 |
| energy distribution (L) | 1,776 | 1,074 | 3 | 0 |
| incident causality (L) | 678 | 294 | 3 | 0 |
| JDrive 255 folders | 386 | 193 | 1 | 0 |
| DayTrader 100 holdings / 50 symbols | 101 | 101 | 1 | 0 |
| openmrs-concept-set (L) | 1,531 | 574 | 384 | 0 |
| keycloak-attribute-inheritance (L) | 1,661 | 1,661 | 1,656 | 5 |
| keycloak composite roles (L) | 3,069 | 3,069 | 0 | 3,069 |
| ofbiz manufacturing bom (L) | 1,197 | 1,197 | 3 | 1,194 |
| odoo phantom bom (L) | 60 | 60 | 3 | 57 |

Deep 每个 workflow 含三个业务请求，因而是 **3 个动态 SQLBlock，即每请求 1 个**。JDrive 和 DayTrader 各为一个请求、一个动态 SQLBlock。OpenMRS 的 1,147 个依赖成员读取通过同一真实 helper 调用及编译器 `origin_rule` 证明关联回根读取，没有增加虚构的访问或后台命中。

Keycloak attributes 的三个业务 block 模板均为单成员有限块。1,656 个实际 Access 分别拥有唯一的编译器成员证明，因此对应 1,656 次动态执行；另 5 个读取保留原生回退。这个结论不需要把纯内存读取伪装成 SQL，也不需要把注册表容量上限调高。它的性能提升来自 Adaptive 的跨 block SQLRegion 扩展，不能由 Base 的 block 数下降解释。

## 慢在哪里、具体可以改什么

- **OpenMRS Base 慢约 23.5%，Adaptive 快约 77.4%。**已有性能阶段 r0 诊断显示，Base 在 root/shared 六个 evaluation 请求上提交 728 个 job，后台 6,549 条 SENT、1,456 次 Ready，而前台查询只小幅下降；Adaptive 对这两个操作只提交 6 个 job。优先解决已到达 origin 的小任务粒度与重复 owner 处理；对尚未发现的后继 origin，不能声称普通 batching 可以消除顺序依赖。[原始诊断与方案](../diagnosis-openmrs/DIAGNOSIS-zh-v1.md)
- **Keycloak attributes Base 为 Off 的约 4.37 倍，Adaptive 快约 58.2%。**Base 的 distant/absent/aggregate 前台查询数与 Off 相同，同时额外启动大量小 job；例如 absent 每请求约 129.6 个 Base job，Adaptive 约 7 个，并降低前台查询数。可实现的方向是对已知 frontier 合并同模板 origin，并以整个 block 的未来净服务价值决定是否提交；不能靠第一个 Access 的提前量替代整块收益。[逐操作计数](../missing36-diagnosis-v1/findings-zh-v2.md)
- **Odoo 两个 TTG 模式均慢约 13.5%。**原应用已有 BFS frontier 批量读取与正/负缓存；三个模式的前台 path/payload 数相同，TTG 每请求却多约 2 个后台 job。优先避免对已经批量覆盖的立即单次读取重复预取；若扩展融合，应直接覆盖已知 BFS frontier 的批量输入和过滤，并保持负缓存、variant 与 DFS 输出语义。[证据、边界和方案](../missing36-diagnosis-v1/findings-zh-v2.md)

这些是由实际任务/协议/前台查询计数支撑的定位和**待验证改进方向**，不是已实现的性能修复，也没有把差值全部归咎于“线程抢资源”。现有数据缺少互不重叠的 CPU/SQL/发布阶段时间，无法精确分摊毫秒。

## 数据库与可复现性

每个 case 用确定性 fixture（seed 42）在 clarity1 的独立 owned 数据库中创建真实节点、边、属性与 actor 归属；通过应用 setup 接口导入并用独立业务 oracle 和完整物理状态检查验证。每个 case 的模式/进程复用同一只读 fixture；进程之间执行预验证与 ANALYZE、停止 setup runtime、重启 owned PostgreSQL，再启动全新的 business runtime/model。测量后再次验证完整状态。没有拿预先计算的查询答案代替实际图访问。

PG 重启不是 OS page-cache 清空；不声称完全冷磁盘。业务 HTTP 计时包含公共观测开销；完成后的后台 drain 在 HTTP 区间之外。Base/Adaptive 使用相同 Always block admission，Adaptive 仅额外开启条件 SQLRegion 的期望访问次数预测，不能把这里的对比当成旧 Beta admission 模型的准确率实验。

所有最终采集已停止，源码结束校验通过，owned PG 为停止状态、隧道与业务子进程退出。完整原始输出保存在已逐成员校验的无损归档中；部分成功单元的本地重复原件已按既定保留策略释放，失败证据保留。此交付没有修改 paper repo。三进程重复是固定 fixture 上的描述统计，不是独立数据集样本，也不构成显著性或等价性证明。
