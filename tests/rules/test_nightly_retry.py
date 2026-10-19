"""232: the one nightly leg that needs the model waits for it, and tries again.

`becoming.call_json`'s failure classification, `nightly.failed_outcome`'s new
`deferred` state, the attempt count, `owed_dates`/`retryable`, and
`abandon_exhausted`'s terminal gap.

THE LOSS THIS EXISTS FOR, from results 223 section 7.2: 785 `nightly:*` rows,
every one a dated one-shot; 782 success, 1 timeout, 2 error; `becoming` owns
BOTH errors across 21 legs and 39 nights. `nightly:becoming@2026-10-17` died in
0.546 s on a `ConnectError` at the boot catch-up of 2026-10-18T21:19:33Z, 4.6
minutes into the engine's weight load. It was never retried and the digest is
gone -- not late, GONE, because a dated one-shot stamped `error` never fires
again and `arm_resume` only ever targets the date of the window it is standing
in.

**THE TWO ERRORS HAD TWO DIFFERENT TRIGGERS** (results 223 7.2, amended): one
at a boot catch-up, one on the scheduled grid at 08:45:00.404Z into an ordinary
bad minute of Tier A. A repair aimed at catch-up ordering would have closed only
one of the two observed cases, which is why 232 is a retry for the DATE rather
than a fix to a trigger.
"""

from __future__ import annotations

import datetime as dt

import pytest
from brain.store import Store
from mind.becoming import UNREACHABLE_EXC, UNREACHABLE_PREFIX, call_json

from mind import faculties as faculties_mod
from mind import nightly as n

TODAY = dt.date(2026, 10, 19)

#: The date the record actually lost.
LOST = dt.date(2026, 10, 17)


@pytest.fixture(scope="module", autouse=True)
def _registry():
    faculties_mod.assemble()


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture
def becoming():
    return [f for f in n.registry() if f.name == "becoming"]


def put(store, day, status, attempts, *, faculty="becoming"):
    """A stamp row in the shape `nightly.stamp` writes, through the store."""
    store.set("jobs", n.stamp_name(faculty, day), {
        "schedule": "01:45-05:00",
        "after_guards": {"attempts": attempts, "faculty": faculty,
                         "target_date": day.isoformat()},
        "last_status": status, "wall_cap_s": 900.0, "running_pid": None,
    }, writer="mind.nightly")


class Boom:
    """A gateway whose call raises `exc_name`, the way a dead engine does."""

    def __init__(self, exc_name: str):
        self.exc = type(exc_name, (Exception,), {})

    def complete_json(self, *_a, **_k):
        raise self.exc("[Errno 111] Connection refused")

    stream_json = complete_json


class Ctx:
    def __init__(self, gateway):
        self.gateway = gateway


# ------------------------------------------------- the classification at the seam


@pytest.mark.parametrize("name", sorted(UNREACHABLE_EXC))
def test_AN_UNREACHABLE_ENGINE_IS_MARKED_AT_THE_ONE_SEAM(name):
    """`call_json` is the single route every nightly model call takes -- no
    faculty reaches `complete_json` or `stream_json` around it -- so marking
    the failure here reaches every model-calling leg without a name list and
    without a new field on `Faculty`."""
    payload, why = call_json(Ctx(Boom(name)), [], {})
    assert payload is None
    assert why.startswith(UNREACHABLE_PREFIX), why
    assert name in why, "the reason must still name the exception"


def test_A_MODEL_THAT_ANSWERED_BADLY_IS_NOT_MARKED():
    """THE DISCRIMINATING PAIR. An unrecognised exception keeps today's
    behaviour and is stamped `error`, which is the safe direction: a failure
    nobody has classified must not silently become a retry."""
    _payload, why = call_json(Ctx(Boom("ValueError")), [], {})
    assert why
    assert not why.startswith(UNREACHABLE_PREFIX)


def test_A_HELD_CALL_KEEPS_ITS_OWN_WORD_AT_THE_SEAM():
    """The seam's vocabulary is NOT re-spelled by 232.

    `tests/rules/test_mind_briefing.py:233` asserts a faculty's outcome
    carries exactly `"held"`, so the classification happens in
    `nightly.deferrable_why` instead of by changing what `call_json` returns.
    """
    _payload, why = call_json(Ctx(Boom("GatewayHeld")), [], {})
    assert why == n.HELD_WHY == "held"


def test_BOTH_RECORDED_FAILURES_DEFER_AND_HELD_IS_HALF_OF_THEM():
    """THE ARM THAT 232's FIRST CUT WOULD HAVE FAILED.

    Driven from the two real rows, gx10-1's census of its `jobs` table over
    806 `nightly:*` rows (803 success / 1 timeout / 2 error, `after_guards`
    non-empty on 806 of 806, so the predicate could see every row):

    * `@2026-10-17`: `"tier a is not answering: ConnectError(...)"`, 546 ms,
      at a boot catch-up 4.6 min into the engine's weight load.
    * `@2026-09-28`: `{"action": "comprehend", "error": "held", "ok": false}`,
      369 ms, at the scheduled 08:45Z grid.

    232 first deferred only the connection class, on the reasoning that
    `held` is the gateway working as designed and had no observed
    occurrences. It is ONE OF THE TWO. A `deferred` class covering only
    connection failures would have recovered the 10-17 digest and lost the
    09-28 one, which is exactly the half-a-fix the brief's own two-trigger
    warning was about.
    """
    connect = {"action": "comprehend", "date": "2026-10-17", "ok": False,
               "why": UNREACHABLE_PREFIX + "ConnectError: All connection attempts failed"}
    held = {"action": "comprehend", "date": "2026-09-28", "deadline_s": 301.2,
            "error": "held", "ok": False}

    assert n.failed_outcome(n.DONE, connect) == n.DEFERRED
    assert n.failed_outcome(n.DONE, held) == n.DEFERRED, (
        "the held leg is half the observed population and must retry too")


# ------------------------------------------------------------ the stamp's split


def test_AN_UNREACHABLE_ENGINE_DEFERS_WHERE_A_BAD_ANSWER_ERRORS():
    """The whole of 232 in one assertion pair. Before it, both were `error`."""
    unreachable = {"ok": False, "why": UNREACHABLE_PREFIX + "ConnectError: refused"}
    bad_answer = {"ok": False, "why": "ValueError: schema mismatch"}

    assert n.failed_outcome(n.DONE, unreachable) == n.DEFERRED
    assert n.failed_outcome(n.DONE, bad_answer) == n.FAILED
    assert n.STATUS[n.DEFERRED] == "deferred"
    assert n.STATUS[n.FAILED] == "error"


def test_THE_LEGS_THAT_RETURN_NO_OK_KEY_ARE_UNTOUCHED():
    """F2's contract is unchanged: a faculty with no `ok` key (predict, loom,
    the reflective nightlies) is a success and stays one, and `ok: True` with
    a skipped reason is a success as it always was."""
    assert n.failed_outcome(n.DONE, {"note": "deterministic"}) == n.DONE
    assert n.failed_outcome(n.DONE, {"ok": True, "reason": "nothing to do"}) == n.DONE


# ------------------------------------------------------------- the retry window


def test_A_DEFERRED_DATE_IS_OFFERED_AGAIN_AND_A_SUCCESS_IS_NOT(store, becoming):
    put(store, LOST, "deferred", 1)
    assert n.owed_dates(store, TODAY, faculties=becoming) == {
        LOST.isoformat(): ["becoming"]}

    put(store, LOST, "success", 1)
    assert n.owed_dates(store, TODAY, faculties=becoming) == {}


def test_AN_ERRORED_DATE_IS_ALSO_OFFERED_AGAIN(store, becoming):
    """`error` retries too. The split decides the WORD on the row and the
    honesty of `/health.nightly`; it does not decide whether to retry, because
    a leg that reached a model and failed may still succeed tomorrow."""
    put(store, LOST, "error", 1)
    assert n.owed_dates(store, TODAY, faculties=becoming) == {
        LOST.isoformat(): ["becoming"]}


def test_A_DATE_WITH_NO_STAMP_AT_ALL_IS_NOT_A_RETRY(store, becoming):
    """The guard that keeps this from re-running the whole history. A date
    nobody ever attempted is a night that did not happen, not a leg that owes
    one; offering every such date would run the registry over every date in
    the window on the first night after a long outage."""
    assert n.owed_dates(store, TODAY, faculties=becoming) == {}
    assert n.retryable(store, "becoming", LOST) is False


def test_THE_BACKLOG_DRAINS_OLDEST_FIRST(store, becoming):
    """Order is asserted because a dict's order is its insertion order and a
    reader of the log needs the oldest date attempted first."""
    for back in (1, 2, 3):
        put(store, TODAY - dt.timedelta(days=back), "deferred", 1)
    got = list(n.owed_dates(store, TODAY, faculties=becoming))
    assert got == sorted(got), got
    assert got[0] == (TODAY - dt.timedelta(days=3)).isoformat()


def test_THE_BOUND_STOPS_THE_OFFERS(store, becoming):
    put(store, LOST, "deferred", n.RETRY_MAX_DAYS - 1)
    assert n.retryable(store, "becoming", LOST) is True
    put(store, LOST, "deferred", n.RETRY_MAX_DAYS)
    assert n.retryable(store, "becoming", LOST) is False


def test_A_DATE_OLDER_THAN_THE_WINDOW_IS_NOT_OFFERED(store, becoming):
    """2026-09-28's digest is past any sane N and is recorded as lost, which
    the brief says in as many words."""
    put(store, TODAY - dt.timedelta(days=n.RETRY_MAX_DAYS + 5), "error", 1)
    assert n.owed_dates(store, TODAY, faculties=becoming) == {}


# ------------------------------------------------------- the attempt count


def test_THE_ATTEMPT_COUNT_RIDES_IN_AFTER_GUARDS_BECAUSE_THE_SCHEMA_SAYS_SO(store):
    """`jobs` has a FIXED column set and `Store.set` REFUSES an unknown key
    rather than dropping it -- 232's first cut put `attempts` at the top level
    and raised `ColumnError`. Pinned as an arm so the next author does not
    repeat the attempt, and driven through the store rather than asserted
    about it."""
    from brain.store.errors import ColumnError

    with pytest.raises(ColumnError):
        store.set("jobs", "nightly:probe@2026-10-17", {
            "schedule": "x", "after_guards": {}, "last_status": "error",
            "wall_cap_s": 1.0, "running_pid": None, "attempts": 1,
        }, writer="test")

    put(store, LOST, "deferred", 2)
    assert n.attempts_of(n.stamp_row(store, "becoming", LOST)) == 2


def test_A_STAMP_WRITTEN_BEFORE_232_COUNTS_AS_ONE_PRIOR_ATTEMPT(store):
    """Absent reads as 0, so the first rewrite makes it 1 -- the direction
    that under-retries an old date rather than over-retries it."""
    store.set("jobs", n.stamp_name("becoming", LOST), {
        "schedule": "01:45-05:00", "after_guards": {"faculty": "becoming"},
        "last_status": "error", "wall_cap_s": 900.0, "running_pid": None,
    }, writer="mind.nightly")
    assert n.attempts_of(n.stamp_row(store, "becoming", LOST)) == 0


# --------------------------------------------------------------- abandonment


def test_THE_BOUND_WRITES_A_GAP_ITS_DEPENDANTS_CAN_SEE(store, becoming):
    """Retiring a date must SAY so. A date that silently stops being retried
    is a row nobody reads, which is the state 232 exists to fix."""
    put(store, LOST, "deferred", n.RETRY_MAX_DAYS)
    retired = n.abandon_exhausted(store, TODAY, writer="mind.nightly",
                                  faculties=becoming)
    assert retired == {LOST.isoformat(): ["becoming"]}

    row = n.stamp_row(store, "becoming", LOST)
    assert row["last_status"] == "abandoned"
    assert "never completed" in row["after_guards"]["abandoned_reason"]
    assert row["after_guards"]["abandoned_after"] == n.RETRY_MAX_DAYS
    #: STILL NOT A SUCCESS. The gap stays visible to `/health.nightly`,
    #: `digest.gaps` and `missing_for`; only the OFFERS stop.
    assert n.stamped(store, "becoming", LOST) is False
    assert n.retryable(store, "becoming", LOST) is False


def test_ABANDONMENT_LEAVES_A_LEG_UNDER_THE_BOUND_ALONE(store, becoming):
    put(store, LOST, "deferred", 1)
    assert n.abandon_exhausted(store, TODAY, writer="mind.nightly",
                               faculties=becoming) == {}
    assert n.stamp_row(store, "becoming", LOST)["last_status"] == "deferred"


def test_ABANDONMENT_NEVER_TOUCHES_A_SUCCESS(store, becoming):
    put(store, LOST, "success", 99)
    assert n.abandon_exhausted(store, TODAY, writer="mind.nightly",
                               faculties=becoming) == {}
    assert n.stamp_row(store, "becoming", LOST)["last_status"] == "success"


def test_ABANDONMENT_IS_IDEMPOTENT(store, becoming):
    """It runs on every window; a second pass must not re-retire or bump the
    count, or `attempts` would climb for ever on a dead date."""
    put(store, LOST, "deferred", n.RETRY_MAX_DAYS)
    first = n.abandon_exhausted(store, TODAY, writer="mind.nightly", faculties=becoming)
    before = n.attempts_of(n.stamp_row(store, "becoming", LOST))
    second = n.abandon_exhausted(store, TODAY, writer="mind.nightly", faculties=becoming)
    assert first and second == {}
    assert n.attempts_of(n.stamp_row(store, "becoming", LOST)) == before


# ------------------------------------------------------------- reverse-apply


def test_THE_PRE_232_READER_LOSES_THE_DATE_ON_THIS_EXACT_ROW(store, becoming):
    """REVERSE-APPLY: the pre-232 behaviour, run on 232's own fixture.

    Before 232 there was no `owed_dates` at all; the only resume was
    `arm_resume`, which returns None outside the window and targets only the
    date of the window it stands in. So for a date whose window has closed,
    the pre-232 answer is categorically "nothing is offered", whatever the
    stamp says -- which is why `nightly:becoming@2026-10-17` is gone and not
    late. Re-implemented here as the question the old code could ask, and
    asserted to give the losing answer on the row 232 recovers.
    """
    put(store, LOST, "error", 1)

    def pre_232_offers(day: dt.date, *, window_date: dt.date) -> list[str]:
        """`arm_resume`'s reach: the window's own date, and nothing else."""
        if day != window_date:
            return []
        return n.missing_for(store, day, becoming)

    #: Tonight's window is TODAY's; the lost date's window closed two days ago.
    assert pre_232_offers(LOST, window_date=TODAY) == [], (
        "the reverse-apply did not reproduce the loss")
    #: And 232's answer on the same row.
    assert n.owed_dates(store, TODAY, faculties=becoming) == {
        LOST.isoformat(): ["becoming"]}, "the fix does not recover this date"
