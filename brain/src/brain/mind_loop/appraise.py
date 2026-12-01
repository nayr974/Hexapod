"""The appraiser: the prompt, the JSON output contract, and the one call.

`mind-inner-voice.md` section 3. The prompt is `prompts/appraiser.md`, which is
`inner_voice_prompt.txt` and `inner_voice_prompt_v3.txt` concatenated with two
newlines exactly as `model:170-179` concatenates them at load; D1's second
option ("ship them as one file") is the one taken, and `prompts/PROVENANCE.md`
carries both source hashes so the join is checkable.

**The call.** `complete_json` on Tier A at priority 1, `deadline_s` 10 s
(`model:158`, "short -> non-blocking"), `max_tokens` 90 (`model:135`),
temperature 0.3 (`model:134-135`, reason not recorded). The plan's 6.4 puts the
appraiser on Tier B; task 14's brief puts it on Tier A at priority 1, and Tier A
is what this box has warmed and measured, so Tier A is the default and
`AppraiserConfig.tier` is the knob.

**The contract, and D7.** In RRRobot only `salience`, `drive` and `suggest` are
required by the code; the prompt requires five (`model:594-646` against
`prompt.txt:6-7`). D7: "with a structured-output gateway the rewrite can
require all five ... but the prompt text must change with it". The prompt text
is carried verbatim, so this module does both halves honestly:

* the **schema** sent to the engine requires the prompt's five and declares the
  four optional ones nullable, flat, with `additionalProperties: false` -- the
  flat-only rule of `model:65-76` survives as a schema constraint rather than
  as a non-greedy regex, which is the whole point of `complete_json`;
* `validate` is still the **code's** contract: a missing or unusable
  `salience`, `drive` or `suggest` rejects the whole appraisal, `impulse` may be
  empty, and `addressed` defaults to False. A model that ignores the schema
  therefore cannot get a malformed appraisal past this function.

**A tick that cannot appraise still writes a status row** (`IV:2714-2736`,
W3 2026-06-13: "DON'T go dark"). `unreachable()` is that synthetic verdict.
"""

from __future__ import annotations

import logging
import pathlib
import time
from dataclasses import dataclass, field
from typing import Any

from mind.common import as_float, as_int, clamp, truncate

from ..gateway import AmbientAborted, JsonRequest
from ..turn import sampling as _sampling

log = logging.getLogger("brain.mind_loop.appraise")

#: `model:31-32`, verbatim. Membership is exact; there is no coercion.
VALID_DRIVE = ("social", "curiosity", "care", "play", "restless", "calm")
VALID_SUGGEST = ("hold", "feel", "note", "act")

#: `model:643`, `model:613`, `model:621-629`, `model:635-642`.
IMPULSE_CHARS = 120
GIST_CHARS = 60
INSTANTIATES_CHARS = 120
#: `IV:1838`: the consumer admits a `felt_unnamed` at 0.8 and above.
FELT_ADMIT_CONF = 0.8

#: `model:135`, `model:134-135`, `model:158`.
MAX_TOKENS = 90
#: BRIEF 721: sampled as JUDGING (`turn/sampling.py`, `TABLE`); no temperature of its own.
TIMEOUT_S = 10.0

#: `model:598-599`, verbatim.
USER_SUFFIX = "\n\nRespond with ONLY the JSON."

PROMPT_FILE = "appraiser.md"

LEDGER_SOURCE = "appraiser"
WRITER = "brain.mind_loop"
STATE = "mind.appraisal"

#: `model:65-76`: "flat object only; nested objects forbidden". Expressed as a
#: schema now instead of as the brace-matching regex that enforced it.
#:
#: `required` is the PROMPT's five and not all nine, and that is a measured
#: decision, not a stylistic one. Requiring the four optional fields makes
#: guided decoding fill them on every tick: measured live on Tier A
#: (`bench/14/partC/02-schema-shape.txt`) the nine-field form took **8.1 s**
#: against **3.9 s** for the five-field form on the same brief, and it invented
#: a `felt_unnamed_gist` at conf 0.85 and an `instantiates_id` for an empty
#: Sunday afternoon -- fields the prompt calls "RARE, OPTIONAL -- omit it
#: almost always" (`prompt.txt:9`) and whose consumer admits at 0.8
#: (`IV:1838`), so every tick would have admitted a moment. Optional in the
#: schema is what makes them rare in the output.
SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["salience", "drive", "impulse", "suggest", "addressed"],
    "properties": {
        "salience": {"type": "integer", "minimum": 0, "maximum": 10},
        "drive": {"type": "string", "enum": list(VALID_DRIVE)},
        "impulse": {"type": "string"},
        "suggest": {"type": "string", "enum": list(VALID_SUGGEST)},
        "addressed": {"type": "boolean"},
        "felt_unnamed_gist": {"type": "string"},
        "felt_unnamed_conf": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        "instantiates_id": {"type": "string"},
        "instantiates_conf": {"type": "number", "minimum": 0.0, "maximum": 1.0},
    },
}


class ContractError(ValueError):
    """The appraisal did not satisfy `model:594-646`. Never raised at a caller;
    `validate` returns None and the tier is `hold` (`model:595`)."""


@dataclass(frozen=True)
class AppraiserConfig:
    tier: str = "a"
    priority: int = 1
    timeout_s: float = TIMEOUT_S
    max_tokens: int = MAX_TOKENS
    prompts_root: str = "prompts"


@dataclass
class Appraisal:
    """One validated verdict, plus what the call cost."""

    salience: int
    drive: str
    suggest: str
    impulse: str = ""
    addressed: bool = False
    felt_unnamed_gist: str | None = None
    felt_unnamed_conf: float | None = None
    instantiates_id: str | None = None
    instantiates_conf: float | None = None
    latency_ms: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "salience": self.salience,
            "drive": self.drive,
            "suggest": self.suggest,
            "impulse": self.impulse,
            "addressed": self.addressed,
            "felt_unnamed_gist": self.felt_unnamed_gist,
            "felt_unnamed_conf": self.felt_unnamed_conf,
            "instantiates_id": self.instantiates_id,
            "instantiates_conf": self.instantiates_conf,
            "_latency_ms": self.latency_ms,
        }


def load_prompt(root: str | pathlib.Path = "prompts") -> str:
    """The system prompt. A missing file is fatal to the job, not to the brain."""
    path = pathlib.Path(root).expanduser() / PROMPT_FILE
    return path.read_text(encoding="utf-8")


def validate(obj: Any, *, kinds: tuple[str, ...] = ()) -> Appraisal | None:
    """`model:594-646`, in the source's order. None means "reject; tier hold".

    ``kinds`` is this tick's KINDS candidate set: "the orchestrator rejects any
    id not in this tick's candidate set" (`IV:1899-1903`).
    """
    if not isinstance(obj, dict):
        return None
    if obj.get("salience") is None:
        # `model:607-610`: "None -> whole appraisal rejected".
        return None
    try:
        salience = int(as_int(obj.get("salience"), -1))
    except (TypeError, ValueError):
        return None
    if salience < 0:
        return None
    salience = int(clamp(salience, 0, 10))
    drive = obj.get("drive")
    suggest = obj.get("suggest")
    if drive not in VALID_DRIVE or suggest not in VALID_SUGGEST:
        return None

    gist = obj.get("felt_unnamed_gist")
    conf = obj.get("felt_unnamed_conf")
    felt_gist: str | None = None
    felt_conf: float | None = None
    if isinstance(gist, str) and gist.strip() and conf is not None:
        value = as_float(conf, -1.0)
        if 0.0 <= value <= 1.0:
            # `model:621-629`: the gist is kept ONLY with a valid confidence.
            felt_gist = truncate(gist.strip(), GIST_CHARS)
            felt_conf = round(value, 2)

    inst_id = obj.get("instantiates_id")
    inst_conf = obj.get("instantiates_conf")
    kind_id: str | None = None
    kind_conf: float | None = None
    if isinstance(inst_id, str) and inst_id.strip() and inst_conf is not None:
        value = as_float(inst_conf, -1.0)
        if 0.0 <= value <= 1.0 and (not kinds or inst_id.strip() in kinds):
            kind_id = truncate(inst_id.strip(), INSTANTIATES_CHARS)
            kind_conf = round(value, 2)

    return Appraisal(
        salience=salience,
        drive=str(drive),
        suggest=str(suggest),
        impulse=truncate(str(obj.get("impulse") or "").strip(), IMPULSE_CHARS),
        addressed=bool(obj.get("addressed")),
        felt_unnamed_gist=felt_gist,
        felt_unnamed_conf=felt_conf,
        instantiates_id=kind_id,
        instantiates_conf=kind_conf,
        raw=dict(obj),
    )


def unreachable(why: str = "appraiser unreachable") -> Appraisal:
    """`IV:2714-2736`: the synthetic verdict a failed call still writes.

    Salience 0, drive calm, `suggest: hold`, and the impulse text verbatim.
    "The IV_ALIVE heartbeat keeps ticking, which masks a frozen status."
    """
    return Appraisal(
        salience=0,
        drive="calm",
        suggest="hold",
        impulse="(appraiser unreachable — holding)",
        raw={"why": why},
    )


async def appraise(
    gateway: Any,
    brief: str,
    *,
    prompt: str,
    config: AppraiserConfig | None = None,
    kinds: tuple[str, ...] = (),
) -> tuple[Appraisal | None, dict[str, Any]]:
    """One appraisal. Returns `(appraisal | None, telemetry)`; never raises.

    `None` is the contract failure or the transport failure -- both end as
    tier `hold` (`model:595`, `602-615`) -- and the caller writes a status row
    either way.
    """
    cfg = config or AppraiserConfig()
    started = time.monotonic()
    telemetry: dict[str, Any] = {
        "tier": cfg.tier,
        "priority": cfg.priority,
        "timeout_s": cfg.timeout_s,
        "max_tokens": cfg.max_tokens,
    }
    try:
        reply = await gateway.complete_json(
            JsonRequest(
                tier=cfg.tier,
                priority=cfg.priority,
                deadline_s=cfg.timeout_s,
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": brief + USER_SUFFIX},
                ],
                schema=SCHEMA,
                schema_name="appraisal",
                max_tokens=cfg.max_tokens,
                **_sampling.request_kwargs(_sampling.JUDGING),
                tags={"consumer": "appraiser"},
            )
        )
    except AmbientAborted as exc:
        # Task 14 Part F.6: a person spoke while this call was in flight and
        # the turn path took the engine slot back. Not a failure and not a
        # transport error -- there is nothing to write a `hold` row about, and
        # the tick simply did not happen. The job re-arms at its own cadence
        # once the reply is over, which is the whole of "the job retries after
        # the reply" for a consumer that fires every ten seconds.
        telemetry.update(
            {
                "ok": False,
                "aborted": True,
                "error": f"{type(exc).__name__}: {exc}",
                "latency_ms": int((time.monotonic() - started) * 1000),
            }
        )
        log.info("appraiser: the call was %s (%s)", AmbientAborted.REASON, exc)
        return None, telemetry
    except Exception as exc:  # noqa: BLE001 - "any ... transport error -> None"
        telemetry.update(
            {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "latency_ms": int((time.monotonic() - started) * 1000),
            }
        )
        log.info("appraiser: call failed (%s)", telemetry["error"])
        return None, telemetry
    latency_ms = int((time.monotonic() - started) * 1000)
    telemetry["latency_ms"] = latency_ms
    appraisal = validate(reply, kinds=kinds)
    if appraisal is None:
        telemetry.update({"ok": False, "error": "contract", "reply": reply})
        log.info("appraiser: reply failed the contract: %s", reply)
        return None, telemetry
    appraisal.latency_ms = latency_ms
    telemetry["ok"] = True
    return appraisal, telemetry


__all__ = [
    "FELT_ADMIT_CONF",
    "MAX_TOKENS",
    "PROMPT_FILE",
    "SCHEMA",
    "TIMEOUT_S",
    "USER_SUFFIX",
    "VALID_DRIVE",
    "VALID_SUGGEST",
    "Appraisal",
    "AppraiserConfig",
    "ContractError",
    "appraise",
    "load_prompt",
    "unreachable",
]
