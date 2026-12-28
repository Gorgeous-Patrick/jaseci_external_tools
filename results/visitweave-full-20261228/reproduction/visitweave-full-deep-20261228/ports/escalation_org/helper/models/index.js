'use strict';
const {DataTypes} = require('sequelize');
const sequelize = require('../sequelize');
const RootChildren = sequelize.define('RootChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  allocation: {type: DataTypes.INTEGER},
  approved: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_escalation_org_rootchildren', timestamps: false, freezeTableName: true});
const DelegatesChildren = sequelize.define('DelegatesChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  allocation: {type: DataTypes.INTEGER},
  approved: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_escalation_org_delegateschildren', timestamps: false, freezeTableName: true});
const EmploysChildren = sequelize.define('EmploysChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  salary: {type: DataTypes.INTEGER},
  employed: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_escalation_org_employschildren', timestamps: false, freezeTableName: true});
module.exports = {RootChildren, DelegatesChildren, EmploysChildren};
