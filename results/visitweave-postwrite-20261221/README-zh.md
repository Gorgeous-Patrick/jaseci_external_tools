# VisitWeave 写后融合版 · clarity3 实验准备

本目录是独立实验配置。已完成源码回迁、已有设计清点和本地离线冒烟。没有在 clarity3 启动业务服务器、向 clarity1 写入数据或收集新的性能样本。provenance/REPORT-zh.md、summary.csv 和 jd-diag.csv 来自 clarity2 同机小库，不得作为新一轮数据。旧控制器不会自动选择这里的版本。

## 源码与配置

- clarity2 原始目录为 /data/baichuan/vw-lazy-1220/post4。prototype/ 的六个文件来自该目录，依照 results.sha256 逐文件检查。upstream.py 是原始模块对照，实际导入冻结快照中的同一文件。两个快照分别在 project-notes/measurements/visitweave-full-20261220/snapshot 和 visitweave-full-20261221/snapshot。按相对路径比对 2306 项，使用后一份。基础提交 dd5985001e852ffa4cb39d0e43b1916ba4f5be2f，容量覆盖 16384。
- 所有 Jac 组保留联合读取、延迟加载邻接、单起点 SQL 简化和事务内类型映射，保留原生缓存，关闭特殊 origin 缓存，关闭命名 prepared statement 复用。沿用完整实验模式配置，Off 不调度 VW，Base、Adaptive 和 Assume One 开等待点。1m 没有删除反向边匹配。
- 写后采用 owner_inline.py 和 enqueue.py。在具有未提交变更的 SERIALIZABLE 前台事务内，读屏障完成后，满足检查的确定性输出树或条件 visit 依赖可在原连接同步融合。条件分支要求开启 region prediction。保留对未完成任务、待删除对象、写状态、epoch 和发布的检查。没有把同步查询计为额外后台任务。typed edge visit、edge probe 等路径沿用此快照的回退条件，未混入其他试验分支。
- profile_vw.adapt(original_version, scratch) 接受原始、没有加载旧 runtime_check 的服务配置副本。使用全新 scratch，注入本目录和 prototype 路径。runtime_check 仅在 service-config-2.json 的业务进程安装。combined_shapes.py 供离线分析识别直接投影、联合查询、单起点 ID 和类型元数据。类型映射和快照导出保留在控制类和协议总时间内。写后查询记入前台，vw_owner_inline 只记录数量等信息。

## 离线复核

在此目录执行以下命令。

```bash
sha256sum -c --quiet SHA256SUMS
./check.sh
```

第二条在 /tmp 下创建独立目录，使用现有自由线程 Python、真实 Jac 导入链和观察器。通过模拟事务对象与构造 SQL 检查准入及分类，无实际数据库请求。第一次调试中缺少采集器环境变量，已在 prepare.py 补齐。最终干净缓存验证记录见 provenance/check.log 和 preflight.json。编译时原快照 ttg_access_plan.py:1693 有既有 SyntaxWarning。原型未改写该文件。

## 实验边界

scope.csv 只记录既有设计的规模。共 21 个工作负载、19 个数据库，主实验为 236 个先导和 789 个正式单元，补充为 66 个先导和 540 个正式新测。三个 6.5 GB 中点只能从同轮主实验复用。inventory.py 不调度，不携带旧样本。

正式启动前还需单独生成新批次的输出、归档、数据库恢复命名及调度绑定，纳入新目录源码哈希，不能直接重跑旧 chain.py。先在新副本验证菜单、只读树和两组 RW 的返回值、写入及复位、同连接写后查询和协议分类。确认实际 worker 数与同步发布分开，核对使用率观察器不会把写后同步读取记入异步预取分母。跨机和大库效果尚未测量。

准备时 clarity1 的 /data/fast 可用约 1.27 TB，归档盘约 1.65 TB，只检查目录及文件系统。未读取或恢复镜像内容。clarity3 本地约 1.4 GiB，按上一轮单元上限 900 MiB 和保留线 300 MiB，剩余空间较紧。新批次启动前重新核算容量，并将滚动证据与持久归档分开。
