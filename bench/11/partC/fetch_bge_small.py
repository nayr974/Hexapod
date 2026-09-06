#!/usr/bin/env python3
"""Task 11 Part C: fetch BAAI/bge-small-en-v1.5 into the HF cache, pinned.

No huggingface_hub, no torch, no sentence-transformers: stdlib urllib into the
same `~/.cache/huggingface/hub/models--<org>--<name>/` layout every other model
on this box uses (deploy/models.md, "resolved from HF_HOME + --revision"), so a
later `deploy/gen-models-lock.py` run sees it like any other snapshot.

Blob naming follows Hugging Face's: an LFS file is stored under its sha256 oid,
a plain file under its git blob sha1. The snapshot tree is symlinks into blobs.

    uv run python bench/11/partC/fetch_bge_small.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

REPO = "BAAI/bge-small-en-v1.5"
REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"  # 2024-02-22, the repo head
FILES = (
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "1_Pooling/config.json",
    "onnx/model.onnx",
)

HF_HOME = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface"))
ROOT = HF_HOME / "hub" / ("models--" + REPO.replace("/", "--"))


def git_sha1(data: bytes) -> str:
    h = hashlib.sha1()
    h.update(b"blob %d\0" % len(data))
    h.update(data)
    return h.hexdigest()


def fetch(path: str) -> bytes:
    url = f"https://huggingface.co/{REPO}/resolve/{REVISION}/{path}"
    with urllib.request.urlopen(url, timeout=300) as resp:  # noqa: S310
        return resp.read()


def main() -> int:
    blobs = ROOT / "blobs"
    snap = ROOT / "snapshots" / REVISION
    refs = ROOT / "refs"
    for d in (blobs, snap, refs):
        d.mkdir(parents=True, exist_ok=True)
    (refs / "main").write_text(REVISION)

    record = []
    for rel in FILES:
        target = snap / rel
        if target.exists():
            data = target.read_bytes()
            print(f"have  {rel:24s} {len(data):>10,} B")
        else:
            data = fetch(rel)
            print(f"got   {rel:24s} {len(data):>10,} B")
        sha256 = hashlib.sha256(data).hexdigest()
        # LFS files are the big ones; HF names their blob by the sha256 oid.
        name = sha256 if len(data) > 10_000_000 else git_sha1(data)
        blob = blobs / name
        if not blob.exists():
            blob.write_bytes(data)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.symlink_to(os.path.relpath(blob, target.parent))
        record.append({"path": rel, "sha256": sha256, "size": len(data), "blob": name})

    out = {"repo": REPO, "revision": REVISION, "snapshot": str(snap), "files": record}
    print()
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
