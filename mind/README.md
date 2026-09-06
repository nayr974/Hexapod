# mind

The personality engines as a library (`REWRITE-PLAN.md` section 4).

One module per engine, each with `tick(store, now)` and, where the rules give
it one, `nightly(store, digest)` -- a stub raising `common.NotYet` until task
15 builds the nightly window. The specification is `docs/rules/mind-affect.md`
(rules 1-164, the affect half), with `mind-inner-voice.md` and
`mind-faculties.md` for what the loop and the faculties read back.

| module | rules | state rows | ledger source |
|---|---|---|---|
| `mood` | 1-71 | `mind.mood` | `mood` |
| `soma` (+ `vitals`) | 72-96 | `mind.soma`, reads `mind.robot_intent` | `soma` |
| `drives` | 97-106 | none (rule 97: "Owns no state") | none |
| `taste` | 107-125 | `mind.taste`, `mind.taste_verdicts` | `taste` |
| `route` | 126-148 | `mind.route`, `mind.route_intents_durable` | `intent` |
| `rhythm` | 149-164 | `mind.rhythm_baseline`, `mind.rhythm_now` | `rhythm` |
| `common` | 104, 106, 111 | -- | -- |

The package has **no dependencies**: the store arrives as `common.StoreLike`,
the contract's four methods as a Protocol, so `mind` never imports `brain`.
Time is epoch seconds; local-hour rules take a `tz`, defaulting to the brain's
`America/Vancouver`.

Tests: `tests/rules/test_mind_*.py`, table-driven from the rules documents with
a fake clock. Results: `docs/results/14-mind-slice-1.md`.
