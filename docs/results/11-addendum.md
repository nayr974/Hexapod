# Task 11 addendum: the abort, the cue, and the queued turn's trace

**What.** Three code items the planning peer sent after reading task 11's
Part F (`docs/results/11-brain-slice-2.md`), implemented with tests, plus one
live check against the running Tier A engine.

1. **`first_clause_hold`, correctly sized.** Request 1 now *ends at the first
   clause* — the streaming request is aborted on the delta that completes the
   boundary — instead of decoding a whole 40-token burst and cutting the
   clause out of it afterwards.
2. **`SAY: STAY_SILENT` spoken aloud.** The structural-silence classifier now
   recognises the persona's own decline, in every form the model has been seen
   to write it, before anything reaches the cutter.
3. **A queued turn's gate trace.** A promoted turn's `runs.gate` keeps the
   gates' trace and gains an `admission:queued` token, instead of the trace
   being overwritten with a bare `queued`.

**Why.** All three are Part F findings. (1) is its own measurement's verdict:
"The mode did not hold decode; it just split every reply into two full-prefix
requests. If the idea is to be retried, the lever is the size of request 1, not
the wait." (2) and (3) are items 1 and 2 of "Everything else the arms turned
up", neither of which was fixed there because fixing them mid-measurement would
have invalidated the comparison.

**Commands.** Every number below came from one of these:

```
uv run python bench/11/addendum/abort_probe.py --runs 1 --max-tokens 60   # 01-abort-probe.txt
uv run python bench/11/addendum/abort_probe.py --runs 2 --max-tokens 120  # 02-abort-probe-two-runs.txt
uv run pytest tests/rules/test_decode_pacing.py tests/rules/test_gates.py \
              tests/rules/test_run_engine.py -q
make lint
make test
sqlite3 bench/11/partF/runs/*/store-snapshot.sqlite \
    "select hex(text) from turns where run_id='re94a637bd4ae'"
```

**Versions** (`bench/11/addendum/00-versions.txt`, 14:07:45Z):

| | |
|---|---|
| git HEAD | `11bb1f8be726a1c86d7aa69cae1a0bac4f7add62` (task 11, committed) |
| kernel | 6.17.0-1032-nvidia |
| NVIDIA driver | 580.173.02 |
| uv / python | 0.12.9 / 3.12.14 |
| Tier A | vLLM **0.28.0**, `unsloth/Qwen3.8-27B-NVFP4`, unit `tier-a-vllm`, `MainPID=2306`, up since 05:51:50Z, `max_model_len` 65536 |
| units | `brain`, `tier-a-vllm`, `tier-b-vllm`, `stt-nemo-speech`, `tts-qwen3-vc` all **active**, none restarted |

**Time.** 2026-09-06, 13:53–14:25 UTC, on `gx10-1`.

**What was not touched.** No unit was restarted or reloaded — `brain.service`
is still the 13:27:42Z process Part F left running, and the four engine units
still hold the PIDs Part F recorded. Nothing was deployed to the Pi, nothing
was committed or pushed, `~/.config/hexapod/brain.env` was not read, and the
live store was not written. The three aborted probe requests are the only
traffic this pass put on Tier A.

**One thing this pass touched under `bench/` and put back.** Reading Part F's
`store-snapshot.sqlite` files for item 2's exact bytes opened them read-write,
which checkpointed and then removed the committed `-wal` / `-shm` sidecars.
The `.sqlite` files themselves came back byte-identical (git reported no
modification to them); the four sidecars were restored with `git checkout --`,
and `git status` over `bench/11/partF/` is clean. A reader who wants those
bytes should copy the file first, or open it with `file:...?mode=ro`.

`make test` also left one more of the untracked startup-align records Part F
noted, `bench/08/live/20260906T141048Z/` (three text files). That is what the
suite has always done; nothing was deleted.

---

## Item 1 — `first_clause_hold`, correctly sized

### What changed

`brain/src/brain/turn/engine.py`, `_stream_first_clause_hold` and
`_one_request`. Request 1 is issued with `BRAIN_PACING_BURST_TOKENS` as a
**ceiling** it is not expected to reach, and `_one_request` — with
`stop_at_first_clause=True` — feeds every delta to `pacing.cut_at_first_clause`
as it arrives. The first delta that completes a clause boundary breaks the
`async for` and closes the iterator:

```python
                if emitted:
                    parts.append(emitted)
                    if stop_at_first_clause:
                        text += emitted
                        if cut_at_first_clause(text)[0]:
                            aborted = True
                            break
            if aborted:
                with contextlib.suppress(Exception):
                    await stream.aclose()
```

`ModelGateway.stream_turn` says what that does: "close the iterator (`aclose`,
or leave the `async for`) and the HTTP stream is aborted". A closed `httpx`
stream is a disconnected client, and a disconnected client is how vLLM is told
to stop generating. It is the same mechanism `RunEngine.abort` uses for
`chat.abort`, used deliberately; the `aclose` is outside the `async for`, so
nothing is suspended inside the generator and the `RuntimeError: aclose():
asynchronous generator is already running` that `abort` documents cannot
happen.

The boundary test is the speaker's own, imported and not restated —
`ClauseCutter._first_boundary` through `cut_at_first_clause`: a sentence end
anywhere, a clause mark only after `FIRST_CUT_MIN_WORDS` = 8 words. Applied
incrementally it has one property worth stating, because it is visible in
every number below: a mark counts as a boundary only once a character
**follows** it (so `3.` and `e.g.` do not cut), which means the abort fires on
the delta *after* the one carrying the mark, and whatever else that delta
carried rides along into the emitted text. On the wire that is one to three
tokens.

Then the hold is unchanged (`_await_first_clause_hold`,
`BRAIN_FIRST_CLAUSE_HOLD_MAX_S`, releases `audio_sent` | `cap` |
`no_session`), and then exactly one continuation from the emitted text via
`continue_final_message`, unpaced, to the end of the reply cap.

**The fallback**, `BRAIN_FIRST_CLAUSE_ABORT=0` (`PacingConfig.hold_abort`):
no abort, request 1 at `BRAIN_FIRST_CLAUSE_REQUEST1_TOKENS` = **16** with the
existing post-hoc cut. That is Part F's shape at a size that cannot outlast the
TTS. It is a knob rather than a code branch to be re-enabled by hand, so an
unclean abort on some future engine build can be turned off without turning
the mode off with it.

Two consequences of the abort, both recorded rather than hidden:

* **Request 1 is not priced.** `stream_options.include_usage` puts the usage
  block in the LAST chunk, so a request cut off at the clause never delivers
  one. `first_clause_tokens` becomes the `len(text) // 3` estimate, the turn's
  `prompt_tokens` / `cached_tokens` on the `runs` row price request 2 only, and
  `prompt_tokens_per_burst` opens with a `0`. This changes what a
  `first_clause_hold` row means and is stated in `_record_pacing`'s docstring
  as well as here.
* **The gateway's own `ledger` row for request 1 carries
  `error: "GeneratorExit"`**, exactly as it does for a `chat.abort`, because
  that is what a client close looks like from inside `stream_turn`. A query
  over `ledger` errors on a `first_clause_hold` arm must exclude it; the
  `decode_pacing` row's `abort_used` is what tells the two apart.

`done` also had to stop meaning what it meant: `produced < take` is "the model
stopped" only when nothing cut the request off, so an aborted request 1 is
never mistaken for a short reply.

### The ledger row

`abort_used` and `request1_max_tokens` join the mode's existing fields, and
nothing was renamed, so task 10's queries over `paced` rows and Part F's over
`first_clause_hold` rows both still read:

```json
{"event": "decode_pacing", "mode": "first_clause_hold", "requests": 2,
 "bursts": 2, "first_clause_chars": 48, "first_clause_tokens": 18,
 "abort_used": true, "request1_max_tokens": 40,
 "hold_s": 2.41, "hold_release": "audio_sent", "hold_max_s": 4.0,
 "prompt_tokens_per_burst": [0, 16205], "continuation_prompt_tokens": 16205,
 "burst_tokens": 40, "buffer_s": 6.0, "chars_per_s": 15.0, "wait_s": 2.41,
 "prompt_tokens": ..., "cached_tokens": ..., "completion_tokens": ...}
```

`request1_max_tokens` is the ceiling request 1 was issued with (40 with the
abort, 16 without); `first_clause_tokens` is what it actually decoded. The two
together say whether the clause or the ceiling ended the request, and
`abort_used` says which mechanism did.

### The live check: is the abort clean?

The one thing no double can answer. `bench/11/addendum/abort_probe.py` does
what the engine does — one streaming request through the brain's own
`ModelGateway`, aborted with `aclose()` on `cut_at_first_clause`, `/metrics`
polled until `vllm:num_requests_running` is 0, then one `continue_final_message`
continuation immediately — and prints everything, including every line
`tier-a-vllm.log` gained while it ran. It touches no unit, writes nothing to
the store, and reads no env file (Tier A takes no key on this box).

**Three aborts, three continuations, all clean.**
`bench/11/addendum/01-abort-probe.txt` (14:06:50Z, one probe at `max_tokens`
60) and `02-abort-probe-two-runs.txt` (14:07Z, two probes at 120):

| probe | ceiling | TTFT | aborted at | decoded | the clause | continuation TTFT | continuation |
|---|---|---|---|---|---|---|---|
| 1 | 60 | 0.121 s | **1.041 s** | 37 chars | 36 chars | 0.127 s | 49 chars, 14 tokens |
| 2 | 120 | 0.126 s | **0.494 s** | 16 chars | 13 chars | 0.122 s | 90 chars, 23 tokens |
| 3 | 120 | 0.189 s | **0.738 s** | 27 chars | 24 chars | 0.144 s | 93 chars, 24 tokens |

* **The engine stopped.** `num_requests_running` and `num_requests_waiting`
  were `0` on the first poll after every abort (the poll is 0.5 s), where a
  120-token generation at this box's 6–12 tok/s would still have been decoding
  ten seconds later. Nothing was left running, and the counters were `0` again
  after each continuation.
* **`tier-a-vllm.log` gained nothing but access lines.** 7 lines in the first
  run, 13 in the second; **0** matching `ERROR|Traceback|Exception|CRITICAL`,
  and **0** mentioning "abort" at all. The aborted POST is logged
  `"POST /v1/chat/completions HTTP/1.1" 200 OK` like any other — vLLM 0.28.0
  does not log a disconnect at this level, which is why the `/metrics` check is
  the evidence and the log is the corroboration.
* **The continuation did not stall**, and it continued *mid-word* correctly:
  request 1 stopped at `'Hey Ryan, I see it’s still glowing. I'` and request 2
  answered `'’ll dim it for you now so you can enjoy the calm.'`.

**So the fallback was not taken.** `BRAIN_FIRST_CLAUSE_ABORT` ships at `1`.

One number the probes give away for free, on a tiny prompt rather than the
robot's 15,680-token one: request 1 now ends **0.5–1.0 s** after it is issued
where Part F's 40-token burst took about 6 s. Whether that buys the hold
anything on the robot is the measurement agent's question, not this pass's.

### Tests

`tests/rules/test_decode_pacing.py` section 9, rewritten for the new
behaviour — 10 tests where there were 7, all offline, `ManualClock`, real
SQLite store, scripted gateway:

* **request 1 ends at the first clause, and the engine is cut off** — the
  whole mode in one turn. The double now records what each request actually
  got down the wire (`sent`) and whether it reached the end of its script
  (`completed`), because "the engine stopped early" is only assertable from
  the producer's side; the test asserts `completed[0] is False`, the decoded
  text is the boundary-completing prefix and nothing more, the stream was
  closed, the hold ran on the clock, exactly one continuation carried that
  text with `continue_final_message`, the Pi saw one reply in order, and the
  row reads `abort_used: true`, `request1_max_tokens: 40`,
  `prompt_tokens_per_burst: [0, 1001]` and a `first_clause_tokens` that is the
  estimate.
* **the abort respects the eight-word floor** — an opening comma at word two
  is not the end of request 1: nine words and the mark are, which is the whole
  reason the boundary is decided in the brain and not with a `stop` string.
* **the fallback** — `hold_abort=False`: request 1 at 16, `completed[0] is
  True`, nothing aborted, the post-hoc cut, both requests priced,
  `abort_used: false`.
* the hold released by **`audio_sent`** (test 1), by the **`cap`** (no audio
  ever), and by **`no_session`** (the hook vanishes between the dispatch check
  and the wait) — with `abort_used` asserted on the cap path too.
* **no speaker at all** is still the continuous path, one request at the full
  cap, nothing aborted, and no `decode_pacing` row.
* **a reply that ends inside request 1** — no boundary, the model stops:
  one request, no abort, no hold.
* **the cutter deadlock** (task 10's) — an opening with no mark in it, the
  real `ClauseCutter` behind the speaker: nothing to abort at, the hold's
  flush request is what releases it.
* **the knobs** — the mode and cap as before, plus a new test for
  `BRAIN_FIRST_CLAUSE_ABORT` (every falsy spelling), for
  `BRAIN_FIRST_CLAUSE_REQUEST1_TOKENS` (default, junk, clamp) and for
  `PacingConfig.request1_max_tokens` being the ceiling in one mode and the
  whole of request 1 in the other.

### Files

`brain/src/brain/turn/pacing.py` (`hold_abort`, `hold_request1_tokens`,
`request1_max_tokens`, `DEFAULT_HOLD_ABORT`, `DEFAULT_HOLD_REQUEST1_TOKENS`,
`_flag_bool`, and the module docstring's account of the mode),
`brain/src/brain/turn/engine.py` (`_stream_first_clause_hold`, `_one_request`,
`_record_pacing`), `brain/src/brain/turn/turns.py` (`Run.abort_used`,
`Run.request1_max_tokens`), `deploy/brain.env.example` (the mode's description
rewritten, `BRAIN_FIRST_CLAUSE_ABORT=1` and
`BRAIN_FIRST_CLAUSE_REQUEST1_TOKENS=16` added with the reason each exists),
`tests/rules/test_decode_pacing.py`, `bench/11/addendum/abort_probe.py`.

---

## Item 2 — `SAY: STAY_SILENT` spoken aloud

### The bytes

Part F, both arms: the input "Went to sleep." produced the reply
`SAY: STAY_SILENT`, the run ended `FINAL` rather than `SILENT`, and the Pi's
`turn_marks` row for `re94a637bd4ae` carries `first_audio` and 2.32 s of PCM.
The robot said it out loud. Read off the arms' own snapshots rather than
retyped:

```
$ sqlite3 bench/11/partF/runs/continuous/store-snapshot.sqlite \
    "select hex(text) from turns where run_id='re94a637bd4ae'"
5341593A20535441595F53494C454E54
```

16 bytes, `SAY: STAY_SILENT`, **no tag, no newline, no trailing space**.
`r1a3d65c9ecaf` in arm 2 is byte-identical. The same snapshots hold two more
forms worth catching: `rfc78c09d1ace` wrote the cue inside backticks
(`` `SAY: STAY_SILENT` ``), and `r07e8308c94c9` wrote `SAY: [EMOTION:thinking]
Yeah…` — a cue in front of *real speech*, which must not be swallowed.

### What changed

`brain/src/brain/turn/gates.py`, `strip_lead` and `classify_head`.

* **`strip_lead` peels leading pieces in a loop**, not once: an action tag,
  the `SAY:` cue, or the quoting/emphasis the model wraps a bare token in.
  So `[EMOTION:sad] SAY: STAY_SILENT` and `SAY: [EMOTION:sad] STAY_SILENT`
  both strip to the sentinel.
* **`classify_head` folds case and ignores trailing punctuation**, because
  `contains_sentinel` — the decision one method later, in `flush` — has been
  case-insensitive since it was carried. A classifier stricter than the test it
  feeds is a classifier that speaks the token aloud.
* **A head that has not finished arriving is `maybe`, not prose.** This is the
  actual failure: the first delta was `SAY`, `classify_head` said "no" on
  sight, and `SilenceHold` released the whole reply to the cutter before the
  colon had even arrived. `S`, `SA`, `SAY`, `SAY:` are now all still on their
  way to the cue, and `[EMOTI` is still on its way to a tag.

The cue is spelled the way `emotion_tags.SAY_PREFIX_RE` spells it (`SAY`, any
horizontal space, a colon), matched case-insensitively here and not there —
the speaker's stripper decides what is *spoken*, where a false positive eats a
word; this classifier decides what is *held*, where a false negative is the
token read aloud. A test asserts the two agree on the live bytes, so they
cannot drift apart again.

The released bytes are unchanged: only the classification moved. A reply that
diverges is still emitted verbatim, cue and all, and the cue is stripped for
the speaker where it always was (`parse_reply`, which also records it as a
stripped cue).

**The 512-char fail-open still applies, and is tested**: `feed` checks the cap
independently of the verdict, so the two new ways to be a `maybe` cannot
buffer a turn. `SAY: ` followed by 507 characters of prose flushes as speech.

### Tests

`tests/rules/test_gates.py`, section 7, +6 test functions and +20 rows on the
head-classification table:

* the table gains the live bytes (as `LIVE_SILENCE`, decoded from the hex
  above), the cue with a tag in either order, the quoted form, the form with a
  full stop, the lower-case form, every partial head on the way to the cue
  (`S`, `SA`, `SAY`, `SAY: `, `SAY: STAY_SI`), an unclosed tag — and the prose
  that must **not** be swallowed: `Say, that is a good question`, `Sam is at
  the door`, `SAY: Hey Ryan!`, `Stay right there`;
* **the live case end to end** — one run through `RunEngine` with the deltas
  split `SAY` / `:` / ` STAY` / `_SILENT`, which is the split that broke it:
  zero `assistant_delta` frames, one `silent` terminal with reason
  `structural-silence`, and `""` persisted as the assistant turn;
* **every form holds the head** — the live bytes, bare, bracketed, quoted and
  full-stopped, each streamed four characters at a time, i.e. with deltas
  smaller than the cue;
* **the negative** — a reply that opens `Say, that is a good question` streams
  whole, in order, and ends `FINAL`;
* **the classifier is no stricter than the test it feeds** — `classify_head`
  and `contains_sentinel` agree on the live bytes in three casings;
* **the cue is the one the speaker strips** — `parse_reply(LIVE_SILENCE,
  head=True)` records `["SAY:"]` and returns the sentinel, and `strip_lead`
  returns the same thing;
* **the fail-open still bounds the new maybes**.

### Files

`brain/src/brain/turn/gates.py` (the module docstring's "Structural silence"
paragraph, which claimed the cue was deliberately not carried, is corrected in
place), `tests/rules/test_gates.py`.

---

## Item 3 — the gate trace survives a queued turn

### What changed

Part F: "A queued turn loses its gate trace from `runs.gate`" — `submit` runs
the gates and writes their `ledger` row, then `_promote_locked` started the
promoted run with `GateDecision.admitted("queued")`, which overwrote the
column. Three of arm 1's ten turns and one of arm 2's read a bare `queued`.

**The gate decision is now carried, not recomputed and not discarded.**
`_Session` gained `queued_decision`, filled wherever the queue slot is filled
(the plain queue, the coalesce — the incoming turn's ids win a coalesce, so its
trace does too — and the re-queue after an age-cap drop), cleared wherever the
slot is emptied. `_promote_locked` passes it through `gate.mark_queued`, which
appends one token:

```
presence:daemon-stale rest:awake floor:solo admission:queued
```

**Why the token and not a column.** The brief said to prefer a new column
*if `runs.gate` is a JSON trace*. It is not: `schema.sql` declares
`gate TEXT`, and `GateStack._early_wake` writes `" ".join(trace)` — a
space-joined list of `name:verdict` tokens. So the queue state is one more
token of the same grammar, which needs no migration, keeps every existing
`gate LIKE 'presence:%'` query working, and does not put a fifth writer on the
live store's schema. (The column route was costed: `runs` has no
`ADD COLUMN IF NOT EXISTS` in SQLite, and migration `0002` set the rule that a
migration editing `schema.sql` must also be correct against a database that
already has the new shape — so it would have meant a full `runs` rebuild, as
`0002` did for `turns`, on the live store, numbered `0005` because `0003` is
permanently unusable there. That is a large change for a token.) `SCHEMA_VERSION`
is therefore untouched and `tests/contract/test_store.py` needed no edit;
`docs/contracts/store.md` gains a subsection stating the column's grammar and
the marker, next to the migration-numbering rule.

`mark_queued(None)` still returns the bare marker, so a slot filled by some
future caller with no decision to hand on still records that the turn waited.
The decision's `frames` are deliberately not carried: they were emitted at
`submit`, and a promotion must not re-push a rest stir.

### Tests

`tests/rules/test_run_engine.py`, +3:

* **a promoted turn keeps its gate trace and says it queued** — a gate double
  that answers with a different trace per turn, one turn running and one
  queued: the running turn's `runs` rows are unchanged, the promoted turn's
  carry `presence:daemon-stale rest:awake floor:solo admission:queued`, the
  marker is its own token, and the bare `queued` that used to overwrite the
  column appears nowhere;
* **a coalesced turn carries the last gate decision**, and every turn was
  gated whether it queued or not;
* **`mark_queued` with nothing to carry** still marks, admits, and drops the
  frames.

### Files

`brain/src/brain/turn/gate.py` (`QUEUED_MARKER`, `mark_queued`),
`brain/src/brain/turn/engine.py` (`_Session.queued_decision`, `submit`,
`_drop_by_age_cap`, `_promote_locked`), `brain/src/brain/turn/__init__.py`
(both exported), `docs/contracts/store.md`,
`tests/rules/test_run_engine.py`.

---

## The tree after this pass

`make lint`: **clean** (`bench/11/addendum/03-make-lint.txt`).

`make test`: **718 passed** in 25.27 s (`bench/11/addendum/04-make-test.txt`,
14:10:31Z), against the **685** Part F recorded — +33 collected cases from +12
test functions and the parametrised tables they carry (`test_decode_pacing.py`
48, `test_gates.py` 158, `test_run_engine.py` 36). One run, nothing else
running beside it (`pgrep -a pytest` empty first).

### What is NOT verified

* **Nothing here has run on the robot.** No brain restart, no live turn, no
  voice socket, no `first_clause_hold` arm. In particular: what the abort does
  to first audio, to underruns, and to `hold_s` — the numbers Part F's decision
  rule needs — are unmeasured. `BRAIN_DECODE_PACING` is still `off` in
  `~/.config/hexapod/brain.env`, which is what Part F set it to, and the running
  brain is still Part F's 13:27:42Z process, which does not contain any of this
  code.
* **The abort was checked against a tiny prompt, not the robot's.** The three
  probes ran on a ~60-token prompt with `cached_tokens: 0`. The abort's
  interaction with a 15,680-token cached prefix — whether the aborted request's
  blocks stay in the prefix cache for the continuation that follows it — is not
  measured here; the continuation's own `cached_tokens` on a real turn is where
  that shows.
* **The `GeneratorExit` ledger row is by design and unpriced.** Every aborted
  request 1 writes a `model_gateway` ledger row with `error: "GeneratorExit"`.
  Nothing downstream was changed to filter it; a Part-F-style arm summary would
  count those as errors unless it excludes them.
* **Item 2 is fixed at the classifier, not at the prompt.** The model is still
  being told to write `SAY: STAY_SILENT` (`prompts/AGENTS.md:175`) on turns
  where the `SAY:` grammar is not otherwise used, and it also writes the cue in
  front of real speech. Only the silence path is fixed.
* **Item 3's marker is untested against a real `GateStack` trace on a real
  queued turn** — the engine test uses a gate double, because provoking a
  queued turn through the real stack needs a run that is already streaming.
  The trace's shape is the same one `tests/rules/test_turn_integration.py`
  asserts on an admitted turn.

---

## Measurement

Written by the addendum measurement agent, **2026-09-06 14:12–14:36 UTC**, on
`gx10-1`, against the deployed robot at `10.0.0.43` with both of its sockets
attached. Raw output, scripts, per-arm stores, GPU and `/metrics` samples and
logs are under **`bench/11/addendum/`**; read `SUMMARY.md` first, then each
arm's `NOTES.md` and `arm-summary.md`. This is Part F's procedure repeated on
the addendum code, with Part F's own scripts reused unchanged
(`set_knob_and_restart.sh`, `fixture_keepalive.sh`, `one_turn.py`,
`arm_summary.py`), the same ten inputs, the same harness and the same per-arm
layout. Only `brain.service` was restarted, three times, one per arm plus the
final one that makes the running process match the knob recorded here. The four
engine units were never touched; nothing was committed, pushed or deployed.

### The box, before anything

`bench/11/addendum/10-before-versions.txt` (14:14:07Z) and
`11-box-pre-restart.txt`.

```
$ git rev-parse HEAD          -> 11bb1f8be726a1c86d7aa69cae1a0bac4f7add62
$ git status --short | wc -l  -> 14   (this addendum, uncommitted)
$ uname -r                    -> 6.17.0-1032-nvidia
$ nvidia-smi driver / CUDA    -> 580.173.02 / 13.0
$ uv --version / python -V    -> 0.12.9 / 3.12.14
$ curl :8000/version          -> {"version":"0.28.0"}
$ curl :8000/v1/models        -> tier-a = unsloth/Qwen3.8-27B-NVFP4, max_model_len 65536
$ systemctl --user is-active brain stt-nemo-speech tier-a-vllm tier-b-vllm tts-qwen3-vc
  active active active active active
```

Engine uptimes, unchanged for the whole of this pass and identical to Part F's:
`tier-a-vllm` since 05:51:50Z (`MainPID=2306`), `tier-b-vllm` 05:54:53Z,
`stt-nemo-speech` 05:57:07Z, `tts-qwen3-vc` 09:10:23Z. The brain that was
running was **Part F's 13:27:42Z process** (`MainPID=559439`) — the
pre-addendum code — with `BRAIN_DECODE_PACING=off`, `/health`
`prefix_warm {prompt 15967, cached 15680, ms 335}`, `prefix_tokens` 15,680,
`schema_version` 4, gates all `shadow`, recall available, `store_socket` null.
`ledger` was at id 560, `runs` at 317.

### The commands

```
bash bench/11/partF/set_knob_and_restart.sh <off|first_clause_hold>
bash bench/11/addendum/box_snapshot.sh "<heading>"                        > <arm>/box-before.txt
uv run python bench/11/partD/fixture_rows.py --store ~/.local/share/hexapod/hexapod.db
bash bench/11/partF/fixture_keepalive.sh <arm>/fixture-keepalive.log 120  # by PID
bash bench/05/gpu_sample.sh 2400 <arm>/gpu.csv                            # by PID
bash bench/11/addendum/metrics_sample.sh 2400 <arm>/vllm-metrics.csv      # by PID, arm 2
uv run python bench/10/mic_feed.py --drive-speak 0 --out <arm> \
    --label addendum-<arm> --turn-timeout 420 --driven-grace 240
bash bench/11/addendum/probes.sh <arm> <arm-label>
uv run python bench/10/pi_summary.py --chain <arm>/chain.json --ssh pollen@10.0.0.43 \
    --journal-out <arm>/pi-journal.txt --out <arm>/measure.md --label addendum-<arm> \
    --until "@$(date +%s)"
python3 bench/10/runs/arm_table.py <arm>/store-snapshot.sqlite <arm>/run_ids.txt
python3 bench/11/partF/arm_summary.py <arm>
python3 bench/11/addendum/pacing_rows.py <arm>          # the new decode_pacing fields
python3 bench/11/addendum/verify_items.py <arm>         # items 2 and 3, per arm
python3 bench/10/runs/addendum/ledger_audit.py <arm>/store-snapshot.sqlite <arm>/run_ids.txt \
    --ledger-baseline N --runs-baseline N --since ...
python3 bench/11/addendum/decide.py runs/continuous runs/first_clause_hold
make lint ; make test
```

### The two restarts, and what the startup log says

`logs/01-restart-continuous.txt` / `02-startup-continuous.txt` and
`logs/03-restart-first-clause-hold.txt` / `04-startup-first-clause-hold.txt`.
The knob was rewritten on its own anchor line both times; the file stayed 97
lines, mode 600, owner `ryan`, and no other line of it was read or printed.

| | arm 1 | arm 2 |
|---|---|---|
| `BRAIN_DECODE_PACING` | `off` | `first_clause_hold` |
| restart issued | **14:14:49Z**, `MainPID=606925` | **14:24:02Z**, `MainPID=628933` |
| both robot sockets back | 2 s | 2 s |
| prefix block | 1568 tokens, **source `metrics`** | the same |
| alignment | 13,137 → 14,112 (941 filler words), 14,239 → 15,680 (1,407), context 13,264 → 15,680 (+2,416 padding, 10 blocks of 1,568), bootstrap sealed at 14,112 | identical |
| gates | `presence=shadow rest=shadow floor=shadow (wake names: Reggie, Reachy), silence hold on` | identical |
| recall | `BAAI/bge-small-en-v1.5 @ 5c38ec7c` in process on CPU, **197 ms** | **176 ms** |
| **prefix warm** | `ran/ok true, prompt 15887, cached 15680, 824 ms` | `prompt 15967, cached 15680, 862 ms` |
| scheduler | 2 jobs, next `boundary_0400` = **2026-09-07** | the same |
| store | schema version 4, socket absent (`/run/hexapod` does not exist) | the same |

Two differences from Part F's first start are worth a line, both benign: there
is **no boot catch-up** this time (the 04:00 boundary already ran at 12:59Z, so
`rewarm` is `null` and the next fire is tomorrow), and consequently the warm
reports `cached 15680` — the whole prefix — on its first attempt instead of
Part F's concurrent-warm 14,112.

### Arm 1: `continuous` (`BRAIN_DECODE_PACING=off`)

Window **14:15:43 – 14:20:55Z**, baselines `ledger` 561 / `runs` 317. Ten of
ten runs, all `FINAL`. `clean` = the mic row is anchored on `speech_end`; the
VAD split two utterances, and for utterance 2 the harness kept the second half,
whose row is anchored on `first_delta` — task 10's rule, unchanged. Full table:
`bench/11/addendum/runs/continuous/arm-summary.md`.

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | fc>fa | total | underruns | behind % | tok/s | prompt | cached | uncached | recall ms | gate (`runs.gate`) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r4799a297c584` | y | 0.393 | 1.199 | 2.287 | 5.996 | 3.709 | 18.90 | 1 | 59.5 | 6.79 | 16130 | 15680 | 450 | 26.740 | `presence:present rest:awake floor:shadow:classifier:ambient` |
| 2 | `ra203b7bf050a` | **n** | - | - | 0.635 | 12.215 | 11.580 | 35.85 | 0 | 18.4 | 4.99 | 16142 | 15680 | 462 | 24.070 | `presence:daemon-stale rest:awake floor:shadow:margin:ambient **admission:queued**` |
| 3 | `r17bc583aa37c` | y | 0.392 | 0.334 | 2.145 | 5.833 | 3.688 | 33.13 | 1 | 60.9 | 6.33 | 16147 | 15680 | 467 | 13.109 | `presence:daemon-stale rest:awake floor:solo` |
| 4 | `r3970e3a1d2e1` | y | 0.393 | 1.200 | 2.477 | 3.277 | 0.800 | 5.12 | 1 | 35.7 | 10.98 | 16123 | 15680 | 443 | 22.721 | `presence:present rest:awake floor:shadow:classifier:ambient` |
| 5 | `ra5fe1850c3a6` | y | 0.364 | 1.175 | 3.116 | 6.820 | 3.705 | 20.67 | 3 | 57.5 | 7.52 | 16158 | 15680 | 478 | 23.496 | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` |
| 6 | `rbb841a4fc8f2` | y | 0.365 | 1.174 | 2.121 | 5.823 | 3.702 | 23.33 | 2 | 63.1 | 7.73 | 16143 | 15680 | 463 | 20.669 | `presence:daemon-stale rest:awake floor:solo` |
| 7 | `rff8c519e6f17` | y | 0.393 | 0.314 | 1.929 | 5.627 | 3.698 | 16.82 | 0 | 63.0 | 6.57 | 16111 | 15680 | 431 | 8.611 | `presence:daemon-stale rest:awake floor:solo` |
| 8 | `rcca5cd07f342` | y | 0.393 | 1.761 | 2.563 | 3.608 | 1.045 | 5.32 | 1 | 43.9 | 10.94 | 16120 | 15680 | 440 | 20.860 | `presence:present rest:awake floor:shadow:classifier:ambient` |
| 9 | `r0b2e108342aa` | y | 0.370 | 1.207 | 3.358 | 7.067 | 3.710 | 17.77 | 1 | 51.7 | 8.37 | 16186 | 15680 | **506** | 29.724 | `presence:present rest:awake floor:shadow:classifier:ambient` |
| 10 | `r74c91b1bef3f` | y | 0.393 | 1.200 | 2.472 | 5.163 | 2.692 | 12.03 | 1 | 51.3 | 9.67 | 16173 | 15680 | 493 | 26.651 | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` |

Every `gate` ledger row carries `"modes": {"presence": "shadow", "rest":
"shadow", "floor": "shadow"}` and `"admit": true`; recall ran on all ten, hits
4 every time, `total_ms` 8.6–29.7 against the 400 ms deadline. One turn is
**6 tokens over** the 500-token tail budget (`r0b2e108342aa`, 506), which is
inside the chat template's framing that `uncached` also counts — recorded, not
rounded away.

### Arm 2: `first_clause_hold` (the abort path)

Window **14:24:33 – 14:29:28Z**, baselines `ledger` 696 / `runs` 368. Ten of
ten runs, all `FINAL`, all ten `clean`, every `decode_pacing` row
`"mode": "first_clause_hold"`. The live env sets no other pacing key, so the
shipped defaults applied: `BRAIN_FIRST_CLAUSE_ABORT=1`, ceiling 40,
`hold_max_s` 4.0. Full tables: `runs/first_clause_hold/arm-summary.md` and
`pacing-rows.md`.

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | fc>fa | total | underruns | behind % | tok/s | prompt | cached | uncached | recall ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r11167eb508ff` | y | 0.393 | 1.199 | 2.081 | 2.877 | 0.796 | 3.79 | 1 | 26.3 | 11.63 | 16130 | 15680 | 450 | 14.613 |
| 2 | `r573af2d1bc62` | y | 0.393 | 2.588 | 3.047 | 4.771 | 1.724 | 30.03 | 3 | 77.1 | 4.19 | 16202 | 15680 | **522** | 32.100 |
| 3 | `r7aae4cf1ea41` | y | 0.393 | 1.190 | 3.168 | 4.413 | 1.245 | 18.82 | 1 | 67.9 | 3.05 | 16132 | 15680 | 452 | 30.792 |
| 4 | `rb927f6ff9d28` | y | 0.393 | 1.053 | 2.751 | 3.650 | 0.899 | 31.23 | 1 | 76.8 | 4.46 | 16153 | 15680 | 473 | 31.412 |
| 5 | `rd5bb1586fdd7` | y | 0.393 | 1.895 | 2.883 | 3.795 | 0.912 | 14.13 | 3 | 70.8 | 2.94 | 16175 | 15680 | 495 | 33.285 |
| 6 | `rd0b06008083d` | y | 0.393 | 1.195 | 3.085 | 3.991 | 0.906 | 21.54 | 2 | 72.1 | 4.25 | 16161 | 15680 | 481 | 28.697 |
| 7 | `r54ab01bfd6ab` | y | 0.393 | 0.335 | 2.043 | 2.945 | 0.902 | 14.06 | 2 | 67.4 | 2.60 | 16127 | 15680 | 447 | 27.365 |
| 8 | `rdf5af68df2ec` | y | 0.365 | 0.321 | 1.113 | 1.913 | 0.801 | 2.67 | 1 | 23.9 | 11.21 | 16117 | 15680 | 437 | 12.738 |
| 9 | `r369830a8ac97` | y | 0.413 | 2.099 | 4.528 | 6.794 | 2.266 | 22.80 | 2 | 64.7 | 3.00 | 16203 | 15680 | **523** | 30.235 |
| 10 | `rc6aec1dbf6a9` | y | 0.396 | 1.905 | 2.408 | 3.312 | 0.904 | 24.95 | 2 | 77.1 | 5.43 | 16184 | 15680 | **504** | 31.978 |

The mode's own columns, with the addendum's three new fields
(`pacing-rows.md`). `request1_max_tokens` is 40 — the **ceiling**, not the
target — on every turn; `first_clause_tokens` is an **estimate** wherever
`abort_used` is true, because an aborted stream never delivers the usage chunk;
request 1's duration is read off the `ledger-audit.txt` burst lines.

| # | run | requests | abort_used | req 1 duration | first clause chars | first_clause_tokens | hold_s | hold release | `prompt_tokens_per_burst` | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r11167eb508ff` | 1 | **false** | 0.94 s | 17 | 7 | 0.000 | — | `[16130]` | — |
| 2 | `r573af2d1bc62` | **2** | true | 3.06 s | 88 | 30 | 0.502 | `audio_sent` | `[0, 16202]` | 16202 |
| 3 | `r7aae4cf1ea41` | **2** | true | 2.36 s | 85 | 29 | 1.006 | `audio_sent` | `[0, 16132]` | 16132 |
| 4 | `rb927f6ff9d28` | **2** | true | 2.44 s | 82 | 27 | 1.006 | `audio_sent` | `[0, 16153]` | 16153 |
| 5 | `rd5bb1586fdd7` | **2** | true | 1.75 s | 51 | 18 | 1.004 | `audio_sent` | `[0, 16175]` | 16175 |
| 6 | `rd0b06008083d` | **2** | true | 1.93 s | 50 | 17 | 1.005 | `audio_sent` | `[0, 16161]` | 16161 |
| 7 | `r54ab01bfd6ab` | **2** | true | 1.74 s | 60 | 21 | 1.003 | `audio_sent` | `[0, 16127]` | 16127 |
| 8 | `rdf5af68df2ec` | 1 | **false** | 0.84 s | 18 | 6 | 0.000 | — | `[16117]` | — |
| 9 | `r369830a8ac97` | **2** | true | 2.83 s | 63 | 22 | **2.763** | `audio_sent` | `[0, 16203]` | 16203 |
| 10 | `rc6aec1dbf6a9` | **2** | true | 1.25 s | 23 | 9 | 1.004 | `audio_sent` | `[0, 16184]` | 16184 |

The two `abort_used: false` turns are the "reply that ends inside request 1"
path: 6 and 7 completion tokens in total, no boundary, no hold, no
continuation. On the eight aborted turns `ledger-audit.txt` reports, per turn, that request
1 **started 2.0–5.3 s before** the first audio frame and, at 1.25–3.06 s long,
**ended 0.46–2.52 s before** it; request 2 then started **0.05–0.25 s after**
it. **That is the hold engaging** — in Part F request 1 ended *after* the
audio had already gone out, which is why its hold had nothing left to wait
for.

**Reading the tokens on an aborted turn.** `prompt_tokens_per_burst` opens with
`0`, so `runs.prompt_tokens` (16,117–16,203) and `runs.cached_tokens` (15,680,
every turn) price **request 2 alone**; Part F's arm 2 showed 32,098–32,370 /
31,360 for the same two-request shape. `arm_summary.py` still divides
`uncached` by `requests` and therefore *understates* these turns; the correct
per-request figure is the turn's own `uncached`, 437–523, of which **three are
over the 500-token budget** (522, 523, 504). The budget check has to be stated
this way rather than divided, which is what the section marker asked for.

### The abort under the robot's own traffic

The three-probe check in this file could only speak for a ~60-token prompt.
Over the arm, against the 15,680-token cached prefix and back to back with the
Pi's traffic (`runs/first_clause_hold/tier-a-window.txt`,
`metrics-check.txt`, `pacing-rows.md`):

* **`tier-a-vllm.log` gained 492 lines and not one error.** `0` matching
  `ERROR|Traceback|Exception|CRITICAL`; `0` matching
  `abort|cancel|disconnect`. Prefix cache hit rate held at 95.1–95.3 %.
* **`/metrics` at 1 Hz, 421 samples: `num_requests_running` never above 1 and
  `num_requests_waiting` never above 0**, and both were `0/0` within **0–1 s**
  of every one of the ten turns' terminal rows. Nothing was left decoding
  behind an abort.
* **Nine `model_gateway` ledger rows carry `error: "GeneratorExit"`** — the
  eight aborted turns of the ten plus one split half — exactly as the addendum
  documents them, and there is **no other Tier A error in the window**. (One
  `tier=b CancelledError` at 14:28:25 is the floor classifier's leg being
  cancelled on an overlapping turn, not a Tier A abort.)
* **The continuation still hits the whole cached prefix**: `cached_tokens`
  15,680 on every turn, so the aborted request's blocks were still in the
  prefix cache when request 2 arrived. That was open in "what is NOT verified"
  above; it is answered.

### The two arms side by side

p50 / p90, nearest rank, over each arm's clean turns.

| metric | `off` (arm 1) | `first_clause_hold` (arm 2) | Part F's arm 2 |
|---|---|---|---|
| clean turns | 9 | 10 | 9 |
| eos → final | 0.393 / 0.393 s | 0.392 / 0.413 s | 0.392 / 0.397 s |
| send → first delta (TTFT) | **1.199 / 1.761 s** | 1.199 / 2.588 s | 1.166 / 1.219 s |
| eos → first TTS request | **2.472 / 3.358 s** | 2.883 / 4.528 s | 2.820 / 3.573 s |
| **eos → first audio sent** | 5.823 / 7.067 s | **3.795 / 6.794 s** | 6.252 / 6.362 s |
| **first clause → first audio** | 3.698 / 3.710 s | **0.906 / 2.266 s** | 3.259 / 3.726 s |
| total (eos → audio.end) | **17.77 / 33.13 s** | 21.54 / 31.23 s | 23.05 / 124.52 s |
| `behind` as % of the Pi's reply wall | **57.5 / 63.1 %** | 70.8 / 77.1 % | 63.0 / 69.8 % |
| Tier A tok/s while TTS runs | **7.73** | 4.25 | 6.52 |
| **underruns** | **11 over 10 joined turns** | 18 over 10 | 17 over 9 |
| **underruns per 100 chunks** | **0.173** (11 / 6,354) | 0.263 (18 / 6,842) | 0.277 |
| prompt tokens per turn | 16,143 | 16,161 (request 2 only) | 32,158 |
| cached tokens per turn | 15,680 | 15,680 | 31,360 |
| uncached per request | 463 / 506 | 481 / 523 | 447 / 505 |
| requests per turn | 1 | **2** on 8 of 10 | 2 on 7 of 10 |
| `hold_s` | — | **1.004 / 2.763 s** | 0.252 / 0.753 s |
| recall, end to end | 22.721 / 29.724 ms | 30.792 / 33.285 ms | 22.560 / 33.124 ms |
| GPU (1 Hz) | 432 rows, 32.36 W, 95 %, 0 throttled | 431 rows, 33.62 W, 96 %, 0 throttled | — |

### Item 2 on the robot: `SAY: STAY_SILENT` is no longer spoken

Neither arm produced the cue on its own — the VAD did not split utterance 4
into Part F's "Went to sleep." fragment in either arm, and no turn of either
ten wrote `SAY: STAY_SILENT`. It was therefore **provoked**, inside each arm's
window, with that arm's knob and brain, by submitting Part F's exact text on
the robot's own session `reachy` so the Pi's driven observer saw it exactly as
it saw Part F's (`bench/11/addendum/probes.sh`, `runs/*/probe-item2.txt`).

| arm | run | state | reason | persisted text | completion tok | the Pi's journal for that run |
|---|---|---|---|---|---|---|
| Part F (before) | `re94a637bd4ae` | `FINAL` | — | `SAY: STAY_SILENT` | — | `first_audio`, **2.32 s of PCM** |
| arm 1 | `r80f47fc21800` | **`SILENT`** | `structural-silence` | `''` | 9 | **one line**: `chat event: state=final runId=r80f47fc21800 text=''` |
| arm 2 | `rbbb01b6cda72` | **`SILENT`** | (terminal `silent`) | `''` | 8 | **one line**: `chat event: state=final runId=rbbb01b6cda72 text=''` |

No `state=delta`, no `Proactive message received`, no `dispatch: stream begin`,
no `ws-speak summary` and no PCM for either run — the two things Part F's row
had and these do not. Arm 2's `decode_pacing` row for it reads `requests: 1`,
`abort_used: false`, `first_clause_chars: 0`: the cue arrived whole inside
request 1, found no clause boundary, and the classifier held the head.

**It took three tries in arm 1 and five in arm 2**, and that is a result of its
own: on the same input the model also produced 442 chars of prose, a bare
`[EMOTION:sleepy]`, `Acknowledged.`, `No response requested.` and two of the
visible-deliberation replies Part F recorded. The fix is at the classifier, so
it only fires when the model writes the cue; how often the model writes it is
not something this pass changed.

### Item 3 on the robot: a queued turn keeps its trace

**Arm 1's turn 2 queued naturally.** `ra203b7bf050a` arrived while
`r73cbc5cdaaa5` (a split half) was still streaming; its `runs.gate`, from the
`PENDING` row onward, is

```
presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued
```

and the `gate` ledger row written at `submit` carries the same trace without
the marker. Arm 2's ten never queued, so a queue was **provoked** in both arms
with two `one_turn.py` turns two seconds apart on session `addendum-probe`,
which the Pi is not on:

| arm | first run | promoted run | the promoted `runs.gate` |
|---|---|---|---|
| 1 | `r7aaefc25426d` | `rddbc74d83c80` | `presence:daemon-stale rest:awake floor:solo admission:queued` |
| 2 | `r3775da54c09d` | `raa976af81e7a` | `presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued` |

Every one of these carries the marker as its own trailing token on a trace that
still starts with `presence:`. **No row written after 14:14Z anywhere in either
snapshot reads the bare string `queued`**; the 36 that do are all from before
this pass (`verify_items.py` prints both counts).

### The decision

The peer's rule, unchanged: leave `first_clause_hold` on **only if** its
first-audio p50 is under 3 s **and** its underruns are no worse than
continuous. `bench/11/addendum/runs/first_clause_hold/decision.txt`:

```
continuous:        first audio p50 5.823 / p90 7.067 s; underruns 11 / 10 turns, 0.173 per 100 chunks
first_clause_hold: first audio p50 3.795 / p90 6.794 s; underruns 18 / 10 turns, 0.263 per 100 chunks

first-clause-hold first audio p50 < 3 s: False (3.795)
underruns <= continuous:                 False (18 vs 11)
```

**Neither half is met. `BRAIN_DECODE_PACING=off`.** The knob was set back with
the same `sed -i` on its own anchor line and the brain restarted a third time
at **14:33:11Z** (`MainPID=655573`), so the running process — which **is** the
addendum code — matches the recorded setting. Final `/health`
(`bench/11/addendum/12-final-health.json`): `status: ok`, `prefix_tokens`
15,680, `prefix_block {tokens: 1568, source: metrics}`,
`prefix_warm {prompt 15967, cached 15680, ms 327}`, `schema_version` 4, gates
all `shadow`, recall available (`load_ms` 174), `store_socket: null`. Final
knob, read back from the env file: `BRAIN_DECODE_PACING=off`
(`13-box-final.txt`).

**The fix nevertheless did what it was for, and that is the useful part.**
Sizing request 1 at the clause instead of at 40 tokens took **2.46 s** off
first audio against Part F's arm 2 (6.252 → 3.795 s) and **2.03 s** off against
this session's own continuous arm; first clause → first audio fell from
3.259 s to **0.906 s**; `hold_s` rose from a p50 of 0.252 s to **1.004 s** with
zeros only on the two turns that never aborted; and every release is still
`audio_sent`. What did **not** move is the underrun rate — 0.263 per 100 chunks
against Part F's 0.277 — because the continuation's 16,000-token re-prefill is
still there, just earlier in the reply. The mode now buys real latency and
still pays for it in gaps. If it is to be retried again, the lever is the
**cost of request 2**, not the size of request 1 or the wait.

**Planning override, 2026-09-06.** The planning session overrode the rule above
and the knob is **on**. Its reason, verbatim: *"Ryan's decision 16 priority is
time to first audio, the hold takes 2.0 s off it, and the underrun rise (0.263
vs 0.173 per 100 chunks) is small and has a named cause."* The named cause is
the one this section already records — the continuation's 16,000-token
re-prefill — and nothing in the measurement changed; what changed is which of
the two numbers the decision is taken on.

`BRAIN_DECODE_PACING=off` → `first_clause_hold` on line 97 of
`~/.config/hexapod/brain.env` (`grep -n '^BRAIN_DECODE_PACING'`; the file is
600 and nothing else in it is printed anywhere), and the brain restarted a
**fourth** time at **14:42:35Z**, `MainPID=657886`, `NRestarts=0`
(`bench/11/addendum/flip/restart.txt`, `set_knob_and_restart.sh`). The Pi
reconnected on both sockets within 2 s and the prefix warmed in 292 ms.

**That restart proved nothing about the mode, and that is why item 3 exists.**
Two probe turns on session `addendum-probe` (`flip/probe.txt`) each produced a
**single** `model_gateway` row and **no** `decode_pacing` ledger row, and the
start-up log had no `turn: decode_pacing=` line at all. Both are by design and
neither is a fault:

* The ledger row is written by `_record_pacing`
  (`brain/src/brain/turn/engine.py:1735`), called from `_finalize`
  (`engine.py:1518`) on **every** run and returning at once when
  `run.bursts <= 0` (`engine.py:1787`). `run.bursts` is incremented only on the
  paced (`engine.py:780`) and hold (`engine.py:983`) paths, so a continuous
  turn writes nothing — `bursts is null` is the query for "not paced".
* Whether a turn takes the hold path at all is decided once, at
  `engine.py:677`: `(pacing.paced or pacing.hold) and self._progress_for(...)
  is not None`. `SpeechProgress` is attached **per session** by the voice
  gateway's run observer (`gateway_voice/session.py:282-294` →
  `driven.RunObservers.acquire` → `driven.py:117`), so a text-only `/robot`
  session — the conformance client, the prefix warm, a probe — has none and
  goes to `_stream_continuous`. A `/robot` text session **cannot** take the
  hold path, by design (`turn/pacing.py:103-111`: "a hold on an audio frame
  nobody is going to send would be a 4-second pause in front of nothing").
* And the start-up line was logged only `if pacing.paced` (`app.py:410`),
  which is the two burst-loop modes and not the hold.

So a brain in the hold mode was indistinguishable, from outside, from a brain
with pacing off.

**Positive evidence that PID 657886 was in the mode**
(`bench/11/addendum/flip/probe-hold.txt`, 14:48:53Z). The missing piece is a
voice socket on the probe session, so `bench/11/addendum/flip/voice_hold.py`
opens one with `?speak=0&drive=0` — `session.py:_speaks` is then False, so the
socket submits no turn, synthesises nothing and sends no binary frame (the STT
session is never opened). The Pi is on `reachy` and is not involved. One turn
on `addendum-probe` through `bench/11/partF/one_turn.py` then gave **two**
`model_gateway` rows for run `r723e1e9cdd4a` — `burst 1` with
`error: "GeneratorExit"` (ttft 259 ms, 1.104 s, no usage) and `burst 2` with
prompt 16,062 / cached 15,680 / completion 42 — and the `decode_pacing` row:
`mode: first_clause_hold`, `requests: 2`, `abort_used: true`,
`request1_max_tokens: 40`, `first_clause_chars: 42`, `hold_s: 4.001`,
`hold_release: "cap"`, `prompt_tokens_per_burst: [0, 16062]`. The release is
`cap` and not `audio_sent` because nothing on that session speaks: with
`speak=0` there is no `note_first_audio_sent`, so the hold runs its 4 s safety
cap out. (`no_session` would mean the hook *vanished* mid-hold, which is a
different thing and did not happen.)

**What item 3 changed, and why.** Two small changes in
`brain/src/brain/app.py`, both so the mode is readable from the process rather
than inferred from turns that may not exist:

1. `log_decode_pacing()` (new module-level function, called from `start()`)
   logs the mode in **every** mode — `off` included, because an absent line is
   not evidence — with the knobs that mode uses. In the hold:
   `turn: decode_pacing=first_clause_hold (request 1 40 tokens, abort on, hold
   4.0 s max)`.
2. `/health` gained `decode_pacing: {mode, hold_max_s, abort,
   request1_max_tokens}`, read from the `PacingConfig` the engine was built
   with (`self.pacing`, set in `start()`). `mode` is the mode **in force**: an
   unknown env value reads as `off` (`turn/pacing.py:299`), so this is not an
   echo of the file.

Tests: `tests/rules/test_decode_pacing.py` gained
`test_every_mode_names_itself_in_one_start_up_line` (6 cases: `off`, a typo,
both paced modes, the hold, and the hold with the abort off at a 2.5 s cap) and
`test_health_reports_the_decode_path_the_process_is_on` (3 cases). Because code
changed, the brain was restarted once more — **14:51:20Z**, `MainPID=660428`,
`NRestarts=0`, `/health` `ok` with `prefix_warm.ok` on the first 1 Hz poll at
14:51:24Z, the Pi reconnected on both sockets — and it is running
`first_clause_hold` (`flip/restart-2.txt`, `flip/health-2.json`):

```
2026-09-06 14:51:21,217 INFO brain.app: turn: decode_pacing=first_clause_hold (request 1 40 tokens, abort on, hold 4.0 s max)
$ curl -sf http://127.0.0.1:18792/health | jq -c .decode_pacing
{"mode": "first_clause_hold", "hold_max_s": 4.0, "abort": true, "request1_max_tokens": 40}
```

The post-restart probe (`flip/probe-2.txt`, run `r0e8503ef3d99`, 14:51:54Z) got
a real two-sentence reply — *"Cloudy with a chance of rain this afternoon. High
around 18 °C, breezy in the evening."* — so the abort fired at the first
sentence end past the eight-word floor: `first_clause_chars: 45` is exactly
`"Cloudy with a chance of rain this afternoon. "`, `abort_used: true`,
`requests: 2`, `hold_s: 4.001`, `hold_release: "cap"`, and again two
`model_gateway` rows with `GeneratorExit` on `burst 1`.

`make lint` **All checks passed** and `make test` **727 passed**
(`flip/16-make-lint.txt`, `flip/17-make-test.txt`), each run once, alone, with
`pgrep -a pytest` empty first.

### Deviations from the procedure, and failures

* **Spoken turns skipped.** Ryan is not at the robot; the ten spoken turns and
  the wake-name-while-resting turn were not run. Recorded as skipped.
* **Items 2 and 3 had to be provoked**, because neither arose from the ten fed
  inputs in either arm (item 2 in neither, item 3 in arm 1 only). The probes
  ran inside each arm's window on that arm's brain: item 2 on session `reachy`,
  which is the only way the Pi has a row to show, and item 3 on a probe session
  the Pi is not on. That is the same class of traffic
  `mic_feed.py --drive-speak 0` puts on the robot and nothing more.
* **One code change, and it is the security fix Part F asked for.**
  `bench/10/pi_summary.py` gained `SECRET_QUERY_RE` / `mask_secrets`, applied
  inside `fetch_journal` **before** the journal is returned, so no caller can
  write an unmasked journal: Part F leaked the voice token through the Pi's
  `cortex STT WS connected (…?token=…)` line and redacted it by hand
  afterwards. Both arms' captures printed `masked 1 URL query secret(s) in the
  journal before writing it`, and `token=<REDACTED>` is the only `token=` in
  either `pi-journal.txt`. Because code changed, `make lint` (**All checks
  passed**, `14-make-lint.txt`) and `make test` (**718 passed** in 24.71 s,
  `15-make-test.txt`, 14:35:38Z, `pgrep -a pytest` empty first) were each run
  once, alone.
* **`arm_summary.py`'s `uncached / requests` column is wrong for an aborted
  turn** and was deliberately not edited mid-measurement. Read arm 2's budget
  as 437–523 **per request**, three over 500.
* **`bench/gpu_sample.sh` still does not exist**; `bench/05/gpu_sample.sh` was
  used, as in Part F. 863 rows over the two arms, **0** with a throttle bit.
* **The fixture was written with `--store`**, not the socket, for Part F's
  reason (`/run/hexapod` needs root), and refreshed every 120 s in both arms.
* **`set_knob_and_restart.sh` prints `prefix warm: (unparseable)`** on all
  three restarts. Its `/health` poll breaks on the first non-empty body, which
  on this box is `{"status":"warming","prefix_warm":null,…}` 1 s in; the warm
  was confirmed separately from `/health` and from the `context: prefix warm`
  log line, both recorded in `logs/02-…` and `logs/04-…`. A cosmetic defect in
  the script, recorded rather than fixed mid-run.
* **The `behind` and underrun numbers carry task 10's doubled-TTS caveat**,
  unchanged.
* The pre-existing untracked `bench/08/live/2026…/` directories were left
  alone; `make test` added one more of the same kind, as it always does.

### What is still not verified

* **No gate has run in `enforce`**, no real perception row, no spoken turn, no
  barge-in, no rest-wake by name — all unchanged from Part F, all needing Ryan.
* **The mode was measured at its defaults only.** `BRAIN_FIRST_CLAUSE_ABORT=0`
  (the 16-token fallback) has still never run on the robot, and neither has any
  other `hold_max_s`.
* **The underrun cause is inferred, not isolated.** The continuation's
  re-prefill is the obvious suspect and the timings fit, but nothing here
  measured the delta stream around the re-prefill directly.
* **Item 2's classifier is exercised only when the model writes the cue**, and
  it wrote it on 2 of 9 probes. The prompt still tells it to
  (`prompts/AGENTS.md:175`), and the cue in front of real speech
  (`SAY: [EMOTION:thinking] Yeah…`) did not occur live in this pass at all.
* **The 04:00 boundary has still only been seen as boot catch-up.** Both
  restarts here scheduled it for 2026-09-07.
