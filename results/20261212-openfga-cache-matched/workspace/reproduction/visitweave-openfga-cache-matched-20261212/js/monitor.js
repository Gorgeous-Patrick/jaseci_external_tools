'use strict';
// Same excluded, low-frequency system-view monitor during every arm.
const {Client}=require('pg');
let client=null,stopped=false;
process.on('SIGTERM',async()=>{stopped=true;if(client)await client.end().catch(()=>{});process.exit(0);});
async function tick(){
 if(stopped)return;
 try{
  if(!client){client=new Client({connectionString:process.env.DATABASE_URL,application_name:'vw-comparison-monitor',connectionTimeoutMillis:2000});client.on('error',()=>{});await client.connect();}
  const result=await client.query("SELECT pid,datname,application_name,state,wait_event_type,wait_event,extract(epoch from clock_timestamp()-xact_start) AS transaction_age_seconds,cardinality(pg_blocking_pids(pid)) AS blocked_by FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid() ORDER BY pid");
  console.log(JSON.stringify({utc:new Date().toISOString(),connections:result.rows}));
 }catch(e){console.log(JSON.stringify({utc:new Date().toISOString(),connection_error:e.message}));if(client)await client.end().catch(()=>{});client=null;}
 if(!stopped)setTimeout(tick,5000);
}
tick();
