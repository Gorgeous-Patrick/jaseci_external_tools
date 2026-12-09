# OpenFGA 固定权限模型的串行语义端口

上游 commit `d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1`：
https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/internal/graph/check.go
以及 pkg/storage/postgres/postgres.go 中真实 tuple 读取。上游副本/SHA见 provenance.json，Apache-2.0。

这是固定 authorization model 的 Jac 语义子集，不是 Go LocalChecker 调度器/查询规划器的等价性能移植：
- document/folder viewer = 直接user授权 OR group#member OR viewer from parent；group member = 直接user OR group#member。
- PermissionObject 表示上述 userset；DirectGrant、UsersetTuple 是实际持久化关系行，关系类型及目标类型在 fixture 校验。
- 固定请求 user/context；本实验条件是半开时间窗口 not_before <= now < expires，简单条件本身不宣称必须预测。
- 支持直接允许、深处允许、拒绝、过期、共享子图、环。branch-local path 检测环返回False；depth32报错。按当前支持的固定relation，每个object只对应一种被查询关系，所以path/cache key中object足以唯一标识请求的object/relation/user。
- 正负tuple结果均有请求内缓存，原生Jac anchor缓存照常；不以取消应用缓存制造N+1。
- 使用固定串行union求值、允许时短路。上游union可以并发，且有planner/fast paths/跨请求cache；本端口没有复制这些执行优化，不能据此宣称TTG胜过完整OpenFGA，也不能用串行probe顺序冒充上游默认顺序。
- 本轮不覆盖 intersection/exclusion、wildcard、CEL一般表达式、malformed schema/context错误与取消/错误聚合的并发语义。不把这些路径改为静默允许。只向验证过的固定schema发起请求。所有三模式使用相同语义与执行方式。

fixture是7/63/255层级object加两个shared/cycle group的构造负载（并非255深度，主体是二叉层级），不是上游官方规模。grant放在root/最右叶/shared组；固定四种请求 direct/deep/deny/expired。oracle通过有效关系的最小不动点求权限，不复用递归DFS。图中的所有实体/字段/边在setup和postverify验证。

本端口的当前适合性已由下述实际测量和用户确认确定。权限结果始终由原生执行验证，预测不得成为授权依据。

## Visit variant (2026-12-07)

The current PermissionVisit walker uses front-insert visits (`visit : 0 : ...`) and request-local branch contexts to preserve the previous serial depth-first evaluation order. Direct grants precede userset traversal, the first successful branch disengages, and depth/cycle/time checks retain their order. Request-local grant/tuple caches remain. PermissionCheck emits one Boolean report after its inner walker returns. The original recursive source and documentation are preserved under `variants/recursive-v1`. This remains the declared serial fixed-model subset, not OpenFGA's full concurrent planner. Reordering visits may be unsupported by the current fusion certificate; coverage and performance must be measured.

## 适合性确认（2026-12-09）

用户明确确认本端口为适合的 benchmark app，纳入后续适合集合的 Off/Base/Adaptive 对照。Dec8 clarity1 DB / 本机 runtime 实测：Adaptive 每请求提交1个异构条件 SQLRegion；完整4操作 workflow 仍有3453次原生 Access、3453个单读动态 SQLBlock，提交4个 region。静态3种 block 模板不能冒充3个动态 block。Adaptive 比 Off 快68.67%；Base 慢5.28%的结果保留。这是条件 SQLRegion 融合案例，不自动替换 JDrive。

范围仅限上述语义子集和构造负载；原失败/未融合结果保留。适合不表示所有模式或规模都提速，也不等于已证明预测校准准确。权威登记见 [benchmark_candidates.json](../../benchmark_candidates.json)，完整方法与三进程向量见[Dec8 报告](../../../project-notes/measurements/ttg-visit-region-20261208/delivery-v1/REPORT-zh.md)。
