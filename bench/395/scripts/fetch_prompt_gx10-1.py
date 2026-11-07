"""Run on gx10-1 via `ssh ryan@192.168.88.1 'python3 -' < this`. Read-only.

Reads CONSOLE_TOKEN from brain.env with a non-executing parser (never
printed), GETs the console's prompt ring and /health on loopback, reads the
last 20 of Ryan's turns (session reachy, source IN voice/web) from the store
opened mode=ro, and prints one JSON document to stdout. Nothing is written.
"""
import json, sqlite3, urllib.request, datetime

env = {}
with open('/home/ryan/.config/hexapod/brain.env') as fh:
    for line in fh:
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
port = env.get('BRAIN_PORT', '18792')
host = '127.0.0.1'  # BRAIN_HOST is a comma list; loopback is one of its binds
tok = env.get('CONSOLE_TOKEN', '')

def get(path):
    req = urllib.request.Request(f'http://{host}:{port}{path}',
                                 headers={'Authorization': 'Bearer ' + tok})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())

out = {'read_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
       'brain': f'{host}:{port}'}
lst = get('/api/prompt?session=reachy&limit=50')
out['listing'] = lst
pid = None
for p in lst.get('prompts', []):
    if p.get('session_id') == 'reachy':
        pid = p.get('id'); break
out['prompt'] = get(f'/api/prompt/{pid}') if pid is not None else None
try:
    h = get('/api/health')
    out['health_keys'] = sorted(h.keys())
    out['health_prefix'] = {k: h.get(k) for k in ('prefix', 'prefix_tools', 'turn_tools', 'prefix_tools_differ', 'tools', 'engine', 'engines') if k in h}
except Exception as e:  # noqa
    out['health_error'] = repr(e)
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
q = ("SELECT id, ts, role, source, speaker, text FROM turns WHERE session_id='reachy' "
     "AND run_id IN (SELECT run_id FROM turns WHERE session_id='reachy' AND role='user' "
     "AND source IN ('voice','web') AND length(text)>0 ORDER BY id DESC LIMIT 20) ORDER BY id")
out['turns_query'] = q
out['turns'] = [dict(zip(('id', 'ts', 'role', 'source', 'speaker', 'text'), r)) for r in db.execute(q)]
print(json.dumps(out))
