-- Ordinary non-materialized views over unchanged anchors; no extra indexes or stored closure.
-- Verified single-owner, directed typed fixture subset only.

CREATE VIEW vw_fga_object AS
SELECT n.id,
 n.root_id AS owner_id,
 n.props->'archetype'->>'key' AS key,
 n.props->'archetype'->>'kind' AS kind
FROM anchors n
WHERE n.kind='NodeAnchor' AND n.arch_type='PermissionObject';

CREATE VIEW vw_fga_grant AS
SELECT n.id,
 n.root_id AS owner_id,
 e.id AS edge_id,
 e.src AS parent_id,
 e.seq,
 n.props->'archetype'->>'key' AS key,
 n.props->'archetype'->>'subject' AS subject,
 (n.props->'archetype'->>'not_before')::integer AS not_before,
 (n.props->'archetype'->>'expires')::integer AS expires
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE n.kind='NodeAnchor' AND n.arch_type='DirectGrant' AND e.kind='EdgeAnchor' AND e.arch_type='HasGrant' AND NOT e.undirected AND e.root_id=n.root_id;

CREATE VIEW vw_fga_tuple AS
SELECT n.id,
 n.root_id AS owner_id,
 e.id AS edge_id,
 e.src AS parent_id,
 e.seq,
 n.props->'archetype'->>'key' AS key,
 n.props->'archetype'->>'relation' AS relation,
 (n.props->'archetype'->>'position')::integer AS position,
 (n.props->'archetype'->>'not_before')::integer AS not_before,
 (n.props->'archetype'->>'expires')::integer AS expires
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE n.kind='NodeAnchor' AND n.arch_type='UsersetTuple' AND e.kind='EdgeAnchor' AND e.arch_type='HasUserset' AND NOT e.undirected AND e.root_id=n.root_id;

CREATE VIEW vw_fga_target AS
SELECT n.id,
 n.root_id AS owner_id,
 e.id AS edge_id,
 e.src AS parent_id,
 e.seq,
 n.props->'archetype'->>'key' AS key,
 n.props->'archetype'->>'kind' AS kind
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE n.kind='NodeAnchor' AND n.arch_type='PermissionObject' AND e.kind='EdgeAnchor' AND e.arch_type='TupleTarget' AND NOT e.undirected AND e.root_id=n.root_id;
