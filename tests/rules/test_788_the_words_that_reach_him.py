"""BRIEF 788: the words that reach him have one owner, and the persona stops
teaching a `SAY:` grammar this brain does not have.

Ryan, 2026-12-04, of a line he heard and saw: "should we strip the string
"SAY: " to protect against this? SAY: Right, you did take it -- I doubted you
for no reason. [EMOTION:affectionate] [LOOK:ryan]".

Step 0 (gx10-1, read-only): turn 52192 (2026-12-04T17:40:45.265Z, session
`reachy`, run `r86d3d619eb2e`) is an ordinary REPLY to his voice turn 52191.
The model's raw text opened `[spoke first, unprompted]`, a blank line, then
`SAY: Right, ...`. The head was a bracket, so the head-only strip never saw the
cue: the `tts_trace` row's clause 0 is "SAY: Right, you did take it, I doubted
you for no reason." (SPOKEN, 4.54 s), and the `turns` row (the console's
transcript) kept it.

  (1) ONE OWNER: `mind.words.words_for_him` drops a line-start `SAY:` wherever
      it stands (head, or after a line break, after leading tags), on the voice
      (`emotion_tags`' one walk, the session and the presynth's line-start
      carry), the `turns` row, the speak-first hold, and the three readers that
      spelled their own `re.sub` (sighting, worth, residents). Mid-sentence it
      is words. `SAY: STAY_SILENT` is still a decline on every path.
  (2) THE PERSONA: a wake turn is answered in plain words like any reply, the
      decline is the bare `STAY_SILENT`, nothing written is private; the same
      in `mind_loop/deliver.py`'s frames. The seal carries it at the restart.
"""

from __future__ import annotations

import asyncio
import pathlib
from types import SimpleNamespace

import pytest
from brain.context import bootstrap, sighting
from brain.context.emotion_tags import parse_delta, parse_reply
from brain.context.history import _SILENCE_LINES
from brain.gateway_voice.presynth import FirstClause
from brain.gateway_voice.session import VoiceConfig, VoiceSession
from brain.gateway_voice.tts import ClauseCutter
from brain.mind_loop import deliver
from brain.store import Store
from brain.turn import RunState
from brain.turn.engine import RunEngine
from brain.turn.gates import RemarkHold, classify_head, contains_sentinel, strip_say
from mind.words import words_for_him

from mind import residents, worth
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"

#: The `turns` row of step 0, verbatim (id 52192).
RAW = ("[spoke first, unprompted]\n\nSAY: Right, you did take it — I doubted "
       "you for no reason. [EMOTION:affectionate] [LOOK:ryan]")
WORDS = "Right, you did take it — I doubted you for no reason."
#: The same reply as the stream can cut it: the cue split from its line.
DELTAS = ["[spoke first, unprompted]\n\n", "SA",
          "Y: Right, you did take it — I doubted you for no reason. ",
          "[EMOTION:affectionate] [LOOK:ryan]"]
#: A private first line, then the cue.
PRIVATE = "He confirmed it, so I was wrong.\nSAY: Fair enough, you did. [EMOTION:happy]"
MID = "I'll say: yes, and I mean it. [EMOTION:happy]"


# ====================================================== (1) the owner

def test_the_owner_drops_the_cue_of_the_line_he_heard():
    assert words_for_him(RAW) == WORDS
    kept = words_for_him(RAW, keep_tags=True)
    assert "SAY" not in kept and "[EMOTION:affectionate]" in kept


def test_a_cue_after_a_private_first_line_is_dropped():
    assert words_for_him(PRIVATE) == "He confirmed it, so I was wrong. Fair enough, you did."


def test_a_say_mid_sentence_is_his_words():
    assert words_for_him(MID) == "I'll say: yes, and I mean it."
    assert words_for_him(MID, keep_tags=True) == MID
    assert parse_reply(MID, head=True)[0] == "I'll say: yes, and I mean it. "


def test_a_delta_is_not_a_line_start_unless_it_follows_a_break():
    assert words_for_him("SAY: hi", head=False, keep_tags=True) == "SAY: hi"
    assert words_for_him("so\nSAY: hi", head=False, keep_tags=True) == "so\nhi"


# ====================================================== (1) every path

def test_the_voice_walk_drops_the_cue_and_records_it():
    speech, tags, cues = parse_reply(RAW, head=True)
    assert "SAY" not in speech and WORDS in speech
    assert cues == ["SAY:"] and [t.param for t in tags] == ["affectionate", "ryan"]
    assert "SAY" not in parse_delta(PRIVATE, head=True)[0]


def _session() -> tuple[VoiceSession, list[str]]:
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    s = VoiceSession(send_json=_json, send_bytes=_bytes, config=VoiceConfig(),
                     stt_engine=None, tts_engine=None, ledger=[].append)
    s.driven = True
    said: list[str] = []

    async def _speak(clause, *a, **k):
        said.append(clause)

    s._speak_clause = _speak  # type: ignore[method-assign]
    return s, said


@pytest.mark.parametrize("deltas", [[RAW], DELTAS], ids=["whole", "split"])
def test_the_voice_session_never_sends_the_cue(deltas):
    async def go():
        s, said = _session()
        for d in deltas:
            await s._on_delta(d)
        await s._flush_tag_carry()
        return s, said

    s, said = asyncio.run(go())
    fed = s._anchor_text + s._cutter.buffer
    assert "SAY" not in fed and "SAY" not in " ".join(said)
    assert "Right, you did take it" in fed


@pytest.mark.parametrize("deltas", [[RAW], DELTAS], ids=["whole", "split"])
def test_the_presynth_never_cuts_the_cue(deltas):
    fc = FirstClause(run_id="r788", session_id="s788", tts_engine=None, cutter=ClauseCutter())
    started: list[str] = []
    fc._start = started.append  # type: ignore[method-assign]
    for d in deltas:
        fc.feed(d)
    fc.end()
    assert started
    clause = str(started[0])
    assert "SAY" not in clause and clause.startswith("Right")


def test_the_turns_row_is_written_without_the_cue(tmp_path):
    with Store.open(tmp_path / "t788.db") as store:
        engine = SimpleNamespace(store=store, writer="brain.turn",
                                 _next_turn_seq=lambda sid: 1,
                                 _spend_noticed=lambda run, tid: None)
        run = SimpleNamespace(session_id="bench-788", run_id="r788", text=RAW, seq=1,
                              state=RunState.FINAL,
                              turn=SimpleNamespace(source_proposal_run=None, trigger="voice"))
        tid = RunEngine._persist_assistant_turn(engine, run)  # type: ignore[arg-type]
        row = store.query("turns", where={"id": tid})[0]
    assert "SAY" not in row["text"]
    #: BRIEF 792: the history's own note at the head goes too.
    assert row["text"].startswith("Right, you did take it")
    assert "[EMOTION:affectionate]" in row["text"], "the row keeps its tags"


def test_the_speak_first_hold_drops_a_cue_after_a_break():
    assert strip_say(RAW) == "[spoke first, unprompted]\n\n" + RAW.split("SAY: ")[1]
    hold = RemarkHold(speak=lambda text: True)
    hold.feed(PRIVATE)
    said, declined = hold.flush()
    assert not declined and "SAY" not in said


def test_the_readers_drop_it_through_the_owner():
    for text in (RAW, PRIVATE):
        assert worth.strip_tags(text) == words_for_him(text)
        assert sighting.strip_tags(text) == worth.strip_tags(text)
        assert "SAY" not in residents.spoken(text)
    assert worth.strip_tags(MID) == "I'll say: yes, and I mean it."


@pytest.mark.parametrize("line", ["SAY: STAY_SILENT", "STAY_SILENT",
                                  "[EMOTION:calm]\nSAY: STAY_SILENT"])
def test_the_decline_is_a_decline_on_every_path(line):
    assert contains_sentinel(words_for_him(line))
    assert contains_sentinel(words_for_him(line, keep_tags=True))
    assert contains_sentinel(parse_reply(line, head=True)[0])
    assert contains_sentinel(strip_say(line))
    hold = RemarkHold(speak=lambda text: True)
    hold.feed(line)
    assert hold.flush() == ("", True)
    if "\n" not in line:
        assert classify_head(line) == "yes"
    assert {"SAY: STAY_SILENT", "STAY_SILENT"} <= _SILENCE_LINES


# ====================================================== (2) the persona

def _agents() -> str:
    return (PROMPTS / "AGENTS.md").read_text("utf-8")


def test_the_persona_teaches_no_say_grammar():
    agents = _agents()
    assert "SAY:" not in agents.split("## Camera Presence", 1)[1]
    assert "private and is never spoken" not in agents
    assert "nothing is spoken (fail-quiet)" not in agents
    assert "plain words like any reply" in agents
    assert "nothing you write is private" in agents


def test_the_deliver_frames_ask_for_the_bare_decline():
    frames = [deliver.IV_PROPOSAL_DIRECTIVE, *deliver.DIRECTIVES.values()]
    assert all("SAY: STAY_SILENT" not in f for f in frames)
    assert sum("`STAY_SILENT`" in f for f in frames) >= 5


def test_the_seal_carries_the_new_wake_grammar_at_the_restart():
    """The prefix is sealed from `prompts/` at boot: what the restart reseals."""
    files = bootstrap.load_bootstrap(PROMPTS)
    sealed = bootstrap.render_bootstrap(files)
    assert "plain words like any reply" in sealed
    assert "Anything before `SAY:` is private" not in sealed
    assert "`SAY: STAY_SILENT`" not in sealed
