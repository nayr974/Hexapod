"""Task 73 Part D.1: the bare promise is not carried into the folded history.

WHAT THIS FILE IS EVIDENCE FOR, and what it is not. Part C measured the
intervention on a reconstruction of the failing request of 2026-09-23T08:08:55Z
sent to the engine directly: cutting the bare-promise turns out of the folded
history took the announce-without-calling rate from 14.1 % (9/64) to 3.8 %
(3/80), Fisher two-sided p = 0.0341. That measurement is in
`bench/73/gx10-1/partC/partC-results.md` and nothing here re-measures it. What
is here is the guarantee that the code which ships is the intervention that was
measured -- the same predicate over the same population, the same turns cut,
the same turns kept, and nothing else touched.

THE FOUR CASES THE BRIEF NAMES, each written to fail against the pre-D.1 tree
before it was trusted:

  1. a promise turn with NO tool call is not carried into the fold;
  2. a promise turn that DID call IS carried -- the case a naive cut on the
     promise text alone gets wrong, with the mutant run below so the test is
     seen to catch it;
  3. the cut turn is still there, byte for byte, in the ledger and in the
     transcript, because Ryan's record of what his robot said is not edited;
  4. the reader and the writer name the row's keys through ONE constant
     (`pcm_sec`/`pcm_seconds` and `present_duration_s`/`present_s` are the two
     prior bugs of exactly this shape in this repo).

And two the brief asks to be measured rather than asserted: what the cut does
to the seal (`test_the_cut_never_moves_a_byte_the_engine_already_holds`), and
whether this module's predicate is the published one
(`test_the_predicate_is_the_one_the_population_was_measured_with`).
"""

from __future__ import annotations

import csv
import importlib.util
import pathlib

import pytest
from brain.context import (
    BLOCK_TOKENS,
    ContextAssembler,
    HistorySource,
    SessionHistory,
)
from brain.context import history as history_mod
from brain.context.history import LAYOUT_PER_TURN, is_bare_promise, opens_with_promise
from brain.store import Store

from brain import row_keys
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"

#: The live turn that makes case 2 a fact and not a worry.
#: `2026-09-23T08:07:41.706Z`, turn 7301 of session `reachy`, run
#: `r61021f07214f`: it OPENS with the promise and its `tool_loop` row reads
#: `calls 1`. Part C's arm 1 -- the arm that moved the rate -- dropped rows
#: 7298 and 7302 and kept this one.
KEPT_PROMISE = "[EMOTION:thinking]\n\nGive me a sec — I want to get the actual details right"

#: `2026-09-23T08:07:09.213Z`, turn 7298, run `rfd47502d6758`:
#: `tools_offered 9, iterations 0, calls 0, ms 0`. Arm 1 dropped it.
BARE_PROMISE = "Give me a sec — I want to get the actual details right, not guess at it"


def stub_tokens(text: str) -> int:
    """`tests/rules/test_context.py`'s stub, verbatim: words / 0.75."""
    return int(round(len(text.split()) / 0.75))


def assembler(store, **kw) -> ContextAssembler:
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                           history=HistorySource(store),
                           history_layout=LAYOUT_PER_TURN, **kw)
    asm.align(stub_tokens)
    return asm


@pytest.fixture()
def store(tmp_path):
    st = Store.open(tmp_path / "hexapod.db")
    yield st
    st.close()


def say(store, run: str, user: str, reply: str, *, calls: int | None,
        session: str = SESSION, offered: int = 9) -> None:
    """One exchange, persisted in the order `RunEngine` persists one.

    The user row first (rules section 5, "persist the user turn BEFORE
    acking"); then the `tool_loop` ledger row, which `_record_tool_loop`
    writes in the `finally` of the tool loop inside `_stream`; then the
    assistant row, which `_finalize` writes after `_stream` returns. That
    order is not decoration -- `HistorySource._tool_loop_row` looks for the
    ledger row at or BEFORE the turn row's own stamp and relies on it.

    `calls=None` is a run that wrote no `tool_loop` row at all: the model was
    offered no tools, or this is a turn from before the loop existed.
    """
    store.append("turns", {"session_id": session, "role": "user",
                           "text": user, "run_id": run}, writer="test")
    if calls is not None:
        store.append("ledger", {"source": "gateway", "json": {
            "event": "tool_loop", "run_id": run, "session_id": session,
            "tools_offered": offered, "iterations": 1 if calls else 0,
            "calls": calls, "ms": 4452 if calls else 0, "cap_hit": False,
            "final_no_tools": False, "truncated": 0, "max_iterations": 8,
        }}, writer="test")
    store.append("turns", {"session_id": session, "role": "assistant",
                           "text": reply, "run_id": run}, writer="test")


def folded(store, **kw) -> str:
    """The history region as the MODEL is shown it."""
    asm = assembler(store, **kw)
    return asm.build("x", session_id=SESSION).messages[0]["content"]


# =====================================================================
# 1. the bare promise is not carried
# =====================================================================

def test_a_promise_that_made_no_tool_call_is_not_carried_into_the_fold(store):
    """The five turns of 2026-09-23 08:07-08:16Z, and the sentence the model
    said about them at 08:08:22Z: "I've been saying 'give me a sec' twice and
    coming back with the same sentence both times." They were in its context.
    """
    say(store, "r1", "what did the kitchen sensor read", "it read 19 degrees",
        calls=1)
    say(store, "r2", "can you tell me more about that", BARE_PROMISE, calls=0)

    region = folded(store)

    assert BARE_PROMISE[:40] not in region, (
        "the bare promise is still in the model's history")
    # The question it answered is NOT cut: Part C's arm 1 dropped rows 7298
    # and 7302 and kept 7297 and 7300. The user's turn stays.
    assert "can you tell me more about that" in region
    assert "it read 19 degrees" in region, "the ordinary turn is untouched"


def test_the_cut_is_counted_and_published_on_health(store):
    """A turn left out of the model's history is an omission, and an omission
    nobody can see from outside the process is the shape of every silent
    degradation in this repo."""
    say(store, "r1", "and the hallway", BARE_PROMISE, calls=0)
    asm = assembler(store)
    asm.refresh_history(SESSION)

    region = asm.histories[SESSION]
    assert region.promises_cut == 1
    assert region.health()["promises_cut"] == 1
    assert asm.history_health(SESSION)["promises_cut"] == 1


def test_a_cut_promise_still_flushes_its_pair_and_arms_the_silence_timer(store):
    """The mechanical trap in `append_rows`.

    Before D.1 the only `entry is None` was an empty user row, so the loop
    could `continue` past the flush. An assistant row that returns None now
    reaches that branch, and if it skipped the flush the user row it answers
    would sit pending until the NEXT run arrived -- the region a turn behind
    for ever on a quiet session -- and `last_turn_at` would never be set, so
    the fold's silence timer would never arm.
    """
    say(store, "r1", "can you tell me more", BARE_PROMISE, calls=0)
    asm = assembler(store)
    asm.refresh_history(SESSION)
    region = asm.histories[SESSION]

    assert region.turns == 1, "the user row flushed, the promise did not"
    assert len(region._pending) == 0, "nothing is left pending"
    assert region.last_turn_at is not None, "the silence timer armed"


def test_a_run_with_no_tool_loop_row_is_carried(store):
    """`is_bare_promise`'s None rule, which decides the sign of every error
    this predicate can make. No row is not evidence of no call: a swallowed
    store read, a ledger row outside the scan window and the nine
    2026-09-06 promise turns from before the tool loop existed all arrive as
    None, and cutting on absent evidence loses a real turn for ever.
    """
    say(store, "r1", "can you tell me more", BARE_PROMISE, calls=None)
    assert BARE_PROMISE[:40] in folded(store)


# =====================================================================
# 2. a promise that DID call is carried -- and the naive mutant that does not
# =====================================================================

def _kept_promise_is_carried(store) -> None:
    """Case 2, factored out so the mutant below can be shown to break it."""
    say(store, "r1", "who was that", KEPT_PROMISE, calls=1)
    region = folded(store)
    assert "Give me a sec — I want to get the actual details right" in region, (
        "turn 7301 of 2026-09-23T08:07:41Z opens with the promise AND its run "
        "r61021f07214f made a call; a cut on the promise text alone deletes it")


def test_a_promise_that_did_make_its_call_is_carried(store):
    _kept_promise_is_carried(store)


def test_the_naive_text_only_cut_is_caught_by_that_test(store, monkeypatch):
    """THE MUTANT, RUN. A check that has not been seen to fail is not trusted.

    The naive implementation is the obvious one: the population is "turns that
    open with a promise", so cut the turns that open with a promise. It is
    wrong, and it is wrong on live data -- 7301 is in the store. This asserts
    that the test above is the thing that catches it, rather than hoping.
    """
    monkeypatch.setattr(
        history_mod, "is_bare_promise",
        lambda text, tool_calls: history_mod.opens_with_promise(text))

    with pytest.raises(AssertionError, match="a cut on the promise text alone"):
        _kept_promise_is_carried(store)


def test_the_calls_field_is_read_from_this_runs_row_and_not_a_neighbours(store):
    """Two promise turns seconds apart, one that called and one that did not.

    The scan window is 30 s wide and holds both rows, so a reader that took
    the first `tool_loop` row it found rather than the one whose `run_id`
    matches would cut the wrong turn -- and would have done so on the night
    the fault was found, where 7301 (calls 1) sits between 7298 and 7302
    (calls 0).
    """
    say(store, "r_miss_a", "tell me about the response", BARE_PROMISE, calls=0)
    say(store, "r_kept", "who was that", KEPT_PROMISE, calls=1)
    say(store, "r_miss_b", "did you look it up", BARE_PROMISE, calls=0)

    region = folded(store)

    assert "I want to get the actual details right" in region
    assert region.count("I want to get the actual details right") == 1, (
        "the one that called, once; neither of the two that did not")


# =====================================================================
# 3. the record is not edited
# =====================================================================

def test_the_cut_turn_is_byte_identical_in_the_ledger_and_the_transcript(store):
    """The line D.1 must not cross. Only what is carried into the MODEL's
    folded history changes; Ryan's record of what his robot said does not."""
    say(store, "r1", "can you tell me more", BARE_PROMISE, calls=0)
    folded(store)  # the fold runs, the cut happens
    _the_record_is_unedited(store)


def test_the_record_check_is_seen_to_fail_against_an_edited_record(store):
    """The check above cannot fail on the pre-D.1 tree -- there was no cut to
    get wrong -- so it is driven once against input that must fail it, which
    is the only way an assertion of the form "nothing changed" is ever worth
    anything (`pcm_sec` passed for days by reading a key nobody wrote).

    The input is the shape the brief forbids: the bracketed note, written
    where it would be cheapest to write it -- into the turn itself. That is a
    DIFFERENT intervention, it was measured at n = 0, and it does not inherit
    arm 1's p-value; worse, written here it edits Ryan's record of what his
    robot said.
    """
    say(store, "r1", "can you tell me more",
        BARE_PROMISE + " [no lookup was made]", calls=0)
    folded(store)

    with pytest.raises(AssertionError, match="byte for byte, as it was spoken"):
        _the_record_is_unedited(store)


def _the_record_is_unedited(store) -> None:
    rows = store.query("turns", where={"session_id": SESSION, "role": "assistant"})
    assert len(rows) == 1
    assert rows[0]["text"] == BARE_PROMISE, "byte for byte, as it was spoken"

    ledger = [r for r in store.query("ledger", where={"source": "gateway"})
              if r["json"].get("event") == "tool_loop"]
    assert len(ledger) == 1
    assert ledger[0]["json"]["run_id"] == "r1"
    assert ledger[0]["json"]["calls"] == 0, "the row says what happened, still"


# =====================================================================
# 4. one constant, not two string literals
# =====================================================================

def test_the_reader_and_the_writer_share_the_row_keys_as_one_constant():
    """CLAUDE.md: "a reader and a writer share the key as one constant, never
    as two strings". Until D.1 the `tool_loop` row had no reader inside the
    brain; it has one now (`HistorySource._tool_loop_row`) and this is the
    hop that `pcm_sec`/`pcm_seconds` fell down.
    """
    # The reader's names ARE the module's constants -- not equal strings that
    # happen to match today, the same objects.
    assert history_mod.TOOL_LOOP_EVENT is row_keys.TOOL_LOOP_EVENT
    assert history_mod.TOOL_LOOP_EVENT_KEY is row_keys.TOOL_LOOP_EVENT_KEY
    assert history_mod.TOOL_LOOP_RUN_ID is row_keys.TOOL_LOOP_RUN_ID
    assert history_mod.TOOL_LOOP_CALLS is row_keys.TOOL_LOOP_CALLS
    assert history_mod.TOOL_LOOP_SOURCE is row_keys.TOOL_LOOP_SOURCE

    # And every name the reader selects on is a name the writer writes.
    assert row_keys.TOOL_LOOP_READS <= row_keys.TOOL_LOOP_WRITES


def test_the_writer_writes_exactly_the_keys_it_declares():
    """The other half: `TOOL_LOOP_WRITES` is checked against the row the turn
    engine actually emits, not against a reading of the source. A declaration
    that drifts from its writer is the same fault one level up."""
    from types import SimpleNamespace

    from brain.turn.engine import RunEngine

    written: list[dict] = []
    engine = SimpleNamespace(
        store=SimpleNamespace(append=lambda table, row, writer: written.append(
            (table, row, writer))),
        writer="gateway", max_tool_iterations=8,
        #: BRIEF 621: the row names the bound THIS run kept.
        iteration_bound=lambda _run: 8)
    run = SimpleNamespace(
        run_id="r1", session_id=SESSION, tools_offered=9, tool_iterations=0,
        tool_calls_made=0, tool_ms=0, tool_cap_hit=False,
        tool_final_no_tools=False, tool_truncated=0, tool_deltas_seen=0,
        # TASK 177: the field the writer reads for `refused_read_only`.
        # The double is a `SimpleNamespace` on purpose -- a missing field
        # is an AttributeError the writer's `except` swallows, so the row
        # vanishes and this test reads `0 == 1`, which is how the key
        # announced itself here rather than passing silently.
        tool_refused_read_only=0,
        tool_deltas_dropped=0, request1_finish_reason="stop",
        # TASK 104 ITEM 4: the writer now reads the reply itself, so the double
        # has to carry it. A `SimpleNamespace` is exactly the construction site
        # CLAUDE.md's shared-type rule names -- it fails with an
        # `AttributeError` rather than silently, which is why it is here and
        # not a `getattr` default in the writer.
        text=BARE_PROMISE)

    RunEngine._record_tool_loop(engine, run)

    assert len(written) == 1, "one row per turn that was offered tools"
    table, row, _writer = written[0]
    assert table == "ledger"
    assert row["source"] == row_keys.TOOL_LOOP_SOURCE
    assert set(row["json"]) == row_keys.TOOL_LOOP_WRITES
    assert row["json"][row_keys.TOOL_LOOP_EVENT_KEY] == row_keys.TOOL_LOOP_EVENT
    assert row["json"][row_keys.TOOL_LOOP_RUN_ID] == "r1"
    assert row["json"][row_keys.TOOL_LOOP_CALLS] == 0
    # TASK 104 ITEM 4: the predicate's verdict on the reply, beside the calls
    # it is read against. `BARE_PROMISE` opens with a promise and `calls` is 0,
    # which is the fault this pair exists to count.
    assert row["json"][row_keys.TOOL_LOOP_OPENS_WITH_PROMISE] is True


# =====================================================================
# the predicate is the published one
# =====================================================================

def test_the_predicate_is_the_one_the_population_was_measured_with():
    """`bench/73/gx10-1/partB/b1_promise.py` is what makes the 14.1 % -> 3.8 %
    a statement about a population. Part B's own finding was that an
    unreproducible predicate is not a population; a second, silently different
    predicate in production would make the p-value a claim about code that
    does not exist. The bench script is imported and held equal, turn for
    turn, over the 173-row population it published.
    """
    partb = REPO / "bench" / "73" / "gx10-1" / "partB"
    spec = importlib.util.spec_from_file_location("b1_promise", partb / "b1_promise.py")
    assert spec is not None and spec.loader is not None
    b1 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b1)

    with (partb / "promise-turns.csv").open(newline="") as handle:
        population = list(csv.DictReader(handle))
    assert len(population) == 173, "the published population, unchanged"

    for row in population:
        sentence = row["promise_sentence"]
        assert b1.is_promise(sentence), sentence
        assert opens_with_promise(sentence), (
            f"the bench predicate and this module disagree on {sentence!r}")

    # And the cut follows the CSV's own outcome column, which is what arm 1
    # acted on: `kept` carried, `missed` cut, `no_tool_loop` carried.
    for row in population:
        sentence, outcome = row["promise_sentence"], row["outcome"]
        calls = None if outcome == "no_tool_loop" else int(row["calls"] or 0)
        assert is_bare_promise(sentence, calls) is (outcome == "missed"), (
            f"{outcome}: {sentence!r}")

    # The one live counter-example, named: the turn that opened with a promise
    # AND kept its call.
    kept = [r for r in population if r["outcome"] == "kept"]
    assert kept, "a population with no kept promise cannot test case 2"


def test_the_predicate_reads_the_opening_and_not_the_body():
    """"Opens with", not "contains". A turn that answers and then offers to
    look further is not this population, and cutting it would take an answer
    out of the robot's memory."""
    assert opens_with_promise("Give me a sec — I'll pull it")
    assert opens_with_promise("[EMOTION:thinking] [MOOD:flat] Let me check the log")
    assert not opens_with_promise(
        "It read 19 degrees at four. Let me check whether that sensor drifts.")
    assert not opens_with_promise("They are, but I can see how it'd look that way")
    assert not opens_with_promise("")
    assert not opens_with_promise(None)


# =====================================================================
# the seal: what the cut costs, as a number
# =====================================================================

def test_the_cut_never_moves_a_byte_the_engine_already_holds(store):
    """TASK 70 A.3's rule, which this change had to be measured against: the
    history region is sealed on the engine's block grid, and a seal knocked
    off that grid cost ~800 ms on every request when it last happened.

    The cut is taken at INGEST -- the entry never enters `entries` -- so the
    sealed text is append-only across it exactly as it is across an ordinary
    turn: every byte of every block already sealed is still there, unmoved.
    That is the whole reason the cut is done here and not by re-rendering the
    region. Part C's arm 1 measured the other shape: rebuilding the region
    with the rows removed re-prefilled 4 800 tokens (`cached 19200` against a
    24 000-token seal) on its first request.
    """
    asm = assembler(store, history_max_blocks=12)
    base = asm.aligned.tokens_after
    seals: list[tuple[int, int]] = []
    prefixes: list[str] = []

    for n in range(1, 6):
        if n == 3:
            say(store, f"r{n}", f"question {n} " + "word " * 40,
                BARE_PROMISE + " " + "word " * 40, calls=0)
        else:
            say(store, f"r{n}", f"question {n} " + "word " * 40,
                f"answer {n} " + "word " * 40, calls=1)
        asm.refresh_history(SESSION)
        if asm.histories[SESSION].needs_reseal:
            asm.seal_history(SESSION, stub_tokens)
        region = asm.histories[SESSION]
        seals.append((region.blocks, region.sealed_tokens))
        prefixes.append(region._sealed_text)

    # THE NUMBER THE BRIEF ASKS FOR: how often the cut moved the seal. Every
    # sealed prefix is a prefix of the next -- append-only, zero bytes moved,
    # across the turn that was cut as across the four that were not.
    moved = sum(1 for older, newer in zip(prefixes, prefixes[1:], strict=False)
                if not newer.startswith(older))
    assert moved == 0, "the cut moved the seal"

    # And the seal still lands on the block grid on every one of them.
    for blocks, tokens in seals:
        assert tokens == blocks * BLOCK_TOKENS, (blocks, tokens)
    assert stub_tokens(asm.build("x", session_id=SESSION).messages[0]["content"]) == (
        base + seals[-1][0] * BLOCK_TOKENS)

    assert asm.histories[SESSION].promises_cut == 1


def test_the_cut_costs_a_block_no_sooner_than_the_uncut_region_would(store):
    """The one real cost, stated as what it is: a region that carries fewer
    words reaches its ceiling LATER, never sooner. So the cut cannot cause an
    extra reseal, an extra fold, or an extra drop at the ceiling -- the three
    things that do move sealed bytes."""
    for n in range(1, 7):
        say(store, f"r{n}", f"question {n} " + "word " * 40,
            BARE_PROMISE + " " + "word " * 40, calls=0)
    asm = assembler(store, history_max_blocks=12)
    for _ in range(6):
        asm.refresh_history(SESSION)
        if asm.histories[SESSION].needs_reseal:
            asm.seal_history(SESSION, stub_tokens)
    region = asm.histories[SESSION]

    assert region.promises_cut == 6
    assert region.turns == 6, "six questions kept, six promises cut"
    # Six turns in, and the region has taken no more seals than its turns --
    # the cut cannot have forced one. It is strictly smaller than the region
    # that carried the promises, and smaller regions do not reseal sooner.
    assert region.reseeds <= 6, "no reseal the uncut region would not also take"
    assert region.dropped == 0, "and nothing shed at the ceiling"


# =====================================================================
# the scan that finds the row
# =====================================================================

def test_the_ledger_scan_is_bounded_and_anchored_on_the_turns_own_stamp(store):
    """`HistorySource._tool_loop_row` opens its window with `ts >= lo` -- one
    operator per column is all `store.query` takes -- and closes it in python
    on the turn's own stamp, because the engine writes the ledger row BEFORE
    the `turns` row (`_record_tool_loop` in the `finally` of `_stream`'s loop;
    `_finalize` after it returns). Measured over the 3,393 assistant turns in
    the live store that have one: the ledger row lands between 41 ms before
    the turn row and exactly on it. The window is 30 s.
    """
    source = HistorySource(store)
    assert source.TOOL_LOOP_WINDOW_S >= 30.0
    assert source.TOOL_LOOP_SCAN_ROWS >= 512

    say(store, "r1", "tell me about it", BARE_PROMISE, calls=0)
    rows = store.query("turns", where={"session_id": SESSION}, order="id asc")
    assert source.tool_calls_by_run(rows) == {"r1": 0}

    # A turn whose text is not a promise is never looked up at all: this read
    # sits on the fold path and pays only for the ~10 promise turns a day.
    ordinary = [dict(r, text="it read 19 degrees") for r in rows]
    assert source.tool_calls_by_run(ordinary) == {}


def test_an_unreadable_ledger_cuts_nothing(store):
    """"A store hiccup must cost a memory and never a turn" is the contract
    every other read in `HistorySource` keeps, and the failure direction here
    is the dangerous one: a swallowed error that cut turns would delete the
    robot's memory quietly."""
    fresh = SessionHistory(SESSION, block=BLOCK_TOKENS, layout=LAYOUT_PER_TURN)
    say(store, "r1", "tell me about it", BARE_PROMISE, calls=0)

    class Broken:
        def get(self, *a, **k):
            return None

        def query(self, table, **kw):
            if table == "ledger":
                raise RuntimeError("ledger unreadable")
            return store.query(table, **kw)

    HistorySource(Broken()).refresh(fresh)

    assert fresh.promises_cut == 0
    assert BARE_PROMISE[:40] in fresh.lines_text(), "the turn is carried"
