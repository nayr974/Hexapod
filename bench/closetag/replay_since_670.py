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

BRIEF sixteen (3): every text voiced since 670 went live, through the filter.

The population is 670's (`bench/think/replay_since_670.py`): gx10-1 `turns`,
every assistant row since 2026-11-28T15:32:03Z with `speech_outcome` spoken
or cancelled, plus every assistant row of a rung-4 remark's run, plus 398's
two retry-path texts. Read fresh and read-only (`fetch_since_670.py.txt`,
`mode=ro`, `query_only`, reads on `turns_ts`, `turns_run`, `ledger_source_ts`):

    ssh ryan@192.168.88.1 'timeout 120 python3 -' \
        < bench/sixteen/fetch_since_670.py.txt > texts.json
    UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \
        PYTHONPATH=brain/src:mind/src:body/src:perception/src \
        uv run python bench/sixteen/replay_since_670.py texts.json [--listener Ryan]

The stored `text` is what the filter released then; every row's output must
equal it, at chunk sizes 1, 7 and whole, except a leak. Each row that differs
is printed whole, raw and voiced, for the hand verdict.

`live_filter_*.txt` / `since_670_live_filter.txt` are origin/main 9dbd82dec's
filter: the same command with PYTHONPATH's first entry the `brain/src` of
`git archive origin/main brain/src`. `new_filter_*.txt` /
`since_670_new_filter.txt` are this tree's, with `--listener Ryan` (the
engine's `_listener_for` on his turns: a diarizer tag names the household's).
"""

from __future__ import annotations

import argparse
import json

EXTRA = [
    {"id": "398-greeting", "ts": "-", "run_id": "-", "outcome": "test", "why": "398",
     "text": "Hey Ryan, good to see you back at the desk."},
    {"id": "398-read-back", "ts": "-", "run_id": "-", "outcome": "test", "why": "398",
     "text": "Ryan's back at the desk and I'm not meant to greet him."},
]


def filtered(text: str, size: int, listener: str | None, asked: str | None = None) -> str:
    from brain.turn.think_filter import ThinkFilter

    #: BRIEF suspect's exemption: his turn before the row, as the engine hands it.
    f = (ThinkFilter(listener=listener, asked=asked) if listener and asked
         else ThinkFilter(listener=listener) if listener else ThinkFilter())
    out = []
    for i in range(0, len(text), size):
        out += f.feed_pieces(text[i:i + size])
    out += f.flush_pieces()
    return "".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("texts")
    ap.add_argument("--listener", default=None)
    a = ap.parse_args()
    rows = json.load(open(a.texts)) + EXTRA
    counts: dict[str, int] = {}
    differ = []
    for r in rows:
        counts[r["why"]] = counts.get(r["why"], 0) + 1
        text = r["text"]
        got = {s: filtered(text, s or max(1, len(text)), a.listener, r.get("asked"))
               for s in (1, 3, 7, None)}
        if any(v != text for v in got.values()):
            differ.append((r, got))
    last = max((r["ts"] for r in rows if r["ts"] != "-"), default="-")
    print(f"filter: ThinkFilter({'listener=' + repr(a.listener) if a.listener else ''}); "
          f"texts: {len(rows)} {counts}; newest row {last}; chunk sizes 1, 3, 7, whole")
    print(f"byte-identical at all four sizes: {len(rows) - len(differ)} of {len(rows)}")
    print(f"differ: {len(differ)}")
    for r, got in differ:
        print(f"\n--- {r['ts']} {r['run_id']} turns.id={r['id']} ({r['why']}, {r['outcome']})")
        print(f"  stored: {r['text']!r}")
        for s, v in got.items():
            print(f"  size {s or 'whole'}: {v!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
