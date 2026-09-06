#!/usr/bin/env python3
"""One arm's yield numbers: appraisals ran vs held, and Tier A decode under TTS.

Task 14 Part D asks each arm for "how many appraisals ran and how many were
held" and for "Tier A decode while TTS runs". Both are read off data the brain
already writes; nothing here is instrumented for the measurement.

WHERE EACH NUMBER COMES FROM
----------------------------

**Appraisals ran vs held** -- two independent sources, printed side by side so
they can disagree out loud:

  * `/health.mind.counters` and `/health.mind.hold`, before and after the arm.
    `appraised` is a call that returned a verdict, `held` is a tick the yield
    valve stopped inside the handler, `held_count` / `held_by` is what the
    SCHEDULER stopped before the handler ran at all, and `deduped` / `absent`
    are the two ways a tick legitimately makes no call. They are
    process-lifetime counters, so every number is `after - before` and an arm
    that restarted the brain (all of them do) starts from zero.
  * the `ledger` rows themselves: `source='appraiser'` is one row per
    appraisal (`route_effects.record_appraisal`), and
    `source='model_gateway'` with `tags.consumer='appraiser'` is one row per
    Tier A call the appraiser made, with its own latency and tokens.

  The scheduler's held fires write NO ledger row -- every ambient job is
  `quiet` -- which is why `held_by` is read from `/health` and not from the
  store, and why the two sources are printed rather than one derived from the
  other.

**Tier A decode while TTS runs.** Every model call writes a `model_gateway`
ledger row with `ttft_ms`, `total_ms` and `completion_tokens`
(`brain/gateway/ledger.py`), so decode tokens per second for one call is

    completion_tokens / ((total_ms - ttft_ms) / 1000)

The audio windows come from the voice gateway's own `turn_marks` rows
(`source='gateway'`, `event='turn_marks'`, the DRIVEN row -- the Pi's per-reply
socket): `anchor_ts` plus `marks_ms.first_audio` and `marks_ms.last_audio` is
the wall-clock span during which PCM was going out for that run. A call is
"under TTS" when its own decode span overlaps any of those windows.

  Two cautions, both printed with the table. (1) A row's `ts` is written when
  the call ENDS, so the decode span is reconstructed backwards from it; that is
  exact to the row's millisecond stamp. (2) The reply's own decode overlaps its
  own audio by construction -- task 09 measured exactly that -- so the
  interesting column is not "is there overlap" but the tok/s inside it, arm
  against arm.

USAGE

    # inside run_arm.sh, before the turns:
    python3 yield_rows.py --health <arm>/02-health-before.json --counters-only

    # after them:
    python3 yield_rows.py <arm-dir> --label appraiser-yield \\
        --before <arm>/02-health-before.json --after <arm>/03-health-after.json \\
        [--window <ISO start> <ISO end>]

The store is `<arm-dir>/store-snapshot.sqlite`, the consistent read-only copy
`bench/10/mic_feed.py` takes at the end of the arm, opened `mode=ro`. The live
database is never opened by this script.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import pathlib
import sqlite3
import statistics
import sys

COUNTER_KEYS = (
    "ticks", "absent", "held", "deduped", "appraised",
    "contract_failures", "unreachable", "acts",
    "proposals_made", "proposals_delivered", "proposals_consumed", "proposals_declined",
)


# ------------------------------------------------------------------ helpers


def epoch(text: str | None) -> float | None:
    """An ISO 8601 instant as epoch seconds. `Z` and `+00:00` both parse."""
    if not text:
        return None
    raw = str(text)
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        when = _dt.datetime.fromisoformat(raw)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=_dt.UTC)
    return when.timestamp()


def load(path: str | pathlib.Path) -> dict:
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - a missing file is a printed line
        print(f"(could not read {path}: {exc})", file=sys.stderr)
        return {}


def mind_of(health: dict) -> dict:
    """`/health`'s mind block. It is top level on `/api/health` and under
    `brain` there; the brain's own `/health` has it at the top."""
    for candidate in (health.get("mind"), (health.get("brain") or {}).get("mind")):
        if isinstance(candidate, dict):
            return candidate
    return {}


def pct(values: list[float], q: float) -> float | None:
    """Nearest rank, as every bench table in this repo uses."""
    if not values:
        return None
    ordered = sorted(values)
    k = max(1, min(len(ordered), int(round(q * len(ordered) + 0.5))))
    return ordered[k - 1]


def rows(db: sqlite3.Connection, source: str) -> list[tuple[str, dict]]:
    """`ledger` rows of one source, newest last, with `json` decoded.

    Decoded up to TWICE. `brain/app.py:635` builds the model gateway's sink as
    `store_ledger_sink(self.store)`, whose default `encode=json.dumps` hands
    the store a STRING for a column the store then serialises itself
    (`brain/store/store.py`, `_JSON_COLUMNS`) -- so a `model_gateway` row is
    double-encoded on disk and every other source's is not. This is the reader,
    so it accommodates rather than complains.
    """
    out: list[tuple[str, dict]] = []
    for ts, raw in db.execute(
        "select ts, json from ledger where source=? order by id", (source,)
    ):
        try:
            payload = json.loads(raw)
            if isinstance(payload, str):
                payload = json.loads(payload)
        except Exception:  # noqa: BLE001 - a row that will not parse is skipped
            continue
        if isinstance(payload, dict):
            out.append((ts, payload))
    return out


# ------------------------------------------------------- the counters table


def counters_table(before: dict, after: dict) -> list[str]:
    b, a = mind_of(before), mind_of(after)
    bc, ac = (b.get("counters") or {}), (a.get("counters") or {})
    bh, ah = (b.get("hold") or {}), (a.get("hold") or {})
    lines = [
        "### `/health.mind`, before and after",
        "",
        "| counter | before | after | delta |",
        "|---|---|---|---|",
    ]
    for key in COUNTER_KEYS:
        x, y = bc.get(key), ac.get(key)
        delta = (y - x) if isinstance(x, int) and isinstance(y, int) else None
        lines.append(f"| `{key}` | {x} | {y} | {delta if delta is not None else '-'} |")
    lines += [
        "",
        "| hold | before | after |",
        "|---|---|---|",
        f"| `enabled` | {bh.get('enabled')} | {ah.get('enabled')} |",
        f"| `active` | {bh.get('active')} | {ah.get('active')} |",
        f"| `holds` (times taken) | {bh.get('holds')} | {ah.get('holds')} |",
        f"| `releases` | {bh.get('releases')} | {ah.get('releases')} |",
        f"| `expiries` (leaks) | {bh.get('expiries')} | {ah.get('expiries')} |",
        f"| `held_count` (job fires stopped) | {bh.get('held_count')} | {ah.get('held_count')} |",
        f"| `held_by` | `{json.dumps(bh.get('held_by'))}` | `{json.dumps(ah.get('held_by'))}` |",
        f"| `total_hold_s` | {bh.get('total_hold_s')} | {ah.get('total_hold_s')} |",
        f"| `last_hold_s` | {bh.get('last_hold_s')} | {ah.get('last_hold_s')} |",
        "",
        f"`mind.enabled`: before {b.get('enabled')}, after {a.get('enabled')}. "
        f"Last tick: `{json.dumps(a.get('last_tick'))}`.",
    ]
    return lines


# ------------------------------------------------------------ the arm table


def audio_windows(db: sqlite3.Connection) -> list[tuple[float, float, str]]:
    """(start, end, run_id) for every reply whose PCM went out, from `turn_marks`."""
    windows: list[tuple[float, float, str]] = []
    for _ts, row in rows(db, "gateway"):
        if row.get("event") != "turn_marks":
            continue
        anchor = epoch(row.get("anchor_ts"))
        marks = row.get("marks_ms") or {}
        first, last = marks.get("first_audio"), marks.get("last_audio")
        if anchor is None or first is None or last is None:
            continue
        windows.append((anchor + first / 1000.0, anchor + last / 1000.0,
                        str(row.get("run_id") or "")))
    return sorted(windows)


def calls(db: sqlite3.Connection) -> list[dict]:
    """Every `model_gateway` row, with the decode span reconstructed."""
    out: list[dict] = []
    for ts, row in rows(db, "model_gateway"):
        ended = epoch(row.get("ts") or ts)
        total = row.get("total_ms")
        ttft = row.get("ttft_ms")
        if ended is None or total is None:
            continue
        started = ended - float(total) / 1000.0
        decode_from = started + (float(ttft) / 1000.0 if ttft else 0.0)
        completion = row.get("completion_tokens")
        decode_s = max(0.0, ended - decode_from)
        out.append({
            "ts": row.get("ts") or ts,
            "tier": row.get("tier"),
            "priority": row.get("priority"),
            "consumer": (row.get("tags") or {}).get("consumer"),
            "ttft_ms": ttft,
            "total_ms": total,
            "prompt": row.get("prompt_tokens"),
            "cached": row.get("cached_tokens"),
            "completion": completion,
            "start": started,
            "decode_from": decode_from,
            "end": ended,
            "decode_s": decode_s,
            "tok_s": (completion / decode_s) if completion and decode_s > 0.05 else None,
        })
    return out


def overlaps(call: dict, windows: list[tuple[float, float, str]]) -> str | None:
    for start, end, run_id in windows:
        if call["decode_from"] < end and call["end"] > start:
            return run_id or "?"
    return None


def decode_table(db: sqlite3.Connection, window: tuple[float, float] | None) -> list[str]:
    windows = audio_windows(db)
    every = calls(db)
    if window is not None:
        low, high = window
        every = [c for c in every if low <= c["end"] <= high]
        windows = [w for w in windows if low <= w[1] <= high]
    for call in every:
        call["under_tts"] = overlaps(call, windows)

    lines = [
        "### Tier A decode, with TTS and without",
        "",
        f"{len(windows)} audio window(s) from `turn_marks`; {len(every)} model call(s) "
        "in the arm's window.",
        "",
        "| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |",
        "|---|---|---|---|---|---|---|",
    ]

    def line(label: str, subset: list[dict]) -> str:
        rate = [c["tok_s"] for c in subset if c["tok_s"]]
        comp = [c["completion"] for c in subset if c["completion"]]
        dec = [c["decode_s"] for c in subset if c["decode_s"]]

        def f(v: float | None) -> str:
            return "-" if v is None else f"{v:.1f}"

        return (f"| {label} | {len(subset)} | {f(pct(rate, 0.50))} | {f(pct(rate, 0.90))} | "
                f"{f(min(rate) if rate else None)} | {f(pct(comp, 0.50))} | "
                f"{f(pct(dec, 0.50))} |")

    tier_a = [c for c in every if c["tier"] == "a"]
    lines.append(line("Tier A, under TTS", [c for c in tier_a if c["under_tts"]]))
    lines.append(line("Tier A, not under TTS", [c for c in tier_a if not c["under_tts"]]))
    lines.append(line("Tier A, the appraiser only",
                      [c for c in tier_a if c["consumer"] == "appraiser"]))
    lines.append(line("Tier A, the appraiser under TTS",
                      [c for c in tier_a if c["consumer"] == "appraiser" and c["under_tts"]]))
    lines.append(line("Tier B (the floor classifier and friends)",
                      [c for c in every if c["tier"] == "b"]))
    lines += [
        "",
        "`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the",
        "`model_gateway` ledger row; \"under TTS\" is a decode span overlapping any",
        "`turn_marks` first_audio..last_audio window. A reply's own decode overlaps",
        "its own audio by construction, so the row that answers the brief's question",
        "is **the appraiser under TTS**: in the yield arm it should be empty.",
        "",
        "| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for i, c in enumerate(every, 1):
        lines.append(
            f"| {i} | {c['tier']} | {c['consumer'] or '-'} | {c['ts']} | {c['ttft_ms']} | "
            f"{c['total_ms']} | {c['completion']} | "
            f"{format(c['tok_s'], '.1f') if c['tok_s'] else '-'} | {c['under_tts'] or 'no'} |"
        )
    return lines


def appraiser_rows_table(db: sqlite3.Connection, window: tuple[float, float] | None) -> list[str]:
    got = rows(db, "appraiser")
    if window is not None:
        low, high = window
        got = [(ts, r) for ts, r in got if low <= (epoch(ts) or 0) <= high]
    lines = [
        "### The appraiser's own ledger rows",
        "",
        f"{len(got)} row(s) with `source='appraiser'` in the window. One row per",
        "appraisal, written whether the call answered or not.",
        "",
        "| # | ts | tier | why | salience | drive | suggest | latency ms |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for i, (ts, row) in enumerate(got, 1):
        appraisal = row.get("appraisal") or {}
        telemetry = row.get("telemetry") or {}
        lines.append(
            f"| {i} | {ts} | {row.get('tier')} | {row.get('why') or ''} | "
            f"{appraisal.get('salience')} | {appraisal.get('drive')} | "
            f"{appraisal.get('suggest')} | {telemetry.get('latency_ms')} |"
        )
    if got:
        gaps = []
        stamps = [epoch(ts) for ts, _ in got]
        for a, b in zip(stamps, stamps[1:], strict=False):
            if a and b:
                gaps.append(b - a)
        if gaps:
            lines += [
                "",
                f"Gap between appraisals: p50 {pct(gaps, 0.50):.1f} s, "
                f"max {max(gaps):.1f} s, mean {statistics.fmean(gaps):.1f} s "
                "(the job's cadence is 10 s; a long gap is the dedupe, the presence "
                "gate, or the hold).",
            ]
    return lines


# ---------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("arm_dir", nargs="?", help="the arm directory run_arm.sh wrote")
    ap.add_argument("--label", default="")
    ap.add_argument("--health", help="one /health json, for --counters-only")
    ap.add_argument("--counters-only", action="store_true",
                    help="print the mind counters from --health and stop")
    ap.add_argument("--before", help="the /health json taken before the turns")
    ap.add_argument("--after", help="the /health json taken after them")
    ap.add_argument("--window", nargs=2, metavar=("START", "END"),
                    help="ISO instants bounding the arm; rows outside are ignored")
    ap.add_argument("--store", help="override <arm-dir>/store-snapshot.sqlite")
    a = ap.parse_args(argv)

    if a.counters_only:
        mind = mind_of(load(a.health or ""))
        print(f"mind.enabled: {mind.get('enabled')}")
        print(f"mind.counters: {json.dumps(mind.get('counters'), sort_keys=True)}")
        print(f"mind.hold: {json.dumps(mind.get('hold'), sort_keys=True)}")
        print(f"mind.last_tick: {json.dumps(mind.get('last_tick'), sort_keys=True)}")
        return 0

    if not a.arm_dir:
        ap.error("an arm directory is required unless --counters-only is given")
    arm = pathlib.Path(a.arm_dir)
    store = pathlib.Path(a.store) if a.store else arm / "store-snapshot.sqlite"

    out: list[str] = [
        f"# `{a.label or arm.name}` -- the yield numbers",
        "",
        f"Store: `{store}` (mode=ro). Generated "
        f"{_dt.datetime.now(_dt.UTC).isoformat(timespec='seconds')}.",
        "",
    ]
    if a.before and a.after:
        out += counters_table(load(a.before), load(a.after)) + [""]

    window = None
    if a.window:
        low, high = epoch(a.window[0]), epoch(a.window[1])
        if low is not None and high is not None:
            window = (low, high)
            out += [f"Window: `{a.window[0]}` .. `{a.window[1]}`.", ""]

    if store.is_file():
        db = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
        try:
            out += appraiser_rows_table(db, window) + [""]
            out += decode_table(db, window)
        finally:
            db.close()
    else:
        out.append(f"(no store snapshot at `{store}`)")

    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
