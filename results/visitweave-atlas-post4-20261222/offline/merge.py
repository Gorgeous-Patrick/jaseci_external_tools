"""Compose the checked post4 dataset by replacing the entire 58-cell Atlas slice."""
import sys,os,hashlib,json,csv,gzip,shutil,runpy,subprocess,math
from pathlib import Path
from collections import Counter
X=Path(__file__).resolve().parents[1]
R=X.parents[1];V=R/'project-notes/measurements'
B=X.parent/'visitweave-full-post4-20261221'
OLD=V/B.name;NEW=V/X.name;TARGET=NEW/'merged'
def read(p):
    b=p.read_bytes()
    return json.loads(gzip.decompress(b) if p.suffix=='.gz' else b)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def cp(p,q):
    q.parent.mkdir(parents=True,exist_ok=True)
    if not q.exists():shutil.copyfile(p,q)
    assert sha(p)==sha(q),q
def write(p,v):
    s=json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n'
    if p.exists():assert s==p.read_text(),p
    else:p.write_text(s)
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def join(tag):
    assert read(NEW/f'exit-{tag}')==0
    st=read(NEW/f'final-{tag}.json')
    assert st['pg_status']==3 and not st['pidfile_exists']
    src=NEW/f'source-{tag}.sha256'
    subprocess.run(['sha256sum','-c','--quiet',src],cwd=X,check=True)
    TARGET.mkdir(exist_ok=True)
    for p in ['workloads.csv','case-ids.json','audit-p2.log','replay-01.log','chain-p3.log','chain-p3.exit','source-p3.sha256','supp-fold-p3.log','OVERVIEW-zh.md']:
        cp(OLD/p,TARGET/p)
    for p in ['usage-inline-v1','deep_protocol','count-review']:
        for f in (OLD/p).glob('*'):
            if f.is_file() and 'atlas_lineage' not in f.name:cp(f,TARGET/p/f.name)
    keys=set()
    for n in ['e2e17-v4.json','remaining-v5.json']:
        old=read(OLD/n);new=read(NEW/n)
        assert [i for i in old['items'] if i['app']=='atlas_lineage']==new['items']
        assert new['parent_schedule']['sha256']==sha(OLD/n)
        for r in new['sources']:
            assert sha(Path(r['path']))==r['sha256']
        keys.update(i['key'] for i in new['items'])
        cp(OLD/n,TARGET/n)
    assert len(keys)==58
    sources=[]
    for folder,pattern in [('accepted','*.json'),('other-v2','*.json.gz')]:
        oldfiles={p.name:p for p in (OLD/folder).glob(pattern)}
        newfiles={p.name:p for p in (NEW/folder).glob(pattern)}
        assert set(newfiles)=={k for k in oldfiles if 'atlas_lineage' in k}
        for k,p in oldfiles.items():
            if k in newfiles:
                f=newfiles[k];a,b=read(f),read(p);key=a['item']['key']
                assert a['passed'] and a['item']==b['item'] and a['archive']!=b['archive'] and key in keys
                keys.remove(key)
                if a['item'].get('kind')=='util':assert a['complete']
                if a['item'].get('kind')=='counts':
                    assert a['graph']['vector']==b['graph']['vector'] and a['graph']['seq']==b['graph']['seq'] and a['graph']['plan']==b['graph']['plan']
                sources.append(dict(key=key,old=b['archive'],new=a['archive'],receipt=sha(f)))
            else:f=p
            cp(f,TARGET/folder/k)
    assert not keys
    for f in (OLD/'review_protocol').glob('*.json.gz'):
        if 'atlas_lineage' not in f.name:cp(f,TARGET/'review_protocol'/f.name)
    write(TARGET/'atlas-substitution.json',dict(prior=sha(OLD/'results-s4/complete.json'),source=sha(src),date=(NEW/f'end-{tag}').read_text().strip(),new=58,retained=967,rows=sources))
def setup():
    sys.path[:0]=[str(X),str(B)]
    import phases_s2 as ph
    ph.H=TARGET
    # Use the original analysis with the new cell records and projection recognizer.
    import results_checked as mod
    assert Path(mod.__file__).parent==B and mod.H==TARGET
    return mod
def audit():
    mod=setup()
    from audit_checked import reconcile
    rr=reconcile()
    assert len(rr)==1025 and len([r for r in rr if r['app']=='atlas_lineage'])==58
    prior={r['key']:r['archive_sha'] for r in rows(OLD/'audit-checked.csv')}
    assert all((prior[r['key']]!=r['archive_sha'])==(r['app']=='atlas_lineage') for r in rr)
    dest=TARGET/'audit-checked.csv'
    if not dest.exists():mod.csvfile(dest,rr)
    print('archive receipts',len(rr),Counter((r['kind'],r['stage']) for r in rr if r['app']=='atlas_lineage'))
def replay():
    setup()
    runpy.run_path(str(X/'replay_protocol.py'),run_name='__main__')
def fold():
    mod=setup()
    target=TARGET/'results-s4'
    mod.fold(target)
    for p in target.rglob('*.csv'):
        def other(q):return [r for r in rows(q) if r['app']!='atlas_lineage']
        assert other(p)==other(OLD/p.relative_to(TARGET)),p
    print('unchanged non-Atlas rows verified')
def charts():
    os.environ['MPLCONFIGDIR']=str(OLD/'mpl')
    setup()
    import charts,report_checked
    charts.main(TARGET/'results-s4',TARGET/'charts-v1')
    dest=TARGET/'report-v2'
    report_checked.report(TARGET/'results-s4',TARGET/'charts-v1',dest)
    p=dest/'REPORT-zh.md'
    t=p.read_text().replace('大号完整实验 · post4','大号完整实验 · post4 与 Atlas 联合读取补测')
    t=t.replace('四个 Jac 模式采用同一个实验原型','每个应用的四个 Jac 模式采用相同的运行时版本').replace('需要读取边对象的后台查询保留两阶段路径。','Atlas 的 58 个单元全部重测，包含原生 Jac、三种 VW、Sequelize 和 Reformulator。Atlas 的 Jac 采用 post4 加 edge21，符合条件的显式边访问同时返回边和节点，混合规则和 edge probe 保留回退。其余 967 个单元沿用原 post4 数据。')
    t=t.replace('所有本轮计时重新采集。','Atlas 的全部计时由补测替换，其他应用不变。')
    p.write_text(t)
if __name__=='__main__':
    assert __debug__
    for step in sys.argv[1:]:
        if step.startswith('join:'):join(step.split(':')[1])
        else:dict(audit=audit,replay=replay,fold=fold,charts=charts)[step]()
