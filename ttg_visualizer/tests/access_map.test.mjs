import assert from 'node:assert/strict';
import fs from 'node:fs';
const src=fs.readFileSync(new URL('../access_map.js',import.meta.url),'utf8');
const {validateAccessMap,accessView}=await import('data:text/javascript;base64,'+Buffer.from(src).toString('base64'));
const d=JSON.parse(fs.readFileSync(new URL('../public/data/recipe-access-map.json',import.meta.url)));
validateAccessMap(d);
assert.equal(d.occurrences.length,87);
assert.equal(d.occurrences.filter(a=>a.status==='late').length,46);
assert.equal(d.occurrences.filter(a=>a.status==='uncovered').length,41);
assert.equal(d.occurrences.filter(a=>a.lookups.some(l=>l.hit)).length,0);
const v=accessView(d,'PantryBoard','','','');
assert.equal(v.site.line,75); assert.equal(v.current.request,'1:3'); assert.equal(v.block.id,'B01');
assert(v.witnesses.some(w=>w.ready.startsWith('+')));
const u=accessView(d,'ShoppingList','36','','');
assert.equal(u.current.status,'uncovered');assert.equal(u.block,null);
const mixed=accessView(d,'PantryBoard','86','','');
assert.equal(mixed.occurrences.length,15);assert.equal(mixed.site.late,5);assert.equal(mixed.site.uncovered,10);
assert.equal(d.occurrences.filter(a=>a.status==='late'&&a.matches.some(m=>m.sql_batches.some(b=>b.status==='completed'&&b.ready_ms<=0))).length,5);
for(const mutate of [x=>x.occurrences[0].status='uncovered',x=>x.occurrences[0].status='hit',x=>x.occurrences[0].source_blocks=['absent'],x=>x.occurrences[0].code='altered']) {
 const broken=structuredClone(d);mutate(broken);assert.throws(()=>validateAccessMap(broken));
}
console.log('PASS: exact source/block mapping, late-vs-ready witnesses, mixed invocations, and rejection of false labels.');
