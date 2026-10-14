# Task 163: the two robot-written turn paths `turns.source` does not name (gx10-2)

Box: gx10-2 (137 E2 is its task; the three trigger constants live in its
paths). After brief 152. Results: `docs/results/163-the-unlabelled-robot-turns.md`.
Found by gx10-2's question and gx10-1's measurement on 2026-10-13 17:3xZ;
placed here so it is owned, not offered. Author: the planning session.

## Why

`brain/src/brain/turn/engine.py:323-338`'s `_turn_source` returns `social`
for `SOCIAL_TRIGGER`, else `via if via in ("voice","web") else None`. Its
docstring says `source` "is the only column that can say so" about the
robot's own impulse standing where a person's turn goes. It says so for ONE
of the three paths that produce one:

| path | trigger | `source` today |
|---|---|---|
| `mind_loop/presence.py:737` (the presence/wake turn) | presence trigger | NULL |
| `mind_loop/deliver.py:658,681` (the proposer) | proposer trigger | NULL |
| `social/submit.py:199` | `SOCIAL_TRIGGER` | `social` |

Measured by gx10-1 without reading text: 442 NULL-source rows from
2026-09-06T23:34:29Z to 2026-10-13T15:25:45Z, no speaker, a `run_id` and
text on every one, no `speech_outcome`, writer `brain.turn`; 4 today
against 64 voice turns. So NULL is not "predates the column" (CLAUDE.md's
first wording, corrected the same hour): it is every internal path, and it
is identical to "a person on a channel we do not recognise" for every reader
the docstring lists (`context/history.py`'s renderer, `mind_loop/deliver.py`'s
grounding block, the console). 137 E2 named the blast radius in capitals:
the one place a wrong label puts the robot's words in Ryan's mouth. No test
caught it because a classifier whose docstring states it is total was tested
against the path somebody remembered.

## Steps

1. **Label by name, never by widening.** (AMENDED 2026-10-14 05:1xZ on
   gx10-2's read: `deliver.py` builds TWO turns with two triggers,
   `PROPOSER_TRIGGER = "iv_proposal"` at :657 (the robot thinking, read-only,
   admission 40) and `DELIVER_TRIGGER = "iv_proposal_deliver"` at :680 (the
   robot saying a chosen proposal aloud, admission 15), so one `proposer`
   value would be the widening this step forbids; the values are named 1:1
   after their triggers: `presence`, `iv_proposal`, `iv_proposal_deliver`,
   the CHECK becoming NULL plus SEVEN: voice, web, overheard, social,
   presence, iv_proposal, iv_proposal_deliver; 'six' in the first amendment
   was a miscount gx10-1 caught. The source domain and the trigger domain
   share three spellings and differ on the fourth, `social` against
   `proactive`, which results 163 says in words so nobody joins on the wrong
   one.) `_turn_source` returns one value per
   trigger, matched
   on the trigger constants (the design's deliberate choice at
   `submit.py:199`'s neighbouring comment: "a trigger comparison there and
   not a widened `via` tuple"), so a FOURTH internal path appears as a new
   NULL instead of hiding in an existing bucket. The docstring's claim of
   totality becomes true and lists the three.
2. **The CHECK constraint, FIRST.** `turns.source` is constrained
   (`schema.sql:55-56` and migration 0020 at `:68`: `source IS NULL OR
   source IN ('voice','web','overheard','social')`), so the two new values
   raise IntegrityError on the first presence turn after the change, on the
   live robot, until migration 0021 widens it. `turns` is a REBUILD table
   (gx10-2's read): the rebuild copies the LIVE column set, never 0002's
   (`speech_outcome`, `spoken_ms`, `chunks`, `source_proposal_run` and two
   indexes arrived after), and its test drives the rebuild on a database
   holding a row with every such column filled and asserts the VALUES back
   (the 137 rule). ORDER: the migration, then the labels, then the readers;
   a label before the constraint is a lie waiting.
3. **Backfill is NOT taken.** The 442 historical NULLs stay NULL: the
   trigger is not on the row, so relabelling them would be a guess, and a
   reader that wants them treats NULL as "an internal path before 163".
   Say so in the results and in the docstring.
4. **Every reader the docstring lists is read for what it does with the two
   new values**: the history renderer, the grounding block, the console's
   chat panel and its turn filters, `tools/quiet_gate.py`'s clause 5
   (gx10-1 is giving it `source IN ('voice','web')` with a per-source
   breakdown; the new names must land in that breakdown as their own lines,
   which they will if it groups by value rather than by a list). A reader
   that branches on `== "social"` to mean "the robot's own" is the fault
   this brief exists for, repeated; it becomes "not in the person set".
   gx10-1's clause-5 pin (landing before this brief's code) asserts the
   gate's classification against the live CHECK's declared domain, count
   equal to the domain's size, so 163's two new values RED that test by
   design and the bucket decision for `presence` and `proposer` in
   `tools/quiet_gate.py` is part of this brief (they are the robot's; not his).
5. **Driven with a planted row from each of the three paths**, through the
   production constructor of each (the presence turn, the proposer turn,
   the social submit), asserting the row's `source` by value AND that the
   three are DISTINCT (three that each produce something is not the test);
   red on the pre-fix tree for the two new ones. And a census query in the results:
   `SELECT source, typeof(source), COUNT(*), MIN(ts), MAX(ts) FROM turns
   GROUP BY 1,2` before and after the restart that publishes it, with NULL
   as its own line.
6. **The riders**: nothing. This brief is one commit on `brain/`, its own
   four-gate receipt (announced to gx10-1 directly), and the brain restart
   that publishes it is gx10-1's, taken at its next publish, step line
   reading the first presence or proposer row's `source`.

## Acceptance

- `_turn_source` names all three internal paths; the docstring is true.
- Migration 0021 landed with its rebuild-or-not reason and its test.
- The three planted-row arms green, two red on the pre-fix tree.
- Results 163 with the before/after census and the reader audit.
- Report once at done.
