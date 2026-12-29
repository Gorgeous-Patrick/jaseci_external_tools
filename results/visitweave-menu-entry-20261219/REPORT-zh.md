# Contao 与 TYPO3 菜单短测 · 2026-12-19

**两套菜单的五请求总耗时都是 Off 最低。** Contao 没有生成跨块区域，无法用它比较两种预测器。TYPO3 实际使用了区域，Adaptive 比恒定 1 少用 43.9% 的时间，但比 Off 多用 5.7%。

## 实验范围

在 clarity3 上运行 Jac，直连 clarity1 现有专属 PostgreSQL 恢复副本。Contao departments 和 TYPO3 moderate 的数据库分别为 6,499,088,063 和 6,499,407,551 字节，各选一个 781 页的站点。数据、业务请求、预期输出与上一轮核对一致。复用上轮冻结的 2306 份运行时来源，Jac 基线 a7bdd86e 加既有实验补丁。所有模式开启按起点复用，三种优化模式开启等待点。未修改编译器、运行时或论文。

每应用轮换四模式，各 3 个独立进程，每进程前重启专属数据库，复用统计信息，不清操作系统页缓存。每进程 1 冷、2 预热、8 评估工作流。每轮五个串行 HTTP，主指标取完整响应时间之和，再对各进程的评估均值等权平均。范围是进程均值的最小值和最大值。等待包含在 HTTP 内，响应后 drain 单列。Ready 是驱动协议周期，SQL 是实际发送的语句数，均含后台。样本小，仅作描述。

已完成 24/24 个进程，264 个工作流，1320 次请求，其中 960 次进入主结果。每次输出和前后图状态检查通过，后台错误和等待回退为零。两套实例均已停，控制器退出 0。临时目录空间有限，在进程退出、结果通过且指标导出后低优先级无损压缩大日志，回读核对 SHA。压缩可能与后续进程重叠，未单独估计干扰。

|应用|模式|HTTP ms（范围）|相对 Off|Ready|SQL|等待 ms|drain ms|
|---|---|---:|---:|---:|---:|---:|---:|
|Contao|Off|1456.7（1434.1–1479.2）|—|1473|1473|0|27.0|
|Contao|Base|1754.0（1734.1–1780.1）|+20.4%|1655|2752|364.1|62.4|
|Contao|Adaptive|1788.2（1733.1–1867.2）|+22.8%|1655|2752|383.2|62.9|
|Contao|Constant 1|1759.5（1731.1–1795.0）|+20.8%|1655|2752|364.6|62.8|
|TYPO3|Off|417.6（408.8–423.2）|—|268|268|0|8.8|
|TYPO3|Base|439.8（439.5–440.0）|+5.3%|268|268|0|9.3|
|TYPO3|Adaptive|441.4（432.4–452.2）|+5.7%|106.75|141.75|162.2|8.5|
|TYPO3|Constant 1|786.9（780.6–790.3）|+88.5%|99|134|494.2|8.3|

## Contao 的两层开销

1. [当前 Jac 第 27、40 行](../../conditional_candidate_ports/contao_navigation/app/server.jac)分别在子页 entry 继承或覆盖权限组、批量判断后代边。用冻结编译器单独检查后，[首条拒绝原因](certificate.txt)指向 groups。ttg_visit_dependencies.py 第 70–74 行的通用字段读取证明只接受标量，直接读取列表字段未通过。第 215–226 行还限制边查询及批量来源，不能据此断言只放宽 groups 就能恢复融合。目录中只有一个有限块模板，零区域模板。这里的零指编译器实际生成的跨块区域，未把单块另计为单例区域。
2. [Off 逐请求复核](contao-off.csv)覆盖三进程全部 120 个评估请求。每工作流在未用页面字段过滤的边查询后，非空时依次出现一次同规模对象批取和与边数相同的单行对象加载。五个请求分别为 65、155、120、660、0 次，共 1000 次，占 1473 个协议周期的 67.9%。单行加载的驱动调用耗时之和约 478 ms。冻结源码 data/impl/query_planner.impl.jac 第 607–645 行中，resolve_query_edges 批取边后在访问控制开启时逐条调用 _materialize_ids(mem, [nid], local) 检查端点。实测序列与此机制相符，日志未给出每个返回对象的身份。**这修正了只看业务代码容易产生的误解**，应用只读边属性，底层权限校验仍可能加载目标页。这与在 entry 按会员组决定展示是两层检查。
3. [SQL 分类](sql-purpose.csv)显示四模式每工作流关系语句均为 363、对象加载均为 1070。三个优化模式均启动 182 个单块任务并等待 182 次，只发布 25 份 payload。相比 Off 增加 182 个协议周期，增加的 1279 条语句来自事务开始、快照、worker 身份、回滚与其他控制。不能把三模式间的均值差归因于预测器。后续值得分别验证批量校验端点、保留原始权限检查的边探测，以及编译器对原生条件读的证明能力。未执行这些优化。

## TYPO3 保留上游批量探测

参考 [isSubMenu 第 1435–1512 行](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php#L1435-L1512) 与 [菜单展开第 507–511 行](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php#L507-L511)。需要子菜单状态时，对同层所有候选批量取下一层完整页面。上游保存精简字段及决策，当前普通页面子集用有子页的键集合表示决策。已知为空就跳过，已知有子页且需要展开则再次按父页取列表。未要求状态时直接按需读。Jac 可在底层复用批量结果。已有祖先链、常驻项和展开规则不变。未复刻挂载、语言、快捷页和全部框架缓存。

[Jac](../../conditional_candidate_ports/typo3_menu/app/server.jac) 与 [Sequelize](../../conditional_candidate_ports/typo3_menu/sequelize/business.js) 同步。21 项单测通过。本地临时 PostgreSQL 额外验证两套实际输入和 TYPO3 仅含禁用子页的边界，各 5 请求，共 15 请求，核对独立预期、顺序、逻辑读取批次、图状态。这里对上游的判断来自源码，未部署完整 TYPO3。Sequelize 仅用于校验，不参与上表计时。

|请求|Off ms|Adaptive ms|Constant 1 ms|
|---|---:|---:|---:|
|active|23.7|47.6|121.7|
|active_with_state|36.1|47.1|132.4|
|pinned|42.9|51.9|134.4|
|home|9.9|17.8|113.7|
|expand_all|305.0|276.9|284.8|

一个块模板、一个跨块区域模板。Base 无后台任务，Adaptive 和恒定 1 均为每轮 5 个区域任务。Adaptive 在全展开省约 28 ms，在其余四项合计多用约 52 ms。相对恒定 1，每轮平均发布量由 2613 降至 975.5，等待由 494.2 降至 162.2 ms。发布量不能直接解释成命中或实际使用量。仅看末五轮时 Adaptive 426.8 ms、Off 420.6 ms，相差 1.5%，进程范围重叠。不能保证再预热就会领先。

## 数据和复核

[均值](means.csv) · [进程](processes.csv) · [逐请求](requests.csv) · [按操作](operations.csv) · [本地校验](checks/)。工作区复现入口为 reproduction/visitweave-menu-entry-20261219/README.md。归档在 project-notes/measurements/visitweave-menu-entry-20261219/evidence。分析用 post/ 下的脚本，以实际编译目录校验模板数。没有区域追踪的激活数不可解释为没有业务访问。边诊断按 SQL 形状核查，脚本调试时已修正过滤前导空白的问题，未重跑或筛除样本。
