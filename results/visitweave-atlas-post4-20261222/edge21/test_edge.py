import uuid
from probe_edge import unpack_native,unpack_edges
n,e,f=[uuid.uuid4() for _ in range(3)]
def obj(i,kind):
 return (i,kind+'Anchor','A','m','h',n,None,None,False,{},1,None)
node=obj(n,'Node')
edge=obj(e,'Edge')
other=obj(f,'Edge')
blank=(None,)*12
p,a=unpack_native([(n,e)+node+edge,(n,f)+node+other])
assert p==[(n,e),(n,f)] and set(a)=={n,e,f}
def path(i,j):return (n,i,j,'A','m',1,1,{},dict(prop='node'),'A','m',0,'A','m',dict(prop='edge'))
zero=path(None,None)+(1,)+blank*2
one=path(n,e)+(2,)+node+edge
two=path(n,f)+(3,)+blank+other
p,a=unpack_edges([zero,one,two]);assert len(p)==3 and set(a)=={n,e,f}
assert a[f].props['prop']=='edge' and a[n].props['prop']=='node'
for bad in [one,zero[:-1],path(n,None)+(1,)+node+blank,path(n,e)+(1,)+node+other,path(n,e)+(1,)+node+blank,path(n,e)+(1,)+edge+node]:
 try:unpack_edges([bad])
 except ValueError:continue
 raise AssertionError('malformed data accepted')
print('OK: parallel edges, shared target, empty marker, distinct props, 6 invalid projections rejected')
