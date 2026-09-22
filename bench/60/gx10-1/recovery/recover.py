import json,os,signal,subprocess,sys,time
from pathlib import Path
ROOT=Path('/home/ryan/Repos/Hexapod');sys.path.insert(0,str(ROOT/'bench/60/gx10-1'))
from window import command,state,restore,UNITS
from run import utc,identity
OUT=Path('/dev/shm/hexapod-task60/recovery');OUT.mkdir(exist_ok=True)
receipt=OUT/'original-units.json'
if '--restore' in sys.argv:
    restore(receipt);sys.exit()
assert 'hexapod-task60-recovery.service' in Path('/proc/self/cgroup').read_text()
assert not command(['git','status','--porcelain','--untracked-files=no'],cwd=ROOT).stdout
assert not command(['git','status','--porcelain','--untracked-files=all','--','brain','tests'],cwd=ROOT).stdout
assert not identity()['Running'],'outage recovery only'
units={u:state(u) for u in UNITS};assert all(v=='active' for v in units.values())
receipt.write_text(json.dumps({'units':units,'utc':utc(),'reason':'watchdog stopped current; normal models200 gate unavailable'},indent=2))
signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(RuntimeError('terminated')))
try:
    for u in UNITS:command(['systemctl','--user','stop',u])
    cid='7908ecbe0d0a4f2c7c8dfc4282b9711f6f830a2a51228571abe0b53147a43762'
    command(['docker','update','--restart=no',cid])
    record=ROOT/'bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z'
    log=Path('/home/ryan/bench-archive/60/recovery-20260922T0811Z');log.mkdir(parents=True,exist_ok=False)
    cmd=['systemd-run','--user','--unit=hexapod-d9d10-policy','--collect','--wait','--service-type=exec','--expand-environment=no','-p','RuntimeMaxSec=1500s','-p','TimeoutStopSec=45s','-p','MemoryMax=256M','-p','StandardOutput=append:'+str(log/'policy.log'),'-p','StandardError=append:'+str(log/'policy.log'),'--setenv=PYTHONDONTWRITEBYTECODE=1','/usr/bin/python3',str(ROOT/'deploy/model-performance-d9d10/boot_actor.py'),'--plan',str(record/'plan.json'),'--receipt',str(record/'candidate-reviewed.json'),'--log-dir',str(log)]
    print(json.dumps({'start':utc(),'actor_log':str(log)}),flush=True)
    p=subprocess.run(cmd,timeout=1560)
    assert p.returncode==0,'reviewed boot actor failed'
    print(json.dumps({'recovered':utc(),'identity':identity()}),flush=True)
finally:
    command(['systemctl','--user','stop','hexapod-d9d10-policy.service']) if state('hexapod-d9d10-policy.service')=='active' else None
    restore(receipt)
