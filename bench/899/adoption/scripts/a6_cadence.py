# 899 adoption, step 6: how often the room block's inputs change, 1 s apart, 8 samples. Counts only:
# no labels, names, keys or text printed. entities: objects and persons counted by change kind.
import sqlite3, json, time, math
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
cols = [r[1] for r in db.execute("pragma table_info(entities)")]
print('entities cols:', [c for c in cols if c in ('key','kind','last_seen','x','y','confidence','frame','label')])
def snap():
    room = db.execute("select json from state where key='room_now'").fetchone()
    rj = json.loads(room[0]) if room else {}
    g = rj.get('gist') if isinstance(rj.get('gist'), dict) else {}
    ents = {}
    for k, kind, ls, x, y, conf in db.execute("select key, kind, last_seen, x, y, confidence from entities order by last_seen desc limit 60"):
        ents[k] = (kind, ls, None if x is None or y is None else round(math.hypot(x, y), 1), None if conf is None else round(conf, 2))
    order = list(ents)[:12]
    return {'room_ts': rj.get('ts'), 'gist_ts': g.get('ts'), 'gist_etag': g.get('etag'), 'people': rj.get('people'), 'unknowns': rj.get('unknowns'),
            'gaze': json.dumps(rj.get('gaze'), sort_keys=True), 'doing': json.dumps({k: rj.get(k) for k in sorted(rj) if k not in ('ts','gist','gaze','people','unknowns','names')}, sort_keys=True, default=str)[:4000], 'ents': ents, 'order': order}
prev = snap(); t0 = time.time()
for i in range(8):
    time.sleep(1.0)
    cur = snap()
    ch = {k: prev[k] != cur[k] for k in ('room_ts','gist_ts','gist_etag','people','unknowns','gaze','doing')}
    common = set(prev['ents']) & set(cur['ents'])
    ls = sum(prev['ents'][k][1] != cur['ents'][k][1] for k in common)
    dist = sum(prev['ents'][k][2] != cur['ents'][k][2] for k in common)
    conf = sum(prev['ents'][k][3] != cur['ents'][k][3] for k in common)
    print(f"t+{time.time()-t0:4.1f}s changed: " + ' '.join(k for k, v in ch.items() if v) + f" | entities last_seen {ls}, distance@0.1m {dist}, confidence@0.01 {conf}, top12 order changed {prev['order'] != cur['order']}, entered {len(set(cur['ents'])-set(prev['ents']))}")
    prev = cur
print('room_now keys:', sorted(json.loads(db.execute("select json from state where key='room_now'").fetchone()[0])))
