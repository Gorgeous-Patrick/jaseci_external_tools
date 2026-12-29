from pathlib import Path
from csv import DictReader
import sys
p=Path(sys.argv[1])
def rows(t):
    return list(DictReader((p/(t+'.csv')).open()))
def names(a):
    return 'Contao' if a.startswith('contao') else 'TYPO3'
def label(m):
    return {'off':'Off','base':'Base','adaptive':'Adaptive','adaptive-one':'Constant 1'}[m]
print('## 端到端复测\n\n单位为 ms/工作流。交换、等待及发布数均按 8 轮评估。\n')
print('|应用|模式|HTTP 均值|进程均值范围|相对 Off 耗时变化|前 3 轮|末 5 轮|Ready|等待 ms|发布对象|')
print('|---|---|---:|---:|---:|---:|---:|---:|---:|---:|')
means=rows('means')
for r in means:
    if r['window']!='all8':continue
    def window(w):return float(next(t for t in means if t['mode']==r['mode'] and t['app']==r['app'] and t['window']==w)['http_ms'])
    def n(k):return float(r[k])
    print(f"|{names(r['app'])}|{label(r['mode'])}|{n('http_ms'):.1f}|{n('low'):.1f}–{n('high'):.1f}|{n('pct_vs_off'):+.1f}%|{window('first3'):.1f}|{window('last5'):.1f}|{n('ready'):g}|{n('wait_ms'):.1f}|{n('payloads'):g}|")
print('\n## 分请求的后 5 轮表现\n')
print('候选页是根据固定图和通过校验的菜单反推的逻辑集合，包含会被权限判断排除的页面。Contao 从起点和未达到深度上限的输出页取其满足发布、隐藏条件的直接子页面并去重。批量存在性检查只到下一层。这个推算仅适用于该树形 fixture，没有测每个对象实际命中情况。\n')
print('|应用|操作|输出页|推算候选页|Off ms|Adaptive ms|Constant 1 ms|Adaptive 等待 ms|Adaptive 发布对象|')
print('|---|---|---:|---:|---:|---:|---:|---:|---:|')
for r in rows('page-diagnostics'):
    if r['mode']!='adaptive':continue
    def http(m):
        return float(next(t['http_ms'] for t in rows('operations') if t['app']==r['app'] and t['mode']==m and t['operation']==r['operation'] and t['window']=='last5'))
    print(f"|{names(r['app'])}|{r['operation']}|{r['reported_pages']}|{r['native_candidates_inferred'] or '—'}|{http('off'):.1f}|{http('adaptive'):.1f}|{http('adaptive-one'):.1f}|{float(r['last5_wait_ms']):.1f}|{r['last5_published']}|")
