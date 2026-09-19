#!/usr/bin/env python3
"""Task 50 Part H step 3 -- DRY-RUN payload maker.

The real payloads are rendered on gx10-2 and do not exist on this box yet, and
the measurement window is not open.  This builds a TINY substitute so the whole
harness -- the generate route, the probe offsets, the row shape, the chunk
recording and the equality check -- can be exercised before the window rather
than during it.

WHAT IT MAKES, in /dev/shm (tmpfs: never touches the page cache):
  dry32-f1.payload.json       that request rendered through THIS box's live
                              render route -- a REAL GenerateRequest with real
                              token_ids and a real base64+msgpack features blob
  aux/dry32-f1.request.json   the chat request carrying one 32x32 PNG
  aux/dry32-f1.blobfail.json  the same payload with ONE BYTE of the blob altered
  aux/dry32-f1.tokfail.json   the same payload with ONE token_id altered

Only the payload sits in the payloads directory itself; partH.py discovers
`*.payload.json` and nothing else, so a corrupted twin can never be POSTed to
the engine by accident.

The last two exist so the equality check can be made to FAIL on purpose.  A
check that has only ever passed is not a check; this project has already struck
one counter tonight for exactly that reason.

THE PNG IS BUILT BY HAND (zlib + struct), not by an image library, so the dry
run has no dependency the real run does not have.

COST: one front-end render of a 32x32 image on the live engine.  Gated on the
turns table first, exactly like every other request here.
"""
import argparse, base64, hashlib, json, os, struct, sys, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib50h as L

MODEL = 'qwen3.8-flash-next'


def png_32x32():
    w = h = 32
    rows = b''
    for y in range(h):
        rows += b'\x00' + bytes(
            v for x in range(w) for v in ((x * 8) % 256, (y * 8) % 256, ((x ^ y) * 8) % 256))

    def chunk(typ, data):
        c = typ + data
        return struct.pack('>I', len(data)) + c + struct.pack('>I', zlib.crc32(c) & 0xffffffff)

    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows, 9))
            + chunk(b'IEND', b''))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='/dev/shm/t50h-dry')
    ap.add_argument('--name', default='dry32-f1')
    ap.add_argument('--max-tokens', type=int, default=16)
    a = ap.parse_args()
    aux = os.path.join(a.out, 'aux')
    os.makedirs(a.out, exist_ok=True)
    os.makedirs(aux, exist_ok=True)

    png = png_32x32()
    uri = 'data:image/png;base64,' + base64.b64encode(png).decode('ascii')
    req = {'model': MODEL,
           'messages': [{'role': 'user', 'content': [
               {'type': 'image_url', 'image_url': {'url': uri}},
               {'type': 'text', 'text': 'Describe this image.'}]}],
           'max_tokens': a.max_tokens, 'temperature': 0.2,
           'chat_template_kwargs': {'enable_thinking': False}}
    rp = os.path.join(aux, a.name + '.request.json')
    open(rp, 'wb').write(json.dumps(req).encode())
    print('png %d B   request %s (%d B)' % (len(png), rp, os.path.getsize(rp)))

    g = L.gate(5, 'mkdry-render')
    print('gate: %s' % json.dumps(g))
    L.wait_idle()
    t0 = time.monotonic()
    r = L.post('127.0.0.1', 18300, '/v1/chat/completions/render',
               json.dumps(req).encode(), t0, timeout=300.0, capture_body=True)
    body = r.pop('_body', b'')
    print('render status=%s wall=%.3f s resp=%d B chunks=%d'
          % (r.get('status'), r.get('total_s') or -1, r.get('resp_bytes') or 0,
             r.get('n_chunks') or 0))
    if r.get('status') != 200:
        print('RENDER FAILED: %s' % body[:800].decode('utf-8', 'replace'))
        return 2
    pay = json.loads(body)
    f = pay.get('features') or {}
    kd = f.get('kwargs_data')
    print('token_ids n=%d   modalities=%s   kwargs_data=%s   blob_sha256=%s'
          % (len(pay.get('token_ids') or []), sorted((f.get('mm_hashes') or {}).keys()),
             'present' if kd is not None else 'NULL', L.blob_sha256(pay)))
    if kd is not None:
        for mod, items in kd.items():
            print('   %s: %d item(s), base64 lengths %s'
                  % (mod, len(items), [len(i) if i else None for i in items]))

    pp = os.path.join(a.out, a.name + '.payload.json')
    open(pp, 'wb').write(body)
    print('payload %s (%d B)' % (pp, os.path.getsize(pp)))

    # ---- the deliberate failures -------------------------------------------
    # ONE byte of the blob.  base64 is 6 bits/char, so changing a single
    # character changes at most 3 decoded bytes and usually exactly one -- the
    # smallest edit the check must still catch.
    made = []
    if kd:
        bad = json.loads(body)
        mod = sorted(kd)[0]
        items = bad['features']['kwargs_data'][mod]
        idx = next((i for i, v in enumerate(items) if v), None)
        if idx is not None:
            s = items[idx]
            pos = len(s) // 2
            ch = s[pos]
            alt = 'B' if ch != 'B' else 'C'
            items[idx] = s[:pos] + alt + s[pos + 1:]
            bp = os.path.join(aux, a.name + '.blobfail.json')
            open(bp, 'wb').write(json.dumps(bad).encode())
            made.append(bp)
            print('blobfail %s  (modality=%s item=%d char %d: %r -> %r; blob_sha256=%s)'
                  % (bp, mod, idx, pos, ch, alt, L.blob_sha256(bad)))
    bad2 = json.loads(body)
    ids = bad2['token_ids']
    j = len(ids) // 2
    old = ids[j]
    ids[j] = old + 1 if old + 1 < 100000 else old - 1
    tp = os.path.join(aux, a.name + '.tokfail.json')
    open(tp, 'wb').write(json.dumps(bad2).encode())
    made.append(tp)
    print('tokfail  %s  (token_ids[%d]: %d -> %d)' % (tp, j, old, ids[j]))

    print('sha256 payload=%s' % hashlib.sha256(body).hexdigest())
    for m in made:
        print('sha256 %-46s %s' % (os.path.basename(m),
                                   hashlib.sha256(open(m, 'rb').read()).hexdigest()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
