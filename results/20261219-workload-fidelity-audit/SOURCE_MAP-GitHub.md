# 源码对应与审查基线

以 2026-12-19 Full19 的原始工作目录为准。J = /home/baichuan/jaseci/jaseci_external_tools，M = /home/baichuan/jaseci/project-notes/measurements，H = M/visitweave-full-20261219，P = /home/baichuan/TTG-VLDB。P HEAD 70e9f1e424a4971f9564f4de1f6b1e700e02ff69，工作树含覆盖交付，非纯 HEAD。P/sections/07-evaluation.tex:15–44、references.bib 定义范围与引用；只取八项只读业务。J HEAD b4a18d635951586471a8461ec6471cfe56233163。下表移植提交指 app/server.jac 最近内容提交；运行副本以 SHA256 为准。

运行时仓库 jac-ttg@a7bdd86e5190c4a94abf48877b4d9e951ace86c3，实际快照 M/visitweave-recursive-wait-20261219/candidate/jac，含大库容量覆盖。直接使用 PostgreSQL 18.6，clarity1 专用库；存储实现 jaclang/data/impl/store.impl.jac。两段控制器见 reproduction/visitweave-full-20261219/{batch_v3,phases_s2,runtime_check}.py。详见 evidence/bindings.json。

上游依据论文固定 URL。菜单仅能确认事后复核提交，无法确定初移植时的分支头。链接定位所取源码，非上游部署证据。

## DT · DayTrader

- [WASdev/sample.daytrader7@643d04c100f75898003b5c98cde6b5f5015c613a](https://github.com/WASdev/sample.daytrader7/tree/643d04c100f75898003b5c98cde6b5f5015c613a) · TradeServletAction.doPortfolio → TradeAction → TradeDirect, portfolio.jsp。本地 [上游摘录](https://github.com/WASdev/sample.daytrader7/tree/643d04c100f75898003b5c98cde6b5f5015c613a)。
- J/daytrader_visit_suite/app/server.jac @ a46fde1f223181965676f94103c95590fac5f877 · PortfolioRead。参测 [server.jac](evidence/DT/server.jac) SHA256 1bbf034d0f29e670600451d41fb8e9719bd22e6774254c41ab08967f8caf9269，业务前缀逐字核对通过。
- 清单 M/visitweave-large-db-study-20261216/daytrader-main-rollout-v1/plan.json。部署 M/visitweave-db-volume-images-20261216/seeds/daytrader-daytrader-rollout-v1/formal-fixture-app，含 dataset/fixture.json、expected.json、native_suite.py 和图类型声明。
- 生成与校验 J/daytrader_visit_suite/{fixtures.py, oracle.py, prepare.py, test_suite.py}。

## MRS · OpenMRS

- [openmrs/openmrs-core@9119330f2d6fe27c7ca4a2881f749093a26efdbc](https://github.com/openmrs/openmrs-core/tree/9119330f2d6fe27c7ca4a2881f749093a26efdbc) · ConceptServiceImpl.getConceptsByConceptSet → explodeConceptSetHelper → HibernateConceptDAO.getConceptSetsByConcept。本地 [上游摘录](https://github.com/openmrs/openmrs-core/tree/9119330f2d6fe27c7ca4a2881f749093a26efdbc)。
- J/conditional_business_suite/openmrs_concept_set/app/server.jac @ f5b07280ed060d7196ccf60f6bb19bd4b7fdfc54 · ConceptSetRead。参测 [server.jac](evidence/MRS/server.jac) SHA256 ce19afb28aeafd765cb2af1fe4b81e49dc07e355adb9b1eca12a7daf8bbe7192，业务前缀逐字核对通过。
- 清单 M/visitweave-large-db-study-20261216/openmrs_concept_set-main-rollout-v2/plan.json。部署 M/visitweave-db-volume-images-20261216/seeds/openmrs_concept_set-openmrs_concept_set-rollout-v2/formal-fixture-app，含 dataset/fixture.json、expected.json、native_suite.py 和图类型声明。
- 生成与校验 J/conditional_business_suite/openmrs_concept_set/{fixtures.py, oracle.py, prepare.py, test_suite.py}。

## KC · Keycloak

- [keycloak/keycloak@632f214aa2d668e8b59920c3dfcc449da68254a4](https://github.com/keycloak/keycloak/tree/632f214aa2d668e8b59920c3dfcc449da68254a4) · KeycloakModelUtils.resolveAttribute → GroupAdapter。本地 [上游摘录](https://github.com/keycloak/keycloak/tree/632f214aa2d668e8b59920c3dfcc449da68254a4)。
- J/conditional_business_suite/keycloak_attribute_inheritance/app/server.jac @ f5b07280ed060d7196ccf60f6bb19bd4b7fdfc54 · AttributeRead。参测 [server.jac](evidence/KC/server.jac) SHA256 55192e5ea25e1ff3814ae95495119028083ddcccdc40eb084db84c513b79f285，业务前缀逐字核对通过。
- 清单 M/visitweave-large-db-study-20261216/keycloak_attribute_inheritance-main-rollout-v2/plan.json。部署 M/visitweave-db-volume-images-20261216/seeds/keycloak_attribute_inheritance-keycloak_attribute_inheritance-rollout-v2/formal-fixture-app，含 dataset/fixture.json、expected.json、native_suite.py 和图类型声明。
- 生成与校验 J/conditional_business_suite/keycloak_attribute_inheritance/{fixtures.py, oracle.py, prepare.py, test_suite.py}。

## ERP · ERPNext

- [frappe/erpnext@377d04a36ce3e5f779d32641b709ebefe7a4ddc0](https://github.com/frappe/erpnext/tree/377d04a36ce3e5f779d32641b709ebefe7a4ddc0) · bom.py get_op_cost_from_sub_assemblies → _get_unit_operating_cost。本地 [上游摘录](https://github.com/frappe/erpnext/tree/377d04a36ce3e5f779d32641b709ebefe7a4ddc0)。
- J/conditional_business_suite/erpnext_cost_rollup/app/server.jac @ 8c5efdfc76066f627c763a82536cb54e6b99533d · CostRollup → CostCollect → assemble.py。参测 [server.jac](evidence/ERP/server.jac) SHA256 f8b3fa8df528e859f2d3b381120acb0c88d575aa7b6ca983405af2979c7778bf，业务前缀逐字核对通过。
- 清单 M/visitweave-large-db-study-20261216/erpnext_cost_rollup-main-rollout-v3/plan.json。部署 M/visitweave-db-volume-images-20261216/seeds/erpnext_cost_rollup-erpnext_cost_rollup-rollout-v3/formal-fixture-app，含 dataset/fixture.json、expected.json、native_suite.py 和图类型声明。
- 生成与校验 J/conditional_business_suite/erpnext_cost_rollup/{fixtures.py, oracle.py, prepare.py}。

## FGA · OpenFGA

- [openfga/openfga@d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1](https://github.com/openfga/openfga/tree/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1) · Check → internal/graph/check.go LocalChecker.ResolveCheck。本地 [上游摘录](https://github.com/openfga/openfga/tree/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1)。
- J/conditional_business_suite/openfga_check/app/server.jac @ 45a24e4977f4fa432b50a95d62433fe1c374b423 · PermissionCheck → PermissionVisit。参测 [server.jac](evidence/FGA/server.jac) SHA256 b621cc89f473d110e1d2a528b47d9cf34692c6a98e960c3ebac22dd4f4b63960，业务前缀逐字核对通过。
- 清单 M/visitweave-large-db-study-20261216/openfga_check-main-rollout-v3/plan.json。部署 M/visitweave-db-volume-images-20261216/seeds/openfga_check-openfga_check-rollout-v3/formal-fixture-app，含 dataset/fixture.json、expected.json、native_suite.py 和图类型声明。
- 生成与校验 J/conditional_business_suite/openfga_check/{fixtures.py, oracle.py, prepare.py}。

## AT · Apache Atlas

- [apache/atlas@22797f8164eec37b847b2abd0c5729d133245e86](https://github.com/apache/atlas/tree/22797f8164eec37b847b2abd0c5729d133245e86) · LineageREST.getLineageGraph → EntityLineageService。本地 [上游摘录](https://github.com/apache/atlas/tree/22797f8164eec37b847b2abd0c5729d133245e86)。
- J/conditional_business_suite/atlas_lineage/app/server.jac @ 5c36fcd502f767684c1f3889cbad8fe43acc6bdb · AtlasLineageRead → AtlasLineageCollect → assemble.py。参测 [server.jac](evidence/AT/server.jac) SHA256 1512b36a4487d96fe225efa80faaa5c64908c64ec6da2b501fec6503d55fd0f0，业务前缀逐字核对通过。
- 清单 M/visitweave-large-db-study-20261216/atlas_lineage-main-rollout-v3/plan.json。部署 M/visitweave-db-volume-images-20261216/seeds/atlas_lineage-atlas_lineage-rollout-v3/formal-fixture-app，含 dataset/fixture.json、expected.json、native_suite.py 和图类型声明。
- 生成与校验 J/conditional_business_suite/atlas_lineage/{fixtures.py, oracle.py, prepare.py, test_fixture.py}。

## T3 · TYPO3

- [TYPO3/typo3@244c59f8d96ef12cedd413fe2f0ff1d507f88a9c](https://github.com/TYPO3/typo3/tree/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c) · AbstractMenuContentObject.php subMenu。本地 [上游摘录](https://github.com/TYPO3/typo3/tree/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c)。
- J/conditional_candidate_ports/typo3_menu/app/server.jac @ 83490bf4d7d1c06334842af8dd2846ef725dac93 · TypoMenuRead → TypoMenuVisit。参测 [server.jac](evidence/T3/server.jac) SHA256 7d3218d8df3835f9ae07396c0b81ba11a148e2d140f96430ab69ed0f0cac9984，业务前缀逐字核对通过。
- 清单 M/visitweave-menu-large-20261218/binding.json。部署 M/visitweave-menu-large-20261218/capture/typo3_menu/formal-fixture-app，含 dataset/fixture.json、expected.json、native_suite.py 和图类型声明。
- 生成与校验 J/conditional_candidate_ports/typo3_menu/{prepare.py}。另查 conditional_candidate_ports/common.py、test_candidates.py、M/visitweave-menu-large-20261218/binding.json 指向的实际形状模块。

## CT · Contao

- [contao/contao@0f0fe825e59e1c0a726c2a013828a67a5aa9b673](https://github.com/contao/contao/tree/0f0fe825e59e1c0a726c2a013828a67a5aa9b673) · ModuleNavigation.php → Module.php renderNavigation。本地 [上游摘录](https://github.com/contao/contao/tree/0f0fe825e59e1c0a726c2a013828a67a5aa9b673)。
- J/conditional_candidate_ports/contao_navigation/app/server.jac @ 57c5b577fed2bcd5ac43b5e9c6719222d6219a26 · ContaoNavigation → NavigationVisit。参测 [server.jac](evidence/CT/server.jac) SHA256 859c9f01b3f0035a3aa5d3f2d9a6aea8d3799fc63e28e43717d75e7da75297c9，业务前缀逐字核对通过。
- 清单 M/visitweave-menu-large-20261218/binding.json。部署 M/visitweave-menu-large-20261218/capture/departments/formal-fixture-app，含 dataset/fixture.json、expected.json、native_suite.py 和图类型声明。
- 生成与校验 J/conditional_candidate_ports/contao_navigation/{prepare.py}。另查 conditional_candidate_ports/common.py、test_candidates.py、M/visitweave-menu-large-20261218/binding.json 指向的实际形状模块。

## 复核补录

W 为 /home/baichuan/jaseci，R 为 M/visitweave-recursive-wait-20261219/candidate/jac/jaclang。首轮定位先记录路径、分支与部署版本，再补充以下跨文件索引。J/app 等缩写从各自条目的业务目录起算。server.jac 和 assemble.py 从其 app/ 子目录起算。上游同名文件可在逐项 CSV 的 upstream_paths 和下列索引中消歧。

- [上游文件索引](evidence/source-files.csv) 包含 401 份八项目文件和 7 份 Frappe 参考文件。包括许可证、参考材料和未逐行分析的辅助文件。对照 GitHub 仓库的固定 tree 对象与 blob ID，全部相符。原 Atlas 归档五份摘录在末尾多一个换行，审查副本只去除该换行并复核 Git blob，未改原文件或行号。Frappe 仅用于框架机制参考。官方链接逐文件指向 SHA。上游缺失文件通过官方固定提交补齐，未跟随默认分支。
- [本地代码索引](evidence/local-files.csv) 记录 Jac 业务、生成、校验、共用运行时和脚本的版本与字节指纹。J 的文件按参照版本逐文件回溯最近变更并核对 Git 内容，运行副本另按 [bindings](evidence/bindings.json) 核对。bound 表示路径是否也在对应计划的 source 清单中，false 文件不据此声称已在运行时加载。W 是多仓工作区，缺 Git 身份的控制脚本按文件指纹绑定。R 按候选快照核对。
- H/e2e17-v3.json 和 W/reproduction/visitweave-full-20261219/batch_v3.py:19–52 将 12 月 16 日的 seed 和 plan 绑定到 12 月 19 日的运行时。2,305 项快照相对于所记基础提交，只允许 ttg_access_plan.py 和 ttg_recursive_call_sql.py 将大图上限 2048 调成 16384，连带溢出哨兵 2049 调为 16385。参见该目录 phases_s2.py:68–79,100–102,122–132,149–181 及 README.md。快照登记和服务端实际加载核查见 runtime_check.py:1–12。不能把 12 月 16 日的种子版本误作当日时间测量。
- PostgreSQL 版本和硬件路径见 M/visitweave-db-volume-images-20261216/preflight-v1.json 与 H/delivery-v3/报告.md。图物理表定义见 R/data/impl/store.impl.jac:3–46，应用图声明在各业务副本文件头，导入与验证在各自 native_suite.py。首六项采用 W/reproduction/visitweave-large-db-study-20261216/seed_case_v2.py:142,161–171,190 的准备链，菜单另参照 W/reproduction/visitweave-menu-reformulator-20261218/shapes.py:6–22，只有 Contao 采用 departments 覆盖。数据库总量和单组件不是同一单位。
- ERPNext 和 OpenFGA 的补充测试在 W/reproduction/ttg-replacement-visit-20261207/test_visit_semantics.py:65–95，方法包含权重、环、短路、条件边界及深度错误。菜单共享 J/conditional_candidate_ports/common.py:71–82,162–176 与 test_candidates.py。各自输入、生成、预期投影见 prepare.py 的 operations、make_fixture 及 reference。检查的是业务子集。
- P/sections/07-evaluation.tex:5–15,79–95,113–130 是提问和比较口径。每个应用的参照提交来自 P/references.bib，辅以 P/writing/visitweave-workloads-2026-12-18.md 和 J 的 provenance、README。P/evidence/current-large-db/{results,graph-counts} 的十个输入表与 H/results-s4（含 graph 子目录）逐字节核对。论文文字可能尚未同步到本轮，见 FINDINGS.md。

### DayTrader · 11 项逻辑对应

[原始位置与函数行号](apps/DT.json) · [本次业务副本](evidence/DT/server.jac)。上游根相对路径如下。

- [daytrader-ee7-ejb/src/main/java/com/ibm/websphere/samples/daytrader/TradeAction.java](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-ejb/src/main/java/com/ibm/websphere/samples/daytrader/TradeAction.java)
- [daytrader-ee7-ejb/src/main/java/com/ibm/websphere/samples/daytrader/direct/TradeDirect.java](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-ejb/src/main/java/com/ibm/websphere/samples/daytrader/direct/TradeDirect.java)
- [daytrader-ee7-ejb/src/main/java/com/ibm/websphere/samples/daytrader/ejb3/TradeSLSBBean.java](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-ejb/src/main/java/com/ibm/websphere/samples/daytrader/ejb3/TradeSLSBBean.java)
- [daytrader-ee7-ejb/src/main/java/com/ibm/websphere/samples/daytrader/entities/HoldingDataBean.java](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-ejb/src/main/java/com/ibm/websphere/samples/daytrader/entities/HoldingDataBean.java)
- [daytrader-ee7-ejb/src/main/java/com/ibm/websphere/samples/daytrader/util/TradeConfig.java](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-ejb/src/main/java/com/ibm/websphere/samples/daytrader/util/TradeConfig.java)
- [daytrader-ee7-ejb/src/main/resources/META-INF/persistence.xml](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-ejb/src/main/resources/META-INF/persistence.xml)
- [daytrader-ee7-web/src/main/java/com/ibm/websphere/samples/daytrader/web/OrdersAlertFilter.java](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-web/src/main/java/com/ibm/websphere/samples/daytrader/web/OrdersAlertFilter.java)
- [daytrader-ee7-web/src/main/java/com/ibm/websphere/samples/daytrader/web/TradeAppServlet.java](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-web/src/main/java/com/ibm/websphere/samples/daytrader/web/TradeAppServlet.java)
- [daytrader-ee7-web/src/main/java/com/ibm/websphere/samples/daytrader/web/TradeBuildDB.java](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-web/src/main/java/com/ibm/websphere/samples/daytrader/web/TradeBuildDB.java)
- [daytrader-ee7-web/src/main/java/com/ibm/websphere/samples/daytrader/web/TradeServletAction.java](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-web/src/main/java/com/ibm/websphere/samples/daytrader/web/TradeServletAction.java)
- [daytrader-ee7-web/src/main/webapp/dbscripts/derby/Table.ddl](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-web/src/main/webapp/dbscripts/derby/Table.ddl)
- [daytrader-ee7-web/src/main/webapp/portfolio.jsp](https://github.com/WASdev/sample.daytrader7/blob/643d04c100f75898003b5c98cde6b5f5015c613a/daytrader-ee7-web/src/main/webapp/portfolio.jsp)

### OpenMRS · 11 项逻辑对应

[原始位置与函数行号](apps/MRS.json) · [本次业务副本](evidence/MRS/server.jac)。上游根相对路径如下。

- [api/src/main/java/org/openmrs/ConceptSet.java](https://github.com/openmrs/openmrs-core/blob/9119330f2d6fe27c7ca4a2881f749093a26efdbc/api/src/main/java/org/openmrs/ConceptSet.java)
- [api/src/main/java/org/openmrs/api/ConceptService.java](https://github.com/openmrs/openmrs-core/blob/9119330f2d6fe27c7ca4a2881f749093a26efdbc/api/src/main/java/org/openmrs/api/ConceptService.java)
- [api/src/main/java/org/openmrs/api/db/hibernate/HibernateConceptDAO.java](https://github.com/openmrs/openmrs-core/blob/9119330f2d6fe27c7ca4a2881f749093a26efdbc/api/src/main/java/org/openmrs/api/db/hibernate/HibernateConceptDAO.java)
- [api/src/main/java/org/openmrs/api/impl/ConceptServiceImpl.java](https://github.com/openmrs/openmrs-core/blob/9119330f2d6fe27c7ca4a2881f749093a26efdbc/api/src/main/java/org/openmrs/api/impl/ConceptServiceImpl.java)
- [api/src/main/resources/hibernate.default.properties](https://github.com/openmrs/openmrs-core/blob/9119330f2d6fe27c7ca4a2881f749093a26efdbc/api/src/main/resources/hibernate.default.properties)
- [api/src/main/resources/org/openmrs/api/db/hibernate/Concept.hbm.xml](https://github.com/openmrs/openmrs-core/blob/9119330f2d6fe27c7ca4a2881f749093a26efdbc/api/src/main/resources/org/openmrs/api/db/hibernate/Concept.hbm.xml)

### Keycloak · 12 项逻辑对应

[原始位置与函数行号](apps/KC.json) · [本次业务副本](evidence/KC/server.jac)。上游根相对路径如下。

- [model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/DefaultLazyLoader.java](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/DefaultLazyLoader.java)
- [model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/RealmCacheSession.java](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/RealmCacheSession.java)
- [model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/UserAdapter.java](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/UserAdapter.java)
- [model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/entities/CachedGroup.java](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/entities/CachedGroup.java)
- [model/jpa/src/main/java/org/keycloak/models/jpa/GroupAdapter.java](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/model/jpa/src/main/java/org/keycloak/models/jpa/GroupAdapter.java)
- [model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java)
- [model/jpa/src/main/java/org/keycloak/models/jpa/UserAdapter.java](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/model/jpa/src/main/java/org/keycloak/models/jpa/UserAdapter.java)
- [model/jpa/src/main/java/org/keycloak/models/jpa/entities/GroupEntity.java](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/model/jpa/src/main/java/org/keycloak/models/jpa/entities/GroupEntity.java)
- [server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java)
- [services/src/main/java/org/keycloak/protocol/oidc/mappers/UserAttributeMapper.java](https://github.com/keycloak/keycloak/blob/632f214aa2d668e8b59920c3dfcc449da68254a4/services/src/main/java/org/keycloak/protocol/oidc/mappers/UserAttributeMapper.java)

### ERPNext · 12 项逻辑对应

[原始位置与函数行号](apps/ERP.json) · [本次业务副本](evidence/ERP/server.jac)。上游根相对路径如下。

- [erpnext/manufacturing/doctype/bom/bom.py](https://github.com/frappe/erpnext/blob/377d04a36ce3e5f779d32641b709ebefe7a4ddc0/erpnext/manufacturing/doctype/bom/bom.py)
- [erpnext/manufacturing/doctype/bom_item/bom_item.json](https://github.com/frappe/erpnext/blob/377d04a36ce3e5f779d32641b709ebefe7a4ddc0/erpnext/manufacturing/doctype/bom_item/bom_item.json)
- [erpnext/manufacturing/doctype/work_order/work_order.py](https://github.com/frappe/erpnext/blob/377d04a36ce3e5f779d32641b709ebefe7a4ddc0/erpnext/manufacturing/doctype/work_order/work_order.py)
- [erpnext/stock/doctype/stock_entry/stock_entry.py](https://github.com/frappe/erpnext/blob/377d04a36ce3e5f779d32641b709ebefe7a4ddc0/erpnext/stock/doctype/stock_entry/stock_entry.py)
- [reference-frappe-v15.111.0/frappe/__init__.py](https://github.com/frappe/frappe/blob/82b27f94682a4cab673ad4259b7eb49b2a994b04/frappe/__init__.py)
- [reference-frappe-v15.111.0/frappe/model/db_query.py](https://github.com/frappe/frappe/blob/82b27f94682a4cab673ad4259b7eb49b2a994b04/frappe/model/db_query.py)
- [reference-frappe-v15.111.0/frappe/model/document.py](https://github.com/frappe/frappe/blob/82b27f94682a4cab673ad4259b7eb49b2a994b04/frappe/model/document.py)

### OpenFGA · 12 项逻辑对应

[原始位置与函数行号](apps/FGA.json) · [本次业务副本](evidence/FGA/server.jac)。上游根相对路径如下。

- [internal/checkutil/checkutil.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/internal/checkutil/checkutil.go)
- [internal/graph/cached_resolver.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/internal/graph/cached_resolver.go)
- [internal/graph/check.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/internal/graph/check.go)
- [internal/graph/default_resolver.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/internal/graph/default_resolver.go)
- [internal/graph/recursive_resolver.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/internal/graph/recursive_resolver.go)
- [internal/graph/resolve_check_request.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/internal/graph/resolve_check_request.go)
- [internal/graph/weight_two_resolver.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/internal/graph/weight_two_resolver.go)
- [pkg/server/check.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/pkg/server/check.go)
- [pkg/server/commands/check_command.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/pkg/server/commands/check_command.go)
- [pkg/server/config/config.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/pkg/server/config/config.go)
- [pkg/storage/postgres/postgres.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/pkg/storage/postgres/postgres.go)
- [pkg/storage/storagewrappers/request.go](https://github.com/openfga/openfga/blob/d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1/pkg/storage/storagewrappers/request.go)

### Apache Atlas · 11 项逻辑对应

[原始位置与函数行号](apps/AT.json) · [本次业务副本](evidence/AT/server.jac)。上游根相对路径如下。

- [addons/models/0000-Area0/0010-base_model.json](https://github.com/apache/atlas/blob/22797f8164eec37b847b2abd0c5729d133245e86/addons/models/0000-Area0/0010-base_model.json)
- [graphdb/janus/src/main/java/org/apache/atlas/repository/graphdb/janus/AtlasJanusVertex.java](https://github.com/apache/atlas/blob/22797f8164eec37b847b2abd0c5729d133245e86/graphdb/janus/src/main/java/org/apache/atlas/repository/graphdb/janus/AtlasJanusVertex.java)
- [intg/src/main/java/org/apache/atlas/AtlasConfiguration.java](https://github.com/apache/atlas/blob/22797f8164eec37b847b2abd0c5729d133245e86/intg/src/main/java/org/apache/atlas/AtlasConfiguration.java)
- [intg/src/main/java/org/apache/atlas/model/lineage/AtlasLineageInfo.java](https://github.com/apache/atlas/blob/22797f8164eec37b847b2abd0c5729d133245e86/intg/src/main/java/org/apache/atlas/model/lineage/AtlasLineageInfo.java)
- [repository/src/main/java/org/apache/atlas/GraphTransactionInterceptor.java](https://github.com/apache/atlas/blob/22797f8164eec37b847b2abd0c5729d133245e86/repository/src/main/java/org/apache/atlas/GraphTransactionInterceptor.java)
- [repository/src/main/java/org/apache/atlas/discovery/EntityLineageService.java](https://github.com/apache/atlas/blob/22797f8164eec37b847b2abd0c5729d133245e86/repository/src/main/java/org/apache/atlas/discovery/EntityLineageService.java)
- [repository/src/main/java/org/apache/atlas/repository/store/graph/v2/AtlasGraphUtilsV2.java](https://github.com/apache/atlas/blob/22797f8164eec37b847b2abd0c5729d133245e86/repository/src/main/java/org/apache/atlas/repository/store/graph/v2/AtlasGraphUtilsV2.java)
- [repository/src/main/java/org/apache/atlas/repository/store/graph/v2/EntityGraphRetriever.java](https://github.com/apache/atlas/blob/22797f8164eec37b847b2abd0c5729d133245e86/repository/src/main/java/org/apache/atlas/repository/store/graph/v2/EntityGraphRetriever.java)
- [webapp/src/main/java/org/apache/atlas/web/rest/LineageREST.java](https://github.com/apache/atlas/blob/22797f8164eec37b847b2abd0c5729d133245e86/webapp/src/main/java/org/apache/atlas/web/rest/LineageREST.java)

### TYPO3 · 13 项逻辑对应

[原始位置与函数行号](apps/T3.json) · [本次业务副本](evidence/T3/server.jac)。上游根相对路径如下。

- [typo3/sysext/core/Classes/Domain/Repository/PageAncestryRepository.php](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/core/Classes/Domain/Repository/PageAncestryRepository.php)
- [typo3/sysext/core/Classes/Domain/Repository/PageRepository.php](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/core/Classes/Domain/Repository/PageRepository.php)
- [typo3/sysext/core/Classes/Utility/RootlineUtility.php](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/core/Classes/Utility/RootlineUtility.php)
- [typo3/sysext/core/Configuration/TCA/pages.php](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/core/Configuration/TCA/pages.php)
- [typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/frontend/Classes/ContentObject/Menu/AbstractMenuContentObject.php)
- [typo3/sysext/frontend/Classes/ContentObject/Menu/TextMenuContentObject.php](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/frontend/Classes/ContentObject/Menu/TextMenuContentObject.php)
- [typo3/sysext/frontend/Classes/DataProcessing/MenuProcessor.php](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/frontend/Classes/DataProcessing/MenuProcessor.php)
- [typo3/sysext/frontend/Classes/Middleware/PrepareTypoScriptFrontendRendering.php](https://github.com/TYPO3/typo3/blob/244c59f8d96ef12cedd413fe2f0ff1d507f88a9c/typo3/sysext/frontend/Classes/Middleware/PrepareTypoScriptFrontendRendering.php)

### Contao · 12 项逻辑对应

[原始位置与函数行号](apps/CT.json) · [本次业务副本](evidence/CT/server.jac)。上游根相对路径如下。

- [core-bundle/contao/classes/FrontendUser.php](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/classes/FrontendUser.php)
- [core-bundle/contao/dca/tl_page.php](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/dca/tl_page.php)
- [core-bundle/contao/library/Contao/Database.php](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/library/Contao/Database.php)
- [core-bundle/contao/library/Contao/Model.php](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/library/Contao/Model.php)
- [core-bundle/contao/models/MemberGroupModel.php](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/models/MemberGroupModel.php)
- [core-bundle/contao/models/PageModel.php](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/models/PageModel.php)
- [core-bundle/contao/modules/Module.php](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/modules/Module.php)
- [core-bundle/contao/modules/ModuleNavigation.php](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/contao/modules/ModuleNavigation.php)
- [core-bundle/src/Security/Voter/MemberGroupVoter.php](https://github.com/contao/contao/blob/0f0fe825e59e1c0a726c2a013828a67a5aa9b673/core-bundle/src/Security/Voter/MemberGroupVoter.php)
