'use strict';

// Direct typed ORM reads and FIFO scheduling; no batching or recursive SQL.
const Sequelize = require("sequelize");
const {
  RootChildren,
  ProducedByChildren,
  CertifiedByChildren,
  UsesInputChildren,
  FromBatchChildren
} = require('./models');
async function workflow(actor, input) {
  const threshold = input.threshold === undefined ? 25 : input.threshold;
  const trace = [];
  let max_depth = 0;
  const metrics = {
    "batch_units": 0,
    "process_energy": 0,
    "input_volume": 0,
    "certificate_score": 0,
    "weak_certificates": 0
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
      case 'Batch':
        {
          metrics.batch_units += current.units;
          break;
        }
      case 'Process':
        {
          metrics.process_energy += current.energy;
          break;
        }
      case 'Input':
        {
          metrics.input_volume += current.volume;
          break;
        }
      case 'Certificate':
        {
          metrics.certificate_score += current.score;
          if (current.score < threshold) metrics.weak_certificates += 1;
          break;
        }
      default:
        throw new Error('Unexpected domain node type');
    }
  }
  async function* loadProducedBy(parent) {
    const siblings = await ProducedByChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        approved: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const usesinputchildrens_qcnz = await UsesInputChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        usable: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = usesinputchildrens_qcnz.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadCertifiedBy(parent) {
    const siblings = await CertifiedByChildren.findAll({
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
  async function* loadUsesInput(parent) {
    const siblings = await UsesInputChildren.findAll({
      where: {
        parent_id: parent.id,
        owner_id: actor,
        usable: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    yield siblings;
    const next = [];
    if (!siblings.length) return next;
    const frombatchchildrens_n5ty = await FromBatchChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        released: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = frombatchchildrens_n5ty.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
    }
    return next;
  }
  async function* loadFromBatch(parent) {
    const siblings = await FromBatchChildren.findAll({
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
    const producedbychildrens_dxl7 = await ProducedByChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        approved: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    const certifiedbychildrens_9410 = await CertifiedByChildren.findAll({
      where: {
        parent_id: siblings.map(data => data.id),
        owner_id: actor,
        valid: true
      },
      order: [['seq', 'ASC'], ['edge_id', 'ASC']]
    });
    for (let i = 0; i < siblings.length; i++) {
      const member = siblings[i];
      const rows0 = producedbychildrens_dxl7.filter(x => x.parent_id === member.id);
      for (const row of rows0) next.push(row);
      const rows1 = certifiedbychildrens_9410.filter(x => x.parent_id === member.id);
      for (const row of rows1) next.push(row);
    }
    return next;
  }
  function loaders(parent) {
    switch (parent.node_type) {
      case 'Batch':
        return [loadProducedBy, loadCertifiedBy];
      case 'Process':
        return [loadUsesInput];
      case 'Input':
        return [loadFromBatch];
      case 'Certificate':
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