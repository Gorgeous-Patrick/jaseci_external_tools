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
  capacity: {type: DataTypes.INTEGER},
  energized: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_energy_distribution_rootchildren', timestamps: false, freezeTableName: true});
const FeedsLineChildren = sequelize.define('FeedsLineChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  loss: {type: DataTypes.INTEGER},
  closed: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_energy_distribution_feedslinechildren', timestamps: false, freezeTableName: true});
const SuppliesChildren = sequelize.define('SuppliesChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  capacity: {type: DataTypes.INTEGER},
  energized: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_energy_distribution_supplieschildren', timestamps: false, freezeTableName: true});
const MeasuresChildren = sequelize.define('MeasuresChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  demand: {type: DataTypes.INTEGER},
  connected: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_energy_distribution_measureschildren', timestamps: false, freezeTableName: true});
module.exports = {RootChildren, FeedsLineChildren, SuppliesChildren, MeasuresChildren};
