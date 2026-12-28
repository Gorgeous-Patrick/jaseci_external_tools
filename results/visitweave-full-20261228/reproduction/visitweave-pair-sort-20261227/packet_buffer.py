"""Bounded receive buffer. Keep the driver's message, decode and Ready hooks."""
def install(pgwire):
    Conn=pgwire.PgWireConnection
    def exact(self,n):
        sock=self._sock
        cached=getattr(self,'_vw_input',None)
        if not cached or cached[0] is not sock:
            cached=self._vw_input=[sock,b'',0]
        data,pos=cached[1:]
        if pos+n<=len(data):
            cached[2]=pos+n
            return data[pos:pos+n]
        chunks=[data[pos:]]
        needed=n-len(chunks[0])
        while needed:
            part=sock.recv(32768)
            if not part:
                self._closed=True
                raise pgwire.PgWireError({'C':'08006','M':'connection closed by server'})
            if len(part)>=needed:
                cached[1:]=part,needed
                chunks.append(part[:needed])
                break
            chunks.append(part)
            needed-=len(part)
        return b''.join(chunks)
    Conn._read_exact=exact
