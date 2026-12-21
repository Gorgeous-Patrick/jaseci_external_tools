# 条件访问应用

## TYPO3 当前实现（2026-12-19）

[菜单短测和源码依据](../results/visitweave-menu-entry-20261219/REPORT-zh.md)。保留上游整层页面探测，已知无子页时跳过展开，展开时由底层处理缓存。

## Contao 当前实现（2026-12-20）

[源码、差分验证和边界](../results/visitweave-contao-entry-20261219/REPORT-zh.md)。父页直接 visit 已排序的候选页面，在子页 entry 处理继承权限和早退。[hasSubpages 节点批查与四层复测](../results/visitweave-contao-node-20261220/REPORT-zh.md)使用候选列表一次查询已发布且未隐藏的子页，按 parent_id 标记分支。沿树传递当前访客的继承授权状态，显式限制覆盖祖先限制。下面保留旧版选型和实验历史，旧性能及编译计划不代表当前实现。

## 入选范围（2026-12-18）

[大库六项补测报告、结果表及复现入口](../results/20261218-menu-large/报告.md)

[正式清单](selection.json)将 **TYPO3 Menu（moderate）和 Contao Navigation（departments）** 列为适合的条件应用，纳入大库完整实验六项。WooCommerce 和 Odoo Stock 仍为候选。初始 fixture 的 candidate_unverified 字段保留以便复现旧数据，选型以清单中的应用及形态为准。每站 781 页，独立复制站点扩大总库，每次请求仍只访问原站。部门权限版是合成情景，选型时已知其小库性能。

复核版本为 [TYPO3 的 subMenu](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php#L1296-L1307) 和 [Contao 5.7 的权限及深度判断](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/modules/Module.php#L277-L335)。这是本次对照源代码的固定版本，最初移植时未记录分支头。下文按时间保留早期评估。

初始版本的四个候选已完成[离线及静态检查](../../project-notes/measurements/visitweave-large-db-report-20261216/candidate-smoke-20261218/结果.md)和 [moderate 数据库行为及性能测量](../../project-notes/measurements/visitweave-candidate-perf-20261218/review-1/报告.md)，未入选正式实验。业务结果和数据库状态通过校验。WooCommerce 的图片预取存在后台绑定失败，性能仅作诊断。四个业务入口及其辅助 walker 均未触发跨块预测，现有证据无法比较 learned 与 constant-one 的预测效果。

## 菜单后续检查（入选前）

[新旧版本配对结果](../results/20261218-menu-sanity/报告.md)覆盖 TYPO3 和 Contao。新版各有一个可复用块模板和一个条件区域，五个请求分别启动五个区域任务。TYPO3 应用源码不变，Contao 改为队首 visit。当前仍保留候选身份。上面的无区域结论仅针对初始版本。

## 对照范围

四个 Jac 读请求各自移植一个可独立比较的业务输出投影。上游链接指向检索时所见分支，尚未固定到不可变提交。移植前的源码调查没有在实验机器上克隆外部仓库。正式评测前要固定提交，并复核上游版本与下列子集的映射。没有打包 PHP、Python 上游项目或使用线上数据。

| 候选 | 上游入口与下游读取 | Jac 入口及比较对象 |
|---|---|---|
| Contao 5.x | [ModuleNavigation](https://github.com/contao/contao/blob/5.x/core-bundle/contao/modules/ModuleNavigation.php#L51-L76) 调用 [renderNavigation](https://github.com/contao/contao/blob/5.x/core-bundle/contao/modules/Module.php#L270-L358)，[getPublishedSubpagesByPid](https://github.com/contao/contao/blob/5.x/core-bundle/contao/modules/Module.php#L438-L469) 查询发布页及下级存在性 | [ContaoNavigation](contao_navigation/app/server.jac) 输出有序页面、父页、层次、标题和保护标志 |
| TYPO3 main | [rootline 计算](https://github.com/TYPO3/typo3/blob/main/typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php#L240-L298)、[subMenu 和 isNext](https://github.com/TYPO3/typo3/blob/main/typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php#L1244-L1306)、[isSubMenu](https://github.com/TYPO3/typo3/blob/main/typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php#L1379-L1409) | [TypoMenuRead 和 TypoMenuVisit](typo3_menu/app/server.jac) 输出有序菜单、当前页、激活路径及可选子菜单状态 |
| WooCommerce trunk | [get_available_variations](https://github.com/woocommerce/woocommerce/blob/trunk/plugins/woocommerce/includes/class-wc-product-variable.php#L318-L357)、[图片选择](https://github.com/woocommerce/woocommerce/blob/trunk/plugins/woocommerce/includes/class-wc-product-variable.php#L405-L427)、[prime_image_caches](https://github.com/woocommerce/woocommerce/blob/trunk/plugins/woocommerce/src/Internal/Utilities/ProductUtil.php#L300-L309) | [AvailableVariations](woocommerce_variations/app/server.jac) 输出有序 SKU、库存、价格、图片、替代文本、图库 URL |
| Odoo 18.0 库存 | [product._get_rules_from_location](https://github.com/odoo/odoo/blob/18.0/addons/stock/models/product.py#L578-L595)、[库存规则分组与选择](https://github.com/odoo/odoo/blob/18.0/addons/stock/models/stock_rule.py#L484-L603) | [SupplyRouteRead 和 SupplyVisit](odoo_stock_routes/app/server.jac) 输出按实际选择次序排列的规则 ID。与原库的 phantom BOM 是不同入口 |

### 数据和语义边界

- **Contao（12 月 18 日旧版）** 使用单站普通页面树。固定时间，所有日期窗口开放，隐藏页不展示。页面记录和父子关系上的发布索引逐条校验。原 SQL 在一条查询内用 EXISTS 判断下级存在性，初版 Jac 用当前兄弟集合的一批边读取重建它。新版对同一批父页直接读取符合条件的子页，并按 parent_id 判断分支，依赖已验证的树结构和发布索引一致性，不在节点上预填结果。实际访问数与 PHP 可能不同。先判断访客身份、保护页配置和用户组交集，再决定是否进入下级。保留无深度限制和硬上限，排除软上限、站点地图、转跳、继承式权限、预览、模板与 URL 生成。所有节点属于同一实验账号。用户组是导航可见性的业务输入，不能用来论证跨权限边界的预取安全。
- **TYPO3** 从请求的当前页面实际反向读取父页以获得根路径，用前插 visit 保留菜单顺序。可按根路径、固定展开页或全展开选项递进。启用子菜单状态时，对全部兄弟批量读一次下一级并缓存有子项的父页标识。上游根路径可能来自既有请求上下文，Jac 把构造开销算在请求内。限定单站、标准页面、单一排序、常规菜单、无挂载、无捷径和特殊菜单。状态关闭时输出字段固定为 false，不表示物理上无子页。
- **WooCommerce** 采用数组响应的字段投影。读取有序规格，再按缺货开关及可见性条件选择。价格为整数分，-1 表示空价格，保留零价。隐藏不可见项的钩子只取固定布尔配置。所有图片都是有效图像，父商品有封面。规格自有封面、首张图库图、父封面依次回退。图关系保存有效封面及图库引用，和字段逐项核对。原代码先批量预热规格再为选中项批量预热图片，Jac 以两次集合读取表达，空集合不加载图片。不同规格可以共享附件。排除模板、税费、插件副作用和图片二进制。不能把此请求改写为逐规格查图来增加往返。
- **Odoo** 单公司、单仓、非中转，目的库位在可匹配层次内无祖先。路由列表是按 route.sequence 排好的请求和产品上下文，产品列表包含类别继承的有序并集。只在第一步使用显式路由，之后按产品及仓库回退。保留同路由内本仓优先、通用仓回退、规则优先级、排除 push、停用规则、无匹配、按库存供应、非拉取动作终止和重复规则报错。原 ORM 对候选分组，Jac 取当前目的库位的活动规则后在应用侧选定。只在继续时读取来源库位，不调用实际补货写入动作。无包装路由、跨公司或多仓传播。规则链条长度是构造参数，不代表真实仓库的路线分布。

### 运行与判断

[common.py](common.py) 仅复用现有 DSpace 候选的通用图导入和物理检查文件。准备时将其复制到新目录，不修改原件。每个 prepare 模块提供 adapter(app, scale, seed) 和 prepare_case(app, scale, seed, directory)，以及独立的 reference 和 validate_fixture。适配器使用 SuiteRoot、SuiteImport、SuiteInspect，并核对节点全字段、物理所有者、边端点、类型、方向、属性和多重性。业务由 operations 的 target_key 在实际 mapping 上定位。期望值写在服务的数据集目录之外，业务代码不读取期望值。

各配置使用 seed 42，乱序导入，业务顺序由显式字段确定。small、moderate、larger 是三个独立的合成规模。Contao 每层宽 5，深度 2、3、4。TYPO3 宽深组合为 4×3、5×4、6×4。WooCommerce 主商品含 16、128、512 个规格，另有 4 个规格的全缺货商品。Odoo 为 4、8、14 段路线。请求既包含早停也包含深度展开对照，不按结果删除请求。四个应用分别有 5、5、4、6 个输入。

主实验收尾后完成了以下离线检查。从 jaseci_external_tools 目录开始，使用既有 Jac 测试环境和新的输出目录。

```bash
python3 -B -m unittest conditional_candidate_ports.test_candidates -v
python3 -B -m conditional_candidate_ports.prepare_offline --scale small --output /tmp/visitweave-candidates-small-v1
```

然后按顺序进行 Jac 检查、单独数据库小图验证、逐请求的输出与状态核对。效能诊断要先确认实际生成了跨块预测机会，比较 Off、Base、Adaptive、constant-one 的动态 SQLBlock 和 SQLRegion、实际局部后继次数、预取交集、未用量、协议交换及完整 HTTP。保留同层预读与批处理。没有可预测位置、实际系数相同、模型从未生效、冷启动无法评分都需单列。当前目录不提供自动启动数据库的入口。

尤其要区分每个父页实际展开一次和每个候选子页只有很少机会被展开。若统计单位是父页，前一种情况下 1 可能就很准确。若一个分支停在静态可证明的谓词上，两个模式也可能做同样的事。是否适合作为对照取决于原生行为、实际预测点及访问量，不能由分支数量推断。
