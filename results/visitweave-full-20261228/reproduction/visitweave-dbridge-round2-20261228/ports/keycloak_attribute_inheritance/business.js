'use strict';
const {UserAccount, Attribute, MemberGroup, ParentGroup} = require('./models');

async function workflow(actor, input) {
  const user = await UserAccount.findOne({where: {id: input.target_id, owner_id: actor}});
  if (user === null) throw new Error('User origin not found for actor');
  const group_entries = [], parent_reads = [], user_attribute_rows = [];
  // Request-local raw relationship results. Actor, attribute name, transaction
  // and query ordering are fixed for this invocation; empty rows are cached too.
  // Do not cache inherited values: every logical group visit remains observable.
  const groupAttributeCache = new Map();
  async function groupValues(group) {
    group_entries.push(group.key);
    let attributes = groupAttributeCache.get(group.id);
    if (attributes === undefined) {
      attributes = await Attribute.findAll({
        where: {parent_id: group.id, owner_id: actor, name: input.attribute_name},
      });
      groupAttributeCache.set(group.id, attributes);
    }
    const values = new Set();
    for (let i = 0; i < attributes.length; i++) values.add(attributes[i].value);
    if ((values.size === 0 || input.aggregate) && group.parent_key !== null) {
      parent_reads.push(group.key);
      const parents = await ParentGroup.findAll({where: {child_id: group.id, owner_id: actor}});
      if (parents.length !== 1 || parents[0].key !== group.parent_key)
        throw new Error('Group parent foreign key mismatch');
      const inherited = await groupValues(parents[0]);
      for (const value of inherited) values.add(value);
    }
    return values;
  }
  const attributes = await Attribute.findAll({
    attributes: ['key', 'value'],
    where: {parent_id: user.id, owner_id: actor, name: input.attribute_name},
    order: [['position', 'ASC']],
  });
  const local_values = [];
  for (let i = 0; i < attributes.length; i++) {
    user_attribute_rows.push(attributes[i].key);
    local_values.push(attributes[i].value);
  }
  const values = new Set();
  if (local_values.length) {
    if (!input.aggregate) return {values: local_values, collection_kind: 'list',
      group_entries, parent_reads, user_attribute_rows};
    for (const value of local_values) values.add(value);
  }
  const groups = await MemberGroup.findAll({
    where: {user_id: user.id, owner_id: actor}, order: [['port_order', 'ASC']],
  });
  for (let i = 0; i < groups.length; i++) {
    const found = await groupValues(groups[i]);
    if (found.size) {
      for (const value of found) values.add(value);
      if (!input.aggregate) break;
    }
  }
  return {values: [...values].sort(), collection_kind: 'set',
    group_entries, parent_reads, user_attribute_rows};
}
module.exports = {workflow};
