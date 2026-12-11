"""BRIEF 668: it looks closely before it asks about a thing.

Ryan, 2026-11-27: "before the robot asks about an object, make sure it
examines them with it's main camera and not just creates a curiosity based on
a low-accuracy VLM line".

Real `Store` under tmp_path; the agenda, the decider's `due`, the look runner
(`brain.body.look_first.LookFirst`) and the raise's words (`social.perform`)
are the production ones. The camera is a scripted executor standing in for the
`camera` tool's own (651's route, driven end to end by test_651), and the one
call it receives is asserted to be that route: a `target`, `detail` (the main
model), the item's question beside the frame.
"""

from __future__ import annotations

import asyncio
import random
import time

import pytest
from brain.body import gaze_policy as gp
from brain.body.look_first import LookFirst, camera_executor
from brain.social import moment as moment_mod
from brain.social import perform
from brain.social import rows as social_rows
from brain.store import Store
from brain.tools.camera import aborted_result
from brain.tools.config import ToolsConfig
from mind.candidates import Candidate

from mind import agenda, cooling, curiosity, pursuit, residents, sighting
from tests.rules.test_social_perform import _SubmitEngine

SESSION = "reachy-668"
THING = "shelf"
SCENE_QUESTION = "I haven't seen a shelf in this room before."
SEEN_TEXT = "A tall white bookshelf with a model of the ISS on its top shelf."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-668.db") as s:
        yield s


def _item(key: str, question: str) -> agenda.Item:
    return agenda.Item(subject=key, origin="topic", best_moment=agenda.MOMENT_ANY,
                       why="topic", store_key=key, family=key,
                       topic_key=cooling.topic_key(question))


def _put(store, item: agenda.Item, now: float) -> None:
    state = agenda.load(store, now=now)
    agenda.add(state, item, now=now)
    assert agenda.save(store, state)


def _scene_item(store, now: float) -> str:
    """The detector's glance (`moment._arm_view`'s own writer and kind), on
    the agenda as a topic item: a thing seen only by the scene line."""
    key = residents.arm_curiosity(
        store, now=now, faculty="brain.social.moment", kind=residents.KIND_VIEW_OBJECT,
        arm_id=f"view.object.{THING}", question=SCENE_QUESTION, watch_terms=[THING],
        refractory_s=60.0, about=THING, origin=residents.VIEW_ORIGIN, ephemeral=True)
    _put(store, _item(key, SCENE_QUESTION), now)
    return key


def _due_keys(store, now: float) -> list[str]:
    state = agenda.load(store, now=now)
    return [r.get("store_key") for r in agenda.due(state, now=now, moment=agenda.MOMENT_ANY)]


class Camera:
    """A scripted camera executor; records every call it is given."""

    def __init__(self, result) -> None:
        self.result = result
        self.calls: list[dict] = []

    async def __call__(self, arguments):
        self.calls.append(dict(arguments))
        return self.result(arguments) if callable(self.result) else self.result


def _said(text: str) -> dict:
    return {"ok": True, "description": text, "tier": "a"}


def _look(store, camera, now: float, busy=lambda: False) -> dict:
    runner = LookFirst(store, camera=camera, busy=busy, wall=lambda: now)
    return asyncio.run(runner.look_once())


# ------------------------------------------------------------ (1) the gate


def test_a_scene_line_item_waits_for_a_look_and_a_confirming_one_makes_it_askable(store):
    now = time.time()
    key = _scene_item(store, now - 60.0)
    assert key not in _due_keys(store, now), "offered to the decider before any look"
    row = next(r for r in agenda.load(store, now=now)["items"] if r["store_key"] == key)
    assert row[sighting.GROUND_FIELD] == sighting.GROUND_SCENE and row["thing"] == THING
    camera = Camera(_said(f"SEEN {SEEN_TEXT}"))
    out = _look(store, camera, now)
    assert out["looked"] == sighting.SEEN
    (call,) = camera.calls
    #: 651's route: the thing as the target, the main model, the question beside it.
    assert call["target"] == THING and call["detail"] is True
    assert SCENE_QUESTION in call["question"]
    assert key in _due_keys(store, now + 1.0), "a confirming look left it unaskable"


def test_the_raise_after_a_look_speaks_from_the_look_and_marks_its_inference(store):
    now = time.time()
    key = _scene_item(store, now - 60.0)
    _look(store, Camera(_said(f"SEEN {SEEN_TEXT}")), now)
    clock = [1000.0]
    wall = lambda: now + clock[0] - 1000.0  # noqa: E731
    m = moment_mod.Moment(store, rest=None, clock=lambda: clock[0], wall=wall)
    gate = moment_mod.Gate(store, m, clock=lambda: clock[0], wall=wall, rng=random.Random(7))
    decision = gate.decide(Candidate(source="agenda", target="id:Ryan", value=40.0,
                                     lowest_rung=social_rows.RUNG_WORDS, why="agenda"),
                           episode="e1", present=["id:Ryan"], muted=False)
    assert decision["act"] is True
    decision = {**decision, "store_key": key, "subject": key, "origin": "topic",
                "agenda_id": _item(key, SCENE_QUESTION).ident()}
    engine = _SubmitEngine(store, "That bookshelf, is the ISS model one you built?")
    asyncio.run(perform.perform(decision, store=store, engine=engine, speech_enabled=True,
                                tts_ok=lambda: True, session_id=SESSION, opening="op1",
                                now=now + 1.0))
    (turn,) = engine.turns
    context = str(turn.system_context)
    assert SEEN_TEXT in context, context
    #: BRIEF 728: in the first person.
    assert "my inference" in context and "not his words" in context


# ------------------------------------------------------------ (2) something else


def test_a_look_that_shows_something_else_closes_it_and_nothing_is_asked(store):
    now = time.time()
    key = _scene_item(store, now - 60.0)
    out = _look(store, Camera(_said("OTHER It is a stack of cardboard boxes.")), now)
    assert out["looked"] == sighting.OTHER and out["retired"] is True
    record = (store.get("state", key) or {})["json"]
    assert record["status"] != "open" and record["retracted_why"] == sighting.MISREAD_WHY
    assert key not in _due_keys(store, now + 1.0)
    state = agenda.load(store, now=now + 1.0)
    assert sighting.looks(state)[key]["outcome"] == sighting.OTHER, "the look was not kept"
    #: and nothing deleted: the record is still in the store
    assert store.get("state", key) is not None


# ------------------------------------------------------------ (3) not found


def test_a_look_that_finds_nothing_leaves_it_unaskable_and_the_same_line_does_not_rearm_it(store):
    now = time.time()
    key = _scene_item(store, now - 60.0)
    camera = Camera(_said("NOTHING There is a bare wall where the shelf was said to be."))
    out = _look(store, camera, now)
    assert out["looked"] == sighting.NOT_FOUND
    assert key not in _due_keys(store, now + 1.0)
    #: the same line is not trusted again: no second look ...
    later = now + 10 * sighting.LOOK_HL_S
    assert _look(store, camera, later)["skipped"] == "none"
    assert len(camera.calls) == 1
    #: ... and the detector's label coming back does not spike it
    record = (store.get("state", key) or {})["json"]
    assert sighting.distrusts(record, f"label:{THING}")
    salience = float(record["salience"])
    ledger_id = store.append("ledger", {"source": "perception", "json": {
        "event": "object.enter", "label": THING}}, writer="perception.objects")
    pursuit_state = {"cursor": ledger_id - 1}
    store.set("state", "mind.pursuit", {"json": pursuit_state}, writer=pursuit.WRITER)
    counts = pursuit.tick(store, now=later)
    assert counts["opportunities"] == 0 and counts.get("distrusted") == 1, counts
    assert float((store.get("state", key) or {})["json"]["salience"]) <= salience
    assert store.get("state", key) is not None


# ------------------------------------------------------------ (4) his words


def test_an_item_grounded_in_his_words_about_the_same_thing_is_askable_at_once(store):
    now = time.time()
    got = curiosity.add(store, "What does he keep on the shelf by the window?",
                        now=now - 60.0, origin="live", resolve_via="ask him")
    key = got["key"]
    _put(store, _item(key, "shelf by the window"), now - 60.0)
    assert key in _due_keys(store, now)
    row = next(r for r in agenda.load(store, now=now)["items"] if r["store_key"] == key)
    assert row[sighting.GROUND_FIELD] == ""


# ------------------------------------------------------------ (5) his voice


def test_his_onset_during_the_look_cancels_it_and_the_item_is_unchanged(store):
    now = time.time()
    key = _scene_item(store, now - 60.0)
    before = agenda.load(store, now=now)
    camera = Camera(aborted_result({"busy": True}, look_ms=0))
    out = _look(store, camera, now)
    assert out["skipped"] == "voice"
    after = agenda.load(store, now=now)
    assert sighting.looks(after) == sighting.looks(before) == {}
    assert key not in _due_keys(store, now + 1.0)
    #: and an opening during his turn takes no look at all
    camera = Camera(_said(f"SEEN {SEEN_TEXT}"))
    assert _look(store, camera, now, busy=lambda: True)["skipped"] == "busy"
    assert camera.calls == []


# ------------------------------------------------------------ the wiring


def test_the_idle_chooser_offers_the_opening_once_per_new_goal():
    seen: list[float] = []
    driver = gp.GazePolicyDriver(gp.Explore(), rng=random.Random(3),
                                 on_look_around=seen.append)
    at = 0.0
    for _ in range(4000):
        driver.tick(at)
        at += 0.1
    assert seen, "no opening offered while looking around"
    assert len(seen) == driver.counts.explore_goals


def test_the_look_is_the_camera_tools_own_route_and_a_head_it_cannot_turn_is_no_look(store):
    now = time.time()
    key = _scene_item(store, now - 60.0)
    look = camera_executor(ToolsConfig.from_env({}), object(), None)
    out = _look(store, look, now)
    assert out["skipped"] == "failed"
    assert key not in _due_keys(store, now + 1.0)
    assert sighting.looks(agenda.load(store, now=now)) == {}


def test_the_switch_is_named_and_on_by_default():
    assert sighting.ENV == "BRAIN_LOOK_FIRST"
    assert sighting.enabled({}) is True
    assert sighting.enabled({"BRAIN_LOOK_FIRST": "0"}) is False


def test_a_scene_pass_wonder_naming_a_thing_in_the_room_stands_on_the_scene_line(store):
    from brain.mind_loop import inner_life as il

    now = time.time()
    store.set("state", "room_now", {"json": {"objects": [{"label": THING}]}},
              writer="perception.room")
    #: BRIEF 697c (2): the curiosity is asked by the WONDER's line to him.
    question = "Is that a model of the ISS on the shelf behind you?"
    il.apply_effects(store, [{"kind": "WONDER", "text": "Is that an ISS model behind him?",
                              "to_him": question, "rests": {"on": "guess"}}], now=now,
                     event={"ledger_id": 4242, "text": "a model on a shelf"})
    key = next(k for k, r in curiosity.open_rows(store) if r.get("question") == question)
    assert sighting.record_ground((store.get("state", key) or {})["json"]) == (THING, "sev:4242")
    _put(store, _item(key, question), now)
    assert key not in _due_keys(store, now + 1.0)
    #: a pass no scene line armed is untouched
    other = "Do you keep your vinyl records on the shelf in alphabetical order?"
    il.apply_effects(store, [{"kind": "WONDER", "text": "Are his records in order?",
                              "to_him": other, "rests": {"on": "guess"}}], now=now, event=None)
    key2 = next(k for k, r in curiosity.open_rows(store) if r.get("question") == other)
    assert sighting.record_ground((store.get("state", key2) or {})["json"]) is None
