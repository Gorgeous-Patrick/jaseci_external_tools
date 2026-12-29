# Contao 四层短测 · hasSubpages 从查边改为批量查节点

2026-12-20，原 departments 数据，五个请求为一个 workflow。**主指标 Client Protocol Time 最低的是 Adaptive，170.53 ms，较本轮 Reformulator 少 19.2%，较 Assume One 少 28.4%，较 Jac Off 少 54.4%。** Adaptive 没有在每个请求上都领先，HTTP E2E 仍显著长于 Reformulator。原生 Off 的 1,000 次额外逐目标加载全部消失。没有修改编译器、运行时、论文或历史结果。

## 1. 新旧对照

每格为边探测旧版 → 节点批查本轮。时间单位为 ms，均为每轮 5 个 HTTP 的合计，先取进程内均值，再等权平均 3 个进程。范围为本轮三个进程的协议时间均值范围。

|模式|客户端协议时间|本轮范围|PG 处理时间|HTTP E2E|协议交换|
|---|---:|---:|---:|---:|---:|
|Reformulator|224.08 → 211.04|208.09–216.88|133.23 → 116.09|278.98 → 267.16|378 → 378|
|Jac Off|814.89 → 374.34|366.52–379.71|383.67 → 221.19|1,504.24 → 719.57|1,473 → 473|
|VW Base|786.11 → 373.71|369.15–380.58|381.41 → 220.72|1,542.66 → 755.00|1,360 → 473|
|Adaptive|247.63 → 170.53|163.09–178.61|168.32 → 111.79|1,158.18 → 647.09|105.67 → 151.67|
|Assume One|325.63 → 238.31|233.54–240.92|235.07 → 173.79|1,521.21 → 992.68|75 → 75|

旧版取自[同配置四层短测](../visitweave-probe-reuse-20261219/means.csv)，未交错重跑。五组本轮均重新测量。Reformulator 使用原工具成功生成但未改变代码的版本，[manifest](../../../project-notes/measurements/visitweave-contao-node-20261220/evidence/tool/manifest.json) 记录 changed=false。未改 JS、视图和数据。它的协议时间也变动了 −5.8%，所以不要把跨批次时间差全归因于应用代码。Off、Base、Adaptive、Assume One 分别下降 54.1%、52.5%、31.1%、26.8%。Base 和 Off 本轮范围重叠，没有证据表明 Base 在加速。短测不提供显著性保证。

### 本轮分请求协议时间

|请求|Reformulator|Off|Base|Adaptive|Assume One|
|---|---:|---:|---:|---:|---:|
|guest|9.49|19.53|19.62|29.31|47.57|
|staff|29.60|53.05|52.45|47.88|46.16|
|partner|20.08|39.77|39.83|36.10|50.36|
|public_menu|150.36|255.99|256.40|47.18|46.84|
|one_level|1.51|5.99|5.40|10.06|47.38|

Adaptive 对 Reformulator 的整轮优势集中在 show_protected 开启、要输出 601 页的 public_menu，单次少约 103.18 ms，其余四项合计多约 62.67 ms。对 Assume One 的差距主要来自 one_level、guest、partner。Adaptive 在 staff 与 public_menu 的均值略高。五次输入权重固定，不能外推到任意请求混合。

## 2. 业务语义与编译检查

- [NavigationVisit.display](../../conditional_candidate_ports/contao_navigation/app/server.jac#L14) 在子节点 entry 处理 guest_only、显式覆盖、继承和 show_protected。拒绝时不输出、不展开。起点只提供上下文，自定义起点沿父链找最近的限制。匿名访客只属于 -1，忽略伪造的普通组。受保护但没有获准组与公开页面不同。show_protected 允许显示受限页，仍保留 protected 标志。
- 主查询和探测均使用 published == True 且 hidden == False。候选页按 position 排序，直接 visit : 0 : pages。尚能向下展开时，以整个 pages 为起点做一次节点批查，收集 child.parent_id。没有预先按组过滤候选，也没有增加应用缓存或自写 SQL。到达深度上限即返回，最后一层不做业务探测。[fixture 校验](../../conditional_candidate_ports/contao_navigation/prepare.py#L46) 要求边的三个字段与子页一致。对本树和相同读权限，两种探测得到相同父页集合。未验证任意脏副本、多父图或不同底层 ACL。
- **另一个必要的实现调整**。只换查询的[中间稿](../../../project-notes/measurements/visitweave-contao-node-20261220/literal.jac)通过语义检查，但产生两个独立有限块、零个 Region。[证书诊断](../../../project-notes/measurements/visitweave-contao-node-20261220/certificate-first.jsonl)报 Unproved ownership of borrowed node list。原版沿子树传递节点持有的组列表。请求期间访客不变，最终版改传三态值，None 表示公开，True 或 False 表示受保护且本访客获准或未获准。每个显式限制重新计算，即使组列表为空。该状态只随遍历传给孩子。改动前后保留祖先继承和当前页覆盖；性能对比包含这项表达变化，未单独做耗时消融。
- [实际业务目录](../../../project-notes/measurements/visitweave-contao-node-20261220/evidence/after/contao_navigation/catalog.json)中 NavigationVisit 两版各有 1 个 SQLBlock 模板和 1 个自递归 conditional_visit_graph SQLRegion，外层 ContaoNavigation 为 0/0。旧块有两个 member，新块一个，批查标为 native_batches。**模板数不等于后台执行次数**。Adaptive 和 Assume One 各 45 个计时请求，每请求一次提交、发布、等待成功。Base 无后台 SQL。运行时 ttg_access_plan.py 1997–2007 仅给边探测保留确定的起始批次，普通条件 visit 在 Base 下记录 conditional_base_native，走原生读取。未发现出错、容量拒绝或快照取消。
- **深度限制有两个层次**。应用裁剪验证通过。编译器 ttg_visit_dependencies.py 约 584–595 只给边探测附加 probe_depth_hint，节点批查没有旧版的后台限深提示。one_level 只需 5 个候选，输出 3 个，无业务子页探测。旧两种预测器均只取 5 个对象。新 Adaptive 有 6/9 次预取 28 个、3/9 次 132 个，平均 62.67 个。Assume One 每次预取 601 个，额外 596 个。该项协议时间从 7.94、8.08 ms 分别增为 10.06、47.38 ms。这是后台多读，不影响输出。如果要求后台也严格不越界，当前节点写法不满足这一额外要求。

## 3. 日志中的 1,000 次加载

[逐请求复核](payload-requests.csv)使用驱动 SQL 哈希、后端 PID、请求及顺序对齐协议日志。边探测返回 n 条时，旧 Off 的 45 个非空批次均出现一次 n 行边加载和 n 次单行目标加载。与 query_planner.py 的 resolve_query_edges 逐边物化目标并校验 Jac ACL 的分支一致，详见[原审查](../../../project-notes/measurements/visitweave-contao-final-audit-20261220/REPORT-zh.md)。新 Off 在首个关系查询后没有单行 payload。九个计分 workflow 计数一致。

|Off 请求|关系交换，前后相同|原逐目标加载 → 现值|总交换旧 → 新|
|---|---:|---:|---:|
|guest|14|65 → 0|95 → 30|
|staff|48|155 → 0|223 → 68|
|partner|34|120 → 0|173 → 53|
|public_menu|266|660 → 0|968 → 308|
|one_level|1|0 → 0|14 → 14|
|合计|363|1,000 → 0|1,473 → 473|

旧 Off 关系查询为 182 次筛选页面和 181 次探测边。新 Off 是 363 次筛选页面，含 181 次批量节点探测。旧 payload 为 20 次固定加载、5 次首批页面、45 次批取边、1,000 次单目标。新 payload 为 20 次固定加载和 50 次页面批取。两版另有 40 次控制交换。新 Off 没有恢复早期 475 次的结果，因为 one_level 继续省下 1 次探测和 1 次加载。Base 原有 900 次单目标也消失了。原 Adaptive 和 Assume One 已无这类单目标请求，不能用消除 1,000 次解释它们的提速。

## 4. 预取覆盖与利用

下表为每 workflow 对象数，按请求内唯一对象去重，五次请求相加。排除固定上下文。D 是 Off 在实际展开及 hasSubpages 中需要物化的对象，P 是后台返回并发布的 payload。覆盖率为交集 / D，需求利用率为交集 / P，额外量为 P 减交集。无预取时利用率无定义。

|版本和模式|D|P|交集|覆盖率|需求利用率|额外|前台余量|
|---|---:|---:|---:|---:|---:|---:|---:|
|旧 Base|2,025|225|225|11.1%|100%|0|1,800|
|新 Base|926|0|0|0%|—|0|926|
|旧 Adaptive|2,025|5,305|2,025|100%|38.2%|3,280|0|
|新 Adaptive|926|1,216|790|85.3%|65.0%|426|136|
|旧 Assume One|2,025|5,305|2,025|100%|38.2%|3,280|0|
|新 Assume One|926|3,005|926|100%|30.8%|2,079|0|

**证据边界**。后台行数、发布数、前台协议与返回行数实测。对象交集由[离线脚本](../../../reproduction/visitweave-contao-node-20261220/analyze.py)根据无共享树、实际输入、已验证输出以及前沿各深度唯一的遍历行数和 payload 行数组合重建。逐请求确认发布数等于 P、前台余量等于 D 减交集。新旧共 360 个 Jac 计时请求均匹配。按免去前台加载的对象比例估算，有效服务比例与上述覆盖率一致。没有逐 UUID 消费事件，不能视为直接测得的缓存命中率或字节利用率。查关系、空结果及重复使用不是 payload。

旧 D 含边和目标的 ACL 加载，换成节点后分母改变。统一只看新版也需要的 926 个页面时，旧 Adaptive 与 Assume One 都覆盖 926，新版分别覆盖 790 和 926。若只看最终输出的 791 个页面，新版分别预取了 655 和 791。其余对象可能为权限拒绝或探测所必需，不能都算浪费。Reformulator 与 Off 不做 VW 预取。

**为何 Adaptive 交换更多但更快**。前台关系交换 30.67 → 69，前台 payload 20 → 27.67。后台仍为每轮 10 次协议交换，但遍历返回 5,930 → 2,735 行、payload 5,305 → 1,216 行。后台协议时间 203.68 → 86.04 ms，超过前台 43.95 → 84.49 ms 的增量。对比新 Assume One，Adaptive 多回前台读 136 个对象，但后台少取 1,789 个，后台协议时间少 131.83 ms。本轮未见前后台协议区间实质重叠。这里说明实际耗时分布，未做单因素因果拆分。

## 5. 正确性与可复核性

- [21 项已有测试](../../../project-notes/measurements/visitweave-contao-node-20261220/test-final.log)全部通过。[三版差分](../../../project-notes/measurements/visitweave-contao-node-20261220/diff.json)覆盖 small、moderate、larger、open、departments、custom、inheritance 共 48 个用例，含 4 个空输出。三版均逐项匹配独立 oracle，访问轨迹按业务角色归一后，候选顺序、entry、展开父页和批次一致。验证了匿名 -1、空组覆盖、最近祖先、guest_only、show_protected、叶起点、隐藏页及一二层限制。上游对照执行抽取的 PHP 导航逻辑与 SQLite 适配，未部署完整 CMS。28 例另走 PostgreSQL、Sequelize 和图状态校验，20 例在内存中运行。
- 四层 departments 每站 781 页、780 条 NavChild；clarity1 专属 PostgreSQL，数据库 6,499,088,063 字节。与旧四层测量共用冻结的 2,306 文件运行时快照和相同输入、目标、fixture、预期输出。容量沿用实验快照 16,384，工作区默认值未改。原生缓存开启，JAC_QUERY_CACHE_BY_ORIGIN=0，VW 等待点开启。三次独立进程按模式轮换，每个进程 1 轮冷、2 轮预热、3 轮计分。15/15 成功，450 次业务请求都通过，225 次计分。各进程前后验证选中子图与跨边，不声称逐行复核整个大库。初始脚本缩进、旧替换断言和中间稿目录断言在测量前失败，均保留日志，没有丢弃计时样本。专属实例已停止，未遗留未完成的 drain。
- Client Protocol Time 对每请求所有前后台发送至 ReadyForQuery 区间取并集，再按 workflow 相加。PG 时间累加服务端控制、解析、绑定、执行等处理时长。E2E 为各 HTTP 时间之和，含响应前等待，不含响应后 drain。本轮响应后协议时间为零。三者不能相加。交换按协议周期计，不能当成 SQL 条数。例如新 Adaptive 为 151.67 次交换和 186.67 条 SQL。
- [进程数据](processes.csv) · [业务请求](requests.csv) · [分操作](operations.csv) · [预取明细](payload-totals.csv) · [复算说明](../../../reproduction/visitweave-contao-node-20261220/README.md) · [退出与校验凭据](../../../project-notes/measurements/visitweave-contao-node-20261220/evidence/checks.json)。本轮没有启动正式实验。
