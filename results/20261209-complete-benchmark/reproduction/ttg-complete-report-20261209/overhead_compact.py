"""Compact stopped fixed-skip plot; never call HTTP deltas pure CPU."""
import hashlib,json,sys
from pathlib import Path

def main(source,output):
 source=Path(source);output=Path(output);output.mkdir(parents=True,exist_ok=False)
 d=json.loads(source.read_text());rows=d['cases'];assert len(rows)==3
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 from matplotlib.font_manager import FontProperties,fontManager
 font='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc';fontManager.addfont(font)
 plt.rcParams.update({'font.family':FontProperties(fname=font).get_name(),'axes.unicode_minus':False,'pdf.fonttype':42})
 fig,(a,b)=plt.subplots(1,2,figsize=(10,4.4));x=list(range(3));labels=['OpenMRS','Keycloak','OpenFGA'];width=.23
 for offset,key,name,color in [(-1,'off_ms','Off','#929CA4'),(0,'stub_ms','固定跳过：Stub','#DCA451'),(1,'shadow_ms','固定跳过：Shadow','#3179AA')]:
  bars=a.bar([v+offset*width for v in x],[r[key]/r['off_ms'] for r in rows],width,label=name,color=color)
  a.bar_label(bars,fmt='%.2f',fontsize=8,padding=3)
 a.axhline(1,color='black',lw=.6,ls='--');a.set_xticks(x,labels);a.set_ylabel('HTTP均值 / Off均值');a.set_title('相同业务，无后台预取任务');a.legend(fontsize=8)
 a.set_ylim(0,max(r[k]/r['off_ms'] for r in rows for k in ('off_ms','stub_ms','shadow_ms'))*1.6)
 for i,r in enumerate(rows):
  pts=[p['delta_ms'] for p in d['pairs'] if p['case']==r['case'] and p['contrast']=='shadow-stub']
  assert len(pts)==3
  b.scatter([i-.07,i,i+.07],pts,color='#3179AA',s=25)
  b.plot([i-.18,i+.18],[r['shadow_minus_stub_ms']]*2,color='black',lw=2)
  if not r['shadow_stub_all_foreground_matched']:b.annotate('前台指纹不匹配',(i,max(pts)),fontsize=8,color='red',ha='center')
 b.axhline(0,color='gray',ls='--',lw=.8);b.set_xticks(x,labels);b.set_ylabel('Shadow − Stub（ms / 完整工作流）');b.set_title('真实模型计算与状态维护的条件增量')
 for ax in (a,b):ax.spines[['top','right']].set_visible(False)
 fig.suptitle('模型开销专项：固定skip，三个进程重复',fontsize=14)
 fig.text(.035,.025,'每进程3个evaluation工作流，再等权平均3进程；点为逐重复差值，横线为均值。\n仅在相同动作和前台SQL/协议指纹匹配时解释Shadow−Stub；不是纯CPU或完整Adaptive策略开销。\n短历史、固定输入、同case数据库；响应后drain另记，完整业务/状态校验保留。',fontsize=8)
 fig.tight_layout(rect=(0,.17,1,.94));fig.savefig(output/'fixed-skip-overhead-zh.pdf');fig.savefig(output/'fixed-skip-overhead-zh.png',dpi=160);plt.close(fig)
 def ref(p):return dict(path=str(p.resolve()),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
 (output/'manifest.json').write_text(json.dumps(dict(source=ref(Path(__file__)),input=ref(source),files=[ref(p) for p in sorted(output.iterdir())]),indent=2))
 print(json.dumps(dict(passed=True,output=str(output))))
if __name__=='__main__':main(*sys.argv[1:])
