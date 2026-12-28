'use strict';
const {DataTypes} = require('sequelize');
const sequelize = require('../sequelize');
const Holding = sequelize.define('Holding', {
  id: {type: DataTypes.UUID, primaryKey: true}, account_id: DataTypes.UUID,
  holding_id: DataTypes.INTEGER, quantity: DataTypes.INTEGER,
  purchase_price_cents: DataTypes.INTEGER, purchase_date: DataTypes.TEXT,
  quote_symbol: DataTypes.TEXT,
}, {tableName: 'vw_holding', timestamps: false});
const QuoteForHolding = sequelize.define('QuoteForHolding', {
  edge_id: {type: DataTypes.UUID, primaryKey: true}, holding_id: DataTypes.UUID,
  owner_id: DataTypes.UUID, quote_id: DataTypes.UUID,
  symbol: DataTypes.TEXT, company_name: DataTypes.TEXT, price_cents: DataTypes.INTEGER,
  open_cents: DataTypes.INTEGER, low_cents: DataTypes.INTEGER, high_cents: DataTypes.INTEGER,
  change_cents: DataTypes.INTEGER, volume: DataTypes.INTEGER,
}, {tableName: 'vw_quote_for_holding', timestamps: false});
module.exports = {Holding, QuoteForHolding};
