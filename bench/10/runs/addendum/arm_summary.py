#!/usr/bin/env python3
"""bench/10/runs/addendum/arm_summary.py -- one arm's per-turn table and p50s.

The addendum rerun compares three arms on one set of rows, so the arithmetic
that the first run did by hand per arm is done here once, from the three files
each arm already has:

  * `measure.md`'s "### Joined" table -- the cross-row join `pi_summary.py`
    does on `anchor_ts` (end of speech is on the mic row, first audio on the
    Pi's driven row) plus the Pi's `ws-speak summary` fields;
  * `arm-table.txt --json` -- the terminal `runs` row, the `decode_pacing`
    ledger row, and first clause -> first audio;
  * `chain.json` -- the mic row's anchor, so a turn the endpointer split (a
    mic row with no `speech_end`) can be excluded from the percentiles the way
    `c3-continuous/NOTES.md` excluded turn 8.

p50/p95 are nearest rank, the rule `bench/09` and `pi_summary.py` use.

    python3 bench/10/runs/addendum/arm_summary.py <arm-dir> [--label ...]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys


def pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    r = max(1, round(q * len(s) + 0.5))
    return s[min(r, len(s)) - 1]


def fmt(v, nd=3):
    return "-" if v is None else f"{v:.{nd}f}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("arm_dir")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    d = pathlib.Path(a.arm_dir)

    # --- the joined table out of measure.md -------------------------------
    text = (d / "measure.md").read_text()
    joined: dict[str, dict] = {}
    block = text.split("### Joined", 1)
    if len(block) == 2:
        for line in block[1].splitlines():
            if not line.startswith("| r"):
                continue
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            run = c[0]
            def num(x):
                try:
                    return float(x)
                except ValueError:
                    return None
            joined[run] = {
                "eos_to_tts_req": num(c[1]), "eos_to_audio": num(c[2]),
                "audio": num(c[3]), "pi_wall": num(c[4]),
                "underruns": num(c[5]), "behind_ms": num(c[6]),
            }

    # --- arm-table, as json ----------------------------------------------
    out = subprocess.run(
        [sys.executable, str(pathlib.Path(__file__).parent.parent / "arm_table.py"),
         str(d / "store-snapshot.sqlite"), str(d / "run_ids.txt"), "--json"],
        capture_output=True, text=True, check=True).stdout
    arm = {r["run_id"]: r for r in json.loads(out)}

    # --- the mic row's anchor, per run -----------------------------------
    anchors: dict[str, str] = {}
    finals: dict[str, float] = {}
    ttfts: dict[str, float] = {}
    for row in json.loads((d / "chain.json").read_text()):
        if row.get("role") == "drive" and row.get("run_id"):
            anchors[row["run_id"]] = row.get("anchor") or "-"
            if row.get("to_final") is not None:
                finals[row["run_id"]] = row["to_final"] / 1000.0
            if row.get("to_ttft") is not None:
                ttfts[row["run_id"]] = row["to_ttft"] / 1000.0

    run_ids = [r.strip() for r in (d / "run_ids.txt").read_text().splitlines() if r.strip()]

    print(f"# {a.label or d.name}: per turn, and the p50s")
    print()
    print("`clean` = the mic row is anchored on `speech_end`. A turn the endpointer")
    print("split leaves the second half with no `speech_end`, so its eos-anchored")
    print("columns are artefacts of the anchor and it is excluded from the p50s")
    print("(the rule `c3-continuous/NOTES.md` set for the first run's turn 8).")
    print()
    head = ("| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | "
            "first clause>first audio | total (eos>audio.end) | underruns | behind % | "
            "tok/s | bursts | prompt tok | prompt tok/burst |")
    print(head)
    print("|" + "---|" * (head.count("|") - 1))

    rows = []
    for i, run in enumerate(run_ids, 1):
        j = joined.get(run, {})
        t = arm.get(run, {})
        clean = anchors.get(run) == "speech_end"
        total = None
        if j.get("eos_to_audio") is not None and j.get("audio") is not None:
            total = j["eos_to_audio"] + j["audio"]
        behind_pct = None
        if j.get("behind_ms") is not None and j.get("pi_wall"):
            behind_pct = 100.0 * j["behind_ms"] / (j["pi_wall"] * 1000.0)
        rec = {
            "n": i, "run": run, "clean": clean,
            "eos_to_final": finals.get(run), "ttft": ttfts.get(run),
            "eos_to_tts_req": j.get("eos_to_tts_req"), "eos_to_audio": j.get("eos_to_audio"),
            "fc_to_fa": t.get("first_clause_to_first_audio_s"),
            "total": total, "underruns": j.get("underruns"), "behind_pct": behind_pct,
            "tok_s": t.get("tok_per_s_wall"), "bursts": t.get("bursts"),
            "prompt": t.get("prompt_tokens"), "per_burst": t.get("prompt_tokens_per_burst"),
            "state": t.get("state"),
        }
        rows.append(rec)
        print(f"| {i} | `{run}` | {'y' if clean else '**n**'} | {fmt(rec['eos_to_final'])} | "
              f"{fmt(rec['ttft'])} | {fmt(rec['eos_to_tts_req'])} | {fmt(rec['eos_to_audio'])} | "
              f"{fmt(rec['fc_to_fa'])} | {fmt(rec['total'],2)} | "
              f"{'-' if rec['underruns'] is None else int(rec['underruns'])} | "
              f"{fmt(rec['behind_pct'],1)} | {fmt(rec['tok_s'],2)} | "
              f"{rec['bursts'] if rec['bursts'] is not None else '-'} | "
              f"{rec['prompt'] if rec['prompt'] is not None else '-'} | "
              f"{rec['per_burst'] if rec['per_burst'] else '-'} |")

    def col(key, clean_only=True):
        return [r[key] for r in rows if r[key] is not None and (r["clean"] or not clean_only)]

    print()
    print("## p50 / p95, nearest rank")
    print()
    print("| span | n (clean) | p50 | p95 | min | max | n (all) | p50 (all) |")
    print("|---|---|---|---|---|---|---|---|")
    for label, key, nd in [
        ("eos -> final", "eos_to_final", 3),
        ("send -> first delta (TTFT)", "ttft", 3),
        ("eos -> first TTS request", "eos_to_tts_req", 3),
        ("eos -> first audio sent", "eos_to_audio", 3),
        ("first clause -> first audio", "fc_to_fa", 3),
        ("total (eos -> audio.end)", "total", 2),
        ("`behind` as % of the Pi's reply wall", "behind_pct", 1),
        ("Tier A tok/s while TTS runs", "tok_s", 2),
        ("prompt tokens per turn", "prompt", 0),
    ]:
        c, allv = col(key), col(key, clean_only=False)
        print(f"| {label} | {len(c)} | {fmt(pct(c,0.50),nd)} | {fmt(pct(c,0.95),nd)} | "
              f"{fmt(min(c) if c else None,nd)} | {fmt(max(c) if c else None,nd)} | "
              f"{len(allv)} | {fmt(pct(allv,0.50),nd)} |")

    und_clean = [r["underruns"] for r in rows if r["clean"] and r["underruns"] is not None]
    und_all = [r["underruns"] for r in rows if r["underruns"] is not None]
    print()
    print(f"- **underruns**: {int(sum(und_clean))} over the {len(und_clean)} clean turns; "
          f"{int(sum(und_all))} over all {len(und_all)} joined turns "
          f"(per turn: {[int(x) for x in und_all]})")
    # SILENT is a terminal state too (`docs/contracts/store.md`, the `runs`
    # CHECK): the model produced a reply that was empty once tags and cues
    # were stripped, so the run ended cleanly with nothing to speak.
    finished = [r for r in rows if r["state"] in ("FINAL", "SILENT")]
    print(f"- **turns that finished**: {len(finished)} of {len(rows)} "
          f"(states: {[r['state'] for r in rows]})")
    bursts = [r["bursts"] for r in rows if r["bursts"] is not None]
    if bursts:
        print(f"- **bursts per turn**: {bursts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
