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

from mind import faculties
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
