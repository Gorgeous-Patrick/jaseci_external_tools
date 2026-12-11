"""One compact chart, with same-cohort fixed-count reference and process weights."""
from collections import defaultdict
import csv, hashlib, json, statistics, sys
from pathlib import Path

def main(source,output):
 source=Path(source);output=Path(output);output.mkdir(exist_ok=False,parents=True)
 data=json.loads(source.read_text());groups=defaultdict(list)
 for r in data['observations']:
  if r['phase']=='evaluation' and r['prediction'] is not None and r['actual'] is not None:
   groups[r['app'],r['process_id']].append(r)
 process=[]
 for (app,pid),rs in sorted(groups.items()):
  avg=lambda fn:statistics.mean(fn(r) for r in rs)
  process.append(dict(app=app,process=pid,n=len(rs),prediction=avg(lambda r:r['prediction']),actual=avg(lambda r:r['actual']),
   mae=avg(lambda r:abs(r['prediction']-r['actual'])),mse=avg(lambda r:(r['prediction']-r['actual'])**2),
   constant1_mse=avg(lambda r:(1-r['actual'])**2),constant0_mse=avg(lambda r:r['actual']**2)))
 table=[]
 order=['openmrs_concept_set','keycloak_attribute_inheritance','openfga_check']
 for app in order:
  ps=[r for r in process if r['app']==app];allrows=[r for r in data['observations'] if r['app']==app and r['phase']=='evaluation']
  assert len(ps)==3
  table.append(dict(app=app,processes=3,valid=sum(p['n'] for p in ps),missing=len(allrows)-sum(p['n'] for p in ps),
   **{k:statistics.mean(p[k] for p in ps) for k in ('prediction','actual','mae','mse','constant1_mse','constant0_mse')}))
 for name,rows in [('count-prediction-summary.csv',table),('count-prediction-processes.csv',process)]:
  with (output/name).open('w') as f:
   w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 from matplotlib.font_manager import FontProperties,fontManager
 font='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc';fontManager.addfont(font)
 plt.rcParams.update({'font.family':FontProperties(fname=font).get_name(),'axes.unicode_minus':False,'pdf.fonttype':42})
 fig,axs=plt.subplots(1,2,figsize=(9.3,4.1));x=list(range(3));labels=['OpenMRS','Keycloak','OpenFGA'];width=.34
 for ax,left,right,names in [(axs[0],'prediction','actual',('预测均值','实际均值')),(axs[1],'mse','constant1_mse',('模型 MSE','恒定预测 1 的 MSE'))]:
  a=ax.bar([v-width/2 for v in x],[r[left] for r in table],width,label=names[0],color='#2675AD')
  b=ax.bar([v+width/2 for v in x],[r[right] for r in table],width,label=names[1],color='#E09C42')
  ax.bar_label(a,fmt='%.4f',fontsize=8,padding=3);ax.bar_label(b,fmt='%.4f',fontsize=8,padding=3)
  ax.set_xticks(x,labels);ax.legend(fontsize=8,loc='upper right');ax.spines[['top','right']].set_visible(False)
 axs[0].set_ylim(0,1.22);axs[0].set_ylabel('每次原生源激活的次数');axs[0].set_title('平均预测与实际接近')
 axs[1].set_ylim(0,max(r['constant1_mse'] for r in table)*1.4);axs[1].set_ylabel('次数平方');axs[1].set_title('逐次误差仍需与简单基线比较')
 fig.suptitle('SQLRegion 次数预测：固定输入、已配对评估样本',fontsize=13)
 fig.text(.03,.035,'每应用 3 个独立进程；先计算进程均值，再等权平均。恒定 1 仅是预测基线，不是执行策略。\n只评分原生激活前已产生的预测；缺失保留。此图不测完整 SQL 前沿累计期望，也不测模型开销。',fontsize=8)
 fig.tight_layout(rect=(0,.14,1,.94));fig.savefig(output/'prediction-compact-zh.pdf');fig.savefig(output/'prediction-compact-zh.png',dpi=160);plt.close(fig)
 (output/'summary.json').write_text(json.dumps(dict(rows=table,processes=process),indent=2))
 def ref(p):return dict(path=str(p.resolve()),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
 (output/'manifest.json').write_text(json.dumps(dict(source=ref(Path(__file__)),input=ref(source),files=[ref(p) for p in sorted(output.iterdir())]),indent=2))
 print(json.dumps(table))
if __name__=='__main__':main(*sys.argv[1:])
