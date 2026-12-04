"""The gateway's error classes.

`docs/contracts/model-gateway.md`, "Errors", names four and only four:
``TierUnavailable``, ``DeadlineExceeded``, ``BadJson``, ``EngineError``.
Every httpx failure, timeout, HTTP status and JSON parse failure maps onto
one of them; nothing else escapes a gateway call.

The one addition is ``ImageLimitExceeded``. The contract's "Images" section
says the gateway "rejects a fifth before sending" but does not name a class
for it, because it is a caller bug rather than an engine condition. It is
therefore both a ``GatewayError`` (so `except GatewayError` still catches
everything the gateway raises) and a ``ValueError`` (so a caller that only
guards against bad arguments still catches it). Recorded as a difference in
`docs/results/08-brain-slice-1.md`.
"""

from __future__ import annotations


class GatewayError(Exception):
    """Base for everything `ModelGateway` raises. Not itself raised."""


#: BRIEF 423: the words `gateway._map_transport` puts in a `TierUnavailable`
#: for a refused or timed-out connect, and so in the run's `run_state.reason`.
#: The voice gateway reads them to know the engine did not answer.
TIER_NOT_ANSWERING = "is not answering"


class TierUnavailable(GatewayError):
    """Connection refused, connect timeout, or the health check failing.

    Interactive callers speak a filler line; ambient callers skip the tick
    (`docs/contracts/model-gateway.md`, "Errors").
    """

    def __init__(self, message: str, *, tier: str) -> None:
        super().__init__(message)
        self.tier = tier


class PoolExhausted(TierUnavailable):
    """The 2026-12-03 pool fault: no free slot in the tier's connection pool
    within `pool.POOL_ACQUIRE_S`. A `TierUnavailable` so every caller's
    existing handling applies; it never marks the tier unreachable, because
    the engine answered nothing -- the brain never asked it."""

    def __init__(self, message: str, *, tier: str, in_use: int, size: int) -> None:
        super().__init__(message, tier=tier)
        self.in_use = in_use
        self.size = size


class PoolPreempted(GatewayError):
    """This call's connection was taken for his turn (`pool.Pool.oldest_not_his`)."""

    def __init__(self, message: str, *, tier: str, consumer: str = "") -> None:
        super().__init__(message)
        self.tier = tier
        self.consumer = consumer


class DeadlineExceeded(GatewayError):
    """`deadline_s` passed. The HTTP request is cancelled and closed."""

    def __init__(self, message: str, *, tier: str, deadline_s: float | None) -> None:
        super().__init__(message)
        self.tier = tier
        self.deadline_s = deadline_s


class BadJson(GatewayError):
    """`complete_json` could not parse the reply. The raw text is attached.

    The gateway does not retry; retry policy belongs to the caller.
    """

    def __init__(self, message: str, *, raw: str, finish_reason: str | None = None) -> None:
        super().__init__(message)
        self.raw = raw
        #: BRIEF 467 (2): the engine's `finish_reason` when the call had one;
        #: `"length"` is a reply `max_tokens` cut, not a malformed one.
        self.finish_reason = finish_reason


class EngineError(GatewayError):
    """HTTP 4xx or 5xx. The status and the body are attached."""

    def __init__(self, message: str, *, tier: str, status_code: int, body: str) -> None:
        super().__init__(message)
        self.tier = tier
        self.status_code = status_code
        self.body = body


class ImageLimitExceeded(GatewayError, ValueError):
    """More than four image parts in one request; rejected before sending."""

    def __init__(self, message: str, *, count: int, limit: int) -> None:
        super().__init__(message)
        self.count = count
        self.limit = limit


class AmbientHeld(GatewayError):
    """A priority-1-or-worse Tier A request while the robot is speaking.

    Task 14 Part D.10 and `REWRITE-PLAN.md` 6.1's yield rule in its final
    form: *every* ambient call to Tier A yields to speech, not only the ones
    that happen to fire as scheduler jobs. The check is structural -- it lives
    at the one place every request in this process passes through, keyed on
    the two fields the contract already defines (`tier` and `priority`), so a
    consumer written next week is held without registering anywhere. Tier B is
    exempt by the same structure: the floor classifier is a `priority=1` call
    on tier `b` (`brain/turn/gates.py`, `FLOOR_CLASSIFY_PRIORITY`) and never
    reaches this branch.

    It is raised before anything is sent, so no engine slot is spent and no
    `model_gateway` ledger row is written; the hold's own `held_by` counter is
    where a refused call is visible. Ambient callers treat it as "not now":
    the appraiser skips the tick, the history summariser defers to its next
    terminal turn without counting a failure.
    """

    def __init__(self, message: str, *, tier: str, priority: int,
                 consumer: str = "", reason: str = "") -> None:
        super().__init__(message)
        self.tier = tier
        self.priority = priority
        self.consumer = consumer
        self.reason = reason


class AmbientAborted(GatewayError):
    """An in-flight ambient call, stopped mid-call because a person spoke.

    Task 14 Part F.6, and the yield rule's second half. `AmbientHeld` above is
    the first half: an ambient call that has not left the process yet does not
    leave it while the robot is speaking. Part F.3.7 then measured what the
    half that was missing costs -- **16 of 41 turns met a priority-1 Tier A
    call already in flight, and their first-token time was 3,017 ms at the
    median against 571 ms for the other 25** -- because "the valve is asked at
    the fire and before the call, never mid-call", so a call that started while
    the room was quiet was still decoding when the next person spoke and the
    turn queued behind it.

    The planning session's ruling, 2026-09-07, verbatim: "a voice turn arriving
    while a priority-1 Tier A call is in flight aborts that call (stream close,
    vLLM stops on disconnect) instead of waiting behind it, and the job retries
    after the reply".

    So this is not a failure and it is not a timeout: it is the turn path
    taking the engine slot back. The consumer treats it the way it treats
    `AmbientHeld` -- the appraiser skips the tick and re-arms at its cadence,
    the summariser defers and retries after the hold releases -- and nothing
    counts a failure or backs off. The `model_gateway` ledger row for the
    aborted call carries this class's name and the message names the reason,
    `aborted_for_voice`.
    """

    #: The word the ledger row and the counters use for it, so a reader can
    #: grep one string across the ledger, `/health.mind` and the results.
    REASON = "aborted_for_voice"

    def __init__(self, message: str, *, tier: str, priority: int,
                 consumer: str = "", reason: str = REASON) -> None:
        super().__init__(message)
        self.tier = tier
        self.priority = priority
        self.consumer = consumer
        self.reason = reason
