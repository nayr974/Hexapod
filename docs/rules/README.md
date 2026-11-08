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
| `archive/tools-rrrobot-2026-09-06.md` | 6.1 | 16 tools, 2 carry, 12 re-derive, 2 drop (the old app; `tools.md` is now the live registry, brief 401) | 9, resolved in task 12 |
| `mind-affect.md` | 6.4 | 164, with the state shapes of every persisted file | 9, resolved inline in 6.4 |
| `mind-inner-voice.md` | 6.4 and 6.1 | 245 (plus 11 found but unlisted), 10 prompt sources mapped to `prompts/` | 12, resolved inline in 6.4 |
| `mind-faculties.md` | 6.4 | 280, the nightly window as a table, the becoming digest field by field | 14, resolved inline in 6.4 |
| `body-audio.md` | 6.6 | 127 rules + **48 plumbing items**; plus 15 comment-vs-code rows, 8 text-parse sites being replaced, 8 marked inferences, 20 test files | 2 corrections to task 39's brief, inline in sections 6 and 13 |

Perception (6.3) extracted 2026-09-11 into `perception.md` at Phase 4's start. The body app
(6.6) is extracted across three files as Phase 5's slices open them: `body-camera.md` (task 37),
`body-motion.md` (task 38) and `body-audio.md` (task 39).

`pi-daemon.md` (task 40 Part C.2, 2026-09-17) is the one document here that is **not** an
RRRobot extraction. Its source is `reachy_mini` 1.10.0 on the robot's Pi — code this project
does not own, cannot change and cannot test against — and its paths are Pi paths, marked as
such. It is here rather than in `body-motion.md` because nothing in it is retired with the old
app: the `STOPPING` wedge, its `sudo` recovery and the daemon's unauthenticated API apply to
every app this robot will ever run, and `body-motion.md`'s own provenance header binds it to
`~/Repos/RRRobot` at `487a4db`.

**`body-motion.md` section 19 and `body-audio.md` section 19 are `plumbing` sections and a
different kind of table**: five columns — what / the exact call / file:line / why this form and
not the obvious one / what breaks if you use the obvious one. They exist because a rule table
records what code *decides* and why, and has nowhere to put a call that has no reason, only a
consequence. The camera was reimplemented from a rules-only extraction and produced zero frames
on the robot (results 38 C.3 window 1). Read the plumbing section before reimplementing.

A constant marked "reason not recorded" has no comment or commit body
explaining it; treat its value as a starting point, not a finding.
