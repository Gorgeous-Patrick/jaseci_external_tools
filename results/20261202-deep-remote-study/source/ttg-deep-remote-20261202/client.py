"""Generic envelope-preserving HTTP client; accepted response/drain boundaries."""
import json,time,urllib.error,urllib.request
from pathlib import Path

class Client:
    def __init__(self,directory,port,control):
        self.directory=Path(directory);self.port=port;self.control=control;self.token=None
        self.generation=0;self.phase='setup';self.requests=[];self.reset=True
    def post(self,path,body,token=None,phase=None):
        phase=phase or self.phase;rid=f'{self.generation}:{len(self.requests)}'
        headers={'Content-Type':'application/json','X-TTG-Perf-Request':rid}
        token=self.token if token is None else token
        if token:headers['Authorization']='Bearer '+token
        if phase=='workflow' and self.reset:
            headers['X-TTG-Perf-Reset-Profile']='1';self.reset=False
        req=urllib.request.Request(f'http://127.0.0.1:{self.port}'+path,data=json.dumps(body).encode(),headers=headers)
        wall=time.time();start=time.perf_counter_ns()
        try:
            with urllib.request.urlopen(req,timeout=300)as response:raw=response.read();status=response.status
        except urllib.error.HTTPError as error:raw=error.read();status=error.code
        end=time.perf_counter_ns();wall_end=time.time();envelope=json.loads(raw)
        drain_start=time.perf_counter_ns()
        req=urllib.request.Request(f'http://127.0.0.1:{self.control}/drain',data=b'',headers={'X-TTG-Perf-Drain-Request':rid})
        with urllib.request.urlopen(req,timeout=60)as response:drained=json.loads(response.read())
        drain_end=time.perf_counter_ns()
        assert drained.get('pending')==0,'Post-HTTP background drain incomplete'
        walker=path.startswith('/walker/')
        row=dict(request=rid,phase=phase,path=path,input=body if walker else '<private auth omitted>',
            output=envelope if walker else '<private auth omitted>',http_status=status,start_ns=start,end_ns=end,
            http_e2e_ms=(end-start)/1e6,wall_start=wall,wall_end=wall_end,server_generation=self.generation,
            post_response_drain=drained,drain_start_ns=drain_start,drain_end_ns=drain_end)
        self.requests.append(row)
        with (self.directory/'http-raw.jsonl').open('a')as f:f.write(json.dumps(row)+'\n')
        assert 200<=status<300 and envelope.get('ok')is not False and not envelope.get('error'),f'HTTP/native failure at {path}: {status}'
        return envelope
    def walker(self,name,body=None,token=None,target=None,phase=None):
        return self.post('/walker/'+name+('/'+str(target)if target else ''),body or {},token,phase)
    @staticmethod
    def one_report(envelope):
        data=envelope.get('data',envelope)
        assert not data.get('diagnostics') and not data.get('error'),'Native diagnostic/error'
        reports=data['reports'];assert len(reports)==1,'Exactly one business report required'
        return reports[0]
