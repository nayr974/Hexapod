#!/usr/bin/env python3
"""The Pi's text droughts, against `hold_s` + request 2's TTFT.

    uv run python bench/12/ttft/gaps.py

The Pi logs every reply delta's arrival (`Proactive message received`) but
only a per-reply TOTAL for underruns, so this aligns the thing that CAN be
aligned: the longest interval in which no new text reached the speaker.
`bench/12/ttft/ANALYSIS.md` section 1(b).
"""

from __future__ import annotations

import statistics as st
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import common  # noqa: E402


def main() -> None:
    for arm in common.ARMS:
        requests: dict[str, list[dict]] = {}
        for row in common.tier_a_requests(arm):
            requests.setdefault(row["run"], []).append(row)
        pacing = common.pacing_rows(arm)
        waits = common.hold_wait_s(arm)
        joined = set(common.chain_runs(arm))
        replies = common.pi_replies(arm)
        deltas = common.pi_deltas(arm)

        print("=" * 96)
        print(arm)
        print(f"{'run':15}{'deltas':>7}{'gap>0.5':>8}{'gap>1.0':>8}{'max gap':>9}"
              f"{'hold_s':>8}{'ttft2 s':>8}{'predicted':>10}{'err ms':>8}"
              f"{'under':>6}{'chunks':>7}{'slow':>6}{'joined':>7}")
        errors = []
        totals = {True: [0, 0, 0, 0], False: [0, 0, 0, 0]}
        for run, rows in sorted(requests.items(), key=lambda kv: kv[1][0]["start"]):
            arrivals = sorted(deltas.get(run, []))
            if len(arrivals) < 2:
                continue
            gaps = [
                (arrivals[i + 1] - arrivals[i]).total_seconds()
                for i in range(len(arrivals) - 1)
            ]
            longest = max(gaps)
            rows.sort(key=lambda r: r["start"])
            hold = pacing.get(run, {}).get("hold_s", waits.get(run))
            second = rows[1]["ttft_ms"] / 1000 if len(rows) > 1 and rows[1]["ttft_ms"] else None
            predicted = hold + second if (hold is not None and second is not None) else None
            err = None if predicted is None else (longest - predicted) * 1000
            if err is not None:
                errors.append(err)
            reply = replies.get(run, {})
            bucket = totals[run in joined]
            bucket[0] += 1
            bucket[1] += reply.get("underruns", 0)
            bucket[2] += reply.get("chunks", 0)
            bucket[3] += reply.get("slow", 0)
            print(f"{run:15}{len(arrivals):>7}"
                  f"{sum(1 for g in gaps if g > 0.5):>8}{sum(1 for g in gaps if g > 1.0):>8}"
                  f"{longest:>9.2f}"
                  f"{'-' if hold is None else f'{hold:.3f}':>8}"
                  f"{'-' if second is None else f'{second:.3f}':>8}"
                  f"{'-' if predicted is None else f'{predicted:.3f}':>10}"
                  f"{'-' if err is None else f'{err:+.0f}':>8}"
                  f"{reply.get('underruns', '-'):>6}{reply.get('chunks', '-'):>7}"
                  f"{reply.get('slow', '-'):>6}{('yes' if run in joined else 'no'):>7}")
        if errors:
            print(f"\n  drought == hold_s + ttft2 on {len(errors)} aborted request(s): "
                  f"|error| max {max(abs(e) for e in errors):.0f} ms, "
                  f"median {st.median(errors):+.0f} ms")
        for name, key in (("the 10 JOINED turns", True), ("the split halves", False)):
            n, under, chunks, slow = totals[key]
            if not chunks:
                continue
            print(f"  {name}: {n} repl(y|ies), underruns {under} over {chunks} chunks "
                  f"= {100 * under / chunks:.3f} per 100; slow {slow} = "
                  f"{100 * slow / chunks:.2f} %")


if __name__ == "__main__":
    main()
