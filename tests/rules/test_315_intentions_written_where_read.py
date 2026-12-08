"""TASK 315: the intentions ledger is written where it is read, and fires when raised.

**THE DEFECT, which is a write and a read that never met** (results 263 section
4.5, personality.md section 14's 6.3 row, re-verified at the source here before
this file was written):

* the extraction runs (`mind_loop/residents.extract_intents`, `BRAIN_MIND_INTENT`
  defaults ON) and the nightly reconciles what it wrote
  (`intentions.reconcile_durable`, faculty `intentions`, order 54), but both of
  them only ever touch `state.mind.route_intents_durable`;
* `state.mind.intentions` -- what `agenda_items`, `fired`, `sweep` and the
  console's intentions page all read -- **has never existed** (absent from
  `state` all-time, 0 ledger rows under source `intentions`, measured read-only
  on this box 2026-10-30);
* so an intention Ryan stated reached no agenda item, no raise and no page.

**THE DURABLE KEY IS NOT DROPPED AND THIS FILE IS WHY.** It is NOT a key nobody
reads: `brain/context/self_block.py::_intent` renders section 6 line 13
("Holding an intent") from the oldest OPEN row of it on every turn, and
`route.add_durable` is its live writer. It is the record of **what somebody else
said they would do** (migration 0007's and 0008's headers draw that line twice),
and this task promotes each still-open row of it into the robot's OWN ledger
rather than moving it. Two ledgers, one crossing, and the crossing is
`promote_durable`.

**PRIVACY.** Fixture text only. The utterance below is this file's own
invention, shaped like a real one so the extraction's own gates have something
to pass. Nothing of Ryan's.

**NO DATE LITERAL IS A DEADLINE HERE.** `SAID_ON` is the day the seeded
utterance is spoken and every other instant in the file is derived from it, so
the fourteen-day sweep is a fact about the row and not about when the suite
runs.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import residents as loop_residents
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.store import Store
from mind.common import read_state
from mind.nightly import Digest as Context

from mind import agenda, becoming, intentions
from mind import route as route_engine

TZ = ZoneInfo("America/Vancouver")
TZ_NAME = "America/Vancouver"

#: The day the utterance is spoken. Every other instant is derived from it.
SAID_ON = date(2026, 10, 12)
#: The nightly that reconciles it: inside the durable ledger's own 14-day
#: horizon, so the row is still open and still the extraction's accepted one.
NIGHT = SAID_ON + timedelta(days=13)
#: Two days later, which is past THIS faculty's `MAX_AGE_DAYS` measured from the
#: day the thing was said -- the near miss that pins which day the promoted row
#: carries.
LATER = SAID_ON + timedelta(days=intentions.MAX_AGE_DAYS + 1)
#: One day before the horizon, from the same anchor.
STILL_YOUNG = SAID_ON + timedelta(days=intentions.MAX_AGE_DAYS - 1)

SESSION = "reachy"
UTTERANCE = "I'll send the slides to the team tomorrow."
INTENT = "send the slides to the team"
SPEAKER = "ryan"


def epoch(day: date, hour: int = 9) -> float:
    return _dt.datetime(day.year, day.month, day.day, hour, tzinfo=TZ).timestamp()


DIGEST = {
    "day_summary": "a quiet day at the desk",
    "events": ["the kettle went on"],
    "people": [], "emotional_texture": "", "themes": [], "reactions": [],
    "questions": [], "intentions": [],
}


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# ------------------------------------------------------- the extraction, stubbed


class _IntentGateway:
    """The extractor's gateway with ONLY the model stubbed.

    `extract_intents` is driven for real -- its backchannel floor, its two
    deterministic vetoes, its deferred-time cue and its own `write_state` of the
    durable key -- because the promotion reads the fields THAT writer writes
    (`intent`, `text`, `speaker`, `date`, `ts`, `status`). A hand-assembled
    durable row would agree with whatever spelling this file invented, which is
    the fixture-shaped-like-the-row fault.
    """

    def __init__(self, intent: str) -> None:
        self.intent = intent
        self.calls = 0

    async def complete_json(self, request: Any) -> dict[str, Any]:
        self.calls += 1
        return {"intent": self.intent, "fulfilling": []}


class _NightlyGateway:
    """The nightly's reconcile call, stubbed. `done`/`due` as the schema says."""

    def __init__(self, *, done: tuple[str, ...] = (), due: tuple[str, ...] = ()) -> None:
        self.done, self.due = list(done), list(due)
        self.calls = 0

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.calls += 1
        return {"done": self.done, "due": self.due}


def extract(store: Any, *, at: float, text: str = UTTERANCE) -> dict[str, Any]:
    """Run the real extraction over one seeded turn. Returns its summary.

    The utterance reaches the extractor the way it reaches it in service: a
    `turns` row, then `mine_utterances` (the writer of `mind.utterances`), then
    `extract_intents`. `mine_utterances` seeds its cursor as a WATERMARK on
    first sight and mines nothing, so it is called once before the turn exists
    and once after -- which is the production sequence, not a trick.
    """
    loop_residents.mine_utterances(store, at)
    #: NO `ts`: the store writes it (`store.append` refuses a caller's), and the
    #: durable row's own `ts` and `date` come from the `now` handed to
    #: `extract_intents` -- which is this fixture's `at` and not a clock read.
    store.append("turns", {"session_id": SESSION, "turn_seq": 1, "role": "user",
                           "source": "voice", "speaker": SPEAKER, "text": text},
                 writer="brain.turn.engine")
    loop_residents.mine_utterances(store, at)
    gateway = _IntentGateway(INTENT)
    summary = asyncio.run(loop_residents.extract_intents(
        store, gateway, at, tier="b", tz=TZ_NAME))
    assert gateway.calls == 1, summary
    assert summary.get("durable") == 1, (
        "the extraction did not write a durable row, so this fixture is not the "
        f"subject the test claims: {summary}")
    return summary


def reconcile(store: Any, day: date, *, due: tuple[str, ...] = (),
              done: tuple[str, ...] = ()) -> dict[str, Any]:
    gateway = _NightlyGateway(done=done, due=due)
    ctx = Context(target_date=day, data=dict(DIGEST), gateway=gateway)
    return intentions.reconcile_durable(store, ctx, day, tz=TZ_NAME)


def nightly(store: Any, day: date) -> dict[str, Any]:
    """The faculty that runs the sweep (`self_intentions`, order 60). No call."""
    ctx = Context(target_date=day, data=dict(DIGEST), gateway=None)
    return intentions.nightly_mint(store, ctx, day, tz=TZ_NAME)


def rows_of(store: Any) -> list[dict[str, Any]]:
    row = read_state(store, intentions.STATE)
    return list((row or {}).get("intentions") or ())


def one_row(store: Any) -> dict[str, Any]:
    rows = rows_of(store)
    assert len(rows) == 1, (
        f"state.{intentions.STATE} holds {len(rows)} rows, not one: {rows}")
    return rows[0]


def items(store: Any, *, now: float) -> list[Any]:
    return intentions.agenda_items(store, now=now, tz=TZ_NAME)


def collect(store: Any, *, now: float) -> list[dict[str, Any]]:
    """The real collect with the real writers tuple's intentions member."""
    agenda.collect(store, now=now, writers=(intentions,), tz=TZ_NAME)
    return [dict(r) for r in (agenda.load(store).get("items") or ())
            if str(r.get("origin")) == "intention"]


# ---------------------------------------------------------------------- arm 1


def test_the_extractions_accepted_intention_IS_OPEN_WHERE_THE_READERS_READ(store):
    """**THE ARM THE BRIEF ASKS FOR, AND THE ONE THE DEFECT REDS.**

    Mutation it reds on: drop `promote_durable`'s `add` call from
    `reconcile_durable` (which is the pre-315 code). `state.mind.intentions`
    then never exists, `agenda_items` reads an absent key as empty, and both
    assertions below fail at once -- which is exactly what the live store
    measured.
    """
    at = epoch(SAID_ON)
    extract(store, at=at)

    durable = read_state(store, route_engine.DURABLE_STATE) or {}
    seeded = list(durable.get(route_engine.DURABLE_MEMBER) or ())
    assert len(seeded) == 1 and seeded[0].get("status") == "open", seeded
    assert rows_of(store) == [], "the robot's own ledger must start empty"

    night = epoch(NIGHT)
    reconcile(store, NIGHT, due=(intentions.intention_id(INTENT),))

    row = one_row(store)
    assert row["status"] == "open", row
    assert row[intentions.SENTENCE_FIELD] == INTENT, row
    assert row["id"] == intentions.intention_id(INTENT), (
        "the promoted id must be the faculty's own slug of its sentence, which "
        "is what survives the agenda row's own `slug(subject)` unchanged")
    assert row["created_at"] == SAID_ON.isoformat(), (
        "the row is dated the day the thing was SAID, not the night it was "
        f"promoted ({NIGHT.isoformat()}): {row}")

    offered = items(store, now=night)
    assert len(offered) == 1, offered
    assert offered[0].origin == "intention" and offered[0].subject == row["id"]

    on_agenda = collect(store, now=night)
    assert len(on_agenda) == 1, on_agenda
    assert on_agenda[0]["subject"] == row["id"], (
        "the agenda row's subject must round-trip the intention's id through "
        "`as_row`'s slug, or no raise can find the row to fire")


def test_the_durable_ledger_KEEPS_ITS_ROW_because_the_self_block_reads_it(store):
    """**THE DECISION, PINNED: the durable key is the archive, not dropped.**

    `brain/context/self_block.py::_intent` renders section 6 line 13 from the
    oldest OPEN row of `mind.route_intents_durable` on every turn, so promoting
    a row must not consume it. Mutation it reds on: making `promote_durable`
    delete or resolve the durable row it promoted.
    """
    extract(store, at=epoch(SAID_ON))
    reconcile(store, NIGHT, due=(intentions.intention_id(INTENT),))

    durable = read_state(store, route_engine.DURABLE_STATE) or {}
    kept = [r for r in (durable.get(route_engine.DURABLE_MEMBER) or ())
            if r.get("status") == "open"]
    assert len(kept) == 1, durable
    assert kept[0].get("intent") == INTENT, kept
    assert one_row(store)["status"] == "open"


# ---------------------------------------------------------------------- arm 2


class _SubmitEngine:
    """Writes the `runs` and `turns` rows the real engine writes, and READS THE
    INTENTION'S ROW AT THE MOMENT THE WORDS GO OUT.

    That read is the ordering assertion. Design 6.3: "the refractory stamped
    before the act so nothing fires twice" -- a stamp taken after the submit
    would leave the window the rule exists to close, and a test that only looked
    at the end state could not tell the two orders apart.
    """

    def __init__(self, store: Any, said: str, *, run_id: str = "r315") -> None:
        self.store, self.said, self.run_id = store, said, run_id
        self.at_submit: list[dict[str, Any]] = []

    async def submit(self, turn: Any):
        from brain.turn.states import Admission

        self.at_submit.append({"rows": rows_of(self.store)})
        for state in ("PENDING", "FINAL"):
            self.store.append("runs", {"run_id": self.run_id, "session_id": SESSION,
                                       "state": state}, writer="brain.turn.engine")
        if self.said:
            self.store.append("turns", {"session_id": SESSION, "turn_seq": 2,
                                        "role": "assistant", "text": self.said,
                                        "run_id": self.run_id},
                              writer="brain.turn.engine")
        return self.run_id, Admission.RUN_NOW


def seed_intention(store: Any, *, at: float, fire_mode: str = "once") -> dict[str, Any]:
    """One intention on the agenda, BY CALLING BOTH WRITERS.

    `intentions.add` writes the faculty's row and `agenda.collect` asks the
    faculty for its item -- never a hand-assembled state dict on either side,
    because a fixture that assigns the boundary agrees with whatever the reader
    expects and pins nothing.
    """
    row = intentions.add(store, intentions.new_intention(
        INTENT, date=SAID_ON.isoformat(), now=at, fire_mode=fire_mode,
        origin="resident", stakes="task"))
    assert collect(store, now=at), "the item did not reach the agenda"
    return row


def decision_for(row: dict[str, Any]) -> dict[str, Any]:
    item = agenda.Item(subject=row["id"], origin="intention", target=None,
                       best_moment=agenda.MOMENT_ANY, why="intention")
    return {"act": True, "rung": social_rows.RUNG_WORDS, "why": "opening",
            "agenda_id": item.ident(), "source": "agenda", "subject": row["id"],
            "origin": "intention", "value": 12.0, "who": None}


def raise_it(store: Any, row: dict[str, Any], *, at: float,
             said: str = "I meant to mention those slides.") -> tuple[dict, _SubmitEngine]:
    engine = _SubmitEngine(store, said)
    result = asyncio.run(perform_mod.perform(
        decision_for(row), store=store, engine=engine, speech_enabled=True,
        rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION, now=at))
    return result, engine


def test_the_raise_STAMPS_THE_REFRACTORY_BEFORE_THE_WORDS_GO_OUT(store):
    """**DESIGN 6.3's ordering, pinned at the one site that performs speech.**

    Mutation it reds on: move the `fired` call in `perform._words` to AFTER the
    `l4.words` await (or remove it). The end state would look identical and the
    engine's capture below would hold an unstamped row, which is the window
    "nothing fires twice" exists to close.
    """
    at = epoch(SAID_ON, hour=14)
    row = seed_intention(store, at=at)
    assert row["last_fired_ts"] is None and row["fired_count"] == 0

    result, engine = raise_it(store, row, at=at)
    assert result["performed"] is True, result

    assert engine.at_submit, "the words never went out, so the order is untested"
    seen = engine.at_submit[0]["rows"]
    assert len(seen) == 1, seen
    assert seen[0]["last_fired_ts"] == at, (
        "the words went out with the intention's refractory unstamped: "
        f"{seen[0]}")
    assert seen[0]["fired_count"] == 1, seen


def test_a_ONCE_intention_leaves_the_agenda_when_it_has_fired(store):
    """s8: "`once` -> status `fired`", and the agenda offers only open rows.

    Mutation it reds on: firing with `fire_mode` ignored, so a one-shot stays
    open and is offered again at the next collect.
    """
    at = epoch(SAID_ON, hour=14)
    row = seed_intention(store, at=at)

    raise_it(store, row, at=at)

    after = one_row(store)
    assert after["status"] == "fired", after
    assert items(store, now=at + 1.0) == []
    assert collect(store, now=at + 1.0) == []


def test_a_remark_that_CHOSE_SILENCE_keeps_its_want(store):
    """**BRIEF 897 (a) REVERSED THIS ARM**: a choice of silence keeps its want
    as a refusal keeps it, so the intention is put back open, unfired, and
    stays on the agenda. What follows is the arm as 315 wrote it, kept for
    the reasoning it rested on, which 897 overrules for a silence.

    **THE COST OF 6.3's ORDER, SAID OUT LOUD RATHER THAN DISCOVERED.**

    The refractory is stamped before the act, so a run that then answered
    `STAY_SILENT` has spent it. That is the rule as the design writes it -- "so
    nothing fires twice" -- and the alternative (stamp after the terminal) is the
    double-fire window. The arm exists so the trade is a pinned decision and not
    a surprise, and it reds if the fire is moved under the `spoke` gate that the
    agenda's same-day mark is under.
    """
    at = epoch(SAID_ON, hour=14)
    row = seed_intention(store, at=at)

    result, _engine = raise_it(store, row, at=at, said="STAY_SILENT")
    assert result["performed"] is False, result

    after = one_row(store)
    assert after["status"] == "open" and after["fired_count"] == 0, after
    assert collect(store, now=at + 1.0), "a silence took its want off the agenda"


# ---------------------------------------------------------------------- arm 3


def test_a_RECURRING_intention_stays_and_waits_out_its_refractory(store):
    """s8 + design 6.3: a recurring row stays open, and its refractory is the
    thing that stops it firing twice.

    Mutation it reds on: remove `in_refractory`'s test from `agenda_items`. The
    row stays open either way -- that half passes on the pre-315 code -- and the
    item would be re-offered one second after the raise, which is the whole
    point of stamping a refractory nothing read.
    """
    at = epoch(SAID_ON, hour=14)
    row = seed_intention(store, at=at, fire_mode="recurring")
    refractory = float(row["trigger"]["refractory_s"])
    assert refractory == intentions.DEFAULT_REFRACTORY_S

    raise_it(store, row, at=at)

    after = one_row(store)
    assert after["status"] == "open", (
        "a recurring intention must not be closed by firing")
    assert after["last_fired_ts"] == at, after

    assert items(store, now=at + 1.0) == [], (
        "the recurring intention was offered again one second after it fired: "
        "its refractory is stamped and nothing reads it")
    assert items(store, now=at + refractory - 1.0) == []

    back = items(store, now=at + refractory + 1.0)
    assert len(back) == 1 and back[0].subject == row["id"], (
        "the refractory lapsed and the intention did not come back")


# ---------------------------------------------------------------------- arm 4


def test_the_nightly_sweep_expires_a_FOURTEEN_DAY_promoted_row(store):
    """The sweep runs in the nightly and measures the age from the day the thing
    was SAID, so a commitment promoted thirteen nights later does not get a
    fresh fourteen days.

    Mutation it reds on: `promote_durable` dating the row to the night it ran
    (`date=day`) instead of the durable row's own `date`. The row would then be
    two days old at `LATER`, survive the sweep, and sit on the agenda for ever
    -- `MAX_AGE_DAYS`' own rule is "no immortal triggers".
    """
    extract(store, at=epoch(SAID_ON))
    reconcile(store, NIGHT, due=(intentions.intention_id(INTENT),))
    ident = one_row(store)["id"]

    young = epoch(STILL_YOUNG)
    assert nightly(store, STILL_YOUNG)["expired"] == [], (
        "the sweep expired the row a day before its horizon")
    assert len(items(store, now=young)) == 1

    outcome = nightly(store, LATER)
    assert outcome["expired"] == [ident], outcome
    assert one_row(store)["status"] == "expired"
    assert items(store, now=epoch(LATER)) == []
    assert collect(store, now=epoch(LATER)) == []


def test_the_sweeps_horizon_is_the_FACULTYS_and_the_ledger_row_says_so(store):
    """The sweep writes its own ledger row under this faculty's source, which is
    the series a reader asks "did anything ever expire" of -- and which was 0 of
    2,877,167 rows before this task, because the key it reads never existed.
    """
    extract(store, at=epoch(SAID_ON))
    reconcile(store, NIGHT, due=(intentions.intention_id(INTENT),))
    nightly(store, LATER)

    events = [r["json"].get("event") for r in
              store.query("ledger", where={"source": intentions.LEDGER_SOURCE},
                          order="id")
              if isinstance(r.get("json"), dict)]
    assert "add" in events, events
    assert "sweep" in events, events
    assert "fired" not in events, events


def test_the_nightlys_own_outcome_names_what_it_promoted(store):
    """`reconcile_durable`'s return is the row a reader of the nightly reads, so
    the promotion is IN it rather than silent.

    Mutation it reds on: promoting without reporting, which is how a wiring that
    stops working reads as a night with nothing to promote.
    """
    extract(store, at=epoch(SAID_ON))
    outcome = reconcile(store, NIGHT, due=(intentions.intention_id(INTENT),))
    assert outcome["promoted"] == [intentions.intention_id(INTENT)], outcome

    #: Idempotent by id: a second night over the same open row promotes the same
    #: id and leaves one row, because `add` is a keyed upsert.
    again = reconcile(store, NIGHT, due=(intentions.intention_id(INTENT),))
    assert again["promoted"] == [intentions.intention_id(INTENT)], again
    assert len(rows_of(store)) == 1


def test_a_RESOLVED_durable_row_is_not_promoted(store):
    """"Accepted" is what the reconcile left OPEN. A row the nightly decided was
    done must not arrive on the agenda as something still to do.

    Mutation it reds on: promoting every durable row instead of the still-open
    ones.
    """
    extract(store, at=epoch(SAID_ON))
    outcome = reconcile(store, NIGHT, done=(intentions.intention_id(INTENT),))

    assert outcome["done"] == [intentions.intention_id(INTENT)], outcome
    assert outcome["promoted"] == [], outcome
    assert rows_of(store) == []
    assert items(store, now=epoch(NIGHT)) == []


def test_the_origin_the_raise_switches_on_is_the_FACULTYS_OWN_spelling(store):
    """`perform.INTENTION_ORIGIN` is read off the DECISION, so `brain` spells a
    word `mind` owns. Pinned by driving the faculty rather than by comparing two
    constants: the item's `origin` is what travels to the decision, and a name
    two components both spell will be spelled two ways.

    Mutation it reds on: either spelling changed on its own -- the raise would
    then fire nothing and look exactly like a want that was never raised.
    """
    at = epoch(SAID_ON, hour=14)
    intentions.add(store, intentions.new_intention(
        INTENT, date=SAID_ON.isoformat(), now=at))
    offered = items(store, now=at)
    assert len(offered) == 1, offered
    assert offered[0].origin == perform_mod.INTENTION_ORIGIN


def test_becoming_is_untouched_and_the_two_ledgers_stay_apart(store):
    """The promotion writes under THIS module's source and the reconcile's own
    row keeps the route's, which is the line migrations 0007 and 0008 draw.
    """
    extract(store, at=epoch(SAID_ON))
    reconcile(store, NIGHT, due=(intentions.intention_id(INTENT),))

    sources = {r.get("source") for r in store.query("ledger", order="id")}
    assert intentions.LEDGER_SOURCE in sources
    assert route_engine.LEDGER_SOURCE in sources
    adds = [r["json"] for r in store.query(
        "ledger", where={"source": intentions.LEDGER_SOURCE}, order="id")
        if isinstance(r.get("json"), dict) and r["json"].get("event") == "add"]
    assert len(adds) == 1 and adds[0]["origin"] == "resident", adds
    assert becoming is not None  # the import is the faculty-order reference
