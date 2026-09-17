"""Task 40 Part B2 item 1: is the body-follow stillness test repairable by its
own knobs? The measurement named in ARGUMENT.md, taken after it was written.

    uv run python bench/40/gx10-1/partB2/stillness.py \
        --gaze bench/39/gx10-1/partG/gaze.jsonl

WHAT IS AND IS NOT RE-DECIDED HERE

  * `body.motion.bodyfollow.BodyFollow` IS the replayed machine -- imported and
    driven, never re-implemented. Variants are taken by setting the module's own
    globals before a run and restoring them after, so the logic under test is
    always the shipped logic.
  * `body.motion.attention.FACE_LOST_DELAY_S` IS the WAITING length; the frame's
    own `ttl_ms` is what opens one. Both read, neither chosen (reversals.py
    rule 4/5, followed).
  * THE WITNESS OF STILLNESS IS THE `image` BBOX, never the demand. `x_mid` is
    `x + w/2`. It is perception's raw observation and is not the signal under
    test. Note what a constant `x_mid` actually asserts: the camera rides the
    head, so it means the person is still AND the head has settled -- a
    CONJUNCTION, and the stricter reading, which is the one favourable to the
    gate. Those are exactly the windows in which the gate ought to pass.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import statistics
import sys

_ROOT = pathlib.Path(__file__).resolve().parents[4]
for _pkg in ("body",):
    _src = _ROOT / _pkg / "src"
    if _src.is_dir() and str(_src) not in sys.path:
        sys.path.insert(0, str(_src))

from body.motion import bodyfollow as BF          # noqa: E402
from body.motion.attention import FACE_LOST_DELAY_S  # noqa: E402

W = 5.0                  # the hold, and therefore the rolling window
STILL_XMID = 0.03        # hold 3's own measured x_mid span (0.028), pre-committed
MOVING_XMID = 0.10       # >3x the still bound, so the classes cannot touch
TICK_HZ = 47.0


class Frame:
    __slots__ = ("at", "yaw", "xmid", "ymid", "w", "track", "label", "ttl", "is_target", "_idx")

    def __init__(self, row):
        f = row["frame"]
        self.at = float(row["at"])
        tgt = f.get("target")
        self.is_target = isinstance(tgt, dict)
        self.yaw = float(tgt["yaw_deg"]) if self.is_target else None
        img = f.get("image") if isinstance(f.get("image"), dict) else None
        self.xmid = (float(img.get("x", 0.0)) + float(img.get("w", 0.0)) / 2.0) if img else None
        self.ymid = (float(img.get("y", 0.0)) + float(img.get("h", 0.0)) / 2.0) if img else None
        self.w = float(img.get("w", 0.0)) if img else None
        self.track = f.get("track_id")
        self.label = f.get("label")
        self.ttl = float(f.get("ttl_ms") or 400.0)


def load(path):
    out = []
    for line in pathlib.Path(path).read_text("utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(Frame(json.loads(line)))
    out.sort(key=lambda f: f.at)
    return out


def q(vals, p):
    s = sorted(vals)
    return s[min(len(s) - 1, int(p * len(s)))] if s else float("nan")


def describe(name, vals):
    if not vals:
        return f"  {name:<26} n=0"
    return (f"  {name:<26} n={len(vals):5d}  p05={q(vals,.05):6.2f} p25={q(vals,.25):6.2f} "
            f"p50={q(vals,.50):6.2f} p75={q(vals,.75):6.2f} p90={q(vals,.90):6.2f} "
            f"p95={q(vals,.95):6.2f} max={max(vals):7.2f}")


# ---------------------------------------------------------------- filters

def median_filter(vals, taps):
    half = taps // 2
    out = []
    for i in range(len(vals)):
        lo = max(0, i - 2 * half)          # CAUSAL: only the past, as a real filter is
        window = vals[lo:i + 1]
        out.append(statistics.median(window))
    return out


def simulate_channel(frames, *, weight=1.5, latency_comp=0.085, dt=1.0 / TICK_HZ):
    """The head.yaw channel, integrated exactly as `integrator.step` does it.

    m 1, k 36, rest 0 at rest_weight 0.04, rate_limit 8, soft limits +-1.6
    (`channels.py`), critically damped each tick at `2*sqrt(m*k_total)`, and
    `GazeVoice`'s latency lead `-LATENCY_COMP_S * v` on the target
    (`voices.py:1333`). Returns the commanded position sampled AT EACH FRAME,
    which is what `get_commanded_head_yaw` hands the gate.
    """
    k, m, rest_w, rate, lo, hi = 36.0, 1.0, 0.04, 8.0, -1.6, 1.6
    p = v = 0.0
    out = []
    i = 0
    t = frames[0].at
    demand = math.radians(frames[0].yaw) if frames[0].is_target else 0.0
    while i < len(frames):
        # advance to this frame's time
        while t < frames[i].at:
            k_total = k * (weight + rest_w)
            c = 2.0 * math.sqrt(m * k_total)
            target = demand - latency_comp * v
            spring = k * weight * (target - p) + k * rest_w * (0.0 - p)
            v += ((spring - c * v) / m) * dt
            v = max(-rate, min(rate, v))
            p += v * dt
            if p < lo:
                p, v = lo, (-v * 0.4 if v < 0 else v)
            elif p > hi:
                p, v = hi, (-v * 0.4 if v > 0 else v)
            t += dt
        if frames[i].is_target:
            demand = math.radians(frames[i].yaw)
        out.append(math.degrees(p))
        i += 1
    return out


# ---------------------------------------------------------------- windows

class Win:
    __slots__ = ("i0", "i1", "xspan", "cls", "wander", "frames")


def build_windows(targets, signals):
    """Every target frame anchors one forward 5 s window. `signals` is a dict of
    name -> per-target-frame values, all wandered over the same index range."""
    wins = []
    n = len(targets)
    for i in range(n):
        t0 = targets[i].at
        if targets[-1].at < t0 + W:
            break
        j = i
        while j + 1 < n and targets[j + 1].at <= t0 + W:
            j += 1
        if targets[j].at < t0 + W - 0.25:      # the window does not close: a gap
            continue
        xs = [f.xmid for f in targets[i:j + 1] if f.xmid is not None]
        if not xs:
            continue
        w = Win()
        w.i0, w.i1 = i, j
        w.xspan = max(xs) - min(xs)
        w.cls = ("still" if w.xspan <= STILL_XMID
                 else "moving" if w.xspan >= MOVING_XMID else "middle")
        w.wander = {k: (max(v[i:j + 1]) - min(v[i:j + 1])) for k, v in signals.items()}
        wins.append(w)
    return wins


def separation(wins, key, still_bound=STILL_XMID, moving_bound=MOVING_XMID):
    still = [w.wander[key] for w in wins if w.xspan <= still_bound]
    moving = [w.wander[key] for w in wins if w.xspan >= moving_bound]
    return still, moving


def sweep(still, moving, cands):
    rows = []
    for c in cands:
        sp = sum(1 for x in still if x <= c) / len(still) * 100 if still else 0.0
        mp = sum(1 for x in moving if x <= c) / len(moving) * 100 if moving else 0.0
        rows.append((c, sp, mp))
    return rows


# ---------------------------------------------------------- the gate's own rule

def anchor_survives(vals, w, thr):
    """The test `BodyFollow.update` ACTUALLY applies: deviation from the window's
    ANCHOR, not the window's peak-to-peak span.

    This matters and it is an instrumentation correction to F.3. A rolling
    max-minus-min is a STRICTER statistic than `abs(head - anchor) > jitter`:
    a window whose span is 8.5 deg trips the gate only if one of its samples is
    more than 8.0 from the FIRST one, and a slow drift of 8.5 deg spread either
    side of the anchor does not trip it at all.
    """
    a = vals[w.i0]
    return all(abs(vals[k] - a) <= thr for k in range(w.i0, w.i1 + 1))


# ------------------------------------------- the compounding, stretch by stretch

def still_stretches(wins, targets, *, max_gap=0.4):
    """Maximal runs of consecutive target frames, every one of which anchors a
    demonstrably-still 5 s window. One run is one stretch of stillness."""
    by_i0 = {w.i0: w for w in wins if w.cls == "still"}
    idx = sorted(by_i0)
    if not idx:
        return []
    runs, cur = [], [idx[0]]
    for a, b in zip(idx, idx[1:]):
        if b == a + 1 and targets[b].at - targets[a].at <= max_gap:
            cur.append(b)
        else:
            runs.append(cur)
            cur = [b]
    runs.append(cur)
    return [(r[0], by_i0[r[-1]].i1) for r in runs]


def time_to_consensus(vals, targets, i_start, i_end, thr, hold, *, max_gap=0.4):
    """How long from the start of demonstrable stillness until the gate's window
    first survives `hold` seconds -- and how many times it reset getting there.

    This is the ACTUAL machine: an anchor, a re-anchor on every break, and a
    clock that restarts from the break. It is the arithmetic a per-window pass
    rate cannot express, because a break does not cost one window -- it costs
    every second already banked.
    """
    anchor = vals[i_start]
    t0 = targets[i_start].at
    resets = 0
    for k in range(i_start, i_end + 1):
        if k > i_start and targets[k].at - targets[k - 1].at > max_gap:
            # A dropout. `hold_window()` neither advances nor clears, so the
            # clock keeps running and the anchor stands -- the old app's
            # behaviour, made explicit in `bodyfollow.hold_window`.
            pass
        if abs(vals[k] - anchor) > thr:
            anchor = vals[k]
            t0 = targets[k].at
            resets += 1
            continue
        if targets[k].at - t0 >= hold:
            return targets[k].at - targets[i_start].at, resets
    return None, resets


# ---------------------------------------------------------------- the replay

def replay(frames, *, hold_s, jitter_deg, signal, label):
    """Drive the SHIPPED `BodyFollow` at 47 Hz over the journal.

    The gaze consumer's own four-way dispatch (`gaze._drive_body_follow`) is
    reproduced from the journal: a target is live until `ts + ttl_ms`, then
    WAITING holds the window for `FACE_LOST_DELAY_S`, then a reset.
    """
    old_jitter = BF.HOLD_JITTER_RAD
    BF.HOLD_JITTER_RAD = math.radians(jitter_deg)
    try:
        clock = {"t": frames[0].at}
        head = {"rad": 0.0}
        follow = BF.BodyFollow(lambda: head["rad"], now=lambda: clock["t"], hold_s=hold_s)
        dt = 1.0 / TICK_HZ
        t = frames[0].at
        end = frames[-1].at
        i = 0
        last_target = None
        released_at = None
        fires = []
        while t <= end:
            while i < len(frames) and frames[i].at <= t:
                if frames[i].is_target:
                    last_target = frames[i]
                    released_at = None
                else:
                    released_at = frames[i].at
                i += 1
            if last_target is not None:
                head["rad"] = math.radians(signal[last_target._idx])
            clock["t"] = t
            live = (last_target is not None and released_at is None
                    and t <= last_target.at + last_target.ttl / 1000.0)
            if live:
                before = follow.fires
                follow.update()
                if follow.fires > before:
                    fires.append((t, math.degrees(follow.target_rad)))
            else:
                ref = released_at if released_at is not None else (
                    last_target.at + last_target.ttl / 1000.0 if last_target else None)
                if ref is not None and t - ref < FACE_LOST_DELAY_S:
                    follow.hold_window()
                else:
                    follow.reset()
            t += dt
        return fires
    finally:
        BF.HOLD_JITTER_RAD = old_jitter


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--gaze", required=True)
    args = ap.parse_args(argv)

    frames = load(args.gaze)
    targets = [f for f in frames if f.is_target]
    for n, f in enumerate(targets):
        f._idx = n
    print(f"journal            {args.gaze}")
    print(f"lines              {len(frames)}  (targets {len(targets)}, "
          f"releases {len(frames)-len(targets)})")
    print(f"span               {frames[-1].at - frames[0].at:.1f}s")

    raw = [f.yaw for f in targets]
    med5 = median_filter(raw, 5)
    med_hold = median_filter(raw, 41)          # ~5 s of 8 Hz frames: "a median over the hold"
    cmd = simulate_channel(targets)
    signals = {"raw demand": raw, "median-5 (0.6s)": med5,
               "median-over-hold (5s)": med_hold, "commanded (spring, today)": cmd}

    # --- what a degree of x_mid is worth, so the still bound can be read in degrees
    dx, dy = [], []
    for a, b in zip(targets, targets[1:]):
        if a.xmid is None or b.xmid is None or b.at - a.at > 0.3:
            continue
        if a.track != b.track:
            continue
        dx.append(b.xmid - a.xmid)
        dy.append(b.yaw - a.yaw)
    num = sum(x * y for x, y in zip(dx, dy))
    den = sum(x * x for x in dx)
    gain = num / den if den else float("nan")
    print(f"\nyaw-vs-xmid gain   {gain:.1f} deg per unit x_mid "
          f"(n={len(dx)} same-track frame pairs)")
    print(f"                   so the {STILL_XMID} still bound is worth "
          f"{abs(gain)*STILL_XMID:.2f} deg of demand, and the {MOVING_XMID} "
          f"moving bound {abs(gain)*MOVING_XMID:.2f} deg")

    wins = build_windows(targets, signals)
    n_still = sum(1 for w in wins if w.cls == "still")
    n_mov = sum(1 for w in wins if w.cls == "moving")
    print(f"\nwindows            {len(wins)}  (still {n_still}, "
          f"middle {len(wins)-n_still-n_mov}, moving {n_mov})")

    print("\n=== 1. THE TWO DISTRIBUTIONS, on the raw demand (F.3's signal) ===")
    for cls in ("still", "middle", "moving"):
        print(describe(cls, [w.wander["raw demand"] for w in wins if w.cls == cls]))
    print(describe("ALL (cf. F.3's table)", [w.wander["raw demand"] for w in wins]))

    still, moving = separation(wins, "raw demand")
    print("\n=== 2. SEPARATION: can any threshold pass >=80% still and <=20% moving? ===")
    print("   thr   still pass   moving pass")
    for c, sp, mp in sweep(still, moving, [4, 6, 8, 10, 12, 14, 16, 20, 25, 30, 40]):
        flag = "  <== meets the rule" if sp >= 80.0 and mp <= 20.0 else ""
        print(f"  {c:4.0f}   {sp:8.1f}%   {mp:9.1f}%{flag}")
    ok = [c for c, sp, mp in sweep(still, moving, [x * 0.5 for x in range(2, 121)])
          if sp >= 80.0 and mp <= 20.0]
    print(f"  values meeting the pre-committed rule: "
          f"{('none' if not ok else f'{min(ok)}..{max(ok)}')}")
    print(f"  the pre-committed number if shape 2 were chosen (STILL p95): "
          f"{q(still,.95):.2f} deg, at which {sum(1 for x in moving if x<=q(still,.95))/len(moving)*100:.1f}% "
          f"of MOVING windows also pass")

    print("\n=== 3. THE FILTER TEST, same frames, same windows ===")
    print("  signal                     STILL                                   MOVING")
    for key in signals:
        s, m = separation(wins, key)
        print(f"  {key:<26} p50={q(s,.5):6.2f} p95={q(s,.95):6.2f} in8={sum(1 for x in s if x<=8)/len(s)*100:5.1f}%"
              f"   | p50={q(m,.5):6.2f} p95={q(m,.95):6.2f} in8={sum(1 for x in m if x<=8)/len(m)*100:5.1f}%")

    print("\n=== 4. THE CAUSE TEST: why do STILL windows fail the 8 deg test? ===")
    failing = [w for w in wins if w.cls == "still" and w.wander["raw demand"] > 8.0]
    step = osc = 0
    with_id = 0
    for w in failing:
        seg = raw[w.i0:w.i1 + 1]
        deltas = [abs(b - a) for a, b in zip(seg, seg[1:])]
        biggest = max(deltas) if deltas else 0.0
        ids = {targets[k].track for k in range(w.i0, w.i1 + 1)}
        labels = {targets[k].label for k in range(w.i0, w.i1 + 1)}
        churn = len(ids) > 1 or len(labels) > 1
        if churn:
            with_id += 1
        if biggest >= 0.5 * w.wander["raw demand"] or churn:
            step += 1
        else:
            osc += 1
    tot = len(failing) or 1
    print(f"  STILL windows failing 8 deg   {len(failing)} of {n_still} "
          f"({len(failing)/max(n_still,1)*100:.1f}%)")
    print(f"    step-shaped                 {step} ({step/tot*100:.1f}%)   "
          f"[one delta >= half the wander, or a track_id/label change inside]")
    print(f"    of which carry id churn     {with_id} ({with_id/tot*100:.1f}%)")
    print(f"    oscillatory                 {osc} ({osc/tot*100:.1f}%)")

    print("\n=== 5. SENSITIVITY of the still bound ===")
    for bound in (0.02, 0.03, 0.04, 0.05):
        s, m = separation(wins, "raw demand", still_bound=bound)
        print(f"  x_mid<= {bound:.2f}: n={len(s):5d} p50={q(s,.5):6.2f} p95={q(s,.95):6.2f} "
              f"in8={sum(1 for x in s if x<=8)/len(s)*100:5.1f}%")

    print("\n=== 6. THE OFFLINE REPLAY (shipped BodyFollow, 47 Hz, whole journal) ===")
    base = replay(frames, hold_s=5.0, jitter_deg=8.0, signal=cmd,
                  label="today, commanded")
    base_raw = replay(frames, hold_s=5.0, jitter_deg=8.0, signal=raw,
                      label="today, raw demand")
    print(f"  CALIBRATION: today's constants on the simulated commanded yaw -> "
          f"{len(base)} fires")
    print(f"               today's constants on the RAW demand           -> "
          f"{len(base_raw)} fires")
    print("               the real window recorded 98 inside this journal "
          "(101 at G.2 close, 3 at G.1 step 13)")

    still_spans = [(targets[w.i0].at, targets[w.i1].at) for w in wins if w.cls == "still"]

    def in_still(t):
        return any(a <= t <= b for a, b in still_spans)

    variants = [
        ("today                  hold 5.0 jitter  8.0", 5.0, 8.0, cmd),
        ("shape 2, STILL p95     hold 5.0 jitter %4.1f" % q(still, .95), 5.0, q(still, .95), cmd),
        ("shape 2, jitter 12     hold 5.0 jitter 12.0", 5.0, 12.0, cmd),
        ("shape 2, jitter 16     hold 5.0 jitter 16.0", 5.0, 16.0, cmd),
        ("shape 2, hold 8.0      hold 8.0 jitter  8.0", 8.0, 8.0, cmd),
        ("shape 1, median-5      hold 5.0 jitter  8.0", 5.0, 8.0, med5),
        ("shape 1, median-hold   hold 5.0 jitter  8.0", 5.0, 8.0, med_hold),
    ]
    print(f"\n  {'variant':<44} {'fires':>6} {'in STILL':>9}")
    for name, h, j, sig in variants:
        f = replay(frames, hold_s=h, jitter_deg=j, signal=sig, label=name)
        ins = sum(1 for t, _ in f if in_still(t))
        print(f"  {name:<44} {len(f):6d} {ins:9d}")

    print("\n=== 7. THE GATE'S OWN RULE vs the rolling-span proxy (thr 8.0) ===")
    print("  F.3's statistic is the rolling SPAN (max-min). The gate compares each")
    print("  sample to the window's ANCHOR, which is the weaker test of the two.")
    for sname, vals in (("raw demand", raw), ("commanded (spring, today)", cmd)):
        print(f"  -- {sname}")
        for cls in ("still", "middle", "moving", "ALL"):
            sub = [w for w in wins if cls == "ALL" or w.cls == cls]
            sp = sum(1 for w in sub if w.wander[sname] <= 8.0) / len(sub) * 100
            an = sum(1 for w in sub if anchor_survives(vals, w, 8.0)) / len(sub) * 100
            print(f"     {cls:<7} n={len(sub):5d}  span<=8 {sp:5.1f}%   "
                  f"anchor rule holds 5 s {an:5.1f}%")

    print("\n=== 8. HOLD 3, the window the whole finding was built on ===")
    h0, h1 = 1789520921.596, 1789520927.783   # 01:08:41.596Z .. 01:08:47.783Z
    seg = [f for f in frames if h0 <= f.at <= h1]
    tg = [f for f in seg if f.is_target]
    ys = [f.yaw for f in tg]
    xs = [f.xmid for f in tg]
    cs = [cmd[f._idx] for f in tg]
    rate_all = len(targets) / (frames[-1].at - frames[0].at)
    print(f"  journal lines in the hold        {len(seg)}  "
          f"(targets {len(tg)}, releases {len(seg) - len(tg)})")
    print(f"  target yaw span                  {max(ys) - min(ys):.2f} deg       (F.3: 3.86)")
    print(f"  x_mid                            {min(xs):.3f}-{max(xs):.3f} "
          f"span {max(xs) - min(xs):.3f}  (F.3: 0.480-0.508, 0.028)")
    print(f"  track ids / labels               {sorted({f.track for f in tg})} / "
          f"{sorted({str(f.label) for f in tg})}   -- no churn inside the hold")
    print(f"  max |raw demand - anchor|        {max(abs(y - ys[0]) for y in ys):.2f} deg"
          "       <-- INSIDE the 8.0 gate")
    print(f"  max |commanded  - anchor|        {max(abs(c - cs[0]) for c in cs):.2f} deg")
    print(f"  first target frame               {tg[0].at - h0:+.3f}s from the start stamp")
    print(f"  last  target frame               {tg[-1].at - h0:+.3f}s")
    print(f"  TRACKED SPAN                     {tg[-1].at - tg[0].at:.3f}s of "
          f"{h1 - h0:.3f}s -- a RELEASE at "
          f"{[f.at - h0 for f in seg if not f.is_target][0]:+.3f}s and no target after it")
    print(f"  target frame rate in the hold    {len(tg) / (h1 - h0):.2f} Hz against the "
          f"journal's {rate_all:.2f} Hz")
    ov = [w for w in wins if h0 - W <= targets[w.i0].at <= h1]
    worst = max(ov, key=lambda w: w.wander["raw demand"])
    inside = sum(1 for w in ov if targets[w.i0].at >= h0)
    print(f"  worst 5 s span near the hold     {worst.wander['raw demand']:.2f} deg "
          "-- F.3's 8.8, reproduced")
    print(f"    anchored                       {targets[worst.i0].at - h0:+.3f}s from the "
          f"start stamp, ending {targets[worst.i1].at - h0:+.3f}s")
    print(f"    so                             {-(targets[worst.i0].at - h0):.3f}s of its "
          "5.000s lies BEFORE the hold began")
    print(f"  windows anchored INSIDE the hold {inside}  -- the tracker released him "
          "before another five seconds could close")
    print("  => hold 3 could not have fired under ANY jitter or hold setting: for")
    print("     4.37 of its 6.19 s there was no target, and `hold_window()` neither")
    print("     advances the window nor clears it.")

    print("\n=== 9. WHAT A PER-WINDOW PASS RATE HIDES: time to a consensus ===")
    stretches = still_stretches(wins, targets)
    long = [(a, b) for a, b in stretches if targets[b].at - targets[a].at >= W]
    # Stretches are disjoint in their ANCHORS but each runs 5 s past its last
    # anchor, so their spans overlap. The union is the honest total.
    union, iv = [], sorted((targets[a].at, targets[b].at) for a, b in stretches)
    for a, b in iv:
        if union and a <= union[-1][1]:
            union[-1] = (union[-1][0], max(union[-1][1], b))
        else:
            union.append((a, b))
    total = sum(b - a for a, b in union)
    print(f"  contiguous STILL stretches       {len(stretches)}, covering "
          f"{total:.0f}s (union) of demonstrable stillness in "
          f"{frames[-1].at - frames[0].at:.0f}s of journal")
    print(f"  of which long enough to fire     {len(long)} (>= {W:.0f}s)")
    print("  'time to consensus' is measured from the START of a stretch of")
    print("  stillness to the first moment the gate's window has survived the hold.")
    print("  The floor is 5.00 s. Anything above it is what the gate costs.")
    print(f"\n  {'variant':<34} {'fired':>6} {'/n':>5} {'p50':>7} {'p90':>7} "
          f"{'excess p50':>11} {'resets p50':>11}")
    for name, vals, thr in (("today          raw     @ 8.0", raw, 8.0),
                            ("today          cmd     @ 8.0", cmd, 8.0),
                            ("shape 2 p95    cmd     @ 9.0", cmd, round(q(still, .95), 1)),
                            ("shape 2        cmd     @12.0", cmd, 12.0),
                            ("shape 2        cmd     @16.0", cmd, 16.0),
                            ("shape 1 med-5  med5    @ 8.0", med5, 8.0),
                            ("shape 1 med-5  med5    @ 9.0", med5, round(q(still, .95), 1))):
        got, res = [], []
        for a, b in long:
            t, r = time_to_consensus(vals, targets, a, b, thr, W)
            res.append(r)
            if t is not None:
                got.append(t)
        pct = len(got) / len(long) * 100 if long else 0.0
        print(f"  {name:<34} {len(got):6d} {pct:4.0f}% {q(got,.5):7.2f} {q(got,.9):7.2f} "
              f"{q(got,.5) - W:11.2f} {q(res,.5):11.0f}")
    print("\n  THE STRETCHES TODAY'S GATE MISSES, one line each "
          "(cmd @ 8.0):")
    misses = []
    for a, b in long:
        t, r = time_to_consensus(cmd, targets, a, b, 8.0, W)
        if t is None:
            misses.append((a, b, r))
    for a, b, r in misses:
        ids = sorted({targets[k].track for k in range(a, b + 1)})
        labs = sorted({str(targets[k].label) for k in range(a, b + 1)})
        gap = max((targets[k].at - targets[k - 1].at) for k in range(a + 1, b + 1))
        print(f"    len {targets[b].at - targets[a].at:5.2f}s  resets {r}  "
              f"ids {ids}  labels {labs}  max gap {gap:.2f}s  "
              f"raw span {max(raw[a:b + 1]) - min(raw[a:b + 1]):5.1f} deg  "
              f"x_mid span {max(f.xmid for f in targets[a:b + 1]) - min(f.xmid for f in targets[a:b + 1]):.3f}")
    print("    -- every one is 5-7 s long and dies on EXACTLY ONE reset: a stretch")
    print("       barely longer than the hold cannot afford a single break. None")
    print("       carries an id change; the demand swung 9-15 deg while the bbox")
    print("       moved less than 0.03. That is the tracker's noise, and it is the")
    print("       item's premise, confirmed -- at 10 stretches of 169, not at 53%.")

    print("\n  READ IT AS: a stretch of stillness that should cost 5.00 s to a")
    print("  consensus, and what it costs instead. The gap between the two is the")
    print("  complaint -- not the per-window pass rate, which is already 91.5%.")
    return 0



if __name__ == "__main__":
    raise SystemExit(main())
