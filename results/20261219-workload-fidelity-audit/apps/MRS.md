## OpenMRS · 展开一个 concept set 的有序成员序列

**建议 B。** 可以将此例用于解释“先读成员，再根据子概念状态和已见集合决定是否进入下一层”。单独声称 OpenMRS 的每个成员都需要远程查询其子 ID，证据则不成立。本文引用基线为 openmrs/openmrs-core@9119330f2d6fe27c7ca4a2881f749093a26efdbc 和 J 的 f5b07280ed060d7196ccf60f6bb19bd4b7fdfc54。下文 Java 路径从该项目 api/src/main/java/org/openmrs 起算，资源从 api/src/main/resources 起算。

### 入口、语义与持久化路径

- **Source-confirmed**。入口是服务 API。ConceptService.java 实际位于 api/ConceptService.java:791–802，接受已解析的 Concept；接口声明调用前授权和返回列表的逐元素权限过滤。api/src/test/java/org/openmrs/api/ConceptServiceTest.java:1897–1907 展示服务用法，先取 id=1 的概念再调用展开，断言忽略顺序。不据此指定生产 HTTP 路由或宣称任意临床界面执行了该操作。安全拦截器实际启用、调用方和权限评估器的额外数据库工作未知。
- **Source-confirmed**。api/impl/ConceptServiceImpl.java:699–715、927–942 每次创建独立的 ID 集与结果列表。遇旧 ID 立即返回，新 ID 在查询前记入。每行读取目标 Concept，检查 getSet()，两条分支均追加，只有集合才在追加后递归。根即便是叶也查一次。回边目标和共享子集按出现次数保留，只有展开被去重。Concept.java:1631–1653 另有可排除退休成员的 getSetMembers 重载，此处未走该路径。
- **Source-confirmed**。上述调用经 getConceptSetsByConcept 转给 api/db/hibernate/HibernateConceptDAO.java:866–875。当前 Session 上用 CriteriaQuery 选 ConceptSet，按父集合对象等值限制，sortWeight 升序，不显式 fetch join、IN 合并、递归 SQL 或设为可缓存查询。输出顺序依赖每个层级的排序及递归返回点。ConceptSet.java:33–61、99–100 映射 concept_set 表，父 concept_set 和子 concept_id 都在成员行，均为 LAZY、非空的多对一。**整批直接子 ID 在关系模型中同一条成员查询就可得到**，实体 API 没有显式为每行查第二条边；子 is_set 仍可能需要从缓存或 SQL 取回。
- **Source-confirmed / Inferred**。hibernate.cfg.xml:23 引入 org/openmrs/api/db/hibernate/Concept.hbm.xml:18–20、41、84–90、118、135，含 Concept 批大小 25、读写缓存、lazy 集合与子类映射。ConceptSet 类自身也标 25。不要把这些写成每 25 次 DAO 递归自动合并，也不能按成员数整除 25 推出 SQL 次数。父成员由显式 Criteria 取，未使用映射集合的统一懒加载。Concept.java:297–299 读取布尔字段时代理可能初始化，是否批取取决于 Session 中待载入实体、关联类型和缓存。hibernate.default.properties:32–45 默认开启二级缓存和查询缓存功能，Infinispan 对 Concept 指定容量 10000。api/db/hibernate/HibernateSessionFactoryBean.java:128–179 允许覆盖默认值。启用功能不保证本条 Criteria 缓存命中。**Unknown**。未经原系统 SQL trace 无法定量还原 JOIN、批量、会话复用、跨请求缓存和查询总量。

### Jac Off、数据与反事实

- **Source-confirmed**。app/server.jac:8–38 在 Concept 入口调用普通递归 expand，无子 visit。每个新集合先查 HasMember，应用端按整数权重排序，再为每行单查 MemberConcept，要求唯一目标。见到子节点才知是否递归。先追加再递归与 Java 一致，合法域限定非空布尔、稳定唯一键、权重无并列。输出仅保留键序列和诊断。app/native_suite.py:10–23 按节点再边导入，27–55 的物理核验与业务读取分开。prepare.py:35–55 使用 oracle.py:5–48 的迭代事件栈，测试 test_suite.py:23–60 包括重复、环、退役、排序和丢失成员。校验的是迁移契约，未以 OpenMRS 实例对照执行。
- **Dynamically verified（仅离线夹具）**。用 Python 读取 fixtures.py 的 make_fixture('larger',42)，与本轮 dataset/fixture.json 解析结果相同；validate_fixture 通过，逐项 reference 与 evidence/MRS/expected.json 相等。fixtures.py:5–37 生成 255 个非空集合、一个空集合、510 个叶子；最后一个集合附加到 set:1、set:0 与空集的三条关系。打乱物理导入顺序没有打乱排序后的查询模式。根、共享入口、叶子的“已展开键数 / 成员行数”依次为 256/767、127/380、1/0。根返回 767 次出现但只有 766 个不同键。共享和回边集中于末端，根调用只有两次已见集合早退，seen 生效的存在性不能外推为复杂共享图上的表现。
- **Inferred，经既有 Jac 计数交叉检查**。在上述输入及全可见假设下，两个程序均需 384 次成员列表请求。Jac 另有 1,147 次成员到子概念的逻辑关系查找，占 1,531 次关系读取约 75%。该比例按逻辑访问算，绝不能解读为移植多出了等量物理 SQL 或该比例的加速。Full19 的 results-s4/exchanges.csv 中 jac-off 恰有 1,531 次 ID 类、1,539 次对象类、24 次控制类交换。应以同一成员行直接给出子 ID、再按可用 ID 批量取子属性作为敏感性对照，保留递归、顺序和 seen。若要与上游比数据库工作，需再记录相同字典下 Hibernate 冷暖 SQL。

### 五维评价与调查清单

| 维度 | 等级 | 依据 |
|---|---|---|
| Business logic fidelity | High | 限全可见有序成员投影，重复返回与过滤规则相符 |
| Control-flow fidelity | High | 成员遍历、递归时点和已见返回对齐 |
| Data-dependency fidelity | Moderate | 子状态决定递归保留，但 FK 经额外图边获得 |
| Database access fidelity | Low | 成员到目标 ID 的二跳、载荷拆分与 ORM 批取和缓存差异 |
| Optimization opportunity fidelity | Moderate | 跨层发现真实，层内合并空间对图表示敏感 |

- [x] 固定版本服务、DAO、映射和缓存配置；迁移调用、夹具、oracle、已归档 Off 对照。
- [ ] 未部署 OpenMRS。授权过滤、生产入口分布、真实图的共享率及 Hibernate SQL 和命中率待证。
