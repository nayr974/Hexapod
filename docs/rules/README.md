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

Still to extract when their phases start: perception (6.3), the mind's
engines (6.4), the body app's motion voices and filler cadence (6.6).

A constant marked "reason not recorded" has no comment or commit body
explaining it; treat its value as a starting point, not a finding.
