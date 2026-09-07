"""Task 23 Part A: the mind's history views.

`REWRITE-PLAN.md` section 7 makes these half of the Phase 3 gate — "mood and
route behaviour is judged by Ryan from the console's history views" — so what is
tested here is that each page renders on a store with nothing in it and on one
carrying task 18's night and task 20's fixture day, and that every route needs
the token.

A page that 500s on an empty store is worse than useless for a gate whose other
half is a week of clean nights: the first thing anyone does is open it on a box
that has not run one yet.
"""

from __future__ import annotations

import datetime as _dt

import pytest
from brain.console import mind_views

# The fixture chain (`store`, `hub`, `app`, `client`, `seeded`, `systemctl`)
# comes from `conftest.py`, which re-exports `test_console_api.py`'s. Only the
# `auth()` helper is imported here.
from .test_console_api import auth

ROUTES = (
    "/api/mind/affect",
    "/api/mind/route",
    "/api/mind/night",
    "/api/mind/speech",
)


# ------------------------------------------------------------ the token rule


@pytest.mark.parametrize("path", ROUTES)
def test_every_mind_view_requires_the_token(client, path: str) -> None:
    assert client.get(path).status_code == 401


@pytest.mark.parametrize("path", ROUTES)
def test_every_mind_view_renders_on_an_empty_store(client, path: str) -> None:
    """The gate's readers will open these before a night has ever run.

    "Empty" here means the console fixture's own store: it has the rows task 13
    seeds for the other views and none of the mind's, which is exactly the state
    of a box that has never run a window.
    """
    r = client.get(path, headers=auth())
    assert r.status_code == 200, r.text
    body = r.json()
    assert "missing" in body, "a page that cannot read a section must say which"


# --------------------------------------------------------------- the fixture


def _seed(store) -> str:
    """Task 18's night and task 20's fixture day, in the shapes they really are.

    `turns.ts` is written by the store, so the day is whatever today is; the
    views take a date and the tests ask for that one.
    """
    from mind.common import write_state

    # a mood series, as the engine writes it
    for i in range(6):
        store.append("ledger", {"source": "mood", "json": {
            "event": "tick", "ts": 1788000000.0 + i * 600,
            "v": -0.2 + i * 0.05, "a": 0.1, "label": "thinking", "bored": 0.2,
            "drives": {"connection": 0.4}}}, writer="mind.mood")
    store.append("ledger", {"source": "mood", "json": {
        "event": "day_offset", "ts": 1788000000.0, "reason": "a quiet day"}},
        writer="mind.becoming")
    # a route decision carrying the three fields the rules name
    store.append("ledger", {"source": "route", "json": {
        "event": "decision", "decision": "wake", "why": "someone came in",
        "drive": "social", "salience": 0.7, "floor": 0.31,
        "pressure": 0.55, "gates": {"identity": "open"},
        "run_id": "r-1", "session_id": "reachy"}}, writer="mind.route")
    write_state(store, "mind.route_intents_durable", {"rows": [
        {"id": "i-1", "speaker": "Ryan", "intent": "fix the light", "status": "open"},
        {"id": "i-2", "speaker": "Ryan", "intent": "call the shop", "status": "resolved"},
    ]}, writer="test")
    write_state(store, "mind.mood", {"valence": -0.1, "arousal": 0.2,
                                     "label": "thinking", "bored": 0.3}, writer="test")

    # a day of replies, task 20's shape: 10 attempted, 4 heard
    for i in range(10):
        outcome = "spoken" if i < 3 else ("cut" if i == 3 else "cancelled")
        turn_id = store.append("turns", {
            "session_id": "s0", "turn_seq": i, "role": "assistant",
            "text": f"reply {i}", "source": "voice", "run_id": f"run-{i}"},
            writer="brain.turn")
        store.set_speech_outcome(turn_id, outcome=outcome,
                                 spoken_ms=4200 if outcome == "spoken" else 900,
                                 chunks=3, writer="test")
    row = store.query("turns", order="id desc", limit=1)[0]
    day = _dt.datetime.fromisoformat(str(row["ts"]).replace("Z", "+00:00")).date().isoformat()

    # a night: one nightly stamp and one weekly, plus the two digests
    store.set("jobs", f"nightly:becoming@{day}", {
        "schedule": "01:45-04:45", "last_status": "success",
        "last_start": f"{day}T01:45:00.000Z", "last_end": f"{day}T01:48:00.000Z",
        "after_guards": {"faculty": "becoming", "ms": 180000, "calls": 1,
                         "tokens": 52083, "outcome": {"ok": True}, "gaps": {}},
    }, writer="mind.nightly")
    write_state(store, "mind.becoming", {"digest": {
        "day_summary": "a day", "events": ["one"], "people": [], "emotional_texture": "quiet",
        "themes": [], "reactions": [], "questions": [], "intentions": []}}, writer="test")
    write_state(store, "mind.daily_digest", {"date": day, "rows": {
        "speech": ["s0: 4 of 10 replies spoken, 6 cancelled before any audio"]}},
        writer="test")
    return day


@pytest.mark.parametrize("path", ROUTES)
def test_every_mind_view_renders_on_a_seeded_store(client, store, path: str) -> None:
    day = _seed(store)
    r = client.get(f"{path}?date={day}", headers=auth())
    assert r.status_code == 200, r.text
    assert r.json()["view"] in ("affect", "route", "night", "speech")


# ------------------------------------------------------ what each page shows


def test_affect_has_both_resolutions_and_the_marks(client, store) -> None:
    _seed(store)
    body = client.get("/api/mind/affect?days=30", headers=auth()).json()
    assert body["recent_hours"] == 24
    assert body["daily"], "the per-day series must have a point"
    assert any(m["event"] == "day_offset" for m in body["marks"]), \
        "the events that moved it are marked on the line"
    assert body["now"]["mind.mood"]["label"] == "thinking"


def test_affect_refuses_a_days_out_of_range(client) -> None:
    """422 with the bounds, not a silent clamp: a caller asking for 900 days
    should be told."""
    r = client.get("/api/mind/affect?days=900", headers=auth())
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == 422
    assert err["detail"]["max"] == 365


def test_route_carries_the_three_fields_the_rules_name(client, store) -> None:
    """floor score, route pressure, identity gates -- under their own names, so
    a row here matches a line in `docs/rules/mind-inner-voice.md`."""
    _seed(store)
    body = client.get("/api/mind/route", headers=auth()).json()
    d = body["decisions"][0]
    assert (d["floor"], d["pressure"]) == (0.31, 0.55)
    assert d["gates"] == {"identity": "open"}
    assert d["run_id"] == "r-1", "each row links to its turn"
    assert [i["id"] for i in body["intents"]["open"]] == ["i-1"]
    assert [i["id"] for i in body["intents"]["resolved"]] == ["i-2"]


def test_night_shows_the_window_the_digest_and_the_speech_line(client, store) -> None:
    day = _seed(store)
    body = client.get(f"/api/mind/night?date={day}", headers=auth()).json()
    assert [f["faculty"] for f in body["faculties"]] == ["becoming"]
    assert body["faculties"][0]["tokens"] == 52083
    assert body["digest"]["day_summary"] == "a day"
    assert body["speech"] == ["s0: 4 of 10 replies spoken, 6 cancelled before any audio"]


def test_night_does_not_show_another_date_s_stamps(client, store) -> None:
    day = _seed(store)
    other = (_dt.date.fromisoformat(day) - _dt.timedelta(days=3)).isoformat()
    body = client.get(f"/api/mind/night?date={other}", headers=auth()).json()
    assert body["faculties"] == []
    assert "nightly stamps" in body["missing"]


def test_speech_counts_heard_against_attempted_and_marks_the_rest(client, store) -> None:
    day = _seed(store)
    body = client.get(f"/api/mind/speech?date={day}", headers=auth()).json()
    totals = body["totals"]
    assert totals["attempted"] == 10
    assert totals["heard"] == 4, "spoken + cut were heard at all"
    assert (totals["spoken"], totals["cut"]) == (3, 1), \
        "`heard` is derived and `spoken` is an outcome; they are different keys"
    assert totals["cancelled"] == 6
    # by session id, not by position: the console fixture seeds turns of its own
    # and they sort wherever they sort.
    mine = next(s for s in body["sessions"] if s["session_id"] == "s0")
    assert (mine["attempted"], mine["heard"]) == (10, 4)
    marks = [t["mark"] for t in mine["turns"]]
    assert any("not spoken" in m for m in marks)
    assert any("cut off" in m for m in marks)
    assert any(m == "" for m in marks), "a spoken reply is unmarked"


def test_the_week_membership_is_monday_to_sunday() -> None:
    """A weekly stamp belongs on the page of every date in its week."""
    assert mind_views._in_week("2026-09-07", "2026-09-13") is True   # Monday
    assert mind_views._in_week("2026-09-13", "2026-09-13") is True   # the Sunday
    assert mind_views._in_week("2026-09-06", "2026-09-13") is False  # the Sunday before
    assert mind_views._in_week("2026-09-14", "2026-09-13") is False  # after
