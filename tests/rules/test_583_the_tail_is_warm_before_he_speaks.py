"""BRIEF 583: the conversation's tail is warm before he speaks.

582 made the end of the conversation messages, append-only within a run.
But the engine caches whole 1600-token blocks, and the tail sits past the
system message's boundary, so every turn re-read the whole tail: +174
uncached tokens and +50 ms over the old shape on 582's bench. 583 pads the
system message after each reply so that it AND the tail through the reply
end on a block boundary (`ContextAssembler.pad_tail`). The warm then holds
every byte the next request begins with, and his turn's only uncached tokens
are his message: this turn's context and his words. The tail also rolls into
the seal past about one block (`HistorySource.tail_tokens`).

The engine here is a word-count model of one: a message costs
`stub_tokens` of its text, the cache holds whole `BLOCK`s of the bytes a
request shares with the warm before it. DOUBLES ONLY, a real `Store` under
tmp_path. Every arm was seen to fail on 582's tree.
"""

from __future__ import annotations

import pathlib

import pytest
from brain.context import history as history_mod
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.store import Store

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"
BLOCK = 1600


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-583.db") as s:
        yield s


def stub_tokens(text: str) -> int:
    """One token a word: a counter every count of which the filler can reach,
    as the engine's is (`align.filler_for` measures one token a unit)."""
    return len(text.split())


def message_tokens(message) -> int:
    from brain.context import assembly

    return stub_tokens(assembly._message_text(message))


def rendered(messages) -> int:
    return sum(message_tokens(m) for m in messages)


def uncached(request, warm) -> int:
    """What the model engine prefills for `request` after `warm`: everything
    past the last whole block the two share."""
    shared = 0
    for a, b in zip(request.messages, warm.messages, strict=False):
        if a != b:
            break
        shared += message_tokens(a)
    cached = shared // BLOCK * BLOCK
    return rendered(request.messages) - cached


def assembler(store, *, tail_tokens: int = 0) -> ContextAssembler:
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens, block=BLOCK,
                           live=LiveBlockSource(store, count_tokens=stub_tokens),
                           history=history_mod.HistorySource(store, tail=True,
                                                             tail_tokens=tail_tokens),
                           history_layout=history_mod.LAYOUT_PER_TURN)
    asm.align(stub_tokens)
    return asm


def his(store, run: str, text: str) -> None:
    store.append("turns", {"session_id": SESSION, "role": "user", "text": text,
                           "source": "voice", "run_id": run, "speaker": "Ryan"}, writer="test")


def answer(store, run: str, said: str) -> None:
    row = store.append("turns", {"session_id": SESSION, "role": "assistant", "text": said,
                                 "run_id": run}, writer="test")
    store.set_speech_outcome(row, outcome="spoken", writer="test")


def after_reply(asm) -> dict:
    """`Brain.per_turn_seal`'s order: seal what joined the region, pad, and
    the warm that carries the pad completing (`confirm_tail_pad`)."""
    region = asm.refresh_history(SESSION)
    if region is not None and region.needs_reseal:
        asm.seal_history(SESSION, stub_tokens)
    done = asm.pad_tail(SESSION, stub_tokens)
    warm(asm)
    asm.confirm_tail_pad(SESSION)
    return done


def warm(asm):
    return asm.build("", session_id=SESSION, sealed_only=True)


def test_each_turn_of_a_run_re_reads_only_his_message(store):
    asm = assembler(store)
    answer_text = "It was pressed in California, at a small plant by the sea."
    his(store, "r0", "who pressed that record")
    answer(store, "r0", answer_text)
    after_reply(asm)
    for i in range(1, 4):
        before = warm(asm)
        his(store, f"r{i}", f"and what about the sleeve number {i}")
        built = asm.build(f"and what about the sleeve number {i}", speaker="Ryan",
                          session_id=SESSION)
        assert history_mod.well_formed(built.messages) == []
        assert uncached(built, before) == message_tokens(built.messages[-1]), (
            f"turn {i} re-read more than his words and this turn's context")
        answer(store, f"r{i}", f"Answer {i}: the sleeve was printed in Ohio.")
        assert after_reply(asm)["ran"] is True


def test_the_warm_after_a_reply_covers_the_reply(store):
    asm = assembler(store)
    his(store, "r1", "what is that sticker")
    answer(store, "r1", "It means a half-speed master.")
    after_reply(asm)
    sealed = warm(asm)
    assert sealed.messages[-2] == {"role": "assistant",
                                   "content": "It means a half-speed master."}
    assert rendered(sealed.messages[:-1]) % BLOCK == 0, (
        "the warm's bytes through the reply do not end on a block")


def test_a_pad_measured_on_another_tail_is_not_used(store):
    asm = assembler(store)
    his(store, "r1", "what is that sticker")
    answer(store, "r1", "It means a half-speed master.")
    after_reply(asm)
    padded = warm(asm).messages[0]["content"]
    his(store, "r2", "and the other one")
    answer(store, "r2", "That one is the catalogue number.")
    asm.refresh_history(SESSION)
    stale = warm(asm).messages[0]["content"]
    assert len(stale) < len(padded), "a pad measured before the last reply was kept"
    assert padded.startswith(stale)


def test_the_tail_rolls_into_the_seal_past_its_token_bound(store):
    asm = assembler(store, tail_tokens=200)
    words = " ".join(["word"] * 40) + "."
    for i in range(12):
        his(store, f"r{i}", f"question {i}")
        answer(store, f"r{i}", f"Answer {i}: {words}")
        after_reply(asm)
    sent = warm(asm).messages[1:-1]
    assert 0 < rendered(sent) <= 260, f"the tail is {rendered(sent)} tokens"
    assert sent[0]["role"] == "user"


def test_a_source_without_the_bound_keeps_582s_tail(store):
    asm = assembler(store)
    words = " ".join(["word"] * 40) + "."
    for i in range(6):
        his(store, f"r{i}", f"question {i}")
        answer(store, f"r{i}", f"Answer {i}: {words}")
        after_reply(asm)
    assert len(warm(asm).messages[1:-1]) == 12


def test_a_pad_whose_warm_did_not_complete_is_not_sent_by_a_turn(store):
    """He spoke over the warm: the turn sends 582's bytes, not a pad the
    engine never cached (which would re-read its whole block)."""
    asm = assembler(store)
    his(store, "r1", "what is that sticker")
    answer(store, "r1", "It means a half-speed master.")
    asm.refresh_history(SESSION)
    assert asm.pad_tail(SESSION, stub_tokens)["ran"] is True
    padded = warm(asm).messages[0]["content"]
    his(store, "r2", "who presses them")
    built = asm.build("who presses them", speaker="Ryan", session_id=SESSION)
    assert len(built.messages[0]["content"]) < len(padded), "an unwarmed pad was sent"
    assert asm.confirm_tail_pad(SESSION) is True
    again = asm.build("who presses them", speaker="Ryan", session_id=SESSION)
    assert again.messages[0]["content"] == padded


class _WarmGateway:
    def __init__(self) -> None:
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        from brain.gateway import UsageDelta

        yield UsageDelta(prompt_tokens=17_400, cached_tokens=17_248, completion_tokens=3)


@pytest.mark.asyncio
async def test_the_per_turn_seal_pads_then_warms_the_padded_bytes(store, monkeypatch):
    from brain.app import Brain, Config

    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A,
                         session_id=SESSION, history_reseal_min_s=30.0,
                         history_layout=history_mod.LAYOUT_PER_TURN,
                         history_fold_silence_s=0.0))
    brain.store = store
    brain.gateway = _WarmGateway()
    brain.assembler = assembler(store)
    brain.aligned = brain.assembler.aligned
    monkeypatch.setattr(Brain, "prefix_token_counter", lambda self, specs=None: stub_tokens)
    his(store, "r1", "is the kitchen light on")
    answer(store, "r1", "The kitchen light is off.")
    result = await brain.per_turn_seal(SESSION)
    assert result["pad"]["ran"] is True
    assert brain.assembler.tail_pads[SESSION][2] is True, "the completed warm did not confirm"
    sent = brain.gateway.requests[-1].messages
    assert sent[-2] == {"role": "assistant", "content": "The kitchen light is off."}
    assert rendered(sent[:-1]) % BLOCK == 0, "the warm is not the padded bytes"


def test_the_brain_pads_by_default_and_bounds_the_tail(monkeypatch):
    import inspect
    import re

    from brain.app import Brain, Config, build_assembler

    monkeypatch.delenv("BRAIN_TAIL_PAD", raising=False)
    assert Config.from_env().tail_pad is True
    monkeypatch.setenv("BRAIN_TAIL_PAD", "0")
    assert Config.from_env().tail_pad is False
    #: BRIEF 724: one construction, `build_assembler`, on the boot's block.
    assert re.search(r"tail_tokens=block if cfg\.tail_pad else 0",
                     inspect.getsource(build_assembler))
    assert re.search(r"build_assembler\(\s*cfg, self\.store, block=self\.block_size\.tokens",
                     inspect.getsource(Brain.start))


def test_the_engines_counter_carries_the_tail():
    """`tier_a_counter(...).with_after(tail)` sends the tail between the
    system message and the seal's user turn, with one calibration."""
    import json

    import httpx
    from brain.context import tokenizer

    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        n = len(json.dumps(body.get("messages") or body.get("prompt")).split())
        return httpx.Response(200, json={"count": n})

    real = httpx.Client

    def client(*args, **kwargs):
        kwargs.pop("verify", None)
        return real(*args, transport=httpx.MockTransport(handler), **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tokenizer.httpx, "Client", client)
        count = tokenizer.tier_a_counter("http://engine.invalid", "m")
        tail = [{"role": "user", "content": "Ryan: hi"},
                {"role": "assistant", "content": "Hello."}]
        plain = count("system text")
        with_tail = count.with_after(tail)("system text")
    assert with_tail > plain
    sent = bodies[-1]["messages"]
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "user"]
    assert sent[-1]["content"] == ""
    assert sum(1 for b in bodies if "prompt" in b) == 1, "calibrated twice"
