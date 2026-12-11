"""Two compact full-suite figures and a Chinese evidence-backed report."""
import csv,hashlib,importlib.util,json,shutil,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def ref(p):return dict(path=str(p),sha256=hashlib.sha256(Path(p).read_bytes()).hexdigest())
def main(performance,counts,output):
 p=json.loads(Path(performance).read_text());c=json.loads(Path(counts).read_text());out=Path(output);out.mkdir(parents=True,exist_ok=False)
 assert len(p['rows'])==len(c['rows'])==16
 by={r['case_id']:r for r in c['rows']};assert set(by)=={r['case'] for r in p['rows']}
 spec=importlib.util.spec_from_file_location('old_renderer',ROOT/'reproduction/ttg-complete-report-20261207/render.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 rows=[];cases=[];countrows=[]
 for r in p['rows']:
  case=r['case'];label=case.removeprefix('deep/').replace('/larger','').replace('_',' ').replace('conditional business/','')
  cases.append(dict(case_id=case,label=label,category='suitable'))
  off=r['modes']['off']['mean_ms']
  for mode,v in r['modes'].items():rows.append(dict(case_id=case,mode=mode,mean_ms=v['mean_ms'],ratio_to_off=v['mean_ms']/off,n_processes=3,process_means_ms=json.dumps(v['process_means_ms'])))
  x=by[case]
  countrows.append(dict(case_id=case,complete=True,native_accesses=x['native_accesses'],intra_groups=x['intra_groups'],intra_native_remaining=x['intra_uncovered_accesses'] if x['intra_unknown_accesses']==0 else None,inter_groups=x['dynamic_sqlblocks'],inter_native_remaining=x['dynamic_uncovered_accesses'] if x['dynamic_unknown_accesses']==0 else None,evidence=x))
 mod.draw_http(rows,cases,out,plt)
 count_export=out/'count-export.json';count_export.write_text(json.dumps(dict(rows=countrows),indent=2))
 mod.draw_counts(dict(count_export=ref(count_export)),cases,out,plt)
 shutil.copy2(Path(performance).parent/'performance.csv',out/'performance.csv')
 shutil.copy2(Path(counts).parent/'dynamic-counts.csv',out/'dynamic-counts.csv')
 shutil.copy2(performance,out/'performance-summary.json');shutil.copy2(counts,out/'count-summary.json')
 lines=['# 完整实验中文报告：性能、动态融合数量与模型诊断','',
 '主性能16个case、144个进程单元已完成；数据库在clarity1，本机运行Jac。模式为Off、TTG Base、TTG Adaptive。每模式3个新进程，各运行1 cold、2 warmup、3 evaluation完整工作流。主值先平均每进程3个evaluation工作流HTTP总时长，再对3进程等权平均。图中点是进程均值，不是置信区间。','',
 '本轮保留兼容的历史完成数据，未为同一配置重复取更好结果。Deep10、ERPNext、OpenFGA沿用已完成阶段；JDrive、DayTrader、OpenMRS、Keycloak使用新36单元。源码、fixture、编译产物与原始摘要兼容性审计另存；不声称所有数据在同一天或完全相同编译器源码下重新运行。','',
 '## 图1：HTTP端到端性能','', '[PDF](http-e2e.pdf) · [PNG](http-e2e.png) · [CSV](performance.csv)','',
 '| 应用 | Off ms | Base ms | Adaptive ms | Base相对Off | Adaptive相对Off |','|---|---:|---:|---:|---:|---:|']
 for r in p['rows']:
  lines.append('| '+r['case']+' | '+' | '.join(f"{r['modes'][m]['mean_ms']:.2f}" for m in ('off','base','adaptive'))+f" | {r['base_vs_off_pct']:+.2f}% | {r['adaptive_vs_off_pct']:+.2f}% |")
 lines+=['','负百分比表示更快。Base的Keycloak退化必须保留，不能以Adaptive结果替代：Base约4.59倍Off，Adaptive约快54.79%。新Keycloak机制证据显示大量逐origin小任务没有减少前台SQL；详细分操作表及可实施修复方案见下面链接。OpenMRS Base也有退化，不能未经独立诊断就把所有原因等同。','',
 '## 图2：动态Access、严格过程内组、动态SQLBlock','', '[PDF](access-groups.pdf) · [PNG](access-groups.png) · [CSV](dynamic-counts.csv)','',
 '每行是一份完整诊断工作流，数量是实际动态执行，不能读成静态模板数、SQL条数或RTT。严格过程内基线仅合并同一次调用中连续、经成员证明兼容的读取，不跨函数/ability/visit/递归调用。斜线是未合并的单例读取，数值以“证明组 + 单例”显示；缺少证据保持未知，不能当成零。它是保守分组基线，不代表已经运行了另一个过程内SQL实现。','',
 '12个历史计数经当前业务字节、fixture、输入fingerprint及完整catalog相同核验后复用；OpenMRS/Keycloak因catalog变化重新捕获；ERPNext/OpenFGA沿用对应已完成计数。Base作为主计数图来源，Adaptive/Off结果与实际提交SQLRegion/job另存count-summary.json。SQLRegion覆盖多个动态SQLBlock时，不能把它们改成一个SQLBlock。','',
 '## 模型是否准确、是否开销太大','',
 '预测诊断为OpenMRS、Keycloak、OpenFGA各3个Adaptive进程，固定1 cold、16 warmup、8 evaluation。只评价真实预测产生后才发生的原生源激活，缺失和冷启动单独记录。有效cohort的次数MSE分别约0.005195、0.020339、0.080282；同cohort恒定预测1分别约0.005222、0.021661、0.100471。OpenFGA相对该简单参考改善更明显，另外两个改善较小。均值接近真实次数不等于模型在所有条件下准确；没有直接测量完整SQL前沿累计期望。','',
 '固定skip的27进程对照中，Shadow−Stub的平均HTTP增量为OpenMRS −21.55ms（−0.50%）、Keycloak +46.83ms（+1.26%）、OpenFGA +37.25ms（+0.60%）；三个重复差值有正有负。所有前台指纹匹配且后台任务/SQL为零。该结果不支持把Keycloak Base数倍退化简单归因于模型计算；但它只是在固定skip、短历史下的条件增量，绝不是完整Adaptive的纯CPU开销。','',
 '## 证据、边界和具体下一步','',
 '1. 保留所有进程值、冷/预热数据、慢结果和失败尝试；n=3只支持描述性比较。固定构造fixture不是生产分布，也不是3份独立数据集。','2. HTTP包含共同观测成本；响应后drain另记。PostgreSQL重启不等于清空操作系统页缓存。SENT/Ready不是RTT。','3. 当前测量版本没有为掩盖退化修改Base或加等待。建议仅对编译器证明整个Base有效范围只有一个立即读取、没有其它确定后续成员的情况，在昂贵任务准备前跳过后台提交；保留SQLBlock和原生读取。不能按第一个Access提前量否决大block，也不能按应用名硬编码。','4. 可证明的属性空集条件可考虑NOT EXISTS确定性融合；需要权限、过滤、父键、顺序与异常语义证明。以上修复尚未实装或测得收益。','',
 '[Keycloak新实测与原因](../ttg-keycloak-base-diagnosis-20261209/REPORT-new-measurement-zh.md) · [完整方法](../ttg-keycloak-base-diagnosis-20261209/METHODS-zh.md) · [预测图与报告](../ttg-keycloak-base-diagnosis-20261209/prediction-v1/REPORT-zh.md) · [固定动作开销图与报告](../ttg-keycloak-base-diagnosis-20261209/overhead-v1/REPORT-zh.md)']
 (out/'REPORT-zh.md').write_text('\n'.join(lines)+'\n')
 (out/'manifest.json').write_text(json.dumps(dict(source=ref(__file__),inputs=[ref(performance),ref(counts)],files=[ref(x) for x in sorted(out.iterdir())]),indent=2))
 print(json.dumps(dict(passed=True,cases=16,output=str(out))))
if __name__=='__main__':main(*sys.argv[1:])
