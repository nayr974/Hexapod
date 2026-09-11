#!/usr/bin/env python3
"""task 26 Part E (2026-09-10): Ryan's own spoken turns, brain on the DeepSeek pair.

A COPY of bench/15/partD/20-ryan_turns.py with only its window, journal path and
the Part E pull-window source changed. Task 15's file is untouched: it has its
constants hardcoded and this task needs different ones, and editing another
task's script in place is the mistake this session already made once today with
run_turns.sh.

Read-only. The store is opened `mode=ro`; the Pi journal is the masked file
`bench/15/partD/21-d3-pi-journal-masked.txt`, captured by
`bench/10/pi_summary.py --ssh` (masking at capture); Part E's pull windows are
read from `bench/26/gx10-1/partE/pulls/*.summary.json (task 26 has no camera pulls; column is empty by design)`, which this session does not write.

These turns are NOT harness-fed.  `bench/10/mic_feed.py` dials
`/v1/realtime?session=reachy&drive=<0|1>` itself, so its turn_marks rows carry
their own short-lived `socket_id` per turn and a `run_id` on the *mic* row (it
is the socket that submits).  Ryan's turns come up the robot's own persistent
`CortexSttClient` socket: every mic row in this window carries
`socket_id = 3d58db93`, `drive=false`, `driven=false` and `run_id = null`, and
the spoken row is a separate `driven=true` row on a per-reply socket.  The mic
row is therefore paired to its reply by time (the `turns` row's own ts), not by
run id.
"""
from __future__ import annotations
import json, pathlib, re, sqlite3, sys
from datetime import datetime, timezone

REPO = pathlib.Path(__file__).resolve().parents[4]   # bench/26/gx10-1/partE/ is one deeper than bench/15/partD/
STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
JOURNAL = REPO / "bench/28/gx10-1/partE-ryan/21-pi-journal-masked.txt"
SINCE = "2026-09-11T04:34:30"     # after E.3; Ryan's own turns on Qwen, MTP off, aligned
UNTIL = "2026-09-11T04:43:00"     # his last turn 04:41:19

sys.path.insert(0, str(REPO / "bench/10"))
import pi_summary  # noqa: E402  (parse_journal + its percentile rule)


def iso(t: str | None) -> datetime | None:
    if not t:
        return None
    return datetime.fromisoformat(t.replace("Z", "+00:00"))


def pctl(values, q):
    """nearest rank, the rule bench/09, turn_chain.py and pi_summary.py use"""
    xs = sorted(v for v in values if v is not None)
    if not xs:
        return None
    rank = max(1, min(len(xs), int(round(q * len(xs) + 0.5))))
    return xs[rank - 1]


con = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)

# --- the user turns Ryan spoke -------------------------------------------
user_turns = list(con.execute(
    "select ts, run_id, text from turns where session_id='reachy' and role='user' "
    "and ts>=? and ts<? order by id", (SINCE, UNTIL)))

# --- turn_marks, mic rows and driven rows --------------------------------
marks = [(ts, json.loads(j)) for ts, j in con.execute(
    "select ts, json from ledger where source='gateway' "
    "and json_extract(json,'$.event')='turn_marks' "
    "and json_extract(json,'$.session_id')='reachy' and ts>=? order by id", (SINCE,))]
mic = [(ts, d) for ts, d in marks if d.get("reason") == "final" and not d.get("driven")]
driven = {d["run_id"]: d for ts, d in marks if d.get("driven") and d.get("run_id")}

# --- runs -----------------------------------------------------------------
runs = {}
for run_id, state, ttft, total, pt, ct, comp, gate in con.execute(
        "select run_id, state, ttft_ms, total_ms, prompt_tokens, cached_tokens, "
        "completion_tokens, gate from runs where session_id='reachy' and ts>=? "
        "order by id", (SINCE,)):
    r = runs.setdefault(run_id, {})
    r["state"] = state                      # last state wins (PENDING->…->FINAL)
    for k, v in (("ttft", ttft), ("total", total), ("prompt", pt),
                 ("cached", ct), ("completion", comp), ("gate", gate)):
        if v is not None:
            r[k] = v
con.close()

# --- the Pi's ws-speak summary rows ---------------------------------------
pi = {r["run_id"]: r for r in pi_summary.parse_journal(
    JOURNAL.read_text(encoding="utf-8", errors="replace"))}

# --- Part E's pull windows (read-only, another agent's files) -------------
windows = []
for f in sorted((REPO / "bench/28/gx10-1/partE-ryan/pulls").glob("*.summary.json")):
    d = json.loads(f.read_text())
    windows.append((d["label"], iso(d["started_utc"]), iso(d["ended_utc"]),
                    d.get("url", ""), d.get("requested_fps")))


def overlap(a0, a1):
    hit = []
    for label, w0, w1, url, fps in windows:
        if a0 is None or a1 is None:
            continue
        if a0 < w1 and a1 > w0:
            hit.append(label if "192.168.88" in url else label + " (Wi-Fi)")
    return hit


rows = []
for ts, run_id, text in user_turns:
    t = iso(ts)
    # the mic row for this turn: the `final` row nearest the turn's own ts
    best = min(mic, key=lambda m: abs((iso(m[0]) - t).total_seconds()), default=None)
    pair_ms = None if best is None else (iso(best[0]) - t).total_seconds() * 1000.0
    if best is None or abs(pair_ms) > 500.0:
        best, pair_ms = None, None
    m = best[1] if best else None
    d = driven.get(run_id)
    r = runs.get(run_id, {})
    p = pi.get(run_id)

    eos = iso(m["anchor_ts"]) if m else None
    attach = iso(d["anchor_ts"]) if d else None
    off = (attach - eos).total_seconds() * 1000.0 if (eos and attach) else None
    ch = (d or {}).get("chain", {})
    mm = (d or {}).get("marks_ms", {})

    def plus(v):
        return None if (off is None or v is None) else off + v

    eos_audio = plus(ch.get("eos_to_first_audio_ms"))
    eos_clause = plus(ch.get("eos_to_first_clause_ms"))
    total = plus(mm.get("last_audio"))
    a0 = eos or t
    a1 = (a0 if total is None else
          datetime.fromtimestamp(a0.timestamp() + total / 1000.0, timezone.utc))
    rows.append(dict(
        ts=ts, run=run_id, text=(text or "").strip(), state=r.get("state"),
        anchor=(m or {}).get("anchor"), pair_ms=pair_ms,
        eos=eos, eos_final=(m or {}).get("chain", {}).get("eos_to_final_ms"),
        ttft=r.get("ttft"), eos_clause=eos_clause, eos_audio=eos_audio,
        clause_audio=ch.get("first_clause_to_first_audio_ms"),
        total=total, run_total=r.get("total"),
        underruns=(p or {}).get("underrun_chunks"),
        behind=(p or {}).get("behind_ms"), chunks=(p or {}).get("chunks"),
        slow=(p or {}).get("slow"), wall=(p or {}).get("wall_s"),
        behind_pct=(None if not p or not p["wall_s"] else
                    100.0 * (p["behind_ms"] or 0) / (p["wall_s"] * 1000.0)),
        prompt=r.get("prompt"), cached=r.get("cached"), gate=r.get("gate"),
        pulls=overlap(a0, a1),
    ))

f2 = lambda v, n=3: "-" if v is None else f"{v/1000.0:.{n}f}"
tot = lambda v: "-" if v is None else f"{v/1000.0:.2f}"
print(f"# task 28 Part E: Ryan's spoken turns on Qwen3.8-Flash-Next, MTP off, prefix aligned")
print(f"# generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
print(f"# window {SINCE}Z .. {UNTIL}Z, session reachy, store {STORE} (mode=ro)")
print(f"# Pi journal: {JOURNAL.relative_to(REPO)} (masked at capture)")
print(f"# Part E pull windows read from bench/26/gx10-1/partE/pulls/*.summary.json (task 26 has no camera pulls; column is empty by design):")
for label, w0, w1, url, fps in windows:
    print(f"#   {label:<12} {w0:%H:%M:%S} .. {w1:%H:%M:%S}Z  {fps} fps  {url}")
print()
print("| # | turn (UTC) | run | state | anchor | STT text | eos>final s | TTFT s | "
      "eos>1st clause s | **eos>1st audio s** | 1st clause>audio s | total s | "
      "underruns | behind % | chunks | prompt / cached | Part E pull |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for i, r in enumerate(rows, 1):
    txt = r["text"].replace("|", "/")
    txt = txt if len(txt) <= 52 else txt[:49] + "..."
    und = "-" if r["underruns"] is None else str(r["underruns"])
    beh = "-" if r["behind_pct"] is None else "%.1f" % r["behind_pct"]
    chk = "-" if r["chunks"] is None else str(r["chunks"])
    tok = "-" if r["prompt"] is None else "{:,} / {:,}".format(r["prompt"], r["cached"] or 0)
    pul = ", ".join(r["pulls"]) or "none"
    print("| %d | %s | `%s` | %s | %s | \"%s\" | %s | %s | %s | **%s** | %s | %s | %s | %s | %s | %s | %s |" % (
        i, r["ts"][11:23], r["run"], r["state"], r["anchor"] or "-", txt,
        f2(r["eos_final"]), f2(r["ttft"]), f2(r["eos_clause"]),
        f2(r["eos_audio"]), f2(r["clause_audio"]), tot(r["total"]),
        und, beh, chk, tok, pul))

bad = [r for r in rows if r["pair_ms"] is None or abs(r["pair_ms"]) > 200.0]
print()
print("mic-row pairing: max |turn ts - mic turn_marks ts| = %.0f ms over %d turns; "
      "%d turn(s) outside 200 ms" % (
          max(abs(r["pair_ms"]) for r in rows if r["pair_ms"] is not None),
          len(rows), len(bad)))
print()
print("| span | n | p50 | p90 | min | max |")
print("|---|---|---|---|---|---|")
for name, key in (("eos -> final s", "eos_final"), ("send -> first delta (TTFT) s", "ttft"),
                  ("eos -> first clause s", "eos_clause"),
                  ("**eos -> first audio s**", "eos_audio"),
                  ("first clause -> first audio s", "clause_audio"),
                  ("total (eos -> audio.end) s", "total")):
    vs = [r[key] for r in rows if r[key] is not None]
    print("| %s | %d | %s | %s | %s | %s |" % (name, len(vs), f2(pctl(vs,0.50)),
          f2(pctl(vs,0.90)), f2(min(vs) if vs else None), f2(max(vs) if vs else None)))
for name, key, fmt in (("prompt tokens", "prompt", "{:,.0f}"), ("cached tokens", "cached", "{:,.0f}"),
                       ("underruns per turn", "underruns", "{:.0f}"),
                       ("behind, % of the reply's own wall", "behind_pct", "{:.1f}")):
    vs = [r[key] for r in rows if r[key] is not None]
    g = lambda v: "-" if v is None else fmt.format(v)
    print("| %s | %d | %s | %s | %s | %s |" % (name, len(vs), g(pctl(vs,0.50)),
          g(pctl(vs,0.90)), g(min(vs) if vs else None), g(max(vs) if vs else None)))

un = sum(r["underruns"] or 0 for r in rows)
ch = sum(r["chunks"] or 0 for r in rows)
print()
print("- turns: **%d**; reached FINAL: **%d**; ABORTED: %d" % (
      len(rows), sum(1 for r in rows if r["state"] == "FINAL"),
      sum(1 for r in rows if r["state"] == "ABORTED")))
print("- underruns / chunks over the joined turns: **%d / %d** = **%.2f per 100 chunks**"
      % (un, ch, (100.0*un/ch if ch else 0)))
print("- turns whose audio overlapped a Part E pull window: **%d of %d**" % (
      sum(1 for r in rows if r["pulls"]), len(rows)))
gates = {}
for r in rows:
    gates[r["gate"]] = gates.get(r["gate"], 0) + 1
for g, n in sorted(gates.items(), key=lambda kv: -kv[1]):
    print(f"- gate `{g}`: {n}")

# ---------------------------------------------------------------- subsets
CARRIER_DOWN = iso("2026-09-07T03:00:59.966Z")   # kernel, r8127 enP7s7 link down
CARRIER_UP   = iso("2026-09-07T03:01:03.258Z")   # kernel, r8127 enP7s7 link up

SPANS = (("eos -> final s", "eos_final"), ("send -> first delta (TTFT) s", "ttft"),
         ("eos -> first clause s", "eos_clause"), ("**eos -> first audio s**", "eos_audio"),
         ("first clause -> first audio s", "clause_audio"),
         ("total (eos -> audio.end) s", "total"))


def block(title, subset):
    print()
    print("### " + title + "  (n=%d turns)" % len(subset))
    print()
    print("| span | n | p50 | p90 | min | max |")
    print("|---|---|---|---|---|---|")
    for name, key in SPANS:
        vs = [r[key] for r in subset if r[key] is not None]
        print("| %s | %d | %s | %s | %s | %s |" % (name, len(vs), f2(pctl(vs, 0.50)),
              f2(pctl(vs, 0.90)), f2(min(vs) if vs else None), f2(max(vs) if vs else None)))


block("`speech_end`-anchored turns only -- the population task 13 check 1 and "
      "task 14 Part F report", [r for r in rows if r["anchor"] == "speech_end"])
block("before the unplug (eos < %s)" % CARRIER_DOWN.strftime("%H:%M:%SZ"),
      [r for r in rows if (r["eos"] or iso(r["ts"])) < CARRIER_DOWN])
block("after the replug (eos > %s)" % CARRIER_UP.strftime("%H:%M:%SZ"),
      [r for r in rows if (r["eos"] or iso(r["ts"])) > CARRIER_UP])
block("audio overlapping a pull ON THE LINK",
      [r for r in rows if any("Wi-Fi" not in x for x in r["pulls"])])
block("no pull on the link at the time",
      [r for r in rows if not any("Wi-Fi" not in x for x in r["pulls"])])

print()
print("- no turn has an eos inside the carrier gap %s .. %s: %s" % (
    CARRIER_DOWN.strftime("%H:%M:%S.%f")[:-3], CARRIER_UP.strftime("%H:%M:%S.%f")[:-3],
    not any(CARRIER_DOWN <= (r["eos"] or iso(r["ts"])) <= CARRIER_UP for r in rows)))
