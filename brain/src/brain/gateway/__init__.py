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

from .embed import (
    EMBED_DIM,
    MODEL_REPO,
    MODEL_REVISION,
    BgeSmallEmbedder,
    Embedder,
    HashEmbedder,
    default_embedder,
)
from .errors import (
    AmbientAborted,
    AmbientHeld,
    BadJson,
    DeadlineExceeded,
    EngineError,
    GatewayError,
    ImageLimitExceeded,
    TierUnavailable,
)
from .gateway import (
    AMBIENT_EXEMPT_TAG,
    AMBIENT_PRIORITY,
    EXEMPT_PAST_PREFILL,
    HELD_TIERS,
    HOLD_EXEMPT_TAG,
    HOLD_EXEMPT_TURN_PATH,
    TURN_PATH_KINDS,
    ModelGateway,
)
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
    "AMBIENT_EXEMPT_TAG",
    "AMBIENT_PRIORITY",
    "EMBED_DIM",
    "EXEMPT_PAST_PREFILL",
    "HELD_TIERS",
    "HOLD_EXEMPT_TAG",
    "HOLD_EXEMPT_TURN_PATH",
    "LEDGER_SOURCE",
    "MAX_IMAGES",
    "MODEL_REPO",
    "MODEL_REVISION",
    "TURN_PATH_KINDS",
    "AmbientAborted",
    "AmbientHeld",
    "BadJson",
    "BgeSmallEmbedder",
    "Completion",
    "CompletionRequest",
    "DeadlineExceeded",
    "Delta",
    "Embedder",
    "EngineError",
    "GatewayConfig",
    "GatewayError",
    "ImageLimitExceeded",
    "HashEmbedder",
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
    "default_embedder",
    "store_ledger_sink",
]
