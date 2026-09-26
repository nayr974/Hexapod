#!/usr/bin/env python3
"""Task 113 Part A: the within-visit KEY-PAIR census. Read-only, no restart.

WHAT THIS IS. Results 111 section 7.2 measured that 201 of 1,187 visits
all-time (16.9 %) and 75 of 387 in the last 7 days (19.4 %) carry more than one
person key at GAP_S 30, and that EVERY one of them resolved to at most one
identity: one person becoming N keys, never a crowd. That measurement stopped
at the count. This one asks, for every CONSECUTIVE key pair inside a multi-key
visit, WHY the join did not happen -- the gap, the two prefixes, whether any
recorded edge joins them, what the anonymous ledger holds for the two pids, the
head's motion across the gap, and whether the camera faulted in it.

THE VISIT CONSTRUCTION IS `bench/111/gx10-1/churn_per_visit.py`'S, REUSED
UNCHANGED, because the population must be the same one. Episodes from
`person.enter` / `person.reappear` to the next `person.leave` for the same key;
an unclosed episode closes at its last event + GRACE_S 4.0 (rules 1's in-view
grace); a visit is a maximal union of episodes separated by less than GAP_S of
nobody-present. The population is defined by CAUSE (the presence timeline) and
is never cleaned by value: the only predicate that excludes a pair is named in
`PAIR_EXCLUSIONS` and there is nothing in it.

PRIVACY. `id:<name>` keys are people Ryan knows. This script prints `id:<n>`
ordinals, never a label; `anon:<pid>` and `tr:<track>` are opaque hex tokens and
are printed as they are. No embedding is printed, no `SELECT json`, no
`SELECT *`, and every column is selected by name.

READ-ONLY, ALWAYS: `mode=ro` on the live store, and the `LedgerStore`'s store
handle is a proxy whose `set` raises.

THE COSINE IS COMPOSED, NOT FOUND. There is no pairwise `best_cos` in
`perception/src/perception/persons.py`. `best_cos` exists twice, both as methods
over ONE cluster taking ONE embedding: `Person.best_cos` (`persons.py:401`, max
over the durable bank AND the visit's transient `evidence`) and
`Provisional.best_cos` (`persons.py:516`, max over the cluster's vectors). So
"the best cosine between two pids' prototype sets" is composed here as
`max over B's prototypes of A.best_cos(that prototype)`, using the ledger's own
method and therefore the ledger's own `track.cosine`. Both directions are
computed and compared (see `--symmetry`).

AND IT IS A RECONSTRUCTION, NOT A RECORD. `Person.best_cos` maxes over the bank
PLUS the visit's `evidence`, and `evidence` is transient -- dropped `PROV_TTL_S`
10 s after the visit ends and never persisted. A cosine computed today over a
pair from days ago is therefore the pids' DURABLE prototypes agreeing TODAY, not
the surface the ledger matched against at the moment the pair occurred. The
script prints the loaded `evidence` count so the reader can see it is zero.

RUN BY ITS AUTHOR on gx10-1 before publication; its output is
`bench/113/gx10-1/churn_pairs.log` and `pairs.tsv`, quoted in
`docs/results/113-person-churn-reidentification.md`.

    /home/ryan/Repos/Hexapod/.venv/bin/python bench/113/gx10-1/churn_pairs.py
    /home/ryan/Repos/Hexapod/.venv/bin/python bench/113/gx10-1/churn_pairs.py --selfcheck
"""
from __future__ import annotations

import argparse
import bisect
import json
import math
import sqlite3
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path("/home/ryan/Repos/Hexapod")
sys.path.insert(0, str(REPO / "perception" / "src"))
sys.path.insert(0, str(REPO / "brain" / "src"))

DB_PATH = "/home/ryan/.local/share/hexapod/hexapod.db"
DB_URI = f"file:{DB_PATH}?mode=ro"

# ---- the constants this census is read against, all from source -----------
# perception/src/perception/track.py
TRACK_TTL_S = 4.0            # track.py:313
RESURRECT_WINDOW_S = 30.0    # track.py:295
RESURRECT_IOU = 0.2          # track.py:290
RESURRECT_MIN_COS = 0.40     # track.py:300
IOU_MATCH = 0.5              # track.py:274  (RRRobot's 0.2 at :234)
GRAVEYARD_PURGE_S = 300.0    # track.py:319 = max(30, 300)
IDENTITY_LINGER_S = 600.0    # track.py:135
EMBEDDING_MERGE_THRESHOLD = 0.5   # track.py:324
EMBEDDING_MERGE_GRAVEYARD_S = 120.0  # track.py:325
# perception/src/perception/persons.py
ANON_THETA = 0.48            # persons.py:110
ANON_THETA_PRE = 0.40        # persons.py:122
ANON_THETA_BRACKET = (0.38, 0.5)  # persons.py:115
ABSORB_MIN_COS = 0.6         # persons.py:134
CONSOLIDATE_MIN_COS = 0.6    # persons.py:150
CONSOLIDATE_MIN_PAIRS = 3    # persons.py:149
ANON_WAKE_DWELL_S = 20.0     # persons.py:175 (the bank-open gate)

GRACE_S = 4.0                # rules 1's in-view grace; churn_per_visit.py's
GAP_S = 30.0                 # the brief's population boundary
WINDOW_DAYS = 14             # the brief's population window
MOTION_DEG = 10.0            # the brief's head-motion threshold
#: A `body.pose` row this much older than the stamp is not the head's yaw AT
#: the stamp. The feed writes about 0.44 rows a second when it writes at all.
POSE_MAX_AGE_S = 5.0

# ---- THE LEAVE LAG, AND WHY `gap_s` NEEDS A SECOND COLUMN -----------------
# `person.leave` is NOT emitted when the person stops being seen. `PeopleModel.
# _maybe_leave` (people.py:788-806) requires `person_should_leave(age,
# persistence)` -- `age > PERSON_TTL_S` 30.0 (persistence.py:179) AND
# `persistence < PERSON_FORGET_TH` 0.05 (:186) -- and then holds the departure a
# further `PERSON_LEAVE_HOLD_S` 12.0 (people.py:141). So a key's LAST EVENT is
# at least 42 s after its last sighting, and "k_i's last event" in the brief's
# `gap_s` carries that whole lag. `gap_s` is kept exactly as the brief defines
# it AND a second column subtracts this floor when the last event is a leave, so
# a reader can see the room-model gap and the tracker-level gap side by side.
PERSON_TTL_S = 30.0          # persistence.py:179
PERSON_FORGET_TH = 0.05      # persistence.py:186
PERSON_LEAVE_HOLD_S = 12.0   # people.py:141
LEAVE_LAG_FLOOR_S = PERSON_TTL_S + PERSON_LEAVE_HOLD_S   # 42.0, a FLOOR
MINT_FRAMES = 8              # persons.py:141, the admission floor for an enter
MINT_WINDOW_S = 5.0          # persons.py:142

#: The ONLY predicates that may drop a pair. Empty on purpose: a population is
#: defined by cause and never cleaned by value (CLAUDE.md). A pair that looks
#: wrong is reported, not removed.
PAIR_EXCLUSIONS: tuple[str, ...] = ()

#: gap_s bands. The boundaries are the tracker's own constants, not round
#: numbers: 4 s is TRACK_TTL_S (a track dies), 30 s is RESURRECT_WINDOW_S (the
#: graveyard stops offering it), 120 s is EMBEDDING_MERGE_GRAVEYARD_S.
BANDS = (
    ("overlap(<0)", -math.inf, 0.0),
    ("0-4", 0.0, 4.0),
    ("4-10", 4.0, 10.0),
    ("10-30", 10.0, 30.0),
    ("30-120", 30.0, 120.0),
    (">120", 120.0, math.inf),
)

COS_BANDS = (
    ("same pid (one bank)", None),
    ("no pid one/both side", None),
    ("no prototypes one/both", None),
    (">=0.48 (ANON_THETA)", None),
    ("[0.38,0.48)", None),
    ("<0.38", None),
)

PRESENCE_EVENTS = ("person.enter", "person.reappear", "person.leave",
                   "person.identity_resolved")
#: The brief's list, verbatim, so the census can contradict it.
BRIEF_EVENTS = ("person.enter", "person.leave", "person.reappear",
                "person.identity_resolved", "person.key_migrated")

PRESENCE_SQL = """
SELECT id, ts, json_extract(json,'$.event')        AS ev,
           json_extract(json,'$.key')              AS key,
           json_extract(json,'$.pid')              AS pid,
           json_extract(json,'$.identity')         AS identity,
           json_extract(json,'$.was_key')          AS was_key,
           json_extract(json,'$.retired_from')     AS retired_from,
           json_extract(json,'$.present_s')        AS present_s,
           json_extract(json,'$.away_s')           AS away_s
  FROM ledger
 WHERE source='perception'
   AND json_extract(json,'$.event') IN
       ('person.enter','person.reappear','person.leave','person.identity_resolved')
 ORDER BY ts, id;
"""

POSE_SQL = """
SELECT ts, json_extract(json,'$.yaw_deg')  AS yaw,
           json_extract(json,'$.pitch_deg') AS pitch,
           json_extract(json,'$.moving')    AS moving
  FROM ledger
 WHERE source='gateway' AND json_extract(json,'$.event')='body.pose'
 ORDER BY ts;
"""

FAULT_SQL = """
SELECT ts, json_extract(json,'$.state')       AS state,
           json_extract(json,'$.seconds')     AS seconds,
           json_extract(json,'$.consecutive') AS consecutive
  FROM ledger
 WHERE source='perception' AND json_extract(json,'$.event')='camera_fault'
 ORDER BY ts;
"""

TICK_SQL = """
SELECT ts, json_extract(json,'$.window_s')         AS window_s,
           json_extract(json,'$.ticks')            AS ticks,
           json_extract(json,'$.frames_fresh')     AS fresh,
           json_extract(json,'$.frames_unchanged') AS unchanged,
           json_extract(json,'$.frames_in')        AS frames_in,
           json_type(json,'$.camera_ok')           AS camera_ok_type,
           json_extract(json,'$.camera_ok')        AS camera_ok,
           json_extract(json,'$.stage_counters."persons.tracker.camera_motion".bumps')
               AS bumps,
           json_extract(json,'$.stage_counters."persons.tracker.camera_motion".skipped_no_pose')
               AS skipped_no_pose
  FROM ledger
 WHERE source='perception' AND json_extract(json,'$.event')='tick_summary'
 ORDER BY ts;
"""

OUT = REPO / "bench" / "113" / "gx10-1"


def parse_ts(s: str) -> float:
    """The store's `ts` is ISO text with a trailing `Z` and ms precision
    (`typeof(ts)='text'`, `length(ts)=24`, checked in the census below). Parsed
    to an epoch float rather than compared as a string, so none of CLAUDE.md's
    four `ts` traps can reach the arithmetic."""
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def iso(epoch: float) -> str:
    return (datetime.fromtimestamp(epoch, timezone.utc)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


class Union:
    """The recorded migration edges, exactly `churn_per_visit.py`'s."""

    def __init__(self) -> None:
        self.parent: dict[str, str] = {}
        self.why: dict[tuple[str, str], str] = {}

    def find(self, a: str) -> str:
        self.parent.setdefault(a, a)
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def join(self, a: str, b: str, why: str) -> None:
        self.why[(a, b)] = why
        self.why[(b, a)] = why
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[ra] = rb


# ======================================================================
# 1. the census: every name checked against the store before it is counted
# ======================================================================

def census(db: sqlite3.Connection, out) -> dict:
    p = lambda *a: print(*a, file=out)  # noqa: E731
    p("=" * 78)
    p("CENSUS 0: the ts column's own shape, before any bound is built")
    rows = db.execute("SELECT typeof(ts), length(ts), COUNT(*) FROM ledger "
                      "WHERE source='perception' GROUP BY 1,2 ORDER BY 3 DESC").fetchall()
    p(f"  SELECT typeof(ts), length(ts), COUNT(*) ... source='perception' -> {rows}")
    p("  MIN(ts), MAX(ts) -> %s" % (db.execute(
        "SELECT MIN(ts), MAX(ts) FROM ledger WHERE source='perception'").fetchone(),))
    p("")
    p("CENSUS 1: every event name under source='perception' matching 'person%',")
    p("          all-time, against the brief's list of five")
    found = dict(db.execute(
        "SELECT json_extract(json,'$.event') AS ev, COUNT(*) FROM ledger "
        "WHERE source='perception' AND ev LIKE 'person%' GROUP BY 1").fetchall())
    for name, n in sorted(found.items(), key=lambda kv: -kv[1]):
        p(f"    {name:32s} {n}")
    p("  the brief's five, each asked for on its own (any source | perception):")
    per_name = {}
    for name in BRIEF_EVENTS + ("person.arrive",):
        n_any = db.execute("SELECT COUNT(*) FROM ledger WHERE "
                           "json_extract(json,'$.event')=?", (name,)).fetchone()[0]
        n_p = db.execute("SELECT COUNT(*) FROM ledger WHERE source='perception' AND "
                         "json_extract(json,'$.event')=?", (name,)).fetchone()[0]
        per_name[name] = (n_any, n_p)
        flag = "" if n_any else "   <-- ZERO ROWS"
        p(f"    {name:32s} {n_any:6d} | {n_p:6d}{flag}")
    p("  control, a wider net for any name the brief omits:")
    wider = db.execute(
        "SELECT source, json_extract(json,'$.event') AS ev, COUNT(*) FROM ledger "
        "WHERE ev LIKE '%person%' OR ev LIKE '%arrive%' OR ev LIKE '%migrat%' "
        "   OR ev LIKE '%ident%' GROUP BY 1,2 ORDER BY 3 DESC").fetchall()
    for src, ev, n in wider:
        p(f"    {src:14s} {str(ev):32s} {n}")
    p("")
    p("CENSUS 2: the FIELD names on the presence rows (names only, never values),")
    p("          with json_type so an absent key is told from a present-but-null one")
    for ev in PRESENCE_EVENTS:
        n = db.execute("SELECT COUNT(*) FROM ledger WHERE source='perception' AND "
                       "json_extract(json,'$.event')=?", (ev,)).fetchone()[0]
        keys = db.execute(
            "SELECT je.key, COUNT(*), SUM(je.type='null') FROM ledger, "
            "json_each(ledger.json) je WHERE source='perception' AND "
            "json_extract(ledger.json,'$.event')=? GROUP BY 1 ORDER BY 2 DESC",
            (ev,)).fetchall()
        p(f"    {ev}  ({n} rows)")
        for k, c, nulls in keys:
            p(f"        {k:16s} present on {c:5d}   json_type=null on {nulls}")
    p("    $.detail (the Event dataclass's dict; flattened at the writer):")
    p("        json_type(json,'$.detail') -> %s" % (db.execute(
        "SELECT json_type(json,'$.detail'), COUNT(*) FROM ledger WHERE "
        "source='perception' AND json_extract(json,'$.event') IN "
        "('person.enter','person.reappear','person.leave',"
        "'person.identity_resolved') GROUP BY 1").fetchall(),))
    p("")
    p("CENSUS 3: the instruments the pair rows use, each checked for its own name")
    for ev, src in (("body.pose", None), ("camera_fault", "perception"),
                    ("tick_summary", "perception")):
        where = "json_extract(json,'$.event')=?"
        args: tuple = (ev,)
        if src:
            where = "source=? AND " + where
            args = (src, ev)
        row = db.execute(f"SELECT COUNT(*), MIN(ts), MAX(ts) FROM ledger WHERE {where}",
                         args).fetchone()
        srcs = db.execute(f"SELECT source, COUNT(*) FROM ledger WHERE "
                          f"json_extract(json,'$.event')=? GROUP BY 1",
                          (ev,)).fetchall()
        p(f"    {ev:16s} rows {row[0]:7d}  {row[1]} .. {row[2]}  sources {srcs}")
    p("    the dotted stage_counters key needs QUOTING; the unquoted path is the control:")
    p("      quoted   '$.stage_counters.\"persons.tracker.camera_motion\".bumps'"
      " non-null -> %s" % (db.execute(
          "SELECT SUM(json_extract(json,'$.stage_counters.\"persons.tracker.camera_motion\".bumps') "
          "IS NOT NULL), COUNT(*) FROM ledger WHERE source='perception' AND "
          "json_extract(json,'$.event')='tick_summary'").fetchone(),))
    p("      unquoted '$.stage_counters.persons.tracker.camera_motion.bumps'"
      " non-null -> %s" % (db.execute(
          "SELECT SUM(json_extract(json,'$.stage_counters.persons.tracker.camera_motion.bumps') "
          "IS NOT NULL), COUNT(*) FROM ledger WHERE source='perception' AND "
          "json_extract(json,'$.event')='tick_summary'").fetchone(),))
    p("    json_type(json) by source, the double-encoding control "
      "(model_gateway is 'text'):")
    p("      %s" % (db.execute(
        "SELECT json_type(json), COUNT(*) FROM ledger WHERE source IN "
        "('perception','gateway') GROUP BY 1").fetchall(),))
    p("")
    p("CENSUS 4: face_prototypes, the durable half of the ledger")
    p("    rows / distinct person_key / last_seen range / typeof(last_seen):")
    p("      %s" % (db.execute("SELECT COUNT(*), COUNT(DISTINCT person_key), "
                               "MIN(last_seen), MAX(last_seen) FROM face_prototypes"
                               ).fetchone(),))
    p("      %s" % (db.execute("SELECT typeof(last_seen), COUNT(*) FROM "
                               "face_prototypes GROUP BY 1").fetchall(),))
    p("    person_key prefixes (a prefix census, never a listing):")
    p("      %s" % (db.execute(
        "SELECT substr(person_key,1,instr(person_key,':')), COUNT(*), "
        "COUNT(DISTINCT person_key) FROM face_prototypes GROUP BY 1").fetchall(),))
    p("=" * 78)
    p("")
    return {"events": found, "per_name": per_name}


# ======================================================================
# 2. the ledger's own loader, read-only
# ======================================================================

class ReadOnlyStore:
    """`get`/`query` forwarded to `brain.store.Store`'s own decode path; `set`
    REFUSED. `LedgerStore.why` requires all three to be callable, so `set`
    exists and raises -- a loader that tried to write would fail loudly rather
    than write the live store."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self.writes_attempted = 0

    def get(self, table, key):
        return self._inner.get(table, key)

    def query(self, *a, **k):
        return self._inner.query(*a, **k)

    def set(self, *a, **k):  # noqa: ANN002
        self.writes_attempted += 1
        raise RuntimeError("READ-ONLY census: the loader tried to write the store")


class StateWithoutMerged(ReadOnlyStore):
    """The SAME loader, shown a state row with the `merged` map removed.

    `LedgerStore.load` refuses to rebuild a RETIRED pid's bank (task 35 C.1:
    "nothing keeps a merge merged" otherwise), so the live load cannot answer
    "what did the ledger hold for this pid" about a pid it has since retired.
    This shim removes only that ONE key from the state row the loader reads;
    the prototype rows still come from the loader's own `face_prototypes`
    query and are parsed by its own code. It is an intervention on the INPUT,
    declared here, not a re-implementation of the loader.
    """

    def get(self, table, key):
        row = self._inner.get(table, key)
        if table == "state" and key == "perception.persons" and row:
            payload = dict(row)
            j = payload.get("json")
            if isinstance(j, dict) and "merged" in j:
                j = {k: v for k, v in j.items() if k != "merged"}
                payload["json"] = j
            return payload
        return row


def open_store():
    import sqlite_vec
    from brain.store.store import Store
    conn = sqlite3.connect(DB_URI, uri=True)
    conn.row_factory = sqlite3.Row
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)          # `embeddings` is a vec0 table; _reflect
    conn.enable_load_extension(False)  # does PRAGMA table_info on it
    inner = Store(conn, Path(DB_PATH))
    inner._reflect()               # reads sqlite_master; writes nothing
    return inner


def load_banks(out) -> dict:
    """Two loads through `LedgerStore.load`: the live one and the all-banks one."""
    from perception.persons import AnonLedger
    from perception.persons_store import LedgerStore
    p = lambda *a: print(*a, file=out)  # noqa: E731
    inner = open_store()
    result = {}
    for label, shim in (("live", ReadOnlyStore(inner)),
                        ("all-banks (merged map withheld)", StateWithoutMerged(inner))):
        now = time.monotonic()
        ledger = AnonLedger(now=now)
        ls = LedgerStore(shim)
        rec = ls.load(ledger, now)
        p(f"  LedgerStore.load, {label}: available={ls.available!r}")
        for k in sorted(rec):
            v = rec[k]
            p(f"      {k}: {len(v) if k == 'retired_pids' else v}"
              + (" pids" if k == "retired_pids" else ""))
        ev = sum(len(x.evidence) for x in ledger.persons.values())
        p(f"      loaded pids {len(ledger.persons)}, prototypes "
          f"{sum(len(x.prototypes) for x in ledger.persons.values())}, "
          f"EVIDENCE {ev} (transient; see the header)")
        p(f"      write attempts through the proxy: {shim.writes_attempted}")
        result[label.split()[0]] = ledger
    return result


def pair_cos(a, b) -> float:
    """`max over B's prototypes of A.best_cos(that prototype)`.

    Composed from the ledger's OWN `Person.best_cos` (`persons.py:401`), which
    is the max over the bank and the visit's `evidence` and reaches
    `track.cosine`. There is no pairwise `best_cos` in the ledger to call.
    """
    if not a.prototypes and not a.evidence:
        return float("nan")
    if not b.prototypes:
        return float("nan")
    return max(a.best_cos(p.vector) for p in b.prototypes)


# ======================================================================
# 3. episodes, visits, pairs
# ======================================================================

def build(recs: list[dict]) -> tuple[Union, list, dict, dict]:
    edges = Union()
    n_was_key = n_retired = 0
    for r in recs:
        if r["was_key"] and r["key"]:
            edges.join(r["was_key"], r["key"], "was_key")
            n_was_key += 1
        if r["retired_from"] and r["key"]:
            edges.join(r["retired_from"], r["key"], "retired_from")
            n_retired += 1

    pid_of: dict[str, set] = defaultdict(set)
    ident_of: dict[str, set] = defaultdict(set)
    open_ep: dict[str, list[float]] = {}
    episodes: list[tuple[str, float, float]] = []
    #: every raw event stamp per key, so a pair's gap is measured off EVENTS
    #: and not off the grace-extended episode end.
    events_of: dict[str, list[tuple[float, str, str | None]]] = defaultdict(list)
    enters_of: dict[str, list[tuple[float, str | None]]] = defaultdict(list)
    for r in recs:
        if r["ev"] == "person.identity_resolved":
            continue
        k, t = r["key"], parse_ts(r["ts"])
        if r["pid"]:
            pid_of[k].add(r["pid"])
        if r["identity"]:
            ident_of[k].add(r["identity"])
        events_of[k].append((t, r["ev"], r["pid"]))
        if r["ev"] in ("person.enter", "person.reappear"):
            enters_of[k].append((t, r["pid"]))
            if k in open_ep:
                episodes.append((k, open_ep[k][0], open_ep[k][1]))
            open_ep[k] = [t, t]
        else:
            start = open_ep.pop(k, [t, t])[0]
            episodes.append((k, start, t))
        if k in open_ep:
            open_ep[k][1] = t
    for k, (s, e) in open_ep.items():
        episodes.append((k, s, e + GRACE_S))
    episodes.sort(key=lambda e: e[1])
    return edges, episodes, {"pid": pid_of, "ident": ident_of,
                             "events": events_of, "enters": enters_of}, \
        {"was_key": n_was_key, "retired_from": n_retired}


def ordered_keys(v: dict, by_key: dict):
    """The visit's keys in FIRST-ENTER order, each with the ROW that supplied
    its first enter and the ROW that supplied its last event.

    THE PID COMES FROM THAT ROW, NOT FROM A SET. The first cut of this took
    `sorted(pids_ever_seen_on_the_key)[-1]`, which handed key `anon:8577cb` the
    pid `cb0cbd` and then compared that bank WITH ITSELF -- printing a cosine of
    1.0 on the two most "agreeing" pairs in the table. A first-attempt number
    that agrees with the hypothesis is re-derived (CLAUDE.md); this is what the
    re-derivation found. The pid the ledger held at the moment of the pair is the
    pid on the row that marks the moment, and nothing else is.
    """
    firsts: dict[str, tuple[float, str | None]] = {}
    lasts: dict[str, tuple[float, str, str | None]] = {}
    for k in v["keys"]:
        evs = [x for x in by_key["events"][k] if v["start"] <= x[0] <= v["end"]]
        ent = [x for x in by_key["enters"][k] if v["start"] <= x[0] <= v["end"]]
        firsts[k] = min(ent) if ent else (min(evs)[0], min(evs)[2])
        lasts[k] = max(evs)
    order = sorted(v["keys"], key=lambda k: (firsts[k][0], k))
    return order, firsts, lasts


def pair_gaps(a_last: tuple[float, str, str | None],
              b_first: float) -> tuple[float, float]:
    """The brief's `gap_s`, and the leave-lag-corrected one beside it."""
    gap = b_first - a_last[0]
    corrected = gap + LEAVE_LAG_FLOOR_S if a_last[1] == "person.leave" else gap
    return gap, corrected


def visits_at(episodes, gap_s: float) -> list[dict]:
    out: list[dict] = []
    cur = None
    for k, s, e in episodes:
        if cur is None or s > cur["end"] + gap_s:
            cur = {"start": s, "end": e, "keys": set(), "eps": []}
            out.append(cur)
        cur["end"] = max(cur["end"], e)
        cur["keys"].add(k)
        cur["eps"].append((k, s, e))
    return out


# ======================================================================
# 4. the per-gap instruments
# ======================================================================

class Series:
    """A ts-sorted series with bisect lookups. Loaded once; no per-pair scan of
    a 421k-row event name.

    ROWS ARE DICTS, BY NAME. The first cut of this class indexed them
    positionally and read `frames_in` where it meant `camera_ok`, which made
    "an ingest fault in the gap" read 486 of 486 -- a reading constant across
    every row of a population where the measured thing demonstrably changes is
    a broken reader, not agreement (CLAUDE.md). Named access is the fix; the
    constant is what found it.
    """

    def __init__(self, cursor):
        names = [d[0] for d in cursor.description]
        self.rows = [dict(zip(names, r)) for r in cursor.fetchall()]
        self.ts = [parse_ts(r["ts"]) for r in self.rows]

    def between(self, t0: float, t1: float):
        lo = bisect.bisect_left(self.ts, t0)
        hi = bisect.bisect_right(self.ts, t1)
        return self.rows[lo:hi], lo, hi

    def at_or_before(self, t: float):
        i = bisect.bisect_right(self.ts, t) - 1
        return (self.rows[i], t - self.ts[i]) if i >= 0 else (None, None)

    def at_or_after(self, t: float):
        i = bisect.bisect_left(self.ts, t)
        return (self.rows[i], self.ts[i] - t) if i < len(self.rows) else (None, None)


def motion_across(pose: Series, t0: float, t1: float) -> dict:
    """The head's yaw at k_i's last event and k_j's enter, and the excursion
    between. `state.body_pose` is ONE REPLACED ROW with no history, so the
    history is the `body.pose` ledger rows (writer `gateway`)."""
    lo, hi = (t0, t1) if t1 >= t0 else (t1, t0)
    rows, _, _ = pose.between(lo, hi)
    start_row, start_age = pose.at_or_before(t0)
    end_row, end_age = pose.at_or_before(t1)
    # A pose row from an hour before the stamp is not the head's yaw AT the
    # stamp. Past POSE_MAX_AGE_S the endpoint is not read at all, so a dead
    # pose feed cannot report "the head did not move".
    if start_age is not None and start_age > POSE_MAX_AGE_S:
        start_row = None
    if end_age is not None and end_age > POSE_MAX_AGE_S:
        end_row = None
    yaws = [float(r["yaw"]) for r in rows if r["yaw"] is not None]
    moving = [1 for r in rows if r["moving"]]
    out = {
        "pose_rows": len(rows),
        "yaw_start": None if start_row is None else round(float(start_row["yaw"]), 3),
        "yaw_start_age_s": None if start_row is None else round(start_age, 3),
        "yaw_end": None if end_row is None else round(float(end_row["yaw"]), 3),
        "yaw_end_age_s": None if end_row is None else round(end_age, 3),
        "yaw_span_deg": None if not yaws else round(max(yaws) - min(yaws), 3),
        "moving_frac": None if not rows else round(len(moving) / len(rows), 3),
    }
    ends = [v for v in (out["yaw_start"], out["yaw_end"]) if v is not None]
    out["yaw_endpoint_delta_deg"] = (round(abs(ends[0] - ends[1]), 3)
                                     if len(ends) == 2 else None)
    # The instrument's own coverage: with no pose row inside OR bracketing the
    # gap the answer is UNKNOWN, never "no motion".
    out["motion_known"] = bool(rows) or (start_row is not None and end_row is not None)
    if not out["motion_known"]:
        out["motion_gt_10deg"] = None
    else:
        cands = [v for v in (out["yaw_span_deg"], out["yaw_endpoint_delta_deg"])
                 if v is not None]
        out["motion_gt_10deg"] = bool(cands) and max(cands) > MOTION_DEG
    return out


def faults_across(faults: Series, ticks: Series, t0: float, t1: float) -> dict:
    lo, hi = (t0, t1) if t1 >= t0 else (t1, t0)
    frows, _, _ = faults.between(lo, hi)
    # A tick_summary row covers the window_s BEFORE its ts, so a row whose ts
    # falls after the gap's start can still cover it. Take every row whose
    # [ts-window_s, ts] overlaps the gap.
    trows, _, _ = ticks.between(lo, hi + 65.0)
    cover = [r for r in trows if parse_ts(r["ts"]) - float(r["window_s"] or 60.0) <= hi]
    unchanged = sum(int(r["unchanged"] or 0) for r in cover)
    fresh = sum(int(r["fresh"] or 0) for r in cover)
    # `camera_ok` is read through json_type, not through a truthiness test: an
    # ABSENT key and a present `false` both need to be told from `true`, and a
    # bare `json_extract` of a JSON false returns 0, which a Python `if` reads
    # the same as None.
    not_ok = sum(1 for r in cover if r["camera_ok_type"] != "true")
    bumps = None
    if len(cover) >= 2:
        first, last = int(cover[0]["bumps"] or 0), int(cover[-1]["bumps"] or 0)
        bumps = last - first if last >= first else None   # a process restart
    return {
        "camera_fault_rows": len(frows),
        "fault_states": ",".join(sorted({str(r["state"]) for r in frows})) or "",
        "tick_rows_covering": len(cover),
        "frames_fresh": fresh,
        "frames_unchanged": unchanged,
        "camera_not_ok_rows": not_ok,
        "bumps_delta": bumps,
        "fault_in_gap": bool(frows) or not_ok > 0,
        "fault_known": bool(cover) or bool(frows),
    }


def band_of(gap: float) -> str:
    for name, lo, hi in BANDS:
        if lo <= gap < hi:
            return name
    return ">120"


def cos_band(cos: float | None, n_a: int | None, n_b: int | None,
             pid_a: str | None, pid_b: str | None) -> str:
    if pid_a and pid_b and pid_a == pid_b:
        # Two KEYS on ONE pid: there is one bank and no cosine to take. Its own
        # class, because the ledger did not fail here -- the KEY changed and the
        # pid did not (an `anon:` -> `id:` rekey, or a redirect).
        return "same pid (one bank)"
    if not pid_a or not pid_b:
        return "no pid one/both side"
    if not n_a or not n_b:
        return "no prototypes one/both"
    if cos is None or math.isnan(cos):
        return "no prototypes one/both"
    if cos >= ANON_THETA:
        return ">=0.48 (ANON_THETA)"
    if cos >= 0.38:
        return "[0.38,0.48)"
    return "<0.38"


# ======================================================================
# 5. the run
# ======================================================================

def run(out, tsv_path: Path) -> int:
    p = lambda *a: print(*a, file=out, flush=True)  # noqa: E731
    p(f"# task 113 Part A, gx10-1, run at {iso(time.time())}")
    p(f"# store {DB_PATH} opened {DB_URI}")
    p(f"# GAP_S {GAP_S}  GRACE_S {GRACE_S}  WINDOW_DAYS {WINDOW_DAYS}  "
      f"PAIR_EXCLUSIONS {PAIR_EXCLUSIONS!r}")
    p("")
    db = sqlite3.connect(DB_URI, uri=True)
    cens = census(db, out)

    cols = ("id", "ts", "ev", "key", "pid", "identity", "was_key",
            "retired_from", "present_s", "away_s")
    recs = [dict(zip(cols, r)) for r in db.execute(PRESENCE_SQL)]
    p(f"presence rows read: {len(recs)}   (query: PRESENCE_SQL, this file)")
    edges, episodes, by_key, edge_counts = build(recs)
    p(f"episodes built: {len(episodes)}   migration edges collapsed: {edge_counts}")
    pref = defaultdict(int)
    for k, _, _ in episodes:
        pref[k.split(":")[0] if ":" in k else "<noprefix>"] += 1
    p(f"episode key prefixes: {dict(sorted(pref.items()))}")

    now_max = max(parse_ts(r["ts"]) for r in recs)
    now_min = min(parse_ts(r["ts"]) for r in recs)
    win_start = now_max - WINDOW_DAYS * 86400.0
    p(f"window: visits starting >= {iso(win_start)} (max presence ts "
      f"{iso(now_max)}, min {iso(now_min)}, span "
      f"{(now_max-now_min)/86400.0:.2f} d)")
    if win_start <= now_min:
        p(f"  NOTE: the {WINDOW_DAYS}-day window starts BEFORE the first presence "
          f"row, so the population and the all-time control are THE SAME ROWS. "
          f"That is a fact about the store (it holds "
          f"{(now_max-now_min)/86400.0:.2f} d of presence history), not a bound "
          f"that failed to filter -- the 7-day control below is what shows the "
          f"bound discriminates.")
    p("")

    # ---- the ledger's banks -------------------------------------------
    p("LEDGER BANKS, through `LedgerStore.load` (the ledger's own loader):")
    ledgers = load_banks(out)
    live, allb = ledgers["live"], ledgers["all-banks"]
    p("")

    # ---- the instruments ----------------------------------------------
    pose = Series(db.execute(POSE_SQL))
    faults = Series(db.execute(FAULT_SQL))
    ticks = Series(db.execute(TICK_SQL))
    p(f"instruments: body.pose rows {len(pose.rows)} "
      f"({pose.rows[0]['ts']} .. {pose.rows[-1]['ts']}); camera_fault "
      f"{len(faults.rows)} ({faults.rows[0]['ts']} .. {faults.rows[-1]['ts']}); "
      f"tick_summary {len(ticks.rows)} "
      f"({ticks.rows[0]['ts']} .. {ticks.rows[-1]['ts']})")
    p(f"  pose endpoint staleness bound POSE_MAX_AGE_S {POSE_MAX_AGE_S:g}s")
    p("  COVERAGE LIMIT: body.pose begins after the window's start, so a pair "
      "before its first row has motion UNKNOWN, never 'no motion'.")
    p("")

    # ---- POSITIVE CONTROLS: a reader that returns zero is shown a window it
    # ---- MUST find rows in, before any zero of its is believed.
    p("POSITIVE CONTROLS for the two readers that can return a convincing zero:")
    fr = db.execute("SELECT ts FROM ledger WHERE source='perception' AND "
                    "json_extract(json,'$.event')='camera_fault' ORDER BY ts "
                    "LIMIT 1 OFFSET 40").fetchone()
    t_f = parse_ts(fr[0])
    ctrl = faults_across(faults, ticks, t_f - 30.0, t_f + 30.0)
    p(f"  faults_across over a 60 s window around a KNOWN camera_fault row "
      f"({fr[0]}): camera_fault_rows {ctrl['camera_fault_rows']}, states "
      f"{ctrl['fault_states']!r}, fault_in_gap {ctrl['fault_in_gap']} "
      f"-- must be non-zero")
    assert ctrl["camera_fault_rows"] > 0 and ctrl["fault_in_gap"], ctrl
    pr = db.execute("SELECT ts FROM ledger WHERE source='gateway' AND "
                    "json_extract(json,'$.event')='body.pose' AND "
                    "json_extract(json,'$.moving')=1 ORDER BY ts LIMIT 1 "
                    "OFFSET 5000").fetchone()
    t_p = parse_ts(pr[0])
    cm = motion_across(pose, t_p, t_p + 20.0)
    p(f"  motion_across over a 20 s window from a KNOWN moving=true pose row "
      f"({pr[0]}): pose_rows {cm['pose_rows']}, yaw_span_deg "
      f"{cm['yaw_span_deg']}, moving_frac {cm['moving_frac']}, motion_known "
      f"{cm['motion_known']} -- must be non-zero and known")
    assert cm["pose_rows"] > 0 and cm["motion_known"], cm
    dead = motion_across(pose, parse_ts("2026-09-13T00:00:00.000Z"),
                         parse_ts("2026-09-13T00:01:00.000Z"))
    p(f"  motion_across over a window BEFORE body.pose's first row: "
      f"pose_rows {dead['pose_rows']}, motion_known {dead['motion_known']}, "
      f"motion_gt_10deg {dead['motion_gt_10deg']} -- must read UNKNOWN, "
      f"never False")
    assert dead["motion_known"] is False and dead["motion_gt_10deg"] is None, dead
    p("")

    # ---- the visits and the control -----------------------------------
    allvisits = visits_at(episodes, GAP_S)
    winvisits = [v for v in allvisits if v["start"] >= win_start]
    sevenvisits = [v for v in allvisits
                   if v["start"] >= now_max - 7 * 86400.0]
    for label, vs in (("all-time (CONTROL)", allvisits),
                      (f"last {WINDOW_DAYS} d (POPULATION)", winvisits),
                      ("last 7 d (the bound's discriminating control; "
                       "results 111 read 387 visits / 75 multi-key here)",
                       sevenvisits)):
        multi = [v for v in vs if len(v["keys"]) > 1]
        res = [v for v in vs if len({edges.find(k) for k in v["keys"]}) > 1]
        hist = defaultdict(int)
        for v in vs:
            hist[len(v["keys"])] += 1
        p(f"{label}: visits {len(vs)} | >1 key {len(multi)} "
          f"({100*len(multi)/len(vs):.1f}%) | >1 RESIDUAL key {len(res)} "
          f"({100*len(res)/len(vs):.1f}%)")
        p(f"    keys/visit histogram: {dict(sorted(hist.items()))}")
    p("")

    # ---- the id: ordinals (never a label) -----------------------------
    id_ordinal: dict[str, int] = {}
    for k, _, _ in episodes:
        if k.startswith("id:") and k not in id_ordinal:
            id_ordinal[k] = len(id_ordinal) + 1
    p(f"distinct id: keys in the whole presence timeline: {len(id_ordinal)} "
      f"(printed as id:<n>, never as a label)")

    def show(k: str) -> str:
        return f"id:{id_ordinal[k]}" if k.startswith("id:") else k

    # ---- the pairs ----------------------------------------------------
    header = ("visit_id", "in_window", "visit_start", "visit_dur_s", "visit_keys",
              "visit_id_keys", "pair_i", "key_a", "key_b", "prefix_a", "prefix_b",
              "gap_s", "gap_band", "gap_sighting_s", "gap_sighting_band",
              "a_last_event_kind", "a_last_event", "b_first_enter",
              "edge_joined", "edge_why", "pid_a", "pid_b", "protos_a", "protos_b",
              "evidence_a", "evidence_b", "cos_ab", "cos_ba", "cos_band",
              "a_retired_into", "b_retired_into", "a_merge_by", "b_merge_by",
              "pose_rows", "yaw_start", "yaw_end", "yaw_span_deg",
              "yaw_endpoint_delta_deg", "moving_frac", "motion_known",
              "motion_gt_10deg", "camera_fault_rows", "fault_states",
              "tick_rows_covering", "frames_fresh", "frames_unchanged",
              "camera_not_ok_rows", "bumps_delta", "fault_in_gap", "fault_known")
    rows_out = []
    key_pid_mismatch: list[tuple[str, str]] = []
    for vi, v in enumerate(allvisits):
        if len(v["keys"]) < 2:
            continue
        order, firsts, lasts = ordered_keys(v, by_key)
        n_id = sum(1 for k in v["keys"] if k.startswith("id:"))
        for i in range(len(order) - 1):
            a, b = order[i], order[i + 1]
            t_a, t_b = lasts[a][0], firsts[b][0]
            gap, gap_corr = pair_gaps(lasts[a], t_b)
            pid_a, pid_b = lasts[a][2], firsts[b][1]
            # rules 5's keying ladder says an `anon:` key IS `anon:<pid>`, so a
            # mismatch here is the redirect (`retired_from` rewrites the row's
            # key and leaves the pid alone) and is COUNTED, never smoothed over.
            for kk, pp in ((a, pid_a), (b, pid_b)):
                if kk.startswith("anon:") and pp and kk[5:] != pp:
                    key_pid_mismatch.append((kk, pp))
            pa = allb.persons.get(pid_a) if pid_a else None
            pb = allb.persons.get(pid_b) if pid_b else None
            same = bool(pid_a) and pid_a == pid_b
            cab = pair_cos(pa, pb) if (pa and pb and not same) else float("nan")
            cba = pair_cos(pb, pa) if (pa and pb and not same) else float("nan")
            m = motion_across(pose, t_a, t_b)
            f = faults_across(faults, ticks, t_a, t_b)
            # THE MERGED MAP COMES FROM THE LIVE LOAD. `allb` was loaded with
            # the `merged` key withheld from the state row, so `allb.merged` is
            # empty BY CONSTRUCTION -- reading retirement off it would report
            # "nothing was ever merged" for ever. Banks from `allb`, merges
            # from `live`.
            ma = live.merged.get(pid_a) if pid_a else None
            mb = live.merged.get(pid_b) if pid_b else None
            rows_out.append({
                "visit_id": vi, "in_window": int(v["start"] >= win_start),
                "visit_start": iso(v["start"]),
                "visit_dur_s": round(v["end"] - v["start"], 1),
                "visit_keys": len(v["keys"]), "visit_id_keys": n_id,
                "pair_i": i, "key_a": show(a), "key_b": show(b),
                "prefix_a": a.split(":")[0], "prefix_b": b.split(":")[0],
                "gap_s": round(gap, 3), "gap_band": band_of(gap),
                "gap_sighting_s": round(gap_corr, 3),
                "gap_sighting_band": band_of(gap_corr),
                "a_last_event_kind": lasts[a][1],
                "a_last_event": iso(t_a), "b_first_enter": iso(t_b),
                "edge_joined": int(edges.find(a) == edges.find(b)),
                "edge_why": edges.why.get((a, b), ""),
                "pid_a": pid_a or "", "pid_b": pid_b or "",
                "protos_a": len(pa.prototypes) if pa else 0,
                "protos_b": len(pb.prototypes) if pb else 0,
                "evidence_a": len(pa.evidence) if pa else 0,
                "evidence_b": len(pb.evidence) if pb else 0,
                "cos_ab": "" if math.isnan(cab) else round(cab, 4),
                "cos_ba": "" if math.isnan(cba) else round(cba, 4),
                "cos_band": cos_band(cab, len(pa.prototypes) if pa else 0,
                                     len(pb.prototypes) if pb else 0, pid_a, pid_b),
                "a_retired_into": (ma or {}).get("into", ""),
                "b_retired_into": (mb or {}).get("into", ""),
                # NO DEFAULT. `by` is absent on every restored record (see the
                # NAMED UNKNOWN in `run`), so a default would manufacture a
                # route the store does not hold.
                "a_merge_by": (ma or {}).get("by", "<not recorded>" if ma else ""),
                "b_merge_by": (mb or {}).get("by", "<not recorded>" if mb else ""),
                **m, **f,
            })

    tsv_path.parent.mkdir(parents=True, exist_ok=True)
    with tsv_path.open("w", encoding="utf-8") as fh:
        fh.write("\t".join(header) + "\n")
        for r in rows_out:
            fh.write("\t".join(str(r.get(c, "")) for c in header) + "\n")
    p(f"per-pair table: {tsv_path} ({len(rows_out)} rows, {len(header)} columns)")
    p(f"anon: keys whose row pid differs from the key's own suffix: "
      f"{len(key_pid_mismatch)} of {2*len(rows_out)} pid reads "
      f"(the `retired_from` redirect rewrites the key and leaves the pid)")
    p("")

    inwin = [r for r in rows_out if r["in_window"]]
    p(f"PAIRS: all-time (CONTROL) {len(rows_out)}   "
      f"last {WINDOW_DAYS} d (POPULATION) {len(inwin)}")
    p("")
    # ---- the pids in the pairs, and how many of them the ledger can match --
    pids = {r[k] for r in rows_out for k in ("pid_a", "pid_b") if r[k]}
    banked = {q for q in pids if q in allb.persons and allb.persons[q].prototypes}
    live_banked = {q for q in pids if q in live.persons and live.persons[q].prototypes}
    p(f"PIDS in the pair table: {len(pids)} distinct")
    p(f"  with a durable bank in face_prototypes (all-banks load): {len(banked)}")
    p(f"  with a bank the LIVE loader would read (retired ones skipped): "
      f"{len(live_banked)}")
    p(f"  with no bank at all: {len(pids) - len(banked)} "
      f"({100*(len(pids)-len(banked))/max(1,len(pids)):.1f}%)")
    p(f"  retired into another pid (LIVE ledger.merged; the all-banks load's "
      f"map is empty by construction): {len([q for q in pids if q in live.merged])}")
    p(f"  merge route of those: {_merge_routes(pids, live)}")
    p("  NAMED UNKNOWN -- WHICH ROUTE MERGED THEM IS NOT RECOVERABLE. "
      "`persons_store.load` seeds `ledger.merged` with a three-field stub "
      "(`pid`, `into`, `restored_from_store`) at `:499-500`, and `save` "
      "republishes `ledger.merged` verbatim at :680, so the FIRST save "
      "after any restart overwrites the original record's `by`, `had`, "
      "`absorbed`, `refused` and `rekeyed`. Read live: 48 of 48 records in "
      "`state.perception.persons.merged` carry only those three fields. So "
      "'merge_into merged it' cannot be distinguished from 'consolidate merged "
      "it' for any historical pid, because the field that separates them is "
      "not retained.")
    bankhist = defaultdict(int)
    for q in pids:
        person = allb.persons.get(q)
        bankhist[len(person.prototypes) if person else 0] += 1
    p(f"  bank-size histogram over the pair table's pids "
      f"(prototypes -> pids): {dict(sorted(bankhist.items()))}")
    p(f"  CONSOLIDATE_MIN_PAIRS is {CONSOLIDATE_MIN_PAIRS} PROTOTYPE PAIRS at "
      f"cos >= {CONSOLIDATE_MIN_COS}, so two banks of size m and n can reach it "
      f"only if m*n >= {CONSOLIDATE_MIN_PAIRS}: pairs in this table whose two "
      f"banks COULD satisfy it at all: "
      f"{sum(1 for r in rows_out if r['protos_a']*r['protos_b'] >= CONSOLIDATE_MIN_PAIRS)}"
      f" of {len(rows_out)}")
    p("")
    # ---- every pair the ledger's own theta WOULD have joined ---------------
    joinable = [r for r in rows_out
                if r["cos_ab"] != "" and float(r["cos_ab"]) >= 0.38]
    p(f"PAIRS whose two banks agree at >= 0.38 TODAY (the ledger's bracket's "
      f"floor): {len(joinable)}")
    for r in sorted(joinable, key=lambda x: -float(x["cos_ab"])):
        p(f"    visit {r['visit_id']:4d} {r['key_a']} -> {r['key_b']}  "
          f"gap_s {r['gap_s']:9.2f} [{r['gap_band']}]  cos_ab {r['cos_ab']} "
          f"cos_ba {r['cos_ba']}  protos {r['protos_a']}/{r['protos_b']}  "
          f"edge_joined {r['edge_joined']}")
    p("")
    # ---- the composed cosine's SYMMETRY, verified rather than assumed -----
    both = [r for r in rows_out if r["cos_ab"] != "" and r["cos_ba"] != ""]
    diffs = [abs(float(r["cos_ab"]) - float(r["cos_ba"])) for r in both]
    p(f"COSINE SYMMETRY: {len(both)} pairs have a cosine in both directions; "
      f"max |cos_ab - cos_ba| = {max(diffs) if diffs else 'n/a'}")
    p("  (equal is EXPECTED here and is not an assumption: `evidence` loaded 0 "
      "on every pid, so both directions max over the same two bank sets. If "
      "`evidence` were ever non-empty the two would part and both numbers "
      "would be needed.)")
    p("")
    # ---- the multi-key visits' identities, by COUNT and never by label ----
    multi = [v for v in allvisits if len(v["keys"]) > 1]
    idc = defaultdict(int)
    for v in multi:
        idc[sum(1 for k in v["keys"] if k.startswith("id:"))] += 1
    p(f"MULTI-KEY VISITS: {len(multi)}; distinct id: keys per visit -> "
      f"{dict(sorted(idc.items()))} (results 111's discriminator: every "
      f"multi-key visit resolved to at most ONE identity -- reproduced here as "
      f"max {max(idc)} id: key per visit)")
    p(f"  prefix census over the multi-key visits' keys: "
      f"{dict(sorted(((lambda c: c)( {p2: sum(1 for v in multi for k in v['keys'] if k.split(':')[0] == p2) for p2 in ('anon','id','tr')} )).items()))}")
    p("")
    # ---- the motion instrument's own coverage, split by cause -------------
    first_pose = pose.ts[0]
    before = sum(1 for r in rows_out
                 if parse_ts(r["b_first_enter"]) < first_pose)
    unknown = [r for r in rows_out if not r["motion_known"]]
    p(f"MOTION COVERAGE: {len(unknown)} of {len(rows_out)} pairs read UNKNOWN. "
      f"Of those, {sum(1 for r in unknown if parse_ts(r['b_first_enter']) < first_pose)} "
      f"are before body.pose's first row ({pose.rows[0]['ts']}) and "
      f"{len(unknown) - sum(1 for r in unknown if parse_ts(r['b_first_enter']) < first_pose)} "
      f"are inside its span with no row within POSE_MAX_AGE_S "
      f"{POSE_MAX_AGE_S:g}s of either endpoint (the feed's own gaps). "
      f"({before} pairs in total predate the feed.)")
    bd = [r["bumps_delta"] for r in rows_out if r["bumps_delta"] is not None]
    p(f"  SECOND, INDEPENDENT MOTION INSTRUMENT (perception's own pose-derived "
      f"viewpoint bumps, `stage_counters.\"persons.tracker.camera_motion\".bumps`, "
      f"delta across the gap): readable on {len(bd)} of {len(rows_out)} pairs; "
      f"non-zero on {sum(1 for x in bd if x > 0)}")
    p("")
    report_census(inwin, rows_out, out)
    return 0


def _merge_routes(pids, ledger) -> dict:
    """The route census, with NO default. `by` is absent on every restored
    record and inventing `merge_into` for it would manufacture an answer the
    store does not hold -- see the `merge route` note in `run`."""
    c = defaultdict(int)
    for q in pids:
        rec = ledger.merged.get(q)
        if rec:
            c[str(rec.get("by", "<route not recorded>"))] += 1
    return dict(c)


def _tab(rows, key, out, title, order=None):
    p = lambda *a: print(*a, file=out, flush=True)  # noqa: E731
    c = defaultdict(int)
    for r in rows:
        c[r[key]] += 1
    p(f"  {title}   (n {len(rows)})")
    keys = order or sorted(c, key=lambda k: -c[k])
    for k in keys:
        if k in c or order:
            n = c.get(k, 0)
            p(f"      {str(k):26s} {n:5d}  {100*n/max(1,len(rows)):5.1f}%")
    extra = [k for k in c if order and k not in order]
    for k in extra:
        p(f"      {str(k):26s} {c[k]:5d}  (not in the stated order)")
    return c


def report_census(inwin, allpairs, out) -> None:
    p = lambda *a: print(*a, file=out, flush=True)  # noqa: E731
    bandnames = [b[0] for b in BANDS]
    cosnames = [c[0] for c in COS_BANDS]
    for label, rows in ((f"POPULATION (last {WINDOW_DAYS} d)", inwin),
                        ("CONTROL (all-time)", allpairs)):
        p(f"== {label} ==")
        _tab(rows, "gap_band", out, "gap_s band (the brief's definition)", bandnames)
        _tab(rows, "gap_sighting_band", out,
             f"gap band with the {LEAVE_LAG_FLOOR_S:g}s leave lag removed", bandnames)
        _tab(rows, "a_last_event_kind", out, "which event k_i's LAST one was")
        _tab(rows, "cos_band", out, "prototype agreement TODAY (bank-only)", cosnames)
        _tab(rows, "prefix_b", out, "successor key prefix")
        _tab(rows, "prefix_a", out, "predecessor key prefix")
        known = [r for r in rows if r["motion_known"]]
        n_m = sum(1 for r in known if r["motion_gt_10deg"])
        p(f"  head motion > {MOTION_DEG} deg in the gap: {n_m} of {len(known)} "
          f"pairs WITH a pose reading "
          f"({100*n_m/max(1,len(known)):.1f}%); motion UNKNOWN on "
          f"{len(rows)-len(known)} of {len(rows)}")
        fk = [r for r in rows if r["fault_known"]]
        n_f = sum(1 for r in fk if r["fault_in_gap"])
        p(f"  ingest fault in the gap: {n_f} of {len(fk)} pairs with a reading "
          f"({100*n_f/max(1,len(fk)):.1f}%); UNKNOWN on {len(rows)-len(fk)}")
        n_e = sum(1 for r in rows if r["edge_joined"])
        p(f"  joined by a recorded edge: {n_e} of {len(rows)} "
          f"({100*n_e/max(1,len(rows)):.1f}%)")
        p("")
        p("  CROSS-TABULATION: gap band x prototype agreement (the lever table)")
        p("      " + "".join(f"{c[:14]:>16s}" for c in cosnames) + f"{'total':>8s}")
        for bn in bandnames:
            line = f"  {bn:<14s}"
            tot = 0
            for cn in cosnames:
                n = sum(1 for r in rows if r["gap_band"] == bn and r["cos_band"] == cn)
                tot += n
                line += f"{n:>16d}"
            p(line + f"{tot:>8d}")
        p("")
        p("  CROSS-TABULATION: the LEAVE-LAG-CORRECTED gap band x prototype "
          "agreement")
        p("      " + "".join(f"{c[:14]:>16s}" for c in cosnames) + f"{'total':>8s}")
        for bn in bandnames:
            line = f"  {bn:<14s}"
            tot = 0
            for cn in cosnames:
                n = sum(1 for r in rows
                        if r["gap_sighting_band"] == bn and r["cos_band"] == cn)
                tot += n
                line += f"{n:>16d}"
            p(line + f"{tot:>8d}")
        p("")
        p("  CROSS-TABULATION: gap band x successor prefix "
          "(tr: = resurrection failed, anon: = the ledger minted)")
        prefs = sorted({r["prefix_b"] for r in rows})
        p("      " + "".join(f"{x:>12s}" for x in prefs) + f"{'total':>8s}")
        for bn in bandnames:
            line = f"  {bn:<14s}"
            tot = 0
            for x in prefs:
                n = sum(1 for r in rows if r["gap_band"] == bn and r["prefix_b"] == x)
                tot += n
                line += f"{n:>12d}"
            p(line + f"{tot:>8d}")
        p("")


# ======================================================================
# 6. the self-check: a fixture pair built BY CALLING THE WRITER
# ======================================================================

def _fixture_case(name: str, plan, out) -> list[dict]:
    """One synthetic visit, built BY CALLING THE WRITERS.

    `plan` is `[(track_id, pid_or_None, start_s, dur_s)]` on a 0.125 s grid (the
    live tick). Every row this returns came out of
    `room.RoomStage._ledger_event` after `people.PeopleModel.tick` decided the
    event and `track.Track.observe` recorded the detection -- so the rows carry
    the writers' own spelling of every key and a reader that invented a name
    fails here. Nothing touches the live store: the sink is a list.
    """
    from perception.people import PeopleModel
    from perception.room import RoomStage
    from perception.track import STATUS_IDENTIFYING, Track

    captured: list[dict] = []

    class CaptureStore:
        def append(self, row, writer=None):
            captured.append(dict(row))

    t0_wall = datetime(2026, 9, 26, 12, 0, 0, tzinfo=timezone.utc).timestamp()
    wall = {"t": t0_wall}
    stage = RoomStage(persons=None, store=CaptureStore(), wall=lambda: wall["t"],
                      entities=False)
    model = PeopleModel()

    tracks = {}
    for i, (tid, pid, start, dur) in enumerate(plan):
        t = Track(track_id=tid, bbox=(100.0 + 220 * i, 100.0, 300.0 + 220 * i, 300.0),
                  landmarks=None, score=0.9, yaw_ratio=0.1, eye_roll_deg=0.0,
                  first_seen=start, last_seen=start)
        t.pid = pid
        t.pid_minted = pid is not None
        t.status = STATUS_IDENTIFYING
        tracks[tid] = (t, start, start + dur)

    STEP = 0.125
    end = max(e for _t, _s, e in tracks.values()) + 200.0
    t = 0.0
    while t <= end:
        live = []
        for tid, (tr, s, e) in tracks.items():
            if s <= t <= e:
                tr.observe(bbox=tr.bbox, landmarks=None, score=0.9,
                           yaw_ratio=0.1, eye_roll_deg=0.0, now=t)
                live.append(tr)
        for ev in model.tick(live, t):
            stage._ledger_event(ev)
        t += STEP
        wall["t"] = t0_wall + t
    return captured


def selfcheck(out) -> int:
    """A zero in any band is not believed until a fixture lands in it.

    Six bands, six fixture cases, each one driven through the writers. The cases
    also establish a STRUCTURAL fact about the bands that the live table cannot
    state on its own: at GAP_S 30 a pair's `gap_s` can only exceed 30 s when a
    THIRD key's episode bridges the visit, because the visit boundary is 30 s of
    nobody-present measured from the latest episode end. The `30-120` and `>120`
    cases therefore need three keys, and that is not a fixture convenience -- it
    is what those bands MEAN.
    """
    p = lambda *a: print(*a, file=out, flush=True)  # noqa: E731
    from perception.people import PeopleModel, entity_key
    from perception.persons import MINT_FRAMES as MF
    from perception.persons import MINT_WINDOW_S as MW
    from perception.track import STATUS_IDENTIFYING, Track

    assert (MF, MW) == (MINT_FRAMES, MINT_WINDOW_S), (MF, MW)
    p(f"  constants read from the writers: MINT_FRAMES {MF}, MINT_WINDOW_S {MW}, "
      f"PERSON_TTL_S {PERSON_TTL_S}, PERSON_LEAVE_HOLD_S {PERSON_LEAVE_HOLD_S}, "
      f"leave-lag floor {LEAVE_LAG_FLOOR_S:g}s")

    # (name, plan, the band this case is built to land in)
    #  plan entries: (track_id, pid, start_s, dur_s)
    cases = [
        ("overlap: b enters while a is still held present",
         [("aaa1", "fixa1", 0.0, 3.0), ("bbb1", "fixb1", 10.0, 3.0)], "overlap(<0)"),
        ("0-4 s: b's enter lands just after a's leave",
         [("aaa2", "fixa2", 0.0, 3.0), ("bbb2", "fixb2", 44.5, 3.0)], "0-4"),
        ("4-10 s",
         [("aaa3", "fixa3", 0.0, 3.0), ("bbb3", "fixb3", 50.0, 3.0)], "4-10"),
        ("10-30 s",
         [("aaa4", "fixa4", 0.0, 3.0), ("bbb4", "fixb4", 60.0, 3.0)], "10-30"),
        ("30-120 s: needs a third, long-lived key to bridge the visit",
         [("xxx5", "fixx5", 0.0, 200.0), ("aaa5", "fixa5", 5.0, 3.0),
          ("bbb5", "fixb5", 120.0, 3.0)], "30-120"),
        (">120 s: same shape, a longer bridge",
         [("xxx6", "fixx6", 0.0, 320.0), ("aaa6", "fixa6", 5.0, 3.0),
          ("bbb6", "fixb6", 240.0, 3.0)], ">120"),
        ("a tr: successor: a track with no pid at all",
         [("aaa7", "fixa7", 0.0, 3.0), ("ccc7", None, 50.0, 3.0)], "4-10"),
    ]

    hit_bands: set[str] = set()
    hit_prefixes: set[str] = set()
    failures: list[str] = []
    for name, plan, want in cases:
        rows = _fixture_case(name, plan, out)
        kinds = defaultdict(int)
        for r in rows:
            kinds[r["event"]] += 1
        recs = [{"id": i, "ts": r["at"], "ev": r["event"], "key": r["key"],
                 "pid": r.get("pid"), "identity": r.get("identity"),
                 "was_key": r.get("was_key"), "retired_from": r.get("retired_from"),
                 "present_s": r.get("present_s"), "away_s": r.get("away_s")}
                for i, r in enumerate(rows)]
        edges, episodes, by_key, _ec = build(recs)
        vs = visits_at(episodes, GAP_S)
        pairs = []
        for v in vs:
            if len(v["keys"]) < 2:
                continue
            order, firsts, lasts = ordered_keys(v, by_key)
            for i in range(len(order) - 1):
                a, b = order[i], order[i + 1]
                gap, corr = pair_gaps(lasts[a], firsts[b][0])
                pairs.append((a, b, gap, band_of(gap), corr, band_of(corr),
                              lasts[a][1]))
        p(f"    case {name!r}")
        p(f"      writer rows {len(rows)} {dict(kinds)}; episodes {len(episodes)}; "
          f"visits {len(vs)} keys/visit {[len(v['keys']) for v in vs]}")
        for a, b, gap, bnd, corr, cbnd, kind in pairs:
            p(f"        {a} -> {b}   gap_s {gap:9.2f} [{bnd}]   "
              f"minus leave lag {corr:9.2f} [{cbnd}]   k_i's last event {kind}")
            hit_bands.add(bnd)
            hit_prefixes.add(b.split(":")[0])
        if want not in {x[3] for x in pairs}:
            failures.append(f"case {name!r} did not land in {want}: "
                            f"{[x[3] for x in pairs]}")
    p(f"  bands the fixtures landed in: {sorted(hit_bands)}")
    p(f"  successor prefixes the fixtures produced: {sorted(hit_prefixes)}")
    want_all = {b[0] for b in BANDS}
    missing = want_all - hit_bands
    p(f"  bands NOT reachable by any fixture: {sorted(missing) or 'none'}")
    # the must-fail half: a reader that asks for the dataclass's field name
    # rather than the row's finds nothing, which is what makes the rest mean
    # something.
    rows = _fixture_case("must-fail control",
                         [("zzz9", "fixz9", 0.0, 3.0)], out)
    wrong = [r for r in rows if "type" in r]
    p(f"  MUST-FAIL control: rows carrying the key 'type' (the Event dataclass's "
      f"field, not the row's): {len(wrong)} of {len(rows)} -- a reader that asked "
      f"for '$.type' would count 0 for ever")
    assert not wrong, wrong
    t = Track(track_id="q", bbox=(0.0, 0.0, 1.0, 1.0), landmarks=None, score=1.0,
              yaw_ratio=0.0, eye_roll_deg=0.0, first_seen=0.0, last_seen=0.0)
    t.status = STATUS_IDENTIFYING
    assert entity_key(t) == "tr:q", entity_key(t)
    t.pid = "abc"
    assert entity_key(t) == "anon:abc", entity_key(t)
    p("  entity_key, from the writer: no pid -> tr:, pid -> anon: (rules 5's "
      "keying ladder)")
    if failures:
        for f in failures:
            p(f"  SELFCHECK FAIL: {f}")
        return 1
    p("  SELFCHECK PASS: every gap band was reached by a fixture built from the "
      "writers")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--symmetry", action="store_true",
                    help="print both directions of the composed pairwise cosine")
    ap.add_argument("--log", default=str(OUT / "churn_pairs.log"))
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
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
            print("== SELFCHECK: the fixture, built by calling the writer ==",
                  file=out, flush=True)
            return selfcheck(out)
        rc = run(out, OUT / "pairs.tsv")
        print("== SELFCHECK, in the same run ==", file=out, flush=True)
        selfcheck(out)
        return rc


if __name__ == "__main__":
    sys.exit(main())
