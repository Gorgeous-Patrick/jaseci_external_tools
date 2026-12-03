"""Additive fourth-page source only. Do not run until owned27 capture stops.

The three existing conclusion pages remain immutable. Caller supplies the
small stopped-summary projection after its exact field names are available;
no raw, ledger, model, process artifact or native access belongs in this file.
"""


def render_fourth_page(apps, proof_lines, summary_ref, output):
    """Render three apps, three arms and three process means per arm.

    apps: [{app, arms:{Off/Stub/Shadow:{process_means_ms:[3], mean_ms}},
            stub_minus_off_ms, shadow_minus_stub_ms,
            paired_stub_minus_off_ms:[3], paired_shadow_minus_stub_ms:[3]}]
    Values are the owner's stopped compact arithmetic, not new measurements.
    proof_lines are short public FG/zeroBG/API-exercise receipt descriptions.
    No implicit equivalence, confidence interval or CPU attribution is added.
    """
    from pathlib import Path
    import os
    import json
    import hashlib
    assert len(apps) == 3
    output = Path(output).resolve()
    assert output.is_relative_to('/dev/shm') and not output.exists()
    output.mkdir(mode=0o700)
    os.environ['MPLCONFIGDIR'] = str(output / 'mpl-cache')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties
    font = Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
    fp = FontProperties(fname=str(font))
    plt.rcParams.update({'pdf.fonttype':42, 'axes.unicode_minus':False,
                         'axes.spines.top':False, 'axes.spines.right':False})
    fig = plt.figure(figsize=(18,12), facecolor='white')
    def text(x,y,value,size=14):
        fig.text(x,y,value,fontproperties=fp,fontsize=size,va='top',color='#18344d')
    text(.04,.975,'结论4：固定skip对照——接入有增量，模型计算差异未见稳定方向',24)
    text(.04,.925,'每进程8次完整评估工作流先取均值，再等权平均3个新启动进程；展示全部进程点，无无依据95%CI。',14)
    text(.04,.905,'前三页为固定动作实验前的分析快照；本页补充条件开销实测，完整策略的因果归因仍未知。',11)
    text(.04,.865,'Off关闭TTG；Stub保留接入但不计算模型；Shadow实际计算／更新模型，但同样强制跳过。',13)
    modes = ('Off','Stub','Shadow')
    for j,row in enumerate(apps):
        ax = fig.add_axes([.075+j*.31,.43,.24,.37])
        for repeat in range(3):
            values = [row['arms'][arm]['process_means_ms'][repeat] for arm in modes]
            ax.plot(range(3),values,color='#bcc6ce',lw=.8,zorder=1)
        for i,arm in enumerate(modes):
            points = row['arms'][arm]['process_means_ms']
            assert len(points) == 3
            ax.scatter([i-.055,i,i+.055],points,color='#16877e',s=36,zorder=2)
            ax.scatter(i,row['arms'][arm]['mean_ms'],marker='_',color='#18344d',s=240,zorder=3)
        ax.set_xticks(range(3),modes)
        ax.set_title(row['app'],fontproperties=fp,fontsize=15,pad=12)
        ax.set_ylabel('毫秒／完整工作流',fontproperties=fp,fontsize=12)
        for label in ax.get_xticklabels()+ax.get_yticklabels():
            label.set_fontproperties(fp)
        x=.055+j*.31
        text(x,.375,'接入增量 Stub−Off：'+format(row['stub_minus_off_ms'],'+.3f')+' ms\n'
             +'条件模型增量 Shadow−Stub：'+format(row['shadow_minus_stub_ms'],'+.3f')+' ms',13)
        text(x,.305,'配对重复差（ms）：\nStub−Off：'+', '.join(format(v,'+.3f') for v in row['paired_stub_minus_off_ms'])
             +'\nShadow−Stub：'+', '.join(format(v,'+.3f') for v in row['paired_shadow_minus_stub_ms']),11)
    text(.055,.205,'核验：'+'；'.join(proof_lines),12)
    text(.055,.145,'范围：仅这三个应用、固定skip且零后台作业的条件；不是通用CPU成本，也不能归因此前完整策略的性能差。\n'
         '线连接同一重复编号，不是同一进程。冷启动／训练成本与评估分开，完整向量及验证见小型汇总表。',13)
    text(.055,.07,'前三页探索行为仅对应本实验：探索间隔=2（默认配置为32）；50%探索不是通用生产默认。',11)
    pdf=output/'fixedskip-overhead-page-zh.pdf'
    png=output/'fixedskip-overhead-page-zh.png'
    fig.savefig(pdf);fig.savefig(png,dpi=160);plt.close(fig)
    def ref(path):
        return dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    manifest=dict(source=ref(Path(__file__).resolve()),summary=summary_ref,font=ref(font),
        apps=apps,proof_lines=proof_lines,pdf=ref(pdf),png=ref(png),
        estimand='conditional_fixedskip_incremental_complete_workflow_HTTP_ms',
        original_three_pages_changed=False,raw_or_native_reads=0)
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    return manifest
