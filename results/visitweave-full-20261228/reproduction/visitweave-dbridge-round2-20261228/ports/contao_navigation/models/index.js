'use strict';
const {DataTypes} = require('sequelize');
const sequelize = require('../sequelize');
const Page = sequelize.define('Page', {
  id: {type: DataTypes.UUID, primaryKey: true},
  owner_id: DataTypes.UUID,
  key: DataTypes.TEXT,
  parent_id: DataTypes.TEXT,
  position: DataTypes.INTEGER,
  title: DataTypes.TEXT,
  published: DataTypes.BOOLEAN,
  hidden: DataTypes.BOOLEAN,
  guest_only: DataTypes.BOOLEAN,
  restricted: DataTypes.BOOLEAN,
  groups: DataTypes.JSONB,
}, {tableName: 'vw_menu_page', timestamps: false});
const Child = sequelize.define('Child', {
  id: DataTypes.UUID,
  owner_id: DataTypes.UUID,
  key: DataTypes.TEXT,
  parent_id: DataTypes.TEXT,
  position: DataTypes.INTEGER,
  title: DataTypes.TEXT,
  published: DataTypes.BOOLEAN,
  hidden: DataTypes.BOOLEAN,
  guest_only: DataTypes.BOOLEAN,
  restricted: DataTypes.BOOLEAN,
  groups: DataTypes.JSONB,
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  origin: DataTypes.UUID,
}, {tableName: 'vw_menu_child', timestamps: false});
module.exports = {Page, Child};
