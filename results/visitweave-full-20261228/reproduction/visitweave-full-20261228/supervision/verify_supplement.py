"""Verify analytic cells against individual workflow windows and same-round reuses."""
from pathlib import Path
import csv,math,statistics
from collections import Counter,defaultdict

if not __debug__:raise SystemExit('Run without -O')
root=Path(__file__).resolve().parent.parent

def rows(name):
    with (root/name).open(newline='') as f:return list(csv.DictReader(f))

def equal(a,b):
    assert math.isclose(float(a),float(b),abs_tol=1e-7,rel_tol=1e-9),(a,b)

def key(r):
    return (r['app'],r['dimension'],int(r['point']),r['arm'],int(r['repeat']))

db='dbridge_manual_reproduction'
base=rows('supplemental/process.csv')
extra=rows('dbridge/supplemental-process.csv')
points={key(r):r for r in base+extra}
assert len(points)==486 and len(base)==405
assert Counter(r['source'] for r in extra)==dict(fresh_dbridge=24,alias_unchanged_sequelize=54,main_first_three_evaluations=3)
assert len({r['archive_sha256'] for r in points.values()})==432
apps={'jdrive','openmrs_concept_set','openfga_check'}
arms={'sequelize_original','reformulator','jac-off','jac-adaptive-wait','jac-adaptive-one-wait',db}
assert {k[0]for k in points}==apps and {k[3]for k in points}==arms
for app in apps:
    for dim,x in [('database_total',[5250000000,6500000000,9500000000]),('rtt',[0,1,3]),('request_scale',[256,1024,4096] if app=='jdrive' else [63,255,1023])]:
        for pt in x:
            rs=[points[app,dim,pt,m,i]for m in arms for i in range(3)]
            assert len({r['actual_bytes'] for r in rs})==1
for r in base:
    assert int(r['evaluation_count'])==3
    assert int(r['available_evaluation_count'])==(8 if int(r['reused']) else 3)
    assert not any(float(r[x])for x in ('missing_durations','sql_error','sql_skipped'))
    equal(r['exchanges'],float(r['foreground_exchanges'])+float(r['background_exchanges']))
    equal(r['sql_sent'],r['sql_completed'])
for r in extra:
    a,d,p,m,i=key(r)
    if a!='openmrs_concept_set':
        parent=points[a,d,p,'sequelize_original',i]
        assert r['source']=='alias_unchanged_sequelize' and r['archive_sha256']==parent['archive_sha256']
main=defaultdict(list)
for r in rows('measurements/protocol-workflows.csv'):
    if r['phase']=='evaluation' and int(r['workflow_index']) in (3,4,5):
        main[r['archive_sha256']].append(r)
fresh=defaultdict(list)
for r in rows('supplemental/workflows.csv'):
    fresh[r['archive_sha256']].append(r)
for r in rows('dbridge/supplemental-workflows.csv'):
    fresh[r['archive_sha256']].append(r)
assert len(fresh)==384
for g in fresh.values():
    assert [r['phase']for r in g]==['cold']+['warmup']*2+['evaluation']*3
for k,r in points.items():
    a,d,p,m,i=k
    arc=r['archive_sha256']
    if d=='database_total' and p==6500000000:
        vals=main[arc]
        assert len(vals)==3
        assert all(q['app']==a and int(q['repeat'])==i and q['arm']==('dbridge' if m==db and a=='openmrs_concept_set' else 'sequelize_original' if m==db else m) for q in vals)
        fields=['cpt_ms','pg_ms','exchanges']
    else:
        vals=fresh[arc][3:]
        fields=['protocol_union_ms','server_ms','exchanges']
        assert all(q['app']==a and q['dimension']==d and int(q['point'])==p and int(q['repeat'])==i for q in vals)
    for metric,field in zip(['protocol_union_ms','server_ms','exchanges'],fields):
        equal(r[metric],statistics.fmean(float(q[field]) for q in vals))
probes=rows('supplemental/probes.csv')
db_probes=rows('dbridge/probes.csv')
assert len(probes)==len({key(r) for r in probes})==135
assert len(db_probes)==len({(r['point'],r['repeat'])for r in db_probes})==9
for r in probes+db_probes:
    assert float(r['before_ms'])>0 and float(r['after_ms'])>0
    if 'arm' in r:
        assert r['archive_sha256']==points[key(r)]['archive_sha256']
        assert int(r['foreground'])>0
        if float(points[key(r)]['background_exchanges'])>0:assert int(r['background'])>0
print('Verified 162 six-arm groups, 486 process entries, 384 fresh main processes, 144 RTT probe pairs')
