"""BRIEF close tag: bench/prefix's script, run on this tree (outputs under bench/closetag/;
`prev_filter_*`: 636430a54's filter, PYTHONPATH's first entry the `brain/src` of
`git archive 636430a54 brain/src`; `new_filter_*`: this tree's).

BRIEF prefix: 515's rule, "the hold never makes first audio later".

For every since-670 text (`texts_since_670.json`, plus 398's two), fed at chunk
size 1 with the engine's arguments (`--listener Ryan`, his turn as `asked`):
the 1-based offset of the character on whose delta the first voiced text
leaves (None: nothing voiced). `--out` writes the offsets; `--against` compares
with another filter's file, row by row.

    PYTHONPATH=<filter's brain/src>:mind/src:body/src:perception/src \
        uv run python bench/prefix/first_audio.py texts.json --out offsets.json
    uv run python bench/prefix/first_audio.py texts.json --out new.json --against old.json
"""

from __future__ import annotations

import argparse
import json

EXTRA = [{"id": "398-greeting", "text": "Hey Ryan, good to see you back at the desk."},
         {"id": "398-read-back", "text": "Ryan's back at the desk and I'm not meant to greet him."}]


def first(text: str, asked: str | None) -> int | None:
    from brain.turn.think_filter import ThinkFilter

    f = ThinkFilter(listener="Ryan", asked=asked) if asked else ThinkFilter(listener="Ryan")
    for i, ch in enumerate(text):
        if "".join(f.feed_pieces(ch)):
            return i + 1
    return len(text) + 1 if f.flush() else None  # +1: released at the reply's end


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("texts")
    ap.add_argument("--out", required=True)
    ap.add_argument("--against")
    a = ap.parse_args()
    rows = json.load(open(a.texts)) + EXTRA
    got = {str(r["id"]): first(r["text"], r.get("asked")) for r in rows}
    json.dump(got, open(a.out, "w"), indent=0)
    if a.against:
        old = json.load(open(a.against))
        later = [k for k in got if (got[k] or 10**9) > (old[k] or 10**9)]
        earlier = [k for k in got if (got[k] or 10**9) < (old[k] or 10**9)]
        same = len(got) - len(later) - len(earlier)
        print(f"texts: {len(got)}; first voiced character at chunk size 1: "
              f"same {same}, earlier {len(earlier)}, LATER {len(later)}")
        for k in later + earlier:
            print(f"  turns.id={k}: was {old[k]}, now {got[k]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
