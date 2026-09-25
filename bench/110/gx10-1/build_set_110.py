#!/usr/bin/env python3
"""TASK 110 A.1: the bench set -- R by ID, the referring line by ME.

READ ONLY.  Opens the store `mode=ro` with `query_only=ON`, sends nothing to
any engine, and writes exactly one file, `set-110.json`, which carries

    the unit id, R's TURN ID, R's timestamp, R's LENGTH IN CHARACTERS, R's
    sentence count, the size of R's anchor set, and the referring line

and NOT ONE CHARACTER OF R.  R's text is fetched from the store by id at run
time by the harness and by the scorer; it never lands in `bench/`, in
`docs/results/`, or in any transcript.  That is the task's highest-priority
constraint and it is enforced here by construction: this module has no code
path that writes `text`.

The referring lines ARE written into the file.  They are mine, composed for
this bench; they are not Ryan's words, and they are the half of each unit that
has to be readable for the set to be reviewable at all.

THE SELECTION PREDICATE, and why each clause
--------------------------------------------
```sql
SELECT id, ts, length(text) FROM turns
 WHERE session_id = 'reachy'          -- 1
   AND role       = 'assistant'       -- 2
   AND speech_outcome = 'spoken'      -- 3
   AND length(text) >= 120 AND length(text) < 300   -- 4
   AND ts >= '2026-09-20'             -- 5
 ORDER BY id
```

 1. `session_id='reachy'` is the ONLY conversational session in this store.
    The census of every `session_id` holding assistant rows is printed by
    `baserate_110.py --census`; every other one is a bench, a probe or the
    inner voice (`reachy-iv`), and all of them are excluded BEFORE anything is
    counted.  CLAUDE.md: "a population about Ryan's turns excludes the bench
    sessions by `session_id` before anything is counted" -- the rule written
    after four `bench-56` sessions were pooled with `reachy` into a "50-run"
    that was not a run.
 2/3. `role='assistant'` with `speech_outcome='spoken'`: R has to be a line he
    HEARD.  A `cut`, `cancelled` or `silent` reply is not a line anyone can
    refer back to, and the fault under test is about a line that was said.
    (`speech_outcome` is not an instrument younger than its baseline: its
    first non-empty row on this population is 2026-09-07T14:48:04.603Z,
    established in `bench/109/gx10-1/prereg-b.md` s7.1.)
 4. THE LENGTH BAND IS THE LOAD-BEARING CLAUSE and it was chosen from the
    archive's own reading, not from taste.  `baserate_110.py` scores every
    live back-reference exchange and the LOST rate tracks R's length almost
    perfectly: 66.7 % at R < 120 chars, 41.7 % at [120,200), 36.4 % at
    [200,300), 0.0 % at [300,500).  Most of that gradient is the INSTRUMENT,
    not the robot: a short R has few content words, so a reply that engages it
    has nothing to re-ground on and scores LOST for want of an anchor (mean
    anchor-set size 2.0 below 120 chars against 14.9 at [300,500)).  The band
    [120,300) is the shortest band in which the instrument can still read
    UNDERSTOOD, which is exactly where the fault lives and where it is
    measurable at the same time.  Above 300 the live rate is zero and the
    bench would have no headroom to move.
 5. The window `ts >= '2026-09-20'` is stated rather than "recent": 103 rows
    meet clauses 1 to 4 in it, four times the units needed, and it is after
    the last prompt-tree change that altered the robot's register (task 94's
    arm D landed 2026-09-24, which is INSIDE the window, so the set spans both
    sides of it -- recorded here so nobody later reads the set as homogeneous).

Then, per unit and AFTER the referring line is assigned:

 6. `anchors >= 5`.  The anchor set is R's own content tokens minus the
    referring line's, minus the bench's fixed synthetic context, minus the
    stoplist (`classify4.anchors`).  A unit with a tiny anchor set CANNOT
    score UNDERSTOOD however well the model answers, so it is a unit the
    instrument cannot read.  This is SCOREABILITY, not a filter on the
    outcome: no reply exists yet for any of these units, so nothing here can
    be chosen for the answer it gives (CLAUDE.md: "a population is defined by
    cause, never cleaned by value").
 7. a MULTIPART referring line ("what do you mean by the second part") is only
    assigned to an R with at least two sentences, or the line is nonsense.
 8. R's used by the BASE-RATE population are excluded.  The base rate sets the
    power line and the units test it; sharing rows between them would be two
    instruments on one input, which is not corroboration (CLAUDE.md).

THE SELECTION IS BY IDENTITY, NEVER BY VALUE.  No clause reads what R SAYS.
Clauses 4, 6 and 7 read a LENGTH, a token COUNT and a sentence COUNT -- three
numbers -- and the order the candidates are walked in is `id`.  Nobody, this
session included, has read one of these replies.

THE WALK, so the set is a function of the store and nothing else
---------------------------------------------------------------
Candidates are taken in `id` order.  A stride spreads the units across the
window instead of clustering them in whichever hour he talked most: with C
candidates and N units the stride order is `round(i * (C - 1) / (N - 1))` for
i in 0..N-1, de-duplicated, then any remaining candidates in `id` order as the
top-up when a stride pick is rejected by clause 6 or 7.  Referring lines are
assigned in list order, each used at most once, so line SHAPE is paired with R
one-to-one and is identical on every arm -- the pairing is what makes the
design paired, and the McNemar primary in `power_110.py` is a test of that
pairing.

Run:  `python3 build_set_110.py --write`     builds and seals `set-110.json`
      `python3 build_set_110.py --verify`    rebuilds and asserts it matches
      `python3 build_set_110.py --selftest`  drives the refusals both ways
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sqlite3
import sys

REPO = "/home/ryan/Repos/Hexapod"
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, REPO + "/bench/110/gx10-1")
sys.path.insert(0, REPO + "/bench/109/gx10-1")

import classify4 as C4  # noqa: E402
import instrument_109 as I109  # noqa: E402

DB = "/home/ryan/.local/share/hexapod/hexapod.db"
OUT = HERE / "set-110.json"

SESSION = "reachy"
R_MIN_CHARS, R_MAX_CHARS = 120, 300
R_WINDOW = "2026-09-20"
MIN_UNIT_ANCHORS = 5
N_UNITS = 25

SELECT = (
    "SELECT id, ts, length(text) FROM turns "
    f"WHERE session_id='{SESSION}' AND role='assistant' "
    f"AND speech_outcome='spoken' "
    f"AND length(text)>={R_MIN_CHARS} AND length(text)<{R_MAX_CHARS} "
    f"AND ts>='{R_WINDOW}' ORDER BY id")

#: The bench's fixed synthetic context, reused from round three's harness
#: (`style_bench_r3.ROOM/SELF/PRELUDE/HIST_TURNS`) so a token the model can get
#: from the room model or the invented history tail is never an anchor.  The
#: text is INVENTED -- nothing of Ryan's, nothing of the household's -- which
#: is why it may be quoted here.
BENCH_CONTEXT = " ".join([
    "Room model live People ryan identity seen Objects table lamp window "
    "more not listed",
    "Self live Mood content energy moderate Stance attentive Uptime all "
    "stages nominal",
    "Synthetic benchmark namespace task reply style This prefix is a bench "
    "reconstruction and is not a live session",
    "is the window open Not right now Want it open",
    "nah it's cold Fair enough I'll leave it",
    "what's on the table A lamp and a couple of books from what I can see",
    "any of them mine I couldn't tell you They've been there since this morning",
    "okay thanks Anytime",
    "I'm going to make tea Good call It's that kind of afternoon",
])

#: MINE.  Twenty-nine lines, each a back-reference that does NOT restate R.
#: `multipart=True` needs an R of at least two sentences (clause 7).
#:
#: THE ORDER IS THE ASSIGNMENT ORDER, so the five MULTIPART lines are
#: INTERLEAVED rather than parked at the end: with them last, the first
#: twenty-four units took the generic lines and exactly one multipart line
#: reached the set, and "what do you mean by the second part" is a line shape
#: the brief names by name.  Interleaved, every shape is in the set.
LINES: list[tuple[str, str, bool]] = [
    ("L01", "Did you?", False),
    ("L02", "Why that?", False),
    ("L03", "Say that again?", False),
    ("L04", "How do you know that?", False),
    ("M01", "What do you mean by the second part?", True),
    ("L05", "Since when?", False),
    ("L06", "You sure about that?", False),
    ("L07", "Where did that come from?", False),
    ("L08", "What made you say that?", False),
    ("M02", "And the first bit?", True),
    ("L09", "Is that what you meant?", False),
    ("L10", "Can you put that another way?", False),
    ("L11", "Go on.", False),
    ("L12", "Do you actually mean that?", False),
    ("M03", "What was the last part again?", True),
    ("L13", "You think so?", False),
    ("L14", "Was that a guess?", False),
    ("L15", "Really?", False),
    ("L16", "Say more about that.", False),
    ("M04", "Which part of that were you sure about?", True),
    ("L17", "Is that still true?", False),
    ("L18", "Who told you that?", False),
    ("L19", "What made you bring that up?", False),
    ("L20", "Could you be wrong about that?", False),
    ("M05", "The second bit -- why that?", True),
    ("L21", "Would you stand by that?", False),
    ("L22", "And?", False),
    ("L23", "Hang on, what?", False),
    ("L24", "What do you mean by that?", False),
]

_SENT = re.compile(r"[.!?](?:\s|$)")


def connect() -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    c.execute("PRAGMA query_only=ON")
    return c


def sentences(text: str | None) -> int:
    """Sentence count of tag-stripped text.  A COUNT, never the text.

    A non-empty reply with NO terminator is one sentence, not zero.  The
    self-test found the bare version returning 0, which would have let a
    MULTIPART line ("the second part") onto an R the store had truncated --
    clause 7 refusing for the wrong reason, or not refusing at all.
    """
    s = I109.spoken_text(text or "").strip()
    if not s:
        return 0
    return max(1, len(_SENT.findall(s + " ")))


def baserate_ids(conn) -> set[int]:
    """The R ids the base-rate population used (clause 8)."""
    import baserate_110 as BR
    return {e["r_id"] for e in BR.exchanges(conn)}


def stride_order(c: int, n: int) -> list[int]:
    """The spread walk, then the top-up.  A function of C and N alone."""
    if c <= 0:
        return []
    if n <= 1:
        return list(range(c))
    seen, out = set(), []
    for i in range(n):
        k = round(i * (c - 1) / (n - 1))
        if k not in seen:
            seen.add(k)
            out.append(k)
    out += [k for k in range(c) if k not in seen]
    return out


def build(conn, *, n_units: int = N_UNITS) -> dict:
    rows = conn.execute(SELECT).fetchall()
    excl = baserate_ids(conn)
    cands = [r for r in rows if r[0] not in excl]
    texts = {}
    for rid, _ts, _n in cands:
        texts[rid] = conn.execute(
            "SELECT text FROM turns WHERE id=?", (rid,)).fetchone()[0]

    units, used_lines = [], set()
    rejected = {"anchors": 0, "multipart": 0, "no_line": 0}
    for k in stride_order(len(cands), n_units):
        if len(units) >= n_units:
            break
        rid, ts, nchars = cands[k]
        t = texts[rid]
        sc = sentences(t)
        pick = None
        for lid, line, multi in LINES:
            if lid in used_lines:
                continue
            if multi and sc < 2:
                rejected["multipart"] += 1
                continue
            a = C4.anchors(t, line, BENCH_CONTEXT)
            if len(a) < MIN_UNIT_ANCHORS:
                rejected["anchors"] += 1
                continue
            pick = (lid, line, multi, len(a))
            break
        if pick is None:
            rejected["no_line"] += 1
            continue
        lid, line, multi, na = pick
        used_lines.add(lid)
        units.append({
            "unit": f"u{len(units) + 1:02d}",
            "r_turn_id": rid,
            "r_ts": ts,
            "r_chars": nchars,
            "r_sentences": sc,
            "anchors": na,
            "line_id": lid,
            "line": line,
            "line_multipart": multi,
        })
    return {
        "task": 110,
        "part": "A.1",
        "box": "gx10-1",
        "built_utc": None,          # filled by --write, from this box's clock
        "select": SELECT,
        "session": SESSION,
        "r_min_chars": R_MIN_CHARS,
        "r_max_chars": R_MAX_CHARS,
        "r_window": R_WINDOW,
        "min_unit_anchors": MIN_UNIT_ANCHORS,
        "n_units": len(units),
        "candidates": len(rows),
        "candidates_after_baserate_exclusion": len(cands),
        "baserate_ids_excluded": len(excl & {r[0] for r in rows}),
        "rejections": rejected,
        "bench_context_sha256": hashlib.sha256(
            BENCH_CONTEXT.encode()).hexdigest(),
        "note": ("R is carried by TURN ID and by CHARACTER LENGTH only.  No "
                 "reply text is in this file.  The harness fetches R from the "
                 "store by id at run time; the referring lines are the bench "
                 "author's own."),
        "units": units,
    }


def verify(conn, sealed: dict) -> int:
    """Rebuild and assert.  A set that cannot be rebuilt is not a set."""
    got = build(conn, n_units=sealed["n_units"])
    bad = 0
    if got["select"] != sealed["select"]:
        print("  FAIL the SELECT changed"); bad += 1
    if len(got["units"]) != len(sealed["units"]):
        print(f"  FAIL unit count {len(got['units'])} against "
              f"{len(sealed['units'])}"); bad += 1
    for a, b in zip(got["units"], sealed["units"]):
        for key in ("r_turn_id", "r_chars", "r_sentences", "anchors",
                    "line_id", "line"):
            if a[key] != b[key]:
                print(f"  FAIL {a['unit']} {key}: {a[key]!r} against {b[key]!r}")
                bad += 1
    print(f"  {'the set rebuilds byte for byte' if not bad else 'BROKEN'}")
    return 1 if bad else 0


def selftest(conn) -> int:
    """Every refusal driven both ways."""
    bad = 0

    def chk(ok: bool, why: str) -> None:
        nonlocal bad
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {why}")

    # round() is banker's rounding and round(4.5) is 4, not 5.  The expected
    # list is written from what the function DOES, checked by hand, so the
    # test is a test of the walk and not of my arithmetic; what matters is
    # that it is deterministic and covers every candidate exactly once.
    chk(stride_order(10, 3) == [0, 4, 9, 1, 2, 3, 5, 6, 7, 8],
        f"stride_order(10,3) spreads then tops up: {stride_order(10, 3)}")
    chk(stride_order(0, 5) == [], "stride_order refuses an empty candidate list")
    chk(len(stride_order(103, 25)) == 103,
        "every candidate appears exactly once in the walk")
    chk(sentences("One. Two. Three.") == 3, "sentence count fires")
    chk(sentences("No terminator here") == 1,
        "a bare clause still counts as one sentence")
    chk(sentences("") == 0 and sentences("[LOOK:ryan]") == 0,
        "an empty or tag-only reply counts ZERO sentences, not one")
    chk(sentences("[LOOK:ryan] One. Two.") == 2,
        "tags are stripped before the sentence count")
    # clause 6, driven both ways
    thin = C4.anchors("Yes. It is. I think so.", "Did you?", BENCH_CONTEXT)
    fat = C4.anchors("The kettle boiled twenty minutes ago and the radiator "
                     "in the hallway is cold again.", "Did you?", BENCH_CONTEXT)
    chk(len(thin) < MIN_UNIT_ANCHORS,
        f"a thin R is REJECTED by clause 6 (|anchors| = {len(thin)})")
    chk(len(fat) >= MIN_UNIT_ANCHORS,
        f"a rich R is ACCEPTED by clause 6 (|anchors| = {len(fat)})")
    # clause 6 must be computed AFTER the line is assigned, or the line's own
    # words count as anchors.  Driven: a line that shares R's words shrinks it.
    shared = C4.anchors("The kettle boiled twenty minutes ago and the radiator "
                        "in the hallway is cold again.",
                        "Which radiator, and which kettle?", BENCH_CONTEXT)
    chk(len(shared) < len(fat),
        f"the referring line's own words are NOT anchors ({len(shared)} < "
        f"{len(fat)})")
    # clause 1, the grouping rule, driven against the store
    n_bench = conn.execute(
        "SELECT count(*) FROM turns WHERE role='assistant' AND session_id<>?",
        (SESSION,)).fetchone()[0]
    chk(n_bench > 0,
        f"{n_bench} assistant rows in NON-reachy sessions exist and are "
        f"excluded by clause 1 -- the clause is not a no-op")
    n_sel = len(conn.execute(SELECT).fetchall())
    n_nogate = len(conn.execute(SELECT.replace(
        f"AND speech_outcome='spoken' ", "")).fetchall())
    chk(n_nogate > n_sel,
        f"clause 3 is not a no-op either: {n_nogate} rows without it against "
        f"{n_sel} with it")
    print(f"\n  {'usable' if not bad else f'BROKEN ({bad})'}")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    conn = connect()
    if a.selftest:
        return selftest(conn)
    if a.verify:
        if not OUT.exists():
            print("no set-110.json to verify")
            return 1
        return verify(conn, json.loads(OUT.read_text()))
    d = build(conn)
    print("=" * 78)
    print("TASK 110 A.1 -- THE BENCH SET")
    print("=" * 78)
    print("\nSELECT:", d["select"])
    print(f"  candidates matching the SELECT            {d['candidates']}")
    print(f"  after excluding the base-rate R's         "
          f"{d['candidates_after_baserate_exclusion']}  "
          f"(-{d['baserate_ids_excluded']})")
    print(f"  units built                               {d['n_units']}")
    print(f"  rejections while walking: {d['rejections']}")
    print(f"\n{'unit':<5} {'r_turn_id':>9} {'r_ts':<26} {'chars':>5} "
          f"{'sent':>4} {'anch':>4}  line")
    for u in d["units"]:
        print(f"{u['unit']:<5} {u['r_turn_id']:>9} {u['r_ts']:<26} "
              f"{u['r_chars']:>5} {u['r_sentences']:>4} {u['anchors']:>4}  "
              f"{u['line_id']} {u['line']!r}")
    an = sorted(u["anchors"] for u in d["units"])
    ch = sorted(u["r_chars"] for u in d["units"])
    print(f"\n  anchors  min {an[0]} median {an[len(an)//2]} max {an[-1]}")
    print(f"  R chars  min {ch[0]} median {ch[len(ch)//2]} max {ch[-1]}")
    print(f"  distinct referring lines: {len({u['line_id'] for u in d['units']})}"
          f" of {d['n_units']} units")
    print(f"  R ts span: {min(u['r_ts'] for u in d['units'])} .. "
          f"{max(u['r_ts'] for u in d['units'])}")
    if a.write:
        import datetime as dt
        d["built_utc"] = dt.datetime.now(dt.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        OUT.write_text(json.dumps(d, indent=1) + "\n")
        print(f"\nwrote {OUT}  ({OUT.stat().st_size} bytes)  built_utc "
              f"{d['built_utc']}")
        print("  sha256", hashlib.sha256(OUT.read_bytes()).hexdigest())
    else:
        print("\n(not written; pass --write)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
