# SSD 四应用短测

用户授权：将刚才的四应用短测放到 SSD 再做一次。比较修复前/后 × Off/Base/Adaptive × 三个独立进程重复；JDrive、JDrive RW、OpenFGA RW、Watershed larger，共 72 个主测进程。前置验证是每应用 Adaptive 修复前后各一个进程，共 8 个。

沿用 analyzed-20261216 的业务、fixture、物理状态校验、计时和统计代码。support.py/bootstrap.py/cases.py 与该版本逐字节相同。runtime-binding.json 中的 before/after 两套源码及容量配置相同。每进程 1 cold、1 warmup、3 eval；主统计是每进程 3 次 eval workflow 均值，再取三个进程均值，全部重复和长尾保留。Watershed 一个 workflow 是三个业务操作的总和，其他应用一个操作；这是完整 native workflow 计时，不是 HTTP。每次测量前在计时外 ANALYZE，并校验统计行数。操作内包含上下文/根查询、业务、后台收尾、提交和关闭；读写应用在每次完整 workflow 内读/写/读。

本轮新建 clarity1 `/data/fast/baichuan/visitweave/active/visitweave-region-wait-ssd-20261216-<owner>`，PGDATA/WAL/实时日志同在 SSD `/dev/sda1`。端口 55436 直连，生命周期通过 SSH。启动前验证挂载和 rotational=0。保持 PG18.6.0、64MB shared_buffers、64MB max_wal_size、fsync/synchronous_commit 和原有日志配置不变。已有 HDD 实例不启动、不移动。

每个应用新建数据库，同应用进程顺序复用已完整验证的 fixture；每个进程重新初始化模型、连接池。DB/OS 缓存非冷缓存。原版与修复版及模式顺序轮换。结果绝不与 HDD 批次合并；SSD/HDD 的差值含存储、时间及实例状态变化，不作为纯介质因果估计。

限制与监督：本地保留 4GiB；单子进程 RSS 4GiB；远端保留 50GiB；服务器日志上限 1GiB。每秒监测本地子进程、每30秒只读检查远端容量/日志。验证单元超时300秒，主测按本轮验证最大耗时×8+30秒、至少120秒设置。失败立即保留并停止。源码结束哈希、子进程退出与专用 PG3/noPID 必须完成。服务器已有 duration 日志用于停机后的 COMMIT 分析，不增加热路径计时器。

执行：

```bash
python3 -B reproduction/visitweave-region-wait-ssd-20261216/run.py --stage pilot --attempt pilot2
python3 -B reproduction/visitweave-region-wait-ssd-20261216/run.py --stage main --attempt final1
python3 -B reproduction/visitweave-region-wait-ssd-20261216/analyze.py
```

记录目录：`project-notes/measurements/visitweave-region-wait-fix-20261216/ssd-*`；新凭据位于 owner-ssd-v2/private 文件，不输出或打包。当前只定义本批协议，是否完成以最终 index 和退出状态为准。

连接验证重试：pilot1 的新端口55437 TCP超时，无业务样本接纳。已终止核对身份的阻塞子进程，控制器exit1/source一致/PG3/cleanup空。pilot2 使用原已开放55436，启动前绑定空闲端口，NEW ssd-v2 owner 与配置；旧两个实例保持停止。未改变业务、样本或参数。
