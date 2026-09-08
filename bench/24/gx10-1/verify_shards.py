#!/usr/bin/env python3
"""Task 24 B.2: verify a downloaded checkpoint against the Hub's own record.

Same shape as task 17's bench/17/partD/verify_checkpoint.py, generalised to take
repo + local dir on the command line and to work on a --local-dir download rather
than a hub-cache snapshot.

Every LFS file the Hub lists carries an `oid`/`sha256` that IS its sha256. This
hashes each local file and compares. Non-LFS files (small json/txt) have no oid;
their size is checked instead and they are reported separately.

The bug task 17 fixed and that is kept here: a .safetensors shard that carries
NO published hash is a LOUD FAILURE, never a silent fall-through to a size check.

usage: verify_shards.py <repo_id> <local_dir> [revision]
"""
import hashlib, os, sys, time
from pathlib import Path
from huggingface_hub import HfApi

repo = sys.argv[1]
root = Path(sys.argv[2])
rev = sys.argv[3] if len(sys.argv) > 3 else None

api = HfApi()
info = api.model_info(repo, revision=rev, files_metadata=True)
print(f"repo      : {repo}")
print(f"revision  : {info.sha}")
print(f"local dir : {root}")

def oid_of(s):
    lfs = getattr(s, "lfs", None)
    if lfs is None:
        return None
    for attr in ("sha256", "oid"):
        v = getattr(lfs, attr, None) if not isinstance(lfs, dict) else lfs.get(attr)
        if v:
            return v
    return None

lfs_ok = lfs_bad = plain_ok = plain_bad = missing = 0
total_bytes = 0
bad = []
t0 = time.time()
for s in sorted(info.siblings, key=lambda x: x.rfilename):
    name = s.rfilename
    p = root / name
    if not p.exists():
        missing += 1; bad.append(f"MISSING {name}"); continue
    size = p.stat().st_size
    total_bytes += size
    oid = oid_of(s)
    if oid is None and name.endswith(".safetensors"):
        bad.append(f"NO HASH PUBLISHED for shard {name}"); lfs_bad += 1; continue
    if oid:
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(8 << 20), b""):
                h.update(chunk)
            # Task 17's lesson: drop this file's clean pages before the next one,
            # or hashing 184 GiB pulls the whole checkpoint into page cache and
            # MemFree collapses on GB10 (task 04's condition; it killed two runs).
            try:
                os.posix_fadvise(fh.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            except (AttributeError, OSError):
                pass
        got = h.hexdigest()
        if got == oid:
            lfs_ok += 1
            print(f"  OK   {name}  {size} B  sha256={got}")
        else:
            lfs_bad += 1
            bad.append(f"SHA MISMATCH {name}: {got} != {oid}")
            print(f"  BAD  {name}  {got} != {oid}")
    else:
        want = s.size
        if want is None or want == size:
            plain_ok += 1
        else:
            plain_bad += 1; bad.append(f"SIZE MISMATCH {name}: {size} != {want}")

dt = time.time() - t0
print(f"files listed by Hub : {len(info.siblings)}")
print(f"LFS sha256 verified : {lfs_ok} ok, {lfs_bad} bad")
if lfs_ok == 0:
    print("  !! no file was hash-verified -- treat this run as a FAILURE")
print(f"non-LFS size checked: {plain_ok} ok, {plain_bad} bad")
print(f"missing             : {missing}")
print(f"bytes               : {total_bytes} ({total_bytes/1073741824:.2f} GiB) in {dt:.1f} s = {total_bytes/1e9/dt:.2f} GB/s")
for line in bad[:20]:
    print("  " + line)
sys.exit(1 if bad else 0)
