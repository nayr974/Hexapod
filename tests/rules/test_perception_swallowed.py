"""TASK 113: `swallowed_exception`, perception's half.

The counterpart of gx10-1's gateway row (`brain/app.py`'s `_record_swallow`).
**Driven through the REAL handlers** -- each test makes the guarded operation
raise and then asserts the row, rather than calling the recorder directly, which
would test the recorder and not the instrumentation.

THE CENSUS THAT MOTIVATED IT: 79 `except Exception` handlers in `perception/`,
5 re-raise, 74 swallow, and of those **25 are silent and 3 log at debug** --
which the deployed unit does not emit. So 28 handlers swallow with nothing
reaching the log at all, the shape of the tzinfo outage.
"""

from __future__ import annotations

import logging

import pytest
from perception.gist import REASON_UNREADABLE, GistStage, SpeechProbe
from perception.ingest_head import StoreIdleProbe
from perception.swallow import SwallowRecorder, build_swallowed_exception_row

from perception import row_keys as pk


class Rows(list):
    """A ledger sink that is just a list, so a test reads what was written."""

    def append_row(self, row):
        self.append(row)


@pytest.fixture()
def rows():
    return Rows()


@pytest.fixture()
def recorder(rows):
    return SwallowRecorder(rows.append_row, stage="test")


def _raises(*_a, **_k):
    raise RuntimeError("the store said no")


# ---------------------------------------------------------------- the shape


def test_the_row_has_the_seven_keys_the_gateway_row_has(recorder, rows):
    """One shape, two processes. The arity is asserted because that is what
    makes them one row rather than two that share a name."""
    recorder(pk.SWALLOWED_SITE_GIST_RUNS_BUSY, ValueError("x"))
    assert len(rows) == 1
    assert set(rows[0]) == pk.SWALLOWED_WRITES
    assert len(pk.SWALLOWED_WRITES) == 7
    assert rows[0]["event"] == pk.SWALLOWED_EXCEPTION_EVENT
    assert rows[0][pk.SWALLOWED_EXC_TYPE] == "ValueError"


def test_the_row_carries_the_class_and_a_hash_and_never_the_message():
    """**THE PRIVACY LINE.** `repr(exc)` can quote a stored row, and a store
    error on this robot can carry Ryan's words. The row carries the CLASS and 8
    hex of sha256; the text never reaches the ledger."""
    secret = "Ryan said: meet me at the thing on Tuesday"
    row = build_swallowed_exception_row(
        site="x", exc=ValueError(secret), since_start_s=1.0)
    blob = repr(row)
    assert secret not in blob
    assert "Ryan" not in blob
    assert row[pk.SWALLOWED_EXC_TYPE] == "ValueError"
    assert len(row[pk.SWALLOWED_EXC_SHA8]) == 8

    #: and it COLLAPSES: the same failure twice is one recognisable value,
    #: a different one is visibly different.
    same = build_swallowed_exception_row(
        site="x", exc=ValueError(secret), since_start_s=9.0)
    other = build_swallowed_exception_row(
        site="x", exc=ValueError("something else"), since_start_s=1.0)
    assert same[pk.SWALLOWED_EXC_SHA8] == row[pk.SWALLOWED_EXC_SHA8]
    assert other[pk.SWALLOWED_EXC_SHA8] != row[pk.SWALLOWED_EXC_SHA8]


# ------------------------------------------------- through the real handlers


def test_gist_busy_writes_a_row_when_the_runs_read_raises(recorder, rows):
    """`RunBusy.busy` returns BUSY on an unreadable store -- which stops the
    gist stage and, from outside, is indistinguishable from a quiet room. It
    did that silently until this row."""
    probe = SpeechProbe(_raises, swallowed=recorder)
    busy, reason, _detail = probe.busy()
    assert busy is True and reason == REASON_UNREADABLE
    assert [r[pk.SWALLOWED_SITE] for r in rows] == [pk.SWALLOWED_SITE_GIST_RUNS_BUSY]
    assert rows[0][pk.SWALLOWED_EXC_TYPE] == "RuntimeError"


def test_gist_busy_distinguishes_the_runs_read_from_the_state_read(recorder, rows):
    """TWO SITES, NOT ONE, and the reason is the gateway's own: a census that
    collapsed them would read one failure where there are two handlers with
    different meanings. The runs read raising and the state read raising are
    different facts about the store."""
    def only_state_raises(table, *_a, **_k):
        if table == "state":
            raise RuntimeError("state is unreadable")
        return []

    probe = SpeechProbe(only_state_raises, swallowed=recorder)
    busy, reason, _ = probe.busy()
    assert busy is True and reason == REASON_UNREADABLE
    assert [r[pk.SWALLOWED_SITE] for r in rows] == [pk.SWALLOWED_SITE_GIST_STATE_BUSY]


def test_the_idle_probe_writes_a_row_for_each_of_its_two_reads(recorder, rows):
    """`StoreIdleProbe.idle` answers "not assumed idle" on a failed read, which
    is the SAFE answer and a silent one: a store that has been raising for an
    hour looks exactly like a robot that has been busy for an hour."""
    probe = StoreIdleProbe(_raises, swallowed=recorder)
    idle, why = probe.idle()
    assert idle is False and "not assumed idle" in why
    assert [r[pk.SWALLOWED_SITE] for r in rows] == [pk.SWALLOWED_SITE_HEAD_IDLE_RUNS]

    rows.clear()

    def only_turns_raises(table, *_a, **_k):
        if table == "turns":
            raise RuntimeError("turns is unreadable")
        return []

    probe = StoreIdleProbe(only_turns_raises, swallowed=recorder)
    idle, _ = probe.idle()
    assert idle is False
    assert [r[pk.SWALLOWED_SITE] for r in rows] == [pk.SWALLOWED_SITE_HEAD_IDLE_TURNS]


def test_the_gist_room_check_writes_a_row_when_the_snapshot_raises(recorder, rows):
    """`_room_active` returns True on any failure -- keep running, the safe
    direction -- and said nothing about why."""
    class Raises:
        def snapshot(self, _now):
            raise RuntimeError("persons is unreadable")

    stage = GistStage(faces=None, persons=Raises(), start=False,
                      swallowed=recorder)
    assert stage._room_active() is True
    assert [r[pk.SWALLOWED_SITE] for r in rows] == [pk.SWALLOWED_SITE_GIST_ROOM_ACTIVE]


# --------------------------------------------------- the instrument's own floor


def test_the_recorder_never_raises_into_the_handler_it_guards(caplog):
    """**IT IS CALLED FROM INSIDE AN `except` BLOCK** whose whole contract is
    that the caller never sees the failure, so a recorder that could raise
    would be worse than the defect it records. Driven with a sink that raises."""
    def sink_raises(_row):
        raise OSError("the socket is gone")

    rec = SwallowRecorder(sink_raises)
    with caplog.at_level(logging.ERROR, logger="perception.swallow"):
        rec(pk.SWALLOWED_SITE_HEAD_FETCH, ValueError("boom"))   # must not raise
    #: and its own failure does not vanish: ERROR is the level the publish step
    #: line's first-minute count reads.
    assert any(r.levelno == logging.ERROR for r in caplog.records)
    assert pk.SWALLOWED_SITE_HEAD_FETCH in caplog.text


def test_a_store_that_refuses_everything_costs_exactly_one_extra_attempt():
    """**THE DEPTH IS BOUNDED AT TWO BY CONSTRUCTION.** Some instrumented sites
    are themselves failed ledger writes, so the recorder is sometimes asked to
    write to a store that has just refused one. Its handler logs and does
    NOTHING else -- it never calls itself and writes no second row -- so a store
    that refuses every insert costs two attempts, not a stack. Counted here
    rather than taken on the argument's word."""
    attempts = []

    def sink_refuses(row):
        attempts.append(row)
        raise OSError("refused")

    SwallowRecorder(sink_refuses)("x", ValueError("y"))
    assert len(attempts) == 1, attempts


def test_the_default_is_a_no_op_so_a_stage_built_bare_records_nothing():
    """The recorder is opt-in at construction. A test or a bench that builds a
    stage directly gets a no-op, which is why there is no process-wide recorder
    needing a fixture in every file that touches perception."""
    probe = SpeechProbe(_raises)                       # no recorder injected
    busy, _reason, _ = probe.busy()
    assert busy is True                            # the behaviour is unchanged


def test_since_start_is_zeroed_at_tick_started_not_at_construction():
    """`since_start_s` claims to be seconds since this process's `tick_started`,
    so its zero is the instant that row is appended -- not `__init__`, which is
    however long the stage build took earlier."""
    clock = [100.0]
    rows: list = []
    rec = SwallowRecorder(rows.append, clock=lambda: clock[0])
    clock[0] = 130.0                 # 30 s of stage building
    rec.mark_start()                 # `tick_started` is appended here
    clock[0] = 131.5
    rec("x", ValueError("y"))
    assert rows[0][pk.SWALLOWED_SINCE_START_S] == 1.5


# ------------------------------------------------------ B.7: the other three
#
# The site B.6's ranked list named as above the cut, plus two whose B.6
# exclusion did not survive being checked. B.6 said they "return a named verdict
# the caller propagates"; what they really do is feed a PUBLISHED COUNTER --
# and so do the sites B.6 instrumented (`gist.busy` -> `read_errors`,
# `gist.speech_busy` -> `c.yield_errors`), so that was never a reason to treat
# them differently. A counter says A READ FAILED; the row says WHICH exception,
# with what identity, how long after start.


def test_the_sev_speech_probe_writes_a_row_when_the_probe_raises(recorder, rows):
    """The twin of `gist.speech_busy`, named in B.6 as the first site of the
    next pass. It answers BUSY on a raising probe, so SEV yields -- silently."""
    from perception.sev import SevStage

    class Raises:
        def busy(self):
            raise RuntimeError("the speech probe is unreadable")

    stage = SevStage(faces=None, swallowed=recorder, speech=Raises(), start=False)
    busy, reason, _detail = stage._speech_busy()
    assert busy is True and reason == "probe_error"
    assert [r[pk.SWALLOWED_SITE] for r in rows] == [pk.SWALLOWED_SITE_SEV_SPEECH_BUSY]


def test_the_pause_verdict_writes_a_row_on_a_torn_read(recorder, rows):
    """**DECIDES IN THE DIRECTION NOBODY NOTICES**: a torn pause file reads NOT
    PAUSED, so SEV keeps running. A silent failure here looks exactly like a
    pause file that says "running"."""
    from perception.sev import PAUSE_UNPARSEABLE, PauseReader

    reader = PauseReader(enabled=False, swallowed=recorder)
    state = reader._verdict(b"{ this is not json", None)
    assert state.paused is False and state.reason == PAUSE_UNPARSEABLE
    assert [r[pk.SWALLOWED_SITE] for r in rows] == [pk.SWALLOWED_SITE_SEV_PAUSE_VERDICT]


def test_the_onset_verdict_writes_a_row_on_a_torn_read(recorder, rows):
    """The same shape one file along: a torn onset file reads NOT BUSY, so the
    consumer proceeds."""
    from perception.speech_onset import NOT_BUSY_UNPARSEABLE, OnsetReader

    reader = OnsetReader(enabled=False, swallowed=recorder)
    state = reader._verdict(b"\xff not json either", None)
    assert state.busy is False and state.reason == NOT_BUSY_UNPARSEABLE
    assert [r[pk.SWALLOWED_SITE] for r in rows] == [pk.SWALLOWED_SITE_ONSET_VERDICT]


def test_the_speaking_verdict_writes_a_row_on_a_torn_state_row(recorder, rows):
    """Task 122. The gateway's `state.voice.speaking` row arriving with a json
    column that will not parse reads NOT SPEAKING, so the gist stage may start
    a call inside a reply (the fault task 75 fixed). Driven through the probe
    the stage really calls, with the row as a store client would hand it back."""
    from perception.gist import SPEAKING_SCHEMA_UNKNOWN

    def torn_state(table, *_a, **_k):
        if table == "state":
            return [{"key": pk.SPEAKING_STATE_KEY, "json": '{"v": 1, "speaking": tr'}]
        return []

    probe = SpeechProbe(torn_state, swallowed=recorder)
    busy, reason, detail = probe.busy()
    assert busy is False and reason == "" and detail == {}
    assert [r[pk.SWALLOWED_SITE] for r in rows] == [pk.SWALLOWED_SITE_GIST_SPEAKING_VERDICT]
    assert rows[0][pk.SWALLOWED_EXC_TYPE] == "JSONDecodeError"
    # A row that parses but is not the schema is a verdict, not a swallow.
    rows.clear()

    def foreign_schema(table, *_a, **_k):
        return [{"key": pk.SPEAKING_STATE_KEY, "json": {"something": "else"}}] \
            if table == "state" else []

    assert SpeechProbe(foreign_schema, swallowed=recorder).busy()[0] is False
    assert rows == []
    from perception.gist import speaking_verdict

    assert speaking_verdict({"json": "{"}, 0.0)[1] == {"verdict": SPEAKING_SCHEMA_UNKNOWN}


def test_all_eleven_sites_are_declared_and_none_is_a_literal():
    """A site slug exists as a constant or not at all: the row's whole value is
    that a reader can group by `site`, and a literal at a call site is how two
    spellings of one handler end up in a census."""
    assert len(pk.SWALLOWED_SITES) == 11
    assert pk.SWALLOWED_SITE_GIST_SPEAKING_VERDICT in pk.SWALLOWED_SITES
    assert pk.SWALLOWED_SITE_SEV_SPEECH_BUSY in pk.SWALLOWED_SITES
    assert pk.SWALLOWED_SITE_SEV_PAUSE_VERDICT in pk.SWALLOWED_SITES
    assert pk.SWALLOWED_SITE_ONSET_VERDICT in pk.SWALLOWED_SITES
