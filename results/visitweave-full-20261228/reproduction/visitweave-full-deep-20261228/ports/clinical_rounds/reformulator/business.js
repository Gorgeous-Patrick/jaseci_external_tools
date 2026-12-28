'use strict';

// Direct typed ORM reads and FIFO scheduling; no batching or recursive SQL.
const Sequelize = require("sequelize");
const {
  RootChildren,
  HasWardChildren,
  SubwardChildren,
  HasRoomChildren,
  HousesChildren,
  HasTestChildren
} = require('./models');
async function workflow(actor, input) {
  const threshold = input.threshold === undefined ? 25 : input.threshold;
  const trace = [];
  let max_depth = 0;
  const metrics = {
    "clinic_capacity": 0,
    "ward_beds": 0,
    "room_capacity": 0,
    "patient_acuity": 0,
    "test_readings": 0,
    "high_tests": 0
  };
  const roots = await RootChildren.findAll({
    where: {
      parent_id: actor,
      owner_id: actor,
      operational: true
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
      case 'Clinic':
        {
          metrics.clinic_capacity += current.capacity;
          break;
        }
      case 'Ward':
        {
          metrics.ward_beds += current.beds;
          break;
        }
      case 'Room':
        {
          metrics.room_capacity += current.capacity;
          break;
        }
      case 'Patient':
        {
          metrics.patient_acuity += current.acuity;
          break;
        }
      case 'Test':
        {
          metrics.test_readings += current.reading;
          if (current.reading > threshold) metrics.high_tests += 1;
          break;
        }
      default:
        throw new Error('Unexpected domain node type');
    }
  }
  async function* loadHasWard(parent) {
    const siblings = await HasWardChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        accepting: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const subwardchildrens_sjiz = await SubwardChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        accepting: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    const hasroomchildrens_pbeo = await HasRoomChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        open: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = subwardchildrens_sjiz.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
      const rows1 = hasroomchildrens_pbeo.filter(x => x.parent_id === member.id);
      for (const row of rows1) next.push(row);
    }
    return next;
  }
  async function* loadSubward(parent) {
    const siblings = await SubwardChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        accepting: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const subwardchildrens_sg64 = await SubwardChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        accepting: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    const hasroomchildrens_z4p6 = await HasRoomChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        open: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = subwardchildrens_sg64.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
      const rows1 = hasroomchildrens_z4p6.filter(x => x.parent_id === member.id);
      for (const row of rows1) next.push(row);
    }
    return next;
  }
  async function* loadHasRoom(parent) {
    const siblings = await HasRoomChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        open: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const houseschildrens_uv3c = await HousesChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        admitted: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = houseschildrens_uv3c.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadHouses(parent) {
    const siblings = await HousesChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        admitted: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const hastestchildrens_bnqt = await HasTestChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        valid: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = hastestchildrens_bnqt.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadHasTest(parent) {
    const siblings = await HasTestChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        valid: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    return next;
  }
  function loaders(parent) {
    switch (parent.node_type) {
      case 'Clinic':
        return [loadHasWard];
      case 'Ward':
        return [loadSubward, loadHasRoom];
      case 'Room':
        return [loadHouses];
      case 'Patient':
        return [loadHasTest];
      case 'Test':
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