# Core17 与 Linked18：分开汇报

Linked18只用显式停止index引用的18份summary和其canonical catalog；本脚本拒绝跨root summary（防止carry）。输入要求index/source通过、tunnel退出0、无清理/guard错误。
主指标：每case/mode对每独立进程3个evaluation workflow HTTP总时长取均值，再对3个进程点取均值。每进程6个workflow，每个workflow固定4个业务请求。没有请求池化；Linked18与已有Core17不合并总体点。

## Linked18

- `conditional-list/p90`：Off/Base/Adaptive = 129.218/964.772/124.875 ms；Base/Off=7.4662，Adaptive/Off=0.9664，Adaptive/Base=0.1294。
  - ConditionalList：静态catalog SQLBlock=1，SQLRegion=1。
- `conditional-list/p99`：Off/Base/Adaptive = 1382.444/13186.891/307.283 ms；Base/Off=9.5388，Adaptive/Off=0.2223，Adaptive/Base=0.0233。
  - ConditionalList：静态catalog SQLBlock=1，SQLRegion=1。

Base/Adaptive实际region traces、trace activations/insertions/trained/censored、native job/completion/publication counters及SQL SENT/Ready分别见summary.json；region observed mean按实际insertions/activations定义，不冒充模型预测transition mean。

## 已有Core17 compact结果（独立章节）

以下17行来自既有compact摘要，不与Linked18合并成总体均值。五个conditional-business端口Suitability明确为UNKNOWN；目录条目和迁移正确性不代表适合生产。

| Case | Suitability | Base/Off | Adaptive/Off | Adaptive/Base |
|---|---|---:|---:|---:|
| deep/assembly_bom/larger | 未在此处分类 | 0.2424 | 0.2331 | 0.96154923 |
| deep/clinical_rounds/larger | 未在此处分类 | 0.4114 | 0.4117 | 1.00074122 |
| deep/curriculum_modules/larger | 未在此处分类 | 0.3697 | 0.3759 | 1.01676471 |
| deep/energy_distribution/larger | 未在此处分类 | 0.2558 | 0.2580 | 1.00867793 |
| deep/escalation_org/larger | 未在此处分类 | 0.3857 | 0.3932 | 1.01952204 |
| deep/incident_causality/larger | 未在此处分类 | 0.2425 | 0.2383 | 0.98268314 |
| deep/legal_evidence/larger | 未在此处分类 | 0.2273 | 0.2232 | 0.98162473 |
| deep/network_faults/larger | 未在此处分类 | 0.2355 | 0.2394 | 1.01648215 |
| deep/supply_provenance/larger | 未在此处分类 | 0.2178 | 0.2125 | 0.97587278 |
| deep/watershed_reaches/larger | 未在此处分类 | 0.2179 | 0.2202 | 1.01068357 |
| conditional-business/keycloak_attribute_inheritance | UNKNOWN | 1.0634 | 1.0407 | 0.97865580 |
| conditional-business/keycloak_composite_roles | UNKNOWN | 1.0410 | 1.0402 | 0.99917108 |
| conditional-business/odoo_phantom_bom | UNKNOWN | 1.7067 | 1.6674 | 0.97692676 |
| conditional-business/ofbiz_manufacturing_bom | UNKNOWN | 1.2600 | 1.2722 | 1.00968340 |
| conditional-business/openmrs_concept_set | UNKNOWN | 0.9964 | 0.9792 | 0.98277512 |
| daytrader/holdings100 | 未在此处分类 | 0.4335 | 0.3722 | 0.85856878 |
| jdrive255 | 未在此处分类 | 0.2646 | 0.2781 | 1.05115258 |

OFBiz/Odoo在本组固定fixture中较Off慢；OpenMRS及Keycloak composite walker在本次目录中没有SQLBlock条目。Keycloak attribute有目录覆盖但Base/Off较慢。JDrive的Adaptive/Base=1.05115258（>1.05）保留在表中；不能用合并均值掩盖。静态目录覆盖与实际执行计数分开；无region执行不说明业务模型不准确。

新5端口的源形态说明：[source-certificate-shape-note.md](../../ttg-conditional-prediction-20261206/source-certificate-shape-note.md)。这是source-shape解释；没有逐walker runtime rejection code，不据此推断某模型不准确或不适用。

三个repeat是固定fixture上的新进程重复，不是独立数据集抽样；不报告置信区间。未进行model-accuracy分析。
