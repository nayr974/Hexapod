#!/usr/bin/env python3
"""Task 28 B.2: verify the Qwen NVFP4 checkpoint against the Hub.

Carried from bench/25/verify_checkpoint.py, which verified a --local-dir tree.
THIS ONE VERIFIES AN HF CACHE LAYOUT, which is a different shape:

    hub/models--<repo>/refs/main          -> the revision
    hub/models--<repo>/snapshots/<rev>/x  -> a SYMLINK to ../../blobs/<hash>
    hub/models--<repo>/blobs/<hash>       -> the real file

so the file to hash is the symlink's target, and a naive walk that follows
symlinks counts every byte twice (it reported 251.93 GiB for a 125.96 GiB tree
before this was noticed). Everything below resolves through the snapshot and
hashes each BLOB exactly once.

Kept from task 25 deliberately: accept lfs.sha256 OR lfs.oid and FAIL LOUDLY if
a .safetensors shard has neither, and posix_fadvise(DONTNEED) after each file so
hashing 126 GiB does not leave 126 GiB in page cache on a box with 37 GiB free.

  ~/venvs/vllm/bin/python bench/28/gx10-2/verify_checkpoint.py [--index PATH] [--links PATH]
"""
import hashlib, json, os, sys, time, urllib.request
from pathlib import Path

REPO = "RadixArk/Qwen3.8-Flash-Next-NVFP4"
HF_HOME = Path("/var/tmp/qwen-hf")
REPO_DIR = HF_HOME / "hub" / ("models--" + REPO.replace("/", "--"))

rev = (REPO_DIR / "refs" / "main").read_text().strip()
SNAP = REPO_DIR / "snapshots" / rev

tok = os.environ.get("HF_TOKEN", "")
req = urllib.request.Request(
    f"https://huggingface.co/api/models/{REPO}?blobs=true",
    headers={"Authorization": f"Bearer {tok}"} if tok else {},
)
meta = json.loads(urllib.request.urlopen(req, timeout=60).read())

lfs_ok = lfs_bad = plain_ok = plain_bad = missing = 0
total = 0
bad: list[str] = []
rows: list[tuple[str, int, str]] = []
links: list[tuple[str, str]] = []
t0 = time.time()

for s in meta.get("siblings", []):
    name = s["rfilename"]
    p = SNAP / name
    if not p.exists():
        missing += 1; bad.append(f"MISSING {name}"); continue
    # record the symlink map: snapshot entry -> its relative target
    if p.is_symlink():
        links.append((name, os.readlink(p)))
    real = p.resolve()
    size = real.stat().st_size
    total += size
    lfs = s.get("lfs") or {}
    oid = lfs.get("sha256") or lfs.get("oid")
    if oid is None and name.endswith(".safetensors"):
        bad.append(f"NO HASH PUBLISHED for shard {name}"); lfs_bad += 1; continue
    if oid:
        h = hashlib.sha256()
        with open(real, "rb") as fh:
            for c in iter(lambda: fh.read(8 << 20), b""):
                h.update(c)
            try:
                os.posix_fadvise(fh.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            except (AttributeError, OSError):
                pass
        got = h.hexdigest()
        rows.append((name, size, got))
        if got == oid: lfs_ok += 1
        else: lfs_bad += 1; bad.append(f"SHA MISMATCH {name}: {got} != {oid}")
    else:
        want = s.get("size")
        rows.append((name, size, "-"))
        if want is None or want == size: plain_ok += 1
        else: plain_bad += 1; bad.append(f"SIZE MISMATCH {name}: {size} != {want}")

dt = time.time() - t0
print(f"repo      : {REPO}")
print(f"revision  : {rev}")
print(f"snapshot  : {SNAP}")
print(f"files     : {len(meta.get('siblings', []))}")
print(f"LFS sha256 verified : {lfs_ok} ok, {lfs_bad} bad")
if lfs_ok == 0:
    print("  !! nothing was hash-verified -- treat this run as a FAILURE")
print(f"non-LFS size checked: {plain_ok} ok, {plain_bad} bad")
print(f"missing   : {missing}")
print(f"bytes     : {total} ({total/2**30:.2f} GiB) in {dt:.1f} s = {total/1e9/dt:.2f} GB/s")
print(f"symlinks  : {len(links)}")
for line in bad[:20]:
    print("  " + line)

def arg(flag):
    return sys.argv[sys.argv.index(flag)+1] if flag in sys.argv else None

idx, lnk = arg("--index"), arg("--links")
if not bad and idx:
    with open(idx, "w") as fh:
        fh.write(f"# {REPO}\n# revision {rev}\n")
        fh.write(f"# verified on gx10-2 {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
        fh.write("# sha256 is the Hub's published hash, confirmed against the local blob.\n")
        fh.write("# '-' = a non-LFS file the Hub publishes no hash for; size checked instead.\n")
        fh.write(f"# {'sha256':64}  {'size':>14}  name\n")
        for n, sz, g in sorted(rows):
            fh.write(f"{g:64}  {sz:14d}  {n}\n")
    print(f"index     : {idx} ({len(rows)} rows)")
if not bad and lnk:
    with open(lnk, "w") as fh:
        fh.write(f"# {REPO}\n# revision {rev}\n")
        fh.write("# THE SYMLINK MAP. Format: one entry per line, TAB separated:\n")
        fh.write("#   <snapshot-relative name>\\t<relative symlink target>\n")
        fh.write("# Rebuild with, from inside snapshots/<rev>/:\n")
        fh.write("#   while IFS=$'\\t' read -r n t; do mkdir -p \"$(dirname \"$n\")\"; ln -sfn \"$t\" \"$n\"; done < links.txt\n")
        fh.write("# The targets are relative (../../blobs/<hash>) and MUST stay relative:\n")
        fh.write("# the recipe mounts the cache at /hf inside the container, so an absolute\n")
        fh.write("# host path would not resolve there.\n")
        for n, t in sorted(links):
            fh.write(f"{n}\t{t}\n")
    print(f"links     : {lnk} ({len(links)} rows)")

sys.exit(1 if bad else 0)
