### Contao · 固定根的权限导航子集

**Source-confirmed。** 以下 PHP 路径相对 upstream/CT/core-bundle/contao。modules/ModuleNavigation.php:29–47、53–83 由前台 generate 经 Module.php:210–215 到 compile，按指定根或当前页面 trail 取起始页。Module.php:277–376 的 renderNavigation 先取得全部有效兄弟，再逐项 loadDetails，跳过对登录会员隐藏的页。对受保护页，展示保护页选项或会员组许可可使其继续。存在可见子页且层级允许时递归；转发、URL 异常和模板逻辑还可能改变最终输出。Jac 对应普通页、固定发布窗口、无预览、非站点地图、硬限或不限制，取前序行投影。操作名 public_menu 实际传 show_protected=True，访客也展示保护页，不应解读成匿名只能看到公共页，更不表示能访问正文。

**最重要的物理差异。** Module.php:475–496 的 SQL 对 p1 返回 ID，并用同句 EXISTS 计算 p2 是否存在。随后一次 findMultipleByIds 对缺失模型发 IN，findById 可从 registry 取回。DCA 声明 pid,published,type,start,stop 索引。这个路径没有逐页探测 SQL 的必然要求。Jac 的 NavPage 仍筛 published/hidden，组检查在应用端。这一点保留。改变发生在另一次以 pages 为多起点的图读取，它枚举孙页并从对象取 parent_id，发生在逐页组检查之前。即使 one_level 不下钻也会执行。关联 ID、候选对象和子树探测的成本可能被放大，同时下一轮可能复用已装载对象。不能把所有差额归给 VisitWeave 算法。

**继承差异。** models/PageModel.php:921–961、1007–1011 对未保护且有保护祖先的记录可继承最近保护祖先的组。findParentsById 会逐父调用 findById，已注册祖先未必产生 SQL。tl_page.php:473–487 中 groups 虽声明 lazy 关系，loadDetails 直接反序列化；不能据此声称逐组查询。移植把 groups/restricted 当局部字段。以 staff 的 root/0/1/0 为例，evidence/CT/expected.json 对它标 protected=false，父 root/0/1 为 true。按上游布尔映射与该继承规则，子页应继承保护。直接扫描各操作输出，将本地未保护且任一返回祖先受保护的行计一次，staff、partner、public_menu 分别有 72、38、555 行。这个统计仅表示潜在字段差异，未观察 PHP 输出。对同一身份从固定公开根开始、父链必须先通过、继承同一许可且无其他例外时，重复检验该许可不改变下钻。换成直接从受保护部门内部起步就没有这一保证。

**Dynamically verified，仅现有 Jac 数据。** H/review_protocol/e2e-contao_navigation-main-{0,1,2}-off.json.gz 的 requests 按 evaluation 筛选，每项 24 条的以下计数相同，均另含 8 次控制。ID 形状 b0a97d1f 含两个 n1.props 布尔过滤，返回目标和边 ID。左侧行数来自 Jac 移植 oracle。图计数中 182 个展开位置和 182 个批量探测合计 364 次逻辑关系读取，恰与本批 Off 的 ID 总数一致。上游相关 EXISTS 并无这 182 次独立探测边界；不能直接从 364 减去 182 就声称得到了上游 SQL 数。

| 操作 | 输出行 | ID | payload | Ready |
|---|---:|---:|---:|---:|
| guest | 24 | 14 | 8 | 30 |
| staff | 99 | 48 | 12 | 68 |
| partner | 64 | 34 | 11 | 53 |
| public_menu | 601 | 266 | 34 | 308 |
| one_level | 3 | 2 | 6 | 16 |

**Inferred。** 实际 departments 夹具按 shapes.py:6–22 覆盖默认树的身份属性，包括全部 guest_only=False，不能宣称实验覆盖游客专属跳过逻辑。后两层不再添加局部限制。固定五种配置中一个宽请求占 266/364 的 ID 工作。H/results-s4/prediction.csv 的实际访问次数均值 0.21691 来自可评分激活，并非原站用户的授权通过率。上游响应缓存命中率、缺失模型数和权限实际分布 Unknown。Module.php:239–244 的响应标签本身不能证明 HTTP 命中。

**输入混合敏感性。** H/results-s4/operations.csv 按应用、模式、repeat 对 evaluation 的 http_ms 分别求和除以 8，再等权平均三个进程。按 Off / Adaptive / Assume One，public_menu 为 479.14 / 345.85 / 345.76 ms，其余四项合计 244.17 / 295.71 / 653.58 ms。四个较窄操作各自的 Adaptive 均值都高于 Off。对 Off 的工作流净收益来自一个宽操作，对 Assume One 的优势则集中于其余操作。此为原执行序列的事后分解，不能当成改变输入占比后重新训练的性能。

| Dimension | Rating | Evidence |
|---|---|---|
| Business logic fidelity | Moderate | 普通页许可与层级有来源，缺继承保护语义和最终链接 |
| Control-flow fidelity | Moderate | 同级排序、许可后递归保留，祖先、软限制和异常路径省略 |
| Data-dependency fidelity | Moderate | 逐父下钻存在，上游在返回 ID 时已经知道下级存在性 |
| Database access fidelity | Low | 相关 EXISTS 被拆开并枚举对象；模型批量与祖先复用不同 |
| Optimization opportunity fidelity | Low | 加入独立探测及提前物化，叠加人工权限分布，影响误取成本和可优化份额 |

**建议 C。** 作为部分权限导航的 Jac 内部实验仍可报告；用于声称与原站相同的优化机会前，应增加带 hasSubpages 的 ID 投影对照，保留同层批取，并以继承后的保护标志做交叉核验。最小重测覆盖本应用的四臂、动态分组、预测、利用率、协议及 DB time。保留现有数据时把应用限定为局部组权限的导航变体。

**Checklist** 已查源提交、菜单模块、DCA、祖先及模型缓存、组投票、两个访问站点、真实部门覆盖、移植 oracle 和 Off 记录；../common.py:162–176 仅校验移植输出及图状态。待验同树 PHP 页面权限、响应缓存和批量模型 SQL，原始移植分支头未知。
