#!/usr/bin/env python3
"""bench/12/partE/joined_rows.py -- the `### Joined` section, from the store alone.

`bench/10/pi_summary.py` writes `measure.md`'s `### Joined` table only when it
has the Pi's journal (`--ssh`), because three of its eight columns -- Pi wall,
underruns and `behind` -- come from the Pi's own `ws-speak summary` line.
`bench/11/partF/arm_summary.py` then parses that table for `eos > tts req`,
`eos > audio` and `audio`, which do **not** come from the journal at all:
`pi_summary.join_turn` derives them from the two `turn_marks` rows the *brain*
wrote (the mic socket's, anchored on `speech_end`, and the Pi's driven socket's,
anchored on `attach`).

This session's hard rule is that nothing reaches the robot beyond `mic_feed`'s
turns on the brain's WebSocket and the camera tool's own frame GET, so **no
journal was pulled** and `pi_summary.py` ran without `--ssh`. This writes the
same `### Joined` table from the chain alone, with the three journal-only
columns left as `-`, and appends it to `measure.md` so `arm_summary.py` parses
it unchanged. It imports `split_rows` and `join_turn` from `pi_summary.py`
rather than restating them, so the arithmetic is literally the same function.
`### Joined` is written **last** on purpose: `arm_summary.py` parses every
`| r...` line after that heading, so any table below it would be read as more
Joined rows.

    uv run python bench/12/partE/joined_rows.py <arm-dir>

The cost is recorded, not hidden: underruns and `behind %` are blank for this
arm, and every comparison against task 11 that uses them says so.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "10"))
import pi_summary  # noqa: E402


def secs(ms):
    return "-" if ms is None else f"{float(ms) / 1000.0:.3f}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("arm_dir")
    ap.add_argument("--append", action="store_true",
                    help="append the section to <arm-dir>/measure.md")
    a = ap.parse_args()
    d = pathlib.Path(a.arm_dir)
    chain = json.loads((d / "chain.json").read_text())
    by_run = pi_summary.split_rows(chain)
    turns = [pi_summary.join_turn(slot) for slot in by_run.values()]
    turns.sort(key=lambda t: t.get("eos_ts") or "")

    lines = [
        "",
        "### The gateway socket's own rows (`?speak=0`: it sent no audio)",
        "",
        pi_summary.table(
            ["run", "speaker", "anchor", "chars", "eos>final ms", "ttft ms", "pcm s"],
            [[t["run_id"], str(t.get("speaker")), str(t.get("anchor")),
              str(t.get("chars")), str(t.get("eos_to_final_ms")),
              str(t.get("ttft_ms")), str(t.get("pcm_s"))] for t in turns],
        ),
        "",
        "### Joined",
        "",
        "_Built by `bench/12/partE/joined_rows.py` from the chain alone: no Pi "
        "journal was read this session, so `Pi wall s`, `underruns` and "
        "`behind ms` are `-`. The other five columns are "
        "`pi_summary.join_turn`'s own, unchanged._",
        "",
        pi_summary.table(
            ["run", "eos>tts req s", "eos>audio s", "audio s", "Pi wall s",
             "underruns", "behind ms", "slow/chunks"],
            [[t["run_id"], secs(t.get("eos_to_tts_req_ms")),
              secs(t.get("eos_to_audio_ms")), secs(t.get("audio_ms")),
              "-", "-", "-", "-"] for t in turns],
        ),
        "",
    ]
    text = "\n".join(lines)
    print(text)
    if a.append:
        path = d / "measure.md"
        path.write_text(path.read_text() + text, encoding="utf-8")
        print(f"appended to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
