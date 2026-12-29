# 修订后工作负载的等待点短测

2026-12-19。使用[移植修订](../../workload_fidelity/REPORT-zh.md)的应用和 oracle，业务子图与之前相同，分别是 Contao departments 781 页、TYPO3 moderate 781 页、ERPNext larger 255 个 BOM 加 634 个明细。专用小库直接装入这些子图，未生成全库副本。应用在 clarity3，直连 clarity1 SSD 上新建的独立 PostgreSQL 18.6。采用 12 月 19 日完整实验的既有运行时 candidate 快照，源版本 a7bdd86e5190c4a94abf48877b4d9e951ace86c3，沿用原有 16384 容量配置。此次未修改编译器或运行时。

每应用每模式 1 个新业务进程，模式顺序按应用轮换。各模式先校验、ANALYZE、重启本次专用 PG，未清 OS 缓存。每进程 1 个冷工作流、2 个预热、3 个计时。表格为每工作流各业务 HTTP 耗时之和在 3 次计时上的算术平均，单位 ms。等待点已包含在 HTTP 内，响应后 drain 单列。所有启用模式均用 1 个预取 worker、等待点开启。Base 关闭预测扩展，Adaptive 为 learned，Constant 1 为 adaptive-one。总计 12/12 个单元、72 个工作流、312 次业务 HTTP，主结果含 36 个工作流、156 次 HTTP。输出及前后物理校验通过，无 worker 报错，控制器退出 0，专用 PG 已停。

| 应用 | Off | Base | Adaptive | Constant 1 |
|---|---:|---:|---:|---:|
| Contao，5 请求 | 471.03 | 609.30 | 598.10 | 602.73 |
| TYPO3，5 请求 | 406.92 | 481.84 | 449.71 | 465.16 |
| ERPNext，3 请求 | 1770.90 | 733.56 | 730.22 | 740.21 |

## 机制核对

以下只计业务请求。Ready 为观测到的 PostgreSQL ReadyForQuery 周期，包含控制操作，与网络 RTT、SQL 语句及应用逻辑读取分别统计。任务数为 started 事件数。

| 应用 | 业务块模板 | Off Ready | Adaptive 前台 Ready | Adaptive 后台 Ready | Adaptive 后台任务 |
|---|---|---:|---:|---:|---:|
| Contao | 2 finite | 296 | 291 | 610.67 | 305.33 |
| TYPO3 | 2 finite | 268 | 257 | 250.67 | 125.33 |
| ERPNext | 1 output_tree | 1807 | 39 | 6 | 3 |

- Contao 与 TYPO3 在应用内已经批读、复用下一层，当前编译目录仍只有分立的有限块。Adaptive 分别仅减少 5 和 11 个前台周期，后台却新增大量工作。Contao 的 public_menu 平均从 320.3 增至 398.2 ms，TYPO3 的 expand_all 从 296.1 增至 321.2 ms。这两个请求贡献了各自最大的绝对增量。计数支持这一解释，不能精确归因每一毫秒。
- ERPNext 保留遍历树融合，每个请求平均一个后台任务。三种启用模式均为 45 个总周期，加速约 2.39–2.43 倍。
- 三个应用均为 0 个跨块 SQLRegion 模板、0 个运行时跨块区域任务。逻辑计数约定中单块自成的区域与此处的预测扩展分开。实测没有触发跨块估计选择。三次同进程测量不足以区分策略优劣，更不能据此推断移植前后的净性能变化。

[均值与三个计时点](means.csv) · [完整工作流](workflows.csv) · [逐请求](requests.csv)。请求 ID 在进程内有效，联合 pid 使用。原始凭据在工作区 project-notes/measurements/visitweave-fidelity-short-20261219，调度和统计脚本在 reproduction/visitweave-fidelity-short-20261219。首次离线汇总因局部变量名遗漏未生成 CSV，修正后从同一批原始记录生成，没有重测或剔除数据。
