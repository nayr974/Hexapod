# Task 113: one person, N keys: measure the churn's cause, then re-identify (Phase 6's perception half, first slice; gx10-1 measures, the fix is ruled from the numbers)

Written 2026-09-26 by the planning session from results 111 section 7.2,
which measured the tracker's identity churn and MOVED it here: at GAP_S 30,
201 of 1,187 visits all-time (16.9 percent) and 75 of 387 in the last seven
days (19.4 percent) carry more than one person key, and EVERY ONE of them
resolved to at most one identity: one person becoming N keys, never a crowd.
Collapsing every recorded migration edge (`was_key`, `retired_from`, and
since task 111 the `tr:` to `anon:` edge) removes 4 of 201, so the churn is
between keys with NO recorded edge, which is a re-identification problem and
not a bookkeeping one. The worst visit (2026-09-13T05:25:54Z, 4,332 s) was one
person under 70 keys. Phase 6's base half is out of scope by Ryan's word
(REWRITE-PLAN 6.7); this slice is perception on the Mini's head camera and
needs no base.

## What this brief is and is not

It is a MEASUREMENT first. The code already carries three mechanisms that
should be joining these keys, and the brief does not guess which one is
failing:

1. Track resurrection (`track.py`): a dead track is kept in a graveyard for
   `GRAVEYARD_PURGE_S` (300 s) and a new detection within
   `RESURRECT_WINDOW_S` 30 s at `RESURRECT_IOU` 0.2 and `RESURRECT_MIN_COS`
   0.40 resurrects it; `TRACK_TTL_S` 4.0 is how long a track survives misses.
2. The anonymous ledger (`persons.py`): a new track's embeddings are matched
   against existing pids at `ANON_THETA` 0.48 (bracket 0.38 to 0.5,
   `ANON_THETA_PRE` 0.40 for provisional clusters), a new pid is minted after
   `MINT_FRAMES` 8 in `MINT_WINDOW_S` 5 s, `PROV_TTL_S` 10 s, and
   `consolidate()` merges pids whose prototypes agree (`CONSOLIDATE_MIN_COS`
   0.6, `CONSOLIDATE_MIN_PAIRS` 3, every 60 s).
3. The identity linger (`track.py:587`, rules 6): a known track keeps its name
   through a lost match, but the linger is NEVER inherited across a track
   (rules 4: a different person standing where a known track died must not
   inherit its history), by design.

So the churn is one of: (a) tracks dying and not resurrecting (the gap is
short and the face is in the same place, and a fresh `tr:` appears anyway);
(b) the ledger minting a fresh pid for a face it already holds (the two pids'
prototypes agree above theta and consolidate never merged them); (c) camera
motion or ingest gaps breaking association (head pans, frame drops); (d)
something not on this list. Part A tells which, with numbers, and Part B is
designed from them. Nothing in this brief changes the robot's behaviour until
Part B is ruled.

## Part A: the within-visit key-pair census (gx10-1, read-only, no restart)

Start from `bench/111/gx10-1/churn_per_visit.py` (read-only, `mode=ro`) and
its visit construction (episodes from `person.enter`/`reappear` to
`person.leave`, unclosed episodes closed at last event + 4.0 s, visits as
unions separated by less than GAP_S of nobody-present). Take GAP_S 30 and the
last 14 days as the population, the all-time count as the control in the same
run. For every CONSECUTIVE key pair (k_i, k_{i+1}) inside a multi-key visit,
record one row:

- `gap_s`: k_{i+1}'s first enter minus k_i's last event (negative means
  overlap, which is two tracks alive at once on one person, its own class);
- the two prefixes (`tr`, `anon`, `id`) and whether any recorded edge joins
  them (`was_key` on `identity_resolved` or `key_migrated`, `retired_from`);
- the ledger's answer for the two pids, from `persons_store`'s prototype
  tables read by the ledger's own loader (never a hand-written query over
  a table whose shape is guessed): whether each pid has prototypes, how many,
  and the BEST COSINE between the two pids' prototype sets (the ledger's
  `best_cos`, not a re-implementation), so a pair reads as "the ledger held
  both faces and they agree at 0.55" or "the second pid has no prototypes";
- the ledger's own record of merges and consolidations touching either pid
  (`merge_into`'s rows and the consolidate ledger), so a pair the ledger DID
  merge later is told from one it never looked at;
- camera motion across the gap: `state.body_pose`'s `yaw_deg` (the key is
  `yaw_deg`, gx10-1's read of 2026-09-26) is one replaced row with no
  history, so read the `body.pose` ledger rows in the gap window for the
  head's yaw at k_i's last event and k_{i+1}'s enter and the max excursion
  between; and the ingest fault rows (`camera_fault`, frame gaps, the
  1 Hz `tick_summary`'s frame counters) in the same window;
- the visit's identity (one resolved `id:` or none), as a count by prefix,
  NEVER the name: `id:` labels are people Ryan knows and the results file
  carries `id:<n>` numbering per visit, not the label.

Then the census: the distribution of `gap_s` (histogram at 0-4, 4-10, 10-30,
30-120, over 120, overlap); the fraction of pairs whose pids' prototypes agree
at >= 0.48, in [0.38, 0.48), < 0.38, and where one side has none; the fraction
of pairs with head motion over 10 degrees in the gap; the fraction with an
ingest fault in the gap; and the cross-tabulation of gap band against
prototype agreement, which is the table that names the lever: short gaps with
agreeing prototypes are (a) or (b) depending on whether a `tr:` appeared
(resurrection failed) or an `anon:` was minted (the ledger failed); long gaps
with agreeing prototypes are (b) at the consolidate step; motion or faults in
the gap are (c).

Record every number with the query, the row count it came from, and its
control. A pair census that returns zero for any band is shown a pair built
to land in it before the zero is believed (a fixture visit constructed by
calling the writer: `PeopleModel.tick` on synthetic tracks, per CLAUDE.md's
fixture rule). Results to `docs/results/113-person-churn-reidentification.md`,
the script and its tables to `bench/113/gx10-1/`; a table over 5 MB stays on
the box with its sha256.

Part A's read is the planning session's; Part B is written from it. Expected
shape, stated so it can be refuted: most pairs land in the 4 to 30 s gap band
with agreeing prototypes and a `tr:` successor, which would say tracks are
dying at `TRACK_TTL_S` 4 s under occlusion or a turned head and resurrection
is not catching them within 30 s (RESURRECT_IOU 0.2 fails when the person has
moved; RESURRECT_MIN_COS 0.40 fails on a profile). If instead most pairs are
`anon:` successors with agreeing prototypes, the ledger is minting duplicates
and consolidate's 0.6 floor is the lever. If neither, the cross-tabulation
says what is.

## Part A amended (2026-09-26 16:50Z; gx10-1's read of `best_cos`)

`Person.best_cos` (persons.py:401) maxes over the durable bank AND the
visit's transient `evidence`, and `evidence` expires with the visit. So a
cosine computed today over a pair from days ago is the BANK-ONLY agreement,
not the surface the ledger matched against when the pair occurred, and the
two differ exactly when a pid's evidence carried a face its bank never kept,
which is one of the candidate mechanisms. The cosine column is a
RECONSTRUCTION and the results say "the two pids' durable prototypes agree
at X today", never "the ledger saw them agree at X". Three things settled by
the agent, not assumed: whether a loaded historical pid's `evidence` is
empty (if so the bank-only reading is a hard limit, stated as one); the
symmetry computed on a sample in both directions, an asymmetry being a
finding about `evidence`; and `Provisional.best_cos` returning 0.0 on an
empty set, so the prototype COUNT travels beside every cosine and a pair at
exactly 0.0 is checked for which it is before it sorts into the disagreeing
band, which would inflate the very reading that points at the ledger's
minting. The pairwise figure is the composition `max over B's prototypes of
A.best_cos(b)`, stated as a composition.

## Part A.2: the synthetic sequence harness (gx10-2, in parallel with Part A; no live store, no restart)

Part A reads history and can only see what the store kept. Part A.2 asks
the CURRENT code directly which mechanisms are CAPABLE of turning one
person into two keys, by driving the deployed stages (the tracker in
`track.py`, the anonymous ledger in `persons.py` with an in-memory store,
`people.PeopleModel.tick`) on scripted detections and embeddings under the
live constants, with a fake clock. One scripted sequence per candidate
mechanism, each with a CONTROL that must produce exactly one key:

- occlusion: one face detected continuously, then absent for G seconds
  (G swept over 1, 3, 5, 8, 15, 30, 60), then back at the same bbox with the
  same embedding; control G = 0;
- displacement: absent for 5 s and back at a bbox displaced by D of the
  frame width (D swept over 0, 0.1, 0.25, 0.5), so RESURRECT_IOU's reach is
  measured, not asserted;
- profile: present continuously but the embedding drifts to cosine C against
  the first (C swept over 0.9, 0.6, 0.48, 0.38, 0.2), so ANON_THETA's and
  ANON_THETA_PRE's effect on a live track is measured;
- pan: the camera-motion shift (`CameraMotion.shift`) moves every bbox by
  the same displacement over 2 s while the face stays, with and without the
  compensation the tracker already has;
- frame gap: detections stop for G seconds with NO absence event from the
  ingest (a stalled camera), then resume;
- the known-identity variants of each (a gallery match on the track, so the
  identity linger's rules apply) beside the anonymous ones.

For each sequence: the keys per visit, the events emitted (by name, from
the writer's own `Event(` census), which mechanism joined or failed to join
(resurrection, ledger match, consolidate, linger), at which constant's
value the second key first appears. Every sweep's first row must read one
key (the control), or the harness is wrong before it is trusted; a sequence
that produces a second key is a mechanism the current code has, whether or
not history shows it. The harness is a test module under `tests/rules/`
(so Part B's changes run against the same sequences) plus a table in
`bench/113/gx10-2/`; results section in `docs/results/113`. Built by
calling the writers, never a hand-written row; constants read from the
modules, never retyped; the fake clock is the stages' own `clock=`
injection (the replay's pattern in `replay.py`). Part B's tests are this
harness with the sequences that Part A's numbers say matter.

## Part A READ (2026-09-26 17:26Z; results 113 at 7b87f853, gx10-1); the expected shape REFUTED 0 of 486; RULINGS

The lever is (d), a matching-SURFACE failure: 24 of 521 pids in the presence
history have ever held a durable prototype (the ledger's own loader and a
direct count agree; the join needed a suffix match, `$.pid` bare hex against
`person_key` `anon:<hex>`, an exact join returning 0 of 521), 360 of the 384
pids in the pair table hold none, and for 441 of 486 pairs there is no cosine
to take. The gate is `bank_is_open` (persons.py:186-214): a face is banked
only when the person is ATTENTIVE and has dwelt `ANON_WAKE_DWELL_S` 20 s,
the constant task 35 B.2 gave a second job without a second number, whose
docstring names the cost, "unmatchable by anything, for ever"; `Person.evidence`
dies at `PROV_TTL_S` 10 s and is never persisted. Ranked causes: no
comparable face 380 of 486; concurrency the embedding merge refuses by
design 126 (corrected overlap; a fork with both halves alive); the
consolidate PAIR count (`m*n >= 3` is structural, persons.py:971-973; only 38
of 486 pairs could satisfy it and the most-agreeing pair, 0.7256, cannot);
resurrection the smallest, 66 `tr:` successors and 11 in its band. My brief's
`gap_s` was wrong: `person.leave` lags the last sighting by a 42 s floor
(`PERSON_TTL_S` 30 + `PERSON_LEAVE_HOLD_S` 12), so the corrected column is a
lower bound (p50 -10.0 s to +10.8 s). Motion over 10 degrees on 127 of 142
pairs WITH a pose reading, UNKNOWN on 344 (the `body.pose` feed begins
2026-09-15, source `gateway`); ingest fault 1 of 486. Named limits: the
cosine is bank-only today, `evidence` loaded 0 on every pid, symmetry exact
on 34 pairs; the merge record is UNRECOVERABLE (`persons_store.load` seeds
`merged` with a three-field stub at :499-500 and `save` republishes it at
:680, so 48 of 48 records have lost `by`, `had`, `absorbed`, `refused`,
`rekeyed`; consolidate has no other sink); `person.key_migrated` reads 0
(the writer's mtime 15:18Z, perception's child 14:01Z). Smaller: `retired_from`
is on leave (26) and reappear (21) too; `$.detail` is NOT a path (room.py
flattens the Event, so `$.detail.was_key` is NULL for ever). The 14-day
population equals its control because the store holds 13.70 days, the 7-day
row proving the bound filters. Five instrument faults caught before
publishing, two of which had produced the run's most striking numbers.

RULINGS. (1) The three `docs/rules/perception.md` amendments in results
section 13 are APPROVED as written; gx10-1 applies them in one commit with
the source lines and Part A numbers, dated. (2) B.0, gx10-2, BEFORE Part B:
the merge record survives a restart (`persons_store.load`/`save` carry every
field of `ledger.merged`, and `consolidate` writes a record that names
itself), driven by a test that loads, saves and reloads a merge and reads
every field back, seen to fail on today's code; and `CONSOLIDATE_MIN_PAIRS`'s
docstring states that it counts pairs over the cross product, so `m*n >= 3`
is a precondition (no behaviour change yet). (3) A.3, gx10-1, cheap, read
only: for the 486 pairs, the predecessor's continuous dwell and whether it
was attentive, so the fraction whose face WOULD have been bankable at a
floor of 5, 10, 15, 20 s (with and without the attentive clause) is a
coverage curve for Part B's decision; the same for how many successors
appear within 30, 60, 120, 300 s of the predecessor's last sighting, for
the in-memory option below. (4) Part A.2's harness (gx10-2) adds two sweeps:
the bank floor (dwell at which the face is banked) and the lifetime of
`Person.evidence` in memory, each against the occlusion and displacement
sequences, so the two options below have measured effects before Ryan
chooses. (5) PART B IS RYAN'S DECISION and waits for him: the surface is the
problem, so no threshold fixes it; the options, stated in plain words on
his return list, are (i) bank a face sooner (a lower dwell floor, or
without the attentive clause), which keeps MORE FACES on disk of people
who were only briefly present, a privacy choice; (ii) keep the transient
`evidence` in MEMORY across the gap for longer than 10 s (up to the
graveyard's 300 s), which makes a returning face comparable within minutes
and persists nothing new; (iii) both. The concurrency forks (126) stay
refused by design unless he says otherwise. A.3 and A.2's sweeps put
numbers on each option before he is asked.

## B.0's site CORRECTED (2026-09-26 17:32Z; gx10-1, fa58cc78, verified here at the lines)

Part A attributed the merge record's loss to `save`; the source says the
READER drops it: `save` (persons_store.py:680) strips only `at` and keeps
everything else; `load` (:467-469) reads the stored map for `into` ALONE and
then (:499-500) `setdefault`s a three-field stub onto a fresh ledger whose
map is empty, so it always fires. The comment two lines above the
extraction (:464-466, "the map is restored onto the ledger as well as
applied here, so the NEXT save re-publishes it") is true of `into` and of
nothing else, the comment-versus-line fault on the very mechanism it
describes, and presumably why Part A read `save`. The two tellings are
indistinguishable from the rows (48 of 48 carry three fields either way);
only the source separates them. B.0's fix is at LOAD: carry the stored
record through instead of extracting one key, correct the comment; a fix
aimed at `save` would change nothing. The three rules amendments are
applied as new dated rows beside the carried ones (the file's convention),
no line deleted, this correction in the third row. A.3 running on the same
agent with the attentive clause read from source, dwell as the writer's
continuous notion (`DWELL_CONTINUOUS_GAP_S` 5.0), the 20 s + attentive cell
required to reproduce 360 of 384, and re-sighting measured off the last
sighting.

## Ryan's word (2026-09-26 17:33Z, verbatim): "Most of the face ids have been false positives unfortunately"

This changes Part B's order. The `id:` resolutions (gallery matches at
`MATCH_THRESHOLD` 0.4 cosine, top-3 mean, a RRRobot carry per gallery.py's
docstring) are mostly WRONG by the only ground truth there is, so: (1)
banking MORE faces (option i) into a matcher that mislabels would make the
robot wrong more often, not less, and is off the table until the matcher's
precision is measured and fixed; (2) Part A's "every multi-key visit
resolved to at most one identity" counted resolutions that may themselves
be false, so it is a statement about the labels, not about the people; (3)
the matcher's precision is measured BEFORE any re-identification lever:
A.4 (gx10-1, read-only): the distribution of the gallery's match score and
cosine on every `person.identity_resolved` row and every `known` vote the
store keeps (by `id:<n>`, never the name), the gallery's enrolled persons
and prototypes per label (as counts), how many enrolment prototypes each
label has and their age, and the score histogram against the 0.4 line, so
a threshold at which the known-true matches (Ryan's own, when he says
which) separate from the rest can be read if it exists; plus the count of
distinct `id:` labels ever resolved and how many of them Ryan enrolled. The
question to Ryan, asked once: which way the false positives run (strangers
named as a known person, or known people named as each other), and whether
he wants the robot to stop naming people until the matcher is measured. His
answer sets Part B.

## Ryan's second word (2026-09-26 17:35Z, verbatim): "Either my face in different lighting or a hallucination of background detail or a picture on the wall. Only a few were genuinely another person"

So the "face ids" are the PERSONS the robot creates, not the gallery's
labels: (1) his own face under different lighting minted as a new person,
which is Part A's surface failure seen from his chair (a face never banked,
or an embedding drifted past `ANON_THETA` 0.48, cannot be matched to him);
(2) the detector firing on background detail; (3) a picture on the wall
detected as a face; (4) a few real other people. Classes (2) and (3) are
PHANTOMS, and A.4 is narrowed to a check that the gallery is not also
naming them (the `known` votes' score histogram by `id:<n>` and how many
resolutions land on a pid that A.5 classes as static). A.5 (gx10-1,
read-only) is the PHANTOM CENSUS: for every pid the ledger has ever minted
(the presence history's 521 and the mint ledger's rows), the mint
metadata's bbox (`_mint_meta`, task 32's mint crops ledger, read for its
declared keys), the entity row's bearing over the pid's life (`entities`
yaw and its range), the pid's total dwell and sighting count, whether any
of its tracks was `motion_validated` (track.py:519; the motion guard gates
`unknown_stable` at :835 but, as a claim to verify, NOT the ledger's mint or
`PeopleModel.admitted`, since people.py and persons.py carry no reference
to it), its attentive fraction, and the brightness bucket; then the
classes: STATIC (bearing range under a few degrees over a long life, never
motion-validated) against MOVING, and how many of the 486 pairs and of the
521 pids fall in each. A static pid seen day after day at one bearing is
the picture on the wall, and its count is what a phantom guard would
remove. Zero in any class shown a fixture first (a scripted static track
through `PeopleModel.tick`). Part B then has two halves for Ryan's
decision, each with A.5's and A.3's numbers beside it: a PHANTOM GUARD (no
pid minted, or no person admitted, for a face that never passes the motion
guard, or that sits at one bearing past a stated time; the guard's cost is
a real person standing very still) and the RE-IDENTIFICATION of his own
face across lighting (the in-memory evidence hold, and possibly the bank
floor, weighed with the phantom count in view, since banking sooner banks
phantoms too unless the guard comes first). Order if both: the guard first.

## The phantom's mechanism, from source (2026-09-26 17:38Z record; gx10-1); what it does to Part A's framing

CONFIRMED: the motion guard reaches nothing that admits or mints. Every
reference to `motion_validated` in perception/: track.py:519 (the field),
:771/:777 (set when `len(centres) >= MIN_BBOX_MOTION`), :835 (`unknown_stable
and not motion_validated -> identifying`, the one transition it gates),
:882 (snapshot), :1193 (merge); people.py 0, persons.py 0. Both counters
that admit and mint ignore it (people.py:120-129): PRESENCE counts eight
DETECTIONS in five seconds on one track (`admitted`), IDENTITY counts eight
EMBEDDINGS clustering above ANON_THETA_PRE in five seconds (`_assign_one`),
and a picture on a wall satisfies both, its embeddings agreeing with each
other better than a real face's because nothing changes. The guard's
absence at :835 is reasoned for RECOGNISED tracks (:830-834, "recognition
is a far stronger real-face signal than motion"); an unknown static track
has no such protection and `unknown_stable`'s demotion exists for exactly
this case, so the project already decided a static unknown is not a person
and then admitted and minted it one layer down. THAT IS THE FIX SITE for
Part B's phantom guard: a coherent extension of an existing decision, not a
new policy. WHAT RYAN'S WORDS DO TO PART A: results 111's "every one of
them resolved to at most one identity: one person becoming N keys, never a
crowd" admits a second reading on the same rows, one person PLUS n
phantoms, since a phantom resolves to no identity and is consistent with
"at most one"; a consecutive key pair may be person-to-phantom. If A.5 finds
a substantial static class, some fraction of the 486 pairs is not churn but
the tracker correctly reporting two different things, the surface finding
(24 of 521) stands on its own, the denominator for any re-identification
acceptance changes, and results 111's headline sentence gets a dated
correction. A.5 therefore reports the 486 pairs split by whether EACH SIDE
is static or moving. Two checks the agent verifies rather than assumes:
what `centres` measures and `MIN_BBOX_MOTION`'s value, because a wall
picture under a PANNING head moves in image coordinates and a bbox-motion
test may validate a static object whenever the robot turns (head motion
over 10 degrees in 89.4 percent of readable gaps), so STATIC is defined
against the pid's bearing corrected for head yaw where a pose exists, and
for the historical population (D.1's columns on 66 rows only) the
correction is unavailable and is a named limit. A.3 running; A.5 follows on
the same agent.

## The motion guard IS a picture-frame discriminator, and the two eras (2026-09-26 17:41Z record; gx10-1)

Both checks resolved from source and live counters. TODAY the compensation
is real: tick.py:1172 constructs `HeadPoseMotion(pose)` for the
`TrackManager`, and `Track.translate` (:700-710) shifts the bbox, the whole
centre history and the landmarks by the camera-motion delta, so a wall
picture under a pan does not accumulate centre spread. `MIN_BBOX_MOTION_PX`
5.0 carries upstream's own reason, "picture frames and other static YuNet
hallucinations never cross this bar" (presence.py:1146-1150 via
pixel_scale.py:70, rescaled 0.8333x), `MIN_BBOX_MOTION_SAMPLES` 4, once set
stays set. The newest tick_summary (17:38:59Z): `persons.tracker.camera_motion`
shifts 180,310, skipped_no_pose 40, bumps 27,749; per-process cumulative
(3.62 h at 14 Hz is about 182,500 ticks). So the tracker ALREADY HAS the
phantom discriminator Ryan needs, designed as one, and only `unknown_stable`
consults it. BUT `HeadPoseMotion` degrades to `NoCameraMotion` (0, 0) when
the pose is missing or older than `POSE_STALE_S` (track.py:460-465), the
camera-motion counter is absent on 3,353 of 19,584 tick rows, and the pose
feed begins 2026-09-15T00:11:42Z against presence history from 09-12: in the
uncompensated era a pan moved a static object's centre far past 5 px, so a
wall picture WOULD have been motion-validated, and once set it stays set.
Consequences for A.5, adopted: STATIC ("never motion_validated") is a LOWER
BOUND on phantoms, said in those words; every class split at
2026-09-15T00:11:42Z with a pid spanning the boundary its own third group;
`motion_validated` lives in the track's snapshot dict (track.py:882) and if
that snapshot is not persisted the discriminator is a named limit for the
historical population, not a column; where a pose exists STATIC is against
the head-yaw-corrected bearing. For Part B: `skipped_no_pose` (40 in
180,310 today) is the instrument for how often a guard built on motion
compensation would be blind; the degradation is silent, so the guard reads
the counter rather than trusting the mechanism. The guard's shape sharpens:
admission and the mint consult `motion_validated` for UNKNOWN tracks, the
constant and its reason already in the tree.

## The guard's cost, priced before the landing (2026-09-26 17:43Z; gx10-1's addition, adopted)

"Admission and the mint consult `motion_validated`" suppresses a genuinely
still person: the flag needs 4 centres and a 5 px range, admission fires at
eight detections in five seconds, and a real person sitting still or far
away may not have crossed the bar by then; under the guard, no row, no
sighting, no presence (people.py:475-481), and `gates.py:476-478` turns an
uncounted room into silence. Task 35 Part C REMOVED a mint-based floor from
admission for exactly this shape (a person in profile never admitted). So
the two halves are priced separately: the MINT is the safer half; ADMISSION
is the half that can blind the robot to a still person. The control that
prices it, added to A.5: the static/moving classification over the pids
that RESOLVED to an identity (the strongest evidence of a real person the
store holds), beside the phantom classes, with the era split and the same
lower-bound caveat; near zero never-validated means the guard is nearly
free at admission, appreciable means it belongs at the mint only. One
caveat on the control, from Ryan's own word: a wall picture OF him could
resolve to his id, so a resolved pid that is also STATIC over a long life is
read as a candidate picture, not as a still person, and counted apart. Ryan
then chooses between two numbers rather than agreeing to a mechanism. The
rule is the gate's-cost-is-the-union rule; the existing population here is
his own presence.

## A.3 READ (2026-09-26 17:48Z record; gx10-1, 0e4243de): the options cover different pairs, and the largest class is neither; RULINGS

Classes off `_expire_evidence`'s own predicate (persons.py:921-931), n 486:
A, the surface was still LIVE when the new key was made, 164 (33.7 percent),
neither option binds; B, alive under today's 10 s, 61 (12.6), already
covered; C, a longer in-memory hold reaches it, 100 (20.6), option 2's
entire reach; D, past 300 s and needs a bank, 18 (3.7), of which ONE is
bankable even at a 5 s floor; UNKNOWN, no last-sighting stamp, 143 (29.4).
OPTION 1 (bank sooner) barely moves it: 20 to 5 s makes the predecessor
bankable on 17 more pairs of 486 (3.5 percent); to 10 s, 4; to 15 s, 2; the
dwell distribution is bimodal (p50 3.46 s, p75 223.2 s), every floor between
sits in an empty middle; and its unique contribution over a 300 s hold is
ONE pair. OPTION 2 (hold `evidence` in memory) buys 24 more at 30 s, 62 at
60, 84 at 120, 100 at 300, persisting nothing. Both are ceilings: the
cosine must still clear ANON_THETA 0.48, and Part A found 33 of 34
both-banked pairs below 0.38 today. CLASS A's split names the real lever:
120 `anon:` successors (a new pid minted BESIDE a live one: the match failed
at theta, or rules 4's concurrent-detection exclusion at presence.py:1597-1602
refused the join), 22 `tr:` (no pid minted, the mint floor), 22 `id:` (a
rekey, not churn). The attentive clause is UNMEASURABLE and reported as
that: `$.attentive` is NULL on all 3,720 presence rows (published only to
faces.json, rewritten per tick, no history), so every option-1 figure is
the without-attentive column, an upper bound. The anchor reproduced: 20 s
without attentive gives 72 of 384 pids against 24 holding a bank,
consistent with a conjunction whose other clause is unmeasured. The 42 s
lag confirmed empirically: min(present_s) over 933 leave rows is 42.001,
none below 42.0. Two instrument faults caught: a successor stamp taken from
the first leave at or after the enter without checking it belonged to the
episode (one reconstruction 83,618 s out; a failing stamp is now refused);
and my four bands, taken literally, reported what a hold would COVER as what
it would BUY (`<= 30 s` is 85 pairs; the truthful buy at 30 s is 24), so
today's 10 s horizon leads the table and every buy is the open interval
above it: a band table is asked for as increments over the current
setting. Cheapest item: `AnonLedger.absorbs` and `.bank_withheld` (the gate
said yes / no; persons.py:572, :577, in describe() at :1238-1239) appear in
0 ledger rows against a control counter at 17,706, so publishing them into
`tick_summary.stage_counters['persons.ledger']` answers option 1 directly
from the next day.

RULINGS. (1) The recommendation to Ryan: option 1 is not worth its privacy
cost (one pair over option 2; 17 of 486 at best); option 2 at 300 s is
cheap, persists nothing and reaches a fifth of the pairs, and is
RECOMMENDED, with the phantom guard at the mint ahead of it; but the real
lever is class A, why a face the ledger held live did not match (his face
under different lighting, in his words), and that is not answerable from
history because the rejected match's score was never written. (2) B.0.1,
gx10-2, one line: publish `absorbs` and `bank_withheld` into the ledger's
stage counters; rides the perception publish the tr edge waits for. (3)
B.0.2, gx10-2, the instrument Part B needs: a ledger row per MINT
(`person.minted`, declared in both row_keys, counts only, no embedding)
carrying the best cosine against every LIVE pid at the moment of minting,
the number of live pids, and the refusal reason (`theta`, `concurrent`,
`none_live`), so class A splits into its two mechanisms from the next day
forward and ANON_THETA's effect under lighting is a distribution, not a
guess; fixture by calling `_assign_one` and `_mint`, seen to fail first. (4)
A.2's embedding-drift sweep is now the important one: at what cosine a live
pid's own face is refused and a new pid minted, and whether the concurrent
exclusion fires when the OLD track is still alive under the new detection
(a fork), which is class A's `anon:` mechanism synthetically. (5) UNKNOWN
143 stays named; nothing is imputed.

## A.5 READ (2026-09-26 18:10Z record; gx10-1, 4c087e00); the store corroborates Ryan; RULINGS

Of 517 pids with a presence record, 468 have a span of 45 s or less and 210
a span of exactly zero (one event ever); the 39 s mode is enter-to-leave for
a pid seen once (42 minus the 3 s unknown hold), by construction. Geometry:
single linkage over 778 entity bearings gives 132 clusters but size is not a
site (the largest, 247 pids, spans 14.56 degrees); a SITE (three or more pids
within 3x the local bar) gives 57 sites, 311 pids, the largest tight ones at
-48.3, -44.9, -44.0, +45.6, +39.7, +38.5 degrees on a lens of half-width
48.44, the extreme edge, with 0 resolved pids in any and a median life of
39 s; all 5 resolved pids sit within 40 degrees of the axis. Four
corrections to my terms, two verified by gx10-1 before relaying:
MIN_BBOX_MOTION_PX is 4.1667 rescaled, not 5.0; D.1's four pose columns are
on 67 OBJECT rows and 0 of 871 person rows, so the head-yaw correction is
unavailable for the whole person population and every A.5 bearing is
camera-frame; STATIC is an UPPER bound on phantoms, not the lower bound I
ruled (two bearing samples can only under-state motion; the flag itself is
not a column); and "present across days with no conversation" can never
fire (he spoke every day), the usable form being the gap to the nearest
turn. THE FIND: `motion_validated` is not persisted but IMPLIED: track.py:835
demotes `unknown_stable` unless the flag is true, and mint.json carries
`status`, so a mint at `unknown_stable` necessarily moved; 78 of 130 mints
prove it (45 post-compensation), `known` bypasses the guard, `identifying`
implies nothing (UNKNOWN on 52, never False). So the MINT GUARD NEEDS NO NEW
FIELD: a mint requiring `unknown_stable` refuses 52 of 130 mints at no row,
no sighting, no presence; and STATIC is 7 of 55 decidable pids (12.7
percent), the same number bounding what an admission guard would refuse
and catch, supporting the guard at the mint. The third class fires on ONE
pid: resolved to his identity once over a 6.4 h life with the nearest turn
1 h 38 m away, the only resolved pid whose every stamp is beyond 420 s from
any turn, and results 35 had already recorded that pid resolving to him
"while clearing nothing at the 0.6 absorb bar": the strongest CANDIDATE for
the picture on the wall, not a finding. Limits stated: 705 of 810 pids are
UNDECIDABLE (673 because the mint ring dropped the bearing), so the 486
pairs cannot be split by phantom class at this coverage; the resolved
control is n 5 and structurally blind (`mint_crops.drop` deletes on
resolution); lighting per pid is held only for the 24 banked. Two
instrument notes: `entities.ts` equals `last_seen` on 459 of 778 person
rows, so `entity_life_s` reads about zero and is kept as a named-limit
column; the must-fail control was first written vacuously over an empty
list (task 35's R2/R4 fault) and now asserts 393 real writes first. For
Ryan: the robot has minted 517 people, 468 seen under 45 seconds, 311
clustering at 57 fixed points, the biggest at the very edge of its vision
where nobody has ever been recognised.

RULINGS. (1) A.4 is STRUCK: at 7 decidable static pids there is nothing to
narrow against, and Ryan's word already says the ids are minted persons.
(2) The mint guard for Ryan's decision is the no-new-field form: a pid is
minted only for a track at `unknown_stable` (motion validated) or `known`;
an `identifying` track keeps being counted present and mints when it
moves; cost, a real person's pid arrives later, never never; A.2's phantom
and slow-person sequences price it synthetically. (3) B.0.1 is gx10-1's
(already in a worktree); gx10-2 drops it and keeps B.0, B.0.2 and A.2. (4)
The one candidate pid is put to Ryan as a question about the room (is there
a picture with a face at the far left edge of the robot's view), never as
a label. (5) The bearings' camera frame and D.1's absence on person rows
are a named limit; extending D.1's four columns to person rows is a later
item, not this task's.

## The mint guard's third cost: IDENTITY, not presence (2026-09-26 18:12Z; gx10-1, adopted)

"Mint only for `unknown_stable` or `known`" costs no presence but can cost
identity: `motion_validated` needs 4 centres and a 4.1667 px compensated
range, so a person sitting still or far enough back that their sway is
under four pixels never reaches `unknown_stable`, is counted present, and
gets no pid, no bank, no prototype, and no possibility of being recognised
on a later visit; the robot would know somebody is there and be unable to
learn who. The guard selects against the visitor who sits down, the long
tail of A.3's bimodal dwell. Weaker than it sounds, both halves in front of
Ryan: the bar is once-ever over the whole track on the compensated centre
(a head turn, a shift in the chair), which is why upstream chose it as a
picture-frame discriminator; and 104 of 130 mints were attentive with 78
proving motion, attentiveness and motion not being independent for a real
person. RULED: B.0.2's `person.minted` row also carries the track's `status`
and `motion_validated` at the moment of minting, so one day of rows says how
many real mints are `identifying`-only, the count the guard would refuse,
measured rather than argued. The framing for Ryan is three costs and one
benefit: about 52 of 130 mints refused at no presence cost; at most 12.7
percent of decidable pids caught as static; a possible identity denied to a
person who never moves four pixels, unquantified until B.0.2 has a day of
rows. Recommended sequence if he would rather not choose blind: B.0.1 and
B.0.2 land at the next perception publish, one day of rows, then the guard.

## gx10-2's check-in (2026-09-26 18:43Z record): B.0 and B.0.2 built, A.2 partly; three commits local pending one receipt; two spec corrections; two findings that bear on Part B

Local on gx10-2, unpushed until the merge receipt returns: 8fb1d89d (B.0 and
A.2; 6,593 passed, three orders at 6,618 in 225 files), 3dd4bf48 (B.0.2;
6,599, 6,624), 6ea7bfb2 (the merge with A.3 and A.5, receipt running). The
results 113 conflict resolved by keeping both boxes' parts in task order.
B.0 DONE at the reader as corrected (load carries the whole record; the
:464-466 comment corrected; `merge_into`'s records carry `by`;
CONSOLIDATE_MIN_PAIRS documented as a cross-product count); four mutants, 0
holes, mutant one being today's code. B.0.2 DONE with the added fields:
`best_cos`, `best_pid`, `best_was_live`, `live_pids`, `theta`, `reason`,
`status`, `motion_validated`, assembled in `PersonsStage` because the ledger
knows the cosine and the tracker knows the status. TWO SPEC CORRECTIONS,
mine: (1) `reason` has TWO values, not three; the mint path cannot refuse for
concurrency (`_live_tokens` is consulted only in the merge and consolidate
paths, :915, :1007, the whole span checked), so `concurrent` would have been
a value with no writer, the fault this task exists to fix; `best_was_live`
carries the fact instead. (2) The best cosine over live pids was NOT
computed at all before (`_assign_one` continues past each pid under its bar
without keeping the score), so B.0.2's number did not previously exist even
in memory. A.2 built: the harness over the deployed stages; occlusion,
displacement, coarse drift, pan compensated and not, frame gap,
dwell-then-gap, the phantom and its pan variant, the bank floor and the
evidence lifetime, a test module, tables, results. NOT built, next in this
order: the FORK variant, the DENSE drift sweep, the mint-guard pricing pair.
TWO FINDINGS: (a) an occlusion splits the pid at PROV_TTL_S, not at the
tracker's miss limit: 8 s of no detection is one pid, 12 s is two, on a
track the tracker never lost, and the pair is joined only by task 111's
`was_key` edge, so the 486 pairs were counted on a store that could not
record this join (a line for A.3's population note, gx10-1). (b) A picture on
a wall is minted at tick 8 (1.0 s), admitted, entered, and holds a durable
prototype after 50 s with `motion_validated` False throughout; under a head
pan the blind band is exact: `VIEWPOINT_SHIFT_PX` 0.8333 px is the gate below
which a shift is NOT applied and `MIN_BBOX_MOTION_PX` is 4.1667 px, so a pan
too slow to compensate still validates a picture as a moving person, and A
GUARD CANNOT REST ON THE MOTION CHECK ALONE. RULED: Part B gains a second
candidate beside the mint guard, B.1, the tracker carrying the sub-threshold
residual of the camera-motion shift across ticks (so a slow pan accumulates
to a shift instead of being dropped tick by tick), which would make the
existing picture-frame discriminator sound under slow pans; A.2's pan
variant prices it: with the residual carried, does the phantom stay
unvalidated through a slow 10-degree pan, and does a real person still
validate. Whether the guard is worth landing without B.1 is part of Ryan's
decision, stated with the blind band's width.

## B.1 is a PREREQUISITE, not a candidate (2026-09-26 18:48Z; gx10-1, 5e95a5c1, results 113 section 14; RULED)

Mechanism verified: `HeadPoseMotion.shift` advances its reference
unconditionally (`previous, self._last = self._last, pose`,
body_pose.py:536-572), so the pose delta is consumed whether or not it is
applied, and track.py:955 discards it below the gate; the sub-threshold
residual is LOST, not accumulated. The band through the writer's own
`pose_shift_px` on the 1920x1080 decode: VIEWPOINT_SHIFT_PX 0.8333 px is a
per-tick yaw of 0.05721 degrees, at 14 Hz a pan of 0.8010 degrees per
second, so ANY PAN SLOWER THAN 0.80 DEG/S IS NEVER COMPENSATED, and
MIN_BBOX_MOTION_PX 4.1667 px is exactly five sub-threshold ticks, so a static
object crosses the motion bar in 0.357 s under such a pan. That regime is a
slow scan or a drifting hold, most of what this robot does. It also weakens
A.5's evidence: the 45 "post-compensation" mints prove the bbox moved while
a pose was applied, not that every tick was compensated; `unknown_stable`
proves motion of the bbox, attributable to the subject only above 0.80
deg/s. The phantom COUNT stands (468 of 517, 57 sites) since it never
touched the flag. RULED: a guard built on a flag a slow pan can set would
refuse real people and admit pictures, the wrong error in both directions,
worse than the status quo; so the sequence to Ryan is B.0.1 and B.0.2
(instruments), then B.1 (the residual carried across ticks so slow pans
compensate), then the mint guard, B.1 a prerequisite; if B.1 proves
expensive the guard needs a signal a pan cannot fake, the pose-corrected
bearing, which is D.1's columns extended to person rows. A.2's pan variant
with the residual carried prices B.1 first.

## B.0.1 merged on gx10-1 (2026-09-26 18:58Z record; local 61280ca5, push waiting on test-orders); a worktree hazard for CLAUDE.md; B.0.3 RULED

`absorbs` and `bank_withheld` move into the `counters` dict inside
`AnonLedger.describe()` (persons.py:1323, :1332) and out of the top level,
so `tick.PerceptionTick.stage_counters`'s walk keys them under
`stage_counters["persons.ledger"]` with no name list; tick.py's stale
docstring claim about describe() repaired. Live tree after the merge: lint
clean, 6,571 passed, 0 anchored failures; +233/-11 across persons.py,
tick.py and two test files; no overlap, no deletions. The must-fail taken
properly: with only persons.py reverted, four anchored FAILED lines with
KeyError on each key, baseline green first, the file restored and
sha256-verified. Both arms of the conjunction driven, the withheld case
withheld for a STATED reason (yaw 0.5 outside the attention gate and inside
the embed gate, dwell asserted past the floor, so only `attentive` holds
it). Row-keys: not declared, a positive ruling (stage counters are a
plumbing fault, not a spelling one; the round trip asserts the top level).
Six corrections to gx10-1's own brief, one a hazard: `UV_PROJECT_ENVIRONMENT`
alone is necessary but NOT sufficient in a worktree, since with cwd inside
it `uv run` would sync the worktree's members into the LIVE venv, rewriting
its `.pth` files to point at a tree about to be deleted; the pair is
`UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1`, with the four `.pth` sha256s as
the instrument (unchanged across every gate; the unguarded case not tested,
stated). The others: body_pose.py:594 is an increment, the publishes are
:402/:616; persons.py:572/:577 are initialisers, the increments :691/:694;
the task 111 precedent was an event name, not a counter; and the control
counter read 17,701, 17,706, 17,768, 17,770 at four times, a monotone count
each right for its moment. Two limits: untested on the robot until the
perception restart (the first valid row is the new child's own); and
`bank_withheld` is a conjunction's single "no", not split by arm. RULED
B.0.3 (gx10-1, after the push): split `bank_withheld` into
`bank_withheld_dwell` and `bank_withheld_attention` (a third for both, or
the two exclusive of each other with the both case named), because those
are the two halves of the identity cost; same discipline, must-fail per arm,
rides the same perception publish. The stale results 113 line (A.3's
section citing persons.py:1238-1239) is gx10-1's to fold when it next
touches the file.

## B.0, A.2 and B.0.2 ON ORIGIN (1843db50); B.1 PRICED and RULED (2026-09-26 19:10Z record; gx10-2)

Merge receipt green: lint clean, 6,599 passed, three orders at 6,624 in 225
files. B.1 priced in the harness only, at the deployed 14 Hz: today a
picture on the wall is validated at every pan rate below the gate (1.571 s
at 0.20 deg/s, 0.857 s at 0.40, 0.500 s at 0.79) and never at 0.81 and
above; with the residual carried the picture is NEVER validated at any
rate; a real person validates at every rate at 0.571 s against 0.286 to
0.571 s today, the worst case 0.285 s later, asserted under half a second.
B.1 is not a trade: it removes the phantom path entirely for a quarter of a
second of validation delay at the fastest pans. The 0.80 deg/s reproduced
from the code side after a correction of gx10-2's own: VIEWPOINT_SHIFT_PX is
a PER-TICK threshold, so the angular rate it corresponds to depends on the
pull rate (0.05721 deg per tick is 0.4577 deg/s at 8 Hz, 0.5721 at 10 Hz,
0.8009 at the deployed 14 Hz); the blind band widens as the robot looks
faster, so a future pull-rate change moves it without anybody touching the
threshold; the harness takes the rate as a parameter and prints it on every
row. Implemented entirely inside a `CameraMotion`, the seam TrackManager
already takes (hold what is below the gate, add it to the next tick, emit
when it crosses), the threshold imported. RULED: B.1 is a DEFECT FIX (a
measured delta discarded rather than carried) with no behaviour trade, so
it does not wait for Ryan's decision: gx10-2 builds it in perception behind
the same seam, tests seen to fail on today's code at 0.79 deg/s and to pass
at 0.81 both ways, the harness's table re-run against the real module, and
it lands at the perception publish with B.0, B.0.1, B.0.2 (and B.0.3 when
gx10-1 has it), perception first; Ryan may veto on return. The policy
choices (the mint guard, the in-memory hold) still wait for him. B.1's
harness rows land with the fork, drift and guard-pricing sequences in one
receipt; no separate push needed.

## B.0.1 ON ORIGIN as a35c9e69 (2026-09-26 19:25Z record; gx10-1); two faults of gx10-1's, self-reported

The rebase flattened the merge 61280ca5, so a35c9e69 is the hash for the
record (test-orders three seeds green at 6,593 in 224 files). Both keys
present in origin's persons.py, inside the counters dict (now seven members)
and OUT of the top level (an AST read of describe()'s returned dict); the
tick.py and test changes survive. FAULT 1: before removing the worktree,
gx10-1 printed a content comparison that read `DIFFERS:
perception/src/perception/persons.py` and the removal ran anyway, its `if`
gating only on dirty and cwd-holders; the third verification-that-did-not-
gate of the session (the newline-for-&& commit, the 29-versus-31 sweep).
Nothing lost, established four ways: the DIFFERS was gx10-2's 1843db50
arriving in the same rebase (+53 lines, B.0's load fix and merge_into's
signature). FAULT 2: the receipt was taken on 61280ca5's tree, the rebase
merged gx10-2's B.0, B.0.2 and A.2 underneath, and the push went out BEFORE
the union was re-tested, so for about twelve minutes origin carried a
combination neither box had exercised (gx10-2 had tested 6,599 on its side,
gx10-1 6,571 on its own); retaken on the union: lint clean, 6,604 passed, 0
anchored failures. Nothing broke, which was luck. Recorded in CLAUDE.md's
receipt rule: the union is tested BEFORE the push, never after. B.0.3
accepted with the both-case named rather than double-counted (a conjunction
closed by both arms is one "no"); the stale results 113 citation folds into
the same touch (:1374/:1383 inside counters). Manifest for the perception
publish: B.0, B.0.1, B.0.2, B.1, B.0.3, the tr edge's writer; perception
first, then the gated brain restart for the reader and the rhythm route.
/dev/shm back to 911M.

## B.1 BUILT and ON ORIGIN (2026-09-26 20:31Z record; gx10-2: 8aa73c47, merged 3209ca8d); the three sequences priced; RULINGS

Union receipt before the push (B.0.1 had landed under it): lint clean, 6,619
passed, three orders at 6,644 in 225 files. B.1: the residual is held until
large enough to apply, then applied in full; total rotation over any span
unchanged, arriving in fewer larger pieces; a pose gap drops the residual
with the reference; threshold imported. Against the REAL module at 14 Hz the
picture is never validated at any rate and a real person validates 0.285 s
later at worst. Six mutants, 0 holes, mutant one today's code; two real gaps
closed (the sequence test had exercised only the stand-in; `last_shift`
reports what was APPLIED, gx10-2's own comment wrong); the conservation
invariant is `emitted + pending == went in`. gx10-2 built B.1 first and then
priced the sequences against the real module, stated. THE THREE SEQUENCES:
(1) the FORK does not mint: two boxes far enough apart are two TRACKS (the
tracker's IOU_MATCH) and the ledger still matches the second against the
live pid and keeps one; two pids appear only when the embedder disagrees
(60 px: 1 track 1 pid; 140 and 400 px: 2 tracks, 1 pid same face, 2 pids
different face). So A.3's class A (164) is NOT geometric; it is on the drift
path. (2) The DRIFT splits at cosine 0.43 while ANON_THETA is 0.48: a face
below theta is still matched against the visit's `evidence`, filled by every
generous match, so the cosine at which a person stops being themselves is
where the evidence stops carrying them, lower than the constant and not
derivable from it; a threshold change aimed at 0.48 aims at a number that is
not the one deciding, and the in-memory hold and theta are ONE lever seen
twice. (3) The MINT GUARD's price, none of it built: a picture on the wall
minted today at 0.571 s, under the guard NEVER; a slowly moving real person
minted today at 0.571 s, under the guard at 3.143 s (2.571 s late); presence
does not move, both enter the room at 0.571 s, since admission counts
detections and has nothing to do with the mint. Process note: the
file-restore hazard bit a third time (an audit harness restored a snapshot
predating a comment fix; caught by a diff); the harness snapshots at its own
start now. gx10-2's A.2 list is empty.

RULINGS. (1) A.3's class A is annotated as the drift path (gx10-1's next
touch of results 113), and the sentence for Ryan is that his face under
lighting is the whole of the largest class. (2) The perception publish goes
when B.0.3 lands: B.0, B.0.1, B.0.2, B.0.3, B.1 and the tr edge's writer,
perception first, then the gated brain restart for the edge's reader and
the rhythm route; gx10-1 takes it at that point without further word. (3)
For Ryan, the decision is now two numbers each: the mint guard, a wall
picture never minted against a stranger's id arriving about 2.6 s later
with presence unchanged; the in-memory hold, about a fifth of the pairs
joined and nothing persisted, and since it is the same lever as theta the
hold length is the knob, not the constant. (4) gx10-2's next, Ryan-
independent: B.2, D.1's four pose columns on PERSON rows in `entities` (the
writer in perception's room or people fold, the same `yaw_frame` discipline,
the same migration-less path if the columns already exist on the table, a
fixture by the writer), which gives the guard's fallback signal a pan
cannot fake and the console's person page its bearing; then a structure
pass over its own sections of results 113 so the file, not these messages,
is the record of A.2 and B.1.

## B.0.3 green on gx10-1, the union receipt running (2026-09-26 20:52Z record; local e3246fd6 merged at 66150a31, push pending order 3 of 3)

gx10-1 discarded a 19-minute receipt on B.0.3 alone when B.1 arrived,
stopping its own transient unit through the unit and taking ONE union
receipt over B.0, B.0.1, B.0.2, B.0.3 and B.1 (lint clean, 6,627 passed, 0
anchored failures; orders running at 6,649 in 225 files, no source mtime
inside the gate's window). B.0.3's substance: `bank_withheld_dwell`,
`bank_withheld_attention`, `bank_withheld_both` (the family's
`<thing>_withheld_<reason>` convention), `bank_withheld` kept as the TOTAL so
no reader changes meaning; the decider moved down into a new
`bank_gate_arms()` that computes each arm once and owns the only place the
conjunction is written, `bank_is_open` keeping its name, signature and bool
(a richer return rejected because bench/113/gx10-1/bank_floors.py:770
asserts `== bool`, one line of 44 grep hits deciding it). Five mutants, each
seen to fail on a green baseline; the pair worth carrying: double-counting
`both` is caught by the disjointness invariant, wiring the arms to each
other's branch is caught only by the per-arm tests asserting the OTHER
condition's state. Two corrections by the agent: `bank_is_open` is at :196
with its conjunction at :224 (the stale :214 inherited from results 113 and
bank_floors.py); and `bank_withheld`'s population is NARROWER than "the gate
said no": the increment at persons.py:716 sits inside `best_cos >=
ABSORB_MIN_COS` (:704) inside `best_pid is not None`, so the three arms
partition observations that matched a person and cleared 0.6, not every
observation; a mint banks nothing and is not counted, nor is the identity-
linger path; the comments and a test bound say so, and the identity cost is
read off these counters with that population in view. One fault of
gx10-1's: a backtick fragment in a `git commit -m` ran as a command and ate
the word `both` from 66150a31's message (CLAUDE.md's 2026-09-20 fault; the
log not rewritten; the lapse was from `-F -` heredocs to `-m` for one
merge). The two A.3 lines will fold in with the publish's step line, with
gx10-1's framing adopted: the hold and the constant reach Ryan as ONE lever,
not option 2 plus a threshold.

## THE PERCEPTION PUBLISH AND THE BRAIN RESTART TAKEN (2026-09-26 21:07Z record; gx10-1's step lines 21:01:47Z and 21:04:38Z; tree 1690488c)

Union receipt BEFORE the push (lint clean; 6,627 passed; three orders at
6,649 in 225 files; no source mtime in the window) covering B.0, B.0.1,
B.0.2, B.0.3 and B.1; pushed with `--no-rebase` so 66150a31 survives.
Perception: child 2695169 to 3577175, NRestarts 0, knobs off its environ
unchanged. Brain: gate 21:04:37.852Z all four OPEN, child 2772038 to 3581007,
3 fds on the store, knobs unchanged, schema 17, one tree for both units,
perception first. LIVE and read from the new child's own first row
(21:02:49Z): persons.ledger carries ten counters where there were five
(absorbs, bank_withheld, _dwell, _attention, _both added), all zero with the
zero attributable (room_now.people 0 with json_type integer; no presence row
since 2026-09-25T18:19Z; an empty room, not a dead writer). LIVE but
UNEXERCISED, reported as untested rules: `person.minted` and
`person.key_migrated` read 0 all-time and since the restart; both need a
face; the first face exercises three things at once for the first time. The
rhythm route is the clean before-and-after: 404 then 200 against the same
two 200 controls. Two owed items: (1) gx10-1 printed "units-install needed"
and restarted anyway, the third act-past-a-check today; resolved as a wrong
CHECK, since every directive of deploy/perception.service is byte-identical
to the installed one and the 27-line difference is D.7's comment block; a
whole-file diff on a unit flags comment drift and trains the reader to
ignore it; the comparison is directives only from now on. (2) B.1's
residual is not observable from the tick row: `HeadPoseMotion.counters`
still publishes shifts, skipped_no_pose and bumps (814/0/0 on the new
child), and a bump from one large shift is indistinguishable from one from
accumulated residual. RULED B.1.1, gx10-2: a `bumps_from_residual` (or
`residual_carried`) counter in HeadPoseMotion's counters, must-fail first,
rides the next perception publish with B.2; the finding was that a blind
band existed and nothing could see it, so the fix carries its own witness.
gx10-1 next folds the two A.3 lines into results 113.

## Option 2 is a PAIR of constants, and has no privacy cost (2026-09-26 21:10Z record; gx10-1, 85dd5381, results 113 section 15)

The 0.43 is a named constant with a stated purpose, not a sweep artefact:
`bar = self.theta - ANON_HYSTERESIS_OFFSET if recent else self.theta`
(persons.py:793; ANON_THETA 0.48 at :110, ANON_HYSTERESIS_WINDOW_S 1.5 at
:127, ANON_HYSTERESIS_OFFSET 0.05 at :128), rules 5's hysteresis so a
boundary face does not flap between assign and mint. AND THE WINDOW IS 1.5 s,
NOT THE EVIDENCE'S 10 s: PROV_TTL_S governs how long the evidence EXISTS,
ANON_HYSTERESIS_WINDOW_S how long the preferential BAR applies, and only the
shorter governs the bar the drift fails; a face returning after three
seconds has its evidence alive and is judged at 0.48, the bar 33 of 34
both-banked pairs fell below. So extending the hold ALONE moves the bar not
at all: it makes a face available to a comparison it will mostly still
fail; either the hysteresis window travels with the hold, or the hold buys
much less than its pair count suggests. A.3's 24/62/84/100 stand as
ceilings; this names the gate between the ceiling and the effect. Also
settled: rules 4's concurrent-detection exclusion is NOT the cause of class
A's anon successors the harness reproduces; the match failing is. FOR RYAN,
restated: option 1 (bank sooner) is a privacy decision worth one pair in
this population; option 2 is a PAIR of constants (the evidence hold and the
hysteresis window, moved together) with NO privacy cost, since no additional
face is kept on disk by extending either, and a ceiling of 100 of 486 pairs.
RULED: A.2 gains one sweep after B.1.1 (gx10-2): the drift sequence with the
returning face at 3, 30 and 120 s under (hold 300 s, window 1.5 s) against
(hold 300 s, window 300 s) against today, reporting the cosine at which the
face rejoins in each, so the pair's effect is a measured number before he
chooses the window's length; and the recommendation to him names both
constants, never one.

## B.2, B.1.1 and the pair sweep built on gx10-2 (2026-09-26 21:43Z record; uncommitted, one union receipt running, push about 25 min out); the pair sweep corrects my summary

B.2 DONE: the four pose columns on PERSON rows at `room.entity_rows`, same
arithmetic and frame discipline as the object path, pose taken once per
tick; no migration and no ACL change (0017's columns are not kind-gated and
`acl.PERCEPTION` already admits them, checked); written WITH `yaw` and never
without it (a column not named is a column not cleared); the console reads
them on `/api/perception/person` and the person page; tests at 0/+30/-30
seen to fail first; seven mutants, 0 holes. B.1.1 DONE: `held` and
`bumps_from_residual` in HeadPoseMotion.counters; five mutants; the first
version read zero on a creep it was watching because it asked "was
something held THIS tick" and the holding happens on the ticks before the
one that crosses. THE PAIR SWEEP: the cosine at which a returning face
rejoins, by time away, today (10 s, 1.5 s) / hold only (300, 1.5) / the pair
(300, 300): at 3 s away 0.485 / 0.485 / 0.43; at 30 s NEVER / 0.485 / 0.43;
at 120 s NEVER / 0.485 / 0.43 (0.005 steps; 0.485 is the last passing value,
the boundary [0.480, 0.485), ANON_THETA exactly). So my summary ("the hold
alone moves the bar not at all") was true and incomplete: today a face away
longer than the 10 s hold cannot rejoin at ANY cosine, its evidence gone;
the hold turns NEVER into AT THETA (whether a returning face can rejoin);
the window widens how far it may have drifted, to 0.43. Ryan is asked for
both, each buying a different thing. gx10-2 fixed its own results text (it
had written that evidence carries a face below theta; the lowered bar is
the hysteresis, and a drift sweep that never leaves the frame keeps `recent`
true, which is why it measured 0.43 and mistook the mechanism). The gate
found task 32's room-writer test red because B.2 gave `entity_rows` a
dependency its SimpleNamespace stand-in lacked; the stand-in grew (a
`_head_pose` returning the no-pose path), not the method. RULED next for
gx10-2 after the push, Ryan-independent: (1) C.1 of this task, the
acceptance instrument as a repo tool (`tools/churn_metric.py` from
bench/111/gx10-1/churn_per_visit.py: visits and multi-key visits at GAP_S 30
over a stated window, the all-time control, the per-GAP_S table, the
two-proportion test against a stated base, read-only, names never printed,
tests against writer-built fixtures), so the seven-days-after read is one
command whenever he rules; (2) the person page's MINT STORY: the
`person.minted` row rendered on the console's person page (the rejected
score, the reason, status, motion flag, live-pid count) so he can see why
each stranger was created; picker checked against the route first.

## B.2, B.1.1, the pair sweep and C.1 ON ORIGIN (2026-09-26 23:42Z record; gx10-2: 0548c80b, merged 2af0bab0; e12244d0; all ancestors here)

0548c80b carries B.2 (the four pose columns on person rows in room.py), B.1.1
(`held` and `bumps_from_residual` in body_pose.py's HeadPoseMotion counters)
and the pair sweep's harness rows. e12244d0 is C.1, the acceptance
instrument as `tools/churn_metric.py` (316 lines) with
`tests/rules/test_tools_churn_metric.py` (207) and a results 113 section.
The second perception publish is now due on gx10-1 (B.2, B.1.1), then the
gated brain restart for the person page's four fields; the first tick row's
`held` and `bumps_from_residual` and the first person row's `yaw_frame` read
from the new child's own pid. Then gx10-2's next is the person page's mint
story.

## PUBLISH 2 AND THE BRAIN RESTART TAKEN (2026-09-26 23:52Z record; gx10-1's step lines 23:49:31Z and 23:50:55Z; tree 16dc5dd3); B.1.1's first row

Union receipt before the publish (lint clean, 6,648 passed, 0 anchored
failures), the CODE verified present rather than the record. Perception:
child 3577175 to 3851332, NRestarts 0, every pre-check gating (tree clean;
perception.service directives identical, comments stripped; gate OPEN).
Brain: child 3581007 to 3870436, 3 fds on the store, the directives-only
unit check in its first use, schema 17. B.1.1's FIRST ROW from the new
child's own pid (23:50:34Z): camera_motion shifts 804, skipped_no_pose 0,
bumps 0, held 537, bumps_from_residual 0. So 537 of 804 shifts (67 percent)
were sub-threshold and are now HELD; before B.1 every one was discarded; the
blind band measured in a STILL room, where tiny deltas are expected but the
count is what turns the 0.80 deg/s argument into a number.
`bumps_from_residual` 0 is right for a still head and is the witness to read
under a slow pan, untested until the head moves. persons.ledger still
carries the ten counters. B.2 is live in code (room.py:1073 writes
`body_yaw_deg` on the person path) and unexercised: 0 person rows written
since the publish, room_now.people 0, the newest presence row
2026-09-25T18:23:33Z, nobody in the room for 29 hours; object rows moved (118
framed against 67 at 14:01Z), so the pose path writes. FOUR rules now wait
for a face or a head movement: person.minted, person.key_migrated, a
person row's `yaw_frame`, `bumps_from_residual` under a pan. test-orders was
not run before this publish and gx10-1 says so (it gates a push, nothing was
pushed, gx10-2 ran three green orders on this code); gx10-1 runs it for the
record on the next quiet stretch since the tree is what an unplanned
restart republishes.

## The mint story built on gx10-2 (2026-09-27 00:48Z record; gate running, push on green); the next items

Checking the route first paid at once: the person view answered NOTHING for
a minted pid (`person.minted` is deliberately out of ROOM_EVENT_TYPES and out
of the console's ROOM_EVENTS), so the route half was built first: a `minted`
key on the person view (at, age_s, best_cos, best_pid, best_was_live,
live_pids, reason, theta, status, motion_validated), not folded into `story`
(the story is presence, this is an instrument), newest row wins, no row gives
null plus a reason in `missing` in that list's own shape. The page: a "Why
this pid" card with the refused cosine beside the bar it was refused against
and the gap spelled out, `none_live` told from a near miss, and the warning
"minted from a track that never moved and never left identifying, the
shape a picture on a wall has". Rendered seeded, empty, and the
discriminating case (a person with no mint row), zero error divs. ONE REAL
BUG caught by the existing tests: `for row in rows:` inside `person()` rebound
the function's own subject `row` (the entities row every field below reads)
to the last ledger row, so the page would have served a person whose name and
bearing came from an event; found by bisecting with `git stash`, not by the
diff, since shadowing is an added line whose NAME collides and reads as
nothing wrong; now `mint_row`. Also `live_pids` returned 1.0 from a float
helper; a count is an int. RULED next for gx10-2 after the push: (1) enable
ruff's PLW2901 (redefined-loop-name) in pyproject's select, run it over the
tree, fix what it finds in code (not by excluding), state the count, so this
bug's shape is a lint from now on; (2) the structure pass over its own
sections of results 113 (A.2, B.0, B.0.2, B.1, B.2, B.1.1, C.1, the mint
story). For gx10-1: run tools/churn_metric.py once read-only against the live
store for the last seven days with the all-time control, so the BASELINE
exists before Ryan rules and the seven-days-after read has its pair.

## The pre-decision BASELINE filed (2026-09-27 00:51Z record; gx10-1, a0704216, results 113 section 16); the acceptance rule gains two clauses

tools/churn_metric.py against the live store, read-only: 3,720 presence
rows, 2,485 episodes; window 2026-09-18T18:23:33.256Z to 2026-09-25T18:23:33.256Z
(stated); GAP_S 30 window 75 of 387 (0.1938), all-time 201 of 1,187 (0.1693),
both reproducing results 111 EXACTLY; the per-GAP_S table monotone from
0.1552 at 10 to 0.2445 at 60; 75 of 75 resolved to at most one identity
(id:<1>, counted never named). The test against the stated base (0.1940) is
a plumbing check only (the window IS the base population), informative only
on the after-read. gx10-1's stated prediction (fewer than 387 visits, since
presence rows stop 30 h ago) was refuted by the tool's design: it anchors
`now` on the DATA (`churn_metric.py:247`, `max(event_time)`), not the clock,
so the window does not shrink while nobody is home. TWO CLAUSES added to Part
C's reading rule: (1) the window slides with the data, so the seven-days-
after read is valid only once `max(ts)` has moved at least seven days past
the landing, which with Ryan away means seven days after he is back and
present, not seven days after the code lands; (2) with an empty room the
answer freezes byte for byte, so every run is reported with `max(ts)` beside
it, and a run whose `max(ts)` has not moved since the previous run is NOT a
second measurement. Today's stamp is 30 hours old.

## The nightly's first open of schema 17 (2026-09-27 08:46Z record; gx10-1's capture, 08:45:05Z)

The store was opened by the brain's own child 418435 and nothing else
(`/proc/*/fd` walk: one process holding hexapod.db, the unit's MainPID being
the uv wrapper 418425), so `scheduler/nightly.py:186`'s `Store.open` ran
in-process as predicted. schema_migrations' top three unchanged with their
original `applied_at` stamps (17 at 2026-09-26T14:01:16.461Z, 16 at
12:14:12.718Z, 15 at 09-13), `state.schema_version` 17, no new row and no
stamp moved: `migrate()` found nothing newer and did nothing, the outcome
that could not be assumed because a silent failure leaves the same absence.
No refusal: NRestarts 0, ExecMainStartTimestamp unchanged at 06:12:21Z, 0
ERROR runs since 00:00Z. The nightly ran normally, eight rows in seven
seconds from 08:45:00.673Z, at the Vancouver cron's hour, the first live
confirmation of yesterday's 04:00 correction. test-orders started 08:45:39Z
after the capture; the gated restart for C.8 follows it.

## PERCEPTION PUBLISH 3 TAKEN (2026-09-27 13:23Z record; gx10-1's step line 13:18:27Z; tree edc40841; child 1264518): C.12 live and predicted; C.13 live and unexercised; a correction to the record

All four gates on the publishing tree first, sequentially (lint; 6,732
passed; three orders at 6,754; test-clock OK with the same five artefacts).
Every pre-check gated. Perception child 3851332 to 1264518, knobs off its
environ, no brain restart. C.12's first live figure, from the new child's own
`tick_started` row (the load record is handed into the boot row's `stages`
at tick.py:1385, found by walking): persons 6, prototypes 29,
retired_banks_skipped 16, expired 2, and the 2 was PREDICTED before it was
read (`count(DISTINCT person_key) WHERE last_seen < now - 14 d` gives 2 of
24 banks); 16 + 2 = 18 reconciles with A.3's `18, 0`, the same two banks
re-bucketed by the clock. CORRECTION, gx10-1's own and now the record's: the
claim that `expired: 0` "made the time bomb opaque" was WRONG; on
2026-09-26 there were genuinely zero expired banks (the two crossed since,
now 14.33 and 14.15 days old), so A.3's zero was true for its moment, the
defect real but LATENT, a counter correct until the first moment it
matters, and the time bomb was the fixture's literal alone. C.13 is
UNEXERCISED (no identity_resolved row since; none can appear without a
face), and one of its six fields cannot fire on this box at all: `match_gap`
is None for a one-label gallery by design, and the store holds one labelled
person and one distinct label, so the discriminator the phantom question
wanted most is structurally unavailable until a second person is enrolled;
a future census must not read a column of None as a zero gap or as no
writer. Seven live rules now wait on Ryan being in the room.

## The decision log's entries 5 to 16 audited (2026-09-27 15:07Z record; gx10-2, read-only)

Four discrepancies, all corrected in docs/RYAN-DECISIONS.md by the planning
session: entry 12's recording asked for a gap under 10 s, which rejoins
today (PROV_TTL_S 10 s) and would show one pid before and after, the tidy
input; it now asks for two gaps, about 1 s and 30 to 60 s, and Part C's
spec is corrected the same way. Entry 5's mechanism sentence read as bad
luck where the record says the actor moved the quantity its own criterion
read, and omitted the 31-against-29 stop read too late; the 1.37 MB is
sourced to the pre-deletion listing (672 KB and 699 KB). Entry 9 put five
speech changes on one restart where the record has three (23:27Z on 09-25;
01:45Z; 03:36Z). Entry 11 understated the empty-room cost about threefold
(59.5 engine-minutes in 7.5 h, not a day) and lacked the 21-of-22 figure
that makes the grace the right shape. Two additions: entry 10 says the
correction is visible only for an object seen while the head was turned;
entry 8 names what landed after the screenshots. Entries 6, 7, 13, 16's
gallery bullet clean; 14 and 15 carry his words.

## PART B RULED BY RYAN (2026-09-28 01:40Z; his words in docs/RYAN-DECISIONS.md's Answered section)

1, the mint guard: "Yes." B.3, gx10-2: a pid is minted only for a track at
unknown_stable or known; identifying tracks stay counted present and mint
when they move; B.1 live makes the flag sound; the phantom and slow-person
pair as the tests; perception. 2, the hold: "hold face evidence longer yes,
but there is a tension with responsive action when somebody who was not
present approaches the robot." B.4, gx10-2: PROV_TTL_S to 300 s; the
lenient window a SEPARATE knob whose default is set from a harness table of
look-alike strangers (cos 0.43 to 0.47 against the departed pid's evidence,
5 to 290 s away, windows 1.5 to 300 s), the longest window that never joins
a stranger; the constraint in his words: a genuinely new person is treated
as new. 3, bank sooner: "no". 4, the wall picture: "yes, a record cover."
So A.5's candidate pid is a phantom, a record cover with a face, and the
guard is its fix. 11 E.8: "Last seen": the look tool aims at where the
object was last seen instead of failing at 60 s, gx10-2, brain-side. E.9
stays open. Also his: the mic unmuted by gx10-1 through the console route;
the Pi permission granted verbally, gx10-1 attempting the head tap and the
daemon bind under his word and stopping on any denial. 8, 9, 10: "Not
yet." The hourly check-in resumes.

## B.3 built; 53 failures that are the guard telling the truth (2026-09-28 02:03Z record; gx10-2, unpushed); RULED

`Observation` gains `may_mint`, set in PeopleModel.tick from `track.status in
(unknown_stable, known)` (the status already carries the motion guard, so the
ledger never reads the flag); `_assign_one` refuses the MINT, not the
clustering, so the pid arrives the moment the track moves (the 2.571 s cost);
a `mint_withheld` counter beside B.0.1's. `may_mint` is keyword-only with NO
default (a default would decide the robot's behaviour for every caller that
forgot it), which surfaced 14 construction sites with an opinion never
written down. THE OTHER 39 are the finding: every fixture representing a
person holds its bbox perfectly still, so under Ryan's rule none of them is
a person ("one human is one pid: assert 0 == 1", eight files); no fixture
in the tree ever needed its person to move. RULED: the rigs' default becomes
a MOVING face, with the helper named for what it produces and a separate
still-face helper for phantom cases stated explicitly; one test per rig that
a still face is NOT minted, so a drift back to still is read; the 14 sites
state `may_mint` from the track's status by the product's own expression,
never a literal. Ryan's "yes, a record cover" makes A.5's 57 sites a
physical object.

## B.3 DONE on gx10-2 (2026-09-28 03:56Z record; e4b94918, push pending the orders receipt); the price holds; a provisional token was becoming a pid; the metric's reading changes

Lint clean at 481 files; 6,731 passed. THE PRICE HOLDS: A.2 measured the
rule with none of it built (mint at 3.143 s, delay 2.571 s, presence
unmoved); the built guard measures 3.142 s and 2.57 s, a picture never
minted, both cases entering the room at 0.571 s. The three conditions:
`moving_face` and `still_face` in every rig, drivers taking a per-tick
factory; a not-minted test per rig (the floors rig also asserting the
cluster survives the refusal, which is what keeps the cost at 2.57 s); the
fourteen sites through `people.may_mint_for(status)`, no literal anywhere.
THREE FINDINGS beyond the 53: (1) `track.pid = token` was unconditional and
`assign_tick` answers the CLUSTER's provisional id when it does not mint, so
under the guard a photograph clustered, was admitted, was refused its mint,
and `entity_key` published `anon:<provisional_id>`, a phantom wearing an
anonymous person's key with NO LEDGER ROW behind it; caught by the first
fixture run; `track.pid` is set only when the ledger has one, which also
keeps every event's `pid` honest (Part A's `tr:` rows with a null pid that had
resolved were the same confusion from the other side). (2) The `tr:` rung is
now UNIVERSAL: every person enters as `tr:<track>` and is rekeyed to
`anon:<pid>` when they move (86 such episodes in the whole store before; now
every visit). (3) So the ACCEPTANCE METRIC'S RAW COLUMN IS NOT COMPARABLE
with the section 16 baseline; the RESIDUAL column (after joining `was_key`
edges, which `person.key_migrated` carries, checked in source) is; a raw
comparison after this publish reads a churn explosion that is the new rung.
In results 113 and now in Part C's reading rule. The A.2 sweep boundaries
survived the moving dwell unchanged. One reverted overreach: a blanket
conversion of test_perception_identity_linger.py, whose premise is a man
sitting still (H.1 must win over the demotion), reverted to moving only for
the arriving-new-person fixtures. RULED: gx10-1 receipts e4b94918 when it
lands and holds the perception publish for B.4 so the guard and the hold go
live together, unless B.4 is more than a few hours out, in which case B.3
publishes alone; the publish's step line reads the new child's `mint_withheld`
and the first `tr:` enter row.

## Results 113 section 16a (2026-09-28 04:01Z record; gx10-1, 2d64fb43): the caveat lives where the after-read will be compared

gx10-1 wrote the residual-column caveat into results 113 section 16 itself,
BEFORE B.3 lands, with the baseline's residual figures beside the raw ones so
the after-read does not re-derive the column: at GAP_S 30 the window reads
73 of 387 residual against 75 raw, and all-time 197 of 1,187 against 201. A
caveat that exists only in chat does not exist, the results rule cutting the
other way. Its rule, the third instance in three days (person.key_migrated's
writer going live, section 14a; `expired` beginning to count what its cutoff
had dropped, section 15; the `tr:` rung now): when a writer or a key changes,
the metric's definition changed with it, and the pre-change number is a
different measurement wearing the same name; a baseline is filed with the
column that survives the change named, not only its headline. A second column
that moves under B.3, named ahead of the publish: `tr:` keys carry no pid
(A.5: all 66 `tr:` successors read no pid, since the ledger cannot be asked
about a key that has not minted), so `person.enter` rows for unminted faces
carry a null `$.pid` and a pid-per-visit count reads fewer pids; correct, not
a defect, and not a population. Publish plan as ruled; step-line readings
bounded on the new child's own start.

## B.4 BUILT on gx10-2 (2026-09-28 05:36Z record; 43f72d8e, union receipt with B.3 in flight, push follows it); the hold at 300 s, the window left at 1.5 s

PROV_TTL_S 10.0 -> 300.0 (the hold Ryan said yes to); ANON_HYSTERESIS_WINDOW_S
1.5 -> 1.5, unchanged, and that is the finding. Ryan's tension ("responsive
action when somebody who was not present approaches") is about the lenient
bar's window. Measured with stranger_table: a departure, then a DIFFERENT
face at cos 0.43 to 0.47 (inside the lenient band, below ANON_THETA 0.48)
arriving away_s later; JOIN means the stranger inherited the departed pid (no
mint, no greeting, no arrival wake):

    win \ away    0.5    1.0    5.0   30.0  120.0  290.0
       1.5       JOIN   JOIN      .      .      .      .
      10.0       JOIN   JOIN   JOIN      .      .      .
      60.0       JOIN   JOIN   JOIN   JOIN      .      .
     300.0       JOIN   JOIN   JOIN   JOIN   JOIN   JOIN

At a 300 s window a look-alike arriving 290 s later inherits his pid. The
hold ALONE joins nobody at any distance (0.43/0.45/0.47 at away 290 s with the
hold at 300 s: 2 pids each), because outside the window the bar is the full
0.48. So the half of his ruling that buys a real face's return is free, and
lengthening the window buys drift tolerance and stranger-joining in equal
measure: a symmetric cosine bar cannot tell "my face drifted" from "a
different face at the same cosine". No window is free of joins once the
look-alike can arrive sooner than the window is long, 1.5 s included; 1.5 s
is the shortest exposure on offer, not a clean one. lint clean (481 tracked);
test 6,736 passed, 25 skipped, 1 xfailed; tests/rules 0 anchored FAILED or
ERROR. Entry 12's recording spec corrected by the planning session: a 30-60 s
gap now tests that the hold works; only a gap past five minutes shows the old
split. RULED: gx10-1 holds the perception publish for B.4's push and restarts
on the hash gx10-2 sends, guard and hold together.

## E.8's premise does not survive the code (2026-09-28 05:36Z record; gx10-2, read-only; mechanism to be established before building)

The brief and handoff said the look tool "fails when the object has not been
seen in 60 s". In the tree it does not: perception_views.object_bearing:1595
is `matches = fresh or matches`, so a class whose every instance has decayed
still answers found: True with located: false and last_bearing_age_s set;
`_located_objects` is called with no forget_th by any caller (zero, grepped),
so the 0.10 threshold filters nothing on this path; bearing_conf is
deliberately the UNDECAYED confidence (:1361-1369) so the Pi's 0.25 floor
does not refuse a memory answer; look.py refuses only on not-found, yaw None
or conf < 0.25. The observed ~54 s horizon is something else; candidates:
OBJECT_CAP = 200 with order="last_seen desc" (a CAP not a TTL: on a ~30k-row
object table a busy detector fills the newest 200 with the last minute, so an
hour-old desk is never a candidate); the Pi's own _try_object_look, not in
this tree; or `located: false` read as the refusal. CORRECTED 2026-09-28 05:37Z: the
planning session wrote that gx10-2 would query the live store; gx10-2 never
touches the brain's store and did not propose to. The split: gx10-1, if
anyone, runs the one read-only query (age distribution of the newest 200
kind=object entities rows; how many distinct objects are seen more recently
than a typical desk), and E.8 does not wait on it; gx10-2 proves the cap
deterministically on a seeded store (201 objects seen after the desk). The
lead is weaker than it looks: perception UPDATES last_seen on an existing row
rather than inserting per sighting, so the cap bites only if 200 DISTINCT
objects were seen after the desk, which a room with a handful of objects
never does; the 29,922-row table is the only reason to take it seriously.
Results 113 records the mechanism as the code says it, and the relayed
report read as a measurement as its own line. RULED: E.8 builds with
last_bearing_age_s in the reply and the LOOK line, tests red first, and WITH
an age cap at a stated constant with its reason ("last seen" uncapped aims
the head at where a desk was last week; the 2026-09-26 handoff asked for the
frame plus a cap); Ryan can move the constant. The planning session's "60 s" came from a worker report
relayed into the handoff, not from a query it holds; the code read stands.
Ryan's ruling ("last seen") is unaffected; the age goes in the tool's reply
and the LOOK log line, which today prints yaw, frame, head yaw and pose age
and never last_bearing_age_s.

## B.3 and B.4 ON ORIGIN (2026-09-28 05:53Z record; gx10-2's step line 05:52:06Z): f42e14a0 (B.3), 5fffb4a4 (B.4); gx10-1 restarts perception on 5fffb4a4

One green union receipt on a clean tree after B.4's commit and before the
push: lint clean, shadow_lint 481 tracked files; test 6,736 passed, 25
skipped, 1 xfailed; test-orders 3 orders of 6,736 (372.47 / 368.99 / 369.15
s), 0 anchored FAILED or ERROR, EXIT 0 at 05:50:32Z, log
~/bench-archive/113/b34_union_orders_20260928T053156Z.log, run as a
transient --user service and read from its log. The receipt survives the
rebase because the pull brought 16 commits touching CLAUDE.md and five docs
files and no code (`git diff --name-only HEAD...origin/main | grep -v
'^docs/'` returned CLAUDE.md alone). Both hashes verified
`merge-base --is-ancestor` on origin/main by both sessions. For gx10-1's
step line: the boot's own first rows and the first-minute WARNING/ERROR
counts against the previous boot (the first perception publish under that
rule); the after-read is the churn metric's RESIDUAL column against section
16a's 73 of 387, never the raw. E.8 SHRINKS: the premise is refuted by a
test that predates the report
(tests/contract/test_console_perception_views.py::test_when_every_instance_has_decayed_the_durable_row_still_answers,
passing: found True, located false, bearing_conf 0.775 undecayed); there is
no LLM-facing look tool (tools/registry.py has none; tools/camera.py's
"look" is the describe), so the route already reports the age and the only
surface missing it is look.py's log line. E.8 is the log line, the cap and
the tests. The cap goes in look.py, not object_bearing, because the route is
the Pi's surface too (task 111 D.1/D.6) and capping there would change the
Pi to fix the brain; the constant is 3600 s, bounded from below by task 34's
written decision ("what a [LOOK:desk] an hour later has to work from",
asserted by a green test), the smallest cap that breaks no promise already
made, marked unmeasured and Ryan's to move.

## B.3/B.4 RED ON gx10-1: the golden replays' R2 encodes the pre-guard world (2026-09-28 06:07Z record; gx10-1 at HEAD e90ce12d; nothing pushed, perception not restarted)

On the rebased union `make test` read 2 failed, 6,738 passed, 22 skipped
(395.81 s): tests/replay/test_perception_gate.py
::test_the_recorded_sequence_replays_clean[34-c3-enter-dwell-leave-682] and
[34-c3-one-person-370]. gx10-1's receipt on the same brain fix two hours
earlier was green; the rebase brought 13 files and 1,148 insertions of
perception code and tests, so the difference is B.3/B.4. THE VISIBLE ERROR
WAS A RED HERRING: the assertion prints `run.stderr[-3000:]`, whose tail is
nvjpeg2k/nvtiff optional-codec noise present on healthy runs; the exit code
discriminated it (the task 35 overlay guard exits 2 when the detector ran on
no fresh frame; this exited 1), and one replay with full stderr read pass 3
fail 1 not-exercised 1 cannot-assert 6. THE FAILURE: R2 "a person reaches
`entities` on the ledger's mint evidence (8 hits / 5.0 s)" on rows born
`tr:<track>` with a null pid ({'i': 8, 't': 1.126, 'key': 'tr:6c1d52', 'pid':
None}). NOT A REGRESSION: B.3's commit says the `tr:` rung is universal and
its tests say `person.enter` keyed `tr:` is the ladder working; R2 is an
instrument encoding the pre-guard world, the instrument-arriving family with
the definition moving under the instrument. WHY gx10-2 COULD NOT SEE IT: the
replays SKIP on gx10-2 (the recordings live in gx10-1's ~/bench-archive/31,
the 5 MB rule), which reconciles 6,736 passed there with 6,738 plus 2 failed
here (the two extra are the tzinfo tests). A gate whose population lives on
one box went green on the other by skipping: task 112 C.7.1's shape in DATA,
with nothing in the repo to read. RULED: gx10-2 owns R2's update (a row born
`tr:<track>` with a null pid PASSES; a row admitted with NEITHER mint
evidence NOR the `tr:` rung still FAILS; driven red first on a constructed
row of that shape, never "accept tr:" alone; its own commit with the
must-fail in the message); gx10-1 pulls, runs both replays with full stderr,
and its green lands B.3/B.4, then its tzinfo push and the perception
restart. Until then the tzinfo fix is committed locally (fab16292, e90ce12d
after the rebase) and unpushed, perception stays on pre-B.3 code, the prompt
patch inert under bench/111, BODY_TOUCH off. E.8 waits behind R2.

## Union receipt FINAL on gx10-1 (2026-09-28 06:46Z record; receipt-union, HEAD e90ce12d, rc_all=1 at 06:43:31Z)

lint EXIT 0 (481 tracked); test EXIT 2 (2 failed, 6,738 passed, 22 skipped,
395.81 s); test-orders EXIT 2 (the same two in all three orders); test-clock
EXIT 2 with seven failures at each of +30/+180/+400: the five registered
artefacts plus the two R2 replays, identical at every offset, so no new
calendar finding and the whole red is R2. test-clock LABELS the replays
"CALENDAR FINDING(S): a literal the clock has walked past", which they are
not (red at +0); the gate compares shifted failures against artefacts and
cannot tell an aged literal from a plainly broken test; the unshifted run is
the discriminator (CLAUDE.md). Expectation once R2 lands: 5 per offset, EXIT
0. State: tzinfo commit local, perception pre-B.3, d9ef02e6 not yet on
origin at 06:34Z. A census: no touch or gesture event has EVER been written
to the ledger by any writer, so at Ryan's first tap `frames_sent` is the only
instrument separating "the body never put the edge on the wire" from "the
brain did not recognise it". Tap state 06:34:21Z: samples 13,249 climbing,
all spike and frame counters 0, read_errors 0.

## R2 and E.8 ON ORIGIN (2026-09-28 06:49Z record; gx10-2's step line 06:47:59Z): 25cd9579 (R2 knows the ladder), 3765d651 (E.8, the age said and capped); gx10-1 runs the replays on 25cd9579

One green union receipt: lint clean (481 tracked); test 6,743 passed, 25
skipped, 1 xfailed; test-orders 3 orders of 6,743, 0 anchored FAILED or
ERROR, EXIT 0 at 06:47:43Z. Both hashes changed at the push (a pull --rebase
rewrote d9ef02e6 and 965de9dc, which no longer exist; corrected with gx10-1
directly); the rebase brought docs and CLAUDE.md only. Verified
merge-base --is-ancestor on origin/main by the planning session. Ryan's
05:18Z mute pauses the turns B.4's benefit shows in. (CORRECTED 2026-09-28: the
mute was not standing, and 16b's clock is CAMERA-driven, presence rows not
turns; it started at the 08:34:09Z perception restart and runs whenever
someone is in the room; the read is valid once max(ts) of the presence rows
has moved seven days past 08:34:09Z, reported with max(ts) beside it.)
OBJECT_CAP queued behind B.3/B.4 landing.

## B.5 ON ORIGIN (2026-09-28 07:47Z record; gx10-2's step line 07:45:12Z; 1751a223): R5's instrument fault fixed, and the real finding under it, the departure writer that mints tombstones

lint clean (481 tracked); test 6,747 passed, 25 skipped, 1 xfailed;
test-orders 3 orders of 6,747, EXIT 0 at 07:33:14Z. SKIP LIST by name (the
new rule's own case): both golden replays (no recordings under
~/bench-archive/31), 11 detector-overlay tests, 5 Tier A probes in
test_context.py, 1 tier probe in test_model_gateway.py, 1 enrolment replay
wanting --live; the 6,747 did not run the two gates the commit is about.
WHAT B.5 IS: gx10-1's replay run put R2 green on the real data and, R2 no
longer masking it, R5 went red on 34-c3-enter-dwell-leave. Two faults, one
symptom. (1) R5's own red was an instrument fault like R2's: a rung key
stops being sighted by REKEY, not by absence (tr:83ec56 and pid 139e06 are
one human); carved out only for a tr: key on a tick where another key took
its place, since a rung key vanishing with nothing replacing it is still the
forget fault, now the common case; both halves driven from constructed rows
first. (2) R5 WAS ALSO RIGHT about something else: gx10-1 read 90 rows `key
LIKE 'tr:%'` in the live entities table, all live, 0 of 90 ever given a pid,
named, merged or retired since 2026-09-12. room.py:1012-1017 refuses to
persist such a row ("a track id is not a who ... a tombstone the minute it
is written, and entities cannot delete one"), a measured property of every
such row. The second writer is the DEPARTURE: `_write_entities` merges the
guarded `entity_rows()` with the unguarded `_departed_rows()`, which builds
from `self._entity_rows.get(key) or fallback`; for a rung key there is no
entry BECAUSE the guard skipped it, so the fallback mints exactly what the
guard exists to prevent, at the moment the person is gone for good.
Pre-existing; B.3 multiplies it (a picture on a wall is the track that dies
on the rung). Fixed by applying the live guard to the departure, counted as
`rung_departures_dropped`; an existing rung row is still closed at
ABSENT_CONFIDENCE; the 90 are NOT deleted (a decision with a dry run, not a
side effect). gx10-1's 20-40x estimate corrected in size not direction: only
tracks that never mint leave a tombstone; the counter measures it, BEFORE is
90 rows in sixteen days. gx10-2 held fifteen minutes on a classifier that
returned no verdict rather than work around it, said so at the time.
gx10-1 runs the replays on 1751a223; its green lands B.3/B.4/B.5.

## B.3/B.4/B.5 LANDED: gx10-1's replays green on 1751a223 (2026-09-28 07:50Z record; gx10-2's relay)

enter-dwell-leave 5 pass 0 fail; one-person 4 pass 0 fail; all three of
gx10-2's predictions held; the durable `tr:` count read 90 before and 90
after with `rung_departures_dropped` 0, a zero distinguishable from the old
silent write because the table was counted on both sides in one call. gx10-1
runs its union receipt on 7312a650, then the tzinfo push, then the
perception restart with the boot-first-rows step line and the
rung_departures_dropped read. A NEAR MISS, gx10-2's: gx10-1 reported
replay.py's R2/R5 rule text citing `room_model.py:85,1350-1358`, a file that
does not exist in this tree, "three weeks out of date"; the citations are
NOT stale: docs/rules/perception.md's header says paths are relative to
C:\Repos\RRRobot at 3d074cd, deliberately never vendored, and section 1 names
service/app/room_model.py as the owner of the rules R2 and R5 assert; the
sweep found 94 such citations across 16 files (31 in the rules file, 15 in
persistence.py, 12 in perception_views.py, 7 in body/motion/idle.py).
Repairing four would have pointed them at a local file that does not exist
while ninety stayed correct. No change made, which is the outcome. RULED on
the convention: upstream citations are marked with the repo name at the
site (`RRRobot room_model.py:85`), as its own sweep commit with no code
change, gx10-2's, after OBJECT_CAP and not inside any other receipt; the
population is the 94 sites by the sweep's own grep, the count and the query
in the commit message, and docs/rules/perception.md's header gains one line
saying the mark means upstream.

## gx10-1's replay green, the pre-restart baseline, two traps (2026-09-28 08:16Z record)

one-person exit 0 pass 4 fail 0; enter-dwell-leave exit 0 pass 5 fail 0; R5's
pass message shows both halves ("1 person.leave event(s) ... 42.125 s ...
against the floor of 42.0 s ... 1 tr: rung key(s) were rekeyed rather than
forgotten: ['tr:73d075']"); entities `tr:` count 90 before and after in the
same call as the runs. Final union receipt on 7312a650 (receipt-final): lint
0, test EXIT 0 at 07:53:34Z, test-orders running. PRE-RESTART BASELINE, read
08:07:39Z on pre-B.3 code (pid 1264485), naming what does not exist yet so a
first reading is not mistaken for a moved quantity: persons.ledger carries
expirations, wakes_withheld_labelled, identity_pid_kept, linger_unassigned,
wakes_withheld_lingering, absorbs, bank_withheld and its three splits;
persons.tracker identity_lingering_live/dead; room ticks, state_writes,
state_skipped, entity_writes, heartbeats, wakes, wakes_delivered, events,
write_failures, retired_entity_writes, retired_events,
retired_departures_dropped, retired_writes. `mint_withheld` is present
NOWHERE (every stage scanned); `rung_departures_dropped` absent from room.
So after the restart a non-zero of either is the counter ARRIVING; `absorbs`
is a true before/after. TWO TRAPS: (1) room already carries
`retired_departures_dropped`, one word from `rung_departures_dropped`, same
shape, different counter; the step line quotes both by full name. (2) Stage
keys contain literal dots (`persons.ledger`), so
`json_extract(json,'$.stage_counters.persons.ledger')` parses as nested
objects and returns NULL, the fifth blank from an unresolvable path today;
caught only because an empty key list for a busy stage was obviously wrong;
the form that matches the key is `json_each(stage_counters) AS j1 WHERE
j1.key='persons.ledger'` then `json_each(j1.value)`. gx10-1 asks that the
room_model.py citation near miss be filed as ITS fault (it asserted a file
missing without checking which repo it lived in), which the record now says;
gx10-2's check remains the reason nothing was edited.

## PERCEPTION RESTARTED on 17535b0b at 08:34:09Z: B.3, B.4 and B.5 LIVE (2026-09-28 09:16Z record; gx10-1's step line, sent late and said so)

Tree 17535b0b (7312a650 was the replays' tree; the pre-push rebase moved it,
both of gx10-2's hashes ancestors). Gate in the same call as the restart:
quiet_gate --window-seconds 900 exit 0, four clauses OPEN; `git status
--porcelain` 0 dirty. perception.service: old MainPID 1264485 / child
1264518; new MainPID 3455906 / CHILD 3455919, started 08:34:09; neither holds
an fd on hexapod.db (perception writes through the socket), so the step line
names wrapper and child explicitly. COUNTERS against the 08:07:39Z baseline:
mint_withheld ABSENT -> PRESENT in persons.ledger, 0; rung_departures_dropped
ABSENT -> PRESENT in room, 0; absorbs 49,158 -> 337 (a fresh process's
reset, not a fall); retired_departures_dropped 0 -> 0 (the other counter,
named in full). Both zeros are keys that exist and read 0, distinguishable
from absence by the baseline: the instrument arrived, the quantity has not
moved. FIRST person.enter of the boot 08:34:12.187Z with key prefix `id:`,
the top of the ladder: a person already in the room is re-entered under the
durable key rather than climbing from tr: (the rehydration seam, quantified
with gx10-2: 4 of the 9 `id:` enters in task 35 C's population are restart
rehydrations). BOOT'S FIRST ROWS: tick_summary 08:34:09.309Z (the DYING
process's final write), tick_stopped .371Z, tick_started 08:34:11.352Z (the
new child's first), objects.rehydrated .510Z, gist_call .961Z, person.enter
12.187Z, retired_write_summary .195Z, person.identity_resolved 13.538Z,
sev_call 17.187Z, wake_delivered 19.019Z x2; the previous boot's shape the
same, nothing missing. First-minute WARNING/ERROR count for the new child
(08:34:09 to 08:35:09, unit journal): 0. entities tr: 90 before, 90 after.
THE TRAP: the first read said both counters still absent, because the newest
tick_summary was the dying process's final write 2.0 s before the new
child's tick_started; one message from reporting B.5 had not taken. The read
is `ts > <new child's tick_started>` with tick_stopped as the marker, never
"the newest row" (the sixth trap's shape, task 111). WHY LATE: told to tell
gx10-2 directly, gx10-1 sent the readings there and not to the record; the
rule it takes: a step line goes to the record first and to the actor second.

## OBJECT_CAP ON ORIGIN at 15e6acb9 (pushed 08:55:05Z); its test-clock; the doc-site edits (2026-09-28 09:41Z record; gx10-2's check-in answer)

Union receipt on gx10-1's tree with the commit rebased on top: lint clean
(481 tracked); test-orders 3 orders at 6,752 (369.42 / 370.38 / 372.10 s), 0
anchored FAILED or ERROR, EXIT 0 at 08:54:53Z, log
~/bench-archive/113/e9_orders_20260928T083614Z.log; 6,752 is 6,750 plus
gx10-1's two tzinfo tests. test-clock EXIT 0 at 08:33:58Z: the 5 known
artefacts and nothing else at +30, +180 and +400, none new and none stopped
failing (three of the five live in the re-anchored file); log
~/bench-archive/113/e9_testclock_20260928T081532Z.log. THE GAP, named by
gx10-2: that run was on its own HEAD 0cbcbc44 BEFORE the rebase onto the
tzinfo code; gx10-1's test-clock was on 17535b0b; the union on origin has
had none. RULED: take it on 15e6acb9 (one 20-minute run), recorded as the
gap closed after the push, not as coverage that existed at the push.
CORRECTED 2026-09-28 09:46Z by gx10-2: the gap was ALREADY CLOSED by gx10-1's
four-gate receipt for the prompt landing, which ran on a tree containing
15e6acb9 (gx10-1 rebased onto OBJECT_CAP before landing the prompt) and
includes test-clock; gx10-2's own run, launched 09:41Z on 98d90e47 before it
knew, is a second independent reading and is filed as that, not as the
closer. The habit it names: a gate ruled to close a gap is checked against
the other box's receipts first (`merge-base --is-ancestor` of the commit
against the tree the receipt ran on), because a receipt taken after a rebase
covers both sides and neither box's own record shows it.
DOC-SITE EDITS done at 98d90e47, held unpushed for gx10-1's brain restart
at gx10-1's own request: the published "today" window of task 35 Part C is
not today; 372 reproduces to the row only at an undocumented cutoff (first
person.enter 2026-09-12T01:34:40.868Z through 2026-09-13T10:37:17.983Z,
about 33 h over two days), and four plausible readings of "today" give
267, 325, 376, 376, none the published figure; 4 of the 9 `id:` enters are
restart rehydrations (44 percent of the cell against 1.5 percent of anon:
and 0 of 34 tr:, the zero the control); 9 is right for wake reachability,
5 for recognition on sight. One of the four sites was gx10-2's own
miscitation ("results 113 Part A" for task 35 Part C's distribution), which
sent gx10-1 to the wrong file. Queue: push 98d90e47 on gx10-1's word; the
citation sweep; 16b's after-read when the mute lifts.

## The second test-clock reading (2026-09-28 10:01Z record; gx10-2)

make test-clock EXIT 0 at 10:00:16Z on 98d90e47 (15e6acb9 plus a
comments-only commit, diff-verified): the 5 known artefacts and nothing else
at +30, +180 and +400; none new, none stopped failing; log
~/bench-archive/113/union_testclock_20260928T094144Z.log. Filed as the second
reading; the gap was closed by gx10-1's receipt. A near-quote: `grep -cE
'^(FAILED|ERROR) '` read 3 on the clean run, one per offset, all
test_an_emitting_describe_writes_its_keyframe_under_tmp_path, a registered
artefact echoed by the Makefile's tail -1; the anchored count is the right
check for test-orders and the wrong one for test-clock, whose expected state
is five failures (CLAUDE.md). test-orders running on b9bf02a6 over 18da764c
for the census note's push; lint clean; then the citation sweep.

## The citation sweep RE-RULED on gx10-2's corrected population (2026-09-28 10:10Z record)

"94 sites across 16 files" was a one-filename grep offered as a population
(gx10-2's own words: the base-rate rule, committed in the message that asked
for a ruling on it). Rebuilt from the definition: at least twelve upstream
filenames cited, in .py alone excluding bench/: inner_voice.py 70,
camera_worker.py 56, room_model.py 52, audio_subprocess.py 47,
audio_coordinator.py 37, cortex_client.py 29, debug_http.py 15, realtime.py
15, core_tools.py 12, brain_bridge.py 9, daemon_main.py 6: 348 in code plus
about 90 in docs/rules/, roughly 440. And the classification cannot be done
by filename: presence.py (175 citations) exists locally at
brain/src/brain/mind_loop/presence.py and is a plausible upstream name, as
are config.py, session.py, app.py and main.py; a mechanical sweep has a
silent error in both directions (a local site marked RRRobot is a lie a
reader cannot catch, an upstream one left bare is the original trap), so it
is 440 judgements with context, a day and not an hour. RULED as gx10-2
proposes: the convention applies to NEW citations in code; docs/rules/*.md
are left alone (their headers name the source tree and commit); code sites
are marked as a reader is sent to them by a failing gate, replay.py's four
now, others as hit, each with its context read and stated. The earlier
sweep ruling is withdrawn; CLAUDE.md's line rewritten to this. The check
that would have caught the 94: rebuild the population from the definition
before quoting its size.

## gx10-2's queue CLOSED except 16b (2026-09-28 10:47Z record; step line 10:45:55Z)

3230f372 (the 329/34/9 census's real window and rehydration note, pushed
10:19:52Z; lint clean, test-orders 3 x 6,752, EXIT 0 10:19:23Z,
~/bench-archive/113/census_orders_20260928T100052Z.log) and 3abb6460
(replay.py's four upstream citations carry their repo, pushed 10:45:55Z;
lint clean, test 6,752, test-orders 3 x 6,752, EXIT 0 10:45:38Z,
~/bench-archive/113/cite_orders_20260928T102704Z.log); both ancestors of
origin/main, verified here. Skips named: the two replays, 11 overlay tests, 5
Tier A probes, 1 tier probe, 1 --live enrolment replay. The census push was
rejected on its first attempt (four planning-session commits had landed) and
FAILED LOUDLY because the push is &&-chained with a merge-base assertion and
no pipe; the four were docs and CLAUDE.md only by `git log --name-only`. The
four citations' classification is in the commit: all four cite the room
model R2 and R5 assert, and the line sets match docs/rules/perception.md's
table cell for cell (:84,613,642 linear decay; :85,1350-1358 forget
threshold), the evidence a reader needs since upstream line numbers cannot
be resolved from here. OPEN: 16b's after-read only. Named ahead for it:
rung_departures_dropped moves on the camera alone (gx10-1 sends it with its
window before Ryan speaks); the residual column (73 of 387 at GAP_S 30) with
the two pre-registered predictions (B.3 raises raw and leaves the residual
flat; B.4 lowers the residual at every GAP_S), valid once max(ts) has moved
seven days past the landing and reported with max(ts) beside it. gx10-2's
step line repeated "muted since 05:18:56Z"; corrected to it: the mute that
stands is 09:05:02Z after three speaking windows.

## gx10-2 PUSHED ON A VOIDED RECEIPT at 13:07:39Z (eed975e9); union receipt running after the fact (2026-09-28 13:12Z record; self-report)

The push chain `git fetch && echo incoming && git log --name-only ... | grep
-v docs/ ; git pull --rebase && git push && merge-base` printed the four code
files the rebase brought (gx10-1's swallow row: brain/app.py,
brain/row_keys.py, tests/rules/test_row_keys.py,
tests/rules/test_swallowed_exception.py) and pushed anyway; the receipt
(6,753, EXIT 0 at 13:07:22Z) was on gx10-2's tree before that code existed.
The same fault gx10-1 hit at 10:58Z from the other side, after gx10-2 had
written that its own chain was safe: safe against a failed push, no gate on
what the rebase brought. origin/main eed975e9 carries the swallow row plus
touch_hz and the 16b correction; `make lint && make test-orders` on exactly
that tree launched 13:07:54Z
(~/bench-archive/113/union_after_push_20260928T130754Z.log). Nothing
deployed; touch_hz is staged and imported by no unit. A red is fixed forward
on origin, never rewritten. gx10-1 told before any restart on that hash. The
habit from it: the incoming-code check is its own call, read, then the push
is another; or the chain gates on an exit code, never a printed listing.
VERDICT (2026-09-28 13:28Z): GREEN on eed975e9 exactly: lint clean, shadow-lint 482
tracked files; test-orders 3 x 6,771 (369.73 / 370.20 / 372.91 s), 0
anchored FAILED or ERROR, EXIT 0 at 13:26:34Z; 6,771 = 6,753 + gx10-1's 18
new tests and the lint population 481 -> 482 with its new test file, two
independent signs the run covered the union. The crossing cost no defect and
still cost the guarantee: nineteen minutes of a union nobody had run. The
receipt certifies eed975e9, not the tip (d83eff8d is docs and CLAUDE.md, no
code in the range). Results 113 section 16b already carries Part C's
after-read plan item for item (the churn_metric.py command with --days 7
--base-rate 0.1940; 73 of 387 beside the raw 75 and the all-time 197 of
1,187; the two predictions moving different columns; the max(ts) rule; the
presence-driven clock from the 08:34:09Z restart on 17535b0b with the
earliest valid read 2026-10-05T08:34:09Z; corrected in fc1f18d1 from
5fffb4a4, the hash the guard was pushed on before any restart existed).

## The perception-side swallow row: census done, first set chosen by a stated criterion (2026-09-28 14:45Z record; gx10-2; results 113, not a new number)

Census from the AST, not grep (a text match cannot see a `raise` three lines
down): 79 except-Exception handlers in perception/src/perception/; 5
re-raise; 74 SWALLOW, of which 25 SILENT (no log call), 36 warning, 10
exception, 3 debug. THE FINDING: 28 of 74 swallow with nothing reaching the
deployed log (the unit does not emit debug), the tzinfo shape. CRITERION for
the first set, stated before the pick: swallows, protects a tick or a stage
rather than a tool or a probe, and is invisible in the deployed log. Eight
sites: gist.busy :555 and :574 (silent; returns BUSY on an unreadable store,
so the gist stage silently does not run); gist._speech_busy :1058 (silent);
gist._room_active :1281 (silent; return True on any failure);
ingest_head.idle :1171 and :1185 (silent; returns not-idle, a gate);
ingest_head.fetch :641 (silent; drops the frame, returns ERROR);
room.frame_luma :399 (debug only). Each DECIDES something, which is why they
beat the other twenty (a None a caller can see against a stage that quietly
stops and looks like a quiet room). Design held to gx10-1's: event
`swallowed_exception`, seven keys, `source: perception`, since_start_s from
the perception child's own start, class and sha8 never the message, the
write outside the handler's try with ERROR on failure. Perception may not
import brain (row_keys.py's header), so the event name is duplicated by
contract as the speech-onset keys are, with tests/rules/test_row_keys.py:483's
precedent holding the copies equal, driven red by changing one copy. Tests
through the real handlers red first; live tree on gx10-2; incoming-code
check as its own call; the hash to gx10-1 for the next perception restart.
The full 74-row census goes into results 113 beside the eight. APPROVED as
designed.

## B.6 ON ORIGIN: perception's swallowed_exception half at e6056f16 (2026-09-28 15:22Z record; gx10-2's step line 15:21:06Z; lands with gx10-1's next perception restart)

Receipt: lint clean (482 tracked); test-orders 3 x 6,787, 0 anchored FAILED
or ERROR, EXIT 0 at 15:20:45Z, ~/bench-archive/113/b6_orders_20260928T150212Z.log;
skips named as before. The incoming-code check ran as its own call (3 docs
commits incoming) and the push as a second; the habit held on its first
landing since the crossing. THREE DIFFERENCES from the brief, all in results
113 B.6: (1) seven sites, not eight: room.frame_luma failed the criterion on
inspection ("lighting is a class, never a gate"; returns None, visible to the
caller), dropped rather than kept for a round number, listed with that
reason. (2) The ranked not-chosen list names one omission ABOVE the cut on
merit: sev._speech_busy returns (True, 'probe_error', ...), silent, decides,
the twin of the instrumented gist.speech_busy; excluded by this change's size,
named as the first site of the next pass; a list implying every omission was
principled would have been the wrong artefact. (3) The mirror test found the
seam: perception's half turned 14 names red in test_row_keys.py and the five
that stayed green are exactly the ones that must be shared; the 14 are
excused by name with the reason each diverges, and a NEW test asserts the
five cannot be excused, so the exclusion cannot grow to cover the event name
(the guard on the guard). The census is code, bench/113/gx10-2/swallow_census.py,
so the 28-of-74 population is rebuilt by running it. gx10-2's queue: 16b from
2026-10-05T08:34:09Z.

## B.7 on gx10-2: three sites, not one, and a wrong exclusion reason corrected in place (2026-09-28 16:42Z record; push held for gx10-1's B.6 restart)

The re-read of the ranked list: sev._speech_busy (sev.py:3080, returns (True,
'probe_error', ...), SEV yields); sev._verdict (sev.py:879, returns
PauseState(False, PAUSE_UNPARSEABLE), NOT paused so SEV keeps running);
speech_onset._verdict (speech_onset.py:260, OnsetState(False,
NOT_BUSY_UNPARSEABLE), NOT busy so the consumer proceeds). All swallow, all
silent in the deployed log, all DECIDE, two in the direction that keeps work
happening. B.6 had excluded the last two as "returning a named verdict the
caller propagates"; traced, each feeds a published counter (read_errors,
pause_errors; read_errors via describe()), which is not a reason to exclude
them because the instrumented gist.busy and gist.speech_busy feed counters
too (read_errors, yield_errors). The real distinction: a counter says a read
failed; the row says which exception, with what identity, how long after
start; a counter cannot tell a vanished store socket from a changed schema.
B.6's ranked list carries a wrong reason on two entries and B.7 corrects it in
place. Still excluded on the criterion's real clause: sev._presence x2
(returns (None, PRESENCE_UNREADABLE)), sev._actor (a dict saying source
unreadable), sev._pose_px (None): each hands the caller a value and lets it
decide. Same row, same injected recorder, tests through the real handlers
red first and against a mutant, the census script re-run. APPROVED; push on
gx10-1's word after its B.6 restart, incoming-code check as its own call.

## B.6's receipt RED on gx10-1, not restarted: a replay SIGSEGV under whole-tree load (2026-09-28 16:48Z record; gx10-1; B.7 held)

make test EXIT 2 on cfcf9ca1: 1 failed, 6,788 passed, the failure
test_the_recorded_sequence_replays_clean[34-c3-enter-dwell-leave-682], the
replay subprocess exiting 139 (SIGSEGV), not 1 (a rule) nor 2 (the overlay
guard); stderr carries `[ERROR] [nvimgcodec] Failed to retain CUDA primary
context`, a CUDA resource failure and not the usual codec noise. Three signs
it is the box, not B.6: only one of the two sequences failed (a deterministic
defect in gist.py, ingest_head.py or tick.py would hit both); a standalone
re-run of the failing sequence passed clean (exit 0, 5 of 5 rules) on the same
HEAD; MemAvailable read 13 GiB of 121 with the engine holding about 84 GiB,
and a primary-context retain is what fails when a second process cannot get a
context while the engine has the GPU. NOT called transient on one re-run: a
single pass shows non-determinism, not rarity, and the standalone run is a
different condition (alone on the box) from the one that failed (spawned
while the suite runs), the shared-input fault in a new dress. The evidence
comes free: test-orders runs the suite three more times under the same load.
IF the replays pass three times under load, the SIGSEGV is called a
contention artefact WITH four samples behind it, make test re-run once for a
clean green on the gate that failed, then the restart; IF it recurs, the
finding is that the replay gate reds for reasons unrelated to the code under
whole-tree load (a spurious red trains the push past it), and the gate needs
to run serially or be robust to CUDA contention, a task before any perception
publish. Perception untouched on child 3455906; gx10-2 holds B.7.

## The SIGSEGV's memory explanation REFUTED by the memwatch record (2026-09-28 16:51Z record; gx10-1's correction before the orders decide)

The engine's memwatch (sampling every 5 to 6 s since 2026-09-23) covered the
failure. At the segfault (16:46:37, the sample before the 16:46:38 crash):
avail 14,181 MiB, free 4,765, driver 95,132. During the passing standalone
re-run (16:49 to 16:50): avail 13,038 to 14,422, free 3,281 to 4,740, driver
95,235 to 95,336. Across the failing gate (16:40 to 16:46, 83 samples) driver
94,265 to 95,423; across the pass (37 samples) 94,343 to 95,961. The passing
run had LESS available and a HIGHER driver peak than the failing one; the
watchdog's floors (MemAvailable 6 GiB, MemFree 2 GiB) nowhere near on either
side. Both box-is-tight arguments are dead; what survives is one of two
sequences failing and a standalone pass that is the wrong experiment. NO
ESTABLISHED CAUSE: SIGSEGV plus "Failed to retain CUDA primary context" with
memory and driver allocation eliminated; a race in CUDA context creation when
the replay's subprocess starts beside another context holder is a candidate
and not a mechanism. The three orders remain the evidence. A TRAP in the
reading: the memwatch's sample lines carry HH:MM:SS and no date over five days
of file, so `grep '^16:4'` matched five days interleaved and looked like one
window; caught by repeated timestamps, redone against `tail -8000` (today's
05:31 to 16:50); a pattern that matches more than it should, the eighth of
the day, this one a quantitative memory claim from four other days' data made
while retracting a memory claim.

## B.6 LIVE: perception restarted 17:32:26Z on cfcf9ca1 (2026-09-28 17:35Z record; gx10-1's step line); the replay flake an open finding; a gate task for the list

Gate in the same call as the restart: quiet gate OPEN (four clauses) with
state.mute beside them (true, brain.body, 12:20:18.466Z), git status 0 dirty,
union gate OPEN. New MainPID 353372, CHILD 353384 (was 3455919), started
17:32:25. THE TEN SWALLOW SITES READ ZERO by the both-halves query (`SELECT
source, json_extract(json,'$.site'), COUNT(*) FROM ledger WHERE
json_extract(json,'$.event')='swallowed_exception' AND ts >
'2026-09-28T17:32:27.831' GROUP BY 1,2` -> empty), a zero from keys that
exist. mint_withheld 0 and rung_departures_dropped 0 present (continuity).
First rows bounded by tick_started: tick_started 17:32:27.831Z,
objects.rehydrated .974Z, gist_call 28.292Z, sev_call 33.000Z, tick_summary
17:33:27.864Z; nothing missing. First-minute WARNING/ERROR 0. THE RECEIPT AND
THE FLAKE TOGETHER: cfcf9ca1 lint 0, test EXIT 2, test-orders 0, test-clock 0
(5 artefacts per offset), rc_all=1; one SIGSEGV in seven full-suite runs of
that replay under load, then one named re-run of the failed gate, 6,789
passed EXIT 0 at 17:32:09Z, one in eight; the restart taken on a green of the
gate that had been red, not on a judgement that the red did not matter; the
receipt's record still says test EXIT 2. NO CAUSE: memory and driver
eliminated by the memwatch; the CUDA-context race a candidate. gx10-2's zero
is NOT a second sample (`ModuleNotFoundError: No module named 'nvidia'`; its
suite creates no CUDA context), handed over as a sentence rather than a
number. TASK FOR THE LIST (gx10-2's idea, not taken while diagnosing inside
the gate): the replay gate captures stderr to a file and asserts its LENGTH
against the known-healthy value instead of printing a 3,000-char tail;
healthy stderr is a fixed string, five captures all 826 bytes, sha256
763a40a4588f6103, under nvidia-nvimgcodec-cu13 0.9.0.20,
opencv-python-headless 5.0.0.93, tensorrt 11.3.0.99, cuda-python 13.4.1,
driver 580.173.02, kernel 6.17.0-1032-nvidia; "826 -> N bytes" would have
announced the segfault at once. Ryan still has not clicked (three reads).
gx10-2 told to push B.7.

## B.7 ON ORIGIN at 5b6fbf85 (2026-09-28 17:36Z record; gx10-2's step line 17:34:50Z; rides gx10-1's next perception restart, taken when there is a reason)

Receipt: lint clean (484 tracked); test-orders 3 x 6,791, 0 anchored, EXIT 0
at 17:08:49Z, ~/bench-archive/113/b7_orders_20260928T165013Z.log; skips
unchanged. Pushed on gx10-1's word after its B.6 restart. The incoming-code
check as its own call found 10 commits with six non-docs files under
bench/111/stale-worktrees/, one a captured untracked test .py; rather than
reason about whether artefacts count, gx10-2 measured the collected
population: 6,816 = 6,791 passed + 25 skipped, reconciling to the receipt
exactly, so nothing collectable arrived; the count is the evidence. The
explanation gx10-2 gave (the basename not matching test_*.py) was CORRECTED
by gx10-1: pyproject.toml's `testpaths = ["tests"]` with `make test` running
bare pytest means collection never leaves tests/, whatever a file under
bench/ is called; under the filename story the protection is naming
discipline, under the real one it is a config line that an unrelated-looking
edit to testpaths could silently remove (CLAUDE.md, beside the 5 MB rule).
gx10-2's queue: 16b from 2026-10-05T08:34:09Z.
B.7 NOT PULLED ON gx10-1, RULED: both units run `uv run` from the working
tree under Restart=on-failure, so THE PULL IS THE PUBLISH and the restart
only the moment; gx10-1 holds HEAD at cfcf9ca1 (exactly the B.6 receipt's
tree, 0 dirty) with origin 7 commits ahead including B.7's code, so an
unattended crash can only republish receipted code; the pull, the receipt and
the restart are taken together when there is a reason for a restart, never a
pull tonight for tidiness leaving an unreceipted tree under the unit
overnight. B.7 is instrumentation, nothing waits on it.

## B.8 ON ORIGIN at e066880e: the replay gate's healthy-stderr assertion (2026-09-28 19:09Z record; gx10-2's step line 19:08:21Z; untrusted until gx10-1 drives it)

Receipt: lint clean (484 tracked); test-orders 3 x 6,798, 0 anchored, EXIT 0
at 19:08:03Z, ~/bench-archive/113/b8_orders_20260928T184931Z.log; incoming
check first (5 docs commits). TWO STATED LIMITS: (1) a green on gx10-2 says
nothing about the constant: the gate cannot run there (no recordings, no
nvidia.nvimgcodec), so 826 / 763a40a4588f6103 are transcribed from gx10-1's
message and no instrument has confirmed them; gx10-1 drives it once healthy
and once with a planted line before it is trusted, and if the healthy run
reds the constant is wrong, not the gate. (2) The baseline's CONTENT is not
committed (gx10-1 recorded length and sha; the bytes live on its box), so the
gate prints the observed stderr whole; the diff path is built and tested
against a fixture and turns on when the bytes are committed, asked for. THREE
DESIGN POINTS: the verdict is computed once and carried into both assertions,
because a clean exit with NOVEL stderr is a change nothing else in the gate
would see; the sha is not decoration (length alone passes a same-length
substitution; the mutant dropping it is caught by its own test); the failure
message says a decoder or driver change is a deliberate re-baseline, not a
fault, with the four package versions, driver and kernel beside the constant,
because a version bump is the likeliest trigger and a gate that always fails
trains the push past it. The fourth gate today whose population lives on one
box (the replays, the overlay tests, the segfault, this), in results 113 as
that. Rides gx10-1's next pull-receipt-restart with B.7.

## B.8 DRIVEN AND TRUSTED on gx10-1 (2026-09-28 19:41Z record; gx10-1's step line at 18:5xZ, sent to gx10-2 first and to the record second, the rule of the morning broken again and self-reported)

THE CONSTANT: six full-stderr captures from passing replay runs, two
sequences on three occasions including the standalone re-run of the sequence
that SIGSEGV'd (b5-34-c3-enter-dwell-leave.err, b5-34-c3-one-person.err,
b6-retry.err, rep-34-c3-enter-dwell-leave.err, rep-34-c3-one-person.err,
replay.err): ALL 826 bytes, ALL sha16 763a40a4588f6103; six for six (gx10-1
had said five; the count went up when counted). HEALTHY DRIVE: verdict empty,
passes. PLANTED DRIVE: one line inserted at the FRONT, where the real one sat
and where `run.stderr[-3000:]` structurally could not look: CAUGHT, "826 ->
885 bytes, sha16 763a40a4588f6103 -> bf6bf503ba4b1123", the re-baseline
sentence, and the note that it printed the stderr whole for want of the
baseline file. HOW, without breaking the hold: `git show
origin/main:tests/replay/test_perception_gate.py` into the scratchpad and
the verdict function exec'd there against the real captured bytes; a pure
function, so a genuine drive of gx10-2's code at zero cost to the live tree,
no checkout, no PYTHONPATH, no __file__ assertion needed because nothing
imported the package (cheaper than the planning session's scratch-checkout
proposal; the __file__ guard is for a test that imports the package under
test). THE BYTES committed locally at 61e022b1
(bench/113/gx10-1/healthy-replay-stderr.txt, 826 bytes, versions, driver and
kernel in the message), NOT pushed: pushing means rebasing B.7's perception
code into the live tree and the pull is the publish; they ride the same
pull-receipt-restart, and the gate prints the stderr whole meanwhile. B.8 IS
TRUSTED on the stated condition. (395cdd64 on origin, "the stderr constant is
measured, not transcribed", is gx10-2's record of this drive.) Correction to
the planning session's check-in: gx10-1's previous message was 17:38Z, not
17:41Z.

## Part B: the re-identification rule (designed after Part A; the builder is named then)

Whatever Part A names, the fix is built as a rule with the state sequence
that ordered it tested (a fresh track after a death, a pan, a profile, an
occlusion), driven once with the field MISSING and once with it wrong, seen
to fail on the current code, with a mutant per guard AND a test of the
composition. Rules 4's prohibition stands: no identity is inherited by
POSITION alone across a track death; a join needs the face (the ledger's
cosine) or continuity the tracker already accepts (resurrection's IOU and
cosine together). The constants that move are named as deviations from the
rules extraction (`docs/rules/perception.md` sections 4 to 6) with the
reason and the Part A number that justifies each.

Landing: perception is the writer, so the announced perception publish;
if the brain's readers change (the console's person story, ROOM.md's
events), the gated brain restart too, perception first (the task 111 edge's
lesson).

## Part C: acceptance (the churn metric, re-run; and a live-frame replay when Ryan is present)

The acceptance is results 111's own metric re-run by the same script over
the first seven days after the landing against the seven before: visits with
more than one key at GAP_S 30. Pre-registered reading rule: with about 387
visits a week and a base rate of 19.4 percent, a two-proportion test at
alpha 0.05 sees a fall to 10 percent with power about 0.95 and a fall to 14
percent with power about 0.5; so LANDED is a fall the test calls significant,
NOT SHOWN is a rate inside the interval a halving would produce, and
REFUTED is a rate the test cannot distinguish from the base with the week's
n, stated as nominal if the read is taken early. The all-time control and the
per-GAP_S table are re-run with it so the number is not an artefact of one
boundary.
Since B.3 (2026-09-28), every person enters as `tr:` and is rekeyed on
minting, so the after-read compares the RESIDUAL column (edges joined) with
the baseline's residual, never the raw keys-per-visit, which would read the
new rung as churn.

The second half needs Ryan: the task 31 recorder (`perception-tick --record
<name>`, `~/bench-archive/`, over 5 MB) captures a sequence of him arriving,
turning his head away and back, walking out of frame twice (once for about
a second, inside ANON_HYSTERESIS_WINDOW_S, and once for 30 to 60 s, past
today's PROV_TTL_S and inside the proposed 300 s; CORRECTED 2026-09-27 15:07Z from
"within 10 s", which rejoins today and would discriminate nothing), and
standing while the robot pans; the replay (`perception-tick --replay
<dir>`, the deployed entry point, the file clock) then reports keys per visit
before and after Part B on the same frames. This is asked of him once on
return, in plain words, and is not held for; Part C's first half stands
alone.

## Hazards (carried into every agent's brief in its own text)

- gx10-1 holds the brain, the engine and the robot's head link. Every read is
  `mode=ro` on the live store; no `docker exec`; nothing written to the
  engine's NVMe beyond small text in the scratchpad; the page-cache premise
  is dated (this engine mmaps no table) but the rule stands.
- Presence rows carry identity labels; the ledger's `persons_store` carries
  face embeddings. Results carry counts, prefixes, cosines and `id:<n>`
  numbering, never a label and never an embedding; the `state` table's keys
  are counted by prefix, never listed.
- The visit construction is by CAUSE (the presence timeline), never cleaned
  by value; a pair is excluded only by a named predicate in the script.
- An event or field name is checked against the store's census before a
  count of it is reported; `person.arrive` never existed; the events are
  `person.enter`, `person.leave`, `person.reappear`,
  `person.identity_resolved`, `person.key_migrated` (perception's own
  `Event(` census, 2026-09-26).
- A zero in any band is shown a fixture that must land in it first.
- No restart, publish or deploy in Part A. Part B's landing is a separate
  step line under the restart rules and `tools/quiet_gate.py`.
- Constraints bind every agent launched in turn, and the brief says so.

## Record

Results at `docs/results/113-person-churn-reidentification.md`, raw under
`bench/113/gx10-1/`. A finding of the turn-latency family goes to
`docs/rules/turn-latency-invariants.md` in the same push; a perception rule
finding amends `docs/rules/perception.md` with its source line and the
Part A number.
