# Task 200: every hard counter, timer, cap and threshold in the mind, named with the pressure it should be (gx10-2, a read, before 196; after it 196, 197, 199)

Box: gx10-2 (read-only over `brain/src/brain/mind_loop/`, `mind/src/mind/`,
`brain/src/brain/social/` or wherever the moment's gate lives; no code change).
Results: `docs/results/200-every-hard-gate-in-the-mind-named.md`. Author: the
planning session, 2026-10-16. **Serves `docs/architecture/personality.md`
sections 3.4, 3.5, 4.1 and 5.2** (the needs, the pressure, the gate, the inner
life under them); the planning session rewrites 4.1's prose from this read and
moves no audit row until the build that follows.

## Ryan's mandate (RYAN-DECISIONS 81 and 83, 2026-10-16, verbatim)

"I don't want it active while sleeping, but I don't want it only after I talk
to the robot. Per the architecture vision, the robot was supposed to have a
series of needs that have upward and downward pressure, with a gate that
triggers action. Did we not create this?" and "There should be no hard gate on
inner life. Again this was a mandate of the old architecture that was missed.
No hard counters or timers, only triggers and pressure up or down on needs.
Maybe we need a seperate deep dive on this side of the architecture?"

## What the record already says (verify at the sites)

The needs (5.2) and the gate (3.5, `drive = max(0, value + pressure - dampers)`,
dampers: quiet hours, told to hush, rest depth, recency, a live conversation)
exist for the SOCIAL layer; `pressure` is passed as a literal 0.0 at the one
production call (139.1; audit row 3.4 "inert"). The inner life (4.1) was built
beside that gate, not under it: event triggers (`conversation_ended`, `briefing`,
the disabled `scene_change`) plus a restless FLOOR (`QUIET_FLOOR = 0.6`,
`inner_life.py:152`) with a hard GAP (`QUIET_MIN_GAP_S` 1800, `:367-368`) and a
hard CAP (`passes_this_hour`, six, `:585-618`); `restless_level` returns 0.0
outright in quiet hours 23:00-08:00 America/Vancouver; the reflective faculties
run on fixed refractories; curiosity has three fixed budgets (8/10/reflective).
Nothing of this is a judgement about the people who built it: each was the
brief's shape at the time.

## Steps

1. **The census.** Every constant in the mind and the mind loop that is a count,
   a cap, a minimum interval, a cooldown, a refractory, a fixed threshold or a
   schedule, with `file:line` read in the hour, the value, who reads it, and
   which of three kinds it is: (a) a hard DOOR that stops an action outright,
   (b) a pace (a timer that decides WHEN), (c) a budget (a counter that decides
   HOW MANY). Sites by AST, values by import. Include the social gate's own
   constants (`RUNG_COST`, the openness table, cooldowns), the inner life's three,
   curiosity's budgets and decay, the faculties' refractories, the agenda's shelf
   lives and the mood's constants, and say for each whether 3.5's formula
   already has a term for it (a damper, a cost, a gain).
2. **For each, the pressure form.** What quantity would rise (a need starving,
   a topic arriving, a conversation ending, a curiosity touched) and what would
   damp it (rest depth, quiet hours, a live conversation, recency, told to hush)
   so that the same behaviour emerges from `benefit > intrude` with no counter
   and no timer; and where the formula cannot express it, say so (a hard door
   needs Ryan's word, 13: "prefers gradients; a hard door needs Ryan's word").
   Quiet hours and rest depth are DAMPERS in that formula, which is how "not
   while sleeping" is met without a gate.
3. **The inner life specifically.** How a mulling turn would be chosen by the
   same gate as speech: a candidate kind `mull` with a value from the
   stimulation need plus the pressure each event adds, dampers as above, a cost
   in the gate's unit (a model call's engine time against his turns' latency,
   measured in results 106 and 181), performed when it clears; what replaces
   the six-per-hour cap (the cost term and the need's discharge after a pass)
   and the 1800 s gap (recency as a damper, not a door); and how a refused
   engine call (198's class) discharges nothing.
4. **The dead pressure.** `pressure=0.0` at `moment.py`'s one `drive_net` call
   (139.1): what the designed quantity is (`add_pressure`, the 300 s half-life,
   the 0.05 floor, the 20.0 cap) and what wiring it would change for the three
   agenda origins that can never act today (becoming, loom, reverie against
   rung 4's cost).
5. **Counts, not text.** The read quotes constants and sites, never a curiosity
   subject, a pass's output or his words.

## Acceptance

Results 200: the census table (site, value, kind, formula term or none), the
pressure form per row, the inner-life section, and a short list of the build
briefs it implies in dependency order. No code changes. The planning session
rewrites 4.1 from it and puts the design to Ryan before anything is built.
Report once at done.
