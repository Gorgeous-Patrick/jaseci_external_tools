# 审查进度和未决问题

范围限八项。源版本已定位到论文参考 SHA，两个 PHP 项目初次移植分支头仍未知。逐应用审查记录在 apps 下，以下汇总已完成的静态溯源、Off 复核和参考输出检查。未运行原服务。

| 应用 | 上游入口至存储 | Jac 与夹具 | 历史 Off 轨迹 | 离线复核内容 | 建议 | 未决事项 |
| --- | --- | --- | --- | --- | --- | --- |
| DayTrader | 完成 | 完成 | 完成 | SQLite 明细与金额，重复符号 | B | Direct/EJB 上下文、默认持仓和变价 |
| OpenMRS | 完成 | 完成 | 完成 | 迭代栈、重复成员及回边 | B | Hibernate 批次、权限后过滤与共享率 |
| Keycloak | 完成 | 完成 | 完成 | 迭代解析及反转次序敏感性 | B | 指定 provider、按名称的次序、组缓存 |
| ERPNext | 完成 | 完成 | 完成 | 原函数内存替身、拓扑汇总 | C | 有效单据、Frappe 冷暖缓存、行内键 |
| OpenFGA | 完成 | 完成 | 完成 | 授权不动点与路径测试 | D | 部署 DSL、并行取消、真实 SQL 计划 |
| Apache Atlas | 完成 | 完成 | 完成 | 独立 DFS 与域外部件反例 | B | 后端切片、无输出 Process、有限深度 |
| TYPO3 | 完成 | 完成 | 完成 | 路径投影、pinned、按操作协议 | B | PHP 状态、根路径缓存与请求权重 |
| Contao | 完成 | 完成 | 完成 | 页面树、祖先候选、按操作协议 | C | PHP 继承、批量预装和单句探测对照 |

- [x] [DayTrader](apps/DT.md) · [逐项记录](apps/DT.json)
- [x] [OpenMRS](apps/MRS.md) · [逐项记录](apps/MRS.json)
- [x] [Keycloak](apps/KC.md) · [逐项记录](apps/KC.json)
- [x] [ERPNext](apps/ERP.md) · [逐项记录](apps/ERP.json)
- [x] [OpenFGA](apps/FGA.md) · [逐项记录](apps/FGA.json)
- [x] [Apache Atlas](apps/AT.md) · [逐项记录](apps/AT.json)
- [x] [TYPO3](apps/T3.md) · [逐项记录](apps/T3.json)
- [x] [Contao](apps/CT.md) · [逐项记录](apps/CT.json)

**共同完成项**　已核固定源码、部署前缀、行号路径、共享运行时、生成数据、29 份输入输出、24 个 Off 进程分类、19 项影响维度、逐项变化与五维评价、论文文字及优先级。

**共同待证**　同输入上游运行输出、生产分布、物理 SQL、实际命中、网络耗时和相对加速偏差。未读取写负载，未在共享机器上启动任何实验。[建议及最小重测](FINDINGS.md)。
