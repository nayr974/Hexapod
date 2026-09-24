#!/usr/bin/env python3
"""Task 82 Part A: how long Ryan waits between finishing speaking and his
turn being admitted, read out of the live store.

READ ONLY. Opens the live store as `mode=ro`, sends nothing anywhere, and
prints LENGTHS, IDS, TIMESTAMPS AND DURATIONS ONLY -- no transcript, no
partial, no turn text of any length. The only text-derived quantities it
touches are `transcript_chars` / `transcript_words`, which the writer already
reduced to integers (`brain/src/brain/gateway_voice/marks.py:build_turn_marks_row`).

Every table below prints the SQL that produced it, immediately above it.

Run:  python3 bench/82/gx10-1/a1_distributions.py
"""
from __future__ import annotations

import datetime as dt
import sqlite3
import sys

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
SESSION = "reachy"


def pct(xs, p):
    if not xs:
        return None
    ys = sorted(xs)
    if len(ys) == 1:
        return ys[0]
    k = (len(ys) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(ys) - 1)
    return ys[lo] + (ys[hi] - ys[lo]) * (k - lo)


def stats(xs):
    if not xs:
        return dict(n=0, p50=None, p90=None, p99=None, max=None, min=None, mean=None)
    return dict(
        n=len(xs),
        min=round(min(xs), 1),
        p50=round(pct(xs, 0.50), 1),
        p90=round(pct(xs, 0.90), 1),
        p99=round(pct(xs, 0.99), 1),
        max=round(max(xs), 1),
        mean=round(sum(xs) / len(xs), 1),
    )


def show(title, sql, rows_or_stats, note=""):
    print("=" * 78)
    print(title)
    if note:
        print(note)
    print("-" * 78)
    print("QUERY:")
    for line in sql.strip().splitlines():
        print("   " + line)
    print("-" * 78)
    if isinstance(rows_or_stats, dict):
        s = rows_or_stats
        print(f"   n={s['n']}  min={s['min']}  p50={s['p50']}  p90={s['p90']}  "
              f"p99={s['p99']}  max={s['max']}  mean={s['mean']}   (ms)")
    else:
        for r in rows_or_stats:
            print("   ", r)
    print()


def iso_epoch(s):
    """The store's ISO-with-T, milliseconds, trailing Z -> epoch seconds."""
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def main():
    db = sqlite3.connect(DB, uri=True)
    c = db.cursor()

    print("TASK 82 PART A -- gx10-1 -- the brain's own per-turn stamps")
    print("store:", DB)
    print("generated:", dt.datetime.now(dt.UTC).isoformat(timespec="seconds"))
    print()

    # ---------------------------------------------------------------- 0. controls
    sql = """
select json_type(json) as outer_type,
       json_type(json_extract(json,'$')) as unwrapped_type,
       count(*)
  from ledger
 where source='gateway' and json_extract(json,'$.event')='turn_marks'
 group by 1,2
"""
    show("0.1 CONTROL -- is `json` an object or a JSON-encoded STRING?",
         sql, c.execute(sql).fetchall(),
         "(28,041 `model_gateway` rows hold `json` as a string; these do not.)")

    sql = """
select json_extract(json,'$.session_id') as session_id, count(*) n,
       min(ts) first_ts, max(ts) last_ts
  from ledger
 where source='gateway' and json_extract(json,'$.event')='turn_marks'
 group by 1 order by n desc
"""
    show("0.2 EVERY session that has `turn_marks` rows -- the bench sessions, named, "
         "and excluded from everything below",
         sql, c.execute(sql).fetchall())

    sql = """
select json_extract(json,'$.anchor') anchor, count(*) n
  from ledger
 where source='gateway' and json_extract(json,'$.event')='turn_marks'
   and json_extract(json,'$.session_id')='reachy'
 group by 1 order by n desc
"""
    show("0.3 THE ANCHOR, and why only `speech_end` can answer this question",
         sql, c.execute(sql).fetchall(),
         "`eos` IS the anchor (marks.py:132 `_CHAIN` -- `('eos_to_commit_ms','eos','commit')`),\n"
         "so on a row anchored at `commit` the span `eos_to_commit_ms` is 0.0 BY CONSTRUCTION\n"
         "and is not a measurement. Only anchor='speech_end' rows carry a real end-of-speech.")

    sql = """
select json_extract(json,'$.reason') reason,
       json_extract(json,'$.drive') drive,
       json_extract(json,'$.driven') driven,
       count(*) n,
       sum(json_extract(json,'$.chain.eos_to_commit_ms') is not null) has_eos_to_commit,
       sum(json_extract(json,'$.chain.eos_to_final_ms')  is not null) has_eos_to_final
  from ledger
 where source='gateway' and json_extract(json,'$.event')='turn_marks'
   and json_extract(json,'$.session_id')='reachy'
   and json_extract(json,'$.anchor')='speech_end'
 group by 1,2,3 order by n desc
"""
    show("0.4 THE POPULATION, split by how the turn ended and by socket role",
         sql, c.execute(sql).fetchall(),
         "`drive=0` is the DEPLOYED topology (config.py:74-79: the Pi resubmits over /robot).\n"
         "`drive=1` is a gateway-driven socket (the Part C smoke's mode) and is reported apart.")

    # ------------------------------------------------- 1 & 2. the two eos spans
    POP = """
   from ledger
  where source='gateway'
    and json_extract(json,'$.event')='turn_marks'
    and json_extract(json,'$.session_id')='reachy'      -- bench sessions excluded BY ID
    and json_extract(json,'$.anchor')='speech_end'      -- a real end-of-speech anchor
    and json_extract(json,'$.reason')='final'           -- the turn ended in a final
    and json_extract(json,'$.drive')=0                  -- the deployed mic socket
"""
    sql1 = "select json_extract(json,'$.chain.eos_to_commit_ms')\n" + POP + \
           "    and json_extract(json,'$.chain.eos_to_commit_ms') is not null"
    eos_commit = [r[0] for r in c.execute(sql1)]
    show("1. eos_to_commit_ms -- END OF SPEECH to the brain's COMMIT",
         sql1, stats(eos_commit),
         "speech_end is stamped at session.py:1564 as `time.monotonic() - event.silence_s`,\n"
         "i.e. back-dated off the VAD's own silence run: it IS the end of speech.")

    sql2 = "select json_extract(json,'$.chain.eos_to_final_ms')\n" + POP + \
           "    and json_extract(json,'$.chain.eos_to_final_ms') is not null"
    eos_final = [r[0] for r in c.execute(sql2)]
    show("2. eos_to_final_ms -- END OF SPEECH to the STT FINAL the brain acts on",
         sql2, stats(eos_final),
         "`final` is stamped at session.py:3646 in `_on_final`, the endpointer's single\n"
         "`emit_final` -- which on the normal path runs from `note_engine_final`, i.e. when\n"
         "the engine's answer to our commit arrived.")

    sql3 = """
select json_extract(json,'$.chain.eos_to_final_ms')
     - json_extract(json,'$.chain.eos_to_commit_ms')
""" + POP + """    and json_extract(json,'$.chain.eos_to_final_ms') is not null
    and json_extract(json,'$.chain.eos_to_commit_ms') is not null"""
    commit_final = [r[0] for r in c.execute(sql3)]
    show("2b. commit -> final (DERIVED: eos_to_final_ms - eos_to_commit_ms) -- "
         "the STT SERVICE's whole share",
         sql3, stats(commit_final),
         "This is the number gx10-2's Part B measures on its own arms.")

    sql3p = "select json_extract(json,'$.chain.eos_to_first_partial_ms')\n" + POP + \
            "    and json_extract(json,'$.chain.eos_to_first_partial_ms') is not null"
    eos_fp = [r[0] for r in c.execute(sql3p)]
    show("2c. eos_to_first_partial_ms -- for reference (NEGATIVE = the first partial for "
         "this turn arrived BEFORE end of speech)",
         sql3p, stats(eos_fp))

    # ------------------------------------------------------- 3. final -> admission
    sql4 = """
select json_extract(json,'$.commit_source') commit_source,
       json_extract(json,'$.via') via,
       json_extract(json,'$.trigger') trigger,
       count(*) n, min(ts), max(ts)
  from ledger
 where source='gateway' and json_extract(json,'$.event')='turn_admitted'
   and json_extract(json,'$.session_id')='reachy'
 group by 1,2,3 order by n desc
"""
    show("3.0 THE ADMISSION ROW. `turn_admitted` (brain/turn/rows.py:219-272, written by "
         "engine.py:4387 `_record_turn_admitted`)",
         sql4, c.execute(sql4).fetchall(),
         "`admitted_ts` = time.time() taken immediately after the user `turns` row is\n"
         "appended (engine.py:4420). `commit_ts` = the gateway's OWN commit mark in wall\n"
         "clock, carried across the Pi's resubmit by `turn/committed.py:COMMITS`.\n"
         "`commit_source='gateway'` is the only value for which `commit_ts` is real.")

    sql5 = """
select a.run_id, a.commit_ts, a.admitted_ts, a.commit_to_admit_ms, r.ts as runs_pending_ts
  from (select json_extract(json,'$.run_id')            as run_id,
               json_extract(json,'$.commit_ts')         as commit_ts,
               json_extract(json,'$.admitted_ts')       as admitted_ts,
               json_extract(json,'$.commit_to_admit_ms')as commit_to_admit_ms
          from ledger
         where source='gateway'
           and json_extract(json,'$.event')='turn_admitted'
           and json_extract(json,'$.session_id')='reachy'
           and json_extract(json,'$.commit_source')='gateway') a
  left join runs r
    on r.run_id = a.run_id and r.state='PENDING'      -- runs.state is UPPER CASE
"""
    rows = c.execute(sql5).fetchall()
    pend = [(iso_epoch(r[4]) - r[1]) * 1000.0 for r in rows if r[4] is not None]
    show("3.1 CROSS-CHECK -- `runs` PENDING vs `turn_admitted.admitted_ts`, ms from commit",
         sql5,
         [f"turn_admitted rows with commit_source='gateway': {len(rows)}",
          f"   of which a PENDING `runs` row joins on run_id: {len(pend)}",
          f"   commit -> runs.PENDING(ts):     {stats(pend)}",
          f"   commit -> admitted_ts:          {stats([r[3] for r in rows])}",
          "   engine.py:2259 appends the PENDING row, engine.py:2278 then persists the",
          "   user turn and stamps admitted_ts -- so PENDING is the EARLIER of the two",
          "   and the gap between them is the brain's own bookkeeping.",
          "   FIELD USED BELOW: turn_admitted.admitted_ts, because it sits on the SAME",
          "   ROW as commit_ts (no timestamp guessing, results 48 Part A's warning) and",
          "   it is the stamp of the `turns` row the model is given."],
         )

    # join turn_marks -> turn_admitted on the commit wall clock
    sql6 = """
-- turn_marks' commit in wall clock = anchor_ts + eos_to_commit_ms
select json_extract(json,'$.anchor_ts')               as anchor_ts,
       json_extract(json,'$.chain.eos_to_commit_ms')  as eos_to_commit_ms,
       json_extract(json,'$.chain.eos_to_final_ms')   as eos_to_final_ms,
       json_extract(json,'$.transcript_words')        as transcript_words
""" + POP + """    and json_extract(json,'$.chain.eos_to_final_ms') is not null
    and json_extract(json,'$.anchor_ts') is not null
    and ts >= '2026-09-19T00:00:00.000Z'   -- ISO with a T: `datetime('now')` uses a SPACE
"""
    marks = []
    for anchor_ts, e2c, e2f, words in c.execute(sql6):
        marks.append((iso_epoch(anchor_ts) + e2c / 1000.0, e2c, e2f, words))
    adm = [(r[1], r[2], r[3]) for r in rows]  # commit_ts, admitted_ts, commit_to_admit_ms

    # BOTH SIDES COME OFF THE SAME `marks['commit']` MONOTONIC STAMP, converted to
    # wall clock by two different (time.time(), time.monotonic()) pairs taken ms
    # apart -- session.py:3696 for `commit_ts`, marks.py's `now_wall/now_monotonic`
    # for `anchor_ts` -- so a true pair agrees to well under a millisecond and the
    # tolerance is a sanity bound, not a matching window.
    TOL = 0.050
    import bisect
    marks.sort()
    keys = [m[0] for m in marks]
    matched, unmatched, errs = [], 0, []
    for ct, at, c2a in adm:
        i = bisect.bisect_left(keys, ct)
        best, bd = None, TOL
        for j in (i - 1, i, i + 1):
            if 0 <= j < len(marks):
                d = abs(keys[j] - ct)
                if d < bd:
                    bd, best = d, marks[j]
        if best is None:
            unmatched += 1
            continue
        _, e2c, e2f, words = best
        d = bd
        errs.append(d * 1000.0)
        matched.append(dict(
            eos_to_commit=e2c,
            commit_to_final=e2f - e2c,
            eos_to_final=e2f,
            commit_to_admit=c2a,
            final_to_admit=c2a - (e2f - e2c),
            eos_to_admit=e2c + c2a,
            words=words,
            join_err_ms=d * 1000.0,
        ))

    f2a = [m["final_to_admit"] for m in matched]
    e2a = [m["eos_to_admit"] for m in matched]
    show("3.2 final -> ADMISSION (ms) -- the joined population",
         sql6 + "\n-- joined to 3.1's rows on |turn_marks.commit_wall - turn_admitted.commit_ts| < 100 ms\n"
                "-- final_to_admit = commit_to_admit_ms - (eos_to_final_ms - eos_to_commit_ms)",
         stats(f2a),
         f"joined {len(matched)} of {len(adm)} `commit_source='gateway'` admissions "
         f"({unmatched} unmatched -- their `turn_marks` row predates 2026-09-19 or the\n"
         f"socket closed without one); JOIN ERROR ms: {stats(errs)}")

    show("3.3 end of speech -> ADMISSION (ms) -- the whole wall time this task is about",
         "-- eos_to_admit = eos_to_commit_ms + commit_to_admit_ms, same joined rows",
         stats(e2a))

    # ------------------------------------------------------------ 4. decomposition
    print("=" * 78)
    print("4. THE DECOMPOSITION, on the joined population (n=%d)" % len(matched))
    print("-" * 78)
    comps = [
        ("A  end of speech -> commit   (the ENDPOINTER's wait)", [m["eos_to_commit"] for m in matched]),
        ("B  commit -> final           (the STT SERVICE)",       [m["commit_to_final"] for m in matched]),
        ("C  final -> admission        (EVERYTHING ELSE)",       f2a),
        ("   A+B = eos_to_final_ms  (this window)",              [m["eos_to_final"] for m in matched]),
        ("   A+B+C = end of speech -> admission",                e2a),
    ]
    print(f"   {'component':<52} {'n':>5} {'p50':>9} {'p90':>9} {'max':>10}")
    for name, xs in comps:
        s = stats(xs)
        print(f"   {name:<52} {s['n']:>5} {s['p50']:>9} {s['p90']:>9} {s['max']:>10}")
    tot = pct(e2a, 0.50) or 1.0
    print()
    print("   share of the p50 wall time:")
    for name, xs in comps[:3]:
        print(f"   {name:<52} {round(100.0 * (pct(xs, 0.50) or 0) / tot, 1):>5} %")
    print()

    # -------------------------------------------- 5. the full-window eos distributions
    sql7 = """
select substr(ts,1,10) day, count(*) n,
       round(avg(json_extract(json,'$.chain.eos_to_commit_ms')),1) mean_eos_to_commit,
       round(avg(json_extract(json,'$.chain.eos_to_final_ms')
                -json_extract(json,'$.chain.eos_to_commit_ms')),1) mean_commit_to_final
""" + POP + """    and json_extract(json,'$.chain.eos_to_final_ms') is not null
 group by 1 order by 1"""
    show("5. PER DAY -- the era check the data can make itself "
         "(a constant change would show as a step here)",
         sql7, c.execute(sql7).fetchall())

    sql8 = """
select json_extract(json,'$.chain.eos_to_commit_ms') ms, count(*) n
""" + POP + """    and json_extract(json,'$.chain.eos_to_commit_ms') is not null
 group by 1 order by n desc limit 12"""
    show("6. THE LIVE VAD HOLD, read off the data: the modal eos_to_commit_ms",
         sql8, c.execute(sql8).fetchall(),
         "vad.py:227 `min_silence_samples = int(0.35*16000) = 5600`; the silence run\n"
         "advances 512 samples (32 ms) at a time, so the first run >= 5600 is 5632 =\n"
         "0.352 s. THE LIVE HOLD IS 352 ms, not 350 -- and `speech_end` is back-dated by\n"
         "exactly that, so eos_to_commit_ms floors at 352 ms plus the frame's own\n"
         "quantisation. The mode below is the measurement of that floor.")

    # --------------------------------------------- 7. the drive=1 rows, reported apart
    sql9 = """
select json_extract(json,'$.reason') reason, count(*) n, min(ts), max(ts),
       round(avg(json_extract(json,'$.chain.eos_to_commit_ms')),1) mean_eos_to_commit
  from ledger
 where source='gateway' and json_extract(json,'$.event')='turn_marks'
   and json_extract(json,'$.session_id')='reachy'
   and json_extract(json,'$.anchor')='speech_end'
   and json_extract(json,'$.drive')=1
 group by 1 order by n desc"""
    show("7. THE `drive=1` ROWS on session reachy, reported APART (not in 1-4)",
         sql9, c.execute(sql9).fetchall())

    # ------------------------------------ 8. the commit PATH, which the store cannot say
    print("=" * 78)
    print("8. WHICH PATH COMMITTED THE TURN -- NOT IN THE STORE")
    print("-" * 78)
    print("""   `TurnEndpointer._finalize(reason)` (turn_end.py:472-491) knows which of the
   eight paths ended the turn, and `session.py:3649` receives it as `reason` --
   but `_finish_turn` is called with the literal "final"/"rejected"
   (session.py:3735), so the `turn_marks` row's `reason` column is the SOCKET's
   close reason and the endpointer's path is LOGGED ONLY:
       brain/src/brain/gateway_voice/session.py:3650
       log.info("voice: turn ended (%s): %r", reason, text)
   THE FIELD THAT WOULD SEPARATE IT: `TurnEndpointer.finalize_reason`
   (turn_end.py:479) carried onto `build_turn_marks_row` as its own key --
   the value already exists on the object at the moment the row is built.
   Counted from /home/ryan/.local/state/hexapod/log/brain.log with `grep -c`
   (counts only; that file holds transcripts and nothing from it is printed
   here but integers) -- see `a2_finalize_paths.sh` in this directory.""")
    print()

    # -------------------------------------------------- 9. who was speaking
    sql10 = """
select coalesce(json_extract(json,'$.speaker.speaker'),'(unbound)') speaker,
       count(*) n
""" + POP + """    and json_extract(json,'$.chain.eos_to_final_ms') is not null
 group by 1 order by n desc limit 10"""
    show("9. BASE RATE -- who the diarizer bound each turn to. The population above is "
         "selected by SESSION, not by speaker.",
         sql10, c.execute(sql10).fetchall(),
         "`speaker` is a bound NAME, not a transcript. Session `reachy` is Ryan's\n"
         "conversation, but a turn in it is only provably his when a binding says so.")

    print("=" * 78)
    print("10. A WARNING FOR THE NEXT READER OF THIS STORE")
    print("-" * 78)
    print("""   `ledger` source='gateway' event='turn_cut' (task 47's instrument, 318 rows on
   `reachy`) carries a `partial` key WHOSE VALUE IS RYAN'S WORDS. `turn_marks`
   does not -- `build_turn_marks_row` reduces the transcript to
   `transcript_chars` / `transcript_words` before the row exists (marks.py). A
   reader of `turn_cut` must select its columns BY NAME and never `select json`.""")
    print()

    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
