"""BRIEF 380: a scene event reaches the mind, and a striking one gets a reaction.

Ryan, decision 148: "The SEV doesn't seem to do much. I've never heard the
robot actively comment on something I've done. The old app had a novelty score
for events, and highly novel events would evoke a reaction. I feel like we're
missing that." gx10-2's read: about 875 describes of him a day reach a
`sev_event` ledger row and `state.room_now.doing`, and nothing read either.

Four parts, each the mind's own path and no new proposer (decision 83):

  (1) HAPPENING -- the room block renders the emitted events of the last
      180 s, top five by salience, strong or faint, with their age.
  (2) THE SCENE_CHANGE TRIGGER RETURNS -- armed only by an emitted event whose
      novelty clears the detector's own strong band, once per 45 s, eight a day.
  (3) A REACTION ITEM -- a scene pass that has something to say writes ONE
      agenda item of origin `reaction` through `mind_say`'s writer, bound to the
      event, shelf 120 s then kept and never raised; its act's cause is kind
      `event` with the event's text.
  (4) A BIND -- an event whose referent matches an open intention or a live
      curiosity is written as a note on that item, nothing more.

Every `sev_event` row here is built by the REAL writer
(`perception.sev.SevStage._event_row`, with the real `salience` blend), as
`test_row_keys.sev_event_row` builds it, and appended under perception's own
source. Every instant is derived from a row this file seeds; no date literal.
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
import json
import time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.context import blocks
from brain.context.assembly import LiveBlockSource
from brain.gateway import TextDelta
from brain.mind_loop import inner_life as il
from brain.mind_loop import say as say_task
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import bid as bid_mod
from brain.social import perform as perform_mod
from brain.social import rows
from brain.store import Store
from brain.store import store as store_mod
from brain.turn import ManualClock, RunEngine
from mind.common import DEFAULT_TZ, append_ledger, epoch, iso, read_state, write_state

from mind import agenda, intentions, worth

from .test_367_a_bid_knows_what_caused_it import WHO, _felt, rig
from .test_social_l4 import SESSION

STRONG_TEXT = "picks up the blue mug and raises it overhead"
FAINT_TEXT = "shifts in the chair"


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-380.db") as handle:
        yield handle


def seeded_now(store) -> float:
    """The instant this file works from: the stamp of a row it seeded."""
    append_ledger(store, il.LEDGER_SOURCE, {"event": "bench.380.seed"}, writer="test")
    got = store.query("ledger", order="id desc", limit=1)
    ts = epoch(got[0].get("ts"))
    assert ts is not None
    return float(ts)


def local_noon(at: float) -> float:
    """Noon of `at`'s own local day, so a run of events cannot cross midnight."""
    local = _dt.datetime.fromtimestamp(at, ZoneInfo(DEFAULT_TZ))
    return local.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


def sev_event(store, *, text: str, at: float, novelty: float, vl: float,
              name: str | None = None) -> int:
    """One `sev_event` row through the REAL writer, appended as perception
    appends it. Returns its ledger id."""
    from perception.sev import (
        Clip,
        Confirmation,
        MotionScore,
        NoveltyResult,
        Reply,
        SevStage,
        salience,
    )

    stage = SevStage(faces=None, client=object(), start=False,
                     yield_to_speech=False, pause_enabled=False)
    if name is not None:
        stage._actor = lambda: {"name": name, "confidence": 0.9,  # type: ignore[method-assign]
                                "source": "room_now"}
    clip = Clip(frames=[(at - 4.0, b"a"), (at - 3.0, b"b")], onset=at - 4.0,
                end=at - 0.5, width=1280, height=720, mp4=b"x" * 64, mux_ms=12.0)
    #: `ring_held` past the detector's minimum, so the novelty term counts --
    #: the live state of a detector that has run for a minute.
    scored = salience(novelty=novelty, motion=20.0, vl_score=vl, ring_held=10)
    row = stage._event_row(
        event_id=f"sev_{int(at * 1000) % 10**9:09d}", at=iso(at), ts=iso(at),
        text=text, doing="sitting at a desk", trigger="motion", scored=scored,
        novelty=NoveltyResult(novelty=novelty, similarity=1.0 - novelty,
                              prior="sits down"),
        confirm=Confirmation(confirmed=True, via="persistence"),
        keyframe=None, clip=clip,
        score=MotionScore(motion=20.0, pairs=8, shift_px=2.0),
        reply=Reply(doing="sitting at a desk", event=text, vl_score=vl,
                    form="lines", raw_chars=64),
        usage={"prompt_tokens": 3615, "completion_tokens": 21},
        call_ms=3540.0, started=at - 3.5, fire_at=at - 4.0)
    return int(store.append("ledger", {"source": "perception", "json": row},
                            writer="perception.sev"))


def strong(store, at: float, text: str = STRONG_TEXT, **kw: Any) -> int:
    return sev_event(store, text=text, at=at, novelty=0.8, vl=0.7, **kw)


def faint(store, at: float, text: str = FAINT_TEXT) -> int:
    #: EMITTED (salience 0.495 clears 0.3) and FAINT: novelty under the floor.
    return sev_event(store, text=text, at=at, novelty=0.3, vl=0.7)


def armed(store, now: float, cursor: dict[str, Any] | None = None):
    readings = il.take_readings(store, now)
    folded, _changed = il.arm(readings, dict(cursor or {}), now=now)
    return folded, il.choose_trigger(readings, folded, now=now)


def spent(cursor: dict[str, Any]) -> dict[str, Any]:
    """The cursor after a pass thought about the armed event (`_disarm`)."""
    return {**cursor, "armed": {k: v for k, v in (cursor.get("armed") or {}).items()
                                if k != il.TRIGGER_SCENE}}


# ------------------------------------------------------------- (1) HAPPENING


def room_payload(*, wall: float, doing: str = "") -> dict[str, Any]:
    """`state.room_now` as `RoomStage` writes it, with SEV's own fold on it."""
    from perception.ingest_head import FrameSlot
    from perception.people import PeopleModel, PersonsStage
    from perception.room import RoomStage
    from perception.sev import SevStage

    sev = SevStage(faces=None, client=object(), start=False,
                   yield_to_speech=False, pause_enabled=False, wall=lambda: wall)
    if doing:
        #: twenty seconds before the turn that reads it, the row one second old
        sev.doing = {"text": doing, "ts": iso(wall - 19.0), "wall": wall - 19.0,
                     "actor": {"name": None}, "confirmed": True,
                     "confirm_via": "recurrence"}
    people = PeopleModel()
    stage = RoomStage(PersonsStage(faces=None, people=people), store=None,
                      entities=False, gist=None, wall=lambda: wall, sev=sev)
    slot = FrameSlot(frame=None, fresh=True, age_s=0.1, camera="ok",
                     camera_ok=True, dark_s=0.0, frozen_s=0.0)
    return stage.payload(slot, people.snapshot(5000.0), mono=5000.0, wall=wall)


def test_the_room_block_carries_a_happening_line_and_none_for_a_stale_event(store):
    """WHAT REDS THIS (pre-380): `render_room` read nothing SEV wrote --
    `SEV_EVENT_READS` was declared and unexercised, `ROOM_DOING` likewise."""
    now = time.time()
    store.set("state", "room_now",
              {"json": room_payload(wall=now - 1.0, doing="typing at the desk")},
              writer="perception.room")
    strong(store, now - 12.0)
    faint(store, now - 40.0)
    stale = "waves both arms at the window"
    strong(store, now - (blocks.HAPPENING_MAX_AGE_S + 60.0), text=stale)
    unemitted = "blinks once"
    sev_event(store, text=unemitted, at=now - 5.0, novelty=0.1, vl=0.1)

    text = LiveBlockSource(store).room(now)

    #: BRIEF 720: the camera's lines ride under its caution, worded as seen;
    #: the real writer confirms by persistence, so the striking event rides,
    #: and the faint "shifts in the chair" and the steady "typing at the desk"
    #: are passing moments about his posture, which do not.
    from brain.context import sighting

    assert sighting.SIGHT_HEADER in text, text
    lines = text.splitlines()
    hit = [ln for ln in lines if STRONG_TEXT in ln]
    assert hit == [f"- seen 12 s ago: {STRONG_TEXT}"], text
    assert FAINT_TEXT not in text
    assert stale not in text, "an event past 180 s was rendered"
    assert unemitted not in text, "an event the detector did not emit was rendered"
    assert "typing at the desk" not in text, text


def test_happening_is_the_top_five_by_salience():
    now = 10_000.0
    rows_in = [{"json": {"event": "sev_event", "emitted": True, "text": f"event {n}",
                         "ts": now - 10.0 - n, "salience": 0.3 + 0.05 * n,
                         "novelty": 0.5}} for n in range(8)]
    got = blocks.happening(rows_in, now=now)
    assert [e["text"] for e in got] == ["event 7", "event 6", "event 5",
                                        "event 4", "event 3"]


def test_the_strong_band_is_twice_the_detectors_own_emit_threshold():
    """The floor is TAKEN FROM THE DETECTOR, mirrored because the brain never
    imports perception, and held equal here where both can be imported."""
    from perception import sev

    assert blocks.SEV_EMIT_THRESHOLD == sev.EMIT_THRESHOLD
    assert blocks.SEV_STRONG == pytest.approx(2.0 * sev.EMIT_THRESHOLD) == pytest.approx(0.6)
    assert il.SCENE_NOVELTY_FLOOR == blocks.SEV_STRONG


# ------------------------------------------------- (2) the trigger returns


def test_the_scene_trigger_fires_on_a_strong_event_and_not_on_a_faint_one(store):
    """WHAT REDS THIS (pre-380): nothing armed `scene_change` (decision 75)."""
    now = seeded_now(store)
    faint(store, now - 3.0)
    cursor, trigger = armed(store, now)
    assert trigger is None, "a faint event armed the scene trigger"
    assert cursor["seen"][il.SCENE_VERDICT_KEY] == il.SCENE_FAINT

    ledger_id = strong(store, now + 10.0)
    cursor, trigger = armed(store, now + 12.0, cursor)
    assert trigger is not None and trigger.kind == il.TRIGGER_SCENE
    assert STRONG_TEXT in trigger.observation
    assert trigger.cursor["ledger_id"] == ledger_id
    assert il.TRIGGER_SCENE in il.TRIGGERS
    #: the arming row, the trigger's lifecycle row
    armings = [r["json"] for r in store.query("ledger", where={"source": il.LEDGER_SOURCE},
                                              order="id")
               if r["json"].get("event") == il.ARMED_EVENT]
    assert armings == [], "arm() is pure; the row is the faculty's run()"


def test_the_scene_trigger_does_not_fire_twice_inside_45_s(store):
    now = seeded_now(store)
    strong(store, now - 2.0)
    cursor, trigger = armed(store, now)
    assert trigger is not None and trigger.kind == il.TRIGGER_SCENE
    cursor = spent(cursor)
    strong(store, now + 20.0, text="throws the mug into the air and catches it")
    cursor, trigger = armed(store, now + 21.0, cursor)
    assert trigger is None, "the trigger fired twice inside 45 s"
    #: BRIEF 484 (8): held by the arming's pressure (was `refractory`).
    assert cursor["seen"][il.SCENE_VERDICT_KEY] == il.SCENE_HELD
    strong(store, now + il.SCENE_ARM_HL_S + 5.0, text="spins the chair around twice")
    cursor, trigger = armed(store, now + il.SCENE_ARM_HL_S + 6.0, cursor)
    assert trigger is not None and trigger.kind == il.TRIGGER_SCENE


def test_a_burst_of_scene_passes_is_held_by_their_pressure(store):
    """BRIEF 484 (8): no cap of eight a day; the passes run weigh on the next."""
    base = local_noon(seeded_now(store))
    cursor: dict[str, Any] = {}
    fired = 0
    for n in range(11):
        at = base + n * (4 * il.SCENE_ARM_HL_S)
        strong(store, at, text=f"does a striking thing number {n} with the lamp")
        cursor, trigger = armed(store, at + 1.0, cursor)
        if trigger is not None and trigger.kind == il.TRIGGER_SCENE:
            fired += 1
            cursor = spent(cursor)
            cursor = {**cursor, "seen": il.scene_spent(cursor["seen"], now=at + 2.0)}
    assert 2 <= fired < 11, fired
    assert cursor["seen"][il.SCENE_VERDICT_KEY] == il.SCENE_HELD


def test_a_stale_pre_75_scene_key_still_does_not_fire(store):
    """A cursor from before decision 75 carries `armed[scene_change]` as an
    OBJECT ID. The returned trigger is armed only by an SEV arming, so the old
    integer is still refused -- by the chooser and by the mull's value term."""
    now = seeded_now(store)
    stale = {"seen": {"object_id": 41}, "armed": {il.TRIGGER_SCENE: 41}}
    assert il.choose_trigger(il.take_readings(store, now), stale, now=now) is None
    assert il.live_armed(stale["armed"], now=now) == []


# --------------------------------------------- (3) the reaction, end to end


class ScriptedPass:
    """The pass's own `stream_turn` (not the subject)."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.requests: list[Any] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        yield TextDelta(text=self.text)

    async def aclose(self) -> None:
        pass


def bench(store, now_box: list[float], output: str):
    gateway = ScriptedPass(output)
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                       clock=ManualClock(1000.0), merge_window_s=0.0)
    loop = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: now_box[0])
    faculty = il.InnerLife(loop)
    loop.inner_life = faculty
    return loop, faculty, gateway


REACTION = "that was a big lift, is the mug alright"
PASS_OUTPUT = (f"FEEL amused 0.6 he lifted the mug\nREACT {REACTION}\n"
               "REACT and a second one that must not land\n"
               "THOUGHT He is in a playful mood.")


@pytest.mark.asyncio
async def test_a_seeded_appraisal_yields_one_reaction_item_and_the_act_cause_is_event(
        store, monkeypatch):
    """WHAT REDS THIS (pre-380): no trigger armed on SEV, no REACT line, no
    `reaction` origin, and a cause of kind `agenda` on every agenda act."""
    now = seeded_now(store)
    box = [now]
    loop, faculty, gateway = bench(store, box, PASS_OUTPUT)
    ledger_id = strong(store, now - 3.0)

    #: BRIEF 384: the tick that arms it also takes the pass
    ran = await faculty.run()
    arming = [r["json"] for r in store.query("ledger", where={"source": il.LEDGER_SOURCE},
                                             order="id")
              if r["json"].get("event") == il.ARMED_EVENT]
    assert [a["trigger"] for a in arming] == [il.TRIGGER_SCENE]
    assert arming[0]["ledger_id"] == ledger_id

    got = ran["scene_pass"]
    assert got["trigger"] == il.TRIGGER_SCENE, got
    #: the pass was shown the event, and the room block's HAPPENING rides the
    #: same assembler every turn uses.
    frame = json.dumps(gateway.requests[-1].messages, default=str)
    assert STRONG_TEXT in frame and "REACT" in frame
    assert got["effects"]["REACT"] == 1
    assert got["effects"]["drops"]["react_extra"] == 1

    items = [r for r in agenda.load(store)["items"] if r["origin"] == agenda.REACTION_ORIGIN]
    assert len(items) == 1, agenda.load(store)["items"]
    item = items[0]
    assert item["event_id"] == str(ledger_id)
    assert item["event_text"] == STRONG_TEXT
    assert item["best_moment"] == agenda.MOMENT_ANY
    assert item["shelf_life_s"] == agenda.REACTION_SHELF_S == 120.0
    assert (agenda.VALUE_BY_ORIGIN["goal"] < agenda.VALUE_BY_ORIGIN[agenda.REACTION_ORIGIN]
            < agenda.VALUE_BY_ORIGIN["intention"])
    #: BRIEF 382: this event clears the strong band on BOTH scores, so its
    #: reaction is IMMEDIATE -- an obligation, priced as one; a reaction that
    #: is not stays at its origin's 9.0 (test_382's unsalient arm).
    assert item["immediate"] == agenda.IMMEDIATE_STRONG
    assert item["value"] == agenda.OBLIGATION_VALUE
    #: written through mind_say's own writer, its row and its trigger
    said = [r["json"] for r in store.query("ledger", where={"source": say_task.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == "mind.say"]
    assert [(s["trigger"], s["outcome"]) for s in said] == [
        (say_task.TRIGGER_REACTION, say_task.ITEM)]
    #: and the armed event is spent
    assert il.TRIGGER_SCENE not in (read_state(store, il.STATE) or {}).get("armed", {})

    #: THE ACT: through the real producer, the real gate and the real perform.
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    r = rig(store, at=now + 5.0)
    cands = [c for c in r.task._agenda_candidates({"people": []}, now + 5.0)
             if (c.meta or {}).get("origin") == agenda.REACTION_ORIGIN]
    assert len(cands) == 1
    #: asked at rung 2 as 374's arms ask an agenda candidate: the subject here
    #: is the cause on the row, not the words of a remark.
    d = r.decide(dataclasses.replace(cands[0], lowest_rung=rows.RUNG_COMPOSED))
    assert d is not None and d["wantless"] is False, r.task.dropped
    #: `perform` awaited here: this arm already runs in the event loop.
    out = await perform_mod.perform(d, store=store, answerer=r.answerer,
                                    session_id=SESSION, now=r.wall[0])
    assert out["performed"] is True, out
    cause = out["act"]["cause"]
    assert cause["kind"] == bid_mod.CAUSE_EVENT == "event"
    assert cause["why"] == STRONG_TEXT
    assert cause["source"] == str(ledger_id)


def test_a_reaction_item_is_never_raised_after_120_s_and_is_kept(store):
    now = seeded_now(store)
    event = {"ledger_id": 7, "id": "sev_x", "text": STRONG_TEXT}
    row = say_task.offer_reaction(store, REACTION, event=event, now=now)
    assert row["outcome"] == say_task.ITEM, row
    state = agenda.load(store)
    assert [r["origin"] for r in agenda.due(state, now=now + 60.0, moment=agenda.MOMENT_ANY)] \
        == [agenda.REACTION_ORIGIN]
    late = now + agenda.REACTION_SHELF_S + 1.0
    assert agenda.due(state, now=late, moment=agenda.MOMENT_ANY) == []
    assert agenda.due(state, now=late, moment=agenda.MOMENT_ATTENTIVE) == []
    reaction = next(r for r in state["items"] if r["origin"] == agenda.REACTION_ORIGIN)
    assert agenda.to_candidate(reaction, now=late) is None
    #: KEPT: the sweep leaves it on the list, never raised.
    dropped = agenda.sweep(state, now=late)
    assert reaction["id"] not in dropped
    assert any(r["id"] == reaction["id"] for r in state["items"])
    #: BRIEF 589: no count lets it go (was: "the first thing the cap lets go");
    #: twenty-four wants after it push out nothing, and it leaves by its own
    #: rule, the sweep at `REACTION_KEPT_S`.
    for n in range(24):
        agenda.add(state, agenda.Item(subject=f"intention number {n}", origin="intention"),
                   now=late + n)
    assert any(r["id"] == reaction["id"] for r in state["items"])
    assert sum(1 for r in state["items"] if r["origin"] == "intention") == 24
    assert reaction["id"] in agenda.sweep(state, now=now + agenda.REACTION_KEPT_S + 1.0)


def test_a_reaction_is_exempt_from_the_cooling_and_the_family_hold(store, monkeypatch):
    """It carries something to say about what he just did: 368's family hold
    and 310's cooling never scale it."""
    from mind import cooling

    now = seeded_now(store)
    say_task.offer_reaction(store, REACTION, event={"ledger_id": 9, "text": STRONG_TEXT},
                            now=now)
    state = agenda.load(store)
    other = agenda.Item(subject="whether the kettle ever got descaled", origin="deliberation")
    agenda.add(state, other, now=now)
    monkeypatch.setattr(cooling, "factor", lambda *a, **k: 0.25)
    reaction = next(r for r in state["items"] if r["origin"] == agenda.REACTION_ORIGIN)
    plain = next(r for r in state["items"] if r["origin"] == "deliberation")
    assert agenda.cooling_factor(state, plain, now=now) == 0.25
    assert agenda.cooling_factor(state, reaction, now=now) == 1.0
    held = dict(reaction, family="curiosity.mug")
    state[agenda.FAMILIES_KEY] = {"curiosity.mug": {"state": agenda.FAMILY_COOLING,
                                                    "until": now + 3600.0}}
    assert agenda.family_blocked(state, held, now=now) == ""


def test_a_wantless_bid_is_held_while_a_reaction_item_is_due(store, monkeypatch):
    """WHAT REDS THIS (pre-380): nothing held a wordless glance back while the
    robot had something to say about what he just did."""
    from brain.social import empty_bid

    now = seeded_now(store)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    r = rig(store, at=now)
    say_task.offer_reaction(store, REACTION, event={"ledger_id": 11, "text": STRONG_TEXT},
                            now=now)
    #: BRIEF 726b: a reaction rests on the camera alone; it reaches words by a
    #: door. Here its one Tier B answer names a held line of his it shares a
    #: subject word with ("overhead").
    (row,) = [r for r in agenda.load(store, now=now)["items"] if agenda.is_reaction(r)]
    worth.note_joins(store, worth.joins_key(row), 2, "his overhead stretches", now=now,
                     held="He said he lifts things overhead to stretch at the desk",
                     question=STRONG_TEXT)
    wantless = _felt("music_absent", text="quiet, where there's usually music")
    got = r.task._agenda_candidates({"people": []}, now)
    assert [(c.meta or {}).get("origin") for c in got] == [agenda.REACTION_ORIGIN]
    held = r.gate.decide(wantless, episode="held", present=[WHO])
    assert held["act"] is False and held["why"] == "cost", held
    assert held["empty_bid_hold"] == empty_bid.RUN_HOLD_COST
    assert held["reaction_due"] is True
    #: The reaction itself is not held: it carries something to say.
    item = r.gate.decide(dataclasses.replace(got[0], lowest_rung=rows.RUNG_COMPOSED),
                         episode="item", present=[WHO])
    assert item["wantless"] is False and item["empty_bid_hold"] == 0.0
    #: Past its shelf there is nothing due, and the same want-less bid goes.
    r.advance(agenda.REACTION_SHELF_S + 1.0)
    assert r.task._agenda_candidates({"people": []}, r.wall[0]) == []
    free = r.gate.decide(wantless, episode="free", present=[WHO])
    assert free["reaction_due"] is False and free["empty_bid_hold"] == 0.0
    assert free["act"] is True, free


# ------------------------------------------------------------- (4) the bind


@pytest.mark.asyncio
async def test_the_bind_note_lands_on_the_matching_intention(store):
    now = seeded_now(store)
    day = now
    match = intentions.new_intention("bring the blue mug back to the kitchen",
                                     date="d", now=day)
    other = intentions.new_intention("ask about the dentist appointment",
                                     date="d", now=day)
    intentions.add(store, match)
    intentions.add(store, other)
    box = [now]
    _loop, faculty, _gw = bench(store, box, "THOUGHT nothing")
    ledger_id = strong(store, now - 2.0, name="Ryan")

    await faculty.run()

    rows_now = {r["id"]: r for r in intentions.load(store)["intentions"]}
    notes = rows_now[match["id"]].get(il.BIND_FIELD) or []
    assert [(n["ledger_id"], n["text"]) for n in notes] == [(ledger_id, STRONG_TEXT)]
    assert not rows_now[other["id"]].get(il.BIND_FIELD), "a non-matching intention was bound"
    #: NOTHING MORE: no agenda item, no status change. (BRIEF 592: the event
    #: is also a notice, its own `notice` item; the bind adds none.)
    assert rows_now[match["id"]]["status"] == "open"
    assert [r for r in agenda.load(store)["items"] if r.get("origin") != "notice"] == []
    #: one ledger row says so, and the same event is never bound twice.
    await faculty.run()
    notes = intentions.load(store)["intentions"]
    again = next(r for r in notes if r["id"] == match["id"]).get(il.BIND_FIELD)
    assert len(again) == 1
    bound = [r["json"] for r in store.query("ledger", where={"source": il.LEDGER_SOURCE},
                                            order="id")
             if r["json"].get("event") == il.BOUND_EVENT]
    assert [(b["kind"], b["key"]) for b in bound] == [("intention", match["id"])]


@pytest.mark.asyncio
async def test_the_scene_health_is_read_off_the_running_faculty(store):
    now = seeded_now(store)
    loop, faculty, _gw = bench(store, [now], "THOUGHT nothing")
    strong(store, now - 2.0)
    await faculty.run()
    health = loop.health()["inner_life"]
    #: BRIEF 384: the tick took the pass
    assert health["triggers"][il.TRIGGER_SCENE] == 1
    scene = health["scene"]
    assert scene["novelty_floor"] == il.SCENE_NOVELTY_FLOOR
    assert scene["arm_half_life_s"] == il.SCENE_ARM_HL_S
    assert scene["pressure"] > 0.0
    assert scene["armed_today"] == 1
    assert scene["verdicts"][il.SCENE_ARMED] == 1
    assert set(scene) == set(il.SCENE_HEALTH_FIELDS)
    _ = write_state  # the state writer is the faculty's own; nothing hand-written here
