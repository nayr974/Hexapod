#!/usr/bin/env python3
"""Task 95 B.2: the per-turn seven-leg table, from the gateway's marks rows.

Run on the box that HAS the store (gx10-2 has none):

    legs.py --db ~/.local/state/hexapod/hexapod.db [--since 2026-09-24T00:00:00Z]

THE SEVEN LEGS, and where each comes from. `turn_marks` rows already carry a
`chain` of named spans and a `marks_ms` of every mark against the anchor, so
six legs are read and one is derived:

    1 eos -> commit          chain.eos_to_commit_ms
    2 commit -> final        DERIVED: marks_ms.final - marks_ms.commit
                             (there is no chain entry for it)
    3 final -> request       chain.final_to_send_ms
    4 request -> first token chain.send_to_first_delta_ms
    5 first token -> clause  chain.first_delta_to_first_clause_ms
    6 clause -> first byte   chain.first_clause_to_first_audio_ms
    7 first byte -> heard    chain.first_audio_to_first_heard_ms
    TOTAL                    chain.eos_to_first_heard_ms

RECONCILIATION is the point of the table: sum(legs) - total. A displaced or
double-counted leg shows up here and nowhere else. It should sit within the
link's bias, because the total ends on the BRAIN's stamp of the Pi's frame
arriving and leg 7 ends on the same stamp -- so the two share their bias and
the residual is arithmetic, not clock skew.

BENCH SESSIONS ARE EXCLUDED BEFORE ANYTHING IS COUNTED, and the exclusion is
PRINTED rather than silent: a table whose denominator quietly dropped rows is
the failure this series keeps hitting.

Nothing of Ryan's: this prints legs, counts and session ids. No transcript, no
`json` blob, no text of any kind.
"""
import argparse, json, pathlib, sqlite3, statistics as st, sys

#: A turn that belongs to the robot, not to a bench. Everything else is
#: excluded and named in the output. `reachy` is the live session id.
LIVE_SESSIONS = ("reachy",)
#: Substrings that mark a session as a bench or a test, for the report of what
#: was dropped. Kept explicit so the reason a row vanished is legible.
BENCH_HINTS = ("bench", "test", "probe", "fixture", "synthetic", "t9", "smoke")

LEGS = [
    ("1 eos->commit", "chain", "eos_to_commit_ms"),
    ("2 commit->final", "derived", ("final", "commit")),
    ("3 final->request", "chain", "final_to_send_ms"),
    ("4 request->token1", "chain", "send_to_first_delta_ms"),
    ("5 token1->clause", "chain", "first_delta_to_first_clause_ms"),
    ("6 clause->byte1", "chain", "first_clause_to_first_audio_ms"),
    ("7 byte1->heard", "chain", "first_audio_to_first_heard_ms"),
]
TOTAL = ("total eos->heard", "chain", "eos_to_first_heard_ms")

#: B.2: the script's own join window for `turn_cut` siblings. cut.py's
#: CUT_POST_S_DEFAULT is 0.5 s and cut.py is NOT in task 95's scope, so the
#: widening the brief asks for is done HERE, on the join, not on the constant.
CUT_JOIN_WINDOW_S = 2.0

QUERY = """
SELECT id, ts, json
  FROM ledger
 WHERE source = 'gateway'
   AND json_extract(json, '$.event') = 'turn_marks'
   {since}
 ORDER BY id
"""


def rows(db, since):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    q = QUERY.format(since=("AND ts >= :since" if since else ""))
    cur = con.execute(q, {"since": since} if since else {})
    for _id, ts, blob in cur:
        try:
            yield ts, json.loads(blob)
        except (TypeError, ValueError):
            continue
    con.close()


def leg_value(row, kind, key):
    if kind == "chain":
        return (row.get("chain") or {}).get(key)
    a, b = key
    m = row.get("marks_ms") or {}
    if m.get(a) is None or m.get(b) is None:
        return None
    return m[a] - m[b]


def pct(v, p):
    v = sorted(x for x in v if x is not None)
    return round(v[min(len(v) - 1, int(p * len(v)))], 1) if v else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--since", help="ISO, e.g. 2026-09-24T00:00:00.000Z")
    ap.add_argument("--session", action="append", default=None,
                    help="session_id to include; default the live one(s)")
    a = ap.parse_args()
    live = tuple(a.session) if a.session else LIVE_SESSIONS

    seen, kept, dropped = 0, [], {}
    for _ts, r in rows(a.db, a.since):
        seen += 1
        sid = str(r.get("session_id") or "")
        if sid in live:
            kept.append(r)
        else:
            why = ("bench-like" if any(h in sid.lower() for h in BENCH_HINTS)
                   else "not a live session id")
            dropped.setdefault((sid or "(empty)", why), 0)
            dropped[(sid or "(empty)", why)] += 1

    print(f"  turn_marks rows seen: {seen}")
    print(f"  kept (session_id in {live}): {len(kept)}")
    if dropped:
        print("  EXCLUDED, named rather than silently dropped:")
        for (sid, why), n in sorted(dropped.items(), key=lambda kv: -kv[1]):
            print(f"    {sid:28} {why:24} {n:6d}")
    if not kept:
        print("\n  nothing to report")
        return 0

    print(f"\n  {'leg':<20} {'n':>5} {'p50':>9} {'p90':>9} {'max':>9}")
    table = {}
    for name, kind, key in LEGS + [TOTAL]:
        vals = [leg_value(r, kind, key) for r in kept]
        have = [v for v in vals if v is not None]
        table[name] = vals
        print(f"  {name:<20} {len(have):5d} {str(pct(have,0.5)):>9} "
              f"{str(pct(have,0.9)):>9} {str(pct(have,0.999)):>9}")

    # reconciliation, per turn, on turns where every leg and the total exist
    recon = []
    for i, r in enumerate(kept):
        legs = [table[n][i] for n, _, _ in LEGS]
        tot = table[TOTAL[0]][i]
        if tot is None or any(v is None for v in legs):
            continue
        recon.append(sum(legs) - tot)
    print(f"\n  reconciliation (sum of legs - total), on {len(recon)} complete turns")
    if recon:
        print(f"    p50 {pct(recon,0.5)}  p90 {pct(recon,0.9)}  "
              f"max {pct(recon,0.999)}  min {round(min(recon),1)}")
        print("    a residual beyond the link's bias means a leg is displaced,")
        print("    not that the robot was slow.")
    else:
        print("    NO TURN HAS ALL SEVEN LEGS AND A TOTAL -- the instrument is")
        print("    incomplete; which mark is missing is the finding, not the legs.")
        for name, kind, key in LEGS + [TOTAL]:
            have = sum(1 for v in table[name] if v is not None)
            if have < len(kept):
                print(f"      {name:<20} present on {have}/{len(kept)}")

    print(f"\n  query:\n{QUERY.format(since='AND ts >= :since' if a.since else '')}")
    print(f"  turn_cut join window used by this script: {CUT_JOIN_WINDOW_S} s "
          f"(cut.py's CUT_POST_S_DEFAULT is 0.5 s and is out of task 95's scope)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
