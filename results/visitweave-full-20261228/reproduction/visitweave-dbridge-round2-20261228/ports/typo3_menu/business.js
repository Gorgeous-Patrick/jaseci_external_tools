'use strict';
const {col, fn} = require('sequelize');
const {Page, Child, Parent} = require('./models');

async function workflow(actor, input) {
  let page = await Page.findOne({where: {owner_id: actor, id: input.target_id}});
  if (!page) throw new Error('Missing page');
  const current = page.key, rootline = new Set(), rows = [];
  while (true) {
    if (rootline.has(page.key)) throw new Error('Invalid rootline');
    rootline.add(page.key);
    if (!page.parent_id) break;
    const parents = await Parent.findAll({where: {owner_id: actor, origin: page.id}});
    if (parents.length !== 1) throw new Error('Expected one parent');
    page = parents[0];
  }
  async function display(here, level, hasChildren) {
    const active = rootline.has(here.key) || input.always_open.includes(here.key);
    if (level > 0) rows.push({page: here.key, title: here.caption,
      parent: here.parent_id, level, active, current: current === here.key,
      submenu_state: Boolean(hasChildren)});
    if (level >= input.max_level || (level && !input.expand_all && !active)) return;
    if (hasChildren === false) return;
    const children = await Child.findAll({
      where: {owner_id: actor, origin: here.id, enabled: true}, order: [['position','ASC']]});
    const branches = new Set();
    if (input.show_substate && children.length) {
      const keys = await Child.findAll({
        attributes: [[fn('DISTINCT', col('parent_id')), 'parent_id']],
        where: {owner_id: actor, origin: children.map(c => c.id), enabled: true},
        raw: true,
      });
      for (const row of keys) branches.add(row.parent_id);
    }
    for (const child of children) await display(child, level + 1, input.show_substate ? branches.has(child.key) : undefined);
  }
  await display(page, 0);
  return {rows};
}
module.exports = {workflow};
