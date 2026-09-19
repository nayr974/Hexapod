"""The ledger row the gateway writes for every call.

`docs/contracts/model-gateway.md`, "What the gateway records": one `ledger`
row per call with tier, priority, prefix_id, deadline, TTFT, total time,
prompt and cached and completion tokens, the reasoning count inside the
completion (task 40, 2026-09-17: a thinking budget shipped with nothing on
the row that could show it was honoured), finish reason, error class if any,
and the tags. That is the data the yield rule and the prefix budget are
checked against, so a failed call writes a row exactly like a good one.

The sink is a protocol, not the store: task 08 builds the store in parallel
with the gateway, and the gateway must not import it. The default sink keeps
rows in a list; `store_ledger_sink` adapts anything with the store
contract's `append(table, value, *, writer)` method.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol, runtime_checkable

log = logging.getLogger(__name__)

#: The `ledger` table's `source` value for these rows (store contract).
LEDGER_SOURCE = "model_gateway"


@dataclass(frozen=True, slots=True)
class LedgerRow:
    """One call. `ts` is UTC ISO 8601 with milliseconds, per the store."""

    ts: str
    method: str
    tier: str
    priority: int
    prefix_id: str | None
    deadline_s: float | None
    ttft_ms: float | None
    total_ms: float
    prompt_tokens: int | None
    cached_tokens: int | None
    completion_tokens: int | None
    #: How many of `completion_tokens` were reasoning, from
    #: `usage.completion_tokens_details.reasoning_tokens` (`gateway.py`
    #: `_Call.take_usage`). `None` when the engine sent no reasoning count at
    #: all -- which is NOT `0`: `0` is a call that was asked to think and
    #: thought nothing, `None` is a call whose engine never said. A ratio
    #: against a `None` has no denominator, the same distinction
    #: `voice.vad_per_turn` draws with its null.
    reasoning_tokens: int | None
    finish_reason: str | None
    #: TASK 46 INSTRUMENT B, and it is on EVERY call because both paths make
    #: one: the warm's request (`app.py:warm_prefix`) and the turn's bursts
    #: (`turn/engine.py:_burst_request`) come through this gateway, so one
    #: writer puts the same fingerprint on both and
    #:
    #:     select json_extract(json,'$.tags.consumer'), system_sha ...
    #:
    #: answers "did the warm send the bytes the turn sent" directly. The key
    #: and the digest recipe are ONE declaration, `row_keys.SYSTEM_SHA` and
    #: `row_keys.system_sha`: two call sites each spelling their own hash would
    #: produce two numbers that never match and never say why. `None` on a
    #: request that carries no system message at all -- which is not a hash of
    #: the empty string.
    system_sha: str | None
    error: str | None
    error_message: str | None
    tags: Mapping[str, str] = field(default_factory=dict)
    #: TASK 46 ITEM 3. Fields the CALLER put on this row, resolved at row time
    #: from `_Header.ledger_extra` and merged into `as_dict` at the TOP level,
    #: beside `prompt_tokens` -- not nested under `tags`, because `tags` is
    #: `Mapping[str, str]` and these are ints and bools, and because a reader
    #: asking "what did `uncached` do over the night" should write
    #: `json_extract(json,'$.uncached')` and not `$.tags.uncached`.
    #:
    #: WHY THE ROW NEEDS THIS AT ALL. The prefix warm's probe
    #: (`context/warm_loop.py`) reads `vllm:prefix_cache_queries_total` around
    #: the call, and until this field the five numbers it produced were
    #: written ONLY to `/health`, which keeps a single `last`. Thirty-five
    #: warms in a night left one readable number, so every "the warm decayed"
    #: claim stayed a reconstruction. The ledger is the durable series and the
    #: fields belong on it.
    #:
    #: The keys are `row_keys`' constants (`WARM_PERIODIC`,
    #: `WARM_CACHE_QUERIES`, `WARM_CACHE_HITS`, `WARM_UNCACHED`,
    #: `WARM_UNCACHED_CLEAN`); the gateway never spells one. A key that
    #: collides with a declared column above is DROPPED rather than allowed to
    #: overwrite it -- the columns are the contract, an extra is a guest.
    extra: Mapping[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        row = asdict(self)
        row["tags"] = dict(self.tags)
        extra = row.pop("extra", None) or {}
        for key, value in extra.items():
            if key not in row:
                row[key] = value
        return row


@runtime_checkable
class LedgerSink(Protocol):
    """Anything that can take a ledger row."""

    def write(self, row: Mapping[str, Any]) -> None: ...


class InMemoryLedger:
    """The default sink: the rows, in order, in a list."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def write(self, row: Mapping[str, Any]) -> None:
        self.rows.append(dict(row))

    def __len__(self) -> int:
        return len(self.rows)

    def __iter__(self):
        return iter(self.rows)


class _StoreLedgerSink:
    def __init__(self, store: Any, writer: str, source: str, encode: Any) -> None:
        self._store = store
        self._writer = writer
        self._source = source
        self._encode = encode

    def write(self, row: Mapping[str, Any]) -> None:
        payload = dict(row)
        self._store.append(
            "ledger",
            {"source": self._source, "json": self._encode(payload) if self._encode else payload},
            writer=self._writer,
        )


def store_ledger_sink(
    store: Any,
    *,
    writer: str = LEDGER_SOURCE,
    source: str = LEDGER_SOURCE,
    encode: Any = json.dumps,
) -> LedgerSink:
    """Adapt a store object to `LedgerSink` without importing the store.

    `store` needs one method, the store contract's
    ``append(table, value, *, writer) -> int``. Pass ``encode=None`` if the
    store serialises the `json` column itself.
    """
    return _StoreLedgerSink(store, writer, source, encode)


def write_row(sink: LedgerSink, row: LedgerRow) -> None:
    """Write one row. A sink failure is logged and never fails the call."""
    try:
        sink.write(row.as_dict())
    except Exception:  # noqa: BLE001 - the ledger never breaks a model call
        log.exception(
            "model gateway: ledger write failed for a %s call on tier %s", row.method, row.tier
        )
