### 默认 V2、可选 Gremlin 与本次输入

**源码已确认。** LineageREST.getLineageGraph 的 GET 接受 GUID、方向、深度。实体服务先读带分类的 header，校验 ENTITY_READ 与 Dataset/Process 类型。AtlasConfiguration 默认 Gremlin=false，on-demand=false。V2 在 Java 中驱动递归，OUTPUT 从数据集沿反向 inputs 找 Process，再沿正向 outputs 找数据集。AtlasJanusVertex.getEdges 委托包裹的顶点 edges(direction,label) 并返回可迭代对象。只看到服务/API 层两跳依赖，底层可以使用事务上下文、邻接切片或后端批次；没有证据表明每个迭代器请求都会跨网。GraphTransactionInterceptor 的 GUID→vertex 线程缓存可避免重复查入口。可选 V1 走 Gremlin 脚本后处理边，脚本执行所在进程和后端物理交换仍依部署而定。没有用 Jac 复刻 V1。

**范围。** Dataset 起点，OUTPUT，depth=0 在 V2 转为 −1，递归检查非零。沿途中 V2 把当前数据集顶点 ID 放入 visitedVertices，先收关系再决定是否递归。结果中实体头按 GUID 记忆；默认模式按关系 GUID 抑制重复，LineageRelation.equals 使用三元组。关系数量上限判断针对结果集合，条件是已大于阈值，不能直接推成停止所有邻接访问。最终再对 header 脱敏，不以此裁剪前面的遍历。

**Jac 与验证。** 入口在目标 Dataset 上 spawn；数据集去重、Process 可重复进入，typed edge visit 同时调度关系与另一端。以 FIFO 待访队列替换递归 DFS。仅在关系非空、每个被访问 Process 有输出、标识一一对应、无敏感字段、不可变、上限不生效且只看最终映射和集合时有投影等价依据。边上额外存两端 GUID；无需从实体再求 GUID。prepare.py:61–78 对实体、边、owner、关系字段及预期集合做检查；oracle.py:53–96 另写迭代 DFS，未运行 Atlas 服务。

**动态复核。** 用当前 larger/42 生成器重建并逐项比对，cyclic_root、alternate_scc、isolated 的实体头/关系统计分别为 160/193、32/32、0/0。计数专跑发现 Dataset 81 次、Process 113 次关系读取。过滤回边不丢关系。另用内存副本删去 process:0 的输出，原夹具校验器拒绝。独立按 V2 入出边配对的集合不含该输入边，向原 assemble 传入已收集的输入边则仍保留它。这一反例只测试 Python 部件与源码条件，未运行改动后的 Jac 或 Java。参见 evidence/AT/check.json。

### 评价与 checklist

| 维度 | 等级 | 主要依据 |
|---|---|---|
| Business logic | High | 合法、授权、给定方向和深度的关系与头投影 |
| Control flow | Moderate | 两跳和去环一致，排队、发射、截断时机不同 |
| Data dependency | High | 输入与输出两跳确实存在，未预存可达结果 |
| DB access | Low | 图 API 换成远程 PostgreSQL 的边、端点物化 |
| Optimization opportunity | Moderate | 跨跳依赖可信，节省的协议交互受后端影响 |

**B**。可用于循环血缘遍历的结构案例；不可表述为相对 Atlas/JanusGraph 的通信收益。若扩大定义域，应先解决无输出 Process、上限及脱敏语义。

- [x] GET、V2/Gremlin 分支、Janus 接口、类型模型、访问控制、环与孤点、投影校验。
- [ ] 上游部署的边预加载、事务缓存命中与实际存储操作。有限深度及多权限结果未验证。
