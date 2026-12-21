"""Render the two scaling controls and the RTT sweep from evaluated process means."""
import argparse
import csv
import hashlib
from pathlib import Path
from statistics import median
import sys
import json
import math
from statistics import mean

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve()
DEFAULT = HERE.parents[2] / 'project-notes/measurements'
STAGE = DEFAULT / 'visitweave-full-20261220/paper-stage2'
if not (HERE.parent / 'plot_large_db_time.py').exists():
    sys.path.insert(0, str(STAGE / 'scripts'))
from plot_large_db_time import ARMS, ROOT

LAYER = 'two_dbtime_log_on'
METRIC = 'all_protocol_union_ms'
ARMS4 = ['jac-off', 'jac-base-wait', 'jac-adaptive-wait', 'jac-adaptive-one-wait']

APPS = {'jdrive': 'JDrive', 'openmrs_concept_set': 'OpenMRS', 'openfga_check': 'OpenFGA'}
POINTS = {
    'database_total': (5250000000, 6500000000, 9500000000),
    'request_scale': {'jdrive': (256, 1024, 4096), 'openmrs_concept_set': (63, 255, 1023),
                      'openfga_check': (63, 255, 1023)},
    'rtt': (0, 1, 3),
}
PANELS = [
    ('database_total', '(a) Database size (GB)', LAYER, METRIC),
    ('request_scale', '(b) Selected component size', LAYER, METRIC),
    ('rtt', '(c) Added RTT (ms)', LAYER, METRIC),
]
STYLES = [('jac-off', 'o', '-'), ('jac-base-wait', 's', '--'), ('jac-adaptive-wait', '^', '-')]


def draw(rows, output):
    fig, axes = plt.subplots(3, 3, figsize=(7.1, 3.58))
    fig.subplots_adjust(left=.087, right=.986, bottom=.105, top=.865, wspace=.32, hspace=.63)
    for i, (dimension, xlabel, layer, metric) in enumerate(PANELS):
        for j, (app, title) in enumerate(APPS.items()):
            ax = axes[i, j]
            for arm, marker, style in STYLES:
                selected = [r for r in rows if (r['app'], r['arm'], r['dimension'], r['layer'], r['metric'])
                            == (app, arm, dimension, layer, metric)]
                selected.sort(key=lambda r: float(r['actual_x']))
                expected = POINTS[dimension][app] if dimension == 'request_scale' else POINTS[dimension]
                if tuple(int(float(r['point'])) for r in selected) != expected:
                    raise ValueError(f'Incomplete sweep for {app}, {dimension}, {arm}')
                x = [float(r['actual_x']) for r in selected]
                y, low, high = [], [], []
                for r in selected:
                    points = json.loads(r['process_points'])
                    if len(points) != 3 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in points):
                        raise ValueError('Incomplete metric in plotted series')
                    avg = float(r['mean'])
                    if not math.isclose(mean(points), avg, rel_tol=1e-9):
                        raise ValueError('Summary and process vector disagree')
                    y.append(avg)
                    low.append(avg - min(points))
                    high.append(max(points) - avg)
                label, color = ARMS[arm]
                ax.errorbar(x, y, yerr=[low, high], marker=marker, ms=3, linestyle=style,
                            markerfacecolor='none' if arm == 'jac-base-wait' else color,
                            capsize=1.5, color=color, label=label, lw=1)
            if i == 0:
                ax.set_title(title, fontsize=8, pad=3)
            if j == 1:
                ax.set_xlabel(xlabel, labelpad=1)
            if j == 0:
                ylabel = 'Client protocol\ntime (ms)'
                ax.set_ylabel(ylabel, labelpad=2)
            if dimension == 'request_scale':
                ax.set_xscale('log', base=2)
            ax.set_xticks(x, [f'{v:.2f}' if dimension == 'database_total' else f'{v:g}' for v in x])
            ax.minorticks_off()
            ax.yaxis.set_major_locator(MaxNLocator(nbins=3, integer=True))
            ax.set_ylim(bottom=0)
            ax.spines[['right', 'top']].set_visible(False)
            ax.grid(axis='y', color='#d6dce0', lw=.4)
            ax.set_axisbelow(True)
            ax.tick_params(pad=1.5, labelsize=7)
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc='upper center', ncol=3,
               frameon=False, fontsize=7, columnspacing=1.1, handlelength=1.5)
    for ext in ('pdf', 'png', 'svg'):
        fig.savefig(output.with_suffix('.' + ext), dpi=180)
    plt.close(fig)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(path, rows):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def require(test, message):
    if not test:
        raise ValueError(message)


def rtt_tables(folder, rows, output):
    manifest = json.loads((folder / 'manifest.json').read_text())
    require(manifest['passed'] and manifest['exact_metrics_complete'], 'Incomplete batch')
    hashes = {Path(item['path']).name: item['sha256'] for item in manifest['files']}
    for name in ['process.csv', 'probes.csv', 'metrics-all-phases.csv', 'process-means-all-phases.csv']:
        require(sha(folder / name) == hashes[name], 'Source mismatch: ' + name)

    def selected(r):
        return r['dimension'] == 'rtt' and r['layer'] == LAYER and r['arm'] in ARMS4

    def key(r):
        return r['app'], int(r['point']), r['arm']

    with (folder / 'process.csv').open() as f:
        processes = [r for r in csv.DictReader(f) if selected(r)]
    with (folder / 'probes.csv').open() as f:
        probes = [r for r in csv.DictReader(f) if selected(r)]
    pts = [r for r in rows if selected(r) and r['metric'] == METRIC]
    keys = [(a, n, m) for a in APPS for n in POINTS['rtt'] for m in ARMS4]
    require(len(pts) == len(keys) and set(map(key, pts)) == set(keys), 'RTT points')
    require(len(probes) == len(processes) == len(keys)*3, 'RTT processes')
    def identity(r):
        return (*key(r), r['repeat'], r['archive_sha256'], r['business_pid'])
    require(set(map(identity, processes)) == set(map(identity, probes)), 'Probe mismatch')
    require(len({r['archive_sha256'] for r in processes}) == len(processes), 'Duplicate process')
    with (folder / 'process-means-all-phases.csv').open() as f:
        phases = [r for r in csv.DictReader(f) if selected(r)]
    require(len(phases) == 3*len(processes), 'Missing phases')
    recorded = {(json.loads(r['receipt'])['sha256'],r['phase']):r for r in phases}
    for r in processes:
        for phase,count in [('cold',1),('warmup',2),('evaluation',8)]:
            rec = recorded[r['archive_sha256'],phase]
            require(key(rec)==key(r) and rec['process_id']==r['business_pid'] and
                    int(rec['workflows']) == count and rec['repeat']==r['repeat'], identity(r))
        require(math.isclose(json.loads(rec['values'])[METRIC],float(r['protocol_union_ms'])),identity(r))
        require(all(float(r[k]) == 0 for k in ('missing_durations','sql_error','sql_skipped')), identity(r))
    values = {}
    summary, ratios = [], []
    for k in keys:
        a, n, arm = k
        group = sorted((r for r in processes if key(r) == k), key=lambda r: int(r['repeat']))
        require([r['repeat'] for r in group] == ['0','1','2'], k)
        v = [float(r['protocol_union_ms']) for r in group]
        row, = [r for r in pts if key(r) == k]
        require(v == json.loads(row['process_points']) and all(math.isfinite(t) and t > 0 for t in v), k)
        require(all(math.isclose(float(row[f]), fn(v)) for f,fn in [('mean',mean),('min',min),('max',max)]), k)
        values[k] = v
        group_probes = [r for r in probes if key(r) == k]
        summary.append(dict(app=a, added_rtt_ms=n, arm=arm, metric=METRIC, layer=LAYER,
                            client_protocol_ms=mean(v), min_ms=min(v), max_ms=max(v),
                            process_means_ms=json.dumps(v), **{f'median_probe_{part}_ms':median(
                            float(r[part+'_ms']) for r in group_probes) for part in ('before','after')}))
    def avg(a,n,m):
        return mean(values[a,n,m])
    lines = ['# 大库 RTT 敏感性实验 · Client Protocol Time','',
             '本次在采集完成后更改主指标，离线复算 '+manifest['batch']+' 的原始进程均值，未新跑实验。历史 HTTP 主图及其加速比另行保留。','',
             '[三维合图 PDF](sensitivity-combined.pdf) · [PNG](sensitivity-combined.png) · [四模式均值、范围和探测值](rtt-protocol.csv) · [协议时间比值](rtt-speedups.csv)','',
             '合图三行纵轴统一表示每个完整工作流的 Client Protocol Time（ms）。每个请求取前后台从发送到 ReadyForQuery 的时间区间并集，再对工作流内串行请求求和。该值包含客户端处理，不能直接当作网络延迟。横轴是额外注入的往返延迟，0 ms 仍有原生网络开销。','',
             '仅使用 two_dbtime_log_on 的评价期。每配置在对应 RTT 下独立冷启动 1 次、预热 2 次，随后每进程 8 个评价工作流取均值，最后三个进程等权平均。误差线为进程均值范围。RTT 四模式表共 36 组、108 个独立进程。合图保持原有三个系列，表中另列 Assume One。独立 log-off HTTP E2E 及 PostgreSQL 累计处理时间保留作辅助分析。','',
             '| 应用 | 附加 RTT (ms) | Off | Base | Adaptive | Assume One | Off / Adaptive | Adaptive / Assume One |',
             '|---|---:|---:|---:|---:|---:|---:|---:|']
    for app, title in APPS.items():
        for n in POINTS['rtt']:
            off, base, learned, one = [avg(app,n,m) for m in ARMS4]
            lines.append(f'| {title} | {n} | {off:.2f} | {base:.2f} | {learned:.2f} | {one:.2f} | {off/learned:.2f}× | {learned/one:.3f} |')
            for x,y in [('jac-off',m) for m in ARMS4] + [(ARMS4[2],ARMS4[3])]:
                ratios.append(dict(app=app,added_rtt_ms=n,metric=METRIC,layer=LAYER,
                    comparison=x+' / '+y,numerator_arm=x,denominator_arm=y,ratio=avg(app,n,x)/avg(app,n,y),
                    numerator_process_values=json.dumps(values[app,n,x]),denominator_process_values=json.dumps(values[app,n,y]),
                    formula='ratio of equal-weight process means'))
    lines += ['', 'Off / Adaptive 越大，Adaptive 相对 Off 的协议时间降幅越大。Adaptive / Assume One 小于 1 才表示 Adaptive 协议时间更低。比值取两组均值之比。相近均值不足以下显著性结论，不能从曲线推算网络往返对端到端收益的精确贡献。','',
              '复算命令为 `python3 -B reproduction/visitweave-rtt-protocol-20261221/plot_large_db_sensitivity.py`。可用 `--source` 选择同结构的补充实验归档，用 `--output` 指向新目录。']
    lines.extend(['', '## 与旧 HTTP 图的区别', '',
                  '论文合图 (c) 的纵轴、图注与正文应同步切换为协议时间。旧版 HTTP 加速比仍对应原有的独立 HTTP 测量，不适用于这里的图。'])
    for title, arm in [('Off','jac-off'),('Base','jac-base-wait')]:
        v = values['openfga_check',3,arm]
        lines.append(f"- OpenFGA 附加 3 ms 时，{title} 的协议时间均值为 {mean(v):,.2f} ms，三进程均值范围为 {min(v):,.2f}–{max(v):,.2f} ms。")
    lines += ['', '不能直接沿用旧版关于 Base 在三个 RTT 档位下都更慢的 HTTP 结论，应分别核对均值及范围。']
    write_csv(output/'rtt-protocol.csv',summary)
    write_csv(output/'rtt-speedups.csv',ratios)
    (output/'REPORT-zh.md').write_text('\n'.join(lines)+'\n')
    return dict(batch=manifest['batch'],primary_metric=METRIC,layer=LAYER,groups=len(pts),
                processes=len(processes),ratios=len(ratios),source_manifest_sha256=sha(folder/'manifest.json'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=ROOT/'evidence/current-large-db/supplemental')
    parser.add_argument('--output', type=Path, default=DEFAULT / HERE.parent.name)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    with (args.source/'metrics-all-phases.csv').open() as f:
        rows = [r for r in csv.DictReader(f) if r['phase'] == 'evaluation']
    result = rtt_tables(args.source,rows,args.output)
    plt.rcParams.update({'font.size': 7, 'pdf.fonttype': 42, 'svg.fonttype': 'none',
                         'axes.linewidth': .55, 'xtick.major.size': 2.5, 'ytick.major.size': 2.5})
    draw(rows, args.output/'sensitivity-combined')
    result['script_sha256'] = sha(HERE)
    result['files'] = {p.name:sha(p) for p in args.output.iterdir() if p.is_file() and p.name!='manifest.json'}
    (args.output/'manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    print(args.output,result['groups'],result['processes'],result['ratios'])
