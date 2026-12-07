# OFBiz / Odoo 慢因调查

本次只读已接受的时间、操作计数、编译目录与业务源码，没有新跑性能、改 runtime 或改变应用。`evidence.json` 由 `reproduction/ttg-complete-report-20261207/diagnose_bom.py` 生成：18 个 app/operation/mode 行，两个已逐 SHA 核验的真实编译目录，当前业务源码 SHA 与捕获源码相同。

## 结论与量级

| 完整 workflow | Off ms | Base ms | Adaptive ms | Base / Adaptive 相对 Off |
|---|---:|---:|---:|---:|
| OFBiz | 3207.718 | 3285.410 | 3211.573 | +2.42% / +0.12% |
| Odoo | 1265.188 | 1435.682 | 1435.998 | +13.48% / +13.50% |

OFBiz Adaptive 不能称为明确退化；在三个进程的描述统计中接近持平。两者更共同的问题是：TTG 没有覆盖主要遍历，未减少前台 path/payload 查询，仍然产生后台工作。Odoo 的额外开销占基线比例明显更大。不能从这些结果精确分解 CPU、调度、SQL、解码和发布的毫秒。

以下计数已从“每进程三个 evaluation 请求总计”除以 3，是真正的**每个业务请求**口径；一整个 workflow 有三个操作。SENT 是协议语句数，不是 RTT。

| 每请求 | OFBiz Off | OFBiz Base/Adaptive | Odoo Off | Odoo Base/Adaptive |
|---|---:|---:|---:|---:|
| 前台 path SENT | 396 | 396 | 20 | 20 |
| 前台 payload SENT | 302 或 303 | 302 或 303 | 22 | 22 |
| 后台提交/完成 job | 0 | 1 / 1 | 0 | 2 / 2 |
| 后台 SENT | 0 | 9 | 0 | 18 |
| 后台 Ready | 0 | 2 | 0 | 4 |
| owner snapshot export | 0 | 1 | 0 | 1 |

OFBiz 的 payload 差异来自日期边界操作；同操作各模式完全一致。OFBiz 开启 TTG 的前台总 SENT/Ready 比 Off 每请求多 1，源码 `_snapshot` 中同步 `SELECT pg_export_snapshot()` 与此相符。后台 setup 包含 BEGIN、lock timeout、snapshot import、backend PID，之后还有 ID、payload 和连接复位工作；不能把9条 SENT误写成9次独立 RTT。Odoo 同样保留公共 snapshot/export/worker 机制。已知增加这些工作，但没有互不重叠时钟，不能声称它们精确解释了所有时间差。发布计数不是消费或 cache hit 证据。

## OFBiz：只预取了开头的根产品，展开循环没有被融合

真实 `OfbizExplode` 编译目录只有一个单成员 finite block，成员位置是 `server.jac:13:17`，即 `roots = [-->[?:Product]]`。SQLRegion 和 recursive_calls 均为空。

重工作发生在后面的 `while stack`：从 `stack[-1]` 取 frame → 读 ProductAssoc（含 from <= as_of < thru 日期过滤）→ 按可变 cursor 取 association → 读 child Product → 按 WIP 和 facility cache 决定是否读取 ProductFacility → 根据 nullable stock 字段决定是否 push 新 frame。整个 workflow 的1197次逻辑 Access 中，当前计数只有3个入口根读取关联到融合组，其余1194次保留原生单例。

这是具体的编译能力边界：通用 AccessCompiler 对 `while` 没有处理分支；for 分析结束也会遇到 `Loop continuation requires effect summary`。resumed_regions 明确不进入循环体。新的 recursive-call certificate 要求普通函数签名、一个节点参数和完整 helper 结构，不接受这个入口 ability 内的手写栈机。旧跨 visit 依赖证书也不是一般 while/frontier 分析。不能只忽略 `stack.append`：它决定下一次读取的 origin，属于控制/数据依赖；但 `output.append` 只累积输出，应与它分开分析。

**收益修复路线：**增加通用工作列表/显式栈的读取摘要，识别 Product → 有效 ProductAssoc → child Product → ProductFacility，以及 frame push 的条件。查询日期过滤、WIP判断和“任一 facility 两个字段均非 NULL”可以作为 SQL 条件（0.0 必须算存在）。request-local facility cache 影响重复读取次数；关联顺序、重复路径、数量与 scrap 计算仍由原生执行负责。可先做有界只读预取超集，不能使用全局 DISTINCT 去重输出路径，不能把未查询 origin 写成空结果。完整支持前，可先在已知 frame/product 边界融合一个有限读取块，但这只减少每层成本，不能假装已经融合整棵树。

## Odoo：已有批量读取，当前 TTG 覆盖的是两个入口小块

真实 `OdooExplode` 编译目录有两个单成员 finite blocks：`server.jac:14:21` 的根 ManufacturingBOM，以及 `:18:29` 的根 BOMLine 查询。SQLRegion、recursive_calls 为空。性能捕获每请求两个 job 与该目录一致，但这里没有逐job到member事件，因此不把目录对应关系说成逐job因果证明。

后面的主要工作本来就是 BFS 批量预载：

`current 产品集合 → 排除已正/负缓存的产品 → 排除 service → 一次 HasBOM 批查 → 一次 HasLine 批查 → 一次 Component 批查 → 下一层集合`。

随后 DFS 输出只用缓存，保留 variant/no-variant 过滤、路径重复和数量换算。当前编译器没有把这些**集合 origins、跨层字典更新、列表推导和 while 固定点**纳入一个读取计划。单 origin/跨 visit 的证书不覆盖它；这不是一个已经生成的大 SQLRegion 被模型预测错了。

每请求前台20条 path、22条 payload在所有模式都相同，而后台稳定增加18条 SENT和4次Ready。Base与Adaptive的计数完全一致、时间也近似，符合“没有区域可预测”的事实。比起OFBiz数百次前台读取，Odoo的原生基线已把大量对象折叠成少量批次；再为两个小入口块支付后台任务成本，收益空间更小。

**收益修复路线：**先支持已知集合 origins 的有限块：把 `eligible → HasBOM → HasLine → Component` 的完整依赖链放入一个 ID statement，再一次 payload；不是为每个 product 单独起 job。要证明 `active/phantom/service` 过滤、同一 product 的选 BOM 规则、空结果、正负缓存，以及稳定原生排序。之后才考虑把下一层 frontier 的固定点扩展放入递归 SQLRegion。对当前声明的唯一有效 BOM/同公司/兼容 UOM 子集可开始；不能直接宣称支持上游所有覆写、模板回退和多候选选择。

## 如何验证改动有效

1. 保持原 fixture、业务源和 oracle，先验证日期端点、WIP、NULL与0、共享路径；Odoo验证service/正常或inactive BOM/空BOM、variant、重复路径和数量。
2. 输出真实新增 certificate、dynamic member coverage；不能用静态“1个块”替代实际覆盖。
3. 仍使用 clarity1 DB、本机 runtime，固定同输入 Off/Base/Adaptive；重点看前台 path/payload 是否下降、任务数是否随节点爆炸、负缓存是否正确，而不仅看平均时间。
4. 将“避免无收益预取”和“扩大融合”分开做对照。如果只关闭当前一两个小块恢复到Off附近，只证明额外预取有成本，不证明已经获得BOM融合收益。不要增加前台等待点掩盖粒度问题。

如果先做低风险止损，应对**整个块**判断是否存在可服务的后续读取及净收益，或提供编译器证实的一次性立即单成员块的快速回退。不能把首个Access提前量外推到整个大型block。当前Base/Adaptive均采用Always admission，不能声称现有cost model已经会做此拒绝；改变它需要明确的新策略/ablation。

这些是有源码和计数依据的方案，尚未实现或重新测量。现有证据足以定位融合覆盖缺口和额外协议工作，不足以声称“模型CPU太慢”、全部cache miss或具体线程争用比例。
