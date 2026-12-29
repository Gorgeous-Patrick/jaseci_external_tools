"""Merge exactly the 16 affected utilization captures with 108 unaffected cells."""
import sys
from pathlib import Path
from fold import obj, read,write,j,E
def merge(primary,repairs,out):
    out.mkdir()
    before=read(primary/'final.json')
    after=read(repairs/'final.json')
    assert before['passed'] and after['passed'] and len(before['accepted'])==124 and len(after['accepted'])==16
    plan=obj(before['plan'])
    patch=obj(after['plan'])
    assert patch['parent']==j.ref(primary/'final.json')
    assert patch['images']==plan['images']
    correct={r['name']:(r,v)for r,v in zip(patch['schedule'],after['accepted'],strict=True)}
    index=[];history=[]
    for i,(r,v) in enumerate(zip(plan['schedule'],before['accepted'],strict=True)):
        old=obj(v['receipt']);assert old['row']==r
        if r['kind']=='util' and r['mode'].startswith('adaptive'):
            same,new=correct.pop(r['name'])
            assert same==r and obj(new['receipt'])['row']==r and obj(new['receipt'])['complete']
            assert old['complete'] is False
            history.append(dict(index=i,parent=v,replacement=new,reason='Incomplete batch alias provenance'))
            v=dict(new,original_repair_index=new['index'],index=i)
        elif r['kind']=='util':assert old['complete']
        index.append(v)
    assert not correct
    write(out/'final.json',dict(passed=True,plan=before['plan'],patch=after['plan'],accepted=index,history=history,
        sources=[j.ref(p/'final.json')for p in (primary,repairs)]))
if __name__=='__main__':merge(*(E/p for p in sys.argv[1:]))
