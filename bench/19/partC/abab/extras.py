#!/usr/bin/env python3
"""The three columns task 19 Part C adds to task 15 D.3's table, for one arm.

D.3's table is produced by task 15's own scripts and this does not repeat any
of it: `bench/12/partE/arm_summary.py` gives eos->final, TTFT, eos->first
audio, first clause->first audio, total, prompt and cached tokens and the hold;
`bench/14/partD/arm_extras.py` gives underruns per 100 chunks and `behind` as a
share of the reply's wall. Part C asks for three more, "per arm":

  1. **Tier A's decode rate from the ledger.** Every model call writes a
     `model_gateway` ledger row with `ttft_ms`, `total_ms` and
     `completion_tokens` (`brain/gateway/ledger.py`), and a turn's calls carry
     `tags = {"consumer": "turn", "run_id": ..., "session": ..., "burst": ...}`
     (`brain/turn/engine.py:_messages_for` / `_request_for`), so the rows join
     to the arm's own `run_ids.txt` with no guessing. For one call

         decode tok/s = completion_tokens / ((total_ms - ttft_ms) / 1000)

     which is the same arithmetic `bench/14/partD/yield_rows.py` documents.
     A `first_clause_hold` turn makes TWO calls and the first one is ABORTED --
     it has `completion_tokens: null` -- so the per-turn rate is the sum of the
     tokens over the sum of the decode spans of the calls that reported tokens,
     and the aborted burst is counted in its own column rather than dropped
     silently. This is NOT `arm_summary.py`'s `tok/s`, which is task 10's
     tokens-over-the-whole-wall; both are printed by the two scripts and they
     answer different questions.

  2. **GPU power at 1 Hz on this box.** `run_arm.sh` runs
     `bench/05/gpu_sample.sh` over the WHOLE arm (`gpu-arm.csv`), which is
     wider than the `gpu.csv` `run_turns.sh` starts for itself; p50/p90 are
     over the arm, nearest rank. Throttle reasons are counted because a
     non-zero one would make every other number here a different measurement.
     Tier A's and Tier B's `running`/`waiting` from `tiers.csv` ride along, Tier
     B at the arm's own address, with curl's own round trip to each.

  3. **The STT path's own first-partial and final latency.** Two sources, and
     they measure different things; see WHAT EXISTS below.

WHAT EXISTS FOR THE STT PATH, exactly.

  * The harness's side, `feed.jsonl`, one record per utterance
    (`bench/10/mic_feed.py`): `feed_start_wall` (the first microphone frame
    leaving the harness), `eos_wall` (the last speech frame, i.e. the first
    sample of the trailing silence), `partials[]` each with its own arrival
    `wall`, `final_wall`, and `eos_to_final_s`. So

        stt_first_partial_s = partials[0].wall - feed_start_wall
        stt_final_s         = final_wall - eos_wall   ( = eos_to_final_s)

    are real client-side latencies: harness -> brain WebSocket -> STT engine
    and back. On the remote arm the second hop crosses the Wi-Fi link, which
    is why the brief asks for them.

  * The gateway's side, the `turn_marks` ledger row
    (`brain/gateway_voice/marks.py`, `source='gateway'`,
    `event='turn_marks'`, the DRIVE row): `chain.eos_to_first_partial_ms`,
    `chain.eos_to_commit_ms`, `chain.eos_to_final_ms`, anchored on the VAD's
    `speech_end`.

  * **`eos_to_first_partial_ms` is NEGATIVE and is not a latency.** Partials
    arrive while the speaker is still talking, so the mark says how far BEFORE
    end of speech the first partial landed (-1.4 s to -4.6 s across task 15's
    arm). Nothing in the ledger records when the audio that produced that
    partial was sent, so the gateway side cannot yield an audio->partial
    latency at all; `feed.jsonl` can, and does, because the harness holds both
    ends. It is reported as `eos - first partial` with its sign explained.

  * `eos_to_commit_ms` is the endpointer's own hold (0.352 s in every task 15
    row, `min_silence_s`), so **`commit -> final`** -- this file computes it as
    `eos_to_final_ms - eos_to_commit_ms` -- is the STT engine's own round trip
    after the endpointer decided, and it is the one number here that crosses
    the LAN on the remote arm and nothing else. `brain/gateway_voice/stt.py`
    writes NO ledger row of its own; there is no per-request STT latency
    anywhere else in the store.

USAGE

    uv run python bench/19/partC/abab/extras.py bench/19/partC/abab/runs/A1-local \\
        --label A1-local --json .../extras.json > .../extras.md

Reads only files. No network, no store but the arm's own read-only snapshot,
nothing started or stopped.
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime as _dt
import json
import math
import pathlib
import sqlite3
import sys

REPO = pathlib.Path(__file__).resolve().parents[4]


# ------------------------------------------------------------------ helpers


def pct(values: list[float], p: float) -> float | None:
    """Nearest rank, the convention every bench table in this repo uses
    (`bench/15/partD/compare.py`: k = ceil(p/100 * n))."""
    ordered = sorted(v for v in values if v is not None)
    if not ordered:
        return None
    k = max(1, math.ceil(p / 100.0 * len(ordered)))
    return ordered[min(k, len(ordered)) - 1]


def f(value: float | None, digits: int = 2) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def ledger_rows(db: sqlite3.Connection, source: str):
    """Every `ledger` row of one source, decoded.

    `model_gateway` rows are double-encoded on disk (the sink serialises and
    the store serialises again, `bench/14/partD/yield_rows.py` documents it);
    `gateway` rows are not. This accommodates both rather than complaining.
    """
    for ts, raw in db.execute("select ts, json from ledger where source=? order by id", (source,)):
        try:
            payload = json.loads(raw) if isinstance(raw, str) else raw
            if isinstance(payload, str):
                payload = json.loads(payload)
        except (TypeError, ValueError):
            continue
        if isinstance(payload, dict):
            yield ts, payload


def find_store(arm: pathlib.Path, label: str, explicit: str | None) -> pathlib.Path | None:
    """The arm's snapshot, in the arm dir or where `run_arm.sh` archived it."""
    if explicit:
        path = pathlib.Path(explicit).expanduser()
        return path if path.exists() else None
    candidates = [
        arm / "store-snapshot.sqlite",
        pathlib.Path.home() / "bench-archive/19/partC" / f"{label}-store-snapshot.sqlite",
        pathlib.Path.home() / "bench-archive/19/partC" / f"{arm.name}-store-snapshot.sqlite",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


# ---------------------------------------------------------------- 1  decode


def decode_rows(store: pathlib.Path, run_ids: list[str]) -> dict[str, dict]:
    """Per run: the Tier A `consumer: turn` calls, and the decode rate."""
    wanted = set(run_ids)
    per_run: dict[str, dict] = {
        run: {"calls": [], "tokens": 0, "decode_s": 0.0, "aborted": 0} for run in run_ids
    }
    db = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    try:
        for _ts, row in ledger_rows(db, "model_gateway"):
            tags = row.get("tags") or {}
            run = tags.get("run_id")
            if run not in wanted:
                continue
            if tags.get("consumer") != "turn" or row.get("tier") != "a":
                continue
            if row.get("priority") not in (0, "0"):
                continue
            total, ttft = row.get("total_ms"), row.get("ttft_ms")
            tokens = row.get("completion_tokens")
            decode_ms = None if total is None or ttft is None else total - ttft
            rate = None
            if tokens and decode_ms and decode_ms > 0:
                rate = tokens / (decode_ms / 1000.0)
            call = {
                "burst": tags.get("burst"),
                "ttft_ms": ttft,
                "total_ms": total,
                "decode_ms": decode_ms,
                "completion_tokens": tokens,
                "tok_s": rate,
                "finish_reason": row.get("finish_reason"),
                "error": row.get("error"),
            }
            entry = per_run[run]
            entry["calls"].append(call)
            if tokens and decode_ms and decode_ms > 0:
                entry["tokens"] += tokens
                entry["decode_s"] += decode_ms / 1000.0
            else:
                entry["aborted"] += 1
    finally:
        db.close()
    for entry in per_run.values():
        entry["tok_s"] = (
            entry["tokens"] / entry["decode_s"] if entry["decode_s"] > 0 else None
        )
    return per_run


# ------------------------------------------------------------------- 2  GPU


def gpu_summary(path: pathlib.Path) -> dict:
    """p50 / p90 / max of power, and the throttle reasons, over the whole file."""
    out: dict = {"file": str(path), "n": 0}
    if not path.exists():
        out["missing"] = True
        return out
    power: list[float] = []
    util: list[float] = []
    temp: list[float] = []
    reasons: collections.Counter = collections.Counter()
    first = last = None
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            stamp = row.get("iso_timestamp")
            first = first or stamp
            last = stamp or last
            for key, sink in (("gpu_power_w", power), ("gpu_util_pct", util), ("gpu_temp_c", temp)):
                try:
                    sink.append(float(row[key]))
                except (KeyError, TypeError, ValueError):
                    pass
            reasons[row.get("throttle_reasons") or "NA"] += 1
            out["n"] += 1
    out.update(
        {
            "first": first,
            "last": last,
            "power_p50": pct(power, 50),
            "power_p90": pct(power, 90),
            "power_max": max(power) if power else None,
            "util_p50": pct(util, 50),
            "temp_max": max(temp) if temp else None,
            "throttle_reasons": dict(reasons),
        }
    )
    return out


def tiers_summary(path: pathlib.Path) -> dict:
    """Tier A and Tier B `running`/`waiting`, and the poll's own round trip."""
    out: dict = {"file": str(path), "n": 0}
    if not path.exists():
        out["missing"] = True
        return out
    names = ("a_running", "a_waiting", "a_ms", "b_running", "b_waiting", "b_ms")
    cols: dict[str, list[float]] = {k: [] for k in names}
    na = collections.Counter()
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            out["n"] += 1
            for key in cols:
                raw = (row.get(key) or "NA").strip()
                try:
                    cols[key].append(float(raw))
                except ValueError:
                    na[key] += 1
    for key, values in cols.items():
        out[f"{key}_p50"] = pct(values, 50)
        out[f"{key}_max"] = max(values) if values else None
    out["na"] = dict(na)
    return out


# ------------------------------------------------------------------- 3  STT


def feed_stt(path: pathlib.Path) -> dict[str, dict]:
    """The harness's own STT latencies, per run, out of `feed.jsonl`."""
    per_run: dict[str, dict] = {}
    if not path.exists():
        return per_run
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        run = record.get("run_id")
        if not run:
            continue
        partials = record.get("partials") or []
        start = record.get("feed_start_wall")
        eos = record.get("eos_wall")
        final = record.get("final_wall")
        first_partial = partials[0].get("wall") if partials else None
        per_run[run] = {
            "utterance": record.get("id"),
            "duration_s": record.get("duration_s"),
            "partials": len(partials),
            # audio out -> first partial back, the whole client-side path
            "first_partial_s": (None if not (first_partial and start)
                                else round(first_partial - start, 4)),
            # how far before end of speech that first partial landed (positive)
            "first_partial_before_eos_s": (None if not (first_partial and eos)
                                           else round(eos - first_partial, 4)),
            # end of speech -> final, the harness's own clock
            "final_s": record.get("eos_to_final_s")
            if record.get("eos_to_final_s") is not None
            else (None if not (final and eos) else round(final - eos, 4)),
            "final_text_chars": len(record.get("final_text") or ""),
            "error": record.get("error"),
        }
    return per_run


def marks_stt(store: pathlib.Path, run_ids: list[str]) -> dict[str, dict]:
    """The gateway's own STT marks, per run, off the DRIVE `turn_marks` row."""
    wanted = set(run_ids)
    per_run: dict[str, dict] = {}
    db = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    try:
        for _ts, row in ledger_rows(db, "gateway"):
            if row.get("event") != "turn_marks" or not row.get("drive"):
                continue
            run = row.get("run_id")
            if run not in wanted:
                continue
            chain = row.get("chain") or {}
            commit = chain.get("eos_to_commit_ms")
            final = chain.get("eos_to_final_ms")
            per_run[run] = {
                "anchor": row.get("anchor"),
                "eos_to_first_partial_ms": chain.get("eos_to_first_partial_ms"),
                "eos_to_commit_ms": commit,
                "eos_to_final_ms": final,
                "commit_to_final_ms": (None if commit is None or final is None
                                       else round(final - commit, 3)),
                "final_to_send_ms": chain.get("final_to_send_ms"),
                "transcript_chars": row.get("transcript_chars"),
                "pcm_seconds": row.get("pcm_seconds"),
            }
    finally:
        db.close()
    return per_run


# ------------------------------------------------------------------- render


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arm_dir")
    ap.add_argument("--label", default="")
    ap.add_argument("--store", default=None,
                    help="the store snapshot (default: the arm's, then "
                         "~/bench-archive/19/partC/<label>-store-snapshot.sqlite)")
    ap.add_argument("--gpu", default=None, help="default <arm>/gpu-arm.csv, then <arm>/gpu.csv")
    ap.add_argument("--tiers", default=None, help="default <arm>/tiers.csv")
    ap.add_argument("--feed", default=None, help="default <arm>/feed.jsonl")
    ap.add_argument("--json", dest="json_out", default=None, help="also write the numbers here")
    args = ap.parse_args()

    arm = pathlib.Path(args.arm_dir).expanduser().resolve()
    label = args.label or arm.name

    run_ids_file = arm / "run_ids.txt"
    run_ids = (
        [line.strip() for line in run_ids_file.read_text().splitlines() if line.strip()]
        if run_ids_file.exists()
        else []
    )

    gpu_path = pathlib.Path(args.gpu) if args.gpu else (
        arm / "gpu-arm.csv" if (arm / "gpu-arm.csv").exists() else arm / "gpu.csv"
    )
    tiers_path = pathlib.Path(args.tiers) if args.tiers else arm / "tiers.csv"
    feed_path = pathlib.Path(args.feed) if args.feed else arm / "feed.jsonl"
    store = find_store(arm, label, args.store)

    gpu = gpu_summary(gpu_path)
    tiers = tiers_summary(tiers_path)
    feed = feed_stt(feed_path)
    decode = decode_rows(store, run_ids) if (store and run_ids) else {}
    marks = marks_stt(store, run_ids) if (store and run_ids) else {}

    print(f"# `{label}` -- the three columns task 19 Part C adds")
    print()
    print(f"Arm dir `{arm.relative_to(REPO) if arm.is_relative_to(REPO) else arm}`; "
          f"generated {_dt.datetime.now(_dt.UTC).isoformat(timespec='seconds')}.")
    print()
    print(f"* store snapshot: `{store}`" if store else
          "* store snapshot: **MISSING** -- the decode rate and the gateway's STT marks "
          "cannot be computed. Pass `--store` (run_arm.sh archives it to "
          "`~/bench-archive/19/partC/<label>-store-snapshot.sqlite`).")
    print(f"* GPU 1 Hz: `{gpu_path.name}`, {gpu.get('n', 0)} rows"
          f"{'  **missing**' if gpu.get('missing') else ''}")
    print(f"* Tier A/B 1 Hz: `{tiers_path.name}`, {tiers.get('n', 0)} rows"
          f"{'  **missing**' if tiers.get('missing') else ''}")
    print(f"* harness feed: `{feed_path.name}`, {len(feed)} record(s) with a run id")
    print()

    # ------------------------------------------------------- the per-turn table
    print("## Per turn")
    print()
    print("`decode tok/s` is `completion_tokens / ((total_ms - ttft_ms)/1000)` summed over the "
          "turn's Tier A `consumer: turn` calls that reported tokens; a `first_clause_hold` turn's "
          "aborted first burst reports none and is counted in `aborted bursts`. "
          "`STT first partial` is the harness's own `partials[0] - feed_start` (audio out to "
          "partial back); `STT final` is `final - end of speech` on the same clock. "
          "`gw commit>final` is the gateway's `eos_to_final_ms - eos_to_commit_ms` -- the STT "
          "engine's round trip after the endpointer decided, which is the leg that crosses the "
          "LAN on the remote arm. `eos - first partial` is positive because partials arrive "
          "*during* speech; it is not a latency.")
    print()
    head = ("| # | run | decode tok/s | tokens | decode s | aborted bursts | "
            "STT first partial s | partials | STT final s | gw commit>final ms | "
            "gw eos>final ms | eos - first partial s |")
    print(head)
    print("|" + "---|" * (head.count("|") - 1))

    rows_json = []
    for n, run in enumerate(run_ids, 1):
        d = decode.get(run) or {}
        s = feed.get(run) or {}
        m = marks.get(run) or {}
        print(
            f"| {n} | `{run}` | {f(d.get('tok_s'))} | {d.get('tokens') or '-'} | "
            f"{f(d.get('decode_s'))} | {d.get('aborted', '-')} | "
            f"{f(s.get('first_partial_s'), 3)} | {s.get('partials', '-')} | "
            f"{f(s.get('final_s'), 3)} | {f(m.get('commit_to_final_ms'), 1)} | "
            f"{f(m.get('eos_to_final_ms'), 1)} | {f(s.get('first_partial_before_eos_s'), 3)} |"
        )
        rows_json.append({"n": n, "run": run, "decode": d, "feed_stt": s, "marks_stt": m})

    # ------------------------------------------------------------ the summary
    def col(key: str, source: dict[str, dict]) -> list[float]:
        return [v[key] for v in source.values() if isinstance(v.get(key), int | float)]

    spans = [
        ("**Tier A decode tok/s** (per turn, ledger)", col("tok_s", decode), 2),
        ("STT first partial s (harness: audio out -> partial back)",
         col("first_partial_s", feed), 3),
        ("STT final s (harness: end of speech -> final)", col("final_s", feed), 3),
        ("gateway commit -> final ms (the STT engine's round trip)",
         col("commit_to_final_ms", marks), 1),
        ("gateway eos -> final ms", col("eos_to_final_ms", marks), 1),
        ("gateway eos -> commit ms (the endpointer's hold)", col("eos_to_commit_ms", marks), 1),
        ("eos - first partial s (positive: partials precede eos)",
         col("first_partial_before_eos_s", feed), 3),
    ]
    print()
    print("## The arm's three columns")
    print()
    print("| number | n | p50 | p90 | min | max |")
    print("|---|---|---|---|---|---|")
    summary: dict[str, dict] = {}
    for name, values, digits in spans:
        summary[name] = {
            "n": len(values),
            "p50": pct(values, 50),
            "p90": pct(values, 90),
            "min": min(values) if values else None,
            "max": max(values) if values else None,
        }
        print(f"| {name} | {len(values)} | {f(pct(values, 50), digits)} | "
              f"{f(pct(values, 90), digits)} | "
              f"{f(min(values) if values else None, digits)} | "
              f"{f(max(values) if values else None, digits)} |")

    print(f"| **GPU power W** ({gpu.get('n', 0)} samples at 1 Hz, whole arm) | "
          f"{gpu.get('n', 0)} | {f(gpu.get('power_p50'))} | {f(gpu.get('power_p90'))} | - | "
          f"{f(gpu.get('power_max'))} |")
    print(f"| GPU util % / temp max C | {gpu.get('n', 0)} | {f(gpu.get('util_p50'), 0)} | - | - | "
          f"{f(gpu.get('temp_max'), 0)} |")
    print(f"| Tier A running / waiting (max) | {tiers.get('n', 0)} | "
          f"{f(tiers.get('a_running_p50'), 1)} | - | - | "
          f"{f(tiers.get('a_running_max'), 1)} / {f(tiers.get('a_waiting_max'), 1)} |")
    print(f"| Tier B running / waiting (max), at the arm's address | {tiers.get('n', 0)} | "
          f"{f(tiers.get('b_running_p50'), 1)} | - | - | "
          f"{f(tiers.get('b_running_max'), 1)} / {f(tiers.get('b_waiting_max'), 1)} |")
    print(f"| /metrics poll round trip s, tier A / tier B (p50) | {tiers.get('n', 0)} | "
          f"{f(tiers.get('a_ms_p50'), 4)} / {f(tiers.get('b_ms_p50'), 4)} | - | - | "
          f"{f(tiers.get('b_ms_max'), 4)} |")
    print()
    reasons = gpu.get("throttle_reasons") or {}
    print(f"- GPU throttle reasons seen: `{reasons or '(none recorded)'}` "
          "(anything but `0x0000000000000000` makes the power column a different measurement)")
    if tiers.get("na"):
        print(f"- polls that did not answer (NA), by column: `{tiers['na']}` "
              "-- on the remote arm this is the Wi-Fi hop, not an idle engine")
    early = [run for run, v in feed.items()
             if isinstance(v.get("final_s"), int | float) and v["final_s"] < 0]
    if early:
        print(f"- harness `STT final s` is NEGATIVE on {len(early)} turn(s) "
              f"(`{', '.join(early)}`): the engine's final landed before the harness "
              "finished sending the utterance's audio. Task 15's arm had three; they are "
              "the turns whose `turn_marks` row is not anchored on `speech_end`, so read "
              "the gateway columns for those and not this one.")
    aborted = sum((v.get("aborted") or 0) for v in decode.values())
    print(f"- aborted Tier A bursts over the arm: {aborted} "
          "(the `first_clause_hold` first burst; it reports no tokens by construction)")
    if store is None:
        print("- **no store snapshot**: the decode and gateway-STT columns are empty above.")

    payload = {
        "label": label,
        "arm_dir": str(arm),
        "generated": _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds"),
        "store": str(store) if store else None,
        "run_ids": run_ids,
        "turns": rows_json,
        "summary": summary,
        "gpu": gpu,
        "tiers": tiers,
    }
    if args.json_out:
        pathlib.Path(args.json_out).write_text(
            json.dumps(payload, indent=1) + "\n", encoding="utf-8")
        print()
        print(f"<!-- json: {args.json_out} -->")
    return 0


if __name__ == "__main__":
    sys.exit(main())
