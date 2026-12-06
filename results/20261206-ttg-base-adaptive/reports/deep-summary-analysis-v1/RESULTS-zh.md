# Dec6 Deep90：保存摘要分析

状态：90/90 cell 通过，90 份 summary 的 SHA-256 均与 index 引用一致；业务 oracle 全部通过；源码闭合检查通过；PostgreSQL 已停止（status 3），tunnel exit 0，无清理错误。

主指标：对每个固定 case/mode，先在每个独立启动进程内计算 3 个 evaluation workflow HTTP 总耗时的平均值，再对 3 个进程点取算术平均。每个 workflow 有 3 个业务 HTTP 操作。冷启动和 2 个 warmup 不进入主指标；逐 workflow 数据仍在原始 summary 中。三个重复按编号配对。

全10个固定 case 等权描述均值（ms）：off=2877.885；base=754.839；adaptive=754.406。性能比值：base_over_off=0.2623；adaptive_over_off=0.2621；adaptive_over_base=0.9994。

逐case工程检查：Adaptive/Base ≤1.05 有 10/10 个case通过。此阈值只是单侧工程检查，不是等效性证明。以下列出全部case比值（不是按请求池化）：

| Case | Base/Off | Adaptive/Off | Adaptive/Base | Adaptive/Base ≤1.05 |
|---|---:|---:|---:|:---:|
| deep/assembly_bom/larger | 0.2424 | 0.2331 | 0.9615 | 是 |
| deep/clinical_rounds/larger | 0.4114 | 0.4117 | 1.0007 | 是 |
| deep/curriculum_modules/larger | 0.3697 | 0.3759 | 1.0168 | 是 |
| deep/energy_distribution/larger | 0.2558 | 0.2580 | 1.0087 | 是 |
| deep/escalation_org/larger | 0.3857 | 0.3932 | 1.0195 | 是 |
| deep/incident_causality/larger | 0.2425 | 0.2383 | 0.9827 | 是 |
| deep/legal_evidence/larger | 0.2273 | 0.2232 | 0.9816 | 是 |
| deep/network_faults/larger | 0.2355 | 0.2394 | 1.0165 | 是 |
| deep/supply_provenance/larger | 0.2178 | 0.2125 | 0.9759 | 是 |
| deep/watershed_reaches/larger | 0.2179 | 0.2202 | 1.0107 | 是 |

目录结构：运行前对10个case的业务walker执行了每个恰好1个SQLBlock的断言；90份summary的catalog引用在同一case内保持同一SHA。本次只读summary，没有重读catalog JSON内容。

机制计数：summary中每个真实native scope的数值计数按Off/Base/Adaptive和cell分列；SQL SENT/Ready另行按请求角色汇总。catalog能力、作业准入/入队、完成、发布、消费是不同阶段，不能互相替代。Off没有native scopes；Base/Adaptive每个cell的native scope都按真实request_id与18个Deep业务请求逐一对应。

范围限制：3个进程重复针对同一固定fixture，不是独立数据集抽样；不报告置信区间、不把请求当独立样本，也不声称总体等效。Base/Off、Adaptive/Off是性能比值；Adaptive/Base≤1.05是单独工程阈值。
