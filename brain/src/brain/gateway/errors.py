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


class TierUnavailable(GatewayError):
    """Connection refused, connect timeout, or the health check failing.

    Interactive callers speak a filler line; ambient callers skip the tick
    (`docs/contracts/model-gateway.md`, "Errors").
    """

    def __init__(self, message: str, *, tier: str) -> None:
        super().__init__(message)
        self.tier = tier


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

    def __init__(self, message: str, *, raw: str) -> None:
        super().__init__(message)
        self.raw = raw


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
