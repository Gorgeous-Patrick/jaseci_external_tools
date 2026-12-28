"""Rebind the exact 21 workload inputs and schedules. Never import old timing results."""
import os,sys,subprocess,hashlib,csv,json
from pathlib import Path
F=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(F))
import phases_s2 as ph,binding as b,protocol_fresh
from batch_v3 import read,ref,check,H,M,W,REV,RT
os.umask(0o077)
def freeze():
    assert subprocess.check_output(['git','-C',str(W/'jac-ttg'),'rev-parse','HEAD'],text=True).strip()==REV
    sizes=list(csv.DictReader((H/'workloads.csv').open()))
    assert len(sizes)==21 and len({r['database_id'] for r in sizes})==19 and all(5e9<=int(r['database_bytes'])<=10e9 for r in sizes)
    snapshot=ref(RT/'files.json')
    assert len(check(snapshot))==2307
    ph.verify(check(snapshot))
    old=M/'visitweave-full-20261227b'
    selected=W/'project-notes/checkpoints/20261227-single-transaction/selection.json'
    assert read(selected)['source_manifest_sha256']==snapshot['sha256']
    for name in ('wire_record','root_txn','scalar_wire','packed','declared_install'):
        f=F/(name+'.py')
        assert f.read_bytes()==(F.parent/'visitweave-menu-single-20261227'/f.name).read_bytes().replace(b'20261227b',b'20261228')
    fixed=[f for f in (H/'field_set/capture').rglob('*') if f.is_file() and f.name in ('server.jac','native_suite.py','views.json','catalog.json','fixture.json','version.json','expected.json')]
    assert len(fixed)==13
    for a in ('typo3_menu','departments'):
        src=H/'field_set/capture'/a/'formal-fixture-app'
        for name in ['native_suite.py','dataset/fixture.json','expected.json','server.jac']:
            assert (src/name).read_bytes()==(RT.parent/'field_set/capture'/a/'formal-fixture-app'/name).read_bytes()
        catalog=read(src.parent/'catalog.json')
        original=read(RT.parent/'field_set/capture'/a/'catalog.json')
        assert catalog==dict(original,source=str(src/'server.jac'))
    fixed.extend([f for f in (H/'menus/analysis').rglob('*.js') if f.is_file()])
    fixed.extend([F/'terminal_observer.py',F/'menu_projection_probe.py',selected,H/'case-ids.json',RT/'auth-source.json'])
    assert (old/'workloads.csv').read_bytes()==(H/'workloads.csv').read_bytes()
    plans=[]
    for i,n in enumerate(['e2e17-v4.json','remaining-v5.json']):
        s=read(old/n)
        ph.verify(s['sources'])
        assert len(s['items'])==(272,753)[i]
        for x in s['items']:check(x['parent'])
        local=[*fixed,*b.SOURCES,*[F/f for f in ('batch_v3.py','phases_s2.py','fresh.py','roll.py','menu_current.py','corrected.py','combined_shapes.py','util_joined.py','graph_current.py','js_wire.py','inline_demands.py')],Path(__file__),H/'menus/large-binding.json',H/'menus/capture/version.json',H/'erp/compiled.json']
        s['sources']=list({x['path']:x for x in s['sources']+[ref(f)for f in local]+[ref(old/n)]}.values())
        ph.verify(s['sources'])
        s.update(commit=REV,flags=dict(s['flags'],owner_only=True,inline_rows=True,pair=b.ARM,request_reader=True,single_query=True,client_edge_order=True,directed_only=False,root_txn_readonly=True,origin_cache=False,field_set_menus=True,packed_wire=True),workloads=ref(H/'workloads.csv'),protocol_restore=protocol_fresh.NAME,restore=ph.NAME)
        s['runtime' if i else 'snapshot']=snapshot
        if i:
            # Distinct input bindings for DB time versus the RW/E2E measurements.
            for item in s['items']:
                if item['kind']=='external' and ph.RWAPPS.get(item['app'],item['app']) in ('jdrive','openfga_check'):
                    item['protocol_restore']=protocol_fresh.NAME
        plans.append((n,s))
    for n,s in plans:
        print(n,len(s['items']),len(s['sources']),s['commit'],s['flags'])
        if '--save' in sys.argv:
            if (H/n).exists():assert read(H/n)==s
            else:ph.write(H/n,s)
if __name__=='__main__':freeze()
