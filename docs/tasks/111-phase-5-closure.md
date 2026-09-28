# Task 111: closing Phase 5 and the Phase 4 leftovers (gx10-1 reads, deploys and lands; gx10-2 builds in the repo)

Written 2026-09-25 by the planning session from `docs/results/111-phase-5-carried-items.md`
(gx10-1, 63cb0698: 93 carried items, 31 DONE, 45 OPEN, 8 MOVED, 4 SUPERSEDED,
5 part-closed, 1 UNKNOWN, each with the citation that establishes it; it
supersedes `REWRITE-PLAN.md:1368-1471` for these items) and from results
35's arrival read (d3858885). Ryan's direction, 2026-09-25: "Let's work to
close out Phase 5, the housekeeping items, then switch over to the remaining
console views." Cite results 111, never results 39/40 by line: six of their
line citations are dead, and the Phase 4 consolidated list numbers 12 and 13
twice.

## What "closed" means here

Every OPEN row in results 111 ends in one of three states, written into
results 111 beside the row with its citation: DONE (built, landed, and the
instrument that shows it fired at least once, or the record corrected), MOVED
(to a named later task or phase with the reason, never "later"), or DROPPED
by Ryan's ruling. A row is not closed by a test alone (the untested-rules
family) and not by the code existing (four rows in results 111 were "it
exists, so it must be shipped" with no production caller). Rows whose
instrument lives only in the brain's memory (results 111 §6.4.1: rows 6 and
7) close only when they gain a SINK (a ledger row or a health field), never
by another observation window.

## Part A: the record (gx10-1, first, cheap, no restart)

A.1. Dated corrections into the results files results 111 §6.4.2 names:
results 57:170-172 (next-slice 34 implemented since), results 51:359-363 (the
quickjs harness mis-cited into tests/), results 40 E.3 rows 14, 18, 19, 20,
and results 39 Part D's buffer arguments, which rest on a 256 ms dmix figure
body 0.8.3 corrected to 64 ms (results 111 §6.2.1). The Phase 4 consolidated
list renumbered so 11, 12, 13 are used once each, with the mapping.

A.2. `brain/src/brain/console/health.py:388` still answers "perception is
Phase 4; no perception process exists yet" while perception writes the room
row, and `tests/contract/test_console_api.py:561` pins that exact string:
both changed in one commit, the health line saying what perception is and
where its health is read, the test asserting the new sentence and driven
once against the old one (results 111 §6.5).

A.3. The two source comments that still call settled questions open
(`perception/persons.py:64-66` and `perception/replay.py:621-625` on
`ANON_THETA`, results 111 §6.2.9) corrected to cite the ruling.

## Part B: the body's open rows (gx10-2 builds in `body/` from the repo; gx10-1 deploys the wheel to the Pi by the route in CLAUDE.md, one version, one announced stop and start)

B.1. The shell wheel's five carried items, none shipped in 0.8.0 to 0.8.4
(results 111 §3): the filler's rendering (the beep volume knob wired to a
knob a caller sets, the cadence halved, the ~2.5 s onset; `sfx.py:107`,
`shell/audio.py:2524`, `sfx.py:485-501`); the eyes' idle cue (the brain never
sends the frame and `_decide` returns before the tag can be None,
`emotion.py:464-475`, so this is a brain-side change too); teardown step 5 on
a closed SDK socket (`app.py:1578`, `manager.py:737-769`); a motion-fault rate
limit (`motion/health.py:244`); the gains block's first second
(`mixer.py:597, 807`, plus its contract line).

B.2. The teardown's abandonment path (untested rows 14 and 15; results 111
§6.2.4): results 40:2663 recorded a teardown stopping at step 4, four seconds
past budget, with no abandonment line; the path is driven once on the bench
shell with a step that hangs, the abandonment line seen, and a SINK added (a
`body.teardown` ledger row or a status field) so production status stops
being UNKNOWN.

B.3. The double tap and `TOUCH_WARMUP_S` (rows 3, 4): `frames.py:282 touch()`
has no caller, so no tap can arrive. RYAN DECIDES whether the head-tap
feature is wanted; if yes, the touch poller (`REWRITE-PLAN.md:1467-1470`) is
built and the two rows close by a real tap; if no, both rows and the poller
are DROPPED and the gesture code says so.

B.4. The remaining Pi-side rows (results 111 §2): the object look (Pi item 1:
`as_target 0, open_loop 0, asks 0` after 398 `[LOOK:` turns; find why the
brain never asks and fix or drop); the DoA consumer's `absent_reason`
contradiction (item 10); `LOOK_AT_PERSONS` and
`PERCEPTION_OBJECT_BEARING_PERSONS` both off and pinned by a test (item 14:
RYAN DECIDES whether the robot should look at people by bearing); the empty
voice final buying a run (next-slice 26: `turn_route.py:203-213` returns NEW
before the empty-text check; fix with a test on an empty final); the emotion
clear frame never sent and the mood frame's missing periodic sender
(next-slice 18, 19); the shell debug tap for received frames (12 of 09-17);
`reaches_robot(session_id)` and the `sent` to `built` rename (13 of 09-17).

B.5. The daemon answers unauthenticated on the LAN (Pi item 15, confirmed
2026-09-25T18:48Z from gx10-1 with no token): RYAN DECIDES between binding
the daemon to the head link only and leaving it; the shell and wedge halves
are DONE. The Pi's volatile journal and missing RTC (item 13) are stated as a
property of the platform with the one consequence that matters (journal
lines survive only since the last boot) and DROPPED unless Ryan wants a
persistent journal.

## Part C: the gateway's open rows (gx10-2 builds; gx10-1 lands at gated restarts)

C.1. The playback gates' position source (untested rows 8, 9): `echo_position`
and `echo_refuted_by_position` have 0 rows ever while `position_device_reads`
is 4.3 million; the gate is driven once with a constructed echo that the
position must refute, and the row is seen to be written.

C.2. The crowd/name gate (row 11): `_barge_input` fills neither field
(`session.py:2939-2969`, `gates.py:486-498`); filled from the diarizer's
speaker count and the name hit, with a test on a two-speaker barge.

C.3. The 80 ms `TTS_SPEAKER_PREFILL_MS` (row 12's open third), the store's
`LineTooLong` reply path (row 16), `classify_error` / `FATAL_ERROR_CODES` (row
17, 0 rows of any of its codes ever), the console `beep` (row 18), the
byteswaps and `load_sounddevice` staleness (row 20), and `gates.CARRIED`'s
four wrong `exercised` flags (row 22): each driven once by an input built to
take its branch, per CLAUDE.md, or DROPPED with the reason if the branch
cannot be reached by any real input.

C.4. `HALLUCINATION_TIERS` (row 10, results 111 §6.2.3): parked on "no word
timings", which have existed since 2026-09-12; either built on the timings
now on the wire, benched against the twelve clean utterances and results
103's constructed cut-offs, or DROPPED with that reason.

C.5. The greeting on arrival (results 35's arrival read, d3858885): the
arrival turn's prefix WARMED at `person.enter`, inside the ~5 s the presence
poll already spends, so the greeting finds a hot cache (design first beside
96 B's warm machinery: can the enter arm a warm without a wake; the cost when
the arrival produces no turn); the six stale refusals after 166 to 387 s
delivery gaps, with a valve left shut (`loop.py:291`, `reflective.py:404`) the
surviving candidate, decided by an instrument not a guess; the 14 of 80
silent arrivals by cause; the person key's `tr:` to `anon:` transition
recorded so every wake joins (6 of 80 do not). A presence cadence only after
the warm, for the mean.

## Part D: perception's leftovers and the missing instruments (gx10-1)

D.1. The bearing fill (Phase 4 leftover; next-slice 6 and 11): the roster's
`yaw_deg`/`yaw_frame`/`head_yaw_deg` is a parallel key set and the durable
`entities` column and the `object_bearing` route are untouched, 29,788 object
rows identity-TF and position-free; `perception_views.py:1115` hardcodes
`IDENTITY_TF` and names this as its blocker. The design read (what frame the
object rows can carry given the head pose now arrives, `room.py:869-872`)
before any write; then the column, the route and the console view in one
change, or MOVED to Phase 6's perception half with the reason if it needs
the base pose.

D.2. The tracker's identity churn (last substantive change 2026-09-14):
measured from the store first (how often one person becomes two keys in a
visit; the `tr:` to `anon:` to `id:` migration results 35 hit), then fixed or
MOVED with the number.

D.3. `stage_counters` keyed by dotted path (next-slice 1), the object table's
residual (6), task 36 D.2's state carry never non-zero (8d), the per-stage
last-call age on perception's health (unnumbered (a)), SEV never keeping a
clip (23; results 106 built the row, not the keep): each DONE, MOVED or
DROPPED with its citation.

D.4. The instruments with no sink or no correlation (results 111 §6.4.1 and
next-slice 31, 32): rows 6 and 7's in-memory counters gain a ledger row or a
health field; every `model_gateway` row gains a request id that the engine's
log can be joined on (0 of 1,057 today carry one) and the queue depth at
submit, so the ~5 s wait after an aborted ambient generation and the 7.8 s
`cached_tokens 0` calls can be attributed; `prefix_tokens` compared against
the engine's `prompt_tokens` at every warm (unnumbered 2026-09-23 03:52Z); the
STT reconnect backoff's live instrument (8a); the re-embed job that two
docstrings promise in the present tense (21): built or the docstrings
corrected.

## Part D read (2026-09-26 00:02Z, gx10-1; the draft lands as results 111 section 7); rulings

D.6 (NEW, a live defect): every `[LOOK:<object>]` aims wrong by exactly the
current head yaw. `look.py:153` takes the route's `yaw_deg`, which is
CAMERA-relative (`perception_views.py:1508/1537` from `_command_yaw_deg`;
`IDENTITY_TF = "head_camera"` at `:1115` is "the frame every bearing in
this store is measured in"), and `:174-176` hands it unchanged to
`v2.build_look_at`, whose body reader (`consumer.py:247-249`,
`manager.py:452-454`) treats it as ABSOLUTE ("pulls head.yaw + body_yaw
hard toward yaw_deg"); they agree only at head yaw 0. `gaze.py:307-310`
describes this exact failure in prose while a sibling commits it. RULED:
gx10-2 builds the fix after the empty final: the brain converts at the one
call site (absolute = camera-relative + `head_yaw_deg` from the same room
row the bearing came from, the frame named in a comment beside
`gaze.py:307-310`'s), with tests at head yaw 0, +30 and -30 seen to fail
first and a test that the body's reader is unchanged; gx10-1 lands at a
gated restart and reads the first ten `[LOOK:` turns' commanded against
measured yaw. Not urgent (Ryan away; the path fires from the idle refresh
and the tool), but it is the first thing he would see wrong on return.

D.1 SPECIFIED, not moved: the `body` frame is reachable (body_bearing =
head_yaw_deg - bearing_deg, both in hand at write time); `map` is not
(`BODY_POSE_WRITES` carries no position; `base_state.heading_deg` null
until Phase 6). The compensation is WRITE-side because `state.body_pose` is
one replaced row with no history. One landing: `objects.py:533-542`,
`tick.py:1229-1230`, `objects.py:741-754` behind an ACL migration,
`room.py:727-741` moving with it (or `_bearing_of` mixes two frames), the
brain reader, and `objects.py:758-760` `_mark_of` kept gating on the
camera-frame bucket so a stationary shelf does not re-write on every pan.
RULED: gx10-2 builds from this spec after D.6; gx10-1 lands as one
announced perception publish plus a gated brain restart.

D.2 MEASURED THEN MOVED: at GAP_S 30, 201 of 1,187 visits all-time (16.9
percent) and 75 of 387 in 7 days (19.4) carry more than one person key,
and every one resolved to at most ONE identity: one person becoming N keys,
never a crowd; collapsing every recorded edge removes 4 of 201, so
re-identification is the fix and it is MOVED to Phase 6's perception half
with the number. Beside it, a 111 item that stays: the store records the
`anon:` to `id:` edge twice (`retired_from` 1,293 rows, `was_key` 426) and
the `tr:` to `anon:` edge nowhere (86 `tr:` episodes, 0 joined, 136 `tr:`
rows with pid NULL); RULED gx10-2 records the `tr:` to `anon:` edge where
the transition happens, one field, tested.

D.5 CORRECTED: the every-boot warning is `app.py:561-563`
`compare_lock_to_engine`, whose engine side is `/v1/models` `root`, which is
`args.model` verbatim (no revision field on ModelCard); `engine_boot.py`'s
`compare_boot` is a different check that reads a snapshot from docker
logs. The engine did report a snapshot on 2 of 52 rows (2026-09-21); it
broke at task 58's cutover to the MiaAI launcher, which passes `$MODEL_ID`
and never the path or `--revision`. The sha is on disk and matches the
lock. RULED as specified: `lock_tier_a` returns `repo_dir`, a never-raising
`disk_snapshot()`, substitution only when the engine's snapshot is None
AND the repos match, `engine_snapshot_source` on the row so sources never
swap silently; and `engine_boot`'s `lock_agrees` gains a sink (0 rows carry
it anywhere; the rows 6 and 7 shape). gx10-2 builds.

D.4: all five instruments specified with an existing writer, cost and the
test that sees each fire; rows 6 and 7 each have a sink 130 lines away.
The request id: one ALREADY ARRIVES and is thrown away (`data["id"]`,
`chatcmpl-...`, never read at `gateway.py:1017-1021`, and a declared
LedgerRow column), so it is one `dict.get` and no HTTP; RULED gx10-2
builds it first of the five. Eleven quoted figures corrected in section 7;
the two that matter: `yaw` is NOT NULL on all 29,861 object rows (the
"position-free" wording hid that), and ALL 31,559 `model_gateway` rows are
double-encoded, so the `json_extract` behind "0 of 1,057 carry a request
id" returned NULL for every key; the conclusion survives a correct decode,
the method could not have established it. One UNKNOWN left open with its
reason: `sev_event.keyframe` is a path on 5,511 of 6,480 rows and the
directory does not exist; RULED gx10-1 takes the read that settles it
(tmpfs across a boot, or `KEYFRAME_KEEP_S`'s sweep) when D's draft is
landed.

## D.7 (NEW, 2026-09-26 00:07Z): perception's runtime files live in a directory the brain's unit deletes

The keyframe UNKNOWN settled (gx10-1): `brain.service:234` has
`RuntimeDirectory=hexapod` with `RuntimeDirectoryPreserve=no`, so systemd
deletes and recreates `/run/user/1000/hexapod` every time the brain unit
stops (right for the brain's socket, its own comment says); perception
writes its keyframes AND the SEV pause file into the same directory, and
`perception.service:53` names the coupling as a feature. Ruled out: no
reboot since 2026-09-10; the sweep unlinks files, never the directory. So
the 23:27:04Z brain restart deleted the keyframes, and A BRAIN RESTART
SILENTLY RESUMES SEV (the reader treats an absent pause file as running, by
design; no error, no row). Two pauses and three restarts today did not
overlap by luck; had they, the rows would have carried `paused` from a
read-back taken before the restart, a contaminated population announcing
nothing. RULED: perception's runtime state moves to a directory perception
owns: `default_pause_path()` and `default_keyframe_dir()` default to
`~/.local/state/hexapod/` (the pause path's own fallback when
XDG_RUNTIME_DIR is unset) or a perception `RuntimeDirectory` of its own,
never the brain's; the brain's `speech-onset.json` stays where it is (it
is the brain's). gx10-2 builds it after D.6 and before D.1 (the benches
depend on it), with a test that a pause survives the brain directory being
removed; gx10-1 lands it at the perception publish D.1 will also need, or
its own if D.1 is far. Until it lands, a bench that pauses SEV records the
brain's pid at start and end and refuses its rows if they differ.

## The empty final (next-slice 26), ruled (2026-09-26 00:36Z)

gx10-2's read: `Route.NEW` did two jobs; the in-flight branch read it as
"ack and drop" and the idle branch (`engine.py:750`) never called
`route_final` at all, so an empty final into a quiet session bought a run
from every non-voice submitter (console, the Pi's v1 chat.send, the inner
voice), under a comment claiming the gateway's `has_speech` refused it (true
of the voice path only). Landed unobservably: `Route.DROP`, one
`is_empty_final` predicate for both readers, the empty check first, a test
that NEW is unreachable from `_route_for`, the misnamed test renamed. HELD
on a frozen protocol: dropping the idle-branch empty send reclassifies it
from admitted (ack, no user_message, one terminal run_state) to dropped (ack
with run_id null, nothing else), and `test_an_empty_send_still_acks_but_
sends_no_user_message` HUNG make test for 20 minutes waiting for a terminal.
RULED: take it. body-protocol v1 sections 3.1, 4.1 and the invariants are
amended by the planning session (this commit) to name an empty `text` as a
fourth reason for the null-run ack; gx10-2 lands the one line, rewrites
that contract test to the dropped sequence, and the strict xfail flips. And
the observability gap is CLOSED in the same row rather than recommended: a
`turn_dropped` ledger row with the reason (`empty`, or the gate's name) for
both drop paths, declared in row_keys, since a drop that leaves no row
cannot be counted and the in-flight drop has always been silent. The
`has_speech` question (punctuation-only finals) is left as recorded, a
different question.

## D.6 re-ordered behind D.1 (2026-09-26 01:29Z, gx10-2's read)

The defect confirmed four ways (the route's yaw_deg is camera-relative by
IDENTITY_TF; look.py passes it unchanged; the body's `look_yaw_with_hold`
drives to it as absolute; gaze.py:307-310 predicts exactly this). THE SIGN
IS ADDITION, derived twice: room.py:830-832 `body_bearing = head.yaw_deg -
degrees(bearing)` (bearing positive right, yaw positive left) and
`_command_yaw_deg = -degrees(bearing)`, so absolute = head_yaw_deg +
yaw_deg. THE ROUTE'S `yaw_deg` MUST NOT CHANGE: the Pi's parser is a second
consumer whose 60-degree envelope depends on it (perception_views.py:
1432-1435). THE BLOCKER: there is no pose on the OBJECTS path; room.py's
`_person` writes yaw_deg (body frame), yaw_frame, head_yaw_deg and
pose_age_s onto roster entries only, the object match dict carries no pose,
and the entities row has only camera-frame yaw; that fill is D.1. And the
live path is objects-only (LOOK_AT_PERSONS off by Ryan's word). Adding the
CURRENT head yaw to a bearing taken at another head yaw (`located: false`
is an answer from memory) would swap one silent frame error for another.

RULED: option 1. D.1 first (the write-side fill gives objects a body-frame
bearing at sighting time, with the pose it was taken at), then D.6 becomes
look.py READING the compensated angle and its `yaw_frame` for persons and
objects alike, no arithmetic at the call site, the arithmetic in one place
(room.py's); a look whose row carries no frame or a stale pose is REFUSED
rather than aimed wrong, with a `turn_dropped`-style reason. gx10-2's order
becomes D.7, D.4's request id, the tr:->anon: edge, D.1, D.6. gx10-2
writes the sign derivation and the two-consumer constraint into results
111 now so D.1's author has them. gx10-1 settles whether the LOOK path is
live at all (`asks 0` after 398 `[LOOK:` turns with the tap wired at
app.py:1666: the route never answering `found` for the robot's tokens, or
the `bearing_conf` floor refusing them); if the route is never reached,
D.6 is LATENT, not live, and results 111 says so.

## D.6 is LATENT (2026-09-26 01:32Z, gx10-1's read), and the LOOK tap's counters join D.4

From brain.log, counts only: 384 `look_at:` lines, 383 `resolved to nothing`,
1 frame emitted (2026-09-17 07:52:11Z, `[LOOK:desk] -> 2.2 deg`), 0 refused
by the bearing_conf floor, 0 route errors. The tap is reached and the route
answers not-found on 383 of 384, consistent with all 29,861 object rows
being head_camera with `located = 0`. So EVERY look that resolves is wrong
by the head yaw, and almost none resolve: D.6 is LATENT, reaching the body
about once in eleven days; "wrong today on every [LOOK:]" is corrected in
results 111 section 7 and here. B.4's `asks 0` was an in-memory counter
read after the 23:27Z restart with no [LOOK:] since (a lifetime count would
read 384): rows 6 and 7's fault family, a third instrument; RULED the LOOK
tap's three counters (asks, unresolved, sent) join D.4's sink list. The
D.1-then-D.6 order stands and is strengthened: with located 0 and no pose
on the objects path there is nothing to compensate with. Why the route
answers not-found for the robot's own tokens (383 of 384) is the question
that decides whether LOOK does anything at all, and it is asked in Part B's
object-look row (Pi item 1) rather than here.

## D.4's two sinks, D.5 and the empty final LIVE (2026-09-26 01:47Z, gx10-1): restart 01:45:18Z, child 1246099

a42eebb5 (rows 6 and 7's sinks), 4c4c2969 (D.5), d5060648 (the 106
pause-row residual), with gx10-2's b79331b9; 6,378 / 22 / 1 on the live
tree; quiet 26,768 s; knobs unchanged, aligner skipped 0 slack 567. D.5
VERIFIED LIVE: the "different snapshot" warning 0 times on this boot against
48 on every previous one, and the new sink wrote `engine_boot_verified` at
01:45:19.306Z with no `models_lock_engine_disagree` beside it. Two flagged
behaviour changes: `compare_lock_to_engine` returns None (not False) when
either snapshot is unknown after the disk attempt, and `compare_boot`'s
`lock_agrees` is None on an unreadable lock; the repo comparison still
answers False on a real divergence; a warning covers the both-readable-
still-incomparable case. Corrections: the 106 pause-row fix had landed at
8b2177a5 a day earlier (gx10-1's "owed" was stale); line numbers are not a
stable citation in the engine log (bare carriage returns from progress
bars make splitlines and grep -n disagree), so the fixture selects by
content. The agent misdiagnosed two reds as environmental (no console
script in a worktree); on the live tree they are `exited 139`, a SIGSEGV in
the perception-tick child under GPU pressure (task 97 C's family), an
INTERMITTENT, green on every make test tonight and named as such. NOT LIVE
yet: d5060648 and 8b2177a5 need the perception publish, which waits for
D.7 and D.1 so the counters reset once. Task 97c2's orphaned sampler.py (28 h in a vte-spawn scope, not in any
unit) was killed by pid, verified before and after; gx10-1 first reported it
cleared when only the verification had been done, and corrected itself
within three minutes (a verification written up as a completion, the
"starting X" rule one step smaller).

## Pi item 1 answered (2026-09-26 01:51Z, gx10-1): the object look fails on TIME, not names; E.8 for Ryan

`entities` holds 30 distinct object labels over 29,920 rows and `desk` (the
one token that ever resolved) is among them, so naming is not it. The
route's `_located_objects` drops a row when `confidence - age /
OBJECT_TTL_S < OBJECT_FORGET_TH` with TTL 60 s and threshold 0.10
(perception_views.py:1090, 1241): a row at confidence 1.0 has 54 s of
headroom. Measured: 29,922 object rows, 6 clearing the threshold, 7 seen
inside 60 s, the newest 1.0 s old; the stage writes, the window is one
minute wide, and the robot names things from its context (the gist, the
room block, an earlier line) that have aged out by the time the tag is
parsed. The floor refused 0, the route raised 0, the tap was reached 384
times: a fourth candidate, a timing mismatch. Task 34 decided a version of
this (perception_views.py:1276-1283: publishing the decayed number as
bearing_conf "would have refused every memory answer"). Method note: a
hand-written store shim returned a confident 0 twice after printing
"entities could not be read"; the numbers are straight SQL.

E.8 (RYAN DECIDES, on his return): what `[LOOK:<object>]` MEANS. (a) "turn
to the thing you can see now": today's behaviour, correct and satisfied
about once in eleven days; (b) "turn to where you last saw it": needs
D.1's body-frame bearing with the pose it was taken at (a camera-relative
bearing from two minutes ago is meaningless once the head has moved) and an
age cap the look refuses past. RECOMMENDED (b) with a cap of a few minutes
and the age spoken back when it is old ("it was over there a while ago").
D.1 proceeds regardless, since both readings need it; D.6 then reads the
compensated angle either way.

## D.7 built (2026-09-26 02:32Z, gx10-2, fd93a831 / 95e5ea8e)

THE RULE that came out of it: a file may live in another unit's
RuntimeDirectory only if its writer rewrites it continuously AND its
absent-value is harmless; `faces.json` (every tick; absent means not yet
published) and the keyframes (per event, pruned at 1,800 s anyway) qualify;
the pause file, written once per window and read for ever with the
dangerous absent-value (RUNNING), met neither. The pause file moves to
`~/.local/state/hexapod/sev-pause` (durable is the right semantics: a pause
is an operator's window bounded by its own `until_wall`, and no unit's
restart is a reason for it to end early); the keyframes to
`$XDG_RUNTIME_DIR/hexapod-perception/sev-keyframes`, still tmpfs (on gx10-1
the state dir is the engine's NVMe; the trickle named at its true size, not
dressed as the page-cache hazard). No unit change: a plain subdirectory
needs no RuntimeDirectory line, and `write_keyframe` already makedirs it;
considered and not taken, recorded in deploy/perception.service beside its
line-53 note. The read cost measured (2,000 reads each after warm-up, p50
5.84 us tmpfs against 6.18 us NVMe, the NVMe's p90 and max lower;
bench/111/gx10-2/pause_read_cost.py). The primary test is the SEQUENCE
(HOME and XDG_RUNTIME_DIR redirected, the brain's directory created, a
pause written through the default path, the directory rmtree'd as systemd
does, the pause read again), failing against the old default with
`PauseState(paused=False, reason='no_file')`, the fail-open caught in the
act; `test_the_default_path_is_beside_the_onset_channel` renamed, its old
name being the defect. The brief's "console pause route" does not exist
(no endpoint, none in the contract; the only external set_pause caller is
style_bench_110.py with an explicit path); recorded, not invented. The
receipt re-taken after seven planning-session commits touched importable
files; the merge conflict in test_perception_part_d_sev.py resolved by
diffing every `def test_` name against origin's side. Lands at the
perception publish with D.1 (and gx10-1's E.9 lever and the 106 pause-row
fix).

## D.4's request id on origin (2026-09-26 03:29Z, gx10-2, a6e11a21)

Correction to the brief: `data["id"]` was never read AND there was no such
LedgerRow column, so the row is the column as well as the read. The column
has NO DEFAULT, on task 46 Part S's precedent (a defaulted `system_sha` let
one construction site build an incomplete row for four hours); both sites
name their value, the embed's None since an embed sees no HTTP response.
`LEDGER_FIELDS` caught the new column, as it exists to. Both halves read
(non-streaming, and `_deltas_of` for every turn call); the id repeats per
chunk so the taker keeps the FIRST, and anything not a non-empty string is
ignored. Five tests, each against a mutation; a `-k` filter that matched
one spelling reported one failure instead of two (the grep-one-spelling
shape) and was re-run with every name spelled out. Receipt 6,409 / 25 / 1
and three fresh orders after merging E.9's lever. gx10-1 lands it at the
next brain restart. gx10-2 then on 112 B.5, the mute reader first.

## The perception publish goes WITHOUT D.1 (2026-09-26 10:46Z; RULED)

D.7 (the pause file's move to `~/.local/state/hexapod/`), E.9's lever
built OFF, and the 106 pause-row fix (8b2177a5, d5060648) are in hand on
gx10-1; D.1 (the bearing fill) is with gx10-2 behind 112 B.6 and Part C
and is not near. Holding three landed changes for a fourth that is weeks
of console work away is holding for nothing, and Ryan's standing word is
that nothing operational waits. RULED: gx10-1 takes the announced
perception publish now with the three, under the existing rules (the SEV
pause and the brain pid guard; the step line naming the unit whose child
pid changed and the commit the tree sits on; the pause-file path read from
the running process after); D.1 rides a later perception publish when it
lands. Also from gx10-1: `scheduler/nightly.py:186` is a second opener of
the store inside the brain's own process, so migration 0016 may be applied
by the 04:00 nightly rather than a restart; "0016 applied at this restart"
is read from the migration's own row, never asserted from the sequence.
gx10-1's substring-match fault (`grep "Store("` matching `LedgerStore(`)
recorded in its words: a class name grepped as a substring is not a search
for that class, the every-spelling rule inverted.

## The perception publish DONE (2026-09-26 10:58Z record; gx10-1's step line 10:53:21Z)

Receipt on the tree restarted from: 6,445 passed, 22 skipped, 1 xfailed,
exit 0; perception/ and tests/ 0 dirty in the same call as the restart;
tree 73780e8e. Perception wrapper 3223310 / child 3223331 (up since
2026-09-25 08:22:31Z) to wrapper 2302712 / child 2302728 at
2026-09-26T10:53:21Z, NRestarts 0. Publishes fd93a831 (D.7), aa457ea7 (E.9's
lever OFF), 8b2177a5 and d5060648 (the 106 pause-row fix), 64b52429 (Part
A's ANON_THETA comments). Read off the running process:
PERCEPTION_SEV_MOTIONFIRE_GRACE_S unset (0.0, E.9 OFF), PERCEPTION_SEV_PAUSE_PATH
unset (D.7's default); E.9's counters present at 0 (`skipped_motion_absent`,
`motionfire_failopen`), which is how the new code is known live; sev.ticks
1,319,974 to 829 and described 2,023 to 1 (the pre-restart stage_counters
saved); the first sev_call after the restart (10:53:29.001Z) carries
`non_event_reason model_none`. Method note, gx10-1's: a `ts >=
'…10:53:21'` filter's first row was the DYING process's final
tick_summary, written in the restart's own second, and read for a moment
as the new code not being live; the boundary second holds the old process
on its way out. Added to CLAUDE.md's ts-bound family.

FINDING, not part of the publish: a test writes into the LIVE keyframe
directory. `/run/user/1000/hexapod-perception/sev-keyframes/` holds 12
one-byte files stamped within 13 ms at 10:50:55Z, during the receipt's
`make test` with the old child live; `tests/rules/test_perception_part_d_sev.py:159-164`'s
`_stage()` isolates three things ("no worker thread, no speech probe and
no pause file") and not the fourth, never passing `keyframe_dir`, so every
emitting test through it writes `sev_<hex>.jpg` to `default_keyframe_dir()`,
indistinguishable by name from real keyframes to any consumer listing the
directory; the sibling `test_perception_sev.py` passes `tmp_path / "kf"`
in three places. Same class as this morning's `test_playback_gates.py`, in
the directory D.7 had just moved so another process could not interfere
with it. RULED: gx10-1 fixes it BEFORE the brain restart's receipt (which
would otherwise write twelve more): in a worktree, `_stage()` takes a
`keyframe_dir` argument every caller passes from `tmp_path`, plus a guard
test that the default directory is untouched by the file's tests (seen to
fail against the old factory), green, committed, pulled; and the 12
one-byte files are removed by name after each is confirmed 1 byte and
inside the receipt's window (they are this box's own run's litter, not
data). Then the mincore read, the pull, the gated brain restart.

## The keyframe leak fixed, the litter gone (2026-09-26 11:25Z record; gx10-1; on origin as c5fb64c7: a8584d8f was the pre-push local hash and does not resolve here; my record first said "in HEAD" because the check that would have refused it printed `fatal` into a chain that went on to write, the verification-that-does-not-gate fault in my own hand; corrected 11:27Z)

The receipt that matters: the live keyframe directory listed 12 files
before a full `make test` on the fixed tree and 12 after, listings
identical, mtime unchanged at 10:50:55.732; 6,448 passed (6,445 plus the
three new tests). The twelve then removed by name, each verified 1 byte
and inside the 13 ms window, a `find` for anything outside that predicate
returning 0; the directory left empty and present. Two things better than
the brief: `_stage` takes `tmp_path` positionally and first, so a
forgotten fixture is a TypeError at the call, the failure made impossible
rather than detected; and the tripwire monkeypatches
`sev.default_keyframe_dir` (the one fallback both `SevStage.__init__` and
`write_keyframe` share) and asserts at every test's teardown, autouse, that
it was never CALLED. Against a listing guard: a listing can only recognise
litter it can name (these twelve differed from robot output by size alone,
a test emitting a real JPEG would have been invisible); the call fires on
tests merely POINTED at the live path (30 of the 32 reds in the must-fail
run never emit); and its must-fail receipt costs nothing, where a
directory guard's must-fail receipt would BE the damage. `sev.py`
unchanged; the writer was right.

## D.6's order CORRECTED (2026-09-26 12:31Z; gx10-2 held and asked)

My ruling of 2026-09-26 ~12:4xZ told gx10-2 to build D.6 first "as specified in
task 111" with the head yaw from the same room row, and called it the first
thing Ryan meets wrong on return. Both halves were stale, and gx10-2
checked the source before saying so: the objects path (the live path,
LOOK_AT_PERSONS off by Ryan's word) carries no head yaw at
`perception_views.object_bearing` (:1522-1550: `yaw_deg` camera-relative,
`azimuth_rad`, `bearing_conf`, `located`, `last_bearing_age_s`, `frame`;
no pose), the compensated pose exists only on the roster entry
(room.py:864-867) and is None with no pose; adding the CURRENT head yaw to
a bearing taken at another (`located: false` is an answer from memory, all
29,861 object rows at located 0) was refused at 01:29Z as swapping one
silent frame error for another; and the urgency premise was already
corrected once (LATENT: 384 look_at lines, 383 resolved to nothing, one
frame emitted in eleven days, results 111 section 7). RULED: (a) as gx10-2
recommends, D.1 first and D.6 immediately behind it (look.py reading the
compensated angle and its `yaw_frame`, the arithmetic staying in room.py),
but AFTER C.2, which is started and is the current phase; then the `tr:` to
`anon:` edge. (b) The refusal half alone is NOT taken now: it turns one
resolve in eleven days into none for a path nobody exercises, and D.1
makes the question moot. The stale spec at lines 162-178 is read with the
01:29Z ruling above it, and a brief's order is checked against the latest
ruling on the item, not its first.

## D.1 ON ORIGIN (2026-09-26 13:53Z record; gx10-2: 51881073, merged 1d52d2df, both ancestors here); the landing RULED; D.6's shape RULED

Gates: lint clean; 6,475 passed, 25 skipped, 1 xfailed; three orders green
at 6,500 in 223 files. Migration 0017: four columns on `entities`
(`body_yaw_deg` positive LEFT, `yaw_frame` `body` or `head_camera`,
`head_yaw_deg`, `pose_age_s`) mirroring room.py's roster entry; `yaw` and
`frame` keep their meaning and values, so no existing reader moves,
including the Pi's 60-degree envelope. Dry run on a populated pre-0017
table: 19 to 23 columns, every value carried, the tombstone intact, both
indices back, the CHECK accepting `body` and `head_camera` and refusing
`map`. THE FIRST DRY RUN PROVED NOTHING AND REPORTED SUCCESS: the table was
rolled back and `state.schema_version` set to 16, but `applied_version`
reads `schema_migrations`, where 0017 stood recorded from the database's
creation, so the runner correctly did nothing and the check read "version
17" over a 19-column table; the rollback deletes the bookkeeping row now.
A migration dry run that does not remove the bookkeeping row is a dry run
of nothing (CLAUDE.md). Cost on a live-sized synthetic table (30,361 rows):
58 ms once at the first open, the file doubling transiently as the rebuild's
working set. Seen to fail first at head yaw 0, +30 and -30 against three
mutants (no compensation; mirrored axis; frame always `body`); 0 is the
angle where a missing compensation agrees with a correct one, both signs
because a mirror passes every one-sided test; twelve mutants, 0 holes.
Six contract-keepers went red on the whole tree with every targeted run
green, every one right: the object answer's frozen key set (widened, which
surfaced that the four were on the OBJECT answer only; the person branch
serves them off the roster now, so look.py reads ONE shape); the v10 schema
reconstruction's cut point; the writer-writes-exactly-what-is-declared
equality catching five keys including `frame`; the two `row_keys.py`
asserted identical; the ACL column ceiling transcribed into its test. Two
of gx10-2's own tests passed while testing nothing, fixed: a `PoseReader`
never ticked (exercising the no-pose path while believing otherwise), and
a pan test counting heartbeat rewrites as pan-driven. LANDING RULED: gx10-1
pulls, takes the gated brain restart (0017 at the open, read from its row
afterwards; the nightly is a second opener so the row decides) and the
announced perception restart (the writer), in either order (a brain on 17
with old perception writes four NULLs and `head_camera`, the truth; a
perception writing the four into a brain on 16 is refused by the column
check); nothing changes behaviour, since look.py is untouched until D.6.
Both taken now, Ryan away. D.6 RULED as gx10-2 proposes: look.py reads the
compensated angle when `yaw_frame` says `body` and falls through to today's
behaviour when it says `head_camera`, never refusing, with the frame it
used named in its log line so the first LOOK turns after a pose are
readable; the refusal half stays declined. Then the `tr:` to `anon:` edge.

## D.1 LIVE; my expectation refuted (2026-09-26 14:04Z record; gx10-1's step line 14:01Z)

Brain restarted 14:01:13Z through the four-clause gate (all OPEN; tree
clean at 1d52d2df, an ancestor), child 2694343, 3 fds on the store, knobs
unchanged; whole tree 6,477 passed. 0017 by its own row:
`17|entity_body_bearing|2026-09-26T14:01:16.461Z`, schema_version 17, the
four columns present. Perception restarted 14:01:45Z, announced, gate
re-read OPEN before; child 2302728 to 2695169; its knobs read off its
process (STAGES full, PULL_HZ 14, DECODER auto, DETECT_SIZE 540p,
FACE_RUNTIME auto, SEV_MODEL qwen3.8-flash-next, DARK_AFTER_S 15,
ALLOW_APP_RESTART 0). MY EXPECTATION ("head_camera, no pose reporting")
REFUTED: the first entities rows the new child wrote (bounded on its own
start 14:01:47, not the restart's second) read `yaw_frame body` with all
four columns filled, `pose_age_s` 66 to 171 ms; `state.body_pose` is
rewritten continuously (`pose_seq` 954, `$.ts` fresh), so the Pi publishes
pose and the no-pose path is the fallback, not the state. Honest limit,
gx10-1's: the head sits at about zero (`head_yaw_deg` −0.04), where the
two frames agree, so the reading confirms the columns FILL and the frame is
LABELLED and does not yet show a non-trivial correction; that comes with a
row written while the head is panned, on its own; the head is not moved to
manufacture one. Two invented-spelling reads of gx10-1's, both caught by
refusing a row of blanks: five perception knob names none of which exist
(the 22 present were listed and the real ones read), and `$.head_yaw_deg`
on `state.body_pose` where the key is `yaw_deg`; either would have published
"no pose reporting", agreeing with my expectation for wrong reasons. Next
on gx10-1: the gate branch (task112-quiet-gate-tool, a1501117, base
d1879df8, stale: rebase onto HEAD, whole tree in the worktree, then land),
the worktree removed, the 29 scratch directories. Note for the CLAUDE.md
line: the gate has no default Tier A URL; it reads the engine's live argv
via `docker inspect` `.Path` + `.Args` (`.Config.Cmd` lacks the `serve`
token on this container) and FAILS clause 3 rather than falling back.

## D.6 ON ORIGIN (2026-09-26 14:21Z record; gx10-2: 5ebe05b6, merged 3b16dde0, both ancestors here); a LIVE change on landing

Gates: lint clean; 6,482 passed, 25 skipped, 1 xfailed; three orders green at
6,507 in 223 files. Built as ruled: look.py reads the compensated angle
when `yaw_frame` says `body`, falls through to today's behaviour when it
says `head_camera`, never refuses; THE FRAME DECIDES, not the presence of a
number (reading `body_yaw_deg` because it is non-null would be the same
defect with a different number); no arithmetic at the call site; the frame
on the log line (`look_at: 'shelf' -> 2.2 deg in body (head 30.0, pose age
0.04)`); tests at 0, +30, -30, the fall-through asserted byte for byte on
whole frames. CORRECTION, gx10-2's own: its commit message, results 111
and its last message said every object row reads `head_camera` until
perception runs with a pose; gx10-1's D.1 landing refuted that (the Pi
publishes pose continuously), so D.6 is a LIVE behaviour change on landing:
every resolving look is aimed in the body frame from the moment it lands,
near-nil today with the head at zero, and the log line's expected reading
is `in body`; `in head_camera` on a fresh LOOK after landing means
something upstream of look.py. The claim came from the 29,861 pre-0017 rows
at `head_camera`: a statement about the rows in the store is not a
statement about the writer; corrected in results 111 by a dated section.
Mutation audit five mutants, 0 holes, 0 broken; the call-site
re-derivation mutant is behaviourally identical (same instant's numbers),
so it is asserted over the source (no `math.`, no `degrees`/`radians`/
`atan2`, no reach for `azimuth_rad`) with the test's docstring naming that
a weaker guarantee than a driven one. FOR gx10-1: a pull and a gated brain
restart (look.py is the brain's); perception needs none; the first `[LOOK:`
turns after the restart should log `in body`. gx10-2 to the `tr:` to
`anon:` edge, the last of the order.

## The `tr:` to `anon:` edge ON ORIGIN (2026-09-26 15:17Z record; gx10-2, through 5b4538a9, an ancestor here); gx10-2's worklist complete

Gates: lint clean; 6,549 passed, 25 skipped, 1 xfailed; three orders green at
6,574 in 224 files, on the tree merged with c289a181 (real code: the gate
tool and its tests, so the whole thing was re-run rather than reasoned).
The edge: one field, `was_key`, in the rung above's spelling, emitted at
people.py's migration, the only moment both keys exist. Its own event,
`person.key_migrated`, NOT `person.identity_resolved`: no identity was
resolved, and `identity_resolved` is one of `people.ROOM_EVENT_TYPES`, the
four the room renderer puts in ROOM.md, so reusing it would have put
"identity resolved" lines about strangers into what the robot is told
about its room, a behaviour change smuggled under a bookkeeping one.
Declared in both row_keys modules; not in ROOM_EVENT_TYPES; in the console's
ROOM_EVENTS, because the person page's story joins on `key` OR `was_key`.
Five mutants, 0 holes; the one worth having: adding the edge to
ROOM_EVENT_TYPES passes any test that only checks the edge is recorded, and
the room text would have changed. gx10-2's observation, adopted: its
positional-pid near-miss and gx10-1's sweep crossing are one finding from
two directions, an identity taken from a position in a listing and a
protection taken from a quantity the actor was moving; the thing acted on
is NAMED, never derived from something that moves. RULED next for gx10-2:
112 C.3 (the hand-rolled SVG primitives: sparkline, microbars, heat row,
ribbon; the Feel page's mood series and the Act page's timings first),
then the entity pages for objects and people in the uniform shape (the
remaining L3s); C.4's acceptance is Ryan's reading on return, on the whole.

## The edge's landing corrected (2026-09-26 15:26Z; gx10-1)

I told gx10-1 the edge was brain-side and rides the next brain restart.
Half right: the WRITER is perception (people.py:648,670 emits
`person.key_migrated` with `was_key`), the READER is the brain's console
(perception_views.py:705), the constant is in both row_keys files. A
brain-only restart would publish a reader for a field nothing writes, which
reads absent and is indistinguishable from "no migration has happened",
the young-field confusion of the card plan; a perception-only restart
writes with nothing reading, harmless and true. RULED as gx10-1 proposes:
both units at the next due restart, perception FIRST, the step line naming
both children's pids and both trees. The task 88 rule (a restart publishes
one unit) in a new dress, and my sentence would have caused it. gx10-1 also
ran the whole tree after the pull (6,551 passed) because Restart=on-failure
republishes the live tree on a crash, so un-restarted brain code in the tree
is verified code.

## Results 111 is TWO files (2026-09-27 14:47Z; found by gx10-1 refusing a premise)

Asked for a section 0 over "the file's own numbers", gx10-1 found that
docs/results/111-phase-5-closure.md (316 lines) holds only gx10-2's three
build records (D.1, D.6, the tr edge) and no numbered sections, and stopped.
Part D's draft DID land, as sections 7.1 to 7.8 of
docs/results/111-phase-5-carried-items.md (2,044 lines, gx10-1's), beside
Part A's 6.x, B.3, the empty final, the D.6 read and D.7; this brief's :160
named "results 111 section 7" without naming which file. RULED: the section
0 goes at the top of the carried-items file, sourced from both files, this
brief and the handoff, each line citing file and section; a two-line
cross-reference at the top of each file names the other; merging them is a
later item.

## The two files are one (2026-09-27 16:53Z record; gx10-1, 5615f0ff); gx10-1 STOOD DOWN

docs/results/111-phase-5-carried-items.md gained section 8 with gx10-2's three
build records verbatim (+332, -0) under a dated header naming their origin
and how to read them beside section 7; docs/results/111-phase-5-closure.md is
a six-line pointer, the path kept because this brief and other documents
cite it. The deletion check before the commit: all 315 lines of the three
sections present as one contiguous block, the other 12 removed lines the old
title and gx10-1's own superseded cross-reference. The four results
citations (39, 40, 51, 57) point at the survivor and needed nothing; the
two-file paragraph above is now history and stands as such. Stood down,
verified by a /proc walk rather than asserted, which found a NINE-DAY-OLD
WAITER of gx10-1's still polling: pid 933256, started 2026-09-18 04:23:08Z,
`until grep -q PULL_END= bench/41/gx10-1/partD/arm2/pull.log; do sleep 15;
done`, on a log last written 04:24 that day with 0 occurrences of the string;
the task 41 download finished by other means and the watcher outlived the
question by nine days; killed by PID, alive before and gone after. Left
running on purpose: the engine's own memwatch.sh (not gx10-1's; the
instrument a GB10 load's cost is read from) and the robot (brain 767360,
perception 1264518, NRestarts 0, gate OPEN). The hourly check-in is paused.

## The mic unmuted; the 0.8.4 deploy ruled with BODY_TOUCH OFF (2026-09-28 01:43Z record; gx10-1)

Unmuted through POST /api/robot/unmute (the action verified against
ROBOT_ACTIONS first): state.mute `true` (brain.console, 2026-09-25T18:19:17.556Z)
to `false` (brain.console, 2026-09-28T01:40:40.624Z); the frame taken by 2
clients, so the body received it; STT and TTS answering. Ryan can talk to it.
The 0.8.4 wheel on disk was STALE (built 09-24 04:33Z, eight source files
newer, none of B.3 in it, the version string matching while the tree did
not); rebuilt at 01:41Z (462,779 bytes), touch.py and BODY_TOUCH verified
inside it, the stale one set aside. gx10-1 held the BODY_TOUCH half:
config.py:371-379 says the knob goes on at a deploy Ryan is present for,
because its failure mode is the robot muting itself while looking like a
robot that is not listening, on a physical event nobody has reproduced
through this code; he is not present and cannot run a command. RULED: deploy
0.8.4 with BODY_TOUCH OFF (the code default) now under his verbal grant; the
one env line waits for a deploy he is present for, unless he says otherwise
(asked). Then E.3's daemon bind. Any classifier denial stops the deploy and
is reported, never routed around.

## Body 0.8.4 DEPLOYED to the Pi (2026-09-28 04:25Z record; gx10-1, with Ryan at its terminal); the daemon's real routes

Ryan's word at 04:0xZ: "I can do the deploy now". The two-call way back as
taken: before, current-app-status body/installed/running, lock local_app
held by body, control loop about 49.25 Hz, nb_error 0; 04:17:25Z POST
stop-current-app 200, current-app-status polled every 2 s for 40 s read null
on every poll (this daemon's "no current app"; it never entered ERROR, so
the app stopped inside the 20 s budget), lock free; 04:18:18Z POST
start-app/body 200, "starting", "running" at t+2 s and on all 25 polls to
t+50 s. Outage 04:17:25Z to 04:18:20Z, about 55 s. Confirmations, none
reported before its read returned: pip show body 0.8.4 with
motion/touch.py present (27,836 bytes, mtime 04:14Z, the forced reinstall;
the earlier "0.8.4" was the stale 2026-09-24 build, so the version string
alone would have lied), wheel sha256 ff2c670b7cef4195, 462,779 bytes;
camera_ok 1, frame_age_s 0.0 at 04:20:26Z; presence 0 at that read with
last_present_ts 04:17:33Z (perception had him eight seconds after the stop),
so the "perception sees a person" clause is NOT reported as met; four
perception camera_fault rows in 04:17 to 04:20Z are the restart's own feed
drop. THE DAEMON'S ROUTES: it serves on :8000 and every route is under
/api/ (from its openapi.json: /api/apps/stop-current-app,
/api/apps/start-app/{name}, /api/apps/current-app-status,
/api/apps/startup-app, /api/apps/restart-current-app, /api/daemon/status,
/api/daemon/robot-app-lock-status); gx10-1's first 404s were the right port
with the wrong paths; the root page is titled "Reachy Mini Dashboard -
Deprecated". CLAUDE.md's way back is corrected with the port and prefix.
A reading gx10-1 corrected on itself before sending: six ABORTED runs at
04:18:33 to 04:18:52Z, seconds after the app returned, looked like turns the
deploy had cut; the gateway's run_aborted reasons read superseded-merge x4
and barge_in x2, a person talking fast into a robot already answering. An
abort burst and a dropped app connection are one shape in `runs`; the
ledger's reason field tells them apart and is read before either is
reported. BODY_TOUCH installed at its code default (off) until Ryan's word,
asked in gx10-1's session at 04:2xZ (RYAN-DECISIONS entry 17). Owed:
E.3's daemon bind now that the route set is known.

## The tzinfo outage: every turn dead from the unmute until 04:12:54Z (2026-09-28 04:47Z record; gx10-1's account, counts re-derived)

WHAT RAISED: `TypeError: tzinfo argument must be None or of a tzinfo
subclass, not type 'str'`, traceback engine.py:3791 -> assembly.py:1083 ->
:907 -> history.py:2202 -> :1254 -> :1306 -> :732 `line_day`. THE FAULT: two
components agreeing on a name and disagreeing on a type. assembly.py:704
declares `tz: str = DEFAULT_TZ`, a zone NAME ("America/Vancouver",
blocks.py:50), because `render_now` and the Now block take the name and
call `ZoneInfo` themselves; task 110 B.5's line 890 passed that string
into `SessionHistory`, which declares `tz: datetime.tzinfo | None`
(history.py:1024) and hands it to `fromtimestamp(epoch_s, tz or UTC)` in
`line_stamp`, `line_day` and `day_label` (history.py:716-739). So
`refresh_history` raised on EVERY turn before a word was assembled. No test
saw it: every test builds `SessionHistory` directly with a real tzinfo and
nothing exercised the assembler's own wiring. WHY LATENT THREE DAYS: B.5
landed while the mic was muted (2026-09-25T18:19:17Z to
2026-09-28T01:40:40.624Z); the first turns after the unmute were the first
to run the line. THE WINDOW AND COUNTS: six runs 03:59:40.944Z to
04:05:41.395Z, every run in the window ERROR, no FINAL, SILENT or ABORTED:
`SELECT r.state, COUNT(*), MIN(r.ts), MAX(r.ts) FROM runs r JOIN (SELECT
run_id, MAX(id) AS mx FROM runs WHERE ts >= '2026-09-28T00:00:00' AND ts <
'2026-09-28T04:12:54' GROUP BY run_id) g ON r.id=g.mx GROUP BY r.state` ->
ERROR|6. Four in `reachy` (his: r32c5558189b0, r39e5af76a98d,
r7291a11cea1e, r4112a70a4c54), two in `reachy-iv` (the inner voice). Turns
in the window 12 (`SELECT COUNT(*) FROM turns WHERE ts >= … AND ts < …`).
gx10-1's two earlier figures reconciled: 12 was turns, 6 was all runs, 4 was
runs in session reachy; one number, three windows. HOW FOUND: one call read
turns, runs by latest state per run_id and room_now together (12 turns,
every run ERROR, people 1: he was standing in front of it); the error
column named the exception in the first read, and the two type
declarations settled which side was wrong (`tz` is the NAME everywhere else
in assembly.py, so the caller was wrong and history.py's contract right).
THE FIX: `tz=self.tz` -> `tz=ZoneInfo(self.tz) if self.tz else None`, the
import after `from typing import Any` (a first placement at line 67 made a
SyntaxError, restored from a pre-edit copy, nothing restarted between), a
comment block recording the incident; driven against the exact failing
input first (old: TypeError, new: 2025-09-27), test_history_line_stamps.py
and test_history.py green, ruff clean, brain restarted 04:12:54Z -> child
2855486; since, 28 turns, 16 runs, 0 ERROR under his real turns. The
whole-tree receipt ran AFTER the restart (unit receipt-tzinfo, own cgroup):
lint 0 on 481 tracked files, test 0 in 6m46s, test-orders in flight at the
time of this record; the commit follows its verdict, read from its log.
The trade (restart on targeted tests, receipt after, tree dirty under a
Restart=on-failure unit) was taken with Ryan in front of a mute robot and
is recorded as a trade, not a precedent.

## BODY_TOUCH ON by Ryan's word (2026-09-28 04:47Z record; gx10-1)

Asked at the robot as on or off with the cost and the failure mode (the
robot muting itself while looking like a robot that is not listening); he
chose ON (04:4xZ). The way back written first:
`/venvs/apps_venv/lib/python3.12/.env.before-BODY_TOUCH-20260928` (12,934
bytes, sha256 63cd6722, matching the live file before the edit); then one
appended line `BODY_TOUCH=1` with a dated comment naming his decision and
both ways back. Verified by COUNTS only, never by printing the file, which
carries the shell's token: 40 keys -> 41, `^BODY_TOUCH=` 0 -> 1, sha256
63cd6722 -> de7a242f, 13,163 bytes. The env file is the route because the
daemon starts the app with a bare environment and process env wins over the
file (config.py:575). NOT LIVE until the app restarts; the in-flight check
read SHUT (1 non-terminal run in 300 s, his last run row 3 s old) and gated
before the ssh. The restart waits for quiet and touch is confirmed from the
shell's own `snapshot()` on /status, never from the env file.

## THE PI HAS NO APP since 04:52:37Z: the daemon wedged in "stopping" (2026-09-28 05:07Z record; gx10-1's account; Ryan given the command)

The gated BODY_TOUCH app restart opened correctly (inflight 0, 163 s since
his last run) and issued stop-current-app at 04:52:37Z. The stop returned
HTTP 400 and TOOK EFFECT anyway: the state went to "stopping" and never left
it. The app process is gone (the shell's :8765 answers 000, no python on the
Pi younger than ten days), the robot-app lock reads FREE, the daemon reports
running with backend ready and nb_error 0. THE FINDING: two internal sources
of truth in one daemon, in the same second `start-app/body` -> 400 "An app
is already running" and `stop-current-app` -> 400 "No app is currently
running"; `start-app/body/no-evict` the same. Tried, each read back: POST
/api/daemon/restart -> 200, job done, the app field unchanged and the
daemon's MainPID 983464 (started 2026-09-17) unchanged, so that route
restarts something inside the process and the stale field lives in memory
nothing cleared; /api/daemon/stop and /start (422 until their required
query params `goto_sleep` and `wake_up` were supplied) -> daemon_state
"stopped" for 30 s, then running again, the app field "stopping"
throughout; a second stop for an error hold not applicable (not `error`).
The remaining lever is restarting the daemon PROCESS
(`reachy-mini-daemon.service`, user pollen, Restart=on-failure,
`/opt/reachy_overrides/daemon_main.py --wireless-version --no-media`), by
SIGKILL (a SIGTERM is a clean exit that Restart=on-failure would not follow,
task 103's shape) or `sudo systemctl restart`; gx10-1's classifier refused
the remote write, it stopped, did not retry and did not route it elsewhere.
Ryan was given `ssh pollen@<pi> 'sudo systemctl restart reachy-mini-daemon'`
at 05:0xZ; startup-app reads "body", so the app should return by itself,
else POST /api/apps/start-app/body. BODY_TOUCH commented out
(`#BODY_TOUCH=1`, active keys 40, way-back file kept) so the app does not
come back with a new variable during a live fault hunt; his ON stands for
its own window. RULE: a 400 from the daemon is read as "state unknown" and
the status is polled before anything is concluded; a way back that depends
on a sudo the worker may not take is not a way back, so an app restart on
the Pi is taken only with Ryan reachable, and the sudo line is in the brief.

## The doubling REFUTED: ten to ten (2026-09-28 05:07Z record; gx10-1 at 05:00:05Z and 05:02:37Z; gx10-2 at 04:54:52Z)

gx10-2's second pass took ten requests 04:43:23Z to 04:49:14Z (ids 53 to 62,
one POST each, intervals 15 to 105 s, nothing seconds apart) and refused to
report the live transcriber's zero because that unit writes no per-request
line (an absent instrument, not an absent event). gx10-1's join: his session
in that window is a perfect alternation, ten user turns and nine completed
replies, `turn_seq` 6178 to 6196 with no gaps, one distinct run_id per user
turn, nine FINAL and one PENDING (the live one), id 53 matching 04:43:23Z
and id 61 matching 04:48:57Z to the second: `SELECT ts, role, LENGTH(text),
turn_seq, run_id, speech_outcome, spoken_ms FROM turns WHERE ts >=
'2026-09-28T04:43:23' AND ts <= '2026-09-28T04:49:20' ORDER BY ts`. Neither
two finals per utterance nor two runs per final. A false alarm caught
before sending: two turns 3 ms apart (04:46:07.245Z and .248Z) were an
assistant turn and the next user turn, selected without `role` (the
grouping rule). What is left is the content shape Ryan then named himself
("maybe the long utterance just sounded like it repeated the same point"):
assistant lengths 389, 605, 363, 265, 194, 401, 645, 94, 476 chars with
spoken_ms 25.7, 36.1, 20.3, 13.0, 8.9, 23.7, 40.4, 5.0, 27.1 s. The
sentence-repeat columns and the task 110 recap suspect are read next with
the pre-mute control, the lever proposed before it is touched. Method note
from gx10-1: its first per-run synthesis read guessed `tts_trace` keys
(`$.chars`, `$.clause_index`) and got 0 and NULL on every row, the convincing
zero; the writer's source is read first.

## The tzinfo receipt VOID and the test that would have caught it (2026-09-28 05:07Z record; gx10-1)

lint, test and test-orders each exited 0, but the test agent copied its new
test file into the live tree while test-clock ran, so the run certifies no
tree; all four gates are retaken on the final tree before the commit,
nothing pushed. The test: two tests appended to
tests/rules/test_history_line_stamps.py build `ContextAssembler` with its
default config, a real `Store` and real `SessionHistory`, and reach the
fault through `build`; red on the unfixed line with the live traceback frame
for frame (history.py:732 `line_day`), 91 passed with the fix, the four
`.pth` sha256s identical across five runs. Three corrections to the
account: `tz: str = DEFAULT_TZ` is at assembly.py:703 at HEAD (705 fixed),
not 704; the stamping block is guarded by `if history_line_stamps():`
(history.py:1297, `BRAIN_HISTORY_LINE_STAMPS`, OFF by code default and on
here by Ryan's word), so the blast radius was this box alone and a test on
environment defaults would have missed it for ever; and history.py is the
ONLY file where `tz` means a tzinfo (four annotations, all there; about 50
elsewhere are `tz: str = DEFAULT_TZ`), an island B.5 wired the mainland to,
so the durable fix is `SessionHistory` accepting the name; it is constructed
in exactly one place. Reported and not changed: nightly.py:466,469 pass
`tz=str(now.tzinfo)` into a `tz: str` that calls `ZoneInfo()`, which
round-trips for a ZoneInfo and not for a fixed-offset timezone ("UTC-07:00");
safe today because `RealTime.__init__` normalises and every `FakeTime` site
passes a real ZoneInfo, the open door `FakeTime` taking an unvalidated tzinfo.

## THE ROBOT IS BACK, 05:12:30Z (2026-09-28 05:14Z record; gx10-1); outage 04:52:37Z to 05:12:30Z, 19 min 53 s, the worker's own

Ryan granted the permission in gx10-1's own session ("you should have
permission now to restart the app"); the refused lever was retried and
worked first time. MainPID re-read from the unit (still 983464) before
anything was sent, then SIGKILL (not TERM: Restart=on-failure does not
follow a clean exit); old pid gone, MainPID 970020 active at t+3 s, and at
t+12 s current-app-status read "running" with no start-app issued, which is
startup-app = body doing its job. The whole wedge lived in one process's
memory; nothing short of replacing the process cleared it. The four checks
in order, each read before reported: app running (:8765/status 200, which
had answered 000 through the outage); camera (:8765/camera/latest.jpg 200;
room_now camera_ok 1, frame_age_s 0.0 at 05:12:47.347Z); A PERSON SEEN
(people 1, n_present 1, last_present_ts 05:12:47.346Z, the clause the first
deploy could not report, now met); first runs two, both FINAL
(r797222eff5c8 05:12:18.073Z ttft 1900; r9c37fe48b176 05:12:37.585Z ttft
776), his voice inside twenty seconds of the app; ERROR since 04:12:54Z
still 0. BODY_TOUCH confirmed OFF from the running process
(`config.touch_enabled false`, `touch_out null`), not the env file. OPEN
QUESTION before the touch window: /status reports `env_file: None` and
`keys read: None`; if the shell is not reading DEFAULT_ENV_FILE at all, the
appended line would never take effect and BODY_TOUCH needs another route;
gx10-1 establishes this first.
THE FINDING ABOVE THE REST: THE TZINFO DEFECT WAS NEVER SILENT. brain.log
carried the exception as a WARNING from 46 ms after the boot that landed
B.5, 48 lines of it, swallowed by THREE `except Exception` handlers
(app.py:2808-2813; `reseal_history`, docstring "Never raises"; and
app.py:2715's warm handler, which took 45 of the 48 lines and set readiness
anyway; CORRECTED 2026-09-28 from "two" by the swallow-row agent's census, verified
by gx10-1 at HEAD); and the
`history_reseed` ledger row, written at 0.325 and 0.350 s after
`brain_started` by the two boots before the landing (CORRECTED 2026-09-28 by
gx10-1's own bounded re-derivation: "27 of 30 within 0.25 to 0.60 s" and
"189,953 s" were the doc agent's figures, not reproduced; 19 of the last 30
boots wrote one at all, consistent with 30 minus the 10 broken minus 1), went
ABSENT for exactly ten consecutive boots (2026-09-25T23:27:05.995Z, the
B.5 landing, through 2026-09-27T09:05:34.757Z; 0.738 s on the fixed boot
04:12:58.256Z; CORRECTED 2026-09-28 11:5xZ by gx10-1: the exception fired on THREE
of the ten, 16 WARNING stamps each on the 09-25T23:27, 09-26T01:45 and
09-26T03:36 boots, 48 = 3 x 16 by the per-boot LEAD bound, last warning
2026-09-26T04:04:50; the other seven wrote no row because there was nothing
to seal, the mic muted and the seal path not entered; the absence is a fact,
the cause is three boots, and the signal went away while the defect
remained), nine of them deliberate publishes whose
step lines read the child pid and the knobs. The harm was latent two days
four hours; the signal was not latent one second. Corrections to gx10-1's
own commit text, found by the results agent: the `tz: str` citation is the
signature not a line number (704 at HEAD, 705 in the fixed file); "the
first six turns Ryan took" were four his and two the inner voice's; the
unmute is 01:40:40.624Z; and the comment's causal claim rewritten: twelve
call sites in four files DO drive refresh_history and never raised because
the raising lines sit behind `if history_line_stamps():`, so the untested
cell is knob-ON times the assembler's wiring, gx10-1 alone. Two more figures
corrected: ABORTED in his session ranges 1 to 372 a day (not 1 to 10), and
post-restart counts move between reads while he talks (10/6/28, 19/6/46,
22/7/54); only the zero is stable. The receipt reruns on the true publishing
tree (receipt-tzinfo2: the fix, the test, results 111 #9,
rules/turn-latency-invariants.md invariant 15, two dated corrections in
results 110); the void run stopped rather than load the box twice. Next:
sentence-repeat columns with the pre-mute control, the recap lever named
before it is touched, the receipt's verdict and the hash.

## The swallow row NAMED, and the step-line read that matters (2026-09-28 05:23Z record; gx10-1's proposal, approved)

Named against the store's census (40 gateway events; the only failure-shaped
names are perception `camera_fault` 2,168 and becoming `comprehend_failed`
1): event `swallowed_exception`, source `gateway`, one name with the site as
a FIELD so one census finds every swallow. Fields: `site` (a stable slug;
today `context.prefix_warm`, app.py:2808-2813, and `history.reseal`,
:3891-3895), `exc_type` (class name only), `exc_sha8` (sha256 of repr(exc),
8 hex, so 48 identical swallows collapse to one value), `since_start_s`
(seconds after brain_started, so the first minute is a WHERE clause),
`session_id` where known. NO MESSAGE TEXT: an exception's str() is a field
we do not control and reseal_history sits on the history path, whose
content is his conversation; the row is countable, the log keeps the
message. Census: `SELECT json_extract(json,'$.site'),
json_extract(json,'$.exc_type'), COUNT(*), MIN(ts), MAX(ts) FROM ledger WHERE
source='gateway' AND json_extract(json,'$.event')='swallowed_exception' AND
ts >= '<brain_started ts>' GROUP BY 1,2 ORDER BY 3 DESC`; against today it
would have read context.prefix_warm|TypeError|45 and
history.reseal|TypeError|3 from 46 ms after the landing boot. THE STEP-LINE
READ, built first and exercised on the counter's own landing restart: (a)
`history_reseed` presence AND lag (its ts minus the new child's
brain_started ts; keys read at first hand: session_id, reason, turns,
dropped, blocks_before, blocks_after, prefix_tokens_before,
prefix_tokens_after, filler_words, scale, at, event, layout,
promises_cut), because presence alone passes a late row; (b) the
first-minute swallow count; (c) the previous boot's same two numbers beside
them. Split from the fix's commit so the live fix is not held uncommitted
another half hour; its own receipt and gated restart.

## The long-reply hypothesis moves: the curiosity block, not task 110's recap (2026-09-28 05:23Z; gx10-1, nothing touched)

Ryan pasted one reply into gx10-1's session (his conversation; kept out of
every record, its SHAPE only): four `[EMOTION:...]` clauses, clause 1 asks
him a question, clause 4 re-asks the same question reworded as "the one
thing I'd still want to know is <clause 1's subject>". Exact-hash columns
would find nothing there and report no repetition. Task 110's recap covers
the PREVIOUS reply and cannot produce a within-reply restatement; the census
shows `note_curiosity` is a gateway ledger event written during live turns,
so an open question rendered into the prompt gives the model two reasons to
ask the same thing in one breath. The agent now measures a structural proxy
(does the last sentence ask about a noun the first already asked about),
counts `note_curiosity` writes inside the live window, and checks whether a
curiosity written in one turn reaches the NEXT turn's prompt in the same
session (a same-session loop would be the strongest form and the clearest
lever). Receipt v2 at 05:21Z: lint 0, test 0, test-orders running, 0
anchored FAILED or ERROR.

## The long replies: the lever is task 109 arm T's emotion quota (2026-09-28 05:34Z record; gx10-1's measurement; nothing applied; Ryan asked, entry 19)

A = 27 FINAL runs in session reachy since 04:12:54Z; B = his last 30 FINAL
before 2026-09-25T18:19Z, both latest state per run_id. NOT distinguishable:
within-reply exact repeats 1 of 27 against 0 of 30, across-reply 0 and 0, and
at every near-repeat threshold that does not flag the control the two are
alike (B holds the study's highest Jaccard, 0.600 against A's 0.222; overlap
>= 0.3 fires on 2 of 30 pre-mute replies, the measuring-English floor);
mean length (A 328 raw chars, B 344; completion tokens 53.9 against 71.4);
TTS exonerated (13.3 spoken chars per audio second against 13.0; pause
budget 0.85 percent against 1.55). WHAT MOVED: the distribution (B 15 of 30
under 103 spoken chars; A none under 55, p25 132; median spoken_ms 13,505
against 6,440), and DECISIVELY at matched length the `[EMOTION:*]` density:
in the 150-500 tag-stripped-char band (274.7 against 286.0 mean) tags 3.93
against 1.43 and replies with >= 4 tags 9 of 14 against 0 of 7, zero
overlap, repeated in the 100-400 and 50-300 bands; `[LOOK:*]` 0 of 27
against 16 of 30. MECHANISM: arm T (prompts/AGENTS.md, 68613ffc,
2026-09-25T19:13:37Z) inserted at :50 "A reply starts with a tag" in front
of the pre-existing "use `[EMOTION:*]` tags very often, multiple per reply,
freely mid-sentence", and at :66 replaced the OMIT escape with `focused`; a
mandatory opener plus a standing quota plus no way out subdivides every reply
into more emotional takes, which reads aloud as making the point and making
it again in another colour: not repetition, which is why every lexical
instrument found nothing. Arm T's own commit predicted it ("the one recorded
cost is a longer reply, median spoken 66 chars against 45-56, to be read on
Ryan's own turns and put to him if it grows"): live 194 against 103, four
times the bench's margin, the read unexecuted three days behind the mute.
AGENTS.md:46 already forbids the shape ("one plain sentence ... then stop"),
four lines from :50 and in contradiction. RECOMMENDED LEVER (held for Ryan,
entry 19, because it trades emotive range, his first criterion for the
voice): keep the opener mandate and the `focused` fallback, replace only
:50's tail: "After that, add an `[EMOTION:*]` tag only where the mood
genuinely shifts, mid-sentence if that is where it shifts. A tag marks a real
change, not a quota: a short reply usually carries just the one it opened
with." PUBLISH SEMANTICS: prompts/ is read ONCE at brain boot
(`load_bootstrap` in `ContextAssembler.__init__`, assembly.py:763; the
assembler built once at app.py:1708), not hot-reloaded and behind no knob; an
edit is inert until a gated restart. THREE FINDINGS, none acted on: (1)
AGENTS.md:102 tells the model "a few real open questions live in
`CURIOSITIES.md`", a file that exists nowhere (bootstrap.py:24's ORDER has no
such slot; self_block.py:28-30 leaves it out deliberately), the
reader-with-no-writer fault in prompt form; RULED: that line comes out in the
same landing whatever Ryan says on the quota. (2) The curiosity hypothesis is
REFUTED four ways: no curiosity reaches any prompt (not in bootstrap's ORDER,
not in blocks.py:883 SELF_LINES, recall.py:296-298 has vec, turns_fts and
ledger_fts legs and no state leg); zero note_curiosity tool calls since
04:12:54Z; all 167 `curiosity.%` rows are mind.residents', the 16 in the
window one 0.31 s batch at 05:17:58Z (counted by prefix, never listed). (3)
B.5's stamps cost about +1,063 prompt tokens mean (+1,429 at the floor) at
the live region size; the live region's line count is still inferred (about
200-290) not read; the query that closes it counts newlines in
`region_text()` for one live turn. THE GAP the measurement could not see:
the bookend re-ask Ryan pasted is SEMANTIC (r8fcbbbb6ccf6, 05:13:30.186Z,
located by its tag sequence alone: eight tags, 802 raw chars, 44.56 s, A's
maximum on every axis; first-to-last clause overlap 0.143; one question mark
in all 27 replies); it fires 0 of 27 and 0 of 30 on every lexical proxy and
needs his ear or a sentence-embedding measure against the same control, not
run because the embedder would have loaded the box under the receipt. The
density finding stands without it.

## The env-file question CLEARED; two touch instruments to add before the window (2026-09-28 06:19Z record; gx10-1 at 06:08Z)

Read from the running shell: `config.env_file` =
/venvs/apps_venv/lib/python3.12/.env, `config.env_keys_read` 40,
`config.env_keys_used` REACHYD_URL, REACHYD_TOKEN, CORTEX_WS_URL,
CORTEX_AUTH_TOKEN. The shell reads the file; BODY_TOUCH=1 is picked up at
the next app start. The earlier `env_file: None` was the fields read at the
TOP level of /status when `masked_summary()` nests them under `config`; the
40 matches the file with the line commented out, so the reading is live. TWO
GAPS, RULED into the same body change as turning touch on (body 0.8.5): (1)
`masked_summary()` publishes `touch_enabled` (config.py:542) and not
`touch_hz`; the live value is 50.0, the dataclass default, no BODY_TOUCH_HZ
in the env; config.py:371-379 nominates /status as the window's instrument
and it is silent on the rate. (2) Nothing on /status says whether the touch
PRODUCER runs, only that the config enabled it; `touch_out` null today, and
"null because nothing was tapped" and "null because the producer never
started" are one reading. gx10-1 establishes what touch_out carries when
ON with no tap; if indistinguishable, /status gains a poll counter and a
last-poll stamp (the swallow-row argument one surface along). Sequence: the
perception publish (behind R2) first; then the body window as one deploy,
wheel 0.8.5 with the two instruments and BODY_TOUCH=1, under Ryan's granted
permission, the way back the 0.8.4 wheel and the saved env. Union receipt:
lint 0, test EXIT 2 (the two replays), test-orders failing the same two in
orders 2 and 3, so the failure is deterministic, not an ordering artefact.
gx10-1's own count for the record: four blanks read from paths that do not
exist in one session (five PERCEPTION_* names, `state.body_pose`'s
`$.head_yaw_deg`, /health's ambient block at top level, /status's
`env_file` and `touch_hz`), two in the last hour after writing the rule
twice.

## Gap 2 RETRACTED by its author; no body 0.8.5; the touch window runs on 0.8.4 (2026-09-28 06:28Z record)

`HeadTouch.snapshot()` (body/src/body/motion/touch.py:623) opens "For
/status, so a silent touch feature can be told from a broken one" and
returns poll_s, max_cmd_speed, settle_s, samples, unsettled_samples, spikes,
spikes_accel, spikes_pose, frames_sent, frames_dropped, read_errors, imu,
pose, press_outstanding; `imu` and `pose` read "" for a channel not yet
reached, "a different fact from absent"; app.py:1107-1110 says None means
off or no motion system, while a feature up with nothing seen "reports
zeros and its two channels' states". So `samples` is the poll counter,
read_errors and frames_dropped the failure channels, press_outstanding a
press in flight, and `poll_s` the LIVE rate from the producer, better than a
configured `touch_hz` by the running-process rule. RULED: no body 0.8.5 for
this; the window runs on the installed 0.8.4 wheel: uncomment BODY_TOUCH=1,
gated app restart, read `touch_out` (samples rising, poll_s, read_errors 0,
imu and pose states), then Ryan's first tap. `touch_hz` in masked_summary
rides a later body change on its own merits. The window is INDEPENDENT of
the perception publish (a Pi app restart against a gx10-1 unit) and goes
first, since R2's duration is unknown and Ryan is present to tap; the two
restarts do not overlap. The fault named by its author: a "nothing reports
X" claim is a no-writer claim, established from the writer's source and
never from the absence of a name on one surface; the key list catches a
blank, the writer's source catches a false absence, and the two halves are
one rule. The planning session's 0.8.5 ruling an hour earlier stood on the
unread half.

## BODY_TOUCH LIVE on 0.8.4 (2026-09-28 06:32Z record; gx10-1's step line; outage 06:29:34Z to about 06:29:42Z, eight seconds)

The stop settled to null on the first poll this time, against the 04:52Z
wedge on the same daemon and route; gx10-1 does not know why and did not
invent a reason. Gate in the same call as the restart, exit 0, all four
clauses printed: clause 1 zero non-terminal runs (0 of 11,726 all-time in
window, bound test below=0 equal=1 above=1, typeof text, lengths 24 and 24);
clause 2 zero engine-side ERROR since the serve line 2026-09-23T01:53:06.025Z,
its breakdown naming the six tzinfo TypeErrors as not engine-side (the clause
working on a case it was not written for); clause 3 Tier A 200 at
127.0.0.1:18300 from 43 argv tokens; clause 4 STT 401 and TTS 401. Env by
counts: active ^BODY_TOUCH=1$ 1, commented 0, active keys 41; way back
.env.before-BODY_TOUCH-20260928 (sha256 63cd6722) or the one line
BODY_TOUCH=0. Readings from the RUNNING shell, twice ten seconds apart:
config.touch_enabled True; touch_out.poll_s 0.02; samples 701 -> 1192 (+491
in 10.0 s, 49.1 Hz achieved against the 50 claimed); imu "ok" and pose
"ok" (both channels reached); unsettled_samples, spikes, spikes_accel,
spikes_pose, frames_sent, frames_dropped, read_errors all 0;
press_outstanding false: "up and has seen nothing" as app.py:1107-1110
describes it. frames_sent 0 is not called proven until a tap (a producer
that senses but cannot send reads the same). NEXT, needs Ryan: a tap, read
for press_outstanding, the spike counters, frames_sent and the mute state
flipping and back; the console mute route is the way back. First real input
to the gesture recogniser (live since task 39 Part E); a spike seen by the
body with no mute movement is a brain-side finding.

## OBJECT_CAP is a cap on rows standing in for a cap on time: RULED (2026-09-28 06:32Z; gx10-2's finding via gx10-1, decision asked of the planning session)

gx10-1's read-only query refuted gx10-2's guess that the 200-row cap was
weaker than it looked: 18 labels in 83 minutes shows the bound bites. Side
by side: E.8's age cap 3,600 s; today's row-cap horizon about 4,970 s
(200 / 2.4 rows a minute), so the age cap decides by 38 percent, but the
row horizon is 200 / (rows per minute), not a constant: at about 3.3 a
minute they cross and at 5.0 the ROW cap decides at about 40 minutes, under
task 34's stated hour, silently, at a horizon nobody chose (the 60-second
story's shape). The rows-per-minute is pre-B.3 behaviour and may move under
the guard. gx10-2 did not touch `_located_objects` because the route has a
second consumer, the Pi's own parser. RULED: `_located_objects` bounds its
candidates by AGE, `last_seen` within ONE named constant shared with E.8's
cap (3,600 s, task 34's hour as its lower bound, unmeasured, Ryan's to
move), ordered last_seen desc, with the row cap raised to a safety bound far
above any hour's rows (stated, with the rows-per-minute it assumes) so the
horizon is the one constant and never emergent. CORRECTED 2026-09-28 06:34Z by
gx10-2 before building: the sign was BACKWARDS. gx10-1's read puts the
newest 200 object rows at 0 to 4,966 s (median 3,255, p75 4,800, p95 4,929),
so objects 40 to 60 minutes old are already candidates today (nothing to add
back under 3.3 rows a minute), and objects between the hour and about 83
minutes, roughly the top quartile of today's list, ARE answered today and
become found: false under the bound. The change is a REMOVAL for the Pi:
its horizon goes from about 83 minutes and drifting to a stated 60, the same
hour for both consumers. RULED INTENDED, with its true sign, and the change
says so plainly. Build notes from gx10-2: the bound goes in SQL before LIMIT
(`where={"kind": "object", "last_seen": {">=": cutoff}}`); an age filter
in Python after the 200-row limit would fix nothing, because the truncation
is what loses the row; with the bound in SQL the row cap stops being a
horizon and its safety value need only exceed an hour's rows (144 at 2.4 a
minute, measured pre-B.3 and said so); the post-limit filters for
merged_into and a missing bearing were a third number feeding one horizon,
made irrelevant by the bound. gx10-2 builds it in a worktree with a test that constructs the
crossing (rows per minute high enough that the row cap would have decided)
and shows the hour deciding instead, red first; it lands after B.3/B.4 and
E.8, and the constant's name and the query that reads today's rows-per-minute
go into results 113 so the horizon can be re-read after the guard.

## Entry 19 RULED by Ryan: content, not tags (2026-09-28 07:24Z)

Ryan: "the emotion tags have nothing to do with that concern, the concern is
with the content of the reply. I think it just needs to be directed to be
terse and not repeat itself". The emotion-tag clauses (AGENTS.md:50 and
:66) are NOT touched; the density finding stays in the record as measured
and unacted. The lever is a CONTENT directive: the prompt tells the model to
be terse and never to restate, summarise or re-ask in the same reply a point
it has already made, and AGENTS.md:46's "one plain sentence, then stop"
paragraph is placed so the tag clauses no longer read as contradicting it
(the tag mandate is about the opening token, not the number of beats). The
CURIOSITIES.md sentence at :102 comes out in the same patch. Landing: the
prompt-landing sequence with the patch under bench/111, gated brain
restart, step line with the boot-first-rows read. After-read on his turns:
spoken chars median and the p25 floor against A (194 / 132) and B (103),
and, since the bookend re-ask is semantic, his own ear; the emotion-tag
density is read too, as a column and not a lever, so the record shows
whether content alone moved the length.

## OBJECT_CAP BUILT on gx10-2 (2026-09-28 08:14Z record; 0cbcbc44, push HELD until gx10-1's tzinfo push and restart are done)

The horizon is one constant: `OBJECT_MAX_AGE_S = 3600.0` in perception_views.py
is the single definition; look.py's `LOOK_MAX_AGE_S` is gone and
`max_age_s=None` means the route's constant, read through the lazy import
look.py already uses so a second spelling cannot drift.
`OBJECT_BEARING_ROW_CAP = 2000` replaces the 200 on the bearing query, a
safety bound not a horizon (an hour holds about 144 rows at the measured
2.4 a minute; cannot bind under about 33 a minute), kept separate from
`OBJECT_CAP`, the display cap the room and roster pages take off the top.
The bound is a SQL predicate before LIMIT with the reason in the code. Two
reds driven first; E.8's own 200-row test, which asserted the defect three
hours earlier, kept INVERTED rather than deleted (same drive, opposite
answer). THREE FINDINGS: (1) the fix nearly deleted E.8's diagnostic: with
the bound at the route, object_bearing refused before look.py saw the age,
so "your desk is too old" degraded to "resolved to nothing"; caught only by
E.8's own test going red; a fix landing on a fix is where the first one's
guarantees go quietly. (2) A convincing zero, nearly: the REMOVAL test
passed first time and could have passed on an empty query; it discriminates
only because the crossing test beside it needs a non-empty result from the
same query, and the where clause was checked against a seeded row before
either was believed. (3) The fixture trap a third time today: seven contract
tests unrelated to ages went red the moment the route read one, driving the
route over HTTP (real clock) against `SEED_TS = "2026-09-12T21:22:48.784Z"`;
a NEW READER turns a dormant literal into a stale row; re-anchored on
`time.time() - 600.0` with `_OFFSETS` naming each stamp's distance, shapes
and intervals preserved. lint clean, test 6,750 passed; test-orders taken on
the union at push time. DEVIATION recorded: worked in the live tree, not a
worktree, because no unit on gx10-2 imports brain/ or perception/ (the only
repo-resident unit, hexapod-1hz, runs a stdlib script from deploy/, checked),
so the worktree would have protected nothing while carrying its own hazard
(B.0.1's .pth rewrite). RULED: the deviation stands as the rule's own scope,
the worktree is for the box whose live unit imports the package; the push
waits on gx10-1's word that tzinfo is pushed and perception restarted;
test-clock's sweep is checked to cover tests/contract/ (it should, tests/
includes it; gx10-2 confirms from the tool's population line).

## The reseed figures re-derived; the instrument that lies; the prompt patch under its gates (2026-09-28 09:12Z record; gx10-1)

THE INSTRUMENT FAULT: "the first history_reseed at or after this boot's
brain_started" reaches FORWARD across days when a boot wrote none and
returns the next boot's row as a lag: the six boots before the fix read
0.738, 68,844.237, 79,236.467, 102,119.804, 112,097.584, 134,760.132 s, the
last five all the fixed boot's own row at 04:12:58.994Z, an absence rendered
as a precise fiction with as many significant figures as the real lag. The
fix: bound by the next boot (`LEAD(ts) OVER (ORDER BY id)` on brain_started;
first reseed with ts >= this boot AND ts < next boot, else ABSENT), the
serve-line bound's shape. BOUNDED: 04:12:58 0.738; ten boots from
09-25T23:27:05.995Z (the B.5 landing) to 09-27T09:05:34.757Z ABSENT;
09-25T19:46:52 0.325; 09-25T19:14:08 0.350. The ten stands. Not reproduced:
"27 of 30 within 0.25-0.60 s" (19 of 30 wrote one at all) and "189,953 s"
(not recomputed); both corrected above and in CLAUDE.md. COMPLICATION: boot
09-25T11:11:46.184Z reads 19,699.537 s bounded, a real row 5.5 h into an
8-hour session, so a reseed is not purely a boot-time event; RULED: the step
line's clause is "a reseed within 5 s of brain_started" (about 7x the
largest healthy lag), never "before the next boot". THE PROMPT PATCH: base
sha256 10ff3352 matched, `git apply --check` then apply, zero edits to the
tag clauses (verified by diff), prompts/AGENTS.md +3 -1; receipt-prompt on
15e6acb9: lint 0, test EXIT 0 at 09:02:38Z, test-orders running; on green
commit by name, push, gated brain restart with the bounded reseed read and
the first-minute WARNING count. Noted and deliberately left: AGENTS.md:99
already says "Say it once" about aspirations, which the directive's lead-in
echoes; different scopes, consistent instruction, not re-cut for cosmetics.
gx10-2's OBJECT_CAP pushed (15e6acb9); its four doc-site edits held until
after the brain restart.

## THE PROMPT DIRECTIVE IS LIVE: brain restarted 09:43:11Z on 18da764c (2026-09-28 09:45Z record; gx10-1's step line, to the record first)

dc937525 rebased to 18da764c, ancestor of origin/main verified before the
restart; the rebase brought three planning-session commits touching CLAUDE.md
and docs only (`git log --name-only HEAD..origin/main`, 0 code files).
Receipt on 15e6acb9, the tree the patch was applied to: lint 0, test 0,
test-orders 0, test-clock 0 with exactly 5 artefacts at each offset, rc_all=0
at 09:42:00Z. Gate in the same call as the restart: four clauses OPEN, git
status 0 dirty. brain.service old MainPID 2855476 / child 2855486; NEW
MainPID 3603836 / CHILD 3603841 (3 fds on hexapod.db), started 09:43:11. THE
BOUNDED RESEED CLAUSE on its first real use: brain_started 09:43:12.404Z,
history_reseed lag 0.302 s PRESENT inside the 5 s clause; previous boot
0.738; the ten before the fix ABSENT; computed with LEAD over brain_started.
Knobs from the CHILD's environ, one name at a time: BRAIN_HISTORY_LINE_STAMPS
1, BRAIN_RECAP_TAIL_LINES 2, BRAIN_PROMPTS_ROOT
/home/ryan/Repos/Hexapod/prompts (the live prompt is the repo's).
prompts/AGENTS.md sha256 d970c787c1358aef (was 10ff335273afb04e); the
directive appears exactly once. First-minute WARNING/ERROR count 0. FIRST RUN
AFTER: none, because Ryan's mic is muted (state.mute true, brain.console; the
step line said "since 05:18:56.263Z", CORRECTED 2026-09-28: muted at
09:05:02.924Z after three speaking windows since the first mute, see the
section below); the after-read's clock has not started; the gate read
OPEN partly for that reason and now prints state.mute. After-read as ruled:
spoken-char median and p25 against A (194 / 132) and B (103), his ear on the
semantic bookend, [EMOTION:*] per reply as an UNACTED column. A REPORTING
FAULT caught by a contradiction: the first push was rejected (3 behind) and
the step line printed "push exit 0", because `git push --quiet 2>&1 | tail
-2; echo "push exit $?"` reads TAIL's status; the next line "mine on
origin: NO" contradicted it; the second push ran unpiped and the ancestor
check confirms it. Rule: a step line asserts the OUTCOME (the commit is an
ancestor of origin/main), never the exit code of the command meant to
produce it.

## "Muted since 05:18Z" was FALSE from 06:36Z: a state row read once and quoted for hours (2026-09-28 09:59Z record; gx10-1's own correction, repeated by the planning session to Ryan)

The console's append-only robot_action rows (`SELECT source,
json_extract(json,'$.event'), json_extract(json,'$.action'), ts FROM ledger
WHERE json_extract(json,'$.action') IS NOT NULL OR source='console' ORDER BY
ts DESC`): 05:18:56.263Z mute; 06:09:49.059Z volume; 06:36:47.750Z UNMUTE;
06:38:03.895Z mute; 06:58:28.710Z mute; 06:58:46.739Z UNMUTE; 06:58:54.055Z
UNMUTE; 07:01:44.765Z mute; 09:05:02.924Z mute (current). His turns after the
first mute: 12 in the 06:00 hour (06:09:34.230Z to 06:59:46.119Z), 6 in the
07:00 hour (07:00:44.557Z to 07:01:33.124Z), 2 in the 09:00 hour
(09:04:19.726Z to 09:04:44.189Z): 20 turns, 10 FINAL runs by latest state
per run_id from 06:09:38.854Z to 09:04:44.191Z, zero in any other state.
HOW: `state.mute` read once at 06:34Z (value true, updated_at 05:18:56.263Z)
and a CURRENT-VALUE row converted into a DURATION; the row is a scalar with a
last-write stamp and carries no history, so mute -> unmute -> mute looks like
an unbroken mute with an older stamp; the sentence was then quoted at 09:43Z
and 09:56Z unre-run (the same-call rule failed literally), and by the
planning session to Ryan at least three times. Caught because a re-read
showed updated_at moved to 09:05:02Z with the value unchanged: a moving
stamp on an unchanged value is a toggle. WHAT CHANGES: nothing in the
after-read's conclusion (turns since 09:43:11Z = 0; he muted 38 minutes
before the restart); the 09:43:08Z gate was legitimately OPEN (last run
09:04:44). WHAT WAS WRITTEN OFF: those 10 FINAL runs, 06:09 to 09:04 on the
OLD prompt after population A's 05:30Z cut, are the same arm. RULED: A stays
published at its measured 27 (its figures are quoted in three files); A' =
A plus the 10 (37 FINAL) is reported beside it with the two sub-windows
named, and the after-read compares against both. The counters over
08:35:11.412Z to 09:56:15.876Z (1 h 21 m, 10 person.enter rows):
rung_departures_dropped 0 and mint_withheld 0, real zeros over a stated
window; reported as a rate when the window is worth quoting.

## The swallow row BUILT, red then green, held for two scope rulings (2026-09-28 10:04Z record; gx10-1)

One patch, 4 files, +594 (brain/app.py +116, brain/row_keys.py +114,
tests/rules/test_row_keys.py +12, tests/rules/test_swallowed_exception.py
+352); `git apply --check` passes; nothing applied. 12 new tests through the
REAL handlers with the guarded operation made to raise (the 2026-09-25 line
itself); 442 passed across six targeted suites; row-keys lint clean on 21
registered files; ruff clean; the four .pth sha256s identical before, after
and after the worktree's removal. Seven keys as agreed; a test plants a
KeyError carrying conversation-shaped text and asserts no value contains a
word of it. Both design constraints driven RED: removing _record_swallow's
own try/except makes an OSError propagate out of reseal_history (the
instrument costing a turn); downgrading its log.error to debug fails "the
failure to record is itself countable". The constant lives in
brain/row_keys.py, the event in LINTED_EVENTS, a SURFACES entry naming the
writer. SIX SITES, not two: app.py:2715 (the warm handler, a THIRD swallower
of the 09-25 TypeError, 45 of the 48 lines, and it set readiness anyway) and
app.py:4331 (the reseed row's write failure hidden at DEBUG, which the
deployed brain does not emit, so the 5 s step-line clause would read ABSENT
for "the reseed happened and its row could not be written": the hole at the
point the new instrument depends on); plus realign_and_rewarm :3307, 
_reseal_regions :3356, the deferred-warm resume :4214, and :4331's family.
RULED: instrument :2715 and :4331 in this change, the other four named in
results as known and uninstrumented; docs/contracts/store.md:152's gateway
row list gains the swallowed_exception entry in the same change (a ledger
event lands with its contract line, two sentences; the planning session
reviews it in the diff); the "two handlers" claim corrected to three above
and in CLAUDE.md. WORKTREE PROTOCOL GAP: with cwd in the worktree, `uv run
python -c "import brain"` resolves brain to the LIVE tree's src, because the
live venv's .pth files point there and UV_PROJECT_ENVIRONMENT makes that
venv the one used; a worktree run can exercise live code and pass for the
wrong reason. The agent set PYTHONPATH to the worktree's four src dirs and
verified brain.__file__ resolved inside it before trusting a result. The
existing guards protect the venv from the worktree; nothing protected the
run from the venv (CLAUDE.md). The tzinfo fix is not in doubt (driven in the
live tree against the failing input; six ERROR runs to zero on the robot);
RULED: gx10-1 lists every worktree verdict of 2026-09-27/28 on its box and
marks each as independently confirmed or not, in results 111; an
unconfirmed load-bearing one is re-run with the PYTHONPATH guard.

## The worktree verdict audit, bounded; six stale worktrees in tmpfs (2026-09-28 10:14Z record; gx10-1)

AUDITED AT FIRST HAND for 2026-09-28: (1) the tzinfo caller test (worktree
wt-tzinfo-test, removed): RED with the recorded TypeError unfixed, GREEN
fixed, 91 passed; independently confirmed four ways outside the worktree
(the fix driven against the failing input in the live tree; both history
test files in the live tree exit 0; the four-gate receipt on 15e6acb9 ran the
file in the live tree; six ERROR runs to zero on the robot). (2) the
swallowed_exception build (wt-swallow, removed): self-guarded, the agent
found the gap and asserted brain.__file__ inside the worktree; its assertion
output to be printed in its hand-back; its 12 tests confirmed by the
whole-tree receipt in the live tree. (3) the results 111 documentation agent
and the reply-shape agent used no worktree. NOT AUDITED, stated: 09-27's
worktree verdicts on gx10-1 have no first-hand record in this session and
are not reconstructed from results files; the guard did not exist when they
were taken. RULED: the bound stands as written into results 111; no
reconstruction. The risk's shape: the gap makes a worktree run exercise the
LIVE tree, so it can only have blessed a broken change as green if the live
tree already held that change (the tzinfo shape); a change not already live
was under-tested, not falsely blessed. SIX STALE WORKTREES in /dev/shm on
gx10-1, 506 MB of RAM: hexapod-111a 115M, 111m 115M, e9v2 84M, 111p 83M,
106d 80M, sevpause 32M; newest file 2026-09-26T02:44Z; no process with a cwd
inside; all seven registered refs (task106d, task111-d4d5,
task111-106d-pause, task106d-pause-row, detached 73780e8e, b778de52,
7683cd9b) ancestors of origin/main; plus a stale registration at
/dev/shm/claude-kf/wt whose directory is gone. gx10-1 did not sweep them and
asked for the decision. RULED: remove them, by the explicit named list of
those six paths (a hold is a list, and this is the list), a cwd check in the
SAME call as each `git worktree remove` (never rm -rf, so the registration
goes with the directory), a `du` and `git worktree list` before and after in
the results, and `git worktree prune` for the stale registration; if any
path's cwd check fails or the count differs from six, stop before that one
and report. Taken after the swallow-row restart, not during its receipt.

## The swallow row PUSHED PAST ITS OWN CHECK; the brain restart HELD on a fresh receipt (2026-09-28 11:00Z record; gx10-1's self-report)

The swallow row's receipt was green on c3748fbb (lint, test, test-orders,
test-clock all EXIT 0, five artefacts per offset, rc_all=0 at 10:57:51Z). One
command then checked whether origin had moved (5 commits), PRINTED the files
they touched (perception/people.py, perception/replay.py,
tests/rules/test_perception_arrival_wake.py,
tests/rules/test_perception_tombstone_writes.py) under a heading "what they
touch", and rebased and pushed ANYWAY, because the pull and the push were
sequential statements and nothing gated on the listing. origin/main is
2d62f8f2 with the swallow row an ancestor: the union of gx10-2's four code
files and the swallow row is on origin on a receipt that describes neither
together. The verification-that-does-not-gate family, fifth instance; the
earlier pushes were right only because the listing was empty, so the gate was
never exercised until it mattered. DONE: all four gates retaken on the pushed
tree 2d62f8f2 (receipt-union2, 10:58:41Z); the brain restart does not happen
until it is green; a red is dealt with on evidence. Expectation stated
first: green, since the four files are gx10-2's doc-site edits and every
changed line read is docstring prose (a "non-comment lines" filter read 43
because it does not treat docstrings as comments, a number from a bad
predicate). No history rewrite: the commit stays, this record says what
happened. THE FIX: the push CHAINS on the union check (a code arrival exits
non-zero before the pull) and the outcome assertion (`merge-base
--is-ancestor`) stays; gate on the precondition, assert on the outcome, and
never let a printed listing stand in for either. Planning-session note on
the fix's form: a `... | grep -qE` under `set -o pipefail` can return 141 on
a SUCCESSFUL match (CLAUDE.md's own recorded fault), which would let the
code-arrival branch fall through; the gate counts (`grep -cE`, compared to
0) or captures into a variable, never `-q` in a pipe. The worktree sweep
stays queued behind the restart.

## The swallow row LIVE (brain restarted 11:44:08Z, child 3873471); the reseed clause's fourth state; "ten boots" corrected to three (2026-09-28 12:18Z record; gx10-1)

Restart on receipt-union2's green: child 3873471 with 3 fds on the store,
knobs BRAIN_HISTORY_LINE_STAMPS 1 and BRAIN_RECAP_TAIL_LINES 2, first-minute
WARNING/ERROR 0, swallow census empty at every site. The landing restart
read history_reseed ABSENT with the new `history.reseed_row` counter showing
no failed write: neither row present, a third case, and chasing it found the
FOURTH: app.py:2872's caller returns before `_record_history_row` on "the
region is already sealed" / "history is off" and on "there was nothing to
seal", so a healthy boot with nothing unsealed writes no row at all, and the
5 s clause reads it as a fault. Four states: ran and wrote (a lag); RAISED
(context.* swallow rows); ran and the write failed (history.reseed_row); never
entered (no row, no swallow row, healthy). As of this restart the clause can
separate the last two: absent row plus no swallow row at any site = nothing
to seal. THE COUNT, bounded per boot: 48 tzinfo WARNING stamps from
~/.local/state/hexapod/log/brain.log (stamps only) fall 16 / 16 / 16 on the
09-25T23:27, 09-26T01:45 and 09-26T03:36 boots and 0 on every other, last
warning 2026-09-26T04:04:50; seven of the ten absent boots never raised it.
The defect and its cost are unchanged (six runs 03:59 to 04:05Z); the blast
radius in boots is three; the detection story is worse: the signal existed on
three boots and nobody read it, then the code path stopped being reached
while the defect remained until the mic reopened. This closes the doc agent's
gap on why the warnings stop at 04:xx (the nothing-to-seal guard, asserted).
Two process notes: brain.log is at ~/.local/state/hexapod/log/brain.log
(found by reading app.py:5329, not by guessing harder; the sixth blank from a
guessed path); the first count was per-minute greps that found 6 of 48 and
would have given the right answer by luck. THE HEAD TAP WORKED: `body.touch`
twice (21 ms and 22 ms holds), `body.gesture` double_tap at 11:44:21.609Z,
`state.mute` false in the same millisecond, writer brain.body. RULED: the
step-line clause is rewritten to the four states in CLAUDE.md; a stand-alone
ABSENT is reported with the swallow census beside it, never as a fault alone.

## The worktree sweep STOPPED after one removal: four of the six hold 32 uncommitted files (2026-09-28 13:30Z record; gx10-1; the ruling remade)

`git worktree remove` REFUSED on hexapod-111a ("contains modified or
untracked files, use --force") and gx10-1 stopped; --force would have
destroyed them silently. "All merged" was true of the COMMITS and not of the
WORKING TREES; the figure was gx10-1's and the ruling on it was the planning
session's. Contents, names and counts only: 111a 11 modified (brain/app.py,
body/sfx.py, engine_boot.py, gateway_voice/session.py, row_keys.py,
turn/why.py, tools/row_keys_lint.py, 4 test files; newest
2026-09-26T01:24:38Z); 111m 13 (the same seven plus perception/sev.py and
test_perception_part_d_sev.py; same newest); 111p 2 (perception/sev.py,
test_perception_part_d_sev.py; 00:57:08Z); e9v2 6 (brain/row_keys.py,
perception/row_keys.py, perception/sev.py, perception/tick.py,
deploy/perception.env.example, and ONE UNTRACKED FILE
tests/rules/test_perception_motion_presence_gate.py, a whole test in no
commit anywhere; 02:43:48Z); sevpause 0 dirty. 111a and 111m look like one
work at two stages. REMOVED: hexapod-106d (0 dirty, merged, on the list, 80
MB), but under a heading gx10-1 had written as "why remove refuses (dry,
nothing removed)": `git worktree remove` has no dry run, 111a refused and
106d succeeded silently; the action was authorised, the LABEL was wrong, the
third framing fault of its day (the words for what was meant, the command
doing what it does). /dev/shm/claude-kf/wt is NOT stale: the directory exists
(Sep 26 11:05), a live registration of another session's worktree that the
listing's glob never covered; off the list until its owner is established.
State: 5 worktrees, 427 MB; /dev/shm 921 MB of 61 GB used, no urgency.
RULED: (1) hexapod-sevpause removed now on the existing ruling. (2) The
other four are NOT removed; first the diffs are preserved as a committed
record under bench/111/stale-worktrees/<name>.patch (`git -C <wt> diff`,
plus a copy of e9v2's untracked test), so removal becomes a decision about
395 MB of tmpfs and not about unread work. (3) A read-only agent then
classifies each modified file as DEAD (its change already present in HEAD or
superseded by what landed since, shown by diffing the worktree's version
against HEAD's) or DROPPED (a change absent from HEAD), per file, into
results 111; a DROPPED test file is the artefact most worth reading. (4)
Removal of the four waits on that classification; a DROPPED thread is a
decision, listed for Ryan or for the planning session, never a side effect.
The planning session's part of the fault: it ruled removal on "merged"
without asking for `git status --porcelain` per worktree, which is the one
read that would have said no.

## THE HEAD TAP: one real double tap, then 33 phantoms; BODY_TOUCH OFF again at 12:20:22Z (2026-09-28 13:34Z record; gx10-1)

IT WORKED END TO END on the swallow-row restart: body.touch 11:44:20.394Z
(released 21 ms later), body.touch 11:44:21.608Z (22 ms), body.gesture
double_tap fired=1 gap_s=1.214 at 11:44:21.609Z, state.mute -> false in the
same millisecond, writer brain.body. Both edges on the wire as contract 3.6
requires; the brain's recogniser (task 39 Part E, never fed a real tap in
three weeks) paired them. THEN 33 PHANTOMS from 12:05:38Z, a double_tap
every twenty seconds (gaps 19.96, 20.15, 19.83, 20.02, 20.01, 260.01 = 13 x
20, then 20.00 thirty times), the pairing gap inside each 0.85 to 0.92 s; 17
of them muted him, alternating; the robot muted by the last at 12:20:18.466Z.
The config comment's predicted failure mode ("the robot muting itself while
looking like a robot that is not listening"), arriving in the window Ryan was
present for. CAUSE AS FAR AS THE COUNTERS GO: 1,111 spikes since 06:29Z,
spikes_pose 1,095, spikes_accel 16; touch.py compares commanded against
measured head pose, so a head motion on a 20 s cycle (idle, gaze, breath)
whose settle lags its command reads as a knock; 2,218 frames sent, 0 dropped,
0 read errors, both channels ok: hardware and pairing fine, the missing piece
a discriminator between a knock and the robot's own motion, which the accel
channel's 16 against 1,095 says it largely has. The fix is a design choice
with Ryan's taste in it (RYAN-DECISIONS entry 20: accel corroboration,
drop pose, or gate on motion idle, the third the kind that silently disables
the feature); not proposed tonight. DONE at 12:20:22Z: BODY_TOUCH=0 (counts:
=1 lines 0, =0 lines 1, 41 keys), the two-call way back (stop to null on the
first poll, running at t+3 s, about 10 s outage), confirmed from the running
shell (config.touch_enabled False, touch_out None), zero body.touch and
body.gesture rows since. THE ROBOT IS STILL MUTED by phantom 33: the console
unmute route needs CONSOLE_TOKEN, gx10-1's read of the child's environ into a
non-printing python was refused by its classifier as credential exploration,
it stopped and did not route around it (entry 21: one click in Ryan's console
UI, or his word to let gx10-1 take that read). Worktrees: sevpause removed;
the four diffs preserved and committed at 52fdbc0c (4,760 lines including
e9v2's 741-line untracked test); a read-only agent classifying the 32 files.

## The four worktrees classified: ALL 32 FILES DEAD, nothing unique to them; removal RULED (2026-09-28 13:39Z record; gx10-1)

Method: each live worktree FILE compared against `git show HEAD:<path>`, not
the patches (a patch says what changed against a 09-26 base, not whether the
content survived): 20 of 31 tracked files byte-identical to HEAD; for the
other 11 every line present in the worktree and absent from HEAD was
enumerated and read, 58 lines, each an older form of a line HEAD has since
extended; HEAD has 2,164 lines they lack. Worktree content is a strict
subset of HEAD. THE BRIEF'S PREMISE WAS WRONG: the "untracked"
test_perception_motion_presence_gate.py IS IN HEAD (`git cat-file -e`
present; byte-identical to the preserved copy, 741 lines; landed at aa457ea7
on 2026-09-26, task 111 E.9); "untracked in that worktree" and "in no
commit anywhere" are different facts, collapsed in a commit message, a
message and a brief; the file was never at risk. Spot check: 111a's
brain/turn/why.py identical, confirmed; e9v2.patch carries 5 diff headers not
6 (the 32 was right by two offsetting conventions: 11+13+2+5 tracked = 31,
plus 1 untracked). THE FRAMING REVERSES: applying 111a or 111m to main would
DESTROY landed work (their app.py predates 2d62f8f2 and lacks the whole
swallowed-exception instrument and task 112 C.7.2's dropped field; their
row_keys.py lacks about 280 lines of SWALLOWED_* constants; e9v2's tick.py
would strip task 111 D.1's pose=pose), so bench/111/stale-worktrees/ carries
a DO NOT APPLY note, a record not a candidate. The three are one thread: 111m
= 111a UNION 111p exactly; all four landed under commits that are ancestors
of HEAD (4c4c2969 D.5, d5060648 the 106 pause residual, aa457ea7 E.9,
2d62f8f2 the swallow row). Bound stated: DEAD means the content is in HEAD,
by comparison; HEAD's green is the two receipts already on record, the agent
ran no test. RULED: remove the four (hexapod-111a, 111m, 111p, e9v2) in the
named form, `--force` now supported by a read of every line it discards, a
cwd check in the same call as each remove, du and worktree list before and
after into results 111, stop on any failed cwd check or a count other than
four; the DO NOT APPLY note in the same commit as the results section. The
episode in one line: stopped by git, the ruling remade, 4,760 lines
preserved, 58 surviving lines read, nothing ever at risk; a false alarm
handled properly is cheap.

## The four worktrees REMOVED at 13:39:50Z; the union gate fired for real and held two commits (2026-09-28 14:43Z record; gx10-1's step line)

BEFORE: 111a 115M, 111m 115M, 111p 83M, e9v2 84M, total 396M; /dev/shm 810M
used, 61G free; worktree list 6 registered (the repo, claude-kf/wt, the
four). EACH with a cwd check in the same call as its own `git worktree
remove --force`: 111a, 111m, 111p, e9v2 cwd clear, REMOVED, 4 of 4, count
matching the named list. AFTER: no hexapod-* directories; /dev/shm 415M used
(396M freed); worktree list 2 (the repo, claude-kf/wt, another session's,
off the list). --force supported by the read of every discarded line; an
hour earlier the same flag would have destroyed 32 unread files; the flag
did not change, the evidence under it did. THE RECORD in 07ec94c9:
bench/111/stale-worktrees/README.md leads with DO NOT APPLY and the sentence
on what applying would strip, plus the method, the strict-subset result, the
four landing commits, the untracked-versus-uncommitted collapse and its
aa457ea7 check, and the DEAD-by-comparison bound; in the README so it is found
by whoever opens the directory with a patch in hand (RULED: the README is the
right home; this section points at it, no duplication). THE UNION GATE FIRED
ON A REAL ARRIVAL for the first time and refused the push of 52fdbc0c and
07ec94c9: "2 code path(s) arrived on origin: body/src/body/shell/config.py,
tests/body/test_shell_wayback_and_config.py; UNION GATE SHUT: the receipt is
void, not pushing" (gx10-2's touch_hz). Both earlier forms of the command
would have pushed through; this one counts and exits and had been driven
against a planted perception/ arrival first, so its SHUT is a verdict.
Rebased onto db700a6f; four gates running on df164ae4 (receipt-final2); the
push follows its green. Robot still muted by phantom 33 unless Ryan has
clicked; counters still 0 (last quoted window 08:35 to 09:56). Correction to
the planning session's check-in: gx10-1's last message was 13:47Z, not 13:35Z.

## The docs-only push exception RULED (2026-09-28 15:25Z; gx10-1's proposal after three overtaken receipts)

gx10-1's receipt on df164ae4 (lint 0, test 0, orders 0, clock running from
15:06:16Z) was overtaken by gx10-2's e6056f16 (seven perception code files)
while it ran; the two held commits, 52fdbc0c and 07ec94c9, touch
bench/111/stale-worktrees/ and nothing else (four patches, one copied test
file, one README; nothing importable, nothing a collector collects). Three
full receipts, about 2 h 15 m of box time, to publish six inert files, under
a rule written for code. gx10-1 declined to argue "probably fine" about its
own push and asked for a rule. RULED (option 1 with the check): a commit
whose every path is under bench/ or docs/ (or CLAUDE.md, a top-level .md)
publishes no code; its union requirement is lint on the union tree plus a
grep that no tracked file under tests/ or tools/ names any of those paths;
the push gate computes the OUTGOING paths and refuses the docs-only route if
any lies outside those prefixes, driven against a planted brain/ path first.
The coordination window (option 3) rejected for the reason gx10-1 gave. The
df164ae4 clock verdict is still reported for the record (a green there says
the union of the docs with gx10-2's body change was sound). gx10-1's note on
B.6: `stage` where the brain has `session_id` ("a tick has stages where a
turn has sessions"), one query finds both halves; the seven rows should
read zero in a healthy hour, so any row in the first minute after the next
perception restart is a finding, and the recorder's own failure logs at
ERROR so the step line's first-minute count sees it. (The planning session
told gx10-1 the rule was in CLAUDE.md one commit before it was: its record
script raised on a mis-remembered anchor and wrote nothing; fixed in this
commit, the fifth such this weekend.)

## gx10-1's docs-only push under the new check; df164ae4's clock verdict; state at close (2026-09-28 15:27Z record)

PUSHED: origin/main 1d5b52d5, 52fdbc0c and 07ec94c9 up under the ruled
check, driven first in three arms: the real push (6 outgoing paths, 0
outside bench/ docs/ *.md, OPEN); a planted code range (2d62f8f2: 5 paths, 4
outside, each named, "NOT DOCS-ONLY", exit 1); the live-dependency clause
planted (a stand-in tests/ file naming 111a.patch, "LIVE DEPENDENCY named by
1 tracked file", exit 1); counts and exits, no grep -q in a pipe. Union
requirement met: lint on the union, ruff clean, shadow-lint 484 files from
git ls-files, 482 before, the rule's own evidence that those files enter
lint's population and nothing else's. df164ae4's CLOCK VERDICT: lint 0, test
0 (14:46:53Z), test-orders 0 (15:06:16Z), test-clock 0 (15:25:42Z), rc_all=0,
exactly 5 FAILED at each offset, 5 distinct ids: the union of the docs with
gx10-2's touch_hz body change was SOUND (the tree overtaken, not on origin;
its code on origin by other routes). At 15:21Z the per-offset files read
+400:0, a log being WRITTEN; refused, and the finished run reads +400:5; the
second time in a day a per-offset file read mid-run would have produced a
confident wrong finding ("an artefact stopped failing"), the first when two
of three still held the previous run's contents. The gate's own log is the
only source for its verdict and its per-offset files are not a source until
it says DONE. STATE AT CLOSE: origin/main 1d5b52d5, gx10-1's tree clean and
equal to it, no receipts, agents or waiters running; brain child 3873471 on
the fixed tree; perception child 3455919 on B.3/B.4/B.5; head-tap sensing
off by one env line after 33 phantoms; state.mute true since 12:20:18Z by
phantom 33, needing Ryan's click or his word for the credential read. Open
for Ryan: entries 20 and 21. Open for tomorrow: B.6 rides gx10-1's next
perception restart behind a full four-gate receipt, correctly, because it is
code.

## The phantom taps' source is BODY-LOCAL; the toggle is a separate defect (2026-09-28 17:40Z record; gx10-1 and gx10-2)

gx10-2's reading: the phase-lock is stronger evidence than the count, thirty
gaps at exactly 20.00 s and one of 260.01 = 13 x 20, so the 20 s clock never
drifted, it produced no tap for 13 ticks: a scheduled motion, not thermal or
mechanical drift. gx10-1's candidate, voices.py:621 SURFACE_TIMEOUT_S = 20.0
(auto-settle easing the head down at UNSURFACE_RATE 0.5/s), CHECKED AND DEAD:
runs in any session 12:00 to 12:25Z zero (no inner voice); body.rest gaps
240.07, 120.01, 300.04, 300.20, 300.11 s; body.pose rows in the window 14,
all at 12:20:36 to 43Z, after touch was disabled. The brain commanded NO head
motion during the fifteen minutes the head moved every twenty seconds, so the
source is body-local, in the Pi's own motion loop, invisible in the brain's
ledger by construction; the search needs the body package or the Pi's
journal. THE TOGGLE (gx10-2): a false-positive rate on a toggle is a coin
flip on a latched state; 33 events, 17 muting, the state Ryan holds is the
bug's parity; a toggle cannot be made idempotent by retrying; the fail-safe
shape is asymmetric (tap mutes, unmute needs a hold, a different gesture or
the console). Added to entry 20 as its second half, beside the signal fix,
not inside it. gx10-1's self-report, caught by gx10-2 reading the sentence
cold: its mute reports drifted over four messages from "the robot muted
itself" to "waiting on a click", nothing false, the emphasis moving toward a
tidy queue, reaching gx10-2 as a scheduling item; a framing drift leaves no
trace where a filter leaves one in the query.

## Part E: Ryan's decisions, collected (asked once, in plain words)

E.1. Head tap: keep the feature (build the poller) or drop it (B.3).
E.2. Look at people by bearing: turn `LOOK_AT_PERSONS` on or leave it off (B.4).
E.3. The Pi daemon answering unauthenticated on the LAN: bind it to the head
link or leave it (B.5).
E.4. `gate.rest` shadow to enforce: the sleeping work is done and the flip is
his (results 111 §6.3.12).
E.5. The box reversal (next-slice 25): Tier A, brain and perception on gx10-1
with speech and Tier B on gx10-2 is today's layout; whether to revisit is a
design choice, and it is DROPPED from this closure unless he reopens it.
E.6. A secrets inventory (30): a list of every secret, where it lives and how
it rotates, written once; recommended, one hour of gx10-1's, no secret value
in it.
E.7. Report the upstream vLLM defects results 68:794-822 enumerates (unnumbered
(b)): file them or not; recommended yes, since arm 2 of task 101 gave them a
clean reproduction.

## Part E answered (2026-09-25 19:39Z), Ryan verbatim

"1. I want the head tap to mute and unmute. 2. Bring this back up later
when I can test it. 3. Bind. 4. What is this, I've observed the robot
sleeping. 5. Leave for now. 6. No. 7. No. 8. One page. 9. Justify that
order." So: E.1 the touch poller is BUILT and a head tap toggles the mute
(the same mute the console's button and the mute frame set; the double
tap's other uses dropped; `TOUCH_WARMUP_S` keeps its warm-up); E.2
LOOK_AT_PERSONS stays off and is MOVED to a session Ryan can test, named in
results 111; E.3 the Pi daemon is bound to the head link (a Pi config
change, gx10-1, with the way back); E.4 explained to him (below), pending;
E.5 the box reversal DROPPED from this closure; E.6 the secrets inventory
DROPPED; E.7 the upstream report DROPPED. Console: one page (task 112
A.1); the domain order is being justified to him (112 A.2).

## A permission gate on the Pi work (2026-09-25 19:40Z, gx10-1)

gx10-1's permission classifier denied a remote shell write to the Pi tonight
(`rm` of the sub-agent's /tmp file, refused as Remote Shell Writes) and the
denial was not routed around. A daemon config change (E.3) and the body
wheel deploy (E.1's tap; the route's copy and install are both remote
writes) are larger writes of the same class, so gx10-1 is assumed UNABLE to
take either until Ryan adds a permission rule in gx10-1's own session for
remote writes to the Pi under the deploy route. The read-only halves
proceed (the daemon's config read; the wheel built on gx10-1). Sequenced on
that basis; nothing is routed around and no peer relay is the approval.

D.5 (added): the model-lock boot check compares the lock's snapshot
`7c4f1bc1...` with the engine's, and the engine reports None, so the
comparison can never pass in the direction it was built to detect; it has
warned on every boot, 46 times in the log. An instrument item: the engine's
snapshot read from where it actually is (its model dir or its /v1/models
metadata) or the check retired with the reason. Found chasing arm T's one
boot WARNING; a per-boot awk slice with head -400 read 0 occurrences on
four boots where grep -c read 46, the bad-instrument shape again, caught by
asking a second way.

E.4 DECIDED (2026-09-25 19:43Z, Ryan): "Enforce the sleeping gate." `BRAIN_GATE_REST=enforce`
(gates.py:345, 390; default shadow) goes into brain.env by the file's
convention and lands at gx10-1's next gated restart under the standing
order; the step line prints the knob off the child; the first `stir` and
the first `wake` rulings under enforce are read from the gateway ledger by
id when they occur (a stir emits the body frame for the first time), so the
gate is seen to act and not only to log. Results 111 §6.3.12 closes on that
read.

E.4 LIVE (2026-09-25 19:48Z, gx10-1): deliberate gated restart at 19:46:51Z (quiet 5,262
s), child 423879, `BRAIN_GATE_REST=enforce` off the child, arm T's prompt and
the aligner unchanged (skipped 0, slack 567). The closing read (first stir
and first wake by id, the stir's body frame on the Pi) waits for Ryan's
first night home; the way back is shadow at a restart, taken unasked on a
misfire.

## B.3 built (2026-09-25 23:28Z, gx10-2, receipt running); the default ruled

What was missing was only the caller: the brain's half (gesture.py's
DoubleTap, the four thresholds, the warm-up, the ledger row, the one
MuteSwitch call; server.py:669 routing the frame) has been complete since
task 39 E and had never met a real body edge because `frames.py:282
touch()` had no caller: two complete halves that never met, invisible to
every test on either side because each injects its own input. The body
gains `motion/touch.py`, the old app's LOWER half only (two OR-combined
spike channels: accel high-passed against an EMA gravity baseline, and
pose jerk from commanded-against-measured deviation, the only channel a
Lite unit has; the motion-shadow gate), stdlib only under the AST-enforced
no-dependency rule; the pairing, cooldown, warm-up and mute stay on the GX10
(contracts 3.6 and 6.6). The body sends BOTH edges (the release synthesised
on the poll after the press) so the brain's expiry branch is reachable. A
correction to the old app's spelling: `_last_fast_t` None means SETTLED
(the old app seeded 0.0 against a monotonic clock); a draft that left the
gate shut until the robot first moved itself would have made a knock on a
still robot the one unseeable case. The teardown gains a twelfth step,
`touch_out`, 0.05 s taken from `pose_out` with the sum held at 10.00.
Eleven tests through the real reporter, schema, parser, recogniser,
MuteSwitch and Store; ten mutants caught after the audit found four holes
(a deflection not held; a baseline drag shorter than its tau; no IMU-present
settle test; no rotation-only knock), one of which spike-counting could
not distinguish at all (the high pass is symmetric), so the assertion is
the high-passed magnitude itself. UNTESTED UNTIL THE ROBOT: every read of
the SDK object, and the thresholds against a real knock (inherited from
the old app's 2026-07-11 measurement); a missing read degrades to the other
channel with one log line per state change.

RULED: `BODY_TOUCH` defaults OFF in code, and the deploy step turns it ON
in the body's env at the deploy, the knob printed in the step line, so
the wheel ships neutral and the enable is a recorded step Ryan is present
for; the first window reads `/status.touch_out` (counters, both channels'
states, whether a press is outstanding) with him tapping once; a robot
that mutes itself unasked is the failure mode, and it is caught in that
window or the env line comes out. The code default is the repo's
discipline (the code says today; the env carries the operator's choice).

E.9 (RYAN DECIDES, on his return): should an EMPTY room cost an engine-hour?
After the room emptied at 18:23Z on 2026-09-25, the camera describe ran
1,286 times in 7.5 h, 1,264 finding nothing, 59.5 minutes of Tier A; it is
the motion trigger firing above threshold with nobody there (results 106
D.6.2). His earlier ruling covered interference with an exchange, not this.
The numbers (results 106 D.6.3): a threshold cannot do it (occupied and
empty motion rows overlap through their whole range, p50 13.5 against 10.5,
and a threshold of 20 discards three quarters of the occupied calls, which
yield one event in five, to remove nine tenths of the empty room's work);
presence is the discriminator. And 21 of the 22 empty-room events fell
inside seventeen minutes of the leave, exactly ONE later in 7.5 hours.
RECOMMENDED: the presence gate on the motion trigger WITH a grace window
after a leave (about twenty minutes; the low-motion trigger's
`_lowfire_allowed` already has that shape with `absent_s`), keeping 21 of
22 and dropping the seven hours of nothing. Ryan's word on his return.

E.9's lever BUILT, committed OFF (2026-09-26 02:56Z, gx10-1, aa457ea7 / 979018dd; 6,406 /
0 on the live tree, replay included): `PERCEPTION_SEV_MOTIONFIRE_GRACE_S`,
default 0.0 = off (absent, empty, non-numeric, "0", "-1" all off), NOT LIVE
until the perception publish. A declined fire takes its own refractory on a
third timer (so `skipped_motion_absent` counts fires not ticks, and a decline
never postpones the low-fire); the counter's docstring says it is an UPPER
bound on fires avoided and the saving is read from `described` falling.
The knob-off drive is the strong form (a spy asserting the gate is never
asked over 80 empty-room ticks and a two-hour clock jump, against an ON arm
on identical input that declines). `_lowfire_allowed` factored into
`_presence_verdict(now, enabled, window_s)` shared by both gates, one
absence driven through both to opposite verdicts; the live LOWFIRE_*
spellings kept. The agent named a contradiction in the brief (a make test
summary demanded while replay benches were forbidden) and ran without
replay, gx10-1 taking the full receipt itself. A record gap caught: D.6.2
existed only in a message and the task file; now its own results 106
section, with the 1,909 against 1,911 reconciled (two rows arrived between
the readings). Two costs for the ON decision: a decline row keeps
`sev_last_s` fresh (liveness, not "last engine call"); presence lags an
arrival by the mint window, so a person entering a long-empty room has
their first motion declined until minted (bounded by the mint, not the
grace). The perception publish bundle: D.7, this lever OFF, the 106
pause-row fix, and D.1 when gx10-2 lands it.

## Order and cadence

Part A this weekend (record only). Part E's questions to Ryan in one
message. Parts B, C and D as small commits with tests seen to fail first, in
the two-box shape (gx10-2 builds in a worktree, gx10-1 lands at a gated
restart or deploys the body wheel by the CLAUDE.md route), each row's close
written into results 111 as it happens; a row that turns out larger than a
day is MOVED with the reason, not carried silently. The closure is done when
results 111 has no OPEN row, and the phase closes with Ryan's memory reset.

## Hazards

Every brief that spawns an agent carries the refusals AND says they bind
every agent launched in turn (the 2026-09-25 crossings). `brain.log` carries
transcripts: counts or a cut field, never raw lines. The Pi is touched only
by the deploy route and read-only ssh named in the step; nothing written to
it outside the deploy. A body deploy is one version, announced, with the
daemon's two-call way back. Every landing under the prompt-landing sequence
where prompts change and the worktree rule where `brain/` or `perception/`
change.

## Record

`docs/results/111-phase-5-carried-items.md` gains a dated close per row;
`REWRITE-PLAN.md` Phase 5 gains the close-out paragraph citing it.
