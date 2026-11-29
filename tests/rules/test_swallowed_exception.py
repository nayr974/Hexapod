"""The countable trace a swallowed exception now leaves.

THE CASE. On 2026-09-25 a one-line type error in `context/assembly.py` made
`refresh_history` raise, and the robot answered nothing for six runs. The
exception was NOT silent: `brain.log` carried it as a WARNING from 46 ms after
the boot that landed it, 48 lines of it, caught by two `except Exception`
handlers -- `Brain._seal_before_warm` (the prefix warm's pre-seal) and
`Brain.reseal_history`, whose docstring says "Never raises". Nobody read them
for two days.

THE HANDLERS ARE CORRECT AND DO NOT CHANGE. They exist so a background failure
never costs Ryan a turn, and a change that made them raise would be far worse
than the defect. What was missing is a row: `select count(*) from ledger where
json_extract(json,'$.event')='swallowed_exception'` instead of a grep over a
transcript-bearing log.

WHAT EACH TEST HERE HOLDS, AND WHY IT IS DRIVEN THROUGH THE REAL HANDLER.
A test that called `_record_swallow` directly would prove the helper works and
nothing at all about the handler -- which is the thing that swallows. So every
test below makes the GUARDED OPERATION raise (`seal_history`,
`refresh_history` -- the 2026-09-25 line itself) and asserts on what came out
the other side:

  1. the row appears, at the right site, with the right class and a STABLE
     `exc_sha8`, for each of the two handlers;
  2. the handler still SWALLOWS -- the caller sees a result dict, never the
     exception;
  3. the row carries no message: the class and a hash, never `str(exc)`;
  4. a FAILING ledger write does not raise out of the handler either, and logs
     at ERROR with the site name -- so the first-minute WARNING/ERROR count
     still sees an instrument that could not write.
"""

from __future__ import annotations

import json
import logging
import time

import brain.row_keys as bk
import pytest
from brain.app import Brain, Config, build_swallowed_exception_row, swallow_sha8
from brain.store import Store

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_history import PROMPTS, SESSION, assembler, say, stub_tokens

#: The exception the two handlers actually swallowed, verbatim, and the first
#: 8 hex of sha256 over its `repr`. Hard-coded rather than recomputed from the
#: helper: the whole point of the field is that 48 swallows of ONE failure
#: collapse to one recognisable value, and a test that recomputes it would
#: pass against any recipe at all.
THE_2026_09_25_EXCEPTION = TypeError(
    "tzinfo argument must be None or of a tzinfo subclass, not type 'str'")
THE_SHA8 = "51a0c58c"


@pytest.fixture()
def store(tmp_path):
    st = Store.open(tmp_path / "hexapod.db")
    yield st
    st.close()


class RaisingStore:
    """A store that refuses the insert. Drives (4)."""

    def __init__(self) -> None:
        self.attempts: list[tuple[str, dict]] = []

    def append(self, table, row, *, writer=None):
        self.attempts.append((table, row))
        raise OSError("disk I/O error")


class _WarmGateway:
    """`tests/test_prefix_warm.py`'s stub, cut to what a re-warm needs.

    `fail` raises from the stream, which is how the warm's OUTER handler is
    reached without touching the assembler -- the one path where
    `context.warm_outer` fires alone.
    """

    def __init__(self, fail: BaseException | None = None) -> None:
        self.requests: list = []
        self.fail = fail

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        from brain.gateway import UsageDelta

        if self.fail is not None:
            raise self.fail
        yield UsageDelta(prompt_tokens=17_400, cached_tokens=17_248, completion_tokens=3)


class SelectivelyRaisingStore:
    """The real store, except that one ledger event cannot be written.

    Drives `history.reseed_row`: the reseal SUCCEEDS and its own row is the
    thing that fails, which is the state the step-line clause cannot tell from
    "the reseal never happened".
    """

    def __init__(self, real, refuse_event: str) -> None:
        self._real = real
        self._refuse = refuse_event
        self.refused = 0

    def append(self, table, row, *, writer=None):
        if table == "ledger" and (row.get("json") or {}).get("event") == self._refuse:
            self.refused += 1
            raise OSError("disk I/O error")
        return self._real.append(table, row, writer=writer)

    def __getattr__(self, name):
        return getattr(self._real, name)


def a_brain(store, monkeypatch) -> Brain:
    """A real brain with a real assembler over a real store, one exchange in
    its history, so both handlers have something to seal."""
    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A,
                         session_id=SESSION, history_reseal_min_s=0.0,
                         history_layout="spend_down"))
    brain.store = store
    brain.gateway = _WarmGateway()
    brain.assembler = assembler(store)
    brain.aligned = brain.assembler.align(stub_tokens)
    monkeypatch.setattr(Brain, "prefix_token_counter", lambda self, specs=None: stub_tokens)
    say(store, SESSION, "r1", "what did I just ask you", "you asked about the light")
    brain.assembler.build("x", session_id=SESSION)
    return brain


def raise_with(exc: BaseException):
    def _boom(*args, **kwargs):
        raise exc
    return _boom


def swallow_rows(store) -> list[dict]:
    """Oldest first. `Store.query` answers newest first, and this file asserts
    on the ORDER the swallows happened in."""
    rows = [r for r in store.query("ledger", where={"source": bk.SWALLOWED_SOURCE})
            if (r["json"] or {}).get("event") == bk.SWALLOWED_EXCEPTION_EVENT]
    return [r["json"] for r in sorted(rows, key=lambda r: r["id"])]


# =====================================================================
# 1. the row, from a real swallow at each of the two real handlers
# =====================================================================


@pytest.mark.asyncio
async def test_the_reseal_handler_leaves_a_row_naming_the_site_and_the_class(
        store, monkeypatch):
    brain = a_brain(store, monkeypatch)
    monkeypatch.setattr(brain.assembler, "seal_history",
                        raise_with(THE_2026_09_25_EXCEPTION))

    result = await brain.reseal_history(SESSION, throttle=False)

    rows = swallow_rows(store)
    assert len(rows) == 1, "one swallow, one row"
    row = rows[0]
    assert row[bk.SWALLOWED_SITE] == bk.SWALLOWED_SITE_HISTORY_RESEAL
    assert row[bk.SWALLOWED_EXC_TYPE] == "TypeError"
    assert row[bk.SWALLOWED_EXC_SHA8] == THE_SHA8
    assert row[bk.SWALLOWED_SESSION_ID] == SESSION
    assert 0.0 <= row[bk.SWALLOWED_SINCE_START_S] < 60.0
    # and the handler's own contract is untouched
    assert result["ok"] is False and result["error"].startswith("TypeError:")


@pytest.mark.asyncio
async def test_the_prefix_warm_handler_leaves_a_row_at_its_own_site(store, monkeypatch):
    """`_seal_before_warm`, reached the way the brain reaches it -- through
    `warm_prefix(seal_first=True)` -- with the seal itself raising, so the
    warm that follows is untouched and this handler is the only one that
    fires."""
    brain = a_brain(store, monkeypatch)
    monkeypatch.setattr(brain.assembler, "seal_history",
                        raise_with(THE_2026_09_25_EXCEPTION))

    result = await brain.warm_prefix(SESSION, seal_first=True)

    rows = swallow_rows(store)
    assert len(rows) == 1
    assert rows[0][bk.SWALLOWED_SITE] == bk.SWALLOWED_SITE_PREFIX_WARM
    assert rows[0][bk.SWALLOWED_EXC_TYPE] == "TypeError"
    assert rows[0][bk.SWALLOWED_EXC_SHA8] == THE_SHA8
    assert rows[0][bk.SWALLOWED_SESSION_ID] == SESSION
    # the warm ran on the region as it stands, which is what the handler is for
    assert result["sealed"]["error"].startswith("TypeError:")
    assert brain.gateway.requests, "the warm still sent its request"


@pytest.mark.asyncio
async def test_the_2026_09_25_line_itself_leaves_the_pre_warm_row(store, monkeypatch):
    """`refresh_history` raising -- THE line -- and the row that would have
    been there to count on 2026-09-25.

    AND IT IS WHY THERE ARE THREE SITES ON THIS PATH AND NOT TWO.
    `refresh_history` is on the warm's own build path too, so `warm_prefix`'s
    OUTER `except Exception` ("a tier that is down must not block readiness")
    swallows a second copy of the same exception -- and then its `finally`
    sets `ready = True`, so the brain reported itself ready and served in that
    state. Both sites now write, both carry the SAME `exc_sha8`, and the two
    slugs are distinguishable in a census: that is the whole point.
    """
    brain = a_brain(store, monkeypatch)
    monkeypatch.setattr(brain.assembler, "refresh_history",
                        raise_with(THE_2026_09_25_EXCEPTION))

    result = await brain.warm_prefix(SESSION, seal_first=True)

    rows = swallow_rows(store)
    assert [r[bk.SWALLOWED_SITE] for r in rows] == [
        bk.SWALLOWED_SITE_PREFIX_WARM, bk.SWALLOWED_SITE_WARM_OUTER,
    ], "the pre-seal swallowed it, then the warm's outer handler swallowed it again"
    assert {r[bk.SWALLOWED_EXC_SHA8] for r in rows} == {THE_SHA8}, "one exception, two sites"
    # the handlers are UNCHANGED: both still swallow, and readiness is still set
    assert result["ok"] is False and result["error"].startswith("TypeError:")
    assert brain.ready is True, "and readiness is still set, as before"


def test_THE_DECLARED_SITES_ARE_THE_ONES_IN_THE_TREE():
    """Every swallow site, asserted EQUAL and listed by name.

    The four of 2026-09-28, the seven task 123's census chose, and the two
    211 step 2c added for the attaches in `_lifespan`.

    **THE COUNT LEFT THIS TEST'S NAME ON PURPOSE** (2026-10-17). It was
    `test_the_eleven_sites_are_the_eleven_that_are_declared`, and adding two
    legitimate sites turned a correct change into a red whose message was an
    arithmetic disagreement with a function name. This repo already records
    the shape -- "a count on a surface under development rots on its next
    commit and teaches a reader to check a number instead of listing the
    keys" -- and a count in the NAME is the worst place for it, because
    renaming is the one repair a reader is least likely to reach for.

    The EQUALITY stays, and is the point: a site arriving must be visible
    here, and a site vanishing just as much.
    """
    assert bk.SWALLOWED_SITES == {
        "context.prefix_warm", "context.warm_outer",
        "history.reseal", "history.reseed_row",
        "voice_admission.onset", "voice_admission.engine", "gateway.ambient_hold",
        "history.boundary", "turn.gate.presence", "turn.gate.rest", "turn.gate.floor",
        #: TASK 228: the addressing gate's fail-open, and the only one of the
        #: four whose gate ships in ENFORCE -- so an exception there is a
        #: robot that admits a turn it was asked to judge, which reads exactly
        #: like a robot that judged it and said yes.
        "turn.gate.addressing",
        #: TASK 253: the dismissal QUESTION's site, and it is separate from
        #: the gate's on purpose. The gate failing open admits a turn; this
        #: failing loses a withdrawal that may have been owed, and the turn
        #: is answered either way. One slug for both would make "the state
        #: machine raised" and "the decision service could not be asked" the
        #: same number, and only the second is a reason to look at the engine.
        "turn.gate.dismissal",
        #: 255 step 1: the `addressed` SHADOW ASK's site, a third separation
        #: of the same family and this one is about SIZE. The dismissal's ask
        #: fires on a candidate phrase; this one fires on every voice turn,
        #: so sharing a slug would hide an ask raising at the turn rate
        #: behind a count that looks like a phrase-rate trickle. It consumes
        #: nothing, so what a raise here costs is neither a turn nor a
        #: withdrawal but a SAMPLE -- and 255 step 3's floors are read off
        #: the samples.
        "turn.gate.addressed",
        #: BRIEF 501: "mute yourself" -- its read at the gate and its set at
        #: the acknowledgement's end. A raise costs a mute he asked for.
        "turn.gate.mute",
        #: 211 step 2c: the mind's and the nightly's attach in `_lifespan`,
        #: which were `contextlib.suppress` and left no row at all.
        "mind.attach", "nightly.attach",
        #: 218 step 1: the scrobbler's now-playing source in `_build_mind`,
        #: the third `contextlib.suppress` of that family -- a raise there
        #: left the scrobbler recording `skipped, no transport`, which is
        #: byte-identical to a box with no Roon core.
        "mind.scrobbler_source",
        #: 218 step 1b: `briefing.apply_family` on the lifespan. The family is
        #: keyed on the summary row, so no probe transition applies it and
        #: before 1b nothing applied it at a boot at all.
        "briefing.family_boot",
    }


@pytest.mark.asyncio
async def test_forty_eight_identical_swallows_collapse_to_one_value(store, monkeypatch):
    """THE FIELD'S WHOLE PURPOSE. The 2026-09-25 exception fired on every turn
    for two days; a reader must be able to say "this is the same failure, n
    times" without the row ever carrying the text that says so."""
    brain = a_brain(store, monkeypatch)
    monkeypatch.setattr(brain.assembler, "seal_history",
                        raise_with(THE_2026_09_25_EXCEPTION))
    for _ in range(3):
        brain.assembler.histories[SESSION].invalidate_seal()
        await brain.reseal_history(SESSION, throttle=False)

    other = ValueError("the region moved under the seal")
    monkeypatch.setattr(brain.assembler, "seal_history", raise_with(other))
    brain.assembler.histories[SESSION].invalidate_seal()
    await brain.reseal_history(SESSION, throttle=False)

    rows = swallow_rows(store)
    assert len(rows) == 4
    assert [r[bk.SWALLOWED_EXC_TYPE] for r in rows] == ["TypeError"] * 3 + ["ValueError"]
    assert [r[bk.SWALLOWED_EXC_SHA8] for r in rows[:3]] == [THE_SHA8] * 3
    assert rows[3][bk.SWALLOWED_EXC_SHA8] == swallow_sha8(other) != THE_SHA8


@pytest.mark.asyncio
async def test_the_warm_s_outer_handler_leaves_a_row_and_still_reports_ready(
        store, monkeypatch):
    """THE THIRD SITE, ON ITS OWN. The engine fails mid-stream, nothing else
    does, and `warm_prefix`'s outer handler is the only one that fires.

    THE FACT THE ROW EXISTS TO CARRY: this handler's `finally` sets
    `self.ready = True` regardless, so a swallow here means the brain reported
    itself READY and served turns in whatever state the failure left. A reader
    of this row knows that; a reader of the WARNING line had to know the code.
    """
    brain = a_brain(store, monkeypatch)
    boom = RuntimeError("the stream died")
    brain.gateway = _WarmGateway(fail=boom)

    result = await brain.warm_prefix(SESSION)

    rows = swallow_rows(store)
    assert [r[bk.SWALLOWED_SITE] for r in rows] == [bk.SWALLOWED_SITE_WARM_OUTER]
    assert rows[0][bk.SWALLOWED_EXC_TYPE] == "RuntimeError"
    assert rows[0][bk.SWALLOWED_EXC_SHA8] == swallow_sha8(boom)
    assert rows[0][bk.SWALLOWED_SESSION_ID] == SESSION
    # unchanged behaviour, both halves of it
    assert result["ok"] is False and result["error"].startswith("RuntimeError:")
    assert brain.ready is True, "the finally still sets readiness"
    assert brain.warm is result, "and /health still gets the record"


# =====================================================================
# 1b. the reseed row's own write -- the site that is a failed ledger write
# =====================================================================


@pytest.mark.asyncio
async def test_a_reseed_whose_row_cannot_be_written_says_so(store, monkeypatch):
    """THE STEP-LINE CLAUSE THIS SEPARATES. The clause is "a `history_reseed`
    row present within 5 s of `brain_started`". Here the reseal SUCCEEDS and
    its row fails to write -- so the clause reads ABSENT, exactly as it does
    when the reseal never ran at all. Those two want opposite repairs, and
    before this row nothing in the store told them apart: the handler logs at
    DEBUG, which the deployed brain does not emit.
    """
    brain = a_brain(store, monkeypatch)
    brain.store = SelectivelyRaisingStore(store, refuse_event="history_reseed")

    result = await brain.reseal_history(SESSION, throttle=False)

    assert result["ok"] is True, "the reseal itself succeeded -- that is the point"
    assert brain.store.refused == 1, "and its row was refused"
    reseed_rows = [r for r in store.query("ledger", where={"source": "gateway"})
                   if (r["json"] or {}).get("event") == "history_reseed"]
    assert reseed_rows == [], "the clause reads ABSENT"

    rows = swallow_rows(store)
    assert [r[bk.SWALLOWED_SITE] for r in rows] == [bk.SWALLOWED_SITE_HISTORY_ROW]
    assert rows[0][bk.SWALLOWED_EXC_TYPE] == "OSError"
    # this site knows no session: `_record_history_row` takes only the reseed
    assert rows[0][bk.SWALLOWED_SESSION_ID] is None


@pytest.mark.asyncio
async def test_a_store_that_refuses_everything_cannot_recurse(store, monkeypatch, caplog):
    """THE RECURSION HAZARD, BOUNDED BY CONSTRUCTION AND SHOWN TO BE.

    `history.reseed_row`'s failure IS a failed ledger write, so the row that
    reports it is written to the same store that just refused one. The bound
    is that `_record_swallow`'s own handler calls `log.error` and NOTHING
    else -- it never calls itself and never calls another row recorder -- so
    the depth is exactly two whatever the store does. A store that refuses
    every insert is the worst case, and it is two attempts and one ERROR, not
    a stack.
    """
    brain = a_brain(store, monkeypatch)
    brain.store = RaisingStore()

    with caplog.at_level(logging.ERROR, logger="brain.app"):
        result = await brain.reseal_history(SESSION, throttle=False)
    errors = [r for r in caplog.records
              if r.levelno >= logging.ERROR and r.name == "brain.app"]

    assert result["ok"] is True, "the reseal still succeeded and still returned"
    tables = [t for t, _ in brain.store.attempts]
    assert tables == ["ledger", "ledger"], (
        "exactly two writes attempted: the reseed row, then the swallow row "
        "that reports it failing -- and then nothing")
    events = [(r.get("json") or {}).get("event") for _, r in brain.store.attempts]
    assert events == ["history_reseed", bk.SWALLOWED_EXCEPTION_EVENT]
    assert len(errors) == 1, "one ERROR, not a recursion"
    assert bk.SWALLOWED_SITE_HISTORY_ROW in errors[0].getMessage()


# =====================================================================
# 2. the handler still swallows
# =====================================================================


@pytest.mark.asyncio
async def test_the_reseal_still_never_raises(store, monkeypatch):
    """"Never raises" is the docstring and the contract. A change that made
    these handlers raise would be far worse than the defect they hid: the
    whole point is that the turn is protected."""
    brain = a_brain(store, monkeypatch)
    monkeypatch.setattr(brain.assembler, "seal_history",
                        raise_with(THE_2026_09_25_EXCEPTION))

    result = await brain.reseal_history(SESSION, throttle=False)  # no `pytest.raises`

    assert result["ran"] is True and result["ok"] is False
    assert brain.history_reseed is result, "the /health record still lands"


@pytest.mark.asyncio
async def test_the_prefix_warm_still_never_raises_and_still_warms(store, monkeypatch):
    brain = a_brain(store, monkeypatch)
    monkeypatch.setattr(brain.assembler, "seal_history",
                        raise_with(THE_2026_09_25_EXCEPTION))

    result = await brain.warm_prefix(SESSION, seal_first=True)

    assert result["ran"] is True
    assert result["ok"] is True, "a failed pre-seal never fails the warm"
    assert brain.ready is True


# =====================================================================
# 3. the class and a hash, never the message
# =====================================================================


@pytest.mark.asyncio
async def test_the_row_carries_no_word_of_the_exception_message(store, monkeypatch):
    """`str(exc)` is a field we do not control, and `reseal_history` sits on
    the history path, whose whole content is Ryan's conversation: a `KeyError`
    or `ValueError` from a text-handling line can carry a fragment of it."""
    brain = a_brain(store, monkeypatch)
    secret = "the thing he said about the kitchen light"
    monkeypatch.setattr(brain.assembler, "seal_history",
                        raise_with(KeyError(secret)))

    await brain.reseal_history(SESSION, throttle=False)

    row = swallow_rows(store)[0]
    assert row[bk.SWALLOWED_EXC_TYPE] == "KeyError"
    assert set(row) == set(bk.SWALLOWED_WRITES), "no key beyond the declared seven"
    for value in row.values():
        assert "kitchen" not in str(value)
        assert secret not in str(value)


def test_since_start_s_is_measured_from_this_process_s_brain_started():
    """So "the new child's first minute" is a WHERE clause on one row and not
    arithmetic across two tables."""
    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A))
    brain._started_mono = time.monotonic() - 42.0
    brain.store = RaisingStore()          # the row's content is what is under test
    brain._record_swallow(bk.SWALLOWED_SITE_HISTORY_RESEAL, RuntimeError("x"))

    row = brain.store.attempts[0][1]["json"]
    assert 42.0 <= row[bk.SWALLOWED_SINCE_START_S] < 43.0


def test_the_builder_writes_exactly_the_declared_keys():
    row = build_swallowed_exception_row(
        site=bk.SWALLOWED_SITE_PREFIX_WARM, exc=THE_2026_09_25_EXCEPTION,
        since_start_s=0.0461234, session_id=None)
    assert set(row) == set(bk.SWALLOWED_WRITES)
    assert row[bk.SWALLOWED_SINCE_START_S] == 0.046
    assert row[bk.SWALLOWED_SESSION_ID] is None
    assert row[bk.SWALLOWED_EXC_SHA8] == THE_SHA8 == swallow_sha8(THE_2026_09_25_EXCEPTION)


# =====================================================================
# 4. the row's own write, failing, is not swallowed into nothing
# =====================================================================


@pytest.mark.asyncio
async def test_a_failing_ledger_write_does_not_raise_out_of_the_handler(
        store, monkeypatch, caplog):
    """DESIGN CONSTRAINT 1. An instrument that can take a turn down is worse
    than the defect it records -- and an instrument that fails silently is the
    defect again, one level up. So: no exception out of the handler, and an
    ERROR line naming the site, which is the level the first-minute
    WARNING/ERROR count reads."""
    brain = a_brain(store, monkeypatch)
    monkeypatch.setattr(brain.assembler, "seal_history",
                        raise_with(THE_2026_09_25_EXCEPTION))
    brain.store = RaisingStore()

    with caplog.at_level(logging.ERROR, logger="brain.app"):
        result = await brain.reseal_history(SESSION, throttle=False)

    assert result["ok"] is False, "the handler still returned its result dict"
    assert brain.store.attempts, "the write was attempted"
    errors = [r for r in caplog.records
              if r.levelno >= logging.ERROR and r.name == "brain.app"]
    assert len(errors) == 1, "the failure to record is itself countable"
    message = errors[0].getMessage()
    assert bk.SWALLOWED_SITE_HISTORY_RESEAL in message
    assert bk.SWALLOWED_EXCEPTION_EVENT in message


@pytest.mark.asyncio
async def test_a_brain_with_no_store_logs_at_error_rather_than_going_quiet(
        store, monkeypatch, caplog):
    """The same rule for the case where there is no ledger at all: the log
    line is the only trace there can be, so it is an ERROR and not a DEBUG the
    deployed brain does not even emit."""
    brain = a_brain(store, monkeypatch)
    monkeypatch.setattr(brain.assembler, "seal_history",
                        raise_with(THE_2026_09_25_EXCEPTION))
    brain.store = None

    with caplog.at_level(logging.ERROR, logger="brain.app"):
        await brain.reseal_history(SESSION, throttle=False)

    errors = [r for r in caplog.records
              if r.levelno >= logging.ERROR and r.name == "brain.app"]
    assert len(errors) == 1
    assert bk.SWALLOWED_SITE_HISTORY_RESEAL in errors[0].getMessage()


# =====================================================================
# 5. TASK 218 STEP 1: the scrobbler's source, the third silent `suppress`
# =====================================================================

#: An `integrations.env` the process cannot read. The path is in the message
#: and NOT in the row -- `_record_swallow` stores the class name and a sha8 of
#: `repr(exc)`, never `str(exc)` -- which is the privacy half of this field and
#: is asserted below rather than taken on trust.
THE_UNREADABLE_ENV = PermissionError(
    "[Errno 13] Permission denied: '/home/ryan/.config/hexapod/integrations.env'")


def a_mind_brain(store) -> Brain:
    """A brain whose mind loop is ENABLED, which is what `_build_mind` needs.

    `a_brain` above leaves `config.mind` None (the `BRAIN_MIND_LOOP=0` brain),
    and `_build_mind` returns before the scrobbler's wiring in that case -- a
    fixture that could never reach the handler under test.
    """
    brain = Brain(Config.from_env({
        "BRAIN_MIND_LOOP": "1",
        "BRAIN_PROMPTS_ROOT": str(PROMPTS),
        "BRAIN_TIER_A_URL": OFFLINE_TIER_A,
        "BRAIN_PREFIX_WARM": "0",
    }))
    brain.store = store
    return brain


def test_the_scrobblers_source_is_wired_and_writes_nothing_when_it_works(store):
    """**THE CONTROL, AND IT RUNS FIRST.** An arm that only ever drives the
    failure cannot tell "the handler recorded it" from "this code path writes
    a row no matter what", so the happy path is pinned here: the attribute is
    SET and the ledger has no swallow row at all.

    What makes this fail: a `_record_swallow` call that escaped its `except`,
    or a wiring that raises on a perfectly readable env.
    """
    brain = a_mind_brain(store)

    loop = brain._build_mind()

    assert loop is not None
    assert getattr(loop, "roon_now_playing", "<absent>") != "<absent>", (
        "the writer task 215 step 4 created is gone; `briefing_music.py:129` "
        "has a reader with no writer again")
    assert swallow_rows(store) == [], "a working wiring records nothing"


def test_THE_SCROBBLERS_SOURCE_LEAVES_A_ROW_AND_STILL_FALLS_BACK_TO_THE_STUB(
        store, monkeypatch, caplog):
    """**TASK 218 STEP 1: THE THIRD `contextlib.suppress` OF THE 211 FAMILY.**

    `_build_mind` wired the scrobbler's now-playing source inside `with
    contextlib.suppress(Exception)`. A raise there left `roon_now_playing`
    ABSENT, so `briefing_music.py:129`'s `getattr(mind, "roon_now_playing",
    None)` fell back to `roon.stub_now_playing`, which returns `None`, and its
    caller recorded `skipped, no transport` -- **byte-identical to the record a
    box with no Roon core at all produces.** No amount of reading `skipped, no
    transport` could tell those two apart, and nothing else was written.

    THE FALLBACK IS CORRECT AND THIS ARM PINS THAT IT DID NOT CHANGE: the mind
    is still built, the attribute is still absent, the consumer's `getattr`
    default still answers `None`. Only the silence goes.

    What makes this FAIL, stated as the arm was written:
      * the row's absence (the `suppress` back, or the `_record_swallow` call
        dropped) -- `len(rows) == 1` goes to 0, which is exactly what the
        reverse-apply on the pre-fix tree prints;
      * a row at the wrong site, or a site the declared set does not carry
        (`test_THE_DECLARED_SITES_ARE_THE_ONES_IN_THE_TREE` is the other half);
      * a handler that RE-RAISES, which the outer `except Exception` of
        `_build_mind` would turn into `loop is None` -- a mind lost to a
        scrobbler, far worse than the defect;
      * the fallback changed: `hasattr` true, or the consumer's `getattr`
        default no longer reached.
    """
    import brain.integrations.secrets as secrets
    monkeypatch.setattr(secrets, "load_integration_env",
                        raise_with(THE_UNREADABLE_ENV))
    brain = a_mind_brain(store)

    with caplog.at_level(logging.ERROR, logger="brain.app"):
        loop = brain._build_mind()

    #: 1. the behaviour is UNCHANGED.
    assert loop is not None, "a failed scrobbler wiring must not cost the mind"
    assert not hasattr(loop, "roon_now_playing")
    #: `briefing_music.py:129`'s own expression, verbatim -- the stub is what
    #: the scrobbler gets, and `skipped, no transport` is still what it records.
    assert getattr(loop, "roon_now_playing", None) is None

    #: 2. and the silence is gone: one row, at the new site.
    rows = swallow_rows(store)
    assert len(rows) == 1, "one swallow, one row"
    row = rows[0]
    assert row[bk.SWALLOWED_SITE] == bk.SWALLOWED_SITE_SCROBBLER_SOURCE
    assert row[bk.SWALLOWED_SITE] == "mind.scrobbler_source"
    assert row[bk.SWALLOWED_EXC_TYPE] == "PermissionError"
    assert row[bk.SWALLOWED_EXC_SHA8] == swallow_sha8(THE_UNREADABLE_ENV)
    assert 0.0 <= row[bk.SWALLOWED_SINCE_START_S] < 60.0

    #: 3. the row carries no path. A path is not a secret but it is a map to
    #: one, and this handler's exception is the one that names the env file.
    assert "integrations.env" not in json.dumps(row)

    #: 4. an ERROR line, which is the level the first-minute count reads, and
    #: it says what is NOT wired rather than only that something failed.
    errors = [r for r in caplog.records
              if r.levelno >= logging.ERROR and r.name == "brain.app"]
    assert len(errors) == 1
    assert "scrobbler" in errors[0].getMessage()
