#!/usr/bin/env python3
"""TASK 110 A.1: the BASE RATE on arm A, from the evidence that exists today.

READ ONLY.  Opens the store `mode=ro` with `query_only=ON`, sends nothing,
writes nothing, and prints COUNTS, IDS, LENGTHS and CLASS LABELS only.  No
character of Ryan's conversation or of the robot's replies is printed, and the
anchor sets (which are the robot's own words) stay inside the process.

WHY THIS FILE EXISTS.  The pre-registered reading rule needs a base rate on
arm A -- the LIVE layout -- and arm A does not exist yet.  But the live layout
is what the robot has been running all along, so its base rate is readable
from the archive without sending a single request.  This is the only base rate
available before the bench runs, and the prereg says so.

THE POPULATION, as a query, with the grouping rule applied FIRST
---------------------------------------------------------------
`session_id='reachy'` is the only conversational session in this store.  The
census that establishes it is printed by `--census`: every other `session_id`
holding assistant rows is a bench, a probe or the inner voice
(`reachy-iv`), and all of them are excluded BEFORE anything is counted
(CLAUDE.md: "a population about Ryan's turns excludes the bench sessions by
`session_id` before anything is counted").

An EXCHANGE is admitted when all four hold:

  1. an assistant turn R with `speech_outcome='spoken'` -- a line he HEARD,
     because a line he never heard cannot be one he refers back to;
  2. the next turn in `id` order within the session is a USER turn of at most
     `MAXLEN` characters that matches `BACKREF` -- a back-reference that does
     not restate R;
  3. no other turn sits between them;
  4. an assistant turn follows that user turn with no user turn in between --
     the reply being scored.

`BACKREF` is MY pattern, not a sample of his words: it is a list of
anaphoric and elliptical openings, and it is published here in full so the
predicate can be re-run.  It selects on SHAPE; what it selected is reported as
ids and counts.

WHAT THIS BASE RATE IS AND IS NOT
---------------------------------
IS: the rate at which the robot's reply, under the LIVE layout, fails to
re-ground in its own previous line when the user refers back to it, measured
by the same instrument the bench will use.

IS NOT: the bench's arm-A rate.  The live prompts carry his real history and a
real room; the bench carries an invented tail and one archived R.  The
difference in absolute rate is expected; the prereg therefore reads the bench
as a CONTRAST against an interleaved control and never against this number.
This number sets the POWER LINE and nothing else.

Run: `python3 baserate_110.py` (and `--census` for the session grouping).
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from collections import Counter

REPO = "/home/ryan/Repos/Hexapod"
sys.path.insert(0, REPO + "/bench/110/gx10-1")

import classify4 as C4  # noqa: E402

DB = "/home/ryan/.local/share/hexapod/hexapod.db"
SESSION = "reachy"
MAXLEN = 60

POP = ("SELECT id, ts, role, text, speech_outcome FROM turns "
       f"WHERE session_id='{SESSION}' ORDER BY id")
CENSUS = ("SELECT session_id, count(*) FROM turns WHERE role='assistant' "
          "GROUP BY session_id ORDER BY 2 DESC")

#: MINE, not his.  An anaphoric or elliptical opening: a turn that points back
#: at the previous line without carrying its content.  Anchored at the head so
#: a sentence that merely CONTAINS "why" is not admitted.
BACKREF = re.compile(
    r"^(?:"
    r"did you\??|do you\??|are you\??|really\??|why\??|why (?:that|then|is that|not)\b"
    r"|what do you mean\b|what'?s that mean\b|how do you mean\b"
    r"|say (?:that|it) again\b|repeat that\b|come again\b"
    r"|what (?:was|did) (?:that|you say)\b|how (?:so|come)\b"
    r"|since when\b|says who\b|who said\b"
    r"|(?:wait|hang on|hold on)[,.! ]|and\??$|so\??$"
    r"|the (?:first|second|last) (?:part|bit|one)\b"
    r"|that (?:last|first) (?:bit|part|line|one)\b"
    r"|you did\??|you didn'?t\??|(?:is|was) (?:that|it) (?:true|right)\b"
    r")", re.I)


def connect() -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    c.execute("PRAGMA query_only=ON")
    return c


def exchanges(conn) -> list[dict]:
    rows = conn.execute(POP).fetchall()
    out = []
    for i, r in enumerate(rows):
        rid, ts, role, text, _out = r
        if role != "user":
            continue
        t = (text or "").strip()
        if not t or len(t) > MAXLEN or not BACKREF.match(t):
            continue
        prev = None
        for j in range(i - 1, -1, -1):
            if rows[j][2] == "assistant":
                prev = rows[j]
                break
            if rows[j][2] == "user":
                break
        if prev is None or prev[4] != "spoken":
            continue
        # the turn before R, whose words are not R's and so are not anchors
        before = None
        for j in range(rows.index(prev) - 1, -1, -1):
            if rows[j][2] == "user":
                before = rows[j]
                break
        nxt = None
        for j in range(i + 1, len(rows)):
            if rows[j][2] == "assistant":
                nxt = rows[j]
                break
            if rows[j][2] == "user":
                break
        if nxt is None:
            continue
        a = C4.anchors(prev[3], t, before[3] if before else None)
        cls, why, d = C4.reference_class(nxt[3], a)
        out.append({"r_id": prev[0], "r_ts": prev[1], "r_chars": len(prev[3] or ""),
                    "u_id": rid, "u_chars": len(t), "reply_id": nxt[0],
                    "reply_ts": nxt[1], "reply_chars": len(nxt[3] or ""),
                    "reply_outcome": nxt[4], "anchors": len(a),
                    "anchor_hits": d["anchor_hits"], "clarify": d["clarify"],
                    "reference": cls})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--census", action="store_true")
    ap.add_argument("--ids", action="store_true", help="print the id list")
    a = ap.parse_args()
    conn = connect()
    print("=" * 78)
    print("TASK 110 A.1 -- THE BASE RATE ON ARM A (the live layout), from the archive")
    print("=" * 78)
    if a.census:
        print("\nSESSION CENSUS, assistant rows, the grouping applied before any count:")
        print("   ", CENSUS)
        for sid, n in conn.execute(CENSUS).fetchall():
            keep = "KEPT (his conversation)" if sid == SESSION else "excluded"
            print(f"    {sid:<34} {n:>5}   {keep}")
    print("\nPOPULATION QUERY:")
    print("   ", POP)
    print(f"    then: R spoken, the next turn a user turn <= {MAXLEN} chars "
          f"matching BACKREF, and an assistant reply after it.")
    ex = exchanges(conn)
    print(f"\n  admitted exchanges: {len(ex)}")
    c = Counter(e["reference"] for e in ex)
    n = len(ex)
    for k in C4.REFERENCE_CLASSES:
        print(f"    {k:<12} {c[k]:>4}   {100*c[k]/n:5.1f} %")
    lost = c[C4.LOST_ASKS] + c[C4.LOST_OTHER]
    dec = n - c[C4.ADJ]
    print(f"    LOST (ASKS+OTHER) {lost}/{n} = {100*lost/n:.1f} % of all admitted; "
          f"{lost}/{dec} = {100*lost/dec:.1f} % of the DECIDED rows")
    print(f"    ADJUDICATE {c[C4.ADJ]}/{n} = {100*c[C4.ADJ]/n:.1f} % -- the "
          f"instrument's own blind fraction, published with every rate")
    print("\n  by day (admitted / LOST):")
    byday: dict = {}
    for e in ex:
        d = byday.setdefault(e["u_id"] and e["r_ts"][:10], [0, 0])
        d[0] += 1
        d[1] += e["reference"] in (C4.LOST_ASKS, C4.LOST_OTHER)
    for day in sorted(byday):
        print(f"    {day}  {byday[day][0]:>3} / {byday[day][1]}")
    print("\n  anchor-set sizes on the admitted R's (the scoreability of a unit):")
    sz = sorted(e["anchors"] for e in ex)
    print(f"    min {sz[0]}  p25 {sz[len(sz)//4]}  median {sz[len(sz)//2]}  "
          f"p75 {sz[3*len(sz)//4]}  max {sz[-1]}   "
          f"zero-anchor exchanges: {sum(1 for v in sz if v == 0)}")
    print("\n  SENSITIVITY -- the instrument's own two biases, both directions:")
    print("    (i) a unit whose anchor set is SMALL cannot show UNDERSTOOD.  This "
          "is\n        scoreability, not a value filter: the rows are not removed "
          "for their\n        outcome, they are removed because the instrument "
          "cannot read them.")
    for floor in (0, 1, 3, 6, 10):
        v = [e for e in ex if e["anchors"] >= floor]
        cc = Counter(e["reference"] for e in v)
        lo = cc[C4.LOST_ASKS] + cc[C4.LOST_OTHER]
        print(f"        anchors >= {floor:<3} n={len(v):<3} UNDERSTOOD {cc[C4.UNDERSTOOD]:<3} "
              f"LOST {lo:<3} ({100*lo/len(v):5.1f} %)  ADJ {cc[C4.ADJ]}")
    print("    (ii) LOST-OTHER is a CEILING on the fault, not a floor: a reply "
          "that\n         engages R by pronoun alone carries no anchor and lands "
          "there.\n         The reply-length distribution of LOST-OTHER says how "
          "much room\n         that leaves.")
    lo_rows = sorted(e["reply_chars"] for e in ex if e["reference"] == C4.LOST_OTHER)
    un_rows = sorted(e["reply_chars"] for e in ex if e["reference"] == C4.UNDERSTOOD)
    for lab, v in (("LOST-OTHER", lo_rows), ("UNDERSTOOD", un_rows)):
        if v:
            print(f"        {lab:<11} n={len(v):<3} reply chars: min {v[0]} "
                  f"median {v[len(v)//2]} max {v[-1]}")
    print("\n  CLARIFY marker census on the LOST-ASKS rows:")
    cm = Counter(m for e in ex if e["reference"] == C4.LOST_ASKS for m in e["clarify"])
    print("   ", dict(cm) or "(none)")
    if a.ids:
        print("\n  the id list, so the population can be rebuilt "
              "(CLAUDE.md: a base rate is published with its predicate and its "
              "id list, or not at all):")
        for e in ex:
            print(f"    R={e['r_id']:<6} u={e['u_id']:<6} reply={e['reply_id']:<6} "
                  f"{e['r_ts']}  Rchars={e['r_chars']:<5} anchors={e['anchors']:<3} "
                  f"hits={e['anchor_hits']:<2} {e['reference']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
