#!/usr/bin/env python3
"""Task 157: what d3-flash Q8_0 does on this box, measured.

AMBIENT HTTP TO THE BENCH SERVER ON 127.0.0.1:18807 AND NOTHING ELSE. The four
live speech units keep running; this file never starts, stops or reloads any of
them. The server it talks to was brought up by `guarded_server.sh` under task
99's watchdog.

THE STATES ARE THE REPO'S OWN AND NOBODY'S WORDS.
  * the interpretation arm replays `bench/138/bench_interpret.py`'s `scenes()`
    -- 131's own `SceneTask.compute()` over a seeded room -- and renders each
    one with production's `l4.scene_brief`, so the state d3 reads is the state
    the robot would send;
  * the intent arm replays `bench/89/gx10-2/sets/intent_set.json`, 40 utterances
    whose own header records that they were invented for task 89 and are "not
    drawn from the store, from any transcript, or from anything Ryan said".
Ryan's turns live in the brain's store on gx10-1 and are not copied here.

ONE QUESTION PER REQUEST in the scored arms. The Livesport card measures a
shared-prefix artefact on the stock server (mean |dp| 0.00844, max 0.289)
because a non-causal trunk re-reads the state through every question. Arm C
tests whether this build still has it; the scored arms do not depend on the
answer.

Usage:  python3 bench/157/gx10-2/bench_d3.py [out.json]
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys
import time
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[3]
for part in ("brain", "mind", "perception"):
    sys.path.insert(0, str(REPO / part / "src"))
sys.path.insert(0, str(REPO / "bench" / "138"))

URL = "http://127.0.0.1:18807/v1/systemone"
ONE_HZ = pathlib.Path.home() / ".local/state/hexapod/1hz"
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "bench/157/gx10-2/run.json"

from brain.social import l4                      # noqa: E402
from brain.social import rows as social_rows     # noqa: E402


def ask(payload, timeout=120.0):
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = json.load(r)
    return body, (time.perf_counter() - t0) * 1000.0


def mem_gib():
    for line in pathlib.Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return float(line.split()[1]) / 1048576.0
    return float("nan")


# ---------------------------------------------------------------- questions

KIND_Q = {
    "type": "choice",
    "instructions": l4.INTERPRET_SYSTEM,
    "criteria": {k: None for k in social_rows.INTERPRET_KINDS},
}
INTENT_Q = {
    "type": "noul",
    "instructions": ("Is the speaker stating an intention to do something themselves, "
                     "later? Answer true only for an intention they have not yet "
                     "carried out. A question, an instruction to the robot, an "
                     "observation, something already done, something decided "
                     "against, and something merely conditional are all false."),
    "criteria": {"false": "no stated future intention of their own",
                 "true": "the speaker states an intention to do something later"},
}


def kind_answer(state):
    body, ms = ask({"state": state, "questions": {"kind": KIND_Q}})
    a = body["answers"]["kind"]
    return a, ms, body["usage"]["input_tokens"]


def intent_answer(text):
    body, ms = ask({"state": text, "questions": {"intent": INTENT_Q}})
    return body["answers"]["intent"], ms, body["usage"]["input_tokens"]


# -------------------------------------------------------------------- arms

def arm_determinism(state, n=20):
    """Step 2. n identical requests. Expected: every probability identical."""
    rows, first = [], None
    for i in range(n):
        a, ms, toks = kind_answer(state)
        probs = a["probabilities"]
        if first is None:
            first = probs
        rows.append({"i": i, "ms": round(ms, 2),
                     "identical": probs == first,
                     "max_dp": max(abs(probs[k] - first[k]) for k in first)})
    return {"n": n, "input_tokens": toks,
            "identical": sum(r["identical"] for r in rows),
            "max_dp_over_all": max(r["max_dp"] for r in rows),
            "first_probabilities": first, "rows": rows}


def arm_shared_prefix(states):
    """Arm C. The same three questions asked together, then one per request."""
    three = {"kind": KIND_Q, "intent": INTENT_Q,
             "salience": {"type": "score",
                          "instructions": "How much does this scene call for the robot to act?",
                          "criteria": ["not at all", "a little", "somewhat", "a lot", "urgently"]}}
    out = []
    for s in states:
        multi, _ = ask({"state": s, "questions": three})
        worst = 0.0
        for qid, q in three.items():
            single, _ = ask({"state": s, "questions": {qid: q}})
            A, B = multi["answers"][qid], single["answers"][qid]
            if "probabilities" in A:
                worst = max(worst, max(abs(A["probabilities"][k] - B["probabilities"][k])
                                       for k in A["probabilities"]))
            else:
                worst = max(worst, abs(A["noul"] - B["noul"]))
        out.append({"state_chars": len(s), "max_dp": worst})
    return {"n_states": len(states), "max_dp": max(r["max_dp"] for r in out),
            "card_stock_server_max_dp": 0.289, "rows": out}


def arm_latency(states_by_len, n=50):
    """Step 3. n requests at each prompt length, p50 and p95, beside the 1 Hz record."""
    out = {}
    for label, state in states_by_len.items():
        ms_list, toks = [], None
        mem_before = mem_gib()
        t_start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for _ in range(n):
            _a, ms, toks = kind_answer(state)
            ms_list.append(ms)
        ms_list.sort()
        out[label] = {
            "input_tokens": toks, "n": n,
            "p50_ms": round(statistics.median(ms_list), 1),
            "p95_ms": round(ms_list[min(len(ms_list) - 1, int(0.95 * len(ms_list)))], 1),
            "min_ms": round(ms_list[0], 1), "max_ms": round(ms_list[-1], 1),
            "started": t_start, "ended": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "mem_before_gib": round(mem_before, 2), "mem_after_gib": round(mem_gib(), 2),
        }
    return out


def arm_interpret(n_scenes=40, pairs=20):
    """Step 4a. 138's scenes, posed as a choice over the kind vocabulary.

    THE FIXTURE CARRIES NO EXPECTED KIND, so there is no accuracy number to
    report and none is invented (the brief's own rule for a missing labelled
    set). What it does carry is 138's Tier B answer per scene, and what is
    measurable without labels is reproducibility -- which is the property the
    brief is about, and the one 138 measured at 17 of 20.
    """
    from bench_interpret import scenes                       # noqa: E402
    scn = scenes(n_scenes)
    briefs = [l4.scene_brief(s, None)[0] for s in scn]
    rows = []
    for i, b in enumerate(briefs):
        a, ms, toks = kind_answer(b)
        rows.append({"scene": i, "choice": a["choice"], "confidence": a["confidence"],
                     "p_top": max(a["probabilities"].values()),
                     "p_unclear": a["probabilities"]["unclear"],
                     "probabilities": a["probabilities"], "ms": round(ms, 2),
                     "input_tokens": toks})
    # the duplicate arm: the first `pairs` scenes asked a second time
    dups = []
    for i in range(min(pairs, len(briefs))):
        a, _ms, _t = kind_answer(briefs[i])
        same = a["probabilities"] == rows[i]["probabilities"]
        dups.append({"scene": i, "first": rows[i]["choice"], "second": a["choice"],
                     "agreed": a["choice"] == rows[i]["choice"],
                     "bit_identical": same})
    # concordance with 138's recorded Tier B answers on the same scene indices
    tierb = {}
    p138 = REPO / "bench/138/interpret.json"
    if p138.exists():
        for r in json.loads(p138.read_text())["rows"]:
            if r.get("repeat_of") is None and r.get("parsed") and r.get("kind"):
                tierb.setdefault(r["scene"], r["kind"])
    conc = [{"scene": r["scene"], "d3": r["choice"], "tier_b": tierb[r["scene"]]}
            for r in rows if r["scene"] in tierb]
    kinds = {}
    for r in rows:
        kinds[r["choice"]] = kinds.get(r["choice"], 0) + 1
    return {
        "n": len(rows), "kinds": kinds,
        "unclear_fraction": round(sum(1 for r in rows if r["choice"] == "unclear") / len(rows), 4),
        "tier_b_unclear_fraction_138": round(45 / 59, 4),
        "p_top": {"p50": round(statistics.median(r["p_top"] for r in rows), 4),
                  "min": round(min(r["p_top"] for r in rows), 4)},
        "duplicate_pairs": len(dups),
        "duplicate_agreed": sum(d["agreed"] for d in dups),
        "duplicate_bit_identical": sum(d["bit_identical"] for d in dups),
        "tier_b_rule_138": "17 of 20",
        "concordance_n": len(conc),
        "concordance_agreed": sum(1 for c in conc if c["d3"] == c["tier_b"]),
        "accuracy": None,
        "accuracy_skipped_because": (
            "bench/138/interpret.json carries no expected kind -- the scenes are "
            "generated, not labelled, which is why 138 measured self-agreement "
            "rather than accuracy. No label is invented here."),
        "rows": rows, "duplicates": dups, "concordance": conc,
    }


def arm_intent():
    """Step 4b, on the one labelled text fixture this repo holds.

    The brief points at the binder's fixtures for an addressed-to-the-robot
    yes/no. `brain/src/brain/turn/binder.py` binds a voice to a face and holds
    no such question, and the appraiser's `addressed` (the field that really
    carries it, `brain/src/brain/mind_loop/appraise.py`) has no labelled set:
    every test supplies it as an INPUT. `bench/89/gx10-2/sets/intent_set.json`
    does carry a label -- `expect_intent_non_empty` over 40 synthetic
    utterances, 12 true and 28 false, with negated, past, conditional and
    third-person cases built in -- so that is the yes/no scored here, and it is
    named for what it is rather than reported as the addressed question.
    """
    p = REPO / "bench/89/gx10-2/sets/intent_set.json"
    data = json.loads(p.read_text())
    rows = []
    for u in data["utterances"]:
        a, ms, toks = intent_answer(u["text"])
        p_true = a["noul"]
        said = p_true >= 0.5
        rows.append({"id": u["id"], "group": u["group"], "expected": u["expect_intent_non_empty"],
                     "p_true": p_true, "answer": said,
                     "correct": said == u["expect_intent_non_empty"],
                     "margin": abs(p_true - 0.5) * 2, "ms": round(ms, 2),
                     "input_tokens": toks})
    wrong = [r for r in rows if not r["correct"]]
    by_group = {}
    for r in rows:
        g = by_group.setdefault(r["group"], {"n": 0, "correct": 0})
        g["n"] += 1
        g["correct"] += r["correct"]
    tp = sum(1 for r in rows if r["expected"] and r["correct"])
    tn = sum(1 for r in rows if not r["expected"] and r["correct"])
    return {
        "fixture": str(p.relative_to(REPO)),
        "fixture_header": data["_header"],
        "n": len(rows), "correct": sum(r["correct"] for r in rows),
        "agreement": round(sum(r["correct"] for r in rows) / len(rows), 4),
        "true_positives": tp, "n_positive": sum(1 for r in rows if r["expected"]),
        "true_negatives": tn, "n_negative": sum(1 for r in rows if not r["expected"]),
        "by_group": by_group,
        "wrong": [{"id": r["id"], "group": r["group"], "expected": r["expected"],
                   "p_true": round(r["p_true"], 4), "margin": round(r["margin"], 4)}
                  for r in wrong],
        "margin_on_wrong": {"max": round(max((r["margin"] for r in wrong), default=0.0), 4),
                            "min": round(min((r["margin"] for r in wrong), default=0.0), 4)},
        "margin_on_right_p50": round(statistics.median(
            [r["margin"] for r in rows if r["correct"]] or [0.0]), 4),
        "rows": rows,
    }


def main():
    res = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "mem_available_gib_at_start": round(mem_gib(), 2),
           "server": URL, "one_hz": str(ONE_HZ)}

    from bench_interpret import scenes
    scn = scenes(4)
    short = l4.scene_brief(scn[0], None)[0]

    print("arm B: determinism, 20 identical requests ...", flush=True)
    res["determinism"] = arm_determinism(short, 20)
    print(f"  identical {res['determinism']['identical']}/20  "
          f"max |dp| {res['determinism']['max_dp_over_all']:.3e}", flush=True)

    print("arm C: multi-question vs one-per-request ...", flush=True)
    res["shared_prefix"] = arm_shared_prefix(
        [l4.scene_brief(s, None)[0] for s in scn])
    print(f"  max |dp| {res['shared_prefix']['max_dp']:.3e}", flush=True)

    print("arm D: latency at three prompt lengths ...", flush=True)
    filler = (" The hallway light has been orange since six and the radiator in the "
              "workshop ticks when it warms. Nothing in the room has moved.")
    #: The filler counts were calibrated against this server's own
    #: `usage.input_tokens`, not guessed: 0 -> 274, 20 -> 814, 64 -> ~2056.
    #: The floor is 274 because the question itself (the interpretation
    #: instruction plus seven options) is most of a short prompt -- the brief's
    #: "about 200" is not reachable with the robot's real question, and the
    #: measured count is reported rather than the target.
    res["latency"] = arm_latency({
        "short": short,
        "medium": short + filler * 20,
        "long": short + filler * 64,
    }, n=50)
    for k, v in res["latency"].items():
        print(f"  {k:<7} {v['input_tokens']:>5} tok  p50 {v['p50_ms']:>7.1f} ms  "
              f"p95 {v['p95_ms']:>7.1f} ms", flush=True)

    print("arm E1: 138's interpretation scenes ...", flush=True)
    res["interpret"] = arm_interpret()
    e = res["interpret"]
    print(f"  n {e['n']}  unclear {e['unclear_fraction']:.2%} "
          f"(138's Tier B {e['tier_b_unclear_fraction_138']:.2%})  "
          f"dup agreed {e['duplicate_agreed']}/{e['duplicate_pairs']}", flush=True)

    print("arm E2: 89's labelled intent utterances ...", flush=True)
    res["intent"] = arm_intent()
    i = res["intent"]
    print(f"  n {i['n']}  agreement {i['agreement']:.2%}  "
          f"TP {i['true_positives']}/{i['n_positive']}  TN {i['true_negatives']}/{i['n_negative']}",
          flush=True)

    res["ended"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    res["mem_available_gib_at_end"] = round(mem_gib(), 2)
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(f"\nwrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
