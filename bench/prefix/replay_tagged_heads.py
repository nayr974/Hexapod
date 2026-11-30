"""BRIEF tag: every voiced assistant row since 2026-09-01 that opens with a tag
and a head starter (`fetch_tagged_heads.py.txt`, gx10-1 read-only), through
this tree's filter at chunk sizes 1, 3, 7 and whole, `--listener Ryan`, his turn
before each row as `asked`. Prints each row whose output is not the same at
all four sizes (the hole: it read differently split at its "[") or differs
from the stored text, for the hand verdict.

    uv run python bench/tag/replay_tagged_heads.py tagged.json
"""

from __future__ import annotations

import json
import sys


def voiced(text: str, size: int, asked: str | None) -> str:
    from brain.turn.think_filter import ThinkFilter

    f = ThinkFilter(listener="Ryan", asked=asked)
    out: list[str] = []
    for i in range(0, len(text), size):
        out += f.feed_pieces(text[i:i + size])
    return "".join(out + f.flush_pieces())


def main() -> int:
    rows = [r for r in json.load(open(sys.argv[1]))
            if r["outcome"] in ("spoken", "cancelled", "cut")]
    split, same = [], 0
    for r in rows:
        t = r["text"]
        got = {s: voiced(t, s or max(1, len(t)), r["asked"]) for s in (1, 3, 7, None)}
        if len(set(got.values())) > 1:
            split.append((r, got))
        elif got[None] == t:
            same += 1
    print(f"voiced rows opening with a tag and a head starter: {len(rows)}; "
          f"byte-identical at all four sizes: {same}; "
          f"read differently by chunk size: {len(split)}")
    for r, got in split:
        print(f"\n--- {r['ts']} turns.id={r['id']} ({r['outcome']}) asked={r['asked']!r}")
        print(f"  stored: {r['text']!r}")
        for s, v in got.items():
            print(f"  size {s or 'whole'}: {v!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
