# ERPNext 子装配 operating-cost 语义移植

上游 version-15 commit `377d04a36ce3e5f779d32641b709ebefe7a4ddc0`：
https://github.com/frappe/erpnext/blob/377d04a36ce3e5f779d32641b709ebefe7a4ddc0/erpnext/manufacturing/doctype/bom/bom.py#L1843
真实调用：stock/doctype/stock_entry/stock_entry.py 的 get_operating_cost_per_unit。
上游源码副本与 SHA 见 provenance.json；继承上游 GPL-3.0 许可。

本端口只包含 `_get_unit_operating_cost` 只读数值子函数，不包含写 Stock Entry、完整 Frappe ORM/Redis/HTTP 服务。有效输入是数值字段的合法无环 BOM DAG，子 BOM 非空；所有 BOMItem 有且仅有一个 child，draft 行真实保存在数据库并由读取谓词排除。保持单位成本、quantity=0 回退1、stock_qty 加权和 request-local unit_costs memo。有限数值输入无需模拟 flt 对任意字符串的转换；不声称支持全部 flt 输入域。BOM 数据在原生 Jac anchor 上按需载入和缓存；没有添加跨请求 Redis 缓存，因此不是与完整 Frappe 缓存部署的性能比较。所有三模式共用相同端口/缓存。

直接递归函数返回成本；不改成 visit、预展开闭包或预计算成本以迎合编译器。排序 position 是声明的确定性行顺序；上游未规定 get_all 行顺序，数学值相同，浮点 oracle 用1e-12相对/1e-9绝对容差。fixture 是7/63/255 BOM的构造负载，二叉子装配加共享叶，非官方规模；draft 行、零 quantity 和共享 memo 均保留。三个操作 root/subassembly/bom:6（较浅子装配；small时为叶）输入固定。

oracle 按 DAG 逆拓扑计算，不使用递归 native helper。setup/postverify 检查所有字段、物理节点/边、所属用户。候选适合性和当前编译器覆盖须由实际 catalog/运行确定，尚不承诺融合或提速。

## Visit / assemble variant (2026-12-07)

The current application uses CostCollect walker visits to collect each reachable BOM once and its submitted BOMItem rows. A request-local seen set preserves the original memoized read scope. A database-free `assemble.py` computes costs bottom-up inside the same timed HTTP request, preserving item-position addition order, repeated weighted edges, zero-quantity normalization and the initial cost. The original recursive source and documentation are preserved under `variants/recursive-v1`. This rewrite is not evidence that the compiler fuses the entire traversal; actual catalog and native measurements determine coverage.
