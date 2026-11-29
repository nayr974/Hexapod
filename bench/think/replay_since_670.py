"""Every voiced line since 670 (2026-11-28 15:32:03Z) through the new thinking filter.

The fix "a planning head is never spoken" must change nothing ordinary, byte
for byte. Population: gx10-1 `turns`, every assistant row since 670 with
`speech_outcome` spoken or cancelled (his replies, presence lines, rung-4
remarks), plus every assistant row of a rung-4 remark's run (`social.act`
kind remark, its `parts`) whatever its outcome, plus the 398 retry path's
texts. The stored `text` is what the filter released (`run.text`, before the
tag strip), so the new filter's output must equal it, except the three leaks.

    python3 bench/think/replay_since_670.py --fetch > /tmp/q.py
    ssh ryan@192.168.88.1 'timeout 120 python3 -' < /tmp/q.py > texts.json   # read-only
    UV_PROJECT_ENVIRONMENT=... UV_NO_SYNC=1 PYTHONPATH=brain/src:mind/src:body/src:perception/src \
        uv run python bench/think/replay_since_670.py texts.json > bench/think/replay_since_670.txt
"""

from __future__ import annotations

import json
import sys

FETCH = r'''
import sqlite3, json
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
SINCE = "2026-11-28T15:32:03"
out = {}
for i, ts, rid, so, t in c.execute(
        "select id, ts, run_id, speech_outcome, text from turns where ts >= ? and role = 'assistant' "
        "and speech_outcome in ('spoken', 'cancelled') order by ts", (SINCE,)):
    out[i] = {"id": i, "ts": ts, "run_id": rid, "outcome": so, "text": t or "", "why": "voiced"}
for ts, j in c.execute("select ts, json from ledger where source = 'social' and ts >= ? order by ts", (SINCE,)):
    d = json.loads(j)
    if d.get("event") != "social.act" or d.get("kind") != "remark":
        continue
    for rid in d.get("parts") or []:
        for i, ts2, so, t in c.execute(
                "select id, ts, speech_outcome, text from turns where run_id = ? and role = 'assistant'", (rid,)):
            out.setdefault(i, {"id": i, "ts": ts2, "run_id": rid, "outcome": so, "text": t or "",
                               "why": "rung4"})["why"] = "rung4"
print(json.dumps(sorted(out.values(), key=lambda r: r["ts"])))
'''

#: The three leaks the fix holds (gx10-1 `turns.run_id`).
LEAKS = {"rcf0dbccc5f17", "rc823f8aec7d0", "r049efd8a0dd0"}

#: The 398 retry path (`tests/rules/test_398_an_inner_directive_is_never_spoken.py`):
#: the retry is spoken, the read-back is left to 398's guard.
EXTRA = [
    {"id": "398-greeting", "ts": "-", "run_id": "-", "outcome": "test", "why": "398",
     "text": "Hey Ryan, good to see you back at the desk."},
    {"id": "398-read-back", "ts": "-", "run_id": "-", "outcome": "test", "why": "398",
     "text": "Ryan's back at the desk and I'm not meant to greet him."},
]


def filtered(text: str, size: int) -> str:
    from brain.turn.think_filter import ThinkFilter

    f = ThinkFilter()
    out = []
    for i in range(0, len(text), size):
        out += f.feed_pieces(text[i:i + size])
    out += f.flush_pieces()
    return "".join(out)


def main(path: str) -> int:
    rows = json.load(open(path)) + EXTRA
    sizes = (1, 7, None)
    counts = {"voiced": 0, "rung4": 0, "398": 0}
    differ, leaks_held = [], []
    for r in rows:
        counts[r["why"]] += 1
        text = r["text"]
        for size in sizes:
            got = filtered(text, size or max(1, len(text)))
            if r["run_id"] in LEAKS:
                if got != "":
                    differ.append((r, size, "LEAK NOT HELD", got))
                continue
            if got != text:
                differ.append((r, size, "DIFFERS", got))
        if r["run_id"] in LEAKS:
            leaks_held.append(r)
    print(f"texts: {len(rows)} ({counts['voiced']} voiced since 670, {counts['rung4']} more "
          f"rung-4 remark rows, {counts['398']} from 398's retry path); chunk sizes 1, 7, whole")
    print(f"byte-identical: {len(rows) - len(leaks_held) - len({id(d[0]) for d in differ})} of "
          f"{len(rows) - len(leaks_held)} non-leak texts at all three sizes")
    print(f"leaks held (output ''): {len(leaks_held)} of {len(LEAKS)}")
    for r in leaks_held:
        print(f"  {r['ts']} {r['run_id']} {r['text'][:70]!r}")
    print(f"differ: {len(differ)}")
    for r, size, what, got in differ:
        print(f"  {what} size={size} {r['ts']} {r['run_id']} {r['text'][:70]!r} -> {got[:70]!r}")
    return 1 if differ else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--fetch"]:
        print(FETCH)
        raise SystemExit(0)
    raise SystemExit(main(sys.argv[1]))
