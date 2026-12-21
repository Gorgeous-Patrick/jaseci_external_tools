# 大库 RTT 敏感性实验 · Client Protocol Time

本次在采集完成后更改主指标，离线复算 visitweave-full-20261220/r3 的原始进程均值，未新跑实验。历史 HTTP 主图及其加速比另行保留。

[三维合图 PDF](sensitivity-combined.pdf) · [PNG](sensitivity-combined.png) · [四模式均值、范围和探测值](rtt-protocol.csv) · [协议时间比值](rtt-speedups.csv)

合图三行纵轴统一表示每个完整工作流的 Client Protocol Time（ms）。每个请求取前后台从发送到 ReadyForQuery 的时间区间并集，再对工作流内串行请求求和。该值包含客户端处理，不能直接当作网络延迟。横轴是额外注入的往返延迟，0 ms 仍有原生网络开销。

仅使用 two_dbtime_log_on 的评价期。每配置在对应 RTT 下独立冷启动 1 次、预热 2 次，随后每进程 8 个评价工作流取均值，最后三个进程等权平均。误差线为进程均值范围。RTT 四模式表共 36 组、108 个独立进程。合图保持原有三个系列，表中另列 Assume One。独立 log-off HTTP E2E 及 PostgreSQL 累计处理时间保留作辅助分析。

| 应用 | 附加 RTT (ms) | Off | Base | Adaptive | Assume One | Off / Adaptive | Adaptive / Assume One |
|---|---:|---:|---:|---:|---:|---:|---:|
| JDrive | 0 | 258.30 | 19.18 | 18.97 | 19.54 | 13.61× | 0.971 |
| JDrive | 1 | 630.28 | 35.61 | 35.87 | 35.59 | 17.57× | 1.008 |
| JDrive | 3 | 1334.06 | 69.38 | 67.34 | 68.93 | 19.81× | 0.977 |
| OpenMRS | 0 | 2427.26 | 1459.25 | 174.59 | 177.83 | 13.90× | 0.982 |
| OpenMRS | 1 | 5984.80 | 2377.54 | 228.30 | 232.28 | 26.22× | 0.983 |
| OpenMRS | 3 | 13545.71 | 4191.62 | 326.19 | 324.27 | 41.53× | 1.006 |
| OpenFGA | 0 | 3445.55 | 3460.04 | 614.53 | 213.41 | 5.61× | 2.880 |
| OpenFGA | 1 | 8294.17 | 8460.90 | 1136.84 | 272.46 | 7.30× | 4.172 |
| OpenFGA | 3 | 18993.62 | 18903.20 | 2140.37 | 408.23 | 8.87× | 5.243 |

Off / Adaptive 越大，Adaptive 相对 Off 的协议时间降幅越大。Adaptive / Assume One 小于 1 才表示 Adaptive 协议时间更低。比值取两组均值之比。相近均值不足以下显著性结论，不能从曲线推算网络往返对端到端收益的精确贡献。

复算命令为 `python3 -B reproduction/visitweave-rtt-protocol-20261221/plot_large_db_sensitivity.py`。可用 `--source` 选择同结构的补充实验归档，用 `--output` 指向新目录。

## 与旧 HTTP 图的区别

论文合图 (c) 的纵轴、图注与正文应同步切换为协议时间。旧版 HTTP 加速比仍对应原有的独立 HTTP 测量，不适用于这里的图。
- OpenFGA 附加 3 ms 时，Off 的协议时间均值为 18,993.62 ms，三进程均值范围为 18,799.53–19,105.04 ms。
- OpenFGA 附加 3 ms 时，Base 的协议时间均值为 18,903.20 ms，三进程均值范围为 18,733.60–19,042.83 ms。

不能直接沿用旧版关于 Base 在三个 RTT 档位下都更慢的 HTTP 结论，应分别核对均值及范围。
