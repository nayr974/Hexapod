"""The E.3 instrument: gaze `ts` to the move's completion, and the window's list.

TASK 38 PART E.3 IS NOT TAKEN HERE. The measurement can only be taken on the
robot, in window 3, which somebody else runs bounded and cannot iterate on.
This module is the instrument: what to capture, how to pair it, what the
resulting number means and which way it leans. Running it is one command over
two files.

    uv run python -m perception.gaze_roundtrip \\
        --gaze bench/38/gx10-1/gaze-window3.jsonl \\
        --store ~/.local/share/hexapod/hexapod.db \\
        --out bench/38/gx10-1/roundtrip.json

=========================================================================
WHAT IS MEASURED, IN ONE SENTENCE
=========================================================================

The wall-clock interval, ON GX10-1's CLOCK ALONE, from the instant perception
stamped a `gaze` frame that commanded a move to the instant the brain wrote the
`body.pose` ledger row reporting that move's COMPLETION.

=========================================================================
THE FIRST DECISION: A `LookVoice` PRODUCES TWO COMPLETIONS, NOT ONE
=========================================================================

Results 38 D.3 measured it: a `LookVoice` move is out (1.04-1.92 s), a ~360 ms
hold at the apex, then back (2.28-5.87 s) -- and the body reports a `moving`
false edge at BOTH ends. "The head is genuinely still in the middle, which is
exactly when perception can trust a bearing", so the two are not
interchangeable and coalescing them would hide the useful one.

**THE MEASUREMENT TAKES THE FIRST COMPLETION AFTER THE COMMANDING FRAME: THE
ARRIVAL.** The justification is what the number is FOR. REWRITE-PLAN 6.3's
fallback rule compares this round trip against the Pi's own closed loop
("locked ROI about 17 ms", rules 12) to decide whether a pushed gaze frame
beats the body's local tracker. What a tracker is judged on is how long it
takes the head to GET THERE. The return stroke is the release of a look, not
an arrival; folding it in would add the apex hold -- about 360 ms of the head
deliberately holding still -- to a figure whose whole purpose is to be compared
against 17 ms, and the answer would be "always use the local tracker" for a
reason that is not latency at all.

MADE UNAMBIGUOUS, NOT NAMED. The pairing takes the first `moving: false` edge
whose OWN preceding `moving: true` edge is at or after the gaze frame's `ts`
(`MAX_START_LAG_S` bounds how long after). So:

  * the apex completion qualifies -- its start edge is the one this frame
    caused;
  * the return stroke's completion does NOT, because its start edge is the end
    of the apex hold, which is a second start with no new gaze frame behind
    it, and it is reported separately as `second_completions` rather than
    silently dropped;
  * a head that was ALREADY moving when the frame arrived produces no pairing
    at all, because there is no start edge after the `ts`. Those are counted
    as `unmatched_already_moving`. Crediting them would measure the tail of
    somebody else's move.

=========================================================================
THE SECOND DECISION: WHICH CLOCKS, AND WHY THE OBVIOUS PAIR IS FORBIDDEN
=========================================================================

Four timestamps are within reach and only one pair is a duration:

    gaze `ts`               perception's process, gx10-1 wall clock.
    `pose.ts` (on the row)  the SHELL's process, the PI's wall clock.
    `ledger.ts` (column)    the BRAIN's process, gx10-1 wall clock, written by
                            `Store.append` at the INSERT (`store.py:261`,
                            `utcnow()`), which `docs/contracts/store.md` names
                            as the trustworthy stamp: "Age is measured from the
                            row's `ts` column, which the store writes at the
                            insert; a wake's own clock is the caller's and is
                            not trusted for freshness".
    `received_at`           the brain's `time.time()`, gx10-1 -- but it lives
                            on `state.body_pose`, which is OVERWRITTEN on every
                            frame. There is no history of it, so it cannot
                            carry 200 samples.

    round_trip = ledger.ts - gaze.ts          <- gx10-1, gx10-1. A DURATION.
    round_trip = pose.ts   - gaze.ts          <- the Pi, gx10-1. NOT one.

The forbidden pair is the one that looks most natural, because both stamps are
called `ts` and both are ISO strings. Window 2 of this slice is what that costs:
`transport = fetch - age` came out **p50 -65.618 ms**, and the sign is the only
reason anybody noticed. `body/shell/httpapi.py` states the rule for the camera
path in the same words -- "A duration is the only thing on this response that
may be combined with anything measured on gx10-1" -- and this is the same rule
on the motion path.

MADE IMPOSSIBLE, NOT NAMED. `PoseEdge` below keeps the Pi's stamp under the
name `body_ts` and as a STRING, and `pair()` reads `at` (the ledger column) and
nothing else. `tests/rules/test_perception_gaze_roundtrip.py` runs the
forbidden subtraction against a Pi clock five minutes out and shows the
confident, wrong milliseconds it produces.

WHICH WAY THE NUMBER LEANS, WHICH A BOUND MUST ALWAYS SAY. Three biases, all
in the same direction -- the measured round trip **OVERSTATES** the head's true
latency -- and none of them is subtracted, because subtracting an unmeasured
quantity is how window 2's figure went negative:

  1. `gaze.ts` is stamped when perception BUILDS the frame, before it reaches
     the relay. The relay's poll period is added. Window 3 records the relay's
     configured poll rate beside the result so this term is bounded rather than
     unknown.
  2. `ledger.ts` is the brain's INSERT, which is after the `pose` frame crossed
     the link from the Pi and was parsed. One link hop is included. The camera
     link measured 12.871 ms p50 in window 2; **that is a different socket and
     a different path and is NOT the value of this term** -- it is quoted only
     as the order of magnitude to expect.
  3. `STILL_POLLS = 2` on the body: a completion is declared after two quiet
     polls at the 47 Hz tick, so about 42 ms of the figure is the body waiting
     to be sure. This one is EXACTLY KNOWN from the body's own constants and is
     reported separately as `still_poll_ms` rather than folded in, so a reader
     can see the instrument's own contribution.

=========================================================================
THE THIRD DECISION: WHICH FRAMES COUNT AS COMMANDING A MOVE
=========================================================================

Most gaze frames move the head by less than the body will act on. `pose_out`
declares `moving` over the commanded head rotation at `MOVE_ATOL_RAD`, which is
`manager._CHANNEL_QUIET_ATOL` (1e-3 rad, about 0.057 deg) -- below it the tick
skips the pose build entirely and NO EDGE IS EVER PRODUCED. A person sitting
still generates a stream of targets that move the head by a hundredth of a
degree, and an instrument that expected a completion for each of them would
report an enormous number of misses and no latency at all.

So a frame is a CANDIDATE only when its target differs from the previously
commanded target by more than that tolerance, and the threshold is read from
the BODY's own constant rather than re-chosen here. One threshold, two
readers, and if the body's ever moves this follows it.

`--min-deg` exists on the CLI to raise the bar for the window -- a run wants
moves big enough to be unambiguous, and 200 targets of 0.06 deg would be 200
measurements of the spring's dead zone -- but its default is the body's
tolerance, so raising it is a choice somebody made and recorded.

=========================================================================
WINDOW 3's CHECK-LIST: EXACTLY WHAT MUST BE CAPTURED, IN ONE PASS
=========================================================================

The window is bounded at fifteen minutes on Ryan's robot and cannot be
iterated. Everything below is capturable in one run and each line says what is
lost if it is missed.

  CAPTURE 1 -- EVERY GAZE FRAME, WITH ITS `ts`, AS IT WAS EMITTED.
    `PERCEPTION_GAZE_JOURNAL=<path>` makes `open_sink` wrap the live sink in
    `GazeJournal`, which appends every frame as one JSON line with the gx10-1
    epoch it was stamped at. Without this file there is NO gaze side: the
    document on tmpfs keeps sixteen frames and the relay does not log.
    Turn it on BEFORE the window and off after -- it is an unbounded append.

  CAPTURE 2 -- THE `body.pose` LEDGER ROWS FOR THE WINDOW.
    Already written by `brain/body/telemetry.py`, one row per change of
    `moving`, with `held_s`. Read `-readonly` after the window. Nothing to arm.
    **Check before the window that they are arriving at all**: a single
    `SELECT count(*) FROM ledger WHERE json LIKE '%body.pose%'` over the first
    minute. Zero means the body is not reporting and the whole measurement is
    not happening -- and that is the one failure that would otherwise be
    discovered after the robot was handed back.

  CAPTURE 3 -- THE RELAY'S POLL RATE AND ITS GAP COUNT.
    Bias (1) above is bounded by the poll period, and a relay that fell behind
    dropped frames the gaze side will still list. Record the configured rate
    and the relay's own `seq` gap count. Without them the round trip has an
    unbounded unknown in it.

  CAPTURE 4 -- `tick_summary`'s `stage_counters` FOR `gaze` AND `pose`.
    Already written once a minute. The four that decide whether the run is
    interpretable at all:
      `pose.poses_seen`             0 means no pose ever arrived.
      `pose.stale_moving`           a stale pose while the head was moving is
                                    the worst input the bearing can have; a
                                    high count invalidates the bearings, not
                                    just the latency.
      `gaze.targets_no_pose`        frames not sent because there was no pose.
      `gaze.targets_frame_ts_arrival`  frames whose `frame_ts` came from the
                                    arrival rather than the Pi's header. On
                                    the shell this should be ZERO; anything
                                    else means the header is not arriving and
                                    contract 4.10.4's split is not measurable.

  CAPTURE 5 -- THE HOLD, FOR TASK 31 C.3's ASTERISK.
    One `gaze.hold` at the start of a 60 s person recording and one
    `hold: null` at the end, with the `body.pose` rows across the take. The
    asterisk closes if and only if there is NO `moving` true edge between them.
    That is a separate claim from the latency and needs the same two captures.

  CAPTURE 6 -- THE SAMPLE SIZE, AND A MOVING HEAD.
    200 paired targets is the brief's n. At the fresh-frame rate (5.531 Hz
    measured) that is about 36 s of continuous tracking IF every frame
    commanded a move -- and most will not (see the third decision), so the
    window needs a person MOVING, not sitting. Ryan walking across the room a
    few times is the shape. If fewer than 200 pair, report the n that did and
    do not extend the window.

  WHAT THE NUMBER THEN DECIDES.
    Contract 4.10.4 freezes the band and its source: "A Phase 5 threshold set
    anywhere between about 20 ms and 50 ms reproduces today's division of
    labour", from results 31 C.5.3, against the Pi's locked tracker (~17 ms)
    and its cold acquisition (~53 ms). **The band is replaced by the measured
    round trip**, and `GazeConsumer.fallback`'s default is set from it: if the
    measured p50 is worse than the Pi's local loop, the flag ships ON and the
    body keeps its own tracker; if better, OFF. Write the reason, the n, the
    p50/p95/max and the three biases beside the number, because the biases all
    push the same way and a decision made at the boundary has to know it.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import pathlib
import sqlite3
import statistics
import sys
from dataclasses import dataclass, field
from typing import Any

#: The body's own dedup tolerance, and the reason a frame that moves the head
#: less than this can never produce an edge. Imported from the BODY package
#: when it is importable (the tests on gx10-1 import all three packages) and
#: carried as the literal with its source otherwise, because this module has to
#: run in perception's own venv where `body` is not installed.
#:
#: `body/motion/pose_out.py:MOVE_ATOL_RAD` is `manager._CHANNEL_QUIET_ATOL`,
#: re-exported rather than re-chosen -- "two thresholds that must agree is one
#: too many". This is the third reader of that one number and it says so.
try:  # pragma: no cover - exercised by whichever half is installed
    from body.motion.integrator import TARGET_HZ as _BODY_TICK_HZ
    from body.motion.pose_out import MOVE_ATOL_RAD as _BODY_ATOL
    from body.motion.pose_out import STILL_POLLS as _BODY_STILL_POLLS
    ATOL_SOURCE = "body.motion.pose_out (imported)"
except Exception:  # noqa: BLE001
    _BODY_ATOL = 1e-3
    _BODY_STILL_POLLS = 2
    _BODY_TICK_HZ = 47.0
    ATOL_SOURCE = "body/motion/pose_out.py:MOVE_ATOL_RAD (carried literal)"

MOVE_ATOL_RAD = _BODY_ATOL
MOVE_ATOL_DEG = math.degrees(MOVE_ATOL_RAD)

#: The instrument's own contribution, exactly known: the body declares a
#: completion after this many quiet polls at the tick rate. Reported beside the
#: result, never subtracted from it.
STILL_POLL_MS = 1000.0 * _BODY_STILL_POLLS / _BODY_TICK_HZ

#: How long after a gaze frame a start edge may appear and still be that
#: frame's. DERIVED: the whole round trip is expected in the tens of
#: milliseconds (the band contract 4.10.4 freezes is 20-50 ms), and one target
#: TTL is 400 ms -- past which the body has released the target and any move
#: after that is the WAITING decay's, not this frame's. So the TTL is the
#: ceiling and it is the contract's own number rather than a new one.
MAX_START_LAG_S = 0.400

#: `brain/row_keys.py:BODY_POSE_EVENT`. Spelled here as a literal, because this
#: module must run in perception's venv where `brain` is not importable, and
#: `perception/row_keys.py` does not mirror the brain's own event names. A
#: reader naming an event no writer writes is the fault family this repo names
#: five times, so it is asserted against the brain's constant by
#: `tests/rules/test_perception_gaze_roundtrip.py`, where both are importable.
BODY_POSE_EVENT = "body.pose"
LEDGER_SOURCE = "gateway"
LEDGER_WRITER = "brain.body"


def parse_iso(value: str) -> float:
    """ISO-8601 with a literal `Z` to epoch seconds. One spelling, one place."""
    return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()


@dataclass
class PoseEdge:
    """One `body.pose` ledger row: a change of `moving`, with `held_s`.

    `at` is the LEDGER COLUMN -- gx10-1's clock, written at the insert -- and
    it is the only instant this module ever subtracts.

    `body_ts` is the Pi's own stamp and is a **string**, kept for a reader
    lining a row up against the shell's journal. It is never parsed here. See
    the module docstring's second decision: the two `ts` fields look
    interchangeable and are not.
    """

    at: float
    moving: bool
    was_moving: bool | None
    held_s: float | None
    yaw_deg: float
    pitch_deg: float
    body_ts: str | None
    pose_seq: int | None


@dataclass
class GazeFrame:
    """One emitted `gaze` frame from the journal: when, and where it aimed."""

    at: float
    yaw_deg: float
    pitch_deg: float
    track_id: int | None
    frame_ts: str | None


@dataclass
class Pairing:
    """One gaze frame matched to the completion of the move it commanded."""

    gaze_at: float
    start_at: float
    completion_at: float
    commanded_deg: float
    move_s: float | None
    track_id: int | None

    @property
    def round_trip_ms(self) -> float:
        return (self.completion_at - self.gaze_at) * 1000.0

    @property
    def start_lag_ms(self) -> float:
        return (self.start_at - self.gaze_at) * 1000.0


@dataclass
class Result:
    pairs: list[Pairing] = field(default_factory=list)
    candidates: int = 0
    below_tolerance: int = 0
    unmatched_already_moving: int = 0
    unmatched_no_completion: int = 0
    second_completions: int = 0

    def summary(self) -> dict[str, Any]:
        trips = sorted(p.round_trip_ms for p in self.pairs)
        lags = sorted(p.start_lag_ms for p in self.pairs)

        def pct(values: list[float], q: float) -> float | None:
            if not values:
                return None
            return round(values[min(len(values) - 1, int(q * len(values)))], 3)

        return {
            "n": len(trips),
            "round_trip_ms": {
                "p50": pct(trips, 0.5), "p95": pct(trips, 0.95),
                "max": round(trips[-1], 3) if trips else None,
                "mean": round(statistics.fmean(trips), 3) if trips else None,
            },
            "start_lag_ms": {"p50": pct(lags, 0.5), "p95": pct(lags, 0.95)},
            "counts": {
                "candidates": self.candidates,
                "below_tolerance": self.below_tolerance,
                "unmatched_already_moving": self.unmatched_already_moving,
                "unmatched_no_completion": self.unmatched_no_completion,
                "second_completions": self.second_completions,
            },
            "instrument": {
                "move_atol_rad": MOVE_ATOL_RAD,
                "move_atol_deg": round(MOVE_ATOL_DEG, 5),
                "atol_source": ATOL_SOURCE,
                "still_poll_ms": round(STILL_POLL_MS, 3),
                "max_start_lag_s": MAX_START_LAG_S,
                "completion": "the FIRST after the commanding frame (the arrival)",
                "clocks": "gx10-1 wall on both ends; the Pi's ts is never subtracted",
                "bias": ("OVERSTATES: + the relay's poll period, + one link hop "
                         "to the brain's insert, + still_poll_ms. None is "
                         "subtracted; an unmeasured subtraction is what made "
                         "window 2's transport figure negative"),
            },
        }


def pair(
    frames: list[GazeFrame],
    edges: list[PoseEdge],
    *,
    min_deg: float | None = None,
    max_start_lag_s: float = MAX_START_LAG_S,
) -> Result:
    """Match each commanding gaze frame to its move's completion.

    `min_deg` defaults to the BODY's own tolerance -- see the module
    docstring's third decision -- and is keyword-only so a positional call
    cannot silently become the lag bound.
    """
    threshold = MOVE_ATOL_DEG if min_deg is None else float(min_deg)
    out = Result()
    edges = sorted(edges, key=lambda e: e.at)
    starts = [e for e in edges if e.moving]
    stops = [e for e in edges if not e.moving]

    # Every completion whose own start edge has no gaze frame behind it. The
    # return stroke of a `LookVoice` is exactly this, and it is counted rather
    # than dropped: a run in which most completions are second completions is a
    # run measuring `look_at`, not gaze.
    matched_stops: set[int] = set()

    last_commanded: tuple[float, float] | None = None
    for frame in sorted(frames, key=lambda f: f.at):
        previous, last_commanded = last_commanded, (frame.yaw_deg, frame.pitch_deg)
        if previous is None:
            continue
        delta = max(abs(frame.yaw_deg - previous[0]),
                    abs(frame.pitch_deg - previous[1]))
        if delta < threshold:
            # The body's tick would skip the pose build entirely: no edge will
            # ever exist for this frame, so it is not a miss.
            out.below_tolerance += 1
            continue
        out.candidates += 1

        start = next((e for e in starts
                      if frame.at <= e.at <= frame.at + max_start_lag_s), None)
        if start is None:
            # Either the head was already moving when this frame landed, or it
            # never moved at all. Both are "no start edge caused by this
            # frame"; the head's state at the frame's instant tells them apart.
            before = [e for e in edges if e.at <= frame.at]
            already = bool(before) and before[-1].moving
            if already:
                out.unmatched_already_moving += 1
            else:
                out.unmatched_no_completion += 1
            continue
        stop = next((e for e in stops if e.at > start.at), None)
        if stop is None:
            out.unmatched_no_completion += 1
            continue
        matched_stops.add(id(stop))
        out.pairs.append(Pairing(
            gaze_at=frame.at, start_at=start.at, completion_at=stop.at,
            commanded_deg=round(delta, 4), move_s=stop.held_s,
            track_id=frame.track_id,
        ))
    out.second_completions = sum(1 for e in stops if id(e) not in matched_stops)
    return out


# =========================================================================
# reading the two captures
# =========================================================================


def read_journal(path: str | pathlib.Path) -> list[GazeFrame]:
    """CAPTURE 1. `GazeJournal`'s JSONL: one emitted frame per line.

    Only TARGET frames are candidates -- a release commands no move and a hold
    commands one that has no gaze frame behind it in the sense this measures.
    They are skipped here and are Capture 5's evidence, not this one's.
    """
    out: list[GazeFrame] = []
    for raw_line in pathlib.Path(path).read_text("utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        frame = row.get("frame") if isinstance(row.get("frame"), dict) else row
        target = frame.get("target")
        if not isinstance(target, dict):
            continue
        at = row.get("at")
        out.append(GazeFrame(
            at=float(at) if at is not None else parse_iso(frame["ts"]),
            yaw_deg=float(target["yaw_deg"]),
            pitch_deg=float(target["pitch_deg"]),
            track_id=frame.get("track_id"),
            frame_ts=frame.get("frame_ts"),
        ))
    return out


def read_pose_edges(db: str | pathlib.Path, *, since: float | None = None,
                    until: float | None = None) -> list[PoseEdge]:
    """CAPTURE 2, `-readonly`. The brain's `body.pose` rows for the window.

    Opened read-only through a URI, because this database is Ryan's live brain
    and an instrument must not be able to write to the thing it is measuring.
    """
    uri = f"file:{pathlib.Path(db).expanduser()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        rows = conn.execute(
            "SELECT ts, json FROM ledger WHERE source = ? AND writer = ? "
            "ORDER BY id ASC", (LEDGER_SOURCE, LEDGER_WRITER),
        ).fetchall()
    finally:
        conn.close()
    out: list[PoseEdge] = []
    for ts, payload in rows:
        try:
            row = json.loads(payload)
        except ValueError:
            continue
        if row.get("event") != BODY_POSE_EVENT:
            continue
        at = parse_iso(ts)
        if since is not None and at < since:
            continue
        if until is not None and at > until:
            continue
        out.append(PoseEdge(
            at=at,
            moving=bool(row.get("moving")),
            was_moving=row.get("was_moving"),
            held_s=row.get("held_s"),
            yaw_deg=float(row.get("yaw_deg") or 0.0),
            pitch_deg=float(row.get("pitch_deg") or 0.0),
            body_ts=row.get("ts"),
            pose_seq=row.get("pose_seq"),
        ))
    return out


# =========================================================================
# CAPTURE 1's writer
# =========================================================================


class GazeJournal:
    """Wraps a `GazeSink` and appends every frame to a JSONL. Window 3 only.

    `at` is the gx10-1 epoch the line was written at, and the frame's own `ts`
    is inside the frame. They are the same clock and within a millisecond of
    each other; both are recorded because `ts` is what the BODY sees and `at`
    is what this instrument pairs on, and a run in which they diverge is a run
    with a problem worth seeing.

    **UNBOUNDED APPEND, ARMED BY ENV, OFF BY DEFAULT.** It is a window
    instrument, not a feature: at 5.5 Hz it is about 2,000 lines a minute. The
    unit must not carry `PERCEPTION_GAZE_JOURNAL` outside a window.
    """

    name = "journal"

    def __init__(self, inner: Any, path: str, *, clock: Any = None) -> None:
        import time as _time

        self.inner = inner
        self.path = str(path)
        self._clock = clock or _time.time
        self.lines = 0
        self.errors = 0

    def send(self, frame: dict[str, Any]) -> bool:
        try:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"at": round(self._clock(), 6),
                                     "frame": frame}, separators=(",", ":")) + "\n")
            self.lines += 1
        except OSError:
            # The journal must never cost a frame: it is the instrument, and
            # `pose_out.py`'s rule holds here too -- an instrument is not an
            # app exit.
            self.errors += 1
        return bool(self.inner.send(frame))

    def heartbeat(self) -> bool:
        """Forwarded to the inner sink and DELIBERATELY NOT JOURNALLED.

        TASK 149 ITEM 2. A heartbeat is a statement about the FILE, not a
        frame: it carries no measurement and the body never sees it. A line
        per heartbeat would add `HEARTBEAT_HZ` lines a second of nothing to an
        already unbounded append, and -- worse -- E.3 pairs this journal's
        lines against the store's rows to measure a round trip, so lines with
        no frame in them would become a population of zero-latency pairs that
        the pairing cannot tell from real ones.
        """
        beat = getattr(self.inner, "heartbeat", None)
        return bool(beat()) if callable(beat) else False

    def describe(self) -> dict[str, Any]:
        inner = getattr(self.inner, "describe", None)
        return {
            "journal": self.path,
            "inner": inner() if callable(inner) else {"sink": "unknown"},
            "counters": {"journal_lines": self.lines,
                         "journal_errors": self.errors},
        }


# =========================================================================
# the command
# =========================================================================


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gaze", required=True, help="the GazeJournal JSONL")
    ap.add_argument("--store", required=True, help="the brain's db, read -readonly")
    ap.add_argument("--out", default=None, help="write the summary JSON here")
    ap.add_argument("--min-deg", type=float, default=None,
                    help=f"commanding-move threshold; default the body's own "
                         f"{MOVE_ATOL_DEG:.5f} deg")
    args = ap.parse_args(argv)

    frames = read_journal(args.gaze)
    if not frames:
        print("no gaze target frames in the journal: the gaze side of the "
              "measurement was not captured. PERCEPTION_GAZE_JOURNAL must be "
              "set for the whole window.", file=sys.stderr)
        return 2
    edges = read_pose_edges(args.store)
    if not edges:
        print("no body.pose ledger rows: the body reported no pose at all, so "
              "there is no completion to pair against. This is check 2 of the "
              "window list and it should have been caught in the first minute.",
              file=sys.stderr)
        return 2
    result = pair(frames, edges, min_deg=args.min_deg)
    summary = {
        "gaze_frames": len(frames),
        "pose_edges": len(edges),
        **result.summary(),
    }
    text = json.dumps(summary, indent=2)
    print(text)
    if args.out:
        pathlib.Path(args.out).write_text(text + "\n", encoding="utf-8")
    if summary["n"] == 0:
        print("nothing paired: every candidate frame failed to produce a start "
              "edge. Check `gaze.targets_no_pose` and the relay's gap count.",
              file=sys.stderr)
        return 2
    return 0


__all__ = [
    "ATOL_SOURCE",
    "BODY_POSE_EVENT",
    "MAX_START_LAG_S",
    "MOVE_ATOL_DEG",
    "MOVE_ATOL_RAD",
    "STILL_POLL_MS",
    "GazeFrame",
    "GazeJournal",
    "Pairing",
    "PoseEdge",
    "Result",
    "main",
    "pair",
    "parse_iso",
    "read_journal",
    "read_pose_edges",
]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
