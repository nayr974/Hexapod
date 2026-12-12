"""BRIEF 792: a history label at a reply's head reaches nobody.

Turn 52192 (run `r86d3d619eb2e`) opened `[spoke first, unprompted]`, a blank
line, then `SAY: Right, ...`: the model copied a note its own history writes.
788 took the `SAY:`; the voice dropped the bracket, but the `turns` row (which
the console's transcript draws, `console/index.html` `onRow`) kept it, and a
speaker label in the history's "Ryan:" form would have been spoken.

`mind.words.words_for_him` drops, at the HEAD of a reply only, exactly the
labels the history writes (`brain.context.history.head_labels`, built from the
writer's own constants: its bracketed notes, `heard in the room`, `the music`,
the robot's own name and the names its lines are under for that session), on
the voice (`VoiceSession`), the presynth (`FirstClause`), the `turns` row
(`RunEngine._persist_assistant_turn`) and the body's tag offsets. Nothing
mid-reply is touched; a reply that is only a label is silence.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from brain.context import history
from brain.context.history import SessionHistory
from brain.gateway_voice.presynth import FirstClause
from brain.gateway_voice.session import VoiceConfig, VoiceSession
from brain.gateway_voice.tts import EMIT_END_OF_STREAM, ClauseCutter
from brain.store import Store
from brain.turn import RunState
from brain.turn.engine import RunEngine

from tests.rules.live_state import no_live_state_dir  # noqa: F401

#: Turn 52192's raw reply, verbatim in shape.
RAW = ("[spoke first, unprompted]\n\nSAY: Right, you did take it — I doubted "
       "you for no reason. [EMOTION:affectionate] [LOOK:ryan]")
CLEAN = "Right, you did take it — I doubted you for no reason."
ROW = CLEAN + " [EMOTION:affectionate] [LOOK:ryan]"


def _seeded(session_id: str) -> SessionHistory:
    """A history whose lines are under his name and the robot's, through the
    writer itself (`append_rows`)."""
    h = SessionHistory(session_id, block=1568)
    h.append_rows([
        {"id": 1, "session_id": session_id, "role": "user", "source": "voice",
         "speaker_label": "Ryan", "text": "did you take it", "run_id": "r1"},
        {"id": 2, "session_id": session_id, "role": "assistant", "run_id": "r1",
         "text": "I did."},
    ])
    assert [e.line.split(":")[0] for e in h.entries] == ["Ryan", history.DEFAULT_ROBOT_LABEL]
    return h


def _voice(session_id: str, deltas: list[str]) -> tuple[str, list[str]]:
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    async def go():
        s = VoiceSession(send_json=_json, send_bytes=_bytes, config=VoiceConfig(),
                         stt_engine=None, tts_engine=None, ledger=[].append,
                         session_id=session_id)
        s.driven = True
        said: list[str] = []

        async def _speak(clause, *a, **k):
            said.append(clause)

        s._speak_clause = _speak  # type: ignore[method-assign]
        for d in deltas:
            await s._on_delta(d)
        await s._flush_tag_carry()
        for clause in s._cutter.flush(EMIT_END_OF_STREAM):
            said.append(clause)
        return s._anchor_text, said

    return asyncio.run(go())


def _presynth(session_id: str, deltas: list[str]) -> list[str]:
    fc = FirstClause(run_id="r792", session_id=session_id, tts_engine=None,
                     cutter=ClauseCutter())
    started: list[str] = []
    fc._start = started.append  # type: ignore[method-assign]
    for d in deltas:
        fc.feed(d)
    fc.end()
    return [str(c) for c in started]


def _row(tmp_path, session_id: str, text: str) -> str:
    with Store.open(tmp_path / "t792.db") as store:
        engine = SimpleNamespace(store=store, writer="brain.turn",
                                 _next_turn_seq=lambda sid: 1,
                                 _spend_noticed=lambda run, tid: None)
        run = SimpleNamespace(session_id=session_id, run_id="r792", text=text, seq=1,
                              state=RunState.FINAL,
                              turn=SimpleNamespace(source_proposal_run=None, trigger="voice"))
        tid = RunEngine._persist_assistant_turn(engine, run)  # type: ignore[arg-type]
        return str(store.query("turns", where={"id": tid})[0]["text"] or "")


def _spoken(session_id: str, deltas: list[str]) -> str:
    anchor, said = _voice(session_id, deltas)
    return " ".join(" ".join(said).split())


# ===================================================== the owner of the set

def test_the_label_set_is_the_history_writers_own():
    labels = history.head_labels("bench-792-set", robot_label="Reachy")
    for marker in [m for m in history.ROBOT_ROW_MARKERS.values() if m]:
        assert marker.lower() in labels.markers
    assert history.SILENT_MARKER in labels.markers
    assert {history.HEARD_LABEL, history.MUSIC_LABEL, "reachy"} <= labels.names
    assert history.MUSIC_LABEL in labels.titled
    _seeded("bench-792-set")
    assert "ryan" in history.head_labels("bench-792-set").names


# ===================================================== turn 52192, three paths

def test_turn_52192_gives_the_clean_line_on_every_path(tmp_path):
    sid = "bench-792-a"
    _seeded(sid)
    split = ["[spoke first, unprompted]\n\n", "SA",
             "Y: Right, you did take it — I doubted you for no reason. ",
             "[EMOTION:affectionate] [LOOK:ryan]"]
    for deltas in ([RAW], split):
        assert _spoken(sid, deltas) == CLEAN
        first = _presynth(sid, deltas)
        assert first and first[0].startswith("Right") and "spoke first" not in first[0]
    assert _row(tmp_path, sid, RAW) == ROW, "the turns row, which the console draws"


# ===================================================== speaker labels at the head

def test_a_head_ryan_label_is_dropped(tmp_path):
    sid = "bench-792-b"
    _seeded(sid)
    raw = "Ryan: you did take it. [EMOTION:happy]"
    assert _spoken(sid, [raw]) == "you did take it."
    assert _spoken(sid, ["Ry", "an", ": you did take it."]) == "you did take it."
    assert _presynth(sid, ["Ry", "an: you did take it."])[0].startswith("you did")
    assert _row(tmp_path, sid, raw) == "you did take it. [EMOTION:happy]"


def test_a_head_with_the_robots_own_label_is_dropped(tmp_path):
    sid = "bench-792-c"
    _seeded(sid)
    raw = "[spoke first, unprompted]\nreachy: I doubted you for no reason."
    assert _spoken(sid, [raw]) == "I doubted you for no reason."
    assert _presynth(sid, [raw])[0].startswith("I doubted")
    assert _row(tmp_path, sid, "Reachy: I did.") == "I did."
    assert _row(tmp_path, sid, 'the music ("Fix You"): lights will guide you') == (
        "lights will guide you")


# ===================================================== nothing mid-reply

def test_mid_reply_labels_and_unused_names_stay(tmp_path):
    sid = "bench-792-d"
    _seeded(sid)
    mid = "I said it. Ryan: that's what you called it."
    assert _row(tmp_path, sid, "Reachy: " + mid) == mid
    assert _spoken(sid, ["Reachy: " + mid]) == mid
    #: a name followed by a colon the history is not using as a label stays
    assert _row(tmp_path, sid, "[spoke first, unprompted] Nick: hello") == "Nick: hello"
    assert _spoken(sid, ["Nick", ": hello"]) == "Nick: hello"
    #: a label on a later line is not the head
    assert _row(tmp_path, sid, "[thought to itself] Fine.\nRyan: you said so.") == (
        "Fine.\nRyan: you said so.")


# ===================================================== only a label: silence

def test_a_reply_that_is_only_a_label_is_silence(tmp_path):
    sid = "bench-792-e"
    _seeded(sid)
    for only in (["[spoke first, unprompted]"], ["Reachy:"], ["Ry", "an:  "],
                 ["[spoke first, unprompted]\n\n", "reachy: "]):
        assert _voice(sid, only)[1] == [], only
        assert _presynth(sid, only) == [], only
        assert _row(tmp_path, sid, "".join(only)) == "", only
