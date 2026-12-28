'use strict';
const {DataTypes} = require('sequelize');
const sequelize = require('../sequelize');
const UserAccount = sequelize.define('UserAccount', {
  id: {type: DataTypes.UUID, primaryKey: true},
  owner_id: DataTypes.UUID,
  key: DataTypes.TEXT,
}, {tableName: 'vw_rf_kc_user', timestamps: false});
const Attribute = sequelize.define('Attribute', {
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: DataTypes.UUID,
  owner_id: DataTypes.UUID,
  id: DataTypes.UUID,
  key: DataTypes.TEXT,
  name: DataTypes.TEXT,
  value: DataTypes.TEXT,
  position: DataTypes.INTEGER,
}, {tableName: 'vw_rf_kc_attribute', timestamps: false});
const MemberGroup = sequelize.define('MemberGroup', {
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  user_id: DataTypes.UUID,
  owner_id: DataTypes.UUID,
  id: DataTypes.UUID,
  key: DataTypes.TEXT,
  port_order: DataTypes.INTEGER,
  parent_key: DataTypes.TEXT,
}, {tableName: 'vw_rf_kc_member_group', timestamps: false});
const ParentGroup = sequelize.define('ParentGroup', {
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  child_id: DataTypes.UUID,
  owner_id: DataTypes.UUID,
  id: DataTypes.UUID,
  key: DataTypes.TEXT,
  port_order: DataTypes.INTEGER,
  parent_key: DataTypes.TEXT,
}, {tableName: 'vw_rf_kc_parent_group', timestamps: false});
module.exports = {UserAccount, Attribute, MemberGroup, ParentGroup};
