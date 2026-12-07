# 完整实验定义（2026-12-07）

状态：用户已确认交付要求，尚未据此启动新实验或宣称完整实验已经完成。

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
