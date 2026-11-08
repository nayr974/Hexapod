#!/usr/bin/env python3
"""The tokenizer repos `test_align_head_candidate.py` is ABOUT, declared.

**WHY THIS EXISTS.** `tests/rules/test_align_head_candidate.py:26` was

    TOKENIZERS = sorted(glob.glob(
        "/home/ryan/.cache/huggingface/hub/models--*Qwen*/snapshots/*/tokenizer.json"))

parametrized, so the gate's CASE COUNT was however many Qwen repos shipping a
`tokenizer.json` happened to be on the box: 4 on gx10-2 against 1 on gx10-1 at
the same commit on 2026-10-13, which was the whole of a 3-test difference
between the two boxes' collected totals that cost two sessions nine dead
hypotheses. It differs by BOX ROLE (gx10-2 holds the Tier B family) and it MOVES
under any operational act (gx10-1's 372.8 GiB cache sweep under RYAN-DECISIONS
57 removed exactly 2 cases). The sharp half is that the coverage changed and
left no record, because what determined it was not under version control
(CLAUDE.md, 2026-10-13).

**THE GLOB STAYS AS DISCOVERY; THE DECLARATION IS WHAT THE TEST IS ABOUT.** A
declared repo with no snapshot on this box is a SKIP THAT NAMES IT, so the
collected count is the same on every box and the difference moves into skip
lines a reader of the other box's receipt can reconcile. An UNDECLARED repo the
glob finds is reported and passes: a new checkpoint arriving on one box must not
red the other, and silently adding it would put the coverage back under the
filesystem's control.

**WHY THE COLLECTED COUNT RATHER THAN THE CASE COUNT.** Brief 160 B.1 asked for
`declared - skipped-by-name` as the case count, which would have kept the two
boxes' totals different (4 against 1) and merely explained the difference. A
`pytest.skip()` INSIDE the test collects first, so both boxes collect
`len(DECLARED)` and the difference lands entirely in named skip lines: the
3-test delta that cost nine hypotheses becomes 0, and the reconciliation is
readable without arithmetic. Same information, one fewer subtraction.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

#: `~` rather than a spelling: `check_live.py:25` hardcoded one box's
#: `/home/ryan/repos/...` and had therefore never run on the other, dying at a
#: FileNotFoundError before a fixture was built (CLAUDE.md, 2026-10-03).
HUB = pathlib.Path.home() / ".cache" / "huggingface" / "hub"

#: WHAT THE ASSERTION IS ABOUT: `ALIGN_HEAD`'s token length under the
#: tokenizers that will actually tokenize it. The header sits inside every
#: filler run, so its length is what the filler makes up for -- a question for
#: the engines that serve the brain's prompts, not for every Qwen checkpoint
#: that happens to be cached.
#:
#: Each entry is the canonical repo id and the reason it is in the set. The
#: reasons are gx10-2's engineering choice (160 B.1) and are written here
#: because a declared set whose members carry no reason is a list nobody can
#: maintain: the next person to add or drop one needs to know what the column
#: means.
DECLARED: dict[str, str] = {
    "local-inference-lab/Qwen3.8-Flash-Next-NVFP4":
        "TIER A, the engine that tokenizes every prompt ALIGN_HEAD sits in "
        "(served as qwen3.8-flash-next on gx10-1). The primary case.",
    "unsloth/Qwen3.6-35B-A3B-NVFP4":
        "TIER B as served since 2026-09-25 (the 35B-A3B container unit on "
        "gx10-2); the inner voice's and the appraiser's prompts carry the "
        "same header.",
    "Qwen/Qwen3.5-4B":
        "TIER B's documented WAY BACK (task 102; needs `systemctl --user "
        "link` first). A way back whose tokenizer is unmeasured is a way "
        "back nobody has priced.",
    "nvidia/Qwen3.8-Flash-Next-FP4-Local":
        "TIER A's SUCCESSOR, the QAD NVFP4 checkpoint brief 194 swaps to "
        "(revision b9ce18a6, downloaded to gx10-1 2026-10-15T22:52Z by 194 "
        "stage 1). Declared BEFORE it serves, so the day it becomes Tier A "
        "the gate already covers it rather than the coverage arriving with "
        "the engine. gx10-1 measured its tokenizer byte-identical to the "
        "live checkpoint's, so this case adds a NAME and no new assertion; "
        "that identity is gx10-1's reading of gx10-1's disk and is not "
        "re-derivable here, where the repo is absent and skips by name.",
    "nvidia/Gemma-4-26B-A4B-NVFP4":
        "TIER A's 395 SUCCESSOR (revision a19cfe00), declared before it "
        "serves for the reason the FP4-Local line gives. On gx10-1 its "
        "snapshot is under ~/bench-archive/395/hf, not this hub, so it skips "
        "by name there; gx10-2's hub holds it. Under this tokenizer BOTH "
        "headers count 34 (not 33), which is the per-repo table in "
        "test_align_head_candidate.py, and its 32-token block makes every "
        "alignment skip structural (align.py, 395).",
    "unsloth/Qwen3.8-27B-NVFP4":
        "the task 99 stand-in, the engine a load-shape bench uses on gx10-2. "
        "Declared because it is the one a future stand-in arm would reach "
        "for, and a skip naming it on gx10-1 is the honest state there.",
}


def hub_dir(repo: str) -> str:
    """`org/name` to the hub's own directory spelling."""
    return "models--" + repo.replace("/", "--")


def resolve(repo: str, hub: pathlib.Path = HUB) -> pathlib.Path | None:
    """The newest `tokenizer.json` for this repo on this box, or None.

    The glob is the DISCOVERY mechanism: a snapshot directory is a content
    hash, so it cannot be declared, only found. `sorted()[-1]` rather than
    `[0]` so a repo with two snapshots answers deterministically and with the
    later hash rather than the alphabetically first.
    """
    found = sorted(hub.glob(f"{hub_dir(repo)}/snapshots/*/tokenizer.json"))
    return found[-1] if found else None


def undeclared(hub: pathlib.Path = HUB) -> list[str]:
    """Qwen repos on this box that ship a tokenizer and are NOT declared.

    Reported, never added: this is the hint that keeps the declaration honest
    without putting the gate's coverage back under the filesystem's control.
    """
    declared_dirs = {hub_dir(r) for r in DECLARED}
    out = []
    for path in sorted(hub.glob("models--*Qwen*/snapshots/*/tokenizer.json")):
        #: `models--org--name/snapshots/<hash>/tokenizer.json`: three parents up.
        name = path.parents[2].name
        if name not in declared_dirs:
            out.append(name)
    return sorted(set(out))


def population(hub: pathlib.Path = HUB) -> str:
    """The one line the receipt gets, through `pytest_terminal_summary`.

    **IT HAS TO BE THIS HOOK.** Driven on 2026-10-13: `pytest_report_header`
    prints NOTHING under `-q`, which is the mode `pyproject.toml`'s addopts
    pins and every receipt runs in, and the by-name skip reasons do not print
    either without `-rs` (`grep -c '^SKIPPED' test.log` is 0 on every receipt
    this box has taken). `pytest_terminal_summary` writes its line under `-q`,
    so it is the only channel that reaches the record -- which is the whole
    point: a population that prints only under a flag nobody passes is a
    population nobody reads.
    """
    missing = [r for r in DECLARED if resolve(r, hub) is None]
    extra = undeclared(hub)
    line = (f"tokenizers: {len(DECLARED)} declared, "
            f"{len(DECLARED) - len(missing)} resolved, {len(missing)} skipped "
            f"by name on this box")
    if missing:
        line += " (" + ", ".join(sorted(missing)) + ")"
    if extra:
        line += f"; {len(extra)} undeclared present: " + ", ".join(extra)
    return line


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hub", default=str(HUB))
    args = parser.parse_args(argv)
    hub = pathlib.Path(args.hub)
    print(population(hub))
    for repo, reason in DECLARED.items():
        path = resolve(repo, hub)
        where = str(path) if path else "NOT ON THIS BOX (skipped by name)"
        print(f"  {repo}: {where}")
        print(f"      {reason}")
    if not hub.is_dir():
        print(f"declared-tokenizers: no hub at {hub}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
