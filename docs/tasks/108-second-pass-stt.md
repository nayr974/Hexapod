# Task 108: a second transcription pass behind a flag (gx10-2 builds, gx10-1 lands and reads)

Written 2026-09-25 by the planning session from results 103 (a892da88).
Ryan's words: "I'm not entirely happy with the STT"; two Part A samples,
a proper-name substitution and a name split across an utterance boundary.

## Why

Results 103 stage 1: a second pass by Parakeet TDT 0.6b v3, already on
gx10-2, costs ~1.1 GiB resident beside a serving Tier B and 17 / 37 / 97
/ 116 ms warm at Ryan's p50 / p95 / p99 / max utterance lengths (180 ms
cold); on a constructed cut name it returns the whole name where the
streaming final lost it. It is the one lever with evidence. The honest
limit: neither of Ryan's real errors reproduces on clean audio, so
whether the pass fixes HIS errors is unknown until it runs on his turns.

## Part A: the service (gx10-2)

A.1. Parakeet served as its own `--user` unit on gx10-2 in the shape task
107 left the speech units (Restart=always / 5 s; a bounded readiness poll
on the bound p2p address; the key handling of the STT unit; never
0.0.0.0, never loopback), under the 1 Hz record; its memory and GPU share
read from the record over an hour beside TTS syntheses before the brain
is pointed at it. One request shape: committed PCM in, text out, a
deadline in the request. The model and revision in `deploy/models.lock`
and `models.md`.

## Part B: the gateway change (gx10-2 builds in the repo; tests seen to fail first)

B.1. Behind `BRAIN_VOICE_SECOND_PASS` (default OFF): on the endpointer's
commit, the committed utterance's audio is sent to the second pass with a
deadline of 250 ms (above the measured p99 warm of 97 and the cold 180,
stated); the reply the brain acts on is the second pass's text if it
arrives inside the deadline, else the streaming final, and the choice is
a field on the turn's marks row (`stt_source` in {streaming, second_pass,
second_pass_timeout, second_pass_error}) with the second pass's latency
and BOTH texts' char counts and a flag for whether they differ, never the
text. Fail-open on every error. The partials path untouched (the
streaming partials still drive onset, barge and the first clause).

B.2. Tests on the sequence: a second pass that returns inside the
deadline (its text used); one that returns after it (streaming used, the
late reply discarded, not applied to the NEXT turn); one that errors;
the flag off (no request made, asserted by the no-outbound-sockets
fixture). Each seen to fail first.

## Part C: the live read (gx10-1)

C.1. Landed at a gated brain restart with the flag OFF; then ON at the
next, with the step line naming both. Over the following day, on Ryan's
turns (session reachy, bench excluded): `stt_source` distribution, the
second pass's latency percentiles, how often the two texts differ, and
the eos-to-first-heard leg (task 95's instrument, by anchor) against the
day before, so the pass's cost on the one number he feels is stated.
C.2. Ryan's ear: whether the robot mishears him less, in his words, and
any new Part A samples with their turn ids read for which source served
them. A difference that the second pass gets wrong is the finding that
turns the flag back off.

## Ryan's word (2026-09-25 06:49Z), verbatim: "Let's build and enable the second-pass transcriber. Keep the silence threshold as a future option."

So task 108 is APPROVED to build and to ENABLE: gx10-2 starts Part A now
(ahead of 95 B.5, which follows), then Part B; gx10-1 lands at a gated
restart with the flag OFF for one restart's sanity (the unit answering,
the marks row shape, zero requests with the flag off), then ON at the
next gated restart, both step lines named; Part C's day read follows
with the flag ON. The flag stays the way back. The min-silence change
(0.5 to 0.7 s, results 103's trade) is recorded as a future option in
task 103 Part C, not taken.

## Part A's service up (2026-09-25 07:04Z, gx10-2, ebb15141); rulings

Unit installed and enabled: Restart=always / 5 s, TimeoutStartSec 300,
ExecStartPost polling /health on `${HEXAPOD_BIND_ADDR}:18804` for 120 s,
two ExecStartPre checks (the key file; the model at its pinned revision)
so a bad start fails at start; the key from the same mode-600 YAML by the
same parser as the streaming unit, on no argv; listening on
192.168.200.2:18804 only (/health 200, /v1/models 401, loopback 000 as the
binding working). No Requires= and no barrier on the voice path,
deliberately: an optional improvement behind a flag defaulting off must
neither tear anything down nor be torn down. First start under the
watchdog (guard up first, MainPID resolved after 12.1 s, floor 16 GiB /
pressure 20 with the dwell), no announced outage, with the reasoning:
stage 1 and the record put the model at ~1.1 GiB against 56 GiB free, and
the unit came up in 1 s. Restart policy DRIVEN before anything depended
on it: SIGTERM by MainPID, down 06:59:59.658Z, serving 07:00:05.794Z, 6.6
s, NRestarts 1. models.lock: the parakeet row moved from `opt`
(`stt-tdt-rescore`) to `req` (`stt-second-pass`) after the sha256 and
size were verified against the file on disk; models.md row 4c updated.
The hour of record runs 07:01:30Z to 08:01:30Z with one short live TTS
synthesis every two minutes as ordinary use; read positionally against
the sampler's 12 names (its file carries a 13-name header over 12-field
rows). 95 B.5 landed before this (6580ebde).

FOUND, pre-existing: `check-models.sh` fails 93/94 on
`deploy/tts-qwen3-vc/run_server.py` (expected 9,171 B, found 17,763 B)
since task 72's c07bbb19 grew the file and the lock was never
regenerated, so the tool has printed "Do not start them" for every unit
since. RULED: gx10-2 regenerates that one lock row in its own commit,
asserting that the tracked file is the one the TTS unit runs (the
running process's file against the tree, by sha), and the commit message
names task 72 as the change that stranded it; a stale check is worse than
none. RULED: Part B starts now in parallel with the hour (repo-only);
the hour's read is sent at 08:01:30Z regardless.

## Part B built (2026-09-25 07:36Z, gx10-2, 7f34d9dd; 6,187 / 0); the landing ruled

`BRAIN_VOICE_SECOND_PASS` default off: nothing buffered, no socket, the
row's six fields present and None (the conditional version failed the
row-shape contract test, rightly: `stt_source is None` is flag off,
`second_pass_timeout` is flag on and the pass declined, and a reader
using `.get()` would have merged them). The gateway held no audio before
this; Part B adds a bounded UtteranceBuffer (60 s / 1.92 MB, oldest
dropped, truncation reported since a pass that saw less audio is not
evidence). Every branch fails open; a late reply is discarded and never
carried to the next turn (asserted); partials untouched. Thirteen tests
(the four sequences; empty transcript; no audio; texts agreeing under
normalisation; the buffer's bound, eviction and take() reset; declared
row keys), failing before on ImportError, said so. check-models 94/94 for
the first time since task 72 (ce84a908, asserted about the RUNNING file:
bind-mounted tree file, same inode, container started 45 h after its
mtime, tree clean). The sampler needs no fix: only 2026-09-24.tsv carries
the 13-name header; the caveat names that one file.

LANDING (gx10-1), RULED: pull 7f34d9dd, whole tree green in the worktree,
then the gated brain restart with the flag OFF and the step line naming
it; sanity on that process: the six fields present and None on the first
marks row, no connection from the brain to :18804 (the unit's access log
or `ss` from gx10-2's side, asked), the first-sound leg unchanged. Then,
once gx10-2's hour has been read and Ryan's next few turns have written
rows, the second gated restart with the flag ON, the unit's env carrying
`BRAIN_VOICE_SECOND_PASS=1` and `BRAIN_VOICE_SECOND_PASS_URL` on the p2p
address, the step line naming both and the deadline; Part C's day read
from there.

## OFF landing taken (2026-09-25 07:50Z, gx10-1): restart 07:48:59Z, child 3111332; the ON restart ruled

HEAD 0f31d9cf (7f34d9dd an ancestor), tree clean, four clauses open, 7,221
s since his last turn; 6,190 green. The flag is off by the code's own
default: none of `BRAIN_VOICE_SECOND_PASS`, `_URL` (default
http://192.168.200.2:18804/v1/audio/transcriptions), `_DEADLINE_MS` (250)
or `_KEY` is set on the live child (environ read one prefix at a time,
secret-named values masked; names from config.py:141,217 and
second_pass.py:46). Sanity: no connection to :18804 (`ss -tnp`); the code
present and inert (session.py:86, :602, :1416); the aligner unchanged,
skipped 0, the reseal at slack 58 for the third consecutive restart. The
marks-row check waits on his next turn (no turn since 05:48:35Z, none
driven). 106 D backed out of the live perception tree (Restart=on-failure
would publish it on a crash) onto its branch until green.

RULED: the ON restart goes after gx10-2's hour read, NOT after his turns.
He said build and enable; it is 01:00 his time and his next turn may be
hours away, and the None-when-off shape is asserted by the suite and by
the absence of any connection, which is the sanity the OFF landing was
for. His first turn after the ON restart reads the ON path directly:
`stt_source`, the pass's latency, the differ flag, the first-sound leg by
anchor, and item 4's two fields, all on that one turn, named by id. The
ON restart's unit env carries `BRAIN_VOICE_SECOND_PASS=1` and the key
knob's value placed by the parser route from the same file the STT key
lives in (never on an argv, never echoed); the URL and deadline stay at
their defaults unless the step line says why not.

## The key question, answered (2026-09-25 08:00Z, gx10-2, 2253c33d)

gx10-1 held the ON restart on a question the brief had left implicit:
the brain had no second-pass key configured, and a wrong key rejected
inside the 250 ms deadline could have looked like a slow service. From
the box, names and status codes only: both units pass the same --config
path, that file holds one api-key line, and the same secret returns 200
on :18801 and :18804; config.py falls back to `BRAIN_VOICE_STT_KEY` when
`BRAIN_VOICE_SECOND_PASS_KEY` is empty, so nothing is set and no value
crosses a message. A 401 always classified as `second_pass_error`
(HTTPError is a URLError); what was missing was the STATUS, now
`second_pass_status` on the row (401 on a 401; None on transport failure
or timeout; three tests, the first assertion passing before the change
as the evidence the classification was already right). The unit has
carried `--access-log` (method, path, status, remote; no body) since
0f31d9cf; the brain is 192.168.200.1 and the local probe 192.168.200.2, so
the first real request is readable without parsing. The ON restart: pull
2253c33d, green, one authenticated probe after the hour read, then the
gated restart with only `BRAIN_VOICE_SECOND_PASS=1` added.

## The hour of record (2026-09-25 08:02Z, gx10-2): the second pass costs the voice nothing measurable

07:01:30 to 08:00:14Z, n 3,524 at 1 Hz: MemAvailable 54.22 / 54.91 / 55.10
GiB (min/p50/max), GPU memory flat at 51,646 MiB all processes, GPU util
0 / 6 / 96 percent (the 96 is Tier B serving; the second pass received 0
requests all hour, 0 rows from 192.168.200.1), pressure 0.00 on every
sample; the second pass 911 MiB of GPU constant across two pids (the unit
was restarted at 07:37:21Z to add --access-log, so the constant is the
model's footprint, an accident of the restart and not design) and ~1.2
GiB of host against the 56.1 GiB baseline. TTS beside it: 30 syntheses,
0 failures, mean 1,580 ms, median 1,552, stdev 158, range 1,375 to 2,302;
first half 1,548 against last half 1,613 (+65 ms, within a pooled stdev of
158; the last half's stdev 217 against 24 is one or two slow syntheses,
not a drift); 30 samples with one outlier cannot resolve 65 ms either
way, so the hour supports "nothing degraded visibly and nothing failed",
not "no cost". gx10-1 cleared for the ON restart.

## TWO CROSSINGS at the ON restart (2026-09-25 08:12Z)

(1) gx10-1 restarted the brain at 08:07:31Z through a gate that had
printed GATE SHUT three seconds earlier: the restart was chained on `git
status | wc -l` succeeding, not on the gate's verdict; the verdict was
printed and not enforced. The brain stopped cleanly and sat in
`activating (start-pre)` under `wait-engine.sh tts` (600 tries;
TimeoutStartSec 1260 s; Restart=on-failure retries after), to start the
moment TTS answers, with `BRAIN_VOICE_SECOND_PASS=1` live. gx10-1 did not
force it up. Its fix: a restart command exits non-zero on SHUT before
systemctl is reached. (2) The gate was shut because gx10-2's task 101 arm
1 outage had ALREADY STARTED (TTS 000, Tier B 000 at 08:10:08Z; STT
healthy), before gx10-1's ON restart, and with TTS down, which the arm
was not to do: the planning session gave gx10-2 "after results 108 Part A
closes" and gave gx10-1 "after the hour read" without ordering the two
boxes against each other, and told only gx10-1 that the arm would follow
its restart. The sequencing fault is the planning session's; the TTS
outage inside the arm is gx10-2's to explain (the TTS unit's Requires=
on the Tier B unit pulls TTS down when Tier B stops, task 102 A.4). What
held: the env edit sound (backup at brain.env.bak-20260925T080707Z, 47
BRAIN_ lines), the tree green at 6,193, the probe before it (no key 401,
the STT key 400 on an empty body: accepted, and the two statuses differ),
the key knob unset and falling back at config.py:224-225, the status
writer at session.py:3175 by constant (a grep for the literal missed it,
which is why the row-keys lint insists on constants). 2253c33d is
docs-only; the status change arrived in another commit of the merge.
Ryan at 2 h 20 m of silence, 01:10 his time; a wake or a morning turn
while TTS is down is a mute robot, so the arm's bound is the number.

## ON and LIVE (2026-09-25 08:21Z, gx10-1, 6e666bcb): the brain up 08:18:11Z with the second pass on

The barrier held until TTS answered and the brain started itself; no
override. Wrapper 3216375 / child 3216378, 3 fds on the store. Knobs as
the child resolves them: `BRAIN_VOICE_SECOND_PASS=1`; URL, deadline and
key unset, falling to the code defaults (:18804/v1/audio/transcriptions,
250 ms, `BRAIN_VOICE_STT_KEY`). `BRAIN_THINKING=0`, the six `BRAIN_TURN_*`
knobs unset (re-read on this child because task 109 B's arm A must be
the live body). Aligner unchanged, skipped 0, the reseal at slack 58 for
the fourth restart. gx10-2's stack healthy from the brain's side (TTS
200, STT 404, Tier B 401). OWED on Ryan's first turn, one turn by id:
`stt_source`, `second_pass_status`, the pass's latency, the differ flag,
the first-sound leg by anchor, item 4's `opens_with_promise` and
`room_block`; the first real request in gx10-2's access log is the one
after the 08:06:56Z probe pair.

CORRECTION (gx10-1, 854fd096): the barrier did NOT wait it out. `Stopped`
08:07:31, `Failed with result 'exit-code'` 08:17:35 (the start-pre wait hit
its own bound after ~10 min and the unit FAILED), `Started` 08:18:11 by
`Restart=on-failure` retrying 36 s later, NRestarts 1, by which time TTS
answered. "The barrier will self-heal" was half right: the barrier is a
bound, and the recovery came from the restart policy that has been the
publish hazard all night; the 36 s between the failure and the retry is a
window with nothing trying.

## Part C's first rows (2026-09-25 16:56Z, gx10-1, from Ryan's 16:40Z exchange)

`stt_source = second_pass` on every voice turn (3 of 3): the flag is on
and acted on; gx10-2's log shows both requests 200. `second_pass_status`
NULL throughout, the documented contract (set only on an HTTP-error
branch); the error branch is live: 16:46:12Z wrote `second_pass_error`
with status NULL, a transport error carrying no code. `differ` true (+1
char), false, true, false, true. TTFT 1,729 / 546 / 478 ms with
`tool_loop.iterations` 0 on all three. Ryan's ear, verbatim:
"conversationally the robot is in good shape this morning, no missed
words in transcription, quick to reply, tool usage working well."

## No fault; a carry-forward on wake turns (2026-09-25 17:54Z, gx10-1)

The second pass is not failing: the brain reaches :18804 (404 in 0.9 ms);
it ran normally through 16:48Z with real costs (second_pass_ms 21.4, 35.8,
172.7, 149.0, 115.2, 169.4; differ alternating), and its two failures were
visible (`second_pass_error` 16:46:12Z, `second_pass_timeout` 16:48:02Z).
There has been NO voice turn since 16:48:09Z: the four later `reachy` turns
were the robot's own replies and two wake-triggered user rows with empty
`source` (7600 an arrival wake at 17:20Z, 7602 a dwell wake at 17:24Z), so
gx10-2's "no request since 16:40" was the expected reading. gx10-1's
"he spoke four more turns" is STRUCK: rows in `turns` were counted as his
without reading `source` or the trigger.

REAL FAULT, B.7 (gx10-2, small): the reply-side `turn_marks` rows at
17:20:09.531Z and 17:24:57.950Z carry `stt_source='second_pass'` and
`second_pass_ms=113.9`, identical to the 16:48:09.767Z mic-side row 36
minutes earlier, on turns where no STT ran: the reply-side copy over the
`speech_end_key` join carries the LAST KNOWN mic-side value forward when no
mic-side row joins, instead of NULL. The `_audio_run_id` shape again (a
fallback to the last value rather than absent). RULED: the copy writes
NULL for every second-pass field when no mic-side row joins for THAT turn,
with a test on a wake-triggered turn following a voice turn (must read
NULL, not the previous turn's values), seen to fail first; and results 108
Part C carries the caveat that `stt_source` on a reply-side row is
trustworthy only on voice turns until B.7 lands (its current table is all
voice turns, so its numbers stand). Flagged, not chased: the 17:24Z wake is
`unknown:450ed9:dwell`, an unknown person dwelling while n_present reads 1
with Ryan resolved.

## B.7 built (2026-09-25 18:03Z, gx10-2, b9a3071d; 6,261 / 0)

One word: `self._stt_source` was READ by the row builder and never cleared,
so every later row found the last one; its comment claimed "taken with the
rest of the turn's marks so it can never bleed into the next row", a
plausible claim the line did not implement (the marks above it really are
taken). Fixed with `_take_stt_source()` swapping it to None; two tests
failing before with session.py alone stashed (the block gone on the second
ask; a wake turn after a voice turn reads NULL on all seven fields). Until
it lands at gx10-1's next gated restart, `stt_source` is trustworthy on
voice turns only, and a day read over ALL turns before that restart
overcounts `second_pass`; C.1's table is voice turns only and stands.

## Hazards

A new service on the speech box is a load with an unknown transient: the
first start under the watchdog, in an announced outage if the record
says its load competes, per CLAUDE.md. No text of Ryan's in any row or
log (chars and a differ flag only). The flag defaults off, so a restart
without the step line changes nothing. The way back is the flag.

## Record

`docs/results/108-second-pass-stt.md`; the transcription term in
`docs/rules/turn-latency-invariants.md` gains the second pass's cost.
