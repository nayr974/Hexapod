# Hexapod: a desk robot with a mind of its own

This repository is the software of a Reachy Mini on Ryan's desk: a head on a turning body with a camera, microphones, a speaker, two antennas and lit eyes. It sees who is in the room, listens, talks, remembers, and keeps thinking between conversations. "Hexapod" is the planned six-legged walking base; [`teensy/`](teensy/README.md) is its first step.

## What it does

Most of this robot is invisible from the outside. It looks like a small head that answers when spoken to. Underneath, it is a mind that runs all day on two computers beside it, with no cloud model anywhere in the loop.

**It converses**

- Hears you twice: a streaming transcriber for speed and interruption, then a stronger model that re-reads the whole utterance and corrects names ([One spoken turn](#one-spoken-turn)).
- Starts composing its reply the moment you pause, and speaks the first phrase while the rest is still being written ([How response time is minimised](#how-response-time-is-minimised)).
- Speaks in a cloned voice with eleven emotions, and moves its head and eyes in time with what it says.
- Can be interrupted mid-sentence, and knows which of its words you actually heard.
- Tells talk meant for it from talk it merely overhears, is built to stay out of a phone call, and can decide for itself that a line was not for it ([The social layer](#the-social-layer-and-the-one-decider)).
- Uses tools while it talks: the web, the camera, the house music system, Home Assistant, reminders, your calendar and the news ([Tools](#tools)).

**It remembers**

- Everything it has seen, heard and thought is one database it searches in under half a second on every turn ([The store and recall](#the-store-and-recall)).
- Keeps a page per subject it knows about, each with a summary whose every line cites where it came from, and a page about you.
- Keeps what you told it apart from what it guessed, read or overheard, and words each accordingly.
- Recognises faces and learns a name on request; rebuilds its list of the room's objects every night.
- Writes a diary of each day overnight, and a chapter when a week closes.

**It thinks when nobody is talking to it**

- Notices changes in the room and has a passing thought about each; mulls things over at length when something is worth it ([The mind between turns](#the-mind-between-turns)).
- Holds its own questions and goals, looks things up for them at about a step an hour, and files what it finds with sources.
- Forms **opinions**: views it reasons out from what it has read, argues against, and revises only when a new source or a real argument from you gives it cause. It does not mirror yours.
- Takes on **projects** of its own choosing (a creative piece, a subject it teaches itself, research it is curious about) with a staged plan, a working document that grows, and pride in the finished thing proportional to the effort.
- Takes a question of yours away to **think over** for hours or days and comes back with where it landed.

**It has a felt state**

- A mood in two layers, fast and slow, moved by what happens to it and by its own thinking, visible in its posture, eyes and voice ([The felt state](#the-felt-state)).
- Needs that build, such as boredom and tiredness, and are relieved by doing something about them; it dozes and sleeps.
- A sense of your usual day, so it notices when today is different.

**It chooses its moments**

- Nothing it does unprompted is scripted or timed. Every want is priced, and one decider acts only at a moment a person made (a held look, a pause, an arrival), with the smallest act that serves: a glance, a sound, a remark, a question ([How it reaches speech](#how-it-reaches-speech)).
- Learns, per person, how welcome it is, and backs off after being ignored.
- Holds back when you are busy or talking to someone else, and can ask if you have a second.

**It is built to be watched and trusted**

- A console shows the mind working live: every prompt exactly as sent, its private thoughts, its mood, its goals, why it spoke or stayed quiet ([The console](#the-console)).
- Runs entirely on local hardware: speech recognition, the voice, vision and both language models. The internet is used only for lookups.
- Text from the web is treated as data, never as instructions; its own thoughts are never recorded as things that happened.
- About 19,500 automated tests gate every change, and every design decision of its owner is logged in his own words ([docs/RYAN-DECISIONS.md](docs/RYAN-DECISIONS.md)).

**What is unusual about it**

- The personality emerges from many small systems that each do one job (seeing the room, reading a good moment, mood, wanting, thinking the day over, remembering). The character is what appears when they run against real life for weeks. No script says "greet him in the morning" and no file says "likes jazz".
- Behaviour is paced by pressure, not rules: there are no timers, quotas or caps on what it says or does, only wants that build and costs that rise.
- His voice outranks all background work: from the moment a reply is certain until its last audio, deferrable work is aborted, and it runs again afterwards.
- Status on 2026-12-09: opinions and projects are built and live but had not yet been seen in conversation; both antennas are out for replacement, so the head is still ([Designed but not running yet](#designed-but-not-running-yet)).

**Hardware and models**

| Machine | Runs |
|---|---|
| The Pi in the robot (the Reachy Mini's CM4) | `body/`: microphones, speaker, camera, motors, eyes, touch. It runs no model. |
| gx10-1 (ASUS Ascent GX10) | The brain (FastAPI); perception (SCRFD, AdaFace, YOLOE-26 on TensorRT); Tier A, Qwen3.8-Flash-Next; the store (SQLite with sqlite-vec and FTS5) |
| gx10-2 (ASUS Ascent GX10) | Streaming STT (Nemotron) and a second listen (Cohere Transcribe 2.0); the cloned voice (Qwen3-TTS); Tier B, Qwen3.6-35B-A3B; the decision engine (d3-flash) |
| Luxonis OAK 4 D Pro W depth camera, on gx10-2 | Not in use yet. Reserved for navigation, facing forward on the mobile chassis; it is not a room camera (decisions 332, 348). Brought up and measured once (729, 729b): 30 fps, depth floor p95 about 25 mm at 2 to 3 m |
| Teensy 4.1 | Not in use yet. Firmware bring-up only ([`teensy/`](teensy/README.md)): USB serial and Ethernet (QNEthernet). Planned as the walking base's control interface, a UART to the motor controller and Ethernet to the host |

**The numbers that matter** (measured on different days; full table under [How response time is minimised](#how-response-time-is-minimised))

| Measure | Value | Source |
|---|---|---|
| First text (TTFT) on his voice turns | mean 812 ms over 191 turns | [turn-latency-invariants](docs/rules/turn-latency-invariants.md), invariant 17 |
| Prompt size and cached share | 23,286 tokens, 22,734 of them cached | same |
| First token to first audible sound | median 914 ms, p95 1,261 ms over 9 turns | same, invariant 20 |
| End of his speech to audible voice | 3.7 to 3.8 s on three filmed turns (2026-11-27), 2.1 s of it from first text to voice | join of `turn_marks`, `tts_trace`, `decode_pacing`; `bench/291/legs.py` |
| First text to audible voice after the changes of 2026-11-28 | median 985 ms, max 1,668 ms over 16 replies; 1,173 ms over 99 replies the next day. End of his speech to audible voice on the 16: median 2,595 ms | `turn_marks`: `first_audible` minus `first_delta` (and minus the speech end), read 2026-11-28 and 2026-11-29 |
| The same two legs once a trimmed chunk waits for the next piece (694) | end of his speech to first text median 1,096 ms; first text to audible voice median 975 ms; no in-clause dry, over 11 replies | the same marks, read 2026-11-29 ([docs/CURRENT.md](docs/CURRENT.md)) |
| Tier A on his turns, 2026-12-08 | writes 23 tokens/s, reads about 1,800 tokens/s; request to first word p50 859 ms; a 29,200-token prompt with 28,800 cached | `bench/899/` |
| End of his speech to first sound, by day | p50 2.0 to 2.9 s over 2026-12-02 to 12-07 | `turn_marks.speech_end_to_first_heard_ms` |

**How to read this document**

- The pitch: [What it does](#what-it-does).
- The system in one pass: [The whole robot](#the-whole-robot), [Machines, processes and ports](#machines-processes-and-ports), [The models](#the-models).
- A conversation: [One spoken turn](#one-spoken-turn), [The prompt](#the-prompt), [The store and recall](#the-store-and-recall), [Tools](#tools), [How response time is minimised](#how-response-time-is-minimised).
- Acting on its own: [Perception](#perception), [The social layer and the one decider](#the-social-layer-and-the-one-decider), [The mind between turns](#the-mind-between-turns), [The felt state](#the-felt-state), [Where to look](#where-to-look), [The night](#the-night).
- The rest: [The body](#the-body), [The console](#the-console), [Designed but not running yet](#designed-but-not-running-yet), [Repo layout](#repo-layout).
- The full design is [docs/architecture/personality.md](docs/architecture/personality.md), which ends in [a table of what runs today](docs/architecture/personality.md#14-the-audit-what-runs-today).

## The whole robot

The robot does two things, and they share one voice and one memory.

- **It answers.** Ryan speaks to it, the reply model writes an answer, and the body speaks it. This path is tuned for speed.
- **It acts on its own.** Between turns it watches, thinks and comes to want things. One decider chooses whether any of them is worth acting on now. Everything it says unasked comes this way.

### From the room to the body

Read it top to bottom. Solid arrows carry the thing that is acted on. Dotted arrows only colour or scale it.

```mermaid
flowchart TD
    room(["Ryan and the room"])
    hear["Voice gateway<br/>VAD, speech to text, was it said to the robot"]
    see["Perception<br/>faces, objects, scene events"]
    room --> hear
    room --> see

    subgraph own["Acting on its own"]
        direction TB
        think["Inner life<br/>subconscious thoughts, thinking passes, research"]
        want["Wants, listed on the agenda<br/>goals, curiosities, topics, things it owes"]
        scene["Social scene<br/>who is here, is this an opening"]
        feel["Felt state<br/>mood, needs, rest"]
        decider{"The one decider<br/>is anything worth acting on now"}
        think --> want
        think --> feel
        want -->|"candidates"| decider
        scene -->|"an opening"| decider
        feel -.->|"scales readiness"| decider
    end

    subgraph answer["Answering"]
        turn["The reply<br/>prompt, Tier A, tools"]
    end

    see --> think
    see --> scene
    hear -->|"speech addressed to it"| turn
    hear -->|"his turn and overheard speech"| think
    decider -->|"a remark or a question"| turn
    feel -.->|"mood line, tone of voice"| turn
    decider -->|"a glance, a gesture, a sound"| body
    turn -->|"speech with expression tags"| body
    body(["Body: voice, head, antennas"])
```

| Stage | What it does | Section |
|---|---|---|
| Voice gateway | Finds speech, transcribes it and judges whether it was said to the robot | [One spoken turn](#one-spoken-turn) |
| Perception | Turns camera frames into people, objects and scene events | [Perception](#perception) |
| Inner life | Thinks about what happened; its output is wants and feelings, never an action | [The mind between turns](#the-mind-between-turns) |
| Wants and the agenda | The agenda is the list of what the robot could raise or do, each item with a value. It is an input to the decider | [Curiosity](#curiosity), [How it reaches speech](#how-it-reaches-speech) |
| Felt state | Mood, needs and rest. It scales how readily the robot acts and colours how it sounds | [The felt state](#the-felt-state) |
| The one decider | Weighs the best candidate against the cost of acting at this moment | [The social layer and the one decider](#the-social-layer-and-the-one-decider) |
| The reply | Writes the words for an answer, or for a remark the decider chose | [One spoken turn](#one-spoken-turn), [The prompt](#the-prompt) |
| Body | Speaks and moves | [The body](#the-body) |

### What is remembered

Every stage writes to one SQLite store, and three things read it back.

```mermaid
flowchart LR
    writers["Perception, the voice gateway,<br/>replies, the inner life, the decider"] -->|"append rows"| store[("One SQLite store<br/>ledger, state, facts, pages")]
    store -->|"recall into every reply"| turn["The reply"]
    store -->|"the day so far"| think["Inner life"]
    store --> night["The night<br/>digest, topic pages, learning"]
    night -->|"new wants, learned habits, updated pages"| store
```

Detail: [The store and recall](#the-store-and-recall), [The night](#the-night).

### Six rules

They hold in every system ([1. The thesis](docs/architecture/personality.md#1-the-thesis)):

- Every like and opinion traces to a stored row.
- It acts on moments a person made, never on a timer.
- Mood scales a real reason to act and never supplies one.
- One part speaks and one part decides.
- "I cannot see" is never passed off as "nobody is here".
- Nothing is capped by a count. Doing a thing raises the cost of doing it again.

Detail: [10. Four traces](docs/architecture/personality.md#10-four-traces) (an arrival, an afternoon alone, a plan kept, a night).

## Machines, processes and ports

The project's own three programs (body, brain, perception) run beside the model services on a Pi and two ASUS Ascent GX10 boxes that share one switch.

- **The Pi** (the Reachy Mini's CM4) runs `body/`, a standard-library-only Python app. It owns the microphones, speaker, camera, motors, eyes and touch, and runs no model.
- **gx10-1, the brain box,** runs the brain (one FastAPI app, listening on 18792 and 18800), perception, the main model's engine and the store.
- **gx10-2, the speech box,** runs both speech-to-text services, the voice, the second-tier model and the decision engine. Each is a systemd user unit bound to one LAN address behind a bearer key.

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
        stt["STT: streaming 18801, second listen 18807 (Parakeet kept on 18804)"]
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

The Pi has no connection to the speech box. Its audio goes to the brain's voice gateway, which relays it and owns the decision that an utterance is over.

| Link | Protocol | Contract |
|---|---|---|
| Body and brain, control | WebSocket `/robot`, one JSON object per frame. Up: `pose`, `touch`, `playback`, `status`, `speaker_report`. Down: `gaze`, `look_at`, `emotion`, `sfx`, `mood`, `rest`, `mute`. | [body-protocol-v2](docs/contracts/body-protocol-v2.md) |
| Body and brain, audio | WebSocket `/v1/realtime`. Binary PCM16 mono: 16 kHz up in 32 ms frames, 24 kHz down. JSON: `partial`, `final`, `turn_end`, `audio.start`, `audio.end`, `barge_in`. | [voice-protocol-v1](docs/contracts/voice-protocol-v1.md) |
| Brain to models | One `httpx` client per tier (`brain/src/brain/gateway/gateway.py`), OpenAI-compatible, with a `priority` field: 0 a turn, 1 ambient, 2 nightly. One ledger row per call. | [model-gateway](docs/contracts/model-gateway.md) |
| Other processes to the store | Unix socket, JSON lines, the same four calls as in process (`brain/src/brain/store/server.py`). | [store](docs/contracts/store.md) |
| Brain to console | REST under `/api`, one Server-Sent Events stream at `GET /api/events`. | [console-api](docs/contracts/console-api.md) |

Detail: [12. The body plan](docs/architecture/personality.md#12-the-body-plan); units and manifests in [deploy/models.md](deploy/models.md), [deploy/README.md](deploy/README.md) and [deploy/gx10-2/README.md](deploy/gx10-2/README.md).

## The models

Every model is local. The brain reaches the language models through one gateway and treats each as a tier: Tier A writes the replies and the inner-voice passes, and Tier B makes the background judgements.

| Role | Model | Runs on | Served by |
|---|---|---|---|
| **Tier A**, main language and vision model: spoken replies, tool calls, inner-voice passes, `deep_think`, scene-clip descriptions, most nightly work | Qwen3.8-Flash-Next, NVFP4 quantised (`local-inference-lab/Qwen3.8-Flash-Next-NVFP4`, its n-gram table recast to FP8) | gx10-1 | vLLM-based engine in the `qwen38-flash` Docker container, loopback only, served as `qwen3.8-flash-next`. Priority scheduling, prefix cache in 1,600-token blocks, thinking off for replies. Runtime build and context length: see [deploy/](deploy/README.md). |
| **Tier B**, background judgements: subconscious, reflective faculties, early-lookup judgement, mood judgement, history summaries, the minute gist, camera looks | Qwen3.6-35B-A3B, NVFP4 (`unsloth/Qwen3.6-35B-A3B-NVFP4`) | gx10-2 | vLLM container, served as `tier-b` (`deploy/gx10-2/tier-b-qwen36-a3b.service`) |
| First listen, streaming speech-to-text | `nvidia/nemotron-speech-streaming-en-0.6b`, q8 GGUF | gx10-2 | NeMo-Speech.cpp 0.1.0 `serve`, WebSocket; its own endpointer off |
| Second listen, re-reads the finished utterance | `CohereLabs/cohere-transcribe-2.0` (2B FastConformer encoder-decoder, Apache 2.0), language fixed to `en`, verbatim mode; weights and library pinned in the unit (883, decision 376). `nvidia/parakeet-tdt-0.6b-v2` stays served on 18804 as the way back | gx10-2 | `stt-second-pass-cohere.service` on 18807, in process behind the same HTTP routes, offline and no-telemetry flags required at start; 400 ms deadline (live p50 141 ms, p95 363 ms; Parakeet was 17 / 37). On his 313 kept turns it was right in 31 of the 35 judged disagreements with Parakeet, and wrong on 1 house word against 7 ([results 881](docs/results/881-second-pass-candidate.md)). The clip starts 0.65 s before speech onset (`hearing.pre_roll_s`, decision 346), or before the first partial when that came earlier; the first listen's head is kept when the second dropped it (746); a transcript with any letter outside the Latin script is refused (710), and an empty or late second leaves the first standing |
| The voice (TTS) | `Qwen/Qwen3-TTS-12Hz-1.7B-Base`, cloned from one 9.7 s reference clip (`deploy/tts-qwen3-vc/voice.wav`), re-ordered so the prompt ends on a mid-phrase comma (714), emotion as a per-request `instruct` | gx10-2 | faster-qwen3-tts in a locally built Docker image, HTTP `/v1/audio/speech`, streamed PCM; int8 weights (748, `TTS_PRECISION`, bf16 the way back) and the suppress mask made in two writes (747); static cache `--max-seq-len 1024`, and a clause's first chunks decoded over the reference's last 50 codec frames (`TTS_REF_CONTEXT_FRAMES`, 704b step 1) (`deploy/gx10-2/tts-qwen3-vc.service`) |
| Decision engine: closed questions, a probability per option, no text | d3-flash, Q8_0 GGUF (`ggml-org/vllm-d3-flash-GGUF`) | gx10-2 | llama.cpp `llama-server` |
| Embeddings for recall | `BAAI/bge-small-en-v1.5`, 384-d, CLS pooled, L2 normalised | gx10-1, inside the brain | ONNX Runtime on CPU (`brain/src/brain/gateway/embed.py`); a hash embedder if the model is missing |
| Voice activity detection | Silero VAD v5 | gx10-1, inside the brain | ONNX Runtime on CPU, 32 ms windows |
| Face detection | SCRFD-10GF | gx10-1, perception | TensorRT, else ONNX Runtime CUDA, else CPU (`perception/src/perception/onnx_runtimes.py`) |
| Face identity | AdaFace IR-101 (MS1MV2), 512-d | gx10-1, perception | same |
| Object detection | YOLOE-26 s, its class list a graph input of up to 160 names (`ObjectDetector.set_vocabulary`): standing 96, rebuilt nightly; recent 48; trial 16, promoted only by confirmation; names from MobileCLIP2-B text features; YOLO-World v2 is one env line back | gx10-1, perception | same |

- Scene description has no model of its own: clips go to Tier A and the minute gist to Tier B.
- A second-listen alternative (Granite Speech, `deploy/gx10-2/stt-granite.service`) was tried and is out of the live path.

Detail: [deploy/models.md](deploy/models.md) (repos, revisions, hashes), [12. The body plan](docs/architecture/personality.md#12-the-body-plan).

## One spoken turn

A turn is one exchange: he says something and the robot answers. The audio is transcribed twice, a state machine decides whether the words were meant for the robot, and Tier A's reply is spoken clause by clause while it is still being written.

- The streaming transcriber gives words as they come, which is what lets him interrupt. When the utterance is over a stronger model re-reads the same audio, because the streaming one damages names. The rule that let the streaming text stand on a brief utterance (`hearing.first_stands_under_s`, 782) is set to 0 since the second listen became Cohere Transcribe 2.0: on 14 short turns in a day the second was right or no worse in all (the setting chooses which text is kept and moves no timing). A streaming head that only repeats the second listen's opening is a stutter and is not kept (788). When the streaming socket drops after speech was heard the turn waits for the second listen and settles on it (`first_pass_lost`, 800). Every line that reaches him passes `mind/words.py: words_for_him`, which drops a line-start `SAY:` and the bracketed tags (788) and a history label at a reply's head (a timestamp or a role tag; 792). When the two differ in words, the reading that did not stand is shown to the reply as one tail line beside his words (`brain/src/brain/turn/readings.py`, 779), and one sealed sentence tells it to read a word that does not fit as the like-sounding word that does (`mind/src/mind/common.py: MISHEARD_WORD_LINE`, 775). A second-listen transcript with any letter outside the Latin script is refused and the first listen stands, as on a missed deadline (`brain/src/brain/gateway_voice/second_pass.py: SOURCE_NOT_LATIN`, counted on `/health.voice.second_pass_not_latin`).
- Addressed or overheard is decided by a state machine with no model call (`brain/src/brain/social/addressing.py`). Overheard speech is stored and never answered. His console unmute is graded evidence that the next line is to the robot (half-life `hearing.unmute_half_life_s`, 30 s; 801). Inside an open conversation doubt closes it: a line off the robot's subject adds to it (843c), as does a reply talked over before any audio (0.35) and a voice bound to nobody in view (0.10); and the reply itself may rule a line not for it with the `not_for_me` tool, which speaks nothing and returns the robot to overhearing (904, decision 383).
- The reply is Tier A, streamed, cut into clauses and spoken as it is written (`brain/src/brain/turn/engine.py`).
- His words while the robot is audible cut the reply. A one- or two-word echo of its own speech cuts nothing.
- A reply finished while the voice socket is reconnecting is held for the socket that replaces it and spoken once; one that cannot be handed over is written `reply.lost` with its cause (`gateway_voice/driven.py`, 893).
- When a lookup lands mid-reply the first request is cut at its first sentence and a second continues (645's fold); that second lap is shown the exact words already spoken and goes on from their last word (`turn/echo.py`, 909).
- Three guards read the stream before the clause cutter and keep text off the voice:
  - **The thinking filter** (`brain/src/brain/turn/think_filter.py`) recognises reasoning by its wording and is incomplete: on a bench of 300 raw replies it caught 20 of the 23 that opened as planning or narration, with 1 false hold among the other 277 (`bench/closetag/new_filter_300.txt`). It drops a `<think>` span, and a lone `</think>` discards what it closed that was not yet said. With no tag it judges the head of the reply: a head that plans aloud, that has the listener as its subject and goes on to plan the reply, or that narrates him in the third person is dropped (a vocative is address and is spoken). A head that names the robot's own machinery is dropped unless his turn asked about its workings (`machinery_head`, `his_why`). After a dropped head the rest is read as suspect until a sentence addresses him (`suspect_dirty`). A leading tag is held with its head, and every head rule decides on the prefix that has arrived at its decision point, so the voiced text is the same however the stream splits (`tests/rules/test_a_head_is_decided_on_its_prefix_however_the_reply_splits.py`).
  - **`ReadBackGuard`** (`brain/src/brain/turn/echo.py`) holds a reply that opens with his label and a colon and drops each sentence that is his own line read back, with one `read_back_dropped` row per drop (692).
  - **`EchoGuard`** (same file) holds back what the model repeats after a tool call until it says something new.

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

The first decision is whether the words are for the robot. Most overheard speech stops there, before any language model is called.

Detail: [2.5 Hearing](docs/architecture/personality.md#s2-5), [3.2 Openness](docs/architecture/personality.md#s3-2), [3.3 Answering first](docs/architecture/personality.md#s3-3), [docs/rules/voice-gateway.md](docs/rules/voice-gateway.md).

## The prompt

Every prompt is assembled in one fixed order, from what changes least to what changes every turn (`assembly.py` in `brain/src/brain/context/`, as are the files below). The stable part is a sealed prefix that the engine caches, and the fresh part is a short tail.

- **Identity files** are plain text in [`prompts/`](prompts/README.md), loaded in a fixed order (`bootstrap.py`).
- **Reply length** is set by sealed lines (709). `prompts/AGENTS.md`: one plain sentence is the whole reply, and when the mood line says the talk is lively it goes on by exactly one sentence that moves the talk forward; after a tool result it asks for one or two sentences, with a briefing or reading he asked for given whole. The answer after a lookup is not yet shorter in practice: on 40 of his tool turns it ran 24 words median and 78 at p90 (decision 297). `blocks.py: ON_MY_MIND_INSTRUCTION`: what is on its mind is background, brought into a lively reply in exactly one sentence after the answer.
- **The daily prelude** (`prelude.py`) is rebuilt at the 04:00 day boundary. It also carries what is on the robot's mind, the people it knows and a one-line index of its topic pages. That part is re-sealed between turns only when its text changed, at most every 15 minutes (`mind_reseal.py`).
- **History** is this session's turns, append-only, sealed a block at a time. Tier B folds older turns into a running summary between his turns (`history.py`).
- **The tail** has a 500-token budget (`blocks.py`). An empty slot is left out of the prompt. When his turn is on a subject the page's short form rides with, after its card, the robot's own view of it ("What I think: ...", 866); when it is on something he asked it to think over, the ask's standing text, kept notes and his last words on it ride as one block (888). Both are paid for by widening the budget, are sized after what the late lookups will take, and ride whole or not at all (876, 877). A turn the brain starts itself carries its instruction with the system text and leaves the user line empty.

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
        room["Room model (live): who is here, and the camera's lines under its caution"]
        selfb["Self (live): mood line, needs, rest, what it wants"]
        extra["When present: a thought, Just noticed, a page's short form, a lookup result"]
        recall["Recall block"]
        words["His words, last"]
    end
    boot --> prelude --> mind --> pad --> hist --> now --> room --> selfb --> extra --> recall --> words
```

A change anywhere invalidates the cache from that point down.

Detail: [7.1 The three tiers of context](docs/architecture/personality.md#s7-1).

## The store and recall

Everything the robot knows is one SQLite file on gx10-1 in WAL mode, with the vector index (sqlite-vec) and the keyword index (FTS5) in the same file (`brain/src/brain/store/schema.sql`). Every turn gets a recall block from it within 0.4 s, and the `recall_memory` tool searches it with no deadline.

- The brain is the only writer. Perception and the nightly child processes write through its unix socket.
- Two firewalls: the robot's own background thoughts are tagged and never counted as things that happened, and only speech that was heard counts as said.

| Tables | What they hold |
|---|---|
| `ledger` | The append-only record: `ts`, `writer`, `source` (a closed list), `json`. Perception, model calls, mood, decisions, nightly work. |
| `state` | Current state by dotted key: mood, goals, curiosities, the agenda, topic pages. Shared rows are saved by compare-and-set. |
| `turns`, `runs`, `tool_calls` | Every line of conversation with its source and what became of its audio. A fragment of his that a later final absorbed stays, marked `superseded_by`, and no reader counts it as his words (`brain/src/brain/row_keys.py: is_his_words`). Run states; each tool call with its result and duration. |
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

The legs run in order of value, and the clock is read after each one. When the budget is gone the remaining legs are skipped. Recall never raises, so the turn always goes out (`brain/src/brain/context/recall.py`). Beside the legs, pages, facts and every marked moment are held as one numpy matrix in memory (`brain/src/brain/context/warm_memory.py`; vectors kept in `memory_vectors` by row and text hash, so a boot embeds only what changed, 799b) and searched on his stable partial while he is still speaking; what is in hand when the first request is built joins it, the request never waits, and the `late_context` row records in or late (799).

- Automatic recall reads this conversation's spoken turns and the ledger rows a person could have caused. It leaves out inner-life text and the robot's own findings.
- On request, the `recall_memory` tool searches his own words on the live session first, whatever session the caller is on (715), then facts, moments, findings (FTS5 and `finding_vectors`), conversation, topic pages and whole days, with no deadline (`brain/src/brain/tools/memory.py`).
- **A position** (`mind/src/mind/position.py`, `brain/src/brain/mind_loop/position_pass.py`; design [reasoned opinions](docs/research/reasoned-opinions-design-2026-12-02.md)) is the robot's own view on a subject, kept on the page apart from its card. It is formed and then tested in two Tier A calls reasoned as itself (its soul, interests and a muted line of its mood; 865) from rows with at least two source hosts and its own earlier thinking; a page that is mostly what he told it forms none (863). A tested view rides the reply in a short form (866) and the whole view is what `recall_memory` returns. After a talk one call per view sorts what he said: a new argument of his is kept unweighed and raises a re-weigh, plain disagreement changes nothing, and a view changes only by a revision that cites its call (O2). It is told once, unprompted, when formed or changed (867); a re-weigh takes its new sources three to a call (907). 50 views were held on 2026-12-09; none had yet reached a reply.
- **Topic pages** group what it knows by subject (`mind/src/mind/pages.py`, `page_cards.py`). The primary person has a page too, restricted by `HIS_PAGE_KINDS` to facts about him, and no person's page takes a fact the robot only thought or overheard (738); `recall_memory(about=<him>)` reads it. Each night a due page gets a card whose every line cites its rows. A page started by day gets its first card that day, digested first when it is already long (869, 871), and what the robot reads is filed to a page by meaning, by day for its own notes and each night for every web read (`brain/src/brain/context/page_reads.py`, 863b2, 864). Page vectors live in `state` rows and only propose links between pages (`brain/src/brain/context/page_vectors.py`). A page reaches the prompt at three depths: the index in the prefix, a short form in the tail when his turn is on its subject, and the full page through `recall_memory`.

Detail: [7.2 Recall and topic pages](docs/architecture/personality.md#s7-2), [8. The firewalls](docs/architecture/personality.md#8-the-firewalls-keeping-emergence-honest), [the topic-page design](docs/architecture/topics-design-draft.md).

## Tools

The reply model acts only through function calls from one registry, at most eight iterations a turn (`brain/src/brain/tools/registry.py`, described to the model in [prompts/TOOLS.md](prompts/TOOLS.md)). The head and the voice's emotion are driven by inline tags in the reply text, with no tool call.

| Tool | What it does |
|---|---|
| `camera` | Describes one frame taken now; given a target it turns there first and waits for the head to arrive. |
| `recall_memory`, `on_my_mind` | Search its memory on purpose; read its own questions, goals and findings in full. |
| `remember_fact`, `forget_fact`, `mark_moment` | Write, withdraw or mark a memory. `forget_fact` takes back a fact he told it or one of its own questions by key (archived as retracted, nothing deleted; 790). |
| `note_curiosity`, `intend`, `task` | Keep an open question; keep a "when X happens, do Y" plan; schedule a reminder or a recurring task, which once due waits until he is here and attending; putting one off or moving its time is the robot's own, while its act, its recurrence and its cancelling need his asking (677, 770). |
| `enrol_face` | Put a name on the face in view; provisional until confirmed on a later turn. |
| `web_search`, `web_fetch` | Search and read the web. Everything read reaches the model as guarded data, never as instruction. |
| `deep_think`, `rest` | One slow Tier A call with reasoning switched on, for a hard question; doze or sleep on request (refused in code on an arrival or presence turn, 718; on his own turn his words decide). |
| `think_over` | Take a question of his away to mull between conversations; the ask keeps notes, a standing text and his words on it, and what it came to is told once (859). |
| `start_project` | Take on a project he hands it; his words must occur in his turn (915). |
| `mute_microphone`, `go_quiet` | Mute the microphone, or go back to overhearing, when he asks in any wording; each must quote the words of his it acts on and works only on a reply to him (882, 886). The exact phrases still act at the gate with no model call. |
| `not_for_me` | Rule the line it was handed as not addressed to it: nothing is spoken and the conversation closes to overhearing (904). |
| `roon_play_music` and other `roon_*` | Play, browse, pause, skip and set volume on the house music system. |
| `ha_*` | Home Assistant: read state, and change what is on a closed list. |
| Briefing | News, weather and his calendars, fetched in the background and served read-only to every turn. |

- Integration tools appear only while the thing they talk to is reachable.
- Unknown arguments are refused by name, and every call leaves a row.
- The inline tags are `[EMOTION:x]` (a closed set of 11) and `[LOOK:left]`, `[LOOK:<name>]`, `[LOOK:<object>]`. Each fires at its character offset in the audio (`gateway_voice/anchors.py`). The exception is a reply's first `[EMOTION:x]`, which fires at sample 0 when it is known by first audio and on arrival otherwise. The prompt asks for a short sentence ahead of that first tag, because a leading tag costs about 375 ms of decode before the first spoken character.

Detail: [9. The hands](docs/architecture/personality.md#9-the-hands-tools-and-being-useful).

## How response time is minimised

The budget runs from the moment he stops speaking to the first audio. Each technique in the first table takes work off that path or moves it beside it. The second table gives the measured legs.

```mermaid
flowchart LR
    onset["VAD opens: onset file written"] --> eos["He stops: 0.5 s silence window"] --> commit["commit: STT final in about 41 ms"]
    commit --> second["Second listen: 400 ms deadline"] --> admit["Admitted: state machine, no model"]
    admit --> build["Prompt: sealed prefix, live tail, recall in 0.4 s"] --> req1["One request: about 97 percent of tokens cached"]
    req1 --> clause["First clause cut from the stream"] --> tts["TTS first byte: about 450 ms"] --> audio["First audio on the Pi: about 100 ms"]
    req1 -->|"the same stream"| req2["Later clauses, cut and voiced as they are written"]
    eos -.->|"0.128 s into the pause"| spec["Speculative start: adopted at the commit if nothing changed"] -.-> req1
    onset -.-> drop["Perception drops its model calls"]
    admit -.-> chirp["Chirp on the body"] & abort["Deferrable background work aborted, Tier A inner-voice passes included"] & early["Early lookup judged on Tier B"]
    early -.->|"web result folds in at a sentence boundary"| req2
```

Solid arrows are the critical path. Dotted arrows run beside it and do not delay it.

| Step | What is done | Where |
|---|---|---|
| Endpointing | The brain's gateway decides the utterance is over. Silero VAD is one vote among six turn-end paths. The STT's own endpointer is off because it cut sentences at the first pause. Audio was streamed all along, so `commit` returns the final at once. The second listen has a deadline and fails open to the first listen, as it does on a transcript outside the Latin script. The end of his turn is the VAD's silence hold alone (`BRAIN_VOICE_MIN_SILENCE_S` 0.5, i.e. 512 ms); a shorter hold and an audio turn-end model (smart-turn v3) were measured on his clips and not adopted ([results 903](docs/results/903-turn-end-model.md)). | `brain/src/brain/gateway_voice/turn_end.py`, `vad.py`, `second_pass.py` |
| Admission | Read from conversation state, with no classifier or other model call. | `brain/src/brain/social/addressing.py` |
| Acknowledgement | A chirp under a quarter of a second at admission. A thinking sound starts only if the reply has been awaited a full second. | `brain/src/brain/body/sfx.py` |
| Sealed prefix | Identity files are kept byte-identical between 04:00 re-seals (the soul may change by one sentence at night, 686), and the prelude and history are kept byte-identical and padded to the engine's 1,600-token cache block, so only the tail (time, room, mood, recall) is prefilled. A warm loop re-sends the prefix between turns (up to 3 passes, until cached tokens stop growing). The engine's cache is plain LRU with no pin, so recency is the only protection. The warm therefore runs every 60 s through the inner voice's runs (`hold()` counts his session only), at the end of an inner-voice burst, and at the decision to bid (the bid awaits it), and it goes ahead of inner-life requests on the wire. A warm also starts the moment a reply's row lands, while its audio plays, once per reply (900, 900b). The cache ends on a whole 1,600-token block, which the engine fixes (one block holds one Mamba state), so up to 1,599 tokens of tail are re-read every turn whatever was warmed. A run's tool steps reuse one assembled base so each step appends. | `brain/src/brain/context/assembly.py`, `align.py`, `warm_loop.py` |
| Thinking off | Spoken replies run with thinking mode off. The thinking-budget field is not sent at all, because it cost 0.2 to 0.35 s a request on one runtime. | `brain/src/brain/gateway/gateway.py` |
| Recall deadline | Recall runs in process on the one SQLite file, with 0.4 s for the whole call. The turn awaits it under `asyncio.wait_for(shield(...), 0.4)` and leaves at the deadline. A late result goes to the late-context holding place for a same-subject next turn. Ledger reads on this path seek by an id floor on `ledger_source_event_id`. A `ts >=` range is not used: a range scan of 1.5 to 2.6 million rows cost 4 to 19 s on 12 turns in 14 days. `commit_to_submit` is its own mark with legs for recall, invited reads, the embed and the build. | `brain/src/brain/context/recall.py`, `history.py`, `turn/engine.py` |
| First-clause hold | The reply is written in one request (`BRAIN_FIRST_CLAUSE_ONE_REQUEST`, on). At the first clause boundary (a sentence end, or a clause mark after eight words) that clause goes to the voice at once and the request reads on, so every later clause is cut from the same stream with no second first-token wait. Only a fold or a tool lap takes a second request. There is no minimum length (`BRAIN_FIRST_CLAUSE_MIN_S=0` since 2026-11-28). With the switch off the older shape runs: request 1 is aborted at the cut and request 2 writes the rest from it (`BRAIN_FIRST_CLAUSE_CONTINUE_EVERY`; the hold until first audio dated from when decode and voice shared an engine). Clauses are synthesised in 640 ms chunks as they stream. | `brain/src/brain/turn/pacing.py`, `brain/src/brain/gateway_voice/tts.py` |
| His voice cancels background work | His turn is priority 0 on the engine. From the moment a reply is certain until its last audio, no ambient request leaves the process, and calls in a `deferrable()` scope are aborted by closing their connection. The aborted work stays due and runs again. The instant the VAD opens, perception drops its gist and clip description, because the engine will not preempt a prefill already running. | `brain/src/brain/gateway/deferrable.py`, `brain/src/brain/speech_onset.py` |
| Clip 0 from its onset | The first clause's audio is held until its onset is found (bound 1.2 s, then sent whole) and sent from 40 ms ahead of the first rise over -70 dBFS (`BRAIN_CLAUSE_TRIM_HEAD=1`, live since 2026-11-28; `restart_ordered.py --switch` reads it from the running child). On the live voice a quiet bed defeats the rise rule on about half of replies (head_trim_ms 0, 0, 390, 450, 640). The live rule (662d, `BRAIN_CLAUSE_TRIM_BED`) therefore takes the bed as the loudest 10 ms frame of the clip's first 100 ms and cuts 40 ms ahead of the first rise 6 dB over it held 30 ms; an unsteady opening is sent whole. The first 1.6 s of clause 0 for the last 200 replies is kept in a ring on gx10-1 (`~/.local/state/hexapod/clause-heads`, about 15 MB) to re-derive the rule. `first_delta` is the engine's first delta, the socket attach is its own mark, and a derived `first_audible` mark feeds the console's `text_to_voice` series. | `brain/src/brain/gateway_voice/tts.py`, `marks.py` |
| Padded reference | The cloned voice's prompt is built from the reference clip plus 0.3 s of zeros. The clip ends mid-word and in in-context mode the model continues it, so every reply opened with 480 to 550 ms of digital silence. Padded, the onset is 45 ms p50 at the live seed (110 ms at a second seed) with first byte and real-time factor unchanged. | `deploy/tts-qwen3-vc/`, `docs/results/674-voice-onset.md` |
| Dry cushion | When the pacer's model says the Pi has run dry, the next piece is held until what is in hand reaches the next chunk's arrival (`BRAIN_VOICE_DRY_CUSHION`). The interval to that arrival is measured: the slowest of the clause's last four gaps between chunks, bursts left out (a gap under half the arriving chunk's audio: `RECENT_GAPS`, `BURST_FRACTION`), else the previous clause's figure, else the chunk's own audio. A Pi still playing is never held from. Every clause's head is trimmed by the bed rule (`BRAIN_CLAUSE_TRIM_HEAD_ALL`). A first piece whose head the trim cut waits for the next engine chunk and goes with it, and an uncut first piece goes at once (`BRAIN_VOICE_TRIM_WAITS_NEXT`, `hold_for_next`; with that off, `BRAIN_VOICE_CUSHION_FIRST_CHUNK`'s estimate holds the first piece). On the first 11 replies in-clause dries fell from 0.92 a reply to none (694). | `brain/src/brain/gateway_voice/cushion.py`, `tts.py` |
| Speculative start | 0.128 s into a pause (four VAD windows) the turn is assembled and submitted to Tier A on the transcript so far, at the turn's own priority. At the commit it is adopted when the inputs that shape the reply are unchanged (final text, directive, speaker label, recall result, late tail, invited reads, trigger, read-only); lines that differ only by elapsed time (`speculation.VOLATILE`: the clock, ages in seconds) are kept as the pause had them, and the pause's prompt is recorded as the turn's. The speaker label is predicted at the pause from the named face in view. Otherwise it is aborted (changed final, more speech, a refused turn). No tool runs before adoption. With scripted live volatility the bench adopts 20 of 20, submit to first delta 1,121 ms against 2,244 ms. Since 799 put warm memory in the first request's tail no speculation with memory was kept; the pause now makes the commit's own memory lookup on his words so far and rides its result, and the commit reuses it when his words are unchanged (901, 910). A kept speculation reached first token in 358 and 781 ms against about 1,300 discarded; a turn whose words the second listen changed is always fresh. Live it was adopted on 44 of his 57 turns read on 2026-11-29: end of speech to first delta 1,024 ms adopted, 1,779 ms otherwise ([docs/CURRENT.md](docs/CURRENT.md)). | `brain/src/brain/turn/engine.py` (`RunEngine.speculate`), `BRAIN_VOICE_SPECULATE` |
| The second model yields to the voice | Tier B and the voice share gx10-2's GPU. With a Tier B call in flight the voice's first byte was p50 892 ms against 587 ms, and the after-reply check held clause 1 at 0.72 times real time. A `late_context` judgement or an ambient Tier B call still running at clause 0's voice request is aborted and re-issued once: the judgement at clause 0's last chunk (`BRAIN_VOICE_YIELD_TO_LAST_CHUNK`, bound 8 s: `YIELD_LAST_MAX_S`), an ambient call at the voice's first byte. `exchange_done` consumers start at the reply's last voice chunk. | `brain/src/brain/gateway_voice/tier_b_yield.py`, `BRAIN_VOICE_TIER_B_YIELD` |
| The voice's static cache | The voice unit runs `--max-seq-len 1024`. The talker attends over the whole static buffer on every step, so a step takes 42.2 ms against 51.3 ms at 4,096, with byte-identical audio (704). A text segment is capped at 768 characters. | `deploy/gx10-2/tts-qwen3-vc.service` |
| Early lookups | At commit, one Tier B call judges whether the turn wants a web or memory search and starts it beside the reply; the reply does not wait for it. A web result that lands mid-reply is folded in at a sentence boundary. A memory result waits for his next turn. | `brain/src/brain/turn/late_context.py` |
| Nothing slow on a hot path | Perception's tick runs detector models only and calls no language model. Store reads run on worker threads over read-only WAL connections (none on the loop between his commit and the Tier A request; the eight read connections warmed at boot; 793), and a watch logs any hold of the event loop of 200 ms or more, naming the read; at 1 s a watchdog thread writes every thread's stack once (796). The vector arithmetic of the ticks runs on threads (796, 798); a turn's row writes go through one ordered writer thread and `/health` is read off the loop (798b). The hold lines name the frames that held the loop (885). The agenda's grounds are read once for the whole agenda and off the loop (906; as first built they froze it for 143 s on 2026-12-08), the warm's build, the subconscious pass's reads and the last on-loop agenda loads moved to workers (905, 908), and the store's per-thread record of rows set is released at the next write (885c: holds went from 210 to 560 an hour after two hours of uptime to about 12, and memory growth from 278 MiB an hour to about 50 with `MALLOC_ARENA_MAX=2`). A call cancelled by his turn gives its connection back; both tiers' pools are on `/health` (891). | `perception/src/perception/tick.py`, `brain/src/brain/loop_watch.py` |

| Measured | Value | Source |
|---|---|---|
| First text (TTFT) on his voice turns | mean 812 ms over 191 turns; prompt 23,286 tokens, 22,734 of them cached | [turn-latency-invariants](docs/rules/turn-latency-invariants.md), invariant 17 (2026-10-14) |
| First token to first audible sound | median 914 ms, p95 1,261 ms over 9 turns: first clause 115 ms, TTS first byte 587 ms, playout on the Pi 104 ms | same, invariant 20 (2026-10-29) |
| Console text to audible voice | 2.1 s on three filmed turns (marks within 0.05 s of a phone video, 2026-11-28): first clause cut 0.2 to 0.9 s after the first delta, TTS first byte 0.58 to 0.94 s, playout 0.1 s, clip 0's leading near-silence 0.07 to 1.2 s. From the end of his speech: final 0.56 s, submit 0.70 s, first delta 1.4 to 1.7 s, voice 3.7 to 3.8 s. The socket attaches about 8 ms after the first delta (663's pre-synthesis is adopted on about 1 turn in 5). | read-only join of `turn_marks`, `tts_trace`, `decode_pacing`; `bench/291/legs.py` (decisions 262, 270) |
| First text to audible voice on live replies | median 985 ms over 16 replies (2026-11-28) and 1,173 ms over 99 (2026-11-29). Over the 11 replies after 694: 975 ms, with end of his speech to first text 1,096 ms and no in-clause dry (0.92 a reply before) | `turn_marks`: `first_audible` minus `first_delta`, `first_delta` minus the speech end; `tts_trace` for the dries ([docs/CURRENT.md](docs/CURRENT.md)) |
| Engine prefill and decode | 237.9 ms + 0.4715 ms per uncached token; 25.5 tokens/s; a healthy warm request is 17 uncached tokens in 220 to 460 ms | turn-latency-invariants, baseline (2026-09-23 engine) |
| Tier A on his turns, 2026-12-08 | decode 23.3 tokens/s p50 (21.5 to 26.3) on 768 replies; prompt read about 1,800 tokens/s; request to first word p50 859 ms, p90 1,676 ms (floor 276 ms, the rest prefill of a tail of about 770 tokens); cached head 28,800 tokens | `bench/899/`, gateway rows |
| End of his speech to first sound, by day | p50 2.0 to 2.9 s over 2026-12-02 to 12-07, 3.5 s on 12-08 (the second-listen swap adds about 136 ms) | `turn_marks.speech_end_to_first_heard_ms` |
| Engine prefix cache | 508 blocks of 1,600 tokens in one pool shared by 1 attention and 3 Mamba cache groups (`mamba_cache_mode=align`, dense retention), so about 203k tokens are reusable against a headline of 770k; his 30k prefix is about 76 blocks; a warm of a held prefix is 17 uncached tokens, p50 256 ms (n=10,790) | the engine's boot log, `/metrics` and `vllm/v1/core` read from its image (2026-11-27; decision 264) |
| STT final after `commit` | about 41 ms | turn-latency-invariants, invariant 11 |
| Second listen | Cohere Transcribe 2.0 live: p50 141 ms, p95 363 ms (Parakeet v2 was 17 / 37) | `turn_marks`, 2026-12-08 |
| Query embedding | about 5.8 ms p50 | [deploy/models.md](deploy/models.md), row 6 |
| First sentence using a web result | 5.6 s after submit with the fold, 10.6 s without (text bench, no voice) | [results 645](docs/results/645-late-context.md) |

The legs were measured on different days and engine states. The only whole-chain figure in turn-latency-invariants (end of speech to first audio, 2.71 s) belongs to an earlier engine.

Detail: [docs/rules/turn-latency-invariants.md](docs/rules/turn-latency-invariants.md), [the late-lookup design](docs/architecture/late-context-design-draft.md), [4. The inner life](docs/architecture/personality.md#4-the-inner-life-what-runs-between-turns) (the hold).

## Perception

Perception turns the camera into a few store rows that the other systems read: who is in view, which objects, scene events and the room's activity (`perception/src/perception/`). Its per-frame tick runs detector models only.

- **The tick** (`tick.py`): pull a JPEG from the body, detect faces (`detect_faces.py`), embed (`embed_faces.py`), track (`track.py`), detect objects (`detect_objects.py`), write `room_now` (`room.py`).
- **Identity** has three rungs: `tr:` a track, `anon:` a known stranger, `id:` a named person. A face is named at cosine 0.4 or better against the mean of its top 3 gallery matches (`gallery.py`). Strangers are keyed on embeddings, never on track ids (`persons.py`). A dark camera is reported as "cannot see", which is kept distinct from an empty room.
- **Scene events** (`sev.py`): an ego-compensated motion trigger captures a short clip and Tier A describes it.
- **The gist** (`gist.py`) names the activity once a minute from a closed vocabulary. The clip description and the gist both stop when he starts to speak. A gist cut short by a voice that turns out to be overheard is made again at once, so room talk does not starve the reading (897).
- **Gaze targets** are computed in perception, where the pixels are (`gaze.py`), and relayed to the body by the brain.
- There is no voice recognition. A spoken line is tied to a face only when exactly one attentive person is in view.

Detail: [2.1 The room model](docs/architecture/personality.md#s2-1), [2.2 The temporal stream](docs/architecture/personality.md#s2-2), [2.4 Expectation](docs/architecture/personality.md#s2-4), [docs/rules/perception.md](docs/rules/perception.md).

## The social layer and the one decider

One decider chooses whether the robot acts on its own. It acts at a moment a person made, with the smallest act that serves, and the choice is arithmetic with no model call. Costs and weights are under [How it reaches speech](#how-it-reaches-speech).

- **The social scene** (`brain/src/brain/social/scene.py`) is a state: who is here, who is attending, whether a conversation is open. It writes **openings** as rows: a held look, a pause, an arrival.
- **A conversation opens** on the robot's name, an arrival, or his reply after the robot spoke to him. It closes after 30 s out of view, an unanswered line, the mute or "be quiet". It also closes on doubt, and the reply may close it itself ([One spoken turn](#one-spoken-turn)).
- **The agenda** (`mind/src/mind/agenda.py`) is the one list of things to bring up. Every faculty writes to it and none of them speaks.
  - An item grounded only in the talk in progress is not told in that talk, an item bound to a turn of his closes at the robot's next spoken reply, and an item that points at something it does not carry is not told (`mind/src/mind/talk_items.py`, 887).
- **Overheard talk** weighs against speaking first: the seconds of speech not addressed to it since he arrived, halved each `social.overheard_half_life_s` (60 s), is a damper on a line the robot would start and a second ground, beside the camera's, for opening with a short check or staying silent (`brain/src/brain/social/overheard_talk.py`, 898, decision 381).
- **The decision** (`mind/src/mind/gate.py`, `brain/src/brain/social/moment.py`) is one comparison: act if `drive x (1 + gain) x welcome` exceeds `cost(rung) x availability x (1 - welcome)`.
- **The ladder** of acts: a glance, the antennas, a small sound, a show of emotion, one remark, a question. A language model is asked for words only at the top rungs, and may decline (`brain/src/brain/social/l4.py`). Its answer opens with its choice on a line of its own (`SAY:`, `STAY_SILENT`, `INSTEAD:`, `FIRST:`); an answer with no choice is never spoken and never asked again, so prose about staying silent cannot be retried into speech (897).
- Repetition is priced: each act raises the floor for the next of its kind, and the raise halves with time, faster once he takes it up. There are no caps.
- **Welcome**, the chance a person receives an act well, is learned per person each night (`mind/src/mind/receptivity.py`).
- **How lively the talk is** (`mind/src/mind/engagement.py`, `state.mind.engagement`) is one level from 0 to 1 per speaker, made from his turns alone with no model call. A turn with content raises it, more when it comes quickly (up to x1.5, `TEMPO_QUICK`), when he starts it unprompted (x1.5, `UNPROMPTED`) or when it follows other rises within the minute. An acknowledgement or a command leaves it. A miss takes 0.6 of it and a second in a row returns it to 0 (`MISS_SHARE`). "Not now", a barge-in, the mute and rest zero it. Each line the robot volunteers spends 0.25 of it (`SPEND_SHARE`), and quiet halves it every 180 s (`HALF_LIFE_S`). On a spoken rung the robot starts, the gate multiplies the floor by 1 - 0.5 x level and his-turn damper by 1 - level (`bar_factor`, `his_turn_factor`); an obligation and a follow-up are untouched. While the level is raised, the pause after its reply is a full occasion once per turn of his, and a topic raised there is turned to the way a person would, without announcing the change, and writes its decision row (`social.topic_turn`) (`moment.py: LULL_KEY`, `engagement.lull_open`; 723).
- **Following the talk** (`brain/src/brain/social/thread_note.py`, `react.py`, `brain/src/brain/turn/late_context.py`; 750, 751, 755, 756): a note of where the talk is (`state.social.thread`: what it is on, two cited open items, the next move) is written at each utterance and read by the reply as one slot. While he speaks, a slim Tier B pass on a stable partial starts his turn's lookups and may name one wordless movement, performed through the one decider. Tier B runs while the voice synthesises (`voice.tier_b`: `share`, or `hold`; 749).
- **A follow-up after a reply** (`brain/src/brain/turn/afterthought.py`): one Tier B check at the reply's last voice chunk answers `none`, `correction`, `addition`, `question` or `undone_act` (the reply claimed an act that no tool call made). A correction is worth 11.0 and an addition 9.0 (`VALUE_BY_KIND`); each becomes an agenda item of origin `afterthought` with a 60 s shelf, priced by the decider. A question is recorded and never spoken (`LIVE_KINDS`).
  - The offer is made on the exchange's own state (`exchange_closed`), and an addition that restates his turn is dropped (`restates_him`).
  - A correction is offered as soon as the check answers, so its words are ready when the reply's audio ends. An addition waits for that audio, and its floor rises 2.7 for each second the reply ran past 11.6 s (`REPLY_SLOPE`, `REPLY_MEDIAN_S`).
  - A refusal names the door that shut: `his_turn`, or the robot's own `speaking` (`brain/src/brain/social/submit.py`).
  - Under a mute, only a correction of the reply just spoken skips the mute and post-unmute dampers (`moment.py: corrects_its_own_reply`).
  - Every offer leaves rows: `social.afterthought` for each occasion that weighed it and `afterthought.settled` when it ends.
  - Landed and unproven (693, 693b, 693c): no addition has been heard yet, and the mute exemption has had no first instance.
- **The decision engine** answers one live question: is that sentence telling the robot to be quiet (`brain/src/brain/decision/`).

Detail: [2.3 The social scene](docs/architecture/personality.md#s2-3), [3.4 Motives and the agenda](docs/architecture/personality.md#s3-4), [3.5 The moment](docs/architecture/personality.md#s3-5), [3.6 Deliberation and expression](docs/architecture/personality.md#s3-6), [3.7 The decision engine](docs/architecture/personality.md#s3-7), [3.8 Learning](docs/architecture/personality.md#s3-8).

## The mind between turns

When nobody is talking to it the robot keeps working: it notices, thinks, looks things up and builds wants. All of it writes rows. Anything it wants said goes on the agenda, and no faculty here speaks or moves the body.

- The work is of three kinds: the subconscious (one quick thought per change in the room), the inner voice (a longer pass with tools) and the reflective faculties (patterns, wishes, replays, standing concerns).
- **Wants** are ledgers in the store: goals (`mind/src/mind/goals.py`), curiosities and interests (`curiosity.py`, `interests.py`), intentions, reminders and timers (`intentions.py`), rituals (`rituals.py`).
- His voice outranks all of it. From the moment a reply to him is certain until its last audio, deferrable work does not start, and work in flight is aborted, writes nothing, stays due and runs again afterwards (`brain/src/brain/gateway/deferrable.py`).
- Every row written here carries a reflective source (`mind/src/mind/common.py: REFLECTIVE_SOURCES`), so the nightly work never reads a thought as something that happened.

```mermaid
flowchart TD
    change["A change: scene event, arrival, overheard words, a track"] --> sub["Subconscious: one quick Tier B thought"]
    sub -->|"worth thinking over"| urge(["The want to think: a mull candidate"])
    quiet["Boredom builds"] & held["A goal, question or interest it holds"] --> urge
    urge -->|"granted by the decider"| mull["Inner-voice pass: Tier A with tools, deferrable"]
    mull --> notes["Mood, notes, facts with a source"] & items["A question, a finding, an idea"]
    reflect["Reflective faculties: Tier B"] --> items
    items --> agenda["The agenda"] --> decider{"The one decider, at each opening"}
    sub -->|"a notice"| decider
    decider --> say["One remark or question, worded by Tier A"] & gesture["A glance, the antennas, a sound"] & later["Not now: the want keeps building"]
```

Thinking is itself a want that the same decider grants, so the robot does not think while it is asleep or while he is talking to it.

### The inner voice

The inner voice (the inner life in the code, `brain/src/brain/mind_loop/inner_life.py`) is one Tier A model turn on a hidden session, started when the gate affords a `mull`. The model reads with tools and writes only lines of a small grammar; the brain parses those lines and applies them.

**What triggers a pass.** The want to think is one `mull` candidate (`brain/src/brain/social/rows.py: RUNG_MULL = 6`), priced by the same gate as speech. A 60 s tick (`POLL_S = 60`) reads rows and arms events; the tick itself starts no pass.

| Term in the mull's value | Worth | Source |
|---|---|---|
| The stimulation need (boredom), 0 to 1 | x 16.0 | `mind/src/mind/drives.py: VALUE_PER_RESTLESS = 16.0` |
| Each armed event not yet thought about | + 8.0 | `drives.py: VALUE_PER_EVENT = 8.0` |
| Each held want: a focus goal with no step, a goal step that is due, an interest with an open question under it, a new goal wanted today | + 12.0; a want a mull just worked recovers over 1,800 s | `inner_life.py: VALUE_PER_HELD = 12.0`, `HELD_RECOVER_S = 1800.0` |
| The cost it must clear | 11.0 | `brain/src/brain/social/moment.py: RUNG_COST` |

- **Armed events**, in priority order (`inner_life.py: TRIGGERS`): a conversation ended, an arrival, a scene event of strong novelty, an expectation unmet, a `mull` thought from the subconscious, a briefing arriving, quiet.
- **Dampers** are the gate's own: his turn, 22.0 fading linearly to nothing over 120 s, counted from his live-session turns only (`moment.py: W_HIS_TURN`, `HIS_TURN_FADE_S`, `Gate._his_turn_since`); the mute, 10.0 while it stands, then halving every 120 s from the unmute and 0 from his first live-session turn after it (`POST_UNMUTE_DAMPER`, `POST_UNMUTE_HL_S`); a run in flight or the robot speaking, 20.0 (`mind/src/mind/gate.py: W_CONVERSING`); "be quiet", 26.0 halving every 600 s (`gate.py: W_TOLD_SILENT`, `TOLD_SILENT_HL_S`). Resting refuses the mull outright (`moment.py: Gate._refuse`).
- A mull intrudes on nobody, so on a tick with no opening it is put to the gate by itself (`moment.py: MULL_OCCASION_PREFIX`).
- Passes are neither counted nor spaced: there is no passes-per-hour, minimum gap or daily cap. A pass that ran discharges the need (`mind/src/mind/mood.py: discharge_engagement`). A refused, aborted or timed-out pass discharges nothing (`inner_life.py: DISCHARGING_STATES = ("FINAL", "SILENT")`).
- An afforded mull works on the first of these that applies (`InnerLife._mull`): a goal whose step is due, then the armed event of highest priority, then a topic still short of the work needed to raise it, then a quiet pass.

```mermaid
flowchart TD
    rows["Rows: conversation ended, arrival, scene event, subconscious mull, briefing"] -->|"60 s tick reads and arms"| cursor[("state mind.inner_life: armed events")]
    need["Stimulation need x 16"] & cursor & wants["Held wants: 12 each"] --> cand(["mull candidate: rung 6, cost 11"])
    cand --> gate{"The one gate: dampers, rest, his turn"}
    gate -->|"refused on cost"| bank["Pressure banks, asked again next tick"] --> cand
    gate -->|"afforded"| pick{"What to work"}
    pick -->|"a goal step is due"| gstep["Step faculty: Tier B"]
    pick -->|"an armed event, a topic, or quiet"| ipass["Pass on session reachy-iv: Tier A, read-only tools"]
    gstep -->|"a web step"| ipass
    ipass -->|"a reply to him becomes certain"| abort["Aborted: nothing applied, submitted again after the reply"] --> ipass
    ipass --> parse["Parser: one effect per line, each checked against its vocabulary"]
    parse --> moodrow[("Mood episode")] & moments[("Moments")] & cur[("Curiosity rows and findings")] & topic[("Topic work, later the agenda")] & thought[("last_thought: shown once in his next turn")]
    parse --> ledger[("Ledger: mind.inner_life and mind.inner_life.mull")]
    ipass -->|"FINAL or SILENT"| discharge["Need discharged: last_engaged_at moves to now"]
```

**What a pass is shown.**

- His sealed prefix and the full tool list, byte-identical to a reply's, so the pass reuses the engine's cached blocks.
- Its own history on the hidden session `reachy-iv` (`brain/src/brain/mind_loop/deliver.py: PROPOSER_SESSION`), whose rows never carry his words. An earlier `IDEA` line is shown there only when the words it is named by are a sentence (`brain/src/brain/context/history.py: idea_examples`).
- One observation that opens with `[inner life; private; nobody is here to answer]` (`PRIVATE_TAG`), then the frame with the grammar, restated as the last sentence (`FRAME_CLOSE`).
- By trigger (`InnerLife._frame_for`): the turns of the conversation that just ended, his spoken words marked `(machine-heard)` (`mind/src/mind/common.py: MACHINE_HEARD`), and up to 12 open questions about him (`QUESTIONS_SHOWN = 12`); what it expected and did not get; the scene event; a topic to work.
- When its want to look clears the pressure earlier looks left: one `What you see now:` description of a camera frame, made by Tier B (`EYES_TIER = "b"`, `EYES_W = 2.0`, `EYES_HL_S = 1800.0`).
- What not to repeat: subjects already raised with him, questions he has answered, and what its last six mulls of the past six hours left (`MULL_RECENT_N = 6`, `MULL_RECENT_S`).

**Which model.** Tier A, through the same `RunEngine` as a reply (`brain/src/brain/app.py`, `turn/engine.py`), at wire priority 2 (`brain/src/brain/gateway/gateway.py: INNER_LIFE_WIRE_PRIORITY`), behind the prefix warm at 1 and his turn at 0. The camera look inside a pass and the goal-step judgement beside it are Tier B.

**Tools.** The pass is offered the full tool list, because a shorter list would be a second prompt prefix. Tools are refused at the point where they would run (`brain/src/brain/tools/registry.py: refused_on_own_turn`).

| | Tools |
|---|---|
| Run | Every tool marked read-only: `recall_memory`, `on_my_mind`, `camera`, `web_search`, `web_fetch`, the briefing, the Roon and Home Assistant reads |
| Run by exception | `note_curiosity` and `remember_fact` (`registry.py: INNER_LIFE_WRITES`); such a fact is stored as `standing: thought`, provenance `inferred`, whatever the model wrote |
| Refused | Everything else: `forget_fact`, `mark_moment`, `intend`, `task`, `enrol_face`, `deep_think`, `rest`, playing music, any Home Assistant change |

The pass is told in one line which tools will be refused (`READ_ONLY_TURN_LINE`). A refusal is a `tool_calls` row counted `refused_read_only`, and the executor is never invoked.

**What it may produce** (`inner_life.py: frame`, applied by `apply_effects`):

| Line | Becomes | Guard |
|---|---|---|
| `FEEL <tag> <0-1>` | An emotion episode on the mood row, source `inner_life` | The tag must be one of `mood.EMOTION_TAGS` |
| `NOTE`, `REFLECT`, `REMEMBER` | A moment tagged `inner_life`, `inner_life_reflect` or `inner_life_remember` | Clipped at 500 or 1,000 characters |
| `WONDER <question>` | A curiosity; "when X, do Y" becomes an intention instead | A near duplicate re-arms the open one; a question he has answered is refused |
| `IDEA <one sentence it could say to him> \| <moment>` | Work on a topic named by the words before the bar (`idea_parts`), which reaches the agenda once worked twice | The moment must be one of `agenda.RAISE_MOMENTS`, else `any`; no subject, dropped |
| `DETAIL <curiosity> \| <found> \| <source>` | A finding on a question that stays open | No source, discarded |
| `SELF <sentence> \| <rows>` | An observation in the self-ledger (`mind/src/mind/selfhood.py`), never the soul itself | Refused when it names a fact or a thing; stands only on lived rows on distinct days |
| `RESOLVE <curiosity> \| <source>` | The question closed, with provenance | The source must be a URL, `turn <id>` of his, `tool <id>` or `view:<id>` that exists (`resolve_source`) |
| `REACT <line>` | On a scene pass only: one agenda item of origin `reaction`, kept 120 s | One per pass |
| `THOUGHT <sentence>` | `last_thought`, shown once in his next turn under `## A thought of its own (not said aloud)` if under 7,200 s old | 160 characters (`deliver.py: THOUGHT_MAX_CHARS`, `brain/src/brain/context/blocks.py: THOUGHT_MAX_AGE_S`) |

**Bounds.**

- **Tool loop:** 16 iterations (`brain/src/brain/turn/engine.py: MAX_PASS_TOOL_ITERATIONS = 16`) against a voice turn's 8 (`MAX_TOOL_ITERATIONS = 8`). At the bound the pass is told no lookup is possible and concludes from what it holds.
- **Deadline:** 600 s when the room is quiet (`inner_life.py: PASS_TIMEOUT_RESEARCH_S`, derived from the 16 iterations and the search pacing), else 120 s (`PASS_TIMEOUT_S = 120.0`) with a frame that asks for few lookups. Quiet means no run in flight, nothing being spoken, no speech onset and his last turn at least 120 s old (`research_budget`).
- **Output:** 1,024 tokens for a pass (`engine.py: PASS_MAX_TOKENS = 1024`); a voice turn keeps the reply bound of 512 (`DEFAULT_MAX_TOKENS = 512`, `BRAIN_MAX_TOKENS`). The frame names the bound (`inner_life.py: room_line`). A request that ends on the bound gets one closing step of 160 tokens with no tools, in which the pass writes its kept lines whole (`RunEngine._close_pass`, `PASS_CLOSING_TOKENS`). A closing step that is cut in turn loses the line it ended inside before anything is parsed (`deliver.py: cut_line`), so a half-written question creates nothing.
- **Repeats:** a note, reflection, memory, question or idea that overlaps what a recent mull left by 0.8 or more is not applied (`MULL_REPEAT_OVERLAP = 0.8`).
- **A reply in place of a thought:** a pass that wrote a greeting or an answer is kept, marked `spoke_instead`, applies nothing and is left out of the next pass's history.

**How his voice cancels it.** The pass's engine requests run in a deferrable scope (`deferrable.deferrable("inner_life pass", nested=True)`). A reply becoming certain aborts the request in flight, and the pass's web reads with it (`brain/src/brain/tools/web.py: deferrable_read`). An aborted pass leaves nothing behind: nothing it wrote is applied, nothing is discharged and no row is written. It is submitted again when the reply's last audio has played.

**What can reach him.** The grammar has no line that speaks, moves the head or calls a tool that acts. `IDEA` and `REACT` are the only lines that can reach him, and both go through the agenda, where the one decider chooses whether and when.

Detail: [4. The inner life](docs/architecture/personality.md#4-the-inner-life-what-runs-between-turns), [4.1 Mulling](docs/architecture/personality.md#s4-1), [4.5 The eyes of the inner life](docs/architecture/personality.md#s4-5), [8. The firewalls](docs/architecture/personality.md#8-the-firewalls-keeping-emergence-honest).

### The subconscious and the other reflective faculties

The subconscious writes one short thought when something in the room changes; the other faculties run after an exchange, on their own pressure or when asked. Each is one small call with a JSON schema, or no call at all, and each is tagged so its output is never read as lived fact.

| Faculty | What it is for | What starts it | Model | What it writes |
|---|---|---|---|---|
| **Subconscious** (`mind_loop/subconscious.py`, `prompts/subconscious.md`) | One thought of at most 14 words (`THOUGHT_WORDS`) about what just changed | Rows, with no tick: a scene event, an activity change, a held look, someone arriving or leaving, his turn, overheard speech, a track, a new object, a rhythm deviation, a body beat, a pass or a conversation ending. One pass at a time takes the 5 most salient (`TAKE = 5`) | Tier B, 3 s (`DEADLINE_S = 3.0`) | A `subconscious.thought` ledger row; then by kind: `feel` a mood episode, `wonder` a fleeting curiosity, `mull` arms the inner voice, `notice` and `connect` attention for the gate, `nothing` only habituation |
| **Exchange appraisal** (`mind_loop/exchange_appraisal.py`) | How the exchange landed on the robot | The reply's last token | Tier B, 6 s, 80 tokens | A push on the mood's fast layer with its cause; a `mood.exchange` row |
| **Answer judgement** (`mind_loop/curiosity_answers.py`) | Whether his words answered an open question | The reply's last token: shown the rows the robot's line before his turn asked (booked in `mind/voiced.py`, a question with no row minted from the line) and the open questions nearest his words in meaning | Tier B, 8 s | The question and its duplicates resolved, his words kept as a fact; a `curiosity.answered` row naming what it was shown |
| **Loom** (`mind/src/mind/loom.py`) | Realisations about patterns in the lived record | Its own pressure, 900 s | Tier B, 220 tokens | A reflective curiosity `curiosity.loom-*` (kept 5 days), or work joined to a live topic |
| **Reverie** (`mind/src/mind/reverie.py`) | Imagined futures and wishes | Its own pressure, 1,500 s | Tier B | `curiosity.reverie-*` (kept 2 days), or work on a topic |
| **Replay** (`mind/src/mind/replay.py`) | A better way a recent exchange could have gone | Its own pressure, 600 s | Tier B, 160 tokens | A prior in `mind.replay`, armed at its second sighting; a mood residue of 0.15 of what was felt (`RESIDUE_GAIN`); no question |
| **Preoccupation** (`mind/src/mind/preoccupation.py`) | A standing concern that stays on its mind | Its own pressure, 1,800 s | Tier B, 200 tokens | `mind.preoccupation` (strength halves in a day, let go under 0.25 or after 7 stale days); arms `curiosity.preoccupation-*` |
| **Belief** (`mind/src/mind/belief.py`) | WHEN-situation THEN-outcome beliefs, held from a first confirmation and weakened only by a tested miss (713) | Its own pressure, 900 s | None | `mind.belief` `beliefs`; one Self block line while a belief's situation is present; a broken confident belief is a `belief.broken` row the subconscious reads |
| **Prediction** (`mind/src/mind/predict.py`) | RETIRED 2026-12-02 (739): its forecasts scored no better than the usual day and nothing read them | No pass | No call | `mind.predict` rows and state are kept; the console page says retired |
| **Deliberation** (`mind/src/mind/say.py`, `mind_loop/say.py`) | What, if anything, it wants to say to the known person here | Asked when a known person is present or arriving and no conversation is open; pressure 1,800 s | Tier B, 360 tokens | Nothing, or one agenda item of origin `deliberation`; a `mind.say` row |
| **Relief** (`mind/src/mind/relief.py`) | What would relieve restlessness | Asked by the activity picker when restlessness reaches past watching; pressure 600 s | Tier B, 480 tokens | One `mind.relief` row; `make`, `research`, `curiosity` and `remember` each mint a goal with a plan of 2 to 4 steps |

- Each faculty is paced by pressure. Its last pass leaves 2.0 (`mind/src/mind/residents.py: FACULTY_W`), which halves every interval in the table (each module's `REFRACTORY_S`), and the next pass runs when its want clears what is left. The jobs live in `brain/src/brain/mind_loop/reflective.py`, and the hold is checked on the line before each model call.
- Habituation keeps the subconscious from chattering. Each empty pass about one kind of change raises that kind's bar by 0.1, up to 1.0 (`HABIT_STEP`, `HABIT_MAX`), and a thought of strength 5 or more resets it. A sight already put to a pass during this visit starts nothing. A thought that overlaps one of the last 600 s by half is filed (`DUP_WINDOW_S`, `DUP_OVERLAP`); a filed `feel` refreshes its episode and pushes nothing (`mind/src/mind/mood.py: refresh_episode`). A thought at 0.78 in meaning to one still held reinforces it and is no new thought, the hold halving every 1,800 s (753, `REPEAT_BAR`, `REPEAT_HALF_LIFE_S`). With nobody present there is no pass.
- A `feel` thought's mood cause is keyed on what the thought is about, `<who>:<act>`, the act being its first 4 content words (`subconscious.py: feel_cause`, `ACT_WORDS`). The same thing seen again in other words meets its own live trace (`same_thing`), so momentum builds per thing seen (703 B).
- Its prompt holds the reading of him to his words (`prompts/subconscious.md`, rule 8): an answer is never "ignoring", a change of subject after minutes is no refusal, and an attitude needs his words to support it. An overheard row that is a piece of his own turn, within 30 s of it, is not shown beside that turn (`SAME_UTTERANCE_S`).
- The subconscious is paused from his speech onset until the reply has finished playing. It reads the robot's own lines from the saved reply, never from the microphone.
- Overheard speech may only make it feel, wonder or mull (`OVERHEARD_KINDS`). An unidentified person alone may only make it feel (`STRANGER_KINDS`).
- The strongest recent thought made in the last 600 s (`NOTICED_MAX_AGE_S`) is added to his next turn as one `Just noticed` line, unless it is the camera's passing moment about his body or posture or a sighting he has corrected (720), and is spent once a reply has carried it (`brain/src/brain/context/blocks.py: pick_noticed`). The camera's other lines ride the same way: a scene event only when confirmed or scored 0.6 or more, each under one caution that it is the camera's account (`brain/src/brain/context/sighting.py`). The line names its source: his words, the camera's account, words it overheard, or its own thought (`NOTICED_SOURCE_PREFIX`), so a thing the camera reported is held as seen. A `notice` of strength 7 or more, or any `connect`, opens the gate at once (`mind/src/mind/attention.py: OPENING_STRENGTH = 7.0`).
- Loom, reverie and preoccupation answer two things in one call: the realisation, kept as a thought, and separately one line to him of at most 14 words about him and his world, or `NONE` (`mind/src/mind/residents.py: TO_HIM_LINE`, `TO_HIM_WORDS`). Only that line mints the question that can reach the agenda. Each realisation says what it is about (him, the world, itself, its machinery), and one about its machinery, which includes its own hearing, seeing and remembering, is kept as a row and never armed (740). The line may be in the first person; one that speaks of him in the third person or as "the user", recounts an exchange or asks about its own error is refused (`to_him_line`). Their beats are shown by who spoke, with his spoken words marked `(machine-heard)` (`render_beats`).
- A reflection must cite a row from outside the inner life. A loom, reverie or preoccupation question whose cited rows are all the inner life's own is not written, and the pass leaves one `curiosity.refused` row.
- **Running but inert today:** belief's graduation bar is high enough that nothing graduates. Replay reads the newest turns from its cursor (738: until 2026-12-02 it had read the oldest 200 and never ran). Prediction is retired (739). A scene interpretation (`brain/src/brain/social/l4.py: interpret`, Tier B) is recorded and read by no decision. The subconscious is off by default in code (`ENABLED_DEFAULT = False`) and switched on by `BRAIN_MIND_SUBCONSCIOUS` in the robot's environment.

Detail: [4.3 The reflective faculties](docs/architecture/personality.md#s4-3), [4.5, the subconscious](docs/architecture/personality.md#s4-5), [2.4 Expectation](docs/architecture/personality.md#s2-4), [the subconscious design](docs/architecture/subconscious-design.md).

### Boredom

Boredom is the stimulation need: `restless` in `state.mind.drives`, a level from 0 to 1 (`mind/src/mind/drives.py: restless_level`). Time without engagement is its only input. Nothing fires at a threshold: a higher level makes a want easier to afford.

- The level is 0 until 75 minutes since `last_engaged_at` and 1.0 at 210 (`drives.py: RESTLESS_AFTER_MIN = 75.0`, `RESTLESS_FULL_MIN = 210.0`), recomputed every 600 s (`brain/src/brain/mind_loop/loop.py: DRIVES_S`). With `BRAIN_REST_CIRCADIAN` on, night minutes count for less on the rest scalar's night curve (`common.py: REST_CIRCADIAN_CURVE`).
- It makes three things more likely: the mull (a fully starved need is worth 16.0 against a cost of 11.0, so alone it clears at a level of 11.0 / 16.0, about 0.69); reading and music in the activity picker, each weighted 2.0 x the level (`brain/src/brain/mind_loop/activities.py: PRESSURES`); and a relief deliberation when that reach would win (`restless_reach`).
- In the mood, `mood.bored_frustration` runs two ramps on waking minutes: bored from 75 to 210, frustration from 210 to 420 (`mood.py: FRUST_FULL_MIN`). They pull the valence baseline down and arousal up (`mood.py: BORED_V_PULL, BORED_A_RISE = -0.10, 0.06` and `FRUST_V_PULL, FRUST_A_RISE = -0.18, 0.18`), and frustration raises an `angry` episode: a restless robot turns irritable and does not turn sad.
- It is relieved when a pass ran or an activity was done: either moves the anchor to now. An arrival, a departure, a track change, or any non-idle mood event in the last 1,500 s does the same (`mood.py: ENGAGE_FRESH_S`, `engaged_recently`). A goal's steps ease it by shares of 0.4 and its completion by 0.6 (`goals.py: STEP_RELIEF_TOTAL`, `COMPLETION_RELIEF`). Choosing nothing relieves nothing.
- Music the robot plays for itself is built and switched off on the robot, so the restless reach ends in a relief deliberation where it would otherwise end in a track.
- **Known gap:** the mood's two ramps are held at zero from 21:00 to 06:00 (`BORED_NIGHT_FROM, BORED_NIGHT_TO = 21, 6`) while the need follows the night curve, so at night the need can rise while the mood's boredom term is flat.

```mermaid
flowchart LR
    anchor[("state mind.mood: last_engaged_at")] --> ramp["Minutes since: 0 below 75, full at 210, night minutes count less"]
    ramp --> level(["restless, 0 to 1, in state mind.drives"])
    level -->|"x 16"| mullv["Value of the mull"]
    level -->|"x 2.0"| readp["Activity picker: reading"]
    level -->|"x 2.0"| reach["Activity picker: music, or a relief deliberation"]
    ramp -->|"waking minutes only"| boredm["Mood: bored, then frustrated from 210 to 420 min"]
    mullv -->|"a pass ran"| reset["Anchor moved to now"]
    readp & reach -->|"something was done"| reset
    events["An arrival, a departure, a track change, an exchange that moved it"] --> reset
    goalstep["A goal step: a share of 0.4, completion 0.6"] --> ease["Anchor moved part of the way"]
    reset & ease --> anchor
```

Detail: [5.2 Needs](docs/architecture/personality.md#s5-2), [4.4 Own activities](docs/architecture/personality.md#s4-4).

### Curiosity

A curiosity is one `state` row keyed `curiosity.<slug>`: a question, a route (`search`, `look`, `observe` or `asked`), a salience from 0 to 1 and its history (`mind/src/mind/curiosity.py`, row shape in `residents.py`). A topic is the same row with work attached (`mind/src/mind/topics.py`). Salience prices the question at the gate: it jumps when the question's trigger appears in the room and decays with time. A question closes on his answer, on sourced research or on neglect.

- A curiosity is minted by: the reply model's `note_curiosity` tool; the inner voice's `WONDER`; the subconscious's `wonder`; the moment, when an object label is new to the room (never held, under that name or any former or joined name of the thing, or not for 30 days: `residents.py: VIEW_FORGOTTEN_S`, `label_held_before`) or the activity changes; loom, reverie and preoccupation, each from its line to him; a topic page's missing line, asked as one question by the page's display name (`mind/src/mind/page_cards.py: display_name`); the nightly integrator, at most 3 a night (`curiosity.py: ADD_MAX = 3`).
- Four classes have separate rules, so a fleeting wondering cannot crowd out a standing question (`residents.py: BUDGET_NAMES`): durable, ephemeral, glance, reflective. A question is never archived by count; the numbers that remain say how many of each class the gate is offered per tick (8 durable: `DURABLE_OFFERED_PER_TICK`).
- Two guards at the mint (`curiosity.add`): a question close to an open one re-arms that one (`near_open`, `REARM_OVERLAP = 0.5`, a `curiosity.rearmed` row), and a question his stored answer already covers is refused (`curiosity.answered`).

**How its pressure grows and cools.** The gate prices a question at salience x 8.0 (`curiosity.py: VALUE_PER_SALIENCE`).

| What happens | Effect | Source |
|---|---|---|
| Minted | Salience 0.5 | `residents.py: ARM_SALIENCE` |
| Its trigger turns up: the object enters, the person is in the scene, the activity is under way | A `curiosity.opportunity` row, live for 900 s, and salience set to 0.95 (a console setting, `price.in_view_salience`, 740); two such promote an ephemeral question | `mind/src/mind/pursuit.py`, `candidates.py: SHELF_LIFE_S`, `curiosity.py: SPIKE_SALIENCE`, `PROMOTE_SPIKES` |
| Time passes while he could be asked | Halves every 5 days, or every 2,700 s if ephemeral, committed every 300 s | `residents.py: SALIENCE_HALFLIFE_D`, `EPHEMERAL_HALFLIFE_S`, `DECAY_EVERY_S` |
| He is away, the microphone is muted, or the robot is resting | Held as it stood; the held time is not counted toward dropping it | `curiosity.py: askable`, `age` |
| The robot acts on it or raises it | Effective salience x 0.5, recovering linearly over 24 h | `curiosity.py: DEFAULT_HABITUATION`, `HABITUATION_RECOVERY_S` |

- An opportunity runs the question's route (`pursuit.py`). `look` turns the head to the thing, followed by one inner-voice pass that must cite what it saw (`view:<id>`). `search` puts it in front of the research picker. `asked` becomes one agenda item of origin `curiosity`, the loudest only. A question about him with no route is asked of him; one resting only on overheard speech is asked as overheard, the line saying so (758). Nothing is matched while the robot is quiet or asleep.
- On the agenda a cold question for him starts at 5.0 times its consequence (1.0 on a ground he told it, 0.6 on a finding or a thought, 0.3 on the camera alone; console settings, `mind/src/mind/prices.py`, 740), and a topic, which reaches the agenda only after 2 pieces of work on distinct passes (`topics.py: DEFAULT_RAISE_MIN_WORK = 2`), at 3.0 plus 1.0 per piece up to 7.0 (`VALUE_BASE`, `VALUE_PER_WORK`, `VALUE_CAP`), times its recent yield: each pass is new or not against what the topic already holds, and passes that find nothing fade the value to a quarter, which one new finding restores (`mind/src/mind/recent_yield.py`, 712). Either is then scaled by its worth (`mind/src/mind/worth.py`, 711): a passing moment x0.6, halving every 12 h and let go at a day, except a moment of his body or posture (standing, a glance, a hand to the face), which is x0.5, halving every 10 minutes and let go at an hour, so it is raised only fresh and joined to something it holds (723); a finding about his body that only the camera saw is left out of a topic's words after an hour, and stays on the topic; one Tier B judgement of whether it joins what the robot holds, x0.8 to x1.2; and the kind's standing with him, x0.5 to x1.5, moved by his answers and brush-offs. A question only its eyes reported is asked as a check of what it saw. An agenda item of any origin (a notice, a reaction, a connect, a loom or reverie row, a topic, a page's question, a curiosity, a goal's finding) that rests on the camera alone, meaning it carries a ground of the camera's standing as `mind/src/mind/telling.py` reads them and none that bears on its own point (726b): his words or a sourced finding count against it only when they share a subject word with that point, and a thought only when it rests on such words, so his line about something else attached to a camera question leaves it the camera's (726c, `worth.camera_alone`), reaches speech in words only by one of two doors (726, `mind/src/mind/worth.py`, decided at `agenda.to_candidate`): the Tier B judgement of the item's own words names a held line that is not the camera's and shares a subject word with it (or a reaction made immediate by matching his turn), or the thing is unusual (a label new to the room, a person arriving, a notice nothing stored is like and a reaction above the detector's strong band weigh 1.0, a seen activity 1 over its sightings); a page's question is read by the line it armed, and a shut item keeps its look and antennas and holds no glance back. His denial of a question's premise closes it, counts as a brush-off for its kind and retires the page's gap line. A reply that opens with a question he has already answered this session is dropped before any audio and written once more (727, `brain/src/brain/turn/asked_again.py`), and drafts that were never heard are left out of the history. A moment of his body or posture (standing, a glance, a hand to the face) is x0.5, halving every 10 minutes and let go at an hour, so it is raised only fresh and joined to something the robot holds; a finding about his body that only the camera saw is left out of a topic's words after an hour and stays on the topic (723). Thinking the same thing again is counted as `rederived` and adds no work.

```mermaid
stateDiagram-v2
    state "Open, salience 0.5" as cOpen
    state "Opportunity live for 900 s, salience 0.95" as cOpp
    state "On the agenda" as cRaised
    state "Resolved, with its source" as cResolved
    state "Closed as not his to answer" as cNotHis
    state "Dropped, the row kept" as cDropped
    [*] --> cOpen: minted by a tool call, a WONDER line, the subconscious, a new object or a reflective faculty
    cOpen --> cOpen: a near duplicate re-arms it
    cOpen --> cOpp: its trigger is seen in the room
    cOpp --> cOpen: a look or a search adds a DETAIL
    cOpp --> cRaised: its route is to ask him
    cOpen --> cRaised: a topic worked twice
    cRaised --> cResolved: his answer
    cRaised --> cNotHis: a denial or a rebuff
    cRaised --> cOpen: no reply, value halved, its family cooled
    cOpen --> cResolved: his words in any exchange, or RESOLVE with a checkable source
    cOpen --> cDropped: untouched 3 h if fleeting, 30 days otherwise
    cResolved --> [*]
    cNotHis --> [*]
    cDropped --> [*]
```

**What closes it.**

| Closer | How it is decided | What is kept |
|---|---|---|
| His answer | One Tier B judgement after each exchange (`brain/src/brain/mind_loop/curiosity_answers.py`), shown his words, the reply, the robot's line before it, the rows that line asked first and the open questions nearest his words; a request of his ("tell me ...") answers nothing. A reply within 60 s of a spoken raise closes the named question only when the line asked it or, unjudged (room speech), as before (`mind/src/mind/cooling.py: ASKED_WINDOW_S`); an unspoken raise closes nothing | Resolved `via` `asked` with source `turn:<id>`; every open duplicate closes; his words become a `fact.*` row in his words; a `happy` episode at 0.2 and a nudge of (0.15, 0.05) (`curiosity.py: RESOLVE_EMOTE`, `RESOLVE_MOOD`) |
| A denial, a "what?", a rebuff, a challenge of what it said ("when did you ask that?", "nothing in the log") or "you already said that" | `cooling.declined`, read with the line by `cooling.reading` | The row is closed as not his to answer, with no fact stored (`curiosity.decline`, a `curiosity.not_his` row). It is never raised to him again, its family cools, every open item near the line in words or in meaning cools by the family weights (`agenda.cool_neighbours`), the answer judgement is not asked, and thoughts of that exchange on the subject are filed |
| Its own error, told | A raise confessing its own error that he heard to its end, or that he met with a bare assent (`cooling.reading`) | Closed as told, not answered, with no fact stored (`curiosity.told`, a `curiosity.told` row); its family cools. A question about its own error is never put to him (`pursuit.asked_rows`, `topics.agenda_items`), nor is such a finding quoted (`residents.note_for_key`) |
| Its own research | A `RESOLVE` whose source checks out | Resolved with provenance; it feeds an interest |
| A cut-off thought | The pass's closing step stopped on its token bound | The unfinished line is dropped before parsing; no question, note or finding is minted |
| Neglect | Fleeting and untouched 3 h; any untouched 30 days; a reflective one at its shelf; a glance at a known fixture (`residents.py: EPHEMERAL_ABANDON_S`, `DURABLE_ABANDON_S`) | A `curiosity.drop` row; the question stays in the store, closed |

**What stops it fixating.**

- An unanswered raise cools the topic. Its value is halved, to a floor of a quarter, and doubles back each day (`cooling.py: STEP = 0.5`, `FLOOR = 0.25`, `HALFLIFE_S`). The raise also weighs on the topic's family: 2, 4, 8, 16 then 32 by step, halving every 12 h. A topic he took up carries the full 32 (`mind/src/mind/agenda.py: COOL_WEIGHTS`, `FAMILY_HL_S`, `TAKEN_UP_W`).
- A subject the robot has spoken of costs more. Every line of the robot's on a subject adds 12.0 to anything else on it, halving every 4 h, or every 30 min once he takes it up; his challenge, denial or "you already said that" is not a take-up (`mind/src/mind/subject.py: W_SUBJECT`, `SUBJECT_HL_S`, `SUBJECT_ANSWERED_HL_S`). A subject is its words or its meaning: each spoken line and each open item's own line are embedded off the voice path (`brain/src/brain/mind_loop/said_meaning.py`), and a pair at 0.78 cosine or over is on one subject (`subject.MEANING_BAR`, from a labelled sample of the week's repeats). The price row and Speaking up say "said N min ago: <its line>".
- Inferences are marked. Wherever a question, a finding or an inferred fact is spoken, a raise included, it carries "my own thought, not his words" (`mind/src/mind/people.py: THOUGHT_MARK`, `residents.inferred_mark`).

**Interests** accumulate from questions and goals. Each is a charge per topic in `state.mind.interests`, raised by fixed increments of 0.1 to 0.2 for a worked topic, a sourced resolution, a finding, a subject his turns carried or music it chose (`mind/src/mind/interests.py: INCREMENTS`). A weak one halves every 4 days and a strong one, 0.5 or more, every 56 (`HALF_LIFE_D`, `CORE_AT`, `CORE_HALF_LIFE_D`). Under 0.05 it is faded in place. The top three appear in the Self block as one `Interests:` line.

Detail: [6.2 Curiosity](docs/architecture/personality.md#s6-2), [3.4 Motives and the agenda](docs/architecture/personality.md#s3-4), [6.1 Goals](docs/architecture/personality.md#s6-1).

### Research

The robot runs its own lookups for its goals and questions, about one goal step an hour, and files each finding with its sources as its own research.

- A lookup is started by a goal's own step, a curiosity whose route is `search`, or a restless choice to read. A goal's step is one thing the robot can do itself, `web`, `recall` or `watch` (`mind/src/mind/goals.py: OWN_KINDS`), chosen by the step faculty on Tier B (`STEP_TIER = "b"`, 45 s, 700 tokens).
- Steps are paced by one pressure over all goals together: the newest step leaves 2.0, halving every 3,600 s, so about a step an hour however many goals there are (`goals.py: STEP_W`, `SET_STEP_HL_S`). A goal whose step found nothing rests under its own pressure while another takes the turn.
- The reading pass is the inner voice on Tier A under its quiet-room budget: 16 tool iterations and 600 s. His voice at any point aborts the pass and its web read, and the step stays due.
- Searching (`brain/src/brain/tools/web.py`) has one route, `SEARCH_ROUTES = ("yahoo",)`, and Wikipedia by page name. Every request waits its host's gap, 6 s for yahoo and 2 s for Wikipedia plus up to 1.5 s (`HOST_GAPS`, `PACE_JITTER_S`). The gap spaces requests and refuses none. A search his reply makes does not wait.
- A route that refuses rests under 2.0 halving every 1,800 s (`ROUTE_REFUSED_W`, `ROUTE_REFUSED_HL_S`). An empty search or an unreadable page is reported plainly and is not counted as an attempt. The goal keeps its last 16 dead searches so the next step cannot repeat one (`goals.py: SEARCHED_EMPTY_KEEP`).

**Where a finding is filed.**

| Finding | Ledger row | Also kept |
|---|---|---|
| A goal step's lookup | `goals.lookup`, source `becoming`, its words in `finding` with its sources (`goals.record_lookup`) | On the goal; one agenda item kept until told, named by the reading pass's `FOUND` line of at most 10 words (`goals.py: FINDING_NAME_WORDS`, `finding_name`; without one, the goal's title and "what I found"), worth the goal's 6.0, or 9.0 when the goal grew from his turn (`goals.py: FINDING_HIS_VALUE`), its want halving every 7 days (`FINDING_WANT_HL_S`) |
| A sourced `DETAIL` on a question | `curiosity.finding`, source `route` | On the curiosity row; counted as work on its topic |
| A fact it worked out (`remember_fact` inside a pass) | A `fact.*` state row, `standing: thought`, provenance `inferred` | Under `thoughts` on a person's record, never among his facts; anything he says outranks it |

- Automatic recall never reads findings: its ledger legs leave them out and its vector leg reads `embeddings`, where no finding is (`brain/src/brain/context/findings.py`). Only the `recall_memory` tool searches them. It returns them under the heading "Things I looked up or worked out myself (my own research, not something he told me):" with the day (`findings.py: HEADING`).
- Findings have two indexes of their own: `finding_fts` (FTS5, kept current by triggers) and `finding_vectors` (bge-small, written at the finding's write or by the nightly backfill). A finding kept on a topic page is returned once, by the page.
- A retracted or forgotten question, goal or page takes its findings with it, and they are no longer returned.
- A finding is told once. When it is raised to him it is marked told (`goals.told`), its agenda item leaves and nothing offers it again.
- **Not built:** a warm cache that would bring findings into a reply without the tool being called.

Detail: [4.2 Research](docs/architecture/personality.md#s4-2), [6.1 Goals](docs/architecture/personality.md#s6-1), [7.2 Recall and topic pages](docs/architecture/personality.md#s7-2).

### Asks, opinions and projects

Three kinds of longer thinking run on the same passes as the rest of the inner life. Each keeps its work in the store and reaches him only through the agenda.

| Kind | What it is | How it is worked | How it ends |
|---|---|---|---|
| **An ask** (`mind/src/mind/asked.py`, the `think_over` tool, 859) | A question of his it took away to think over | One ask per subject; each pass adds a note (12 kept) and restates one standing text; his words on the subject are placed on it as he says them and raise its want (888, 890) | What it came to is one agenda item kept until told |
| **A position** (`mind/src/mind/position.py`) | Its own reasoned view on a subject | Formed and tested from sourced rows, one held want spent a pass; re-weighed on a new source or an argument of his | Told once when formed or changed; rides the reply in a short form ([The store and recall](#the-store-and-recall)) |
| **A project** (`mind/src/mind/projects.py`; design [projects](docs/research/projects-design-2026-12-09.md); decisions 385, 386) | Real work of its own: a creative piece, something it teaches itself, research it is personally interested in | A Tier A plan of 3 to 7 stages each with a checkable end; every step works the current stage and writes to a work document on the subject's page; a step that moved the work makes that project likelier to take the next step (913) | Closes only when every stage is done and the work holds the finished piece; finishing moves its mood by the effort it took and that feeling weights the one offer to share it (914) |

- Starting a project is harder the more it already carries: the bar is 11 x (1 + (n/2)^3) against a want that grows with the days waited, so a start clears at once with none held, in about a day with two, a week with four (386). No count forbids.
- The nightly goals pass and the idle mind each carry a slot for one project of its own, or none, shown its interests first; a restless choice to make or research mints one; he may hand it one with `start_project` (915, 916).
- None of the three thinks while the engine-down spell is open, and a voice turn cancels a pass, which runs again after.
- Unproven on 2026-12-09: no project had been started and no view had reached a reply.

Detail: [4. The inner life](docs/architecture/personality.md#4-the-inner-life-what-runs-between-turns), [5.3](docs/architecture/personality.md#s5-3), [6.1 Goals](docs/architecture/personality.md#s6-1).

### How it reaches speech

Each faculty above writes a want, and none of them speaks. At a moment a person made, one decider prices every due want together. It performs the want with the most left over after its cost, and a want it refuses banks pressure.

- **The agenda** (`mind/src/mind/agenda.py`, `state.mind.agenda`) is the one list. Its writers are gathered every 600 s (`brain/src/brain/mind_loop/loop.py: AGENDA_S`), and five things are offered at once, outside that round: a reaction, a notice, the deliberation's item, relief's bid for a conversation, a connection the subconscious made. Three producers added by 730 write what it has: `found` (`mind/src/mind/found.py`: what it looked up itself, told once), `followups` (`mind/src/mind/followups.py`: his plans, his ended calendar events and at most three things a night worth coming back to, each dated in code and asked on its day) and `feed` (`mind/src/mind/feed.py`: a story from his feeds told as news, its names, numbers and times held to the story, a repeat of a told story weighing little). A fourth, `interest` (`mind/src/mind/interests.py`, 752), writes something it has been into: a top interest or strong taste of its own with evidence in the last seven days, told once per piece of evidence.
- Before a question is offered the collect looks (742, `mind/src/mind/telling.py: look`): his turns on the subject, facts in force, the subject's page, its findings and the day notes ride on the item as what it knows. With a line of his the item is told then asked (`tell_ask`), with only a found line it is told, and its novelty falls by the overlap, less the subject's own name (773).
- An item's value is set by the kind of want it is (`agenda.py: VALUE_BY_ORIGIN`): anything with a must-by 30; an intention or a notice 12; a ritual, a reaction (times 0.15 when it is his ordinary movement and does not follow an arrival, 740) or the night's note 9; a cold question for him 5 times its consequence; a connection 8; something it has been into 8 (`price.base.interest`, 752); a goal 6; a worked topic 5 to 7; its own reflections and the deliberation's item 4. A faculty does not price its own item.
- The list has no size limit. An item leaves by ageing out, by being met, or when the record it came from is resolved, withdrawn or merged (`agenda.source_closed`).
- The decider is shown one entry per record: when a question is on the list both as a topic and as a question for him, the one that wants it most is due and the other is refused as `same record` (`agenda.py: DUE_SAME_RECORD`, `record_rank`).
- An item is named by what could be said: an idea by its sentence, a page's question by the page's display name, a finding by its `FOUND` name. A notice carries what made it new, which is its nearest earlier line and how far this is from it (`brain/src/brain/mind_loop/notice.py: tie`).

```mermaid
flowchart TD
    opening["An opening: a held look, a pause, an arrival, a notice"] --> offers["Every due want is priced together"]
    agendaItems["Agenda items due at this moment"] & curios["The strongest open questions"] & attn["Attention from the subconscious"] & mullc["The mull"] --> offers
    offers --> drive["drive = value + banked pressure - dampers, floored at 0"]
    drive --> actp["act_p = drive x (1 + gain): gain 0.25 when its person is present, else 0; the value was already scaled by how it feels"]
    offers --> floorN["floor = rung cost x availability + what it has lately said and done"]
    actp & floorN --> cmp{"benefit = act_p x welcome, intrude = floor x (1 - welcome)"}
    cmp -->|"benefit larger, and the most want left"| act["Performed first, at its rung"]
    cmp -->|"refused on cost"| bank["Banks 0.02 a second, half-life 300 s"]
    cmp -->|"lost only to his being busy"| hold["Held up to 900 s, retried at the next opening"]
    act --> outcome{"Taken up within 10 s of speech or 4 s of a gesture"}
    outcome -->|"yes"| fastp["Its pressures halve faster"]
    outcome -->|"no"| cool["The topic cools and the next raise weighs double"]
    bank --> offers
```

- **The ladder and its costs** (`brain/src/brain/social/rows.py`, `moment.py: RUNG_COST`): 0 a glance, 0.0; 1 a low show of emotion drawn from the mood, 1.0; 2 a glance with a stronger emotion and a tick, 3.0; 3 an emotion chosen by valence, 5.0; 4 one remark, 5.0 (696; an obligation's remark keeps 8.0, `OBLIGATION_REMARK_COST`); 5 a question or a topic, 14.0; 6 a mull, which says and moves nothing, 11.0.
- **Pressure** paces every act; there are no timers or caps. A want refused on cost banks 0.02 a second with a 300 s half-life (`mind/src/mind/candidates.py: PRESSURE_RATE_PER_S`, `route.py: PRESSURE_HALFLIFE_S`), so it returns to the gate with more drive each time. Pressure is credited by time: a press that falls under the floor of 0.05 leaves the want's stamp at the last credited instant, so a want asked every second banks what one asked once a minute banks (`moment.py: Moment.press`, `route.py: PRESSURE_FLOOR`; 699). Each unprompted line adds 6.0 to the floor of the spoken rungs, halving every 1,800 s, or every 300 s once he takes it up (`mind/src/mind/reach_out.py: W_SAID`, `SAID_HL_S`, `SAID_ANSWERED_HL_S`). The audit's closing table lists every such term with its weight and half-life.
- **Welcome** is the chance this person receives this rung well. It starts from a Beta(4, 4) prior, is learned per person each night and is drawn once per opening episode (`moment.py: PRIOR_ALPHA`, `PRIOR_BETA`; `mind/src/mind/receptivity.py`).
- **Words** come from a model only at rungs 4 and 5: one abortable Tier A job on his prompt, handed the want it speaks for on a telling frame (728, `mind/src/mind/telling.py`): first person with him in the third, the point, each ground worded by its standing (he told it, it read it, its guess not confirmed, overheard and not said to it, the camera's account of how it looked, its own earlier words; one table, `telling.STANDING_WORDS`, also used for recalled facts, page lines, the noticed line, the scene and its recent thoughts, 741), and what recall returned for the note; a finding, a topic with a sourced detail, a notice and a reflection are told with no closing question, and a question row says what it knows before it asks and never answers it (`brain/src/brain/social/l4.py`). It may answer with a sentence or two, with `STAY_SILENT`, or with `INSTEAD` and a smaller act. When two minute gists in a row say he is busy (`moment.interruptible_reading`), the frame of a line the robot starts says so, and the model may answer `FIRST` with a short check that he is free: his yes offers the held want first, and nothing is priced or scripted (774, decision 341). A line over 400 characters is refused (`REMARK_SPOKEN_MAX_CHARS = 400`).
  - Every rung-4 line is checked before it is voiced (`l4.check_run`, `brain/src/brain/turn/gates.py: RemarkHold`): it passes the thinking filter, speaks to him in the second person, leaves out its own deliberation and bears on the item it was handed. A ritual's greeting is exempt from the last check (`GREETING_ORIGINS`). A failing line is asked for once more with the reason, then dropped unspoken.
  - A line's outcome follows its audio: `spoken` when it played to its end, `barged` with what was heard when he cut it, and an error when neither happened within 3 s of its expected end (`AUDIO_END_MARGIN_S`). An attempt in which nothing was heard, other than by the model's choice, charges nothing and keeps the want for the next opening.
  - An admitted words call weighs on the next one from its admission (`l4.py: _WORDS_IN_FLIGHT`), which keeps two lull remarks from running together.
- A wordless act that carries no want, and that he does not take up, makes the next one wait 450 s, doubling to 3,600 s (`brain/src/brain/social/empty_bid.py: RUN_FIRST_SPACING_S`, `RUN_SPACING_CAP_S`). An act that carries a want is never held this way.
- Asleep, the robot initiates nothing, and from a rest depth of 0.3 it makes no bid at any rung ([Rest](#rest)).

Detail: [3.4 Motives and the agenda](docs/architecture/personality.md#s3-4), [3.5 The moment](docs/architecture/personality.md#s3-5), [3.6 Deliberation and expression](docs/architecture/personality.md#s3-6), [6.3 Intentions](docs/architecture/personality.md#s6-3), [6.4 Rituals](docs/architecture/personality.md#s6-4), [the pressure terms](docs/architecture/personality.md#14-the-audit-what-runs-today).

## The felt state

Feelings are stored state with their own dynamics: a mood, three needs, a rest level and the body's vitals. They colour how the robot sounds and moves, and they scale a reason to act that already exists.

- **Mood** (`mind/src/mind/mood.py`): valence and arousal on two layers, plus named emotion episodes.
- **Needs** (`mind/src/mind/drives.py`): connection (`social`, full after 120 presence-weighted minutes without a real exchange), stimulation (`restless`, see [Boredom](#boredom)) and growth (`competence`, full 1.5 days after a goal last progressed or a question was resolved). The Self block prints one `Needs:` line naming every need that is high, else the first that is moderate. The connection need reads `presence_sample` rows, which the brain writes once a minute and on a change (`brain/src/brain/mind_loop/residents.py: sample_presence`), and only his words to the robot discharge it (`drives.py: read_last_exchange_ts`). A need row older than its writer's period is marked stale on `/health.mind` and on the console's Feel page (`brain/src/brain/mind_loop/freshness.py`; 705).
- **Rest** (`brain/src/brain/turn/gates.py: RestScalar`): wakefulness runs down, faster at night. Drowsy, the robot goes quiet; asleep, it starts nothing.
- **Tastes and opinions** (`mind/src/mind/taste.py`) are mined from verdicts it voiced, judged by Tier A (`brain/src/brain/mind_loop/taste_verdict.py`).

### Mood

The mood is one row, `state.mind.mood`, recomputed every 900 s (`brain/src/brain/mind_loop/loop.py: MOOD_S`) and rewritten at once by each event between ticks. The felt mood is the slow layer plus the fast layer, clamped to valence -0.5 to 1.0 and arousal 0 to 1 (`mood.felt`).

| Layer | What it holds | What moves it | How it fades |
|---|---|---|---|
| **Baseline** | Where the slow layer settles: resting valence 0.28 (`BASE_V`); arousal on a daily curve, 0.42 plus or minus 0.27, peaking at 15:00 (`CIRC_CENTER`, `CIRC_AMP`, `CIRC_PEAK_HOUR`) | Alone for over 3,600 s, -0.08 valence (`ALONE_VALENCE`); the boredom and frustration terms; a day offset the nightly work sets from yesterday's tone, within -0.20 to 0.12 for valence (`DAY_OFFSET_V_RANGE`) | The day offset halves every 1,080 min (`HL_DAY_OFFSET_MIN`) |
| **Slow** | `slow_valence`, `slow_arousal` | Nudges, each capped at 0.5 (`NUDGE_CAP`): an arrival (0.12, 0.18), a warm one (0.20, 0.22), a departure (0, -0.08), a track change, a question resolved (0.15, 0.05) | Toward the baseline: valence halves every 240 min, arousal every 90 (`HL_VALENCE_MIN`, `HL_AROUSAL_MIN`) |
| **Fast** | `fast_valence`, `fast_arousal`, an offset on top | The after-exchange judgement; any episode raised, by 0.15 x its intensity along its emotion's direction (`FAST_EPISODE_GAIN`, `EPISODE_DIRECTION`); how it woke, rested (0.04, 0.03) or groggy (-0.035, -0.085); a rise that leaves the talk lively, or a miss in it, at half the judgement's unit (`mind/src/mind/engagement.py: MOOD_UNIT_SHARE`) | Toward zero: valence halves every 10 min, arousal every 12 (`HL_FAST_VALENCE_MIN`, `HL_FAST_AROUSAL_MIN`) |
| **Traces** | One signed trace per cause, keyed `<who>:<what>`; a subconscious feeling's key is who and the act it saw | Each fast push adds its own strength | Halves every 30 min (`HL_TRACE_MIN`); gone under 0.02 |
| **Episodes** | Up to 11 named emotions (`EMOTION_TAGS`), each with an intensity, a nuance and a source | The inner voice's `FEEL`, the subconscious's `feel` (0.2 + 0.04 x strength), an arrival, a goal step (`focused` 0.15), the judgement's named feeling, frustration | By source (`EPISODE_HL_BY_SOURCE`): an arrival 10 min, a curiosity 30, a goal 35, others 45; deleted under 0.08, dominant above 0.20 |

- **Momentum.** A fast push in the same direction as its cause's trace is multiplied by 1 + the trace + 0.25 x the same-way traces of other causes (`mood.push`, `TRACE_CROSS_W`). A second slight from the same person inside the half hour lands harder than the first, and a push the other way spends the trace before it moves the mood. Events are not counted; the trace is the only memory.
- **The after-exchange judgement** (`brain/src/brain/mind_loop/exchange_appraisal.py`): one Tier B call at the reply's last token returns `liked`, `disliked` or `nothing`, a strength of 0 to 2, a cause of a few words and at most one emotion. It pushes the fast layer by (0.06, 0.02) or (-0.06, 0.03) x the strength (`mood.py: LIKE`, `DISLIKE`). Most exchanges are judged `nothing` and move nothing.
- The judgement is shown the causes already standing for that person and told to reuse their words, so a repeat lands on its existing trace. The call is deferrable: his speech onset aborts it, and the next call covers every exchange still pending, up to 4 (`PENDING_MAX`).
- **Stance** is derived on every write (`mood.stance`): readiness, approach, warmth and talk. Readiness is arousal above its daily curve over 0.35 (`READINESS_SCALE`). `sad` lowers warmth and talk and never readiness (`STANCE_DELTA`).

```mermaid
flowchart LR
    subgraph slowL["Slow layer: hours"]
        base["Baseline: resting valence 0.28, daily arousal curve, alone, bored, day offset"]
        slow["slow_valence, slow_arousal: half-lives 240 and 90 min toward the baseline"]
        base --> slow
    end
    subgraph fastL["Fast layer: minutes"]
        fast["fast_valence, fast_arousal: half-lives 10 and 12 min toward zero"]
        traces["One trace per cause: halves every 30 min"]
        traces -->|"multiplies a repeat"| fast
        fast -->|"each push adds to its trace"| traces
    end
    nudges["Nudges: an arrival, a departure, a track change, a question resolved"] --> slow
    night["Nightly: yesterday's tone sets the day offset"] --> base
    judge["Tier B judgement after each exchange: liked or disliked, strength, cause"] --> fast
    eps["Episodes: 11 named emotions, each with its own half-life"] -->|"0.15 x intensity along its direction"| fast
    woke["How it woke: rested or groggy"] --> fast
    slow & fast --> felt(["Felt mood: slow plus fast, clamped"])
    felt & eps --> derive["Derived on every write: dominant emotion, stance, the mood line"]
    derive --> line["Prompt: one Mood line in the Self block"] & voice["Voice: each reply's emotion span starts from it"] & bodyg["Body: one low gesture when the dominant emotion changes"] & attnode["Attention: readiness scales a notice"]
```

**Where the mood goes.**

| Outlet | What is sent | Code |
|---|---|---|
| The prompt | One line, first in the Self block: the felt mood in two words, which way it is moving, and why, for example `Mood: irritated, lively; getting irritated: Ryan cut it off`. The line gains one clause when the talk is lively or he is keeping his answers short (`mind/src/mind/engagement.py: talk_clause`). A `Stance:` line follows only when readiness or warmth leaves its middle band | `mood.mood_line`, `feel_words`, `trend`, `cause_words`; `brain/src/brain/context/self_block.py: LINES`; the block's budget is 130 tokens (`blocks.py: SELF_BUDGET_TOKENS`) |
| The voice | Every reply's emotion span starts from the felt mood: the dominant episode's tag and intensity, or the tag the valence leans to at its distance from rest over 0.5. Under an intensity of 0.35 the voice is the model's own, and the model's `[EMOTION:x]` tags still decide a phrase | `mood.voice_mood`, `VOICE_FULL_V`; `brain/src/brain/context/felt_mood.py` (held in memory, so a reply never reads the store); `emotion_tags.py: MOOD_INTENSITY_FLOOR = 0.35` |
| The body | A `mood` frame on `/robot` at every connect and on every change, at most every 2 s. The body plays one low arrival of the emotion, at 0.35 of a reply's size, when the dominant tag changes, and holds nothing between changes | `brain/src/brain/body/mood_push.py: MIN_INTERVAL_S = 2.0`; `body/src/body/motion/voices.py: MoodVoice`, `AMBIENT_SCALE = 0.35` |
| A wordless act | A rung 1 show of emotion at an opening takes its emotion from the mood | `brain/src/brain/social/moment.py: wordless_candidates` |

A held posture for the mood was built and is switched off in code (`voices.py: HOLD_MOOD_POSTURE = False`).

Detail: [5.1 Mood](docs/architecture/personality.md#s5-1), [5.3 Tastes and opinions](docs/architecture/personality.md#s5-3).

### Affect as gain

By design a feeling multiplies a want that already exists. The mood reaches behaviour at the four points in this table and in the gate's gain term at half strength (698).

| Where | What the mood does | Code |
|---|---|---|
| The subconscious's notices | A notice's strength is multiplied by 1 + 0.50 x readiness, so between 0.5 and 1.5: a flat mood halves what a notice is worth and a keyed-up one raises it by half | `mind/src/mind/attention.py: affect_gain`; `mind/src/mind/gate.py: mood_gain`, `G_MOOD = 0.50` |
| Raising a goal | The focus goal's agenda item, and the "a good moment to share/ask" hint on the goal's Self line, exist only while valence is above its baseline, a known person is present, no "be quiet" stands, it is outside quiet hours and little has been said lately | `mind/src/mind/reach_out.py: bright`, `CONDITIONS`; `goals.py: _bright` |
| Which emotion a wordless act shows | The tag only. The mood has no say in whether the act happens | `moment.py: wordless_candidates` |
| The prompt and the voice | Colour only: the reply model reads the line and may speak from it | The outlets table under Mood |

- While a known person is present, the affect product multiplies the VALUE of every want of the robot's own before the dampers, whether or not the want is aimed at him (`brain/src/brain/social/moment.py: Gate.price`, `felt_drive`, `known_present`; 698b). Each term keeps half of its designed swing (`moment.AFFECT_SHARE = 0.5`): mood 0.75 to 1.25, need 1.0 to 1.16, taste 0.8 to 1.2. In quiet hours (23:00 to 08:00) the product is capped at 1.0, so affect can only subtract. An obligation and a correction of its own reply are exempt (`affect_why`), and a want of zero drive stays refused at every mood. `Gate._gain` is the flat 0.25 for a want aimed at a present person.
- **Measured effect on replay.** Remarks afforded went from 54 to 58 on 96 recorded occasions and from 35 to 42 over seven days: 13 to 19 when keyed up, 21 to 21 in the middle, 20 to 18 when flat. At a share of 1.0 the totals are 60 and 44. The decision row's `affect` key holds the three terms, their sources, the factor and the value after; Speaking up prints `value 9 -> 9.6 ... felt x1.07`.
- **Where the three terms read from.** Mood is the stance's readiness. Need is the connection need (`moment.py: GAIN_DRIVE`), fed by the presence samples (705). Taste has two sources and makes no model call at the gate (707):
  - A want that comes from a record (a topic, a curiosity, a goal) reads that record's history: the passes and steps spent on it, its reinforcements, the days it was returned to, and whether he took it up when it was last raised (`mind/src/mind/spent.py: taste_of_history`). A new record is neutral; spend raises the taste, scaled by the record's recent yield, so passes that find nothing let it fade toward neutral; only an unanswered raise takes it below.
  - A want with no record (a notice, a connection, a ritual's greeting) reads the nearest of the robot's opinions by meaning, at cosine 0.78 or more (`spent.py: OPINION_BAR`). Its subject is embedded with bge-small when the want is made (`brain/src/brain/mind_loop/want_taste.py`), and opinion vectors live in `scene_vectors` under their own kind.
  - The decision row names the source: `record`, `opinion`, `none`, `unmeasured`, or `no source` for a record that could not be read.
- Needs also enter as value. The stimulation need is a term of the mull's value and of the activity picker's pressures. Growth is shown in the Self block and moves no gate.
- Rest damps directly. The gate refuses a want of the robot's own at any rest depth above zero (`Gate._refuse`, reason `resting`), and the subconscious needs more salience the deeper the rest.

Detail: [5. The felt state](docs/architecture/personality.md#5-the-felt-state-affect-as-gain), [3.5 The moment](docs/architecture/personality.md#s3-5).

### The body's own vitals

Soma is the robot's sense of its own body: nine vitals read every 600 s (and at once when room-sense's bound is crossed, 745) (`mind/src/mind/soma.py`, readers in `mind/src/mind/vitals.py`; `loop.py: SOMA_S`), kept in `state.mind.soma` with one ledger row per transition and one `soma.tick` row per tick under source `soma` (745). A fault writes one beat when it appears and one when it clears, never one per tick.

| Vital | What is read |
|---|---|
| `sight`, `room-sense` | The camera delivering frames; perception's rows still arriving |
| `mind` | The model engines the running config names, probed where they run |
| `memory-pressure`, `disk` | The brain box's memory; storage on both boxes, the speech box's root read from the voice unit's `/health` (`vitals.py: read_voice_disk`, `combine_disks`) |
| `motion` | The body's status frame saying its motion loop is at fault |
| `heat`, `motor-fault` | Each motor's hardware error flags as the motor service logs them: the overheating flag, and every other flag. A temperature reading is not available |
| `head-follow` | The body's watch for a head that does not go where it is sent |

- A vital degrades after 3 bad ticks and recovers after 2 good ones (`soma.py: BAD_TICKS`, `GOOD_TICKS`). Sight, room-sense and the four body vitals degrade on the first bad reading (`IMMEDIATE_DEGRADE`); room-sense is bad when the room record is older than 60 s and its reason names the missing stage (745).
- A flapping vital stays silent: a recovery leaves 2.0 halving every 4 h against the next fault of that vital, whose want grows by one for each 4 h it has stood (`REBOUND_W`, `REBOUND_HL_S`). A gap of more than 1,500 s between ticks resets the streaks, so an outage is never reported as continuity (`TICK_GAP_MAX_S`).
- A beat is one sentence that is true of the robot itself (`BEAT_TEMPLATES`), for example "My head is not going where I send it" with the joint and a duration rounded to what was measured (`soma.coarse`).
- In the prompt, while a vital is off and the row is under 1,500 s old (`SOMA_STALE_S`), the Self block carries one `Body:` line with the vital's sentence, marked as worth mentioning if it feels honest to (`self_block.py: _body`). With every vital healthy the line is absent.
- Each beat is admitted as a moment of the day (source `soma`), which the inner voice, preoccupation and the deliberation read. The deliberation may put it on the agenda, and the one decider may let the robot speak of its own body in its own words. It speaks of it as a fact and makes no request for service. A beat is held while the microphone is muted or the robot rests, and is delivered once.
- Soma moves no mood number itself. A beat is a starting row for the subconscious (`subconscious.py: EV_SOMA`, salience 0.4), whose thought may be a `feel`. How a rest ended is one push on the fast layer.

### Rest

Rest is a wakefulness level with a sleep need behind it (`brain/src/brain/turn/gates.py`).

- Wakefulness decays on a 60 min time constant (`REST_TAU_MIN`).
- From depth 0.3, at which the eyes blink heavily, no bid is made at any rung until a real wake (`QUIET_DEPTH = 0.3`).
- A sleep need fills in 180 min awake and is spent in 30 min of rest by day (`REST_NEED_BUILD_MIN`, `REST_NEED_SPEND_MIN`), after which the robot surfaces by itself.
- Only a person reaching for it wakes it: his voice, the console, an arrival's greeting, a timer he set.

Detail: [5.4 Soma and rest](docs/architecture/personality.md#s5-4), [2.6 The body's senses](docs/architecture/personality.md#s2-6).

## Where to look

One row per inner-life faculty: its console page, its store keys and ledger events, and its code. Console pages are under Home, by stage. Every `state` row is also readable at `GET /api/state/state/<key>` and every ledger event through `GET /api/ledger`.

| Faculty | Console | Store keys and ledger events | Code |
|---|---|---|---|
| The inner voice | Think: Its own thinking (`/api/mind/inner_life`) | `state` `mind.inner_life`; ledger source `route`, events `mind.inner_life`, `mind.inner_life.mull`, `mind.inner_life.armed`; its turns on session `reachy-iv` | `brain/src/brain/mind_loop/inner_life.py`, `deliver.py`, `cut_lines.py` |
| The subconscious | Think: Noticed | `mind.subconscious`, `mind.subconscious.cursor`, `mind.subconscious.attention`; ledger source `appraiser`, event `subconscious.thought`; `/health.subconscious` | `mind_loop/subconscious.py`, `mind/src/mind/attention.py`, `prompts/subconscious.md` |
| Reflective faculties | Think: Reverie, Preoccupation, Beliefs | `mind.reflective` (each faculty's last pass), `mind.preoccupation`, `mind.replay`, `mind.belief`, `mind.predict` (retired, kept); ledger sources `loom`, `replay`, `preoccupation`, `belief`; events `mind.say`, `mind.relief`; `/health.mind.reflective` | `mind_loop/reflective.py`, `mind/src/mind/residents.py` and one module per faculty |
| Curiosity | Think: Curiosities, Questions for him (`/api/mind/curiosities`, `/api/mind/questions`) | `curiosity.*`, `mind.curiosity`, `mind.interests`; events `curiosity.opportunity`, `curiosity.rearmed`, `curiosity.answered`, `curiosity.not_his`, `curiosity.drop`, `curiosity.refused`, `topic.work` | `mind/src/mind/curiosity.py`, `pursuit.py`, `cooling.py`, `topics.py`, `interests.py`; `mind_loop/curiosity_answers.py` |
| Research | Think: Goals; Remember: Topic pages | `mind.goals`; events `goals.lookup`, `goals.step`, `goals.told`, `curiosity.finding`; tables `finding_fts`, `finding_vectors` | `mind/src/mind/goals.py`, `brain/src/brain/tools/web.py`, `brain/src/brain/context/findings.py` |
| Boredom and needs | Feel: Drives | `mind.drives`, `mind.need_lane`, `last_engaged_at` on `mind.mood`, `mind.activity`; events `activity.start`, `activity.stop`; ledger source `perception`, event `presence_sample`; `/health.mind.drives`, `/health.mind.need_lane`, `/health.mind.rhythm` | `mind/src/mind/drives.py`, `mind_loop/activities.py`, `mind/src/mind/relief.py` |
| Mood | Feel: Mood, What moved it (`/api/mind/affect`) | `mind.mood` (`slow_valence`, `fast_valence`, `traces`, `episodes`, `stance`, `mood_line`); ledger source `mood`, one history row per tick, event `mood.exchange` | `mind/src/mind/mood.py`, `mind_loop/exchange_appraisal.py`, `brain/src/brain/context/felt_mood.py`, `brain/src/brain/body/mood_push.py` |
| Vitals and rest | Feel: Rest and sleep (`/api/body/rest`); `/api/mind/affect` | `mind.soma`, `rest`; ledger source `soma` | `mind/src/mind/soma.py`, `vitals.py`, `brain/src/brain/turn/gates.py` |
| The agenda and the decider | Think: Agenda, Speaking up (`/api/mind/agenda`, `/api/social/speaking_up`) | `mind.agenda`, `proactivity.reach_out`, `mind.engagement`, `mind.want_taste`; ledger source `social`, events `agenda.created`, `agenda.raised`, `agenda.cooled`, `agenda.taken_up`, `social.act`, `social.outcome`, `social.engagement`, `social.afterthought`; source `gateway`, events `afterthought`, `afterthought.settled` | `mind/src/mind/agenda.py`, `gate.py`, `candidates.py`, `engagement.py`, `spent.py`; `brain/src/brain/social/moment.py`, `perform.py`, `l4.py`; `brain/src/brain/turn/afterthought.py` |

Detail: [14. The audit: what runs today](docs/architecture/personality.md#14-the-audit-what-runs-today) (one row per system, with its status), [11. The console](docs/architecture/personality.md#11-watching-the-mind-work-the-console), [5.4 Soma and rest](docs/architecture/personality.md#s5-4).

## The night

Once a night one Tier A call reads the day into a digest, and every nightly faculty integrates from that digest (`mind/src/mind/becoming.py`, `mind/src/mind/nightly.py`, `brain/src/brain/scheduler/nightly.py`). Their output carries the character into the next day. The conversation itself is dropped when the session rolls over.

- The window is 01:45 to 04:45 local, with one process per faculty, each with its own deadline and stamp. The robot's day runs 04:00 to 04:00. A leg that could not reach a model is deferred and offered its date again; it is not marked failed.
- After the window the brain embeds the rewritten page cards, new findings and scene notes.
- A leg of the night files each web read of the day to one subject page or to none, judged by meaning on Tier B (`page_reads`; 453 reads in 337 s on its first night), and unnamed people and objects never seen again are retired or expired (`people_expiry`, `objects_expiry`).
- **The usual day** (`mind/src/mind/rhythm.py`): `rhythm_fold` folds each past day's `presence_sample` rows into `state.mind.rhythm_baseline`, one cell per hour for weekdays and one for weekends. An hour can raise a deviation only once 2 days of its class are folded (`MIN_CLASS_DAYS`). The step fails when a past day has no sample while perception wrote rows that day. The live baseline was refolded on 2026-11-30 from 28 days of presence rebuilt out of enter and leave rows (`tools/rhythm_relearn.py`; 706), and the row it replaced is kept as `mind.rhythm_baseline.retired-20261012`.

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

Detail: [7.3 The nightly becoming](docs/architecture/personality.md#s7-3), [7.4 The autobiography](docs/architecture/personality.md#s7-4).

## The body

The brain decides where the head looks and what the body shows. The body app on the Pi renders those commands and enforces the motion limits.

- **Gaze policy** (`brain/src/brain/body/gaze_policy.py`): explore, follow, glance, look away, turn to a voice. Interest in a person fades unless they speak, and before an unprompted line the head turns to its listener. While the talk is lively the look-asides come less often and are shorter (`mind/src/mind/engagement.py: aside_period_factor`, `aside_dwell_factor`).
- **One motion limiter** (`body/src/body/motion/limiter.py`, `workspace.py`): every pose is checked last against joint ranges, a measured table of what the head can reach, and a speed limit. A pose outside them is clipped and logged.
- **Body follow** (`body/src/body/motion/bodyfollow.py`): the body starts turning before the head nears its limit.
- **Expression:** feeling shows in head tilt and height, the left antenna and the eyes. It does not change where the head points.
- **Sounds** (`body/src/body/shell/sfx.py`): the chirp, a thinking loop, a tool sound, two mute cues. Two knocks on the head toggle the mute.
- **Antennas out (from 2026-12-08, decision 379):** both antenna motors are away for replacement. The motor controller refuses to start without them, so the daemon runs with `--mockup-sim`: voice and camera work, nothing moves, the knock gesture does not fire. `body.antennas_present` (console, false) stops antenna commands, and the brain starts the body's app itself when the daemon comes up with none running (894). The way back is in [RYAN-DECISIONS](docs/RYAN-DECISIONS.md) 379.

Detail: [3.1 Reflex and the gaze policy](docs/architecture/personality.md#s3-1), [2.6 The body's senses](docs/architecture/personality.md#s2-6), [12. The body plan](docs/architecture/personality.md#12-the-body-plan), [body/README.md](body/README.md).

## The console

The console is a web page served by the brain for watching the mind work: one HTML file over read views of the store and one Server-Sent Events stream.

- **Server:** FastAPI routes under `/api` giving read views over the store (`brain/src/brain/console/api.py`, `*_views.py`), and one in-process event ring fanned out as Server-Sent Events (`brain/src/brain/console/events.py`).
- **Client:** `console/index.html`, a single file of vanilla JavaScript using `fetch` and `EventSource`, with no build step and no outside fetches. The page fills its width: Home lays the six stages in rows by the room there is, each stage in sub-columns by what it holds, one widget per group of pages and one row per page; child pages draw a picture over each table (bars, a day heat row, a mood plane, a link graph).
- **The connection pools** (`brain/src/brain/gateway/pool.py`): eight slots a tier; his voice or web turn never waits for one (it closes the oldest stream that is not his, or sends on a fresh client), the robot's own calls wait 3 s and fail loudly. A cancelled request gets one cancel and its close is awaited, and a connection no request holds is closed before the next call (891). `/health` shows `gateway.pool` and `pool_b`: in use, idle, waiting, reaped. `GET /api/debug/heap` (behind the console's token) takes an off-loop census of the brain's objects.
- **The scene collector** (`perception/src/perception/scenes_kept.py`, 781): keeps what the vision readers were given and what they answered (a scene event's source frames, a quiet minute's gist frame) under a mode-700 directory on gx10-1, a two-day ring; `PERCEPTION_SCENES_KEPT=0` ends it.
- **The vision yardstick** (`brain/src/brain/console/yardstick.py`, the console's Yardstick page, 780): he freezes one sample of the kept items (hard links, written once) and labels each; a label is a `yardstick.label` row, a relabel a new row. Every reader tried later is scored on that set (decision 348). The same page runs a guided gesture session (802): 22 prompts, near then far, every frame kept as received for the session under `~/bench-archive/perception/gestures/`, one `yardstick.gesture` row per prompt, for a bench arm only (decision 358).
- **Shows:** six stages (World, Perceive, Feel, Think, Act, Remember), the live conversation (typing there is the same conversation as speaking), each prompt exactly as it was sent, its private thoughts, and the settings. The conversation log places three kinds of aside under the turn they belong to: how lively the talk is after each turn of his, what the after-reply check thought of adding and what became of it, and what an unprompted line rested on (`brain/src/brain/console/asides.py`). The Feel page marks a stale need, appraisal or rhythm row, and the Body senses card shows both boxes' disks.
- **Speed:** one card each for first sound, text to voice (`first_audible` minus the engine's first delta), commit to submit with its legs (recall, invited reads, embed, build), and a per-run breakdown that names the speculative start's outcome (`GET /api/runs`: `speculation`, `honesty`).
- **Settings that change how it writes (Settings, Voice):** the reply's sampling (`GET`/`PUT /api/turn/sampling`: temperature, top-p, top-k, presence penalty; live at temperature 0.7) and the sampling of three groups of other calls from one table (`brain/src/brain/turn/sampling.py`: thinking 0.7 / 0.8 / 20 with presence 1.5, judging 0.2 / 0.8 / 20, describing 0.2; the enrolment extractions stay at a measured 0.7 and the floor classifier greedy) (721); and a word list of up to 24 entries (`/api/turn/word_bias`, `brain/src/brain/turn/word_bias.py`), each turned down by a `logit_bias` on the first token of each of its forms (light -2, medium -5, strong -15) or banned as `bad_words`, applied to spoken replies and by a tick to the inner voice, never to judging or describing calls, with a preview that warns when a first token is shared with other words and a helper listing the thirty words and phrases its replies used most in seven days beside his own rate (722). Every change takes effect on the next call with no restart and writes a ledger row.
- **Syntax check:** the page's one script block is checked with `node --check` on the planning box before a console landing (neither GX10 has node).

Detail: [11. The console](docs/architecture/personality.md#11-watching-the-mind-work-the-console), [console/README.md](console/README.md).

## Designed but not running yet

The [audit table](docs/architecture/personality.md#14-the-audit-what-runs-today) has one row per system with its status. These are the main gaps.

| Item | State |
|---|---|
| A follow-up thought after a reply ("one more thing") | A `correction` and an `addition` are live through the decider ([A follow-up after a reply](#the-social-layer-and-the-one-decider), `brain/src/brain/turn/afterthought.py`). The addition path is unproven: none has been heard yet. A `question` is worded and recorded and is never spoken ([late-lookup draft](docs/architecture/late-context-design-draft.md) section 6) |
| Named eras of its life; an identity file it rewrites itself | Planned; neither is built (warm memory between turns is live, 799) |
| Opinions in its replies; projects | Built and live, unproven: on 2026-12-09 no view had reached a reply and no project had been started |
| Knowing a person by voice | Not built. A test of two speaker-embedding models stopped because the kept clips hold no labelled voice but his ([results 880](docs/results/880-voice-identity.md)); it waits on other voices through the robot's microphone |
| A model that judges whether he has finished speaking | Measured and not adopted ([results 903](docs/results/903-turn-end-model.md)) |
| A held posture for the current mood | Built, switched off (it froze the head in an odd pose) |
| Music the robot plays for itself | Built, switched off on the robot |
| More decision-engine questions | Three built and off (addressed, landed, worth raising), three not built |
| The antennas | Both out for replacement since 2026-12-08; the body runs in the daemon's mock-motors mode and nothing moves ([The body](#the-body)) |

## Repo layout

`brain/`, `mind/`, `perception/` and `body/` hold the Python code that runs the robot.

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
