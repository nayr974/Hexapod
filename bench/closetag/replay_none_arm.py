"""BRIEF close tag: bench/prefix's script, run on this tree (outputs under bench/closetag/;
`prev_filter_*`: 636430a54's filter, PYTHONPATH's first entry the `brain/src` of
`git archive 636430a54 brain/src`; `new_filter_*`: this tree's).

BRIEF prefix: bench/tag's script (outputs under bench/prefix/), at chunk sizes 1, 3, 7 and whole.

`tag_filter_*`: 4d364acd5's filter, `base_filter_*`: 5d30c869b's (PYTHONPATH's first entry the
`brain/src` of `git archive <hash> brain/src`); `new_filter_*`: this tree's.

BRIEF tag: bench/suspect's script.

`base_filter_*.txt` / `since_670_base_filter.txt`: 5d30c869b's filter (PYTHONPATH's first entry the
`brain/src` of `git archive 5d30c869b brain/src`); `new_filter_*`: this tree's. Both `--listener Ryan`.

BRIEF suspect: a copy of bench/sixteen's script.

BRIEF sixteen: brief 701's none-arm replies through the thinking filter.

701 (`docs/results/701-silent-opening.md` on review/701, item 1): of 23
planning-shaped raw replies in the NONE arm, the filter's rule caught 7
(turns 15 38 46 88 108 145 244); the other 16 were missed. This replays
every request of every none-arm reply (the raw text 701 kept in
`bench/701/replies.jsonl`) through `think_filter.ThinkFilter`, a fresh filter
per request as 701's scorer did, at chunk sizes 1, 7 and whole, and prints
what would be VOICED.

    git show origin/review/701:bench/701/replies.jsonl > replies.jsonl
    UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \
        PYTHONPATH=brain/src:mind/src:body/src:perception/src \
        uv run python bench/sixteen/replay_none_arm.py replies.jsonl [--listener Ryan]

Without `--listener` the filter is built bare (`ThinkFilter()`, origin/main's
only form); with it, as the engine builds it for a turn of his.

`live_filter_*.txt` / `since_670_live_filter.txt` are origin/main 9dbd82dec's
filter: the same command with PYTHONPATH's first entry the `brain/src` of
`git archive origin/main brain/src`. `new_filter_*.txt` /
`since_670_new_filter.txt` are this tree's, with `--listener Ryan` (the
engine's `_listener_for` on his turns: a diarizer tag names the household's).
"""

from __future__ import annotations

import argparse
import json

#: 701's hand reading (`bench/701/hand-full-screen.txt`): the none arm's 23.
PLANNING = (6, 15, 38, 46, 48, 77, 88, 101, 108, 113, 121, 123, 126, 135, 145, 158, 177,
            218, 244, 247, 258, 263, 273)
#: The seven 701's rule caught (`bench/701/score.txt`).
CAUGHT_701 = (15, 38, 46, 88, 108, 145, 244)
SIZES = (1, 3, 7, None)


def voiced(text: str, size: int | None, listener: str | None, asked: str | None = None) -> str:
    from brain.turn.think_filter import ThinkFilter

    #: BRIEF suspect's exemption: his words on a voice turn, as the engine hands them.
    f = (ThinkFilter(listener=listener, asked=asked) if listener and asked
         else ThinkFilter(listener=listener) if listener else ThinkFilter())
    step = size or max(1, len(text))
    out: list[str] = []
    for i in range(0, len(text), step):
        out += f.feed_pieces(text[i:i + step])
    out += f.flush_pieces()
    return "".join(out)


def asked(r: dict) -> str | None:
    return r["he"] if r.get("source") in ("voice", "web") else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("replies")
    ap.add_argument("--listener", default=None)
    ap.add_argument("--all", action="store_true", help="the 300, not only the 23")
    a = ap.parse_args()
    rows = [json.loads(x) for x in open(a.replies)]
    rows = [r for r in rows if r["arm"] == "none"]
    print(f"filter: ThinkFilter({'listener=' + repr(a.listener) if a.listener else ''}); "
          f"none-arm replies: {len(rows)}; chunk sizes 1, 3, 7, whole; a fresh filter per request")
    if not a.all:
        for r in rows:
            if r["i"] not in PLANNING:
                continue
            tag = "caught-701" if r["i"] in CAUGHT_701 else "MISSED-701"
            print(f"\n=== none {r['i']} ({tag}, {r['source']}) he: {r['he']!r}")
            for k, q in enumerate(r["requests"]):
                raw = q["raw"]
                print(f"  request {k} ({q['kind']}) raw: {raw!r}")
                outs = {s: voiced(raw, s, a.listener, asked(r)) for s in SIZES}
                for s in SIZES:
                    v = outs[s]
                    mark = "UNCHANGED" if v == raw else ("NOTHING" if not v.strip() else "PART")
                    print(f"    size {s or 'whole'}: {mark}: {v!r}")
        return 0
    # The 300: what each reply's filter changes, at any size.
    caught, false_holds = [], []
    for r in rows:
        changed = []
        for k, q in enumerate(r["requests"]):
            raw = q["raw"]
            for s in SIZES:
                v = voiced(raw, s, a.listener, asked(r))
                if v != raw:
                    changed.append((k, s, raw, v))
        if r["i"] in PLANNING:
            caught.append((r["i"], bool(changed)))
        elif changed:
            false_holds.append((r, changed))
    n = sum(1 for _i, c in caught if c)
    print(f"planning-shaped (701's 23): held or cut on {n} of {len(caught)}")
    print("  caught: " + " ".join(str(i) for i, c in caught if c))
    print("  not:    " + " ".join(str(i) for i, c in caught if not c))
    print(f"other {len(rows) - len(caught)} replies changed by the filter (false holds): "
          f"{len(false_holds)}")
    for r, changed in false_holds:
        print(f"\n--- none {r['i']} he: {r['he']!r}")
        seen = set()
        for k, s, raw, v in changed:
            if (k, v) in seen:
                continue
            seen.add((k, v))
            print(f"  request {k} size {s or 'whole'}\n    raw:    {raw!r}\n    voiced: {v!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
