'use strict';
const {Client} = require('pg');
(async () => {
  const chunks=[]; for await (const chunk of process.stdin) chunks.push(chunk);
  const request=JSON.parse(Buffer.concat(chunks).toString());
  const client=new Client({connectionString:process.env.DATABASE_URL, application_name:'vw-reformulator-admin'});
  await client.connect();
  try {
    const result=await client.query(request.sql, request.params || []);
    process.stdout.write(JSON.stringify({rows:result.rows,rowCount:result.rowCount,command:result.command})+'\n');
  } finally {await client.end();}
})().catch(error=>{console.error(error.message);process.exitCode=1;});
