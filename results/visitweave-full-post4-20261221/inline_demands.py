"""Utilization diagnostic only. Inline owner reads supply demand, never worker copies."""
from contextvars import ContextVar
from functools import wraps
from utilization_observer import Observer


def bindings(job, puts):
    if job['tree'].get('kind')!='output_tree' or job['tree'].get('traversal') is not None:
        return []
    pairs={}
    for key,value in puts:
        if key[0]=='pairs':
            origin,=dict(key[3])['origin']
            assert origin not in pairs and not value[1]
            pairs[origin]=(key,value)
    result=[]
    for k,v in puts:
        if k[0]!='ttg_compiled_pairs_v1': continue
        source,=k[1]
        assert k[2:]==(job['tree_shape'],job['actor'])
        key,val=pairs.pop(str(source))
        assert v[0] is val[0] and not v[1]
        result.append((k,v,key))
    assert not pairs
    return result


class InlineObserver(Observer):
    def install(self,**kwargs):
        super().install(**kwargs)
        import owner_inline
        current=ContextVar('inline_observer',default=None)
        self.alias={}
        def owner(original):
            @wraps(original)
            def invoke(run,job,record,epoch):
                token=current.set((job,run.mem,epoch))
                try:return original(run,job,record,epoch)
                finally:current.reset(token)
            return invoke
        def paths(original):
            @wraps(original)
            def capture(reader,job,*args,**kw):
                result=original(reader,job,*args,**kw)
                ctx=current.get()
                scope=self._scope.get()
                if ctx and scope and 'puts' in result:
                    def record():
                        j,mem,epoch=ctx
                        assert j is job,'job'
                        assert mem is scope['mem'],'session'
                        assert epoch is mem._query_cache,'epoch'
                        valid=self.validity(scope,mem)
                        for k,v,key in bindings(job,result['puts']):
                            self.alias[valid,self.freeze(k),self.token(v)]=key
                    self._safe(scope,record,unit='relationship')
                return result
            return capture
        self._patch(owner_inline,'execute',owner)
        self._patch(kwargs['runtime'],'_background_tree_paths',paths)
        return self

    def _relationship_demand(self,scope,mem,access,result):
        k=access.get('last_key');v=access.get('last_value')
        if k and k[0]=='ttg_compiled_pairs_v1' and v is not None and not access.get('publication'):
            canonical=self.alias.get((self.validity(scope,mem),self.freeze(k),self.token(v)))
            if canonical is not None and not result[1] and tuple(result[0])==tuple(v[0]):
                self.emit(scope,'verified_inline_alias',unit='relationship',members=len(v[0]))
                # Use the normal non-prefetch demand path with its physical native pair key.
                access=dict(access,last_key=canonical)
        return super()._relationship_demand(scope,mem,access,result)

    def flush(self,*a,**kw):
        out=super().flush(*a,**kw)
        self.alias.clear()
        return out

def install():
    import http_install
    assert http_install.Observer is Observer
    http_install.Observer=InlineObserver
    http_install.install()
