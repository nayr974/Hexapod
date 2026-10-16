# Task 206: the occasion row has a third state, and a sleeping robot's night is readable (gx10-2, before 204 and 199)

Box: gx10-2 (`brain/src/brain/social/moment.py`, the `initiate_row` writer
wherever it lives, `brain/row_keys.py` and `perception/row_keys.py` if their
pins cover the social rows, tests). Results:
`docs/results/206-the-occasion-row-has-a-third-state-and-a-sleeping-night-is-readable.md`.
Author: the planning session, 2026-10-16. **Serves `docs/architecture/personality.md`
sections 3 and 11** (the one decider's record is readable in every state of the
robot, asleep and speaking included); it moves the 4.1 row's note at the publish
(that row says "wanted and held, by which term" is read off the
`social.initiate` occasion rows, which is true only of an awake, silent robot).

## Why (gx10-2's finding on the live robot, results 202 section 3b; gx10-1's
first night, results 201; 2026-10-16 11:5xZ)

`moment.py:2074-2076` says the `social.initiate` row is "written for every
occasion, whether or not anything was performed, so 'the gate refused' and 'the
gate was never asked' are different readings at last". There is a third state it
neither names nor records: the occasion arose and `MomentTask._initiate` declined
at `moment.py:1979` (`if speaking or self._moment.asleep(): return []`), BEFORE
the candidate drain, and the row's own `_append` sits below that return in the
same function. Measured after the 201+202 restart on a sleeping robot:
`notified` and `ticks` climbing in lockstep (190/190 to 249/249), `drained={}`
(the fingerprint: `_drain` writes a key per origin even at zero), `decided=0`,
0 `social.initiate` rows since the restart against 1,927 all-time, while the
`social.scene` row moved every 13.2 s in an empty house. So the first night of
201 and 202 cannot show whether sleep holds the mull: the record is ABSENT with a
mechanism, not a zero. The door itself is 171 step 2's and decision 81's, not a
defect. The gap is `sev.py:2661-2684`'s `filtered_absent` shape, in the row that
cites it as the thing to prevent.

## Ruling (the planning session's; the repair was a decision)

Not a row per declined occasion: at one occasion every ~13 s that is about
2,700 rows a night saying one thing (Ryan: no excessive instrumentation). ONE ROW
PER DECLINE EPISODE, the per-episode guard shape (965d7f2ee; the pre-rebase hash e50f612a resolves nowhere on origin):

- When an occasion is declined at the early return and the previous occasion was
  not declined for the same reason, write a `social.initiate` row with
  `kind='declined'`, `why` in `{asleep, speaking}`, the occasion and opening
  names, and nothing drained or decided.
- When an occasion is next NOT declined, or declined for the other reason, the
  row written for THAT occasion carries `declined_since_last` with the count by
  reason and the first and last declined stamps. A night is then two rows and a
  count; a speaking episode inside a conversation the same.
- `Moment.describe()` publishes the running counters by reason, so `/health`
  reads them live.

None of resting's three doors changes (the early return, the gate's gain clamp
and `resting` refusal, the act's own door, 171 step 2): only the record does.
The comment at `moment.py:2074-2076` names the three states.

## Steps

1. The writer and the row keys (both `row_keys` modules in one commit if their
   pins cover this row; read the pin first). The fixture is built by calling the
   writer, never a dict shaped like the row.
2. Arms: sixty sleeping occasions leave exactly ONE row (`why=asleep`); the first
   awake occasion's row carries `declined_since_last.asleep == 60` with its two
   stamps; a speaking episode the same under `speaking`; an awake, silent run
   writes no `declined` row and no `declined_since_last` key (the control); a
   reverse-apply arm on the pre-206 source shows ZERO rows over the same sixty
   sleeping occasions (the defect reproduced, not only a mutant killed).
3. `describe()`'s counters asserted against the rows' counts after the arms.
4. The read for gx10-1's step line, written into results 206: the query that gives,
   per hour of the night, occasions declined by reason and rows written, so the
   first night 206 is live can answer "did sleep hold the mull" with a count and
   not an absence.

## Acceptance

Results 206 with the arms' output, the reverse-apply, the 4.1 row's dated note,
and step 4's query; receipt in the classifier's mode; code to origin when green
and gx10-1 told directly "206 on origin at <hash>" so its next gated restart
carries it. Report once at done; then 204, then 199.
