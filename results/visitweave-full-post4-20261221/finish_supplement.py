"""Build a protocol-first sensitivity report from this round's verified aggregates."""
import json, csv, sys, hashlib, math
from pathlib import Path
from statistics import mean, median
Z=Path(__file__).resolve().parent
H=Z.parents[1]/'project-notes/measurements'/Z.name

sys.path.insert(0,str(Z/'style'))
import plot_large_db_time
from plot_large_db_sensitivity import APPS, PANELS, LAYER, METRIC, JAC, draw

def load(p):
    with p.open() as f:return list(csv.DictReader(f))
def csvout(p,rows):
    with p.open('x',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)

def main(src,dest):
    done=json.loads((src/'complete.json').read_text())
    assert done['passed'] and (done['main'],done['pilots'],done['reused'])==(360,45,45)
    for f,h in done['files'].items():assert hashlib.sha256((src/f).read_bytes()).hexdigest()==h
    dest.mkdir()
    p=load(src/'process.csv')
    agg=load(src/'aggregate.csv')
    probes=load(src/'probes.csv')
    assert len(p)==405 and len(agg)==135 and len(probes)==135
    assert len({r['archive_sha256'] for r in p})==405
    assert {r['archive_sha256'] for r in probes}=={r['archive_sha256'] for r in p if r['dimension']=='rtt'}
    db=[r for r in p if r['layer']==LAYER]
    assert len(db)==405 and sum(int(r['reused']) for r in db)==45
    def k(r):return r['app'], r['dimension'],int(r['point']),r['arm']
    rows=[];lookup={}
    for r in agg:
        if r['layer']!=LAYER:continue
        g=sorted((t for t in db if k(t)==k(r)),key=lambda t:t['repeat'])
        assert len(g)==len(set(t['business_pid'] for t in g))==3
        x=float(r['actual_bytes'])/1e9 if r['dimension']=='database_total' else int(r['point'])
        pts=[float(t['protocol_union_ms']) for t in g]
        assert math.isclose(mean(pts),float(r['protocol_union_ms']),rel_tol=1e-10)
        lookup[k(r)]=mean(pts)
        rows.append(dict(app=r['app'],dimension=r['dimension'],point=r['point'],actual_x=x,arm=r['arm'],layer=LAYER,metric=METRIC,
                         mean=mean(pts),min=min(pts),max=max(pts),process_points=json.dumps(pts),
                         server_ms=r['server_ms'],exchanges=r['exchanges'],reused=r['reused']))
    assert len(lookup)==135
    csvout(dest/'protocol.csv',rows)
    draw(rows,dest/'sensitivity')
    ratios=[];headers=['应用','条件','Off','Adaptive','固定 1','Sequelize','Reformulator','Off / Adaptive','固定 1 / Adaptive']
    text=['# VisitWeave 补充实验 · Client Protocol Time','',
        '三项均以客户端协议区间并集为主指标，单位 ms/完整工作流。每点为三个新进程均值，各在本条件下冷启动一次、预热两次、评价三次。误差线为进程均值范围。不能把与其重叠的等待、HTTP 或数据库处理时间再相加。', '',
        '9 个先导点共 45 个单元不参与评价。27 个正式点包含 360 个新测和 45 个同轮复用单元。每点五个模式，不再单独采集 E2E。三个总库中点从本轮主实验的八次评价中取最先三次，均先核对原始八次计时总和。配置以实际 cells、counts 和计时层为准，历史模板 layers 字段保留旧组别说明。组件规模是候选规模，条件分支和提前返回可能使实际读取量更小。', '',
        '[三项合图](sensitivity.pdf) · [五组及进程范围](protocol.csv) · [比值](ratios.csv) · [原始进程表](../supp-fold-1/process.csv) · [同路径探测](../supp-fold-1/probes.csv)','']
    for dim,title in zip([p[0] for p in PANELS],['数据库总量（目标 GB）','选中组件大小','附加 RTT（ms）']):
        text+=['## '+title,'','| '+' | '.join(headers)+' |','|---|'+'---:|'*(len(headers)-1)]
        for app in APPS:
            pts=sorted({n for a,d,n,m in lookup if a==app and d==dim})
            assert len(pts)==3
            for n in pts:
                vals=[lookup[app,dim,n,m] for m in JAC+['sequelize_original','reformulator']]
                off,learned,one,js,ref=vals
                ratios.append(dict(app=app,dimension=dim,point=n,off_over_adaptive=off/learned,
                    one_over_adaptive=one/learned,original_over_reformulator=js/ref,reformulator_over_adaptive=ref/learned))
                text.append('| '+' | '.join([APPS[app],str(n/1e9 if dim=='database_total' else n),*[f'{v:.2f}' for v in vals+[off/learned,one/learned]]])+' |')
        text.append('')
    csvout(dest/'ratios.csv',ratios)
    text+=['比值大于 1 表示分母的时间均值较低。接近 1 的比值不足以证明稳定差异。RTT 曲线显示延迟敏感性，不能据此精确分解串行交换减少所贡献的百分比。','',
           '## 数据库路径检查','']
    for n in [0,1,3]:
        v=[r for r in probes if int(r['point'])==n]
        assert len(v)==45 and all(int(r['foreground'])>0 for r in v)
        b,a=[median(float(r[c]) for r in v) for c in ['before_ms','after_ms']]
        text.append(f"- 附加 {n} ms 的 45 个单元，数据库同路径探测前后中位数为 {b:.3f} 和 {a:.3f} ms，{sum(int(r['background'])>0 for r in v)} 个单元记录后台交换。")
    text+=['',f"有 {sum(float(r['missing_durations'])>0 for r in db)} 个数据库计时单元缺少部分服务端时长。缺失项保留为空。"]
    text.extend(["","## 读图说明","",
        "固定请求规模时，三个应用从 5.25 到 9.5 GB 的变化远小于增加请求分量带来的变化。仅适用于当前重复数据与预热口径。请求规模横坐标为生成器参数，不能当作实际访问对象数。",
        "OpenFGA 的 255 档中，Adaptive 和固定 1 每工作流分别为 457 与 56 次交换。1023 档两者均为 1,609 次，时间范围有重叠。规模变化不能简单外推为固定策略排名。",
        "OpenFGA 的 RTT 扫描中，Adaptive 和固定 1 分别有 453 与 52 次前台交换，后台均为 4 次。附加 0 到 3 ms 后，协议时间差从约 384 增至 1,666 ms。这与更多前台往返的延迟敏感性一致，不单独证明哪条预测导致额外访问。",
        "RTT 的 0 ms 表示经过相同注入器且不加延迟，不能和直连主实验中点混用。所有数值按同一完整业务工作流汇总，JDrive、OpenMRS、OpenFGA 分别包含 1、3、4 个业务请求。"])
    (dest/'REPORT-zh.md').write_text('\n'.join(text)+'\n')
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
