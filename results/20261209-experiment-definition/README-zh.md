# 完整实验定义（2026-12-07）

状态（Dec7 历史阶段已完成）：17 场景、153 个三模式性能单元已验收（117 个核验复用、36 个补跑）；独立动态计数最终选择 34 个 Off/Base workflow。两张图、CSV、完整方法和慢因诊断已交付。所有采集已停止，source-after 与 owned PostgreSQL/隧道/子进程退出检查通过。见 [最终中文报告](../../../project-notes/measurements/ttg-complete-experiment-20261207/delivery-v1/README-zh.md)。Dec9 新增的三应用 cost model 实验见文末，当前为待执行要求，不能视为已完成。后文保留各阶段计划与历史记录。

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

应用适合性登记见 [benchmark_candidates.json](../../benchmark_candidates.json)。本文件只记录定义，不是运行授权计划或实验结果。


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

权威登记为 `jaseci_external_tools/benchmark_candidates.json`，证据见 [Dec8 报告](../../../project-notes/measurements/ttg-visit-region-20261208/delivery-v1/REPORT-zh.md)。本次只更新本地实验登记和应用说明，不修改 paper repo。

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
