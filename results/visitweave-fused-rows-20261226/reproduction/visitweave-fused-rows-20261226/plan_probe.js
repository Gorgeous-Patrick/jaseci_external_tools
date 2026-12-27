'use strict';
const {Client}=require('pg'),assert=require('node:assert/strict');
async function main(){
 const chunks=[]; for await(const c of process.stdin)chunks.push(c);
 const d=JSON.parse(Buffer.concat(chunks));
 const client=new Client({connectionString:process.env.DATABASE_URL,application_name:'vw_mrs_plan_check'});
 await client.connect();
 try{
  await client.query('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY');
  await client.query("SET LOCAL statement_timeout='2s'");
  await client.query("SET LOCAL lock_timeout='500ms'");
  const info=(await client.query("SELECT current_setting('server_version') v, current_setting('transaction_read_only') ro, current_setting('plan_cache_mode') plan_cache")).rows[0];
  assert.equal(info.ro,'on');
  const groups=[];
  for (const {n,origin} of d.examples){
   const args=(model,obj)=>({text:model.text,values:model.names.map(k=>{assert(k in obj);return obj[k]}),rowMode:'array'});
   function native(id,first){
    return args(d.off,{vw_single:id,h1n0t:first?'ConceptMember':'Concept',h1amu:d.actor,h1amt:d.actor,h1et:first?'HasMember':'MemberConcept'});
   }
   const fused=args(d.base,{origin,p0:'HasMember',p1:'ConceptMember',actor_uuid:d.actor,actor_text:d.actor,p2:'MemberConcept',p3:'Concept',row_limit:16385});
   const nativeQueries=[native(origin,true)];
   const query=async q=>(await client.query({...q,types:{getTypeParser:()=>s=>s}})).rows;
   const members=await query(nativeQueries[0]);assert.equal(members.length,n);
   const all=[[origin,members]];
   for(const [id] of members){
    const q=native(id,false);nativeQueries.push(q);
    const children=await query(q);assert.equal(children.length,1);
    all.push([id,children]);
   }
   const rows=await query(fused);
   assert.equal(rows.length,n?2*n:1);
   if(!n)assert.equal(rows[0][1],null);
   const loaded=new Map(rows.filter(v=>v[13]!=null).map(v=>[v[13],v.slice(13)]));
   assert.deepEqual(d.base.names,d.fast.names);
   const direct={...fused,text:d.fast.text};
   const optimized=await query(direct);
   assert.deepEqual(optimized.map(r=>r.slice(0,12)),rows.map(r=>r.slice(0,12)));
   for(const r of optimized){
    assert.equal(r.length,19);
    if(r[1]===null) assert.deepEqual(r.slice(12),Array(7).fill(null));
    else assert.deepEqual([r[1],r[12],r[3],r[4],...r.slice(13,18),r[8],r[18],null],loaded.get(r[1]));
   }
   const referenced=new Set();
   for(const [id,ps] of all){
    const sub=rows.filter(x=>x[0]===id&&x[1]!=null);
    assert.equal(sub.length,ps.length);
    for(const [i,r] of ps.entries()){
     assert.equal(r.length,13);assert.equal(sub[i].length,25);
     assert.deepEqual(sub[i].slice(1,3),r.slice(0,2));
     assert.deepEqual(loaded.get(r[0]),[r[0],...r.slice(2)]);
     assert.equal(sub[i][8],r[10]);
     referenced.add(r[0]);
    }
   }
   assert.deepEqual(new Set(loaded.keys()),referenced);
   const bytes=rr=>rr.reduce((v,r)=>v+7+r.reduce((x,s)=>x+4+(s===null?0:Buffer.byteLength(s)),0),0);
   const column=(i)=>rows.reduce((a,r)=>a+Buffer.byteLength(r[i]||''),0);
   function tree(p){
    const keys=['Node Type','Parent Relationship','Subplan Name','Index Name','Relation Name','Alias','Actual Rows','Actual Loops','Shared Hit Blocks','Shared Read Blocks','Sort Method','Plan Rows'];
    return {...Object.fromEntries(keys.filter(k=>k in p).map(k=>[k,p[k]])),children:(p.Plans||[]).map(tree)};
   }
   const opts='EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) ';
   const arms={off:nativeQueries,base:[fused],fast:[direct]};
   const plans={off:[],base:[],fast:[]};
   for(let i=0;i<6;i++){
    for(const arm of ([['off','base','fast'],['base','fast','off'],['fast','off','base']][i%3])){
     let planning=0,execution=0,hits=0,reads=0,trees=[];
     for(const q of arms[arm]){
      const t=(await client.query({...q,text:opts+q.text})).rows[0][0][0];
      planning+=t['Planning Time'];execution+=t['Execution Time'];
      hits+=t.Plan['Shared Hit Blocks'];reads+=t.Plan['Shared Read Blocks'];
      if(i===1)trees.push(tree(t.Plan));
     }
     plans[arm].push({planning,execution,hits,reads,trees});
    }
   }
   for(const arm of ['off','base','fast']){
    const runs=plans[arm].slice(1);
    const metrics={rowBytes:arm==='off'?bytes(all.flatMap(a=>a[1])):bytes(arm==='fast'?optimized:rows)};
    if(arm==='base')Object.assign(metrics,{sourceProps:column(7),targetProps:column(8),payloadProps:column(22)});
    for(const k of ['planning','execution','hits','reads'])metrics[k]=runs.map(x=>x[k]).sort((a,b)=>a-b)[2];
    groups.push({n,arm,metrics,runs});
   }
  }
  await client.query('ROLLBACK');
  process.stdout.write(JSON.stringify({info,groups}));
 }finally{await client.end()}
}
main().catch(e=>{console.error(e.name,e.code,e.stack.split('\n').filter(s=>s.includes('plan_probe.js')).join(' '));process.exitCode=1});
