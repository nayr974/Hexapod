# The SEV detector: extracted rules and constants

The **producer** of the old app's temporal-activity events — a short clip of frames sent to a
VLM as one video, which answered with what is going on, what just changed, and how significant
that change was. `docs/rules/mind-faculties.md` section 23 holds a *different* organ (activity
novelty, fed by the scene gist); section 13 below establishes what actually joins the two, which
is less than the names suggest.

Source: `/home/ryan/Repos/RRRobot` at `487a4db` (Sun Sep 6 09:09:04 2026 +0000), read
2026-09-17 (`git -C /home/ryan/Repos/RRRobot log -1 --format='%h %ad'`). **Every path in this
file is an RRRobot path, not a Hexapod path.** Nothing here exists in this repo; where a path
could be mistaken for one of ours it is prefixed `RRRobot:`.

Reasons are quoted from the comment or docstring at the cited line, or from the introducing
commit (`git -C /home/ryan/Repos/RRRobot log -S '<value>' --format='%h %ad %s'`). Many of the
SEV values arrive in one squashed commit (`845b4ee 2026-06-15 "sev: review hardening — central
defaults, dedup-on-write ring, bounded I/O"`, and again in `99d3be6 2026-07-03 "feat: soma
interoception + ambient hearing v1→v2 …"`, which carries the 2026-07-02 prompt rewrite among a
dozen unrelated things), so for those the comment is the only reason and the commit is only a
date. **"unrecorded" means no comment, docstring, commit body or design note gives a reason for
that specific value** — it is not shorthand for "obvious"; do not supply one.

Port note vocabulary, as in `body-camera.md` and `perception.md`: **carry** (verbatim),
**re-derive** (keep the rule, re-measure or re-implement the value), **drop** (not carried).

Two extraction hazards specific to this module:

- **The live knob file is not in the repo.** Every constant below is a *code default* from
  `RRRobot: workspace-engines/scripts/sev_common.py:33-71`, read through `C.kget()`, and the
  running detector read `state/vision_knobs.json` on the Mac, which is gitignored. One
  build note recorded the live values it found by reading that file on 2026-07-10
  (`RRRobot: docs/build-notes/multimodal-cognition-integration-dossier-2026-07-10.md:104-113`);
  where a live value is known it is given beside the default and **they differ on four knobs**.
  Section 2 is where that matters most.
- **Line numbers in RRRobot's own build notes are stale.** The dossier cites
  `sev_detector.py:305`, `:248`, `:264-265`, `:468-475`; `ab16d6b` (2026-07-11) moved all of
  them. Line numbers in this file are from `487a4db`, which is the commit the rest of
  `docs/rules/` was read at.

---

## 0. The answer to the question this file was written for

Ryan asked where "a series of frames over time is sent to the model to capture temporal events,
e.g. a man sat down at a desk, a man drinks from a cup, a man is lifting weights, along with a
novelty assessment" sits in the plan.

**It is a port, not a build.** The old detector did exactly that, and more specifically than the
description: it sent a *sequence*, the sequence was muxed into an **mp4** so the model took its
true temporal path rather than seeing a pile of stills, and each record carried a novelty score
and a composed salience. The live clip was **16 frames 0.25 s apart — 4 s of wall time at 4 fps**
(`vision_knobs.json` as read 2026-07-10). Two of Ryan's three examples are in the source as
prompt examples or as tuning anecdotes: "stands up" is in the prompt
(`RRRobot: workspace-engines/scripts/sev_detector.py:84`) and "lifting weights, motion 111" is
the worked example in the comment that explains the emit rule
(`RRRobot: workspace-engines/scripts/sev_detector.py:361-365`).

What is **not** already built, and what the next slice would have to decide, is section 15.

---

## 1. Where it ran, and what launched it

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Host | the **Mac** (10.0.0.6), beside the presence daemon, FRS and reachyd — not the robot, not the GPU box | `RRRobot: AGENTS.md:56`, `:82` | "Mac 10.0.0.6 — reachyd, presence daemon, FRS, S1 daemon, SEV detector" | **re-derive.** On the hexapod there is no Mac; the producer and the perception daemon are still co-located, which is what the design depended on (section 3) |
| Launcher | launchd agent `local.reachy.sev-detector`, `KeepAlive true`, `RunAtLoad true`, `ThrottleInterval 30` | `RRRobot: brain/deploy/local.reachy.sev-detector.plist` | "KeepAlive, nice 20" (`AGENTS.md:86`) | **carry the shape.** A systemd unit with `Restart=always` and `RestartSec=30` |
| Scheduling posture | `Nice 20`, `LowPriorityIO true`, `ProcessType Background` | same plist | unrecorded — the plist carries no comment | **carry the intent, re-derive the mechanism.** The intent is visible in the *request* too: `priority: 1` so a live turn preempts it (section 4). A GB10 equivalent is a low cgroup weight, not a nice value |
| Interpreter | `workspace/.venv-iv/bin/python`, working dir `workspace/scripts` | same plist | the detector needs `cv2` + `numpy`, absent from the plain workspace venv: "cv2 unavailable — run with .venv-iv python" (`sev_detector.py:494`, `:530`) | **carry the warning.** This is the same overlay-venv hazard CLAUDE.md records for task 35's replays: the detector *degrades to doing nothing* rather than failing loudly when cv2 is missing |
| Never raises, never acts | "Always runs and writes log-only — it never wakes the agent or moves a value (that is the IV's job, gated separately). Never raises; resilient backoff." | `sev_detector.py:10-11` | quoted | **carry, non-negotiable.** Every downstream gate in sections 10-13 assumes the producer is log-only |
| One CLI flag | `--once` | `sev_detector.py:573-575` | for the test/eval path | carry |

## 2. The frame cadence — a sequence, and how long a sequence was

**This is the crux.** Two loops existed in the same binary. `run()` chose between them:
`SEV_BUFFERED=1` in the environment wins, else the `sev_buffered` knob, else legacy
(`sev_detector.py:518-525`).

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Which loop actually ran | **the legacy grab-per-cycle loop.** The plist sets no `SEV_BUFFERED`, and the buffered knobs were absent from the live `vision_knobs.json`, so `bool(C.knob("sev_buffered"))` was falsey | `RRRobot: brain/deploy/local.reachy.sev-detector.plist` (no `SEV_BUFFERED`); `sev_common.py:50` (`"sev_buffered": False`); `sev_detector.py:521-525`; observed live in `RRRobot: docs/build-notes/multimodal-cognition-integration-dossier-2026-07-10.md:110-114` | "the deployed detector is running the **LEGACY** grab-per-cycle loop, not buffered … Design A is therefore **built but NOT deployed**" (dossier, 2026-07-10) | **decide once and build one.** Carrying both is how a repo ends up with a measured design that never ran |
| **Clip size, live** | **`sev_frames` 16 frames, `sev_interval_s` 0.25 s apart — a 4 s clip at 4 fps** | dossier `:106-107` reading `state/vision_knobs.json` on 2026-07-10 | unrecorded. The knobs file carries no comments, and no commit body explains 16/0.25. The corroborating constant is `DEFAULT_VIDEO_FPS = 4.0   # robot capture rate` in the gateway (`RRRobot: cortex/app/video.py:27`) | **re-derive.** See the next row: the code default disagrees with the live value, and the *design note* disagrees with both |
| Clip size, code default | `sev_frames` 6, `sev_interval_s` 0.4 — a 2 s clip at 2.5 fps | `sev_common.py:40`; entered at `845b4ee` 2026-06-15 | the defaults table's own contract: "These MUST equal the validated live values in `state/vision_knobs.json` so a missing/reset knobs file degrades to the intended TUNED behavior" (`sev_common.py:28-32`) — **and by 2026-07-10 they did not.** The cure the file names for exactly this ("the cure for default-drift", `:32`, `:86-88`) is a single defaults table, which it has; it still drifted, because the live file is the authority and nothing reconciles them | **carry the failure as a warning.** A defaults table that claims to mirror a live file it cannot read is a claim no test can check |
| Clip cadence, legacy | `sev_cycle_gap_s` 3.0 s of sleep after every cycle, fired or not | `sev_common.py:42`; `sev_detector.py:537`, `543`, `554`, `561`, `568` | unrecorded | re-derive |
| Was it a sequence or single frames? | **a sequence, always.** `grab(n, iv)` returns a list; `describe()` sends every frame in one message; a clip of fewer than 2 frames is dropped before describe (`len(jpegs) < 2`) | `sev_detector.py:101-122`, `248-250`, `542` | the whole point — see section 4's `video_fps` row | **carry** |
| The buffered design (built, dormant) | continuous 2 Hz sampling into a rolling deque; motion gate over the last `sev_motion_window` 3 grays; on fire keep sampling `sev_postroll_s` 2.5 s then assemble the clip spanning `[fire − sev_preroll_s 2.0, fire + 2.5]`; `sev_cooldown_s` 6.0 s before the next fire; `sev_frames_max` 12 with even subsampling; buffer held is `max(sev_buffer_s 5.0, preroll + postroll + sample_iv)` | `RRRobot: workspace-engines/scripts/sev_capture.py:71-136`; knobs `sev_common.py:51-52` | "2 Hz = Qwen3-VL's native sampling rate, so a 4-5s clip's frames are all ingested (measured: >2 fps is down-sampled and wasted) and the clip spans the lead-up to the trigger instead of clipping the onset" (`20eb3bb` 2026-06-27); the spec puts a number on it: "at ≤ 2 fps the model ingests *every* frame; faster is down-sampled and wasted (5 fps → only ~4 of 10 frames used)" (`RRRobot: workspace-engines/scripts/SEV_BUFFERED_CAPTURE_SPEC.md:16-18`) | **carry the two findings, re-measure both.** (a) pre-roll, because the trigger is motion and motion *starts* at the onset — a post-trigger-only clip structurally misses the thing that fired it; (b) the model's native frame rate is a real ceiling, and sending faster than it is wasted upload and prefill. Both were measured against Qwen3-VL on vLLM; neither number travels to a different model |
| Buffer clamp | the eviction span is `max(buffer_s, preroll + postroll + sample_iv)`, with a one-shot warning | `sev_capture.py:91-97` | "so a live-edited `buffer_s` that's too small can't silently truncate the event ONSET pre-roll exists to capture" | **carry.** A knob that can silently disable the feature it feeds is the bug this guards |
| Clip resolution and quality, live | `sev_clip_max_edge` **1280**, `sev_clip_jpeg_q` **65** | dossier `:107` | unrecorded | re-derive |
| Clip resolution and quality, code default | 640 / 80 | `sev_common.py:40`; made knobs at `15a3695` 2026-06-22 | "640/80 = today; the model (Qwen3-VL, native-resolution, 256K ctx) can take far more — raising `max_edge` trades box prefill latency/VRAM (×`sev_frames`) for sharper action/interaction reading. A/B these live." (`sev_common.py:38-39`) | **carry the trade statement, re-derive the numbers.** The cost scales with `sev_frames`, which is the coupling to watch |
| Downscale is on the producer | each frame is decoded, resized with `INTER_AREA` if its long edge exceeds `max_edge`, re-encoded at `jpeg_q`, and a 160×90 gray is kept for motion | `sev_detector.py:460-474` | the gray is what `motion_and_shift` runs on (section 8) | carry the shape |

## 3. Where the frames came from

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Primary source | the **presence daemon's** frame endpoint on localhost, `SEV_FRAME_URL` default `http://127.0.0.1:18791/frame/latest.jpg`, bearer `SEV_PERCEIVE_TOKEN` | `sev_detector.py:54-55`, `448-457` | "Sourced from the PRESENCE daemon's frame cache (:18791) — the robot's WiFi link carries ONE camera consumer (presence at ~2 Hz), not ten direct SEV pulls per clip. Before this, each direct robot fetch took 0.4–1.1 s, so real inter-frame spacing was ~3× the `iv` the gateway reports to the VLM (its temporal read was compressed) AND every clip dumped ~3–5 MB onto the same WiFi presence was fetching over. Mac-local cache reads are ~ms, so spacing ≈ iv, truly." (`sev_detector.py:104-110`, added `99d3be6` 2026-07-03) | **carry, and read the reason twice.** It is the single most transferable finding in this file: **a detector that fetches its own frames over a shared link does not send the cadence it thinks it sends, and it lies to the model about it.** The gateway was told `video_fps = 1/iv` while the true spacing was ~3× `iv` |
| Fallback source | the robot's own debug API, `SEV_CAM` default `http://10.0.0.43:8765/camera/latest.jpg` | `sev_detector.py:46`, `455` | the legacy path, kept as a fallback | drop; the hexapod has one frame owner |
| Timeouts | presence 0.5 s, robot 1.5 s | `sev_detector.py:56-57` | "localhost — fail fast so a hung Perceive can't blow the 0.5s sample cadence"; "LAN fallback" | carry the asymmetry |
| Staleness | a presence frame older than `sev_frame_max_age_ms` 600 is refused as `stale` and the robot fallback is used | `sev_detector.py:427-433`, `451`; `sev_common.py:52` | "Perceive up but stale → caller falls back" | **carry the rule.** A frame endpoint that answers 200 with an old frame is worse than one that fails |
| A silent degradation is logged | the fallback logs on the first miss and then about once a minute, and logs recovery with the miss count | `sev_detector.py:435-446` | "so a silent degradation to direct-robot polling is observable" | **carry.** The same rule as CLAUDE.md's "a run that could not do its work fails loudly instead of reporting zero" |

## 4. The model, the host, the request

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Endpoint | `SEV_VL_URL` default `http://10.0.0.26:18800/v1/chat/completions` — the **cortex gateway on the Windows GPU box**, a direct POST, **not** through reachyd | `sev_detector.py:59`, `265-266`; confirmed live in the dossier `:101-104` | "DIRECT POST to the cortex gateway … NOT through reachyd" (dossier) | **re-derive.** On the hexapod this is a Tier-A/Tier-B decision, and the priority row below is the part that must survive it |
| Auth | bearer, `SEV_VL_KEY` falling back to `CORTEX_AUTH_TOKEN` | `sev_detector.py:62-65` | "cortex requires a bearer token (Lemonade didn't); shared via `CORTEX_AUTH_TOKEN`, per-engine `SEV_VL_KEY`" | carry the shape |
| Model name sent | `SEV_VL_MODEL` default **`qwen3.6-27b`** | `sev_detector.py:60` | the gateway routes by served name; its registry maps that one id to `http://127.0.0.1:8002/v1` (`RRRobot: cortex/config/models.json:2`) | re-derive |
| Checkpoint behind that name | `TheHouseOfTheDude/Qwen3.6-27B-INT8` (dense, W8A16 compressed-tensors), served on vLLM in Docker as `--served-model-name qwen3.6-27b`, from a patched model dir that un-quantizes the BF16 MTP head | `RRRobot: cortex/scripts/run-cortex-unified.sh:56-57`, `:82`, `:33-46` | "ONE model now serves BOTH cognition … AND perception/vision+video …, replacing the hybrid llama.cpp-LLM + vLLM-VLM split" (`:2-4`) | **re-derive.** Note the history: the VLM was `Qwen/Qwen3-VL-30B-A3B-Instruct-FP8` on :8002 until the 2026-07-07 unification (`RRRobot: cortex/VLLM_MIGRATION.md:71`), and **every measured number in section 2 was taken against Qwen3-VL, not against the model that later answered under the same name.** Which model the 2 fps finding belongs to is section 16 |
| Multimodal limits at the engine | `--limit-mm-per-prompt '{"image":8,"video":1}'`, `--media-io-kwargs '{"video":{"num_frames":-1}}'` | `run-cortex-unified.sh:97-98` | `num_frames: -1` = ingest every frame of the video rather than the engine's default sample | **carry the finding.** With `image: 8` the live 16-frame clip *could not have been sent as images*; the mp4 path was load-bearing, not an optimisation |
| Request body | `{model, messages:[{role:user, content:[…image_url…, {type:text,text:PROMPT}]}], max_tokens: 256, temperature: 0.2, chat_template_kwargs:{enable_thinking:false}, priority: 1}` | `sev_detector.py:249-258` | | |
| `max_tokens` 256 and thinking off | both, together | `sev_detector.py:251`, `255` | "the unified cortex model (qwen3.6-27b) is a REASONING model: without this it burns the whole token budget narrating ('The user wants…') and never emits DOING:/EVENT: (the cortex-thinking-disable trap, third occurrence 2026-07-06)" (`:252-254`). The fix commit is blunter: "the unified cortex model reasons in-band and exhausted describe()'s 150-token budget before DOING:/EVENT: — enable_thinking:false + max_tokens 256 … (third occurrence)" (`8e7d37e` 2026-07-06) | **carry as a standing hazard, not as a config line.** It happened three times in one repo. A structured-output producer pointed at a reasoning model fails by *emitting nothing parseable*, which looks like a dead feed, not like a parse error. Note also `</think>` is stripped defensively at the parse site anyway (`:267-268`) — belt and braces, and the belt failed twice |
| `temperature` 0.2 | as given | `sev_detector.py:251` | unrecorded | re-derive |
| `priority: 1` | low priority on the engine's priority scheduler | `sev_detector.py:256-258` | "LOW priority (=1): a live resident turn (priority=0) preempts SEV vision under vLLM `--scheduling-policy priority`, so speech never queues behind a scene `describe()`" | **carry, non-negotiable.** This is the same rule the hexapod plan already applies to ambient consumers; a 16-frame video prefill in front of a live turn is exactly the stall it exists to prevent |
| **`video_fps`, and the mp4 mux** | when `iv > 0` and there are ≥2 frames, the body carries `video_fps = round(1/iv, 3)`; the **gateway** then decodes the inline base64 frames, encodes ONE h264/mp4 at that rate with PyAV, and rewrites the message to a single `video_url` data-URI, stripping `video_fps` before vLLM sees it | `sev_detector.py:263-264`; gateway `RRRobot: cortex/app/video.py:83-145`, cap `MAX_FRAMES = 64` (`:28`), floor `_MIN_FRAMES = 2` (`:29`) | "Qwen3-VL's temporal path (video m-rope + per-frame timestamps) needs a real video CONTAINER, and its OpenAI API only accepts that as a single `video_url` mp4 data-URI — NOT a frame list (verified: vLLM 400s a list-valued `video_url`). So the gateway, on the GPU host (spare CPU, unlike the starved brain), collects those frames, encodes ONE mp4 … `video_fps` is the brain's value — it owns the capture cadence — so there is no duplicated fps constant across the two services; fps crosses the wire as data." (`cortex/app/video.py:1-10`). The detector's half: "The cortex gateway muxes these frames into ONE mp4 for the VLM's true temporal path when we pass the capture rate … The gateway owns the encode (keeps it off this CPU-light box) and we own the cadence -> no duplicated fps constant." (`sev_detector.py:259-262`) | **carry the whole mechanism — this is the answer to Ryan's question.** Three separable rules: (1) frames-as-images and frames-as-video are different inference paths and only the second gives the model time; (2) the producer owns the cadence and ships it as data, so the two services can never disagree about fps; (3) the mux is a best-effort *upgrade* — "If PyAV is missing or anything fails, we strip the hint and return the request unchanged so it still runs down the (non-temporal) image path — the temporal upgrade must never break the basic VLM call" (`cortex/app/video.py:12-14`) |
| Encode details | `yuv444p`, even dimensions forced, `libx264`, frames beyond 64 dropped with a warning | `cortex/app/video.py:47-71`, `:117-119` | unrecorded for `yuv444p`; the even-dimension crop is "h264/yuv420p requires even dimensions" | re-derive |
| Backoff on failure | consecutive `describe()` failures back off `min(120, 5 × n)` seconds, reset on success | `sev_detector.py:384-394` | "protects a down box from being hammered. The block is intentional — it paces both loops." | carry |

## 5. The prompt

Quoted whole, from `RRRobot: workspace-engines/scripts/sev_detector.py:79-90`:

```
Short video clip. Reply with EXACTLY three lines, nothing else:
DOING: <the ongoing activity, <=16 words. Name the specific object/food/device you clearly see
('typing on a laptop', 'drinking from a blue bottle'); stay general only if you can't tell.>
EVENT: <what JUST CHANGED across the clip — a person's new action, named concretely
('picks up a yellow bag of chips', 'puts on a jacket', 'stands up', 'hands a mug to someone');
or NONE if nothing really changed. NEVER invent a detail (brand, color, kind) you can't
actually see.>
SIGNIFICANCE: <0.0-1.0, be decisive: 0.8+ = change of activity, whole-body or social event;
~0.5 = deliberate action on an object; <=0.2 = idle fidgeting or no real change.>
Only what is visible. Ignore camera motion. Don't describe decor.
```

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Bimodal by construction | one call returns **both** the sustained state (`DOING`) and the transition (`EVENT`); they are consumed by different machinery and confirmed differently | `sev_detector.py:79-90`; split at `:348-356`; confirmation split at `RRRobot: workspace-engines/scripts/sev_confirm.py:5-16` | "the narrator stream is bimodal and the two halves need DIFFERENT confirmation (spike S4: a single recurrence-confirm is a sustained-state detector that structurally never confirms a one-shot event)" (`sev_confirm.py:4-6`) | **carry the distinction.** It is the single structural idea in the design: *a state and a change are not the same kind of observation and cannot share a confirmation rule* |
| Text, not JSON | three `KEY: value` lines, parsed by three regexes, each independently optional | `:79-80`, `:270-282` | unrecorded. A partial reply still yields whatever parsed — `doing`, `event` and `sig` all default to `None` | **re-derive as structured output.** Nothing depended on the text form; it predated the engine's tool/JSON support and CLAUDE.md's own note that `tool_choice` is not enforced applies to whatever replaces it |
| Prompt size was deliberately cut | "2026-07-02 rewrite (Ryan): ~1/3 the tokens for the 30B-A3B — cut robot/camera framing (the model can't know or see the robot), one example set instead of three, one-line score rubric (the spread survived compression is the thing to re-check in the detections log), clothing ban dropped (put-on/take-off ARE events — leaving-signals); decor ban and every anti-confab guard kept." | `sev_detector.py:75-78` (comment dated 2026-07-02; landed in `99d3be6` 2026-07-03) | quoted | **carry the list of what was cut and why.** "The model can't know or see the robot" is the reusable half: a producer prompt that describes the robot's own situation spends tokens teaching the model something it cannot verify, and then the model narrates it (section 7's ego filter is the cleanup for exactly that) |
| Anti-confabulation clauses | "NEVER invent a detail (brand, color, kind) you can't actually see"; "Only what is visible"; "Don't describe decor" | `:85-86`, `:89` | kept through the compression pass above | **carry.** The named-object instruction ("Name the specific object/food/device you clearly see") and the anti-confab clause pull against each other on purpose; dropping either changes the event vocabulary |
| Earlier prompt shape | before `e02e167` (2026-06-27, "sev: prompt reflects the video path (clip, not labeled frames)") the frames were sent labelled as stills | commit `e02e167` | | historical only |

## 6. The output schema

The detection record, quoted from `RRRobot: workspace-engines/scripts/sev_detector.py:367-377`
(`C.append_jsonl(DET_LOG, rec)` at `:378`), one row appended per surviving `EVENT`:

```python
rec = {"ts": ts, "text": event, "kind": "event",
       "salience": sal["salience"], "novelty": sal["novelty"], "novelty_prior": nov["prior"],
       "motion": round(mot, 1), "motion_metric": metric, "vl_score": sig,
       "trigger": trigger,
       "emitted": bool(emitted), "confirmed": bool(conf["confirmed"]), "confirm_via": conf["via"]}
# …
if emitted:
    kf = _write_keyframe(jpegs, ts, float(C.kget(k, "sev_keyframe_keep_s")))
    if kf:
        rec["keyframe"] = kf
```

and the sustained state, `RRRobot: .../state/sev_current_doing.json`, rewritten every cycle that
produced a `DOING` line (`sev_detector.py:348-349`):

```python
C.write_json(DOING_PATH, {"ts": ts, "doing": fuse_identity(doing, name)})
```

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Files | `state/sev_detections.jsonl` (append-only, one row per event) and `state/sev_current_doing.json` (single object, atomic tmp+rename) | `sev_detector.py:66-67`; `RRRobot: workspace-engines/scripts/sev_common.py:106-127` | | re-derive as rows in the store |
| No event id | the record's `ts` **is** the key everywhere downstream | `RRRobot: docs/build-notes/multimodal-cognition-SPEC-2026-07-10.md:92` | "SEV events are keyed by `ts` everywhere downstream — there is no `event_id` field — so the filename is the record's `ts` fixed to microseconds, and the absolute path ALSO rides the detection record as `keyframe` so consumers never reconstruct it" | **drop.** Give the event an id. The keyframe path riding the record is the workaround for not having one, and the spec says so in the same sentence |
| No actor field | there is **no** `actor` or `who` column. A single known person's name is substituted *into the text* by `fuse_identity` before the row is written | `sev_detector.py:228-245`, `:346`, `:356` | `fuse_identity` rewrites at most one person-reference and only when `room_now.json` reports exactly one known person and zero unknowns: "S7 fix: never blind-rewrite multi-person obs" (`:232`) | **drop the mechanism, carry the caution.** Rewriting the phrase destroys the distinction between "the model saw a person" and "perception believes it is Ryan", and the downstream consumers then re-extract nouns from that same string (section 13). An actor field with a confidence is the right shape |
| No duration, no end timestamp | one `ts` (the moment the reply was parsed, `time.time()` at `:347`) — **not** the clip's start, not the event's onset | `sev_detector.py:347` | unrecorded | **re-derive.** The record of a *temporal* event carries no interval. With pre-roll the onset is already in the clip and is knowable; nothing records it |
| Which numbers ride the row | `salience` (composed), `novelty` (0-1), `novelty_prior` (the matched earlier phrase, or null), `motion` (residual, 1 dp), `motion_metric`, `vl_score` (the model's own SIGNIFICANCE, or null), `trigger` ∈ {`motion`, `lowmotion`} | `:367-371` | "EVERY term is returned and logged so the eval harness can re-measure each signal's AUC against a gold set (and so the web panel can show what fired and why)" (`RRRobot: workspace-engines/scripts/sev_salience.py:17-19`) | **carry, emphatically.** Logging every component term *and the composition mode* is what made the 2026-07-02 A/B (section 10) possible at all |
| Rows below the emit threshold are still written | `emitted` is a field, not a filter — sub-threshold events are logged with `emitted: false` | `:366`, `:378` | implied by the eval harness's need for negatives | **carry.** A producer that writes only what it surfaces cannot be re-tuned afterwards |
| Log bound | `sev_det_log_cap` 2000 rows, compacted at the top of each cycle, stat-gated at ~400 bytes/row | `sev_common.py:54`, `:189-198`; `sev_detector.py:504`, `538` | "bound the log (#6); stat-gated" | carry the shape |

## 7. Between the model and the record: four text filters

All four run on the `EVENT` line only, in this order, before novelty or salience are computed
(`sev_detector.py:351-357`).

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Non-event | `^(none \| nothing( (changed \| happened \| really)…)? \| no (real )?change \| no significant \| no notable)` | `sev_detector.py:195-204` | "Tighter than the old exact-match against ('NONE', 'NOTHING', '') so phrasings like 'no real change' / 'nothing changed' don't leak in as low-salience rows (#11)" | **carry the lesson, not the regex.** An open-vocabulary model will not say NONE the way you asked; the sentinel value has to be matched as language |
| Camera-motion narration | drops any event matching `camera \| the view \| the frame \| viewpoint \| pans? \| tilts? \| zooms? \| scrolls?` | `sev_detector.py:179-180`, `188-192` | "Text backstop: the VL sometimes narrates its OWN motion … Those are never world events — drop them (A3 v2)" | **carry.** The prompt already says "Ignore camera motion" and the model does it anyway — the text backstop exists *because* the prompt instruction was not sufficient |
| Ego-self narration | drops `(the )?(robot \| I)('s)? (am \| is \| are)? (turn \| move \| look \| glanc \| pan \| tilt \| rotat \| shift \| swivel \| head \| gaz)…` | `sev_detector.py:181-185` | "the VL sometimes narrates the ROBOT'S OWN ego-motion as an event … robot/I as the SUBJECT of a motion verb. Drop those. Carefully scoped so it does NOT match the robot as the OBJECT of a person's action ('hands the robot a mug', 'shows the robot a drawing' — real events)" (added 2026-06-22) | **carry the subject/object distinction.** A naive "drop anything mentioning the robot" filter deletes the most interesting events the robot will ever see |
| Static onset | suppresses a donning event ("puts on X") when the `DOING` line already names X as worn | `sev_detector.py:207-225` | "you cannot put on what you're already wearing, so it's a static state mis-narrated as a transition (Ryan 2026-06-25: 'puts on over-ear headphones when just wearing headphones'). … Costs at most the single genuine put-on that lands in the same clip as an already-on DOING — an acceptable miss for a low-stakes event" | **carry the shape and the accounting.** It is the one place in the module where a filter's cost is stated and accepted in writing; the generalisation is *cross-check the transition against the state, since the same call produced both* |

## 8. The trigger: ego-compensated motion

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Two triggers | `motion_fire` when residual motion ≥ `sev_motion_thresh` 8.0, **or** `low_fire` every `sev_lowmotion_interval_s` 25 s regardless | `sev_detector.py:551-552`; `sev_capture.py:113-114`; `sev_common.py:41-42` | "motion is ONE cheap trigger (not the proven-best) … paired with a low-motion second trigger" (`sev_detector.py:4-6`) | **carry the pair.** The periodic trigger is what lets the detector see a person sitting still, and it is what makes `DOING` a continuous stream rather than a motion-gated one |
| Metric | `sev_motion_metric` `"gradient"`: Sobel magnitude difference, mean absolute, over 160×90 grays; `"raw"` is the alternative | `sev_detector.py:146-151`, `175`; `sev_common.py:41` | gradient is the illumination-robust form — "made illumination-robust" (`:4-5`) | re-derive |
| **Compensate, do not gate** | per frame-pair, `cv2.phaseCorrelate` estimates the global shift, the second frame is warped to cancel it, a margin of `min(20, max(abs dx, abs dy)+2)` px is cropped, and the **residual** is the motion score | `sev_detector.py:128-176` | "The camera is on a panning head that tracks faces, so it slews CONSTANTLY — gating on raw global shift dropped ~75% of clips AND ate every locomotion event (you walk across the room → the head pans to follow → huge global shift → 'camera slew' → dropped). So instead of GATING on the camera motion, COMPENSATE for it … A pure camera pan → residual ~0 …; a person walking or waving — even while the camera pans to follow them — leaves large residual → triggered." (`:129-141`) | **carry, and expect it to matter more.** A hexapod translates as well as pans; a 2-D phase correlation cancels translation-in-image, not parallax. The rule carries; the estimator has to be re-chosen |
| The slew guard, and its confidence floor | a clip is dropped when the **confident** max global shift ≥ `sev_egomotion_px`; a shift only counts toward that max if `phaseCorrelate`'s response ≥ `sev_egomotion_min_conf` 0.15 | `sev_detector.py:165-166`, `559-560`; `sev_capture.py:132-133`; `sev_common.py:42-43` | "Measured: the highest-motion clips (residual ~130) reported 50-70px 'slews' at resp~0.03 — a wave/eating has no global translation, so phaseCorrelate emits a garbage large shift with near-zero response. Counting those toward gmax dropped exactly the action-rich clips (the wave that never fired)." (`:160-164`, `822d908` 2026-06-26) | **carry both the guard and the floor.** The guard alone, without the confidence gate, systematically deletes the events the system exists to catch — a filter whose false positives are correlated with the signal |
| `sev_egomotion_px`: 25 → **50 live** | code default 25.0; raised to 50 in the live knobs | `sev_common.py:42`; `8e7d37e` 2026-07-06 | "`sev_egomotion_px=25` dropped every head-tracking clip (25-48px confident pans, whole-clip max over 15 pairs) — knob raised to 50 (idle maxes ~19; garbage slews are conf-gated separately). Detector restarted: describe verified fresh, only a genuine 51px slew dropped since." | **re-derive from the same measurement.** The number is `max over all frame-pairs in the clip`, so it scales with clip length; 50 px belongs to a 16-frame clip on that head at that resolution and to nothing else. Note the failure mode: the feed went silent and *nothing alerted* — it was found by a human noticing the Happening block was empty |
| The clip is scored twice | once on the sliding window for the gate, once on the assembled clip for the record | `sev_capture.py:109-112`, `:131` | unrecorded | carry |

## 9. Novelty

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Definition | `novelty(text) = 1 − max over ring( similarity(text, prior) × 0.5^((now − prior.ts)/decay) )` | `RRRobot: workspace-engines/scripts/sev_novelty.py:10`, `:60-104` | "novelty 1.0 = nothing like it in recent memory; 0.0 = an exact recent repeat" (`:63`) | carry the form |
| Why a new organ | "The v2 review's sharpest detection finding: the spec said 'novelty = temporal semantic-novelty' but `activity_novelty.py` emits a 3-CLASS verdict (novel/returning/routine), not the continuous scalar `detection_salience` needs — and its canon+Qwen path is too coarse/slow for a seconds-fast event vocabulary. So this is a NEW organ" | `sev_novelty.py:4-8` | quoted | **this is the join question, answered in the source** — see section 13. The rules file for the 3-class organ is `mind-faculties.md` section 23; they are different machines with different vocabularies and different clocks |
| Similarity | `sev_novelty` `"embed"` (fastembed, bge-small ONNX, cosine) with a lexical Jaccard fallback when the embedder is absent | `sev_novelty.py:81-104`; `sev_common.py:61`, `:224-253` | "also the default until fastembed is provisioned, A6" (`:96`) | re-derive; an embedder exists on the GX10 |
| Empty ring | novelty 1.0 | `sev_novelty.py:74-75` | "blind ≠ novel" is the *opposite* rule in `mind-faculties.md` section 23's gate — note the two organs disagree here | **flag on port.** The first event after a restart is maximally novel by construction |
| Ring | `sev_ring_size` 40 entries, `sev_ring_decay_s` 1800 s (30 min), file `state/sev_events_ring.jsonl` | `sev_common.py:61`; `sev_novelty.py:52-57` | "30 min default event memory" (`:66`); size: unrecorded | re-derive |
| **Dedup on write** | writing an event *rewrites* the ring, collapsing any prior with Jaccard ≥ 0.6 into this fresh occurrence | `sev_novelty.py:107-134` | "instead of appending raw occurrences — which let a flood of idle-fidget repeats evict genuine events from the size-capped ring, so a genuine action never deduped when it recurred — we rewrite the ring keeping DISTINCT recent event-types … This preserves idle habituation (a fidget stays as ONE refreshed entry → novelty ~0) AND retains genuine events long enough to dedup on recurrence." | **carry.** A size-capped recency ring over a bursty stream is not a memory of what happened; it is a memory of the last flood |
| Embedding cache | texts cached in-process, only new text embedded, pruned to the ring each score | `sev_novelty.py:27-49` | "The detector is long-running and the ring's texts barely change between events, so we embed only what's NEW" | carry |
| Reproducibility hook | `sev_salience.salience(..., novelty_override=)` lets the eval harness pass a precomputed novelty instead of the live stateful ring | `RRRobot: workspace-engines/scripts/sev_salience.py:34-51` | "so detection_salience is reproducible over a fixed corpus and not dependent on the global event ring's contents" | **carry.** A stateful scorer that cannot be replayed cannot be tuned |

## 10. Salience — how the number was made, and the threshold

**Salience was not a model field and not a heuristic; it was a weighted blend of three terms, one
of which is a model field.**

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Four composition modes | `novelty_gate` (code-comment default), `motion_strength`, `vl`, `blend` | `sev_salience.py:10-17`, `:56-66` | the four exist so "motion vs VL stays an empirical A/B rather than being demoted by construction (the review's central caution: motion's AUC 0.95 was measured on a compromised, motion-gated, fixed-camera corpus)" (`:5-8`) | **carry the caution.** A detection signal measured on a corpus its own gate selected has no AUC worth quoting |
| The configured mode | `sev_compose` **`"blend"`**, marked in the defaults table as "the validated config" | `sev_common.py:62-64` | quoted | re-derive |
| The formula | `salience = 0.25·novelty + 0.15·min(motion/100, 1) + 0.60·vl_score` (`sev_w_novelty`, `sev_w_motion`, `sev_w_vl`, `sev_motion_ref` 100.0) | `sev_salience.py:60-64`; `sev_common.py:63-64` | "vl-leading blend, the validated config" (`sev_common.py:62`) | **re-derive the weights; carry the shape** |
| **The model's own score is the dominant term, and that was measured** | `sev_w_vl` 0.6 | `sev_common.py:64`; the finding at `sev_detector.py:71-74` | "NB the VL's own event-ness judgment (`vl_score`) IS load-bearing under the live `blend` compose (`sev_w_vl=0.6` — the dominant salience term; **measured 2026-07-02: dropping it flips 16% of emits, and its distribution is well-spread 0.1-0.9, no mid-cluster**). The old 'never the gate' note predated `blend`." Corroborated from another module: "sev_w_vl=0.6 is load-bearing" (`RRRobot: docs/build-notes/ambient-audio-v3-open-listening-SPEC-2026-07-04.md:299`) | **carry the finding, re-measure the weight.** The two things worth keeping are the *method* — drop a term, count the emits that flip — and the distribution check: a model-emitted 0-1 score is only usable if it spreads. Ask the next model for SIGNIFICANCE and check the histogram before weighting it at 0.6 |
| Emit threshold | `sev_emit_threshold` **0.3**; `emitted = salience >= threshold` | `sev_common.py:64`; `sev_detector.py:366` | lowered 0.4 → 0.3 at `e81d578` (2026-06-20): "denser: MAX_SEV_EVENTS 3->6, window 4->6 min, sev_emit_threshold 0.4->0.3 (the render still takes top-N by salience, so low-salience events only fill quiet stretches — **noise stays self-limiting**)" | **carry the argument.** The threshold could be lowered safely *because the consumer ranks and caps* — a producer threshold and a consumer cap are two knobs on the same quantity, and only one of them needs to be conservative |
| The bug the threshold replaced | the old rule required `novelty >= sev_novelty_floor` in **every** mode | `sev_detector.py:361-365` | "Bug fix 2026-06-15: the old `passed_floor` requirement gated EVERY mode on novelty>=floor, so a high-motion / high-VL event — e.g. **lifting weights, motion 111** — could never emit under `blend` even when its salience was strong. **Novelty's job is to DEDUP repeats, not to be the sole gate for an intrinsically-salient action.**" | **carry the sentence in bold.** It is the design rule the whole scoring layer turns on, and Ryan's own third example is the case that found it |
| `sev_novelty_floor` 0.35 | still computed and logged as `passed_floor`; only *used* as the gate under `novelty_gate` | `sev_salience.py:65-66`, `:78`; `sev_common.py:63` | | carry as telemetry |
| Every term logged | `salience, compose, novelty, novelty_sim, novelty_prior, novelty_mode, motion, motion_norm, vl_score, passed_floor` returned on every call | `sev_salience.py:68-79` | "`vl_score` — kept ALIVE for the A/B (A8) — logged even when unused" (`:77`) | **carry** |
| The evaluation instrument | `RRRobot: workspace-engines/scripts/sev_eval.py` — majority-vote-N gold labels, per-signal AUC, bootstrap CI **and** a label-perturbation range | `sev_eval.py:1-19` | "'Motion beats X' is established ONLY if the CIs separate — otherwise the VL/novelty keeps a candidate-scoring role (not demoted by construction)"; "the single-run oracle was unstable 1/8/29; v2 over-trusted a point AUC of 0.95" | **carry the discipline.** It answers CLAUDE.md's "a check is seen to fail before it is trusted" for a scorer: the null is motion, and the claim is only made when the intervals separate |

## 11. Confirmation — different rules for the state and the change

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Brief events confirm by **persistence**, not recurrence | a token-similar event (Jaccard ≥ 0.5) offered within `sev_persist_window_s` 8.0 s confirms; pending entries expire at `sev_confirm_ttl_s` 240 s | `RRRobot: workspace-engines/scripts/sev_confirm.py:40-79`; `sev_common.py:66` | "BRIEF `event_delta` → CROSS-SIGNAL confirm, NOT recurrence (**a quick drink never recurs**)"; the persistence path is "the same event is still describable in the next clip within a short window (cheap, no extra VL call)" (`sev_confirm.py:11-13`) | **carry.** With a ~3 s cycle gap, an 8 s window is "the next clip or the one after"; the window is a function of the cadence and must move with it |
| Sustained states confirm by **recurrence** | "≥2 distinct observations AND ≥ `sev_confirm_window_s` 120 s apart" — and the module only exposes the helper; the actual recurrence engine is elsewhere | `sev_confirm.py:6-9`; `sev_common.py:66` | quoted | see section 13 |
| Vision-confirm is advisory and unmeasured | an optional caller-supplied re-look; result recorded, never trusted | `sev_confirm.py:14-16`, `:71-76` | "Catch-rate is UNMEASURED on real brief events (review spike #4) — so vision-confirm gates only ACT, never the log" | **carry the marking.** An untested gate recorded as untested — the same rule CLAUDE.md states for this repo |
| `confirmed` is not `emitted` | they are independent fields; a confirmed-but-trivial fidget and an emitted-but-unconfirmed event both exist | `sev_detector.py:371`; consumer at `RRRobot: workspace-engines/scripts/sev_iv.py:58-59` | "`emitted_only` (Phase 2 / P2): show only EMITTED (salience-cleared) events, dropping the confirmed-but-trivial fidgets (a persisted head-turn)" | carry |

## 12. Keyframes

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| What is kept | the **mid** frame of the clip, only for an **emitted** event, as `state/sev_keyframes/<ts:.6f>.jpg` (atomic tmp+rename); the absolute path rides the record as `keyframe` | `sev_detector.py:306-326`, `:372-377` | "so a later IV-proposal / nightly / web card can attach the frame OF the event (spec §3 P0.4) … the filename is the event's ts (its jsonl key, fixed to microseconds) so a consumer can reconstruct the path from the record" | carry the idea |
| Retention is **time**, not count | `sev_keyframe_keep_s` 1800 s, pruned by file mtime on each write | `sev_common.py:55-59`; `sev_detector.py:287-303` | "TIME-sized retention (contract F9 — **NOT a count cap, which evicts in ~2.4min under SEV-busy load, exactly when event-wakes fire**); pruned by file mtime on each write" | **carry the reasoning.** A count cap on a bursty producer is a retention window that shrinks precisely when the system is busiest — which is when the artefact is wanted |
| Housekeeping never breaks the emit path | prune and write are both self-swallowing; a failed keyframe write logs and the event still emits | `sev_detector.py:288-290`, `:322-324` | "a keyframe write must never raise into the emit path (the event still emits)" | carry |
| No video is kept | nothing but the single JPEG; the mp4 exists only inside the gateway request | dossier `:93-97` | "**Persistence: NONE on the Mac.** SEV holds a rolling in-memory deque only … No mp4/keyframe is written to disk — the mp4 mux happens **gateway-side**" | **decide deliberately.** "What did it actually see" is unanswerable after the fact today, which is the reason several tuning questions in this file are unrecorded |

## 13. Where the events went, and who consumed them — the join with `mind-faculties.md` section 23

**Establish this before assuming it: as built, the SEV detector does NOT feed
`mind-faculties.md` section 23.** Section 23's activity-novelty engine consumes the **scene
gist's** `doing` stream (`state/scene_gist.json`), not `state/sev_current_doing.json`
(`RRRobot: workspace-engines/scripts/activity_novelty.py:5-7`, `:380`, and `mind-faculties.md`
section 23's own gate row, "gist `last_good` age in [0, 120] s"). That was a deliberate
decision, recorded as build assumption A7:

> "**A7 — Bimodal narrator is a real typed schema** (`current_doing`, `event_delta[]`) + a
> `narrator→canon` adapter; `current_doing` *coexists* with (does not yet replace) the gist
> `doing` feed to `activity_novelty`, to avoid a silent double-count regression — the two feeds
> are …"
> — `RRRobot: docs/build-notes/emergent-attention-build-notes-2026-06-15.md:107-109`

and it was still listed as an open reconciliation at the end of that note ("The **gist-doing vs
narrator-doing** reconciliation (A7) — coexist vs replace", `:172`). It was never resolved in
this tree. So there are two activity-novelty organs, on two clocks, over two vocabularies:
section 23's 3-class canonicalised verdict every 20 s off the gist, and section 9's continuous
scalar per clip off the detector. **The next implementation gets to choose one; nothing in the
old app chose.**

What actually consumed the detector's output:

| consumer | what it reads | rule | source |
|---|---|---|---|
| **The Inner Voice (System-1)** — the real consumer | `sev_detections.jsonl` via `sev_iv.recent_events()` | rows with `emitted` (or `confirmed`) within `sev_iv_event_max_age_s` 180 s, top `sev_iv_top_n` 5 by salience, from a bounded 200-row tail | `RRRobot: workspace-engines/scripts/sev_iv.py:48-65`; `sev_common.py:69-70`; called at `RRRobot: workspace-engines/scripts/inner_voice.py:27`, `657`, `1289`, `3203`, `3492`, `3571`, `3584` |
| …as a brief block | same | `"Recent scene events (detection-salience ranked):"` then `"  - <text> (<band>, <confirmed \| unconfirmed>, <n>s ago)"`, band `strong` at salience ≥ 0.6 else `faint` | `sev_iv.py:87-102` |
| …**and no float ever reaches the brief** | | the band is an enum on purpose: "The `_brief_key` skip-if-unchanged keystone strips relative ages but NOT bare floats, so a rendered 'salience 0.71' would churn the hash whenever the event set shifts; a stable band does not." The adversarial review caught the design violating its own rule (`RRRobot: docs/build-notes/sev-bubbleup-design-2026-06-15.md:280`) | `sev_iv.py:83-87` |
| …the bind / "directed at me" scan | same log, `emitted_only=False` | a directed bid must see sub-threshold rows: "often BELOW the emit threshold — so `sev_rows` must be `emitted_only=False`" | `inner_voice.py:1911-1940`, `:484` (`iv_sev_bind_window_s` 45 s) |
| …the wake's attached frame | the `keyframe` path on the freshest emitted row inside the 45 s bind window | "ride the P0.4 keyframe OF the triggering event on the wake, so the IV deliberates over the moment that fired the gate" | `inner_voice.py:3192-3203` |
| **`ROOM.md`'s "Happening (live)" block (System-2)** | `sev_detections.jsonl` tail | knob `sev_room_consume` **default off**; events ≤ 360 s, top 6 by salience, Jaccard 0.6 dedup, text ≤ 110 chars | `RRRobot: service/app/room_renderer.py:400-409`, `418-474` — the row already in **`docs/rules/perception.md` section 9** |
| | | "The warm resident sees ROOM.md but NOT the SEV stream (System-1 gets SEV via `sev_iv`); this is the System-2 half. A DISTINCT block, not folded into Changes/Scene" — so the appraiser "never sees it twice" (`room_renderer.py:628-632`) | |
| **The web console** | `sev_current_doing.json` + a 40-row tail of the detections log; `/web/keyframe` serves the jpg | the **only** consumer of `sev_current_doing.json` in the tree | `RRRobot: brain/reachyd/app.py:944-945`, `:1440-1463`; `RRRobot: brain/reachyd/web2/app/perceive.js:295` |
| **Attention traces** | the surfaced rows | one labile trace per newly-surfaced event, deduped by a ts high-water mark; `sev_distill_enabled` **false** — the nightly value-distill is "a DOCUMENTED STUB (returns a dry-run proposal, writes nothing)" | `sev_iv.py:68-80`, `:149-153`; `RRRobot: workspace-engines/scripts/sev_traces.py:1-12` |
| **Acting on an event** | | `may_act()` returns **False unconditionally** unless `sev_consume` is on, and `sev_consume` default is `False` | `sev_iv.py:137-146`; `sev_common.py:35` |

The architecture doc states the posture in one line worth carrying:

> "Salient events feed three places: the Unconscious Thoughts brief (§3.1), a 'Happening (live)'
> timeline in `ROOM.md`, and the **binding scanner** … Acting *directly* on SEV events is
> BUILT-OFF; they inform, they don't trigger."
> — `RRRobot: docs/personality-architecture.md:48`

One further consequence, recorded because it is a trap: when the Happening block took over the
narration, the *older* fold was retired and section 23's engine lost its only renderer —
"Follow-on: the activity-novelty engine is now **render-orphaned** (its only consumer was the
Changes fold) — a candidate to disable for compute" (`e81d578` 2026-06-20). So by 2026-06-20 the
producer in this file had substantially displaced the consumer in `mind-faculties.md` section 23
without either being rewired.

## 14. Why the fusion ledger was removed, 2026-06-24

The commit is `4d797ad` (2026-06-24 09:12:35 -0700), `cleanup: remove abandoned event_ledger
pose↔SEV fusion (keep referents)`, one file, 8 insertions and 122 deletions in
`RRRobot: workspace-engines/scripts/event_ledger.py`. The body, quoted whole:

> `fuse()` / `reach_corroborated()` / `render()` were bubble-up Phase 3 — built but
> abandoned (**"anchoring rich SEV to weak pose is backwards"**) and superseded by
> the SEV-bind realignment, which sources the bind/opportunity from SEV directly.
> They had no callers. Remove them plus their private helpers (`_corroborates`,
> `_status`, `_TAG`). `event_ledger.referents()` — the cross-modal match key the live
> bind uses (`inner_voice.py:913,931`) — stays; the module is now just that helper.

| rule | value | source | reason | port note |
|---|---|---|---|---|
| What was removed | the fusion of SEV event phrases with the pose-derived "reach" stream — corroboration, status, rendering | `4d797ad` | quoted above | **drop the fusion; carry the reason.** The pose stream was the *weaker* signal and the design had made it the anchor. The generalisation: when two modalities disagree in richness, the rich one is the source and the poor one is at most a filter — and the direction is easy to get backwards because the poor signal is the one that is cheap and always present |
| What survived | `event_ledger.referents()` — the content nouns of an event phrase, minus stopwords and actor words, length > 2 | `RRRobot: workspace-engines/scripts/event_ledger.py:19-29`; used at `inner_voice.py:2012-2025`, `:2086-2087` | "SEV is open-vocab free text — match by OPEN-VOCAB REFERENT" (`inner_voice.py:2087`) | **carry the idea.** The join key between an open-vocabulary event phrase and everything else was a bag of content nouns — which is also why section 6's "no actor field" matters: the actor's name, substituted into the text, has to be stripped back out here |
| What replaced it | the SEV-bind realignment — the bind and the opportunity are sourced from SEV directly | `4d797ad`; `inner_voice.py:1989-2041` (`iv_sev_bind` Phase A/B); design note `RRRobot: docs/build-notes/sev-bind-realignment-scope-2026-06-15.md` | | context only |

`mind-faculties.md` section 23's last row already records this removal, paraphrasing the reason
as "anchored the rich SEV stream to the weak pose stream". The commit's own words are
**"anchoring rich SEV to weak pose is backwards"**; the paraphrase is faithful. That row and this
section are the same fact seen from the consumer and the producer side.

## 15. What the next implementation has to decide for itself

Nothing in this list is answered by the old app; each is a decision the brief must make.

1. **One activity-novelty organ or two.** A7 deferred it and the deferral shipped (section 13).
   The two differ in more than implementation: continuous scalar vs 3-class verdict, per-clip vs
   every-20 s, open vocabulary vs canonicalised, 30-minute ring vs a durable ledger with warmups
   and daily caps. Picking the continuous one means re-deciding what `mind-faculties.md` section
   23's curiosity mints hang off.
2. **Clip geometry.** 16 × 0.25 s was live, 6 × 0.4 s was the default, and 8-10 × 0.5 s was the
   measured-best for Qwen3-VL. All three are in the tree; none has a recorded rationale except
   the third, whose measurement belongs to a model that was replaced. Decide frames, spacing,
   long edge and JPEG quality against *this* engine, and record the measurement.
3. **Pre-roll or not.** The finding is real (a motion trigger fires *after* the onset it names)
   and the machinery was built and unit-tested; it never ran. Pre-roll costs a continuous
   sampler and a rolling buffer that something has to own.
4. **Who owns the frames.** The old design's biggest single win was making the perception
   daemon the one camera consumer and reading its cache locally. The hexapod's perception
   already owns the camera; the seam to design is the rolling window, which presence never
   grew ("Can another process get 'the last N seconds of frames' today? **No.**", dossier `:115`).
5. **Where the mux happens.** Frames crossed the wire as images and became a video on the GPU
   host. With the brain and the engines on the same box that boundary may not exist — but the
   *rule* (the model needs a container, not a frame list, to take its temporal path) must be
   re-verified against whatever serves the VLM, because it was verified against vLLM + Qwen3-VL
   and is an engine fact, not a model fact.
6. **Structured output.** Three `KEY: value` lines parsed by regex, with a `</think>` strip and
   a thinking-disable flag, is what a 2026-06 engine forced. Re-decide — remembering CLAUDE.md's
   note that `tool_choice` is not enforced, so a schema is a request, not a guarantee, and the
   parse must still survive a prose reply.
7. **The event record's missing fields.** An id, an actor with a confidence, and an interval
   (onset and end) rather than one parse-time timestamp. All three were worked around downstream
   (section 6); the workarounds are visible in the consumers and cost more than the fields would.
8. **The salience weights, and whether the model's own score earns 0.6.** Re-run the method, not
   the number: drop the term, count the flipped emits, and check the score's distribution
   spreads before trusting it.
9. **What a silent detector looks like.** Twice the feed died without alerting — the thinking
   trap (three times across the repo) and the 25 px ego guard — and both were found by a person
   noticing an empty block. A producer that emits nothing is indistinguishable from a quiet room
   unless something watches the *describe* rate rather than the *emit* rate.

### 15.5, re-verified 2026-09-18 08:01Z (results 42 Part A)

Refuted on Tier A: a frame list takes the temporal path (two
falsifiable claims, direction and growth, answered correctly at 16, 8
and 2 images with the container as the positive control). The
container still wins on cost, 3.9x cheaper and 2.9x faster for the
same 16 source frames, because the engine samples video at 2 fps and
bills 444 tokens a sampled frame plus 63; a 1-frame mp4 is an HTTP
400. Tier B (max_model_len 16,384) can only take the container.

## 16. Not established

Flagged, not filled.

- **Whether the live `sev_compose` was `blend`.** The defaults table calls `blend` "the validated
  config" (`sev_common.py:62`) and the 2026-07-02 comment speaks of "the live `blend` compose"
  (`sev_detector.py:72-73`), which is strong but is the code's claim about the live file. The
  2026-07-10 dossier read `vision_knobs.json` for the clip knobs only and does not list
  `sev_compose`, `sev_w_*`, `sev_emit_threshold`, `sev_novelty` or `sev_ring_*`. Those live
  values are **unknown from here**, and the four clip knobs it did read all differed from the
  defaults, so the defaults cannot be assumed live for the rest.
- **Which model the 2 fps finding was measured against.** "at ≤ 2 fps the model ingests *every*
  frame" (`SEV_BUFFERED_CAPTURE_SPEC.md:16-18`, 2026-06-27) predates the 2026-07-07 unification,
  so it is a Qwen3-VL-30B-A3B-FP8 finding. Whether it held for Qwen3.6-27B-INT8 under the same
  name is **not recorded**, and the engine flag `--media-io-kwargs '{"video":{"num_frames":-1}}'`
  (`run-cortex-unified.sh:98`) suggests the sampling behaviour was being controlled at the engine
  by then. Do not carry "2 fps" as a model property.
- **The reason for 16 frames at 0.25 s.** The live clip geometry — the number that answers Ryan's
  question most directly — has **no recorded rationale anywhere in the tree**. The knobs file
  carries no comments and no commit body explains it. The nearest corroboration is the gateway's
  `DEFAULT_VIDEO_FPS = 4.0   # robot capture rate`. Unrecorded.
- **`temperature` 0.2, `sev_ring_size` 40, `sev_motion_thresh` 8.0, `sev_novelty_floor` 0.35,
  `sev_clip_max_edge` 1280, `sev_clip_jpeg_q` 65.** No comment, commit body or design note gives
  a reason for any of these specific values. Unrecorded.
- **Any measured emit rate, false-positive rate or AUC from production.** `sev_eval.py` is the
  instrument and its docstring describes the methodology, but **no results file, build note or
  commit in this tree reports a run of it against a production corpus.** The one production
  measurement recorded anywhere is the 2026-07-02 ablation (16% of emits flip without
  `vl_score`), which is quoted in section 10 and lives only in a code comment.
- **Whether the detector was running at `487a4db`.** The plist exists with `RunAtLoad`/`KeepAlive`
  and `AGENTS.md` lists it among the always-on agents, but this read is from a checkout, not from
  the Mac; no process was inspected and nothing was run.
