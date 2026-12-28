from emit import *
raw=[];jobs=[]
for v,q in supp_inputs():
    c=v['cell'];r=readback(q)
    for j,w in enumerate(r['windows']):
        raw.append(dict(app=c['app'],dimension=c['dimension'],point=c['point'],repeat=c['repeat'],pid=r['pid'],ordinal=j,phase=w['phase'],protocol_union_ms=w['all_protocol_union_ms'],server_ms=w['server_processing_sum_ms'],exchanges=w['exchanges'],sql_sent=w['sql_sent'],archive_sha256=q['archive_sha']))
assert len(raw)==144
dump('supplemental-workflows.csv',raw)
for f in sorted((Y/'jobs').glob('*/done.json')):
    d=js(f);v=prev.get(d['measurement']);r=prev.get(d['verified'])
    jobs.append(dict(suite='main',app=v['app'],stage=v['stage'],repeat=v['rep'],pid=v['pid'],verified_members=r['verified_members'],sha256=r['sha256']))
for f in sorted((Y/'supplement/closed').glob('*.json')):
    v=js(f);r=prev.get(v['archive']);c=v['cell']
    jobs.append(dict(suite=f.stem.rsplit('-',2)[0],app=c['app'],stage='pilot' if '-pilot-' in f.name else 'main',repeat=c['repeat'],pid=next((a['pid']for a in raw if a['archive_sha256']==r['sha256']),''),verified_members=r['verified_members'],sha256=r['sha256']))
assert len(jobs)==len({x['sha256']for x in jobs})==101
dump('receipts.csv',jobs)
