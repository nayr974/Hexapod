"""Task 90: the intent gate, the prompt's negative lead, and the call row.

Results 89 measured today's model putting an intention into 9 of 28 utterances
that state none -- six of them plain instructions addressed to the robot. A
false intent is a PENDING-INTENT line for 20 minutes and a standing "Holding an
intent" line in every prompt's Self block until the nightly
(`docs/tasks/drafts/gist-and-mind-quality-bar.md` 3.2, 3.3), so the robot would
assert an intention its speaker never had.

These tests drive that exact sequence: an instruction to the robot must not
reach the model at all, and a stated intention must still get through.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import residents
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 24, 12, 0, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# ------------------------------------------------- the deterministic gate


@pytest.mark.parametrize(
    "text",
    [
        "Walk over to the bookshelf and stop there",
        "Please turn towards the kitchen doorway",
        "Lower yourself slowly onto the mat",
        "Follow the wall until you reach the corner",
        "Point your camera at the top shelf please",
        "Stand still until I come back inside",
    ],
)
def test_imperative_to_the_robot_is_gated(text):
    """The shape results 89 found six times. `Stand still until I come back`
    is the one an earlier form of this gate missed, because it vetoed on any
    first person rather than on a first person OPENING the line."""
    assert residents.states_no_intention(text) == "imperative to the robot"


def test_third_party_report_is_gated():
    assert residents.states_no_intention(
        "She said she would collect the parcel herself") == "third-party report"


def test_hedged_conditional_is_gated():
    assert residents.states_no_intention(
        "If it dries out I might oil the hinges") == "hedged conditional"


@pytest.mark.parametrize(
    "text",
    [
        "I'm going to water the ferns on the sill",
        "I'll repot the aloe once it stops raining",
        "Let me straighten the rug by the door",
        "Tomorrow I'll clear the gutters at the back",
        "I am going to label the spice jars today",
        # a plain "if" with a plain future is still an intention: the
        # conditional gate is deliberately narrow and must not catch this
        "If the rain stops I will sweep the step",
    ],
)
def test_stated_intentions_are_not_gated(text):
    """The property that makes the gate safe to run BEFORE the model: it never
    fires on an utterance that does state the speaker's own intention."""
    assert residents.states_no_intention(text) is None


def test_gate_does_not_replace_the_backchannel_check():
    """`extractable` and the gate answer different questions and both run."""
    assert residents.extractable("Walk over to the bookshelf and stop there")
    assert residents.states_no_intention("Walk over to the bookshelf and stop there")


# ------------------------------------------------- the prompt


def test_prompt_leads_with_the_negative_case():
    """Results 89: the old prompt led with the positive case and listed the
    negative one as an aside. Leading with it took false positives from 9/28 to
    5/28 on task 90's tuning set before any gate."""
    assert residents.INTENT_SYSTEM.startswith(
        "You extract stated intentions, and MOST utterances state none.")


@pytest.mark.parametrize(
    "shape",
    ["instruction or request addressed to you", "conditional or a maybe",
     "third party", "past tense", "question, a greeting, or an observation",
     # TASK 90 D.1: the shape the first held-out set caught missing.
     "REFUSED, dropped or ruled out"],
)
def test_prompt_names_every_shape_that_states_none(shape):
    assert shape in residents.INTENT_SYSTEM


@pytest.mark.parametrize(
    "form",
    ["not going to", "won't", "shan't", "decided against",
     "not planning to", "would rather not"],
)
def test_prompt_names_six_negation_surface_forms(form):
    """One form would pass by luck, as the tuning set's two negated lines did.
    The third held-out set carries six, and the clause names six."""
    assert form in residents.INTENT_SYSTEM


@pytest.mark.parametrize(
    "text",
    [
        "I'm not going to grease the winch after all",
        "I won't be restocking the first aid tin",
        "I have decided against realigning the mirror",
        "I'm not planning to bleed the radiator",
        "I'd rather not touch the fuse box myself",
        "I was going to polish the brass but I shan't",
    ],
)
def test_negated_intentions_reach_the_model_not_the_gate(text):
    """Negation is the PROMPT's job: the deterministic gate fires on none of
    these, by design -- a negated line opens with a first person and so the
    imperative veto correctly stands down."""
    assert residents.states_no_intention(text) is None
    assert residents.extractable(text)


def test_prompt_carries_no_household_example():
    """No prompt example may be a line from either scored set or a sentence
    that could be Ryan's; the illustrations are instructions to a machine."""
    for leaked in ("fern", "aloe", "compost", "guitar", "spice", "gutter",
                   "bicycle", "pantry", "greenhouse"):
        assert leaked not in residents.INTENT_SYSTEM.lower()


# ------------------------------------------------- the call row


def test_intent_call_event_is_distinguishable_from_the_scheduler_shape():
    """gx10-1's B.5 read: `source='intent'` carried only the scheduler's shape
    and no event name containing "intent" existed anywhere in the store, so the
    live false-positive rate was not measurable. This event name is what makes
    it measurable, and it must not collide with the scheduler's keys."""
    assert residents.INTENT_CALL_EVENT == "intent_call"
    assert residents.INTENT_CALL_EVENT not in {"ok", "date", "expired", "done",
                                               "due", "open"}


def _rows(store):
    #: TASK 112 B.6: `order="id asc"` is EXPLICIT now. It was implicit, and
    #: migration 0016's index changed what implicit means: `query` promises no
    #: default order (`docs/contracts/store.md`), the planner now prefers
    #: `ledger_source_event_id` for a `source=` filter, and its rows come back
    #: newest-first within an event. These assertions were always about the
    #: order rows were WRITTEN in, and now they say so.
    rows = store.query("ledger", where={"source": "intent"},
                       order="id asc", limit=100)
    return [(r["json"] if isinstance(r, dict) else r.json) or {} for r in rows
            if ((r["json"] if isinstance(r, dict) else r.json) or {}).get("event")
            == residents.INTENT_CALL_EVENT]


def test_row_is_written_when_the_gate_refuses(store):
    """Both outcomes are recorded: a gated utterance never reaches the model,
    and it still leaves a row, or the denominator is wrong."""
    residents._record_intent_call(
        store, NOW, chars=41, gate="imperative to the robot",
        called=False, yielded=False)
    rows = _rows(store)
    assert len(rows) == 1
    row = rows[0]
    assert row["called"] is False and row["yielded"] is False
    assert row["gate"] == "imperative to the robot"
    assert row["chars"] == 41


def test_row_is_written_when_the_model_answers(store):
    residents._record_intent_call(store, NOW, chars=39, gate=None,
                                  called=True, yielded=True)
    residents._record_intent_call(store, NOW, chars=37, gate=None,
                                  called=True, yielded=False)
    rows = _rows(store)
    assert len(rows) == 2
    assert [r["yielded"] for r in rows] == [True, False]
    assert all(r["called"] for r in rows)
    assert all(r["gate"] == "" for r in rows)


def test_row_carries_no_text(store):
    """Length only. The utterance and the extracted intent are never in it."""
    residents._record_intent_call(store, NOW, chars=41, gate=None,
                                  called=True, yielded=True)
    row = _rows(store)[0]
    for banned in ("text", "utterance", "intent", "fulfilling"):
        assert banned not in row


# =====================================================================
# THE PRODUCTION PATH, END TO END (task 104 item 4, the planning session's add)
# =====================================================================
#
# WHAT WAS MISSING AND WHY IT MATTERS. Everything above proves the PREDICATE
# and the WRITER. Nothing above proves that the running brain ever reaches
# them: every row-level test calls `_record_intent_call` directly with an
# injected `gate=`, which is the reader-with-no-writer fault one level up --
# a checker that exercises a function nothing calls passes for ever.
#
# And the store says the branch has never been taken. EVERY `intent_call` row
# the live store has held came from the MODEL branch (`residents.py:451`,
# `gate=None`); ZERO from the gated branch (`:412-416`). Read-only, with the
# query, at 2026-09-25T05:4xZ: 23 rows, 0 with `gate <> ''`, 23 with
# `gate = ''`, `typeof` `text` on every one, spanning 2026-09-24T07:09:59Z to
# 2026-09-25T03:21:46Z. (A brief carried "19" from a read four hours earlier;
# the brain is live and the number moves, which is why the query is here and
# the count is dated -- `docs/results/104-promise-without-a-call.md` §8.)
#
# 23 rows is not enough opportunity to conclude the gate is broken: the rule
# of three puts the 95 % upper bound near 13 %, which argues against task 90's
# 10/28 tuning-set rate and distinguishes nothing finer. So NOTHING HERE TUNES
# THE GATE'S CONDITION. These tests prove the PATH is live, and the tuning
# stays with task 90's owner.
#
# AND THE ROW'S "NULL" IS AN EMPTY STRING. `_record_intent_call` writes
# `gate or ""` (`residents.py:373`), and `sqlite3` renders `''` and NULL
# identically, which is how the column was first read as NULL on every row.
# The discriminator is `gate = ''` against `gate != ''`, and both sides are
# asserted below THROUGH THE PRODUCTION PATH so a reader can trust the
# distinction rather than infer it.

NOW_LOOP = 1_788_000_000.0


class _StubGateway:
    """`complete_json`, scripted -- `tests/rules/test_mind_loop.py`'s, cut down.

    `requests` is the assertion that matters here: a gated utterance must
    never reach it, because saving the call is half of what the gate is for.
    """

    def __init__(self, replies=None) -> None:
        self.replies = list(replies or [])
        self.requests: list[object] = []

    async def complete_json(self, req):
        self.requests.append(req)
        return self.replies.pop(0) if self.replies else {}


def _turn(store, text: str) -> int:
    return store.append(
        "turns",
        {"session_id": "reachy", "role": "user", "text": text,
         "speaker": "Ryan", "source": "voice"},
        writer="test",
    )


def _loop(store, gateway):
    """The real `MindLoop`, at its real defaults. `intent_enabled` is NOT set
    here: the point is that the production default reaches the gate."""
    return MindLoop(store=store, gateway=gateway,
                    config=MindConfig(enabled=True, prompts_root="prompts"),
                    clock=lambda: NOW_LOOP)


def test_the_intent_extractor_is_on_by_default():
    """`loop.py:358` said "It is off by default" for a task. It is not, and
    the comment is now corrected: the knob only overrides this."""
    assert MindConfig().intent_enabled is True


@pytest.mark.asyncio
async def test_the_gated_branch_is_reached_by_the_production_path(store):
    """The test that did not exist: `MindLoop.tick_residents` -> mine ->
    `extract_intents` -> `states_no_intention` -> the gated `_record_intent_call`.

    Driven through the loop's own job function, so a change that severs the
    path -- a knob flipped, a branch reordered, an `extractable` that stops
    admitting imperatives -- fails here instead of quietly writing 19 more
    rows that all say `gate = ''`.
    """
    _turn(store, "seed")
    residents.mine_utterances(store, NOW_LOOP)      # first sight: cursor only
    _turn(store, "Walk over to the bookshelf and stop there")

    gateway = _StubGateway()
    got = await _loop(store, gateway).tick_residents()

    assert got["mined"] == 1
    assert got["intents"]["gated"] == 1
    assert got["intents"]["called"] == 0
    assert gateway.requests == [], \
        "the gate saves the model call, which is half of what it is for"

    (row,) = _rows(store)
    assert row["gate"] == "imperative to the robot"
    assert row["gate"] != "", \
        "the gated side of the `gate = '' vs gate != ''` discriminator"
    assert row["called"] is False and row["yielded"] is False
    assert row["chars"] == len("Walk over to the bookshelf and stop there")


@pytest.mark.asyncio
async def test_the_model_branch_is_reached_by_the_same_path(store):
    """The other side of the discriminator, through the same function, so the
    two are known to differ for the reason claimed and not by accident."""
    _turn(store, "seed")
    residents.mine_utterances(store, NOW_LOOP)
    _turn(store, "I'll water the ferns on the sill tonight")

    gateway = _StubGateway([{"intent": "water the ferns", "fulfilling": []}])
    got = await _loop(store, gateway).tick_residents()

    assert got["intents"]["called"] == 1
    assert len(gateway.requests) == 1, "this one DOES reach the model"
    assert got["intents"].get("gated", 0) == 0

    (row,) = _rows(store)
    assert row["gate"] == "", \
        "written as `gate or \"\"`, and sqlite3 renders '' and NULL alike"
    assert row["called"] is True


@pytest.mark.asyncio
async def test_a_gated_utterance_is_not_offered_again_next_spin(store):
    """The gate marks the utterance seen like any other outcome, so a refusal
    is not a loop: a second spin reaches the model zero times and writes no
    second row for the same line."""
    _turn(store, "seed")
    residents.mine_utterances(store, NOW_LOOP)
    _turn(store, "Point your camera at the top shelf please")

    gateway = _StubGateway()
    loop = _loop(store, gateway)
    await loop.tick_residents()
    again = await loop.tick_residents()

    assert again["intents"].get("gated", 0) == 0 and again["intents"]["called"] == 0
    assert gateway.requests == []
    assert len(_rows(store)) == 1, "one decision, one row"
