# OpenFGA：JS 请求内关系缓存对齐（2026-12-12）

[中文报告](workspace/project-notes/measurements/visitweave-openfga-cache-matched-20261212/REPORT-zh.md) · [逐操作 sanity CSV](workspace/project-notes/measurements/visitweave-openfga-cache-matched-20261212/sanity-v1/relation-parity.csv) · [交换分解 CSV](workspace/project-notes/measurements/visitweave-openfga-cache-matched-20261212/classified-v1/stacks.csv) · [代码补丁](workspace/reproduction/visitweave-openfga-cache-matched-20261212/application-cache.diff)

已完成 clarity1 DB / 本机 runtime 的 4 pilot +12正式进程，592业务HTTP，0失败单元/0重试。3新进程×8 evaluation workflows中，96个配对操作点的关系SQL协议交换完全一致：Sequelize / Reformulator / Jac Off均为2693/workflow（direct1、deep896、deny898、expired898）。Payload和控制交换单独统计，不要求总交换相同。

JS新增每次workflow调用内的tuple→target缓存；路径、visited判断、时间条件、结果顺序和授权语义不变。原版Reformulator重新运行并生成代码，本次未改写；没有手写批量查询冒充工具输出。VisitWeave源代码与模式未变。旧研究结果保留。

`workspace/` 是本轮实际文件的逐字节快照，`copy-manifest.json` 给出原路径、workspace相对路径、文件SHA及体积。恢复时按原工作区布局放置，并使用报告中列出的已有冻结runtime、原版工具及harness依赖。**本包不是独立的一键部署包**；绝对路径是原实验来源，不能把复制目录直接当原工作区执行。机器可读SQL形状/计数、CSV和分析脚本可以离线复核。

已保存原始/生成JS、实际分析日志/diff、纯语义校验、冻结配置、逐进程/请求统计、生命周期、归档与成员SHA。完整SQL/输出原始归档仍在任务专用clarity1 owner目录，按completed-cell-index恢复。没有复制数据库密码、JWT密钥、私有配置或缓存；没有改动论文仓库或既有图样式。
