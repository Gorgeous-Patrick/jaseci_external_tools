# VisitWeave 等待点和后台重复提交修复

**Contao 的重复等待大幅减少，但短测中仍比 Off 慢。TYPO3 的 SQLRegion 展开保持不变。** 本次未调整预测参数、编译器、应用或 fixture。两个菜单继续使用上一轮独立变体和按起点复用的实验开关。正式应用与论文数据未替换。

## 机制

1. 以前查询解析器在检查原生 pairs 缓存之前就按编译形态键等待。现在只在缓存为空时保留提前等待的快速路径。缓存非空时先查编译形态和原生 SQL 参数键，原生关系与所需对象都在本地时直接消费。空结果也是完整答案。拓扑已有 ID 但缺少对象时仍允许等待。见 jac/jaclang/data/impl/query_planner.impl.jac 的 _sql_pairs 和 _resolve_pairs。
2. 在开启等待的非概率策略的有限 SQLBlock 提交前，用当前事务代次、访问主体、起点和每个成员对应的完整查询检查覆盖。已物化对象或同会话原始对象缓存可以满足 payload，已提交的任务不能算命中。只要还有读取未覆盖，就不以命中为由跳过整个 block。对部分起点未知也不推断其他读取已覆盖。
3. 对所有读取都依赖无法绑定为单个节点的局部变量的有限任务，直接保留原生访问。例如 Contao 的 visible 是列表，原后台只能绑定标量节点，工作线程无法据此发出对应关系查询。现在避免为此进行后台事务和快照交换。与真正的缓存命中分列统计。
4. 保留 SQLBlock 实例绑定与激活计数，未禁用等待点或改变树、递归及 SQLRegion 的展开策略。实现见 jac/jaclang/runtime/ttg_access_plan.py 的 payloads_resident、_finite_block_cached、_only_unbound_locals 和 BackgroundSQLRun.enqueue。

## 短测

clarity1 的独立 PostgreSQL 实例。相同应用源码、fixture、预期输出和既有容量配置，JAC_QUERY_CACHE_BY_ORIGIN=1。每组一个新应用进程，1 冷、2 预热、3 测量。每轮 5 个请求，HTTP 为五次响应时间之和。等待在 HTTP 内，响应后 drain 另列，不相加。表中是测量轮均值，前值取[上轮结果](../visitweave-origin-cache-20261219/means.csv)同开关行。没有独立进程间的置信区间。

|应用|模式|HTTP 前 → 后 ms|等待前 → 后 ms|后台任务前 → 后|协议 Ready 前 → 后|
|---|---|---:|---:|---:|---:|
|Contao|Off|501.7 → 502.7|0 → 0|0 → 0|296 → 296|
|Contao|Base|965.8 → 615.0|316.0 → 12.4|353 → 5|997 → 301|
|Contao|Adaptive|979.9 → 607.0|336.2 → 14.8|353 → 5|997 → 301|
|Contao|恒定 1|969.7 → 590.1|324.4 → 12.8|353 → 5|997 → 301|
|TYPO3|Off|410.7 → 415.1|0 → 0|0 → 0|268 → 268|
|TYPO3|Base|437.1 → 431.8|0 → 0|0 → 0|268 → 268|
|TYPO3|Adaptive|467.8 → 460.7|166.2 → 178.5|5 → 5|106.3 → 106.3|
|TYPO3|恒定 1|739.0 → 754.2|455.7 → 474.7|5 → 5|99 → 99|

Contao 三种优化模式每轮各跳过 172 次完整缓存覆盖和 176 次无可绑定起点的提交，剩下 5 次真实等待。Adaptive 前台 Ready 仍为 291，后台从 706 降至 10，响应后 drain 从 75.9 降到 12.9 ms。HTTP 下降 38.1%，相比本轮 Off 仍慢 20.8%。剩余约 104 ms 差距仅有约 15 ms 为记录到的等待，无法把余量直接归因到某个函数。Contao 仍为 2 个有限模板、0 个区域模板。

TYPO3 仍为 1 个块模板、1 个区域模板。Adaptive 和恒定 1 每轮各有 5 次区域启动，两项新跳过计数均为零。Adaptive 的三轮 HTTP 为 511.2、416.3、454.4 ms。不能据此判断微小的速度变化。本轮同时修复等待检查和两类后台提交，无法独立量化各改动贡献。

## 验证和复核

- [230 项测试](tests.log)全部通过。新回归用例位于 jac/tests/runtimelib/test_ttg_cached_wait.py。包含已知空、内存对象、原始对象、对象缺失、部分覆盖、失效和混合起点。开发中新增用例曾暴露一次旧等待调用未删除和测试替身缺锁，已修正并复跑。
- 8/8 组均通过业务 oracle、图状态和 drain 检查。共 48 轮、240 次请求，120 次纳入主均值。无 worker 错误，控制器退出 0，专属 PostgreSQL 已停止。
- [修复前后](before-after.csv) · [均值与向量](means.csv) · [逐轮](workflows.csv) · [逐请求](requests.csv) · [计划](plan.json) · [运行事件](events.jsonl) · [分析脚本](../../workload_fidelity/origin_cache/wait_results.py)。
- [增量补丁](wait-fix.patch)基于上轮的 [runtime.patch](../visitweave-origin-cache-20261219/runtime.patch)，已核对逐文件重建结果。短测入口在工作区 reproduction/visitweave-wait-cache-20261219/short.py，运行 init 再 run，使用全新 VW_RUN_NAME。原始执行目录在内存盘，持久化的核验摘要与计数在 project-notes/measurements/visitweave-wait-cache-20261219/http-evidence。
