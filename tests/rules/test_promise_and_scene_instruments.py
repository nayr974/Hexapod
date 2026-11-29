"""Task 104 item 4: three durable fields, so tonight's faults can be COUNTED.

WHAT THE THREE ARE FOR, one line each, and what each replaces:

1. `tool_loop.opens_with_promise` -- the promise-without-a-call was measured by
   re-running a text predicate offline over `turns.text`, which is Ryan's
   conversation, every time anyone wanted the rate (results 104 §4.1 did it
   twice, with two predicates). The predicate is already LIVE production code
   on the fold path, so its verdict is free at row time.

2. `promises_cut`, on the fold's own `history_reseed` row and in the
   `turn_request` row's `fold` object -- task 73's fix had NO durable record
   that it had ever fired. `promises_cut` appeared in ZERO ledger rows and
   lived only on `/health.history` as a per-process counter, so across 17
   brain restarts "did the cut ever act on his history" could not be answered
   (results 104 §5; the same family as `/health.mind.reflective`, documented
   since task 18 and never wired, and `intent_call.gate`, write-only).

3. `turn_request.room_block` -- the CONFAB class (the robot answering as if it
   had looked) CANNOT be recomputed after the fact, because the prompt folds a
   scene sentence and a room roster into every turn and what was in context is
   not in the store: `perception.gist_call` records `chars: 72` and never the
   sentence, exactly as the privacy rule requires. So a scene claim with no
   `camera` call may be perfectly grounded, and for a claim that does not name
   its own source there was nothing to check it against, ever.

THE THIRD FIELD IS SPLIT, AND THAT IS A CORRECTION TO THE BRIEF. A char count
and a hash of the WHOLE block cannot do the job it was specified for:
`render_room` is never empty -- every one of its paths, including the four
blind ones, returns at least `## Room model (live)` plus a sentence -- so
`chars > 0` on essentially every turn and separates nothing. The line that is
often absent is the `Scene (vlm, ...)` line, withheld on four distinct
conditions, and that line is the whole of what a scene claim could be grounded
IN. `test_the_scene_line_is_what_separates_grounded_from_confabulated` is that
finding as an assertion.

PRIVACY. Every field here is a boolean, a count or a truncated SHA-256. No
character of Ryan's words, of the robot's words, or of the scene reaches any
row this file drives, and
`test_the_grounding_field_carries_no_byte_of_the_scene_or_the_roster` searches
the rendered row for the fixture's own text rather than asserting it.

MUST-FAIL RECEIPTS are in `docs/results/104-promise-without-a-call.md`; each
assertion below was driven against a broken version of the thing it guards
before it was trusted.
"""

from __future__ import annotations

import datetime
import json
import pathlib
import types

import pytest
from brain.context import blocks as blocks_mod
from brain.context.align import BLOCK_TOKENS, PrefixAligner
from brain.context.assembly import ROOM_SLOT, ContextAssembler, LiveBlockSource
from brain.context.blocks import (
    GIST_MAX_AGE_S,
    SCENE_PREFIX,
    TailBlock,
    scene_line,
)
from brain.context.history import (
    LAYOUT_PER_TURN,
    HistorySource,
    SessionHistory,
    opens_with_promise,
)
from brain.store import Store
from brain.turn.engine import RunEngine
from brain.turn.rows import TURN_REQUEST_ROOM_BLOCK, TURN_REQUEST_WRITES, digest
from brain.turn.turns import Run, Turn

from brain import row_keys
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"
NOW = 1_788_600_000.0

#: The live shapes, quoted from results 104 §2's table of the seven failures.
#: `bench/94/gx10-1/rows-r3.json`, arm A1: four of the seven open with one of
#: `prompts/TOOLS.md`'s own three worked examples.
A_PROMISE = "Let me take a look."
A_PLAIN = "They are, but I can see how it'd look that way."

#: The gist as perception folds it onto `state.room_now`: prose, longer than
#: `GIST_MAX_CHARS`, so the Scene line in the prompt is a clamp of it.
#: `tests/rules/test_console_prompt_tab.py`'s fixture, shape for shape.
GIST_TEXT = (
    "A man in a grey jumper sits at a desk under a shelf of records, typing on "
    "a mechanical keyboard beside a white mug, while a guitar leans against "
    "the wall behind him and the window shows late afternoon light."
)

#: A word that is in the roster and nowhere else, so a leak carries it.
ROSTER_NAME = "Zqxjryan"


def stub_tokens(text: str) -> int:
    """`bench/03/loadgen.py`'s convention, as the context tests use it."""
    return int(round(len(text.split()) / 0.75))


def _iso(now: float, ago_s: float) -> str:
    return (datetime.datetime.fromtimestamp(now - ago_s, datetime.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def room_row(*, gist_age_s: float = 40.0, gist: str | None = GIST_TEXT) -> dict:
    return {
        "ts": _iso(NOW, 5.0), "camera_ok": True, "people": 1, "unknowns": 0,
        "last_present_ts": _iso(NOW, 5.0), "names": [ROSTER_NAME],
        "gist": None if gist is None else {
            "text": gist, "ts": _iso(NOW, gist_age_s),
            "age_s": round(gist_age_s, 3), "tier": "b", "etag": '"abc-1"'},
    }


# =====================================================================
# 1. `tool_loop.opens_with_promise`
# =====================================================================

def _tool_loop_row(reply: str, *, calls: int = 0) -> dict:
    """One `tool_loop` row, through the real writer.

    The double is `tests/rules/test_promise_history_cut.py`'s, which is the
    file that owns this row's contract; it is a `SimpleNamespace` deliberately,
    because a missing field on it raises rather than defaulting silently.
    """
    written: list[tuple] = []
    engine = types.SimpleNamespace(
        store=types.SimpleNamespace(
            append=lambda table, row, writer: written.append((table, row, writer))),
        writer="gateway", max_tool_iterations=8,
        #: BRIEF 621: the row names the bound THIS run kept.
        iteration_bound=lambda _run: 8)
    run = types.SimpleNamespace(
        run_id="r1", session_id=SESSION, tools_offered=9, tool_iterations=0,
        tool_calls_made=calls, tool_ms=0, tool_cap_hit=False,
        tool_final_no_tools=False, tool_truncated=0, tool_deltas_seen=0,
        # TASK 177: the field the writer reads for `refused_read_only`.
        # The double is a `SimpleNamespace` on purpose -- a missing field
        # is an AttributeError the writer's `except` swallows, so the row
        # vanishes and this test reads `0 == 1`, which is how the key
        # announced itself here rather than passing silently.
        tool_refused_read_only=0,
        tool_deltas_dropped=0, request1_finish_reason="stop", text=reply)
    RunEngine._record_tool_loop(engine, run)
    assert len(written) == 1
    return written[0][1]["json"]


def test_the_promise_verdict_is_on_the_row_the_calls_are_on():
    """The whole point of the field: one row answers both halves.

    Before this, `opens_with_promise` lived only in the fold and in offline
    scripts, so the conditional rate of results 104 §4.1 -- 33 of 102 -- needed
    a pass over `turns.text`. With the boolean beside `calls` it is
    `opens_with_promise AND calls = 0` over the ledger alone.
    """
    key = row_keys.TOOL_LOOP_OPENS_WITH_PROMISE
    promised = _tool_loop_row(A_PROMISE, calls=0)
    assert promised[key] is True
    assert promised[row_keys.TOOL_LOOP_CALLS] == 0, "the fault, in one row"

    # And it is not a proxy for "made no call": a promise that KEPT its call is
    # the case a cut on the text alone gets wrong, and the row says both.
    kept = _tool_loop_row(A_PROMISE, calls=1)
    assert kept[key] is True and kept[row_keys.TOOL_LOOP_CALLS] == 1


def test_the_verdict_is_false_where_the_reply_did_not_promise():
    """A field that is true on everything counts nothing. `A_PLAIN` is one of
    `tests/rules/test_promise_history_cut.py`'s own negatives."""
    assert _tool_loop_row(A_PLAIN)[row_keys.TOOL_LOOP_OPENS_WITH_PROMISE] is False
    assert _tool_loop_row("")[row_keys.TOOL_LOOP_OPENS_WITH_PROMISE] is False


def test_the_row_writes_exactly_the_keys_it_declares_including_the_new_one():
    """`TOOL_LOOP_WRITES` is the row's contract and the new key is IN it.

    A key added to the writer and not to the declaration is a reader with no
    writer waiting to happen, which is what `row_keys` exists to stop.
    """
    row = _tool_loop_row(A_PROMISE)
    assert set(row) == row_keys.TOOL_LOOP_WRITES
    assert row_keys.TOOL_LOOP_OPENS_WITH_PROMISE in row_keys.TOOL_LOOP_WRITES
    assert row_keys.TOOL_LOOP_READS <= row_keys.TOOL_LOOP_WRITES


def test_the_field_is_the_production_predicate_and_not_a_second_copy():
    """Results 104's own rule: "an unreproducible predicate is not a
    population", and a second, silently different predicate here would make
    every rate computed off this field a claim about code that does not exist.
    The engine calls the SAME OBJECT the fold calls."""
    from brain.turn import engine as engine_mod

    assert engine_mod.opens_with_promise is opens_with_promise


# =====================================================================
# 2. `promises_cut`, durably
# =====================================================================

def _region_that_cut_one() -> SessionHistory:
    region = SessionHistory(SESSION, block=800, layout=LAYOUT_PER_TURN)
    region.append_rows(
        [{"id": 1, "role": "user", "run_id": "r1", "text": "where is the deed?",
          "ts": _iso(NOW, 20.0)},
         {"id": 2, "role": "assistant", "run_id": "r1", "text": A_PROMISE,
          "ts": _iso(NOW, 19.0)}],
        tool_calls_by_run={"r1": 0})
    assert region.promises_cut == 1, "the fixture must exercise the cut"
    return region


def _bare_reseed():
    from brain.context.history import HistoryReseed

    return HistoryReseed(
        session_id=SESSION, reason="ceiling", turns=1, dropped=0,
        blocks_before=1, blocks_after=1, prefix_tokens_before=800,
        prefix_tokens_after=800, filler_words=0, scale=1.0, at=NOW)


def test_the_default_keeps_every_older_construction_site_working():
    """CLAUDE.md: a field added to a shared type is followed by a grep for
    every construction site. `HistoryReseed` has one in `brain/` and this is
    the shape of the rest -- built with no `promises_cut` at all."""
    assert _bare_reseed().promises_cut == 0
    assert _bare_reseed().as_dict()["promises_cut"] == 0


def test_the_fold_row_records_that_the_cut_fired():
    """THE GAP THIS CLOSES, driven through the real `SessionHistory.seal`.

    `HistoryReseed.as_dict()` is what `Brain._record_history_row` appends to
    the ledger on every reseal -- 2,582 rows in the live store since
    2026-09-06 -- and until now not one of them said whether task 73's cut had
    ever removed a turn from Ryan's history.
    """
    region = _region_that_cut_one()
    region.append_rows(
        [{"id": 3, "role": "user", "run_id": "r2", "text": "and the other one",
          "ts": _iso(NOW, 10.0)},
         {"id": 4, "role": "assistant", "run_id": "r2", "text": "Upstairs.",
          "ts": _iso(NOW, 9.0)}],
        tool_calls_by_run={})
    aligner = PrefixAligner(stub_tokens, block=BLOCK_TOKENS)
    base = " ".join(["base"] * int(BLOCK_TOKENS * 0.75 * 9))
    reseed = region.seal(base, stub_tokens(base), aligner)
    assert reseed is not None, "the fixture must reach a seal"
    record = reseed.as_dict()
    assert record["event"] == "history_reseed"
    assert record["promises_cut"] == 1
    assert record["dropped"] == 0, \
        "and it is NOT `dropped`: that is the ceiling shedding its oldest entries"


def test_the_request_row_carries_the_counter_at_the_instant_it_went_out():
    """`turn_request.fold` is the region's state per REQUEST, which is the
    resolution that says WHEN the counter moved rather than only that it did.
    `dropped` was already in that object; `promises_cut` was not."""
    region = _region_that_cut_one()
    engine = types.SimpleNamespace(
        assembler=types.SimpleNamespace(histories={SESSION: region}))
    state = RunEngine._fold_state(engine, region)
    assert state["promises_cut"] == 1
    assert state["dropped"] == 0
    # And a region the engine cannot see costs the row a null, never the turn.
    assert RunEngine._fold_state(engine, None) == {}


# =====================================================================
# 3. the grounding field: `turn_request.room_block`
# =====================================================================

@pytest.fixture
def live(tmp_path):
    """A store with a room, a roster and a fresh gist, and an assembler over it."""
    with Store.open(tmp_path / "hexapod.db") as store:
        store.set("state", "room_now", {"json": room_row()},
                  writer="perception.room")
        store.set("entities", "person:ryan",
                  {"kind": "person", "label": ROSTER_NAME,
                   "last_seen": _iso(NOW, 4.0), "confidence": 0.9,
                   "source": "fused"}, writer="test")
        yield store


def _assembler(store, **kw) -> ContextAssembler:
    """`clock` is pinned because `_messages_for` takes no `now`.

    `build` stamps the turn from `self.clock()`, and the room row's freshness,
    the gist's age and `ago()` are all measured against that stamp -- so a
    fixture whose `ts` is built from a fixed `NOW` under the real wall clock
    renders the BLIND block and the Scene line is withheld for the wrong
    reason. That is not a hypothetical: it is how this file first read
    `scene_chars 0` on its grounded arm, which is also a small demonstration
    of the finding, since `room_chars` was non-zero throughout.
    """
    kw.setdefault("clock", lambda: NOW)
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                           live=LiveBlockSource(store, count_tokens=stub_tokens),
                           history=HistorySource(store), **kw)
    asm.align(stub_tokens)
    return asm


def _run() -> Run:
    return Run(run_id="r-104", session_id=SESSION,
               turn=Turn(text="what's in here?", session_id=SESSION),
               generation=0, started_at=NOW)


def _messages(asm: ContextAssembler, run: Run) -> None:
    """Drive the real `_messages_for`, which is what sets the fields."""
    engine = types.SimpleNamespace(assembler=asm, tools=None,
                                  _speaker_label=lambda _run: None,
                                  _read_only=RunEngine._read_only)
    engine._note_room_block = types.MethodType(RunEngine._note_room_block, engine)
    #: BRIEF 512: `_messages_for` asks this whether to name refused tools.
    engine._with_read_only_line = types.MethodType(
        RunEngine._with_read_only_line, engine)
    RunEngine._messages_for(engine, run)


def _request_row(run: Run, asm: ContextAssembler) -> dict:
    """One `turn_request` row, through the real `_record_request`."""
    written: list[tuple] = []
    engine = types.SimpleNamespace(
        record_requests=True, writer="gateway", assembler=asm,
        store=types.SimpleNamespace(
            append=lambda table, row, writer: written.append((table, row, writer))))
    engine._history_region = types.MethodType(RunEngine._history_region, engine)
    engine._fold_state = types.MethodType(RunEngine._fold_state, engine)
    request = types.SimpleNamespace(
        tier="a", messages=[{"role": "user", "content": "x"}], tools=None,
        max_tokens=64, temperature=None, stop=None, priority=0, thinking=False,
        thinking_budget=None, continue_final_message=False,
        top_p=None, top_k=None, min_p=None, presence_penalty=None, seed=None)
    RunEngine._record_request(engine, run, request, 1)
    assert len(written) == 1
    table, row, _writer = written[0]
    assert table == "ledger" and row["source"] == "gateway"
    return row["json"]


def test_the_row_carries_the_block_as_presence_and_identity(live):
    asm = _assembler(live)
    run = _run()
    _messages(asm, run)
    row = _request_row(run, asm)

    block = row[TURN_REQUEST_ROOM_BLOCK]
    assert set(block) == {"chars", "sha", "scene_chars", "scene_sha"}
    assert block["chars"] > 0 and block["sha"] is not None
    assert block["scene_chars"] > 0 and block["scene_sha"] is not None
    assert len(block["sha"]) == 16, "the same width as `system_sha`"
    assert block["chars"] == run.room_chars and block["sha"] == run.room_sha
    assert TURN_REQUEST_ROOM_BLOCK in TURN_REQUEST_WRITES
    assert set(row) == TURN_REQUEST_WRITES


def test_the_hash_is_the_hash_of_the_bytes_that_went_out(live):
    """Identity, not merely presence: the sha is the fitted slot's own digest,
    so two turns that carried the SAME block are joinable and two that carried
    different ones are distinguishable -- without either being readable."""
    asm = _assembler(live)
    run = _run()
    _messages(asm, run)
    built = asm.build(run.turn.text, session_id=SESSION)
    room = next(s.text for s in built.slots if s.name == ROOM_SLOT)
    assert run.room_sha == digest(room) and run.room_chars == len(room)
    assert run.scene_sha == digest(scene_line(room))
    assert run.scene_chars == len(scene_line(room))


def test_the_scene_line_is_what_separates_grounded_from_confabulated(live):
    """THE FINDING, AND THE CORRECTION TO THE BRIEF'S SHAPE.

    A char count of the whole block cannot distinguish "the robot was told
    what the camera saw" from "it was not": `render_room` never returns an
    empty string, so `chars > 0` on both. The Scene line is the discriminator,
    and `blocks._gist_line` withholds it on four conditions -- here, a gist
    past `GIST_MAX_AGE_S` (180 s) under a room row that is still fresh, which
    is the asymmetry `GIST_MAX_AGE_S`'s own note calls "the rule working".
    """
    fresh = _assembler(live)
    grounded = _run()
    _messages(fresh, grounded)

    live.set("state", "room_now",
             {"json": room_row(gist_age_s=GIST_MAX_AGE_S + 60.0)},
             writer="perception.room")
    stale = _assembler(live)
    ungrounded = _run()
    _messages(stale, ungrounded)

    # the block is present in BOTH -- which is why the block alone is not the
    # instrument
    assert grounded.room_chars > 0 and ungrounded.room_chars > 0
    # and the scene is present in exactly one of them
    assert grounded.scene_chars > 0 and grounded.scene_sha is not None
    assert ungrounded.scene_chars == 0 and ungrounded.scene_sha is None


def test_a_block_that_was_never_rendered_reads_as_absent_and_not_as_empty(live):
    """`sha` is `None`, not the hash of `""`. `turn/rows.digest` keeps that
    distinction on purpose and this is the field that needs it: "no block was
    rendered" (a warm, no live source) is a different fact from "the block was
    rendered and said nothing", and nothing can tell them apart from a count.
    """
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                           clock=lambda: NOW)  # live=None
    asm.align(stub_tokens)
    run = _run()
    _messages(asm, run)
    assert run.room_chars == 0 and run.room_sha is None
    assert run.scene_chars == 0 and run.scene_sha is None
    assert digest("") is not None, "the empty string HAS a hash; absence is None"

    block = _request_row(run, asm)[TURN_REQUEST_ROOM_BLOCK]
    assert block == {"chars": 0, "sha": None, "scene_chars": 0, "scene_sha": None}


def test_the_field_reads_the_fitted_slot_and_not_the_renderers_output(live):
    """The subtle one, and the reason the field is taken off
    `AssembledContext.slots`.

    `room` is UNPROTECTED and `fit_tail` trims it FIRST, so a long turn can
    take the whole block out of the prompt while `render_room` has produced it.
    A field read off the pre-fit string would say "present" on exactly the turn
    where the model was shown nothing. The console's own `_scene` has that bug
    in its docstring (corrected 2026-09-25) because nothing had ever compared
    the two.
    """
    asm = _assembler(live, tail_budget=12)
    run = _run()
    _messages(asm, run)
    assert ROOM_SLOT in asm.build(run.turn.text, session_id=SESSION).truncated, \
        "the fixture must exercise the trim"

    # what the RENDERER produced this turn, off the same live source, at the
    # same clock -- the string a field read before `fit_tail` would have seen
    rendered, _gist = LiveBlockSource(live, count_tokens=stub_tokens).room_and_gist(NOW)
    assert rendered.startswith("## Room model (live)") and SCENE_PREFIX in rendered
    # and what the tail actually carried, which is strictly less
    assert 0 <= run.room_chars < len(rendered), \
        "a field read off the pre-fit `room` would read the full block here"
    # a trimmed block is rejoined with spaces, so the Scene LINE is not a line
    assert run.scene_chars == 0


def test_the_grounding_field_carries_no_byte_of_the_scene_or_the_roster(live):
    """The privacy rule as a search, not as an assertion.

    `turns.text`, `ledger.json` and `turn_cut.partial` carry his conversation;
    this row must not. The scene is what the camera saw of his room and the
    roster is who was in it, and neither is ours.
    """
    asm = _assembler(live)
    run = _run()
    _messages(asm, run)
    rendered = json.dumps(_request_row(run, asm), ensure_ascii=False)

    assert run.room_chars > 0, "the block was there, so there is something to leak"
    for secret in (ROSTER_NAME, "grey jumper", "mechanical keyboard",
                   "late afternoon light", SCENE_PREFIX, "Room model",
                   run.turn.text):
        assert secret not in rendered, secret
    # nor any long run of the block itself
    room = next(s.text for s in asm.build(run.turn.text, session_id=SESSION).slots
                if s.name == ROOM_SLOT)
    for i in range(0, max(1, len(room) - 12), 7):
        assert room[i:i + 12] not in rendered


def test_the_instrument_cannot_cost_the_turn_its_reply(live):
    """The guard, driven rather than asserted.

    `_note_room_block` runs on the turn path, so an assembler whose
    `AssembledContext` has no `slots` -- a double, a future shape -- must cost
    the ROW a zero and never the turn an exception. The hash is inside the
    guard too, not only the lookup: `digest` ends in `text.encode("utf-8")`,
    which raises on a lone surrogate, and the block comes out of the store.
    """
    run = _run()
    engine = types.SimpleNamespace()
    RunEngine._note_room_block(engine, run, object())          # no `slots`
    assert run.room_chars == 0 and run.room_sha is None

    class Exploding:
        slots = (types.SimpleNamespace(name=ROOM_SLOT, text="\ud800"),)

    run.room_chars, run.room_sha = 7, "deadbeefdeadbeef"
    RunEngine._note_room_block(engine, run, Exploding())
    assert (run.room_chars, run.room_sha) == (7, "deadbeefdeadbeef"), \
        "a raise leaves the four fields as they were -- never half written"


# =====================================================================
# one constant, not two string literals
# =====================================================================

def test_the_scene_marker_is_one_constant_shared_by_its_writer_and_readers():
    """CLAUDE.md: "a reader and a writer share the key as one constant, never
    as two strings". `_gist_line` writes the marker and two places lift the
    line back out of a rendered block -- the console's `_scene` and this
    task's grounding field. Before item 4 the writer spelled
    `f"Scene (vlm, ..."` and the reader matched `startswith("Scene (")`.
    """
    assert SCENE_PREFIX == "Scene ("
    line = blocks_mod._gist_line(room_row(), now=NOW)
    assert line.startswith(SCENE_PREFIX)
    assert scene_line("## Room model (live)\nSeen 5 s ago.\n" + line) == line
    # and a block with no such line is not guessed at
    assert scene_line("## Room model (live)\nSeen 5 s ago.\n- A mug") == ""
    assert scene_line("") == ""
    # the lift is line-anchored: a block that merely MENTIONS the marker
    # mid-line is not a Scene line
    assert scene_line(f"- a shelf, {SCENE_PREFIX}vlm, 1 s ago): no") == ""


def test_the_slot_name_is_one_constant_too():
    """The engine reads the room slot out of another package's dataclass, which
    is the hop `pcm_sec`/`pcm_seconds` fell down."""
    assert ROOM_SLOT == "room"
    slots = [TailBlock(ROOM_SLOT, "x")]
    assert next(s.text for s in slots if s.name == ROOM_SLOT) == "x"
