# 249: the nightly's retry has three quantities under one name, and two legs frozen at error

Box: **gx10-2** builds (`mind/nightly.py`, its tests); **gx10-1** runs the data half against the store. Author: the planning session, 2026-10-22 10:50Z, from gx10-2's 232 follow-ups (results 232's open part, a4325f75) and gx10-1's 232 step 5 read (results 228/232, cf31e52a). Serves **`docs/architecture/personality.md` section 7.3** (the becoming digest is produced on a retry, never silently lost) and section 14's rule. Third person. Order on gx10-2: after 248. Order on gx10-1: the data half when the code half is on origin, inside the current task.

## The fault, measured

`RETRY_MAX_DAYS = 3` is three quantities: the attempt ceiling (`attempts_of(row) < max_days`, strict, `nightly.py:664`), the retry lookback (3 days) and the abandon lookback (`range(max_days + 1, ...)`, 4 days, `:689`); and `attempts_of` reads 0 on a leg without the key (39 of 42 becoming legs), so `abandoned` can only stamp a leg that failed inside four days AND accumulated three attempts under 232's own path. Two legs are frozen at `error` for ever: `nightly:becoming@2026-09-28` and `nightly:people@2026-09-12`, outside the lookback so never offered, `attempts` absent so never retired (the 178/190 shape: a fix to the writer not followed to the rows already written). The attempt ceiling of three is UNMEASURED: the constant's note argues days, and the sentence that read as evidence was a counterfactual the record refutes for both legs. The retry itself works: `nightly:becoming@2026-10-17` succeeded on the first nightly after the fix (2026-10-20T08:47:34Z, 65.6 s).

## Steps

0. **Re-read the premises** (every reader of `last_status`, `retryable` and the resume guard included; what `attempts` means on a legacy leg; what the abandon path writes). Record what does not reproduce.

1. **The split** (gx10-2): `RETRY_MAX_ATTEMPTS`, `RETRY_LOOKBACK_DAYS` and a DERIVED `ABANDON_LOOKBACK_DAYS = RETRY_LOOKBACK_DAYS + 1`, derived so 'abandon narrower than retry' is unreachable rather than reviewed, with a strict-inequality test; the ceiling's docstring says it is a choice and not a measurement until a leg has been retried three times.

2. **The data repair** (gx10-1, against the live store, after 1 is on origin): the two legs named literally, a dry run printing each key's PRESENCE beside its value (absent is not 0) and the row it would write, the live count asserted equal to the dry run's before the first write, the archive copy first (`VACUUM INTO`), and the two legs set to the state 232's author names in step 1's results (retired as `abandoned` with `attempts` written, or re-offered), with the rows read back after.

3. **Tests**: the derived constant pinned; a legacy leg (no `attempts` key) driven through the retry and abandon paths with the outcome asserted; a reverse-apply of the split showing the old single constant conflating the three.

## Acceptance

Results 249 (gx10-2's code part, gx10-1's data part); receipt LIGHT by the classifier (mind), announced to gx10-1. The 7.3 row annotated.

## AMENDMENT 2026-10-25 11:29Z: THE CITED LINES MOVED, AND THERE ARE FOUR SITES, NOT TWO (gx10-2's reading at blob d543fe96, 2026-10-25)

The brief's `nightly.py:664` (attempt ceiling) and `:689` (abandon lookback) are `:721` and `:745` at d543fe96, the file having been edited the day the brief was written; a third site the brief did not name, a second `attempts_of(row) < max_days` at `:755` inside the abandon walk, and the retry lookback at `:798` make FOUR sites of `RETRY_MAX_DAYS` across three meanings. Step 1's split covers all four, each site named by symbol in results; the source's own argument for a derived `ABANDON_LOOKBACK_DAYS` (`:447-458`) is cited, not re-made.
