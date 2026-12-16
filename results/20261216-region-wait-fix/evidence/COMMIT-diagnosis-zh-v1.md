# 长 COMMIT：只读诊断补充

本补充不修改已封存结果；数据库保持停止，未启动新的性能实验。

## 已确认

- `commit-storage-config-v1.json`：数据库目录位于 clarity1 `/home/baichuan/data`，ext4 `/dev/sdb1`，设备 ST2000DM008-2FR102，内核报告 ROTA=true。它是机械盘。另有 `/data/fast` SSD，但本实验没有使用。
- `commit-wal-location-v1.json`：WAL 与 startup.log 均在同一机械盘，不是指向其他设备的符号链接。
- 原配置 SHA 保持一致。停止实例的 postgres -C 输出：fsync=on、synchronous_commit=on、wal_sync_method=fdatasync、commit_delay=0、synchronous_standby_names 为空。这是配置文件解析结果，不是异常发生时逐会话 SHOW 的记录。
- 配置 max_wal_size=64MB、shared_buffers=64MB，log_min_duration_statement=0；完整语句耗时日志与数据/WAL 共享设备。日志写入负担可能影响存储，但没有独立量化。
- `rw-long-sql.json` 中旧批次最长 COMMIT 为 5944.845ms。最终批次 `final-long-sql.json` 中 JDrive RW Adaptive r1-after 有 1327.716ms COMMIT；OpenFGA RW Adaptive r0-after 有 1154.600ms COMMIT。匹配粒度为进程运行窗口，不是精确 workflow 对齐。
- 早期停止诊断记录 checkpoint sync=222.192s，checkpointer 为 D 状态、submit_bio_wait。这证明曾有真实的存储 I/O 等待。

## 解释与边界

同步提交需要 WAL 的持久化确认，而不只是修改内存中一个字段。因此很小的写事务也可能受到存储同步长尾影响。机械盘上数据页、WAL 和全量日志共享设备，结合上述同步等待，存储持久化是当前最有证据支持的嫌疑。

不能断言每次慢 COMMIT 都是 checkpoint 引起：最终 JDrive RW 的 03:13:57–03:14:01 长 COMMIT 发生在 03:14:55 checkpoint 开始之前；OpenFGA RW 03:15 的长 COMMIT 与该 checkpoint 时间重叠。重叠也不等于因果。checkpoint 的 write=216.508s 包含主动分散写入的节奏，不能直接当作 216 秒磁盘阻塞。

异常期间没有 backend wait_event、WAL I/O timing 和设备延迟采样（track_wal_io_timing/track_io_timing 均 off），因此尚不能精确区分 WALSync、WALWrite、WAL 锁等待或其他提交阶段成本；也不能声称所有 RW 回归都已解释。没有同步备库配置或人为 commit_delay 的配置证据。

## 后续建议

若继续验证，先在 SSD 上建立新的任务专用实例，保持 fsync/synchronous_commit 开启、数据/索引/持久化语义一致；以相同条件重测受影响的 before/after 组。同步采样后端 wait_event、WAL I/O 计时和设备延迟，以核对长 COMMIT。不要关闭持久化来获得更好数字。任何调整 checkpoint 或日志配置均须单独记录，不能与旧组混合比较。

参考：PostgreSQL 18 [WAL configuration](https://www.postgresql.org/docs/18/wal-configuration.html)、[Write Ahead Log settings](https://www.postgresql.org/docs/18/runtime-config-wal.html)。
