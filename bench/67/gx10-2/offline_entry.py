"""One bounded Task66 Phase-1 offline qualification entry."""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
EVIDENCE = HERE / "evidence"

TESTS = [
    "tests/contract/test_voice_protocol_v1.py::test_a_tts_clause_is_audio_start_then_pcm_then_one_audio_end",
    "tests/contract/test_voice_protocol_v1.py::test_clauses_are_synthesised_in_order_one_at_a_time",
    "tests/contract/test_voice_protocol_v1.py::test_tts_cancel_after_audio_start_yields_audio_cancelled",
    "tests/contract/test_voice_protocol_v1.py::test_tts_cancel_mid_driven_stream_is_audio_cancelled_and_no_audio_end",
    "tests/contract/test_voice_protocol_v1.py::test_a_mid_clause_failure_still_terminates_the_utterance",
    "tests/contract/test_voice_protocol_v1.py::test_the_terminal_run_state_ends_the_tts_stream",
    "tests/rules/test_decode_pacing.py::test_three_bursts_lose_and_duplicate_nothing",
    "tests/rules/test_decode_pacing.py::test_abort_mid_burst_ends_the_run_once",
    "tests/rules/test_decode_pacing.py::test_a_reply_shorter_than_a_clause_ends_normally",
    "tests/rules/test_tool_loop.py::test_the_tool_call_frame_precedes_the_post_tool_deltas",
    "tests/rules/test_tool_loop.py::test_a_tool_call_in_the_hold_mode_continuation_resumes_with_no_new_hold",
    "tests/rules/test_tool_loop.py::test_a_tool_that_reports_nothing_for_the_watchdogs_window_aborts_the_run",
    "tests/rules/test_tool_loop.py::test_a_slow_tool_speaks_its_placeholder_when_the_turn_said_nothing",
    "tests/body/test_shell_audio.py::test_a_barge_in_cancels_the_run_clears_the_queue_and_aborts_with_a_reason",
    "tests/body/test_shell_audio.py::test_the_resampler_carries_its_tail_across_chunks",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    sys.path.insert(0, str(HERE))
    from mock_tts_client import qualify as qualify_tts
    from sequence_oracle import qualification as qualify_sequences

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({
        "OPENBLAS_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
        "BRAIN_SPEECH_ONSET_PATH": "/dev/shm/task66-gx2-onset.json",
        "PERCEPTION_SEV_ONSET_PATH": "/dev/shm/task66-gx2-onset.json",
    })
    cmd = [str(ROOT / ".venv/bin/python"), "-m", "pytest", "-q", *TESTS]
    proc = subprocess.run(cmd, cwd=ROOT, env=env, text=True, capture_output=True, timeout=600)
    tts = asyncio.run(qualify_tts())
    sequences = qualify_sequences()
    report = {
        "status": "READY_FOR_REVIEW" if proc.returncode == 0 else "BLOCKED",
        "phase": "offline-preparation-only",
        "completed_utc": dt.datetime.now(dt.UTC).isoformat(),
        "source_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "live_calls": 0,
        "service_changes": 0,
        "pytest": {"command": cmd, "returncode": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
        "production_tts_client_mock_http": tts,
        "sequence_oracle": sequences,
        "coverage": [
            "short and multi-clause ordered delivery",
            "generation, TTS, and software-playback cancellation",
            "tool preamble, call, result, and post-tool continuation ordering",
            "terminal delivery, PCM16 framing, and parser carry",
        ],
        "facts": {"locker": 23, "owner": "Mira", "badge_oracle_used": False},
        "limitations": [
            "mock HTTP and synthetic PCM do not establish live TTS latency or acoustic quality",
            "actual audio-gap measurement is reserved for the reviewed Phase-2 window",
        ],
    }
    report["source_sha256"] = {
        name: sha(ROOT / path)
        for name, path in {
            "run_engine": "brain/src/brain/turn/engine.py",
            "voice_session": "brain/src/brain/gateway_voice/session.py",
            "tts_client": "brain/src/brain/gateway_voice/tts.py",
            "playback_parser": "body/src/body/shell/audio.py",
            "offline_entry": "bench/67/gx10-2/offline_entry.py",
            "sequence_oracle": "bench/67/gx10-2/sequence_oracle.py",
        }.items()
    }
    (EVIDENCE / "offline-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": report["status"], "pytest": proc.stdout.strip(), "tts": tts, "negative": sequences}))
    return 0 if report["status"] == "READY_FOR_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
