"""Diagnostic only. Bind a menu batch to its original single-origin copies."""
from utilization_observer import Observer

def origins(k):
    return tuple(dict(k[3])['origin'])

def bind_alias(key,value,singles,validity):
    group=origins(key)
    if len(group)<2 or len(group)!=len(set(group)) or value[1]:
        raise ValueError('Invalid combined key or residual')
    expected=[];copies=[];identities=[]
    for origin in group:
        params=tuple((name,(origin,) if name=='origin' else v)for name,v in key[3])
        one=key[:3]+(params,)
        raw,source=singles[one]
        if raw[1] or not source or source['canonical']!=one or source['validity']!=validity:
            raise ValueError('Unverified origin')
        if len(raw[0])!=len(source['copies']) or len(raw[0])!=len(source['identities']):
            raise ValueError('Missing transport member')
        expected.extend(raw[0])
        copies.extend(source['copies'])
        identities.extend(source['identities'])
    if tuple(expected)!=tuple(value[0]) or len(set(copies))!=len(copies):
        raise ValueError('Origin or edge order, multiplicity or provenance mismatch')
    return dict(canonical=key,validity=validity,copies=copies,identities=identities)

class MenuObserver(Observer):
    def _worker_result(self,state,result):
        cert=state['job'].get('tree') or {}
        if cert.get('traversal')!='visit_dependencies' or not cert.get('native_batches') or 'puts' not in result:
            return super()._worker_result(state,result)
        single=[];combined=[]
        for k,v in result['puts']:
            if k[0]=='pairs' and len(origins(k))>1:combined.append((k,v))
            else:single.append((k,v))
        # Pass the unmodified individual pairs through the original copy proof.
        # This is only the observer's view. The runtime receives its original result.
        super()._worker_result(state,dict(result,puts=single))
        singles={}
        for k,v in single:
            if k[0]!='pairs':continue
            frozen=self.freeze(k)
            if frozen in singles:raise ValueError('Ambiguous native key')
            singles[frozen]=(v,self._sources.get(('query',self.token(v))))
        for k,v in combined:
            source=bind_alias(self.freeze(k),v,singles,state['validity'])
            self._sources[('query',self.token(v))]=source
            self.emit(state['scope'],'verified_menu_alias',unit='relationship',job_id=state['job_id'],
                origins=list(origins(k)),copies=source['copies'])

def install():
    import http_install
    assert http_install.Observer is Observer
    http_install.Observer=MenuObserver
    http_install.install()
