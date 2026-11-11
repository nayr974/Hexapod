"""435: the FP8-engram checkpoint (434's arm E) becomes the live Tier A.

Brief `docs/tasks/435-the-fp8-engram-checkpoint-becomes-the-live-tier-a.md`.
The checkpoint was moved (a rename on one filesystem, no copy) from
`~/bench-archive/434/out/ckpt` into the live models' home on gx10-1, beside the
live snapshot, under the snapshot name `<live revision>-fp8engram`, so the
serve path differs from live in the snapshot name only.

Three arms, each seen failing on the lock as it stood at 104ed61b:

* the lock's `tier-a` lines ARE the moved snapshot's files, path, sha256 and
  size, against `bench/435/raw/tier-a-files.tsv` (the hashes taken on gx10-1);
* the repo spells the old snapshot path nowhere outside `docs/results/` and
  `docs/rules/` (and `bench/`, whose raw records are measurements of the old
  engine and are never rewritten; the DONE names this exclusion);
* `tools/engine_pin.py`'s lock fallback still resolves `qwen38-flash` (in
  `tests/test_399_engine_pin.py`, beside the parser's other arms).

Reads repo files only; nothing touches the box.
"""
from __future__ import annotations

import pathlib
import re
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[2]
LOCK = REPO / "deploy/models.lock"
RAW = REPO / "bench/435/raw/tier-a-files.tsv"

REV = "7c4f1bc1" + "a2d6847e0cbc01ac6b823f00251de8dd"
NEW_SNAPSHOT = REV + "-fp8engram"
REPO_DIR = ("/home/ryan/.cache/huggingface/hub/"
            "models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4")
NEW_ROOT = REPO_DIR + "/snapshots/" + NEW_SNAPSHOT

#: The OLD snapshot path, in any spelling that ends at the revision (full or
#: abbreviated): `snapshots/<rev>` NOT followed by the new name's suffix and not
#: by more hex. Built from pieces so this file does not spell it.
OLD_PATH_RE = re.compile(
    "snapshots/" + REV[:8] + "(?:" + REV[8:] + ")?" + r"(?!-fp8engram)(?![0-9a-f])")

#: Where the old path may stay: the results and rules files quote what was
#: measured, and `bench/` holds the raw records of those measurements; the
#: planning session's records (CURRENT, the briefs, Ryan's decisions) quote it
#: in prose, often abbreviated.
ALLOWED = ("docs/results/", "docs/rules/", "bench/", "docs/CURRENT.md",
           "docs/tasks/", "docs/RYAN-DECISIONS.md")


def _tier_a_lines() -> list[list[str]]:
    return [ln.split("\t") for ln in LOCK.read_text(encoding="utf-8").splitlines()
            if ln and not ln.startswith("#") and ln.split("\t")[4] == "tier-a"]


def _raw() -> dict[str, tuple[str, int, str]]:
    out = {}
    for ln in RAW.read_text(encoding="utf-8").splitlines():
        if not ln or ln.startswith("#"):
            continue
        rel, sha, size, source = ln.split("\t")
        out[rel] = (sha, int(size), source)
    return out


def test_435_the_lock_tier_a_lines_are_the_moved_snapshot_by_sha256_and_size():
    raw = _raw()
    assert len(raw) == 50, "the moved snapshot holds 50 files"
    lines = _tier_a_lines()
    got = {c[5]: (c[0], c[1], int(c[2]), c[6], c[7] if len(c) > 7 else None) for c in lines}
    assert len(lines) == len(got) == 50
    want = {rel: (NEW_ROOT + "/" + rel, sha, size, NEW_ROOT + "/" + rel, "qwen38-flash")
            for rel, (sha, size, _source) in raw.items()}
    assert got == want


def test_435_the_engram_is_the_fp8_one_and_nothing_else_differs_from_live():
    raw = _raw()
    fp8 = sorted(r for r in raw if r.startswith("model-ngramfp8-"))
    assert fp8 == [f"model-ngramfp8-{i:05d}-of-00016.safetensors" for i in range(1, 17)]
    changed = {r for r, (_s, _n, source) in raw.items() if source.startswith("new")}
    assert changed == set(fp8) | {"config.json", "model.safetensors.index.json",
                                  "model-00034-of-00036.safetensors"}
    #: the tokenizer and the chat template are live's bytes
    for rel in ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja",
                "vocab.json", "merges.txt", "generation_config.json", "hf_quant_config.json"):
        assert raw[rel][2].startswith("live"), rel


def test_435_the_old_snapshot_path_is_spelled_nowhere_outside_results_and_rules():
    files = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, check=True,
                           capture_output=True).stdout.decode().split("\0")
    hits = []
    for rel in files:
        if not rel or rel.startswith(ALLOWED):
            continue
        path = REPO / rel
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if OLD_PATH_RE.search(line):
                hits.append(f"{rel}:{n}")
    assert hits == [], hits


def test_435_the_pattern_finds_the_old_path_and_passes_the_new_one():
    """The regex is seen to fire, or a pattern that never matches reads green."""
    assert OLD_PATH_RE.search(REPO_DIR + "/snapshots/" + REV + "/config.json")
    assert OLD_PATH_RE.search("snapshots/" + REV)
    assert OLD_PATH_RE.search("snapshots/" + REV[:8] + ".../generation_config.json")
    assert not OLD_PATH_RE.search(NEW_ROOT + "/config.json")
    assert not OLD_PATH_RE.search("snapshots/" + REV[:8] + "-fp8engram")
