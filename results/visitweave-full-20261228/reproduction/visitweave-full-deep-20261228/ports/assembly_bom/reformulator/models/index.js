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
  overhead: {type: DataTypes.INTEGER},
  released: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_assembly_bom_rootchildren', timestamps: false, freezeTableName: true});
const SubassemblyChildren = sequelize.define('SubassemblyChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  overhead: {type: DataTypes.INTEGER},
  released: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_assembly_bom_subassemblychildren', timestamps: false, freezeTableName: true});
const ConsumesChildren = sequelize.define('ConsumesChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  mass: {type: DataTypes.INTEGER},
  available: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_assembly_bom_consumeschildren', timestamps: false, freezeTableName: true});
module.exports = {RootChildren, SubassemblyChildren, ConsumesChildren};
