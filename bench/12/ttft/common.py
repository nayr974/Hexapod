"""Readers for task 11's addendum arms, shared by the three scripts here.

Everything is parsed out of the files committed under
`bench/11/addendum/runs/<arm>/`; nothing here talks to the box, the store or
any engine. `docs/results/11-addendum.md` **## Measurement** is what produced
those files.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[3] / "bench/11/addendum/runs"
ARMS = ("continuous", "first_clause_hold")

#: One `tier=a` line of `ledger_audit.py`'s per-request section.
TIER_A_RE = re.compile(
    r"\((\d+)\) (\S+) tier=a consumer=turn run=(\S+) burst=(\S+) "
    r"ttft_ms=(\S+) total_ms=(\S+) prompt=(\S+) cached=(\S+) completion=(\S+) finish=(\S+)"
)
#: The Pi's one summary line per reply (`rrrobot.audio_subprocess`).
WS_SPEAK_RE = re.compile(
    r"^(\S+) .*ws-speak summary seq=(\w+)-stream: wall=([\d.]+)s .*"
    r"underrun_chunks=(\d+) buffered_at_end=(\d+) "
    r"ws_arrival\[chunks=(\d+) slow=(\d+) max_gap=(\d+)ms behind=(\d+)ms\]"
)
#: One delta as the Pi logged its arrival, local time (+01:00 in the journal).
DELTA_RE = re.compile(
    r"WARNING - (\d\d:\d\d:\d\d\.\d\d\d) \[INFO\] rrrobot\.audio_coordinator: "
    r"Proactive message received \(runId=(\w+), (\d+) chars\)"
)


def when(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))


def _maybe(text: str) -> float | None:
    return None if text == "None" else float(text)


def tier_a_requests(arm: str) -> list[dict]:
    """One row per Tier A request, with its submit and first-token wall times.

    The ledger row is stamped when the request ENDS and carries `total_ms`, so
    `start = ts - total_ms` and `first token = start + ttft_ms`. An aborted
    request 1 has no usage block, hence `prompt`/`cached`/`completion` None.
    """
    rows = []
    for line in (ROOT / arm / "ledger-audit.txt").read_text().splitlines():
        found = TIER_A_RE.search(line)
        if not found:
            continue
        _id, ts, run, burst, ttft, total, prompt, cached, completion, finish = found.groups()
        row = {
            "run": run,
            "burst": burst,
            "ttft_ms": _maybe(ttft),
            "total_ms": float(total),
            "prompt": _maybe(prompt),
            "cached": _maybe(cached),
            "completion": _maybe(completion),
            "finish": finish,
            "end": when(ts),
        }
        row["uncached"] = (
            None if row["prompt"] is None else int(row["prompt"] - row["cached"])
        )
        row["start"] = row["end"] - dt.timedelta(seconds=row["total_ms"] / 1000)
        row["first_token"] = (
            None
            if row["ttft_ms"] is None
            else row["start"] + dt.timedelta(seconds=row["ttft_ms"] / 1000)
        )
        rows.append(row)
    return rows


def pacing_rows(arm: str) -> dict[str, dict]:
    """`decode_pacing` ledger rows, verbatim, by run id. Hold arm only."""
    path = ROOT / arm / "pacing-rows.md"
    out: dict[str, dict] = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        found = re.search(r"^\s+\d+ (\w+): (\{.*\})$", line)
        if found:
            out[found.group(1)] = json.loads(found.group(2))
    return out


def hold_wait_s(arm: str) -> dict[str, float]:
    """`wait_s` per run from `ledger_audit.py`'s per-run summary lines.

    `pacing-rows.md` covers only the arm's ten joined turns; the split halves
    have a `decode_pacing` row too and this is where it is legible.
    """
    out = {}
    for line in (ROOT / arm / "ledger-audit.txt").read_text().splitlines():
        found = re.search(r"^\s+(\w+)\s+mode=\S+.*\bwait_s=([\d.]+)", line)
        if found:
            out[found.group(1)] = float(found.group(2))
    return out


def chain_runs(arm: str) -> list[str]:
    """The arm's ten joined turns, in order: `run_ids.txt`.

    These are what the addendum's totals are "over the 10 joined turns". The
    extra replies the VAD's split utterances produced are deliberately not
    among them, and `chain.txt` is not the right source for the list -- one
    joined turn there is anchored on `first_delta` rather than `speech_end`.
    """
    return [
        line.strip()
        for line in (ROOT / arm / "run_ids.txt").read_text().splitlines()
        if line.strip()
    ]


def pi_replies(arm: str) -> dict[str, dict]:
    """The Pi's per-reply playback summary, by run id."""
    out = {}
    for line in (ROOT / arm / "pi-journal.txt").read_text().splitlines():
        found = WS_SPEAK_RE.search(line)
        if not found:
            continue
        out[found.group(2)] = {
            "run": found.group(2),
            "end": when(found.group(1)),
            "wall": float(found.group(3)),
            "underruns": int(found.group(4)),
            "chunks": int(found.group(6)),
            "slow": int(found.group(7)),
            "max_gap_ms": int(found.group(8)),
            "behind_ms": int(found.group(9)),
        }
    return out


def pi_deltas(arm: str) -> dict[str, list[dt.datetime]]:
    """Every reply delta's arrival time at the Pi, by run id, UTC.

    The journal is stamped in the Pi's local zone (+01:00 on the day of the
    run); the date comes from the line's own ISO prefix.
    """
    out: dict[str, list[dt.datetime]] = {}
    for line in (ROOT / arm / "pi-journal.txt").read_text().splitlines():
        found = DELTA_RE.search(line)
        if not found:
            continue
        date = line.split("T")[0]
        stamp = dt.datetime.fromisoformat(f"{date}T{found.group(1)}+01:00")
        out.setdefault(found.group(2), []).append(stamp.astimezone(dt.timezone.utc))
    return out


def brain_audio_windows(arm: str) -> list[tuple[dt.datetime, dt.datetime, str]]:
    """When the BRAIN was sending PCM, per reply: `chain.txt`'s `attach` rows.

    `attach + eos>audio` is the first frame out and `audio` is how long frames
    kept going, both brain-side marks. The Pi's own `ws-speak summary` window
    is NOT a substitute and is deliberately not used: the Pi keeps playing
    buffered audio for tens of seconds after the brain has stopped sending
    (`ra203b7bf050a` played for 54.23 s against 23.6 s of frames), so a
    request landing in that tail would be scored as GPU-concurrent when the
    TTS had long finished. The two split-half runs have no `attach` row and
    are therefore absent here; `budget.py` names them and says why.
    """
    wins = []
    for line in (ROOT / arm / "chain.txt").read_text().splitlines():
        parts = line.split()
        if len(parts) >= 13 and parts[1] == "attach" and parts[10] != "-":
            start = when(parts[0]) + dt.timedelta(seconds=float(parts[10]))
            wins.append((start, start + dt.timedelta(seconds=float(parts[11])), parts[2]))
    return sorted(wins)


def metrics(arm: str) -> list[tuple[dt.datetime, float, float]]:
    """`vllm-metrics.csv`: (t, num_requests_running, num_requests_waiting)."""
    path = ROOT / arm / "vllm-metrics.csv"
    if not path.exists():
        return []
    with path.open() as handle:
        return [
            (when(row["iso_timestamp"]), float(row["running"]), float(row["waiting"]))
            for row in csv.DictReader(handle)
        ]


def gpu(arm: str) -> list[tuple[dt.datetime, float, float]]:
    """`gpu.csv`: (t, utilisation %, power W)."""
    path = ROOT / arm / "gpu.csv"
    if not path.exists():
        return []
    out = []
    with path.open() as handle:
        for row in csv.DictReader(handle):
            try:
                out.append(
                    (when(row["iso_timestamp"]), float(row["gpu_util_pct"]),
                     float(row["gpu_power_w"]))
                )
            except (TypeError, ValueError):
                continue
    return out


def hhmmss(moment: dt.datetime) -> str:
    return moment.strftime("%H:%M:%S.%f")[:-3]
