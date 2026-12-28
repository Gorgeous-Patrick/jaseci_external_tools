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
  hours: {type: DataTypes.INTEGER},
  published: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_curriculum_modules_rootchildren', timestamps: false, freezeTableName: true});
const SubmoduleChildren = sequelize.define('SubmoduleChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  hours: {type: DataTypes.INTEGER},
  published: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_curriculum_modules_submodulechildren', timestamps: false, freezeTableName: true});
const TeachesChildren = sequelize.define('TeachesChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  minutes: {type: DataTypes.INTEGER},
  released: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_curriculum_modules_teacheschildren', timestamps: false, freezeTableName: true});
const PracticesChildren = sequelize.define('PracticesChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  points: {type: DataTypes.INTEGER},
  enabled: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_curriculum_modules_practiceschildren', timestamps: false, freezeTableName: true});
module.exports = {RootChildren, SubmoduleChildren, TeachesChildren, PracticesChildren};
