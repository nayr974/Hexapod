"""BRIEF 577: what the robot last said to him is what his reply answers.

Decision 206. 11-21 23:01 local: on his arrival the robot said "[EMOTION:happy]
Back again. [LOOK:ryan]", he said "Yes, robot.", and it answered "Yes to what?
You've been saying yes to things I haven't asked." The request carried no
assistant message at all: the greeting was one `reachy:` line of the history
region inside the SYSTEM message, and his words closed a user message that
opened with the clock, the room and the Self block.

Now (planning's ruling (a)) the END of the conversation -- since the idle
gap, his arrival, at most `history.TAIL_MAX` messages -- is the message list:
his turns as user messages, the robot's delivered lines as assistant
messages, both speakers in true order, ending with his words now. Those rows
are HELD OUT of the system message's history region, so nothing appears
twice, and join it at its end when they leave the tail. The per-turn context
is the system message's last section (`row_keys.TURN_CONTEXT_DELIM`), above
the tail and below the seal.

DOUBLES ONLY: a real `Store` under tmp_path, the real `ContextAssembler` and
`HistorySource`, the real speech-outcome recorder, a word-count tokenizer.
Every arm was seen to fail on the pre-577 tree.
"""

from __future__ import annotations

import pathlib
from types import SimpleNamespace

import pytest
from brain.context import history as history_mod
from brain.context.assembly import BID_CAUSE_SLOT, ContextAssembler, LiveBlockSource
from brain.mind_loop import speech_outcome
from brain.row_keys import TURN_CONTEXT_DELIM, system_sha
from brain.store import Store

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"
BLOCK = 1600
GREETING = "[EMOTION:happy] Back again. [LOOK:ryan]"
CAUSE = ("You glanced at Ryan just now because you wondered what he was "
         "reading. If asked what's up or why, that is your true answer.")


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-577.db") as s:
        yield s


def stub_tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


class Live(LiveBlockSource):
    """The live source with 556's cause slot open (or shut) by hand."""

    def __init__(self, store, cause: str = "") -> None:
        super().__init__(store, count_tokens=stub_tokens)
        self.cause = cause

    def bid_cause(self, now: float):
        if not self.cause:
            return "", None
        return self.cause, {"at": now, "state": "composed", "text": self.cause}


def assembler(store, live=None) -> ContextAssembler:
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens, block=BLOCK,
                           live=live if live is not None else Live(store),
                           history=history_mod.HistorySource(store, tail=True),
                           history_layout=history_mod.LAYOUT_PER_TURN)
    asm.align(stub_tokens)
    return asm


def his(store, run: str, text: str) -> int:
    """His turn as the brain writes it (the tag the binder names him by)."""
    return store.append("turns", {"session_id": SESSION, "role": "user", "text": text,
                                  "source": "voice", "run_id": run, "speaker": "Ryan"},
                        writer="test")


def robot(store, run: str, source: str, said: str, *, outcome: str | None = "spoken",
          session: str = SESSION, note: str = "(the directive)") -> int:
    """A robot-path run as the engine writes it: its note row, then its reply."""
    store.append("turns", {"session_id": session, "role": "user", "text": note,
                           "source": source, "run_id": run}, writer="test")
    turn_id = store.append("turns", {"session_id": session, "role": "assistant",
                                     "text": said, "run_id": run}, writer="test")
    if outcome is not None:
        store.set_speech_outcome(turn_id, outcome=outcome, writer="test")
    return turn_id


def reply(store, run: str, words: str, said: str) -> None:
    his(store, run, words)
    turn_id = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                     "text": said, "run_id": run}, writer="test")
    store.set_speech_outcome(turn_id, outcome="spoken", writer="test")


def seal(asm) -> None:
    asm.refresh_history(SESSION)
    asm.seal_history(SESSION, stub_tokens)


def turn(asm, store, words: str, run: str = "rnow", now: float | None = None):
    """His turn in hand: the row persisted, then the request built."""
    his(store, run, words)
    return asm.build(words, speaker="Ryan", session_id=SESSION, now=now)


def roles(built) -> list[str]:
    return [m["role"] for m in built.messages]


def tail(built) -> list[tuple[str, str]]:
    return [(m["role"], m["content"]) for m in built.messages[1:-1]]


def system(built) -> str:
    return built.messages[0]["content"]


def region(built) -> str:
    """The system message without the per-turn section: prefix and history."""
    return system(built).rpartition(TURN_CONTEXT_DELIM)[0] or system(built)


def context(built) -> str:
    return system(built).rpartition(TURN_CONTEXT_DELIM)[2]


def assert_tail(built, *expected: tuple[str, str], words: str) -> None:
    assert tail(built) == list(expected), "the tail is not the conversation's end in order"
    assert built.messages[-1] == {"role": "user", "content": f"Ryan: {words}"}, (
        "something stands between the conversation and his words")
    assert "## Now" in context(built), "the per-turn context is not the system's end"
    for _role, text in expected:
        assert text not in region(built), f"in the history AND the tail: {text!r}"


def ryan(text: str) -> tuple[str, str]:
    return ("user", f"Ryan: {text}")


def robot_says(text: str) -> tuple[str, str]:
    return ("assistant", text)


# ------------------------------------------------------------- the live shape


def test_the_arrival_greeting_is_the_line_his_yes_answers(store):
    asm = assembler(store)
    reply(store, "r1", "hi robot", "Hi Ryan.")
    robot(store, "rp", "presence", GREETING, note="[camera-presence] Ryan just arrived")
    seal(asm)
    built = turn(asm, store, "Yes, robot.")
    assert roles(built) == ["system", "assistant", "user"]
    assert_tail(built, robot_says(GREETING), words="Yes, robot.")
    assert "Hi Ryan." in region(built), "what was said before he came in left the history"
    assert "## Now" not in built.messages[-1]["content"]


@pytest.mark.parametrize("source,said", [
    ("social", "Did you ever finish that book about the lighthouse keeper?"),  # raised question
    ("social", "I found out what the MoFi sticker means."),  # a bid's remark
    ("timer", "Your tea has been steeping for four minutes."),  # reminder / timer
    ("social", "It's past one. I'll be quiet now; goodnight."),  # the night note
    ("iv_proposal_deliver", "That song again. You must like the bridge."),  # a reaction
])
def test_the_tail_is_both_speakers_in_order_ending_with_his_words(store, source, said):
    asm = assembler(store)
    his(store, "r1", "what are you up to")
    reply_row = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                       "text": "Not much, watching the room.",
                                       "run_id": "r1"}, writer="test")
    store.set_speech_outcome(reply_row, outcome="spoken", writer="test")
    robot(store, "rb", source, said)
    seal(asm)
    built = turn(asm, store, "Yeah.")
    assert_tail(built, ryan("what are you up to"), robot_says("Not much, watching the room."),
                robot_says(said), words="Yeah.")


def test_nothing_appears_twice(store):
    asm = assembler(store)
    lines = []
    for i in range(3):
        his(store, f"r{i}", f"question number {i} about the kettle")
        row = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                     "text": f"answer number {i} about the kettle",
                                     "run_id": f"r{i}"}, writer="test")
        store.set_speech_outcome(row, outcome="spoken", writer="test")
        lines += [f"question number {i}", f"answer number {i}"]
        seal(asm)
    robot(store, "rb", "social", "The kettle is boiling.")
    seal(asm)
    built = turn(asm, store, "Thanks.")
    whole = "\n".join(m["content"] for m in built.messages)
    for text in [*lines, "The kettle is boiling.", "Thanks."]:
        assert whole.count(text) == 1, f"{text!r} appears {whole.count(text)} times"


def test_two_unprompted_lines_in_a_row_are_two_turns_in_order(store):
    asm = assembler(store)
    robot(store, "rb1", "social", "The light changed outside.")
    robot(store, "rb2", "social", "Are you heading out later?")
    seal(asm)
    built = turn(asm, store, "No.")
    assert_tail(built, robot_says("The light changed outside."),
                robot_says("Are you heading out later?"), words="No.")


def test_the_tail_never_opens_on_a_reply_without_its_question(store):
    asm = assembler(store)
    for i in range(history_mod.TAIL_MAX):
        his(store, f"r{i}", f"line {i} of his")
        row = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                     "text": f"reply {i} of mine", "run_id": f"r{i}"},
                           writer="test")
        store.set_speech_outcome(row, outcome="spoken", writer="test")
        seal(asm)
    # One unprompted line more, so the cap falls between a question and its reply.
    robot(store, "rb", "social", "The rain stopped.")
    seal(asm)
    built = turn(asm, store, "and then?")
    got = tail(built)
    assert 0 < len(got) <= history_mod.TAIL_MAX
    assert got[0][0] == "user", "the tail opens on an answer whose question it left out"
    whole = "\n".join(m["content"] for m in built.messages)
    for i in range(history_mod.TAIL_MAX):
        assert whole.count(f"line {i} of his") == 1 and whole.count(f"reply {i} of mine") == 1


# ------------------------------------------------------ delivered words only


class Progress:
    def __init__(self, spoken: int, emitted: int) -> None:
        self.spoken_chars, self.emitted_chars = spoken, emitted


def test_a_line_his_barge_in_cut_ends_where_it_was_cut(store):
    asm = assembler(store)
    recorder = speech_outcome.SpeechOutcomeRecorder(store)
    line = "[EMOTION:curious] I was reading about lighthouses and the keepers who lived there."
    observer = SimpleNamespace(run_id="rb", progress=Progress(spoken=32, emitted=66))
    # The barge lands BEFORE the run's row is written (ruling 3): the mark is
    # held, and applied when the engine persists the reply.
    recorder.note_audio(observer, True, run_id="rb")
    recorder.note_audio(observer, False, "barge_in", run_id="rb")
    turn_id = robot(store, "rb", "social", line, outcome=None)
    assert recorder.apply_pending("rb", turn_id, store=store)
    seal(asm)
    built = turn(asm, store, "Wait, what?")
    cut = built.messages[-2]["content"]
    assert built.messages[-2]["role"] == "assistant"
    assert cut.startswith("[EMOTION:curious] I was reading about lighthouses")
    assert "keepers who lived there" not in cut, "the unheard rest of the line was given"
    assert cut.endswith(history_mod.SAID_CUT_MARK), "the cut line does not read as cut"


def test_an_undelivered_line_and_an_inner_life_line_are_not_turns(store):
    asm = assembler(store)
    robot(store, "ra", "social", "Hello there.")
    robot(store, "rx", "social", "This one never reached the speaker.", outcome="cancelled")
    robot(store, "ri", "inner_life", "He seems tired tonight.", outcome=None,
          note="[thought to itself]")
    robot(store, "rj", "inner_life", "I wonder what he reads.", session="reachy-iv",
          outcome=None)
    seal(asm)
    built = turn(asm, store, "Mm.")
    assert_tail(built, robot_says("Hello there."), words="Mm.")
    whole = "\n".join(m["content"] for m in built.messages)
    assert "never reached" not in whole and "tired tonight" not in whole
    assert "what he reads" not in whole


def test_a_line_said_before_his_arrival_was_said_to_nobody(store):
    asm = assembler(store)
    robot(store, "rb", "social", "Anyone there?")
    robot(store, "rp", "presence", GREETING, note="[camera-presence] Ryan just arrived")
    seal(asm)
    built = turn(asm, store, "Yes, robot.")
    assert_tail(built, robot_says(GREETING), words="Yes, robot.")
    assert "Anyone there?" in region(built)


def test_a_wordless_act_is_no_turn_and_its_cause_slot_stays(store):
    asm = assembler(store, Live(store, CAUSE))
    robot(store, "rm", "social", "Morning.")
    # No mark yet: the tags alone say nothing was said aloud.
    robot(store, "rg", "social", "[LOOK:ryan] [EMOTION:curious]", outcome=None)
    seal(asm)
    built = turn(asm, store, "What's up?")
    assert_tail(built, robot_says("Morning."), words="What's up?")
    assert BID_CAUSE_SLOT in built.slot_names and built.bid_cause is not None
    assert CAUSE in context(built)


# ------------------------------------------- the idle gap, and a restart


def stamped_ago(monkeypatch, seconds: float) -> None:
    """Rows written from here on carry a `ts` `seconds` in the past: the
    store's own stamp, moved, so the test's day is the row's (CLAUDE.md)."""
    import datetime as dt

    from brain.store import store as store_mod

    def utcnow() -> str:
        at = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=seconds)
        return at.isoformat(timespec="milliseconds").replace("+00:00", "Z")

    monkeypatch.setattr(store_mod, "utcnow", utcnow)


def test_after_an_idle_gap_the_old_lines_are_history_not_the_tail(store, monkeypatch):
    asm = assembler(store)
    stamped_ago(monkeypatch, history_mod.TAIL_IDLE_S + 60)
    reply(store, "r1", "what is that sticker", "It means a half-speed master.")
    seal(asm)
    monkeypatch.undo()
    built = turn(asm, store, "hello again")
    assert roles(built) == ["system", "user"], "an exchange past the idle gap is a tail"
    assert "It means a half-speed master." in system(built)


def test_a_restart_inside_the_conversation_rebuilds_the_same_tail(store):
    robot(store, "rp", "presence", GREETING)
    his(store, "rnow", "Yes, robot.")
    first = assembler(store).build("Yes, robot.", speaker="Ryan", session_id=SESSION)
    second = assembler(store).build("Yes, robot.", speaker="Ryan", session_id=SESSION)
    assert tail(first) == tail(second) == [robot_says(GREETING)]


def test_after_a_restart_an_old_greeting_sits_in_the_history_at_its_time(store, monkeypatch):
    stamped_ago(monkeypatch, 3 * 3600)
    robot(store, "rp", "presence", GREETING)
    monkeypatch.undo()
    his(store, "rnow", "Yes, robot.")
    again = assembler(store).build("Yes, robot.", speaker="Ryan", session_id=SESSION)
    assert roles(again) == ["system", "user"], "an old greeting came back as a fresh last line"
    assert "Back again." in system(again), "the old greeting left the history"


# ----------------------------------------------------- the cache


def test_the_system_is_the_warm_and_stays_append_only(store):
    asm = assembler(store)
    warms = []
    for i in range(4):
        reply(store, f"r{i}", f"turn {i} of his", f"reply {i} of mine")
        seal(asm)
        warms.append(asm.build("", session_id=SESSION, sealed_only=True))
        built = turn(asm, store, f"next {i}", run=f"rn{i}")
        assert region(built) == system(warms[-1]), "the turn's prefix is not the warm's"
        assert built.prefix_tokens == warms[-1].prefix_tokens
        assert system_sha(built.messages) == system_sha(warms[-1].messages)
    for a, b in zip(warms, warms[1:], strict=False):
        assert system(b).startswith(system(a)), (
            "a sealed byte moved: the region is not append-only")


def test_a_turn_with_no_tail_keeps_the_two_message_shape(store):
    asm = assembler(store)
    built = turn(asm, store, "hello")
    assert roles(built) == ["system", "user"]
    assert "## Now" in built.messages[-1]["content"]
    assert TURN_CONTEXT_DELIM not in system(built)


def test_the_brain_holds_the_tail_and_the_spellings_agree():
    import inspect
    import re

    from brain.app import Brain
    from brain.mind_loop import deliver

    assert re.search(r"HistorySource\([^)]*\btail=True\)", inspect.getsource(Brain.start)), (
        "the brain's history source does not hold the tail")
    assert history_mod.SPEECH_OUTCOME_EVENT == speech_outcome.LEDGER_EVENT
    assert history_mod.SPEECH_OUTCOME_SPOKEN_CHARS == speech_outcome.SPOKEN_CHARS_KEY
    assert deliver.PROPOSER_SESSION in history_mod.NO_TAIL_SESSIONS
    from brain.social import addressing

    assert history_mod.TAIL_IDLE_S == addressing.AMBIENT_GAP_MIN_S


def test_the_console_shows_the_messages_as_they_were_sent(store):
    from brain.console import prompt_views

    asm = assembler(store)
    robot(store, "rp", "presence", GREETING)
    built = turn(asm, store, "Yes, robot.")
    body = prompt_views.payload(asm.prompts.latest(SESSION))
    sent = [(m["role"], m["content"]) for m in built.messages]
    assert [(m["role"], m["text"]) for m in body["messages"]] == sent
    names = {b["name"] for b in body["messages"][0]["blocks"]}
    assert "now" in names, "the context section's slots are not spans of the system message"
    assert [b["name"] for b in body["messages"][-1]["blocks"]] == ["user"]


def test_room_speech_joins_the_history_at_once_while_the_tail_is_held(store):
    """531's rule under the tail: overheard lines are sealed before he is
    back, though the exchange before them is still the tail."""
    asm = assembler(store)
    reply(store, "r1", "what is that sticker", "It means a half-speed master.")
    heard = [f"and the lights will guide you home verse {i}" for i in range(3)]
    for text in heard:
        store.append("turns", {"session_id": SESSION, "role": "user", "text": text,
                               "source": "overheard", "speaker": "speaker_1"}, writer="test")
    seal(asm)
    warm = asm.build("", session_id=SESSION, sealed_only=True)
    assert all(t in system(warm) for t in heard), "room speech waits behind the tail"
    assert "It means a half-speed master." not in system(warm)
    built = turn(asm, store, "Yeah.")
    assert tail(built) == [ryan("what is that sticker"),
                           robot_says("It means a half-speed master.")]
