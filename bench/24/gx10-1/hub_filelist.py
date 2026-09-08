#!/usr/bin/env python3
"""Task 24 B.2: the Hub's own file list + sizes + lfs sha256 for a repo, before any download."""
import sys, json
from huggingface_hub import HfApi
repo = sys.argv[1]
api = HfApi()
info = api.model_info(repo, files_metadata=True)
print(f"repo     : {repo}")
print(f"sha      : {info.sha}")
print(f"lastMod  : {info.last_modified}")
print(f"private  : {info.private}   gated: {getattr(info,'gated',None)}")
tot = 0; n = 0; nlfs = 0
rows = []
for s in info.siblings:
    size = s.size
    lfs = getattr(s, "lfs", None)
    oid = None
    if lfs is not None:
        oid = getattr(lfs, "sha256", None) or (lfs.get("sha256") if isinstance(lfs, dict) else None)
        if oid is None:
            oid = getattr(lfs, "oid", None) or (lfs.get("oid") if isinstance(lfs, dict) else None)
    if oid: nlfs += 1
    tot += size or 0; n += 1
    rows.append((s.rfilename, size, oid))
for f, size, oid in sorted(rows):
    print(f"  {size if size is not None else '?':>14}  {'lfs:'+oid[:16] if oid else 'plain           '}  {f}")
print(f"files    : {n}   lfs-with-sha256: {nlfs}")
print(f"total    : {tot} B = {tot/1024**3:.2f} GiB = {tot/1e9:.2f} GB")
