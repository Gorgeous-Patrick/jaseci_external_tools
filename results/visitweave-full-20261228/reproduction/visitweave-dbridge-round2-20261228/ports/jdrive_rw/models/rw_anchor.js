'use strict';
const {DataTypes}=require('sequelize');
const sequelize=require('../sequelize');
const Anchor=sequelize.define('RWAnchor', {
 id:{type:DataTypes.UUID,primaryKey:true},root_id:DataTypes.UUID,
 kind:DataTypes.TEXT,arch_type:DataTypes.TEXT,arch_module:DataTypes.TEXT,
 props:DataTypes.JSONB,version:DataTypes.BIGINT,updated_at:DataTypes.DATE
},{tableName:'anchors',timestamps:false});
module.exports={Anchor};
