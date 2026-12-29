# Contao 导航树移植复核 · 子页 entry 鉴权

**结论**　在本次验证的普通页面树、固定可见性窗口和硬深度上限下，把权限判断放回候选页的 entry，保留了所检验的上游菜单输出和实际递归展开顺序。被拒绝的页面仍是候选，会进入 entry，但不会输出、读取自己的子页列表或调度后代。父页预先批量判断候选页是否有子页，因此不能声称被拒绝的分支完全没有发生过数据库读取。

## 源码分析

固定审查版本为 [contao/contao@0f0fe825](https://github.com/contao/contao/tree/0f0fe825e59e1c0a726c2a013828a67a5aa9b673)。最初移植没有保留精确分支头，这里沿用审查锁定的版本。四个 PHP 文件加载前逐一校验 SHA256。

|上游证据|本次实现与适用范围|
|---|---|
|[ModuleNavigation::compile 第 52–83 行](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/modules/ModuleNavigation.php#L52-L83)|使用指定起点。它是导航容器，自己不显示，也不作为候选被拒绝。嵌套起点可能继承祖先的限制。|
|[PageModel::findParentsById](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/models/PageModel.php#L815-L831) 和 [loadDetails](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/models/PageModel.php#L921-L1014)|上游从近到远找首个受保护祖先。Jac 从起点沿反向 NavChild 边找到最近的显式限制，将有效组沿树传递。当前页面显式保护时覆盖继承值，不做并集。None 表示不受保护，空列表表示受保护但没有允许组。|
|[Module::renderNavigation](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/modules/Module.php#L277-L337) 和 [MemberGroupVoter::vote](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/src/Security/Voter/MemberGroupVoter.php#L35-L69)|先排除会员不可见的 guest-only 页。showProtected 允许显示受保护项，但不绕过 guest-only。会员需满足组交集，匿名用户适用特殊组 -1。匿名时不信任传入的会员组。使用实验中的固定组名，差分驱动将其一一映射到正整数。|
|[Module::getPublishedSubpagesByPid](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/modules/Module.php#L468-L495)|上游先取发布且未隐藏的候选 ID 与 EXISTS，再批量加载页面模型。hasSubpages 只反映下级发布可见性，不考虑下级权限。Jac 在允许继续深入时做一次同层边检查。达到硬上限时不需要检查下一层。|

## 改动和读取影响

- [Jac 入口与 walker](../../conditional_candidate_ports/contao_navigation/app/server.jac) 第 14–49、53–71 行。父页排序后直接执行 `visit : 0 : pages`，保留深度优先的同级顺序。父页传递深度和保护上下文。子页 entry 先判权，拒绝立即返回，通过后生成行，再检查深度和子页存在性。级别 1 是第一层菜单，0 表示不限深度。上一版先筛选再 visit 的中间列表和手工整页缓存已移除。原起点缓存实验入口也指向这份 Jac 源码。
- [Sequelize](../../conditional_candidate_ports/contao_navigation/sequelize/business.js) 第 8–58 行。按相同候选顺序依次判权，通过且有下级才递归。反向查询使用实际父边，子页探测批量投影 parent_id、published、hidden。沿用原视图及表结构。视图会连接页面表，Jac 用边上已验证一致的冗余字段。两者逻辑读取可对照，物理执行可能不同。
- 相对上一版，候选先进入 walker，拒绝也会有一次激活。上游的存在性判断包含在查询中，Jac 以一个多起点边读取取得相同判断所需的元数据，可能扫描多个下级链接。它没有把下级页面列表提前当成业务输出。相对先筛选再批量取子页的版本，这会改变批量范围、对象装载、缓存、访问组数和预测样本。不能将激活次数、图表达式次数直接当成 SQL 或协议往返数。
- [独立参考实现](../../conditional_candidate_ports/contao_navigation/prepare.py) 第 46–88 行按页面表逐页回溯祖先，再递归构造答案。它不依赖 walker 的状态传递、分支集合或访问轨迹。对站点树而言，将同一页的判定延至 entry 是可行的，因为其有效限制只依赖该页、唯一祖先链和固定请求参数，不依赖兄弟页面的执行效果。拒绝发生在输出和子页列表读取之前，队首插入保持顺序。这个论证不涵盖多父图或遍历中的并发写入。

## 实际验证

[测试记录](verified.json)包含各请求的计数和来源哈希。[逐例证据](evidence/)保留 gzip 压缩的输入、预期、PHP 输出及父页序列、Jac 进入和访问序列，以及数据库小测的 Sequelize 与关停记录。

- [21 个单测通过](tests.log)，含候选集与移植回归。7 组共 48 个请求用例全部通过 Jac、独立参考、PHP 三方逐行对比。比较字段包括页面、父页面、标题、层级和保护标记，严格核对顺序。PHP 实际调用菜单列表查询的父页顺序与 Jac 正向子页列表读取的起点顺序完全一致。
- 其中 small、moderate、larger、open 各 5 个用例在 Jac 内存图运行。departments 的 5 个原始请求、custom 的 9 个请求、inheritance 的 14 个请求在本地临时 PostgreSQL 18.6 上运行 Jac 与 Sequelize，共 28 次对照。逐请求结果与有向逻辑读取批次一致，导入后和执行后图状态均通过校验，3 个临时实例均已停止。以上为最终验证集，开发期的重复调试不计入样本。
- 48 个用例合计观察到 364 次候选被拒，未发现任何被拒页面继续发起子页列表读取。这里按每次操作计数，同一页面可多次出现。测试覆盖先祖保护、最近祖先优先、子页覆盖、显式空组、匿名组、无组会员、showProtected 与 guest-only、空起点、仅有隐藏或未发布的子页、硬限制 1 和 2、拒绝后的剪枝与同级顺序。另以不透明 key 和乱序导入检查参考实现。
- 既有 departments 的 781 页、780 条树边和 1 条入口边均保留。与上一轮 visitweave-menu-filter-20261219 留存的数据对比，fixture 和预期输出逐字节相同，5 个请求输入相同。

|部门场景|候选页进入次数（不含容器）|拒绝|输出|展开子页列表次数（含容器）|批量边探测次数|
|---|---:|---:|---:|---:|---:|
|guest|31|7|24|7|7|
|staff|107|8|99|24|24|
|partner|72|8|64|17|17|
|public_menu|601|0|601|133|133|
|one_level|5|2|3|1|0|

## 差分范围和复核

[PHP 驱动](../../workload_fidelity/contao_upstream.php) 直接加载未经修改的 ModuleNavigation、Module、PageModel 和 MemberGroupVoter。执行真实 compile、renderNavigation、getPublishedSubpagesByPid、loadDetails、findParentsById 和 vote。上游生成的菜单查询原文在临时 SQLite 内存表运行。服务容器、用户身份、模型注册表、模板和 URL 服务用测试替身，输出投影为结构化行。未部署完整 Symfony、Contao 或 MySQL，未验证 ORM 缓存命中、生产 SQL 耗时、前端 HTML 或内容访问安全。只覆盖正常访客及已认证会员，不覆盖两步认证中的临时令牌、任意非法组 ID、软深度限制、跳转页、预览、站点地图或 URL 异常。

从工作区运行，保持已有 Jac 测试环境和 Sequelize 依赖，提供 PHP CLI 与 SQLite3 扩展。目标目录须不存在，使用新路径。

```bash
cd jaseci_external_tools
python3 -B -m unittest conditional_candidate_ports.test_candidates workload_fidelity.test_contao_entry workload_fidelity.test_fidelity
python3 -B workload_fidelity/verify_contao.py /tmp/contao-entry-review --upstream ../workload-fidelity-audit/upstream/CT
```

可用 `--php`、`--sqlite` 和 `--pg-bin` 指定对应路径，`--memory` 仅做 Jac 内存图与 PHP、参考结果对比。本次使用临时解压的 Ubuntu PHP 8.1 CLI、SQLite 3.37.2 和本地回环数据库。没有修改系统安装、VisitWeave、编译器、运行时、原实验结果或论文。未测性能或检查 SQLRegion 是否生成。若要用这份新代码作性能结论，应重新运行 Contao 对应的 Jac 和 JS 实验，并重新生成外部工具转换结果。
