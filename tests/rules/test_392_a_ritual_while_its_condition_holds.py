"""BRIEF 392: a ritual is raised only while its condition holds, and the record
the robot cites exists.

THE DEFECT, as read on gx10-1 2026-11-07 (read-only): turn 19085 at 16:23:43Z
was a remark raised from the agenda item `ritual:-:welcome back`, written by
the 48-hour `welcome-back` ritual; the beat the raise actually CLAIMED was
morning-greeting (`perform._claim_ritual` fired whichever beat was
selectable), and the frame quoted "welcome back". Ryan's real gap was about 7 h
(`person.leave` 09:20:40Z, `person.enter` 16:08:46Z). The model said "a week",
then "I last saw you last Saturday ... my daily notes, kept by the nightly
pass": `mind.people.ryan.last_seen` read 2026-11-05 (written only by the
nightly, from a column perception overwrites), was never rendered, the memory
dir did not exist, and the prelude's guard still said nightly notes followed.

THE FIXTURES CALL THE WRITERS: the rituals through `empty_state` + `save`, the
person's record through `people.new_record` + `people.save`, every sighting
through the brain's own consumer (`presence.parse` of a `person.enter` row,
then `presence.note_sighting`), the agenda item through `agenda.collect`
asking the faculty. Every instant is derived from `SEEDED_ON` (the day the
ritual rows are created), never compared with the wall clock.

PRIVACY: nothing of Ryan's words; the remark is this file's own.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import presence
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.store import Store

from mind import agenda, becoming, people, rituals

TZ = ZoneInfo("America/Vancouver")
TZ_NAME = "America/Vancouver"
SEEDED_ON = date(2026, 10, 2)
SESSION = "reachy"
SAID = "There you are."
KEY = "id:Ryan"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def local(day: date, hour: int, minute: int = 0) -> float:
    return _dt.datetime(day.year, day.month, day.day, hour, minute,
                        tzinfo=TZ).timestamp()


def seed(store: Any) -> None:
    assert rituals.save(store, rituals.empty_state(date=SEEDED_ON.isoformat()))
    store.set("entities", KEY, {"kind": "person", "label": "Ryan"},
              writer="perception")
    state = people.load(store)
    state["people"]["ryan"] = people.new_record("ryan", date=SEEDED_ON.isoformat())
    assert people.save(store, state)


def sighting(store: Any, event: str, at: float, *, identity: str | None = "Ryan") -> Any:
    """One room event through the brain's OWN consumer: ledger row -> parse -> note."""
    from mind.common import iso

    payload = {"event": event, "at": iso(at), "key": KEY, "identity": identity,
               "pid": "p392"}
    row_id = store.append("ledger", {"source": "perception", "json": payload},
                          writer="perception.room")
    wake = presence.parse(payload, row_id=int(row_id or 1), ts=at)
    assert wake is not None and not wake.speaks, wake
    #: Pre-392 the consumer had no sighting writer at all; the row is still
    #: written, so the arms below fail on what the robot DID, not on a name.
    note = getattr(presence, "note_sighting", None)
    return note(store, wake) if note is not None else None


def welcome_item(store: Any, *, now: float) -> Any:
    offered = {i.subject: i for i in rituals.agenda_items(store, now=now, tz=TZ_NAME)}
    item = offered["welcome-back"]
    agenda.collect(store, now=now, writers=(rituals,), tz=TZ_NAME)
    return item


def decision_for(item: Any) -> dict[str, Any]:
    return {"act": True, "rung": social_rows.RUNG_WORDS, "why": "arrival",
            "agenda_id": item.ident(), "source": "agenda", "subject": item.subject,
            "origin": item.origin, "target": item.target, "value": 9.0,
            "who": item.target}


class _Engine:
    """`submit`, writing the rows the real one writes, and keeping the turn."""

    def __init__(self, store: Any) -> None:
        self.store, self.turns = store, []

    async def submit(self, turn: Any):
        from brain.turn.states import Admission

        self.turns.append(turn)
        for state in ("PENDING", "FINAL"):
            self.store.append("runs", {"run_id": "r392", "session_id": SESSION,
                                       "state": state}, writer="brain.turn.engine")
        self.store.append("turns", {"session_id": SESSION, "turn_seq": 2,
                                    "role": "assistant", "text": SAID,
                                    "run_id": "r392"}, writer="brain.turn.engine")
        return "r392", Admission.RUN_NOW


def raise_it(store: Any, item: Any, *, at: float) -> tuple[dict[str, Any], _Engine]:
    engine = _Engine(store)
    result = asyncio.run(perform_mod.perform(
        decision_for(item), store=store, engine=engine, speech_enabled=True,
        rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION,
        present=[KEY], now=at))
    return result, engine


def item_row(store: Any, item: Any) -> dict[str, Any]:
    rows = [r for r in agenda.load(store).get("items") or ()
            if str(r.get("id")) == item.ident()]
    assert len(rows) == 1, rows
    return rows[0]


# ---------------------------------------------------------------- (1) the raise


def test_a_welcome_back_raised_at_a_7_hour_gap_is_REFUSED_and_its_item_MARKED(store):
    """The 11-07 shape: seen in the morning, back 7 h later, welcome-back raised.

    Pre-392 this claimed morning-greeting (in its window, not yet fired) and
    asked for words framed "welcome back"."""
    seed(store)
    day = SEEDED_ON + _dt.timedelta(days=1)
    sighting(store, "person.enter", local(day, 1, 10))
    sighting(store, "person.leave", local(day, 1, 20))
    back = local(day, 8, 20)  # 7 h later, inside morning-greeting's window
    sighting(store, "person.enter", back)
    item = welcome_item(store, now=back)

    result, engine = raise_it(store, item, at=back + 60)

    assert result["performed"] is False, result
    assert result["reason"] == perform_mod.REFUSAL_RITUAL_CONDITION, result
    assert engine.turns == [], "words were asked for a welcome back after 7 h"
    assert result["condition"]["absence_h"] == pytest.approx(7.0, abs=0.01)
    assert result["condition"]["threshold_h"] == 48.0
    row = item_row(store, item)
    assert row.get(agenda.SUPERSEDED_FIELD) == agenda.SUPERSEDED_CONDITION, row
    assert row.get("condition", {}).get("min_absence_hours") == 48.0, (
        f"the item must carry the condition that justified it: {row}")
    #: and no OTHER beat was claimed in its name
    beats = {r["id"]: r for r in rituals.load(store)["rituals"]}
    assert beats["morning-greeting"]["last_fired"] is None, beats["morning-greeting"]
    health = rituals.raise_health(store)
    assert health["refused_condition"] == 1 and health["raised"] == 0, health
    assert health["refused_by"] == {rituals.COND_ABSENCE_SHORT: 1}, health
    #: and the superseded item is not offered again while its supersede's
    #: pressure is over its want (BRIEF 486: was the recheck hour)
    assert agenda.due_refusal(agenda.load(store), row, now=back + 120,
                              moment=None, present=[KEY]) == agenda.DUE_CONDITION_PRESSURE


def test_a_welcome_back_raised_at_a_50_hour_gap_is_RAISED_with_50_hours_in_its_cause(store):
    seed(store)
    day = SEEDED_ON + _dt.timedelta(days=1)
    sighting(store, "person.leave", local(day, 12, 0))
    back = local(day, 12, 0) + 50 * 3600.0
    sighting(store, "person.enter", back)
    item = welcome_item(store, now=back)

    result, engine = raise_it(store, item, at=back + 60)

    assert result["performed"] is True, result
    assert len(engine.turns) == 1
    frame = str(engine.turns[0].system_context or "")
    assert "50 hours" in frame, frame
    assert item.subject in frame, frame
    beats = {r["id"]: r for r in rituals.load(store)["rituals"]}
    assert beats["welcome-back"]["last_fired"] == back + 60, beats["welcome-back"]
    health = rituals.raise_health(store)
    assert health["raised"] == 1 and health["refused_condition"] == 0, health
    assert health["last_raised"]["absence_h"] == pytest.approx(50.0, abs=0.01)


# ------------------------------------------------------------ (2) the record


def test_a_person_enter_updates_last_seen_and_the_self_state_renders_it_in_the_robots_zone(
        store):
    from brain.context.blocks import render_self

    seed(store)
    day = SEEDED_ON + _dt.timedelta(days=3)
    before = local(day, 8, 40)
    sighting(store, "person.enter", local(day, 8, 0))
    sighting(store, "person.leave", before)
    back = local(day, 15, 5)
    #: a re-keyed enter carries no identity: resolved through `entities`
    assert sighting(store, "person.enter", back, identity=None) == "ryan"

    record = people.load(store)["people"]["ryan"]
    assert record["last_seen"] == day.isoformat(), record
    assert record["last_seen_at"].startswith(f"{day.isoformat()}T15:05"), record
    assert record["absence_h"] == pytest.approx((back - before) / 3600.0, abs=0.01)

    from mind.common import iso

    room = {"ts": iso(back + 30), "roster": [{"key": KEY, "identity": "Ryan"}]}
    state = {"mind.people": people.load(store), "room_now": room}
    text = render_self(state, now=back + 30, budget=None, tz=TZ_NAME)
    assert "You last saw Ryan today 08:40" in text, text
    assert "back 15:05" in text, text


def test_a_sighting_never_moves_the_record_backwards_and_the_nightly_only_forward(store):
    seed(store)
    day = SEEDED_ON + _dt.timedelta(days=2)
    sighting(store, "person.enter", local(day, 9, 0))
    sighting(store, "person.enter", local(day, 7, 0))  # a replayed older row
    record = people.load(store)["people"]["ryan"]
    assert record["last_seen_at"].startswith(f"{day.isoformat()}T09:00"), record
    assert people.seen_live_on(people.load(store), day) == {"ryan"}


# ----------------------------------------------------------- (3) the notes


def test_the_prelude_with_no_note_files_has_no_notes_line(tmp_path):
    from brain.context.prelude import UNTRUSTED_GUARD, render_prelude

    day = SEEDED_ON
    empty = render_prelude(tmp_path / "memory", service_day=day)
    assert UNTRUSTED_GUARD not in empty.text, empty.text
    assert "memory notes" not in empty.text

    (tmp_path / "memory").mkdir()
    (tmp_path / "memory" / f"{day.isoformat()}.md").write_text("- Around: Ryan\n")
    one = render_prelude(tmp_path / "memory", service_day=day)
    assert UNTRUSTED_GUARD in one.text and len(one.sources) == 1
    assert one.text.index(UNTRUSTED_GUARD) < one.text.index("```")


def test_the_nightly_digest_writes_a_note_into_the_dir_it_names(store, monkeypatch):
    from brain.context.prelude import default_memory_root, render_prelude

    from mind import daynotes

    monkeypatch.delenv(daynotes.MEMORY_DIR_ENV, raising=False)
    seed(store)
    day = SEEDED_ON + _dt.timedelta(days=4)
    sighting(store, "person.enter", local(day, 10, 0))
    #: and a sighting after local midnight, before the pass, as on 11-07
    sighting(store, "person.enter", local(day + _dt.timedelta(days=1), 0, 20))

    out = becoming.nightly_daily_digest(store, None, day, tz=TZ_NAME)

    root = default_memory_root(store.path)
    assert root == daynotes.memory_root(store.path)
    note = root / f"{day.isoformat()}.md"
    assert out["note"] == str(note) and note.is_file(), out
    text = note.read_text()
    assert "Around: Ryan" in text, text
    prelude = render_prelude(root, service_day=day + _dt.timedelta(days=1))
    assert [s.path for s in prelude.sources] == [note], prelude.sources


def test_the_people_nightly_counts_a_live_sighting_as_seen(store):
    """11-06 read `seen: []` because the entity's last_seen had moved past midnight."""
    seed(store)
    day = SEEDED_ON + _dt.timedelta(days=5)
    sighting(store, "person.enter", local(day, 14, 0))
    later = local(day + _dt.timedelta(days=1), 0, 30)
    sighting(store, "person.enter", later)
    from mind.common import iso

    store.set("entities", KEY, {"kind": "person", "label": "Ryan",
                                "last_seen": iso(later)}, writer="perception")
    out = people.nightly(store, None, day, tz=TZ_NAME)
    assert "ryan" in out["seen"], out
    record = people.load(store)["people"]["ryan"]
    assert record["last_seen"] == (day + _dt.timedelta(days=1)).isoformat(), (
        f"the nightly moved last_seen backwards to its target date: {record}")


# ------------------------------------------------- (4) the consumer and /health


def test_the_presence_consumer_stamps_the_sighting_and_health_counts_the_raises(store):
    """The wiring: the brain's presence tick consumes a `person.enter` row and
    stamps `mind.people`; `/health.mind` carries `presence_wakes.sightings` and
    `rituals.{raised, refused_condition}`."""
    from brain.mind_loop.loop import MindConfig, MindLoop
    from mind.common import iso

    seed(store)
    day = SEEDED_ON + _dt.timedelta(days=6)
    at = local(day, 11, 0)
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, presence_wakes=True,
                                      intent_enabled=False),
                    clock=lambda: at + 5)
    asyncio.run(loop.tick_presence())  # the initialising tick
    store.append("ledger", {"source": "perception", "json": {
        "event": "person.enter", "at": iso(at), "key": KEY, "identity": "Ryan",
        "pid": "p392"}}, writer="perception.room")
    asyncio.run(loop.tick_presence())

    record = people.load(store)["people"]["ryan"]
    assert record.get("last_seen_ts") == pytest.approx(at, abs=0.01), record
    health = loop.health()
    assert health["presence_wakes"]["sightings"] == 1, health["presence_wakes"]
    assert health["rituals"]["raised"] == 0, health["rituals"]
    assert health["rituals"]["refused_condition"] == 0, health["rituals"]
