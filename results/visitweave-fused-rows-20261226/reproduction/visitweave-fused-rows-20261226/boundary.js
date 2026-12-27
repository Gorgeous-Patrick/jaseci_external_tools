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
   assert.deepEqual(d.base.names,d.fast.names);
   for(const [label,actor] of [['owner',d.actor],['unrelated','00000000-0000-0000-0000-000000000000']]){
    assert.equal(label==='owner',actor===d.actor);
    let trials=0,available=0,emitted=0;
    for(const cap of [16385,0,1,2,3,4,6]){
     const vars={origin,p0:'HasMember',p1:'ConceptMember',actor_uuid:actor,actor_text:actor,p2:'MemberConcept',p3:'Concept',row_limit:cap};
     const run=async q=>(await client.query({...args(q,vars),types:{getTypeParser:()=>s=>s}})).rows;
     const rows=await run(d.base);
     const current=await run(d.fast);
     assert.deepEqual(current.map(r=>r.slice(0,12)),rows.map(r=>r.slice(0,12)));
     const objects=new Map(rows.filter(r=>r[13]!=null).map(r=>[r[13],r.slice(13)]));
     assert.deepEqual(new Set(current.map(r=>r[1]).filter(Boolean)),new Set(objects.keys()));
     for (const r of current) {
      if (r[1]!=null) assert.deepEqual([r[1],r[12],r[3],r[4],...r.slice(13,18),r[8],r[18],null],objects.get(r[1]));
      else assert.deepEqual(r.slice(12),Array(7).fill(null));
     }
     if(cap===16385){available=rows.length;emitted=rows.filter(r=>r[1]!=null).length;}
     assert.equal(rows.length,Math.min(cap,available));
     trials++;
    }
    groups.push({n,arm:label,metrics:{trials,available,emitted}});
   }
  }
  await client.query('ROLLBACK');
  process.stdout.write(JSON.stringify({info,groups}));
 }finally{await client.end()}
}
main().catch(e=>{console.error(e.name,e.code,e.stack.split('\n').filter(s=>s.includes('boundary.js')).join(' '));process.exitCode=1});
