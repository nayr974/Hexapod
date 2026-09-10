#!/usr/bin/env python3
"""Task 28 B.2: verify the received tree against gx10-2's index.txt, which
carries the HUB's published hashes (already confirmed against their blobs).

Resolves each snapshot-relative name THROUGH the symlink to the blob, so it
verifies the layout as the recipe will read it, not just the raw blobs.

posix_fadvise(DONTNEED) after each file: hashing 126 GiB otherwise pulls the
whole tree into page cache and MemFree collapses -- the trap this task has now
met five ways.
"""
import hashlib, os, pathlib, sys, time

REV = "7b719225242aacd3dbd3f9407468c2ee9a9d2594"
R = pathlib.Path("/var/tmp/hf-qwen28/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4")
SNAP = R / "snapshots" / REV

def memfree():
    for l in open("/proc/meminfo"):
        if l.startswith("MemFree:"):
            return int(l.split()[1]) / 1048576

before = memfree()
ok = bad = missing = size_ok = 0
bad_names = []
total = 0
t0 = time.time()
for line in (R / "index.txt").read_text().splitlines():
    if not line.strip() or line.startswith("#"):
        continue
    parts = line.split(None, 2)
    if len(parts) != 3:
        continue
    sha, size, name = parts[0], int(parts[1]), parts[2]
    p = SNAP / name
    if not p.exists():
        missing += 1; bad_names.append(("MISSING", name)); continue
    actual = p.stat().st_size
    total += actual
    if actual != size:
        bad += 1; bad_names.append(("SIZE", name)); continue
    if sha == "-":
        size_ok += 1; continue
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        while chunk := fh.read(8 << 20):
            h.update(chunk)
        try:
            os.posix_fadvise(fh.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        except Exception:
            pass
    if h.hexdigest() == sha:
        ok += 1
    else:
        bad += 1; bad_names.append(("SHA", name))
el = time.time() - t0
after = memfree()
print(f"  files checked      : {ok + size_ok + bad + missing}")
print(f"  LFS sha256 verified: {ok} ok, {sum(1 for k,_ in bad_names if k=='SHA')} bad")
print(f"  non-LFS size ok    : {size_ok}")
print(f"  missing            : {missing}")
print(f"  bytes              : {total} ({total/1024**3:.2f} GiB) in {el:.1f} s = {total/el/1e9:.2f} GB/s")
print(f"  MemFree {before:.2f} -> {after:.2f} GiB  (fadvise pass ran with the hashing)")
if bad_names:
    print("  PROBLEMS:")
    for k, n in bad_names[:10]:
        print(f"    {k} {n}")
    sys.exit(1)
print("  VERDICT: 0 bad, 0 missing")
