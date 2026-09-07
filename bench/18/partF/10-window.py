#!/usr/bin/env python3
"""Part F: the night of 2026-09-07 08:45Z (target date 2026-09-06) as one table.

Sources, all read-only:
  * jobs rows  nightly:<faculty>@<target date>   (last_start/last_end/last_status/
    after_guards = the outcome record / wall_cap_s)
  * ledger rows in the window, source='model_gateway' (double-encoded json),
    tags.consumer naming the faculty that made the call
  * mind.faculties.assemble() for order / deps / declared tier+priority
Writes 11-window.csv and 12-window.md.  Usage:  uv run python 10-window.py [YYYY-MM-DD]
"""
import csv
import json
import pathlib
import sqlite3
import sys
from datetime import datetime

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
HERE = pathlib.Path(__file__).resolve().parent
TARGET = sys.argv[1] if len(sys.argv) > 1 else "2026-09-06"

# which consumer tag belongs to which faculty
CONSUMER_FACULTY = {
    "becoming.comprehend": "becoming",
    "becoming.integrate": "becoming",
    "intents.reconcile": "intentions",
    "people.curate": "people",
    "rituals.author": "rituals",
    "episodic.curate": "episodic",
    "briefing.summarize": "briefing",
}
# what ran against a placeholder persona file or a stub integration, and how it said so
PLACEHOLDER = {
    "becoming": "persona placeholder (prompts/SOUL.md, IDENTITY.md carry <!-- PLACEHOLDER: ...); "
                "persona_note() rides the comprehension prompt",
    "briefing": "no ~/.config/hexapod/integrations.env, so no BRIEFING_SOURCES: 'no news today'",
    "music":    "no ROON_CORE and the now-playing reader is the shipped stub: skipped, unreachable",
    "daily_digest": "its News row is briefing's placeholder line",
}

con = sqlite3.connect(DB, uri=True)
con.row_factory = sqlite3.Row

sys.path.insert(0, str(HERE.parents[2] / "mind" / "src"))
import mind.faculties as mf  # noqa: E402

REG = {f.name: f for f in mf.assemble()}

jobs = list(con.execute(
    "select key,last_start,last_end,last_status,wall_cap_s,after_guards from jobs "
    "where key like ? order by last_start", (f"nightly:%@{TARGET}",)))
starts = [j["last_start"] for j in jobs]
lo, hi = min(starts), max(j["last_end"] for j in jobs)

# every model_gateway row in the window, decoded through its extra layer of JSON
calls = []
for r in con.execute(
        "select ts,json from ledger where source='model_gateway' and ts>=? and ts<=? order by ts",
        (lo[:19], hi[:19] + "Z9")):
    payload = json.loads(r["json"])
    if isinstance(payload, str):          # model_gateway rows are double-encoded
        payload = json.loads(payload)
    calls.append(payload)

def iso(s):        return s.replace("2026-09-07T", "").replace("Z", "")
def epoch(s):      return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()

rows = []
for j in jobs:
    name = j["key"].split(":", 1)[1].split("@")[0]
    rec = json.loads(j["after_guards"])
    out = rec.get("outcome") or {}
    f = REG.get(name)
    mine = [c for c in calls if CONSUMER_FACULTY.get((c.get("tags") or {}).get("consumer")) == name]
    pt = sum(c.get("prompt_tokens") or 0 for c in mine)
    ct = sum(c.get("completion_tokens") or 0 for c in mine)
    errs = [c["error"] for c in mine if c.get("error")]
    gap = out.get("gap") or out.get("gaps") or out.get("skipped") or ""
    if isinstance(gap, dict):
        gap = "; ".join(f"{k}: {v}" for k, v in gap.items())
    rows.append({
        "order": f.order if f else "",
        "faculty": name,
        "deps": ",".join(rec.get("deps") or []) or "-",
        "start_utc": iso(j["last_start"]),
        "end_utc": iso(j["last_end"]),
        "ms": f"{rec['ms']:.1f}",
        "wall_cap_s": f"{j['wall_cap_s']:.0f}",
        "timeout_hit": "yes" if j["last_status"] == "timeout" else "no",
        "state": rec["state"],
        "last_status": j["last_status"],
        "exit_code": rec.get("exit_code"),
        "tier": rec["tier"],
        "priority": rec["priority"],
        "model_calls": len(mine),
        "call_tier_priority": ";".join(f"{c['tier']}/{c['priority']}" for c in mine) or "-",
        "prompt_tokens": pt if mine else "",
        "completion_tokens": ct if mine else "",
        "call_ms": ";".join(f"{c['total_ms']:.0f}" for c in mine) or "",
        "call_error": ";".join(errs) or "",
        "ok": out.get("ok", ""),
        "outcome": json.dumps(out, ensure_ascii=False),
        "gap_or_skip": gap,
        "placeholder_or_stub": PLACEHOLDER.get(name, ""),
        "target_date_on_stamp": rec.get("target_date"),
    })
rows.sort(key=lambda r: (r["start_utc"], r["order"]))

with (HERE / f"11-window-{TARGET}.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)

# concurrency: how many faculties were alive at each start instant
ivals = [(epoch(j["last_start"]), epoch(j["last_end"])) for j in jobs]
peak = max(sum(1 for a, b in ivals if a <= t <= b) for t, _ in ivals)
overlaps = []
for j in jobs:
    a, b = epoch(j["last_start"]), epoch(j["last_end"])
    n = j["key"].split(":", 1)[1].split("@")[0]
    with_ = [k["key"].split(":", 1)[1].split("@")[0] for k in jobs
             if k is not j and epoch(k["last_start"]) < b and epoch(k["last_end"]) > a]
    if with_:
        overlaps.append(f"{n}: {', '.join(with_)}")

md = [f"# The window of {TARGET}, fired {lo} .. {hi}", ""]
md.append("| order | faculty | deps | start Z | end Z | ms | cap s | t/o | tier/pri | "
          "calls | call tier/pri | prompt tok | completion tok | outcome | gap | stub |")
md.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for r in rows:
    md.append("| {order} | `{faculty}` | {deps} | {start_utc} | {end_utc} | {ms} | {wall_cap_s} | "
              "{timeout_hit} | {tier}/{priority} | {model_calls} | {call_tier_priority} | "
              "{prompt_tokens} | {completion_tokens} | {out} | {gap} | {ph} |".format(
                  out=r["outcome"].replace("|", "\\|")[:200], gap=str(r["gap_or_skip"])[:120],
                  ph=r["placeholder_or_stub"][:100], **r))
nightly_calls = [c for c in calls if (c.get("tags") or {}).get("component") == "nightly"]
other_calls = [c for c in calls if c not in nightly_calls]
md += ["",
       f"totals: {len(rows)} faculties, all `{ {r['last_status'] for r in rows} }`, "
       f"wall {(epoch(hi)-epoch(lo)):.2f} s",
       f"model calls by the window (component=nightly): {len(nightly_calls)}  "
       f"(tier a: {sum(1 for c in nightly_calls if c['tier']=='a')}, "
       f"tier b: {sum(1 for c in nightly_calls if c['tier']=='b')})",
       f"prompt tokens {sum(c.get('prompt_tokens') or 0 for c in nightly_calls)}, "
       f"completion tokens {sum(c.get('completion_tokens') or 0 for c in nightly_calls)}",
       f"other model calls in the same span (the awake loop, not the window): "
       f"{len(other_calls)}" + (" - " + ", ".join(
           f"{(c.get('tags') or {}).get('consumer')} {c['tier']}/{c['priority']}"
           f" {c.get('prompt_tokens')}/{c.get('completion_tokens')} tok"
           for c in other_calls) if other_calls else ""),
       f"peak concurrency {peak} (pool 2)", "", "overlaps:"] + ["  " + o for o in overlaps]
md += ["", "every stamp's target_date: "
       + ", ".join(sorted({r["target_date_on_stamp"] for r in rows}))]
md += ["", "model_gateway rows in the window:"]
for c in calls:
    md.append(f"  {c['ts']}  {c['method']} tier {c['tier']} pri {c['priority']} "
              f"consumer={c['tags'].get('consumer')} component={c['tags'].get('component')} "
              f"deadline {c['deadline_s']}s total {c['total_ms']:.0f} ms ttft {c['ttft_ms']} "
              f"prompt {c['prompt_tokens']} cached {c['cached_tokens']} "
              f"completion {c['completion_tokens']} "
              f"finish {c['finish_reason']} error {c['error']} {c['error_message'] or ''}")
(HERE / f"12-window-{TARGET}.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
