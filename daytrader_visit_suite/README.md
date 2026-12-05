# DayTrader Portfolio 读取适配

**适配标记：适合 TTG 的非递归扇出读取。终端 Access 融合修复后为一个整体 SQLBlock；100 持仓提速 60.61%，10 持仓慢 3.76%。**
总候选清单见 [benchmark_candidates.json](../benchmark_candidates.json)。

固定上游 `WASdev/sample.daytrader7`，commit
`643d04c100f75898003b5c98cde6b5f5015c613a`。`provenance/upstream.json`
记录原文件 Git blob 和 SHA256；保留 Java/JSP 原文、Apache License。

`TradeServletAction.doPortfolio`（435–459 行）先调用 getHoldings，再逐项调用
getQuote(holding.quoteID)。TradeDirect 的 getHoldings 使用 account/profile 子查询，
getQuote 以 symbol 查 quoteejb；每次方法调用都有连接/提交边界。
读取部分在有 H 个持仓时有 1+H 个逻辑数据查询，不能直接当作 Jac 的实际 RTT。
上游默认 MAX_HOLDINGS=10。holdings100 是显式扩展场景，不冒充默认规模。

## 移植范围与边界

- 仅移植 doPortfolio 的持仓/报价读取和 JSP 的成本、现值、收益计算。
  完整 servlet dispatch 的 getClosedOrders 会更新订单状态；未移植该写入及 HTML、会话通知。
- 已认证 Root 代表被选定的账户。OwnsHolding 对应 account 外键；QuotedBy 对应股票 symbol 外键。
  外键由独立校验检查，未把查询结果预先物化为输出或复制报价到持仓。
- 一个 Holding entry 发起一次报价 Access，保留多个持仓共享同一 Quote 的情况。
  不添加无意义 Visit、人工计算、等待、延迟或强制后台策略来获得融合。
- fixture 的价格是整数分、持仓数量是整数，覆盖 BigDecimal 运算的一个精确子集；
  不声称支持任意小数量或复现 Java 浮点转 BigDecimal 的全部行为。
- 静态只读数据、单业务客户端；Jac 请求事务不等同于 Java 多个方法各自提交的并发可见性。
  没有并发报价更新的等价性或完整 DayTrader 性能声明。
- getHoldings 无 ORDER BY，因此结果按 holding_id 比较，保留行数和重复股票，
  不要求数据库未声明的顺序。SQLite FK join 独立产生结果，不复用图遍历实现。

## 固定探针

| 场景 | 选中持仓 | 选中不同股票 | 逻辑读取调用 | 用途 |
|---|---:|---:|---:|---|
| empty | 0 | 0 | 1 | 正确性边界 |
| holdings10 | 10 | 5 | 11 | 接近默认持仓数量范围的构造夹具 |
| holdings100 | 100 | 50 | 101 | 显式放大扇出的构造夹具 |

每种夹具额外包含三个未选持仓和三个未选报价；只检查已选部分的输出，
同时验证所有物理节点、属性、边、方向、owner 和未选对象不变。
数量和数据由 fixtures.py 固定，不使用上游随机生成器。

运行无数据库测试：

```sh
PYTHONPATH=jaseci_external_tools python3 -B -m unittest daytrader_visit_suite.test_suite -v
```

标准 `adapter(app, scale, seed)` 提供 prepare_case/setup/verify/compare/operations。
运行器负责 Jac、clarity1 PostgreSQL、模式切换、冷启动、计时和资源生命周期。
基础测试不代表 native、SQLBlock 或提速已经通过。

## 2026-12-04 首轮实测

5 项基础测试通过；clarity1 PostgreSQL / 本机冻结 Jac，12/12 单元、132 次业务
HTTP 全部通过输出与完整状态校验，所有自有服务停止。每种规模/模式 3 个进程，
每进程 1 cold + 2 warmup + 8 evaluation；主统计量为三个 evaluation 进程均值的算术均值。

| 持仓 | Off ms | Always ms | Always/Off | 前台 ID 查询 Off / Always |
|---|---:|---:|---:|---:|
|10|30.549|185.921|6.086|11 / 11|
|100|248.610|1766.842|7.107|101 / 101|

实际目录有 3 个局部 finite 描述，其中两个对应持仓查询的不同 checkpoint；
它们不是三种业务查询，也不是整条链已经融合。当前 effect_graph 的 visit 后缀证明
与 access_dependencies 的固定索引阶段证明，尚未共同覆盖该多持仓 fan-out + 终端报价读取。
Always 未减少前台 ID 读取，却增加多个后台局部任务。没有修改编译器或概率模型。
上述时间含共同 wire/job 观测开销，不是纯 CPU 或完整 Java DayTrader 的性能。

完整结果与各次重复见
[中文试验记录](../../project-notes/measurements/ttg-daytrader-20261204/pilot-v1/RESULTS.md)。

## 2026-12-04 终端 Access 修复验证

上述首轮结果完整保留。修复通用编译器后，应用业务源码未改变：仍只 visit Holding，
Quote 仅作为普通 Access 读取。实际 catalog 为 1 个 output_tree SQLBlock、2 个静态
Access 成员；每个 Always 请求只提交一个整体任务。成功后台任务的 ID 阶段是
一个 SQL 语句、一个 send/Sync/Ready 往返，随后一个 payload/reset 阶段。

使用相同两种夹具、相同测量口径，另跑 12 个全新单元、132 次业务 HTTP：

| 持仓 | Off ms | Always ms | 变化 | 前台 ID 查询 Off / Always |
|---|---:|---:|---:|---:|
|10|30.567|31.717|+3.76%|11 / 2.75|
|100|247.328|97.430|-60.61%|101 / 2.54|

全部输出、完整状态与后台机制校验通过。10 持仓虽然减少读取，HTTP 总时间仍略慢，
不能宣称所有规模均提速；100 是扩展扇出探针。此处为 Always，未启用 cost model。
三个独立进程的所有重复和后台计数见
[修复后的中文报告](../../project-notes/measurements/ttg-daytrader-20261204/leaf-access-v1/RESULTS.md)。
