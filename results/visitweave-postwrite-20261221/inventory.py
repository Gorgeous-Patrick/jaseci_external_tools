"""Export the previous design, excluding all old sample IDs, outcomes and paths."""
import csv
import json
from collections import Counter
from pathlib import Path
from profile_vw import HERE, sha, verify


def export(out):
    evidence=json.loads((HERE/'provenance/preflight.json').read_text())
    assert verify()==evidence['modules']
    inputs=[]
    for item in evidence['inputs']:
        p=Path(item['path'])
        assert sha(p)==item['sha256']
        inputs.append(json.loads(p.read_text()))
    a,b,c=inputs
    cells=Counter()
    for r in a['items']+b['items']:
        cells['primary',r['app'],r.get('kind','e2e'),r['stage'],r.get('mode',r['cell'].get('mode'))]+=1
    for r in c['points']:
        app,k,scale,stage=r['key'].split('-')
        cells['supplement',app,k+'-'+scale,stage,'all']+=r['cells']
    assert sum(cells.values())==1631
    with out.open('x') as f:
        w=csv.writer(f)
        w.writerow(('suite','app','experiment','stage','arm','planned_processes'))
        for k,v in sorted(cells.items()):w.writerow((*k,v))


if __name__=='__main__':
    export(HERE/'scope.csv')
