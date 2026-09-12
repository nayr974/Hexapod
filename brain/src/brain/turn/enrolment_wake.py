"""Route 2: after a dwell wake, the name is EXTRACTED, not hoped for.

Task 32, 2026-09-12, the second route out of the defect `8d817be` patched by
wording. That commit says its own limit plainly: "the directive now nearly
scripts the model ... D could not be pushed above ~12% with anything less
directive", and fixture D still scored 14/21. The lever route 1 had was the
prompt, and the prompt had run out.

--------------------------------------------------------------------------
WHAT WAS MEASURED FIRST, AND WHAT IT RULED OUT
--------------------------------------------------------------------------

**Forcing the call is not available on this engine.** Tier A
(`qwen3.8-flash-next`, vLLM `0.1.dev20073+g8e685d198`) *validates* a named
function `tool_choice` and does not *enforce* it: a request carrying
`tool_choice {"type": "function", "function": {"name": "enrol_face"}}` came
back `finish_reason "stop"`, `tool_calls None`, content `"\\n\\nParis"`, while
naming a tool absent from `tools` is a 400 -- so the field is parsed and then
ignored. `tool_choice: "required"` returns `finish_reason: "tool_calls"` with
`tool_calls: null` and prose, which the engine already survives
(`engine.py:1960-1979`). Neither is a route.

**Constrained decoding does work.** `response_format: {"type": "json_schema"}`
is honoured, including a `["string", "null"]` union. The schema below, with
thinking OFF, measured **56/56** over seven utterances x 8 repeats at
temperature 0.7 against the live Tier A on 2026-09-12
(`bench/32/route2/01-accuracy.txt`), including the three
that must NOT yield a name ("My brother Ryan is coming over tomorrow ...",
"Are you there?", "Nothing much. Just tired.") and the one that must come back
refused.

**Thinking off is a per-call flag and it really is off.** `_body` sends
`chat_template_kwargs: {"enable_thinking": bool(req.thinking)}` and
`_Header.thinking` already defaults to False. The same extraction, same
schema, same utterance:

    enable_thinking false -> reasoning null, reasoning_tokens 0,
                             completion_tokens 13, finish_reason "stop", 717 ms
    enable_thinking true  -> reasoning_tokens 181,
                             completion_tokens 193, 8.2 s

(`bench/32/route2/00-thinking-off.txt`, both requests printed in full.)

So this runs on **Tier A**, not Tier B: the reason the design offered Tier B
was a brain with no per-call thinking switch, and the brain has one.

--------------------------------------------------------------------------
THE TOKEN CEILING, WHICH IS THE THIRD ONE THIS TASK HAS FOUND
--------------------------------------------------------------------------

`8d817be` found the first (the replay harness's 400, raised to the brain's
512, which was truncating replies mid-narration). The planning session found
the second (**575** completion tokens for a one-field extraction with thinking
ON, and 150 `max_tokens` returning truncated JSON on 30/40 attempts).

The third is this one, and it is small because thinking is off:

| `max_tokens` | unusable (unparseable or truncated) | tokens used |
|---|---|---|
| 512 | 0/21 | max 19 |
| 64 | 0/21 | max 19 |
| 24 | 0/21 | max 19 |
| 16 | 10/21 | -- |
| 12 | 15/21 | -- |

(`bench/32/route2/02-token-ceiling.txt`, seven utterances x 3 repeats.)

`MAX_TOKENS` is **64**, not the 575 figure and not the brain's 512: three and
a half times the largest output observed, an eighth of the reply cap, and a
ceiling costs nothing when it is not reached.

--------------------------------------------------------------------------
WHAT THE EXTRACTION IS NOT SHOWN, AND WHY THAT IS THE POINT
--------------------------------------------------------------------------

It sees the system line below and **one user utterance**. It does not see the
conversation. `8d817be`'s hardest finding was that the defect does not
reproduce from the two transcript turns alone -- it reproduces only with the
full history, in which the model itself said *"I can't re-register a face
myself -- there's no tool for it on me tonight"* (`turns` row 4604 of session
`reachy`, now permanent). A claim like that, replayed as history, is a large
part of what suppresses the call. An extraction that carries no history cannot
be suppressed by it, and that is most of why this route exists.

--------------------------------------------------------------------------
WHAT IT CANNOT DO
--------------------------------------------------------------------------

It cannot enrol anybody by itself. Its whole output is a name, a refusal, or
nothing; the enrolment is `enrol_face`, executed by the engine through the
ordinary registry, under the tool's own guards -- a `faces.json` no older than
1.5 s, and **exactly one** attentive unregistered person in frame. It writes
`state.enrolment.provisional` and never `entities.label`, so the worst thing a
wrong extraction can do is put "probably Rich" in a brain state row that
expires, which is the failure mode `brain/tools/enrolment.py` was built around
and not a new one. Confirming a name is still the model's act, still needs a
second turn, and is still untouched by any of this.
"""

from __future__ import annotations

import dataclasses
import logging
import time
from typing import Any

from ..gateway.types import JsonRequest
from ..tools.enrolment import MAX_NAME, NAME_RE

log = logging.getLogger(__name__)

#: `ledger.source` for the rows this route writes -- the brain's own accounting
#: of its own turn, the same value `brain/tools/enrolment.py` settled on.
LEDGER_SOURCE = "gateway"

#: `tool_calls.writer` for the `enrol_face` call the BRAIN makes. The engine's
#: own writer (`brain.turn`) stays the mark of a call the model asked for, so
#: one column separates the two for anybody reading the table later.
TOOL_WRITER = "brain.turn.enrolment_wake"

#: `response_format.json_schema.name`.
SCHEMA_NAME = "spoken_name"

#: The extraction's whole output. Two fields, both required, nothing else.
#: `["string", "null"]` is accepted by this engine's guided decoding (measured;
#: see the header) and is what makes "no name here" a value rather than a
#: parse failure.
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": {"type": ["string", "null"]},
        "refused": {"type": "boolean"},
    },
    "required": ["name", "refused"],
    "additionalProperties": False,
}

#: Verbatim as measured at 56/56. It is deliberately about the SPEAKER's own
#: name: the utterance that must not enrol anybody -- "My brother Ryan is
#: coming over tomorrow, and his friend Justin is bringing the amplifier" --
#: is full of names, and the only thing that separates it from "I am Ryan" is
#: whose name is being given.
SYSTEM = (
    "Extract the speaker's own name from one line of speech. "
    "`name` is the name they give for THEMSELVES, as they said it, or null. "
    "Null when the line names somebody else, names nobody, or is not an "
    "answer to 'what is your name'. `refused` is true only when they decline "
    "to give it. Nothing else."
)

#: See the header's table. 64, and the observed maximum is 19.
MAX_TOKENS = 64

#: The temperature the 56/56 was measured at. Not lowered to 0 on the way past:
#: 0.7 is the number that has evidence behind it, twice.
TEMPERATURE = 0.7

#: A hard stop, and seven times the p50. Measured twice: standalone, p50 727 ms
#: over 56 calls (`bench/32/route2/01-accuracy.txt`); and INSIDE the real turn,
#: over the 63 extractions the 21-repeat gate made -- min 642, p50 719, p90 960,
#: max 976 ms (`bench/32/gate/route2-n21/`). Both with Tier A simultaneously
#: serving the live brain.
#:
#: **The design asked for well under 300 ms and this is not that.** 13 output
#: tokens of guided JSON is the floor, and this engine decodes them in about
#: 0.7 s. What that buys is 0.7 s of extra silence before the first token of a
#: reply, and only on a turn that follows a wake. Past the deadline the turn
#: goes ahead without an extraction and the wake stays pending -- late is the
#: one thing this must never be, because a person is waiting for the reply.
DEADLINE_S = 5.0

#: The ONE line the main turn's context gains, and the whole of route 2's
#: effect on the model. It is not a directive to call anything: the call has
#: already happened. It tells the model the truth about its own turn and asks
#: for the one thing the tool needs next, which is the name said back so the
#: person can correct it.
SYSTEM_LINE = (
    "You have just registered this face as `{name}`, provisionally; "
    "`enrol_face` has already been called for you on this turn, so do not call "
    "it again now -- confirm the name back to them in your reply."
)


@dataclasses.dataclass(frozen=True)
class Extraction:
    """What one side call decided. Never an exception; `error` says what broke."""

    name: str | None = None
    refused: bool = False
    ms: float = 0.0
    error: str | None = None
    raw: Any = None

    @property
    def ok(self) -> bool:
        return self.error is None

    @property
    def has_name(self) -> bool:
        return bool(self.name)


def clean_name(value: Any) -> str | None:
    """A model-supplied name as `enrol_face` would take it, or None.

    The same `NAME_RE` and `MAX_NAME` the tool applies, applied here too, so a
    "name" the tool would refuse never becomes a call at all. It is not a
    second gate -- the tool's own is still the one that counts -- it is what
    lets the ledger row say "the extraction returned something unusable"
    instead of "the tool refused the arguments".
    """
    if not isinstance(value, str):
        return None
    name = " ".join(value.strip().split())[:MAX_NAME]
    if not name or not NAME_RE.fullmatch(name):
        return None
    return name


async def extract(
    gateway: Any,
    text: str,
    *,
    tier: str = "a",
    priority: int = 0,
    deadline_s: float = DEADLINE_S,
    run_id: str = "",
    session_id: str = "",
) -> Extraction:
    """One schema-constrained side call on `text`. **Never raises.**

    Thinking is off (`thinking=False`, which is also `_Header`'s default and is
    spelled out here because it is a measurement, not an accident). No tools
    are offered -- the request carries no `tools` field at all, so the
    extraction cannot call anything, including the tool the turn is about.
    """
    body = (text or "").strip()
    if not body:
        return Extraction(error="nothing was said")
    request = JsonRequest(
        tier=tier,
        priority=priority,
        deadline_s=deadline_s,
        thinking=False,
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": body}],
        schema=SCHEMA,
        schema_name=SCHEMA_NAME,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
        tags={"consumer": "enrolment_wake", "run_id": run_id, "session": session_id},
    )
    started = time.perf_counter()
    try:
        payload = await gateway.complete_json(request)
    except Exception as exc:  # noqa: BLE001 -- a side call must never cost the turn
        ms = (time.perf_counter() - started) * 1000.0
        log.warning("enrolment wake: the extraction failed", exc_info=True)
        return Extraction(ms=ms, error=f"{type(exc).__name__}: {exc}")
    ms = (time.perf_counter() - started) * 1000.0
    if not isinstance(payload, dict):
        return Extraction(ms=ms, error=f"the extraction returned {type(payload).__name__}",
                          raw=payload)
    refused = bool(payload.get("refused"))
    name = clean_name(payload.get("name"))
    if payload.get("name") and name is None:
        # Guided decoding guarantees the SHAPE, never the content: a "name"
        # that `enrol_face` would refuse is reported as no name, with the row
        # saying which it was.
        return Extraction(refused=refused, ms=ms, raw=payload,
                          error=f"unusable name {payload.get('name')!r}")
    return Extraction(name=name, refused=refused, ms=ms, raw=payload)


__all__ = [
    "DEADLINE_S",
    "LEDGER_SOURCE",
    "MAX_TOKENS",
    "SCHEMA",
    "SCHEMA_NAME",
    "SYSTEM",
    "SYSTEM_LINE",
    "TEMPERATURE",
    "TOOL_WRITER",
    "Extraction",
    "clean_name",
    "extract",
]
