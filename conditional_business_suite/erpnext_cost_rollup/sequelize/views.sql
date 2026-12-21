-- Ordinary non-materialized views over unchanged anchors; no extra indexes or stored closure.
-- Verified single-owner, directed typed fixture subset only.

CREATE VIEW vw_erp_bom AS
SELECT n.id,
 n.root_id AS owner_id,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'operating_cost')::double precision AS operating_cost,
 (n.props->'archetype'->>'quantity')::double precision AS quantity
FROM anchors n
WHERE n.kind='NodeAnchor' AND n.arch_type='BOM';

CREATE VIEW vw_erp_item AS
SELECT n.id,
 n.root_id AS owner_id,
 e.id AS edge_id,
 e.src AS parent_id,
 e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'stock_qty')::double precision AS stock_qty,
 (n.props->'archetype'->>'docstatus')::integer AS docstatus,
 (n.props->'archetype'->>'position')::integer AS position
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE n.kind='NodeAnchor' AND n.arch_type='BOMItem' AND e.kind='EdgeAnchor' AND e.arch_type='HasItem' AND NOT e.undirected AND e.root_id=n.root_id;

CREATE VIEW vw_erp_child AS
SELECT n.id,
 n.root_id AS owner_id,
 e.id AS edge_id,
 e.src AS parent_id,
 e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'operating_cost')::double precision AS operating_cost,
 (n.props->'archetype'->>'quantity')::double precision AS quantity
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE n.kind='NodeAnchor' AND n.arch_type='BOM' AND e.kind='EdgeAnchor' AND e.arch_type='SubAssembly' AND NOT e.undirected AND e.root_id=n.root_id;
