# 真实应用的 conditional fusion 候选库

2026-12-06 联网研究；**4 个优先工作负载 + 1 个已优化对照，来自 4 个真实项目**。
这里已保存固定 commit 的源码、许可证、具体入口、读取依赖和移植契约。
状态为 `source_verified_port_pending`：**不是已经完成的 Jac benchmark，也没有新的性能数据**。
现有 Deep / JDrive / DayTrader 核心实验集合保持不变。

## 推荐顺序

| 优先级 | 应用 / 请求 | 实际条件 | 为什么有 Deep / DayTrader 的性质 | 移植难点 |
|---|---|---|---|---|
| 1 | **OpenMRS：临床概念集展开** | 子概念是 set 才递归；已展开过的 set 不重复展开 | 一次请求可展开多层概念集合；每个新集合有 DAO 查询，访问随集合规模增长 | 条件扇出、环、共享集合；输出重复与展开去重不同 |
| 2 | **Keycloak：用户/组属性继承** | 本地没找到属性才找父组；用户可能继续找下一组 | 单父链 + 多组扇出，读取结果决定下一次读取，最接近真实的条件链 | 条件依赖属性 Access 的结果，不能预先写成 `continue_walk` |
| 3 | **OFBiz：制造 BOM 展开** | 组件不由仓库管理时才展开其子 BOM | 装配层级 + 每层多个组件 + 组件的设施配置读取，接近 Assembly 和 DayTrader | 多类型、Access 结果控制递归、数量/顺序；先限定非虚拟产品 |
| 4 | **Keycloak：复合角色检查** | 非复合角色/已访问节点停止；找到角色就短路 | 嵌套角色 DAG/环，大量关联读取，早命中与未命中工作量差异明显 | visited 状态、短路、无保证的 HashSet 遍历顺序 |
| 对照 | **Odoo：phantom BOM 展开** | 变体不匹配跳过；phantom 子 BOM 继续展开 | 真实多层组件读取 | 本次固定的 18.0 源码已做 BFS 预加载，不能人为还原成 N+1 |

它们比单页 Wikipedia 更值得研究的原因是**单次业务请求的访问量具有随结构增长的可能**，
不是数据库总行数大。仍需实测规模、缓存和命中位置：例如浅层 Keycloak 本地命中请求
可能很小，不能据“大型角色库”就断言一次请求会读很多数据。

## 1. OpenMRS：最适合作为下一项条件树基准

固定版本 `9119330f2d6fe27c7ca4a2881f749093a26efdbc`。
[入口与递归](https://github.com/openmrs/openmrs-core/blob/9119330f2d6fe27c7ca4a2881f749093a26efdbc/api/src/main/java/org/openmrs/api/impl/ConceptServiceImpl.java#L927-L942)
及 [DAO 查询](https://github.com/openmrs/openmrs-core/blob/9119330f2d6fe27c7ca4a2881f749093a26efdbc/api/src/main/java/org/openmrs/api/db/hibernate/HibernateConceptDAO.java#L866-L875)。

`getConceptsByConceptSet` 在只读事务里调用 `explodeConceptSetHelper`。每个集合先查询成员，
把成员加入结果；只有成员 `getSet()` 为真时才递归。`alreadySeen` 阻止重复展开和环。
DAO 按 `sortWeight` 排序。

特别重要：一个共享集合第二次出现，**仍加入输出，但是不再展开**。不能简单用全局
`DISTINCT` 把业务结果去重，也不能把 `alreadySeen` 当作“可跳过的输出 append”。
这个入口没有 retired 过滤，不能悄悄补上别处 API 的过滤行为。

建议先移植树形子集，再加入共享菱形和环作为正确性用例。实验用概念字典构造夹具即可，
不需要患者数据。夹具是构造负载，不冒充 OpenMRS 生产字典或官方标准规模。
完整契约：[openmrs_concept_set/contract.json](workloads/openmrs_concept_set/contract.json)。

## 2. Keycloak：真正的“找不到就继续”

固定 release `26.0.0`，commit `632f214aa2d668e8b59920c3dfcc449da68254a4`，不声称最新版本。
[属性解析](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java#L616-L645)
由 [OIDC claim mapper](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/services/src/main/java/org/keycloak/protocol/oidc/mappers/UserAttributeMapper.java#L96-L104) 使用。

非聚合模式下，先看用户自己的属性；没有才检查所属组。组属性为空才递归查父组；
某个组找到结果后，用户侧停止继续检查其他组。聚合模式则继续收集，适合做单独对照。
这是业务数据决定的条件，不必人为抛硬币。

移植必须把属性关联留作真实读取，不能把“最终在哪一级命中”或“继承后的值”预先填到节点上。
父链和多组组合可增加访问量，但长链/大量组只能明确标为压力规模。保留本地命中、
近父组命中、远端命中、完全缺失，不能只选最利于 TTG 的 miss 请求。
完整契约：[keycloak_attribute_inheritance/contract.json](workloads/keycloak_attribute_inheritance/contract.json)。

同一项目的第二项请求是
[复合角色 searchFor](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java#L222-L236)。
它覆盖短路和有环图；JPA `isComposite()` 本身读取 composite 集合，不能假装是一个廉价、
预先存储的布尔字段。HashSet 顺序并不固定，Jac 若声明稳定顺序，必须区分结果等价与访问序列等价。
完整契约：[keycloak_composite_roles/contract.json](workloads/keycloak_composite_roles/contract.json)。

## 3. OFBiz：更像业务版 Assembly + DayTrader

固定 commit `60ca334481a9a83f94ec9b58eb81b9bae6719068`。
[条件递归](https://github.com/apache/ofbiz-framework/blob/60ca334481a9a83f94ec9b58eb81b9bae6719068/applications/manufacturing/src/main/java/org/apache/ofbiz/manufacturing/bom/BOMNode.java#L99-L145)
和 [仓库管理判定](https://github.com/apache/ofbiz-framework/blob/60ca334481a9a83f94ec9b58eb81b9bae6719068/applications/manufacturing/src/main/java/org/apache/ofbiz/manufacturing/bom/BOMNode.java#L671-L709)。

`EXPLOSION_MANUFACTURING` 查询当前产品的有效 BOM 关联，逐组件读取产品和设施配置；
不是 warehouse-managed 的组件才继续展开。WIP 产品直接返回非 warehouse-managed。
普通产品查 `ProductFacility`，其中存在同时设置 minimumStock/reorderQuantity 的记录时停止展开。
**这不是“当前库存足够就停止”**，不能偷换成库存余额比较。

首个移植范围建议采用有效的非虚拟产品输入、无替代规则，仅测只读 BOM 构建。
保留关联日期、顺序、重复组件及数量。完整虚拟产品路径还调用配置器服务，需另行证明，
不能直接标为无副作用；生产订单创建与库存写入不属于这个读基准。
完整契约：[ofbiz_manufacturing_bom/contract.json](workloads/ofbiz_manufacturing_bom/contract.json)。

## 4. 为什么 Odoo 暂作对照

本次固定的 18.0 commit 为 `33254ef596a7a05235c1bc287f840663c2220120`。
[preload_phantom_boms](https://github.com/odoo/odoo/blob/33254ef596a7a05235c1bc287f840663c2220120/addons/mrp/models/mrp_bom.py#L396-L423)
已经对可达 phantom BOM 逐层批量预加载，`explode` 随后使用缓存。
它适合检验 TTG 相比现有批量优化还有多少价值，但不能删除这项优化、拆成逐组件 SQL
再声称胜过上游。旧版本或旧性能 issue 也不能替代本次固定版本的证据。
完整契约：[odoo_phantom_bom/contract.json](workloads/odoo_phantom_bom/contract.json)。

## 当前编译器能不能直接融合

**这五项都没有在当前 Jac 上做移植/编译验证，SQLBlock 和 SQLRegion 数量均为 unknown。**
当前源码边界记录在 [compiler-scope.json](compiler-scope.json)。

当前 conditional SQLRegion 主要证明一个同类型、固定单跳、自递归的 Visit，运行时 SQL
只有在单后继等完整性条件满足时才继续递归。原生标量条件仍执行。
不能据条件链已成功，就推断上述条件扇出、属性查询结果、visited 或异构依赖已经被支持。

- OpenMRS 的树形条件较容易定义，但扇出和 visited 尚需相应证明。
- Keycloak 父链很清楚，但它的继续条件取决于另一个 Access 的结果；不能用字段改写隐藏依赖。
- OFBiz 需要表达组件到设施查询，再由结果决定子 BOM 展开。
- 角色图要求环和全局短路的处理；适合后续较难阶段。

有些条件可以由 SQL 对数据库字段/关系精确求值，不必预测其真假。模型要估计的是
**请求分布下的实际后续展开次数及预取收益**，不能把所有节点都包装成独立 Bernoulli。
扇出可能使每次激活的期望后继数大于 1；共享节点和状态相关性也会破坏简单单一均值乘积的假设。

## 库中有哪些可复用材料

- `catalog.json`：5 个工作负载的入口、条件、访问规模因素、编译器缺口、建议用例和状态。
- `workloads/*/contract.json`：每项可独立读取的移植契约；不是占位 `server.jac`。
- `sources.json`：4 个 repo 的固定 commit、20 个完整选定文件的 URL / SHA256 / 大小。
- `upstream/`：约 0.56 MB 的源码和许可证，保留原文；不是可独立构建的完整上游 checkout。
- `MEASUREMENT.md`：移植及后续实验的必要对照和准确性口径。
- `verify_sources.py`：离线检查来源文件及契约一致性。

```sh
python3 -B jaseci_external_tools/conditional_app_candidates/verify_sources.py
```

根目录 [benchmark_candidates.json](../benchmark_candidates.json) 已追加这些候选；原有条目未改写。
没有替换核心 12 场景，没有运行 DB，也没有把“适合研究”登记成“已经加速”。
