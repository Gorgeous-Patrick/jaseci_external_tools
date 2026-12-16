# JDrive / OpenFGA 独立 R/W 变体小测试

已完成两个新变体，原 app、编译器和运行时未修改；GB 实验保持暂停。当前名称为 jdrive_rw / openfga_rw，后续可改名。

## 实际性能

单位 ms / 完整原生业务 workflow。先对每个进程的 3 次 eval 求均值，再对 3 个独立进程等权平均；括号为 3 个进程均值范围。没有把 9 次请求当作 9 个独立实验。

| 应用 | 模式 | 均值 ms | 进程均值范围 ms | 相对 Off |
|---|---|---:|---:|---:|
| jdrive_rw | off | 404.26 | 396.85–408.16 | +0.00% |
| jdrive_rw | base | 237.82 | 229.35–250.91 | -41.17% |
| jdrive_rw | adaptive | 251.25 | 233.36–281.76 | -37.85% |
| openfga_rw | off | 1263.88 | 897.48–1458.01 | +0.00% |
| openfga_rw | base | 1141.83 | 911.27–1582.18 | -9.66% |
| openfga_rw | adaptive | 1572.35 | 1129.42–2429.85 | +24.41% |

## 结果解释：明确事实与限制

- **JDrive RW 有明显的短测收益**：Base 1.70×、Adaptive 1.61×。两个优化模式各9个eval均 enqueued=1、published_paths=193、published_payloads=192、block_wait_count=1、worker_errors=0。优化覆盖写前读取；写后的正确结果是97个节点。两者的进程均值范围都低于 Off，本次证据一致。
- **OpenFGA RW 未显示可靠收益**：Base 均值低9.7%，但9个eval均未提交后台任务（conditional_base_native=1634）；不能将这个差异称为融合收益。Adaptive 均值高24.4%，9个eval均 enqueued=1、stale=1、published_paths/payloads=0、block_wait_count=0。即使开关为enabled，也只有匹配的可等待任务才触发实际等待；本场景未触发。后台工作未能发布供前台复用，写入又使旧任务失效，是明确的无收益工作。
- OpenFGA 三个进程均值波动很大：Off 897–1458ms，Base 911–1582ms，Adaptive 1129–2430ms。不能从此短测断言固定24.4%的策略惩罚，更不能把所有差异归给后台抢资源。主差异落在读写业务段；平均最终commit约4.8–5.4ms，平均外层drain为Off约0、Base0.23、Adaptive2.66ms，无法解释数百毫秒差距。业务段内各项CPU/SQL等待没有进一步隔离。
- 当前没有为这些结果修改策略或参数。若后续优化OpenFGA，应先检查该条件region为什么未形成可等待/可复用的具体需求绑定，以及写边界前是否能及时使用已取结果；不能绕过epoch失效或让写后读取使用旧快照。
- 本次主阶段总墙钟336.27秒，包括18个新DB/fixture、90次workflow、独立核验及收尾；这不是单次workflow延迟。所有不利结果保留。

## workload 与正确性

- JDrive：255 Folder / 255 Contains，保留原字段与两个 trashed 子树；完整可见目录读取 → 将 folder:1.trashed 置 true → 重新读取。完整 UUID/name/depth/path 逐项比对独立边遍历 oracle，193 个可见节点变为 97。
- OpenFGA：63 个主对象 + 共享/循环组，共 164 业务节点、196 边；bob 授权检查 → 唯一有效授权 expires 从 200 改为 50（now=100）→ 新 PermissionVisit 检查；结果 True→False。保留共享、循环路径判断及提前终止。这是授权有效期更新，不是关系删除。
- 18 个正式单元、90 个 workflow 全部返回值正确；写前/提交后在新 Session 从数据库检查全部业务字段、节点类型、完整边多重集、有向性、所有权以及稳定 Root 清单。每个 workflow 前原生恢复目标字段，恢复耗时单独保存且不进入主时间。
- 不手动清缓存，不替换查询结果，不关闭 seen/提前终止；优化模式验证 actual ttg_mode、region_prediction_enabled、block_wait_enabled、worker_errors=0 和全部 pending jobs 已清空。
- 原 app 源码 lineage 保存在 jaseci_external_tools/rw_workflow_suite/*/source-lineage.json。

## 协议与范围

- clarity3 运行本地 Jac，clarity1 PostgreSQL 18.6 专用新 owner，直连 TCP 55436；没有 DB 数据经 SSH 转发。旧 GB owners 和镜像未启动、未修改。
- 使用与暂停 GB 实验一致的冻结 runtime-large 快照；全源 SHA 在运行前后核实。Base/Adaptive 开等待点，后台 1 worker，Adaptive 使用 learned region estimator。
- 每 app×mode 3 个独立进程，每进程 1 cold + 1 warmup + 3 eval。按重复轮换 Off/Base/Adaptive 顺序。短测有意只用 1 次 warmup，不等于完整实验的协议。冷启动、warmup、所有进程向量均保留。
- 每个进程新建独立数据库和相同 fixture；创建和验证不计入主时间。DB/OS 缓存未强制冷却，不声称冷盘性能。模型在新进程重新开始，同进程学习状态保留。
- 主计时为 Context 创建、root/start 查找、两次业务读取与写入、后台 drain、提交和 Context.close 的总时间。没有 HTTP 层，不可直接当作此前 HTTP E2E；原生 JDrive report 的输出工作仍包含其中。drain/commit 是主时间内的分段，不能再次相加。
- 这不是 SQL/RTT 计数实验，也未添加 JavaScript/Reformulator 对照。共享主机负载和仅 C=3 的短测限制了细小差异的解释。

## 写入后的机制边界

冻结实现中 Session.mark_dirty 调用 invalidate_query_cache（server/impl/session.impl.jac:552、831）；后台 invalidate 取消旧任务、清理旧覆盖和快照（runtime/ttg_access_plan.py:1813）。_snapshot 与 enqueue 在 dirty/deleted/txn_changed 非空时拒绝导出/使用新后台图快照（:1831、1996、2027）。所以这次不强行跨写合并，写后读取走现有原生路径。返回值与独立落库检查通过支持本次两个具体场景的正确性，不证明多客户端并发写、任意关系更新或完整 OpenFGA 服务语义。

## 证据与复现

源码：reproduction/visitweave-rw-small-20261216/；两个 app：jaseci_external_tools/rw_workflow_suite/。
运行：python3 -B reproduction/visitweave-rw-small-20261216/run.py --stage pilot --attempt <新编号>，随后 --stage main --attempt <新编号>。分析脚本目前明确绑定 main-v1；复跑需改为所选新结果路径，不能覆盖本结果。
pilot-v1 为初始兼容检查；pilot-v2 加强完整物理/worker/源校验，两轮各 6 个 workflow 全通过，均不纳入正式统计。未改变业务、优化策略或运行时算法。首次编译缓存成本在启动阶段，不在主结果。pilot-v2 专用 PG 停止时出现较慢 shutdown checkpoint，最终停止成功；这不是业务 workflow 时间。
主结果 main-v1/index.json：18/18、exit 0、source_after_passed、PG status3/noPID、cleanup_errors=[]。每个单元 started.json/stopped.json/native.log/result.json 保存命令、PID、数据库名、日志、结果和峰值 RSS。未删除任何不利样本。私有连接凭据为0600，不在公开报告。
机器可读输出：summary.json、summary.csv、processes.csv、requests.csv（包括所有 90 次请求的分段及实际后台计数）。
