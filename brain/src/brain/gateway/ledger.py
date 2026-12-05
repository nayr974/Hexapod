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
    #: `_Call.take_usage`). `None` and `0` are different answers, and NEITHER
    #: of them says what the REQUEST asked for:
    #:
    #:   ``None``  the engine returned no reasoning count at all. On this box
    #:             that is every turn call before 2026-09-18 (5,320 of them):
    #:             the field arrived with an engine change, not with a knob.
    #:   ``0``     the engine returned a reasoning count of zero. It is what
    #:             this engine reports on every thinking-OFF call -- 1,010
    #:             turn calls from 09-18 to 09-25, never once above zero -- so
    #:             it does NOT mean "asked to think and thought nothing".
    #:   ``> 0``   reasoning was actually emitted. Positive control on the same
    #:             box and engine: 736 of 888 completion tokens on a
    #:             `deep_think` call, 2026-09-23T18:12:22.863Z.
    #:
    #: What the request ASKED for is `turn_request.thinking`
    #: (`turn/rows.py:631-633`), never this field. A ratio against a `None`
    #: has no denominator, the same distinction `voice.vad_per_turn` draws
    #: with its null.
    #:
    #: Reconciled 2026-09-25 with `gateway.py`'s own comment on the same
    #: field and with `tests/contract/test_model_gateway.py`: the three gave
    #: opposite meanings for `0` against `None` until results 109 Part A s6
    #: read the engine. Prose only; no behaviour changed.
    reasoning_tokens: int | None
    finish_reason: str | None
    #: TASK 111 D.4. THE ENGINE'S OWN ID FOR THIS CALL (`chatcmpl-...`), which
    #: already arrived on every response and was thrown away. With it a row here
    #: and a line in the engine's log are the SAME call; without it they are
    #: joined on a timestamp and a token count, which is a guess whenever two
    #: calls land in the same second -- and on this box the ambient traffic runs
    #: at 7 to 10 requests a minute under motion, so they do.
    #:
    #: **NO DEFAULT, DELIBERATELY.** Task 46 Part S is the precedent and it is
    #: in this file's sibling: `system_sha` was given one, which let it land on
    #: `_Call.row` alone and leave `_EmbedCall.row` constructing an incomplete
    #: row -- for four hours of live embeds. A field with no default makes every
    #: construction site name its value, including the one that has none.
    request_id: str | None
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
        #: BRIEF 798b (3): the rows queued on the store's writer and not yet
        #: made, so the gateway's close waits for them (`drain`).
        self._pending: set[Any] = set()

    def write(self, row: Mapping[str, Any]) -> None:
        payload = dict(row)
        value = {"source": self._source,
                 "json": self._encode(payload) if self._encode else payload}
        #: BRIEF 798b (3): the row is made here and appended on the store's
        #: writer in its order (`write_row` held his turn 20 times). Nothing
        #: waits for its id.
        from ..store.read_ahead import write_off_the_loop

        done = write_off_the_loop(self._store.append, "ledger", value, writer=self._writer)
        if done is not None:
            self._pending.add(done)
            done.add_done_callback(self._pending.discard)

    async def drain(self) -> None:
        """BRIEF 798b (3): wait until every row this sink queued is made
        (`ModelGateway.aclose`): a row queued and then lost to a close, or
        read before it lands, is the land's red under the clock arms."""
        import asyncio

        while self._pending:
            await asyncio.wait([asyncio.wrap_future(f) for f in list(self._pending)])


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


#: BRIEF 683 (3): the mark a speculative request's row carries until a run
#: adopts it (`turn.speculation.ledger_mark`); an adopted one is his turn's.
SPECULATIVE = "speculative"


def _row_body(row: Any) -> Mapping[str, Any]:
    """A `model_gateway` row's body: a store row (`json`, double-encoded on
    the box), its body, or a `LedgerRow`'s dict."""
    body: Any = row.get("json", row) if isinstance(row, Mapping) else row
    for _ in range(2):
        if isinstance(body, str):
            try:
                body = json.loads(body)
            except ValueError:
                return {}
    return body if isinstance(body, Mapping) else {}


def his_turn_calls(rows: Any) -> list[Mapping[str, Any]]:
    """BRIEF 683 (3): the `model_gateway` rows that are HIS TURNS' calls: a
    `stream_turn` whose consumer is `turn` and that is not speculative. Every
    cost and latency read of his turns goes through this, so a speculation
    nobody adopted (a `CancelledError` row with no first token) is never
    counted as his turn's cost or as a first-token time of his."""
    out: list[Mapping[str, Any]] = []
    for row in rows or ():
        body = _row_body(row)
        tags = body.get("tags") if isinstance(body.get("tags"), Mapping) else {}
        if (body.get("method") == "stream_turn" and tags.get("consumer") == "turn"
                and not body.get(SPECULATIVE)):
            out.append(body)
    return out


def his_turn_cost_latency(rows: Any) -> dict[str, Any]:
    """BRIEF 683 (3): his turns' calls, their tokens and first-token times."""
    calls = his_turn_calls(rows)
    ttft = sorted(float(c["ttft_ms"]) for c in calls if c.get("ttft_ms") is not None)
    return {
        "calls": len(calls),
        "prompt_tokens": sum(int(c.get("prompt_tokens") or 0) for c in calls),
        "completion_tokens": sum(int(c.get("completion_tokens") or 0) for c in calls),
        "ttft_ms": ttft,
        "ttft_ms_p50": ttft[len(ttft) // 2] if ttft else None,
    }
