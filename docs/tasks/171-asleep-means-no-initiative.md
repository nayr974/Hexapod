# Task 171: asleep means no initiative; only a new person or the wake logic wakes the robot (gx10-1 reads, gx10-2 fixes)

Boxes: gx10-1 reads the event on the store (step 0); gx10-2 builds the fix
(the gate and the social paths are brain code it builds). After 170 on
gx10-2's queue, or ahead of it if step 0 shows a wake path that fires often.
Results: `docs/results/171-asleep-means-no-initiative.md`. Ryan's word,
2026-10-14 08:1xZ (RYAN-DECISIONS 67). Author: the planning session.

## Ryan, verbatim

"there's a bit of a conflict with the autonomy pressure, I asked the robot
to sleep and it put itself to sleep, but then it woke up and asked me a
question a few minutes later. While asleep, it shouldn't wake up to act,
besides when a new person is detected or if woken up through it's wake up
logic (by noise or speech)."

## The rule, as design

Asleep (the rest gate enforcing, depth at its resting value), the robot
initiates nothing: no social bid, no proposer delivery, no inner-voice
question, no ritual, AND NO BID FOR ATTENTION OF ANY KIND (Ryan, 08:3xZ,
verbatim: "it also shouldn't make bids for attention (brightening its eyes
or moving) while asleep, sleep should supress those things"): no glance, no
look, no gesture, no eye brightening, no emotion frame, at any rung. The ONLY things that end sleep are (a) a new person
detected (the presence wake) and (b) the wake logic: speech, the name, or
noise (the stir). The robot's own triggers never wake it and are refused
while it sleeps, with a counted refusal and no sound.

## What the code says today (read 2026-10-14 08:2xZ; verify before building)

- The turn gates run `presence -> rest -> floor` (`turn/gates.py:7-19`). The
  early wake at `gates.py:1516-1517` is ALREADY a positive list:
  `if turn.trigger in ("voice", "web", "presence")` then
  `self.rest.wake("name" if name else turn.trigger)`; `rest:stir` (`:1596`)
  and `rest:wake:name` (`:1593`) are the rulings. So a robot-origin trigger
  (`proactive`, `iv_proposal`, `iv_proposal_deliver`, `inner_voice`,
  `ritual`) does NOT wake the gate by that line. The open question for step
  0 is therefore which of three things happened: the robot's own turn
  PASSED the rest gate without waking it and spoke while asleep (no awake
  frame, a question from a sleeping body); a legitimate wake (a stir on
  noise, a presence enter) preceded the question by minutes and the
  producer fired into the freshly awake robot; or a producer read the rest
  depth wrongly (the `resting` door's polarity). Each is a different fix
  and the rows decide.
- The social submit path already has a `resting` door (`submit.py:139-140`,
  open when `rest_factor >= 1.0`; the comment "factor < 1.0 is resting"),
  and `bid.answerable` refuses while `resting` (`bid.py:78-100`,
  `moment.py:316`), so the social act path should refuse on its own; the
  proposer and deliver turns (`deliver.py:657`, `:680`) and the inner voice
  carry no such door that this read found.

## Steps

0. **gx10-1 reads the event** (the store is on gx10-1 alone): his "sleep"
   request and the robot's sleep (the rest state rows, `rest.*` ledger
   events, the depth), then the first robot-origin turn after it (the
   `turn_admitted` row's `trigger`, its `source` after 163, the run and the
   turn that spoke), the rest gate's rulings for it (`rest:wake:*`,
   `rest:stir`), and whether a person or a voice turn preceded it inside the
   window. Counts and kinds, never his words or the robot's. The finding
   names which path woke it; the fix below covers every robot-origin
   trigger regardless.
1. **The rest gate's wake set becomes DATA and the asleep refusal is
   explicit.** The `("voice", "web", "presence")` literal at `:1516` moves
   to a named tuple beside `PRIORITY` (`turn/states.py:67`), asserted by a
   test that partitions every trigger in `PRIORITY` into wake-capable or
   not with no remainder, so a sixth internal trigger reds rather than
   wakes. A robot-origin turn arriving while the gate is asleep is REFUSED
   by the rest gate with a ruling named for it (`rest:asleep:<trigger>`),
   counted on `/health`, with no sound (no chirp, no filler: 169's shape)
   and no history row; today's behaviour for such a turn (passed without a
   wake, or refused by another clause) is read first and recorded.
2. **One predicate for "asleep", shared by every producer.** Today three
   readers disagree: `bid.py:316` calls it resting only at
   `rest_factor() <= 0.0` (depth exactly 1.0, fully asleep; `rest_factor` is
   `1 - depth`, `moment.py:824-830`), `submit.py:139-140` at any
   `rest_factor < 1.0` (any depth), and the eyes and idle motion have their
   own fades. So at a partial depth (dozing) the act path still glances,
   brightens the eyes and moves, which is what he saw. The rule is one
   named predicate (the rest gate's own state: enforcing, depth above the
   awake value) exposed once and read by every producer: the answer path's
   rungs 0 to 5 (`bid.answer`, `bid.initiate`), the decision performer, the
   L4 words, the eyes' attention cue, the mood push, the emotion tap (an
   emotion while asleep is a bid), each driven at depth 0.5 (asleep by the
   gate, not fully deep) and asserted silent and still, with the sleep fade
   itself (s2.3, idle motion scaled by depth) the one motion that remains.
3. **Each robot-origin producer stops producing while asleep**, so the
   refusal is the backstop and not the mechanism: the proposer and deliver
   jobs read the rest depth before building a turn (the mind loop already
   holds the rest scalar C1 reads, `bid.py:86`); the social submit's door is
   checked for polarity by a driven test at depth 1.0 (asleep) and 0.0
   (awake); the inner voice's and ritual's builders, if they build turns at
   all (163 found none), are named in results with the line that proves it.
4. **Sleep's own exits are untouched and tested as the positive arms**: a
   presence enter wakes; a voice turn wakes; the name wakes; a stir
   accumulates to a wake. Each driven through the real gate with the real
   rest scalar, red if the asleep refusal of step 1 ever catches them.
5. **"A few minutes later" is measured**: from step 0's rows, the interval
   from his sleep request to the wake, and the producer's own cadence that
   put a turn there; results 171 carries it with the query.

## Acceptance

- The partition test over `PRIORITY`'s triggers; the asleep refusal driven
  for each robot-origin trigger with the counter moving and the sink empty;
  the three positive wake arms green; the producers' depth reads driven.
- Results 171 with gx10-1's section 0 verbatim and the interval.
- One four-gate receipt announced to gx10-1; the publishing restart gx10-1's,
  its step line reading the asleep-refusal counter on the first sleep after
  it (an instrument that cannot move until he asks for sleep; say so).
- Report once at done.
