"""Brief 649 slice 5 (the plan's 7.6 and 7.8): the scene, faces, comings and
goings, music, and what its tools were used for.

Five views in `brain.console.world_views`, one per card. What is asserted:

  * every state key and event name a view reads is its WRITER'S constant, and
    each event is spelled in the file that writes it;
  * each view answers a seeded store and an empty one, where nothing is a
    zero that should be a "not written yet";
  * the description's and a scene event's words are on the page's fields and
    in no summary; a withheld description is "none fresh enough";
  * the per-person strip is built from each leave's own `present_s` and the
    room's roster, a name gathering the keys a person was seen under, and
    nobody is drawn as in view from a room row too old to call now;
  * music's day is the scrobbler's own (`mind.music.played`), through rows
    the REAL `music.scrobble` wrote;
  * the count per tool and day is one bounded aggregate that reads no
    argument and no result, and a window past its cap is a floor that says so;
  * every bad parameter is a 400, the row caps hold, the routes shed, and
    nothing is written.

The arms that take `client` go through the route.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest
from brain.console import ledger_views, social_views, world_views

from . import test_console_api as _console_api
from .test_console_api import auth
from .test_console_rest import HOUR, StoreClock, _led, _stamp
from .test_console_social import BAD

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT = REPO_ROOT / "docs" / "contracts" / "console-api.md"

ROUTES = ("/api/perception/scene", "/api/perception/identities", "/api/perception/comings",
          "/api/mind/music", "/api/tools/usage")

#: Words that are his or the room's, as the fixtures write them. A SUMMARY, a
#: count or a sentence about an id never carries one of these.
GIST = "A man in a grey jumper is typing at a desk by the window."
DOING = "typing at the desk"
EVENT = "He stood up and stretched, then sat down again."
SECRET = "the query he typed into the search box"

#: Every event a view reads, with its source, the file that writes it and the
#: text that spells it there. TRANSCRIBED, and checked against the writers
#: below, so a card over an event nothing writes fails here.
VIEW_EVENTS = (
    ("perception", "sev_event", "perception/src/perception/row_keys.py",
     'SEV_EVENT = "sev_event"'),
    ("perception", "sev_call", "perception/src/perception/row_keys.py", 'SEV_CALL = "sev_call"'),
    ("perception", "gist_call", "perception/src/perception/gist.py", 'ROW_CALL = "gist_call"'),
    ("perception", "person.minted", "perception/src/perception/people.py",
     '"person.minted", now, f"anon:{row[\'pid\']}",'),
    ("perception", "person.identity_resolved", "perception/src/perception/people.py",
     'emitted.append(Event("person.identity_resolved", now, key,'),
    ("perception", "person.key_migrated", "perception/src/perception/people.py",
     '"person.key_migrated", now, key,'),
    ("perception", "person.enter", "perception/src/perception/people.py",
     'emitted.append(Event("person.enter", now, entity.key,'),
    ("perception", "person.leave", "perception/src/perception/people.py",
     'emitted.append(Event("person.leave", now, entity.key,'),
    ("perception", "person.reappear", "perception/src/perception/people.py",
     'emitted.append(Event("person.reappear", now, entity.key,'),
    ("integration", "scrobble", "mind/src/mind/music.py",
     'append_ledger(store, LEDGER_SOURCE, {"event": "scrobble", **entry}, writer=writer)'),
)


def _midday() -> float:
    """The middle of the UTC day the clock is in: the `now` of the arms that
    count a UTC day, so none of them stands near a day's edge whenever it is
    run. Arithmetic on the clock, and no date."""
    return time.time() // 86400 * 86400 + 12 * HOUR


def _room(store: Any, *, at: float, roster: list[dict[str, Any]] | None = None,
          gist: dict[str, Any] | None = None, doing: dict[str, Any] | None = None) -> None:
    """`state.room_now` in the keys `perception/room.py` writes (the ones a
    view reads are held to `ROOM_NOW_WRITES` by the names arm)."""
    roster = roster or []
    named = [r for r in roster if r.get("identity")]
    store.set("state", "room_now", {"json": {
        "ts": _stamp(at), "camera_ok": True, "people": len(named),
        "unknowns": len(roster) - len(named), "n_present": len(roster),
        "names": [r["identity"] for r in named], "roster": roster,
        "gist": gist, "doing": doing}}, writer="perception.room")


def _entry(key: str, name: str | None, *, stayed: float, in_view: bool = True,
           attentive: bool = False) -> dict[str, Any]:
    return {"key": key, "identity": name, "pid": None, "status": "known" if name else
            "unknown_stable", "attentive": attentive, "present_s": stayed, "in_view": in_view,
            "entered": True}


# ---- the names --------------------------------------------------------------


def test_every_name_a_view_reads_is_its_writers_own() -> None:
    """THE PLAN'S NAMES WERE LEADS. Each key, source and event is held equal
    to its writer's constant; each event is found spelled in the file that
    writes it and is a name `/api/ledger` would take; and the list above is
    exactly what the views read."""
    from brain.console import perception_views
    from brain.integrations import base

    from brain import row_keys as brain_keys
    from mind import music
    from perception import row_keys as keys

    assert world_views.PERCEPTION == perception_views.PERCEPTION_SOURCE
    assert world_views.GIST_CALL in (REPO_ROOT / "perception/src/perception/gist.py").read_text(
        encoding="utf-8")
    assert world_views.SCENE_COUNTED == (keys.SEV_EVENT, keys.SEV_CALL, world_views.GIST_CALL)
    assert world_views.ID_EVENTS == (keys.PERSON_MINTED, keys.PERSON_IDENTITY_RESOLVED,
                                     keys.PERSON_KEY_MIGRATED)
    assert world_views.COMING_EVENTS == (keys.PERSON_ENTER, keys.PERSON_LEAVE,
                                         keys.PERSON_REAPPEAR)
    #: The brain's copies of perception's keys are the ones this module reads.
    for name in ("ROOM_STATE_KEY", "ROOM_GIST", "ROOM_DOING", "ROOM_ROSTER", "ROOM_N_PRESENT",
                 "ROOM_UNKNOWNS", "ROSTER_PRESENT_S", "ROSTER_IN_VIEW", "ROSTER_IDENTITY",
                 "ROSTER_ATTENTIVE", "GIST_TEXT", "GIST_ACTIVITY", "GIST_INTERRUPTIBLE",
                 "GIST_PEOPLE_IN_FRAME", "GIST_TIER", "PERSON_MIGRATION_DIRECTION",
                 "PERSON_MIGRATION_TO_KEY"):
        assert getattr(brain_keys, name) == getattr(keys, name), name
    for key in (keys.ROOM_GIST, keys.ROOM_DOING, keys.ROOM_ROSTER, keys.ROOM_N_PRESENT,
                keys.ROOM_UNKNOWNS, keys.ROOM_TS):
        assert key in keys.ROOM_NOW_WRITES, key
    for key in (keys.GIST_TEXT, keys.GIST_TS, keys.GIST_ACTIVITY, keys.GIST_INTERRUPTIBLE,
                keys.GIST_PEOPLE_IN_FRAME, keys.GIST_TIER):
        assert key in keys.GIST_FOLD_KEYS, key
    #: A scene event's fields the view reads are ones the brain declares read.
    for name in ("SEV_TEXT", "SEV_DOING", "SEV_ACTOR", "SEV_INTERVAL", "SEV_TRIGGER",
                 "SEV_EMITTED", "SEV_CONFIRMED", "SEV_SALIENCE"):
        assert getattr(brain_keys, name) in brain_keys.SEV_EVENT_READS, name
    assert set(world_views.DIRECTION_WORDS) == set(keys.MIGRATION_DIRECTIONS)
    people = (REPO_ROOT / "perception/src/perception/people.py").read_text(encoding="utf-8")
    assert f'detail={{"{world_views.LEAVE_PRESENT_S}": round(now - entity.first_seen, 3)}}' \
        in people
    assert f'detail={{"{world_views.REAPPEAR_AWAY_S}": round(now - left_at, 3)}}' in people
    assert f'"{world_views.WAS_KEY}": old_key,' in people

    assert (world_views.MUSIC_STATE, world_views.MUSIC_SOURCE) == (
        music.MUSIC_STATE, music.LEDGER_SOURCE)
    assert world_views.INTEGRATION_PREFIX == base.STATE_PREFIX
    for name in world_views.INTEGRATIONS:
        source = (REPO_ROOT / f"brain/src/brain/integrations/{name}.py").read_text(
            encoding="utf-8")
        assert f'\nNAME = "{name}"\n' in source, name
    assert world_views.MUSIC_SERVICE in world_views.INTEGRATIONS
    listed = sorted(path.stem for path in
                    (REPO_ROOT / "brain/src/brain/integrations").glob("*.py")
                    if '\nNAME = "' in path.read_text(encoding="utf-8"))
    assert listed == sorted(world_views.INTEGRATIONS), "an integration the card does not list"

    read = ({(world_views.PERCEPTION, event) for event in (
        *world_views.SCENE_COUNTED, *world_views.ID_EVENTS, *world_views.COMING_EVENTS)}
        | {(world_views.MUSIC_SOURCE, world_views.SCROBBLE_EVENT)})
    assert read == {(source, event) for source, event, _rel, _spelled in VIEW_EVENTS}
    for source, event, rel, spelled in VIEW_EVENTS:
        assert spelled in (REPO_ROOT / rel).read_text(encoding="utf-8"), (event, rel)
        assert ledger_views.parse({"source": source, "event": event, "days": "1"}).events == (
            event,)


def test_no_event_records_two_ids_becoming_one() -> None:
    """THE PLAN SAYS "merges today". A merge is `entities.merged_into`, set
    on the row, and perception emits no event for it: the three rows about an
    id are a creation, a recognition and a key moving along its ladder. If a
    merge gains a row, this arm fails and the card must count it."""
    src = REPO_ROOT / "perception" / "src" / "perception"
    spelled = set()
    for path in sorted(src.glob("*.py")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if "Event(" in line or line.strip().startswith('"person.'):
                for word in ("merge", "merged", "consolidat"):
                    if f"person.{word}" in line:
                        spelled.add(line.strip())
    assert spelled == set(), spelled
    keys = (src / "row_keys.py").read_text(encoding="utf-8")
    assert 'PERSON_MERGED' not in keys and '"person.merged"' not in keys


# ---- the scene ---------------------------------------------------------------


def _a_scene(store: Any, clock: StoreClock, now: float) -> None:
    from perception import row_keys as keys

    gist = {"text": GIST, "ts": _stamp(now - 40), "age_s": 12.0, "tier": "a", "etag": "e1",
            "activity": "desk", "interruptible": 0.4, "people_in_frame": 1}
    assert set(gist) == set(keys.GIST_FOLD_KEYS), "the fixture is not the fold's shape"
    _room(store, at=now - 5, gist=gist, doing={
        "text": DOING, "ts": _stamp(now - 20), "age_s": 15.0, "actor": "Ryan",
        "confirmed": True, "confirm_via": "gist", "class": "activity"})
    for back, emitted in ((300, True), (200, False), (100, True)):
        clock.set(now - back)
        row = {"event": "sev_event", "at": "", "id": f"sev-{back}", "ts": _stamp(now - back),
               "kind": "event", "text": EVENT, "doing": DOING,
               "actor": {"name": "Ryan", "confidence": 0.8, "source": "room_now"},
               "interval": {"onset": "", "end": "", "fired_at": "", "clip_s": 4.0},
               "trigger": "motion", "salience": 0.7, "emitted": emitted, "confirmed": True}
        assert set(row) <= set(keys.SEV_EVENT_WRITES), set(row) - set(keys.SEV_EVENT_WRITES)
        _led(store, "perception", row)
        _led(store, "perception", {"event": "sev_call", "ms": 900, "raw_chars": 61})
    _led(store, "perception", {"event": "gist_call", "ms": 700, "chars": 57})
    clock.set(now)


def test_the_scene_is_the_rooms_description_and_the_events_rows(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    now = time.time()
    clock = StoreClock(monkeypatch, now)
    _a_scene(store, clock, now)
    got = world_views.scene(store, now=now)

    assert got["gist"] == {"text": GIST, "chars": len(GIST), "age_s": 40.0, "activity": "desk",
                           "interruptible": 0.4, "people_in_frame": 1, "tier": "a"}
    assert got["doing"] == {"text": DOING, "age_s": 20.0, "actor": "Ryan", "confirmed": True,
                            "class": "activity"}
    assert got["room_age_s"] == 5.0
    assert [e["emitted"] for e in got["events"]] == [True, False, True], "newest first"
    newest = got["events"][0]
    assert (newest["text"], newest["doing"], newest["actor"], newest["trigger"]) == (
        EVENT, DOING, "Ryan", "motion")
    assert newest["clip_s"] == 4.0 and newest["salience"] == 0.7 and newest["confirmed"] is True
    #: THE SUMMARY IS COUNTS, A LABEL AND AGES: no word of the description.
    summary = got["summary"]
    assert summary["gist_age_s"] == 40.0 and summary["activity"] == "desk"
    assert summary["doing_class"] == "activity"
    events_today = sum(1 for e in got["events"] if e["ts"][:10] == _stamp(now)[:10])
    assert summary["events_today"] == events_today
    assert summary["describes_today"] == events_today
    assert summary["last_event_age_s"] == pytest.approx(100.0, abs=0.5)
    told = json.dumps(summary) + json.dumps(got["counts"])
    for words in (GIST, DOING, EVENT):
        assert words not in told
    assert got["absent"] == {}
    assert len(world_views.scene(store, now=now, limit=2)["events"]) == 2


def test_a_withheld_description_is_not_called_never_described(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Perception leaves `gist` and `doing` off the room row once each is
    older than its own bound. That is "none fresh enough", said as such, and
    the day's counts still say descriptions were made."""
    now = time.time()
    StoreClock(monkeypatch, now)
    _room(store, at=now - 3)
    _led(store, "perception", {"event": "gist_call", "ms": 700, "chars": 57})
    got = world_views.scene(store, now=now)
    assert got["gist"] is None and got["doing"] is None
    assert "withheld" in got["absent"]["gist"] and "past its bound" in got["absent"]["doing"]
    assert got["summary"]["gist_age_s"] is None and got["summary"]["activity"] is None
    assert got["summary"]["descriptions_today"] == 1


# ---- faces -------------------------------------------------------------------


def test_each_id_row_is_a_sentence_of_keys_names_and_scores(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A creation, a recognition and a re-keying, in the rows' own shapes
    (`people.py`'s three `Event(...)`), each as a sentence; the faces in view
    are the roster's; a step DOWN the ladder is counted apart."""
    now = time.time()
    clock = StoreClock(monkeypatch, now - 400)
    _led(store, "perception", {
        "event": "person.minted", "at": "", "key": "anon:9a1f", "identity": None,
        "pid": "9a1f", "live_pids": 2, "best_cos": 0.3712, "best_pid": "77c0",
        "best_was_live": True, "reason": "theta", "theta": 0.48, "status": "identifying",
        "motion_validated": True})
    clock.set(now - 300)
    _led(store, "perception", {
        "event": "person.minted", "at": "", "key": "anon:b002", "identity": None,
        "pid": "b002", "live_pids": 0, "best_cos": None, "best_pid": None,
        "best_was_live": False, "reason": "none_live", "theta": 0.48, "status": None,
        "motion_validated": None})
    clock.set(now - 200)
    _led(store, "perception", {
        "event": "person.identity_resolved", "at": "", "key": "id:Ryan", "identity": "Ryan",
        "pid": "9a1f", "was_key": "anon:9a1f", "confidence": 0.61, "vote_n": 9,
        "vote_total": 11, "agreement": 0.8182, "match_score": 0.6234, "match_gap": 0.31})
    clock.set(now - 100)
    _led(store, "perception", {
        "event": "person.key_migrated", "at": "", "key": "id:Ryan", "identity": "Ryan",
        "pid": "9a1f", "was_key": "id:Ryan", "to_key": "anon:9a1f", "direction": "down",
        "retired_from": "anon:9a1f"})
    _led(store, "perception", {
        "event": "person.key_migrated", "at": "", "key": "anon:b002", "identity": None,
        "pid": "b002", "was_key": "tr:17", "to_key": "anon:b002", "direction": "up"})
    clock.set(now)
    _room(store, at=now - 2, roster=[_entry("id:Ryan", "Ryan", stayed=300.0),
                                     _entry("anon:b002", None, stayed=40.0, in_view=False)])
    got = world_views.identities(store, now=now)
    assert [e["sentence"] for e in got["events"]] == [
        "tr:17 became anon:b002: a step up",
        "id:Ryan became anon:9a1f: a step DOWN",
        "anon:9a1f was recognised as Ryan (9 of 11 looks agreed, match 0.62)",
        "A new id was created (anon:b002): it knew no face to compare with",
        "A new id was created (anon:9a1f): the closest face it knew scored 0.37 against a "
        "bar of 0.48, and that face was in view at the time",
    ]
    #: The key a row is about now is the person page's.
    assert [e["key"] for e in got["events"]] == [
        "anon:b002", "id:Ryan", "id:Ryan", "anon:b002", "anon:9a1f"]
    today = _stamp(now)[:10]
    mine = [e for e in got["events"] if e["ts"][:10] == today]
    summary = got["summary"]
    assert (summary["in_view"], summary["present"], summary["unnamed"]) == (1, 2, 1)
    assert summary["created_today"] == sum(1 for e in mine if e["event"] == "person.minted")
    assert summary["recognised_today"] == sum(
        1 for e in mine if e["event"] == "person.identity_resolved")
    assert summary["rekeyed_today"] == sum(
        1 for e in mine if e["event"] == "person.key_migrated")
    assert summary["down_today"] == sum(1 for e in mine if e["direction"] == "down")
    assert summary["last_created_age_s"] == pytest.approx(300.0, abs=0.5)
    assert got["counts"]["events"]["person.minted"]["total"] == 2
    assert len(world_views.identities(store, now=now, limit=2)["events"]) == 2


# ---- comings and goings ------------------------------------------------------


def _leave(store: Any, clock: StoreClock, at: float, key: str, name: str | None,
           stayed: float) -> None:
    clock.set(at)
    _led(store, "perception", {"event": "person.leave", "at": "", "key": key, "identity": name,
                               "pid": None, "present_s": stayed})


def test_the_strip_is_each_leaves_own_stretch_and_the_roster_now(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """WHO WAS IN VIEW WHEN, a row a person. He left twice under two keys
    (his key migrated while he sat there) and is in view now: one row, three
    stretches. A stranger is a row of their own. A departure before the
    window is not drawn; one that straddles its start is cut at the start."""
    now = time.time()
    clock = StoreClock(monkeypatch, now)
    start = now - world_views.STRIP_HOURS * HOUR
    _leave(store, clock, start - HOUR, "id:Ryan", "Ryan", 600.0)          # before the window
    _leave(store, clock, start + 0.5 * HOUR, "anon:9a1f", "Ryan", HOUR)   # straddles its start
    _leave(store, clock, now - 4 * HOUR, "id:Ryan", "Ryan", 1800.0)
    clock.set(now - 3 * HOUR)
    _led(store, "perception", {"event": "person.enter", "at": "", "key": "anon:b002",
                               "identity": None, "pid": "b002"})
    _leave(store, clock, now - 2 * HOUR, "anon:b002", None, 60.0)
    clock.set(now - 600.0)
    _led(store, "perception", {"event": "person.reappear", "at": "", "key": "id:Ryan",
                               "identity": "Ryan", "pid": None, "away_s": 42.0})
    clock.set(now)
    _room(store, at=now - 2, roster=[_entry("id:Ryan", "Ryan", stayed=598.0, attentive=True)])
    got = world_views.comings(store, now=now)

    people = got["strip"]["people"]
    assert [(p["who"], p["named"], p["in_view"]) for p in people] == [
        ("Ryan", True, True), ("anon:b002", False, False)]
    his = people[0]["stretches"]
    assert [(round(s["s"]), s["open"]) for s in his] == [(1800, False), (1800, False),
                                                         (598, True)]
    assert his[0]["from_ts"] == _stamp(start), "the window cut the stretch's start"
    assert his[1]["to_ts"] == _stamp(now - 4 * HOUR)
    assert his[2]["to_ts"] == _stamp(now - 2) and people[0]["key"] == "id:Ryan"
    assert people[0]["seen_s"] == pytest.approx(1800 + 1800 + 598, abs=0.5)
    assert people[1]["stretches"] == [{"from_ts": _stamp(now - 2 * HOUR - 60),
                                       "to_ts": _stamp(now - 2 * HOUR), "s": 60.0,
                                       "open": False}]
    assert got["strip"]["people_n"] == 2 and got["strip"]["scan"]["capped"] is False

    #: Newest first, each in a sentence of the row's own name, key and numbers.
    assert [e["sentence"] for e in got["events"]][:3] == [
        "Ryan came back after 42 s out of view", "anon:b002 left after 60 s",
        "anon:b002 arrived"]
    summary = got["summary"]
    assert (summary["present"], summary["attentive"]) == (1, 1)
    assert (summary["people_seen"], summary["named_seen"]) == (2, 1)
    assert summary["last_departure_age_s"] == pytest.approx(2 * HOUR, abs=1.0)
    assert summary["last_arrival_age_s"] == pytest.approx(3 * HOUR, abs=1.0)
    today = _stamp(now)[:10]
    assert summary["departures_today"] == got["counts"]["events"]["person.leave"]["by_day"][today]
    assert len(world_views.comings(store, now=now, limit=2)["events"]) == 2


def test_nobody_is_drawn_in_view_from_a_room_row_too_old_to_call_now(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The roster is "now" only inside the brain's own bound on the room
    row's age (`gates.room_age`). Past it the strip draws the leaves alone,
    and says why nobody is open."""
    from brain.turn.gates import ROOM_MAX_AGE_S

    now = time.time()
    clock = StoreClock(monkeypatch, now)
    _leave(store, clock, now - HOUR, "id:Ryan", "Ryan", 300.0)
    clock.set(now)
    _room(store, at=now - ROOM_MAX_AGE_S - 30.0, roster=[_entry("id:Ryan", "Ryan",
                                                                stayed=90.0)])
    got = world_views.comings(store, now=now)
    (person,) = got["strip"]["people"]
    assert person["in_view"] is False and [s["open"] for s in person["stretches"]] == [False]
    assert "older than the brain's own bound" in got["absent"]["strip.now"]
    assert got["summary"]["present"] == 1, "the count is the row's, with its age beside it"
    assert got["room_age_s"] > ROOM_MAX_AGE_S
    #: The same row, fresh: he is drawn to the room's own stamp.
    _room(store, at=now - 1.0, roster=[_entry("id:Ryan", "Ryan", stayed=90.0)])
    fresh = world_views.comings(store, now=now)["strip"]["people"][0]
    assert fresh["in_view"] is True and fresh["stretches"][-1]["to_ts"] == _stamp(now - 1.0)


def test_the_strips_read_is_capped_and_says_so(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    now = time.time()
    clock = StoreClock(monkeypatch, now)
    for index in range(8):
        _leave(store, clock, now - (8 - index) * 600.0, f"anon:{index:04x}", None, 30.0)
    clock.set(now)
    monkeypatch.setattr(world_views, "STRIP_ROWS", 3)
    monkeypatch.setattr(world_views, "STRIP_PEOPLE", 2)
    got = world_views.comings(store, now=now)
    assert got["strip"]["scan"] == {"name": "STRIP_ROWS", "value": 3, "scanned": 3,
                                    "capped": True}
    assert "strip.scan" in got["absent"]
    assert got["strip"]["people_n"] == 3 and len(got["strip"]["people"]) == 2
    assert [p["who"] for p in got["strip"]["people"]] == ["anon:0007", "anon:0006"]


# ---- music -------------------------------------------------------------------


def test_musics_day_is_the_scrobblers_own_through_the_rows_it_wrote(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """THROUGH THE WRITER: `music.scrobble` logs two tracks, sees the second
    again (no row), then reads the zone stopped. The view asks the
    scrobbler's own readers: `playing` for now, `played` for the robot's day."""
    from brain.integrations.base import IntegrationStatus
    from mind.common import DEFAULT_TZ
    from mind.reach_out import robot_day

    from mind import daynotes, music

    #: The middle of the robot's own day (04:00 to 04:00, the scrobbler's
    #: selection), so the tracks below are in one day whenever this is run.
    opens, closes = daynotes.note_day_bounds(robot_day(time.time(), DEFAULT_TZ), DEFAULT_TZ)
    now = (opens + closes) / 2
    StoreClock(monkeypatch, now)
    first = {"state": "playing", "title": "Requiem", "artist": "Mozart", "album": "K. 626",
             "zone": "Office"}
    second = {"state": "playing", "title": "Blue in Green", "artist": "Miles Davis",
              "album": "Kind of Blue", "zone": "Office"}
    assert music.scrobble(store, first, now - 900)["logged"] is True
    assert music.scrobble(store, second, now - 300)["logged"] is True
    assert music.scrobble(store, second, now - 60)["reason"] == "same track"
    store.set("state", "integration.roon", {"json": IntegrationStatus(
        name="roon", reachable=True, since=_stamp(now - 5000), family="music").row()},
        writer="brain.integrations")
    got = world_views.music(store, now=now)
    assert got["playing"] is True
    assert got["now"]["title"] == "Blue in Green" and got["now"]["age_s"] == pytest.approx(
        300.0, abs=1.5)
    assert [t["title"] for t in got["today"]["tracks"]] == ["Blue in Green", "Requiem"]
    assert got["today"]["n"] == 2 and got["today"]["artists"] == ["Miles Davis", "Mozart"]
    assert got["today"]["capped"] is False
    assert got["last_check"] == {"state": "playing", "status": "no_change",
                                 "reason": "same_track", "zone": "Office",
                                 "age_s": pytest.approx(60.0, abs=1.5)}
    assert got["service"]["reachable"] is True and got["service"]["family"] == "music"
    assert got["service"]["since_age_s"] == pytest.approx(5000.0, abs=1.0)
    #: THE SUMMARY: playing or not, ages and counts; no title and no artist.
    summary = got["summary"]
    assert summary["playing"] is True and summary["tracks_today"] == 2
    assert summary["artists_today"] == 2 and summary["service_reachable"] is True
    assert summary["last_age_s"] == pytest.approx(300.0, abs=1.5)
    assert (summary["check_status"], summary["check_reason"]) == ("no_change", "same_track")
    told = json.dumps(summary) + json.dumps(got["counts"])
    for words in ("Requiem", "Mozart", "Blue in Green", "Miles Davis", "Kind of Blue"):
        assert words not in told
    assert got["counts"]["events"]["scrobble"]["total"] == 2
    assert len(world_views.music(store, now=now, limit=1)["today"]["tracks"]) == 1

    #: The zone stops: not playing, and the last track keeps its own age.
    assert music.scrobble(store, {"state": "paused", "zone": "Office"}, now - 10)[
        "reason"] == "not playing"
    quiet = world_views.music(store, now=now)
    assert quiet["playing"] is False and quiet["now"] is None
    assert quiet["last"]["title"] == "Blue in Green"
    assert quiet["summary"]["check_reason"] == "not_playing"
    #: The scrobbler skips an unreachable service, and the night's summary is
    #: the last night's (of the day before), served under its own date.
    music.skipped(store, "unreachable", now - 5, detail="ConnectError")
    music._stamp_day(store, {"date": "the-day-before", "tracks": 31, "artists": ["Mozart"],
                             "rows": [], "first": None, "last": None})
    skipped = world_views.music(store, now=now)
    assert skipped["last_skip"]["reason"] == "unreachable" and skipped["playing"] is False
    assert skipped["night"] == {"date": "the-day-before", "tracks": 31, "artists": ["Mozart"]}


# ---- tools -------------------------------------------------------------------


def _call(store: Any, name: str, *, error: str | None = None, ms: int = 120) -> None:
    """One `tool_calls` row in the columns `turn/engine.py` writes."""
    store.append("tool_calls", {"run_id": "run-1", "name": name,
                                "arguments": {"query": SECRET}, "result": {"text": SECRET},
                                "ms": ms, "error": error}, writer="brain.turn")


def test_the_calls_are_counted_per_tool_and_day_and_read_no_argument(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """ONE BOUNDED AGGREGATE. Today, yesterday and a call outside the window,
    counted per tool and UTC day with the failures; the services' state from
    their own rows; and no argument or result on the route."""
    from brain.integrations.base import IntegrationStatus

    now = _midday()
    clock = StoreClock(monkeypatch, now - 12 * 24 * HOUR)
    _call(store, "camera")                                         # outside a 7-day window
    clock.set(now - 24 * HOUR)
    _call(store, "web_search", ms=900)
    clock.set(now - 30.0)
    for error, ms in ((None, 800), ("TimeoutError", 4000), (None, 600)):
        _call(store, "web_search", error=error, ms=ms)
    _call(store, "remember", ms=20)
    _call(store, "remember", error="", ms=40)                      # an empty error is none
    clock.set(now)
    store.set("state", "integration.roon", {"json": IntegrationStatus(
        name="roon", reachable=True, since=_stamp(now - 100), family="music").row()},
        writer="brain.integrations")
    store.set("state", "integration.home_assistant", {"json": IntegrationStatus(
        name="home_assistant", reachable=False, since=_stamp(now - 50),
        last_error="ConnectError", detail="unreachable").row()}, writer="brain.integrations")

    got = world_views.tools(store, now=now, days=7)
    today, yesterday = _stamp(now)[:10], _stamp(now - 24 * HOUR)[:10]
    assert (got["to"], got["days"], got["day"]) == (today, 7, "utc")
    rows = {(r["day"], r["tool"]): r for r in got["by_day"]}
    assert set(rows) == {(today, "web_search"), (today, "remember"), (yesterday, "web_search")}
    assert (rows[today, "web_search"]["n"], rows[today, "web_search"]["failed"]) == (3, 1)
    assert rows[today, "web_search"]["ms_mean"] == pytest.approx(1800.0)
    assert rows[today, "web_search"]["ms_max"] == 4000
    assert (rows[today, "remember"]["n"], rows[today, "remember"]["failed"]) == (2, 0)
    table = {t["tool"]: t for t in got["tools"]}
    assert [t["tool"] for t in got["tools"]] == ["web_search", "remember"], "busiest first"
    assert (table["web_search"]["n"], table["web_search"]["today"]) == (4, 3)
    assert table["web_search"]["failed_today"] == 1
    assert table["web_search"]["by_day"] == {today: 3, yesterday: 1}
    assert table["web_search"]["newest_age_s"] == pytest.approx(30.0, abs=0.5)
    summary = got["summary"]
    assert (summary["calls_today"], summary["failed_today"], summary["tools_today"]) == (5, 1, 2)
    assert (summary["calls"], summary["failed"]) == (6, 1)
    assert summary["last_call_age_s"] == pytest.approx(30.0, abs=0.5)
    assert (summary["services_up"], summary["services_probed"], summary["services"]) == (1, 2, 3)
    assert got["scan"] == {"name": "TOOL_SCAN", "value": world_views.TOOL_SCAN, "scanned": 7,
                           "capped": False, "floor_day": None}
    services = {s["name"]: s for s in got["services"]}
    assert services["roon"]["reachable"] is True
    assert services["home_assistant"]["reachable"] is False
    assert services["home_assistant"]["last_error"] == "ConnectError"
    assert services["briefing"]["reachable"] is None, "never probed is not down"
    assert "has not been probed" in got["absent"]["integration.briefing"]
    #: A DAY'S WINDOW, a table cut to `limit`, and nothing of what was asked.
    one = world_views.tools(store, now=now, days=1, limit=1)
    assert [r["day"] for r in one["by_day"]] == [today, today] and one["summary"]["calls"] == 5
    assert len(one["tools"]) == 1 and one["tools_n"] == 2
    assert SECRET not in json.dumps(got) and "arguments" not in json.dumps(got)
    for column in ("arguments", "result"):
        assert column not in world_views._TOOLS_SQL + world_views._TOOLS_SCANNED_SQL
    assert "ORDER BY id DESC LIMIT ?)" in world_views._TOOLS_SQL


def test_a_window_past_the_scan_is_a_floor_and_says_which_day(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The newest `TOOL_SCAN` rows by id, whatever the table holds: with the
    window's start still behind the scan, the day it stopped in is a floor
    and the days before are left out, never drawn as zero."""
    now = _midday()
    clock = StoreClock(monkeypatch, now - 24 * HOUR)
    for _ in range(4):
        _call(store, "web_search")
    clock.set(now - 30.0)
    for _ in range(4):
        _call(store, "remember")
    clock.set(now)
    monkeypatch.setattr(world_views, "TOOL_SCAN", 3)
    got = world_views.tools(store, now=now, days=7)
    today = _stamp(now)[:10]
    assert got["scan"] == {"name": "TOOL_SCAN", "value": 3, "scanned": 3, "capped": True,
                           "floor_day": today}
    assert [(r["day"], r["tool"], r["n"]) for r in got["by_day"]] == [(today, "remember", 3)]
    assert got["summary"]["calls_today"] == 3, "the cap bound the rows the count was taken over"
    monkeypatch.setattr(world_views, "TOOL_SCAN", 6)
    wider = world_views.tools(store, now=now, days=7)
    assert wider["scan"]["capped"] is True and wider["scan"]["floor_day"] < today
    assert {r["tool"]: r["n"] for r in wider["by_day"]} == {"remember": 4, "web_search": 2}
    monkeypatch.undo()
    assert 1000 <= world_views.TOOL_SCAN <= 20000


# ---- an empty store, the boundary, the routes --------------------------------


def test_an_empty_store_answers_every_view_and_says_what_is_missing(store: Any) -> None:
    """Nothing written yet is not a fault and is not a zero where a zero would
    be a reading: each view answers and names each missing row."""
    now = time.time()
    scene = world_views.scene(store, now=now)
    assert scene["gist"] is None and scene["doing"] is None and scene["events"] == []
    assert "has no row yet" in scene["absent"]["room_now"]
    assert scene["summary"]["events_today"] == 0, "a count of rows is a reading"
    faces = world_views.identities(store, now=now)
    assert faces["events"] == [] and faces["summary"]["in_view"] is None
    assert faces["summary"]["created_today"] == 0 and faces["summary"]["present"] is None
    comings = world_views.comings(store, now=now)
    assert comings["events"] == [] and comings["strip"]["people"] == []
    assert comings["summary"]["present"] is None and comings["summary"]["people_seen"] == 0
    music = world_views.music(store, now=now)
    assert music["playing"] is None and music["last"] is None and music["night"] is None
    assert music["today"]["tracks"] == [] and music["service"]["reachable"] is None
    assert "has no row yet" in music["absent"]["mind.music"]
    tools = world_views.tools(store, now=now)
    assert tools["by_day"] == [] and tools["tools"] == []
    assert tools["summary"]["calls_today"] == 0 and tools["summary"]["last_call_age_s"] is None
    assert tools["summary"]["services_probed"] == 0 and len(tools["services"]) == 3
    assert {tuple(sorted(s)) for s in tools["services"]} == {
        ("family", "last_error", "name", "reachable", "row_age_s", "since_age_s", "since_ts")}


def test_the_parameters_are_the_social_views_and_refused_the_same() -> None:
    """VALIDATED AT THE BOUNDARY (CLAUDE.md): the five routes take `limit`
    and `days` through the one parser slice 4's take, before any read."""
    source = (REPO_ROOT / "brain/src/brain/console/api.py").read_text(encoding="utf-8")
    for name in ("scene", "identities", "comings", "music", "tools"):
        assert f"return await _social_view(request, world_views.{name})" in source, name
    assert social_views.parse({"limit": "7", "days": "3"}) == social_views.Ask(limit=7, days=3)
    assert len(BAD) == 8


def test_the_views_write_nothing(store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    now = time.time()
    clock = StoreClock(monkeypatch, now)
    _a_scene(store, clock, now)
    _call(store, "web_search")
    last = store.query("ledger", order="id desc", limit=1)[0]["id"]
    states = {row["key"]: row for row in store.query("state", limit=1000)}
    for view in (world_views.scene, world_views.identities, world_views.comings,
                 world_views.music, world_views.tools):
        view(store, now=now, limit=10, days=3)
    assert store.query("ledger", order="id desc", limit=1)[0]["id"] == last
    assert {row["key"]: row for row in store.query("state", limit=1000)} == states
    code = (REPO_ROOT / "brain/src/brain/console/world_views.py").read_text(encoding="utf-8")
    for write in ("store.set(", "store.append(", "write_state(", ".save(", "scrobble("):
        assert write not in code, f"the views call {write}"


def test_the_five_routes_answer_behind_the_token(
        client: Any, seeded: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    now = time.time()
    clock = StoreClock(monkeypatch, now)
    _a_scene(seeded, clock, now)
    _call(seeded, "web_search")
    keys = {
        "/api/perception/scene": ("gist", "doing", "summary", "events", "counts", "absent"),
        "/api/perception/identities": ("summary", "events", "counts", "absent"),
        "/api/perception/comings": ("summary", "events", "strip", "counts", "absent"),
        "/api/mind/music": ("playing", "last", "today", "night", "service", "summary",
                            "counts", "absent"),
        "/api/tools/usage": ("summary", "tools", "by_day", "scan", "services", "absent"),
    }
    assert tuple(keys) == ROUTES
    for route, wanted in keys.items():
        assert client.get(route).status_code in (401, 403), route
        response = client.get(f"{route}?limit=2&days=2", headers=auth())
        assert response.status_code == 200, (route, response.status_code)
        body = response.json()
        for key in wanted:
            assert key in body, (route, key)
        assert body["limit"] == 2
        if "counts" in wanted:
            assert body["counts"]["days"] == 2 and body["counts"]["day"] == "utc"
    assert len(client.get("/api/perception/scene?limit=2", headers=auth()).json()["events"]) == 2
    assert client.get("/api/tools/usage?days=2", headers=auth()).json()["days"] == 2


def test_the_routes_answer_400_in_the_contracts_error_shape(client: Any) -> None:
    for route in ROUTES:
        for params, word in BAD:
            query = "&".join(f"{key}={value}" for key, value in params.items())
            response = client.get(f"{route}?{query}", headers=auth())
            assert response.status_code == 400, (route, query, response.status_code)
            error = response.json()["error"]
            assert error["code"] == 400 and word in error["message"], (route, query)
        assert client.get(f"{route}?limit=0").status_code in (401, 403)


def test_the_routes_shed_rather_than_queue(
        client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from brain.console import api as apimod

    from .test_console_ledger import ShutGate

    monkeypatch.setattr(apimod, "_overview_gate", ShutGate())
    for route in ROUTES:
        shed = client.get(route, headers=auth())
        assert shed.status_code == 503, route
        assert shed.json()["error"]["detail"]["retry_after_s"] == 1
    monkeypatch.undo()
    for route in ROUTES:
        for _ in range(2):
            assert client.get(route, headers=auth()).status_code == 200, route


def test_the_contract_carries_the_five_routes_and_their_bounds() -> None:
    """`docs/contracts/console-api.md`: the routes in its table, a section
    that names what each reads, the bounds by value and the 400."""
    text = CONTRACT.read_text(encoding="utf-8")
    for row in ("| `GET /api/perception/scene?limit=&days=` |",
                "| `GET /api/perception/identities?limit=&days=` |",
                "| `GET /api/perception/comings?limit=&days=` |",
                "| `GET /api/mind/music?limit=&days=` |",
                "| `GET /api/tools/usage?limit=&days=` |"):
        assert row in text, row
    section = text.split(
        "## The scene, faces, comings and goings, music and tools (brief 649 slice 5)", 1)
    assert len(section) == 2, "the contract has no section for slice 5's five views"
    body = section[1].split("\n## ", 1)[0]
    for said in ("`room_now`", "`gist`", "`doing`", "`sev_event`", "`sev_call`", "`gist_call`",
                 "`person.minted`", "`person.identity_resolved`", "`person.key_migrated`",
                 "`person.enter`", "`person.leave`", "`person.reappear`", "`present_s`",
                 "`merged_into`", "`mind.music`", "`scrobble`", "`state.integration.<name>`",
                 "`tool_calls`", "`by_day`", "`floor_day`", "`strip`", "`sentence`",
                 "`down_today`", "withheld", "04:00", "**400**", "**503**",
                 "No index and no migration"):
        assert said in body, f"the contract does not say {said}"
    for value in (world_views.STRIP_HOURS, world_views.STRIP_PEOPLE):
        assert f"**{value}**" in body, value
    for scanned in (world_views.STRIP_ROWS, world_views.TOOL_SCAN):
        assert f"{scanned:,}" in body, scanned
