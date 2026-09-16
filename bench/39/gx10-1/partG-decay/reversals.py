"""Task 39 Part G.2 step 0: the reversal table, and the WAITING column.

    uv run python bench/39/gx10-1/partG-decay/reversals.py \
      --gaze bench/38/gx10-1/window5/gaze.jsonl \
      --store ~/.local/share/hexapod/hexapod.db \
      --since 2026-09-15T03:12:50Z --until 2026-09-15T03:24:13Z

WHAT THIS IS. Results 38 F.12 measured the hunting as DIRECTION REVERSALS
between successive completion yaws, banded by distance from centre. F.26
re-took it on window 5's journal and refuted the edge-boost mechanism
(n=296, every one `head_gain == 1.0`, 106 reversals, median |delta| 0.92 deg).
Part G.2 re-populates that table with the edge bands actually occupied, and
adds one column F.26 could not have: whether the commanding frame sat at a
WAITING boundary.

FIVE THINGS ARE REUSED RATHER THAN RE-DECIDED, and each is named where it
is used:

  1. `perception.gaze_roundtrip.pair` IS THE PAIRING. Not a re-implementation
     of it -- the module's docstring is three pages of decisions (which
     completion, which clocks, which frames are candidates) and a second
     spelling of them is a second thing to keep true. Second completions and
     `unmatched_already_moving` come back on its `Result` and are REPORTED,
     never folded in.
  2. `perception.gaze_roundtrip.read_pose_edges` IS THE LEDGER READ, which
     opens the store `mode=ro` through a URI and takes the LEDGER `ts`
     COLUMN. The Pi's `pose.ts` is on the row and is never parsed: it is the
     other host's clock and the module makes the subtraction impossible.
  3. `body.motion.gaze.edge_gain_from_image` IS `head_gain`. It is not a
     field on the wire -- the body computes it from the frame's `image` bbox
     every tick -- so the only honest way to report it per completion is to
     run the body's own function over the journalled bbox.
  4. `body.motion.attention.FACE_LOST_DELAY_S` IS THE WAITING LENGTH, and the
     frame's own `ttl_ms` is the gap that opens one. Both are read, neither
     is chosen here.
  5. `perception.gaze_roundtrip.MAX_START_LAG_S` (0.400) bounds the start
     edge. It is the target TTL and the module derives it; this file does
     not get a second opinion about it.

THE SIGN CONVENTION (Part G.2 step 0 rule 2). Paired completions are ordered
by COMPLETION TIME. `delta_i = yaw_i - yaw_{i-1}` on the completion's own
`yaw_deg` -- contract head frame, POSITIVE LEFT. A REVERSAL is
`sign(delta_i) != sign(delta_{i-1})` with both non-zero. The first two
completions of a run therefore produce no verdict, and a zero delta produces
none either (it is neither a reversal nor a continuation).

ONE COMPLETION IS ONE ROW. `pair()` returns one `Pairing` per commanding
FRAME, and at 8 Hz several frames can land inside one move, so several
pairings can name the SAME completion. The table is a table of completions:
they are de-duplicated on `completion_at`, and the EARLIEST gaze frame that
paired to a completion is that completion's commanding frame -- it is the one
whose start edge the pairing actually matched.

THE SPLIT TABLE SPLITS COMPLETIONS, NOT SERIES. `delta_i` and the reversal
verdict are properties of the ONE completion-ordered run and are computed
once, over all of it. Table 2's WAITING/clean halves then select rows and
carry each row's own delta and verdict with it. They are NOT recomputed
inside each half: a half is not contiguous in time, and differencing across
its gaps would invent corrections the head never made. A consequence worth
knowing when reading the footer: a half's delta count can equal its `n`,
because its first row's delta was taken against a completion that lives in
the other half.

WHAT IS NOT DONE HERE. Nothing is tuned and nothing is subtracted. The
instrument's own contributions (the relay poll, the link hop, `still_poll_ms`)
are the round-trip's problem, not the reversal's: a reversal is a comparison
of two yaw values and carries no clock at all.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys
from dataclasses import dataclass
from typing import Any

_ROOT = pathlib.Path(__file__).resolve().parents[4]
for _pkg in ("perception", "body"):
    _src = _ROOT / _pkg / "src"
    if _src.is_dir() and str(_src) not in sys.path:
        sys.path.insert(0, str(_src))

from perception.gaze_roundtrip import (  # noqa: E402
    MAX_START_LAG_S,
    PoseEdge,
    Result,
    pair,
    parse_iso,
    read_journal,
    read_pose_edges,
)

try:  # pragma: no cover - the body is a workspace member on gx10-1
    from body.motion.attention import FACE_LOST_DELAY_S
    from body.motion.gaze import edge_gain_from_image
    GAIN_SOURCE = "body.motion.gaze.edge_gain_from_image (imported)"
    WAIT_SOURCE = "body.motion.attention.FACE_LOST_DELAY_S (imported)"
except Exception as exc:  # noqa: BLE001
    raise SystemExit(
        "body.motion.gaze is not importable and `head_gain` cannot be "
        f"recomputed without it: {exc}. Run this under the workspace venv "
        "(`uv run python ...` from the repo root)."
    ) from exc

#: Part G.2 step 0 rule 3, and they are window 4's F.12 bands unchanged so the
#: two tables can be laid beside each other. Lower bound inclusive, upper
#: exclusive; the last band is open.
BANDS: tuple[tuple[str, float, float], ...] = (
    ("0-15", 0.0, 15.0),
    ("15-30", 15.0, 30.0),
    ("30-45", 30.0, 45.0),
    ("45+", 45.0, float("inf")),
)


def band_of(yaw_deg: float) -> str:
    a = abs(yaw_deg)
    for name, lo, hi in BANDS:
        if lo <= a < hi:
            return name
    return BANDS[-1][0]


def sign(value: float) -> int:
    return (value > 0.0) - (value < 0.0)


# =========================================================================
# the journal, read a second time for what `GazeFrame` does not carry
# =========================================================================


@dataclass
class FrameExtra:
    """The bbox and TTL of one journal line, keyed by its `at`.

    `read_journal` returns the fields the PAIRING needs and no more, and it
    is not widened here: this file needs two more (`image`, for rule 4's
    `head_gain`, and `ttl_ms`, for rule 5's WAITING gap) and joins them on
    `at`, which the journal writes at 1 us resolution and which is unique
    per line. Widening `GazeFrame` would change a module three other readers
    import.
    """

    at: float
    image: dict[str, float] | None
    ttl_ms: float | None
    is_target: bool
    track_id: Any = None
    label: Any = None


def read_frame_extras(path: str | pathlib.Path) -> tuple[dict[float, FrameExtra],
                                                         list[FrameExtra]]:
    """Every journal line -- releases included, which `read_journal` skips.

    The releases are skipped there because a release commands no move, and
    they are kept here because rule 5 makes an explicit `target: null` OPEN a
    WAITING interval. So this read is a superset, never a substitute.
    """
    by_at: dict[float, FrameExtra] = {}
    everything: list[FrameExtra] = []
    for line in pathlib.Path(path).read_text("utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        frame = row.get("frame") if isinstance(row.get("frame"), dict) else row
        at = row.get("at")
        try:
            at = float(at) if at is not None else parse_iso(frame["ts"])
        except (KeyError, TypeError, ValueError):
            continue
        target = frame.get("target")
        image = frame.get("image")
        extra = FrameExtra(
            at=at,
            image=image if isinstance(image, dict) else None,
            ttl_ms=frame.get("ttl_ms"),
            is_target=isinstance(target, dict),
            track_id=frame.get("track_id"),
            label=frame.get("label"),
        )
        everything.append(extra)
        by_at.setdefault(at, extra)
    everything.sort(key=lambda e: e.at)
    return by_at, everything


# =========================================================================
# rule 5: the WAITING intervals
# =========================================================================


def waiting_intervals(frames: list[FrameExtra],
                      *, default_ttl_ms: float = 400.0,
                      lost_delay_s: float = FACE_LOST_DELAY_S,
                      ) -> list[tuple[float, float, str]]:
    """`[start, end, why]` for every WAITING interval the journal implies.

    TWO OPENERS, both from rule 5 and both the CONSUMER's own machine:

      * a GAP between successive TARGET frames longer than the earlier
        frame's own `ttl_ms` -- the body released the target at the TTL and
        has been holding the last one ever since;
      * an explicit `target: null` RELEASE, which opens one at the release.

    Each runs `FACE_LOST_DELAY_S` from the LAST TARGET FRAME BEFORE IT, not
    from the moment the gap was noticed: that is the instant
    `gaze.py:_waiting_target` measures its `elapsed_s` from, and the decay
    this window is about is a function of that elapsed time.
    """
    out: list[tuple[float, float, str]] = []
    last_target: FrameExtra | None = None
    for extra in frames:
        if not extra.is_target:
            if last_target is not None:
                out.append((extra.at, last_target.at + lost_delay_s, "release"))
            continue
        if last_target is not None:
            ttl = last_target.ttl_ms
            ttl_s = (float(ttl) if ttl is not None else default_ttl_ms) / 1000.0
            gap = extra.at - last_target.at
            if gap > ttl_s:
                out.append((last_target.at + ttl_s,
                            last_target.at + lost_delay_s, "gap"))
        last_target = extra
    # A trailing gap has no closing frame; the journal simply ends. It is not
    # invented here -- an interval nobody's frame falls inside changes no row.
    return [(a, b, why) for a, b, why in out if b > a]


def classify_waiting(frames: list[FrameExtra],
                     intervals: list[tuple[float, float, str]],
                     ) -> dict[float, str]:
    """`at -> 'waiting' | 'reacquire' | 'clean'` for every TARGET frame.

    Rule 5's third sentence is the one that matters and it is the whole point
    of the window: a completion is WAITING-TOUCHED if its commanding frame is
    INSIDE an interval **or is the first target frame after one** -- the
    RE-ACQUIRE, which is the boundary the candidate is about. The re-acquire
    frame is by definition NOT inside the interval (it ends the gap), so it
    has to be named separately or it would be counted clean.
    """
    verdict: dict[float, str] = {}
    targets = [f for f in frames if f.is_target]
    for frame in targets:
        inside = any(lo <= frame.at <= hi for lo, hi, _ in intervals)
        verdict[frame.at] = "waiting" if inside else "clean"
    # The re-acquire is the FIRST target frame at or after an interval opened,
    # whether it lands inside the 5 s or after it has run out. Both readings of
    # rule 5's "first target frame after one" are the same frame, and naming it
    # separately is the only way the boundary the candidate is about is
    # countable. It is WAITING-TOUCHED either way, so table 2's split does not
    # depend on this label -- only the reported breakdown does.
    for lo, _hi, _why in intervals:
        after = next((f for f in targets if f.at >= lo), None)
        if after is not None:
            verdict[after.at] = "reacquire"
    return verdict


# =========================================================================
# the rows
# =========================================================================


@dataclass
class Row:
    """One PAIRED COMPLETION: the table's unit."""

    completion_at: float
    yaw_deg: float
    pitch_deg: float
    gaze_at: float
    start_at: float
    head_gain: float
    waiting: str
    delta: float | None = None
    reversal: bool | None = None

    @property
    def band(self) -> str:
        return band_of(self.yaw_deg)

    @property
    def touched(self) -> bool:
        return self.waiting in ("waiting", "reacquire")


def build_rows(result: Result, edges: list[PoseEdge],
               extras: dict[float, FrameExtra],
               waiting: dict[float, str]) -> tuple[list[Row], int]:
    """Paired completions, one row each, in completion order, with deltas.

    Returns the rows and the number of pairings that were collapsed because
    a later gaze frame named a completion an earlier one had already claimed.
    That count is reported: a large one means the frame rate is well above
    the move rate, which is a fact about the run.
    """
    stops: dict[float, PoseEdge] = {}
    for edge in edges:
        if not edge.moving:
            stops.setdefault(edge.at, edge)

    best: dict[float, Any] = {}
    collapsed = 0
    for p in result.pairs:
        prior = best.get(p.completion_at)
        if prior is None:
            best[p.completion_at] = p
        else:
            collapsed += 1
            if p.gaze_at < prior.gaze_at:
                best[p.completion_at] = p

    rows: list[Row] = []
    for completion_at in sorted(best):
        p = best[completion_at]
        stop = stops.get(completion_at)
        if stop is None:  # pragma: no cover - pair() took it from `edges`
            continue
        extra = extras.get(p.gaze_at)
        rows.append(Row(
            completion_at=completion_at,
            yaw_deg=stop.yaw_deg,
            pitch_deg=stop.pitch_deg,
            gaze_at=p.gaze_at,
            start_at=p.start_at,
            head_gain=edge_gain_from_image(extra.image if extra else None),
            waiting=waiting.get(p.gaze_at, "clean"),
        ))

    # Rule 2, and it is applied ONCE, over the completion-ordered run.
    for i in range(1, len(rows)):
        rows[i].delta = rows[i].yaw_deg - rows[i - 1].yaw_deg
    for i in range(2, len(rows)):
        d1, d0 = rows[i].delta, rows[i - 1].delta
        if d1 is None or d0 is None or sign(d1) == 0 or sign(d0) == 0:
            continue  # no verdict: rule 2 requires both non-zero
        rows[i].reversal = sign(d1) != sign(d0)
    return rows, collapsed


# =========================================================================
# the two tables of rule 6
# =========================================================================


def band_table(rows: list[Row]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for name, _lo, _hi in BANDS:
        members = [r for r in rows if r.band == name]
        verdicts = [r for r in members if r.reversal is not None]
        reversals = sum(1 for r in verdicts if r.reversal)
        deltas = [abs(r.delta) for r in members if r.delta is not None]
        out.append({
            "band": name,
            "n": len(members),
            "verdicts": len(verdicts),
            "reversals": reversals,
            "rate": (reversals / len(verdicts)) if verdicts else None,
            "median_abs_delta": (round(statistics.median(deltas), 4)
                                 if deltas else None),
        })
    return out


def fmt_table(title: str, table: list[dict[str, Any]],
              rows: list[Row]) -> list[str]:
    lines = [title, ""]
    lines.append("  | band   |   n | verdicts | reversals |  rate | median |delta| |")
    lines.append("  |--------|-----|----------|-----------|-------|---------------|")
    for cell in table:
        rate = "    -" if cell["rate"] is None else f"{cell['rate'] * 100:4.0f}%"
        med = "        -" if cell["median_abs_delta"] is None else \
            f"{cell['median_abs_delta']:8.2f}"
        lines.append(f"  | {cell['band']:<6} | {cell['n']:3d} | {cell['verdicts']:8d} "
                     f"| {cell['reversals']:9d} | {rate} | {med}      |")
    verdicts = [r for r in rows if r.reversal is not None]
    reversals = sum(1 for r in verdicts if r.reversal)
    deltas = [abs(r.delta) for r in rows if r.delta is not None]
    rate = f"{reversals / len(verdicts) * 100:.1f}%" if verdicts else "-"
    over_n = f"{reversals / len(rows) * 100:.1f}%" if rows else "-"
    med = f"{statistics.median(deltas):.2f}" if deltas else "-"
    p95 = (f"{sorted(deltas)[min(len(deltas) - 1, int(0.95 * len(deltas)))]:.2f}"
           if deltas else "-")
    lines.append("")
    lines.append(f"  n(completions) {len(rows)}   deltas {len(deltas)}   "
                 f"verdicts {len(verdicts)}")
    lines.append(f"  reversals {reversals}   rate/verdicts {rate}   "
                 f"rate/n {over_n}   median |delta| {med}   p95 {p95}")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gaze", required=True, help="the gaze journal JSONL")
    ap.add_argument("--store", required=True, help="the brain store, read READ-ONLY")
    ap.add_argument("--since", required=True, help="ISO-8601 with a literal Z")
    ap.add_argument("--until", required=True, help="ISO-8601 with a literal Z")
    ap.add_argument("--out", default=None, help="optional JSON dump of every row")
    args = ap.parse_args(argv)

    since, until = parse_iso(args.since), parse_iso(args.until)

    frames_all = read_journal(args.gaze)
    frames = [f for f in frames_all if since <= f.at <= until]
    extras_by_at, extras_all = read_frame_extras(args.gaze)
    extras_window = [e for e in extras_all if since <= e.at <= until]

    edges = read_pose_edges(args.store, since=since, until=until)
    result = pair(frames, edges)

    intervals = waiting_intervals(extras_window)
    waiting = classify_waiting(extras_window, intervals)
    rows, collapsed = build_rows(result, edges, extras_by_at, waiting)

    gains = [r.head_gain for r in rows]
    unity = sum(1 for g in gains if g == 1.0)

    print(f"gaze journal        {args.gaze}")
    print(f"store               {args.store}  (read-only)")
    print(f"window              {args.since} .. {args.until}")
    print(f"journal lines       {len(extras_all)}  "
          f"(in window {len(extras_window)}, "
          f"targets {sum(1 for e in extras_window if e.is_target)}, "
          f"releases {sum(1 for e in extras_window if not e.is_target)})")
    print(f"pose edges          {len(edges)}  "
          f"(starts {sum(1 for e in edges if e.moving)}, "
          f"completions {sum(1 for e in edges if not e.moving)})")
    print()
    print("PAIRING  (perception.gaze_roundtrip.pair, "
          f"MAX_START_LAG_S={MAX_START_LAG_S})")
    counts = result.summary()["counts"]
    print(f"  candidates                 {counts['candidates']}")
    print(f"  below_tolerance            {counts['below_tolerance']}")
    print(f"  pairings                   {len(result.pairs)}")
    print(f"  paired completions (n)     {len(rows)}"
          f"   [{collapsed} pairings collapsed onto a claimed completion]")
    print(f"  unmatched_already_moving   {counts['unmatched_already_moving']}"
          "   <- reported, never folded in")
    print(f"  unmatched_no_completion    {counts['unmatched_no_completion']}")
    print(f"  second_completions         {counts['second_completions']}"
          "   <- reported, never folded in")
    print()
    print(f"HEAD_GAIN  ({GAIN_SOURCE})")
    print(f"  == 1.0 (no boost)          {unity} of {len(rows)}")
    print(f"  >  1.0 (boosted)           {len(rows) - unity}   "
          f"max seen {max(gains):.4f}" if gains else "  (no completions)")
    print()
    print(f"WAITING  ({WAIT_SOURCE} = {FACE_LOST_DELAY_S}s)")
    print(f"  intervals                  {len(intervals)}"
          f"   (gap {sum(1 for _a, _b, w in intervals if w == 'gap')},"
          f" release {sum(1 for _a, _b, w in intervals if w == 'release')})")
    print(f"  completions waiting        {sum(1 for r in rows if r.waiting == 'waiting')}")
    print(f"  completions reacquire      {sum(1 for r in rows if r.waiting == 'reacquire')}")
    print(f"  completions clean          {sum(1 for r in rows if r.waiting == 'clean')}")
    print()
    for line in fmt_table("TABLE 1 -- all paired completions", band_table(rows), rows):
        print(line)
    print()
    touched = [r for r in rows if r.touched]
    clean = [r for r in rows if not r.touched]
    for line in fmt_table("TABLE 2a -- WAITING-touched", band_table(touched), touched):
        print(line)
    print()
    for line in fmt_table("TABLE 2b -- clean", band_table(clean), clean):
        print(line)

    if args.out:
        pathlib.Path(args.out).write_text(json.dumps({
            "window": {"since": args.since, "until": args.until},
            "gaze": str(args.gaze),
            "counts": counts,
            "paired_completions": len(rows),
            "collapsed_pairings": collapsed,
            "head_gain_unity": unity,
            "waiting_intervals": [{"start": a, "end": b, "why": w}
                                  for a, b, w in intervals],
            "tables": {"all": band_table(rows),
                       "waiting_touched": band_table(touched),
                       "clean": band_table(clean)},
            "rows": [{"completion_at": r.completion_at, "yaw_deg": r.yaw_deg,
                      "pitch_deg": r.pitch_deg, "gaze_at": r.gaze_at,
                      "head_gain": r.head_gain, "waiting": r.waiting,
                      "band": r.band, "delta": r.delta, "reversal": r.reversal}
                     for r in rows],
        }, indent=2) + "\n", encoding="utf-8")
        print(f"\nrows written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
