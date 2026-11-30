"""BRIEF suspect (b): the voiced/cut rows `machinery_heads.py.txt` found on
gx10-1 (`machinery_context.json`, read-only, with his turn before each),
through this tree's filter with `--listener Ryan`, whole. Outside since-670:
they show where (b)'s line falls on older rows.

    UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \\
        PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
        uv run python bench/suspect/replay_machinery_rows.py bench/suspect/machinery_context.json
"""

from __future__ import annotations

import json
import sys


def main() -> int:
    from brain.turn.think_filter import ThinkFilter

    for r in json.load(open(sys.argv[1])):
        #: BRIEF suspect's exemption: his turn before the row, on a voice/web turn.
        prev = r["his_before"] or {}
        f = ThinkFilter(listener="Ryan", asked=prev.get("text")
                        if prev.get("source") in ("voice", "web") else None)
        v = "".join(f.feed_pieces(r["text"]) + f.flush_pieces())
        he = (r["his_before"] or {}).get("text", "")
        mark = "UNCHANGED" if v == r["text"] else ("NOTHING" if not v.strip() else "PART")
        print(f"\n--- turns.id={r['id']} {r['ts']} ({r['outcome']}) {mark} forms={f.forms}")
        print(f"  he:     {he!r}")
        print(f"  stored: {r['text']!r}")
        if v != r["text"]:
            print(f"  voiced: {v!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
