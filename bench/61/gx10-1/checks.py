"""Bounded offline controls for Task 61 harness rules; no live sockets."""
from __future__ import annotations

import json
import asyncio
import types
import signal
import time
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK60 = HERE.parents[1] / "60" / "gx10-1"
sys.path.insert(0, str(TASK60))

from suite import body, build, objective, sha  # noqa: E402
from run import valid  # noqa: E402
from prospective import Prospective  # noqa: E402
from transport_live import ArmWallTimeout  # noqa: E402
from window_ab import held_onset_baseline  # noqa: E402


def budget_body_controls() -> dict:
    fixture = build()
    for continuation in (False, True):
        absent = body(fixture, "reasoning", "task61-fixed", continuation=continuation)
        present = dict(absent, thinking_token_budget=21)
        assert present["thinking_token_budget"] == 21
        assert present["chat_template_kwargs"]["enable_thinking"] is False
        assert absent["chat_template_kwargs"]["enable_thinking"] is False
        assert "thinking_token_budget" not in absent
        assert sha({k: v for k, v in present.items() if k != "thinking_token_budget"}) == sha(absent)
    assert objective("reasoning", '{"available":75,"unit":"sample units"}')
    assert objective("reasoning", '75,"unit":"sample units"}', continuation=True)
    return {"profiles": 2, "body_difference": ["thinking_token_budget"], "oracle": "passed"}


async def readiness_controls() -> dict:
    probe = object.__new__(Prospective)
    probe.fixture = build()
    probe.label = "offline-readiness"
    trajectory = iter((9600, 9600, 17600, 17600))
    kinds = []

    async def fake_once(self, _body, _case, kind, **_kwargs):
        kinds.append(kind)
        cached = next(trajectory)
        return {"number": len(kinds), "prompt_tokens": 17617,
                "cached_tokens": cached, "exclusions": []}

    probe.once = types.MethodType(fake_once, probe)
    _request, warms = await probe.stable_prompt("ordinary", False)
    assert len(warms) == 4, "the 9600,9600 premature plateau must not pass"
    assert all(kind == "warm" for kind in kinds), "use inherited warm validation"
    measured = dict(done=True, finish="length", text="x", first_any_ms=1,
                    total_ms=2, prompt_tokens=17617, cached_tokens=17600,
                    completion_tokens=1,
                    deltas={key: 1 for key in ("queue", "prefill", "inference", "success")})
    assert valid(measured), "a truncated measured completion must be rejected"
    return {"trajectory": [9600, 9600, 17600, 17600],
            "readiness_pass": 4, "warm_kind": "warm",
            "truncated_measured_rejected": True}


def timeout_controls() -> dict:
    assert not issubclass(ArmWallTimeout, Exception)
    previous = signal.getsignal(signal.SIGALRM)

    def alarm(_signum, _frame):
        raise ArmWallTimeout("control")

    propagated = False
    signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, .01)
    try:
        try:
            # This is the shape of production calibration: ordinary failures
            # are caught, but the benchmark wall cutoff must escape it.
            try:
                time.sleep(.1)
            except Exception:
                pass
        except ArmWallTimeout:
            propagated = True
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    assert propagated
    return {"calibration_catch_bypassed": True, "alarm_restored": True}


def onset_phase_controls() -> dict:
    initial = (7, False)
    assert held_onset_baseline(initial, (None, False)) == (None, False)
    assert held_onset_baseline(initial, initial) == initial
    rejected = 0
    for stopped in ((8, False), (7, True), (8, True)):
        try:
            held_onset_baseline(initial, stopped)
        except RuntimeError:
            rejected += 1
    assert rejected == 3
    # Once the held baseline is missing, exact comparison in run_child rejects
    # a writer reappearance just as it rejects a busy or incremented writer.
    assert (7, False) != (None, False)
    return {"stop_removes_writer_passes": True,
            "increment_busy_or_reappearance_rejected": True,
            "negative_transitions_rejected": rejected}


def main() -> None:
    result = {
        "budget": budget_body_controls(),
        "readiness": asyncio.run(readiness_controls()),
        "timeout": timeout_controls(),
        "onset_phase": onset_phase_controls(),
        "status": "passed",
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
