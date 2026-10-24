# 271: a hedge on "be quiet" is "be quiet", and an open conversation closes by silence

**Serves `docs/architecture/personality.md` section 3** (the social mind: the
addressing state and the dismissal; rows 3.2 and 3.3 move with the landing,
gx10-2 moves them; the planning session re-writes the prose at the publish).
Box: gx10-2 (brain `social/` and `decision/`, worktree). Results:
`docs/results/271-a-hedge-on-be-quiet-is-be-quiet-and-an-open-conversation-closes-by-silence.md`.
Receipt by the classifier, mode as it falls, the reason line quoted in results.
Publish is gx10-1's at its next gated restart. Built ON TOP of 260's two
amendments (the window's base is the room's drained instant), never beside them.

## Why

Ryan ruled three open decisions on 2026-10-24 04:4xZ in his own session,
words verbatim in `docs/RYAN-DECISIONS.md`:

- 106: "I think A is fine. I don't want to have to name the robot for C." So a
  candidate phrase plus a hedge acts as a dismissal; only a `not_dismissal`
  verdict saves the robot from going quiet.
- 104: "Yes." An OPEN conversation also closes 30 s after the robot last
  finished speaking with no reply.
- 105: "Yes." The robot keeps answering the sentence that tells it to be quiet
  (today's behaviour; nothing changes here, named so the landing does not
  remove it).

Results 261 and 266: the engine answered `unclear` on both of his dismissals
at 20:04Z 2026-10-23 and nothing withdrew, because `consume` tests the floor
first and then the acting set `DISMISSAL_WITHDRAWING = {DISMISSAL_YES}`
(`brain/src/brain/decision/questions.py`, blob 55cd4c3f, the one caller in
`turn/gates.py`, blob 2235075c); `dismissal` is a declared transition reason
whose emission site has never fired all-time.

## Steps

1. **The acting set for `dismissal` becomes everything but `not_dismissal`**:
   a confirmed yes, `unclear`, no answer, an unreachable service and none
   configured all withdraw (decision 106 (a), the ruling's own words: only
   `not_dismissal` saves). The floor no longer gates this question: a hedge
   under the floor acts. Read `consume` to the end before editing; the other
   questions' acting sets and floors are untouched, asserted by a test over
   every kind in `DEFAULT_MIN_P`. The `social.dismissal` row keeps verdict,
   probability, phrase index and `withdrew`, and gains the one word saying
   which branch acted (`confirmed`, `hedge`, `no_answer`, `unreachable`,
   `unconfigured`), a constant list the test enumerates. The fixture is
   261's two rows re-built by calling the writer with `unclear` at p 0.47 and
   0.51: red on the pre-fix code (withdrew false), green after (withdrew
   true, 1,800 s, the conversation CLOSED by `dismissal`). The 255 step 4
   inert-floor instrument keeps reporting the floor for this question;
   results say what "inert" now means for a question the floor no longer
   gates, and the comment block at the floor in `questions.py` is rewritten
   to say the acting set is the whole mechanism.
2. **An OPEN conversation closes by silence** (decision 104 (b)): a new
   declared transition reason in `ADDRESSING_REASONS` (`rows.py`), OPEN to
   CLOSED when `REPLY_WINDOW_S` has passed since the room's drained instant
   (260's amended base; the gateway fallback carried on the row) with no
   turn of his inside the window; the base used is on the `turn_marks` row
   (260's 2026-10-24 amendment), the close row carries none. `window_left`
   stays OPENING-only and `None`-is-not-`0.0` stands; `inside_window` is the
   predicate, not a new one. Gaze decay's own close is unchanged. Test: OPEN,
   robot drained at t, his turn at t + 29 keeps it OPEN; no turn by t + 30
   closes it with the new reason and the base on the row; red pre-fix (the
   OPEN state never closed on silence).
3. **Decision 105 is a test, not a change**: the dismissal sentence is still
   answered ("Okay."), asserted so step 1 cannot drop it.
4. The declared-against-live reason census from results 228's 8.5 part is
   re-run over the new reason: declared, emission site named, fired never
   (zero, not absent) until the robot speaks to him again.
5. Results: before and after for each step with the fixture rows, the
   receipt reason line, rows 3.2 and 3.3 moved, and the sentence for Ryan's
   morning: what "be quiet" now does and what silence now does.

Constraints: worktree with `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1`; no turn
to the robot's live session; the live store is not read from gx10-2; the
decision service is not dialled from gx10-2 (none configured there, results
253); counts and field names by default (decision 107); receipt hold announced
one line; report once at DONE in the fixed shape; the planning session's
`file:line` here are blob-hashed names, verified by AST before editing.
