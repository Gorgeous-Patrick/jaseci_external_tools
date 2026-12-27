# 投影改动的等价条件与风险

候选在 [inline_rows.py](../../../reproduction/visitweave-fused-rows-20261226/inline_rows.py)，通过进程内安装器注入。原始 Jac、post4、应用、数据库、论文和正式实验计划均不改动。下文行号均相对当前工作区。Jac 冻结目录为 project-notes/measurements/visitweave-full-20261221/snapshot/jac/jaclang。原叠加目录为 reproduction/visitweave-atlas-post4-20261222/prototype。

## 为什么可以少查一次

1. 在原 probe123.py 第 30–58、114–121、250–274 行，后台把查询结果物化成 vw_paths，按目标 ID 找首次出现位置，再按 a.id = k.target_id 连接 anchors，给这个位置附加对象。关系行仍然全部存在。PgStore.load_full 第 154–166 行只交出验证通过后需要的 ID。
2. 在两个获准的查询模板中，目标 ID 就是 n.id，n 已经是通过类型、方向、权限及业务过滤的 anchors 行。见冻结 runtime/ttg_recursive_call_sql.py 第 40–93 行及 runtime/ttg_visit_region_sql.py 第 36–55、88–119 行。data/impl/store.impl.jac 第 1–18 行明确 id 是 UUID 主键。对同一个只读语句快照中的非空 ID，后一次 join 只能读到同一行。路径中的 n.props 未裁剪，因此不需要再传 a.props。目标列只有 kind、fingerprint、root_id、src、dst、undirected、version 需要补传。
3. 候选只改输出臂的投影，不动递归前沿、过滤、绑定、分支门控、排序或行上限。原排序是 origin_id、rule_id、ord，新外层显式按相同字段排序。合法组内 ord 由边 seq、id 的窗口顺序生成，空标记和来源标记独立保留。重复访问仍得到重复路径，一个 ID 只构造一个原始对象。重复目标会再次传七个标量，故不能保证每种图形的流量都下降。
4. 仅在后台惰性邻接、目标为节点、无数据库端排除列表、12 列模板完全匹配时尝试。带边对象、特殊 edge probe、单规则封闭树和未识别模板保留原路径。JDrive 原逻辑另有 EXISTS 校验，不能直接套用。Off 的前台路径没有启用候选。
5. 新解包从该语句内第一次出现的目标构建 AnchorRow，复制引用给验证器。原 _props 同时接受文本和字典，逐字段检查依旧生效。见 runtime/ttg_recursive_call_rows.py 第 25–48、216–267 行和 reproduction/visitweave-e2e-native-20261226/reuse_rows.py 第 37–96 行。共享只在本次解包与验证之间，验证器只读。来源属性保持原状。缺列、空行附带对象、同一目标元数据矛盾都拒绝。候选不会主动向缓存存值。
6. 分组、去重、预算仍由 runtime/ttg_recursive_call_runtime.py 第 210–227 行等原逻辑决定。runtime/ttg_access_plan.py 第 2371–2401 行的 epoch、事务、等待、drain 及未命中回退没有变化。验证不通过不能当作成功的空结果。未关闭原来的排除检查，也未启用上次试过的客户端三项改动。

## 证据能覆盖什么

- 七个运行时字段的重建及原校验器对合法结果的判断可按上述条件推导。测试进一步核对可观测行为。缓存发布数量相同不能单独证明每个缓存值都相同。
- test_inline.py 覆盖布局、重复边、空标记、矛盾记录与拒绝不匹配的模板。test_differential.py 对原版 14 项递归回归做两路判定，要求均接受时结果相等，非法数据两边均拒绝。拒绝可早于旧验证器，测试沿用原异常文本来执行上游断言，不声称错误文本逐字相同。
- plans2 是最终形状的数据库对照。plans1 是保留后台连接匹配前的中间探针，未纳入结果。EXPLAIN ANALYZE 在只读事务中轮换，每项 1 次预热、5 次采样，分别报告规划和执行中位数。SQL 层的 DataRow 大小按原始文本列长度及 PostgreSQL 帧格式计算。它不同于 socket 读到的所有 PostgreSQL 消息总量。
- 未验证任意并发写、跨请求失效竞态、资源极限下计划变化、所有自定义类型和所有权限组合。新增字段可能改变规划器的选择，若有无序 LIMIT 的前沿恰好饱和，无法承诺选择同样的预取子集。正式集成前建议将适用条件固定在编译器模板和版本化行格式中，避免以字符串匹配作为长期接口。
