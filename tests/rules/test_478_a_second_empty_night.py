"""BRIEF 478: a second empty night -- the subject becomes an interest, the goal
cites his turn, the note says something.

`personality.md` section 4 (the inner life: interests, goals) and the night.
The 11-13 nightly (rows 6189491-6189525) made nothing again; each arm here
reproduces one of its causes on the pre-478 code:

* `interests.pass` 6189491 `from_theme` 0 while `state.mind.interests.themes`
  held "Magic: The Gathering" with days ["2026-11-13"], carried by his turn
  24392: the three-day bar (`THEME_DAYS`) withheld a subject he talked about.
* `goals.refused` 6189522 `his_turns` 10 of his 61 voice turns that day: the
  pass read the newest 500 `role=user` rows, and the social layer's 1097
  `overheard` rows were most of them. The two refused goals had no text and
  were never sent back.
* `night.note` 6189525 "The briefing has 3 stories." was a note, and an item.

EVERY DAY IS DERIVED FROM A SEEDED ROW (CLAUDE.md, TESTS): the turns are
stamped from this module's clock reading and each target day is the robot-day
of the turn just seeded.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch, iso
from mind.nightly import Digest as Context

from mind import agenda, briefing, correspond, goals, interests, reach_out

TZ = DEFAULT_TZ
ZONE = ZoneInfo(TZ)
DAY = 86400.0
SESSION = "reachy"
SUBJECT = "Magic: The Gathering"
HIS_WORDS = "So on the Star Trek magic the gathering cards."


def _noon_today() -> float:
    now = _dt.datetime.now(ZONE)
    return now.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


BASE = _noon_today()


def _robot_day(at: float) -> _dt.date:
    return _dt.date.fromisoformat(reach_out.robot_day(at, TZ))


class MemoryStore:
    """`StoreLike`'s four calls over dicts (450's and 471's double). `clock`
    stamps a turn's and a ledger row's `ts`, as the store's own clock does."""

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
        rows = self.turns if table == "turns" else self.ledger
        assert table in ("turns", "ledger"), table
        row = {"id": len(rows) + 1, "ts": iso(self.clock), "writer": writer, **value}
        rows.append(row)
        return row["id"]

    def query(self, table: str, where: dict | None = None, order: str | None = None,
              limit: int | None = None) -> list[dict[str, Any]]:
        where = where or {}
        if table == "state":
            rows = [{"key": k, "json": v["json"]} for k, v in sorted(self.state.items())]
        else:
            source = self.turns if table == "turns" else self.ledger
            rows = [dict(r) for r in source if all(r.get(k) == v for k, v in where.items())]
        if order == "id desc":
            rows.reverse()
        return rows if limit is None else rows[:limit]


@pytest.fixture()
def mem(monkeypatch):
    monkeypatch.delenv(interests.SESSION_ENV, raising=False)
    return MemoryStore()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# ------------------------------------------- (1) one day's subject is enough


def _said(mem: MemoryStore, at: float, text: str) -> tuple[int, _dt.date]:
    mem.clock = at
    turn = mem.append("turns", {"session_id": SESSION, "role": "user",
                                "source": "voice", "text": text}, writer="test.478")
    return turn, _robot_day(at)


def _night(mem: MemoryStore, day: _dt.date, subjects: list[str]) -> dict[str, Any]:
    #: The night runs at 00:45 local after the robot-day it closes.
    after = day + _dt.timedelta(days=1)
    at = _dt.datetime(after.year, after.month, after.day, 0, 45, tzinfo=ZONE).timestamp()
    return interests.nightly(mem, Context(target_date=day, data={"subjects": subjects}),
                             day, tz=TZ, now=at)


def test_ONE_DAYS_CARRIED_SUBJECT_mints_a_WEAK_interest_that_returns_stronger_and_fades(mem):
    """11-13: "Magic: The Gathering" carried by his turn 24392, `from_theme` 0.
    RED on pre-478 code: one day of three is no evidence (`THEME_DAYS`)."""
    first_at = BASE - 6 * DAY
    turn, day = _said(mem, first_at, HIS_WORDS)
    out = _night(mem, day, [SUBJECT, "Mic for meetings"])
    assert out["from_theme"] == 1 and out["added"] == 1, out
    (entry,) = interests.entries(interests.load(mem))
    assert entry["topic"] == SUBJECT
    assert entry["evidence"] == [f"turn:{turn}"]
    weak = entry["charge"]
    assert weak == pytest.approx(interests.INCREMENTS[interests.SOURCE_THEME])
    assert weak < interests.CORE_AT

    #: A re-run of the same night (the once-run) adds nothing twice.
    again = _night(mem, day, [SUBJECT])
    assert again["added"] == 0 and again["seen"] == 1, again
    assert interests.entries(interests.load(mem))[0]["charge"] == pytest.approx(weak)

    #: It RETURNS the next day: stronger than it was.
    turn2, day2 = _said(mem, first_at + DAY, "I opened another magic the gathering pack.")
    out2 = _night(mem, day2, [SUBJECT])
    assert out2["reinforced"] == 1, out2
    (back,) = interests.entries(interests.load(mem))
    stronger = float(back["charge"])
    assert stronger > weak and back["evidence"][-1] == f"turn:{turn2}"

    #: It does NOT return: the nights decay it, and it fades in place.
    _turn3, day3 = _said(mem, first_at + 2 * DAY, "What is on the calendar tomorrow?")
    _night(mem, day3, [SUBJECT])
    faded = interests.entries(interests.load(mem))[0]["charge"]
    assert faded < stronger
    later = day3 + _dt.timedelta(days=int(interests.HALF_LIFE_D) * 3)
    _night(mem, later, [])
    rows = interests.entries(interests.load(mem), status=None)
    assert rows[0]["status"] == interests.FADED, rows


# ------------------------------------------------ (2) the goal cites his turn


class Gateway:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.messages: list[list[dict]] = []

    @property
    def calls(self) -> int:
        return len(self.messages)

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.messages.append(list(messages))
        return self.replies.pop(0)


TITLE = "Find the card list of the Star Trek starter set he opened"
#: The four goals that stood through 11-13, none citing anything.
OLD_TITLES = ("Voice the Atlas Sound recommendation", "Investigate acoustic geolocation risks",
              "Audit internal search tool reliability",
              "Develop a verification protocol for temporal cross-referencing")


def _new(*cites: str, title: str = TITLE) -> dict:
    return {"update": [], "focus": "", "new": [{
        "title": title, "kind": "project", "horizon": "near",
        "motivation": "he opened the box today",
        "next_step": "Look up the starter set's card list tonight",
        "cites": list(cites), "about": "him"}]}


def _his_turn(store, text: str = HIS_WORDS, *, source: str = "voice") -> dict:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": source, "text": text}, writer="test.478")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _goals_night(store, gateway, day):
    return goals.nightly(store, Context(target_date=day, data={"day_summary": "a day"},
                                        gateway=gateway, session_id=SESSION), day)


def _rows(store, source: str, event: str) -> list[dict]:
    rows = store.query("ledger", where={"source": source}, order="id desc", limit=500)
    return [r["json"] for r in rows if r["json"].get("event") == event]


def test_A_GOAL_CITING_HIS_TURN_is_minted_past_a_flood_of_overheard_rows_and_retires_the_old(
        store):
    """11-13: `his_turns` 10 of 61 -- the newest 500 `role=user` rows were the
    social layer's `overheard` ones. RED on pre-478 code: the cited turn is not
    among the sources, so the goal is refused and the old goals stand."""
    turn = _his_turn(store)
    day = _robot_day(epoch(turn["ts"]))
    for n in range(goals.HIS_TURNS_SCAN + 100):
        _his_turn(store, f"overheard chatter {n}", source="overheard")
    #: 11-13's four uncited goals, against a cap of five.
    state = goals.load(store)
    old_at = epoch(turn["ts"]) - 5 * DAY
    old = [goals.mint(state, title=t, now=old_at) for t in OLD_TITLES]
    goals.save(store, state, now=old_at)
    assert all(g is not None and not g.get(goals.CITES_FIELD) for g in old)

    #: BRIEF 508: not "of the Star Trek card sets" -- the one matcher puts
    #: that on TITLE's subject (card, star, trek), a `duplicate`.
    second = "Bring him a short history of the Klingon language"
    reply = _new(f"t{turn['id']}")
    reply["new"].append({**_new(f"t{turn['id']}", title=second)["new"][0]})
    gateway = Gateway(reply)
    out = _goals_night(store, gateway, day)
    assert f"[t{turn['id']}] {HIS_WORDS}" in gateway.messages[0][1]["content"]
    assert out["his_turns"] == 1 and out["minted"] == 2, out
    after = goals.load(store)
    minted = goals.active_goals(after)
    assert [g["title"] for g in minted] == [TITLE, second]
    assert all(g[goals.CITES_FIELD] == [f"t{turn['id']}"] for g in minted)
    archived = {g["id"]: g for g in after["archived"]}
    assert all(archived[g["id"]]["retired"] == goals.RETIRED_UNCITED for g in old)
    assert out["uncited_archived"] == len(OLD_TITLES) and out["new_over_cap"] == 0, out
    system = gateway.messages[0][0]["content"]
    assert "GROW FROM IT" in system and "Never a goal about your own memory" in system


def test_AN_UNCITED_GOAL_is_sent_back_ONCE_and_what_is_still_refused_keeps_its_TEXT(store):
    """11-13: `goals.refused` uncited 2 with no text, never sent back. RED on
    pre-478 code: one call, and the row holds counts only.

    BRIEF 504: his turn is on another subject. "So on the Star Trek magic the
    gathering cards" IS the goal's subject by the one matcher (card, star,
    trek), so the code would cite it itself and nothing is uncited."""
    turn = _his_turn(store, "The kettle boiled over again this morning.")
    day = _robot_day(epoch(turn["ts"]))
    gateway = Gateway(_new(), _new())
    out = _goals_night(store, gateway, day)
    assert gateway.calls == 2, gateway.messages
    resend = gateway.messages[1]
    assert resend[-2]["role"] == "assistant" and "REFUSED" in resend[-1]["content"]
    assert TITLE in resend[-1]["content"]
    assert out["minted"] == 0 and out["refused"] == 1 and out["resent"] is True, out
    (row,) = _rows(store, goals.LEDGER_SOURCE, goals.REFUSED_EVENT)
    assert row["uncited"] == 1 and row["resent"] is True
    (refused,) = row[goals.REFUSED_GOALS_FIELD]
    assert refused["title"] == TITLE and refused["why"] == goals.REFUSED_UNCITED
    #: The empty pass keeps the model's own answers, for the DONE to show.
    (passed,) = _rows(store, goals.LEDGER_SOURCE, goals.PASS_EVENT)
    assert TITLE in passed[goals.ANSWER_FIELD] and TITLE in passed[goals.RESEND_ANSWER_FIELD]

    #: The resend that cites his turn is minted, and only once sent.
    gateway = Gateway(_new(), _new(f"t{turn['id']}"))
    out = _goals_night(store, gateway, day)
    assert gateway.calls == 2 and out["minted"] == 1 and out["refused"] == 0, out


# ------------------------------------------- (3) the briefing is not a note


def test_A_NIGHT_WITH_ONLY_THE_BRIEFING_writes_NO_note_and_its_row_says_EMPTY(store):
    """11-13: `night.note` 6189525, "The briefing has 3 stories.", offered as an
    item. RED on pre-478 code: that sentence is the note."""
    left = BASE - DAY
    store.append("ledger", {"source": correspond.PERCEPTION_SOURCE, "json": {
        "event": correspond.EV_LEAVE, "at": iso(left), "key": "id:Ryan",
        "identity": "Ryan"}}, writer="perception.room")
    assert correspond.BRIEFING_EVENT[0] == briefing.LEDGER_SOURCE
    store.append("ledger", {"source": correspond.BRIEFING_EVENT[0], "json": {
        "event": correspond.BRIEFING_EVENT[1], "at": left + 1800.0, "headlines": 3}},
        writer="test.478")
    night = left + 5 * 3600.0
    out = correspond.compose(store, now=night)
    note = correspond.note(store)
    assert note["text"] == "" and note[correspond.EMPTY_FIELD] is True, note
    assert out["item"] is False and out[correspond.EMPTY_FIELD] is True, out
    assert [r for r in agenda.load(store, now=night).get("items") or ()
            if r.get("origin") == correspond.ORIGIN] == []
    (row,) = _rows(store, correspond.LEDGER_SOURCE, correspond.EVENT)
    assert row[correspond.EMPTY_FIELD] is True and row["stories"] == 3, row


# ------------------------------------------- the once-run, set by the tool


def test_THE_ONCE_RUNS_LEGS_can_be_set_by_brain_env_set_with_a_plus():
    """`tools/brain_env_set.py` refuses a comma (CURRENT: "`brain_env_set`
    refuses commas"), so 471's `interests,goals,correspond` needed a hand edit.
    RED on pre-478 code: `+` is not a separator."""
    import importlib.util
    from pathlib import Path

    from brain.scheduler.nightly import NightlyConfig

    tool = Path(__file__).resolve().parents[2] / "tools" / "brain_env_set.py"
    spec = importlib.util.spec_from_file_location("brain_env_set_478", tool)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    value = "interests+goals+correspond"
    #: BRIEF 493: the tool takes the comma too now; `+` stays a separator.
    assert module.VALUE_RE.match(value) and module.VALUE_RE.match(value.replace("+", ","))
    config = NightlyConfig.from_env({"BRAIN_NIGHTLY_ONCE_ONLY": value})
    assert config.once_only == ("interests", "goals", "correspond")
    assert NightlyConfig.from_env({"BRAIN_NIGHTLY_ONCE_ONLY": "interests, goals"}
                                  ).once_only == ("interests", "goals")
