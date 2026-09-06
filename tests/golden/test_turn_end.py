"""Golden: the turn-end paths, and the min-turn guard underneath them.

Ported from RRRobot `cortex/tests/test_turn_detector.py` at commit `fae7481`.

**Location note.** The task brief says the model-free golden suites live in
RRRobot's `brain/tests/`. The turn-end paths and the substitution table do
not: at `fae7481` `brain/tests/` is `golden/` plus one live integration file,
and the endpointer is `cortex/tests/test_turn_detector.py`, the substitution
table `cortex/tests/test_substitutions.py`. Both are carried anyway, because
`REWRITE-PLAN.md` 6.2 folds the cortex gateway into this brain
(`brain/gateway_voice/`) and Phase 0 says "port the model-free golden tests"
without naming a directory. `bench/13/golden/inventory.tsv` inventories both
trees and marks which is which.

Disposition of the source file: 8 tests -- 6 carried, 2 re-derived, 0 dropped.

`SilenceEndpointer.complete(audio, engine_eou)` became
`brain.gateway_voice.turn_end.complete(voiced_s, engine_eou, min_turn_s)`:
`docs/rules/voice-gateway.md` section 1 carries the rule, and the argument is
voiced seconds rather than a numpy array because the VAD already counts them
(`brain/gateway_voice/turn_end.py:178-181`, "`turn_detector.py:46-55`, the
`SilenceEndpointer`, verbatim"). The factory (`make_endpointer`) is gone with
the "kinds" it chose between, so its two tests are re-derived onto the
defaults it existed to thread.

`tests/rules/test_turn_end.py` walks all six paths; this file is the guard
itself, which is what the RRRobot file tested.
"""

from __future__ import annotations

import pytest
from brain.gateway_voice.turn_end import (
    TURN_MAX_PARTIAL_STALL_S,
    TURN_MAX_SILENCE_S,
    TURN_MAX_SPEECH_S,
    VAD_MIN_SILENCE_S,
    VAD_MIN_SPEECH_S,
    VAD_MIN_TURN_S,
    NoHallucinationFilter,
    NoLearnedEou,
    TurnEndpointer,
    complete,
)

pytestmark = pytest.mark.asyncio


async def test_short_turn_without_eou_is_held():
    """CARRIED from `test_turn_detector.py::test_short_turn_without_eou_is_held`.

    0.30 s fragment + no engine EOU -> not complete -> the gateway arms the
    fallback and keeps listening, so the following words join the SAME turn
    instead of orphaning the leading word.
    """
    assert complete(0.30, engine_eou=False, min_turn_s=0.45) == (False, 0.6)


async def test_short_turn_with_eou_completes():
    """CARRIED from `test_turn_detector.py::test_short_turn_with_eou_completes`.

    The engine's learned EOU is authoritative -- a genuinely complete short
    utterance ("Yes.") ends immediately and is NOT delayed by the guard.
    """
    assert complete(0.30, engine_eou=True, min_turn_s=0.45) == (True, 0.9)


async def test_long_turn_completes_on_silence():
    """CARRIED from `test_turn_detector.py::test_long_turn_completes_on_silence`."""
    done, conf = complete(0.80, engine_eou=False, min_turn_s=0.45)
    assert done is True and conf == 0.6


async def test_boundary_at_min_turn_completes():
    """CARRIED from `test_turn_detector.py::test_boundary_at_min_turn_completes`.

    Exactly `min_turn_s` of audio clears the strict `< min_turn` check.
    """
    assert complete(0.45, engine_eou=False, min_turn_s=0.45)[0] is True


async def test_zero_min_turn_disables_guard():
    """CARRIED from `test_turn_detector.py::test_zero_min_turn_disables_guard`.

    `VAD_MIN_TURN_S = 0` restores the old constant-True behaviour.
    """
    assert complete(0.05, engine_eou=False, min_turn_s=0.0)[0] is True


async def test_empty_audio_is_held():
    """CARRIED from `test_turn_detector.py::test_empty_audio_is_held`."""
    assert complete(0.0, engine_eou=False, min_turn_s=0.45)[0] is False


async def test_the_default_min_turn_guards_short_fragments():
    """RE-DERIVED from `test_turn_detector.py::test_factory_threads_min_turn` and
    `::test_factory_default_silence_has_guard`.

    Decision: `REWRITE-PLAN.md` 6.2 keeps one endpointer rather than a family
    behind a `kind` string, so `make_endpointer("silence", ...)` has no
    successor to thread a value through. What the two factory tests actually
    pinned is that the default `min_turn_s` is the guard's value and that it
    holds a 0.30 s fragment, which is asserted here on the default itself
    (`docs/rules/voice-gateway.md` section 1, `VAD_MIN_TURN_S` 0.45).
    """
    assert VAD_MIN_TURN_S == 0.45
    assert complete(0.30, engine_eou=False)[0] is False
    assert complete(0.80, engine_eou=False)[0] is True


async def test_the_endpointer_uses_the_same_guard():
    """CARRIED wiring assertion from `test_turn_detector.py::test_factory_threads_min_turn`.

    The guard is not a loose function: the endpointer the gateway builds holds
    a sub-`min_turn` turn on the VAD path, which is what
    `docs/rules/voice-gateway.md` section 1 path 1 says it does.
    """
    endpointer = TurnEndpointer(
        send_commit=lambda: None,
        emit_final=lambda *a, **k: None,
        vad=None,
        eou=NoLearnedEou(),
        hallucination_filter=NoHallucinationFilter(),
    )
    assert endpointer.min_turn_s == VAD_MIN_TURN_S


async def test_the_turn_end_constants_are_the_rules_values():
    """CARRIED constants from `docs/rules/voice-gateway.md` sections 1 and 2.

    The RRRobot file asserted `min_turn_s=0.45` inline in every case; the six
    values the six paths run on are pinned in one place instead, so a changed
    constant names itself.
    """
    assert VAD_MIN_SILENCE_S == 0.35
    assert VAD_MIN_SPEECH_S == 0.10
    assert VAD_MIN_TURN_S == 0.45
    assert TURN_MAX_SILENCE_S == 2.0
    assert TURN_MAX_SPEECH_S == 12.0
    assert TURN_MAX_PARTIAL_STALL_S == 2.0
