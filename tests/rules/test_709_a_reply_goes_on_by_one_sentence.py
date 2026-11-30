"""BRIEF 709: a reply goes on by one sentence, and an answer after a lookup
is short.

Ryan (2026-11-30): "I really like the followup, but I think some responses
become too long now". Since 693 his turns ran to a median 34 words and a p90
of 67 (20 and 43 before 633); of the ten longest, five were the second leg
after a tool result, four the reply itself at four to six sentences, one two
lull remarks back to back.

  (1) the two sealed lines say the rule is the short reply and the exception
      is exactly one further sentence, only when the mood line says the talk
      is lively; the sealed head stays byte-equal across the talk's states
      and block-aligned;
  (2) AGENTS.md's Tools section tells the second leg to answer in one or two
      sentences from what came back, and names its exemption;
  (3) two lull remarks in succession are priced apart: an admitted words call
      weighs on the next from its admission (`l4._WORDS_IN_FLIGHT`), not only
      once its row is written at its audio's end.

No count or cap on words anywhere: these are instructions and a cost.
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import time

import pytest
from brain.context import blocks
from brain.social import l4
from brain.social import rows as social_rows
from brain.store import Store

from mind import engagement
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
AGENTS = REPO / "prompts" / "AGENTS.md"
SESSION = "bench-709"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-709.db") as s:
        yield s


# ============================================== (1) the exception says what it means

#: The rule and its one exception, as sealed (the wording planning approves
#: from the bench: `bench/709/`).
AGENTS_RULE = (
    "one plain sentence with a subject and a verb, then stop: that is the whole "
    "reply. When your mood line says the talk is lively, the reply may go on by "
    "exactly one sentence that moves the talk forward, and then it stops; "
    "nothing else is added.")
MIND_RULE = (
    "I bring one of these in only where it bears on his turn, or, when my mood "
    "line says the talk is lively, in exactly one sentence after answering, "
    "where it touches what he just said, and nothing after it.")
#: 633's wording, which read as leave to go on: gone from both.
OLD_AGENTS = ("a second sentence only when it adds something, or, when your mood line "
              "says the talk is lively, one that moves it forward.")
OLD_MIND = ("when my mood line says the talk is lively, after answering where it "
            "touches what he just said.")


def test_the_sealed_lines_carry_the_short_rule_and_one_further_sentence():
    agents = AGENTS.read_text("utf-8")
    assert AGENTS_RULE in agents
    assert MIND_RULE in blocks.ON_MY_MIND_INSTRUCTION
    assert OLD_AGENTS not in agents
    assert OLD_MIND not in blocks.ON_MY_MIND_INSTRUCTION
    #: The exception names the fact the mood line states, word for word.
    lively = engagement.TALK_CLAUSES[engagement.TALK_LIVELY]
    assert lively in AGENTS_RULE and lively in MIND_RULE


def test_no_count_or_cap_on_words_is_added():
    text = (REPO / "brain" / "src" / "brain" / "social" / "l4.py").read_text("utf-8")
    agents = AGENTS.read_text("utf-8")
    for needle in ("MAX_WORDS", "WORD_CAP", "max_words", "word_cap"):
        assert needle not in text and needle not in agents


def test_the_sealed_head_is_aligned_and_byte_equal_in_every_state(store, tmp_path):
    """The head is built from THIS tree's prompts in each state of the talk:
    the same bytes in all three (633's proof), on a whole block."""
    from tests.rules.test_633_a_lively_exchange_shows_in_how_it_replies import (
        BLOCK,
        assembler,
        fixture_prompts,
        put_talk,
        stub_tokens,
        talk,
    )

    now = time.time()
    asm = assembler(store, fixture_prompts(tmp_path))
    head = asm.bootstrap_aligned
    assert head.tokens_after % BLOCK == 0, head
    assert stub_tokens(head.text) <= head.tokens_after
    sealed = {}
    for kind in engagement.TALK_STATES:
        put_talk(store, talk(now, kind))
        sealed[kind] = json.dumps(asm.build("", session_id=SESSION, sealed_only=True)
                                  .messages, sort_keys=True, ensure_ascii=False)
    assert sealed["brief"] == sealed["ordinary"] == sealed["lively"]
    assert AGENTS_RULE in sealed["ordinary"]


# ======================================== (2) after a lookup the answer is short

AFTER_TOOL = (
    "**After a tool comes back, the answer is short.** He is waiting on what he "
    "asked: give it in one or two sentences from what came back. Do not tell him "
    "the search again or list everything it found, and offer more only when there "
    "is more he would want. A briefing or a reading he asked for (\"read me the "
    "news\", \"read it out\") is the exception: give him that whole.")


def test_the_second_leg_is_told_to_answer_short_with_its_exemption():
    agents = AGENTS.read_text("utf-8")
    tools = agents[agents.index("## Tools"):].split("\n## ", 1)[0]
    assert AFTER_TOOL in tools
    #: After the placeholder rule it follows (the first leg, then the second).
    assert tools.index("Before any tool call") < tools.index(AFTER_TOOL)


# ======================================= (3) two lull remarks do not run together


class Engine:
    """`submit`'s contract and the terminal the run leaves at once (FINAL,
    with its line): the run is over, as the first remark's was at 04:43:43.25."""

    def __init__(self, store) -> None:
        self.store, self.turns = store, []

    async def submit(self, turn):
        from brain.turn.states import Admission

        run_id = f"r709-{len(self.turns)}"
        self.turns.append(turn)
        for state in ("PENDING", "FINAL"):
            self.store.append("runs", {"run_id": run_id, "session_id": SESSION,
                                       "state": state}, writer="brain.turn.engine")
        self.store.append("turns", {"session_id": SESSION, "turn_seq": 2,
                                    "role": "assistant", "run_id": run_id,
                                    "text": "Changing the subject on you, I want to "
                                            "learn the real bosses."},
                          writer="brain.turn.engine")
        return run_id, Admission.RUN_NOW


class Audio:
    """693 (b)'s follow, held: each line's audio plays until it is released,
    so the words call has not returned (its row is not written) meanwhile."""

    def __init__(self) -> None:
        self.playing: dict[str, asyncio.Event] = {}

    def follows(self, _store) -> bool:
        return True

    async def follow(self, _store, run_id, _recorder):
        ended = self.playing.setdefault(run_id, asyncio.Event())
        await ended.wait()
        return {"outcome": l4.OUTCOME_SPOKEN, "reason": "",
                **l4.heard_of(None, spoken_ms=4200)}


@pytest.fixture
def audio(monkeypatch):
    from brain.mind_loop import speech_outcome

    held = Audio()
    monkeypatch.setattr(speech_outcome, "RECORDER", held)
    monkeypatch.setattr(l4, "follow_audio", held.follow)
    return held


async def _until(test) -> None:
    for _ in range(300):
        if test():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("timed out")


def _words(engine, store, at, want):
    return l4.words(engine, store, enabled=True, rest_factor=1.0, hold=None,
                    tts_ok=lambda: True, session_id=SESSION, who=None, why="agenda",
                    now=at, want=want)


def test_a_second_remark_asked_while_the_first_is_in_flight_is_priced_by_it(store, audio):
    """The live case: the first remark decided at 04:43:39.856, its run FINAL
    at 43.25 and its audio playing; the second's words call 3.57 s after the
    first's, with a want of 1.2433 (`act_p / floor`), read a words pressure
    of 0.0, because the first's row is written only when its audio has ended.
    Now the first weighs `L4_W` from its admission."""

    async def scenario():
        engine = Engine(store)
        at = time.time()
        first = asyncio.ensure_future(_words(engine, store, at, want=3.4122))
        await _until(lambda: "r709-0" in audio.playing)
        second = asyncio.ensure_future(_words(engine, store, at + 3.573, want=1.2433))
        #: Refused, it returns; admitted (the defect), its own audio plays.
        await _until(lambda: second.done() or "r709-1" in audio.playing)
        while not (second.done() and first.done()):
            for ended in list(audio.playing.values()):
                ended.set()
            await asyncio.sleep(0.01)
        return engine, await second, await first, at

    engine, second, done, at = asyncio.run(asyncio.wait_for(scenario(), 20.0))
    assert second["admitted"] is False and second["reason"] == "pressure", second
    refused = next(r["json"] for r in store.query(
        "ledger", where={"source": social_rows.SOURCE}, order="id")
        if r["json"].get("job") == social_rows.L4_WORDS and r["json"].get("admitted") is False)
    assert refused["pressure"] >= refused["strength"] == pytest.approx(1.2433), refused
    assert len(engine.turns) == 1, "the second remark reached the engine"
    assert done["admitted"] is True and done["charged"] is True, done
    #: Nothing is left in flight, and the written row is not weighed twice.
    assert l4._WORDS_IN_FLIGHT == {}
    weight = social_rows.L4_W[social_rows.L4_WORDS]
    assert l4.pressure_of(store, social_rows.L4_WORDS, now=at) == pytest.approx(weight)


def test_a_strong_second_want_still_clears_a_line_in_flight(store, audio):
    """A price, not a rule: a want twice its floor clears one line's weight."""

    async def scenario():
        engine = Engine(store)
        at = time.time()
        first = asyncio.ensure_future(_words(engine, store, at, want=3.0))
        await _until(lambda: "r709-0" in audio.playing)
        second = asyncio.ensure_future(_words(engine, store, at + 3.6, want=2.5))
        await _until(lambda: "r709-1" in audio.playing)
        for ended in audio.playing.values():
            ended.set()
        return engine, await first, await second

    engine, _first, second = asyncio.run(asyncio.wait_for(scenario(), 20.0))
    assert second["admitted"] is True and second["reason"] == "", second
    assert len(engine.turns) == 2
    assert l4._WORDS_IN_FLIGHT == {}
