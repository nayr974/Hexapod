"""BRIEF 739: predictions stop; beliefs get their observations.

Ryan, 2026-12-02, put to him as "I'd stop predictions, since they cost model
calls and feed nothing. I'd keep beliefs but give them the observations
they're missing; they use no model. Do you agree?": "Agree".

The 737 audit: 757 forecasts at Brier 0.341 against the null's 0.339, none
consumed; belief's `arrives`, `leaves_room`, `desk_activity` and `drinks`
occurred 0 times in 2,235 tallies, and it held "evening|here -> talk" and
"evening|here -> quiet" at once.

(1) No predict call is made on a tick or a night. (2) An arrival row tallies
`arrives`, and each other outcome is read off the row perception writes for
it. (3) Two beliefs with one situation and opposite outcomes: one is held.

No test here names a date: the epoch is an arbitrary origin and every band is
derived from the time chosen.
"""

from __future__ import annotations

import pytest
from brain.mind_loop import reflective
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.scheduler.hold import SpeechHold
from brain.store import Store
from mind.common import iso, read_state, write_state

from mind import belief, faculties
from mind import nightly as nightly_mod
from tests.rules.live_state import no_live_state_dir  # noqa: F401

T = 1_700_000_000.0
HOUR = 3600.0
DAY = 24 * HOUR


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def here(store, now):
    """The room row as perception writes it: fresh, the camera up, one person."""
    store.set("state", "room_now",
              {"json": {"ts": iso(now - 5), "camera_ok": True, "people": 1, "names": ["Ryan"]}},
              writer="test")


def perceived(store, payload, *, writer):
    return store.append("ledger", {"source": "perception", "json": payload}, writer=writer)


# ------------------------------------------------------- (1) predict retired


class _Gateway:
    def __init__(self) -> None:
        self.requests: list = []

    async def complete_json(self, req):
        self.requests.append(req)
        return {"quiet": 0.9}


class _Scheduler:
    def __init__(self) -> None:
        self.handlers: dict = {}
        self.ambient: list[str] = []
        self.speech_hold = SpeechHold()

    def add_job(self, spec, handler=None, *, delay_s=None, now=None):
        self.handlers[spec.name] = (spec, handler)
        return spec

    def schedule_in(self, name, delay_s, *, now=None):
        pass

    def mark_ambient(self, *names):
        self.ambient.extend(names)


@pytest.mark.asyncio
async def test_no_predict_call_is_made_on_a_tick(store):
    """Every interval job the reflective table registers is fired once with
    someone in the room (predict's gate open): no job is predict's and no
    Tier B request carries its consumer. Before 739 `mind_predict` fired
    every 300 s and asked Tier B under `mind.predict`."""
    now = T
    here(store, now)
    gateway = _Gateway()
    loop = MindLoop(store=store, gateway=gateway, config=MindConfig(enabled=True),
                    clock=lambda: now)
    scheduler = _Scheduler()
    names = reflective.register_jobs(scheduler, loop)
    assert "mind_predict" not in names
    assert "predict" not in loop.reflective.config.enabled
    for spec, handler in scheduler.handlers.values():
        if spec.every_s:
            await handler()
    consumers = [r.tags.get("consumer") for r in gateway.requests]
    assert "mind.predict" not in consumers, consumers
    assert scheduler.ambient == [], "nothing is left to mark ambient"


def test_no_predict_pass_is_made_on_a_night(store):
    """The night's registry has no predict faculty, so nothing scores, and an
    open forecast left on the row stays as it was."""
    from mind import predict

    nightly_mod.unregister("predict")
    names = [f.name for f in faculties.assemble()]
    assert "predict" not in names
    assert "predict" not in faculties.ENGINE_MODULES
    write_state(store, predict.STATE, {"open": [{"id": "f1", "t0": T - 2000, "t1": T - 1100}],
                                       "skill": {"n_scored": 728, "llm_brier": 0.341,
                                                 "null_brier": 0.339}}, writer="test")
    assert not hasattr(predict, "tick") and not hasattr(predict, "nightly")
    assert not hasattr(predict, "score_due") and not hasattr(predict, "register_faculties")
    row = read_state(store, predict.STATE)
    assert row["open"][0]["id"] == "f1", "its rows and state stay"


def test_the_retired_page_says_so_with_the_date_and_its_last_score(store):
    from brain.console import faculty_views

    from mind import predict

    body = {"skill": {"n_scored": 728, "llm_brier": 0.341, "null_brier": 0.339},
            "last_nightly": {"date": "2026-12-01"}}
    s = faculty_views.predict_summary(store, body, T)
    assert s["retired"]["on"] == predict.RETIRED_ON
    assert s["retired"]["why"] == predict.RETIRED_WHY
    assert s["retired"]["last_score"] == {"n_scored": 728, "llm_brier": 0.341,
                                          "null_brier": 0.339}
    assert "retired" in faculty_views.DOMAINS["predict"]["what"].lower()


# --------------------------------------------- (2) belief gets its observations


def tally_window(store, now):
    """One tally over `[now - 900, now]` with someone here."""
    here(store, now)
    return belief.tally(store, now)


def test_an_arrival_row_tallies_arrives(store):
    """`person.enter` from `perception.room` inside the window is `arrives`.
    Before 739 the tally looked for an `event: presence` row nothing writes,
    so `arrives` was 0 of 2,235."""
    now = T
    perceived(store, {"event": "person.enter", "at": iso(now - 120), "key": "id:Ryan",
                      "identity": "Ryan"}, writer="perception.room")
    out = tally_window(store, now)
    assert "arrives" in out["occurred"]
    state = belief.load(store)
    assert state["marginals"]["arrives"] == {"occ": 1.0, "tot": 1.0}
    assert "quiet" not in out["occurred"]


def test_a_leave_row_tallies_leaves_room(store):
    now = T
    perceived(store, {"event": "person.leave", "at": iso(now - 120), "key": "id:Ryan",
                      "identity": "Ryan", "present_s": 600.0}, writer="perception.room")
    out = tally_window(store, now)
    assert "leaves_room" in out["occurred"]
    assert belief.load(store)["marginals"]["leaves_room"]["occ"] == 1.0


def test_an_arrival_outside_the_window_is_not_tallied(store):
    now = T
    perceived(store, {"event": "person.enter", "at": iso(now - 2000), "key": "id:Ryan"},
              writer="perception.room")
    out = tally_window(store, now)
    assert "arrives" not in out["occurred"] and "arrives" in out["observable"]


def test_a_desk_gist_tallies_desk_activity(store):
    """`gist_call` from `perception.gist` with `activity: desk` (the gist's
    closed enum) is `desk_activity`; a gist that read anything else is not."""
    now = T
    perceived(store, {"event": "gist_call", "ts": iso(now - 300), "ok": True,
                      "activity": "idle"}, writer="perception.gist")
    out = tally_window(store, now)
    assert "desk_activity" in out["observable"] and "desk_activity" not in out["occurred"]
    perceived(store, {"event": "gist_call", "ts": iso(now + 300), "ok": True,
                      "activity": "desk"}, writer="perception.gist")
    out = tally_window(store, now + 900)
    assert "desk_activity" in out["occurred"]


def test_a_drink_seen_by_sev_tallies_drinks(store):
    """`sev_event` from `perception.sev` whose words say a drink is `drinks`;
    it is observable while SEV is calling (`sev_call` in the window)."""
    now = T
    perceived(store, {"event": "sev_call", "ts": iso(now - 400)}, writer="perception.sev")
    perceived(store, {"event": "sev_event", "ts": iso(now - 300),
                      "text": "lowers the mug after taking a sip",
                      "doing": "drinking from a white mug"}, writer="perception.sev")
    out = tally_window(store, now)
    assert "drinks" in out["occurred"]
    perceived(store, {"event": "sev_call", "ts": iso(now + 400)}, writer="perception.sev")
    perceived(store, {"event": "sev_event", "ts": iso(now + 500),
                      "text": "twists the cap off the bottle", "doing": "opening a bottle"},
              writer="perception.sev")
    out = tally_window(store, now + 900)
    assert "drinks" in out["observable"] and "drinks" not in out["occurred"]


def test_a_source_that_did_not_run_is_not_observable(store):
    """No gist and no SEV call in the window: desk and drinks are not tallied
    as misses, they are left out."""
    out = tally_window(store, T)
    assert "desk_activity" not in out["observable"]
    assert "drinks" not in out["observable"]


def test_an_arrival_is_an_outcome_the_beliefs_can_hold(store):
    now = T
    perceived(store, {"event": "person.enter", "at": iso(now - 120), "key": "id:Ryan"},
              writer="perception.room")
    tally_window(store, now)
    band = belief.bucket_of(now - belief.WINDOW_S)
    key = belief.belief_key({"band": band, "room": belief.HERE}, belief.ARRIVES)
    assert key in read_state(store, belief.STATE)["beliefs"]


# ------------------------------------------------- (3) opposites: one is held


def window(state, at, *, band="evening", room=belief.HERE, outcomes=()):
    return belief.observe(state, {"band": band, "room": room, "outcomes": set(outcomes)}, at)


def evening(state, at, *, talk):
    events = window(state, at, outcomes={belief.TALK} if talk else ())
    events += window(state, at + 6 * HOUR, band="night")
    return events


TALK_KEY = belief.belief_key({"band": "evening", "room": belief.HERE}, belief.TALK)
QUIET_KEY = belief.belief_key({"band": "evening", "room": belief.HERE}, belief.QUIET)


def test_opposite_beliefs_on_one_situation_yield_one_held():
    """Two talking evenings and one quiet one: both beliefs exist with their
    tallies, and only the one the tally favours is held."""
    state: dict = {}
    events = []
    for d, talk in enumerate((True, True, False)):
        events += evening(state, T + d * DAY, talk=talk)
    beliefs = state["beliefs"]
    assert TALK_KEY in beliefs and QUIET_KEY in beliefs
    held = [k for k in (TALK_KEY, QUIET_KEY) if beliefs[k]["held"]]
    assert held == [TALK_KEY]
    assert beliefs[QUIET_KEY]["yields_to"] == TALK_KEY
    assert sorted(belief.held_words(state)) == sorted(
        belief.sentence(b) for b in beliefs.values() if b["held"])
    assert belief.sentence(beliefs[QUIET_KEY]) not in belief.held_words(state)


def test_the_tally_turning_moves_which_is_held():
    state: dict = {}
    events = []
    for d, talk in enumerate((True, False, False, False)):
        events += evening(state, T + d * DAY, talk=talk)
    assert state["beliefs"][QUIET_KEY]["held"] is True
    assert state["beliefs"][TALK_KEY]["held"] is False
    #: the quiet belief became held at the turn: one held event for it
    assert [e["belief"] for e in events if e["event"] == belief.HELD_EVENT].count(QUIET_KEY) == 1


def test_a_belief_not_held_is_not_in_the_self_line_or_shown_as_held():
    state: dict = {}
    for d, talk in enumerate((True, True, False)):
        evening(state, T + d * DAY, talk=talk)
    #: force the quiet one to look strongest on confidence alone: it is still
    #: not shown while it is not held
    q = state["beliefs"][QUIET_KEY]
    now = T + 10 * DAY
    for h in range(48):
        if belief.bucket_of(now + h * HOUR) == "evening":
            now += h * HOUR
            break
    line = belief.self_line(state, now=now, room=belief.HERE)
    assert belief.sentence(q) not in line
    assert "not held" in belief.console_line(q)


def test_talk_and_music_are_not_opposites():
    state: dict = {}
    window(state, T, outcomes={belief.TALK, belief.MUSIC})
    keys = [belief.belief_key({"band": "evening", "room": belief.HERE}, o)
            for o in (belief.TALK, belief.MUSIC)]
    assert all(state["beliefs"][k]["held"] for k in keys)
