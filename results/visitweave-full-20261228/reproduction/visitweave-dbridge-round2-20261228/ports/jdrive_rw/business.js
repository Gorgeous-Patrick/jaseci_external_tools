'use strict';
const {Folder, ChildFolder} = require('./models');

// Native jid() returns 32 hexadecimal characters; PostgreSQL UUID text has dashes.
function jid(value) { return value.replace(/-/g, ''); }

// Same validated rooted-tree subset as the original VisibleFolderTree walker.
// The queue models Jac FIFO visit scheduling. One child query supplies both path
// bookkeeping and scheduling; this does not introduce frontier batching.
async function tree(actor, input) {
  const first = await Folder.findOne({where: {id: input.folder_id, owner_id: actor}});
  if (first === null) throw new Error('Folder origin not found for actor');
  const start_id = jid(first.id);
  const entries = [];
  const depths = new Map([[start_id, 0]]);
  const paths = new Map([[start_id, first.name]]);
  const queue = [first];
  for (let cursor = 0; cursor < queue.length; cursor++) {
    const current = queue[cursor];
    const current_id = jid(current.id);
    const depth = depths.get(current_id) ?? 0;
    const path = paths.get(current_id) ?? current.name;
    entries.push({id: current_id, name: current.name, depth, path});
    const children = await ChildFolder.findAll({
      where: {parent_id: current.id, owner_id: actor, trashed: false},
      order: [['seq', 'ASC'], ['edge_id', 'ASC']],
    });
    for (let i = 0; i < children.length; i++) {
      const child = children[i];
      const child_id = jid(child.id);
      depths.set(child_id, depth + 1);
      paths.set(child_id, path + '/' + child.name);
      queue.push(child);
    }
  }
  // Fixture names are ASCII. This matches the Jac/Python path ordering exactly.
  entries.sort((left, right) => left.path < right.path ? -1 : left.path > right.path ? 1 : 0);
  return {id: start_id, entries};
}

module.exports = {tree};

// New read/write/read business workflow; original tree() above is unchanged.
async function readWrite(actor,input,transaction) {
 const before=await tree(actor,{folder_id:input.folder_id});
 const changed=await require('./mutation').change(actor,input.mutation_target_id,'Folder','trashed',input.new_trashed,transaction);
 const after=await tree(actor,{folder_id:input.folder_id});
 return {before:before.entries,after:after.entries,...changed};
}
module.exports.readWrite=readWrite;
