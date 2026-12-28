'use strict';
const {QueryTypes}=require('sequelize');
const {BOM, ItemForBOM, BOMForItem} = require('./models');

// Alternative direct lexical N+1 spelling, not a hand-written batching rule.
// It changes read traversal from FIFO to DFS on the verified immutable DAG.

// Correlated read followed by reconstruction at the original consumer.
async function joinedRead(actor, origin, transaction) {
  const rows = await ItemForBOM.sequelize.query(`
    SELECT p.edge_id AS occurrence, p.id AS p_id, p.owner_id AS p_owner_id, p.edge_id AS p_edge_id, p.parent_id AS p_parent_id, p.seq AS p_seq, p.key AS p_key, p.stock_qty AS p_stock_qty, p.docstatus AS p_docstatus, p.position AS p_position,
           m.id AS m_id, m.owner_id AS m_owner_id, m.edge_id AS m_edge_id, m.parent_id AS m_parent_id, m.seq AS m_seq, m.key AS m_key, m.operating_cost AS m_operating_cost, m.quantity AS m_quantity
    FROM vw_erp_item p
    LEFT JOIN LATERAL (
      SELECT t.* FROM vw_erp_child t WHERE t.parent_id=p.id AND t.owner_id=:actor
    ) m ON TRUE
    WHERE p.owner_id=:actor AND p.parent_id=:origin AND p.docstatus=1 ORDER BY p.seq, p.edge_id, m.seq, m.edge_id`.trim().split(/\s+/).join(" "), {
      replacements: {actor, origin}, transaction, type: QueryTypes.SELECT
    });
  const positions = new Map(), outer = [], inner = [];
  for (const r of rows) {
    if (!positions.has(r.occurrence)) {
      positions.set(r.occurrence,outer.length);
      outer.push({id: r.p_id, owner_id: r.p_owner_id, edge_id: r.p_edge_id, parent_id: r.p_parent_id, seq: r.p_seq, key: r.p_key, stock_qty: r.p_stock_qty, docstatus: r.p_docstatus, position: r.p_position});
      inner.push([]);
    }
    if (r.m_edge_id !== null)
      inner[positions.get(r.occurrence)].push({id: r.m_id, owner_id: r.m_owner_id, edge_id: r.m_edge_id, parent_id: r.m_parent_id, seq: r.m_seq, key: r.m_key, operating_cost: r.m_operating_cost, quantity: r.m_quantity});
  }
  return [outer, inner];
}

async function workflow(actor, input, transaction) {
  const first = await BOM.findOne({where: {id: input.target_id, owner_id: actor}});
  if (first === null) throw new Error('BOM origin not found for actor');
  const seen = new Set(), boms = [], items = [];
  async function collect(here) {
    if (seen.has(here.key)) return;
    seen.add(here.key);
    boms.push({key: here.key, operating_cost: here.operating_cost, quantity: here.quantity});
    const [children, perRow] = await joinedRead(actor, here.id, transaction);
    for (let i = 0; i < children.length; i++) {
      const child = children[i];
      const targets = perRow[i];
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
