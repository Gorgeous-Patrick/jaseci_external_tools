'use strict';
// Test entry point for prepared smoke fixtures only. Views are the existing
// read-only benchmark mapping over the Jac store, created once at setup.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const load = name => require(path.resolve(name));
const sequelize = load('sequelize.js');
const {workflow} = load('business.js');
const {Child, Parent, ItemForBOM, BOMForItem} = load('models');
const {actor, mapping} = load("../mapping.json");
const byId = new Map(Object.entries(mapping).map(([k,v]) => [v,k]));
const traces = fs.readFileSync('../access.jsonl', 'utf8').trim().split('\n').map(row => JSON.parse(row));
const expected = load('../jac/expected.json');
async function main() {
  assert.equal(new URL(process.env.DATABASE_URL).hostname, '127.0.0.1');
  await sequelize.query(fs.readFileSync('views.sql', 'utf8'));
  let batches;
  if (Parent) Parent.addHook('beforeFind', opts => {
    batches.push(['MenuChild', 'in', [byId.get(opts.where.origin)]]);
  });
  for (const [model, role] of [[ItemForBOM, 'HasItem'], [BOMForItem, 'SubAssembly']]) {
    if (model) model.addHook('beforeFind', opts => {
      batches.push([role, 'out', [byId.get(opts.where.parent_id)]]);
    });
  }
  if (Child) Child.addHook('beforeFind', opts => {
    if (opts.where.id) batches.push(['NavChild', 'in', [byId.get(opts.where.id)]]);
    else if (!Parent && Array.isArray(opts.where.origin)) {
      assert.deepStrictEqual(opts.attributes, ['parent_id', 'published', 'hidden']);
      batches.push(['NavChild.exists', 'out', opts.where.origin.map(id => byId.get(id))]);
    } else batches.push([Parent ? 'MenuChild' : 'NavChild', 'out',
      [opts.where.origin].flat().map(id => byId.get(id))]);
  });
  for (const op of load('../operations.json')) {
    batches = [];
    const result = await workflow(actor, {...op.body, target_id: mapping[op.target_key]});
    assert.deepStrictEqual(result, expected[op.op_id]);
    const trace = traces.shift();
    assert.equal(trace.op, op.op_id);
    // ERPNext uses DFS instead of FIFO. Compare the multiset of directed reads.
    const normalize = rows => Child ? rows : rows.map(b => JSON.stringify(b)).sort();
    assert.deepStrictEqual(normalize(batches), normalize(trace.batches));
    console.log('Sequelize', op.op_id, 'output and logical batches OK', batches.length);
  }
  assert.equal(traces.length, 0);
}
main().catch(error => {console.error(error); process.exitCode = 1;})
  .finally(() => sequelize.close());
