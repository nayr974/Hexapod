# Task 213: the remark is handed the want it speaks for (gx10-2 builds; gx10-1 reads the store)

Box: gx10-2 for the code (`brain/src/brain/social/perform.py`, `l4.py`,
`submit.py`, tests). gx10-1 for the store census before and after (section 1).
Results: `docs/results/213-the-remark-is-handed-the-want-it-speaks-for.md`.
Author: the planning session, 2026-10-17. **Serves `docs/architecture/personality.md`
sections 3.4 and 3.6** (the agenda is the one list of things the robot means to
bring up and the only path from wanting to speech; the words job exists to put
ONE want into a sentence). Ryan, 2026-10-17 01:20Z, verbatim: "the prompting needs improvement for the social statements. It lmost alaways just says "You've been sitting there for 15 minutes." or "You've been at it for an hour" or some variation of speech, even if there was a recent conversation or inner voice that had richer content to talk about." He pasted one example
from the console: a conversation turn with substance, then twelve minutes later
the remark directive, then a seven-word remark of the time-on-task shape. (The
robot's words are not quoted here; that is their kind and length.)

## What is known before the brief is sent (read 2026-10-17 01:20Z in the tree at origin/main)

- The gate's decision CARRIES the want: `social/moment.py:2238-2246` writes
  `source`, `agenda_id`, `why` and `subject` (from the candidate's `meta`, which
  `mind/agenda.py:538` fills with the item's subject and origin, threaded for
  task 158 D3 because "neither is recoverable at the act site otherwise").
- The words route DROPS it: `perform.py:222-229` forwards only `agenda_id` and
  `why` to `l4.words`; `l4.py:493-501` forwards them to `submit` as bookkeeping
  fields; `submit.py:193-209` builds the turn with `text=DIRECTIVE` (fixed: "say
  the one thing you have been meaning to say") and `system_context=WORDS_FRAME`
  (fixed: the two outs and "say the one thing you have been meaning to say").
  **The model is asked to say the one thing it has been meaning to say and is
  never told what that thing is.** With no want in the prompt, the most salient
  fact in its context is the room block's presence duration, which is why the
  remark is a clock read aloud whatever the agenda held. The subject reached the
  decision engine's D3 and the act row and never the sentence.
- `WORDS_FRAME`'s docstring (`l4.py:437-441`) says the directive "stands where a
  person's turn goes" and the frame "offers the model its two outs"; neither
  claims to carry the want, so this is a missing wire and not a stale comment.
- The agenda's writers by origin literal in source: `rituals` (nightly, resident,
  ritual), `rhythm`, `intentions` (self, intention), `curiosity` (pass),
  `becoming`, `agenda` (spool). Section 3.4 says the inner life writes to the
  agenda too; whether anything from 4.1's passes reaches an agenda item is a
  census question for section 1, not asserted here either way.

LANDED ec4bb327 at 2026-10-17T04:19:00Z (gx10-2; results 213; LIGHT receipt green),
steps 2, 2b, 3 and 4; NOT PUBLISHED until gx10-1's next gated restart, whose
step line and after-census are step 1's after-read. Step 2c is replaced below
(2026-10-17 04:23Z).

## Steps

1. **Census first, gx10-1, on the store, counts only.** (a) Social words runs
   since 2026-10-12 (`turns.source = 'social'`, the assistant row paired to each
   remark run): how many, and how many of the robot's remark texts match a
   time-on-task shape (a count by a regex over the assistant text, the regex and
   the count in the results, never a line of text); (b) the decisions behind them
   (`social.initiate` and the act rows): `source` and `why`/origin by count, and
   the distribution of `subject` LENGTH (zero against non-zero); (c) agenda items
   by origin prefix (counts), and whether any origin names the inner life. The
   same three reads are repeated after the publish as the after-read.
2. **The want rides in the words call (gx10-2).** `perform._words` forwards the
   decision's `subject`, `source` and origin to `l4.words`, and the frame handed
   to `submit` carries them: the thing you have been meaning to say IS <subject>,
   from <origin>, because <why>; when the subject is empty the frame says so and
   asks for the smallest true thing about the moment or `STAY_SILENT`, never a
   duration. The DIRECTIVE text stays fixed (it is the marker in the user position
   and is recorded verbatim by rule); the want goes in the SYSTEM position with
   `WORDS_FRAME`, so the user-position bytes and the cached prefix do not move.
   The worker decides the exact wording and records it; the one constraint is
   that the subject is QUOTED to the model as the robot's own note, not as his
   words (it is the robot's slug of a subject; a subject that embeds his content
   is already the robot's by `Item.ident`'s rule, results 158's agenda_ref
   reading applies to ROWS and not to the prompt on his own session).
3. **Rows carry lengths.** The act row and the `l4` row gain `subject_chars` and
   the origin, never the subject; the existing `note_chars` stays.
4. **Tests, red first.** (a) A decision with a subject renders a system frame
   containing that subject and a user text equal to `DIRECTIVE`; on the pre-fix
   code the frame lacks it (the red is in the results). (b) An empty subject
   renders the empty-want clause and no duration word. (c) A mutant that drops
   the subject from the forwarded kwargs goes red at the frame, not only at a
   row. (d) The row carries `subject_chars` and no key whose value equals the
   subject (a privacy pin driven by a fixture subject that would be easy to leak).
   (e) The reverse-apply arm: the pre-fix `perform` driven on the same fixture
   shows the frame without the want, the defect reproduced and not only the
   mutant killed.
5. **Receipt and publish.** Brain code only, LIGHT; gx10-2 announces the receipt
   per run to gx10-1 directly; gx10-1 publishes at its next gated restart, names
   the passenger from the span's diff, and the step line reads the first remark
   after it as `subject_chars` and its act row, never the words.
6. **The architecture of record.** The planning session adds the sentence to
   3.6; the worker moves the 3.6 row's note if the words job's description
   changes, and says so either way.

## Before-census findings and two more steps (2026-10-17 01:37Z, gx10-1's census)

- The acceptance instrument: 143 social remark runs since 2026-10-12, every
  user turn the fixed DIRECTIVE, `COUNT(DISTINCT text) = 1` against 4 distinct
  agenda subjects. WITHDRAWN 2026-10-17 01:40Z as an AFTER-instrument (gx10-1's own
  retraction): step 2 keeps the DIRECTIVE's user-position bytes fixed and puts
  the want in the system position, so the count reads 1 after a CORRECT landing
  too; it stands only as the before-side description. And the subject is NEVER
  FORWARDED, not dropped: `perform.py:223-229` passes `agenda_id` and `why` only.
- 'Every' is not what the rows show: of 87 SPOKEN remarks, 23 (26.4 percent)
  match the calibrated time-on-task regex against 6.0 percent of 201 voice
  replies, a 4.4x enrichment; the enrichment is vocabulary, not sentence shape.
  Only FOUR agenda ids were submitted in five days, all origin `loom`, 143 of
  144 from two of them, which is the other half of 'always the same thing'.
- Step 1(b) as written is NOT MEASURABLE: `social.decision` rows carry none of
  source, why, origin, subject or agenda_id (the writer selects keys by name),
  and the subject is persisted nowhere as a value. The after-read's instruments
  are the CENTRAL regex share over spoken remarks against its voice control, the
  new `subject_chars`, and (ADDED 2026-10-17 01:40Z) the share SPLIT by whether a voice or
  web turn of his preceded the remark within 30 and 60 minutes: before the
  landing the two conditions are indistinguishable (27.9 against 25.0 percent at
  n 43 and 44; 28.8 against 21.4 at 59 and 28), the signature of a path the
  subject never reaches; after it a remark following a substantive conversation
  should stop looking statistically like one following silence. The scripts
  are at `~/bench-archive/213/` on gx10-1 with sha256s recorded.
  THE ACCEPTANCE (2026-10-17 01:40Z, gx10-2's census) is `subject_chars` against the zero
  before-side: subject, origin and source are present on 0 rows of
  `social.initiate` (1,275), `social.act` (1,274), `social.submit` (144) and
  `social.decision` (425), json_type-proved, so a landing that does nothing
  cannot satisfy it; the distinct-prompt-text figure is the BEFORE-reading only.
- 2b. **The inner life's origin is declared.** `inner_life.py:820` writes items
  with origin `inner_life` (the largest live bucket, 6 of 15) and that string is
  in no declared set, so its items take the default shelf (86400 s) and the
  floor value (4.0) by fallback. Declare it in every origin set with its own
  shelf and value, EQUAL TO `reverie`'s (both are the robot's own reflection
  reaching the agenda; the planning session's judgement, recorded), with a test
  asserting every origin a writer uses is declared (the set found by AST over
  the writers, the values by import). `spool` is added to 3.4's writer list.
- 2c. **Two lifecycle rows never write.** `agenda.created` and `agenda.raised`
  are 0 all-time (only `agenda.expired` 10 exists) with the events declared at
  `agenda.py:547-548` and called at `:633` and `decide.py:377`; find why at the
  call sites, fix it or re-word the 3.4 row, with a test that drives a create
  and a raise to a row. And `decide.py:36`'s docstring claims a store write of
  the subject into `state.social.moment` that the row does not carry: the
  docstring says what the code does.

## Step 2c replaced (2026-10-17 04:23Z, on gx10-2's drive and gx10-1's census; results 213 section 7a)

LANDED c9f4b5f3 at 2026-10-17T04:56:45Z (gx10-2; results 213 section 7b; LIGHT
receipt green), all four items; NOT PUBLISHED until gx10-1's next gated restart,
whose step line reads the guard as exercised or not with its denominator. The
rename `declined_today` to `spent_today`, forced by item 1 (one map, two readers
with opposite names), accepted 2026-10-17 04:58Z.

- `agenda.created`'s writer WORKS (driven end to end; the all-time zero was the
  instrument arriving: `log_lifecycle` first wrote 2026-10-16T20:57:39Z and no
  new want has appeared since). 2c as written above is withdrawn.
- The brief's 2b premise was half wrong: the inner life's shelf was always
  `IDEA_SHELF_LIFE_S` (21,600 s, the item's own); only the VALUE sat at the
  default. gx10-2 declared the shelf as the writer's number and the value as
  ruled. The writer list in 'What is known' was a file-level grep; the AST walk
  over `Item()` constructions is the census (six sites).
- What is wrong instead, in this order, gx10-2 builds (ruled; design 3.5
  already says once a day, so this makes the guard able to fire):
  1. `mark_raised` is called at the site that PERFORMS the speech. Today it has
     one caller, inside `Decider._drop`, so nothing on the speech path marks an
     item raised and `once_per_day_per_person` is inert in both directions. The
     test drives a performed remark and asserts the same item is refused for the
     same person the same day; red on the pre-fix code.
  2. A true `agenda.raised` row at that site (record only). Never landed
     without 1: an accurate ledger over a guard that cannot fire reads as the
     guard working.
  3. The decline-path event renamed to say decline.
  4. The expired path captures the item's origin before the sweep
     (`agenda.py:614` passes ident and now only), so the series can say which
     faculty's want timed out.
  The planning session corrects the 3.4 prose and rows; the worker moves the
  3.5 gate row's note when 1 lands and says so.

## Done means

The before census; the want in the frame; the lengths on the rows; five arms
with their red-first evidence; a LIGHT receipt green; the publish step line;
the after census showing the time-on-task share moved, with its denominator.
Not done: a prompt rewording that still omits the subject, or a subject on a row.
