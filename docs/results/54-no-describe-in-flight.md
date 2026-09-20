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
