'use strict';
const {Page, Child} = require('./models');

// Reverse an actual NavChild for a nested starting container. Business keys
// alone need not be globally unique across the physical replicas.
Child.belongsTo(Page, {as: 'parent', foreignKey: 'origin', constraints: false});

async function workflow(actor, input) {
  const root = await Page.findOne({where: {owner_id: actor, id: input.target_id}});
  if (!root) throw new Error('Missing page');
  let ancestor = root;
  const seen = new Set();
  while (!ancestor.restricted && ancestor.parent_id) {
    if (seen.has(ancestor.key)) throw new Error('Cyclic page hierarchy');
    seen.add(ancestor.key);
    const links = await Child.findAll({
      attributes: ['origin'], where: {owner_id: actor, id: ancestor.id},
      include: [{model: Page, as: 'parent', where: {owner_id: actor}}]
    });
    if (links.length !== 1) throw new Error('Expected one parent');
    ancestor = links[0].parent;
  }

  const rows = [];
  // The configured starting page supplies inherited protection, not a row.
  async function expand(parent, level, inherited) {
    const pages = await Child.findAll({
      where: {owner_id: actor, origin: parent.id, published: true, hidden: false},
      order: [['position', 'ASC']]
    });
    if (!pages.length) return;

    const branches = new Set();
    if (!input.max_level || level < input.max_level) {
      // One projected batch, using the same validated relation fields as Jac.
      const links = await Child.findAll({
        attributes: ['parent_id', 'published', 'hidden'],
        where: {owner_id: actor, origin: pages.map(p => p.id)}, raw: true
      });
      for (const link of links) {
        if (link.published && !link.hidden) branches.add(link.parent_id);
      }
    }
    for (const page of pages) {
      const groups = page.restricted ? page.groups : inherited;
      if (page.guest_only && input.member) continue;
      if (groups !== null && !input.show_protected) {
        const granted = input.member
          ? groups.some(g => input.group_ids.includes(g))
          : groups.includes('-1');
        if (!granted) continue;
      }
      rows.push({page: page.key, parent: page.parent_id, title: page.title, level,
        protected: groups !== null});
      if (branches.has(page.key)) await expand(page, level + 1, groups);
    }
  }
  await expand(root, 1, ancestor.restricted ? ancestor.groups : null);
  return {rows};
}
module.exports = {workflow};
