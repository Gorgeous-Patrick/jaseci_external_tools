'use strict';
const {QueryTypes}=require('sequelize');
const {Concept, Membership, MemberConcept} = require('./models');

// Preserve occurrence output and recursive DFS expansion. Seen suppresses only
// expansion, never the member occurrence. The initial concept is also expanded
// when is_set=false, exactly as the Jac entry ability does.

// Correlated read followed by reconstruction at the original consumer.
async function joinedRead(actor, origin, transaction) {
  const rows = await Membership.sequelize.query(`
    SELECT p.edge_id AS occurrence, p.edge_id AS p_edge_id, p.parent_id AS p_parent_id, p.owner_id AS p_owner_id, p.id AS p_id, p.key AS p_key, p.sort_weight AS p_sort_weight,
           m.edge_id AS m_edge_id, m.member_id AS m_member_id, m.id AS m_id, m.owner_id AS m_owner_id, m.key AS m_key, m.is_set AS m_is_set, m.retired AS m_retired
    FROM vw_rf_om_membership p
    LEFT JOIN LATERAL (
      SELECT t.* FROM vw_rf_om_member_concept t WHERE t.member_id=p.id AND t.owner_id=:actor
    ) m ON TRUE
    WHERE p.owner_id=:actor AND p.parent_id=:origin ORDER BY p.sort_weight`.trim().split(/\s+/).join(" "), {
      replacements: {actor, origin}, transaction, type: QueryTypes.SELECT
    });
  const positions = new Map(), outer = [], inner = [];
  for (const r of rows) {
    if (!positions.has(r.occurrence)) {
      positions.set(r.occurrence,outer.length);
      outer.push({edge_id: r.p_edge_id, parent_id: r.p_parent_id, owner_id: r.p_owner_id, id: r.p_id, key: r.p_key, sort_weight: r.p_sort_weight});
      inner.push([]);
    }
    if (r.m_edge_id !== null)
      inner[positions.get(r.occurrence)].push({edge_id: r.m_edge_id, member_id: r.m_member_id, id: r.m_id, owner_id: r.m_owner_id, key: r.m_key, is_set: r.m_is_set, retired: r.m_retired});
  }
  return [outer, inner];
}

async function workflow(actor, input, transaction) {
  const start = await Concept.findOne({where: {id: input.target_id, owner_id: actor}});
  if (start === null) throw new Error('Concept origin not found for actor');
  const concepts = [], expanded = [], member_rows = [], seen = new Set();
  async function expand(current) {
    if (seen.has(current.key)) return;
    seen.add(current.key);
    expanded.push(current.key);
    const [members, perRow] = await joinedRead(actor, current.id, transaction);
    for (let i = 0; i < members.length; i++) {
      const member = members[i];
      const children = perRow[i];
      if (children.length !== 1) throw new Error('Membership must name one Concept');
      const child = children[0];
      member_rows.push(member.key);
      concepts.push(child.key);
      if (child.is_set) await expand(child);
    }
  }
  await expand(start);
  return {concepts, expanded, member_rows, membership_lookups: expanded.length};
}
module.exports = {workflow};
