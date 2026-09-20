# Task 54: no describe in flight when Ryan speaks

---

# gx10-1

**Box:** gx10-1. **Raw:** `bench/54/gx10-1/`. Clocks are this box's `date -u`.
**Tree at the read:** `97655a93`; the A.3/A.4 reads are committed at `d04fd0d7`
and the metrics baseline at `16c84fd6`.

## Part A — the read before the code

Part A is four reads and no build. It changes no source file, sends nothing to
`127.0.0.1:18300`, restarts no unit, and takes no measurement that was not
already available from the repository, the ledger at
`~/.local/share/hexapod/hexapod.db`, or a single permitted `/metrics` scrape.

---

### A.1 — the onset

#### Where the first voiced frame arrives, and in what order it is consumed

PCM reaches the gateway at `session.py:1244`, `async def on_binary`. Inside it
the order is fixed and it is not the order the design wants: **`await
self.stt.push(data)` at `session.py:1276` runs ahead of the VAD**, and the VAD
is not fed until `events = self.endpointer.feed_audio(data)` at
`session.py:1291`. Fifteen lines and one network await separate the frame's
arrival from the decision that it was speech.

**One socket frame is exactly one VAD window, and this is measured rather than
assumed.** The `mic_ingest` rows carry `bytes` and `frames`, and their quotient
is **1024.0 B on all 27 sockets that carried more than 1,000 frames** — a single
distinct value, no spread (query (3) of `bench/54/gx10-1/A/A1-A2-queries.sql`,
re-run 2026-09-20T19:2xZ, unchanged). 1024 B of PCM16LE mono is 512 samples,
which at 16 kHz is 32 ms, and `WINDOW = 512` at `vad.py:69` is the Silero
window. So the frame boundary and the window boundary coincide, the VAD's
`self._buf` carries no residue between frames, and "the first voiced frame" and
"the first voiced window" are the same object.

#### The open decision, line by line

The test is `if prob >= self.threshold` at `vad.py:274`. **Nothing is stamped,
counted or published there** — it is a comparison and a branch, and the first
voiced frame leaves no trace of any kind in the process. `vad.py:276` advances
`self._speech_run` by `WINDOW`; `vad.py:277-278` sets `self._triggered` once
`_speech_run >= self.min_speech_samples`; `vad.py:280` appends
`VadEvent("speech_start", now)`, where `now` is `self._t / self.sample_rate`
from `vad.py:262` — **the audio clock, counted in samples fed, not wall time**.
`vad.py:282` resets `_speech_run` to zero on any sub-threshold frame, so the run
that opens the VAD must be **consecutive**.

#### The settings, and what the deployment actually runs

| setting | value | definition | dataclass field | env override | wired |
|---|---|---|---|---|---|
| `VAD_THRESHOLD` | **0.5** | `turn_end.py:86` | `config.py:106` | `config.py:156` | `server.py:71` |
| `VAD_MIN_SPEECH_S` | **0.10** | `turn_end.py:87` | `config.py:108` | `config.py:160-162` | `server.py:73` |
| `VAD_STRONG_THRESHOLD` | **0.70** | `turn_end.py:88` | `config.py:107` | `config.py:157-159` | `server.py:72` |
| `VAD_MIN_SILENCE_S` | **0.35** | `turn_end.py:80` | `config.py:111` | `config.py:163` | `server.py:74` |
| `VAD_MIN_TURN_S` | **0.45** | `turn_end.py:84` | `config.py:112` | `config.py:164` | — |

**Live, not one of them is overridden, so the deployment runs the code
defaults.** Three independent checks, all three agreeing:
`~/.config/hexapod/brain.env` carries 41 keys and the only VAD key among them is
`BRAIN_VOICE_VAD_MODEL` (`brain.env:93`) — no `BRAIN_VOICE_VAD_THRESHOLD`, no
`BRAIN_VOICE_MIN_SILENCE_S`, no `BRAIN_VOICE_VAD_MIN_SPEECH_S`, no
`BRAIN_VOICE_VAD_STRONG_THRESHOLD`, no `BRAIN_VOICE_MIN_TURN_S`. The installed
unit has **no `Environment=` line at all**, only
`EnvironmentFile=-/home/ryan/.config/hexapod/brain.env` at `brain.service:318`.
And the running process's own environment — PID 3111318, active since
2026-09-19T21:34:10Z, 83 keys — matches `VAD|SILENCE|SPEECH|TURN` on exactly two
names, `BRAIN_VOICE_VAD_MODEL` and `BRAIN_VOICE_DRIVE_TURNS`, neither of which
is a VAD tuning knob.

#### A correction to task 47, and it is narrower than it first looks

Task 47 recorded `VAD_MIN_SILENCE_S` as "code default 0.60, live `.env` 0.35".
**The live value is 0.35 either way, but the mechanism recorded there is gone:
there is no env override today, and 0.35 is what the constant is set to in
code** (`turn_end.py:80`). Part B must not look for a row that is not there.

*And the repo disagrees with the brief on where that is written down.* The
comment above the constant — `turn_end.py:77-79` — **still says the old thing**,
verbatim: *"Rules 1: code default 0.60, live `.env` 0.35, and the brief pins the
documented 0.35 ('the deployment runs 0.35 via .env -- a deliberate snappiness
choice that accepts the miscut risk', `config.py:84-91`)."* So the comment does
not support the correction; it is itself the stale artefact, and the evidence
for 0.35-as-code-default is the assignment on the line beneath it plus the three
environment checks above. The comment is a one-line fix for whoever next touches
that file, and it is not this task's to make.

#### `turn_end.py:381` is the first statement of `_on_vad`, and it is still not the earliest point

`turn_end.py:376` is `def _on_vad(self, event: VadEvent) -> None:`;
`turn_end.py:377-380` is a four-line comment whose subject is exactly this
ordering; `turn_end.py:381` is `VAD_TURNS.note_event(event.kind)`, the first
executable statement. **Confirmed.**

**But it is not the earliest point at which the gateway knows speech has
started.** `vad.py:278` is, and the two sit in the same call stack with **no
await between them** — `feed_audio` returns a list, `session.py:1292` iterates
it, and `_on_vad` is a synchronous callback. The gap is microseconds of pure
Python, not a scheduling boundary. **So B.1 taps `vad.py:278`, not
`turn_end.py:381`**: the later tap buys nothing in latency and loses the
distinction the task's title rests on.

#### The 96 ms floor, which is arithmetic and not a measurement

`min_speech_samples = int(min_speech_s * sample_rate)` at `vad.py:208`, with
`min_speech_s = 0.10` and `sample_rate = 16000`, is **1,600 samples**.
`_speech_run` advances by `WINDOW` = 512 per voiced window (`vad.py:276`), so
the run reads 512, 1,024, 1,536, 2,048 — **and only the fourth consecutive
voiced window clears 1,600.** `speech_start` therefore cannot fire earlier than
**96 ms of audio after the end of the first voiced frame's window**, and those
96 ms are three further socket frames that must still arrive off the wire.

**This is derived from two constants and a loop, not measured.** It is a floor
on the gap B.1 would remove, and Part D is where it becomes a number.

#### The onset is published nowhere — confirmed, and there are exactly three consumers

Every consumer of `speech_start` on the live path is in-process, and there are
three:

1. **`turn_end.py:382-385`** sets `self._speech_start_at = self.audio_s` — the
   **audio clock**, the same quantity `vad.py:262` produced, not a wall stamp.
2. **`vadratio.py:105-109`**, reached from `turn_end.py:381`, increments a
   `Counter` under a lock. It is surfaced on `/health` through
   `brain/src/brain/app.py:4051`, and it carries **counts only, no timestamps**.
3. **`session.py:1305-1311`** calls `_arm_barge`, whose body at
   `session.py:2468-2495` stores `self._barge_armed_audio_s =
   self.endpointer.audio_s` at `session.py:2486` — **the audio clock again**.

(`vad.py:142` is a fourth assignment to a `_speaking` flag, but it is inside
`ScriptedVad`, the test double, and is not on the live path.)

Nothing is sent to the Pi, nothing is appended to the store, and nothing is
written to `/run/user/1000/hexapod/`, whose entire contents are `faces.json`,
`gaze.json`, `sev-keyframes/` and `store.sock`.

#### THE HEADLINE: no row carries both stamps, because neither stamp exists

The brief asked for the wall time between the first voiced frame and `_on_vad`'s
entry, from existing rows that carry both. **The gateway takes no wall-clock
stamp at either point, so no row can carry both, and none does.** This is proven
three ways, and the queries are committed at
`bench/54/gx10-1/A/A1-A2-queries.sql`.

**(a) The decode controls fire, so a null result is a null result and not a
broken query.** `ledger.json` is a JSON object for `source='gateway'` and a
double-encoded JSON *string* for `source='model_gateway'`. The naive
`json_extract(json,'$.method')` against `model_gateway` returns **0**; the double
form `json_extract(json_extract(json,'$'),'$.method')` returns **24,057** on the
re-run (24,048 when the query file was written — the store is live and the query
file says so in as many words). `json_type` confirms the shape: `text` outside,
`object` inside, on the same 24,057 rows. The `gateway` control returns **9,614**
`turn_marks` rows. A query that can find 24,057 rows through a double decode is a
query whose zero means zero.

**(b) An exhaustive text search for an onset returns one gateway hit, and it is a
gate's name.** `json like '%speech_start%' or '%onset%' or '%first_voiced%' or
'%voiced%'` across every source returns `perception|tick_summary` 2,259,
`perception|sev_event` 1,353, `perception|tick_started` 3, and
**`gateway|speech_dropped` 106**. All 106 gateway hits are the string
`"barge_gate": "onset_during_playback"` — **the name of a gate, carrying no
stamp of any kind**. (A 107th `speech_dropped` row has a null `barge_gate` and
does not match.)

**(c) A census of every timestamp-shaped key on every gateway row finds no
onset.** Grouping `json_each` over `source='gateway'` on keys matching
`%ts%|%start%|%at%|%onset%` returns 49 distinct `(event, key)` pairs. Most are
irrelevant to a voice turn — `body.pose.ts` at 222,763 rows, `recall.hits`,
`tool_loop.iterations`, `brain_started.ts`. **The ones on a voice turn's own path
are these, and there are six, not four:**

| event | key | rows | what it is |
|---|---|---|---|
| `turn_marks` | `anchor_ts` | 9,614 | derived from the anchor, and the anchor order **begins at `speech_end`** (`marks.py:214`, `marks.py:122-130`) |
| `mic_ingest` | `armed_ts`, `ts` | 264 | the socket's arming, not a turn's |
| `turn_admitted` | `commit_ts`, `admitted_ts` | 67 | downstream of commit |
| `turn_cut` | `first_at_s` | 119 | the **audio** clock, a window start |

**None is an onset.** And the absence is structural, not accidental:
`marks.MARK_NAMES` at `marks.py:95-119` **begins at `speech_end`**, `_ANCHOR_ORDER`
at `marks.py:122-130` begins at `speech_end`, and `_CHAIN` at `marks.py:133`
onward has no span that starts before it. There is no onset in the turn chain
because the turn chain was never given one.

**So Part B's writer stamps both**, and A.1's number is Part D's to produce.

---

### A.2 — the end

#### The constraint that settles it before any reasoning begins

The brief's four candidates are the turn's `final`, its `first_delta`, its first
audio, and its run's FINAL. **Two of them are not reachable from the session
that owns the onset.**

On the gateway's **mic** sockets (`drive=0, driven=0`) since 2026-09-13 there are
**2,897** `turn_marks` rows, and **`run_id` is NULL on all 2,897.** The marks
they carry are:

| mark | rows |
|---|---|
| `final` | 2,882 |
| `commit` | 2,882 |
| `speech_end` | 2,220 |
| `first_partial` | 2,218 |
| `first_audio` | **15** |
| `last_audio` | **15** |

**There is no `submit` and no `first_delta` on any mic-socket row** — those live
on the *driven* reply socket, which since 2026-09-13 carries 1,539 rows with
`first_delta` on 997 of them, `attach` on 954, `first_audio` on 762, and an
anchor of `attach` on 860.

*Two corrections to the brief here, and they do not change the conclusion.*
First, mic rows **do** carry `first_audio` — 15 of them. All 15 are from one
session, `bench19-speak`, all on 2026-09-13, all anchored at `first_audio` with
reason `closed`, and they are **exactly the 15 mic rows that have no `final`**.
They are a bench session's rows, not a microphone turn's. Second, the driven
socket's n is **1,539**, of which 860 are anchored at `attach`; 860 is the anchor
count, not the row count.

The substance stands: **a mic session never learns its turn's `run_id`, and the
two decode-side marks are on a different socket's rows.**

#### The recommendation: gate on the run's terminal state

**Part B should hold the busy state from the onset until the run reaches
`RunState.FINAL`** (`states.py:26`, in `TERMINAL` at `states.py:47`). Taking the
four candidates in order:

**`final` is too early.** It is the transcript, and it lands *before* `submit` —
`marks.py:137` defines `("final_to_send_ms", "final", "submit")` precisely because
that gap is real and worth measuring. Clearing the busy state at `final` reopens
the collision this task exists to remove: the describe resumes while the turn is
still being sent to the engine.

**`first_delta` is worse than it looks.** It marks the start of decode, so a
describe admitted there co-batches its first chunk with the turn's decode steps.
That first chunk is **1,600 tokens at 8 frames, plus the clip's entire vision
encode, scheduled whole and never split** (`53-clip-as-embeddings.md:2681-2694`),
against a pixel-describe prefill measured at **1,547.2 ms**
(`53-clip-as-embeddings.md:2494`). The turn's own `first_delta` → `first_clause`
gap is far smaller than that: measured here over the **864** driven rows since
2026-09-13 that carry both marks, **p50 592.4 ms**, mean 912.4 ms, min 0.0 ms,
max 10,946.4 ms. **A stall of ~1.5 s inserted at `first_delta` therefore lands
inside the window before the first clause on most turns, and would delay the
robot's first word** — which is the exact symptom this task was opened on.

**First audio is the wrong kind of landmark.** It is a body-side event
downstream of TTS (`marks.py:106`, and `FIRST_HEARD` at `marks.py:118` is the
listener's version of it). It says nothing about whether the engine is free.

**The run's FINAL is the only candidate defined in terms of the resource the
collision is about.** FINAL is the end of *generation* — the point after which
the turn no longer needs the engine — and that is the resource a describe
contends for.

#### A ceiling is mandatory, not optional

The mic session never learns the run_id, and **a turn can end with no run at
all**: that is what the `turn_null_run` row exists to record
(`marks.py:318-321`, implemented at `brain/turn/why.py:58` and
`brain/turn/gates.py:1782`). Waiting for a FINAL that will never arrive would
park the busy state for ever and silence SEV indefinitely — a fail-closed
failure mode with no recovery. **Size the ceiling from `TURN_MAX_SPEECH_S =
12.0` (`turn_end.py:92`) plus the `final` → FINAL span, and expose it as a
setting per B.6.** The second term is not measured (see "what Part A does not
establish").

#### Do not extend the busy state over the robot's speech tail

`gist.py:257` records the audio running **p50 9.3 s and p95 30.4 s past FINAL**.
It is tempting to hold the describe off for that tail as well. Do not: **TTS is
a different engine**, so a describe running during the tail costs the turn
nothing, and holding for a p95 of 30.4 s would suppress describes for half a
minute per turn. A barge arriving during the tail is **B.3's abort path**, which
fires on the next onset, not a reason for a longer hold.

#### THE +155 ms DOES NOT SUPPORT WHAT THE TASK BRIEF RESTS ON IT

This is the section's most important paragraph, and it is a correction to the
task brief's own framing at `docs/tasks/54-no-describe-in-flight.md:64-67`.

**The figure is real and correctly quoted.**
`52-clip-path-after-part-h.md:961`, stage 4 of the abortability table: *"**+155
ms** (676 vs 521 ms p50)"*, with the evidence at
`52-clip-path-after-part-h.md:1241-1246` — clear air **521 ms p50, n=8**, against
clip **676 ms p50, n=7**, probe identical across arms at 19,766–19,771 prompt
tokens with cache cleanliness verified from `prefix_cache_queries/hits`.

**But it cannot carry A.2's choice, for three reasons.**

**(i) The direction is reversed.** That arm fires a *voice probe* into an engine
already holding a clip, and reports the **probe's** penalty. A.2's subject is the
opposite: a **describe arriving during a turn's decode**, and the quantity that
matters is the **incumbent turn's** slowdown. **Nothing in results 49, 52 or 53
measures that.** The +155 ms is the newcomer's cost in the mirror-image
situation, and it is not a bound on the incumbent's.

**(ii) The arm has been renamed, and one document did not get the memo.**
`49-prefill-contention.md:417-424` carries a correction dated
2026-09-20T10:50Z: both witnesses fired as described, but together they bracket
the window **after** prefill rather than during it, because `running >= 1` means
the first output batch has already been emitted — *"so this arm is better named
**mid-decode**"*. **Results 52 still carries the old `mid-prefill` label.**
*Against the brief:* it survives at **`:1244` only** — a `grep -n 'mid-prefill'`
over results 52 returns exactly one line. The stage-4 table row at `:961` does
not use the label, so only one citation needs fixing, not two.

**(iii) For the prefill case it is superseded elevenfold.**
`53-clip-as-embeddings.md:2572-2585` measures the same collision against a real
prefill: **worst 2,539.8 ms, median 1,767.0 ms**, against clear air's **511.5
ms**. That is +2.0 s at the median where stage 4 reported +155 ms, and it is the
number the task's goal section already quotes.

**So A.2's choice rests on the cost being UNMEASURED, and is the conservative
option under that ignorance — not a conclusion from a number.** If the cost of a
describe landing in a turn's decode were small, `first_delta` would be the better
end point, because it clears the busy state seconds earlier and costs SEV far
fewer clips.

**The arm that would license moving the end point earlier**, named here so Part D
or a successor can price it: **a describe fired at a known offset into a live
turn's decode, with the instrument on the *turn* — its inter-token gap across the
describe's admission, not the describe's own latency.** Clear air is the same
turn's inter-token gap with no describe. That measurement does not exist on
either box.

---

### A.3 — SEV's path

Read at tree `97655a93` against `perception/src/perception/sev.py`, 2,351 lines.
Raw: `bench/54/gx10-1/A/A3-A4-raw.txt`; committed reasoning: `d04fd0d7`.

#### `_assemble` to `complete()`

The gate is read **once, at clip assembly**, and **not before `complete()` at
all**. `sev.py:1793-1798` inside `_assemble` calls `self._speech_busy()` and
returns early if it is busy, incrementing `skipped_speech` and setting
`last_drop`. The wrapper is `sev.py:1812-1822`, which counts `yield_checks`,
converts any raise from the probe into `(True, "probe_error", …)` and counts
`yield_errors`. The probe is constructed at `sev.py:1503`.

**The code says why, in as many words**, at `sev.py:1789-1792`: *"THE YIELD,
results 33's rule, and it is here rather than at the fire because this is the
line a call becomes expensive at: the probe runs once per clip, not once per
tick. **A call already in flight is not cancelled** — the cost of a yield is at
most one clip."* The gate is unmoved since results 50 described it.

`SpeechProbe.busy()` is `gist.py:293-332`. It runs **two store queries**: `runs`
within `RUN_LOOKBACK_S` ordered newest-first with `limit=RUN_ROWS_LIMIT`
(`gist.py:298-300`), then, if no live run is found, assistant `turns` within
`UNSPOKEN_GRACE_S` with `limit=TURN_ROWS_LIMIT` (`gist.py:318-321`). **A raise
answers busy** on both legs — `gist.py:303-304` and `gist.py:324-325` return
`(True, REASON_UNREADABLE, …)` — which is the "unknown is not quiet" rule
written out at `gist.py:273-279`. The constants are `RUN_LOOKBACK_S = 900.0`
(`ingest_head.py:1112`), `RUN_ROWS_LIMIT = 400` (`ingest_head.py:1118`),
`UNSPOKEN_GRACE_S = 120.0` (`gist.py:180`), `TURN_ROWS_LIMIT = 20`
(`gist.py:184`), and `RUN_LIVE = {PENDING, STREAMING}` (`ingest_head.py:1097-1099`).

#### Where the POST leaves, and why nothing can stop it

`TierAClient.complete` is `sev.py:1252`. It builds the body at
`sev.py:1256-1263` (priority 1 from `sev.py:340`, `max_tokens` 256 from
`sev.py:331`, thinking off), opens
`conn = http.client.HTTPConnection(host, port, timeout=self.timeout_s)` at
**`sev.py:1267`**, POSTs at `sev.py:1269`, reads the response at
`sev.py:1270-1271`, and closes in a `finally` at `sev.py:1276`.

**`conn` is a method local.** It is never assigned to `self`, and
`grep -nE 'self\.conn|def abort|shutdown|SHUT_'` over `sev.py` and `gist.py`
returns **nothing at all**. `SevDetector.close()` at `sev.py:2321-2327` cannot
help either: it joins the worker thread for **2.0 s** against a `DEADLINE_S` of
**25.0 s** (`sev.py:354`, the client's default `timeout_s` at `sev.py:1245`), so
a `complete()` in flight outlives it by up to 23 seconds.

**The minimal cancel seam**, named so Part B does not have to invent it: publish
`conn` — or `conn.sock` — on `self.client` under a lock, clear it in the
`finally`, and call `shutdown(socket.SHUT_RDWR)` from the watching thread. That
is exactly what results 50's own bench did, at
`bench/50/gx10-1/partC/abortC5.py:174-183`, where `abort()` reads
`s = self.conn.sock` and calls `s.shutdown(socket.SHUT_RDWR)` before closing.

#### The consequence Part B must handle: an abort is indistinguishable from a failure

`sev.py:1979-1996` is the block results 50 Part A cited as `sev.py:1966-1977`;
**it has drifted 13 lines and is otherwise the same 18 lines and the same
substance.** `self.client.complete(...)` is at `sev.py:1985`, and a
shutdown-induced socket error raises into **`sev.py:1986`, the same
`except Exception` as a real engine failure**. That handler sets `last_error`,
increments `c.calls_failed` (`sev.py:1989`), logs a warning, and drops the clip
through `_drop("call_failed", …)`.

**Without a branch there, every abort reads as a broken engine** and inflates
`calls_failed`, which is on the `tick_summary` fault surface at `sev.py:2290`.
Part B must distinguish the two before it writes the row.

#### The two row legs, and they are not interchangeable

`sev_dropped` (`row_keys.py:242`) is built at `sev.py:2135` and written at `sev.py:2147` through
**`_queue_row`** (`sev.py:2175-2186`), from the **worker** thread. `sev_silent`
(`row_keys.py:243`) is written at `sev.py:1870-1871` through **`_append_row`**
(`sev.py:2188-2198`), from the **tick** thread. The reason is in `_queue_row`'s
own docstring at `sev.py:2176-2179`: *"`StoreSocketLedger` is one socket with no
lock and a strict request/reply pairing, so a second thread writing to it would
interleave two JSON lines and hand each caller the other's reply."* The queue is
drained by `_drain_rows` at `sev.py:2199-2207` on the tick thread.

**So `sev_held` and `sev_aborted`, written from the worker or from a new watcher
thread, must use `_queue_row`.** Using `_append_row` from either would corrupt
the store socket's pairing.

---

### A.4 — the engine's abort

Image `qwen38-flash-dgx:video-embeds-2` (`064c6c1eab08`). Raw:
`bench/54/gx10-1/A/A3-A4-raw.txt` and
`bench/54/gx10-1/A/A4-metrics-baseline.txt`; committed reasoning: `d04fd0d7`,
`16c84fd6`.

#### The chain

TCP disconnect → `with_cancellation` → `AsyncLLM.abort` →
`finish_requests(FINISHED_ABORTED)`, landing at the **scheduler's step
boundary**: the forward pass already dispatched finishes.
`with_cancellation` **arms only after the body is parsed**
(`52-clip-path-after-part-h.md:960`), so an abort fired during admission is not
seen until admission is over.

#### The engine logs nothing on an abort

Every abort log line in the engine is gated on `log_requests`, which is False and
has **no flag in the container's argv** — `docker inspect`'s `.Config.Cmd`
carries no `--enable-log-requests`. The abort message itself sits behind that
gate: `async_llm.py:760-761`, `if self.log_requests: logger.info("Aborted
request(s) %s.", …)`.

**Corroborated from the log itself, with a control.** Over the container's
9 h of uptime, `grep -ci 'abort'` returns **0** — and the control
`grep -ci "Added request"`, a line that would appear once per request *if*
`log_requests` were on, also returns **0**. The control is what makes the zero
mean "logging is off" rather than "no abort happened".

*The repo disagrees with itself on the log's length.* The bench file
`bench/54/gx10-1/A/A3-A4-raw.txt` says **7,942 lines**; commit `d04fd0d7`'s
message says **7,892**. The two greps and their zero are unaffected either way,
and this read did not re-open the container to settle it.

#### And the obvious Prometheus fallback does not work either

`vllm:request_success_total{finished_reason="abort"}` is **registered but never
incremented on a client disconnect.** `AsyncLLM.abort` pops the output
processor's state at **`async_llm.py:757`** —
`all_request_ids = self.output_processor.abort_requests(request_ids, internal)`
— *before* telling the engine core at **`async_llm.py:758`**. When the core's
outputs come back, `process_outputs` looks the request up at
**`output_processor.py:630`**, finds `req_state is None`, and
`continue`s at **`output_processor.py:631-633`** with the comment *"Ignore output
for already-aborted request."* The `IterationStats` update is at
`output_processor.py:636`, **after** the skip, so it never sees the aborted
request. *(Line numbers confirmed against a local vLLM of the same lineage at
`~/venvs/vllm/lib/python3.12/site-packages/vllm/v1/engine/`; the container itself
was read at `d04fd0d7` and was not re-opened for this write-up.)*

**An aborted request therefore leaves no trace in the engine's Prometheus
surface at all.** Part D's engine-side count would need
`--enable-log-requests` — a restart and a per-request INFO line for every
request, for ever — and that is Ryan's call, not this task's.

#### The baseline scrape, and precisely what it settles

`bench/54/gx10-1/A/A4-metrics-baseline.txt`, scraped 2026-09-20T19:09:51Z:

    vllm:request_success_total{...,finished_reason="stop"}    473.0
    vllm:request_success_total{...,finished_reason="length"}  131.0
    vllm:request_success_total{...,finished_reason="abort"}     0.0
    vllm:request_success_total{...,finished_reason="error"}     0.0
    vllm:request_success_total{...,finished_reason="repetition"} 0.0

**It settles that the series is live**: `abort` is one of five registered
`finished_reason` series, and `stop` at 473.0 and `length` at 131.0 on the same
metric mean a zero on `abort` is not the metric being absent or the exporter
being broken.

**It settles nothing else, and the file says so rather than letting the zero
stand as confirmation.** This container started 2026-09-20T10:27:25Z and
**nothing has aborted a request on it since**, so 0.0 is equally consistent with
"nothing increments it" (the code read above) and with "no abort has occurred".
**A zero that cannot distinguish those two is a check that cannot fail.**

**The test that settles it belongs to Part D**: this baseline, then a known abort
with its own stamp, then a second scrape. Still 0.0 with `stop` moved confirms
the code read by measurement; 1.0 refutes it and Part D has an engine-side
counter after all.

#### The three abort regimes, and why "elapsed at abort" needs a reference

An abort does not cost the same thing at every moment of a describe's life:

1. **Before the upload finishes** — costs nothing. The request never becomes a
   model request at all.
2. **Inside the admission window** — **deferred, not lost.** `with_cancellation`
   is not armed until the body is parsed, so the abort is seen after admission
   completes. (The task brief puts that window at 0.09 s at
   `docs/tasks/54-no-describe-in-flight.md:145`; results 53's admission table at
   `:650-652` is the nearest measurement and this read did not re-derive it.)
3. **After admission** — costs **one scheduler step**, because the dispatched
   forward pass finishes.

**So "elapsed at abort" must be stamped against send completion, not against the
POST's start**, or regimes 1 and 2 are indistinguishable in the record.

---

### What Part A establishes

1. **The onset exists as a decision and not as an event.** `vad.py:274` is the
   first voiced frame's test; it stamps, counts and publishes nothing.
   `vad.py:278` is the earliest point the gateway knows speech has begun, and it
   is in the same synchronous call stack as `turn_end.py:381`, microseconds
   earlier. **B.1 taps `vad.py:278`.**
2. **The VAD's live settings are the code defaults**, verified three
   independent ways, and task 47's "live `.env` 0.35" mechanism no longer
   exists.
3. **No row anywhere carries an onset stamp**, proven with working decode
   controls, an exhaustive text search, and a key census — and the absence is
   structural, because the turn chain begins at `speech_end`. **B.1's writer
   stamps both ends of A.1's gap.**
4. **There is a 96 ms arithmetic floor** between the first voiced frame and
   `speech_start`, from `min_speech_samples = 1600` and a 512-sample window.
5. **Two of A.2's four candidate end points are unreachable** from the session
   that owns the onset: mic-socket rows carry no `submit` and no `first_delta`,
   and `run_id` is NULL on all 2,897 of them.
6. **The run's FINAL is the right end point**, with a mandatory ceiling because a
   turn can end with no run at all.
7. **SEV has no cancel seam**, the minimal one is named, and an abort will raise
   into the same handler as a real failure unless Part B branches there.
8. **`sev_held` and `sev_aborted` must go through `_queue_row`**, because the
   store socket is one socket with no lock.
9. **An abort leaves no trace on the engine's side** — not in the log
   (`log_requests` off, with a control) and not in Prometheus (the state is
   popped before the core is told).
10. **The abort has three timing regimes**, so elapsed-at-abort must be stamped
    against send completion.

### What Part A does not establish

1. **The wall component of the onset gap is uninstrumented.** The 96 ms is
   arithmetic on two constants; the actual first-voiced-frame → `_on_vad` wall
   time on Ryan's turns has never been measured, and cannot be until B.1's
   writer exists.
2. **The 2,638 ms is unreproducible, and it is probably anchored at the onset
   rather than the first voiced frame.** `50-clip-path.md:336-338` gives it as
   *"first voiced frame → PENDING: n=29, p50 2,638 ms, min 1,123 ms, p95 7,148
   ms"* with **no query and no harness**, and `bench/50/` does not contain the
   instrument — `partF/hold.py:144` merely prints the figure as prose, and
   `partD/lib50d.py:41` queries `runs` for PENDING without stamping any
   voiced frame. **The same document calls it "the p50 onset-to-PENDING" at
   `:980`**, and since no first-voiced-frame stamp has ever existed on this box,
   the second label is almost certainly the true one. **The gate's verdict is
   unchanged either way** — it cannot fire for a turn younger than ~2.6 s, and
   the **10.2 %, 58 of 566** (`50-clip-path.md:341-342`) stands.
3. **The `final` → FINAL span on Ryan's turns is unmeasured**, and B.6's ceiling
   needs it. The mic rows that carry `final` carry no `run_id`, so the join that
   would produce it does not exist in today's rows either.
4. **The cost of a describe arriving during a turn's decode is unmeasured — and
   it is the number A.2 would have preferred to rest on.** The +155 ms points
   the other way and has been renamed to mid-decode; results 53's 1,767 / 2,540
   ms prices the voice turn's wait behind a clip's *prefill*, not a turn's
   *decode* interrupted by a clip. The arm that would settle it is named in A.2.
5. **The engine-side abort counter is not settled**, only shown live. Part D's
   baseline → known abort → second scrape is the test.
6. **A.4's line numbers for the vLLM abort path were confirmed against a local
   copy of the same lineage, not re-read out of the running container** in this
   session; the container read is `d04fd0d7`'s, and the two committed artefacts
   disagree on the engine log's line count (7,942 against 7,892).

---

### Corrections this read makes

To earlier results and to the brief that ordered Part A. Each is small; none
changes a verdict.

| # | claim as briefed | what the repo says |
|---|---|---|
| 1 | 0.35 is the code default per `turn_end.py:76-80`'s comment | The **value** at `turn_end.py:80` is 0.35; the **comment** at `:77-79` still says "code default 0.60, live `.env` 0.35" and is itself the stale artefact |
| 2 | A.3/A.4 committed at `0e48ce6d` and `16c84fd6` | `0e48ce6d` is an empty merge commit; the A.3/A.4 commit is **`d04fd0d7`** |
| 3 | mic rows carry no `first_audio` | 15 do — all session `bench19-speak`, 2026-09-13, anchored at `first_audio`, and they are exactly the 15 mic rows with no `final`. No `submit` and no `first_delta` is correct |
| 4 | driven reply socket n=860 | **1,539** driven rows since 2026-09-13; **860** is the count anchored at `attach` |
| 5 | 2,882 mic rows | **2,897** total, `run_id` NULL on all of them; 2,882 is the `final` count |
| 6 | results 52 carries `mid-prefill` at `:961` and `:1244` | Only at **`:1244`**; `grep -n` returns one line |
| 7 | results 49's correction at `:412-423` | **`:417-424`**; `:411` is the heading it amends |
| 8 | `_speech_busy` at `sev.py:1812-1823` | **`sev.py:1812-1822`** |
| 9 | the raise answers busy at `gist.py:302-306, 326-328` | **`gist.py:303-304`** and **`gist.py:324-325`**; `:328-331` is the UNSPOKEN return, not a raise |
| 10 | the tail figure at `gist.py:256-258` | **`gist.py:257`** |
| 11 | the key census is "every timestamp-shaped key on all 9,614 turn_marks rows" and returns four keys | It is over **all** gateway rows and returns **49** `(event, key)` pairs; the six on a voice turn's path are listed above, and none is an onset. The conclusion is unchanged |
| 12 | `first_clause` is 762 ms after `first_delta` on a live row | **Not sourceable** — the figure appears in no results document and no bench file. Measured instead over 864 driven rows since 2026-09-13: **p50 592.4 ms**, mean 912.4, min 0.0, max 10,946.4. The argument is strengthened, not weakened |
| 13 | engine log 7,892 lines | `bench/54/gx10-1/A/A3-A4-raw.txt` says **7,942**; `d04fd0d7`'s message says 7,892. The greps and their zero are unaffected |
| 14 | `model_gateway` double form 24,048 | **24,057** on re-run. The store is live and the query file warns of exactly this |
| 15 | env overrides at `config.py:156-163` | **`config.py:155-164`**; `min_turn_s`'s override is at `:164` |
| 16 | results 52's evidence at `:1242-1246` | **`:1241-1246`**; `:1241` opens with "**The number.**" |

---

## Part B — the build

Part B is one commit, `619c15e8`, *"task 54 Part B: the onset publisher, SEV's
hold, and SEV's abort"*, 2026-09-20T20:14:30Z: **15 files, 2,238 insertions, 6
deletions** (`git show --stat 619c15e8`). Two new modules
(`brain/src/brain/speech_onset.py`, 537 lines;
`perception/src/perception/speech_onset.py`, 311 lines), 614 lines into
`perception/src/perception/sev.py`, 182 lines into each of the two mirrored
`row_keys.py`, and the wiring: 22 lines in `brain/src/brain/app.py`, 31 in
`gateway_voice/session.py`, 76 in `gateway_voice/vad.py`, 15 in
`turn/engine.py`, 33 in `perception/tick.py`, 21 in `tests/conftest.py`.

---

### B.1 — the tap is at the VAD's own `_triggered`, and both stamps are wall clock

Part A's instruction was that `vad.py:278` — `self._triggered = True` — is the
onset's birthplace and `turn_end.py:381` is microseconds later in the same
synchronous call stack, so B.1 taps the former. **It does.** The tap is a
callback attribute, `self.on_onset = on_onset` at
`brain/src/brain/gateway_voice/vad.py:263`, set by the session at
`gateway_voice/session.py:446-447` (`vad.on_onset = self._note_onset`), and
fired at `vad.py:353-355` — `onset = self.on_onset`, then
`onset(self._run_started_wall, time.time())` — on the line *before*
`events.append(VadEvent("speech_start", now))` at `vad.py:356`. The onset is
published before `speech_start` is even queued, let alone consumed.

**The first-voiced-frame stamp is taken where Part A said nothing was taken.**
`vad.py:342`, `self._run_started_wall = time.time()`, fires when a consecutive
voiced run begins; `vad.py:284` zeroes it in `reset()` and the comment
there calls it *"the stamp line 274 has always discarded"*. The second stamp is
`time.time()` inline at `vad.py:355`. **Neither is reconstructed from the
other**, which is asserted rather than asserted-in-prose: `tests/rules/
test_speech_onset.py:333` requires `open_wall >= first_voiced_wall` off the
file on disk, and `brain/src/brain/speech_onset.py:279-282` says why — the 96 ms
is arithmetic and Part D measures the wall gap from these two numbers.

**The socket-to-VAD span is in neither stamp and has never been measured.** The
code says so itself, at `vad.py:330-341`: PCM arrives at `session.py:1244`,
`await self.stt.push(data)` at `session.py:1276` runs ahead of the VAD, the VAD
is not fed until `session.py:1291`, and *"what neither stamp contains is that
socket-to-VAD latency itself, which is a span nothing on this box has ever
measured."* Both stamps are taken at the same point of the same loop, so the
ingest latency cancels out of the **gap** and remains entirely outside it.

*A drift this part introduced into its own documentation.* Part B added 76
lines to `vad.py` above the tap, so `self._triggered = True` now sits at
**`vad.py:345`** and the onset call at `vad.py:353-355`. **Five docstrings
still name the pre-Part-B line `vad.py:278`**: `brain/speech_onset.py:5`,
`brain/speech_onset.py:274`, `perception/speech_onset.py:4`,
`perception/row_keys.py:377` and `brain/row_keys.py:505`. Nothing behavioural
turns on it; it is a one-line fix for whoever next touches those files, and it
is recorded here because a results file that repeated `:278` would be repeating
a number the build had already moved.

---

### B.2 — the channel is a file on tmpfs, and the store socket was rejected for a reason its own docstring names

The object is a flat JSON dict of eleven keys, built at
`brain/speech_onset.py:437-450` and written at `brain/speech_onset.py:452-485`:
`json.dumps` with `separators=(",", ":")`, `tempfile.mkstemp` in the **same**
directory, `os.replace`, which is atomic on one filesystem. The path is
`$XDG_RUNTIME_DIR/hexapod/speech-onset.json` (`brain/speech_onset.py:179-189`),
tmpfs, *"so the read is a page-cache hit and nothing survives a reboot that
should not"*. The reader is one `open`/`read`/`close` plus `json.loads`
(`perception/speech_onset.py:212-252`) and takes no lock the brain holds.

**What it costs, measured on this box.** `bench/54/gx10-1/B/read-cost.txt`,
2026-09-20T20:08:21Z, `/run/user/1000/hexapod-bench54B/speech-onset.json` on
tmpfs, python 3.12.14, object 198 B idle and 241 B busy, **2,000 reads per read
arm and 200 writes**:

| arm | p50 µs | p95 µs | max µs |
|---|---:|---:|---:|
| read, not busy | **6.6** | 6.9 | 22.9 |
| read, busy | **7.5** | 7.7 | 29.3 |
| read, busy + stale (PID checked) | **7.9** | 8.1 | 20.0 |
| read, no file | **3.5** | 4.1 | 8.0 |
| write (`note_onset`) | **18.9** | 20.4 | 38.4 |

The file's own comparison line: *"gist.SpeechProbe's two store-socket queries
are 0.05 ms = 50 us per check (results 52 Part D stage 1), and they are a round
trip on a socket that sev.\_queue\_row already documents as unlocked and
strictly paired."* So the read is **six to seven times cheaper than the probe
it sits beside**, and the write sits inside a 96 ms arithmetic floor.

**The store socket was not rejected on cost.** It was rejected because a second
consumer there is the interleaving fault `_queue_row`'s own docstring names,
and `perception/speech_onset.py:20-26` gives the third reason as the one that
would have bitten: *"IT IS READ FROM A SECOND THREAD. `SpeechProbe.busy()` is
called only from SEV's tick thread and mutates `reads`/`read_errors` with no
lock. The new read happens on the tick thread AND on the worker thread AND on
the onset watcher … Adding the second and third caller to `SpeechProbe` instead
would have raced its counters silently — the counts would simply have been
wrong, which is the quietest kind of broken instrument."* The lock that answers
it is `perception/speech_onset.py:201` on the reader and
`perception/sev.py:2146` on the stage's counters.

**The old gate is not replaced.** `perception/sev.py:2085-2090` still runs
`self._speech_busy()` first and still increments `skipped_speech`; the new read
is `perception/sev.py:2098`, immediately after it, and
`perception/sev.py:2091-2097` states the distinction — one asks whether a *run*
is live, which results 52 Part D stage 1 measured 2,638 ms p50 behind the first
voiced frame, the other asks whether he has *begun to speak*.

---

### B.3 — everything fails open, and the staleness rule is a conjunction

`perception/speech_onset.py:28-31`: *"Busy is a claim; not busy is the absence
of one. Every unknown here resolves to NOT BUSY: no file, an unreadable file,
an unparseable one, an unrecognised schema, a deadline already past, or a file
older than `STALE_S` whose writer PID is gone. Nothing manufactures busy."*
The seven verdicts are named constants at
`perception/speech_onset.py:104-110`, and `_verdict`
(`perception/speech_onset.py:254-289`) returns `OnsetState(True, …)` on exactly
one path, its last line.

**The staleness rule is a conjunction, at `perception/speech_onset.py:286-288`:**
the file must be older than `STALE_S` **and** `_pid_alive(pid)` must be False.
`perception/speech_onset.py:99` sets `STALE_S = 5.0`, and the reason for the
conjunction is at `:88-94` — *"Age alone would be wrong — a healthy writer
rewrites the file only when the state changes, so a busy file is expected to
sit untouched for the whole of a turn. The PID alone would be enough in the
fail-open direction, and the age term is here so that one `os.kill(pid, 0)` per
read is not on the hot path."* The comment at `:284-285` states the property
that matters: *"ASYMMETRIC BY CONSTRUCTION: old AND the writer gone reads not
busy. It can only ever turn busy into not busy."*

`_pid_alive` (`perception/speech_onset.py:166-183`) reads `PermissionError` as
**alive**, and says why in the code rather than in a review: *"Reading EPERM as
'gone' would fail OPEN, which is the safe direction here, but it would also be
wrong, and a wrong reading that happens to be safe is how a check stops
measuring anything."*

**The reason for the direction is given as the code gives it, and it is a cost
comparison, not a preference** (`perception/speech_onset.py:39-44`): *"Failing
open here means one describe lands in one of Ryan's sentences — the symptom
this task makes rarer, still caught by the old gate once the turn is 2.6 s old.
Failing closed means SEV goes silent for ever, which is `sev-detector.md` 15.9's
silent death: the ego guard 'dropped every head-tracking clip, the feed went
silent and nothing alerted — it was found by a human noticing the Happening
block was empty'."* It is the opposite of `gist.SpeechProbe`'s "unknown is not
quiet" at `gist.py:273-279`, and `perception/speech_onset.py:33-37` states the
inversion and its reason: that probe's unknown is a store socket that will not
answer, which usually means the brain is down; this one's unknown is a file
that is not there, which is what a box with the feature switched off looks like.

The writer fails open too, from the other side: `_write_locked`
(`brain/speech_onset.py:479-483`) catches every exception, counts
`write_errors`, records `last_error`, and logs a warning — *"IT NEVER RAISES.
This runs inside `SileroVad.feed`, between the frame and `speech_start`; an
`ENOSPC` on tmpfs must cost a describe gate, not the robot's hearing"*
(`brain/speech_onset.py:458-460`).

---

### B.4 — the ceiling is 30 s, and its second term is honest about what it is not

`CEILING_S = 30.0` at `brain/speech_onset.py:133`, under 37 lines of comment
(`:96-132`) that are the honesty. **30.0 = 12.0 + 18.0**, where 12.0 is
`TURN_MAX_SPEECH_S` at `turn_end.py:92`, a real cap on the speech half, and the
18.0 is stated in the negative first: *"18.0 is NOT the `final` -> FINAL span.
It is the p95 of `total_ms` over the 889 FINAL `runs` rows since 2026-09-13
(18,254 ms; p50 4,547, p99 39,159, max 76,679), which is a DIFFERENT quantity
— whole-run duration, `submit` to FINAL — standing in for one nobody has
measured."* The query is carried with it at `brain/speech_onset.py:118-121`,
read-only against `~/.local/share/hexapod/hexapod.db` on 2026-09-20.

**The case the ceiling guards has zero rows ever.** `brain/speech_onset.py:128`
carries the count with its query: `SELECT COUNT(*) FROM ledger WHERE json LIKE
'%turn_null_run%';` → **0**. So on this box the ceiling has never been the thing
that cleared the state, and `brain/speech_onset.py:123-132` says what it costs
in both directions: nothing at all on a turn that produces a run, because the
terminal clears first; up to 30 s of describes only in the `turn_null_run` case;
and on the one run in twenty that outlives it (p99 39 s) the state clears early
and a describe may go out during a long answer's tail — *"which is the fail-open
direction, and the direction every other decision in this file takes as well."*

**The ceiling is enforced on the read side and nowhere else.**
`ONSET_DEADLINE_WALL` goes into the object at `brain/speech_onset.py:447` and
the reader compares it against its own clock at
`perception/speech_onset.py:282-283`, where a *missing* deadline on a busy
object is treated as malformed and not honoured. `OnsetWriter.expire()`
(`brain/speech_onset.py:363-378`) carries the untested-rule sentence this repo
asks for: *"NOTHING CALLS THIS TODAY and that is deliberate, recorded here
rather than left to be discovered."*

**The end point is a setting and not a tuning knob.**
`brain/speech_onset.py:167-170` defines `END_FINAL = "final"` and
`END_FIRST_DELTA`, `BRAIN_SPEECH_ONSET_END` selects between them, and
`:143-166` restates A.2's position — the default rests on the cost of a
describe landing in a turn's decode being **unmeasured**, `first_delta` would
be better if that cost is small, and the knob exists so Part D can price the
earlier end point without a code change. *"It is NOT a tuning knob to be turned
because clips are being dropped."* An unrecognised value warns and falls back
(`brain/speech_onset.py:222-226`).

The binding that makes "the run's terminal" mean the *right* run is at
`brain/speech_onset.py:298-361`: the state binds to the first **PENDING** row
after the onset, in the same session, with a trigger in `VOICE_TRIGGERS =
{"voice", "web"}` (`brain/speech_onset.py:176`), and only that run's terminal
clears it. The reason PENDING makes "after the onset" free is at `:310-314` —
`_append_run_row(run, PENDING)` is the first statement of `_drive`, and a run
already in flight emits STREAMING and terminal rows, never a second PENDING.
The tap is a single line, `speech_onset.writer().note_run_state(...)` at
`brain/src/brain/turn/engine.py:4570-4572`, immediately above the `runs` append.

---

### B.5 — the abort: a socket published under a lock, a third thread, and a token that makes the raise attributable

Part A named the minimal cancel seam. Part B built exactly that.
`TierAClient.__init__` now publishes the connection:
`perception/sev.py:1368-1370` hold `self._abort_lock`, `self._conn` and
`self._token`; `complete()` assigns them at `perception/sev.py:1455-1457` and
clears them in the `finally` at `:1478-1481`. `abort()`
(`perception/sev.py:1381-1427`) reads `conn.sock` under the lock and calls
`sock.shutdown(socketlib.SHUT_RDWR)` at `perception/sev.py:1422`. The docstring
at `:1383-1387` gives the reason for `shutdown` over `close`: this runs on a
different thread from the one inside `getresponse()`, and *"`close()` would drop
the file descriptor under the reader and the next `open` could hand the number
back out, while `shutdown` leaves the descriptor alive and makes the read
return."* It is the primitive `bench/50/gx10-1/partC/abortC5.py:174-183` already
used on this box.

**The watcher is a new third thread.** `perception/sev.py:1806-1810` starts it
as `perception-sev-onset`, daemon, only when the reader is enabled;
`perception/sev.py:1793-1798` records that until now this stage had exactly two
threads. `ONSET_WATCH_S = 0.05` at `perception/sev.py:467`, with a floor of
0.005 s applied at `perception/sev.py:1777`. `_watch`
(`perception/sev.py:2259-2309`) blocks on an Event when nothing is in flight and
reads nothing at all while SEV is idle; `perception/sev.py:455-468` says why not
the tick thread — 15 Hz is 66.7 ms of period before the tick's own jitter, and
the tick already counts `overruns`. The abort's latency is therefore *"one
period plus one read — 50 ms + ~9 us measured"*.

**The token is what makes the raise attributable**, and it is the single most
important line in the build. `complete()` stamps a fresh `token = object()` per
call (`perception/sev.py:1454`); `abort()` copies it into `_aborted_token`;
the `except` at `perception/sev.py:1473-1477` compares them and raises
`DescribeAborted` (`perception/sev.py:1328`) only when they match. The comment
at `:1468-1473` states what it prevents: *"an aborted `complete()` raises an
ordinary socket error, indistinguishable by type from a dead engine; without
this every abort would reach `_do`'s `except`, count `calls_failed` and trip the
fault surface."* The worker's branch is `perception/sev.py:2496-2513`, which
does not touch `calls_failed`, does not set `last_error`, does not reach the
`"call_failed"` drop, and does not append to `c.call_ms` — *"that series is what
a DESCRIBE costs, and an aborted call is a different population"*.

**`aborts_unattributed` turns "the branch never fires" into a number.**
`perception/sev.py:1616-1617` defines it and says so; it is incremented at
`perception/sev.py:2520`, in the ordinary `except`, only when the watcher had
already stored an onset on the flight — the race where the socket error beats
the token.

**The regimes are named against send completion.** `complete()` takes an
`on_sent` callback fired the instant the body is out
(`perception/sev.py:1445-1446`), and `perception/sev.py:1434-1438` gives the
reason: *"Timed from the POST's start those first two are the same number."*
`_aborted` (`perception/sev.py:2205-2256`) computes `elapsed_since_send_ms`
against it, labels `pre_send` / `admission` / `post_admission`
(`perception/sev.py:487-489`), and carries both the label and the raw elapsed
**and** a `regime_rule` string on the row. `ADMISSION_S = 0.09` at
`perception/sev.py:503` is *"a LABEL on a row rather than a decision the code
takes — nothing branches on it"*, so Part D can reclassify from the same row.

---

### B.6 — both new row kinds go through `_queue_row`, never `_append_row`

`SEV_HELD = "sev_held"` and `SEV_ABORTED = "sev_aborted"` at
`perception/row_keys.py:278-279`. `_hold` writes through `self._queue_row(row)`
at `perception/sev.py:2203` and `_aborted` at `perception/sev.py:2257`;
`_queue_row` is `perception/sev.py:2711` and `_append_row` is
`perception/sev.py:2724`. The docstring at `perception/sev.py:2172-2180` states
that this is not a style preference and repeats A.3's reason verbatim: the
store socket is one socket with no lock and a strict request/reply pairing, and
the assembly hold runs on the tick thread while the pre-send hold runs on the
worker's.

The two hold points are distinguished on the row by `where`
(`HOLD_AT_ASSEMBLE` / `HOLD_AT_SEND`, `perception/sev.py:508-509`) because they
cost different things: `perception/sev.py:1607` — *"`held_assemble` is a clip
never encoded; `held_send` is one encoded and thrown away."* Read point one is
`perception/sev.py:2098`, immediately after the old gate; read point two is
`perception/sev.py:2473`, **after** `clip_messages(clip.mp4)` at
`perception/sev.py:2472`, and `perception/sev.py:2466-2471` says why it is
there and not earlier — `clip_messages` base64s the whole mp4, *"and a gate read
before that is a gate read several milliseconds early."*

---

### B.7 — the suite is kept off the live state file, and Part C runs the whole tree by design

`tests/conftest.py:32-48` points both `BRAIN_SPEECH_ONSET_PATH` and
`PERCEPTION_SEV_ONSET_PATH` at a fresh `tempfile.mkdtemp(prefix="hexapod-onset-")`
for the run, unless `HEXAPOD_TEST_ONSET_LIVE_PATH` is set. **Without it a
whole-tree run on this box would have written the robot's live state file**, and
since perception's stage reads that file on every clip, a suite that published
a busy object would have held or aborted the robot's real describes. Part C runs
the whole tree by design, so the redirect is not a precaution against a
hypothetical: it is the thing that made Part C safe to run at all. The same
reasoning is in `brain/speech_onset.py:515-518` — *"'the live session is never a
bench' applies to a file as much as to a turn."* Both guards are themselves
tested, and both were seen to fail (C.1, mutants M17 and M18).

---

## Part C — the tests

Sources: `tests/rules/test_speech_onset.py` (843 lines),
`tests/rules/test_sev_speech_onset.py` (999 lines), and
`bench/54/gx10-1/C/` — `seen-to-fail.md`, `mutants.txt` (292 lines),
`mutants54.py`, `run-mutants.sh`, `regimes.txt`, `run-stamps.txt`.

---

### C.1 — 43 tests, 27 mutants, every one seen red

The two files define **43 test functions**; one is parametrised over two abort
regimes (`test_sev_speech_onset.py:561-564`), so pytest collects **44 items**,
and every count in `mutants.txt` and `seen-to-fail.md` is against those 44.
**25 code mutants (M1–M16, M19–M25) and 2 environment mutants (M17, M18)**, and
**every one of them was seen to turn at least one assertion red** — the per-mutant
failure lines are in `bench/54/gx10-1/C/mutants.txt` and the table is
`bench/54/gx10-1/C/seen-to-fail.md`. The control, run after the appendix, reads
**44 passed in 1.42s**.

`seen-to-fail.md` states the assumption it exists to discharge: *"This project
produced six checks that could not fail in one day. The assumption here was that
Part C's were the seventh… **Both test files were green on their first run
against fresh Part B code, which is itself a reason for suspicion and not a
result.**"*

**The mutants are applied by a pytest plugin that patches already-imported
module objects** (`bench/54/gx10-1/C/mutants54.py`, 254 lines, driven from
`pytest_configure`). It never edits a file, and `seen-to-fail.md` gives the
reason as CLAUDE.md's: **the brain's unit runs `uv run brain` from this working
tree, so a mutation sitting in `brain/` or `perception/` for the length of a run
is a window in which a restart would publish it.** `git status --porcelain`
stayed at three untracked paths throughout. The invocation is recorded:

    PYTHONPATH=bench/54/gx10-1/C uv run --with opencv-python-headless==5.0.0.93 \
        pytest -p mutants54 --mutant=M4 tests/rules/test_sev_speech_onset.py

The tree did not move under the measurement: `f7c56956` for sweeps 1–5 and the
whole-tree run, `fbe1037f` for the appendix, and `git diff --stat
f7c56956..fbe1037f` is 14 files, all under `bench/54/gx10-1/slow-turns/*` and
`docs/HANDOFF-PLANNING-SESSION.md` — **no `brain/`, no `perception/`, no
`tests/`**.

---

### C.2 — the sequences hold earlier results as tests rather than as quotations

**Sequence 2 holds results 52's 2,638 ms as a test.**
`test_the_old_speech_probe_reads_not_busy_at_that_same_instant`
(`tests/rules/test_speech_onset.py:344-366`) drives audio up the real
`VoiceSession.on_binary`, then reads **both** channels off the **same store at
the same instant**: a real `gist.SpeechProbe` answers `busy is False` with
`probe.read_errors == 0` asserted as the premise, and the new reader answers
`busy is True`. The docstring states it plainly: *"results 52 Part D stage 1's
'cannot fire for any turn younger than ~2.6 s', held as a test rather than
quoted. Both readings are taken from the same store at the same instant, so the
difference is the channel and nothing else."* Its sibling at
`tests/rules/test_speech_onset.py:290-341` asserts `store.query("runs") == []`
as the premise — the channel answers busy with **no run row of any kind**.

**Sequence 6 tests the conjunction in all three directions**, at
`tests/rules/test_speech_onset.py:646-706`: a stale file from a dead PID reads
not busy (`:662`), **an old file whose writer is still alive reads busy**
(`:676`), and a fresh file from a dead PID reads busy (`:695`). M1 (conjunction
broken to a disjunction) and M2 (PID check inverted) each redden the middle one
with the message *"an old file with a LIVE writer is still busy"*; M3 (age term
removed) reddens the third with *"a fresh file is busy whatever the PID says"*.

Sequence 5's end point is covered in both directions —
`test_the_state_clears_at_the_runs_terminal_and_not_before` and
`test_the_first_delta_end_point_clears_at_streaming_instead` — and the binding
is tested three ways (a run already streaming when he speaks, a non-voice
trigger, a run in another session), all five of which M8 reddens at once.

---

### C.3 — the abort's absences are asserted, with a control that can fail

`test_the_abort_never_counts_a_failure_and_never_sets_last_error`
(`tests/rules/test_sev_speech_onset.py:533`) asserts **`calls_failed == 0`,
`last_error is None` and `aborts_unattributed == 0`** on a real abort. An
absence asserted alone is the check-that-cannot-fail shape, so the suite carries
the control that makes each zero meaningful:

* **A real HTTP 503 is still a failure.**
  `test_a_real_engine_failure_is_still_a_failure`
  (`tests/rules/test_sev_speech_onset.py:656`) drives a stand-in engine that
  returns 503 and requires `calls_failed` to move and a `call_failed` row to be
  written — so the zero above had somewhere to go.
* **An unattributable raise is counted rather than reasoned about.**
  `test_an_unattributable_raise_is_counted_rather_than_reasoned_about`
  (`tests/rules/test_sev_speech_onset.py:596`) is the case `seen-to-fail.md`
  found first with M4's patch, where the stage read `aborted=0 calls_failed=1
  aborts_unattributed=1 last_error='RemoteDisconnected: Remote end closed
  connection without response'` and wrote a `sev_dropped/call_failed` row. It is
  now a test of its own rather than only a probe.
* **A socket error with no abort is not a `DescribeAborted`**
  (`tests/rules/test_sev_speech_onset.py:783`), which is M25's target — *"every
  raise attributed as an abort … a dead engine reads as a successful
  cancellation"*, 3 failed.

**The regimes are labels over numbers, and the numbers are in
`bench/54/gx10-1/C/regimes.txt`** (2026-09-20T20:32:39Z): the immediate arm
aborted **15.949 ms** after send completion and the delayed arm **366.409 ms**,
against `ADMISSION_S` = 90.0 ms — margins of 5.6× below and 4.1× above, with
`calls_failed` 0, `aborts_unattributed` 0 and `client_aborts` 1 on both rows.
`seen-to-fail.md` reports the pair across two runs as *"5.1 and 15.9 ms"* and
*"367.6 and 366.4 ms"*, so the two arms are not a timing coin-flip. **Regime 1,
`pre_send`, is reached only at the client level** — by a body larger than the
socket buffers against a server that will not read
(`test_an_abort_before_the_body_is_out_never_fires_on_sent`,
`tests/rules/test_sev_speech_onset.py:746`) — and the stage-level harness cannot
reach it with a real clip.

---

### C.4 — one assertion was found unable to fail, and it was the suite's own

This is the section that earns the rest. **`test_the_switch_off_sends_the_clip_a_
busy_state_would_have_held` passed under M11**, the mutant that forces
perception's reader enabled. It should have gone red.

The reason, from `seen-to-fail.md`: `SevStage(onset_enabled=False)` builds
`OnsetReader(enabled=False)` **with no path** (`perception/sev.py:1784`), so the
reader resolves `default_state_path()` — which under `tests/conftest.py` is the
run's tmp redirect, **not the file the test had just written a busy state into**.
That stage read not-busy whether the switch was on or off, so "the clip was sent
with the switch off" was true for a reason that had nothing to do with the
switch. `seen-to-fail.md` files it by family: *"It is the `pcm_sec`/`pcm_seconds`
family with a path instead of a key."*

The fix hands the stage `onset=OnsetReader(state_path, enabled=False)` with
`assert stage.onset.path == state_path` above it, **so the premise is asserted
rather than assumed**, and splits the constructor claim into its own test. After
the fix, M11 reddens **all three** switch-off tests
(`bench/54/gx10-1/C/mutants.txt`, "M11 re-run, the three switch-off tests, after
the fix": `3 failed, 20 deselected`). The same weakness was in
`test_the_switch_off_builds_no_watcher_and_reads_nothing` and was fixed the same
way.

**This is some evidence that the mutants were working. It is NOT evidence that
Part B is right.** What the episode establishes is that the mutation sweep could
find a dead assertion in the suite that ran it; what it says about the code under
test is nothing at all. A suite that catches its own blind spot has demonstrated
a property of the suite.

---

### C.5 — the whole tree, twice

`bench/54/gx10-1/C/run-stamps.txt` exists because another agent was measuring
Ryan's turn latency on this box while Part C ran, and its header says so: *"this
session's CPU is part of what it sees. Without start/end stamps, 'slower because
the brain restarted' and 'slower because a suite was running' are
indistinguishable in its table; with them it is a join."* Lines it could not
stamp at the time are marked `RECON` and the file states that a reconstruction
is not a record.

**Run one**, 2026-09-20T20:54:12Z → 20:57:55Z, immediately after Part C:
`uv run python tools/row_keys_lint.py && uv run pytest`, summary line read at
the end stamp —

    5749 passed, 22 skipped, 1 xfailed, 182 warnings in 221.93s (0:03:41), rc=0

against **5,715 passed, 12 skipped, 1 xfailed** at `f7c56956` before Part C.

**Run two**, 2026-09-20T21:12:04Z → 21:15:51Z, the Part D pre-publish run, and
it is **the second read of the same counts** rather than a quotation of the
first. The handoff for the publish records it as `5,749 / 22 / 1`
(`docs/HANDOFF-PLANNING-SESSION.md`, entry 2026-09-20 21:22Z).

The file also records what it stopped doing: `quiet-from 2026-09-20T20:58:31Z`,
after which every run is single-file and sub-second, each stamped, ending
`stop 2026-09-20T21:02:20Z  Part C done; NO further runs from this session until
the planning session opens the gate`. The final green check at 21:02:20Z reads
**44 passed (overlay), 34 passed 10 skipped (bare venv); live state file ABSENT**.

---

### C.6 — what Part C found wrong in Part B, and none of it is behavioural

**Three, from `seen-to-fail.md` and the code, plus two citation drifts this read
adds.**

**(1) The `ONSET_ENV` docstring is wrong in two clauses.**
`perception/sev.py:444-449` says that with `PERCEPTION_SEV_ONSET=0` *"no reader
is built … the two read points are not taken."* Both clauses are false.
`perception/sev.py:1784` builds `OnsetReader(enabled=False)` — a reader **is**
built — and `perception/sev.py:2098` and `:2473` call `_onset_read()`
unconditionally, so **both read points are taken**. `_onset_read`
(`perception/sev.py:2144-2147`) increments `onset_reads` before it looks at the
verdict, and a disabled reader returns `OnsetState(False, NOT_BUSY_OFF)` at
`perception/speech_onset.py:213-214`. **The consequence for a reader of the
health surface: `onset_reads` is non-zero with the feature switched off, and is
therefore not evidence that the channel is live.** The behaviour is correct —
nothing can read busy with the switch off, which is what
`test_the_switch_off_builds_no_watcher_and_reads_nothing` asserts after C.4's
fix — but the docstring describes a different implementation from the one
shipped.

**(2) `aborts_missed` conflates a correctly attributed abort with a missed one.**
`TierAClient.abort()` returns `False` on three different outcomes: no connection
and no token at all (`perception/sev.py:1406-1408`, which is the genuine miss and
counts `self.aborts_missed`); **a connection that exists but has not dialled,
where the token IS set and the call WILL be attributed correctly**
(`perception/sev.py:1410-1418`); and an `OSError` from `shutdown` on a socket the
peer already closed (`perception/sev.py:1423-1426`). The watcher counts
`self.counters.aborts_missed += 1` on any `False`
(`perception/sev.py:2306-2307`), so the second case inflates a fault-shaped
counter for an abort that worked. The number is 0 everywhere it has been read
(Part C's `regimes.txt`, Part D.3's twenty trials, the robot's own
`tick_summary`), so nothing has yet been miscounted; the definition is what is
wrong.

**(3) The two new row kinds have no `*_WRITES` surface.**
`perception/row_keys.py:28-34` describes the contract — *"`*_WRITES`: every key
the writer actually produces"*, held by `tests/rules/test_row_keys.py`, and
`perception/row_keys.py:902-918` lists the six round-trip pairs. `SEV_HELD` and
`SEV_ABORTED` (`perception/row_keys.py:278-279`) are in the event-name set at
`:292` but **have no `SEV_HELD_WRITES` and no `SEV_ABORTED_WRITES`**, so they are
in no pair. A field renamed on a `sev_held` row is therefore caught by the tests
of Part C — which assert the row's keys directly at
`tests/rules/test_sev_speech_onset.py:373` and `:434` — and **not** by the lint
that Part D's ledger queries lean on. This is the gap the `*_WRITES` mechanism
exists to close, left open for the two newest row kinds.

**(4) `vad.py:350` quotes a write cost the bench does not measure.** The comment
says *"the measured cost of the write is 22.6 us p50 on tmpfs
(`bench/54/gx10-1/B/read-cost.txt`)"*; that file's line 15 reads **18.9 µs p50**,
20.4 p95, 38.4 max. Both sit far inside the 96 ms floor the sentence is making
its point about, so nothing turns on it, but the number in the comment is not
the number in the artefact it cites.

**(5) `perception/sev.py:480` cites the wrong results file.** It attributes
*"`with_cancellation` is not armed until the body is parsed"* to **results 52
A.4**; results 52 has no A.4. The finding is **results 54 A.4** (above), which
itself cites `52-clip-path-after-part-h.md:960`. The same file gets it right ten
lines up at `perception/sev.py:473` and again at `:497`, `:1392` and `:1434`.

---

## Part D — the publish and the reads

---

### D.1 — the publish

**The gate and the tree were read in the same call as the restart**, which is
this repo's rule for a publish taken while an agent may be writing: last turn
**2026-09-20T21:01:39.952Z**, orphans **0 against a control of 124**, tree clean
at **`351548d3`**. The pre-publish whole tree is C.5's second run, 21:12:04Z →
21:15:51Z, **5,749 passed / 22 skipped / 1 xfailed**. (Source for this
subsection: `docs/HANDOFF-PLANNING-SESSION.md`, entry **2026-09-20 21:22Z**;
there is no separate `bench/54/gx10-1/D/` directory.)

**`make units-install` was not a no-op, and the check that says so was a filter
and not a reading.** `perception.service` differed from the installed unit by a
**comment-only 2026-09-17 block — zero non-comment lines** — and was installed.
The distinction matters because this repo's rule is that the unit file is part of
the publish and that a diff is read rather than assumed either way; here the
diff was non-empty and the *substance* was empty, and those were separated by
filtering the diff rather than by a human eye over it.

**The restart, measured.** Perception and brain restarted
**21:20:30.706 → 21:20:33.274Z, 2.57 s**. The brain's `/health` answered **200 at
21:20:34Z**. **The robot's socket closed with `close 1012 service restart` and
reopened at 21:20:34.846Z — 3.8 s**; the whole outage was **3.5 s**, because
nothing reloaded a checkpoint.

**The state file now exists where it did not before.**
`/run/user/1000/hexapod/speech-onset.json`, **200 B, mode 600, `busy` false,
`seq` 0**. The brain's health carried `enabled: true`, `ceiling_s: 30.0`,
`end_point: final`, `writes: 1`, `write_errors: 0`, `last_write_us: 96.7` — one
write, no errors, and it is the `writer_start` object of
`brain/speech_onset.py:251-270`, so **"the writer is up and quiet" and "there is
no writer at all" are two readings and not one.**

**The recorded PID is the brain's python child, 215897, and not `uv run`'s
wrapper, 215888.** This is not bookkeeping: **the staleness rule keys on it**
(`perception/speech_onset.py:287`, `_pid_alive(pid)`). Had the writer recorded
the wrapper, a crashed python under a live `uv` would satisfy `os.kill(pid, 0)`
for ever, the conjunction at `perception/speech_onset.py:286-288` could never
complete, and a busy state left behind by the crash would be honoured until its
30 s deadline on every read. The writer takes `os.getpid()` inside its own
process at `brain/speech_onset.py:228`, which is why it is right.

---

### D.2 — the abort counter: an aborted request leaves no trace in the finished-request surface, and one free counter that does

Raw: `bench/54/gx10-1/D-abort/` — `counters.txt`, `metrics-before.txt`,
`metrics-after.txt`, `logs-window.txt`, `D-raw.json`, `abortD.py`. The shape is
A.4's test exactly: **baseline scrape 21:25:36.242Z → a known abort at
21:25:38.318Z → second scrape 21:25:46.326Z**, on container `qwen38-flash`,
clip `off054-f8.mp4` as **pixels** (`video_url` base64 mp4, no `video_embeds`),
HTTP 200, 2,296 prompt tokens, 3 completion tokens. The abort was
`socket.shutdown(SHUT_RDWR)` fired **2.073 s after send completion and 0.099 s
after the first content delta, with three content deltas in hand** — that is,
unambiguously *after* a first token, which is the case the free counter below
can see.

**The answer:**

    request_success_total{finished_reason="stop"      }   1439.0 -> 1441.0
    request_success_total{finished_reason="length"    }    162.0 -> 162.0
    request_success_total{finished_reason="abort"     }      0.0 -> 0.0
    request_success_total{finished_reason="error"     }      0.0 -> 0.0
    request_success_total{finished_reason="repetition"}      0.0 -> 0.0

**`abort` stayed at 0.0 for an abort the engine demonstrably performed**, and
the engine's own occupancy poll proves it performed it: `(off_s, running,
waiting)` went `[1.212, 2.0, 0.0]` → `[2.19, 1.0, 0.0]`, so **the engine dropped
the request 114 ms after the shutdown**. `stop` moved by 2 in the same window,
so the metric was live. **A.4's code read is now confirmed by measurement, and
the whole finished-request surface skips an aborted request** — not just the
`abort` label:

| counter | before | after | delta | level |
|---|---:|---:|---:|---|
| `vllm:prompt_tokens_total` | 8,713,571 | 8,720,459 | **+6,888 = 3 × 2,296** | iteration |
| `vllm:request_prompt_tokens_sum` | 8,520,704 | 8,525,296 | **+4,592 = 2 × 2,296** | finished |
| `vllm:generation_tokens_total` | 41,208 | 41,282 | **+74** | iteration |
| `vllm:request_generation_tokens_sum` | 40,921 | 40,992 | **+71** | finished |
| `vllm:request_success_total` (all) | 1,439 | 1,441 | +2 | finished |
| `vllm:request_queue_time_seconds_count` | 1,601 | 1,603 | +2 | finished |
| `vllm:request_prefill_time_seconds_count` | 1,601 | 1,603 | +2 | finished |
| `vllm:mm_cache_queries_total` | 1,213 | 1,216 | +3 | — |

**The iteration counters separate the aborted request from the two that finished,
exactly.** Three requests prefilled 2,296 tokens each and only two were
accounted; `generation_tokens_total − request_generation_tokens_sum = 74 − 71 =
3`, which is precisely the aborted request's three tokens. Its clip reached
multimodal preprocessing (`mm_cache_queries` +3) and its prefill was paid for.
It simply never became a finished request.

**Nothing was logged, with the control that makes the zero mean something.**
Over the container's whole **11,549-line** log, `"Added request"` is **0**,
`"Aborted request"` is 0, and case-insensitive `"abort"` is 0. `"Added request"`
would appear once per request if `log_requests` were on, so its zero is what
establishes that the feature is off rather than that nothing happened.

**And the trap for anyone who tries to count aborts from the access log:** the
uvicorn line for the aborted connection `172.17.0.1:59908` reads
`POST /v1/chat/completions HTTP/1.1" 200 OK` at **21:25:39.776Z**
(`bench/54/gx10-1/D-abort/logs-window.txt`) — **1.46 s after the abort, and
indistinguishable from a completed request.**

**The free counter, and its blind spot.**
`time_to_first_token_seconds_count − request_queue_time_seconds_count` is a
TTFT observation that never reached the finished-request accounting. Read with
the engine **idle (`running=0, waiting=0`) at all three scrapes**, so it is not
an in-flight artefact:

    1613 - 1601 = 12   before
    1616 - 1603 = 13   after   (this abort, +1, permanent)
    1634 - 1621 = 13   at 21:27:3xZ, after 18 further requests

**The gap moved by exactly one and then held through eighteen requests.** So it
is a real counter of post-first-token aborts, it needs no argv change, and it
says that **twelve such aborts had already happened on this container since
2026-09-20T10:27:25Z and nobody recorded them**, with the `abort` series reading
0.0 throughout. It is a **lower bound**, and it is **blind to every abort that
lands before a first token** — which D.3 then demonstrates is the case the
feature actually produces.

The engine was unharmed: `status=running`, `RestartCount=0`, `StartedAt`
unchanged, `OOMKilled=false`, `GET /v1/models` 200.

---

### D.3 — the collision arm, with the prediction registered before any request left

Read `bench/54/gx10-1/D3/D3-READ.md` in full; it is fuller than this summary and
carries the per-trial table, the provenance notes and the open item. Window
**2026-09-20T21:43:34Z → 21:49:35Z** (three invocations of `collide54.py`),
engine `qwen38-flash` at `127.0.0.1:18300`, container `StartedAt
2026-09-20T10:27:25Z`, `RestartCount 0` before and after, brain and perception
active throughout, and **no turn of Ryan's in the window** — `select count(*)
from runs where ts >= '2026-09-20T21:40:00Z'` → 0, same for `turns` (read
21:52:43Z).

**The prediction was written into `collide54.py`'s `PREDICTION` constant and
printed at the head of every run before any request left.** The hold arm was
registered as "clear air (F.3's 511.5 ms)" and the abort arm's worst as "about
the first chunk's time", unmeasured.

| | ABORT | HOLD | F.3 pixels (2026-09-20 11:31Z) |
|---|---:|---:|---:|
| **worst probe delay** | **1,328.4 ms** | **527.2 ms** | **2,539.8 ms** |
| median | 1,306.2 | **509.8** | 1,767.0 |
| best | 1,269.7 | 495.3 | 1,677.6 |
| n kept | 6 | 9 | 6 |

Clear air on this box today, the probe alone: **median 501.6 ms, n=4 kept of 9**
(495.9, 501.4, 501.8, 518.6), **9.9 ms from F.3's 511.5 ms** — which is what
makes the two days' arms comparable at all.

**THE HEADLINE OF THE WHOLE TASK IS IN THESE TWO LINES.**

* **The hold arm clears Ryan's one-second bound on every row.** Worst 527.2 ms
  is **472.8 ms under** it.
* **The abort arm misses it on every row.** Best is **+269.7 ms over**, worst
  **+328.4 ms over**. Six of six.

Against F.3's pixel arm the abort saves **1,211.4 ms, 47.7 %** worst-against-worst
and **460.8 ms, 26.1 %** median-against-median. **So the abort halves the damage
and does not reach the bound**, and a describe already in its first chunk still
costs the turn **804.6 ms over clear air** (1,306.2 − 501.6).

**The first chunk is 1,086 ms by two routes that agree to 8 ms**, neither of
them a stopwatch on the chunk itself: by difference of arms, F.3's 1,767.0 minus
this arm's 1,306.2 = 460.8 ms for the second chunk, which against F.2's 1,547.2
ms total pixel prefill leaves **1,086.4 ms**; by token share, the prefill splits
1,600 + 696 at block size 800 and 696/2,296 × 1,547.2 = **469.1 ms** for the
second chunk, 8.3 ms from the measured 460.8, leaving **1,078.4 ms**. **The
confidence is split and stated as such**: *high* that the abort saves the second
chunk and not the first (two routes agree, the six kept rows span 58.7 ms, every
detector clean), *moderate* on 1,086 ms as an absolute duration (a difference of
medians taken ten hours apart with two different harnesses), *low* on any finer
decomposition.

**The arithmetic that closes the arm.** `first_chunk + clear_air − lead =
1086.4 + 501.6 − 300 = 1288.0 ms`, which sits **18.2 ms from the measured
median and 40.4 ms from the measured worst**. So the worst case is **the first
chunk plus the turn's own clear-air path**, not the chunk alone — the term the
registration did not have.

**The keep rule was registered before the run and five trials were dropped on a
detector, none on its value.** Four abort trials and one hold trial went; three
of the abort drops and the hold drop are the same event, **the live SEV sending
a describe of its own inside the window** (`mm_cache_queries` 2 on an abort row,
1 on a hold row), and the fourth (off020) failed three detectors at once — the
`_count` deltas read `2,2,2` with `ptc_excess` 15,200, F.2's row-4 signature
exactly. The dropped values were 1102.6, 1311.4, 1279.5, 770.0 and 493.5 and
**they do not point one way**, which is what a contamination signature should
look like.

**The hold arm's witness is stronger than "the client did not raise":**
`mm_cache_queries == 0` on every kept hold row means **the describe never
reached multimodal preprocessing**. On every kept abort row `mm_cache_queries ==
1`, `mm_cache_hits == 0` and `ptc_excess == 0`, so the clip was cold on Tier A by
the ledger **and** by the engine's own counters.

**The abort rows are SEV's own `_aborted()` output**, the live method bound into
the bench: `regime post_admission` on 6 of 6 kept rows and on all 10 sent,
`elapsed_since_send_ms` 301.860–305.4 with one at 352.293, `onset_to_read_ms`
1.179–4.027 on five of six with **one at 50.924 ms — one watcher period, the
worst case the design predicts**, and per trial `aborted 1`, `aborts_missed 0`,
`calls_failed 0`, `aborts_unattributed 0`.

**The free counter did not move, and that is the finding.**
`time_to_first_token_seconds_count − request_queue_time_seconds_count` read
**13 before and 13 after every one of the twenty trials**, and 13 either side of
the preflight. **Ten aborts, zero of them visible to D.2's free counter** — every
one landed in the first chunk, before any token existed. **So on the robot that
counter will undercount exactly the aborts this feature produces**, and SEV's own
`sev_aborted` row is the only record there is.

**The behaviour fired on the robot for the first time.** The bench's onsets went
into the live `/run/user/1000/hexapod/speech-onset.json`, so the **robot's** SEV
read them too. Its ledger for the window carries **12 `sev_held`** (all
`where=assemble`, `onset.busy` true, reason `speech`) and **4 `sev_aborted`**
(3 `post_admission` at 503.2, 754.9 and 1361.0 ms since send; 1 `admission` at
50.4 ms), and the newest `tick_summary` at 21:52:34.767Z reads `sev_held 12,
sev_aborted 4, held_assemble 12, held_send 0, clips_dropped 4,
dropped_speech_abort 4, calls_failed 0, aborts_missed 0, aborts_unattributed 0,
onset_reads 602, onset_busy 16, onset_errors 0, onset_watch_reads 16300`.
**Sixteen of the robot's own clips were dropped, none failed, none
unattributed, and no turn of Ryan's was in the window.** Event loss is the
accepted cost; a turn is not, and none was spent.

*The one latency figure on that row that must not be read as the channel's:*
`onset_to_read_ms_p50 768.1, max 3062.8` on the robot's `tick_summary` is
measured from **the bench's** onset stamp, which stood in for wall stamps a real
VAD would set milliseconds earlier. **The channel's own latency is the bench
SEV's 1.2–4.0 ms above.**

**One harness bug is stated rather than hidden.**
`collide54.py --rerun=52,60,68` rebound `OUT` after the clear-air baseline
block, so the re-run's baseline dumps truncated the first run's twelve rows in
`D3-raw.json` at about 21:55Z. The bug is fixed in the committed harness with
the incident in the comment; the overwritten file is kept under the name
`D3-raw-OVERWRITTEN-see-FIRST-RUN-READBACK.json` so no reader mistakes it for
the first run; **and `FIRST-RUN-READBACK.md` opens by saying it is a readback
and not a record** — its lines were printed by a reader of the file while the
file still held the first run and are quoted from the session transcript, not
reconstructed. The surviving primary artefact is `D3-run.log`, the harness's own
stdout, which carries every headline and every detector.

**Ten cold clips were spent on Tier A** (offsets 4, 12, 20, 28, 36, 44, 52, 60,
68, 76), each **marked SPENT in `bench/53/clip-ledger.md` before its POST left**,
by the harness, in the same motion as the send. **Offsets 84 and 92 remain
unspent.** The hold arm spent nothing: it re-used the clip its paired abort trial
had already spent, so a defect in the hold path could not burn a cold one. The
preflight ran the whole mechanism once on `off054`, already spent, before any
cold clip was touched. The harness was amended once mid-arm at 21:52Z — `mget()`
and `brain_turns()` moved to before the busy state is cleared — with the
amendment in the docstring and **the twelve earlier rows kept as they were
measured**.

#### The reading that does not fit F.3's mechanism

F.3 concluded that the priority-0 turn **waits** for the describe's prefill to
end. On these rows **the probe is never queued**: its own `request_queue_time`
delta is **0.005–0.030 ms**. What rises instead is the probe's own
`request_prefill_time`, from **449–474 ms** on hold rows to **722–762 ms** on
abort rows. Both are the probe's alone, which D.2 is what licenses: an aborted
request contributes nothing to any finished-request counter, and the `_count`
deltas of exactly 1 confirm it per row.

**So of the 804.6 ms the colliding turn pays over clear air, about 280 ms
appears inside the engine as the probe's own lengthened prefill, and the
remaining ~525 ms is before the engine's queue stamp** — the API server's own
path, which this arm does not decompose. It is an **open item**, and the first
place to look is the one F.3 named: **`renderers/base.py:90`'s single-worker
`ThreadPoolExecutor`**, which the clip's decode and preprocess run on.

---

### D.4 — what Part D does NOT establish

This subsection is the reason the rest can be read as narrowly as it should be.

**(a) The gateway's onset tap is unproven. Nothing in Part D has exercised
`vad.py`.** Read live at **2026-09-20T22:06:14Z** off the brain's `/health`:

    /voice/speech_onset  {"enabled": true, "busy": false, "seq": 0, "pid": 215897,
                          "reason": "writer_start", "onsets": 0, "writes": 1,
                          "write_errors": 0, "last_write_us": 96.7,
                          "cleared_terminal": 0, "cleared_first_delta": 0,
                          "cleared_ceiling": 0, "gap_ms": null,
                          "ceiling_s": 30.0, "end_point": "final"}
    /voice/vad_per_turn  {"events": 0, "turns": 0, "per_turn": null,
                          "recent_turns": 0, "pending": 0, "kinds": {}, "reasons": {}}

**`onsets: 0`, `seq: 0`, `reason: writer_start`, and the VAD has seen zero
events since the restart.** The writer has written exactly once, and that write
is `start()`'s opening object.

**Ryan has not spoken since before the publish.** Read at
2026-09-20T22:07:05Z against `~/.local/share/hexapod/hexapod.db` (read-only):
`select ts,role,session_id from turns where ts>='2026-09-20T21:00:00Z' order by
ts` returns eight rows, the last three of Ryan's being user/assistant pairs in
session `reachy` ending **21:01:30.268Z**, his final user row at
**21:01:25.570Z**, and the only later pair being the inner voice's,
`reachy-iv` at 21:02:28.195 → 21:02:36.909Z. `runs` agrees: the last `reachy`
FINAL is 21:01:30.330Z. **Every one of these precedes the publish at
21:20:30.706Z.**

**D.3's arm has the bench standing in for the writer.** It proves the reader,
the hold, the abort, the state machine and the row shapes — on the bench's SEV
and on the robot's. **It proves nothing whatever about `vad.py`'s tap**, because
no audio reached a VAD in the window. **The first proof is Ryan's next real
turn**, and until then `gap_ms` stays `None` — which is also the first and only
measurement of A.1's wall gap, the quantity Part A established has never
existed.

*A second fact the live read adds, and it belongs here rather than in D.3:* the
state file on disk at 22:06:04Z is **no longer the gateway's**. It reads
`seq: 4, pid: 266036, reason: "run_terminal", session_id: "bench-54-d3"`, mtime
21:49 — the bench's last object, left behind when D.3 finished. The object is
`busy: false`, so it holds nothing off, and the gateway's writer will overwrite
it whole at his next onset. But **the file and the writer's own snapshot now
disagree on `seq` and `pid` (4/266036 on disk against 0/215897 in health)**, and
a reader who takes the file as the gateway's record would be wrong until that
next onset.

**(b) The read on his turns has not happened.** The per-turn quantities the task
asks for — the onset-to-read latency on real speech, the wall gap between the
first voiced frame and the VAD's open, how many of his turns hold a clip, how
many abort one — all need turns taken **with the feature live**, and there have
been none.

**(c) The engine-side log flag was not taken separately.**
`--enable-log-requests` **rides task 55's engine swap** rather than a separate
recreate, since the engine is being replaced anyway. Until then D.2's free
counter is the only engine-side instrument, and D.3 shows it is blind to the
aborts this feature produces.

**(d) Three discrepancies between the artefacts and the reads above, none of
which changes a verdict.** The publish's gate line records the last turn as
**21:01:39.952Z**; that stamp is a **`gateway|turn_marks` row** (confirmed by a
read-only ledger query at 22:07:18Z), written after Ryan's last turn's TTS, and
not a `turns` row. `D3-READ.md` records the last turn as **21:02:36.909Z**; that
is the **inner voice's** assistant row in session `reachy-iv`, not Ryan's. **His
own last turn is 21:01:25.570Z.** All three readings precede the publish, so
D.4(a) stands on any of them — but they are three different surfaces quoted as
one quantity, which is the group-by-identity rule in miniature.

---

## What task 54 establishes, and what it does not

**Establishes.**

**The headline: not sending the clip reaches Ryan's one-second bound, and
aborting one in flight halves the damage and does not.** The hold arm's worst
row is 527.2 ms, **472.8 ms under** the bound, on 9 of 9 kept rows. The abort
arm's best row is **+269.7 ms over** it and its worst **+328.4 ms over**, on 6
of 6 — while still saving **1,211.4 ms, 47.7 %** against F.3's pixel worst case.
The lever closes the bound only where the clip **has not yet been sent**; once a
describe is in its first chunk, the turn pays about **800 ms over clear air**
whatever SEV does.

1. **The onset is published, at the VAD's own `_triggered`, with both stamps
   wall clock** (`vad.py:342` and `:355`, fired at `:353-355` before
   `speech_start` is queued). The socket-to-VAD span is in neither stamp and has
   never been measured.
2. **The channel is a file on tmpfs and it is six to seven times cheaper than
   the probe beside it**: 6.6–7.9 µs p50 to read, 18.9 µs to write, against
   `SpeechProbe`'s 50 µs round trip — and the store socket was rejected because
   a second consumer there is the interleaving fault its own docstring names.
3. **Everything fails open, and the staleness rule is a conjunction** — stale
   **and** the PID gone — so it can only ever turn busy into not-busy. The
   reason is a cost comparison stated in the code: failing closed is
   `sev-detector.md` 15.9's silent death, failing open is one describe inside
   one sentence.
4. **The ceiling is 30 s and its second term is named as a stand-in**: 12 s of
   `TURN_MAX_SPEECH_S` plus 18 s that is the p95 of whole-run `total_ms` over
   889 FINAL rows, standing in for a `final`→FINAL span nobody has measured. The
   case it guards, `turn_null_run`, has zero rows ever.
5. **The abort is attributable, and it is measured.** A published socket, a
   third thread at 50 ms, a per-call token, and `aborts_unattributed` to make
   "the branch never fires" a number. Across Part C's regimes arm, D.3's twenty
   trials and the robot's own stage, `calls_failed`, `aborts_missed` and
   `aborts_unattributed` are all **0**.
6. **43 tests and 27 mutants, every mutant seen red**, applied by a plugin that
   patches imported module objects because an edit under `brain/` is a live
   change on this box. Whole tree **5,749 / 22 / 1**, read twice.
7. **An aborted request leaves no trace in the engine's finished-request surface
   at all** — measured, not only read: `abort` 0.0 → 0.0 while iteration
   counters account for the request exactly (+6,888 = 3 × 2,296 against +4,592 =
   2 × 2,296; 74 − 71 = 3). Nothing is logged, with `"Added request"` 0 over
   11,549 lines as the control, **and the access log says `200 OK` 1.46 s after
   the abort.**
8. **One free engine-side counter exists and its blind spot is known.**
   `ttft_count − queue_time_count` moved 12 → 13 on a post-first-token abort and
   held through eighteen requests, disclosing **twelve historical aborts nobody
   recorded** — and it stayed at 13 across all ten of D.3's aborts, because every
   one landed before a first token.
9. **The behaviour fired on the robot**: 12 held, 4 aborted, 0 failed, 0
   unattributed, sixteen of its own clips dropped, no turn of Ryan's in the
   window.
10. **The publish is verified as a publish**: 3.5 s of outage, `/health` 200 in
    4 s, the socket back in 3.8 s, the state file present, and the recorded PID
    the brain's python child rather than `uv run`'s wrapper — which is the value
    the staleness rule keys on.

**Does not establish.**

1. **The gateway's tap is unproven.** `onsets: 0`, `seq: 0`,
   `reason: writer_start`, `vad_per_turn {"events": 0, "turns": 0}` at
   2026-09-20T22:06:14Z, and Ryan's last turn was 21:01:25.570Z, before the
   publish. D.3's arm had the bench standing in for the writer. **The first
   proof is his next real turn.**
2. **A.1's wall gap is still unmeasured.** `gap_ms` is `None` and stays `None`
   until that turn.
3. **The read on his turns has not happened**, and every per-turn quantity the
   task asks for waits on it.
4. **The first chunk's 1,086 ms is derived, not stopwatched** — two routes 8 ms
   apart, across two harnesses ten hours apart, anchored on a clear air that
   agrees to 9.9 ms.
5. **~525 ms of the colliding turn's 805 ms penalty is unexplained.** It is
   before the engine's queue stamp, the probe is never queued, and
   `renderers/base.py:90` is named as the first place to look.
6. **Whether four frames halve the residual is untested.** The first chunk's
   token count goes 1,600 → 800, but this arm prices the chunk, not the halving.
7. **What a describe landing in a turn's *decode* costs is still unmeasured** —
   the arm A.2 named, and the one the `first_delta` end point would need before
   the knob at `BRAIN_SPEECH_ONSET_END` should be turned.
8. **`--enable-log-requests` is not live**; it rides task 55's swap.
