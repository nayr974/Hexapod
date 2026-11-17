# Brain core: extracted rules and constants

Source: `C:\Repos\RRRobot` at commit `fae7481` (2026-07-10), `brain/reachyd/`.
Paths below are relative to that repo. Line numbers are from that commit.
"Design doc" = `docs/build-notes/reachyd-detailed-designs-2026-06-08.md` (2026-06-08).
"Floor spec" = `docs/build-notes/group-turn-taking-floor-spec-2026-07-08.md`.
"Floor plan" = `docs/build-notes/group-turn-taking-floor-IMPLEMENTATION-PLAN-2026-07-08.md`.
Where a constant exists since the initial commit (`8cd60b7`, 2026-06-09) with no
comment and no design-doc rationale, the reason column says "reason not recorded".

Port note vocabulary: **verbatim** (carry as-is), **re-derive** (keep the rule,
re-measure or re-decide the value on the GX10), **drop** (do not carry).

## 1. Run state machine

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Run states | `PENDING, STREAMING, FINAL, SILENT, ABORTED, ERROR` | `brain/reachyd/turn/engine.py:221-227` | Module docstring (initial commit 2026-06-09): "server-authoritative turn state machine (companion §C2.1)" | verbatim; the body contract depends on these names |
| Terminal set | `{FINAL, SILENT, ABORTED, ERROR}` | `engine.py:230` | same | verbatim |
| One terminal frame per run | `_finalize` is idempotent via `run._finalized`; exactly one `run_state` frame with the terminal state and a reason | `engine.py:1431-1434`, `1504-1506` | `hub.py:102-104`: "a terminal `run_state` frame is delivery-guaranteed to the robot ... so the robot's exactly-one-terminal cleanup always fires (H4)" | verbatim |
| Terminal frame delivery to robot | full robot queue: evict oldest until the terminal frame fits | `brain/reachyd/turn/hub.py:25-33`, `115-118` | same (H4) | verbatim |
| Generation guard at the single emit chokepoint | `_emit_delta` drops when `run.generation != session._generation` or run is terminal; abort bumps `session._generation` first | `engine.py:1283-1291`, `1374` | `engine.py:8-10`: "abort is authoritative — no `assistant_delta` is broadcast for a run after its abort acks, enforced by a generation guard at the single broadcast chokepoint (C2.1.5), so the robot deletes `_dropped_run_ids` entirely" | verbatim |
| Abort order | (1) bump generation, (2) close provider iterator, (3) cancel consumer task, (4) finalize ABORTED, then promote queued | `engine.py:1367-1383` | comments in-line (initial commit) | verbatim |
| Single-flight per session | one `active` run slot + one `queued` slot, mutated only under `_admit_lock` | `engine.py:321-328`, `727-748` | `engine.py:14-15`: "Single-flight per session: an active-run slot + a depth-1 queue, mutated only under a short admission lock (C2.1.2/.3)"; design doc line 703: a lock held across the run "would block `submit()` for 180–600 s (spec §4.2 explicitly rejects the subprocess pile-up)" | verbatim |
| Depth-1 queue | only priority ≥ 100 turns queue; a second one while one is queued coalesces into it | `engine.py:740-747` | design doc line 752-753 (2026-06-08) | verbatim |
| Coalesce | texts joined with `" / "`, capped, directives combined (incoming's first), `supersedes_run_id` incoming-wins | `engine.py:390-407` | `engine.py:42`: "= _SUPERSEDED_MAX_CHARS (audio_coordinator.py:163)"; `engine.py:392-397` (2026-07-09): "COMBINE directives, never replace ... stamping _COALESCE_DIRECTIVE over it meant any burst that stacked 3+ real user turns ... replied with NO body context" | verbatim rule; re-derive the 800 cap (it mirrors a Pi constant that is being dropped) |
| `QUEUE_COALESCE_MAX_CHARS` | 800 | `engine.py:42` | see above | re-derive |
| `QUEUE_AGE_CAP_S` | 30.0 s | `engine.py:41`; applied at `741` (coalesce eligibility) and `1521` (promotion) | design doc line 756 (2026-06-08): "The age cap prevents a turn the user has long since talked past from firing late"; source cited as "spec §4.2" | verbatim |
| Age-cap drop is a terminal frame | dropped queued turn gets `start_run` + `end_run(ABORTED)` + `run_state aborted, reason queue-age-cap` | `engine.py:1525-1532` | design doc line 756: "broadcast the terminal so any web client tracking it cleans up" | verbatim |
| Preempt | higher priority than active aborts it (`reason=preempt`) and re-admits; bounded to 8 re-admit attempts, then BUSY | `engine.py:738-739`, `777-791` | comment `engine.py:777`: "bounded re-admit after each preempt" | verbatim; **ported 2026-09-06** (task 13 Part C ruling 1) — `brain/src/brain/turn/engine.py` `submit` decides under the admission lock and aborts outside it, `PREEMPT_REASON = "preempt"`, `PREEMPT_READMIT_ATTEMPTS = 8`. It was missing from slice 1 and slice 2: a voice turn arriving during a proactive musing was QUEUED behind it. Tests: `tests/golden/test_run_state_machine.py::test_real_user_turn_preempts_lower_priority_run` (the RRRobot carry) and `tests/rules/test_run_engine.py` section 4b |
| BUSY | a priority < 100 turn colliding with any active run is dropped | `engine.py:748` | design doc line 754: "presence/inner-voice/proactive are best-effort glances; a 180–600 s subprocess pile-up is worse (spec §4.2)" | verbatim |
| `RUN_STALL_DECAY_S` | 120.0 s | `engine.py:44`, `837-847` | `engine.py:44`: "force-ERROR a run with no provider event in this window"; design doc line 980-985: "server-side analogue of _REPLY_PHASE_DECAY_S (audio_coordinator.py:177)" | re-derive: see discrepancy D6, the code is a wall-clock cap from launch, not an inactivity timer |
| Watchdog action | after the sleep, if not terminal, `abort(reason="stall-timeout")` (so the terminal is ABORTED, not ERROR) | `engine.py:844-846` | none | re-derive: comment says ERROR, code aborts |
| Drive-crash guard | `stream_task` done-callback force-finalizes ERROR if `_drive` raised before the stream try/except | `engine.py:811-827` | `engine.py:811-815` (S1): "A crash there ... would otherwise be swallowed by the fire-and-forget task and permanently wedge sess.active" | verbatim |
| Robot overflow aborts the run | robot queue max 256; overflow → `on_robot_overflow` → abort(`robot-overflow`); latch reset per run | `hub.py:20`, `98-127`, `129-134`; `engine.py:1385-1389` | `hub.py:4-6`: "a dropped delta = a gap in the spoken stream ... The hub NEVER awaits a slow robot"; `hub.py:130-131` (H5): "so overflow fires exactly once PER RUN, not once per connection" | verbatim rule; re-derive 256 |
| Web overflow | web queue max 512, drop and count | `hub.py:21`, `119` | "drop-OK" | verbatim rule; re-derive 512 |
| Boot reconcile | non-terminal runs in the store become `error` at startup | `brain/reachyd/turn/session.py:439-446`; called `stack.py:162` | "Boot reconciliation (ops-6) ... no dangling runs" | verbatim |

## 2. Admission priorities

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| `voice` | 100 | `engine.py:49` | design doc line 720-726 (2026-06-08) priority table; line 625: "PREEMPT priority for inner_voice (40) vs presence (30) vs proactive (20): these are proposed orderings. Confirm ..." No later confirmation recorded | verbatim |
| `web` | 100 | `engine.py:49` | same | verbatim |
| `inner_voice` | 40 | `engine.py:49` | same, "proposed" | verbatim |
| `presence` | 30 | `engine.py:49` | same, "proposed" | verbatim |
| `inner_life` | 25 | `brain/turn/states.py` `PRIORITY` | brief 432 (2026-11-11), as ruled by the planning session: the inner life's pass, admitted at the default 20 until then; below `presence` (30), because a wake ("Ryan just arrived") outranks the robot's own thinking pass, and above `proactive`/`ritual` (20); the brief's 35 was an error. A robot-internal pass, so on the robot side of the wake/robot partition (`ROBOT_TRIGGERS`) | new in the port (no RRRobot row) |
| `timer` | 90 | `brain/turn/states.py` `PRIORITY` | brief 535 (2026-11-17, decision 198, Ryan: "the robot will actively wake and do what it was asked even if nobody is around"): a timer he set, firing. Above every robot-own trigger, so it preempts a remark or a greeting; below `voice`/`web`, so it never cuts his reply: `RunEngine.submit` holds it in `_Session.timers` while his reply (or another timer) speaks and `_promote_locked` starts it when the slot frees, never merged, coalesced or dropped BUSY. On the wake side of the partition (`WAKE_TRIGGERS`) | new in the port (no RRRobot row) |
| `proactive` | 20 | `engine.py:50` | same | verbatim |
| `ritual` | 20 | `engine.py:50` | same | verbatim |
| `iv_proposal` | 40 | `engine.py:50` | commit `2e60673` 2026-06-23 "IV-proposer: read-only inner voice + single foreground actuator"; value equals `inner_voice`, no separate reason | verbatim (plan lists it as "inner-voice proposal 40") |
| `iv_proposal_deliver` | 15 | `engine.py:50` | commit `2e60673` 2026-06-23; reason for 15 not recorded | verbatim |
| Unknown trigger default | 20 | `engine.py:265` | reason not recorded | verbatim |
| Never drop a real user turn | priority ≥ 100 always queues or coalesces | `engine.py:740` | design doc line 740: "a real user turn: never drop" | verbatim |

## 3. The three gates, in order

Order and wiring: `engine.py:751-775` (`submit`). Voice-only: all three gates run only for `trigger == "voice"`.

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Gate order | presence → rest → floor → early `rest.wake` | `engine.py:752-768` | `engine.py:494`: rest "Runs AFTER the presence gate so an empty-room drop (TV) never stirs"; `engine.py:760-761`: floor "LAST of the three, and BEFORE the early rest.wake below: an un-addressed group line must neither wake the doze nor become a turn (plan #6)" | verbatim |
| Gate failure mode | every gate fails OPEN (respond) on any exception | `engine.py:480-482`, `511-513`, `722-724` | `engine.py:71`: "going mute on a camera or daemon hiccup is a worse failure than answering an empty room" | verbatim |
| Dropped turn | `RunHandle(run_id=None, admission=DROPPED)`; no run, no row | `engine.py:239`, `487`, `510`, `721` | `engine.py:239`: "no run, nothing persisted" | verbatim |
| **Presence gate** decision | drop only when snapshot is fresh AND `camera_ok` AND zero people AND zero unknowns; respond on no-perception, daemon-stale, camera-dark, present | `engine.py:79-104` | `engine.py:66-74` (initial commit): "A LIVE voice turn only earns a response when perception is CONFIDENT someone is visible. This gate FAILS OPEN on every blind/degraded state" | verbatim |
| `VOICE_PRESENCE_FRESH_S` | 60 s (env) | `engine.py:75` | "heartbeat older ⇒ daemon down ⇒ respond"; value reason not recorded | re-derive against the new perception heartbeat rate |
| `VOICE_PRESENCE_GRACE_S` | 60 s (env) | `engine.py:76`, `469-479` | `engine.py:469-473` (07-05): "room_now occupancy is committed-tracks-only on a 20s write throttle — during track churn it can publish an EMPTY room with people on camera ... (07-04: 10 drops, silent to a room of guests all evening)" | verbatim rule; re-derive value with the new room model |
| Presence gate mode | env `VOICE_PRESENCE_GATE` off / shadow / enforce, default enforce, read per turn | `engine.py:450-457` | "read per-turn so reachyd.env stays live" | re-derive: becomes a typed knob |
| **Rest name-gate** decision | not resting → pass; resting and name heard → `wake`; resting otherwise → `stir` and drop | `brain/reachyd/turn/rest.py:59-69`; `engine.py:490-513` | `rest.py:3-9` (2026-07-07): "ONE boolean, `resting` ... flips only the genuinely binary things: the name-gate, eyes fully off, and the robot's DoA/idle-refresh loop gating" | verbatim |
| Wake names | env `REST_NAMES` default `reachy`; word-boundary, case-insensitive | `rest.py:46-56` | `rest.py:47-50`; `floor.py:72-73`: "'preachy' and 'reachyness' must NOT hit" | verbatim |
| Name aliases | canonical ∪ ASR fixup aliases, exact match, refreshed from the STT service | `rest.py:129-139` | commit `cc0bd41` 2026-07-07: "Exact match, NOT fuzzy: edit-distance scores 'reach'/'preachy' above the real mishearings, so it would false-wake and miss" | verbatim rule; source of aliases moves to the new STT table |
| Stir on drop pushes a frame | `_rest_broadcast()` after a stir drop | `engine.py:756-759` | "push the stir (body eases up, eyes ember)" | verbatim |
| **Floor gate** enable | knob `floor_enabled`, default `False` = clean bypass | `brain/reachyd/turn/floor.py:36-37`; `engine.py:672-673` | `floor.py:15-16`: "the single live knob (default OFF ⇒ clean bypass, today's behavior)"; floor plan line 3: flipped live 2026-07-09 20:25 | re-derive: the plan makes the gate a rule, so default ON, or drop the knob |
| Name bypass | name in text → `A=1, θ=0`, respond | `floor.py:85-86`; `engine.py:698` | `floor.py:9`: "Two absolutes clear any bar with zero added latency: the robot's NAME, and a SOLO room" | verbatim |
| Solo bypass | `n_present <= 1` → respond | `floor.py:87`; `engine.py:698-699` | same; `engine.py:532-533`: "fail-open means SOLO means respond — the floor gate must never mute a one-on-one chat over a dead perception file" | verbatim |
| `n_present` source | `room_now.people + unknown_count`; missing or stale > 90 s → 1 | `engine.py:530-548` | same | verbatim rule; 90 s re-derive |
| Deterministic RESPOND margin `_MARGIN_HI` | 0.10 (`A - θ ≥ 0.10`) | `floor.py:46`; `engine.py:712-713` | "deterministic RESPOND margin (A - θ) when no classifier verdict"; floor spec line 244: micro-params are "code constants ... doctrine"; value reason not recorded | re-derive |
| Classifier run condition | only when robot not mid-reply (`robot_busy` false); mid-reply = margin only | `engine.py:700-705` | comment "(#29)"; floor plan rev.3.1: "the classifier-in-submit recv-loop stall is documented (#29)" | verbatim |
| Classifier deadline | 1.0 s, fail-open `None` → margin path | `engine.py:650`, `658-660` | commit `18288ef` 2026-07-09: "1.0s fail-open→margin ... ~150-230ms" measured | re-derive against Tier B latency on the GX10 |
| Classifier call shape | temperature 0, max_tokens 24, thinking off, `priority: 1`; one word RESPOND / ACKNOWLEDGE / SILENT; ACK folds to AMBIENT | `engine.py:644-657`; system prompt `engine.py:205-218` | `engine.py:649`: "the cortex trap: thinking strands the answer"; `engine.py:212-216` (2026-07-09): follow-up clause "flipped it to RESPOND with zero cross-talk regression, 13/14" | verbatim prompt; re-derive the call for the new Tier B endpoint |
| Verdict precedence | classifier verdict, when present, decides; margin decides only when verdict is `None` | `engine.py:710-713` | `engine.py:706-709`: logs when "cortex OVERRODE the deterministic call (either direction)" | verbatim; see discrepancy D3 (plan says tie-breaker) |
| AMBIENT drop side effects | append to overheard ring + `state/overheard.jsonl`; `rest.stir("overheard")` when `depth > 0` | `engine.py:714-722`, `1391-1408` | `engine.py:717` (C4): "room talk keeps the doze light, never wakes" | verbatim |
| Continuations never re-gated | `supersedes_run_id` set → skip the floor gate entirely | `engine.py:674-680` | "review F1: stale gaze / E=0-after-abort could AMBIENT-drop it → the continuation would vanish" (2026-07-09) | verbatim |
| Observe-not-log | every gated voice is `observe()`d before the decision, including drops | `engine.py:688-691`; `floor.py:139-147` | `floor.py:140-142`: "the busyness signal must see speech that never persists (observe-not-log, plan #1)" | verbatim |

## 4. Structural silence

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Sentinel | `STAY_SILENT`; legacy alias `HEARTBEAT_OK` accepted, never emitted | `engine.py:111-113` | `engine.py:106-110` | verbatim `STAY_SILENT`; drop the alias (plan 6.1 drops it) |
| Head-hold classify | deltas held while lead-stripped text is a prefix of a sentinel or of `say:`; "no" flushes | `engine.py:335-347`, `1248-1282` | `engine.py:5-7` (C2.1.4): "whole-turn silence is a typed `run_state:"silent"` frame with ZERO deltas" | verbatim |
| `HEAD_HOLD_MAX_CHARS` | 512; over the cap the hold flushes as speech | `engine.py:45`, `1260-1262`, `1277-1282` | "safety bound on the silence-classification head-hold"; value reason not recorded | verbatim (plan states 512) |
| Plain untagged prose is held | prose that opens with no `[TAG]` is held until a line-start `SAY:` (→ structured split), the cap, or a tool call | `engine.py:1263-1279` | `engine.py:1269-1271` (2026-06-14): "This stops a preamble from buffering the whole turn, which killed streaming during tool use" | re-derive: this exists to catch the resident's wake habit bleeding into direct turns; with emotion tags parsed in the brain (plan 6.1) the tag test changes |
| Tool call flushes the head | on `tool_call`, a non-sentinel head is emitted and classification ends | `engine.py:1198-1206` | same 2026-06-14 comment | verbatim |
| Unflushed head at terminal | non-structured, non-SILENT run still classifying → flush the hold | `engine.py:1159-1164` | "(M1) ... else withheld prose / a body-action tag is lost from wire AND log" | verbatim |
| Whole-turn SILENT test | `seq == 0` and still classifying and the held text contains a sentinel token anywhere | `engine.py:1292-1301` | `engine.py:1298-1301`: "review 2026-06-30, finding #11"; `engine.py:163-170` (2026-06-29): "positional checks were whack-a-mole" | verbatim |
| SILENT persistence | assistant row text `""`, meta `was_silent: true` | `engine.py:1439-1443`, `1457` | comment | verbatim |
| SILENT on a direct turn is a misfire | voice/web SILENT → warning + `alerts.notify("silent-misfire")` | `engine.py:1444-1456` | "(2026-06-10: Ryan caught direct questions being swallowed; the quiet-wake rules had leaked)" | verbatim rule; alert transport changes |
| Structured wakes hold everything | `WAKE_TRIGGERS` runs append all text to `run.full`; split at end on last `SAY:` | `engine.py:56-57`, `1251-1253`, `350-387` | `engine.py:52-55` | re-derive: plan 6.1 re-derives the inner voice; keep the "reasoning never reaches TTS" rule |
| Fail-open speak set | `voice, web, presence, iv_proposal_deliver` speak a no-marker output; sentinel-anywhere still declines | `engine.py:1344-1346`, `371-372` | `engine.py:1339-1343`: "Review 2026-06-30, finding #3" | re-derive with the new wake design |
| Silent turns replay as a marker | history/reseed shows `[stayed silent]`, never the draft | `brain/reachyd/turn/compaction.py:43-52` | "replaying that draft lets the resident misread its own unspoken prose as something it said — the confabulation seed" | verbatim |

### Hexapod decisions on this section (task 13 Part C, 2026-09-06)

Two things this brain settled that the table above does not say, both from the
golden-test port (`docs/results/13-console-and-golden-tests.md`, Part C).

**The `SAY:` cue is matched case-insensitively, everywhere. Deliberate change,
2026-09-06.** The planning session's ruling, verbatim:

> Document in brain-core section 4 as a deliberate change: `SAY:` is matched
> case-insensitively for the head-hold and the tag strip both; make
> `emotion_tags` fold case too so there is one behaviour.

RRRobot had one behaviour and it was case-insensitive
(`_LEADING_SAY_RE = re.compile(r"(?i)^say[ \t]*:[ \t]*")`,
`brain/reachyd/turn/engine.py:119`). This brain had two: the head-hold
classifier folded case (`brain/src/brain/turn/gates.py:936-948`) and the
speaker's stripper did not (`brain/src/brain/context/emotion_tags.py:181`,
`SAY_PREFIX_RE`), on the reasoning that "a false positive eats a word". The
gap is the task 11 Part F failure in a second form: a lowercase `say:` was
held as a possible decline and then spoken to the TTS verbatim.
`SAY_PREFIX_RE` now carries `re.IGNORECASE`; the strip stays **anchored at the
head**, which is what keeps "I'll say: nothing" intact, and it is the only
head-anchored cue the file strips (the bare-cue branch of `_STRIP_RE` already
folded case; the `[LOOK:…]`/`[STOP]` *action* grammar stays case-sensitive as
carried, because those are executed, not spoken). Tests:
`tests/golden/test_structural_silence.py::test_strip_say_prefix_is_case_insensitive`
(the RRRobot carry) and `tests/rules/test_emotion_tags.py`
(`..._whatever_its_case`, `..._and_the_head_hold_agree_on_case`).

**The rule the wake split must bring with it: a trailing sentinel anywhere in
the output suppresses the whole turn.** RRRobot's `_parse_wake_output`
(`brain/reachyd/turn/engine.py:350-406`) returned `spoken == ""` whenever
`_contains_sentinel(full)` — "the sentinel TOKEN anywhere in the output is an
explicit DECLINE and wins over the fail-open rescue … so a presence/greeting
wake never vocalizes the thought chain + token" (2026-06-18, Ryan's catch;
2026-06-29, the prose-wrapped shape). This brain has no wake split, and the
head-hold cannot cover it: `classify_head`
(`brain/src/brain/turn/gates.py:998-1021`) reads the leading prose, answers
`"no"`, and the hold releases on the first delta, so free reasoning followed by
`STAY_SILENT` is spoken and persisted whole. The planning session's ruling,
verbatim:

> Inert until a wake trigger exists; record it as a rule the wake split must
> bring with it, xfail stays.

**So: whatever re-derives the inner voice (plan 6.1, Phase 3/4) carries this
rule with it — a sentinel token anywhere in a wake's output is a decline, and
it wins over the fail-open rescue.** It costs nothing today because no wake
trigger fires in Phase 2, and it is live the moment one does. The failing
assertion is kept executable rather than deleted:
`tests/golden/test_structural_silence.py::test_a_trailing_sentinel_wake_decline_is_not_spoken`,
`xfail(strict=True)`, whose reason string points here.

## 5. Persist, ack, stream, finalize

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Order | (1) persist user turn, (2) `user_message_ack`, (2b) `user_message` content frame, (3) stream deltas, (4) finalize | `engine.py:966-1137` (`_drive`), `1429-1508` (`_finalize`) | `engine.py:1002`: "persist the user turn BEFORE acking (store is the log; crash must not lose it)"; `engine.py:967`: "(C2.1.7 ordering)" | verbatim |
| Ack is pre-delta and synchronous | ack carries `client_msg_id` + `run_id`, no text | `engine.py:1028-1030` | comment | verbatim |
| History snapshot precedes persist | history is read before the current turn is written, so it is appended exactly once | `engine.py:972`, `1630-1633` | `engine.py:1632-1633` | verbatim |
| Finalize order | set terminal → persist assistant row → `end_run` → free slot → health → floor engagement (FINAL only) → rest wake/settle → terminal frame → resolve future → promote queued | `engine.py:1430-1508`, `1184` | comments in-line | verbatim |
| No assistant row on superseded-merge abort | `ABORTED` with `reason == "superseded-merge"` skips `add_turn` | `engine.py:1471-1477` | "its half-reply stub is noise" (Phase A1) | verbatim |
| Supersede-merge revises in place | `supersedes_run_id` → `revise_user_turn`; on success also scrub the superseded run's assistant row | `engine.py:1004-1028` | `engine.py:1015-1022`: "one utterance = one exchange (Ryan 2026-07-09)" | verbatim |
| Tool calls are persisted as they happen | `record_tool_call` off-loop per call | `engine.py:1214-1220` | "a wake claiming it acted with zero rows here is provably confabulating" | verbatim |
| Tool errors are results | registry exceptions return `{"error": ...}` | `engine.py:1238-1246` | "mirrors audio_coordinator:1141-1152" | verbatim (plan lists it under re-derive) |
| Tool loop cap `MAX_TOOL_ITERS` | 8 | `engine.py:43`, `1191` | "OpenAI-backend loop cap (claude-CLI self-caps)"; design doc line 625: "Confirm 8 is enough for the camera-fetch→Read→answer chain plus a memory_search" (never confirmed in the record) | verbatim (plan 6.1 states eight) |

## 6. Rest as a continuous scalar

All in `brain/reachyd/turn/rest.py`. Commit `1127aba` 2026-07-07 ("sleeping") introduced the file with no commit body; reasons below are from the code comments.

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Wakefulness `W` | `[0,1]`, `W *= exp(-dt/τ)` per tick, snaps to 1.0 on interaction | `rest.py:3-6`, `142-155`, `157-170` | `rest.py:3-10` (2026-07-07): "There is deliberately NO state enum and NO shadow mode" | verbatim |
| `rest_tau_min` | 60 min (τ; floor 60 s) | `rest.py:36`, `151` | "minutes for W to fall to 1/e with no interaction"; value reason not recorded | re-derive |
| `rest_night_mult` | 2.0 (τ divided during quiet hours) | `rest.py:40`, `152-153` | "sleepier faster at night"; value reason not recorded | re-derive |
| Quiet hours | knobs `quiet_start` 23, `quiet_end` 8, wrap-aware | `rest.py:72-85` | "mirrors reachy_common.is_quiet" | verbatim |
| `rest_drowsy_at` | 0.35 (depth ramp starts) | `rest.py:37` | "depth ramp starts here (depth 0)"; value reason not recorded | re-derive |
| `rest_rest_at` | 0.15 (depth 1 and `resting` flips) | `rest.py:38`, `197-205` | value reason not recorded | re-derive |
| Hysteresis `_HYST_BAND` | 0.06; enter resting at `W < rest_at`, exit at `W ≥ rest_at + 0.06` | `rest.py:42`, `197-203` | "resting exits at rest_rest_at + band (stir jitter can't flap it)" | verbatim rule; re-derive value with `rest_stir` |
| `rest_stir` | +0.15 to W on overheard non-name speech | `rest.py:39`, `172-180` | "W bump from overheard non-name speech while resting"; value reason not recorded | re-derive |
| Depth | `clamp((drowsy - W) / (drowsy - rest_at), 0, 1)`; 0 when disabled | `rest.py:207-214` | comment | verbatim |
| Reset tiers | EARLY (admitted voice/web: `wake` before speech), LATE (FINAL: `wake("spoke")`), STIR (rest-gate drop) | `rest.py:12-15`; `engine.py:765-768`, `1491-1497`, `507-510` | `engine.py:1493-1495`: "SILENT declines never wake it" | verbatim |
| Surface / settle | deliberative wake while resting half-rouses (`surface`), non-FINAL terminal `settle`s; W untouched | `rest.py:182-195`; `engine.py:64`, `769-774`, `1498-1502` | `engine.py:59-63` | re-derive with the new inner-voice design |
| Knob off holds awake | `rest_enabled` false → `W = 1.0` every tick | `rest.py:147-150` | "knob off ⇒ held awake (flipping off wakes it)" | verbatim |
| Frame gating | emit on event, `resting` flip, or Δdepth ≥ 0.05; else keepalive every 60 s while depth > 0 | `rest.py:43`, `235-255` | `rest.py:238-240`: "the KEEPALIVE the robot's 5-min staleness fade counts on" | verbatim rule; values re-derive with the body contract |
| Groggy window | 90 s after a wake-from-rest, the Self block prompts "just surfacing" | `brain/reachyd/context/self_block.py:228-252` | commit `cc0bd41` 2026-07-07: "so her first post-sleep response reads sleepy" | verbatim |
| Persistence | sole writer of `state/rest.json`; loaded on boot | `rest.py:17-18`, `257-282` | "survive a reachyd restart mid-doze" | re-derive: becomes a store row |
| Rest is body state, not a drive | | `rest.py:9-10` | "the rest *drive* was removed 2026-06-14 (drives.py) and must not come back" | verbatim |

## 7. Floor engagement decay and busyness bar

All in `brain/reachyd/turn/floor.py` (commit `127b87b`, 2026-07-09). Floor spec line 244: "`τ_E`, `w_*`, `τ_ratchet`, `margin_hi`, classifier temp/timeout = code constants in `floor.py` (micro-params aren't knobs — doctrine)". Individual values are tabulated in the spec (line 79-80) without derivation.

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Evidence `A` | `0.6·E + 0.6·gaze` | `floor.py:41-42`, `88` | spec line 79-80: `w_E = 0.6`, `w_gaze = 0.6`; reason not recorded | re-derive |
| Engagement `E` | `exp(-Δt/25)` iff the speaker is the last FINAL addressee, else 0 | `floor.py:40`, `163-170` | `floor.py:164-166`: "conversation-mode/follow-up behavior as a decay, not a timed mode"; `engine.py:215`: "Engagement decays past the margin at ~5-10s" | verbatim rule; re-derive τ_E |
| Engagement is marked on FINAL only | `floor.engaged(run.addressee)` in `_finalize` when terminal is FINAL | `engine.py:1483-1490`, `982-985` | "a SILENT decline or an abort is not an exchange" | verbatim |
| Busyness load | `0.25·max(0, n_speakers-1) + 0.15·max(0, n_present-1)` | `floor.py:43-44`, `89` | reason not recorded | re-derive |
| Bar `θ` | `θ0 + (0.9 - θ0)·tanh(load)` | `floor.py:45`, `90` | `floor.py:7-9`: "soft-saturates (tanh — back-pressure, never a hard cap; the talked-over ratchet was CUT, plan #9: its trigger never fires voice-over-voice)" | verbatim shape; re-derive 0.9 |
| `floor_theta0` | knob, default 0.35 | `floor.py:38` | "baseline bar (quiet room); the one bar knob worth exposing" | verbatim as knob |
| Observe window | 45 s for `n_speakers`; prune at 4× | `floor.py:47`, `145`, `149-152` | `floor.py:18`: "n_speakers rebuilds within its 45 s window" | re-derive |
| Gaze window | 4 s, `present_set.json.gaze[ident].last_at_robot_ts` | `floor.py:48`; `engine.py:555-575` | `floor.py:48`: "fixed; supersedes the spec's dur+δ formula"; floor plan rev.3.1: "gaze window fixed at 4 s" | verbatim |
| Gaze fallback | bound speaker → that person's gaze; unbound → any gaze; missing data → False | `engine.py:555-575` | "degrade, never penalize the unresolved (plan #4)" | verbatim |
| No persistence | tracker is in-memory only | `floor.py:17-19`, `94-97` | "wrong-for-seconds beats stale-forever (plan #12)" | verbatim |
| Overheard ring | deque maxlen 40, mirrored to `state/overheard.jsonl`; surfaced only ≤ 90 s old, last 3, 60 chars, when `floor_enabled` | `engine.py:430`, `1391-1408`; `self_block.py:58-83` | `self_block.py:62-63`: "SURFACING is Track-B behavior — the knob must mean dark (review F2)" | re-derive storage; keep the rule |

## 8. Context assembly order

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Static bootstrap order | `AGENTS, SOUL, TOOLS, IDENTITY, USER, HEARTBEAT, BOOTSTRAP, MEMORY` | `brain/reachyd/context/bootstrap.py:16` | "Ports OpenClaw's loadWorkspaceBootstrapFiles: a fixed ORDER" (initial commit) | verbatim order; drop the OpenClaw wrapper text if the golden no longer matters |
| Per-session-type filter | `main` all; `cron` AGENTS TOOLS SOUL IDENTITY USER; `subagent` AGENTS TOOLS | `bootstrap.py:17-21` | "keeps MEMORY.md out of cron/subagent sessions" | verbatim |
| Bootstrap caps | total 150,000 chars; per-file cap = total (disabled) | `bootstrap.py:22-28` | `bootstrap.py:23-26` (2026-06-20): "The old 20k cap was cutting AGENTS.md mid-file and dropping the entire wake/silence behavioral contract" | re-derive: the plan budgets the prefix in tokens to a whole attention block (REWRITE-PLAN 6.1 says 1,600; the engine on gx10-1 reports **1,568** and the brain now asks it -- task 11 Part F, `align.resolve_block_size`) |
| Wrapper | `# Project Context` then `## NAME.md` sections | `bootstrap.py:55-58` | OpenClaw parity | drop |
| System prompt is static per spawn | rendered to a file at every provider spawn | `brain/reachyd/turn/stack.py:118-134` | "that is what makes the 04:00 respawn pick up bootstrap edits from disk" | re-derive: no spawn; re-read at the 04:00 boundary |
| Daily prelude once per session | `Session.prelude_pending` true on session creation, cleared after the first turn's messages are built | `engine.py:328`, `1043`, `1118` | `engine.py:328`: "prepend the daily prelude to the FIRST turn only"; `daily_memory.py:4-5`: "never every turn" | verbatim |
| Prelude excluded for the IV proposer | `trigger == "iv_proposal"` never gets the prelude | `engine.py:1041-1043` | "its per-turn context is the _iv_grounding_block seed" | drop with the proposer process |
| Prelude content | today + yesterday `memory/<date>.md` plus newest ≤ 4 slugged files per day; 1,200 chars/file, 2,800 total; untrusted guard + per-file fence | `brain/reachyd/context/daily_memory.py:12-26`, `29-56` | design doc line 1141: OpenClaw `maxFileChars = 1200, maxTotalChars = 2800` (parity) | verbatim rule; re-derive caps in tokens |
| Live block order | `## Now` → `## Room model (live)` (or the blind block) → `## Self (live)` | `self_block.py:148-172`, `374-376` | `self_block.py:155-156`: "Authoritative wall clock first, so it anchors everything below it (and the resident stops guessing the time from room lighting)" | verbatim |
| `## Now` format | weekday, date, 12-hour time, tz label, minute granularity | `self_block.py:86-102` | `self_block.py:89-92` | re-derive: minute-fresh text at the head of the tail defeats caching; plan wants the tail short |
| Room model freshness | `ROOM_NOW_FRESH_S` 360 s; blind → whole body withheld | `self_block.py:21`, `161-167` | `self_block.py:163-165` (2026-06-10): "The 06-10 camera outage put a 21-min-old ghost roster in front of the model under a stale header" | verbatim rule; re-derive 360 |
| Self line order | mood line, Stance, Needs, Body (soma, fresh ≤ 1500 s, knob-gated), Rest, Overheard, taste line, concept line, Lately, Realign (≤ 10 days), goal / question, Holding an intent, With you | `self_block.py:174-375` | comments per line | re-derive: plan 6.1 sizes the tail to 500 tokens, so this list is budgeted, not carried whole |
| Dynamic prefix order | prelude (first turn) → live → recall | `brain/reachyd/context/builder.py:22-31` | comment | verbatim |
| User message order (direct turn) | prefix → voice directive → turn directive → `speaker: text` → proposal block → proposal directive | `engine.py:1683` | `engine.py:1679-1680`: proposal "AFTER the user's text (so 'already handled' is judged against the freshest turn)" | verbatim order; proposal parts drop with the proposer |
| History placement | history rows precede the per-turn user message | `engine.py:1634-1638` | comment | verbatim |
| Speaker labels | `REACHYD_SPEAKER_LABELS` auto (label when ≥ 2 distinct resolved speakers) / always / off | `engine.py:989-1000`, `1648-1651` | comments | verbatim rule; env → knob |
| Recall: trigger | text ≥ 24 chars | `brain/reachyd/context/recall.py:18`, `31-32` | "Pinned from the deployed qmd-recall plugin config" | re-derive |
| Recall: legs | notes top-3 `min_score 0.35` + transcript FTS top-2, this session, spoken turns only | `engine.py:936-964`; `recall.py:46-82` | commit `a202835` 2026-06-28: excludes "the read-only IV's private reachy-iv reasoning, which the corpus-wide store.grep would otherwise leak" | re-derive on sqlite-vec + FTS5 (plan) |
| Recall block caps | 420 chars/snippet, 1,600 total, guard + header + footer | `recall.py:14-17`, `85-108` | anti-injection: "collapse newlines" | verbatim rule; re-derive caps in tokens |
| Tier-2 warm cache | voice/web only, deduped against Tier-1 keys, refresh ≥ 25 s after a committed turn | `engine.py:1080-1094`, `1176-1183` | comments | re-derive or drop; plan 6.1 names one in-process recall call |

### The session-history region (task 13 Part E; layout and ceiling from task 14 Part E.2, 2026-09-06)

The rule the region is built to, so that it lives somewhere other than a
results file. Full derivation and the measurements:
`docs/results/13-console-and-golden-tests.md` Part E (E.2 placement, E.4
reseed, E.5 ceiling, E.7 session scope) and `docs/results/14-mind-slice-1.md`
Part E (the ceiling curve) and Part E.2 (the `per_turn` layout, the summary at
the ceiling, and the first-seal fix), code in
`brain/src/brain/context/history.py`, tests in `tests/rules/test_history.py`.

**Placement.** The conversation so far is a third stable region of the system
prompt, above the daily prelude and below nothing volatile: `[bootstrap]`
(9 blocks) → `[prelude]` (1 block) → `[## Conversation so far + filler]`
(*k* blocks) → the tail. Each boundary protects everything below it, so the
prelude's boundary does not move when history grows and the bootstrap's does
not move when the prelude is rebuilt at 04:00. The tail budget is unchanged at
`TAIL_BUDGET_TOKENS` = 500: history is prefix, not tail.

**Append-only, and padded by the layout.** `BRAIN_HISTORY_LAYOUT`, two shapes
for the same region, both padding it to a whole number of engine blocks
(1,568 on gx10-1, read from the engine's metrics; 800 since 2026-09-11 on the
Qwen engine, `BRAIN_PREFIX_BLOCK`, confirmed as the caching unit in results 46
Part J). A reseal runs off the event
loop, writes a `ledger` row, and re-warms **the session it sealed**; a failed
reseal keeps the seal it has and is never a failed brain.

* **`spend_down`** (task 13 Part E; the layout until task 14 Part E.2). The
  padding is one trailing block and an appended turn *spends it down* rather
  than moving the seal, so `cached_tokens` steps up by exactly one block and
  never by a part of one. When the filler falls to `RESEAL_HEADROOM_TOKENS`
  = 96 the region is re-sealed one block higher, throttled by
  `BRAIN_HISTORY_RESEAL_MIN_S` (30 s).
* **`per_turn`** (task 14 Part E.2, **the default since 2026-09-06**). The
  region is re-sealed after **every terminal turn**, with the padding
  *interleaved*: each turn's lines are followed by the filler that closes their
  own block. The seal is therefore append-only in the strict sense — it adds a
  block and rewrites nothing — so a request built between two seals is
  byte-for-byte the text the last seal produced, the whole region is a cache
  hit, and the re-warm behind each seal pays one block. The seal is driven by
  the assistant `turns` row (`Store.register_view_hook`), never by `build`,
  which would be one turn late; and the 30 s throttle does **not** apply to it.
  Measured on the same ten inputs as Part E, twice: uncached tokens **201-227**
  at every block count against a no-history baseline of 222, and request-1 TTFT
  216 ms with no region, 831 ms at four blocks, **972 ms at eight** — against
  `spend_down`'s 1,127 ms at *two* blocks and 2,331 at eight. The +914 ms Part E
  measured at any ceiling was the open block, and closing it is what removes it.

**Ceiling: drop-oldest under `spend_down`, one summary block under
`per_turn`.** `BRAIN_HISTORY_MAX_BLOCKS`, default **16** since 2026-09-18
(task 46; it was 8, sized as 8 × 1,568 = 12,544 tokens against a 65,536
context, and stood while the block became 800 on 2026-09-11 and the
engine's context 131,072, so the region folded at 6,400 tokens every
eight turns; results 46 Parts I and J measured cached length as free to
29,600 and the fold at 8 as 122 ms a turn amortised against 61 at 16),
which under `per_turn` is a count of *turns* (one terminal turn is one
seal is one block). The live value is set in `~/.config/hexapod/brain.env`
on gx10-1, outside the repo, and was moved to 16 with the default.
Note for every `prefix_tokens` figure logged, ledgered or shown on
`/health` between task 28 (2026-09-11) and task 46's counter fix: it
reads **2,096 low**, because the counter's calibration probe carried the
tool block (`context/tokenizer.py:151`, results 46 Part G); the seals
those counts placed landed 496 tokens past an 800 boundary. Results
files quoting a prefix count from that span are low by that constant
and are not rewritten.

* `spend_down`: a reseal that would pass the ceiling drops the *oldest whole
  block* of turns and re-seals at it. No model is called — section 11's "one
  line per older turn, oldest dropped first ... deterministic, no model call",
  with RRRobot's recomputed condensed head dropped, because re-condensing a
  head as the tail moves rewrites the region's first bytes on every turn.
* `per_turn`: **nothing is ever dropped mid-session.** Part E.6 measured the
  turn after a drop-oldest paying **8.2 s**, because dropping the oldest block
  shifts every byte above it and the whole region is re-prefilled. At the
  ceiling the sealed blocks are instead replaced by ONE summary block written
  by Tier A — one `complete` at priority 1, in the background, under
  `BRAIN_HISTORY_SUMMARY_DEADLINE_S`, with the region's own text in and a
  bounded summary out, marked in the prompt and placed above the turns that are
  still verbatim — and the count restarts at 1 + the turns that arrived while
  the call ran. Section 11's "no model calls **in the turn path**" holds: no
  turn waits for it, a turn that arrives while it runs is served the full
  verbatim region, and a call that fails leaves the region untouched and is
  retried after a backoff (rule 5 below). One `ledger` row per call, success or
  failure. Measured: 16 turns in, 934-1,017 prompt / 241-273 completion tokens,
  1,103-1,242 chars out, 26-29 s — and the one turn that straddles it pays
  1.5 s against drop-oldest's 8.2 s.

**Six rules the summary call was given after it failed 34 times out of 34 on
the robot** (task 14 Part D.10, defect D-D1 in `docs/results/14-mind-slice-1.md`
D.9.6; the probe numbers above are a 16-turn region, the robot's was 462 turns
and 16,590 prompt tokens under the same 30 s deadline):

1. **The deadline is sized from the call**, not a constant:
   `BRAIN_HISTORY_SUMMARY_DEADLINE_S` is a floor, plus an allowance per input
   token (0.6 ms, prefill) and per output token (0.13 s, decode — the term that
   dominates, at the 9.5–10.3 tok/s every completed summary has measured).
2. **The output is capped** at `BRAIN_HISTORY_SUMMARY_MAX_TOKENS` = 256
   (~25 s of decode), and thinking is **off**: a thinking summary spends the
   whole budget reasoning and returns nothing to install.
3. **One summary folds in the OLDEST HALF of the region**
   (`BRAIN_HISTORY_SUMMARY_FRACTION`), cut on a run boundary. The newest half
   stays verbatim, the prompt stays bounded however long the day is, and an
   existing summary rides at the front of the next call's text rather than
   being dropped. The count restarts at the summary block plus what the kept
   turns measure.
4. **At most one call in flight in the process**, not one per region.
5. **A failed call backs off** 60 s → 10 min (the integrations' shape), instead
   of being re-made at the next terminal turn; a summary that lands clears it.
   A call the yield rule refused is *deferred*, not failed: no backoff.
6. **The summary is persisted** to `state.history.summary.<session>` (shape in
   `docs/contracts/store.md`) and adopted at the next start, so a restart
   neither loses it nor pays for it twice, and the turns it covers are not
   replayed at all.

**The first seal of a process honours the ceiling** (task 14 Part E.4.1, fixed
in E.2). `seal` computed `want = sealed_blocks + 1`, which is 1 on a first seal
however long the rebuilt transcript is, so every restart sealed the robot's
region at nine blocks against a ceiling of four and served that until the next
reseal caught it ~31 s later. The first seal now estimates the region's own
size and takes the ceiling branch when it is over.

**The summary carries the robot's register** (task 14 Part F.6, 2026-09-07; a
6.1 addition). Part F.0 diagnosed the "I hear you." collapse on the robot: the
first persisted summary landed at 00:12:56Z and the nine replies after it were
"I hear you.", 2 to 5 completion tokens each. Its ten lines were **every one of
them a line about what Ryan said** -- the prompt asked for facts and on that
corpus the facts were all his -- and it had replaced several hundred verbatim
exchanges, which were the only examples in the prompt of how this robot
answers. The fold then kept shortening the verbatim tail until every exchange
left in the region was `fragment` -> `"I hear you."`: a fourteen-line few-shot
demonstration of the collapse, sealed there by the collapse.

The planning session's ruling, 2026-09-07, verbatim:

> The history summary carries the robot's register: it is written in the first
> person as the robot's own recap of both sides, it keeps the robot's last two
> replies verbatim inside the summary block, and the newest sealed block is
> never folded, so the model always sees recent examples of its own voice. Add
> a test that a fold leaves at least one verbatim assistant line and the
> register line in the prompt. The placeholder persona made this worse; note
> that Ryan's SOUL file is the durable anchor.

Built as four things, all in `brain/context/history.py`:

1. **The prompt asks for a first-person recap of both sides.** `SUMMARY_SYSTEM`
   is "You are `<robot>`, a robot, writing a private note to yourself about a
   conversation you are in the middle of ... about what you said as well as
   what they said"; `SUMMARY_INSTRUCTION` asks for it "in the first person as
   `<robot>` ... in my own voice". `<robot>` is `BRAIN_HISTORY_ROBOT_LABEL`,
   the same name the region's own replayed lines carry.
2. **A register line, rendered by the brain rather than asked of the model**,
   at the top of the summary block (`SUMMARY_REGISTER`), so it is there
   whatever the model wrote.
3. **The robot's last two replies, verbatim, inside the summary block**
   (`SUMMARY_VERBATIM_REPLIES` = 2), quoted under a marked line and taken from
   the turns the fold takes away — the newest **quotable** ones: the silence
   marker and anything under `SUMMARY_VERBATIM_MIN_CHARS` (24) of body are
   passed over, because the first live fold (F.6.2.3, 02:49:26Z) kept
   `reachy: "[stayed silent]"` and sixteen characters of a superseded reply,
   and neither is an example of a voice. A short list is not padded; only a
   fold with nothing quotable at all falls back to them. They ride the persisted row's `verbatim`
   field, so a restart keeps them; a re-summary carries the prior summary
   forward as prose and replaces the quotes with the newer replies.
4. **The newest sealed block is never folded.** The fold is the oldest half of
   the *blocks* with the newest excluded -- one `per_turn` seal is one turn is
   one block -- so at a ceiling of eight it takes four of the seven foldable
   blocks and the last sealed exchange always stays verbatim. Two blocks
   sealed folds one. (A region with no seal marks -- `spend_down`, or one
   rebuilt and not yet sealed -- falls back to the fraction of entries.) A
   minimum of `SUMMARY_MIN_INTERVAL_S` = 60 s between two folds of one region
   guards the case where one fold cannot get under a low ceiling.

**The placeholder persona made this worse, and Ryan's `SOUL.md` is the durable
anchor.** `prompts/SOUL.md`, `IDENTITY.md` and `USER.md` in this repo are
filler of about the right length whose first line says so
(`prompts/PROVENANCE.md`, "Placeholders"); the real files live in Ryan's
workspace on the Mac. A robot whose persona files describe nothing has no
register in the prefix at all, so the transcript was carrying the whole of it
and the summary took the whole of it away. The register line keeps a fold from
drifting; it does not supply a voice, and it is not a substitute for the file
that does.

Tests: `tests/rules/test_history.py` -- a fold leaves the register line and at
least one verbatim assistant line in the assembled prompt, the newest sealed
block is untouched, two sealed blocks fold one, a re-summary carries the prior
summary and the two newest replies, the prompt asks for both sides, and the
persisted row's shape (with and without `verbatim`).

Every turn stays in `turns` whatever the region drops or folds into a summary.

**Session scope, and the day boundary.** One region per `turns.session_id`,
scoped to `state.day_boundary.boundary_seq`, so a probe session's transcript is
never in the robot's prompt and the 04:00 boundary empties the region without
deleting a turn (section 9, "Boundary, not delete"). Recall is scoped the same
way and across every leg — vector, `turns_fts` and `ledger_fts` — which is the
"Recall scope: this session only" row of "Found but unlisted" below, finally
enforced in code (task 13 E.14, defect D-E4); a `ledger` hit that carries no `session_id` at all
(a perception observation, a scheduler job) is kept, because it is something
that happened in the room rather than something a session said.

**Ruling, 2026-09-07 (task 14 close; implement in the next brain slice, not
in task 14).** The summariser under continuous speech: the fold is deferred
until 20 s of silence on the session (a knob), since it is background work,
and the region may run over its ceiling meanwhile at ~45 ms a block. One
backstop: at ceiling plus four blocks the summariser runs exempt from the
voice abort once it is past its prefill, so a long conversation cannot grow
the region without bound. Both branches get a test when implemented. Source:
task 14 F.6.2.3 (summaries 0, deferrals 52, blocks 8 -> 10 under speech;
cleared when the room went quiet).

**Implemented 2026-09-07** (task 18 Part E). Two gates on the fold and nothing
else; the seal and the warm are untouched and still run after every terminal
turn, so the region goes on being a cache hit while it waits.

| | |
|---|---|
| **the silence gate** | a fold is only *attempted* once the session has had no terminal turn for `BRAIN_HISTORY_FOLD_SILENCE_S` (**20 s**, `DEFAULT_FOLD_SILENCE_S` at `brain/src/brain/context/history.py:484`). The timer arms on every terminal turn from the assistant `turns` row's own `ts` (`history.py:956`, `row_epoch` at `:530`), so a brain that restarts into a quiet room folds at once rather than waiting out its own start. `silent_for` `:1098`, `fold_wait_s` `:1121`, `fold_ready` `:1127`, `defer_for_silence` `:1142`; the gate is asked at `brain/src/brain/app.py:1907`. |
| **what waiting costs** | nothing but the ceiling. The region is served verbatim, sealed after every terminal turn and re-warmed as before, and it runs over its ceiling at the 45 ms a held block measured in Part E.2. A deferral is not a failure and not the yield rule's deferral either: no call is made, no backoff advances, and it is counted separately as `deferred_silence`. |
| **the backstop** | at `max_blocks + BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS` **sealed** blocks (**4**, `DEFAULT_FOLD_BACKSTOP_BLOCKS` at `history.py:497`; `at_backstop` at `:1111`) the fold stops waiting and runs whatever the room is doing. The overshoot is bounded by one seal, because the fold is asked after the seal that crossed the line. |
| **"past its prefill"** | the backstop's call asks the gateway for the exemption by tag -- `AMBIENT_EXEMPT_TAG` / `EXEMPT_PAST_PREFILL` at `brain/src/brain/gateway/gateway.py:128-129` -- and `abort_ambient` skips it once it is flagged past-prefill (`_Ambient.exempt` `:256`, `abort` `:265`, the skip and its counter `:650`). The flag is set on the first delta the engine sends (`:756`), which is the honest signal and **the reason the summary call moved to `stream_turn`** (`Brain._summary_completion`, `app.py:2094`): on a non-streaming `complete` the first byte of the response is the response, so a call could only be declared past its prefill by a clock. The time-proxy alternative (the fitted `TTFT = 102.0 ms + 0.4840 ms x uncached token`, `docs/results/12-brain-slice-3.md`) was rejected because the fit describes a request the engine has already started and says nothing about one queued behind another. Below the backstop the call carries no tag and is abortable exactly as before. |
| **what is NOT exempted** | the hold. `_check_ambient_hold` and `Brain._speech_held` are unchanged, backstop or not: F.6.2.3 measured nine summary calls getting *out* under continuous speech and every one of them **aborted**, so the abort was the binding constraint and the hold was not. |
| **where the fold is scheduled** | the existing self-retry, `Brain._arm_summary_retry` (`app.py:2436`), armed on `SessionHistory.next_fold_at` (`history.py:1156`) rather than on the yield rule's flat 5 s. It re-asks every condition when it wakes, is one task, needs no scheduler (the pre-warm seal at start runs before one exists), and is the only thing that can fire a fold under silence -- there is no next terminal turn to carry it. |
| **the knobs** | `BRAIN_HISTORY_FOLD_SILENCE_S=20`, `BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS=4` (`deploy/brain.env.example`). 0 silence folds at the ceiling, as before task 18; 0 backstop blocks makes the backstop the ceiling itself. |
| **where it is visible** | `/health.history`: `fold_silence_s`, `fold_backstop_blocks`, `backstop_blocks`, `silent_for_s`, `at_ceiling`, `at_backstop`, `fold_ready`, `deferred_silence`, `backstop_folds`, `next_fold_at`. `/health.ambient.exempted` counts the aborts NOT made, by consumer, and **`/health.ambient.dropped`** (task 112 C.7.2) counts the deferrals dropped, by consumer -- the other half of the same ruling, which until then had no witness outside `brain.log`. |

Tests: `tests/rules/test_history.py` (the knobs; the fold deferred through six
turns 15 s apart with not one call made; 19 s is not enough and 21 s is; the
armed retry bringing it back when the room goes quiet; the backstop folding
with the session still talking and asking for the exemption; a fold below the
backstop asking for none; the backstop not bypassing the hold; the region
never more than one seal past ceiling + N; the persisted summary unaffected)
and `tests/rules/test_ambient_abort.py` section 4 (an exempt call abortable
before its first token, left alone after it, a call that did not ask aborted
all the same, and a non-streaming call never earning the exemption). Live
check: `bench/18/partE/live_check.sh`.

**Line stamps, and why they may not use `row_epoch`** (task 110 B.5,
2026-09-25, from Ryan: "We should include short timestamps in the
conversation log"). Behind `BRAIN_HISTORY_LINE_STAMPS`, default off in code,
each line becomes `HH:MM label: text` in the robot's timezone, with
`--- Friday 26 Sep ---` written into the line at the region's START and at
every date change (the planning session's ruling, 2026-09-25: with the marker
only at a change, the first line's date was never stated and every stamp
before the first change was a dayless `09:14`; 8 tokens once per region buys
it, and `_last_day` is None both for a fresh region and for one rebuilt from
the store, so the two still produce identical bytes). Cost, measured on all
four Qwen tokenizers on gx10-2 and constant across the clock and four line
shapes: **5 tokens a line** (the brief expected 3 to 4) and 7 or 8 for the
marker over all 365 days of 2026; the full weekday name costs the same as its
abbreviation, so nothing is bought by shortening it, and the unpadded `9:14 `
saves one token at the cost of the column, which is the whole readability.

The stamp comes from the row's own `ts` through `line_epoch`, **never through
`row_epoch` and never from the clock**. `row_epoch` (task 18 Part E, the
silence timer) clamps a FUTURE stamp to now, which is the conservative
direction for a fold that should wait when a clock moves and is fatal here:
the boxes' clocks are skewed by up to about 3 s and not by a constant, so a
row stamped a second ahead of the rendering box renders at `now` -- and `now`
moves on every render, so that one line's bytes move every turn and the
sealed region is re-prefilled for ever, silently, with a plausible stamp on
every line. The first build did exactly this while its docstring asserted the
property the call site did not implement. The parse is now one function,
`_ts_epoch`, shared by both readers; they differ only in what they do about a
clock. A row with no `ts` or an unparseable one gets NO stamp rather than an
invented one, and does not move the day.

The day belongs to the ENTRIES, so `reset()` (the 04:00 boundary) clears it
with them. Left behind, the first line of the new day carried a marker that
the same rows rebuilt from the store after a restart would not, so one set of
rows had two spellings and the rebuilt prefix missed the cache at that line
and every byte after it. `_spend_down`'s drop-oldest is the same question with
the opposite answer and is left alone: popping the front entry can drop a line
that carried a marker and leave that day unstated, and fixing it would mean
rewriting a surviving line's bytes, which is what the design refuses -- and
drop-oldest forces a re-warm anyway.

Tests: `tests/rules/test_history_line_stamps.py` (15), each assertion driven
against a mutation of the finished behaviour as well as fail-first, because
with the module stashed most fail as `AttributeError` on a missing name,
which proves nothing bites; harness and costs in `bench/110/gx10-2/`.

## 9. The 04:00 reset as a boundary

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Schedule | `session-reset`, cron `0 4 * * *`, internal handler, `misfire: skip` | `brain/reachyd/scheduler/jobs.yaml:197-202`; `brain/reachyd/main.py:36-39` | comment: "the 04:00 daily reset (internal: store reset + resident respawn)" | verbatim time; re-derive misfire (skip means a box down at 04:00 never resets that day) |
| Reset action | abort in-flight run (`daily-reset`) → store boundary → fresh in-memory Session (prelude re-arms) → provider respawn | `engine.py:1576-1587` | docstring: "The turns corpus is retained for lcm_grep" | verbatim minus respawn |
| Boundary, not delete | `sessions.reset_seq = MAX(seq)`; turns retained; history and log queries scope to `seq > reset_seq` | `session.py:173-188`, `339-355` | `session.py:174-176`: "Turns are RETAINED (the lcm_grep corpus is corpus-wide, never reset); history queries scope to turns at/after reset_at" | verbatim |
| Boundary key | max seq, not a timestamp | `session.py:181` | "monotonic, unambiguous regardless of ms granularity" | verbatim |
| `/reset` is different | `purge_session` hard-deletes the day's turns (testing only) | `engine.py:1561-1573` | docstring | drop or keep behind the console, not a rule |

## 10. Scheduler rules

All in `brain/reachyd/scheduler/scheduler.py` and `jobs.yaml`.

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Misfire policy per job | `skip` (default) or `coalesce`, declared in `jobs.yaml` | `scheduler.py:48`, `337-342`; `jobs.yaml:12-14` | `jobs.yaml:12-13`: "coalesce = one catch-up run if the fire was missed (daemon was down); skip = no catch-up (high-frequency jobs — no thundering herd)" | verbatim |
| Misfire grace | 3600 s if coalesce, 60 s if skip; APScheduler `coalesce` flag mirrors the policy | `scheduler.py:341` | reason not recorded (initial commit) | re-derive |
| One instance per job | `max_instances=1` | `scheduler.py:342` | design doc line 1561: "prevents pile-up (the spec's anti-'thundering herd' intent, §8)" | verbatim |
| After-guards | job with `after: [deps]` runs only if every dep succeeded within the lookback; else recorded `skipped` | `scheduler.py:148-154`, `215-218` | `scheduler.py:8-10`: "the fetch→summarize and opinions/rituals/digest→becoming ordering, even if a dep ran late or the daemon restarted between them" | verbatim |
| `AFTER_LOOKBACK_S` | 26 h | `scheduler.py:35` | "a dep counts as satisfied if it succeeded within ~a day" | verbatim |
| Boot catch-up | coalesce cron jobs only; run once if `last_success < previous_fire` | `scheduler.py:173-182`, `314-329` | `scheduler.py:11-12`: "a fire missed while reachyd was down is re-run ONCE on boot — but only if the last fire was actually missed" | verbatim |
| Killed-mid-run guard | skip catch-up when `last_started > last_success` | `scheduler.py:179-181` | `scheduler.py:13-14` (ops-6): "fan-out is non-atomic ... DO NOT wholesale re-run it on boot" | verbatim |
| Orphan runs at boot | `running` ledger rows → `error` before catch-up | `scheduler.py:125-131`, `316` | "Boot reconciliation" | verbatim |
| Catch-up off the startup path | run as a background task after the scheduler starts | `main.py:47-62` | `main.py:47-49`: "it can take minutes per missed model job — must not block the socket" | verbatim |
| Previous-fire search window | 8 days | `scheduler.py:157` | "Cheap for the daily/weekly coalesce jobs" | verbatim |
| Wall-clock cap `JOB_TIMEOUT_S` | 1800 s, then SIGTERM group → 5 s → SIGKILL → 10 s | `scheduler.py:34`, `254-281` | `scheduler.py:34`: "nightly engines can be slow; hard cap so a hung run frees the slot"; design doc line 1526 proposed 8 min and said "set the cap above the realistic fan-out max, not below" | re-derive per job on GX10 timings |
| Timeout exit code | 124, state `error` | `scheduler.py:258`, `241` | none | verbatim |
| Sub-minute jobs | `every_s` interval trigger; must be `skip` | `scheduler.py:43-44`, `64-70` | "cron floors at 60s" | verbatim |
| Job env | `MODEL_BACKEND=reachyd`, `REACHYD_URL`, token | `scheduler.py:199-206` | routes engine model calls back through the brain | re-derive (no Claude env) |
| Auth retry | one re-run on a Claude CLI auth signature for `model: true` jobs | `scheduler.py:237-240`, `360-362` | "(no dup spend, L8)" | drop |
| Ledger detail | last 1,000 chars of output kept per run | `scheduler.py:102`, `242` | none | verbatim |

Per-job policy as declared (`jobs.yaml`, line of each `name:`):

| Job | Line | Schedule | Misfire | After |
|---|---|---|---|---|
| briefing-fetch | 20 | `0 6,9,12,15,18,21 * * *` | skip | |
| briefing-summarize | 26 | `1 6,9,12,15,18,21 * * *` | coalesce | briefing-fetch |
| mood-tick | 34 | `*/15 * * * *` | skip | |
| soma-tick | 40 | `*/10 * * * *` | skip | |
| music-scrobble | 46 | `*/10 6-23 * * *` | skip | |
| taste-verdicts | 52 | `*/15 6-23 * * *` | skip | |
| presence-log | 58 | `*/10 * * * *` (24 h since 2026-06-12) | skip | |
| ambient-log | 66 | `* * * * *` | skip | |
| proactive-tick | 72 | `*/5 8-22 * * *` | skip | |
| opinions | 79 | `45 1 * * *` | coalesce | |
| daily-digest | 88 | `30 23 * * *` | coalesce | |
| things | 94 | `5 3 * * *` | skip | |
| becoming | 100 | `15 3 * * *` | coalesce | opinions, daily-digest |
| correspond | 107 | `40 3 * * *` | coalesce | becoming |
| presence-restart | 114 | `45 3 * * *` | skip | |
| mood-rebalance | 120 | `30 8,13,18,22 * * *` | coalesce | |
| reflect | 126 | `50 23 * * sun` | coalesce | |
| eras-weekly | 132 | `40 23 * * sun` | coalesce | |
| scene-gist | 149 | every 20 s | skip | |
| activity-novelty | 159 | every 20 s | skip | |
| predict | 169 | `*/5 * * * *` | skip | |
| rhythm-fold | 179 | `45 4 * * *` | coalesce | |
| qmd-update | 185 | `30 4 * * *` | skip | |
| qmd-embed | 191 | `35 4 * * *` | skip | |
| session-reset | 197 | `0 4 * * *` | skip | |
| log-trim | 204 | `45 4 * * 0` | coalesce | |

### The yield rule in its final form (task 14 Part D, revised by D.10, 2026-09-07)

`REWRITE-PLAN.md` 6.1 says "the scheduler holds the appraiser, gist and
enrichment from the first streamed token until the last audio chunk is out,
then resumes them. The floor classifier is exempt, since it runs on Tier B at
2 % duty." Task 14 Part D built that as a gate on `Scheduler.run_job`
(`brain/scheduler/hold.py`, `SpeechHold`) and measured it working: 0 of 8
appraiser calls ran under audio with the rule on, against 12 of 15 with it off,
and 66 ambient fires refused (D.9.4).

**D.9 then measured what a job-shaped rule cannot reach.** The history
summariser is fired by a store view hook, not by a job, so the hold did not
apply to it: 34 Tier A calls at priority 1, all 34 under audio going out, all
34 `DeadlineExceeded` (D.9.6, defect D-D1). The rule as stated names three
consumers; the rule as it must be enforced is about **what a call is**, not
about who fires it.

The final form, and what is built (task 14 Part D.10):

| | |
|---|---|
| what yields | **every Tier A request at `priority >= 1`**, whoever issues it: the appraiser and `mind_residents:intents` (scheduler jobs), the history summariser (a store view hook), the scene gist and enrichment when perception exists, and the nightly jobs at priority 2. |
| what does not | the turn path, which is `priority = 0` by construction (`RunEngine`, `deep_think`, the camera tool, recall, the prefix warm); and **everything on Tier B**, which is where the floor classifier's `priority = 1` gate call runs. |
| where it is enforced | two places, one of them structural. `Scheduler.run_job` still refuses a held ambient job before the handler runs (so a held fire costs nothing and is counted in `hold.held_by`). `ModelGateway._check_ambient_hold` refuses a held Tier A ambient **call** before anything is sent, from the hold the brain installs on the gateway at `Brain._lifespan`. The second is the one that cannot be forgotten: a consumer written next week is held without registering anywhere. |
| when it is checked | at the fire and at the call, never mid-call. A request already streaming when speech starts finishes: "a hold that is never cleared is worse than a hold that is never taken" (`hold.py`), and D.9.5 measured that leak at two Tier B calls per arm and zero Tier A. |
| what a refused call does | nothing is sent, no engine slot is spent, no `model_gateway` ledger row is written, and `hold.held_by["gateway:<consumer>"]` counts it. The caller treats it as "not now": the appraiser skips the tick, the summariser defers to its next terminal turn without counting a failure or advancing its backoff. |
| the signals | unchanged: `hold()` on the first streamed token or the first audio chunk, `release()` on the last, `HOLD_MAX_S` = 300 s as the leak backstop (`brain/gateway_voice/driven.py`). |
| the knob | `BRAIN_MIND_YIELD`. Off, the valve is a no-op everywhere, including at the gateway -- which is what Part D's `appraiser-on` arm is. |

Tests: `tests/rules/test_yield.py` section 5b (a priority-1 Tier A call is held
whoever issues it; the floor classifier's Tier B call is not; the turn path is
not; a gateway with no valve is unchanged) and `tests/rules/test_history.py`
(the summariser yields, and defers rather than failing).

### The yield rule's second half: the call already in flight (task 14 Part F.6, 2026-09-07)

**A 6.1 addition.** The row above says "at the fire and at the call, never
mid-call", and Part F.3.7 measured what that leaves on the table over one hour
on the robot: of 41 turn calls, **16 met a priority-1 Tier A call already in
flight and their first-token time was 3,017 ms at the median, against 571 ms
for the 25 that met none** (ten met an appraiser, seven the summariser, one
both).
"The valve is asked at the fire and before the call, never mid-call, so an
ambient call that started while the room was quiet is still running when the
next person speaks, and the turn waits behind it."

The planning session's ruling, 2026-09-07, verbatim:

> The yield rule's second half: a voice turn arriving while a priority-1 Tier A
> call is in flight aborts that call (stream close, vLLM stops on disconnect)
> instead of waiting behind it, and the job retries after the reply; measure
> once with ten turns that the 3.0 s straddle TTFT returns to the 0.57 s
> non-straddle figure.

| | |
|---|---|
| what aborts a call | a turn admitted at `USER_PRIORITY` (100) -- `voice` and `web`, which is a person. `RunEngine.submit` calls `ModelGateway.abort_ambient(tier=self.tier)` the moment the gate admits, **before** the run is started and long before the first streamed token takes the hold. |
| what does not | every trigger 6.1 gives a lower priority: proposal delivery 15, proactive and ritual 20, presence 30, the inner voice and its proposal 40. The mind does not get to cancel the mind. A dropped turn aborts nothing: the gate runs first. |
| what is abortable | the same two fields the hold keys on -- an in-flight request with `tier == "a"` and `priority >= AMBIENT_PRIORITY` (1). The turn path is `priority = 0` and is never in the registry; Tier B is not either, so the floor classifier is exempt by the same structure that exempts it from the hold. |
| how it aborts | the awaited future is cancelled, which closes the HTTP connection. Streaming: the pending SSE read, which is task 11's `chat.abort` (the engine stops on disconnect). Non-streaming (`complete`, `complete_json`): the pending POST. **Measured on Tier A, 2026-09-07 02:04-02:06Z** (`bench/14/partF6/`): a 300-token priority-1 request runs **48.8 s** uncancelled, and cancelled at 1.0 s the engine's `vllm:num_requests_running` returns to its baseline in **2.5-3.6 s**. vLLM aborts a cancelled non-streaming request, so the appraiser and the summariser did not have to move to the streaming path. |
| what the aborted call does | raises `AmbientAborted` (`brain/gateway/errors.py`), whose reason word is `aborted_for_voice`. One `model_gateway` ledger row, as for any call, with `error = "AmbientAborted"`. It is **not** a failure: no backoff advances, no `unreachable` verdict is written, nothing counts against a deadline. |
| the retry | "the job retries after the reply". The appraiser's retry is its own next fire, ten seconds later, once the hold is down -- an aborted tick writes no state row, so nothing is deduped away. The summariser's is `Brain._arm_summary_retry`: one task, armed for `SUMMARY_HELD_RETRY_S` (5 s) by `defer_summary`, re-asking every condition when it wakes and deferring again if the robot is still speaking. One retry each time, never a loop. |
| where it is visible | `/health.ambient.in_flight` (the calls that would be aborted right now) and `.aborts` by consumer; `/health.mind.hold.aborted` and `.aborted_by`; `/health.mind.counters.aborted_for_voice`; and the `model_gateway` ledger rows. |
| the knob | none of its own. It is the turn path acting, so `BRAIN_MIND_YIELD` does not gate it; a gateway with no registry (every one built outside this brain) has no `abort_ambient` and the turn goes on unchanged. |

Tests: `tests/contract/test_model_gateway.py` (the registry, the abort of a
non-streaming and of a streaming call, the ledger row, priority 0 and Tier B
untouched, an outer cancellation staying a cancellation) and
`tests/rules/test_ambient_abort.py` (the engine's side, the appraiser aborted
and re-armed, the summariser aborted and retried after the reply).

**Measured on the robot, ten turns, 2026-09-07 02:39-02:44Z**
(`docs/results/14-mind-slice-1.md` F.6.2.3): the straddle penalty is gone —
TTFT p50 **1,424 ms with a priority-1 Tier A call in flight (n=6) against
1,539 ms without (n=25)**, where F.3.7 measured 3,017 against 571. Nine calls
were aborted (seven summariser, two appraiser), every one retried, **zero**
failures and zero backoff, and **zero** Tier A log errors. **One cost, and it
is a real one**: the summary call takes ~20 s and its post-abort retry waits
5 s, so under continuous speech (turns every 15-30 s) it is aborted every time
and never lands — the process before the change landed seven summaries in
fifteen minutes, the process after it landed none in eleven and the region
sat two blocks over its ceiling. Nothing fails and nothing stalls, but a
region only compacts when the room goes quiet. Left as a finding for the
planning session: exempt `history_summary` from the abort, wait for a quiet
window instead of 5 s, or abort only when the ambient call would actually
delay the turn.

### The yield rule's third half: the warm, and Tier B (task 18, 2026-09-07)

**A 6.1 addition, ruled on the engine-contention audit.** Ryan reported TTS
cut-outs while talking to the robot on 2026-09-07 and suspected build or test
contention. The audit
(`docs/results/18-mind-slice-2.md`, "Engine contention during Ryan's spoken
sessions") found **zero** external Tier A, Tier B and `/tokenize` requests
across the 46 minutes of session S7, including the 02:59-03:05Z window the
planning session named, and an underrun rate (0.49 per 100 chunks) identical
to the session that *did* have external traffic. What it found instead was two
of the brain's own calls straddling the replies' audio, both of them outside
the yield rule for a structural reason:

| call | tier / priority | what the audit measured | why the rule missed it |
|---|---|---|---|
| `warm` (the per-turn seal's re-warm) | **a / 0** | straddles ~half the replies in every session, **p50 3.5-4.7 s, max 12.4 s**, 76-77 a session (S5-S8) | priority 0 is the turn's own priority: not ambient, so neither `_check_ambient_hold` nor `abort_ambient` can see it |
| `mind.intent` | **b / 1** | straddles a third of them, **p50 ~2.2 s**, 44-72 a session | the hold was Tier A only, and Tier B was exempt *as a tier* |

(For contrast, the rule was working on everything it did cover: 574 holds on a
turn's first token, 69 on `audio.start`, 70 in-flight Tier A ambient calls
aborted for voice, and 31 of S7's 33 `history_summary` calls aborted rather
than left to straddle.)

The planning session's ruling, 2026-09-07, verbatim:

> the per-turn seal's background warm runs at the held priority (1), so the
> speech hold defers it until the last audio chunk is out, and it is never
> issued while a reply's audio is streaming; it still runs before the next turn
> is likely, and if a turn arrives first the turn's own prefill does the work.
> Same for mind.intent on Tier B if it is not already under the hold's
> exemption rule.

| | |
|---|---|
| the warm's priority | **1**, not 0 (`brain/app.py:181`, `WARM_PRIORITY`; the request at `app.py:1237`). Everything else about the request is unchanged -- same messages, same `tools`, same `max_tokens`, same `consumer=warm` tag, thinking off -- so it still warms the prompt the next turn sends. Priority 1 is what makes the deferral structural: even with the app-side check forgotten, the gateway refuses the call. |
| what the hold now covers | **priority >= 1 on tiers a and b** (`brain/gateway/gateway.py:86`, `HELD_TIERS`; the check at `gateway.py:500`). Both tiers decode on the one GB10, so "Tier B is free while Tier A speaks" was true of the tier's queue and never of the GPU. |
| what stays exempt | **the turn's own path**, named rather than inferred from a tier (`gateway.py:107`, `HOLD_EXEMPT_TAG` / `TURN_PATH_KINDS`, tested at `tests/rules/test_yield.py:861`). The floor classifier is `FLOOR_CLASSIFY_PRIORITY = 1` on tier b and is a **gate call a person is waiting on**, which is what 6.1's "the floor classifier is exempt" always meant; it keeps its exemption through the `kind=floor-classify` tag `gates.py` already stamps, and any gate call written later opts out with `tags["hold_exempt"] = "turn_path"`. Priority 0 is outside the branch as before. |
| deferred, not skipped | a held warm is **owed**, and `SpeechHold.on_release` (`brain/scheduler/hold.py:190`) is the wake-up the valve did not have. `Brain._defer_warm` (`app.py:2277`) records it, `_on_warm_release` (`app.py:2366`) hands it back to the loop, `_run_pending_warms` (`app.py:2398`) issues it once. This is unlike the summariser's deferral, which waits on its own retry timer, because nothing else will pay the warm the seal owes. |
| one per session, latest wins | `Brain._warm_pending` is a dict keyed by session. A talkative minute seals the region after every terminal turn and each seal owes a warm on the same prefix; ten deferrals are one entry, one re-issue (`tests/rules/test_yield.py:954`). |
| a turn arriving first | drops it. The pending warm is registered with the gateway (`ModelGateway.defer_ambient`, `gateway.py:586`) and `abort_ambient` -- which `RunEngine.submit` already calls the moment a voice turn is admitted -- drops it with the calls it aborts (`gateway.py:609`). The ruling's reason: the person's own prompt prefills exactly the prefix the warm was going to prefill, so running it afterwards is contention for a cache that is already warm. Counted, not silent: `/health.prefix_warm_deferrals` and `gateway.ambient_dropped`. |
| a held intent call | `mind.intent` keeps its fire-side check (`mind_loop/loop.py`, `RESIDENTS_JOB:intents`) as the polite half; the gateway is the half that cannot be forgotten. A call the gateway refuses mid-spin hands its utterance **back** (`mind_loop/residents.py:312`) instead of marking it seen, so a held tick loses no intention. |
| the signals and the knob | unchanged: `hold()` on the first streamed token, `release()` on the last audio chunk, `HOLD_MAX_S` 300 s, `BRAIN_MIND_YIELD`. A brain with no valve at all (every gateway and every `Brain` built outside the lifespan) warms exactly as it did. |

Tests: `tests/rules/test_yield.py` section 5c -- **the test the ruling names**
(`test_nothing_but_the_turns_own_request_is_issued_while_it_speaks`, line 884:
a real `SpeechHold`, a real `ModelGateway` over a recording transport, a
reply's stream held open while the seal's warm and an intent call fire, and no
priority-0 call other than the turn's own on the wire between the first
streamed token and the release) -- plus the tier-b hold, the turn-path
exemption, ten seals owing one warm, and the drop on a voice turn;
`tests/rules/test_ambient_abort.py` section 5 (the deferral registry at the
gateway); `tests/test_prefix_warm.py` (the warm's own side: deferred, resumed,
dropped, and the two races).

**Not yet measured.** Every number above is the audit's, from before the
change. Ryan's next spoken session is the measurement: the same table
recomputed should show `warm` and `mind.intent` gone from the "brain ambient
straddles" column, and the underrun rate is the thing to watch beside it --
the audit found no relation between straddles and underruns, so this change is
made because the contention is real and unnecessary, not because the logs
proved it caused the cut-outs.

## 11. History compaction and recall deadline

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Compaction shape | condensed head (one line per older turn, oldest dropped first) + verbatim tail; deterministic, no model call | `compaction.py:1-15`, `55-95` | `compaction.py:12-14`: "compaction shapes what RIDES A PROMPT, never what is remembered" | verbatim |
| `compact_history` tail | 12 turns | `compaction.py:63` | commit `7215701` 2026-06-09 "tier 1"; reason not recorded | verbatim (plan states 12) |
| `compact_history` budget | 6,000 chars | `compaction.py:64` | same; reason not recorded | verbatim (plan states 6k) |
| Head line clip | 110 chars | `compaction.py:19` | reason not recorded | re-derive |
| Tail turn clip | 1,200 chars | `compaction.py:20` | reason not recorded | re-derive |
| History window read | last 60 message-log rows since the reset boundary | `engine.py:972-973` | "more day coverage than a raw window" | re-derive |
| Reseed priming (`compact_transcript`) | last 100 turns → 14-turn tail, 300 chars/line, 4,000 chars total | `compaction.py:98-117`, `21`; `stack.py:136-143` | `stack.py:137-138`: "denser coverage than the old raw-20 tail in the same bytes" | see discrepancy D1; re-derive as the periodic reseed the plan describes |
| Recall voice deadline | knob `recall_deadline_voice_s`, default 0.4 s, bounds 0.0–5.0, for `voice` and `web` | `engine.py:1065-1069`; `brain/reachyd/app.py:1130`, `1159` | commit `a202835` 2026-06-28: "M0 measured qmd hybrid ~21ms p95, so 0.4s is generous" | verbatim value; re-measure on the GX10 |
| Recall wake deadline `RECALL_DEADLINE_S` | 1.5 s | `engine.py:46-47` | commit `2ae09fd` 2026-06-12: "take-if-ready RECALL_DEADLINE_S=1.5s; late result keeps warming the daemon for the next turn" | re-derive |
| Past-deadline behaviour | cancel the recall task, ship the turn recall-less | `engine.py:1070-1076` | `engine.py:1048-1052` (2026-06-12): "the cold qmd CLI cost 3.8-4.4 s SYNC ON THE EVENT LOOP every turn ≥24 chars — most of the felt voice latency" | verbatim |
| Recall is garnish | never raises; failure → empty block | `engine.py:945`, `1089-1090` | comment | verbatim |

## Discrepancies with REWRITE-PLAN 6.1

| # | Plan says | Code has | Where |
|---|---|---|---|
| D1 | "History compaction is append-only with periodic reseed ... Reseed at 12 turns or 6k chars, as today." | No reseed trigger at 12 turns or 6k chars exists. 12 / 6,000 are the shape of `compact_history` (verbatim tail of 12 turns inside a 6,000-char budget), recomputed every turn for the OpenAI-path history. The only reseed is the resident's crash/04:00 respawn priming, `compact_transcript`, at 14 turns / 4,000 chars over the last 100 rows. | `compaction.py:63-64`, `98-99`; `stack.py:136-143` |
| D2 | "Admission priorities: voice and web 100, inner-voice proposal 40, presence 30, proactive and ritual 20, proposal delivery 15." | Matches, plus `inner_voice` 40 (the pre-proposer trigger, still in the table) and an unlisted default of 20 for any unknown trigger. | `engine.py:49-50`, `265` |
| D3 | Floor gate: "deterministic `floor_score` with the Tier B classifier as tie-breaker" | The classifier is the arbiter, not a tie-breaker: when it returns a verdict it overrides the margin in either direction (an AMBIENT verdict drops a turn whose margin is ≥ 0.10; a RESPOND verdict admits one below it). The margin decides only when the classifier is unavailable, times out, is unparseable, or the robot is mid-reply. | `engine.py:700-713` |
| D4 | The three gates are stated as rules. | The floor gate is behind `floor_enabled`, default `False` (a clean bypass), flipped on live 2026-07-09 20:25 per the floor plan; the rest gate is behind `rest_enabled`, default `False`. | `floor.py:36-37`; `rest.py:34-35` |
| D5 | "Rest as a continuous scalar with hysteresis ... with their constants." | The constants are knobs with defaults (τ 60 min, drowsy 0.35, rest 0.15, stir 0.15, night ×2), not code constants; only the hysteresis band (0.06) and the frame step (0.05) are fixed. None has a recorded derivation. | `rest.py:34-43` |
| D6 | "stall watchdog 120 s" | The watchdog is one `sleep(120)` started at launch and never reset by provider events, so it is a 120 s wall-clock cap on every run, not an inactivity timer. The comment at `engine.py:44` and the design doc (line 985, 1641) describe an inactivity timer; the design doc's open decision "confirm the watchdog resets on ANY TurnEvent" was never implemented. On expiry it calls `abort` (terminal ABORTED, reason `stall-timeout`), not ERROR as the comment states. | `engine.py:837-847` |
| D7 | "Ambient consumers yield while the robot is speaking ... the scheduler holds the appraiser, gist and enrichment from the first streamed token until the last audio chunk is out" | Not present anywhere in `brain/reachyd` (nor found in `service/`, `cortex/`, `workspace/scripts/`). The scheduler has no notion of speech state. This is a Hexapod Task 06 conclusion, not an RRRobot rule. | none |
| D8 | "Structural silence: `STAY_SILENT` head-hold classify, 512-char fail-open." | Fail-open at 512 is only one of three flush paths; below the cap, untagged plain prose is held indefinitely until a line-start `SAY:`, a tool call, or the end of the turn. A short untagged reply with no tool call is therefore not streamed at all; it is emitted whole at finalize. | `engine.py:1263-1282`, `1159-1164` |
| D9 | "The 04:00 reset as a boundary, not a delete." | True for the store. But the job is `misfire: skip`, so a brain that is down at 04:00 gets no reset that day and the previous day's history keeps scoping in. | `jobs.yaml:197-202` |
| D10 | "Persist, ack, stream, finalize ordering. The store is the log." | One exception: an ABORTED run with reason `superseded-merge` writes no assistant row, and the superseded run's already-persisted assistant row is scrubbed on a successful revise. | `engine.py:1471-1477`, `1022-1025` |
| D11 | "one terminal frame per run" | An age-capped queued turn that never ran also emits a terminal `run_state aborted` frame and a `start_run`/`end_run` pair, so terminal frames exist for run ids that never streamed. | `engine.py:1525-1532` |
| D12 | "recall 0.4 s voice deadline" | 0.4 s is a knob default (`recall_deadline_voice_s`, bounds 0–5 s), applied to `voice` and `web`; wakes use a separate fixed 1.5 s. | `engine.py:1065-1069`; `app.py:1159` |
| D13 | "context assembly: ... live blocks (`Now`, `Room model`, `Self`)" | Correct, but `## Now` carries a minute-granularity timestamp at the head of the per-turn tail, and the `Self` block has thirteen conditional line kinds. Neither is budgeted; the plan's 500-token tail budget will not hold the current Self block. | `self_block.py:86-102`, `174-375` |
| D14 | "Tool loop ... Eight iterations max." (re-derive list) | 8 exists but was recorded as an unconfirmed proposal ("Confirm 8 is enough for the camera-fetch→Read→answer chain plus a memory_search"); no confirmation in the record. | `engine.py:43`; design doc line 625 |

## Not found

| Item | Status |
|---|---|
| Ambient consumers yield while the robot is speaking (appraiser, gist, enrichment held from first token to last audio chunk) | Not in the code. See D7. |
| A "reseed at 12 turns or 6k chars" trigger | Not in the code. See D1. |
| An inactivity-reset stall watchdog | Not in the code; the 120 s is a fixed cap. See D6. |
| Recorded reasons for: `QUEUE_AGE_CAP_S` beyond "spec §4.2", `HEAD_HOLD_MAX_CHARS` 512, all rest knob defaults, all floor weights and windows (0.6, 0.6, 0.25, 0.15, 0.9, 0.10, 25 s, 45 s), compaction 12 / 6,000 / 110 / 1,200 / 14 / 4,000 / 300, misfire grace 3600 / 60, `iv_proposal_deliver` 15, `VOICE_PRESENCE_FRESH_S` 60 | Reason not recorded in comments, design docs, or commit bodies. The introducing commits (`8cd60b7` "Initial commit", `7215701` "tier 1", `1127aba` "sleeping", `2b3676a` "wip") carry no body. |

## Found but unlisted

Rules present in the audited files that the plan's 6.1 "keep" list does not name.

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Robot queue bound and overflow abort | 256 frames; overflow aborts the run once per run | `hub.py:20`, `98-134` | "a dropped delta = a gap in the spoken stream" (initial commit); H5 latch reset | verbatim rule; re-derive bound |
| Web queue bound | 512, drop-OK | `hub.py:21` | none | re-derive |
| Web-only frames | `inner_voice`, `iv_proposal` frames never reach the robot | `hub.py:85-96`; `engine.py:1358-1360` | "must not reach the robot/TTS" | verbatim rule (reasoning never goes to TTS) |
| Preempt re-admit bound | 8 attempts then BUSY | `engine.py:777`, `791` | none | verbatim |
| Per-turn voice directive | direct turns carry a prompt-only directive: reply now, open with an emotion tag, no `SAY:`, never `STAY_SILENT` | `engine.py:181-189`, `1642` | 2026-06-14: "the one per-turn lever on the warm resident (its system prompt is fixed at spawn)" | re-derive: prompt text belongs to the new persona prompt |
| Per-turn wake tool directive | wakes are nudged to search memory / look before speaking | `engine.py:190-201`, `1654` | 2026-06-17: "wakes almost never recall (~1 memory_search/day across ~280 wakes)" | re-derive with the new inner voice |
| Leading `SAY:` stripped on direct turns | | `engine.py:115-124`, `138-141` | 2026-06-14: "the literal 'SAY:' never reaches TTS" | drop if the new wake grammar has no `SAY:` |
| Image attach (deictic / arrival) | knob-gated off; 800 ms budget; ≤ 2/min and ≤ 6/hr; ≤ 160,000 b64 chars; 2 misses → 5 min cooldown; room snapshot ≤ 60 s and `camera_ok`; one text-only retry if the image turn errors pre-speech | `engine.py:848-906`, `1123-1137` | comments; "§10.1 spike PASSED 2026-06-11" | re-derive under the vision plan |
| Speaker resolution for the live turn | raw diarizer tag resolved to the bound identity before compose; binding votes persisted additively, `speaker_relabel` frame to web | `engine.py:977-988`, `1535-1559` | comments (Stage 0) | verbatim rule |
| Overheard capture from the body | `floor_overhear_external` appends to the same ring with no gate, observe, or turn | `engine.py:1410-1427` | "Track-A plumbing only" | re-derive with the body contract |
| Warm cache refresh gap | knob `warm_cache_refresh_min_s` default 25 s, after committed voice/web turns only | `engine.py:1176-1183`; `app.py:1131` | none | drop or re-derive with recall |
| Recall scope | this session only; spoken assistant turns only; user turns with `via` voice/web only; bracket-led text dropped | `recall.py:46-82` | commit `a202835` 2026-06-28 | verbatim rule |
| Resident reseed source | last 100 message-log rows | `stack.py:140` | none | re-derive |
| Store history scoping helper | `max_seq` since reset backs the dual-resident alignment check | `session.py:356-360` | none | drop with dual resident |
| Silent-misfire alert | voice/web SILENT raises an operator alert | `engine.py:1451-1455` | 2026-06-10 | verbatim rule; new transport |
| Proposal consume / respool | delivered IV proposal consumed only on a committed FINAL/SILENT; SILENT respools reflective proposals (cap 2) | `engine.py:1165-1174` | "act-shapes §4.4" | drop with the proposer |
| Quiet hours default | 23:00 to 08:00, wrap-aware, knobs `quiet_start` / `quiet_end` | `rest.py:72-85`; `self_block.py:295-298`; `app.py:1014` | "was hardcoded 23-8" | verbatim as knobs |
| Reach-out hint gate in Self | cooled ≥ 20 h since last reach-out, not quiet, ≥ 30 min since last social beat; question shown when salience ≥ 0.7 | `self_block.py:293-331` | design doc line 1213 (OpenClaw parity) | re-derive under the proactive rules doc |
| Realign note age | ≤ 10 days, notable first | `self_block.py:275-290` | "(E2 reflection)" | re-derive |
| Soma freshness | Body line only when `soma.json` updated ≤ 1,500 s and knob `soma_enabled` | `self_block.py:198-225` | "never speak a stale `degraded` through a dead soma-tick — the 06-23 scar" | verbatim rule |
| Bootstrap per-file cap disabled | per-file cap = total | `bootstrap.py:23-28` | 2026-06-20, AGENTS.md truncation | re-derive in tokens |
| Boot orphan reconcile of runs | | `session.py:439-446` | ops-6 | verbatim |
