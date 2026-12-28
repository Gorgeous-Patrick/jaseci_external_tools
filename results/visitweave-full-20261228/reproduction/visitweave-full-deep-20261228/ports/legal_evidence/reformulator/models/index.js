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
  disputed: {type: DataTypes.INTEGER},
  open: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_legal_evidence_rootchildren', timestamps: false, freezeTableName: true});
const SchedulesChildren = sequelize.define('SchedulesChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  minutes: {type: DataTypes.INTEGER},
  held: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_legal_evidence_scheduleschildren', timestamps: false, freezeTableName: true});
const PresentsChildren = sequelize.define('PresentsChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  weight: {type: DataTypes.INTEGER},
  admissible: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_legal_evidence_presentschildren', timestamps: false, freezeTableName: true});
const SupportedByChildren = sequelize.define('SupportedByChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  authority: {type: DataTypes.INTEGER},
  accepted: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_legal_evidence_supportedbychildren', timestamps: false, freezeTableName: true});
const CitesCaseChildren = sequelize.define('CitesCaseChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  disputed: {type: DataTypes.INTEGER},
  open: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_legal_evidence_citescasechildren', timestamps: false, freezeTableName: true});
module.exports = {RootChildren, SchedulesChildren, PresentsChildren, SupportedByChildren, CitesCaseChildren};
