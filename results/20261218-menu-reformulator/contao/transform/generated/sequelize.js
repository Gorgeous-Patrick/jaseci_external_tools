'use strict';
const {Sequelize} = require('sequelize');
module.exports = new Sequelize(process.env.DATABASE_URL, {
  dialect: 'postgres', logging: false, retry: {max: 0},
  pool: {max: 2, min: 0, idle: 10000, acquire: 30000},
});
