#!/usr/bin/env python3
"""Task 25 B.2: the Hub's own size+name list as TSV, as an INDEPENDENT second
source to cross-check gx10-2's index.txt before moving 155 GiB.
Writes `size<TAB>name` rows only; prints no token and no secret."""
import sys
from huggingface_hub import HfApi
repo = sys.argv[1]
out  = sys.argv[2]
info = HfApi().model_info(repo, files_metadata=True)
rows, tot, nlfs = [], 0, 0
for s in info.siblings:
    size = s.size or 0
    lfs  = getattr(s, "lfs", None)
    oid  = None
    if lfs is not None:
        oid = getattr(lfs, "sha256", None) or (lfs.get("sha256") if isinstance(lfs, dict) else None) \
              or getattr(lfs, "oid", None) or (lfs.get("oid") if isinstance(lfs, dict) else None)
    if oid: nlfs += 1
    tot += size
    rows.append((s.rfilename, size, oid))
with open(out, "w") as fh:
    for f, size, _ in sorted(rows):
        fh.write(f"{size}\t{f}\n")
with open(out + ".sha", "w") as fh:
    for f, _, oid in sorted(rows):
        if oid: fh.write(f"{oid}  {f}\n")
sys.stderr.write(f"repo    : {repo}\nsha     : {info.sha}\ngated   : {getattr(info,'gated',None)}\n"
                 f"files   : {len(rows)}   lfs-with-sha256: {nlfs}\n"
                 f"total   : {tot} B = {tot/1024**3:.2f} GiB\nwrote   : {out}\n")
