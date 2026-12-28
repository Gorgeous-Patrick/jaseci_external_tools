'use strict';
const {DataTypes} = require('sequelize');
const sequelize = require('../sequelize');
const PermissionObject = sequelize.define('PermissionObject', {
  id: {type: DataTypes.UUID, primaryKey: true},
  owner_id: DataTypes.UUID,
  key: DataTypes.TEXT,
  kind: DataTypes.TEXT
}, {tableName: 'vw_fga_object', timestamps: false});
const GrantForObject = sequelize.define('GrantForObject', {
  id: DataTypes.UUID,
  owner_id: DataTypes.UUID,
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: DataTypes.UUID,
  seq: DataTypes.BIGINT,
  key: DataTypes.TEXT,
  subject: DataTypes.TEXT,
  not_before: DataTypes.INTEGER,
  expires: DataTypes.INTEGER
}, {tableName: 'vw_fga_grant', timestamps: false});
const TupleForObject = sequelize.define('TupleForObject', {
  id: DataTypes.UUID,
  owner_id: DataTypes.UUID,
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: DataTypes.UUID,
  seq: DataTypes.BIGINT,
  key: DataTypes.TEXT,
  relation: DataTypes.TEXT,
  position: DataTypes.INTEGER,
  not_before: DataTypes.INTEGER,
  expires: DataTypes.INTEGER
}, {tableName: 'vw_fga_tuple', timestamps: false});
const TargetForTuple = sequelize.define('TargetForTuple', {
  id: DataTypes.UUID,
  owner_id: DataTypes.UUID,
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: DataTypes.UUID,
  seq: DataTypes.BIGINT,
  key: DataTypes.TEXT,
  kind: DataTypes.TEXT
}, {tableName: 'vw_fga_target', timestamps: false});
module.exports = {PermissionObject, GrantForObject, TupleForObject, TargetForTuple};
