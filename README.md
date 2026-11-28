# Hexapod: a desk robot with a mind of its own

This repository is the mind of a Reachy Mini on Ryan's desk: a head on a turning body with a camera, microphones, a speaker, two antennas and lit eyes. It sees who is in the room, listens, talks, remembers, and keeps thinking between conversations.

- **Everything is local.** Speech recognition, the voice, vision and the language models run on two small GPU computers beside the robot. The internet is used only for lookups (web search, news, weather, calendars).
- **The personality is not written down anywhere.** No script says "greet him in the morning" and no file says "likes jazz". Many small systems each do one job (seeing the room, reading a good moment, mood, wanting, thinking the day over, remembering), and the character is what appears when they run against real life for weeks.
- **Rules every system keeps** ([1. The thesis](docs/architecture/personality.md#1-the-thesis)): every like and opinion traces to a stored row; it acts on moments a person made, never on a timer; mood scales a real reason to act and never supplies one; one part speaks and one part decides; "I cannot see" is never passed off as "nobody is here"; nothing is capped by a count, doing a thing only raises the cost of doing it again.
- **Full design:** [docs/architecture/personality.md](docs/architecture/personality.md), which ends in [a table of what runs today](docs/architecture/personality.md#14-the-audit-what-runs-today). "Hexapod" is the planned six-legged walking base; [`teensy/`](teensy/README.md) is its first step.

## The whole robot

Two paths reach the voice: a turn (he speaks, it answers) and a long path through thinking, wanting, the agenda and one decider, which is how it comes to say something nobody asked for.

```mermaid
flowchart TD
    world["The room: Ryan, visitors, music"] --> senses["Body: camera, microphones, touch"]
    senses --> perceive["Perception: faces, objects, scene events"] --> social["Social scene: conversation state, openings"]
    senses --> hear["Voice gateway: VAD, two listens"] -->|"addressed to it"| turn["The turn: prompt, Tier A reply, tools"]
    perceive --> think["Inner life: subconscious, thinking passes, research"] --> want["Wants: goals, curiosities, intentions, rituals"]
    want --> agenda["The agenda"] --> decider{"The one decider"}
    social -->|"an opening"| decider
    think --> feel["Felt state: mood, needs, rest"]
    feel -.->|"prompt line, voice tone"| turn
    feel -.->|"gain"| decider
    decider -->|"needs words"| turn
    decider -->|"glance or gesture"| act["Voice, head, antennas, eyes, sounds"]
    turn --> act --> world
    perceive & turn & think --> store[("One SQLite store")]
    store -->|"recall"| turn
    store --> night["Nightly work: digest, topic pages, learning"] --> want
```

Memory feeds both paths: recall goes into every reply, and the day's record is what the inner life and the night work on.

Detail: [10. Four traces](docs/architecture/personality.md#10-four-traces) (an arrival, an afternoon alone, a plan kept, a night).

## Machines, processes and ports

Three programs of the project's own (body, brain, perception) run beside the model services on a Pi and two ASUS Ascent GX10 boxes that share one switch.

- **The Pi** (the Reachy Mini's CM4): `body/`, a standard-library-only Python app. It owns the microphones, speaker, camera, motors, eyes and touch, and runs no model.
- **gx10-1, the brain box**: the brain (one FastAPI app, listening on 18792 and 18800), perception, the main model's engine and the store.
- **gx10-2, the speech box**: both speech-to-text services, the voice, the second-tier model and the decision engine. Each is a systemd user unit bound to one LAN address behind a bearer key.

```mermaid
flowchart LR
    subgraph pi["Pi: the Reachy Mini"]
        body["body app: audio, camera, motors, eyes, touch"]
    end
    subgraph box1["gx10-1: brain box"]
        brain["brain: FastAPI, ports 18792 and 18800"]
        perception["perception: TensorRT face and object models"]
        tiera["Tier A engine: Qwen3.8-Flash-Next, loopback 18300"]
        store[("SQLite: WAL, sqlite-vec, FTS5")]
    end
    subgraph box2["gx10-2: speech box"]
        stt["STT: streaming 18801, second listen 18804"]
        tts["TTS voice clone, 8013"]
        tierb["Tier B: Qwen3.6-35B-A3B, 8004"]
        d3["Decision engine, 8020"]
    end
    body <-->|"WS /robot: JSON frames"| brain
    body <-->|"WS /v1/realtime: PCM audio"| brain
    body -->|"HTTP: JPEG frames"| perception
    perception -->|"unix socket"| store
    brain --- store
    brain -->|"OpenAI-style HTTP"| tiera
    brain --> stt & tts & tierb & d3
    perception -->|"clip and frame descriptions"| tiera & tierb
    browser["Console in a browser"] <-->|"/api and SSE /api/events"| brain
```

The Pi never talks to the speech box: audio goes through the brain's voice gateway, which relays it and owns the decision that an utterance is over.

| Link | Protocol | Contract |
|---|---|---|
| Body and brain, control | WebSocket `/robot`, one JSON object per frame. Up: `pose`, `touch`, `playback`, `status`, `speaker_report`. Down: `gaze`, `look_at`, `emotion`, `sfx`, `mood`, `rest`, `mute`. | [body-protocol-v2](docs/contracts/body-protocol-v2.md) |
| Body and brain, audio | WebSocket `/v1/realtime`. Binary PCM16 mono: 16 kHz up in 32 ms frames, 24 kHz down. JSON: `partial`, `final`, `turn_end`, `audio.start`, `audio.end`, `barge_in`. | [voice-protocol-v1](docs/contracts/voice-protocol-v1.md) |
| Brain to models | One `httpx` client per tier (`brain/src/brain/gateway/gateway.py`), OpenAI-compatible, with a `priority` field: 0 a turn, 1 ambient, 2 nightly. One ledger row per call. | [model-gateway](docs/contracts/model-gateway.md) |
| Other processes to the store | Unix socket, JSON lines, the same four calls as in process (`brain/src/brain/store/server.py`). | [store](docs/contracts/store.md) |
| Brain to console | REST under `/api`, one Server-Sent Events stream at `GET /api/events`. | [console-api](docs/contracts/console-api.md) |

Detail: [12. The body plan](docs/architecture/personality.md#12-the-body-plan); units and manifests in [deploy/models.md](deploy/models.md), [deploy/README.md](deploy/README.md) and [deploy/gx10-2/README.md](deploy/gx10-2/README.md).

## The models

Every model is local; the brain reaches the language models through one gateway and treats each as a tier.

| Role | Model | Runs on | Served by |
|---|---|---|---|
| **Tier A**, main language and vision model: spoken replies, tool calls, `deep_think`, scene-clip descriptions, most nightly work | Qwen3.8-Flash-Next, NVFP4 quantised (`local-inference-lab/Qwen3.8-Flash-Next-NVFP4`, its n-gram table recast to FP8) | gx10-1 | vLLM-based engine in the `qwen38-flash` Docker container, loopback only, served as `qwen3.8-flash-next`. Priority scheduling, prefix cache in 1,600-token blocks, thinking off for replies. Runtime build and context length: see [deploy/](deploy/README.md). |
| **Tier B**, background judgements: inner-life passes, subconscious, reflective faculties, early-lookup judgement, mood judgement, history summaries, the minute gist, camera looks | Qwen3.6-35B-A3B, NVFP4 (`unsloth/Qwen3.6-35B-A3B-NVFP4`) | gx10-2 | vLLM container, served as `tier-b` (`deploy/gx10-2/tier-b-qwen36-a3b.service`) |
| First listen, streaming speech-to-text | `nvidia/nemotron-speech-streaming-en-0.6b`, q8 GGUF | gx10-2 | NeMo-Speech.cpp 0.1.0 `serve`, WebSocket; its own endpointer off |
| Second listen, re-reads the finished utterance | `nvidia/parakeet-tdt-0.6b-v3`, q8 GGUF | gx10-2 | The same binary, HTTP `/v1/audio/transcriptions`; 250 ms deadline |
| The voice (TTS) | `Qwen/Qwen3-TTS-12Hz-1.7B-Base`, cloned from one 9.7 s reference clip (`deploy/tts-qwen3-vc/voice.wav`), emotion as a per-request `instruct` | gx10-2 | faster-qwen3-tts in a locally built Docker image, HTTP `/v1/audio/speech`, streamed PCM |
| Decision engine: closed questions, a probability per option, no text | d3-flash, Q8_0 GGUF (`ggml-org/vllm-d3-flash-GGUF`) | gx10-2 | llama.cpp `llama-server` |
| Embeddings for recall | `BAAI/bge-small-en-v1.5`, 384-d, CLS pooled, L2 normalised | gx10-1, inside the brain | ONNX Runtime on CPU (`brain/src/brain/gateway/embed.py`); a hash embedder if the model is missing |
| Voice activity detection | Silero VAD v5 | gx10-1, inside the brain | ONNX Runtime on CPU, 32 ms windows |
| Face detection | SCRFD-10GF | gx10-1, perception | TensorRT, else ONNX Runtime CUDA, else CPU (`perception/src/perception/onnx_runtimes.py`) |
| Face identity | AdaFace IR-101 (MS1MV2), 512-d | gx10-1, perception | same |
| Object detection | YOLO-World v2 (`yolov8s-worldv2`), a 40-class vocabulary baked into the graph | gx10-1, perception | same |

- The scene describer is not a separate model: clips go to Tier A and the minute gist to Tier B.
- A second-listen alternative (Granite Speech, `deploy/gx10-2/stt-granite.service`) was tried and is out of the live path.

Detail: [deploy/models.md](deploy/models.md) (repos, revisions, hashes), [12. The body plan](docs/architecture/personality.md#12-the-body-plan).

## One spoken turn

A turn is one exchange: he says something and the robot answers.

- **Heard twice.** The streaming transcriber gives words as they come, which is what lets him interrupt. When the utterance is over a stronger model re-reads the same audio, because the streaming one damages names.
- **Addressed or overheard** is a state machine, not a model call (`brain/src/brain/social/addressing.py`). Overheard speech is stored and never answered.
- **The reply** is Tier A, streamed, cut into clauses and spoken as it is written (`brain/src/brain/turn/engine.py`). Reasoning text is filtered out before it can be said (`brain/src/brain/turn/think_filter.py`).
- **Interruptions.** His words while it is audible cut the reply. A one- or two-word echo of its own speech cuts nothing.

```mermaid
sequenceDiagram
    actor R as Ryan
    participant B as Body on the Pi
    participant G as Brain on gx10-1
    participant S as Speech box gx10-2
    participant A as Tier A engine
    R->>B: speaks
    B->>G: PCM16 16 kHz on /v1/realtime
    G->>S: frames relayed to streaming STT
    S-->>G: partial words
    Note over G: Silero VAD and the turn rules decide he has finished
    G->>S: commit, then the clip to the second listen
    S-->>G: final text
    alt not addressed to the robot
        G-->>G: stored as overheard, no reply
    else addressed
        G->>B: sfx frame, the chirp
        Note over G: background work aborted, prompt assembled, recall within 0.4 s
        G->>A: request 1 at priority 0
        A-->>G: first clause, then the rest as a stream
        G->>S: each clause to TTS with its emotion
        S-->>G: PCM16 24 kHz stream
        G->>B: audio frames, emotion and gaze frames on /robot
        B-->>R: speaks
    end
```

The first decision is whether the words are for the robot at all; most overheard speech stops there, before any language model is called.

Detail: [2.5 Hearing](docs/architecture/personality.md#s2-5), [3.2 Openness](docs/architecture/personality.md#s3-2), [3.3 Answering first](docs/architecture/personality.md#s3-3), [docs/rules/voice-gateway.md](docs/rules/voice-gateway.md).

## How response time is minimised

The budget that matters runs from the moment he stops speaking to the first audio, and each technique below takes work off that path or moves it beside it.

```mermaid
flowchart LR
    onset["VAD opens: onset file written"] --> eos["He stops: 0.5 s silence window"] --> commit["commit: STT final in about 41 ms"]
    commit --> second["Second listen: 250 ms deadline"] --> admit["Admitted: state machine, no model"]
    admit --> build["Prompt: sealed prefix, live tail, recall in 0.4 s"] --> req1["Request 1: about 97 percent of tokens cached"]
    req1 --> clause["First clause cut, request 1 aborted"] --> tts["TTS first byte: about 590 ms"] --> audio["First audio on the Pi: about 100 ms"]
    clause -->|"held until first audio is sent"| req2["Request 2: the rest, streamed clause by clause"]
    onset -.-> drop["Perception drops its model calls"]
    admit -.-> chirp["Chirp on the body"] & abort["Deferrable Tier B work aborted"] & early["Early lookup judged on Tier B"]
    early -.->|"web result folds in at a sentence boundary"| req2
```

Solid arrows are the critical path; dotted ones run beside it and never delay it.

| Step | What is done | Where |
|---|---|---|
| Endpointing | The brain's gateway decides the utterance is over: Silero VAD is one vote among six turn-end paths. The STT's own endpointer is off (it cut sentences at the first pause). Audio was streamed all along, so `commit` returns the final at once; the second listen has a deadline and fails open. | `brain/src/brain/gateway_voice/turn_end.py`, `vad.py`, `second_pass.py` |
| Admission | Conversation state, not a classifier; no model call decides whether to answer. | `brain/src/brain/social/addressing.py` |
| Acknowledgement | A chirp under a quarter of a second at admission. A thinking sound starts only if the reply has been awaited a full second. | `brain/src/brain/body/sfx.py` |
| Sealed prefix | Identity files, prelude and history are kept byte-identical and padded to the engine's 1,600-token cache block, so only the tail is prefilled. Per-turn data (time, room, mood, recall) goes in the tail because a change higher up would invalidate every cached block below it. A warm loop re-sends the prefix between turns (up to 3 passes, until cached tokens stop growing). The engine's cache is plain LRU with no pin, so recency is the only protection: the warm runs every 60 s through the inner voice's runs (`hold()` counts his session only), at the end of an inner-voice burst and at the decision to bid (the bid awaits it), ahead of inner-life requests on the wire; a run's tool steps reuse one assembled base so each step appends. | `brain/src/brain/context/assembly.py`, `align.py`, `warm_loop.py` |
| Thinking off | Spoken replies run with thinking mode off, and the thinking-budget field is not sent at all (it cost 0.2 to 0.35 s a request on one runtime). | `brain/src/brain/gateway/gateway.py` |
| Recall deadline | In process, one SQLite file, 0.4 s for the whole call: the turn awaits recall under `asyncio.wait_for(shield(...), 0.4)` and leaves at the deadline; a late result goes to the late-context holding place for a same-subject next turn. Ledger reads on this path seek by an id floor on `ledger_source_event_id`, never a `ts >=` range (a range scan of 1.5 to 2.6 million rows cost 4 to 19 s on 12 turns in 14 days). `commit_to_submit` is its own mark with legs for recall, invited reads, the embed and the build. | `brain/src/brain/context/recall.py`, `history.py`, `turn/engine.py` |
| First-clause hold | Request 1 is aborted at the first clause boundary (a sentence end, or a clause mark after eight words) and that clause goes to the voice at once. There is no minimum length (`BRAIN_FIRST_CLAUSE_MIN_S=0` since 2026-11-28). Decoding waits until the first audio chunk is sent, then request 2 writes the rest, cut into clauses and synthesised in 640 ms chunks as it streams. | `brain/src/brain/turn/pacing.py`, `brain/src/brain/gateway_voice/tts.py` |
| His voice cancels background work | Priority 0 on the engine. From the moment a reply is certain until its last audio, no ambient request leaves the process, and calls in a `deferrable()` scope are aborted by closing their connection; the work stays due and runs again. The instant the VAD opens, perception drops its gist and clip description, because the engine will not preempt a prefill already running. | `brain/src/brain/gateway/deferrable.py`, `brain/src/brain/speech_onset.py` |
| Clip 0 from its onset | The first clause's audio is held until its onset is found (bound 1.2 s, then sent whole) and sent from 40 ms ahead of the first rise over -70 dBFS (`BRAIN_CLAUSE_TRIM_HEAD=1`, live since 2026-11-28; `restart_ordered.py --switch` reads it from the running child). On the live voice a quiet bed defeats the rise rule on about half of replies (head_trim_ms 0, 0, 390, 450, 640), so 662d re-derives it against the bed; `first_delta` is the engine's first delta, the socket attach its own mark, and a derived `first_audible` mark feeds the console's `text_to_voice` series. | `brain/src/brain/gateway_voice/tts.py`, `marks.py` |
| Early lookups | At commit, one Tier B call judges whether the turn wants a web or memory search and starts it beside the reply, never ahead of it. A web result that lands mid-reply is folded in at a sentence boundary; a memory result waits for his next turn. | `brain/src/brain/turn/late_context.py` |
| Nothing slow on a hot path | Perception's tick runs detector models only, never a language model. Store reads run on worker threads over read-only WAL connections, and a watch logs any hold of the event loop of 200 ms or more. | `perception/src/perception/tick.py`, `brain/src/brain/loop_watch.py` |

| Measured | Value | Source |
|---|---|---|
| First text (TTFT) on his voice turns | mean 812 ms over 191 turns; prompt 23,286 tokens, 22,734 of them cached | [turn-latency-invariants](docs/rules/turn-latency-invariants.md), invariant 17 (2026-10-14) |
| First token to first audible sound | median 914 ms, p95 1,261 ms over 9 turns: first clause 115 ms, TTS first byte 587 ms, playout on the Pi 104 ms | same, invariant 20 (2026-10-29) |
| Console text to audible voice | 2.1 s on three filmed turns (marks within 0.05 s of a phone video, 2026-11-28): first clause cut 0.2 to 0.9 s after the first delta, TTS first byte 0.58 to 0.94 s, playout 0.1 s, clip 0's leading near-silence 0.07 to 1.2 s. From the end of his speech: final 0.56 s, submit 0.70 s, first delta 1.4 to 1.7 s, voice 3.7 to 3.8 s. The socket attaches about 8 ms after the first delta (663's pre-synthesis is adopted on about 1 turn in 5). | read-only join of `turn_marks`, `tts_trace`, `decode_pacing`; `bench/291/legs.py` (decisions 262, 270) |
| Engine prefill and decode | 237.9 ms + 0.4715 ms per uncached token; 25.5 tokens/s; a healthy warm request is 17 uncached tokens in 220 to 460 ms | same, baseline (2026-09-23 engine) |
| Engine prefix cache | 508 blocks of 1,600 tokens in one pool shared by 1 attention and 3 Mamba cache groups (`mamba_cache_mode=align`, dense retention), so about 203k reusable tokens, not the 770k headline; his 30k prefix is about 76 blocks; a warm of a held prefix is 17 uncached tokens, p50 256 ms (n=10,790) | the engine's boot log, `/metrics` and `vllm/v1/core` read from its image (2026-11-27; decision 264) |
| STT final after `commit` | about 41 ms | same, invariant 11 |
| Second listen | p50 17 ms, p95 37 ms | [deploy/models.md](deploy/models.md), row 4c |
| Query embedding | about 5.8 ms p50 | [deploy/models.md](deploy/models.md), row 6 |
| First sentence using a web result | 5.6 s after submit with the fold, 10.6 s without (text bench, no voice) | [results 645](docs/results/645-late-context.md) |

The legs were measured on different days and engine states; the only whole-chain figure that document records (end of speech to first audio, 2.71 s) belongs to an earlier engine.

Detail: [docs/rules/turn-latency-invariants.md](docs/rules/turn-latency-invariants.md), [the late-lookup design](docs/architecture/late-context-design-draft.md), [4. The inner life](docs/architecture/personality.md#4-the-inner-life-what-runs-between-turns) (the hold).

## The prompt

Every prompt is assembled in the same order so that everything stable is a cached prefix and everything fresh is a short tail (`assembly.py` in `brain/src/brain/context/`, as are the files below).

- **Identity files** are plain text in [`prompts/`](prompts/README.md), loaded in a fixed order (`bootstrap.py`).
- **The daily prelude** (`prelude.py`) is rebuilt at the 04:00 day boundary. It also carries what is on the robot's mind, the people it knows and a one-line index of its topic pages; that part is re-sealed between turns only when its text changed, at most every 15 minutes (`mind_reseal.py`).
- **History** is this session's turns, append-only, sealed a block at a time. Older turns are folded into a running summary by Tier B between his turns (`history.py`).
- **The tail** has a 500-token budget (`blocks.py`); an empty slot is absent, not blank. A turn the brain starts itself carries its instruction with the system text and leaves the user line empty.

```mermaid
flowchart TD
    subgraph sealed["Sealed prefix: byte-identical between re-seals, cached by the engine"]
        boot["Identity files: AGENTS, SOUL, TOOLS, IDENTITY, USER"]
        prelude["Daily prelude: notes for today and yesterday"]
        mind["On my mind, people it knows, topic-page index"]
        pad["Filler up to a 1,600-token block boundary"]
        hist["Conversation so far: sealed block by block, older turns as a summary"]
    end
    subgraph tail["Tail: rebuilt every turn, never cached"]
        now["Now: the time"]
        room["Room model (live): who is here, scene events"]
        selfb["Self (live): mood line, needs, rest, what it wants"]
        extra["When present: a thought, Just noticed, a page's short form, a lookup result"]
        recall["Recall block"]
        words["His words, last"]
    end
    boot --> prelude --> mind --> pad --> hist --> now --> room --> selfb --> extra --> recall --> words
```

A change anywhere invalidates the cache from that point down, which is why the order runs from what changes least to what changes every turn.

Detail: [7.1 The three tiers of context](docs/architecture/personality.md#s7-1).

## The store and recall

Everything the robot knows is one SQLite file on gx10-1 in WAL mode, with the vector index (sqlite-vec) and the keyword index (FTS5) in the same file (`brain/src/brain/store/schema.sql`).

- **One writer.** The brain owns the file; perception and the nightly children write through its unix socket.
- **Two firewalls.** The robot's own background thoughts are tagged and never counted as things that happened, and only what was actually heard counts as said.

| Tables | What they hold |
|---|---|
| `ledger` | The append-only record: `ts`, `writer`, `source` (a closed list), `json`. Perception, model calls, mood, decisions, nightly work. |
| `state` | Current state by dotted key: mood, goals, curiosities, the agenda, topic pages. Shared rows are saved by compare-and-set. |
| `turns`, `runs`, `tool_calls` | Every line of conversation with its source and what became of its audio; run states; each tool call with its result and duration. |
| `entities`, `face_prototypes` | People and objects; up to 12 AdaFace prototypes per person. |
| `embeddings` | `vec0`, `FLOAT[384]`, cosine: one bge-small vector per conversation turn. |
| `finding_vectors`, `scene_vectors` | `vec0` twins for the robot's own research findings, and for scene events and its own spoken lines (how novelty is measured). |
| `turns_fts`, `ledger_recall_fts`, `finding_fts` | FTS5 external-content indexes, kept current by triggers. |

```mermaid
flowchart LR
    q["His turn: 24 characters or more"] --> embed["bge-small query vector, in process"]
    embed --> vec["Vector leg: embeddings, cosine, top 3, floor 0.35"] --> clock{"0.4 s budget, checked between legs"}
    q --> fts1["Keyword leg: turns_fts, bm25, top 2"] --> clock
    q --> fts2["Keyword leg: ledger_recall_fts, top 2"] --> clock
    db[("One SQLite file")] --- vec & fts1 & fts2
    clock --> merge["Merge: a row found by both legs scores 0.05 higher"]
    merge --> guard["One line per snippet, clipped, role forgeries stripped"] --> block["Recall block: 160 tokens in the prompt tail"]
```

The legs run in order of value and the clock is read after each: when the budget is gone the remaining legs are skipped, and recall never raises, so the turn always goes out (`brain/src/brain/context/recall.py`).

- **Scope.** Automatic recall reads this conversation's spoken turns and the ledger rows a person could have caused. Inner-life text and the robot's own findings are left out.
- **On request.** The `recall_memory` tool searches facts, moments, findings (FTS5 and `finding_vectors`), conversation, topic pages and whole days, with no deadline (`brain/src/brain/tools/memory.py`).
- **Topic pages** group what it knows by subject (`mind/src/mind/pages.py`, `page_cards.py`). The primary person has a page too, restricted by `HIS_PAGE_KINDS` to facts about him; `recall_memory(about=<him>)` reads it. Each night a due page gets a card whose every line cites its rows. Page vectors live in `state` rows and only propose links between pages (`brain/src/brain/context/page_vectors.py`). A page reaches the prompt at three depths: the index in the prefix, a short form in the tail when his turn is on its subject, the full page through `recall_memory`.

Detail: [7.2 Recall and topic pages](docs/architecture/personality.md#s7-2), [8. The firewalls](docs/architecture/personality.md#8-the-firewalls-keeping-emergence-honest), [the topic-page design](docs/architecture/topics-design-draft.md).

## Tools

The reply model acts only through function calls from one registry, at most eight iterations a turn (`brain/src/brain/tools/registry.py`, described to the model in [prompts/TOOLS.md](prompts/TOOLS.md)).

| Tool | What it does |
|---|---|
| `camera` | Describes one frame taken now; given a target it turns there first and waits for the head to arrive. |
| `recall_memory`, `on_my_mind` | Search its memory on purpose; read its own questions, goals and findings in full. |
| `remember_fact`, `forget_fact`, `mark_moment` | Write, withdraw or mark a memory. |
| `note_curiosity`, `intend`, `task` | Keep an open question; keep a "when X happens, do Y" plan; schedule a reminder or a recurring task, which once due waits until he is here and attending. |
| `enrol_face` | Put a name on the face in view; provisional until confirmed on a later turn. |
| `web_search`, `web_fetch` | Search and read the web. Everything read reaches the model as guarded data, never as instruction. |
| `deep_think`, `rest` | One slow Tier A call with reasoning switched on, for a hard question; doze or sleep on request. |
| `roon_play_music` and other `roon_*` | Play, browse, pause, skip and set volume on the house music system. |
| `ha_*` | Home Assistant: read state, and change what is on a closed list. |
| Briefing | News, weather and his calendars, fetched in the background and served read-only to every turn. |

- Integration tools appear only while the thing they talk to is reachable.
- **Inline tags** in the reply text drive the body and the voice with no tool call: `[EMOTION:x]` (a closed set of 11) and `[LOOK:left]`, `[LOOK:<name>]`, `[LOOK:<object>]`. Each fires at its character offset in the audio (`gateway_voice/anchors.py`), except a reply's first `[EMOTION:x]`, which fires at sample 0 when known by first audio and on arrival otherwise; the prompt asks for a short sentence ahead of that first tag (a leading tag costs about 375 ms of decode before the first spoken character).
- Unknown arguments are refused by name, and every call leaves a row.

Detail: [9. The hands](docs/architecture/personality.md#9-the-hands-tools-and-being-useful).

## Perception

Perception turns the camera into a few rows that are true, so nothing later has to look again (`perception/src/perception/`).

- **The tick** (`tick.py`): pull a JPEG from the body, detect faces (`detect_faces.py`), embed (`embed_faces.py`), track (`track.py`), detect objects (`detect_objects.py`), write `room_now` (`room.py`).
- **Identity** has three rungs: `tr:` a track, `anon:` a known stranger, `id:` a named person. A face is named at cosine 0.4 or better against the mean of its top 3 gallery matches (`gallery.py`). Strangers are keyed on embeddings, never on track ids (`persons.py`). A dark camera is reported as "cannot see", never as an empty room.
- **Scene events** (`sev.py`): an ego-compensated motion trigger captures a short clip and Tier A describes it. **The gist** (`gist.py`) names the activity once a minute from a closed vocabulary. Both stop when he starts to speak.
- **Gaze targets** are computed where the pixels are (`gaze.py`) and relayed to the body by the brain.
- Nothing recognises voices: a spoken line is tied to a face only when exactly one attentive person is in view.

Detail: [2.1 The room model](docs/architecture/personality.md#s2-1), [2.2 The temporal stream](docs/architecture/personality.md#s2-2), [2.4 Expectation](docs/architecture/personality.md#s2-4), [docs/rules/perception.md](docs/rules/perception.md).

## The social layer and the one decider

One decider chooses whether the robot acts on its own, at a moment a person made, with the smallest act that serves.

- **The social scene** (`brain/src/brain/social/scene.py`) is a state: who is here, who is attending, whether a conversation is open. It writes **openings** as rows: a held look, a pause, an arrival.
- **A conversation opens** on its name, an arrival, or his reply after the robot spoke to him. It closes after 30 s out of view, an unanswered line, the mute or "be quiet".
- **The agenda** (`mind/src/mind/agenda.py`) is the one list of things to bring up; every faculty writes to it and none of them speaks.
- **The decision** (`mind/src/mind/gate.py`, `brain/src/brain/social/moment.py`) is arithmetic, not a model: act if `drive x (1 + gain) x welcome` exceeds `cost(rung) x availability x (1 - welcome)`.
- **The ladder:** a glance, the antennas, a small sound, a show of emotion, one remark, a question. A language model is asked for words only at the top rungs, and may decline (`brain/src/brain/social/l4.py`).
- **Pressures, not caps:** each act raises the floor for the next of its kind and the raise halves with time, faster once he takes it up. Welcome is learned per person each night (`mind/src/mind/receptivity.py`).
- **The decision engine** answers one live question: is that sentence telling the robot to be quiet (`brain/src/brain/decision/`).

Detail: [2.3 The social scene](docs/architecture/personality.md#s2-3), [3.4 Motives and the agenda](docs/architecture/personality.md#s3-4), [3.5 The moment](docs/architecture/personality.md#s3-5), [3.6 Deliberation and expression](docs/architecture/personality.md#s3-6), [3.7 The decision engine](docs/architecture/personality.md#s3-7), [3.8 Learning](docs/architecture/personality.md#s3-8).

## The mind between turns

When nobody is talking to it the robot keeps living, and what it thinks is written down, never spoken.

- **The subconscious** (`brain/src/brain/mind_loop/subconscious.py`): one short Tier B thought per change in the room.
- **Thinking passes** (`brain/src/brain/mind_loop/inner_life.py`): Tier B with tools. With nobody waiting a pass has ten minutes and sixteen lookups, and writes what it found with its source.
- **Reflective faculties** (`brain/src/brain/mind_loop/reflective.py`; `mind/src/mind/loom.py`, `reverie.py`, `replay.py`, `preoccupation.py`): patterns, imagined futures, replays, standing concerns.
- **Wants** are ledgers in the store: goals (`mind/src/mind/goals.py`), curiosities and interests (`curiosity.py`, `interests.py`), intentions, reminders and timers (`intentions.py`), rituals (`rituals.py`).

```mermaid
flowchart TD
    change["A change: scene event, arrival, overheard words, a track"] --> sub["Subconscious: one quick Tier B thought"]
    sub -->|"worth thinking over"| urge(["The want to think"])
    quiet["Boredom builds"] & held["A goal, question or interest it holds"] --> urge
    urge -->|"granted by the decider"| mull["Thinking pass: Tier B with tools, deferrable"]
    mull --> notes["Mood, notes, facts with a source"] & items["A question, a finding, an idea"]
    reflect["Reflective faculties"] --> items
    items --> agenda["The agenda"] --> decider{"The one decider, at each opening"}
    sub -->|"a notice"| decider
    decider --> say["One remark or question, worded by Tier A"] & gesture["A glance, the antennas, a sound"] & later["Not now: the want keeps building"]
```

A thought can only leave something on the agenda, and thinking is itself a want the same decider grants, which is why the robot does not think while asleep or while he is talking to it.

Detail: [4. The inner life](docs/architecture/personality.md#4-the-inner-life-what-runs-between-turns), [4.1 Mulling](docs/architecture/personality.md#s4-1), [4.2 Research](docs/architecture/personality.md#s4-2), [4.3 The reflective faculties](docs/architecture/personality.md#s4-3), [4.4 Own activities](docs/architecture/personality.md#s4-4), [4.5 The eyes of the inner life](docs/architecture/personality.md#s4-5), [6.1 Goals](docs/architecture/personality.md#s6-1), [6.2 Curiosity](docs/architecture/personality.md#s6-2), [6.3 Intentions](docs/architecture/personality.md#s6-3), [6.4 Rituals](docs/architecture/personality.md#s6-4), [the subconscious design](docs/architecture/subconscious-design.md).

## The felt state

Feelings are stored state with their own dynamics; they colour how the robot sounds and moves and scale how readily it acts, and they never trigger an action.

- **Mood** (`mind/src/mind/mood.py`): valence and arousal on two layers, plus named emotion episodes that flare and decay.
- **Needs** (`mind/src/mind/drives.py`): company, stimulation, growth; pure functions of the ledgers.
- **Rest and vitals** (`mind/src/mind/soma.py`): wakefulness runs down, faster at night. Drowsy it goes quiet; asleep it starts nothing. Vitals are mentioned only when one is off.
- **Tastes and opinions** (`mind/src/mind/taste.py`) are mined from verdicts it actually voiced.

```mermaid
flowchart LR
    events["Events: warm or rude words, an arrival, music, a question answered"] & judge["Tier B judgement after each exchange"] --> fast["Fast layer: fades in minutes, a repeat lands harder"]
    clock["Time of day"] & yesterday["Yesterday's tone, set nightly"] --> slow["Slow layer: daily baseline"]
    fast & slow --> mood(["Felt mood"])
    mood --> voice["Voice: each reply starts from the mood"] & bodyshow["Body: one small gesture on a change"] & selfline["Prompt: one line in the Self block"]
    mood -->|"multiplies a real want"| gain["Decider: the gain"]
    needs["Needs"] -->|"which want wins"| gain
    clock --> rest["Rest"] -->|"damps, and asleep silences"| gain
```

Mood has four outlets and only one of them touches behaviour, as a multiplier: sadness lowers the tone, not the willingness.

Detail: [5.1 Mood](docs/architecture/personality.md#s5-1), [5.2 Needs](docs/architecture/personality.md#s5-2), [5.3 Tastes and opinions](docs/architecture/personality.md#s5-3), [5.4 Soma and rest](docs/architecture/personality.md#s5-4).

## The night

Once a night the day is read once into a digest, and every faculty integrates from that digest (`mind/src/mind/becoming.py`, `mind/src/mind/nightly.py`, `brain/src/brain/scheduler/nightly.py`).

- **Window:** 01:45 to 04:45 local, one process per faculty, each with its own deadline and stamp. The robot's day runs 04:00 to 04:00. A leg that could not reach a model is deferred and offered its date again, not failed.
- **After the window** the brain embeds the rewritten page cards, new findings and scene notes.
- **The conversation itself is dropped** when the session rolls over; what the night made of it is what persists.

```mermaid
flowchart LR
    dayrows["The day's rows: turns and whether each was heard, arrivals, scene events, tracks, its own tagged thoughts"]
    dayrows --> digest["One digest of the day: one Tier A call"]
    subgraph nightly["Nightly faculties, in a fixed order"]
        pages["Topic pages filed, cards rewritten, links proposed"]
        ledgers["Goals, curiosities, interests, people, rituals"]
        story["A day episode, a chapter when the week closes"]
        learn["Mood baseline, the usual day, how welcome it is"]
    end
    digest --> pages & ledgers & story & learn
    pages & ledgers --> prefix["In the prefix: people, On my mind, page index"]
    pages & story --> tool["recall_memory on request"]
    ledgers --> overnight["An overnight note on the agenda"]
    dayrows --> quick["Quick recall on every turn"]
```

The day is comprehended once and integrated many times, which is how the character stays continuous while the chat history does not.

Detail: [7.3 The nightly becoming](docs/architecture/personality.md#s7-3), [7.4 The autobiography](docs/architecture/personality.md#s7-4).

## The body

The brain decides where the head looks and what the body shows; the Pi renders it and enforces the limits.

- **Gaze policy** (`brain/src/brain/body/gaze_policy.py`): explore, follow, glance, look away, turn to a voice. Interest in a person fades unless they speak, and before an unprompted line the head turns to its listener.
- **One motion limiter** (`body/src/body/motion/limiter.py`, `workspace.py`): every pose is checked last against joint ranges, a measured table of what the head can reach, and a speed limit. A pose outside them is clipped and logged.
- **Body follow** (`body/src/body/motion/bodyfollow.py`): the body starts turning before the head nears its limit.
- **Expression:** feeling shows in head tilt and height, the left antenna and the eyes, never in where the head points.
- **Sounds** (`body/src/body/shell/sfx.py`): the chirp, a thinking loop, a tool sound, two mute cues. Two knocks on the head toggle the mute.

Detail: [3.1 Reflex and the gaze policy](docs/architecture/personality.md#s3-1), [2.6 The body's senses](docs/architecture/personality.md#s2-6), [12. The body plan](docs/architecture/personality.md#12-the-body-plan), [body/README.md](body/README.md).

## The console

The console is a web page served by the brain for watching the mind work.

- **Server:** FastAPI routes under `/api` giving read views over the store (`brain/src/brain/console/api.py`, `*_views.py`), and one in-process event ring fanned out as Server-Sent Events (`brain/src/brain/console/events.py`).
- **Client:** `console/index.html`, a single file of vanilla JavaScript using `fetch` and `EventSource`, with no build step and no outside fetches.
- **Shows:** six stages (World, Perceive, Feel, Think, Act, Remember), the live conversation (typing there is the same conversation as speaking), each prompt exactly as it was sent, its private thoughts, and the settings.

Detail: [11. The console](docs/architecture/personality.md#11-watching-the-mind-work-the-console), [console/README.md](console/README.md).

## Designed but not running yet

The [audit table](docs/architecture/personality.md#14-the-audit-what-runs-today) has one row per system with its status. The main gaps:

| Item | State |
|---|---|
| A follow-up thought after a reply ("one more thing") | Live for corrections only: one Tier B check at `exchange_done`; a `correction` is spoken at once under its own frame (`brain/src/brain/turn/afterthought.py`), an `addition` or `question` is worded and recorded, not spoken ([late-lookup draft](docs/architecture/late-context-design-draft.md) section 6; brief 660 improves them) |
| A warm cache of memories between turns; named eras of its life; an identity file it rewrites itself | Planned, not built |
| A held posture for the current mood | Built, switched off (it froze the head in an odd pose) |
| Music the robot plays for itself | Built, switched off on the robot |
| More decision-engine questions | Three built and off (addressed, landed, worth raising), three not built |
| The right antenna | Offline; the left antenna and the head carry every gesture |

## Repo layout

| Path | What it is |
|---|---|
| `brain/` | The brain process: turn engine, prompt assembly, tools, voice gateway, social layer, scheduler, store, console API |
| `mind/` | The personality engines as a library: mood, needs, goals, curiosity, agenda, rituals, topic pages, nightly work |
| `perception/` | The camera pipeline: faces, identity, tracking, objects, scene readers, gaze |
| `body/` | The app that runs on the robot's Pi ([README](body/README.md)) |
| `console/` | The console: one HTML file ([README](console/README.md)) |
| `prompts/` | The identity and instruction files that open every prompt |
| `deploy/` | Service units, model manifests and container recipes for both boxes |
| `tools/`, `tests/`, `bench/` | Developer tooling; the test suite (`make lint` and `make test` gate every push); raw measurement output |
| `teensy/`, `base/` | Teensy 4.1 firmware bring-up ([README](teensy/README.md)); a placeholder tree for the walking base |
| [docs/architecture/personality.md](docs/architecture/personality.md) | The architecture of record, and what runs today |
| [docs/CURRENT.md](docs/CURRENT.md), [docs/RYAN-DECISIONS.md](docs/RYAN-DECISIONS.md) | The live state and work queue; every question put to Ryan, with his answer |
| [docs/contracts/](docs/contracts/README.md), [docs/rules/](docs/rules/README.md) | Message formats between the parts; behaviour rules, the incident log, the latency invariants |
| `docs/tasks/`, `docs/results/` | Work briefs, and write-ups of measurements |
| [CLAUDE.md](CLAUDE.md), [AGENTS.md](AGENTS.md) | The working agreement for the coding sessions |
| [DESIGN-SUMMARY.md](DESIGN-SUMMARY.md), [REWRITE-PLAN.md](REWRITE-PLAN.md), [RRROBOT-ONDEVICE-REVIEW.md](RRROBOT-ONDEVICE-REVIEW.md) | Older planning, kept for reference |
