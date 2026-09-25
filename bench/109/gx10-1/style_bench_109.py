#!/usr/bin/env python3
"""TASK 109 PART B: the two arms, on ROUND THREE'S MACHINERY.

This file does not rebuild the harness.  It IMPORTS `style_bench_r3.py` and
replaces exactly five things:

  1. `build_trees`   -> `build_trees_109.build_trees` (round three's refuses,
                        correctly, because task 94's arm D landed into
                        `prompts/` and HEAD moved -- see that module).
  2. `ARMS`          -> A1..A4 (control), T (tag-first tree), S (the sampler).
  3. the slot lists  -> six slots on main, three on the sub-benches.
  4. `TREEROOT`      -> /dev/shm/t109-prompts.
  5. the scratchpad  -> a task-109 directory, so nothing overwrites round
                        three's rows.

Round three's exemplar PRE-FLIGHT still runs and still passes, and it is
recorded here as NON-DISCRIMINATING for this task rather than quoted as
evidence: `exemplar_guard` scores an EXEMPLAR BLOCK against the prompts and
the archive, and NEITHER arm here carries exemplars, so it is a check that
cannot fail on these arms.  It is left in place because removing a passing
guard from a harness is a change to the harness; it is not cited as a receipt.

Everything that keeps the run off Ryan's voice is round three's, unchanged and
not re-implemented: the four-clause quiet gate read in ONE call at the top of
every unit, the he-spoke detection by max `turns.id` with the UNIT dropped and
re-run, the engine's own `(queue, prefill, inference)` `_count` deltas on every
row with `kept` only at exactly 1, the rotation that balances slot position by
construction, and `--plan` / `--dry-run` which contact nothing.

  ARM A1 A2 A3 A4  `prompts/` at HEAD, no sampler.  FOUR INDEPENDENT DRAWS of
                   the live body.  Their six pairwise contrasts are the null
                   band B; a candidate that does not beat B has not moved
                   anything (round three s4.5 clause ii).
  ARM T            the tag-first cue protocol: `/dev/shm/t109-prompts/T`, no
                   sampler.  Two substitutions against HEAD, sealed in
                   `block-109.json`.
  ARM S            `prompts/` at HEAD -- the LIVE tree, byte for byte -- plus
                   the model card's NON-THINKING sampling on the wire.  It is
                   the same intervention task 94 Part A's `turn/sampling.py`
                   would make live, sent per request instead of by a knob.

T and S are never combined.  If both clear, they land in two separate gated
restarts with their own live windows, because a combined landing cannot say
which half moved his traffic.

DO NOT RUN THIS FILE WITH `--serve-line` UNTIL THE PREREG IS SEALED AND THE
BENCH WINDOW IS OPEN.  `--plan` is the mode it was authored under.
"""
from __future__ import annotations

import pathlib
import sys

REPO = "/home/ryan/Repos/Hexapod"
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, REPO + "/bench/94/gx10-1")
sys.path.insert(0, str(HERE))

import build_trees_109 as BT  # noqa: E402
import style_bench_r3 as SB  # noqa: E402

#: The model card's NON-THINKING recommendation, READ from the card, not
#: guessed.  Source and the reading are recorded in `prereg-b.md` section 6:
#: the SERVED checkpoint's card carries no sampling section at all, so these
#: come from the BASE model card the served card names in its own frontmatter
#: (`base_model: Qwen/Qwen3.8-Flash-Next`).  Identical to
#: `brain/src/brain/turn/sampling.py:CARD_NON_THINKING` and to round one's
#: arm B, whose rows are the only bench evidence about this arm and which
#: point the OTHER way (prereg s6.3).
CARD_NON_THINKING = {"temperature": 0.7, "top_p": 0.80, "top_k": 20,
                     "min_p": 0.0, "presence_penalty": 1.5}


def _build_trees() -> dict:
    info = BT.build_trees(write=True)
    return {"shas": {"T": info["T_sha256"]},
            "head_sha256": info["head_sha256"],
            "note": ("HEAD is round three's arm D byte for byte (task 94 landed "
                     "it at 53df4ca0); T is HEAD plus the two substitutions "
                     "sealed in block-109.json")}


def _root_of(arm: str) -> str:
    r = SB.ARMS[arm][1]
    return REPO + "/prompts" if r == "HEAD" else str(BT.TREEROOT / r)


def install() -> None:
    SB.TREEROOT = BT.TREEROOT
    SB.SCR = pathlib.Path(str(SB.SCR).replace("t94r3", "t109b"))
    SB.SCR.mkdir(parents=True, exist_ok=True)
    SB.build_trees = _build_trees
    SB.root_of = _root_of
    SB.ARMS = {
        "A1": ("A1 control draw 1 (today's live body)", "HEAD", {}),
        "A2": ("A2 control draw 2 (identical request)", "HEAD", {}),
        "A3": ("A3 control draw 3 (identical request)", "HEAD", {}),
        "A4": ("A4 control draw 4 (identical request)", "HEAD", {}),
        "T":  ("T  tag-first cue protocol (2 subs on HEAD)", "T", {}),
        "S":  ("S  live tree + the card's NON-THINKING sampler",
               "HEAD", dict(CARD_NON_THINKING)),
    }
    SB.MAIN_SLOTS = ["A1", "A2", "A3", "A4", "T", "S"]
    SB.TOOL_SLOTS = ["A1", "T", "S"]
    SB.P11_SLOTS = ["A1", "T", "S"]
    # P11 is the ONLY prompt on which the fault's own instrument has ever
    # fired on this bench (3 of 3 archived LATE rows, r1/B, r3/A1, r3/X2), so
    # its seeds stay at 24 even though the line is descriptive-only.
    SB.P11_SEEDS = [510000 + 1000 * j for j in range(24)]
    SB.TOOL_SEEDS = [610000 + 1000 * j for j in range(6)]


if __name__ == "__main__":
    install()
    sys.exit(SB.main())
