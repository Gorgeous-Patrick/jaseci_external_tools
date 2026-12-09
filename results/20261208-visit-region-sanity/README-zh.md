# Dec8 跨 ability / 异构 SQLRegion sanity

[完整中文报告](delivery-v1/REPORT-zh.md) · [性能 CSV](delivery-v1/performance.csv) · [动态计数 CSV](delivery-v1/dynamic-counts.csv)

ERPNext/OpenFGA 18 个性能单元、6 个独立动态计数单元及 Deep10 larger 90 个性能单元均通过。DB clarity1、runtime 本机；完整方法、所有进程向量与源码/停机证据见 delivery-v1。旧失败 attempt 不池化。完整远端原始归档未复制进本小包，原始引用及 SHA 保留。

reproduction/ 是本次 harness/分析脚本的逐字副本，仍保留原 workspace 依赖；不声称本目录单独即可执行。源码复制映射见 source-copy-manifest.json。runtime 提交由 jac-ttg 独立管理。
