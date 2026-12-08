"""BRIEF 898 (c): REPLAY of the overheard-talk damper and busy ground over a week.

Runs the NEW code (`brain.social.overheard_talk`: `spans_of`,
`weighted_seconds`, `damper`, `ground`; the gate's own `Gate._refuse` and
`mind.gate.act_probability`) over rows exported read-only from gx10-1's store
(12-01T16:29Z to 12-08T17:30Z; the exporter is beside the rows, not here).

    PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
        python bench/898/replay_overheard.py <rows-7d.jsonl.gz> [half_life_s ...]

Population: every `social.l4` words row with outcome `spoken` in
12-01T16:29Z to 12-08T16:30Z (96). Each is joined to its `social.act`
remark (by run id, or the withheld draft's) for the decision instant and its
priced cause (act_p, cost = the floor, value, pressure), and to the
`social.initiate` row whose chosen rung-4 candidate has that value (5 s) for
welcome and gain; without one, welcome 0.5 (the prior mean, at which
`benefit > intrude` is `act_p > floor`) and the gain read off act_p / (value +
pressure), which over-states the damper's bite. A line submitted as `epsilon`
keeps epsilon's override of a `cost` or `posterior` refusal.

The damper is `act_p` less `(1 + gain) x damper` (it is subtracted from the
drive); an afterthought (`continues_exchange`) is not a line it starts and
pays none. "Near" is overheard speech within 120 s before the decision.
Arrival instants are the `social.act` rows with `why = arrival` (perception's
arrival wake is not in the export). Utterance seconds: the final
`turn_marks` span, else `overheard_talk.UTTERANCE_S` (no text exported).
"""

from __future__ import annotations

import bisect
import datetime as dt
import gzip
import json
import statistics
import sys

from brain.social import moment, overheard_talk
from mind.gate import act_probability

END = "2026-12-08T16:30"
NEAR_S = 120.0
GREETING_ID = 8903951  # decision 366: "Morning. I went looking for Kruder ..."


def ep(s: str) -> float:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def load(path: str):
    rows = [json.loads(line) for line in gzip.open(path, "rt")]
    ledger = [r for r in rows if r["k"] == "ledger"]
    marks = [(ep(r["row"]["speech_end_key"]), ep(r["row"]["turn_started_utc"]))
             for r in ledger if r["row"].get("event") == "turn_marks"
             and r["row"].get("reason") == "final" and r["row"].get("speech_end_key")
             and r["row"].get("turn_started_utc")]
    turns = [(ep(r["ts"]), None) for r in rows
             if r["k"] == "turn" and r["source"] == "overheard"]
    spans = overheard_talk.spans_of(turns, marks)
    arrivals = sorted(ep(r["row"]["ts"]) for r in ledger
                      if r["row"].get("event") == "social.act"
                      and r["row"].get("why") == "arrival")
    acts = {}
    for r in ledger:
        if r["row"].get("event") == "social.act" and r["row"].get("kind") == "remark":
            for part in r["row"].get("parts") or ():
                acts[part] = r
    submits = {r["row"].get("run_id"): r["row"] for r in ledger
               if r["row"].get("event") == "social.submit"}
    inits = [r for r in ledger if r["row"].get("event") == "social.initiate"
             and r["row"].get("chosen")]
    words = [r for r in ledger if r["row"].get("event") == "social.l4"
             and r["row"].get("job") == "words" and r["row"].get("outcome") == "spoken"
             and r["ts"] < END]
    lines = []
    for w in words:
        run = w["row"].get("run_id")
        act = acts.get(run) or acts.get(w["row"].get("withheld_run_id"))
        cause = act["row"]["cause"]
        at = ep(act["row"]["ts"])
        chosen = [i["row"]["chosen"] for i in inits
                  if abs(ep(i["ts"]) - at) < 5 and i["row"]["chosen"].get("rung") == 4
                  and abs((i["row"]["chosen"].get("value") or 0)
                          - (cause.get("value") or -1)) < 1e-3]
        sub = submits.get(run) or submits.get(w["row"].get("withheld_run_id")) or {}
        lines.append({
            "id": w["id"], "at": at, "origin": w["row"].get("origin") or "",
            "act_p": float(cause["act_p"]), "floor": float(cause["cost"]),
            "value": float(cause.get("value") or 0.0),
            "pressure": float(cause.get("pressure") or 0.0),
            "welcome": float(chosen[-1]["welcome"]) if chosen else 0.5,
            "gain": float(chosen[-1]["gain"]) if chosen else None,
            "epsilon": sub.get("why") == "epsilon",
        })
    return spans, arrivals, lines


def judge(line, spans, arrivals, half_life):
    t = line["at"]
    i = bisect.bisect_right(arrivals, t) - 1
    since = arrivals[i] if i >= 0 else None
    starts = line["origin"] != "afterthought"
    weighted = overheard_talk.weighted_seconds(spans, now=t, half_life=half_life, since=since)
    damper = overheard_talk.damper(weighted) if starts else 0.0
    if line["gain"] is not None:
        mult = 1.0 + line["gain"]
    else:
        mult = max(1.0, line["act_p"] / max(1e-6, line["value"] + line["pressure"]))
    drive = max(0.0, line["act_p"] / mult - damper)
    act_p = act_probability(drive=drive, gains_total=mult - 1.0, act_mult=1.0)
    w = line["welcome"]
    refusal = moment.Gate._refuse(None, who=None, rung=4, now=t, depth=0.0, speaking=False,
                                  act_p=act_p, floor=line["floor"], benefit=act_p * w,
                                  intrude=line["floor"] * (1.0 - w))
    if refusal in ("cost", "posterior") and line["epsilon"]:
        refusal = None
    ground = overheard_talk.ground(spans, now=t, half_life=half_life, since=since) \
        if starts else ""
    ats = [a for a, _s in spans if a <= t]
    last = t - ats[-1] if ats else float("inf")
    return {"held": refusal is not None, "why": refusal, "damper": damper,
            "weighted": weighted, "check": bool(ground) and refusal is None,
            "ground": ground, "near": last <= NEAR_S, "last_s": last}


def main(argv):
    path = argv[1]
    lives = [float(x) for x in argv[2:]] or [overheard_talk.OVERHEARD_HALF_LIFE_S]
    spans, arrivals, lines = load(path)
    gaps = [b - a for (a, _), (b, _) in zip(spans, spans[1:], strict=False)]
    q = statistics.quantiles(gaps, n=20)
    print(f"overheard utterances {len(spans)}, seconds {sum(s for _a, s in spans):.0f}; "
          f"gap median {q[9]:.0f} s, p90 {q[17]:.0f} s, p95 {q[18]:.0f} s")
    print(f"spoken unprompted lines {len(lines)}")
    for hl in lives:
        got = [(ln, judge(ln, spans, arrivals, hl)) for ln in lines]
        near = [g for ln, g in got if g["near"]]
        far = [g for ln, g in got if not g["near"]]
        print(f"\n== half-life {hl:.0f} s (W {overheard_talk.W_OVERHEARD}, "
              f"scale {overheard_talk.OVERHEARD_SCALE_S:.0f} s)")
        print(f"near (<= {NEAR_S:.0f} s of overheard speech): {len(near)}: held "
              f"{sum(g['held'] for g in near)}, offered the check "
              f"{sum(g['check'] for g in near)}, unchanged "
              f"{sum(not g['held'] and not g['check'] for g in near)}")
        print(f"far: {len(far)}: touched (damper > 0) "
              f"{sum(round(g['damper'], 4) > 0 for g in far)}, held "
              f"{sum(g['held'] for g in far)}, offered the check "
              f"{sum(g['check'] for g in far)}")
        for ln, g in got:
            if g["near"] or g["held"]:
                print(f"  {ln['id']} last {g['last_s']:.0f} s weighted {g['weighted']:.2f} "
                      f"damper {g['damper']:.2f} act_p {ln['act_p']:.2f} floor "
                      f"{ln['floor']:.2f} -> {'HELD ' + str(g['why']) if g['held'] else 'spoken'}"
                      f"{' +check' if g['check'] else ''}")
        greet = next((ln, g) for ln, g in got if ln["id"] == GREETING_ID)
        print(f"greeting {GREETING_ID} (12-06 16:35:49Z, arrival opening): "
              f"{'HELD' if greet[1]['held'] else 'still spoken'}, damper "
              f"{greet[1]['damper']:.2f}, ground {greet[1]['ground']!r}")


if __name__ == "__main__":
    main(sys.argv)
