# Brain swallow-handler census, classified

This file classifies the 131 handlers in `brain_invisible.txt`. The tree read
was `fbb65a6` (2026-09-30T04:12:39Z). Nothing in the repo was changed and
nothing was run.

To classify each handler I read its body, its function and the callers its
outcome reaches. Every file:line below is a line I read in that tree. Anything
I inferred from reading and did not run is marked as inferred.

**Record writes have no class of their own.** The brief's six classes do not
cover a failed ledger or state write that decides nothing. Those handlers are
filed under TOOL/PROBE/READ and marked `record-write:`. Some of them are
load-bearing the same way `history.reseed_row` was; those are listed after the
ranking.

**The input list is wrong in 12 places.** Twelve handlers it calls invisible
already reach the deployed log or a published error field, because they report
through a helper that the input's scan did not follow:
- `rest_watch._fault` calls `log.exception` (rest_watch.py:318-321). That
  covers 7 rows: :188, :195, :206, :227, :252, :309 and :335.
- `gaze_relay._log_once(..., logging.ERROR)` covers :624 and :762.
- `turn_end.commit_failed` logs a WARNING (turn_end.py:385). That covers
  session.py:3189 and turn_end.py:505.
- `integrations/base.py:413` hands the exception text to the
  `state.integration` row.

One row is already instrumented: app.py:4424 calls `_record_swallow` at :4441.

**How I used the counter rule.** I applied it as 113 B.7 did. A counter or a
verdict string saying that a read failed still qualifies. OWN-INSTRUMENT means
the exception's identity or text reaches something a reader sees.

## 1. All 131 rows

| # | path:line | function | class | reason |
|---|---|---|---|---|
| 1 | app.py:433 | disk_snapshot | RETURNS | `None`, which `compare_lock_to_engine` keeps distinct from "disagree" (docstring :423-427) |
| 2 | app.py:482 | engine_identity | OWN-INSTRUMENT | exception text into `out["error"]`, `reachable: False` on the boot identity row |
| 3 | app.py:513 | lock_tier_a | OWN-INSTRUMENT | exception text into `out["error"]` |
| 4 | app.py:606 | _git | OWN-INSTRUMENT | exception text into `out["error"]` |
| 5 | app.py:2841 | _prefix_cache_totals | TOOL/PROBE/READ | `/metrics` probe for the warm row; `None` is "no reading" |
| 6 | app.py:3558 | _on_turn_row | DECIDES-LOOP | a store read failure skips scheduling the per-turn seal (:3568-3569 never reached); stops work; the Brain itself |
| 7 | app.py:4009 | _speech_held | DECIDES-LOOP | unreadable valve reads "not held", so the summariser (:3724) proceeds under speech; keeps work; Brain |
| 8 | app.py:4030 | _speech_hold | DECIDES-LOOP | falls back to `_admission_hold` (admission-only valve, :1634-1635), so the scheduler's speaking hold is dropped for warm, seal and summariser; keeps work; Brain |
| 9 | app.py:4076 | _defer_warm | DECIDES-LOOP | `held()` raises: warm runs now instead of deferring; keeps work; Brain |
| 10 | app.py:4097 | _defer_warm | DECIDES-LOOP | `on_release` raises: `armed=False`, pending dropped, warm now (:4099-4105); keeps work; Brain |
| 11 | app.py:4145 | _defer_per_turn_seal | DECIDES-LOOP | `held()` raises: seal now instead of deferred; keeps work; Brain |
| 12 | app.py:4155 | _defer_per_turn_seal | DECIDES-LOOP | `on_release` raises: seal now, no backstop armed (:4157-4160); keeps work; Brain |
| 13 | app.py:4412 | _persist_summary | TOOL/PROBE/READ | record-write: `state.history.summary.*`; the region keeps it, and a restart pays the condensation again (docstring :4381-4387) |
| 14 | app.py:4424 | _record_history_row | ALREADY | `_record_swallow(SWALLOWED_SITE_HISTORY_ROW)` at :4441 |
| 15 | app.py:4307 | _run_pending_warms | DECIDES-LOOP | drops this deferred warm and goes on to the next; low reach, since `warm_prefix`'s own outer handler (:2778-2792, `context.warm_outer`) swallows first |
| 16 | app.py:4372 | _later | DECIDES-LOOP | ends the summary retry chain with no re-arm (:4359-4369 skipped); under silence nothing restarts it (:4352-4355); stops work; Brain |
| 17 | body/gaze_relay.py:624 | poll | OWN-INSTRUMENT | `counters.unreadable`, `last_error` text, ERROR via `_log_once` (:627) |
| 18 | body/gaze_relay.py:762 | _refuse | OWN-INSTRUMENT | `refused_schema`, `last_refusal` text, ERROR via `_log_once` (:765) |
| 19 | body/gaze_relay.py:818 | stop | TOOL/PROBE/READ | teardown join |
| 20 | body/hub.py:202 | pump | DECIDES-TURN | decides the client is dead and stops draining its queue, but the client stays registered until the receive loop ends (server.py:392, unregister at :428); stops work |
| 21 | body/mute.py:224 | set | TOOL/PROBE/READ | record-write: the `knobs` mirror, the console's view; the state row is already written (:217) |
| 22 | body/rest_watch.py:188 | tick | OWN-INSTRUMENT | `_fault` → `log.exception` + `errors`/`last_error` in `/health.rest_watch` (app.py:4769) |
| 23 | body/rest_watch.py:195 | tick | OWN-INSTRUMENT | same `_fault` |
| 24 | body/rest_watch.py:206 | tick | OWN-INSTRUMENT | same `_fault` |
| 25 | body/rest_watch.py:227 | tick | OWN-INSTRUMENT | same `_fault` |
| 26 | body/rest_watch.py:309 | _write_row | OWN-INSTRUMENT | same `_fault` |
| 27 | body/rest_watch.py:315 | _tau_s | RETURNS | `None` into the row's `tau_s` field |
| 28 | body/rest_watch.py:252 | tick | OWN-INSTRUMENT | same `_fault` |
| 29 | body/rest_watch.py:335 | run | OWN-INSTRUMENT | same `_fault` |
| 30 | body/sfx.py:715 | _person_cut_it_off | DECIDES-TURN | "not the person's cut", so the run is not latched as clobbered (:465-466): one extra chirp; keeps work; no Brain |
| 31 | console/api.py:727 | _named_pid | TOOL/PROBE/READ | console read |
| 32 | console/danger.py:237 | run_wipe | OWN-INSTRUMENT | `ERROR <type>: <msg>` into the wipe log, plus `WIPE_FAILED` |
| 33 | console/danger.py:293 | _call | TOOL/PROBE/READ | console daemon call; returns `(None, error text)` |
| 34 | console/domain_views.py:253 | objects | TOOL/PROBE/READ | console read |
| 35 | console/domain_views.py:456 | _state_body | TOOL/PROBE/READ | console read (records the absent reason) |
| 36 | console/events.py:451 | hook | TOOL/PROBE/READ | console event tap on store writes |
| 37 | console/events.py:402 | broadcast | TOOL/PROBE/READ | console publish of a frame |
| 38 | console/events.py:239 | publish | TOOL/PROBE/READ | console subscriber offer |
| 39 | console/health.py:177 | probe_http | TOOL/PROBE/READ | probe; error type in the returned dict |
| 40 | console/mind_views.py:86 | _state | TOOL/PROBE/READ | console read |
| 41 | console/mind_views.py:511 | _mark | TOOL/PROBE/READ | console fallback when `mind` is absent |
| 42 | console/perception_views.py:244 | _state | TOOL/PROBE/READ | console read (records missing) |
| 43 | console/perception_views.py:258 | _provisional | TOOL/PROBE/READ | console read |
| 44 | console/prompt_views.py:86 | tools_now | TOOL/PROBE/READ | console read |
| 45 | console/pulls.py:145 | record | TOOL/PROBE/READ | console pull-counter instrument |
| 46 | console/pulls.py:207 | _write | TOOL/PROBE/READ | record-write: pull-counter ledger row (`flush_errors` counted) |
| 47 | console/series_views.py:120 | _event_rows | TOOL/PROBE/READ | console chart fallback query |
| 48 | context/align.py:263 | block_size_from_metrics | TOOL/PROBE/READ | probe; no longer read at startup (docstring :246-253) |
| 49 | context/align.py:370 | _scrape_metrics | TOOL/PROBE/READ | `/metrics` probe; returns `None` |
| 50 | context/assembly.py:590 | _state | RETURNS | `None`, and the live blocks render the key as absent (cannot be told apart from no row) |
| 51 | context/assembly.py:616 | room_and_gist | RETURNS | entities `[]`, and the room block renders without entities |
| 52 | context/assembly.py:1295 | _record_prompt | TOOL/PROBE/READ | console prompt ring |
| 53 | context/blocks.py:166 | render_now | DECIDES-TURN | bad or wrong-typed tz falls back to the box's local zone (UTC), so the `## Now` block (assembly.py:1148) tells the model the wrong time; keeps work; pure function |
| 54 | context/history.py:2109 | boundary_seq | DECIDES-TURN | returns 0, and `refresh` then RESETS the region (:2186-2188; `reset` :1167-1200 clears entries, summary and seal while `last_row_id` stays, :1179); keeps work; no Brain |
| 55 | context/history.py:2132 | summary_row | RETURNS | `None`, and `adopt_summary` skips (:2149-2151) |
| 56 | context/history.py:2198 | refresh | DECIDES-TURN | returns 0, which the caller discards (assembly.py:946), so the turn is built on a history missing its newest rows; keeps work |
| 57 | context/history.py:2289 | _tool_loop_row | RETURNS | `None`, and the turn renders without its tool calls |
| 58 | context/prelude.py:298 | prelude_for_store | DECIDES-TURN | the prelude's service day comes from the clock, not the boundary row (:295, :300-307); low; keeps work |
| 59 | context/prelude.py:311 | prelude_for_store | DECIDES-TURN | the prelude renders with `session_id=None`; low; keeps work |
| 60 | context/self_block.py:472 | _quiet | DECIDES-TURN | quiet hours judged in the box's local hour, so the durable-intent Self line (:359) is shown or hidden seven hours off; keeps work; pure function |
| 61 | context/self_block.py:410 | compose | DECIDES-TURN | one Self line silently absent from the prompt; low; keeps work |
| 62 | context/tokenizer.py:186 | _calibrate | TOOL/PROBE/READ | build-time calibration; overhead 0 is used only on the 400-fallback path (:111-114, :199-202) |
| 63 | context/views.py:597 | _self_rows | TOOL/PROBE/READ | `SELF.md` export view |
| 64 | context/views.py:634 | _provisional | TOOL/PROBE/READ | export view |
| 65 | context/warm_loop.py:326 | open_mics | DECIDES-LOOP | returns 0, which means `HELD_NO_VOICE` (:283-284), so the periodic warm is held; stops work; `self.brain` |
| 66 | context/warm_loop.py:348 | runs_in_flight | DECIDES-LOOP | returns 1, which means `HELD_RUN_IN_FLIGHT` (:289-290); deliberately fails closed; stops work; `self.brain` |
| 67 | context/warm_loop.py:443 | _counters_now | TOOL/PROBE/READ | `/metrics` probe; `cache_deltas` handles `None` |
| 68 | context/warm_loop.py:457 | _read_counters | TOOL/PROBE/READ | same probe |
| 69 | context/warm_loop.py:207 | provide | TOOL/PROBE/READ | row provider probe |
| 70 | context/warm_loop.py:434 | _counters_now | TOOL/PROBE/READ | same probe |
| 71 | engine_boot.py:54 | read_boot | OWN-INSTRUMENT | `reason` field carries the exception type |
| 72 | gateway/gateway.py:640 | _check_ambient_hold | DECIDES-TURN | an ambient call is ADMITTED under the robot's speech at the one enforcement point of 6.1; keeps work; has `self.ledger` (:514) |
| 73 | gateway_voice/driven.py:519 | _is_barge | DECIDES-TURN | "not a barge", so `floor.barge` is not called (:371-382) and the audible reply is not silenced; keeps work |
| 74 | gateway_voice/floor.py:169 | _live | DECIDES-TURN | holder treated as gone: dropped and the queue promoted (:180-193); queued speakers that raise are discarded with no line; evicts |
| 75 | gateway_voice/session.py:1268 | send | DECIDES-TURN | frame treated as sent; low; keeps work |
| 76 | gateway_voice/session.py:1493 | _attach_diarization | TOOL/PROBE/READ | stub guard around a record |
| 77 | gateway_voice/session.py:2575 | _speak | OWN-INSTRUMENT | `send_error(ERROR_TTS_BACKEND, text)` to the Pi (:2578) + `trace.clause_end(error=failure)` (:2584) |
| 78 | gateway_voice/session.py:3189 | _commit | OWN-INSTRUMENT | `commit_failed` logs a WARNING (turn_end.py:385) and emits `engine_send_failed` |
| 79 | gateway_voice/session.py:1601 | _close_diarization_record | TOOL/PROBE/READ | stub guard; the diarization record is not written |
| 80 | gateway_voice/session.py:2769 | _send_frames | DECIDES-TURN | the rest of the clause is skipped and `_pcm_bytes` stops counting, while the clause trace ends with no error (:2584); low; keeps work |
| 81 | gateway_voice/stt.py:643 | aclose | TOOL/PROBE/READ | close |
| 82 | gateway_voice/turn_end.py:505 | _finalize | OWN-INSTRUMENT | `commit_failed` WARNING (:385), and the partial is emitted as the final |
| 83 | integrations/base.py:413 | probe_once | OWN-INSTRUMENT | `ProbeOutcome.down(text)` → `apply` → `state.integration.*` `last_error` |
| 84 | integrations/briefing.py:155 | _host | RETURNS | sanitised string |
| 85 | integrations/roon.py:108 | __call__ | TOOL/PROBE/READ | closes the probe socket |
| 86 | integrations/roon.py:181 | __call__ | RETURNS | `{ok: False, reason}` |
| 87 | mind_loop/brief.py:180 | _alive_preoccupations | RETURNS | `[]` when `mind` is not importable |
| 88 | mind_loop/brief.py:193 | _bare | RETURNS | `None` |
| 89 | mind_loop/deliver.py:449 | recent_tool_calls | RETURNS | `[]`, and grounding lacks its "you DID" lines |
| 90 | mind_loop/deliver.py:535 | grounding_block | DECIDES-LOOP | the inner voice's grounding is rendered without the conversation (or as ""); keeps work; low |
| 91 | mind_loop/deliver.py:613 | await_terminal | DECIDES-LOOP | text "" means the proposer's output is parsed as empty and the proposal is lost (loop.py:601-606); stops work |
| 92 | mind_loop/deliver.py:600 | await_terminal | RETURNS | one poll lost and retried; if it persists, `state=PENDING` at the deadline |
| 93 | mind_loop/reflective.py:401 | held | DECIDES-LOOP | "not held", so the reflective Tier call proceeds (:503-507, :727-729); the gateway re-checks at :640; keeps work |
| 94 | mind_loop/residents.py:622 | last_turn_at | DECIDES-LOOP | `None` reads as "never spoke", so `idle_push_due` returns "lull" or "reflective open" (:636-637, :662-668) and route's conversing test fails (mind/route.py:290-291); keeps work |
| 95 | mind_loop/route_effects.py:229 | context_for | DECIDES-LOOP | rest `None` → `resting_depth` 0.0 (mind/route.py:306-307), so the route acts as awake; keeps work |
| 96 | mind_loop/route_effects.py:402 | _raw_state | RETURNS | `None`, and `spike_curiosity` returns False |
| 97 | mind_loop/route_effects.py:418 | spike_curiosity | RETURNS | False, and `done["spiked"]` is absent from the decision row (:517-518) |
| 98 | scheduler/hold.py:182 | held | DECIDES-LOOP | admission raising reads "not externally held"; if it was held on the last call, `released` fires the release waiters (:184-189); keeps work |
| 99 | scheduler/nightly.py:365 | target_date | DECIDES-LOOP | `fire = at`, so a catch-up after 04:00 targets the new day (mind/nightly.py:270-277); keeps work |
| 100 | store/server.py:365 | _dispatch | OWN-INSTRUMENT | error reply `{type, message}` to the client |
| 101 | tools/camera.py:207 | onset_state | TOOL/PROBE/READ | camera tool; the detail carries `NOT_BUSY_UNREADABLE` (twin of perception's `speech_onset._verdict`) |
| 102 | tools/deep_think.py:161 | tick | TOOL/PROBE/READ | tool progress hook |
| 103 | turn/engine.py:1064 | _reply_audible | DECIDES-TURN | "not audible", so the merge omits `MERGE_CUTOFF_DIRECTIVE` (:998, :1016-1020); keeps work; mostly shadowed by #127 |
| 104 | turn/engine.py:1101 | _abort_ambient_for | DECIDES-TURN | the in-flight ambient call is not aborted and `[]` is discarded (:742); keeps work |
| 105 | turn/engine.py:1493 | _epoch_and_seq_for_speaker | RETURNS | `(None, None)`, and the caller logs a WARNING that "no turn" exists (:1576-1583): visible, but it names the wrong cause |
| 106 | turn/engine.py:1632 | label_for | DECIDES-TURN | tag instead of bound name: `run.speaker_label` (:1664) and `_bound_name` → None (:935-936), so no merge veto; keeps work |
| 107 | turn/engine.py:1865 | _face_ledger | TOOL/PROBE/READ | record-write: face-binder ledger row |
| 108 | turn/engine.py:2028 | _binding_disagrees | DECIDES-TURN | no veto, so the enrolment-wake extraction proceeds (:2035-2037 skipped); keeps work |
| 109 | turn/engine.py:2337 | _enrolment_wake_ledger | TOOL/PROBE/READ | record-write: `enrolment_wake` row |
| 110 | turn/engine.py:2709 | _disarm_echo | TOOL/PROBE/READ | record-write: `echo_suppressed` row (INFO already logged at :2684) |
| 111 | turn/engine.py:3853 | _note_room_block | TOOL/PROBE/READ | record: the run's room/scene measurement fields keep their defaults |
| 112 | turn/engine.py:3987 | _not_offered | TOOL/PROBE/READ | record-write: `tool_not_offered` row (WARNING already logged at :3974) |
| 113 | turn/engine.py:3695 | _fold_state | TOOL/PROBE/READ | record: a null field in the request row |
| 114 | turn/fixups.py:335 | fix_turn | DECIDES-TURN | transcript fixups skipped and the raw text proceeds; low; `pragma: no cover` |
| 115 | turn/gates.py:480 | read_room | RETURNS | `None`, which `presence_decision` reads as "no-perception" and responds (:498-499); the trace records `presence:no-perception`, conflated with a real absence |
| 116 | turn/gates.py:823 | save | TOOL/PROBE/READ | record-write: `state.rest`, sole writer (load-bearing, see section 3) |
| 117 | turn/gates.py:850 | load | DECIDES-LOOP | boot: rest state lost, starts awake; keeps work |
| 118 | turn/gates.py:1436 | _presence | DECIDES-TURN | ADMIT: `presence:fail-open` goes into the trace, the gate row and `runs.gate` (:1405-1414, :1392), but not the exception; keeps work |
| 119 | turn/gates.py:1469 | _rest | DECIDES-TURN | ADMIT while resting (`rest:fail-open`); keeps work |
| 120 | turn/gates.py:1565 | _floor | DECIDES-TURN | ADMIT (`floor:fail-open`); keeps work |
| 121 | turn/gates.py:1574 | _busy | DECIDES-TURN | "idle", so the classifier is consulted mid-reply (:1516-1519) and the detail reads "none" instead of "mid-reply" (:1537); keeps work |
| 122 | turn/gates.py:1638 | _classify | RETURNS | `None`, and the margin decides (:1543-1546); a timeout or `GatewayError` would log INFO, this path logs DEBUG |
| 123 | turn/gates.py:1672 | _exchange_tail | RETURNS | `[]` classifier garnish |
| 124 | turn/gates.py:1713 | on_terminal | DECIDES-TURN | the turn-end rest wake, settle, frame and save are abandoned at the step that raised (:1695-1712); stops work |
| 125 | turn/gates.py:1756 | _record | TOOL/PROBE/READ | record-write: the gate row, "where a drop is recorded" (:1724-1725); load-bearing |
| 126 | turn/gates.py:1770 | _room_seen | TOOL/PROBE/READ | record only (`turn.room_seen`, :1284) |
| 127 | turn/heard.py:282 | speaking | DECIDES-TURN | "not speaking", which feeds `_reply_audible` (engine.py:1063) and `Heard.while_speaking` (:234); keeps work |
| 128 | turn/why.py:526 | find_turn_marks_id | RETURNS | `None`, so no marks join |
| 129 | turn/why.py:555 | write_row | TOOL/PROBE/READ | record-write: why rows |
| 130 | voice_admission.py:35 | busy | DECIDES-TURN | onset state unreadable, so admission falls through to the engine check alone; `read_errors` counted (published `/health.voice_admission`, :79 / app.py:4697); keeps work; `self.brain` |
| 131 | voice_admission.py:40 | busy | DECIDES-TURN | NOT BUSY outright: warms and ambient work admitted and never aborted; same counter; keeps work; `self.brain` |

**Counts per class:**

| class | count |
|---|---|
| DECIDES-TURN | 27 |
| DECIDES-LOOP | 19 |
| RETURNS | 19 |
| OWN-INSTRUMENT | 19 |
| TOOL/PROBE/READ | 46 (of which 13 are record writes) |
| ALREADY | 1 |
| total | 131 |

## 2. DECIDES-TURN and DECIDES-LOOP, ranked

The ranking weighs four things, in this order:
- the size of what the decision does unseen;
- which way it decides (keeping work going ranks above stopping it);
- whether it is reachable in production;
- whether a recorder is already in hand.

1. **voice_admission.py:40 `busy` (DECIDES-TURN).**
   - What it decides: NOT BUSY.
   - Where that goes: `run_warm` gates on it (:52-54) and polls it at `POLL_S` = 0.05 s to abort a warm (:57-65). The periodic warm guard reads it (warm_loop.py:285-288), and so do app.py:2605, :2668 and :2718.
   - How it reaches every valve: it is installed as `admission` on every `SpeechHold` (app.py:1635, :2025, :2348, :4023, :4028).
   - Direction: keeps work going. The warms and ambient work it admits are never aborted.
   - Visibility: only `read_errors` counts it.
   - Recorder: it holds `self.brain`, so `self.brain._record_swallow` is one line away.
   - Caveat: it is polled at 20 Hz, so its row must be first-per-episode or rate-limited.
2. **context/history.py:2109 `boundary_seq` (DECIDES-TURN).**
   - What it decides: returns 0 on one store exception.
   - What that causes: `refresh` compares it to `history.boundary_seq` (:2186-2188) and calls `reset(0)`. `reset` clears entries, the summary, and the seal and fold counters (:1167-1200), but keeps `last_row_id` (:1179), so those turns are never re-read. The next real read resets again, and `adopt_summary` puts back only the persisted summary (:2139-2151, :1862-1881).
   - Effect, by my reading: the day's un-summarised conversation leaves the prompt until a restart, and the prefix cache misses. I did not drive this case.
   - Direction: keeps work going. The turn proceeds with amnesia.
   - Recorder: `HistorySource` holds `store` and `log`, so a recorder must be injected.
3. **gateway/gateway.py:640 `_check_ambient_hold` (DECIDES-TURN).**
   - What it decides: a broken valve means the ambient call proceeds. This is the one enforcement point of REWRITE-PLAN 6.1 (docstring :597-630).
   - Direction: keeps work going, with Tier A contention under his reply.
   - Recorder: the gateway already writes ledger rows through `self.ledger` (:514, `write_row` :808).
4. **gateway_voice/driven.py:519 `_is_barge` (DECIDES-TURN).**
   - What it decides: "not a barge", so `await floor.barge(...)` (:371-382) never runs and the audible reply is not silenced when Ryan cuts in.
   - Direction: keeps work going. The robot talks over him.
   - Recorder: none in hand; one would be injected into the observer.
5. **body/hub.py:202 `pump` (DECIDES-TURN).**
   - What it decides: the client is dead, so the pump task returns.
   - Why that matters: the client stays registered, because `hub.unregister` runs only in the receive loop's `finally` (server.py:428). A send that raises on a live socket therefore leaves the Pi receiving nothing while frames queue. The overflow latch then aborts runs (hub.py:157). I inferred this from reading and did not drive it.
   - Direction: stops work, at DEBUG.
   - Recorder: injected via `pump`'s caller at server.py:392.
6. **turn/gates.py:1436, :1469, :1565 `_presence`, `_rest`, `_floor` fail-open (DECIDES-TURN, three sites).**
   - What they decide: ADMIT.
   - What is recorded: the verdict `*:fail-open` reaches the trace, the gate ledger row (:1731-1755) and `runs.gate` (:1392). The exception does not. This is the 113 B.7 case: a verdict string, not an identity.
   - Direction: keeps work going.
   - Recorder: `GateStack` holds `store` and `writer`.
7. **turn/engine.py:1101 `_abort_ambient_for` (DECIDES-TURN).**
   - What it decides: nothing is aborted, and the `[]` is discarded (:742).
   - Cost: the docstring's measured penalty, TTFT p50 3,017 against 571 ms (:1074-1076).
   - Direction: keeps work going.
   - Recorder: `RunEngine` holds `store` and `writer`.
8. **mind_loop/residents.py:622 `last_turn_at` (DECIDES-LOOP).**
   - What it decides: `None` reads as "never spoke". `idle_push_due` then returns "lull" or "reflective open" (:662-668, :636-637), and `route.py:290-291`'s conversing check fails.
   - Direction: keeps work going. The inner voice can push into a live conversation.
   - Recorder: a module function; needs injection.
9. **scheduler/hold.py:182 `SpeechHold.held` (DECIDES-LOOP).**
   - What it decides: not externally held. If admission was held on the previous call, `released` fires `_fire_release_waiters("voice admission released")` (:184-189), so deferred warms and seals run mid-speech.
   - Direction: keeps work going.
   - Reach today: shielded, because today's admission (#1) swallows its own errors.
   - Recorder: the Brain already assigns `admission` onto this object, and a recorder can travel the same way.
10. **turn/engine.py:2028 `_binding_disagrees` (DECIDES-TURN).**
    - What it decides: no veto, so the enrolment-wake extraction proceeds even though the voice's binding named a different face.
    - Direction: keeps work going. This is the "calls a stranger by a name" hazard (:2021-2022).
    - Recorder: the engine holds `store`.
11. **turn/engine.py:1632 `label_for` (DECIDES-TURN).**
    - What it decides: the raw tag stands in for the bound name, in the prompt label (:1664) and in `_bound_name` (:935-936).
    - Effect: the merge veto is silently disabled.
    - Direction: keeps work going.
12. **scheduler/nightly.py:365 `target_date` (DECIDES-LOOP).**
    - What it decides: `fire = at`, so a resume or catch-up after 04:00 local summarises the new, empty day (mind/nightly.py:270-277).
    - Direction: keeps work going, on the wrong day.
13. **app.py:4076, :4097, :4145, :4155, :4009, :4030 (DECIDES-LOOP).** The valve cluster.
    - What it decides: warm now, seal now, summariser proceeds, or admission-only valve. All of it runs under speech.
    - Direction: keeps work going.
    - Recorder: the Brain itself, the same object as the four existing sites.
14. **context/warm_loop.py:326 `open_mics` (DECIDES-LOOP).**
    - What it decides: `HELD_NO_VOICE` (:283-284). This is the guard shape that held every warm for 70 minutes on task 46.
    - Direction: stops work.
    - Recorder: `self.brain`.
15. **turn/gates.py:1574 `_busy` (DECIDES-TURN).**
    - What it decides: "idle", so a Tier B classifier call runs mid-reply (:1516-1519), and `detail.classifier` says "none" instead of "mid-reply".
    - Direction: keeps work going.
16. **turn/heard.py:282 `speaking` (DECIDES-TURN), then turn/engine.py:1064 `_reply_audible` (DECIDES-TURN).**
    - What they decide: "not speaking". The merge then omits the cut-off directive (engine.py:998, :1016-1020), and the heard mark is stamped `while_speaking=False` (heard.py:234).
    - Direction: keeps work going.
17. **turn/gates.py:1713 `on_terminal` (DECIDES-TURN).**
    - What it decides: the turn-end rest wake, settle, frame and save are all abandoned at the step that raised. The body may stay in its doze pose after replying.
    - Direction: stops work.
18. **app.py:4372 `_later` (DECIDES-LOOP).**
    - What it decides: the summary retry chain ends with no re-arm. Under silence nothing restarts it (:4352-4355).
    - Direction: stops work.
    - Recorder: the Brain.
19. **gateway_voice/floor.py:169 `_live` (DECIDES-TURN).**
    - What it decides: the holder is evicted and the queue promoted. The eviction is logged at INFO, but queued speakers that raise are discarded with no line (:188-192).
20. **app.py:3558 `_on_turn_row` (DECIDES-LOOP).** The per-turn seal is not scheduled. Stops work. Recorder: the Brain.
21. **context/blocks.py:166 `render_now` and context/self_block.py:472 `_quiet` (DECIDES-TURN).**
    - What they decide: a zone that fails `ZoneInfo(tz)` silently becomes the box's UTC. The model is told the wrong time, and quiet hours shift by the zone's offset.
    - Why they rank here: this is exactly the tzinfo-island shape (a `tzinfo` where a name is expected raises `TypeError` and is swallowed).
    - Direction: keeps work going.
    - Recorder: pure functions, so one needs threading in.
22. **Mind-loop cluster (DECIDES-LOOP).** All of these keep work going except the second, which stops it:
    - mind_loop/reflective.py:401 `held` (the gateway re-checks at :640);
    - mind_loop/deliver.py:613 (the proposal is lost);
    - mind_loop/route_effects.py:229 (`resting_depth` 0, so the route acts awake);
    - mind_loop/deliver.py:535 (ungrounded proposer).
23. **context/history.py:2198 `refresh` (DECIDES-TURN).** One turn is built on stale history (the return is discarded, assembly.py:946), and the next turn catches up.
24. **voice_admission.py:35 `busy` first handler (DECIDES-TURN).** Onset unreadable; the engine check still guards.
25. **context/warm_loop.py:348 `runs_in_flight` (DECIDES-LOOP).** It fails closed as its docstring intends. It is worth a row because a store that raises for an hour looks like a busy engine for an hour: perception's `ingest_head.idle` argument.
26. **turn/gates.py:850 `load` (DECIDES-LOOP).** At boot the rest state is lost and the robot starts awake.
27. **gateway_voice/session.py:1268 `send` and :2769 `_send_frames` (DECIDES-TURN).** Frames are treated as delivered, and the clause trace records no error. Usually a dead socket, which the receive loop ends anyway.
28. **Low tail.** Each of these fails in a small, bounded way:
    - context/self_block.py:410 `compose` (one Self line lost);
    - context/prelude.py:298 and :311 (the prelude's service day and session);
    - body/sfx.py:715 (one extra chirp);
    - turn/fixups.py:335 (`pragma: no cover`);
    - app.py:4307 (shadowed by `context.warm_outer`).

## 3. Record-writes outside the criterion that are load-bearing

These fail the "decides" clause but share `history.reseed_row`'s argument: an
absent row is read as a fact.
- **turn/gates.py:1756 `_record`.** This is the ONLY record of a dropped turn (:1724-1725). If the write fails, the drop leaves no row at all.
- **turn/gates.py:823 `save`.** `state.rest`'s sole writer. The body's converge-on-reconnect and `load` at restart both read that row.
- **app.py:4412 `_persist_summary`.** If this write fails, a restart pays the condensation again.
- **turn/why.py:555 `write_row`.**
