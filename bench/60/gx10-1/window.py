"""Supervised producer hold with idempotent independent ExecStopPost restoration."""
import argparse,json,os,signal,subprocess,sys,time
from pathlib import Path
from run import gate,identity,serve,utc
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).parent
UNITS=('brain.service','perception.service')

def command(argv,**kw):return subprocess.run(argv,text=True,capture_output=True,check=True,timeout=kw.pop('timeout',40),**kw)
def state(unit):return command(['systemctl','--user','show',unit,'-p','ActiveState','--value']).stdout.strip()
def restore(path):
    if not path.exists():return
    saved=json.loads(path.read_text())
    failures=[]
    for unit in reversed(UNITS):
        try:
            if saved['units'][unit]=='active':command(['systemctl','--user','start',unit],timeout=90)
        except Exception as e:failures.append(unit+': '+type(e).__name__)
    for unit in UNITS:
        try:
            if state(unit)!=saved['units'][unit]:failures.append('restore readback '+unit)
        except Exception as e:failures.append(unit+': '+type(e).__name__)
    if failures:raise RuntimeError('; '.join(failures))
    print(json.dumps({'restored':saved['units'],'utc':utc()}),flush=True)
def child(argv,timeout):
    # Direct interpreter: no surviving uv wrapper; terminate/reap before restoration.
    proc=subprocess.Popen(argv,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    try:
        output,_=proc.communicate(timeout=timeout)
        if proc.returncode:raise RuntimeError('child exit '+str(proc.returncode)+' '+output[-2000:])
        return output
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
        assert proc.poll() is not None,'child not reaped'

def plan():
    return {'stop':[['systemctl','--user','stop',u] for u in UNITS],
            'run':[str(ROOT/'.venv/bin/python3'),str(HERE/'run.py'),'--out','WINDOW/current','--label','engine0'],
            'integration':[str(ROOT/'.venv/bin/python3'),str(HERE/'isolated.py'),'--real','--out','WINDOW/integration'],
            'restore':[['systemctl','--user','start',u] for u in reversed(UNITS)],
            'restore_guard':'saved original active states; finally + independent ExecStopPost, both idempotent',
            'hold_ceiling_s':2100,'generation_ceiling':154,'engine_changed':False}
def main():
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--expected-head');p.add_argument('--restore',action='store_true');p.add_argument('--window',type=Path,required=True);a=p.parse_args();receipt=a.window/'original-units.json'
    if a.restore:return restore(receipt)
    if not a.execute:print(json.dumps(plan(),indent=2));return
    assert 'hexapod-task60-window.service' in Path('/proc/self/cgroup').read_text() and os.environ.get('INVOCATION_ID')
    a.window.mkdir(parents=True,exist_ok=False)
    # Same call: clean source/writers, installed-unit no-op, effective unit readback, gate, stop.
    dirty=command(['git','status','--porcelain','--untracked-files=no'],cwd=ROOT).stdout
    assert not dirty, 'tracked writer/dirty tree'
    assert not command(['git','status','--porcelain','--untracked-files=all','--','brain','tests'],cwd=ROOT).stdout,'production untracked writer'
    assert a.expected_head and command(['git','rev-parse','HEAD'],cwd=ROOT).stdout.strip()==a.expected_head,'expected tested revision'
    test_receipt=json.loads((HERE/'tests-receipt.json').read_text())
    assert test_receipt['passed'] and test_receipt['exit_code']==0,'tests must pass'
    assert not command(['git','diff',test_receipt['source'],'HEAD','--','brain','tests','pyproject.toml','uv.lock'],cwd=ROOT).stdout,'tested production tree differs'
    tests=command(['systemctl','--user','show','hexapod-task60-tests','-p','ActiveState','--value']).stdout.strip()
    assert tests!='active', 'tests writer still active'
    assert not any((a.window/x).exists() for x in ('current','integration'))
    units={u:state(u) for u in UNITS};assert all(v=='active' for v in units.values())
    readback={}
    for u in UNITS:
        installed=Path.home()/'.config/systemd/user'/u
        assert installed.read_bytes()==(ROOT/'deploy'/u).read_bytes(), 'unit install no-op mismatch'
        readback[u]=command(['systemctl','--user','show',u,'-p','FragmentPath','-p','DropInPaths','-p','ExecStart','-p','KillMode','-p','TimeoutStopUSec']).stdout
        assert 'DropInPaths=\n' in readback[u]
    ident=identity();g=gate(serve(ident));assert g['passed'],g
    receipt.write_text(json.dumps({'utc':utc(),'units':units,'readback':readback,'gate':g,'engine':ident,'revision':command(['git','rev-parse','HEAD'],cwd=ROOT).stdout.strip()},indent=2))
    def stop(signum,frame):raise RuntimeError('supervisor signal '+str(signum))
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    try:
        for u in UNITS:command(['systemctl','--user','stop',u]);assert state(u)=='inactive'
        time.sleep(3) # bounded drain; no inference retry
        for script,extra,timeout in [('run.py',['--out',str(a.window/'current'),'--label','engine0'],1810),('isolated.py',['--real','--out',str(a.window/'integration')],250)]:
            output=child([str(ROOT/'.venv/bin/python3'),str(HERE/script),*extra],timeout)
            (a.window/(script+'.log')).write_text(output)
            print(output,flush=True)
    finally:restore(receipt)
if __name__=='__main__':main()
