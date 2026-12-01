"""BRIEF 718: the standing instructions say what is true, and a barged reply
is sealed as what was played.

Ryan (2026-12-01), of "ask a question only when you need the answer" in
`prompts/AGENTS.md`: "1. Not my rule."; of the conversation review's
proposals: "Let's do 1 and 2".

  (1) THE CUT. No line of the sealed identity text (the bootstrap files the
      prefix is built from) names a file, a flag, a tag, a wake or a stack
      the running system does not have. A census over a stated list, and
      three rules that cover what the list cannot name ahead of time: a file
      named is one the prompt is shown, no command-line flag is named (the
      tools take JSON arguments), and a bracket tag named is one the body
      acts on.
  (2) THE CONTRADICTIONS. His ruling's line is gone; the tag rule is the one
      662 and 709 landed (a tag after the first sentence, a short reply), not
      "tags very often, multiple per reply"; an emotion that fits none of the
      eleven is `focused`, never omitted.
  (5) A CUT REPLY IS STORED AS WHAT WAS PLAYED. In the sealed region a reply
      he barged is the words he heard, and the cut point is the playback
      position the body reported (`text_played`), not the clauses sent.

(4) needs no new test: 721 landed the reply's sampling from one place
(`RunEngine._sampling_for`), and `tests/test_turn_sampling_body.py` holds
every field on the wire.
"""

from __future__ import annotations

import pathlib
import re
from types import SimpleNamespace

import pytest
from brain.context import bootstrap
from brain.context import emotion_tags as T
from brain.context import history as history_mod
from brain.context.emotion_tags import spoken_len
from brain.gateway_voice.playback import PLAYBACK
from brain.mind_loop import speech_outcome

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_582_the_conversation_as_messages import (
    Progress,
    assembler,
    robot,
    seal,
    stamped_ago,
    system,
    turn,
)

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SRC = (REPO / "brain" / "src", REPO / "mind" / "src")


def sealed_files() -> dict[str, str]:
    """The bootstrap files the prefix is built from, as the loader takes them
    (`bootstrap.ORDER`, the ones that exist)."""
    out = {}
    for name in bootstrap.ORDER:
        path = PROMPTS / f"{name}.md"
        if path.exists():
            out[name] = path.read_text("utf-8")
    return out


def source_text() -> str:
    parts = []
    for root in SRC:
        for path in sorted(root.rglob("*.py")):
            parts.append(path.read_text("utf-8"))
    return "\n".join(parts)


@pytest.fixture(scope="module")
def code() -> str:
    return source_text()


# ======================================================== (1) the census

#: THE STATED LIST: what the sealed text named and the running system does
#: not have, each with where its absence is read. A name is held out of the
#: prompt AND shown absent from the code (`brain/src`, `mind/src`), so the
#: list cannot outlive the fact it states.
ABSENT: dict[str, str] = {
    #: no producer of this wake anywhere: the social layer's unprompted turns
    #: carry the words frame (`social/l4.py`), never a `[proactive]` tag
    "[proactive]": "a wake tag nothing writes",
    #: the intention's firing is the room task's `[task]` note or the social
    #: opening's frame (`mind_loop/room_tasks.py`, `mind/intentions.py`)
    "INTENTION DUE": "a wake label nothing writes",
    #: `intend` takes `do` and `when` (`tools/memory.py`); no flags exist
    "--verbs": "a command-line flag", "--classes": "a command-line flag",
    "--person": "a command-line flag", "--stakes": "a command-line flag",
    "--kind": "a command-line flag",
    #: no file of these names is written, read or loaded
    "MEMORY.md": "a file", "OPINIONS.md": "a file", "INTERESTS.md": "a file",
    "PRESENCE.md": "a file", "GOALS.md": "a file (`mind/goals.py`: \"No GOALS.md\")",
    #: the voice-id stack was removed in June
    "ENROLL_VOICE": "a tag of the removed voice-id stack",
}

#: Named in the code only where the code says it is gone or never read: the
#: census allows the mention in a comment or docstring, never a producer.
ABSENT_IN_CODE_EXCEPT_PROSE = {"GOALS.md", "--kind"}


@pytest.mark.parametrize("name", sorted(ABSENT))
def test_no_sealed_line_names_a_thing_the_system_does_not_have(name):
    for file, text in sealed_files().items():
        assert name not in text, f"{file}.md names {name!r}: {ABSENT[name]} that does not exist"


@pytest.mark.parametrize("name", sorted(set(ABSENT) - ABSENT_IN_CODE_EXCEPT_PROSE))
def test_the_stated_absences_are_absent_from_the_code(name, code):
    assert name not in code, f"{name!r} is in the code: the census list is stale"


def test_a_file_the_prompt_names_is_one_it_is_shown():
    """The model has no file tool (`TOOLS.md`: "no file access"); a file
    named to it is one of the bootstrap files it is shown, or nothing."""
    shown = set(sealed_files())
    for file, text in sealed_files().items():
        for found in re.findall(r"\b([A-Za-z_]+)\.md\b", text):
            assert found in shown, f"{file}.md names {found}.md, which it is never shown"
        assert not re.search(r"memory/YYYY|memory/\*", text), (
            f"{file}.md tells it to write a daily file it cannot write")


def test_no_flag_is_named():
    for file, text in sealed_files().items():
        flags = re.findall(r"(?<![\w-])--[a-z][a-z-]*", text)
        assert not flags, f"{file}.md names flags {flags}: the tools take JSON arguments"


#: The bracket tags the body ACTS on: `body/emotion.py` sends a frame for
#: `[EMOTION:x]` and `body/look.py` one for `[LOOK:x]`; "It sends no frame
#: for `[DANCE:x]`, `[STOP]` or `[FACE_TRACKING:x]`" (`body/emotion.py`),
#: and the body parses none of the three.
ACTED_TAGS = ("EMOTION", "LOOK")


def test_a_tag_the_prompt_names_is_one_the_body_acts_on():
    for file, text in sealed_files().items():
        labels = set(re.findall(r"`\[([A-Z_]+)[:\]]", text))
        assert labels <= set(ACTED_TAGS), (
            f"{file}.md names tags {sorted(labels - set(ACTED_TAGS))} that do nothing")
    assert "STOP" not in re.findall(r"`\[([A-Z_]+)\]`", "\n".join(sealed_files().values()))


def test_the_vocabulary_line_names_the_acted_tags_and_is_sealed_once():
    for label in ACTED_TAGS:
        assert f"[{label}:x]" in T.VOCABULARY_PROMPT_LINE
    for dead in ("FACE_TRACKING", "STOP", "DANCE"):
        assert dead not in T.VOCABULARY_PROMPT_LINE
    assert sealed_files()["AGENTS"].count(T.VOCABULARY_PROMPT_LINE) == 1


def test_the_enrolment_tool_that_exists_is_never_denied():
    """`enrol_face` is offered (`TOOLS.md`); the sealed text never says
    there is no enrolment tool."""
    whole = "\n".join(sealed_files().values()).lower()
    assert "enrol_face" in whole
    for false in ("no enrolment tool", "no enrollment tool"):
        assert false not in whole


def test_the_memory_it_can_search_is_never_called_unsearchable():
    agents = sealed_files()["AGENTS"]
    assert "recall_memory" in agents
    assert "There is no tool to search it" not in agents


# ================================================= (2) the contradictions

def test_his_ruled_line_is_gone():
    agents = sealed_files()["AGENTS"]
    assert "ask a question only when you need the answer" not in agents


def test_the_tag_rule_is_the_landed_one():
    """662: a tag right after the first sentence; 709: the reply is one
    sentence. "Very often, multiple per reply" said the opposite."""
    agents = sealed_files()["AGENTS"]
    assert "**Every reply has a tag right after its first sentence.**" in agents
    assert "very often" not in agents.lower()
    assert "more tags is not more to say" in agents


def test_an_emotion_that_fits_none_is_focused_never_omitted():
    """AGENTS.md said `focused`, TOOLS.md said omit the tag: 662's every
    reply has a tag, so the omission is the line that goes."""
    whole = "\n".join(sealed_files().values())
    assert "use `focused`" in whole
    assert "omit the tag" not in whole.lower()


# ======================================== (5) a cut reply is what was played

LINE = "[EMOTION:curious] I was reading about lighthouses and the keepers who lived there."
HEARD = "I was reading about lighthouses"


def test_a_barged_reply_is_sealed_as_the_words_he_heard(store, monkeypatch):
    """Past the tail (the idle gap), the cut line is a line of the SEALED
    region; it is the words up to the cut point, never the whole line."""
    asm = assembler(store)
    recorder = speech_outcome.SpeechOutcomeRecorder(store)
    observer = SimpleNamespace(run_id="rb", session_id="bench-718-sealed",
                               progress=Progress(spoken=len(HEARD), emitted=66))
    stamped_ago(monkeypatch, history_mod.TAIL_IDLE_S + 60)
    recorder.note_audio(observer, True, run_id="rb")
    recorder.note_audio(observer, False, "barge_in", run_id="rb")
    turn_id = robot(store, "rb", "social", LINE, outcome=None)
    assert recorder.apply_pending("rb", turn_id, store=store)
    seal(asm)
    monkeypatch.undo()
    built = turn(asm, store, "hello again")
    region = system(built)
    assert HEARD in region, "the cut line is not in the sealed region at all"
    assert "keepers who lived there" not in region, (
        "the sealed region keeps the words he never heard")


def test_the_cut_point_is_the_playback_position_the_body_reported(store):
    """Every clause had been sent (66 characters); the body had played the
    first clause. The cut point is what was played."""
    session = "bench-718-played"
    PLAYBACK.forget(session)
    played = "[EMOTION:curious] I was reading about lighthouses"
    PLAYBACK.note(session, {"type": "playback", "state": "position", "run_id": "rp",
                            "samples_played": 48000, "sample_rate": 24000,
                            "position_source": "device", "clauses_played": 1,
                            "text_played": played})
    try:
        recorder = speech_outcome.SpeechOutcomeRecorder(store)
        observer = SimpleNamespace(run_id="rp", session_id=session,
                                   progress=Progress(spoken=66, emitted=66))
        recorder.note_audio(observer, True, run_id="rp")
        recorder.note_audio(observer, False, "barge_in", run_id="rp")
        turn_id = robot(store, "rp", "social", LINE, outcome=None)
        assert recorder.apply_pending("rp", turn_id, store=store)
    finally:
        PLAYBACK.forget(session)
    stamps = [r["json"] for r in store.query(
        "ledger", where={"source": "gateway", "event": speech_outcome.LEDGER_EVENT})]
    cut = [s for s in stamps if s.get("turn_id") == turn_id]
    assert cut and cut[-1]["outcome"] == "cut"
    assert cut[-1][speech_outcome.SPOKEN_CHARS_KEY] == spoken_len(played), (
        "the cut point is the clauses sent, not what the body played")


def test_a_position_for_another_reply_is_not_this_ones_cut_point(store):
    """A frame from the reply before (another run) says nothing about this
    one: the cut point falls back to what was sent, as before 718."""
    session = "bench-718-other"
    PLAYBACK.forget(session)
    PLAYBACK.note(session, {"type": "playback", "state": "position", "run_id": "rolder",
                            "samples_played": 24000, "sample_rate": 24000,
                            "position_source": "device", "text_played": "Earlier."})
    try:
        recorder = speech_outcome.SpeechOutcomeRecorder(store)
        observer = SimpleNamespace(run_id="rq", session_id=session,
                                   progress=Progress(spoken=40, emitted=66))
        recorder.note_audio(observer, True, run_id="rq")
        recorder.note_audio(observer, False, "barge_in", run_id="rq")
        turn_id = robot(store, "rq", "social", LINE, outcome=None)
        assert recorder.apply_pending("rq", turn_id, store=store)
    finally:
        PLAYBACK.forget(session)
    stamps = [r["json"] for r in store.query(
        "ledger", where={"source": "gateway", "event": speech_outcome.LEDGER_EVENT})]
    cut = [s for s in stamps if s.get("turn_id") == turn_id]
    assert cut[-1][speech_outcome.SPOKEN_CHARS_KEY] == 40


@pytest.fixture
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-718.db") as s:
        yield s


# ============================ planning's ruling: what `rest` is for, said true

def test_the_rest_tool_says_what_it_is_for_and_never_on_an_arrival():
    """The bench put the robot to sleep on 4 arrival wakes of 400 under the
    cut prompt (0 of 200 before it). The tool's own description says what is
    true of it: his telling it to sleep or his goodnight; never someone
    arriving, never mid-exchange; left alone the body drowses by itself
    (`gates.RestScalar`: W decays with no interaction)."""
    from brain.tools import rest

    text = rest.DESCRIPTION
    assert "tells you to sleep" in text and "goodnight" in text
    assert "Never call it when someone arrives or in the middle of a conversation" in text
    assert "drowses on its own" in text
