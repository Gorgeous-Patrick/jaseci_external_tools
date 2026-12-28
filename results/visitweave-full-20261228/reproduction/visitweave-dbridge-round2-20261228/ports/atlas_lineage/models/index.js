'use strict';
const {DataTypes} = require('sequelize');
const sequelize = require('../sequelize');
const Dataset = sequelize.define('Dataset', {
  id: {type: DataTypes.UUID, primaryKey: true}, owner_id: DataTypes.UUID,
  key: DataTypes.TEXT, guid: DataTypes.TEXT, type_name: DataTypes.TEXT,
  name: DataTypes.TEXT, qualified_name: DataTypes.TEXT, status: DataTypes.TEXT,
}, {tableName: 'vw_atlas_dataset', timestamps: false});
const InputForDataset = sequelize.define('InputForDataset', {
  id: DataTypes.UUID, owner_id: DataTypes.UUID,
  edge_id: {type: DataTypes.UUID, primaryKey: true}, parent_id: DataTypes.UUID, seq: DataTypes.BIGINT,
  relationship_guid: DataTypes.TEXT, process_guid: DataTypes.TEXT, dataset_guid: DataTypes.TEXT,
  key: DataTypes.TEXT, guid: DataTypes.TEXT, type_name: DataTypes.TEXT,
  name: DataTypes.TEXT, qualified_name: DataTypes.TEXT, status: DataTypes.TEXT,
}, {tableName: 'vw_atlas_input', timestamps: false});
const OutputForProcess = sequelize.define('OutputForProcess', {
  id: DataTypes.UUID, owner_id: DataTypes.UUID,
  edge_id: {type: DataTypes.UUID, primaryKey: true}, parent_id: DataTypes.UUID, seq: DataTypes.BIGINT,
  relationship_guid: DataTypes.TEXT, process_guid: DataTypes.TEXT, dataset_guid: DataTypes.TEXT,
  key: DataTypes.TEXT, guid: DataTypes.TEXT, type_name: DataTypes.TEXT,
  name: DataTypes.TEXT, qualified_name: DataTypes.TEXT, status: DataTypes.TEXT,
}, {tableName: 'vw_atlas_output', timestamps: false});
module.exports = {Dataset, InputForDataset, OutputForProcess};
