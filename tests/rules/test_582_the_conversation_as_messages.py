"""BRIEF 582: the conversation as messages, proven on a bench before it is live.

Decisions 206 and 207; replaces 577 and 578. 577 made the end of the
conversation real messages and 13 of 33 replies then ended after 11-16 tokens
(581 reverted it). The shape that is built here, and benched by
`tools/bench_582.py` before it goes live:

* the tail is FAITHFUL TO WHAT WAS GENERATED: a run that called a tool or
  opened on a promise stays in the system history, a cut line ends where it
  was cut with no mark of its own and the next user message says he cut in;
* the template is WELL FORMED for every tail: one system message, then user
  and assistant alternating, ending on his; an unprompted line gets a
  user-side stand-in;
* APPEND-ONLY WITHIN A RUN (578): the system message is the prefix and the
  region only, the per-turn context is in his last message, and the warm
  carries the tail through the reply.

The 577 tests that still describe the wanted shape are kept here, re-worded
where 582 changed the shape (the stand-in, the cut note, the context's
place). DOUBLES ONLY: a real `Store` under tmp_path, the real
`ContextAssembler` and `HistorySource`, the real speech-outcome recorder, a
word-count tokenizer. Every arm was seen to fail on the reverted tree.
"""

from __future__ import annotations

import pathlib
import random
from types import SimpleNamespace

import pytest
from brain.context import history as history_mod
from brain.context.assembly import (
    BID_CAUSE_SLOT,
    SYSTEM_CONTEXT_HEADER,
    ContextAssembler,
    LiveBlockSource,
)
from brain.mind_loop import speech_outcome
from brain.row_keys import system_sha
from brain.store import Store

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"
BLOCK = 1600
GREETING = "[EMOTION:happy] Back again. [LOOK:ryan]"
CAUSE = ("You glanced at Ryan just now because you wondered what he was "
         "reading. If asked what's up or why, that is your true answer.")


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-582.db") as s:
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


def assembler(store, live=None, *, tail: bool = True) -> ContextAssembler:
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens, block=BLOCK,
                           live=live if live is not None else Live(store),
                           history=history_mod.HistorySource(store, tail=tail),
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


def answer(store, run: str, said: str, outcome: str | None = "spoken") -> int:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                     "text": said, "run_id": run}, writer="test")
    if outcome is not None:
        store.set_speech_outcome(turn_id, outcome=outcome, writer="test")
    return turn_id


def reply(store, run: str, words: str, said: str) -> None:
    his(store, run, words)
    answer(store, run, said)


def searched(store, run: str, words: str, said: str) -> None:
    """A turn whose run called a tool: the call's row, then the reply."""
    his(store, run, words)
    store.append("tool_calls", {"run_id": run, "name": "web_search",
                                "arguments": {"query": words}, "result": {"ok": True}},
                 writer="test")
    answer(store, run, said)


def seal(asm) -> None:
    """As `Brain.reseal_history` does it: a seal only when a line joined."""
    region = asm.refresh_history(SESSION)
    if region is not None and region.needs_reseal:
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


def last(built) -> str:
    return built.messages[-1]["content"]


def assert_tail(built, *expected: tuple[str, str], words: str) -> None:
    assert tail(built) == list(expected), "the tail is not the conversation's end in order"
    assert built.messages[-1]["role"] == "user"
    assert last(built).endswith(f"Ryan: {words}"), "his words do not close the request"
    assert "## Now" in last(built), "the per-turn context is not in his last message"
    assert "## Now" not in system(built), "the per-turn context is in the system message"
    for _role, text in expected:
        if _role == "assistant":
            assert text not in system(built), f"in the history AND the tail: {text!r}"
    assert history_mod.well_formed(built.messages) == []


def ryan(text: str) -> tuple[str, str]:
    return ("user", f"Ryan: {text}")


def robot_says(text: str) -> tuple[str, str]:
    return ("assistant", text)


def stand_in(source: str = "social") -> tuple[str, str]:
    return ("user", history_mod.STAND_IN_BY_SOURCE.get(source, history_mod.STAND_IN_UNPROMPTED))


# ------------------------------------------------------------- the live shape


def test_the_arrival_greeting_is_the_line_his_yes_answers(store):
    asm = assembler(store)
    reply(store, "r1", "hi robot", "Hi Ryan.")
    robot(store, "rp", "presence", GREETING, note="[camera-presence] Ryan just arrived")
    seal(asm)
    built = turn(asm, store, "Yes, robot.")
    assert roles(built) == ["system", "user", "assistant", "user"]
    assert_tail(built, stand_in("presence"), robot_says(GREETING), words="Yes, robot.")
    assert "Hi Ryan." in system(built), "what was said before he came in left the history"
    assert "camera-presence" not in "\n".join(m["content"] for m in built.messages[1:])


@pytest.mark.parametrize("source,said", [
    ("social", "Did you ever finish that book about the lighthouse keeper?"),  # raised question
    ("social", "I found out what the MoFi sticker means."),  # a bid's remark
    ("timer", "Your tea has been steeping for four minutes."),  # reminder / timer
    ("social", "It's past one. I'll be quiet now; goodnight."),  # the night note
    ("iv_proposal_deliver", "That song again. You must like the bridge."),  # a reaction
])
def test_the_tail_is_both_speakers_in_order_ending_with_his_words(store, source, said):
    asm = assembler(store)
    reply(store, "r1", "what are you up to", "Not much, watching the room.")
    robot(store, "rb", source, said)
    seal(asm)
    built = turn(asm, store, "Yeah.")
    assert_tail(built, ryan("what are you up to"), robot_says("Not much, watching the room."),
                stand_in(source), robot_says(said), words="Yeah.")


def test_nothing_appears_twice(store):
    asm = assembler(store)
    lines = []
    for i in range(3):
        reply(store, f"r{i}", f"question number {i} about the kettle",
              f"answer number {i} about the kettle")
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
    assert_tail(built, stand_in(), robot_says("The light changed outside."),
                stand_in(), robot_says("Are you heading out later?"), words="No.")


def test_the_tail_never_opens_on_a_reply_without_its_question(store):
    asm = assembler(store)
    for i in range(history_mod.TAIL_MAX):
        reply(store, f"r{i}", f"line {i} of his", f"reply {i} of mine.")
        seal(asm)
    robot(store, "rb", "social", "The rain stopped.")
    seal(asm)
    built = turn(asm, store, "and then?")
    got = tail(built)
    assert 0 < len(got) <= history_mod.TAIL_MAX + 1
    assert got[0] == ryan(got[0][1][len("Ryan: "):]), "the tail opens on an answer"
    whole = "\n".join(m["content"] for m in built.messages)
    for i in range(history_mod.TAIL_MAX):
        assert whole.count(f"line {i} of his") == 1 and whole.count(f"reply {i} of mine") == 1


# ------------------------------------------------- faithful to what was made


class Progress:
    def __init__(self, spoken: int, emitted: int) -> None:
        self.spoken_chars, self.emitted_chars = spoken, emitted


def test_a_cut_line_ends_where_it_was_cut_and_he_is_said_to_have_cut_in(store):
    """577 showed the cut line ending in a dash, as a complete assistant
    turn: a way of speaking. Now it ends with no mark, and his next message
    opens by saying he talked over it."""
    asm = assembler(store)
    recorder = speech_outcome.SpeechOutcomeRecorder(store)
    line = "[EMOTION:curious] I was reading about lighthouses and the keepers who lived there."
    observer = SimpleNamespace(run_id="rb", progress=Progress(spoken=32, emitted=66))
    recorder.note_audio(observer, True, run_id="rb")
    recorder.note_audio(observer, False, "barge_in", run_id="rb")
    turn_id = robot(store, "rb", "social", line, outcome=None)
    assert recorder.apply_pending("rb", turn_id, store=store)
    seal(asm)
    built = turn(asm, store, "Wait, what?")
    assert built.messages[-2]["role"] == "assistant"
    cut = built.messages[-2]["content"]
    assert cut.startswith("[EMOTION:curious] I was reading about lighthouses")
    assert "keepers who lived there" not in cut, "the unheard rest of the line was given"
    assert not cut.endswith(("—", "-", "...")), "the cut is written as a way of speaking"
    assert last(built).endswith(f"{history_mod.CUT_NOTE}\nRyan: Wait, what?"), (
        "his message does not say he cut in")
    assert history_mod.well_formed(built.messages) == []


def test_a_run_that_called_a_tool_is_shown_with_its_call_and_result(store):
    """581: "Searching", "I'll search", "Doing it" with no call after. A
    reply shown as its spoken words without its call teaches that; the
    bench's first run (r2.2, "Give me a sec, looking it up." then `stop`)
    showed a tail holding no call at all teaches it too."""
    asm = assembler(store)
    reply(store, "r1", "hello", "Hi.")
    searched(store, "r2", "what's the weather in Vancouver",
             "Searching. It's eight degrees and raining.")
    seal(asm)
    built = turn(asm, store, "Thanks.")
    sent = built.messages[1:-1]
    assert [m["role"] for m in sent] == ["user", "assistant", "user", "assistant", "tool",
                                         "assistant"]
    call = sent[3]
    assert call["content"] == "Searching."
    assert call["tool_calls"][0]["function"]["name"] == "web_search"
    assert "Vancouver" in call["tool_calls"][0]["function"]["arguments"]
    assert sent[4]["tool_call_id"] == call["tool_calls"][0]["id"]
    assert '"ok": true' in sent[4]["content"]
    assert sent[5] == {"role": "assistant", "content": "It's eight degrees and raining."}
    assert "eight degrees" not in system(built), "the tool run is in the history AND the tail"
    assert history_mod.well_formed(built.messages) == []
    again = asm.build("Thanks.", speaker="Ryan", session_id=SESSION)
    assert again.messages[:-1] == built.messages[:-1], "the ids moved between two builds"


def test_a_reply_that_stopped_mid_sentence_is_not_a_turn_of_the_tail(store):
    """The live window of 577's cuts (11-22 01:43Z): "What are you up" was
    fed back as a whole assistant turn, and the next reply stopped the same
    way ("I said up to. What are you up to"). It stays in the history."""
    asm = assembler(store)
    robot(store, "rp", "presence", "[EMOTION:sleepy] Hey Ryan.")
    reply(store, "r1", "What's up, robot?", "[EMOTION:thinking] Hey. Not much. Been sitting here.")
    reply(store, "r2", "Yeah.", "[EMOTION:thinking] What are you up")
    seal(asm)
    built = turn(asm, store, "What am I up for?")
    assert all("What are you up" not in text for _r, text in tail(built))
    assert "What are you up" in system(built)
    assert roles(built) == ["system", "user"]
    assert history_mod.ends_a_sentence("[EMOTION:happy] Back again. [LOOK:ryan]")
    assert not history_mod.ends_a_sentence("[EMOTION:sad")


def test_a_bare_promise_is_not_an_assistant_turn_of_the_tail(store):
    asm = assembler(store)
    reply(store, "r1", "look up the score", "Let me look that up.")
    seal(asm)
    built = turn(asm, store, "Well?")
    assert all("look that up" not in text for _r, text in tail(built))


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
    assert_tail(built, stand_in(), robot_says("Hello there."), words="Mm.")
    whole = "\n".join(m["content"] for m in built.messages)
    assert "never reached" not in whole and "tired tonight" not in whole
    assert "what he reads" not in whole


def test_a_line_said_before_his_arrival_was_said_to_nobody(store):
    asm = assembler(store)
    robot(store, "rb", "social", "Anyone there?")
    robot(store, "rp", "presence", GREETING, note="[camera-presence] Ryan just arrived")
    seal(asm)
    built = turn(asm, store, "Yes, robot.")
    assert_tail(built, stand_in("presence"), robot_says(GREETING), words="Yes, robot.")
    assert "Anyone there?" in system(built)


def test_a_wordless_act_is_no_turn_and_its_cause_slot_stays(store):
    asm = assembler(store, Live(store, CAUSE))
    robot(store, "rm", "social", "Morning.")
    robot(store, "rg", "social", "[LOOK:ryan] [EMOTION:curious]", outcome=None)
    seal(asm)
    built = turn(asm, store, "What's up?")
    assert_tail(built, stand_in(), robot_says("Morning."), words="What's up?")
    assert BID_CAUSE_SLOT in built.slot_names and built.bid_cause is not None
    assert CAUSE in last(built)


def test_his_unanswered_turn_joins_his_words_now(store):
    asm = assembler(store)
    reply(store, "r1", "hello", "Hi.")
    his(store, "r2", "are you there")
    answer(store, "r2", "Mm, yes.", outcome="cancelled")
    seal(asm)
    built = turn(asm, store, "robot?")
    assert tail(built) == [ryan("hello"), robot_says("Hi.")]
    assert last(built).endswith("Ryan: are you there\nRyan: robot?")
    assert history_mod.well_formed(built.messages) == []


def test_an_unprompted_line_after_his_unanswered_turn_says_it_was_not_an_answer(store):
    asm = assembler(store)
    his(store, "r1", "is it raining")
    answer(store, "r1", "Let me check.", outcome="silent")
    robot(store, "rb", "social", "The kettle's done.")
    seal(asm)
    built = turn(asm, store, "ok")
    assert tail(built) == [("user", f"Ryan: is it raining\n{history_mod.STAND_IN_AFTER_HIM}"),
                           robot_says("The kettle's done.")]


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
    assert tail(first) == tail(second) == [stand_in("presence"), robot_says(GREETING)]


def test_after_a_restart_an_old_greeting_sits_in_the_history_at_its_time(store, monkeypatch):
    stamped_ago(monkeypatch, 3 * 3600)
    robot(store, "rp", "presence", GREETING)
    monkeypatch.undo()
    his(store, "rnow", "Yes, robot.")
    again = assembler(store).build("Yes, robot.", speaker="Ryan", session_id=SESSION)
    assert roles(again) == ["system", "user"], "an old greeting came back as a fresh last line"
    assert "Back again." in system(again), "the old greeting left the history"


# ------------------------------------- 578: append-only, and the warm's shape


def render(messages) -> str:
    """A template's shape, enough to compare prefixes: every message framed."""
    return "".join(f"<|{m['role']}|>{m['content']}<|end|>" for m in messages)


def test_a_run_is_append_only_and_the_warm_carries_the_reply(store):
    """578: within a run, the request for turn N+1 is turn N's with only
    things appended. The system message never moves; turn N's request is a
    prefix of N+1's up to the start of N's last message (whose context is
    dropped from the history); the warm after N carries N's reply, and N+1's
    request is the warm's up to the warm's empty user turn."""
    asm = assembler(store)
    robot(store, "rp", "presence", GREETING)
    seal(asm)
    prev = None
    for i in range(4):
        his(store, f"r{i}", f"question {i} about the record")
        built = asm.build(f"question {i} about the record", speaker="Ryan",
                          session_id=SESSION)
        assert history_mod.well_formed(built.messages) == []
        if prev is not None:
            req_prev, warm_prev = prev
            assert system(built) == system(req_prev), "the system message moved mid-run"
            assert render(built.messages).startswith(render(req_prev.messages[:-1])), (
                "turn N's request is not a prefix of turn N+1's")
            assert built.messages[:-1] == warm_prev.messages[:-1], (
                "the warm did not carry what the next turn sends")
        answer(store, f"r{i}", f"Answer {i}: it was pressed in California.")
        seal(asm)
        warm = asm.build("", session_id=SESSION, sealed_only=True)
        assert history_mod.well_formed(warm.messages) == []
        assert warm.messages[-2] == {"role": "assistant",
                                     "content": f"Answer {i}: it was pressed in California."}
        prev = (built, warm)


def test_the_uncached_part_of_a_turn_is_his_message_alone(store):
    """578: with the warm resident, what turn 3 adds over it is his last
    message: the context and his words, and nothing else."""
    asm = assembler(store)
    for i in range(2):
        reply(store, f"r{i}", f"turn {i} of his", f"reply {i} of mine")
        seal(asm)
    warm = asm.build("", session_id=SESSION, sealed_only=True)
    built = turn(asm, store, "and the third")
    assert built.messages[:-1] == warm.messages[:-1]
    assert built.prefix_tokens == warm.prefix_tokens
    assert system_sha(built.messages) == system_sha(warm.messages)


def test_after_an_idle_gap_the_first_request_is_whole_and_the_next_append_only(
        store, monkeypatch):
    asm = assembler(store)
    stamped_ago(monkeypatch, history_mod.TAIL_IDLE_S + 60)
    reply(store, "r1", "what is that sticker", "It means a half-speed master.")
    seal(asm)
    monkeypatch.undo()
    first = turn(asm, store, "hello again", run="r2")
    assert roles(first) == ["system", "user"]
    answer(store, "r2", "Hello again.")
    seal(asm)
    warm = asm.build("", session_id=SESSION, sealed_only=True)
    second = turn(asm, store, "what now", run="r3")
    assert system(second) == system(first), "the system moved inside the new run"
    assert tail(second) == [ryan("hello again"), robot_says("Hello again.")]
    assert second.messages[:-1] == warm.messages[:-1]


def test_a_tail_past_its_cap_rolls_over_once_and_not_every_turn(store):
    asm = assembler(store)
    systems = []
    for i in range(history_mod.TAIL_MAX + 4):
        reply(store, f"r{i}", f"question {i}", f"answer {i}.")
        seal(asm)
        systems.append(system(asm.build("", session_id=SESSION, sealed_only=True)))
    changes = sum(1 for a, b in zip(systems, systems[1:], strict=False) if a != b)
    assert changes <= 3, f"the system message moved {changes} times in one run"


def test_a_source_that_holds_nothing_builds_the_pre_577_shape(store):
    asm = assembler(store, tail=False)
    reply(store, "r1", "hi robot", "Hi Ryan.")
    robot(store, "rp", "presence", GREETING)
    seal(asm)
    built = turn(asm, store, "Yes, robot.")
    assert roles(built) == ["system", "user"]
    assert "Back again." in system(built)


def test_the_directive_is_in_his_last_message_not_the_system(store):
    asm = assembler(store)
    reply(store, "r1", "hi", "Hi.")
    seal(asm)
    his(store, "r2", "ok")
    built = asm.build("ok", speaker="Ryan", session_id=SESSION,
                      system_context="Keep it short tonight.")
    assert "Keep it short tonight." not in system(built)
    assert f"{SYSTEM_CONTEXT_HEADER}\nKeep it short tonight." in last(built)
    assert last(built).endswith("Ryan: ok")


# ------------------------------------------------- the property: well formed


KINDS = ("his", "reply", "reply_cut", "reply_cancelled", "reply_silent", "bid",
         "bid_cut", "greet", "timer", "search", "promise", "overheard", "wordless",
         "inner")


def seed_random(store, rnd: random.Random, n: int) -> None:
    open_run = None
    for k in range(n):
        kind = rnd.choice(KINDS)
        run = f"g{k}"
        if kind == "his":
            his(store, run, f"words number {k}")
            open_run = run
        elif kind.startswith("reply") and open_run is not None:
            outcome = {"reply": "spoken", "reply_cut": "cut", "reply_cancelled": "cancelled",
                       "reply_silent": "silent"}[kind]
            answer(store, open_run, f"Reply number {k}, said aloud.", outcome=outcome)
            open_run = None
        elif kind in ("bid", "bid_cut"):
            robot(store, run, "social", f"A remark number {k}.",
                  outcome="cut" if kind == "bid_cut" else "spoken")
        elif kind == "greet":
            robot(store, run, "presence", f"[EMOTION:happy] Hello number {k}.")
        elif kind == "timer":
            robot(store, run, "timer", f"Your timer number {k} is done.")
        elif kind == "search":
            searched(store, run, f"look up thing {k}", f"Searching. Thing {k} is fine.")
        elif kind == "promise":
            reply(store, run, f"find {k}", "Let me look that up.")
        elif kind == "overheard":
            store.append("turns", {"session_id": SESSION, "role": "user",
                                   "text": f"lyric line {k}", "source": "overheard",
                                   "speaker": "speaker_1"}, writer="test")
        elif kind == "wordless":
            robot(store, run, "social", "[LOOK:ryan]", outcome=None)
        elif kind == "inner":
            robot(store, run, "inner_life", f"A thought {k}.", outcome=None)


@pytest.mark.parametrize("seed", range(40))
def test_every_tail_the_builder_makes_is_well_formed(store, seed):
    rnd = random.Random(seed)
    asm = assembler(store)
    for _ in range(rnd.randint(1, 4)):
        seed_random(store, rnd, rnd.randint(1, 12))
        seal(asm)
        warm = asm.build("", session_id=SESSION, sealed_only=True)
        assert history_mod.well_formed(warm.messages) == [], warm.messages
    for words in ("yes", ""):
        built = asm.build(words, speaker="Ryan" if words else None, session_id=SESSION)
        assert history_mod.well_formed(built.messages) == [], [m["role"] for m in built.messages]
        assert built.messages[-1]["content"].strip(), "an empty last message"


def test_tail_messages_is_well_formed_over_any_sequence_of_lines():
    rnd = random.Random(582)
    sources = ("voice", "web", "social", "presence", "timer", "iv_proposal_deliver")
    for _ in range(2000):
        lines = []
        for k in range(rnd.randint(0, 12)):
            source = rnd.choice(sources)
            his_turn = source in ("voice", "web")
            role = rnd.choice(("user", "assistant")) if his_turn else "assistant"
            lines.append(history_mod.TailLine(k, f"r{k}", role, f"line {k}", None, role == "user"
                                  and his_turn, source=source,
                                  cut=role == "assistant" and rnd.random() < 0.3,
                                  calls=({"name": "web_search", "arguments": {"q": k},
                                          "result": {"ok": True}},)
                                  if role == "assistant" and rnd.random() < 0.3 else ()))
        messages, owed = history_mod.tail_messages(lines)
        built = [{"role": "system", "content": "s"}, *messages]
        if built[-1]["role"] == "user":
            built[-1] = {"role": "user", "content": built[-1]["content"] + "\nRyan: now"}
        else:
            built.append({"role": "user", "content": f"{owed}\nRyan: now"})
        assert history_mod.well_formed(built) == [], [(m["role"], m["content"]) for m in built]


def test_the_oracle_catches_each_fault():
    s = {"role": "system", "content": "s"}
    u = {"role": "user", "content": "u"}
    a = {"role": "assistant", "content": "a"}
    assert history_mod.well_formed([s, u]) == []
    assert history_mod.well_formed([s, a, u])
    assert history_mod.well_formed([s, u, a])
    assert history_mod.well_formed([s, u, u])
    assert history_mod.well_formed([s, u, a, a, u])
    assert history_mod.well_formed([s, u, {"role": "assistant", "content": ""}, u])
    call = {"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]}
    assert history_mod.well_formed([s, u, call, {"role": "tool", "content": "r"}, a, u]) == []
    assert history_mod.well_formed([s, u, call, u])


# ----------------------------------------------------- the wiring


def test_the_brain_holds_the_tail_by_default_and_the_spellings_agree(monkeypatch):
    import inspect
    import re

    from brain.app import Brain, Config, build_assembler
    from brain.mind_loop import deliver
    from brain.social import addressing

    #: BRIEF 724: the construction is `build_assembler`, which `Brain.start`
    #: calls (and a bench calls, so it sends the shape the robot sends).
    assert re.search(r"HistorySource\([^)]*\btail=cfg\.conversation_shape == \"messages\"[,)]",
                     inspect.getsource(build_assembler)), \
        "the brain's source does not hold the tail"
    assert "self.assembler = build_assembler(" in inspect.getsource(Brain.start)
    monkeypatch.delenv("BRAIN_CONVERSATION_SHAPE", raising=False)
    assert Config.from_env().conversation_shape == "messages", "the new shape is not the default"
    monkeypatch.setenv("BRAIN_CONVERSATION_SHAPE", "system")
    assert Config.from_env().conversation_shape == "system"
    monkeypatch.setenv("BRAIN_CONVERSATION_SHAPE", "sideways")
    assert Config.from_env().conversation_shape == "messages"
    assert history_mod.SPEECH_OUTCOME_EVENT == speech_outcome.LEDGER_EVENT
    assert history_mod.SPEECH_OUTCOME_SPOKEN_CHARS == speech_outcome.SPOKEN_CHARS_KEY
    assert deliver.PROPOSER_SESSION in history_mod.NO_TAIL_SESSIONS
    assert history_mod.TAIL_IDLE_S == addressing.AMBIENT_GAP_MIN_S


def test_the_console_shows_the_messages_as_they_were_sent(store):
    from brain.console import prompt_views

    asm = assembler(store)
    robot(store, "rp", "presence", GREETING)
    built = turn(asm, store, "Yes, robot.")
    body = prompt_views.payload(asm.prompts.latest(SESSION))
    sent = [(m["role"], m["content"]) for m in built.messages]
    assert [(m["role"], m["text"]) for m in body["messages"]] == sent
    names = [b["name"] for b in body["messages"][-1]["blocks"]]
    assert names[0] == "now" and "user" in names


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


# ------------------------------------------- the per-turn seal warms the tail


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
async def test_the_per_turn_seal_warms_the_tail_through_the_reply(store, monkeypatch):
    """Inside a run nothing joins the region, so the reseal warms nothing;
    the seal's own warm then carries the tail with the reply just made."""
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
    reply(store, "r1", "is the kitchen light on", "The kitchen light is off.")
    await brain.per_turn_seal(SESSION)
    reply(store, "r2", "and the hall", "The hall light is on.")
    before = len(brain.gateway.requests)
    result = await brain.per_turn_seal(SESSION)
    assert result.get("warm", {}).get("ok") is True, result
    assert result["warm"]["pass_count"] >= 2, "the tail warm is one pass (brief 488)"
    assert len(brain.gateway.requests) == before + result["warm"]["pass_count"]
    sent = brain.gateway.requests[-1].messages
    assert sent[-2] == {"role": "assistant", "content": "The hall light is on."}
    assert history_mod.well_formed(sent) == []
