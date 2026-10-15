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


#: THE MOOD SERIES' STAMPS ARE NOW MINUS A STATED INTERVAL, never a literal.
#:
#: They were `1788000000.0` (2026-08-29T10:40Z), and `/api/mind/affect?days=30`
#: builds its per-day series from `datetime.now()` back, so the fixture sat 28.8
#: days inside a 30-day window on 2026-09-27 and `body["daily"]` would have gone
#: empty within about 29 hours -- a red gate on both boxes, from the calendar,
#: with nothing on disk changed. The same fault as
#: `tests/rules/test_task35_repair.py`'s 14-day TTL the same day (task 112
#: C.7.3); found by running the suite 30 days ahead rather than by reading 167
#: files of stamps.
#:
#: Six hours, so the six ticks ten minutes apart all land in one day and in
#: today's `recent_hours: 24` bucket as well as in the per-day series.
SEED_AGO_S = 6 * 3600.0


def _seed_ts(offset_s: float = 0.0) -> float:
    """An epoch `SEED_AGO_S` back, plus `offset_s`, as the engine writes it."""
    import datetime as _dt

    return _dt.datetime.now(_dt.UTC).timestamp() - SEED_AGO_S + offset_s


def _seed(store) -> str:
    """Task 18's night and task 20's fixture day, in the shapes they really are.

    `turns.ts` is written by the store, so the day is whatever today is; the
    views take a date and the tests ask for that one.
    """
    from mind.common import write_state

    # a mood series, as the engine writes it
    for i in range(6):
        store.append("ledger", {"source": "mood", "json": {
            "event": "tick", "ts": _seed_ts(i * 600),
            "v": -0.2 + i * 0.05, "a": 0.1, "label": "thinking", "bored": 0.2,
            "drives": {"connection": 0.4}}}, writer="mind.mood")
    #: TASK 112 B.5: the mark event is `wake` and NOT `day_offset`. Four of the
    #: five names the reader matched -- `day_offset`, `nudge`, `rest_beat`,
    #: `doze` -- have no writer anywhere, and this fixture seeded one of them, so
    #: the test passed on a row nothing emits. `WAKE_EVENT` is imported from the
    #: writer so a rename there turns this red.
    from brain.mind_loop.presence import WAKE_EVENT

    store.append("ledger", {"source": "mood", "json": {
        "event": WAKE_EVENT, "ts": _seed_ts(), "reason": "a quiet day"}},
        writer="mind.becoming")
    #: TASK 112 B.5: a route decision **BUILT BY CALLING THE WRITER.** This was
    #: a hand-written dict carrying `decision`, `floor`, `run_id` and
    #: `session_id` -- four names the writer has never emitted -- and the reader
    #: was written to match it, so the test passed while the live page showed
    #: those four permanently null. `build_decision_row` was extracted from
    #: `route_effects.apply_effects` for exactly this: a writer that cannot be
    #: called cannot be tested against.
    from types import SimpleNamespace

    from brain.mind_loop.route_effects import DECISION_LEDGER_SOURCE, build_decision_row

    store.append("ledger", {
        "source": DECISION_LEDGER_SOURCE,
        "json": build_decision_row(
            SimpleNamespace(salience=0.7, drive="social", suggest="wake",
                            impulse="someone came in", addressed=True),
            {"why": "someone came in", "pressure": 0.55, "lane": "social",
             "gates": {"identity": "open"}},
            tier="act", effects={"woke": True}, now=1_790_000_000.0,
        ),
    }, writer="mind.route")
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
    from brain.mind_loop.presence import WAKE_EVENT

    assert any(m["event"] == WAKE_EVENT for m in body["marks"]), \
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


def test_route_carries_the_fields_THE_WRITER_EMITS(client, store) -> None:
    """TASK 112 B.5. This was `test_route_carries_the_three_fields_the_rules
    _name` and asserted `floor` and `run_id`, which no writer emits.

    The rules do name a floor score and an identity gate, and that is how the
    old field list came to be written; but the ROUTE decision row is not where
    the floor lives -- the floor is the turn gate's (`turn/gates.py`), on a
    different row entirely. A reader naming a field after a rule rather than
    after a writer is the whole family of defect this part is repairing.

    `lane`, `tier` and `suggest` are the decision's substance and are the
    writer's own keys; `pressure` and `gates` were right all along.
    """
    _seed(store)
    body = client.get("/api/mind/route", headers=auth()).json()
    d = body["decisions"][0]
    assert (d["lane"], d["tier"], d["suggest"]) == ("social", "act", "wake")
    assert d["pressure"] == 0.55
    assert d["gates"] == {"identity": "open"}
    assert d["effects"] == {"woke": True}, "what the decision did"
    assert "floor" not in d and "run_id" not in d, (
        "removed: neither source writes them, and an always-null field on a "
        "card is worse than a missing one because it looks like a measurement"
    )
    assert [i["id"] for i in body["intents"]["open"]] == ["i-1"]
    assert [i["id"] for i in body["intents"]["resolved"]] == ["i-2"]


def test_the_route_readers_fields_are_all_the_writers(store) -> None:
    """Every key the page serves from the payload exists in a writer-built row.

    The check that would have caught all four, and the shape that made
    `mood.valence` the series that works.
    """
    from types import SimpleNamespace

    from brain.mind_loop.route_effects import build_decision_row

    row = build_decision_row(
        SimpleNamespace(salience=0.1, drive="d", suggest="s", impulse="i",
                        addressed=False),
        {"why": "w", "pressure": 0.0, "lane": "l", "gates": {}},
        tier="ambient", effects={}, now=1.0,
    )
    for field in ("event", "lane", "tier", "suggest", "why", "drive",
                  "salience", "pressure", "gates", "effects"):
        assert field in row, f"the route page serves {field!r} from this row"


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
    # TASK 188: `?session=` NAMES THE SESSION `_seed` WROTE. The route's
    # default is the conversational session now, so an unnamed read is
    # correctly empty of `s0` -- and the totals are of the scope, which is
    # why asking for `s0` makes them exactly the ten turns seeded below
    # rather than those plus whatever the `client` fixture's own store holds.
    body = client.get(
        f"/api/mind/speech?date={day}&session=s0", headers=auth()).json()
    totals = body["totals"]
    assert totals["attempted"] == 10
    assert totals["heard"] == 4, "spoken + cut were heard at all"
    assert (totals["spoken"], totals["cut"]) == (3, 1), \
        "`heard` is derived and `spoken` is an outcome; they are different keys"
    assert totals["cancelled"] == 6
    # by session id, not by position -- kept as the assertion even though the
    # read is now scoped, because it is the one that says WHOSE turns these are.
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


def test_a_dead_mark_name_is_not_marked(client, store) -> None:
    """**THE DISCRIMINATING ROW.** Four of the five names the reader matched --
    `day_offset`, `nudge`, `rest_beat`, `doze` -- have no writer anywhere in
    brain/, mind/ or perception/; only `wake` does (`presence.py:96`).

    A fixture seeding `wake` passes under BOTH readers, so it cannot show the
    difference. A row carrying a dead name can: the old list would mark it and
    the repaired reader does not. Nothing emits such a row in production -- that
    is the whole finding -- so the test has to write one by hand, and says so.
    """
    _seed(store)
    store.append("ledger", {"source": "mood", "json": {
        "event": "day_offset", "ts": _seed_ts(1.0),
        "reason": "no writer emits this"}},
        writer="test-b5")

    body = client.get("/api/mind/affect?days=30", headers=auth()).json()
    assert not any(m["event"] == "day_offset" for m in body["marks"]), (
        "a name no writer emits must not be matched: matching it made the list "
        "look like it held five kinds of thing when it could only hold wakes"
    )
