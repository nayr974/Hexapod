# RRRobot: review for bringing the stack fully on-device

Reviewed 2026-09-01 against `C:\Repos\RRRobot` (HEAD `fae7481`). Goal: run the
whole Reachy stack offline on one Mac mini M5 Pro 64 GB carried by the hexapod,
replacing the Cortex GPU workstation and the Claude subscription path.

Companion document: `DESIGN-SUMMARY.md` (hexapod base, power, compute choice).

## 1. Verdict

It is feasible, and the codebase is closer to ready than its docs suggest. The
brain already has a complete OpenAI-compatible actuator path (`CortexResident`
plus the registry's `openai` tool family), every workspace engine already calls
the brain with a `backend` pin, and the Cortex gateway, VAD and TTS adapter are
pure Python and portable. The seams you need are already seams.

Three things do not port and must be replaced or dropped:

1. **Every CUDA engine**: vLLM Qwen3.6-27B INT8, parakeet.cpp STT, Fish s2-pro
   TTS via vLLM-Omni. These are the whole of Cortex's model layer.
2. **Every Claude-CLI path**: the interactive resident, the inner-voice
   proposer with its read-only mandate probe, `deep_think`, and all unpinned
   one-shots (which is every nightly engine).
3. **Cross-box isolation**: today the 27B is protected from the appraiser, scene
   gist, SEV detector and floor classifier by vLLM priority scheduling, OS nice,
   and the fact that they hit a different machine. On one MLX process there is
   no global gate at all.

The honest performance expectation: conversational time to first word goes
from roughly 1.5 s on Cortex to an estimated 3 to 4.5 s on the mini. That is
worse than Cortex and better than the ElevenLabs-plus-Claude system the robot
ran on before Cortex (5.5 to 8.3 s measured). The filler-sound machinery on the
robot was built to mask exactly this range.

## 2. What runs today

Three hosts on one LAN.

| Host | Runs | Notes |
|---|---|---|
| Reachy Pi CM4, 4 cores | `robot/`: audio subprocess (Silero VAD, PCM16 uplink to Cortex, TTS playback), vision subprocess (YuNet or Coral face tracking), 47 Hz motion, brain WS client | Streams mic continuously to `CORTEX_WS_URL`; polls face service at 4 Hz; serves `/camera/latest.jpg` on `:8765` |
| M2 Mac mini, 8 GB | `brain/` reachyd (Claude resident, MCP tools, scheduler, session store, console), `service/` perception (SCRFD, AdaFace, yolo11x-pose, YOLO-World, DINOv2, Depth Anything on CoreML), qmd daemon, inner-voice daemon, SEV detector, nightly engines | RAM-starved: the 4B local appraiser swaps, presence leaks ~700 MB/day and is restarted nightly, docs call a RAM upgrade "the single unlock" |
| Windows workstation, RTX PRO 6000 96 GB | `cortex/`: vLLM Qwen3.6-27B INT8 (~54 GB), parakeet.cpp STT (nemotron-speech-streaming 0.6B, ~2 GB), Fish s2-pro TTS (~16 to 19 GB), Silero VAD and turn detection (CPU), bge reranker (CPU), Sortformer diarization (CPU, off), earshot CLAP (CPU, off) | Gateway on Windows, engines in WSL2 and Docker |

Measured Cortex figures the migration is competing with:

| Metric | Cortex today |
|---|---|
| LLM decode, single stream | ~94 tok/s |
| LLM TTFT, warm prefix cache | ~85 ms (turn-level ~0.4 to 0.6 s) |
| LLM TTFT, cold prefix | 2.7 to 10 s |
| Aggregate at 4 concurrent | ~244 tok/s |
| TTS first audio, warm | ~150 to 250 ms |
| STT offline rescore | ~50 ms |
| Resident input floor | ~19k tokens/turn after tool trimming, ~32k before |

## 3. Memory budget on the M5 Pro 64 GB

| Component | Estimate |
|---|---|
| Qwen3.8-27B weights, 4-bit / 8-bit | 16 GB / 28 GB |
| Small tier model (4B class, 4-bit, multimodal) | ~3 GB |
| KV and recurrent caches, 5 or 6 pinned contexts | 2 to 4 GB |
| STT (Parakeet 0.6B) | 1 to 2 GB |
| TTS (Kokoro class) | ~0.5 GB |
| bge reranker GGUF | ~0.7 GB |
| earshot CLAP, if kept | ~0.6 GB |
| Perception daemon and FRS | 2 to 3 GB, plus the daily leak |
| qmd daemon | ~0.7 GB |
| reachyd, engines, inner voice, SEV, OS | 5 to 7 GB |
| **Total** | **~32 GB at 4-bit, ~44 GB at 8-bit** |

Either quantization fits. 8-bit costs roughly a third of the decode speed and
doubles the weight footprint. Start at 4-bit or 6-bit, measure quality on the
nightly `becoming` pass, and only go to 8-bit if it shows.

## 4. Latency reality check

Estimates for the M5 Pro on a 27B dense model at 4-bit. Nothing in this table is
measured yet.

| Stage | Cortex today | Mac mini, estimate |
|---|---|---|
| Decode | ~94 tok/s | 15 to 20 tok/s, 25 to 30 with the MTP variant |
| Prefill | thousands of tok/s | 500 to 900 tok/s |
| Per-turn prefill, cached prefix, ~1.5 to 3k volatile tokens | ~0.3 s | 2 to 4 s |
| Cold prefill of the ~15 to 19k token bootstrap | ~2 s | 25 to 40 s, boot-time only if the cache is never evicted |
| End of speech to first word | ~1.5 s | 3 to 4.5 s |

Two consequences follow.

**The bootstrap prefix must never leave the cache.** On Cortex, eviction was
already named the make-or-break risk. On the mini the penalty is ten times
larger. Every consumer that shares the 27B must run inside one process that
owns the caches, and the conversation cache must be pinned. This is the cache
broker design in `DESIGN-SUMMARY.md` section 8.

**Volatile tokens per turn are the cost that matters.** Today the per-turn
tail is the wall clock, the whole of `ROOM.md` uncapped, the Self block,
Tier-1 recall (1,600 chars), warm-cache lines, and the compacted history. The
history is the problem: `compact_history` rebuilds the condensed head every
turn past 12 turns, so the reusable prefix is the system message only. Making
history append-only with a periodic reseed, and capping `ROOM.md`, would take
per-turn prefill from 2 to 4 s toward 1 s.

## 5. Recommended target architecture

One Mac, one inference process, two model tiers, priorities enforced in-process.

**Tier A, Qwen3.8-27B.** Interactive turns, the inner-voice proposer, nightly
engines, on-demand vision in conversation. Served by an in-process cache broker
that exposes the OpenAI `/v1` surface the brain already speaks. Pinned caches
for the conversation and the proposer, ephemeral caches from saved prefixes
for everything else.

**Tier B, a 4B-class multimodal model.** The inner-voice appraiser (every 10 s,
~5k tokens of prompt), the floor classifier (1.0 s timeout, fires on every STT
final), activity canonicalization, predict, taste verdicts, scene gist every 20
s, SEV clip description, enrichment captions, person-state reads. This is the
repo's own hardware-gated roadmap items 1 and 2, now unblocked: the appraiser
was already designed around `mlx-community/Qwen3.5-4B-4bit` via mlx-lm and
the roadmap already planned to load it through mlx-vlm for vision.

**Priority gate.** The brain already sends `priority` 0 for the resident and 1
for one-shots on every OpenAI request. Honour that field in the broker with a
strict ordering: interactive turn, then floor classifier, then appraiser, then
gist and SEV, then warm-cache distill, then nightly engines. A Tier B request
never blocks a Tier A one because they are different models, but they share
the GPU, so Tier B work should yield at token granularity when Tier A is
streaming.

**Voice.** Run the Cortex *gateway* on the Mac. To be explicit: "Cortex" in
this repo is two things. The gateway is the code in `cortex/app/` (FastAPI
router, `/v1/realtime`, Silero VAD, the turn-detection state machine, the TTS
adapter), pure Python and numpy, no CUDA. The engines are the CUDA processes
it proxies to (vLLM, parakeet.cpp, Fish). The workstation and every engine
go away. The gateway moves to the Mac with its three engine URLs pointed at
localhost. It carries the tuned endpointing thresholds, barge-in gating and
the exact protocol the Pi already speaks, which is why it is worth keeping.

The result is three processes on one box: the MLX broker owning the models,
the voice gateway owning turn-taking and audio, and reachyd owning the
conversation. Same seams as today, minus the LAN hops.

## 6. Component-by-component migration

| Component | Today | On-device replacement | Effort |
|---|---|---|---|
| Cortex gateway, `/v1/realtime`, VAD, turn endpointer | FastAPI on Windows, Silero ONNX CPU | Same code on macOS. Stage `silero_vad.onnx`. `smart-turn` was never deployed, keep `TURN_ENDPOINTER=silence` | Config and path cleanup only |
| LLM and VLM | vLLM Qwen3.6-27B INT8, MTP, prefix caching, video mux | Qwen3.8-27B on MLX behind the cache broker. No mp4 mux: `app/video.py` already fails open to the multi-image path | New serving process; brain unchanged |
| STT | parakeet.cpp CUDA, nemotron cache-aware streaming 0.6B, offline TDT rescore | Lowest risk: `engines/parakeet_stt.py`, the sherpa-onnx CPU Parakeet TDT engine already wired as the fallback at ~50× realtime. Better: parakeet-mlx on the GPU. Lose the learned `<EOU>` hint unless the streaming model gets an MLX port; the silence endpointer already handles that case | Env flip for sherpa; moderate for MLX |
| TTS | Fish s2-pro via vLLM-Omni, Sohee voice clone, inline `[tags]` | Kokoro through the existing backend-agnostic adapter (`engines/streaming_tts.py`, OpenAI `/v1/audio/speech` streaming). The adapter resamples any rate to 24 kHz. Lose the Sohee clone and the inline emotion tags; the `instructions` field was already inert on Fish. mlx-audio ports of Fish S1-mini or similar can be tried later for the clone | Env flip plus one backend process |
| Diarization | Sortformer via NeMo, CPU, default off | Drop. NeMo on macOS is not worth the fight and it is off today | None |
| Reranker | bge-reranker-v2-m3 GGUF via llama-server, CPU | Same GGUF via llama.cpp on Metal | Trivial |
| earshot | CLAP on CPU torch, off | Portable as-is if wanted. Costs ~0.6 GB and two inferences per second | None |
| Perception service | Already on the M2 with CoreML | Carry over. Expect it to get faster. Fix `presence-daemon.plist` `ProcessType=Background`, which the spec records as a 2 to 3× slowdown | Config |
| qmd memory search | node, local index and embedder | Carry over. Pre-install node and the embedding model | None |
| Interactive resident | Claude CLI warm process, MCP tools, dual-resident routing | `CortexResident` pointed at the local broker. Resident tier `cortex` is already a supported selection. The engine, tool registry, console and store are unchanged | Config |
| Inner-voice proposer | Always Claude, read-only proven by `ro_assert.py` parsing Claude's init event | A second `CortexResident` built with a read-only tool family. Add an `openai_ro` family to the registry mirroring `mcp_ro`. The read-only guarantee then holds by construction and the probe is deleted | Small code change |
| `deep_think` | Opus one-shot with its own tool loop | Route to Tier A with thinking enabled and a higher token budget. The spoken placeholder already masks the latency | Small code change |
| Nightly engines and one-shots | `router.one_shot()` always returns Claude | Make it return the cortex provider, or set every engine's `backend` pin. ~20 one-shots in the 01:45 to 03:40 window, `becoming` alone is 8, corpus up to 200k chars | One-line router change plus a soak of the nightly window |
| Robot body | Talks to Cortex, brain and face service by env var | Point all three at the Mac's address on the robot's own network | Config |

## 7. Network dependencies to cut or pre-stage

Internet, must go or degrade:

- `briefing-fetch`: Environment Canada weather, 18 RSS feeds, 2 iCal calendars. The digest becomes stale. Either disable the briefing faculty or accept a "no news today" line.
- `web_search` (ddgs) and `web_fetch` tools. Disable in the registry; they already fail clean.
- `deep_think` and OpenRouter. Replaced or removed per section 6.
- Model downloads at cold start: SCRFD `buffalo_l.zip` (~280 MB), YuNet from OpenCV Zoo, fastembed bge-small in `sev_common.py`, Silero via fastrtc on the Pi, CLAP, Parakeet, Kokoro, Sortformer. Every one of these must be staged in the image before the robot leaves the desk.

LAN, only when docked:

- Roon and Home Assistant tools and the music scrobbler. Keep them optional; they fail soft already.

Onboard network the robot must provide itself:

- Reachy Wireless to Mac over Wi-Fi (the robot's own access point).
- Perception service to `robot:8765/camera/latest.jpg` at 4 Hz and the robot back to `service:18791/faces.json` at 4 Hz. Both directions, same link.

## 8. Code changes actually required

Small list. Everything else is configuration.

1. `brain/reachyd/providers/router.py` `one_shot()`: return the cortex provider instead of Claude, or honour `vision=`. Today it always returns Claude and ignores the argument.
2. `brain/reachyd/tools/registry.py`: add an `openai_ro` family; `router.resident()` builds the IV proc as a `CortexResident` with that family. Delete `ro_assert.py` and the `verify_iv_readonly` startup gate.
3. `brain/reachyd/tools/deep_think.py`: swap the hard-coded `claude-opus-4-8` one-shot for a Tier A call with thinking on.
4. `brain/reachyd/turn/compaction.py`: append-only history mode with periodic reseed, so the cached prefix extends past the system message.
5. `brain/reachyd/context/self_block.py`: cap `ROOM.md` when composing the live block.
6. `cortex/engines/run-*.sh`, `scripts/*.ps1`: macOS launch scripts. The WSL scripts hard-code `/mnt/c/repos/rrrobot/cortex` and `~/miniconda3`.
7. `workspace-engines/scripts/sev_detector.py`: it bypasses the brain and hits Cortex directly at `10.0.0.26:18800`. Point it at the broker, or route it through `/v1/complete` like its siblings.
8. `brain/deploy/*.plist`: drop `CLAUDE_CODE_OAUTH_TOKEN`; the scheduler's `ensure_authenticated` (`claude -p ok`) becomes a no-op.
9. New: the cache broker serving process. This is the one real build.

## 9. Mobile-base implications, separate from compute

The body code assumes it is bolted to a desk and that body yaw is the only
ego-rotation. On a hexapod:

- `MovementManager.get_camera_bearing()` computes azimuth as body yaw plus head yaw. Remembered object bearings and `[LOOK:<object>]` resolve in that frame. They need the base's heading from the navigation stack.
- Body-follow, `DirectedTurnVoice`, DoA turns and `[LOOK:left|right]` command absolute body yaw against a fixed neutral.
- `motion_react` rejects ego-motion by locality. Base translation produces parallax it will misclassify.
- `touch.py` gates bump detection on the body being commanded quiet. Walking vibration will read as touch.
- The perception daemon and spatial object memory assume a fixed camera pose.

None of this blocks the compute migration. It is the next project after it.

## 10. Repo findings

- **Secrets in git.** `robot/.env.cleanup-bak` is tracked and contains non-empty values for `ELEVENLABS_API_KEY`, `CORTEX_AUTH_TOKEN`, `FACE_WIDE_SERVICE_TOKEN` and `VOICE_ID_SERVICE_TOKEN`. The repo is on GitHub. Rotate the live tokens and remove the file from tracking. Rewriting history is your call.
- `brain/reachyd.egg-info/` is tracked. Build output, should be ignored.
- Stale docs: `cortex/SERVICE_SPEC.md` and `DESIGN.md` diagrams still mark STT and TTS as planned. The robot README still describes Sortformer as the STT engine.
- `service/presence-daemon.plist` still runs `ProcessType=Background` despite the spec recording the throughput penalty.
- The presence daemon leaks ~700 MB/day and is papered over by a nightly restart. On a 64 GB box this stops hurting, but it is still a leak.
- `config/models.json` registers only the LLM and reranker. STT and TTS are reached by env var, not by the registry. Fine, but undocumented.
- There is no global model concurrency gate anywhere. Today's isolation is vLLM priority, OS nice, and separate machines. This is the design gap the broker has to close.
- Golden tests are model-free and portable: 114 in brain, plus robot, cortex and service suites. They will carry the migration.

## 11. Phased plan

Each phase is reversible by flipping a backend flag, in the same style as the
Cortex cutover.

1. **Broker on the desk.** Stand up the MLX broker with Qwen3.8-27B on the new Mac next to the existing stack. Point `CORTEX_BASE_URL` at it, set the resident tier to `cortex`. Measure TTFT with the real bootstrap. This A/B runs with the workstation still live.
2. **Tier B.** Load the 4B model in the same process. Route appraiser, floor, gist, SEV, enrichment to it. Implement the priority gate. Watch the interactive TTFT stay flat while the ambient load runs.
3. **Voice.** Run the gateway on the Mac with sherpa-onnx STT and Kokoro TTS. Flip the robot's `CORTEX_WS_URL`. Retune `_ACTION_QUIET_GAP_S` and `_ACTION_STALL_CAP_S` for the new first-audio cadence, as the Cortex cutover did.
4. **Cut the cord.** Route one-shots to the broker, build the read-only proposer, replace `deep_think`, disable web tools and briefing fetch, stage every model file. Remove the OAuth token. Run the nightly window for a week.
5. **Consolidate.** Move perception, qmd and the daemons from the M2 to the new Mac. Fix the plist. Soak for memory and thermals inside an enclosure.
6. **Decommission** the workstation and the M2. Then start on section 9.
