'use strict';
const {Page, Child, Parent} = require('./models');

async function workflow(actor, input) {
  let page = await Page.findOne({where: {owner_id: actor, id: input.target_id}});
  if (!page) throw new Error('Missing page');
  const current = page.key, rootline = new Set(), branches = new Set(), rows = [];
  while (true) {
    if (rootline.has(page.key)) throw new Error('Invalid rootline');
    rootline.add(page.key);
    if (!page.parent_id) break;
    const parents = await Parent.findAll({where: {owner_id: actor, origin: page.id}});
    if (parents.length !== 1) throw new Error('Expected one parent');
    page = parents[0];
  }
  async function display(here, level) {
    const active = rootline.has(here.key);
    if (level > 0) rows.push({page: here.key, title: here.caption,
      parent: here.parent_id, level, active, current: current === here.key,
      submenu_state: branches.has(here.key)});
    if (level >= input.max_level) return;
    if (level && !input.expand_all && !active && !input.always_open.includes(here.key)) return;
    const children = await Child.findAll({where: {owner_id: actor, origin: here.id, enabled: true},
      order: [['position','ASC']]});
    if (input.show_substate && children.length) {
      const grandchildren = await Child.findAll({
        where: {owner_id: actor, origin: children.map(c => c.id), enabled: true}});
      for (const child of grandchildren) branches.add(child.parent_id);
    }
    for (const child of children) await display(child, level+1);
  }
  await display(page, 0);
  return {rows};
}
module.exports = {workflow};
