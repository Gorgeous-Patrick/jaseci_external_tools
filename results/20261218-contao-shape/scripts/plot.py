"""A diagnostic chart, independent of the paper's plotting scripts."""
import csv,sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.ticker import FuncFormatter, MaxNLocator
from matplotlib.lines import Line2D

def draw(out):
    rows={r['app']:r for r in csv.DictReader((out/'comparison.csv').open())}
    labels=['2 层 · 31 页','3 层 · 156 页','4 层 · 781 页','开放 · 781 页','部门权限 · 781 页']
    order=['small','moderate','larger','open','departments']
    y=[4.5,3.5,2.5,1,0]
    font=FontProperties(fname='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
    bold=FontProperties(fname='/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc')
    plt.rcParams.update({'pdf.fonttype':42,'axes.unicode_minus':False})
    ink='#102c43';muted='#486377';teal='#047669';rust='#b44922'
    fig,axes=plt.subplots(1,2,figsize=(11.8,5.45))
    fig.subplots_adjust(left=.17,right=.96,bottom=.19,top=.74,wspace=.28)
    def line(x,v,txt,size=10,heavy=False,color=ink):
        fig.text(x,v,txt,fontproperties=bold if heavy else font,fontsize=size,color=color)
    line(.025,.91,'Contao   /   Adaptive 相对 Constant-one 的变化',18,True)
    line(.025,.846,'每轮 5 个 HTTP 请求   ·   每组 3 个独立进程   ·   正数表示 Adaptive 节省，负数表示增加',11,color=muted)
    for panel,ax in enumerate(axes):
        ax.set_ylim(-.62,5.12)
        ax.set_yticks(y,labels if not panel else ['']*5,fontproperties=font,fontsize=11)
        ax.set_title(['工作流耗时减少比例','后台发布的对象减少比例'][panel],fontproperties=bold,fontsize=13,loc='left',color=ink,pad=12)
        ax.tick_params(axis='both',length=0,pad=6,colors=muted)
        ax.axhline(1.75,color='#bccbd5',lw=1,ls='--')
        ax.set_axisbelow(True)
        ax.grid(axis='x',color='#dce4e8',lw=.65)
        ax.axvline(0,color=ink,lw=1)
        for spine in ax.spines.values(): spine.set_visible(False)
        vals=[]
        for name,yy in zip(order,y):
            r=rows[name]
            v=100*(1-float(r['adaptive_payload'])/float(r['one_payload'])) if panel else float(r['reduction_pct'])
            if abs(v)<.05:v=0
            vals.append(v)
            color=teal if v>=0 else rust
            ax.barh(yy,v,height=.43,color=color,alpha=.87)
            if not panel:
                paired=[float(r['paired_pct_'+str(i)])for i in range(3)]
                vals.extend(paired)
                ax.scatter(paired,[yy+.085,yy,yy-.085],s=23,facecolor=ink,edgecolor='white',linewidth=.8,zorder=3)
            else:paired=[]
            txt=f'{v:+.1f}%' if v else '0%'
            edge=max([v]+paired) if v>=0 else min([v]+paired)
            ax.annotate(txt,(edge,yy),xytext=(7 if v>=0 else -7,0),textcoords='offset points',va='center',
                      ha='left' if v>=0 else 'right',color=color,fontsize=11,weight='bold')
        low=min(0,min(vals));hi=max(5,max(vals));span=hi-low
        ax.set_xlim(low-span*(.24 if low<0 else .06),hi+.27*span)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=6,steps=[1,2,2.5,5,10]))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v,p:f'{v:g}%'))
    line(.025,.053,'上三行沿用原始数据生成规则。下两行仅切换 24 页的权限标志。左图圆点为同轮进程配对结果，柱长按两组均值计算。',10,color=muted)
    for ext in ['png','pdf']:
        path=out/('contao.'+ext)
        assert not path.exists()
        fig.savefig(path,dpi=150)
if __name__=='__main__':draw(Path(sys.argv[1]))
