'use strict';
const {DataTypes} = require('sequelize');
const sequelize = require('../sequelize');

const Folder = sequelize.define('Folder', {
  id: {type: DataTypes.UUID, primaryKey: true}, owner_id: DataTypes.UUID,
  name: DataTypes.TEXT, created_at: DataTypes.TEXT, updated_at: DataTypes.TEXT,
  trashed: DataTypes.BOOLEAN,
}, {tableName: 'vw_folder', timestamps: false});

const ChildFolder = sequelize.define('ChildFolder', {
  edge_id: {type: DataTypes.UUID, primaryKey: true}, parent_id: DataTypes.UUID,
  owner_id: DataTypes.UUID, id: DataTypes.UUID, seq: DataTypes.BIGINT,
  name: DataTypes.TEXT, created_at: DataTypes.TEXT, updated_at: DataTypes.TEXT,
  trashed: DataTypes.BOOLEAN,
}, {tableName: 'vw_child_folder', timestamps: false});

module.exports = {Folder, ChildFolder};
