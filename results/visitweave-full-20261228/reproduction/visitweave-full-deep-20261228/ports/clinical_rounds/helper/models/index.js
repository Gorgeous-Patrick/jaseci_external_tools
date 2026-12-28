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
  operational: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_clinical_rounds_rootchildren', timestamps: false, freezeTableName: true});
const HasWardChildren = sequelize.define('HasWardChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  beds: {type: DataTypes.INTEGER},
  accepting: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_clinical_rounds_haswardchildren', timestamps: false, freezeTableName: true});
const SubwardChildren = sequelize.define('SubwardChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  beds: {type: DataTypes.INTEGER},
  accepting: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_clinical_rounds_subwardchildren', timestamps: false, freezeTableName: true});
const HasRoomChildren = sequelize.define('HasRoomChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  capacity: {type: DataTypes.INTEGER},
  open: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_clinical_rounds_hasroomchildren', timestamps: false, freezeTableName: true});
const HousesChildren = sequelize.define('HousesChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  acuity: {type: DataTypes.INTEGER},
  admitted: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_clinical_rounds_houseschildren', timestamps: false, freezeTableName: true});
const HasTestChildren = sequelize.define('HasTestChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  reading: {type: DataTypes.INTEGER},
  valid: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_clinical_rounds_hastestchildren', timestamps: false, freezeTableName: true});
module.exports = {RootChildren, HasWardChildren, SubwardChildren, HasRoomChildren, HousesChildren, HasTestChildren};
