'use strict';

// Direct typed ORM reads and FIFO scheduling; no batching or recursive SQL.
const Sequelize = require("sequelize");
const {
  RootChildren,
  SubassemblyChildren,
  ConsumesChildren
} = require('./models');
async function workflow(actor, input) {
  const threshold = input.threshold === undefined ? 25 : input.threshold;
  const trace = [];
  let max_depth = 0;
  const metrics = {
    "assembly_overhead": 0,
    "material_mass": 0,
    "heavy_materials": 0
  };
  const roots = await RootChildren.findAll({
    where: {
      parent_id: actor,
      owner_id: actor,
      released: true
    },
    order: [['seq', 'ASC'], ['edge_id', 'ASC']]
  });
  function record(current) {
    trace.push({
      key: current.key,
      handler: current.node_type.toLowerCase(),
      level: current.level
    });
    max_depth = Math.max(max_depth, current.level);
    switch (current.node_type) {
      case 'Part':
        {
          metrics.assembly_overhead += current.overhead;
          break;
        }
      case 'Material':
        {
          metrics.material_mass += current.mass;
          if (current.mass > threshold) metrics.heavy_materials += 1;
          break;
        }
      default:
        throw new Error('Unexpected domain node type');
    }
  }
  async function* loadSubassembly(parent) {
    const siblings = await SubassemblyChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        released: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const subassemblychildrens_6za5 = await SubassemblyChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        released: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    const consumeschildrens_urbu = await ConsumesChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        available: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = subassemblychildrens_6za5.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
      const rows1 = consumeschildrens_urbu.filter(x => x.parent_id === member.id);
      for (const row of rows1) next.push(row);
    }
    return next;
  }
  async function* loadConsumes(parent) {
    const siblings = await ConsumesChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        available: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    return next;
  }
  function loaders(parent) {
    switch (parent.node_type) {
      case 'Part':
        return [loadSubassembly, loadConsumes];
      case 'Material':
        return [];
      default:
        throw new Error('Unexpected domain node type');
    }
  }
  let level = roots;
  while (level.length) {
    const pending = [];
    const next = [];
    for (const parent of level) {
      record(parent);
      for (const load of loaders(parent)) {
        const task = load(parent);
        const siblings = (await task.next()).value;
        if (siblings.length) pending.push({
          task,
          siblings
        });
      }
    }
    for (const {
      task,
      siblings
    } of pending) {
      for (const child of siblings) record(child);
      for (const row of (await task.next()).value) next.push(row);
    }
    level = next;
  }
  return {
    trace,
    visited: trace.length,
    max_depth,
    metrics
  };
}
module.exports = {
  workflow
};