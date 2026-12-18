"""Plot the two separately timed arms, with process ranges."""
from pathlib import Path
import os,json,sys
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
d=Path(sys.argv[1])
summary=json.load((d/'fold.json').open())
assert summary['verified']
data={(r['app'],r['mode']):r for r in summary['results']}
labels={'contao_navigation':'Contao','typo3_menu':'TYPO3','woocommerce_variations':'WooCommerce*','odoo_stock_routes':'Odoo Stock'}
modes=['off','base','adaptive','adaptive-one']
names=['Off','Base','Adaptive','Constant 1']
colors=['#536379','#197570','#335DB1','#A15917']
fig,axes=plt.subplots(4,3,figsize=(11.5,8.0))
fig.subplots_adjust(left=.126,right=.98,top=.83,bottom=.14,hspace=.45,wspace=.21)
fig.text(.035,.95,'VisitWeave    /    Four candidate workloads',weight='bold',fontsize=18,color='#132F46')
fig.text(.035,.905,'Milliseconds per workflow     •     mean of three process means     •     black lines show the process range',fontsize=10,color='#475A68')
for col,(key,title) in enumerate([('e2e','End-to-end HTTP'),('server','PostgreSQL processing sum'),('protocol','Client protocol interval union')]):
    for i,app in enumerate(labels):
        ax=axes[i,col]
        if i==0:ax.set_title(title,pad=11,fontsize=11,weight='bold')
        vals=[data[app,m][key+'_ms'] for m in modes]
        vs=[json.loads(data[app,m][key+'_vector']) for m in modes]
        valid=[v for seq in vs for v in seq if v is not None]
        high=max(valid,default=1)
        for y,(v,seq) in enumerate(zip(vals,vs)):
            if v is None:
                ax.text(0,y,'NA',va='center')
                continue
            ax.barh(y,v,height=.55,color=colors[y],zorder=2)
            ax.errorbar(v,y,xerr=[[v-min(seq)],[max(seq)-v]],fmt='none',ecolor='#15202b',capsize=2,lw=1.3,zorder=3)
            ax.text(max(seq)+.035*high,y,f'{v:.1f}',va='center',fontsize=8.8,color='#102939')
        ax.set_xlim(0,high*1.35);ax.set_ylim(3.55,-.60)
        ax.spines[:].set_visible(False);ax.set_yticks(range(4),names if col==0 else ['']*4,fontsize=8)
        ax.xaxis.grid(lw=.45,color='#d4dce3')
        ax.tick_params(length=0,labelsize=8,pad=4)
        if col==0:ax.set_ylabel(labels[app],fontweight='bold',labelpad=6,fontsize=9)
fig.text(.035,.061,'* WooCommerce returned correct results with failed image prefetch jobs. Those costs are included.',fontsize=9,color='#693C18')
fig.text(.035,.03,'Moderate fixtures on clarity1  •  Separate runs for HTTP and DB diagnostics  •  Independent x scales  •  No cross-block prediction fired',fontsize=8.7,color='#475A68')
assert all(not r['regions_e2e'] and not r['binding_events_e2e'] for r in data.values())
for s in ('png','pdf'):
    target=d/('latency.'+s)
    assert not target.exists()
    fig.savefig(target,dpi=180)
