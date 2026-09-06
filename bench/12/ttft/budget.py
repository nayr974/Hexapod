#!/usr/bin/env python3
"""Request 2's TTFT, priced: the prefill fit, the quiet/busy split, the GPU.

    uv run python bench/12/ttft/budget.py

Reads only `bench/11/addendum/runs/*/`. `bench/12/ttft/ANALYSIS.md` section
1(a) is this output written out.
"""

from __future__ import annotations

import datetime as dt
import statistics as st
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import common  # noqa: E402


#: The two requests `chain.txt` cannot decide, because the reply being
#: synthesised beside each of them is a SPLIT HALF with no `attach` row and so
#: no brain-side audio window. Both are TTS-concurrent; the reason is recorded
#: here rather than inferred, because the alternative -- falling back to the
#: Pi's playback window -- misclassifies four other requests (see
#: `common.brain_audio_windows`).
SPLIT_HALF_BUSY = {
    ("continuous", "ra203b7bf050a", "None"):
        "submitted 27 ms after r73cbc5cdaaa5's decode ended (14:16:30.287) with "
        "1322 chunks / 26.4 s of its PCM still to synthesise (pi-journal.txt)",
    ("first_clause_hold", "r632ea2206044", "2"):
        "the hold released it 0.213 s after this run's OWN first_audio mark "
        "(ledger-audit.txt, first_audio wall 14:28:12.842), so its opening "
        "clause was in the TTS by construction",
}


def fit(points: list[tuple[float, float]]) -> tuple[float, float, float]:
    """Least squares `ttft = intercept + slope * uncached`, and residual sd."""
    mean_x = st.mean(p[0] for p in points)
    mean_y = st.mean(p[1] for p in points)
    slope = sum((p[0] - mean_x) * (p[1] - mean_y) for p in points) / sum(
        (p[0] - mean_x) ** 2 for p in points
    )
    intercept = mean_y - slope * mean_x
    resid = [p[1] - (intercept + slope * p[0]) for p in points]
    return slope, intercept, st.pstdev(resid)


def main() -> None:
    quiet: list[tuple[float, float]] = []
    busy: list[tuple[float, float]] = []
    print(f"{'arm':18}{'run':15}{'b':>2}  {'start':13}{'ttft ms':>8}{'unc':>6}"
          f"{'W':>6}  TTS synthesising")
    for arm in common.ARMS:
        wins = common.brain_audio_windows(arm)
        gpu = common.gpu(arm)
        pacing = common.pacing_rows(arm)
        for row in common.tier_a_requests(arm):
            if row["ttft_ms"] is None:
                continue
            t0, t1 = row["start"], row["first_token"]
            overlap = [w[2] for w in wins if w[0] <= t1 and t0 <= w[1]]
            named = SPLIT_HALF_BUSY.get((arm, row["run"], row["burst"]))
            if named and not overlap:
                overlap = [f"split half: {named}"]
            # An aborted request 1 has no usage block: the turn's own uncached
            # (request 2's) is the closest priced stand-in, and differs from
            # request 1's only by the opening clause (6-30 tokens).
            uncached = row["uncached"]
            if uncached is None:
                sibling = pacing.get(row["run"], {})
                if sibling.get("prompt_tokens") and sibling.get("cached_tokens"):
                    uncached = sibling["prompt_tokens"] - sibling["cached_tokens"]
            if uncached is None:
                continue
            samples = [
                g for g in gpu if t0 <= g[0] <= t1 + dt.timedelta(seconds=1)
            ]
            watts = st.mean(g[2] for g in samples) if samples else float("nan")
            (busy if overlap else quiet).append((float(uncached), row["ttft_ms"]))
            print(f"{arm:18}{row['run']:15}{row['burst']:>2}  "
                  f"{common.hhmmss(t0):13}{row['ttft_ms']:>8.1f}{uncached:>6}"
                  f"{watts:>6.1f}  {overlap or 'quiet'}")

    print()
    for name, points in (("TTS-free", quiet), ("TTS-concurrent", busy)):
        slope, intercept, sd = fit(points)
        ttfts = sorted(p[1] for p in points)
        print(f"{name:16} n={len(points):>2}  ttft = {intercept:6.1f} ms "
              f"+ {slope:.4f} ms/uncached-token   resid sd {sd:5.1f} ms")
        print(f"{'':16}         min {ttfts[0]:6.1f}  p50 {st.median(ttfts):6.1f}  "
              f"max {ttfts[-1]:6.1f}  mean {st.mean(ttfts):6.1f}")
        print(f"{'':16}         at 480 uncached: {intercept + slope * 480:6.1f} ms")
    delta = st.median([p[1] for p in busy]) - st.median([p[1] for p in quiet])
    print(f"\nmedian TTFT penalty for running against the TTS: {delta:+.1f} ms")


if __name__ == "__main__":
    main()
