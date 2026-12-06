# Dec6 剩余63 cells：摘要与目录分析

状态：63/63 通过，来自 carry 根18份与 fresh 根45份；summary SHA 均按最终 index 引用复核。PG 已停止（status 3），无活动进程、tunnel exit 0、无清理错误。

主指标：每个 case/mode 先在独立进程内对3个 evaluation workflow HTTP 总耗时取均值，再对3个进程点等权平均。每进程共6个 workflow（1 cold、2 warmup、3 evaluation）；每个 workflow 的业务 HTTP 数按应用不同，未合并成请求池。case/process向量和三种配对比率见 CSV。

全7个固定case等权描述均值（ms）：off=693.968；base=690.253；adaptive=683.288。比率：base_over_off=0.9946；adaptive_over_off=0.9846；adaptive_over_base=0.9899。Adaptive/Base≤1.05总体工程标记=通过；不是等效性证明。

固定目录能力（按实际 canonical catalog JSON，去重到每个case）：
- `conditional-business/keycloak_attribute_inheritance`，5 operations/workflow：AttributeRead：SQLBlock 1，SQLRegion 0
- `conditional-business/keycloak_composite_roles`，4 operations/workflow：HasRole：SQLBlock 0，SQLRegion 0
- `conditional-business/odoo_phantom_bom`，3 operations/workflow：OdooExplode：SQLBlock 2，SQLRegion 0
- `conditional-business/ofbiz_manufacturing_bom`，3 operations/workflow：OfbizExplode：SQLBlock 1，SQLRegion 0
- `conditional-business/openmrs_concept_set`，3 operations/workflow：ConceptSetRead：SQLBlock 0，SQLRegion 0
- `daytrader/holdings100`，1 operations/workflow：PortfolioRead：SQLBlock 1，SQLRegion 0
- `jdrive255`，1 operations/workflow：VisibleFolderTree：SQLBlock 1，SQLRegion 0

实际运行证据分层：每个cell的 native scope 依真实 request_id 对应；其实际数值 job/completion/publication 计数按scope原字段保留。runtime SQLRegion traces另计；catalog静态数不等于job、publish或消费。SQL SENT/Ready按请求角色独立汇总。Off没有native scope；Base/Adaptive scope与该cell业务request一一对应。

条件业务端口：本批次仅报告实际catalog与请求级执行证据；Suitability = UNKNOWN。未做model-accuracy分析，也不从catalog能力推断运行收益。重复针对固定fixture，不是独立数据集抽样；无置信区间。
