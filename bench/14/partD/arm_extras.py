#!/usr/bin/env python3
"""The six numbers D.9's three-arm table needs that no existing script prints.

WRITTEN BY THE MEASURING PASS (D.9), not by the pass that wrote the rest of
`bench/14/partD/`. `run_arm.sh`'s four tables give first audio at p50/p95, the
Pi's underruns per turn, the appraiser's ledger rows and the decode split; the
brief's table also wants **p90** (not p95), **underruns per 100 chunks**,
**first clause -> first audio**, **GPU power p50**, **/metrics running/waiting
max** and a **tier-a log ERROR check**. This reads all of them off files the
arm already wrote -- it starts nothing, restarts nothing and opens the live
store never.

    uv run python bench/14/partD/arm_extras.py bench/14/partD/runs/<arm> \\
        > bench/14/partD/runs/<arm>/arm-extras.md

Sources, one per number:

  * **eos -> first audio**  the joined per-turn rows of `measure.md`
    (`pi_summary.py`'s "### Joined" table), which is the only place the drive
    socket's end-of-speech and the driven socket's first PCM are joined.
  * **first clause -> first audio**  `chain.first_clause_to_first_audio_ms` on
    the DRIVEN `turn_marks` ledger row -- the gateway's own number, not a
    subtraction of two of ours.
  * **underruns / 100 chunks**  the same joined rows: sum(underruns) over
    sum(chunks) x 100. A turn the Pi never played contributes 0 of both.
  * **GPU power**  `gpu.csv`, 1 Hz, whole arm.
  * **running / waiting**  `vllm-metrics.csv`, 1 Hz off Tier A's `/metrics`.
  * **appraisals ran / held**  `03-health-after.json`'s `mind.counters` and
    `mind.hold` (the process started at this arm's restart, so after == delta),
    cross-checked against `source='appraiser'` rows in the store snapshot.
  * **delivery runs**  `runs` rows with `admission_priority = 15`.
  * **tier-a ERRORs**  `journalctl --user -u tier-a-vllm` over the arm's window,
    read-only; the unit is never touched.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import pathlib
import re
import sqlite3
import subprocess
import sys


def pct(values: list[float], q: float) -> float | None:
    """Nearest rank, as every bench table in this repo uses."""
    if not values:
        return None
    ordered = sorted(values)
    k = max(1, min(len(ordered), int(round(q * len(ordered) + 0.5))))
    return ordered[k - 1]


def f(v: float | None, digits: int = 3) -> str:
    return "-" if v is None else f"{v:.{digits}f}"


def epoch(text: str | None) -> float | None:
    if not text:
        return None
    raw = str(text).replace("Z", "+00:00")
    try:
        when = _dt.datetime.fromisoformat(raw)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=_dt.UTC)
    return when.timestamp()


def joined_rows(measure: pathlib.Path) -> list[dict]:
    """`pi_summary.py`'s "### Joined" table, one dict per turn."""
    if not measure.is_file():
        return []
    lines = measure.read_text(encoding="utf-8").splitlines()
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip() == "### Joined")
    except StopIteration:
        return []
    out: list[dict] = []
    # start+1 blank, start+2 header, start+3 the `|---|` rule, start+4 the data.
    for ln in lines[start + 4:]:
        if not ln.startswith("|"):
            break
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) < 8:
            continue

        def num(text: str) -> float | None:
            try:
                return float(text)
            except ValueError:
                return None

        slow, _, chunks = cells[7].partition("/")
        out.append({
            "run": cells[0],
            "eos_to_audio_s": num(cells[2]),
            "audio_s": num(cells[3]),
            "pi_wall_s": num(cells[4]),
            "underruns": num(cells[5]) or 0.0,
            "behind_ms": num(cells[6]) or 0.0,
            "chunks": num(chunks) or 0.0,
        })
    return out


def driven_marks(store: pathlib.Path, low: float, high: float) -> list[dict]:
    if not store.is_file():
        return []
    db = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    out: list[dict] = []
    try:
        for ts, raw in db.execute(
            "select ts, json from ledger where source='gateway' order by id"
        ):
            try:
                row = json.loads(raw)
                if isinstance(row, str):
                    row = json.loads(row)
            except Exception:  # noqa: BLE001
                continue
            if row.get("event") != "turn_marks" or not row.get("driven"):
                continue
            when = epoch(ts)
            if when is None or not (low <= when <= high):
                continue
            out.append(row)
    finally:
        db.close()
    return out


def audio_windows(store: pathlib.Path, low: float, high: float) -> list[tuple[float, float]]:
    """(start, end) of every span in which PCM was going out, from `turn_marks`.

    `yield_rows.py`'s `audio_windows`, restricted to the arm's own window.
    """
    out: list[tuple[float, float]] = []
    for row in driven_marks(store, low, high):
        anchor = epoch(row.get("anchor_ts"))
        marks = row.get("marks_ms") or {}
        first, last = marks.get("first_audio"), marks.get("last_audio")
        if anchor is None or first is None or last is None:
            continue
        out.append((anchor + first / 1000.0, anchor + last / 1000.0))
    return sorted(out)


def consumer_calls(store: pathlib.Path, low: float, high: float, consumer: str) -> list[dict]:
    """Every `model_gateway` row of one consumer, with whether it ran under TTS.

    The appraiser is a NON-STREAMING `complete_json` call: `ttft_ms` equals
    `total_ms` to within a few tens of microseconds, so `yield_rows.py`'s
    decode-rate arithmetic (`completion / (total - ttft)`) divides by ~0 and
    prints `-` for every appraiser row. The number that is available, and the
    one that matters for the hold, is the call's WALL time and whether its span
    overlapped audio going out.
    """
    if not store.is_file():
        return []
    windows = audio_windows(store, low, high)
    out: list[dict] = []
    db = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    try:
        for ts, raw in db.execute(
            "select ts, json from ledger where source='model_gateway' order by id"
        ):
            try:
                row = json.loads(raw)
                if isinstance(row, str):
                    row = json.loads(row)
            except Exception:  # noqa: BLE001
                continue
            if (row.get("tags") or {}).get("consumer") != consumer:
                continue
            ended = epoch(row.get("ts") or ts)
            total = row.get("total_ms")
            if ended is None or total is None or not (low <= ended <= high):
                continue
            started = ended - float(total) / 1000.0
            under = any(started < end and ended > start for start, end in windows)
            out.append({"total_ms": float(total), "under": under,
                        "error": row.get("error"), "tier": row.get("tier"),
                        "completion": row.get("completion_tokens")})
    finally:
        db.close()
    return out


def store_counts(store: pathlib.Path, low: float, high: float) -> dict:
    got = {"appraiser_rows": 0, "delivery_runs": [], "aborted_preempt": [],
           "history_summary_calls": 0, "history_summary_deadline": 0}
    if not store.is_file():
        return got
    db = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    try:
        for ts, _raw in db.execute("select ts, json from ledger where source='appraiser'"):
            when = epoch(ts)
            if when is not None and low <= when <= high:
                got["appraiser_rows"] += 1
        for ts, raw in db.execute(
            "select ts, json from ledger where source='model_gateway' order by id"
        ):
            when = epoch(ts)
            if when is None or not (low <= when <= high):
                continue
            try:
                row = json.loads(raw)
                if isinstance(row, str):
                    row = json.loads(row)
            except Exception:  # noqa: BLE001
                continue
            if (row.get("tags") or {}).get("consumer") == "history_summary":
                got["history_summary_calls"] += 1
                if row.get("error"):
                    got["history_summary_deadline"] += 1
        for _id, ts, run_id, state, prio in db.execute(
            "select id, ts, run_id, state, admission_priority from runs order by id"
        ):
            when = epoch(ts)
            if when is None or not (low <= when <= high):
                continue
            if prio == 15:
                got["delivery_runs"].append((run_id, state))
            if state == "ABORTED":
                got["aborted_preempt"].append((run_id, prio))
    finally:
        db.close()
    return got


def csv_column(path: pathlib.Path, name: str) -> list[float]:
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        return []
    head = [c.strip() for c in lines[0].split(",")]
    if name not in head:
        return []
    idx = head.index(name)
    out: list[float] = []
    for ln in lines[1:]:
        cells = ln.split(",")
        if len(cells) <= idx:
            continue
        try:
            out.append(float(cells[idx]))
        except ValueError:
            continue
    return out


def tier_a_errors(low: float, high: float) -> tuple[int, list[str]]:
    since = _dt.datetime.fromtimestamp(low, _dt.UTC).strftime("%Y-%m-%d %H:%M:%S")
    until = _dt.datetime.fromtimestamp(high, _dt.UTC).strftime("%Y-%m-%d %H:%M:%S")
    try:
        proc = subprocess.run(
            ["journalctl", "--user", "-u", "tier-a-vllm", "--no-pager", "-o", "short-iso",
             "--since", since, "--until", until, "--utc"],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except Exception as exc:  # noqa: BLE001
        return -1, [f"(journalctl failed: {exc})"]
    hits = [ln for ln in proc.stdout.splitlines()
            if re.search(r"\bERROR\b|Traceback|CUDA error", ln)]
    return len(hits), hits[:10]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arm_dir")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    arm = pathlib.Path(a.arm_dir)
    label = a.label or arm.name

    summary = json.loads((arm / "summary.json").read_text(encoding="utf-8"))
    low = epoch(summary.get("started_iso")) or 0.0
    high = epoch(summary.get("ended_iso")) or 0.0

    rows = joined_rows(arm / "measure.md")
    eos_audio = [r["eos_to_audio_s"] for r in rows if r["eos_to_audio_s"] is not None]
    underruns = sum(r["underruns"] for r in rows)
    chunks = sum(r["chunks"] for r in rows)
    behind = sum(r["behind_ms"] for r in rows)

    marks = driven_marks(arm / "store-snapshot.sqlite", low, high)
    fc_fa = [m["chain"]["first_clause_to_first_audio_ms"] for m in marks
             if (m.get("chain") or {}).get("first_clause_to_first_audio_ms") is not None]
    attach_fa = [m["chain"]["attach_to_first_audio_ms"] for m in marks
                 if (m.get("chain") or {}).get("attach_to_first_audio_ms") is not None]

    counts = store_counts(arm / "store-snapshot.sqlite", low, high)
    health = json.loads((arm / "03-health-after.json").read_text(encoding="utf-8"))
    mind = health.get("mind") or {}
    counters = mind.get("counters") or {}
    hold = mind.get("hold") or {}

    power = csv_column(arm / "gpu.csv", "gpu_power_w")
    util = csv_column(arm / "gpu.csv", "gpu_util_pct")
    running = csv_column(arm / "vllm-metrics.csv", "running")
    waiting = csv_column(arm / "vllm-metrics.csv", "waiting")
    n_err, err_lines = tier_a_errors(low, high)

    print(f"# `{label}` -- the extras D.9's table needs")
    print()
    print(f"Window `{summary.get('started_iso')}` .. `{summary.get('ended_iso')}`; "
          f"generated {_dt.datetime.now(_dt.UTC).isoformat(timespec='seconds')}.")
    print()
    print("| number | value | source |")
    print("|---|---|---|")
    print(f"| turns joined to Pi playback | {len(rows)} | `measure.md` ### Joined |")
    print(f"| eos -> first audio p50 | {f(pct(eos_audio, 0.50))} s | same |")
    print(f"| eos -> first audio p90 | {f(pct(eos_audio, 0.90))} s | same |")
    print(f"| eos -> first audio p95 | {f(pct(eos_audio, 0.95))} s | same |")
    print(f"| eos -> first audio min / max | {f(min(eos_audio) if eos_audio else None)} / "
          f"{f(max(eos_audio) if eos_audio else None)} s | same (n={len(eos_audio)}) |")
    print(f"| first clause -> first audio p50 | {f(pct(fc_fa, 0.50), 1)} ms | "
          f"driven `turn_marks.chain` (n={len(fc_fa)}) |")
    print(f"| first clause -> first audio p90 | {f(pct(fc_fa, 0.90), 1)} ms | same |")
    print(f"| first clause -> first audio max | "
          f"{f(max(fc_fa) if fc_fa else None, 1)} ms | same |")
    print(f"| attach -> first audio p50 | {f(pct(attach_fa, 0.50), 1)} ms | same |")
    print(f"| underruns, total | {underruns:.0f} | `measure.md` Pi playback |")
    print(f"| chunks, total | {chunks:.0f} | same |")
    print(f"| **underruns per 100 chunks** | "
          f"{(underruns / chunks * 100) if chunks else float('nan'):.2f} | same |")
    print(f"| behind_ms, total | {behind:.0f} | same |")
    print(f"| GPU power p50 / p90 / max | {f(pct(power, 0.50), 2)} / {f(pct(power, 0.90), 2)} / "
          f"{f(max(power) if power else None, 2)} W | `gpu.csv` (n={len(power)}) |")
    print(f"| GPU util p50 / p90 | {f(pct(util, 0.50), 0)} / {f(pct(util, 0.90), 0)} % | same |")
    print(f"| /metrics running max | {f(max(running) if running else None, 1)} | "
          f"`vllm-metrics.csv` (n={len(running)}) |")
    print(f"| /metrics waiting max | {f(max(waiting) if waiting else None, 1)} | same |")
    print(f"| tier-a journal ERROR/Traceback lines | {n_err} | "
          "`journalctl --user -u tier-a-vllm` (read-only) |")
    print()
    print("| the mind, after the arm | value |")
    print("|---|---|")
    print(f"| `mind.enabled` | {mind.get('enabled')} |")
    for key in ("ticks", "absent", "held", "deduped", "appraised",
                "contract_failures", "unreachable", "acts",
                "proposals_made", "proposals_delivered", "proposals_consumed"):
        print(f"| `counters.{key}` | {counters.get(key)} |")
    for key in ("enabled", "active", "holds", "releases", "expiries",
                "held_count", "total_hold_s", "last_hold_s"):
        print(f"| `hold.{key}` | {hold.get(key)} |")
    print(f"| `hold.held_by` | `{json.dumps(hold.get('held_by'))}` |")
    print(f"| `source='appraiser'` ledger rows in the window | {counts['appraiser_rows']} |")
    print(f"| delivery runs (priority 15) | {counts['delivery_runs'] or 'none'} |")
    print(f"| ABORTED runs | {counts['aborted_preempt'] or 'none'} |")
    print(f"| `history_summary` Tier A calls / of those DeadlineExceeded | "
          f"{counts['history_summary_calls']} / {counts['history_summary_deadline']} |")
    store = arm / "store-snapshot.sqlite"
    for consumer in ("appraiser", "mind.intent", "history_summary"):
        got = consumer_calls(store, low, high, consumer)
        if not got:
            print()
            print(f"`{consumer}` Tier calls in the window: **0**.")
            continue
        under = [c for c in got if c["under"]]
        errs = [c for c in got if c["error"]]
        wall = [c["total_ms"] for c in got]
        wall_under = [c["total_ms"] for c in under]
        print()
        print(f"| `{consumer}` calls | value |")
        print("|---|---|")
        print(f"| calls | {len(got)} |")
        print(f"| **of those with audio going out (under TTS)** | {len(under)} |")
        print(f"| with an error | {len(errs)} ({sorted({str(c['error']) for c in errs})}) |")
        print(f"| wall ms p50 / p90 / max | {f(pct(wall, 0.50), 1)} / "
              f"{f(pct(wall, 0.90), 1)} / {f(max(wall), 1)} |")
        print(f"| wall ms p50, under TTS | {f(pct(wall_under, 0.50), 1)} |")
        print("| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, "
              "so `yield_rows.py`'s tok/s column is `-` for every one of these by "
              "construction; wall time is the number that exists |")

    if err_lines:
        print()
        print("tier-a journal lines that matched (first 10):")
        for ln in err_lines:
            print(f"    {ln}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
