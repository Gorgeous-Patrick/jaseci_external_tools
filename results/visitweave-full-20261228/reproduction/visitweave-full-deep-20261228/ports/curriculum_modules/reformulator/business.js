'use strict';

// Direct typed ORM reads and FIFO scheduling; no batching or recursive SQL.
const Sequelize = require("sequelize");
const {
  RootChildren,
  SubmoduleChildren,
  TeachesChildren,
  PracticesChildren
} = require('./models');
async function workflow(actor, input) {
  const threshold = input.threshold === undefined ? 25 : input.threshold;
  const trace = [];
  let max_depth = 0;
  const metrics = {
    "module_hours": 0,
    "lesson_minutes": 0,
    "exercise_points": 0,
    "hard_exercises": 0
  };
  const roots = await RootChildren.findAll({
    where: {
      parent_id: actor,
      owner_id: actor,
      published: true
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
      case 'Module':
        {
          metrics.module_hours += current.hours;
          break;
        }
      case 'Lesson':
        {
          metrics.lesson_minutes += current.minutes;
          break;
        }
      case 'Exercise':
        {
          metrics.exercise_points += current.points;
          if (current.points > threshold) metrics.hard_exercises += 1;
          break;
        }
      default:
        throw new Error('Unexpected domain node type');
    }
  }
  async function* loadSubmodule(parent) {
    const siblings = await SubmoduleChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        published: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const submodulechildrens_9ydh = await SubmoduleChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        published: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    const teacheschildrens_6b5m = await TeachesChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        released: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = submodulechildrens_9ydh.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
      const rows1 = teacheschildrens_6b5m.filter(x => x.parent_id === member.id);
      for (const row of rows1) next.push(row);
    }
    return next;
  }
  async function* loadTeaches(parent) {
    const siblings = await TeachesChildren.findAll({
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
    const practiceschildrens_9zdm = await PracticesChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        enabled: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = practiceschildrens_9zdm.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadPractices(parent) {
    const siblings = await PracticesChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        enabled: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    return next;
  }
  function loaders(parent) {
    switch (parent.node_type) {
      case 'Module':
        return [loadSubmodule, loadTeaches];
      case 'Lesson':
        return [loadPractices];
      case 'Exercise':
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