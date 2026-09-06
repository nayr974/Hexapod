"""The inner voice, as scheduler jobs (task 14 Part C).

`REWRITE-PLAN.md` 6.4 splits RRRobot's 3,000-line `inner_voice.py` daemon into
five parts, and this package is those five plus the residents that ran beside
them:

| module | `mind-inner-voice.md` | what it is |
|---|---|---|
| `brief` | 2 | the sections in emitted order, the reorder fence, the brief-key normalisation |
| `appraise` | 3 | the prompt, the JSON contract, one `complete_json` on Tier A |
| `route_effects` | 4 | the bid handed to `mind.route`, and every effect a verdict earns |
| `deliver` | 5 | the proposer turn, the three-row spool, the pick, the delivery turn |
| `residents` | 1.2 | utterance mining, intent extraction, the need lane, the idle push |
| `loop` | 1.1 | the ten scheduler jobs, the lock, and `/health.mind` |

The whole package is gated behind `BRAIN_MIND_LOOP` (`loop.MindConfig`), and
importing it costs nothing: `brain.app` builds a `MindLoop` only when the knob
is on, and every module here fails open on a store read (`mind.common`).
"""

# NOT `appraise` (the function): `brain.mind_loop.appraise` is a module, and
# re-exporting a function of the same name from the package makes
# `import brain.mind_loop.appraise as x` bind the function instead of the
# module (Python binds the attribute, not the module, for a dotted `import
# ... as`). Callers want `from brain.mind_loop.appraise import appraise`.
from .appraise import Appraisal, AppraiserConfig, load_prompt, validate
from .brief import brief_key
from .brief import build as build_brief
from .loop import JOB_SPECS, MindConfig, MindLoop

__all__ = [
    "JOB_SPECS",
    "Appraisal",
    "AppraiserConfig",
    "MindConfig",
    "MindLoop",
    "brief_key",
    "build_brief",
    "load_prompt",
    "validate",
]
