"""Chinese slides from accepted frozen derived tables. Plotting is render-only.

No raw records, model calls, measurements or remote access. No render at import.
Generic16:9/layout conventions follow the existing accepted deep-study Deck;
Chinese fonts/wrapping and this study's fields are implemented separately.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re


FONT_DEFAULT = Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
NAVY, INK, MUTED, TEAL, PALE = '#142c45', '#263c50', '#596f82', '#14877c', '#eff4f7'
STAGE = {'cold': '冷启动', 'training': '训练', 'evaluation': '评估', 'all_declared_phases': '全部预声明阶段'}
TRACK = {'observational': '观察性', 'randomized': '随机实验', 'whole_policy': '全策略'}


def ref(path):
    path = Path(path).resolve()
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def number(value, digits=3):
    if value is None:
        return '—'
    if type(value) in (int, float):
        return format(value, ',.' + str(digits) + 'f')
    return str(value)


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def render(inputs, output, *, font=FONT_DEFAULT, previews=False):
    # All expensive imports occur only after the explicit future render call.
    data = json.loads(Path(inputs).read_text())
    if data.get('schema') != 'ttg-accuracy-report-inputs-v1' or not all(
            data.get(k) is True for k in ('accepted', 'frozen', 'quiet')):
        raise ValueError('Accepted frozen quiet report inputs required')
    if data['study'].get('study_stage') != 'formal' or data['study'].get('partial') is not True:
        raise ValueError('Explicit partial formal study input required')
    font = Path(font).resolve()
    if not font.is_file():
        raise FileNotFoundError('Choose an existing embeddable CJK font; no download is performed')
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    os.environ.setdefault('MPLCONFIGDIR', str(output / 'mpl-cache'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.font_manager import FontProperties
    from matplotlib.ft2font import FT2Font
    from matplotlib.patches import Rectangle
    plt.rcParams.update({'pdf.fonttype': 42, 'text.color': INK,
        'axes.spines.top': False, 'axes.spines.right': False, 'axes.unicode_minus': False})
    properties = FontProperties(fname=str(font))
    charmap = FT2Font(str(font)).get_charmap()
    figures, checks, figure_rows, violations = [], [], [], []
    tables, study = data['tables'], data['study']

    def wrapped(fig, value, width, size):
        fp = properties.copy(); fp.set_size(size)
        available = width * fig.bbox.width
        renderer = fig.canvas.get_renderer()
        result = []
        for paragraph in str(value).split('\n'):
            current = ''
            # A CJK character is a wrap unit; ASCII words/numbers stay together.
            tokens = re.findall(r'[A-Za-z0-9_./:+%−-]+|\s+|.', paragraph)
            for token in tokens:
                if any(ord(ch) not in charmap for ch in token if not ch.isspace()):
                    raise ValueError('Selected font lacks a rendered glyph: ' + token)
                if renderer.get_text_width_height_descent(token, fp, False)[0] > available:
                    # Preserve text, but split a long hash/path rather than
                    # letting a single unbreakable ASCII token leave the slide.
                    for character in token:
                        candidate = current + character
                        if current and renderer.get_text_width_height_descent(candidate, fp, False)[0] > available:
                            result.append(current.rstrip()); current = character
                        else:
                            current = candidate
                    continue
                candidate = current + token
                measured = renderer.get_text_width_height_descent(candidate, fp, False)[0]
                if current and measured > available:
                    result.append(current.rstrip()); current = token.lstrip()
                else:
                    current = candidate
            result.append(current.rstrip())
        return '\n'.join(result)

    def text(fig, x, y, value, size=17, width=.88, color=INK, footer=False):
        artist = fig.text(x, y, wrapped(fig, value, width, size), fontsize=size,
            fontproperties=properties, color=color, va='top')
        fig._tracked.append((artist, footer))
        return artist

    def page(title, subtitle, rows=()):
        fig = plt.figure(figsize=(16, 9), facecolor='white')
        fig._tracked = []; fig._title = title
        fig.add_artist(Rectangle((0, .962), 1, .038, transform=fig.transFigure,
                                  facecolor=NAVY, edgecolor='none'))
        text(fig, .055, .925, title, 28, color=NAVY)
        text(fig, .055, .845, subtitle, 15, color=MUTED)
        figures.append(fig)
        # Exact source rows, including nulls, weights and cluster Ns.
        figure_rows.append({'page': len(figures), 'title': title, 'rows': list(rows)})
        return fig

    def note(fig, value):
        text(fig, .06, .16, value, 13, width=.88, color=MUTED)

    def process_label(rows):
        counts = [r['n_processes'] for r in rows if type(r.get('n_processes')) is int]
        if not counts:
            return '独立进程数未提供'
        extent = str(min(counts)) if min(counts) == max(counts) else str(min(counts))+'–'+str(max(counts))
        return '各配置独立进程数：'+extent

    def missing(fig, section):
        text(fig, .075, .64, data.get('section_notes', {}).get(section,
             '未提供该章节的正式测量数据；不推算、不填0。'), 23, width=.85, color=MUTED)

    def table(fig, headers, rows, widths=None, top=.76, bottom=.23, size=14):
        if not rows:
            missing(fig, 'empty_table'); return
        widths = widths or [1 / len(headers)] * len(headers)
        matrix = [headers] + [[str(x) for x in row] for row in rows]
        texts = [[wrapped(fig, v, .88 * widths[j] - .02, size)
                  for j, v in enumerate(row)] for row in matrix]
        weights = [max(v.count('\n') + 1 for v in row) + .7 for row in texts]
        y = top
        for i, row in enumerate(texts):
            height = (top - bottom) * weights[i] / sum(weights); x = .06
            for j, value in enumerate(row):
                w = .88 * widths[j]
                fig.add_artist(Rectangle((x, y-height), w, height, transform=fig.transFigure,
                    facecolor=NAVY if i == 0 else PALE if i % 2 else 'white', edgecolor='white'))
                artist = text(fig, x+.008, y-.01, value, size, width=w-.016,
                              color='white' if i == 0 else INK)
                artist._cell_bounds = (x, y-height, x+w, y)
                x += w
            y -= height

    def axes(fig, rectangle):
        ax = fig.add_axes(rectangle)
        for tick in list(ax.get_xticklabels()) + list(ax.get_yticklabels()):
            tick.set_fontproperties(properties); tick.set_fontsize(11)
        return ax

    def label(ax, x, y):
        ax.set_xlabel(x, fontproperties=properties, fontsize=13)
        ax.set_ylabel(y, fontproperties=properties, fontsize=13)

    inv = tables['inventory_rows']
    fig = page('成本模型阶段报告：研究尚未完成', '性能优先版：准确性分析待完成 · '+study['topology'], inv)
    text(fig, .075, .72, study['formal_scope'], 23, width=.85)
    text(fig, .075, .57, '实际覆盖 → 性能对比 → 冷启动／训练成本 → 未完成分析与限制', 20)
    text(fig, .075, .40, '按执行顺序截断：不是代表性抽样，也不是完整47配置效果结论。', 20)
    note(fig, '317／705单元，研究未完成；旧LOCAL RAM-PG结果与本次clarity1结果不合并。')

    fig = page('纳入范围、缺失与独立重复', '固定47配置／705单元；仅纳入已验收且来源闭合的317单元', inv)
    text(fig, .075, .72, '315单元＝21个完整配置 × 5个track／策略 × 3个进程重复。', 22)
    text(fig, .075, .59, '另2单元来自 energy_distribution/moderate；按实际track／策略和N单列，不补齐C3。', 19)
    text(fig, .075, .46, '已完成：当前5配置＋Deep前8个应用的双尺度。TPCH正式结果尚未测量。', 19)
    text(fig, .075, .33, '失败及已替代记录不合并；全部47配置状态、分母、来源与冷／训练／评估表随CSV交付。', 18)
    note(fig, 'C3表示同一固定夹具上的独立启动的runtime/model进程重复；不是3次独立数据集抽样。缺失不填0。')

    findings = data.get('findings', [])
    fig = page('阶段性结果：先看实际差异', '阶段性、执行顺序截断；仅展示已冻结并附来源的结论', findings)
    if findings:
        for i,r in enumerate(findings[:4]):
            text(fig,.075,.72-i*.13,r['text'],18,width=.85)
        if len(findings)>4:note(fig,'正文展示输入中的前4条冻结结论；其余及全部证据引用保留在report-inputs。')
    else: text(fig,.075,.62,'未提供经审阅的正式结论；本页不生成结论。',23,color=MUTED)

    itt = tables['itt_rows']
    whole = tables['whole_policy_rows']
    evaluation = [r for r in whole if r.get('phase') == 'evaluation']
    by_case = {}
    for row in evaluation:
        by_case.setdefault(row['case_id'], {})[row['policy']] = row
    complete, partial = [], []
    for case_id, policies in by_case.items():
        rows = [policies.get(k) for k in ('off', 'always', 'probability')]
        full = all(r and r.get('n_processes') == 3 and r.get('comparison_eligible') is True for r in rows)
        if full:
            complete.append((case_id, rows))
        else:
            partial.extend(policies.values())
    for start in range(0, len(complete), 7):
        subset = complete[start:start+7]
        source_rows = [r for _, rows in subset for r in rows]
        fig = page('全策略表现：完整配置 '+str(start+1)+'–'+str(start+len(subset)),
            '主统计＝每进程8次完整工作流HTTP均值，再等权平均3进程；越低越快', source_rows)
        matrix = []
        for case_id, rows in subset:
            short = case_id.removeprefix('deep/')
            matrix.append([short] + [number(r.get('estimate'), 2) for r in rows] +
                [number(rows[i].get('percent_vs_off'), 2)+'%' if finite(rows[i].get('percent_vs_off')) else '—' for i in (1,2)] + ['3 / 3 / 3'])
        table(fig, ['配置','Off ms','Always ms','Probability ms','Always vs Off','Probability vs Off','进程N'],
            matrix, [.27,.13,.14,.15,.11,.12,.08], size=12)
        note(fig, '百分比＝同口径主统计比值−1；正值更慢。保留全部变慢结果，三个进程点／范围／配对比值见CSV。')
    if partial:
        fig = page('末尾配置：已观测部分单列', '不补齐未运行策略／进程；不与完整C3比较混为一体', partial)
        table(fig, ['配置／策略','实际进程N','已接受评估工作流N','描述值 ms／工作流','状态'], [[
            str(r['case_id']).removeprefix('deep/')+' / '+str(r['policy']),str(r.get('n_processes','—')),
            str(sum(len(v.get('workflow_http_ms', [])) for v in r.get('process_workflow_vectors', []))),number(r.get('partial_descriptive_mean'),2),str(r.get('status','partial'))]
            for r in partial], [.35,.13,.16,.19,.17], size=13)
        note(fig, '本页仅显示实际可用的全策略进程点；RCT另列，跨track不合并。缺失比较值与TPC结果不推算。')
    if not evaluation:
        fig = page('全策略表现：尚无可用派生行', '等待来源闭合的已接受单元派生表')
        missing(fig, 'whole_policy_rows')

    if tables['calibration_rows'] or tables['reliability_bins']:
        bins = tables['reliability_bins']; calibration = {r['row_id']: r for r in tables['calibration_rows']}
        fig = page('需求概率与服务概率校准', '仅已接受单元的评估阶段；显示实际进程／标签N，不按完整研究外推', bins)
        for j, track in enumerate(('observational','randomized')):
            for i, metric in enumerate(('necessity', 'service_if_submitted')):
                ax = axes(fig, [.09+i*.46, .56-j*.29, .36, .18]); points = []; parents = []
                for r in bins:
                    parent = calibration.get(r.get('parent_row_id'), {})
                    if (r.get('metric', parent.get('metric')) == metric
                        and r.get('track',parent.get('track')) == track
                        and r.get('phase',parent.get('phase')) == 'evaluation'
                        and finite(r.get('mean_forecast')) and finite(r.get('observed_frequency'))):
                        points.append(r); parents.append(parent)
                ax.plot([0,1],[0,1], color=MUTED, linestyle='--', linewidth=1)
                ax.scatter([r['mean_forecast'] for r in points], [r['observed_frequency'] for r in points], c=TEAL, s=20, alpha=.7)
                ax.set_xlim(0,1); ax.set_ylim(0,1); label(ax, '预测概率点值', '观测频率')
                title = TRACK[track]+' / '+('原生深度需求' if metric == 'necessity' else '已提交及时服务')
                ax.set_title(title+' · '+process_label(parents), fontproperties=properties, fontsize=12)
                if not points: ax.text(.5,.5,'无可绘制标签', transform=ax.transAxes, ha='center', fontproperties=properties)
        note(fig, '同cohort常数0/.5/1参照见可选附表；低Brier本身不证明模型技能。required不评分；Beta可信带不是进程簇CI。')

    if tables['error_rows']:
        errors = tables['error_rows']
        fig = page('数量与成本预测误差', '图示仅观察性正式评估；签名误差=预测−实际，RCT/其他阶段另列完整表', errors)
        for i, metric in enumerate(('native_key_count','native_miss_ms','whole_worker_ms')):
            ax = axes(fig, [.08+i*.31, .32, .24, .37]); rows = [r for r in errors if r.get('metric') == metric
                and r.get('track') == 'observational' and r.get('phase') == 'evaluation' and finite(r.get('signed_error'))]
            ax.axhline(0, color=MUTED, linewidth=1)
            ax.scatter(range(len(rows)), [r['signed_error'] for r in rows], c=TEAL, s=23)
            label(ax, '配置/阶段行（全表顺序）', '数量' if metric == 'native_key_count' else '毫秒')
            ax.set_title({'native_key_count':'前台缓存键数量','native_miss_ms':'前台未命中耗时','whole_worker_ms':'整次后台任务耗时'}[metric]+'\n'+process_label(rows), fontproperties=properties, fontsize=12)
        note(fig, '前台缓存键区分实际查询／参数；未命中耗时是前台真实读取时间。整任务耗时每job只计一次；缺失不填0。')

    if tables['itt_rows']:
        itt = tables['itt_rows']
        fig = page('随机工作流实验与主估计量', 'HTTP前独立Bernoulli预赋值并留痕；模型盲；内层预测后应用已赋动作', itt)
        table(fig, ['配置 / 阶段', '执行 / 跳过', '进程数', '收益ms / 状态'], [[
            str(r.get('case_id'))+' / '+STAGE.get(r.get('phase'),str(r.get('phase'))),
            str(r.get('arm_counts',{}).get('enqueue','—'))+' / '+str(r.get('arm_counts',{}).get('skip','—')),
            str(r.get('n_processes','—')),number(r.get('estimate'))+'\n'+str(r.get('status'))] for r in itt[:7]], [.35,.20,.12,.33])
        note(fig, '收益=跳过−执行；进程内HT工作流均值再等权平均进程。所有赋值保留；单臂进程不删除，无全stratum重叠或不完整Y则空值。')

    if tables['score_strata_rows'] and tables['itt_rows']:
        scores = tables['score_strata_rows']; effects = {r['row_id']:r for r in itt}
        fig = page('首预测净分数是否识别有用执行', '启发式预测与工作流ITT并列；不声称逐实例因果毫秒', scores)
        ax = axes(fig, [.12,.30,.76,.43]); plotted = []
        for r in scores:
            effect = effects.get(r.get('itt_row_ref'), {})
            if (r.get('first_target_preexecution') is True and effect.get('phase') == 'evaluation'
                and effect.get('track') == 'randomized' and finite(r.get('net_benefit_ms')) and finite(effect.get('estimate'))):
                plotted.append((r['net_benefit_ms'],effect['estimate']))
        ax.axhline(0,color=MUTED,linewidth=1); ax.axvline(0,color=MUTED,linewidth=1)
        ax.scatter([p[0] for p in plotted],[p[1] for p in plotted],c=TEAL,s=26)
        label(ax,'启发式净分数（ms）','工作流ITT收益：跳过−执行（ms）')
        if not plotted: ax.text(.5,.5,'尚无可连接的阶段性首预测分层效应',ha='center',transform=ax.transAxes,fontproperties=properties)
        note(fig, '仅RCT评估；'+process_label(itt)+'。预计节省减整次后台任务成本；后续预测只作描述，未知效应不强行标注“错判”。')

    if tables['learning_rows']:
        learning = tables['learning_rows']
        fig = page('冷启动、训练与评估成本', '每进程先计算阶段HTTP总耗时，再等权平均进程；策略分别列出', learning)
        table(fig, ['配置／策略','阶段','HTTP总耗时（ms）','进程N'], [[
            str(r.get('case_id')).removeprefix('deep/')+' / '+str(r.get('policy')),
            STAGE.get(r.get('phase'), str(r.get('phase'))),number(r.get('estimate'), 2),
            str(r.get('n_processes', '—'))] for r in learning[:6]], [.35,.20,.27,.18])
        note(fig, '正文按冻结顺序展示前6行；全部配置／策略的冷启动、训练和评估总成本及进程向量见CSV，不隐藏训练成本。')

    cohorts = tables['cohort_rows']
    if not any(tables[k] for k in ('calibration_rows','error_rows','itt_rows')):
        fig = page('准确性分析：尚未完成', '本版只交付已接受单元的性能派生结果，不把空表解释为模型准确', cohorts)
        text(fig, .075, .71, '未分析：需求／服务概率校准、数量／成本误差、随机工作流效应（RCT）。', 22)
        text(fig, .075, .56, '127个准确性采集单元已列入来源清单；本版没有恢复其账本或计算准确性分数。', 19)
        energy = [r for r in inv if r.get('case_id') == 'deep/energy_distribution/moderate']
        if energy:
            counts = energy[0].get('accepted_track_modes', {})
            text(fig, .075, .41, '末尾energy配置：已接受RCT进程N='+str(counts.get('randomized/probability',0))+
                '，全策略Off进程N='+str(counts.get('whole_policy/off',0))+'；两条track分别保留，不合并均值。', 18)
        note(fig, '性能比较不是预测准确性验证。本版不报告Brier、成本预测误差、RCT效应或无依据的置信区间。')
    else:
        fig = page('未知、缺失与实际分母', '未知不填0，实际进程数及删失状态随完整CSV保留', cohorts)
        table(fig,['配置／指标','预测／标签／删失','进程N','状态'],[[
            str(r.get('case_id')).removeprefix('deep/')+' / '+str(r.get('metric')),
            ' / '.join('—' if r.get(k) is None else str(r[k]) for k in ('n_forecast','n_label','n_censored')),
            str(r.get('n_processes','—')),str(r.get('status','—'))] for r in cohorts[:6]], [.35,.28,.12,.25])
        note(fig, '编译支持、实际到达、预测准确性和有用机会是不同问题；完整分母与来源保留，不删除不利结果。')

    evidence = tables['evidence_rows']
    fig = page('解释限制与可复核性', '精确来源引用；不公开凭据、JWT或连接串', evidence)
    text(fig,.075,.72,'执行顺序截断，未覆盖TPCH。21完整配置C3；末尾部分单列。独立启动的runtime/model进程复用经核验的固定case夹具；不是独立数据集抽样。',18)
    text(fig,.075,.54,'模型Beta后验可信带 ≠ 实验进程簇置信区间。\n没有真实预测区间时，不计算“区间覆盖率”。',21)
    text(fig,.075,.35,study.get('uncertainty_note','仅描述性C3，不给出无依据95%CI；每进程内请求／chunk相关。HTTP含观察器与在线模型开销，drain另列；不作CPU归因。'),17)
    note(fig,'源输入/字体/输出哈希与逐图数值在manifest和figure-inputs中；PG重启不是OS缓存刷新，不作CPU/纯网络因果归因。')

    # All tables remain complete in adapter CSV/JSON. PDF appendices show only
    # explicitly declared summary tables, never silently sampled event records.
    for name in data.get('pdf_appendix_tables', []):
        rows=tables[name]
        columns={'inventory_rows':['case_id','status','n_accepted_cells','n_design_cells','accepted_track_modes'],
                 'itt_rows':['case_id','phase','n_processes','estimate','status'],
                 'probability_reference_rows':['case_id','metric','n_processes','model_brier','brier_p0','brier_p05','brier_p1'],
                 'calibration_rows':['case_id','track','phase','metric','n_processes','brier'],
                 'cohort_rows':['case_id','phase','metric','n_forecast','n_label','n_censored'],
                 'error_rows':['case_id','phase','metric','signed_error','absolute_error','n_processes'],
                 'whole_policy_rows':['case_id','policy','phase','estimate','n_processes']}.get(name,
                     ['row_id','case_id','metric','estimate','n_processes','status'])
        for start in range(0,len(rows),8):
            subset=rows[start:start+8]
            fig=page('完整附表：'+name,'行'+str(start+1)+'–'+str(start+len(subset))+' / '+str(len(rows)),subset)
            if name == 'inventory_rows':
                headers = ['配置','状态','已接受单元','声明单元','各track／策略进程N']
                track_order = ['observational/probability','randomized/probability','whole_policy/off','whole_policy/always','whole_policy/probability']
                status_zh = {'complete':'完整','partial':'部分','not_measured':'未测量','not_reached':'未运行'}
                display = [[str(r['case_id']).removeprefix('deep/'),status_zh.get(r.get('status'),str(r.get('status'))),
                    str(r.get('n_accepted_cells','—')),str(r.get('n_design_cells','—')),
                    ' / '.join(str(r.get('accepted_track_modes',{}).get(k,0)) for k in track_order)] for r in subset]
                table(fig,headers,display,widths=[.32,.14,.10,.10,.34],size=12)
            elif name == 'whole_policy_rows':
                headers = ['配置','策略','阶段','主统计 ms／工作流','进程N']
                display = [[str(r.get('case_id','—')).removeprefix('deep/'),str(r.get('policy','—')),
                    STAGE.get(r.get('phase'),str(r.get('phase'))),number(r.get('estimate')),
                    str(r.get('n_processes','—'))] for r in subset]
                table(fig,headers,display,widths=[.38,.18,.14,.18,.12],size=12)
            else:
                table(fig,columns,[[number(r.get(k)) if type(r.get(k)) is float else str(r.get(k,'—')) for k in columns] for r in subset],size=12)
            note(fig, '进程N顺序：观察／RCT／全策略Off／Always／Probability；完整列与源ID保留在CSV/JSON。' if name == 'inventory_rows' else '完整列及源ID见CSV/JSON；按冻结顺序分页，不按效果选择行。')

    pdf_path=output/'ttg-cost-model-partial-zh.pdf'
    with PdfPages(pdf_path) as pdf:
        for i,fig in enumerate(figures,1):
            text(fig,.055,.043,'成本模型准确性 · '+study['recorded_date']+' · 阶段报告 · 317/705 · 未完成',10,width=.82,color=MUTED,footer=True)
            text(fig,.94,.043,str(i),10,width=.03,color=MUTED,footer=True)
            fig.canvas.draw(); renderer=fig.canvas.get_renderer(); W,H=fig.bbox.width,fig.bbox.height
            page_checks=[]
            for artist,footer in fig._tracked:
                box=artist.get_window_extent(renderer);bounds=[box.x0/W,box.y0/H,box.x1/W,box.y1/H]
                bad=bounds[0]<.035 or bounds[2]>.965 or bounds[1]<.018 or bounds[3]>.95 or (not footer and bounds[1]<.06)
                if hasattr(artist,'_cell_bounds'):
                    a,b,c,d=artist._cell_bounds
                    bad=bad or bounds[0]<a-.002 or bounds[2]>c+.002 or bounds[1]<b-.003 or bounds[3]>d+.003
                page_checks.append({'text':artist.get_text(),'bounds':bounds,'passed':not bad})
                if bad:violations.append({'page':i,'text':artist.get_text(),'bounds':bounds})
            checks.append({'page':i,'title':fig._title,'passed':all(r['passed'] for r in page_checks),'text':page_checks})
            pdf.savefig(fig)
            if previews:fig.savefig(output/('slide-'+str(i).zfill(2)+'.png'),dpi=110)
            plt.close(fig)

    def save(name,value):
        p=output/name
        with p.open('x') as stream:json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False);stream.write('\n')
        return ref(p)
    figure_ref=save('figure-inputs.json',{'schema':'ttg-accuracy-figure-inputs-v1','inputs':ref(inputs),'pages':figure_rows})
    layout_ref=save('layout-checks.json',{'passed':not violations,'pages':checks,'violations':violations})
    manifest=save('report-manifest.json',{'schema':'ttg-accuracy-render-manifest-v1','passed':not violations,
        'pdf':ref(pdf_path),'pages':len(figures),'inputs':ref(inputs),'renderer':ref(__file__),
        'font':ref(font),'matplotlib_version':matplotlib.__version__,'figure_inputs':figure_ref,'layout':layout_ref,
        'scope':'Frozen derived report tables only; no native/raw/model operations'})
    if violations:raise ValueError('Rendered output retained with failed layout receipt; adjust presentation before delivery')
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--font',type=Path,default=FONT_DEFAULT)
    parser.add_argument('--previews',action='store_true')
    args=parser.parse_args()
    print(json.dumps(render(args.inputs,args.output,font=args.font,previews=args.previews),ensure_ascii=False))
