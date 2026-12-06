# Conditional linked list

用于 SQLRegion 的合成 sanity workload，不是第三方业务应用。

每个夹具有 512 个 `RegionLink` 和 511 条 `RegionNext`。节点的
`continue_walk` 由固定种子 42 生成；p99/p90 是生成参数，不是写入模型的
概率。最后一个节点停止。每个 workflow 分别从位置 0、128、256、384
执行四次请求。每次激活累加节点值并 report，只有实际条件为真才 visit。

独立 Python oracle 顺着 fixture 边计算全部累计和报告。另行检查全部
节点字段、边、数量、actor 和所有权。没有 sleep、人工计算提前量或后台
Future 等待。

第一版编译器产生一个静态 SQLBlock 模板和一个条件自转移 SQLRegion。
运行中每个 origin 是该 block 的一次激活，不是把整条条件链重新命名为
一个确定性 SQLBlock。一次 region 作业通过一个递归 ID SQL 收集多个
完整 block 的结果，然后批量加载 payload。若前台走到预取范围外，继续
原生执行并可提交新的 region 作业；整个业务请求不保证只有两个 RTT。

模型只从真实 native visit 的入队目标数学习。未触发 visit 的已完成
激活记 0；异常、不完整或观察失配的 scope 不训练。前 16 个样本之前
采用有深度/行数上限的均值 1 探索，之后使用最多 4096 个激活的滚动均值。
SQL 从期望次数 1 开始累乘，下一 origin 的期望低于 0.2 时不再展开。
该一阶、同构模型没有声称捕获任意深度相关性或节点属性条件分布。

当前实现不融合任意多类型或分叉 region。实际查询遇到多目标扇出时，
完整保留当前 block 的全部结果，但不向其后扩展；未查询的后继不会被
发布为空结果。无条件 output-tree/deep 计划仍走原来的执行路径。

工作区实验入口：`reproduction/ttg-sqlregion-20261205/`。执行需要绑定的
Jac 工具链、已有测量 helpers 和独立 clarity1 PostgreSQL namespace；
这个目录本身不是独立数据库启动器。
