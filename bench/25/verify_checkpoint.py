#!/usr/bin/env python3
"""Task 25 B.2: verify the DeepSeek V4 Flash DSpark (abliterated 0731) checkpoint.

Lifted from `bench/17/partD/verify_checkpoint.py` and kept deliberately close
to it, including the two things that file had to be fixed for:

  1. The revision endpoint returns `lfs.sha256`; the paths-info endpoint calls
     the same value `lfs.oid`. Accept either, and FAIL LOUDLY if a
     `.safetensors` shard carries neither. The first run of task 17's script
     read only `oid`, found nothing, and printed "0 ok, 0 bad" with exit 0 --
     a verifier that verifies nothing and says so quietly is worse than none.
  2. `posix_fadvise(DONTNEED)` after each file. Without it, hashing 155 GiB
     pulls the whole checkpoint into page cache and MemFree collapses; on
     GB10 that is the condition that killed two runs of the task 17 script,
     and this box has 121 GiB of unified memory to protect.

Differences from task 17's: this is a `--local-dir` download rather than a hub
snapshot, the repo is gated so it needs the token, and it writes `index.txt`
for the fabric transfer to gx10-1.

  ~/venvs/vllm/bin/python bench/25/verify_checkpoint.py [--index PATH]
"""
import hashlib
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

REPO = "drowzeys/keys-DeepSeekV4-Flash-GA-0731-Dspark-Abliterated-Anchored-Tensors"
LOCAL = Path("/var/tmp/deepseek-v4-flash-dspark-ablit")

tok = ""
env = Path.home() / ".config/hexapod/hf.env"
if env.exists():
    for line in env.read_text().splitlines():
        if line.startswith("HF_TOKEN="):
            tok = line.split("=", 1)[1].strip()
tok = os.environ.get("HF_TOKEN", tok)

req = urllib.request.Request(
    f"https://huggingface.co/api/models/{REPO}?blobs=true",
    headers={"Authorization": f"Bearer {tok}"} if tok else {},
)
meta = json.loads(urllib.request.urlopen(req, timeout=60).read())

lfs_ok = lfs_bad = plain_ok = plain_bad = missing = 0
total_bytes = 0
bad: list[str] = []
rows: list[tuple[str, int, str]] = []
t0 = time.time()

for s in meta.get("siblings", []):
    name = s["rfilename"]
    p = LOCAL / name
    if not p.exists():
        missing += 1
        bad.append(f"MISSING {name}")
        continue
    size = p.stat().st_size
    total_bytes += size
    lfs = s.get("lfs") or {}
    oid = lfs.get("sha256") or lfs.get("oid")
    if oid is None and name.endswith(".safetensors"):
        bad.append(f"NO HASH PUBLISHED for shard {name}")
        lfs_bad += 1
        continue
    if oid:
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(8 << 20), b""):
                h.update(chunk)
            try:
                os.posix_fadvise(fh.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            except (AttributeError, OSError):
                pass
        got = h.hexdigest()
        rows.append((name, size, got))
        if got == oid:
            lfs_ok += 1
        else:
            lfs_bad += 1
            bad.append(f"SHA MISMATCH {name}: {got} != {oid}")
    else:
        want = s.get("size")
        rows.append((name, size, "-"))
        if want is None or want == size:
            plain_ok += 1
        else:
            plain_bad += 1
            bad.append(f"SIZE MISMATCH {name}: {size} != {want}")

dt = time.time() - t0
print(f"repo      : {REPO}")
print(f"local dir : {LOCAL}")
print(f"files     : {len(meta.get('siblings', []))}")
print(f"LFS sha256 verified : {lfs_ok} ok, {lfs_bad} bad")
if lfs_ok == 0:
    print("  !! no file was hash-verified -- treat this run as a FAILURE")
print(f"non-LFS size checked: {plain_ok} ok, {plain_bad} bad")
print(f"missing   : {missing}")
print(f"bytes     : {total_bytes} ({total_bytes / 2**30:.2f} GiB) in {dt:.1f} s"
      f" = {total_bytes / 1e9 / dt:.2f} GB/s")
for line in bad[:20]:
    print("  " + line)

idx = None
for i, a in enumerate(sys.argv):
    if a == "--index" and i + 1 < len(sys.argv):
        idx = Path(sys.argv[i + 1])
if idx is not None and not bad:
    with idx.open("w") as fh:
        fh.write(f"# {REPO}\n# verified on gx10-2 {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
        fh.write("# sha256 is the Hub's published hash, confirmed against the local file.\n")
        fh.write("# '-' means a non-LFS file the Hub publishes no hash for; size is checked instead.\n")
        fh.write(f"# {'sha256':64}  {'size':>14}  name\n")
        for name, size, got in sorted(rows):
            fh.write(f"{got:64}  {size:14d}  {name}\n")
    print(f"index     : {idx} ({len(rows)} rows)")
elif idx is not None:
    print(f"index     : NOT written -- {len(bad)} problem(s); an index of a bad tree is a trap")

sys.exit(1 if bad else 0)
