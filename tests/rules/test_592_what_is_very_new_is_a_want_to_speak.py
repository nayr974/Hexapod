"""BRIEF 592: what is very new to its eyes is a want to speak.

Ryan, decision 211: "This was kind of the intention of a novelty measure in
the original RRRobot design for the VLM. Something very novel could break the
pressure to speak up about it."

ONE NOTICE FOLLOWED (gx10-1, 11-17 to 11-22): 2,969 emitted `sev_event` rows;
366 armed the scene trigger; 139 scene passes ran; NONE wrote a REACT line, so
nothing the robot saw ever reached the decider. The only novelty in the tree
was SEV's own ring (40 events, halving every 30 minutes, empty at a restart).

THE MEASURE, BY MEANING (planning's ruling (b) on the word-count build): the
notice's vectors (recall's embedder) against EVERY stored scene line and every
spoken line of the robot's (`scene_vectors`); novelty falls with the mean
cosine of its nearest five against the cosine of two unrelated scenes, its
DOING line (the standing view, the object named) weighing twice its EVENT
line; the want is novelty x the agenda's top (12), an item from its floor (4),
clearing the remark rung's 8 only near the top. The gate is unchanged.

The embedder here is a stand-in with DESIGNED geometry (`_SPACE`): every text
is a mix of a few named directions, so each cosine is known. Every instant is
derived from a row this file seeds.
"""

from __future__ import annotations

import math
from typing import Any

import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop import notice
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from brain.store import store as store_mod
from mind.common import iso

from mind import agenda
from tests.rules import pages_harness as H
from tests.rules.test_380_a_scene_event_reaches_the_mind import bench, seeded_now

WHO = "id:Ryan"
DAY = 86400.0
DIM = 384
#: The directions: the everyday room, the fern, the mug; 10+ is each text's own.
ROOM, FERN, MUG = 0, 1, 2

#: What the room usually holds (EVENT, DOING), and how each is made.
USUAL = [
    ("The man lifts a green can from the desk.", "drinking from a green can"),
    ("Lowers the beverage can after taking a sip.", "drinking from a can at the desk"),
    ("The man types on the keyboard and moves the mouse.", "typing on a laptop"),
    ("The man leans back in the chair and stretches.", "sitting at the desk"),
    ("Turns his head toward the window.", "sitting at the desk"),
]
NOVEL = ("A woman walks in carrying a large potted fern.",
         "a woman carrying a large potted fern")
#: The fern stays in view on its first day: the describe sees it again.
FERN_AGAIN = [("She sets the potted fern down by the window.", "placing a potted fern"),
              ("Waters the fern by the window.", "watering a potted fern")]
NEXT_DAY = ("A woman carries a large potted fern into the room.",
            "a woman carrying a potted fern")
SAID = "Someone just brought a large potted fern into the room."
FAMILIAR = ("Picks up the white mug and drinks from it.", "drinking from a white mug")

_SPACE: dict[str, dict[int, float]] = {}


def _mix(text: str, own: float, **parts: float) -> None:
    axes = {ROOM: parts.get("room", 0.0), FERN: parts.get("fern", 0.0),
            MUG: parts.get("mug", 0.0), 10 + len(_SPACE): own}
    _SPACE[text] = axes


for _e, _d in USUAL:
    _mix(_e, 0.35, room=1.0)
    _mix(_d, 0.35, room=1.0)
_mix(FAMILIAR[0], 0.0, room=0.5, mug=1.0)
_mix(FAMILIAR[1], 0.0, room=0.5, mug=1.0)
_mix(NOVEL[0], 0.0, room=0.6, fern=0.8)
_mix(NOVEL[1], 0.0, room=0.6, fern=0.8)
for _e, _d in FERN_AGAIN:
    _mix(_e, 0.3, room=0.6, fern=0.8)
    _mix(_d, 0.3, room=0.6, fern=0.8)
_mix(NEXT_DAY[0], 0.25, room=0.55, fern=0.8)
_mix(NEXT_DAY[1], 0.25, room=0.55, fern=0.8)
_mix(SAID, 0.28, room=0.6, fern=0.75)


def vector(text: str) -> list[float]:
    axes = _SPACE.get(text) or {ROOM: 1.0, 9: 1.0}
    out = [0.0] * DIM
    for axis, weight in axes.items():
        out[axis] = weight
    norm = math.sqrt(sum(x * x for x in out))
    return [x / norm for x in out]


class Gateway:
    """`Gateway.embed`'s shape, over the designed space."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def embed(self, texts, *, query=False, deadline_s=None, priority=1, tags=None):
        self.calls.append({"texts": list(texts), "tags": dict(tags or {})})
        return [vector(t) for t in texts]


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-592.db") as handle:
        yield handle


def scene(store, event: str, doing: str, at: float) -> int:
    """One EMITTED `sev_event` row through the REAL writer (test_380's), with
    its DOING line; under the scene trigger's floor, so the tick takes no pass."""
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
    clip = Clip(frames=[(at - 4.0, b"a"), (at - 3.0, b"b")], onset=at - 4.0,
                end=at - 0.5, width=1280, height=720, mp4=b"x" * 64, mux_ms=12.0)
    scored = salience(novelty=0.3, motion=20.0, vl_score=0.7, ring_held=10)
    row = stage._event_row(
        event_id=f"sev_{int(at * 1000) % 10**9:09d}", at=iso(at), ts=iso(at),
        text=event, doing=doing, trigger="motion", scored=scored,
        novelty=NoveltyResult(novelty=0.3, similarity=0.7, prior="sits down"),
        confirm=Confirmation(confirmed=True, via="persistence"),
        keyframe=None, clip=clip,
        score=MotionScore(motion=20.0, pairs=8, shift_px=2.0),
        reply=Reply(doing=doing, event=event, vl_score=0.7, form="lines", raw_chars=64),
        usage={"prompt_tokens": 3615, "completion_tokens": 21},
        call_ms=3540.0, started=at - 3.5, fire_at=at - 4.0)
    return int(store.append("ledger", {"source": "perception", "json": row},
                            writer="perception.sev"))


async def _stored(store, pairs, at: float, *, times: int = 1) -> None:
    """Scenes the robot has seen, remembered by the nightly leg."""
    n = 0
    for _ in range(times):
        for event, doing in pairs:
            scene(store, event, doing, at - 3000.0 + 30.0 * n)
            n += 1
    got = await notice.backfill(store, Gateway(), session_id=H.SESSION)
    assert got["error"] is None, got


async def _notice_at(store, pair, wall: float) -> int:
    """The scene `pair` is seen 2 s before `wall`, and the inner life's own
    tick judges it, embedding through the mind's gateway."""
    ledger_id = scene(store, pair[0], pair[1], wall - 2.0)
    loop, faculty, _gw = bench(store, [wall], "THOUGHT nothing")
    loop.gateway = Gateway()
    await faculty.run()
    return ledger_id


def _task(store, wall: float):
    """The task as the app builds it (`test_585`'s), awake."""
    from tests.rules.test_social_initiate import _Answerer

    moment = moment_mod.Moment(store, rest=None, clock=lambda: 1000.0, wall=lambda: wall)
    gate = moment_mod.Gate(store, moment, clock=lambda: 1000.0, wall=lambda: wall,
                           rng=None)
    return moment_mod.MomentTask(store, moment, answerer=_Answerer(), gate=gate,
                                 clock=lambda: 1000.0)


def _notices(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": il.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == notice.EVENT]


def _items(store, wall: float) -> list[dict[str, Any]]:
    return [r for r in agenda.load(store, now=wall)["items"]
            if r.get("origin") == notice.ORIGIN]


def _noticed_openings(store) -> list[tuple[int, dict[str, Any]]]:
    return [(int(r["id"]), r["json"]) for r in store.query(
        "ledger", where={"source": rows.SOURCE}, order="id")
        if r["json"].get("event") == rows.OPENING
        and r["json"].get("kind") == rows.OPENING_NOTICED]


def _occasion(store, wall: float, openings) -> list[dict[str, Any]]:
    return _task(store, wall)._initiate(
        scene={"people": [{"who": WHO, "attentive": False}]}, present=[WHO],
        speaking=False, answered=set(), openings=list(openings))


def _spoken_notice(decisions) -> list[dict[str, Any]]:
    return [d for d in decisions if d.get("act") and d.get("source") == "agenda"
            and d.get("origin") == notice.ORIGIN and d["rung"] in rows.WINDOW_SPOKEN_RUNGS]


def _quiet_settled(at: float) -> tuple[int, dict[str, Any]]:
    return (999_001, {"event": rows.OPENING, "kind": rows.OPENING_QUIET_SETTLED,
                      "who": WHO, "ts": iso(at)})


#: Inside his turn's quiet (`HIS_TURN_FADE_S` 120 s), near its end: the most a
#: want of the design's 4-12 can clear by the gate's own arithmetic.
SINCE_HIS_TURN_S = 110.0


@pytest.mark.asyncio
async def test_a_novel_scene_clears_the_decider_while_he_is_silent_after_his_turn(
        store, monkeypatch):
    """A scene unlike anything stored, seen while his turn's quiet still
    weighs: its notice wants the agenda's top (12), a `noticed` opening asks
    the gate at once, and the decider SPEAKS it over his quiet. RED on pre-592
    code: a notice wrote nothing the decider could speak. MUTATION: drop the
    notice from the inner life's tick."""
    base = seeded_now(store)
    await _stored(store, USUAL, base)
    H.his_turn(store, "Hang on, someone's at the door.")
    wall = base + SINCE_HIS_TURN_S
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(wall))
    ledger_id = await _notice_at(store, NOVEL, wall)

    (row,) = _notices(store)
    assert row["ledger_id"] == ledger_id and row["outcome"] == notice.OUTCOME_ITEM, row
    assert row["novelty"] == 1.0 and row["want"] == agenda.VALUE_BY_ORIGIN[notice.ORIGIN]
    (item,) = _items(store, wall)
    assert item["value"] == 12.0 and item["event_text"] == NOVEL[0]
    assert item.get("must_by") is None, "a notice is a want, never a promise"
    (opening,) = _noticed_openings(store)

    spoken = _spoken_notice(_occasion(store, wall, [opening]))
    assert spoken, "the novel notice was not spoken"
    assert spoken[0]["damper_why"] == "his_turn" and spoken[0]["dampers"] > 0.0, spoken[0]


@pytest.mark.asyncio
async def test_the_same_scene_the_next_day_yields_a_want_too_small(store, monkeypatch):
    """The fern came in yesterday, was seen again, and the robot remarked on
    it. Today the describe says it in other words: its neighbours are its own
    earlier wordings and the robot's line, its want is smaller (since 696 still
    over a remark's 5.0, so it asks the gate) and at the room's own opening the
    decider does not speak it. RED
    on pre-592 code: no notice existed either day. MUTATION: measure against
    nothing stored."""
    base = seeded_now(store)
    await _stored(store, USUAL, base)
    first = base + SINCE_HIS_TURN_S
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(first))
    await _notice_at(store, NOVEL, first)
    for n, pair in enumerate(FERN_AGAIN):
        scene(store, pair[0], pair[1], first + 60.0 * (n + 1))
    store.append("turns", {"session_id": H.SESSION, "role": "assistant", "text": SAID},
                 writer="test")
    await notice.backfill(store, Gateway(), session_id=H.SESSION)

    later = first + DAY
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(later - SINCE_HIS_TURN_S))
    H.his_turn(store, "Back at the desk.")
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(later))
    await _notice_at(store, NEXT_DAY, later)

    today = _notices(store)[-1]
    assert today["text"] == NEXT_DAY[0], today
    #: 696: a remark costs 5.0, so the next day's smaller want (about half the
    #: agenda's top) is over it and its notice asks the gate now too; it was
    #: under 8.0. The decider still does not speak it at the room's opening.
    assert 0.0 < today["want"] < agenda.VALUE_BY_ORIGIN[notice.ORIGIN], today
    assert today["want"] > moment_mod.RUNG_COST[agenda.RUNG_RAISE], today
    assert len(_noticed_openings(store)) == 2, "the next day's notice did not ask"
    assert not _spoken_notice(_occasion(store, later, [_quiet_settled(later)]))
    for item in _items(store, later):
        priced = _task(store, later)._gate.price(agenda.to_candidate(item, now=later),
                                                 episode="e-592-next", present=[WHO])
        assert not priced["act"], priced


@pytest.mark.asyncio
async def test_a_familiar_scene_yields_none(store, monkeypatch):
    """The mug, seen five times (`NEIGHBOURS`) in these words: its want is
    under the agenda's floor, so no
    item and no opening, and the notice's row says why. RED on pre-592 code:
    no notice row."""
    base = seeded_now(store)
    await _stored(store, [*USUAL, FAMILIAR], base, times=notice.NEIGHBOURS)
    wall = base + 200.0
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(wall))
    await _notice_at(store, FAMILIAR, wall)

    (row,) = _notices(store)
    assert row["outcome"] == notice.OUTCOME_FAMILIAR, row
    assert row["want"] < agenda.DEFAULT_VALUE and row["nearest"] == FAMILIAR[0], row
    assert _items(store, wall) == [] and _noticed_openings(store) == []


@pytest.mark.asyncio
async def test_a_notice_while_muted_is_not_spoken(store, monkeypatch):
    """The microphone muted, and the novel fern comes in: the notice is
    measured and remembered, writes no item and asks nothing, and the room's
    own opening speaks nothing of it. The mute itself is untouched. RED on
    pre-592 code: no notice row."""
    base = seeded_now(store)
    await _stored(store, USUAL, base)
    from brain.body.mute import MUTE_STATE_KEY, MUTE_STATE_TABLE

    store.set(MUTE_STATE_TABLE, MUTE_STATE_KEY, {"json": True}, writer="test")
    wall = base + 200.0
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(wall))
    await _notice_at(store, NOVEL, wall)

    (row,) = _notices(store)
    assert row["outcome"] == notice.OUTCOME_MUTED and row["novelty"] == 1.0, row
    assert _items(store, wall) == [] and _noticed_openings(store) == []
    assert not _spoken_notice(_occasion(store, wall, [_quiet_settled(wall)]))


def test_the_rule_by_meaning():
    """Nothing stored is new; five exact repeats are nothing; neighbours no
    nearer than strangers are new; what is seen weighs twice what is done;
    the want is the agenda's 4-12 scale."""
    assert notice.novelty_from([]) == 1.0
    assert notice.novelty_from([1.0] * 5) == 0.0
    assert notice.novelty_from([notice.UNRELATED_COSINE] * 5) == 1.0
    #: only the nearest five count
    assert notice.novelty_from([1.0] * 5 + [0.0] * 20) == 0.0
    assert notice.blend(0.0, 1.0) == pytest.approx(2.0 / 3.0, abs=1e-4)
    assert notice.blend(0.4, None) == 0.4
    assert notice.want_of(1.0) == agenda.VALUE_BY_ORIGIN[notice.ORIGIN] == 12.0
    #: 696: a remark costs 5.0, so half-new (6.0) now clears it; 0.4 does not.
    assert notice.want_of(1.0) > notice.want_of(0.5) > \
        moment_mod.RUNG_COST[agenda.RUNG_RAISE] > notice.want_of(0.4) > agenda.DEFAULT_VALUE


@pytest.mark.asyncio
async def test_the_nightly_leg_keeps_every_scene_and_spoken_line(store):
    """`notice.backfill` (566's pattern): a vector for each stored scene's
    EVENT and DOING lines and for each spoken line, once. RED before: no
    `scene_vectors` table."""
    base = seeded_now(store)
    for n, (event, doing) in enumerate(USUAL[:2]):
        scene(store, event, doing, base - 100.0 + n)
    store.append("turns", {"session_id": H.SESSION, "role": "assistant", "text": SAID},
                 writer="test")
    gateway = Gateway()
    first = await notice.backfill(store, gateway, session_id=H.SESSION)
    assert (first["missing"], first["embedded"], first["error"]) == (5, 5, None), first
    assert gateway.calls[0]["tags"] == {"consumer": notice.CONSUMER_BACKFILL}
    again = await notice.backfill(store, gateway, session_id=H.SESSION)
    assert again["missing"] == 0
    kinds = sorted(str(r["kind"]) for r in store.read_sql(
        f"SELECT kind FROM {notice.VECTORS}"))
    assert kinds == ["doing", "doing", "event", "event", "said"]


@pytest.mark.asyncio
async def test_the_nightly_leg_yields_at_the_windows_end_and_resumes(store, monkeypatch):
    """The leg yields as the card leg does (`page_cards.window_clock` against
    the window's end): with the wall passed it starts no batch, and the next
    run embeds what is left. RED before: the leg had no wall. MUTATION: drop
    the wall check."""
    from mind import page_cards

    base = seeded_now(store)
    for n, (event, doing) in enumerate(USUAL[:2]):
        scene(store, event, doing, base - 100.0 + n)
    gateway = Gateway()
    monkeypatch.setattr(page_cards, "window_clock", lambda: base + 10.0)
    closed = await notice.backfill(store, gateway, session_id=H.SESSION,
                                   window_end=base + 5.0)
    assert (closed["missing"], closed["embedded"], closed["yielded"]) == (4, 0, True), closed
    assert gateway.calls == []
    reopened = await notice.backfill(store, gateway, session_id=H.SESSION,
                                     window_end=base + 60.0)
    assert (reopened["missing"], reopened["embedded"], reopened["yielded"]) == (4, 4, False)
