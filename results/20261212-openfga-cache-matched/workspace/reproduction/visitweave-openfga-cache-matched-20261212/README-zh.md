# OpenFGA 请求内关系缓存对齐

旧实验与代码保持不变。本轮仅给 JavaScript 原版增加每次 workflow 调用私有的 tuple→target 查询缓存，按 tuple UUID 索引；actor、查询形状、排序和事务在该调用内固定。空/多目标列表也原样缓存，既有 arity 检查不变。不缓存授权答案、visited path 或深度判断，不共享跨请求状态。grant/tuple 应用缓存原已存在。

用原版 Reformulator 对新原程序重新分析与转换，生成代码不手改。

Sanity：比较 Sequelize 原版与 Jac Off 的每个操作/每个 evaluation workflow 的关系发现数据库协议交换；联合返回属性仍算一次。预期逻辑读可以重访，但相同关系查询只首次发 SQL。总交换另列 payload/control，不能要求不同物化机制总数相等。Reformulator 若实际改写，允许其比原版更少；不强制优化后的系统等于 Off。

沿用 clarity1 独占任务 PG、本机应用、larger/seed42、1 cold+2 warmup+8 evaluation、3新进程、轮换4组（Sequelize/Reformulator/Jac Off/Adaptive wait）。先各组一次小规模 pilot。原始 SQL、完整业务输出/数据库状态校验、后台 drain 和生命周期证据保留。
