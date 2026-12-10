"""Typed requests, deltas and results for the model gateway.

Shapes come from `docs/contracts/model-gateway.md`: the header arguments are
common to all three methods, `stream_turn` adds the turn's messages and
tools, `complete_json` adds the caller's JSON schema, and the four `Delta`
kinds are the contract's table, field for field.

Every request dataclass is keyword-only: the header fields have defaults and
the body fields do not, and keyword-only construction keeps that legal and
keeps call sites readable.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

Tier = Literal["a", "b"]
Message = Mapping[str, Any]

#: `--limit-mm-per-prompt '{"image":4}'` on Tier A (task 01, ladder step 7).
MAX_IMAGES = 4

#: **THERE IS NO CODE DEFAULT FOR EITHER TIER'S ADDRESS**, which is why there
#: is no `DEFAULT_TIER_A_BASE_URL` here any more. Until 2026-10-13 this module
#: carried loopback :8000 and :8004 and `GatewayConfig.default()` handed them
#: to anyone who asked, including `ModelGateway(config=None)`. The served model
#: names below ARE defaulted, because a model name is not an address: nothing
#: can be reached by it and a wrong one fails on the first call with the
#: engine's own message.
DEFAULT_SERVED_MODEL_NAMES: Mapping[str, str] = {"a": "tier-a", "b": "tier-b"}


class GatewayUnconfigured(ValueError):
    """A tier's base URL is absent, and this module has NO default for one.

    Task 147 B.2, already ruled: a service URL is read from the environment
    with no code default, or its absence fails loudly. A hardcoded
    `192.168.200.2` outlived the cable it named and every consumer carrying it
    went on calling a dead host while each one's own health check passed; an
    address a box cannot know is one this module must not invent.

    Both a `GatewayError` would be wrong (the contract's "Errors" section names
    four and only four, and every one of them is something an ENGINE did) and
    silence would be worse, so this is a plain `ValueError`: a caller that only
    guards against bad arguments still catches it, and it is raised at
    CONSTRUCTION, where somebody is watching, rather than on every call.
    """


# --------------------------------------------------------------------------
# configuration ("Configuration": base_url, served_model_name, api_key,
# health_path, connect_timeout_s, per tier. Nothing else.)
# --------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True, slots=True)
class TierConfig:
    base_url: str
    served_model_name: str
    api_key: str = ""
    health_path: str = "/health"
    connect_timeout_s: float = 2.0

    @property
    def root_url(self) -> str:
        """The server root, with a trailing ``/v1`` (if any) removed."""
        base = self.base_url.rstrip("/")
        return base[: -len("/v1")].rstrip("/") if base.endswith("/v1") else base

    @property
    def chat_url(self) -> str:
        return f"{self.root_url}/v1/chat/completions"

    @property
    def health_url(self) -> str:
        return self.root_url + "/" + self.health_path.lstrip("/")


@dataclass(frozen=True, slots=True)
class GatewayConfig:
    a: TierConfig
    b: TierConfig

    #: **THERE IS DELIBERATELY NO `default()`.** It existed, it invented
    #: loopback :8000 and :8004, and it was REMOVED rather than made to raise:
    #: a classmethod named `default` that refuses is a worse thing for a reader
    #: to meet than one that is not there. Every caller spells both tiers out
    #: -- `app.py` from `Config`'s env names, every test from its own fixture
    #: address -- so the one thing that cannot happen is a process reaching a
    #: dead port because nobody configured it (147 B.2).

    def for_tier(self, tier: str) -> TierConfig:
        if tier == "a":
            return self.a
        if tier == "b":
            return self.b
        raise ValueError(f"unknown tier {tier!r}: the contract has 'a' and 'b'")

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> GatewayConfig:
        """Build from flat ``gateway.tier_a.base_url`` style names.

        The same five names per tier the contract's "Configuration" section
        lists, so one reader serves both the `knobs` table and the env file
        (which the caller lowercases and dots itself).

        **`gateway.tier_a.base_url` AND `gateway.tier_b.base_url` ARE
        REQUIRED**, and their absence raises `GatewayUnconfigured` naming the
        one that is missing. The other four names per tier keep `TierConfig`'s
        own field defaults, because none of them is an address: an empty
        `api_key` is the shipped unkeyed state, `/health` is the contract's own
        health path, and 2 s is a timeout.
        """
        return cls(
            a=_tier_from_mapping(values, "a"),
            b=_tier_from_mapping(values, "b"),
        )


def _tier_from_mapping(values: Mapping[str, Any], tier: str) -> TierConfig:
    def pick(name: str, fallback: Any) -> Any:
        got = values.get(f"gateway.tier_{tier}.{name}", fallback)
        return fallback if got is None else got

    #: A BLANK IS AN ABSENCE. An env file line left empty is a mistake, not a
    #: request for loopback, and `_flag`'s denylist taught this repository what
    #: an empty value read as a default costs.
    key = f"gateway.tier_{tier}.base_url"
    base_url = str(values.get(key) or "").strip()
    if not base_url:
        raise GatewayUnconfigured(
            f"{key} is not set and this module has NO default: an address a "
            f"box cannot know is an address it must not invent (147 B.2)")

    bare = TierConfig(base_url=base_url,
                      served_model_name=DEFAULT_SERVED_MODEL_NAMES[tier])
    return TierConfig(
        base_url=base_url,
        served_model_name=str(pick("served_model_name", bare.served_model_name)),
        api_key=str(pick("api_key", bare.api_key)),
        health_path=str(pick("health_path", bare.health_path)),
        connect_timeout_s=float(pick("connect_timeout_s", bare.connect_timeout_s)),
    )


# --------------------------------------------------------------------------
# requests
# --------------------------------------------------------------------------


@dataclass(kw_only=True, slots=True)
class _Header:
    """The header arguments common to all three methods."""

    tier: Tier
    priority: int
    deadline_s: float | None
    #: BRIEF 889: the priority the ENGINE is sent (`--scheduling-policy
    #: priority`, lower first), when it is not `priority`. `priority` stays the
    #: brain's own word for the call (ambient at `AMBIENT_PRIORITY` or worse:
    #: held, aborted by his voice, yielding to the voice); this only orders it
    #: on the engine. None: the engine is sent `priority`, as every caller but
    #: the exchange pass's judgement.
    wire_priority: int | None = None
    prefix_id: str | None = None
    thinking: bool = False
    #: Task 12, the `deep_think` 6.1 additions. vLLM 0.28.0 on this box takes
    #: `thinking_token_budget` on a chat request: the reasoning is cut at that
    #: many tokens, `</think>` is closed for the model, and the answer follows
    #: in `content` -- so a thinking call can be bounded WITHOUT the budget
    #: running out mid-reasoning and returning nothing. Verified live against
    #: Tier A, 2026-09-06 16:27Z: `thinking_token_budget: 32` gave
    #: `reasoning_tokens: 31`, `finish_reason: "stop"` and a 221-character
    #: answer (`bench/12/deep-think-6.1/00-reasoning-stream-probe.txt`).
    #: Omitted from the body when None, so every other caller's shape is
    #: unchanged. Additive to the contract; recorded in
    #: `docs/results/12-brain-slice-3.md`, "deep_think (6.1 additions)".
    thinking_budget: int | None = None
    tags: Mapping[str, str] = field(default_factory=dict)
    #: TASK 46 ITEM 3. Extra fields for THIS call's ledger row, merged in at
    #: the top level beside `prompt_tokens` (`ledger.py:LedgerRow.extra`).
    #:
    #: Either a mapping, or a callable resolved AT ROW TIME and handed the row
    #: the gateway has just built -- `provider(row) -> Mapping | None`. The
    #: callable form exists because the prefix warm's probe cannot answer
    #: before the call is over: it reads `vllm:prefix_cache_*` around the
    #: request and needs the call's own terminal `prompt_tokens` to say
    #: whether the window was clean. At row time both are in hand, and the row
    #: has not been written yet.
    #:
    #: It is a hook and not a feature: the gateway spells none of these keys,
    #: never lets one overwrite a declared column, and a provider that raises
    #: costs the row its extras and the call nothing (`_Call.row`). Omitted by
    #: every caller but `app.py:warm_prefix`, so no other request's shape
    #: changes.
    #:
    #: A provider is called on the FAILED path too (`row.error` is set), which
    #: is how an aborted warm still says it was a periodic one. Providers must
    #: therefore be cheap when `row.error is not None` -- that is the moment a
    #: person started speaking.
    ledger_extra: Any = None


@dataclass(kw_only=True, slots=True)
class TurnRequest(_Header):
    """`stream_turn`: stable prefix first, volatile tail last."""

    messages: Sequence[Message]
    tools: Sequence[Mapping[str, Any]] | None = None
    max_tokens: int | None = None
    stop: Sequence[str] | None = None
    # Not in the contract's request table. `docs/rules/brain-core.md` needs it
    # (the floor classifier is temperature 0) and it is omitted from the body
    # when None, so the contract's shape is unchanged for callers that ignore
    # it. Recorded as a difference in docs/results/08-brain-slice-1.md.
    temperature: float | None = None
    #: TASK 94 A.1. The rest of the sampler, on the turn path only. Each is
    #: omitted from the body when None, exactly as `temperature` above is, so
    #: **a request that sets none of them serialises byte-for-byte as it did
    #: before these fields existed** -- which is task 94 Part B's control arm.
    #: BRIEF 721: `top_p`, `top_k` and `presence_penalty` are on
    #: `CompletionRequest`/`JsonRequest` too, so every caller sends its row of
    #: the sampling table (`brain/turn/sampling.py`, `TABLE`); which row a
    #: JSON-schema consumer reads is the table's to say (JUDGING sends no
    #: presence penalty), never an engine-wide `--override-generation-config`.
    #: `_body` reads them through `getattr`, so a caller's request double that
    #: predates them is unchanged.
    top_p: float | None = None
    top_k: int | None = None
    min_p: float | None = None
    presence_penalty: float | None = None
    #: Part B's seeded production decode. Not settable from the env on the live
    #: turn path would be a lie -- it is (`BRAIN_TURN_SEED`) -- but one seed
    #: across every turn is a bench setting, never a robot one.
    seed: int | None = None
    #: BRIEF 722: the console's word list (`brain/turn/word_bias.py`), on the
    #: turn path only (SPEAKING, and THINKING for a ticked entry). vLLM's own
    #: `logit_bias` (token id as a string -> bias, clamped to +-100 by the
    #: engine) and `bad_words` (strings the engine matches as whole token
    #: sequences). Each omitted from the body when None, as above.
    logit_bias: Mapping[str, float] | None = None
    bad_words: Sequence[str] | None = None
    #: Task 10 Part D. When the last message is an `assistant` turn, ask the
    #: engine to CONTINUE it rather than open a new one: vLLM's chat API takes
    #: `continue_final_message: true` with `add_generation_prompt: false`, and
    #: the continuation shares the whole prefix, so the paced decode's second
    #: and later bursts are a prefix-cache hit. Omitted from the body when
    #: False, so the contract's shape is unchanged for every other caller.
    #: Verified live against Tier A in `bench/10/partD/00-continuation-probe.txt`.
    continue_final_message: bool = False


@dataclass(kw_only=True, slots=True)
class CompletionRequest(_Header):
    """`complete`: the appraiser, the gist, enrichment, the nightly jobs."""

    messages: Sequence[Message]
    tools: Sequence[Mapping[str, Any]] | None = None
    max_tokens: int | None = None
    stop: Sequence[str] | None = None
    temperature: float | None = None
    #: BRIEF 721: the rest of the sampler a table row may carry (`brain/turn/
    #: sampling.py`, `TABLE`), each omitted from the body when None.
    top_p: float | None = None
    top_k: int | None = None
    presence_penalty: float | None = None


@dataclass(kw_only=True, slots=True)
class JsonRequest(_Header):
    """`complete_json`: `complete` plus the caller's JSON schema."""

    messages: Sequence[Message]
    schema: Mapping[str, Any]
    schema_name: str = "response"
    max_tokens: int | None = None
    stop: Sequence[str] | None = None
    temperature: float | None = None
    #: BRIEF 721: the rest of the sampler a table row may carry (`brain/turn/
    #: sampling.py`, `TABLE`), each omitted from the body when None.
    top_p: float | None = None
    top_k: int | None = None
    presence_penalty: float | None = None

    def __post_init__(self) -> None:
        #: BRIEF 924 (rider): A STRUCTURED CALL CARRIES NO PRESENCE PENALTY.
        #: THINKING's 1.5 pushes the sampler off tokens it has already used,
        #: and a JSON answer must repeat its keys, quotes and braces: the
        #: position test and revise, the plan, the faculties' passes and
        #: every other `complete_json` keep their group's other fields and
        #: send presence 0, whatever the table or the console sets. One
        #: place, so no caller can send one.
        if self.presence_penalty:
            self.presence_penalty = 0.0


# --------------------------------------------------------------------------
# results
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Usage:
    prompt_tokens: int | None
    cached_tokens: int | None
    completion_tokens: int | None


@dataclass(frozen=True, slots=True)
class Completion:
    text: str
    usage: Usage
    finish_reason: str | None


@dataclass(frozen=True, slots=True)
class TextDelta:
    text: str
    kind: Literal["text"] = "text"


@dataclass(frozen=True, slots=True)
class ReasoningDelta:
    text: str
    kind: Literal["reasoning"] = "reasoning"


@dataclass(frozen=True, slots=True)
class ToolCallDelta:
    id: str
    name: str
    arguments_json: str
    kind: Literal["tool_call"] = "tool_call"


@dataclass(frozen=True, slots=True)
class UsageDelta:
    prompt_tokens: int | None
    cached_tokens: int | None
    completion_tokens: int | None
    kind: Literal["usage"] = "usage"
    #: BRIEF 555: the engine's `finish_reason` for the stream (None when it
    #: sent none), so `stream_json` can tell a reply its ceiling cut.
    finish_reason: str | None = None


class JsonReply(dict):
    """BRIEF 555: a schema'd reply's parsed object, with the engine's
    `finish_reason` on it. A `dict` to every caller (equal to the object,
    serialisable as it); `finish_reason` is the one thing it adds, so a
    successful call can say how it ended (`"stop"`, or `"length"` for a
    reply that parsed although its ceiling was reached)."""

    finish_reason: str | None = None


Delta = TextDelta | ReasoningDelta | ToolCallDelta | UsageDelta


def count_images(messages: Sequence[Message]) -> int:
    """Image parts in OpenAI ``image_url`` form, across all messages."""
    n = 0
    for message in messages:
        content = message.get("content")
        if isinstance(content, str) or content is None:
            continue
        for part in content:
            if isinstance(part, Mapping) and part.get("type") == "image_url":
                n += 1
    return n
