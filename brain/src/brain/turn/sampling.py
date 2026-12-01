"""The voice turn's sampling parameters, task 94 Part A.

**2026-11-30: the env knobs are the BOOT DEFAULT.** The console sets four of
these fields live (`CONSOLE_KNOBS`, at the end of this module, and
`brain/console/turn_sampling.py`); a set console field overrides its env
value on the next run, and null clears it back. The history below is task
94's and describes the env knobs alone.

**Today the voice turn sends none of them.** `gateway._body` forwards
`temperature` only when the request sets one, and until this module there was
no `top_p`, `top_k`, `min_p`, `presence_penalty` or `seed` field on any
request in the tree (verified 2026-09-24 by grep over `brain/src/brain`: the
only `temperature=` setters are the history summariser at `app.py:3534`, the
appraiser, the reflective jobs, the gates, the residents and the enrolment
wake, all of them off the voice path). So every reply Ryan hears is decoded at
whatever the served checkpoint's `generation_config.json` supplies, under
vLLM's default `--generation-config auto` -- read on this box at
`~/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/
snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd-fp8engram/generation_config.json`
(since 435 the served snapshot; the file is the NVFP4 snapshot's own, by inode)::

    "do_sample": true, "temperature": 1.0, "top_k": 20, "top_p": 0.95,
    "min_p": null, "repetition_penalty": null

Those are the model card's **thinking-mode** values, and this brain runs with
thinking OFF (`BRAIN_THINKING=0`, read from the live child's environ,
2026-09-24). The card's non-thinking recommendation is `temperature=0.7,
top_p=0.80, top_k=20, presence_penalty=1.5` -- recorded in this repo at
`bench/01/vllm/scoping.md:201-202` when the model was first scoped, and again
in `docs/tasks/drafts/reply-style-investigation.md` section 2.1 with the card's
own warning that "using a higher value [of presence_penalty] may occasionally
result in language mixing".

**Every field here defaults to None and None sends nothing.** With the knobs
unset, `as_request_kwargs()` is empty, the two voice-turn constructions in
`turn/engine.py` pass nothing extra, and the serialised request body is
byte-for-byte what it was before this module existed. That is load-bearing and
not a nicety: task 94 Part B's bench uses today's body as its control arm, so a
default that moved a single byte would invalidate the control before the first
request. `tests/test_turn_sampling_body.py` asserts it in both directions --
unset is byte-identical, set carries each field -- over the whole sequence
(knob -> config -> request -> serialised body) rather than over any one
predicate of it.

Per-request and on the turn path only, deliberately. An engine-wide
`--override-generation-config` would put a presence penalty under every
JSON-schema call, the describe and the gates too, and "the recipe's argv is the
recipe's" (CLAUDE.md).

**Junk is None, not a crash.** `app._int_or_none`'s doctrine: a typo in the env
file must leave the brain asking the engine the way it asked yesterday, not
refusing to start and not silently decoding differently.
"""

from __future__ import annotations

import logging
import math
import os
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from typing import Any

log = logging.getLogger("brain.turn.sampling")

#: The knob for each field, in the order `_body` writes them. The pairing lives
#: here once so a reader and a writer share the name rather than two strings
#: (CLAUDE.md, the `pcm_sec`/`pcm_seconds` rule).
KNOBS: dict[str, str] = {
    "temperature": "BRAIN_TURN_TEMPERATURE",
    "top_p": "BRAIN_TURN_TOP_P",
    "top_k": "BRAIN_TURN_TOP_K",
    "min_p": "BRAIN_TURN_MIN_P",
    "presence_penalty": "BRAIN_TURN_PRESENCE_PENALTY",
    "seed": "BRAIN_TURN_SEED",
}

#: The card's non-thinking values, for a reader of the log line and for the
#: bench's arm B. NOT a default: nothing reads this to fill a field.
CARD_NON_THINKING: dict[str, float] = {
    "temperature": 0.7, "top_p": 0.80, "top_k": 20, "min_p": 0.0,
    "presence_penalty": 1.5,
}


def _opt_float(value: str | None, knob: str) -> float | None:
    if value is None or not value.strip():
        return None
    try:
        return float(value.strip())
    except ValueError:
        log.warning("ignoring a non-numeric %s=%r; the turn sends no %s",
                    knob, value, knob)
        return None


def _opt_int(value: str | None, knob: str) -> int | None:
    if value is None or not value.strip():
        return None
    try:
        return int(value.strip())
    except ValueError:
        log.warning("ignoring a non-integer %s=%r; the turn sends no %s",
                    knob, value, knob)
        return None


@dataclass(frozen=True, slots=True)
class TurnSampling:
    """Six optional fields. All None -- the default -- is today's body."""

    temperature: float | None = None
    top_p: float | None = None
    top_k: int | None = None
    min_p: float | None = None
    presence_penalty: float | None = None
    seed: int | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> TurnSampling:
        get = (os.environ if env is None else env).get
        return cls(
            temperature=_opt_float(get(KNOBS["temperature"]), KNOBS["temperature"]),
            top_p=_opt_float(get(KNOBS["top_p"]), KNOBS["top_p"]),
            top_k=_opt_int(get(KNOBS["top_k"]), KNOBS["top_k"]),
            min_p=_opt_float(get(KNOBS["min_p"]), KNOBS["min_p"]),
            presence_penalty=_opt_float(
                get(KNOBS["presence_penalty"]), KNOBS["presence_penalty"]),
            seed=_opt_int(get(KNOBS["seed"]), KNOBS["seed"]),
        )

    def as_request_kwargs(self) -> dict[str, Any]:
        """The fields that are SET, as `TurnRequest(**kwargs)`.

        Empty when nothing is set, which is what makes the unset body identical
        by construction and not by a matching pair of omissions.
        """
        return {f.name: getattr(self, f.name)
                for f in fields(self) if getattr(self, f.name) is not None}

    def describe(self) -> str:
        """The start-up line. A knob only a restart can move is named at boot
        (CLAUDE.md), and an absent line is not evidence of either state."""
        set_ = self.as_request_kwargs()
        if not set_:
            return ("turn sampling: nothing sent; the engine decodes at the "
                    "checkpoint's generation_config (today's body)")
        return "turn sampling: " + ", ".join(f"{k}={v}" for k, v in set_.items())


# --------------------------------------------------------------------------
# THE CONSOLE'S SETTING (Ryan, 2026-11-30, through planning: "add a setting
# and I can adjust it to experiment"). Four of the six fields above are a
# console setting for the VOICE REPLY. The env knob stays the BOOT DEFAULT:
# a field the console has set overrides it, and a field the console has
# cleared (null) falls back to it. The values live in the `knobs` table,
# store contract rule 3's one write path for runtime tuning, as the four rows
# `CONSOLE_KNOBS` names; `PUT /api/turn/sampling` (and `PUT /api/knobs/{name}`
# for these names) is the only writer. A row is written on the first set and
# its NULL value is "unset", which is why these four are not in the console's
# seeded catalogue: a seeded default would be a value, and the point of the
# row is that it may have none.
#
# WHERE IT APPLIES is exactly where `BRAIN_TURN_*` applied before it: every
# run of the turn engine (`engine._sampling_for`) -- the spoken reply, its
# speculative start, the unprompted lines AND the inner voice's passes, which
# are turns on that same engine. Every other caller (Tier A's look, the taste
# verdict, deep_think; Tier B's judgements) sends its own and reads neither.
# --------------------------------------------------------------------------

#: The console's fields and the `knobs` row each lives in.
CONSOLE_KNOBS: dict[str, str] = {
    "temperature": "turn.temperature",
    "top_p": "turn.top_p",
    "top_k": "turn.top_k",
    "presence_penalty": "turn.presence_penalty",
}

#: The bounds a console value is refused outside, at the API boundary (400).
#: `low_open` marks an exclusive lower bound. temperature: Ryan's 0.1-1.5.
#: top_p: vLLM's own `(0, 1]`. top_k: a whole number of candidates, at least
#: one (vLLM's "disabled" spellings 0 and -1 are what CLEARING is for, here).
#: presence_penalty: vLLM's `[-2, 2]`.
CONSOLE_BOUNDS: dict[str, dict[str, Any]] = {
    "temperature": {"type": "float", "min": 0.1, "max": 1.5, "low_open": False},
    "top_p": {"type": "float", "min": 0.0, "max": 1.0, "low_open": True},
    "top_k": {"type": "int", "min": 1, "max": None, "low_open": False},
    "presence_penalty": {"type": "float", "min": -2.0, "max": 2.0, "low_open": False},
}


def bounds_words(field: str) -> str:
    """`0.1 <= temperature <= 1.5`, as the 400 and the page say it."""
    b = CONSOLE_BOUNDS[field]
    low = f"{b['min']} {'<' if b['low_open'] else '<='} {field}"
    kind = " (a whole number)" if b["type"] == "int" else ""
    return low + (f" <= {b['max']}" if b["max"] is not None else "") + kind


class SamplingValueError(ValueError):
    """A console value outside its field's bounds, or of the wrong type."""

    def __init__(self, field: str, value: Any, why: str) -> None:
        super().__init__(f"{field}={value!r} is refused: {why}; "
                         f"the bounds are {bounds_words(field)}")
        self.field = field
        self.value = value


def check_console_value(field: str, value: Any) -> float | int | None:
    """The typed value, or `SamplingValueError`. None is CLEAR and passes."""
    if field not in CONSOLE_BOUNDS:
        raise KeyError(field)
    if value is None:
        return None
    b = CONSOLE_BOUNDS[field]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SamplingValueError(field, value, "not a number")
    if b["type"] == "int":
        if isinstance(value, float) and not value.is_integer():
            raise SamplingValueError(field, value, "not a whole number")
        typed: float | int = int(value)
    else:
        typed = float(value)
        if not math.isfinite(typed):
            raise SamplingValueError(field, value, "not a finite number")
    low, high = b["min"], b["max"]
    if typed < low or (b["low_open"] and typed == low):
        raise SamplingValueError(field, value, "below the bound")
    if high is not None and typed > high:
        raise SamplingValueError(field, value, "above the bound")
    return typed


def console_from_rows(rows: Mapping[str, Any]) -> dict[str, Any]:
    """`{field: value}` for every console row that holds a value in bounds.

    `rows` is `{knob name: knobs row (or None)}`. A NULL value is unset and
    contributes nothing; a value the bounds now refuse (a row edited by hand)
    is skipped with a warning, so the env default stands rather than a value
    the API would never have accepted.
    """
    out: dict[str, Any] = {}
    for field, name in CONSOLE_KNOBS.items():
        row = rows.get(name)
        raw = None if row is None else row.get("value")
        if raw is None:
            continue
        try:
            out[field] = check_console_value(field, raw)
        except SamplingValueError as exc:
            log.warning("knobs.%s ignored: %s", name, exc)
    return out


def overlay(base: TurnSampling, console: Mapping[str, Any]) -> TurnSampling:
    """`base` (the env default) with each console field that is set on top."""
    set_ = {k: v for k, v in (console or {}).items()
            if k in CONSOLE_KNOBS and v is not None}
    return replace(base, **set_) if set_ else base
