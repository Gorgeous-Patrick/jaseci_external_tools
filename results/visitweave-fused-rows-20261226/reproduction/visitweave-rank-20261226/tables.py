"""Render short-test results. Smaller times rank first. Share unchanged modes explicitly."""
from rankings import rows,H,APPS,MODES
from collections import defaultdict
import statistics
points=rows(H/'results.csv')
seq=rows(H/'orders.csv')
wf=defaultdict(list)
for v in rows(H/'workflows.csv'):wf[v['process']].append(v)
assert len(points)==44 and len(seq)==14
def name(x):
    for orig,short in [('Adaptive','A'),('Base','B'),('Off','O'),('One','1')]:
        x=x.replace(orig,short)
    return x.replace(' < ',' → ')
def rank():
    print('## 模式排序')
    print()
    print('从快到慢。O 为 Jac Off，B 为 Base，A 为 Adaptive，1 为 Assume One。每项按未舍入的均值排序。')
    print()
    print('|应用|协议时间原版|协议时间新版|E2E 原版|E2E 新版|')
    print('|---|---|---|---|---|')
    for app in APPS.values():
        a,b=[x for x in seq if x['app']==app]
        t=[]
        for v in [a,b]:
            t+=[name(v['old']),('**'+name(v['new'])+'**') if v['changed']=='True' else name(v['new'])]
        print('|'+app+'|'+'|'.join(t)+'|')
    print()
    print('## 逐模式数值')
    print()
    print('每格按原版 → 新版列出 ms/workflow。单值为共用对照。交换数为每个评估 workflow 的均值。')
    print()
    print('|应用|模式|协议时间|E2E|交换数|新版使用新投影的查询数|')
    print('|---|---|---:|---:|---:|---:|')
    for app in APPS.values():
        for mode in MODES.values():
            ps=[x for x in points if x['app']==app and x['mode']==mode]
            assert len(ps)==1 and ps[0]['implementation']=='shared' or [p['implementation'] for p in ps]==['stock','fast']
            def item(k):
                return ' → '.join(f'{float(p[k]):.2f}' for p in ps)
            assert len(set(p['exchanges'] for p in ps))==1
            print('|'+app+'|'+mode+'|'+item('cpt')+'|'+item('e2e')+'|'+ps[-1]['exchanges']+'|'+ps[-1]['new_sql_per_workflow']+'|')
    print()
    print('## 发生反转的成对比较')
    print()
    print('差值为左侧模式减右侧模式，单位 ms。负数表示前者更快。“左侧胜出”仅描述 8 个相同序号的评估 workflow，不把它们当成独立进程。')
    print()
    print('|应用|指标|左侧 − 右侧|原均值差|新均值差|原左侧胜出|新左侧胜出|')
    print('|---|---|---|---:|---:|---:|---:|')
    for v in rows(H/'crossings.csv'):
        def diff(version):
            def get(m):
                p,=[r for r in points if r['app']==v['app'] and r['mode']==v[m] and r['implementation'] in ('shared',version)]
                return [float(x[v['metric']]) for x in wf[p['process']]]
            return [a-b for a,b in zip(get('x'),get('y'),strict=True)]
        x,y=diff('stock'),diff('fast')
        assert len(x)==len(y)==8
        print(f"|{v['app']}|{v['metric'].upper()}|{v['x']} − {v['y']}|{statistics.mean(x):.2f}|{statistics.mean(y):+.2f}|{sum(a<0 for a in x)}/8|{sum(a<0 for a in y)}/8|")
if __name__=='__main__':rank()
