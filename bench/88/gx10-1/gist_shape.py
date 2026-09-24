#!/usr/bin/env python3
"""Task 88 A.3: the gist's before/after, BY SHAPE ONLY.

Run by the ORCHESTRATOR, after the perception restart. Part A (the code) does
not run it: A.3 reads live rows and the worker that wrote the code was not
allowed to call an engine or wait for a window.

    ./.venv/bin/python bench/88/gx10-1/gist_shape.py --restart 2026-09-24T06:00:00Z

    ./.venv/bin/python bench/88/gx10-1/gist_shape.py \
        --restart 2026-09-24T06:00:00Z --json > bench/88/gx10-1/gist-shape.json

WHAT LEAVES THE BOX AND WHAT DOES NOT. Counts, quantiles and token numbers
leave. **No gist text leaves, ever** -- not in stdout, not in the JSON, not in
a results file. Ryan reads the clamped lines himself, on the box, from
`ROOM.md`. Every metric below that needs the prose computes it here and prints
a NUMBER; the prose is never held past the line that measured it.

THE TWO SOURCES, AND WHY IT TAKES TWO.

1. `ledger` rows, `source='perception'`, `event='gist_call'`, read READ-ONLY
   (`?mode=ro`, `uri=True`), keys pulled by name with `json_extract` -- never
   `SELECT json`. The row carries `chars`, `completion_tokens`,
   `prompt_tokens`, `call_ms`, `encode_ms` and (task 88 Part A) `finish_reason`.
   It deliberately carries NO text (`gist.py:_call_row`), which is why it
   cannot answer the Scene-line questions on its own.
2. `~/.local/state/hexapod/log/perception.log`, the `perception.gist: {...}`
   lines that `gist.py:1466` writes -- `GistResult.as_dict()`, which DOES carry
   `text`. The first-sentence questions are answered here, on the box, and only
   the counts come back out.

THE ARMS. Before: the 24 h ENDING at `--restart`. After: the first
`--after-n` (default 60) `gist_call` rows at or after `--restart`. Both are
printed with their n, their window and the query that produced them, because an
arm without its window is not a measurement.

`finish_reason` IS NULL ON EVERY BEFORE-ARM ROW and that is not a fault: the
field did not exist until task 88 Part A. It is reported as `absent` so the
after arm's `stop` / `length` split is read against a known blank and not
against a zero that looks like an answer.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sqlite3
import sys

DB = "file:///home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
LOG = pathlib.Path.home() / ".local/state/hexapod/log/perception.log"

#: `brain/src/brain/context/blocks.py`: `GIST_MAX_CHARS`. Imported when the
#: brain package is importable and asserted against this copy, so the two
#: cannot drift -- a second spelling of a bound is the fault CLAUDE.md names.
GIST_MAX_CHARS = 140

#: `blocks._SENTENCE_END`, same rule.
SENTENCE_END = (". ", "? ", "! ")

#: The gist's own ledger event and writer (`gist.ROW_CALL`, `gist.GIST_WRITER`).
ROW_CALL = "gist_call"

ROWS_SQL = """
SELECT ts,
       json_extract(json, '$.ok')                AS ok,
       json_extract(json, '$.chars')             AS chars,
       json_extract(json, '$.completion_tokens') AS completion_tokens,
       json_extract(json, '$.prompt_tokens')     AS prompt_tokens,
       json_extract(json, '$.call_ms')           AS call_ms,
       json_extract(json, '$.encode_ms')         AS encode_ms,
       json_extract(json, '$.finish_reason')     AS finish_reason,
       json_extract(json, '$.aborted')           AS aborted,
       json_extract(json, '$.ts')                AS frame_ts
FROM ledger
WHERE source = 'perception'
  AND json_extract(json, '$.event') = ?
  AND ts >= ? AND ts < ?
ORDER BY id ASC
"""

#: ONE query, not one per gist. An earlier draft ran this per gist row and
#: that is an O(n^2) scan of a 449 MB store while the engine is serving; the
#: events are pulled once and replayed with a cursor instead, which is correct
#: only because the gist rows are read in chronological order (they are: the
#: log is append-only and `ORDER BY id ASC` is the row order).
PERSON_SQL = """
SELECT json_extract(json, '$.event')     AS event,
       json_extract(json, '$.key')       AS key,
       json_extract(json, '$.at')        AS at,
       json_extract(json, '$.present_s') AS present_s
FROM ledger
WHERE source = 'perception'
  AND json_extract(json, '$.event') IN ('person.enter', 'person.leave')
  AND ts < ?
ORDER BY id ASC
"""

#: The number words a one-sentence gist can state a person count with. Only the
#: COUNT is taken from the text; nothing else is read out of it and nothing is
#: kept.
WORDS = {"no": 0, "nobody": 0, "empty": 0, "one": 1, "a": 1, "an": 1, "two": 2,
         "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
PERSON_RE = re.compile(
    r"\b(\d+|no|nobody|one|two|three|four|five|six|seven|eight)\b[^.]{0,20}?"
    r"\b(person|people|man|men|woman|women|someone|somebody|figure|figures)\b",
    re.I)
EMPTY_RE = re.compile(r"\b(empty|nobody|no one|unoccupied|deserted)\b", re.I)


def q(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    i = min(len(s) - 1, int(round(p * (len(s) - 1))))
    return round(s[i], 3)


def stats(values: list[float]) -> dict:
    vals = [v for v in values if v is not None]
    return {"n": len(vals), "p50": q(vals, 0.5), "p95": q(vals, 0.95),
            "min": round(min(vals), 3) if vals else None,
            "max": round(max(vals), 3) if vals else None,
            "mean": round(sum(vals) / len(vals), 3) if vals else None}


def first_sentence(text: str) -> str:
    """`blocks._clamp`'s own search: the FIRST of `". "`, `"? "`, `"! "`.

    Returned including its terminator, or the whole text when there is none --
    which is the case a one-sentence answer is in, and the reason a single
    sentence longer than 140 chars still elides in the render.
    """
    first = -1
    for mark in SENTENCE_END:
        at = text.find(mark)
        if at != -1 and (first == -1 or at < first):
            first = at
    return text if first == -1 else text[:first + 1]


def stated_people(text: str) -> int | None:
    """The person count the sentence states, or None when it states none."""
    if EMPTY_RE.search(text):
        return 0
    m = PERSON_RE.search(text)
    if not m:
        return None
    token = m.group(1).lower()
    return int(token) if token.isdigit() else WORDS.get(token)


class Roster:
    """How many people perception had present at a given instant.

    **DISAGREEMENT WITH THE BRIEF, RECORDED.** A.3 says to take the roster
    "from the `room_now` payload at the tick". `state.room_now` is a CURRENT
    value, not a history -- the `state` table holds one row per key -- so there
    is no room_now payload at a past tick to read at all. The reconstructible
    equivalent is the presence stream room_now is itself published from.

    **AND THE OBVIOUS RECONSTRUCTION IS WRONG, MEASURED.** Replaying
    `person.enter` as +1 and `person.leave` as -1 gives **150 people present**
    at 2026-09-24T05:30Z on this box (2,798 events). The enters and the leaves
    do not balance: a perception restart drops everyone it was tracking without
    emitting a leave, and `retired_from` re-keys a track mid-presence. A
    counter over that stream only ever climbs.

    So presence is taken as INTERVALS instead, closed from the leave row, which
    carries the length of the visit: `person.leave` has `present_s`, so the
    visit is ``[at - present_s, at]`` and no restart can leave it open. A track
    that entered and has not left yet is open from its `at`, and an open
    interval older than `OPEN_MAX_S` is treated as a track a restart dropped --
    named, not silently kept, and reported as `open_dropped`.
    """

    #: How long an un-closed enter is believed for. `blocks.ROOM_PRESENT_S` is
    #: the brain's own "still here" window; this is deliberately far longer,
    #: because the question here is "did a restart eat the leave row", not "is
    #: this person still in the room".
    OPEN_MAX_S = 3600.0

    def __init__(self, db: sqlite3.Connection, hi: str) -> None:
        opens: dict[str, str] = {}
        self.spans: list[tuple[str, str]] = []
        self.open_dropped = 0
        for event, key, at, present_s in db.execute(PERSON_SQL, (hi,)):
            if key is None or not at:
                continue
            if event == "person.enter":
                opens[key] = at
                continue
            start = opens.pop(key, None)
            if present_s is not None:
                start = _shift(at, -float(present_s))
            if start:
                self.spans.append((start, at))
        for at in opens.values():
            end = _shift(at, self.OPEN_MAX_S)
            if end < hi:
                self.open_dropped += 1
            else:
                self.spans.append((at, hi))
        self.spans.sort()

    def at(self, when: str) -> int:
        return sum(1 for lo, hi in self.spans if lo <= when <= hi)


def _shift(iso: str, seconds: float) -> str:
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return (t + dt.timedelta(seconds=seconds)).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def log_lines(db: sqlite3.Connection, lo: str, hi: str, limit: int | None,
              log: pathlib.Path) -> dict:
    """The Scene-line questions, answered on the box. Counts only come back.

    ONE PASS OVER `perception.log`, WHICH IS 197 MB ON THIS BOX. A full scan
    reads that much off the NVMe the engine's weights are mmapped from, so at
    a gate the cheap shape is to pre-filter into tmpfs and point `--log` at it:

        grep -h "perception.gist: {" ~/.local/state/hexapod/log/perception.log \
            | tail -n 4000 > /dev/shm/gist-lines.txt

    ... and remove it afterwards. The parse is identical either way.
    """
    if not log.exists():
        return {"available": False, "why": f"{log} not found"}
    fits = sentences = one_sentence = 0
    seen = disagree = unstated = 0
    first_chars: list[float] = []
    roster = Roster(db, hi)
    with log.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            at = line.find("perception.gist: {")
            if at == -1:
                continue
            try:
                row = json.loads(line[at + len("perception.gist: "):])
            except ValueError:
                continue
            ts = row.get("ts") or ""
            if not (lo <= ts < hi) or not row.get("ok"):
                continue
            text = (row.get("text") or "").strip()
            if not text:
                continue
            seen += 1
            head = first_sentence(text)
            first_chars.append(len(head))
            if len(head) <= GIST_MAX_CHARS:
                fits += 1
            n_sentences = sum(text.count(m) for m in SENTENCE_END) + 1
            sentences += n_sentences
            if n_sentences == 1:
                one_sentence += 1
            stated = stated_people(text)
            if stated is None:
                unstated += 1
            elif stated != roster.at(ts):
                disagree += 1
            del text, head                      # the prose is not kept
            if limit is not None and seen >= limit:
                break
    return {"available": True, "n": seen,
            "first_sentence_fits_140": fits,
            "first_sentence_fits_pct": round(100.0 * fits / seen, 1) if seen else None,
            "first_sentence_chars": stats(first_chars),
            "one_sentence_replies": one_sentence,
            "sentences_per_reply": round(sentences / seen, 2) if seen else None,
            "person_count_stated": seen - unstated,
            "person_count_unstated": unstated,
            "person_count_disagrees_with_roster": disagree,
            "roster_open_tracks_dropped": roster.open_dropped}


def arm(db: sqlite3.Connection, name: str, lo: str, hi: str,
        limit: int | None, log: pathlib.Path) -> dict:
    rows = list(db.execute(ROWS_SQL, (ROW_CALL, lo, hi)))
    if limit is not None:
        rows = rows[:limit]
    ok = [r for r in rows if r[1]]
    finish: dict[str, int] = {}
    for r in rows:
        key = r[7] if r[7] is not None else "absent"
        finish[key] = finish.get(key, 0) + 1
    return {
        "arm": name,
        "window": {"from": lo, "to": hi, "limit": limit},
        "query": " ".join(ROWS_SQL.split()),
        "n_rows": len(rows),
        "n_ok": len(ok),
        "n_aborted": sum(1 for r in rows if r[8]),
        "chars": stats([r[2] for r in ok]),
        "completion_tokens": stats([r[3] for r in ok]),
        "prompt_tokens": stats([r[4] for r in ok]),
        "call_ms": stats([r[5] for r in ok]),
        "encode_ms": stats([r[6] for r in ok]),
        "finish_reason": finish,
        "scene_line": log_lines(db, lo, hi, limit, log),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--restart", required=True,
                    help="the perception restart, ISO-8601 Z, e.g. 2026-09-24T06:00:00Z")
    ap.add_argument("--before-h", type=float, default=24.0)
    ap.add_argument("--after-n", type=int, default=60)
    ap.add_argument("--log", type=pathlib.Path, default=LOG,
                    help="perception.log, or a pre-filtered slice of it "
                         "(see log_lines' docstring; /dev/shm, removed after)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        from brain.context.blocks import GIST_MAX_CHARS as live
        assert live == GIST_MAX_CHARS, f"blocks.GIST_MAX_CHARS is {live}, not {GIST_MAX_CHARS}"
    except ImportError:
        pass

    t0 = dt.datetime.fromisoformat(args.restart.replace("Z", "+00:00"))
    before_lo = (t0 - dt.timedelta(hours=args.before_h)).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")
    at = t0.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    far = (t0 + dt.timedelta(days=30)).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")

    db = sqlite3.connect(DB, uri=True)
    try:
        out = {"restart": at, "gist_max_chars": GIST_MAX_CHARS,
               "before": arm(db, "before", before_lo, at, None, args.log),
               "after": arm(db, "after", at, far, args.after_n, args.log)}
    finally:
        db.close()

    if args.json:
        json.dump(out, sys.stdout, indent=2)
        print()
        return 0
    for key in ("before", "after"):
        a = out[key]
        print(f"=== {a['arm']}  {a['window']['from']} .. {a['window']['to']}"
              f"  limit={a['window']['limit']}")
        print(f"    rows {a['n_rows']}  ok {a['n_ok']}  aborted {a['n_aborted']}")
        for field in ("chars", "completion_tokens", "prompt_tokens", "call_ms"):
            s = a[field]
            print(f"    {field:<18} n={s['n']:<5} p50={s['p50']}  p95={s['p95']}  max={s['max']}")
        print(f"    finish_reason      {a['finish_reason']}")
        sl = a["scene_line"]
        if sl.get("available"):
            print(f"    scene line         n={sl['n']}  first sentence fits 140: "
                  f"{sl['first_sentence_fits_140']} ({sl['first_sentence_fits_pct']}%)"
                  f"  one-sentence replies: {sl['one_sentence_replies']}")
            print(f"                       sentences/reply {sl['sentences_per_reply']}"
                  f"  first-sentence chars p50 {sl['first_sentence_chars']['p50']}")
            print(f"                       person count stated {sl['person_count_stated']}, "
                  f"unstated {sl['person_count_unstated']}, "
                  f"disagrees with roster {sl['person_count_disagrees_with_roster']}")
        else:
            print(f"    scene line         unavailable: {sl.get('why')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
