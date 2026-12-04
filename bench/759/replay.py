#!/usr/bin/env python3
"""BRIEF 759: the before/after uncached tokens per call, re-tokenised OFFLINE.

Run on gx10-2 with the Tier A tokenizer from the local HF cache
(HF_HUB_OFFLINE=1, `local-inference-lab/Qwen3.8-Flash-Next-NVFP4`'s
tokenizer.json); no engine is called. The rows were read read-only from
gx10-1's store (`file:...hexapod.db?mode=ro`) by `fetch_mull_rows.py`,
`fetch_pass_rows.py 8233190` and `fetch_taste_rows.py 7917555` beside this
file (window.json: the 20 h of `reachy-iv` turn_request and
model_gateway rows from ledger id 8233190; il.json: the passes' trigger and
research flag; taste.json: the last 50 verdict_shadow lines and 200 verdict
calls). Those inputs carry turn text and are not committed; this writes
numbers only.

    HF_HUB_OFFLINE=1 PYTHONPATH=brain/src:mind/src:body/src:perception/src \
      python bench/759/replay.py <window.json> <il.json> <taste.json> > bench/759/replay.json

THE CACHE MODEL is the one the rows show: Tier A caches whole 1,600-token
blocks (every one of 2,338 `cached_tokens` over the three days is a multiple
of 1,600), so a request's cached part is the longest common prefix with an
earlier request, rounded down to a block.
"""
from __future__ import annotations

import collections
import glob
import json
import math
import os
import statistics as st
import sys

from tokenizers import Tokenizer

BLOCK = 1600
#: Template tokens around one message (`<|im_start|>role\n` ... `<|im_end|>\n`).
MSG_OVERHEAD = 5


def tok():
    snap = glob.glob(os.path.expanduser(
        "~/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4"
        "/snapshots/*/tokenizer.json"))[0]
    t = Tokenizer.from_file(snap)
    return lambda s: len(t.encode(s, add_special_tokens=False).ids)


def mull(window, il, n_tok):
    from brain.mind_loop import inner_life as ilm
    from brain.turn import engine as eng

    rq = collections.defaultdict(list)
    for r in window["req"]:
        rq[r["run"]].append(r)
    gw = collections.defaultdict(list)
    for g in window["gw"]:
        gw[g["run"]].append(g)
    research = {x["run"]: x["research"] for x in il["il"]
                if x["e"] == "mind.inner_life" and x["run"]}
    runs = []
    for run, rs in rq.items():
        rs.sort(key=lambda r: r["id"])
        gs = sorted(gw.get(run, []), key=lambda g: g["id"])
        if len(rs) != len(gs) or any(g["err"] or g["p"] is None or g["c"] is None for g in gs):
            continue
        runs.append((rs[0]["id"], run, rs, gs))
    runs.sort()
    runs = runs[-50:]
    close_line = {len(eng.PASS_CLOSE_NOW): n_tok(eng.PASS_CLOSE_NOW),
                  len(eng.PASS_NO_LOOKUP): n_tok(eng.PASS_NO_LOOKUP)}
    #: the chars a token in a pass's own words (the frame and its observations)
    frame = ilm.frame()
    ratio = len(frame) / n_tok(frame)
    standing = {flag: n_tok(ilm.frame(10, research=True) if flag else frame)
                + n_tok(ilm.room_line(None, frame)) + n_tok(ilm.FRAME_CLOSE)
                for flag in (True, False)}
    calls = []
    prev_first_sys = None
    for _id, run, rs, gs in runs:
        for k, (r, g) in enumerate(zip(rs, gs, strict=True)):
            before = g["p"] - g["c"]
            after_a = before
            kind = "start" if k == 0 else "step"
            if k > 0 and r.get("tools_sha") is None and rs[k - 1].get("tools_sha"):
                kind = "tools_free"
                prev = gs[k - 1]["p"]
                new = r["msgs"][len(rs[k - 1]["msgs"]):]
                delta = sum(close_line.get(m["chars"], math.ceil(m["chars"] / ratio))
                            + MSG_OVERHEAD for m in new)
                after_a = prev % BLOCK + delta
            after_reorder = before
            same_sys = False
            if k == 0:
                same_sys = prev_first_sys == r["msgs"][0]["sha"]
                prev_first_sys = r["msgs"][0]["sha"]
                if same_sys:
                    user_tok = math.ceil(r["msgs"][1]["chars"] / ratio)
                    sys_end = g["p"] - user_tok
                    s = standing[bool(research.get(run))]
                    gained = max(0, (sys_end + s) // BLOCK * BLOCK - g["c"])
                    after_reorder = before - gained
            calls.append({"run": run, "k": k, "kind": kind, "p": g["p"], "c": g["c"],
                          "same_sys": same_sys,
                          "before": before, "after_a": after_a,
                          "after_reorder": after_reorder})
    def per(sel, key):
        xs = [c[key] for c in calls if sel(c)]
        return {"n": len(xs), "sum": sum(xs), "mean": round(st.mean(xs)) if xs else None,
                "median": st.median(xs) if xs else None}
    out = {"passes": len(runs), "calls": len(calls),
           "standing_tokens": standing, "chars_per_token": round(ratio, 2)}
    for key in ("before", "after_a", "after_reorder"):
        out[key] = {"all": per(lambda c: True, key),
                    "start": per(lambda c: c["kind"] == "start", key),
                    "tools_free": per(lambda c: c["kind"] == "tools_free", key)}
    out["pass_starts_with_the_system_unchanged"] = sum(
        1 for c in calls if c["kind"] == "start" and c["same_sys"])
    out["pass_starts_the_reorder_moves"] = sum(
        1 for c in calls if c["kind"] == "start" and c["after_reorder"] != c["before"])
    return out


def taste(data, n_tok):
    from brain.mind_loop import taste_verdict as tv

    lines = [s["text"] for s in data["shadows"] if s.get("text")][:50]
    ps = [g["p"] for g in data["gw"] if g["p"] and not g["err"]]
    measured = st.median(ps)
    head = 2 * MSG_OVERHEAD + 3
    bare = [head + n_tok(tv.SYSTEM) + n_tok(tv.build_state(t, [])) for t in lines]
    #: the spelling hint's own tokens: the measured call less the call without it
    hint = max(0, round(measured - st.median(bare)))
    before = [b + hint for b in bare]
    out = {"lines": len(lines), "measured_prompt_median": measured,
           "hint_tokens": hint, "cached_measured_max": max(g["c"] or 0 for g in data["gw"]),
           "before_per_line": round(st.mean(before))}
    return out


def main() -> None:
    n_tok = tok()
    window, il, taste_rows = (json.load(open(p)) for p in sys.argv[1:4])
    print(json.dumps({"mull": mull(window, il, n_tok), "taste": taste(taste_rows, n_tok)},
                     indent=1))


if __name__ == "__main__":
    main()
