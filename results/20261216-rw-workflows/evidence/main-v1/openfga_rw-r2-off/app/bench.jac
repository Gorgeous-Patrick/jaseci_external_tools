import from server { PermissionObject, DirectGrant, UsersetTuple, HasGrant, HasUserset, TupleTarget, SuiteEntry, GrantValidityWorkflow }
import from support { run }
with entry { run({"PermissionObject":PermissionObject,"DirectGrant":DirectGrant,"UsersetTuple":UsersetTuple},{"HasGrant":HasGrant,"HasUserset":HasUserset,"TupleTarget":TupleTarget,"SuiteEntry":SuiteEntry},GrantValidityWorkflow); }
