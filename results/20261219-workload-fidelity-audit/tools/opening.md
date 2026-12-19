# VisitWeave 工作负载移植保真度审查

**审查基线为 2026-12-19 Full19 与论文工作树。仅审八个开源来源的只读操作。** 本文对照固定提交的上游源码和本轮运行副本。没有改动论文、应用、运行时、实验配置或历史结果，没有连接数据库或启动性能实验。

## 执行摘要

**八项操作都有真实来源。现有证据足以描述 VisitWeave 在这些 Jac 程序上的表现，无法据此断言它加速了八个原项目。** 业务目标、逐步发现数据的需求和物理查询计划是三个独立问题。最有力的业务控制流证据来自 DayTrader Direct 和 OpenMRS。若问多跳关系本身是否真实，Atlas 的 Dataset → Process → Dataset 最有说服力。若问关系取数成本是否复刻，八项都缺少匹配的上游物理轨迹。

**确有移植产生的优化机会。** 多项移植把记录中已知的键改成沿另一条边重新定位，给 Jac Off 增加了关系读取。OpenMRS 的 1,531 个逻辑 Access 中有 1,147 个落在这一站点，ERPNext 为 661/1,107，OpenFGA 为 1,911/3,453。目标实体的其余字段、后续授权事实或后代通常仍需求值。以上数字既不能直接算成多出的 SQL，也不能乘以 RTT 估算“虚增收益”。同一改动有时也会让 Sequelize 的批量改写更有用，或让 Off 通过缓存抵消成本。

**影响最深的是 OpenFGA 的串行调度、Contao 拆开的存在性查询，以及 ERPNext 的输入有效性与读后统一聚合。** 建议分别降格为受启发变体、先做存在性投影对照、先修合法数量。另有两处输出范围需澄清，TYPO3 的强制激活标志和 Contao 的继承保护字段。Keycloak 的组顺序与深度是强敏感因素。没有证据支持把这些问题归因于有意操纵，也没有证据保证偏差总是朝有利于 VisitWeave 的方向。

**现在无需重跑全套。** 先用已有数据缩小结论并更新正文数字。涉及程序或输入改动的实验才需要局部重测。若目标是评价上游系统，必须另有原系统的配对证据。

阅读入口为 [版本与来源](SOURCE_MAP.md)、[逐项 CSV](FIDELITY_MATRIX.csv)、[按优先级排序的发现](FINDINGS.md)、[审查清单](CHECKLIST.md) 和 [英文表述](PAPER-TEXT.md)。本文后半逐项给出六列表和评级。文中位置简写由每章两项提交、来源清单和 CSV 的完整路径共同限定。

## 审查方法和证据边界

1. **Source-confirmed，源码已确认。** 从论文的固定提交、实验清单、Git 历史和实际部署文件定位。分别跟到上游服务、存储适配器、关系映射和 Jac walker、访问表达式、物化路径。源码能证明某个分支存在及进入条件。出现一个缓存类不证明部署启用了它。
2. **Dynamically verified，动态核对。** 本次重放历史数据和本地纯函数。八份业务图按生成器重建后与冻结 JSON 对象逐项一致，29 个输入的独立参考实现结果与冻结期望一致。ERPNext 另执行了原函数的内存替身测试，ERPNext/OpenFGA 的七个现有离线语义测试通过。核对了本轮 24 份 Off 进程分类记录中 696 个评估请求。每个输入的 24 次重复有相同的分类计数。未启动任何上游服务，未对原系统发 SQL，也未重新跑 Jac。证据见 [夹具](evidence/fixture-checks.json)、[测试](evidence/replacement-unittest.log)、[逐操作协议](evidence/off-protocol-by-operation.csv)。
3. **Inferred，机制推断。** 逐项标出可能的增减、依赖和优化机会变化。只对源码能界定的输入讨论语义等价，尤其区分标识、对象本身、对象的后继事实。未观测的反事实不换算成时间。
4. **Unknown，待证。** 未知实际部署的 provider、身份、缓存命中、数据分布、批次、网络交换及生产开销。控制流与 DAO 调用不能单独确定 SQL 次数。未发现某种优化仅表示已追踪路径上无相应证据。

### 最先分离的两步

先比较上游与 **Jac Off**，单列移植造成的变化。再用同一 Jac 程序的 Off、Base、Adaptive 和固定 1 对比衡量系统效应。后者的公平性不能自动消除第一步的外部有效性威胁。另有 JavaScript 外部对照，仅在 RQ2 讨论其结果，不把它当成上游。

### Jac Off 的共同执行与储存路径

下列路径相对参测快照的 jac/jaclang，简称 R。控制器路径相对 W/reproduction，W 为工作区。固定版本与哈希见 [SOURCE_MAP](SOURCE_MAP.md)。

| 环节 | 源码与执行条件 | 对数据库行为的含义 |
|---|---|---|
| 业务入口 | server/impl/server.impl.jac:613–622,681,1812，runtime/impl/runtime.impl.jac:243 起的 spawn_call，runtime/osp_kernel.jac:150–206 的 _visit_recursive | HTTP 已选择根或目标，在当前上下文按类型调度 entry，维护待访与退出顺序。普通 helper 可直接递归。visit 调度和应用计算本身没有固定 SQL 数，指定位置 0 的入队可改变短路顺序。 |
| 图存储 | data/impl/store.impl.jac:3–46 | PostgreSQL anchors 用 UUID、类型、模块、kind、root_id、JSONB 属性以及 src、dst、seq 表示对象和边，建端点、类型、根等索引。业务外键可能作为键属性、边或两者保留。分离实例不会自动沿另一用户的边扩展。 |
| 关系读取 | data/impl/query_planner.impl.jac:249–346,364–418，data/impl/sqlcompile.impl.jac:226–348 | 区分在内存与持久化的起点，部分查询可从拓扑直接回答。SQL 路径先处理读屏障、权限和查询缓存。编译器能将多个源 ID 连同序位输入同一 SQL，连接边与节点、按方向和类型筛选，可下推的谓词在此生效。命中的目标与边 ID 有顺序。一组起点无需被解释为每个起点一条 SQL。 |
| 查询缓存 | runtime/ttg_templates.jac:249 起，data/impl/query_planner.impl.jac:71–78,259–344，server/impl/session.impl.jac:850–886 | 允许时先查带源、查询形状及主体的编译键。另有 SQL、参数、前缀长度键，残余条件会限制复用。Session 查询缓存由 JAC_QUERY_CACHE 控制，默认开，达到 4096 项后写入时清空。更新路径有失效操作。没有按键命中日志，不能由总量反推具体命中策略。 |
| 对象物化 | data/impl/query_planner.impl.jac:421–451,482–523，server/impl/session.impl.jac:662–747，data/impl/store.impl.jac:876–936 | 普通结果先按节点去重。batch_get 跳过已删除对象，检查身份缓存、已有原始行和待完成加载，仅对缺失对象去重装载。随后可执行残余谓词及权限检查。一次载荷交换可能包含多个对象，入口和其他运行时对象也可能触发加载。 |
| typed edge | data/impl/query_planner.impl.jac:557–630 | Atlas 还要访问有业务属性的关系。边经去重物化，visit 路径可对不同端点逐个物化再调度。一次逻辑邻接读取可能引起多次载荷查询。 |
| 模式边界 | visitweave-singleton-regions-20261218/observe_readonly.py:20–40,72–84，visitweave-full-20261219/batch_v3.py:56–68,106–111，R/runtime/ttg_access_plan.py:1236–1245,1641–1655 | Off 保留普通查询与对象缓存，无 VisitWeave 后台工作。Base 允许块内融合，Adaptive 学习后继访问次数，Assume One 固定为 1。后三组采用等待点。前台在符合条件的完整查询上可等待，再查缓存；无可用结果时仍可走普通路径。候选 ID 与载荷分阶段，不能由 SQLBlock 数推出总交换数。 |

每个应用实例都引入了运行时根、请求上下文和身份映射。SuiteImport、SuiteInspect 和建库不在评估 HTTP 内。只读请求仍可能有认证、事务等控制交换。控制类数量来自原分类，未把每一条都指定为认证。某些应用只多出身份映射上的读取，另一些会新建影响跨方法分组的关系，逐项见下文。
