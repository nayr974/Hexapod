"""BRIEF 602: the history fold neither delays a reply nor starves.

600 left the backstop fold deferrable on Tier A, the reply's own model: a
reply that becomes certain aborts it, and its time is a fixed summary decode
(8.8 s at the median of 292 Tier A folds on gx10-1 since 11-09) that a
conversation's gaps rarely hold, so in a continuous one it may never finish
and the region grows to the hard edge, where a reply waits for it. 602 takes
the brief's first option: the fold's text is written by Tier B on gx10-2
under 598's hold. It shares nothing with the reply's decode, it is aborted
when a reply becomes certain like every other deferrable Tier B call and at
his speech onset (it shares gx10-2's GPU with his STT), and it
starts again at the next reply's last audio (the per-turn seal's release),
where its 1.1 to 3.7 s (ten real histories, bench 602) fits the gap.

The replay is real: the reply lengths (admission to `audio.end`) and the gaps
(`audio.end` to the next voice admission) of the first fifteen exchanges --
thirty turns -- of the longest continuous stretch of his on gx10-1 since 11-09
(every gap under the 20 s fold silence; 2026-11-12 15:25:00Z to 15:28:05Z),
read from `ledger` events `turn_admitted` (trigger voice, session reachy) and
`speech_outcome_set` (why audio.end). Nothing here is a timer: the region's
clock is the replay's, and a fold lands only when its measured time fits the
gap it started in.

DOUBLES ONLY: a real `Store` under tmp_path, the real `ModelGateway` on a mock
transport. The first two were seen RED on 600's tree (b5cac95e), the third
on 89e07f1e.
"""

from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace

import httpx
import pytest
from brain.context import history as history_mod
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.scheduler.hold import SpeechHold
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

SESSION = "reachy"

#: (reply, gap) seconds, exchange by exchange, from the stretch named above.
REPLAY = [(8.3, 4.6), (5.8, 6.0), (8.1, 9.9), (5.4, 5.1), (2.6, 7.5), (2.3, 2.1),
          (3.4, 2.5), (2.5, 2.5), (2.7, 2.7), (6.5, 4.6), (3.3, 4.2), (4.2, 4.2),
          (5.5, 4.3), (3.8, 4.2), (4.0, 5.3)]

#: A fold's wall time, start to last token, by the tier that writes it.
#: Tier A: the median `ms` of the 292 `ok` `history_summary` rows on gx10-1
#: since 11-09. Tier B: the slowest of the ten real histories folded on
#: gx10-2's Tier B by bench 602 (1.12 to 3.68 s, 68 tok/s decode).
FOLD_S = {"a": 8.801, "b": 3.68}

TIER_A = "http://tier-a.invalid"
TIER_B = "http://tier-b.invalid"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-602.db") as handle:
        yield handle


@pytest.fixture()
def other(tmp_path):
    with Store.open(tmp_path / "unfolded-602.db") as handle:
        yield handle


class _Clock:
    """The replay's wall clock, for the region (`history.time`)."""

    def __init__(self) -> None:
        self.t = time.time()

    def time(self) -> float:
        return self.t


def _sse(body: dict) -> bytes:
    return ("data: " + json.dumps(body) + "\n\n").encode()


class _Fold(httpx.AsyncByteStream):
    """A fold's stream: its text once the replay says its time has passed."""

    def __init__(self, tier: str) -> None:
        self.tier = tier
        self.land = asyncio.Event()

    async def __aiter__(self):
        await self.land.wait()
        yield _sse({"choices": [{"index": 0, "delta": {
            "content": "I asked them about gaits; they told me about the kitchen."}}]})
        yield b"data: [DONE]\n\n"


class _Engines:
    """Both tiers behind the real gateway. A warm answers at once with its
    usage; a fold (the summary's system message) is held until it lands."""

    def __init__(self) -> None:
        self.folds: list[_Fold] = []
        self.warms: list[tuple[str, dict]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        tier = "b" if request.url.host == "tier-b.invalid" else "a"
        system = str((body.get("messages") or [{}])[0].get("content") or "")
        if system.startswith("You are") and "private note to yourself" in system:
            fold = _Fold(tier)
            self.folds.append(fold)
            return httpx.Response(200, stream=fold,
                                  headers={"content-type": "text/event-stream"})
        self.warms.append((tier, body))
        chunks = (_sse({"choices": [{"index": 0, "delta": {"content": "ok"}}]})
                  + _sse({"choices": [], "usage": {"prompt_tokens": 100,
                                                    "completion_tokens": 1,
                                                    "prompt_tokens_details": {
                                                        "cached_tokens": 0}}})
                  + b"data: [DONE]\n\n")
        return httpx.Response(200, content=chunks,
                              headers={"content-type": "text/event-stream"})


def _gateway(engines: _Engines, hold: SpeechHold) -> ModelGateway:
    gw = ModelGateway(GatewayConfig(a=TierConfig(base_url=TIER_A, served_model_name="tier-a"),
                                    b=TierConfig(base_url=TIER_B, served_model_name="tier-b")),
                      transport=httpx.MockTransport(engines))
    gw.ambient_hold = hold
    return gw


async def _until(predicate, timeout: float = 5.0) -> bool:
    end = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < end:
        if predicate():
            return True
        await asyncio.sleep(0.002)
    return False


def _tokens(asm) -> int:
    from tests.rules.test_history import stub_tokens

    built = asm.build("and then", session_id=SESSION)
    return sum(stub_tokens(str(m.get("content") or "")) for m in built.messages)


async def _replay(store, monkeypatch, *, edge_tokens: int | None) -> dict:
    """His thirty turns, as `RunEngine` and the seal's release take them."""
    from tests.rules.test_history import _per_turn_brain, say

    clock = _Clock()
    monkeypatch.setattr(history_mod, "time", SimpleNamespace(time=clock.time))
    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2,
                            history_fold_backstop_blocks=0, tier_b_url=TIER_B)
    brain._history_loop = asyncio.get_running_loop()
    hold = SpeechHold()
    brain.scheduler = SimpleNamespace(speech_hold=hold)
    engines = _Engines()
    gw = _gateway(engines, hold)
    brain.gateway = gw
    brain.engine = SimpleNamespace(last_prompt_tokens={}, max_tokens=512)
    brain._tier_a_max_model_len = None if edge_tokens is None else edge_tokens + 512
    out = {"landed": [], "edge": [], "fold_on_a_at_reply": [], "waited": [], "sizes": []}
    seal = None
    try:
        for n, (reply_s, gap_s) in enumerate(REPLAY):
            run = f"r{n}"
            # His turn is admitted and the reply is certain: what the reply's
            # first token could be waiting behind is whatever is on Tier A.
            if (brain._summary_session == SESSION and engines.folds
                    and engines.folds[-1].tier == "a" and not engines.folds[-1].land.is_set()):
                out["fold_on_a_at_reply"].append(n)
            gw.abort_ambient(tier="a", reason=f"voice:{SESSION}")
            hold.reply_coming(run)
            gw.abort_deferrable(reason=f"reply coming ({run})")
            waiter = asyncio.ensure_future(brain.await_history(SESSION))
            await asyncio.sleep(0)
            if not waiter.done():
                out["waited"].append(n)
                for f in engines.folds:
                    f.land.set()
            await asyncio.wait_for(waiter, 5.0)
            if seal is not None:
                await asyncio.wait_for(seal, 5.0)
            # The reply: his row and the robot's, the audio, its last chunk.
            hold.hold("speaking", run_id=run)
            say(store, SESSION, run, f"question {n} about the gait of a hexapod",
                f"answer {n}: it lifts three legs at a time, a tripod.")
            brain.engine.last_prompt_tokens[SESSION] = _tokens(brain.assembler)
            out["sizes"].append(brain.engine.last_prompt_tokens[SESSION])
            clock.t += reply_s
            hold.release("audio.end")
            hold.reply_over(run, "last audio")
            # `_on_seal_release`: the deferred seal is taken at the release.
            if brain._summary_retry is not None:
                brain._summary_retry.cancel()
                brain._summary_retry = None
            before = len(engines.folds)
            brain._start_per_turn_seal(SESSION)
            seal = brain._history_task
            started = await _until(lambda b=before, s=seal: s.done() or len(engines.folds) > b)
            assert started
            if len(engines.folds) > before and not seal.done():
                fold = engines.folds[-1]
                if brain._edge_fold is not None:
                    out["edge"].append(n)
                if FOLD_S[fold.tier] <= gap_s:
                    fold.land.set()
                    result = await asyncio.wait_for(seal, 5.0)
                    if (result.get("summary") or {}).get("ok"):
                        out["landed"].append((n, fold.tier))
                    seal = None
            clock.t += gap_s
        if seal is not None:
            for f in engines.folds:
                f.land.set()
            await asyncio.wait_for(seal, 5.0)
    finally:
        for f in engines.folds:
            f.land.set()
        if brain._summary_retry is not None:
            brain._summary_retry.cancel()
        await gw.aclose()
    out["folds"] = [f.tier for f in engines.folds]
    out["region"] = brain.assembler.histories[SESSION]
    return out


async def _unfolded_size(other, monkeypatch) -> int:
    """Where this conversation's prompt ends when no fold ever lands, sealed
    turn by turn as the replay's: the hard edge of the replay (the last prompt
    plus the reply cap reaches it at the last turn, not before)."""
    from tests.rules.test_history import _per_turn_brain, _SummaryGateway, say

    brain = _per_turn_brain(other, monkeypatch, history_max_blocks=2,
                            history_fold_backstop_blocks=0)
    brain.gateway = _SummaryGateway(error=RuntimeError("no fold lands"))
    for n in range(len(REPLAY)):
        say(other, SESSION, f"r{n}", f"question {n} about the gait of a hexapod",
            f"answer {n}: it lifts three legs at a time, a tripod.")
        await brain.per_turn_seal(SESSION)
    return _tokens(brain.assembler)


@pytest.mark.asyncio
async def test_across_a_replayed_conversation_the_fold_lands_and_no_reply_waits_on_it(
        store, other, monkeypatch):
    """Thirty turns of his, replayed: the fold lands at least once before the
    hard edge, and no reply's first token waits on it -- no fold is on Tier A
    (the reply's model) when a reply becomes certain, and the session's run
    never waits at the history gate. RED on 600's tree: the fold was Tier A's,
    on the reply's model when replies 2, 11 and 13 became certain (it landed
    once, in the one 9.9 s gap its 8.8 s fits)."""
    edge = await _unfolded_size(other, monkeypatch)
    out = await _replay(store, monkeypatch, edge_tokens=edge)
    assert out["fold_on_a_at_reply"] == [], (
        f"a fold was on the reply's model when replies {out['fold_on_a_at_reply']} "
        f"became certain (folds by tier: {out['folds']})")
    assert out["landed"], (
        f"no fold landed in thirty turns (folds by tier: {out['folds']}, "
        f"prompt sizes {out['sizes']}, edge {edge})")
    first = out["landed"][0][0]
    assert not out["edge"] or out["edge"][0] > first, "the edge came before the first fold"
    assert out["waited"] == [], f"replies {out['waited']} waited at the history gate"
    assert out["region"].summaries >= 1


class _Tiers:
    """583's warm double, recording each request's tier; the fold's stream
    carries its recap."""

    def __init__(self) -> None:
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(req)

    async def _run(self, req):
        from brain.gateway import TextDelta, UsageDelta

        if (req.tags or {}).get("consumer") == "history_summary":
            yield TextDelta(text="I told them the kitchen light was off; they asked twice.")
            yield UsageDelta(prompt_tokens=900, cached_tokens=0, completion_tokens=24)
            return
        yield UsageDelta(prompt_tokens=17_400, cached_tokens=17_248, completion_tokens=3)


@pytest.mark.asyncio
async def test_after_a_tier_b_fold_the_sealed_prefix_is_on_the_block_edge_and_warms(
        store, monkeypatch):
    """583's test, after a fold: the fold is written on Tier B, and the
    prefix it leaves is sealed, padded to the 1600 block edge through the
    reply, and warmed on Tier A, the warm confirmed. The same form a Tier A
    fold leaves. RED on 600's tree: the fold was written on Tier A."""
    from brain.app import Brain, Config
    from brain.context.assembly import ContextAssembler, LiveBlockSource

    from tests.conftest import OFFLINE_TIER_A
    from tests.rules.test_583_the_tail_is_warm_before_he_speaks import (
        BLOCK,
        PROMPTS,
        answer,
        his,
        rendered,
        stub_tokens,
    )

    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A,
                         tier_b_url=TIER_B, session_id=SESSION, history_reseal_min_s=30.0,
                         history_layout=history_mod.LAYOUT_PER_TURN,
                         history_fold_silence_s=0.0))
    brain.store = store
    brain.gateway = _Tiers()
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens, block=BLOCK,
                           live=LiveBlockSource(store, count_tokens=stub_tokens),
                           history=history_mod.HistorySource(store, tail=True, tail_tokens=BLOCK),
                           history_layout=history_mod.LAYOUT_PER_TURN,
                           history_max_blocks=2, history_fold_silence_s=0.0,
                           history_fold_backstop_blocks=0)
    asm.align(stub_tokens)
    brain.assembler = asm
    brain.aligned = asm.aligned
    monkeypatch.setattr(Brain, "prefix_token_counter", lambda self, specs=None: stub_tokens)
    words = "It was switched off at dusk."
    result: dict = {}
    for n in range(1, 41):
        his(store, f"r{n}", f"is the kitchen light on, number {n}")
        answer(store, f"r{n}", f"The kitchen light is off, number {n}. {words}")
        result = await brain.per_turn_seal(SESSION)
        if (result.get("summary") or {}).get("ok"):
            break
    assert (result.get("summary") or {}).get("ok"), f"no fold in forty turns: {result}"
    folds = [r for r in brain.gateway.requests
             if (r.tags or {}).get("consumer") == "history_summary"]
    assert [r.tier for r in folds] == ["b"], "the fold was not written on Tier B"
    region = asm.histories[SESSION]
    assert region.summaries == 1 and region.summary
    assert result["pad"]["ran"] is True, result["pad"]
    assert asm.tail_pads[SESSION][2] is True, "the warm after the fold did not confirm"
    warm = brain.gateway.requests[-1]
    assert warm.tier == "a" and (warm.tags or {}).get("consumer") != "history_summary"
    sent = warm.messages
    assert sent[-2]["role"] == "assistant" and sent[-2]["content"].startswith(
        "The kitchen light is off, number")
    assert "kitchen light was off; they asked twice" in sent[0]["content"], \
        "the warm does not carry the fold"
    assert rendered(sent[:-1]) % BLOCK == 0, "the prefix after the fold is off the block edge"


@pytest.mark.asyncio
async def test_his_speech_onset_stops_a_tier_b_fold_under_way_and_it_runs_after_the_reply(
        store, tmp_path, monkeypatch):
    """The Tier B fold shares gx10-2's GPU with his STT, which is on the
    reply's path (decision 216): his speech onset aborts it in flight -- the
    backstop fold, past its prefill, before any reply is certain -- through the
    onset writer's own event (`OnsetWriter.note_onset` -> `on_onset`, wired in
    `Brain._lifespan`). The region stays whole, nothing backs off, and the fold
    lands at the reply's last audio. RED on 89e07f1e: nothing listened to the
    onset, so the fold ran on under his speech until his run started."""
    import inspect

    from brain.app import Brain
    from brain.speech_onset import OnsetWriter

    from tests.rules.test_ambient_abort import _GatedStream
    from tests.rules.test_history import _per_turn_brain, _SummaryGateway, say

    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2,
                            history_fold_backstop_blocks=0, tier_b_url=TIER_B)
    brain._history_loop = asyncio.get_running_loop()
    hold = SpeechHold()
    brain.scheduler = SimpleNamespace(speech_hold=hold)
    brain.gateway = _SummaryGateway(error=RuntimeError("not yet"))
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)
    region = brain.assembler.histories[SESSION]
    assert region.at_backstop and region.summaries == 0
    if brain._summary_retry is not None:
        brain._summary_retry.cancel()
        brain._summary_retry = None
    region.summary_retry_at = region.summary_backoff_s = 0.0
    region.summary_failures = 0

    first, done = asyncio.Event(), asyncio.Event()
    tiers: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        tiers.append("b" if request.url.host == "tier-b.invalid" else "a")
        return httpx.Response(200, stream=_GatedStream(first, done),
                              headers={"content-type": "text/event-stream"})

    gw = _gateway(handler, hold)
    brain.gateway = gw
    onset = OnsetWriter(str(tmp_path / "onset.json"))
    onset.on_onset = getattr(brain, "_on_speech_onset", None)
    try:
        fold = asyncio.ensure_future(brain.summarise_history(SESSION))
        assert await _until(lambda: bool(gw.ambient_in_flight(tier="b")))
        first.set()
        assert await _until(lambda: gw.ambient_in_flight(tier="b")[0]["past_prefill"])
        assert tiers == ["b"]
        now = time.time()
        onset.note_onset(first_voiced_wall=now, open_wall=now, session_id=SESSION)
        stopped, _ = await asyncio.wait({fold}, timeout=1.0)
        assert stopped, "the Tier B fold ran on under his speech"
        result = fold.result()
    finally:
        first.set()
        done.set()
        await gw.aclose()
    assert result.get("aborted") is True and result.get("deferred") is True, \
        f"the fold ran on under his speech: {result}"
    assert "error" not in result
    assert region.summaries == 0 and region.summary_failures == 0
    assert not region.summary_in_flight
    # His reply, and its last audio: the per-turn seal starts the fold again.
    hold.reply_coming("r4")
    say(store, SESSION, "r4", "question 4", "answer 4")
    hold.reply_over("r4", "last audio")
    region.summary_retry_at = 0.0  # the deferral's own re-ask, come due
    brain.gateway = _SummaryGateway()
    landed = await brain.per_turn_seal(SESSION)
    assert (landed.get("summary") or {}).get("ok"), landed
    assert [r.tier for r in brain.gateway.completions] == ["b"]
    assert region.summaries == 1
    assert "onset_writer().on_onset = self._on_speech_onset" in inspect.getsource(
        Brain._lifespan), "the onset is not wired to the fold in the running brain"


@pytest.fixture(autouse=True)
def _hold_749():
    """BRIEF 749: these rules are the `hold` setting's (voice.tier_b, the way
    back); `share` is the default and has its own rules (test_749)."""
    from brain.gateway_voice import tier_b_yield

    before = tier_b_yield.TIER_B_YIELD.mode
    tier_b_yield.TIER_B_YIELD.mode = tier_b_yield.HOLD
    yield
    tier_b_yield.TIER_B_YIELD.mode = before
