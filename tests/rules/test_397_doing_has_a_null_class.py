"""BRIEF 397: the scene's DOING has a null class, and camera narration is not
an activity.

396's findings: SEV's DOING line was free text with no null class, so the VLM
wrote "No activity observed.", "NONE" or "No specific activity is visible in
the room." in its own words and the mind had to guess; and row 5047662
("Camera pans slowly across a room with a record collection and guitar.") was
minted a NOVEL activity, the model narrating the robot's own pan as something
a person did (2026-11-07 06:54:57Z, the explore gaze sweeping yaw -10.6 deg to
+9.6 deg in 5.4 s with nobody present).

Built: (1) the describe prompt offers DOING the literal `NONE`, and the parser
(`sev.classify_doing`) maps it and an EMPTY field to the null class at the
boundary; (2) a DOING whose subject is the camera, the view, the frame or the
robot is refused there as `not_activity` and counted, published as an empty
doing with its class, and the mind refuses it by class (and by text, the
second line), counting `today.not_activity`; (3) 396's retraction sweep, at
`RETRACT_VERSION` 2, supersedes a 5047662-shaped row and stamps its
curiosity; (4) the counts are on `/health.mind.activity.today` and on SEV's
stage counters.

Every `room_now.doing` here is produced by the REAL describe path
(`SevStage._do` through test_perception_part_d_sev's harness) and read back
through the REAL `SevStage.fold`; every instant is derived from a seeded row.
"""

from __future__ import annotations

from typing import Any

import perception.sev as sev
import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from mind.common import append_ledger, iso, local_date, read_state

from mind import curiosity
from mind import seen_activity as sa
from tests.rules.test_381_what_is_usual import rows, seeded_noon
from tests.rules.test_perception_part_d_sev import _Client, _describe, _stage
from tests.rules.test_perception_part_d_sev import _Store as _RowStore

CAMERA = "Camera pans slowly across a room with a record collection and guitar."
COFFEE = "Ryan pours coffee"


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-397.db") as handle:
        yield handle


def _reply(doing_line: str) -> str:
    return f"{doing_line}\nEVENT: NONE\nSIGNIFICANCE: 0.1"


def _describe_at(tmp_path, doing_line: str, at: float) -> tuple[sev.SevStage, _RowStore]:
    """One describe through the worker's own path, whose reply carries this
    DOING line, at wall time `at`."""
    rows_out = _RowStore()
    stage = _stage(tmp_path, client=_Client(text=_reply(doing_line)), store=rows_out)
    stage._wall = lambda: at  # type: ignore[method-assign]
    _describe(stage)
    stage._drain_rows()
    return stage, rows_out


def _room(tmp_path, doing_line: str, at: float) -> dict[str, Any]:
    """`room_now` as perception publishes it after that describe."""
    stage, _ = _describe_at(tmp_path, doing_line, at)
    return {"doing": stage.fold()}


def _observe(store, tmp_path, doing_line: str, at: float) -> dict[str, Any]:
    return sa.tick(store, at + 1.0, room=_room(tmp_path, doing_line, at))


def _activity_curiosities(store) -> list[tuple[str, dict[str, Any]]]:
    return [(k, r) for k, r in curiosity.open_rows(store)
            if str(r.get("origin")) == sa.MINT_ORIGIN]


# --------------------------------------------------------------- the prompt


def test_the_prompt_offers_doing_the_literal_none():
    """WHAT REDS THIS (pre-397): the DOING clause has no null class."""
    line = next(x for x in sev.PROMPT.split("\n") if x.startswith("DOING:"))
    assert "or NONE if no one is doing anything" in line
    assert "camera moving is not an activity" in line
    #: The EVENT line keeps its own sentinel, untouched.
    assert "or NONE if nothing really changed" in sev.PROMPT


# ------------------------------------------------------- (1) the null class


@pytest.mark.parametrize("line", ["DOING: NONE", "DOING: none.", "DOING: N/A"])
def test_none_parses_to_the_null_class(line):
    reply = sev.parse_reply(_reply(line))
    assert reply.doing_class == sev.DOING_NULL
    assert reply.doing is None


def test_an_empty_doing_parses_to_the_null_class_and_not_to_the_next_line():
    """WHAT REDS THIS (pre-397): `^DOING:\\s*(.+?)$` ran past the empty field
    and took the EVENT line as the activity ("EVENT: NONE")."""
    reply = sev.parse_reply(_reply("DOING:"))
    assert reply.doing is None and reply.doing_class == sev.DOING_NULL
    assert reply.event == "NONE"


@pytest.mark.parametrize("line", ["DOING: NONE", "DOING:"])
def test_none_and_empty_mint_nothing_through_the_describe_path(store, tmp_path, line):
    """Twice inside the TTL, through `_do`, `fold` and the mind's tick. WHAT
    REDS THIS (pre-397): the boundary published "NONE" (and "EVENT: NONE" for
    the empty field) as the activity's text, so only the mind's guess stood
    between it and the ledger."""
    noon = seeded_noon(store)
    for at in (noon, noon + 60.0):
        room = _room(tmp_path, line, at)
        assert room["doing"]["text"] == "" and room["doing"].get("class") == sev.DOING_NULL
        assert sa.tick(store, at + 1.0, room=room)["reason"] == sa.NULL
    assert rows(store, sa.EVENT_NOVEL) == []
    assert _activity_curiosities(store) == []
    day = read_state(store, sa.DAY_STATE)
    assert day["pending"] == {}
    assert day["today"][sa.NULL] == 2 and day["today"]["observed"] == 0


def test_a_null_describe_clears_the_sustained_state_and_is_counted(tmp_path):
    """WHAT REDS THIS (pre-397): a NONE reply left the previous activity as
    `room_now.doing` and was counted nowhere."""
    rows_out = _RowStore()
    client = _Client(text=_reply("DOING: typing on a laptop"))
    stage = _stage(tmp_path, client=client, store=rows_out)
    stage._wall = lambda: 1000.0  # type: ignore[method-assign]
    _describe(stage)
    assert stage.fold()["text"] == "typing on a laptop"
    assert stage.fold()["class"] == sev.DOING_ACTIVITY
    client.text = _reply("DOING: NONE")
    stage._wall = lambda: 1010.0  # type: ignore[method-assign]
    _describe(stage)
    folded = stage.fold()
    assert folded["text"] == "" and folded["class"] == sev.DOING_NULL
    counters = stage.describe()["counters"]
    assert counters["doing_null"] == 1 and counters["doing_not_activity"] == 0
    stage._drain_rows()
    calls = rows_out.rows("sev_call")
    assert [c["doing_class"] for c in calls] == [sev.DOING_ACTIVITY, sev.DOING_NULL]


# ---------------------------------------------- (2) the camera is not an actor


def test_camera_narration_is_refused_at_the_boundary_and_counted(tmp_path):
    """WHAT REDS THIS (pre-397): the line became `room_now.doing.text`."""
    stage, rows_out = _describe_at(tmp_path, f"DOING: {CAMERA}", 2000.0)
    folded = stage.fold()
    assert folded["text"] == "" and folded["class"] == sev.DOING_NOT_ACTIVITY
    assert stage.describe()["counters"]["doing_not_activity"] == 1
    (call,) = rows_out.rows("sev_call")
    assert call["doing_class"] == sev.DOING_NOT_ACTIVITY
    #: The class, never the sentence.
    assert CAMERA not in repr(call)


def test_camera_narration_twice_mints_nothing_and_is_counted(store, tmp_path):
    noon = seeded_noon(store)
    for at in (noon, noon + 60.0):
        assert _observe(store, tmp_path, f"DOING: {CAMERA}", at)["reason"] == sa.NOT_ACTIVITY
    assert rows(store, sa.EVENT_NOVEL) == []
    assert _activity_curiosities(store) == []
    today = read_state(store, sa.DAY_STATE)["today"]
    assert today[sa.NOT_ACTIVITY] == 2 and today["observed"] == 0


def test_the_mind_refuses_camera_narration_by_text_too(store):
    """The second line: a doing published as an activity (a perception that
    predates the class) is still refused by the ledger."""
    noon = seeded_noon(store)
    for at in (noon, noon + 30.0):
        room = {"doing": {"text": CAMERA, "ts": iso(at), "age_s": 1.0, "actor": None,
                          "confirmed": True, "confirm_via": "persistence"}}
        assert sa.tick(store, at + 1.0, room=room)["reason"] == sa.NOT_ACTIVITY
    assert rows(store, sa.EVENT_NOVEL) == []


@pytest.mark.parametrize("text", [
    CAMERA, "The view shifts to the left.", "The frame shows a desk and a chair.",
    "Camera is pointed at a dark room with shelves full of vinyl records.",
    "The camera is stationary, facing a room with a record collection.",
    "Recording a static view of a room with vinyl records.",
    "Panning across a desk with a keyboard.", "The robot looks around the room.",
    "I am turning to the left.", "View of a dark room with shelves.",
])
def test_the_camera_the_view_the_frame_and_the_robot_are_not_actors(text):
    assert sev.classify_doing(text) == sev.DOING_NOT_ACTIVITY
    assert sa.is_not_activity(text)


@pytest.mark.parametrize("text", [
    COFFEE, "Sitting shirtless at a desk, looking at the camera.",
    "A person walks into the frame from the right side.", "adjusting the camera",
    "holding a black camera", "Standing shirtless, tilting head back.",
    "scrolling on a smartphone", "Watching a video on a curved monitor.",
    "Holding a silver thermos in front of the camera.", "Robot vacuum cleaning the floor.",
    "Typing on a laptop.", "talking to the camera",
])
def test_a_person_acting_on_the_camera_is_still_an_activity(text):
    """The OBJECT of a person's action is not the subject. Each is a live
    doing's wording (brief 397's survey of 17,410 distinct doings)."""
    assert sev.classify_doing(text) == sev.DOING_ACTIVITY
    assert not sa.is_not_activity(text) and not sa.is_null(text)


def test_the_two_declarations_are_one():
    """Perception takes no dependency on the mind, so the patterns are written
    twice; this keeps them one declaration."""
    assert sa.NOT_ACTIVITY_PATTERNS == sev.NOT_ACTIVITY_PATTERNS
    for text in (CAMERA, "Robot's camera tilts down", "Camera’s view moves"):
        assert sa.not_activity_words(text) == sev.not_activity_words(text)
    assert sa.DOING_CLASS_NULL == sev.DOING_NULL
    assert sa.DOING_CLASS_NOT_ACTIVITY == sev.DOING_NOT_ACTIVITY


# ------------------------------------------------- a real activity still mints


def test_ryan_pours_coffee_still_mints_after_two_observations(store, tmp_path):
    """A camera describe and a NONE between the two do not break the confirm."""
    noon = seeded_noon(store)
    assert _observe(store, tmp_path, f"DOING: {COFFEE}", noon)["reason"] == "pending"
    assert _observe(store, tmp_path, f"DOING: {CAMERA}", noon + 15.0)["reason"] == sa.NOT_ACTIVITY
    assert _observe(store, tmp_path, "DOING: NONE", noon + 25.0)["reason"] == sa.NULL
    got = _observe(store, tmp_path, f"DOING: {COFFEE}", noon + 40.0)
    assert got["reason"] == sa.NOVEL and got["surfaced"] is True and got["minted"]
    assert len(rows(store, sa.EVENT_NOVEL)) == 1
    today = read_state(store, sa.DAY_STATE)["today"]
    assert (today["observed"], today[sa.NULL], today[sa.NOT_ACTIVITY], today[sa.NOVEL]) == (
        2, 1, 1, 1)


# --------------------------------------------------- (3) the retract row


def _seed_5047662(store, now: float) -> tuple[int, str]:
    """Row 5047662 as the live ledger holds it: counted under a REAL phrase
    another describe pended, its curiosity minted from the camera sentence and
    since archived over the durable budget; and the day row as 396's first
    tick left it (`retracted.v` 1, three null rows superseded)."""
    from mind.rhythm import cell_key

    from mind import residents

    out = curiosity.add(store, sa.mint_question(CAMERA, ""), now=now,
                        about="activity-sitting-room-record-collection",
                        resolve_via="ask him or watch", salience=sa.MINT_SALIENCE,
                        origin=sa.MINT_ORIGIN)
    assert out["action"] == "added"
    key = str(out["key"])
    residents.drop_curiosity(store, key, now + 60.0, "over the durable budget (8)")
    cell = cell_key(now)
    phrase = "sitting room record collection"
    row_id = append_ledger(store, sa.LEDGER_SOURCE, {
        "event": sa.EVENT_NOVEL, "at": round(now, 3), "ts": iso(now), "phrase": phrase,
        "cell": cell, "key": sa.entry_key(phrase, cell), "text": CAMERA, "who": None,
        "count": 2, "votes": 3, "today": 4, "cap": 8, "minted": key,
        "reason": sa.raise_text(sa.EVENT_NOVEL, CAMERA, "")}, writer=sa.WRITER)
    assert isinstance(row_id, int)
    null_id = append_ledger(store, sa.LEDGER_SOURCE, {
        "event": sa.EVENT_NOVEL, "at": round(now, 3), "ts": iso(now), "phrase": "none",
        "cell": cell, "key": sa.entry_key("none", cell), "text": "NONE", "who": None,
        "count": 2, "votes": 3, "today": 5, "cap": 8, "minted": None,
        "reason": sa.raise_text(sa.EVENT_NOVEL, "NONE", "")}, writer=sa.WRITER)
    prior = append_ledger(store, sa.LEDGER_SOURCE, {
        "event": sa.EVENT_RETRACT, "at": round(now, 3), "ts": iso(now), "retracts": null_id,
        "retracted_event": sa.EVENT_NOVEL, "retracted_ts": iso(now), "phrase": "none",
        "key": sa.entry_key("none", cell), "text": "NONE", "minted": None,
        "why": sa.RETRACT_WHY_NULL, "v": 1}, writer=sa.WRITER)
    store.set("state", sa.DAY_STATE, {"json": {
        "v": sa.STATE_VERSION, "last_doing_ts": "", "pending": {}, "aliases": {},
        "today": {"date": local_date(now)},
        "days": {local_date(now): {sa.entry_key(phrase, cell): {
            "phrase": phrase, "cell": cell, "count": 4, "first_seen": now,
            "last_seen": now, "who": {}}}},
        "retracted": {"v": 1, "phrases": ["none"], "rows": {str(null_id): prior},
                      "curiosities": 0, "at": iso(now)}}}, writer=sa.WRITER)
    return row_id, key


def test_the_retract_row_for_a_seeded_5047662(store):
    """WHAT REDS THIS (pre-397): the sweep's day row says v 1 is done, and a
    camera sentence is not null, so nothing is retracted."""
    noon = seeded_noon(store)
    row_id, key = _seed_5047662(store, noon)
    got = sa.tick(store, noon + 300.0, room={})
    assert got["reason"] == "no_doing"
    retracts = rows(store, sa.EVENT_RETRACT)
    #: 396's own retraction is not written again; one new row for 5047662.
    assert len(retracts) == 2
    new = retracts[-1]
    assert new["retracts"] == row_id and new["retracted_event"] == sa.EVENT_NOVEL
    assert new["why"] == sa.RETRACT_WHY_NOT_ACTIVITY and new["v"] == sa.RETRACT_VERSION >= 2
    assert new["text"] == CAMERA and new["minted"] == key
    #: The curiosity, already archived, keeps its own reason and gains the stamp.
    cur = store.get("state", key)["json"]
    assert cur["status"] == "archived" and cur["archived_why"] == "over the durable budget (8)"
    retract_id = [x["id"] for x in store.query("ledger", where={"source": sa.LEDGER_SOURCE})
                  if x["json"].get("event") == sa.EVENT_RETRACT]
    retract_id = max(retract_id)
    assert cur["retracted_by"] == retract_id
    assert cur["retracted_why"] == sa.RETRACT_WHY_NOT_ACTIVITY
    assert sa.is_null_mint(cur)
    #: The REAL phrase it was counted under stays in the usual-activity table.
    day = read_state(store, sa.DAY_STATE)
    assert "sitting room record collection" in sa.known(
        read_state(store, sa.LEDGER_STATE) or {}, day)
    assert day["retracted"]["phrases"] == ["none"]
    #: Nothing arms on it.
    assert il.newest_activity_raise(store) is None
    #: IDEMPOTENT at v 2 (and at 408's v 3, which retires no question here).
    sa.tick(store, noon + 360.0, room={})
    assert len(rows(store, sa.EVENT_RETRACT)) == 2
    assert sa.health(store, noon + 360.0)["retracted"] == {
        "rows": 2, "curiosities": 1, "questions": 0, "phrases": 1,
        "v": sa.RETRACT_VERSION}


# ------------------------------------------------------- (4) /health


@pytest.mark.asyncio
async def test_the_health_counts(store, tmp_path):
    """`/health.mind.activity.today.null` and `.not_activity` through the
    wiring, from describes through the real path."""
    noon = seeded_noon(store)
    box = [noon]
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: box[0])
    for at, line in ((noon, "DOING: NONE"), (noon + 30.0, f"DOING: {CAMERA}"),
                     (noon + 60.0, f"DOING: {CAMERA}")):
        store.set("state", "room_now", {"json": _room(tmp_path, line, at)},
                  writer="perception.room")
        box[0] = at + 1.0
        await loop.tick_rhythm()
    health = loop.health()["activity"]
    assert set(health) == set(sa.HEALTH_FIELDS)
    assert health["today"][sa.NULL] == 1 and health["today"][sa.NOT_ACTIVITY] == 2
    assert health["today"]["observed"] == 0 and health["phrases"] == 0
    assert rows(store, sa.EVENT_NOVEL) == []
