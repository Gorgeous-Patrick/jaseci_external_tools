'use strict';
const {Anchor}=require('./models/rw_anchor');
const sequelize=require('./sequelize');
async function change(actor,id,type,field,value,transaction) {
 if(!transaction) throw new Error('RW update requires the same explicit transaction');
 if(!((type==='Folder'&&field==='trashed'&&typeof value==='boolean')||
      (type==='DirectGrant'&&field==='expires'&&Number.isSafeInteger(value)))) throw new Error('Unsupported mutation');
 const target=await Anchor.findOne({where:{id,root_id:actor,kind:'NodeAnchor',arch_type:type,arch_module:'server'},transaction});
 if(target===null) throw new Error('Mutation target not owned or not found');
 const version=Number(target.version);
 if(!Number.isSafeInteger(version)||version<0) throw new Error('Unsafe native version');
 const props=JSON.parse(JSON.stringify(target.props));
 if(typeof props.archetype!=='object'||!(field in props.archetype)) throw new Error('Unexpected native payload');
 const oldValue=props.archetype[field];
 if(typeof oldValue!==typeof value) throw new Error('Mutation field type mismatch');
 props.archetype[field]=value;props.version=version;
 const update=await Anchor.update({props,version:version+1,updated_at:sequelize.literal('now()')},
  {where:{id,root_id:actor,kind:'NodeAnchor',arch_type:type,arch_module:'server',version},transaction});
 if(update[0]!==1) throw new Error('Optimistic native update did not affect exactly one row');
 return {target_id:id.replace(/-/g,''),old_value:oldValue,new_value:value};
}
module.exports={change};
