#!/usr/bin/env python3
"""bench/10/pi_summary.py -- the Pi's playback side of a task 10 measurement.

Part C.3 reports what the *gateway* did (the `turn_marks` ledger rows,
`bench/10/turn_chain.py`). Part D also needs what the *Pi* did with the audio:
"the Pi's per-utterance summary from its journal: first TTS request, first
audio, underrun count, `behind` percentage, total turn time". That number lives
in one line the robot's audio subprocess logs when a reply finishes:

    ws-speak summary seq=r0941a4448c2e-stream: wall=16.44s first_text_at=0ms
      spoken=136 chars underrun_chunks=0 buffered_at_end=0
      ws_arrival[chunks=114 slow=3 max_gap=1097ms behind=1946ms]

`seq` is the run id with `-stream` appended, which is the join key to the
gateway's rows. Task 09 read those lines with an ad-hoc script
(`bench/09/partD/parse_pi_log.py`) over a journal window pulled by hand; this
is the same parse, kept, given a CLI, and joined to the chain.

    # the whole thing, straight after a mic_feed.py run
    uv run python bench/10/pi_summary.py --chain bench/10/partC/c3/chain.json \
        --ssh pollen@10.0.0.43 --out bench/10/partC/c3/measure.md

    # a journal (or any log) already on disk
    uv run python bench/10/pi_summary.py --parse-file bench/09/partD/pi-journal-window-raw.txt

    # the parser's own regression: reproduce task 09's recorded numbers
    uv run python bench/10/pi_summary.py \
        --parse-file bench/09/partD/pi-journal-window-raw.txt \
        --reference bench/09/partD/06-pi-playback.txt

THE JOURNAL IS READ READ-ONLY AND NOTHING IS WRITTEN TO THE PI. The command is
the one task 09 recorded (`bench/09/partD/05-rollback.txt:237`,
`bench/10/partB/01-deploy-token.txt:281`):

    ssh pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service \
        -o short-iso --since '@<epoch>' --until '@<epoch>' --no-pager"

`@<epoch>` rather than a wall-clock string on purpose: the Pi runs in
Europe/London and the GX10 in UTC, and task 09 had to subtract an hour by hand
(`parse_pi_log.py`, "BST->UTC"). systemd.time accepts seconds since the epoch,
so the window is unambiguous. The **line** timestamps still need converting,
and that is done per line from the pair systemd itself prints: the `short-iso`
prefix carries the date and the UTC offset, the app's own timestamp carries the
milliseconds, so the offset is read off the line rather than assumed.

WHAT `behind` MEANS. It is the robot's own accounting of how far the arriving
WebSocket audio ran behind real-time playback over the whole reply, in
milliseconds; `underrun_chunks` is how many playback chunks it had nothing for.
Task 09's Part D read them as the evidence that "the TTS engine ran below real
time under that decode". They are the Part D outcome variable.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

DEFAULT_SSH = "pollen@10.0.0.43"
DEFAULT_UNIT = "reachy-mini-daemon.service"

#: The one line, and every field of it. Tolerant of a reordered or extended
#: tail (a `ws_arrival[...]` block that grows a key must not break the parse).
SUMMARY_RE = re.compile(
    r"ws-speak summary seq=(?P<seq>[\w.-]+?)(?:-stream)?: "
    r"wall=(?P<wall_s>[\d.]+)s "
    r"first_text_at=(?P<first_text_ms>\d+)ms "
    r"spoken=(?P<spoken_chars>\d+) chars "
    r"underrun_chunks=(?P<underrun_chunks>\d+) "
    r"buffered_at_end=(?P<buffered_at_end>\d+)"
    r"(?:.*?chunks=(?P<chunks>\d+))?"
    r"(?:.*?slow=(?P<slow>\d+))?"
    r"(?:.*?max_gap=(?P<max_gap_ms>\d+)ms)?"
    r"(?:.*?behind=(?P<behind_ms>\d+)ms)?"
)

#: `journalctl -o short-iso` writes `2026-09-06T08:14:56+01:00` first; the app
#: writes its own `08:14:56.280` inside the message. Both are on every line.
PREFIX_RE = re.compile(r"^(?P<prefix>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?P<off>[+-]\d\d:\d\d|Z))\b")
INNER_RE = re.compile(r"\b(?P<hms>\d\d:\d\d:\d\d\.\d{3})\b")

INT_FIELDS = (
    "first_text_ms", "spoken_chars", "underrun_chunks", "buffered_at_end",
    "chunks", "slow", "max_gap_ms", "behind_ms",
)


# ---------------------------------------------------------------- utilities


def parse_iso(text: str | None) -> float | None:
    if not text:
        return None
    value = str(text).strip().replace("Z", "+00:00")
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.timestamp()


def fmt_utc(epoch: float | None) -> str:
    if epoch is None:
        return "-"
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%H:%M:%S.%f")[:-3]


def pct(values, q: float):
    """Nearest rank -- the rule `bench/09` and `turn_chain.py` both report."""
    ordered = sorted(v for v in values if v is not None)
    if not ordered:
        return None
    rank = max(1, min(len(ordered), int(round(q * len(ordered) + 0.5))))
    return ordered[rank - 1]


def secs(ms) -> str:
    return "-" if ms is None else f"{float(ms) / 1000.0:.3f}"


# ------------------------------------------------------------- the Pi's side


def line_time(line: str) -> float | None:
    """The line's own timestamp, UTC, milliseconds, from the two it carries.

    The `short-iso` prefix has the date and the offset but only whole seconds;
    the app's inner stamp has the milliseconds but no date and no zone. Take
    the date and offset from the prefix and the time of day from the inner
    stamp, and let a wrap across midnight move the date.
    """
    head = PREFIX_RE.match(line)
    if head is None:
        return None
    prefix = head.group("prefix").replace("Z", "+00:00")
    try:
        base = datetime.fromisoformat(prefix)
    except ValueError:
        return None
    inner = INNER_RE.search(line, head.end())
    if inner is None:
        return base.timestamp()
    hh, mm, rest = inner.group("hms").split(":")
    ss, _, milli = rest.partition(".")
    stamp = base.replace(
        hour=int(hh), minute=int(mm), second=int(ss), microsecond=int(milli) * 1000
    )
    drift = (stamp - base).total_seconds()
    if drift > 43200:
        stamp -= timedelta(days=1)
    elif drift < -43200:
        stamp += timedelta(days=1)
    return stamp.timestamp()


def parse_journal(text: str) -> list[dict]:
    """Every `ws-speak summary` line, newest last, one dict each."""
    rows: list[dict] = []
    for line in text.splitlines():
        match = SUMMARY_RE.search(line)
        if match is None:
            continue
        row: dict = {"run_id": match.group("seq")}
        row["wall_s"] = float(match.group("wall_s"))
        for field in INT_FIELDS:
            value = match.group(field)
            row[field] = int(value) if value is not None else None
        end = line_time(line)
        row["end_utc"] = end
        row["start_utc"] = None if end is None else end - row["wall_s"]
        rows.append(row)
    return rows


#: A secret carried in a URL query string, as the Pi's own logs carry it. The
#: voice client logs the URL it dialled -- `cortex STT WS connected
#: (ws://10.0.0.42:18800/v1/realtime?token=...)` -- so a journal pulled by
#: `--ssh` contains the token in clear. Task 11 Part F found one such line in
#: an arm's `pi-journal.txt` and masked it by hand after the fact; this masks
#: it at capture time, before anything is written to disk, which is the only
#: place it can be done reliably.
SECRET_QUERY_RE = re.compile(
    r"(?i)([?&](?:token|access[-_]?token|api[-_]?key|apikey|key|secret|password|auth)=)"
    r"([^\s&\"'>)\]]+)"
)


def mask_secrets(text: str) -> tuple[str, int]:
    """Replace every URL query secret in `text`. Returns (masked, how many)."""
    masked, n = SECRET_QUERY_RE.subn(r"\1<REDACTED>", text)
    return masked, n


def fetch_journal(
    ssh: str, unit: str, since: float | None, until: float | None, extra: list[str]
) -> tuple[str, str]:
    """`journalctl` over SSH, read-only. Returns (masked text, the command as run).

    The text is passed through `mask_secrets` before it is returned, so no
    caller can write an unmasked journal to disk.
    """
    parts = ["journalctl", "-u", unit, "-o", "short-iso", "--no-pager"]
    if since is not None:
        parts += ["--since", f"'@{int(math.floor(since))}'"]
    if until is not None:
        parts += ["--until", f"'@{int(math.ceil(until))}'"]
    parts += extra
    remote = " ".join(parts)
    argv = ["ssh", "-o", "BatchMode=yes", ssh, remote]
    proc = subprocess.run(argv, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"ssh failed ({proc.returncode}): {proc.stderr.strip()}")
    text, hits = mask_secrets(proc.stdout)
    if hits:
        print(f"masked {hits} URL query secret(s) in the journal before writing it",
              file=sys.stderr)
    return text, "$ " + " ".join(argv[:-1]) + f' "{remote}"   # read-only'


# ---------------------------------------------------------- the gateway side


def split_rows(chain_rows: list[dict]) -> dict[str, dict]:
    """Group `turn_chain.py --json` rows by run id into mic / drive / driven.

    Three shapes reach this, and the join has to survive all three:

    * **one row per turn** -- a `?drive=1` socket that also spoke (the default
      `mic_feed.py` run). `drive` is set, `driven` is not, and its own chain is
      already end-of-speech to first audio.
    * **two rows** -- the deployed topology: a microphone row anchored on
      `speech_end` with no audio, and the Pi's `driven` row anchored on
      `attach`. The driven row's `eos_to_*` columns are measured from *attach*,
      not from end of speech, so the cross-row arithmetic below is the only
      correct reading of "end of speech to first audio".
    * **a driven row alone** -- the microphone row was lost or its socket
      carried no turn. Reported, and excluded from the end-of-speech
      percentiles rather than silently anchored on the wrong instant.
    """
    by_run: dict[str, dict] = {}
    for row in chain_rows:
        run = row.get("run_id")
        if not run:
            continue
        slot = by_run.setdefault(run, {"run_id": run, "driven": None, "drive": None})
        if row.get("driven"):
            slot["driven"] = row
        else:
            slot["drive"] = row
    return by_run


def join_turn(slot: dict) -> dict:
    """One turn's numbers, in seconds, with end of speech as the origin."""
    drive, driven = slot.get("drive"), slot.get("driven")
    eos = parse_iso((drive or {}).get("eos_ts")) if drive else None
    anchor = (drive or {}).get("anchor")
    out = {
        "run_id": slot["run_id"],
        "eos_ts": (drive or {}).get("eos_ts"),
        "anchor": anchor,
        "chars": (drive or driven or {}).get("chars"),
        "eos_to_final_ms": (drive or {}).get("to_final"),
        "final_to_send_ms": (drive or {}).get("to_send"),
        "ttft_ms": (drive or {}).get("to_ttft"),
        "pcm_s": (driven or drive or {}).get("pcm_s"),
        "audio_ms": (driven or drive or {}).get("audio_ms"),
        "speaker": "driven" if driven else ("drive" if drive else None),
    }
    if driven is not None:
        attach = parse_iso(driven.get("eos_ts"))
        for key, column in (("eos_to_tts_req_ms", "to_tts_req"), ("eos_to_audio_ms", "to_audio")):
            value = driven.get(column)
            if eos is None or attach is None or value is None:
                out[key] = None
            else:
                out[key] = round((attach - eos) * 1000.0 + float(value), 3)
        out["ttft_ms"] = out["ttft_ms"] if out["ttft_ms"] is not None else None
    elif drive is not None:
        out["eos_to_tts_req_ms"] = drive.get("to_tts_req")
        out["eos_to_audio_ms"] = drive.get("to_audio")
    else:
        out["eos_to_tts_req_ms"] = out["eos_to_audio_ms"] = None
    # The gateway socket's own speech, kept apart from the Pi's: under
    # `drive=1` without `--close-at-final` the gateway synthesised the reply a
    # second time down the harness's socket, and that is a different number.
    if drive is not None and driven is not None:
        out["gateway_eos_to_tts_req_ms"] = drive.get("to_tts_req")
        out["gateway_eos_to_audio_ms"] = drive.get("to_audio")
    return out


# ----------------------------------------------------------------- rendering


TASK09 = {"tts_req_s": 2.07, "audio_s": 5.03}


def table(headers: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        out.append("| " + " | ".join(row) + " |")
    return "\n".join(out)


def write_measure(
    path: pathlib.Path | None,
    *,
    chain_rows: list[dict],
    pi_rows: list[dict],
    label: str = "",
    source: str = "",
    journal_cmd: str = "",
) -> str:
    by_run = split_rows(chain_rows)
    turns = [join_turn(slot) for slot in by_run.values()]
    turns.sort(key=lambda t: t.get("eos_ts") or "")
    pi_by_run = {row["run_id"]: row for row in pi_rows}

    lines: list[str] = []
    lines.append(f"# Task 10 measurement: {label or 'unlabelled'}")
    lines.append("")
    lines.append(f"Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}.")
    if source:
        lines.append(f"Chain source: `{source}`.")
    if journal_cmd:
        lines.append("")
        lines.append("```")
        lines.append(journal_cmd)
        lines.append("```")
    lines.append("")
    lines.append(f"{len(turns)} turn(s) with a run id; "
                 f"{sum(1 for t in turns if t['speaker'] == 'driven')} spoken by the Pi's "
                 f"driven socket, {sum(1 for t in turns if t['speaker'] == 'drive')} by the "
                 "gateway's own drive socket.")
    anchors = sorted({t["anchor"] for t in turns if t.get("anchor")})
    if anchors:
        lines.append("")
        lines.append(f"End-of-speech anchor(s): {', '.join(anchors)}."
                     + ("  `commit` is end of speech PLUS the ~0.35 s VAD hold, so those rows "
                        "are short by it and are not one population with `speech_end`."
                        if "commit" in anchors else ""))

    lines.append("")
    lines.append("## The chain, per turn (seconds from end of speech)")
    lines.append("")
    lines.append(table(
        ["run", "eos (UTC)", "anchor", "chars", "eos>final", "final>send",
         "send>delta (TTFT)", "eos>tts req", "eos>audio", "audio", "pcm s", "speaker"],
        [[
            t["run_id"],
            (t["eos_ts"] or "-")[11:23],
            t.get("anchor") or "-",
            str(t.get("chars") or "-"),
            secs(t.get("eos_to_final_ms")),
            secs(t.get("final_to_send_ms")),
            secs(t.get("ttft_ms")),
            secs(t.get("eos_to_tts_req_ms")),
            secs(t.get("eos_to_audio_ms")),
            secs(t.get("audio_ms")),
            "-" if t.get("pcm_s") is None else f"{float(t['pcm_s']):.2f}",
            t.get("speaker") or "-",
        ] for t in turns],
    ))

    lines.append("")
    lines.append("## Against task 09 (p50 / p95, nearest rank)")
    lines.append("")
    spans = [
        ("eos -> first TTS request", "eos_to_tts_req_ms", TASK09["tts_req_s"]),
        ("eos -> first audio sent", "eos_to_audio_ms", TASK09["audio_s"]),
        ("eos -> final", "eos_to_final_ms", None),
        ("send -> first delta (TTFT)", "ttft_ms", None),
        ("first audio -> last audio", "audio_ms", None),
    ]
    rows = []
    for name, key, ref in spans:
        values = [t[key] for t in turns if t.get(key) is not None]
        rows.append([
            name, str(len(values)),
            secs(pct(values, 0.50)), secs(pct(values, 0.95)),
            secs(min(values) if values else None), secs(max(values) if values else None),
            "-" if ref is None else f"{ref:.2f}",
        ])
    lines.append(table(["span", "n", "p50 s", "p95 s", "min", "max", "task 09 s"], rows))

    gateway = [t for t in turns if t.get("gateway_eos_to_audio_ms") is not None]
    if gateway:
        lines.append("")
        lines.append("### The gateway socket's own duplicate speech")
        lines.append("")
        lines.append(
            "These turns had both a `drive` row and a `driven` row, which means the "
            "harness socket was speaking the same reply the Pi was speaking "
            "(`mic_feed.py`'s docstring, \"WHY `?drive=1`, AND WHAT IT COSTS\"). "
            "Every number above was measured under that doubled TTS load."
        )
        lines.append("")
        lines.append(table(
            ["span", "n", "p50 s", "p95 s"],
            [[
                name, str(len([t[key] for t in gateway if t.get(key) is not None])),
                secs(pct([t.get(key) for t in gateway], 0.50)),
                secs(pct([t.get(key) for t in gateway], 0.95)),
            ] for name, key in (
                ("gateway eos -> first TTS request", "gateway_eos_to_tts_req_ms"),
                ("gateway eos -> first audio sent", "gateway_eos_to_audio_ms"),
            )],
        ))

    lines.append("")
    lines.append("## The Pi's playback (`ws-speak summary`)")
    lines.append("")
    if not pi_rows:
        lines.append("_No journal read. Re-run `pi_summary.py --ssh <host>` with the same "
                     "`--chain` to fill this in._")
    else:
        matched = [row for row in pi_rows if row["run_id"] in by_run]
        lines.append(table(
            ["run", "end (UTC)", "wall s", "spoken", "underruns", "behind ms",
             "chunks", "slow", "max gap ms", "buffered at end", "in chain"],
            [[
                row["run_id"], fmt_utc(row.get("end_utc")), f"{row['wall_s']:.2f}",
                str(row.get("spoken_chars")), str(row.get("underrun_chunks")),
                str(row.get("behind_ms")), str(row.get("chunks")), str(row.get("slow")),
                str(row.get("max_gap_ms")), str(row.get("buffered_at_end")),
                "yes" if row["run_id"] in by_run else "no",
            ] for row in pi_rows],
        ))
        lines.append("")
        for name, key in (("underrun_chunks", "underrun_chunks"), ("behind_ms", "behind_ms"),
                          ("wall_s", "wall_s"), ("chunks", "chunks"), ("slow", "slow")):
            values = [row.get(key) for row in matched if row.get(key) is not None]
            if not values:
                continue
            lines.append(f"- **{name}** over the {len(values)} joined turns: "
                         f"total {sum(values):g}, p50 {pct(values, 0.50):g}, "
                         f"p95 {pct(values, 0.95):g}, max {max(values):g}")
        lines.append("")
        lines.append("### Joined")
        lines.append("")
        lines.append(table(
            ["run", "eos>tts req s", "eos>audio s", "audio s", "Pi wall s",
             "underruns", "behind ms", "slow/chunks"],
            [[
                t["run_id"], secs(t.get("eos_to_tts_req_ms")), secs(t.get("eos_to_audio_ms")),
                secs(t.get("audio_ms")),
                f"{pi_by_run[t['run_id']]['wall_s']:.2f}" if t["run_id"] in pi_by_run else "-",
                str(pi_by_run.get(t["run_id"], {}).get("underrun_chunks", "-")),
                str(pi_by_run.get(t["run_id"], {}).get("behind_ms", "-")),
                (f"{pi_by_run[t['run_id']].get('slow')}/"
                 f"{pi_by_run[t['run_id']].get('chunks')}")
                if t["run_id"] in pi_by_run else "-",
            ] for t in turns],
        ))
    text = "\n".join(lines) + "\n"
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return text


# ------------------------------------------------------------ the self-check

#: `bench/09/partD/06-pi-playback.txt`'s "PI SUMMARIES" block: the end time and
#: `parse_pi_log.py`'s ten regex groups as a Python tuple repr.
REFERENCE_RE = re.compile(r"^(\d\d:\d\d:\d\d\.\d{3}) \((.*)\)\s*$")
REFERENCE_FIELDS = (
    "run_id", "wall_s", "first_text_ms", "spoken_chars", "underrun_chunks",
    "buffered_at_end", "chunks", "slow", "max_gap_ms", "behind_ms",
)


def read_reference(path: pathlib.Path) -> list[dict]:
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = REFERENCE_RE.match(line.strip())
        if match is None:
            continue
        values = [v.strip().strip("'\"") for v in match.group(2).split(",")]
        if len(values) != len(REFERENCE_FIELDS):
            continue
        row = dict(zip(REFERENCE_FIELDS, values, strict=True))
        row["end_hms"] = match.group(1)
        rows.append(row)
    return rows


def self_check(parsed: list[dict], reference: list[dict]) -> int:
    """Every reference row must be reproduced field for field by the parser."""
    by_run = {row["run_id"]: row for row in parsed}
    failures = 0
    print(f"{'run':<16}{'result':<8}detail")
    for ref in reference:
        got = by_run.get(ref["run_id"])
        if got is None:
            print(f"{ref['run_id']:<16}{'MISSING':<8}not in the parsed journal")
            failures += 1
            continue
        bad = []
        if abs(got["wall_s"] - float(ref["wall_s"])) > 1e-9:
            bad.append(f"wall_s {got['wall_s']} != {ref['wall_s']}")
        for field in REFERENCE_FIELDS[2:]:
            if got.get(field) != int(ref[field]):
                bad.append(f"{field} {got.get(field)} != {ref[field]}")
        end = fmt_utc(got.get("end_utc"))
        if end != ref["end_hms"]:
            bad.append(f"end {end} != {ref['end_hms']} UTC")
        if bad:
            print(f"{ref['run_id']:<16}{'FAIL':<8}{'; '.join(bad)}")
            failures += 1
        else:
            print(f"{ref['run_id']:<16}{'ok':<8}"
                  f"wall={got['wall_s']}s underruns={got['underrun_chunks']} "
                  f"behind={got['behind_ms']}ms chunks={got['chunks']} "
                  f"spoken={got['spoken_chars']} end={end}Z")
    print()
    print(f"{len(reference) - failures}/{len(reference)} reference rows reproduced")
    return 1 if failures else 0


# ------------------------------------------------------------------- the CLI


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--chain", help="turn_chain.py --json output for the run")
    parser.add_argument("--out", help="write measure.md here")
    parser.add_argument("--label", default="")
    parser.add_argument("--ssh", nargs="?", const=DEFAULT_SSH,
                        help=f"read the Pi journal over SSH (default host {DEFAULT_SSH})")
    parser.add_argument("--unit", default=DEFAULT_UNIT)
    parser.add_argument("--since", help="ISO time or @epoch; default: the first turn - 60 s")
    parser.add_argument("--until", help="ISO time or @epoch; default: the last turn + 120 s")
    parser.add_argument("--journal-out", help="save the raw journal text here")
    parser.add_argument("--parse-file", help="parse this file instead of dialling the Pi")
    parser.add_argument("--reference", help="check the parse against a task 09 "
                                            "06-pi-playback.txt style file and exit")
    args = parser.parse_args(argv)

    chain_rows: list[dict] = []
    if args.chain:
        chain_rows = json.loads(pathlib.Path(args.chain).read_text(encoding="utf-8") or "[]")

    journal_cmd = ""
    text = ""
    if args.parse_file:
        text = pathlib.Path(args.parse_file).read_text(encoding="utf-8", errors="replace")
        journal_cmd = f"# parsed from {args.parse_file}"
    elif args.ssh:
        since = _window(args.since, chain_rows, first=True)
        until = _window(args.until, chain_rows, first=False)
        text, journal_cmd = fetch_journal(args.ssh, args.unit, since, until, [])
        if args.journal_out:
            pathlib.Path(args.journal_out).write_text(text, encoding="utf-8")

    pi_rows = parse_journal(text) if text else []

    if args.reference:
        if not pi_rows:
            print("--reference needs a parsed journal (--parse-file or --ssh)", file=sys.stderr)
            return 2
        return self_check(pi_rows, read_reference(pathlib.Path(args.reference)))

    if not args.out:
        # No destination: print what was parsed, which is what `--parse-file`
        # on its own is for.
        print(f"{len(pi_rows)} ws-speak summary line(s)")
        for row in pi_rows:
            print(f"  {row['run_id']:<16} end={fmt_utc(row.get('end_utc'))} "
                  f"wall={row['wall_s']:.2f}s spoken={row['spoken_chars']} "
                  f"underruns={row['underrun_chunks']} behind={row['behind_ms']}ms "
                  f"chunks={row['chunks']} slow={row['slow']} "
                  f"max_gap={row['max_gap_ms']}ms")
        if chain_rows:
            print()
            print(write_measure(None, chain_rows=chain_rows, pi_rows=pi_rows,
                                label=args.label, source=args.chain or "",
                                journal_cmd=journal_cmd), end="")
        return 0

    write_measure(
        pathlib.Path(args.out), chain_rows=chain_rows, pi_rows=pi_rows,
        label=args.label, source=args.chain or "", journal_cmd=journal_cmd,
    )
    print(f"wrote {args.out}  ({len(chain_rows)} chain rows, {len(pi_rows)} Pi summaries)")
    return 0


def _window(value: str | None, chain_rows: list[dict], *, first: bool) -> float | None:
    """The journal window: given, or derived from the chain's own timestamps."""
    if value:
        if value.startswith("@"):
            return float(value[1:])
        return parse_iso(value)
    stamps = [parse_iso(row.get("eos_ts")) for row in chain_rows]
    stamps = [s for s in stamps if s is not None]
    if not stamps:
        return None
    return min(stamps) - 60.0 if first else max(stamps) + 120.0


if __name__ == "__main__":
    raise SystemExit(main())
