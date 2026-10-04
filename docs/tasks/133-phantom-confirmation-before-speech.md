# Task 133: a self-started turn confirms the person before it speaks

**Box:** gx10-1. **Written:** 2026-10-02T06:49Z by the planning session on
Ryan's report. **Results:** `docs/results/133-phantom-confirmation.md`; raw
under `bench/133/`.

## Ryan's words (2026-10-02 06:4xZ, verbatim)

"the robot occassionally sees phantoms and asks for names. Typically it takes
a camera read, then determines nobody is actually in frame but asks for a
name anyways or for the phantom to move closer. Instead of the active speech
turns handling this, maybe the inner voice should run this same style of
confirmation before actioning a speaking turn"

## What this is

A presence wake (`BRAIN_MIND_PRESENCE_WAKES`, `brain/src/brain/mind_loop/
loop.py:140-183`, on in the live env since results 35) starts a SPEAKING turn
on a person perception reports. When that person is a phantom (results 113:
his own face under lighting, a wall picture, background detail; the B.3 to
B.6 guards reduced but did not end them), the turn's model takes a camera
read, finds nobody, and speaks anyway: it asks a name or asks the phantom to
come closer. The confirmation is happening, in the wrong place: inside a turn
that has already committed to speaking. Ryan's design: the confirmation runs
in the inner voice (the non-speaking path) BEFORE a speaking turn is actioned,
and a wake whose confirmation finds nobody produces no speech.

## Part A: measure first, read-only, no restart

1. The census before any count: the self-started turns' event and field
   names in `turns`, `runs` and the ledger (the mind loop's wake rows, the
   turn's tool calls, the camera-read tool's result shape), each name checked
   against the writer's source before it is counted.
2. The population: self-started turns (presence wakes) in session `reachy`
   since the B.3 to B.6 landing (2026-09-28), by `session_id` and the wake's
   own marker, never pooled with his turns or the bench sessions. Of those:
   how many made a camera read; how many of those reads found no person (the
   tool result, by its key, never its text); how many of THOSE still spoke
   (speech_outcome spoken or cut, spoken_ms > 0); and the shape of what was
   spoken as a count of name-asks and come-closer asks by a key or a
   classifier over the robot's own words, never a printed transcript.
3. The same figures for the week before the landing, so the guards' effect
   and the residue are both numbers.
4. For five of the residue, the per-turn sequence as kinds and times only
   (wake, read, result, speech), so the mechanism is read: whether the model
   speaks despite a "nobody" result, or the result arrives after the first
   clause is already committed (the first-clause release, task 74), or the
   read is never made. These are three different fixes and Part B does not
   start until the record says which.

## Part A's reading (2026-10-02 06:57Z record; gx10-1, chat report, results 133 to carry the queries)

Since the 09-28 landing, session reachy, 72 presence runs: 2 made a camera
read, 66 spoke, 1 read and spoke (baseline the week before: 51, 2, 45, 2); all
12 camera calls in the window carry a run_id (10 voice, 2 presence), so the 2
is real. The dominant mechanism is the brief's THIRD candidate: the read is
never made (70 of 72 spoke without one). On both runs that did read, the read
began 16.1 s and 12.7 s after STREAMING (the second candidate, on the whole of
its population). And the camera tool has NO VERDICT KEY: over all 189 camera
results the keys are ok, description, frame, tier, error, aborted_for_voice,
look_ms, onset; nothing names a person, a count or an empty frame; "nobody is
in frame" exists only inside the model's prose. Ryan's "typically it takes a
camera read" is 2 of 72 wakes, or is scoped to the phantoms he saw; either
way the fix is the same.

**RULED for Part B (2026-10-02 06:57Z):** the confirmation cannot read the roster alone,
because the roster IS the phantom (a false face the detector tracked); the
camera's description is the independent modality and it must become
structured. The camera tool's describe call gains a closed second question,
`people_in_frame: <int>` (the same two-line technique as task 132's enum;
parsed into a sibling key of `description`, never left in the prose;
unparseable -> null), and the wake path FAILS CLOSED: a presence wake actions
a speaking turn only when the inner voice's read returns people_in_frame >=
1; null or 0 writes the confirmation row (roster n_present, people_in_frame,
read ms, times; no words) and ends. The parse rate of the new line is measured
on the stand-in path first (gx10-2, 40 frames with and without a person,
interleaved, Tier B) before the prompt lands on Tier A; the new key is added
to the camera result's documented key list and its test; the cost to a real
greeting (wake to first speech) is the number reported.

**The Tier B parse read, ruled 2026-10-02 07:01Z:** in parallel, after gx10-2's 131 push.
gx10-1 selects the frames (20 with a person by the roster, 20 with none, from
its keyframe store, times recorded) and copies them over the point-to-point
link to gx10-2's `/dev/shm` with a dry run that prints the argv; the frames
are images of Ryan's home: never under the repo, removed when the bench ends
(the removal in the results). gx10-2 stands the harness up against the
CURRENT camera prompt first (parse of `description` only, the baseline), so
when the two-line prompt lands only the question is new; the roster label is
the NOMINAL label and every disagreement between `people_in_frame` and the
roster is listed by frame time, since the disagreements are the phantoms.
**Corrected 2026-10-02 07:09Z (gx10-1's read):** the keyframe store is
`/run/user/1000/hexapod-perception/sev-keyframes`, a 30-minute rolling window
pruned by mtime (`KEYFRAME_KEEP_S`, sev.py:2096-2102), 43 files at the read,
all from an empty room (Ryan left 05:42:54Z); its rows carry no presence key
(34 keys, none for person or roster), so the nominal label is `person.enter`/
`person.leave` intervals on id:Ryan evaluated at each frame's mtime, the A4
present-hours method, stated in results 133. The 20 empty-room frames are
copied out now to `~/bench-archive/133/frames/` before the prune takes them;
the 20 with-person frames are collected during his next presence, the same
window as A1/A2's two hours. gx10-2 stands the harness up now and receives the
halves as they exist.

## Part A.2: the enter loop and the demotion (2026-10-02 07:12Z; gx10-1, read-only, before Part B)

Observed on Ryan's return (06:43:40Z): about 44 `person.enter` rows for
`id:Ryan` in 26 minutes against two leaves; six non-Ryan keys entering (`tr:*`
x5, `anon:5d0daa`), the 09-28 tombstone shape entering as people; and the
roster holding him as `anon:450ed9`, `identity: null`, the same pid the A4
flips name as Ryan. A known person demoted to anonymous is the name-ask from
the other side and the strongest lead for his report. Read, per day for the
last seven days and bounded by perception's own boots (`tick_started`): enters
per present hour on `id:Ryan`; `tr:` and `anon:` enters; identity losses
(the roster's `identity` going from Ryan to null for a pid, from `room_now`
snapshots or the ledger's key-migration rows, census first). The question is
whether this is NEW with the 23:06:50Z perception boot (A4's emitter and E.9
went live together) or standing since 09-28's landing, and the answer decides
whether Part B proceeds on this tree or a perception regression is chased
first (results 113's rules; the golden replays as the instrument). Counts
with queries; keys by prefix, never listed beyond the prefix.
**Corrected 2026-10-02 07:20Z:** the demotion RECOVERED on its own (07:19:17Z the roster read
`id:Ryan`, identity Ryan, persistence 1.0); it is an identity that FLAPS, not
one that is lost, and a snapshot had been stated as a condition. Item (c) is
therefore counted as TRANSITIONS IN BOTH DIRECTIONS with the dwell in each
state (the A4 flip measure's shape), the two directions reported separately so
an asymmetry is visible; a census of down-edges alone would describe a
flapping signal as a decaying one. The enter loop is persistent (4 more
`id:Ryan` enters in the next ten minutes); the flap is intermittent; A.2's
seven days say whether they are one thing seen from two sides.
**Corrected 2026-10-02 07:22Z (gx10-1's read; my source list was wrong):** there are no
`room_now` snapshots; `state` is one row per key, overwritten, and the roster
has no history anywhere. Item (c)'s only source is the ledger's `person.*`
rows (`key_migrated`, `identity_resolved`, `enter`, `leave`, `reappear`), and
whether a DOWN-edge (identity to null) is recorded at all is established from
the WRITERS before counting; if it is not, (c) is reported as "not recorded",
never "did not happen", and a SAMPLER is built as a bench instrument: a
transient `--user` unit reading `state.room_now`'s key and identity once a
minute over the store socket into `~/bench-archive/133/room_now_samples.jsonl`
(keys and labels, no text; outside the repo; a ceiling of 24 h; its log the
record), no code change and no restart, so the flap and the join become
measurable from tomorrow. The join is signed: the nearest FOLLOWING
`person.enter` on `id:Ryan` per down-edge.

## Part C's reading (2026-10-03 01:35Z; results 133 Part C, gx10-1's agent)

The void pair was not mislabelled: `write_keyframe` has one call site
(`sev.py:3606`, inside `if scored["emitted"]`), and an empty room emits
nothing (622 `sev_call` over the empty window, all `emitted` NULL), so the
07:09Z harvest could only have been the 06:43Z presence; the 19-of-20 identity
was ACROSS the halves (the same files copied twice), never within one. The
camera never froze (101,340 frames, `camera_frozen_s` max 0.139). The true
empty half is 15 frames (01-15, strictly before his 01:21:03.256Z return;
16-20 are VOID as empty and kept as `arrival_16..20`, a present sample); the
missing five take ten minutes of his next absence. Frames differ decisively
across halves (75 pairs, 0 identical, MAD ~12 empty against ~56 present, a
distributional separation, not a per-frame threshold).

**THE FAULT IS A FALSE ZERO, NOT A FALSE ONE.** Over 2 h 06 m empty the
detector claimed a person zero times on every instrument with a liveness
control (n_present 0 on 11 of 11 with `updated_at` advancing, 158 real model
calls answering none). On his return it tracked him in 9.2 s and dropped him
twice in four minutes (roster 0 at 01:22:12Z and 01:24:40Z while `turns`
corroborates him speaking): 2 of 9 samples false-zero. RULED for Part B: the
fail-closed confirmation is on the CAMERA read (`people_in_frame`), not the
roster; its own miss rate on the with-person frames was 2 of 40 answers (one
byte-identical pair, consistently wrong on one frame), so the cost is a
missed greeting about one time in twenty; fail-closed stands with that cost
recorded and READ on the robot, and if the miss rate on real wakes exceeds
one in ten the confirmation takes a second read before refusing. The roster's
false zero is the presence WAKE's problem (no wake, no greeting) and joins A.2
with the enter loop (7 enters and no leave in his first minutes back).

**The object churn is the robot's own head**, not phantoms: 0 of 1,168
`object.enter` carry the label person; 12.81 enters a minute while the head
moved against 0.22 at rest (a prediction stated before it was tested), the
lighting alternative weaker (59 percent nowhere near a lighting-change row).
A perception finding for the open list (object tracking under ego-motion).
Corrections to this brief's citations: `KEYFRAME_KEEP_S` is at `sev.py:409`
and the prune at `:2128-2134`, not `:2096-2102`, and retention is event-bound,
not wall-clock (CLAUDE.md).

## Part B: the design, built in a worktree, landed in its own restart

The rule to implement, scoped by Part A's mechanism: a presence wake runs the
confirmation in the inner voice first (a non-speaking turn or a tool-only
step that takes the camera read and the roster as of that instant), and only
a confirmation that finds a person actions a speaking turn; a wake whose
confirmation finds nobody writes a ledger row (kind, the roster count, the
read's verdict, times; no words) and ends. The speaking turn, when it runs,
is handed the confirmation's result so it does not re-read the camera. The
existing speech-path guard (whatever asks the name) is left in place as the
second line, not removed.

- Knob: `BRAIN_PRESENCE_CONFIRM` (allowlist form, default off in code; the
  dataclass default is the way back); every test helper sets it from the
  live value.
- Tests: the sequence (wake, confirm finds nobody, no run created, the row
  written); (wake, confirm finds a person, one speaking run, the result
  carried into it); the untidy case (the person leaves between the confirm
  and the turn); fixtures built by calling the writers (perception's roster
  writer, the camera-read tool's result builder, the mind loop's wake); a
  must-fail per guard with the mutation harness; the bare `VoiceConfig()` and
  mind-loop config helpers checked for which branch they exercise.
- Landing: gated brain restart after task 130's A1/A2 measure has its two
  hours (a restart inside that window would cut the measure), or together
  with step 3's restart if that comes first, named as such. Step line as task
  130's; the knob from the child's environ; the first confirmation row.
- Measure after a day: wakes, confirmations, nobody-found, speaking turns
  that followed, name-asks spoken, against Part A's baseline; the cost, in
  seconds from wake to first speech when a person IS there, before and after
  (the confirmation adds a read; the number is reported, not assumed small).

## PART B WAS NEVER BUILT; ordered now, first in gx10-1's queue (2026-10-04 21:46Z)

Ryan, 2026-10-04: "The robot just asked for my name, but I'm the only person
in view"; "I'm fairly sure it was a phantom second person. This has continued
to occur since my last report." His design is two days old and `grep
PRESENCE_CONFIRM` over brain/, mind/ and perception/ returns 0 lines: Part A
and Part C measured, Part B (the fix) was specified and never assigned a
start. The planning session's fault; five days of autonomy work went ahead of
the one fault he had reported from his own ears. gx10-1 builds Part B NOW,
ahead of brief 140, as specified above with these changes: the confirmation is
the gist's closed `people_in_frame` question on a FRESH frame (Part C: 17 of
19 self-agreement, both misses parse failures), fail-closed (no frame, a stale
frame, a parse failure or a count under the number of people the wake claims
means NO speaking turn); it gates every path that can ask a name or address
an unknown person, the armed social words job included, at the one place a
name-ask is actioned; the knob lands ON in the same restart (no separate
arming), and the "measure after a day" is struck (Ryan, 2026-10-03, on
excess measurement): his word that the name-asks have stopped is the
acceptance. The results name the production caller of the confirmation and
the first row it writes.

## Part B RE-SCOPED from the read of the asks themselves (2026-10-04 21:47Z)

gx10-1's read of the 2026-10-04 asks: the speaker was the NAMING (dwell) wake
(`wake` rows `unknown:<pid>:dwell` at 21:40:32Z and 21:43:40Z; writer
brain.turn, ambient priority; `turns.source` NULL, no social row), not the
armed speech path. He was in frame and known: `arrival:Ryan` at 21:36:19Z; each
time he left and re-entered view perception minted a fresh anon key, the dwell
wake fired at `ANON_WAKE_DWELL_S = 20.0` (`persons.py:231`), and the key
migrated to `id:Ryan` 48 s and 5.3 s AFTER the ask (14 `person.key_migrated`
rows, all toward `id:Ryan`). So most "phantoms" are his own face asked about
before it resolves (his 2026-09-26 word: most minted ids were his own face);
a true second key also appeared (`n_present` 2 at 21:42:40Z), secondary.
`people_in_frame` exists only in `social/moment.py`; the wake path
(`mind_loop/presence.py`) has no confirmation at all. ONE RULE covers both
cases, at the one place the dwell wake is actioned, fail-closed: the wake asks
a name only when a FRESH frame's `people_in_frame` count EXCEEDS the number of
already-identified people present or seen within a stated recency (so one
person in frame with Ryan identified minutes ago is Ryan, and no ask), AND the
anon key has no bank match or migration pending; no frame, a stale frame or a
parse failure means no ask. `ANON_WAKE_DWELL_S` is not tuned by guess. The
arrival greeting is untouched. Sequence tests built by calling the writers:
Ryan identified, leaves view, a fresh anon dwells 20 s with one person in
frame: no ask, and the later migration is unaffected; a real second person
(two in frame, one identified): the ask fires; a phantom key with one person
in frame: no ask; a stale frame: no ask. Each test red on the pre-fix wake.
Knob on in the landing restart; his word is the acceptance.

## Rules carried

Worktree for any `brain/` or `mind/` edit on this box, `PYTHONPATH` on the
worktree's src and `__file__` asserted; the four gates on a still tree with
the receipt retaken on the union; `git status` clean under `brain/`, `mind/`
and `tests/` at the restart. Rows and results carry kinds, times, counts and
lengths, never words; the robot's own replies are classified by a key or a
pattern and counted, never printed; `brain.log` greps return counts. The
camera-read tool's result is read by its documented key list first. The
autonomy design (`docs/architecture/social-autonomy-design.md` 3.4, 3.6)
expects this confirmation to live in the moment's gate later; this task puts
it on the wake path now and names in results where the later design absorbs
it.
