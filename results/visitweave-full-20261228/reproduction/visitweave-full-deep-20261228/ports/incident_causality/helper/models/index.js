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
  severity: {type: DataTypes.INTEGER},
  active: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_incident_causality_rootchildren', timestamps: false, freezeTableName: true});
const RequiresChildren = sequelize.define('RequiresChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  effort: {type: DataTypes.INTEGER},
  required: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_incident_causality_requireschildren', timestamps: false, freezeTableName: true});
const SubtaskChildren = sequelize.define('SubtaskChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  effort: {type: DataTypes.INTEGER},
  required: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_incident_causality_subtaskchildren', timestamps: false, freezeTableName: true});
const ChecksChildren = sequelize.define('ChecksChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  failures: {type: DataTypes.INTEGER},
  applicable: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_incident_causality_checkschildren', timestamps: false, freezeTableName: true});
const RecordsChildren = sequelize.define('RecordsChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  minutes: {type: DataTypes.INTEGER},
  confirmed: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_incident_causality_recordschildren', timestamps: false, freezeTableName: true});
const CorrectiveChildren = sequelize.define('CorrectiveChildren', {
  id: {type: DataTypes.UUID},
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: {type: DataTypes.UUID},
  owner_id: {type: DataTypes.UUID},
  seq: {type: DataTypes.BIGINT},
  key: {type: DataTypes.TEXT},
  level: {type: DataTypes.INTEGER},
  node_type: {type: DataTypes.TEXT},
  effort: {type: DataTypes.INTEGER},
  required: {type: DataTypes.BOOLEAN},
}, {tableName: 'vw_ext_incident_causality_correctivechildren', timestamps: false, freezeTableName: true});
module.exports = {RootChildren, RequiresChildren, SubtaskChildren, ChecksChildren, RecordsChildren, CorrectiveChildren};
