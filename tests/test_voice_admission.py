"""Task 57: onset changes outside the observer; no live sockets or model calls."""
import asyncio
from pathlib import Path

import pytest
from brain.app import Brain, Config
from brain.context import ContextAssembler
from brain.gateway import UsageDelta
from brain.speech_onset import OnsetWriter, set_writer

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401


@pytest.fixture
def onset(tmp_path):
    now = [100.0]
    writer = OnsetWriter(str(tmp_path / 'onset.json'), clock=lambda: now[0])
    old = set_writer(writer)
    writer.start()
    yield writer, now
    set_writer(old)


class Gateway:
    def __init__(self, block=False):
        self.requests = []
        self.entered = asyncio.Event()
        self.closed = asyncio.Event()
        self.block = block

    async def stream_turn(self, req):
        self.requests.append(req)
        self.entered.set()
        try:
            if self.block:
                await asyncio.Event().wait()
            yield UsageDelta(prompt_tokens=1617, cached_tokens=1600, completion_tokens=1)
        finally:
            self.closed.set()


def brain(gateway):
    root = Path(__file__).resolve().parents[1] / 'prompts'
    obj = Brain(Config(prompts_root=str(root), tier_a_url=OFFLINE_TIER_A))
    obj.assembler = ContextAssembler(root)
    obj.gateway = gateway
    return obj


def speak(writer):
    writer.note_onset(first_voiced_wall=100, open_wall=100, session_id='reachy')


@pytest.mark.asyncio
async def test_onset_holds_warm_and_expiry_resumes_without_another_turn(onset):
    writer, now = onset
    obj = brain(Gateway())
    speak(writer)
    result = await obj.warm_prefix()
    try:
        assert result.get('deferred') is True
        assert not obj.gateway.requests
        now[0] = 131  # external clock flip; no observer tick writes this state
        for _ in range(40):
            await asyncio.sleep(.01)
            if obj.gateway.requests:
                break
        assert len(obj.gateway.requests) == 1
    finally:
        obj._stopped = True
        task = getattr(obj, '_warm_voice_waiter', None)
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_onset_mid_warm_closes_stream_before_turn_admission(onset):
    obj = brain(Gateway(block=True))
    task = asyncio.create_task(obj.warm_prefix())
    await obj.gateway.entered.wait()
    speak(onset[0])
    try:
        result = await asyncio.wait_for(asyncio.shield(task), .5)
        assert result.get('aborted') is True
        assert obj.gateway.closed.is_set()
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        obj._stopped = True
        waiter = getattr(obj, '_warm_voice_waiter', None)
        if waiter:
            waiter.cancel()
            await asyncio.gather(waiter, return_exceptions=True)


def test_broken_onset_does_not_erase_independent_run_guard(onset, monkeypatch):
    from types import SimpleNamespace

    from brain.voice_admission import VoiceAdmission
    def broken():
        raise OSError('unavailable')
    monkeypatch.setattr(onset[0], 'snapshot', broken)
    obj = SimpleNamespace(engine=SimpleNamespace(voice_in_flight=lambda: True))
    guard = VoiceAdmission(obj)
    assert guard.busy() is True
    obj.engine = None
    assert guard.busy() is False
    obj.engine = SimpleNamespace(voice_in_flight=broken)
    assert guard.busy() is False


def test_switch_off_and_external_run_state_flips(onset):
    from types import SimpleNamespace
    obj = brain(Gateway())
    state = [True]
    obj.engine = SimpleNamespace(voice_in_flight=lambda: state[0])
    assert obj.voice_admission.busy()
    state[0] = False
    assert not obj.voice_admission.busy()
    speak(onset[0])
    obj.voice_admission.enabled = False
    assert not obj.voice_admission.busy()


async def _settle(obj, *, requests: int, state: str, ticks: int = 200) -> None:
    """Wait on the CONJUNCTION of everything the caller is about to assert.

    **THE RULE THIS EXISTS FOR** (CLAUDE.md, task 97 C.2): "a bounded wait in a
    test waits on the CONJUNCTION of everything the assertions after it read";
    three intermittents on 2026-09-24 were one defect, "a poll on one event
    followed by an assertion on another produced by a different thread", and one
    of them had been "fixed" ten days earlier by moving the wait onto the other
    quantity, which only RELOCATED the race. So this waits on both, and the
    caller asserts both.
    """
    for _ in range(ticks):
        if len(obj.gateway.requests) >= requests and obj.warm.get("pass_state") == state:
            return
        await asyncio.sleep(.01)


@pytest.mark.asyncio
async def test_onset_between_passes_defers_then_resumes(onset):
    """**THE WAIT WAS THE FLAKE, AND THE MECHANISM IS DETERMINISTIC** (found
    2026-10-14 from a red `test-orders` gate: 1 anchored FAILED under shuffle
    seed 1620215752, orders 462055659 and 1362527686 green, and the seed then
    failing to reproduce on two whole-suite replays).

    `assert obj.warm['pass_state'] == 'stable'` read `'growing'`. Not a
    singleton leak and not the prefix: **`self.warm = result` is assigned at the
    END of `warm_prefix` (`app.py:3526`) while the gateway appends to
    `requests` at the START of `stream_turn`.** So the deferred first call
    leaves `obj.warm` holding ITS result -- `pass_state 'growing'` from pass 1,
    since pass 2 raised `AmbientHeld` -- and the resumed call builds a NEW
    result dict, sends requests 2 and 3, and only then publishes it. A poll that
    exits on `len(requests) >= 3` therefore exits while `obj.warm` is still the
    FIRST call's dict, one step before the quantity the next line asserts is
    written. The window is small, which is why it took a shuffled order to land
    in it, and `test_the_window_exists` below pins it open deliberately rather
    than waiting to be lucky.

    The pass-count arithmetic is worth having beside it, because it rules out
    the other readings: with a constant `UsageDelta` the `cached` halves cannot
    differ, and at `pass_count >= limit` the state would read
    `'incomplete_at_cap'` rather than `'growing'` -- so `'growing'` can only be
    a dict whose `previous` was still None, i.e. a first pass, i.e. the wrong
    dict.
    """
    class Between(Gateway):
        async def stream_turn(self, req):
            self.requests.append(req)
            yield UsageDelta(prompt_tokens=1617, cached_tokens=1600, completion_tokens=1)
            if len(self.requests) == 1:
                speak(onset[0])
    obj = brain(Between())
    try:
        result = await obj.warm_prefix(repeat=True)
        assert result['deferred'] and len(obj.gateway.requests) == 1
        #: The first call's own dict is what `obj.warm` holds now, and it reads
        #: 'growing' -- stated here so the assertion below is about the SECOND
        #: call's dict and not about a state that merely arrived.
        assert obj.warm['pass_state'] == 'growing'
        onset[1][0] = 131
        await _settle(obj, requests=3, state='stable')
        assert len(obj.gateway.requests) == 3  # resumed pair independently stabilizes
        assert obj.warm['pass_state'] == 'stable'
    finally:
        obj._stopped = True
        for task in (obj._warm_voice_waiter, obj._warm_resume):
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_the_window_between_the_third_request_and_the_published_state_EXISTS(onset):
    """THE POSITIVE CONTROL FOR THE FLAKE ABOVE, held open on purpose.

    "A race you cannot summon is not a control" (CLAUDE.md, task 112 C.9): the
    same-second `.pyc` bug did not reproduce on demand, so the MECHANISM was
    proved deterministically instead. Here the third request blocks inside
    `stream_turn`, which puts the resumed call mid-flight with
    `len(requests) == 3` and `self.warm` still holding the FIRST call's dict --
    the exact state the old poll exited into. Then it is released and the
    conjunction settles.

    If `warm_prefix` is ever changed to publish its result progressively, this
    test goes red and the poll above can be simplified; that is the honest way
    for this pin to die.
    """
    release = asyncio.Event()
    arrived = asyncio.Event()

    class Blocking(Gateway):
        async def stream_turn(self, req):
            self.requests.append(req)
            if len(self.requests) == 3:
                arrived.set()
                await release.wait()
            yield UsageDelta(prompt_tokens=1617, cached_tokens=1600, completion_tokens=1)
            if len(self.requests) == 1:
                speak(onset[0])

    obj = brain(Blocking())
    try:
        result = await obj.warm_prefix(repeat=True)
        assert result['deferred'] and len(obj.gateway.requests) == 1
        onset[1][0] = 131
        await asyncio.wait_for(arrived.wait(), timeout=5.0)

        #: THE WINDOW, asserted rather than hoped for: three requests have been
        #: made and the published state is still the deferred call's.
        assert len(obj.gateway.requests) == 3
        assert obj.warm['pass_state'] == 'growing', (
            "the window has closed by itself -- `warm_prefix` now publishes "
            "mid-flight, and the conjunction wait above is no longer needed")

        release.set()
        await _settle(obj, requests=3, state='stable')
        assert obj.warm['pass_state'] == 'stable'
    finally:
        release.set()
        obj._stopped = True
        for task in (obj._warm_voice_waiter, obj._warm_resume):
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
