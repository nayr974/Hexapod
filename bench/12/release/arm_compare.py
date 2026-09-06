#!/usr/bin/env python3
"""The release-knob decision, from the two arms' own files.

    uv run python bench/12/release/arm_compare.py

Reads only what the arms wrote: `ledger-audit.txt` (the burst lines and the
per-request `tier=a` rows), the arm's `store-snapshot.sqlite` (the
`decode_pacing` rows, read-only) and `pi-journal.txt` via
`bench/12/ttft/common.py`. Nothing is sent anywhere.

`p50`/`p90` are nearest rank, the same rule `arm_summary.py` uses.
"""
from __future__ import annotations

import json
import pathlib
import re
import sqlite3
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ttft"))
import common  # noqa: E402

common.ROOT = HERE / "runs"

ARMS = sys.argv[1:] or ["poll", "event"]
BASELINE = {"poll": 1142, "event": 1435, "event-perturbed": 1298}

AFTER_RE = re.compile(
    r"burst (\d+): .*started ([\d.]+) s (AFTER|BEFORE) first_audio")


def rank(values, q):
    if not values:
        return None
    vs = sorted(values)
    i = max(0, min(len(vs) - 1, -(-int(q * len(vs)) // 1) - 1))
    return vs[i]


def pacing(arm):
    db = common.ROOT / arm / "store-snapshot.sqlite"
    out = []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    for (js,) in con.execute(
        "select json from ledger where id>? order by id", (BASELINE[arm],)
    ):
        row = json.loads(js)
        if isinstance(row, str):
            row = json.loads(row)
        if row.get("event") == "decode_pacing":
            out.append(row)
    return out


def main():
    print("# the release knob, arm by arm")
    print("# aborted turn = a `decode_pacing` row with hold_release == 'audio_sent'")
    print()
    hdr = f"{'metric':44}" + "".join(f"{a:>22}" for a in ARMS)
    print(hdr)
    print("-" * len(hdr))
    cells = {}
    for arm in ARMS:
        rows = pacing(arm)
        aborted = [r for r in rows if r.get("hold_release") == "audio_sent"]
        holds = [float(r["hold_s"]) for r in aborted]
        text = (common.ROOT / arm / "ledger-audit.txt").read_text()
        after = []
        for line in text.splitlines():
            m = AFTER_RE.search(line)
            if m and m.group(1) == "2":
                v = float(m.group(2))
                after.append(v if m.group(3) == "AFTER" else -v)
        # the cap turns' burst 2 starts before the audio; the knob is about the
        # turns whose hold ended on the mark, so they are dropped from the
        # primary number and counted separately.
        on_mark = [v for v in after if v >= 0]
        joined = set(common.chain_runs(arm))
        replies = common.pi_replies(arm)
        deltas = common.pi_deltas(arm)
        gaps = []
        for r in aborted:
            arr = sorted(deltas.get(r.get("run_id"), []))
            if len(arr) > 1:
                gaps.append(max((arr[i + 1] - arr[i]).total_seconds()
                                for i in range(len(arr) - 1)))
        under = sum(replies[k]["underruns"] for k in replies if k in joined)
        chunks = sum(replies[k]["chunks"] for k in replies if k in joined)
        slow = sum(replies[k]["slow"] for k in replies if k in joined)
        ttft2 = [row["ttft_ms"] / 1000 for row in common.tier_a_requests(arm)
                 if row.get("burst") == "2" and row.get("ttft_ms")]
        cells[arm] = {
            "aborted turns": len(aborted),
            "burst 2 after first_audio p50 (s)": rank(on_mark, 0.5),
            "burst 2 after first_audio p90 (s)": rank(on_mark, 0.9),
            "burst 2 after first_audio max (s)": max(on_mark) if on_mark else None,
            "hold_s p50": rank(holds, 0.5),
            "hold_s p90": rank(holds, 0.9),
            "hold_s min / max": f"{min(holds):.3f} / {max(holds):.3f}" if holds else None,
            "longest text gap p50 (s)": rank(gaps, 0.5),
            "longest text gap p90 (s)": rank(gaps, 0.9),
            "request 2 TTFT p50 (s)": rank(ttft2, 0.5),
            "underruns / chunks (10 joined)": f"{under} / {chunks}",
            "underruns per 100 chunks": round(100 * under / chunks, 3) if chunks else None,
            "slow chunks %": round(100 * slow / chunks, 2) if chunks else None,
        }
    for key in cells[ARMS[0]]:
        row = f"{key:44}"
        for arm in ARMS:
            v = cells[arm][key]
            row += f"{(f'{v:.3f}' if isinstance(v, float) else str(v)):>22}"
        print(row)


main()
