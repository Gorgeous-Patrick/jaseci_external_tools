# Contao 四层短测 · 同次调用内的两个节点读取

**结论**　Base 已能合并同一次 display 的两个读取，但此次实现有性能回退，不建议直接作为正式版本。协议交换从 473 减为 428，Client Protocol Time 相对同轮 Off 增加 60.7%。Adaptive 和 Assume One 这次的协议时间接近。保留了改动前的两份 stash 和未纳入均值的首次诊断。

## 1. 实现与验证

[业务代码](../../../jaseci_external_tools/conditional_candidate_ports/contao_navigation/app/server.jac#L38) 未改。A 取得当前页的可见子页，B 以排序后的整批子页为起点查下一层，用于 hasSubpages。B 无需等到子页通过业务权限检查。随后是否向下 visit 及是否继续读仍由原生逻辑控制。

- [编译证明](../../../jac-ttg/jac/jaclang/runtime/ttg_visit_dependencies.py#L66) 限制为同类型、同关系方向、同一谓词的完整列表批查。允许空列表返回、已验证的标量键排序及可识别的深度界限。额外未知分支不获新证明。没有按 app 名、表名、请求或 fixture 选择路径。
- [目录](../../../project-notes/measurements/visitweave-node-batch-20261220/evidence/after/contao_navigation/catalog.json) 中 NavigationVisit 的一个 SQLBlock 模板含第 38 和 43 行两个成员。B 为可选成员。一个 SQLRegion 模板包含这个 block 及其条件自转移。外层 ContaoNavigation 未产生模板。模板数和实际任务数分开。
- [Base 触发点](../../../jac-ttg/jac/jaclang/runtime/ttg_access_plan.py#L2001) 在原生 entry 前置判断通过、即将读取 A 时才启动。本次调用已禁止 B 时保留单读。[SQL](../../../jac-ttg/jac/jaclang/runtime/ttg_visit_region_sql.py#L105) 用一个非递归关系查询计算两步，按需批取缺失 payload。Adaptive 和 Assume One 共享区域 SQL，允许继续递归，在预测边界补全已展开 block 的 B。已到达的起点复用主读结果。按[完整性验证](../../../jac-ttg/jac/jaclang/runtime/ttg_visit_region_rows.py#L76)和[批查缓存键](../../../jac-ttg/jac/jaclang/runtime/ttg_visit_region_runtime.py#L177)发布，缺失组不能当成空结果。没有向原生缓存新增通用的按起点拆分机制。
- [测试](../../../jac-ttg/jac/tests/runtimelib/test_ttg_node_batch.py) 覆盖编译、排序、缺失组、空批次、重复边、环、谓词和非递归模板等。扩展回归 [157 项通过](../../../project-notes/measurements/visitweave-node-batch-20261220/tests4.log)。这一轮没有运行其他 app 的数据库性能回归。

## 2. 同批短测

clarity1，专属 PostgreSQL，6,499,088,063 字节。原四层 fixture、业务代码和预期输出与上次节点批查版逐字节一致。原生缓存开、特殊 origin 缓存关，VW 等待点开。沿用快照容量 16384，仓库默认容量未改。每组 3 个独立进程轮换，每进程冷启动 1 轮、预热 2 轮、测量 3 轮，每轮 5 个 HTTP 请求。15/15 进程、450/450 请求校验通过，计入主表 225 个请求。无 SQL 失败、跳过、容量拒绝、快照取消或未完成的 drain。[校验凭据](../../../project-notes/measurements/visitweave-node-batch-20261220/evidence/checks.json) 记录专属实例已停止。Reformulator 复用工具成功生成但未改变查询代码的版本。

每格为每 workflow 的进程等权均值，时间单位 ms。协议时间为每个请求前后台发送至 ReadyForQuery 各区间的并集再按 workflow 求和，括号列出进程均值范围。PG 为日志处理耗时之和，E2E 为五个 HTTP 耗时之和。三者不能相加。

|模式|Client Protocol Time|PG|HTTP E2E|交换|SQL 执行含控制|
|---|---:|---:|---:|---:|---:|
|Reformulator|211.38 (206.61–218.64)|118.82|266.77|378|378|
|Jac Off|367.81 (363.27–371.36)|215.26|719.75|473|473|
|VW Base|590.90 (582.73–604.93)|376.74|1882.35|428|1559|
|Adaptive|199.09 (197.73–199.97)|134.61|736.17|136.33|171.33|
|Assume One|198.87 (192.65–203.12)|145.92|881.32|75|110|

## 3. 为什么融合成立但 Base 更慢

|请求|主读 A|批查 B|Base 已发布任务|Off → Base 交换|Off → Base 协议 ms|
|---|---:|---:|---:|---:|---:|
|guest|7|7|7|30 → 27|19.94 → 27.94|
|staff|24|24|24|68 → 61|51.88 → 79.48|
|partner|17|17|17|53 → 47|38.55 → 59.12|
|public_menu|133|133|133|308 → 279|252.12 → 418.47|
|one_level|1|0|0|14 → 14|5.33 → 5.88|

业务读取由 fixture、输出和原生条件重建，逐请求与 Off 的 ID 交换、Base 的任务和残余 ID 交换核对。181 个任务全部发布，181 次等待就绪。基于 [交换与任务记录](mechanism.csv) 的实际分解如下。

- Off 为 363 次关系、70 次 payload、40 次控制。Base 前台为 1 次关系、21 次 payload、44 次控制。后台为 181 次融合关系及验证属性、45 次带 payload 的收尾、136 次纯事务收尾。总计 66 + 362 = 428。融合减少了 181 次关系交换，但没有等额减少总交换。
- 后台每次任务第一批带 5 条准备语句和 1 条融合查询，第二批带 2 条收尾语句，有缺失对象时再带 1 条 payload。因此 66 + 181 × 6 + 45 × 3 + 136 × 2 = 1559 条 SQL。每次融合查询都跨过了原来两个关系读取之间的数据依赖。
- PG 日志中，Base 的 181 条融合查询 parse、bind、execute 分别为 49.76、227.43、45.51 ms，合计 322.70 ms。Off 的 363 次关系查询对应为 40.52、129.56、19.10 ms。仅 Bind 阶段就增加约 98 ms。Bind 包含的具体工作未独立计时，不能把它全归因于规划。Base 等待点累计约 789 ms，与协议时间重叠。HTTP 差额还包括本地运行时工作，未逐项归因。
- [初版诊断](../../../project-notes/measurements/visitweave-node-batch-20261220/pilot/check.log) 仅跑了三个进程，Base 用深度零的递归模板，428 次交换、786.57 ms 协议、融合语句 PG 500.60 ms。第二版改用非递归模板后仍未追上 Off。两版没有交错测量，不能把差额精确归因给模板。

## 4. 预测模式受影响

[历史节点版](../visitweave-contao-node-20261220/means.csv) 的 Base 没有执行上述融合。此次 Adaptive 的协议时间由 170.53 增至 199.09 ms，Assume One 从 238.31 降至 198.87 ms。历史对照未同时重跑，数字仅用于识别变化方向。

- 此次两种估计都发布 2409 个页面对象，前四个请求各 601，one_level 仅 5。按[树和 oracle 重建](demand.csv)，对应应用需求分别为 64、145、111、601、5，合计 926。由此推算所需页面占已发布数约 38.4%，这是按请求内页面去重的集合推断，没有逐对象命中探针。Base 发布 921 个，其余 5 个由 one_level 直接读取。
- Adaptive 将关系查询返回行数从 Assume One 的 6694 降至 3915.33，后台关系语句的 PG 时间从 105.92 降至 65.41 ms。不过前台仍需补 61.33 次关系交换。两种估计的协议时间差约 0.22 ms，进程范围重叠。
- 当跨 visit 扩展停止时，新逻辑仍替已预取的调用补全 B。四层树上这一步足以拉取更多边界页面，Adaptive 相比旧版的 1216 个发布对象大幅增加。不能从这里推出所有树或深度表现相同。下一步应将能否融合与是否值得为每个小 block 单独启动后台事务分开评估，并独立检查预测边界处 B 的投入。当前未改变估计策略，也没有关闭等待点或修改业务代码。

[均值](means.csv) · [进程](processes.csv) · [请求](requests.csv) · [按操作](operations.csv) · [复核说明](../../../reproduction/visitweave-node-batch-20261220/README.md)
