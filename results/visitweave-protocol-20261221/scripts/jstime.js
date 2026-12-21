const fs=require('fs'),path=require('path'),{Client}=require('pg');
const [app,src]=process.argv.slice(2),dir=path.resolve(src);
const ctx=JSON.parse(fs.readFileSync(process.env.CTX)),actor=ctx.root;
let rec,active=null;
require('./obs.js').install(Client,()=>rec);
// Diagnostic only. Bind synthetic UUID literals on single SELECTs, leave
// joins, filters, projections, sort order and transaction control intact.
if(['named','unnamed'].includes(process.env.TREAT)){
 const orig=Client.prototype.query, names=new Map()
 Client.prototype.query=function(text,...args){
  if(typeof text==='string' && text.startsWith('SELECT ') && text.includes('FROM "vw_') &&
     !text.includes('$') && !text.slice(0,-1).includes(';') && args.length===1 && typeof args[0]==='function'){
    const vals=[]
    const prepared=text.replace(/'(?:[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})'/gi,
      q=>{ vals.push(q.slice(1,-1));return '$'+vals.length })
    if(vals.length){
     if(!names.has(prepared))names.set(prepared,'vw_js_'+names.size)
     return orig.call(this,{text:prepared,name:process.env.TREAT==='named'?names.get(prepared):undefined,values:vals},...args)
    }
  }
  return orig.call(this,text,...args)
 }
}

const orm=require(dir+'/sequelize.js'),business=require(dir+'/business.js');
orm.addHook('beforeFind',opt=>{opt.transaction=active});
(async()=>{
 await orm.authenticate();console.log("ready");
 for await(const line of require("readline").createInterface({input:process.stdin})){
 const op=JSON.parse(line),tid=ctx.mapping[op.target_key];
 rec={};
 let out=await orm.transaction(async tx=>{
 active=tx;
 try{
 return await business.workflow(actor,{...op.body,target_id:tid});
 }finally{active=null}
 });
 for(const e of rec.protocol_exchanges)e.sqls=e.sqls.map(s=>s.slice(0,90));
 console.log(JSON.stringify({out,ev:rec.protocol_exchanges}));rec=null;
 }
})().catch(e=>{console.error(e.message,e.stack);process.exitCode=1;process.stdin.destroy()}).finally(()=>orm.close())

