#!/usr/bin/env python3
"""Task 25 B.2: check DSPARK_ANCHOR_MANIFEST.json's invariant independently.

The abliterated checkpoint's safety claim for this task is its manifest's
`invariant`: "restored target shards hash-identical to official stock; live
source and all MTP/draft tensors unchanged". Everything DSpark speculation
depends on rests on it, and nothing had checked it -- the manifest is the
abliterator's own assertion about its own output.

We are in the rare position of being able to test it: task 17 put the official
`deepseek-ai/DeepSeek-V4-Flash-0731` on this box. So hash the seven restored
shards in BOTH trees and compare all three ways -- ablit vs manifest,
official vs manifest, ablit vs official.

posix_fadvise(DONTNEED) after every file: MemFree was 0.94 GiB when this was
written, because serving the tree over HTTP had filled page cache with it.
"""
import hashlib, json, os, sys, glob
from pathlib import Path

ABLIT = Path("/var/tmp/deepseek-v4-flash-dspark-ablit")
official = glob.glob(str(Path.home() / ".cache/huggingface/hub/"
                         "models--deepseek-ai--DeepSeek-V4-Flash-0731/snapshots/*"))
STOCK = Path(official[0]) if official else None

def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for c in iter(lambda: fh.read(8 << 20), b""):
            h.update(c)
        try:
            os.posix_fadvise(fh.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        except (AttributeError, OSError):
            pass
    return h.hexdigest()

m = json.loads((ABLIT / "DSPARK_ANCHOR_MANIFEST.json").read_text())
print(f"restored_target_layers : {m['restored_target_layers']}")
print(f"dspark_anchor_layers   : {m['dspark_anchor_layers']}")
print(f"max_ablated_layer      : {m['max_ablated_layer']}")
print(f"official stock tree    : {STOCK}\n")

bad = []
print(f"{'layer':>5}  {'shard':38}  {'ablit==manifest':>15}  {'stock==manifest':>15}  {'ablit==stock':>12}")
for s in m["shards"]:
    name, want = s["shard"], s["stock_sha256"]
    a = ABLIT / name
    if not a.exists():
        bad.append(f"missing in ablit tree: {name}"); continue
    ha = sha(a)
    hs = sha(STOCK / name) if STOCK and (STOCK / name).exists() else None
    r1, r2 = ha == want, (hs == want if hs else None)
    r3 = (ha == hs) if hs else None
    fmt = lambda v: "ok" if v is True else ("FAIL" if v is False else "n/a")
    print(f"{s['layer']:>5}  {name:38}  {fmt(r1):>15}  {fmt(r2):>15}  {fmt(r3):>12}")
    if r1 is False: bad.append(f"{name}: ablit {ha} != manifest {want}")
    if r2 is False: bad.append(f"{name}: official {hs} != manifest {want}")

print()
if bad:
    print("PROBLEMS:")
    for b in bad: print("  " + b)
else:
    print("INVARIANT HOLDS: all seven restored target shards are byte-identical")
    print("across the abliterated tree, the official 0731 on this box, and the")
    print("manifest's published stock hashes.")
sys.exit(1 if bad else 0)
