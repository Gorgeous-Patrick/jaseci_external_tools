## ERPNext · 子装配单位工序成本

**建议 C，限定为数值内核时可按 B 披露。** 有真实递归，且对当前数值域有独立算术证据。要称作有效的 ERPNext 生产单据负载，需先修正零数量和目标键表达。下文 BOM 指物料清单，单位工序成本不等于完整 BOM 总成本。

### 入口、条件和存储

**Source-confirmed。** frappe/erpnext@377d04a36ce3e5f779d32641b709ebefe7a4ddc0。以下简写对应 erpnext/manufacturing/doctype/work_order/work_order.py、erpnext/stock/doctype/stock_entry/stock_entry.py 和 erpnext/manufacturing/doctype/bom/bom.py。公开方法 work_order.py:2076–2130 make_stock_entry 查工单与仓库、验读权限，构造库存单并调用 get_items。stock_entry.py:3378–3403,3504–3512 在 Manufacture 工单路径调用 add_additional_cost。bom.py:1490–1527,1540–1577 另查公司科目、非库存物料与设置。stock_entry.py:4939–4966 get_operating_cost_per_unit 只有工单、BOM、多级标志及制造设置均匹配才选择相关递归分支；另有按工序实际或计划成本、直接用 BOM 基础成本的分支。此处确认源码调用路径，未在 Frappe 部署验证工单文档作为 get_cached_value 的实参在特定环境下能否走通。

**两个误判需排除。** bom.py:816–841 已计算本级 operating_cost，:961–994 也维护 exploded_items。非库存成本分支 :1507–1521 使用展开行和 IN 查询。但 :1843–1863 明确将初始值加在递归返回值上，递归读取缓存的本级 operating_cost、quantity，然后以 parent、parenttype、docstatus 和非空 bom_no 过滤 BOM Item。一次返回该父项的所有合格子 BOM 键和 stock_qty，按键递归，返回后缓存单位成本。没有证据显示该子函数直接读取持久化的跨层单位成本，亦不能将相邻分支的批量查询归给它。

**框架参考，部署 Unknown。** pyproject.toml:32 只给 Frappe 范围，取兼容下界 v15.111.0@82b27f94682a4cab673ad4259b7eb49b2a994b04，见 upstream/ERP/reference-frappe-v15.111.0/frappe。__init__.py:1185–1224,1245–1258 以文档键找缓存再取字段，utils/redis_wrapper.py:74–105 先看本地缓存再读 Redis。未命中时 model/document.py:154–207 会装载文档及非虚拟子表，实际传输可能远多于两个字段。相反，__init__.py:2028–2055 的 get_all 关闭权限过滤、默认不分页，进入 model/db_query.py:226–261 的 SQL 构造，并非直接复用缓存文档中的 items。未测冷暖文档缓存、单据权限、后台缓存失效或实际数据库配置，静态函数次数不代表 SQL 次数。

### Jac Off、有效性和小型复核

app/server.jac:12–34 中 CostRollup 启动 CostCollect。BOM entry 先按 key 去重，记本级成本和数量，再读有效 BOMItem。item entry 经 SubAssembly 要求一个子 BOM，存下父子和权重后继续 visit。app/assemble.py:4–29 以待决子项集合做自底向上的计算，重复贡献仍逐行算。请求内有序组装在 HTTP 内完成。与上游交错递归不同，这里分开了依赖采集和数值计算，改变了跨过程边界、持有的数据量、可融合范围和可重叠的计算。oracle.py:4–34 要求编号递增的 DAG，以编号逆序求值，prepare.py:30–36 使用浮点容差。

**Dynamically verified（离线函数复核）。** 运行 python3 -B workload-fidelity-audit/upstream/ERP/audit_arithmetic.py，结果见同目录 arithmetic.json。对实际绑定 fixture 取出上游原文件两个函数的 AST，用内存投影替代 get_all 与 get_cached_value，仅在当前有限数字域用 float 代 flt。与参测 assemble.py 及 expected.json 三者逐项相等。未运行上游服务或数据库。并独立按 Full19 results-s4/graph/input.jsonl.gz 的 erpnext_cost_rollup.events 操作序号、行号复核 Jac 已存逻辑轨迹。

| 请求及起点 | 单位成本含初始值 | 上游内存替身 get_all 次数 | 返回子行 | Jac 第17行 HasItem | Jac 第22行 SubAssembly |
|---|---:|---:|---:|---:|---:|
| root，bom:0 | 734.484375 | 255 | 380 | 255 | 380 |
| subassembly，bom:1 | 250.734375 | 128 | 189 | 128 | 189 |
| leaf，bom:6 | 156.875 | 63 | 92 | 63 | 92 |

**Inferred。** 661/1107 次关系 Access 对应子行转目标。上游已随行给出 bom_no，仍需获得目标的成本字段并查询其成员。Jac 在子对象上执行 seen 前就已查 SubAssembly，尤其共享目标即使已访问，其他 item 仍重复解引用。不能把这 661 次全部当作新增 SQL，也不能忽略冷 Frappe 文档可能更重。

**夹具真实性。** fixtures.py:4–21 建 255 个 BOM，254 条二叉子项加 126 条共享叶关系，还插入 254 条草稿干扰行。第三个操作名 leaf 不符当前规模，其实际访问 63 个 BOM。14 个 BOM 包括根的 quantity 为零。虽然数值函数 :1852 明确回退 1，但 BOM.validate :255–263 调 validate_main_item :626–638，会拒绝此值。validate_materials :708–719 也要求物料行。投影只需要递归涉及的子装配，不能由投影中没有普通物料行断言上游真实单据也没有。建议将零数量保留在异常测试，主数据改成正数，改正第三个操作名；另测外键随行、先查 memo 再加载子对象的对照。

| 维度 | 评级 | 证据 |
|---|---|---|
| Business logic fidelity | High | 只限递归单位成本函数，算术、权重及请求内复用得到核实 |
| Control-flow fidelity | Moderate | 先遍历后拓扑聚合，外部条件预选 |
| Data-dependency fidelity | Moderate | 真有层级发现，子键取法和去重时点变化 |
| Database access fidelity | Low | 文档缓存与子表行投影被替换，新增逐行目标关系 |
| Optimization opportunity fidelity | Low | 两阶段执行使读取更规整，单独目标跳和共享叶放大潜在分组空间 |

**核查清单。** 已查制造入口、前置条件、展开表、缓存参考、物料字段、有效域、共享、去重、算术和现有访问轨迹。Unknown 为真实制造配置、上游查询与缓存命中、实际单据分布、缩短目标链后的收益。现有 Jac 内部比较可保留；若更改模型或主夹具，重测该应用涉及的组别和指标。
