#!/usr/bin/env python3
"""Generate `deploy/models.lock` from `deploy/models.md`.

Task 07 Part C.2. One line per model file the three units in `deploy/` need,
with the path the unit resolves, the sha256 and the size, so a boot check can
say "the weights on this disk are the weights that were measured" without a
network.

Where the source of truth is
----------------------------
`deploy/models.md`'s prose table is not machine-parseable: its "Files +
sha256" cells are English sentences and it names *snapshots*, not files. So
this script reads the fenced ```json block under the heading
"Machine-readable manifest" in that same file. The block carries only human
decisions -- repo, revision, which directory each unit points at, and the
hashes an earlier task recorded. Everything else is derived from the disk.

To keep the two halves of models.md from drifting, the script also scans the
prose for 64-hex strings and fails if a recorded hash in the JSON block is
absent from the prose, or if the prose and the block disagree about a file.

Hashing
-------
`sha256sum` in one subprocess per file, one pass over the bytes. Files whose
hash the manifest records are *verified* against the recording and the run
fails on a mismatch. Files with no recorded hash are computed and reported as
NEW; `--write-back` then edits models.md's "not recorded (task NN)" cells for
Tier A and Tier B, citing task 07.

Standard library only. Run it with `uv run deploy/gen-models-lock.py` or
`python3 deploy/gen-models-lock.py`.

Usage
-----
    deploy/gen-models-lock.py                 # write deploy/models.lock
    deploy/gen-models-lock.py --write-back    # ... and fill models.md's cells
    deploy/gen-models-lock.py --dry-run       # print the lock, write nothing
    deploy/gen-models-lock.py --no-hash       # sizes and paths only (fast)

The hand-pinned tier-a lines (432)
----------------------------------
`deploy/models.lock`'s `PINNED_LABEL` lines are edited by hand (427's eighth
`container` column, a blob path the manifest does not know). A run keeps
them BYTE-IDENTICAL in place of the ones it would generate, and refuses in
one line, writing nothing, when a pinned line and its own entry for the same
file differ on path or sha256 (sha256 is compared only when hashing), or when
one side has a file the other does not.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MODELS_MD = REPO / "deploy" / "models.md"
LOCK = REPO / "deploy" / "models.lock"

SCHEMA = "hexapod-models-manifest/1"
LOCK_SCHEMA = "hexapod-models-lock/1"

HEX64 = re.compile(r"\b[0-9a-f]{64}\b")
#: Docker's own rule for a container name (427: the optional eighth column).
CONTAINER_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")
# The fenced json block that follows the manifest heading.
MANIFEST_BLOCK = re.compile(
    r"^##\s+Machine-readable manifest.*?^```json\s*$(?P<body>.*?)^```\s*$",
    re.MULTILINE | re.DOTALL,
)


class Fail(Exception):
    """A condition that must stop the run rather than produce a wrong lock."""


#: 432: the label whose existing lock lines are hand-pinned and preserved.
PINNED_LABEL = "tier-a"


# ----------------------------------------------------------------- parsing


def read_manifest(md_text: str) -> dict:
    """Pull the JSON manifest out of models.md.

    Tolerant about what surrounds it (heading wording after the first three
    words, blank lines, prose) and strict about the block itself: a manifest
    that does not parse is a stop, not a guess.
    """
    match = MANIFEST_BLOCK.search(md_text)
    if not match:
        raise Fail(
            f"no fenced ```json manifest under a '## Machine-readable manifest' "
            f"heading in {MODELS_MD}. That block is the source of truth; the "
            f"prose table is not machine-parseable. See the heading's own text."
        )
    try:
        manifest = json.loads(match.group("body"))
    except json.JSONDecodeError as exc:
        raise Fail(f"the manifest block in {MODELS_MD} is not valid JSON: {exc}") from exc
    if manifest.get("schema") != SCHEMA:
        raise Fail(f"manifest schema is {manifest.get('schema')!r}, expected {SCHEMA!r}")
    return manifest


def cross_check_prose(md_text: str, manifest: dict) -> list[str]:
    """Every hash the manifest calls 'recorded' must appear in the prose too.

    This is the guard against the JSON block and the table above it drifting.
    Returns the notes to print; raises on a real contradiction.
    """
    prose = MANIFEST_BLOCK.sub("", md_text)
    in_prose = set(HEX64.findall(prose))
    notes = []
    missing = []
    for entry in manifest.get("models", []) + manifest.get("files", []):
        for name, sha in (entry.get("recorded_sha256") or {}).items():
            if sha not in in_prose:
                missing.append(f"{entry['label']}/{name} = {sha}")
    if missing:
        raise Fail(
            "these hashes are marked 'recorded' in the manifest block but appear "
            "nowhere in models.md's prose, so one of the two is wrong:\n  "
            + "\n  ".join(missing)
        )
    notes.append(f"cross-check: {len(in_prose)} sha256-shaped strings in the prose, "
                 f"every recorded manifest hash found among them")
    return notes


# --------------------------------------------------------------- the disk


def snapshot_dir(hf_home: Path, repo: str, revision: str) -> Path:
    org, name = repo.split("/", 1)
    return hf_home / "hub" / f"models--{org}--{name}" / "snapshots" / revision


def files_in(root: Path) -> list[Path]:
    """Every regular file under root, symlinks followed, sorted."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        dirnames.sort()
        for fn in sorted(filenames):
            out.append(Path(dirpath) / fn)
    return sorted(out)


def sha256_of(path: Path) -> tuple[str, float]:
    """sha256 via `sha256sum`, one pass. Returns (hex, wall seconds)."""
    t0 = time.monotonic()
    proc = subprocess.run(
        ["sha256sum", "--binary", "--", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    wall = time.monotonic() - t0
    if proc.returncode != 0:
        raise Fail(f"sha256sum failed on {path}: {proc.stderr.strip()}")
    return proc.stdout.split()[0], wall


# ---------------------------------------------------------------- records


def collect(manifest: dict, do_hash: bool, verbose: bool) -> tuple[list[dict], list[str]]:
    hf_home = Path(manifest["hf_home"]).expanduser()
    records: list[dict] = []
    notes: list[str] = []
    total_bytes = 0
    total_wall = 0.0

    groups: list[tuple[dict, Path, list[Path]]] = []

    for model in manifest.get("models", []):
        root = snapshot_dir(hf_home, model["repo"], model["revision"])
        if not root.is_dir():
            raise Fail(
                f"{model['label']}: snapshot directory is missing: {root}\n"
                f"  {model['unit']} resolves this path from HF_HOME + the pinned revision."
            )
        groups.append((model, root, files_in(root)))

    for entry in manifest.get("files", []):
        base = REPO if entry.get("root_relative_to") == "repo" else Path("/")
        root = (base / entry["root"]).resolve()
        if not root.is_dir():
            raise Fail(f"{entry['label']}: directory is missing: {root}")
        include = entry.get("include")
        if include:
            paths = []
            for rel in include:
                p = root / rel
                if not p.is_file():
                    raise Fail(f"{entry['label']}: {p} is listed in the manifest but is not a file")
                paths.append(p)
            paths.sort()
        else:
            paths = files_in(root)
        groups.append((entry, root, paths))

    #: 427 (a): a manifest entry's optional `container`, beside its `label`, is
    #: the lock's eighth column -- the engine's name for the brain and
    #: tools/engine_pin.py. Entries sharing a label must agree.
    containers: dict[str, str | None] = {}
    for entry, _root, _paths in groups:
        c = entry.get("container")
        if c is not None and not CONTAINER_NAME.fullmatch(str(c)):
            raise Fail(f"{entry['label']}: container {c!r} is not a container name")
        if containers.setdefault(entry["label"], c) != c:
            raise Fail(f"{entry['label']}: manifest entries name different containers")

    for entry, root, paths in groups:
        recorded = entry.get("recorded_sha256") or {}
        for path in paths:
            rel = str(path.relative_to(root))
            size = path.stat().st_size
            blob = path.resolve()
            sha = "-"
            state = "skipped"
            if do_hash:
                sha, wall = sha256_of(path)
                total_bytes += size
                total_wall += wall
                want = recorded.get(rel)
                if want is None:
                    state = "new"
                elif want == sha:
                    state = "verified"
                else:
                    raise Fail(
                        f"sha256 MISMATCH for {path}\n"
                        f"  models.md recorded : {want}\n"
                        f"  the file on disk is: {sha}\n"
                        f"  Refusing to write a lock over a file that is not what was measured."
                    )
                rate = size / wall / 1e9 if wall > 0 else 0.0
                line = (f"  {state:9s} {size:>14,} B  {wall:7.2f} s  {rate:5.2f} GB/s  "
                        f"{entry['label']}/{rel}")
                if verbose or state == "new" or size > 1_000_000_000:
                    print(line, file=sys.stderr)
            records.append(
                {
                    "path": str(path),
                    "sha256": sha,
                    "size": size,
                    "required": bool(entry.get("required", True)),
                    "label": entry["label"],
                    "rel": rel,
                    "blob": str(blob),
                    "container": entry.get("container"),
                    "state": state,
                }
            )

    if do_hash and total_wall > 0:
        notes.append(
            f"hashed {len(records)} files, {total_bytes:,} B "
            f"({total_bytes / 2**30:.2f} GiB) in {total_wall:.2f} s wall "
            f"= {total_bytes / total_wall / 1e9:.2f} GB/s"
        )
    return records, notes


def read_pinned(lock_text: str, label: str = PINNED_LABEL) -> dict[str, str]:
    """The existing lock's `label` lines, raw, keyed by their `rel` column."""
    pinned: dict[str, str] = {}
    for line in lock_text.splitlines():
        cols = line.split("\t")
        if line.startswith("#") or len(cols) < 7 or cols[4] != label:
            continue
        pinned[cols[5]] = line
    return pinned


def keep_pinned(records: list[dict], pinned: dict[str, str],
                label: str = PINNED_LABEL) -> list[dict]:
    """Put each hand-pinned line in place of the record it pins (432).

    The generator's own `label` records are only the check: same file set,
    same path, and (when hashed) the same sha256, or a one-line `Fail`.
    """
    if not pinned:
        return records
    own = {r["rel"]: r for r in records if r["label"] == label}
    for rel in sorted(set(own) | set(pinned)):
        if rel not in pinned or rel not in own:
            side = "the manifest" if rel in own else "the hand-pinned lock"
            raise Fail(f"{label}/{rel}: only {side} has this file, so the two differ "
                       f"on path; refusing to replace the hand-pinned {label} lines")
        cols = pinned[rel].split("\t")
        if cols[0] != own[rel]["path"]:
            raise Fail(f"{label}/{rel}: the hand-pinned path {cols[0]} differs from "
                       f"the manifest's {own[rel]['path']}; refusing to replace it")
        if own[rel]["sha256"] != "-" and cols[1] != own[rel]["sha256"]:
            raise Fail(f"{label}/{rel}: the hand-pinned sha256 {cols[1]} differs from "
                       f"the file's {own[rel]['sha256']}; refusing to replace it")
    return [dict(r, pinned_line=pinned[r["rel"]]) if r["label"] == label else r
            for r in records]


def render_lock(records: list[dict], manifest: dict, notes: list[str]) -> str:
    now = datetime.datetime.now(datetime.UTC).replace(microsecond=0).isoformat()
    req = sum(1 for r in records if r["required"])
    out = [
        f"# {LOCK_SCHEMA}",
        "# Generated by deploy/gen-models-lock.py from deploy/models.md's",
        "# machine-readable manifest block. Do not edit by hand: regenerate; the",
        "# tier-a lines are the exception, hand-pinned and kept as they are (432).",
        f"# generated: {now}  host: {os.uname().nodename}",
        f"# files: {len(records)} ({req} required, {len(records) - req} optional)",
        "#",
        "# One line per model file the units in deploy/ need. Tab-separated:",
        "#   path      the path the unit resolves (HF cache snapshot path, or the",
        "#             bind-mounted config dir); a symlink into the HF blob store",
        "#   sha256    over the file's bytes, one sha256sum pass",
        "#   size      bytes",
        "#   req       'req' = a miss fails the boot check; 'opt' = a miss warns",
        "#   label     which model/unit group the file belongs to",
        "#   rel       the file's path within that group",
        "#   blob      the resolved real path (the HF blob), for reference",
        "#   container (optional, 427) the container that serves this label's files,",
        "#             from the manifest entry's `container`; the engine's name for",
        "#             the brain and tools/engine_pin.py when BRAIN_ENGINE_CONTAINER",
        "#             is not set",
        "#",
        "# The local Docker image faster-qwen3-tts-dgx-spark:local-u026 is NOT here:",
        "# it is not a file on a path. deploy/tts-qwen3-vc.service's own ExecStartPre",
        "# already refuses to start unless the tag resolves to the recorded image id.",
        "#",
    ]
    for note in notes:
        out.append(f"# {note}")
    out += [
        "#",
        "#path\tsha256\tsize\treq\tlabel\trel\tblob\t[container]",
    ]
    for r in records:
        if r.get("pinned_line"):
            out.append(r["pinned_line"])   # 432: byte-identical, never re-rendered
            continue
        out.append(
            "\t".join(
                [
                    r["path"],
                    r["sha256"],
                    str(r["size"]),
                    "req" if r["required"] else "opt",
                    r["label"],
                    r["rel"],
                    r["blob"],
                    *([r["container"]] if r.get("container") else []),
                ]
            )
        )
    return "\n".join(out) + "\n"


# ------------------------------------------------------------ write-back


def write_back(md_text: str, records: list[dict]) -> tuple[str, list[str]]:
    """Replace models.md's 'not recorded (task NN)' hash cells with real hashes.

    Only the two cells task 07 computed: Tier A (row 1) and Tier B (row 2),
    both in the "Files + sha256" column. Every other 'not recorded' cell in
    the file is about a licence and is untouched.
    """
    changed = []

    def weights(label: str) -> list[dict]:
        return [
            r
            for r in records
            if r["label"] == label and r["rel"].endswith(".safetensors")
        ]

    def cell(label: str) -> str:
        rows = weights(label)
        parts = [
            f"`{r['rel']}`, {r['size']:,} B — sha256 **`{r['sha256']}`**" for r in rows
        ]
        return (
            "; ".join(parts)
            + " — computed in **task 07** over the files the unit loads "
            "(`deploy/models.lock`, `bench/07/logs/partC.md`)"
        )

    for label, old in (
        ("tier-a", "**not recorded (task 01)** — no per-file sha256 was taken; the "
                   "snapshot is a multi-file NVFP4 tree (`model.safetensors.index.json` "
                   "+ shards + a separate `model_mtp.safetensors`, 0.849 GB)"),
        ("tier-b", "**not recorded (task 02)** — no per-file sha256 was taken; 2 BF16 "
                   "safetensors shards, no `quantization_config`"),
    ):
        if old in md_text:
            md_text = md_text.replace(old, cell(label), 1)
            changed.append(f"models.md: filled the {label} 'Files + sha256' cell")
        else:
            changed.append(f"models.md: the {label} cell is already filled (left alone)")

    return md_text, changed


# ------------------------------------------------------------------ main


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="print the lock, write nothing")
    ap.add_argument("--no-hash", action="store_true", help="paths and sizes only")
    ap.add_argument("--write-back", action="store_true",
                    help="also fill models.md's 'not recorded' hash cells")
    ap.add_argument("-v", "--verbose", action="store_true", help="a line per file hashed")
    args = ap.parse_args()

    try:
        md_text = MODELS_MD.read_text()
        manifest = read_manifest(md_text)
        notes = cross_check_prose(md_text, manifest)
        for note in notes:
            print(f"note: {note}", file=sys.stderr)
        records, more = collect(manifest, do_hash=not args.no_hash, verbose=args.verbose)
        if LOCK.is_file():
            records = keep_pinned(records, read_pinned(LOCK.read_text()))
        notes += more
        text = render_lock(records, manifest, notes)
    except Fail as exc:
        print(f"gen-models-lock: {exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        sys.stdout.write(text)
        return 0

    LOCK.write_text(text)
    print(f"wrote {LOCK} ({len(records)} files)", file=sys.stderr)
    for note in notes:
        print(f"  {note}", file=sys.stderr)

    if args.write_back:
        if args.no_hash:
            print("gen-models-lock: --write-back needs real hashes; drop --no-hash",
                  file=sys.stderr)
            return 1
        new_md, changed = write_back(md_text, records)
        if new_md != md_text:
            MODELS_MD.write_text(new_md)
        for line in changed:
            print(f"  {line}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
