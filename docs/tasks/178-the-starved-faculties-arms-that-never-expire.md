# Task 178: loom and reverie are starved by arms that never expire (gx10-2, after 177)

Box: gx10-2 (`mind/` is code it builds; no live unit on gx10-2 imports it).
gx10-1 publishes at its next gated brain restart. Results:
`docs/results/178-the-starved-faculties-arms-that-never-expire.md`. Author: the
planning session, 2026-10-14, from gx10-1's decision-71 read (results 173
sections 8 and 9, d8a19193). **Serves `docs/architecture/personality.md`
section 4.3** (the reflective faculties); its audit row is the `4.3 | loom,
reverie | LIVE | starved: ...` row, which this task moves to LIVE with the
measurement of the first fresh thought.

## The fault (read in the hour this brief was written)

- `loom.py:167`: a pass refuses when `len(residents.live_arms(store,
  spec.prefix, now)) >= spec.arm_cap` (4 for loom, 3 for reverie). Right: the
  cap is RRRobot's ("26 arms went straight to archived", `REFLECTIVE_CAP`).
- `loom.py:202-211`: the arm is written through `residents.arm_curiosity(...)`
  WITHOUT `expires_in_s`, which the writer accepts (`residents.py:371`,
  `expires_in_s: float | None = None`) and preoccupation passes
  (`preoccupation.py:523`, `expires_in_s=ARM_TTL_S`). So a loom or reverie arm
  carries no `expires_at` and is freed only by `DURABLE_ABANDON_S` (30 days
  untouched) or by being voiced, and nothing voices it today: the agenda is
  its only consumer and the agenda is collected only behind the speech knob.
- Measured (gx10-1, 2026-10-14): 4 of 4 and 3 of 3 arms held since
  2026-10-02; every pass since returns `nothing to work on`; four and three
  thoughts per thirty days by construction. Not an outage, and not the
  retirement of the inner voice (that was 2026-10-12, ten days later).
- In RRRobot an arm was consumed when a realisation was VOICED (the writeback
  drain), so the cap turned over by speech; here speech is gated, so the cap
  needs a shelf life to turn over at all.

## Steps

1. **An arm carries a shelf life.** Loom and reverie pass `expires_in_s` from
   a per-faculty constant with its reason (preoccupation's `ARM_TTL_S` is
   172,800 s; choose per faculty and say why in the comment; a realisation
   about a pattern in the lived record goes stale slower than a wish). An
   expired arm is what `live_arms` already excludes, so the cap turns over.
2. **An expired arm is recorded, not vanished.** The pass that frees an
   expired arm writes its row with `expired: n` (counts), so the audit can
   read how many thoughts expired unspoken against how many were voiced; the
   key is declared in BOTH `row_keys` modules in one commit.
3. **Fixtures by calling the writer**: a pass that arms four, the clock
   advanced past the shelf life, the next pass arming a fifth (reverse-apply:
   the fifth pass returns `nothing to work on` for ever, the defect); an arm
   voiced before expiry still frees by the existing path; preoccupation's
   behaviour unchanged (its own expiry test still green).
4. **The nightly halves** (`loom.nightly` / reverie's) count expired arms in
   their summary beside `live_arms` (`loom.py:318-322`).
5. **Receipt and hand-off.** Four gates on gx10-2 (replays skipped by count);
   receipt announced to gx10-1; gx10-1 publishes at its next gated brain
   restart and reads the first fresh loom pass after the arms' shelf life
   elapses (a clock, not him), moving the audit row with the figure.

## Out of scope

- Who CONSUMES a loom or reverie arm while speech is gated (the agenda behind
  the speech knob; the inner life of section 4.1): RYAN-DECISIONS 71.
- The cap's value.

## Acceptance

- Results 178 with the reverse-apply reading, the two faculties' constants and
  reasons, the declared key, the nightly count; the audit row moved by gx10-1
  at the publish.
- Report once at done.
