'use strict';

// Direct typed ORM reads and FIFO scheduling; no batching or recursive SQL.
const Sequelize = require("sequelize");
const {
  RootChildren,
  HasRackChildren,
  HasDeviceChildren,
  UplinkChildren,
  ReachesChildren
} = require('./models');
async function workflow(actor, input) {
  const threshold = input.threshold === undefined ? 25 : input.threshold;
  const trace = [];
  let max_depth = 0;
  const metrics = {
    "site_power": 0,
    "rack_load": 0,
    "device_risk": 0,
    "link_latency": 0,
    "high_risk_devices": 0
  };
  const roots = await RootChildren.findAll({
    where: {
      parent_id: actor,
      owner_id: actor,
      online: true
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
      case 'Site':
        {
          metrics.site_power += current.power;
          break;
        }
      case 'Rack':
        {
          metrics.rack_load += current.load;
          break;
        }
      case 'Device':
        {
          metrics.device_risk += current.risk;
          if (current.risk > threshold) metrics.high_risk_devices += 1;
          break;
        }
      case 'Link':
        {
          metrics.link_latency += current.latency;
          break;
        }
      default:
        throw new Error('Unexpected domain node type');
    }
  }
  async function* loadHasRack(parent) {
    const siblings = await HasRackChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        powered: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const hasdevicechildrens_u7wg = await HasDeviceChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        online: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = hasdevicechildrens_u7wg.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadHasDevice(parent) {
    const siblings = await HasDeviceChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        online: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const uplinkchildrens_gen9 = await UplinkChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        up: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = uplinkchildrens_gen9.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadUplink(parent) {
    const siblings = await UplinkChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        up: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const reacheschildrens_w7bn = await ReachesChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        online: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = reacheschildrens_w7bn.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadReaches(parent) {
    const siblings = await ReachesChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        online: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const hasrackchildrens_tlzn = await HasRackChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        powered: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = hasrackchildrens_tlzn.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  function loaders(parent) {
    switch (parent.node_type) {
      case 'Site':
        return [loadHasRack];
      case 'Rack':
        return [loadHasDevice];
      case 'Device':
        return [loadUplink];
      case 'Link':
        return [loadReaches];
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