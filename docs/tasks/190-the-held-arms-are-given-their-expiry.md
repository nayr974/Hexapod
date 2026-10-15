# Task 190: the held arms are given their expiry (gx10-1, after 188)

Box: gx10-1 (the live store; a one-shot repair, dry run first; no restart
unless the reader needs one, which it does not). Results:
`docs/results/190-the-held-arms-are-given-their-expiry.md`. Author: the
planning session, 2026-10-15. **Serves `docs/architecture/personality.md`
section 4.3** (the reflective faculties); it moves the 4.3 row's note from
"still starved by held arms" to the first fresh pass.

## Why (gx10-2, 178 step 5, 2026-10-15 17:3xZ)

178 makes every NEW loom and reverie arm carry `expires_at` (stamped at arm
time in `residents.arm_curiosity`). The seven arms holding both caps today
(loom 4 of 4, reverie 3 of 3, gx10-1's baseline from the 08:45:01Z
reflective_nightly rows) were armed by the pre-178 code on 2026-10-02 and
carry none, so a row already in the store never acquires one and both
faculties stay starved after 178's publish until `decay_curiosities` abandons
them around 2026-11-01, and only partially (2 of 4 in gx10-2's fixture,
salience-dependent). Driven in a temp store: four arms armed the pre-178 way
read `live_arms 4, expired_arms 0` thirteen days later. Ruled against the
reader fallback (`updated_at + arm_ttl_s` where `expires_at` is absent),
because it would give preoccupation's deliberately unexpiring arms a shelf
life too; the fix is at the DATA, for the population named.

## Steps

0. **Not through `read_curiosities`.** Its `limit=200` is now UNDER the table
   (277 `curiosity.*` rows; 77 invisible to `live_arms`, all in the non-arm
   bucket today so the counts agree by luck; gx10-1, 188's publish read). The
   census and the live-count-equals-the-plan assertion below are direct SQL
   over the `state` table by prefix, never that reader; and the reader's cap
   is fixed in the same brief (the predicate and the prefix in the WHERE, the
   limit after them, or no limit with the count printed), with a test that
   seeds more rows than the cap and asserts `live_arms` still sees the arms.
1. **Census first, by prefix, never listing keys** (the 17:2xZ crossing:
   `WHERE key LIKE '%arm%'` returned 37 KB of `state` keys carrying his
   curiosity subjects; a prefix count is the whole of what is read):
   `state` rows with key prefix `curiosity.loom-` and `curiosity.reverie-`,
   split by whether `$.expires_at` is present (`json_type`), with
   `updated_at` min and max. `curiosity.preoccupation-` counted beside them
   as the population the repair must NOT touch.
2. **The repair**, a stdlib script under `tools/` with `--dry-run` default:
   for each loom- and reverie- arm lacking `expires_at`, set `expires_at =
   updated_at + spec.arm_ttl_s` for its faculty (read from the faculty's
   spec by import, never a literal), so an arm older than its TTL reads
   expired at once and the cap frees on the next pass. The plan is printed
   (counts per prefix, the min and max resulting `expires_at`, never a key);
   `VACUUM INTO` a copy of the store before the write; the live count is
   asserted equal to the dry run's before the first UPDATE and the script
   stops on a difference; the write is one transaction; the after-census is
   printed by the same query as step 1.
3. **The test**: a temp store seeded by calling `arm_curiosity` the pre-178
   way for loom, reverie and preoccupation, the script run, loom and reverie
   arms carrying `expires_at` and preoccupation's untouched; `live_arms` for
   loom and reverie reading 0 of cap after the TTL; reverse-apply is the dry
   run writing nothing.
4. **The read**: the next `reflective_nightly` (08:45Z) or the first loom
   pass after it: `live_arms` below the cap, the first fresh arm carrying
   `expires_at`, one row per faculty with counts. The 4.3 note moves to that
   reading; until then it reads "still starved, now by held arms the code
   fix cannot reach; repair 190".

## Constraints

Store at `~/.local/share/hexapod/hexapod.db`; `VACUUM INTO`, never
`.backup`; keys counted by prefix, never listed or printed; no `SELECT json`
on a text-bearing source (`state`'s `json` for these rows carries the
subject: read `$.expires_at` and `$.salience` by name only); the usual
refusals.

## Acceptance

Results 190 with the two censuses, the dry run's plan and the live plan
equal, the copy's sha and path, the test's reverse-apply, the first post-
repair pass. Report once at done.
