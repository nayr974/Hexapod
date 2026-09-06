"""The model gateway: `docs/contracts/model-gateway.md`.

    from brain.gateway import ModelGateway, TurnRequest

    async with ModelGateway() as gw:
        async for delta in gw.stream_turn(
            TurnRequest(tier="a", priority=0, deadline_s=None,
                        messages=[{"role": "user", "content": "hello"}],
                        max_tokens=150)
        ):
            ...
"""

from __future__ import annotations

from .errors import (
    BadJson,
    DeadlineExceeded,
    EngineError,
    GatewayError,
    ImageLimitExceeded,
    TierUnavailable,
)
from .gateway import ModelGateway
from .ledger import (
    LEDGER_SOURCE,
    InMemoryLedger,
    LedgerRow,
    LedgerSink,
    store_ledger_sink,
)
from .types import (
    MAX_IMAGES,
    Completion,
    CompletionRequest,
    Delta,
    GatewayConfig,
    JsonRequest,
    ReasoningDelta,
    TextDelta,
    Tier,
    TierConfig,
    ToolCallDelta,
    TurnRequest,
    Usage,
    UsageDelta,
)

__all__ = [
    "LEDGER_SOURCE",
    "MAX_IMAGES",
    "BadJson",
    "Completion",
    "CompletionRequest",
    "DeadlineExceeded",
    "Delta",
    "EngineError",
    "GatewayConfig",
    "GatewayError",
    "ImageLimitExceeded",
    "InMemoryLedger",
    "JsonRequest",
    "LedgerRow",
    "LedgerSink",
    "ModelGateway",
    "ReasoningDelta",
    "TextDelta",
    "Tier",
    "TierConfig",
    "TierUnavailable",
    "ToolCallDelta",
    "TurnRequest",
    "Usage",
    "UsageDelta",
    "store_ledger_sink",
]
