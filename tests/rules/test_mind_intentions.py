"""Intentions' rules: the robot's own ledger, and the reconcile of the other.

`docs/rules/mind-faculties.md` s8, and s4.5's `intents` row. Section references
are in each docstring as `[s8]`.

The two ledgers share a word and nothing else: `mind.intentions` is what the
robot will do, `mind.route_intents_durable` is what somebody else said they
would (migration 0007's and 0008's headers say the same). Half these tests are
here to keep them apart.
"""

from __future__ import annotations

import datetime as _dt
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import read_state, write_state
from mind.nightly import Digest as Context

from mind import becoming, intentions
from mind import route as route_engine

TZ = ZoneInfo("America/Vancouver")
DAY = date(2026, 9, 6)


def at(hour: int, minute: int = 0, *, day: date = DAY) -> float:
    return _dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp()


NOON = becoming.ref_epoch(DAY)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class Gateway:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.calls.append({"consumer": consumer, "messages": messages,
                           "deadline_s": deadline_s})
        if not self.replies:
            raise RuntimeError("no reply queued")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


DIGEST = {
    "day_summary": "Ryan watered the plants and talked about the shelf.",
    "events": ["the plants were watered"],
    "people": [], "emotional_texture": "", "themes": [], "reactions": [],
    "questions": [], "intentions": [],
}


def ctx(gateway=None, data=None, day: date = DAY) -> Context:
    return Context(target_date=day, data=dict(data if data is not None else DIGEST),
                   gateway=gateway)


def lived(store, rows: list[dict]) -> None:
    write_state(store, "mind.lived", {"rows": rows}, writer="t")


# ------------------------------------------------------------- constants


def test_the_constants():
    """[s8] the numbers in the section's table."""
    assert intentions.MAX_AGE_DAYS == 14                    # "no immortal triggers"
    assert intentions.KEEP_NON_OPEN == 48                   # 2 x 24
    assert intentions.DEFAULT_REFRACTORY_S == 3600
    assert (intentions.DO_CHARS, intentions.ID_CHARS, intentions.NOTE_CHARS,
            intentions.QUOTE_CHARS) == (300, 48, 200, 200)
    assert (intentions.MINT_PER_RUN, intentions.MINT_LIVED_WINDOW,
            intentions.MINT_ACTION_CHARS) == (1, 8, 110)
    assert intentions.MINT_REFRACTORY_S == 86400
    assert intentions.MINT_EXPIRES_DAYS == 14
    assert intentions.MINT_PERSON == "ryan"
    #: BRIEF 590: `DURABLE_OPEN_KEEP` (20) is gone; no count cuts an open row.
    assert (intentions.DURABLE_MAX_AGE_DAYS, intentions.DURABLE_HISTORY_KEEP) == (14, 10)
    assert not hasattr(intentions, "DURABLE_OPEN_KEEP")


def test_the_two_ledgers_are_kept_apart():
    """[s8] "Two ledgers": `intentions.json` is the robot's own, and
    `iv_intents_durable.json` is what someone else said they would do. The
    ledger sources say the same thing -- 0008's `intentions` and 0007's
    `intent`."""
    assert intentions.STATE == "mind.intentions"
    assert intentions.LEDGER_SOURCE == "intentions"
    assert intentions.DURABLE_STATE == route_engine.DURABLE_STATE \
        == "mind.route_intents_durable"
    assert intentions.DURABLE_LEDGER_SOURCE == route_engine.LEDGER_SOURCE == "intent"


def test_the_record_carries_every_field():
    """[s8] `intentions.py:124-129`."""
    row = intentions.new_intention("water the plants tonight", date=DAY.isoformat(),
                                   now=NOON)
    for field in ("id", "do", "trigger", "fire_mode", "origin", "stakes", "created_by",
                  "status", "created_at", "created_ts", "last_fired_ts", "fired_count",
                  "quote", "speaker_verified"):
        assert field in row
    assert row["id"] == "water the plants tonight"          # the slug of `do`
    assert row["trigger"]["refractory_s"] == intentions.DEFAULT_REFRACTORY_S
    assert row["status"] == "open" and row["fired_count"] == 0


def test_the_id_is_the_slug_of_do_capped_at_forty_eight():
    """[s8] "id (slug of `do`, ≤48)"."""
    assert len(intentions.intention_id("x" * 200)) == intentions.ID_CHARS


# ------------------------------------------------------------ add and fire


def test_add_is_idempotent_by_id_and_keeps_the_fired_count(store):
    """[s8] "idempotent by id (replace, keep fired_count)"."""
    row = intentions.new_intention("water the plants", date=DAY.isoformat(), now=NOON)
    intentions.add(store, row)
    intentions.fired(store, row["id"], now=NOON, note="done")
    assert intentions.load(store)["intentions"][0]["fired_count"] == 1

    again = intentions.new_intention("water the plants", date=DAY.isoformat(), now=NOON,
                                     fire_mode="recurring")
    intentions.add(store, again)
    rows = intentions.load(store)["intentions"]
    assert len(rows) == 1
    assert rows[0]["fire_mode"] == "recurring" and rows[0]["fired_count"] == 1


def test_firing_once_closes_the_intention_and_recurring_does_not(store):
    """[s8] "stamps ts, count, note[:200]; `once` → status `fired`"."""
    once = intentions.new_intention("say good night", date=DAY.isoformat(), now=NOON)
    intentions.add(store, once)
    fired = intentions.fired(store, once["id"], now=NOON, note="x" * 400)
    assert fired["status"] == "fired" and fired["last_fired_ts"] == NOON
    assert len(fired["note"]) == intentions.NOTE_CHARS

    recurring = intentions.new_intention("check the door", date=DAY.isoformat(), now=NOON,
                                         fire_mode="recurring")
    intentions.add(store, recurring)
    assert intentions.fired(store, recurring["id"], now=NOON)["status"] == "open"
    assert intentions.fired(store, "no-such-id", now=NOON) is None


def test_the_cap_keeps_every_open_row():
    """[s8] "the file keeps every open row plus the most recent non-open rows up
    to 2×24 total" -- "a blunt tail-slice could drop an OPEN intention"."""
    rows = [{"id": f"open-{i}", "status": "open", "created_ts": i} for i in range(60)]
    rows += [{"id": f"done-{i}", "status": "fired", "created_ts": 1000 + i}
             for i in range(60)]
    capped = intentions.cap(rows)
    assert len([r for r in capped if r["status"] == "open"]) == 60
    assert len(capped) == 60                                # no budget left for the rest

    rows = [{"id": "open-1", "status": "open", "created_ts": 0}]
    rows += [{"id": f"done-{i}", "status": "fired", "created_ts": i} for i in range(60)]
    capped = intentions.cap(rows)
    assert len(capped) == 1 + (intentions.KEEP_NON_OPEN - 1)
    assert capped[-1]["id"] == "done-59"                    # the most recent survive


def test_the_sweep_expires_on_age_and_on_expires_ts_against_the_target_date(store):
    """[s8] "an open intention older than 14 days is swept to `expired`; also
    past `expires_ts`" -- and [D3] the age is measured from the target date, not
    from wall-clock now."""
    old = intentions.new_intention("an old plan", date="2026-08-01", now=at(12,
                                                                            day=date(2026, 8, 1)))
    fresh = intentions.new_intention("a fresh plan", date="2026-09-05", now=NOON - 86400)
    expiring = intentions.new_intention("a timed plan", date="2026-09-05", now=NOON - 86400,
                                        trigger={"expires_ts": NOON - 3600})
    for row in (old, fresh, expiring):
        intentions.add(store, row)
    expired = intentions.sweep(store, DAY)
    assert set(expired) == {old["id"], expiring["id"]}
    rows = {r["id"]: r for r in intentions.load(store)["intentions"]}
    assert rows[fresh["id"]]["status"] == "open"
    assert rows[old["id"]]["status"] == "expired"


# --------------------------------------------------------- the mint


def test_the_mint_takes_the_newest_eight_unminted_live_plans(store):
    """[s8] "≤1 per run from the newest 8 un-minted live lived plans"."""
    lived(store, [{"turn_id": f"t{i}", "type": "plan", "statement": f"plan {i}", "ts": i}
                  for i in range(12)]
          + [{"turn_id": "done", "type": "plan", "statement": "x", "fulfilled": True},
             {"turn_id": "minted", "type": "plan", "statement": "y", "minted": True},
             {"turn_id": "note", "type": "mention", "statement": "z"}])
    plans = intentions.lived_plans(store, DAY)
    assert len(plans) == intentions.MINT_LIVED_WINDOW
    assert [p["turn_id"] for p in plans] == [f"t{i}" for i in range(4, 12)]


def test_a_mint_that_cites_nothing_listed_is_dropped():
    """[s8] "dropped unless it cites a listed plan and has terms"."""
    plans = [{"turn_id": "t1", "statement": "water the plants tonight"}]
    assert intentions.accept_mint({"intention": None}, plans) is None
    assert intentions.accept_mint({"intention": {"turn_id": "t9", "classes": ["plant"],
                                                 "verbs": ["water"], "action": "a"}},
                                  plans) is None
    assert intentions.accept_mint({"intention": {"turn_id": "t1", "classes": [],
                                                 "verbs": [], "action": "a"}},
                                  plans) is None
    assert intentions.accept_mint({"intention": {"turn_id": "t1", "classes": ["plant"],
                                                 "verbs": ["water"], "action": ""}},
                                  plans) is None
    good = intentions.accept_mint({"intention": {"turn_id": "t1", "classes": ["plant"],
                                                 "verbs": ["water"], "action": "x" * 300}},
                                  plans)
    assert good is not None and len(good["action"]) == intentions.MINT_ACTION_CHARS


def test_a_minted_intention_carries_the_rules_shape(store):
    """[s8] "id `self-lived-<turn>`, person ryan, once, refractory 86400 s,
    expires 14 d, origin self, stakes relational, created_by `lived:<turn>`" --
    "(#5) passive, fired only as a NOTE hint" (2026-06-30)."""
    lived(store, [{"turn_id": "t1", "type": "plan", "statement": "water the plants",
                   "quote": "I'll water the plants tonight", "ts": 1}])
    store.set("speaker_bindings", "e1:1:spk-1", {"name": "ryan", "confidence": 0.9,
                                                 "bound_by": "test"}, writer="t")
    gateway = Gateway({"intention": {"turn_id": "t1", "classes": ["plants"],
                                     "verbs": ["water"], "action": "remind him"}})
    outcome = intentions.nightly_mint(store, ctx(gateway), DAY)
    assert outcome["minted"] == "self-lived-t1"
    row = intentions.load(store)["intentions"][0]
    assert row["trigger"] == {"kind": "event", "verbs": ["water"], "classes": ["plants"],
                              "refractory_s": intentions.MINT_REFRACTORY_S,
                              "person": "ryan",
                              "expires_ts": NOON + intentions.MINT_EXPIRES_DAYS * 86400}
    assert (row["fire_mode"], row["origin"], row["stakes"]) == ("once", "self",
                                                                "relational")
    assert row["created_by"] == "lived:t1"
    assert "self_intentions" in becoming.load_row(store)["integrated"]


def test_at_most_one_intention_a_run(store):
    """[s8] "≤1 per run"."""
    lived(store, [{"turn_id": "t1", "type": "plan", "statement": "a", "ts": 1},
                  {"turn_id": "t2", "type": "plan", "statement": "b", "ts": 2}])
    gateway = Gateway({"intention": {"turn_id": "t1", "classes": ["c"], "verbs": ["v"],
                                     "action": "do it"}})
    intentions.nightly_mint(store, ctx(gateway), DAY)
    assert len(intentions.load(store)["intentions"]) == 1
    assert len(gateway.calls) == 1


def test_with_no_lived_engine_the_mint_records_a_gap_and_still_sweeps(store):
    """[s15 unported] "lived" is first in becoming's RUN_ORDER and has no owner
    in this slice, so the mint says so rather than inventing a plan."""
    old = intentions.new_intention("an old plan", date="2026-08-01",
                                   now=at(12, day=date(2026, 8, 1)))
    intentions.add(store, old)
    outcome = intentions.nightly_mint(store, ctx(Gateway()), DAY)
    assert outcome["minted"] is None and outcome["expired"] == [old["id"]]
    assert "no lived-capture engine" in outcome["gap"]
    assert becoming.load_row(store)["gaps"]["self_intentions"] == outcome["gap"]


# ------------------------------------------------------- the speaker gate


def test_the_speaker_gate_fails_closed(store):
    """[s8, E5c] "the quote rides only if the source turn resolves to `ryan` ...
    DB error → not verified" -- Ryan-approved 2026-07-02, "the fired ask renders
    HIS words, never the model's paraphrase", hardened to fail closed
    2026-07-03."""
    assert intentions.speaker_is_ryan(store, {"speaker": "ryan"}) is True
    assert intentions.speaker_is_ryan(store, {}) is False
    ryan_4 = {"speaker": "spk-1", "speaker_epoch": "e1", "turn_seq": 4}
    assert intentions.speaker_is_ryan(store, ryan_4) is False   # no binding

    # Task 34 Part C.2: the key is `<epoch>:<turn_seq>:<tag>`, so a turn
    # missing either half has no key and the gate refuses it outright. That is
    # the fail-closed this gate was hardened for, applied to the one read left
    # in this tree that could have reached an inheritable row.
    assert intentions.speaker_is_ryan(store, {"speaker": "spk-1"}) is False
    assert intentions.speaker_is_ryan(
        store, {"speaker": "spk-1", "turn_seq": 4}) is False
    assert intentions.speaker_is_ryan(
        store, {"speaker": "spk-1", "speaker_epoch": "e1"}) is False

    # Migration 0013: a binding says which turns it speaks for, and one that
    # does not say is not a verification (see the floor test below).
    store.set("speaker_bindings", "e1:4:spk-1", {"name": "ryan", "confidence": 0.9,
                                                 "bound_by": "diarizer",
                                                 "seq_floor": 4}, writer="t")
    assert intentions.speaker_is_ryan(store, ryan_4) is True
    assert intentions.speaker_is_ryan(
        store, {"speaker": "spk-1", "speaker_epoch": "e1", "turn_seq": 5}) is False, (
        "the NEXT utterance builds its own key and inherits nothing")
    store.set("speaker_bindings", "e1:4:spk-2", {"name": "sam", "confidence": 0.9,
                                                 "bound_by": "diarizer",
                                                 "seq_floor": 4}, writer="t")
    assert intentions.speaker_is_ryan(
        store, {"speaker": "spk-2", "speaker_epoch": "e1", "turn_seq": 4}) is False

    class Broken:
        def get(self, table, key):
            raise RuntimeError("the database is locked")

    assert intentions.speaker_is_ryan(Broken(), ryan_4) is False


def test_the_seq_floor_half_of_the_gate_has_a_column_to_read(store):
    """[s8] "the latest binding with `seq_floor <= seq`", which now runs.

    THIS TEST USED TO RECORD A DIFFERENCE. `speaker_bindings` was `name`,
    `face_id`, `confidence`, `bound_by` and no `seq_floor`, so the field this
    gate reads was always `None`, the guard always passed, and a binding
    written at 03:00 could claim a turn spoken at 02:00 -- for two months, and
    task 34 Part C found it. Migration 0013 adds the column, every writer of a
    binding sets it, and the rule reads as it was written.

    The whole path -- the writers, the order, the one row already on the robot
    -- is `tests/rules/test_speaker_binding_seq_floor.py`. What is here is the
    gate's own half of it.
    """
    import sqlite3

    conn = sqlite3.connect(str(store.path))
    try:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(speaker_bindings)")}
    finally:
        conn.close()
    assert "seq_floor" in columns

    store.set("speaker_bindings", "e1:4:spk-1", {"name": "ryan", "seq_floor": 4},
              writer="t")
    assert intentions.speaker_is_ryan(
        store, {"speaker": "spk-1", "speaker_epoch": "e1", "turn_seq": 4}) is True
    # Part C.2: the floor and the key now name the same turn, so the two halves
    # agree by construction and the interesting cases are the ones where a row
    # DISAGREES with itself -- a fixture, or a writer with a bug.
    assert intentions.speaker_is_ryan(
        _RowStore({"name": "ryan", "seq_floor": 10}),
        {"speaker": "spk-1", "speaker_epoch": "e1", "turn_seq": 4}) is False, (
        "a row whose floor is past the turn that reached it is not believed")
    assert intentions.speaker_is_ryan(
        _RowStore({"name": "ryan"}),
        {"speaker": "spk-1", "speaker_epoch": "e1", "turn_seq": 4}) is False, (
        "and a row that cannot say which turns it speaks for has not met the "
        "rule: fail closed, the way this gate was hardened on 2026-07-03")


class _RowStore:
    def __init__(self, row: dict) -> None:
        self.row = row

    def get(self, table: str, key: str) -> dict:
        return self.row


def test_an_unverified_quote_does_not_ride(store):
    """[s8] the quote is dropped, not the intention."""
    lived(store, [{"turn_id": "t1", "type": "plan", "statement": "water the plants",
                   "quote": "I'll water the plants", "speaker": "spk-9", "ts": 1}])
    gateway = Gateway({"intention": {"turn_id": "t1", "classes": ["plants"],
                                     "verbs": ["water"], "action": "remind him"}})
    intentions.nightly_mint(store, ctx(gateway), DAY)
    row = intentions.load(store)["intentions"][0]
    assert row["speaker_verified"] is False and row["quote"] == ""


# ------------------------------------------------- the durable reconcile


def durable(store, rows: list[dict]) -> None:
    write_state(store, intentions.DURABLE_STATE, {"intents": rows}, writer="t")


def test_open_rows_older_than_fourteen_days_expire_deterministically(store):
    """[s4.5, intents] "open items older than 14 days → `expired`
    deterministically"; no model call is needed for that half."""
    durable(store, [
        {"id": "old", "ts": NOON - 15 * 86400, "date": "2026-08-22", "speaker": "ryan",
         "intent": "fix the shelf", "status": "open"},
        {"id": "new", "ts": NOON - 86400, "date": "2026-09-05", "speaker": "ryan",
         "intent": "water the plants", "status": "open"},
    ])
    outcome = intentions.reconcile_durable(store, ctx(Gateway({"done": [], "due": []})),
                                           DAY)
    rows = {r["id"]: r for r in read_state(store, intentions.DURABLE_STATE)["intents"]}
    assert outcome["expired"] == ["old"]
    assert rows["old"]["status"] == "expired" and rows["old"]["resolved_on"] == \
        DAY.isoformat()
    assert rows["new"]["status"] == "open"


def test_with_nothing_open_the_history_is_trimmed_and_no_call_is_made(store):
    """[s4.5, intents] "if none open, keep the last 10 non-open and return"."""
    durable(store, [{"id": f"done-{i}", "status": "resolved", "ts": NOON - i}
                    for i in range(20)])
    gateway = Gateway()                      # any call would raise
    outcome = intentions.reconcile_durable(store, ctx(gateway), DAY)
    assert outcome["why"] == "nothing open" and gateway.calls == []
    kept = read_state(store, intentions.DURABLE_STATE)["intents"]
    assert len(kept) == intentions.DURABLE_HISTORY_KEEP


def test_done_resolves_and_due_flags(store):
    """[s4.5, intents] "done → `resolved`+`resolved_on`, due → `due: true`"."""
    durable(store, [
        {"id": "a", "ts": NOON - 3600, "speaker": "ryan", "intent": "water the plants",
         "status": "open", "when_hint": "tonight"},
        {"id": "b", "ts": NOON - 3600, "speaker": "ryan", "intent": "fix the shelf",
         "status": "open", "when_hint": "this week"},
        {"id": "c", "ts": NOON - 3600, "speaker": "ryan", "intent": "call the plumber",
         "status": "open", "when_hint": "monday"},
    ])
    gateway = Gateway({"done": ["a"], "due": ["b"]})
    outcome = intentions.reconcile_durable(store, ctx(gateway), DAY)
    rows = {r["id"]: r for r in read_state(store, intentions.DURABLE_STATE)["intents"]}
    assert outcome["done"] == ["a"] and outcome["due"] == ["b"]
    assert rows["a"]["status"] == "resolved" and rows["a"]["resolved_on"] == DAY.isoformat()
    assert rows["b"].get("due") is True and rows["b"]["status"] == "open"
    assert rows["c"].get("due") is None
    body = gateway.calls[0]["messages"][1]["content"]
    assert DIGEST["day_summary"] in body and "the plants were watered" in body
    assert "intents" in becoming.load_row(store)["integrated"]
    rows = [r["json"] for r in store.query("ledger", where={"source": "intent"})]
    assert rows[-1]["event"] == "reconcile"


def test_the_write_keeps_ten_history_and_every_open_row(store):
    """[s4.5, intents] "write last 10 history + last 20 open". BRIEF 590 (was
    `test_the_write_keeps_ten_history_and_twenty_open`): every open row is
    kept; the history stays at its last ten."""
    durable(store, [{"id": f"open-{i}", "ts": NOON - 3600, "status": "open",
                     "intent": f"thing {i}"} for i in range(30)]
            + [{"id": f"done-{i}", "ts": NOON - 3600, "status": "resolved"}
               for i in range(30)])
    intentions.reconcile_durable(store, ctx(Gateway({"done": [], "due": []})), DAY)
    kept = read_state(store, intentions.DURABLE_STATE)["intents"]
    assert len([r for r in kept if r["status"] == "open"]) == 30
    assert len([r for r in kept if r["status"] != "open"]) == \
        intentions.DURABLE_HISTORY_KEEP


def test_a_failed_reconcile_call_records_the_gap_and_keeps_the_rows(store):
    """[D1] "run with what exists and record the gap"."""
    durable(store, [{"id": "a", "ts": NOON - 3600, "status": "open", "intent": "x"}])
    outcome = intentions.reconcile_durable(store, ctx(None), DAY)
    assert outcome["done"] == [] and outcome["open"] == 1
    assert becoming.load_row(store)["gaps"]["intents"].startswith("no gateway")


def test_rows_without_an_id_get_one(store):
    """The route appends `{ts, date, speaker, text, intent, when_hint, status}`
    (rule 147) with no id; the reconcile needs one to name a row to the model."""
    durable(store, [{"ts": NOON - 3600, "speaker": "ryan",
                     "intent": "water the plants tonight", "status": "open"}])
    _, rows = intentions.durable_rows(store)
    assert rows[0]["id"] == "water the plants tonight"


def test_both_intent_faculties_are_registered_in_the_rules_order():
    """[s4.4] `intents` sits between rituals and episodic; `self_intentions` is
    last ("mints from today's fresh lived plans")."""
    from mind import faculties as faculty_registry

    registered = {f.name: f for f in faculty_registry.assemble()}
    assert registered["intentions"].run is intentions.reconcile_durable
    assert registered["self_intentions"].run is intentions.nightly_mint
    assert registered["rituals"].order < registered["intentions"].order \
        < registered["episodic"].order < registered["self_intentions"].order
