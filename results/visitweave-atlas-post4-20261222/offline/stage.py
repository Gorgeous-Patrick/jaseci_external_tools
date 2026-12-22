"""Rebuild the existing paper data contract without changing plotting code."""
from merge import *
P=Path('/home/baichuan/TTG-VLDB')
A=TARGET/'paper-stage1'
E=A/'evidence'; L=E/'current-large-db'; F=A/'figures'
MF=Path('evidence/current-four-figures-manifest.json')
CM=Path('evidence/current-large-db/combined/manifest.json')
os.environ.update(MPLCONFIGDIR=str(NEW/'mpl'),MPLBACKEND='Agg',OPENBLAS_NUM_THREADS='1')
def export():
    mod=setup()
    mod.Z=B
    sys.argv=[str(B/'paper_export.py'),str(A)]
    runpy.run_path(sys.argv[0],run_name='__main__')
    for name in ('supplemental',):
        shutil.copytree(P/L.relative_to(A)/name,L/name)
    for k in read(P/CM)['sha256']:
        if k.startswith('figures/'):cp(P/k,A/k)
    (A/'sections').mkdir(exist_ok=True)
    old=rows(P/L.relative_to(A)/'combined/results.csv')
    new=rows(L/'combined/results.csv')
    assert len(new)==len(old)==126
    for r,t in zip(old,new,strict=True):
        assert (r['app'],r['arm'])==(t['app'],t['arm'])
        if r['app']!='atlas_lineage':assert r==t,(r['app'],r['arm'])
    write(TARGET/'art-inputs.json',{k:sha(P/k) for k in read(P/CM)['sha256']})
def render():
    todo=['plot_current_results','plot_estimator_ablation','plot_large_db_time','plot_database_exchanges','generate_e2e_table']
    if sha(E/'current-prefetch-utilization.csv')!=sha(P/'evidence/current-prefetch-utilization.csv'):
        todo.append('plot_prefetch_utilization')
    def plot(root,name):
        opt=['--e2e-only'] if name=='plot_current_results' else []
        subprocess.run([sys.executable,'-B','scripts/'+name+'.py',*opt],cwd=root,check=True)
    # Confirm that the current paper scripts reproduce the pre-existing visuals.
    base=TARGET/'old-render'
    for part in ['sections','figures']:(base/part).mkdir(parents=True,exist_ok=True)
    for p in (A/'scripts').glob('*.py'):
        assert sha(P/'scripts'/p.name)==sha(p)
        cp(p,base/'scripts'/p.name)
    for p in (P/'evidence').glob('current-*'):
        if p.is_file() and p.suffix in ('.csv','.json'):cp(p,base/'evidence'/p.name)
    usage=Path('evidence/current-large-db/results/usage-eval-workflows.csv')
    cp(P/usage,base/usage)
    for name in todo:
        plot(base,name)
        plot(A,name)
    for f in (base/'figures').glob('*.png'):
        p=P/'figures'/f.name
        assert sha(p)==sha(f),('changed paper figure',p)
        if sha(F/f.name)==sha(p):
            for ext in ['.svg','.pdf']:shutil.copyfile(p.with_suffix(ext),(F/f.name).with_suffix(ext))
    table=Path('sections/e2e-workflows-table.tex')
    assert sha(P/table)==sha(base/table)
    for a,b in zip((P/table).read_text().splitlines(),(A/table).read_text().splitlines(),strict=True):
        assert a==b or 'ATL ' in a or 'Geometric mean' in a,(a,b)
def supplement():
    sub=L/'atlas-edge'
    for pat in ('*.py','prototype/*.py','edge21/*.py','edge21/edge.patch','offline/*.py','provenance/results.sha256'):
        for f in X.glob(pat):cp(f,sub/'reproduction'/f.relative_to(X))
    for name in ('REPORT-zh.md','comparison.csv','requests.csv','merged.patch','source-e1.sha256','progress.jsonl','preflight/preflight.json','e2e-e1.log','remaining-e1.log','exit-e1'):
        cp(NEW/name,sub/name)
    cp(TARGET/'atlas-substitution.json',sub/'atlas-substitution.json')
    write(sub/'provenance.json',dict(
        source=sha(NEW/'source-e1.sha256'),base=read(NEW/'remaining-v5.json')['commit'],
        plan={n:sha(NEW/n)for n in ('e2e17-v4.json','remaining-v5.json')},
        pg_stopped=read(NEW/'final-e1.json')['pg_status']==3,
        restored_bytes=6499735231,archive_rows=58,other_rows=967))
def finish():
    for k,h in read(TARGET/'art-inputs.json').items():assert sha(P/k)==h,k
    for p in (A/'scripts').glob('*.py'):assert sha(P/'scripts'/p.name)==sha(p)
    source=B/'paper_finish.py'
    s=source.read_text()
    def change(x,y):
        nonlocal s
        assert s.count(x)==1,x
        s=s.replace(x,y)
    change("H=Z.parents[1]/'project-notes/measurements/visitweave-full-post4-20261221'",'H=Path('+repr(str(TARGET))+')')
    # Preserve untouched evidence charts including supplemental, even when the working paper's style has changed.
    change("    cp(f,L/'charts'/f.name)", """    if sha(f)==sha(P/'figures'/f.name):
        cp(P/'evidence/current-large-db/charts'/f.name,L/'charts'/f.name)
        continue
    cp(f,L/'charts'/f.name)""")
    change('## 版本与采集','''## 版本与采集

[Atlas 补测](atlas-edge/REPORT-zh.md)覆盖该应用的 58 个单元，使用原 6.50 GB 镜像。Atlas 四种 Jac 模式共同启用 post4 加 edge21，允许满足条件的 typed edge visit 在同一条数据语句中读取路径、节点和边。JS 两组同期重测。其他 967 个单元及补充实验沿用原归档。下文的 post4 说明为共同基线。补测代码与归档替换清单见 [代码](atlas-edge/reproduction/)和[逐项映射](atlas-edge/atlas-substitution.json)。
''')
    change('所有速度数据保持原始采集。','[Atlas 补测](atlas-edge/REPORT-zh.md)已替换 Atlas 的速度、计数与利用率，其他应用的测量不变。')
    change("js(L/'coverage.json',cov)", """status.update(runtime='dd5985001 + post4, Atlas only + edge21, capacity 16384',atlas_retest=dict(cells=58,retained=967,proof='atlas-edge/provenance.json'))
js(L/'coverage.json',cov)""")
    change("def info(f):return dict(", """for oldfile in prev['files']:
    name=oldfile['path']
    if not (A/name).is_file():
        assert name.startswith('evidence/current-large-db/charts/'),name
        cp(P/name,A/name)
def info(f):return dict(""")
    sys.argv=[str(source),str(A)]
    exec(compile(s,str(source),'exec'),{'__file__':str(source),'__name__':'__main__'})
    d=read(TARGET/'paper-targets.json')
    assert not d['archive_previous_outputs']
    for c in d['changes']:
        path=c['path']
        assert not path.startswith('scripts/') and 'supplemental/' not in path and 'sensitivity-' not in path,path
    print(Counter(p['path'].split('/')[0] for p in d['changes']))
if __name__=='__main__':
    assert __debug__
    for step in sys.argv[1:]:
        dict(export=export,render=render,supplement=supplement,finish=finish)[step]()
