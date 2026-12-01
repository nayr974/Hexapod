"""Brief 727: a reply does not ask again what he has answered.

His words (2026-12-01): "After I told it an answer to the "white phone"
question, it did not resolve it then repeated it to an unrelated statement".

Run `r1a5a9cb39eb5` (18:17:50Z, turn 48155) answered his "Alec has nothing to
do with how our conversations go." with a word-for-word copy of its 18:08
question (turn 48139), which he had answered at 48140 and 725 had resolved.
Its sealed history (724's stored prompt, ledger 8092380) held three lines
nobody heard (48147, 48149, 48151: `speech_outcome` silent), and its Self
block read "Mood: happy -- worked out About talking phone: Where the white
phone he picks up goes".

The fixture (`tests/fixtures/727_white_phone_frame.json`) is gx10-1's rows,
read-only: the day's `reachy` turns to 48155 under the boundary that held,
their tool calls, bindings and gateway rows, 724's stored prompt and request
row, the voiced ring's lines and the two curiosity rows.

The arms, each seen to fail on the tree before 727:

(a) the 18:17:50 frame, rebuilt by the brain's own assembler from the rows,
    no longer holds the three silent lines (it still holds 48139's), and a
    silent run's row is `silent` the instant it is written;
(b) a reply whose first sentence repeats a resolved voiced question is not
    spoken, and the second request carries the line; a first question never
    asked before passes untouched; a statement is not checked;
(c) the Self line for a resolved question carries no sentence ending in "?"
    and none of its wording; a denied premise is not "worked out".

No date literal (every instant is the fixture rows'), no sleep, no model.
"""

from __future__ import annotations

import hashlib
import json
import math
import pathlib
import re

import pytest
from brain.context.blocks import approx_tokens
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import Turn

from tests.bench645 import live_shape
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    Gateway,
    engine_for,
    judged,
    judgement_done,
    memory_tool,
    spoken,
)

REPO = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests/fixtures/727_white_phone_frame.json"
SESSION = "bench-727"
TZ = "America/Vancouver"

#: Literals, so an arm fails by assertion and not by import on the old tree.
EVENT = "asked_again"
LINE_HEAD = "Already asked and answered"

SILENT_IDS = (48147, 48149, 48151)
ASKED_ID, HIS_ID, REPEAT_ID, ANSWER_ID = 48139, 48154, 48155, 48140


@pytest.fixture(scope="module")
def fx() -> dict:
    return json.loads(FIXTURE.read_text())


def turn_of(fx: dict, ident: int) -> dict:
    return next(t for t in fx["turns"] if t["id"] == ident)


def events(store, name: str) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"})
            if isinstance(r["json"], dict) and r["json"].get("event") == name]


# ======================================================================
# (a) a line that was not heard is not in the history as said
# ======================================================================


def test_the_live_frame_held_the_three_silent_lines(fx):
    """The fixture IS the 18:17:50 frame: 724's stored system message held
    the three lines, and their rows say nobody heard them."""
    system = fx["prompt_text"]["text"]
    for ident in SILENT_IDS:
        row = turn_of(fx, ident)
        assert row["speech_outcome"] == "silent"
        assert row["text"] in system
    assert set(SILENT_IDS) <= set(fx["turn_request"]["history_row_ids"])


def rebuilt_frame(tmp_path, fx) -> list[dict]:
    """The frame for his turn 48154, rebuilt by the brain's own assembler over
    the day's rows, written one by one as the brain read them (724)."""
    path = tmp_path / "frame-727.db"
    turns = [dict(t, session_id=SESSION) for t in fx["turns"] if t["id"] < HIS_ID]
    live_shape.seed_history(path, boundary_seq=fx["boundary_seq"],
                            boundary_at=fx["boundary_at"], turns=(),
                            tool_calls=fx["tool_calls"],
                            speaker_bindings=fx["speaker_bindings"], ledger=fx["ledger"])
    with Store.open(path) as store:
        asm = live_shape.live_assembler(store, count_tokens=approx_tokens)
        live_shape.walk_day(path, asm, session=SESSION, turns=turns)
        his = turn_of(fx, HIS_ID)
        live_shape.walk_day(path, asm, session=SESSION, turns=[dict(his, session_id=SESSION)])
        built = asm.build(his["text"], session_id=SESSION, speaker="Ryan")
    return list(built.messages)


def test_the_rebuilt_frame_no_longer_holds_the_three_silent_lines(tmp_path, fx):
    frame = "\n".join(str(m.get("content") or "") for m in rebuilt_frame(tmp_path, fx))
    for ident in SILENT_IDS:
        assert turn_of(fx, ident)["text"] not in frame, ident
    #: What he heard stays: the question, his answer, the line after it.
    for ident in (ASKED_ID, ANSWER_ID, 48153):
        assert turn_of(fx, ident)["text"] in frame, ident
    #: No speak-first marker is left standing with no line after it.
    assert not re.search(r"\[spoke first, unprompted\]\s*(?:\n\s*\n|$)", frame)


@pytest.mark.asyncio
async def test_a_silent_line_is_silent_on_its_row_the_instant_it_is_written(tmp_path):
    """Turn 48147's row and its recorder mark were 5 ms apart, and the seal
    after a reply refreshes the region from the rows: the mark is on the row
    before anything can read it."""
    from brain.turn.gates import RemarkHold

    with Store.open(tmp_path / "persist-727.db") as store:
        gateway = Gateway([[TextDelta(text="Ryan, who's John Funk? I've been turning it over.")]])
        engine, _sink = engine_for(store, gateway, [], late=False)
        engine.remark_silence = lambda: RemarkHold(speak=lambda text: False)
        engine.silence = engine.remark_silence
        seen: list = []
        spend = engine._spend_noticed

        def at_write(run, turn_id):
            seen.append(store.query("turns", where={"id": turn_id})[0].get("speech_outcome"))
            return spend(run, turn_id)

        engine._spend_noticed = at_write
        await engine.submit(Turn(text="(nothing was said to you)", session_id=SESSION,
                                 trigger="proactive", via="social"))
        await engine.settle()
    assert seen == ["silent"]


# ======================================================================
# (b) the reply's own question is checked before it is spoken
# ======================================================================


def bag(text: str) -> list[float]:
    """A deterministic stand-in for 707's embedder: hashed content words,
    unit length. The same question is the same vector; another is far."""
    vec = [0.0] * 64
    for word in re.findall(r"[a-z]+", text.lower()):
        if len(word) > 2:
            vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % 64] += 1.0
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


class Embedder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def __call__(self, texts, *, deadline_s=None, priority=1, tags=None, **_kw):
        self.calls.append(list(texts))
        return [bag(t) for t in texts]


def seed_mind(store, fx) -> None:
    """The voiced ring's lines and the two curiosity rows as they stood, and
    the day's boundary that held."""
    from mind.common import write_state

    write_state(store, "mind.voiced", {"lines": fx["voiced_lines"]}, writer="test.727")
    for row in fx["curiosities"]:
        store.set("state", row["key"], {"json": row["json"]}, writer="test.727")
    store.set("state", "day_boundary", {"json": {"at": fx["boundary_at"],
                                                 "boundary_seq": fx["boundary_seq"]}},
              writer="test.727")


def words(text: str) -> list[TextDelta]:
    """Word by word, as a live stream arrives."""
    return [TextDelta(text=w) for w in text.replace(" ", "\0 ").split("\0")]


def rig(store, fx, passes):
    try:
        from brain.turn.asked_again import Checker
    except ImportError:  # the tree before 727: no check, so the arms fail by assertion
        Checker = None  # noqa: N806

    seed_mind(store, fx)
    gateway = Gateway(passes, judge=judged())
    engine, sink = engine_for(store, gateway, [memory_tool([], [])])
    engine.history_gate = lambda sid: judgement_done(engine)
    embed = Embedder()
    if Checker is not None:
        engine.asked_again = Checker(store, embed, tz=TZ)
    return engine, sink, gateway, embed


async def his(engine, text: str) -> None:
    await engine.submit(Turn(text=text, session_id=SESSION, via="voice", speaker="Ryan"))
    await engine.settle()


ANSWER = "[EMOTION:neutral] Fair enough, Alec's out of it. What was the bit, then?"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-727.db") as handle:
        yield handle


@pytest.mark.asyncio
async def test_the_repeat_of_a_resolved_question_is_not_spoken_and_is_asked_again(store, fx):
    repeat = turn_of(fx, REPEAT_ID)["text"]
    engine, sink, gateway, _embed = rig(store, fx, [words(repeat), words(ANSWER)])
    await his(engine, turn_of(fx, HIS_ID)["text"])
    said = spoken(sink)
    assert "white phone" not in said.lower(), said
    assert said == ANSWER
    assert len(gateway.requests) == 2, "a hit costs one more request"
    second = "\n".join(str(m.get("content") or "") for m in gateway.requests[1].messages)
    first = "\n".join(str(m.get("content") or "") for m in gateway.requests[0].messages)
    assert LINE_HEAD not in first
    (line,) = [ln for ln in second.splitlines() if LINE_HEAD in ln]
    assert "Where does the white phone go when you carry it out of my sight?" in line
    assert turn_of(fx, ANSWER_ID)["text"] in line
    from brain.turn.asked_again import clock_of

    said_at = next(x.get("said_at", x.get("at")) for x in fx["voiced_lines"]
                   if x["run_id"] == turn_of(fx, ASKED_ID)["run_id"])
    assert f"at {clock_of(said_at, TZ)} " in line, line
    (row,) = events(store, EVENT)
    assert row["outcome"] == "hit" and row["asked_key"].startswith("curiosity.about-talking")
    #: The record holds the reply that was said, never the dropped repeat.
    rows = [r["text"] for r in store.query("turns", where={"role": "assistant"})]
    assert rows == [ANSWER]


@pytest.mark.asyncio
async def test_a_first_question_never_asked_before_passes_untouched(store, fx):
    fresh = "Did the coffee machine ever get fixed? It was rattling all week."
    engine, sink, gateway, embed = rig(store, fx, [words(fresh)])
    await his(engine, turn_of(fx, HIS_ID)["text"])
    assert spoken(sink) == fresh
    assert len(gateway.requests) == 1
    (row,) = events(store, EVENT)
    assert row["outcome"] == "miss" and row["against"] >= 1
    #: The one embed on the path is the head question's.
    assert embed.calls[-1] == ["Did the coffee machine ever get fixed?"]


@pytest.mark.asyncio
async def test_a_statement_is_not_checked(store, fx):
    said = "The white phone goes wherever you carry it out of my sight, I suppose."
    engine, sink, gateway, embed = rig(store, fx, [words(said)])
    await his(engine, turn_of(fx, HIS_ID)["text"])
    assert spoken(sink) == said
    assert len(gateway.requests) == 1
    assert events(store, EVENT) == []
    assert all(len(c) != 1 or c[0] != said for c in embed.calls)


@pytest.mark.asyncio
async def test_with_nothing_resolved_a_question_costs_no_embed(store, fx):
    """A session with no resolved voiced question: nothing to compare, no
    embed on the path at all."""
    repeat = turn_of(fx, REPEAT_ID)["text"]
    engine, sink, gateway, embed = rig(store, fx, [words(repeat)])
    from mind.common import write_state

    write_state(store, "mind.voiced", {"lines": []}, writer="test.727")
    await his(engine, turn_of(fx, HIS_ID)["text"])
    assert spoken(sink) == repeat
    assert len(gateway.requests) == 1
    assert embed.calls == []


# ======================================================================
# (c) the mood's cause names what happened without the question's wording
# ======================================================================


def self_line_after(store, row: dict, *, denied: bool) -> str:
    from mind.common import read_state, write_state
    from mind.worth import DENIED_FIELD

    from mind import curiosity, mood

    now = float(row["at"])
    write_state(store, mood.STATE, mood.fresh_state(now, alone=False), writer="test.727")
    made = curiosity.add(store, row["question"], now=now, resolve_via=curiosity.ROUTE_ASKED,
                         origin="voiced")
    key = made["key"]
    if denied:
        cur = store.get("state", key)["json"]
        store.set("state", key, {"json": {**cur, DENIED_FIELD: {"turn": ANSWER_ID}}},
                  writer="test.727")
    curiosity.resolve(store, key, row["answer"], now=now + 1, via=curiosity.ROUTE_ASKED,
                      source=f"turn:{ANSWER_ID}")
    state = read_state(store, mood.STATE)
    return str(mood.derive(state, now + 2)["mood_line"])


@pytest.mark.parametrize("denied", [False, True])
def test_the_self_line_for_a_resolved_question_asks_nothing(store, fx, denied):
    asked = next(b for line in fx["voiced_lines"] for b in line.get("booked") or ()
                 if b.get("key"))
    at = next(line["at"] for line in fx["voiced_lines"] if line.get("booked"))
    #: A short question: the 60-character cut kept the "?" whole before 727.
    row = {"question": "Who is the white phone's owner?", "answer":
           turn_of(fx, ANSWER_ID)["text"], "at": at}
    line = self_line_after(store, row, denied=denied)
    sentences = re.split(r"(?<=[.?!;])\s+|\s+[—-]\s+", line)
    assert not any(s.rstrip().endswith("?") for s in sentences), line
    assert row["question"].rstrip("?") not in line, line
    if denied:
        assert "worked out" not in line, line
    assert asked  # the fixture's booking is the shape this row stands for


def test_the_cause_names_the_page_subject_not_its_wording(fx):
    from mind import curiosity

    phone = next(r["json"] for r in fx["curiosities"]
                 if r["key"].startswith("curiosity.about-talking"))
    cause = curiosity.resolved_cause(phone)
    assert "talking phone" in cause
    assert "Where the white phone" not in cause and "?" not in cause
    assert not cause.startswith("worked out")


# ======================================================================
# (d) a speak-first line's control cue is neither voiced nor written
# ======================================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("ident", [48153])
async def test_a_speak_first_lines_say_cue_is_not_its_words(tmp_path, fx, ident):
    """Turn 48153 (a retried remark) was written "SAY: Hey, ..." and read back
    as said ("Just now: you said “SAY: Hey ...”" in the 18:17:50 frame)."""
    from brain.turn.gates import RemarkHold

    line = turn_of(fx, ident)["text"]
    assert line.startswith("SAY: ")
    with Store.open(tmp_path / "say-727.db") as db:
        gateway = Gateway([words(line)])
        engine, sink = engine_for(db, gateway, [], late=False)
        engine.remark_silence = lambda: RemarkHold(speak=lambda text: True)
        engine.silence = engine.remark_silence
        await engine.submit(Turn(text="(nothing was said to you)", session_id=SESSION,
                                 trigger="proactive", via="social"))
        await engine.settle()
        rows = [r["text"] for r in db.query("turns", where={"role": "assistant"})]
    out = spoken(sink)
    assert "SAY" not in out, out
    assert out == line[len("SAY: "):]
    assert rows == [line[len("SAY: "):]]


def test_only_the_head_cue_goes():
    from brain.turn.gates import strip_say

    assert strip_say("[EMOTION:happy] SAY: Hey.") == "[EMOTION:happy] Hey."
    assert strip_say("say:Hey.") == "Hey."
    assert strip_say("You said say: twice.") == "You said say: twice."
    assert strip_say("Hey. SAY: no.") == "Hey. SAY: no."
