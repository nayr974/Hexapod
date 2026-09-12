# Task 34: the reverse channel, the Pi switch, one row per person, and the speaker tag (Phase 4, slice 4)

For `gx10-1`, with one read on `gx10-2` (the STT service's
diarization) and one delegated change on the Pi. Ryan's word on
2026-09-12: "beside re-measurement, let's continue with the phase", and
at 22:10Z "You can make the Pi change at your discretion, I'm not
needed." Task 33 enabled perception under systemd and deferred the Pi's
switch to the brain's faces feed because the switch would silence two
things the Pi derives from the same URL (results 33 Part B). This slice
builds those two, makes the switch, merges the person rows that
migration 0011 left in two, and gives voice turns a speaker so the
binder from task 32 can bind.

## Part A: the reverse channel from perception's room model

Rules 12: the Pi pulls `GET /attention/object_bearing?ref=<label|id>`
for `[LOOK:<object>]` and `GET /attention/refresh_target?long=<0|1>` for
idle glances, from the same host as `faces.json`, with a yaw envelope
of 60° and explore buckets of ±120° in twelve steps (rules 12 and the
debug server at `debug_http.py:447-480`). Serve both from the console
API, bearer gated like `faces.json`, with the old service's exact
field shapes (read them from RRRobot's `debug_http.py` over the same
path task 31 B.5 used, not from the rules file's transcription):
`object_bearing` from `entities` of kind object by label or id, with
the bearing in the identity TF and the age of the sighting;
`refresh_target` from the room model's people and admitted objects,
preferring an attentive person, then the freshest object, then an
explore bucket not recently visited, with the envelope applied.
Contract additions with the OpenAPI test (task 23's precedent). Tests:
each route on an empty store and on task 31's object fixture; the Pi's
own parser run against the served documents over ssh, as B.5 did.

## Part B: the Pi on the brain's feed

1. By the seven-step procedure in results 33 Part B, announced, the
   way back recorded first (the live `.env`'s sha256 already matches
   both repo copies), the token on stdin, the app restarted through the
   daemon's own route, and the old URL kept in the results. Then the
   three pulls verified from the Pi's side: `faces.json` parsed,
   `object_bearing` answering a known label, `refresh_target`
   answering; the Pi's journal read-only before and after.
2. Task 33 B.2's gate as it can be measured: the feed's freshness at
   the Pi's poll from gx10-1's side; the Pi's own telemetry for the
   hint where it logs any (results 33 found none per poll; say what
   exists); and a recorded sequence of the head following Ryan with the
   feed on against the Pi alone, judged by him. The plan's fallback
   stands: if the Pi alone tracks better, switch back by the way-back
   step and the feed remains for the binders.

## Part C: one row per person

Migration 0011 rekeys and does not delete: `anon:450ed9` carries the
label "Ryan" and the 19 prototypes, `id:Ryan` carries neither (results
33). One entity per person: on a confirmed enrolment the bank and the
label move to (or become) the named row and the anonymous row is
retired with a pointer, so the render, the person page, the gallery and
the wakes all read one row; a migration or a one-time repair for the
existing pair, recorded; tests on the fixture. `arrival:Ryan` then
fires for the named row after the linger, and the greeting by name
(task 32 D.2's last step) is checked live when Ryan next returns after
ten minutes away, recorded from the rows.

## Part D: the speaker tag

Results 33 Part D: no voice turn in the store's life has a speaker;
the STT service can diarize and is never asked; a tag on the `final`
frame would reach `turns.speaker` with no Pi change; a second stop
writes NULL on every drive=1 socket.

1. gx10-2, read-only: how the STT service exposes diarization on the
   realtime path (the request field, the response field, its cost in
   first-token time on its own box), with the lines.
   Read (results 34, 3ae1c62): `speaker_diarization: true` in
   `session.update`, which is rejected once audio has started, so it
   is set at session open and at every rotation; `word_timestamps:
   true` is also required or the tags have nowhere to go; the id is
   `words[i].speaker` on the completed transcription event, with no
   transcript-level speaker, no epoch and no change signal (the engine
   renumbers from zero on reconnect and says nothing, so
   `speaker_epoch` stays the gateway's own mint, rules 216); no
   diarizer was loaded on the service. Authorised 2026-09-12 22:25Z
   under Ryan's standing word: gx10-2 pulls
   `diar_streaming_sortformer_4spk-v2`, adds `--diar-model` to the STT
   unit with the way back recorded, proves the preconditions, restarts
   the unit once announced (readiness by a real transcription), and
   measures the STT's own first-token time with and without, three
   runs on one clip, with the service's GPU memory before and after.
2. gx10-1: the gateway asks for it at every session open and
   rotation, reduces the per-word tags to one turn speaker (majority by
   word count; a turn whose words split across speakers is recorded as
   split and bound to nobody), carries the speaker id and the
   gateway's epoch on the `final` frame, writes `turns.speaker` and
   `speaker_epoch`, and the drive=1 stop is fixed; the speaker binder (task 32 Part C) then
   binds the speaking voice to the one face in frame and
   `speaker_bindings` gains its first row; the enrolment extraction
   uses the binding when present. Measured: STT first-token time with
   diarization on against off (task 04's instrument), and the binder's
   first live binding from the rows.

3. Added 2026-09-12 22:40Z from the STT restarts: the gateway records
   per session whether diarization was asked and accepted, asked and
   refused, or never asked, with the session id and reason, as a
   ledger row, because every rotation and every reconnect is a new
   session that must send `session.update` before its first frame and
   a lost field looks exactly like the last six days. And the
   reconnect storm: during the 27.7 s of STT restarts the Pi reopened
   its socket about every 64 ms (47 reconnects in two bursts, 486 log
   lines) and nothing rate-limited the gateway's STT attempts; the
   gateway keeps accepting the Pi's reopen but holds its own STT
   attempts on an exponential backoff (250 ms doubling to 5 s, reset on
   success), tested with 47 reopens in two seconds producing a bounded
   number of attempts; the Pi's own backoff is the Pi-side list's. The
   brain logs to `~/.local/state/hexapod/log/brain.log`, not the
   journal; say so in the results.

## Part E: the name filter (added 2026-09-12 22:55Z)

Results 33 E.1: `enrol_face({"name":"anon"})` is refused by nothing;
the only thing that stopped a permanent label "anon" at 20:23:52Z was
the confirm step's same-run rule, and `arrival:anon` would pass the
wake's name pattern, so the robot would greet a person by the name of
not knowing them. In the tool's own filter (the model's calls never
pass route 2's `clean_name`): a name is refused when, case-insensitive
after stripping punctuation, it is in the placeholder set {anon,
anonymous, unknown, stranger, person, someone, somebody, nobody, user,
guest, human, visitor, friend}, or starts with "anon", or is one of
the robot's names and known mishearings {Reachy, Richie, Reggie, Vg,
Vee gee, Rich}, or is a single letter; the refusal returns a reason the
model can speak and writes a ledger row; the sets live in one module
with a reason beside each entry, the planning session's to extend. The
two sets differ (added 22:58Z, since Rich and Reggie are real given
names): placeholders are refused always; the robot's names and
mishearings are refused on the first statement with a spoken reason
specific enough to argue with, and a person who restates the same name
in the session after that refusal is enrolled provisionally and
confirmed as usual, the ledger row saying "accepted on insistence", so
a real Rich is registered on his second sentence and a misheard Reggie
is not. A test replays the 20:23:52Z call and asserts no row is
touched; a second test insists on "Rich" and asserts the provisional.
Lands with D.2's restart.

## Out of scope

The pushed gaze frame and the head hold (Phase 5), two-person binding
by direction of arrival (needs the Pi), the gallery and manual
enrolment views (Phase 7), behaviour rules (deferred by Ryan).

## Rules

Everything in CLAUDE.md and tasks 31 to 33's rules. The Pi's change is
announced with the way back written first and is reversed by that step
if Part B.2's judgement goes against it; the brain restarted by its
unit only, announced, once per landing; every number with its window
stated; results `docs/results/34-reverse-channel-and-the-speaker.md`,
raw under `bench/34/`.
