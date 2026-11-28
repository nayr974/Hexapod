import json, sys, re, datetime as dt, collections
rows = json.load(open(sys.argv[1])); turns = json.load(open(sys.argv[2]))
def ep(s): return dt.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
def words(s): return re.findall(r"[a-z0-9']+", (s or '').lower())
users = [t for t in turns if t[2] == 'user' and t[5] == 'reachy' and t[4] in ('voice', 'overheard')]
asst = [t for t in turns if t[2] == 'assistant' and t[5] == 'reachy']
out = []
used = set()
for r in sorted(rows, key=lambda r: r['clip']):
    a = ep(r['anchor_ts'] or r['ledger_ts']); start = ep(r['turn_started_utc'])
    cand = [u for u in users if a - 1 <= ep(u[1]) <= a + 20 and u[0] not in used]
    u = min(cand, key=lambda u: ep(u[1])) if cand else None
    if u: used.add(u[0])
    prev = [x for x in asst if ep(x[1]) < start and start - ep(x[1]) < 180]
    p = prev[-1] if prev else None
    uw = words(u[3]) if u else []
    pw = words(p[3]) if p else []
    tri = lambda w: {tuple(w[i:i+3]) for i in range(len(w) - 2)}
    ut, pt = tri(uw), tri(pw)
    ov = len(ut & pt) / len(ut) if ut else 0.0
    out.append(dict(clip=r['clip'], user_src=u[4] if u else None, user_words=len(uw),
                    user_text=u[3] if u else None, prev_gap_s=round(start - ep(p[1]), 1) if p else None,
                    prev_spoken_ms=p[8] if p else None, tri_n=len(ut), tri_overlap=round(ov, 3),
                    sp_chars=r['second_pass_chars'], st_chars=r['streaming_chars'], src=r['stt_source'],
                    reason=r['second_pass_reason'], bound=r['second_pass_bound'], lead_s=r['second_pass_lead_s'],
                    clip_s=r['second_pass_clip_s'], peak=r['second_pass_vad_peak'], final=r['reason']))
json.dump(out, open(sys.argv[3], 'w'), indent=0)
print(len(out), collections.Counter(o['user_src'] for o in out))
print('overlap>=0.5 & tri>=2:', sum(o['tri_overlap'] >= 0.5 and o['tri_n'] >= 2 for o in out))
for o in out:
    if o['tri_overlap'] >= 0.3 and o['tri_n'] >= 2: print(o['clip'], o['user_src'], o['tri_n'], o['tri_overlap'], o['prev_gap_s'], (o['user_text'] or '')[:90])
