"""No service/model operations: state-machine controls for interrupted restore."""
import importlib.util,json,tempfile
from pathlib import Path
spec=importlib.util.spec_from_file_location('swap',str(Path(__file__).with_name('swap.py')));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
commands=[];actors=[]
states={m.OLD:{'State':{'Running':False},'Name':'/old'},m.NEW:{'State':{'Running':True},'Name':'/qwen38-flash'}}
m.command=lambda argv,**kw:commands.append(argv);m.state=lambda u:'active';m.inspect=lambda cid:states[cid]
m.actor=lambda path,rollback:actors.append(rollback)
m.target(Path('/tmp/unused'),True)
assert ['docker','stop','-t','30',m.NEW] in commands
assert ['docker','stop','-t','30',m.OLD] not in commands
assert commands.index(['docker','rename',m.NEW,'qwen38-flash-retained-'+m.NEW[:12]])<commands.index(['docker','rename',m.OLD,'qwen38-flash'])
assert actors==[True]
commands.clear();states[m.NEW]['Name']='/qwen38-flash';m.rename(m.NEW,'qwen38-flash');assert not commands
# Reentry during current restore waits for that actor; no producer starts before ready.
order=[];ready=[False];m.ready=lambda cid:ready[0];m.target=lambda *args:(_ for _ in ()).throw(AssertionError('duplicate boot'))
def actor(path,rollback):
 assert rollback is False and not ready[0];order.append('wait same current actor');ready[0]=True
m.actor=actor;m.restore=lambda path:order.append('restore producers')
m.boot_evidence=lambda *args:None
m.identity=lambda:{'Id':m.NEW};m.serve=lambda i:'synthetic';m.gate=lambda s:{'models_status':200}
with tempfile.TemporaryDirectory(dir='/dev/shm') as d:
 path=Path(d);(path/'original-units.json').write_text('{}');(path/'current-restore').mkdir();(path/'current-restore'/'actor.json').write_text('{}')
 m.restore_all(path);assert order==['wait same current actor','restore producers']
 m.restore_all(path);assert order[-1]=='restore producers' and order.count('wait same current actor')==1
 # Failed current boot never restores producers into unready engine.
 ready[0]=False;order.clear();m.actor=lambda *args:(_ for _ in ()).throw(RuntimeError('boot failed'))
 try:m.restore_all(path)
 except RuntimeError:pass
 else:raise AssertionError('failure hidden')
 assert not order
 # Interrupt during baseline boot: restore path selects current once, then producers.
 (path/'current-restore'/'actor.json').unlink();(path/'current-restore').rmdir()
 def target(path,baseline):
  assert baseline is False;order.append('stop baseline actor and restore current');ready[0]=True
 m.target=target;m.restore_all(path)
 assert order==['stop baseline actor and restore current','restore producers']
print(json.dumps({'exact_target_order':'passed','rename_idempotence':'passed','reentry_loading_current':'waits same actor before producers','failed_current_boot':'fails loudly, producers remain held','interrupted_baseline_boot':'restores current then producers'}))

# Persisted intent without launched unit fails explicitly, with zero duplicate starts.
spec=importlib.util.spec_from_file_location('fresh_swap',str(Path(__file__).with_name('swap.py')));fresh=importlib.util.module_from_spec(spec);spec.loader.exec_module(fresh)
fresh.ready=lambda cid:False;fresh.state=lambda unit:'inactive'
fresh.command=lambda *args,**kw:(_ for _ in ()).throw(AssertionError('duplicate actor launch'))
with tempfile.TemporaryDirectory(dir='/dev/shm') as d:
 path=Path(d);(path/'current-restore').mkdir();(path/'current-restore'/'actor.json').write_text(json.dumps({'deadline':fresh.time.time()+10,'unit':'hexapod-d9d10-policy.service','cid':fresh.NEW}))
 try:fresh.actor(path,False)
 except RuntimeError as e:assert 'exited without ready' in str(e)
 else:raise AssertionError('unlaunched intent accepted')
print(json.dumps({'unlaunched_intent':'explicit failure, no duplicate launch'}))
