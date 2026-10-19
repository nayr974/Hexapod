# 231: the face in front of the robot was banked under another name

Box: gx10-1. A FINDING NOTE, not a landing: no code changed, nothing was
published, and no brief number was spent before this file existed (the planning
session's ruling, 2026-10-19). Serves `docs/architecture/personality.md`
section 2.1 (the room model: perception's gallery, the anonymous banks for
strangers, and the three rungs an identity is spelled on).

**No audit row moved by this note, and that is deliberate.** An audit row
records what the robot DOES; this note records a reading of the store and
changes nothing the robot does, so there is nothing for a row to say. The
second reason is a collision that already happened tonight: section 2.1's row
is gx10-2's (a hold on the gates230 receipt was relayed to this note, and a
previous agent moved that row and had to revert it), so **this note does not
touch `personality.md` at all** -- its commit changes no byte of that file.

**CORRECTED IN PLACE 2026-10-19, before the push.** An earlier draft of the
line above said that file is byte-identical to `origin/main`'s. It is not, and
the claim was never checked when it was written. This branch's copy differs
from `origin/main`'s for two reasons that are not this note's: 227's 3.1 audit
move landed here at `6bcac32c` (which is not on `origin/main`), and
`origin/main` has since gained `4494dd3c` (230, gx10-2), which carries the 2.1
row this branch does not. What this note can say is the narrower thing: its own
commit touches one path, and that path is this file. The reading below belongs
to 2.1 and is annotated there by whoever lands the mechanism.

**PRIVACY.** This note is about face data, so it carries counts, lengths,
thresholds, dimensionless ratios and dates, and nothing else. No embeddings, no
per-person similarity scores, no bearings, no boxes, no landmarks, no poses, no
yaw angles, no camera frame or anything derived from one, no transcript text and
no `state`-key listings. Two identities are named because they are ours and
already in the record (`id:Ryan`, `id:Siddhang`); two person ids are named
because they are hex handles (`450ed9`, `dae668`). No third identity appears,
named or hinted.

**PROVENANCE.** Every figure below was **measured on gx10-1** on 2026-10-19,
read-only, against the live store. This file was written in the records
worktree by a session that ran no store query of its own, so the SQL beside a
count is **the query FORM the figure stands on**, written here against
`brain/src/brain/store/schema.sql`, and is not a transcript of what gx10-1
typed. The code citations in sections 2.1 and 3 were **re-read in this hour**
in both the worktree and the live tree, and each verdict is stated. The only
relayed item is the gates230 hold above.

**AMENDED 2026-10-19, follow-up commit on the planning session's ruling: the
literal SQL gx10-1 ran is now in section 8**, beside the forms rather than in
place of them. The sentence above still holds for every fenced block in
sections 1 to 6 -- those are forms. Section 8 is the transcript, and it names
the one figure in this note that no SQL produced.

---

## 1. The subject

Ryan sat in front of the robot from **03:19:05Z to 03:45:57Z** on 2026-10-19.
Throughout that span `/health.social.moment` read `best_who` = `anon:` and
`policy_who` = `anon:`, and **never any `id:` rung**. The robot followed him as
an unrecognised person while holding **42 facts** and a **100-character
summary** about him.

**THE STATED SPAN AND THE STATED DURATION DISAGREE AND BOTH ARE KEPT.** The
bracket above is **26 min 52 s**; gx10-1's own words for it were "~24 minutes".
One of the two is a sampled sub-window and this note does not know which, so
the stamps lead and the duration feeds no arithmetic.

At the **21:53Z** restart earlier the same evening the robot HAD recognised
him: `person.enter` on the `id:` rung, twice. So this is a change inside one
evening and not a standing condition. (The calendar date of that restart was
not stated to this note; against a 2026-10-19T03:19Z subject "earlier the same
evening" reads as 2026-10-18, and that is not asserted here.)

---

## 2. What is NOT the cause

Three hypotheses, all refuted. **The refutations matter more than the open
mechanism in section 4**, because each of them is a place a reader would
otherwise go first, and one of them was gx10-1's own false alarm.

### 2.1 Not the gallery read leg

225 step 0 named a silent leg in the consolidate hook: the gallery reload
cannot cost a tick, so its failures are swallowed, and a gallery that never
loaded reads exactly like a gallery that voted and refused. It loaded: **139
prototype rows across 48 person keys** were bound and available to the vote.

```sql
SELECT COUNT(*), COUNT(DISTINCT person_key) FROM face_prototypes;
```

**CITATION, re-read in this hour.** The brief for this note cites that leg at
`perception/src/perception/tick.py:1490`. In both trees `:1490` is `if
persist:`; the swallowed reload is `:1492` (`faces.reload_gallery()`) and the
docstring sentence naming the swallow is `:1484-1486`. The citation lands in
the right function and on the wrong line; the leg is real.

### 2.2 Not lighting

`state.room_now.lighting` read `{'class': 'normal', 'mean': 0.4155}` (a
dimensionless mean, not a frame). `camera_dark_s` was **0.0 on every row** in
the window, and `camera_dark` rows number **0 ever**.

```sql
SELECT COUNT(*) FROM ledger
 WHERE source = 'perception' AND json_extract(json,'$.event') = 'camera_dark';
```

### 2.3 THE RETRACTION, dated in place: not a broken join

**Withdrawn 2026-10-19, same night, by gx10-1, before it reached any other
file.** An exact-equality join read:

* **0** prototypes for `id:Ryan` -- his bank does not exist;
* **0 of 2** named rows with any vectors -- no named person has a bank;
* **48 of 48** banks orphaned -- no bank reachable from any person row.

That is a catastrophic store defect, and it was an artefact of the reader.
`face_prototypes.person_key` is **rung-prefixed** (`'anon:450ed9'`; the column's
own comment in `schema.sql:353` is "`entities.key` of the person row"), and
`entities.face_person_id` is **bare hex** (`'450ed9'`), so

```sql
-- WRONG: matches nothing, ever, on any row
... FROM face_prototypes p JOIN entities e ON p.person_key = e.face_person_id
```

cannot match a single row in either direction. Corrected with a suffix join
**and a printed control showing the shape of each side before the join ran**:

```sql
SELECT e.key, e.face_person_id, COUNT(p.id)
  FROM entities e
  LEFT JOIN face_prototypes p ON p.person_key = 'anon:' || e.face_person_id
 WHERE e.key LIKE 'id:%'
 GROUP BY e.key;
```

* `id:Ryan` -> pid `450ed9` -> **12** prototypes; `id:Siddhang` -> pid
  `dae668` -> **12**; named rows with vectors **2 of 2**;
* banks unreachable from an `id:` row **46 of 48**, which is expected: those
  46 are anon strangers.

**The gallery itself documents both key shapes**, verbatim at
`perception/src/perception/gallery.py:395-399`:

> A named row's `face_person_id` is the pid, `anon:<pid>` is where its twelve
> slots are, and this maps one back to the other.

(The quoted sentence occupies `:395-397` inside the cited `:395-399` block; the
remaining two lines are the pre-migration-0012 clause. The range resolves and
contains the sentence.) So the join was sound and documented, and the bug was
the reader's alone.

**`CLAUDE.md` records this exact trap against this project already** -- "a
presence row's `$.pid` is bare hex while the ledger's `person_key` is
`anon:<hex>`, so an exact join reads 0 of 521 where a suffix join reads 24. A
join across two writers is shown a row it must match before its zero is
believed" (2026-09-26, task 113). It was recorded, and it was repeated anyway.
What caught it the second time was the same thing the entry asks for: the
printed control of each side's shape.

---

## 3. So the vote ran and did not resolve

All three citations below were **re-read in this hour and all three resolve**,
at identical line numbers in the records worktree (`6bcac32c`) and in the live
tree (`45ca4ab8`):

* `gallery.py:68` is `MATCH_THRESHOLD = 0.4` -- **resolves**;
* `gallery.py:252` is `if score < MATCH_THRESHOLD:` -> `continue` -- **resolves**;
* `gallery.py:72` is `SCORE_TOPK = 3` -- **resolves**.

`score` is the mean of the top `SCORE_TOPK` similarities for that person
(`:247`), so the refusal at `:252` is a refusal against a three-sample mean and
not against a single best match. The gallery was loaded (2.1), the room was lit
(2.2), his bank held its twelve slots (2.3) -- and the vote returned no match
for the whole span.

---

## 4. The measurement that is this note's reason for existing

**Stated as a correlation, with the mechanism OPEN.**

A **12-vector bank** whose `first_seen` is **2026-10-19T03:25:37Z** and
`last_seen` **03:48:56Z** -- built while he sat in front of the robot -- has
`person_key` **`anon:dae668`**. And `anon:dae668`'s entity row is
**`merged_into 'id:Siddhang'`**, the other named person.

Meanwhile `entities['id:Ryan']` carries `face_person_id` **`450ed9`**,
`enrolled_by` **`'conversation'`**, `last_seen` **2026-10-19T00:02:44.229Z** --
three hours and nineteen minutes before he sat down, and never moved during the
span.

In the same half hour the ledger holds **`person.key_migrated` 39 rows** and
**`person.minted` 9**.

```sql
SELECT person_key, COUNT(*), MIN(first_seen), MAX(last_seen)
  FROM face_prototypes GROUP BY person_key HAVING COUNT(*) >= 8;

SELECT key, face_person_id, enrolled_by, merged_into, last_seen
  FROM entities WHERE key IN ('id:Ryan', 'anon:dae668');

SELECT json_extract(json,'$.event'), COUNT(*) FROM ledger
 WHERE source = 'perception' AND ts >= '2026-10-19T03:19:05'
   AND ts <  '2026-10-19T03:49:00'
   AND json_extract(json,'$.event') IN ('person.key_migrated','person.minted')
 GROUP BY 1;
```

So: **the evening's new vectors of the face in front of the robot accumulated
under a bank that merges to someone else, while the roster key stayed `anon:`.**

**TWO READINGS HERE ARE ONE READING, and the note says so rather than counting
them twice.** `anon:dae668` is the bank `id:Siddhang`'s `face_person_id`
resolves to in 2.3, and `person_key` is unique per bank with `prototype_index`
capped at 0..11 (`schema.sql:354`), so `id:Siddhang`'s twelve prototypes in 2.3
and the twelve-vector bank built tonight are **the same twelve rows** -- not
two independent measurements. IF that bank's `first_seen` is the minimum over
its twelve rows, the bank holds only tonight's vectors and its slots turned
over completely; the aggregation was not stated to this note, so that is an
open reading and not a claim.

### THE MECHANISM IS OPEN

gx10-1 has **not** read the path that chooses which bank a prototype is appended
to, **nor** the demotion clause, **nor** the `merged_into` writer. **This is a
correlation in the store, not an established cause.** Nothing here establishes
that the merge caused the refusal, that the refusal caused the merge, or that
either caused the other; a third writer upstream of both is not excluded.

Ryan has flagged something adjacent before -- that most minted face ids were his
own face. This reading is **consistent with that report** and **does not claim
to explain it**.

---

## 5. Two further measurements, neither a cause

Both are context for section 4 and neither is offered as a mechanism.

* The banks holding **>= 8 vectors are 5** (four of 12, one of 10), and **all
  five have `anon:` entity keys** -- four `merged`, one `live`. Not one
  substantial bank sits under an `id:` key.
* `entities` holds **2 rows on the `id:` rung** against **205 carrying a
  `face_person_id`**.

```sql
SELECT COUNT(*) FROM entities WHERE key LIKE 'id:%';
SELECT COUNT(*) FROM entities WHERE face_person_id IS NOT NULL;
```

Consistent with 2.1's census: five banks at >= 8 hold 58 of the 139 prototype
rows, leaving 81 across the other 43 person keys.

---

## 6. What this note owes and does not have

Both are **OWED**, and neither is manufactured here.

**6a. The writer read (OWED).** The three paths named in section 4 as unread:
the append path that chooses a bank for a new prototype, the demotion clause
that lets an `id:` rung go, and the one writer of `entities.merged_into`. Until
those are read, section 4 stays a correlation. The starting points are given by
NAME and not by line number, because this note's own citation check in 2.1
found a cited number one statement off: `persons_store.save` (the 60 s bank
pass), `perception/src/perception/persons.py`, the identity-linger clause in
`perception/src/perception/track.py`, and the `merged_into` writer reachable
from `brain/src/brain/store/acl.py:284`'s column set.

```sql
-- the writer column answers for every row ever written, and is silent for
-- rows that do not exist, which is where an AST census is the right tool
SELECT writer, COUNT(*) FROM face_prototypes GROUP BY writer;
```

**6b. A live re-check when Ryan is next in frame (OWED).** Read
`/health.social.moment`'s `best_who` and `policy_who`, and in the same minute:

```sql
SELECT key, face_person_id, merged_into, last_seen FROM entities
 WHERE key LIKE 'id:%';
SELECT person_key, COUNT(*), MAX(last_seen) FROM face_prototypes
 GROUP BY person_key HAVING COUNT(*) >= 8;
```

The discriminating question is whether a NEW bank is being opened under a
merged `anon:` key while he is recognised, or only while he is not.

## 7. The record

* **No audit row moved.** `docs/architecture/personality.md` is untouched by
  this note's commit, which carries one path and it is this file; section 2.1's
  row is gx10-2's, carried by **230** (`4494dd3c` on `origin/main`, read at
  this note's commit). The byte-identity claim this file first made about that
  file is corrected in place at the head, with what differs and why. The
  reading above belongs to 2.1 and is annotated there by whoever lands the
  mechanism.
* Nothing was fixed and nothing is proposed here.
* The retraction in 2.3 is dated in place, 2026-10-19; its withdrawn figures
  (`0` prototypes for `id:Ryan`, `48 of 48` banks orphaned) are quotable as
  readings from nowhere. The QUERY that produced the first of them is on the
  page in section 8, labelled as the false alarm, because that is what makes
  the retraction checkable.

---

## 8. The literal SQL, as gx10-1 typed it (added 2026-10-19)

**Added as a follow-up commit, not a silent edit** (the planning session's
ruling, 2026-10-19, discharging what the first version of this note recorded as
owed). Everything in sections 1 to 6 is a query **FORM**, written against
`brain/src/brain/store/schema.sql` in this tree. The block below is **the SQL
gx10-1 ran, in the order it ran it**, read-only against
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`. The forms stay where
they are; these sit beside them. Parameter values are given where a query took
one.

**`best_who` AND `policy_who` WERE NOT SQL, AND THAT IS THE POINT OF THIS
SECTION.** Section 1's whole-span reading came from `GET
http://127.0.0.1:18792/health`, read as `.social.moment.best_who` and
`.social.moment.policy_who` with **only the rung prefix kept**. A reader who
goes looking for the query behind section 1 will not find one, because there is
none.

**THE FALSE ALARM IS ON THE PAGE ON PURPOSE.** The bare-equality query below is
the retracted instrument of 2.3, kept here because a retraction is checkable
only with the wrong query beside the right one. Its two aggregate consequences
(`0 of 2` named rows with vectors, `48 of 48` banks orphaned) were **not handed
over as literal SQL**: they are the two `EXISTS` / `NOT EXISTS` queries below
with the `LIKE '%:' || ...` disjunct removed. That last sentence is a
derivation stated as one, not a transcript.

**TWO SAMPLE VALUES ARE REDACTED TO THEIR SHAPE.** The shape control printed
three `person_key`s and three `face_person_id`s, and the shape is the entire
load-bearing content of that control. The particular handles it printed are
neither `450ed9` nor `dae668` and are not in the record, so they are given as
shapes here under this note's privacy rule; nothing else in the block is
altered.

```sql
-- the gallery's inputs
SELECT count(*) FROM entities WHERE key LIKE 'id:%';                              -- 2
SELECT count(*) FROM entities WHERE face_person_id IS NOT NULL AND face_person_id <> '';  -- 205
SELECT count(*), count(DISTINCT person_key) FROM face_prototypes;                 -- 139, 48

-- the named rows and their pids
SELECT key, face_person_id, enrolled_by, last_seen, merged_into, retired_reason, source, kind
  FROM entities WHERE key LIKE 'id:%';

-- THE FALSE ALARM: exact equality, which matches nothing ever
SELECT count(*) FROM face_prototypes WHERE person_key = ?;                        -- ('450ed9',) -> 0

-- the shape control, printed BEFORE the corrected join ran
SELECT person_key FROM face_prototypes LIMIT 3;                                   -- 'anon:<6 hex>' x3, rung-prefixed [values redacted]
SELECT face_person_id FROM entities WHERE face_person_id IS NOT NULL LIMIT 3;      -- '<6 hex>' x3, bare [values redacted]

-- THE CORRECTED SUFFIX JOIN
SELECT count(*) FROM face_prototypes WHERE person_key = ? OR person_key LIKE ?;
  -- ('450ed9', '%:450ed9') -> 12      ('dae668', '%:dae668') -> 12
SELECT count(*) FROM entities e
 WHERE e.key LIKE 'id:%' AND e.face_person_id IS NOT NULL
   AND EXISTS (SELECT 1 FROM face_prototypes p
                WHERE p.person_key = e.face_person_id
                   OR p.person_key LIKE '%:' || e.face_person_id);                -- 2 of 2
SELECT count(DISTINCT p.person_key) FROM face_prototypes p
 WHERE NOT EXISTS (SELECT 1 FROM entities e WHERE e.key LIKE 'id:%'
                    AND (p.person_key = e.face_person_id
                      OR p.person_key LIKE '%:' || e.face_person_id));            -- 46 of 48

-- the >=8-vector banks and what points at each
SELECT person_key, count(*) n, min(first_seen), max(last_seen)
  FROM face_prototypes GROUP BY person_key HAVING n >= 8 ORDER BY n DESC;          -- 5 banks: 12,12,12,12,10
SELECT key, merged_into, retired_reason FROM entities WHERE face_person_id = ?;
SELECT key, merged_into, retired_reason FROM entities WHERE key LIKE ?;            -- ('%' || <pid>,)

-- TONIGHT'S BANK
SELECT person_key FROM face_prototypes
 GROUP BY person_key HAVING min(first_seen) >= '2026-10-19T03:00'
 ORDER BY count(*) DESC LIMIT 1;                                                   -- 'anon:dae668'
SELECT key, merged_into, retired_reason, last_seen FROM entities WHERE key LIKE '%dae668';
  -- rung anon:, merged_into 'id:Siddhang', last_seen 2026-10-19T03:48:56.858Z

-- 450ed9, the pid id:Ryan points at
SELECT count(*) FROM face_prototypes WHERE person_key = '450ed9';                  -- 0 (bare; the trap)
SELECT key, merged_into, retired_reason, last_seen FROM entities
 WHERE key LIKE '%450ed9' OR face_person_id = '450ed9';                            -- 2 rows

-- lighting and the camera flags
SELECT json, updated_at FROM state WHERE key = 'room_now';
  -- lighting {'class': 'normal', 'mean': 0.4155}; camera 'ok'; camera_ok True; camera_dark_s 0.0

-- the identity churn in his half hour
SELECT json_extract(json,'$.event') e, count(*) n FROM ledger
 WHERE source = 'perception' AND ts >= '2026-10-19T03:19:00Z'
   AND (json_extract(json,'$.event') LIKE '%merge%'
     OR json_extract(json,'$.event') LIKE '%migrat%'
     OR json_extract(json,'$.event') LIKE '%mint%'
     OR json_extract(json,'$.event') LIKE '%enrol%')
 GROUP BY e ORDER BY n DESC;        -- object.re_mint 1923, person.key_migrated 39, person.minted 9
```

### 8a. Two readings of that block a reader must not take

**`object.re_mint 1923` IS NOT ABOUT FACES AND MUST NOT SIT BESIDE
`person.minted 9`.** It is the OBJECT tracker's re-mint rate, swept in because
the last query's predicate is `LIKE '%mint%'` -- wider than its subject. The
object re-mint rate is a standing, separately recorded condition of this box
(the tracker forgets an object sooner than the same object is next detected, so
a fresh key is minted on more than half of re-detections) and it says nothing
about a face, a bank or an identity. Only `person.key_migrated` **39** and
`person.minted` **9** are this note's figures. This is the
print-what-the-pattern-matched shape with the largest bucket belonging to
another subject entirely: the predicate is a convenience, the subject is
`person.*`, and the two are told apart here rather than in a reader's head.

**One form in section 5 is weaker than the SQL that ran.** Section 5's form
for the 205 is `WHERE face_person_id IS NOT NULL`; the literal carries `AND
face_person_id <> ''` as well, which matters on this store because sqlite3
renders `''` and NULL identically and an `IS NULL` filter would miss the empty
ones. The literal is the one the figure stands on.

**The `state` read selects a whole row, and its OUTPUT is not reproduced
here.** `SELECT json ... WHERE key = 'room_now'` is the query gx10-1 typed and
is on the page as the record; `room_now` carries fields this note does not
publish, so only the four the lighting refutation needs are quoted in its
comment (`lighting.class`, `lighting.mean`, `camera`, `camera_ok`,
`camera_dark_s`). A reader re-running it gets more than section 2.2 quotes, by
design.
