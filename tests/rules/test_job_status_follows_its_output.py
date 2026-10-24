"""250: a job that loses its whole output does not record success.

Inside the gates241 outage `briefing_summarize` fired at 10:20:05.623Z, wrote
its OWN ledger row reading `unavailable / TierUnavailable: tier a is not
answering / items 78 / stories 0`, and the scheduler wrote `success` over the
`jobs` row **2.2 ms later**. Ryan got no briefing that morning and every
status a reader of `jobs` could see was green; the only trace was a row whose
status is a word that is not an error.

The cause is one line: `Scheduler._run_capped` returned `SUCCESS, "", None`
on both non-raising paths, discarding the handler's return value.
`reflective.py:304` records the same complaint from the other side.
"""

from __future__ import annotations

import pytest
from brain.scheduler.ledger import (
    HANDLER_STATUS_KEY,
    SKIPPED,
    SUCCESS,
    UNAVAILABLE,
)
from brain.scheduler.scheduler import Scheduler


def _outcome(result):
    return Scheduler._outcome(result)


def test_250_A_A_HANDLER_THAT_RETURNED_IS_NOT_A_HANDLER_THAT_SUCCEEDED():
    """**THE DEFECT, AT THE LINE.** A mapping carrying the reserved key is
    honoured; the reason travels onto the row with it."""
    status, detail, code = _outcome(
        {HANDLER_STATUS_KEY: UNAVAILABLE,
         "reason": "TierUnavailable: tier a is not answering",
         "items": 78, "stories": 0})

    assert status == UNAVAILABLE
    assert detail == "TierUnavailable: tier a is not answering"
    assert code is None


def test_250_B_EVERY_OTHER_HANDLER_IS_UNCHANGED():
    """Opt-in, and the proof is that every shape a handler returns today
    still reads `success`. This is the arm that would catch the fix turning
    a healthy job amber."""
    for result in (None, "", 0, [], {}, {"items": 3}, object(),
                   {"status": "unavailable"}):
        assert _outcome(result)[0] == SUCCESS, result


def test_250_C_AN_UNKNOWN_STATUS_IS_IGNORED_NOT_INVENTED():
    """A typo must not put a word into `last_status` that the vocabulary
    does not have: `running` is not terminal and `error` is not askable."""
    for asked in ("running", "error", "nonsense", "", None, 7):
        assert _outcome({HANDLER_STATUS_KEY: asked})[0] == SUCCESS, asked


def test_250_D_A_HANDLER_MAY_ASK_FOR_THE_OTHER_TERMINAL_STATUSES():
    """`skipped`, `held` and `misfire` are in the askable set because they
    are terminal and already in the vocabulary."""
    assert _outcome({HANDLER_STATUS_KEY: SKIPPED})[0] == SKIPPED


def test_250_E_A_BARE_status_KEY_DOES_NOT_COLLIDE():
    """The briefing's handler returns the dict it also writes to `state`,
    and that payload has its own fields. The key is namespaced so a
    payload's `status` cannot steer the scheduler."""
    assert _outcome({"status": UNAVAILABLE, "reason": "x"})[0] == SUCCESS


# ---------------------------------------------------------------- the legs


def test_250_F_THE_SUMMARISE_LEG_ASKS_FOR_WHAT_IT_ALREADY_RECORDED():
    """The handler has written `status: unavailable` on its own ledger row
    since it was written; what it could not do was stop the scheduler
    overwriting the job row. `_unavailable` carries that same verdict out.

    **A COPY, NOT A MUTATION**: `payload` is the dict already handed to
    `_write`, so the scheduler-facing key must not land in `state`.
    """
    from brain.integrations.briefing import _unavailable

    payload = {"at": "2026-10-22T10:20:05Z", "no_news": True,
               "reason": "TierUnavailable: tier a is not answering",
               "items": 78, "sources": 18}
    out = _unavailable(payload, "TierUnavailable: tier a is not answering")

    assert out[HANDLER_STATUS_KEY] == UNAVAILABLE
    assert HANDLER_STATUS_KEY not in payload, "the stored payload was mutated"
    assert _outcome(out)[0] == UNAVAILABLE
    assert _outcome(out)[1].startswith("TierUnavailable")


@pytest.mark.asyncio
async def test_250_G_THE_REWARM_LEG_RECORDS_A_CALL_THAT_DID_NOT_REACH():
    """`prefix_rewarm` fired at 11:00:00Z inside the same outage with a
    clean 119.3 ms success and no reason field — "a reading that cannot
    tell a lost call from a made one". `rebuild_prelude_and_rewarm`
    swallows its exceptions into `PreludeRewarm.error`, which this handler
    logged and discarded by returning `None` unconditionally.
    """
    from brain.scheduler.handlers import rewarm_handler

    class _Result:
        changed, aligned, warmed = False, False, False
        error = "TierUnavailable: tier a is not answering"

    async def _rewarm():
        return _Result()

    out = await rewarm_handler(_rewarm)()
    assert out is not None, "the failed call still reported nothing"
    assert _outcome(out)[0] == UNAVAILABLE
    assert "TierUnavailable" in _outcome(out)[1]


@pytest.mark.asyncio
async def test_250_H_A_HEALTHY_REWARM_IS_STILL_A_SUCCESS():
    """The control. A rewarm with no error returns `None` exactly as before,
    so the healthy path is untouched — which is the half a status change is
    most likely to break."""
    from brain.scheduler.handlers import rewarm_handler

    class _Ok:
        changed, aligned, warmed, error = True, True, True, None

    async def _rewarm():
        return _Ok()

    assert await rewarm_handler(_rewarm)() is None

    #: and a rewarm that returns nothing at all, which is the shape before
    #: Part D landed and still the shape of a stubbed one
    async def _none():
        return None

    assert await rewarm_handler(_none)() is None


@pytest.mark.asyncio
async def test_250_I_REVERSE_APPLY_THE_PRE_FIX_LINE_RECORDS_SUCCESS():
    """**THE PRE-FIX BEHAVIOUR, DRIVEN.** `_run_capped`'s two non-raising
    returns were literally `SUCCESS, "", None`. Reproduced here so the
    defect is visible as a behaviour rather than as a diff: the gates241
    payload, through the pre-fix line, is green.
    """
    lost = {HANDLER_STATUS_KEY: UNAVAILABLE,
            "reason": "TierUnavailable: tier a is not answering",
            "items": 78, "stories": 0}

    #: the pre-fix line, verbatim
    pre_fix = (SUCCESS, "", None)
    assert pre_fix[0] == SUCCESS, "this is what the morning recorded"

    #: and the fixed line on the same value
    assert _outcome(lost)[0] == UNAVAILABLE
    assert _outcome(lost)[0] != pre_fix[0]
