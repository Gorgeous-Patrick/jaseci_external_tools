# VisitWeave 条件 SQLRegion 等待点修复与 SSD 短测

核心修复已提交到 `Gorgeous-Patrick/jaseci` 的 `feat/ttg-sqlregion-visit-expectation`：**`3f4521fdcd2be011fdb3845a178322930e1f2b08`**，基线为 `3dceeed7f3b6be94f941a51d017447ab95cce758`。本包是配套实验记录，原 R/W 变体位于本仓库 `rw_workflow_suite/`。

- [最新中文报告：SSD 短测](evidence/delivery-ssd-v1/REPORT-zh.md)
- [汇总 CSV](evidence/delivery-ssd-v1/summary.csv)、[三次进程数据](evidence/delivery-ssd-v1/processes.csv)、[全部 workflow 数据](evidence/delivery-ssd-v1/requests.csv)
- [此前 HDD 结果](evidence/delivery-analyzed-v1/REPORT-zh.md)：包括两个 RW Adaptive 的回退，不删除、不与 SSD 合并。
- [COMMIT 诊断](evidence/COMMIT-diagnosis-zh-v1.md)、[SSD 提交日志汇总](evidence/ssd-commit-log-v1.json)、[实际 SSD/持久化配置](evidence/ssd-final-config-proof-v1.json)
- [存储约定](STORAGE-zh.md)：SSD 运行数据库/WAL/实时日志；HDD 旧日志及闲置镜像。暂停中的 GB 实验未恢复。

## 变更与验证

条件 visit SQLRegion 没有单一 SQLBlock ID，旧 enqueue 因此没有登记等待键；原生节点读取也未走对应 SQL 键等待。修复只增加经证书绑定的 entry-origin 原生查询等待键，并允许符合已有完整性/ACL条件的节点读取等待。保留精确 SQL/参数、原生回退、开关、epoch与写入失效行为；不改变预测策略或放宽查询结果校验。

40 项定向测试通过。SSD 主测 4 应用 × 3 模式 × 修复前后 × 3 进程 = 72 个进程，360 workflow/540 操作全部输出及数据库状态正确。三次进程均值均通过修复后不慢超过5%的工程检查；不声称统计等价。OpenFGA RW Base 仍比 Off 慢8.4%，如实保留。匹配主进程窗口的1626次 COMMIT 最长54.66ms，无超过100ms的提交；此窗口包含计时外准备/重置/验证，不是单次业务归因。

这是完整 **native workflow** 计时，不含HTTP；每进程cold1/warmup1/eval3，主值为三个进程各自eval均值的算术平均。Watershed每workflow汇总三个操作，RW在一个操作内读→写→读。数据、索引、模式和运行时容量配置一致；每进程测量前计时外ANALYZE。只将同为SSD的修复前后互比。协议及实际命令见 [PROTOCOL-zh.md](source/visitweave-region-wait-ssd-20261216/PROTOCOL-zh.md)。

## 完整证据和复现

`public-evidence.tar.gz` 无损保留 **2249个公开文件**，包含所有旧/新阶段的原始逐次结果、native日志、开始/停止PID记录、索引、源码副本、校验/统计脚本、故障/重试与源码绑定；不是只收录最终好结果。`PACKAGING-MANIFEST.json` 列出每个归档成员的原工作区路径、大小、SHA256，以及整包SHA。打包时全部成员解压读回并校验通过。

直接浏览的 evidence/ 是小型报告/数据副本。大体积 mechanism.json、原始 manifest 和其余完整结果在归档中。原始报告/JSON中的路径保持不变；部分相对链接以原工作区布局为准。可在**新的空目录**解压检查：

```bash
mkdir restored-evidence
tar -xzf public-evidence.tar.gz -C restored-evidence
```

归档保持 `project-notes/measurements/...` 和 `reproduction/...` 的原布局。重现需相同fixture、Python3.14 free-threaded环境、PostgreSQL18.6和自己的凭据/SSH配置；先按 runtime-large-plan/source hash、capacity-only.patch 与 production.patch 恢复测量源码，不能拿当前默认容量替代。执行前新建输出/专用owner，更新显式绑定的分析输入/输出路径；既有脚本故意拒绝覆盖历史输出。

原始服务器大日志和数据库仍在对应远程 owner 路径，不进入 Git；保留其路径、日志SHA和派生证据。密码/private-connection、编译缓存和完整运行时重复快照不入库。打包逐文件扫描实际本任务密码并验证未泄漏。没有修改 paper repo 或其他未提交工作。
