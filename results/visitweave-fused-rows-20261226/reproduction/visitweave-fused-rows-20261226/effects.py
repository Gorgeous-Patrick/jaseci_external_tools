import csv
from compare import H,collect
p={r['process']:r for r in csv.DictReader((H/'protocol-summary.csv').open())}
out=[]
for x in collect():
    tag=x['receipt'][:-5]
    new=p[tag]
    old=p.get(tag.replace('fast-','stock-'))
    if old is None:
        assert not x['direct']
        continue
    v=dict(app=x['app'],mode=x['mode'],exchanges=x['ready'],calls=x['direct'])
    for k in ('http','cpt','out_bytes'):
        a,b=float(old[k]),float(new[k])
        v.update({k+'_old':a,k+'_new':b,k+'_pct':100*(b/a-1)})
    v.update(wait_old=x['paired_old_wait_ms'],wait_new=x['wait_ms'])
    v.update(residual_delta=(v['http_new']-v['http_old'])-(v['cpt_new']-v['cpt_old']))
    print(*[round(k,2) if type(k)==float else k for k in v.values()])
    out.append(v)
assert len(out)==7
with (H/'effects.csv').open('w') as f:
    w=csv.DictWriter(f,list(out[0]))
    w.writeheader();w.writerows(out)
