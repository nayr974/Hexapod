# Task 119: a cloned voice reaches the speech box

**Asked by:** Ryan, 2026-09-30, in the cloud session. This is item 3 of four:
"a design brief for how a cloned voice reaches gx10-2".
**Written by:** the cloud session, from the repository only. Every fact below
carries its file and line; nothing here was read off a box.
**Boxes:** Part A is gx10-2's. Parts B, C and E are gx10-2's. Part D is repo
work that any session can do, and whose restart is gx10-1's.
**Results:** `docs/results/119-voice-clone-to-gx10-2.md`; raw output under
`bench/119/<box>/`.

## 1. Goal

A voice uploaded through the console becomes a voice the robot can speak with.
That means four things:
1. the clip lands where the live speech engine reads it;
2. the engine learns of it;
3. `PUT /api/knobs/tts.voice` can select it;
4. none of this dirties either box's checkout.

## 2. Where it stands

**The route writes on the wrong box.** `POST /api/voice/clone`
(`brain/src/brain/console/api.py:1374`, `voice.py:clone`) writes
`<id>.wav` and a `voices.json` entry into `deploy/tts-qwen3-vc/` in the checkout
of the box the brain runs on, gx10-1. The live engine is
`deploy/gx10-2/tts-qwen3-vc.service` on gx10-2. It binds gx10-2's own checkout
(`/home/ryan/repos/Hexapod/deploy/tts-qwen3-vc`) as `/voices:ro` and as
`/config:rw` (`:428-430`), and starts with `--voices /config/voices.json`
(`:432-436`). So an upload today lands where it is never read (results 116
section 3 item 1). The console does not offer the upload for that reason
(`console/index.html`, Settings › Voice).

**Nothing moves a file between the boxes.**
- There is no ssh between them. Keys once moved by `scp -3` from Ryan's laptop
  (results 22:132-135).
- Past transfers were one-off payload servers bound to the link address
  (`192.168.200.2`), fetched by curl (`deploy/qwen38-exl3-receive.sh:498-501`,
  results 58:325).
- Each box pulls its own checkout.

**The engine's server is ours, and it already has an authenticated channel
from the brain.**
- `deploy/tts-qwen3-vc/run_server.py` wraps upstream's `openai_server` (which
  is inside the image, not in this repo).
- A middleware requires `Authorization: Bearer $TTS_API_KEY` on everything but
  `/health` (`:124-146`). The brain already holds that key as
  `BRAIN_VOICE_TTS_KEY` and the address as `BRAIN_VOICE_TTS_URL`
  (`brain/src/brain/gateway_voice/config.py:226-229`).
- The unit publishes port 8013 on loopback and on `192.168.200.2`
  (`:422-423`).

**Voices are read at startup, and nothing adds one at runtime.**
- `voices_data` is read from `/config/voices.json` at import
  (`run_server.py:150-154`). Upstream's `openai_server.voices` is loaded by
  `main()` (`:432`).
- Speaker embeddings are precomputed on the ASGI lifespan
  (`_precompute_all_embeddings`, `:71-103`). A voice with no `ref_text`, or
  whose `.pt` already exists, is skipped.
- The one runtime writer, `POST /voice-seed` (`:187-223`), changes the `seed`
  of an existing voice and returns 404 for any other.
- The unit's header says the server "hot-reloads [voices.json] on mtime"
  (`deploy/gx10-2/tts-qwen3-vc.service:546-548`). No such code is in
  `run_server.py`. If it is true, it is upstream's, and **nobody has read
  upstream to check**. Part A settles it.

**The restart is not free.**
- The unit `Requires=tier-b-qwen36-a3b.service` (`:218`) and waits on Tier B's
  `/health` for up to 600 s (`:332`).
- Its own start is 34-36 s (`:4-25`), plus the embedding precompute for each
  new voice.
- The unit is `Restart=always` (`:453`).
- `voice.py`'s docstring still names `tier-b-vllm.service`; this task corrects
  it.

**The voice store is tracked files inside the checkout.**
- `deploy/tts-qwen3-vc/voices.json` (349 B, one voice, `ref_voice`) and
  `voice.wav` (464,684 B) are committed.
- A clone written there modifies a tracked file on the box that serves it, so
  the next `git pull` that touches `voices.json` conflicts, or silently loses
  the voice.
- The container runs as root, so its `.pt` caches land root-owned in the tree
  (`:533-538`).

## 3. The design this brief recommends

**The speech box owns its voice store, and a clone arrives through the
engine's own authenticated server.** Four parts:

1. **The store leaves the checkout** (Part B). On gx10-2, the unit's
   `/voices` and `/config` mounts are pointed at
   `~/.local/state/hexapod/tts-voices/`. That directory is seeded once from
   the repo's `voice.wav`, `voices.json` and `speakers/`.
   - `run_server.py` stays in the repo, mounted by itself as a file.
   - The repo copy becomes the seed, not the live store.
2. **`run_server.py` gains `POST /voices`** (Part C). It sits behind the
   existing bearer middleware. It takes the clip and `ref_text`, validates
   them at the boundary, writes `<id>.wav` and the `voices.json` entry
   atomically in the store, and makes the voice speakable:
   - in process, if Part A shows upstream reads its voice table per request
     and can compute an embedding at runtime;
   - otherwise by an announced restart, taken by gx10-2 (section 5).

   It also gains `GET /voices`, the list, since `/v1/audio/voices` is built
   once at import (`:157-158`).
3. **The brain's route becomes a forwarder** (Part D).
   - `POST /api/voice/clone` keeps its contract, its validation and its
     ledger row.
   - It sends the clip to `BRAIN_VOICE_TTS_URL + "/voices"` with
     `BRAIN_VOICE_TTS_KEY`, and returns gx10-2's answer.
   - It stops writing on gx10-1. `CONSOLE_TTS_VOICES_DIR` and the local write
     are removed, not kept as a fallback, because a fallback that writes where
     nothing reads is the fault being fixed.
4. **The console's Voice page offers the upload** once C and D are live.

**Why this design:**
- It adds no port, no server, no key and no cross-box writer. The request goes
  over the link and the authentication the brain already uses for every
  syllable it speaks.
- The only writer of the voice store is the process that reads it, on the box
  that holds it.

**Rejected:**
- **Git as the channel.** A person's voice and the words of their clip would
  enter the history for ever, and the box's tree would be written by a
  console.
- **A payload server on gx10-1 fetched by gx10-2.** Every clone would need a
  hand on gx10-2.
- **ssh from gx10-1.** The boxes deliberately have none.
- **A sync timer.** A second writer of the store, and a lag nobody sees.

## 4. Parts

### Part A: read upstream before designing on it (gx10-2, read-only)

Read the image's `openai_server` source. Use `docker create`, then `docker cp`
of the one named file after checking its size in the image, then `docker rm`.
The file lands on `/dev/shm`. Never `docker exec` the live container, and never
`docker cp` a directory (CLAUDE.md, the image-read rule).

Answer, each with file and line in the image, and the image digest:
- **A.1** Is the voice table consulted per request, or bound at startup? Is
  there an mtime reload of `voices.json`? This confirms or refutes the unit
  header's `:546-548`, and whichever it is, that line is corrected in the same
  push.
- **A.2** Can a voice be added in process? Is `_load_voice_clone_prompt` (or
  its equivalent) callable after startup, and what does it hold while it runs?
  - Its cost is **read from a stand-in's 1 Hz record, never computed** (the
    model-load rule).
  - The stand-in is a second container on a free loopback port, under the
    watchdog that rule requires, with its floor and line printed at launch.
- **A.3** What does the speech endpoint do with an unknown `voice`: a 4xx, a
  fallback voice, or a crash? The brain's knob must never be able to name a
  voice the engine lacks without knowing which of those it gets.

### Part B: move the store out of the checkout (gx10-2)

1. Create `~/.local/state/hexapod/tts-voices/` and copy in the repo's
   `voice.wav`, `voices.json` and `speakers/`. Record the sha256 of each,
   before and after.
2. Change the overlay unit's two mounts, and mount `run_server.py` as a file.
   - The unit is a `systemctl --user link` symlink: the edit is to
     `deploy/gx10-2/tts-qwen3-vc.service` in the repo, and **never**
     `make units-install` (the unit's own header, `:306-312`).
   - The installed settings are read back with `systemctl --user show`.
   - Every `docker run` line is published on the address it binds, and the
     script is run with its dry run first (CLAUDE.md, the publish and dry-run
     rules).
3. Take the restart as an announced outage. It drops the robot's voice; Ryan's
   standing order is that outages are not held for his word.
4. Show `ref_voice` still speaks, identically seeded, by comparing the first
   render against one taken before.

**Added 2026-09-30, after Parts C and D landed in the repo (results 121):**
- `run_server.py` now does `import voice_store` from its OWN directory. A
  mount of `run_server.py` as a single file must mount
  `deploy/tts-qwen3-vc/voice_store.py` beside it, or the server fails at
  import.
- The store the route writes is `TTS_VOICE_ROOT` (default `/config`). Point it
  at the new store, or keep `/config` mounted on it.
- **Until this part is done, `POST /voices` is not used:** with today's
  mounts it writes into gx10-2's checkout, which is the dirty tree this part
  exists to prevent. The route needs `TTS_API_KEY` set and refuses writes
  without it, so it is inert on a keyless unit either way.

### Part C: `POST /voices` and `GET /voices` on `run_server.py`

**Validation at the boundary**, where every refusal is a 4xx and writes
nothing:
- a bearer token (the middleware already does this);
- `id` matching `^[a-z0-9_]{1,64}$`, the brain's `voice_id` slug;
- RIFF/WAVE bytes, at most 32 MiB (the brain's cap);
- `ref_text` non-empty;
- `replace` required to overwrite an existing id;
- `ref_voice` never overwritten.

**The write:**
- `<id>.wav`, then `voices.json` by temp file and `os.replace`, under the same
  `_voices_lock` `/voice-seed` uses;
- the answer carries `voice`, `bytes`, `ref_text_chars`, `speakable_now` and,
  when a restart is needed, the unit and the reason.

**Privacy.** The clip is a person's voice and `ref_text` is their words.
Neither is logged: a log line and a ledger row carry the byte count and the
character count, never the text. Nothing in the store enters git.

**Tests** live under `tests/` and drive the server through its app, with
`openai_server` stubbed only as far as Part A's reading says it behaves:
- every refusal above, each seen to fail first;
- the atomic write, shown to leave the old `voices.json` intact when the wav
  write fails;
- the lock shared with `/voice-seed`.

**The first exercise is on the stand-in**, with a malformed payload first: a
truncated RIFF, an id outside the slug, and an empty `ref_text`. It never runs on the
live engine (the new-input-type rule).

### Part D: the brain forwards (repo; live after a gated brain restart on gx10-1)

- `voice.py:clone` keeps its checks. It POSTs to `tts_url + "/voices"` with
  the key read from the running brain's config (the same `brain.config` that
  task 118's `engines_from` reads for the health probes), and returns gx10-2's answer plus its own
  ledger row (bytes and chars only).
- A gx10-2 4xx is passed through with its detail; an unreachable engine is a
  503 naming the address.
- Remove the local write, `CONSOLE_TTS_VOICES_DIR`, `DEFAULT_VOICES_DIR` and
  the stale `Requires=tier-b-vllm.service` sentence.
- Tests build the forward against an in-process fake of Part C's route that
  is **built from Part C's own validation function** (the fixture rule: the
  reader's fixture is the writer's code).
- The contract row `POST /api/voice/clone` in `docs/contracts/console-api.md`
  is corrected in the same push.

### Part E: the console offers it, and the first real clone

1. Part D adds a `voice_clone` block to `/api/health` naming the address it
   forwards to. Settings › Voice replaces "not offered here" with an upload
   form (a clip, its words, a name), and shows it only when that block is
   present, never on a guess: an old brain without Part D still writes on
   gx10-1.
2. The first real clone uses a clip Ryan chooses.
3. Its success is **heard**, not reported: `PUT /api/knobs/tts.voice` to the
   new id, one line spoken through a bench session (never his live session),
   the render kept under `bench/119/`, and the knob put back.

## 5. If Part A says a restart is needed

The route answers `speakable_now: false`, and the restart is gx10-2's to take.
- It is an announced outage folded into a planned one when possible. Ryan has
  said outages are never a concern, so it is not held for his word.
- The console says in words that the voice is stored and waiting on the speech
  box's next restart, and names the unit.
- The console never offers to restart a gx10-2 unit. The brain's user manager
  cannot, and task 118 made the unit routes refuse it.

## 6. Measurements to record

Each with its command, versions (image digest, driver, CUDA, the
`run_server.py` commit) and time:
- A.1 to A.3, with file and line in the image;
- the stand-in's 1 Hz MemAvailable and pressure across an in-process
  embedding, or across the restart;
- the store's sha256 before and after Part B;
- the first render's bytes and duration before and after Part B;
- each Part C refusal, seen to fail first;
- the first real clone: upload to `speakable_now`, and upload to first audio.

## 7. Done means

- A clone uploaded in the console is spoken by the robot through the knob,
  heard and kept as a render.
- `git status` on both boxes is clean afterwards.
- No log line or ledger row carries `ref_text`.
- The unit header's hot-reload line is either true or corrected.
- `make lint` and `make test` are green on the union tree before each push.

## 8. Decided

**No consent step** (RYAN-DECISIONS 24, Ryan, 2026-09-30: "We don't need a
consent checkbox, this is a hobby project that will be used by myself
alone"). The route clones any clip it is given, and Part E's form has no
consent field.
