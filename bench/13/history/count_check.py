#!/usr/bin/env python3
"""How accurate is the history region's incremental token count?

Task 13 Part E. One `/tokenize` call per turn would be one HTTP round trip on
the voice path, which is not affordable, so the region's size between reseals
is kept in WORDS: every appended line's word count comes out of the padding the
last reseal measured, and the reseal is the only place Tier A is asked
anything. That works because `align_filler` is sized under the same
approximation (`blocks.approx_tokens`, words / 0.75, bench/03's convention), so
a line that adds `k` words takes exactly `k` words out of the filler and the
region's size does not move.

The question this script answers is what that costs in accuracy against the
tokenizer that actually caches the prompt: for each of `measure.py`'s ten
turns, the MARGINAL cost of appending its two history lines, counted by
`approx_tokens` and by Tier A's own `/tokenize`.

    uv run python bench/13/history/count_check.py \\
        | tee bench/13/history/01-counter-accuracy.txt

READ-ONLY. It POSTs to Tier A's `/tokenize`, which computes and returns a
count and changes nothing; it opens no store, touches no brain and sends
nothing to the robot.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "brain" / "src"))

from brain.context.blocks import approx_tokens  # noqa: E402
from brain.context.history import HISTORY_HEADER, HISTORY_INTRO  # noqa: E402
from brain.context.tokenizer import tier_a_counter  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from measure import TURNS  # noqa: E402

#: Replies of about the length a two-to-three-sentence answer runs to, one per
#: turn of `measure.py`. They are stand-ins, not recorded replies: the accuracy
#: being measured is the counter's on *prose of this shape*, and the real ten
#: replies land in `00-ten-turns.txt` when the measurement runs.
REPLIES: tuple[str, ...] = (
    "Good evening, Ryan. Ask away, and I will keep each answer to two or three "
    "sentences.",
    "A tripod gait keeps three legs on the ground at all times, alternating two "
    "sets of three, which is fast and stable on flat ground. A wave gait lifts "
    "one leg at a time, so five stay planted; it is much slower but far more "
    "stable on rough or uncertain terrain.",
    "You asked what the difference is between a hexapod's tripod gait and its "
    "wave gait.",
    "A ripple gait moves the legs in two overlapping waves, so two legs are "
    "usually in the air at once. It sits between the two I just described: "
    "faster than the wave gait, less stable than the tripod.",
    "I cannot see the kitchen from here, so I do not know whether the light is "
    "on, whether the kettle is hot, or whether the window is open. If you tell "
    "me, I will remember it for the rest of this conversation.",
    "The second one was whether the kettle is hot, and I still cannot tell.",
    "Your name is Ryan; you told me at the start of this conversation.",
    "I would say so out loud rather than guess, because a stale roster in front "
    "of me is worse than an empty one. I would keep answering from what I had "
    "been told, and I would stop describing the room as though I could still "
    "see it.",
    "You introduced yourself; you asked about the tripod and wave gaits; you "
    "asked what you had just asked; you asked about the ripple gait; you asked "
    "three things about the kitchen; you asked about the second of them; you "
    "asked my name for you; and you asked what I would do if I went blind.",
    "The three kitchen questions, because I have no perception yet and nobody "
    "has told me the answers.",
)

ROBOT = "reachy"
USER = "ryan"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="tier-a")
    a = ap.parse_args()

    count = tier_a_counter(a.url, a.model)
    print("# bench/13/history/count_check.py -- task 13 Part E")
    print(f"$ date -u -> {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"tier A: {a.url}/tokenize, model {a.model}, messages form, no tools")
    print()

    base = f"{HISTORY_HEADER}\n\n{HISTORY_INTRO}"
    text = base
    approx_before, real_before = approx_tokens(text), count(text)
    print(f"header + intro: approx {approx_before}, /tokenize {real_before}")
    print()
    print("| n | words | approx Δ | /tokenize Δ | error | cum approx | cum real | cum error |")
    print("|---|---|---|---|---|---|---|---|")

    rows = []
    for index, (ask, reply) in enumerate(zip(TURNS, REPLIES, strict=True), start=1):
        added = f"\n{USER}: {ask}\n{ROBOT}: {reply}"
        text += added
        approx_now, real_now = approx_tokens(text), count(text)
        d_approx = approx_now - approx_before
        d_real = real_now - real_before
        error = d_approx - d_real
        rows.append({"n": index, "words": len(added.split()),
                     "approx_delta": d_approx, "real_delta": d_real, "error": error,
                     "approx": approx_now, "real": real_now})
        print(f"| {index} | {len(added.split())} | {d_approx} | {d_real} | "
              f"{error:+d} | {approx_now} | {real_now} | "
              f"{approx_now - real_now:+d} |")
        approx_before, real_before = approx_now, real_now

    worst = max(abs(r["error"]) for r in rows)
    total_err = rows[-1]["approx"] - rows[-1]["real"]
    ratio = rows[-1]["real"] / rows[-1]["approx"] if rows[-1]["approx"] else 1.0
    print()
    print(f"ten turns: approx {rows[-1]['approx']} tokens, /tokenize "
          f"{rows[-1]['real']} tokens, error {total_err:+d} "
          f"({100.0 * total_err / rows[-1]['real']:+.1f} %)")
    print(f"worst single-turn error: {worst} tokens")
    print(f"scale (/tokenize over approx): {ratio:.4f} -- this is the number "
          f"`SessionHistory.seal` re-bases `scale` to at every reseal")
    print()
    print("What the error costs: the region's padding is spent in words, so an "
          "over- or under-estimate of this size shifts the reseal by a fraction "
          "of a turn. The seal itself is exact -- it is computed by this same "
          "/tokenize -- so the error never accumulates across reseals.")
    print()
    print(json.dumps(rows, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
