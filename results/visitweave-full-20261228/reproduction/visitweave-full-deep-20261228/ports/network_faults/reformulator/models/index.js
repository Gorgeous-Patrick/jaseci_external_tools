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
  power: {type: DataTypes.INTEGER},
  online: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_network_faults_rootchildren', timestamps: false, freezeTableName: true});
const HasRackChildren = sequelize.define('HasRackChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  load: {type: DataTypes.INTEGER},
  powered: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_network_faults_hasrackchildren', timestamps: false, freezeTableName: true});
const HasDeviceChildren = sequelize.define('HasDeviceChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  risk: {type: DataTypes.INTEGER},
  online: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_network_faults_hasdevicechildren', timestamps: false, freezeTableName: true});
const UplinkChildren = sequelize.define('UplinkChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  latency: {type: DataTypes.INTEGER},
  up: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_network_faults_uplinkchildren', timestamps: false, freezeTableName: true});
const ReachesChildren = sequelize.define('ReachesChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  power: {type: DataTypes.INTEGER},
  online: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_network_faults_reacheschildren', timestamps: false, freezeTableName: true});
module.exports = {RootChildren, HasRackChildren, HasDeviceChildren, UplinkChildren, ReachesChildren};
