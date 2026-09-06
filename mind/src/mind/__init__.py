"""mind: the personality engines as a library.

`REWRITE-PLAN.md` section 4 places this package at the repository top level;
6.4's first re-derive says what it is: "A library, not scripts. Each engine is
a module with `tick(store, now)` and, where it has one, `nightly(store,
digest)`. No argv parsing, no `/usr/bin/python3` fan-out, no symlinked
workspace, no CLIs on the model's PATH."

Task 14 Part A is the affect half:

| module | what it decides | state rows | ledger source |
|---|---|---|---|
| `mood` | core affect, episodes, stance, label | `mind.mood` | `mood` |
| `soma` | the five vitals and their beats | `mind.soma`, reads `mind.robot_intent` | `soma` |
| `drives` | three levels, no state of its own | -- | -- |
| `taste` | likes/dislikes, confidence-gated | `mind.taste`, `mind.taste_verdicts` | `taste` |
| `route` | pressure, dampers, gates | `mind.route`, `mind.route_intents_durable` | `intent` |
| `rhythm` | the baseline and the null | `mind.rhythm_baseline`, `mind.rhythm_now` | `rhythm` |

`taste`, `rhythm` and `intent` are the three values migration 0007 adds to
`ledger.source`; `mood` and `soma` were declared by 0005 and are written for
the first time here.

Every engine takes `now` as epoch seconds so a test's clock is a number, and
takes the store as a `StoreLike` -- the contract's four methods as a Protocol
-- so this package depends on nothing (`mind/pyproject.toml`).
"""

from . import common, drives, mood, rhythm, route, soma, taste, vitals

__version__ = "0.0.0"

#: The engines, in the order `docs/rules/mind-affect.md` presents them.
ENGINES = (mood, soma, drives, taste, route, rhythm)

__all__ = ["ENGINES", "common", "drives", "mood", "rhythm", "route", "soma", "taste", "vitals"]
