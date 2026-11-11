#!/usr/bin/env python3
"""435 step 2: prove the FP8-engram snapshot equals live but for the engram.

Reads only. Large files are read with O_DIRECT (no page cache is filled or
evicted beside the serving engine) and throttled to MBPS. Small files (<=64 MiB)
are read normally. Writes JSON to argv[3].

  python3 -I hash435.py <new_snapshot> <live_snapshot> <out.json> [MBPS]
"""
import hashlib
import json
import mmap
import os
import struct
import sys
import time

NEW, LIVE, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
MBPS = float(sys.argv[4]) if len(sys.argv) > 4 else 400.0
SMALL = 64 * 1024 * 1024
CHUNK = 16 * 1024 * 1024


def sha_small(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def direct_chunks(path):
    """Yield (offset, bytes) over the whole file via O_DIRECT, throttled."""
    size = os.path.getsize(path)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECT)
    buf = mmap.mmap(-1, CHUNK)
    try:
        off = 0
        t0 = time.monotonic()
        while off < size:
            n = os.preadv(fd, [buf], off)
            if n <= 0:
                raise IOError('short read at %d of %s' % (off, path))
            yield off, buf[:n]
            off += n
            want = off / (MBPS * 1e6)
            dt = time.monotonic() - t0
            if want > dt:
                time.sleep(want - dt)
    finally:
        os.close(fd)
        buf.close()


def sha_direct(path):
    h = hashlib.sha256()
    for _, b in direct_chunks(path):
        h.update(b)
    return h.hexdigest()


def st_header(path):
    with open(path, 'rb') as f:
        n = struct.unpack('<Q', f.read(8))[0]
        hdr = json.loads(f.read(n))
    return 8 + n, hdr


def tensor_hashes(path):
    """sha256 per tensor (by its data byte range) plus the whole file, one pass."""
    base, hdr = st_header(path)
    spans = sorted(((base + v['data_offsets'][0], base + v['data_offsets'][1], k)
                    for k, v in hdr.items() if k != '__metadata__'))
    hs = {k: hashlib.sha256() for _, _, k in spans}
    whole = hashlib.sha256()
    i = 0
    for off, b in direct_chunks(path):
        whole.update(b)
        end = off + len(b)
        j = i
        while j < len(spans) and spans[j][0] < end:
            s, e, k = spans[j]
            lo, hi = max(s, off), min(e, end)
            if hi > lo:
                hs[k].update(b[lo - off:hi - off])
            j += 1
        while i < len(spans) and spans[i][1] <= end:
            i += 1
    meta = {k: (v['dtype'], v['shape']) for k, v in hdr.items() if k != '__metadata__'}
    return whole.hexdigest(), {k: h.hexdigest() for k, h in hs.items()}, meta


def main():
    t0 = time.time()
    out = {'start_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t0)),
           'new': NEW, 'live': LIVE, 'mbps_cap': MBPS, 'files': {}}
    new_names = sorted(os.listdir(NEW))
    live_names = sorted(os.listdir(LIVE))
    out['only_in_live'] = [n for n in live_names if n not in new_names]
    out['only_in_new'] = [n for n in new_names if n not in live_names]
    for name in new_names:
        p = os.path.join(NEW, name)
        st = os.lstat(p)
        rec = {'size': st.st_size, 'dev_ino': [st.st_dev, st.st_ino], 'nlink': st.st_nlink,
               'regular': os.path.isfile(p) and not os.path.islink(p)}
        lp = os.path.join(LIVE, name)
        if os.path.exists(lp):
            lst = os.lstat(lp)
            rec['live_size'] = lst.st_size
            rec['live_dev_ino'] = [lst.st_dev, lst.st_ino]
            rec['same_inode_as_live'] = (lst.st_dev, lst.st_ino) == (st.st_dev, st.st_ino)
        if st.st_size <= SMALL:
            rec['sha256'] = sha_small(p)
            if os.path.exists(lp):
                rec['live_sha256'] = sha_small(lp)
            rec['how'] = 'read'
        elif rec.get('same_inode_as_live'):
            rec['sha256'] = None
            rec['how'] = 'same inode as live; not re-read (the lock carries live\'s sha256)'
        elif name == 'model-00034-of-00036.safetensors':
            w, th, meta = tensor_hashes(p)
            lw, lth, lmeta = tensor_hashes(lp)
            rec['sha256'], rec['live_sha256'] = w, lw
            rec['how'] = 'O_DIRECT, per tensor, both files'
            rec['tensors_new'] = len(th)
            rec['tensors_live'] = len(lth)
            rec['tensors_only_in_live'] = sorted(set(lth) - set(th))
            rec['tensors_only_in_new'] = sorted(set(th) - set(lth))
            rec['tensors_bytes_differ'] = sorted(k for k in th if k in lth and th[k] != lth[k])
            rec['tensors_meta_differ'] = sorted(k for k in th if k in lmeta
                                                and meta[k] != lmeta[k])
            rec['tensors_identical'] = sum(1 for k in th if k in lth and th[k] == lth[k])
        else:
            rec['sha256'] = sha_direct(p)
            rec['how'] = 'O_DIRECT'
        out['files'][name] = rec
        print(name, rec.get('how'), rec.get('sha256'), flush=True)
    # config.json and the index: what changed, by key
    def load(d, n):
        with open(os.path.join(d, n)) as f:
            return json.load(f)

    def flat(o, pre=''):
        if isinstance(o, dict):
            r = {}
            for k, v in o.items():
                r.update(flat(v, pre + '/' + k))
            return r
        return {pre: o}
    cn, cl = flat(load(NEW, 'config.json')), flat(load(LIVE, 'config.json'))
    out['config_diff'] = {k: [cl.get(k), cn.get(k)] for k in sorted(set(cn) | set(cl))
                          if cn.get(k) != cl.get(k)}
    inew, ilive = load(NEW, 'model.safetensors.index.json'), load(LIVE, 'model.safetensors.index.json')
    wn, wl = inew['weight_map'], ilive['weight_map']
    eng = 'ngram_embedding'
    out['index'] = {
        'tensors_new': len(wn), 'tensors_live': len(wl),
        'non_engram_tensors_new': sum(1 for k in wn if eng not in k),
        'non_engram_tensors_live': sum(1 for k in wl if eng not in k),
        'non_engram_same_file': sum(1 for k in wn if eng not in k and wl.get(k) == wn[k]),
        'non_engram_moved_or_missing': sorted(k for k in wl if eng not in k and wn.get(k) != wl[k]),
        'engram_tensors_new': sum(1 for k in wn if eng in k),
        'engram_tensors_live': sum(1 for k in wl if eng in k),
        'metadata_new': inew.get('metadata'), 'metadata_live': ilive.get('metadata'),
    }
    out['end_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    out['wall_s'] = round(time.time() - t0, 1)
    with open(OUT, 'x') as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write('\n')
    print('done', out['wall_s'], 's', flush=True)


if __name__ == '__main__':
    main()
