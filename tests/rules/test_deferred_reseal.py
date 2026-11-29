"""Task 96 B lever (b): the `grew` re-seal deferred until its warm can follow.

THE FINDING (gx10-1, results 96 B). On **12 of 12** turns that paid a whole
extra 1,600-token block, Ryan's request arrived BEFORE the warm was sent: the
`grew` re-seal fired at `_finalize`, its warm was deferred behind the speech
hold, and the warm was then DROPPED when he spoke. So his turn met a region
that was sealed and uncached -- the worst of both -- and paid `tail + 1,600`.

THE LEVER. Defer the seal too, so the seal and its warm run back to back at
the valve's release. A turn arriving during the reply then finds the region
UNSEALED rather than sealed-and-uncached, and pays the unsealed overhang
instead: **p50 94, p90 216, max 339 tokens** against 1,600. On the 12 that is
1,261-1,506 tokens saved, ~595-710 ms.

WHAT MUST NOT MOVE. `reseal_history`'s realign and prelude callers: their base
has MOVED, and a delayed seal there is `StaleAlignmentError` territory
(`assembly.py:905-925`). Only the two per-turn entry points defer.

Every test here fails against the tree before this feature.
"""

from __future__ import annotations

import asyncio
import contextlib
from types import SimpleNamespace

import pytest
from brain.app import Brain, Config
from brain.context import ContextAssembler

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.test_prefix_warm import REPO, WarmGateway


def held_brain(*, held: bool = True, defer: bool = True):
    """A brain with a real `SpeechHold`, and the knob on unless said otherwise."""
    from brain.scheduler.hold import SpeechHold

    hold = SpeechHold()
    cfg = {"tier_a_url": "http://127.0.0.1:1/offline",
           "prompts_root": str(REPO / "prompts")}
    if defer:
        cfg["history_defer_reseal"] = True
    brain = Brain(Config(**cfg))
    brain.assembler = ContextAssembler(REPO / "prompts")
    brain.gateway = WarmGateway()
    #: `_schedule_per_turn_seal` guards on an aligned prefix before it reaches
    #: the deferral; a brain with none has nothing to seal onto.
    brain.aligned = SimpleNamespace(
        tokens=1600, text="", tokens_before=1600, tokens_after=1600,
        padding_tokens=0)
    #: The loop the seal task is created on; a real brain sets this in its
    #: lifespan, and only a running loop will do -- which is why the two
    #: "behaves as today" tests are async: they assert a task is CREATED.
    with contextlib.suppress(RuntimeError):
        brain._history_loop = asyncio.get_running_loop()
    brain.scheduler = SimpleNamespace(speech_hold=hold)
    if held:
        hold.hold("first token of r1")
    return brain, hold


# ------------------------------------------------- the knob


def test_the_knob_defaults_to_today():
    """Shipping this ON would change how every turn is sealed on a restart that
    does not name it. The knob is the way back and the default is today."""
    assert Config.from_env({}).history_defer_reseal is False
    assert Config.from_env({"BRAIN_HISTORY_DEFER_RESEAL": "1"}).history_defer_reseal is True
    assert Config.from_env({"BRAIN_HISTORY_DEFER_RESEAL": "0"}).history_defer_reseal is False


# ------------------------------------------------- (1) the 12-of-12 sequence


def test_a_seal_under_a_reply_is_deferred_so_a_turn_finds_the_region_unsealed():
    """THE CASE THE LEVER EXISTS FOR. The robot is speaking; the assistant row
    lands and would trigger the `grew` re-seal. With the knob on, the seal is
    deferred, so a turn arriving now meets an UNSEALED region and pays the
    overhang (p50 94) rather than a sealed-and-uncached one at 1,600.
    """
    brain, hold = held_brain()
    brain._schedule_per_turn_seal("reachy")

    assert brain._history_task is None, "no seal task while the audio is going out"
    d = brain.seal_deferrals()
    assert d["pending"] == ["reachy"]
    assert d["deferred"] == 1
    assert hold.health()["release_waiters"] >= 1, "it is waiting on the valve"


@pytest.mark.asyncio
async def test_the_deferred_seal_runs_once_when_the_last_chunk_is_out():
    """Deferred is not dropped: the release is what makes this a deferral and
    not a loss, and ten seals under one reply owe ONE at the end."""
    brain, hold = held_brain()
    for _ in range(4):
        brain._schedule_per_turn_seal("reachy")
    assert brain.seal_deferrals()["pending"] == ["reachy"]

    hold.release("audio.end")
    for _ in range(40):
        await asyncio.sleep(0.02)
        if not brain.seal_deferrals()["pending"]:
            break
    assert brain.seal_deferrals()["pending"] == []
    assert brain.seal_deferrals()["resumed"] == 1, "one seal owed, not four"


# ------------------------------------------------- (2) today's behaviour


@pytest.mark.asyncio
async def test_with_the_valve_open_it_behaves_exactly_as_today():
    """The warm has completed / nothing is speaking: seal now, as today. The
    lever must not change the quiet path."""
    brain, _hold = held_brain(held=False)
    brain._schedule_per_turn_seal("reachy")

    assert brain._history_task is not None, "sealed immediately, as today"
    assert brain.seal_deferrals()["pending"] == []
    assert brain.seal_deferrals()["deferred"] == 0


@pytest.mark.asyncio
async def test_with_the_knob_off_a_held_valve_still_seals_now():
    """The default. A brain that has not been told to defer behaves as today
    even mid-reply, which is what makes the knob the way back."""
    brain, _hold = held_brain(defer=False)
    brain._schedule_per_turn_seal("reachy")

    assert brain._history_task is not None
    assert brain.seal_deferrals()["deferred"] == 0


# ------------------------------------------------- (3) the callers that must not move


def test_the_realign_and_prelude_callers_are_never_deferred():
    """Their base has MOVED. A delayed seal there is StaleAlignmentError
    territory (assembly.py:905-925), so the deferral is asked for by the
    per-turn path only and never by these.
    """
    brain, _hold = held_brain()
    assert brain._defer_per_turn_seal("reachy") is True, "precondition: it would defer"

    # The realign and prelude paths call `reseal_history` directly. Whatever
    # the valve says, that call seals.
    import inspect

    #: `rebuild_prelude_and_rewarm` is a module function in `context.prelude`,
    #: NOT a Brain method -- results 96 B names both as "reseal_history's other
    #: two callers" and only the first is on Brain.
    from brain.context import prelude as prelude_mod

    for fn in (Brain.realign_and_rewarm, prelude_mod.rebuild_prelude_and_rewarm):
        assert "_defer_per_turn_seal" not in inspect.getsource(fn), fn.__name__

    #: And the two seal callers that DO exist beside the per-turn path here --
    #: the summary path -- are not deferred either.
    for fn in (Brain.summarise_history, Brain._arm_summary_retry):
        assert "_defer_per_turn_seal" not in inspect.getsource(fn), fn.__name__


# ------------------------------------------------- (4) the backstop, driven


@pytest.mark.asyncio
async def test_the_backstop_seals_a_reply_that_ends_without_a_release():
    """A BACKSTOP THAT HAS NEVER BEEN SEEN TO FIRE IS NOT A BACKSTOP.

    A cancel, a barge or a closed socket ends a reply with no `audio.end`, and
    a deferred seal would then sit pending while the region grows. The backstop
    seals it anyway, and SAYS it fired -- a reader with no writer is the family
    of fault this tree keeps finding.
    """
    brain, _hold = held_brain()
    brain._history_defer_backstop_s = 0.05      # the test's bound, not production's
    brain._schedule_per_turn_seal("reachy")
    assert brain.seal_deferrals()["pending"] == ["reachy"]

    # No release ever comes.
    for _ in range(60):
        await asyncio.sleep(0.02)
        if not brain.seal_deferrals()["pending"]:
            break

    d = brain.seal_deferrals()
    assert d["pending"] == [], "the backstop sealed it"
    assert d["backstop"] == 1, "and the count says the backstop is what did it"


# ------------------------------------------------- /health


@pytest.mark.asyncio
async def test_health_reports_the_seal_deferrals_beside_the_warm_s():
    """They wait on the SAME valve, so a reader compares them.

    A `deferred` with no matching `resumed` is a seal the release never took;
    a non-zero `backstop` means replies are ending without an `audio.end`.
    Neither is visible if the counts stay inside the object.
    """
    from brain.row_keys import HEALTH_WRITES

    assert "history_seal_deferrals" in HEALTH_WRITES, (
        "/health is a declared surface in row_keys; an undeclared key fails "
        "the writer-writes-what-is-declared contract")

    brain, hold = held_brain()
    h = brain.health()
    assert h["history_seal_deferrals"] == {
        "pending": [], "deferred": 0, "resumed": 0, "backstop": 0}
    assert "prefix_warm_deferrals" in h, "beside the warm's, not instead of it"

    brain._schedule_per_turn_seal("reachy")
    h = brain.health()
    assert h["history_seal_deferrals"]["pending"] == ["reachy"]
    assert h["history_seal_deferrals"]["deferred"] == 1
    #: A deferral is not a failure and must not leave /health unhealthy.
    assert h["status"] in ("ok", "warming")
