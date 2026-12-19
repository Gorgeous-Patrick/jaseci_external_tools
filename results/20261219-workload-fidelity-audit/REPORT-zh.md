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

## 八项独立评价

| 应用 | 业务 | 控制流 | 数据依赖 | 数据库访问 | 优化机会 | 首要差异 | 建议 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DayTrader | High | High | Moderate | Moderate | Moderate | Direct 逐持仓查价可信，默认 EJB 和 100/50 分布需区分 | B |
| OpenMRS | High | High | Moderate | Low | Moderate | 真实递归和已见判断，子外键二次寻址 | B |
| Keycloak | High | Moderate | Moderate | Low | Low | 父键转边，人为顺序与长链 | B |
| ERPNext | High | Moderate | Moderate | Low | Low | 真实算术，读算分离及无效数量 | C |
| OpenFGA | Moderate | Low | Low | Low | Low | 调度串行化，元组目标二次寻址 | D |
| Apache Atlas | High | Moderate | High | Low | Moderate | V2 两跳真实，图存储与顺序改变 | B |
| TYPO3 | Moderate | Moderate | Moderate | Low | Moderate | 真实子树分支，新增根路径和状态差异 | B |
| Contao | Moderate | Moderate | Moderate | Low | Low | 存在性被拆成枚举，保护继承缩减 | C |

High 表示在所选操作及声明的输入域内关键环节有正面依据，Moderate 表示主干保留但有重要条件或改写，Low 表示核心机制明显改变，Insufficient evidence 留给无法判断的维度。评级针对各章限定的投影，不给总体平均分。数据库访问的 Low 表示取数机制有可识别的改变，不表示已测出额外 SQL 的净数量。

建议 A 为可直接作为主要派生案例，B 为须明确披露限制，C 为修正后再承担主要性能论据，D 为受上游启发的变体，E 为不足判断。五项 B、两项 C、一项 D。没有一项适合无说明地当作原系统复现。

## 实测事实与结构计数分开读

### 规模与分组

来源为 [数据库实表](evidence/sizes.csv)、[分组](evidence/graph-counts.csv) 和 [站点计数](evidence/trace-sites.json)。数据库大小用十进制 GB。总节点、总边与单一业务实例的节点、边均按原清单，不把额外运行时根算作业务节点。一个实例可以被同一工作流的多个请求重复访问，逻辑 Access 也不是唯一对象数。

| 应用 | GB | 实例 | 全库节点 / 边 | 所选节点 / 边 | Access | 调用内 | 块 | 区域 | 单块 / 多块区域 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DayTrader | 6.4997 | 20520 | 3201120 / 4165560 | 156 / 203 | 101 | 101 | 1 | 1 | 1 / 0 |
| OpenMRS | 6.4983 | 2660 | 4077780 / 4083100 | 1533 / 1535 | 1531 | 574 | 384 | 3 | 1 / 2 |
| Keycloak | 6.4994 | 9695 | 3984645 / 4052510 | 411 / 418 | 1661 | 1661 | 1661 | 27 | 9 / 18 |
| ERPNext | 6.4986 | 3615 | 3213735 / 4587435 | 889 / 1269 | 1107 | 1107 | 3 | 3 | 3 / 0 |
| OpenFGA | 6.4994 | 5452 | 3511088 / 4208944 | 644 / 772 | 3453 | 3453 | 3453 | 4 | 1 / 3 |
| Apache Atlas | 6.4997 | 17418 | 2804298 / 3379092 | 161 / 194 | 194 | 194 | 3 | 3 | 3 / 0 |
| TYPO3 | 6.4994 | 5053 | 3946393 / 3946393 | 781 / 781 | 287 | 287 | 287 | 152 | 148 / 4 |
| Contao | 6.4991 | 4786 | 3737866 / 3737866 | 781 / 781 | 364 | 364 | 364 | 187 | 183 / 4 |

每行来自一个工作流的独立 Off/Base 配对计数。visitweave-full-20261219/results.py:61–73 核对两边计划和序列后保留 Base 事件。visitweave-graph-counts-20261218/replay.py:12–114 按操作、作用域、栈帧和站点重放，调用内基线在相邻的同帧同块段上分组，缺帧时拆开。树按入口，递归按帧，条件 visit 可按单事件建立块。同一模板在不同执行处可以多次计数。每个访问归入一块，未覆盖站点计隐式单读块，单块也计一区域。Keycloak、TYPO3、Contao 的隐式块分别有 5、147、182 个。以上是已执行路径上的结构分区，既不等于实际任务启动，也不证明编译器优化了全部站点。

### 从 Jac Off 到优化臂的协议证据

| 应用 | Off ID | Off 载荷 | Off 控制 | Off Ready | Off sent | Base Ready / sent | Adaptive Ready / sent |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DayTrader | 101 | 54 | 8 | 163 | 163 | 14 / 21 | 14 / 21 |
| OpenMRS | 1531 | 1539 | 24 | 3094 | 3094 | 807 / 3493 | 45 / 65 |
| Keycloak | 1647 | 840 | 40 | 2527 | 2527 | 2531 / 2559 | 681 / 807 |
| ERPNext | 1107 | 676 | 24 | 1807 | 1807 | 45 / 66 | 45 / 66 |
| OpenFGA | 2693 | 1557 | 32 | 4282 | 4282 | 4282 / 4282 | 474 / 502 |
| Apache Atlas | 193 | 394 | 24 | 611 | 611 | 45 / 65 | 45 / 65 |
| TYPO3 | 287 | 73 | 40 | 400 | 400 | 400 / 400 | 108.75 / 143.75 |
| Contao | 364 | 71 | 40 | 475 | 475 | 475 / 475 | 153.75 / 188.75 |

取 [协议表](evidence/exchanges.csv) 中每完整工作流均值。Ready 是 PostgreSQL ReadyForQuery 完成数，sent 是发出的 SQL 语句数，不能解释为 TCP 包数或串行延迟。Off 八项合并类及写类均为 0。DT 的 100 次查价与 50 个不同报价共存，54 个载荷交换不能当成 54 个报价或据此推出命中率。FGA 有 3453 个 Access 和 2693 个 ID 交换，KC 为 1661 和 1647。方向与复用可能性相符，不能凭差值确定命中哪层缓存。逐请求分类见 [Off 分解](evidence/off-protocol-by-operation.csv)，每个输入均有 8 个控制类交换。

### 同一移植上比较的边界

| 应用 | Off | Base | Adaptive | Assume One | Off / Adaptive |
| --- | --- | --- | --- | --- | --- |
| DayTrader | 169.3 [165.6–171.9] | 85.4 [84.5–86.9] | 86.8 [85.8–87.6] | 85.7 [85.6–85.9] | 1.95× |
| OpenMRS | 2845.2 [2833.2–2868.2] | 2467.5 [2407.6–2521.9] | 1060.5 [1058.2–1063.1] | 1069.4 [1053.7–1090.7] | 2.68× |
| Keycloak | 2185.2 [2149.3–2240.0] | 2359.8 [2353.2–2363.3] | 1142.1 [1134.4–1150.6] | 1132.5 [1118.6–1144.4] | 1.91× |
| ERPNext | 1711.0 [1696.9–1729.5] | 739.8 [733.5–747.7] | 731.4 [725.1–737.5] | 732.0 [727.8–739.7] | 2.34× |
| OpenFGA | 4047.4 [4006.3–4104.9] | 4273.0 [4231.4–4336.9] | 1862.8 [1847.0–1880.9] | 1566.6 [1553.9–1588.1] | 2.17× |
| Apache Atlas | 494.4 [482.4–502.8] | 219.6 [211.4–226.4] | 213.3 [212.2–214.4] | 214.0 [212.5–216.0] | 2.32× |
| TYPO3 | 520.8 [512.0–527.2] | 551.7 [542.3–557.1] | 439.1 [436.5–443.1] | 766.0 [757.6–774.5] | 1.19× |
| Contao | 723.3 [711.8–735.7] | 738.2 [732.1–745.7] | 641.6 [638.6–647.4] | 999.3 [986.2–1014.4] | 1.13× |

单位 ms/工作流，方括号为三个进程均值的最小至最大值。按 Full19 README 和 results.py:28–59，冷 1、预热 2、评估 8。同一评估工作流业务 HTTP 求和，进程内平均再等权平均。应用位于 clarity3，直连 clarity1 PostgreSQL 18.6，专用库重启，不清 OS 页缓存。模拟的是需要执行的业务路径。等待可包含于 HTTP，响应后 drain 单列。进程范围不构成置信区间。见 [原均值](evidence/e2e.csv)、[进程](evidence/e2e-process.csv)、[操作分解](evidence/operation-means.csv)。

### RQ2 的辅助证据

| 应用 | JS 原版 | Reformulator | Jac Off | Adaptive |
| --- | --- | --- | --- | --- |
| DayTrader | 103 / 50.84 | 4 / 3.24 | 163 / 105.69 | 14 / 13.93 |
| OpenMRS | 1540 / 738.12 | 777 / 384.51 | 3094 / 1884.79 | 45 / 167.58 |
| Keycloak | 1662 / 771.19 | 1662 / 765.31 | 2527 / 1634.71 | 681 / 537.80 |
| ERPNext | 1116 / 572.86 | 901 / 432.72 | 1807 / 1172.41 | 45 / 101.98 |
| OpenFGA | 2705 / 1354.30 | 2705 / 1336.04 | 4282 / 2785.69 | 474 / 512.40 |
| Apache Atlas | 202 / 116.96 | 202 / 115.52 | 611 / 326.40 | 45 / 38.03 |
| TYPO3 | 302 / 161.39 | 302 / 161.42 | 400 / 291.15 | 108.75 / 112.60 |
| Contao | 379 / 233.97 | 379 / 232.18 | 475 / 376.98 | 153.75 / 168.63 |

每格为 Ready 次数 / 客户端协议区间并集 ms。数值取 [exchanges](evidence/exchanges.csv) 与 [dbtime](evidence/dbtime.csv)，使用各自汇总边界，不相减估算 CPU。前者按数据库 ReadyForQuery 消息计数，后者在每个请求内合并重叠区间。Jac 的协议分类与 E2E 进程交叉核对，DB time 为独立诊断。JS 的 combined 一次可带关系与属性。DayTrader 从 101 到 2 次 combined，加上控制为 103 到 4 次 Ready，外部改写后的协议时间比 Adaptive 短。OpenMRS 也从 1531 到 768 次 combined，ERPNext 从 1107 到 892。其余五项这两列的完成数相同，不能据此判断工具一般能力或证明生成代码完全一样。

### RQ3 的辅助证据

| 应用 | 可评分 / 未知 | 实际均次 | MSE 学习 / 固定 1 | 载荷未用 学习 / 固定 1 | 实际满足率 学习 / 固定 1 | 学习相对 1 耗时 |
| --- | --- | --- | --- | --- | --- | --- |
| OpenMRS | 3064 / 24 | 0.9948 | 0.005196 / 0.005222 | 0.0 / 0.0 | 99.9% / 99.9% | -0.8% |
| Keycloak | 6643 / 37 | 0.9791 | 0.020166 / 0.020924 | 29.8 / 47.0 | 76.7% / 76.7% | +0.8% |
| OpenFGA | 30576 / 32 | 0.8995 | 0.080282 / 0.100471 | 0.0 / 0.0 | 99.1% / 99.8% | +18.9% |
| TYPO3 | 4704 / 40 | 0.2296 | 0.176444 / 0.770408 | 333.0 / 1927.0 | 91.4% / 97.6% | -42.7% |
| Contao | 6528 / 40 | 0.2169 | 0.169758 / 0.783088 | 287.4 / 2056.0 | 84.8% / 99.5% | -35.8% |

仅列有预测表的五项。按 [预测逐进程](evidence/prediction-process.csv) 及 [汇总](evidence/prediction.csv) 报每进程平均有效分母和未知量，MSE 在同一可评分队列上比较访问次数。不是路径相互独立的样本，也不能直接解读为真实站点的展开概率。按 [利用率](evidence/usage.csv) 的 payload 单位，P 为预取，D 为需求，I 为交集，U 为真正满足的需求。准确率 I/P、覆盖率 I/D、实际满足率 U/D 分开。表中未用量为每进程 P−U 再除以 8，单位为每工作流的对象计数，非字节。比例按进程计算后平均。最后一列为 E2E 均值之比减一，正值为学习较慢。不同指标来自独立观测，不能当成相同请求逐行归因。OpenFGA 两种估计的载荷未用量都为零，命中覆盖、启发时机与成本却可能不同。仅凭 MSE 无法解释时间差。

## 逐应用证据与对应表

表内上游和 Jac 位置为源码事实。转换分类依次可用 Preserved（保留）、Equivalent reformulation（限域等价改写）、Simplified（缩减）、Removed（删除）、Added（新增）、Modified（实质改变）、Unverified（证据不足）。本轮只对存在具体源码对应的行归类。部署和效应不明处单列 Unknown，未将推测归为已测。数据库影响按 Low / Medium / High / Uncertain 标明可能影响程度，并列多种机制。无实质影响只针对当前有效域内的数据库工作。〔〕中数字对应下表，表示涉及的维度，不表示差异已经显著。逐行英文分类和完整路径见 CSV。

| 编号 | 影响维度 |
| --- | --- |
| 1 | 逻辑读取 |
| 2 | 物理SQL |
| 3 | 协议交换 |
| 4 | 依赖读数 |
| 5 | 串行依赖深度 |
| 6 | 遍历深度 |
| 7 | 扇出 |
| 8 | 分支选择率 |
| 9 | 重复读 |
| 10 | 缓存命中 |
| 11 | 访问对象 |
| 12 | 载入行及对象 |
| 13 | 传输量 |
| 14 | 跨方法依赖 |
| 15 | 批量机会 |
| 16 | 融合机会 |
| 17 | 预取机会 |
| 18 | 可预测性 |
| 19 | 可重叠计算 |

## DT · DayTrader ｜ Java EE 7 · 组合估值

上游 [WASdev/sample.daytrader7@643d04c100f7](https://github.com/WASdev/sample.daytrader7/tree/643d04c100f75898003b5c98cde6b5f5015c613a)，Jac 业务提交 a46fde1f2231，J/daytrader_visit_suite。[参测副本](evidence/DT/server.jac) · [预期输出](evidence/DT/expected.json)。

### 从网页请求到持仓和报价

**源码已确认。** 参照的是 Java EE 7 的 Servlet + JSP 路径。TradeAppServlet 在 /app 取会话 uidBean 后分派 doPortfolio。该方法先拿整个持仓集合，逐行用 getQuoteID() 调 getQuote，未在循环前按股票去重。JSP 在循环结束后才建按 symbol 索引的 HashMap，逐持仓计算成本、现值和盈亏。若同一股票在两次读取间变化，最后一个返回值覆盖先前值。空集合走提示分支。/app 的 OrdersAlertFilter 还会在有效用户的非 logout 请求前取关闭订单，Direct 实现能逐项写回 completed。这项副作用位于被选读路径之外。

**必须区分两种后端。** TradeConfig.java:34–37 初始化为 EJB3，可经 TradeConfigServlet.java:93–98 更改。TradeAction.java:110–138 选择后端。Direct 的 getHoldingsForUserSQL 通过账户子查询筛选，返回行已携带 quote_symbol。每个正常、合法的 symbol 再单独执行参数化 SELECT，未发现此路径中跨持仓的 IN、JOIN 取报价、报价结果 memo 或并发合并。getConn、commit 和 releaseConn 各有调用，物理连接建立、提交与网络轮次仍取决于池和事务。若 H 个合法持仓，并且无异常且走 Direct，读取子路径有 1+H 次 executeQuery 的源码依据。这个公式不能套到 EJB。后者 Criteria 查询持仓，Quote 关系显式 EAGER，getQuote 仍调用 find。EAGER 允许 provider 以 JOIN 或后续读取满足；一级缓存复用取决于持久化上下文边界。EJB 持久化配置 shared-cache-mode 为 NONE，不能据此排除一级缓存，也无证据证明所有调用共享它。没有 Java 实测。

**Jac 与验证。** PortfolioRead 的两次 typed dispatch 以账号根和持仓为上下文。持仓上已有 symbol，仍要按持仓沿 QuotedBy 边重新发现 Quote 的 anchor ID，再核对 symbol。多条持仓共用 Quote 不消除关系查找。整数数量和分的域中可对应静态价格，但报告是明细加总计，缺失/并发变价处理不等价。prepare.py:66–70 比较前按 holding_id 排序，oracle.py:5–42 独立按夹具重建并核查唯一报价；未比较 Java 页面顺序或事务。固定 100/50 明显偏离上游建库默认 0–10 随机持仓、从大符号池抽样。该变化同时放大扇出和对象复用，Off 也受益，净加速方向不确定。

### 评价与 checklist

| 维度 | 等级 | 主要依据 |
|---|---|---|
| Business logic | High | 只读投资组合明细与总额，限定静态有效输入 |
| Control flow | High | 同一持仓驱动逐项查价，页面前置动作除外 |
| Data dependency | Moderate | 符号可用时刻相同，新增按持仓解析边 |
| DB access | Moderate | Direct 逐项查询吻合，默认 EJB 的加载策略不同 |
| Optimization opportunity | Moderate | 批量查价有真实依据，重复度、额外 ID 阶段和扇出不同 |

**B**。保留为 Direct 形态的只读压力用例。若要论证典型 DayTrader，应加默认持仓分布和直接按 symbol 映射的敏感性对照。

- [x] 入口、过滤器、两种持久化路径、DDL、JSP、业务校验及规模。
- [ ] 同 input 的 EJB/JDBC SQL 日志、事务/缓存生命周期与真实持仓分布。

### 逐项对应与影响

| 上游逻辑 | 上游源码 | Jac 对应 | Jac 源码 | 转换 | 数据库影响、机制与维度 |
| --- | --- | --- | --- | --- | --- |
| DT01 从 uidBean 确定用户，按账户筛持仓 | TradeAppServlet.java:146-166 dispatch，TradeDirect.java:1983-1985 getHoldingsForUserSQL | 已认证 Root 出发 | server.jac:20-26 get_holdings | Equivalent reformulation | Medium · 依赖改变。所选持仓在隔离实例内对应，关系边取代 account/profile 子查询，索引形态改变，语句数未必减少 〔1,2,4,14〕 |
| DT02 通知过滤器取关闭订单并可能写状态 | OrdersAlertFilter.java:35,59-96 doFilter，TradeDirect.java:694-723 getClosedOrders | 仅投资组合操作 | server.jac:20-46 PortfolioRead | Removed | High · 可能减负、依赖改变、机会改变。删除额外读写、事务及可能的失效边界，缩小非优化路径占比，不能外推完整页面收益 〔1,2,3,4,10,12,16,19〕 |
| DT03 持仓集合为空走提示分支 | TradeServletAction.java:435-459 doPortfolio | 无子节点时直接汇总空列表 | server.jac:20-25,41-46 finish | Preserved | Low · 无实质影响。相同空输入均不进入查价，提示文字不同 〔1,8,11〕 |
| DT04 每个持仓请求一次报价 | TradeServletAction.java:440-451 doPortfolio，TradeAction.java:454-467 getQuote | 逐 Holding entry 读 QuotedBy | server.jac:26-30 get_quote | Preserved | Low · 无实质影响。有效输入按出现次数读取，共用报价仍重复发起逻辑查找 〔1,9,14〕 |
| DT05 持仓已经包含 symbol，Direct 直接按主键查 | TradeDirect.java:796-811,1576-1579,1994 getQuote，Table.ddl:24-33,46-57,100 | 节点同时存 symbol 与到 Quote 的边 | server.jac:8-18,27-30，fixtures.py:17-25 | Modified | High · 可能增负、依赖改变、机会改变。应用本可用 symbol 集合批查，图化后先按源解析邻接再载入对象，增加可融合的寻址工作。不是上游新增一层业务判定 〔1,2,3,4,5,9,10,12,13,15,16,17〕 |
| DT06 默认 EJB Criteria 与 EAGER Quote，随后 find | TradeConfig.java:34-37，TradeSLSBBean.java:418-424,472-489，HoldingDataBean.java:65-74,151-156，daytrader-ee7-ejb/src/main/resources/META-INF/persistence.xml:32 | Off 按需图取数 | server.jac:23-30 | Modified | High · 可能增负、机会改变、净效应未知。移除持仓加载时满足报价关系的机会。若 provider 合并或复用，原执行会少发请求。是否发生未知 〔2,3,4,5,9,10,12,13,15,16〕 |
| DT07 每个 Direct 取数方法显式调用提交与释放 | TradeDirect.java:775-794,868-900 getQuote/getHoldings | 一次 walker 请求 | server.jac:20-46 PortfolioRead | Modified | Medium · 可能减负、依赖改变、净效应未知。未逐项复刻提交边界，可能减少控制消息，不能等同独立事务下的可见性 〔2,3,10,13,19〕 |
| DT08 非法 symbol 返回占位，Direct 无行可返回 null | TradeAction.java:458-465，TradeDirect.java:796-812 | 强制唯一报价且符号一致 | server.jac:27-30 get_quote，oracle.py:31-42 | Modified | Medium · 机会改变、净效应未知。异常域收紧，合法夹具没有该分支，缺失输入不等价 〔1,8,11,18〕 |
| DT09 JSP 先按 symbol 覆盖再逐行计算 | portfolio.jsp:168-193,225-230 | 按读取值立即累计整数分 | server.jac:31-45 finish | Simplified | Low · 无实质影响、净效应未知。静止价格、正整数数量下金额一致，应用计算时间位置改变，可重叠工作不同。并发改价或百分比输出不在等价域 〔9,13,19〕 |
| DT10 SQL 无显式排序，页面沿集合顺序 | TradeDirect.java:868-887,1983-1985，portfolio.jsp:175-189 | 按持仓 ID 排序后校验 | prepare.py:66-70 compare | Simplified | Low · 无实质影响。仅验证口径放宽，排序在计时外，未校验页面顺序 〔1,19〕 |
| DT11 建库随机持仓和符号 | TradeBuildDB.java:148-154，TradeConfig.java:65,81,394 | 固定 100 持仓与 50 报价 | fixtures.py:2-34 make_fixture | Modified | High · 可能增负、机会改变。超过原生成器默认上限，重复模式固定，增大可批量工作和重复对象复用，无法由此估算原始收益 〔1,2,3,7,9,10,11,12,13,15,16,17,18,19〕 |

## MRS · OpenMRS ｜ Java · 按发生次序展开成员

上游 [openmrs/openmrs-core@9119330f2d6f](https://github.com/openmrs/openmrs-core/tree/9119330f2d6fe27c7ca4a2881f749093a26efdbc)，Jac 业务提交 f5b07280ed06，J/conditional_business_suite/openmrs_concept_set。[参测副本](evidence/MRS/server.jac) · [预期输出](evidence/MRS/expected.json)。

**建议 B。** 可以将此例用于解释“先读成员，再根据子概念状态和已见集合决定是否进入下一层”。单独声称 OpenMRS 的每个成员都需要远程查询其子 ID，证据则不成立。本文引用基线为 openmrs/openmrs-core@9119330f2d6fe27c7ca4a2881f749093a26efdbc 和 J 的 f5b07280ed060d7196ccf60f6bb19bd4b7fdfc54。下文 Java 路径从该项目 api/src/main/java/org/openmrs 起算，资源从 api/src/main/resources 起算。

### 入口、语义与持久化路径

- **Source-confirmed**。入口是服务 API。ConceptService.java 实际位于 api/ConceptService.java:791–802，接受已解析的 Concept；接口声明调用前授权和返回列表的逐元素权限过滤。api/src/test/java/org/openmrs/api/ConceptServiceTest.java:1897–1907 展示服务用法，先取 id=1 的概念再调用展开，断言忽略顺序。不据此指定生产 HTTP 路由或宣称任意临床界面执行了该操作。安全拦截器实际启用、调用方和权限评估器的额外数据库工作未知。
- **Source-confirmed**。api/impl/ConceptServiceImpl.java:699–715、927–942 每次创建独立的 ID 集与结果列表。遇旧 ID 立即返回，新 ID 在查询前记入。每行读取目标 Concept，检查 getSet()，两条分支均追加，只有集合才在追加后递归。根即便是叶也查一次。回边目标和共享子集按出现次数保留，只有展开被去重。Concept.java:1631–1653 另有可排除退休成员的 getSetMembers 重载，此处未走该路径。
- **Source-confirmed**。上述调用经 getConceptSetsByConcept 转给 api/db/hibernate/HibernateConceptDAO.java:866–875。当前 Session 上用 CriteriaQuery 选 ConceptSet，按父集合对象等值限制，sortWeight 升序，不显式 fetch join、IN 合并、递归 SQL 或设为可缓存查询。输出顺序依赖每个层级的排序及递归返回点。ConceptSet.java:33–61、99–100 映射 concept_set 表，父 concept_set 和子 concept_id 都在成员行，均为 LAZY、非空的多对一。**整批直接子 ID 在关系模型中同一条成员查询就可得到**，实体 API 没有显式为每行查第二条边；子 is_set 仍可能需要从缓存或 SQL 取回。
- **Source-confirmed / Inferred**。hibernate.cfg.xml:23 引入 org/openmrs/api/db/hibernate/Concept.hbm.xml:18–20、41、84–90、118、135，含 Concept 批大小 25、读写缓存、lazy 集合与子类映射。ConceptSet 类自身也标 25。不要把这些写成每 25 次 DAO 递归自动合并，也不能按成员数整除 25 推出 SQL 次数。父成员由显式 Criteria 取，未使用映射集合的统一懒加载。Concept.java:297–299 读取布尔字段时代理可能初始化，是否批取取决于 Session 中待载入实体、关联类型和缓存。hibernate.default.properties:32–45 默认开启二级缓存和查询缓存功能，Infinispan 对 Concept 指定容量 10000。api/db/hibernate/HibernateSessionFactoryBean.java:128–179 允许覆盖默认值。启用功能不保证本条 Criteria 缓存命中。**Unknown**。未经原系统 SQL trace 无法定量还原 JOIN、批量、会话复用、跨请求缓存和查询总量。

### Jac Off、数据与反事实

- **Source-confirmed**。app/server.jac:8–38 在 Concept 入口调用普通递归 expand，无子 visit。每个新集合先查 HasMember，应用端按整数权重排序，再为每行单查 MemberConcept，要求唯一目标。见到子节点才知是否递归。先追加再递归与 Java 一致，合法域限定非空布尔、稳定唯一键、权重无并列。输出仅保留键序列和诊断。app/native_suite.py:10–23 按节点再边导入，27–55 的物理核验与业务读取分开。prepare.py:35–55 使用 oracle.py:5–48 的迭代事件栈，测试 test_suite.py:23–60 包括重复、环、退役、排序和丢失成员。校验的是迁移契约，未以 OpenMRS 实例对照执行。
- **Dynamically verified（仅离线夹具）**。用 Python 读取 fixtures.py 的 make_fixture('larger',42)，与本轮 dataset/fixture.json 解析结果相同；validate_fixture 通过，逐项 reference 与 evidence/MRS/expected.json 相等。fixtures.py:5–37 生成 255 个非空集合、一个空集合、510 个叶子；最后一个集合附加到 set:1、set:0 与空集的三条关系。打乱物理导入顺序没有打乱排序后的查询模式。根、共享入口、叶子的“已展开键数 / 成员行数”依次为 256/767、127/380、1/0。根返回 767 次出现但只有 766 个不同键。共享和回边集中于末端，根调用只有两次已见集合早退，seen 生效的存在性不能外推为复杂共享图上的表现。
- **Inferred，经既有 Jac 计数交叉检查**。在上述输入及全可见假设下，两个程序均需 384 次成员列表请求。Jac 另有 1,147 次成员到子概念的逻辑关系查找，占 1,531 次关系读取约 75%。该比例按逻辑访问算，绝不能解读为移植多出了等量物理 SQL 或该比例的加速。Full19 的 results-s4/exchanges.csv 中 jac-off 恰有 1,531 次 ID 类、1,539 次对象类、24 次控制类交换。应以同一成员行直接给出子 ID、再按可用 ID 批量取子属性作为敏感性对照，保留递归、顺序和 seen。若要与上游比数据库工作，需再记录相同字典下 Hibernate 冷暖 SQL。

### 五维评价与调查清单

| 维度 | 等级 | 依据 |
|---|---|---|
| Business logic fidelity | High | 限全可见有序成员投影，重复返回与过滤规则相符 |
| Control-flow fidelity | High | 成员遍历、递归时点和已见返回对齐 |
| Data-dependency fidelity | Moderate | 子状态决定递归保留，但 FK 经额外图边获得 |
| Database access fidelity | Low | 成员到目标 ID 的二跳、载荷拆分与 ORM 批取和缓存差异 |
| Optimization opportunity fidelity | Moderate | 跨层发现真实，层内合并空间对图表示敏感 |

- [x] 固定版本服务、DAO、映射和缓存配置；迁移调用、夹具、oracle、已归档 Off 对照。
- [ ] 未部署 OpenMRS。授权过滤、生产入口分布、真实图的共享率及 Hibernate SQL 和命中率待证。

### 逐项对应与影响

| 上游逻辑 | 上游源码 | Jac 对应 | Jac 源码 | 转换 | 数据库影响、机制与维度 |
| --- | --- | --- | --- | --- | --- |
| MRS01 服务参数为已解析 Concept | api/src/main/java/org/openmrs/api/impl/ConceptServiceImpl.java getConceptsByConceptSet:709–715 | 从给定概念目标启动 | fixtures.py operations:35–37, app/server.jac read:34–38 | Equivalent reformulation | Low · 无实质影响。输入已知，二者均从该概念开始。调用前按 ID 解析的成本在服务语义范围外。 〔1,4,14〕 |
| MRS02 前置检查与返回权限过滤 | api/src/main/java/org/openmrs/api/ConceptService.java getConceptsByConceptSet:791–802 | 只校验全可见字典输出 | app/server.jac read:34–38, prepare.py compare:52–55 | Removed | Uncertain · 可能减负、净效应未知。省去潜在的权限读取和结果裁剪。若调用被拒则原本连展开也不会发生。后置过滤本身不能剪去已完成的展开。 〔1,2,3,8,11,13,19〕 |
| MRS03 按 ID 记忆已展开集合 | api/src/main/java/org/openmrs/api/impl/ConceptServiceImpl.java explodeConceptSetHelper:927–942 | 按字符串唯一键去重 | app/server.jac ConceptSetRead.expand:18–22 | Equivalent reformulation | Low · 无实质影响。根即使无成员仍查一次；遇环和共享子集时均在读取成员前早退。 〔1,6,8,9,11〕 |
| MRS04 按单个父概念请求成员列表 | api/src/main/java/org/openmrs/api/db/hibernate/HibernateConceptDAO.java getConceptSetsByConcept:866–875 | 每个新入口查 HasMember | app/server.jac ConceptSetRead.expand:19–23 | Preserved | Low · 无实质影响。未把上游整树批读拆为按层单读。这里对齐的是发起列表读取的次数。 〔1,4,5,6〕 |
| MRS05 数据库按 Double 权重排序 | api/src/main/java/org/openmrs/api/db/hibernate/HibernateConceptDAO.java getConceptSetsByConcept:866–875; api/src/main/java/org/openmrs/ConceptSet.java:33–61,99–100 | 取回后按无并列整数排序 | app/server.jac ConceptSetRead.expand:22–23, oracle.py validate_fixture:18–25 | Modified | Medium · 净效应未知。唯一次序保留，排序成本从数据库移到客户端；有并列时不保证递归顺序。 〔5,8,13,18,19〕 |
| MRS06 成员行携带子 FK，实体可懒加载 | api/src/main/java/org/openmrs/ConceptSet.java:33–61,99–100 | 成员节点后另查 MemberConcept 边 | app/server.jac ConceptSetRead.expand:24–27, fixtures.py member:15–19 | Modified | High · 可能增负、依赖改变、机会改变。原本可由成员行交付的一组 ID 变成每成员一条新关系查找，使串行发现更细、层内融合更有价值。 〔1,2,3,4,5,6,7,9,11,12,13,14,15,16,17,19〕 |
| MRS07 Concept 可批取、二级缓存或 Session 复用 | api/src/main/resources/org/openmrs/api/db/hibernate/Concept.hbm.xml:18–20,84–90; api/src/main/resources/hibernate.default.properties:32–45 | 仅有 Jac 物化与本机缓存路径 | app/server.jac ConceptSetRead.expand:22–30 | Removed | High · 可能增负、机会改变、净效应未知。移植没有沿用 Hibernate 缓存层及批量策略。若上游代理能成批命中，逐行取对象的可节省成本会缩小，实际命中率未知。 〔2,3,9,10,12,13,15,16,17〕 |
| MRS08 读取子 set 标志，按发生顺序追加并递归 | api/src/main/java/org/openmrs/api/impl/ConceptServiceImpl.java explodeConceptSetHelper:927–942 | 追加键后按 is_set 递归 | app/server.jac ConceptSetRead.expand:27–30 | Preserved | Low · 无实质影响。合法布尔输入上，返回发生次数、非退休过滤和 DFS 顺序一致。 〔4,5,6,8,9,11,14〕 |
| MRS09 返回 Concept 列表，存在名称、描述和子类映射 | api/src/main/resources/org/openmrs/api/db/hibernate/Concept.hbm.xml:65–80,118–135; api/src/main/java/org/openmrs/api/impl/ConceptServiceImpl.java explodeConceptSetHelper:927–942 | 只返回键，不建完整概念对象 | app/server.jac:8–9,34–38 | Simplified | Medium · 可能减负、净效应未知。缩窄对象可能减小传输和物化。名称和描述可懒加载，不能假定本 API 每次都查询。 〔2,3,10,12,13,19〕 |
| MRS10 服务不返回调试轨迹 | api/src/main/java/org/openmrs/api/impl/ConceptServiceImpl.java explodeConceptSetHelper:927–942 | 附加展开键、成员键与计数 | app/server.jac ConceptSetRead.expand:21,28,34–38 | Added | Low · 无实质影响。使用已读字段，增加应用计算和 HTTP 体积，未识别额外关系读取。 〔1,19〕 |
| MRS11 允许调用方选择任意概念 | api/src/main/java/org/openmrs/api/ConceptService.java getConceptsByConceptSet:791–802 | 固定二叉主干与三种入口 | fixtures.py make_fixture/operations:5–37 | Added | High · 机会改变、净效应未知。固定深度和共享位置使跨次分支统计稳定；生产分布不明。 〔4,5,6,7,8,9,10,11,12,13,15,16,17,18,19〕 |

## KC · Keycloak ｜ Java · 自定义属性解析

上游 [keycloak/keycloak@632f214aa2d6](https://github.com/keycloak/keycloak/tree/632f214aa2d668e8b59920c3dfcc449da68254a4)，Jac 业务提交 f5b07280ed06，J/conditional_business_suite/keycloak_attribute_inheritance。[参测副本](evidence/KC/server.jac) · [预期输出](evidence/KC/expected.json)。

**建议 B。** 真实的属性解析子程序。有条件的向上访问成立，但“本地没有值”常由对象或缓存决定，Java 也已经知道父组 ID。Jac 中大量属性边和父边查询、特别深的组链和固定命中位置，不能推广到一般 Keycloak 登录。版本为 keycloak/keycloak@632f214aa2d668e8b59920c3dfcc449da68254a4 和 J 的 f5b07280ed060d7196ccf60f6bb19bd4b7fdfc54。使用 AttributeRead 的普通递归版，不是另一个 keycloak_attribute_visit 变体。

### 调用链与生效条件

- **Source-confirmed**。一个具体调用点是 services/src/main/java/org/keycloak/protocol/oidc/TokenManager.java:828–836 的 transformAccessToken。只有启用对应 mapper 且允许写入此类 token 时，经同目录 mappers/AbstractOIDCProtocolMapper.java:89–98、156–159 委托给 UserAttributeMapper.java:96–104 的 setClaim。它从会话拿用户，从配置拿属性名和 aggregateAttrs，解析后再交给 mapClaim。本例止于属性收集，五种输入也不代表一次真实签发会执行五次调用。
- **Source-confirmed**。server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java:616–645。用户本地非空且不聚合直接返回列表；否则迭代组，组属性先转集合，值为空或要求聚合才在有父组时递归。非聚合通过 findFirst 取首个非空组结果，聚合遍历所有链并合并用户和祖先值。没有全局 seen 去除共享祖先。求值与取数应分开：即使首组命中，组流的排序也可先加载全部直接组。
- **Source-confirmed**。以下 JPA 指 model/jpa/src/main/java/org/keycloak/models/jpa，缓存指 model/infinispan/src/main/java/org/keycloak/models/cache/infinispan。JPA UserAdapter.java:276–287、378–392、410–416 对自定义属性遍历用户属性集合，非命中再以用户过滤 USER_GROUP_MEMBERSHIP，显式只选 groupId。JPA entities/UserGroupMembershipEntity.java:52–64 给出键。无搜索、无分页时 JpaRealmProvider.java:569–609 走按 ID 映射模型再按组名排序的分支；带搜索等其他分支有 ID 集合查询，不能套用到当前路径。GroupAdapter.java:244–247 对属性集合按名过滤，86–94 将顶层哨兵转空，否则用已有 parentId 找父模型。RealmAdapter.java:1847–1849 委托 group provider，JpaRealmProvider.java:511–516 走 em.find 并校验 realm。entities/GroupEntity.java:45–76 记录名称、PARENT_GROUP、realm 和一对多属性；entities/UserEntity.java:99–102 的属性集合为 SELECT 抓取，批大小 20。集合上按名过滤不等于 SQL 按名过滤，也不能断言每个 group 都有一次数据库读取。对用户单体夹具，跨用户批量配置未必产生可见效益。
- **Source-confirmed**。services/src/main/java/org/keycloak/services/DefaultKeycloakSession.java:290–292 和 model/storage-private/src/main/java/org/keycloak/storage/datastore/DefaultDatastoreProvider.java:145–153、174–181、208–212 显示默认提供器优先取可用的 CacheRealmProvider 和 UserCache。否则调用存储管理器，例如同模块 storage/GroupStorageManager.java:47–56、98–100 区分本地与外部 ID。Quarkus 的 quarkus/runtime/src/main/resources/cache-ispn.xml:26–39 为 realms 和 users 声明本地缓存。缓存 RealmCacheSession.java:953–974 先查组，缺失或失效才委托，另有受管对象复用。entities/CachedGroup.java:48–57、64–65 保存父 ID 和延迟属性映射；entities/CachedUser.java:66–75 缓存自定义属性和组 ID，DefaultLazyLoader.java:40–46 在首次需要时取值并保留。缓存 GroupAdapter.java:141–145、212–221 和 UserAdapter.java:230–233、419–446 可从缓存取值、组 ID 和父 ID。缓存用户路径还过滤 REALM 组并按名排序。
- **Unknown**。原应用没有在此部署。无法确认具体服务使用哪个 provider、每次缓存命中、SQL 生成与物理交换。对缓存命中场景，上游每一层虽有依赖，附加数据库成本可能很低。不能把组深度乘以固定常数估算原生 SQL。

### Jac Off、反例与适用域

app/server.jac:16–68 从 UserAccount 出发，用户和组都通过以 name 为条件的 HasAttribute 关系表达式读取属性。用户无条件先查本地，该分支直接返回时保留重复值及 position 顺序。其余请求取所有直接组，按 port_order 顺序调用 group_values。每到一组，先查属性；aggregate 为真时属性命中也继续，否则只有未命中时继续。若 parent_key 非空则另查 ParentGroup，同时检查唯一性和键一致。父 ID 的业务依赖是真实的，但重新查出父端点是图表示增加的一步。命中条件依赖属性值集合，沿父链递归不是每次调用都必然发生。父外键、成员顺序与无环性由 oracle.py:5–31 校验，迭代实现 oracle.py:34–61 给出诊断和应答，prepare.py:35–55 比对完整结果。test_suite.py:10–47 有近端、远端、缺失、重复、聚合和非法父链测试。

**Dynamically verified（离线）**。fixtures.py:5–45 的 larger、seed 42 与参测 JSON 解析结果相等，五份 oracle 等于 evidence/KC/expected.json。8 条各有 48 个私有组的父链共享一个根。local、near、distant、absent、aggregate 的组进入数依次为 0、2、49、392、392，父边读取数为 0、1、48、384、384。对应组属性读 835、父读 817、用户属性读 5、成员列表读 4，共 1,661 个逻辑关系访问。Full19 的 results-s4/exchanges.csv 中 jac-off 是 1,647 次 ID 类、840 次对象类和 40 次控制交换。14 的差额与两次全扫描各七次重复根访问相符；仅凭总量不能证明这 14 次的具体缓存键。

**Source-confirmed / Inferred**。移植的注释将组顺序笼统称作未规定；已查到的两个具体 Java 路径都有名称排序（另见 server-spi/src/main/java/org/keycloak/models/GroupModel.java:188）。夹具未提供真实名称。升序 port_order 可以表示一个合理的名称排序，不能证明与任何具体部署一致。在内存中重建上述夹具后，仅对每个 Group 令 port_order = 8 − 原值，通过 validate_fixture，再跑 oracle.reference 的 near 操作，返回值仍为 first-parent，但组进入数由 2 变为 345，父读由 1 变为 337。**这是离线次序敏感性试验，未测 SQL 或延迟**。多个候选组具有不同值时，排序还可能改变结果。分支位置固定、长链占主导，使继续向上的经验比例很高，但不足以推断真实组织层级或 learned 与 constant-one 的普遍优劣。

### 五维评价与调查清单

| 维度 | 等级 | 依据 |
|---|---|---|
| Business logic fidelity | High | 限单域普通组与自定义字符串属性，优先级、重复、本地与继承投影保留 |
| Control-flow fidelity | Moderate | 递归、首个非空与聚合保留，探测次序由人为排序代理指定 |
| Data-dependency fidelity | Moderate | 空值、父标识和组链依赖保留，父边新增关系发现 |
| Database access fidelity | Low | 缓存层、父键直取、集合加载和属性过滤位置有重要差别 |
| Optimization opportunity fidelity | Low | 长串的关系读和物理代价高度依赖图映射、缓存与刻意固定的层级 |

- [x] 追踪 OIDC 映射、用户/组解析器、JPA 查询与缓存层；复核实际夹具与顺序敏感性。
- [ ] 需要真实名称、用户组层级分布、冷热缓存 SQL trace。若主张排序普适性，至少加入多组冲突和同值不同顺序试验。

### 逐项对应与影响

| 上游逻辑 | 上游源码 | Jac 对应 | Jac 源码 | 转换 | 数据库影响、机制与维度 |
| --- | --- | --- | --- | --- | --- |
| KC01 OIDC 调用方读取会话与配置，再映射 claim | services/src/main/java/org/keycloak/protocol/oidc/mappers/UserAttributeMapper.java setClaim:96–104 | 固定用户，属性名和聚合标志直接传入 | fixtures.py operations:41–45, app/server.jac AttributeRead.read:37–40 | Simplified | Medium · 可能减负、净效应未知。跳过会话、其他 mapper 与配置加载，减少潜在无关读取，也失去同次签发复用。 〔1,2,3,9,10,13,14,19〕 |
| KC02 用户本地非空且不聚合返回列表 | server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java resolveAttribute:624–632 | 按行位置返回列表含重复值 | app/server.jac AttributeRead.read:38–54 | Equivalent reformulation | Low · 无实质影响。按声明行序可保持重复与提前返回。不能保证上游持久化后的列表顺序。 〔8,9,19〕 |
| KC03 内建字段走直接属性访问 | model/jpa/src/main/java/org/keycloak/models/jpa/UserAdapter.java getAttributeStream:276–287 | 限定为自定义属性 | fixtures.py operations:41–45 | Removed | Medium · 机会改变、净效应未知。未混入可直接从用户对象获得的字段，使结果只适用于自定义属性。 〔1,3,4,8,15,16,17〕 |
| KC04 读取成员 ID 流并按 ID 装配 | model/jpa/src/main/java/org/keycloak/models/jpa/UserAdapter.java createGetGroupsQuery:378–392, getGroupsStream:410–416 | MemberOf 关系得到直接组 | app/server.jac AttributeRead.read:55–57 | Equivalent reformulation | Medium · 净效应未知。直接组集合一次取得后才逐组解析；上游模型层可按 ID 复用，Jac 通过关系查询和对象物化，成本方向不确定。 〔1,2,3,4,7,10,11,12,15〕 |
| KC05 按组名排序，缓存路径还过滤 REALM 组 | model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java getGroupsStream:569–608; model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/UserAdapter.java getGroupsStream:419–446 | 不设组类型，预设 port_order | app/server.jac AttributeRead.read:55–62, fixtures.py make_fixture:7–17 | Modified | High · 可能增负、可能减负、依赖改变、机会改变。排序改变首次命中的位置，可能改变短路前检查的整条链数量甚至值。无跨域或组织组。 〔1,2,3,4,5,6,7,8,9,10,11,12,13,16,17,18,19〕 |
| KC06 用户、组对象的属性集合内按名筛选 | model/jpa/src/main/java/org/keycloak/models/jpa/UserAdapter.java getAttributeStream:276–287; model/jpa/src/main/java/org/keycloak/models/jpa/GroupAdapter.java getAttributeStream:244–247 | 具名 HasAttribute 读取，属性是图节点 | app/server.jac AttributeRead.group_values:21–25, read:37–44 | Modified | High · 可能增负、可能减负、机会改变。按名限制可减少无关对象，空属性仍可能产生关系请求。失去一次装载属性集合后跨名称复用，能否下推和净收益依运行时。 〔1,2,3,7,8,9,10,11,12,13,15,16,17,19〕 |
| KC07 非聚合命中即停，聚合向祖先求并 | server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java resolveAttribute:616–645 | 递归合并并在非聚合时首个命中退出 | app/server.jac AttributeRead.group_values:21–34, read:57–64 | Preserved | Low · 无实质影响。父链仍由结果控制。共享祖先不做全局业务去重，组结果集合化。 〔4,5,6,8,9,14,18〕 |
| KC08 组已含父 ID，直接查父模型 | model/jpa/src/main/java/org/keycloak/models/jpa/GroupAdapter.java getParent:86–94; model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java getGroupById:511–516 | 先看 parent_key，再查 ParentGroup，复核目标 | app/server.jac AttributeRead.group_values:26–32 | Modified | High · 可能增负、依赖改变、机会改变。每个实际父跳增加一次关系端点查找。发现父 ID 本来无需查边，加载父模型仍有必要且可能命中缓存。 〔1,2,3,4,5,9,10,12,13,14,15,16,17〕 |
| KC09 缓存组对象、父 ID 和延迟属性 | model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/RealmCacheSession.java getGroupById:953–974; model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/entities/CachedGroup.java:48–65; model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/DefaultLazyLoader.java get:40–45 | 未移植 Keycloak 模型缓存，仅依赖 Jac 运行时 | app/server.jac AttributeRead.group_values:21–34, read:37–64 | Removed | High · 可能增负、机会改变、净效应未知。暖缓存可能直接满足组与属性，逐层链的外部 SQL 代价未知。不能由逻辑读取推算缓存命中。 〔2,3,5,9,10,12,13,15,16,17,19〕 |
| KC10 返回解析出的 Collection | server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java resolveAttribute:616–645 | 集合排序成列表，附组访问、父访问和用户属性轨迹 | app/server.jac AttributeRead.read:48–66, group_values:22–27 | Added | Low · 无实质影响。不额外查边，增加应用计算与序列化量；HTTP 时间含这些工作。 〔19〕 |
| KC11 父组与域由 provider 管理 | model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java getGroupById:511–516; model/jpa/src/main/java/org/keycloak/models/jpa/entities/GroupEntity.java:45–76 | 在导入前校验树、外键一致性 | oracle.py validate_fixture:5–31, app/server.jac AttributeRead.group_values:26–31 | Simplified | Medium · 净效应未知。合法单域无环图上可比，不覆盖失效、并发删除、联邦存储或非法父链访问。 〔1,4,5,6,8,11,14〕 |
| KC12 层数和命中位置由数据与名称决定 | server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java resolveAttribute:616–645 | 8 条深 48 的链，五个固定请求 | fixtures.py make_fixture/operations:5–45 | Added | High · 机会改变、净效应未知。大部分进入点在长链上，近端固定命中首组；固定请求在预热和测试中重复，真实分布未知。 〔1,2,3,4,5,6,7,8,9,10,11,12,13,15,16,17,18,19〕 |

## ERP · ERPNext ｜ Python · 子装配单位工序成本

上游 [frappe/erpnext@377d04a36ce3](https://github.com/frappe/erpnext/tree/377d04a36ce3e5f779d32641b709ebefe7a4ddc0)，Jac 业务提交 8c5efdfc7606，J/conditional_business_suite/erpnext_cost_rollup。[参测副本](evidence/ERP/server.jac) · [预期输出](evidence/ERP/expected.json)。

**建议 C，限定为数值内核时可按 B 披露。** 有真实递归，且对当前数值域有独立算术证据。要称作有效的 ERPNext 生产单据负载，需先修正零数量和目标键表达。下文 BOM 指物料清单，单位工序成本不等于完整 BOM 总成本。

### 入口、条件和存储

**Source-confirmed。** frappe/erpnext@377d04a36ce3e5f779d32641b709ebefe7a4ddc0。以下简写对应 erpnext/manufacturing/doctype/work_order/work_order.py、erpnext/stock/doctype/stock_entry/stock_entry.py 和 erpnext/manufacturing/doctype/bom/bom.py。公开方法 work_order.py:2076–2130 make_stock_entry 查工单与仓库、验读权限，构造库存单并调用 get_items。stock_entry.py:3378–3403,3504–3512 在 Manufacture 工单路径调用 add_additional_cost。bom.py:1490–1527,1540–1577 另查公司科目、非库存物料与设置。stock_entry.py:4939–4966 get_operating_cost_per_unit 只有工单、BOM、多级标志及制造设置均匹配才选择相关递归分支；另有按工序实际或计划成本、直接用 BOM 基础成本的分支。此处确认源码调用路径，未在 Frappe 部署验证工单文档作为 get_cached_value 的实参在特定环境下能否走通。

**两个误判需排除。** bom.py:816–841 已计算本级 operating_cost，:961–994 也维护 exploded_items。非库存成本分支 :1507–1521 使用展开行和 IN 查询。但 :1843–1863 明确将初始值加在递归返回值上，递归读取缓存的本级 operating_cost、quantity，然后以 parent、parenttype、docstatus 和非空 bom_no 过滤 BOM Item。一次返回该父项的所有合格子 BOM 键和 stock_qty，按键递归，返回后缓存单位成本。没有证据显示该子函数直接读取持久化的跨层单位成本，亦不能将相邻分支的批量查询归给它。

**框架参考，部署 Unknown。** pyproject.toml:32 只给 Frappe 范围，取兼容下界 v15.111.0@82b27f94682a4cab673ad4259b7eb49b2a994b04，见 upstream/ERP/reference-frappe-v15.111.0/frappe。__init__.py:1185–1224,1245–1258 以文档键找缓存再取字段，utils/redis_wrapper.py:74–105 先看本地缓存再读 Redis。未命中时 model/document.py:154–207 会装载文档及非虚拟子表，实际传输可能远多于两个字段。相反，__init__.py:2028–2055 的 get_all 关闭权限过滤、默认不分页，进入 model/db_query.py:226–261 的 SQL 构造，并非直接复用缓存文档中的 items。未测冷暖文档缓存、单据权限、后台缓存失效或实际数据库配置，静态函数次数不代表 SQL 次数。

### Jac Off、有效性和小型复核

app/server.jac:12–34 中 CostRollup 启动 CostCollect。BOM entry 先按 key 去重，记本级成本和数量，再读有效 BOMItem。item entry 经 SubAssembly 要求一个子 BOM，存下父子和权重后继续 visit。app/assemble.py:4–29 以待决子项集合做自底向上的计算，重复贡献仍逐行算。请求内有序组装在 HTTP 内完成。与上游交错递归不同，这里分开了依赖采集和数值计算，改变了跨过程边界、持有的数据量、可融合范围和可重叠的计算。oracle.py:4–34 要求编号递增的 DAG，以编号逆序求值，prepare.py:30–36 使用浮点容差。

**Dynamically verified（离线函数复核）。** 运行 python3 -B workload-fidelity-audit/upstream/ERP/audit_arithmetic.py，结果见同目录 arithmetic.json。对实际绑定 fixture 取出上游原文件两个函数的 AST，用内存投影替代 get_all 与 get_cached_value，仅在当前有限数字域用 float 代 flt。与参测 assemble.py 及 expected.json 三者逐项相等。未运行上游服务或数据库。并独立按 Full19 results-s4/graph/input.jsonl.gz 的 erpnext_cost_rollup.events 操作序号、行号复核 Jac 已存逻辑轨迹。

| 请求及起点 | 单位成本含初始值 | 上游内存替身 get_all 次数 | 返回子行 | Jac 第17行 HasItem | Jac 第22行 SubAssembly |
|---|---:|---:|---:|---:|---:|
| root，bom:0 | 734.484375 | 255 | 380 | 255 | 380 |
| subassembly，bom:1 | 250.734375 | 128 | 189 | 128 | 189 |
| leaf，bom:6 | 156.875 | 63 | 92 | 63 | 92 |

**Inferred。** 661/1107 次关系 Access 对应子行转目标。上游已随行给出 bom_no，仍需获得目标的成本字段并查询其成员。Jac 在子对象上执行 seen 前就已查 SubAssembly，尤其共享目标即使已访问，其他 item 仍重复解引用。不能把这 661 次全部当作新增 SQL，也不能忽略冷 Frappe 文档可能更重。

**夹具真实性。** fixtures.py:4–21 建 255 个 BOM，254 条二叉子项加 126 条共享叶关系，还插入 254 条草稿干扰行。第三个操作名 leaf 不符当前规模，其实际访问 63 个 BOM。14 个 BOM 包括根的 quantity 为零。虽然数值函数 :1852 明确回退 1，但 BOM.validate :255–263 调 validate_main_item :626–638，会拒绝此值。validate_materials :708–719 也要求物料行。投影只需要递归涉及的子装配，不能由投影中没有普通物料行断言上游真实单据也没有。建议将零数量保留在异常测试，主数据改成正数，改正第三个操作名；另测外键随行、先查 memo 再加载子对象的对照。

| 维度 | 评级 | 证据 |
|---|---|---|
| Business logic fidelity | High | 只限递归单位成本函数，算术、权重及请求内复用得到核实 |
| Control-flow fidelity | Moderate | 先遍历后拓扑聚合，外部条件预选 |
| Data-dependency fidelity | Moderate | 真有层级发现，子键取法和去重时点变化 |
| Database access fidelity | Low | 文档缓存与子表行投影被替换，新增逐行目标关系 |
| Optimization opportunity fidelity | Low | 两阶段执行使读取更规整，单独目标跳和共享叶放大潜在分组空间 |

**核查清单。** 已查制造入口、前置条件、展开表、缓存参考、物料字段、有效域、共享、去重、算术和现有访问轨迹。Unknown 为真实制造配置、上游查询与缓存命中、实际单据分布、缩短目标链后的收益。现有 Jac 内部比较可保留；若更改模型或主夹具，重测该应用涉及的组别和指标。

### 逐项对应与影响

| 上游逻辑 | 上游源码 | Jac 对应 | Jac 源码 | 转换 | 数据库影响、机制与维度 |
| --- | --- | --- | --- | --- | --- |
| ERP01 工单权限及制造任务触发库存单构造 | erpnext/manufacturing/doctype/work_order/work_order.py:2076–2130 make_stock_entry；erpnext/stock/doctype/stock_entry/stock_entry.py:3378–3403,3504–3512 get_items | 请求已指定起始 BOM | app/server.jac:29–34 CostRollup.read；fixtures.py:20–21 operations | Removed | Medium · 可能减负、依赖改变。不读取工单、仓库、制造设置与上游权限数据，失去 BOM 键的发现路径，只能代表内核调用。 〔1,2,3,4,5,8,11,12,13,14,19〕 |
| ERP02 制造设置及工单多级标志决定递归与否，否则可走实际或计划成本分支 | erpnext/stock/doctype/stock_entry/stock_entry.py:4939–4966 get_operating_cost_per_unit | 每个请求都选择递归工序成本 | app/server.jac:29–34 CostRollup.read | Simplified | High · 机会改变、可能增负。预选昂贵分支使每次均有遍历机会，不能把内核收益推广为所有制造操作的平均收益。 〔1,2,3,4,5,6,7,8,11,12,14,16,17,18〕 |
| ERP03 公司科目、展开材料和 IN 查询用于相邻非库存成本项 | erpnext/manufacturing/doctype/bom/bom.py:1490–1527 add_additional_cost / add_non_stock_items_cost | 不构造库存单其余成本项 | app/server.jac:29–35 CostRollup；app/assemble.py:29 | Removed | Medium · 可能减负、机会改变。省去原有批处理与其他读取，改变端到端分母。不能说当前递归函数以逐项读取替代了这个 IN。 〔1,2,3,11,12,13,14,15,19〕 |
| ERP04 本级 operating_cost 和 quantity 已给定，单位成本有零值回退 | erpnext/manufacturing/doctype/bom/bom.py:816–841 calculate_op_cost；1847–1853 _get_unit_operating_cost | BOM 节点自带同名字段，quantity 或 1 | app/server.jac:3,15–16 CostCollect.bom；app/assemble.py:20–21 | Preserved | Low · 无实质影响。移植没有把本级已存成本改成重新查询工序明细，限定有限数值输入。 〔1,4,19〕 |
| ERP05 文档缓存以 BOM 名查找，可能从本地或 Redis 返回，也可能整单加载子表 | erpnext/manufacturing/doctype/bom/bom.py:1851；reference-frappe-v15.111.0/frappe/__init__.py:1185–1224,1245–1258 get_cached_value；reference-frappe-v15.111.0/frappe/model/document.py:154–207 load_from_db | 已定位 BOM 上取属性，保留 Jac 原生缓存，不复制 Frappe 文档缓存 | app/server.jac:12–16 CostCollect.bom；fixtures.py:18 make_fixture | Modified | High · 可能增负、可能减负、净效应未知。暖文档可能省库查询，冷文档可能加载更宽的行和多个子表。未部署该参考框架，不能断言冷热净效应。 〔1,2,3,5,9,10,11,12,13,15,16,17,19〕 |
| ERP06 按父项、父类型、提交状态和非空子键一次取一批子行 | erpnext/manufacturing/doctype/bom/bom.py:1855–1859 _get_unit_operating_cost；reference-frappe-v15.111.0/frappe/__init__.py:2033–2055 get_all | HasItem 与目标类型表示归属，按 docstatus 过滤，夹具要求唯一孩子 | app/server.jac:17–23 CostCollect.bom / item；oracle.py:4–18 validate_fixture | Equivalent reformulation | Medium · 依赖改变。限定有效子键时保留逐父集合而非逐行筛选；无子键的普通材料不在此投影中，无法说明其占比和过滤代价。 〔1,4,7,8,12,13,15〕 |
| ERP07 子键与 stock_qty 在同一行返回，递归先查按键记忆表 | erpnext/manufacturing/doctype/bom/bom.py:1847–1862 _get_unit_operating_cost；erpnext/manufacturing/doctype/bom_item/bom_item.json:78–86,157–163 | 每个有效 item 再查一次 SubAssembly 目标，之后才可用 BOM 的 seen | app/server.jac:12–14,21–26 CostCollect.item | Added | High · 可能增负、依赖改变、机会改变。子键解析变成新的关系跳，共享子项也需逐入边查询；上游仍可能需要未缓存的目标载荷。不能把新增关系次数等同新增 SQL。 〔1,2,3,4,5,6,9,10,11,12,13,14,15,16,17〕 |
| ERP08 递归返回时保存 memo，各贡献按 stock_qty 乘子成本 | erpnext/manufacturing/doctype/bom/bom.py:1847–1863 _get_unit_operating_cost | 入口按 key 去重，先批量收集，按依赖集合拓扑算一次成本，逐行计贡献 | app/server.jac:9–34 CostCollect；app/assemble.py:11–29 assemble | Modified | High · 依赖改变、机会改变。DAG 数值依赖保留，返回时的计算与读交错被拆开，调整调度、局部性、计算重叠与融合难度。环在组装阶段报错。 〔4,5,9,10,11,14,15,16,17,19〕 |
| ERP09 子项查询未显式指定顺序，框架可按元数据排序 | erpnext/manufacturing/doctype/bom/bom.py:1855–1860；reference-frappe-v15.111.0/frappe/model/db_query.py:1140–1175 set_order_by | 纯组装按 position 排序 | app/assemble.py:22–23 assemble；prepare.py:30–35 compare | Modified | Low · 净效应未知。不决定哪些子项被读取。易变的是求和顺序、排序负担和微小浮点差，不能据此保证任意输入逐位一致。 〔9,10,19〕 |
| ERP10 顶层额外成本加单位成本 | erpnext/manufacturing/doctype/bom/bom.py:1843–1844 get_op_cost_from_sub_assemblies | initial_cost 只在根结果上加一次 | app/assemble.py:29 assemble；app/server.jac:29–34 CostRollup.read | Equivalent reformulation | Low · 无实质影响。纯数值参数域内公式相同，非零初值用于测试通用函数，所查生产调用使用默认零。 〔19〕 |
| ERP11 BOM 文档校验拒绝零数量 | erpnext/manufacturing/doctype/bom/bom.py:255–263 validate；626–638 validate_main_item | 每 19 个编号之一设为零，包括根 | fixtures.py:4–6 make_fixture；app/assemble.py:20–21 | Modified | Medium · 无实质影响。改变正常生产录入的合法性和成本数值。该函数未用成本值决定后续访问，因此固定拓扑时不会仅因回退使遍历增大。 〔4,8,19〕 |
| ERP12 任意合格 DAG 可按子键复用单位成本，未给业务分布 | erpnext/manufacturing/doctype/bom/bom.py:1847–1863 _get_unit_operating_cost | 二叉骨架、同一共享叶、多条草稿及固定根、子树、名为 leaf 的非叶起点 | fixtures.py:4–21 make_fixture / operations | Added | High · 机会改变、净效应未知。规则共享与重复输入提高路径重复性。高扇入既可放大逐行解引用，也可增加对象缓存复用，净加速偏差未知。 〔1,4,5,6,7,8,9,10,11,12,13,15,16,17,18〕 |

## FGA · OpenFGA ｜ Go · 固定关系的权限检查

上游 [openfga/openfga@d6e52d4f6b0f](https://github.com/openfga/openfga/tree/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1)，Jac 业务提交 45a24e4977f4，J/conditional_business_suite/openfga_check。[参测副本](evidence/FGA/server.jac) · [预期输出](evidence/FGA/expected.json)。

**建议 D。** 请求的核心问题是真实的，但程序把 OpenFGA 中常可并行的判断串行化，并把已随元组返回的目标键变成单独的图查询。不能用这项结果推断运行 OpenFGA 所需的数据库往返。

### 从 Check 到存储

**Source-confirmed。** 以 openfga/openfga@d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1 的 Go v1 resolver 和 PostgreSQL 适配器为参照。pkg/server/check.go:37–79,164–202 的 Server.Check 校验请求及 API 访问权，解析授权模型，配置读取并发和缓存。还存在按 store 特性开关选择的 weighted graph v2，失败可按错误类型回退，本节不将两种实现混合。pkg/server/commands/check_command.go:102–150 校验元组、上下文与一致性，安装请求存储包装器，调 ResolveCheck。pkg/storage/storagewrappers/request.go:46–92 和 combinedtuplereader.go:71–110,140–165 表明上下文关系可能补充或直接回答查询。

internal/graph/check.go:413–485,1042–1074 检查深度、路径、关系和类型可达性，再解释授权模型的 rewrite。对于本例声明的 OR 模型，用户直接命中、用户集成员以及 parent 上的 viewer 是不同候选。对象、关系、请求用户和模型足够决定可启动的查找，未必先要知道直接查询失败。checkDirect:800–837 与 union:160–217 允许多个 handler 在限界池中执行，成功即返回并取消；错误有机会被其他成功分支覆盖。checkTTU:881–917 查当前对象的 tupleset，应用合法性和条件过滤。普通路径 default_resolver.go:96–127,159–190 解析元组内的目标和计算关系后再分派，目标自身的授权事实仍需进一步解析。

assets/migrations/postgres/001_initialize_schema.sql:2–16 的 tuple 按 store、对象类型和 ID、关系、_user 组成主键，分建用户及用户集部分索引。pkg/storage/postgres/postgres.go:658–722 用 QueryRow 精确查直接元组，:369–408,726–781 的关系和用户集读取已投影 _user 和条件。pkg/storage/sqlcommon/sqlcommon.go:510–557,674–686 中迭代器首次需要行时才取缓冲，后续可扫描已有结果。查询次数不能等同于 dispatch 数或 Next 次数。check.go:676–789,919–970 有按类型判定和规划选择，weight_two_resolver.go:51–117,263–280 与 recursive_resolver.go:82–136,286–331 包含反向集合求交或分层并行。postgres.go:785–829 可按一组用户和候选对象过滤。没有核实具体 DSL、成本状态和后端，不能断言本例必选快速路径。

pkg/server/config/config.go:25–26,43–48,93,869–871,944–958 默认深度 25、宽度 10，Check 结果缓存、迭代器缓存、共享迭代器均默认关闭。internal/graph/cached_resolver.go:143–206 存在高一致性跳过读缓存、环结果不保存等逻辑。不能把这些可选缓存写成生产环境必定命中，也不能宣称本移植删去了默认启用的三级缓存。

### Jac Off 与可核查的偏差

**Source-confirmed。** fixtures.py:4–26 构造 255 个层级对象、两个组、三个直接授权、384 个元组。树由文档指向两个父文件夹，沿 parent 方向二叉展开；128 个末端都指向一个共享组，两个组互指。主体、当前时间 100、深度 32 固定。对象种类和 member/parent 在 oracle.py:4–20 做夹具约束。PermissionCheck 启动 PermissionVisit，入口处弹出匹配的路径上下文。按对象缓存包含空列表在内的 grant 和 tuple 查询，时间条件通过且授权即 disengage；否则按 position 排序、队首插入 visit。元组时间有效再单查 TupleTarget，要求恰好一个目标。未缓存每个对象的授权判决。固定用户、每类对象只有一条有效计算关系时，按对象查路径足够；换多关系模型则不成立。prepare.py:22–36 对比的是 oracle.py:22–32 的有效授权最小不动点，检查允许位及类型。该 oracle 不验证错误优先级、取消或查询轨迹，也未与上游服务器逐请求对跑。

**Dynamically verified（对已存轨迹复核）。** Full19 的 results-s4/graph/input.jsonl.gz 选 app=openfga_check，按 events 的操作序号与末列源码行分组。逻辑读取与 app/server.jac 第 28、40、56 行的对应为

| 请求顺序及预期 allowed | HasGrant | HasUserset | TupleTarget |
|---|---:|---:|---:|
| direct 真 | 1 | 0 | 0 |
| deep 真 | 257 | 256 | 635 |
| deny 假 | 257 | 257 | 638 |
| expired 假 | 257 | 257 | 638 |

**Inferred。** 1911 / 3453 = 55.34% 的逻辑读取是把已有关联的元组再解引用到对象。它们仍可命中缓存，不能换算成 1911 条额外 SQL。共享组反复进入时两个查询列表可复用，但缓存元组的下游路径仍被执行。Go 可从元组构造下个 key，原本真正的跨层依赖与 Jac 新增的一层关系应分开报告。固定排序把深层成功置于最右叶，另两次为拒绝和过期，三次都接近遍历全体。该分布会改变展开机会、估计和预取浪费；缺少生产授权分布及保留原执行计划的对照，无法量化相对加速偏差。

| 维度 | 评级 | 证据 |
|---|---|---|
| Business logic fidelity | Moderate | 固定 OR 闭包与允许位可复核，模型解释及一般条件被收窄 |
| Control-flow fidelity | Low | 并发 OR 变固定 DFS，错误与取消不同 |
| Data-dependency fidelity | Low | 父关系保留，新增逐元组目标关系和先查失败门控 |
| Database access fidelity | Low | 元组行中的目的键改成额外关系读取，查找与缓存粒度不同 |
| Optimization opportunity fidelity | Low | 单独目标跳和串行顺序增加可跨越的边，省略可选反向求交 |

**核查清单。** 已查入口、条件、终止、元组投影、缓存默认值、可选计划、夹具及逻辑轨迹。Unknown 为是否有等价的已部署授权模型、实际 resolver、实际 SQL 与缓存命中。若要保留“忠实复刻上游读取”的主张，先让元组携带可直接 dispatch 的目标键，保留到下一授权事实的真实依赖；在同一模型和用户上比较结果与访问分解，另设直接、早中晚成功和拒绝混合，按受影响指标重测该项。

### 逐项对应与影响

| 上游逻辑 | 上游源码 | Jac 对应 | Jac 源码 | 转换 | 数据库影响、机制与维度 |
| --- | --- | --- | --- | --- | --- |
| FGA01 Check 校验模型、权限、请求上下文 | pkg/server/check.go:37–79,164–202 Check；pkg/server/commands/check_command.go:102–150 Execute | 固定入口直接给主体、对象、时间 | app/server.jac:64–71 PermissionCheck；fixtures.py:25–26 operations | Removed | Medium · 可能减负、依赖改变。省去授权模型解析与上下文元组合并。可能省去元数据读取，实际取决于缓存；上游上下文也可能直接回答关系。 〔1,2,3,4,10,14,19〕 |
| FGA02 授权模型选择 rewrite 并剪去无类型路径 | internal/graph/check.go:432–463,1042–1074 ResolveCheck / CheckRewrite | 只认固定直接、成员、父级 OR 语义，类型约束移至验数 | fixtures.py:23 make_fixture；oracle.py:4–20 validate_fixture；app/server.jac:20–61 | Simplified | High · 依赖改变、机会改变。固定关系可绕过动态 rewrite，未模拟路径剪枝、自反授权、通配符与交差集。对其他模型不成立。 〔1,4,5,6,7,8,11,14,16,17,18,19〕 |
| FGA03 直接元组按对象、关系、用户查询并求条件 | internal/graph/check.go:545–594 checkDirectUserTuple；pkg/storage/postgres/postgres.go:658–722 ReadUserTuple | HasGrant 按 subject 过滤，循环检查有效期 | app/server.jac:27–38 PermissionVisit.object | Modified | Medium · 机会改变、净效应未知。直接允许这一语义保留，但唯一元组精确查询变成对象关系列表，可能拆分 ID 与载荷。SQL 和字节差取决于缓存与查询实现。 〔1,2,3,4,10,12,13,15,16〕 |
| FGA04 直接授权、用户集和父级分支可并发，任一允许即取消其余工作 | internal/graph/check.go:160–217,800–837,988–1058 union / checkDirect / checkSetOperation | 必须先直接授权失败，再读取元组，首个允许 disengage | app/server.jac:27–50 PermissionVisit.object | Modified | High · 依赖改变、机会改变、可能减负。让可同时查找的分支形成串行门控。直接命中可少发请求，深层路径则改变等待、重叠、错误优先级和预测机会。 〔1,2,3,4,5,8,11,12,14,16,17,18,19〕 |
| FGA05 按关系和用户集约束筛选，分别读取 TTU 和 userset | internal/graph/check.go:649–674,881–917 checkDirectUsersetTuples / checkTTU；pkg/storage/postgres/postgres.go:726–781 | 一组 HasUserset 统一存两种关系，位置排序 | app/server.jac:39–50 PermissionVisit.object；fixtures.py:13–21 link | Modified | High · 可能减负、依赖改变。固定合法关系下只查一类邻接集合即可。去掉分支之间不同的查询形态和过滤，读取顺序、返回行及短路代价随之改变。 〔1,2,3,4,7,8,9,12,13,15,17,18,19〕 |
| FGA06 元组 _user 已返回后继，取对象和关系生成子请求 | pkg/storage/postgres/postgres.go:369–408,737–781 read / ReadUsersetTuples；internal/graph/default_resolver.go:96–126,159–187 produceUsersetDispatches / produceTTUDispatches | 每次有效元组另读 TupleTarget，再以目标对象激活 visit | app/server.jac:52–61 PermissionVisit.tuple | Added | High · 可能增负、依赖改变、机会改变。额外依赖跳让跨块预取可能覆盖新访问。轨迹中 1911 次此类逻辑读取，实际命中和协议贡献不能照数扣减。 〔1,2,3,4,5,6,9,10,11,12,13,14,15,16,17,18,19〕 |
| FGA07 可选求交、反向读取和递归分层执行 | internal/graph/check.go:690–719,919–955；internal/graph/weight_two_resolver.go:106–117,263–280；internal/graph/recursive_resolver.go:286–331；pkg/storage/postgres/postgres.go:785–829 | 单向 DFS，私有队列传路径与深度 | app/server.jac:14–61 PermissionVisit | Removed | High · 机会改变、可能增负。上游可能从用户端筛候选并批量处理集合。未确认具体计划，不能声称每次移植都丢失一次批查询。 〔1,2,3,4,5,6,7,8,11,12,13,15,16,17,19〕 |
| FGA08 按含用户与关系的 tuple key 跟踪分支路径，深度上限可配置 | internal/graph/check.go:413–425,473–485 hasCycle；internal/graph/resolve_check_request.go:119–143 clone；pkg/server/config/config.go:25–26 | 复制路径，只比较对象 key，上限 32 | app/server.jac:20–26,55–60；fixtures.py:25–26 | Equivalent reformulation | Low · 无实质影响。仅限固定用户、每类对象只解一个关系且短路径的合法域。夹具不会触及两边不同上限，超深错误和环元数据不等价。 〔4,5,6,8,9,11〕 |
| FGA09 可配置结果与迭代器缓存，一致性和有效期约束 | pkg/server/config/config.go:43–48,93,944–958；internal/graph/cached_resolver.go:143–206；pkg/storage/storagewrappers/request.go:46–92 | 每次 PermissionVisit 正负 grant 与 tuple 列表按对象缓存 | app/server.jac:17–18,27–31,39–44,67–69 | Added | High · 可能减负、机会改变。不同于默认关闭的共享查询缓存。共享组的正负列表可直接复用，但没有缓存路径判定或每个目标读取；加速方向不定。 〔1,2,3,4,9,10,12,13,15,16,17,18〕 |
| FGA10 条件来自授权模型与请求上下文，非法或缺参可能报错 | internal/graph/check.go:576–590,909–917；internal/checkutil/checkutil.go:64–98 IteratorReadUsersetTuples | 所有关系使用固定时间窗，对象与目标格式预先约束 | app/server.jac:32–37,52–57；fixtures.py:10–26 | Simplified | Medium · 机会改变、净效应未知。时间比较比通用条件简单，影响可重叠计算和剪枝；过期案例仅过期授权，没有覆盖到期的 userset。 〔1,4,5,7,8,11,12,17,18,19〕 |
| FGA11 服务接收任意合法对象和用户，未提供生产分布 | pkg/server/check.go:37–68 Check | 二叉父链图，所有叶共享同一带环组，固定四个请求 | fixtures.py:4–26 make_fixture / operations | Added | High · 机会改变、净效应未知。最右叶成功和两次失败使三条路径近全量，固定顺序与重复共享改变可学习性及过取风险。无真实分布可推断幅度。 〔1,4,5,6,7,8,9,10,11,12,13,15,16,17,18,19〕 |
| FGA12 成功返回允许位 | pkg/server/check.go:37–49,148,192–318 Check | 报告一个 allowed 布尔值，并独立校验 | app/server.jac:64–71；oracle.py:22–32 reference；prepare.py:29–36 compare | Preserved | Low · 无实质影响。限正常固定模型。独立不动点验证布尔结果，未验证服务级错误或访问顺序。 〔19〕 |

## AT · Apache Atlas ｜ Java · 输出血缘

上游 [apache/atlas@22797f8164ee](https://github.com/apache/atlas/tree/22797f8164eec37b847b2abd0c5729d133245e86)，Jac 业务提交 5c36fcd502f7，J/conditional_business_suite/atlas_lineage。[参测副本](evidence/AT/server.jac) · [预期输出](evidence/AT/expected.json)。

### 默认 V2、可选 Gremlin 与本次输入

**源码已确认。** LineageREST.getLineageGraph 的 GET 接受 GUID、方向、深度。实体服务先读带分类的 header，校验 ENTITY_READ 与 Dataset/Process 类型。AtlasConfiguration 默认 Gremlin=false，on-demand=false。V2 在 Java 中驱动递归，OUTPUT 从数据集沿反向 inputs 找 Process，再沿正向 outputs 找数据集。AtlasJanusVertex.getEdges 委托包裹的顶点 edges(direction,label) 并返回可迭代对象。只看到服务/API 层两跳依赖，底层可以使用事务上下文、邻接切片或后端批次；没有证据表明每个迭代器请求都会跨网。GraphTransactionInterceptor 的 GUID→vertex 线程缓存可避免重复查入口。可选 V1 走 Gremlin 脚本后处理边，脚本执行所在进程和后端物理交换仍依部署而定。没有用 Jac 复刻 V1。

**范围。** Dataset 起点，OUTPUT，depth=0 在 V2 转为 −1，递归检查非零。沿途中 V2 把当前数据集顶点 ID 放入 visitedVertices，先收关系再决定是否递归。结果中实体头按 GUID 记忆；默认模式按关系 GUID 抑制重复，LineageRelation.equals 使用三元组。关系数量上限判断针对结果集合，条件是已大于阈值，不能直接推成停止所有邻接访问。最终再对 header 脱敏，不以此裁剪前面的遍历。

**Jac 与验证。** 入口在目标 Dataset 上 spawn；数据集去重、Process 可重复进入，typed edge visit 同时调度关系与另一端。以 FIFO 待访队列替换递归 DFS。仅在关系非空、每个被访问 Process 有输出、标识一一对应、无敏感字段、不可变、上限不生效且只看最终映射和集合时有投影等价依据。边上额外存两端 GUID；无需从实体再求 GUID。prepare.py:61–78 对实体、边、owner、关系字段及预期集合做检查；oracle.py:53–96 另写迭代 DFS，未运行 Atlas 服务。

**动态复核。** 用当前 larger/42 生成器重建并逐项比对，cyclic_root、alternate_scc、isolated 的实体头/关系统计分别为 160/193、32/32、0/0。计数专跑发现 Dataset 81 次、Process 113 次关系读取。过滤回边不丢关系。另用内存副本删去 process:0 的输出，原夹具校验器拒绝。独立按 V2 入出边配对的集合不含该输入边，向原 assemble 传入已收集的输入边则仍保留它。这一反例只测试 Python 部件与源码条件，未运行改动后的 Jac 或 Java。参见 evidence/AT/check.json。

### 评价与 checklist

| 维度 | 等级 | 主要依据 |
|---|---|---|
| Business logic | High | 合法、授权、给定方向和深度的关系与头投影 |
| Control flow | Moderate | 两跳和去环一致，排队、发射、截断时机不同 |
| Data dependency | High | 输入与输出两跳确实存在，未预存可达结果 |
| DB access | Low | 图 API 换成远程 PostgreSQL 的边、端点物化 |
| Optimization opportunity | Moderate | 跨跳依赖可信，节省的协议交互受后端影响 |

**B**。可用于循环血缘遍历的结构案例；不可表述为相对 Atlas/JanusGraph 的通信收益。若扩大定义域，应先解决无输出 Process、上限及脱敏语义。

- [x] GET、V2/Gremlin 分支、Janus 接口、类型模型、访问控制、环与孤点、投影校验。
- [ ] 上游部署的边预加载、事务缓存命中与实际存储操作。有限深度及多权限结果未验证。

### 逐项对应与影响

| 上游逻辑 | 上游源码 | Jac 对应 | Jac 源码 | 转换 | 数据库影响、机制与维度 |
| --- | --- | --- | --- | --- | --- |
| AT01 GET 按 GUID、方向、深度请求 | LineageREST.java:97-110 getLineageGraph，EntityLineageService.java:201-221 validateEntityTypeAndCheckIfDataSet | 指定目标仅 Dataset | server.jac:40-45 AtlasLineageRead，fixtures.py:67-70 | Simplified | Medium · 可能减负、依赖改变。省去按 GUID 找入口及部分参数判断，Jac 仍要解析请求目标。未覆盖错误类型或 Process 根分支 〔1,2,3,4,8,14〕 |
| AT02 GUID 缓存未中才查询 | AtlasGraphUtilsV2.java:486-500 findByGuid，GraphTransactionInterceptor.java:55,77-96 | 按已映射的 target_key 进入 | fixtures.py:67-70 operations，server.jac:40-45 | Modified | Medium · 依赖改变、净效应未知。不能把上游校验和查起点视为必发两次远端查询。图缓存与 Session 不同 〔2,3,9,10,13〕 |
| AT03 带分类实体鉴权、遍历后脱敏 | EntityGraphRetriever.java:301-321 toAtlasEntityHeaderWithClassifications，EntityLineageService.java:201-221,692-700 | 固定 ACTIVE、同一合法 owner，字段投影 | server.jac:7-12，oracle.py:39-48，assemble.py:11-15 | Removed | High · 可能减负、机会改变。减少外围读、属性解析与结果清理，不覆盖鉴权失败。后置脱敏本身并不省去已遍历的边 〔1,2,8,11,12,13,19〕 |
| AT04 V1 可提交 Gremlin；V2 为默认 | AtlasConfiguration.java:83-86，EntityLineageService.java:110-120,273-305,634-647 getLineageInfo | 固定 V2 路径 | fixtures.py:58-65，server.jac:17-45 | Simplified | High · 机会改变、净效应未知。只比较逐步发现的 V2，V1 把遍历交给脚本，网络边界可能不同。未删除一个 V2 已启用的批处理 〔2,3,4,5,14,15,16,17〕 |
| AT05 DataSet 取入向 inputs，Process 取出向 outputs | 0010-base_model.json:74-93,212-227，EntityLineageService.java:457-477 traverseEdges | 反向 typed input 与正向 typed output | server.jac:19-37 dataset/process | Preserved | Low · 无实质影响。两步均从上一步实际端点继续，Process 存在于原数据模型 〔1,4,5,6,7,14〕 |
| AT06 顶点直接提供边迭代器与端点 | AtlasJanusVertex.java:47-60 getEdges，EntityLineageService.java:462-471 | edge visit 获取边和目标的 ID 与对象 | server.jac:24,33，data/impl/query_planner.impl.jac:557-626 resolve_query_edges | Modified | High · 可能增负、机会改变、净效应未知。缓存未中时多出显式关系、边和端点物化阶段，能被预取覆盖，不能量化与图存储的差值 〔1,2,3,4,5,10,12,13,15,16,17〕 |
| AT07 V2 深度 0 转负数，沿 DFS 先发射再递归 | EntityLineageService.java:309-325,453-480 | 无界 FIFO 和按 dataset GUID 的 seen | server.jac:17-37，runtime/osp_kernel.jac:150-206 | Equivalent reformulation | Medium · 依赖改变、机会改变。当前静态无限深集合相同。调度顺序影响相邻读取、复用距离与可提前工作，有限深度不能套用 〔5,6,8,9,10,14,17,18,19〕 |
| AT08 仅在存在非空输出端点时加入输入关系 | EntityLineageService.java:468-476 traverseEdges | 输入边 entry 立即收集，限定有产出 | server.jac:26-29 input_relation，oracle.py:47-49 | Modified | High · 机会改变、净效应未知。无输出时会暴露额外关系与头。当前验收条件排除，提前发射解除输入边输出对后续读取的依赖 〔4,7,8,11,13,16,18〕 |
| AT09 实体 GUID 从边端点解析 | EntityLineageService.java:653-671 processEdge | 边冗余 process_guid 和 dataset_guid | server.jac:13-14,26-37，fixtures.py:30-41 | Added | Medium · 可能减负、依赖改变、机会改变。关系组装不必再从对象求键，代价是更宽边，节点仍用于遍历及 header。净传输量未知 〔4,12,13,14,16,19〕 |
| AT10 按 GUID 去重并限制关系数量 | EntityLineageService.java:582-619,653-684，AtlasLineageInfo.java:227-243 equals | 先累积再转三元组集合，保留有边引用的头 | assemble.py:4-20，oracle.py:32-49 | Simplified | Medium · 机会改变、净效应未知。有效域内投影相同，未保留上限和在线去重，可能增加暂存与末尾计算，不应据上限推断少查了边 〔6,9,11,12,13,19〕 |
| AT11 后端图形状开放 | 0010-base_model.json:212-227 输入输出为集合 | 固定两个强连通分量、共享 Process、自环及孤点 | fixtures.py:24-70 make_fixture | Added | High · 机会改变。回边命中和重复模式有意构造，适合验证终止和融合，不能推断生产中的扇出、深度或平均收益 〔5,6,7,8,9,10,11,16,17,18〕 |

## T3 · TYPO3 ｜ PHP · 普通层次菜单

上游 [TYPO3/typo3@244c59f8d96e](https://github.com/TYPO3/typo3/tree/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c)，Jac 业务提交 83490bf4d7d1，J/conditional_candidate_ports/typo3_menu。[参测副本](evidence/T3/server.jac) · [预期输出](evidence/T3/expected.json)。

**Source-confirmed。** 以 P/references.bib 的复核版本为准。以下 PHP 路径相对 upstream/T3/typo3/sysext。frontend/Classes/ContentObject/HierarchicalMenuContentObject.php:40–59 的 HMENU render 选择对象后调用 start、makeMenu 和 writeMenu。Menu/TextMenuContentObject.php:130–136 在拼接当前项之后进入 subMenu。Menu/AbstractMenuContentObject.php:188–220、285–312、1296–1360 依据已有路径、当前层、强制激活列表和展开配置决定是否以该页为新父键。另一条真实入口 frontend/Classes/DataProcessing/MenuProcessor.php:139–145、203–215、240–262 默认 levels=1、expandAll=1，调用 getMenuItems。后者在普通菜单上会取 hasSubpages（AbstractMenuContentObject.php:1976–1978），不同于可选 IFSUB 的文本路径。本移植更接近文本菜单的状态开关配合前序输出的子集，不能称 MenuProcessor 默认行为。

**数据库与依赖。** 普通 children 的 SQL 通过 pages.pid IN 取一组父页的页行，排序并限制工作区、语言、启用和组，随后处理挂载、快捷页和叠加。IFSUB 会把当前兄弟的 UID 一起传入，缓存下一层必要字段和布尔决定。这个探测可以先于具体展开选择，后续正式展开再读该父的子页。Jac 对应的两个 Access 保留了这种批量形状。动态控制依赖也真实存在，但在普通路径模式下，完整路径、强制 PID 和 expAll 事先已知。预测可以同直接用这些已知输入裁剪的策略比较，不能由本结果推出该条件必须预测。

**重要反例。** 上游 start 已取得 localRootLine。即使把构造路径的外层工作也算进来，core/Classes/Utility/RootlineUtility.php:102–126、412–430、612–650 包含两级缓存，普通未挂载页面可用 PageAncestryRepository.php:98–115、167–233 的递归 CTE 连同环检查一次求祖先主链，附加处理另计。Jac 从 current 沿反边逐层读，12 次逆向逻辑访问来自四个深度 3 的输入。这条额外依赖能放大绝对开销，但作为图外单读也可能稀释相对收益。另一个可复核偏差是 pinned 的 root/0。上游 alwaysActivePIDlist 会使 isActive 返回真；evidence/T3/expected.json 的 pinned.rows[0] 和 Jac 都是 false。它仍展开，输出的 active 语义应修正或改称 on_path。

**Dynamically verified，仅现有 Jac 数据。** 从 H/review_protocol/e2e-typo3_menu-main-{0,1,2}-off.json.gz 提取通过核验的 requests，筛 phase=evaluation。按 operation_id 各 24 次记录均相同。下表第一列数字为移植 oracle 输出长度，取 evidence/T3/expected.json，并非上游实测。ID 请求形状 c358951d 含单布尔筛选，f5bd4ea6 用于相反方向。控制每请求 8 次，Ready 和 SQL sent 在这组相等。

| 请求 | 输出行 | ID | payload | Ready |
|---|---:|---:|---:|---:|
| active | 18 | 7 | 11 | 26 |
| active_with_state | 18 | 11 | 11 | 30 |
| pinned | 22 | 13 | 12 | 33 |
| home | 5 | 1 | 5 | 14 |
| expand_all | 525 | 255 | 34 | 297 |

**Inferred。** 同一当前页开启 IFSUB 投影后，ID 增加 4 而 payload 次数未变，符合每组兄弟一次额外批量探测。五个请求内 255/287 次 ID 属于全展开，低展开模式占请求多数并不代表其贡献多数工作量。末层占全展开 400/525 行，低后继发生率也与树的叶子占比有关。H/results-s4/prediction.csv 的 0.22959 是本轮有效激活的平均实际次数，不能写成生产配置分布。上游生产缓存命中、请求组合和实际物理 SQL 均 Unknown。

**输入混合敏感性。** H/results-s4/operations.csv 按应用、模式、repeat 对 evaluation 的 http_ms 分别求和除以 8，再等权平均三个进程。按 Off / Adaptive / Assume One，expand_all 为 405.31 / 272.70 / 272.26 ms，其余四项合计 115.46 / 166.42 / 493.77 ms。四个较窄操作各自的 Adaptive 均值都高于 Off。对 Off 的工作流净收益来自一个宽操作，对 Assume One 的优势则集中于其余操作。此为原执行序列的事后分解，不能当成改变输入占比后重新训练的性能。

| Dimension | Rating | Evidence |
|---|---|---|
| Business logic fidelity | Moderate | 标题、顺序和展开保留，固定页 active 有偏差 |
| Control-flow fidelity | Moderate | 普通路径决策保留，省略特殊模式和配置分派 |
| Data-dependency fidelity | Moderate | 子页发现真实，祖先链来源及批量缓存改变 |
| Database access fidelity | Low | 页记录与图物化不同，另加串行祖先读取 |
| Optimization opportunity fidelity | Moderate | 保留子树分支与兄弟批量，固定层次及配置影响选择率 |

**建议 B。** 标为应用派生的普通层次菜单读取。若声称状态等价，先修正 pinned 标志并重核输出。若要归因于上游菜单，最小对照是提供请求现成路径，按原五种输入分列有无 IFSUB 和全展开，重测本应用的性能、交换与动态分组。

**Checklist** 复核 SHA、HMENU 与 MenuProcessor 分支、page SQL、祖先 CTE、IFSUB 缓存、Jac、目录夹具与 Off 全部已查。../common.py:71–82、162–176 校验树、移植 oracle 和物理状态；不等于 PHP 端核验。待验真实站点配置、相同输入的 PHP 输出和 SQL 追踪。初次移植分支头未知。

### 逐项对应与影响

| 上游逻辑 | 上游源码 | Jac 对应 | Jac 源码 | 转换 | 数据库影响、机制与维度 |
| --- | --- | --- | --- | --- | --- |
| T301 HMENU 取请求已有 localRootLine 并选 entryLevel，缓存未命中时祖先查询为递归 CTE | typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php:188–220 start；typo3/sysext/core/Classes/Utility/RootlineUtility.php:102–126,412–430,612–635 getRootlineRecords；typo3/sysext/core/Classes/Domain/Repository/PageAncestryRepository.php:98–115,167–233 findAncestry/executeAncestryQuery | 从 current 反向逐层查父，检查重复和唯一父，走到根 | app/server.jac:37–54 TypoMenuRead.read | Modified | High · 依赖改变、可能增负、机会改变。从菜单入口看增加图访问。普通无挂载页的冷祖先链也从递归 CTE 变成链长相关的依赖，且页面已带 parent_id。额外开销可稀释加速比，此处独立单读没有自动计为区域收益。 〔1,2,3,4,5,6,9,10,12,13,14,15,16,17〕 |
| T302 默认层以当前父页取普通子页，按 sorting 顺序 | typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php:446–454,506–511 prepareMenuItems；typo3/sysext/core/Classes/Domain/Repository/PageRepository.php:860–867,925–994 getMenu/getSubpagesForPages | 查出边目标，按 position 排序 | app/server.jac:25–26 TypoMenuVisit.display；../common.py:71–82 tree_tables | Equivalent reformulation | Low · 无实质影响。在单父、唯一序号、无叠加的页集合上保留兄弟顺序与分支依赖。排序改在应用端，改变 CPU 时间位置。 〔6,7,19〕 |
| T303 pages 的 pid IN、启用、语言和组限制，随后覆盖与菜单过滤 | typo3/sysext/core/Classes/Domain/Repository/PageRepository.php:934–994 getSubpagesForPages；typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php:416–440,1105–1152 removeInaccessiblePages/filterMenuPages；typo3/sysext/core/Configuration/TCA/pages.php:8–26 ctrl | 一个 enabled 在两次子页访问上筛选 | app/server.jac:2–6,25–30 MenuPage/display；prepare.py:25–41 make_fixture | Simplified | High · 依赖改变、可能减负、机会改变。上游同一页可随时间、用户组、语言与站点变动。固定布尔列足以表达所测单一视图，去掉动态筛选和额外校验，降低分支变化，实际扇出方向未知。 〔1,2,3,7,8,10,11,12,15,16,17,18,19〕 |
| T304 父键既可单值也可数组，通常取页记录 | typo3/sysext/core/Classes/Domain/Repository/PageRepository.php:860–867,943–968 getMenu/getSubpagesForPages | 节点和边分存，关系先取 ID，再按缺失装载对象 | app/server.jac:2–6,25–30 MenuPage/display；../common.py:21–31 Graph | Modified | High · 可能增负、依赖改变、机会改变。Jac 物化机制引入额外阶段与缓存复用空间。父子依赖真实，但上游一条 SELECT 可得同层页，未要求每页单发查询。 〔2,3,4,5,9,10,12,13,15,16,17〕 |
| T305 实际子菜单由 expAll、isNext 或自定义子数组触发，还要配置下一层 | typo3/sysext/frontend/Classes/ContentObject/Menu/TextMenuContentObject.php:130–136 writeMenu；typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php:285–312,1296–1342,1349–1360 subMenu/isNext | 深度限制，expand_all、rootline 或 always_open 命中则展开 | app/server.jac:22–25,50–54 display/read | Preserved | Low · 无实质影响。单树、普通层级且层数对应时，路径在同层只命中一个孩子。保留下一次是否读子页的控制依赖。 〔4,5,6,7,8,14,17〕 |
| T306 alwaysActivePIDlist 使指定 PID 同时 isNext 和 isActive | typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php:198–202,1349–1378 isNext/isActive | always_open 只控制展开，active 只看路径 | app/server.jac:17–24 display；prepare.py:20,62–69 reference | Modified | Low · 无实质影响。pinned 的 root/0 在移植输出为 inactive。若按上游 alwaysActivePIDlist 映射则应 active。差异在输出标记，未改变此次扩展选择。 〔8,19〕 |
| T307 按状态配置触发 IFSUB，汇集兄弟 UID 一次取下一层，再按 PID 判断 | typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php:1162–1182,1435–1475,1528–1555 processItemStates/isSubMenu/isItemState | 一个列表作为批量起点，按孙页 parent_id 建集合 | app/server.jac:27–30 display | Equivalent reformulation | Low · 无实质影响。单树、只判断启用、IFSUB 打开时保留同层批量读取，没有把兄弟拆成逐页探测。 〔1,7,15〕 |
| T308 缓存下一层字段与每页判断，明确无子可跳过后续 getMenu | typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php:508–511,1437–1466,1508–1516,1822–1825 prepareMenuItems/isSubMenu/getRuntimeCache | has_children 只写输出，不当负缓存 | app/server.jac:19–30 display | Removed | Medium · 可能增负、机会改变。父级若探测到某非末层无有效孩子，Jac 后续仍可做空查询。本夹具所有可达非末层都有孩子，未观察到这种额外空查。具体缓存行为依 Jac 原生机制。 〔1,2,3,9,10,15,16,17〕 |
| T309 起始位置、上限、占位页、回调与特殊菜单模式 | typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php:335–382,446–505 makeMenu/prepareMenuItems | 固定根、定深、按条件展开所有可见兄弟 | app/server.jac:22–33,50–54 display/read | Removed | Medium · 可能增负、可能减负、机会改变。启用条目上限会减少后续展开，特殊菜单和回调可能引入异质读。只适用于无这些配置的路径。 〔1,2,4,6,7,8,11,14,17,18,19〕 |
| T310 挂载、语言、快捷页、链接目标和链接缓存 | typo3/sysext/core/Classes/Domain/Repository/PageRepository.php:971–994,1016–1037 getSubpagesForPages/addMountPointParameterToPage；typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php:1203–1267 link | 普通同站页面，不做 URL 或挂载替换 | app/server.jac:1–6,14–21 MenuPage/display | Removed | Medium · 依赖改变、可能减负、机会改变。可能省去其他目标和链接解析的读。无动态替换和跨树后继，融合及预测环境简化。 〔1,2,3,4,5,6,9,10,11,12,14,16,18,19〕 |
| T311 文本菜单递归拼接或 MenuProcessor 构造 children 和链接 | typo3/sysext/frontend/Classes/ContentObject/Menu/TextMenuContentObject.php:115–138 writeMenu；typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php:1935–2000 getMenuItems | 前序行投影，保留层次、父键、标题及状态 | app/server.jac:15–21,32–33,55 display/read；prepare.py:54–71 reference | Simplified | Low · 依赖改变。前序顺序有参照，模板回调和嵌套输出计算减少。HTTP 字节与可重叠计算变化，不能从中单独归因数据库收益。 〔14,19〕 |
| T312 中间件按请求判断是否复用页面缓存 | typo3/sysext/frontend/Classes/Middleware/PrepareTypoScriptFrontendRendering.php:106–124,158–188 process | 直接调用 walker | app/server.jac:37–55 TypoMenuRead.read | Removed | High · 可能增负、机会改变。若命中包含该菜单的缓存页面，重建菜单可能完全跳过。Jac 测量以需要重建为前提，上游实际命中未知。 〔1,2,3,9,10,11,12,13,17,18〕 |
| T313 MenuProcessor 提供 levels、expandAll，默认一层并全展开 | typo3/sysext/frontend/Classes/DataProcessing/MenuProcessor.php:139–145,203–215,240–262 buildConfiguration/process | 固定四层、五叉、五种输入，其中四种关闭全展开 | prepare.py:9–41 operations/make_fixture | Added | High · 依赖改变、机会改变。expand_all 只占一次但贡献多数输出与读。重复相同路径、深度和禁用规则改变训练与测试分布，无法据此归纳生产菜单分布。 〔1,4,5,6,7,8,9,10,11,12,13,15,16,17,18,19〕 |

## CT · Contao ｜ PHP · 组权限导航

上游 [contao/contao@0f0fe825e59e](https://github.com/contao/contao/tree/0f0fe825e59e1c0a726c2a013828a67a5aa9b673)，Jac 业务提交 57c5b577fed2，J/conditional_candidate_ports/contao_navigation。[参测副本](evidence/CT/server.jac) · [预期输出](evidence/CT/expected.json)。

**Source-confirmed。** 以下 PHP 路径相对 upstream/CT/core-bundle/contao。modules/ModuleNavigation.php:29–47、53–83 由前台 generate 经 Module.php:210–215 到 compile，按指定根或当前页面 trail 取起始页。Module.php:277–376 的 renderNavigation 先取得全部有效兄弟，再逐项 loadDetails，跳过对登录会员隐藏的页。对受保护页，展示保护页选项或会员组许可可使其继续。存在可见子页且层级允许时递归；转发、URL 异常和模板逻辑还可能改变最终输出。Jac 对应普通页、固定发布窗口、无预览、非站点地图、硬限或不限制，取前序行投影。操作名 public_menu 实际传 show_protected=True，访客也展示保护页，不应解读成匿名只能看到公共页，更不表示能访问正文。

**最重要的物理差异。** Module.php:475–496 的 SQL 对 p1 返回 ID，并用同句 EXISTS 计算 p2 是否存在。随后一次 findMultipleByIds 对缺失模型发 IN，findById 可从 registry 取回。DCA 声明 pid,published,type,start,stop 索引。这个路径没有逐页探测 SQL 的必然要求。Jac 的 NavPage 仍筛 published/hidden，组检查在应用端。这一点保留。改变发生在另一次以 pages 为多起点的图读取，它枚举孙页并从对象取 parent_id，发生在逐页组检查之前。即使 one_level 不下钻也会执行。关联 ID、候选对象和子树探测的成本可能被放大，同时下一轮可能复用已装载对象。不能把所有差额归给 VisitWeave 算法。

**继承差异。** models/PageModel.php:921–961、1007–1011 对未保护且有保护祖先的记录可继承最近保护祖先的组。findParentsById 会逐父调用 findById，已注册祖先未必产生 SQL。tl_page.php:473–487 中 groups 虽声明 lazy 关系，loadDetails 直接反序列化；不能据此声称逐组查询。移植把 groups/restricted 当局部字段。以 staff 的 root/0/1/0 为例，evidence/CT/expected.json 对它标 protected=false，父 root/0/1 为 true。按上游布尔映射与该继承规则，子页应继承保护。直接扫描各操作输出，将本地未保护且任一返回祖先受保护的行计一次，staff、partner、public_menu 分别有 72、38、555 行。这个统计仅表示潜在字段差异，未观察 PHP 输出。对同一身份从固定公开根开始、父链必须先通过、继承同一许可且无其他例外时，重复检验该许可不改变下钻。换成直接从受保护部门内部起步就没有这一保证。

**Dynamically verified，仅现有 Jac 数据。** H/review_protocol/e2e-contao_navigation-main-{0,1,2}-off.json.gz 的 requests 按 evaluation 筛选，每项 24 条的以下计数相同，均另含 8 次控制。ID 形状 b0a97d1f 含两个 n1.props 布尔过滤，返回目标和边 ID。左侧行数来自 Jac 移植 oracle。图计数中 182 个展开位置和 182 个批量探测合计 364 次逻辑关系读取，恰与本批 Off 的 ID 总数一致。上游相关 EXISTS 并无这 182 次独立探测边界；不能直接从 364 减去 182 就声称得到了上游 SQL 数。

| 操作 | 输出行 | ID | payload | Ready |
|---|---:|---:|---:|---:|
| guest | 24 | 14 | 8 | 30 |
| staff | 99 | 48 | 12 | 68 |
| partner | 64 | 34 | 11 | 53 |
| public_menu | 601 | 266 | 34 | 308 |
| one_level | 3 | 2 | 6 | 16 |

**Inferred。** 实际 departments 夹具按 shapes.py:6–22 覆盖默认树的身份属性，包括全部 guest_only=False，不能宣称实验覆盖游客专属跳过逻辑。后两层不再添加局部限制。固定五种配置中一个宽请求占 266/364 的 ID 工作。H/results-s4/prediction.csv 的实际访问次数均值 0.21691 来自可评分激活，并非原站用户的授权通过率。上游响应缓存命中率、缺失模型数和权限实际分布 Unknown。Module.php:239–244 的响应标签本身不能证明 HTTP 命中。

**输入混合敏感性。** H/results-s4/operations.csv 按应用、模式、repeat 对 evaluation 的 http_ms 分别求和除以 8，再等权平均三个进程。按 Off / Adaptive / Assume One，public_menu 为 479.14 / 345.85 / 345.76 ms，其余四项合计 244.17 / 295.71 / 653.58 ms。四个较窄操作各自的 Adaptive 均值都高于 Off。对 Off 的工作流净收益来自一个宽操作，对 Assume One 的优势则集中于其余操作。此为原执行序列的事后分解，不能当成改变输入占比后重新训练的性能。

| Dimension | Rating | Evidence |
|---|---|---|
| Business logic fidelity | Moderate | 普通页许可与层级有来源，缺继承保护语义和最终链接 |
| Control-flow fidelity | Moderate | 同级排序、许可后递归保留，祖先、软限制和异常路径省略 |
| Data-dependency fidelity | Moderate | 逐父下钻存在，上游在返回 ID 时已经知道下级存在性 |
| Database access fidelity | Low | 相关 EXISTS 被拆开并枚举对象；模型批量与祖先复用不同 |
| Optimization opportunity fidelity | Low | 加入独立探测及提前物化，叠加人工权限分布，影响误取成本和可优化份额 |

**建议 C。** 作为部分权限导航的 Jac 内部实验仍可报告；用于声称与原站相同的优化机会前，应增加带 hasSubpages 的 ID 投影对照，保留同层批取，并以继承后的保护标志做交叉核验。最小重测覆盖本应用的四臂、动态分组、预测、利用率、协议及 DB time。保留现有数据时把应用限定为局部组权限的导航变体。

**Checklist** 已查源提交、菜单模块、DCA、祖先及模型缓存、组投票、两个访问站点、真实部门覆盖、移植 oracle 和 Off 记录；../common.py:162–176 仅校验移植输出及图状态。待验同树 PHP 页面权限、响应缓存和批量模型 SQL，原始移植分支头未知。

### 逐项对应与影响

| 上游逻辑 | 上游源码 | Jac 对应 | Jac 源码 | 转换 | 数据库影响、机制与维度 |
| --- | --- | --- | --- | --- | --- |
| CT01 由页面 trail 和 levelOffset 选根，指定根还查详情 | core-bundle/contao/modules/ModuleNavigation.php:29–47,53–83 generate/compile；core-bundle/contao/models/PageModel.php:877–880 findWithDetails | 起始页固定 root | prepare.py:11–19 operations；app/server.jac:45–53 ContaoNavigation.read | Simplified | Medium · 依赖改变、可能减负。省去定位和可能的站点、根节点详情读取，起点分布更集中。 〔1,2,3,4,5,6,9,10,14,18〕 |
| CT02 tl_page 以 pid 筛子页和孙页，排序并过滤类型、隐藏、发布及生效区间 | core-bundle/contao/modules/Module.php:468–481 getPublishedSubpagesByPid；core-bundle/contao/dca/tl_page.php:62–72 sql.keys | 固定普通页和发布时刻，两次图查询均限定 published 与 hidden | app/server.jac:2–6,32–38 NavigationVisit.display；prepare.py:31–40 make_fixture | Simplified | Medium · 依赖改变、机会改变。保留可见性筛选下推，去掉预览、不可路由类型与时变条件，分支稳定性增加，返回量方向依内容而定。 〔1,2,7,8,10,11,12,13,16,18〕 |
| CT03 在子页 ID 语句中用相关 EXISTS 一并计算 hasSubpages | core-bundle/contao/modules/Module.php:468–496 getPublishedSubpagesByPid | 另以兄弟节点列表为起点批取可见孙页，以其 parent_id 判分支 | app/server.jac:32–38 NavigationVisit.display | Modified | High · 可能增负、依赖改变、机会改变。上游返回布尔，Jac 另有依赖 Access 并可能物化孙页，甚至先读未获准孩子的后代。一次批量不等于每兄弟一查。对象预热也可能减少下一层负载，速度方向不能预设。 〔1,2,3,4,5,6,7,9,10,11,12,13,15,16,17,19〕 |
| CT04 整组 ID 预装，注册表只对缺失模型组 IN，再逐项 findById | core-bundle/contao/modules/Module.php:484–496 getPublishedSubpagesByPid；core-bundle/contao/library/Contao/Model.php:954–977,1030–1089,1289–1308 findById/findMultipleByIds/find | 边节点经 ID 结果及原生对象层装载 | app/server.jac:32–41 display；prepare.py:32–40 make_fixture | Modified | High · 依赖改变、机会改变、净效应未知。两边都有批量能力，不能把上游循环当逐页 SQL。Jac 另存边、对候选页执行排序，物化与模型注册表作用范围不同。 〔1,2,3,4,9,10,12,13,15,16,17,19〕 |
| CT05 loadDetails 在权限判断前回溯父链，保护与组可继承；已加载直接返回 | core-bundle/contao/modules/Module.php:312–330 renderNavigation；core-bundle/contao/models/PageModel.php:815–830,921–961,1007–1011 loadDetails/findParentsById；core-bundle/contao/library/Contao/Model.php:484–509 convertToPhpValue | 仅判断本页 restricted 和本页 groups | app/server.jac:15–27 NavigationVisit.display；reproduction/visitweave-menu-reformulator-20261218/shapes.py:12–17 adapter | Removed | High · 可能减负、依赖改变、机会改变。父页模型常有机会命中注册表，不能按层数等同 SQL。移植删除继承与祖先依赖，可能改变返回标记和从任意内页起步的可见性；根起步父级已放行时未必改变路径。 〔1,2,3,4,5,8,9,10,11,14,16,17,18,19〕 |
| CT06 会员不可见 guests 页，showProtected 可跳过组测试，普通组允许交集 | core-bundle/contao/modules/Module.php:320–335 renderNavigation；core-bundle/src/Security/Voter/MemberGroupVoter.php:42–66 vote | 同一判断顺序，普通组用存在匹配 | app/server.jac:15–25 display | Preserved | Low · 无实质影响。映射到已激活且已鉴权的普通正整数用户组、无继承差异的条件下，许可后才深入。guest_only 在实测中恒假。 〔4,6,8,14〕 |
| CT07 权限投票会筛数字，空组拒绝，非前台用户或二次认证有特殊组 -1；用户可在加载时读取有效组 | core-bundle/src/Security/Voter/MemberGroupVoter.php:36–66 vote；core-bundle/contao/classes/FrontendUser.php:175–205 setUserFromDb；core-bundle/contao/models/MemberGroupModel.php:75–101 findPublishedById/findAllActive | 直接传入会员布尔和字符串组 | prepare.py:11–19 operations；app/server.jac:16–24 display | Simplified | Medium · 依赖改变、可能减负、机会改变。字符串只可视作正整数 ID 的重命名，不可直接喂原权限类。用户身份准备移到请求外，特殊例外及失效条件缺失。上游登录相关查询并非必在每次模块调用发生。 〔1,2,3,4,8,10,14,18,19〕 |
| CT08 有可见下级且未超过硬深度才递归，showLevel 为零时不限 | core-bundle/contao/modules/Module.php:330–336 renderNavigation | 先判 branches，max_level=0 不限，限层仍输出边界页 | app/server.jac:26–32,40–41 display | Equivalent reformulation | Low · 无实质影响。上游检查已自增的下一层级，Jac 对当前层做大于等于比较。硬上限和普通页面上判定一致。 〔4,6,8,14〕 |
| CT09 非硬上限可沿当前页路径继续，检查后代时按 pid IN 递归 | core-bundle/contao/modules/Module.php:333–335 renderNavigation；core-bundle/contao/library/Contao/Database.php:462–504 getChildRecords | 无软上限及路径例外 | app/server.jac:28–30 display | Removed | Medium · 可能减负、依赖改变、机会改变。若启用软上限，移植无法代表额外子树读及跨层批量。对已明确的硬限配置无此读。 〔1,2,3,4,5,6,7,8,11,15,17〕 |
| CT10 转发页可另查目标，链接异常跳过，导航项包含 trail、链接、保护状态及嵌套结果 | core-bundle/contao/modules/Module.php:338–375,389–430 renderNavigation/compileNavigationRow；core-bundle/contao/models/PageModel.php:1062–1088 loadDetails | 普通页预序扁平行，只含局部字段 | app/server.jac:26–27,41,53 display/read；prepare.py:55–71 reference | Simplified | Medium · 可能减负、依赖改变。原实现可在递归后丢弃条目，域名回退与转发目标会另有读。移植无这些错误和查找路径，模板计算与重叠机会减少。 〔1,2,3,4,5,8,11,12,13,14,19〕 |
| CT11 父关联、发布和隐藏在 tl_page 行，保护及组字段见 DCA | core-bundle/contao/dca/tl_page.php:62–72,473–487 sql.keys/fields；core-bundle/contao/modules/Module.php:475 getPublishedSubpagesByPid | NavChild 也冗余保存 parent_id、published、hidden | app/server.jac:2–6,32–38 NavChild/display；prepare.py:46–52 validate_fixture | Added | Low · 净效应未知。移植核对一致性；实际这两次 Access 的布尔条件都落在 NavPage。不能由冗余列推断用了覆盖索引或免查目标。 〔2,3,12,13,16〕 |
| CT12 站点实际用户、栏目和组分布由内容与配置决定 | core-bundle/contao/modules/Module.php:288–335 renderNavigation；core-bundle/contao/modules/ModuleNavigation.php:53–83 compile | 四层五叉站，前两层每组一个公开栏目、四个部门，其后放开，五种身份和深度重复 | prepare.py:11–42 operations/make_fixture；reproduction/visitweave-menu-reformulator-20261218/shapes.py:6–22 adapter | Added | High · 依赖改变、机会改变。窄角色和一次展示保护页的输入并存。低展开率是构造参数，限制频率改变访问数、适合的预取深度及误取损失。 〔1,2,3,4,5,6,7,8,9,10,11,12,13,15,16,17,18,19〕 |

## 跨应用审查

### 哪些机会由迁移产生

**1．人为增加的逐项查询。** 证据最强的是“同一业务键在上一步已经出现，移植又必须解析一条关系”。OpenMRS、ERPNext、OpenFGA、Keycloak 分别在成员、物料行、关系元组、组记录上存在这种情况。DayTrader Direct 也已有 symbol，但该路径本来确实逐持仓请求报价。因而可以说图化引入了新的寻址阶段，却不能断言一次合法的业务查价凭空变成整个 N+1。Contao 最接近把已有的数据库端判断移出 SQL，仍保留同组批量，不能把它写成每页一次。TYPO3 的 IFSUB 也保留了批量，并未全部改成单点查询。

**2．已有 ID 与未知事实。** 已有子 ID 只消除“子对象是谁”这一步。OpenMRS 仍需决定 is_set，ERPNext 仍需未知的下级成本及子表，OpenFGA 仍需下一对象的授权事实，Keycloak 仍需按属性决定继续与否。Atlas 的下一数据集取决于当前 Process 的邻接关系，最能支持真实的逐步发现。反过来，如果目标事实已经在上下文缓存里，Java 对象引用或 ORM 代理访问也可能根本不越过数据库边界。

**3．被替换的优化。** 要分别讨论实际代码路径、可选能力和命中率。Contao 的 EXISTS 和缺失模型合批写在所选路径内。OpenMRS 的代理批取、Keycloak 的缓存模型、Frappe 的文档缓存取决于上下文和配置。Atlas 后端邻接切片、OpenFGA 反向读取和加权计划不是所有部署的保证。Jac 自身也复用查询、实体和应用级列表。相同逻辑次数对应的两边 SQL 量没有通用换算比例。

**4．控制和状态改变。** OpenFGA 的 OR 并行、取消和动态模型被固定顺序替代，改变了哪些读必须等前一读结束。ERPNext 把递归读取和返回时求值分离，可能增大可融合部分并减少读间可重叠计算。Atlas 的集合相等不保证访问顺序相同。Keycloak 的找首个组结果、TYPO3 的当前路径、Contao 的许可开关都可以从请求或已读状态得到部分信息。与固定 1 比较不等于证明学习优于直接使用这些可用条件。

**5．数据表示。** Jac 的实体与边进入同一锚表。控制类、载荷物化和身份解析会改变绝对时间与按需分母。若某额外查询在所有模式都出现，它也可能稀释相对加速。若恰能由 SQLBlock 或区域提前批量取回，它可能提高相对加速。若多出来的候选数据很宽，错误预测的代价也会变大。三种情形须保持并列，现有实验未分解各自贡献。

**6．合成数据与训练。** 数据库体积来自大量隔离实例。测量重复同一选中组件上的固定请求。高重复性可能帮助预测、查询缓存和固定预取三者；固定序列不保证学习器知道请求身份，聚合后仍有分支异质性。没有生产轨迹可估计选择率。单独考察八项，DayTrader 把每个报价精确复用两次，OpenMRS 共享与回边集中，Keycloak 长链令继续几乎成为常态，ERPNext 使用规则共享叶，OpenFGA 包含右端命中和全面失败，Atlas 的连通分量和孤点是人工结构，两菜单每个请求组合都含一个宽操作。这些是覆盖某种机制的输入，不能用来估算用户流量中该机制的占比。

### 十九个影响维度如何判读

| 维度 | 可复核判据及影响方向 |
|---|---|
| 1 逻辑读取、2 SQL、3 协议交换 | 额外解引用使 Jac 产生独立逻辑步骤。按站点、SQL sent 和 Ready 分别列示。与上游的物理差额未知。 |
| 4 依赖读数、5 串行深度、6 遍历深度 | FGA06 和 ERP07 在父行与目标间多一跳，FGA04 额外串行化。层级深度、调用栈和串行 SQL 深度不可互换。 |
| 7 扇出、8 选择率、9 重复读、10 缓存 | DT11、KC05、MRS11、CT12 的重复度与早停由夹具规定。高共享同时增加重复的机会和命中机会，未测上游命中率。 |
| 11 访问对象、12 载入行或对象、13 字节 | CT03 枚举孙页可能增加载荷，MRS09 缩窄对象可能反向影响。载荷交换和返回对象、行、字节不能互代，缺相同编码的上游物理记录。 |
| 14 跨方法、15 批量、16 融合 | ERP08 改变递归的返回边，T307 和 CT04 存在兄弟批量，AT05 仍需两种邻接。动态可分组数是特定程序表示的属性。 |
| 17 预取、18 可预测性、19 可重叠计算 | FGA04、T305、CT05、KC12 改变提前可知的分支信息。排序、构造诊断输出和后置组装会移动计算窗口，不能由 HTTP 和等待之差估计可重叠 CPU。 |

### RQ 与结论强度

**RQ1，依赖读取识别与融合。** 对当前路径，Off 与 Base 的访问序列配对、站点到模板的映射、跨调用分组减少有具体证据。不能从该表估算静态识别的召回率或保证未执行路径正确。SQLRegion 是潜在分组，单个 SQLBlock 也计一个 Region。OpenFGA 与菜单的大量单读块在 Region 列归并，不能写成确定性块内融合的成果。MRS 的层内解引用、ERP 的两阶段遍历说明依赖图会随编码改变。建议同时报告随行目标键对照和图站点构成。不能直接从 Access 列删去这些行，再沿用同一块数。

**RQ2，客户端协议时间与交换。** 相同输入和预期输出给出了所测系统实现层的对照。即使 JS 和 Jac 都逐项复现相同的图关系，也可能共同偏离原程序的行内外键、模型缓存、并发求值或数据库端存在性检查。用客户端区间并集减少语言业务计算的影响，仍含驱动、排队、数据量及查询计划差异。不要把协议时间叫数据库纯执行时间，不要把差异全部归给编译器。外部数据中的 Reformulator 标签沿用实验归档，本审查未重新认证其全部生成器路径。

**RQ3，条件预取及估计。** 受控比较支持同一 Jac 输入下两种估计的时间和利用率差异。五项都存在估计误差下降的记录，但耗时排序并不一致。应将 OpenFGA 的反例、有效分母和菜单的操作分解与平均值放在一起。不能把重复观察外推为新站点、新授权模型、随机到达序列或跨数据规模的预测质量。对于已知路径、角色等可提前求值的条件，固定 1 只是一种对照。

| 可提出的主张 | 目前支持度 | 尚需什么 |
|---|---|---|
| 优化了本次 Jac workload | 强，限本次输入和指定指标。八项 Adaptive 工作流均值低于 Off，不能推出每个请求、每种模式均提速。 | 报对照、进程范围、耗时边界和失效条件。 |
| 优化了源自开放项目的业务访问模式 | 有条件。逐项说明取自哪个分支、原键是否已知、是否有简单批取方案。 | 要证明代表性，至少对主要编码差异做投影敏感性检验，并验证上游输入或执行轨迹。 |
| 能够加速原始上游应用 | 不支持。未在原应用中部署同等优化，没有对应生产配置和配对测量。 | 需原系统端的正确性、配置、实测物理访问与等价干预，不能只补一张 Jac 曲线。 |

## 重要发现与处理顺序

编号指 [逐项矩阵](FIDELITY_MATRIX.csv)，仓库与提交见 [版本表](SOURCE_MAP.md)，文件全路径和固定 GitHub URL 见 [源码索引](evidence/source-files.csv)。上游路径相对各项目，Jac 行号指对应 evidence/编号/server.jac。P0–P3 衡量对目标主张的紧迫性，和逐项机制改变的幅度分开。以下为审查建议，未实施任何修改。

### P0 · 投稿前解决的解释与版本问题

**P0.1　应用程序与被测系统的边界。** 八项都缺部署配对。DT05–06、MRS06–07、KC08–09、ERP07、FGA04–06、AT06、T301、CT03 共同表明调用间依赖可以是真的，客户端逐次找 ID 却可能来自移植。例见 ConceptSet.java:33–61 与 MRS:22–25、postgres.go:369–408 与 FGA:56、Module.php:475–496 与 CT:32–38。若论文把分组减少或对 JS 的优势归到原产品，证据链断裂。没有发现据此必须作废八项同程序内部测量的理由。修改主语、图注和适用域即可，无需改代码或重测。若坚持产品级主张，需在对应项目同模型、同输入及缓存配置上记录实际执行，并验证业务投影及等价优化策略。

**P0.2　稿件数字与当前交付须统一。** P/sections/07-evaluation.tex:79–81,113–121 有旧读数和 KC、MRS 待核验标记。Full19 results-s4/e2e.csv 中 OpenFGA 的 Adaptive 对固定 1 为 1862.81/1566.55，均值高约 18.9%，稿件写 18.0%。TYPO3 的降幅约 42.7%，Contao 约 35.8%。dbtime.csv 中 DayTrader Reformulator 为 3.24 ms，按一位小数为 3.2 ms。若目标是这批数据，统一脚本来源、表图和行文，先搞清待核验标记所指，不能因归档齐备自动删去。无需改运行时或重新采集。若保留旧轮需明确版本并独立配套，不能混用。

### P1 · 可能改变核心优化收益或工作负载有效域

| 证据与风险 | 建议改什么和为什么 | 代码与最小重测 | 暂不修时的边界 |
|---|---|---|---|
| FGA03–11，internal/graph/check.go:160–217,800–837 与 Jac:17–61。候选并行变固定串行，目的键变单独边，1911 个逻辑站点访问。 | 先在元组携带目标键并保留授权事实读取。另以明确 DSL 测早、中、晚命中和拒绝，再单独对照上游并发、取消、路径环及深度。可区分键映射与调度两种影响。 | 需变体。先做 OpenFGA 单项键投影对照，单独改变顺序。若发布更新结果，重测该项全部相关读模式和 JS。 | application-inspired，固定关系、有效期和串行搜索。 |
| CT03–05，Module.php:475–496、PageModel.php:921–961,1007–1011 与 Jac:15–41。相关 EXISTS 被拆成另一次孙页枚举，保护标志只取本地。 | 同一批父页投影 hasSubpages，保留组判定。独立验证 PHP 继承及直接从子树进入的结果，避免以枚举代替存在性。 | 需变体和权限用例。只重测 Contao，五输入全保留，含 JS 及条件预测和利用率。 | 局部权限版本，不能把所有额外探测归因于上游需求。 |
| ERP07–12，bom.py:626–638,1843–1863 与 Jac:12–34、fixtures.py:4–21。14 个 BOM 含零数量，含根，且子键被分离。 | 主夹具使用可通过校验的正数量，保留零为异常测试。先按行内键查 memo 再取子对象。把 leaf 改名或改成真叶并区分影响。 | 需要数据修正和变体。仅名称修订无需跑。改变值、关系或输入后只重测 ERPNext 的性能、分组、协议、DB time 和利用率及匹配的外部组。 | 限定为含异常值的递归算术内核。不能据此称完整生产单据。 |
| MRS06–07、KC05,08–09，ConceptSet.java:33–61、GroupAdapter.java:86–94 与 Jac MRS:22–25、KC:23–28。外键随行可得，父键解析与属性集合加载有缓存替代路径。 | 做随行键与批量加载对照，保留 seen、追加次序、属性短路及共享。Keycloak 再以明确组名实现排序，对照两种首命中位置。 | 若保留移植内主张可不改。若归因于原 ORM 机会，需这两项的变体和 Hibernate/JPA 冷暖轨迹，按输入分解读数。 | 限定为图化递归用例，避免按逻辑访问推断原 SQL。 |
| T306、CT05，TYPO3 AbstractMenuContentObject.php:1369–1389 的 isActive 与 T3:19,23–24、CT:26–29。将“在路径中”和“激活”、“本地”和“有效保护”混用会误判结果等价。 | 明确投影名或按 PHP 计算状态，以相同 page tree 做输出差分。 | 只改说明无需重测。改报告载荷后重核两项正确性，若替换被测代码则更新受影响的两项时间。涉及剪枝时同步重测计数、预测和利用率。 | 不承诺完整菜单状态、授权等价。 |
| T313、CT12，operations.csv 与 shapes.py:6–22。宽请求决定相对 Off 的净收益，窄请求决定相对固定 1 的主要优势。 | 先分列每操作读数，给出请求配方，不把固定组合当流量分布。若声称鲁棒，改变宽窄比例或角色，并在新分布重建模型。 | 已有分解无需代码。外推流量时补两菜单 Off、Base、两种区域策略，预测与利用率按配置独立重测。 | 只针对五输入组合和当前权限图。 |

### P2 · 通过披露或限制主张解决

| 证据 | 改动和原因 | 代码、最小复测与不变边界 |
|---|---|---|
| DT02,05–06,11，TradeConfig.java:34–37,65,81，TradeBuildDB.java:148–154，Jac:24–30。 | 写明模拟 Direct、100/50 压力及固定价格，不含订单通知。避免把每持仓查价写成默认 JPA 物理计划。 | 无需改代码或重测。主张典型持仓收益时才补默认分布和按 symbol 查价，采集 Direct/EJB 轨迹。 |
| AT04–10，EntityLineageService.java:453–480 与 Jac:19–37。 | 标明 V2、无截断、只看关系集合、生产性 Process 与可见头投影。保留环和空入口两类测试。 | 无需改代码或重测。扩域前补无输出 Process、有限深度和上限测试，若变更遍历则只更新 Atlas。 |
| T301,07–12，RootlineUtility.php:412–430,612–650、Jac:42–47。 | 区分调用前已有路径、缓存和 Jac 现算路径，披露额外 12 次逆向读取，注明是否开启 IFSUB。 | 披露无需重跑。若比较 CMS 本身应提供已解析路径对照，重测 TYPO3 相关指标。 |
| 共同，query_planner.impl.jac:259–345,493–519,557–625、results.py:61–96。 | 分组、对象、协议完成、客户端时间和数据库服务端时间各自列示。避免把结构计数当往返，避免时间相加。 | 不需改代码或重测。跨系统限于测得实现及 PostgreSQL 接口。 |

### P3 · 增强可复核性

冻结操作级上游最小输入、配置、SQL 或存储事件与输出投影，保存 ORM 缓存、命中和批次，以及祖先/子键是否从记录已知。先选 DayTrader Direct/EJB、OpenMRS 和 Contao 做极小规模验证，每项至少覆盖空、重复或受限路径。需要额外采集工具，不必重测现有矩阵。若不做，保留“部署物理行为未知”。将数据来源、语义对照和输入代表性分列到附录，当前资料足够整理，不需要改程序。

变体实验宜一次改一个条件，复用同业务输入、资源预算和原有独立进程协议。涉及数据表示的变更同步核对 JS 原版及生成版。若外部改写不能通过验证，按无有效结果记录，不以零或旧值填补。

## Manuscript suggestions

### Workload selection and migration methodology

We selected read paths in which objects returned by one lookup determine subsequent data accesses. We traced eight open-source operations to their service and storage interfaces and implemented restricted projections in Jac. Our suite contains application-derived kernels and application-inspired variants. The ports retain selected business decisions, such as stopping at an inherited attribute or expanding a concept set only once. We represent entities and relationships as graph objects in PostgreSQL. This mapping can turn a foreign key already present in a row into a separate relationship lookup. We generate deterministic fixtures, scale database volume with additional instances, and validate outputs against workload-specific reference implementations. We measure grouped reads, protocol completions, and execution time separately. Comparisons across Jac configurations use the same application code and inputs.

### Compact migration table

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

### Limitations and threats to validity

These measurements characterize the migrated implementations. The original systems may batch or cache reads, return target identifiers with relationship records, or explore alternatives concurrently. Replacing these mechanisms can change both the number and the ordering of dependent requests. The JavaScript and Jac versions can share such changes even when they agree on outputs. Fixed request sequences and synthetic graphs also constrain branch frequencies and the value of prefetching. Our experiments establish performance on these fixtures. Estimating speedups for upstream deployments would require validation against their actual execution plans, configurations, and request distributions.

### Naming

Use **eight workloads based on open-source operations** as the collective label. Use **application-derived kernels** for the restricted portfolio, concept, attribute, lineage, and ordinary menu reads. Until the documented gaps are addressed, describe ERPNext as a **unit-cost arithmetic kernel with synthetic boundary inputs**, OpenFGA as an **application-inspired serial authorization search**, and Contao as a **local-permission navigation variant**. Reserve **real-world** for the provenance of the original operations. Name comparison arms **Jac Off**, **VisitWeave Base**, **VisitWeave Adaptive**, **Assume One**, **Sequelize**, and **Reformulator on the JavaScript port**. Identify the timing metric as client protocol time and the counting unit as a PostgreSQL ReadyForQuery completion.

## 复核入口与剩余风险

从 W 工作目录执行以下命令。脚本只重写独立审查目录内的派生文件。依赖原工作区保留的本轮清单、夹具、协议分类与论文交付表，无需数据库、应用服务或网络。搬离原工作区时可直接查阅审查目录内冻结代码和 CSV，重建依赖原路径。不要重跑用于首次定位的 map.py。上游源文件为本地研究摘录，原许可及版权各归其项目。

~~~bash
cd workload-fidelity-audit
python3 -B tools/sources.py
python3 -B tools/check.py
python3 -B tools/protocol.py
python3 -B upstream/ERP/audit_arithmetic.py | diff -u upstream/ERP/arithmetic.json -
python3 -B ../reproduction/ttg-replacement-visit-20261207/test_visit_semantics.py -v
python3 -B tools/assemble.py
python3 -B tools/verify.py
~~~

**限制。** 核对历史派生轨迹与协议分类，没有从全部网络字节重新解析，也没有验证每个已加载对象的命中来源。上游固定源码能证实分支、字段和接口，不能证实部署时的 SQL 计划。没有真实用户流量、并发写入、权限矩阵、完整上游数据集或物理部署。这些空白均未按零处理。最终推荐针对论文论据的适用范围，不判断项目本身的性能或工程质量。
