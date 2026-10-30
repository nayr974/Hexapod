"""Task 112 B.1: `GET /api/overview`, one composite poll for the map's badges.

The Organism View wants one number per domain at a glance. Today that costs a
page seven or eight calls; this is the one call.

The rules this route is built under, each asserted below:
  * every field from a table or state key that EXISTS -- a field with no writer
    is `null` and says why in `absent`, never a stand-in;
  * one query per table at most;
  * read-only, and it never blocks the turn path: the `Semaphore` SHEDS with
    503 rather than queueing;
  * under 50 ms on a seeded store;
  * no text of Ryan's in any field.
"""

from __future__ import annotations

import time

from brain.console import overview_views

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
    assert set(seen) <= {"state", "entities", "runs", "ledger"}, seen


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
    assert quiet["resting_at"] == "2026-09-25T10:00:00.000Z"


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
