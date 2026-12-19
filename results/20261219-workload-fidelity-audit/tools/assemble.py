"""Assemble the narrative and its row-level audit trail entirely offline."""
from paths import A,E,J,R,W,binds,paths
from pathlib import Path
from collections import Counter
import re,csv,json,hashlib,subprocess
T=A/'tools'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def rd(p):return p.read_text().strip()
def get(p):return json.loads(p.read_bytes())
def read(n):
 with (E/(n+'.csv')).open() as f:return list(csv.DictReader(f))
def write(p,rows):
 with p.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
def tab(headers,rows):
 def line(row):return '| '+' | '.join(str(i).replace('|',' / ').replace('\n',' ') for i in row)+' |'
 return '\n'.join([line(headers),line(['---']*len(headers))]+list(map(line,rows)))
def git(*args):return subprocess.check_output(['git','-C',str(J),*args])
jrev='b4a18d635951586471a8461ec6471cfe56233163'
rev='a7bdd86e5190c4a94abf48877b4d9e951ace86c3'
info={
'DT':('B','Direct 逐持仓查价可信，默认 EJB 和 100/50 分布需区分','Direct/EJB 上下文、默认持仓和变价','SQLite 明细与金额，重复符号','Java EE 7 · 组合估值'),
'MRS':('B','真实递归和已见判断，子外键二次寻址','Hibernate 批次、权限后过滤与共享率','迭代栈、重复成员及回边','Java · 按发生次序展开成员'),
'KC':('B','父键转边，人为顺序与长链','指定 provider、按名称的次序、组缓存','迭代解析及反转次序敏感性','Java · 自定义属性解析'),
'ERP':('C','真实算术，读算分离及无效数量','有效单据、Frappe 冷暖缓存、行内键','原函数内存替身、拓扑汇总','Python · 子装配单位工序成本'),
'FGA':('D','调度串行化，元组目标二次寻址','部署 DSL、并行取消、真实 SQL 计划','授权不动点与路径测试','Go · 固定关系的权限检查'),
'AT':('B','V2 两跳真实，图存储与顺序改变','后端切片、无输出 Process、有限深度','独立 DFS 与域外部件反例','Java · 输出血缘'),
'T3':('B','真实子树分支，新增根路径和状态差异','PHP 状态、根路径缓存与请求权重','路径投影、pinned、按操作协议','PHP · 普通层次菜单'),
'CT':('C','存在性被拆成枚举，保护继承缩减','PHP 继承、批量预装和单句探测对照','页面树、祖先候选、按操作协议','PHP · 组权限导航')}
dims=['logical_reads','physical_sql','protocol_exchanges','dependent_reads','serial_depth','traversal_depth','fan_out','branch_selectivity','repeated_reads','cache_hits','visited_objects','loaded_rows_objects','transfer','cross_method','batching','fusion','prefetch','predictability','overlap_compute']
impact={'No material impact':'无实质影响','May increase database work':'可能增负','May decrease database work':'可能减负','Changes dependency structure':'依赖改变','Changes optimization opportunities':'机会改变','Unknown':'净效应未知'}
apps={b['app']:k for k,b in binds.items()}
matrix=[];detail=[];overall=[];audit=[];index=[];tested=set()
files=read('source-files')
for k,b in binds.items():
 name=b['name'];app=b['app'];grade,gap,unknown,checks,title=info[k]
 md=rd(A/'apps'/(k+'.md'))
 if md.startswith('## ') or md.startswith('### '+name):md=md.split('\n',1)[1].strip()
 ratings=re.findall(r'(?m)^\| [^|]+ \| (High|Moderate|Low|Insufficient evidence) \|',md);assert len(ratings)==5
 overall.append([name,*ratings,gap,grade])
 audit.append([name,'完成','完成','完成',checks,grade,unknown])
 link=f'[{b["repo"]}@{b["commit"][:12]}](https://github.com/{b["repo"]}/tree/{b["commit"]})'
 heading=f'## {k} · {name} ｜ {title}'
 table=[]
 sub=get(A/'apps'/(k+'.json'))
 cited=set()
 for i,r in enumerate(sub,1):
  rowid=k+('%02d'%i);labels=r['impact'].split(' | ')
  u=paths(k,r['us'],True);j=paths(k,r['js'],False)
  assert u and j
  cited.update(u);tested.update(j)
  def names(ls):return ' | '.join(str(p.relative_to(W)) if not p.is_relative_to(A) else str(p.relative_to(A)) for p in ls)
  rel=set(map(int,r['dims'].split(',')));assert rel<=set(range(1,20))
  row=dict(id=rowid,application=name,upstream_logic=r['upstream'],upstream_source=r['us'],jac_counterpart=r['jac'],jac_source=r['js'],transformation=r['change'],db_access_impact=r['impact'],severity=r['severity'],mechanism=r['why'],dimensions=r['dims'],upstream_repo=b['repo'],upstream_commit=b['commit'],upstream_paths=names(u),jac_business_commit=b['jac_commit'],jac_suite_revision=jrev,jac_actual_sha256=sha(E/k/'server.jac'),jac_paths=names(j),runtime_base=rev,source_evidence='Source-confirmed',impact_evidence='Inferred / Unknown' if 'Unknown' in labels else 'Inferred',physical_delta_vs_upstream='Unknown',recommendation=grade)
  for n,s in enumerate(dims,1):row[f'{n:02d}_{s}']='相关' if n in rel else '未单独判定'
  matrix.append(row)
  table.append([rowid+' '+r['upstream'],r['us'],r['jac'],r['js'],r['change'],r['severity']+' · '+'、'.join(impact[t] for t in labels)+'。'+r['why']+' 〔'+r['dims']+'〕'])
 detail.extend([heading,f'上游 {link}，Jac 业务提交 {b["jac_commit"][:12]}，J/{b["root"]}。[参测副本](evidence/{k}/server.jac) · [预期输出](evidence/{k}/expected.json)。',md,'### 逐项对应与影响',tab(['上游逻辑','上游源码','Jac 对应','Jac 源码','转换','数据库影响、机制与维度'],table)])
 index += ['### '+name+' · '+str(len(sub))+' 项逻辑对应',f'[原始位置与函数行号](apps/{k}.json) · [本次业务副本](evidence/{k}/server.jac)。上游根相对路径如下。','\n'.join(f'- [{p.relative_to(A/"upstream"/k)}]({p.relative_to(A)})' for p in sorted(cited))]
 for name0,rec in b['files'].items():
  p=W/name0;assert sha(p)==rec['sha256'],p
  if p.is_relative_to(J):tested.add(p)
 assert (E/k/'server.jac').read_text().startswith((J/b['root']/'app/server.jac').read_text().rstrip())
write(A/'FIDELITY_MATRIX.csv',matrix)
for p in ['conditional_candidate_ports/test_candidates.py','conditional_candidate_ports/common.py']:tested.add(J/p)
for p in ['runtime/ttg_access_plan.py','runtime/ttg_recursive_call_sql.py','runtime/ttg_templates.jac','runtime/impl/runtime.impl.jac','runtime/osp_kernel.jac','server/impl/server.impl.jac','server/impl/session.impl.jac','data/impl/store.impl.jac','data/impl/sqlcompile.impl.jac','data/impl/query_planner.impl.jac']:tested.add(R/p)
for p in ['ttg-replacement-visit-20261207/test_visit_semantics.py','visitweave-graph-counts-20261218/replay.py','visitweave-full-20261219/batch_v3.py','visitweave-full-20261219/phases_s2.py','visitweave-full-20261219/results.py','visitweave-singleton-regions-20261218/observe_readonly.py']:tested.add(W/'reproduction'/p)
logs=[];runtime={Path(x['path']):x['sha256'] for x in get(R.parents[1]/'files.json')}
for p in sorted(tested):
 loc='workspace';com='';proof='SHA256 only'
 if p.is_relative_to(J):
  loc='J';com=git('log','-1','--format=%H',jrev,'--',str(p.relative_to(J))).decode().strip()
  assert git('show',com+':'+str(p.relative_to(J)))==p.read_bytes(),p
  proof='git show byte match'
 elif p.is_relative_to(R):
  loc='R';com=rev;assert runtime[p]==sha(p)
  proof='snapshot hash, with capacity overlays'
 logs.append(dict(root=loc,workspace_path=p.relative_to(W),revision=com,sha256=sha(p),evidence=proof))
write(E/'local-files.csv',logs)
def save(path,parts):path.write_text('\n\n'.join(parts).strip()+'\n')
source=A/'SOURCE_MAP.md';marker='## 复核补录'
save(source,[rd(source).split(marker)[0].strip(),marker,rd(T/'sources-extra.md'),*index])
save(A/'CHECKLIST.md',['# 审查进度和未决问题','范围限八项。源版本已定位到论文参考 SHA，两个 PHP 项目初次移植分支头仍未知。逐应用审查记录在 apps 下，以下汇总已完成的静态溯源、Off 复核和参考输出检查。未运行原服务。',tab(['应用','上游入口至存储','Jac 与夹具','历史 Off 轨迹','离线复核内容','建议','未决事项'],audit),'\n'.join('- [x] ['+v['name']+'](apps/'+k+'.md) · [逐项记录](apps/'+k+'.json)' for k,v in binds.items()),'**共同完成项**　已核固定源码、部署前缀、行号路径、共享运行时、生成数据、29 份输入输出、24 个 Off 进程分类、19 项影响维度、逐项变化与五维评价、论文文字及优先级。','**共同待证**　同输入上游运行输出、生产分布、物理 SQL、实际命中、网络耗时和相对加速偏差。未读取写负载，未在共享机器上启动任何实验。[建议及最小重测](FINDINGS.md)。'])
def pick(key,app,arm=None,unit=None):
 x,=[x for x in read(key) if x['app']==app and (arm is None or x['arm']==arm) and (unit is None or x['unit']==unit)]
 return x
def fmt(x):return '%g'%float(x)
def group(v,*ks):return [fmt(v[k]) for k in ks]
def arg(v,*ks):return ' / '.join(group(v,*ks))
def time(x):return '%.2f'%float(x)
def section(x):return rd(T/(x+'.md'))
stat=[];q=[];prediction=[];comp=[];timing=[]
for app,k in apps.items():
 name=binds[k]['name'];g=pick('graph-counts',app);s=pick('sizes',app);oq=pick('exchanges',app,'jac-off')
 stat.append([name,'%.4f'%float(s['GB']),s['instances'],s['database_nodes']+' / '+s['database_edges'],s['selected_nodes']+' / '+s['selected_edges'],*group(g,'accesses','within_call','sqlblocks','sqlregions'),arg(g,'one_block_regions','multi_block_regions')])
 assert float(oq['combined'])==float(oq['write'])==0
 q.append([name,*group(oq,'id','payload','control','ready_messages','sql_statements_sent'),arg(pick('exchanges',app,'jac-base-wait'),'ready_messages','sql_statements_sent'),arg(pick('exchanges',app,'jac-adaptive-wait'),'ready_messages','sql_statements_sent')])
 arms=['jac-off','jac-base-wait','jac-adaptive-wait','jac-adaptive-one-wait']
 tt=[pick('e2e',app,m) for m in arms]
 timing.append([name,*['%.1f [%.1f–%.1f]'%tuple(float(x[f]) for f in ('e2e_ms','min_ms','max_ms')) for x in tt], '%.2f×'%float(tt[2]['speedup'])])
 comp.append([name,*[fmt(pick('exchanges',app,m)['ready_messages'])+' / '+time(pick('dbtime',app,m)['protocol_union_ms']) for m in ['sequelize_original','reformulator',arms[0],arms[2]]]])
 if k not in ['DT','AT','ERP']:
  z=pick('prediction',app)
  u=[pick('usage',app,m,'payload') for m in arms[2:]]
  assert all(x['complete']=='1' for x in u)
  prediction.append([name,arg(z,'scored','unknown'),'%.4f'%float(z['mean_actual']),'%.6f / %.6f'%(float(z['count_mse']),float(z['constant1_mse'])),' / '.join('%.1f'%(float(t['P_minus_U'])/8) for t in u),' / '.join('%.1f%%'%(float(t['effective'])*100) for t in u),'%+.1f%%'%(100*(float(tt[2]['e2e_ms'])/float(tt[3]['e2e_ms'])-1))])
summary=['## 八项独立评价',tab(['应用','业务','控制流','数据依赖','数据库访问','优化机会','首要差异','建议'],overall),
'High 表示在所选操作及声明的输入域内关键环节有正面依据，Moderate 表示主干保留但有重要条件或改写，Low 表示核心机制明显改变，Insufficient evidence 留给无法判断的维度。评级针对各章限定的投影，不给总体平均分。数据库访问的 Low 表示取数机制有可识别的改变，不表示已测出额外 SQL 的净数量。',
'建议 A 为可直接作为主要派生案例，B 为须明确披露限制，C 为修正后再承担主要性能论据，D 为受上游启发的变体，E 为不足判断。五项 B、两项 C、一项 D。没有一项适合无说明地当作原系统复现。']
numbers=['## 实测事实与结构计数分开读','### 规模与分组',
'来源为 [数据库实表](evidence/sizes.csv)、[分组](evidence/graph-counts.csv) 和 [站点计数](evidence/trace-sites.json)。数据库大小用十进制 GB。总节点、总边与单一业务实例的节点、边均按原清单，不把额外运行时根算作业务节点。一个实例可以被同一工作流的多个请求重复访问，逻辑 Access 也不是唯一对象数。',
tab(['应用','GB','实例','全库节点 / 边','所选节点 / 边','Access','调用内','块','区域','单块 / 多块区域'],stat),
'每行来自一个工作流的独立 Off/Base 配对计数。visitweave-full-20261219/results.py:61–73 核对两边计划和序列后保留 Base 事件。visitweave-graph-counts-20261218/replay.py:12–114 按操作、作用域、栈帧和站点重放，调用内基线在相邻的同帧同块段上分组，缺帧时拆开。树按入口，递归按帧，条件 visit 可按单事件建立块。同一模板在不同执行处可以多次计数。每个访问归入一块，未覆盖站点计隐式单读块，单块也计一区域。Keycloak、TYPO3、Contao 的隐式块分别有 5、147、182 个。以上是已执行路径上的结构分区，既不等于实际任务启动，也不证明编译器优化了全部站点。',
'### 从 Jac Off 到优化臂的协议证据',
tab(['应用','Off ID','Off 载荷','Off 控制','Off Ready','Off sent','Base Ready / sent','Adaptive Ready / sent'],q),
'取 [协议表](evidence/exchanges.csv) 中每完整工作流均值。Ready 是 PostgreSQL ReadyForQuery 完成数，sent 是发出的 SQL 语句数，不能解释为 TCP 包数或串行延迟。Off 八项合并类及写类均为 0。DT 的 100 次查价与 50 个不同报价共存，54 个载荷交换不能当成 54 个报价或据此推出命中率。FGA 有 3453 个 Access 和 2693 个 ID 交换，KC 为 1661 和 1647。方向与复用可能性相符，不能凭差值确定命中哪层缓存。逐请求分类见 [Off 分解](evidence/off-protocol-by-operation.csv)，每个输入均有 8 个控制类交换。',
'### 同一移植上比较的边界',
tab(['应用','Off','Base','Adaptive','Assume One','Off / Adaptive'],timing),
'单位 ms/工作流，方括号为三个进程均值的最小至最大值。按 Full19 README 和 results.py:28–59，冷 1、预热 2、评估 8。同一评估工作流业务 HTTP 求和，进程内平均再等权平均。应用位于 clarity3，直连 clarity1 PostgreSQL 18.6，专用库重启，不清 OS 页缓存。模拟的是需要执行的业务路径。等待可包含于 HTTP，响应后 drain 单列。进程范围不构成置信区间。见 [原均值](evidence/e2e.csv)、[进程](evidence/e2e-process.csv)、[操作分解](evidence/operation-means.csv)。',
'### RQ2 的辅助证据',
tab(['应用','JS 原版','Reformulator','Jac Off','Adaptive'],comp),
'每格为 Ready 次数 / 客户端协议区间并集 ms。数值取 [exchanges](evidence/exchanges.csv) 与 [dbtime](evidence/dbtime.csv)，使用各自汇总边界，不相减估算 CPU。前者按数据库 ReadyForQuery 消息计数，后者在每个请求内合并重叠区间。Jac 的协议分类与 E2E 进程交叉核对，DB time 为独立诊断。JS 的 combined 一次可带关系与属性。DayTrader 从 101 到 2 次 combined，加上控制为 103 到 4 次 Ready，外部改写后的协议时间比 Adaptive 短。OpenMRS 也从 1531 到 768 次 combined，ERPNext 从 1107 到 892。其余五项这两列的完成数相同，不能据此判断工具一般能力或证明生成代码完全一样。',
'### RQ3 的辅助证据',
tab(['应用','可评分 / 未知','实际均次','MSE 学习 / 固定 1','载荷未用 学习 / 固定 1','实际满足率 学习 / 固定 1','学习相对 1 耗时'],prediction),
'仅列有预测表的五项。按 [预测逐进程](evidence/prediction-process.csv) 及 [汇总](evidence/prediction.csv) 报每进程平均有效分母和未知量，MSE 在同一可评分队列上比较访问次数。不是路径相互独立的样本，也不能直接解读为真实站点的展开概率。按 [利用率](evidence/usage.csv) 的 payload 单位，P 为预取，D 为需求，I 为交集，U 为真正满足的需求。准确率 I/P、覆盖率 I/D、实际满足率 U/D 分开。表中未用量为每进程 P−U 再除以 8，单位为每工作流的对象计数，非字节。比例按进程计算后平均。最后一列为 E2E 均值之比减一，正值为学习较慢。不同指标来自独立观测，不能当成相同请求逐行归因。OpenFGA 两种估计的载荷未用量都为零，命中覆盖、启发时机与成本却可能不同。仅凭 MSE 无法解释时间差。']
legend=['## 逐应用证据与对应表','表内上游和 Jac 位置为源码事实。转换分类依次可用 Preserved（保留）、Equivalent reformulation（限域等价改写）、Simplified（缩减）、Removed（删除）、Added（新增）、Modified（实质改变）、Unverified（证据不足）。本轮只对存在具体源码对应的行归类。部署和效应不明处单列 Unknown，未将推测归为已测。数据库影响按 Low / Medium / High / Uncertain 标明可能影响程度，并列多种机制。无实质影响只针对当前有效域内的数据库工作。〔〕中数字对应下表，表示涉及的维度，不表示差异已经显著。逐行英文分类和完整路径见 CSV。',tab(['编号','影响维度'],[[i+1,n] for i,n in enumerate('逻辑读取 物理SQL 协议交换 依赖读数 串行依赖深度 遍历深度 扇出 分支选择率 重复读 缓存命中 访问对象 载入行及对象 传输量 跨方法依赖 批量机会 融合机会 预取机会 可预测性 可重叠计算'.split())])]
def embed(p):return re.sub(r'(?m)^(#+) ',r'#\1 ',rd(A/p))
save(A/'REPORT-zh.md',[section('opening'),*summary,*numbers,*legend,*detail,section('cross'),embed('FINDINGS.md'),embed('PAPER-TEXT.md'),section('reproduce')])
