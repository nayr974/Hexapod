"""Task 112 B.1: `GET /api/overview`, one composite poll for the map's badges.

The Organism View wants one number per domain at a glance. Today that costs a
page seven or eight calls; this is the one call.

The rules this route is built under, each asserted below:
  * every field from a table or state key that EXISTS -- a field with no writer
    is `null` and says why in `absent`, never a stand-in;
  * one query per table at most (seven tables since brief 649's slice 2, the
    plan's 7.1: the map's new figures are at the foot of this file);
  * read-only, and it never blocks the turn path: the `Semaphore` SHEDS with
    503 rather than queueing;
  * under 50 ms on a seeded store;
  * no text of Ryan's in any field.
"""

from __future__ import annotations

import time
from pathlib import Path

from brain.console import overview_views

from . import test_console_api as _console_api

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

DOMAINS = ("world", "perceive", "feel", "think", "act", "remember", "quiet")


def test_the_shape_is_one_key_per_domain(seeded):
    body = overview_views.overview(seeded)
    for name in DOMAINS:
        assert name in body, name
        assert isinstance(body[name], dict), name
    assert "ts" in body and body["ts"].endswith("Z")
    assert "absent" in body and isinstance(body["absent"], dict)


def test_a_field_with_no_writer_is_null_and_says_why(seeded):
    """The rule that makes the page readable. A badge showing 0 because nobody
    writes the number is WORSE than a badge showing nothing: 0 is a reading."""
    body = overview_views.overview(seeded)

    #: `robot_app` has no writer anywhere in the store, by inspection.
    assert body["act"]["robot_app"] is None
    assert "act.robot_app" in body["absent"]
    assert "no writer" in body["absent"]["act.robot_app"]

    #: And every null in a domain has an entry naming it.
    for domain in DOMAINS:
        for field, value in body[domain].items():
            if value is None:
                assert f"{domain}.{field}" in body["absent"], (
                    f"{domain}.{field} is null with no reason given")


def test_no_text_of_his_reaches_any_field(seeded):
    """The task's hazard. Counts, stamps, labels, lengths -- never his words.
    The seeded store carries 'hello there' on a turn; it must not appear."""
    body = overview_views.overview(seeded)
    blob = repr(body)
    #: The seeded store's own turn texts, checked as whole phrases -- a bare
    #: "hi" matches "this" and "which" and would fail for the wrong reason.
    for phrase in ("hello there", "'hi'", '"hi"'):
        assert phrase not in blob, phrase

    #: A preoccupation is his words. The badge carries whether there is one,
    #: HOW MANY and how old -- never the text and, since task 112 B.5 / D6, not a
    #: length either: a per-concern char count is closer to content than the old
    #: text-blob length was, because `concern` is one sentence of his.
    pre = body["think"]["preoccupation"]
    assert set(pre) == {"present", "n", "age_s"}
    assert "chars" not in pre, "a length of one concern is a fingerprint of it"


def test_it_makes_one_query_per_table_at_most(seeded):
    """A composite poll that fans out into a query per state key would be
    slower than the seven calls it replaces."""
    seen: list[str] = []
    real = seeded.query

    def counting(table, *a, **kw):
        seen.append(table)
        return real(table, *a, **kw)

    seeded.query = counting            # type: ignore[method-assign]
    try:
        overview_views.overview(seeded)
    finally:
        seeded.query = real            # type: ignore[method-assign]

    assert len(seen) == len(set(seen)), f"a table was read twice: {seen}"
    #: BRIEF 649 SLICE 2 added `turns`, `jobs` and `tool_calls`, one read each.
    #: An exact set, not a ceiling: an eighth table is a ruling, and a table
    #: that stops being read is a figure that went null without anyone asking.
    assert set(seen) == {"state", "entities", "runs", "ledger",
                         "turns", "jobs", "tool_calls"}, seen


def test_it_is_under_fifty_milliseconds_on_a_seeded_store(seeded):
    """The bound the brief names, measured rather than asserted. A poll a page
    runs every few seconds has to be cheap or it becomes the load."""
    overview_views.overview(seeded)                  # warm any lazy import
    best = min(_timed(seeded) for _ in range(5))
    #: 313 KEPT THIS WALL CLOCK, WITH ITS HEADROOM MEASURED: 0.058 ms quiet
    #: and 0.321 ms under 24 concurrent memory-bandwidth hogs on gx10-2
    #: 2026-10-30, which is 156x under the ceiling, and the `min` of five takes
    #: the cleanest window. A budget a page's poll must fit, not a cost.
    assert best < 50.0, f"overview took {best:.1f} ms on a seeded store"


def test_no_overview_read_sorts_in_a_temporary_b_tree(seeded):
    """BRIEF 649: THE LIVE STORE'S COST, held where a seeded store cannot show
    it. The 50 ms above is met by a seeded store and missed by gx10-1's: by
    `id`, the perception ledger read sorted all 2,680,517 perception rows to
    take 4,000 (262 ms) and the conversation's turns sorted 38,150 (43 ms),
    every 5 s (`overview_views.LEDGER_ORDER`'s note). A plan is the same on an
    empty table as on a full one, so the test reads the plan of every query
    the route makes, with the conversation named as the route names it."""
    import contextlib

    issued: list[str] = []
    real = seeded.reading

    @contextlib.contextmanager
    def tracing():
        with real() as conn:
            conn.set_trace_callback(issued.append)
            try:
                yield conn
            finally:
                conn.set_trace_callback(None)

    seeded.reading = tracing
    try:
        overview_views.overview(seeded, conversation="reachy", inner="reachy-iv")
    finally:
        seeded.reading = real
    selects = [q for q in issued if q.lstrip().upper().startswith("SELECT")]
    assert len(selects) >= 7, selects
    with seeded.reading() as conn:
        for sql in selects:
            plan = " | ".join(str(r[-1]) for r in conn.execute("EXPLAIN QUERY PLAN " + sql))
            assert "TEMP B-TREE" not in plan, f"{plan}\n  for {sql[:160]}"


def _timed(store) -> float:
    t0 = time.monotonic()
    overview_views.overview(store)
    return (time.monotonic() - t0) * 1000.0


def test_ages_are_never_negative(seeded):
    """A stamp from the future is a clock fault, and 0 would hide it."""
    body = overview_views.overview(seeded, now=0.0)   # everything is "future"
    for domain in DOMAINS:
        for field, value in body[domain].items():
            if field.endswith("_s") and isinstance(value, int | float):
                assert value >= 0.0, f"{domain}.{field} = {value}"


# ------------------------------------------------- the route and its gate


def test_the_route_answers_and_carries_every_domain(client):
    from tests.contract.test_console_api import auth

    r = client.get("/api/overview", headers=auth())
    assert r.status_code == 200
    body = r.json()
    for name in DOMAINS:
        assert name in body


def test_it_needs_the_token_like_every_other_api_route(client):
    assert client.get("/api/overview").status_code in (401, 403)


def test_the_gate_SHEDS_with_503_rather_than_queueing(client, monkeypatch):
    """THE RULE, DRIVEN. The API must never block the turn path, so a second
    concurrent read is told 503 NOW instead of waiting behind the first.

    A queue would be the easy thing to write and the wrong thing: several
    browser tabs polling a composite read would sit in front of the robot's own
    store work. Shedding is the honest answer to "the store is busy".
    """
    from brain.console import api as apimod

    from tests.contract.test_console_api import auth

    #: Hold the gate as a concurrent reader would.
    monkeypatch.setattr(apimod._overview_gate, "locked", lambda: True)

    r = client.get("/api/overview", headers=auth())
    assert r.status_code == 503
    body = r.json()
    blob = repr(body)
    assert "sheds" in blob or "shed" in blob, "it says WHY, not just 503"
    assert "retry_after_s" in blob


def test_the_gate_is_released_so_the_next_poll_succeeds(client):
    """A shed must not latch. The page polls every few seconds and the next one
    has to work."""
    from tests.contract.test_console_api import auth

    for _ in range(3):
        assert client.get("/api/overview", headers=auth()).status_code == 200


def test_an_unreadable_table_is_null_and_never_zero(seeded, monkeypatch):
    """THE BUG THIS FILE'S OWN RULE EXISTS TO PREVENT, committed by the module
    that defines it.

    The first version returned `[]` whether a table was empty or unreadable, so
    a count over a missing table published **0** — a reading — for "unknown".
    A store missing `entities` (an old migration, a partial fixture) is not a
    robot with no objects in the room.
    """
    real = seeded.query

    def refuse(table, *a, **kw):
        if table == "entities":
            raise RuntimeError("no such table")
        return real(table, *a, **kw)

    monkeypatch.setattr(seeded, "query", refuse)
    body = overview_views.overview(seeded)

    assert body["world"]["objects_n"] is None, "0 would be a reading"
    assert body["remember"]["people_n"] is None
    #: `things_n` is gone (task 112 B.5): it read a `thing` kind that no writer
    #: emits and fell through to the object count, a second name for
    #: `world.objects_n`.
    assert "things_n" not in body["remember"]
    assert body["world"]["entities_capped"] is None, (
        "an unread table cannot say whether its scan capped"
    )
    assert "_table.entities" in body["absent"]
    assert "world.objects_n" in body["absent"]
    assert "could not be read" in body["absent"]["world.objects_n"]


# ==========================================================================
# TASK 112 B.5: the mute, which read False while the microphone was muted
# ==========================================================================
#
# THE FIXTURES HERE ARE BUILT BY CALLING THE WRITER. That is the rule this
# defect produced: `act.muted` read `.get("muted")` on a dict, a key no writer
# has ever written, and B.4's mutation audit passed anyway because the mutants
# and the fixtures shared the invented spelling. A hand-written fixture tests
# that the reader agrees with the test author; a fixture built by the writer
# tests that the reader agrees with the ROBOT.


def _switch(store):
    """A real `MuteSwitch`, so the row under test is the row the robot writes."""
    from brain.body.mute import MuteSwitch

    return MuteSwitch(store, broadcast=lambda frame, session=None: 0,
                      writer="test-b5")


def test_a_muted_robot_is_reported_MUTED(seeded):
    """**THE LIVE DEFECT.** Muted since 18:19Z on 2026-09-25 and reported unmuted.

    `state.mute`'s json is the bare boolean (`body/mute.py`), the console's
    `_payload` turned it into `{}`, and `.get("muted")` on that is None, so
    `bool(None)` published False -- confidently, because False is not None and no
    `absent` reason was recorded.
    """
    _switch(seeded).set(True, source="console")

    got = overview_views.overview(seeded)
    assert got["act"]["muted"] is True
    assert got["quiet"]["muted"] is True
    assert "act.muted" not in got["absent"]


def test_an_unmuted_robot_is_reported_unmuted_and_that_is_not_an_absence(seeded):
    """A written `False` is a VALUE. The old reader could not tell it from "no
    row", and both came out as False with `absent` silent either way."""
    _switch(seeded).set(False, source="console")

    got = overview_views.overview(seeded)
    assert got["act"]["muted"] is False
    assert got["quiet"]["muted"] is False
    assert "act.muted" not in got["absent"], (
        "written and unmuted is an answer, not a missing row"
    )


def test_no_row_at_all_is_null_with_its_reason(seeded):
    """And only this case is an absence."""
    got = overview_views.overview(seeded)
    assert got["act"]["muted"] is None
    assert got["absent"]["act.muted"] == "state mute has no row yet"


def test_the_console_and_the_switch_never_disagree(seeded):
    """One spelling, two readers: `muted_from_row` is shared with
    `MuteSwitch.read`, which always had it right. They disagreed for as long as
    there were two expressions."""
    switch = _switch(seeded)
    for value in (True, False, True):
        switch.set(value, source="console")
        assert overview_views.overview(seeded)["act"]["muted"] is switch.read()


# ==========================================================================
# TASK 112 B.5 route 3: the two `quiet` fields, one fixable and one not
# ==========================================================================


def test_resting_comes_from_the_writers_own_key(seeded):
    """**BUILT BY CALLING THE WRITER.** `mind/residents.py` writes
    `{"resting", "ts", "at"}` under `mind.rest_beats`; the console read
    `beats.get("beats")`, a count no writer has ever written, so the field was
    null for ever while the row beside it said plainly whether he was resting.
    """
    from mind.residents import REST_STATE, write_state

    write_state(seeded, REST_STATE,
                {"resting": True, "ts": 1_790_000_000.0,
                 "at": "2026-09-25T10:00:00.000Z"},
                writer="test-b5")

    quiet = overview_views.overview(seeded)["quiet"]
    assert quiet["resting"] is True
    assert quiet["rest_looked_at"] == "2026-09-25T10:00:00.000Z"


def test_a_resting_false_row_is_a_VALUE_and_not_an_absence(seeded):
    from mind.residents import REST_STATE, write_state

    write_state(seeded, REST_STATE,
                {"resting": False, "ts": 1_790_000_000.0,
                 "at": "2026-09-25T10:00:00.000Z"},
                writer="test-b5")

    got = overview_views.overview(seeded)
    assert got["quiet"]["resting"] is False
    assert "quiet.resting" not in got["absent"]


def test_the_writers_row_carries_no_beats_count_at_all(seeded):
    """The assertion that pins the old reader as wrong rather than unlucky."""
    from mind.residents import REST_STATE, write_state

    write_state(seeded, REST_STATE,
                {"resting": True, "ts": 1.0, "at": "2026-09-25T10:00:00.000Z"},
                writer="test-b5")
    row = seeded.get("state", REST_STATE)
    assert "beats" not in (row or {}).get("json", {}), (
        "the console read `beats`; the writer has never emitted such a key"
    )


def test_engagement_is_permanently_null_and_says_what_exists_instead(seeded):
    """No writer ANYWHERE -- checked against `turn/gates.py`, not a row census.

    Engagement is a live float per identity inside the floor gate and is never
    persisted, so there is no row to re-point at and the old `state` string field
    was wrong in shape as well as in key. The slot stays, saying why, which is
    `act.robot_app`'s precedent.
    """
    got = overview_views.overview(seeded)
    assert got["quiet"]["engagement"] is None
    assert "floor gate" in got["absent"]["quiet.engagement"]
    assert "never written" in got["absent"]["quiet.engagement"]


# ==========================================================================
# TASK 112 B.5 group 2: four wrong shapes that published convincing values
# ==========================================================================


def test_drives_are_the_LEVELS_and_not_the_timestamp(seeded):
    """**THIS PUBLISHED `{"ts": <epoch>}`** and served it as the robot's drives.

    The row is `{"ts", "levels", "chronic"}` (`mind_loop/residents.py:583`), so a
    comprehension over the top level kept the only scalar there. Built by calling
    the writer's own `write_state` with its own constant; `residents.need_lane`
    reads `.get("levels")` at :555, which is the check that was available.
    """
    from brain.mind_loop.residents import DRIVES_STATE
    from mind.residents import write_state

    write_state(seeded, DRIVES_STATE,
                {"ts": 1_790_000_000.0,
                 "levels": {"social": 0.62, "restless": 0.11},
                 "chronic": {"social": 0.4}},
                writer="test-b5")

    drives = overview_views.overview(seeded)["feel"]["drives"]
    assert drives == {"social": 0.62, "restless": 0.11}
    assert "ts" not in drives, "the timestamp is not a drive"


def test_an_empty_room_is_ZERO_and_not_a_missing_writer(seeded):
    """`0 or None` is None. An empty room is the commonest state there is, and
    it was served as "state.room_now carries no n_present" -- a reason that was
    false while the row sat there saying nobody is here."""
    from perception.room import ROOM_STATE_KEY

    seeded.set("state", ROOM_STATE_KEY,
               {"json": {"ts": "2026-09-25T10:00:00.000Z", "n_present": 0,
                         "people": 0, "camera_ok": True}},
               writer="test-b5")

    got = overview_views.overview(seeded)
    assert got["world"]["n_present"] == 0
    assert "world.n_present" not in got["absent"]


def test_camera_ok_comes_from_the_row_that_writes_it(seeded):
    """`room.py:670` writes `camera_ok` every tick; the console derived it from
    the ledger's silence and its comment said no writer kept it."""
    from perception.room import ROOM_STATE_KEY

    seeded.set("state", ROOM_STATE_KEY,
               {"json": {"ts": "2026-09-25T10:00:00.000Z", "n_present": 1,
                         "camera_ok": False}},
               writer="test-b5")

    got = overview_views.overview(seeded)
    assert got["world"]["camera_ok"] is False, (
        "the written flag wins; the ledger's silence cannot contradict it"
    )
    assert got["world"]["camera_ok_from"] == "room_now"


def test_the_derivation_survives_only_as_the_no_row_answer(seeded):
    """With no `room_now` row the ledger inference is still better than nothing,
    and it says which it used."""
    got = overview_views.overview(seeded)
    assert got["world"]["camera_ok_from"] != "room_now"


def test_a_capped_entity_scan_says_so(seeded, monkeypatch):
    """A 5,000-row cap read as a count. `entities` is read with no `where` and no
    `order`, so past the cap the number is an arbitrary floor served as a total.
    """
    rows = [{"key": f"obj:x:{i}", "kind": "object"}
            for i in range(overview_views.ENTITY_CAP)]
    real = seeded.query

    def query(table, **kw):
        return rows if table == "entities" else real(table, **kw)

    monkeypatch.setattr(seeded, "query", query)
    got = overview_views.overview(seeded)
    assert got["world"]["entities_capped"] is True
    assert got["world"]["objects_n"] == overview_views.ENTITY_CAP


def test_an_uncapped_scan_says_that_too(seeded):
    #: `entities` is a KEYED table, so `set` and not `append`.
    seeded.set("entities", "obj:mug:1", {"kind": "object"}, writer="t")
    got = overview_views.overview(seeded)
    assert got["world"]["entities_capped"] is False
    assert got["world"]["objects_n"] == 1


# ==========================================================================
# TASK 112 B.5 group 5: five one-spelling fixes, each checked at its writer
# ==========================================================================


def test_the_emotion_is_the_writers_suggested_emotion(seeded):
    """`mood.get("emotion")` is a key no writer emits: `mind/mood.py:587,1227`
    writes `suggested_emotion` (rule 35), so this was null for ever."""
    from mind.residents import write_state

    write_state(seeded, "mind.mood",
                {"valence": 0.2, "arousal": 0.5, "suggested_emotion": "curious"},
                writer="test-b5")

    got = overview_views.overview(seeded)
    assert got["feel"]["emotion"] == "curious"
    assert "feel.emotion" not in got["absent"]


def test_rest_is_the_gates_resting_and_depth(seeded):
    """`rest.get("state")` asked a bool-and-float row for a string. The rest gate
    is "the sole writer of state.rest" and its snapshot is
    `{"resting", "depth", ...}` (`turn/gates.py:811-812`)."""
    #: THE REST GATE'S OWN `save`, which its docstring calls the "sole writer of
    #: state.rest". NOT `mind.residents.write_state`: that prefixes every key
    #: through `state_key`, so it would have written `state.mind.rest` and this
    #: test would have passed against a row the console never reads -- a fixture
    #: agreeing with itself, which is the fault this whole part is about.
    from brain.turn.gates import GateConfig, RestScalar

    gate = RestScalar(GateConfig(), lambda: 1_790_000_000.0)
    gate.save(seeded, writer="test-b5")
    wrote = gate.snapshot()

    feel = overview_views.overview(seeded)["feel"]
    #: THE CONSOLE AGREES WITH THE WRITER, field for field. Asserted against the
    #: gate's own snapshot rather than against numbers I picked, so a rename in
    #: `snapshot()` turns this red -- and `depth` is a read-only property, so
    #: there was nothing to set anyway.
    assert feel["resting"] is wrote["resting"]
    assert feel["rest_depth"] == wrote["depth"]
    assert "rest" not in feel, "the old string field is gone"


def test_route_last_and_intent_last_are_gone_with_one_reason(seeded):
    """`mind.route` has a row and NO `route` field -- its keys are counters and
    `pressure` (`mind/route.py:582-591`) -- and `state.mind.intent` has no writer
    at all: the only `mind.intent` in the tree is a gateway TAG."""
    got = overview_views.overview(seeded)
    assert "route_last" not in got["think"]
    assert "intent_last" not in got["think"]
    reason = got["absent"]["think.route_last"]
    assert "gateway tag" in reason and "/api/mind/route" in reason


def test_the_describe_rate_counts_the_event_that_exists(seeded):
    """`"describe"` is not an event name -- the only `describe` in perception is a
    METHOD on its stages -- so this counted a name that cannot occur and served
    0.0 as a rate. SEV's describe writes `sev_call`."""
    import time as _t

    for _ in range(3):
        seeded.append("ledger", {"source": "perception",
                                 "json": {"event": "sev_call", "ts": _t.time()}},
                      writer="test-b5")

    got = overview_views.overview(seeded)
    assert got["perceive"]["describes_per_min"] is not None
    assert got["perceive"]["describes_per_min"] > 0.0
    assert "describe" not in overview_views.LEDGER_EVENTS


def test_the_preoccupation_badge_reads_the_writers_concerns(seeded):
    """TASK 112 B.5 / D6. **ONE ROW, TWO READERS, AND ROUTE 11 FIXED ONE.**

    The domain page was re-pointed at `concerns[]` and this badge went on reading
    `preocc["text"]`, which no writer emits -- so a LIVE preoccupation read
    `present: False` here while the domain page listed it. Found by gx10-1's
    tally, not by my grep.

    THE DISCRIMINATING ROW IS THE UNTIDY ONE: a row with concerns and NO `text`
    key at all, which is what the writer actually produces. A row carrying both
    would pass under either reader.
    """
    from mind.preoccupation import STATE
    from mind.residents import write_state

    secret = "the thing he keeps coming back to"
    write_state(seeded, STATE, {
        "concerns": [
            {"id": "c1", "concern": secret, "strength": 0.8,
             "born": 1_790_000_000.0, "last": 1_790_000_500.0},
            {"id": "c2", "concern": "another thing", "strength": 0.3,
             "born": 1_790_000_100.0, "last": 1_790_000_900.0},
        ],
    }, writer="test-b6")

    pre = overview_views.overview(seeded, now=1_790_001_000.0)["think"]["preoccupation"]
    assert pre["present"] is True, "a live preoccupation read present: False"
    assert pre["n"] == 2
    #: The age is the FRESHEST `last`, which is the question "is there something
    #: on its mind right now" -- 1_790_000_900 against a now of 1_790_001_000.
    assert pre["age_s"] == 100.0
    assert secret not in repr(pre)


def test_an_empty_concerns_list_is_absent_and_not_present_with_zero(seeded):
    from mind.preoccupation import STATE
    from mind.residents import write_state

    write_state(seeded, STATE, {"concerns": []}, writer="test-b6")
    pre = overview_views.overview(seeded)["think"]["preoccupation"]
    assert pre == {"present": False, "n": 0, "age_s": None}


# ==========================================================================
# BRIEF 649 SLICE 2 (the plan's 7.1): the map's new figures
# ==========================================================================
#
# The map's one poll now serves the figures 649's first slice had each card
# fetch for itself every two minutes. Every arm below seeds its row THROUGH
# ITS WRITER wherever the writer can be called on a store (the rule B.5 left
# this file with), names the writer where it cannot, and takes its clock from
# the row it seeded.

CONTRACT_FILE = Path(__file__).resolve().parents[2] / "docs" / "contracts" / "console-api.md"

#: The conversation's session and the inner life's, as `seeded` spells the
#: first on its rows and as the `app` fixture mounts both
#: (`test_console_api.CONVERSATION_SESSION`, `.PROPOSER_SESSION`; the arm that
#: goes through the route imports those and holds these equal to them).
OURS = "reachy"
ITS_OWN = "reachy-iv"

#: Every field slice 2 added, by domain, and slice 3's four under `perceive`
#: (the day's lines). TRANSCRIBED, not read off the response, for
#: `test_console_api.py`'s reason: a test that reads the list it is checking
#: asserts nothing.
#:
#: SLICE 6 (the plan's 7.9) ADDS THIRTEEN, the figures its cards name on the
#: map, each from a `state` row the one read already makes by exact key.
SLICE_6_FIELDS = {
    "world": ("seen_phrases_n",),
    "feel": ("tastes_n", "interests_n", "vitals_n", "vitals_degraded_n"),
    "think": ("rituals_n", "ritual_given_age_s", "activity", "activity_age_s",
              "forecasts_open_n", "surprise_age_s"),
    "remember": ("note_waiting", "note_things"),
}
#: 739: the two predict figures, null since predict was retired.
RETIRED_FIELDS = ("forecasts_open_n", "surprise_age_s")
NEW_FIELDS = {
    "world": ("named_n", "unnamed_n", "arrived_age_s", "left_age_s", "music_playing",
              "attentive_n", "scene_activity", "interruptible", "scene_age_s",
              *SLICE_6_FIELDS["world"]),
    "perceive": ("heard_age_s",
                 "taken_today", "overheard_today", "heard_today", "heard_capped"),
    "feel": ("rest_need", "rest_sleep", "rest_deep", "rest_cause", "trend", "opinions_n",
             *SLICE_6_FIELDS["feel"],
             #: BRIEF 705: each row's age and STALE mark, the need, its samples.
             "appraisal_age_s", "appraisal_stale", "need_age_s", "need_stale",
             "connection", "presence_samples_n",
             #: BRIEF 706: the rhythm's age, STALE mark, days and samples.
             "rhythm_age_s", "rhythm_stale", "rhythm_days_n", "rhythm_samples_n"),
    "think": ("agenda_n", "agenda_superseded_n", "agenda_want", "thought_age_s",
              "thought_trigger", "noticed_n", "noticed_day", "goals_n", "beliefs_n",
              "intentions_n", "questions_n", "last_pass_state", "last_pass_age_s",
              *SLICE_6_FIELDS["think"]),
    "act": ("gaze_who", "gaze_policy", "head_gap_deg", "pose_age_s", "body_app",
            "body_status_age_s", "head_moving_ticks", "head_clamped_ticks", "speaking",
            "spoke_age_s", "last_turn_age_s", "replies_attempted", "replies_heard",
            "replies_capped", "tool_calls_today", "tool_errors_today", "tool_calls_capped"),
    "remember": ("night_date", "night_steps", "night_ok", "night_failed",
                 *SLICE_6_FIELDS["remember"]),
}

#: The new fields that COUNT THE ROWS OF A TABLE THAT ANSWERED. On a store
#: with nothing in it they are zero and that is a reading: the table was read
#: and held no such row. Every other new field is `null` there, with its reason.
COUNTED_ON_AN_EMPTY_STORE = {
    "replies_attempted": 0, "replies_heard": 0, "replies_capped": False,
    "tool_calls_today": 0, "tool_errors_today": 0, "tool_calls_capped": False,
    "taken_today": 0, "overheard_today": 0, "heard_today": 0, "heard_capped": False,
}


def _clock(store, table: str) -> float:
    """The newest `table` row's own stamp, as an epoch: the arm's clock."""
    row = store.query(table, order="id desc", limit=1)[0]
    at = overview_views._epoch(row["ts"])
    assert at is not None
    return at


def test_an_empty_store_serves_every_new_field_as_null_with_its_reason(store):
    """NOTHING SEEDED, NOTHING INVENTED. `store` is the bare fixture: migrated,
    one day boundary, no row of any faculty. Every new figure is `null` and
    says why, except the ones that count rows of a table that answered."""
    body = overview_views.overview(store, conversation=OURS, inner=ITS_OWN)
    for domain, fields in NEW_FIELDS.items():
        for field in fields:
            assert field in body[domain], f"{domain}.{field} is not served"
            if field in COUNTED_ON_AN_EMPTY_STORE:
                assert body[domain][field] == COUNTED_ON_AN_EMPTY_STORE[field], field
                assert body[domain][field] is not None
                continue
            assert body[domain][field] is None, (
                f"{domain}.{field} = {body[domain][field]!r} with nothing seeded")
            reason = body["absent"].get(f"{domain}.{field}")
            assert isinstance(reason, str) and len(reason) > 20, (
                f"{domain}.{field} is null and does not say why")


def test_the_additions_removed_and_renamed_nothing(seeded):
    """ADDITIVE ONLY. The fields B.5 and task 228 left are all still served
    by name, and each domain serves those and this file's new ones and no
    field besides."""
    body = overview_views.overview(seeded)
    was = {
        "world": {"camera_ok", "camera_ok_from", "room_age_s", "n_present", "objects_n",
                  "entities_capped", "gist_age_s"},
        "perceive": {"faults", "sev_last_s", "describes_per_min"},
        "feel": {"valence", "arousal", "emotion", "drives", "resting", "rest_depth"},
        "think": {"preoccupation", "rhythm_cell"},
        "act": {"runs_today", "last_run_state", "muted", "robot_app"},
        "remember": {"becoming_date", "episodes_n", "people_n"},
        "quiet": {"engagement", "resting", "rest_looked_at", "muted", "addressing",
                  "addressed_by", "overheard_since_open"},
    }
    #: THE ONE RENAME (brief 649 slice 5): `quiet.resting_at` was never since
    #: when, so it is served under what it is and the old name says why.
    assert "resting_at" not in body["quiet"]
    assert "rest_looked_at" in body["absent"]["quiet.resting_at"]
    for domain, fields in was.items():
        assert fields <= set(body[domain]), fields - set(body[domain])
        assert set(body[domain]) == fields | set(NEW_FIELDS.get(domain, ())), (
            f"{domain} serves a field this file does not name")
    assert {"ts", "absent", "window_s"} <= set(body)


def test_every_new_state_key_is_its_writers_own_constant():
    """THE WHITELIST IS THE QUERY, so a key spelled wrong there is a figure
    that is null for ever with a reason that is false (task 228's line in
    `STATE_KEYS` says how that has happened twice). Each new key is held equal
    to the constant its writer writes under."""
    import datetime as _dt

    from brain.console import domain_views, mind_views
    from brain.mind_loop import activities, inner_life, subconscious
    from brain.row_keys import (
        BODY_POSE_STATE_KEY,
        MIND_INNER_LIFE_STATE_KEY,
        PERSON_ENTER,
        PERSON_LEAVE,
    )
    from brain.social import rows as social_rows
    from brain.turn.gates import REST_STATE_KEY

    from mind import (
        agenda,
        correspond,
        interests,
        music,
        nightly,
        predict,
        rituals,
        seen_activity,
        soma,
        taste,
    )

    keys = set(overview_views.STATE_KEYS)
    assert len(keys) == len(overview_views.STATE_KEYS), "a key is read twice"
    for constant in (social_rows.SCENE_STATE, agenda.STATE, inner_life.STATE,
                     MIND_INNER_LIFE_STATE_KEY, subconscious.STATE, music.MUSIC_STATE,
                     BODY_POSE_STATE_KEY, REST_STATE_KEY,
                     #: SLICE 6: the nine rows behind its cards' figures.
                     soma.STATE, taste.STATE, interests.STATE, rituals.STATE,
                     activities.STATE, correspond.STATE,
                     seen_activity.LEDGER_STATE, seen_activity.DAY_STATE):
        assert constant in keys, f"{constant} is not in the one state read"
    #: 739: predict is retired; its row is no longer read for the map.
    assert predict.STATE not in keys
    for stage, pairs in overview_views.DOMAIN_COUNTS.items():
        for domain, field in pairs:
            spec = domain_views.MIND_DOMAINS[domain]
            assert spec["key"] in keys, (stage, domain)
            assert not spec.get("scan"), f"{domain} is a prefix scan, not a row"
            assert field in NEW_FIELDS[stage]
    assert {PERSON_ENTER, PERSON_LEAVE} <= set(overview_views.LEDGER_EVENTS)
    #: The stamps' prefix is the one the writer builds its keys with.
    assert nightly.stamp_name("x", _dt.date(2026, 1, 1)).startswith(mind_views.NIGHTLY_PREFIX)


def test_every_new_field_is_in_the_contract():
    """The contract gains every new field with its source and its null reason
    (`docs/contracts/console-api.md`, "The map's figures")."""
    text = CONTRACT_FILE.read_text(encoding="utf-8")
    section = text.split("### The map's figures (brief 649 slice 2)", 1)
    assert len(section) == 2, "the contract has no section for slice 2's fields"
    table = section[1].split("\n## ", 1)[0]
    for domain, fields in NEW_FIELDS.items():
        for field in fields:
            assert f"`{domain}.{field}`" in table, f"{domain}.{field} is not in the contract"


def test_slice_6s_figures_are_their_own_pages_counts_and_carry_no_word(store):
    """ONE EXPRESSION, TWO ROUTES, for slice 6's nine figures: each is what
    `/api/mind/domain/{name}` serves on that faculty's card (its `total` or a
    field of its `summary`), read off the row this poll already holds, through
    rows the faculties' own writers wrote. The poll makes no query for them
    and carries none of the sentences those rows hold."""
    import json

    from brain.console import domain_views

    from .test_console_faculties import WORDS, seed_activity, seed_all

    now = time.time()
    seed_all(store, now)
    queries: list[str] = []
    real = store.query

    def counted(table, *a, **k):
        queries.append(table)
        return real(table, *a, **k)

    store.query = counted
    try:
        got = overview_views.overview(store, now=now, conversation=OURS, inner=ITS_OWN)
    finally:
        del store.query
    assert sorted(queries) == sorted(set(queries)), f"a table is read twice: {queries}"

    def page(name):
        return domain_views.mind_domain(store, name, now=now)

    assert got["feel"]["tastes_n"] == page("taste")["total"] == 3
    assert got["feel"]["interests_n"] == page("interests")["total"] == 2
    assert got["think"]["rituals_n"] == page("rituals")["total"] == 2
    from mind.vitals import VITALS

    soma = page("soma")["summary"]
    #: As many vitals as the faculty has (`mind.vitals.VITALS`: 656 took it
    #: from five to nine), one of them degraded by the seed.
    assert (got["feel"]["vitals_n"], got["feel"]["vitals_degraded_n"]) == (
        soma["n"], len(soma["degraded"])) == (len(VITALS), 1)
    assert got["think"]["ritual_given_age_s"] == page("rituals")["summary"]["last_honored_age_s"]
    doing = page("activity")["summary"]
    assert got["think"]["activity"] == doing["activity"] == "watch"
    assert got["think"]["activity_age_s"] == doing["since_age_s"]
    #: 739: predict is retired, so its two figures are null with that reason
    #: even with its row in the store (its page still reads the row).
    assert page("predict")["summary"]["open_n"] == 1
    for field in ("forecasts_open_n", "surprise_age_s"):
        assert got["think"][field] is None
        assert "retired" in got["absent"][f"think.{field}"]
    note = page("correspond")["summary"]
    assert got["remember"]["note_waiting"] is note["waiting"] is True
    assert got["remember"]["note_things"] == note["things"] == 4
    assert got["world"]["seen_phrases_n"] == page("seen_activity")["summary"]["phrases"] == 3
    for domain, fields in SLICE_6_FIELDS.items():
        for field in fields:
            if field in RETIRED_FIELDS:
                continue
            assert f"{domain}.{field}" not in got["absent"], field
    text = json.dumps(got)
    for word in WORDS:
        assert word not in text, f"the poll carries {word!r}"

    #: NOTHING IN FORCE IS A READING, not a null: the word is "" and the row
    #: says since when; null is kept for a store where no row was written.
    seed_activity(store, now + 1000.0, stopped=True)
    later = overview_views.overview(store, now=now + 1000.0)
    assert later["think"]["activity"] == "" and "think.activity" not in later["absent"]
    assert abs(later["think"]["activity_age_s"] - 300.0) < 0.5


def test_a_faculty_row_in_a_shape_nobody_wrote_costs_its_figure_alone(seeded):
    """A row a summary cannot read is a null with its reason, never the poll:
    every other figure is still served."""
    from mind.common import write_state

    for key in ("mind.soma", "mind.rituals", "mind.activity", "mind.predict",
                "mind.correspond", "mind.seen_activity", "mind.taste", "mind.interests"):
        write_state(seeded, key, {"vitals": [1], "rituals": "x", "last": 3, "open": {"a": 1},
                                  "activities": [1], "targets": 5, "interests": "x",
                                  "things": "x", "text": 1}, writer="test-649")
    got = overview_views.overview(seeded)
    for domain, fields in SLICE_6_FIELDS.items():
        for field in fields:
            assert field in got[domain], field
    assert got["act"]["runs_today"] is not None and got["feel"]["vitals_n"] is None
    assert "feel.vitals_n" in got["absent"]


# ---- the fault: a pass turned Act red ------------------------------------


def test_act_last_run_state_is_the_conversations_run_and_never_a_pass(seeded):
    """**THE FAULT.** `act.last_run_state` was `runs[0]`, the newest row of ANY
    session, so an errored pass of the robot's own thinking -- a run on the
    inner life's session -- turned the Act stage red, and a bench session's
    did too. Seeded: the conversation's run ended FINAL, then a pass ERRORED.

    SEEN TO FAIL on the pre-fix module (it takes no session, and its
    `runs[0]` is the pass's ERROR).
    """
    seeded.append("runs", {"run_id": "pass-1", "session_id": ITS_OWN, "state": "ERROR"},
                  writer="test-649")
    now = _clock(seeded, "runs") + 20.0

    body = overview_views.overview(seeded, now=now, conversation=OURS, inner=ITS_OWN)
    assert body["act"]["last_run_state"] == "FINAL", "a pass's state reached Act"
    assert body["think"]["last_pass_state"] == "ERROR"
    assert body["think"]["last_pass_age_s"] == 20.0
    assert "think.last_pass_state" not in body["absent"]

    #: And a bench session's run is not the conversation's either, nor a pass.
    seeded.append("runs", {"run_id": "bench-1", "session_id": "bench-649", "state": "ABORTED"},
                  writer="test-649")
    body = overview_views.overview(seeded, conversation=OURS, inner=ITS_OWN)
    assert body["act"]["last_run_state"] == "FINAL"
    assert body["think"]["last_pass_state"] == "ERROR", "a bench run is not a pass"


def test_no_run_of_the_conversation_is_null_and_says_whose_the_rows_are(store):
    """Rows exist and none is the conversation's: `null`, and the reason is
    not "no runs rows yet", which would be false."""
    store.append("runs", {"run_id": "pass-1", "session_id": ITS_OWN, "state": "FINAL"},
                 writer="test-649")
    body = overview_views.overview(store, conversation=OURS, inner=ITS_OWN)
    assert body["act"]["last_run_state"] is None
    assert "another session" in body["absent"]["act.last_run_state"]
    assert body["think"]["last_pass_state"] == "FINAL"


def test_a_brain_with_no_mind_has_no_pass_and_says_so(seeded):
    """`inner` unnamed is a brain with no mind (`ConsoleAPI.proposer_session`
    is `None` there): nothing can be called a pass, and no row is guessed at."""
    body = overview_views.overview(seeded, conversation=OURS, inner=None)
    assert body["think"]["last_pass_state"] is None
    assert "no inner-life session" in body["absent"]["think.last_pass_state"]
    assert body["act"]["last_run_state"] == "FINAL"


def test_a_caller_that_names_only_the_inner_session_still_leaves_passes_out(seeded):
    """The unscoped reading `overview`'s docstring describes: every session's
    rows, less the inner life's when that one is named."""
    seeded.append("runs", {"run_id": "pass-1", "session_id": ITS_OWN, "state": "ERROR"},
                  writer="test-649")
    assert overview_views.overview(seeded, inner=ITS_OWN)["act"]["last_run_state"] == "FINAL"
    #: Named nothing at all: the newest row of any session, as before 649.
    assert overview_views.overview(seeded)["act"]["last_run_state"] == "ERROR"


def test_the_route_names_both_sessions_to_the_read(client, seeded):
    """THE WIRING. The route hands the read the two names the console was
    mounted with, so the fix above is what a page is served and not only what
    a direct call can ask for. The body's status is in memory and the stub
    brain holds none, so that reading says so rather than being left out."""
    from tests.contract.test_console_api import CONVERSATION_SESSION, PROPOSER_SESSION, auth

    assert (CONVERSATION_SESSION, PROPOSER_SESSION) == (OURS, ITS_OWN)
    seeded.append("runs", {"run_id": "pass-1", "session_id": PROPOSER_SESSION,
                           "state": "ERROR"}, writer="test-649")
    #: And the newest run of all is a bench session's: a route that named
    #: only the inner session (the unscoped reading) would serve its ABORTED.
    seeded.append("runs", {"run_id": "bench-1", "session_id": "bench-649",
                           "state": "ABORTED"}, writer="test-649")
    body = client.get("/api/overview", headers=auth()).json()
    assert body["act"]["last_run_state"] == "FINAL"
    assert body["think"]["last_pass_state"] == "ERROR"
    assert body["act"]["body_app"] is None
    assert "no body telemetry" in body["absent"]["act.body_app"]
    for domain, fields in NEW_FIELDS.items():
        assert set(fields) <= set(body[domain]), domain


def test_the_route_takes_no_parameter_and_ignores_one(client, seeded):
    """No new input type came with the new fields: the sessions are the
    mount's own and cannot be asked for, so there is nothing to validate and
    nothing a query string can widen. The newest run is an errored PASS, so a
    route that read every session (before 649), or one a query string could
    widen to every session, answers ERROR here and fails."""
    from tests.contract.test_console_api import PROPOSER_SESSION, auth

    seeded.append("runs", {"run_id": "pass-1", "session_id": PROPOSER_SESSION,
                           "state": "ERROR"}, writer="test-649")
    plain = client.get("/api/overview", headers=auth()).json()
    for query in ("session=all", f"session={PROPOSER_SESSION}",
                  f"conversation={PROPOSER_SESSION}&inner=x"):
        asked = client.get(f"/api/overview?{query}", headers=auth())
        assert asked.status_code == 200, query
        assert asked.json()["act"]["last_run_state"] == "FINAL", query
    assert plain["act"]["last_run_state"] == "FINAL"


# ---- world ----------------------------------------------------------------


def test_named_and_unnamed_are_the_rooms_own_two_counts(seeded):
    """`perception/room.py` writes `people` (how many it can name) and
    `unknowns` beside `n_present`. A zero is a count."""
    from perception.room import ROOM_STATE_KEY

    seeded.set("state", ROOM_STATE_KEY,
               {"json": {"ts": "2026-09-25T10:00:00.000Z", "n_present": 2, "people": 2,
                         "unknowns": 0, "camera_ok": True}},
               writer="test-649")
    got = overview_views.overview(seeded)
    assert (got["world"]["named_n"], got["world"]["unnamed_n"]) == (2, 0)
    assert "world.unnamed_n" not in got["absent"], "nobody unnamed is a reading"


def test_the_last_arrival_and_departure_are_perceptions_own_rows(seeded):
    """`person.enter` and `person.leave`, under the `perception` source the
    one ledger read already takes. The same event under ANOTHER source is not
    perception's and moves nothing."""
    from brain.row_keys import PERSON_ENTER, PERSON_LEAVE

    seeded.append("ledger", {"source": "perception",
                             "json": {"event": PERSON_ENTER, "key": "anon:1"}},
                  writer="test-649")
    arrived = _clock(seeded, "ledger")
    seeded.append("ledger", {"source": "perception",
                             "json": {"event": PERSON_LEAVE, "key": "anon:1"}},
                  writer="test-649")
    left = _clock(seeded, "ledger")
    seeded.append("ledger", {"source": "gateway", "json": {"event": PERSON_ENTER}},
                  writer="test-649")

    now = _clock(seeded, "ledger") + 30.0
    world = overview_views.overview(seeded, now=now)["world"]
    assert world["left_age_s"] == round(now - left, 1)
    assert world["arrived_age_s"] == round(now - arrived, 1)


def test_music_playing_is_the_scrobblers_own_reading(seeded):
    """**BUILT BY CALLING THE WRITER**, and read by the writer's own reader
    (`mind.music.playing`) on the row the route already holds. No row is
    `null`; a row whose newest check is not `playing` is False, a reading."""
    from mind import music

    assert overview_views.overview(seeded)["world"]["music_playing"] is None

    music.scrobble(seeded, {"state": "playing", "title": "a title", "artist": "an artist",
                            "zone": "Office"}, 1_790_000_000.0)
    got = overview_views.overview(seeded)
    assert got["world"]["music_playing"] is True
    assert music.playing(seeded) is not None, "the reader the route borrows agrees"
    assert "a title" not in repr(got), "the track is not a badge"

    music.scrobble(seeded, {"state": "stopped"}, 1_790_000_060.0)
    got = overview_views.overview(seeded)
    assert got["world"]["music_playing"] is False
    assert music.playing(seeded) is None
    assert "world.music_playing" not in got["absent"]


def _scene(seeded, *, speaking: bool = False, attentive=(True, False)):
    """A `social.scene` row through `brain/social/scene.py`'s own builders."""
    from brain.social import rows as social_rows
    from brain.social import scene

    people = [
        scene.scene_person(who=f"anon:{index}", identity=social_rows.IDENTITY_ANON,
                           since_s=5.0, bearing_deg=None, attentive=flag,
                           attentive_since_s=None, absence_before_s=None)
        for index, flag in enumerate(attentive)
    ]
    row = scene.scene_row(
        people=people,
        conversation=scene.conversation_block(
            runs_in_flight=0, speaking=speaking, onset_busy=False,
            since_last_turn_end_s=2.0, muted=False),
        ts="2026-09-25T10:00:00.000Z", activity="typing",
        interruptible=social_rows.INTERRUPTIBLE_OCCUPIED)
    seeded.set("state", social_rows.SCENE_STATE, {"json": row}, writer="test-649")
    return row


def test_the_social_scene_is_read_as_its_writer_builds_it(seeded):
    """Who is attentive is a COUNT of `people[].attentive`; the activity and
    whether he can be interrupted pass through as the scene carries them; the
    age is the row's own `ts`, which is when the scene last moved."""
    from brain.social import rows as social_rows

    row = _scene(seeded)
    at = overview_views._epoch(row["ts"])
    got = overview_views.overview(seeded, now=at + 12.0)
    world = got["world"]
    assert world["attentive_n"] == 1
    assert world["scene_activity"] == "typing"
    assert world["interruptible"] == social_rows.INTERRUPTIBLE_OCCUPIED
    assert world["scene_age_s"] == 12.0
    assert got["act"]["speaking"] is False
    assert "act.speaking" not in got["absent"], "not speaking is a reading"

    _scene(seeded, speaking=True, attentive=())
    got = overview_views.overview(seeded)
    assert got["act"]["speaking"] is True
    assert got["world"]["attentive_n"] == 0, "an empty room attends nothing: 0, not null"


# ---- perceive -------------------------------------------------------------


def test_last_heard_is_a_line_it_heard_and_not_one_typed_to_it(seeded):
    """The seeded store's one user turn came by voice. A typed message after
    it is not HEARD and does not move the figure, and another session's voice
    turn is not the conversation's; a line it overheard and left is heard,
    and does move it."""
    voice = seeded.query("turns", order="id asc", limit=1)[0]
    assert (voice["role"], voice["source"]) == ("user", "voice")
    seeded.append("turns", {"session_id": OURS, "turn_seq": 3, "role": "user",
                            "text": "typed", "source": "web"}, writer="test-649")
    seeded.append("turns", {"session_id": "bench-649", "turn_seq": 1, "role": "user",
                            "text": "bench", "source": "voice"}, writer="test-649")
    now = _clock(seeded, "turns") + 40.0
    body = overview_views.overview(seeded, now=now, conversation=OURS, inner=ITS_OWN)
    assert body["perceive"]["heard_age_s"] == round(
        now - overview_views._epoch(voice["ts"]), 1)

    seeded.append("turns", {"session_id": OURS, "turn_seq": 4, "role": "user",
                            "text": "overheard", "source": "overheard"}, writer="test-649")
    now = _clock(seeded, "turns") + 7.0
    body = overview_views.overview(seeded, now=now, conversation=OURS, inner=ITS_OWN)
    assert body["perceive"]["heard_age_s"] == 7.0
    assert set(overview_views.HEARD_SOURCES) == {"voice", "overheard"}


def _line(seeded, seq: int, source: str, *, session: str = OURS, role: str = "user") -> None:
    seeded.append("turns", {"session_id": session, "turn_seq": seq, "role": role,
                            "text": f"line {seq}", "source": source}, writer="test-649-s3")


def test_the_days_lines_are_counted_from_the_one_turns_read(seeded):
    """BRIEF 649 SLICE 3. Today's lines, from the `turns` read slice 2 already
    makes: taken is a `voice` turn of his, overheard a line it heard and kept
    without answering, heard the two together. A typed message, another
    session's line and its own reply are none of them. The day is the rows'
    own (UTC), so a day later the same rows count for nothing."""
    for seq, source in enumerate(("voice", "voice", "overheard", "web"), start=10):
        _line(seeded, seq, source)
    _line(seeded, 20, "voice", session="bench-649")
    _line(seeded, 21, "voice", session=ITS_OWN)
    _reply(seeded, 22, "spoken")
    now = _clock(seeded, "turns")
    perceive = overview_views.overview(seeded, now=now, conversation=OURS,
                                       inner=ITS_OWN)["perceive"]
    #: The seeded store's own first turn came by voice, and is today's.
    assert perceive["taken_today"] == 3
    assert perceive["overheard_today"] == 1
    assert perceive["heard_today"] == 4
    assert perceive["heard_capped"] is False

    tomorrow = overview_views.overview(seeded, now=now + 86400.0, conversation=OURS,
                                       inner=ITS_OWN)
    assert tomorrow["perceive"]["heard_today"] == 0, "yesterday's lines counted as today's"
    assert tomorrow["perceive"]["taken_today"] == 0
    assert "perceive.heard_today" not in tomorrow["absent"], "a zero is a reading"


def test_a_day_of_lines_past_the_turn_cap_is_a_floor_and_says_so(seeded, monkeypatch):
    """The same rule as `act.replies_capped`, on the same read."""
    monkeypatch.setattr(overview_views, "TURN_CAP", 3)
    for seq in range(10, 15):
        _line(seeded, seq, "overheard")
    perceive = overview_views.overview(seeded, now=_clock(seeded, "turns"),
                                       conversation=OURS, inner=ITS_OWN)["perceive"]
    assert perceive["heard_capped"] is True
    assert perceive["overheard_today"] == 3, "the newest three, which is the floor"


def test_unreadable_turns_leave_the_days_lines_null_and_never_zero(seeded, monkeypatch):
    """A count over a table that did not read is `null` with the reason."""
    real = seeded.query

    def refuse(table, *a, **kw):
        if table == "turns":
            raise RuntimeError("the turns table is gone")
        return real(table, *a, **kw)

    monkeypatch.setattr(seeded, "query", refuse)
    body = overview_views.overview(seeded, conversation=OURS, inner=ITS_OWN)
    for field in ("taken_today", "overheard_today", "heard_today", "heard_capped"):
        assert body["perceive"][field] is None, field
        assert "turns" in body["absent"][f"perceive.{field}"], field


# ---- feel -----------------------------------------------------------------


def test_the_rest_of_the_rest_row_is_the_gates_own_snapshot(seeded):
    """**BUILT BY THE REST GATE'S OWN `save`**, as `rest_depth`'s arm above is.
    A gate that has never flipped names no cause, which is `null` with that
    reason and not an empty string."""
    from brain.turn.gates import GateConfig, RestScalar

    gate = RestScalar(GateConfig(), lambda: 1_790_000_000.0)
    gate.save(seeded, writer="test-649")
    wrote = gate.snapshot()

    got = overview_views.overview(seeded)
    feel = got["feel"]
    assert feel["rest_need"] == wrote["need"]
    assert feel["rest_sleep"] == wrote["sleep"]
    assert feel["rest_deep"] is False and gate.deep is False
    assert feel["rest_cause"] is None
    assert "no flip" in got["absent"]["feel.rest_cause"]


def test_a_deep_sleep_is_the_gates_own_deep_and_carries_its_cause(seeded):
    """`rest_deep` is `RestScalar.deep` on the stored row -- the night's sleep
    against a doze -- so a page needs no threshold of its own. The gate is
    put under the resting line and its own property is the expectation."""
    from brain.turn.gates import REST_CAUSE_DECAY, REST_DEEP_AT, GateConfig, RestScalar

    gate = RestScalar(GateConfig(), lambda: 1_790_000_000.0)
    gate.resting, gate.w, gate.flip_cause = True, 0.0, REST_CAUSE_DECAY
    assert gate.deep and gate.sleep_depth >= REST_DEEP_AT
    gate.save(seeded, writer="test-649")

    feel = overview_views.overview(seeded)["feel"]
    assert feel["rest_deep"] is True
    assert feel["rest_sleep"] == gate.snapshot()["sleep"]
    assert feel["rest_cause"] == REST_CAUSE_DECAY

    #: A doze: resting, and not that far under the line.
    gate.w = gate.config.rest_rest_at * (1.0 - REST_DEEP_AT / 2.0)
    assert gate.resting and not gate.deep
    gate.save(seeded, writer="test-649")
    feel = overview_views.overview(seeded)["feel"]
    assert feel["resting"] is True and feel["rest_deep"] is False


def test_the_trend_is_the_minds_own_word_for_it(seeded):
    """`mind.mood.trend`, through the same `summary` `/api/mind/affect` serves,
    so the map and the Affect page are one expression. A mood with no fast
    layer has NO trend, which is the mind's `""` and a reading, not a null."""
    from mind.residents import write_state

    from mind import mood

    now = 1_790_000_010.0
    row = {"valence": 0.1, "arousal": 0.3, "fast_valence": 0.3, "fast_arousal": 0.0,
           "fast_last": {"at": now - 5.0, "dv": 0.2, "da": 0.0}}
    write_state(seeded, mood.STATE, row, writer="test-649")
    got = overview_views.overview(seeded, now=now)
    assert got["feel"]["trend"] == mood.summary(row, now)["trend"] == mood.TREND_BRIGHT

    write_state(seeded, mood.STATE, {"valence": 0.1, "arousal": 0.3}, writer="test-649")
    got = overview_views.overview(seeded, now=now)
    assert got["feel"]["trend"] == ""
    assert "feel.trend" not in got["absent"]


def test_the_kinds_of_thought_are_counted_as_their_own_pages_count_them(seeded):
    """ONE EXPRESSION, TWO ROUTES. Each count is `/api/mind/domain/{name}`'s
    `total` for the same row (`domain_views.domain_population`), with the
    shapes the writers use: `opinions` and `belief` are dicts keyed by id,
    `goals` has a second container, `intentions` is a list."""
    from brain.console import domain_views
    from mind.residents import write_state

    rows = {
        "opinions": {"opinions": {"a": {"text": "one"}, "b": {"text": "two"}}},
        "goals": {"goals": [{"title": "g1", "status": "active"}],
                  "archived": [{"title": "g0", "status": "done"},
                               {"title": "g-1", "status": "dropped"}]},
        "belief": {"beliefs": {}},
        "intentions": {"intentions": [{"do": "x"}, {"do": "y"}, {"do": "z"}]},
    }
    for name, payload in rows.items():
        write_state(seeded, domain_views.MIND_DOMAINS[name]["key"], payload,
                    writer="test-649")

    got = overview_views.overview(seeded)
    served = {"opinions": got["feel"]["opinions_n"], "goals": got["think"]["goals_n"],
              "belief": got["think"]["beliefs_n"],
              "intentions": got["think"]["intentions_n"]}
    assert served == {"opinions": 2, "goals": 3, "belief": 0, "intentions": 3}
    for name, n in served.items():
        assert n == domain_views.mind_domain(seeded, name)["total"], name
    assert "think.beliefs_n" not in got["absent"], "an empty container holds 0, a reading"

    #: A row with no container at all is NOT zero.
    write_state(seeded, domain_views.MIND_DOMAINS["belief"]["key"], {"ts": 1.0},
                writer="test-649")
    got = overview_views.overview(seeded)
    assert got["think"]["beliefs_n"] is None
    assert "beliefs" in got["absent"]["think.beliefs_n"]
    assert domain_views.domain_population("curiosity", {"items": [1, 2]}) is None, (
        "a scan-served domain's items are not on its row")


# ---- think ----------------------------------------------------------------


def test_the_agenda_is_counted_and_priced_by_the_agendas_own_functions(seeded):
    """**BUILT BY CALLING THE WRITER** (`agenda.add`, `agenda.save`). `n` is
    `agenda.count`; `want` is the top of `agenda.by_want`'s order; a raw item
    marked superseded is counted apart and never the strongest. And no
    subject of an item is in the response."""
    from mind import agenda

    now = 1_790_000_000.0
    state = agenda.load(seeded, now=now)
    agenda.add(state, agenda.Item(subject="the plain one", origin="intention"), now=now)
    agenda.add(state, agenda.Item(subject="the strong one", origin="intention",
                                  value_asked=20.0), now=now)
    agenda.add(state, agenda.Item(subject="the loud raw one", origin="intention",
                                  value_asked=29.0), now=now)
    loud = next(r for r in state["items"] if "loud" in r["subject"])
    loud[agenda.SUPERSEDED_FIELD] = agenda.SUPERSEDED_NO_TOPIC
    assert agenda.save(seeded, state)

    got = overview_views.overview(seeded, now=now + 60.0)
    think = got["think"]
    assert think["agenda_n"] == agenda.count(state) == 3
    assert think["agenda_superseded_n"] == 1
    live = [r for r in state["items"] if not r.get(agenda.SUPERSEDED_FIELD)]
    top = agenda.by_want(state, live, now=now + 60.0)[0]
    assert think["agenda_want"] == round(
        float(agenda.from_row(top).value)
        * agenda.cooling_factor(state, top, now=now + 60.0), 3) == 20.0
    for word in ("plain one", "strong one", "loud raw"):
        assert word not in repr(got)


def test_an_agenda_with_nothing_on_it_counts_zero_and_wants_nothing(seeded):
    from mind import agenda

    assert agenda.save(seeded, agenda.load(seeded, now=1_790_000_000.0))
    got = overview_views.overview(seeded)
    assert got["think"]["agenda_n"] == 0
    assert "think.agenda_n" not in got["absent"]
    assert got["think"]["agenda_want"] is None
    assert "no strongest want" in got["absent"]["think.agenda_want"]


def test_its_last_thought_is_an_age_and_a_trigger_and_never_the_thought(seeded):
    """**BUILT BY CALLING THE WRITER** (`inner_life.note_thought`), which
    writes `last_thought` only for a pass that closed with a line. The line
    is the robot's own words and is not a badge."""
    from brain.mind_loop import inner_life

    words = "what it thought to itself"
    wrote = inner_life.note_thought(seeded, words, trigger="conversation_ended",
                                    now=1_790_000_000.0)
    assert wrote and wrote["text"] == words

    got = overview_views.overview(seeded, now=1_790_000_090.0)
    assert got["think"]["thought_age_s"] == 90.0
    assert got["think"]["thought_trigger"] == "conversation_ended"
    assert words not in repr(got)


def test_what_it_noticed_is_counted_with_the_day_it_was_counted_on(seeded):
    """The faculty keeps `today: {day, counts}` on its row
    (`Subconscious.apply`); a pass that noticed NOTHING is a count of its own
    and is left out, as the Noticed card leaves it out. THE ROW IS HAND-BUILT
    in the writer's shape with the writer's own constants: `apply` needs a
    model's reply to run, which a store fixture cannot give it."""
    from brain.mind_loop import subconscious
    from mind.residents import write_state

    write_state(seeded, subconscious.STATE,
                {"today": {"day": "2026-09-21",
                           "counts": {subconscious.KIND_NOTICE: 3, subconscious.KIND_FEEL: 1,
                                      subconscious.KIND_NOTHING: 9}},
                 "last_pass_ts": 1_790_000_000.0, "stream": []},
                writer="test-649")
    think = overview_views.overview(seeded)["think"]
    assert think["noticed_n"] == 4
    assert think["noticed_day"] == "2026-09-21", "the count travels with its day"


def test_the_questions_for_him_have_no_source_this_route_can_read(seeded):
    """Permanently `null`, with the reason: `act.robot_app`'s precedent. Not a
    zero, which would say he has been asked nothing. SLICE 4 built the plan's
    7.10 as a route of its own (`/api/mind/questions`: the curiosity rows are
    a second query on `state`, which this route does not make), and the
    reason names it; the map's figure is fed by that route's card."""
    got = overview_views.overview(seeded)
    assert got["think"]["questions_n"] is None
    reason = got["absent"]["think.questions_n"]
    assert "curiosity" in reason and "7.10" in reason
    assert "/api/mind/questions" in reason


# ---- act ------------------------------------------------------------------


def _pose(seeded, **over):
    """A `body_pose` row through `brain/body/telemetry.py:body_pose_row`."""
    from brain.body.telemetry import body_pose_row
    from brain.row_keys import BODY_POSE_STATE_KEY

    fields = dict(yaw_deg=10.0, pitch_deg=0.0, moving=False, ts=None,
                  received_at=1_790_000_000.0, seq=1, who="id:Ryan", policy="follow",
                  who_at=1_789_999_999.0, measured_yaw_deg=22.5, measured_pitch_deg=1.0,
                  measured_ts=None, measured_age_ms=40.0)
    fields.update(over)
    seeded.set("state", BODY_POSE_STATE_KEY, {"json": body_pose_row(**fields)},
               writer="test-649")


def test_who_the_head_looks_at_and_how_far_it_is_from_where_it_was_sent(seeded):
    """**BUILT BY THE POSE ROW'S OWN BUILDER.** The gap is measured minus
    sent, in degrees of yaw, the page's own subtraction; the age is from the
    brain's own receive stamp."""
    _pose(seeded)
    act = overview_views.overview(seeded, now=1_790_000_004.0)["act"]
    assert act["gaze_who"] == "id:Ryan"
    assert act["gaze_policy"] == "follow"
    assert act["head_gap_deg"] == 12.5
    assert act["pose_age_s"] == 4.0


def test_a_head_nobody_commands_and_nobody_measured_says_so(seeded):
    """The builder writes `who` and the measured four as None when there is
    no command and no measurement; each is `null` here with THAT reason, and
    the gap is never computed against a zero."""
    _pose(seeded, who=None, policy=None, who_at=None, measured_yaw_deg=None,
          measured_pitch_deg=None, measured_age_ms=None)
    got = overview_views.overview(seeded)
    assert got["act"]["gaze_who"] is None
    assert "nothing is commanding" in got["absent"]["act.gaze_who"]
    assert got["act"]["head_gap_deg"] is None
    assert "no measured head" in got["absent"]["act.head_gap_deg"]


def test_the_bodys_app_comes_from_its_status_frames_in_memory(seeded):
    """**BUILT BY THE TELEMETRY'S OWN `note_status`.** The app's version and
    the age of its last status frame are held in memory and in no store row,
    so the route copies them (`body_status`) and hands them to the read. The
    three absences are three different reasons."""
    from types import SimpleNamespace

    from brain.body.telemetry import BodyTelemetry

    #: Not handed at all: a direct call, a script.
    got = overview_views.overview(seeded)
    assert got["act"]["body_app"] is None
    assert "handed no body status" in got["absent"]["act.body_app"]

    #: A brain with no telemetry.
    none = overview_views.body_status(SimpleNamespace())
    got = overview_views.overview(seeded, body=none)
    assert "no body telemetry" in got["absent"]["act.body_status_age_s"]

    #: Telemetry, and no status frame yet.
    telemetry = BodyTelemetry(seeded, clock=lambda: 1_790_000_010.0)
    brain = SimpleNamespace(body_telemetry=telemetry)
    got = overview_views.overview(seeded, body=overview_views.body_status(brain))
    assert got["act"]["body_app"] is None
    assert "no status frame" in got["absent"]["act.body_app"]

    #: A frame, with the head-speed budget's two counters.
    telemetry.note_status(
        {"app_version": "0.8.27",
         "motion_detail": {"head_speed": {"moving_ticks": 2000, "clamped_ticks": 31}}},
        now=1_790_000_007.0)
    got = overview_views.overview(seeded, body=overview_views.body_status(brain))
    act = got["act"]
    assert act["body_app"] == "0.8.27"
    assert act["body_status_age_s"] == 3.0
    assert (act["head_moving_ticks"], act["head_clamped_ticks"]) == (2000, 31)
    assert act["body_app"] == telemetry.motion_detail()["app_version"]
    #: The old field is still there, still null, still says why.
    assert act["robot_app"] is None and "no writer" in got["absent"]["act.robot_app"]

    #: A body that reports no budget: the app is known, the counters are not.
    telemetry.note_status({"app_version": "0.8.6"}, now=1_790_000_009.0)
    got = overview_views.overview(seeded, body=overview_views.body_status(brain))
    assert got["act"]["body_app"] == "0.8.6"
    assert got["act"]["head_moving_ticks"] is None
    assert "head-speed budget" in got["absent"]["act.head_moving_ticks"]


def _reply(seeded, seq: int, outcome, *, session: str = OURS) -> None:
    seeded.append("turns", {"session_id": session, "turn_seq": seq, "role": "assistant",
                            "text": f"reply {seq}", "run_id": f"run-{seq}",
                            "speech_outcome": outcome}, writer="test-649")


def test_the_days_replies_are_the_speech_pages_own_counts(seeded):
    """ONE RULE, TWO ROUTES (`mind_views.reply_counts`): attempted is every
    reply that was not `silent`, heard is `spoken` or `cut`. The inner life's
    replies are not the conversation's and are not counted."""
    from brain.console import mind_views

    for seq, outcome in enumerate(("spoken", "cut", "cancelled", "silent", None), start=10):
        _reply(seeded, seq, outcome)
    _reply(seeded, 30, "spoken", session=ITS_OWN)
    day = seeded.query("turns", order="id desc", limit=1)[0]["ts"][:10]
    now = _clock(seeded, "turns")

    act = overview_views.overview(seeded, now=now, conversation=OURS, inner=ITS_OWN)["act"]
    totals = mind_views.speech(seeded, date=day, session=OURS)["totals"]
    assert (act["replies_attempted"], act["replies_heard"]) == (3, 2)
    assert act["replies_attempted"] == totals["attempted"]
    assert act["replies_heard"] == totals["heard"]
    assert act["replies_capped"] is False
    assert mind_views.reply_counts("cut") == (True, True)
    assert mind_views.reply_counts("silent") == (False, False)
    assert mind_views.reply_counts(None) == (False, False)


def test_last_spoke_is_the_newest_reply_that_was_heard_at_all(seeded):
    """A reply that was cancelled before any audio was not spoken; the newest
    turn of any kind is its own figure beside it."""
    _reply(seeded, 10, "spoken")
    spoke = _clock(seeded, "turns")
    _reply(seeded, 11, "cancelled")
    last = _clock(seeded, "turns")
    act = overview_views.overview(seeded, now=last + 50.0, conversation=OURS,
                                  inner=ITS_OWN)["act"]
    assert act["spoke_age_s"] == round(last + 50.0 - spoke, 1)
    assert act["last_turn_age_s"] == 50.0


def test_a_day_past_the_turn_cap_says_its_counts_are_a_floor(seeded, monkeypatch):
    """The read takes the newest `TURN_CAP` turns. When the oldest of them is
    still today's, today runs past the read and the counts are a floor."""
    monkeypatch.setattr(overview_views, "TURN_CAP", 3)
    for seq in range(10, 14):
        _reply(seeded, seq, "spoken")
    act = overview_views.overview(seeded, now=_clock(seeded, "turns"),
                                  conversation=OURS, inner=ITS_OWN)["act"]
    assert act["replies_capped"] is True
    assert act["replies_heard"] == 3, "the newest three, which is the floor"


def test_tool_calls_today_are_counted_with_their_failures(seeded, monkeypatch):
    """`tool_calls` rows of the day (UTC), and how many carry an `error`.
    Past the cap both counts are floors and the flag says so."""
    for index, error in enumerate((None, "timeout", None)):
        seeded.append("tool_calls", {"run_id": "run-1", "name": f"tool_{index}",
                                     "ms": 5, "error": error}, writer="test-649")
    now = _clock(seeded, "tool_calls")
    act = overview_views.overview(seeded, now=now)["act"]
    assert (act["tool_calls_today"], act["tool_errors_today"]) == (3, 1)
    assert act["tool_calls_capped"] is False

    #: Tomorrow, none of them is today's.
    assert overview_views.overview(seeded, now=now + 86400.0)["act"]["tool_calls_today"] == 0

    monkeypatch.setattr(overview_views, "TOOL_CAP", 2)
    act = overview_views.overview(seeded, now=now)["act"]
    assert act["tool_calls_capped"] is True and act["tool_calls_today"] == 2


def test_an_unreadable_new_table_is_null_and_never_zero(seeded, monkeypatch):
    """The module's own rule, for the three tables slice 2 added: a count over
    a table that did not read is `null` with the table's reason, never 0."""
    real = seeded.query

    def refuse(table, *a, **kw):
        if table in ("turns", "jobs", "tool_calls"):
            raise RuntimeError("no such table")
        return real(table, *a, **kw)

    monkeypatch.setattr(seeded, "query", refuse)
    body = overview_views.overview(seeded, conversation=OURS, inner=ITS_OWN)
    for domain, field in (("act", "replies_attempted"), ("act", "replies_heard"),
                          ("act", "replies_capped"), ("act", "tool_calls_today"),
                          ("act", "tool_errors_today"), ("act", "tool_calls_capped"),
                          ("act", "spoke_age_s"), ("perceive", "heard_age_s"),
                          ("remember", "night_steps")):
        assert body[domain][field] is None, f"{domain}.{field} read as a number"
        assert "could not be read" in body["absent"][f"{domain}.{field}"], field
    #: What the other tables answered is untouched.
    assert body["act"]["last_run_state"] == "FINAL"


# ---- remember -------------------------------------------------------------


def _stamps(seeded, day, statuses) -> None:
    """One night's stamps under the writer's own keys and status words."""
    from mind import nightly

    for index, state in enumerate(statuses):
        seeded.set("jobs", nightly.stamp_name(f"faculty_{index}", day),
                   {"last_status": nightly.STATUS[state], "schedule": "01:45-04:00"},
                   writer="test-649")


def test_last_night_is_the_newest_nights_stamps_by_the_writers_own_words(seeded):
    """The newest TARGET date among the stamps, its steps, and how many ended
    in the one word the resume guard accepts or in one of the three that mean
    it did not do its job. A deferred step is neither. The seeded store's
    ordinary job (`digest`) and a weekly stamp are not a night's steps."""
    import datetime as _dt

    from mind import nightly

    _stamps(seeded, _dt.date(2026, 1, 1), (nightly.DONE, nightly.DONE))
    _stamps(seeded, _dt.date(2026, 1, 2),
            (nightly.DONE, nightly.DONE, nightly.FAILED, nightly.TIMEOUT,
             nightly.ABANDONED, nightly.DEFERRED))
    seeded.set("jobs", nightly.stamp_name("reflect", _dt.date(2026, 1, 9), cadence="weekly"),
               {"last_status": nightly.STATUS[nightly.DONE]}, writer="test-649")

    remember = overview_views.overview(seeded)["remember"]
    assert remember["night_date"] == "2026-01-02"
    assert remember["night_steps"] == 6
    assert remember["night_ok"] == 2
    assert remember["night_failed"] == 3


def test_a_night_with_nothing_failed_reads_zero_failed_and_not_null(seeded):
    import datetime as _dt

    from mind import nightly

    _stamps(seeded, _dt.date(2026, 1, 1), (nightly.DONE, nightly.DONE, nightly.DONE))
    got = overview_views.overview(seeded)
    assert got["remember"]["night_failed"] == 0
    assert got["remember"]["night_ok"] == got["remember"]["night_steps"] == 3
    assert "remember.night_failed" not in got["absent"]


def test_the_phrase_count_is_bounded_on_the_poll(seeded, monkeypatch):
    """BRIEF 649 SLICE 6: `world.seen_phrases_n` walks the whole phrase table,
    which only grows, on a poll that runs every 5 s. Past the cap it is null
    with its reason, never a count of the part it read."""
    from mind.residents import write_state

    write_state(seeded, "mind.seen_activity",
                {"v": 1, "activities": {f"p{i}": {"n": 1} for i in range(4)}},
                writer="test-649")
    monkeypatch.setattr(overview_views, "SEEN_PHRASES_CAP", 3)
    body = overview_views.overview(seeded)
    assert body["world"]["seen_phrases_n"] is None
    assert "more than 3 activities" in body["absent"]["world.seen_phrases_n"]
