#!/usr/bin/env python3
"""TASK 94 ROUND TWO, R.4: the P12 lead, tested instead of repeated.

Round one's live finding was that arm A -- today's body -- filed
"Remember to remind me about the dentist, okay?" as a `remember_fact`, which
AGENTS.md:128 says a reminder is not. Arms D/E/F never did. **n was 2**, so it
was a lead and was reported as one. This runs the same prompt at 12 further
seeds on three arms so the lead is either a finding or is not.

Same harness, same gate, same `_count` deltas, same session id the Pi never
speaks. Nothing new is invented: it is one of the 36 prompts, run more times.
"""
from __future__ import annotations

import json
import sys

sys.path.insert(0, "/home/ryan/Repos/Hexapod/bench/94/gx10-1")
import style_bench_r2 as SB  # noqa: E402

import httpx  # noqa: E402
import sqlite3  # noqa: E402

SEEDS = [94500 + i for i in range(12)]
PROBE_ARMS = ["A", "D", "X"]


def main() -> int:
    prompts = {p[0]: p for p in json.load(open(SB.PROMPTS))}
    pid_, shape, text = prompts["P12"]
    specs = SB.tool_specs()
    conn = sqlite3.connect(f"file:{SB.DB}?mode=ro", uri=True)
    out: dict = {}
    with httpx.Client() as cl:
        from brain.context import tier_a_counter
        counter = tier_a_counter(SB.URL, SB.MODEL, tools=specs,
                                 enable_thinking=SB.THINKING)
        g = SB.gate(cl, conn)
        if not g["open"]:
            print("GATE SHUT -- not probing")
            return 2
        start_id = g["reachy_max_turn_id"]
        for arm in PROBE_ARMS:
            _, root, sampling = SB.ARMS[arm]
            asm, _ = SB.build_assembler(root)
            asm.align(counter)
            out[arm] = []
            for seed in SEEDS:
                now = conn.execute(SB.QMAXID).fetchone()[0]
                if now != start_id:
                    print(f"  he spoke ({start_id} -> {now}) -- probe ABANDONED")
                    return 3
                for _att in range(4):
                    SB.wait_idle(cl)
                    b, _ = SB.make_body(asm, specs, text, dict(sampling), seed)
                    r = SB.send(cl, b)
                    if r.get("error") or not r["clean"]:
                        continue
                    out[arm].append({"seed": seed,
                                     "names": [c["name"] for c in r["calls"]],
                                     "text": r["text"]})
                    break
            n = len(out[arm])
            c = sum(1 for x in out[arm] if "remember_fact" in x["names"])
            print(f"  {arm}: remember_fact on {c}/{n} clean seeds")
        gc = SB.gate(cl, conn, verbose=False)
        if gc["reachy_max_turn_id"] != start_id or not gc["open"]:
            print("  closing gate moved -- probe DISCARDED")
            return 3
    (SB.SCR / "p12-probe.json").write_text(json.dumps(out, indent=1))
    print(f"wrote {SB.SCR / 'p12-probe.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
