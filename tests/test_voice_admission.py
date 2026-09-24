"""Task 57: onset changes outside the observer; no live sockets or model calls."""
import asyncio
from pathlib import Path

import pytest
from brain.app import Brain, Config
from brain.context import ContextAssembler
from brain.gateway import UsageDelta
from brain.speech_onset import OnsetWriter, set_writer

from tests.conftest import OFFLINE_TIER_A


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


@pytest.mark.asyncio
async def test_onset_between_passes_defers_then_resumes(onset):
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
        onset[1][0] = 131
        for _ in range(50):
            await asyncio.sleep(.01)
            if len(obj.gateway.requests) >= 3:
                break
        assert len(obj.gateway.requests) == 3  # resumed pair independently stabilizes
        assert obj.warm['pass_state'] == 'stable'
    finally:
        obj._stopped = True
        for task in (obj._warm_voice_waiter, obj._warm_resume):
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
