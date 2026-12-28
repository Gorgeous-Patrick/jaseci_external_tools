'use strict';

// Direct typed ORM reads and FIFO scheduling; no batching or recursive SQL.
const Sequelize = require("sequelize");
const {
  RootChildren,
  SchedulesChildren,
  PresentsChildren,
  SupportedByChildren,
  CitesCaseChildren
} = require('./models');
async function workflow(actor, input) {
  const threshold = input.threshold === undefined ? 25 : input.threshold;
  const trace = [];
  let max_depth = 0;
  const metrics = {
    "disputed_amount": 0,
    "hearing_minutes": 0,
    "evidence_weight": 0,
    "citation_authority": 0,
    "strong_exhibits": 0
  };
  const roots = await RootChildren.findAll({
    where: {
      parent_id: actor,
      owner_id: actor,
      open: true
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
      case 'Case':
        {
          metrics.disputed_amount += current.disputed;
          break;
        }
      case 'Hearing':
        {
          metrics.hearing_minutes += current.minutes;
          break;
        }
      case 'Exhibit':
        {
          metrics.evidence_weight += current.weight;
          if (current.weight > threshold) metrics.strong_exhibits += 1;
          break;
        }
      case 'Citation':
        {
          metrics.citation_authority += current.authority;
          break;
        }
      default:
        throw new Error('Unexpected domain node type');
    }
  }
  async function* loadSchedules(parent) {
    const siblings = await SchedulesChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        held: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const presentschildrens_2tvd = await PresentsChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        admissible: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = presentschildrens_2tvd.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadPresents(parent) {
    const siblings = await PresentsChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        admissible: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const supportedbychildrens_1ied = await SupportedByChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        accepted: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = supportedbychildrens_1ied.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadSupportedBy(parent) {
    const siblings = await SupportedByChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        accepted: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const citescasechildrens_kvet = await CitesCaseChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        open: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = citescasechildrens_kvet.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadCitesCase(parent) {
    const siblings = await CitesCaseChildren.findAll({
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
    const scheduleschildrens_3sb0 = await SchedulesChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        held: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = scheduleschildrens_3sb0.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  function loaders(parent) {
    switch (parent.node_type) {
      case 'Case':
        return [loadSchedules];
      case 'Hearing':
        return [loadPresents];
      case 'Exhibit':
        return [loadSupportedBy];
      case 'Citation':
        return [loadCitesCase];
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