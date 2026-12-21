# VisitWeave 移植修订与功能复核

2026-12-19 ｜ Contao、TYPO3、ERPNext

## 结论

两个菜单的旧程序用整批子页判断分支，展开时又重新读取了部分已取得的页面。新版在一次请求内复用那批对象，保留已知为空的结果。Contao 还改变了权限传播和探测范围。ERPNext 的输入已经修正，在已声明的只读无环数据上，保留两阶段聚合有数值和依赖证据。

本次只做功能检查。没有改编译器、运行时、VisitWeave 策略、论文、旧结果或共享数据库。没有运行大库性能实验，也没有沿用旧版的融合率或加速比。代码基线为 jaseci_external_tools 的 `ba4d8e5c9a10a7bc7495cf9aa6a84e5ae9843e03`，运行时为 jac-ttg 的 `a7bdd86e5190c4a94abf48877b4d9e951ace86c3`。对照 [原审查](../results/20261219-workload-fidelity-audit/REPORT-zh.md) 的归档程序和预期输出。[机器可读记录](smoke-evidence.json) 包含逐操作读取批次、起点数、输出规模、夹具与轨迹摘要。

| 应用与原有业务子图 | 操作覆盖 | 已验证的变化 | 对旧实测的处置 |
|---|---|---|---|
| Contao departments，781 页 | 访客、员工、合作方、显示受保护页、限一层 | 继承保护，限制探测，复用子页 | 读取路径和输出均改变，需重测 |
| TYPO3 moderate，781 页 | 活跃路径、有状态、常驻页、首页、全展开 | 常驻页标为 active，复用整批探测结果 | 读取路径和输出均改变，需重测 |
| ERPNext larger，255 个 BOM，634 个明细节点 | 仍从 bom:0、bom:1、bom:6 开始 | 14 个零数量变成 1，第三项改名 bom_6 | 夹具版本改变，重建或更新镜像后重测该应用 |

## 1. Contao

**依据。** [Module::renderNavigation 和 getPublishedSubpagesByPid](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/modules/Module.php#L277-L338) 的 277–338、[468–496 行](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/modules/Module.php#L468-L496) 取当前层有序页面 ID 和每页的相关 EXISTS，再批量装载模型。EXISTS 只问发布、隐藏、类型和时间条件，后续权限可能仍把子菜单全部过滤掉。[PageModel::loadDetails](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/models/PageModel.php#L921-L1012) 由近到远处理保护设置。自身已受保护时使用自身组，未受保护时继承最近的受保护祖先。

**修订。** [server.jac](../conditional_candidate_ports/contao_navigation/app/server.jac) 的 ContaoNavigation.read 对自定义起点沿 NavChild 反向找初始保护范围。原五个请求都从根开始，无此额外反向读取。NavigationVisit.display 先按位置排序，区分公开、保护但组为空、指定组。会员不得进入仅访客可见的分支，show_protected 也不绕开此规则。显式子页限制替换继承组。只有获准的页面被加入 visit 队列。使用队首 visit 保留深度优先输出顺序。输出 protected 表示有效保护状态。

**hasSubpages 的取舍。** 对允许继续向下的兄弟页执行一次多起点关系读取，按已有 parent_id 分桶。桶中是已发布且不隐藏、尚待自身权限判定的直接子页。空桶终止，非空桶在对应 visit 中直接消费。被拒绝的父页和已到硬上限的页面不再触发后代探测。仍须取得当前层候选页才能判断其自身权限。没有在节点增加目标 ID、预存后代可见性或改写底层查询。已有图表达式未在一次普通关系读取中提供每个返回页面各自的相关 EXISTS 投影。逐页布尔探测会拆散兄弟批次，因此在此业务子集中选择了复用实际需要展开的页面。空叶仍可能参与批量探测。

**边界。** 这会提前持有获准兄弟页的下一层对象，峰值内存和载荷可能不同于 PHP 的 ID 加布尔值。仍是固定时间窗口的普通页面树，只模拟硬深度上限、会员和组。未覆盖预览、站点地图、转发、软上限、完整安全投票、路由、模板和 CMS 跨请求缓存。自定义起点只充当容器，外部模块选择该起点的授权不在本次范围。

[夹具和独立 oracle](../conditional_candidate_ports/contao_navigation/prepare.py) 从表中逐页回溯最近限制，独立于 walker 的传递状态。原部门树的层级、组、发布和隐藏分布不变。原来五组输出的页面、排序、层级和标题逐项一致。staff、partner、public_menu 各有 **72、38、555** 个 protected 从假变真，另两组没有差异。部门树在前两层已有严格的入口筛选，不能据此推断继承永远不影响准入。额外测试从 root/1/0 开始，访客得到空列表，员工和合作方分别得到两页与一页，还检查了空组、覆盖和显式显示。

## 2. TYPO3

**依据。** [AbstractMenuContentObject::isNext / isActive](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php#L1349-L1378) 同时检查 alwaysActivePIDlist。[isSubMenu](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php#L1435-L1512) 在同层批查下一层并缓存精简字段和判断结果。

**修订。** [TypoMenuRead 与 TypoMenuVisit](../conditional_candidate_ports/typo3_menu/app/server.jac) 将已有输入 always_open 映射到常驻列表。当前路径和常驻页均为 active，只有当前页为 current。expAll 只改变展开。实测旧版与新版只有 pinned 中 root/0 的 active 由假变真，仍非 current。开启状态探测时，保留同层批读的启用页面和空桶，在展开时使用，关闭分支就释放。未要求状态时继续按需读取。即使到了显示深度上限，要求输出子页状态时仍要判断下一层。

**祖先路径。** 每次请求沿真实父边逆向走一次，检查父节点唯一性与循环，路径集合供所有页面共用。[oracle](../conditional_candidate_ports/typo3_menu/prepare.py) 根据校验过的父子表构造路径，已去掉从键名前缀猜祖先的捷径。额外测试包含不透明祖先键和仅有禁用子页的常驻项。

**边界。** 上游菜单进入时可能已有 localRootLine。[RootlineUtility](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/core/Classes/Utility/RootlineUtility.php) 还有缓存和普通路径的批量祖先读取机会。此处只有当前页面作为请求起点。没有凭夹具补送路径，也没有直接写递归 SQL。在 moderate 的四个非首页操作中，每个仍有 3 次逆向关系调用。另一方向上，本子集可以直接复用完整的启用子页，可能比只缓存摘要的 PHP 路径少做工作。未模拟挂载、快捷页、语言覆盖及跨请求缓存。两种差异方向不同。

## 3. ERPNext

**依据。** 固定版本 [BOM.validate_main_item](https://github.com/frappe/erpnext/blob/377d04a36ce3e5f779d32641b709ebefe7a4ddc0/erpnext/manufacturing/doctype/bom/bom.py#L626-L638) 拒绝零数量。[get_op_cost_from_sub_assemblies](https://github.com/frappe/erpnext/blob/377d04a36ce3e5f779d32641b709ebefe7a4ddc0/erpnext/manufacturing/doctype/bom/bom.py#L1843-L1863) 在计算中有回退 1 的防御逻辑。两者分别适用于文档校验和计算。

**修订。** [fixtures.py](../conditional_business_suite/erpnext_cost_rollup/fixtures.py) 把原每 19 个 BOM 出现的 0 改为 1，其他数量仍为 2。[oracle.py](../conditional_business_suite/erpnext_cost_rollup/oracle.py) 在生成阶段拒绝非有限、非正和布尔数量，直接按正分母计算。原 leaf 改名 bom_6，起点与初始成本 7 不变。small 的确是叶，moderate 和 larger 分别可达 15、63 个 BOM。没有削减被访问的子图。

**为何保留两阶段。** [CostCollect](../conditional_business_suite/erpnext_cost_rollup/app/server.jac) 根据已提交的明细沿 HasItem 和 SubAssembly 发现子件，按 BOM 去重。每一条明细仍贡献自己的权重。[assemble.py](../conditional_business_suite/erpnext_cost_rollup/app/assemble.py) 在同一次请求内按依赖自底向上处理，每个 BOM 的单位工序成本为自身工序成本除以数量，加上每条已提交明细的 stock_qty 除以父数量再乘子单位成本。最后只加一次入口初始成本。子成本不决定再查哪条边。在不可变、无环、数值合法且每个参与明细恰有一个子件的范围内，先收集再计算保留了依赖和值。查询顺序、内存驻留和计算与 I/O 的交叠可能变化。

**验证和边界。** [测试](test_fidelity.py) 校验上游源文件 SHA，提取两个原始函数，在夹具投影上替代 Frappe 读取接口，核对过滤条件及请求内只计算一次的范围。三个规模共九个输入与独立 oracle 一致。larger 的 Jac 结果为 734.484375、250.734375、156.875，与审查存档逐项一致。Jac 需要由明细沿边取得子 BOM，而 Frappe 明细已有 bom_no。未复现 Redis、完整单据校验、普通无子 BOM 物料、库存写入或完整 BOM 总成本。草稿干扰行只是过滤测试。修正零数量不代表整张合成单据都通过了生产系统验证。

## 4. 实测边界与证据

下表为相同输入在本地内存执行旧版存档 walker 与新版 walker 的结果。按每次 Jac refs 调用计一个逻辑关系读取批次，包括空结果、批量多起点和逆向读取。不计 SuiteImport、校验、入口对象解析。旧程序使用原来各自的输出预期。**这些数值不能直接解释为 SQL 数、协议交换、动态 SQLBlock、加载对象数或耗时。**

| 应用 | 操作顺序 | 旧版各项 | 新版各项 | 合计 |
|---|---|---|---|---|
| Contao | guest / staff / partner / public_menu / one_level | 14 / 48 / 34 / 266 / 2 | 8 / 25 / 18 / 134 / 1 | 364 → 186 |
| TYPO3 | active / active_with_state / pinned / home / expand_all | 7 / 11 / 13 / 1 / 255 | 7 / 8 / 9 / 1 / 130 | 287 → 155 |
| ERPNext | root / subassembly / bom_6 | 本轮未重放旧 walker | 635 / 317 / 155 | 新版 1107 |

- **23 项测试通过**，含新增 8 项、原候选集 8 项和原 visit 语义 7 项。后两套含其他应用的纯测试。
- **隔离 PostgreSQL 18.6 冒烟**。每个夹具使用独立临时实例，回环地址和临时口令。Jac 导入数据后逐操作创建上下文，Sequelize 在同库同图上通过原普通视图读取。导入后和双方执行完毕后，核验节点、边、字段及归属。五个实例已全部停止。空库建表前每库两次 kv_state 缺表探测，对应 PgStore.ensure_schema 和 _schema_stamp 对 42P01 的处理，见 jac-ttg/jac/jaclang/data/impl/store.impl.jac 第 474–490、677–685 行。未见其他数据库错误。
- **共 27 组配对检查**。Contao moderate 156 页 5 项，TYPO3 small 85 页 5 项，ERPNext small 7 个 BOM 和 14 条明细 3 项。另两套边界夹具分别 9、5 项，包含复用部分常规输入。两端输出均与独立 oracle 一致。通过 [Jac 调用观察](run_jac.py) 和 [Sequelize beforeFind](run_js.js) 核对菜单读取的方向、起点、批次与次序。ERPNext 的 Sequelize 为 DFS，Jac 由 visit 调度，核对带重复次数的关系读取集合。未将两者的入口加载、事务、实际 SQL 和网络协议视为一致。
- **对照实现**。两个菜单的 [Contao JS](../conditional_candidate_ports/contao_navigation/sequelize/business.js) 和 [TYPO3 JS](../conditional_candidate_ports/typo3_menu/sequelize/business.js) 分别执行相同权限、分层批取和复用。自定义起点沿物理关系反查父页。[ERPNext JS](../conditional_business_suite/erpnext_cost_rollup/sequelize/business.js) 的业务函数不依赖请求名，直接复用原版，读取新版共同夹具和操作清单。三个应用的模型、视图、池配置分别逐字复用 reproduction 下 visitweave-menu-reformulator-20261218 或 visitweave-js-baseline-parity-20261212 的 ports 文件。视图只在测试建库时安装。没有手写优化 SQL。未运行原 PHP CMS、完整 Frappe 服务、生产 HTTP 栈或 Reformulator 转换器。

## 5. 哪些实验要重跑

1. **两个菜单**。新旧代码的访问轨迹不同。先重做编译目录、动态分组与条件依赖核对，尤其更新依赖旧行号的分析脚本。不要预设旧版 SQLBlock 或 SQLRegion 仍会触发。复核现有大库与新夹具、所属用户和边属性相符后，可复用未变的数据镜像。重新测 Off、Base、Adaptive、constant-one 的端到端、动态计数、预测准确度、协议交换、两类 DB 时间和预取覆盖及利用率。重新生成两套菜单的 Reformulator 转换并先校验结果，再同修订后的 Sequelize 比较。
2. **ERPNext**。旧库包含零数量，不能只改操作标签。应在新副本中修正全部副本的数量并重新校验，或重新生成镜像。重跑该应用适用的性能、动态计数、协议交换、DB 时间及利用率各组。既有转换若输入代码和依赖哈希一致可重新验证使用。成本结果相同不足以证明测量值相同。没有新增需评估的条件预测任务。
3. **其他应用**。本补丁不涉及其他应用的业务实现或运行时。无需为此重跑全矩阵。正式论文若换用新版，须同步更新涉及这三项的汇总、图表、版本和外部有效性说明。当前只保存修订版和验证证据。

## 6. 复核命令

从工作区 jaseci_external_tools 目录执行。使用同级 jac-ttg 和 reproduction 中已有的 FT Python 3.14.6、Node 18.20.8、Sequelize 6.37.7、pg 8.16.3 和本机 PostgreSQL 18.6。可用 --pg-bin 指定本地二进制目录。新建目录避免旧结果混入。

```bash
python3 -B -m unittest workload_fidelity.test_fidelity conditional_candidate_ports.test_candidates
python3 -B ../reproduction/ttg-replacement-visit-20261207/test_visit_semantics.py
out=$(mktemp -d)
export VW_SMOKE_CACHE="$out/cache"
python3 -B workload_fidelity/smoke.py "$out/memory" --memory --edge-cases
python3 -B workload_fidelity/smoke.py "$out/pg" --edge-cases
python3 -B workload_fidelity/summarize.py "$out/memory" "$out/pg" > "$out/check.json"
diff -u workload_fidelity/smoke-evidence.json "$out/check.json"
python3 -B workload_fidelity/prepare.py contao_navigation departments "$out/prepared"
```

最后一条仅生成并列的 jac、js 和 operations.json。另两个应用使用 typo3_menu moderate、erpnext_cost_rollup larger。旧的实验目录仍保存原输入和转换，后续运行应显式绑定新生成的目录。
