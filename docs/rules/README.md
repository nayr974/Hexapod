# Rules

Behaviour rules and constants extracted from the RRRobot source at commit
fae7481 (2026-07-10), each with its source line, its dated reason where one
was recorded, and a port note: carry verbatim, re-derive, or drop. They are
the tables the rules tests in `tests/rules/` are written from, and the place
a behaviour is changed when Ryan dislikes it (REWRITE-PLAN decision 18).

| document | plan section | rows | discrepancies with the plan |
|---|---|---|---|
| `brain-core.md` | 6.1 | 174 (152 listed, 22 found but unlisted) | 14, resolved inline in 6.1 |
| `voice-gateway.md` | 6.2 | 131 (plus 29 found but unlisted) | 14, resolved inline in 6.2 |
| `tools.md` | 6.1 | 16 tools, 2 carry, 12 re-derive, 2 drop | 9, resolved in task 12 |
| `mind-affect.md` | 6.4 | 164, with the state shapes of every persisted file | 9, resolved inline in 6.4 |
| `mind-inner-voice.md` | 6.4 and 6.1 | 245 (plus 11 found but unlisted), 10 prompt sources mapped to `prompts/` | 12, resolved inline in 6.4 |
| `mind-faculties.md` | 6.4 | 280, the nightly window as a table, the becoming digest field by field | 14, resolved inline in 6.4 |

Perception (6.3) extracted 2026-09-11 into `perception.md` at Phase 4's start. Still to extract when their phases start:, the body app's
motion voices and filler cadence (6.6).

A constant marked "reason not recorded" has no comment or commit body
explaining it; treat its value as a starting point, not a finding.
