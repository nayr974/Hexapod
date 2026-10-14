# Task 169: no thinking noises on the robot's own social bid, and why a bid takes 10 to 15 s (gx10-2)

Box: gx10-2 (the social submit path and `brain/body/sfx.py` are brain code it
builds). AHEAD of 163, after 167's push. Results:
`docs/results/169-no-thinking-noises-on-a-social-bid.md`. Ryan's word,
2026-10-14 02:1xZ. Author: the planning session.

## Ryan, verbatim

"When the robot gets a social bid, it makes 'thinking noises' for a
relatively long period, like 10-15s. If unavoidable, I'd rather the robot
not make the thinking beeps on a internal social bid '(nothing was said to
you — you are choosing to speak first. Say the one thing you have been
meaning to say, in your own words, in a sentence or two. If it no longer
seems worth saying, stay silent.)'"

Two things in it: a design ruling (no thinking noises on a social bid,
whatever the latency) and a measurement he has made with his ears (10 to
15 s of waiting on a social bid) that we have not.

## What the code says today (read 2026-10-14 02:1xZ; verify before building)

- The quoted text is `brain/src/brain/social/submit.py:79-83` `DIRECTIVE`,
  the instruction that stands where a person's turn would be on a run whose
  trigger is `SOCIAL_TRIGGER` (`turn/states.py:90`, the string `"proactive"`;
  `submit.py:65-67`).
- The thinking noises are the FILLER: `brain/src/brain/body/sfx.py` arms a
  timer on every `user_message_ack` carrying a real `run_id`
  (`:487-500`; the old app's `_THINKING_DELAY_S = 1.0`, carried whole at
  `:249-252`), cancelled on the first reply delta; the body plays the intro
  and loops the `ambient` bank itself (`:71-72`, `:203-207`). A social run
  acks with a real `run_id`, so the filler arms for it like any turn, and if
  its first delta is 10 to 15 s away the loop plays for 9 to 14 s.

## Steps

1. **Measure the wait first, from the rows** (SPLIT, 02:2xZ, on gx10-2's
   objection: the store lives on gx10-1 only, there is no hexapod.db on
   gx10-2 and a copy would put his transcripts on a second machine; gx10-2
   WRITES the queries with the known traps built in and a non-zero control
   each, gx10-1 RUNS them and returns counts, latencies and quantiles only,
   no text-bearing key; the figures go in results 169 with the queries). For every run with
   `trigger = SOCIAL_TRIGGER` since 2026-10-05 (the first live initiate),
   against his own voice turns in the same hours: ack to first delta
   (`runs` state transitions, the gateway's per-call rows, `decode_pacing`),
   `ttft_ms`, `prompt_tokens` and `cached_tokens` on the first call, the
   first clause's hold, and the decision call's `latency_ms` where a
   `social.decision` row pairs with the run (166 off the loop is NOT yet
   live on the brain at this writing; say which runs predate it). Report
   p50/p90 per population with n, by query. The candidates to separate by
   the columns, not by guessing: a cold prefix (a social run's prompt
   diverging from his conversation's sealed prefix, `cached_tokens` low
   against `prompt_tokens`), the `first_clause_hold`, the D3 worth call on
   the loop, Tier A busy (a describe in flight, the SEV cooldown), or the
   engine's thinking budget on a run that produces `stay_silent`.
2. **The ruling, built regardless of step 1's answer**: the filler is NOT
   armed for a run whose trigger is `SOCIAL_TRIGGER`. The ack frame carries
   `run_id`; whether it carries the trigger is read before the seam is
   chosen (the gateway knows the trigger at submit; the sfx tap sees frames).
   The comparison is on the trigger constant, never a widened list, the
   `_turn_source` shape; a planted social ack asserts no timer armed and a
   planted voice ack asserts one; red on the pre-fix tap. The counters the
   module already keeps (`:380`, acks carrying a real run_id as the
   denominator) gain a `social_silent` count so the suppression is readable.
   Nothing else about the social run changes: the chirp, the reply, the
   emotion tag path are untouched.
3. **A silent bid stays silent.** A social run that answers `stay_silent`
   (results 158's D3 vocabulary; the directive's own last clause) must
   produce no sound at all: assert the filler is not armed AND no chirp is
   sent for it (143 item 5 moved the chirp to the frame that says whether a
   person spoke; read it and confirm a social run never qualifies).
4. **If step 1 finds a fixable cause of the wait**, name it as its own
   item with the figure, do not fold it here; a 10 s wait on a bid that
   ends in silence is also a 10 s hold on the engine's priority queue, so
   the figure goes to `docs/rules/turn-latency-invariants.md` in the same
   push as the results (that file's rule).

## Acceptance

- Results 169 with step 1's table (queries, n, the populations by trigger
  and session, bench sessions excluded by `session_id`), the suppression's
  two driven arms, the stay-silent arm, and the named follow-up if any.
- One four-gate receipt announced to gx10-1; the publishing restart is
  gx10-1's, its step line reading the next social run's filler counters.
- Report once at done.
