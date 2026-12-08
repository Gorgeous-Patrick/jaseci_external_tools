# ERPNext / OpenFGA visit 改写实验

本轮只测 ERPNext cost rollup 与 OpenFGA fixed-model Check 两个新增移植，不代替整个上游产品的性能测试，不改生产 TTG 编译器或运行时。旧递归实现及结果单独保留，不与本轮统计混合。

## 改写和语义边界

ERPNext 使用 CostCollect walker 遍历 BOM 与已提交 BOMItem，把标量读取结果交给无数据库依赖的 assemble 函数，自底向上计算成本。共享子 BOM 只读取一次，但每条 item 的权重都保留；按 position 累加；quantity=0 按 1 处理。assemble 仍在同一次 HTTP 内计时。有效输入是声明的数值 DAG 子集。

OpenFGA 保留固定的 direct OR userset/parent 模型、请求内 grant/tuple 缓存、分支局部路径集合、深度错误和条件时间窗。PermissionVisit 使用队首插入 visit 保持原串行 DFS 顺序；成功即 disengage，外层只 report 一个布尔值。不声称实现上游并发 planner、完整 CEL 或全部关系运算。纯测试比较旧递归语义与 visit 模拟的结果、读取顺序、入口顺序和短路/异常边界；实际测试另用独立 oracle 检查结果和完整物理状态。

## 数据与运行环境

本机运行 Jac；clarity1 上独立 owned PostgreSQL 通过 SSH 转发连接。每个 app 从固定 seed=42 的 larger fixture 新建数据库和用户。不同模式共享同一已验证 fixture，每个单元启动全新业务进程和模型状态，使用固定源码。每次单元前停止本地 setup/verification 进程并重启 owned PostgreSQL；业务进程开始前不读取业务数据。每单元结束另起 Off 进程验证完整节点、边、属性及 owner 不变。数据库 restart 不等于清除操作系统 page cache。保留原有数据库，不 DROP、不访问其他集群。

ERPNext larger 有 255 BOM 与 634 BOMItem，包含共享子项和非提交行；工作流依次请求 root/subassembly/历史 op_id=leaf。最后一个操作实际指向 bom:6 子树，不应称为单叶规模。OpenFGA larger 有 255 个主对象及两个 shared/cyclic group；工作流依次 direct/deep/deny/expired。都是构造 fixture，不是上游官方数据规模。

## 性能统计

三模式使用同一应用和 fixture：Off 为 `prefetching=none`；Base 开启 TTG fused/background SQL，关闭 `ttg_sqlregion_prediction`；Adaptive 在相同基础上打开该开关。两个 TTG 模式均为 `ttg_prefetch_model=always`，不是早期 Beta admission 模型。共同配置为 topology index 开启、prefetch limit=2048、一个后台 worker、thread 异步执行和 cross-root resolve 开启。完整配置在复制的 modes.py 和各单元公共设置中。这两个应用实际没有 SQLRegion，因此不能把本轮 Adaptive 结果解释为预测模型有效性测试。

Off、TTG Base、TTG Adaptive 各 3 个全新运行时进程；按 case/repeat 循环轮换模式顺序。每进程固定 1 cold、2 warmup、3 evaluation 完整工作流。因此共 18 单元、108 工作流、378 业务 HTTP。工作流的所有操作 HTTP 时长相加；每进程取 3 个 evaluation 工作流均值；主柱图取 3 进程均值的算术平均。保留全部 3 个进程点、操作级结果、冷/热阶段及配对比值，不以 9 个相关工作流冒充 9 个独立进程。

HTTP 包含业务执行、assembly、返回/解析和本轮共同观测开销。既有 post-response drain 在 HTTP 计时外，统一记录；不在业务 handler 内插入等待。三模式配置、实际 native mode、后台 job/wire、业务 oracle、前后完整状态与源码 hash 均单独核验。3 进程只支持描述性比较，不提供未经支持的统计显著性或总体等价结论。

## 动态计数

性能结束且 PG 停止后，另起 4 个 count-only 单元：两 app × Off/Base，各一个完整工作流，共 14 HTTP。记录外层逻辑 resolver Access（包含 memory/topology 命中），嵌套 resolver 去重；与真实 invocation、动态绑定尝试和 hash-bound compiler 成员源码位置相连。计数不使用静态模板数量代替动态执行次数。逻辑 Access、分组数量、SQL statement 数和网络 RTT 是不同单位，本图不将它们混用；物理 wire 记录另外保留。

严格 intraprocedural 基线仅合并同一次 ability/function invocation 内连续、可证明属于兼容读取单元的 Access；不跨 visit、函数调用或递归调用。它是保守分组计数，不是另一个已实现 SQL 执行器的性能。未覆盖读取逐个作为 singleton 保留；缺失证据为 unknown，不能填零。图同时列出 SQLBlock 动态数量及未覆盖 singleton，使“有效读取单元”比较不隐去未优化的访问。生产 registry 容量不改；完整被动 bind trace 与实际 native demand 的离线证明单独标明，不把超容量候选伪装为实际后台执行。

## 留存

每个成功单元的公开原始日志、响应、SQL/metrics 和源码上下文无损归档至 owned clarity1 目录，完整成员 SHA 校验/readback 后才按已授权精确清单释放本轮重复 RAM 文件。失败和原始旧实验不删。计数样本原始文件保留。报告交付包括两个主图、CSV/JSON、全部进程点、方法、fixture、源码与生命周期/归档索引。

## 留存上限与续跑版本

第一次 visit 测量在第 13 个单元完成后的公共证据累计留存检查处停止，旧 512 MiB 上限真实生效；不是业务 oracle 或数据库错误。此前 12 个完整接纳单元原样沿用（ERPNext 9 + OpenFGA r0 三模式）。该边界单元未接纳，连同后续单元共 6 个在新命名空间重跑。OpenFGA r1/r2 另建新数据库/actor，source/fixture 字节相同，每个 repeat 的三模式共用对应已验证 fixture；不携带旧模型、缓存或 DB context。原失败和未接纳样本留存且排除主统计。新的剩余 6 单元预算保留 2 GiB 总文件上限及原磁盘/远程 floor，重分配为最多 1 GiB 成功留存、512 MiB 活跃原始证据、256 MiB cache、128 MiB snapshot、64 MiB misc、32 MiB 临时 archive；这些分项总和小于 2 GiB。预测依据仅为实际文件大小，不是性能结果。
