'use strict';

// Direct typed ORM reads and FIFO scheduling; no batching or recursive SQL.
const Sequelize = require("sequelize");
const {
  RootChildren,
  FeedsLineChildren,
  SuppliesChildren,
  MeasuresChildren
} = require('./models');
async function workflow(actor, input) {
  const threshold = input.threshold === undefined ? 25 : input.threshold;
  const trace = [];
  let max_depth = 0;
  const metrics = {
    "installed_capacity": 0,
    "feeder_loss": 0,
    "meter_demand": 0,
    "high_demand_meters": 0
  };
  const roots = await RootChildren.findAll({
    where: {
      parent_id: actor,
      owner_id: actor,
      energized: true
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
      case 'Substation':
        {
          metrics.installed_capacity += current.capacity;
          break;
        }
      case 'Feeder':
        {
          metrics.feeder_loss += current.loss;
          break;
        }
      case 'Meter':
        {
          metrics.meter_demand += current.demand;
          if (current.demand > threshold) metrics.high_demand_meters += 1;
          break;
        }
      default:
        throw new Error('Unexpected domain node type');
    }
  }
  async function* loadFeedsLine(parent) {
    const siblings = await FeedsLineChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        closed: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const supplieschildrens_alr0 = await SuppliesChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        energized: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    const measureschildrens_r1gi = await MeasuresChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        connected: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = supplieschildrens_alr0.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
      const rows1 = measureschildrens_r1gi.filter(x => x.parent_id === member.id);
      for (const row of rows1) next.push(row);
    }
    return next;
  }
  async function* loadSupplies(parent) {
    const siblings = await SuppliesChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        energized: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const feedslinechildrens_xfx7 = await FeedsLineChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        closed: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = feedslinechildrens_xfx7.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadMeasures(parent) {
    const siblings = await MeasuresChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        connected: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    return next;
  }
  function loaders(parent) {
    switch (parent.node_type) {
      case 'Substation':
        return [loadFeedsLine];
      case 'Feeder':
        return [loadSupplies, loadMeasures];
      case 'Meter':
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