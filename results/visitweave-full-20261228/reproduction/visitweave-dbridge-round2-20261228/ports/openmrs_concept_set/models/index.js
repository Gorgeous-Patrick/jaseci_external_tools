'use strict';
const {DataTypes} = require('sequelize');
const sequelize = require('../sequelize');
const Concept = sequelize.define('Concept', {
  id: {type: DataTypes.UUID, primaryKey: true},
  owner_id: DataTypes.UUID,
  key: DataTypes.TEXT,
  is_set: DataTypes.BOOLEAN,
  retired: DataTypes.BOOLEAN,
}, {tableName: 'vw_rf_om_concept', timestamps: false});
const Membership = sequelize.define('Membership', {
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: DataTypes.UUID,
  owner_id: DataTypes.UUID,
  id: DataTypes.UUID,
  key: DataTypes.TEXT,
  sort_weight: DataTypes.INTEGER,
}, {tableName: 'vw_rf_om_membership', timestamps: false});
const MemberConcept = sequelize.define('MemberConcept', {
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  member_id: DataTypes.UUID,
  owner_id: DataTypes.UUID,
  id: DataTypes.UUID,
  key: DataTypes.TEXT,
  is_set: DataTypes.BOOLEAN,
  retired: DataTypes.BOOLEAN,
}, {tableName: 'vw_rf_om_member_concept', timestamps: false});
module.exports = {Concept, Membership, MemberConcept};
