"""BRIEF 471: the night makes its interests, goals and note.

`personality.md` section 4 (the inner life: interests, goals) and section 9
(the night). The first nightly after 450, 451 and 456 (results 462 part B)
made no interest, no goal and an empty note, for four causes; each arm here
reproduces one of them on the pre-471 code.

EVERY DAY IS DERIVED FROM A CLOCK READING OR A SEEDED ROW (CLAUDE.md, TESTS):
`BASE` is local noon of today read in this module, the target days are counted
back from it, and the night's clock is derived from the day it closes.

The interests arms use a store double (`MemoryStore`, the production
signatures) because his turns must be stamped on earlier days, which the real
store's own clock cannot do; the pool, goals and note arms use the real store.
"""

from __future__ import annotations

import datetime as _dt
import fnmatch
import logging
import time
from dataclasses import replace
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch, iso
from mind.nightly import Digest as Context
from mind.nightly import GatewayFailed, NightlyPool, inline_runner

from mind import correspond, curiosity, faculties, goals, interests, nightly, reach_out

TZ = DEFAULT_TZ
ZONE = ZoneInfo(TZ)
DAY = 86400.0
SESSION = "reachy"


def _noon_today() -> float:
    now = _dt.datetime.now(ZONE)
    return now.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


BASE = _noon_today()
TODAY = _dt.datetime.fromtimestamp(BASE, ZONE).date()


def _local(day: _dt.date, hour: int, minute: int = 0, *, days: int = 0) -> float:
    d = day + _dt.timedelta(days=days)
    return _dt.datetime(d.year, d.month, d.day, hour, minute, tzinfo=ZONE).timestamp()


class MemoryStore:
    """`StoreLike`'s four calls over dicts (450's double). `clock` stamps a
    ledger row's and a turn's `ts`, as the store's own clock does."""

    def __init__(self) -> None:
        self.state: dict[str, dict] = {}
        self.ledger: list[dict] = []
        self.turns: list[dict] = []
        self.clock = BASE

    def get(self, table: str, key: str) -> dict[str, Any] | None:
        assert table == "state", table
        row = self.state.get(key)
        return None if row is None else {"key": key, "json": row["json"]}

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        assert table == "state", table
        self.state[key] = {"json": value["json"], "writer": writer}

    def append(self, table: str, value: dict, *, writer: str) -> int:
        if table == "turns":
            row = {"id": len(self.turns) + 1, "ts": iso(self.clock), **value}
            self.turns.append(row)
            return row["id"]
        assert table == "ledger", table
        row = {"id": len(self.ledger) + 1, "ts": iso(self.clock), "writer": writer,
               "source": value["source"], "json": value["json"]}
        self.ledger.append(row)
        return row["id"]

    def query(self, table: str, where: dict | None = None, order: str | None = None,
              limit: int | None = None) -> list[dict[str, Any]]:
        where = where or {}
        if table == "state":
            like = (where.get("key") or {}).get("like", "%")
            rows = [{"key": k, "json": v["json"]} for k, v in sorted(self.state.items())
                    if fnmatch.fnmatchcase(k, like.replace("%", "*"))]
        elif table == "turns":
            rows = [dict(r) for r in self.turns
                    if all(r.get(k) == v for k, v in where.items())]
        else:
            assert table == "ledger", table
            rows = [dict(r) for r in self.ledger
                    if "source" not in where or r["source"] == where["source"]]
        if order == "id desc":
            rows.reverse()
        return rows if limit is None else rows[:limit]


@pytest.fixture()
def mem():
    return MemoryStore()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _clean_registry():
    before = list(nightly.FACULTIES)
    yield
    nightly.FACULTIES[:] = before


# --------------------------------------------------------- (1) the window


def test_AN_EVENING_ROW_of_the_closing_robot_day_is_counted_THAT_night_and_not_the_next(
        mem, monkeypatch):
    """462 B: `interests.pass` read (now-24 h, noon], so the evening's resolution
    (07:01Z, after the target day's noon) fell after it. RED on pre-471 code:
    the first night's `from_curiosity` is 0 and the next night's is 1."""
    day = TODAY - _dt.timedelta(days=3)
    evening = _local(day, 22)
    key = curiosity.add(mem, "Why do vinyl records warp in the sun?",
                        now=evening - 3600.0)["key"]
    got = curiosity.resolve(mem, key, "Heat softens the PVC.", now=evening,
                            via="search", source="https://example.org/vinyl")
    assert got["ok"], got
    resolved_at = epoch(dict(curiosity.read_curiosities(mem))[key]["resolved_at"])
    #: The day is the seeded row's own robot-day; its night runs at 00:45 local.
    closing = _dt.date.fromisoformat(reach_out.robot_day(resolved_at, TZ))
    night = _local(closing, 0, 45, days=1)
    assert reach_out.robot_day(night, TZ) == closing.isoformat()

    monkeypatch.setattr(time, "time", lambda: night)
    first = interests.nightly(mem, Context(target_date=closing, data={}), closing, tz=TZ)
    assert first["from_curiosity"] == 1, first
    assert [e["evidence"] for e in interests.entries(interests.load(mem))] == [[key]]

    following = closing + _dt.timedelta(days=1)
    monkeypatch.setattr(time, "time", lambda: night + DAY)
    second = interests.nightly(mem, Context(target_date=following, data={}), following,
                               tz=TZ)
    assert second["from_curiosity"] == 0, second
    assert second["seen"] == 0, second


# --------------------------------------------------------- (2) the subjects


HIS_DAYS = (
    ("I put the new vinyl record on the turntable this morning.",
     "Robot, your memory search was broken again."),
    ("That vinyl record has a scratch on side two.",
     "Your memory search keeps coming back empty, robot."),
    ("I cleaned the vinyl record with the brush.",
     "Robot, the memory search still is not right."),
)
SUBJECT = "the vinyl record"
ABOUT_ITSELF = "the robot's memory search"
SENTENCE = "The robot's struggle to trust its own memory retrieval tools."


def _said(mem, day: _dt.date, text: str, minute: int) -> int:
    mem.clock = _local(day, 10, minute)
    try:
        return mem.append("turns", {"session_id": SESSION, "role": "user",
                                    "source": "voice", "text": text}, writer="test.471")
    finally:
        mem.clock = BASE


def test_A_SUBJECT_carried_by_his_turns_becomes_an_interest_and_a_SENTENCE_about_its_memory_does_not(  # noqa: E501
        mem):
    """462 B (4): the four digest themes were sentences about the robot and 4 of 4
    failed the carried-by test. The source is now the digest's `subjects`. RED on
    pre-471 code: `subjects` is not read, so the record never becomes one."""
    days = [TODAY - _dt.timedelta(days=n) for n in (3, 2, 1)]
    for day, (record, memory) in zip(days, HIS_DAYS, strict=True):
        _said(mem, day, record, 0)
        _said(mem, day, memory, 1)
        interests.nightly(mem, Context(target_date=day, data={
            "themes": [SENTENCE], "subjects": [SUBJECT, ABOUT_ITSELF]}), day, tz=TZ)
    topics = [e["topic"] for e in interests.entries(interests.load(mem))]
    assert topics == [SUBJECT], topics
    assert interests.is_subject(SUBJECT)
    assert not interests.is_subject(ABOUT_ITSELF)
    assert not interests.is_subject(SENTENCE)


def test_the_digest_asks_for_SUBJECTS_and_keeps_its_sentence_themes():
    from mind import becoming
    from mind import digest as digest_mod

    assert "subjects" in digest_mod.SCHEMA_KEYS and "themes" in digest_mod.SCHEMA_KEYS
    assert "subjects" in becoming.DIGEST_SCHEMA["properties"]
    built = digest_mod.Digest.coerce({"subjects": ["a game", "his meeting"]}, date="x")
    assert built.subjects == ["a game", "his meeting"]
    system = becoming.comprehend_messages({}, TODAY)[0]["content"]
    assert "subjects" in system and "never the robot's own workings" in system


# ---------------------------------------------------- (3) the goals call


def _record(log: dict, name: str, hold: float):
    def run(store, digest, target_date):
        start = time.monotonic()
        time.sleep(hold)
        log[name] = (start, time.monotonic())
        return {"ok": True}
    return run


NIGHT = ("becoming", "mood_integrate", "interests", "goals", "curiosity", "people",
         "rituals", "episodic", "correspond")


def _the_night(store, holds: dict[str, float]) -> dict[str, tuple[float, float]]:
    """The REGISTRY'S OWN faculties (deps, order) with their work stubbed."""
    nightly.FACULTIES[:] = []
    faculties.assemble()
    log: dict[str, tuple[float, float]] = {}
    chosen = [replace(f, run=_record(log, f.name, holds.get(f.name, 0.01)))
              for f in nightly.registry() if f.name in NIGHT]
    assert {f.name for f in chosen} == set(NIGHT)
    pool = NightlyPool(faculties=chosen, size=2, runner=inline_runner(None))
    pool.run(store, target_date=TODAY - _dt.timedelta(days=1), resume=False)
    return log


def test_THE_GOALS_STEP_starts_only_after_the_curate_steps_have_ended(store):
    """462 B (2): `goals.nightly` issued while curiosity.integrate, people.curate
    and episodic.curate held Tier A. RED on pre-471 code: `deps=("becoming",)`."""
    log = _the_night(store, {"curiosity": 0.15, "people": 0.15, "episodic": 0.15,
                             "mood_integrate": 0.1})
    began = log["goals"][0]
    for upstream in ("becoming", "mood_integrate", "interests", "curiosity", "people",
                     "episodic"):
        assert log[upstream][1] <= began, (upstream, log)


class Gateway:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls = 0

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


TITLE = "Find the album he played on the turntable"
DEADLINE = GatewayFailed("DeadlineExceeded: tier a: deadline of 90.0 s passed")


def _his_turn(store, text: str = "I put the new vinyl record on the turntable.") -> dict:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": "voice", "text": text}, writer="test")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _day_of(row: dict) -> _dt.date:
    return _dt.date.fromisoformat(reach_out.robot_day(epoch(row["ts"]), TZ))


def _new(*cites: str, title: str = TITLE) -> dict:
    return {"update": [], "focus": "", "new": [{
        "title": title, "kind": "practice", "horizon": "near",
        "motivation": "he played it", "next_step": "Look up the album's sleeve notes",
        "cites": list(cites), "about": "him"}]}


def _goals_night(store, gateway, day):
    return goals.nightly(store, Context(target_date=day, data={"day_summary": "a day"},
                                        gateway=gateway, session_id=SESSION), day)


def _pass_rows(store, event: str) -> list[dict]:
    rows = store.query("ledger", where={"source": goals.LEDGER_SOURCE}, limit=200)
    return [r["json"] for r in rows if r["json"].get("event") == event]


def test_A_FIRST_CALL_DEADLINE_is_retried_once(store):
    turn = _his_turn(store)
    gateway = Gateway(DEADLINE, _new(f"t{turn['id']}"))
    out = _goals_night(store, gateway, _day_of(turn))
    assert gateway.calls == 2
    assert out["minted"] == 1, out
    assert _pass_rows(store, goals.PASS_EVENT)[-1]["gap"] == ""


def test_A_SECOND_FAILURE_writes_GAP_on_the_pass_so_a_failed_night_never_reads_as_quiet(
        store, caplog):
    turn = _his_turn(store)
    gateway = Gateway(DEADLINE, DEADLINE)
    with caplog.at_level(logging.DEBUG, logger="mind"):
        out = _goals_night(store, gateway, _day_of(turn))
    assert gateway.calls == 2
    #: BRIEF 555: each failed call is ONE record, `call_json`'s WARNING (what
    #: a spawned child writes to `brain.log`); the pass's own INFO line went.
    said = [r for r in caplog.records if "goals.nightly" in r.getMessage()
            or "nightly call failed" in r.getMessage()]
    assert [(r.name, r.levelno) for r in said] == [("mind.becoming", logging.WARNING)] * 2
    row = _pass_rows(store, goals.PASS_EVENT)[-1]
    assert "DeadlineExceeded" in row["gap"], row
    assert "DeadlineExceeded" in out["gap"]
    assert "DeadlineExceeded" in goals.load(store)["last_pass"]["gap"]


def test_the_interests_pass_and_the_note_carry_a_GAP_too(mem, store):
    day = TODAY - _dt.timedelta(days=1)
    ctx = Context(target_date=day, data={}, gaps={"becoming": "failed: no digest"})
    out = interests.nightly(mem, ctx, day, tz=TZ)
    assert "becoming" in out["gap"]
    row = [r["json"] for r in mem.ledger if r["json"].get("event") == interests.PASS_EVENT]
    assert "becoming" in row[-1]["gap"]
    upstream = {"goals": {"ok": True, "gap": "GatewayFailed: DeadlineExceeded"}}
    noted = correspond.nightly(store, Context(target_date=day, upstream=upstream), day)
    assert "DeadlineExceeded" in noted["gap"]
    rows = store.query("ledger", where={"source": correspond.LEDGER_SOURCE}, limit=50)
    note_row = [r["json"] for r in rows if r["json"].get("event") == correspond.EVENT][-1]
    assert "DeadlineExceeded" in note_row["gap"]


# ------------------------------------------------------ (4) the note last


def test_THE_NOTE_gathers_after_interests_and_goals_have_ended(store):
    """462 B (3): `correspond` (ORDER 70, no deps) gathered 79 s before
    `interests` and 170 s before `goals` ended. RED on pre-471 code."""
    log = _the_night(store, {"goals": 0.3})
    began = log["correspond"][0]
    assert log["goals"][1] <= began and log["interests"][1] <= began, log


def test_THE_NOTE_names_a_goal_minted_the_same_night(store):
    left = time.time() - 3600.0
    store.append("ledger", {"source": correspond.PERCEPTION_SOURCE, "json": {
        "event": correspond.EV_LEAVE, "at": iso(left), "key": "id:Ryan",
        "identity": "Ryan"}}, writer="perception.room")
    turn = _his_turn(store)
    out = _goals_night(store, Gateway(_new(f"t{turn['id']}")), _day_of(turn))
    assert out["minted"] == 1, out
    noted = correspond.compose(store, now=time.time() + 1.0)
    text = correspond.note_text(store)
    assert TITLE in text, (text, noted)


# ----------------------------------------------------- (5) the old goals


def test_AN_UNCITED_OLD_GOAL_is_archived_when_a_cited_goal_is_minted(store):
    turn = _his_turn(store)
    day = _day_of(turn)
    state = goals.load(store)
    old_at = epoch(turn["ts"]) - 5 * DAY
    old = goals.mint(state, title="Audit internal search tool reliability", now=old_at)
    goals.save(store, state, now=old_at)
    assert old is not None and not old.get(goals.CITES_FIELD)

    #: A night that mints nothing cited leaves the old goal where it is.
    #: BRIEF 478: the uncited goal is sent back once, and comes back uncited.
    _goals_night(store, Gateway(_new(), _new()), day)
    assert [g["id"] for g in goals.active_goals(goals.load(store))] == [old["id"]]

    out = _goals_night(store, Gateway(_new(f"t{turn['id']}")), day)
    assert out["minted"] == 1, out
    after = goals.load(store)
    assert [g["title"] for g in goals.active_goals(after)] == [TITLE]
    archived = [g for g in after["archived"] if g["id"] == old["id"]]
    assert len(archived) == 1 and archived[0]["retired"] == goals.RETIRED_UNCITED
    assert out["uncited_archived"] == 1


# ------------------------------------- the late re-run, by the night's own job


def test_THE_ONE_SHOT_reruns_only_the_named_legs_for_the_named_day():
    """The post-landing step: `BRAIN_NIGHTLY_ONCE_AT` + `_ONCE_DATE` +
    `_ONCE_ONLY` run interests, goals and the note again for one robot-day,
    through the window's own `run_window`, resume guard off for those legs."""
    import asyncio

    from brain.scheduler.nightly import ONCE_JOB, WINDOW_JOB, NightlyConfig, NightlyWindow

    owed = TODAY - _dt.timedelta(days=1)
    config = NightlyConfig.from_env({
        "BRAIN_NIGHTLY_ONCE_AT": "10:00", "BRAIN_NIGHTLY_ONCE_DATE": owed.isoformat(),
        "BRAIN_NIGHTLY_ONCE_ONLY": "interests, goals,correspond"})
    assert config.once_date == owed.isoformat()
    assert config.once_only == ("interests", "goals", "correspond")

    class Pool:
        writer = "mind.nightly"
        gateway_call = None

        def __init__(self) -> None:
            self.runs: list[dict] = []

        def faculties(self):
            return []

        def run(self, store, **kw):
            self.runs.append(kw)
            return {"target_date": kw["target_date"].isoformat(), "faculties": []}

    pool = Pool()
    window = NightlyWindow(store=object(), pool=pool, config=config)
    at = _dt.datetime.fromtimestamp(BASE, ZONE)
    asyncio.run(window.run_window(job=ONCE_JOB, at=at))
    assert pool.runs == [{"target_date": owed, "only": config.once_only, "resume": False}]
    pool.runs.clear()
    asyncio.run(window.run_window(job=WINDOW_JOB, at=at))
    assert "only" not in pool.runs[0] and pool.runs[0]["target_date"] != owed


def test_A_LEG_LEFT_OUT_of_the_set_hands_on_its_stamped_outcome_not_a_gap(store):
    from mind.nightly import Faculty

    seen: dict[str, Any] = {}

    def upstream(store, digest, target_date):
        return {"ok": True, "minted": 1}

    def dependant(store, digest, target_date):
        seen.update(gaps=dict(digest.gaps), upstream=dict(digest.upstream))
        return {"ok": True}

    legs = [Faculty(name="a", run=upstream, order=1, timeout_s=5.0),
            Faculty(name="b", run=dependant, deps=("a",), order=2, timeout_s=5.0)]
    day = TODAY - _dt.timedelta(days=1)
    NightlyPool(faculties=legs, runner=inline_runner(None)).run(store, target_date=day)
    seen.clear()
    NightlyPool(faculties=legs, runner=inline_runner(None)).run(
        store, target_date=day, only=["b"], resume=False)
    assert seen["gaps"] == {}, seen
    assert seen["upstream"]["a"]["minted"] == 1
