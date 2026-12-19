## Keycloak · 自定义用户属性及其组继承

**建议 B。** 真实的属性解析子程序。有条件的向上访问成立，但“本地没有值”常由对象或缓存决定，Java 也已经知道父组 ID。Jac 中大量属性边和父边查询、特别深的组链和固定命中位置，不能推广到一般 Keycloak 登录。版本为 keycloak/keycloak@632f214aa2d668e8b59920c3dfcc449da68254a4 和 J 的 f5b07280ed060d7196ccf60f6bb19bd4b7fdfc54。使用 AttributeRead 的普通递归版，不是另一个 keycloak_attribute_visit 变体。

### 调用链与生效条件

- **Source-confirmed**。一个具体调用点是 services/src/main/java/org/keycloak/protocol/oidc/TokenManager.java:828–836 的 transformAccessToken。只有启用对应 mapper 且允许写入此类 token 时，经同目录 mappers/AbstractOIDCProtocolMapper.java:89–98、156–159 委托给 UserAttributeMapper.java:96–104 的 setClaim。它从会话拿用户，从配置拿属性名和 aggregateAttrs，解析后再交给 mapClaim。本例止于属性收集，五种输入也不代表一次真实签发会执行五次调用。
- **Source-confirmed**。server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java:616–645。用户本地非空且不聚合直接返回列表；否则迭代组，组属性先转集合，值为空或要求聚合才在有父组时递归。非聚合通过 findFirst 取首个非空组结果，聚合遍历所有链并合并用户和祖先值。没有全局 seen 去除共享祖先。求值与取数应分开：即使首组命中，组流的排序也可先加载全部直接组。
- **Source-confirmed**。以下 JPA 指 model/jpa/src/main/java/org/keycloak/models/jpa，缓存指 model/infinispan/src/main/java/org/keycloak/models/cache/infinispan。JPA UserAdapter.java:276–287、378–392、410–416 对自定义属性遍历用户属性集合，非命中再以用户过滤 USER_GROUP_MEMBERSHIP，显式只选 groupId。JPA entities/UserGroupMembershipEntity.java:52–64 给出键。无搜索、无分页时 JpaRealmProvider.java:569–609 走按 ID 映射模型再按组名排序的分支；带搜索等其他分支有 ID 集合查询，不能套用到当前路径。GroupAdapter.java:244–247 对属性集合按名过滤，86–94 将顶层哨兵转空，否则用已有 parentId 找父模型。RealmAdapter.java:1847–1849 委托 group provider，JpaRealmProvider.java:511–516 走 em.find 并校验 realm。entities/GroupEntity.java:45–76 记录名称、PARENT_GROUP、realm 和一对多属性；entities/UserEntity.java:99–102 的属性集合为 SELECT 抓取，批大小 20。集合上按名过滤不等于 SQL 按名过滤，也不能断言每个 group 都有一次数据库读取。对用户单体夹具，跨用户批量配置未必产生可见效益。
- **Source-confirmed**。services/src/main/java/org/keycloak/services/DefaultKeycloakSession.java:290–292 和 model/storage-private/src/main/java/org/keycloak/storage/datastore/DefaultDatastoreProvider.java:145–153、174–181、208–212 显示默认提供器优先取可用的 CacheRealmProvider 和 UserCache。否则调用存储管理器，例如同模块 storage/GroupStorageManager.java:47–56、98–100 区分本地与外部 ID。Quarkus 的 quarkus/runtime/src/main/resources/cache-ispn.xml:26–39 为 realms 和 users 声明本地缓存。缓存 RealmCacheSession.java:953–974 先查组，缺失或失效才委托，另有受管对象复用。entities/CachedGroup.java:48–57、64–65 保存父 ID 和延迟属性映射；entities/CachedUser.java:66–75 缓存自定义属性和组 ID，DefaultLazyLoader.java:40–46 在首次需要时取值并保留。缓存 GroupAdapter.java:141–145、212–221 和 UserAdapter.java:230–233、419–446 可从缓存取值、组 ID 和父 ID。缓存用户路径还过滤 REALM 组并按名排序。
- **Unknown**。原应用没有在此部署。无法确认具体服务使用哪个 provider、每次缓存命中、SQL 生成与物理交换。对缓存命中场景，上游每一层虽有依赖，附加数据库成本可能很低。不能把组深度乘以固定常数估算原生 SQL。

### Jac Off、反例与适用域

app/server.jac:16–68 从 UserAccount 出发，用户和组都通过以 name 为条件的 HasAttribute 关系表达式读取属性。用户无条件先查本地，该分支直接返回时保留重复值及 position 顺序。其余请求取所有直接组，按 port_order 顺序调用 group_values。每到一组，先查属性；aggregate 为真时属性命中也继续，否则只有未命中时继续。若 parent_key 非空则另查 ParentGroup，同时检查唯一性和键一致。父 ID 的业务依赖是真实的，但重新查出父端点是图表示增加的一步。命中条件依赖属性值集合，沿父链递归不是每次调用都必然发生。父外键、成员顺序与无环性由 oracle.py:5–31 校验，迭代实现 oracle.py:34–61 给出诊断和应答，prepare.py:35–55 比对完整结果。test_suite.py:10–47 有近端、远端、缺失、重复、聚合和非法父链测试。

**Dynamically verified（离线）**。fixtures.py:5–45 的 larger、seed 42 与参测 JSON 解析结果相等，五份 oracle 等于 evidence/KC/expected.json。8 条各有 48 个私有组的父链共享一个根。local、near、distant、absent、aggregate 的组进入数依次为 0、2、49、392、392，父边读取数为 0、1、48、384、384。对应组属性读 835、父读 817、用户属性读 5、成员列表读 4，共 1,661 个逻辑关系访问。Full19 的 results-s4/exchanges.csv 中 jac-off 是 1,647 次 ID 类、840 次对象类和 40 次控制交换。14 的差额与两次全扫描各七次重复根访问相符；仅凭总量不能证明这 14 次的具体缓存键。

**Source-confirmed / Inferred**。移植的注释将组顺序笼统称作未规定；已查到的两个具体 Java 路径都有名称排序（另见 server-spi/src/main/java/org/keycloak/models/GroupModel.java:188）。夹具未提供真实名称。升序 port_order 可以表示一个合理的名称排序，不能证明与任何具体部署一致。在内存中重建上述夹具后，仅对每个 Group 令 port_order = 8 − 原值，通过 validate_fixture，再跑 oracle.reference 的 near 操作，返回值仍为 first-parent，但组进入数由 2 变为 345，父读由 1 变为 337。**这是离线次序敏感性试验，未测 SQL 或延迟**。多个候选组具有不同值时，排序还可能改变结果。分支位置固定、长链占主导，使继续向上的经验比例很高，但不足以推断真实组织层级或 learned 与 constant-one 的普遍优劣。

### 五维评价与调查清单

| 维度 | 等级 | 依据 |
|---|---|---|
| Business logic fidelity | High | 限单域普通组与自定义字符串属性，优先级、重复、本地与继承投影保留 |
| Control-flow fidelity | Moderate | 递归、首个非空与聚合保留，探测次序由人为排序代理指定 |
| Data-dependency fidelity | Moderate | 空值、父标识和组链依赖保留，父边新增关系发现 |
| Database access fidelity | Low | 缓存层、父键直取、集合加载和属性过滤位置有重要差别 |
| Optimization opportunity fidelity | Low | 长串的关系读和物理代价高度依赖图映射、缓存与刻意固定的层级 |

- [x] 追踪 OIDC 映射、用户/组解析器、JPA 查询与缓存层；复核实际夹具与顺序敏感性。
- [ ] 需要真实名称、用户组层级分布、冷热缓存 SQL trace。若主张排序普适性，至少加入多组冲突和同值不同顺序试验。
