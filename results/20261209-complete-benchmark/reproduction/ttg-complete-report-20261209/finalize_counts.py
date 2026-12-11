"""Post-stop dynamic native-demand counts, with separate capture lineage."""
import hashlib,json,sys,csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'reproduction/ttg-complete-counts-20261209'))
import count_member_frames as entries
sys.path.insert(0,str(ROOT/'reproduction/ttg-complete-report-20261207'))
import infer_intra_dynamic as intra

def ref(p):
 p=Path(p);return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def read(r):
 p=Path(r['path']);b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==r['sha256'];return json.loads(b)
def dump(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n')

def main(openmrs_index,keycloak_index,visit_index,reuse_path,output):
 out=Path(output);out.mkdir(parents=True,exist_ok=False)
 rows=[];details=[];indexes=[]
 for path,scope in [(openmrs_index,'openmrs'),(keycloak_index,'keycloak'),(visit_index,'visits')]:
  idx=json.loads(Path(path).read_text());assert idx['source_after_passed'] and not idx['cleanup_errors'] and idx['guard_error'] is None
  assert idx['final_status']['pg_status']==3 and not idx['final_status']['pidfile_exists']
  assert all(p['exit_code']==0 for p in idx['owned_processes'])
  if scope!='openmrs':assert idx['passed']
  selected=idx['rows'];assert len(selected)==(6 if scope=='visits' else 3)
  indexes.append(dict(ref=ref(path),scope=scope,controller_passed=idx['passed'],accepted_rows=len(selected),failure_preserved=idx.get('error')))
  for row in selected:
   s=read(row['summary']);assert s['passed'] and s['native_and_physical_oracles_passed'];w=s['workflow'];assert w['complete'] and w['correctness_passed']
   case=w['case_id'];mode=s['cell'].get('mode',s['cell'].get('policy_mode'))
   if scope=='openmrs':assert 'openmrs' in case
   if scope=='keycloak':assert 'keycloak' in case
   raw=read(w['raw_capture_ref']);catalog=read(s['compiled_catalog']);wid=w['workflow_id']
   ev=[e for e in raw['events'] if e.get('workflow_id')==wid]
   accesses=[e for e in ev if e['kind']=='native_access'];assert accesses and all(e['status']=='returned' for e in accesses)
   assert raw['dropped']==0
   source=next(r for r in w['business_source_refs'] if Path(r['path']).name=='server.jac')
   assert ref(source['path'])['sha256']==source['sha256']
   result=dict(case_id=case,mode=mode,native_accesses=len(accesses),summary=row['summary'],raw=w['raw_capture_ref'],catalog=s['compiled_catalog'])
   if mode!='off':
    d=entries.derive(raw,catalog,catalog_ref=s['compiled_catalog'],source_ref=source,workflow_id=wid)
    ii=intra.derive(dict(workflow_id=wid,complete=True,native_capture_complete=True,block_capture_complete=True,member_map_complete=True),accesses,d['groups'],d['templates'],d['member_proofs'])
    jobs=[e for e in ev if e['kind']=='visit_job_submitted'];regions={e['job']['job_id'] for e in jobs if e['job'].get('sql_region_id')};explicit_regions={e['job']['sql_region_instance_id'] for e in jobs if e['job'].get('sql_region_instance_id')}
    assert all(e['job'].get('job_id') for e in jobs if e['job'].get('sql_region_id'))
    result.update(dynamic_sqlblocks=len(d['groups']),dynamic_uncovered_accesses=len(d['uncovered_access_ids']),dynamic_unknown_accesses=len(d['unknowns']),dynamic_effective_units=len(d['groups'])+len(d['uncovered_access_ids']),intra_groups=ii['intra_groups'],intra_uncovered_accesses=ii['intra_uncovered_accesses'],intra_unknown_accesses=ii['intra_unknown_accesses'],intra_effective_units=ii['intra_effective_units'],actual_submitted_sqlregions=len(regions),explicit_region_instance_ids=len(explicit_regions),region_count_basis='Distinct actual submitted job IDs with a non-null compiled SQLRegion ID; separate explicit instance-ID count retained',actual_submitted_jobs=len(jobs),entry_identity_counts=d['entry_identity_counts'],intra_status=ii['status'])
    filename=f'{scope}-{mode}-{len(details):02d}-proof.json';dump(out/filename,dict(entries=d,intra=ii));result['proof']=ref(out/filename)
   details.append(result)
 reuse=json.loads(Path(reuse_path).read_text());assert reuse['passed'] and len(reuse['rows'])==12
 fields=['native_accesses','intra_groups','intra_uncovered_accesses','intra_unknown_accesses','intra_effective_units','dynamic_sqlblocks','dynamic_uncovered_accesses','dynamic_unknown_accesses','dynamic_effective_units']
 for r in reuse['rows']:
  r=dict(r)
  for f in fields:r[f]=int(r[f]) if r[f] not in ('','None','null') else None
  rows.append(r)
 for case in sorted({r['case_id'] for r in details}):
  ds={r['mode']:r for r in details if r['case_id']==case};assert set(ds)=={'off','base','adaptive'}
  assert len({r['native_accesses'] for r in ds.values()})==1,case
  b=ds['base'];a=ds['adaptive']
  # Counts describe native semantic executions, not admitted prefetch jobs.
  r={k:b[k] for k in ['case_id']+fields};r.update(evidence_status='complete' if b['dynamic_unknown_accesses']==b['intra_unknown_accesses']==0 else 'partial',group_evidence_method='complete_passive_bind_stream_and_exact_native_demands',reuse_status='renewed_Dec9_count' if 'openmrs' in case or 'keycloak' in case else 'Dec8_accepted_capture',base_regions=b['actual_submitted_sqlregions'],adaptive_regions=a['actual_submitted_sqlregions'],base_jobs=b['actual_submitted_jobs'],adaptive_jobs=a['actual_submitted_jobs'])
  rows.append(r)
 assert len(rows)==len({r['case_id'] for r in rows})==16
 dump(out/'counts.json',dict(rows=rows,mode_details=details,indexes=indexes,reuse_ref=ref(reuse_path),method='Dynamic native-demand executions. Strict intra intersects consecutive exact invocation and certified read unit; singleton fallback remains explicit. Submitted regions/jobs are separate. Historical twelve captures require current source/input/catalog compatibility.'))
 with (out/'dynamic-counts.csv').open('w') as f:
  fs=['case_id']+fields+['evidence_status','reuse_status'];wr=csv.DictWriter(f,fieldnames=fs,extrasaction='ignore');wr.writeheader();wr.writerows(rows)
 dump(out/'manifest.json',dict(source=ref(__file__),member_frame_helper=ref(Path(__file__).with_name('count_member_frames.py')),member_frame_tests=ref(Path(__file__).with_name('test_count_member_frames.py')),files=[ref(p) for p in sorted(out.iterdir())]))
 print(json.dumps(dict(passed=True,cases=16,rows=rows)))
if __name__=='__main__':main(*sys.argv[1:])
