# Task 71 item 3: the tool-call regression, and why it is not the lookahead

Written 2026-09-23 by a gx10-1 agent. **Nothing was restarted, nothing was
committed, no request left this box.** Every query below was run read-only
against `~/.local/share/hexapod/hexapod.db` (`mode=ro`, URI) while the brain
served, and is quoted with the query that produced it.

## The claim under test

With `BRAIN_CLAUSE_LOOKAHEAD=1` the robot promised to look something up and
did not: `tool_loop` reading `iterations 0, calls 0, ms 0, cap_hit false,
truncated 0` beside `tools_offered: 9`. Before the lookahead, 50 promises and
24 kept a call; with it on, 6 and 0; after the rollback, 1 and 1.

**Finding: the lookahead is not the cause.** Four independent lines below.

## 1. The window, from the box's own boot rows

    select ts, json_extract(json,'$.commit') from ledger
    where json_extract(json,'$.event')='brain_started' and ts >= '2026-09-23T00:00:00Z'

| boot | commit | lookahead |
| --- | --- | --- |
| 04:15:59.742Z | `e0be9bbd` | absent (pre-task-71) |
| 06:16:07.005Z | `5ee00de0` | on, Part A code |
| 08:05:13.858Z | `2f6e0f73` | on, the Part C fix |
| 08:18:56.056Z | `2f6e0f73` | **off** |

`stat` puts `~/.config/hexapod/brain.env` at 2026-09-23 08:18:39Z, seventeen
seconds before the last boot, so the two `2f6e0f73` boots differ by that one
switch and nothing else this box can see. The env was read by exact-anchor
grep only (`grep -c '^BRAIN_CLAUSE_LOOKAHEAD=0$'` → 1), never printed.

**Every promise turn of the "lookahead on" population is in the 08:05 boot**,
between 08:07:09 and 08:16:34 — one conversation, thirteen minutes. The 06:16
boot ran for 109 minutes and produced no promise turn at all, so it is
evidence for neither side.

## 2. The failure shape: the pipeline worked, the model declined

    select json_extract(json,'$.run_id'), json from ledger
    where source='gateway' and json_extract(json,'$.event')='decode_pacing'
      and ts >= '2026-09-23T08:05:00Z'

| run | ts | requests | abort_used | hold_s / release | first_clause_tokens | continuation completion_tokens | calls |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `rfd47502d6758` | 08:07:09 | 2 | true | 0.522 `audio_sent` | 19 | 10 | 0 |
| `r4b56b5ae2500` | 08:07:44 | 2 | true | 0.540 `audio_sent` | 19 | 10 | 0 |
| `rcd616dccf825` | 08:08:55 | **1** | **false** | 0.0 (none) | 15 | 15 | 0 |
| `r82ffaff117e7` | 08:10:07 | 2 | true | 0.447 `audio_sent` | 27 | **1** | 0 |
| `rb4d2968e423a` | 08:16:34 | 2 | true | 0.536 `audio_sent` | 29 | **1** | 0 |
| `r861ac7c002bf` | 08:23:35 | 2 | true | 0.405 `audio_sent` | 17 | 152 | **1** |

Read it: on every failure the continuation **was issued and did answer**. The
hold released on real audio in 0.45–0.54 s against a 4.0 s cap — the same
0.405 s as the run that worked. `request1_max_tokens` is 512 and
`first_clause_tokens` is 15–29, so the continuation carried ~483–497 tokens of
budget and its 1-to-15-token replies are not a truncation. `runs` rows are all
`FINAL` with `error` empty, and there is no `echo_suppressed` row anywhere in
the window. Nothing was dropped; the model simply did not emit a
`tool_call` delta.

`rcd616dccf825` is the row that settles it on its own: **`requests: 1,
abort_used: false`**. The model emitted EOS fifteen tokens into request 1,
after the promise. There was no continuation to lose, no hold to release and
no clause boundary — no lookahead code sits between a model token and the next
one.

## 3. There is no mechanism: the request path is byte-identical

    git diff --stat 4bf8e184 2f6e0f73 -- brain/src/brain/turn/     # empty

The three task-71 commits touch `gateway_voice/session.py`,
`gateway_voice/tts.py`, `tests/`, `bench/` and docs. **Nothing under
`brain/src/brain/turn/`.** `_stream_first_clause_hold`, `_one_request`,
`_request1_tokens`, `_await_first_clause_hold` and `_tool_loop` are the same
bytes in both arms.

The voice session reaches the turn engine through exactly one object,
`SpeechProgress`, and through exactly three of its members on this path:
`first_audio_sent` (when the hold releases), `unspoken_chars` /
`request_flush` (whether the session's cutter is asked to cut) and
`note_head_end`. None of them is an input to the request. The continuation's
prompt is `text_so_far`, which is `"".join(parts)` of the engine's own emitted
deltas (`engine.py:2999`, passed at `:2836`) — the session's cutter cannot
reach it. So the lookahead can change **when** the continuation is issued and
nothing about **what** it asks; and the rows in section 2 show it was issued
on time.

The brief's prime suspect — `_cancel_tts` now cancelling every synthesis — has
no call site at a tool boundary. The session cancels on `tts_cancel`
(`session.py:1742`), a barge-in (`:3400`), an `aborted`/`error` terminal
(`:3732`) and `aclose`. A tool turn that ends `final` meets none of them, and
`test_the_tool_boundary_cancels_no_synthesis` asserts the consequence on the
wire: no `audio.cancelled`, one `audio.start` for the whole reply.

## 4. The base rate: a run of five is the SMALLEST of three such runs

144 assistant turns in the whole store open with a look-it-up promise; 134 of
them have a `tool_loop` row (i.e. tools were offered). **72 of 134 kept a call,
54%** — the brief's 48% on a slightly narrower pattern. Misses are not
independent draws; they come in runs:

| consecutive misses | from | to | lookahead |
| --- | --- | --- | --- |
| **12** | 2026-09-12T04:32:14Z | 2026-09-12T04:58:47Z | did not exist |
| **9** | 2026-09-12T04:59:35Z | 2026-09-12T05:01:13Z | did not exist |
| **5** | 2026-09-23T08:07:09Z | 2026-09-23T08:16:34Z | on |

Tonight's run is the least extreme of the three. The "2 % coincidence" figure
assumes independence the store denies — and the mechanism of the dependence is
visible in the transcript: by 08:08:22 the model's own context held its
unanswered promises, and it said so, unprompted — *"I've been saying 'give me
a sec' twice and coming back with the same sentence both times."* The
after-rollback arm is one turn, which establishes no rate at all.

## 5. The sequence test

`tests/rules/test_tool_turn_lookahead.py`. A real `RunEngine` in
`first_clause_hold` with a real `ToolRegistry` and the real `pacing.PROGRESS`
registry; a real `Hub` and `RunObserver`; a real driven `VoiceSession` with
its producer, sender, hold and byte budget. The model emits a filler clause,
request 1 is aborted at it, the hold is released by audio the session really
made, the continuation asks for a tool, the tool returns and the rest of the
reply is generated and spoken.

Both rates are modelled on absolute clocks, from `gap_demo.py`'s live-rate
arm: the engine at 1/0.67 audio seconds per wall second, the sink at 1.49
(live socket) and at 1.0 (the arm that fills the hold).

A fifth arm takes a SECOND tool turn on the same session, engine and registry,
because the live failures were consecutive turns in one process: it calls its
tool too, and `_ahead` is back to 0 with nothing held. (The live data already
argued against a warm-up effect — the first promise turn of that boot failed
as well.)

    uv run pytest tests/rules/test_tool_turn_lookahead.py -p no:randomly
    5 passed in 24.30s

It passes at `clause_lookahead=1` and at `=0`. **It does not reproduce the
live failure**, which is this file's finding.

**It was seen to fail.** The only way the live row could be produced was by
changing the MODEL's script — request 2 returning prose instead of a
`ToolCallDelta` — whereupon the first assertion prints the live shape
verbatim:

    E   AssertionError: the tool loop ran and did nothing, which is the live
        shape: {'event': 'tool_loop', 'run_id': 'rdc59ad9351c3', 'session_id':
        'reachy', 'tools_offered': 1, 'iterations': 0, 'calls': 0, 'ms': 0,
        'cap_hit': False, 'final_no_tools': False, 'truncated': 0,
        'max_iterations': 8}
    E   assert (0, 0) == (1, 1)

`iterations 0, calls 0, ms 0, cap_hit False, truncated 0` — the live row, from
the model's output and from nothing else the harness can reach.

## What is NOT established

* **Why the model stopped asking.** No request may reach the engine under this
  brief, so the positive account is untested. The candidates, in the order the
  data supports them: the model's own unanswered promises in its context
  (self-imitation, and it narrates this itself at 08:08:22); the "thinking
  models offline thirteen hours" state the model also narrates; ordinary
  variance at a 54 % base rate.
* **Whether a lookahead-induced effect exists only with the real TTS engine
  and the real Pi socket.** Everything here is offline with fakes.
* **A one-turn after-arm.** `r861ac7c002bf` is a single success and settles
  nothing by itself.

## The instrument gap this found

`tool_loop`'s `iterations 0` is the same row whether the model never asked or
the loop was stopped from asking, and `decode_pacing`'s `completion_tokens` on
the hold path is the continuation's only (request 1 is aborted, so its usage
block never arrives). A turn where the robot promised and did not call cannot
be told apart from a turn where it had nothing to call, from the ledger alone.
Two fields would close it and neither costs a request: whether any
`ToolCallDelta` arrived at all in the turn (including one dropped for a falsy
`tool_specs`), and request 1's own finish reason.

## 6. The receipts

    uv run pytest tests/rules/test_clause_lookahead.py -p no:randomly --tb=short
    15 passed in 5.33s

    cd bench/67/gx10-2 && ... live_entry.py --offline   # the command in this
                                                        # directory's README
    {"status": "OFFLINE_QUALIFIED", "tts_posts": 30, "largest_injected_gap_ms": 180.0}
    synthetic_instrument_controls: cancel_generation pass, cancel_tts pass,
    cancel_playback pass, cancel_held **pass**
    cancel_held: bytes_at_cancel 960, held_bytes_at_cancel 4800,
                 post_cancel_input_bytes 0, cancelled_frame_seen true

    uv run pytest tests/rules/test_tool_turn_lookahead.py -p no:randomly --tb=short
    5 passed in 24.30s

    uv run pytest -m "not live and not slow" -p no:randomly --tb=short
    5811 passed, 12 skipped, 13 deselected, 1 xfailed, 182 warnings in 221.91s

**The count reconciles with the brief's 5806 baseline exactly.** Collection at
HEAD without this task's file is `5818/5831 tests collected (13 deselected)`;
5818 − 12 skipped = **5806 passed**, and this file's five tests take it to
5811. (The brief's number is a PASSED count and the 5818 is a COLLECTED count;
comparing the two directly reads as a 12-test gap that is not there.)

**Two notes on taking this receipt, for whoever takes the next one.**
`pytest -q` in this tree does not print the final count line at all — the two
earlier whole-tree runs were clean (exit 0, zero `FAILED`/`ERROR` lines) and
unquotable for that reason alone. And a whole-tree run launched as a harness
BACKGROUND task was restarted repeatedly (the `pytest` process's `ELAPSED`
read 38 s after forty minutes, and each restart truncated the redirect), so
the progress percentage kept resetting and the run never finished. In the
FOREGROUND the same command takes **3 m 42 s**. A long run here goes in the
foreground, not the background.
