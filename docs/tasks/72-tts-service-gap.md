# Task 72: the inter-clause gap on the TTS service side (gx10-2)

Box: **gx10-2**. Nothing in this brief touches gx10-1, the brain, the Pi
or the robot's session. Written 2026-09-23 by the planning session from
results 71 (gx10-2's read, `bench/71/gx10-2/FINDINGS.md`, 07459e03 and
68360b8a) and results 06 (Part C addendum).

## What is known

- The brain now asks for clause N+1 while clause N is still streaming
  (task 71, live since 08:05:12Z; rolled to `BRAIN_CLAUSE_LOOKAHEAD=0` at
  08:18:55Z for an unrelated tool-call read, the code unchanged). It made
  no difference to the gap between clauses because the TTS service on
  this box cannot synthesise two requests at once: `openai_server.py:76`
  in the pinned image `faster-qwen3-tts-dgx-spark:local-u026` defines
  `_model_lock = threading.Lock()` and the PCM streaming path holds it
  across the entire generation loop (`:373`, inside the producer thread
  started at `:407`). N+1's headers go out at once; its audio starts one
  first-chunk latency after N's producer releases the lock.
- That first-chunk latency is about 560 ms on gx10-1's clock (results 71,
  previous stream end to first byte 559.3 to 595.2 ms, constant across
  request times). It is one prefill plus one chunk of codec steps plus
  that chunk's decode: the engine yields inside its decode loop every
  `chunk_size` codec steps (`streaming.py:157`, contract at `:40-42`).
  `non_streaming_mode=True` at `openai_server.py:377` is the method's own
  default and gates the text-feeding layout of the prompt
  (`model.py:775`, `:639`, `:653-685`), not output batching; it is NOT a
  lever and is not an arm here.
- The service records no timing at all (0 of 9,669 log lines carry a
  timestamp; uvicorn's default access line has no time field) and
  discards the engine's per-chunk timing dict at `openai_server.py:379`
  (`for chunk, _sr, _timing in ...`). That dict, built at
  `streaming.py:162-169`, carries `chunk_index`, `chunk_steps`,
  `prefill_ms` (chunk 0), `decode_ms`, `total_steps_so_far`, `is_final`.
- `chunk_size` is per voice, read at `openai_server.py:382` with a default
  of 12. The repo's `deploy/tts-qwen3-vc/voices.json` sets **8** (640 ms
  of audio at the 12.5 Hz codec), set by the planning session from
  results 06 Part C: standalone, 4 gave first audio 0.348 s p50 against
  0.792 s at 12; inside a turn under the ambient load of that day, 4 did
  not keep cadence, 8 was the only value whose per-chunk cadence beat
  real time (0.558 s per 640 ms) with the smallest engine-charged
  underrun. The task 70 ledger has 104 cancelled syntheses at exactly
  640.0 ms of audio (30,720 bytes), one chunk at chunk_size 8, which is
  a second witness that 8 is what serves. The file is mounted `rw` at
  `/config` and hot-reloaded on mtime (`:264-271`), so the live value is
  the live file's, not the repo's; Part A.0 reads it.
- The GPU is shared: Tier B (`VLLM::EngineCore`, `--gpu-memory-utilization
  0.20`, about 21.4 GiB), this TTS (about 6 GiB), STT (about 1.3 GiB).
  The unit's own header (line 493) says seed stability under concurrent
  load was never tested. So removing the lock is not a one-line change,
  and it is the LAST arm, not the first.

## Goal

Make the service's first-chunk latency measurable from the service's own
record, then measure what `chunk_size` buys under today's load, on a
bench session, so the planning session can choose a value and Ryan can
judge the voice. The lock stays until Parts A and B are read.

## Hazards carried into this brief

- The TTS service is the robot's voice. Every bench request to it holds
  `_model_lock` for the whole synthesis, so a bench request sent while
  Ryan is talking delays his clause by the bench's whole synthesis. Bench
  requests go only when the planning session has said Ryan is not testing
  (he talks to the robot only when directed, 2026-09-23) AND the brain's
  quiet gate on gx10-1 is reported open by the planning session. Do not
  infer quiet from this box; you cannot see his session.
- A restart of `tts-qwen3-vc.service` is a voice outage. It is allowed
  without Ryan's word (standing order), announced with a step line naming
  the time, and taken only when the planning session has said the
  tool-call experiment on gx10-1 is finished, since that experiment needs
  the voice up.
- No `docker exec` on the serving container. Reads out of the image use
  `docker create` / `docker cp` of one named file / `docker rm`, landed
  on `/dev/shm`, size checked first, removed after. The process count and
  pids come from `systemctl --user show` MainPID and the unit's cgroup.
- Third-party code is patched under `deploy/`, never edited in a clone or
  inside a running container. The committed file is the one that runs.
- The unit pins the image id in an `ExecStartPre` (line 273). A rebuilt
  image gets a new tag (`local-u027`) and the pin is updated in the same
  commit as the patch; the old image is not deleted.
- `bench/72/` holds nothing over 5 MB; audio for the listening set goes
  under `~/bench-archive/72/` with sha256 and path in the results.

## Part A: stop discarding the timing (an instrument, not a tuning)

A.0. Read the live `voices.json` on this box (the file the container
mounts, `/home/ryan/repos/Hexapod/deploy/tts-qwen3-vc/voices.json`) and
the last `Hot-reloaded` line in the service log. Record `chunk_size` as
served. If it is not 8, say so and why (a `POST /voice-seed` rewrites the
file). Correct `bench/71/gx10-2/FINDINGS.md` where it says 12 is live,
with a dated line, if the file says otherwise.

A.1. Write `deploy/tts-qwen3-vc/openai_server-timing.patch` against the
`openai_server.py` in the pinned image (record its sha256, already
`92f9208138d4...8ae` per results 71, and the upstream ref 0.2.6). The
patch changes the streaming path only:

- keep `_timing` instead of discarding it, and log one line per chunk at
  INFO with: a UTC timestamp with milliseconds, a per-request id (a short
  random hex made when the request is accepted), `chunk_index`,
  `chunk_steps`, `prefill_ms` (chunk 0), `decode_ms`, `is_final`, and the
  wall time since the request was accepted;
- log one line when the request is accepted (before the lock), one when
  the lock is acquired (so the lock wait is a number, not an inference),
  and one when the producer finishes, each with the request id and the
  same clock;
- nothing else: no lock change, no default change, no new dependency.

The text of the request is NOT logged (it is Ryan's conversation); its
length in characters is.

Alternative, if the patch-at-build path costs a rebuild you judge
disproportionate: the same lines installed from our own wrapper
`deploy/tts-qwen3-vc/run_server.py`, which already imports
`openai_server` and is mounted at run time. State which you took and why;
the patch file is still written and committed either way as the record
of the change, and the wrapper's sha256 goes into the unit header the
way the image id does.

A.2. Build `faster-qwen3-tts-dgx-spark:local-u027` (or keep u026 with
the wrapper route), update the pin in `deploy/gx10-2/tts-qwen3-vc.service`
and the header's build facts, then `systemctl --user daemon-reload` and
show `systemctl --user show tts-qwen3-vc` for the settings after it.
On gx10-2 the installed units ARE symlinks into `deploy/gx10-2/`, so the
install step is editing that file and reloading; there is no copy step.
`make units-install` is NOT run on this box: it globs `deploy/*.service`
and `cp` follows the symlinks, overwriting the overlays in the checkout
with gx10-1's units (the header of `deploy/gx10-2/tts-qwen3-vc.service`
lines 11-26 says so; this brief's first wording named that verb anyway
and gx10-2 ran it at 08:3xZ on 2026-09-23 and restored from git two
minutes later, nothing restarted; amended 2026-09-23 08:35Z).
The restart waits on the planning session's word that the gx10-1
experiment is done (hazards above). Announce it with a step line.

A.3. After the restart, one warm request from a bench voice request of
production shape (a 40 to 70 character clause, the production voice,
PCM streaming, the same headers the brain sends) and quote the new lines
for it. Then, once Ryan has spoken to the robot again on the planning
session's word, quote the lines for two of his clauses: accepted, lock
acquired, chunk 0 with `prefill_ms` and `decode_ms`, final. That is the
first service-side measurement of the 560 ms and it splits it.

## Part B: what chunk_size buys under today's load

Bench session only; never Ryan's; only in a window the planning session
has called quiet. The three services stay up; Tier B's own load during
the window is read from this box's 1 Hz record and quoted beside every
row (a row taken while Tier B was busy is a row about Tier B).

B.1. For `chunk_size` in 4, 6, 8 (12 only if cheap), the same twelve
clauses each (drawn from the cutter's real output lengths: four at 20 to
40 characters, four at 40 to 60, four at 60 to 70; write them once into
`bench/72/clauses.txt`), sent one at a time with the previous fully
drained, at least 30 s apart from any other request. Record per request:
the Part A lines (prefill_ms, decode_ms per chunk, lock wait), the
client-side first byte and last byte on this box's clock, audio seconds
produced, and the per-chunk cadence (wall time per chunk against the
audio seconds in it). The keep rule is "Tier B idle for the whole
request on the 1 Hz record"; a row that fails it is kept in the raw
table and excluded from the summary, with the count of each.

The value is changed by editing the live `voices.json` (hot-reloaded on
mtime; confirm the `Hot-reloaded` line before each arm, and restore 8
and confirm again at the end, with the file's sha256 before and after).

B.2. The table: per chunk_size, first-chunk latency p50/p95 (accepted to
first byte, and the engine's own prefill+decode of chunk 0), cadence
p50/p95 in seconds of wall per second of audio, and whether any chunk
after the first arrived later than the audio before it would take to
play (an underrun by the engine's own clock). Cite results 06 Part C's
numbers beside it, with the note that the load of that day was Tier A on
this box and today's is Tier B at 0.20 plus STT.

B.3. Seed stability: for each chunk_size, the same clause three times at
the pinned seed; report whether the three are byte-identical. A value
that is not stable at the seed is reported, not excluded.

B.4. The listening set for Ryan: for each chunk_size, one 60 to 70
character clause and one three-clause reply (three requests back to
back, concatenated with the measured gaps as silence) as WAV under
`~/bench-archive/72/listening/`, sha256 and durations in the results,
and a one-line index the planning session can hand him. Quality is his
judgement, not a number here.

B.5 (added 2026-09-23 10:05Z after B.1 to B.4, 5d46608b): the pick turns on how
often a decode spike underruns, and twelve clauses cannot rate it (one
underrun each at 4 and 6, both single spikes of about 495 ms against
medians near 215 and 326, late in long clauses; none at 8 because 640 ms
of audio hides a spike that 320 ms does not). Sixty requests each at
chunk_size 4 and 8 (6 if cheap), production-length clauses, the same
keep rule on Tier B's 1 Hz record; per request the worst chunk's wall
time against the audio before it (signed slack at the worst chunk).
Table per size: fraction of requests with any underrun, worst-chunk
slack p50 / p90 / min, contended rows excluded with the count. Restore
8 and confirm by sha256. The listening set is not rebuilt. The reading
rule, written before the number: if underruns at 4 occur at a rate Ryan
would hear in ordinary use (state the rate and the clause lengths it
hits), the pick is 8 or 6 and the flat 106 ms setup is the next brief;
if rare, the pick is Ryan's by ear from B.4 with the rate beside it.

## Part C: the lock (held; not started without a further brief)

Only if Part B's best value leaves the gap audible on gx10-1's Pi-buffer
read (results 71, ordered 08:16Z). The arm would be: two concurrent
requests with the lock scoped to the model call per chunk or removed,
under Tier B's contention read from the 1 Hz record, with B.3's stability
check repeated. Write down what you would do and what could go wrong
(thread safety of the engine, GPU memory at two graphs, seed stability
under interleaving), and stop. The planning session decides.

## Record

Results in `docs/results/72-tts-service-gap.md`; raw tables, the bench
script, the clause file and the log excerpts under `bench/72/`. Every
number with its command, the image id, the upstream ref, the driver and
CUDA versions, and the time. The patch's file:line changes listed. In the
same push, add the mechanism to `docs/rules/turn-latency-invariants.md`
under 8b if results 71 has not already: the service's global lock, the
first-chunk cost as prefill + chunk_size steps + decode, the check (the
new timing lines; two source ports in the access log), and where the
chunk_size lives.

## Done means

A.0 read and recorded; the patch committed and the service restarted on
it with its pin updated; A.3's lines quoted for a bench clause and two of
Ryan's; B.1 to B.4 tables and files in place with the keep-rule counts;
`voices.json` restored to 8 and confirmed; C written as a plan and not
started. Anything blocked is recorded with why, and the brief stops there.
