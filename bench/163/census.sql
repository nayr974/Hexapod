-- TASK 163: the `turns.source` census, before and after the restart that
-- publishes 163. WRITTEN ON gx10-2, RUN ON gx10-1, which holds the only store.
--
-- Open read-only and WITHOUT `immutable=1`, which skips the WAL on a WAL
-- database and returns a convincing empty answer:
--     sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
--
-- NUMBERS ONLY. `turns.text` is Ryan's conversation; nothing here selects it.
--
-- `typeof(source)` IS IN THE GROUPING ON PURPOSE: sqlite3's shell renders NULL
-- and the empty string IDENTICALLY, so a reader filtering `IS NULL` over a
-- column of `''` matches nothing for ever (`intent_call.gate`, 2026-09-25).
-- `typeof` is what tells the two apart, and NULL gets its own line rather than
-- a blank.

.headers on
.mode column

-- (1) THE CENSUS. Run BEFORE the publishing restart and AGAIN after the first
-- presence or inner-voice turn, and put both in results 163.
SELECT COALESCE(source, '(NULL)') AS source,
       typeof(source)             AS type,
       COUNT(*)                   AS n,
       MIN(ts)                    AS first_seen,
       MAX(ts)                    AS last_seen
FROM turns
GROUP BY source, typeof(source)
ORDER BY n DESC;

-- (2) THE DOMAIN CONTROL. Every value here must be one the CHECK admits; a
-- value outside it means a writer bypassed the column's constraint, which
-- SQLite would have refused, so a non-empty result is a finding about the
-- schema and not about the robot.
SELECT 'values outside the declared domain' AS what,
       COALESCE(source, '(NULL)') AS source, COUNT(*) AS n
FROM turns
WHERE source IS NOT NULL
  AND source NOT IN ('voice', 'web', 'overheard', 'social',
                     'presence', 'iv_proposal', 'iv_proposal_deliver')
GROUP BY source;

-- (3) THE 442, BOUNDED. The historical NULLs are NOT relabelled by 163, so
-- this count must be UNCHANGED across the restart -- that is the assertion, not
-- a curiosity. A `role='user'` NULL row with a run_id and no speaker is the
-- shape gx10-1 measured; counted by shape rather than by guess.
SELECT 'role=user, source NULL' AS what, COUNT(*) AS n,
       SUM(run_id IS NOT NULL)  AS with_a_run_id,
       SUM(speaker IS NULL)     AS without_a_speaker,
       MIN(ts) AS first_seen, MAX(ts) AS last_seen
FROM turns WHERE role = 'user' AND source IS NULL;

-- (4) THE NEW NAMES, AFTER the restart. Zero before it by construction, so
-- this is the arming read: a non-zero here is 163 live. Each on its own line,
-- never summed, because the whole point is that the four paths are told apart.
SELECT source, COUNT(*) AS n, MIN(ts) AS first_seen, MAX(ts) AS last_seen
FROM turns
WHERE source IN ('social', 'presence', 'iv_proposal', 'iv_proposal_deliver')
GROUP BY source ORDER BY source;

-- (5) THE TWO DOMAINS SHARE THREE SPELLINGS AND DIFFER ON THE FOURTH, which is
-- the trap for anyone joining these rows to the ledger: `turns.source` reads
-- `social` where `turn_admitted.trigger` reads `proactive`, while `presence`,
-- `iv_proposal` and `iv_proposal_deliver` are spelled the SAME in both. So a
-- naive join on the string works for three of four and silently drops the
-- remark population (gx10-1's observation, 2026-10-14; its own counts on
-- `turn_admitted` since 2026-10-05 were presence 44, iv_proposal 2,
-- iv_proposal_deliver 1, proactive 89).
SELECT json_extract(json, '$.trigger') AS trigger, COUNT(*) AS admits
FROM ledger
WHERE json_extract(json, '$.event') = 'turn_admitted' AND ts >= '2026-10-05'
GROUP BY trigger ORDER BY admits DESC;
