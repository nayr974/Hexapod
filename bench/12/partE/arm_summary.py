#!/usr/bin/env python3
"""bench/11/partF/arm_summary.py -- one Part F arm: the task 10 table, plus slice 2's.

Task 11 Part F asks for "the same table as task 10's addendum continuous arm,
plus uncached tokens per turn and recall latency per turn". This is task 10's
`bench/10/runs/addendum/arm_summary.py` with three additions, and nothing of
its arithmetic changed:

  * **tokens** -- `prompt`, `cached` and `uncached = prompt - cached` off the
    terminal `runs` row, with a per-turn verdict against the tail budget;
  * **recall** -- `hits`, `embed_ms`, `query_ms`, `total_ms` and `reason` from
    the `ledger` row `source='gateway'`, `event='recall'` (task 11 Part F's
    integration section), plus the `runs.gate` trace and the `gate` ledger
    row's modes, so "all three gates were in shadow and the turn was admitted"
    is read off the data and not asserted;
  * **the hold** -- `requests`, `first_clause_chars`, `hold_s`,
    `hold_release` and `continuation_prompt_tokens` from the `decode_pacing`
    row when the arm ran `first_clause_hold`. Absent on a continuous arm.

The budget. `brain/context/blocks.py:TAIL_BUDGET_TOKENS` is **500 tokens for
the whole volatile tail, recall included** (the recall block carries its own
160-token ceiling inside it; `docs/results/11-brain-slice-2.md`, D.1). The
brief's "the 500-token tail + the recall block" is therefore the looser of the
two bounds, and both are printed: `--budget` (default 500) is the tail, and
the recall block's own approximate token count (`chars/4.7` words is not
available here, so `ledger.recall.chars` is reported beside it) is added for
the looser one. Uncached tokens are the *whole* uncached prompt, which is the
tail plus the chat template's own framing, so it is an upper bound on the tail.

p50/p90 are nearest rank (the brief asks for p90; task 10 reported p95, and
both are printed).

    python3 bench/11/partF/arm_summary.py <arm-dir> [--label ...] [--budget 500]

TASK 12 PART E'S ONE ADDITION, and it is the only line of arithmetic that is
different from the file it was copied from: `--only 1,3,5,7,9` restricts the
table and every percentile to those *positions in `run_ids.txt`*, keeping their
original numbering. Part E's ten turns are five carried inputs that invite no
tool interleaved with five that invite one, and the brief asks for p50/p90 over
each five separately. Splitting here rather than in a second script means the
two sets are computed by exactly the same code as the whole-arm table.

    python3 bench/12/partE/arm_summary.py <arm-dir> --only 1,3,5,7,9
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3
import subprocess
import sys

ARM_TABLE = pathlib.Path(__file__).resolve().parents[2] / "10" / "runs" / "arm_table.py"


def pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    r = max(1, round(q * len(s) + 0.5))
    return s[min(r, len(s)) - 1]


def fmt(v, nd=3):
    return "-" if v is None else f"{v:.{nd}f}"


def i(v):
    return "-" if v is None else str(int(v))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("arm_dir")
    ap.add_argument("--label", default="")
    ap.add_argument("--budget", type=int, default=500)
    ap.add_argument("--only", default="",
                    help="comma-separated 1-based positions in run_ids.txt to keep; "
                         "the numbering of the kept rows does not change")
    a = ap.parse_args()
    d = pathlib.Path(a.arm_dir)

    # --- the joined table out of measure.md (task 10's parser, unchanged) ---
    text = (d / "measure.md").read_text()
    joined: dict[str, dict] = {}
    block = text.split("### Joined", 1)
    if len(block) == 2:
        for line in block[1].splitlines():
            if not line.startswith("| r"):
                continue
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            def num(x):
                try:
                    return float(x)
                except ValueError:
                    return None
            joined[c[0]] = {
                "eos_to_tts_req": num(c[1]), "eos_to_audio": num(c[2]),
                "audio": num(c[3]), "pi_wall": num(c[4]),
                "underruns": num(c[5]), "behind_ms": num(c[6]),
            }

    out = subprocess.run(
        [sys.executable, str(ARM_TABLE), str(d / "store-snapshot.sqlite"),
         str(d / "run_ids.txt"), "--json"],
        capture_output=True, text=True, check=True).stdout
    arm = {r["run_id"]: r for r in json.loads(out)}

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

    # --- slice 2: the gate trace, the recall row, the hold fields ----------
    db = sqlite3.connect(f"file:{d / 'store-snapshot.sqlite'}?mode=ro", uri=True)
    recall: dict[str, dict] = {}
    gate_rows: dict[str, dict] = {}
    gate_by_ts: list[tuple[str, dict]] = []
    pacing: dict[str, dict] = {}
    for (lts, blob) in db.execute(
            "select ts, json from ledger where source='gateway' order by id"):
        try:
            rec = json.loads(blob)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(rec, str):  # some writers store the object already-serialised
            try:
                rec = json.loads(rec)
            except Exception:  # noqa: BLE001
                continue
        if not isinstance(rec, dict):
            continue
        rid = rec.get("run_id")
        if rec.get("event") == "recall" and rid:
            recall[rid] = rec
        elif rec.get("event") == "decode_pacing" and rid:
            pacing[rid] = rec
        elif rec.get("kind") == "gate":
            # The gate ledger row is written by `submit`, BEFORE the run
            # exists, so it carries no run id (`gates.py`, the `kind: gate`
            # row). It is joined to a run on time instead: the row is the last
            # gate row at or before the run's PENDING `runs` row.
            if rid:
                gate_rows[rid] = rec
            gate_by_ts.append((lts, rec))
    # join each run to its gate row on the PENDING row's timestamp
    for run, pts in db.execute(
            "select run_id, min(ts) from runs group by run_id"):
        if run in gate_rows or not pts:
            continue
        candidates = [r for (t, r) in gate_by_ts if t <= pts]
        if candidates:
            gate_rows[run] = candidates[-1]

    gate_trace: dict[str, str] = {}
    for run, in db.execute("select distinct run_id from runs"):
        r = db.execute(
            "select gate from runs where run_id=? and gate is not null order by id desc limit 1",
            (run,)).fetchone()
        if r:
            gate_trace[run] = r[0]

    run_ids = [r.strip() for r in (d / "run_ids.txt").read_text().splitlines() if r.strip()]
    numbered = list(enumerate(run_ids, 1))
    if a.only.strip():
        keep = {int(x) for x in a.only.replace(" ", "").split(",") if x}
        numbered = [(n, r) for (n, r) in numbered if n in keep]

    print(f"# {a.label or d.name}: per turn, and the percentiles")
    if a.only.strip():
        print()
        print(f"**Subset**: positions {sorted(n for n, _ in numbered)} of "
              f"`run_ids.txt` ({len(numbered)} of {len(run_ids)} turns). The "
              f"numbering is the whole arm's.")
    print()
    print("`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).")
    print()
    head = ("| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | "
            "first clause>first audio | total (eos>audio.end) | underruns | behind % | "
            "tok/s | prompt tok | cached tok | uncached tok |")
    print(head)
    print("|" + "---|" * (head.count("|") - 1))

    rows = []
    for n, run in numbered:
        j = joined.get(run, {})
        t = arm.get(run, {})
        clean = anchors.get(run) == "speech_end"
        total = None
        if j.get("eos_to_audio") is not None and j.get("audio") is not None:
            total = j["eos_to_audio"] + j["audio"]
        behind_pct = None
        if j.get("behind_ms") is not None and j.get("pi_wall"):
            behind_pct = 100.0 * j["behind_ms"] / (j["pi_wall"] * 1000.0)
        prompt, cached = t.get("prompt_tokens"), t.get("cached_tokens")
        uncached = None if prompt is None or cached is None else prompt - cached
        rc = recall.get(run) or {}
        pc = pacing.get(run) or {}
        rec = {
            "n": n, "run": run, "clean": clean,
            "eos_to_final": finals.get(run), "ttft": ttfts.get(run),
            "eos_to_tts_req": j.get("eos_to_tts_req"), "eos_to_audio": j.get("eos_to_audio"),
            "fc_to_fa": t.get("first_clause_to_first_audio_s"),
            "total": total, "underruns": j.get("underruns"), "behind_pct": behind_pct,
            "tok_s": t.get("tok_per_s_wall"), "prompt": prompt, "cached": cached,
            "uncached": uncached, "state": t.get("state"),
            "hits": rc.get("hits"), "embed_ms": rc.get("embed_ms"),
            "query_ms": rc.get("query_ms"), "recall_ms": rc.get("total_ms"),
            "recall_chars": rc.get("chars"), "recall_reason": rc.get("reason"),
            "gate": gate_trace.get(run), "gate_modes": (gate_rows.get(run) or {}).get("modes"),
            "gate_ledger": (gate_rows.get(run) or {}).get("gate"),
            "gate_admit": (gate_rows.get(run) or {}).get("admit"),
            "requests": pc.get("requests"), "fc_chars": pc.get("first_clause_chars"),
            "hold_s": pc.get("hold_s"), "hold_release": pc.get("hold_release"),
            "cont_prompt": pc.get("continuation_prompt_tokens"),
            "mode": pc.get("mode"),
        }
        rows.append(rec)
        print(f"| {n} | `{run}` | {'y' if clean else '**n**'} | {fmt(rec['eos_to_final'])} | "
              f"{fmt(rec['ttft'])} | {fmt(rec['eos_to_tts_req'])} | {fmt(rec['eos_to_audio'])} | "
              f"{fmt(rec['fc_to_fa'])} | {fmt(rec['total'],2)} | {i(rec['underruns'])} | "
              f"{fmt(rec['behind_pct'],1)} | {fmt(rec['tok_s'],2)} | {i(prompt)} | {i(cached)} | "
              f"{i(uncached)} |")

    # --- the slice 2 table -------------------------------------------------
    print()
    print("## Slice 2 per turn: the tokens against the budget, recall, and the gates")
    print()
    print(f"Budget: the volatile tail is **{a.budget} tokens**, recall inside it "
          f"(`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt "
          f"-- the tail *plus* the chat template's framing -- so it is an upper bound "
          f"on the tail and the verdict below is conservative.")
    print()
    h2 = ("| # | run | requests | prompt | cached | uncached | uncached/request | "
          "<= budget | recall hits | embed ms | query ms | recall total ms | "
          "recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |")
    print(h2)
    print("|" + "---|" * (h2.count("|") - 1))
    for r in rows:
        # A `first_clause_hold` turn's `runs.prompt_tokens` / `cached_tokens`
        # are the SUM over its requests (engine.py, "the three token counts on
        # the run are the SUM over the bursts"), so the per-turn uncached is a
        # sum too. The tail is charged once per REQUEST, so the budget is
        # checked against uncached / requests.
        reqs = r["requests"] or 1
        per_req = None if r["uncached"] is None else r["uncached"] / reqs
        ok = "-" if per_req is None else ("**y**" if per_req <= a.budget else "**n**")
        r["uncached_per_request"] = per_req
        modes = r["gate_modes"]
        modes_s = "-" if not modes else ",".join(f"{k}={v}" for k, v in sorted(modes.items()))
        print(f"| {r['n']} | `{r['run']}` | "
              f"{i(r['requests']) if r['requests'] else 1} | "
              f"{i(r['prompt'])} | {i(r['cached'])} | "
              f"{i(r['uncached'])} | {fmt(per_req,1)} | {ok} | {i(r['hits'])} | "
              f"{fmt(r['embed_ms'],3)} | "
              f"{fmt(r['query_ms'],3)} | {fmt(r['recall_ms'],3)} | {i(r['recall_chars'])} | "
              f"{r['recall_reason'] if r['recall_reason'] not in (None,'') else '(hit)'} | "
              f"`{r['gate'] or '-'}` | `{r['gate_ledger'] or '-'}` | {modes_s} | "
              f"{r['gate_admit']} |")

    if any(r["requests"] is not None for r in rows):
        print()
        print("## The first-clause hold, per turn")
        print()
        h3 = ("| # | run | mode | requests | first clause chars | first clause>first audio | "
              "hold s | hold release | continuation prompt tok |")
        print(h3)
        print("|" + "---|" * (h3.count("|") - 1))
        for r in rows:
            print(f"| {r['n']} | `{r['run']}` | {r['mode'] or '-'} | {i(r['requests'])} | "
                  f"{i(r['fc_chars'])} | {fmt(r['fc_to_fa'])} | {fmt(r['hold_s'])} | "
                  f"{r['hold_release'] or '-'} | {i(r['cont_prompt'])} |")

    def col(key, clean_only=True):
        return [r[key] for r in rows if r[key] is not None and (r["clean"] or not clean_only)]

    print()
    print("## p50 / p90 / p95, nearest rank")
    print()
    print("| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |")
    print("|---|---|---|---|---|---|---|---|---|")
    spans = [
        ("eos -> final", "eos_to_final", 3),
        ("send -> first delta (TTFT)", "ttft", 3),
        ("eos -> first TTS request", "eos_to_tts_req", 3),
        ("eos -> first audio sent", "eos_to_audio", 3),
        ("first clause -> first audio", "fc_to_fa", 3),
        ("total (eos -> audio.end)", "total", 2),
        ("`behind` as % of the Pi's reply wall", "behind_pct", 1),
        ("Tier A tok/s while TTS runs", "tok_s", 2),
        ("prompt tokens per turn", "prompt", 0),
        ("cached tokens per turn", "cached", 0),
        ("**uncached tokens per turn** (sum over requests)", "uncached", 0),
        ("**uncached tokens per request**", "uncached_per_request", 1),
        ("recall hits", "hits", 0),
        ("recall embed ms", "embed_ms", 3),
        ("recall query ms", "query_ms", 3),
        ("**recall total ms**", "recall_ms", 3),
    ]
    if any(r["requests"] is not None for r in rows):
        spans += [("requests per turn", "requests", 0),
                  ("first clause chars", "fc_chars", 0),
                  ("hold s", "hold_s", 3),
                  ("continuation prompt tokens", "cont_prompt", 0)]
    for label, key, nd in spans:
        c, allv = col(key), col(key, clean_only=False)
        print(f"| {label} | {len(c)} | {fmt(pct(c,0.50),nd)} | {fmt(pct(c,0.90),nd)} | "
              f"{fmt(pct(c,0.95),nd)} | {fmt(min(c) if c else None,nd)} | "
              f"{fmt(max(c) if c else None,nd)} | {len(allv)} | {fmt(pct(allv,0.50),nd)} |")

    und_clean = [r["underruns"] for r in rows if r["clean"] and r["underruns"] is not None]
    und_all = [r["underruns"] for r in rows if r["underruns"] is not None]
    print()
    print(f"- **underruns**: {int(sum(und_clean))} over the {len(und_clean)} clean turns; "
          f"{int(sum(und_all))} over all {len(und_all)} joined turns "
          f"(per turn: {[int(x) for x in und_all]})")
    finished = [r for r in rows if r["state"] in ("FINAL", "SILENT")]
    print(f"- **turns that finished**: {len(finished)} of {len(rows)} "
          f"(states: {[r['state'] for r in rows]})")
    unc = [r["uncached_per_request"] for r in rows if r.get("uncached_per_request") is not None]
    if unc:
        over = [r["n"] for r in rows
                if r.get("uncached_per_request") is not None
                and r["uncached_per_request"] > a.budget]
        print(f"- **uncached tokens per request**: min {min(unc):.1f}, max {max(unc):.1f}, "
              f"budget {a.budget}; requests over budget: {over or 'none'}")
        tot = [r["uncached"] for r in rows if r["uncached"] is not None]
        print(f"- **uncached tokens per turn (all requests)**: min {min(tot)}, max {max(tot)}")
    cached_vals = {r["cached"] for r in rows if r["cached"] is not None}
    print(f"- **cached tokens**: {sorted(cached_vals)} "
          f"(the stable prefix is 15,680 = 10 x 1,568)")
    rms = [r["recall_ms"] for r in rows if r["recall_ms"] is not None]
    if rms:
        print(f"- **recall**: {len(rms)} rows, max total {max(rms):.3f} ms, "
              f"deadline 400 ms; over deadline: "
              f"{[r['n'] for r in rows if r['recall_ms'] and r['recall_ms'] > 400] or 'none'}")
    traces = {r["gate_ledger"] for r in rows if r["gate_ledger"]}
    print(f"- **gate traces seen (ledger)**: {sorted(traces)}")
    print(f"- **runs.gate values**: {sorted({r['gate'] for r in rows if r['gate']})}")
    admits = {r["gate_admit"] for r in rows if r["gate_admit"] is not None}
    print(f"- **gate admit values**: {sorted(admits, key=str)} "
          f"(shadow admits whatever it rules)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
