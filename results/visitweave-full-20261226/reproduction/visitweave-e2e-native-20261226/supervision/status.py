"""Read archived receipts only. Report process ranges only for complete groups."""
import json, statistics
from pathlib import Path
from collections import defaultdict

d = Path(__file__).resolve().parents[1]
out = d.parents[1]/'project-notes'/'measurements'/d.name
plan = json.loads((out/'plan-menus-first.json').read_text())
by_app = defaultdict(lambda: defaultdict(list))
counts = defaultdict(int)
for i in plan['order']:
    r = plan['items'][i]
    f = out/'accepted'/(r['key']+'.json')
    if not f.exists():
        break
    rec = json.loads(f.read_text())
    assert rec['item']==r and rec['passed']
    counts[r['stage']] += 1
    if r['stage']!='main':
        continue
    ws = rec['workflows']
    assert [w['phase'] for w in ws]==['cold','warmup','warmup']+['evaluation']*8
    mode = r['cell']['mode']
    by_app[r['app']][mode].append(statistics.mean(w['http_ms'] for w in ws[3:]))
print('pilot',counts['pilot'],'/ 84    main',counts['main'],'/ 252')
modes = ['off','base','adaptive','adaptive-one']
print('ms/workflow mean [min,max] across 3 processes',*modes)
for app, cells in by_app.items():
    if all(len(cells[m])==3 for m in modes):
        print(app,*(f'{statistics.mean(t):.2f} [{min(t):.2f},{max(t):.2f}]' for t in map(cells.get,modes)))
