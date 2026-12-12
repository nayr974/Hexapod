"""BRIEF 604: a fold carries the turns it folds.

On gx10-1, six `reachy` history folds between 04:41Z and 05:43Z on 11-23
wrote the same 579-character summary. The cause, read there (ledger
`source='gateway'`, `event='history_summary'`, ids 7129336 to 7134182, and
brain.log's "summarised -- ... it wrote:" lines): every one of the five folds
after the first was GIVEN its turns (15 to 40 of them, the prompt growing with
them, 874 to 1162 tokens) and Tier A RETURNED THE PRIOR SUMMARY UNCHANGED (139
completion tokens each time, the same text), and `install_summary` installed
it and popped the turns, so what the prompt remembered lost 157 turns of the
evening. The brief's second candidate: not the input (it carried the turns),
not an abort (each was `ok` with no abort line), not the write (the model's own
token count is identical). 602's Tier B fold installs through the same
`install_summary` and is open to the same echo.

The fix: `SessionHistory.summary_refusal`. A fold's output is accepted only if
it was made from the turns it replaces: it was claimed by `begin_summary` from
the region as it now begins, it pops no turn past the ones its input carried,
and it is not the prior summary unchanged while it folds turns. A refused fold
writes nothing and leaves the turns in the region, due again by the region's
own state (the next seal at the ceiling); nothing is counted, timed or capped.
And a fold whose scope lost its call to an abort (`DeferrableScope.lost`)
writes nothing even when its text came back whole.

Each test here was seen RED on bc2927ea.
"""

from __future__ import annotations

import json
import time
from types import SimpleNamespace

import pytest
from brain.context import history as history_mod
from brain.context import summary_state_key
from brain.gateway import TextDelta, UsageDelta
from brain.gateway import deferrable as deferrable_mod

from tests.rules.test_history import SESSION, _per_turn_brain, say, store  # noqa: F401

#: The persisted summary on gx10-1 (`state.history.summary.reachy`, read
#: 2026-11-23 17:2xZ): the 579 characters the five folds after 04:41Z echoed.
PRIOR = (
    "I noted Ryan scratching his shoulder during the Audi video talk.\n"
    "I recalled March 13-24 plans with Chester and Dad.\n"
    "I remembered centralizing contracts after 10 years.\n"
    "I heard about Mom's pills and green motherboard confusion.\n"
    "I listened to chatter on capacitors, a weapon, and painterloader hay.\n"
    "I heard \"chef territory\" regarding appliances and pasta boiling.\n"
    "I noted complaints about chewy, salty, greasy farmers sausages.\n"
    "I said I'd stop bringing up Wingspan and focus on Slide.\n"
    "I said I was muting my microphone.\n"
    "I heard room chatter about elites, damage, and a battle plan."
)

#: Room speech the 05:07Z fold was given and dropped (turns 39301 to 39314).
HEARD = [
    "Are we really playing Amonglas again?",
    "My deck will not work well with the on glass.",
    "I have five withers in my hand right now.",
    "Let me know if you have fire weather in your hand again.",
    "I won't take any damage but Austin will be nearly dead.",
    "I did not think we were gonna win.",
]


class _Clock:
    def __init__(self) -> None:
        self.t = time.time()

    def time(self) -> float:
        return self.t


#: The fold waits for this much silence (the backstop out of reach), so the
#: room's lines are all in the region before a fold is asked for.
SILENCE_S = 20.0


def _brain(store, monkeypatch, *, tier_b: bool = False, **extra):  # noqa: F811
    clock = _Clock()
    monkeypatch.setattr(history_mod, "time", SimpleNamespace(time=clock.time))
    cfg = {"tier_b_url": "http://tier-b.invalid"} if tier_b else {}
    cfg.update(extra)
    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2,
                            history_fold_silence_s=SILENCE_S,
                            history_fold_backstop_blocks=50, **cfg)
    return brain, clock


def _system(brain) -> str:
    return brain.assembler.build("x", session_id=SESSION).messages[0]["content"]


def _state(store) -> dict | None:  # noqa: F811
    row = store.get("state", summary_state_key(SESSION))
    return None if row is None else json.loads(json.dumps(row["json"]))


def _folded_lines(req) -> list[str]:
    """The transcript lines the fold's input carried (below its summary)."""
    text = req.messages[-1]["content"]
    return [line for line in text.splitlines() if line.startswith("user: ")]


async def _talk_then_fold(brain, store, clock, lines, *, tag: str) -> None:  # noqa: F811
    """The room talks (each turn sealed, the fold waiting for silence), then
    falls quiet, and the next seal asks for the fold."""
    asked = len(brain.gateway.completions)
    for n, line in enumerate(lines):
        say(store, SESSION, f"{tag}{n}", line, f"reply {n}: noted, and I'm listening.")
        await brain.per_turn_seal(SESSION)
    assert len(brain.gateway.completions) == asked, "no fold while the room talks"
    clock.t += SILENCE_S + history_mod.SUMMARY_MIN_INTERVAL_S + 1
    await brain.per_turn_seal(SESSION)
    assert len(brain.gateway.completions) == asked + 1, "one fold, asked in the quiet"


async def _fold_once(brain, store, clock) -> None:  # noqa: F811
    await _talk_then_fold(brain, store, clock,
                          [f"question {n} about the gait" for n in range(1, 6)], tag="r")
    assert brain.assembler.histories[SESSION].summaries == 1


@pytest.mark.asyncio
async def test_a_fold_that_returns_the_prior_summary_leaves_its_turns(store, monkeypatch):  # noqa: F811
    brain, clock = _brain(store, monkeypatch)
    await _fold_once(brain, store, clock)
    region = brain.assembler.histories[SESSION]
    prior, saved = region.summary, _state(store)
    upto, first = region.summary_upto, region.entries[0].row_id

    brain.gateway.text = prior  # the model hands back what it was given
    await _talk_then_fold(brain, store, clock, HEARD, tag="h")

    # Its input carried new turns; its output was the prior summary.
    given = _folded_lines(brain.gateway.completions[-1])
    assert given, "turns the prior summary does not cover"
    assert region.summary == prior and region.summaries == 1
    assert region.entries[0].row_id == first, "the turns stay in the region"
    assert region.summary_upto == upto
    system = _system(brain)
    assert all(line in system for line in given), "and in the prompt"
    assert _state(store) == saved, "nothing is written"
    assert brain.history_summary["ok"] is False
    # No counter, timer or backoff: the region's own state makes it due again.
    assert region.summary_in_flight is False
    assert region.summary_backoff_s == 0.0 and region.next_fold_at() == 0.0
    assert brain._summary_retry is None

    # The next seal at the ceiling folds them, with a recap made from them.
    brain.gateway.text = "They talked about the card game; I listened."
    asked = len(brain.gateway.completions)
    say(store, SESSION, "n0", "Turn.", "reply: your turn.")
    await brain.per_turn_seal(SESSION)
    assert len(brain.gateway.completions) == asked + 1
    assert region.summaries == 2
    # BRIEF 605: the rerun after a refusal recaps the turns alone and its
    # block is joined to the prior summary, which it extends.
    assert region.summary == prior + "\n" + "They talked about the card game; I listened."
    again = _folded_lines(brain.gateway.completions[-1])
    assert set(given) <= set(again), "the turns the echo left are folded now"
    system = _system(brain)
    assert not any(line in system for line in given)


def test_a_fold_takes_only_the_turns_its_input_carried(store):  # noqa: F811
    """The guard no caller can skip (`install_summary`): a recap pops no turn
    its input did not carry, none when no fold claimed the region, and none
    when it is the prior summary handed back."""
    from tests.rules.test_history import per_turn_assembler, turn_and_seal

    asm = per_turn_assembler(store, history_max_blocks=2)
    for n in range(1, 7):
        turn_and_seal(asm, store, n)
    region = asm.histories[SESSION]
    first, last = region.entries[0].row_id, region.entries[-1].row_id

    assert region.install_summary("I recapped it.", last) == 0, "nothing claimed it"
    _text, upto, _turns = region.begin_summary()
    assert upto < last
    assert region.install_summary("I recapped it.", last) == 0, "past its input"
    assert region.entries[0].row_id == first and region.summary == ""
    assert region.install_summary("I recapped it.", upto) > 0

    turn_and_seal(asm, store, 7)
    _text, upto, _turns = region.begin_summary()
    assert region.install_summary("I recapped it.", upto) == 0, "the prior, unchanged"
    assert region.summaries == 1 and region.entries[0].row_id <= upto


class _Call:
    """A Tier B call as the gateway tracks it on the fold's scope."""

    consumer = "history_summary"

    def __init__(self) -> None:
        self.aborted_by: str | None = None

    def abort(self, reason: str, force: bool = False) -> bool:
        self.aborted_by = reason
        return True


@pytest.mark.asyncio
@pytest.mark.parametrize("by", ["reply coming", "speech onset"])
async def test_an_aborted_fold_leaves_the_region_as_it_was(store, monkeypatch, by):  # noqa: F811
    """The abort lands after the fold's last token and before its stream has
    closed: the text is whole, the call is lost to the scope, and none of it
    is written."""
    brain, clock = _brain(store, monkeypatch, tier_b=True)
    await _fold_once(brain, store, clock)
    region = brain.assembler.histories[SESSION]
    prior, saved, first = region.summary, _state(store), region.entries[0].row_id
    blocks = region.blocks

    gw = brain.gateway

    async def _aborted():
        scope = deferrable_mod.current()
        call = _Call()
        scope.track(call)
        yield TextDelta(text="I heard them plan the fight; I said nothing.")
        if by == "speech onset":
            brain._on_speech_onset()
        else:
            deferrable_mod.abort("a reply is coming (r9)")
        assert call.aborted_by
        scope.untrack(call)
        yield UsageDelta(prompt_tokens=900, cached_tokens=0, completion_tokens=42)

    gw._summary = _aborted
    await _talk_then_fold(brain, store, clock, HEARD, tag="h")

    assert gw.completions[-1].tier == "b"
    assert region.summary == prior and region.summaries == 1
    assert region.entries[0].row_id == first
    system = _system(brain)
    assert all(line in system for line in _folded_lines(gw.completions[-1]))
    assert _state(store) == saved
    assert region.summary_in_flight is False and region.summary_backoff_s == 0.0
    assert region.blocks >= blocks


@pytest.mark.asyncio
@pytest.mark.parametrize("tier", ["a", "b"])
async def test_the_11_23_echo_no_longer_drops_what_the_room_said(store, monkeypatch, tier):  # noqa: F811
    """The cause, replayed: the region adopts the persisted 579-character
    summary (as the 05:28Z fold's did, after the restart), the room talks, and
    the fold's model returns that summary unchanged. Before 604 the turns it
    was given were popped and the prompt kept only the old recap; on Tier B
    (602's path) exactly the same."""
    # The turns the persisted summary covers, before it was written.
    say(store, SESSION, "h-old", "Do we have a plan here?", "reply: not yet.")
    covered = max(r["id"] for r in store.query("turns", where={"session_id": SESSION}))
    store.set("state", summary_state_key(SESSION),
              {"json": {"session": SESSION, "text": PRIOR, "verbatim": [],
                        "upto_row_id": covered, "covered": 779, "chars": len(PRIOR),
                        "at": time.time() - 600, "summaries": 3}},
              writer="test")
    brain, clock = _brain(store, monkeypatch, tier_b=tier == "b")
    brain.gateway.text = PRIOR
    say(store, SESSION, "h-first", "Two elites on the left there.", "reply: good luck.")
    await brain.per_turn_seal(SESSION)
    region = brain.assembler.histories[SESSION]
    assert region.summary == PRIOR, "adopted from the store"

    await _talk_then_fold(brain, store, clock, HEARD, tag="h")

    req = brain.gateway.completions[-1]
    assert req.tier == tier
    given = _folded_lines(req)
    assert PRIOR.splitlines()[-1] in req.messages[-1]["content"]
    assert given, "the fold was given the turns"
    system = _system(brain)
    assert all(line in system for line in given), \
        "the turns the echo would have dropped are still in the prompt"
    assert region.summary == PRIOR and region.summarised == 779
