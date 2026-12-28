'use strict';
// Single-client HTTP measurement, all business promises awaited before response.
const fs=require('fs'), http=require('http'), path=require('path');
const {Client}=require('pg');
const jwt=require('jsonwebtoken');
const config=JSON.parse(fs.readFileSync(process.env.VW_SERVICE_CONFIG));
let active=null, busy=false, activeTransaction=null;
const records=[];
require('../visitweave-scale-db-20261215/protocol_observer').install(Client,()=>active);
const originalQuery=Client.prototype.query;
Client.prototype.query=function(...args) {
  const record=active;
  if(!record) return originalQuery.apply(this,args);
  const sql=typeof args[0]==='string'?args[0]:args[0].text;
  const item={sql, started_ns:process.hrtime.bigint().toString()};record.queries.push(item);
  function done(error,result) {
    item.ended_ns=process.hrtime.bigint().toString();
    item.elapsed_ms=Number(BigInt(item.ended_ns)-BigInt(item.started_ns))/1e6;
    item.error=error?error.message:null;
    const all=Array.isArray(result)?result:[result];
    item.results=all.filter(Boolean).map(r=>({command:r.command,row_count:r.rowCount,fields:r.fields?.map(f=>({name:f.name,type:f.dataTypeID}))}));
  }
  const last=args.length-1;
  if(typeof args[last]==='function') {
    const cb=args[last];args[last]=function(error,result){done(error,result);return cb(error,result);};
    return originalQuery.apply(this,args);
  }
  const result=originalQuery.apply(this,args);
  return result.then(value=>{done(null,value);return value;},error=>{done(error);throw error;});
};
const originalConnect=Client.prototype.connect;
Client.prototype.connect=function(...args) {
  if(!this._vwObserved) {
    this._vwObserved=true;
    this.connection.on('readyForQuery',()=>{if(active)active.ready_for_query++;});
    this.connection.stream.on('data',chunk=>{if(active)active.database_received_bytes+=chunk.length;});
  }
  return originalConnect.apply(this,args);
};
const appDir=path.resolve(config.app_directory);
const sequelize=require(path.join(appDir,'sequelize.js'));
sequelize.addHook('beforeFind',options=>{if(activeTransaction)options.transaction=activeTransaction;});
const business=require(path.join(appDir,'business.js'));
const server=http.createServer(async(req,res)=>{
  if(req.url==='/ready') {res.end(JSON.stringify({ready:true,pid:process.pid,node_versions:process.versions,node_executable:process.execPath,loaded_module_paths:Object.keys(require.cache),dependency_paths:{pg:require.resolve('pg'),pg_connection:require.resolve('pg/lib/connection'),pg_protocol:require.resolve('pg-protocol',{paths:[path.dirname(require.resolve('pg/lib/connection'))]}),sequelize:require.resolve('sequelize'),jsonwebtoken:require.resolve('jsonwebtoken')}}));return;}
  if(req.url==='/metrics') {res.end(JSON.stringify({records,pending:busy?1:0,background_jobs:0,loaded_module_paths:Object.keys(require.cache)}));return;}
  if(req.method!=='POST'||req.url!=='/workflow'){res.statusCode=404;res.end();return;}
  if(busy){res.statusCode=429;res.end();return;}busy=true;
  const started=process.hrtime.bigint();
  const record={handler_start_ns:started.toString(),request:req.headers['x-request-id'],queries:[],ready_for_query:0,database_received_bytes:0};
  active=record;
  try {
    const token=(req.headers.authorization||'').replace(/^Bearer /,'');
    jwt.verify(token,config.jwt_secret,{algorithms:['HS256']});
    if(token!==config.expected_token)throw new Error('Token is not the selected fixture actor');
    const chunks=[];for await(const c of req)chunks.push(c);
    const input=JSON.parse(Buffer.concat(chunks).toString());
    const output=await sequelize.transaction(async transaction=>{
      activeTransaction=transaction;
      try{return ((config.workload.startsWith('jdrive_rw')||config.workload.startsWith('openfga_rw'))?await business.readWrite(config.actor,input,transaction):config.workload.startsWith('daytrader')?await business.portfolio(config.actor,input,transaction):config.workload.startsWith('jdrive')?await business.tree(config.actor,input,transaction):await business.workflow(config.actor,input,transaction));}
      finally{activeTransaction=null;}
    });
    record.transaction_resolved_ns=process.hrtime.bigint().toString();
    const payload=JSON.stringify({reports:[output]});
    record.response_bytes=Buffer.byteLength(payload);record.passed=true;
    record.handler_response_ns=process.hrtime.bigint().toString();
    record.handler_ms=Number(BigInt(record.handler_response_ns)-started)/1e6;
    res.setHeader('Content-Type','application/json');res.end(payload);
    record.response_end_called_ns=process.hrtime.bigint().toString();
  } catch(error) {
    record.passed=false;record.error=error.stack;res.statusCode=500;res.end(JSON.stringify({error:error.message}));
  } finally {
    // No unawaited query/task is allowed past this point.
    record.pending_queries=record.queries.filter(q=>q.elapsed_ms===undefined).length;
    records.push(record);active=null;busy=false;
  }
});
let closing=false;
async function stop(){if(closing)return;closing=true;server.close(async()=>{await sequelize.close();process.exit(0);});}
process.on('SIGTERM',stop);process.on('SIGINT',stop);
server.listen(config.port,'127.0.0.1',()=>console.log(JSON.stringify({ready:true,pid:process.pid,port:config.port})));
