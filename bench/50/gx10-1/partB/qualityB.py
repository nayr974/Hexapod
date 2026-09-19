#!/usr/bin/env python3
"""Task 50 Part B item (2): does the DESCRIPTION survive a smaller clip?

THE SET IS A LABELLED SUBSTITUTE, NOT THE NIGHT'S TEN.  The night's ten
highest-salience events cannot be re-described at any size, and not merely
because they are old: `sev.build_clip` writes its mp4 to tmpfs and unlinks it
in a `finally` (sev.py:1176-1195), so THE CLIP IS NEVER PERSISTED AT ALL.  What
survives an event is ONE mid frame as a JPEG (`write_keyframe`, sev.py:1283),
pruned at KEYFRAME_KEEP_S = 1800 s.  So a clip for an event at any age does not
exist, and for six of tonight's top ten even that single frame is gone.

Instead: REAL camera frames from a recorded golden sequence,
~/bench-archive/31/34-c3-enter-dwell-leave (task 31 C.3, recorded
2026-09-13T07:10:53Z, 682 fresh frames of 1920x1080 at 8 Hz pulled from the
head camera; note: "Ryan out of frame at the start, walks in, dwells past 20 s,
leaves").  Decimated to SAMPLE_HZ = 2.0 exactly as ClipBuffer.push_jpeg does,
in 10-frame windows.

THE THREE SIZES COME FROM THE SAME UNDERLYING FRAMES.  Each window is built
three times through the PRODUCTION entry point `sev.build_clip` with
max_edge = 1280 (CLIP_MAX_EDGE, what the robot sends today), 960 and 640, and
sent with the PRODUCTION `sev.clip_messages`, so the only difference between
the three texts is the pixel count.
"""
import json, os, sys, time, urllib.request
from datetime import datetime, timezone

sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import build_clip, clip_messages, SAMPLE_HZ, CLIP_MAX_EDGE

SEQ = os.path.expanduser('~/bench-archive/31/34-c3-enter-dwell-leave')
BASE = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
OUT = '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partB/'
SIZES = [('720p', 1280), ('540p', 960), ('360p', 640)]
NF = 10
STARTS_S = [4.0, 28.0, 52.0, 76.0, 100.0]   # spread across the 125 s scene

def utc(): return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

def mget():
    t = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    o = {}
    for l in t.split('\n'):
        if l.startswith('vllm:num_requests_running'): o['run'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:num_requests_waiting{'): o['wait'] = float(l.rsplit(' ', 1)[1])
    return o

def wait_idle(limit=60.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        try:
            m = mget()
            if m['run'] == 0 and m['wait'] == 0: return True
        except Exception: pass
        time.sleep(0.25)
    return False

# ---- the frames: fresh rows only, decimated to SAMPLE_HZ ----------------
rows = [json.loads(l) for l in open(SEQ + '/manifest.jsonl')]
fresh = [r for r in rows if r['kind'] == 'fresh']
period = 1.0 / SAMPLE_HZ
windows = []
for s in STARTS_S:
    picked, nxt = [], s
    for r in fresh:
        if r['t'] >= nxt - 1e-9:
            picked.append(r); nxt = r['t'] + period
            if len(picked) == NF: break
    if len(picked) == NF:
        windows.append({'start_s': s, 'rows': picked,
                        'span_s': round(picked[-1]['t'] - picked[0]['t'], 3),
                        'recv': [picked[0]['recv_ts'], picked[-1]['recv_ts']]})

def send(mp4, timeout=300.0):
    body = {'model': MODEL, 'priority': 1,
            'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 256, 'temperature': 0.2,
            'messages': clip_messages(mp4)}
    d = json.dumps(body).encode()
    r = urllib.request.Request(BASE + '/v1/chat/completions', data=d,
                               headers={'Content-Type': 'application/json'})
    t0 = time.monotonic()
    o = json.loads(urllib.request.urlopen(r, timeout=timeout).read().decode())
    return {'call_ms': round((time.monotonic() - t0) * 1000, 1),
            'text': o['choices'][0]['message']['content'],
            'prompt_tokens': o['usage']['prompt_tokens'],
            'completion_tokens': o['usage']['completion_tokens']}

out = {'started': utc(), 'sequence': SEQ, 'set': 'LABELLED SUBSTITUTE -- NOT the night\'s ten events',
       'sample_hz': SAMPLE_HZ, 'clip_max_edge_today': CLIP_MAX_EDGE,
       'frames_per_clip': NF, 'windows': []}
for w in windows:
    frames = [(r['t'], open(os.path.join(SEQ, r['file']), 'rb').read()) for r in w['rows']]
    rec = {'start_s': w['start_s'], 'span_s': w['span_s'], 'recv': w['recv'],
           'files': [r['file'] for r in w['rows']], 'sizes': {}}
    for tag, edge in SIZES:
        c = build_clip(frames, fps=SAMPLE_HZ, max_edge=edge)
        wait_idle()
        try:
            r = send(c.mp4)
        except Exception as e:
            r = {'error': repr(e)}
        r.update({'wh': [c.width, c.height], 'mp4_bytes': len(c.mp4 or b''),
                  'mux_ms': round(c.mux_ms, 1), 'at': utc()})
        rec['sizes'][tag] = r
        print('  win@%5.1fs %-5s %dx%d %6dB prompt=%s %sms :: %s'
              % (w['start_s'], tag, c.width, c.height, len(c.mp4 or b''),
                 r.get('prompt_tokens'), r.get('call_ms'),
                 (r.get('text') or r.get('error', ''))[:110].replace('\n', ' ')), flush=True)
        time.sleep(2.0)
    out['windows'].append(rec)
    print('', flush=True)
out['finished'] = utc()
json.dump(out, open(OUT + 'qualityB.json', 'w'), indent=1)
print('wrote qualityB.json')
