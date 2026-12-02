"""Freeze one fixed inventory and runnable per-case stages; never copy runtime trees or secrets."""
import argparse,hashlib,json,shutil,sys
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1];E=ROOT/'project-notes/measurements/ttg-deep-remote-20261202'
sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
def read(p):return json.loads(Path(p).read_text())
def ref(p):p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def write(p,v):Path(p).write_text(json.dumps(v,indent=2)+'\n')
def checked(r):assert ref(r['path'])==r;return Path(r['path'])
def build(output,carry=None):
    from deep_visit_suite import catalog,make_fixture
    from deep_visit_tpch.adapter import catalog as tpch_catalog
    output=Path(output).resolve();assert output.is_relative_to(E)and not output.exists();output.mkdir(parents=True)
    prior_path=ROOT/'project-notes/measurements/ttg-recipe-no-setup-off-20261202/plan.json';prior=read(prior_path)
    roots={};runtimes={}
    for mode,key in [('off','off'),('conservative','before'),('four_removed','fixed')]:
        runtimes[mode]=prior['runtimes'][key]
        for kind in('clean','overlay'):checked(runtimes[mode][kind])
        roots[mode]=read(runtimes[mode]['overlay']['path'])['root']
    apps_manifest=ROOT/'project-notes/measurements/ttg-deep-apps-20261202/checkpoint-v2/manifest.json'
    tpch_manifest=ROOT/'project-notes/measurements/ttg-deep-tpch-20261202/source-checkpoint-v3/manifest.json'
    integrity=ROOT/'project-notes/measurements/ttg-deep-tpch-20261202/fixture-integrity-v1.json'
    assert read(apps_manifest)['passed'];assert apps_manifest.exists()and tpch_manifest.exists()and integrity.exists()
    files={}
    def bind(p):
        p=Path(p).resolve();assert p.is_file();assert 'secret'not in p.name and 'private-contexts'not in p.parts
        files[str(p)]=ref(p)['sha256']
    # Complete effective runtime maps, actual files checked by SourceGuard once at stage start/end.
    for selected in runtimes.values():
        for item in selected.values():
            p=checked(item);bind(p);m=read(p);root=Path(m['root'])
            for name,digest in m['files'].items():
                file=root/name
                if str(file)in files:assert files[str(file)]==digest
                files[str(file)]=digest
    for p in sorted(OWN.glob('*.py')):bind(p)
    # These exact packages own all generated app/native provisioning/oracles/fixtures.
    for package in('deep_visit_suite','deep_visit_tpch'):
        for p in sorted((ROOT/'jaseci_external_tools'/package).rglob('*')):
            if p.is_file()and '__pycache__'not in p.parts:bind(p)
    # Reused observer/driver accounting transitive sources, not old workload/corpus gates.
    borrowed={
      'ttg-background-batching-performance-20261117':['serve.py','batch_probe.py','batch_gil.py','accounting.py'],
      'ttg-background-pushdown-portfolio-performance-20261115':['compact_observer.py'],
      'ttg-background-pushdown-performance-20261115':['background_observer.py'],
      'ttg-continuation-performance':['runtime.sh','continuation_probe.py','control_server.py','http_observer.py','sql_reconciliation.py','intervals.py'],
      'ttg-littlex-freethreaded':['python.sh','sitecustomize.py','python/cpython-3.14.6+freethreaded-linux-x86_64-gnu/bin/python3.14']}
    # serve imports background_observer from the portfolio path if present there; bind effective symlink target too.
    for dirname,names in borrowed.items():
        for name in names:bind(ROOT/'reproduction'/dirname/name)
    for name in('background_observer.py',):
        p=ROOT/'reproduction/ttg-background-pushdown-portfolio-performance-20261115'/name
        if p.exists():bind(p)
    for p in(apps_manifest,tpch_manifest,integrity,E/'remote-reservation-v1.json',E/'connection-v1.json',E/'known_hosts'):bind(p)
    cases=[]
    for app in catalog():
        for scale in('moderate','larger'):
            fixture=make_fixture(app['app'],scale,42);key=app['app']+'-'+scale
            cases.append(dict(key=key,case_id=app['app'],family='deep',app=app['app'],scale=scale,fixture_key=key,status='planned',HTTP_requests=3,fixture_metadata=fixture['metadata']))
    for scale in('sf0001','sf001'):
        for q in tpch_catalog():
            key=q['case_id'].replace('/','-')+'-'+scale
            cases.append(dict(key=key,case_id=q['case_id'],family='tpch',app='tpch',scale=scale,fixture_key='tpch-'+scale,
                status='invalid_fixture'if scale=='sf0001'else'planned',HTTP_requests=1,
                reason='Exact pinned sf0001 has100 duplicate PartSupp primary-key excess; no dedup/loader waiver'if scale=='sf0001'else None))
    inventory=[dict(case_key=c['key'],variant=v,status=c['status'],n=0,timing=None)for c in cases for v in('off','conservative','four_removed')]
    plan=dict(kind='deep-local-remote-v1',cases=cases,inventory=inventory,files=files,cache=prior['cache'],runtimes=runtimes,runtime_roots=roots,
        remote_owner=read(E/'remote-reservation-v1.json')['owner'],parent_runtime_plan=ref(prior_path),app_checkpoint=ref(apps_manifest),tpch_checkpoint=ref(tpch_manifest),fixture_integrity=ref(integrity),
        schedule=dict(correctness='3variants per valid case, fresh template clones',primary='1excludedwarm+5measured per variant; rotated off/conservative/four_removed by repeat; invalid66 cells n0/null'),
        counts=dict(case_scale_units=64,all_variant_cells=192,invalid_fixture_cells=66,valid_cells=126,correctness=126,excluded_warmup=126,measured=630,primary=756),
        timeouts=dict(setup_HTTP_seconds=1800,business_HTTP_seconds=300,server_start_seconds=300,post_HTTP_drain_seconds=60),
        terminal_policy=dict(business_failure_or_timeout='Retain failed DB/raw; clean owned stop before next independent variant/case; no pooling/retry',infrastructure_or_integrity='Stop stage immediately, preserve all evidence'),
        guards=dict(local_start_bytes=3*1024**3,local_between_bytes=2560*1024**2,local_active_bytes=2*1024**3,remote_start_bytes=10*1024**3,remote_between_bytes=8*1024**3,remote_active_bytes=6*1024**3),
        reset=dict(template='Off setup/import+fullstate+ANALYZE once per fixture, private actor token0600',sample='active0 template -> fresh DB clone -> fullpreverify+ANALYZE -> stopJac/PG -> startPG/newPID -> startJac -> business WITHOUTpreinspect -> postverify/apprestartverify',OS_cache_cleared=False,Jac='LOCAL',PG='REMOTE dedicated loopback via SSH; SCRAM'),
        capture=dict(SQL='Literal SENT/statuses vs actual wire send/Sync/Ready cycles; no Bind values/TCPpacket claim',HTTP='Bodyread response clock, drain separate, first/later vector',experimental_four_removed='Only fourworkerstatements removed; BEGIN+foregroundexport retained; NOT concurrent snapshot-equivalence claim'),
        capacity=dict(local_free_at_build=shutil.disk_usage(ROOT).free,forecast='Per-fixture correctness retention and remote pg_database_size receipts required before formal stages; shared state store and lossless closed traces; no fullruntime copies'),
        secret_policy='pg-secret.json, private actor contexts excluded from files/seals/export/package; contents NOT hashed')
    if carry:
        carry=Path(carry).resolve();binding=read(carry);assert binding['passed']and not binding['timing_carry']
        bind(carry);plan['correctness_carry']=binding['correctness_carry'];plan['carry_verification']=ref(carry)
        plan['template_registry']=str(E/'template-registry-v5.json')
        plan['template_root']=str(E/'templates-v5');plan['private_context_root']=str(E/'private-contexts-v5')
    write(output/'plan.json',plan);write(output/'inventory.json',inventory)
    if carry:
        registry=read(checked(binding['inherited_templates']))
        for value in registry.values():value['carry_to_plan']=ref(output/'plan.json')
        target=Path(plan['template_registry']);assert not target.exists();write(target,registry)
    print(json.dumps(dict(passed=True,plan=ref(output/'plan.json'),source_files=len(files),counts=plan['counts'])),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--carry',type=Path);a=p.parse_args();build(a.output,a.carry)
