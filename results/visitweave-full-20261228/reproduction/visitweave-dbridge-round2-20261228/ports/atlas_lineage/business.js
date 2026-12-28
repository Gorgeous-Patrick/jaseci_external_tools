'use strict';
const {Dataset, InputForDataset, OutputForProcess} = require('./models');

// Original semantic port of Atlas dataset-root OUTPUT/depth0 DFS.
// Two ordinary origin-bound reads, explicit visited recursion, no hand batching.
async function workflow(actor, input) {
  const first = await Dataset.findOne({where: {id: input.target_id, owner_id: actor}});
  if (first === null) throw new Error('Atlas dataset origin not found for actor');
  const seen = new Set(), headers = [], relations = [];
  // Same accepted request-local raw relationship cache as the FIFO input.
  // Actor/query/order/transaction are fixed; preserve repeated process effects.
  const processOutputCache = new Map();

  async function traverse(dataset) {
    if (seen.has(dataset.guid)) return;
    seen.add(dataset.guid);
    const inputs = await InputForDataset.findAll({
      where: {parent_id: dataset.id, owner_id: actor},
      order: [['seq', 'ASC'], ['edge_id', 'ASC']],
    });
    for (let i = 0; i < inputs.length; i++) {
      const process = inputs[i];
      let outputs;
      if (!processOutputCache.has(process.id)) {
        outputs = await OutputForProcess.findAll({
          where: {parent_id: process.id, owner_id: actor},
          order: [['seq', 'ASC'], ['edge_id', 'ASC']],
        });
        processOutputCache.set(process.id, outputs);
      } else outputs = processOutputCache.get(process.id);
      for (let j = 0; j < outputs.length; j++) {
        const target = outputs[j];
        // Upstream adds both relationships and endpoint headers before descent.
        headers.push({guid: dataset.guid, type_name: dataset.type_name, name: dataset.name,
          qualified_name: dataset.qualified_name, status: dataset.status});
        headers.push({guid: process.guid, type_name: process.type_name, name: process.name,
          qualified_name: process.qualified_name, status: process.status});
        headers.push({guid: target.guid, type_name: target.type_name, name: target.name,
          qualified_name: target.qualified_name, status: target.status});
        relations.push({fromEntityId: process.dataset_guid,
          toEntityId: process.process_guid, relationshipId: process.relationship_guid});
        relations.push({fromEntityId: target.process_guid,
          toEntityId: target.dataset_guid, relationshipId: target.relationship_guid});
        if (!seen.has(target.guid)) await traverse(target);
      }
    }
  }
  await traverse(first);
  return assemble(first.guid, headers, relations);
}

// Output normalization only; no graph traversal, database or reference oracle.
function assemble(rootGuid, headers, relations) {
  const triples = new Map(), referenced = new Set();
  for (const row of relations) {
    const triple = [row.fromEntityId, row.toEntityId, row.relationshipId];
    triples.set(JSON.stringify(triple), triple);
    referenced.add(triple[0]); referenced.add(triple[1]);
  }
  const byGuid = new Map();
  for (const row of headers) {
    if (!referenced.has(row.guid)) continue;
    const header = {guid: row.guid, typeName: row.type_name, name: row.name,
      attributes: {qualifiedName: row.qualified_name}, status: row.status};
    if (byGuid.has(row.guid) && JSON.stringify(byGuid.get(row.guid)) !== JSON.stringify(header))
      throw new Error('Conflicting immutable entity headers');
    byGuid.set(row.guid, header);
  }
  if (byGuid.size !== referenced.size) throw new Error('Missing collected lineage entity header');
  const sortedTriples = [...triples.values()].sort((a, b) => {
    for (let i = 0; i < 3; i++) {if (a[i] < b[i]) return -1; if (a[i] > b[i]) return 1;}
    return 0;
  });
  return {baseEntityGuid: rootGuid, lineageDirection: 'OUTPUT', lineageDepth: 0,
    guidEntityMap: Object.fromEntries([...byGuid.entries()].sort((a,b) => a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0)),
    relations: sortedTriples.map(([fromEntityId,toEntityId,relationshipId]) =>
      ({fromEntityId,toEntityId,relationshipId}))};
}
module.exports = {workflow, assemble};
