"""Three Chinese conclusion pages from frozen a457 derived tables only."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

EXPECTED = 'a457d3b00b6b03bf5562efcd8bc5c0048bc57b1cf85e8aa5f629353f59e06aab'
FONT = '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
NAVY, TEAL, ORANGE, GREY = '#18344d', '#16877e', '#d07b35', '#8996a1'


def ref(p):
    p = Path(p).resolve()
    return dict(path=str(p), sha256=hashlib.sha256(p.read_bytes()).hexdigest(), bytes=p.stat().st_size)


def save(p, v):
    p.write_text(json.dumps(v, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    return ref(p)


def finite(v):
    import math
    return type(v) in (int, float) and math.isfinite(v)


def export_csv(path, rows):
    columns = sorted({k for r in rows for k in r})
    with path.open('x', newline='') as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        for r in rows:
            w.writerow({k: json.dumps(v, ensure_ascii=False, allow_nan=False) if isinstance(v, (dict,list)) else v for k,v in r.items()})


def run(input_path, output):
    input_path, output = Path(input_path).resolve(), Path(output).resolve()
    assert ref(input_path)['sha256'] == EXPECTED
    v = json.loads(input_path.read_text())
    assert all(v[k] is True for k in ('accepted','frozen','quiet'))
    assert not output.exists() and output.is_relative_to('/dev/shm')
    output.mkdir(mode=0o700)
    tables = v['tables']
    csv_dir = output/'full-csv'; csv_dir.mkdir()
    for name, rows in tables.items(): export_csv(csv_dir/(name+'.csv'), rows)
    reasons = v['study']['decision_reason_rows']
    export_csv(csv_dir/'decision_reason_rows.csv', reasons)
    inventory = tables['inventory_rows']
    cases = [r['case_id'] for r in inventory if r['n_accepted_cells']==15]
    assert len(cases)==21
    deep = [c for c in cases if c.startswith('deep/')]; assert len(deep)==16
    refs = tables['probability_reference_rows']
    ev = lambda r: r.get('track')=='observational' and r.get('phase')=='evaluation'
    service = [r for r in refs if ev(r) and r['metric']=='service_if_submitted']
    necessity = [r for r in refs if ev(r) and r['metric']=='necessity']
    cal = [r for r in tables['calibration_rows'] if ev(r)]
    bins = [r for r in tables['reliability_bins'] if ev(r)]
    actions = [r for r in reasons if ev(r)]
    deep_counts = {}
    for c in deep:
        rr = [r for r in actions if r['case_id']==c]
        deep_counts[c] = {a:sum(r['n_decisions'] for r in rr if r['original_action']==a) for a in ('skip','explore','admit')}
    assert all(x['skip']==36 and x['explore']==36 for x in deep_counts.values())
    assert all(r['brier_p0']==0 for r in service if r['case_id'] in deep and r['n_label'])
    import os
    os.environ['MPLCONFIGDIR'] = str(output/'mpl-cache')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties
    from matplotlib.backends.backend_pdf import PdfPages
    fp = FontProperties(fname=FONT)
    plt.rcParams.update({'pdf.fonttype':42,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False})
    pages = []; source_pages=[]
    def txt(fig,x,y,s,size=15,color=NAVY):
        return fig.text(x,y,s,fontproperties=fp,fontsize=size,color=color,va='top')
    def page(title, claim, source):
        fig=plt.figure(figsize=(18,12),facecolor='white')
        txt(fig,.04,.975,title,25)
        txt(fig,.04,.928,claim,15)
        txt(fig,.04,.035,'部分研究：317/705单元，21完整配置；只读冻结派生表。C3范围仅描述，非95%CI；额外开销尚未测量。',12)
        pages.append(fig);source_pages.append(source)
        return fig
    def style(ax,xlabel=None,ylabel=None):
        for t in ax.get_xticklabels()+ax.get_yticklabels():t.set_fontproperties(fp);t.set_fontsize(9)
        if xlabel:ax.set_xlabel(xlabel,fontproperties=fp,fontsize=11)
        if ylabel:ax.set_ylabel(ylabel,fontproperties=fp,fontsize=11)
    def title(ax,s):ax.set_title(s,fontproperties=fp,fontsize=14,pad=10)
    short=lambda c:c.removeprefix('deep/')
    # 1: all16 Deep; observed bins are already process-macro, no reconstruction.
    fig=page('结论1：Deep低服务预测与持续探索同时存在',
        '16/16 Deep配置：每配置36个有效标签中及时服务正例0个，另36删失，N=3；原始决策36 skip＋36 explore。不能因此归因具体毫秒。',
        dict(reliability=[r for r in bins if r['case_id'] in deep and r['metric']=='service_if_submitted'],actions=[r for r in actions if r['case_id'] in deep]))
    ax=fig.add_axes([.08,.24,.37,.59]);title(ax,'服务概率：已有固定分箱的预测—观测')
    ax.plot([0,1],[0,1],ls='--',c=GREY,lw=1)
    colors=plt.get_cmap('tab20')
    for i,c in enumerate(deep):
        rr=[r for r in bins if r['case_id']==c and r['metric']=='service_if_submitted' and finite(r.get('mean_forecast')) and finite(r.get('observed_frequency'))]
        ax.scatter([r['mean_forecast'] for r in rr],[r['observed_frequency'] for r in rr],s=45,color=colors(i),label=str(i+1))
    ax.set_xlim(-.02,1.02);ax.set_ylim(-.04,1.02);style(ax,'分箱预测概率（逐进程等权）','实际服务频率（逐进程等权）')
    txt(fig,.07,.18,'同cohort常数0 Brier=0；常数0.5=0.25，常数1=1。\n模型Brier低不等于胜过零基线：15配置约0.001627，legal/moderate约0.003255。\n服务评分仅限已执行且标签有效的样本；跳过动作的潜在命中未知。',13)
    ax=fig.add_axes([.65,.19,.29,.64]);title(ax,'原始模型决策比例（不是实际作业比例）')
    y=list(range(16));left=[0.0]*16
    for a,color in [('skip',GREY),('explore',ORANGE),('admit',TEAL)]:
        vals=[deep_counts[c][a]/sum(deep_counts[c].values()) for c in deep]
        ax.barh(y,vals,left=left,label=a,color=color,height=.7);left=[l+x for l,x in zip(left,vals)]
    ax.set_yticks(y,[short(c) for c in deep]);ax.invert_yaxis();ax.set_xlim(0,1);style(ax,'各配置自身决策数归一化')
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles,labels,loc='center',bbox_to_anchor=(.79,.125),ncol=3,prop=fp)
    txt(fig,.51,.10,'原始reason：whole_block_unknown_or_nonpositive；\n探索reason：bounded_probe:whole_block_unknown_or_nonpositive。\n保留other_unclassified；不重命名为“已学习跳过”。',12)
    # 2: exact own-cohort Brier for all cases, and all64 Decay depths.
    fig=page('结论2：低服务概率不等于需求深度预测准确',
        'Decay原生首链需求：320个已评分标签，仅N=2；aggregate Brier≈0.31253，高于常数0.5的0.25。只代表选定可评分cohort。',
        dict(probability_reference_rows=[r for r in refs if ev(r)],necessity_bins=[r for r in bins if r['metric']=='necessity']))
    ax=fig.add_axes([.19,.13,.34,.70]);title(ax,'全部21配置：服务Brier，同cohort四个点')
    fields=[('model_brier','模型',NAVY,'o'),('brier_p0','p=0',TEAL,'x'),('brier_p05','p=0.5',ORANGE,'s'),('brier_p1','p=1',GREY,'^')]
    labels=[]
    for i,c in enumerate(cases):
        rr=[r for r in service if r['case_id']==c and r['n_label']]
        ns=sorted({r['n_processes'] for r in rr});labels.append(short(c)+'  N='+('/'.join(map(str,ns)) if ns else '0'))
        for j,r in enumerate(rr):
            yy=i+(j-(len(rr)-1)/2)*.13
            for field,label,color,marker in fields:
                if finite(r.get(field)):ax.scatter(r[field],yy,c=color,marker=marker,s=20,label=label if i==0 and j==0 else None)
        if not rr:ax.text(.02,i,'无有效标签',fontproperties=fp,fontsize=8,color=GREY)
    ax.set_yticks(range(21),labels);ax.invert_yaxis();ax.set_xlim(-.025,1.03);style(ax,'Brier（越低越好）；每点为已有case/group cohort')
    ax.legend(prop=fp,ncol=4,loc='lower center',bbox_to_anchor=(.5,-.12))
    txt(fig,.62,.22,'完整CSV逐行保留正例比例（p0 Brier）、\nn_label／n_censored及原始process_rows；\n不混合source分组或重算总体均值。',11)
    ax=fig.add_axes([.63,.49,.30,.34]);title(ax,'Decay：64深度的已评分需求Brier')
    nd=[r for r in necessity if r['case_id']=='decay64' and r['n_label']]
    def depth(r):
        g=r.get('group_key') or {};return g.get('depth')
    nd=sorted([r for r in nd if type(depth(r)) is int],key=depth)
    for field,label,color,marker in fields:
        ax.plot([depth(r) for r in nd],[r[field] for r in nd],label=label,c=color,marker=marker,markersize=2,lw=1)
    style(ax,'原生首链深度','同深度cohort Brier');ax.legend(prop=fp,ncol=2,fontsize=9)
    txt(fig,.62,.37,'只评分native_first_chain；确定required语义事实不算预测试验。\n其他20配置未提供necessity指标，不是“误差为零”。\n\n服务参照严格来自每个probability_reference_rows自身cohort；\n不把聚合calibration Brier误接到不同group基线。',13)
    # 3: costs and RCT. Raw first-score payload deliberately not opened.
    errs=[r for r in tables['error_rows'] if ev(r)]
    itt=[r for r in tables['itt_rows'] if r.get('track')=='randomized' and r.get('phase')=='evaluation']
    fig=page('结论3：成本残差与RCT仍须独立检验；开销待测量',
        '残差＝预测−观测，正值高估、负值低估。RCT完整配置仅3进程×8工作流＝24；不把单工作流HTTP当个体因果收益。',
        dict(errors=errs,itt=itt,score_rows=tables.get('score_strata_rows',[]),overhead=None))
    for j,(metric,field,label) in enumerate([('native_key_count','absolute_error_count','前台需求键数量MAE'),('native_miss_ms','absolute_error_ms','前台未命中耗时MAE（ms）'),('whole_worker_ms','absolute_error_ms','整次后台任务MAE（ms）')]):
        ax=fig.add_axes([.10+j*.29,.52,.21,.30]);title(ax,label)
        rr=[r for r in errs if r['metric']==metric and r['case_id'] in cases]
        lookup={r['case_id']:r for r in rr}
        for i,c in enumerate(cases):
            r=lookup.get(c)
            if r and finite(r.get(field)):ax.scatter(r[field],i,c=TEAL,s=22)
        ax.set_yticks(range(21),[short(c) if j==0 else '' for c in cases]);ax.invert_yaxis();ax.set_xlim(left=0);style(ax,'逐进程等权平均绝对误差')
        ax.tick_params(axis='y',labelsize=7)
    ax=fig.add_axes([.10,.13,.40,.27]);title(ax,'RCT工作流收益：跳过−执行（ms）')
    for i,c in enumerate(cases):
        rr=[r for r in itt if r['case_id']==c]
        if not rr:continue
        r=rr[0]
        if finite(r.get('estimate')):ax.scatter(r['estimate'],i,c=NAVY,s=22)
    ax.axvline(0,c=GREY,lw=1);ax.set_yticks(range(21),[short(c) for c in cases]);ax.invert_yaxis();style(ax,'HT估计值；无无依据95%CI');ax.tick_params(axis='y',labelsize=7)
    txt(fig,.56,.40,'首动作前净分数—RCT效应：本紧凑导出尚无可连接分层行。\n不制造散点，不从后续预测或同长度数组猜连接。',13)
    txt(fig,.56,.285,'模型开销：未知，待固定动作测量。',18)
    txt(fig,.56,.235,'后续测量仅回答固定skip条件下的增量整工作流HTTP；\n不是通用CPU成本，也不能解释全部策略性能差。\nProbability−Off不是模型开销估计。',13)
    txt(fig,.56,.13,'完整CSV保留残差符号、MAE、有效／删失N、进程贡献、\n两臂工作流数与全部阶段。单臂进程不删除；\n无重叠或不完整Y的主估计保持空值。',12)
    pdf=output/'prediction-policy-conclusions-zh.pdf'
    with PdfPages(pdf) as book:
        for i,fig in enumerate(pages,1):
            book.savefig(fig);fig.savefig(output/f'conclusion-{i:02d}.png',dpi=160);plt.close(fig)
    figure_ref=save(output/'figure-inputs.json',dict(export=ref(input_path),pages=source_pages,case_order=cases,full_csv_rows={k:len(x) for k,x in tables.items()}))
    manifest=save(output/'manifest.json',dict(passed=True,input=ref(input_path),source=ref(__file__),font=ref(FONT),pdf=ref(pdf),pngs=[ref(output/f'conclusion-{i:02d}.png') for i in range(1,4)],figure_inputs=figure_ref,complete_cases=21,deep_cases=16,accuracy_processes=127,overhead_status='not_measured',no_process_artifacts_or_ledgers_read=True,all_rows_exported=True,output_scope='RAM only; final capped workspace copy follows visual review'))
    print(json.dumps(manifest),flush=True)


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--input',required=True,type=Path);a.add_argument('--output',required=True,type=Path);x=a.parse_args();run(x.input,x.output)
