"""Task 135 Part B: `played_ms_pi`, and the two readings it keeps apart.

RESULTS 118 8.5, THE DEFECT THIS FILE IS ABOUT. `run_aborted` carried
`speaking_audio_ms: 0` while **0.32 s was audible** -- 0.64 s synthesised,
`cleared_samples: 5120` at 16 kHz discarded -- because the figure published as
"reached the room" was built by subtracting a DISCARD counter from the
synthesis length. A discard counter is not a playback counter and
`buffered_max` is a high-water mark, not a total, so no quantity on the row
could answer the question and the only witness was Ryan, who had heard it.

THE SEAM MOVED ON 2026-10-03, AND THAT IS WHAT SECTION 4 IS NOW ABOUT. Part B
put the field on two rows, `turn_marks` for every reply and `run_aborted` for
an aborted one. The `turn_marks` half COULD NEVER BE FILLED: that row is
written when the gateway stops sending and the Pi's `speaker_report` -- the
only measurement of what the device was given -- lands **1.5 to 2.0 s later**,
once the device has drained. Measured on the live store: `played_ms_pi`
non-null on **0 of 12** `turn_marks` rows since the 04:42:22Z restart, with
`r97fd202e8351`'s row at 11:10:07.288Z against its frame at 11:10:08.821Z and
`r844afa20cea4`'s at 11:13:58.256Z against 11:14:00.211Z. `PLAYED.peek` there
answered `None` on EVERY reply, so the writer's comment explaining the nullity
as protection against handing over the previous reply's figure described every
reply rather than an exception.

So: the field is gone from `turn_marks`, kept on `run_aborted` where the
ordering genuinely differs AND IS UNMEASURED (0 such rows carry it, all-time),
and the console reads what reached the room off **`body.speaker`** -- written
from the same frame, after the drain, keyed by `run_id`, 12 rows with 12
`played_s` and 12 `run_id` over that window.

THE TWO THINGS THAT MUST NOT COLLAPSE INTO ONE, and every test below is one
of them:

  * **`None` is "not measured"; `0` is "nothing reached the room".** Three
    zeros meaning "not measured" is a recorded fault of this repo, and this is
    the row it was recorded on. `test_a_run_with_no_speaker_report_reads_null_
    and_not_zero` is the one the brief asks for by name.
  * **An abort AFTER the audio finished is not an abort at the first word.**
    `cleared_samples` reads 0 for both (`body/src/body/frames.py:513-517` says
    so at the emitter), which is why the old arithmetic lied, and
    `played_ms_pi` reads the full length for the first and a sliver for the
    second.

EVERY FIXTURE IS BUILT BY CALLING THE BODY'S OWN FRAME BUILDER with a scripted
input -- `body.frames.speaker_report`, the function the Pi's shell calls
(`body/src/body/shell/audio.py:_emit_speaker_report`) -- and then driven
through the real dispatcher and the real parser. Nothing here hand-writes the
frame dict: task 112 invented eleven keys by hand-building fixtures across a
package boundary, and task 134's `samples_out` is a field whose spelling this
side has never seen until today.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import pathlib

import body.frames as bf
import brain.row_keys as bk
import jsonschema
import perception.row_keys as pk
import pytest
from brain.body import BodyTelemetry, v2
from brain.body.telemetry import LEDGER_SOURCE
from brain.console import mind_views
from brain.gateway_voice.marks import build_turn_marks_row
from brain.row_keys import BODY_SPEAKER_EVENT, EVENT, PLAYED_MS_PI
from brain.store import Store
from brain.turn import why
from brain.turn.heard import Listening, Speaking
from brain.turn.played import MAX_RUNS, PLAYED, PlayedRegistry, played_ms

from tests.rules.telemetry_harness import dispatch

#: The `writer` every seeded row wears. A test's own name, so a row this file
#: wrote is never mistaken for one a faculty did.
WRITER = "tests.rules.test_played_ms_pi"

REPO = pathlib.Path(__file__).resolve().parents[2]
V2_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)

#: THE RESULTS 118 8.5 CASE, IN SAMPLES. The reply synthesised 0.64 s and the
#: room heard 0.32 s, on a device running at 16 kHz -- so 10,240 samples
#: handed out in full and 5,120 of them when it was cut half way.
DEVICE_RATE = 16_000
FULL_SAMPLES = 10_240          # 0.640 s
HALF_SAMPLES = 5_120           # 0.320 s


def rid(n: int) -> str:
    """`r` + 12 lowercase hex, the shape the frozen contract requires
    (`$defs/run_id`) and the shape `engine.py:330-331` mints.

    A READABLE run id is refused by the schema, and the schema is checked on
    every frame below so that no test can pass on a frame no body could send.
    So the meaning lives in the constant's NAME and the id is only an id.
    """
    return "r" + format(n, "012x")


#: One per reply the tests below describe, named for what happened to it.
RUN_FULL = rid(0x640)          # played in full: 0.640 s
RUN_CUT = rid(0x320)           # cut half way: 0.320 s
RUN_SILENT = rid(0x0)          # a report of zero samples: a measured silence
RUN_OLD = rid(0x8_6)           # a body older than 0.8.7, no fields at all
RUN_UNREPORTED = rid(0xDEAD)   # no `speaker_report` ever arrived
RUN_SECOND = rid(0xBEEF)       # the reply after one that WAS reported
RUN_TWICE = rid(0xCAFE)        # read twice, for `peek` not being `take`
RUN_TWO_REPORTS = rid(0xFADE)  # two reports for one run


def speaker_report(*, run_id, samples_out, end_reason="drained",
                   cleared_samples=0, clears=0, device_rate=DEVICE_RATE,
                   ts="2026-10-02T12:00:00.100Z", **over):
    """ONE `speaker_report` frame, from the BODY'S OWN BUILDER.

    The counts are the ones the Pi's emitter differences against the reply's
    `start_mark` (`body/src/body/shell/audio.py:3755`), passed as a scripted
    input rather than invented: `played_s` is then DERIVED by
    `body/src/body/frames.py:543` and not by this test, so a change to the
    body's arithmetic arrives here as a failure instead of being mirrored.
    """
    frame = bf.speaker_report(
        run_id=run_id, buffered_max=8192, buffered_end=0,
        underruns=0, underruns_speech=0, underruns_filler=0,
        filler_dropped_samples=0, cleared_samples=cleared_samples,
        clears=clears, behind_ms=12.5, device_rate=device_rate,
        end_reason=end_reason, samples_out=samples_out, ts=ts, **over)
    # Conformant to the frozen contract, so no test below can pass on a frame
    # no body could send. `additionalProperties` is true on this frame, which
    # is how task 134's two fields travel against a schema nobody re-froze.
    jsonschema.Draft202012Validator(V2_SCHEMA).validate(frame)
    return frame


class _NullStore:
    """A store that accepts a row and keeps it. `BodyTelemetry` writes through
    `store.append`, and the tests that care about the ROW use a real `Store`;
    the ones that care only about the registry use this, so the chain under
    test is the dispatcher, the parser and the sink and not sqlite."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, dict]] = []

    def append(self, table, row, **kw):
        self.rows.append((table, dict(row)))
        return len(self.rows)


def feed(frames, *, store=None, session_id="bench-135b"):
    """Through the REAL dispatcher and the real parser into the real sink."""
    sink = BodyTelemetry(store if store is not None else _NullStore())
    for frame in frames:
        asyncio.run(dispatch(None, session_id, frame, telemetry=sink))
    return sink


def marks_row(run_id, *, pcm_bytes=48_000, sample_rate=24_000):
    """One `turn_marks` row FROM ITS OWN WRITER.

    `pcm_bytes` at 24 kHz is 1.0 s SENT. The DEVICE's figure is not on this
    row and cannot be passed to its writer any more (2026-10-03); it is joined
    from the `body.speaker` row by `run_id`, which is what the page does.
    """
    return build_turn_marks_row(
        marks={}, session_id="s0", socket_id="k1", run_id=run_id,
        pcm_bytes=pcm_bytes, sample_rate=sample_rate,
        now_monotonic=1.0, now_wall=1_789_000_000.0)


@pytest.fixture(autouse=True)
def _clean_registry():
    """`PLAYED` is process-wide, as `HEARD` and `COMMITS` are, so this file
    swaps it clean on both sides of every test. A singleton a test file
    touches and does not restore fails an unrelated test in another order --
    `test_playback_gates.py` against `test_yield.py`, 2026-09-25."""
    PLAYED.clear()
    yield
    PLAYED.clear()


# =====================================================================
# 1. the body's number reaches the brain at all
# =====================================================================


def test_the_bodys_own_builder_derives_played_s_and_the_parser_keeps_it():
    """The chain, end to end, with the arithmetic left on the body's side.

    0.64 s is results 118 8.5's synthesised length and 16 kHz is the device it
    was played on, so this is that reply's own numbers.
    """
    frame = speaker_report(run_id=RUN_FULL, samples_out=FULL_SAMPLES)
    assert frame["samples_out"] == FULL_SAMPLES
    assert frame["played_s"] == pytest.approx(0.640)
    parsed = v2.parse(frame)
    assert parsed is not None
    assert parsed.data["samples_out"] == FULL_SAMPLES
    assert parsed.data["played_s"] == pytest.approx(0.640)
    # And the registry the two rows read, in milliseconds.
    feed([frame])
    assert PLAYED.peek(RUN_FULL) == pytest.approx(640.0)


def test_the_body_speaker_row_carries_the_two_fields_the_whitelist_dropped(tmp_path):
    """**THE WHITELIST IS THE FAULT.** This row was read through fifteen names
    and `samples_out` -- the one field on the frame that measures PLAYBACK --
    was not one of them, so the question was answered from `cleared_samples`
    (results 118 8.1a, retracted). Both fields are on the row now, under the
    body's own spellings."""
    with Store.open(tmp_path / "hexapod.db") as store:
        feed([speaker_report(run_id=RUN_FULL, samples_out=FULL_SAMPLES)],
             store=store)
        rows = [r for r in store.query("ledger", where={"source": LEDGER_SOURCE},
                                       order="id asc")
                if isinstance(r.get("json"), dict)
                and r["json"].get(EVENT) == BODY_SPEAKER_EVENT]
        assert len(rows) == 1
        payload = rows[0]["json"]
        assert payload["samples_out"] == FULL_SAMPLES
        assert payload["played_s"] == pytest.approx(0.640)
        # SEEN TO FAIL AGAINST THE PRE-FIX ROW, task 34's `pcm_sec` shape: the
        # fifteen names the old read had are all still there, and asking that
        # row for the playback field returned the nothing that is not a zero.
        old_shape = {k: v for k, v in payload.items()
                     if k not in ("samples_out", "played_s")}
        assert old_shape.get("samples_out") is None
        assert old_shape.get("cleared_samples") == 0, (
            "the discard counter reads 0 on a reply that played in full, "
            "which is exactly why it could never answer the question")


# =====================================================================
# 2. `None`, not `0` -- the assertion the brief asks for by name
# =====================================================================


def test_a_run_with_no_speaker_report_reads_null_and_not_zero():
    """THE ONE THE BRIEF NAMES. No report for the run, on both rows.

    `0` would say nothing reached the room, which is a measurement. Nothing
    was measured. The two are different facts and this is the test that holds
    them apart.

    ON `run_aborted` ALONE SINCE 2026-10-03. The `turn_marks` half of this
    assertion was removed with the field; the ordering that made it always
    `None` is driven by
    `test_the_turn_marks_row_can_no_longer_carry_the_figure`.
    """
    aborted = why.build_aborted_row(
        run_id=RUN_UNREPORTED, session_id="s1", reason="user",
        streamed=True, played_ms_pi=PLAYED.peek(RUN_UNREPORTED))

    for row, name in ((aborted, "run_aborted"),):
        assert PLAYED_MS_PI in row, (
            f"{name} must carry the key on every row, so no reader has to "
            "branch on the row's vintage")
        assert row[PLAYED_MS_PI] is None, f"{name} read {row[PLAYED_MS_PI]!r}"
        assert row[PLAYED_MS_PI] != 0, (
            f"{name}: a zero here says nothing reached the room, and nothing "
            "was measured -- three zeros meaning 'not measured' is a recorded "
            "fault of this repo")
        # In Python `0 == False == 0.0`, so the identity is asserted too: a
        # future `or 0` or `int(... or 0)` in the writer would pass the
        # inequality above and fail here.
        assert row[PLAYED_MS_PI] is not False


def test_a_measured_zero_is_a_zero_and_is_not_the_absence():
    """THE OTHER HALF, and it is why `None` had to be the absence. A report
    of zero samples IS a measurement -- the device was given nothing, which
    happens on a barge that landed before the first chunk -- and it must read
    `0.0` and not `None`, or the field collapses back into one value for two
    facts."""
    feed([speaker_report(run_id=RUN_SILENT, samples_out=0,
                         end_reason="cancelled", cleared_samples=0, clears=1)])
    assert PLAYED.peek(RUN_SILENT) == 0.0
    assert PLAYED.peek(RUN_SILENT) is not None
    row = why.build_aborted_row(
        run_id=RUN_SILENT, session_id="s1", reason="user", streamed=True,
        played_ms_pi=PLAYED.peek(RUN_SILENT))
    assert row[PLAYED_MS_PI] == 0.0
    assert row[PLAYED_MS_PI] is not None


def test_a_body_older_than_0_8_7_reads_null_all_the_way_through(tmp_path):
    """ADDITIVE, AND THE ROLLBACK DEPENDS ON IT (contract 3.11). body 0.8.6
    sends the frame without the two fields and 0.8.2 sends no frame at all;
    both must read `None` and neither may read 0.

    `_int_or`/`_float_or` -- right for the frame's COUNTS, where absent and
    zero mean the same thing -- would coerce both to 0 here, which is the
    whole reason `brain/body/v2.py:_number_or_none` exists.
    """
    full = speaker_report(run_id=RUN_OLD, samples_out=FULL_SAMPLES)
    older = {k: v for k, v in full.items()
             if k not in ("samples_out", "played_s")}
    jsonschema.Draft202012Validator(V2_SCHEMA).validate(older)
    parsed = v2.parse(older)
    assert parsed is not None, "an older body's frame still parses"
    assert parsed.data["samples_out"] is None
    assert parsed.data["played_s"] is None

    with Store.open(tmp_path / "hexapod.db") as store:
        feed([older], store=store)
        assert PLAYED.peek(RUN_OLD) is None, (
            "a frame that said nothing about playback must leave no figure, "
            "so a later report for the same run can still fill the slot and "
            "there is one absence rather than two")
        payload = next(r["json"] for r in store.query("ledger", order="id asc")
                       if isinstance(r.get("json"), dict)
                       and r["json"].get(EVENT) == BODY_SPEAKER_EVENT)
        assert payload["played_s"] is None
        assert payload["samples_out"] is None
        # The counts beside them are unchanged and still zero-defaulted,
        # which is the distinction this task is making, not a regression.
        assert payload["underruns"] == 0 and payload["cleared_samples"] == 0


def test_the_pre_fix_coercion_is_seen_to_produce_the_zero_that_was_published():
    """**SEEN TO FAIL, WHICH IS WHAT MAKES THE FIX A FIX.**

    The spelling every other count on this frame uses is right for a count and
    wrong here, and this is the line that would have been written without
    results 118 8.5: an older body's frame, read through `_float_or(..., 0.0)`,
    reports `0.0` for what reached the room. That is the published figure, in
    one expression, beside the reading that replaces it.
    """
    older = {k: v for k, v in
             speaker_report(run_id=RUN_OLD, samples_out=FULL_SAMPLES).items()
             if k not in ("samples_out", "played_s")}
    assert v2._float_or(older.get("played_s"), 0.0) == 0.0
    assert v2._int_or(older.get("samples_out")) == 0
    # And the readings the parser really takes.
    assert v2._number_or_none(older.get("played_s")) is None
    assert v2._count_or_none(older.get("samples_out")) is None
    assert v2._float_or(older.get("played_s"), 0.0) != v2._number_or_none(
        older.get("played_s")), (
        "if these agreed the distinction would not exist and every test above "
        "would pass under the coercion that produced the fault")


@pytest.mark.parametrize("value", [None, "0.64", [0.64], {"s": 1}, True, False,
                                   float("nan"), float("inf"), -0.001])
def test_an_unreadable_played_s_is_an_absence_and_never_a_duration(value):
    """A record is never worth the socket, and an unreadable answer must not
    be read as the good one (`position_source`'s rule).

    `True` is in the list on purpose: a bool is an `int` in Python, so
    `_float_or(True, 0.0)` is 1.0 and `played_ms(True)` would be 1 ms of
    audio. `False` would be a measured zero that nobody measured.
    """
    assert played_ms(value) is None
    assert v2._number_or_none(value) is None
    assert v2._count_or_none(value) is None
    reg = PlayedRegistry()
    reg.note("r", value)
    assert reg.peek("r") is None


# =====================================================================
# 3. THE UNTIDY CASE: an abort AFTER playback completed
# =====================================================================


def test_an_abort_after_the_audio_finished_reads_the_full_length():
    """**THE CASE THE OLD ARITHMETIC LIED ABOUT**, and the one results 118 8.5
    said was the only one that proves the fix.

    The sequence is the real one and in the real order: the device drains, the
    Pi sends its `speaker_report`, and only THEN does the abort land (a merge,
    a late `chat.abort`, a barge on the silence after the reply). The run is
    `ABORTED` and the reply was heard in full.

    What the row said before: `speaking_audio_ms` is `None` here, because the
    speaking socket is no longer playing at the abort's instant and the row
    refuses to report a finished reply's numbers against this abort -- and
    where the old reader DID produce a figure it came from `cleared_samples`,
    which is 0 on a drained reply exactly as it is on a reply cut at the first
    word. Two opposite events, one number.
    """
    report = speaker_report(run_id=RUN_FULL, samples_out=FULL_SAMPLES,
                            end_reason="drained", cleared_samples=0, clears=0)
    feed([report])
    # The abort arrives after the report. `Speaking` says not playing, which
    # is the truth: the audio had finished.
    row = why.build_aborted_row(
        run_id=RUN_FULL, session_id="s1", reason="user",
        # The deployed shape: the Pi's `chat.abort` with no reason of its own,
        # which the brain defaults to `user` and classifies `body_abort`
        # (143 of 143 on this row's first live day).
        origin=why.ORIGIN_BODY, streamed=True,
        listening=Listening(speaking=Speaking(playing=False, audio_ms=640,
                                              elapsed_ms=700)),
        played_ms_pi=PLAYED.peek(RUN_FULL))

    assert row["why"] == why.WHY_BODY_ABORT
    assert row[PLAYED_MS_PI] == pytest.approx(640.0), (
        "the reply played in full and the row has to say so")
    # THE OLD ANSWER, ON THE SAME ROW, SEEN TO BE USELESS HERE.
    assert row["speaking"] is False
    assert row["speaking_audio_ms"] is None, (
        "the gateway's count is null on an abort after the audio ended, so it "
        "cannot distinguish this from a reply that never made a sound")
    assert report["cleared_samples"] == 0, (
        "and the discard counter reads 0 -- the same 0 it reads for an abort "
        "at the first word, which is the whole defect")


def test_an_abort_at_the_first_word_and_one_after_the_reply_are_told_apart():
    """THE DISCRIMINATING PAIR. Both runs abort; one was heard in full and one
    was cut half way. `cleared_samples` cannot tell them apart and
    `played_ms_pi` can -- 0.640 s against 0.320 s, which is results 118 8.5's
    own two numbers."""
    feed([
        speaker_report(run_id=RUN_FULL, samples_out=FULL_SAMPLES,
                       end_reason="drained"),
        # The barge: half the samples reached the device and the rest were
        # thrown away. `cleared_samples` counts the DISCARD, which is the
        # quantity the old figure was built from.
        speaker_report(run_id=RUN_CUT, samples_out=HALF_SAMPLES,
                       end_reason="cancelled",
                       cleared_samples=HALF_SAMPLES, clears=1),
    ])
    rows = {
        rid: why.build_aborted_row(run_id=rid, session_id="s1", reason="user",
                                   streamed=True, played_ms_pi=PLAYED.peek(rid))
        for rid in (RUN_FULL, RUN_CUT)
    }
    assert rows[RUN_FULL][PLAYED_MS_PI] == pytest.approx(640.0)
    assert rows[RUN_CUT][PLAYED_MS_PI] == pytest.approx(320.0)
    assert rows[RUN_FULL][PLAYED_MS_PI] != rows[RUN_CUT][PLAYED_MS_PI], (
        "two opposite events have to produce two numbers; under "
        "`cleared_samples` the full reply read 0 and so did a reply cut at "
        "the first word")


def test_the_figure_is_per_run_and_never_inherited_by_the_next_reply():
    """Keyed by `run_id`, which is why it cannot lie by a near miss.

    A per-session slot would hand a reply whose report had not arrived the
    PREVIOUS reply's playback figure -- the silent, cumulative failure
    `gateway_voice/speech_end_registry.py` was written about, where a
    nearest-in-time pairing shifts every later reading and nothing in the
    output says so.
    """
    feed([speaker_report(run_id=RUN_FULL, samples_out=FULL_SAMPLES)])
    assert PLAYED.peek(RUN_FULL) == pytest.approx(640.0)
    assert PLAYED.peek(RUN_SECOND) is None, (
        "the next reply has its own run id and no report of its own")
    row = why.build_aborted_row(run_id=RUN_SECOND, session_id="s1",
                                reason="user", streamed=True,
                                played_ms_pi=PLAYED.peek(RUN_SECOND))
    assert row[PLAYED_MS_PI] is None


def test_a_report_with_no_run_id_is_joinable_to_nothing_and_is_dropped():
    """Invariant 11: "the body will see runs it did not start". Such a report
    is joinable to nothing and must not be stored under a placeholder, which
    would be the per-session slot by another route."""
    feed([speaker_report(run_id=None, samples_out=FULL_SAMPLES)])
    assert PLAYED.peek(None) is None
    assert PLAYED.peek("") is None
    assert PLAYED.peek(RUN_FULL) is None


def test_peek_does_not_take_so_a_second_reading_is_the_same_reading():
    """A read that consumed the slot would make any second reading of a run
    say "not measured" about a run that was measured --
    `speech_end_registry.peek`'s rule, for its reason.

    THE TWO ROWS ARE NOW ONE (2026-10-03), and the rule outlives the reason it
    was written for: two sites write `run_aborted` (`_record_aborted` for an
    aborted run, `_drop_queued` for a turn that aged out of the slot), and a
    figure the body may report before OR after the row that wants it is the
    wrong thing to clear on a read.
    """
    feed([speaker_report(run_id=RUN_TWICE, samples_out=FULL_SAMPLES)])
    assert PLAYED.peek(RUN_TWICE) == pytest.approx(640.0)
    assert PLAYED.peek(RUN_TWICE) == pytest.approx(640.0)
    first = why.build_aborted_row(
        run_id=RUN_TWICE, session_id="s1", reason="user", streamed=True,
        played_ms_pi=PLAYED.peek(RUN_TWICE))
    second = why.build_aborted_row(
        run_id=RUN_TWICE, session_id="s1", reason="aged_out", streamed=False,
        played_ms_pi=PLAYED.peek(RUN_TWICE))
    assert first[PLAYED_MS_PI] == second[PLAYED_MS_PI] == pytest.approx(640.0)


def test_the_registry_is_bounded_and_evicts_the_oldest():
    """The brain outlives its runs by thousands. One slot per run with no cap
    is a leak; the cap is in RUNS so a reader can check it against the store's
    own run count."""
    reg = PlayedRegistry()
    for i in range(MAX_RUNS + 5):
        reg.note(f"r{i}", 0.1)
    assert reg.peek("r0") is None, "the oldest is gone"
    assert reg.peek(f"r{MAX_RUNS + 4}") == pytest.approx(100.0)
    assert len(reg._runs) == MAX_RUNS


def test_the_later_report_wins_when_a_run_somehow_sends_two():
    """One run reaches one of the two emitters (`_tick_playback`'s end branch
    or `_cancel_run`), so this cannot happen today; a body that sent both
    would mean the device kept playing after the first, and the larger count
    is then the honest one."""
    feed([
        speaker_report(run_id=RUN_TWO_REPORTS, samples_out=HALF_SAMPLES,
                       end_reason="cancelled"),
        speaker_report(run_id=RUN_TWO_REPORTS, samples_out=FULL_SAMPLES,
                       end_reason="drained"),
    ])
    assert PLAYED.peek(RUN_TWO_REPORTS) == pytest.approx(640.0)


# =====================================================================
# 4. the summarising row, and the two keys modules
# =====================================================================


def test_the_turn_marks_row_can_no_longer_carry_the_figure():
    """**SEEN TO FAIL: THE REMOVAL ITSELF.** Three ways the field is gone, so
    that putting it back is red rather than silently empty again.

    THE CAUSE, MEASURED. `turn_marks` is written when the gateway stops
    sending; the `speaker_report` the figure is made of lands 1.5 to 2.0 s
    later, once the Pi's device has drained (`r97fd202e8351`: row
    11:10:07.288Z, frame 11:10:08.821Z; `r844afa20cea4`: 11:13:58.256Z against
    11:14:00.211Z). `PLAYED.peek(run_id)` at row-write time answered `None` on
    0 of 12 rows' worth of replies -- that is, on all of them -- so the column
    was a dash for every reply the robot has spoken since 04:42:22Z.

    A WRITER THAT STILL ACCEPTED THE ARGUMENT would be a field that silently
    reads `None` for ever, which is the shape of the fault and not a fix, so
    the keyword is gone from the signature and not defaulted.
    """
    feed([speaker_report(run_id=RUN_FULL, samples_out=FULL_SAMPLES)])
    row = build_turn_marks_row(
        marks={}, session_id="s1", socket_id="k1", run_id=RUN_FULL,
        pcm_bytes=48_000, sample_rate=24_000,
        now_monotonic=100.0, now_wall=1_789_000_000.0)
    assert PLAYED_MS_PI not in row, (
        "the key is not on the row, not merely null on it: a null column is "
        "what the last eight months of these rows already have")
    assert PLAYED_MS_PI not in bk.TURN_MARKS_WRITES
    assert PLAYED_MS_PI not in bk.TURN_MARKS_READS
    assert "played_ms_pi" not in inspect.signature(
        build_turn_marks_row).parameters, (
        "and the writer cannot be handed one, so a caller that tries is a "
        "TypeError at the call site rather than a column of nulls")
    with pytest.raises(TypeError):
        build_turn_marks_row(
            marks={}, session_id="s1", socket_id="k1", run_id=RUN_FULL,
            now_monotonic=100.0, now_wall=1_789_000_000.0,
            played_ms_pi=640.0)
    # AND NOTHING ELSE LEFT THE ROW. `pcm_seconds` -- the gateway's own count,
    # "what the Pi could have played" -- is still here, which is what makes
    # the join below a comparison rather than a replacement.
    assert row["pcm_seconds"] == pytest.approx(1.0), "1.0 s SENT at 24 kHz"
    assert row["sample_rate"] == 24_000


def test_the_sent_against_played_pair_is_now_a_join_on_run_id(tmp_path):
    """THE COMPARISON 118 8.5 COULD NOT MAKE, KEPT -- across two rows.

    `pcm_seconds` on `turn_marks` is what the gateway SENT at 24 kHz;
    `played_s` on `body.speaker` is what the DEVICE was given at its own rate.
    They sat side by side on one row and one of them was always null. Joined
    on `run_id` they are both real, and the rates still differ, which is why
    the device's figure is named for its source rather than derived here.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        feed([speaker_report(run_id=RUN_FULL, samples_out=FULL_SAMPLES)],
             store=store)
        speaker = next(
            r["json"] for r in store.query("ledger", order="id asc")
            if isinstance(r.get("json"), dict)
            and r["json"].get(EVENT) == BODY_SPEAKER_EVENT)
    marks = marks_row(RUN_FULL)
    assert marks["run_id"] == speaker["run_id"] == RUN_FULL, (
        "the join column, on both rows, under one spelling")
    assert marks["pcm_seconds"] == pytest.approx(1.0)
    assert speaker[bk.BODY_SPEAKER_PLAYED_S] == pytest.approx(0.640)
    assert played_ms(speaker[bk.BODY_SPEAKER_PLAYED_S]) == pytest.approx(640.0)
    assert marks["sample_rate"] != speaker["device_rate"], (
        "24 kHz sent against 16 kHz played: the two numbers are on different "
        "axes and neither is derived from the other")


def test_the_abort_row_is_the_only_carrier_and_the_path_is_unmeasured():
    """**THE KEPT HALF, AND IT HAS NEVER BEEN SEEN.**

    `run_aborted` keeps `played_ms_pi` because `_record_aborted` runs inside
    `_finalize` and the untidy case the field exists for -- an abort AFTER the
    audio finished -- should have its `speaker_report` already in hand there.
    That is an argument from the writers.

    IT IS NOT A MEASUREMENT: **0 `run_aborted` rows carry the key, all-time**
    (read on the live store, 2026-10-03), because no run has aborted since it
    landed. This test is where that stands written as a check instead of a
    comment, and it asserts the two structural facts that are checkable here:
    the abort row is the ONLY row shape that takes the figure, and the writer
    still accepts it. A reader of the field must treat its absence over a
    window as "no abort was recorded with it" and never as evidence about
    playback. The first abort after a drained reply is the measurement.
    """
    assert "played_ms_pi" in inspect.signature(
        why.build_aborted_row).parameters
    assert "played_ms_pi" not in inspect.signature(
        build_turn_marks_row).parameters
    aborted = why.build_aborted_row(run_id=RUN_FULL, session_id="s1",
                                    reason="user", streamed=True,
                                    played_ms_pi=640.0)
    assert aborted[PLAYED_MS_PI] == pytest.approx(640.0)
    assert PLAYED_MS_PI not in marks_row(RUN_FULL)
    # The two `peek` sites both feed THIS row and not the marks row, which is
    # the fact the removal turned on: `engine.py:_record_aborted` and
    # `engine.py:_drop_queued` build `run_aborted`, and `session.py` -- the
    # one site that built `turn_marks` -- no longer reads the registry at all.
    import brain.gateway_voice.session as _session
    assert not hasattr(_session, "PLAYED"), (
        "the voice session's import of the registry went with its only read")


def test_the_key_is_declared_identically_in_both_row_keys_modules():
    """TASK 132'S LESSON, ASSERTED HERE AS WELL AS IN THE MIRROR TEST. A key
    added to one module alone was 8 anchored FAILED in
    `tests/rules/test_row_keys.py` -- a file the change never touched -- with
    lint and the author's own tests green throughout. The pair lands in one
    commit."""
    assert bk.PLAYED_MS_PI == pk.PLAYED_MS_PI == "played_ms_pi"
    assert "PLAYED_MS_PI" in bk.__all__
    assert "PLAYED_MS_PI" in pk.__all__


def test_the_declared_turn_marks_surface_no_longer_holds_the_key():
    """`WRITES` is held to EQUALITY against the real row, so a declaration the
    writer does not write is red -- which is why the declaration had to move
    with the field rather than be left behind as documentation.

    AND THE KEY FALLS OUT OF `LINTED` WITH IT, which is a real loss stated
    out loud: `run_aborted` is not a declared surface in `brain/row_keys.py`,
    so `LINTED` -- built from the surfaces -- no longer holds this name and a
    bare `"played_ms_pi"` in a registered file would not be flagged. The name
    is nevertheless spelled through the constant at both `peek` sites and at
    the reader, and this test is the record of what is no longer enforced
    mechanically.
    """
    assert bk.PLAYED_MS_PI not in bk.TURN_MARKS_WRITES
    assert bk.PLAYED_MS_PI not in bk.TURN_MARKS_READS
    assert bk.TURN_MARKS_READS <= bk.TURN_MARKS_WRITES
    assert bk.PLAYED_MS_PI not in bk.LINTED
    assert "run_aborted" not in bk.SURFACES, (
        "if `run_aborted` ever becomes a declared surface the key goes into "
        "its sets and this assertion is the prompt")
    # The CONSTANT is still declared, in both modules, because the field still
    # exists on `run_aborted`. A key removed from one row is not a key deleted.
    assert bk.PLAYED_MS_PI == pk.PLAYED_MS_PI == "played_ms_pi"


def test_the_body_speaker_rows_playback_key_is_a_constant_on_both_sides():
    """THE NEW CROSS-MODULE READ, THROUGH ONE CONSTANT. `brain/body/
    telemetry.py` writes `played_s` onto the `body.speaker` row and
    `console/mind_views.py` now reads it; until 2026-10-03 nothing outside the
    writer named it, and the row is a dict literal, which the lint does not
    flag. `pcm_sec` against `pcm_seconds` (task 34) is what the rule is made
    of, so the name is a constant before the second reader exists -- not
    after.

    NOT mirrored into `perception/row_keys.py`: `BODY_SPEAKER_EVENT` is not
    there either (perception has no reader of any `body.speaker` field), and
    `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree` mirrors
    perception's names INTO the brain, not the other way, so a brain-only
    name is not a seam.
    """
    assert bk.BODY_SPEAKER_PLAYED_S == "played_s"
    assert bk.BODY_SPEAKER_SAMPLES_OUT == "samples_out"
    assert "BODY_SPEAKER_PLAYED_S" in bk.__all__
    assert not hasattr(pk, "BODY_SPEAKER_PLAYED_S")
    assert not hasattr(pk, "BODY_SPEAKER_EVENT"), (
        "the precedent: the event name itself is brain-only")


# =====================================================================
# 5. the console's turn panel
# =====================================================================


@pytest.fixture
def day(tmp_path):
    """A day of replies and the gateway rows beside them, and THE DAY ITSELF
    READ BACK OFF A SEEDED ROW'S OWN STAMP.

    **The day is not computed from a clock and is not a literal.** `Store.append`
    writes `ts` itself (`store.py:280` strips an incoming one), so the rows land
    on whatever today is, and the page derives a row's day from that stamp: a
    literal would be red tomorrow and `date.today()` against UTC rows is red for
    seven hours a day (`tests/contract/test_console_api.py:332`'s fault, and the
    reason `make test-clock` exists). Reading the day off the row the store
    wrote is the only form of this that cannot drift.

    Three replies, so all three of the page's readings are present: one played
    in full, one cut half way, and one with no playback reported at all. The
    third is the discriminating row -- a reader that coerced the absence to a
    zero would render it identically to a reply nothing reached the room from,
    which is the whole fault.

    **THE PLAYBACK ROWS ARE `body.speaker` NOW, AND THEY ARE NOT HAND-WRITTEN**
    (2026-10-03). Each comes from the body's own frame builder, through the
    real dispatcher, the real parser and the real sink into this store -- the
    same chain the deployed box runs -- so the page is read against the row
    the Pi really causes and not against a dict this file invented. The reply
    with no report simply has no such row, which is the live shape: the frame
    never arrived. Its `turn_marks` row IS seeded, because a turn with a marks
    row and no playback row is exactly the case that must render blank.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        for run_id, text, outcome in (
            (RUN_FULL, "played in full", "spoken"),
            (RUN_CUT, "cut off", "cut"),
            (RUN_UNREPORTED, "no report", "spoken"),
        ):
            store.append("turns", {
                "session_id": "s0", "role": "assistant", "run_id": run_id,
                "text": text, "speech_outcome": outcome, "spoken_ms": 1000,
                "chunks": 3}, writer=WRITER)
        # The two replies the body reported, through the real chain. 0.640 s
        # drained and 0.320 s cancelled half way -- results 118 8.5's own two
        # numbers, on a 16 kHz device.
        feed([speaker_report(run_id=RUN_FULL, samples_out=FULL_SAMPLES,
                             end_reason="drained"),
              speaker_report(run_id=RUN_CUT, samples_out=HALF_SAMPLES,
                             end_reason="cancelled",
                             cleared_samples=HALF_SAMPLES, clears=1)],
             store=store, session_id="s0")
        # The per-reply summaries beside them. They carry `pcm_seconds` -- what
        # the gateway SENT -- and no playback figure at all any more.
        for run_id in (RUN_FULL, RUN_CUT, RUN_UNREPORTED):
            store.append("ledger", {"source": why.LEDGER_SOURCE,
                                    "json": marks_row(run_id)}, writer=WRITER)
        seeded = next(iter(store.query("turns", order="id asc", limit=1)))
        yield store, str(seeded["ts"])[:10]


def by_text(page: dict) -> dict[str, dict]:
    return {t["text"]: t for s in page["sessions"]
            if s["session_id"] == "s0" for t in s["turns"] if t.get("text")}


def test_the_consoles_turn_panel_shows_it_beside_speech_outcome(day):
    """THE READING THAT MUST NOT REGRESS TO BLANK. The panel's `outcome`
    column says the audio stopped and says nothing about how much of it the
    room heard, and `spoken_ms` beside it is the gateway's own count. This is
    the Pi's.

    **AND IT COMES OFF `body.speaker` NOW.** Not one `turn_marks` row in this
    day's fixture carries a playback figure -- the field is not on that row at
    all -- so a page that still read it there would show a dash for both
    replies. The figures below are the ones the body reported, joined to the
    turn by `run_id`, and they are the live shape: 12 of 12 `body.speaker`
    rows carry `played_s` and `run_id` where 0 of 12 `turn_marks` rows carried
    `played_ms_pi`.
    """
    store, when = day
    page = mind_views.speech(store, date=when)
    entries = by_text(page)
    assert entries["played in full"]["speech_outcome"] == "spoken"
    assert entries["played in full"][PLAYED_MS_PI] == pytest.approx(640.0)
    assert entries["cut off"]["speech_outcome"] == "cut"
    assert entries["cut off"][PLAYED_MS_PI] == pytest.approx(320.0), (
        "a cut reply is the one that most needs the figure, and the body "
        "reports it on the cancel path as well as the drain path")
    # SEEN TO FAIL AGAINST THE OLD SOURCE, ON THIS VERY FIXTURE: the day's
    # `turn_marks` rows are present, joined by the same `run_id`, and hold no
    # playback key whatsoever. A reader of them answers `None` for every reply.
    gateway = mind_views._gateway_rows(store, when)
    marks = [r["json"] for r in gateway
             if isinstance(r.get("json"), dict)
             and r["json"].get(EVENT) == why.TURN_MARKS_EVENT]
    assert len(marks) == 3, "the summarising rows are on the page's read"
    assert all(PLAYED_MS_PI not in m for m in marks), (
        "and none of them could have supplied the two figures above")
    # THE ABSENCE, ON THE PAGE. The rule reaches the surface Ryan looks at, or
    # it is a property of the store alone.
    assert entries["no report"][PLAYED_MS_PI] is None
    assert entries["no report"]["speech_outcome"] == "spoken", (
        "and the outcome says `spoken` on it, which is exactly why a zero in "
        "the played column would read as a contradiction rather than a gap")
    for entry in entries.values():
        assert PLAYED_MS_PI in entry, (
            "present and null on every entry, so the page has one shape for "
            "every row and never branches on a row's vintage")


def test_the_panels_cell_is_absent_and_not_zero_for_an_unmeasured_reply(day):
    """SEEN TO FAIL AGAINST THE SPELLING A CARELESS READER WOULD USE. A
    `row.get(key) or 0`, or the console's own `num()`, renders "not measured"
    as 0 -- the conflation this field exists to end."""
    store, when = day
    page = mind_views.speech(store, date=when)
    cells = [t[PLAYED_MS_PI] for t in by_text(page).values()]
    assert None in cells, "the unmeasured reply reaches the page as a null"
    assert sorted(c for c in cells if c is not None) == [320.0, 640.0]
    assert [c or 0 for c in cells] != cells, (
        "the pre-fix reading. If these were equal the fixture could not "
        "discriminate and this test would pass under a reader that coerces "
        "the absence to a zero")


def test_a_turn_with_no_run_at_all_carries_the_key_as_null(day):
    """A gate drop persists no `turns` row, so its page entry comes from the
    `turn_null_run` ledger row and there was never any audio. The key is
    present and null, like every other entry."""
    store, when = day
    store.append("ledger", {
        "source": why.LEDGER_SOURCE,
        "json": why.build_null_run_row(
            why.GateOutcome(gate="presence:empty-room",
                            reason="nobody in the room",
                            room=why.RoomSeen(n_present=0, fresh=True)),
            session_id="s0", transcript="hello")}, writer=WRITER)
    page = mind_views.speech(store, date=when)
    entries = [t for s in page["sessions"] if s["session_id"] == "s0"
               for t in s["turns"] if t.get("gate")]
    assert entries, "the null-run row reaches the page"
    for entry in entries:
        assert PLAYED_MS_PI in entry and entry[PLAYED_MS_PI] is None


def test_the_page_reads_the_days_gateway_rows_once(day):
    """TWO CONSUMERS, ONE READ. `_null_run_entries` and `_played_by_run` share
    the day's `source='gateway'` rows, and a page that ran the 8,000-row query
    twice would spend the cap twice to serve the same day -- the cap becoming
    a window."""
    store, when = day
    reads: list[dict] = []
    real = store.query

    def counting(table, **kw):
        if table == "ledger":
            reads.append(kw)
        return real(table, **kw)

    store.query = counting  # type: ignore[method-assign]
    mind_views.speech(store, date=when)
    assert len(reads) == 1, f"the ledger was read {len(reads)} times: {reads}"


def test_played_by_run_selects_by_key_name_and_never_reads_the_text():
    """`run_aborted` carries `heard_text`, Ryan's own speech, and CLAUDE.md
    names this row. The reader takes two numeric keys off the payload by name;
    it never reads the row, and a row whose text is present must not put it
    anywhere near the page's playback column."""
    row = why.build_aborted_row(
        run_id=RUN_CUT, session_id="s0", reason="user", streamed=True,
        played_ms_pi=320.0,
        listening=Listening(heard=None, speaking=Speaking(playing=True,
                                                          audio_ms=10)))
    assert "heard_text" in row, "the hazard is real and on this row"
    found = mind_views._played_by_run(
        [{"json": row, "ts": "2026-10-02T12:00:00Z"}])
    assert found == {RUN_CUT: 320.0}
    assert all(isinstance(v, float) for v in found.values()), (
        "numbers only leave this reader")


def test_played_by_run_keeps_a_null_out_and_a_zero_in():
    """One absence, not two: a row that says `None` leaves no entry, so
    `.get(run_id)` answers `None` whether the row said so or no row exists.
    A measured zero IS kept, because that is the reading the field was built
    to tell apart from an absence.

    Both carriers, because the two are on different axes: `body.speaker` says
    `played_s: 0.0` and `run_aborted` says `played_ms_pi: 0.0`, and a scale
    applied to an absence must stay an absence.
    """
    rows = [
        {"json": why.build_aborted_row(run_id="a", session_id="s", reason="r",
                                       streamed=True, played_ms_pi=None)},
        {"json": why.build_aborted_row(run_id="b", session_id="s", reason="r",
                                       streamed=True, played_ms_pi=0.0)},
        {"json": {EVENT: BODY_SPEAKER_EVENT, "run_id": "d",
                  bk.BODY_SPEAKER_PLAYED_S: None}},
        {"json": {EVENT: BODY_SPEAKER_EVENT, "run_id": "e",
                  bk.BODY_SPEAKER_PLAYED_S: 0.0}},
    ]
    found = mind_views._played_by_run(rows)
    assert "a" not in found and "d" not in found
    assert found["b"] == 0.0
    assert found["e"] == 0.0
    assert found.get("a") is None and found.get("c") is None


@pytest.mark.parametrize("value", [None, "0.64", [0.64], {"s": 1}, True, False,
                                   float("nan"), float("inf"), -0.001])
def test_played_by_run_refuses_an_unreadable_figure_on_either_carrier(value):
    """THE SCALE IS APPLIED BEFORE THE VALIDATOR, so the type check has to be
    in the reader as well as in `played_ms`.

    `True` is the one that matters: a bool is an `int` in Python, so a
    `played_ms_pi: True` divided by 1000 and scaled back would be **1 ms of
    audio** on the page. `False` would be a measured zero nobody measured.
    """
    rows = [
        {"json": {EVENT: BODY_SPEAKER_EVENT, "run_id": "a",
                  bk.BODY_SPEAKER_PLAYED_S: value}},
        {"json": {EVENT: why.ABORTED_EVENT, "run_id": "b",
                  PLAYED_MS_PI: value}},
    ]
    assert mind_views._played_by_run(rows) == {}


def test_played_by_run_keeps_the_larger_of_two_rows_for_one_run():
    """A reply that aborted has both rows. They are written at different
    instants and the earlier one can carry less of the playback -- or `None`,
    which must not overwrite a figure that exists.

    AND THE TWO ARE ON DIFFERENT AXES, which is the arithmetic this asserts:
    `played_ms_pi: 320.0` is milliseconds and `played_s: 0.640` is seconds, so
    a reader that compared them unscaled would keep 320.0 as the larger and
    report half the playback.
    """
    rows = [
        {"json": why.build_aborted_row(run_id="r", session_id="s", reason="x",
                                       streamed=True, played_ms_pi=None)},
        {"json": why.build_aborted_row(run_id="r", session_id="s", reason="x",
                                       streamed=True, played_ms_pi=320.0)},
        {"json": {EVENT: BODY_SPEAKER_EVENT, "run_id": "r",
                  bk.BODY_SPEAKER_PLAYED_S: 0.640}},
    ]
    assert mind_views._played_by_run(rows) == {"r": 640.0}
    assert mind_views._played_by_run(list(reversed(rows))) == {"r": 640.0}, (
        "and the answer does not depend on the order the rows came back in")
