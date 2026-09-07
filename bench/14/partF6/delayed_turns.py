#!/usr/bin/env python3
"""F.3.7's table again, for Part F.6's ten turns, plus what the aborts did.

    uv run python bench/14/partF6/delayed_turns.py --since <iso> --until <iso> \
        [--before <health.json> --after <health.json>]

F.3.7's method, verbatim, so the two are comparable: for each
`consumer='turn'` `model_gateway` ledger row, its span is `[ts − total_ms, ts]`
and its first token lands at `start + ttft_ms`; the question is whether an
`appraiser` or `history_summary` call (Tier A, priority 1) was in flight
anywhere in between. The one thing added is the abort: an ambient call that was
aborted for a voice turn carries `error = "AmbientAborted"`, so the same rows
say how many were aborted, by which consumer, and how long each had been
running when it was.

The store is opened `mode=ro` through a URI: this never writes, never migrates
and never takes the write lock off the running brain.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sqlite3

STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
AMBIENT = ("appraiser", "history_summary")


def con_ro() -> sqlite3.Connection:
    return sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)


def jload(raw):
    """The `ledger.json` column, which on this store is double-encoded: a JSON
    string whose content is itself a JSON object. Decode until it is one."""
    for _ in range(3):
        if isinstance(raw, dict):
            return raw
        try:
            raw = json.loads(raw)
        except Exception:
            return {}
    return raw if isinstance(raw, dict) else {}


def pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    xs = sorted(values)
    k = max(0, min(len(xs) - 1, int(round((p / 100.0) * (len(xs) - 1)))))
    return xs[k]


def fmt(x, nd=0):
    return "-" if x is None else f"{x:.{nd}f}"


def parse(ts: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", required=True)
    ap.add_argument("--before", default=None)
    ap.add_argument("--after", default=None)
    ap.add_argument("--label", default="f6-abort")
    a = ap.parse_args()
    con = con_ro()

    rows = []
    for ts, raw in con.execute(
        "SELECT ts, json FROM ledger WHERE source='model_gateway' AND ts >= ? AND ts <= ? "
        "ORDER BY id", (a.since, a.until)
    ):
        r = jload(raw)
        end = parse(r.get("ts") or ts)
        if end is None:
            continue
        total = float(r.get("total_ms") or 0.0)
        ttft = r.get("ttft_ms")
        r["_end"] = end
        r["_start"] = end - dt.timedelta(milliseconds=total)
        r["_first"] = (r["_start"] + dt.timedelta(milliseconds=float(ttft))
                       if ttft is not None else end)
        r["_consumer"] = str((r.get("tags") or {}).get("consumer", "?"))
        rows.append(r)

    turns = [r for r in rows if r["_consumer"] == "turn"]
    ambient = [r for r in rows
               if r["_consumer"] in AMBIENT and r.get("tier") == "a"
               and int(r.get("priority") or 0) >= 1]

    print(f"# Part F.6, ten turns: any turn the loop delayed ({a.label})")
    print()
    print(f"Window {a.since} .. {a.until}. Priority-1 Tier A calls: "
          + ", ".join(f"{sum(1 for r in ambient if r['_consumer'] == c)} {c}"
                      for c in AMBIENT)
          + f". Turn calls: {len(turns)}.")
    print()
    print("| turn call start | ttft ms | total ms | error | "
          "a priority-1 Tier A call in flight at the start? |")
    print("|---|---|---|---|---|")
    with_flight, without = [], []
    for t in turns:
        met = []
        for m in ambient:
            # F.3.7: in flight anywhere between the turn's start and its first
            # token. A call that ENDED at the turn's start counts as met (that
            # is what an abort looks like), so the interval is closed.
            lo, hi = t["_start"], t["_first"]
            if m["_end"] >= lo and m["_start"] <= hi:
                overlap = (min(m["_end"], hi) - max(m["_start"], lo)).total_seconds()
                met.append(f"{m['_consumer']} ({overlap:.1f} s of overlap"
                           + (", aborted" if m.get("error") == "AmbientAborted" else "")
                           + ")")
        ttft = t.get("ttft_ms")
        print(f"| {t['_start'].strftime('%H:%M:%S.%f')[:-3]} | "
              f"{'-' if ttft is None else f'{float(ttft):.0f}'} | "
              f"{float(t.get('total_ms') or 0):.0f} | {t.get('error') or ''} | "
              f"{', '.join(met) if met else 'no'} |")
        if ttft is None:
            continue
        (with_flight if met else without).append(float(ttft))

    print()
    print(f"- turn calls whose pre-first-token window overlapped a priority-1 Tier A "
          f"call: **{len(with_flight)} of {len(with_flight) + len(without)}** "
          "(of those that got a first token)")
    print()
    print("| turn calls | n | TTFT ms p50 | p90 | min | max |")
    print("|---|---|---|---|---|---|")
    for name, xs in (("**with** a priority-1 Tier A call in flight before first token",
                      with_flight),
                     ("**without**", without)):
        if xs:
            print(f"| {name} | **{len(xs)}** | **{fmt(pct(xs, 50))}** | {fmt(pct(xs, 90))} | "
                  f"{min(xs):.0f} | {max(xs):.0f} |")
        else:
            print(f"| {name} | **0** | - | - | - | - |")

    # ------------------------------------------------------------- aborts
    print()
    print("## The aborts")
    print()
    aborted = [r for r in rows if r.get("error") == "AmbientAborted"]
    print(f"- `model_gateway` rows with `error = \"AmbientAborted\"` in the window: "
          f"**{len(aborted)}**")
    if aborted:
        print()
        print("| at | consumer | method | tier/prio | ran for (ms) | message |")
        print("|---|---|---|---|---|---|")
        for r in aborted:
            print(f"| {r['_start'].strftime('%H:%M:%S.%f')[:-3]} | `{r['_consumer']}` | "
                  f"{r.get('method')} | {r.get('tier')}/{r.get('priority')} | "
                  f"{float(r.get('total_ms') or 0):.0f} | "
                  f"{str(r.get('error_message') or '')[:110]} |")
    # every ambient call in the window, so a retry after an abort is visible
    print()
    print("## Every priority-1 Tier A call in the window, in order")
    print()
    print("| at | consumer | ran (ms) | error | completion tokens |")
    print("|---|---|---|---|---|")
    for m in ambient:
        print(f"| {m['_start'].strftime('%H:%M:%S.%f')[:-3]} | `{m['_consumer']}` | "
              f"{float(m.get('total_ms') or 0):.0f} | {m.get('error') or ''} | "
              f"{m.get('completion_tokens')} |")

    # ------------------------------------------------------- the counters
    if a.before and a.after:
        b = json.loads(pathlib.Path(a.before).read_text())
        x = json.loads(pathlib.Path(a.after).read_text())
        print()
        print("## The counters, before and after")
        print()
        print("| key | before | after |")
        print("|---|---|---|")
        for path in (("mind", "counters", "aborted_for_voice"),
                     ("mind", "counters", "appraised"),
                     ("mind", "counters", "unreachable"),
                     ("mind", "counters", "ticks"),
                     ("mind", "counters", "held"),
                     ("mind", "hold", "aborted"),
                     ("mind", "hold", "aborted_by"),
                     ("mind", "hold", "held_count"),
                     ("mind", "hold", "holds"),
                     ("mind", "hold", "releases"),
                     ("ambient", "aborts"),
                     ("ambient", "in_flight"),
                     ("history", "summaries"),
                     ("history", "summary_failures"),
                     ("history", "summary_deferred"),
                     ("history", "blocks"),
                     ("history", "summary_verbatim")):
            def dig(d, p=path):
                for k in p:
                    d = (d or {}).get(k) if isinstance(d, dict) else None
                return d
            print(f"| `{'.'.join(path)}` | {json.dumps(dig(b))} | {json.dumps(dig(x))} |")

    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
