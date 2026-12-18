from study import *
def freeze():
    chosen=[read(p) for p in D.glob('*/formal-cell-pilot*/summary.json') if read(p)['passed']]
    assert len(chosen)==4 and {r['cell']['app'] for r in chosen}==set(apps)
    high=max(op['http_ms'] for c in chosen for w in c['workflows'] for op in w['business_requests'])
    high_s=max(r['elapsed']for r in map(json.loads,(D/'events.jsonl').read_text().splitlines()) if 'accepted' in r)
    src=set([F/'jac_side.py',F/'js/admin.js',G/'analyze_cell.py',G/'protocol_observer.py',j.ACCEPTED/'run.py',j.ACCEPTED/'serve.py',j.ACCEPTED/'catalog.py',j.EXEC/'formal_server.py',Path(mc.__file__),D/'dbtime.json',D/'remote/reservation.json'])
    src.update(W.glob('*.py'))
    ports=R/'jaseci_external_tools/conditional_candidate_ports'
    for ext in ['*.py','*.jac']:src.update(ports.rglob(ext))
    for a in apps:
        src.update(D/a/n for n in ['catalog.json','case.json','formal-fixture-app/server.jac','formal-fixture-app/native_suite.py','formal-fixture-app/dataset/fixture.json','formal-fixture-app/expected.json'])
    v=read(D/'dbtime.json')
    for mod in v['observer_installers']:
        src.add(next(Path(p)/(mod['module']+'.py') for p in v['python_paths']if (Path(p)/(mod['module']+'.py')).exists()))
    source=[j.ref(p)for p in sorted(src)]+[v['source_freeze'],v['metrics_source']]+read(v['source_freeze']['path'])['files']
    for x in source:assert j.ref(x['path'])['sha256']==x['sha256'],x['path']
    plan=dict(source=source,host='clarity3',postgres='clarity1:55436',apps=apps,modes=modes,
              stages=['e2e','dbtime'],repeats=3,cold=1,warmup=2,evaluation=8,scale='moderate',seed=42,cell_count=96,
              mode_order='cyclic app index + repeat',pilot_http_max_ms=high,pilot_cell_max_s=high_s,
              timeout_s=max(15,math.ceil(high/1000*20)),cell_timeout_s=max(120,math.ceil(high_s*12)),disk_free_floor_gib=3,
              criterion='All responses and states pass. Preserve exact line 28 WooCommerce unresolved job failures as diagnostics with separate mechanism flag. No other errors accepted.')
    print(write(D/'plan.json',plan),len(source))
if __name__=='__main__':freeze()
