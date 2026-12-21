'use strict';
// Observe existing pg protocol frames. Never issues, batches or delays a query.
const Connection=require('pg/lib/connection');
const state=new WeakMap();let sequence=0;
exports.install=function(Client,getRecord) {
  const send=Connection.prototype._send;
  Connection.prototype._send=function(buffer) {
    const type=String.fromCharCode(buffer[0]);
    let item=state.get(this);
    if(!item && (type==='Q'||type==='P'||type==='B')) {
      const record=getRecord();
      if(record) {
        item={record,sequence:sequence++,send_ns:null,ready_ns:null,sent_bytes:0,sqls:[]};
        state.set(this,item);
      }
    }
    if(item) {
      if(type==='B' && !item.sqls.length){
        const i=buffer.indexOf(0,5)+1, name=buffer.toString('utf8',i,buffer.indexOf(0,i))
        if(!name || !this.parsedStatements[name])throw Error('unrecognized bind')
        item.js_reused=true; item.sqls.push(this.parsedStatements[name])
      }
      if(type==='Q') item.sqls.push(buffer.toString('utf8',5,buffer.length-1));
      if(type==='P') {
        const start=buffer.indexOf(0,5)+1; const end=buffer.indexOf(0,start);
        item.sqls.push(buffer.toString('utf8',start,end));
      }
      item.sent_bytes+=buffer.length;
      if(item.send_ns===null)item.send_ns=process.hrtime.bigint().toString();
    }
    return send.call(this,buffer);
  };
  const connect=Client.prototype.connect;
  Client.prototype.connect=function(...args) {
    if(!this._vwProtocolObserved) {
      this._vwProtocolObserved=true;
      this.connection.prependListener('readyForQuery',()=>{
        const end=process.hrtime.bigint().toString();
        const item=state.get(this.connection);if(!item)return;
        state.delete(this.connection);
        const {record,...row}=item;
        row.ready_ns=end;row.backend_pid=this.processID;row.statement_count=row.sqls.length;
        (record.protocol_exchanges ||= []).push(row);
      });
    }
    return connect.apply(this,args);
  };
};
