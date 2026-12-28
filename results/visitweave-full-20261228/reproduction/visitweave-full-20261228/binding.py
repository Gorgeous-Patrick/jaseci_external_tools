"""Load the exact ATL+post4 entry; isolate experiment-owned scripts and RAM."""
from pathlib import Path
import importlib.util,sys
Z=Path(__file__).resolve().parent
A=Z.parent/'visitweave-atlas-post4-20261222'
spec=importlib.util.spec_from_file_location('_frozen_atlas_entry',A/'binding.py')
entry=importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)
sys.path.remove(str(A))
sys.path.insert(0,str(Z))
RT=entry.RT
SOURCES=[Path(__file__),*entry.SOURCES]
STAGE=Path('/dev/shm')/(Z.name+'-primary')
OVERLAYS=[Z/(n+'.py') for n in ('vw_e2e_install','key_shape','reuse_rows','native_checkpoint')]
SOURCES.extend(OVERLAYS)
def bind(v,h,mode=None):
    w=entry.bind(v,h)
    w['python_paths'].insert(0,str(Z))
    w['observer_installers'].append(dict(module='vw_e2e_install'))
    if mode in ('base','jac-base-wait'):
        w['observer_installers'].append(dict(module='native_checkpoint'))
    return w

OWNER=Z.parent/'visitweave-owner-only-20261227'
INLINE=Z.parent/'visitweave-fused-rows-20261226'
PAIR=Z.parent/'visitweave-pair-sort-20261227'
R=Z.parents[1]/'jac-ttg/jac/jaclang/runtime'
RT=Z.parents[1]/'project-notes/measurements'/'visitweave-menu-single-20261227'/'snapshot'
ARM='both'
SOURCES.extend([RT/'files.json',OWNER/'policy_check.py',INLINE/'inline_rows.py',
    *[PAIR/f for f in ('pair_overlay.py','project_pair.py','pair_lane.py','q_metrics.py','packet_buffer.py','simple_pair.py','request_lane.py','freeze.py')],
    *[R/f for f in ('ttg_call_hops.py','ttg_flat_pair.py','ttg_ordered_pair.py','ttg_recursive_call_sql.py')]])
core_bind=bind
def bind(v,h,mode=None):
    w=core_bind(v,h,mode)
    old=w['environment']['TTG_RUNTIME_SOURCE']
    w['environment']['TTG_RUNTIME_SOURCE']=str(RT)
    w['overlay_base_commit']=w['runtime_source_commit']
    w['runtime_source_commit']=w['visitweave_commit']='c470832bff05c1cea1294c201362fc83bbcf8a65'
    w.update(source_freeze=entry.profile.ref(RT/'files.json'),runtime_worktree='owner_only, inline_rows, Base '+ARM+' + '+w['runtime_worktree'])
    w['python_paths']=[x.replace(old,str(RT)) for x in w['python_paths']]+[str(OWNER),str(INLINE)]
    step,=[x for x in w['observer_installers'] if x['module']=='runtime_check']
    step['module']='policy_check'
    w['observer_installers'].append(dict(module='inline_rows'))
    if mode in ('base','jac-base-wait'):
        w['python_paths'].append(str(PAIR))
        w['observer_installers'].append(dict(module='pair_overlay'))
        w['environment'].update(VW_PAIR_ARM=ARM,VW_SIMPLE_PAIR='1',VW_REQUEST_LANE='1',VW_RECV_BUFFER='0',VW_EDGE_CONTRACT='generic')
        if 'metrics_source' in w:
            assert w['metrics_source']['sha256']=='f8318424ff5d208faefa161c5c075a6ea6e5d1e9743f9dce6196bb002530f825'
            w['metrics_source']=entry.profile.ref(PAIR/'q_metrics.py')
    return w

def verify_business(work,mode):
    """Verify what actually loaded, after the measured process has exited."""
    import json
    def receipt(key):
        path,=work.rglob(key+'.json')
        return json.loads(path.read_bytes())
    assert receipt('policy-check')==dict(policy='owner_only',root=str(RT),sha=entry.profile.sha(RT/'files.json'))
    assert receipt('fast-proof')['source']==entry.profile.sha(INLINE/'inline_rows.py')
    assert receipt('e2e-overlay')['keys']
    use=mode in ('base','jac-base-wait')
    assert len(list(work.rglob('skip-proof.json')))==int(use)
    assert len(list(work.rglob('flat-proof.json')))==int(use)
    if use:
        assert receipt('skip-proof')['sha']==entry.profile.sha(Z/'native_checkpoint.py')
        p=receipt('flat-proof')
        assert p['arm']==ARM and p['leased'] and not p['directed'] and not p['outstanding']
        counts=p['usage']
        assert counts.get('begin',0)==counts.get('cleanup',0) and not counts.get('abort') and not counts.get('cleanup_error')
        assert p['stats'].get('simple',0)<=counts.get('reuse',0)
        for n,d in p['sources'].items():
            assert entry.profile.sha((R if n.startswith('ttg_') else PAIR)/n)==d
        assert p['stats']['decoded']+p['stats']['rejected']==p['stats']['selected']

# CURRENT = 20261227-single-transaction. The checkpoint installer only changes
# its expected containing directory, verified by supervision/prepare.py.
import os
SOURCES.extend([Z/f'{n}.py' for n in ['packed','wire_record','scalar_wire','declared_install','root_txn','protocol_fresh']])
previous_bind=bind
def bind(v,h,mode=None):
    w=previous_bind(v,h,mode)
    ins=w['observer_installers']
    step,=[i for i in ins if i['module']=='vw_e2e_install']
    step['module']='declared_install'
    assert 'JAC_BIND_LOGIN_ROOT' not in os.environ and 'VW_DIAG_BOUND_LOGIN' not in os.environ
    w['environment'].update(JAC_QUERY_CACHE='1',JAC_QUERY_CACHE_BY_ORIGIN='0')
    assert 'JAC_BIND_LOGIN_ROOT' not in w['environment']
    assert not any(i['module']=='bound_actor' for i in ins)
    ins.append(dict(module='wire_record'))
    if not os.environ.get('VW28_RW'):ins.append(dict(module='root_txn'))
    return w
verify_original=verify_business
def verify_business(work,mode):
    import json
    verify_original(work,mode)
    packed,=work.rglob('packed-proof.json')
    assert json.loads(packed.read_bytes())['reuse'] is False
    roots=list(work.rglob('root-proof.json'))
    if os.environ.get('VW28_RW'):
        assert not roots
    else:
        root,=roots
        tx=json.loads(root.read_bytes())
        assert tx['pair']==tx['reset']>0 and len(tx)==2,tx
        if (root.parent/'summary.json').is_file():
            s=json.loads((root.parent/'summary.json').read_bytes())
            assert tx['pair']==sum(len(w['business_requests']) for w in s['workflows'])
