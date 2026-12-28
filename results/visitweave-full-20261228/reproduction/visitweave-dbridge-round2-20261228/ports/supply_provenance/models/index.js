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
  units: {type: DataTypes.INTEGER},
  released: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_supply_provenance_rootchildren', timestamps: false, freezeTableName: true});
const ProducedByChildren = sequelize.define('ProducedByChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  energy: {type: DataTypes.INTEGER},
  approved: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_supply_provenance_producedbychildren', timestamps: false, freezeTableName: true});
const CertifiedByChildren = sequelize.define('CertifiedByChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  score: {type: DataTypes.INTEGER},
  valid: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_supply_provenance_certifiedbychildren', timestamps: false, freezeTableName: true});
const UsesInputChildren = sequelize.define('UsesInputChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  volume: {type: DataTypes.INTEGER},
  usable: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_supply_provenance_usesinputchildren', timestamps: false, freezeTableName: true});
const FromBatchChildren = sequelize.define('FromBatchChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  units: {type: DataTypes.INTEGER},
  released: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_supply_provenance_frombatchchildren', timestamps: false, freezeTableName: true});
module.exports = {RootChildren, ProducedByChildren, CertifiedByChildren, UsesInputChildren, FromBatchChildren};
