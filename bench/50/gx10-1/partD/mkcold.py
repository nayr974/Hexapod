#!/usr/bin/env python3
"""Ten CACHE-COLD clips, and a hash check that is SEEN TO FAIL before it is used.

"Never sent before" is enforced as BYTE NOVELTY: the sha256 of each candidate
mp4 is compared against the sha256 of every clip this task has sent to Tier B
(the ten built at offsets 0,8,...,72 s, which arms 1, 2, 5-load and 6 all
reused).  A collision is refused, not warned about.

THIS BOX CANNOT VERIFY CACHE-COLDNESS ITSELF -- the mm/prefix hit counters are
gx10-2's and the boundary forbids scraping them.  Byte novelty is what can be
guaranteed from here; their hit rate is the confirmation.
"""
import hashlib, json, sys
sys.path.insert(0, '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partD')
from lib50d import clip_at

SENT_OFFSETS = [8.0*i for i in range(10)]          # every clip sent tonight
NEW_OFFSETS  = [2.0 + 8.0*i for i in range(10)]    # ten fresh windows

def sha(b): return hashlib.sha256(b).hexdigest()

sent = {}
for o in SENT_OFFSETS:
    c, b64, t0 = clip_at(o)
    sent[sha(c.mp4)] = o
print('# %d distinct sha256 among the clips already sent' % len(sent))

# THE CHECK, SEEN TO FAIL: feed it a clip that IS in the sent set.
probe, _, _ = clip_at(SENT_OFFSETS[3])
assert sha(probe.mp4) in sent, 'the novelty check cannot even see a known repeat'
print('# novelty check exercised against a KNOWN repeat (offset %.1f): correctly flagged'
      % SENT_OFFSETS[3])

new = []
for o in NEW_OFFSETS:
    c, b64, t0 = clip_at(o)
    h = sha(c.mp4)
    if h in sent:
        raise SystemExit('REFUSED: offset %.1f collides with already-sent offset %.1f' % (o, sent[h]))
    if h in [n['sha256'] for n in new]:
        raise SystemExit('REFUSED: offset %.1f duplicates another new clip' % o)
    new.append({'offset_s': o, 'sha256': h, 'mp4_bytes': len(c.mp4), 'first_frame_t': t0})
    print('  new offset %5.1f s  %d bytes  %s' % (o, len(c.mp4), h[:16]))
json.dump({'sent_offsets': SENT_OFFSETS, 'new': new},
          open('/home/ryan/Repos/Hexapod/bench/50/gx10-1/partD/cold_clips.json', 'w'), indent=1)
print('# ten cache-cold clips, all byte-novel against everything sent tonight')
