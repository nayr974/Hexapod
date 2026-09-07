#!/usr/bin/env python3
"""Task 17 D.2: verify the 0731 checkpoint on disk against the Hub's own record.

Every LFS file the Hub lists carries an `oid` that IS its sha256. This hashes
each file in the local snapshot and compares. Non-LFS files (small json/txt) have
no oid; their size is checked instead and they are reported separately.
"""
import hashlib, json, os, sys, time, urllib.request
from pathlib import Path

REPO = "deepseek-ai/DeepSeek-V4-Flash-0731"
REV  = "7872f01b1d1fe23eabc4c98b48bffcef5a386062"
SNAP = Path("/home/ryan/.cache/huggingface/hub/"
            f"models--{REPO.replace('/','--')}/snapshots/{REV}")

url = f"https://huggingface.co/api/models/{REPO}/revision/{REV}?blobs=true"
meta = json.loads(urllib.request.urlopen(url, timeout=60).read())

lfs_ok = lfs_bad = plain_ok = plain_bad = missing = 0
total_bytes = 0
t0 = time.time()
bad = []
for s in meta.get("siblings", []):
    name = s["rfilename"]
    p = SNAP / name
    if not p.exists():
        missing += 1; bad.append(f"MISSING {name}"); continue
    size = p.stat().st_size
    total_bytes += size
    # The revision endpoint returns lfs.sha256; the paths-info endpoint calls the
    # same value lfs.oid. Accept either, and FAIL LOUDLY if a safetensors shard
    # carries neither -- a silent fall-through to a size-only check is not
    # verification, which is exactly the bug the first run of this script had.
    lfs = s.get("lfs") or {}
    oid = lfs.get("sha256") or lfs.get("oid")
    if oid is None and name.endswith(".safetensors"):
        bad.append(f"NO HASH PUBLISHED for shard {name}"); lfs_bad += 1; continue
    if oid:
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(8 << 20), b""):
                h.update(chunk)
            # Drop this file's clean pages before moving to the next one. Without
            # it, hashing 155 GiB pulls the whole checkpoint into page cache and
            # MemFree collapses -- on GB10 that is the same condition task 04
            # recorded, and it killed two earlier runs of this script.
            try:
                os.posix_fadvise(fh.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            except (AttributeError, OSError):
                pass
        if h.hexdigest() == oid:
            lfs_ok += 1
        else:
            lfs_bad += 1; bad.append(f"SHA MISMATCH {name}: {h.hexdigest()} != {oid}")
    else:
        want = s.get("size")
        if want is None or want == size:
            plain_ok += 1
        else:
            plain_bad += 1; bad.append(f"SIZE MISMATCH {name}: {size} != {want}")

dt = time.time() - t0
print(f"repo      : {REPO} @ {REV}")
print(f"snapshot  : {SNAP}")
print(f"files     : {len(meta.get('siblings', []))}")
print(f"LFS sha256 verified : {lfs_ok} ok, {lfs_bad} bad")
if lfs_ok == 0:
    print("  !! no file was hash-verified -- treat this run as a FAILURE")
print(f"non-LFS size checked: {plain_ok} ok, {plain_bad} bad")
print(f"missing   : {missing}")
print(f"bytes     : {total_bytes} ({total_bytes/1073741824:.2f} GiB) in {dt:.1f} s"
      f" = {total_bytes/1e9/dt:.2f} GB/s")
for line in bad[:20]:
    print("  " + line)
sys.exit(1 if bad else 0)
