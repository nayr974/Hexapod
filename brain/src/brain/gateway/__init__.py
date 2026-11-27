"""The model gateway: `docs/contracts/model-gateway.md`.

    from brain.gateway import GatewayConfig, ModelGateway, TierConfig, TurnRequest

    # Both tiers are spelled out: there is no code default for an address
    # (task 147 B.2), so `ModelGateway()` with no config raises
    # `GatewayUnconfigured` rather than dialling a dead port on loopback.
    config = GatewayConfig(
        a=TierConfig(base_url=os.environ["BRAIN_TIER_A_URL"],
                     served_model_name="tier-a"),
        b=TierConfig(base_url=os.environ["BRAIN_TIER_B_URL"],
                     served_model_name="tier-b"),
    )

    async with ModelGateway(config) as gw:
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
    INNER_LIFE_WIRE_PRIORITY,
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
    GatewayUnconfigured,
    JsonReply,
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
    "INNER_LIFE_WIRE_PRIORITY",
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
    "GatewayUnconfigured",
    "ImageLimitExceeded",
    "HashEmbedder",
    "InMemoryLedger",
    "JsonReply",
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
