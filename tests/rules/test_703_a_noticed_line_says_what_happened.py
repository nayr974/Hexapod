"""BRIEF 703, landing A: a noticed line says what happened.

Results 700 (branch `review/700-noticed-lines`) read 150 thoughts against
what each pass was shown. Three of its proposals are built here:

3. ONE UTTERANCE IS SHOWN ONCE: never as both overheard and his turn (6
   passes were). The ORDER MARKS this landing first built (the starting turn
   marked, its reply "I said, after it:") were taken out on planning's
   ruling after bench/703a: on 700's faithful 50, three samples each, they
   added worse reads (13-15 per 50 against 11-13 without them) and stopped
   no reversal (3 reads shaped "after I ..." with them, 4 without). Prompt
   rule 8 names the order instead.
4. A RULE FOR SPEECH beside the gesture rule: an answer is never
   "ignoring"; a change of subject after minutes is no refusal; a read of his
   attitude needs his words to hold it -- each with a bad example close to
   one of 700's own wrong reads.
5. THE "Just noticed" LINE NAMES ITS SOURCE (his words, the camera's account,
   its own thought), and a thing the camera gave is to be said as seen. In
   the tail: the sealed prefix is byte-identical whatever the source.

Every instant is derived from a row this file seeds; no date literal. The
Tier B client is faked; no model is called.
"""

from __future__ import annotations

import pathlib
import time

import pytest
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource
from mind.common import read_state

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_457_the_subconscious_notices import (
    SESSION,
    bench,
    sc,
    sev,
    store,  # noqa: F401 - the fixture
    thought,
    user_text,
)

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPT = REPO / "prompts" / "subconscious.md"


def his(store, text: str, *, run_id: str) -> int:  # noqa: F811
    return store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                                  "text": text, "run_id": run_id}, writer="test")


def reply(store, text: str, *, run_id: str) -> int:  # noqa: F811
    return store.append("turns", {"session_id": SESSION, "role": "assistant", "text": text,
                                  "run_id": run_id}, writer="test")


def overheard(store, text: str) -> int:  # noqa: F811
    return store.append("turns", {"session_id": SESSION, "role": "user",
                                  "source": "overheard", "text": text}, writer="test")


def he_said(text: str) -> list[str]:
    """BRIEF 956: the talk, both sides, under THE TALK."""
    block = text.split("\nTHE TALK\n", 1)[1]
    out = []
    for line in block.splitlines():
        if not line[:1].isdigit():
            break
        out.append(line)
    return out


def events_block(text: str) -> list[str]:
    block = text.split("\nEVENTS\n", 1)[1]
    out = []
    for line in block.splitlines():
        if not line.startswith("- "):
            break
        out.append(line)
    return out


# ------------------------------------------------ (3) HE SAID shows the order


@pytest.mark.asyncio
async def test_he_said_carries_no_order_mark(store):  # noqa: F811
    """Planning's ruling on bench/703a: the marks cost faithful reads and
    stopped no reversal, so the exchange renders as 464 made it."""
    mod = sc()
    fac, gw, _box = bench(store, [thought("notice")])
    turn = his(store, "How do you rub it?", run_id="r2")
    reply(store, "With my little stubby arms, that's how.", run_id="r2")
    await fac.run()
    await fac._task
    #: BRIEF 956 (a) and its rework: one numbered list, each line its
    #: speaker from the row; the order is the numbers.
    lines = he_said(user_text(gw.calls[0]))
    assert turn and lines == ["1. just now, Ryan (spoken): How do you rub it?",
                              "2. just now, me (my reply): With my little stubby arms, "
                              "that's how."]
    assert not hasattr(mod, "STARTED_MARK") and not hasattr(mod, "he_said")


@pytest.mark.asyncio
async def test_an_overheard_piece_of_his_turn_is_not_shown_beside_it(store):  # noqa: F811
    """700's S025: two overheard partials and the turn itself, read as "he
    calls me buddy bot again"; and S079's "Roman" for "robot"."""
    fac, gw, _box = bench(store, [thought("notice")])
    overheard(store, "What's going on, buddy bot?")
    overheard(store, "Preachy, what's going on, buddy bot?")
    overheard(store, "the kettle is on downstairs")
    turn = his(store, "Reachy, what's going on, buddy bot?", run_id="r1")
    await fac.run()
    await fac._task
    text = user_text(gw.calls[0])
    shown = events_block(text)
    #: BRIEF 956 REWORK: the overheard line and his turn are lines of THE
    #: TALK, each pointed at, each under its row's speaker; the partials of
    #: his turn are in neither.
    assert sorted(shown) == ["- line 1, in THE TALK below", "- line 2, in THE TALK below"]
    assert he_said(text) == [
        "1. just now, someone else (overheard, not said to you): the kettle is on downstairs",
        "2. just now, Ryan (spoken): Reachy, what's going on, buddy bot?"]
    assert turn and text.count("buddy bot") == 1


@pytest.mark.asyncio
async def test_an_overheard_echo_alone_of_a_turn_under_he_said_starts_no_call(store):  # noqa: F811
    mod = sc()
    fac, gw, _box = bench(store, [thought("feel")])
    his(store, "What have you been thinking about robot?", run_id="r1")
    fac.read_rows(fac.now())
    overheard(store, "What have you been thinking about, Roman?")
    got = await fac.run()
    if got.get("started"):
        await fac._task
    assert gw.calls == []
    assert mod.same_utterance("What have you been thinking about, Roman?",
                              "What have you been thinking about robot?")
    assert not mod.same_utterance("did you see the game", "What have you been thinking about")


def test_an_overheard_line_far_in_time_from_his_turn_is_shown():
    mod = sc()
    heard = mod.Event(mod.EV_OVERHEARD, "turns", 3, 'overheard: "hey robot"', 0.5, 100.0,
                      words="hey robot")
    talk = [mod.Said(1, "[t1] 5 min ago: hey robot", at=100.0 - 300, words="hey robot")]
    assert mod.without_his_echo([heard], talk) == [heard]
    near = [mod.Said(1, "[t1] just now: hey robot", at=100.0 - 5, words="hey robot")]
    assert mod.without_his_echo([heard], near) == []


# -------------------------------------------------- (4) a rule for speech


def prompt_text() -> str:
    return sc().load_prompt(str(REPO / "prompts"))


def test_the_prompt_says_an_answer_is_never_ignoring_and_a_late_change_is_no_refusal():
    text = prompt_text()
    assert 'AN ANSWER IS NEVER "IGNORING"' in text
    assert "A CHANGE OF SUBJECT AFTER MINUTES IS NO REFUSAL" in text
    assert "AN ATTITUDE NEEDS HIS WORDS TO HOLD IT" in text
    assert "MIND THE ORDER" in text
    assert "the turn that started this pass" not in text and "I said, after it:" not in text


def test_each_speech_rule_has_a_bad_example_close_to_a_700_read():
    text = prompt_text()
    examples = text[text.index("EXAMPLES."):]
    for bad in ("he asks how I rub it, after I said stubby arms",
                "he praises the brand, ignoring my question",
                "he asks what I've been thinking about, ignoring my last answer",
                "he calls me robot, the label he's been testing"):
        assert f'BAD: {{"thought": "{bad}"' in examples, bad


def test_the_builder_note_says_where_the_prompt_sits():
    text = prompt_text()
    #: The builder note says where the file sits and when an edit lands.
    raw = PROMPT.read_text(encoding="utf-8")
    note = raw[:raw.index("-->")]
    assert "not in the reply's sealed prefix" in note and "restart" in note
    assert "not in the reply's sealed prefix" not in text, "the note never reaches the model"


# ------------------------------------- (5) the line says where it came from


def stub_tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


def assembler(store) -> ContextAssembler:  # noqa: F811
    return ContextAssembler(REPO / "prompts", count_tokens=stub_tokens,
                            live=LiveBlockSource(store, count_tokens=stub_tokens),
                            history=HistorySource(store))


@pytest.mark.parametrize(("kinds", "source"), [
    (("his_turn",), "his words"),
    (("sev",), "camera"),
    (("look",), "camera"),
    (("his_turn", "enter"), "his words and camera"),
    (("overheard",), "overheard"),
    (("inner_life",), "own thought"),
    (("ended", "soma"), "own thought"),
    ((), ""),
])
def test_the_source_is_what_started_the_pass(kinds, source):
    mod = sc()
    events = [mod.Event(k, "ledger", i, "x", 0.5, 0.0) for i, k in enumerate(kinds)]
    assert mod.noticed_source(events) == source


@pytest.mark.asyncio
async def test_a_pass_writes_its_source_on_the_surface(store):  # noqa: F811
    from brain.context.blocks import NOTICED_RECENT, NOTICED_SOURCE, SUBCONSCIOUS_SURFACE_KEY

    fac, _gw, _box = bench(store, [thought("notice", 6, text="a red box in his hand")])
    sev(store, "Ryan holds a red box")
    await fac.run()
    await fac._task
    surface = read_state(store, SUBCONSCIOUS_SURFACE_KEY)
    assert surface[NOTICED_SOURCE] == "camera"
    assert surface[NOTICED_RECENT][-1][NOTICED_SOURCE] == "camera"


def test_a_camera_line_is_said_as_seen_and_a_sourceless_one_as_before():
    from brain.context.blocks import NOTICED_PREFIX, render_noticed

    now = 1000.0
    entry = {"text": "a red box in his hand", "at": now - 5, "strength": 6, "kind": "notice"}
    assert render_noticed(entry, now=now) == NOTICED_PREFIX + "a red box in his hand"
    seen = render_noticed({**entry, "source": "camera"}, now=now)
    assert seen.endswith(": a red box in his hand") and "camera" in seen
    assert "what it looked like" in seen and "never as fact" in seen
    heard = render_noticed({**entry, "source": "his words"}, now=now)
    assert heard == "Just noticed, from his words (he told me): a red box in his hand"
    own = render_noticed({**entry, "source": "own thought"}, now=now)
    assert "my own thought" in own and "camera" in own and "never as fact" not in own
    both = render_noticed({**entry, "source": "his words and camera"}, now=now)
    assert "his words" in both and "what it looked like" in both


def a_turn_stamp(store) -> float:  # noqa: F811
    from brain.context.blocks import as_epoch

    time.sleep(0.01)
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "hi",
                           "speaker": "Ryan", "source": "voice"}, writer="test")
    rid = store.append("turns", {"session_id": SESSION, "role": "assistant", "text": "Hey."},
                       writer="test")
    row = next(r for r in store.query("turns", order="id desc", limit=4) if r["id"] == rid)
    return float(as_epoch(row["ts"]))


def test_the_source_rides_the_tail_and_the_sealed_prefix_is_byte_identical(store):  # noqa: F811
    from brain.context.blocks import SUBCONSCIOUS_SURFACE_KEY
    from mind.common import write_state

    reply_at = a_turn_stamp(store)
    asm = assembler(store)
    asm.align(stub_tokens)
    built = {}
    for source in ("", "camera", "his words", "own thought"):
        entry = {"text": "a red box in his hand", "at": reply_at + 1, "strength": 6,
                 "kind": "notice", "ledger_id": 7, **({"source": source} if source else {})}
        write_state(store, SUBCONSCIOUS_SURFACE_KEY, {**entry, "recent": [entry]},
                    writer="test")
        built[source] = asm.build("What's that?", now=reply_at + 2, speaker="Ryan",
                                  session_id=SESSION)
    tail = built["camera"].messages[-1]["content"]
    assert "Just noticed, from the camera's account" in tail
    assert "what it looked like" in tail
    assert "Just noticed, from his words (he told me): a red box" in \
        built["his words"].messages[-1]["content"]
    heads = {s: ctx.messages[0]["content"].encode() for s, ctx in built.items()}
    assert len(set(heads.values())) == 1, "the sealed prefix moved with the source"
    assert "a red box" not in built["camera"].messages[0]["content"]
    assert "what it looked like" not in built["camera"].messages[0]["content"]
    assert len({ctx.prefix_tokens for ctx in built.values()}) == 1
