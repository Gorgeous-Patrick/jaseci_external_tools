"""Build the study tables and Chinese report, with checks across measurement families."""
from results_checked import *
from math import isclose
import datetime

def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def index(rs,*ks):
    d={tuple(r[k] for k in ks):r for r in rs}
    assert len(d)==len(rs)
    return d
def report(s,c,dest):
    dest.mkdir()
    receipt=read(s/'complete.json')
    assert receipt['passed'] and (receipt['main'],receipt['pilots'])==(789,236)
    for f in receipt['results']+receipt['archives']:assert ref(f['path'])==f
    logs=rows(H/'audit-checked.csv')
    assert len(logs)==1025 and all(r['end_utc']<=t['start_utc'] for r,t in zip(logs,logs[1:]))
    assert all(r['pg_status']=='3' and r['pidfile_exists']=='False' for r in logs)
    apps=list(ids);arms=['sequelize_original','reformulator',*ARM.values()]
    workloads=rows(H/'workloads.csv')
    assert [(r['app'],r['label']) for r in workloads]==list(labels.items())
    assert len({r['database_id'] for r in workloads})==19 and all(5e9<=int(r['database_bytes'])<=1e10 for r in workloads)
    e=index(rows(s/'e2e.csv'),'app','mode')
    stackrows=index(rows(s/'exchanges.csv'),'app','arm')
    db=index(rows(s/'dbtime.csv'),'app','arm')
    pred=index(rows(s/'prediction.csv'),'app')
    graph=index(rows(s/'graph/graph-counts.csv'),'app')
    usage=index(rows(s/'usage.csv'),'app','arm','unit')
    assert len(stackrows)==126 and len(db)==66 and len(usage)==168 and len(e)==84 and len(graph)==21 and len(pred)==5
    assert all(float(r['missing_durations'])==0 for r in db.values())
    assert all(int(r['complete_processes'])==3 and float(r['U'])<=float(r['intersection']) for r in usage.values())
    joined=[]
    for r in workloads:
        a=r['app'];g=graph[a,]
        rec=dict(r,case_id=ids[a])
        rec.update({'graph_'+k:v for k,v in g.items() if k not in ('app','case_id','label')})
        for m in MODES:
            z=e[a,m];x=stackrows[a,ARM[m]]
            assert float(z['ready'])==float(x['ready_messages']) and float(z['sent'])==float(x['sql_statements_sent'])
            for k in ['e2e_ms','min_ms','max_ms','speedup','tagged','block_only','inclusive_starts','fg','bg','wait_ms','drain_ms','cancelled']:
                rec[m+'_'+k]=z[k]
        joined.append(rec)
        for arm in arms:
            x=stackrows[a,arm]
            if a in DEEP and arm=='reformulator':
                assert x['status']=='semantic_invalid' and not x['ready_messages']
            else:
                assert x['status']=='measured'
                assert isclose(sum(float(x[k]) for k in ('id','payload','combined','control','write')),float(x['ready_messages']))
            assert ((a,arm) in db)==(a not in DEEP)
    csvfile(dest/'workload-summary.csv',joined)
    ev=rows(s/'operations.csv')
    assert sum(x['phase']=='evaluation' for x in ev)==5952
    errors=Counter({k:sum(int(x.get(k) or 0) for x in ev if x['phase']=='evaluation') for k in ('cancelled','worker_errors','block_wait_fallback')})
    assert not any(int(x[k] or 0) for x in ev if x['phase']=='evaluation' for k in ('worker_errors',))
    assert all((x['block_wait_enabled']=='True' or int(x['block_wait_enabled'])>0) for x in ev if x['mode']!='off')
    agg=defaultdict(list)
    for q in ev:agg[q['app'],q['mode'],q['repeat'],q['phase'],q['wf']].append(q)
    assert len(agg)==252*11
    wf=[]
    for (app,m,rep,phase,i),qs in agg.items():
        wf.append(dict(app=app,mode=m,repeat=rep,phase=phase,workflow=i,http_requests=len(qs),
                 **{k:sum(float(q[k] or 0) for q in qs) for k in ['http_ms','fg','bg','sent','tagged','block_only','cancelled','drain_ms','block_wait_ns','block_wait_ready','block_wait_fallback']}))
    csvfile(dest/'workflows.csv',wf)
    for r in rows(s/'e2e-process.csv'):
        v=[x['http_ms'] for x in wf if all(x[k]==r[k] for k in ['app','mode','repeat']) and x['phase']=='evaluation']
        assert len(v)==8 and isclose(mean(v),float(r['e2e_ms']))
    for p in (H/'deep_protocol',H/'review_protocol'):
        for file in p.glob('*.json.gz'):
            d=load(file);assert d['passed'] and not d['unknown']
            assert all(sum(r.get(k,0) for k in ['id','payload','combined','control','write'])==r.get('ready_messages',0) for r in d['requests'])
    assert len(list((H/'deep_protocol').glob('*.json.gz')))==120 and len(list((H/'review_protocol').glob('*.json.gz')))==276
    out=[];put=out.append
    def table(head,data):
        put('');put('| '+' | '.join(head)+' |');put('|:---|'+'---:|'*(len(head)-1))
        for row in data:
            assert len(row)==len(head)
            put('| '+' | '.join(map(str,row))+' |')
        put('')
    def fmt(v):return f'{float(v):.2f}'
    def pct(v):return f'{float(v):.1%}' if v else '—'
    def number(v):return f'{float(v):g}' if v not in (None,"") else '—'

    faster=[labels[a] for a in apps if float(e[a,'adaptive']['speedup'])>1]
    worse=[labels[a] for a in apps if float(e[a,'base']['speedup'])<1]
    protocol=[a for a in apps if a not in DEEP]
    slower=[labels[a] for a in protocol if float(db[a,ARM['adaptive']]['protocol_union_ms']) >= float(db[a,'reformulator']['protocol_union_ms'])]
    put('# VisitWeave 大号完整实验 · post4')
    put(f'''
21 个工作负载、19 座 5–10 GB 数据库。1,025 个归档单元通过核对，含 236 个先导和 789 个正式单元。Adaptive 的 E2E 均值在 {len(faster)}/21 项低于 Off。Base 均值高于 Off 的有 {', '.join(worse) or '零项'}。在 11 项外部对照中，Adaptive 的 Client Protocol Time 均值在 {11-len(slower)} 项低于 Reformulator，其他项为 {', '.join(slower) or '无'}。这些都是描述性比较。

clarity3 运行应用，clarity1 专用 PostgreSQL 使用 SSD。四个 Jac 模式采用同一个实验原型，在适用路径上合并关系和节点内容查询，按需加载邻接边。需要读取边对象的后台查询保留两阶段路径。原生查询缓存开启，按起点特殊缓存关闭，优化模式开启等待，容量 16384。前后台和 JS 均不复用命名预备语句，允许匿名 Parse/Bind。JS 沿用大号完整实验的原始参数化方式。Contao 和 TYPO3 使用四层 781 页与五个请求，ERPNext 使用修正后的 BOM。数据库扩容不放大业务分量。

每条件 3 个独立应用进程，每进程 1 次冷启动、2 次预热、8 次评价。每个完整工作流先累加业务 HTTP，按进程内均值再跨进程等权。独立观察器单独采集计数、协议和利用率，不将不同计时层相加。范围是进程间波动。E2E 评价请求中取消 {errors['cancelled']} 次、worker 错误 {errors['worker_errors']} 次、等待回退 {errors['block_wait_fallback']} 次。

[逐进程审计](../audit-checked.csv) · [数据库规模](../workloads.csv) · [总表](workload-summary.csv) · [工作流](workflows.csv) · [各组原始汇总](../results-s4/) · [图表](../charts-v1/figures/)

## 1　端到端时间（ms/完整工作流）

加速为 Off / Adaptive，最后一列为 Adaptive 相对固定 1 的用时变化。''')
    table(['应用','Off','Base','Adaptive','固定 1','Adaptive 加速','相对固定 1'],([labels[a],*[fmt(e[a,m]['e2e_ms'])for m in MODES],f"{float(e[a,'adaptive']['speedup']):.2f}×",f"{float(e[a,'adaptive']['e2e_ms'])/float(e[a,'adaptive-one']['e2e_ms'])-1:+.1%}"] for a in apps))
    put("""## 2　动态分组\n\nOff 与 Base 的需求轨迹核对后，在扩展依赖图中分组。单次读取也可构成一个块，单块也可构成一个区域。后台任务启动次数单列。""")
    table(['应用','逻辑读取','过程内','SQLBlock','SQLRegion','隐式单读块','仅含一块的区域'],([labels[a],*[graph[a,][k] for k in ['accesses','within_call','sqlblocks','sqlregions','implicit_singleton_blocks','one_block_regions']]]for a in apps))
    put("""## 3　Access-count prediction accuracy\n\n同一批前置预测对照实际后继访问次数。有效和未知均为进程均值，误差为进程内 MSE 的等权均值。""")
    table(['应用','有效','未知','预测均值','实际均值','learned MSE','固定 1 MSE'],([labels[a],number(v['scored']),number(v['unknown']),*[f'{float(v[k]):.6f}' for k in ['mean_prediction','mean_actual','count_mse','constant1_mse']]]for (a,),v in pred.items()))
    put("""## 4　协议交换（次/工作流）\n\n按 ReadyForQuery 计数，一次可含多条 SQL。10 个 Deep 的原工具转换未通过语义核对，空缺不按 0 处理。""")
    table(['应用','Sequelize','Reformulator','Off','Base','Adaptive','固定 1'],([labels[a],*[number(stackrows[a,m]['ready_messages'])for m in arms]]for a in apps))
    put("""## 5　数据库时间（服务端累计 / 客户端协议时间，ms/工作流）\n\n主要跨系统指标取前后台协议区间并集，含响应后协议活动。服务器处理为各条执行墙钟累加，可重叠。二者均不能与 HTTP 或等待直接相加。""")
    table(['应用','Sequelize','Reformulator','Off','Base','Adaptive','固定 1'],([labels[a],*[fmt(db[a,m]['server_ms'])+' / '+fmt(db[a,m]['protocol_union_ms'])for m in arms]] for a in apps if a not in DEEP))
    put("""## 6　Adaptive 对象预取利用率\n\nP 为预取集合，D 为需求，I 为交集，U 为实际从预取副本满足的需求。准确率 I/P，覆盖率 I/D，实际利用率 U/D，过取 P−U。每工作流平均数量按进程总量除以 8。比例先在进程内计算。关系结果和全部模式见 [usage.csv](../results-s4/usage.csv)。""")
    table(['应用','预取 P','需求 D','交集 I','满足 U','准确率','覆盖率','实际利用率','过取'],([labels[a],*[number(float(v[k])/8)for k in ('P','D','intersection','U')],*[pct(v[k]) for k in ('accuracy','coverage','effective')],number(float(v['P_minus_U'])/8)] for a in apps for v in [usage[a,ARM['adaptive'],'payload']]))

    put('''## 写后融合与适用范围

本轮使用 post4。1,025 个入选单元之外，保留 16 个初次 JDrive RW 利用率采集，原观察器无法将写后同步命中的别名对应到原生键。因此只替换该项四个模式的利用率观测，不替换任何速度测量。协议分类离线按规范化 SQL 复核，将类型映射查询归入控制类。符合准入条件的写后读取可由前台在写事务内同步融合，计入前台协议时间和交换次数。该路径不启动新的后台任务，后台预取利用率不能代表同步融合的收益。保留以往数据库镜像与业务输入，所有本轮计时重新采集。协议时间反映所测运行时、数据库与网络的共同表现，不能单独归因于编译器。''')
    (dest/'REPORT-zh.md').write_text('\n'.join(out)+'\n')
if __name__=='__main__':report(H/'results-s4',H/'charts-v1',Path(sys.argv[1]))
