# 完整实验定义（2026-12-07）

## 2026-12-19 大号完整实验记录口径

沿用下节的 21 个工作负载、19 个母库和六项主实验。补充实验另列。以下更新覆盖历史计数图口径。

- 主图按一次完整 workflow 的动态轨迹计数。配对核对 Off 和 Base 的关系读取顺序、位置、遍历作用域与调用帧，按编译描述符重建扩展依赖图分组。每个工作负载只汇总一次。具体规则见 [分组与回放](../reproduction/visitweave-graph-counts-20261218/README.md)。
- `graph_accesses` 包括缓存命中的逻辑关系读取，一次批量关系读取计一次。`graph_within_call` 仅合并同一调用帧、同一确定性块的连续读取。`graph_sqlblocks` 按确定性依赖跨调用归组，每个未归入显式块的读取单列一个隐式单读块，另存 `implicit_singleton_blocks`。
- `graph_sqlregions` 按共同入口和可能转移归组本次执行的块。**单独一个 SQLBlock 也构成一个 SQLRegion**。每个读取恰归一块，每个块恰归一个区域。独立进入同一模板分别计数。缺少映射证据时保留未知，禁止以后台启动次数补值。
- 分开保存带 Region 标记和仅带 Block 标记的后台实际启动次数，以及命中、取消、等待、回退、响应后 drain 和协议交换。结构分组不随启动次数改变。
- 库规模按实际字节计，并分别记录每个母库的全库节点数、边数和选中业务子图节点数、边数。两个 RW 变体按母库标识关联，不重复累加物理库。选中子图规模与请求实际遍历量分别记录。

## 2026-12-18 更新

在 12 月 16 日的 19 个 workload 之外增补 **TYPO3 Menu（moderate）与 Contao Navigation（departments）**。现为 19 个独立母库、21 个 workload。两者都是适合的条件应用，六项均纳入，第 3 项由三项扩为五项。正式形态见 [selection.json](../jaseci_external_tools/conditional_candidate_ports/selection.json)。每个应用独立达到 5–10 十进制 GB，按站点复制完整组件，单站 781 页、每 workflow 五个 HTTP。Contao 采用已知小库结果的部门权限分布，不能外推至真实站点权限分布。补充实验维持原范围。下面的 19 项口径记录当时的冻结批次。

## 2026-12-16：固定请求、扩大数据库总量的新完整实验范围

实验分类（用户确认）：**主实验**为本节19个workload的大号完整实验，共六项；**补充实验**为 [RTT敏感性](visitweave-large-db-rtt-experiment-20261216.md) 和 [扩展性研究](visitweave-scalability-experiment.md)，后者分别研究数据库总量与单次请求规模。补充实验覆盖 JDrive、OpenMRS、OpenFGA，单独报告计划、覆盖和完成状态；兼容采集可按证据复用，但不得与主实验或另一维度混为同一矩阵。用户随后已明确解除暂停并授权主代理自主完成主实验与补充实验。

补充实验指标优先级（2026-12-21 更新）以完整工作流的 **Client Protocol Time** 为 RTT 敏感性主曲线和加速比依据。HTTP E2E 与 PostgreSQL 端累计处理时间保留为辅助结果。数据库总量和请求规模两个维度继续保留两种 DB time，合图三行统一采用客户端协议时间。交换、利用率、等待和 drain 用于解释机制。沿用外部 DB time 的测量边界，主实验六项范围不变。

本轮现已授权进入实现、镜像准备、验证与实验阶段；具体完成情况以新执行记录为准，不把启动准备称为实验完成。增加同一数据库、同一物理表及索引中的其它用户或独立业务组件，保持被测请求的输入、可达业务子图、共享关系、过滤和输出语义不变；不同于此前扩大访问子图的实验，也不恢复已暂停的 GB 批次。规模档位与资源预算另行冻结。

用户确认加入 JDrive RW 和 OpenFGA RW：共 **19 个应用/workload**，即 JDrive、DayTrader、Deep10、OpenMRS、Keycloak attributes、ERPNext、OpenFGA、Atlas，加两个 RW 变体。DSpace 仍排除。

**数据库大小（用户明确）**：每个应用的大号完整实验数据库均须为 **5–10GB**，不是所有应用合计；以恢复并完成装载/索引后的实际 `pg_database_size` 为准，按十进制字节记录，并另列业务表、TOAST、索引大小。不能用压缩镜像、WAL、旧日志或人为字段填充凑体积。19个workload对应17个独立母应用数据库，每个母库各为5–10GB，两个RW分别共用对应母库。总量扩展补充实验另需多个大小档位，不能拿单一大库点替代曲线；新档位尚未冻结。

- JDrive 与 JDrive RW 共用同一实际数据库、schema、索引、fixture 和规模镜像；OpenFGA 与 OpenFGA RW 同理。不为 RW 另建一份规模数据。母应用与变体分别统计，并串行运行，避免写入干扰。
- RW 保留完整业务读写顺序，业务写入及其提交属于 workflow 计时。起始状态恢复与验证放在 workflow 之外，另记耗时；不能在业务写入与随后读取之间恢复状态。每次测量须从声明的相同基线状态开始，并校验写后读取正确、无关用户/组件未被改变，再恢复基线供后续运行。实际 reset 与缓存/epoch 处理在执行计划中绑定，不能复用已过期结果。
- 四种 Jac/VW 组为 Off、Base、Adaptive learned、Adaptive constant-one；优化组等待点开启。constant-one 仅替换预测系数，确定性条件、安全检查及扩展上限保持一致，不再单独重复一套消融运行。

| 实验 | 对照与范围 |
|---|---|
| 完整 workflow E2E | 全部19个，四种 Jac/VW 组 |
| 动态读取与融合计数 | 全部19个；原生 Access、严格过程内组、动态 SQLBlock，另列 SQLRegion、未覆盖与未知项；RW 按操作阶段保留读/写与控制分类 |
| Access-count prediction accuracy | 第3项正式名称；既定 OpenMRS、Keycloak attributes、OpenFGA 三应用，评价实际实现声明的期望访问次数与对应观测标签；learned 与 constant-one 在同一有效样本比较。加入 RW 不自动把其结果混入母应用的预测样本 |
| 数据库协议交换（Fig7） | 全部19个列出覆盖；Sequelize、Reformulator 加四种 Jac/VW 共六位置。RW 写语句显式标记并保留细类，不冒充 ID 或 payload 读取；采用一致分类图例 |
| 外部系统 DB time | 六组，覆盖所有实际 Reformulator 生成版通过输出与状态等价检查的 workload；两个 RW 变体也纳入适配与验证范围，不继承母应用的工具成功结论，未验证或失败明确 N/A |
| 预取准确率、覆盖率与实际利用率（第6项） | 全部19个，Base、Adaptive learned、Adaptive constant-one；Off 为无预取参照。正式报告 Prefetch accuracy、Prefetch coverage、Effective utilization、Overfetch；ID/关系结果与 payload 分开 |

### 预取数据利用率口径（2026-12-16，用户新增）

这是待实现/验证的采集要求，不声称当前日志已足够。用户已解除暂停；正在实现和验证，实际覆盖须由新采集证明。

- 对每个 workflow 分阶段记录：`P` 为后台实际取回数据的身份集合（不是预测数或计划请求数）；`D` 为该次前台实际需求的数据集合；`U` 为有来源证据、确实从这些预取结果消费的数据集合，`U ⊆ P ∩ D`。取回、通过验证、发布和实际消费是不同事件，不能以发布或 Future 完成代替使用。
- 报告 `|P|`、`|D|`、`|P ∩ D|`、`|U|`、`|P − U|`、`|P − D|`、`|D − P|`。其中 `P ∩ D` 表示需求覆盖，不能直接称为命中；`(P ∩ D) − U` 是取回且被需求过、但没有实际消费该预取副本的部分，可能包含迟到、失效、回退或重复读取，原因必须靠事件证明。
- 正式名称与分母按用户定义如下，取代此前把 `|U|/|P|` 简称为“实际利用率”的命名。默认按下述有效身份去重的数据单位计算；另给需求事件计数及重复副本成本，不把两种分母混用。

| Metric | 定义 | 去重数据单位公式 |
|---|---|---|
| Prefetch accuracy | 预取的数据中，有多少后来确实被需要 | `|P ∩ D| / |P|` |
| Prefetch coverage | 应用需要的数据中，有多少被预取覆盖 | `|P ∩ D| / |D|` |
| Effective utilization | 实际由预取结果满足的需求占比 | `|U| / |D|` |
| Overfetch | 最终没有被使用的预取数据量 | `|P − U|`，另报占预取量比例 `|P−U|/|P|` |

- 本研究按用户定义把“最终未使用”计为 Overfetch，须分解为未被需要的 `P−D` 和被需要但没有实际消费预取副本的 `(P∩D)−U`；不能把二者都解释为预测错误。`|U|/|P|` 可作为附加“预取副本消费比例”，不能标为 Effective utilization。对重复需求可另报“由预取服务的需求事件数/全部需求事件数”，明确为事件口径。分母为零记 N/A，不填0或100%。无法完整关联的数据保持 unknown，不能直接判为未使用；不完整采集不能声称 `used + unused = fetched` 已经核对成立。
- ID/关系成员与 payload 对象分别统计；关系身份包含读取规则、origin、参数/过滤/类型、必要的边和结果成员身份，payload 按实际加载单位及有效版本/权限范围标识。请求、事务、epoch 必须参与有效性关联，不能仅凭相同UUID跨写入拼成命中。中间关系遍历使用也属于真实使用，不要求成为最终 report 对象；不把物化对象自动解释为业务字段全部被使用。
- 同时保留逐任务/逐批次取回副本数及实际使用副本数，区分唯一数据利用率与重复预取开销。一个副本多次消费只计一次已使用副本，另列消费次数；同一对象取回两次但只消费一次，另一副本不得自动算已使用。空结果的有效服务另记次数，不捏造数据行；数据字节量只有可靠测量时报告，SQL输出行、对象、ID和字节不能混用。
- 观察范围涵盖该 workflow 产生的全部后台工作，包括响应后 drain；业务完成后不能再被该 workflow 消费的迟到数据仍计入取回成本。若实现允许跨 workflow 复用，须追踪创建与消费身份直到声明的生命周期闭合；未闭合副本记待定。RW 分开读前、写入、读后阶段，保留失效归因，旧epoch副本不能算读后命中。
- 正式输出包含每个 workflow 与独立进程的计数、比例、完整性和未知数；每进程先汇总评价期分子/分母，再给进程比例及跨进程等权均值/范围。另给合并计数比例，并明确它与进程等权结果的区别。详细利用率观察器独立于主E2E，保持相同fixture、输入、配置和模型预热协议；不将观察器耗时混进主E2E，也不把两次运行伪称同一次事件轨迹。

部署沿用 clarity1 SSD PostgreSQL、clarity3 runtime、直接 TCP；至少三独立进程，在各自配置下预热。主 E2E 与详细诊断分开采集，兼容的采集共享用于多张图。RTT 注入与访问子图增长实验不自动加入本轮。

最新增补（2026-12-15）：完整实验新增必需的“外部系统数据库时间对照”，覆盖所有原版 Reformulator 成功生成、可运行且通过等价校验的应用，包含生成代码不变的情况。详见文末；既有四图、constant-one 消融及已声明专项继续保留。短测不能替代该新增项的正式全覆盖。另设[访问子图扩展实验](visitweave-scalability-experiment.md)，作为本实验的规模扩展，覆盖 JDrive/OpenMRS/OpenFGA 的五组 E2E 和 Fig7；用户已授权自主完成两项实验。

状态（Dec7 历史阶段已完成）：17 场景、153 个三模式性能单元已验收（117 个核验复用、36 个补跑）；独立动态计数最终选择 34 个 Off/Base workflow。两张图、CSV、完整方法和慢因诊断已交付。所有采集已停止，source-after 与 owned PostgreSQL/隧道/子进程退出检查通过。见 [最终中文报告](measurements/ttg-complete-experiment-20261207/delivery-v1/README-zh.md)。Dec9 新增的三应用 cost model 实验见文末，当前为待执行要求，不能视为已完成。后文保留各阶段计划与历史记录。

## 部署、模式与应用

- 数据库机器：clarity1；runtime 机器：本机。
- 每个纳入的 app 都运行 Off、TTG Base、TTG Adaptive。
- Base 使用编译器认证的 SQLBlock 预取；Adaptive 在相同基础上启用预测驱动的 SQLRegion 扩展。
- 运行所有标记为适合的 app：JDrive、DayTrader Portfolio、Deep10、OpenMRS concept-set、Keycloak attributes。OpenMRS 和 Keycloak attributes 已由用户明确确认为适合；不自动扩展到整个上游系统或 Keycloak composite roles。
- JDrive 是用户自己编写的原生 Jac 应用；Deep10 是自建合成 workload；其它上述 app 是声明范围内的上游只读业务路径移植。
- 沿用已有主图范围：Deep larger；JDrive255；DayTrader100 持仓/50 个不同报价。Wikipedia、条件链不加入主应用图。OpenMRS/Keycloak 的最终规模与完整实验各阶段请求数、进程重复数需在执行计划中固定；不能拿旧部分结果自动冒充新完整矩阵。

## 图一：Access 与合并组数

每个 app 的同一完整业务 workload 比较：

1. 不预取/合并时的原生逻辑 SQL Access 数量。
2. 严格过程内（intraprocedural）分组数量：只在一次 ability/function 调用内部合并；不跨 visit、函数调用或递归调用。
3. 跨过程（interprocedural）SQLBlock 动态实例/组数。

不能把动态 Access 次数与静态 SQLBlock 模板数直接比较；模板数可另列。Access 不自动等于物理 SQL 语句数或网络 RTT。过程内计数若由轨迹和分析派生，应标明为分析基线，不能冒充其实际 HTTP 测量。未覆盖读取保留原因和计数。SQLRegion 不代替此图的 SQLBlock 指标。

## 图二：HTTP E2E 性能

对各 app 展示 Off、TTG Base、TTG Adaptive 三种模式的客户端 HTTP 端到端耗时。固定相同输入、fixture、业务源码与计时边界。单 HTTP 与多 HTTP 的 workflow 耗时之和要明确区分，不混用单位。

保留绝对毫秒、全部进程重复、cold/warmup/evaluation 分组与统计公式。可以使用此前“每进程 evaluation workflow 均值，再对进程均值求算术均值”的口径；最终次数在执行前冻结。setup、postresponse drain、验证等若不计入 HTTP，要明确记录；不扣除 HTTP 内真实发生的开销。所有变慢结果保留；不能从 E2E 差值直接归因纯模型 CPU。

## 交付与完整性

两图使用一致的 app/规模/workload 标识，提供可重生成的脚本、CSV、全部重复、source/config/fixture/DB 初始化与生命周期来源。没有有效结果的项显式标为未测/未支持及原因；有缺项的报告称为部分结果。历史数据可以引用，不能静默跨版本拼接成新实验。

## 记录与仓库边界

工作记录入口是 `/home/baichuan/jaseci/project-notes/ttg-external-tools.md`，详细要求是同目录 `ttg-complete-experiment-20261207.md`。本目录是可提交副本。用户于 2026-12-07 明确要求不要管理 paper repo 中的修改；后续研究记录、提交和推送在本实验仓库进行，paper 交付按另行指示处理。

应用适合性登记见 [benchmark_candidates.json](../jaseci_external_tools/benchmark_candidates.json)。本文件只记录定义，不是运行授权计划或实验结果。


## 2026-12-07 执行授权与工作顺序

用户明确要求实际运行五个 conditional app 的三模式对照，具体解释显著退化并给出可实施方案，然后完成所有适合 app 的完整实验；相同实验不重复。用户离开期间由主代理全权监督。此条取代上文“尚未授权启动”的阶段状态；完整执行计划仍须先绑定实际源码、资源和生命周期。

当前组织：t3 负责新 harness、资源检查、复用矩阵和唯一 native 窗口；t4 负责具体慢因/源码与证据审查；t13 负责第一张图动态 Access / intra / block 计数；root 负责范围、证据验收、必要 runtime 修复和交付。禁止助手再派生助手。paper repo 不编辑。

联合执行矩阵采用五个 conditional workload 的 larger（包括补齐 Keycloak larger），Deep10 larger、JDrive255、DayTrader100/50，共17场景；默认延续3进程/模式、每进程1cold+2warmup+3evaluation，使同版本旧结果有机会复用。是否复用必须验证runtime/app/fixture/输入/config/计时与source-after；不能因app名字一样就携带旧数据。预计已有OpenMRS larger9+Deep90+JDrive/DayTrader18=117可审查候选，缺失36进程；这是计划，不是已验证复用结论。

退化诊断：预先以均值比Off高10%以上作为优先调查项，同时保留全部paired vectors和5–10%的小幅回退；阈值是工程排查顺序而非显著性/等价性检验。按operation比较前台ID/payload查询数、后台任务数/SQL/实际rows/完成与消费、snapshot/重复提交/验证成本；源码推断和测量事实分别标注。必要时做独立有限诊断，不能把额外profiling混进主E2E。任何runtime修复先保存原版结果，再绑定新版本和实际受影响重跑范围。若给出的方案未实测，明确写未验证；不承诺所有模式必然提速。

分类补充：17场景是“conditional诊断5 + 已确认适合集合”的去重并集，不表示其它3个conditional已自动升级为适合。最终主图标明适合核心14个workload（Deep10、JDrive、DayTrader、OpenMRS、Keycloak attributes），另3个conditional用候选/诊断分区保留，避免静默筛掉慢结果。

## 用户离开后的执行安排

用户再次明确“全权负责这个实验”。t3 在新36单元的实际源码/计划绑定、正资源余量、t4无实质发现及测量窗口空闲后，可直接启动并监督，无须等待root再次口头确认。旧117单元的复用收据与新36单元的执行索引分开保存；旧27个calls结果只选择其中OpenMRS larger的9个，不携带两个moderate场景进入larger主矩阵。执行失败先保留和停止；例行harness修复必须新版本/新目录，不能暗改runtime、app、矩阵或资源阈值。

根代理已将六个精确旧性能摘要在host视图下校验SHA后复制到 `measurements/ttg-complete-review-20261207/host-six-summaries-v1.json`（SHA `2b989d7845b26a29fc6fbbbddf632ad83cd6dd7f4604641221cb5b268af1df8f`）。先前sandbox视图中的FileNotFound只表示工具文件系统隔离，不代表数据丢失。该副本含r0 OpenMRS larger及Keycloak attributes moderate的三模式性能阶段请求计数，可用于具体慢因诊断；不能把它们当成新larger Keycloak测量。

报告源码位于 `reproduction/ttg-complete-report-20261207`，只读已验证输出，不加载Jac/DB。计数采集与HTTP性能采集分开，避免诊断observer改变主性能结果。第一图不得将静态模板数或多次activation行数冒充SQLBlock动态组数；同时保留未覆盖读取，未知不填0。

## 新36单元实际完成与统计方法

控制器 `t9y` / PID2511244 实际 exit0；计划 SHA `b5c9eb35c0c42c92057c8a5828c2ee8a836eb4ac9a2cf1f984438ec46dc336cb`。最终索引36行均通过，source-after通过、无源码差异、PostgreSQL status3/noPID、tunnel exit0、cleanup_errors为空。首次单元到末次单元使用同一冻结源码。摘要分析位于 `measurements/ttg-complete-experiment-20261207/missing36-analysis-v1`，由原有 `summarize_performance.py` 校验每份摘要与catalog的SHA后生成。

每个场景单独建立新的数据库、actor与确定性fixture；同场景9个cell复用该只读fixture，每个cell独立启动runtime进程。开始前用Off执行完整物理状态验证和ANALYZE，然后停止setup/preverify进程，重启该实验拥有的clarity1 PostgreSQL，再启动配置指定模式的新业务进程；重启后不插入额外数据库检查。结束后另启Off验证完整状态。PostgreSQL重启不等于清空操作系统页缓存，报告不得声称完全冷磁盘。

三种模式共用 topology_index=true、prefetch_limit=2048、prefetch_workers=1、cross_root_resolve=true、async_prefetch=thread。Off禁用TTG预取；Base/Adaptive均使用 `ttg_prefetch_model=always`，唯一功能开关差异是 `ttg_sqlregion_prediction=false/true`。这不是旧Beta admission模型的准确率实验。场景和重复之间轮换三模式顺序，输入及操作列表不随模式变化。

每进程1次cold、2次warmup、3次evaluation完整workflow；同workflow若有多次HTTP，则先求其客户端HTTP耗时之和。主值为每进程3个evaluation之均值，再对同模式3个独立进程均值等权求均值；全部向量、配对比值及范围保留。样本单位为进程，不把同进程请求当独立重复；没有95%CI或显著性断言。普通wire/job观察器的请求内开销包含在HTTP中；postresponse drain、setup、验证、归档不计入HTTP。没有人为加入等待后台完成的业务等待点。

新36单元使用 `/run/user/1007` 的独立tmpfs保存runtime快照、样本及缓存：当时旧 `/dev/shm` 剩余空间不足原声明预算。此为显式存储位置变化，不删除旧数据、不降低旧资源阈值。成功样本重复本地原始文件的释放只在远端无损归档、SHA与完整成员readback验证之后进行；摘要/恢复映射/日志收据保留。不能声称所有本地原件仍存在。

当前新结果（ms/完整workflow，Base/Adaptive括号为相对Off）：Keycloak attributes larger 3697.241 / 16143.441 (+336.63%) / 1543.753 (-58.25%)；composite roles larger 4666.928 / 4852.467 (+3.98%) / 4618.479 (-1.04%)；OFBiz larger 3207.718 / 3285.410 (+2.42%) / 3211.573 (+0.12%)；Odoo larger 1265.188 / 1435.682 (+13.48%) / 1435.998 (+13.50%)。均非模型CPU归因。Keycloak Base及Odoo两模式为重点机制诊断对象；所有回退保留。

## 适合集合扩展（2026-12-09，用户确认）

用户明确将 ERPNext operating-cost rollup 与 OpenFGA fixed-model Check 一并标记为适合应用。后续完整实验将两者纳入 clarity1 DB / 本机 runtime 的 Off、TTG Base、TTG Adaptive 对照；动态 Access/过程内组/SQLBlock/SQLRegion 与 HTTP E2E 口径不变。此为新增成员，不自动删除或替换 Assembly BOM、JDrive，也不改写已完成的 Dec7 17 场景历史覆盖。

ERPNext 验证确定性跨 ability SQLBlock 融合（larger 每请求1 block）；OpenFGA 验证条件异构 SQLRegion 融合（Adaptive 每请求1 region，内部仍有多个动态 singleton block）。当前两者较大规模的三模式实验已完成，不因分类变化重复运行。OpenFGA Base +5.28%的退化和所有旧未融合结果继续保留；适合性不等于全部模式提速或预测准确性证明。

权威登记为 `jaseci_external_tools/benchmark_candidates.json`，证据见 [Dec8 报告](measurements/ttg-visit-region-20261208/delivery-v1/REPORT-zh.md)。本次只更新本地实验登记和应用说明，不修改 paper repo。

## Adaptive cost model 专项实验（2026-12-09，新增必需项）

用户要求将以下三应用的 cost model 测试纳入完整实验，而不只报告 Adaptive 提速。延续之前条件链的“实际执行前预测 vs 随后原生执行观测”实验和多 app 分析脚本；不是复用 Dec3 旧 Beta admission 模型的结论。新增专项完成前，完整实验的这一部分应标为待测/部分完成。

### 范围与预测目标

| 应用 | 条件行为与必保留路径 | 研究目的 |
|---|---|---|
| OpenMRS concept-set | is_set、共享子图、visited 去重、空集合与环；保留原业务条件 | 检查递归展开的期望 native visit/call 次数与实际次数 |
| Keycloak attribute inheritance | local/near/distant/absent/aggregate 原有操作，找到属性时的原生停止条件 | 检查条件父组读取链的期望访问次数，不能只选择一直向上访问的请求 |
| OpenFGA fixed-model Check | direct/deep/deny/expired、授权短路、共享组、环和深度限制 | 检查异构 SQLBlock 转移和 SQLRegion 扩展的期望次数，包含多后继与汇聚 |

主范围使用适合集合的 larger 固定 fixture；额外规模仅单列诊断。clarity1 为 DB、本机为 runtime，保留既有业务 oracle 与物理状态检查。ERPNext 等确定性应用仍参加原有计数与 E2E 主实验，不加入本三应用条件模型主图；条件链可作合成对照，继续不进入主应用集合。

主预测量是生产模型实际用于扩展 region 的**期望次数**。采集适配器必须按各实现声明分母和单位：一次源 activation 的 visit-site 执行次数、递归调用次数、后继插入次数、唯一 origin 读取数分别记录，不相互冒充。次数可大于1；不能把多后继图硬套成单链概率，也不能给所有 app 使用 `mu**depth`。静态模板、动态 SQLBlock、SQLRegion 任务和模型预测量分别命名。

同时记录实际 SQL 使用的逐跳/逐目标累计期望、cutoff 和扩展/剪枝选择；可以表达为 SQL 的确定性 guard 单独标记，不作为模型猜对的样本。OpenFGA 的同轮汇聚贡献须使用执行 SQL 的实际 SUM/去重/深度与行数上限语义，不能事后换成另一套理想图模型。若某层预测并未捕获，记为未测，不能根据最终路径反推“当时预测”。

### 采集与标签

- 在当前请求的相应反馈写入之前保存模型实际返回/实际传给 SQL 的不可变参数、样本量、模型/源码版本和证据版本；被动拦截实际调用，不额外调用可能修改 LRU、计数或随机状态的 estimate API。
- 精确关联 process/request、源 activation、native 转移 site、源/目标 block 模板及动态实例、origin、region/job、预测 horizon 和 guard。先验证时间/事件顺序再配对；不能只按列表位置推断身份。记录首个反馈前预测，后续在线更新的预测另行分组。
- 真值来自完整原生执行，不来自后台 fetched rows、cache publication 或被预测为将访问的节点。预取剪枝后原生仍会执行，完整 scope 中实际未访问才可计0；异常、截断、丢事件、证据关联不唯一时记 null 和原因。后台跳过不等于实际需求为0，也不等于“若提交就无法及时服务”。
- 对未提交/被剪枝对象也保留可获取的原生需求标签，避免只评价模型选择执行的目标。冷启动、unknown、阈值限制、guard 限制、行数/深度/registry cap 与未覆盖分母均保留。
- 新模型进程至少3个重复；cold、warmup、evaluation 分开。请求序列、各阶段数量、进程/模型种子、参数、目标、horizon、分箱和资源界限在看准确率之前冻结。根据实际 min_samples 与结构机会数预声明训练长度，不默认沿用 E2E 的2次 warmup即可充分训练，也不训练到“准确/命中/提速”为止。
- 诊断 capture 与主 HTTP 性能 capture 分开，避免把完整预测 observer 的成本混入原 E2E。相同源码/fixture/配置且证据充分的旧结果可核验复用；缺少预测快照或标签时不能用 E2E 摘要补造，不重复无关应用实验。

### 统计、开销与解释

1. **次数预测准确性**：预测与实际次数曲线/散点（含 y=x）、MAE、MSE、signed bias；按 app/operation/phase/目标与深度分组。先求每进程有效配对均值，再对进程等权平均；保留全部进程向量、有效配对/缺失数和被计分进程数，不把节点、深度或同进程请求当独立重复。禁止把次数归一化为概率后称为 Brier。
2. **概率指标仅在实际存在时使用**：真实二元“是否访问”预测可另列 Brier、校准图及同一有效配对上的恒0/0.5/1参考。不能从期望次数凭空创造概率；required-in-block 是语义事实，不计为成功预测。各 app 不混合计分，不用事后总体访问率拟合参考模型。
3. **策略与性能分开**：保留 cutoff/扩展/剪枝及原生实际需求，解释预测误差如何对应过量读取或漏掉机会。原有 Off/Base/Adaptive E2E 是整体策略结果，不能把提速直接称为模型准确，也不能把 Base/Adaptive 差值称为纯模型CPU。当前实现没有预测的耗时/净收益量标为 not_implemented；不为画图补造“预测毫秒”。
4. **模型开销单独测**：对三应用安排有限的固定动作对照，沿用原先 Stub/Shadow 思路，在相同固定决策、前台SQL和零额外后台工作下对比关闭路径、空模型与实际计算但丢弃决策的模型。原生反馈与实际调用计数要证明路径确实被执行；普通 E2E 观察口径一致，完整准确率 observer 关闭。报告每进程 HTTP 增量，不能称为纯CPU。若仅覆盖 fixed-skip，就明确只涵盖该历史/动作范围，不推断完整 warm-admit 模型成本；动作或SQL无法匹配则不作归因。

没有真实随机化/配对反事实实验时，不声称某一次 region 的因果收益。当前专项不自动扩张成旧47应用的大型 RCT；如需要验证“预测净收益”的因果准确性，须另行固定有限处理实验及真实预测目标。

### 图表、脚本和完成条件

原有两张全应用主图（动态 Access/intra/SQLBlock；HTTP E2E）保持不变。新增一张**紧凑单页三应用预测对照图**，复用条件链图的目的而非其单链假设：每 app 一个清楚标注单位的 panel，展示预测与实际、覆盖/有效进程数和误差；不混合不同目标单位。若有自然且一致的 horizon，画逐深度/逐跳曲线，否则用预测 vs 实际散点。固定动作开销用独立小图/表，不能与误差同轴冒充相同量。完整细分、多页图与所有原始配对作为内部附录保留。

复用 `reproduction/ttg-prediction-analysis/build.py` 和 `plot_compact.py` 的多 app 输入/统计能力；各应用适配器负责真实生产预测、标签、时间与身份的证明。不能直接沿用 `conditional_chain.py` 或旧 `compact-panels.json` 的固定两case/概率panel配置。若 count panel 需要扩展渲染，只改显示层并验证数值来源，不改计分口径。

交付统一 observations JSON、paired-observations/score-summary/process-summary CSV、图源数据、单页图、详细方法/局限、源码/模型/config/fixture/DB初始化/生命周期与恢复引用。三应用各自列出采集覆盖和未知项；缺失时明示，不能借旧条件链或旧 admission 结果宣布本专项完成。记录保存在本研究目录及实验仓库副本；本次不编辑 paper repo，也未启动新实验。


## Dec12 四图交付补全（用户再次明确要求）

完整交付包含四张图，不能只用E2E覆盖称为完成：
1. 动态Access/严格过程内组/动态SQLBlock（含单例回退与未知）；
2. Off/Base-wait/Adaptive-wait全16应用HTTP E2E；
3. OpenMRS/Keycloak/OpenFGA的生产期望次数预测准确率；
4. Sequelize/Reformulator/Jac Off/Base-wait/Adaptive-wait五位置、四类数据库协议交换堆叠图。

Dec12 E2E144正式单元已完成。其遗漏的计数与预测诊断由 `reproduction/visitweave-four-figures-20261212/PROTOCOL-zh.md` 定义，32计数单元和9预测单元已全部完成（257workflow/994HTTP，exit0，source/PG/子进程生命周期均PASS）；来源 `visitweave-full-wait-20261212/supplement-four-v3/stopped-verified.json`。诊断使用同一冻结runtime、fixture及等待开关；不将诊断延迟混入E2E。数据库交换图采用当前Jac原始wire与已核验匹配fixture/缓存的JS历史协议记录，逐柱保留批次、采样数和N/A；不宣称跨语言同一时间批次。

paper repo当前文件直接覆盖、原图样式保持。大归档留clarity1，轻量交付含可重画CSV/JSON及原始证据索引。四图全部验收前不再声称完整交付完成。

最终四图已覆盖交付paper repo（48文件/12291283B，manifest SHA4b4000cd7439b4b927a9ed65261d243005ab7360fc8ca21d5eb1306bec6b42da）。独立数值/图像/压缩SQL自动分类复核PASS，installed全部SHA再次核对PASS；源记录`visitweave-four-figures-20261212/paper-install-receipt.json`。ERPNext动态成员关联661/1107，其余446单例回退明确披露，不声称源码不支持。未启动额外native、未提交推送或改写论文正文。

## 适合集合扩展：Atlas lineage（2026-12-14，用户确认）

将 `atlas_lineage/larger` 加入后续完整实验适合集合，保留已有应用。范围仅为
README 声明的 Apache Atlas OUTPUT/unbounded/只读 lineage 子集。typed-edge visit
修复后 collector 为 1 个 SQLBlock 模板、0 个 SQLRegion；这是确定性融合，
不自动加入三应用条件 cost-model 主图。每三请求 workflow 为 3 个融合任务。

clarity1 的本次短测 12/12 cells、198 HTTP 正确；主结果 3 进程/模式，
Off/Base-wait/Adaptive-wait = 719.020/217.970/218.347 ms/workflow。
空节点请求退化保留。此结果不替代完整应用集重跑，不改写之前冻结的未融合结果。
登记：`jaseci_external_tools/benchmark_candidates.json`；报告：
`measurements/visitweave-atlas-edge-20261214/REPORT-zh.md`。

## 外部系统数据库时间对照（2026-12-15，新增必需项）

用户要求将 JDrive/ERPNext 短测采用的两个数据库时间口径加入完整实验，覆盖所有 Reformulator 成功的应用，**不要求生成代码发生变化**。本节是后续完整实验的范围和验收要求，尚不是新全矩阵执行结果；不改写已完成历史批次。现有四张图和其他已声明实验不被本项替代。

### 纳入规则与当前覆盖清单

成功必须同时满足原工具实际执行成功、实际生成文件可运行、原版与生成版独立业务输出及完整数据库状态检查通过。改写发生与否是独立字段；不得以没有改写、没有提速或较慢为由排除。不能用原版程序替代失败的生成代码，或手写批量查询后标为原工具结果。兼容补丁、程序形态选择、工具 commit、生成 diff 和文件哈希必须随计划绑定；改变算法的 adaptation 单列。

当前已有成功路线的工作清单如下，正式计划冻结时逐项重验准确的代码与校验记录，并枚举全应用目录防止漏掉新增成功应用：

| 应用/规模 | 已有原工具路线依据 |
|---|---|
| DayTrader holdings100 / 50 个不同报价 | `reproduction/visitweave-reformulator-20261211/analysis/daytrader-v2`，原工具实际批量改写 |
| JDrive255 | 同目录 `analysis/jdrive-v1`，原工具生成代码未改变，仍须纳入 |
| ERPNext cost rollup larger | `reproduction/visitweave-reformulator-suite-20261211/selections/erpnext_cost_rollup.json`，local-loop 原工具改写 |
| OpenMRS concept-set larger | 同 selections 目录 `openmrs_concept_set.json`，原工具生成版通过语义检查 |
| Keycloak attribute inheritance larger | 采用 `visitweave-js-baseline-parity-20261212/reformulator-inputs.json` 绑定的请求内缓存 tool-v2 路线，未改写且通过语义检查 |
| OpenFGA fixed-model Check larger | 采用同一 parity inventory 绑定的 `visitweave-openfga-cache-matched-20261212/tool-v1` 路线，未改写且通过语义检查；使用已验证的匹配缓存机制 |
| Atlas lineage larger | `reproduction/visitweave-cyclic-external-20261213/selection-dfs-v1.json`，实际选定 DFS 生成版及独立校验 |

这不是永远固定为七个应用的白名单。以后其他应用通过上述条件也应纳入；当前 Deep10 的已选生成版语义失败，保留失败证据与原因，不给有效 Reformulator 时间柱。仅工具退出成功不算成功应用。未完成移植/未执行/工具错误/语义失败分别列出，不记为零。DSpace 保持现有暂不纳入的约定。

### 五组、环境和正式重复

每个入选应用均测 Sequelize 原版、原工具 Reformulator 生成版、Jac Off、VisitWeave Base-wait、VisitWeave Adaptive-wait。未改写也分别执行前两组，不能复制原版时间代替生成版实测。constant-one 消融维持原独立定义，不作为本外部对照五组的替代。

使用 clarity1 PostgreSQL、本机 runtime（当前 clarity3），业务及 worker 走同一直接 TCP 数据库路径；SSH 仅管理/归档。共享既有 fixture、物理表、索引、请求输入、只读普通 views 和已验证缓存口径；不人为向 JS 注入 Jac 认证/事务命令。保留两语言正常机制及差异。

沿用当前完整实验主协议：每组至少 3 个独立应用/模型/池进程；每进程 1 cold + 2 warmup + 8 evaluation 完整 workflow，轮换五组顺序。每个配置从新进程开始，在本配置下预热。按 workflow 求全部业务 HTTP/相应指标之和，先求每进程 evaluation 均值，再对进程等权平均；提供全部进程向量和 min/max，不能把请求当独立样本或把范围称为置信区间。输入、重启/预验证、timeout、连接/worker 预算和资源上限在运行前冻结。只重启本任务专用 PG，OS cache 不宣称清空。

### 两个必需数据库时间口径及辅助指标

1. **PostgreSQL 端累计处理时间**：简单协议 statement duration；扩展协议完整合计 Parse、Bind、Execute。包括前台和后台全部查询，不只计算响应前部分。它排除客户端 ORM/业务处理，但可能包含锁等待、IO、结果发送阻塞和服务端日志开销，不称为纯 CPU 或完全无运行时影响。
2. **客户端协议时间**：实际 socket send 调用前至驱动识别对应 ReadyForQuery。先按请求取前后台区间并集，另存前台、后台、重叠与后台新增区间；串行多请求 workflow 再求和。它仍包含驱动解码与调度，不称为纯数据库执行时间。启动握手 Ready 与查询 Ready 分开。

辅助保留完整 HTTP、应用可观测数据库等待（前台 demand-read span 与等待后台 span 的并集）、Future/block wait 次数/时间、响应后 drain、SQL 执行数、协议交换数、数据量及实际使用情况。未可靠测得的字段为 null 并说明原因；不将客户端协议时间冒充应用从需要数据到结果可用的全部等待。HTTP、wait、协议、服务端累计与 drain 可能重叠，不相加。服务端累计可以跨连接重叠，不能拿它直接相减求网络 RTT。

按实际 backend PID、执行顺序、SQL/参数身份及完整记录数关联日志；不能靠两主机时钟相减。保留前台/后台和查询角色分类（ID relationship、payload、relationship+attributes、认证/事务/控制），批量 SQL 语句数与协议交换数分别统计。所有冷/预热/评价数据、异常、超时和慢样本保留。

完整服务端逐语句日志与协议观察会扰动时间：本项作为**独立诊断采集**，五组统一观测配置；不覆盖无该诊断的主 E2E 数据。旧仅有 HTTP/SQL 计数的结果不能补算这两个时间。JDrive/ERPNext Dec15 单进程短测只作为实现和预算参考；DayTrader 旧 driver/Future 短测边界不同，不能与这两个新指标混用。

### 等待点与覆盖机制验收

Base/Adaptive 必须显式启用等待点，同时报告实际命中、等待时间、发布/消费、native fallback 与前后台重复读取。**开关 true 不等于等待生效；count=0 也不能单独判定错误**：后台可能已完成且结果已发布/命中，或本次需求不在覆盖范围内。应按请求、origin、精确查询键、block/job、epoch 和发布/命中证据区分这些情形与未匹配等待点。

对于已被同一有效待完成任务覆盖且尚未就绪的需求，核验前台是否先等待再消费；不能把仍在重复发送原生读取的结果描述为“前台等完后台后只读缓存”。独立认证/控制/未覆盖查询允许存在，不预设整个业务请求仅两个 RTT。如果观测重叠，保留实际区间并报告所属查询，不用区间并集掩盖机制问题。无法证明归属时记 unknown，不臆测。

ERPNext Dec15 实例已观察到开关 true、实际等待 count=0、后台预取及发布存在；原因尚未完整定位。原始短测保持有效的实际执行记录，但不得作为“等待入口已生效”证明。后续若修复等待机制，先保存旧证据、冻结新源码并重跑受影响组，不把修复前后数字混池。

### 输出与完成条件

新增数据库时间图：两个 panel（数据库端累计、客户端协议并集），每 app 五柱；沿用既有配色/字体约定，不擅改原四图样式。附绝对时间、各自相对本语言基线的加速比、SQL/协议交换、覆盖及 wait/drain 表；跨语言绝对值只代表所测实现整体行为。

交付逐请求/逐 workflow/逐进程 CSV、时间区间和 SQL 匹配证据、原工具生成来源、机读配置、环境与数据初始化、源码哈希、全部重试及 source-after/进程/连接/PG 停止收据、分析绘图脚本和中文报告。报告枚举预期/完成/失败/统计纳入数；任何成功应用缺五组或缺主指标时，本项只能标为部分完成。用户随后已授权主代理自主完成新增完整对照及访问子图扩展；须先冻结实际计划、预算、生成器和分析。当前不修改 paper repo。

参考实现与短测：`reproduction/visitweave-jdrive-db-response-20261215/`、`reproduction/visitweave-erpnext-db-response-20261215/`；对应 `project-notes/measurements/` 同名目录保留原始与交付数据。
