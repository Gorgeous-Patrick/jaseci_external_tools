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
from plot_large_db_time import ARMS, ROOT

LAYER = 'two_dbtime_log_on'
METRIC = 'all_protocol_union_ms'
JAC = ['jac-off', 'jac-adaptive-wait', 'jac-adaptive-one-wait']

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
STYLES = [('jac-off', 'o', '-'), ('jac-adaptive-wait', '^', '-'), ('jac-adaptive-one-wait','D','--'), ('sequelize_original', 's', ':'), ('reformulator','v','-.')]


def draw(rows, output):
    plt.rcParams.update({"font.size":8,"pdf.fonttype":42,"svg.fonttype":"none"})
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
                            markerfacecolor='none' if arm in ('reformulator','jac-adaptive-one-wait') else color,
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
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc='upper center', ncol=5,
               frameon=False, fontsize=7, columnspacing=1.1, handlelength=1.5)
    for ext in ('pdf', 'png', 'svg'):
        fig.savefig(output.with_suffix('.' + ext), dpi=180)
    plt.close(fig)


