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
  flow: {type: DataTypes.INTEGER},
  open: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_watershed_reaches_rootchildren', timestamps: false, freezeTableName: true});
const FeedsChildren = sequelize.define('FeedsChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  flow: {type: DataTypes.INTEGER},
  open: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_watershed_reaches_feedschildren', timestamps: false, freezeTableName: true});
module.exports = {RootChildren, FeedsChildren};
