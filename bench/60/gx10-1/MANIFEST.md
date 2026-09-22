# Task 60 frozen run manifest v1

Fixture SHA256 (canonical sorted JSON excluding sha256):
4fa394584f833bd07da0a25bec58579f3ff21f8cb84dca61e70af464ba63e48a.
Freeze completed before any generation. 90 tokenizer POSTs plus 2 preliminary
size checks. Ordinary case ~18,964 tokens; long case 28,760. Exact counts and
all paired body hashes in freeze.json. Production bootstrap retained whole;
no history truncation. Fixture deviations are recorded in fixture.json.

Generation ceiling BEFORE execution: at most 9 initial current-engine quality
requests with ambient producers present; then at most 144 current-engine and
144 retained-baseline requests in the fixed schedule, plus at most 10 real
isolated-component requests on each engine. Maximum 317 generation POSTs
across all runs, including warm/probe/cancel/failure. No automatic retry.
Each HTTP schedule <=1800 seconds, each integration <=240 seconds; per HTTP
request 60 seconds. Initial attempt <=600 seconds. No parallel generations
except one warm being cancelled before one foreground in the isolated sequence.
Tokenization budget 100 POSTs for the frozen suite (92 consumed).

Each full schedule: 9 objective cases; 12 budget pairs (6 ordinary completion,
6 fixed assistant continuation), each arm 3 one-token warms + 1 measured request;
6 warm-policy pairs each with 1/3 one-token warms and a measured next turn;
3 generated-history conversational turns. 9+96+36+3=144. Temperature 0,
thinking false, budget21 versus absent; max answer tokens384. A one-token warm
is intentionally capped and is not a quality answer. The actual terminal cap
is retained. All answer length terminations fail. Namespace occurs before
history and after immutable production bootstrap; bootstrap sharing is declared.

Keep rule: current identity unchanged; production latest-state runs inactive,
no engine ERROR since discovered Application startup complete timestamp,
models200; production onset not active or changed. Abort on new run/onset,
load at admission, memory below4GiB, or time/count ceiling. Queue/prefill/
inference/success deltas each exactly1; no preemption or running/waiting at
completion. Warm failures propagate to pair exclusion. Budget pairs require
stable last two warm cache counts and equal measured prompt/cache counts.
Warm pairs require equal prompt and first-warm cached counts. Unknown counts
exclude; never substitute zero. Prompt/generated total metric deltas recorded
when available, absence explicit. No retries chasing clean pairs.

Single completions and fixed assistant-continuation completions are labeled
separately; neither is a measured production two-request audio path. Clause
marker uses production cut_at_first_clause(default floor0); JSON may have no
release boundary. Completion throughput is tokens per whole request second,
not decode-only rate. First content/tool/any timestamps distinct; text != audio.

Blinded review anchors, fixed before generation: each output gets 0/1/2 for
factual consistency (contradiction / incomplete / fully consistent), reference
continuity (lost / ambiguous / correct), relevance (unrelated / excess / direct),
and natural personality (robotic or intrusive / acceptable / concise conversational).
Exact JSON objective subset is scored separately; malformed/duplicate/extra or
contradictory keys fail. Generated-history text receives review, not JSON score.
Review excludes engine/arm/order from presented output; key stored separately.

Isolation: no Brain lifespan/server/robot transport, STT/TTS or external tools.
Actual Brain, ContextAssembler, ModelGateway, RunEngine and MindLoop run with
own tmpfs Store/OnsetWriter; foreground broadcast is default no-op. No production
DB writes. Existing production DB opened mode=ro for gate; onset read-only.
Offline sequence passed 6 mocked requests; saved offline-v2 result.

Supervision: systemd user SERVICE, not scope; MemoryMax768M RuntimeMax2100s
(300s integration), log under /dev/shm/hexapod-task60. Poll at <=60s intervals.
Initial quality attempt has no service changes. Any producer hold/engine swap
requires separate tested operational manifest, clean revision+writers check,
unit no-op/readback and same-call gate; planning announcement BEFORE execution.
Restoration must be in service finally/ExecStopPost and preserve original unit
states and current candidate, including failure. No engine operations authorized
by this file alone until concrete restoration script has been reviewed.

Hold actor review v2: require exact expected HEAD, full clean brain/tests including untracked, matching tested production-tree revision, and inactive test writer. Direct existing .venv/bin/python3 child, terminate/reap before restore on timeout/signal. Restoration attempts both units and aggregates failures. Offline fault controls in offline-checks-v2.txt. Service RuntimeMax2300s and TimeoutStopSec120s leave room for bounded 1800s+240s work and restoration.

Post-recovery amendment before controlled measurements: abort if available<4GiB
or (free<2.5GiB AND available<11GiB). Per-second memory/PSI retained for HTTP
and actual-component tracks. Initial admission failed before any hold/request
because prior boot had been stopped by unchanged watchdog. Request ceiling
unchanged; initial attempt consumed1 of its9. Whole-request throughput retained;
separate decode estimate is (completion_tokens-1)/(terminal-first_any), explicitly
client-event based rather than token-aligned. No broad test rerun beside engine.

Retained baseline execution: swap.py with exact tested HEAD, full clean tracked
and brain/tests untracked checks, unchanged tested production tree, inactive
current-window/test writers, byte-identical installed units and effective
readback, same-call current boot gate. Independent hexapod-task60-swap.service,
MemoryMax768M RuntimeMax5700s TimeoutStopSec1700s KillModecontrol-group;
ExecStopPost=existing venv python + absolute swap.py --restore --window SAME.
This longer stop allowance covers the reviewed bounded restoration boot.
See swap-dry-run.json for full target IDs and command order; boot/KV/listener/
policy/gate receipts are saved on both arms. Actor intent without active unit
fails explicitly and cannot start a duplicate. Current must be ready before
producer restoration; failed restore is an active recovery blocker, never
silent completion. No additional generation requests: baseline144+<=10 still
fits317 overall ceiling (current151 incl initial has now been consumed).
