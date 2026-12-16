# VisitWeave 实验存储约定

更新：2026-12-16。用户明确要求机械盘用于旧日志和不在使用的数据库镜像。此约定适用于后续实验；历史实验的存储位置及测量结果保持原样。

| 用途 | clarity1 路径 | 介质 |
|---|---|---|
| 活动数据库、WAL、实时日志、镜像恢复后的工作副本 | `/data/fast/baichuan/visitweave/active/<new-owner>` | SSD `/dev/sda1` |
| 已完成实验的日志归档 | `/home/baichuan/data/visitweave/cold-storage/logs` | HDD `/dev/sdb1` |
| 不在使用的数据库镜像 | `/home/baichuan/data/visitweave/cold-storage/db-images` | HDD `/dev/sdb1` |
| 原有历史数据及暂停的 GB 实验 | 原位置 `/home/baichuan/data/visitweave/...` | 保留，不批量搬迁 |

目录已创建，当前 SSD 可用约 1.96 TB（十进制），HDD 约 1.78 TB；每次启动前重新检查容量。远程机器可读约定在 `/data/fast/baichuan/visitweave/storage-policy-20261216.json`；本地执行凭证：[storage-policy-applied-v1.json](measurements/visitweave-region-wait-fix-20261216/storage-policy-applied-v1.json)。

后续运行要求：

1. 新 harness/plan 必须显式绑定 SSD owner 路径；启动前核对 PGDATA、pg_wal、实时日志的真实路径与设备。旧冻结 runner 仍包含 HDD 路径，不能直接复用启动，需版本化迁移并重新绑定源码。此次未改写任何已冻结实验脚本。
2. 冷镜像先恢复到新建的 SSD 工作目录，再执行实验；不直接在 HDD 镜像目录启动计时实验。
3. 实时日志也写 SSD，完成并关闭后再归档到 HDD。复制后核对字节数与 SHA256、保存路径映射；只有明确可释放的重复副本才允许删除。失败证据、唯一副本和暂停实验保持完整。
4. fsync、synchronous_commit 保持开启；冷热存储分离不改变持久化语义。跨介质的历史与新结果不能当作同一实验条件混合统计。
5. 不变更系统挂载、其他用户目录、共享数据库或暂停中的 GB 实验。本次只建立目录和约定，没有移动现有数据或启动实验。

背景证据：[COMMIT 诊断](measurements/visitweave-region-wait-fix-20261216/COMMIT-diagnosis-zh-v1.md)。
