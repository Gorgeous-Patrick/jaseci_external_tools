'use strict';
// Direct typed ORM reads and FIFO scheduling; no batching or recursive SQL.
const {RootChildren, RequiresChildren, SubtaskChildren, ChecksChildren, RecordsChildren, CorrectiveChildren} = require('./models');

async function workflow(actor, input) {
  const threshold = input.threshold === undefined ? 25 : input.threshold;
  const trace = [];
  let max_depth = 0;
  const metrics = {"incident_severity": 0, "task_effort": 0, "checkpoint_failures": 0, "event_minutes": 0, "expensive_tasks": 0};
  const roots = await RootChildren.findAll({where: {parent_id: actor, owner_id: actor, active: true}, order: [['seq','ASC'],['edge_id','ASC']]});
  function record(current) {
    trace.push({key: current.key, handler: current.node_type.toLowerCase(), level: current.level});
    max_depth = Math.max(max_depth, current.level);
    switch (current.node_type) {
      case 'Incident': {
        metrics.incident_severity += current.severity;
        break;
      }
      case 'Task': {
        metrics.task_effort += current.effort;
        if (current.effort > threshold) metrics.expensive_tasks += 1;
        break;
      }
      case 'Checkpoint': {
        metrics.checkpoint_failures += current.failures;
        break;
      }
      case 'Event': {
        metrics.event_minutes += current.minutes;
        break;
      }
      default: throw new Error('Unexpected domain node type');
    }
  }

  async function* loadRequires(parent) {
    const siblings = await RequiresChildren.findAll({where: {parent_id: parent.id, owner_id: actor, required: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const {Op} = require('sequelize');
    const ids = [...new Set(siblings.map(member => member.id))];
    const batch0 = await SubtaskChildren.findAll({where: {parent_id: {[Op.in]: ids}, owner_id: actor, required: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    const batch1 = await ChecksChildren.findAll({where: {parent_id: {[Op.in]: ids}, owner_id: actor, applicable: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    const batch2 = await RecordsChildren.findAll({where: {parent_id: {[Op.in]: ids}, owner_id: actor, confirmed: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = batch0.filter(row => row.parent_id === member.id);
      for (const row of rows0) next.push(row);
      const rows1 = batch1.filter(row => row.parent_id === member.id);
      for (const row of rows1) next.push(row);
      const rows2 = batch2.filter(row => row.parent_id === member.id);
      for (const row of rows2) next.push(row);
    }
    return next;
  }

  async function* loadSubtask(parent) {
    const siblings = await SubtaskChildren.findAll({where: {parent_id: parent.id, owner_id: actor, required: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const {Op} = require('sequelize');
    const ids = [...new Set(siblings.map(member => member.id))];
    const batch0 = await SubtaskChildren.findAll({where: {parent_id: {[Op.in]: ids}, owner_id: actor, required: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    const batch1 = await ChecksChildren.findAll({where: {parent_id: {[Op.in]: ids}, owner_id: actor, applicable: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    const batch2 = await RecordsChildren.findAll({where: {parent_id: {[Op.in]: ids}, owner_id: actor, confirmed: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = batch0.filter(row => row.parent_id === member.id);
      for (const row of rows0) next.push(row);
      const rows1 = batch1.filter(row => row.parent_id === member.id);
      for (const row of rows1) next.push(row);
      const rows2 = batch2.filter(row => row.parent_id === member.id);
      for (const row of rows2) next.push(row);
    }
    return next;
  }

  async function* loadChecks(parent) {
    const siblings = await ChecksChildren.findAll({where: {parent_id: parent.id, owner_id: actor, applicable: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const {Op} = require('sequelize');
    const ids = [...new Set(siblings.map(member => member.id))];
    const batch0 = await CorrectiveChildren.findAll({where: {parent_id: {[Op.in]: ids}, owner_id: actor, required: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = batch0.filter(row => row.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }

  async function* loadRecords(parent) {
    const siblings = await RecordsChildren.findAll({where: {parent_id: parent.id, owner_id: actor, confirmed: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    yield siblings;
    const next = [];
    return next;
  }

  async function* loadCorrective(parent) {
    const siblings = await CorrectiveChildren.findAll({where: {parent_id: parent.id, owner_id: actor, required: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const {Op} = require('sequelize');
    const ids = [...new Set(siblings.map(member => member.id))];
    const batch0 = await SubtaskChildren.findAll({where: {parent_id: {[Op.in]: ids}, owner_id: actor, required: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    const batch1 = await ChecksChildren.findAll({where: {parent_id: {[Op.in]: ids}, owner_id: actor, applicable: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    const batch2 = await RecordsChildren.findAll({where: {parent_id: {[Op.in]: ids}, owner_id: actor, confirmed: true}, order: [['seq','ASC'],['edge_id','ASC']]});
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = batch0.filter(row => row.parent_id === member.id);
      for (const row of rows0) next.push(row);
      const rows1 = batch1.filter(row => row.parent_id === member.id);
      for (const row of rows1) next.push(row);
      const rows2 = batch2.filter(row => row.parent_id === member.id);
      for (const row of rows2) next.push(row);
    }
    return next;
  }

  function loaders(parent) {
    switch (parent.node_type) {
      case 'Incident': return [loadRequires];
      case 'Task': return [loadSubtask, loadChecks, loadRecords];
      case 'Checkpoint': return [loadCorrective];
      case 'Event': return [];
      default: throw new Error('Unexpected domain node type');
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
        if (siblings.length) pending.push({task, siblings});
      }
    }
    for (const {task, siblings} of pending) {
      for (const child of siblings) record(child);
      for (const row of (await task.next()).value) next.push(row);
    }
    level = next;
  }
  return {trace, visited: trace.length, max_depth, metrics};
}

module.exports = {workflow};
