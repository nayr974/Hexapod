"""Offline instrumentation and restoration controls; no service mutations."""
import asyncio,json,tempfile,subprocess,sys,time
from pathlib import Path
import httpx
import suite,window
from run import Bench

async def stream_controls():
    b=object.__new__(Bench)
    chunks=[{'choices':[{'delta':{'role':'assistant'}}]}, {'choices':[{'delta':{'content':'A useful sentence. Next'}}]}, {'choices':[{'delta':{},'finish_reason':'stop'}],'usage':{'prompt_tokens':10,'completion_tokens':5,'prompt_tokens_details':{'cached_tokens':0}}}]
    def wire(req):return httpx.Response(200,content=''.join('data: '+json.dumps(c)+'\n\n' for c in chunks)+'data: [DONE]\n\n')
    async with httpx.AsyncClient(transport=httpx.MockTransport(wire)) as b.client:
        r={'chunks':[]};await b.stream({},r)
    assert r['done'] and r['finish']=='stop' and r['text']=='A useful sentence. Next'
    assert r['first_content_ms']==r['first_any_ms'] and r['first_clause_ms']>=r['first_content_ms']
    assert r['cached_tokens']==0 and r['completion_tokens']==5
    chunks[:]=[{'choices':[{'delta':{'tool_calls':[{'index':0,'id':'x','function':{'name':'lookup_project','arguments':'{"project_id":"CEDAR-01"}'}}]},'finish_reason':'tool_calls'}],'usage':{'prompt_tokens':10,'completion_tokens':5,'prompt_tokens_details':{'cached_tokens':0}}}]
    async with httpx.AsyncClient(transport=httpx.MockTransport(wire)) as b.client:
        r={'chunks':[]};await b.stream({},r)
    assert r['first_tool_ms']==r['first_any_ms'] and 'first_content_ms' not in r
    assert suite.objective('tool','',r['tools'])

def restore_controls():
    original_command,original_state=window.command,window.state
    calls=[];states={'brain.service':'inactive','perception.service':'inactive'}
    def command(argv,**kwargs):
        calls.append(argv)
        assert argv[:3]==['systemctl','--user','start']
        states[argv[-1]]='active'
    window.command=command;window.state=lambda u:states[u]
    try:
        with tempfile.TemporaryDirectory(dir='/dev/shm') as d:
            p=Path(d)/'original-units.json';p.write_text(json.dumps({'units':{u:'active' for u in window.UNITS}}))
            window.restore(p);window.restore(p)
            assert [c[-1] for c in calls]==['perception.service','brain.service']*2
            calls.clear();states['brain.service']='inactive'
            p.write_text(json.dumps({'units':{'brain.service':'inactive','perception.service':'active'}}))
            window.restore(p);assert len(calls)==1 and calls[0][-1]=='perception.service'
            calls.clear()
            def failing(argv,**kw):
                calls.append(argv)
                if argv[-1]=='perception.service':raise RuntimeError('injected start failure')
                states[argv[-1]]='active'
            window.command=failing
            p.write_text(json.dumps({'units':{u:'active' for u in window.UNITS}}))
            try:window.restore(p)
            except RuntimeError:pass
            else:raise AssertionError('failure must be loud')
            assert [c[-1] for c in calls]==['perception.service','brain.service']
    finally:window.command=original_command;window.state=original_state
    for code,limit,error in [('raise SystemExit(7)',2,RuntimeError),('import time; time.sleep(30)',.05,subprocess.TimeoutExpired)]:
        t=time.monotonic()
        try:window.child([sys.executable,'-c',code],limit)
        except error:pass
        else:raise AssertionError('child control should fail')
        assert time.monotonic()-t<6


if __name__=='__main__':
    result=suite.controls();asyncio.run(stream_controls());restore_controls()
    print(json.dumps(result|{'stream_controls':'content and tool-only passed','restore_controls':'idempotence and original inactive preserved'}))
