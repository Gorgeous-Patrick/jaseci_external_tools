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
