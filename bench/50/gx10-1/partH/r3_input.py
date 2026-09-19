"""Rebuild scene-1-f8 (clip + render request body) ON gx10-1 and prove both are
byte-identical to what was served to gx10-2, against render-xfer-MANIFEST.sha256.
R3 is worthless if its input is "the same clip" by assertion.

lib50d reads BRAIN_TIER_B_URL at import; it is given an unroutable placeholder.
NOTHING here calls tier B -- only clip_at / build_clip are used, no secret read.
"""
import hashlib, json, os, sys
sys.path.insert(0, '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partD')
import cv2
print("cv2 %s  (interpreter %s)" % (cv2.__version__, sys.executable))
import lib50d as D

MAN = {}
for l in open('/home/ryan/Repos/Hexapod/bench/50/gx10-1/render-xfer-MANIFEST.sha256'):
    if l.startswith('#'): continue
    p = l.split()
    if len(p) == 2: MAN[p[1]] = p[0]

print("scene 1 = window start 2.0 s, 8 frames, max_edge 960, %.1f fps (lib50d.clip_at)"
      % D.SAMPLE_HZ)
c, b64, t0 = D.clip_at(2.0, nf=8, edge=960)
sha = hashlib.sha256(c.mp4).hexdigest()
want = MAN['clips/scene-1-f8.mp4']
print("clip  %d B  %dx%d  first_frame_t=%.6f" % (len(c.mp4), c.width, c.height, t0))
print("clip  sha256 %s" % sha)
print("manif sha256 %s   -> %s" % (want, "MATCH" if sha == want else "*** MISMATCH ***"))
cold = json.load(open('/home/ryan/Repos/Hexapod/bench/50/gx10-1/partD/cold_clips.json'))
c2 = next(r for r in cold['new'] if r['offset_s'] == 2.0)
print("partD/cold_clips.json offset 2.0 sha256 %s -> %s   (arms (7)/(8) sent this clip)"
      % (c2['sha256'], "MATCH" if c2['sha256'] == sha else "*** MISMATCH ***"))
if sha != want:
    sys.exit("refusing to build a body on a clip that is not the served clip")

tpl = json.load(open('/home/ryan/Repos/Hexapod/bench/50/gx10-1/render-body-TEMPLATE.json'))
tpl.pop('_README')
tpl['messages'][0]['content'][0]['video_url']['url'] = 'data:video/mp4;base64,' + b64
wantb = MAN['bodies/scene-1-f8.json']
print()
# The served body's exact serialisation, FOUND BY SEARCH and then confirmed by
# sha256 -- not guessed and not assumed: json.dumps(..., indent=1) with the
# default ensure_ascii=True, plus a trailing newline.  (ensure_ascii matters:
# the SEV prompt contains an em-dash, which the default escapes to \u2014.)
for name, kw, nl in (('indent1+nl', {'indent': 1}, '\n'),
                     ('compact', {'separators': (',', ':')}, ''),
                     ('default', {}, '')):
    raw = (json.dumps(tpl, **kw) + nl).encode()
    h = hashlib.sha256(raw).hexdigest()
    ok = h == wantb
    print("body serialisation %-10s %10d B  sha256 %s  %s"
          % (name, len(raw), h, "MATCH -- this is the served body" if ok else ""))
    if ok:
        open('/dev/shm/t50h/scene-1-f8.request.json', 'wb').write(raw)
        print("\nwrote /dev/shm/t50h/scene-1-f8.request.json"
              "\n  byte-identical to bodies/scene-1-f8.json served to gx10-2, so R3"
              "\n  renders THE SAME REQUEST on this box that gx10-2 rendered on that one.")
        break
else:
    print("\n*** no serialisation reproduced the served body sha %s ***" % wantb)
    print("    R3 would then compare a DIFFERENT request -- not writing it.")
