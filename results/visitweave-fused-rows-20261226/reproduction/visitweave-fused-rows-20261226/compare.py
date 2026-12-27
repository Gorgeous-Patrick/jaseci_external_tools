"""Fold one accepted process per case and keep the historical three-process means separate."""
import csv,json,statistics,hashlib,sys
from pathlib import Path
D=Path(__file__).resolve().parent
ROOT=D.parents[1]/'project-notes/measurements'
H=ROOT/D.name
Y=ROOT/'visitweave-e2e-native-20261226'
names={'openmrs_concept_set':'OpenMRS','contao_navigation':'Contao','typo3_menu':'TYPO3','jdrive':'JDrive'}
def read(p):return json.loads(p.read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def collect():
    prev={(v['app'],v['mode']):v for v in csv.DictReader((Y/'results/e2e.csv').open())}
    out=[]
    for app,label in names.items():
        for mode in ('off','base','adaptive','adaptive-one'):
            path=H/'accepted'/f'fast-{app}-{mode}.json'
            if not path.is_file():continue
            cap=read(path)
            pt=cap['point']
            assert cap['passed'] and pt['mode']==mode and pt['app']==app
            assert cap['fast'][0]['source']==digest(D/'inline_rows.py')
            old=prev[app,mode]
            evals=cap['workflows'][3:]
            assert len(evals)==8 and all(w['phase']=='evaluation' for w in evals)
            ts=[w['http_ms']for w in evals]
            assert abs(statistics.mean(ts)-pt['e2e_ms'])<1e-6
            result=dict(app=label,mode=mode,old_ms=float(old['e2e_ms']),new_ms=pt['e2e_ms'],
                delta_pct=100*(pt['e2e_ms']/float(old['e2e_ms'])-1),
                minimum=min(ts),maximum=max(ts),**cap['fast'][0]['layout'])
            for k in ['wait_ms','drain_ms','fg','bg','ready','sent','wait_fallback','cancelled','inclusive_starts','block_only','tagged','wait_ready']:
                result['old_'+k]=float(old[k]);result[k]=pt[k]
            pair=path.with_name('stock-'+path.name[5:])
            if pair.exists():
                stock=read(pair)
                assert stock['passed'] and stock['item']==cap['item'] and not stock['fast']
                pre=stock['point']
                result.update(paired_old_ms=pre['e2e_ms'],paired_delta_pct=100*(pt['e2e_ms']/pre['e2e_ms']-1),
                    paired_old_wait_ms=pre['wait_ms'],paired_old_ready=pre['ready'])
            result['receipt']=path.name
            result['sha256']=digest(path)
            out.append(result)
    return out
if __name__=='__main__':
    rows=collect()
    for d in rows:
        print(d['app'],d['mode'],*[round(d[k],2) for k in ('old_ms','new_ms','delta_pct','old_wait_ms','wait_ms','old_ready','ready','direct','legacy')])
    if '--save' in sys.argv:
        assert len(rows)==16 and sum('paired_old_ms' in r for r in rows)==7
        with (H/'comparison.csv').open('x') as f:
            w=csv.DictWriter(f,list(dict.fromkeys(k for d in rows for k in d)));w.writeheader();w.writerows(rows)
