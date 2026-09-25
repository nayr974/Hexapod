#!/usr/bin/env python3
"""Task 109 Part B: the prompt trees, BUILT and asserted.

Round three's `style_bench_r3.build_trees()` REFUSES to run today, and it is
right to:

    prompts/AGENTS.md is 8b4f35d0, block-D.json was written against 4cb7b7eb.
    HEAD moved; re-derive the substitutions before running.

HEAD moved because **task 94's arm D landed into the live prompt** at
`53df4ca0`, so `prompts/AGENTS.md` at HEAD is now round three's candidate arm
D **byte for byte** (sha256 `8b4f35d0bb575a0f...`, asserted below).  Round
three's control and its winning candidate are the same file today.  The
substitutions in `block-D.json` therefore match ZERO times, not once, and
patching around that would have built an arm nobody could name.

So: the substitutions are RE-DERIVED against today's HEAD and recorded in
`block-109.json`, and this builder asserts

  * HEAD's sha256 is the one the substitutions were written against, and
  * HEAD's sha256 is round three's `D_sha256` -- the second assertion is the
    one that says WHY head moved, so a future reader is not left guessing, and
  * each recorded `old` string occurs exactly once, and
  * the rebuilt tree comes out at the sha256 sealed in `block-109.json`.

`prompts/` is never written.  The trees are written under `/dev/shm`, as round
three did (CLAUDE.md: nothing a bench builds goes on the engine's NVMe).

Run with no arguments: contacts nothing, no engine, no store, no network.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import sys

REPO = pathlib.Path("/home/ryan/Repos/Hexapod")
HERE = pathlib.Path(__file__).resolve().parent
SPEC = HERE / "block-109.json"
TREEROOT = pathlib.Path("/dev/shm/t109-prompts")


def build_trees(*, write: bool = True) -> dict:
    spec = json.loads(SPEC.read_text())
    head = (REPO / "prompts" / "AGENTS.md").read_text()
    got = hashlib.sha256(head.encode()).hexdigest()
    if got != spec["head_sha256"]:
        raise SystemExit(
            f"prompts/AGENTS.md is {got[:16]}, block-109.json was written against "
            f"{spec['head_sha256'][:16]}.  HEAD moved under the bench; re-derive the "
            f"substitutions and re-seal, do not patch around it.")
    if got != spec["r3_D_sha256"]:
        raise SystemExit(
            f"prompts/AGENTS.md is {got[:16]}; it is no longer round three's arm D "
            f"({spec['r3_D_sha256'][:16]}).  The control arm is no longer the tree "
            f"round three measured, so results 94's numbers stop being the baseline "
            f"for this run.  Say so in the prereg before continuing.")
    t = head
    for sub in spec["subs"]:
        n = t.count(sub["old"])
        if n != 1:
            raise SystemExit(
                f"a recorded substitution matches {n} times, not once: {sub['why']}")
        t = t.replace(sub["old"], sub["new"])
    tsha = hashlib.sha256(t.encode()).hexdigest()
    if tsha != spec["T_sha256"]:
        raise SystemExit(
            f"rebuilt tree T is {tsha[:16]}, the sealed arm is {spec['T_sha256'][:16]}; "
            f"the builder does not reproduce the arm that was pre-registered, so "
            f"nothing measured against it would be comparable.")
    if write:
        dst = TREEROOT / "T"
        if dst.exists():
            shutil.rmtree(dst)
        dst.mkdir(parents=True)
        for f in sorted((REPO / "prompts").glob("*.md")):
            (dst / f.name).write_text(t if f.name == "AGENTS.md" else f.read_text())
    return {"head_sha256": got, "T_sha256": tsha,
            "head_is_r3_arm_D": got == spec["r3_D_sha256"],
            "root_T": str(TREEROOT / "T"),
            "root_A": str(REPO / "prompts"),
            "subs": [s["why"] for s in spec["subs"]],
            "chars": {"A": len(head), "T": len(t)}}


if __name__ == "__main__":
    write = "--no-write" not in sys.argv
    info = build_trees(write=write)
    print(json.dumps(info, indent=2))
