# SSD 上的等待点修复短测

结论：72/72 主测进程完成，全部业务/持久化状态校验通过，源码结束哈希一致，控制器 exit0，专用数据库已停止。四应用各模式的进程均值均通过修复后不慢超过 5% 的工程检查；这不是统计等价性证明。

## 修复后性能

单位：ms/完整 native workflow。每进程先 cold1、warmup1，再测 eval3；主结果为三个独立进程的 eval 均值的算术平均。不是 HTTP 延迟。

| 应用 | Off | Base | Adaptive | Base 加速比 | Adaptive 加速比 |
|---|---:|---:|---:|---:|---:|
| JDrive | 279.15 | 105.34 | 103.01 | 2.65× | 2.71× |
| JDrive RW | 378.14 | 228.57 | 224.97 | 1.65× | 1.68× |
| OpenFGA RW | 547.77 | 593.91 | 359.31 | 0.92× | 1.52× |
| Watershed larger | 3444.29 | 1047.89 | 1072.10 | 3.29× | 3.21× |

## 同为 SSD 的修复前后比较

| 应用 | 模式 | 修复前 ms | 修复后 ms | 变化 |
|---|---|---:|---:|---:|
| JDrive | off | 278.02 | 279.15 | +0.41% |
| JDrive | base | 105.74 | 105.34 | -0.38% |
| JDrive | adaptive | 111.12 | 103.01 | -7.30% |
| JDrive RW | off | 376.20 | 378.14 | +0.52% |
| JDrive RW | base | 222.46 | 228.57 | +2.75% |
| JDrive RW | adaptive | 227.45 | 224.97 | -1.09% |
| OpenFGA RW | off | 550.62 | 547.77 | -0.52% |
| OpenFGA RW | base | 568.30 | 593.91 | +4.51% |
| OpenFGA RW | adaptive | 354.39 | 359.31 | +1.39% |
| Watershed larger | off | 3481.88 | 3444.29 | -1.08% |
| Watershed larger | base | 1084.89 | 1047.89 | -3.41% |
| Watershed larger | adaptive | 1058.70 | 1072.10 | +1.27% |

OpenFGA RW Base 仍比修复后 Off 慢约 8.42%，并未因本次修复而变成有收益的模式。其修复前后总体均值增加 4.51%，三个配对重复变化约 +2.53%、+2.60%、+8.33%；因此“总体均值通过 5%”不代表每次重复都通过。JDrive 的进程间波动也保留在 CSV，不将少数更快进程解释为确定收益。

## 提交长尾

在 72 个进程运行窗口匹配到 1626 次 PostgreSQL execute COMMIT，最长 54.660ms，超过 100ms 的次数为 0，超过 1s 的次数为 0。这里包含进程的准备、重置和验证，不是业务 workflow 的逐次精确归因，也不是网络 RTT。

上一 HDD 最终批次两个异常进程中曾记录 1327.716ms、1154.600ms COMMIT；SSD 本批没有重现这种秒级提交。旧 HDD 批次与新 SSD 批次没有交错随机比较，实例、运行时间也不同，因此只能说新配置消除了本次观察到的秒级长尾，不能将所有性能差异精确归因于介质。

## 条件、正确性与限制

- clarity3 为运行时；clarity1 PostgreSQL18.6.0，TCP55436直连。新 owner 的 PGDATA/WAL/实时日志都在 SanDisk SSD `/dev/sda1`，停止后再次验证挂载。fsync=on、synchronous_commit=on、fdatasync、commit_delay=0；与旧批次相同的64MB shared_buffers/max_wal_size及全量duration日志。
- runtime before/after、fixture、业务源码、worker1、Base/Adaptive等待点和容量配置保持原样。唯一生产差异仍是两文件等待点修复；support/bootstrap/cases 与前一 analyzed harness 字节一致。
- 每应用新数据库，同应用复用严格校验后的固定fixture；每进程新模型/连接池；每次业务前做必要RW重置，完整前后物理校验。每进程测量前计时外ANALYZE。DB/OS缓存为热状态；cold只表示应用/模型进程首次workflow。
- JDrive RW 90个workflow均193→97条可见输出、trashed False→True；OpenFGA RW 90个workflow均expires200→50、allowed True→False。Watershed所有180个优化操作均enqueue1/wait1/published_paths784/stale0；路径计数不是SQL或RTT。修复后OpenFGA Adaptive 15个workflow均wait1/pub224/stale0。
- 完整native操作时间包含上下文/根读取、业务、后台收尾、提交和关闭；业务内部也可能提交。Watershed每workflow为三操作之和；其余为一操作，RW读/写/读发生在该操作内部。等待点时间已包含在业务时间，不重复相加。
- 主测共360workflow/540操作，其中eval216workflow/324操作；主控制器用时438.5秒。另有8个前置验证进程，未混入主统计。所有主测样本保留。

## 重试与复现

首次 SSD 验证使用新55437端口，TCP超时且没有业务样本接纳；核对PID后终止该阻塞子进程，控制器记录失败并停止专用实例。失败输出保存在 ssd-pilot1。随后使用空闲且已开放的55436、另一个新SSD owner，ssd-pilot2 的8项全部通过后才进行主测。两次实例和失败证据均保留。

源码/命令：[PROTOCOL-zh.md](../../../../reproduction/visitweave-region-wait-ssd-20261216/PROTOCOL-zh.md)。实际命令及PID/start/end/exit、逐进程source副本在 ../ssd-final1；原始逐次结果为各cell/result.json，日志为native.log。

- [汇总 CSV](summary.csv)、[三次进程数据](processes.csv)、[全部 workflow 数据](requests.csv)、[机制与校验](audit.json)。
- [最终索引](../ssd-final1/index.json)、[COMMIT汇总](../ssd-commit-log-v1.json)、[SSD与持久化配置证明](../ssd-final-config-proof-v1.json)。
- before/after运行时源码与SHA在 ../runtime-binding.json；实际源快照在 ../ssd-final1/source-before.json 和 source/。私有凭据不纳入公开清单。
- 此报告是短测，不替代完整应用矩阵，也不修改已有 paper 数据。GB 实验保持暂停。
