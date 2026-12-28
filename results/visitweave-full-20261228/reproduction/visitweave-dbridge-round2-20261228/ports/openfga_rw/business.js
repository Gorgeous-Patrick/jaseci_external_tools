'use strict';
const {PermissionObject, GrantForObject, TupleForObject, TargetForTuple} = require('./models');

// Explicit front insertion matches PermissionVisit's serial DFS visit schedule.
async function workflow(actor, input) {
  const first = await PermissionObject.findOne({where: {id: input.target_id, owner_id: actor}});
  if (first === null) throw new Error('Permission origin not found for actor');
  const user = input.user, now = input.now ?? 100, maxDepth = input.max_depth ?? 32;
  const pending = [{type: 'object', row: first, path: new Set(), depth: 0}];
  // All caches are request-local. Actor, query shape/order and transaction are fixed
  // within this invocation; the target-query cache therefore keys by tuple UUID.
  // Cache only relationship results, never authorization/path/depth decisions.
  const grantCache = new Map(), tupleCache = new Map(), targetCache = new Map();
  while (pending.length > 0) {
    const context = pending.shift(), here = context.row;
    if (context.type === 'object') {
      if (context.depth === maxDepth) throw new Error('Resolution depth exceeded');
      if (context.path.has(here.key)) continue;
      const branch = new Set(context.path); branch.add(here.key);
      let grants;
      if (!grantCache.has(here.key)) {
        grants = await GrantForObject.findAll({
          where: {parent_id: here.id, owner_id: actor, subject: user},
          order: [['seq','ASC'], ['edge_id','ASC']],
        });
        grantCache.set(here.key, grants);
      } else grants = grantCache.get(here.key);
      for (let i = 0; i < grants.length; i++) {
        if (grants[i].not_before <= now && now < grants[i].expires) return {allowed: true};
      }
      let tuples;
      if (!tupleCache.has(here.key)) {
        tuples = await TupleForObject.findAll({
          where: {parent_id: here.id, owner_id: actor},
          order: [['seq','ASC'], ['edge_id','ASC']],
        });
        tupleCache.set(here.key, tuples);
      } else tuples = tupleCache.get(here.key);
      tuples.sort((a,b) => a.position-b.position);
      const next = [];
      for (let i = 0; i < tuples.length; i++)
        next.push({type: 'tuple', row: tuples[i], path: branch, depth: context.depth});
      pending.unshift(...next);
    } else if (here.not_before <= now && now < here.expires) {
      let targets;
      if (!targetCache.has(here.id)) {
        targets = await TargetForTuple.findAll({
          where: {parent_id: here.id, owner_id: actor},
          order: [['seq','ASC'], ['edge_id','ASC']],
        });
        targetCache.set(here.id, targets);
      } else targets = targetCache.get(here.id);
      if (targets.length !== 1) throw new Error('Userset tuple must name one object');
      pending.unshift({type: 'object', row: targets[0], path: context.path, depth: context.depth+1});
    }
  }
  return {allowed: false};
}
module.exports = {workflow};

// Each invocation creates fresh original request-local caches.
async function readWrite(actor,input,transaction) {
 const before=await workflow(actor,input);
 const changed=await require('./mutation').change(actor,input.mutation_target_id,'DirectGrant','expires',input.new_expires,transaction);
 const after=await workflow(actor,input);
 return {before,after,...changed};
}
module.exports.readWrite=readWrite;
