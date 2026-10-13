#!/usr/bin/env python3
"""Task 157 § 8: the two published Q8_0 files answer the same questions.

`Livesport/d3-flash-GGUF` reports its decision type as `pplx-decider` and
`ggml-org/vllm-d3-flash-GGUF` reports `vllm-d3`. The type picks the confidence
formula (entropy for d3, a p_max form for everything else) and, on paper, the
shared-prefix behaviour. This asks whether it also changes the PROBABILITIES,
which are the thing a consumer would read.

Run against each server in turn; the Livesport numbers come from run.json.
Usage:  python3 bench/157/gx10-2/compare_files.py <out.json>
"""
from __future__ import annotations
import json, math, pathlib, statistics, sys, time, urllib.request

REPO = pathlib.Path(__file__).resolve().parents[3]
for part in ("brain", "mind", "perception"):
    sys.path.insert(0, str(REPO / part / "src"))
sys.path.insert(0, str(REPO / "bench" / "138"))
URL = "http://127.0.0.1:18807/v1/systemone"

from brain.social import l4                     # noqa: E402
from brain.social import rows as social_rows    # noqa: E402
from bench_interpret import scenes              # noqa: E402

KIND_Q = {"type": "choice", "instructions": l4.INTERPRET_SYSTEM,
          "criteria": {k: None for k in social_rows.INTERPRET_KINDS}}
INTENT_Q = json.loads((REPO / "bench/157/gx10-2/intent_question.json").read_text())


def ask(payload):
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r), (time.perf_counter() - t0) * 1000.0


def main():
    out = pathlib.Path(sys.argv[1])
    base = json.loads((REPO / "bench/157/gx10-2/run.json").read_text())
    briefs = [l4.scene_brief(s, None)[0] for s in scenes(40)]
    intents = json.loads((REPO / "bench/89/gx10-2/sets/intent_set.json").read_text())["utterances"]

    rows, ms_all = [], []
    for i, b in enumerate(briefs):
        body, ms = ask({"state": b, "questions": {"kind": KIND_Q}})
        ms_all.append(ms)
        a = body["answers"]["kind"]
        ref = base["interpret"]["rows"][i]
        dp = max(abs(a["probabilities"][k] - ref["probabilities"][k]) for k in a["probabilities"])
        p = list(a["probabilities"].values())
        H = -sum(x * math.log(x) for x in p if x > 0)
        rows.append({"scene": i, "choice": a["choice"], "livesport_choice": ref["choice"],
                     "flip": a["choice"] != ref["choice"], "max_dp": dp,
                     "confidence_served": a["confidence"],
                     "entropy_form": max(0.0, min(1.0, 1 - H / math.log(len(p))))})

    irows = []
    for u, ref in zip(intents, base["intent"]["rows"]):
        body, ms = ask({"state": u["text"], "questions": {"intent": INTENT_Q}})
        ms_all.append(ms)
        p_true = body["answers"]["intent"]["noul"]
        irows.append({"id": u["id"], "expected": u["expect_intent_non_empty"],
                      "p_true": p_true, "correct": (p_true >= 0.5) == u["expect_intent_non_empty"],
                      "dp_vs_livesport": abs(p_true - ref["p_true"])})

    res = {
        "file": "ggml-org/vllm-d3-flash-GGUF :: vllm-d3-flash-Q8_0.gguf",
        "decision_type": "vllm-d3",
        "compared_against": "Livesport/d3-flash-GGUF :: d3-flash-Q8_0.gguf (pplx-decider)",
        "interpret": {
            "n": len(rows), "flips": sum(r["flip"] for r in rows),
            "max_dp": max(r["max_dp"] for r in rows),
            "median_dp": statistics.median(r["max_dp"] for r in rows),
            "confidence_is_entropy_form": all(
                abs(r["confidence_served"] - r["entropy_form"]) < 1e-9 for r in rows),
            "rows": rows,
        },
        "intent": {
            "n": len(irows), "correct": sum(r["correct"] for r in irows),
            "max_dp": max(r["dp_vs_livesport"] for r in irows),
            "median_dp": statistics.median(r["dp_vs_livesport"] for r in irows),
            "rows": irows,
        },
        "latency_p50_ms": round(statistics.median(ms_all), 1),
    }
    out.write_text(json.dumps(res, indent=1) + "\n")
    i = res["interpret"]
    print(f"interpret: {i['n']} scenes, {i['flips']} flipped choice, "
          f"max |dp| {i['max_dp']:.3e}, median |dp| {i['median_dp']:.3e}")
    print(f"  confidence served IS the entropy form: {i['confidence_is_entropy_form']}")
    j = res["intent"]
    print(f"intent:    {j['correct']}/{j['n']} correct, max |dp| vs Livesport {j['max_dp']:.3e}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
