'use strict';
const {DataTypes} = require('sequelize');
const sequelize = require('../sequelize');
const BOM = sequelize.define('BOM', {
  id: {type: DataTypes.UUID, primaryKey: true},
  owner_id: DataTypes.UUID,
  key: DataTypes.TEXT,
  operating_cost: DataTypes.DOUBLE,
  quantity: DataTypes.DOUBLE
}, {tableName: 'vw_erp_bom', timestamps: false});
const ItemForBOM = sequelize.define('ItemForBOM', {
  id: DataTypes.UUID,
  owner_id: DataTypes.UUID,
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: DataTypes.UUID,
  seq: DataTypes.BIGINT,
  key: DataTypes.TEXT,
  stock_qty: DataTypes.DOUBLE,
  docstatus: DataTypes.INTEGER,
  position: DataTypes.INTEGER
}, {tableName: 'vw_erp_item', timestamps: false});
const BOMForItem = sequelize.define('BOMForItem', {
  id: DataTypes.UUID,
  owner_id: DataTypes.UUID,
  edge_id: {type: DataTypes.UUID, primaryKey: true},
  parent_id: DataTypes.UUID,
  seq: DataTypes.BIGINT,
  key: DataTypes.TEXT,
  operating_cost: DataTypes.DOUBLE,
  quantity: DataTypes.DOUBLE
}, {tableName: 'vw_erp_child', timestamps: false});
module.exports = {BOM, ItemForBOM, BOMForItem};
