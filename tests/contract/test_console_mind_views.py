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

from . import test_console_api as _console_api

# The fixture chain (`store`, `hub`, `app`, `client`, `seeded`, `systemctl`)
# comes from `conftest.py`, which re-exports `test_console_api.py`'s. Only the
# `auth()` helper is imported here.
from .test_console_api import auth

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
    #: BRIEF 269 STEP 1: this seeded `{"rows": [...]}` with `writer="test"` --
    #: the READER's spelling, which no writer of this row has ever used. The
    #: two assertions below therefore passed while the live page rendered
    #: three empty tables. The member now comes from the writer's own
    #: constant; `tests/contract/test_269_the_console_reads_the_writers_key.py`
    #: builds the row by calling `add_durable` outright.
    from mind.route import DURABLE_MEMBER
    from mind.route import DURABLE_STATE as DURABLE_INTENT_STATE
    write_state(store, DURABLE_INTENT_STATE, {DURABLE_MEMBER: [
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


# ------------------------- task 191: the inner life's passes, collapsed -----
#
# RYAN-DECISIONS 75, verbatim: "the inner voice should be visible elsewhere in
# the console for review, or maybe in the chat but a minimized by default that
# could be expanded." These are the view that feeds the chat: the three renders
# the brief asks for (empty / passes only / mixed), the collapsed line's counts
# against the row's own, the default-collapsed state, and the row shapes that
# are NOT passes.
#
# EVERY ROW IS WRITTEN THROUGH ITS REAL WRITER. The turns go through
# `Store.append`, which is what the turn path calls and what fires the view
# hook; the ledger rows go through `InnerLife._row`, the faculty's own method,
# so the `$.effects` nesting, the `if v` filter and the `source='route'` CHECK
# constraint are all exercised rather than imagined. A hand-built ledger dict
# would have let me keep the mistake this view's docstring records -- reading
# `$.NOTE` and getting a clean zero off a row that has one.
#
# EVERY STRING IS SYNTHESISED. These tests are about a privacy boundary and
# must not themselves carry a real row's words.

IV_SESSION = "reachy-iv"
HIS_SESSION = "reachy"


class _StubMind:
    """The two attributes `InnerLife.__init__` reads. Nothing else is needed:
    `_row` takes the store, the clock and a `Trigger`."""

    def __init__(self, store, clock) -> None:
        self.store = store
        self.now = clock
        self.config = None


def _iv(store):
    from brain.mind_loop.inner_life import InnerLife

    return InnerLife(_StubMind(store, lambda: _seed_ts()))


def _pass_rows(store, *, run_id: str, trigger_kind: str, why: str, counts: dict,
               state: str = "FINAL", ms: int = 1234, seq: int = 1,
               session: str = IV_SESSION) -> None:
    """One PASS as the robot writes it: two turns and one ledger row.

    The frame line is the `user` row and the pass's output is the `assistant`
    row -- both the robot's own words, never his (brief 191, "What").
    """
    from brain.mind_loop.inner_life import Trigger

    #: `source` IS NULL, which is what the faculty really writes: all 410
    #: `reachy-iv` turns on gx10-1 (2026-10-16) have a NULL `source`, and
    #: `turns.source`'s CHECK constraint does not admit `inner_life` anyway.
    #: It is also why the chat's `ROBOT_SOURCES` list (`iv_proposal`,
    #: `iv_proposal_deliver`) never matched a PASS turn and the frame line
    #: read as "you" -- which is the thing 191 replaces with a labelled entry.
    store.append("turns", {
        "session_id": session, "turn_seq": seq, "role": "user", "run_id": run_id,
        "text": f"a synthesised frame {seq}"}, writer="test-191")
    store.append("turns", {
        "session_id": session, "turn_seq": seq + 1, "role": "assistant",
        "run_id": run_id, "text": f"a synthesised thought {seq}"}, writer="test-191")
    _iv(store)._row(Trigger(trigger_kind, why, ""), now=_seed_ts(),
                    run_id=run_id, state=state, counts=counts, ms=ms)


def test_the_inner_life_view_renders_on_an_empty_store_task_191(store) -> None:
    """RENDER 1 OF 3: NO PASSES. The first thing anyone does is open this on a
    box that has never run one, and the entry list must be EMPTY rather than
    carrying a placeholder: the page draws the "nothing yet" line itself, and a
    placeholder counted as a row is a row that can be expanded into nothing.
    """
    body = mind_views.inner_life(store, session=IV_SESSION)
    assert body["count"] == 0
    assert body["passes"] == []
    assert body["turns_read"] == 0
    assert body["with_row"] == 0 and body["without_row"] == 0
    assert body["missing"] == ["turns"], "a section that could not be read says so"
    # The DEFAULT survives an empty answer: a page that read `collapsed` off a
    # store with no passes must not learn "expanded" from it.
    assert body["collapsed"] is True


def test_the_inner_life_view_renders_a_store_of_passes_only_task_191(store) -> None:
    """RENDER 2 OF 3: PASSES AND NOTHING ELSE, and the brief's own example line.

    `"inner life, conversation ended: 1 note, 1 feeling, 1 question"` is the
    line the brief names, built from the row's counts and from nothing else.
    """
    _pass_rows(store, run_id="iv-a", trigger_kind="conversation_ended",
               why="the conversation ended",
               counts={"NOTE": 1, "FEEL": 1, "WONDER": 1}, seq=1)
    body = mind_views.inner_life(store, session=IV_SESSION)
    assert body["count"] == 1
    entry = body["passes"][0]
    assert entry["line"] == "inner life, conversation ended: 1 note, 1 feeling, 1 question"
    assert entry["run_id"] == "iv-a"
    assert entry["trigger"] == "conversation_ended"
    assert entry["why"] == "the conversation ended"
    assert entry["state"] == "FINAL" and entry["ms"] == 1234
    assert [t["role"] for t in entry["turns"]] == ["user", "assistant"], \
        "the frame line first, the output second: the order they happened in"
    assert body["with_row"] == 1 and body["without_row"] == 0
    assert body["missing"] == []


def test_the_inner_life_view_renders_a_mixed_store_task_191(store) -> None:
    """RENDER 3 OF 3: his conversation AND the passes in one store.

    The view reads ONE session, so his turns are not in the answer at all --
    and the control is that they exist: a store where nothing of his was
    written would give the same empty reading from a broken filter.
    """
    for seq in (1, 2, 3):
        store.append("turns", {
            "session_id": HIS_SESSION, "turn_seq": seq,
            "role": "user" if seq == 1 else "assistant",
            "text": f"a synthesised line {seq}"}, writer="test-191")
    _pass_rows(store, run_id="iv-b", trigger_kind="briefing",
               why="the briefing filled", counts={"WONDER": 2}, seq=10)

    assert store.query("turns", where={"session_id": HIS_SESSION}), \
        "the control: his turns ARE in this store"
    body = mind_views.inner_life(store, session=IV_SESSION)
    assert body["count"] == 1
    assert {r["session_id"] for e in body["passes"] for r in e["turns"]} == {IV_SESSION}
    assert body["passes"][0]["line"] == "inner life, the briefing filled: 2 questions"


def test_the_collapsed_lines_counts_are_the_rows_counts_task_191(store) -> None:
    """THE LINE IS THE ROW, never a guess, and the row is read where the counts
    actually live.

    **`$.effects`, NOT THE TOP LEVEL.** `inner_life.py:1099-1101` collapses the
    whole `counts` dict into that one key, so a reader asking for `$.NOTE` gets
    a clean ZERO off a row that has one -- I made exactly that mistake building
    this view. The assertion is the row's own payload against the entry's
    `effects`, read out of the store rather than out of the fixture's dict.
    """
    counts = {"NOTE": 2, "FEEL": 1, "IDEA": 1, "dropped": 1}
    _pass_rows(store, run_id="iv-c", trigger_kind="conversation_ended",
               why="the conversation ended", counts=counts, seq=20)

    rows = [r["json"] for r in store.query("ledger", where={"source": "route"})
            if (r.get("json") or {}).get("event") == "mind.inner_life"]
    assert len(rows) == 1
    written = rows[0]
    assert "NOTE" not in written, "the counts are NOT top-level keys"
    assert written["effects"] == counts, "they are inside `$.effects`"

    entry = mind_views.inner_life(store, session=IV_SESSION)["passes"][0]
    assert entry["effects"] == written["effects"]
    assert entry["line"] == (
        "inner life, conversation ended: 2 notes, 1 feeling, 1 idea, 1 dropped line")


def test_a_pass_with_no_effects_says_so_and_does_not_imply_a_fault_task_191(
    store,
) -> None:
    """MOST PASSES WRITE NOTHING DOWN AND THAT IS NOT A BUG.

    Measured on gx10-1, 2026-10-16: `$.effects` is present on 225 of 225 rows
    and non-empty on 30. So "no effects" is the common reading and the line
    must state it plainly -- not as an error, and not as the same words as a
    pass whose row is MISSING, which is a different fact.
    """
    _pass_rows(store, run_id="iv-d", trigger_kind="conversation_ended",
               why="the conversation ended", counts={}, seq=30)
    entry = mind_views.inner_life(store, session=IV_SESSION)["passes"][0]
    assert entry["line"] == "inner life, conversation ended: no effects"
    assert entry["effects"] == {}, "the row says none; this is not an absent row"


def test_a_pass_with_no_ledger_row_reads_not_recorded_task_191(store) -> None:
    """ABSENT IS NOT ZERO. 205 `reachy-iv` turn pairs on gx10-1 and 76 pass
    rows (2026-10-16), so most of the history the chat will show has no row
    behind it -- the faculty started writing one later. Those entries say
    "not recorded" and name no trigger: a view that guessed one would be
    inventing the record it exists to show, and `effects: null` is what lets a
    reader tell the two apart at all.
    """
    store.append("turns", {
        "session_id": IV_SESSION, "turn_seq": 1, "role": "user", "run_id": "iv-old",
        "text": "a synthesised frame"}, writer="test-191")
    store.append("turns", {
        "session_id": IV_SESSION, "turn_seq": 2, "role": "assistant",
        "run_id": "iv-old", "text": "a synthesised thought"}, writer="test-191")

    body = mind_views.inner_life(store, session=IV_SESSION)
    entry = body["passes"][0]
    assert entry["line"] == "inner life · not recorded"
    assert entry["effects"] is None and entry["drops"] is None
    assert entry["trigger"] is None
    assert body["without_row"] == 1 and body["with_row"] == 0


def test_a_capped_row_is_not_rendered_as_a_pass_task_191(store) -> None:
    """**A CAP IS NOT A THOUGHT.** 149 of the 225 rows on gx10-1 carry
    `$.capped` (116 `passes`, 33 `cleared`) and none carries a `run_id`.

    And the trigger COLLIDED: until 197 (2026-10-16) `_cap_cleared` filed its
    row as a hardcoded `Trigger(TRIGGER_QUIET, "the cap cleared", "")`, so all
    33 `quiet_pressure` rows in that store are cap bookkeeping and ZERO of the
    76 passes carry that trigger. A view that labelled by trigger would print
    "a quiet stretch" for a cap clearing. `_is_pass` is positive -- `run_id`
    present -- so neither row shape can reach a line.

    **THE SPELLING THIS TEST WRITES IS THE HISTORICAL ONE, DELIBERATELY.** 197
    gave the cap clear its own name (`TRIGGER_CAP_CLEARED`,
    `inner_life.py:1028-1029`) and the cut date is 2026-10-16, so the 33 rows
    already in the store still carry `quiet_pressure` and are still what this
    view will be asked to render. The refusal must hold for both spellings,
    and it is structural -- no `run_id` -- so it does.

    The CONTROL is the real pass written beside them: it renders, so this is a
    predicate and not a view that refuses everything.
    """
    from brain.mind_loop.inner_life import TRIGGER_QUIET, Trigger

    faculty = _iv(store)
    faculty._row(Trigger(TRIGGER_QUIET, "the cap cleared", ""), now=_seed_ts(),
                 capped="cleared", ticks=50, for_s=3240.0)
    faculty._row(Trigger("conversation_ended", "the conversation ended", ""),
                 now=_seed_ts(), capped="passes")
    #: **THE DISCRIMINATING ROW, and the first version of this test did not
    #: have it.** An ADMISSION row (`inner_life.py:1045`, a tick the gateway
    #: refused) has no `run_id` AND no `capped`, so a NEGATIVE predicate --
    #: "render it unless it says `capped`" -- renders it as a pass while a
    #: positive one refuses it. With only the two capped rows above, both
    #: predicates give the same answer and the mutant survived: I ran it,
    #: `_is_pass` rewritten as `row.get("capped") is None` passed all twelve
    #: of these, and this row is what catches it.
    #:
    #: There are ZERO admission rows in gx10-1's 225 (2026-10-16), which is
    #: why it has to be written by hand here and why that is worth saying: the
    #: branch is live code with no production instance yet, exactly like
    #: `test_a_dead_mark_name_is_not_marked` above.
    faculty._row(Trigger("conversation_ended", "the conversation ended", ""),
                 now=_seed_ts(), admission="a synthesised refusal")
    _pass_rows(store, run_id="iv-e", trigger_kind="conversation_ended",
               why="the conversation ended", counts={"NOTE": 1}, seq=40)

    ledger = [r["json"] for r in store.query("ledger", where={"source": "route"})]
    assert len(ledger) == 4, "the control: all four rows ARE in the store"
    assert sum(1 for r in ledger if r.get("capped") is None) == 2, (
        "two rows carry no `capped`: the pass and the admission refusal, which "
        "is what makes a negative predicate wrong")
    body = mind_views.inner_life(store, session=IV_SESSION)
    assert body["count"] == 1, body["passes"]
    assert body["passes"][0]["run_id"] == "iv-e"
    assert "quiet" not in body["passes"][0]["line"]

    #: **AND THE CASE `_is_pass` ITSELF IS FOR.** The three rows above are
    #: refused by the SQL, not by the predicate: `_inner_life_rows_sql` asks
    #: for `$.run_id IN (<the turns' run ids>)`, so a row with no `run_id`
    #: never reaches Python. I ran the mutant again after adding the admission
    #: row and it STILL passed, which is the second half of the same lesson --
    #: a guard is only tested by a row that reaches it.
    #:
    #: A `capped` row carrying a run_id this view is already rendering DOES
    #: reach it. Nothing writes that shape today (116 `capped: passes` rows on
    #: gx10-1, none with a `run_id`), and the belt is there for the day
    #: something does: a refusal must not render as a thought.
    faculty._row(Trigger("conversation_ended", "the conversation ended", ""),
                 now=_seed_ts(), run_id="iv-e", capped="passes")
    again = mind_views.inner_life(store, session=IV_SESSION)
    assert again["count"] == 1
    assert again["passes"][0]["effects"] == {"NOTE": 1}, (
        "the capped row shadowed the pass it shares a run_id with")


def test_is_pass_is_a_positive_predicate_over_every_row_shape_task_191() -> None:
    """THE CLASS, ENUMERATED, over the five shapes `InnerLife._row` writes.

    One call site writes each, and every one of them is NAMED below by the
    keyword set its call site passes: a BLOCKED firing (`inner_life.py:995`),
    a CAP refusal (`capped: passes`, `:1007`), a cap CLEAR (`capped:
    cleared`, `:1028`), an ADMISSION refusal (`:1045`) and a PASS (`run_id`,
    state, counts, `:1063`). FOUR OF THE FIVE ARE NOT PASSES.

    **THE DENOMINATOR IS THE CLASS AND NOT THE NUMBER.** This test read
    `len(sites) == 4` until 2026-10-16 and a `== 5` would have been a number
    the next task bumps without reading anything -- it passes while meaning
    nothing. A sixth shape now fails this test by PRINTING ITS OWN KEYWORDS
    and its line, which says what was added, and a keyword renamed on one of
    the five fails it the same way, so a shape cannot reach his chat as a
    thought without someone saying here what `_is_pass` does with it.

    **THE FIFTH SHAPE IS 197's** (gx10-2, `8320883c` step 2, 2026-10-16): a
    blocked firing used to write NOTHING, so the ledger could not tell "the
    trigger never fired" from "it fired and was blocked", and the reason is
    folded to a closed kind by `block_kind` (`inner_life.py:936`) because one
    of them embeds a number.

    It is the most dangerous row this predicate has been handed, and the
    `_pass_line` assertion below is why: it carries a REAL `trigger` and the
    empty `effects` dict `_row` seeds on EVERY row (`inner_life.py:1097`), so
    if it ever reached the renderer it would draw "inner life, conversation
    ended: no effects" -- the very line
    `test_a_pass_with_no_effects_says_so_and_does_not_imply_a_fault_task_191`
    asserts for a LEGITIMATE pass that thought nothing. The two are
    indistinguishable downstream; `run_id` is the only thing that separates
    them, which is the whole reason this predicate is positive and not a
    `capped` test. (Measured here 2026-10-16 against the real writer's
    payload: the blocked row's keys are `at`, `blocked`, `effects`, `event`,
    `trigger`, `why` -- no `run_id`, no `capped`.)
    """
    import ast
    from pathlib import Path as _Path

    from brain.mind_loop import inner_life as _iv_mod

    #: A row's SHAPE is the keyword set its call site passes, so the
    #: enumeration is read off the writer rather than described in prose.
    #: `trigger` is positional at every site and `now` is on every one.
    #: **TWO SHAPES FROM 202, NOT FIVE** (gx10-2, 2026-10-16, the same day the
    #: five were enumerated). RYAN-DECISIONS 83 took the inner life's five
    #: hard doors away and `run()` became the arming tick, so the three
    #: refusal shapes left with the refusals they recorded: the blocked
    #: firing with `_blocked`, and both cap shapes with `PASSES_PER_HOUR`.
    #: Resting, speaking and a run in flight are the social gate's refusals
    #: now, and "it was wanted and held, by which term" is read off the
    #: `social.initiate` occasion rows -- bounded by scene changes rather than
    #: by a 60 s poll, which is the ~384-rows-a-night exposure closed at its
    #: source instead of deduped.
    #:
    #: THE ENUMERATION IS KEPT AND SHRUNK rather than replaced by a count,
    #: because its construction is the point: a shape that APPEARS prints its
    #: own keywords and line, and a keyword RENAMED on either survivor fails
    #: the same way. Both survivors end a tick that spent a submit, which is
    #: their own rate limit and the reason neither needs the per-episode guard
    #: the departed three had to have.
    #: **TWO MORE FROM 220** (gx10-2, 2026-10-17), and this test is what found
    #: them: both were written, the suite was green on every file 220 touched,
    #: and this AST census in a file 220 never opened printed their lines and
    #: keyword sets. That is the enumeration doing exactly the job its own
    #: docstring claims.
    #:
    #: A DECLINE is a `_row` shape and reaches the same renderer: the ended
    #: trigger fired, the 214 span held no turn of his, so the pass was not
    #: taken and the arming was spent (`inner_life.DECLINE_NO_TURN_OF_HIS`).
    #: It carries a REAL `trigger` and the empty `effects` dict `_row` seeds,
    #: which is 197's blocked row exactly -- so it would draw "inner life,
    #: conversation ended: no effects" if it reached the line, and `run_id` is
    #: again the only thing that separates it from a legitimate pass that
    #: thought nothing. Refused below.
    #:
    #: AN ARMING is a different row ENTIRELY and is named here because the
    #: census matches any call whose name ends `_row`, which is the right
    #: breadth: `ended_arming_row` is a pure builder for
    #: `mind.inner_life.armed`, its own event name, written at the false-to-true
    #: edge with the four clause values. It is doubly out of this view's reach
    #: -- `_inner_life_rows_sql` filters `$.event = LEDGER_EVENT` AND
    #: `$.run_id IN (...)`, and it has neither -- but it is enumerated rather
    #: than excluded, because an exception list is how the next shape gets in.
    #: **THREE MORE KEYWORDS ON THE PASS, FROM 258** (gx10-2, 2026-10-23), and
    #: this census is what caught them: the suite was green on every file 258
    #: touched and the red came from here, in a file 258 never opened. The
    #: pass's budget stopped being a constant -- a quiet room buys
    #: `MAX_TOOL_CALLS_RESEARCH` calls and `PASS_TIMEOUT_RESEARCH_S` seconds
    #: -- so the row carries what it ran with (`research`, `max_tool_calls`,
    #: `timeout_s`), because step 4 reads it for a week and "tool calls per
    #: pass went up" is unattributable without the ceiling beside it.
    #:
    #: **WHAT `_is_pass` DOES WITH IT: nothing new, and that is the
    #: assertion.** The predicate is positive on `run_id` and the three
    #: additions are a ceiling, a deadline and a boolean -- none of them a
    #: run, none of them able to turn a non-pass into a pass. The two arms
    #: below drive it: the shape with the new keys IS a pass, and a decline
    #: carrying the same three (which `_row`'s `**extra` would happily write)
    #: is still NOT one.
    #: **ONE MORE KEYWORD ON THE PASS, FROM 330** (gx10-2, 2026-10-30), and
    #: this census is what caught it: the suite was green on every file 330
    #: touched and the red came from here, in a file 330 never opened -- first
    #: as a `TypeError` on a `**{...}` spread this walk cannot read (the
    #: keyword's `arg` is None), then, once the caller spelled it, as the
    #: shape printing its own line. The pass's closing THOUGHT line is on the
    #: row as `gist` when the model wrote one (decision 128), and `_row` drops
    #: it when it did not -- so the ROW has the key or has nothing, while the
    #: CALL always names it. Both directions are driven below.
    #: **ONE MORE KEYWORD ON BOTH SHAPES THAT FOLLOW A LOOK, FROM 342**
    #: (gx10-2, 2026-10-31). The look is taken before the engine is asked, so
    #: the admission refusal carries `eyes` as well as the pass: a look that
    #: happened on a pass the engine then refused is still a look. `eyes` is
    #: a dict of four booleans-and-a-key -- never a run -- so `_is_pass` is
    #: unchanged by it, driven below.
    #: **AND `spoke_instead`, FROM 465** (gx10-2, 2026-11-12): a boolean on
    #: the pass, True when it wrote no grammar line. Not a run: `_is_pass` is
    #: unchanged by it.
    shapes = {
        "an admission refusal": {"now", "admission", "discharged", "eyes"},
        "a pass": {"now", "run_id", "state", "counts", "ms", "malformed",
                   "discharged", "research", "max_tool_calls", "timeout_s",
                   "gist", "eyes", "spoke_instead"},
        "a decline: the ended trigger over a conversation of the robot's own":
            {"now", "declined", "discharged"},
        "an arming, which is not a `_row` row at all": {"now"},
        #: **BRIEF 481 (4): THE MULL'S OWN ROW**, `inner_life.mull_row`, a pure
        #: builder for `mind.inner_life.mull` -- its own event, so
        #: `_inner_life_rows_sql`'s `$.event = LEDGER_EVENT` never reads it,
        #: even though it can carry the pass's `run_id`. Asserted below.
        #: BRIEF 482 (2): and `recent`, what the recent mulls left, so a
        #: detail that says one of them again is recorded as nothing.
        "the mull's own row, its own event": {"at", "about", "wants", "got", "goal",
                                              "recent"},
        #: **BRIEF 738 (5): A MULL OR PASS HIS VOICE HELD OR CANCELLED**,
        #: `inner_life.held_row`, its own event (`mind.inner_life.held`):
        #: `_inner_life_rows_sql`'s `$.event = LEDGER_EVENT` never reads it,
        #: and it carries no `run_id`. Held (waited out the hold) and
        #: cancelled (`lost`: what aborted its call). Asserted below.
        "a mull the hold held, its own event": {"at", "outcome", "trigger", "what"},
        "a mull or pass a reply cancelled, its own event":
            {"at", "lost", "outcome", "trigger", "what"},
        #: BRIEF 738 (5): `_stamp_cites` writes `cites` onto the CURIOSITY row
        #: the mull minted, by `mind.common.cas_row` -- a state row under its
        #: own key, never a ledger row of this view.
        "the mull's question's grounds, by `cas_row` on the curiosity row": {"writer"},
    }
    assert _iv_mod.MULL_EVENT != _iv_mod.LEDGER_EVENT
    assert _iv_mod.HELD_EVENT != _iv_mod.LEDGER_EVENT
    tree = ast.parse(_Path(_iv_mod.__file__).read_text(encoding="utf-8"))
    #: 763 (1): a row written off the loop is `asyncio.to_thread(<x>_row, ...)`;
    #: its keywords are the row's own, so it counts as that writer's site.
    sites = [n for n in ast.walk(tree)
             if isinstance(n, ast.Call) and (
                 ast.unparse(n.func).endswith("_row")
                 or (ast.unparse(n.func).endswith("to_thread") and n.args
                     and ast.unparse(n.args[0]).endswith("_row")))]
    written = {frozenset(kw.arg for kw in n.keywords): n.lineno for n in sites}
    legend = sorted((ln, sorted(keys)) for keys, ln in written.items())

    #: NAMED FIRST, so a shape that CHANGED is reported as itself ...
    for name, keywords in shapes.items():
        assert frozenset(keywords) in written, (
            f"{name} is no longer written as enumerated here. What the faculty "
            f"writes, by line: {legend}")
    #: ... and a shape that APPEARED is reported with its line and keywords,
    #: which is the enumeration growing rather than a count being bumped.
    unnamed = [(written[k], sorted(k)) for k in set(written) - {
        frozenset(v) for v in shapes.values()}]
    assert not unnamed, (
        f"a `_row` shape this test does not name: {sorted(unnamed)} -- name it "
        "above and assert what `_is_pass` does with it, or it reaches his chat "
        "unjudged")
    #: **AND NEITHER IS REACHABLE FROM A POLL** (202, folded in here from
    #: gx10-2's own census rather than kept as a second AST walk over the same
    #: call sites -- two censuses with different denominators is the collision,
    #: not the fix). `run()` makes no model call and writes no row at all, so
    #: this faculty's row rate is bounded by the gate's decisions and not by
    #: `POLL_S`. That is the volume question beside this test's content one,
    #: and it is the half that bites: 197's blocked row had no per-episode
    #: guard where the cap branch beside it did, and 201 would have made it
    #: ~384 rows a night.
    import inspect as _inspect
    import textwrap as _textwrap
    _run_src = _textwrap.dedent(_inspect.getsource(_iv_mod.InnerLife.run))
    #: **220 CHANGED WHAT THIS MAY SAY, AND NARROWED IT RATHER THAN DROPPING
    #: IT.** `run()` now writes ONE row -- the arming -- and the volume
    #: argument above survives, because an arming is written at a false-to-true
    #: EDGE and the edges are bounded by conversations ending, not by `POLL_S`.
    #: The string test could not express that (`run`'s own docstring names
    #: `ended_arming_row`, which contains `_row`), so what is asserted is the
    #: thing that was always meant: `run` takes no PASS and writes no PASS row.
    #: The arming's own rate is bounded by
    #: `tests/rules/test_a_conversation_is_an_exchange_with_a_person.py::
    #: test_THE_ROW_IS_WRITTEN_AT_THE_EDGE_AND_NOT_WHILE_IT_STAYS_ARMED`,
    #: which ticks a standing `ended` four times and asserts ONE row.
    #: **BRIEF 384 NARROWS IT AGAIN, FOR ONE TRIGGER.** `run` now takes the
    #: scene pass itself (the gate's mull never afforded one), and only
    #: through `_scene_due`: that pass is bounded by the scene's own edges --
    #: one arming per `SCENE_MIN_GAP_S`, `SCENE_CAP_PER_DAY` passes a day --
    #: and never by `POLL_S`. Any other pass or a row of its own is still out.
    assert "self._row(" not in _run_src, (
        "`run` can write a pass row again, so the row rate is a function of "
        "POLL_S once more")
    assert _run_src.count("self._pass(") <= 1 and (
        "self._pass(" not in _run_src or "self._scene_due(" in _run_src), (
        "`run` can take a pass that is not the scene's, so the row rate is "
        "a function of POLL_S once more")
    assert "_note_arming(" in _run_src, (
        "the arming row is gone from the tick, so a false-to-true edge leaves "
        "nothing behind again and which clause flipped is unrecoverable")

    #: And the COUNT, last, because two sites could carry one keyword set and
    #: the two assertions above would both hold.
    #: BRIEF 481: five, the mull's own row the fifth. BRIEF 738 (5): eight
    #: shapes at nine sites -- the cancelled `held_row` is written by the
    #: mull and by a pass's Tier A drive, the two told apart by `what`.
    assert len(sites) == len(shapes) + 1 == 9, legend
    assert [ast.unparse(n.args[0]) if ast.unparse(n.func).endswith("to_thread")
            else ast.unparse(n.func) for n in sites].count("held_row") == 3, legend

    assert mind_views._is_pass(
        {"run_id": "r", "state": "FINAL", "effects": {"NOTE": 1}}) is True
    #: 342: the eyes neither make nor unmake a pass.
    assert mind_views._is_pass(
        {"run_id": "r", "state": "FINAL", "effects": {},
         "eyes": {"looked": True, "habituated": False, "blind": False,
                  "gist": "a-desk"}}) is True
    assert mind_views._is_pass(
        {"admission": "refused", "effects": {},
         "eyes": {"looked": True, "habituated": False, "blind": False,
                  "gist": "a-desk"}}) is False
    #: **258's THREE KEYWORDS, BOTH DIRECTIONS.** A research pass is still a
    #: pass -- the budget fields are a ceiling, a deadline and a boolean, and
    #: none of them is a run ...
    assert mind_views._is_pass(
        {"run_id": "r", "state": "FINAL", "effects": {"DETAIL": 1},
         "research": True, "max_tool_calls": _iv_mod.MAX_TOOL_CALLS_RESEARCH,
         "timeout_s": _iv_mod.PASS_TIMEOUT_RESEARCH_S}) is True
    #: ... and carrying them does not MAKE one. `_row`'s `**extra` would
    #: write these onto any shape, so the predicate is driven with a decline
    #: wearing them: positive on `run_id` means the budget cannot promote a
    #: non-pass into his chat.
    assert mind_views._is_pass(
        {"trigger": "conversation_ended", "effects": {},
         "declined": _iv_mod.DECLINE_NO_TURN_OF_HIS, "discharged": False,
         "research": True, "max_tool_calls": _iv_mod.MAX_TOOL_CALLS_RESEARCH,
         "timeout_s": _iv_mod.PASS_TIMEOUT_RESEARCH_S}) is False
    #: **330's `gist`, BOTH DIRECTIONS.** A pass that closed with a thought is
    #: still a pass and nothing about the line changes the predicate ...
    assert mind_views._is_pass(
        {"run_id": "r", "state": "FINAL", "effects": {"NOTE": 1},
         "gist": "The kettle is the loudest thing he owns."}) is True
    #: ... and carrying one does not MAKE one: a decline wearing a gist (which
    #: `_row`'s `**extra` would happily write onto it) is still refused, so a
    #: line of the robot's own thinking cannot promote a refusal into his chat.
    assert mind_views._is_pass(
        {"trigger": "conversation_ended", "effects": {},
         "declined": _iv_mod.DECLINE_NO_TURN_OF_HIS, "discharged": False,
         "gist": "The kettle is the loudest thing he owns."}) is False
    assert mind_views._is_pass({"capped": "passes"}) is False
    assert mind_views._is_pass({"capped": "cleared", "ticks": 50}) is False
    assert mind_views._is_pass({"admission": "a synthesised refusal"}) is False
    #: **220's DECLINE, REFUSED, and it is the dangerous one**: a real trigger
    #: and an empty `effects`, with no `run_id`. Built from the constant and
    #: not from the word, so a rename goes red here too.
    assert mind_views._is_pass(
        {"trigger": "conversation_ended", "effects": {},
         "declined": _iv_mod.DECLINE_NO_TURN_OF_HIS,
         "discharged": False}) is False
    #: And the ARMING row, built by its own writer rather than described, so
    #: this cannot pass on a shape the builder does not produce.
    _armed = _iv_mod.ended_arming_row(_iv_mod.Readings(scene_ended=True), now=1.0)
    assert mind_views._is_pass(_armed) is False
    assert _armed["event"] == _iv_mod.ARMED_EVENT != _iv_mod.LEDGER_EVENT, (
        "the arming shares the pass's event name, so every census of passes "
        "now counts armings too -- 197's fault in a new row")

    #: **197's BLOCKED ROW, REFUSED -- AND THE WRITER IS GONE WHILE THE ROWS
    #: ARE NOT.** 202 removed `_blocked`, so nothing writes this shape any
    #: more; `ledger` is never pruned (contract rule 2), so every blocked and
    #: capped row already on his store is rendered by this predicate for ever.
    #: That makes these assertions STRONGER than when they were written, not
    #: vestigial: they are now the only thing standing between a historical
    #: refusal and a line in his chat that reads as a thought.
    #:
    #: The payload is the one `_row` really built, and the kinds are the ones
    #: the departed `BLOCK_KINDS` declared, quoted here as HISTORY with the
    #: commit that removed them, because there is no longer a writer to
    #: dereference. They are frozen by what is in the store, not by a constant.
    blocked = {"event": "mind.inner_life", "at": 0.0,
               "trigger": "conversation_ended", "why": "the conversation ended",
               "effects": {}, "blocked": "resting"}
    assert mind_views._is_pass(blocked) is False, (
        "197's blocked row renders as a thought")
    #: THE LINE IT WOULD HAVE DRAWN, asserted rather than claimed: it is not a
    #: tell, it is a believable pass. That is what the predicate is carrying.
    assert mind_views._pass_line(blocked, {}) == (
        "inner life, conversation ended: no effects")
    #: Every kind, driven from the writer's own table plus its two derived
    #: cases -- `recent_turn` (the reason that embeds a number) and `other`.
    #: No count of my own here: the invariant is that NO block kind is a pass,
    #: which holds however many 197's successors add.
    for kind in ("no_engine", "resting", "in_flight", "held", "recent_turn",
                 "other", "cleared"):
        assert mind_views._is_pass({**blocked, "blocked": kind}) is False, kind
    #: AND THE CAP'S TWO, for the same reason: the writer left with
    #: `PASSES_PER_HOUR` and the rows stay.
    assert mind_views._is_pass({**blocked, "capped": "passes", "used": 6}) is False
    assert mind_views._is_pass(
        {**blocked, "capped": "cleared", "ticks": 50, "for_s": 3240.0}) is False

    # The belt: both at once is a refusal, not a thought.
    assert mind_views._is_pass({"run_id": "r", "capped": "passes"}) is False
    # And an empty `run_id` is not a run: `bool()` and not `is not None`.
    assert mind_views._is_pass({"run_id": ""}) is False


def test_every_trigger_constant_is_covered_or_deliberately_excluded_task_191(
    store,
) -> None:
    """THE OTHER CLASS: every trigger spelling the writer can PUT IN A ROW.

    `TRIGGER_WORDS` is built by dereferencing `inner_life`'s own constants
    (`_trigger_words`), and its comment's promise is that "a renamed trigger
    is an ImportError here and not a label that quietly falls back to its raw
    spelling". **THAT COVERS A RENAME AND NOT AN ADDITION**, which is a
    different thing and was the hole: a new `TRIGGER_*` constant is not a name
    that dict dereferences, so nothing fails, the spelling reaches
    `_trigger_phrase`, and it takes the fallback in silence. 197 added one
    exactly that way -- `TRIGGER_CAP_CLEARED` (2026-10-16) -- and gx10-2 is
    adding more this week, so the guarantee has to be a closed enumeration
    rather than a property of the import.

    **MEMBERSHIP IS THE INSTRUMENT, NOT THE RENDERED PHRASE**, and that is
    measured below rather than assumed: for `conversation_ended` the word and
    the fallback are the SAME STRING -- "conversation ended" either way -- so
    for the busiest trigger of all a missing entry is INVISIBLE in the output.
    A test that read `_trigger_phrase`'s answer would be a blind instrument on
    the one constant it most needs to see, and the fallback is why
    `cap_cleared` looked like a label.

    **THE POPULATION IS READ OFF THE WRITER**, never typed here, so a sixth
    constant reddens this. An EXCLUSION is allowed and is the honest shape for
    a spelling that cannot appear in a rendered line: both of the two below
    are EPISODE BOOKKEEPING, the record of something ending rather than
    something that can fire, and a word for either would be a label for a line
    that cannot be drawn. A constant that is neither given a word nor excluded
    with its reason fails here, so an addition cannot pass by being forgotten.

    **THE EXCLUDED SET IS KEYED BY SPELLING, NOT BY CONSTANT NAME**, and that
    is what lets it name one that has not landed: `block_cleared` is 202's
    (gx10-2, 2026-10-16), whose sixth row shape is in their tree and not in
    this one, so it is excluded ahead of time and their rebase lands clean
    instead of reddening on a constant this tree cannot see.

    **`cap_cleared` IS EARNED AND `block_cleared` IS NOT**, which is stated
    rather than blurred: the first is driven through the real `_cap_cleared`
    below and `_is_pass` is asserted to refuse the row it actually writes; the
    second cannot be, because its writer is not here to drive. That is the
    one soft edge in this test, and the exclusion's own entry says so and says
    what to do when 202 lands.
    """
    import ast
    from pathlib import Path as _Path

    from brain.mind_loop import inner_life as _iv_mod

    #: TWO PATHS, AND THE UNION IS JUDGED. The NAMESPACE is what
    #: `_trigger_words` really dereferences; the SOURCE is what the file
    #: declares, and it does not depend on that function's import having
    #: succeeded -- it is wrapped in a bare `except` that returns `{}`, so on
    #: an ImportError a namespace-only test would be comparing two empty sets
    #: and passing. `TRIGGERS` is not matched: it is a tuple, not a `str`, and
    #: it is the fireable subset rather than the spellings a row can carry.
    namespace = {n: v for n, v in vars(_iv_mod).items()
                 if n.startswith("TRIGGER_") and isinstance(v, str)}
    tree = ast.parse(_Path(_iv_mod.__file__).read_text(encoding="utf-8"))
    declared = {t.id: node.value.value
                for node in tree.body if isinstance(node, ast.Assign)
                for t in node.targets
                if isinstance(t, ast.Name) and t.id.startswith("TRIGGER_")
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)}
    assert declared == namespace, (
        "the writer's declared trigger constants and its bound ones disagree: "
        f"declared {sorted(declared)}, bound {sorted(namespace)}")
    constants = {**declared, **namespace}
    assert constants, "the population is EMPTY, so this test asserts nothing"

    #: **DELIBERATELY NOT RENDERED**, each with the reason it cannot reach a
    #: line. **KEYED BY THE SPELLING AND NOT BY THE CONSTANT'S NAME**, which
    #: is what lets this set name one that has not landed here: these are
    #: strings checked against whatever the writer declares, so an entry costs
    #: nothing if its constant never arrives or arrives spelled differently.
    #: Both of these are EPISODE BOOKKEEPING -- the record of something
    #: ending, not something that can fire -- so a `TRIGGER_WORDS` entry would
    #: be a word for a line that cannot appear.
    excluded = {
        "cap_cleared":
            "197, 2026-10-16. Never a pass: `_cap_cleared` writes it with "
            "`capped='cleared'` and no `run_id`, so `_is_pass` refuses the row "
            "and `_trigger_phrase` is never handed the spelling. A word for it "
            "would be a label for a line that cannot be drawn, which is 197's "
            "own fault -- the cap wearing a trigger's name -- one layer up. "
            "EARNED BELOW, driven through the real writer.",
        "block_cleared":
            "202 (gx10-2, 2026-10-16), NOT IN THIS TREE YET: the sixth row "
            "shape they have landed locally at `e50f612a` closes a blocked "
            "episode the way `cap_cleared` closes a capped one, and 202 adds "
            "`TRIGGER_BLOCK_CLEARED` for it. Excluded ahead of time for the "
            "same reason and on purpose, so their rebase lands clean instead "
            "of reddening here on a constant this tree cannot see. **IT IS "
            "NOT EARNED HERE** and cannot be: the row shape is not in this "
            "tree, so nothing can drive its writer. When it lands, earn it as "
            "`cap_cleared` is earned below -- drive the row its writer really "
            "writes and assert `_is_pass` refuses it -- rather than leaving "
            "this string as the whole of the argument.",
    }

    uncovered = sorted(name for name, spelling in constants.items()
                       if spelling not in mind_views.TRIGGER_WORDS
                       and spelling not in excluded)
    assert not uncovered, (
        f"{len(uncovered)} of the writer's {len(constants)} trigger constants "
        f"({sorted(constants)}) are neither in `TRIGGER_WORDS` nor named in "
        f"`excluded` above: {[(n, constants[n]) for n in uncovered]} -- give "
        "each one a word in `_trigger_words` or an exclusion with the reason "
        "it cannot reach a rendered line")
    #: An exclusion is an exclusion: a spelling cannot be both. This holds
    #: whether or not a constant carries the spelling yet, which is the point
    #: of keying on the string.
    for spelling, reason in excluded.items():
        assert spelling not in mind_views.TRIGGER_WORDS, (
            f"`{spelling}` is excluded above AND has a word in "
            f"`TRIGGER_WORDS`; one of the two is wrong. The stated reason: "
            f"{reason}")
    #: **WHICH OF THEM THIS TREE CARRIES: NEITHER, FROM 202** (gx10-2,
    #: 2026-10-16, hours after this test was written). Both excluded spellings
    #: were episode bookkeeping for doors RYAN-DECISIONS 83 removed, so their
    #: constants left with their writers: `TRIGGER_CAP_CLEARED` with
    #: `_cap_cleared` and `PASSES_PER_HOUR`, `TRIGGER_BLOCK_CLEARED` with
    #: `_blocked`. The entries below STAY, and that is the point of keying on
    #: the spelling rather than the constant name: **`ledger` is never pruned**
    #: (contract rule 2), so every `cap_cleared` and `capped` row already on
    #: his store is still rendered by this view, and a spelling with no writer
    #: is exactly the one that would quietly fall back to its raw form.
    #:
    #: `block_cleared` is the sharper case and is left in deliberately: it was
    #: excluded AHEAD of a landing that then deleted it, so NO row anywhere
    #: carries it and none ever will. It costs nothing, it documents a shape
    #: that existed for four hours, and removing it would leave the next
    #: reader of 197's and 202's commits with a spelling and no explanation.
    #: `cap_cleared` IS still declared and `block_cleared` is NOT, and that
    #: split is the assertion rather than a tidy-up: a spelling is kept by
    #: this module when the ROWS carry it (`TRIGGER_SCENE`'s own rule) and
    #: dropped when they do not. His store holds 33 `cap_cleared` rows and
    #: zero `block_cleared` ones -- `e50f612a` added that writer four hours
    #: before 202 removed it and it never published -- so one name is history
    #: a census needs and the other would be a constant kept for rows that do
    #: not exist, which is the declared-and-unwired fault.
    live = sorted(sp for sp in excluded if sp in set(constants.values()))
    assert live == ["cap_cleared"], (
        "the set of bookkeeping spellings this writer still declares has "
        f"changed: {live}. A spelling that can reach a row needs a word; one "
        "that cannot needs an exclusion; one whose rows are gone needs "
        "neither and should leave the writer.")

    #: **THE EXCLUSION CANNOT BE EARNED ANY MORE, AND THAT IS SAID RATHER THAN
    #: DROPPED.** It used to be driven through the real `_cap_cleared`, which
    #: is the right shape and is gone. What is judged instead is the row the
    #: writer REALLY WROTE, quoted from its own call site at 197
    #: (`capped='cleared'`, `ticks`, `for_s`, no `run_id`) -- a fixture, which
    #: is weaker than a writer, and weaker in a way this comment states
    #: instead of letting a green hide it. The live store is the only place
    #: that shape now exists.
    historical_clear = {"event": "mind.inner_life", "at": 0.0,
                        "trigger": "cap_cleared", "why": "the cap cleared",
                        "effects": {}, "capped": "cleared", "ticks": 50,
                        "for_s": 3240.0}
    assert "run_id" not in historical_clear
    assert mind_views._is_pass(historical_clear) is False, (
        "a cap clear reaches the label after all, so it needs a word and not "
        "an exclusion")

    #: THE COLLISION THIS TEST'S INSTRUMENT IS CHOSEN AROUND, on the record.
    ended = constants["TRIGGER_ENDED"]
    assert mind_views.TRIGGER_WORDS[ended] == ended.replace("_", " "), (
        "`conversation_ended`'s word and its fallback no longer coincide; "
        "membership is still the right instrument, but this line is no longer "
        "the reason, so state the new one")
    assert mind_views._trigger_phrase("cap_cleared") == (
        "cap cleared"), "the silent fallback, asserted rather than described"


def test_drops_is_a_breakdown_and_never_a_count_task_191(store) -> None:
    """`counts["drops"]` IS A DICT (`inner_life.py:862`), not a number.

    It is the only non-integer value in `$.effects`, so a line that summed the
    dict's values or printed `"1 drops"` would be reading a `reason -> n`
    breakdown as a count. It is carried beside the counts and named as what it
    is.
    """
    _pass_rows(store, run_id="iv-f", trigger_kind="conversation_ended",
               why="the conversation ended",
               counts={"NOTE": 1, "dropped": 2,
                       "drops": {"feel_unknown_tag": 1, "wonder_not_written": 1}},
               seq=50)
    entry = mind_views.inner_life(store, session=IV_SESSION)["passes"][0]
    assert entry["effects"] == {"NOTE": 1, "dropped": 2}, "integers only"
    assert entry["drops"] == {"feel_unknown_tag": 1, "wonder_not_written": 1}
    assert "drops" not in entry["line"]
    assert entry["line"] == "inner life, conversation ended: 1 note, 2 dropped lines"


def test_every_entry_is_collapsed_by_default_task_191(store) -> None:
    """COLLAPSED IS THE DEFAULT AND THE SERVER SAYS SO.

    Ryan's words are "a minimized by default that could be expanded", and the
    default is stated HERE rather than only in a branch of JavaScript, so that
    this assertion can be made by calling the function. A mutant that renders
    expanded by default has to change this value and fails here;
    `test_a_pass_is_collapsed_by_default_in_the_bundle_task_191` in
    `test_console_spa.py` is the page's half of the same claim.
    """
    for n, run in ((60, "iv-g"), (70, "iv-h")):
        _pass_rows(store, run_id=run, trigger_kind="conversation_ended",
                   why="the conversation ended", counts={"NOTE": 1}, seq=n)
    body = mind_views.inner_life(store, session=IV_SESSION)
    assert body["count"] == 2
    assert body["collapsed"] is True
    assert [e["collapsed"] for e in body["passes"]] == [True, True], \
        "every entry, not the answer in general"


def test_the_entries_are_newest_first_and_dated_by_their_first_turn_task_191(
    store,
) -> None:
    """THE ORDER AND THE STAMP, because the chat merges two streams by `ts`.

    Newest first, as `/api/turns` answers, so the page reverses both streams
    the same way. And a pass's `ts` is its FIRST turn's: the row that carries
    the counts is written when the pass ENDS, so dating an entry by the row
    would put a slow pass after turns that happened while it was still
    thinking.
    """
    for n, run in ((80, "iv-i"), (90, "iv-j"), (100, "iv-k")):
        _pass_rows(store, run_id=run, trigger_kind="conversation_ended",
                   why="the conversation ended", counts={}, seq=n)
    body = mind_views.inner_life(store, session=IV_SESSION)
    assert [e["run_id"] for e in body["passes"]] == ["iv-k", "iv-j", "iv-i"]
    for entry in body["passes"]:
        first = entry["turns"][0]
        assert first["role"] == "user"
        assert entry["ts"] == first["ts"]


def test_the_inner_life_route_reads_the_proposer_session_by_the_word_task_191(
    client,
) -> None:
    """The ROUTE: `inner_life` is the default and `all` is refused.

    The page sends the word and the brain resolves the name, which is 188's
    rule; `all` would group his own turns by `run_id` and label each as a pass
    of the inner life, which is 188's fault pointing the other way.
    """
    from .test_console_api import PROPOSER_SESSION

    body = client.get("/api/mind/inner_life", headers=auth()).json()
    assert body["session"] == PROPOSER_SESSION, "the answer NAMES the session it read"
    assert body["collapsed"] is True

    named = client.get("/api/mind/inner_life?session=inner_life", headers=auth()).json()
    assert named["session"] == PROPOSER_SESSION

    refused = client.get("/api/mind/inner_life?session=all", headers=auth())
    assert refused.status_code == 422, refused.text


def test_the_inner_life_route_requires_the_token_task_191(client) -> None:
    assert client.get("/api/mind/inner_life").status_code == 401


# ----------------------------------------------- 354: what it made, shown


def test_the_route_page_shows_what_it_made_FROM_THE_WRITER_354(store) -> None:
    """`mind.made` on the console's mind page (the route view's `made`).

    The row is BUILT BY CALLING THE WRITER -- since 370 a finished goal's last
    step (`goals.record_step`), where 354's `Activities._make` was -- never
    hand-written, for task 112 B.5's reason:
    a reader matched to a fixture is faithful to the fixture. Every key the
    page serves is a key the writer's row carries (`relief.made_row`), and
    the page itself renders the list. MUTATION (pre-354): no `made` at all.
    """
    import pathlib
    from types import SimpleNamespace

    from brain.mind_loop import activities as act
    from mind.common import epoch

    from mind import relief

    #: THE INSTANT IS THE STORE'S OWN STAMP on a row seeded here, never a
    #: literal (`make test-clock`).
    store.append("ledger", {"source": "mood", "json": {"event": "anchor.354"}},
                 writer="test.354")
    when = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert when is not None
    #: BRIEF 370: the writer is now a finished GOAL's last step
    #: (`goals.record_step`), which writes the `mind.made` row 354's `_make`
    #: wrote -- the same row, the same keys, plus the goal's id.
    del act, SimpleNamespace
    from mind import goals

    goal = goals.create_enrichment(store, choice=relief.MAKE,
                                   title="the kettle at dusk",
                                   why="to use the restlessness up",
                                   plan=["the feeling", "the words"], now=when)
    assert goal is not None
    goals.record_step(store, goal["id"], "a held note", now=when)
    done = goals.record_step(store, goal["id"], "One note, held.", now=when)
    assert done["final"] is True and done["made"]
    got = {"choice": relief.MAKE, "topic": "the kettle at dusk",
           "text": "One note, held.", "why": "to use the restlessness up"}

    body = mind_views.route(store)
    (made,) = body["made"]
    assert (made["text"], made["topic"], made["why"]) == (
        "One note, held.", "the kettle at dusk", "to use the restlessness up")
    assert made["at"], "dated by the ledger row"
    writer_keys = set(relief.made_row(got, now=when))
    assert set(mind_views.MADE_FIELDS) <= writer_keys, (
        "the page serves only keys the writer emits")

    page = (pathlib.Path(__file__).resolve().parents[2] / "console" / "index.html"
            ).read_text(encoding="utf-8")
    route_view = page[page.index('VIEWS.push({ id: "route"'):]
    route_view = route_view[:route_view.index("VIEWS.push(", 10)]
    assert "r.made" in route_view, "the route page renders what it made"
