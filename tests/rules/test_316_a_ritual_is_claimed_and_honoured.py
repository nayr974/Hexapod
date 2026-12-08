"""TASK 316: a ritual is CLAIMED when it is raised and HONOURED when it is spoken.

**THE DEFECT, which is a transaction with no caller** (personality.md section
6.4: "honoured by a claim-and-honour transaction so a beat cannot fire twice,
starved if claimed and never spoken"; section 14's 6.4 row read "an agenda
writer; no claim caller", re-verified at the source before this file was
written):

* `mind/rituals.py` has the whole transaction -- `claim` (heartbeat, reconcile,
  accrue, lifecycle, select, under one write), `honor` (an honoured day needs a
  spoken line), `reconcile` (which starves a claim whose honour never came) and
  a `nightly` registered as a faculty;
* `rituals.agenda_items` OFFERS and never claims, which is its own documented
  bargain ("calling `claim` to answer *what could be raised* would fire the
  ritual to find out");
* and the raise path, `brain/social/perform.py::_words`, had no ritual branch at
  all -- so a confirmed ritual the agenda raised was spoken without ever being
  claimed and its honour was never written. Measured read-only on this box
  2026-10-30: `state.mind.rituals` holds 2 CONFIRMED rituals (both `origin:
  seed`, `last_fired` unset) and 0 candidates, and all 50 ledger rows under
  `source='rituals'` are the nightly's `review` -- not one `claimed`, `honored`,
  `silent` or `reverted` row all-time.

**THE FIXTURES CALL THE WRITERS.** The two confirmed beats come from
`rituals.empty_state` + `rituals.save` (its seeds are config, not history), the
agenda item from `agenda.collect` asking the faculty, the roster key from
perception's own `entity_key`, and the entities row from the `entities` table
that is the ONE mapping between the two person vocabularies
(`mind/people.py:310`). Nothing here assigns a boundary.

**NO DATE LITERAL IS A DEADLINE.** `SEEDED_ON` is the day the ritual rows are
created and every instant below is derived from the row that was seeded -- the
window hours come out of `trigger['window_start']`/`['window_end']`, so the
arms are facts about the beat and not about when the suite runs.

**PRIVACY.** The remark below is this file's own invention. Nothing of Ryan's.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.social import l4 as l4_mod
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.store import Store

from mind import agenda, rituals

TZ = ZoneInfo("America/Vancouver")
TZ_NAME = "America/Vancouver"

#: The day the ritual rows are created. Every instant below is derived from the
#: seeded row's own `created` and its own trigger window.
SEEDED_ON = date(2026, 10, 2)
SESSION = "reachy"
SAID = "Good morning -- you are up early today."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# ------------------------------------------------------------- the fixtures


def roster_key(*, label: str) -> str:
    """A roster key from PERCEPTION'S OWN writer (`entity_key`), never typed."""
    from perception.people import STATUS_KNOWN, entity_key
    from perception.track import Track

    track = Track(track_id="t316", bbox=(0.0, 0.0, 1.0, 1.0),
                  first_seen=0.0, last_seen=1.0)
    track.status, track.label = STATUS_KNOWN, label
    return entity_key(track, track.last_seen)


def person_row(store: Any, key: str, *, label: str) -> None:
    store.set("entities", key, {"kind": "person", "label": label},
              writer="perception")


def hhmm(text: str) -> tuple[int, int]:
    hour, _, minute = str(text).partition(":")
    return int(hour), int(minute)


def seed_beats(store: Any) -> dict[str, Any]:
    """The two seeded beats, BY CALLING THE WRITER (`empty_state` + `save`).

    `rituals.load` would return the same state unsaved, but the row has to EXIST
    for `agenda_items` and `claim` to be reading the same object this test can
    assert against afterwards.
    """
    state = rituals.empty_state(date=SEEDED_ON.isoformat())
    assert rituals.save(store, state), "the rituals state row did not land"
    row = rituals.find(rituals.load(store), "morning-greeting")
    assert row is not None and row["status"] == "confirmed", row
    assert row["created"] == SEEDED_ON.isoformat(), row
    assert row["last_fired"] is None and row["pending"] is None, row
    return row


def in_window(row: dict[str, Any]) -> float:
    """An instant inside THE SEEDED ROW'S OWN window, derived from the row.

    The day comes from `created` and the hour from the trigger, so neither is a
    literal in this file and neither is a fuse.
    """
    day = date.fromisoformat(str(row["created"]))
    start_h, start_m = hhmm(row["trigger"]["window_start"])
    end_h, end_m = hhmm(row["trigger"]["window_end"])
    mid = ((start_h * 60 + start_m) + (end_h * 60 + end_m)) // 2
    return _dt.datetime(day.year, day.month, day.day, mid // 60, mid % 60,
                        tzinfo=TZ).timestamp()


def past_window(row: dict[str, Any]) -> float:
    """An instant AFTER the window closes, on the same day, from the same row."""
    day = date.fromisoformat(str(row["created"]))
    end_h, end_m = hhmm(row["trigger"]["window_end"])
    closed = end_h * 60 + end_m + 30
    return _dt.datetime(day.year, day.month, day.day, closed // 60, closed % 60,
                        tzinfo=TZ).timestamp()


def ritual_item(store: Any, row: dict[str, Any], *, now: float) -> Any:
    """The beat's agenda item, from the FACULTY, placed by the real `collect`."""
    offered = {i.subject: i for i in rituals.agenda_items(store, now=now, tz=TZ_NAME)}
    one = offered.get(row["id"])
    assert one is not None, f"the faculty did not offer {row['id']}: {offered}"
    agenda.collect(store, now=now, writers=(rituals,), tz=TZ_NAME)
    placed = [r for r in (agenda.load(store).get("items") or ())
              if str(r.get("id")) == one.ident()]
    assert len(placed) == 1, (
        f"the item did not reach the agenda under its own ident: {placed}")
    return one


def decision_for(item: Any) -> dict[str, Any]:
    """One gate decision for that item. `origin` is the FACULTY'S, carried."""
    return {"act": True, "rung": social_rows.RUNG_WORDS, "why": "arrival",
            "agenda_id": item.ident(), "source": "agenda", "subject": item.subject,
            "origin": item.origin, "target": item.target, "value": 9.0,
            "who": item.target}


class _SubmitEngine:
    """The engine's `submit`, writing the rows the real one writes, AND READING
    THE BEAT'S ROW AT THE MOMENT THE WORDS GO OUT.

    That read is the ordering assertion, and it is the only instrument that can
    tell the two orders apart: 6.4's transaction is a claim BEFORE the act, and
    a claim taken after the terminal leaves exactly the double-greet window the
    claim exists to close while looking identical in the end state.
    """

    def __init__(self, store: Any, said: str, *, run_id: str = "r316") -> None:
        self.store, self.said, self.run_id = store, said, run_id
        self.at_submit: list[dict[str, Any]] = []

    async def submit(self, turn: Any):
        from brain.turn.states import Admission

        self.at_submit.append(
            {"rituals": [dict(r) for r in
                         (rituals.load(self.store).get("rituals") or ())]})
        for state in ("PENDING", "FINAL"):
            self.store.append("runs", {"run_id": self.run_id, "session_id": SESSION,
                                       "state": state}, writer="brain.turn.engine")
        if self.said:
            self.store.append("turns", {"session_id": SESSION, "turn_seq": 2,
                                        "role": "assistant", "text": self.said,
                                        "run_id": self.run_id},
                              writer="brain.turn.engine")
        return self.run_id, Admission.RUN_NOW


def raise_it(store: Any, item: Any, *, at: float, present: list[str],
             said: str = SAID) -> tuple[dict[str, Any], _SubmitEngine]:
    engine = _SubmitEngine(store, said)
    result = asyncio.run(perform_mod.perform(
        decision_for(item), store=store, engine=engine, speech_enabled=True,
        rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION,
        present=present, now=at))
    return result, engine


def on_agenda(store: Any, item: Any) -> list[dict[str, Any]]:
    """The item's rows BY ITS IDENT, which is what `_drop_item` acts on.

    NOT by `subject`: `agenda.as_row` SLUGS the subject, so the row for
    `morning-greeting` carries `morning greeting` and a census keyed on the
    faculty's own id matches nothing and reads as an empty agenda. This file's
    first draft asserted exactly that and both of its drop arms passed
    vacuously -- the pattern was wider than its subject in the direction that
    confirms.
    """
    return [dict(r) for r in (agenda.load(store).get("items") or ())
            if str(r.get("id")) == item.ident()]


def beat(store: Any, ident: str = "morning-greeting") -> dict[str, Any]:
    row = rituals.find(rituals.load(store), ident)
    assert row is not None, ident
    return row


def ritual_rows(store: Any) -> list[dict[str, Any]]:
    """Every ledger row under THIS faculty's source. The `source=` is explicit."""
    return [r["json"] for r in
            store.query("ledger", where={"source": rituals.LEDGER_SOURCE}, order="id")
            if isinstance(r.get("json"), dict)]


def events(store: Any) -> list[str]:
    return [str(r.get("event") or "") for r in ritual_rows(store)]


# ---------------------------------------------------------------------- arm 1


def test_a_raised_beat_is_CLAIMED_BEFORE_THE_WORDS_and_HONOURED_SPOKEN_AFTER(store):
    """**6.4's transaction, both halves, at the one site that performs speech.**

    Mutation it reds on (and the pre-316 code IS that mutation): no ritual
    branch in `perform._words`, so the engine's capture below holds an unclaimed
    beat and nothing ever writes an honour. Moving the claim to AFTER the
    `l4.words` await reds the capture alone; dropping the honour reds the second
    half alone.
    """
    seeded = seed_beats(store)
    key = roster_key(label="Ryan")
    person_row(store, key, label="Ryan")
    at = in_window(seeded)
    item = ritual_item(store, seeded, now=at)
    assert item.origin == perform_mod.RITUAL_ORIGIN
    assert item.target == key, (
        "the item must carry the roster key, or the claim has no person")

    result, engine = raise_it(store, item, at=at, present=[key])
    assert result["performed"] is True, result

    #: THE CLAIM WAS ALREADY IN THE STORE WHEN THE WORDS WENT OUT.
    assert engine.at_submit, "the words never went out, so the order is untested"
    seen = {r["id"]: r for r in engine.at_submit[0]["rituals"]}
    claimed = seen["morning-greeting"]
    assert isinstance(claimed.get("pending"), dict), (
        f"the words went out with the beat unclaimed: {claimed}")
    assert claimed["pending"]["person"] == "ryan", (
        "the claim must be in the faculty's own `slug(name)` vocabulary, which "
        "only the `entities` row can supply from a roster key")
    assert claimed["last_fired"] == at, claimed

    #: AND THE HONOUR IS WRITTEN AFTER, WITH THE SENTENCE.
    after = beat(store)
    assert after["pending"] is None, after
    assert after["honor_days"] == [date.fromisoformat(seeded["created"]).isoformat()], after
    assert after["skip_recent"] == 0 and after["last_honor_at"] == at, after
    assert events(store) == ["claimed", "honored"], ritual_rows(store)
    honored = ritual_rows(store)[-1]
    assert honored["said"] == SAID, (
        "an honoured day needs the spoken line, and the relational judge reads "
        f"exactly this field: {honored}")

    #: AND THE FIRED ITEM LEAVES THE AGENDA, as 315 did for a `once` intention.
    #: Asserted by IDENT and against a live control, so an empty answer cannot
    #: come from a key nothing was ever stored under.
    assert on_agenda(store, item) == [], agenda.load(store)
    kept = [r for r in (agenda.load(store).get("items") or ())
            if str(r.get("subject")) == "welcome back"]
    assert len(kept) == 1, (
        "the OTHER ritual item went too, so this is not a drop of the fired one")


# ---------------------------------------------------------------------- arm 2


def test_a_claim_that_returns_NONE_drops_the_raise_and_asks_for_NO_WORDS(store):
    """**THE BEAT IS NOT SELECTABLE NOW, so the raise is dropped before speech.**

    The reason here is the WINDOW, read off the seeded row's own
    `window_end`: `selectable` refuses `first_presence_in_window` outside it and
    `welcome-back` has no prior presence to have returned from, so `claim`
    answers None. The same branch covers the 1800 s spacing and a blocked spool.

    Mutation it reds on (and the pre-316 code IS that mutation): no claim and no
    guard, so the words are asked for regardless of what rituals would allow --
    a beat spoken outside its own window, which is what the window is for.
    """
    seeded = seed_beats(store)
    key = roster_key(label="Ryan")
    person_row(store, key, label="Ryan")
    item = ritual_item(store, seeded, now=in_window(seeded))

    late = past_window(seeded)
    result, engine = raise_it(store, item, at=late, present=[key])

    assert result["performed"] is False, result
    assert result["reason"] == perform_mod.REFUSAL_RITUAL_UNCLAIMED, result
    assert engine.at_submit == [], (
        "the words were asked for after rituals refused the beat")
    assert [r for r in store.query("runs", limit=5)] == [], (
        "a run was submitted for a beat that was never claimed")

    after = beat(store)
    assert after["pending"] is None and after["last_fired"] is None, after
    assert "claimed" not in events(store), ritual_rows(store)
    #: AND THE ITEM STAYS. "Not selectable NOW" is not "spent": a beat refused
    #: by its own window must still be there when the window opens.
    assert len(on_agenda(store, item)) == 1, agenda.load(store)


# ---------------------------------------------------------------------- arm 3


def test_a_run_that_CHOSE_SILENCE_reverts_its_claim_and_starves_none(store):
    """**BRIEF 897 (a)**: a choice of silence keeps its want as a refusal
    keeps it: the claim is reverted (no day skipped, the beat still owed),
    not honoured `silent`. The rest is 316's arm as written.

    **D9's fix reaching the raise: an honoured day needs a spoken line.**

    `STAY_SILENT` is a reply, not a failure -- the beat was claimed, the robot
    then said nothing, and 6.4's reading is `silent`: `skip_recent += 1`, no
    honour day, no `said` row for the relational judge to learn from. The claim
    is still cleared, so `reconcile` has nothing to starve.

    Mutation it reds on (and the pre-316 code IS that mutation): honouring only
    on the `spoke` path -- or not at all -- leaves `pending` set for ever, which
    is the claim-and-never-honoured state `reconcile` exists to clean up and
    `HONOR_STARVATION_SKIPS` exists to count.
    """
    seeded = seed_beats(store)
    key = roster_key(label="Ryan")
    person_row(store, key, label="Ryan")
    at = in_window(seeded)
    item = ritual_item(store, seeded, now=at)

    result, engine = raise_it(store, item, at=at, present=[key], said="STAY_SILENT")
    assert result["performed"] is False, result
    assert engine.at_submit, "the words never went out, so nothing chose silence"

    after = beat(store)
    assert after["pending"] is None, (
        f"a silent run left the claim pending: {after}")
    assert after["skip_recent"] == 0, after
    assert after["honor_days"] == [], (
        "an unspoken beat must not count as a day it was lived")
    assert after["last_honor_at"] is None and after["last_fired"] is None, after
    assert events(store)[0] == "claimed" and "silent" not in events(store), \
        ritual_rows(store)
    assert "said" not in ritual_rows(store)[-1], ritual_rows(store)


# ---------------------------------------------------------------------- arm 4


def test_an_EXCEPTION_after_the_claim_still_honours_the_beat(store):
    """**EVERY EXIT OF THAT PATH, and an exception is one of them.**

    A claim is a WRITE: `last_fired` is stamped and `pending` is set before the
    words are asked for. A raise that then raises must not leave the beat
    holding a claim nobody will ever honour -- `reconcile` would revert it 360 s
    later and the next raise would double-greet in the meantime.

    Mutation it reds on (and the pre-316 code IS that mutation): an honour on
    the return paths only, written without a `finally`. The exception still
    propagates, which is `_words`' existing contract and is not what this task
    changes; what it changes is that the claim is settled on the way out.
    """
    seeded = seed_beats(store)
    key = roster_key(label="Ryan")
    person_row(store, key, label="Ryan")
    at = in_window(seeded)
    item = ritual_item(store, seeded, now=at)

    async def _boom(*a: Any, **kw: Any):
        raise RuntimeError("the words job died")

    real = l4_mod.words
    l4_mod.words = _boom
    try:
        with pytest.raises(RuntimeError):
            asyncio.run(perform_mod.perform(
                decision_for(item), store=store, engine=None, speech_enabled=True,
                rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION,
                present=[key], now=at))
    finally:
        l4_mod.words = real

    after = beat(store)
    assert after["last_fired"] == at, (
        "the claim is a write and it happened: this arm is about what follows")
    assert after["pending"] is None, (
        f"the exception left a claim nobody honoured: {after}")
    assert after["skip_recent"] == 1, after
    assert after["honor_days"] == [], after
    assert events(store) == ["claimed", "silent"], ritual_rows(store)


# ---------------------------------------------------------------------- arm 5


def test_agenda_items_OFFERS_and_NEVER_CLAIMS(store):
    """**THE FACULTY'S OWN BARGAIN, pinned where it can be broken.**

    `agenda_items` answers "what is worth raising"; `claim` CONSUMES, so calling
    it to answer that question would fire the beat to find out -- and the raise
    would then find nothing to claim. The claim belongs at the raise and nowhere
    else, which is what 316 added.

    Mutation it reds on: call `rituals.claim` from `agenda_items` (the recorder
    below counts it) -- and, for a mutation that inlines the transaction rather
    than calling it, the beat's own row is asserted untouched and the ledger is
    asserted empty, which no inlined claim can satisfy either.
    """
    seeded = seed_beats(store)
    person_row(store, roster_key(label="Ryan"), label="Ryan")
    at = in_window(seeded)

    calls: list[dict[str, Any]] = []
    real = rituals.claim

    def _recorded(*a: Any, **kw: Any):
        calls.append({"args": a, "kwargs": kw})
        return real(*a, **kw)

    rituals.claim = _recorded
    try:
        offered = rituals.agenda_items(store, now=at, tz=TZ_NAME)
    finally:
        rituals.claim = real

    assert {i.subject for i in offered} == {"morning-greeting", "welcome-back"}, offered
    assert calls == [], f"`agenda_items` claimed a beat to answer what it could offer: {calls}"
    after = beat(store)
    assert after["last_fired"] is None and after["pending"] is None, after
    assert ritual_rows(store) == [], ritual_rows(store)


def test_the_origin_the_raise_switches_on_is_the_FACULTYS_OWN_spelling(store):
    """`perform.RITUAL_ORIGIN` is read off the DECISION, so `brain` spells a word
    `mind` owns. Pinned by driving the faculty: a name two components both spell
    will be spelled two ways.

    Mutation it reds on: either spelling changed on its own -- the raise would
    then claim nothing and look exactly like a beat that was never raised.
    """
    seeded = seed_beats(store)
    person_row(store, roster_key(label="Ryan"), label="Ryan")
    offered = rituals.agenda_items(store, now=in_window(seeded), tz=TZ_NAME)
    assert offered, "the faculty offered nothing, so the spelling is untested"
    assert {i.origin for i in offered} == {perform_mod.RITUAL_ORIGIN}
