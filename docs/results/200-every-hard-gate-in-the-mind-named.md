# Results 200: every hard counter, timer, cap and threshold in the mind, named with the pressure it should be (gx10-2)

Brief: `docs/tasks/200-every-hard-gate-in-the-mind-named.md` (the planning
session, 2026-10-16), from Ryan's RYAN-DECISIONS 81 and 83. A **read**: no code
changed. Box: gx10-2.

**Serves `docs/architecture/personality.md` sections 3.4, 3.5, 4.1 and 5.2.**
**No audit row moved here** — the brief reserves that for the build that
follows, and this file's job is to tell the planning session what 4.1 should
say. Two rows it names are DATED and the corrections are in section 3.

Census artefact: `bench/200/census-2026-10-16.txt`, produced by
`bench/200/census.py` (sites by AST, values by import, denominators printed
first). Counts and constant names only; no curiosity subject, pass output or
word of his appears here or in the artefact.

## 1. The headline

**The mechanism Ryan is asking for already exists, is wired, and is in
production — for SPEECH. The inner life was built beside it rather than under
it.** Nothing in this read is a judgement about that: each gate was its
brief's shape at the time, and the gate itself only became reachable in the
last fortnight.

```
drive = max(0, value + pressure - dampers)          mind/gate.py:326-336
act_p = act_mult x (1 + gains) x max(0, drive)      mind/gate.py:339-347
benefit = act_p x welcome   >   intrude = cost x penalty x (1 - welcome)
                                                    moment.py:2998-3012
```

with, read by import today:

| term | value | site |
|---|---|---|
| `ACT_BID` (an "act" suggestion's value) | 16.0 | `gate.py:47` |
| `W_QUIET` (quiet hours) | 22.0 | `gate.py` |
| `W_RESTING` (rest depth) | 22.0 | |
| `W_TOLD_SILENT` (told to hush) | 26.0 | |
| `W_RECENCY` | 40.0 | |
| `W_CONVERSING` (a live conversation) | 20.0 | |
| `RUNG_COST` | 0 / 1 / 3 / 5 / 8 / 14 | `moment.py:2883` |
| pressure: rate, half-life, floor, cap | 0.02/s, 300 s, 0.05, 20.0 | `candidates.py` |
| pressure steady state | 8.656 | computed, `candidates.py:92` |

**Quiet hours is already a DAMPER in that formula, and the arithmetic answers
Ryan's question exactly.** `W_QUIET` is 22.0 against a threshold whose "act"
bid is 16.0, and pressure is capped at 20.0 — so at night a want needs a value
above ~18 before anything clears, which no current producer reaches. *"I don't
want it active while sleeping"* is met **without a door**, by a weight that a
sufficiently starved need could in principle still overcome. That is the
gradient he asked for, and it is already built.

## 2. The census

```
51 file(s) scanned, 1242 upper-case module-level assignments, 626 numeric
   door 59 | budget 61 | pace 216 | unclassified 290
```

The 290 unclassified are reported as `?` rather than binned — weights, ratios,
widths and ids that a name cannot place. The gating subset the brief names is
below; the full table is the artefact.

### 2a. The inner life: FIVE hard gates, not the three the brief names

| site | constant | value | kind | read by |
|---|---|---|---|---|
| `inner_life.py:152` | `QUIET_FLOOR` | 0.6 | **door** | `:366` |
| `inner_life.py:153` | `QUIET_MIN_GAP_S` | 1800.0 | **door** (wearing a pace's name) | `:367-368` |
| `inner_life.py:144` | `PASSES_PER_HOUR` | 6 | **budget** | `:618` |
| `inner_life.py:146` | `IDEAS_PER_DAY` | 8 | **budget** | `:630` |
| `inner_life.py:136` | `MIN_SINCE_HIS_TURN_S` | 120.0 | **door** | `:927` |

and a sixth, one layer down and the most consequential:

| `drives.py:148-149` | `restless_level` returns **0.0** in quiet hours, and with no anchor | **door inside a need** |

That last one is why 4.1 cannot be fixed only in `inner_life.py`. The need
itself is zeroed at night rather than damped, so the quantity the gate would
read is destroyed before any formula sees it. **A damper subtracts; this
multiplies by zero.**

### 2b. The social layer's own gates, for contrast

`REFRACTORY_S` is 60.0 s per rung (`moment.py:2889`) and is read **by query
over `social.act` rows, not from a counter this process holds** — a restart
must not forget them. That is the right shape for a pace even in a world with
no counters: it is a fact about the world, re-derived, not a tally carried.

### 2c. The faculties and curiosity

| | value | kind |
|---|---|---|
| `loom.ARM_TTL_S` / `LIVED_S` | 432000.0 (5 d) | pace |
| `reverie.ARM_TTL_S` | 172800.0 (2 d) | pace |
| curiosity `EPHEMERAL_CAP` / `REFLECTIVE_CAP` / `ACTIVE_CAP` | 10 / 10 / 8 | **budget** |
| curiosity `PRESSURE_FLOOR_VALUE` | 0.05 | door |

## 3. TWO PREMISES IN THE BRIEF ARE DATED, AND BOTH MATTER

### 3a. `pressure=0.0` is no longer the literal — 139.2 wired it

The brief and audit row **3.4 ("inert")** say the one production `drive_net`
call passes a literal `0.0`. It does not. `moment.py:2971-2979`:

```python
#: **TASK 139.2: THIS WAS THE LITERAL `0.0`.**
key = pressure_key(candidate)
pressure = self._moment.pressure_of(key, now=now)
drive = gate_math.drive_net(bid_value=value, pressure=pressure, ...)
```

And it is **accrued in production**, not merely read: `moment.py:3056-3057`
calls `self._moment.press(key, now=now)` when `decision["why"] == "cost"` —
design 3.4's rule that wants refused for cost accumulate, and deliberately not
on a damper refusal ("accumulating through them would be integrating the
robot's constraints rather than its own wanting") nor on `posterior` ("no
drive at all is not a want held back, it is no want").

**So the pressure mechanism is live.** Audit row 3.4 needs its date and its
verb changed; the planning session owns that prose.

### 3b. `MomentTask` IS constructed

139.1 recorded that nothing builds it. `app.py:2612` does, behind
`BRAIN_SOCIAL_MOMENT`, and `:2575` already carries the correction. The read
that found it dated was itself dated.

**Both corrections point the same way**: the design Ryan is asking after is
further along than the record says, and 200's build briefs should start from
what exists rather than from the audit's description of it.

## 4. The pressure form, gate by gate

For each hard gate: the quantity that should rise, what damps it, and whether
3.5's formula already has the term.

| gate today | rises with | damped by | formula has it? |
|---|---|---|---|
| `QUIET_FLOOR 0.6` | the stimulation need starving (time since engagement) | `W_QUIET`, `W_RESTING` | **yes** — it is `value` |
| `QUIET_MIN_GAP_S 1800` | — | `W_RECENCY` 40.0 | **yes** — recency is a damper, not a door |
| `PASSES_PER_HOUR 6` | — | the **cost** term + the need's discharge after a pass | **yes** — `RUNG_COST`'s analogue |
| `IDEAS_PER_DAY 8` | — | cost, and the agenda's own shelf life | **yes** |
| `MIN_SINCE_HIS_TURN_S 120` | — | `W_CONVERSING` 20.0 | **yes** |
| `restless_level → 0.0` at night | — | `W_QUIET` 22.0 | **yes, and this is the one that must change shape**: a need zeroed is not a need damped |

**Every one of the inner life's five doors has a term waiting for it.** None
needs a new mechanism; four need deleting and one — the quiet-hours zero —
needs moving from the need into the damper where its sibling already lives.

Where the formula cannot express something, decision 13 applies ("prefers
gradients; a hard door needs Ryan's word"). I found **one** candidate:
`MIN_SINCE_HIS_TURN_S`, if the intent is "never interrupt within 2 minutes of
his voice" as a safety property rather than a preference. As a preference
`W_CONVERSING` already covers it. That is a question for him, not for a brief.

## 5. The inner life as a `mull` candidate

Under the same gate as speech:

* **value** — the stimulation need's level (`restless`, damped not zeroed at
  night), plus the pressure each event adds: a conversation ending, a briefing
  arriving, a curiosity touched. Today those events are *triggers*; as
  pressure they would **accumulate** rather than fire once and vanish, which
  is 3.4's rule and the difference Ryan is pointing at.
* **cost** — a model call's engine time against his turns' latency. Measured:
  a describe costs 3.17 s of engine time and a turn landing inside one pays
  about **+1,230 ms TTFT** (results 106); an inner-life pass's own median was
  **13.3 s** (results 181). A `mull` rung priced between rung 4 (8.0) and rung
  5 (14.0) is the honest range, and the planning session should set it from
  those two numbers rather than from a round one.
* **dampers** — exactly the five that exist.
* **what replaces the cap**: the cost term plus the need's **discharge** after
  a pass. Six-per-hour is a tally; a need that discharges when fed is a
  gradient, and it self-limits without counting.
* **what replaces the 1800 s gap**: `W_RECENCY` 40.0, already the largest
  damper in the table.
* **198's class**: a refused engine call must discharge **nothing**. All 24 of
  the inner life's ERROR passes sat inside four receipt windows — six per
  window, the whole budget — and under a counter those are spent. Under
  pressure they are not: the need stays starved because nothing fed it. That
  is the strongest single argument in this read for the change, and it is an
  argument from a fault that already happened.

## 6. A correction to my own 192 reading

Results 192 §1f and the 4.1 row say `last_pass_at`'s repair is **LATENT**, on
gx10-1's reading of `restless` peaking 0.2058 against the 0.6 floor.

Measured here: `restless_level` ramps over
`RESTLESS_AFTER_MIN` 75 → `RESTLESS_FULL_MIN` 210 minutes, so **0.6 needs 156
minutes** of disengagement outside quiet hours, and 0.2058 is **102.8
minutes**. The floor is **reachable**, about two and a half hours of a waking
day with no engagement. "Latent" is right about that window and wrong as a
property: the correct statement is *not yet reached*, not *cannot be reached*.
Corrected in 192 and in the 4.1 row by this landing.

## 7. The build briefs this implies, in order

1. **The quiet-hours zero becomes a damper** (`drives.restless_level`). It is
   the one gate that destroys the quantity rather than opposing it, so every
   later step reads a real need only after this. Small, and it changes live
   behaviour — it belongs to gx10-1's publish.
2. **`mull` as a candidate kind** under the existing gate, with its rung cost
   set from results 106 and 181, and the five dampers unchanged.
3. **The inner life's four remaining doors removed** once (2) is live, each
   with the term that replaces it named in the commit.
4. **A discharge for the stimulation need** on a completed pass, and
   explicitly **not** on a refused one (198's class).
5. **Not a brief**: `MIN_SINCE_HIS_TURN_S` as a safety door is Ryan's call.

Nothing above should be built before the planning session rewrites 4.1 and
puts the design to him, which is what this read is for.
