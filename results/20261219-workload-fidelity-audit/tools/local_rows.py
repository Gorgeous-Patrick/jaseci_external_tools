import json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def write(code,text):
 labels=['No material impact','May increase database work','May decrease database work','Changes dependency structure','Changes optimization opportunities','Unknown']
 data=[]
 for line in text.strip().splitlines():
  u,us,j,js,c,i,s,why,d=line.split(';')
  data.append(dict(upstream=u,us=us,jac=j,js=js,change=c,impact=' | '.join(labels[int(x)] for x in i),severity=s,why=why,dims=d))
 (root/'apps'/(code+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2))
write('DT','''
从 uidBean 确定用户，按账户筛持仓;TradeAppServlet.java:146-166 dispatch，TradeDirect.java:1983-1985 getHoldingsForUserSQL;已认证 Root 出发;server.jac:20-26 get_holdings;Equivalent reformulation;3;Medium;所选持仓在隔离实例内对应，关系边取代 account/profile 子查询，索引形态改变，语句数未必减少;1,2,4,14
通知过滤器取关闭订单并可能写状态;OrdersAlertFilter.java:35,59-96 doFilter，TradeDirect.java:694-723 getClosedOrders;仅投资组合操作;server.jac:20-46 PortfolioRead;Removed;234;High;删除额外读写、事务及可能的失效边界，缩小非优化路径占比，不能外推完整页面收益;1,2,3,4,10,12,16,19
持仓集合为空走提示分支;TradeServletAction.java:435-459 doPortfolio;无子节点时直接汇总空列表;server.jac:20-25,41-46 finish;Preserved;0;Low;相同空输入均不进入查价，提示文字不同;1,8,11
每个持仓请求一次报价;TradeServletAction.java:440-451 doPortfolio，TradeAction.java:454-467 getQuote;逐 Holding entry 读 QuotedBy;server.jac:26-30 get_quote;Preserved;0;Low;有效输入按出现次数读取，共用报价仍重复发起逻辑查找;1,9,14
持仓已经包含 symbol，Direct 直接按主键查;TradeDirect.java:796-811,1576-1579,1994 getQuote，Table.ddl:24-33,46-57,100;节点同时存 symbol 与到 Quote 的边;server.jac:8-18,27-30，fixtures.py:17-25;Modified;134;High;应用本可用 symbol 集合批查，图化后先按源解析邻接再载入对象，增加可融合的寻址工作。不是上游新增一层业务判定;1,2,3,4,5,9,10,12,13,15,16,17
默认 EJB Criteria 与 EAGER Quote，随后 find;TradeConfig.java:34-37，TradeSLSBBean.java:418-424,472-489，HoldingDataBean.java:65-74,151-156，daytrader-ee7-ejb/src/main/resources/META-INF/persistence.xml:32;Off 按需图取数;server.jac:23-30;Modified;145;High;移除持仓加载时满足报价关系的机会。若 provider 合并或复用，原执行会少发请求。是否发生未知;2,3,4,5,9,10,12,13,15,16
每个 Direct 取数方法显式调用提交与释放;TradeDirect.java:775-794,868-900 getQuote/getHoldings;一次 walker 请求;server.jac:20-46 PortfolioRead;Modified;235;Medium;未逐项复刻提交边界，可能减少控制消息，不能等同独立事务下的可见性;2,3,10,13,19
非法 symbol 返回占位，Direct 无行可返回 null;TradeAction.java:458-465，TradeDirect.java:796-812;强制唯一报价且符号一致;server.jac:27-30 get_quote，oracle.py:31-42;Modified;45;Medium;异常域收紧，合法夹具没有该分支，缺失输入不等价;1,8,11,18
JSP 先按 symbol 覆盖再逐行计算;portfolio.jsp:168-193,225-230;按读取值立即累计整数分;server.jac:31-45 finish;Simplified;05;Low;静止价格、正整数数量下金额一致，应用计算时间位置改变，可重叠工作不同。并发改价或百分比输出不在等价域;9,13,19
SQL 无显式排序，页面沿集合顺序;TradeDirect.java:868-887,1983-1985，portfolio.jsp:175-189;按持仓 ID 排序后校验;prepare.py:66-70 compare;Simplified;0;Low;仅验证口径放宽，排序在计时外，未校验页面顺序;1,19
建库随机持仓和符号;TradeBuildDB.java:148-154，TradeConfig.java:65,81,394;固定 100 持仓与 50 报价;fixtures.py:2-34 make_fixture;Modified;14;High;超过原生成器默认上限，重复模式固定，增大可批量工作和重复对象复用，无法由此估算原始收益;1,2,3,7,9,10,11,12,13,15,16,17,18,19
''')
write('AT','''
GET 按 GUID、方向、深度请求;LineageREST.java:97-110 getLineageGraph，EntityLineageService.java:201-221 validateEntityTypeAndCheckIfDataSet;指定目标仅 Dataset;server.jac:40-45 AtlasLineageRead，fixtures.py:67-70;Simplified;23;Medium;省去按 GUID 找入口及部分参数判断，Jac 仍要解析请求目标。未覆盖错误类型或 Process 根分支;1,2,3,4,8,14
GUID 缓存未中才查询;AtlasGraphUtilsV2.java:486-500 findByGuid，GraphTransactionInterceptor.java:55,77-96;按已映射的 target_key 进入;fixtures.py:67-70 operations，server.jac:40-45;Modified;35;Medium;不能把上游校验和查起点视为必发两次远端查询。图缓存与 Session 不同;2,3,9,10,13
带分类实体鉴权、遍历后脱敏;EntityGraphRetriever.java:301-321 toAtlasEntityHeaderWithClassifications，EntityLineageService.java:201-221,692-700;固定 ACTIVE、同一合法 owner，字段投影;server.jac:7-12，oracle.py:39-48，assemble.py:11-15;Removed;24;High;减少外围读、属性解析与结果清理，不覆盖鉴权失败。后置脱敏本身并不省去已遍历的边;1,2,8,11,12,13,19
V1 可提交 Gremlin；V2 为默认;AtlasConfiguration.java:83-86，EntityLineageService.java:110-120,273-305,634-647 getLineageInfo;固定 V2 路径;fixtures.py:58-65，server.jac:17-45;Simplified;45;High;只比较逐步发现的 V2，V1 把遍历交给脚本，网络边界可能不同。未删除一个 V2 已启用的批处理;2,3,4,5,14,15,16,17
DataSet 取入向 inputs，Process 取出向 outputs;0010-base_model.json:74-93,212-227，EntityLineageService.java:457-477 traverseEdges;反向 typed input 与正向 typed output;server.jac:19-37 dataset/process;Preserved;0;Low;两步均从上一步实际端点继续，Process 存在于原数据模型;1,4,5,6,7,14
顶点直接提供边迭代器与端点;AtlasJanusVertex.java:47-60 getEdges，EntityLineageService.java:462-471;edge visit 获取边和目标的 ID 与对象;server.jac:24,33，data/impl/query_planner.impl.jac:557-626 resolve_query_edges;Modified;145;High;缓存未中时多出显式关系、边和端点物化阶段，能被预取覆盖，不能量化与图存储的差值;1,2,3,4,5,10,12,13,15,16,17
V2 深度 0 转负数，沿 DFS 先发射再递归;EntityLineageService.java:309-325,453-480;无界 FIFO 和按 dataset GUID 的 seen;server.jac:17-37，runtime/osp_kernel.jac:150-206;Equivalent reformulation;34;Medium;当前静态无限深集合相同。调度顺序影响相邻读取、复用距离与可提前工作，有限深度不能套用;5,6,8,9,10,14,17,18,19
仅在存在非空输出端点时加入输入关系;EntityLineageService.java:468-476 traverseEdges;输入边 entry 立即收集，限定有产出;server.jac:26-29 input_relation，oracle.py:47-49;Modified;45;High;无输出时会暴露额外关系与头。当前验收条件排除，提前发射解除输入边输出对后续读取的依赖;4,7,8,11,13,16,18
实体 GUID 从边端点解析;EntityLineageService.java:653-671 processEdge;边冗余 process_guid 和 dataset_guid;server.jac:13-14,26-37，fixtures.py:30-41;Added;234;Medium;关系组装不必再从对象求键，代价是更宽边，节点仍用于遍历及 header。净传输量未知;4,12,13,14,16,19
按 GUID 去重并限制关系数量;EntityLineageService.java:582-619,653-684，AtlasLineageInfo.java:227-243 equals;先累积再转三元组集合，保留有边引用的头;assemble.py:4-20，oracle.py:32-49;Simplified;45;Medium;有效域内投影相同，未保留上限和在线去重，可能增加暂存与末尾计算，不应据上限推断少查了边;6,9,11,12,13,19
后端图形状开放;0010-base_model.json:212-227 输入输出为集合;固定两个强连通分量、共享 Process、自环及孤点;fixtures.py:24-70 make_fixture;Added;4;High;回边命中和重复模式有意构造，适合验证终止和融合，不能推断生产中的扇出、深度或平均收益;5,6,7,8,9,10,11,16,17,18
''')
