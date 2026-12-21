# VisitWeave 后续大数据库 RTT 敏感性实验

**分类：补充实验**（2026-12-16 用户确认）。与数据库总量/单次请求规模扩展性研究并列；不混入主实验矩阵。

**主指标（2026-12-21 更新）为每个完整工作流的 Client Protocol Time，单位 ms。** 对每个请求，从客户端 socket 发送前到对应 ReadyForQuery 取前后台所有协议区间的并集，包含响应后完成的协议工作。串行工作流按请求求和，重叠区间只计一次。保留原始前后台、重叠与响应后分项。该指标包含驱动调度与解码，不能解释为纯网络时间。

辅助指标保留独立关闭详细日志的 HTTP E2E 和 PostgreSQL 端累计处理时间（简单协议 statement duration，扩展协议 Parse、Bind、Execute，含响应后工作）。服务器累计可能跨连接重叠。三项不相加，也不可用相减精确分解网络成本。原序列、实验组、预热与采集流程保持不变。

- 应用改为 JDrive、OpenMRS concept-set、OpenFGA fixed-model Check。保留既有 Watershed/Keycloak/OpenFGA RTT 数据，不覆盖或冒充新应用矩阵。
- 复用新固定请求大库实验的已验证镜像，三个应用**各自数据库恢复后5–10GB**，不是三个库合计；对同一应用所有 RTT 点固定同一数据库、起点、输入、请求关联子图和缓存协议。数据库大小与请求规模均不随 RTT 点改变。
- 四组为 Jac Off、VisitWeave Base-wait、Adaptive learned-wait、Adaptive constant-one-wait。constant-one 仅替换预测系数，保持确定性条件、安全检查和扩展上限一致。
- 前台业务及后台 worker 连接经过同一延迟注入路径；用该路径上的数据库往返探测实际 RTT，不能只用 ping。既有用户要求取消10ms长档，不能未经新计划直接恢复；当前横轴为附加 RTT 0、1、3 ms，另列同路径数据库实测探测值。
- 每个 RTT/模式至少三个独立进程及新模型/连接池，在该 RTT 下执行相同预热序列后测量，不跨 RTT 继承模型。记录真实预测系数、扩展/停止原因、任务数、前台及总协议交换、预取利用率、等待和响应后 drain。
- 主曲线与加速比统一从评价期 two_dbtime_log_on 层的 all_protocol_union_ms 计算。各进程先对完整工作流取均值，再对三个独立进程等权平均，保留各进程向量及范围。按同应用和同 RTT 计算 Off / 目标模式。另报 Adaptive / Assume One，低于 1 表示 Adaptive 协议时间更短。不使用 HTTP 时间替补缺失点。没有交叉点也是有效结果，曲线不能精确分解减少串行往返贡献的收益百分比。

本次指标优先级调整发生在 12 月 20 日批次采集完成后。[更新后的合图与速度比](measurements/visitweave-rtt-protocol-20261221/REPORT-zh.md)使用同批已采集的数据，[离线脚本](../reproduction/visitweave-rtt-protocol-20261221/plot_large_db_sensitivity.py)替代该批次旧版 RTT 主图与 E2E 速度比口径。历史报告原样保留。

相关定义：[完整实验](ttg-complete-experiment-20261207.md)、[两个维度的扩展性研究](visitweave-scalability-experiment.md)。后续实际执行需绑定镜像、源码、规模/RTT档位、协议和资源预算。
