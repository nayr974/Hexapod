-- 0031: `memory_vectors`, the warm memory's vectors, kept. BRIEF 799b
-- (decision 352; personality.md 7.2).
--
-- WHY. The warm memory legs (`brain.context.warm_memory`) search every fact
-- and every marked moment by meaning, and neither has a vector of its own in
-- the store: 799 made them in the brain's memory at ambient priority, so every
-- restart embedded all of them again (4,276 moments and 549 facts on gx10-1,
-- 02:58Z 12-05) and searched by words until it had. Kept here, a boot loads
-- them and embeds only what is new or changed.
--
-- WHAT. A plain keyed table (`Store.set`), one row per warm item:
--   key        "<kind>:<ident>": `fact:<state key>` or `moment:<ledger id>`
--              -- THE ROW, so two moments with the same words are two rows;
--   text_hash  sha256 of the words the vector was made of (hex), so a row
--              whose words changed is known by its hash and re-embedded, its
--              old vector never served;
--   vector     384 float32 little-endian (1,536 bytes), unit length.
-- A changed row's vector REPLACES the old one under the same key. Written by
-- the keeper (`WarmMemory.keep`) on a worker thread, never on the loop and
-- never by a socket client (no ACL rule names it). Read whole at the boot
-- load (a scan of every row: every row is wanted) and by key.
--
-- Not a vec0 table: nothing searches it by k-nearest; the search is the warm
-- matrix in memory. Kept apart from `embeddings` for `finding_vectors`' reason
-- (0026): the turn's vector leg takes its nearest few from `embeddings`.
--
-- IDEMPOTENT: created if absent; its rows are not derivable without the
-- embedder. COST ON THE LIVE STORE: an empty table; the first boot fills it
-- (about 4.8 k rows, 7.4 MB).

BEGIN;

CREATE TABLE IF NOT EXISTS memory_vectors (
    id         INTEGER PRIMARY KEY,
    key        TEXT NOT NULL UNIQUE,
    ts         TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    writer     TEXT NOT NULL,
    text_hash  TEXT NOT NULL,
    vector     BLOB NOT NULL
);

COMMIT;
