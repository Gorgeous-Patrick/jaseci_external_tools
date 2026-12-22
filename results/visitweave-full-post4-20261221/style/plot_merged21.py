"""Regenerate all five main chart sets in a new output directory using the original large-DB styles."""
import sys, math, json, csv, statistics
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.figure import Figure
from matplotlib.ticker import StrMethodFormatter
COVERAGE_WATERMARK=None


MODES=[('off', 'Off', '#48677e'), ('base', 'TTG Base', '#c26b36'), ('adaptive', 'TTG Adaptive', '#518879'), ('adaptive-one', 'TTG Adaptive constant-one', '#9ba7af')]

def e2e(records, output):
    plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42})
    apps = list(dict.fromkeys(row["application"] for row in records))
    fig, ax = plt.subplots(figsize=(max(9.5, len(apps) * (.77 * 4 / 3)), 4.0), layout="constrained")
    labels = []
    for index, (_, mode, color) in enumerate(MODES):
        rows = [row for row in records if row["mode"] == mode]
        means = [r["mean_ms"] for r in rows]
        errors = [[r["mean_ms"] - r["min_process_mean_ms"] for r in rows],
                  [r["max_process_mean_ms"] - r["mean_ms"] for r in rows]]
        bars = ax.bar([i * 1.30 + (index - 1.5) * .31 for i in range(len(rows))], means, width=.30,
                      color=color, label=mode.removeprefix("TTG "), yerr=errors,
                      error_kw={"ecolor": "#262626", "elinewidth": .7, "capsize": 1.5})
        labels.extend(ax.bar_label(bars, labels=[f"{v:.1f}" if math.isfinite(v) else "" for v in means], padding=2, fontsize=7))
        for i, value in enumerate(means):
            if not math.isfinite(value):
                ax.text(i * 1.30 + (index - 1.5) * .31, 0, "N/A", rotation=90, fontsize=6, ha="center", va="bottom")

    ax.set_ylabel("Mean workflow HTTP time (ms)")
    ax.set_ylim(bottom=0, top=max((r["max_process_mean_ms"] for r in records if math.isfinite(r["max_process_mean_ms"])), default=1) * 1.12)
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set_xticks([i * 1.30 for i in range(len(apps))], apps,
                  rotation=37, ha="right", rotation_mode="anchor")
    ax.set_xlim(-.77, (len(apps) - 1) * 1.30 + .77)
    ax.tick_params(axis="x", length=0)
    ax.grid(axis="y", linewidth=.5, color="#d6dce0")
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="upper left", ncol=4, frameon=False)

    # Preserve horizontal numbers and their bar centers when adjacent means are close.
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    placed = []
    for label in sorted(labels, key=lambda item: item.xy[1]):
        bounds = label.get_window_extent(renderer).expanded(1.08, 1.18)
        for prior in sorted(placed, key=lambda box: box.y1):
            if bounds.overlaps(prior):
                shift = prior.y1 - bounds.y0 + 1
                label.set_y(label.get_position()[1] + shift * 72 / fig.dpi)
                bounds = bounds.translated(0, shift)
        placed.append(bounds)
    output.parent.mkdir(parents=True, exist_ok=True)
    if COVERAGE_WATERMARK:
        fig.text(.5, .54, COVERAGE_WATERMARK, ha="center", va="center", rotation=15, fontsize=17, alpha=.32)
    fig.savefig(output)
    plt.close(fig)

SERIES=[('native_accesses','Native accesses','#48677e'),('intra_effective_units','Within-call groups + singletons','#78a89a'),('dynamic_effective_units','Dynamic blocks + singletons','#bd602f')]

def read_rows(path):
    with path.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))

def counts(source, label_source, output):
    rows = read_rows(source)
    census = {row["case"]: row for row in rows}
    labels = read_rows(label_source)
    order = [row["case"] for row in labels]
    if not census or len(census) != len(rows) or len(set(order)) != len(order) or set(order) != census.keys():
        raise ValueError("The census and E2E tables must contain the same distinct cases")

    plt.rcParams.update({"font.size": 8.5, "pdf.fonttype": 42, "svg.fonttype": "none"})
    fig, ax = plt.subplots(figsize=(8.1, 3.6), layout="constrained")
    for index, (column, name, color) in enumerate(SERIES):
        values = [float(census[case][column]) for case in order]
        positions = [i + (index - 1) * 0.315 for i in range(len(order))]
        bars = ax.bar(positions, values, width=0.30, color=color, label=name)
        labels_on_bars = ax.bar_label(bars, fmt="%g", padding=2, fontsize=7)
        # Leave a small gap between adjacent labels on equally tall bars.
        for label in labels_on_bars:
            label.set_position(((-1.5, 1.5, 0)[index], 2))

    ax.set_xticks(range(len(order)), [row["label"] for row in labels],
                  rotation=37, ha="right", rotation_mode="anchor")
    ax.set_xlim(-0.6, len(order) - 0.4)
    ax.margins(y=0.16)
    ax.set_ylim(bottom=0)
    ax.set_ylabel("Count")
    ax.tick_params(axis="x", length=0)
    ax.grid(axis="y", linewidth=0.5, color="#d6dce0")
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncol=3, frameon=False,
              columnspacing=1.1, fontsize=8, borderaxespad=0)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output)
    plt.close(fig)


def collision(fig,*args,**kwargs):
 ax,=fig.axes
 ax.set_ylim(0, max(t.xy[1] for t in ax.texts)*1.28)
 fig.canvas.draw()
 renderer=fig.canvas.get_renderer()
 placed=[];moved=0
 assert len(ax.texts)==63
 for label in sorted(ax.texts,key=lambda t:t.xy[1]):
  box=label.get_window_extent(renderer).expanded(1.08,1.18)
  y=label.get_position()[1]
  for prior in sorted(placed,key=lambda b:b.y1):
   if box.overlaps(prior):
    shift=prior.y1-box.y0+1
    label.set_y(label.get_position()[1]+shift*72/fig.dpi)
    box=box.translated(0,shift)
  moved+=int(y!=label.get_position()[1])
  placed.append(box)
 assert all(not box.overlaps(prev)for i,box in enumerate(placed)for prev in placed[:i])
 assert all(b.y1<=ax.bbox.y1 for b in placed)
 print('Numeric labels',len(placed),'shifted vertically',moved)
 return original_save(fig,*args,**kwargs)


def plot_aggregate(rows, output):
    plt.rcParams.update({"font.size": 8, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(max(3.5, 1.12*len(rows)), 2.55), layout="constrained")
    x = range(len(rows))
    for key, offset, label, color in [
        ("count_mse", -.18, "Adaptive", "#275a82"),
        ("constant1_mse", .18, "Always predict 1", "#9ba7af"),
    ]:
        bars = ax.bar([i+offset for i in x], [r[key] for r in rows], .34,
                      label=label, color=color)
        ax.bar_label(bars, labels=[f"{r[key]:.5f}" for r in rows],
                     padding=3 if key == "count_mse" else 12, fontsize=6.5)
    ax.set_xticks(list(x), [r["label"] for r in rows])
    ax.set_ylabel("Count MSE (lower is better)")
    ax.set_ylim(0, max(r[k] for r in rows for k in ("count_mse", "constant1_mse"))*1.35)
    ax.set_axisbelow(True)
    ax.grid(axis="y", linewidth=.5, color="#d9dfe2")
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="x", length=0)
    ax.legend(frameon=False, fontsize=7, loc="upper left")
    fig.savefig(output)
    fig.savefig(output.with_suffix(".png"), dpi=200)
    plt.close(fig)

XARMS=('sequelize', 'reformulator', 'jac-off', 'jac-base-wait', 'jac-adaptive-wait', 'jac-adaptive-one-wait')

XLABELS=('S', 'R', 'J', 'B', 'A', 'O')

CATEGORIES=('id', 'payload', 'combined', 'control', 'write')

COLORS=('#48677e', '#c26b36', '#518879', '#b8bec5', '#845f95')

LABELS=('ID / relationship only', 'Standalone payload', 'Relationship + attributes', 'Standalone control', 'Write-containing exchange')

ARMS=('sequelize_original', 'reformulator', 'jac-off', 'jac-base-wait', 'jac-adaptive-wait', 'jac-adaptive-one-wait')

ARM_LABELS=('Sequelize original', 'Reformulator', 'Jac Off', 'VisitWeave Base + wait', 'VisitWeave Adaptive + wait', 'VisitWeave constant-one + wait')

ARM_COLORS=('#8a929a', '#845f95', '#48677e', '#518879', '#c26b36', '#9ba7af')

NAMES={'daytrader': 'DayTrader', 'jdrive': 'JDrive', 'erpnext_cost_rollup': 'ERPNext', 'openmrs_concept_set': 'OpenMRS', 'keycloak_attribute_inheritance': 'Keycloak', 'openfga_check': 'OpenFGA', 'atlas_lineage': 'Atlas', 'jdrive_rw': 'JDrive RW', 'openfga_rw': 'OpenFGA RW', 'typo3_menu': 'TYPO3', 'contao_navigation': 'Contao'}

def exchanges(data,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    from matplotlib.ticker import StrMethodFormatter
    plt.rcParams.update({'font.size':9,'pdf.fonttype':42})
    apps=data['apps'];panels=math.ceil(len(apps)/7);fig,axes=plt.subplots(panels,1,figsize=(11*6/5,3.2*panels+0.7),squeeze=False)
    by={(r['app'],r['arm']):r for r in data['rows']}
    names={'typo3_menu':'TYPO3','contao_navigation':'Contao','openmrs_concept_set':'OpenMRS','erpnext_cost_rollup':'ERPNext','keycloak_attribute_inheritance':'Keycloak','openfga_check':'OpenFGA'}
    ymax=max(max((r['maximum'] or 0) for r in data['rows']),1)*1.16
    for pi,ax in enumerate(axes[:,0]):
        subset=apps[pi*7:(pi+1)*7]
        for ai,app in enumerate(subset):
            for j,arm in enumerate(XARMS):
                x=ai*1.20+(j-2.5)*.17;r=by[(app,arm)]
                if r['status']!='measured':
                    ax.text(x,ymax*.018,'N/A',rotation=90,ha='center',va='bottom',fontsize=6,color='#666666')
                else:
                    bottom=0
                    for k,col in zip(CATEGORIES,COLORS):ax.bar(x,r[k],bottom=bottom,width=.16,color=col);bottom+=r[k]
                    ax.errorbar(x,bottom,yerr=[[bottom-r['minimum']],[r['maximum']-bottom]],fmt='none',ecolor='#262626',elinewidth=.65,capsize=1.1)
                ax.text(x,-.033,XLABELS[j],transform=ax.get_xaxis_transform(),ha='center',va='top',fontsize=7)
        ax.set_xticks([i*1.20 for i in range(len(subset))],[names.get(a,a.replace('_',' ').capitalize())for a in subset],rotation=0,fontsize=8);ax.tick_params(axis='x',pad=21,length=0)
        ax.set_ylim(0,ymax);ax.set_xlim(-.65,(len(subset)-1)*1.20+.65);ax.set_ylabel('Protocol exchanges / workflow')
        ax.yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'));ax.grid(axis='y',linewidth=.5,color='#d6dce0');ax.set_axisbelow(True);ax.spines[['top','right']].set_visible(False)
    fig.legend(handles=[Patch(color=c,label=l)for c,l in zip(COLORS,LABELS)],loc='upper center',ncol=5,frameon=False,bbox_to_anchor=(.5,.995))
    fig.text(.5,.025,'S: Sequelize   R: Reformulator   J: Jac Off   B: Base + wait   A: Adaptive + wait   O: Adaptive constant-one + wait',ha='center',fontsize=8)
    fig.text(.5,.006,'N/A: semantic-invalid or missing (see coverage). Range: 3 process means. Write = Ready exchanges; SQL write statements are separate.',ha='center',fontsize=7)
    fig.subplots_adjust(top=.92,bottom=.12,hspace=.38,left=.075,right=.99)
    if data.get('watermark'):fig.text(.5,.5,data['watermark'],ha='center',va='center',rotation=15,fontsize=17,alpha=.32)
    for ext in ('pdf','png','svg'):fig.savefig(out/('database-exchanges.'+ext),dpi=180)
    plt.close(fig)

def save(figure, out, stem):
    for suffix in ('png', 'pdf', 'svg'):
        figure.savefig(out / (stem + '.' + suffix), dpi=200)

def require(condition, message):
    if not condition: raise ValueError(message)

def number(value):
    return type(value) in (int, float) and math.isfinite(value)

def metric(row, name):
    """Return a complete verified metric or None; never substitute partial mean."""
    value = row['metrics'].get(name)
    if value is None or row['status'] != 'measured' or value.get('mean') is None:
        return None
    vector = value['process_values']
    require(row['expected_processes'] == 3 and len(vector) == 3 and all(number(x) for x in vector),
            'Formal main metric requires exactly three numeric process values')
    require(all(number(value[k]) for k in ('mean', 'min', 'max')), 'Nonfinite aggregate')
    for field, expected in (('mean', statistics.mean(vector)), ('min', min(vector)), ('max', max(vector))):
        require(math.isclose(value[field], expected, rel_tol=1e-9, abs_tol=1e-9), 'Aggregate/vector mismatch: ' + name)
    return value

def axis_style(axis):
    axis.grid(axis='y', linewidth=.5, color='#d6dce0')
    axis.set_axisbelow(True)
    axis.spines[['top', 'right']].set_visible(False)

def grouped_panel(axis, rows, cases, field, title):
    by = {(row['case_id'], row['arm']): row for row in rows}
    for j, (arm, label, color) in enumerate(zip(ARMS, ARM_LABELS, ARM_COLORS)):
        for i, case in enumerate(cases):
            value = metric(by[case, arm], field)
            x = i * 1.2 + (j - 2.5) * 0.17
            if value is None:
                axis.text(x, 0.02, 'N/A', transform=axis.get_xaxis_transform(), rotation=90, ha='center', va='bottom', fontsize=6, color='#666666')
                continue
            axis.bar(x, value['mean'], width=0.16, color=color, label=label if i == 0 else None)
            axis.errorbar(x, value['mean'], yerr=[[value['mean'] - value['min']], [value['max'] - value['mean']]], fmt='none', ecolor='#262626', elinewidth=0.65, capsize=1.2)
    names = {row['case_id']: NAMES.get(row.get('app'), row['case_id']) for row in rows}
    axis.set_xticks([i * 1.2 for i in range(len(cases))], [names[case] for case in cases])
    axis.tick_params(axis='x', labelsize=9, length=0)
    axis.set_ylabel('Milliseconds / complete workflow')
    axis.set_title(title)
    axis.set_ylim(bottom=0)
    axis_style(axis)

def render_database(data, out, plt):
    rows = data['rows']
    cases = list(dict.fromkeys((row['case_id'] for row in rows)))
    from matplotlib.patches import Patch
    handles = [Patch(color=color, label=label) for color, label in zip(ARM_COLORS, ARM_LABELS)]
    figure, axes = plt.subplots(2, 1, figsize=(14, 7.4))
    grouped_panel(axes[0], rows, cases, 'server_processing_sum_ms', 'PostgreSQL server processing wall sum')
    grouped_panel(axes[1], rows, cases, 'all_protocol_union_ms', 'Client protocol union — per-request unions summed per workflow')
    figure.legend(handles=handles, loc='upper center', ncol=6, frameon=False, fontsize=8)
    missing_server = [row for row in rows if metric(row, 'server_processing_sum_ms') is None]
    if missing_server:
        cancelled = all((any((number(value) and value > 0 for value in row['metrics'].get('handled_snapshot_cancellations', {}).get('process_values', []))) for row in missing_server))
        reason = ' after handled snapshot cancellation' if cancelled else ''
        figure.text(0.5, 0.035, 'N/A: incomplete server durations' + reason + '; HTTP/protocol shown separately. Details: coverage.csv.', ha='center', fontsize=8)
    figure.text(0.5, 0.015, 'C3 mean/range (not CI), E8. PG wall sum is not CPU; FG/BG may overlap. Protocol: Jac socket.sendall / JS frame _send entry to Ready. HTTP/wait/drain overlap: do not add. Proved cancelled Execute duration is N/A, not zero.', ha='center', fontsize=8)
    figure.subplots_adjust(top=0.91, bottom=0.08, hspace=0.4, left=0.075, right=0.985)
    save(figure, out, 'database-server-and-protocol')
    plt.close(figure)


def redraw(src,dest):
    dest.mkdir(parents=True,exist_ok=False)
    for k in ['counts','prediction','exchanges','e2e','dbtime']:(dest/k).mkdir()
    load=lambda path:json.loads((src/path).read_bytes())
    rows=load('e2e/e2e-four-mode.json')['records']
    assert len(rows)==len({(x['app'],x['mode'])for x in rows})==84
    for ext in ['pdf','svg','png']:e2e(rows,dest/'e2e'/('e2e-four-mode.'+ext))
    global original_save
    original_save=Figure.savefig
    try:
        Figure.savefig=collision
        for ext in ['pdf','svg','png']:counts(src/'counts/counts-plot.csv',src/'counts/counts-labels.csv',dest/'counts'/('access-fusion.'+ext))
    finally:Figure.savefig=original_save
    rows=load('prediction/plot-input.json')['rows']
    assert len(rows)==5
    for ext in ['pdf','svg']:plot_aggregate(rows,dest/'prediction'/('access-count-prediction.'+ext))
    data=load('exchanges/fig7-six-position.json')
    assert len(data['rows'])==126 and sum(r['status']=='measured'for r in data['rows'])==116
    exchanges(data,dest/'exchanges')
    db={}
    with (src/'dbtime/main-metrics.csv').open() as f:
        for q in csv.DictReader(f):
            key=q['app'],q['arm']
            row=db.setdefault(key,dict(case_id=q['app'],app=q['app'],arm=q['arm'],status=q['status'],expected_processes=3,metrics={}))
            row['metrics'][q['metric']]=dict(mean=float(q['mean']) if q['mean'] else None,
                min=float(q['minimum']) if q['minimum'] else None,max=float(q['maximum']) if q['maximum'] else None,process_values=json.loads(q['process_values']))
    assert len(db)==66 and sum(metric(r,'server_processing_sum_ms') is None for r in db.values())==2
    plt.rcParams.update({'font.size':9,'pdf.fonttype':42,'svg.fonttype':'none'})
    render_database(dict(rows=list(db.values())),dest/'dbtime',plt)
if __name__=='__main__':redraw(Path(sys.argv[1]),Path(sys.argv[2]))
