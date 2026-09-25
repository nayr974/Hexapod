#!/usr/bin/env python3
"""TASK 104 addendum: the receipt that the aligner's log-line patch changed
NOTHING the aligner decides.

The patch on `brain/src/brain/context/align.py` and
`brain/src/brain/context/assembly.py` is OBSERVABILITY ONLY: it adds the
block, the skipped-boundary count and the remaining slack to two log lines
and a loud WARNING when a base landed inside the `ALIGN_HEAD` window.  The
claim "no alignment decision moved" is not assertable; it is measured, by
running the same inputs through the aligner before and after and comparing
the DECISION VECTOR byte for byte:

    tokens_before, tokens_after, filler_words, calls, sha256(text)

`note` and the two new fields are recorded SEPARATELY, in `observability`,
because they are the thing that is meant to change.

Usage:
    uv run python bench/104/gx10-1/align-observability-receipt.py OUT.json
    python -c "..."   # then diff the two files' ["decisions"] keys

The inputs cover, deliberately:

* the LIVE prompt tree through `ContextAssembler.align`, at the tests' 8-token
  block and at the box's 1,600, for nine tool-set sizes -- the same sweep
  `align-sweep.py` froze, so the real bootstrap text is exercised and not only
  a synthetic;
* every residue around a boundary at block 8 (bases 7,700-7,780), which walks
  the `ALIGN_HEAD` window and the exact multiple through every position;
* the same around 14,400 and 16,000 at block 1,600, which is the box's own
  grid and the live bootstrap's own neighbourhood;
* `minimum=` on and off, because the history region's seal passes a floor and
  the floor is the one input that can raise the seal for a reason that is NOT
  the header (`history.py:1810`).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

from brain.context import ContextAssembler
from brain.context.align import ALIGN_HEAD, PrefixAligner

REPO = pathlib.Path(__file__).resolve().parents[2].parent
PROMPTS = REPO / "prompts"

#: The same stub the tests count with: one token per whitespace word.
def stub(text: str) -> int:
    return len(text.split())


HEAD = stub(ALIGN_HEAD)


def row(label: str, aligned) -> dict:
    return {
        "label": label,
        "decision": {
            "tokens_before": aligned.tokens_before,
            "tokens_after": aligned.tokens_after,
            "filler_words": aligned.filler_words,
            "calls": aligned.calls,
            "text_sha256": hashlib.sha256(aligned.text.encode()).hexdigest(),
            "text_len": len(aligned.text),
        },
        "observability": {
            "note": aligned.note,
            # absent before the patch, present after it -- which is the point
            "block": getattr(aligned, "block", None),
            "skipped": getattr(aligned, "skipped", None),
            "slack": getattr(aligned, "slack", None),
        },
    }


def synthetic(rows: list[dict]) -> None:
    for block, bases in ((8, range(7700, 7781)),
                         (1600, list(range(14360, 14411)) + list(range(15985, 16011)))):
        for base in bases:
            text = " ".join(["word"] * base)
            for minimum in (0, base + 1, base + 2 * block):
                aligner = PrefixAligner(stub, block=block)
                aligned = aligner.align(text, minimum=minimum)
                rows.append(row(f"synthetic block={block} base={base} min={minimum}", aligned))


def live_tree(rows: list[dict]) -> None:
    for block in (8, 1600):
        for extra in range(0, 9):
            asm = ContextAssembler(PROMPTS, block=block, count_tokens=stub)
            aligned = asm.align(lambda t, _e=extra: stub(t) + _e)
            rows.append(row(f"prompts/ block={block} tools={extra}", aligned))


def main() -> int:
    out = pathlib.Path(sys.argv[1])
    rows: list[dict] = []
    live_tree(rows)
    synthetic(rows)
    body = {
        "align_head_stub_tokens": HEAD,
        "prompts_root": str(PROMPTS),
        "rows": rows,
    }
    out.write_text(json.dumps(body, indent=1, sort_keys=True) + "\n")
    decisions = json.dumps([r["decision"] for r in rows], sort_keys=True)
    print(f"{len(rows)} rows -> {out}")
    print(f"decision vector sha256 {hashlib.sha256(decisions.encode()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
