"""TASK 213 items 1-4: the speech path marks the item raised, so the
double-greet guard can fire at all.

**THE DEFECT, which is a missing caller and not a wrong value.**
`agenda.mark_raised` had exactly one caller — `Decider._drop`, on the DECLINE
path — so nothing anywhere marked an item raised when the robot actually said
it. `agenda.person_pressure` (was `once_per_day_per_person`) reads that map as design 3.5's
habituation, the double-greet guard, and it was therefore **inert in both
directions at once**: empty in the store (no `WORTH_DROP` decision has ever
carried an agenda_id), and structurally unable to see a success even when one
happened. An item that genuinely reached speech was re-offered and eligible
again the same day — precisely what the guard exists to stop.

gx10-1's finding, measured 2026-10-17T04:04:09.600Z: 0 entries in the `raised`
map against 17 live items. Counts only; the map is keyed by ident and nothing
in that read printed or hashed a key.

**AND THE EVENT'S NAME WAS BACKWARDS.** `agenda.raised`'s only writer was that
same decline path, so the series counted refusals under a name that says
raises. A lifecycle read of created / raised / expired had its middle term
inverted. The decline keeps a row — it is a real event — under
`agenda.declined`, and `agenda.raised` now means what it says.

**THE ORDER MATTERS AND IS PINNED HERE.** The state write is the behavioural
half; the row is only the record. An accurate `agenda.raised` series over a
guard that still could not fire would read as evidence the guard was working,
which is worse than the honest silence it replaced.

**PRIVACY.** Fixture text only. The subject below is this file's own invention,
shaped like a real one so the pin that keeps idents off rows has something to
catch. Nothing of Ryan's.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.social import decide as decide_mod
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.store import Store

from mind import agenda

SESSION = "reachy"
SUBJECT = "the dripping kitchen tap he keeps forgetting"
#: **TASK 316 CHANGED THIS ONE LINE AND NOTHING ELSE IN THIS FILE.** It read
#: `"ritual"`, as an arbitrary agenda origin -- this file's subject is the
#: once-a-day guard and never rituals. From 316 a `ritual` raise is a
#: claim-and-honour transaction (`rituals.claim` before the words, honoured on
#: every exit), so a ritual-origin decision performed outside its beat's window
#: is correctly refused `ritual_unclaimed` and six arms here went red on a
#: faculty they are not about. `loom` is the origin this repo's other `perform`
#: fixtures already use and it carries no faculty-side transaction, so every
#: assertion below is about what it was always about: `person_pressure`
#: matches by the `origin:` prefix and does not care which word it is.
ORIGIN = "loom"
WHO = "id:Ryan"

#: A fixed instant with a known robot-zone day, so "the same day" is a fact
#: about the fixture and not about when the suite runs. 2026-10-17T05:00:00Z is
#: 22:00 on the SIXTEENTH in Vancouver — chosen so a reader who assumes UTC gets
#: a different date and the arm would fail loudly rather than pass by agreeing.
AT = 1_792_213_200.0


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


class _SubmitEngine:
    """Writes the `runs` and `turns` rows the real engine writes, so
    `deliver.await_terminal` — really called on this path, not stubbed — reads
    what it would really read."""

    def __init__(self, store: Any, said: str, *, run_id: str = "r1") -> None:
        self.store, self.said, self.run_id = store, said, run_id
        self.turns: list[Any] = []

    async def submit(self, turn: Any):
        from brain.turn.states import Admission

        self.turns.append(turn)
        for state in ("PENDING", "FINAL"):
            self.store.append("runs", {"run_id": self.run_id, "session_id": SESSION,
                                       "state": state}, writer="brain.turn.engine")
        if self.said:
            self.store.append("turns", {"session_id": SESSION, "turn_seq": 2,
                                        "role": "assistant", "text": self.said,
                                        "run_id": self.run_id},
                              writer="brain.turn.engine")
        return self.run_id, Admission.RUN_NOW


def _item() -> agenda.Item:
    return agenda.Item(subject=SUBJECT, origin=ORIGIN, target=WHO,
                       best_moment=agenda.MOMENT_ANY, why="w")


def _seed(store: Any) -> str:
    """Put one real item on the agenda, BY CALLING THE WRITER.

    Never a hand-written state dict: a fixture shaped like the row is how a
    reader's invented spelling passes its own test (task 112's card plan, eleven
    times in one day).
    """
    item = _item()
    state = agenda.add(agenda.load(store), item, now=AT)
    agenda.save(store, state)
    return item.ident()


def _decision(ident: str) -> dict[str, Any]:
    #: `who` RIDES ON THE DECISION (`perform.py:124` reads it from there), not
    #: as a keyword. Read off the signature rather than guessed -- the first
    #: version of this file passed `who=` and `at=` and neither exists.
    return {"act": True, "rung": social_rows.RUNG_WORDS, "why": "opening",
            "agenda_id": ident, "source": "agenda", "subject": SUBJECT,
            "origin": ORIGIN, "value": 1.0, "who": WHO}


def _perform(store: Any, decision: dict[str, Any], *, said: str = "About that tap."):
    engine = _SubmitEngine(store, said)
    return asyncio.run(perform_mod.perform(
        decision, store=store, engine=engine, speech_enabled=True,
        rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION,
        now=AT)), engine


def _guard(store: Any) -> bool:
    """The faculty's raise for this person is pressing, at `AT` (BRIEF 485 (3):
    `person_pressure`, was `once_per_day_per_person`)."""
    return agenda.person_pressure(
        agenda.load(store), origin=ORIGIN, target=WHO, now=AT) > 0.0


def _lifecycle(store: Any, event: str) -> list[dict[str, Any]]:
    out = []
    for row in store.query("ledger", where={"source": agenda.LEDGER_SOURCE},
                           order="id"):
        payload = row.get("json") if isinstance(row, dict) else None
        if isinstance(payload, dict) and payload.get("event") == event:
            out.append(payload)
    return out


# --------------------------------------------------------------- item 1

def test_A_PERFORMED_REMARK_SPENDS_THE_ITEMS_DAY_FOR_THAT_PERSON(store):
    """**THE ARM THE BRIEF ASKS FOR.** Red on the pre-fix code, where no caller
    on the speech path marked anything and the guard answered False for ever.

    The assertion is on the GUARD'S ANSWER, not on the map's contents: the map
    is an implementation of habituation and the guard is the behaviour, and a
    test that read the dict would pass on a write under a key
    `person_pressure` cannot match — which is the reader-and-writer
    spelling fault this repo has paid for repeatedly.
    """
    ident = _seed(store)
    assert _guard(store) is False, "the guard must start open"

    result, _engine = _perform(store, _decision(ident))
    assert result["performed"] is True, result

    assert _guard(store) is True, (
        "the robot said the thing and the item's day was not spent: "
        "`person_pressure` still answers 0, so the same want is "
        "eligible again today and the double-greet guard cannot fire")


def test_the_guard_is_PER_PERSON_and_not_a_global_latch(store):
    """Design 3.5 is "once per day per person", so spending it for one person
    must leave it open for another. Drives the discriminating case rather than
    the tidy one: a global latch and a correct per-person marker agree on the
    first assertion and part on this.
    """
    ident = _seed(store)
    _perform(store, _decision(ident))

    assert _guard(store) is True
    assert agenda.person_pressure(
        agenda.load(store), origin=ORIGIN, target="id:Someone_Else", now=AT) == 0.0


def test_a_remark_that_CHOSE_SILENCE_does_not_spend_the_day(store):
    """**`STAY_SILENT` IS NOT A RAISE**, and this is the arm that stops the fix
    from overreaching.

    The robot choosing not to speak must not cost the item its day — marking it
    there would turn one declined moment into a day-long silence about that
    want, the opposite of what habituation is for. Gated on `spoke`, which is
    the run's own outcome and not the submission's.
    """
    ident = _seed(store)
    result, _engine = _perform(store, _decision(ident), said="STAY_SILENT")

    assert result["performed"] is False, result
    assert _guard(store) is False, (
        "the robot stayed silent and the item's day was spent anyway")
    assert _lifecycle(store, agenda.EVENT_RAISED) == []


def test_a_decision_with_no_agenda_id_marks_nothing(store):
    """A curiosity or rhythm candidate has no day to spend and no row to mark.
    Inventing a key here would put an ident in the habituation map that no
    faculty owns, and `person_pressure` matches by `origin:` prefix, so
    a junk key could silence a real faculty.
    """
    _seed(store)
    decision = _decision("")
    result, _engine = _perform(store, decision)

    assert result["performed"] is True
    assert _guard(store) is False
    assert _lifecycle(store, agenda.EVENT_RAISED) == []


# --------------------------------------------------------------- item 2

def test_the_raise_LEAVES_A_ROW_and_the_row_carries_no_ident(store):
    """Item 2, the record half. It carries the origin and a `ref`, never the
    ident: `Item.ident()` is `origin:target:slug(subject)[:48]` and is the
    subject in words (results 158's agenda_ref ruling).
    """
    ident = _seed(store)
    _perform(store, _decision(ident))

    rows = _lifecycle(store, agenda.EVENT_RAISED)
    assert len(rows) == 1, rows
    row = rows[0]
    assert row.get("origin") == ORIGIN
    for key, value in row.items():
        if isinstance(value, str):
            assert ident not in value, (key, "the row carries the ident")
            assert SUBJECT not in value, (key, "the row carries the subject")


def test_the_row_is_written_only_after_the_state_write_took(store):
    """**THE ORDER IS THE POINT OF ITEM 2'S "never landed without 1".**

    A row claiming a raise over a `raised` map that does not have it would be
    worse than no row: the next reader sees a guard that fired and a map that is
    empty and cannot tell which is lying. Driven by making the SAVE fail.
    """
    ident = _seed(store)

    class _NoSave:
        def __getattr__(self, name):
            return getattr(store, name)

    import mind.agenda as agenda_mod

    real_save = agenda_mod.save
    agenda_mod.save = lambda *a, **k: False
    try:
        result, _engine = _perform(store, _decision(ident))
    finally:
        agenda_mod.save = real_save

    assert result["performed"] is True, "the remark itself must not be affected"
    assert _lifecycle(store, agenda.EVENT_RAISED) == [], (
        "a raise that did not persist left a row claiming it happened")


def test_the_guard_never_costs_the_remark(store):
    """A failure in the habituation write is a lost day for one guard, never a
    lost remark. `_mark_raised` swallows and warns, like every other row writer
    on this path."""
    ident = _seed(store)

    import mind.agenda as agenda_mod

    real_load = agenda_mod.load
    agenda_mod.load = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        result, _engine = _perform(store, _decision(ident))
    finally:
        agenda_mod.load = real_load

    assert result["performed"] is True, result


# --------------------------------------------------------------- item 3

def test_THE_DECLINE_PATH_WRITES_A_DECLINE_AND_NOT_A_RAISE(store):
    """Item 3. `Decider._drop` spends the item's turn — which is correct, a
    decline does spend the day — and now says so.

    Red before 213: this path wrote `agenda.raised`, so the series counted
    refusals under a name that says raises and a lifecycle read had its middle
    term inverted.
    """
    ident = _seed(store)
    assert agenda.EVENT_DECLINED == "agenda.declined"
    assert agenda.EVENT_RAISED == "agenda.raised"
    assert agenda.EVENT_DECLINED != agenda.EVENT_RAISED

    decider = decide_mod.WorthDecider(client=None, get=lambda *a, **k: None,
                                      store=store, moment=None)
    consulted = decide_mod.Consulted(
        action=decide_mod.WORTH_DROP, chosen=decide_mod.WORTH_DROP,
        consumed=True, min_p=decide_mod.DEFAULT_MIN_P)
    decider.apply(consulted, _decision(ident), at=AT)

    assert len(_lifecycle(store, agenda.EVENT_DECLINED)) == 1
    assert _lifecycle(store, agenda.EVENT_RAISED) == [], (
        "the decline path is still writing the raise event")
    #: AND THE DECLINE STILL SPENDS THE DAY: the rename is about the ledger's
    #: vocabulary and must not change what the decline does.
    assert _guard(store) is True


# --------------------------------------------------------------- item 4

def test_an_EXPIRED_row_says_which_facultys_want_timed_out(store):
    """Item 4, gx10-1's finding: `origin` was NULL on all ten expired rows,
    because `sweep` returns idents and the item is gone by the time the row is
    written. Captured before the sweep.

    Driven by an item whose shelf has passed, through the real `collect`.
    """
    item = _item()
    state = agenda.add(agenda.load(store), item, now=AT)
    agenda.save(store, state)

    later = AT + item.shelf + 1.0
    agenda.collect(store, now=later, writers=())

    rows = _lifecycle(store, agenda.EVENT_EXPIRED)
    assert len(rows) == 1, rows
    assert rows[0].get("origin") == ORIGIN, (
        "the expired row cannot say which faculty's want timed out, which is "
        "the one question the row type exists for")
    for key, value in rows[0].items():
        if isinstance(value, str):
            assert SUBJECT not in value, (key, "the expired row carries the subject")


def test_the_expired_origin_is_not_parsed_back_out_of_the_ident(store):
    """A target containing a colon must not mangle the origin.

    `Item.ident()` is `origin:target:slug(subject)` and its own docstring says
    "Nothing ever PARSES this back apart"; `id:Ryan` contains a colon, so a
    `split(":")` reading would give the wrong answer on every targeted item.
    This arm is the one that tells a captured origin from a parsed one.
    """
    item = agenda.Item(subject=SUBJECT, origin=ORIGIN, target="id:Ryan",
                       best_moment=agenda.MOMENT_ANY, why="w")
    assert item.ident().count(":") >= 3, item.ident()

    state = agenda.add(agenda.load(store), item, now=AT)
    agenda.save(store, state)
    agenda.collect(store, now=AT + item.shelf + 1.0, writers=())

    rows = _lifecycle(store, agenda.EVENT_EXPIRED)
    assert len(rows) == 1 and rows[0].get("origin") == ORIGIN, rows
