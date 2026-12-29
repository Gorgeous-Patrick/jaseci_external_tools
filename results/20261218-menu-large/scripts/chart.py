"""Standalone diagnostic chart. Does not change any paper rendering assets."""
import csv,sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Patch
font=FontProperties(fname='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
plt.rcParams.update({'pdf.fonttype':3,'axes.spines.top':False,'axes.spines.right':False,
                     'axes.spines.left':False,'axes.spines.bottom':False,'font.size':10})
out=Path(sys.argv[1])
def data(name):
    with (out/(name+'.csv')).open() as f:return list(csv.DictReader(f))
def num(row,k):return float(row[k])
def pick(rows,app,m):
    x,=[x for x in rows if x['app']==app and x.get('mode','adaptive')==m]
    return x
modes=['sequelize_original','reformulator','off','base','adaptive','adaptive-one']
palette=['#686494','#958abf','#6c7d91','#8eb9d4','#087966','#c66825']
label=['Sequelize','Reformulator','Jac Off','Base','Adaptive','Constant-one']
apps=['typo3_menu','contao_navigation']
fig=plt.figure(figsize=(14,8.6),facecolor='white')
fig.subplots_adjust(left=.11,right=.95,top=.81,bottom=.145,wspace=.5,hspace=.60)
def text(x,y,st,fsize=12,color='#152e45'):
    fig.text(x,y,st,fontproperties=font,fontsize=fsize,color=color,va='top')
text(.045,.973,'VisitWeave   /   固定单站请求，扩大站点总数',21)
text(.045,.919,'每库约 6.50 GB    •    每个工作流 5 个 HTTP    •    每组 3 个独立进程，每进程 8 个评估工作流    •    时间单位为 ms，横线为进程均值范围',12)
def axis(i,title):
    ax=fig.add_subplot(2,3,i)
    ax.set_title(title,fontproperties=font,fontsize=13,loc='left',pad=13,color='#153248')
    ax.set_axisbelow(True);ax.grid(axis='x',color='#e4eaf0',linewidth=.7)
    ax.tick_params(axis='both',length=0,labelsize=9,colors='#395266')
    return ax
def times(i,app,metric):
    e=metric=='http_ms';a=apps.index(app)
    title=['TYPO3','Contao'][a]+('   /   完整工作流' if e else '   /   客户端协议时间' if metric=='all_protocol_union_ms' else '   /   数据库累计处理时间')
    ax=axis(i,title)
    rows=data('e2e' if e else 'db')
    indices=list(range(2 if e else 0,6))
    peak=max(num(pick(rows,app,modes[k]),metric+'_max')for k in indices)
    for n,k in enumerate(indices):
        r=pick(rows,app,modes[k]);v=num(r,metric)
        lo=num(r,metric+'_min');hi=num(r,metric+'_max')
        ax.barh(n,v,.54,color=palette[k])
        ax.plot([lo,hi],[n,n],marker='|',color='#0e2434',linewidth=1,markersize=6)
        ax.text(hi+peak*.034,n,f'{v:.1f}',va='center',fontsize=9)
    ax.set_yticks(range(len(indices)),[label[k]for k in indices])
    ax.invert_yaxis();ax.set_xlim(0,peak*1.28)
for a,app in enumerate(apps):
    for b,k in enumerate(['http_ms','all_protocol_union_ms','server_processing_sum_ms']):times(3*a+b+1,app,k)
text(.045,.081,'左列独立采集端到端时间。中列按请求计算协议区间并集，右列累计 PostgreSQL 处理时间。三个指标有重叠，不能相加。',11)
text(.045,.048,'两份 Reformulator 生成版均未改写查询。Contao 为部门权限合成情景。Base、Adaptive 和 Constant-one 均启用等待点。',11)
for ext in ['png','pdf']:fig.savefig(out/('timing.'+ext),dpi=145)
plt.close(fig)
fig=plt.figure(figsize=(14,8.6),facecolor='white')
fig.subplots_adjust(left=.11,right=.96,top=.79,bottom=.15,wspace=.52,hspace=.62)
text(.045,.973,'条件展开   /   少做交换与少取数据是两件事',21)
text(.045,.918,'左列为每工作流客户端协议交换，中列为节点数据，右列为同一批有效激活的访问次数预测均方误差。误差越低越好。',12)
colors=['#337b9d','#87bfd6','#4d5985','#c9cfd6','#087966','#cc8646']
legend=['查 ID','加载节点','关系与属性同取','控制及其他','预取并使用','预取未使用']
fig.legend([Patch(color=c)for c in colors],legend,prop=font,ncol=6,loc='upper left',bbox_to_anchor=(.04,.89),frameon=False)
for i,app in enumerate(apps):
    title=['TYPO3','Contao'][i]
    ax=axis(i*3+1,title+'   /   协议交换')
    for k,m in enumerate(modes):
        row=pick(data('db'),app,m);left=0
        for c,f in enumerate(['id','payload','combined','control']):
            v=num(row,'fig7_'+f)
            ax.barh(k,v,.56,left=left,color=colors[c]);left+=v
        ax.text(left+10,k,f'{left:g}',va='center',fontsize=9)
    ax.set_xlim(0,600);ax.set_yticks(range(6),label);ax.invert_yaxis()
    ax=axis(i*3+2,title+'   /   预取节点数')
    for k,m in enumerate(modes[-2:]):
        row=pick([r for r in data('util')if r['unit']=='payload'],app,m)
        u=num(row,'U');w=num(row,'P_minus_U')
        ax.barh(k,u,.46,color=colors[4]);ax.barh(k,w,.46,left=u,color=colors[5])
        for pos,v in [(u*.5,u),(u+w*.5,w)]:
            ax.text(pos,k,f'{v:.0f}',va='center',ha='center',color='white',fontsize=8)
    ax.set_yticks(range(2),label[-2:]);ax.set_xlim(0,3170);ax.invert_yaxis()
    ax=axis(i*3+3,title+'   /   预测误差 MSE')
    row=pick(data('prediction'),app,'adaptive')
    for k,f in enumerate(['count_mse','constant1_mse']):
        v=num(row,f);ax.barh(k,v,.46,color=palette[k+4])
        ax.text(v+.025,k,f'{v:.3f}',va='center',fontsize=10)
    ax.set_yticks(range(2),label[-2:]);ax.set_xlim(0,1);ax.invert_yaxis()
text(.045,.084,'预取数据按每个请求内的不同身份计数，再对五个请求求和。中列标签为取整后的工作流均值，Off 和 Base 均无预取。',11)
text(.045,.049,'左列与中列来自不同诊断进程。右列在 Adaptive 的同一激活记录上比较两种预测，每进程有 40 条先于预测的根激活未评分。',11)
for ext in ['png','pdf']:fig.savefig(out/('mechanism.'+ext),dpi=145)
