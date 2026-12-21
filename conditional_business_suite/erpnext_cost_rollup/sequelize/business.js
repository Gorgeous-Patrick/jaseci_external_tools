'use strict';
const {BOM, ItemForBOM, BOMForItem} = require('./models');

// Alternative direct lexical N+1 spelling, not a hand-written batching rule.
// It changes read traversal from FIFO to DFS on the verified immutable DAG.
async function workflow(actor, input) {
  const first = await BOM.findOne({where: {id: input.target_id, owner_id: actor}});
  if (first === null) throw new Error('BOM origin not found for actor');
  const seen = new Set(), boms = [], items = [];
  async function collect(here) {
    if (seen.has(here.key)) return;
    seen.add(here.key);
    boms.push({key: here.key, operating_cost: here.operating_cost, quantity: here.quantity});
    const children = await ItemForBOM.findAll({
      where: {parent_id: here.id, owner_id: actor, docstatus: 1},
      order: [['seq', 'ASC'], ['edge_id', 'ASC']],
    });
    for (let i = 0; i < children.length; i++) {
      const child = children[i];
      const targets = await BOMForItem.findAll({
        where: {parent_id: child.id, owner_id: actor},
        order: [['seq', 'ASC'], ['edge_id', 'ASC']],
      });
      if (targets.length !== 1) throw new Error('BOM Item must reference one subassembly');
      items.push({key: child.key, parent: here.key, child: targets[0].key,
        stock_qty: child.stock_qty, position: child.position});
      await collect(targets[0]);
    }
  }
  await collect(first);
  return assemble(boms, items, first.key, input.initial_cost ?? 0);
}

// Direct translation of the existing pure assemble.py, inside the HTTP clock.
function assemble(bomRows, itemRows, rootKey, initialCost) {
  const boms = new Map(), children = new Map(), parents = new Map(), pending = new Map();
  for (const row of bomRows) {
    if (boms.has(row.key)) throw new Error('Duplicate collected BOM');
    boms.set(row.key, row); children.set(row.key, []); parents.set(row.key, new Set());
    pending.set(row.key, new Set());
  }
  if (!boms.has(rootKey)) throw new Error('Root was not collected');
  const seen = new Set();
  for (const row of itemRows) {
    if (seen.has(row.key)) throw new Error('Duplicate collected BOM Item');
    seen.add(row.key);
    if (!boms.has(row.parent) || !boms.has(row.child)) throw new Error('Incomplete BOM collection');
    children.get(row.parent).push(row); pending.get(row.parent).add(row.child);
    parents.get(row.child).add(row.parent);
  }
  const ready = [...pending].filter(([,deps]) => deps.size === 0).map(([key]) => key);
  const costs = new Map();
  for (let cursor = 0; cursor < ready.length; cursor++) {
    const key = ready[cursor], row = boms.get(key), quantity = row.quantity || 1;
    let cost = row.operating_cost / quantity;
    children.get(key).sort((a,b) => a.position-b.position);
    for (const item of children.get(key)) cost += item.stock_qty / quantity * costs.get(item.child);
    costs.set(key, cost);
    for (const parent of parents.get(key)) {
      pending.get(parent).delete(key);
      if (pending.get(parent).size === 0) ready.push(parent);
    }
  }
  if (costs.size !== boms.size) throw new Error('Cyclic BOM graph');
  return {operating_cost: Number(initialCost) + costs.get(rootKey)};
}
module.exports = {workflow, assemble};
