'use strict';
const {Page, Child} = require('./models');

async function workflow(actor, input) {
  const root = await Page.findOne({where: {owner_id: actor, id: input.target_id}});
  if (!root) throw new Error('Missing page');
  const branches = new Set(), rows = [];
  async function display(here, level) {
    if (level > 0) {
      if (here.guest_only && input.member) return;
      if (here.restricted && !input.show_protected &&
          !(input.member && here.groups.some(g => input.group_ids.includes(g)))) return;
      rows.push({page: here.key, parent: here.parent_id, title: here.title, level,
        protected: here.restricted});
      if (!branches.has(here.key) || (input.max_level && level >= input.max_level)) return;
    }
    const pages = await Child.findAll({
      where: {owner_id: actor, origin: here.id, published: true, hidden: false},
      order: [['position','ASC']]});
    if (pages.length) {
      const children = await Child.findAll({
        where: {owner_id: actor, origin: pages.map(p => p.id), published: true, hidden: false}});
      for (const child of children) branches.add(child.parent_id);
    }
    for (const page of pages) await display(page, level+1);
  }
  await display(root, 0);
  return {rows};
}
module.exports = {workflow};
