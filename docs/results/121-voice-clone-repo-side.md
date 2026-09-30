# Task 121: the voice clone's repo side (task 119 Parts C, D and E)

Ryan, 2026-09-30, in the cloud session. He asked what could be done next from
a cloud session, and answered "all, in order". This is the first of the six
items. It builds the repository half of `docs/tasks/119-voice-clone-to-gx10-2.md`:
- **Part C:** the speech server's route;
- **Part D:** the brain's forwarder;
- **Part E:** the console's form.

Parts A and B are gx10-2's and are untouched here: reading upstream's
`openai_server` from the image, and moving the voice store out of the checkout.

- **Who and where:** a cloud Claude Code session, directly on `main` from
  `0257793`.
- **Repo only:** no box, unit, container or store was touched.

## 1. What was built

### 1.1 Part C: `POST /voices` and `GET /voices` on the speech server

**The logic lives in `deploy/tts-qwen3-vc/voice_store.py`** (new, standard
library only), so tests can drive it without the image. `run_server.py` serves
it with two routes.

**Refusals, all made before anything is written:**
- **422:**
  - an id outside `^[a-z0-9_]{1,64}$`, the brain's own `voice_id` slug (a
    test asserts every id the brain builds passes);
  - empty `ref_text`;
  - audio that is not RIFF/WAVE by its bytes;
  - invalid base64.
- **413:** a clip over 32 MiB (the brain's cap, asserted equal in a test), or
  a body whose `Content-Length` is over the cap. The body check happens before
  the body is read.
- **409:**
  - an existing id unless `replace` is exactly JSON `true` (a truthy `"yes"`
    or `1` is refused);
  - `ref_voice`, always. The robot's own voice is changed in the repo, never
    by an upload.

**The key.** The bearer middleware in `run_server.py` is OFF when
`TTS_API_KEY` is empty. This route writes to the box, on an address the LAN
can reach, so it checks for itself: with no key configured it answers 403.

**The write:**
- the clip goes first and `voices.json` second, each by temp file and
  `os.replace`;
- the whole read-modify-write runs under `_voices_lock`, the lock
  `/voice-seed` takes, so the file's two writers never interleave;
- if the `voices.json` write fails, the clip this call wrote is removed.

**Why file names carry the clip's hash** (`<id>-<sha8>.wav`,
`speakers/<id>-<sha8>.pt`). The running server holds the voice table it read
at startup, and our streaming wrapper builds a voice's clone prompt lazily
from that entry's clip and cached embedding. A replace that overwrote
`<id>.wav` or deleted its `.pt` could let the old process rebuild a prompt
from the NEW clip and the OLD words before the restart. So a registration
never writes or removes a file an existing entry names.
- A replaced voice's old clip and `.pt` stay on disk.
- `GET /voices` lists them as `orphans`, and removing them is a person's call.

**The answer:**
- `voice`, `bytes`, `ref_text_chars`, `replaced`;
- `speakable_now: false`, with the unit and the reason. The server reads its
  voice table at import, so a new voice is spoken after
  `tts-qwen3-vc.service` restarts.

**Nothing logs the clip or its words.** The one log line carries the id, the
byte count and the character count.

**An observation for Part A, not a finding.** The timed streaming wrapper
calls `openai_server._load_voice_clone_prompt` per request, from the entry in
`openai_server.voices`. That suggests a voice added to that dict in process
would be built on first use without a restart. Whether upstream's speech
endpoint looks voices up there at request time is what Part A reads from the
image. The route is written for the restart case, which is correct either
way.

### 1.2 Part D: the brain forwards (`brain/console/voice.py`)

**`POST /api/voice/clone`** keeps its multipart input and its local checks
(the slug, the words, the size, RIFF/WAVE, with the same statuses as before).
It then forwards the clip as base64 JSON to `POST <tts_url>/voices`, with the
key the brain already speaks with. Both are read from the RUNNING brain's
`config.voice`: `BRAIN_VOICE_TTS_URL` and `BRAIN_VOICE_TTS_KEY`.

**What comes back:**
- **Success:** gx10-2's answer, plus `forwarded_to`, `enabled: false` and
  `restart_required`, which names the gx10-2 unit and says it is not this
  console's to restart.
- **A refusal from gx10-2:** passed through with its status and detail.
- **An engine that does not answer:** 503 naming the address.
- **A brain with no TTS address:** 503.

**The ledger row** carries bytes, characters, the target, `replaced` and
`speakable_now`, never the words. A test asserts that the words are absent.

**Removed,** as the brief asks: the local write, `voices_dir`, `read_voices`,
`write_voices`, `DEFAULT_VOICES_DIR`, `CONTAINER_*` and
`CONSOLE_TTS_VOICES_DIR`. A fallback that writes where nothing reads is the
fault being fixed. `ConsoleAPI` and `mount_console` take `voice_post` (an
injectable poster) in place of `voices_dir`.

**`/api/health`** gains `voice_clone: {forwards_to, keyed}`.

### 1.3 Part E: the form (Settings › Voice)

**The form is drawn ONLY when `/api/health` carries `voice_clone.forwards_to`.**
A brain before Part D would write the clip on gx10-1, unread. On such a brain
the card says why there is no form.

**The form:** a WAV file, its words, a name, and "replace one of this name".
It sends `FormData` through `api()`, so the browser sets the multipart
boundary.

**The answer shown** is where the voice was stored, and that it is spoken
after gx10-2 restarts its speech unit, then chosen in the voice setting
above.

The Robot page's "Not built here" line for the clone now names what is left:
Parts A and B, which are gx10-2's.

## 2. Verified

**Tests:**
- **`tests/deploy/test_tts_voices_route.py` (17, new).** It imports the real
  `run_server.py` and drives it through its app. The one stand-in is
  upstream's `openai_server` (image-only): a bare FastAPI app, plus the two
  attributes `run_server.py` touches at import. None of these routes call
  into upstream.
  - Every refusal leaves the store byte-identical.
  - A replace leaves every file the old entry named untouched.
  - A failed `voices.json` write leaves the store as it was.
  - The write waits on `_voices_lock` held elsewhere.
  - An unkeyed server refuses with 403, and a keyed one with 401 for no key or
    a wrong key.
- **`tests/deploy/tts_server.py` (new helper)** loads that server for both
  sides. The brain's clone tests hand the console a poster answered by the
  speech server's own route, so the reader is tested against the writer's
  code.
- **`tests/contract/test_console_api.py`:**
  - forwarding end to end: nothing written on this side, the key sent, 409 and
    replace through the far side, and the ledger free of words;
  - a far side that is down, and a brain with no TTS address;
  - the `voice_clone` block, on the route's own answer and on
    `HealthMonitor`.
- **`tests/contract/test_console_spa.py`:** the form is gated. The gate
  precedes the route, and it returns before `FormData` is built.

**Mutation audit** (`bench/121/cloud/mutate.py`, `mutate.txt`):
- The unmutated run was green first.
- Each mutant drops its file's bytecode and pushes its mtime forward.
- **14 of 14 caught,** and all 5 files were sha256-identical afterwards.
- The first run caught 13. "Health omits the forwarder block" survived: the
  health test called `_voice_clone()` directly and never read `/api/health`'s
  answer. The route-level health test now asserts the block, and catches it.

**Headless look** (`bench/121/cloud/look_121.mjs` against `look_server.py`,
Chromium 141.0.7390.37, output in `bench/121/cloud/look/`):
- **The server:** the "speech box" is the real `run_server.py` app over a temp
  store, in-process. Two brains were served on 127.0.0.1: one with a voice
  config (:18798), and one without (`--old`, :18799).
- **The old brain:** no form, 0 inputs, and the card's reason.
- **The new brain:** the form (4 inputs), naming
  `http://192.168.200.2:8013/voices` "with the brain's speech key".
  - A 0.6 s clip sent as "Evening Voice" answered: stored as
    "evening_voice", spoken after `tts-qwen3-vc.service` restarts on gx10-2.
  - The same name again answered 409 from the far side.
  - With replace ticked it answered "(replacing the old one)".
  - The far store then held `evening_voice` → `/voices/evening_voice-1b4723f2.wav`
    beside the untouched `ref_voice`.
- No page errors.
- **Stopping the look servers.** Both were stopped by the PID holding each
  port's listening socket (found by its inode in `/proc/net/tcp`), and both
  ports then answered 000.

## 3. Gates

- **`make lint`:** ruff clean, and shadow-lint clean on 491 files (population
  `git ls-files`, with this task's new files staged).
  - The first lint was RED on one I001: the order of names in one import line
    of the new test file, left by a rename.
  - Ruff run on that file alone had passed, because ruff classifies
    `tests.deploy` differently from the path it is given. Fixed at the root, as
    `make lint` runs it.
- **The first `make test`** (03:56:08Z to 04:04:02Z) was green, 6,886 passed,
  but it was taken on the tree BEFORE that import-order fix. So it was retaken.
- **`make test`** on the final tree, 2026-09-30 04:04:21Z to 04:12:13Z:
  - **6,886 passed, 30 skipped, 1 xfailed, exit 0**, with zero anchored
    `^FAILED `/`^ERROR ` lines;
  - no file was written during the run;
  - the 30 skips are results 114 section 6's population.

## 4. For the boxes

- **gx10-1 (the brain):**
  - The console form and the forwarder are live after a gated brain restart.
  - Until then the old brain's `/api/health` has no `voice_clone`, and the
    form stays withheld, which is the correct state.
  - `CONSOLE_TTS_VOICES_DIR`, if set in the live env, is now ignored.
- **gx10-2 (the speech box):**
  - `POST /voices` is not to be used before brief 119 Part B moves the store
    out of the checkout. With today's mounts it writes into gx10-2's tree.
    The brief now says so, and says `voice_store.py` must be mounted beside
    `run_server.py` if Part B mounts that file alone.
  - Part A is still the first step: whether upstream can take a voice without
    a restart.
  - The unit needs `TTS_API_KEY` set for the route to accept anything.
