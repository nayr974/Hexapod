#!/usr/bin/env python3
"""Task 113 Part A.3: numbers on Ryan's two options. Read-only, no restart.

Part A found that the churn is a matching-SURFACE failure: 360 of 384 pids in
the 486 within-visit key pairs hold no durable prototype, because the bank only
opens past `ANON_WAKE_DWELL_S` 20 s of dwell AND while the track is attentive,
and the only other matching surface (`Person.evidence`) dies `PROV_TTL_S` 10 s
after the visit. Part B is therefore a decision about WHEN a face is banked, it
has a privacy dimension, and it is Ryan's. He is choosing between:

  OPTION 1, BANK SOONER      -- more faces kept on disk, for longer.
  OPTION 2, HOLD THE EVIDENCE LONGER -- nothing extra persisted; a transient
                                set lives in memory for longer.

This puts numbers on both, over the SAME 486 pairs Part A measured, with the
same visit construction (imported from `churn_pairs`, not re-written).

FOR OPTION 1: the predecessor's dwell at the moment of its LAST SIGHTING, and
the fraction of pairs whose predecessor would have cleared a dwell floor of 5,
10, 15 and 20 s.

FOR OPTION 2: how long after the predecessor's LAST SIGHTING the successor's
FIRST SIGHTING happened -- 30, 60, 120, 300 s -- which is how long an in-memory
hold would have to be to catch the same pair.

THE WHOLE MEASUREMENT RESTS ON ONE RECONSTRUCTION, SO IT IS STATED AND DRIVEN.
Neither "last sighting" nor "dwell" is recorded in this store. What IS recorded
is `person.leave.present_s`, and Part A established that `person.leave` fires a
FLOOR of 42 s after the last sighting: `PeopleModel._maybe_leave`
(`people.py:788-806`) needs `age > PERSON_TTL_S` 30.0 (`persistence.py:179`)
AND `persistence < PERSON_FORGET_TH` 0.05 (`persistence.py:186`), then holds
`PERSON_LEAVE_HOLD_S` 12.0 (`people.py:141`). Persistence is SET to 1.0 on each
sighting (`persistence.sight_person`) and decays LINEARLY by `dt/ttl`
(`persistence.decay`), so it crosses 0.05 at age 28.5 s and the `age > 30`
clause is the binding one -- the lag is 42 s for EVERY entity, not a range.

    last_sighting = leave_ts - 42.0
    first_seen    = leave_ts - present_s     (the entity's own first sighting)
    dwell_upper   = present_s - 42.0

Two independent confirmations, in the log:
  * MIN(present_s) over all 933 `person.leave` rows is 42.001 -- an entity
    sighted exactly once has first_seen == last_sighting, so its `present_s`
    IS the lag, and 0 of 933 rows fall below 42.
  * the fixture drives a track whose last `observe` is at a known instant and
    checks the writer's own leave lands 42 s later and that `present_s` equals
    `leave_ts - first_seen`.

`dwell_upper` is an UPPER BOUND on the ledger's continuous dwell, not the dwell
itself: `Person.dwell_s` restarts whenever the gap since the last assignment
exceeds `DWELL_CONTINUOUS_GAP_S` 5.0 (`persons.py:163`, restarted in
`Person.touch`), while the room-model entity survives misses up to
`PERSON_TTL_S` 30 s without leaving. Nothing records intra-episode misses, so
the bound cannot be tightened from history. It is the OPTIMISTIC direction for
option 1, which is the honest way round: a floor that the bound says would not
have helped, certainly would not have.

RUN BY ITS AUTHOR on gx10-1. Output: `bank_floors.log`, `bank_floors.tsv`.

    /home/ryan/Repos/Hexapod/.venv/bin/python bench/113/gx10-1/bank_floors.py
    /home/ryan/Repos/Hexapod/.venv/bin/python bench/113/gx10-1/bank_floors.py --selfcheck
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path("/home/ryan/Repos/Hexapod")
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "perception" / "src"))
sys.path.insert(0, str(REPO / "brain" / "src"))

import churn_pairs as CP  # noqa: E402  -- the SAME visit construction, imported

DB_URI = CP.DB_URI

# ---- the gate, read from source, both clauses ------------------------------
# `bank_is_open(person, *, attentive, now)` at persons.py:186, whose whole body
# is one line at persons.py:214:
#     return bool(attentive) and person.dwell_s(now) >= ANON_WAKE_DWELL_S
# so the gate is a CONJUNCTION and both halves are read here:
ANON_WAKE_DWELL_S = 20.0        # persons.py:175
DWELL_CONTINUOUS_GAP_S = 5.0    # persons.py:163, applied in Person.touch :396
PROV_TTL_S = 10.0               # persons.py:143, the evidence horizon
# `attentive` is the TRACK's flag, decided in `Track._update_attention`
# (track.py:779-789): the MEDIAN yaw ratio over `ATTENTION_WINDOW_S` against
# `ATTENTION_YAW_MAX` with `ATTENTION_YAW_HYST` added while already attentive,
# needing `ATTENTION_MIN_SAMPLES` samples. It reaches the ledger as
# `Observation.attentive` (persons.py:289), filled from `track.attentive` at
# people.py:1132, and is read in `bank_is_open` and nowhere else (:689).
ATTENTION_YAW_MAX = 0.35        # track.py:145
ATTENTION_YAW_HYST = 0.12       # track.py:150
ATTENTION_WINDOW_S = 1.5        # track.py:157
ATTENTION_MIN_SAMPLES = 2       # track.py:162

LEAVE_LAG_S = CP.LEAVE_LAG_FLOOR_S           # 42.0 = 30.0 + 12.0
DWELL_FLOORS = (5.0, 10.0, 15.0, 20.0)       # the ruling's four
#: The ruling's four, with the CURRENT horizon (PROV_TTL_S 10) added in front
#: as the baseline: without it the table cannot say what a longer hold would
#: BUY, only what it would cover, and everything at or under 10 s is already
#: covered today.
RESIGHT_BANDS = (10.0, 30.0, 60.0, 120.0, 300.0)

#: The only predicates that may drop a pair. Empty, as in Part A: the
#: population is the presence timeline and is never cleaned by value.
PAIR_EXCLUSIONS: tuple[str, ...] = ()


def p_factory(out):
    def p(*a):
        print(*a, file=out, flush=True)
    return p


# ======================================================================
# 1. the census: what is recordable, checked before anything is counted
# ======================================================================

def census(db, out) -> dict:
    p = p_factory(out)
    p("=" * 78)
    p("CENSUS A.3-1: IS ATTENTIVENESS RECOVERABLE FROM THIS STORE AT ALL?")
    p("  the gate is a CONJUNCTION -- persons.py:214, "
      "`bool(attentive) and person.dwell_s(now) >= ANON_WAKE_DWELL_S` -- so the")
    p("  `with the attentive clause` column needs a per-track attentive flag "
      "per moment.")
    found = {}
    for name in ("attentive", "yaw_ratio", "bank_withheld", "absorbs",
                 "banked_at", "dwell_s", "visit_start", "attention"):
        n = db.execute("SELECT COUNT(*) FROM ledger WHERE json LIKE ?",
                       (f"%{name}%",)).fetchone()[0]
        srcs = db.execute(
            "SELECT source, json_extract(json,'$.event'), COUNT(*) FROM ledger "
            "WHERE json LIKE ? GROUP BY 1,2 ORDER BY 3 DESC LIMIT 3",
            (f"%{name}%",)).fetchall()
        found[name] = n
        p(f"    substring {name!r:18s} in {n:7d} ledger rows   {srcs}")
    p("  and where the one 'attentive' hit actually sits: "
      "`$.stages.feed.face_fields[4]` on the boot row (`tick_started`, 60 rows "
      "all-time) -- it is a FIELD-NAME LIST, not a value. The field itself is "
      "published to `faces.json`, a RuntimeDirectory file rewritten every tick "
      "with no history.")
    p("  CONTROL, so the LIKE is not believed on its own: the per-event key "
      "census over the presence rows found no `attentive` key on any of them "
      "(Part A section 1), and `json_type(json,'$.attentive')` on the presence "
      f"rows -> {db.execute(chr(10).join([]) or '''SELECT json_type(json,'$.attentive'), COUNT(*) FROM ledger WHERE source='perception' AND json_extract(json,'$.event') IN ('person.enter','person.reappear','person.leave','person.identity_resolved') GROUP BY 1''').fetchall()}")
    p("  VERDICT: attentiveness is recorded NOWHERE durable. The "
      "`with the attentive clause` half of option 1's table is UNMEASURABLE "
      "from history for 486 of 486 pairs, and an unknown is reported as "
      "UNKNOWN and never as `not attentive`.")
    p("")
    p("CENSUS A.3-2: THE TWO COUNTERS THAT WOULD HAVE ANSWERED THIS DIRECTLY")
    p("  `AnonLedger.absorbs` and `.bank_withheld` (persons.py:572, :577, "
      "incremented at :690 and :693) are exactly 'the bank gate said yes' and "
      "'the bank gate said no'. They are in `AnonLedger.describe()` "
      "(persons.py:1238-1239) and:")
    for name in ("absorbs", "bank_withheld"):
        n = db.execute("SELECT COUNT(*) FROM ledger WHERE json LIKE ?",
                       (f"%{name}%",)).fetchone()[0]
        p(f"    ledger rows containing {name!r}: {n}")
    p("  control, that the LIKE reader works at all: a name that IS published, "
      "`wakes_withheld_labelled` -> %s rows" % db.execute(
          "SELECT COUNT(*) FROM ledger WHERE json LIKE "
          "'%wakes_withheld_labelled%'").fetchone()[0])
    p("  so the two counters have NO DURABLE SINK -- the in-memory-counter "
      "family of results 111 section 7.4 -- and the fractions below are "
      "reconstructed from the presence timeline instead.")
    p("")
    p("CENSUS A.3-3: `person.leave.present_s`, THE RECONSTRUCTION'S ONE INPUT")
    p("  typeof / count / min / max:")
    p("    %s" % (db.execute(
        "SELECT typeof(json_extract(json,'$.present_s')), COUNT(*), "
        "MIN(json_extract(json,'$.present_s')), "
        "MAX(json_extract(json,'$.present_s')) FROM ledger WHERE "
        "source='perception' AND json_extract(json,'$.event')='person.leave' "
        "GROUP BY 1").fetchall(),))
    p("  json_type control (a zero from a JSON accessor is checked with "
      "json_type, and an absent key is told from a present null):")
    p("    %s" % (db.execute(
        "SELECT json_type(json,'$.present_s'), COUNT(*) FROM ledger WHERE "
        "source='perception' AND json_extract(json,'$.event')='person.leave' "
        "GROUP BY 1").fetchall(),))
    p("  '' versus NULL control on the same field:")
    p("    %s" % (db.execute(
        "SELECT SUM(json_extract(json,'$.present_s') IS NULL), "
        "SUM(json_extract(json,'$.present_s') = ''), COUNT(*) FROM ledger "
        "WHERE source='perception' AND "
        "json_extract(json,'$.event')='person.leave'").fetchone(),))
    below = db.execute(
        "SELECT COUNT(*) FROM ledger WHERE source='perception' AND "
        "json_extract(json,'$.event')='person.leave' AND "
        "json_extract(json,'$.present_s') < ?", (LEAVE_LAG_S,)).fetchone()[0]
    total = db.execute(
        "SELECT COUNT(*) FROM ledger WHERE source='perception' AND "
        "json_extract(json,'$.event')='person.leave'").fetchone()[0]
    p(f"  present_s < {LEAVE_LAG_S:g} (which would make the reconstruction "
      f"negative): {below} of {total}  <-- the SECOND ROUTE to the 42 s lag: an")
    p("  entity sighted once has first_seen == last_sighting, so its present_s "
      "IS the lag, and the minimum over every leave row in the store is 42.001.")
    p("=" * 78)
    p("")
    return found


# ======================================================================
# 2. the reconstruction
# ======================================================================

def leaves_by_key(recs) -> dict:
    """`{key: [(ts, present_s)]}` in time order, from the presence rows."""
    out: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for r in recs:
        if r["ev"] != "person.leave":
            continue
        if r["present_s"] is None:
            continue
        out[r["key"]].append((CP.parse_ts(r["ts"]), float(r["present_s"])))
    for k in out:
        out[k].sort()
    return out


def first_leave_at_or_after(leaves, key, t):
    for ts, present in leaves.get(key, ()):
        if ts >= t:
            return ts, present
    return None, None


# ======================================================================
# 3. the run
# ======================================================================

def run(out, tsv_path: Path) -> int:
    p = p_factory(out)
    p(f"# task 113 Part A.3, gx10-1, run at {CP.iso(time.time())}")
    p(f"# store {CP.DB_PATH} opened {DB_URI}")
    p(f"# LEAVE_LAG_S {LEAVE_LAG_S:g}  DWELL_FLOORS {DWELL_FLOORS}  "
      f"RESIGHT_BANDS {RESIGHT_BANDS}  PAIR_EXCLUSIONS {PAIR_EXCLUSIONS!r}")
    p("# the gate, from source: persons.py:214 "
      "`bool(attentive) and person.dwell_s(now) >= ANON_WAKE_DWELL_S`; "
      f"ANON_WAKE_DWELL_S {ANON_WAKE_DWELL_S:g} (persons.py:175); "
      f"DWELL_CONTINUOUS_GAP_S {DWELL_CONTINUOUS_GAP_S:g} (persons.py:163); "
      f"PROV_TTL_S {PROV_TTL_S:g} (persons.py:143)")
    p("# attentive is decided in Track._update_attention (track.py:779-789), "
      f"median yaw over {ATTENTION_WINDOW_S:g}s vs {ATTENTION_YAW_MAX:g} "
      f"(+{ATTENTION_YAW_HYST:g} hysteresis), >= {ATTENTION_MIN_SAMPLES} "
      "samples; carried as Observation.attentive from people.py:1132 and read "
      "only at persons.py:689")
    p("")
    db = sqlite3.connect(DB_URI, uri=True)
    census(db, out)

    cols = ("id", "ts", "ev", "key", "pid", "identity", "was_key",
            "retired_from", "present_s", "away_s")
    recs = [dict(zip(cols, r)) for r in db.execute(CP.PRESENCE_SQL)]
    edges, episodes, by_key, edge_counts = CP.build(recs)
    leaves = leaves_by_key(recs)
    p(f"presence rows read: {len(recs)}  episodes {len(episodes)}  "
      f"keys with at least one leave carrying present_s: {len(leaves)}")
    now_max = max(CP.parse_ts(r["ts"]) for r in recs)
    win7 = now_max - 7 * 86400.0
    win14 = now_max - 14 * 86400.0
    allvisits = CP.visits_at(episodes, CP.GAP_S)
    p(f"visits at GAP_S {CP.GAP_S:g}: {len(allvisits)}; multi-key "
      f"{sum(1 for v in allvisits if len(v['keys']) > 1)}")

    # ---- the banks, for the current-world anchor ------------------------
    from perception.persons import AnonLedger
    from perception.persons_store import LedgerStore
    inner = CP.open_store()
    live = AnonLedger(now=time.monotonic())
    LedgerStore(CP.ReadOnlyStore(inner)).load(live, time.monotonic())
    allb = AnonLedger(now=time.monotonic())
    LedgerStore(CP.StateWithoutMerged(inner)).load(allb, time.monotonic())
    p(f"banks: live load {len(live.persons)} pids / "
      f"{sum(len(x.prototypes) for x in live.persons.values())} prototypes; "
      f"all-banks load {len(allb.persons)} / "
      f"{sum(len(x.prototypes) for x in allb.persons.values())}")
    p("")

    # `id:` keys are printed as `id:<n>` ordinals and never as a label. This
    # store holds exactly one (Part A section 2), so the ordinal is 1 -- and
    # that is ASSERTED rather than assumed, because a second labelled person
    # would otherwise be collapsed into the first one silently.
    id_keys = sorted({k for k, _s, _e in episodes if k.startswith("id:")})
    p(f"distinct id: keys in the presence timeline: {len(id_keys)} "
      f"(printed as id:<n>, never as a label)")
    assert len(id_keys) == 1, (
        f"{len(id_keys)} labelled keys: the id:<n> ordinal below would collapse "
        f"them; give each its own ordinal before trusting any per-key figure")
    id_ordinal = {id_keys[0]: 1}

    header = ("visit_id", "in_window_7d", "visit_start", "visit_keys", "pair_i",
              "key_a", "key_b", "prefix_a", "prefix_b", "pid_a", "pid_b",
              "a_last_event_kind", "a_last_event_ts", "a_leave_present_s",
              "a_first_seen", "a_last_sighting", "dwell_upper_s",
              "dwell_stamp_source",
              "b_first_enter", "b_leave_ts", "b_leave_present_s",
              "b_first_sighting", "b_sighting_source", "b_sight_before_visit",
              "resight_s", "resight_source", "resight_band", "option_class",
              "attentive_at_last_sighting",
              "protos_a", "a_pid_banked", "bankable_5", "bankable_10",
              "bankable_15", "bankable_20")
    rows = []
    for vi, v in enumerate(allvisits):
        if len(v["keys"]) < 2:
            continue
        order, firsts, lasts = CP.ordered_keys(v, by_key)
        for i in range(len(order) - 1):
            a, b = order[i], order[i + 1]
            t_a, kind_a, pid_a = lasts[a]
            t_b, pid_b = firsts[b]
            # --- the predecessor's dwell, from its TERMINATING leave --------
            if kind_a == "person.leave":
                # the leave that IS a's last event in this visit
                present_a = None
                for ts, pres in leaves.get(a, ()):
                    if abs(ts - t_a) < 1e-6:
                        present_a = pres
                        break
                if present_a is None:
                    dwell = None
                    first_seen_a = None
                    last_sight_a = None
                    src_a = "leave row not matched"
                else:
                    first_seen_a = t_a - present_a
                    last_sight_a = t_a - LEAVE_LAG_S
                    dwell = present_a - LEAVE_LAG_S
                    src_a = "person.leave.present_s minus the 42 s lag"
            else:
                present_a = None
                first_seen_a = None
                last_sight_a = None
                dwell = None
                src_a = f"UNKNOWN: a's last event in the visit is {kind_a}"
            # --- the successor's FIRST SIGHTING -----------------------------
            lts, lpres = first_leave_at_or_after(leaves, b, t_b)
            # THE LEAVE HAS TO BELONG TO THE EPISODE THE ENTER OPENED. An
            # entity's `first_seen` always precedes its own `person.enter` (the
            # enter fires after admission and, for an unknown, after rules 5's
            # 3 s hold), so a reconstruction that lands AFTER the enter is a
            # leave from a LATER episode and its `present_s` is measured from a
            # later `first_seen`. The first cut of this took the leave anyway
            # and produced an enter-minus-first-sighting lag of -83,618 s on
            # one pair -- 23 hours the wrong way -- which is what exposed it.
            # A stamp that fails its own ordering is refused, not adjusted.
            if lts is not None and (lts - lpres) <= t_b + 0.5:
                first_sight_b = lts - lpres
                src_b = "b's first leave at/after its enter, minus present_s"
            elif lts is not None:
                first_sight_b = t_b
                src_b = ("UPPER BOUND: b's enter (its next leave reconstructs "
                         "to AFTER the enter, so it is a later episode's)")
                lts = lpres = None
            else:
                first_sight_b = t_b
                src_b = "UPPER BOUND: b's enter (b never left in the record)"
            # --- sighting to sighting ---------------------------------------
            if last_sight_a is not None:
                resight = first_sight_b - last_sight_a
                rsrc = ("sighting to sighting (exact)"
                        if lts is not None else
                        "sighting to ENTER (upper bound on the interval)")
            else:
                resight = None
                rsrc = "UNKNOWN: a's last sighting is not recoverable"
            pa = allb.persons.get(pid_a) if pid_a else None
            rows.append({
                "visit_id": vi, "in_window_7d": int(v["start"] >= win7),
                "visit_start": CP.iso(v["start"]), "visit_keys": len(v["keys"]),
                "pair_i": i,
                "key_a": f"id:{id_ordinal[a]}" if a.startswith("id:") else a,
                "key_b": f"id:{id_ordinal[b]}" if b.startswith("id:") else b,
                "prefix_a": a.split(":")[0], "prefix_b": b.split(":")[0],
                "pid_a": pid_a or "", "pid_b": pid_b or "",
                "a_last_event_kind": kind_a, "a_last_event_ts": CP.iso(t_a),
                "a_leave_present_s": "" if present_a is None else round(present_a, 3),
                "a_first_seen": "" if first_seen_a is None else CP.iso(first_seen_a),
                "a_last_sighting": "" if last_sight_a is None else CP.iso(last_sight_a),
                "dwell_upper_s": "" if dwell is None else round(dwell, 3),
                "dwell_stamp_source": src_a,
                "b_first_enter": CP.iso(t_b),
                "b_leave_ts": "" if lts is None else CP.iso(lts),
                "b_leave_present_s": "" if lpres is None else round(lpres, 3),
                "b_first_sighting": CP.iso(first_sight_b),
                "b_sighting_source": src_b,
                # `PersonEntity.first_seen` is the TRACK's, and a rekey or a
                # merge INHERITS the older one (`people.py` keeps
                # `min(first_seen)`), so for a key that is a rekey of a
                # long-lived entity this stamp predates the visit and is not a
                # fresh appearance. Flagged rather than corrected: there is no
                # tighter durable stamp.
                "b_sight_before_visit": int(first_sight_b < v["start"]),
                "resight_s": "" if resight is None else round(resight, 3),
                "resight_source": rsrc,
                "resight_band": resight_band(resight),
                "option_class": option_class(resight),
                # NEVER reported as "not attentive": it is not recorded.
                "attentive_at_last_sighting": "UNKNOWN (not recorded)",
                "protos_a": len(pa.prototypes) if pa else 0,
                "a_pid_banked": int(bool(pa and pa.prototypes)),
                **{f"bankable_{int(f)}": ("" if dwell is None else int(dwell >= f))
                   for f in DWELL_FLOORS},
            })

    tsv_path.parent.mkdir(parents=True, exist_ok=True)
    with tsv_path.open("w", encoding="utf-8") as fh:
        fh.write("\t".join(header) + "\n")
        for r in rows:
            fh.write("\t".join(str(r.get(c, "")) for c in header) + "\n")
    p(f"per-pair table: {tsv_path} ({len(rows)} rows, {len(header)} columns)")
    p(f"  control, that this is Part A's population unchanged: Part A wrote 486 "
      f"pairs; this run built {len(rows)}")
    p("")
    report(rows, allb, live, by_key, out)
    return 0


def option_class(v) -> str:
    """Which option's mechanism could have bound on this pair.

    `AnonLedger._expire_evidence` (persons.py:921-931) drops a pid's evidence
    when `(now - person.last_seen) > PROV_TTL_S`, and `Person.touch` updates
    `last_seen` on every assignment -- so the matching surface is alive until
    10 s after the pid's last sighting. That makes the classes mechanical
    rather than a matter of taste:
    """
    if v is None:
        return "UNKNOWN (no last-sighting stamp)"
    if v <= 0.0:
        # The successor's first sighting PRECEDES the predecessor's last one.
        # The evidence was not merely alive, the pid was still being seen.
        return "A: surface was LIVE (concurrent)"
    if v <= PROV_TTL_S:
        return "B: surface alive under the CURRENT 10 s"
    if v <= max(RESIGHT_BANDS):
        return "C: a longer hold would reach it"
    return "D: past 300 s -- only a durable bank reaches it"


def resight_band(v) -> str:
    if v is None:
        return "UNKNOWN"
    if v <= 0.0:
        return "<=0 (still in sight)"
    for band in RESIGHT_BANDS:
        if v <= band:
            return f"<={int(band)}s"
    return ">300s"


def report(rows, allb, live, by_key, out) -> None:
    p = p_factory(out)
    n = len(rows)
    known = [r for r in rows if r["dwell_upper_s"] != ""]
    p("== OPTION 1, BANK SOONER: the predecessor's dwell at its last sighting ==")
    p(f"  dwell recoverable on {len(known)} of {n} pairs "
      f"({100*len(known)/n:.1f}%); UNKNOWN on {n-len(known)}, every one of them "
      f"because the predecessor's last event in the visit is not a "
      f"`person.leave` (so no `present_s` exists):")
    c = defaultdict(int)
    for r in rows:
        if r["dwell_upper_s"] == "":
            c[r["a_last_event_kind"]] += 1
    p(f"      {dict(sorted(c.items()))}")
    p(f"  ATTENTIVE at that moment: known on 0 of {n} pairs. Not recorded "
      f"anywhere durable (census A.3-1). Reported as UNKNOWN, never as "
      f"`not attentive`.")
    vals = sorted(float(r["dwell_upper_s"]) for r in known)
    if vals:
        def q(f):
            return round(vals[int(f * (len(vals) - 1))], 2)
        p(f"  dwell_upper_s over the {len(vals)} recoverable pairs: "
          f"min {vals[0]:.2f} p25 {q(.25)} p50 {q(.5)} p75 {q(.75)} "
          f"p90 {q(.9)} max {vals[-1]:.2f}")
    p("")
    p("  BANKABILITY BY FLOOR. `bank_is_open` is a CONJUNCTION, so the two "
      "columns are:")
    p("    WITHOUT the attentive clause -- computable, and an UPPER BOUND "
      "(dwell_upper is the entity's sighted span, >= the ledger's continuous "
      "dwell).")
    p("    WITH the attentive clause    -- UNMEASURABLE from history; it can "
      "only be <= the left column.")
    p(f"  {'floor':>7s} {'pairs >= floor':>16s} {'% of 486':>10s} "
      f"{'% of the recoverable':>22s} {'with attentive':>16s}")
    for f in DWELL_FLOORS:
        k = sum(1 for r in known if float(r["dwell_upper_s"]) >= f)
        p(f"  {f:7.0f} {k:16d} {100*k/n:9.1f}% {100*k/max(1,len(known)):21.1f}% "
          f"{'UNMEASURABLE':>16s}")
    p("")
    # ---- the same table per PID, because a bank is durable ---------------
    pid_dwell: dict[str, float] = {}
    for r in rows:
        if r["dwell_upper_s"] == "" or not r["pid_a"]:
            continue
        v = float(r["dwell_upper_s"])
        pid_dwell[r["pid_a"]] = max(pid_dwell.get(r["pid_a"], v), v)
    allpids = {r[k] for r in rows for k in ("pid_a", "pid_b") if r[k]}
    banked = {q2 for q2 in allpids
              if q2 in allb.persons and allb.persons[q2].prototypes}
    p("  PER PID, because a bank is DURABLE -- a pid that banks in one visit "
      "still holds it in the next. This is the view that maps onto Part A's "
      "'360 of 384 pids hold nothing'.")
    p(f"    pids in the pair table: {len(allpids)}; with a recoverable dwell as "
      f"a PREDECESSOR: {len(pid_dwell)}; holding a bank today: {len(banked)}")
    p(f"  {'floor':>7s} {'pids >= floor':>15s} {'% of 384':>10s}")
    for f in DWELL_FLOORS:
        k = sum(1 for v in pid_dwell.values() if v >= f)
        p(f"  {f:7.0f} {k:15d} {100*k/max(1,len(allpids)):9.1f}%")
    p("")
    p("  THE CURRENT-WORLD ANCHOR, which the ruling requires to reproduce.")
    k20 = sum(1 for v in pid_dwell.values() if v >= ANON_WAKE_DWELL_S)
    p(f"    20 s WITHOUT the attentive clause, per pid: {k20} of {len(allpids)}")
    p(f"    pids actually holding a bank today:        {len(banked)} of "
      f"{len(allpids)}  (Part A: 24 of 384, 360 holding nothing)")
    if k20 >= len(banked):
        p(f"    CONSISTENT: the 20 s upper bound ({k20}) is >= the observed "
          f"banked count ({len(banked)}), which is what a conjunction with an "
          f"unmeasured second clause must give. The gap of "
          f"{k20 - len(banked)} pids is the attentive clause plus the 14-day "
          f"TTL, retirement and the 0.6 absorb bar, and it is NOT separable "
          f"here.")
    else:
        p(f"    *** DISAGREEMENT: the 20 s upper bound ({k20}) is BELOW the "
          f"observed banked count ({len(banked)}). A conjunction cannot pass "
          f"more pids than its weaker clause. STOPPING on this rather than "
          f"reconciling it. ***")
    p("")
    p("== OPTION 2, HOLD THE EVIDENCE LONGER: last sighting to first sighting ==")
    kn = [r for r in rows if r["resight_s"] != ""]
    p(f"  recoverable on {len(kn)} of {n} pairs ({100*len(kn)/n:.1f}%); UNKNOWN "
      f"on {n-len(kn)} (a's last sighting not recoverable -- the same "
      f"non-leave predecessors as above).")
    srcs = defaultdict(int)
    for r in rows:
        srcs[r["resight_source"]] += 1
    p("  WHICH STAMP EACH PAIR USED:")
    for k2, v2 in sorted(srcs.items(), key=lambda kv: -kv[1]):
        p(f"      {v2:5d}  {k2}")
    bsrc = defaultdict(int)
    for r in rows:
        bsrc[r["b_sighting_source"]] += 1
    p("  and the successor's first-sighting stamp:")
    for k2, v2 in sorted(bsrc.items(), key=lambda kv: -kv[1]):
        p(f"      {v2:5d}  {k2}")
    p(f"  NOTE the current horizon for comparison: PROV_TTL_S "
      f"{PROV_TTL_S:g} s (persons.py:143).")
    bands = ["<=0 (still in sight)"] + [f"<={int(b)}s" for b in RESIGHT_BANDS] \
        + [">300s", "UNKNOWN"]
    cb = defaultdict(int)
    for r in rows:
        cb[r["resight_band"]] += 1
    p(f"  {'band':>22s} {'pairs':>7s} {'% of 486':>10s} "
      f"{'cumulative % of the recoverable':>32s}")
    cum = 0
    for b in bands:
        k = cb.get(b, 0)
        if b != "UNKNOWN":
            cum += k
        cumtxt = (f"{100*cum/max(1,len(kn)):.1f}%" if b != "UNKNOWN" else "-")
        p(f"  {b:>22s} {k:7d} {100*k/n:9.1f}% {cumtxt:>32s}")
    p("")
    p("== ARE THE TWO OPTIONS THE SAME PAIRS? ==")
    p("  FIRST, AND IT CHANGES THE WHOLE READING: for a pair whose surface was "
      "still ALIVE when the successor appeared, NEITHER option's mechanism was "
      "the binding constraint -- the ledger had a matchable face and minted a "
      "new key anyway. `_expire_evidence` (persons.py:921-931) drops evidence "
      f"only once `(now - person.last_seen) > PROV_TTL_S` {PROV_TTL_S:g} s, and "
      "`Person.touch` stamps `last_seen` on every assignment, so the class "
      "boundaries below are the mechanism's, not a choice of bins:")
    classes = ["A: surface was LIVE (concurrent)",
               "B: surface alive under the CURRENT 10 s",
               "C: a longer hold would reach it",
               "D: past 300 s -- only a durable bank reaches it",
               "UNKNOWN (no last-sighting stamp)"]
    cc = defaultdict(int)
    for r in rows:
        cc[r["option_class"]] += 1
    for c2 in classes:
        k = cc.get(c2, 0)
        p(f"      {k:5d}  {100*k/n:5.1f}%  {c2}")
    p("")
    p("  A SECOND ROUTE TO CLASS A, because a decisive number that agrees with "
      "a hypothesis is re-derived before it leaves the box. Part A computed the "
      "overlap class from a DIFFERENT successor stamp -- b's ENTER, corrected "
      "by the 42 s leave lag -- and read 126 of 486 overlapping. This run uses "
      "b's leave-derived FIRST SIGHTING, which is EARLIER than its enter by the "
      "admission floor, so it must find MORE overlaps, not fewer. Restricted to "
      "the same population (the pairs where both stamps exist):")
    both_stamped = [r for r in rows
                    if r["resight_s"] != ""
                    and r["b_sighting_source"].startswith("b's first leave")]
    by_enter = sum(1 for r in both_stamped
                   if (CP.parse_ts(r["b_first_enter"])
                       - CP.parse_ts(r["a_last_sighting"])) <= 0.0)
    by_sight = sum(1 for r in both_stamped if float(r["resight_s"]) <= 0.0)
    p(f"      pairs with both stamps: {len(both_stamped)}")
    p(f"      overlapping by b's ENTER (Part A's route):          {by_enter}")
    p(f"      overlapping by b's FIRST SIGHTING (this route):     {by_sight}")
    p(f"      the difference is {by_sight - by_enter} pairs and its sign is the "
      f"one the mechanism predicts (the enter lags the first sighting by the "
      f"admission floor: MINT_FRAMES 8 detections inside MINT_WINDOW_S 5.0 s, "
      f"then rules 5's 3.0 s unknown-enter hold).")
    assert by_sight >= by_enter, (by_sight, by_enter)
    lag = sorted(CP.parse_ts(r["b_first_enter"]) - CP.parse_ts(r["b_first_sighting"])
                 for r in both_stamped)
    if lag:
        def lq(f):
            return round(lag[int(f * (len(lag) - 1))], 2)
        p(f"      and the lag itself, MEASURED (b's enter minus b's first "
          f"sighting, n {len(lag)}): min {lag[0]:.2f} p25 {lq(.25)} "
          f"p50 {lq(.5)} p75 {lq(.75)} p90 {lq(.9)} max {lag[-1]:.2f} s -- the "
          f"p50 of {lq(.5)} s is rules 5's 3.0 s unknown-enter hold, which is "
          f"why the two routes differ by as much as they do. Every value is "
          f">= 0 by construction now (see the stamp guard).")
        assert lag[0] >= -0.6, lag[0]
    p("")
    p("  WHAT CLASS A ACTUALLY IS, by the successor's prefix, which names the "
      "mechanism that failed while the surface was live:")
    ca = [r for r in rows if r["option_class"].startswith("A")]
    cp2 = defaultdict(int)
    for r in ca:
        cp2[r["prefix_b"]] += 1
    pre = sum(1 for r in ca if r["b_sight_before_visit"] == 1)
    p(f"      CAVEAT FIRST: {pre} of the {len(ca)} class-A pairs have b's "
      f"reconstructed first sighting BEFORE the visit even started, which means "
      f"b is a rekey or a merge of a longer-lived entity (`PersonEntity."
      f"first_seen` is the TRACK's and a rekey inherits the older one). For "
      f"those the stamp is the entity's history, not a fresh appearance, and "
      f"the class-A reading holds a fortiori -- the surface was live -- but the "
      f"INTERVAL is not a re-sighting delay. No tighter durable stamp exists.")
    for k2, v2 in sorted(cp2.items(), key=lambda kv: -kv[1]):
        what = {"anon": "the ledger MINTED A NEW PID beside a live one -- the "
                        "match failed, or rules 4's concurrent-detection "
                        "exclusion refused the join",
                "tr": "no pid was minted at all -- the track never cleared the "
                      "mint floor or never carried an embedding",
                "id": "the key became a NAME -- a rekey, not a churn failure"}
        p(f"      {v2:4d}  {k2}:  {what.get(k2, '')}")
    p("")
    p("  WHAT A LONGER HOLD BUYS, which is the band ABOVE the current horizon "
      f"and at or below the new one (a pair at or under {PROV_TTL_S:g} s is "
      "already covered today):")
    kn2 = [r for r in rows if r["resight_s"] != ""]
    for band in RESIGHT_BANDS[1:]:
        k = sum(1 for r in kn2
                if PROV_TTL_S < float(r["resight_s"]) <= band)
        p(f"      hold {int(band):3d}s -> {k:4d} pairs newly covered "
          f"({100*k/n:.1f}% of 486, {100*k/max(1,len(kn2)):.1f}% of the "
          f"recoverable)")
    p("")
    p("  WHAT A LOWER DWELL FLOOR BUYS, which is the band between the new floor "
      f"and the current {ANON_WAKE_DWELL_S:g} s:")
    for f in DWELL_FLOORS[:-1]:
        k = sum(1 for r in rows if r["dwell_upper_s"] != ""
                and f <= float(r["dwell_upper_s"]) < ANON_WAKE_DWELL_S)
        p(f"      floor {int(f):3d}s -> {k:4d} pairs whose predecessor becomes "
          f"bankable that are not already ({100*k/n:.1f}% of 486)")
    p("")
    p("  AND THE TWO TOGETHER, on the pairs a hold cannot reach (classes C at "
      "the far end and D):")
    cd = [r for r in rows if r["option_class"].startswith("D")]
    cdb = sum(1 for r in cd if r["dwell_upper_s"] != ""
              and float(r["dwell_upper_s"]) >= 5.0)
    p(f"      class D pairs: {len(cd)}; of those, predecessor bankable at a 5 s "
      f"floor: {cdb} -- these are the ONLY pairs a durable bank reaches and a "
      f"hold of any length in this table does not.")
    p("")
    p("  CROSS-TABULATION, dwell floor x re-sighting band, for the record:")
    cols2 = ["<=0 (still in sight)"] + [f"<={int(b)}s" for b in RESIGHT_BANDS] \
        + [">300s", "UNKNOWN"]
    p("        " + "".join(f"{c[:11]:>13s}" for c in cols2))
    for f in DWELL_FLOORS:
        line = f"  >={f:4.0f}s"
        for c2 in cols2:
            k = sum(1 for r in rows
                    if r["dwell_upper_s"] != ""
                    and float(r["dwell_upper_s"]) >= f
                    and r["resight_band"] == c2)
            line += f"{k:>13d}"
        p(line)
    line = "  <5s   "
    for c2 in cols2:
        k = sum(1 for r in rows if r["dwell_upper_s"] != ""
                and float(r["dwell_upper_s"]) < 5.0 and r["resight_band"] == c2)
        line += f"{k:>13d}"
    p(line)
    line = "  dwell?"
    for c2 in cols2:
        k = sum(1 for r in rows
                if r["dwell_upper_s"] == "" and r["resight_band"] == c2)
        line += f"{k:>13d}"
    p(line + "   (dwell UNKNOWN)")
    p("")
    p("  THE CEILING CAVEAT, on both columns: these are NECESSARY-condition "
      "counts, not cure counts. A surface that exists still has to clear "
      "`ANON_THETA` 0.48 for the two keys to become one, and Part A measured 33 "
      "of the 34 pairs whose two banks both exist reading BELOW 0.38 today. "
      "Whether the live comparison would have cleared it cannot be established "
      "from the record (Part A's named limit: `evidence` is not retained), so "
      "every figure here is an upper bound on what its option could fix.")
    p("")
    p("  CONTROL, all-time against the 7-day window in the same call (equal is "
      "the instrument, not the answer -- and Part A established the store holds "
      "13.70 d of presence rows, so the 14-day window IS all-time):")
    for label, sel in (("all-time", rows),
                       ("last 7 d", [r for r in rows if r["in_window_7d"]]),
                       ("last 14 d", rows)):
        k10 = sum(1 for r in sel if r["dwell_upper_s"] != ""
                  and float(r["dwell_upper_s"]) >= 10.0)
        k60 = sum(1 for r in sel if r["resight_s"] != ""
                  and float(r["resight_s"]) <= 60.0)
        p(f"      {label:10s} pairs {len(sel):4d} | bankable>=10s {k10:4d} | "
          f"resight<=60s {k60:4d}")
    p("")


# ======================================================================
# 4. the self-check: the reconstruction and every band, from the writer
# ======================================================================

def selfcheck(out) -> int:
    """Two jobs.

    (1) VALIDATE THE RECONSTRUCTION. Everything in this file rests on
    `last_sighting = leave_ts - 42.0` and `first_seen = leave_ts - present_s`.
    A fixture drives a track through `Track.observe` with a KNOWN last
    detection, lets `PeopleModel.tick` emit the leave and
    `RoomStage._ledger_event` shape the row, and checks both identities against
    the instants the fixture chose. If the writer's lag were not 42 s this
    fails, which is the only thing that makes the live numbers mean anything.

    (2) A FIXTURE IN EVERY BAND. Each dwell floor and each re-sighting band
    gets a case built the same way, so no zero is believed on its own.
    """
    p = p_factory(out)
    from perception.people import PeopleModel
    from perception.persons import ANON_WAKE_DWELL_S as AWD
    from perception.persons import DWELL_CONTINUOUS_GAP_S as DCG
    from perception.persons import PROV_TTL_S as PTS
    from perception.persons import bank_is_open
    from perception.room import RoomStage
    from perception.track import STATUS_IDENTIFYING, Track

    assert (AWD, DCG, PTS) == (ANON_WAKE_DWELL_S, DWELL_CONTINUOUS_GAP_S,
                               PROV_TTL_S), (AWD, DCG, PTS)
    p(f"  constants imported FROM THE WRITER: ANON_WAKE_DWELL_S {AWD:g}, "
      f"DWELL_CONTINUOUS_GAP_S {DCG:g}, PROV_TTL_S {PTS:g}")

    # --- the gate itself, driven both ways, so it is seen to fail ---------
    class _P:
        def __init__(self, vs):
            self.visit_start = vs

        def dwell_s(self, now):
            return max(0.0, now - self.visit_start)

    p("  `bank_is_open` driven through all four corners of its conjunction "
      "(persons.py:214):")
    for att in (True, False):
        for dwell in (AWD + 1.0, AWD - 1.0):
            got = bank_is_open(_P(0.0), attentive=att, now=dwell)
            p(f"      attentive={att!s:5s} dwell={dwell:5.1f} -> {got}")
            assert got == (att and dwell >= AWD), (att, dwell, got)
    p("      so an UNKNOWN attentive cannot be read as False: the gate's own "
      "truth table says False and unknown give the same output, which is "
      "exactly why the right column of option 1's table is UNMEASURABLE and "
      "not zero.")

    def case(plan, step=0.125, tail=200.0):
        captured: list[dict] = []

        class CaptureStore:
            def append(self, row, writer=None):
                captured.append(dict(row))

        t0_wall = datetime(2026, 9, 26, 12, 0, 0, tzinfo=timezone.utc).timestamp()
        wall = {"t": t0_wall}
        stage = RoomStage(persons=None, store=CaptureStore(),
                          wall=lambda: wall["t"], entities=False)
        model = PeopleModel()
        tracks = {}
        for i, (tid, pid, start, dur) in enumerate(plan):
            tr = Track(track_id=tid,
                       bbox=(100.0 + 220 * i, 100.0, 300.0 + 220 * i, 300.0),
                       landmarks=None, score=0.9, yaw_ratio=0.1,
                       eye_roll_deg=0.0, first_seen=start, last_seen=start)
            tr.pid = pid
            tr.pid_minted = pid is not None
            tr.status = STATUS_IDENTIFYING
            tracks[tid] = (tr, start, start + dur)
        end = max(e for _t, _s, e in tracks.values()) + tail
        t = 0.0
        while t <= end:
            live = []
            for _tid, (tr, s, e) in tracks.items():
                if s <= t <= e:
                    tr.observe(bbox=tr.bbox, landmarks=None, score=0.9,
                               yaw_ratio=0.1, eye_roll_deg=0.0, now=t)
                    live.append(tr)
            for ev in model.tick(live, t):
                stage._ledger_event(ev)
            t += step
            wall["t"] = t0_wall + t
        return captured, t0_wall

    # --- (1) the reconstruction, against instants the fixture chose --------
    p("  RECONSTRUCTION VALIDATION. one track, detected 0.0 .. 12.0 s "
      "(monotonic), so its true first sighting is 0.0 and its true last "
      "sighting is 12.0:")
    rows, t0 = case([("val1", "fixv1", 0.0, 12.0)])
    lv = [r for r in rows if r["event"] == "person.leave"]
    assert len(lv) == 1, rows
    leave_ts = CP.parse_ts(lv[0]["at"]) - t0
    present = float(lv[0]["present_s"])
    recon_last = leave_ts - LEAVE_LAG_S
    recon_first = leave_ts - present
    recon_dwell = present - LEAVE_LAG_S
    p(f"      writer's leave at {leave_ts:.3f}s, present_s {present:.3f}")
    p(f"      reconstructed last sighting {recon_last:.3f} (true 12.000, "
      f"error {recon_last-12.0:+.3f} s)")
    p(f"      reconstructed first seen    {recon_first:.3f} (true 0.000, "
      f"error {recon_first-0.0:+.3f} s)")
    p(f"      reconstructed dwell         {recon_dwell:.3f} (true 12.000, "
      f"error {recon_dwell-12.0:+.3f} s)")
    assert abs(recon_last - 12.0) <= 0.3, recon_last
    assert abs(recon_first - 0.0) <= 0.3, recon_first
    assert abs(recon_dwell - 12.0) <= 0.3, recon_dwell
    p(f"      and the lag the writer actually produced: "
      f"{leave_ts - 12.0:.3f} s against the {LEAVE_LAG_S:g} s the source "
      f"predicts (PERSON_TTL_S 30 + PERSON_LEAVE_HOLD_S 12)")
    assert abs((leave_ts - 12.0) - LEAVE_LAG_S) <= 0.3, leave_ts

    # --- (2) a fixture in every dwell floor -------------------------------
    p("  A FIXTURE IN EVERY DWELL BAND (durations chosen to straddle the four "
      "floors; the reconstructed dwell is what is checked, not the input):")
    hit_floors = set()
    for dur in (2.0, 7.0, 12.0, 17.0, 25.0):
        rows, t0 = case([(f"d{int(dur)}", f"fixd{int(dur)}", 0.0, dur)])
        lv = [r for r in rows if r["event"] == "person.leave"]
        assert lv, dur
        d = float(lv[0]["present_s"]) - LEAVE_LAG_S
        band = max([f for f in (0.0, *DWELL_FLOORS) if d >= f], default=0.0)
        hit_floors.add(band)
        p(f"      detected {dur:5.1f}s -> reconstructed dwell {d:6.2f}s "
          f"-> clears floors "
          f"{[int(f) for f in DWELL_FLOORS if d >= f] or 'none'}")
    p(f"      floors reached by a fixture: "
      f"{sorted(int(f) for f in hit_floors if f)} plus the below-5 case")
    assert hit_floors >= {0.0, 5.0, 10.0, 15.0, 20.0}, hit_floors

    # --- (3) a fixture in every re-sighting band ---------------------------
    p("  A FIXTURE IN EVERY RE-SIGHTING BAND. b's start offset is chosen "
      "relative to a's last detection; the band is read off the reconstructed "
      "sighting-to-sighting interval, not off the offset:")
    hit_bands = set()
    # A NEGATIVE offset is the "still in sight" band: b's first sighting
    # precedes a's last sighting, which is the pair an in-memory hold of ANY
    # length already catches because the evidence has not expired.
    for off, want in ((-5.0, "<=0 (still in sight)"), (5.0, "<=30s"),
                      (20.0, "<=30s"), (50.0, "<=60s"), (100.0, "<=120s"),
                      (250.0, "<=300s"), (400.0, ">300s")):
        # a is detected 0..10; b starts at 10+off, so a's last sighting is 10.0
        # and b's first sighting is 10+off -> the interval is `off`.
        rows, t0 = case([("xbridge", "fixbr", 0.0, max(10.0, 10.0 + off) + 40.0),
                         ("ra", "fixra", 0.0, 10.0),
                         ("rb", "fixrb", max(0.0, 10.0 + off), 10.0)],
                        tail=250.0)
        by = defaultdict(list)
        for r in rows:
            by[r["key"]].append(r)
        la = [r for r in by["anon:fixra"] if r["event"] == "person.leave"]
        lb = [r for r in by["anon:fixrb"] if r["event"] == "person.leave"]
        if not la or not lb:
            p(f"      offset {off:6.1f}s -> the writer emitted "
              f"{len(la)} leave(s) for a and {len(lb)} for b; band not "
              f"assignable from this case")
            continue
        last_a = CP.parse_ts(la[0]["at"]) - t0 - LEAVE_LAG_S
        first_b = CP.parse_ts(lb[0]["at"]) - t0 - float(lb[0]["present_s"])
        iv = first_b - last_a
        band = resight_band(iv)
        hit_bands.add(band)
        p(f"      offset {off:6.1f}s -> interval {iv:8.2f}s -> band {band!r}"
          + ("" if band == want else f"   (wanted {want!r})"))
    p(f"      bands reached by a fixture: {sorted(hit_bands)}")
    missing = ({"<=0 (still in sight)"} | {f"<={int(b)}s" for b in RESIGHT_BANDS}
               | {">300s"}) - hit_bands
    p(f"      bands NOT reached: {sorted(missing) or 'none'}")
    assert not missing, missing

    # --- the must-fail half ------------------------------------------------
    rows, _ = case([("mf", "fixmf", 0.0, 3.0)])
    bad = [r for r in rows if "dwell_s" in r or "attentive" in r]
    p(f"  MUST-FAIL control: presence rows carrying a `dwell_s` or `attentive` "
      f"key: {len(bad)} of {len(rows)} -- so a reader that tried to take "
      f"either from a presence row would find nothing, for ever, which is the "
      f"reason this file reconstructs instead.")
    assert not bad, bad
    p("  SELFCHECK PASS")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--log", default=str(HERE / "bank_floors.log"))
    args = ap.parse_args()
    with open(args.log, "w", encoding="utf-8") as fh:
        class Tee:
            def write(self, s):
                fh.write(s)
                sys.stdout.write(s)

            def flush(self):
                fh.flush()
                sys.stdout.flush()
        out = Tee()
        if args.selfcheck:
            print("== SELFCHECK ONLY ==", file=out, flush=True)
            return selfcheck(out)
        rc = run(out, HERE / "bank_floors.tsv")
        print("== SELFCHECK, in the same run ==", file=out, flush=True)
        selfcheck(out)
        return rc


if __name__ == "__main__":
    sys.exit(main())
