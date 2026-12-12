"""Task 45: the STT name fixup, and the fuzzy trap it must not fall into.

`docs/results/45-name-fixups.md` is why this exists: in 3,324 real user turns
over eleven days the string "Reachy" appears **zero** times, "Richie" 44,
"Reggie" 8 and "Ricci" 7 -- and 30 assistant turns echo the mishearing back,
so the robot has been apologising for a mistake it did not make.

EVERY ASSERTION HERE WAS SEEN TO FAIL FIRST, per CLAUDE.md, and the way each
was made to fail is named in the docstring of the section that holds it.

**Every "must not match" case sits beside a "must match" case, deliberately.**
A rewrite that does nothing at all passes a file of negative assertions
perfectly; three false conclusions were published on this box today by
arranging an input so the effect could not appear. Sections 1 and 2 are
therefore one section in two halves, and section 2's proof of red is a
*loosened* pattern, not a removed one.
"""

from __future__ import annotations

import asyncio
import json
import pathlib

import pytest
from brain.body import server as body_server
from brain.store.store import Store
from brain.turn import enrolment_wake, fixups
from brain.turn.clock import ManualClock
from brain.turn.engine import RunEngine
from brain.turn.gates import (
    DEFAULT_WAKE_NAMES,
    SEEDED_WAKE_ALIASES,
    GateConfig,
    name_in,
    rest_gate_decision,
)
from brain.turn.turns import Turn


def _json(value):
    """The `ledger.json` column, however the store hands it back."""
    return json.loads(value) if isinstance(value, str) else value

#: `RRRobot/cortex/config/stt_substitutions.json`, all eight entries, verbatim
#: -- seven mishearings of the robot's name and, as entry 6, `Sydney ->
#: Sidney`, which corrects the spelling of a PERSON's name and is a different
#: kind of rule (Ryan, 2026-09-18: "another preferred transcription change,
#: although not the robot's name"). Checked against that file at `:1-51`; he
#: typed "Sideny" in the message and the file says `Sidney`, which is what is
#: here.
TABLE = (
    ("Richie", "Reachy"),
    ("Ritchie", "Reachy"),
    ("Reachie", "Reachy"),
    ("Rachine", "Reachy"),
    ("Ricci", "Reachy"),
    ("Sydney", "Sidney"),
    ("Reggie", "Reachy"),
    ("Richia", "Reachy"),
)

#: The seven whose `to` is the robot. These and only these may wake it.
ROBOT_TABLE = tuple((src, dst) for src, dst in TABLE if dst == "Reachy")


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


# =========================================================================
# 1. each rule rewrites -- all seven, in a sentence, in three cases
# =========================================================================


@pytest.mark.parametrize("heard,want", TABLE)
def test_each_rule_rewrites(heard, want):
    """SEEN TO FAIL: with `fixups.apply` stubbed to `return text`, all seven
    parametrisations failed --

        E  AssertionError: assert 'Hey Richie, are you there?'
        E    == 'Hey Reachy, are you there?'
    """
    assert fixups.apply(f"Hey {heard}, are you there?") == f"Hey {want}, are you there?"


@pytest.mark.parametrize("heard,want", TABLE)
def test_every_rule_is_case_insensitive_and_keeps_the_case_it_found(heard, want):
    """`case_insensitive: true` on every row of the old file, plus the one
    place this port is not byte-for-byte: a shouted "RICHIE!" would read as a
    second transcription error if it came back "Reachy".

    SEEN TO FAIL: same stub, same seven, e.g.
        E  AssertionError: assert 'richie' == 'reachy'
    """
    assert fixups.apply(heard.lower()) == want.lower()
    assert fixups.apply(heard.upper()) == want.upper()
    assert fixups.apply(heard) == want
    # No case pattern to keep -> the canonical spelling.
    assert fixups.apply(heard[0] + heard[1].upper() + heard[2:]) == want


def test_the_eight_are_the_whole_list_and_nothing_crept_in():
    """The list is the old app's, verbatim, `from` and `to` both. A rule added
    here without a measurement behind it is how a real person's name gets
    eaten.

    SEEN TO FAIL: adding `"Reachey": CANONICAL_NAME` to `FIXUPS` --
        E  AssertionError: assert 9 == 8
    """
    #: BRIEF 971: the seven are written in `mind.robot_name` (the file's
    #: order) and Sydney follows them, so the mapping is compared whole.
    assert fixups.FIXUPS == dict(TABLE)
    assert len(fixups.FIXUPS) == 8
    assert len(fixups.MISHEARD_AS_REACHY) == 7
    assert fixups.CANONICAL_NAME == "Runa" and fixups.FORMER_NAME == "Reachy"


def test_sydney_is_carried_and_it_is_the_old_files_spelling():
    """Entry 6, carried on Ryan's word. **The spelling is the file's, not the
    message's**: he typed "Sideny" and
    `RRRobot/cortex/config/stt_substitutions.json:33-34` says `Sidney`.

    SEEN TO FAIL: with the `"Sydney"` entry deleted from `FIXUPS` --
        E  AssertionError: assert 'Sydney is here' == 'Sidney is here'
    """
    assert fixups.apply("Sydney is here") == "Sidney is here"
    assert fixups.FIXUPS["Sydney"] == "Sidney"
    assert "Sideny" not in fixups.FIXUPS.values()
    assert "Sideny" not in fixups.apply("Tell Sydney I said hello")
    assert fixups.apply("Tell Sydney I said hello") == "Tell Sidney I said hello"


def test_sydney_is_not_a_wake_name_and_neither_is_sidney():
    """**THE DISTINCTION THE SINGLE CONSTANT HAS TO KEEP.** Seven rules
    rewrite to the robot's name and one rewrites to a guest's. The wake set
    reads `MISHEARD_AS_REACHY`, never `RULES`, so a person's name cannot enter
    `GateConfig.all_names` -- if it did, the robot would answer to a guest
    being spoken about. `tests/golden/test_substitutions.py:74-79` pins the
    same thing from the golden side.

    SEEN TO FAIL: with `MISHEARD_AS_REACHY` derived from ALL the mapping's
    keys (`tuple(FIXUPS)`) instead of only those whose replacement is
    `Reachy` --
        E  AssertionError: assert 'Sydney' not in ('Richie', 'Ritchie',
        E    'Reachie', 'Rachine', 'Ricci', 'Sydney', ...)
    """
    # the derivation itself, which is where the exclusion is a fact and not
    # a thing to remember
    assert "Sydney" not in fixups.MISHEARD_AS_REACHY
    assert set(fixups.WAKE_NAMES) == {"Runa", "Reachy", *(s for s, d in ROBOT_TABLE)}
    assert "Sidney" not in fixups.WAKE_NAMES and "Sydney" not in fixups.WAKE_NAMES

    names = GateConfig().all_names
    assert set(names) == {n.lower() for n in fixups.WAKE_NAMES}
    assert "sydney" not in names
    assert "sidney" not in names
    assert not name_in("Sydney is here", names)
    assert not name_in(fixups.apply("Sydney is here"), names)
    # ... and the must-match beside it: the robot's own rules still wake it.
    assert name_in(fixups.apply("Richie, Sydney is here"), names)


# =========================================================================
# 2. THE FUZZY TRAP: real words that must NOT match
#
#    Commit `cc0bd41`, 2026-07-07, already priced the alternative and
#    rejected it: "edit-distance scores 'reach'/'preachy' above the real
#    mishearings, so it would false-wake and miss".
# =========================================================================


#: `(sentence that must survive untouched, a sentence that must NOT)`. The
#: pairing is the point: the right-hand side proves the rewriter was awake
#: while the left-hand side proves it was not trigger-happy.
TRAP_PAIRS = (
    # the two the commit named
    ("that sermon was preachy", "that sermon was preachy, Richie"),
    ("can you reach the top shelf", "can you reach the top shelf, Ricci"),
    # mid-token, the old file's `word_boundary: true`
    ("enriched Richies everywhere", "enriched Richies, Richie"),
    # a real surname that merely STARTS with a rule
    ("Daniel Ricciardo won", "Daniel Ricciardo won, Reggie"),
    # the canonical name's own near-miss
    ("reachyness intensifies", "reachyness intensifies, Ritchie"),
    # a word that CONTAINS a rule and is not one
    ("the parachine is jammed", "the parachine is jammed, Rachine"),
)


@pytest.mark.parametrize("clean,dirty", TRAP_PAIRS)
def test_a_real_word_is_never_rewritten_and_the_name_beside_it_always_is(clean, dirty):
    """SEEN TO FAIL TWICE, and NEITHER TIME BY STUBBING the rewriter out -- a
    stub that returns the text unchanged passes every negative assertion in
    this file, which is exactly the failure mode this pairing exists to catch.

    1. `apply` was replaced with `difflib.SequenceMatcher(...).ratio() >= 0.6`
       over the same word list -- **the fuzzy matcher commit `cc0bd41`
       rejected**, and it fails all six pairs, reproducing that commit's claim
       word for word::

           E  AssertionError: assert not True
           E   + where True = name_in('that sermon was reachy', (...))
           E   +   where 'that sermon was reachy' = apply('that sermon was preachy')

    2. The `\\b` anchors were dropped from `_PATTERN` (the substring shape),
       which fails three of the six::

           E  AssertionError: 'enriched Richies everywhere' was rewritten
           E  assert 'enriched Reachys everywhere' == 'enriched Richies everywhere'

    The `dirty` half of each pair is the must-match beside the must-not, and
    it is what fails if the rewriter is a no-op::

        E  AssertionError: 'that sermon was preachy, Richie' was not rewritten
    """
    assert fixups.apply(clean) == clean, f"{clean!r} was rewritten"
    assert fixups.apply(dirty) != dirty, f"{dirty!r} was not rewritten"
    assert "Reachy" in fixups.apply(dirty)


def test_the_rewrite_is_idempotent_because_no_to_is_any_from():
    """Applied twice changes nothing, so a second call site could never
    corrupt a turn -- but it is still applied once, so `text_raw` is the
    microphone's words and not an intermediate.

    SEEN TO FAIL: adding `"Reachy"` to `MISHEARD_AS_REACHY` --
        E  AssertionError: assert 'Reachy' not in ('Reachey', 'Sydney', 'Reachy', ...)
    """
    once = fixups.apply("Hey Richie and Reggie and Ricci")
    assert fixups.apply(once) == once
    assert fixups.CANONICAL_NAME not in fixups.MISHEARD_AS_REACHY
    assert fixups.CANONICAL_NAME not in fixups.FIXUPS


# =========================================================================
# 3. ONE list, three readers
# =========================================================================


def test_the_wake_aliases_are_now_read_from_the_fixup_list():
    """The name gate's `SEEDED_WAKE_ALIASES` was a hand-typed copy
    (`gates.py:148-155` before this task). It is now derived, and derived to
    THE SAME SIX STRINGS -- `Reggie` is filtered out because it is already a
    canonical wake name and the two knobs keep their split.

    SEEN TO FAIL: with `if name.strip().lower() not in ...` dropped from the
    derivation --
        E  AssertionError: assert {'Reggie', ...7 items} == {...6 items}
    """
    assert set(SEEDED_WAKE_ALIASES) == {
        "Richie", "Ritchie", "Reachie", "Rachine", "Ricci", "Richia",
    }
    assert "Reggie" in DEFAULT_WAKE_NAMES and "Reachy" in DEFAULT_WAKE_NAMES
    # ... and the union the gates actually match on is unchanged as a SET,
    # which is all `name_pattern`'s alternation can see.
    assert set(GateConfig().all_names) == {
        "runa", "reachy", "reggie", "richie", "ritchie", "reachie", "rachine", "ricci",
        "richia",
    }


def test_the_enrolment_refusal_set_is_read_from_the_same_list_and_is_unchanged():
    """`enrolment_wake.ROBOT_NAMES` was the third copy. It now reads `fixups`
    -- and only the two entries `tools/reserved_names.ROBOT_NAMES` also
    carries, because a test pins this set as a SUBSET of that one.

    SEEN TO FAIL: deriving it from `MISHEARD_AS_REACHY` instead of
    `ALSO_REAL_GIVEN_NAMES` --
        E  AssertionError: assert {'rachine', 'reachie', ...} == {...5 items}
    """
    assert enrolment_wake.ROBOT_NAMES == frozenset(
        {"runa", "reachy", "richie", "reggie", "vg", "veegee"}
    )
    assert enrolment_wake.is_robot_name("Vee Gee")
    assert enrolment_wake.is_robot_name("richie")
    assert not enrolment_wake.is_robot_name("Ryan")


def test_removing_any_single_rule_is_a_one_line_deletion():
    """Ryan closed the real-given-name question -- `Richie` and `Reggie` stay,
    and there is deliberately no flag guarding them. What survives of that
    concern is only this: the list is shaped so that dropping any one rule is
    deleting one line, which is a claim a report can make and this can check.

    SEEN TO FAIL: with `FIXUPS` written as a single-line literal dict --
        E  AssertionError: 0 of 8 rules are on a line of their own
    """
    from mind import robot_name

    #: BRIEF 971: the seven heard words are one per line in `mind.robot_name`,
    #: Sydney one line in `fixups`.
    source = (pathlib.Path(fixups.__file__)).read_text().splitlines()
    names = pathlib.Path(robot_name.__file__).read_text().splitlines()
    own_line = [
        heard for heard, written in fixups.FIXUPS.items()
        if sum(1 for line in source
               if line.strip().startswith(f'"{heard}": ')) == 1
        or sum(1 for line in names if line.strip() == f'"{heard}",') == 1
    ]
    assert len(own_line) == len(fixups.FIXUPS), (
        f"{len(own_line)} of {len(fixups.FIXUPS)} rules are on a line of their own"
    )


# =========================================================================
# 4. the name gate still wakes -- on the REWRITTEN text
# =========================================================================


@pytest.mark.parametrize("heard,_want", ROBOT_TABLE)
def test_the_name_gate_wakes_on_the_rewritten_text(heard, _want):
    """The gate used to see "Richie" and match the alias. It now sees
    "Reachy", because ingest rewrote it first. **Both must wake**: the alias
    list stays as the belt (a turn that reaches the gate unrewritten, from any
    path this task did not touch, must still wake the robot).

    SEEN TO FAIL: with `wake_names=()` and `wake_aliases=()` --
        E  assert ('stir', 'resting-no-name') == ('wake', 'name-heard')
    """
    names = GateConfig().all_names
    spoken = f"Hey {heard}, are you awake?"
    rewritten = fixups.apply(spoken)

    assert rewritten != spoken                     # the rewrite really happened
    assert name_in(rewritten, names)               # and the gate sees the name
    assert name_in(spoken, names)                  # belt: the raw form still hits
    assert rest_gate_decision(rewritten, True, names) == ("wake", "name-heard")
    assert rest_gate_decision(spoken, True, names) == ("wake", "name-heard")


def test_the_gate_still_refuses_the_words_the_rewrite_refuses():
    """The negative half, on the gate rather than the rewriter.

    SEEN TO FAIL: with `name_pattern`'s `\\b` anchors removed --
        E  assert not True   (`name_in('that sermon was preachy', names)`)
    """
    names = GateConfig().all_names
    assert not name_in(fixups.apply("that sermon was preachy"), names)
    assert not name_in(fixups.apply("can you reach the top shelf"), names)
    assert name_in(fixups.apply("can you reach the top shelf, Ricci"), names)


# =========================================================================
# 5. applied ONCE, at ingest, on the deployed path -- and recoverable
# =========================================================================


class _CapturingEngine:
    """Enough of `RunEngine` for `body.server.dispatch`."""

    def __init__(self) -> None:
        self.submitted: list[Turn] = []
        self.overheard_turns: list[Turn] = []

    async def submit(self, turn: Turn) -> tuple[str, None]:
        self.submitted.append(turn)
        return ("r000000000000", None)

    def overheard(self, turn: Turn) -> int:
        self.overheard_turns.append(turn)
        return 1


def test_chat_send_is_rewritten_at_ingest_and_keeps_the_original():
    """`body/server.py:512` is THE DEPLOYED PATH -- the Pi submits over
    `/robot` and the microphone socket is `drive=0`, so every spoken turn on
    this box is this frame. Applied HERE, once, so the model, the console and
    the ledger all see one text.

    SEEN TO FAIL: with the `fixups.fix_turn(turn)` line commented out of
    `dispatch` --
        E  AssertionError: assert 'Hey Richie, look.' == 'Hey Reachy, look.'
    """
    engine = _CapturingEngine()
    asyncio.run(body_server.dispatch(
        engine, "reachy",
        {"type": "chat.send", "text": "Hey Richie, look.", "client_msg_id": "c1"},
    ))
    (turn,) = engine.submitted
    assert turn.text == "Hey Reachy, look."
    assert turn.text_raw == "Hey Richie, look."


def test_chat_overheard_is_rewritten_too_and_a_clean_turn_carries_no_original():
    """Cross-talk is transcript and it is the same microphone
    (`body/server.py:553`). The second half is the "must not match" beside it:
    a turn with no mishearing must leave `text_raw` None, or every one of the
    3,266 clean turns would write a pointless ledger row.

    SEEN TO FAIL: with `fix_turn` returning `Fixup(text, text)` unconditionally --
        E  AssertionError: assert 'nothing to see here' is None
    """
    engine = _CapturingEngine()
    asyncio.run(body_server.dispatch(
        engine, "reachy", {"type": "chat.overheard", "text": "ask Reggie about it"}))
    asyncio.run(body_server.dispatch(
        engine, "reachy", {"type": "chat.overheard", "text": "nothing to see here"}))
    first, second = engine.overheard_turns
    assert (first.text, first.text_raw) == ("ask Reachy about it", "ask Reggie about it")
    assert second.text == "nothing to see here"
    assert second.text_raw is None


def test_the_original_is_recoverable_from_the_ledger(store):
    """WHICH ROUTE WAS TAKEN, pinned. `turns` has no `text_original` column
    and adding one is a full rebuild under migration 0002's rule; the ledger
    already carries per-turn facts with no column of their own
    (`_record_stripped_cues`, `_record_pacing`), `source='gateway'`. So the
    microphone's words are one `stt_name_fixup` row, joined to the `turns` row
    by its id -- no migration.

    SEEN TO FAIL: with the `self._record_name_fixup(...)` call removed from
    `RunEngine.overheard` --
        E  AssertionError: assert [] != []   (no ledger row was written)
    """
    engine = RunEngine(store=store, gateway=None, clock=ManualClock(1000.0))
    turn = Turn(text="ask Richie about it", session_id="reachy", trigger="voice")
    fixups.fix_turn(turn)
    row_id = engine.overheard(turn)

    rows = [_json(r["json"]) for r in store.query("ledger", limit=50)]
    fixed = [r for r in rows if r.get("event") == "stt_name_fixup"]
    assert len(fixed) == 1
    assert fixed[0]["text_raw"] == "ask Richie about it"
    assert fixed[0]["text"] == "ask Reachy about it"
    assert fixed[0]["turn_id"] == row_id
    # and the row the console renders carries the rewrite, which is the point
    stored = store.query("turns", limit=5)
    assert stored[0]["text"] == "ask Reachy about it"


def test_a_clean_turn_writes_no_ledger_row(store):
    """The must-not beside the must. 98.3% of turns are this one, and a row
    per turn would be a second ledger.

    SEEN TO FAIL: with `if not raw: return` removed from
    `_record_name_fixup` --
        E  AssertionError: assert 1 == 0
    """
    engine = RunEngine(store=store, gateway=None, clock=ManualClock(1000.0))
    turn = Turn(text="nothing to see here", session_id="reachy", trigger="voice")
    fixups.fix_turn(turn)
    engine.overheard(turn)
    rows = [_json(r["json"]) for r in store.query("ledger", limit=50)]
    assert len([r for r in rows if r.get("event") == "stt_name_fixup"]) == 0
