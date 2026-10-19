# 232: the one nightly leg that needs the model waits for it, and tries again

Box: **gx10-2** (mind code and the brain's scheduler; no unit on gx10-2 imports
them); **gx10-1** publishes at its next gated brain restart and reads the first
nightly after it. Author: the planning session, 2026-10-19 06:1xZ, on results 223
section 7.2 (gx10-2's finding, gx10-1's population read). Serves
**`docs/architecture/personality.md` section 7.3** (the nightly becoming: "a
failed one recorded as a gap its dependants can see and retried for the same
date") and section 14's rule; the 7.3 audit row reads LIVE and its retry clause
is not true of the tree, so the row moves with this brief. Third person.

## The fault, measured (results 223 section 7.2; the queries live there)

785 `nightly:*` job rows, every one a dated one-shot, 21 legs over 39 nights,
`last_status` 782 success, 1 timeout, 2 error; `becoming` owns BOTH errors and
is the one leg that needs a model call. The two have different triggers: the
2026-10-17 leg fired at the brain's boot catch-up on 2026-10-18 21:19:33Z, 4.6
minutes into the engine's weight load, and died in 0.546 s on `ConnectError`;
the 2026-09-28 leg fired on the scheduled grid at 08:45:00.404Z into an ordinary
bad minute of Tier A (32 gateway rows 08:44 to 08:47Z, 4 with an error) and died
in 0.369 s. Neither was retried; both digests are lost, and `mind.becoming`
still holds the 2026-10-16 digest, which `digest.py:243`'s date guard correctly
refuses for any later day, so the briefing's interest frame (223) has run
without its richest surface since.

The tree's own retry is narrower than 7.3 says (verify these in the hour): the
per-(faculty, date) stamp makes a FAILED leg count as missing
(`mind/nightly.py:454-468`, `stamped` true only on `success`; `missing_for` at
`:517`), and `brain/scheduler/nightly.py:478-506` re-arms the window job for
the missing legs, but only while `now` is INSIDE that night's window. A leg
that fails at the window's end, or at a boot catch-up outside it, is never
offered its date again, because the next window targets the next date. The
one-shot job row `nightly:becoming@<date>` carries the `error` and the
scheduler never re-fires a dated one-shot. Twenty green legs beside one red is
the shape nobody reads.

## Premises corrected 2026-10-19 09:07Z (gx10-2's step 0, on the rebased base 702c0bb3)

Two premises of this brief do not survive the re-read, both the planning
session's. (1) Step 1's 'declaration' does not exist: `Faculty`'s fields are
`name, run, timeout_s, deps, tier, cadence, priority, order`, and `tier` says
WHICH engine, not WHETHER one is used (all 23 legs carry one, six never call a
model); 232 adds the field first and scopes the readiness condition to it.
(2) `becoming` is NOT the one leg that needs a model: by module 11 of 23 legs
sit in a module that calls the gateway (five share `becoming.py`); by the run
function's own body, a one-level lower bound, 12 of 23 carry a gateway call
(`becoming`, `mood_integrate`, `curiosity`, `people`, `rituals`, `intentions`,
`episodic`, `self_intentions`, `receptivity`, `rhythm_fold`, `eras`, `reflect`).
A condition scoped to `becoming` would leave eleven exposed; it is scoped to
the declared set. Refuted along the way, gx10-2's own suspicion: the other
legs do not swallow failures as `success` (`nightly.failed_outcome` stamps
`error` on an explicit `ok: False`, and every model-calling module returns an
`ok` key), so `becoming` owning both errors is a real signal; and `daily_digest`
at order 5 never errored because its run body makes no gateway call (it
assembles, it does not comprehend): the exposure follows the call, not the
order. The cited lines reproduce exactly; `brain/scheduler/nightly.py:495`'s
window test is the defect.

SUPERSEDED 2026-10-19 10:48Z by gx10-2's further read: no `Faculty` field is added. Every
nightly model call goes through one seam, `becoming.call_json` (verified: no
faculty reaches `complete_json` or `stream_json` by any other route), so the
condition placed there covers every model-calling leg by construction; and the
seam's own connection-class failure (returned in 0.546 s on 2026-10-17) IS the
readiness answer, so step 1's `/v1/models` probe is not built either, a second
instrument that could say up while the real call is refused. `failed_outcome`
turns a connection-class failure into `deferred`, `error` keeps meaning 'reached
a model and did not do its job'; `attempts` rides in `after_guards` (the `jobs`
columns are fixed; `Store.set` raised `ColumnError` on the first cut);
`RETRY_MAX_DAYS = 3` with its reason (a leg's corpus is ledger rows for its date,
which do not expire). A `GatewayHeld` failure still stamps `error` and loses its
date; left alone with no evidence it has hit a nightly leg, a census of gx10-1's
store named in results 232. And `mind.becoming` advanced to 2026-10-18 when all
21 legs succeeded for that date at the 08:45Z window, so the live symptom (223's
frame without its digest) is gone and only the 10-17 day is lost; the premise
stands.

## Steps

0. **Re-read the premises** (the stamp and `missing_for`; the window resume at
   `brain/scheduler/nightly.py:478-506` and the boot catch-up it refuses; where
   `becoming` makes its model call and how `GatewayFailed` reaches the stamp;
   `tools/quiet_gate.py`'s engine-answering clause, the one tracked reader of
   "Tier A is up" by its live argv, which is reused and not retyped). Record
   any line that does not reproduce.

1. **A readiness condition on the model-dependent leg.** Before `becoming`
   fires, the engine must answer (the quiet gate's clause 3 shape: the port
   from the live argv, `/v1/models` 200); if it does not, the leg is DEFERRED
   inside its window (re-armed after a bounded delay the worker names) and
   stamped `deferred` with the reason, never `error`. The deterministic legs
   are untouched; only the leg whose spec declares a model call takes the
   condition, read from the faculty's own declaration and not a name list.

2. **A retry for the same date across the window's end.** A leg stamped
   `error` or `deferred` for date D is offered D again at the next window (and
   at the next boot catch-up that finds it) for up to N days, N the worker's
   with its reason (the digest's inputs are ledger rows and keep; a digest
   three days late is still that day's digest), after which it is stamped
   `abandoned` with the count, a gap its dependants can see. The rule "fan-out
   is non-atomic, do not wholesale re-run" stays: only the missing legs for D
   run, by the stamp, as today.

3. **The one-shot job row follows the stamp**, or is replaced by the stamp as
   the record of the leg: a reader of `jobs` sees a retried leg as retried,
   not as a dated row frozen at `error`. The worker chooses the shape and
   says why in the results.

4. **Tests.** The pre-fix scheduler leaves a FAILED `becoming` for D unoffered
   once the window for D closes (the live defect, a count asserted by
   reverse-apply); the fixed one offers D at the next window and stamps
   success; a leg deferred on a non-answering engine fires when it answers and
   never writes `error`; the deterministic legs' behaviour is unchanged (a
   count of their runs per night equal before and after); the N-day bound
   stamps `abandoned` and stops. Fixtures stamp in the clock domain the
   scheduler reads (the 180 job grid's lesson; the robot's zone, not the
   box's).

5. **The publish read** (gx10-1, at the first nightly after the publish): the
   2026-10-17 `becoming` digest produced on the retry (its date on the
   `mind.becoming` row), or the leg's `deferred`/`abandoned` stamp with its
   reason; `/health.nightly` for the night; counts with queries. The
   2026-09-28 digest is past any sane N and is recorded as lost.

## Acceptance

Results 232 with the chain and queries, steps 1 to 4 landed with the
reverse-apply red, the 7.3 audit row moved in the same push as the code (the
retry clause now true of the tree; the planning session writes 7.3's prose
line at the landing). Receipt by `tools/receipt_mode.py` (brain scheduler and
mind: LIGHT), announced to gx10-1 with its tree and due time. Order on gx10-2:
after 230, before 226 (226 waits on 227's landing; 232's paths,
`brain/scheduler/nightly.py` and `mind/nightly.py`, are disjoint from 227's
span). RYAN-DECISIONS 96 (how old a digest the interest frame may use) is a
separate knob on `digest.py:243`'s guard and is not this brief's.

LANDED AND DONE 2026-10-19 11:30Z (gx10-2): on origin at b136ea96 with results 232 and the 7.3 audit rows (the retry clause now true of the tree; the stale '18 faculties' corrected to 23 by import); gates232 LIGHT green on tree 19c8cb19 (11:18:25Z to 11:27:52Z, 2 gates 0, 9,545 passed plus 14 skipped reconciled per file against gates225), rebased before the receipt so the certified tree landed. THE FIX'S OWN NEAR MISS: a connection-only deferral would have recovered the 10-17 digest and lost the 09-28 one, because gx10-1's census of the stamps' `after_guards` (806 of 806 non-empty) showed `nightly:becoming@2026-09-28` carries `error: held`, a gateway hold, not a connection failure; the class is now 'no model ever answered', both kinds, driven from both real rows. Step 1's probe not built (the seam's own failure is the readiness answer). Owed: step 5 at gx10-1's first nightly after its publish; `RETRY_MAX_DAYS` 3 puts 2026-10-17 at the edge of the window today and out of it tomorrow, so a publish after 2026-10-20 reads `abandoned` for that day, not the retry.

LIVE 2026-10-19 13:51Z (gx10-1, results 232's publish part at df3d6b43): published 12:05:34Z with 233 as the other passenger (span 8d8be5d3 tree 1b76336b to 2156a901 tree 10853be0, 19 paths, 6 code), LIGHT (`gates232pub` green, 9,547 plus 16, cross-box exact 9,563), the ordered restart (socket answering at 1.056 s), the brain child 1576897 with 3 fds on the store, perception's `tick_started` at +2.98 s (short because the camera is absent, not a better restart), 0 ERROR 7 WARNING all the Pi-off shape. Step 5 is the 2026-10-20 08:45Z nightly; whether the three-day edge admits 2026-10-17 is unread.
