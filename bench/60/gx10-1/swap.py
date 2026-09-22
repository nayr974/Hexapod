"""Exact retained-engine sequence; execute only after planning announcement."""
import argparse,json,os,signal,subprocess,sys,time
from pathlib import Path
ROOT=Path('/home/ryan/Repos/Hexapod');HERE=ROOT/'bench/60/gx10-1'
sys.path.insert(0,str(HERE));from window import command,state,restore,UNITS,child
from run import identity,gate,serve,utc
OLD='654c40bdb5f6dd08c98ee9ccc7ea47a26829d29e91898c0de1d67a84eadfb176'
NEW='7908ecbe0d0a4f2c7c8dfc4282b9711f6f830a2a51228571abe0b53147a43762'
RECORD=ROOT/'bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z'
WATCH='hexapod-memwatch-qwen38-flash.service'
def inspect(cid):return json.loads(command(['docker','inspect',cid]).stdout)[0]
def stop_unit(u):
    if state(u) in ('active','activating'):command(['systemctl','--user','stop',u],timeout=90)
def boot_evidence(window,label):
    ident=identity();started=ident['StartedAt'];served=serve(ident)
    proc=subprocess.run(['docker','logs','--timestamps','--since',started,'--until',served,ident['Id']],capture_output=True,text=True,timeout=5)
    relevant=[line for line in (proc.stdout+'\n'+proc.stderr).splitlines() if any(k in line for k in ('Setting attention block','Available KV cache','GPU KV cache size','Application startup complete'))]
    listeners=command(['ss','-Hltn']).stdout
    # Actor checks added listeners against pre-boot baseline and rejects non-loopback.
    evidence={'identity':ident,'serve':served,'gate':gate(served),'block_kv_lines':relevant,'listeners':listeners,'kernel':command(['uname','-r']).stdout.strip(),'gpu_driver':command(['nvidia-smi','--query-gpu=name,driver_version','--format=csv,noheader']).stdout.strip()}
    (window/(label+'-boot-evidence.json')).write_text(json.dumps(evidence,indent=2))

def ready(cid):
    try:
        import httpx
        v=inspect(cid)
        return (v['State']['Running'] and v['Name']=='/qwen38-flash'
            and v['HostConfig']['RestartPolicy']['Name']=='unless-stopped'
            and state(WATCH)=='active'
            and httpx.get('http://127.0.0.1:18300/v1/models',timeout=3,trust_env=False).status_code==200)
    except Exception:return False

def actor(window,rollback):
    name='hexapod-d9d10-rollback' if rollback else 'hexapod-d9d10-policy'
    log=window/('baseline-boot' if rollback else 'current-restore');log.mkdir(exist_ok=True)
    cid=OLD if rollback else NEW
    receipt=log/'actor.json'
    if not receipt.exists():
        argv=['systemd-run','--user','--unit='+name,'--collect','--service-type=exec','--expand-environment=no','-p','RuntimeMaxSec=1500s','-p','TimeoutStopSec=45s','-p','MemoryMax=256M','-p','StandardOutput=append:'+str(log/'actor.log'),'-p','StandardError=append:'+str(log/'actor.log'),'--setenv=PYTHONDONTWRITEBYTECODE=1','/usr/bin/python3',str(ROOT/'deploy/model-performance-d9d10/boot_actor.py'),'--plan',str(RECORD/'plan.json'),'--receipt',str(RECORD/'candidate-reviewed.json'),'--log-dir',str(log)]+(['--rollback'] if rollback else [])
        receipt.write_text(json.dumps({'deadline':time.time()+1550,'unit':name+'.service','cid':cid,'argv':argv}))
        command(argv)
    record=json.loads(receipt.read_text())
    # Reentry attaches to this exact recorded actor, never starts a duplicate boot.
    while time.time()<record['deadline']:
        if ready(cid):return
        if state(record['unit']) not in ('active','activating'):raise RuntimeError('reviewed actor exited without ready '+cid)
        time.sleep(5)
    raise RuntimeError('bounded actor wait expired '+cid)

def rename(cid,name):
    if inspect(cid)['Name']!='/'+name:command(['docker','rename',cid,name])
def target(window,baseline):
    stop_unit('hexapod-d9d10-policy.service');stop_unit('hexapod-d9d10-rollback.service');stop_unit(WATCH)
    for cid in (OLD,NEW):
        if inspect(cid)['State']['Running']:command(['docker','stop','-t','30',cid],timeout=45)
    # Noncanonical first; names/state are read by boot_actor before start.
    away,canonical=(NEW,OLD) if baseline else (OLD,NEW)
    rename(away,'qwen38-flash-retained-'+away[:12])
    rename(canonical,'qwen38-flash')
    command(['docker','update','--restart=unless-stopped',OLD])
    if not baseline:command(['docker','update','--restart=no',NEW])
    actor(window,baseline)
def restore_all(window):
    receipt=window/'original-units.json'
    if not receipt.exists():return
    if not ready(NEW):
        current_actor=window/'current-restore'/'actor.json'
        if current_actor.exists():
            actor(window,False) # current may be loading: await same supervised job
        else:
            target(window,False) # stops interrupted baseline boot through its unit
    assert ready(NEW), 'do not restart producers into an unready restoration'
    assert identity()['Id']==NEW and not inspect(OLD)['State']['Running']
    g=gate(serve(identity()));assert g['models_status']==200
    (window/'restored-engine.json').write_text(json.dumps({'identity':identity(),'gate':g,'utc':utc()},indent=2))
    boot_evidence(window,'current-restored')
    restore(receipt)

def main():
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--restore',action='store_true');p.add_argument('--expected-head');p.add_argument('--window',type=Path,required=True);a=p.parse_args()
    if a.restore:return restore_all(a.window)
    if not a.execute:
        print(json.dumps({'baseline':OLD,'current_restore':NEW,'steps':['same-call clean tested HEAD/full brain/tests clean/unit-no-op/current gate','save active producer states; stop brain/perception','stop exact memwatch unit; stop current exact container','rename current retained; baseline canonical; reviewed rollback actor starts baseline with unchanged watch','run frozen144 suite engine1 + bounded10 isolated requests','finally and ExecStopPost: stop baseline/watch; rename baseline retained/current canonical; current restart=no; reviewed forward actor; policy/readiness/watch readback','restore both original producers even if one fails'],'max_generation_posts':154,'model_image_mount_changes':False,'boot_attempts':{'baseline':1,'current_restore':1},'ceiling_s':5700,'TimeoutStopSec':1700,'ExecStopPost':'direct venv python swap.py --restore --window same-path; reattach existing current actor before producer restoration'},indent=2));return
    assert 'hexapod-task60-swap.service' in Path('/proc/self/cgroup').read_text() and os.environ.get('INVOCATION_ID')
    assert a.expected_head==command(['git','rev-parse','HEAD'],cwd=ROOT).stdout.strip()
    assert not command(['git','status','--porcelain','--untracked-files=no'],cwd=ROOT).stdout
    assert not command(['git','status','--porcelain','--untracked-files=all','--','brain','tests'],cwd=ROOT).stdout
    receipt=json.loads((HERE/'tests-receipt.json').read_text())
    assert receipt['passed'] and receipt['exit_code']==0
    assert not command(['git','diff',receipt['source'],'HEAD','--','brain','tests','pyproject.toml','uv.lock'],cwd=ROOT).stdout
    assert state('hexapod-task60-window.service') not in ('active','activating')
    assert state('hexapod-task60-tests.service') not in ('active','activating')
    readback={}
    for u in UNITS:
        assert state(u)=='active'
        assert (Path.home()/'.config/systemd/user'/u).read_bytes()==(ROOT/'deploy'/u).read_bytes()
        readback[u]=command(['systemctl','--user','show',u,'-p','FragmentPath','-p','DropInPaths','-p','ExecStart','-p','KillMode','-p','TimeoutStopUSec']).stdout
        assert 'DropInPaths=\n' in readback[u]

    g=gate(serve(identity()));assert g['passed'] and identity()['Id']==NEW
    a.window.mkdir(parents=True,exist_ok=False)
    (a.window/'original-units.json').write_text(json.dumps({'units':{u:state(u) for u in UNITS},'gate':g,'utc':utc(),'readback':readback},indent=2))
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(RuntimeError('terminated')))
    try:
        for u in UNITS:command(['systemctl','--user','stop',u])
        target(a.window,True)
        boot_evidence(a.window,'baseline')
        for script,extra,ceiling in [('run.py',['--out',str(a.window/'baseline'),'--label','engine1'],1810),('isolated.py',['--real','--out',str(a.window/'integration')],250)]:
            (a.window/(script+'.log')).write_text(child([str(ROOT/'.venv/bin/python3'),str(HERE/script),*extra],ceiling))
    finally:restore_all(a.window)
if __name__=='__main__':main()
