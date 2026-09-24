# Task 84 Part A — the dead-code inventory (gx10-1, READ ONLY)

Written 2026-09-24T03:10:52Z–03:14:21Z from this box's own `date -u`. The tree
read as `f8536d02` when this started (`git log --oneline -1`, 03:10Z) and as
`71d63658` when it finished (03:14Z): the concurrent task-83 agent committed
`bench/83/gx10-1/` (5 files, `bench/` only) mid-read, and `5f478d74` before it
touched `CLAUDE.md` and the handoff. **Neither commit touched `brain/`,
`tests/`, `docs/rules/` or `deploy/`, so every line number below is valid at
`71d63658`** (`git show --stat` on both, read). **Nothing was removed, nothing under `brain/`,
`tests/`, `docs/` or `deploy/` was edited, nothing was committed or pushed, no
process was restarted.** The only file this task wrote is this one.

Brief: `docs/tasks/84-dead-code.md` (`55ce4b23`). Part B is a separate job.

---

## 0. The reason the code is dead, verified by opening the files

The removal commit must cite these. **Both were opened and both say what the
brief says they say.**

| citation | file:line | what it actually says |
| --- | --- | --- |
| **Results 71 §17 "Where this leaves the lookahead"** | `docs/results/71-clause-lookahead.md:855-950` | "**Parked, not reverted**"; then the 23:50Z bullet: "**the lock is STRUCTURAL** … There is one model per process (`openai_server.py:69`, loaded at `:608`) holding one `PredictorGraph` and one `TalkerGraph`, constructed once (`model.py:146`, `:156`) … `TalkerGraph`'s one `static_cache` (`:43`) is wiped by `prefill_kv` (`:158`) at the START of every request (`streaming.py:92`), **so a second request beginning wipes the first's entire autoregressive KV state mid-decode**"; and "**So the park CLOSES for the single-process engine** … The lookahead cannot gain from concurrent requests inside this engine as it stands." Plus "the open item is a second TTS process … That is a judgement for Ryan and a later brief". |
| **Results 78 Part C "Why the lock cannot be narrowed at all"** | `docs/results/78-tts-standin-levers.md:296-327` | "**The whole-generation `_model_lock` is load-bearing.** It is not a conservative choice: it is the only thing making the CUDA graphs safe." Names the same shared objects and the same `prefill_kv` wipe, with `predictor_graph.py:205-214`, `:61`, `:70`, `:71`, `talker_graph.py:43`, `:158`, `streaming.py:92`, `openai_server.py:69`/`:76`. |
| **Results 78 Part C "Conclusion: the lookahead cannot gain inside this process"** | `docs/results/78-tts-standin-levers.md:446-461` | "**The brain's clause lookahead cannot gain from concurrent TTS requests against this engine as built.** … **Results 71's park therefore closes for the single-process case:** no gain is available there and none should be sought." |
| Results 78 Part C, the route not taken | `docs/results/78-tts-standin-levers.md:462-481` | "The one structural route that remains, named but not recommended": a second TTS process, ~5.6 GiB, "What it would buy is **not measured and must not be assumed**". Confirms the brief's "a new design and not this code". |

Supporting, from this box's own side: `docs/rules/turn-latency-invariants.md:454-470`
— "**AND THE LOOKAHEAD DOES NOT MOVE EITHER OF THEM.** +0.91 s p50 on 33
boundary pairs with it on against +0.93 s on 458 with it off, 0 underruns in
either."

**Live state, read from the running process (`pid 3485469`, started
Thu Sep 24 02:42:27 2026, `uv run brain`), one name grepped out of
`/proc/3485469/environ`, nothing else printed:** `BRAIN_CLAUSE_LOOKAHEAD=0`.
In `~/.config/hexapod/brain.env`: `grep -c '^BRAIN_CLAUSE_LOOKAHEAD='` → **1**
(count only; no value read). So the feature has been off in service since
2026-09-23 08:18:56Z and the removal changes no live behaviour.

---

## 1. DO NOT REMOVE — read this before the removal list

Every row here is something a removal would plausibly reach for. Each is
either used by the serial path, or is a *different symbol that shares a name*.

| # | item | file:line | why it looks removable | why it stays — the evidence |
| --- | --- | --- | --- | --- |
| D1 | `VoiceSession._speech_pending()` | `session.py:2952` | its body's middle two terms (`_producing`, `_audio_pending`) are task 71's | **9 non-lookahead consumers.** `session.py` (8 uses incl. `_maybe_finish_turn:4305`), `gateway_voice/driven.py` (3), `speaking_state.py`, `mind_loop/speech_outcome.py`, `row_keys.py` (2), and test drain helpers in `test_speech_outcome.py` (7), `test_one_voice_at_a_time.py`, `test_tts_trace.py`, `test_clause_emit_reason.py`, `test_decode_pacing.py`, `test_emotion_anchor.py`, `test_clause_silence_trim.py`. Its own docstring is the rule ("one predicate, one reader and one writer"). Terms 2 and 3 become constant-false; **the method and its call sites stay.** |
| D2 | `VoiceSession._run_queue()` | `session.py:3009-3024` | sits inside the task-71 block, docstring names `BRAIN_CLAUSE_LOOKAHEAD=0` | **This IS the serial path.** After removal it is the only worker. Only the docstring's knob sentence changes. |
| D3 | `VoiceSession._speak()` | `session.py:3026-3135` | ditto | The serial synthesis+send. Untouched since before task 71 (`git show 2f6e0f73` message: "`_run_queue` and `_speak` are BYTE-IDENTICAL to HEAD"). |
| D4 | `self._cancel_epoch` | `session.py:742`, and 20 read sites | `_PcmItem`/`_ClauseHold` docstrings call it "brief A.2" | **Predates task 71.** `git log -S "_cancel_epoch"` reaches `dc008a85` (task 09) and `dcdf087d`. `_speak` reads it at `:3028, :3055, :3083, :3126`; `_flush_trim` at `:3290`; `_cancel_tts` bumps it at `:3340`. |
| D5 | `ClauseSilenceTrim`, `_clause_trim()`, `_flush_trim()`, `_send_trimmed()`, `_pause_after()` | `session.py:3267, :3279, :3295, :3318`; `tts.py:1180+` | `_clause_trim`'s docstring mentions the lookahead; `_pause_after`'s mentions the producer | Task 74's, on both paths. `_speak` calls `_clause_trim` (`:3050`), `_flush_trim` (`:3068, :3091, :3102`), `_pause_after` (`:3081`), `_send_trimmed` (`:3062, :3092`). Only the docstring clauses change. |
| D6 | `_TtsItem.pause_applied_ms` | `session.py:288-299` | docstring says "on the lookahead path the measurement is taken in the PRODUCER" | The serial path writes it too, via `_pause_after` at `:3081`, and `clause_end(trim=…)` publishes it on the clause row (`CLAUSE_TRIM_FIELDS`, `tts.py:1082-1090`). Asserted by `test_clause_silence_trim.py:665, :819, :838, :857`. |
| D7 | `TtsTrace.t_last_sent_ms` (**the totals field**) | `tts.py:662` (init), `:747` (set in `chunk_sent`), `:828` (in `totals()`) | **exact name collision** with `ClauseMark.t_last_sent_ms` (`tts.py:515`), which IS task 71's | Pre-task-71 and session-level. Asserted at `tests/rules/test_tts_trace.py:403`. Present in bench artefacts back to task 26 (`bench/26/gx10-1/partD/runs/*/run.json`, `bench/30/gx10-1/*.json`). **A removal that greps `t_last_sent_ms` and deletes every hit breaks the trace totals.** |
| D8 | `TtsTrace.chunk_sent()`, `ChunkMark.t_sent_to_pi_ms` | `tts.py:741-749`, `:402` | called from `_send_clause` | also called from `_send_trimmed` (`session.py:3333`) on the serial path. Task 19 Part B's. |
| D9 | `VoiceSession._hold` (a **str**) | `session.py:681`, `:183` (`DRIVEN_REPLY_STATE`), read/written `:1839-1840` | one character away from `_holds`, the lookahead's lane list | It is the **word-boundary hold across `tts` frames** (`safe_release`). Nothing to do with audio. |
| D10 | `RunEngine._holds` | `brain/turn/engine.py:590, :3260, :3263, :3277, :4190` | same name as `VoiceSession._holds` | The turn engine's first-clause-hold registry, a different class in a different package. |
| D11 | `CLAUSE_TRIM_TAIL_MAX_MS = 400` | `tts.py:1076` (+ `:75`, `:1146`, `:1212`, `:1323`, `:1631`) | it was the old rolling window's size and A.2 asks about the tail window | **Live and load-bearing**: it now bounds the MEASURED tail that the pause subtraction reads. Its own comment says so: "no longer a bound on anything held". |
| D12 | `CLAUSE_TRIM_PREROLL_MS = 40` | `tts.py:1046` | sits beside the removed post-roll | Live: the pre-roll kept in front of the head onset. 13 assertions in `test_clause_silence_trim.py`. |
| D13 | `tests/rules/test_tool_turn_lookahead.py::test_the_trim_delays_the_first_audio_by_no_more_than_one_frame` | `:868-935` (+ helper `first_pcm_seconds` `:828-866`) | file name says "lookahead"; helper passes `VoiceConfig(clause_lookahead=1)` at `:845` | **It is task 74's rule test**, and the source cites it as the rule twice: `tts.py:1099` and `tts.py:1197`. See §4. |
| D14 | `tests/rules/test_tool_turn_lookahead.py::test_the_filler_is_heard_whole_at_the_live_state` | `:940-1062` | same | Drives the LIVE brain's state (head hold + `release=event`) and asserts the filler's sound is not lost. Not about the lookahead. |
| D15 | `tests/rules/test_tool_turn_lookahead.py::test_the_serial_path_takes_the_same_tool_turn` | `:715-739` | in the same file | One of the `=0` receipts (§5). Stays, with the `lookahead=0` argument folded away. |
| D16 | the whole file `tests/rules/test_tool_turn_lookahead.py` as a **path** | — | it would be deleted with its lookahead tests | **Three external readers depend on the path**: `tts.py:1099`, `tts.py:1197`, and `bench/74/gx10-1/arms.py:21`, which loads it by path as a module (`REPO / "tests/rules/test_tool_turn_lookahead.py"`). A rename is a three-site edit, not a delete. Also cited by `test_clause_silence_trim.py:45, :715` and `docs/results/74-text-stall.md:71, :89, :108`. |
| D17 | `tests/rules/test_clause_silence_trim.py`'s three `@pytest.mark.parametrize("lookahead", [1, 0])` tests | `:638-673`, `:674-708`, `:787-818` (helper `speak_one` `:612-634`) | they carry a `lookahead` parameter | Task 74 trim tests. The `[1, 0]` collapses to one arm; **the tests stay.** |
| D18 | `tests/contract/test_voice_protocol_v1.py::test_tts_cancel_before_any_audio_start_says_nothing` | `:741-767` | its assertion was **weakened** for the lookahead (`:766`: `assert requests[1:] in ([], ["Second, queued behind it."])`) | Contract 4.3 / ambiguity 9. After removal the strict serial claim (`requests == ["First."]`) can be **restored** here — see §6 item 3. Do not delete; repair. |
| D19 | `VoiceSession._clause_index`, `_pcm_bytes`, `_resolve_anchors_at_start`, `_resolve_anchors_in_clause`, `_begin_audio`, `_end_audio`, `_progress_if_speaker`, `RECORDER.note_chunk` | various | all appear inside `_send_clause` | All appear in `_speak` too, at `:3033, :3041, :3042, :3061, :3074, :3113, :3123`. Task 44 / task 20's. |
| D20 | `docs/rules/turn-latency-invariants.md` invariant 8b and the task-71 block | `:146-174`, `:454-470` | the lookahead paragraphs read as dead | **B.2 says these read as history, never deleted.** See §4. |
| D21 | `bench/71/`, `bench/74/`, `bench/67/gx10-2/package.py` | — | they exercise lookahead internals | `bench/NN/` is the record. CLAUDE.md: never rewrite the worker's bench or results. They become non-re-runnable; that is recorded, not repaired. |
| D22 | `lookahead` in `bench/04/*`, `docs/results/04-stt-bakeoff.md`, `docs/results/52-clip-path-after-part-h.md`, `docs/results/model-performance-readiness-gx10-2.md`, `bench/53/gx10-1/F3-chunk/READ-chunk-bound.md` | 25 hits | the word matches | **Different features entirely**: STT algorithmic lookahead (parakeet/nemo cache-aware) and MTP speculative lookahead. Judged irrelevant after reading each hit. |

---

## 2. A.1 — the lookahead inventory

### 2.1 Source: `brain/src/brain/gateway_voice/config.py`

| item | file:line | class | references (all hits read) |
| --- | --- | --- | --- |
| `VoiceConfig.clause_lookahead: int = 1` | `config.py:165` (doc `:150-164`) | **lookahead-only** | `session.py:2396` (via `getattr`); `test_clause_lookahead.py:840-844`; `test_clause_silence_trim.py:619`; `test_tool_turn_lookahead.py:495, :845`; `test_voice_protocol_v1.py:777`; `bench/71/gx10-1/gap_demo.py:234`; `bench/74/gx10-1/arms.py:96`, `cancel_sweep.py:46`; `bench/71/gx10-1/sequence-tests-against-serial-HEAD.txt:70-72` |
| `clause_lookahead=_count(get("BRAIN_CLAUSE_LOOKAHEAD"), 1)` | `config.py:223` | **lookahead-only** | the only `from_env` site |
| `_count()` helper | `config.py:37-49` | **lookahead-only** | `grep -n "_count(" config.py` → 2 hits: its own `def` at `:37` and the one call at `:223`. Nothing else in the repo uses it. Its docstring is entirely about `BRAIN_CLAUSE_LOOKAHEAD`. |
| doc line `config.py:40` ("Task 71: `BRAIN_CLAUSE_LOOKAHEAD` is the switch back") | `config.py:40-43` | **lookahead-only** | inside `_count`'s docstring |

### 2.2 Source: `brain/src/brain/gateway_voice/session.py`

Module level:

| item | file:line | class | notes / references |
| --- | --- | --- | --- |
| `PCM_START / PCM_CHUNK / PCM_END / PCM_STOP` + their comment | `:311-318` | **lookahead-only** | used only by `_PcmItem`, `_hold_*`, `_send_queue`, `_produce`, `_drain_pcm`. `PCM_STOP` 3 refs (`:318, :2528, :2768`). |
| `CLAUSE_BUFFER_MAX_S = 2.0` + comment | `:320-329` | **lookahead-only** | 4 refs: `:329`, `:2668` (`_pcm_budget`), `:418` (docstring), `bench/71/gx10-1/README.md` |
| `class _PcmItem` | `:332-388` | **lookahead-only** | 13 refs, all in `session.py`'s producer/sender/drain + `test_clause_lookahead.py` |
| `class _ClauseHold` (incl. `.drop()` `:443`) | `:390-450` | **lookahead-only** | 17 refs, all in `session.py` + `bench/71/gx10-1/mutant_a.py` |

`VoiceSession.__init__` fields (`:625-679`, the block is fenced by the comment
`# -- TASK 71: the clause of lookahead ---` at `:625`):

| field | file:line | class | references |
| --- | --- | --- | --- |
| `_sender` | `:627` | **lookahead-only** | `:627, :2421, :1013, :1020` (aclose) — 4 |
| `_pcm` | `:634` | **lookahead-only** | 39 hits, all inside the producer/sender/hold/drain/`_audio_pending` |
| `_held_pcm_bytes` | `:641` | **lookahead-only** | 14: `session.py` ×8, `tts.py:448` (TakeMark doc), `test_tool_turn_lookahead.py:812`, `test_clause_lookahead.py`, `bench/67/gx10-2/package.py:314,347,368,370` |
| `_holds` | `:648` | **lookahead-only** | 14 in `session.py`/tests — **not** `engine.py:590`'s `_holds` (D10) |
| `_sending_hold` | `:652` | **lookahead-only** | `:652, :2800, :2878, :2988` |
| `_producing` | `:660` | **lookahead-only** | 19: `session.py` ×7, `test_clause_lookahead.py` |
| `_ahead`, `_ahead_room` | `:664-665` | **lookahead-only** | 37 / 26 (incl. docstrings in `tts.py:429, :439-451`) |
| `_take` | `:675` | **lookahead-only** | `:675, :2484, :2996, :3151`; `test_clause_lookahead.py` |
| `_sending_clause` | `:679` | **lookahead-only** | `:679, :2799, :2877, :2927, :2998` |

Methods:

| symbol | file:line | class | references |
| --- | --- | --- | --- |
| `_lookahead` (property) | `:2389-2396` | **lookahead-only** | `:2414, :2463, :2493, :2483, :2532, :2911` |
| `_start_worker` — **the branch** | `:2398-2425` | **shared, must be simplified** | called at `:1873` (`_enqueue`) and `:2003` (`attach_driven`). After removal it spawns `_run_queue` unconditionally; the two call sites stay. |
| `_produce_queue` | `:2429-2528` | **lookahead-only** | spawned only at `:2422` |
| `_await_lookahead_room` | **`:2530-2535`** | **lookahead-only** | called only at **`:2464`** (**the brief says `:2485` / called `:2419` — both wrong, see §6**) |
| `_produce_one` | `:2537-2566` | **lookahead-only** | spawned only at `:2516` |
| `_produce` | `:2568-2663` | **lookahead-only** | awaited only at `:2560`. It is `_speak` minus the sending; `_speak` is the serial twin and stays. |
| `_pcm_budget` | `:2665-2668` | **lookahead-only** | `:2484, :2746, :2721` |
| `_hold_open` | `:2670-2683` | **lookahead-only** | `:2514` |
| `_hold_end` | `:2685-2704` | **lookahead-only** | `:2662, :3007` |
| `_hold_put` | `:2706-2711` | **lookahead-only** | `:2760` |
| `_hold_get` | `:2713-2721` | **lookahead-only** | `:2828` |
| `_hold_finished` | `:2723-2727` | **lookahead-only** | `:2879` |
| `_hold_pcm` | `:2729-2760` | **lookahead-only** | `:2624, :2630, :3316` |
| `_send_queue` | `:2764-2783` | **lookahead-only** | spawned only at `:2421` |
| `_send_clause` | `:2785-2905` | **lookahead-only** | `:2781`. **Every write it does has a twin in `_speak`** — see D19. |
| `_clause_done` | `:2907-2912` | **lookahead-only** | `:2727` |
| `_audio_pending` | `:2914-2927` | **lookahead-only** | `:2969` (a term of `_speech_pending`). Returns `False` when `_pcm is None`, i.e. always on the serial path. |
| `_drain_pcm` | `:2972-3007` | **lookahead-only** | `:3368` (in `_cancel_tts`) |
| `_flush_trim_to_hold` | `:3308-3316` | **lookahead-only** | `:2630, :2644, :2647` — all in `_produce`. The serial twin `_flush_trim` (`:3279`) stays. |
| `_send_frames(*, epoch=...)` **the parameter only** | `:3232` sig, `:3247`, `:3253` | **lookahead-only** | passed only at `:2860` and `:2876`, both in `_send_clause`. Serial callers `:3084` and `:3327` pass nothing. The docstring `:3235-3244` says so. |

Lookahead branches inside shared methods (these are **edits**, not deletions):

| site | file:line | what it is |
| --- | --- | --- |
| `aclose` — the `_sender` wait | `:1019-1025` | drop with `_sender` |
| `_cancel_tts` — `self._drain_pcm()` + its comment | `:3364-3369` | drop |
| `_cancel_tts` — the N-syntheses cancel set | `:3391-3415` | collapses back to cancelling `_current` alone |
| `_speech_pending` — the `_producing` / `_audio_pending` terms | `:2962-2969` | drop two terms, **keep the method** (D1) |
| `_trace_clause_start` — `clause.take, self._take = self._take, None` | `:3147-3152` | drop with `TakeMark` |
| `_maybe_finish_turn` docstring's task-71 paragraph | `:4299-4303` | reword; the `_speech_pending()` call at `:4305` stays |
| `_send_frames` docstring's task-71 paragraph | `:3235-3244` | reword |
| `_clause_trim` docstring, "two clauses … overlap on the lookahead path" | `:3272` | reword |
| `_pause_after` docstring, "the producer leaves it for the sender" | `:3298-3301` | reword |
| `_TtsItem.pause_applied_ms` docstring, "on the lookahead path … the PRODUCER" | `:288-293` | reword; the field stays (D6) |
| `DRIVEN_REPLY_STATE` doc mentioning `_cancel_epoch` | `:161` | unchanged (D4) |

### 2.3 Source: `brain/src/brain/gateway_voice/tts.py`

| item | file:line | class | references |
| --- | --- | --- | --- |
| `class TakeMark` (+ its 20-line header comment) | `:409-482` | **lookahead-only** | `session.py:114` (import), `:2481`; `ClauseMark.take` `:526`; `as_row` `:602`; `test_clause_lookahead.py:880` |
| `ClauseMark.take` field + its comment | `:520-526` | **lookahead-only** | written only by `_trace_clause_start` `:3151` |
| `"take"` key in `ClauseMark.as_row` | `:598-602` | **lookahead-only** | the `tts_trace` row's `take` object |
| `ClauseMark.t_first_sent_ms` / `t_last_sent_ms` (+ comment `:505-515`) | `:514`, `:515`; emitted `:592-593` | **lookahead-only** (see §6 item 5) | set only by `clause_first_sent`/`clause_last_sent`. **None on every live row since 2026-09-23 08:18:56Z.** No test asserts them. **Not** the totals field (D7). |
| `TtsTrace.clause_first_sent()` | `:751-761` | **lookahead-only** | `session.py:2859` only |
| `TtsTrace.clause_last_sent()` | `:763-766` | **lookahead-only** | `session.py:2864` only |
| `current_clause` ContextVar (+ comment `:874-883`) | `:884-886`; export `:115` | **lookahead-only** | `tts.py:703` (`_open`), `session.py:114, :2604, :2658` |
| `TtsTrace._open()` — the ContextVar line | `:703` | **shared, simplifies** | `_open` itself is read by `engine_request`, `engine_first_byte`, `chunk_received`, `clause_end`. After removal `_open` is `return self._clause`. **Keep `_open`.** |
| `clause_end`'s "only the clause the CURSOR points at closes it" guard | `:786-790` | **uncertain — see §3** | |
| doc-only lines naming the lookahead | `:413-417` (TakeMark header), `:506-513`, `:524`, `:755-758`, `:876-882` | **lookahead-only** | prose |
| `tts.py:1099` and `tts.py:1197` citing `tests/rules/test_tool_turn_lookahead.py` | `:1099`, `:1197` | **shared — path reference** | see D16 |

### 2.4 Tests

| file:test | line | class | note |
| --- | --- | --- | --- |
| `test_clause_lookahead.py` module docstring + `Sink`/`TracingTts`/`Reply`/`PacedTts` harnesses | `:1-405`, `:118`, `:212`, `:249`, `:1024` | **lookahead-only** | |
| `::test_the_next_clauses_request_leaves_before_this_clauses_last_frame` | `:413` | lookahead-only | |
| `::test_a_cancel_in_the_held_state_sends_no_held_frame` | `:457` | lookahead-only | |
| `::test_a_barge_during_clause_n_discards_the_held_clause_too` | `:509` | lookahead-only | |
| `::test_the_reply_after_a_cancel_gets_none_of_the_cancelled_ones_audio` | `:546` | **uncertain — §3** | |
| `::test_the_anchor_on_a_held_clause_lands_on_its_first_sent_frame` | `:604` | lookahead-only | |
| `::test_the_anchor_on_a_held_clause_is_not_dated_at_production` | `:651` | lookahead-only | |
| `::test_audio_end_waits_for_the_hold_not_only_for_the_task` | `:684` | lookahead-only | |
| `::test_a_socket_that_stops_reading_stops_the_producer` | `:738` | lookahead-only | |
| `::test_the_serial_path_is_still_there_at_lookahead_zero` | `:800` | **RECEIPT — §5** | the switch-back control |
| `::test_the_knob_reads_off_the_environment` | `:830` | **RECEIPT — §5** | goes with the knob |
| `::test_the_take_says_neither_…` / `…_text_…` / `…_room_…` | `:888`, `:915`, `:957` | lookahead-only | the `TakeMark` trio |
| `::test_the_producer_runs_ahead_when_the_socket_drains_at_the_engines_rate` | `:1085` | lookahead-only | the Part C fix's test |
| `::test_a_cancel_reaches_every_synthesis_not_only_the_newest` | `:1175` | lookahead-only | |
| `test_tool_turn_lookahead.py::test_a_tool_turn_still_calls_its_tool_with_one_clause_of_lookahead` | `:630` | lookahead-only | |
| `…::test_the_serial_path_takes_the_same_tool_turn` | `:715` | **RECEIPT — §5, D15** | |
| `…::test_the_tool_boundary_cancels_no_synthesis` | `:740` | lookahead-only | |
| `…::test_a_second_tool_turn_on_the_same_socket_still_calls` | `:771` | **uncertain — §3** | |
| `…::test_the_trim_delays_the_first_audio_by_no_more_than_one_frame` | `:868` | **SHARED — D13** | |
| `…::test_the_filler_is_heard_whole_at_the_live_state` | `:940` | **SHARED — D14** | |
| `test_clause_silence_trim.py` — 3 tests × `[1, 0]` | `:640`, `:676`, `:789` | **SHARED — D17** | |
| `test_voice_protocol_v1.py::test_tts_cancel_at_lookahead_zero_never_asks_for_the_queued_clause` | `:769-779` | **RECEIPT — §5**, then redundant | becomes a duplicate of the repaired `:741` test |
| `test_voice_protocol_v1.py::test_tts_cancel_before_any_audio_start_says_nothing` | `:741-767` | **SHARED — D18** | its weakened assertion at `:766` is repaired |

### 2.5 Docs

| file:line | says | class |
| --- | --- | --- |
| `docs/rules/turn-latency-invariants.md:160-169` | "**From task 71, READ THE GAP OFF THE SENT PAIR, NOT `t_end_ms`.** … the per-boundary gap is clause N's `t_last_sent_ms` to N+1's `t_first_sent_ms`" | **LIVE-BEHAVIOUR CLAIM → must change.** After removal those two fields are gone and the gap is read off `t_end_ms` again. |
| `docs/rules/turn-latency-invariants.md:454-470` | the park, the `=0` state, `session.py:2353` branches, `:2894-2909` serial loop, gate `:2905-2906` | **HISTORY, stays — but the three line numbers are already stale** (§6 item 6). Reword to past tense + add the results 78 Part C structural reason (B.2). |
| `docs/rules/turn-latency-invariants.md:179-183` | "which is why lookahead on the brain side changed nothing" | history, stays |
| `docs/rules/turn-latency-invariants.md:376-377` | the ON/OFF boundary table | history, stays |
| `docs/rules/voice-gateway.md` | **NOTHING.** `grep -rni lookahead docs/rules/` returns zero hits in this file. | **§6 item 4: task 84 B.2 says this file is updated in the same push. There is nothing in it to update.** |
| `docs/results/71-…`, `73-…`, `74-…`, `77-…`, `78-…`, `79-…` | records of past state | records — dated correction only if anything, never a rewrite |
| `docs/results/74-text-stall.md:132` | "`la` is `BRAIN_CLAUSE_LOOKAHEAD`; **0 is the live value** and 1 is the arm" | a live claim in a results file; after removal there is no such knob. Candidate for a dated correction line. |
| `docs/tasks/71-…:66`, `72-…:11`, `73-…:16,20,72,246`, `74-…:18`, `78-…:103` | briefs | historical, untouched |

---

## 3. Uncertain — and the check that settles each

| # | item | why uncertain | the check that settles it |
| --- | --- | --- | --- |
| U1 | `TtsTrace.clause_end`'s guard `if clause is self._clause:` (`tts.py:786-790`) | the comment says it is a TASK 71 FIX for two concurrent writers, but on the serial path `_open()` returns `self._clause` so the guard is always true — **unless** a `tts` frame arrives whose clause the cutter never saw | Revert the guard to the unconditional `self._clause = None` on a scratch copy and run `tests/rules/test_tts_trace.py` and `tests/rules/test_clause_emit_reason.py`. If both pass, it is lookahead-only. **Cheap to keep**; recommend keeping it either way. |
| U2 | `test_clause_lookahead.py::test_the_reply_after_a_cancel_gets_none_of_the_cancelled_ones_audio` (`:546`) | this is the epoch/barge invariant that mutants B and C were built for. It may hold a serial-path claim (`_drop` alone) worth keeping | Run it with `clause_lookahead=0` substituted. If it still passes and still bites (re-run mutant `bench/71/gx10-1/mutant_b.py`'s change on the serial path), rehome it into a serial-path cancel test rather than delete. |
| U3 | `test_tool_turn_lookahead.py::test_a_second_tool_turn_on_the_same_socket_still_calls` (`:771`) | its docstring calls itself "the one lookahead-shaped story left: state left behind by turn one", but the live failure it guards (two consecutive tool turns in one process) is not lookahead-specific | Re-parameterise at `lookahead=0` and run. If green, it is a serial-path regression test and stays. |
| U4 | `ClauseMark.t_first_sent_ms` / `t_last_sent_ms` as a **row schema** commitment | removing them changes the `tts_trace` row's key set, and invariant 8b's reading rule names them | Two parts. (a) `grep -rn "t_first_sent_ms" bench/ docs/` for any analysis script that reads the CLAUSE-level key — I found none outside `bench/71/gx10-1/gap_demo.py:341` (a comment). (b) Decide whether to keep them as permanently-`None` schema stubs. **Recommendation: keep them.** They cost nothing, `_speak` can set `clause_last_sent` for free, and invariant 8b's reading rule then survives the removal unchanged. This is a judgement for the Part B brief, not a fact. |
| U5 | `_audio_pending` (`:2914`) | it is a *named concept* ("audio made and not yet sent") that the serial path genuinely cannot have — but a future feature would want it back | Mechanical: after removal `_pcm is None` always, so it returns `False` unconditionally. Safe to inline into `_speech_pending` as a deleted term. Only uncertain in the sense that its docstring is the best statement of why `_speech_pending` exists; move that text rather than lose it. |
| U6 | `bench/67/gx10-2/package.py`'s fourth phase (`cancel_held`, `:272, :314, :343-370`) | it is task 67's offline harness on **gx10-2's** side of the tree, and it reads `session._held_pcm_bytes` by `getattr(..., 0)` | `getattr` with a default means it degrades to reporting 0, not to raising. Confirm by running the harness offline after the removal. It is gx10-2's file; a change to it is coordinated, never taken by this box. |

---

## 4. `docs/rules/` — history vs live behaviour, read separately

Only **one** rules file mentions the lookahead at all:
`docs/rules/turn-latency-invariants.md` (9 hits; `grep -rni "lookahead" docs/rules/`).

- **Documents it as LIVE behaviour (must change):** `:160-169` — the reading
  rule "READ THE GAP OFF THE SENT PAIR, NOT `t_end_ms`". This is a rule a
  future reader will follow against rows that will no longer have the fields.
- **Documents it as HISTORY (stays, possibly reworded, never emptied):**
  `:179-183` (why the lookahead changed nothing — the service's lock),
  `:376-377` (the ON/OFF boundary table, n=33 vs n=458),
  `:454-470` (the park, the two-sentences-both-true paragraph, the "3 percent
  tail is a different feature" line).
- `:462-465`'s three source line numbers are **already wrong** (§6 item 6) and
  should be corrected or dropped in the same edit.

`docs/rules/voice-gateway.md` does not mention the lookahead, the producer, the
sender, the hold or `_run_queue`. Its TTS section (`:166`, `:344`) describes the
Pi-side `streaming_tts.py` word-boundary hold and "sequential clause queue" —
which the removal makes *more* true, not less.

---

## 5. A.3 — the receipt: results 71's `=0` tests

**They all still exist and they all pass.** Run foreground on this tree at
`f8536d02`, 2026-09-24T03:0xZ:

    uv run pytest -p no:randomly --tb=short \
      "tests/rules/test_clause_lookahead.py::test_the_serial_path_is_still_there_at_lookahead_zero" \
      "tests/rules/test_clause_lookahead.py::test_the_knob_reads_off_the_environment" \
      "tests/rules/test_tool_turn_lookahead.py::test_the_serial_path_takes_the_same_tool_turn" \
      "tests/contract/test_voice_protocol_v1.py::test_tts_cancel_at_lookahead_zero_never_asks_for_the_queued_clause" \
      "tests/contract/test_voice_protocol_v1.py::test_tts_cancel_before_any_audio_start_says_nothing"
    → 5 passed, 2 warnings in 6.63s

| test | file:line | what results 71 says about it |
| --- | --- | --- |
| `test_the_serial_path_is_still_there_at_lookahead_zero` | `tests/rules/test_clause_lookahead.py:800` | §2: "Six of six sequence tests fail on the serial code; **the switch-back control passes**" (`bench/71/gx10-1/sequence-tests-against-serial-HEAD.txt`). It is *the* byte-identity receipt. |
| `test_the_knob_reads_off_the_environment` | `…:830` | the knob's parse, incl. `"-3" → 0` and `"yes" → 1` |
| `test_the_serial_path_takes_the_same_tool_turn` | `tests/rules/test_tool_turn_lookahead.py:715` | §10.4: "It passes at `clause_lookahead=1` **and at `=0`**" |
| `test_tts_cancel_at_lookahead_zero_never_asks_for_the_queued_clause` | `tests/contract/test_voice_protocol_v1.py:769` | `2f6e0f73`'s message: "the serial claim kept at lookahead=0, which **doubles as the switch back asserted as behaviour**" |
| `test_tts_cancel_before_any_audio_start_says_nothing` | `…:741` | the same commit: "a v1 contract test asserted the serial pipeline itself … now split". Its serial half is what gets restored. |

Second, wider baseline for Part B's before-and-after (same tree, same session):

    uv run pytest -p no:randomly --tb=line \
      tests/rules/test_clause_lookahead.py tests/rules/test_tool_turn_lookahead.py \
      tests/rules/test_clause_silence_trim.py tests/rules/test_tts_trace.py \
      tests/contract/test_voice_protocol_v1.py
    → 149 passed, 2 warnings in 62.36s

**The receipt is sound but it is narrower than B.1 assumes.** These five tests
prove the `=0` *branch* behaves as the pre-lookahead code. They do **not** prove
the post-removal source is byte-identical to the pre-lookahead source, because
`_run_queue`/`_speak` have been edited since by task 74 (`21d6232a`, the trim)
and task 80. The stronger check, and the one results 71 §2 used, is available:

    D=/dev/shm/task84-serial && mkdir -p $D && git archive 5ee00de0^ | tar -x -C $D
    diff $D/brain/src/brain/gateway_voice/session.py <post-removal session.py>

and the expectation is a diff that is task 74's and task 80's and nothing else.
**Name that diff in Part B rather than the five tests alone.**

---

## 6. What in the brief was WRONG when I checked it

1. **`_await_lookahead_room` line numbers.** The brief says "`session.py`,
   around `:2485`, called around `:2419`". It is **defined at `:2530`** and
   **called at `:2464`**. (`:2419`–`:2422` is `_start_worker`'s spawn pair;
   `:2483` is the `lookahead=` field of the `TakeMark` constructor.)
2. **`tests/rules/test_tool_turn_lookahead.py` is not a lookahead test file.**
   Two of its six tests (`:868`, `:940`) are **task 74's** trim rule tests, and
   `brain/.../tts.py` cites the file by path **twice** (`:1099`, `:1197`) as the
   source of the ordering rule that keeps `BRAIN_CLAUSE_TRIM_HEAD` off by
   default. `bench/74/gx10-1/arms.py:21` loads it by path as a module. It must
   be repaired and probably renamed, not deleted. (D13–D16.)
3. **The contract test is a repair, not a deletion.** `2f6e0f73` *weakened*
   `test_tts_cancel_before_any_audio_start_says_nothing` (`:766`) to
   accommodate the lookahead. Removing the feature lets the strict serial claim
   come back, and then `test_tts_cancel_at_lookahead_zero_never_asks_for_the_queued_clause`
   is a duplicate of it. A removal that just deletes the `=0` test loses the
   stronger assertion. (D18.)
4. **Task 84 B.2 names `docs/rules/voice-gateway.md`** as needing the lookahead
   entry reworded. **That file contains no mention of the lookahead at all.**
   Only `turn-latency-invariants.md` does.
5. **The brief's list omits the `tts_trace` row-schema items.** `ClauseMark.take`,
   `ClauseMark.t_first_sent_ms`, `ClauseMark.t_last_sent_ms`, `clause_first_sent`,
   `clause_last_sent` and the `"take"` key in `as_row` are all lookahead-only and
   all change the shape of a live ledger row. The brief names "a ContextVar
   trace cursor" but not the three fields it exists to protect. And
   `ClauseMark.t_last_sent_ms` shares its exact name with the pre-existing
   `TtsTrace.t_last_sent_ms` totals field, which must survive (D7).
6. **Three line numbers already stale in `docs/rules/turn-latency-invariants.md:463-465`.**
   It says the branch is at `session.py:2353` (actual **`:2398`**), the serial
   loop at `:2894-2909` (actual **`:3009-3024`**) and its gate at `:2905-2906`
   (actual **`:3020-3022`**). Results 71 §2 carries the same stale `:2353`.
   Fix these in the same edit.
7. **`_count()` was not in the brief's list** and is lookahead-only
   (`config.py:37-49`, one call site).
8. Not wrong, but worth recording: **`BRAIN_CLAUSE_TRIM_HEAD` reads `0` in the
   live process** (`pid 3485469`), where the handoff of 2026-09-23 19:45Z and
   `test_the_filler_is_heard_whole_at_the_live_state`'s docstring both describe
   it as `1`. The env file has it set (`grep -c` → 1; value not read). Outside
   this brief's scope; flagged because a doc line describing a live knob is a
   claim about a live system.

---

## 7. A.2 — the tail window, and the stranded knobs

### 7.1 Does anything of the rolling tail window remain?

**No. Nothing remains in any source, test or deploy file.**

| symbol | hits outside `docs/` and `bench/` | verdict |
| --- | --- | --- |
| `_roll_tail` | **0** (`grep -rn "_roll_tail" .` → `docs/results/74-text-stall.md:322`, `docs/HANDOFF-PLANNING-SESSION.md:97`, `docs/tasks/84-dead-code.md:17` only) | gone |
| `CLAUSE_TRIM_POSTROLL_MS` | **0** (`grep -rn "POSTROLL"`: only `perception/src/perception/sev.py`'s unrelated `POSTROLL_S`, and prose in `docs/`, `tests/rules/test_tool_turn_lookahead.py:387,653,872`, `test_clause_silence_trim.py:528`) | gone |
| `tail_trim_ms` (the old field name) | **0** | replaced by `tail_ms` + `pause_applied_ms` (`CLAUSE_TRIM_FIELDS`, `tts.py:1082-1090`) |

The replacement is in place and documented at `tts.py:1072-1076`: "**There is no
post-roll any more.** One existed to keep 40 ms of the release ramp when the
tail was CUT; nothing is cut now … a constant that no arithmetic applies is a
label rather than a number." `CLAUSE_TRIM_TAIL_MAX_MS = 400` survives with a
**new meaning** — the bound on the *measured* tail — and must not be removed
(D11). The only residue is **prose in tests and docs that still describes the
440 ms rolling window as the thing being regressed against**
(`test_tool_turn_lookahead.py:387, :653, :872`, `test_clause_silence_trim.py:528`,
`docs/results/74-text-stall.md:322`); that prose is correct as history and is
what those regression tests exist to guard. **Leave it.**

### 7.2 Stranded knobs — one, and only one

| knob | in the live process (`pid 3485469`, one name grepped from `/proc/PID/environ`) | in `~/.config/hexapod/brain.env` (`grep -c '^NAME='`, count only) | verdict |
| --- | --- | --- | --- |
| **`BRAIN_CLAUSE_LOOKAHEAD`** | `BRAIN_CLAUSE_LOOKAHEAD=0` | **1** | **STRANDED after Part B.** Its only remaining value is the one that selects the code that stays. The env line must be removed in the same push (B.3), with the backup and comment. |
| `BRAIN_CLAUSE_TRIM` | unset (code default ON, `tts.py:1092`) | **0** | not stranded — the trim is live and the kill switch is deliberate |
| `BRAIN_CLAUSE_TRIM_HEAD` | `BRAIN_CLAUSE_TRIM_HEAD=0` | **1** | not stranded — the head hold is a real live lever (see §6 item 8) |
| `BRAIN_FIRST_CLAUSE_RELEASE` | `BRAIN_FIRST_CLAUSE_RELEASE=event` | **1** | not stranded — task 74's, live |
| `BRAIN_TTS_TRACE` | `BRAIN_TTS_TRACE=1` | **1** | not stranded — the trace is the instrument every latency read uses |

No other knob loses its feature to this removal. `deploy/` contains **no**
reference to `BRAIN_CLAUSE_LOOKAHEAD` (`grep -rn CLAUSE_LOOKAHEAD deploy/` → 0),
so no unit file changes.

**One more item, owed since results 71 and still open:** the brain's boot line
prints `decode_pacing` and nothing about the speech pipeline's shape
(`brain/src/brain/app.py:1093-1133`, `log_decode_pacing`). `clause_lookahead`
has never been logged at start — results 71 recorded that as an accepted item
for "the next brain publish". After the removal there is nothing to log, which
closes the item by deletion rather than by doing it. Say so in results 84.

---

## 8. Counts

| class | count |
| --- | --- |
| **lookahead-only** items (symbols, fields, constants, classes, tests, doc lines) | **58** |
| **shared** items a removal would touch (the do-not-remove list plus the shared methods needing edits) | **22** do-not-remove rows + **11** shared sites edited in place |
| **uncertain** | **6** (U1–U6) |

Removal list, by file:

- `brain/src/brain/gateway_voice/config.py` — 4 items (one dataclass field, one
  `from_env` line, `_count`, its docstring)
- `brain/src/brain/gateway_voice/session.py` — 4 module-level (2 constants
  groups, 2 classes), 10 `__init__` fields, 19 methods, 11 in-place edits
- `brain/src/brain/gateway_voice/tts.py` — 1 class, 4 fields, 2 methods, 1
  ContextVar, 1 `as_row` key, 1 `_open` line, 5 doc blocks
- `tests/rules/test_clause_lookahead.py` — 13 of 15 tests plus the harness;
  2 tests are receipts to rehome (§5)
- `tests/rules/test_tool_turn_lookahead.py` — 3 of 6 tests; **the file stays**
- `tests/contract/test_voice_protocol_v1.py` — 1 test folds into another
- `tests/rules/test_clause_silence_trim.py` — 3 parametrisations collapse
- `docs/rules/turn-latency-invariants.md` — 1 live-behaviour block to change,
  4 history blocks to reword, 3 stale line numbers to fix

Nothing in `deploy/`. Nothing in `docs/contracts/`, `REWRITE-PLAN.md` or
`DESIGN-SUMMARY.md` (`grep -rni "lookahead|task 71"` → 0 hits in all three).
Nothing in `bench/` is edited; `bench/71/`, `bench/74/` and
`bench/67/gx10-2/package.py` become non-re-runnable and that is recorded.

---

## 9. Method, and what a reader should distrust

- Every count above is the output of a `grep` whose hits were then **read**.
  The hits judged irrelevant are named with their reason in D22 (STT and MTP
  "lookahead", 25 hits), D9/D10 (`_hold`/`_holds` collisions, 6 hits), D7
  (`t_last_sent_ms` collision, 9 hits) and the seven `…_holds` /`…holds`
  test-name false positives in `test_yield.py:243`,
  `test_promise_history_cut.py:27,397`, `test_gaze_consumer.py:338`,
  `test_body_gaze_relay.py:509`, `test_perception_part_d.py:677`,
  `test_decode_pacing.py:1438`.
- Line numbers are from this tree at `f8536d02`, re-confirmed valid at
  `71d63658` (neither intervening commit touched `brain/` or `tests/`). Three separate documents
  already carry stale line numbers for this code (§6 item 6), so Part B should
  re-derive rather than trust these.
- The `=0` tests were **run**, not reasoned about; the commands and their output
  are in §5.
- No source file was edited. No file was deleted. `git diff --stat HEAD` is
  empty and `git status --porcelain` at 03:14Z reads exactly one line,
  `?? bench/84/` — this file. Nothing was staged, committed or pushed; no
  process was signalled or restarted; no `.env` value was read or printed.
