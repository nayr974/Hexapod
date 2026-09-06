#!/usr/bin/env python3
"""bench/13/addendum/compare.py -- task 12 arm B, check 1 and check 2 side by side.

Reads each arm's own `store-snapshot.sqlite` and `run_ids.txt`, and nothing
else, so the three arms are computed by one piece of arithmetic:

  * `runs`   -- `gate`, `ttft_ms`, `total_ms`, the token counts. **`runs.ttft_ms`
                starts at `_start_run` (`brain/src/brain/turn/engine.py:695-704`),
                which the engine reaches only after `GateStack.decide` has
                returned, so it does NOT contain the floor classifier.**
  * ledger `turn_marks` (`source='gateway'`) -- the mic socket's own chain.
                The **drive** row carries `send_to_first_delta_ms`, which is the
                "TTFT" task 12's D.4 quoted (arm B p50 1.204 s) and the only one
                of the two that DOES contain the gates. The **driven** row is
                the Pi's per-reply socket and carries `first_audio`.
  * ledger `model_gateway` rows with `tags.kind == "floor-classify"` -- the
                Tier B call the floor gate makes, matched to the run whose first
                `runs` row is the next one after the call.
  * ledger `decode_pacing` -- `hold_s`, `hold_release`, `hold_release_mode`.

p50/p90 are nearest rank, the convention every arm table in this repo uses.

    uv run python bench/13/addendum/compare.py
"""
from __future__ import annotations

import datetime as dt
import json
import math
import pathlib
import sqlite3
import sys

ARMS = [
    ("task 12 arm B (event)", "bench/12/release/runs/event"),
    ("check 1 (as it will run)", "bench/13/addendum/check1"),
    ("check 2 (like-for-like)", "bench/13/addendum/check2"),
]


def pct(vals, p):
    v = sorted(x for x in vals if x is not None)
    return v[max(1, math.ceil(p / 100 * len(v))) - 1] if v else None


def fmt(x, nd=3):
    return "-" if x is None else f"{x:.{nd}f}"


def epoch(text):
    return dt.datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()


def rows_of(db, source):
    for i, ts, blob in db.execute(
            "select id, ts, json from ledger where source=? order by id", (source,)):
        j = json.loads(blob)
        if isinstance(j, str):
            j = json.loads(j)
        yield i, ts, j


def load(dirname):
    d = pathlib.Path(dirname)
    ids = [x.strip() for x in (d / "run_ids.txt").read_text().split() if x.strip()]
    db = sqlite3.connect(f"file:{d / 'store-snapshot.sqlite'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row

    marks = {}
    pacing = {}
    for _, _, j in rows_of(db, "gateway"):
        if j.get("event") == "turn_marks" and j.get("run_id"):
            marks.setdefault(j["run_id"], {})["driven" if j.get("driven") else "drive"] = j
        elif j.get("event") == "decode_pacing" and j.get("run_id"):
            pacing[j["run_id"]] = j
    classify = [(ts, j) for _, ts, j in rows_of(db, "model_gateway")
                if (j.get("tags") or {}).get("kind") == "floor-classify"]

    turns = []
    for i, rid in enumerate(ids, 1):
        r = db.execute(
            "select gate, max(ttft_ms) t, max(total_ms) tot, max(prompt_tokens) p, "
            "max(cached_tokens) c, min(ts) t0 from runs where run_id=?", (rid,)).fetchone()
        rec = {
            "n": i, "run": rid, "gate": r["gate"], "runs_ttft_ms": r["t"],
            "runs_total_ms": r["tot"], "prompt": r["p"], "cached": r["c"],
            "uncached": (r["p"] - r["c"]) if r["p"] is not None and r["c"] is not None else None,
            "classifier": "classifier" in (r["gate"] or ""),
            "classify_ms": None, "ttft_chain": None, "eos_audio": None,
            "fc_fa": None, "eos_final": None, "clean": False,
            "requests": None, "hold_s": None, "hold_release": None, "release_mode": None,
        }
        if rec["classifier"]:
            before = [ms for ts, ms in ((t, j.get("total_ms")) for t, j in classify) if ts <= r["t0"]]
            rec["classify_ms"] = before[-1] if before else None
        m = marks.get(rid, {})
        drive, driven = m.get("drive"), m.get("driven")
        if drive:
            ch = drive.get("chain") or {}
            rec["clean"] = drive.get("anchor") == "speech_end"
            if rec["clean"]:
                rec["ttft_chain"] = (ch.get("send_to_first_delta_ms") or 0) / 1000.0 or None
                rec["eos_final"] = (ch.get("eos_to_final_ms") or 0) / 1000.0 or None
        if driven:
            ch = driven.get("chain") or {}
            rec["fc_fa"] = (ch.get("first_clause_to_first_audio_ms") or 0) / 1000.0 or None
            fa = (driven.get("marks_ms") or {}).get("first_audio")
            if fa is not None and drive and drive.get("anchor_ts") and rec["clean"]:
                rec["eos_audio"] = (epoch(driven["anchor_ts"]) + fa / 1000.0
                                    - epoch(drive["anchor_ts"]))
        p = pacing.get(rid)
        if p:
            rec["requests"] = p.get("requests")
            rec["hold_s"] = p.get("hold_s")
            rec["hold_release"] = p.get("hold_release")
            rec["release_mode"] = p.get("hold_release_mode")
        turns.append(rec)
    return turns


def main() -> int:
    data = {label: load(p) for label, p in ARMS}
    print("# task 12 arm B, check 1 and check 2, side by side")
    print()
    print("Generated by `bench/13/addendum/compare.py` from each arm's own "
          "`store-snapshot.sqlite`. p50/p90 nearest rank. `clean` = the mic row is "
          "anchored on `speech_end`, task 10's rule.")
    print()
    for label, turns in data.items():
        print(f"## {label}")
        print()
        print("| # | run | gate | Tier B classify ms | TTFT chain `send>delta` s | runs.ttft_ms | "
              "eos>final s | eos>first audio s | first clause>first audio s | runs.total_ms | "
              "requests | hold_s / release / mode | prompt | cached | uncached |")
        print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for t in turns:
            print(f"| {t['n']} | `{t['run']}` | `{t['gate']}` | "
                  f"{fmt(t['classify_ms'], 1) if t['classify_ms'] else ('yes, unmatched' if t['classifier'] else 'none')} | "
                  f"{fmt(t['ttft_chain'])} | {t['runs_ttft_ms']} | {fmt(t['eos_final'])} | "
                  f"{fmt(t['eos_audio'])} | {fmt(t['fc_fa'])} | {t['runs_total_ms']} | "
                  f"{t['requests']} | {fmt(t['hold_s'])} / {t['hold_release']} / {t['release_mode']} | "
                  f"{t['prompt']} | {t['cached']} | {t['uncached']} |")
        print()
    print("## The percentiles, side by side")
    print()
    cols = list(data)
    print("| metric (p50 / p90) | " + " | ".join(cols) + " |")
    print("|---" * (len(cols) + 1) + "|")

    def row(name, key, nd=3):
        cells = []
        for c in cols:
            v = [t[key] for t in data[c] if t[key] is not None]
            cells.append(f"**{fmt(pct(v,50), nd)}** / {fmt(pct(v,90), nd)}  (n={len(v)})" if v else "-")
        print(f"| {name} | " + " | ".join(cells) + " |")

    row("**TTFT, chain `send > first delta`, s**", "ttft_chain")
    row("runs.ttft_ms (post-gate; excludes the classifier), ms", "runs_ttft_ms", 0)
    row("eos > final, s", "eos_final")
    row("eos > first audio, s", "eos_audio")
    row("first clause > first audio, s", "fc_fa")
    row("runs.total_ms", "runs_total_ms", 0)
    row("hold_s", "hold_s")
    row("prompt tokens", "prompt", 0)
    row("cached tokens", "cached", 0)
    row("uncached tokens", "uncached", 0)
    cells = []
    for c in cols:
        n = sum(1 for t in data[c] if t["classifier"])
        ms = [t["classify_ms"] for t in data[c] if t["classify_ms"] is not None]
        cells.append(f"{n} of {len(data[c])}" + (f"; call {fmt(pct(ms,50),1)} ms p50, "
                                                 f"{fmt(min(ms),1)}-{fmt(max(ms),1)} ms" if ms else ""))
    print("| turns whose floor gate called the Tier B classifier | " + " | ".join(cells) + " |")
    print()
    print("## The same numbers split by whether the floor gate called the classifier")
    print()
    print("| arm | classifier turns: n / TTFT chain p50 / runs.ttft_ms p50 | "
          "solo turns: n / TTFT chain p50 / runs.ttft_ms p50 |")
    print("|---|---|---|")
    for c in cols:
        def cell(sub):
            a = [t["ttft_chain"] for t in sub if t["ttft_chain"] is not None]
            b = [t["runs_ttft_ms"] for t in sub if t["runs_ttft_ms"] is not None]
            return f"n={len(sub)} / {fmt(pct(a,50))} s / {fmt(pct(b,50),0)} ms"
        on = [t for t in data[c] if t["classifier"]]
        off = [t for t in data[c] if not t["classifier"]]
        print(f"| {c} | {cell(on)} | {cell(off)} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
