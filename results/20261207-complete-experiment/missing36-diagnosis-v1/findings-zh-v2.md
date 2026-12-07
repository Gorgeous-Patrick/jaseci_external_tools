# 四个 larger workload 的预取诊断（措辞修订 v2）

## 主结论

36 个 accepted cell 全部通过，运行时和 PostgreSQL 已停止。这里仅分析新补的四个 larger workload；此前 117 个结果以及之前六个性能 cell 都未合并进这些数字。

主统计是每个独立 runtime/model 进程内 3 个 evaluation workflow 的 HTTP 总时间均值，再对 3 个进程取算术平均。固定 fixture、每模式 n=3，结果是描述性的。

| workload | Off ms | Base ms | Adaptive ms | Base / Off | Adaptive / Off |
|---|---:|---:|---:|---:|---:|
| Keycloak attribute inheritance | 3,697.241 | 16,143.441 | 1,543.753 | 4.37x | 0.42x |
| Keycloak composite roles | 4,666.928 | 4,852.467 | 4,618.479 | 1.04x | 0.99x |
| OFBiz manufacturing BOM | 3,207.718 | 3,285.410 | 3,211.573 | 1.02x | 1.00x |
| Odoo phantom BOM | 1,265.188 | 1,435.682 | 1,435.998 | 1.13x | 1.14x |

重点是两种不同表现：Keycloak 属性继承的 Base 慢约 4.37 倍，Adaptive 快约 58%；Odoo 在 Base 和 Adaptive 都慢约 13.5%，而 Adaptive 与 Base 的汇总差只有约 0.02%。以下操作级计数给出了更具体的机制线索，但不能把计数换算成 CPU 或 SQL 耗时。

## Keycloak attribute inheritance：Base 反复为 helper 调用启动小任务

表中每个计数都是**每个进程的三个 evaluation 请求合计，再对三个进程取均值**；它不是单个请求计数。FG 是前台 `ordinary_path/payload SENT`；BG 是后台 job 数、协议语句 `SENT/Ready`；published 是运行时发布计数，不代表被原生查询实际命中的次数。时间列也按三个请求均值/进程，再按进程均值。

| 操作（计数为3请求/process总量） | HTTP Off / Base / Adaptive ms | FG path/payload Off=Base → Adaptive | Base jobs 完成；BG SENT/Ready；发布 path/payload | Adaptive jobs 完成；BG SENT/Ready；发布 path/payload |
|---|---:|---:|---:|---:|
| local | 12.787 / 17.799 / 11.740 | 3/15 → 3/15 | 0/0；0/0；0/0 | 0/0；0/0；0/0 |
| near | 17.733 / 34.540 / 19.305 | 15/21 → 15/21 | 6/3；51/12；3/24 | 6/3；54/12；3/24 |
| distant | 233.058 / 1,316.824 / 70.182 | 297/162 → 33/28 | 78.3/75.3；631.3/156.7；75.3/24 | 6/6；54/12；297/171 |
| absent | 1,676.385 / 7,377.377 / 762.583 | 2,313/1,146 → 745.3/375.3 | 388.7/388.7；3,112.3/777.3；388.7/24 | 21/21；189/42；1,767/873 |
| aggregate | 1,757.278 / 7,396.902 / 679.942 | 2,313/1,176 → 734.3/397.7 | 392/392；3,149.7/784；392/36.7 | 21/21；189/42；1,767/897 |

Base 的 `distant`, `absent`, `aggregate` 前台查询数与 Off 完全相同，却分别启动约 78、389、392 个 job；**这是每个操作的三请求总量**，折合每请求约 26.1、129.6、130.7 个 Base job。三个操作合计约 859 个 Base job（九个请求总量）。对应 Adaptive 每操作 6、21、21 个 job，即每请求 2、7、7 个，并显著降低这些操作的前台 path/payload 语句数。低层源码与此吻合：`group_values` 在第一次实际读取处调用递归 checkpoint；每个已到达 helper 调用会进入 `enqueue`，而 `enqueue` 在去重后为不同 origin 建 job。它还会在每次入队时先执行 owner 侧 `drain()`。计数支持“调用级任务粒度和重复 owner 处理成本很高”的判断；没有分阶段时钟，不能说多少毫秒来自 `drain`、worker SQL、payload、发布或 CPU。

同一 operation 粒度上，Base 的 `duplicate_skips` 均值为 `distant` 71.7、`absent` 400.3、`aggregate` 397；Adaptive 分别是 144、768、768。它们是被抑制的入队尝试计数，不能当作已执行的重复 SQL。编译目录显示 `AttributeRead` 有 3 个 blocks、1 个 region；这些请求级摘要没有把每个 job 映射到具体 block member，因此不据此声称某个特定 member 导致慢点。

应用语义必须保持：用户属性的 LIST 顺序/重复项、group 的既定顺序与首个非空结果停止、aggregate 行为、父 group 外键校验，以及原生递归/报告顺序。一个可研究的选项是把**已经实际到达**且仍符合原 Base 规则的多个 origins 合并为有界 set-based job，但它只覆盖当前已知 frontier；如果后续 parent origin 要等前一个结果与原生递归才知道，这种分批不能消除顺序依赖，也不保证减少总开销，不能据此声称单独 batching 就能修复 Keycloak 的 Base slowdown。不能把 Base 改成跨可选父 group 的确定性 SQL 递归：这会越过 Base 的原条件边界；Adaptive 的有界 continuation frontier 是不同策略，必须独立保持逐 origin 完整性、预算与过期检查。`duplicate_skips` 是被挡下的入队尝试，不等于重复完成的 SQL/job；发布的路径/payload 也不是 cache-hit 证明。

## Odoo phantom BOM：已有 BFS/负缓存，额外 SQLBlock 工作未减少前台计数

Odoo `OdooExplode` 的静态 compiler catalog 有 2 个 SQLBlock、0 个 SQLRegion。以下是每个操作三个 evaluation 请求/process的总量，再对三个进程取均值：Base 有 6 个 job、Adaptive 也有 6 个，即约 2 个/request；两种开启模式均为 54 条后台 `SENT`、12 个 Ready、发布 6 条 path 和 18 个 payload。每个操作有 3 次 snapshot export。没有 duplicate skip 或 stale 计数。

| 操作（计数为3请求/process总量） | HTTP Off / Base / Adaptive ms | FG path/payload（Off、Base、Adaptive 相同） | Base 与 Adaptive：jobs 完成；BG SENT/Ready；发布 path/payload |
|---|---:|---:|---:|
| blue_variant | 424.368 / 471.828 / 488.770 | 60/66 | 6/6；54/12；6/18 |
| red_variant | 431.960 / 464.279 / 472.493 | 60/66 | 6/6；54/12；6/18 |
| red_with_no_variant | 408.860 / 499.575 / 474.735 | 60/66 | 6/6；54/12；6/18 |

这些是同一口径的每进程 3-request 总计均值。前台 path/payload `SENT` 在三个模式都一样，后台则稳定增加 54 条语句/操作；因此计数没有显示前台查询数下降。源码本身已经按 BFS frontier 批量找 eligible 产品、读取 BOM lines/components，并用 `product_boms` 缓存正结果和 `None` 负结果，之后再以原生 DFS 生成输出。额外后台工作与现有批处理/缓存同时存在，是值得先查的直接重叠点；但当前摘要没有 exact-key cache-hit IDs，不能断言这些后台结果都未被使用。

Base 与 Adaptive 的 job/wire 数完全一致，且 catalog 无 SQLRegion，所以本例没有看到 Adaptive 的区域预测带来的额外抑制。具体改进方向： admission 必须看**整个 SQLBlock 的未来净价值**（所有必需 members、预期原生需求、可用 lead time 与 worker/发布成本），不能只用 block 中第一个/紧邻的 Access 当收益代理。在证明整个块能及时服务并减少真实前台查询之前，不要对这个 no-region workload 默认开启这两组 speculative block 工作。保留 BFS frontier 批量预载、负缓存、variant/no-variant 过滤、phantom 条件及 DFS 输出语义。摘要没有 exact hit 归因，不能据此做永久 suitability 判定。

## 有边界的通用改进

1. 对递归 helper，按请求/actor/epoch 合并已到达的同模板 origins 可以减少当前 frontier 的调用级任务，但对尚未发现的后续递归 origins 无能为力；它不是跨深度 batching 的保证。任何策略都必须保留前台原生递归和语义条件，不等待预测结果，也不将被剪枝的分支写成空结果。
2. 对没有 SQLRegion 的静态 SQLBlock，按整个 block 的未来净服务价值、原生需求时序及 worker/发布成本决定是否提交。不能用第一个 Access 预测整个 block 的收益。Static block 数不是收益证据；对已有 BFS 批处理与负缓存的代码尤其要确认 exact-key 命中。
3. 如果继续定位开销，最有用的追加字段是 job 到 block/member、origin、提交/完成/发布、随后原生 exact-key 命中的关联。把 `SENT/Ready`、job 数、payload 数和发布数分开；只有实际 SQL 或互不重叠的阶段计时才能支持 SQL/CPU 归因。

上述聚合和整块 admission 都是待验证的方案，不是已测试的修复。

## 限制与绑定

- 本分析严格按 `missing36-analysis-v1/summary.json` 所列 36 个 exact cell-summary 路径和 SHA 读取，总计 63,622,130 bytes；未打开 raw SQL/event log、外置 `metrics.json` 或 `block-evidence.json`。概要内的 request-role counts 与 native mechanism counts 足以生成逐操作表。
- `performance.csv` 的模式汇总及每进程向量保留；本文件的操作均值是描述统计，不是因果中介分析，不做显著性/总体结论。
- 没有 per-job SQL elapsed、非重叠 worker 阶段时间或 exact native query-cache hit IDs。因此尚不能将差异归因于 CPU、PostgreSQL 查询计划、数据传输、payload 解码或 cache publication。
- 新四 case 的 performance export SHA-256：`cc16f8836629db89cbb2fe59d0eb5f8b58bde103183e77a325a7b5d6327df7c2`；accepted plan SHA-256：`b5c9eb35c0c42c92057c8a5828c2ee8a836eb4ac9a2cf1f984438ec46dc336cb`。
- 每操作三进程时间向量、每进程 counter 向量及 36 个 cell-summary SHA 见 `per-operation-counters-v1.json/.csv`。
