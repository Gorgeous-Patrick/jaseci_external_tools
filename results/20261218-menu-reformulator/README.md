# Contao 与 TYPO3 菜单 DBtime 对照

2026-12-18，应用在 clarity3，直连 clarity1 的 PostgreSQL 18.6。以下为每个五请求工作流的均值，单位 ms。每格依次列出 PostgreSQL 服务端处理时间之和、客户端协议时间区间并集。两项有重叠，不能相加。

| 菜单 | Sequelize / Reformulator | Jac Off | VisitWeave Adaptive | VisitWeave Constant-one |
|---|---:|---:|---:|---:|
| [Contao 部门权限版](contao/报告.md) | 125.57 / 231.87 | 215.31 / 372.99 | 100.71 / 162.55 | 133.55 / 195.63 |
| [TYPO3](typo3/报告.md) | 102.55 / 183.45 | 181.12 / 305.16 | 68.22 / 118.20 | 124.33 / 187.67 |

两套 781 页合成数据均保留原有的局部请求和完整展开请求。两项 DBtime 上，Adaptive 在完整展开请求中领先，其他四项均由 Sequelize 领先。整体结论依赖请求构成。

两个 JS 程序的原版 Reformulator 分析与转换均成功完成，未生成代码改动。预检查验证了原版与生成版各 10 对请求的输出和 SQL 序列一致。正式测量仅运行生成版，表中的 Sequelize 与 Reformulator 共用同一组数据。各应用的 transform 目录保留输入、工具输出、分析日志和空差异文件。

各组使用 3 个独立应用进程，轮换运行顺序。每进程执行 1 轮冷请求、2 轮预热和 3 轮测量。先按进程平均，再等权汇总。两种 VisitWeave 模式均启用等待点。

拉取 Git LFS 文件后，运行 `python3 verify.py` 即可在本目录验证源文件哈希与逐请求聚合结果，无需数据库。逐请求记录在 requests.csv，逐操作均值在 operations.csv，进程向量在 processes.csv。采集和原始复算脚本沿用研究工作区的路径与依赖，私有数据库配置和原始服务日志保留在原工作区。
