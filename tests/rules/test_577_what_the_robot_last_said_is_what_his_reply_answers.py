"""BRIEF 577: what the robot last said to him is what his reply answers.

Decision 206. 11-21 23:01 local: on his arrival the robot said "[EMOTION:happy]
Back again. [LOOK:ryan]", he said "Yes, robot.", and it answered "Yes to what?
You've been saying yes to things I haven't asked." The request carried no
assistant message at all: the greeting was one `reachy:` line of the history
region inside the SYSTEM message, and his words closed a user message that
opened with the clock, the room and the Self block.

Now every line the robot said aloud on the session since his previous turn is
its own assistant message, oldest first, directly before his user message,
and the per-turn context is a user message of its own before the line
(`assembly.TURN_CONTEXT_HEADER`), below the unchanged system message.

DOUBLES ONLY: a real `Store` under tmp_path, the real `ContextAssembler` and
`HistorySource`, the real speech-outcome recorder, a word-count tokenizer.
Every arm was seen to fail on the pre-577 tree.
"""

from __future__ import annotations

import pathlib
from types import SimpleNamespace

import pytest
from brain.context import history as history_mod
from brain.context.assembly import (
    BID_CAUSE_SLOT,
    TURN_CONTEXT_HEADER,
    ContextAssembler,
    LiveBlockSource,
)
from brain.mind_loop import speech_outcome
from brain.row_keys import system_sha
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
                           history=history_mod.HistorySource(store),
                           history_layout=history_mod.LAYOUT_PER_TURN)
    asm.align(stub_tokens)
    return asm


def his(store, run: str, text: str) -> int:
    return store.append("turns", {"session_id": SESSION, "role": "user", "text": text,
                                  "source": "voice", "run_id": run}, writer="test")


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


def turn(asm, store, words: str, run: str = "rnow"):
    """His turn in hand: the row persisted, then the request built."""
    his(store, run, words)
    return asm.build(words, speaker="Ryan", session_id=SESSION)


def roles(built) -> list[str]:
    return [m["role"] for m in built.messages]


def context(built) -> str:
    """The per-turn context's own message, or ""."""
    head = built.messages[1]
    return head["content"] if head["role"] == "user" and head["content"].startswith(
        TURN_CONTEXT_HEADER) else ""


def assert_answers(built, *lines: str, words: str) -> None:
    assert roles(built) == ["system", "user", *["assistant"] * len(lines), "user"], (
        "the robot's line is not its own turn directly before his")
    assert context(built), "the per-turn context is not its own message before the line"
    assert [m["content"] for m in built.messages[2:-1]] == list(lines)
    assert built.messages[-1]["content"] == f"Ryan: {words}", (
        "something stands between the robot's line and his words")


# ------------------------------------------------------------- the live shape


def test_the_arrival_greeting_is_the_turn_his_yes_answers(store):
    asm = assembler(store)
    reply(store, "r1", "hi robot", "Hi Ryan.")
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "(he left)",
                           "source": "overheard"}, writer="test")
    robot(store, "rp", "presence", GREETING, note="[camera-presence] Ryan just arrived")
    seal(asm)
    built = turn(asm, store, "Yes, robot.")
    assert_answers(built, GREETING, words="Yes, robot.")
    assert "## Now" in context(built), "the clock did not move to the context message"
    assert "## Now" not in built.messages[-1]["content"]
    assert "## Now" not in built.messages[0]["content"], "the context entered the prefix"
    assert built.said == (GREETING,)


@pytest.mark.parametrize("source,said", [
    ("social", "Did you ever finish that book about the lighthouse keeper?"),  # raised question
    ("social", "I found out what the MoFi sticker means."),  # a bid's remark
    ("timer", "Your tea has been steeping for four minutes."),  # reminder / timer
    ("social", "It's past one. I'll be quiet now; goodnight."),  # the night note
    ("iv_proposal_deliver", "That song again. You must like the bridge."),  # a reaction
])
def test_every_unprompted_line_is_the_turn_he_answers(store, source, said):
    asm = assembler(store)
    reply(store, "r1", "what are you up to", "Not much, watching the room.")
    robot(store, "rb", source, said)
    seal(asm)
    built = turn(asm, store, "Yeah.")
    # The reply to his last turn and the line after it, in the order said.
    assert_answers(built, "Not much, watching the room.", said, words="Yeah.")


def test_an_ordinary_reply_is_the_turn_his_next_words_answer(store):
    asm = assembler(store)
    reply(store, "r1", "what is that sticker", "It means a half-speed master.")
    seal(asm)
    built = turn(asm, store, "Really?")
    assert_answers(built, "It means a half-speed master.", words="Really?")


def test_two_unprompted_lines_in_a_row_are_two_turns_in_order(store):
    asm = assembler(store)
    reply(store, "r1", "hello", "Hello.")
    robot(store, "rb1", "social", "The light changed outside.")
    robot(store, "rb2", "social", "Are you heading out later?")
    seal(asm)
    built = turn(asm, store, "No.")
    assert_answers(built, "Hello.", "The light changed outside.",
                   "Are you heading out later?", words="No.")


# ------------------------------------------------------ delivered words only


class Progress:
    def __init__(self, spoken: int, emitted: int) -> None:
        self.spoken_chars, self.emitted_chars = spoken, emitted


def test_a_line_his_barge_in_cut_ends_where_it_was_cut(store):
    asm = assembler(store)
    reply(store, "r1", "hello", "Hello.")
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
    assert roles(built)[-2:] == ["assistant", "user"]
    assert cut.startswith("[EMOTION:curious] I was reading about lighthouses")
    assert "keepers who lived there" not in cut, "the unheard rest of the line was given"
    assert cut.endswith(history_mod.SAID_CUT_MARK), "the cut line does not read as cut"


def test_an_undelivered_line_and_an_inner_life_line_are_not_turns(store):
    asm = assembler(store)
    reply(store, "r1", "hello", "Hello.")
    robot(store, "rx", "social", "This one never reached the speaker.", outcome="cancelled")
    robot(store, "ri", "inner_life", "He seems tired tonight.", outcome=None,
          note="[thought to itself]")
    robot(store, "rj", "inner_life", "I wonder what he reads.", session="reachy-iv",
          outcome=None)
    seal(asm)
    built = turn(asm, store, "Mm.")
    assert_answers(built, "Hello.", words="Mm.")
    text = "\n".join(m["content"] for m in built.messages[1:])
    assert "never reached" not in text and "tired tonight" not in text
    assert "what he reads" not in "\n".join(m["content"] for m in built.messages)


def test_a_line_said_before_his_arrival_was_said_to_nobody(store):
    asm = assembler(store)
    robot(store, "rb", "social", "Anyone there?")
    robot(store, "rp", "presence", GREETING, note="[camera-presence] Ryan just arrived")
    seal(asm)
    built = turn(asm, store, "Yes, robot.")
    assert_answers(built, GREETING, words="Yes, robot.")


def test_a_wordless_act_is_no_turn_and_its_cause_slot_stays(store):
    asm = assembler(store, Live(store, CAUSE))
    reply(store, "r1", "morning", "Morning.")
    # No mark yet: the tags alone say nothing was said aloud.
    robot(store, "rg", "social", "[LOOK:ryan] [EMOTION:curious]", outcome=None)
    seal(asm)
    built = turn(asm, store, "What's up?")
    assert_answers(built, "Morning.", words="What's up?")
    assert BID_CAUSE_SLOT in built.slot_names and built.bid_cause is not None
    assert CAUSE in context(built)


# ----------------------------------------------------- the cache, and restart


def test_the_cached_prefix_is_as_long_as_it_was(store):
    asm = assembler(store)
    reply(store, "r1", "what is that sticker", "It means a half-speed master.")
    seal(asm)
    warm = asm.build("", session_id=SESSION, sealed_only=True)
    built = turn(asm, store, "Really?")
    assert built.said, "the ordinary turn did not take the said shape"
    assert built.messages[0]["content"] == warm.messages[0]["content"], (
        "the system message is not the warm's: the cached prefix moved")
    assert built.prefix_tokens == warm.prefix_tokens
    assert system_sha(built.messages) == system_sha(warm.messages)


def test_the_line_is_in_the_message_list_after_a_restart(store):
    reply(store, "r1", "hello", "Hello.")
    robot(store, "rp", "presence", GREETING)
    his(store, "rnow", "Yes, robot.")
    first = assembler(store).build("Yes, robot.", speaker="Ryan", session_id=SESSION)
    again = assembler(store).build("Yes, robot.", speaker="Ryan", session_id=SESSION)
    assert first.messages[1:] == again.messages[1:]
    assert_answers(again, GREETING, words="Yes, robot.")


def test_a_turn_with_no_line_before_it_keeps_the_two_message_shape(store):
    asm = assembler(store)
    built = turn(asm, store, "hello")
    assert roles(built) == ["system", "user"]
    assert "## Now" in built.messages[-1]["content"]
    assert TURN_CONTEXT_HEADER not in built.messages[-1]["content"]


def test_the_stamp_spellings_agree():
    assert history_mod.SPEECH_OUTCOME_EVENT == speech_outcome.LEDGER_EVENT
    assert history_mod.SPEECH_OUTCOME_SPOKEN_CHARS == speech_outcome.SPOKEN_CHARS_KEY


def test_the_console_shows_the_messages_as_they_were_sent(store):
    from brain.console import prompt_views

    asm = assembler(store)
    robot(store, "rp", "presence", GREETING)
    built = turn(asm, store, "Yes, robot.")
    body = prompt_views.payload(asm.prompts.latest(SESSION))
    sent = [(m["role"], m["content"]) for m in built.messages]
    assert [(m["role"], m["text"]) for m in body["messages"]] == sent
    head = body["messages"][1]
    assert {b["name"] for b in head["blocks"]} >= {"now"}, (
        "the context message's slots are not spans of it")
    assert [b["name"] for b in body["messages"][-1]["blocks"]] == ["user"]
