"""BRIEF 921 RIDER: an emphasis mark never reaches the voice or the console.

Live bench, Tier A wrote "SAY: I read that *Against the Day* was never
actually a finalist ... a blurb for *The Crying of Lot 49*." Nothing on the
speech path stripped `*`, `_` or a backtick: the tag walk
(`emotion_tags._scan`) takes the cue and the brackets only.

`mind.words.strip_emphasis` is the one strip: paired marks around words go,
the words stay. It runs per CLAUSE inside `tts.shape_text` -- the one filter
every clause passes on its way to the engine (the voice session's `_enqueue`
and `speak_fixed`, and the presynth's `FirstClause._start`), so a pair split
across streamed deltas is whole there -- and on the `turns` row
(`RunEngine._persist_assistant_turn`), which the console's transcript draws
(`console/index.html` `onRow`) and the history reads. An L4 remark is a turn
(`social.submit` -> the engine) released by `gates.RemarkHold` onto the same
voice session and written by the same row writer.

Only paired emphasis around words: `2*3`, `snake_case`, `a_b.com` and a lone
asterisk survive.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from brain.gateway_voice.presynth import FirstClause
from brain.gateway_voice.session import VoiceConfig, VoiceSession
from brain.gateway_voice.tts import ClauseCutter, shape_text
from brain.store import Store
from brain.turn import RunState
from brain.turn.engine import RunEngine
from brain.turn.gates import RemarkHold
from mind.words import strip_emphasis

from tests.rules.live_state import no_live_state_dir  # noqa: F401

#: The bench line, verbatim in shape.
RAW = ("SAY: I read that *Against the Day* was never actually a finalist, "
       "only a blurb for *The Crying of Lot 49*. [EMOTION:curious]")
SAID = ("I read that Against the Day was never actually a finalist, "
        "only a blurb for The Crying of Lot 49.")
#: The same reply streamed with each pair split across deltas.
SPLIT = ["SAY: I read that *Against", " the Day* was never actually a finalist, ",
         "only a blurb for *The Crying", " of Lot 49*. [EMOTION:curious]"]


def _tts_texts(deltas: list[str]) -> list[str]:
    """What the voice session hands the TTS engine: the queued items' text,
    through the real `_speak_clause` and `_enqueue`."""
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    async def go():
        s = VoiceSession(send_json=_json, send_bytes=_bytes, config=VoiceConfig(),
                         stt_engine=None, tts_engine=None, ledger=[].append)
        s.driven = True

        async def _open():
            return True

        s._open_tts = _open  # type: ignore[method-assign]
        s._start_worker = lambda: None  # type: ignore[method-assign]
        s._worker = None
        for d in deltas:
            await s._on_delta(d)
        await s._on_terminal("final")
        out = []
        while not s._queue.empty():
            out.append(s._queue.get_nowait().text)
        return out

    return asyncio.run(go())


def _row(tmp_path, text: str, trigger: str) -> str:
    with Store.open(tmp_path / "t921e.db") as store:
        engine = SimpleNamespace(store=store, writer="brain.turn",
                                 _next_turn_seq=lambda sid: 1,
                                 _spend_noticed=lambda run, tid: None)
        run = SimpleNamespace(session_id="bench-921e", run_id="r921e", text=text, seq=1,
                              state=RunState.FINAL,
                              turn=SimpleNamespace(source_proposal_run=None, trigger=trigger))
        tid = RunEngine._persist_assistant_turn(engine, run)  # type: ignore[arg-type]
        return str(store.query("turns", where={"id": tid})[0]["text"] or "")


@pytest.mark.parametrize("deltas", [[RAW], SPLIT], ids=["whole", "split"])
def test_the_reply_path_speaks_the_title_without_its_marks(deltas):
    said = " ".join(_tts_texts(deltas))
    assert "*" not in said
    assert " ".join(said.split()) == SAID


def test_the_l4_path_speaks_the_title_without_its_marks():
    hold = RemarkHold(speak=lambda text: True)
    hold.feed(RAW)
    released, declined = hold.flush()
    assert not declined and released
    said = " ".join(_tts_texts([released]))
    assert "*" not in said
    assert " ".join(said.split()) == SAID


def test_the_presynth_clause_zero_is_without_its_marks():
    class _Engine:
        async def stream(self, text, instruct):
            if False:
                yield b""

    async def go():
        fc = FirstClause(run_id="r921e", session_id="s921e", tts_engine=_Engine(),
                         cutter=ClauseCutter())
        for d in SPLIT:
            fc.feed(d)
        fc.end()
        text = fc.text
        fc.cancel("test")
        return text

    text = asyncio.run(go())
    assert text and "*" not in text and "Against the Day" in text


@pytest.mark.parametrize("trigger", ["voice", "proactive"], ids=["reply", "l4"])
def test_the_console_row_is_without_its_marks(tmp_path, trigger):
    row = _row(tmp_path, RAW, trigger)
    assert row == SAID + " [EMOTION:curious]", "the turns row the console draws"


@pytest.mark.parametrize("text, out", [
    ("*Title*", "Title"),
    ("**bold** words", "bold words"),
    ("_Title_ and __two__", "Title and two"),
    ("run `make test` now", "run make test now"),
    ("2*3 is six", "2*3 is six"),
    ("2 * 3 is six", "2 * 3 is six"),
    ("snake_case stays", "snake_case stays"),
    ("mail a_b.com", "mail a_b.com"),
    ("a lone * here", "a lone * here"),
    ("*", "*"),
    ("a footnote*", "a footnote*"),
    ("[EMOTION:very_happy] [LOOK:left_up]", "[EMOTION:very_happy] [LOOK:left_up]"),
])
def test_only_paired_emphasis_around_words_goes(text, out):
    assert strip_emphasis(text) == out
    assert shape_text(text) == out
