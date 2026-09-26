#!/usr/bin/env python3
"""Task 113 Part A.5: the phantom census. Read-only, no restart, no publish.

WHY THIS PART EXISTS. Ryan's own words, which reframe the task: "Most of the
face ids have been false positives unfortunately", and asked which way: "Either
my face in different lighting or a hallucination of background detail or a
picture on the wall. Only a few were genuinely another person." So the pids are
not all one person's churn; some are PHANTOMS -- background detail and a picture
on a wall, minted as people.

WHAT IT MEASURES, per pid, over every pid the store knows about: the mint
metadata's bbox and bearing (read by the writer's DECLARED keys), the entity
row's bearing and the range over the pid's life, life span and presence, the
brightness bucket, and the class STATIC against MOVING -- with the 486 pairs of
Part A split by EACH SIDE's class.

THREE THINGS THE RULING ASKED ME TO CHECK RATHER THAN ASSUME, AND ALL THREE
CHANGED THE TABLE. They are in the results in full; in brief:

  1. `motion_validated` IS NOT PERSISTED. `track.py:882` puts it in the track's
     `as_dict`, `people.py:1451` puts that under `"tracks"` in the stage
     snapshot, and NOTHING publishes it: `room.py` reads the snapshot
     (`:593`) and its entity row (`:1010-1047`) and `state.room_now` payload
     carry no track list. Row census agrees: 0 ledger rows and 0 state rows
     contain the string. So "never motion_validated" is NOT a column here and
     the discriminator is a NAMED LIMIT, as the ruling directed.
  2. THE HEAD-YAW CORRECTION IS UNAVAILABLE FOR EVERY PERSON ROW, not only the
     historical ones: `body_yaw_deg`, `head_yaw_deg`, `yaw_frame` and
     `pose_age_s` are non-null on 67 OBJECT rows and on 0 of 871 person rows.
     So every bearing below is the uncorrected camera-frame bearing.
  3. ATTENTIVENESS IS RECORDED AT THE MINT. A.3 established it is unrecoverable
     at an arbitrary moment and that stands, but `mint.json` carries
     `attentive` for 130 pids at the instant of the mint. The ruling said to
     carry the limit and not re-derive it; this is not a re-derivation, it is a
     surface the limit did not cover, and it is reported as such.

THE DIRECTION OF ERROR IS THE OPPOSITE OF THE ONE THE RULING EXPECTED, and that
is the most important sentence in this file. With `motion_validated` absent, the
only motion evidence per pid is TWO bearing samples -- the mint and the last
sighting. Two samples can only UNDER-state motion, so STATIC built on them is an
UPPER bound on phantoms, not the lower bound "never motion_validated" would have
given. Nothing in the record yields a lower bound, because the quantity that
would have is not persisted.

Privacy: counts, bearings, prefixes, classes, `id:<n>` ordinals. No label is
read into a column (`mint.json`'s `label` is reduced to a 0/1 before anything is
printed), no embedding, no `SELECT json`, no `SELECT *`, `state` keys by prefix
only. The mint archive's `face.jpg` and `frame.jpg` are NEVER opened; only
`mint.json` is read.

    /home/ryan/Repos/Hexapod/.venv/bin/python bench/113/gx10-1/phantom_census.py
    /home/ryan/Repos/Hexapod/.venv/bin/python bench/113/gx10-1/phantom_census.py --selfcheck
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path("/home/ryan/Repos/Hexapod")
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "perception" / "src"))
sys.path.insert(0, str(REPO / "brain" / "src"))

import churn_pairs as CP  # noqa: E402  -- Part A's visit construction, imported

DB_URI = CP.DB_URI
MINTS = os.path.expanduser("~/bench-archive/perception/mints")

#: The compensation era boundary: `body.pose`'s first row. Before it
#: `HeadPoseMotion` degraded to `NoCameraMotion` on every tick
#: (`track.py:460-465`), so a pan moved a static object's centre and would have
#: set `motion_validated` -- which is why that flag, even if it were persisted,
#: would miss exactly the early phantoms.
ERA_BOUNDARY = "2026-09-15T00:11:42.222Z"

#: Life bars, both the system's own numbers rather than round ones:
#: `ANON_WAKE_DWELL_S` 20.0 (persons.py:175) is what the system itself calls
#: long enough to care about a stranger, and `GRAVEYARD_PURGE_S` 300.0
#: (track.py:319) is the tracker's own long horizon.
LIFE_BARS = (20.0, 300.0)
#: Sensitivity bars on the bearing span, beside the derived one.
SPAN_BARS_DEG = (1.0, 2.0)
#: "No conversation while it was present": the bar is the enter/leave
#: hysteresis' own scale rather than a round number -- `PERSON_TTL_S` 30 +
#: `PERSON_LEAVE_HOLD_S` 12 = 42 s is how long the room model itself waits
#: before it believes somebody has gone, x10 for a conversation's scale.
QUIET_BAR_S = 420.0

#: Only predicates named here may drop a pid or a pair. Empty: the population is
#: every pid the store knows about, and nothing is cleaned by value.
EXCLUSIONS: tuple[str, ...] = ()


def p_factory(out):
    def p(*a):
        print(*a, file=out, flush=True)
    return p


# ======================================================================
# the writer's own geometry
# ======================================================================

def bar_deg_at(bearing_deg: float) -> float:
    """`MIN_BBOX_MOTION_PX` expressed in degrees AT THIS BEARING.

    The bar is a PIXEL range (`pixel_scale.py:70`, upstream's reason: "picture
    frames and other static YuNet hallucinations never cross this bar"), and the
    pinhole compresses degrees per pixel towards the frame edge, so one number
    would be wrong everywhere but the axis. Computed through the writer's own
    `room.bearing_rad` and `pixel_scale.focal_px`, never re-derived here.
    """
    from perception.pixel_scale import DECODED_W, MIN_BBOX_MOTION_PX, focal_px
    from perception.room import bearing_rad
    # invert the pinhole: x = W/2 + f * tan(theta)
    f = focal_px(DECODED_W)
    x = DECODED_W / 2.0 + f * math.tan(math.radians(bearing_deg))
    x = min(max(x, 0.0), float(DECODED_W))
    return abs(math.degrees(bearing_rad(x + MIN_BBOX_MOTION_PX, DECODED_W)
                            - bearing_rad(x, DECODED_W)))


def era_of(first_iso: str | None, last_iso: str | None) -> str:
    """`pre`, `post`, or `spans` -- a pid whose life crosses the boundary is its
    OWN group and is never assigned to one side (the ruling's term 2)."""
    if not first_iso or not last_iso:
        return "unknown"
    if last_iso < ERA_BOUNDARY:
        return "pre"
    if first_iso >= ERA_BOUNDARY:
        return "post"
    return "spans"


# ======================================================================
# 1. the census
# ======================================================================

def census(db, out) -> dict:
    p = p_factory(out)
    q = db.execute
    p("=" * 78)
    p("CENSUS A.5-1: IS `motion_validated` PERSISTED? (the ruling's term 3)")
    p("  FROM THE WRITER'S SOURCE FIRST, because a 'no writer' claim is "
      "established from the writer and not from a row census:")
    p("    track.py:882   `\"motion_validated\": self.motion_validated` -- in "
      "Track.as_dict")
    p("    track.py:1236  TrackManager.snapshot returns [t.as_dict(now) ...]")
    p("    people.py:1451 PersonsStage.snapshot puts it under \"tracks\"")
    p("    room.py:593    RoomStage reads that snapshot ...")
    p("    room.py:1010-1047 ... and the person entity row it builds carries "
      "kind/last_seen/confidence/source/frame/label/yaw AND NO TRACK LIST")
    for name in ("motion_validated", "tracks"):
        nl = q("SELECT COUNT(*) FROM ledger WHERE json LIKE ?",
               (f"%{name}%",)).fetchone()[0]
        ns = q("SELECT COUNT(*) FROM state WHERE json LIKE ?",
               (f"%{name}%",)).fetchone()[0]
        p(f"  ROW CENSUS AGREES: {name!r} in {nl} ledger rows and {ns} state rows")
    n_mot = q("SELECT COUNT(*) FROM ledger WHERE json LIKE ?",
              ("%motion%",)).fetchone()[0]
    p(f"  control, that the LIKE reader finds a name that IS published: "
      f"'motion' -> {n_mot} ledger rows")
    p("  VERDICT: not a column. 'never motion_validated' is a NAMED LIMIT.")
    p("")
    p("CENSUS A.5-2: THE HEAD-YAW CORRECTION, BY ENTITY KIND (the ruling's "
      "term 4)")
    for col in ("body_yaw_deg", "head_yaw_deg", "yaw_frame", "pose_age_s"):
        rows = q(f"SELECT kind, COUNT(*), SUM({col} IS NOT NULL) FROM entities "
                 f"GROUP BY 1 ORDER BY 1").fetchall()
        p(f"    {col:14s} (kind, rows, non-null): {rows}")
    p("  So the correction is available on 67 OBJECT rows and 0 of 871 PERSON "
      "rows -- unavailable for the WHOLE person population, not only the "
      "historical part. Every bearing below is the uncorrected camera-frame "
      "bearing that `room.py:1046` writes.")
    p("")
    p("CENSUS A.5-3: WHERE THE PER-PID GEOMETRY ACTUALLY LIVES")
    p("  a) the mint metadata is NOT in the store:")
    n_mint = q("SELECT COUNT(*) FROM ledger WHERE json LIKE ?",
               ("%mint%",)).fetchone()[0]
    n_boot = q("SELECT COUNT(*) FROM ledger WHERE json LIKE ? AND "
               "source='perception' AND "
               "json_extract(json,'$.event')='tick_started'",
               ("%mint%",)).fetchone()[0]
    p(f"     ledger LIKE '%mint%' -> {n_mint} rows, of which "
      f"perception/tick_started (the BOOT row's constants) -> {n_boot}")
    p(f"     it lives in `{MINTS}/<pid>/mint.json` (task 35 Part D). "
      f"face.jpg and frame.jpg are NEVER opened by this script.")
    p("  b) a person row carries NO bearing history: the presence events have "
      "no bearing key at all (Part A's field census), and `bearing_rad` "
      "appears on `object.enter` only:")
    p("     %s" % (q("SELECT json_extract(json,'$.event'), COUNT(*) FROM ledger "
                     "WHERE source='perception' AND json LIKE ? "
                     "GROUP BY 1", ("%bearing_rad%",)).fetchall(),))
    p("     json_type control on a presence row's bearing: %s" % (q(
        "SELECT json_type(json,'$.bearing_deg'), COUNT(*) FROM ledger WHERE "
        "source='perception' AND json_extract(json,'$.event') IN "
        "('person.enter','person.reappear','person.leave') GROUP BY 1"
    ).fetchall(),))
    p("  c) so the bearing series per pid is TWO SAMPLES at most: the mint's "
      "`bearing_deg` and the entity row's `yaw`. Both come from the same "
      "writer function -- `room.bearing_rad` on the bbox centre "
      "(`room.py:1046` and `people.py:1281-1289`) -- so they are the same "
      "quantity in the same frame and are comparable.")
    p("")
    p("CENSUS A.5-4: THE PID POPULATIONS, each with its query")
    pops = {}
    pops["any perception row"] = q(
        "SELECT COUNT(DISTINCT json_extract(json,'$.pid')) FROM ledger "
        "WHERE source='perception'").fetchone()[0]
    pops["presence rows"] = q(
        "SELECT COUNT(DISTINCT json_extract(json,'$.pid')) FROM ledger WHERE "
        "source='perception' AND json_extract(json,'$.event') IN "
        "('person.enter','person.reappear','person.leave',"
        "'person.identity_resolved')").fetchone()[0]
    pops["entities anon: rows"] = q(
        "SELECT COUNT(*) FROM entities WHERE kind='person' AND key LIKE 'anon:%'"
    ).fetchone()[0]
    pops["face_prototypes person_keys"] = q(
        "SELECT COUNT(DISTINCT person_key) FROM face_prototypes").fetchone()[0]
    pops["mint.json files"] = len(glob.glob(os.path.join(MINTS, "*", "mint.json")))
    pops["resolved pids"] = q(
        "SELECT COUNT(DISTINCT json_extract(json,'$.pid')) FROM ledger WHERE "
        "source='perception' AND "
        "json_extract(json,'$.event')='person.identity_resolved'").fetchone()[0]
    for k, v in pops.items():
        p(f"    {k:34s} {v}")
    p("  NOTE the mint archive is a RING -- MAX_MINTS 256 or MAX_TOTAL_BYTES "
      "64 MB (mint_crops.py:154-155) -- so 130 files is a LIVING SET, not a "
      "total, and a count equal to a cap would be a cap. 130 < 256 and the tree "
      f"is {round(sum(os.path.getsize(f) for f in glob.glob(os.path.join(MINTS,'*','*')))/1e6,1)} MB < 64 MB, so "
      "neither bound is binding today; but a mint DROPPED on resolution or "
      "expiry (mint_crops.drop) leaves no file, so absence of a mint.json is "
      "not absence of a mint.")
    p("")
    p("CENSUS A.5-5: `entities.yaw`, the second bearing sample")
    p("    typeof census (a NULL claim is checked against = '' in the same "
      "query): %s" % (q(
          "SELECT typeof(yaw), COUNT(*), SUM(yaw IS NULL), "
          "SUM(typeof(yaw)='text' AND yaw='') FROM entities WHERE kind='person' "
          "GROUP BY 1").fetchall(),))
    p("    range, radians: %s" % (q(
        "SELECT MIN(yaw), MAX(yaw) FROM entities WHERE kind='person' AND "
        "yaw IS NOT NULL").fetchone(),))
    p("")
    p("CENSUS A.5-6: HIS CONVERSATION, for the co-presence discriminator")
    p("    turns by session (counts and stamps only, NEVER text). The bench "
      "sessions are excluded by `session_id` BEFORE anything is counted "
      "(CLAUDE.md); his are `reachy` and `reachy-iv`:")
    tot = 0
    for s, n, a, b in q("SELECT session_id, COUNT(*), MIN(ts), MAX(ts) FROM turns "
                        "GROUP BY 1 ORDER BY 2 DESC LIMIT 6"):
        p(f"      {str(s)[:18]:20s} {n:5d}  {a[:19]} .. {b[:19]}")
        tot += n
    n_sess = q("SELECT COUNT(DISTINCT session_id) FROM turns").fetchone()[0]
    n_his = q("SELECT COUNT(*) FROM turns WHERE session_id IN (?,?)",
              ("reachy", "reachy-iv")).fetchone()[0]
    n_all = q("SELECT COUNT(*) FROM turns").fetchone()[0]
    p(f"      ... {n_sess} sessions in all; his two hold {n_his} of {n_all} turns")
    p("    and he spoke on EVERY day of the presence history, so 'a day with "
      "presence and no conversation' can never fire; the discriminator has to "
      "be the gap to the NEAREST turn, not the day:")
    for r in q("SELECT substr(ts,1,10), COUNT(*) FROM turns WHERE session_id IN "
               "('reachy','reachy-iv') AND ts >= '2026-09-12' GROUP BY 1 "
               "ORDER BY 1"):
        p(f"      {r[0]} turns {r[1]}")
    p("=" * 78)
    p("")
    return pops


# ======================================================================
# 2. the per-pid table
# ======================================================================

def load_mints(out) -> dict:
    """`mint.json` read BY ITS DECLARED KEYS (`mint_crops.py:434-441` plus the
    caller's meta at `people.py:1290-1300`). `label` is reduced to a 0/1 here
    and the string never leaves this function."""
    p = p_factory(out)
    declared = ("pid", "at", "frame_wh", "bbox", "crop_box", "track_id",
                "bearing_deg", "score", "yaw_ratio", "eye_roll_deg", "quality",
                "attentive", "status", "sightings", "detections_in_window",
                "bytes", "label")
    out_map: dict[str, dict] = {}
    seen_keys: dict[str, int] = defaultdict(int)
    bad = 0
    for path in sorted(glob.glob(os.path.join(MINTS, "*", "mint.json"))):
        try:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
        except Exception:
            bad += 1
            continue
        for k in d:
            seen_keys[k] += 1
        pid = str(d.get("pid") or "")
        if not pid:
            bad += 1
            continue
        bbox = d.get("bbox") or []
        wh = d.get("frame_wh") or [None, None]
        short = None
        if len(bbox) == 4:
            short = round(min(abs(bbox[2] - bbox[0]), abs(bbox[3] - bbox[1])), 2)
        out_map[pid] = {
            "mint_at": d.get("at"),
            "mint_bearing_deg": d.get("bearing_deg"),
            "mint_bbox_short_px": short,
            "mint_bbox_cx": (round((bbox[0] + bbox[2]) / 2.0, 2)
                             if len(bbox) == 4 else None),
            "mint_frame_w": wh[0] if wh else None,
            "mint_attentive": (None if d.get("attentive") is None
                               else int(bool(d.get("attentive")))),
            "mint_quality": d.get("quality"),
            "mint_score": d.get("score"),
            "mint_yaw_ratio": d.get("yaw_ratio"),
            "mint_eye_roll_deg": d.get("eye_roll_deg"),
            "mint_sightings": d.get("sightings"),
            "mint_detections_in_window": d.get("detections_in_window"),
            "mint_status": d.get("status"),
            # NEVER the label itself.
            "mint_has_label": int(d.get("label") is not None),
        }
    p(f"  mint.json files read: {len(out_map)} ({bad} unreadable or pid-less)")
    p(f"  DECLARED keys (mint_crops.py:434-441 + people.py:1290-1300): "
      f"{list(declared)}")
    p(f"  keys actually present, with counts: {dict(sorted(seen_keys.items()))}")
    missing = [k for k in declared if k not in seen_keys]
    extra = [k for k in seen_keys if k not in declared]
    p(f"  declared-but-absent: {missing or 'none'};  present-but-undeclared: "
      f"{extra or 'none'}")
    p(f"  `label` is reduced to a 0/1 inside the loader; non-null on "
      f"{sum(v['mint_has_label'] for v in out_map.values())} of "
      f"{len(out_map)} mints, and the string is never returned.")
    return out_map


def run(out, tsv_path: Path) -> int:
    p = p_factory(out)
    p(f"# task 113 Part A.5, gx10-1, run at {CP.iso(time.time())}")
    p(f"# store {CP.DB_PATH} opened {DB_URI};  mints {MINTS} (mint.json only)")
    p(f"# ERA_BOUNDARY {ERA_BOUNDARY}  LIFE_BARS {LIFE_BARS}  "
      f"SPAN_BARS_DEG {SPAN_BARS_DEG}  QUIET_BAR_S {QUIET_BAR_S:g}  "
      f"EXCLUSIONS {EXCLUSIONS!r}")
    p("")
    db = sqlite3.connect(DB_URI, uri=True)
    pops = census(db, out)
    p("MINT METADATA")
    mints = load_mints(out)
    p("")

    # ---- the presence timeline, Part A's construction, imported -----------
    cols = ("id", "ts", "ev", "key", "pid", "identity", "was_key",
            "retired_from", "present_s", "away_s")
    recs = [dict(zip(cols, r)) for r in db.execute(CP.PRESENCE_SQL)]
    per_pid: dict[str, dict] = defaultdict(
        lambda: {"n_enter": 0, "n_reappear": 0, "n_leave": 0, "n_resolved": 0,
                 "present_s": 0.0, "first": None, "last": None, "keys": set(),
                 "days": set()})
    for r in recs:
        pid = r["pid"]
        if not pid:
            continue
        d = per_pid[pid]
        ev = r["ev"]
        d["n_enter"] += ev == "person.enter"
        d["n_reappear"] += ev == "person.reappear"
        d["n_leave"] += ev == "person.leave"
        d["n_resolved"] += ev == "person.identity_resolved"
        if ev == "person.leave" and r["present_s"] is not None:
            # A.3's reconstruction: the sighted span is present_s minus the
            # 42 s leave lag, which A.3 validated by fixture and against
            # MIN(present_s) = 42.001 over all 933 leave rows.
            d["present_s"] += max(0.0, float(r["present_s"]) - CP.LEAVE_LAG_FLOOR_S)
        d["first"] = r["ts"] if d["first"] is None else min(d["first"], r["ts"])
        d["last"] = r["ts"] if d["last"] is None else max(d["last"], r["ts"])
        d["keys"].add(r["key"])
        d["days"].add(r["ts"][:10])

    # ---- the entity rows -------------------------------------------------
    ent: dict[str, dict] = {}
    for key, ts, last_seen, yaw, conf, fpi, mi, rr in db.execute(
            "SELECT key, ts, last_seen, yaw, confidence, face_person_id, "
            "merged_into, retired_reason FROM entities WHERE kind='person' AND "
            "key LIKE 'anon:%' ORDER BY key"):
        pid = key[5:]
        ent[pid] = {
            "entity_ts": ts, "entity_last_seen": last_seen,
            "entity_bearing_deg": (None if yaw is None
                                   else round(math.degrees(float(yaw)), 3)),
            "entity_confidence": conf,
            # text columns reduced to flags; no value printed
            "has_face_person_id": int(fpi is not None),
            "has_merged_into": int(mi is not None),
            "has_retired_reason": int(rr is not None),
        }

    # ---- the brightness bucket, from the bank's own bucket key ------------
    bri: dict[str, set] = defaultdict(set)
    for person_key, bucket in db.execute(
            "SELECT person_key, bucket FROM face_prototypes "
            "ORDER BY person_key, prototype_index"):
        if bucket and "," in str(bucket):
            bri[str(person_key)[5:]].add(str(bucket).split(",")[0])
    p(f"brightness bucket, from `face_prototypes.bucket`'s first field "
      f"(BRIGHTNESS_EDGES {(0.30, 0.65)}, persons.py:239): available on "
      f"{len(bri)} pids -- the banked ones only, so it is not a column for the "
      f"population and is reported as a named limit.")

    # ---- his turns, for the co-presence discriminator ---------------------
    his = [CP.parse_ts(r[0]) for r in db.execute(
        "SELECT ts FROM turns WHERE session_id IN ('reachy','reachy-iv') "
        "ORDER BY ts")]
    p(f"his turns (session_id IN ('reachy','reachy-iv')): {len(his)}; "
      f"bench sessions excluded before anything is counted")
    p("")

    import bisect

    def nearest_turn_s(stamps) -> float | None:
        best = None
        for s in stamps:
            t = CP.parse_ts(s)
            i = bisect.bisect_left(his, t)
            for j in (i - 1, i):
                if 0 <= j < len(his):
                    d = abs(his[j] - t)
                    best = d if best is None else min(best, d)
        return None if best is None else round(best, 1)

    # ---- the per-pid rows ------------------------------------------------
    allpids = sorted(set(per_pid) | set(ent) | set(mints))
    header = ("pid", "in_presence", "in_entities", "has_mint", "n_enter",
              "n_reappear", "n_leave", "n_resolved", "resolved",
              "present_s_total", "first_event", "last_event", "presence_span_s",
              "n_days", "n_keys", "entity_ts", "entity_last_seen",
              "entity_life_s", "entity_bearing_deg", "entity_confidence",
              "has_face_person_id", "has_merged_into", "has_retired_reason",
              "mint_at", "mint_bearing_deg", "mint_bbox_short_px",
              "mint_bbox_cx", "mint_frame_w", "mint_attentive", "mint_quality",
              "mint_score", "mint_yaw_ratio", "mint_eye_roll_deg",
              "mint_sightings", "mint_detections_in_window", "mint_status",
              "mint_has_label", "motion_validated_implied",
              "brightness_buckets",
              "bearing_span_deg", "bar_deg", "life_s", "era", "nearest_turn_s",
              "klass", "motion_validated")
    rows = []
    for pid in allpids:
        d = per_pid.get(pid)
        e = ent.get(pid)
        m = mints.get(pid)
        first = (d or {}).get("first")
        last = (d or {}).get("last")
        ets = (e or {}).get("entity_ts")
        els = (e or {}).get("entity_last_seen")
        span = (None if not (first and last)
                else round(CP.parse_ts(last) - CP.parse_ts(first), 1))
        life_e = (None if not (ets and els)
                  else round(CP.parse_ts(els) - CP.parse_ts(ets), 1))
        # LIFE IS THE PRESENCE SPAN, not the entity row's. `entities.ts` and
        # `entities.last_seen` are equal on 459 of 778 person rows (the row is
        # written once and `ts` moves with it), so `entity_life_s` is ~0 for
        # most pids and would silently call every one of them short-lived. The
        # entity figure is kept as its own column and named as a limit; the max
        # is taken so a pid with only the entity record still has a life.
        life = max([x for x in (span, life_e) if x is not None], default=None)
        b_mint = (m or {}).get("mint_bearing_deg")
        b_last = (e or {}).get("entity_bearing_deg")
        span_deg = (None if b_mint is None or b_last is None
                    else round(abs(float(b_last) - float(b_mint)), 4))
        bar = (None if b_last is None else round(bar_deg_at(float(b_last)), 4))
        era_first = first or ets
        era_last = last or els
        klass = classify(span_deg, bar, life)
        stamps = []
        if first:
            stamps.append(first)
        if last:
            stamps.append(last)
        rows.append({
            "pid": pid,
            "in_presence": int(d is not None), "in_entities": int(e is not None),
            "has_mint": int(m is not None),
            "n_enter": (d or {}).get("n_enter", 0),
            "n_reappear": (d or {}).get("n_reappear", 0),
            "n_leave": (d or {}).get("n_leave", 0),
            "n_resolved": (d or {}).get("n_resolved", 0),
            "resolved": int(bool((d or {}).get("n_resolved", 0))),
            "present_s_total": round((d or {}).get("present_s", 0.0), 1),
            "first_event": first or "", "last_event": last or "",
            "presence_span_s": "" if span is None else span,
            "n_days": len((d or {}).get("days", ())),
            "n_keys": len((d or {}).get("keys", ())),
            "entity_ts": ets or "", "entity_last_seen": els or "",
            "entity_life_s": "" if life_e is None else life_e,
            "entity_bearing_deg": "" if b_last is None else b_last,
            "entity_confidence": (e or {}).get("entity_confidence", ""),
            "has_face_person_id": (e or {}).get("has_face_person_id", ""),
            "has_merged_into": (e or {}).get("has_merged_into", ""),
            "has_retired_reason": (e or {}).get("has_retired_reason", ""),
            "brightness_buckets": ",".join(sorted(bri.get(pid, ()))) or "",
            "bearing_span_deg": "" if span_deg is None else span_deg,
            "bar_deg": "" if bar is None else bar,
            "life_s": "" if life is None else life,
            "era": era_of(era_first, era_last),
            "nearest_turn_s": ("" if not stamps
                               else nearest_turn_s(stamps)),
            "klass": klass,
            # The ruling's term 3: the flag itself is not persisted, and the
            # row says so -- but see `motion_validated_implied` beside it.
            "motion_validated": "NOT PERSISTED",
            # RECOVERED BY IMPLICATION, from the writer's own guard.
            # `track.py:835`: `if status == STATUS_UNKNOWN_STABLE and not
            # self.motion_validated: status, label = STATUS_IDENTIFYING, None`
            # -- so a track whose status IS `unknown_stable` necessarily had
            # the flag True. `known` bypasses the guard ("`known` is never
            # demoted", :830-834) so it implies nothing, and `identifying`
            # implies nothing either (fewer than 4 centres, or not yet moved).
            "motion_validated_implied": (
                1 if (m or {}).get("mint_status") == "unknown_stable" else ""),
            **{k: ("" if (m or {}).get(k) is None else (m or {}).get(k))
               for k in ("mint_at", "mint_bearing_deg", "mint_bbox_short_px",
                         "mint_bbox_cx", "mint_frame_w", "mint_attentive",
                         "mint_quality", "mint_score", "mint_yaw_ratio",
                         "mint_eye_roll_deg", "mint_sightings",
                         "mint_detections_in_window", "mint_status",
                         "mint_has_label")},
        })
    tsv_path.parent.mkdir(parents=True, exist_ok=True)
    with tsv_path.open("w", encoding="utf-8") as fh:
        fh.write("\t".join(header) + "\n")
        for r in rows:
            fh.write("\t".join(str(r.get(c, "")) for c in header) + "\n")
    p(f"per-pid table: {tsv_path} ({len(rows)} rows, {len(header)} columns)")
    p(f"  population: every pid the store or the mint archive knows -- "
      f"{len(rows)} = union of presence {len(per_pid)}, entities {len(ent)}, "
      f"mints {len(mints)}")
    p("")
    report(rows, db, out)
    return 0


def classify(span_deg, bar, life) -> str:
    """STATIC / MOVING / UNDECIDABLE, and the direction of error is stated.

    STATIC needs BOTH bearing samples, a displacement inside the writer's own
    `MIN_BBOX_MOTION_PX` bar at that bearing, and a life past
    `ANON_WAKE_DWELL_S`. Two samples can only UNDER-state motion, so this is an
    UPPER bound on phantoms -- see the module docstring.
    """
    if span_deg is None or bar is None:
        return "UNDECIDABLE (one bearing sample or none)"
    if life is None or life < LIFE_BARS[0]:
        return "SHORT LIFE (under 20 s)"
    return "STATIC" if span_deg <= bar else "MOVING"


def report(rows, db, out) -> None:
    p = p_factory(out)
    n = len(rows)
    p("== THE CLASSES ==")
    p("  STATIC := both bearing samples exist AND |displacement| <= the "
      "writer's own MIN_BBOX_MOTION_PX bar AT THAT BEARING AND life >= "
      f"{LIFE_BARS[0]:g}s (ANON_WAKE_DWELL_S).")
    p("  DIRECTION OF ERROR, and it is the opposite of the one the ruling "
      "expected: with `motion_validated` not persisted, the only motion "
      "evidence is TWO samples, and two samples can only UNDER-state motion. "
      "So STATIC here is an UPPER bound on phantoms. Nothing in the record "
      "gives a LOWER bound, because the quantity that would is not persisted.")
    c = defaultdict(int)
    for r in rows:
        c[r["klass"]] += 1
    for k, v in sorted(c.items(), key=lambda kv: -kv[1]):
        p(f"      {v:5d}  {100*v/n:5.1f}%  {k}")
    p("")
    p("  and the reason UNDECIDABLE is so large, by which sample is missing:")
    miss = defaultdict(int)
    for r in rows:
        if not r["klass"].startswith("UNDECIDABLE"):
            continue
        miss[(bool(r["mint_bearing_deg"] != ""), bool(r["entity_bearing_deg"] != ""))] += 1
    for (hm, he), v in sorted(miss.items(), key=lambda kv: -kv[1]):
        p(f"      {v:5d}  mint bearing {'yes' if hm else 'NO ':3s}  "
          f"entity bearing {'yes' if he else 'NO'}")
    p("")
    p("  ERA SPLIT (the ruling's term 2: a life that crosses "
      f"{ERA_BOUNDARY} is its OWN group, never assigned to a side):")
    p(f"      {'class':40s} {'pre':>6s} {'post':>6s} {'spans':>6s} "
      f"{'unknown':>8s}")
    for k in sorted(c):
        line = f"      {k:40s}"
        for era in ("pre", "post", "spans", "unknown"):
            v = sum(1 for r in rows if r["klass"] == k and r["era"] == era)
            line += f" {v:6d}"
        p(line)
    p("  AND WHY THE ERA MATTERS EVEN THOUGH THE FLAG IS ABSENT: before the "
      "boundary `HeadPoseMotion` returned (0,0) on every tick "
      "(track.py:460-465), so a head pan moved a STATIC object's bbox in the "
      "frame -- which inflates the measured bearing displacement of a genuine "
      "phantom and pushes it into MOVING. Pre-era STATIC is therefore an even "
      "tighter under-count of pre-era phantoms.")
    p("")
    p("  SENSITIVITY, because the bar is derived and not chosen: the same class "
      "at wider bearing bars and a longer life:")
    p(f"      {'bar':>12s} {'life>=20s':>10s} {'life>=300s':>11s}")
    for bar in (None,) + SPAN_BARS_DEG:
        lab = "MIN_BBOX px" if bar is None else f"{bar:g} deg"
        cells = []
        for life_bar in LIFE_BARS:
            k = 0
            for r in rows:
                if r["bearing_span_deg"] == "" or r["life_s"] == "":
                    continue
                sp = float(r["bearing_span_deg"])
                lim = float(r["bar_deg"]) if bar is None else bar
                if sp <= lim and float(r["life_s"]) >= life_bar:
                    k += 1
            cells.append(k)
        p(f"      {lab:>12s} {cells[0]:10d} {cells[1]:11d}")
    p("")
    # ---- THE FLAG, RECOVERED BY IMPLICATION ------------------------------
    p("== `motion_validated` RECOVERED BY IMPLICATION, for the pids that have a "
      "mint ==")
    p("  The ruling asked me to check whether the flag is persisted and to make "
      "it a named limit if not. It is not (census A.5-1) -- but it is IMPLIED by "
      "a field that is. `track.py:835`:")
    p("      if status == STATUS_UNKNOWN_STABLE and not self.motion_validated:")
    p("          status, label = STATUS_IDENTIFYING, None")
    p("  so a track whose status IS `unknown_stable` necessarily had the flag "
      "True. `known` BYPASSES the guard (':830-834', \"`known` is never "
      "demoted\") so it implies nothing, and `identifying` implies nothing "
      "either -- fewer than MIN_BBOX_MOTION_SAMPLES 4 centres, or 4 centres "
      "that have not yet spread MIN_BBOX_MOTION_PX. `mint.json` carries "
      "`status`, so the implication is readable for every pid with a mint.")
    st = defaultdict(int)
    for r in rows:
        if r["mint_status"] != "":
            st[r["mint_status"]] += 1
    p(f"  mint status census: {dict(sorted(st.items()))}")
    imp = sum(1 for r in rows if r["motion_validated_implied"] == 1)
    p(f"  so motion_validated was TRUE at the mint on {imp} pids, and is "
      f"UNKNOWN (not False) on {sum(st.values()) - imp}.")
    p("  AND THE ERA QUALIFIES THE IMPLICATION, which is the ruling's term 1 "
      "with a concrete carrier: before 2026-09-15T00:11:42Z the compensation "
      "was dead on every tick, so a head PAN moved a static object's bbox and "
      "set the flag. `unknown_stable` proves the BBOX moved; it proves the "
      "THING moved only after the boundary.")
    p(f"      {'status':>16s} {'pre':>5s} {'post':>5s} {'spans':>6s} "
      f"{'unknown':>8s}")
    for k in sorted(st):
        line = f"      {k:>16s}"
        for era in ("pre", "post", "spans", "unknown"):
            line += f" {sum(1 for r in rows if r['mint_status'] == k and r['era'] == era):>5d}"
        p(line)
    p("  So the pids whose mint PROVES the thing moved (post-era and "
      f"`unknown_stable`): "
      f"{sum(1 for r in rows if r['mint_status'] == 'unknown_stable' and r['era'] == 'post')}"
      f"; and the pre-era `unknown_stable` pids "
      f"{sum(1 for r in rows if r['mint_status'] == 'unknown_stable' and r['era'] == 'pre')} "
      f"prove only that the bbox moved in the frame.")
    p("  AND ATTENTIVENESS AT THE MINT DOES NOT DISCRIMINATE: "
      f"{sum(1 for r in rows if r['mint_attentive'] == 1)} of "
      f"{sum(1 for r in rows if r['mint_attentive'] != '')} mints were "
      f"attentive=True. A picture facing the lens reads attentive, so the "
      f"gate's second clause would not have stopped these mints. (A.3's limit "
      f"stands for an arbitrary moment; this is the mint only.)")
    p("")
    # ---- THE BEARING CLUSTER CENSUS, which matches Ryan's own words ------
    p("== BEARING CLUSTERS: 'a picture on the wall' is ONE thing minted as MANY "
      "pids ==")
    p("  The 2-point class above is decidable on 105 pids only, because the mint "
      "archive is a RING and drops on resolve/expire. The sample nearly every "
      "pid HAS is its entity row's single bearing -- and the signature Ryan's "
      "words predict needs only that one: one fixed thing re-minted many times "
      "shows up as MANY PIDS AT ONE BEARING. So the population is clustered "
      "rather than paired.")
    pts = sorted(((float(r["entity_bearing_deg"]), r) for r in rows
                  if r["entity_bearing_deg"] != ""), key=lambda t: t[0])
    p(f"  pids with a bearing: {len(pts)} of {len(rows)}")
    p("  CLUSTER RULE, stated so it can be re-run: single-linkage over the "
      "bearing line, joining two pids when they are within TOL of each other, "
      f"TOL = the writer's own MIN_BBOX_MOTION_PX bar at that bearing "
      f"(~{bar_deg_at(0.0):.3f} deg on axis, ~{bar_deg_at(45.0):.3f} at 45 deg). "
      "Nothing is cleaned by value; every pid with a bearing is in exactly one "
      "cluster.")
    clusters = []
    cur = [pts[0][1]] if pts else []
    for (deg, r), (pdeg, _pr) in zip(pts[1:], pts[:-1]):
        if abs(deg - pdeg) <= bar_deg_at(deg):
            cur.append(r)
        else:
            clusters.append(cur)
            cur = [r]
    if cur:
        clusters.append(cur)
    p(f"  clusters: {len(clusters)}; sizes "
      f"{sorted((len(c) for c in clusters), reverse=True)[:12]} ...")
    sizes = defaultdict(int)
    for c in clusters:
        sizes[len(c)] += 1
    p(f"  cluster-size histogram (size -> clusters): {dict(sorted(sizes.items()))}")
    p("")
    tight = [c for c in clusters
             if len(c) >= 3 and (max(float(x["entity_bearing_deg"]) for x in c)
                                 - min(float(x["entity_bearing_deg"]) for x in c))
             <= 3.0 * bar_deg_at(sum(float(x["entity_bearing_deg"]) for x in c)
                                 / len(c))]
    p(f"  SINGLE LINKAGE CHAINS, so SIZE ALONE IS NOT A SITE: the largest "
      f"cluster holds {max(len(c) for c in clusters)} pids across a width of "
      f"{max((max(float(x['entity_bearing_deg']) for x in c) - min(float(x['entity_bearing_deg']) for x in c)) for c in clusters if len(c) == max(len(y) for y in clusters)):.2f} "
      f"deg, which is fifty times the joining tolerance -- a chain through a "
      f"dense region, not one thing. A SITE is a cluster of >= 3 pids whose "
      f"WIDTH is within 3x the local bar: {len(tight)} sites holding "
      f"{sum(len(c) for c in tight)} pids.")
    p("  THE LARGEST CLUSTERS, with their width so a chain is visible as one. "
      "Read with the caveat below, not as proof:")
    p(f"      {'bearing':>9s} {'pids':>5s} {'width':>7s} {'life p50':>10s} "
      f"{'resolved':>9s} {'nearest_turn p50':>17s} {'pre/post/spans':>15s}")
    for c in sorted(clusters, key=len, reverse=True)[:10]:
        degs = [float(x["entity_bearing_deg"]) for x in c]
        lives = sorted(float(x["life_s"]) for x in c if x["life_s"] != "")
        nts = sorted(float(x["nearest_turn_s"]) for x in c
                     if x["nearest_turn_s"] not in ("", None))
        eras = defaultdict(int)
        for x in c:
            eras[x["era"]] += 1
        p(f"      {sum(degs)/len(degs):>+9.2f} {len(c):>5d} "
          f"{max(degs)-min(degs):>7.3f} "
          f"{(lives[len(lives)//2] if lives else float('nan')):>10.1f} "
          f"{sum(int(x['resolved']) for x in c):>9d} "
          f"{(nts[len(nts)//2] if nts else float('nan')):>17.1f} "
          f"{eras.get('pre',0)}/{eras.get('post',0)}/{eras.get('spans',0):>5}")
    p("")
    p("  WHY `life p50` READS 39.0 s ON SITE AFTER SITE, chased rather than "
      "filed: a reading constant across groups is a broken reader until the "
      "mechanism is named. It is not a reader fault -- it is the dominant "
      "population. `presence_span_s` is the pid's first presence event to its "
      "last, and for a pid SEEN ONCE that is exactly enter-to-leave: the leave "
      f"fires {CP.LEAVE_LAG_FLOOR_S:g} s after the last sighting and the enter "
      "about 3 s after the first (rules 5's unknown-enter hold), so the span is "
      "~39 s by construction. Its histogram:")
    spans = Counter(round(float(r["presence_span_s"]), 0) for r in rows
                    if r["presence_span_s"] != "")
    for v, k in spans.most_common(6):
        p(f"      presence_span {v:>8.0f}s  {k:4d} pids")
    p(f"      so {sum(k for v, k in spans.items() if v <= 43)} of "
      f"{sum(spans.values())} pids with a presence record were seen for one "
      f"visit of at most one leave-lag -- essentially once.")
    p(f"  AND `entity_life_s` IS NOT USABLE: `entities.ts` equals "
      f"`entities.last_seen` on "
      f"{sum(1 for r in rows if r['entity_life_s'] != '' and abs(float(r['entity_life_s'])) < 0.05)} "
      f"of {sum(1 for r in rows if r['entity_life_s'] != '')} person rows, so "
      f"the entity row's own lifetime reads ~0 for most pids and would call "
      f"every one of them short-lived. The life used above is the presence span; "
      f"the entity figure is its own column and this is its named limit.")
    p("")
    p("  THE FRAME EDGE, because a person rarely stands at the very edge of the "
      "lens and a wall does: the frame's half-width in bearing is "
      f"{max(abs(float(r['entity_bearing_deg'])) for r in rows if r['entity_bearing_deg'] != ''):.2f} "
      "deg, and:")
    for lo, hi, lab in ((0.0, 10.0, "within 10 deg of the axis"),
                        (10.0, 30.0, "10 to 30 deg"),
                        (30.0, 40.0, "30 to 40 deg"),
                        (40.0, 90.0, "beyond 40 deg (the outer edge)")):
        sel = [r for r in rows if r["entity_bearing_deg"] != ""
               and lo <= abs(float(r["entity_bearing_deg"])) < hi]
        res = sum(int(r["resolved"]) for r in sel)
        qt = [float(r["nearest_turn_s"]) for r in sel
              if r["nearest_turn_s"] not in ("", None)]
        qt.sort()
        p(f"      {lab:34s} pids {len(sel):4d}  resolved {res:2d}  "
          f"nearest_turn p50 "
          f"{(qt[len(qt)//2] if qt else float('nan')):9.1f}s  "
          f"quiet(>{QUIET_BAR_S:g}s) "
          f"{sum(1 for x in qt if x > QUIET_BAR_S):4d}")
    p("")
    p("  CAVEAT, and it is the same shape as the one above: a cluster is not "
      "proof of a phantom. A person who habitually sits in one place produces "
      "one too, and the bearing is UNCORRECTED for head pose (census A.5-2), so "
      "a pid seen while the head was turned lands at a bearing that is not "
      "where the thing is in the room. What makes a cluster evidence is the "
      "CONJUNCTION with the columns beside it -- at the frame edge, short "
      "lives, never resolved, and no conversation within "
      f"{QUIET_BAR_S:g}s -- and the table above carries each of those so a "
      "reader of one row can weigh it.")
    p("")
    # ---- the pairs, split by EACH SIDE's class ---------------------------
    p("== THE 486 PAIRS OF PART A, SPLIT BY EACH SIDE'S CLASS ==")
    klass = {r["pid"]: r["klass"] for r in rows}
    import csv
    pairs_path = HERE / "pairs.tsv"
    with pairs_path.open(encoding="utf-8") as fh:
        pairs = list(csv.DictReader(fh, delimiter="\t"))
    p(f"  read {len(pairs)} pairs from {pairs_path} (Part A's own table)")
    short = {"STATIC": "STATIC", "MOVING": "MOVING",
             "SHORT LIFE (under 20 s)": "SHORT", }
    def sh(pid):
        if not pid:
            return "NO PID"
        return short.get(klass.get(pid, "?"), "UNDEC" if pid in klass else "NOT IN TABLE")
    labels = ["STATIC", "MOVING", "SHORT", "UNDEC", "NO PID", "NOT IN TABLE"]
    grid = defaultdict(int)
    for r in pairs:
        grid[(sh(r["pid_a"]), sh(r["pid_b"]))] += 1
    p("        predecessor \\ successor")
    p("        " + "".join(f"{x:>14s}" for x in labels) + f"{'total':>8s}")
    for a in labels:
        line = f"  {a:<12s}"
        tot = 0
        for b in labels:
            v = grid.get((a, b), 0)
            tot += v
            line += f"{v:>14d}"
        p(line + f"{tot:>8d}")
    line = "  total      "
    for b in labels:
        line += f"{sum(v for (x, y), v in grid.items() if y == b):>14d}"
    p(line + f"{len(pairs):>8d}")
    p("  a pair with EITHER side STATIC: %d of %d (%.1f%%)" % (
        (k := sum(v for (a, b), v in grid.items()
                  if a == "STATIC" or b == "STATIC")), len(pairs),
        100 * k / max(1, len(pairs))))
    p("")
    # ---- the control population ------------------------------------------
    p("== CONTROL POPULATION: the pids that RESOLVED to an identity ==")
    res = [r for r in rows if r["resolved"]]
    p(f"  n = {len(res)}. THE CONTROL CANNOT DISCRIMINATE AT THIS SIZE and the "
      f"results say so: with {len(res)} pids, 0 static and 1 static are not "
      f"distinguishable, so 'the guard is nearly free at admission' is NOT "
      f"established by this population. It is reported as the whole of what the "
      f"store holds, not as a rate.")
    p(f"  {'pid':>8s} {'resolutions':>12s} {'life_s':>10s} "
      f"{'span_deg':>9s} {'bar_deg':>8s} {'era':>6s} {'class':>8s} "
      f"{'nearest_turn_s':>15s}")
    for r in sorted(res, key=lambda x: -int(x["n_resolved"])):
        p(f"  {r['pid']:>8s} {r['n_resolved']:>12} {r['life_s']:>10} "
          f"{r['bearing_span_deg']:>9} {r['bar_deg']:>8} {r['era']:>6s} "
          f"{short.get(r['klass'],'UNDEC'):>8s} {r['nearest_turn_s']:>15}")
    p("  era split of the control: %s" % (
        dict(sorted(((e, sum(1 for r in res if r["era"] == e))
                     for e in {r["era"] for r in res}))),))
    p("")
    p("== THE THIRD CLASS: a candidate PICTURE OF HIM ==")
    p("  Ruled from Ryan's own word: a wall picture OF HIM resolves to his id, "
      "so `resolved AND static over a long life` is neither a still person nor "
      "an anonymous phantom and is counted apart from both.")
    cand = [r for r in res
            if r["bearing_span_deg"] != "" and r["bar_deg"] != ""
            and float(r["bearing_span_deg"]) <= float(r["bar_deg"])
            and r["life_s"] != "" and float(r["life_s"]) >= LIFE_BARS[0]]
    p(f"  candidates by bearing and life: {len(cand)} of {len(res)} resolved pids")
    p("  and the SECOND discriminator, co-presence, made decidable:")
    p("    (a) a resolved pid present while ANOTHER pid resolved to the same id "
      "is elsewhere -- Part A's 486 pairs already hold every such overlap, and "
      "A.3 classified 164 of them as concurrent; the resolved-pid pairs are:")
    rp = [r for r in pairs if r["pid_a"] in {x["pid"] for x in res}
          and r["pid_b"] in {x["pid"] for x in res} and r["pid_a"] != r["pid_b"]]
    p(f"        {len(rp)} pairs with a RESOLVED pid on BOTH sides")
    for r in rp:
        p(f"        visit {r['visit_id']:>5s} {r['pid_a']} -> {r['pid_b']}  "
          f"gap_s {r['gap_s']:>10s} [{r['gap_band']}]  cos {r['cos_ab'] or 'n/a'}")
    p("    (b) present with NO conversation nearby. He spoke on every day of "
      f"the presence history, so the day is useless and the bar is the gap to "
      f"the nearest turn of his, {QUIET_BAR_S:g}s (the room model's own 42 s "
      f"departure belief x10):")
    quiet = [r for r in rows if r["nearest_turn_s"] not in ("", None)
             and float(r["nearest_turn_s"]) > QUIET_BAR_S]
    p(f"        pids whose every presence stamp is more than {QUIET_BAR_S:g}s "
      f"from any turn of his: {len(quiet)} of "
      f"{sum(1 for r in rows if r['nearest_turn_s'] not in ('', None))} with a "
      f"reading")
    qc = defaultdict(int)
    for r in quiet:
        qc[r["klass"]] += 1
    p(f"        by class: {dict(sorted(qc.items()))}")
    p(f"        of the resolved pids: "
      f"{sum(1 for r in res if r['nearest_turn_s'] not in ('', None) and float(r['nearest_turn_s']) > QUIET_BAR_S)}")
    p("")
    p("== THE GUARD'S COST AT ADMISSION ==")
    p("  `motion_validated` needs MIN_BBOX_MOTION_SAMPLES 4 centres and a "
      "MIN_BBOX_MOTION_PX range; admission fires at 8 detections in 5 s, and "
      "`people.py:475-481` states the cost of refusing: 'no row, no sighting, "
      "no presence.' Task 35 Part C REMOVED a mint-based floor from admission "
      "for that reason.")
    p("  What this census can and cannot say about that cost:")
    p(f"    - it CANNOT be priced from the resolved population (n={len(res)}).")
    p("    - what it CAN say: of the pids with a decidable class, the STATIC "
      "share is the rate at which a guard at ADMISSION would have refused a "
      "row, and it is an UPPER bound for the reason above.")
    dec = [r for r in rows if r["klass"] in ("STATIC", "MOVING")]
    st = sum(1 for r in dec if r["klass"] == "STATIC")
    p(f"      STATIC {st} of {len(dec)} decidable "
      f"({100*st/max(1,len(dec)):.1f}%), so a guard at admission would have "
      f"refused at most that share of rows -- and the same figure is the "
      f"phantom ceiling, which is the whole tension.")
    p("")


# ======================================================================
# 3. the self-check: a scripted STATIC track through the writers
# ======================================================================

def selfcheck(out) -> int:
    """A zero in any class is not believed until a fixture lands in it.

    The fixture drives a STATIC track and a MOVING one through
    `Track.observe` -> `PeopleModel.tick` -> `RoomStage`, and reads the bearing
    out of **the entity row the writer builds**, so the bearing arithmetic under
    test is `room.bearing_rad` as production calls it, not a copy. It then feeds
    the classifier and asserts the class.
    """
    p = p_factory(out)
    from perception.people import PeopleModel
    from perception.pixel_scale import DECODED_W, MIN_BBOX_MOTION_PX
    from perception.room import RoomStage, bearing_rad
    from perception.track import STATUS_IDENTIFYING, Track

    p(f"  constants FROM THE WRITER: MIN_BBOX_MOTION_PX {MIN_BBOX_MOTION_PX:g} "
      f"(pixel_scale.py, upstream's 5.0 rescaled by {DECODED_W}/2304 = "
      f"{DECODED_W/2304:.4f}), DECODED_W {DECODED_W}")
    p(f"  the bar in degrees at the optical axis: {bar_deg_at(0.0):.4f}; at "
      f"+40 deg: {bar_deg_at(40.0):.4f} -- the pinhole compresses towards the "
      f"edge, which is why the bar is computed per pid and not once")

    class _Holder:
        """The one attribute `RoomStage.entity_rows` reaches through."""

        def __init__(self, model):
            self.people = model
            #: `_departed_rows` reads this; empty is the correct value for a
            #: fixture in which nobody has left.
            self.last_events: list = []

    def drive(dx_per_tick: float, ticks: int = 400, step: float = 0.125):
        """One track, its bbox translated `dx_per_tick` px each tick.

        Returns the bearing THE WRITER PUT ON THE ENTITY ROW, first and last, so
        the arithmetic under test is `room.bearing_rad` as `room.py:1046` calls
        it and not a copy of it, and the row's own keys as the writer builds
        them.
        """
        written: list[dict] = []

        class CaptureStore:
            def set(self, table, key, value, writer=None):
                if table == "entities":
                    written.append({"__key": key, **value})

            def append(self, row, writer=None):
                pass

        t0 = datetime(2026, 9, 26, 12, 0, 0, tzinfo=timezone.utc).timestamp()
        wall = {"t": t0}
        model = PeopleModel()
        stage = RoomStage(persons=_Holder(model), store=CaptureStore(),
                          wall=lambda: wall["t"], entities=True)
        x1, x2 = 900.0, 1050.0
        tr = Track(track_id="fx", bbox=(x1, 400.0, x2, 700.0), landmarks=None,
                   score=0.9, yaw_ratio=0.1, eye_roll_deg=0.0,
                   first_seen=0.0, last_seen=0.0)
        tr.pid = "fixstat"
        tr.pid_minted = True
        tr.status = STATUS_IDENTIFYING
        t = 0.0
        yaws = []
        for i in range(ticks):
            bb = (x1 + dx_per_tick * i, 400.0, x2 + dx_per_tick * i, 700.0)
            tr.observe(bbox=bb, landmarks=None, score=0.9, yaw_ratio=0.1,
                       eye_roll_deg=0.0, now=t)
            model.tick([tr], t)
            rows = stage.entity_rows({}, mono=t, wall=wall["t"])
            for row in rows.values():
                if row.get("yaw") is not None:
                    yaws.append(math.degrees(float(row["yaw"])))
            stage._write_entities({}, mono=t, wall=wall["t"])
            t += step
            wall["t"] = t0 + t
        return yaws, t, written

    # --- the STATIC fixture -------------------------------------------------
    b, life, wrote = drive(0.0)
    span = round(abs(b[-1] - b[0]), 4)
    bar = bar_deg_at(b[-1])
    k = classify(span, bar, life)
    p(f"  STATIC fixture: bbox never moves, {len(b)} ticks, life {life:.1f}s, "
      f"bearing {b[0]:.4f} -> {b[-1]:.4f}, span {span} vs bar {bar:.4f} "
      f"-> {k}")
    assert k == "STATIC", (k, span, bar, life)

    # --- the MOVING fixture, one pixel per tick ----------------------------
    b2, life2, _w2 = drive(1.0)
    span2 = round(abs(b2[-1] - b2[0]), 4)
    bar2 = bar_deg_at(b2[-1])
    k2 = classify(span2, bar2, life2)
    p(f"  MOVING fixture: 1 px per tick, life {life2:.1f}s, bearing "
      f"{b2[0]:.4f} -> {b2[-1]:.4f}, span {span2} vs bar {bar2:.4f} -> {k2}")
    assert k2 == "MOVING", (k2, span2, bar2, life2)

    # --- the one that MUST fail the class, at the bar -----------------------
    from perception.pixel_scale import MIN_BBOX_MOTION_PX as MB
    b3, life3, _w3 = drive(MB / 399.0)     # exactly the bar over the whole run
    span3 = round(abs(b3[-1] - b3[0]), 4)
    bar3 = bar_deg_at(b3[-1])
    p(f"  AT THE BAR: {MB:g} px over the whole run -> span {span3} vs bar "
      f"{bar3:.4f} -> {classify(span3, bar3, life3)} (the boundary is where a "
      f"wrong classifier and a right one part, so it is driven rather than "
      f"assumed)")

    # --- SHORT LIFE and UNDECIDABLE ----------------------------------------
    b4, _l4, _w4 = drive(0.0, ticks=40)      # 5 s
    k4 = classify(round(abs(b4[-1] - b4[0]), 4), bar_deg_at(b4[-1]), 5.0)
    p(f"  SHORT-LIFE fixture: life 5.0s -> {k4}")
    assert k4.startswith("SHORT"), k4
    k5 = classify(None, None, 1000.0)
    p(f"  UNDECIDABLE fixture: one bearing sample -> {k5}")
    assert k5.startswith("UNDECIDABLE"), k5
    p("  every class reached by a fixture: STATIC, MOVING, SHORT LIFE, "
      "UNDECIDABLE")

    # --- the must-fail half, and it is SHOWN A NON-EMPTY INPUT FIRST --------
    p(f"  the STATIC fixture's writer produced {len(wrote)} entity-row writes; "
      f"a control over an EMPTY list would pass for ever, so the count is "
      f"asserted before the key is looked for")
    assert wrote, "the writer produced no entity row: the control below would " \
                  "be a pass over an empty list (task 35's R2/R4 fault)"
    keys = sorted({k for row in wrote for k in row if k != "__key"})
    p(f"      keys the writer put on an entity row: {keys}")
    assert "yaw" in keys, keys
    p("  MUST-FAIL control: `motion_validated` is NOT among them, so a column "
      "built on it would read empty for ever -- which is why it is a named "
      "limit and not a column. And `bearing_deg` is not among them either: the "
      "column is `yaw`, in RADIANS, so a reader asking for degrees by that "
      "name would find nothing.")
    assert "motion_validated" not in keys, keys
    assert "bearing_deg" not in keys, keys
    p(f"      the bearings the writer wrote, first and last: {b[0]:.4f} deg "
      f"-> {b[-1]:.4f} deg over {len(b)} rows")
    p("  SELFCHECK PASS")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--log", default=str(HERE / "phantom_census.log"))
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
        rc = run(out, HERE / "phantom_pids.tsv")
        print("== SELFCHECK, in the same run ==", file=out, flush=True)
        selfcheck(out)
        return rc


if __name__ == "__main__":
    sys.exit(main())
