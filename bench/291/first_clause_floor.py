#!/usr/bin/env python3
"""Brief 291 step 1: the first-clause floor AS THE LIVE CHILD RUNS IT.

The presence of an env NAME is not the knob's value, and a default returned in
place of a reading is a valid value that parses -- so the resolved character
count here is produced by driving the PRODUCTION parser
(`brain.turn.pacing.PacingConfig.from_env`) with the child's own values, never
by re-doing the arithmetic.

The child's environ is read by a NON-EXECUTING parser, ONE NAME at a time,
from an explicit list of the pacing names `from_env` reads. Nothing else in
the environ is touched and no value outside that list is read or printed.
"""
from __future__ import annotations

import argparse
import sys

#: Exactly the names `PacingConfig.from_env` consults for the first-clause
#: floor. None of them is a secret; every other name in the environ is never
#: read by this tool.
NAMES = (
    "BRAIN_DECODE_PACING",
    "BRAIN_FIRST_CLAUSE_MIN_S",
    "BRAIN_FIRST_CLAUSE_AUDIO_MS_FIXED",
    "BRAIN_FIRST_CLAUSE_AUDIO_MS_PER_CHAR",
    "BRAIN_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL",
    "BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS",
)


def read_one(pid: str, name: str) -> str | None:
    with open(f"/proc/{pid}/environ", "rb") as fh:
        raw = fh.read()
    for item in raw.split(b"\0"):
        if not item:
            continue
        k, _, v = item.partition(b"=")
        if k.decode("utf-8", "replace") == name:
            return v.decode("utf-8", "replace")
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", required=True, help="the brain's CHILD pid, not the uv wrapper")
    ap.add_argument("--worktree", required=True)
    a = ap.parse_args()

    from brain.turn import pacing

    assert pacing.__file__.startswith(a.worktree.rstrip("/") + "/"), (
        f"brain.turn.pacing is {pacing.__file__}, not inside {a.worktree}")
    print(f"brain.turn.pacing.__file__ = {pacing.__file__}")

    env: dict[str, str] = {}
    for name in NAMES:
        v = read_one(a.pid, name)
        print(f"  {name}: {'PRESENT value=' + repr(v) if v is not None else 'ABSENT (parser default)'}")
        if v is not None:
            env[name] = v

    cfg = pacing.PacingConfig.from_env(env)
    print(f"mode                         = {cfg.mode}")
    print(f"hold                         = {cfg.hold}")
    print(f"first_clause_min_s           = {cfg.first_clause_min_s}")
    print(f"first_clause_audio_ms_fixed  = {cfg.first_clause_audio_ms_fixed}")
    print(f"first_clause_audio_ms_per_char = {cfg.first_clause_audio_ms_per_char}")
    print(f"first_clause_audio_ms_p5_residual = {cfg.first_clause_audio_ms_p5_residual}")
    print(f"RESOLVED first_clause_min_chars = {cfg.first_clause_min_chars}")
    sess = pacing.FIRST_CUT_MIN_CHARS if hasattr(pacing, "FIRST_CUT_MIN_CHARS") else 0
    print(f"first_cut_min_chars(driven=True, session={sess}) = "
          f"{cfg.first_cut_min_chars(sess, driven=True)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
