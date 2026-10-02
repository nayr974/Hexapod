# Task 119: a cloned voice reaches the speech box — results

Brief: `docs/tasks/119-voice-clone-to-gx10-2.md`. This file is gx10-2's half.

---

## gx10-2, window 1: Parts C and E land on the box (2026-10-01)

### Why a window at all

`deploy/tts-qwen3-vc` is **bind-mounted read-write into the running TTS
container** — read-only at `/voices` and read-write at `/config`, from
`docker inspect`:

    /home/ryan/repos/Hexapod/deploy/tts-qwen3-vc -> /voices  (ro)
    /home/ryan/repos/Hexapod/deploy/tts-qwen3-vc -> /config  (rw)
    /home/ryan/.cache/huggingface               -> /hf      (ro)

So on this box **the pull is the publish with no restart in it**: `git pull`
writes `run_server.py` and `voice_store.py` under a live server, and the server
reads `voices.json` from that same directory. gx10-1's units run from the working
tree under `Restart=on-failure`, which needs a crash to republish; this needs
nothing. The unit was therefore stopped before the pull rather than after.

### The window

    TTS stopped        2026-10-01T20:23:27Z   container gone, MainPID 0
    pulled             2026-10-01T20:23:43Z   395cdd64 -> 691478af, 46 commits
    TTS started        2026-10-01T20:24:00Z   MainPID 1841090, NRestarts 0
    /health 200        2026-10-01T20:24:01Z
    OUTAGE                           33 s

**Nothing else went down, established before the stop rather than hoped for.**
`systemctl --user show -p RequiredBy,BoundBy,ConsistsOf tts-qwen3-vc.service`
returned all three **empty**, and the unit's own `Requires=` names
`tier-b-qwen36-a3b.service` — so the dependency runs the other way and stopping
TTS pulls nothing with it. Both STT units, Tier B and its watchdog never left
`active`. Hearing was unaffected for the whole window; only the voice went.

### The hazard did not fire, and that is measured

| | before | after pull | after probes |
| --- | --- | --- | --- |
| `voices.json` sha256 | `2f7e1aab…cadbef` | **identical** | **identical** |
| bytes / mtime | 349 / 2026-09-23 04:11:44 | identical | identical |
| `speakers/ref_voice.pt` | root-owned, 37,045 B | untouched | untouched |
| dirty files in the mount | 0 | 0 | 0 |

What landed: `run_server.py` 17,763 → 21,052 B, `voice_store.py` new at 8,731 B,
plus `tests/deploy/test_tts_voices_route.py` and `tests/deploy/tts_server.py`.

### A systemd warning that was real and whose change was inert

The start printed *"The unit file … changed on disk. Run daemon-reload"* — the
installed unit is a `systemctl --user link` symlink into the tree, so the pull
rewrote it in place. **Not acted on reflexively.** The file was diffed first:
**13 added lines, every one a comment** (task 126's dated corrections), no
directive touched. Then the running process's argv was compared against the
unit's `ExecStart` flag for flag, then `daemon-reload` was taken *because the
content had genuinely changed*, and `MainPID` read 1841090 before and after with
`NeedDaemonReload=no`.

CLAUDE.md's pair, both halves in one event: a warning that fired for a real
change, and a change that needed no restart. Neither "reload because the warning
appeared" nor "skip because the directives look the same".

### The boundary rule: six refusals, each before anything is scheduled

`POST /voices` is a new input type reaching a server, so the rule is that a bad
shape is refused at the boundary and never scheduled. Driven against the live
route, the key read from the env file by a **non-executing parser** and never
printed, placed on a command line, or logged:

| payload | code | the route's words |
| --- | --- | --- |
| no auth at all | **401** | `Unauthorized` |
| not JSON | **400** | `the body must be JSON` |
| JSON but not an object | **400** | `the body must be a JSON object` |
| missing `id` and `ref_text` | **422** | `id must match ^[a-z0-9_]{1,64}$` |
| `audio_b64` not valid base64 | **422** | `audio_b64 is not valid base64` |
| oversize by `content-length` | **413** | `the body is 67108864 bytes; the cap is 44804778` |

And `voices.json`'s sha was **re-read after them** rather than inferred from the
code: unchanged. The missing-field case reaches `voice_store.validate()`, which
refuses before any write, so even the case that gets furthest writes nothing.

### Speech unchanged

One synthesis at the usual shape, voice `ref_voice`: **200, 115,244-byte RIFF
wav, 2,179 ms**.

---

## THE WELL-FORMED PROBE WAS REFUSED BY THE BRIEF ITSELF

The window's instruction ended "…and the stored file is where `voice_store.py`
says, **never under the checkout's tracked files**". As deployed those two
clauses cannot both hold:

    run_server.py:253   _VOICE_ROOT = Path(os.environ.get('TTS_VOICE_ROOT', '/config'))
    the unit's -e flags: HOME, TTS_API_KEY, HF_HUB_OFFLINE, TRANSFORMERS_OFFLINE
                         -> TTS_VOICE_ROOT is NOT set, so the root IS /config

`/config` is the checkout, mounted rw. `voice_store.register()` writes
`<id>-<sha8>.wav` into it **and atomically rewrites `voices.json`** — the file
the live server reads for its voice list, and the one this window had just
verified byte-identical three times.

**And task 119's own brief had already forbidden it** (`:181-186`, added
2026-09-30):

> **Until this part is done, `POST /voices` is not used:** with today's mounts it
> writes into gx10-2's checkout, which is the dirty tree this part exists to
> prevent.

So this was not a judgement call against a brief — **it was the brief, and the
step that asked for the probe had overtaken it.** The contradiction is worth
recording as its own finding because of where it came from: a correct, careful
instruction written one layer up from the file that already said no. The check
that caught it was reading `run_server.py:253` and the unit's `-e` flags before
sending a payload, rather than after.

Ruled the same hour: **the deployment gives way, never the rule.** No write into
the checkout. Part B lands as a second announced window.

---

## Window 2 is Part B, and the brief specifies it fully

The brief leaves no location open (`:156-186`): the store becomes
`~/.local/state/hexapod/tts-voices/`, seeded once from the repo's `voice.wav`,
`voices.json` and `speakers/` with sha256 recorded before and after; the unit's
`/voices` and `/config` mounts point there; `run_server.py` is mounted as a
single file **with `voice_store.py` beside it**, because it imports that module
from its own directory and a lone file-mount would fail at import (`:174-178`);
`TTS_VOICE_ROOT` points at the new root; the repo copy becomes the seed and not
the live store. `make units-install` is **never** used — the unit's own header
forbids it, and the edit is to `deploy/gx10-2/tts-qwen3-vc.service`.

Ordered after gx10-1's brain restart, because that restart's readiness barrier
waits on this TTS and a second stop under it would hold the robot.

---

## The union re-gate, and a "3 against 2" that was two different quantities

Window 1's own gate went red on two DST tests — `tzdata 2026c` has no
America/Vancouver transition after **2026-03-08** (British Columbia's permanent
DST in the data), so a test asserting two transitions *next year* is permanently
false, and `zoneinfo` here reads `/usr/share/zoneinfo` because the Python
`tzdata` package is not installed. gx10-1 confirmed it independently on its box
and took the fix (the year pinned to 2025). Re-gated on the union at `d726dbb7`:

    make lint         clean, 503 tracked files
    make test         7002 passed, 23 skipped, 2 deselected, 1 xfailed
    make test-orders  3 orders, 7002 each, 0 anchored FAILED/ERROR, EXIT=0
                      ~/bench-archive/119/orders_20261001T223359Z.log

**`make test` now runs the replay cases in a second invocation, and the two boxes
reported 3 skipped against 2 selected. Both were right.** `-m replay` selects
**exactly 2** — only `tests/replay/test_perception_gate.py:160` carries the
marker, parametrised over the two sequences. The third SKIPPED line is

    tests/rules/test_perception_sev.py:81  — pytest.importorskip("cv2")

a **module-level import skip, which fires before the marker expression is
applied**, so pytest lists it in the skip summary of a `-m replay` run although
the marker never selected it. The arithmetic settles it without relying on anyone's
reading of pytest: **3 not-deselected + 7,025 deselected = 7,028**, the same 7,028
items the first invocation collected. Had selection been 3, the deselected count
would read 7,025 against 3 *selected*; instead the third sits outside deselection
entirely.

So nothing is missing between the boxes, and the entry worth keeping is the
distinction rather than the third test's name: **"3 skipped" and "2 selected" have
the same units and answer different questions**, and comparing them across boxes
reads as a missing test.

**B.8's diff path is on from this commit.** gx10-1 committed the healthy-stderr
baseline, verified here **by its bytes rather than by the commit** — 826 bytes,
sha256 prefix `763a40a4588f6103`, matching `HEALTHY_STDERR_BYTES` and
`HEALTHY_STDERR_SHA16` in the gate. A rebase rewrites a hash and not a file, which
is why the file was the thing checked.

### One correction to this file's own picture

Window 1 was taken while the record elsewhere said the robot had been muted by the
33rd phantom double-tap at 2026-09-28T12:20:18.466Z (`writer: brain.body`). As of
gx10-1's 22:38Z restart, `state.mute`'s last write is
**2026-09-29T18:47:55.292Z, `writer: brain.console`** — a day later and from the
console. So the glitch muted the robot, and then something at the console muted it
again; the mute standing during these windows is **not** the bug's parity. Noted
here because "still stuck on a glitch" and "muted deliberately" want different
conversations with Ryan.

It also makes window 2 cheap — 0 runs since the restart, so there is no turn to
lose — and that is not a reason to take it less carefully. A muted mic is the
**fifth free zero**: "no non-terminal run" reads identically on a muted box and a
healthy idle one, so window 2 leans on direct reads (`is-active`, the `/health`
codes, the before/after shas) and not on that clause.

---

## gx10-2, window 2: Part B — the store leaves the checkout (2026-10-01)

    STOP        2026-10-01T22:55:32.210Z
    START       2026-10-01T22:55:34.144Z
    HEALTH 200  2026-10-01T22:56:16.632Z
    OUTAGE      44.4 s     MainPID 2006510, NRestarts 0

The 42 s between start and health is **the unit's own ExecStartPre readiness
chain**, not a hang: `systemctl start` blocked on it and `/health` answered 200 on
the *first* poll after it returned. The unit was serving, not merely active. Worth
recording because gx10-1's `wait-engine.sh tts` barrier can sit that long on a
healthy start and is distinguishable from a dead engine only by how long it waits.

### Ryan spoke inside the window, and the record says so

Three turns at **22:55:36Z, 22:55:38Z and 22:56:11Z**, all inside
22:55:32Z–22:56:16Z: the emotion animation played and the chat log showed the
turn, and **no speech came out**, because the container was down and the brain's
request was refused. The first turn after, **22:56:51Z, spoke for 25 s through the
new mounts with every clause clean** (gx10-1's read). So the silence was the
window and not the mounts, established from his turn stamps against the unit's
rather than from anybody's confidence.

**An instrument note from the same minute.** My first look for those requests used
`journalctl --user -u tts-qwen3-vc`, which carries systemd's own lines and showed
none — the server's access log goes to **docker's stdout**, so `docker logs` is the
stream. Nine `POST /v1/audio/speech` all **200** were there. Reading the wrong
stream and finding nothing looks exactly like reading the right stream and finding
nothing.

### What changed: nine directive lines

    -e TTS_VOICE_ROOT=/config                                     added
    -v ~/.local/state/hexapod/tts-voices:/voices:ro               was the checkout
    -v ~/.local/state/hexapod/tts-voices:/config:rw               was the checkout
    -v .../deploy/tts-qwen3-vc/run_server.py:/srv/run_server.py:ro    added
    -v .../deploy/tts-qwen3-vc/voice_store.py:/srv/voice_store.py:ro  added
    python3 /srv/run_server.py                            was /config/run_server.py

Diffed with comments excluded, so the count is the change and not the prose.
`voice_store.py` is mounted **beside** `run_server.py` because the latter does
`import voice_store` from its own directory and a lone file-mount fails at import
(brief `:174-178`). The way back — the four `-v` lines and the ExecStart path to
restore, and that the new store may stay because the repo copy is the untouched
seed — is written into the unit's header. `make units-install` not used; the
unit's own header records the day it overwrote three overlays.

From `docker inspect` on the running container, and `TTS_VOICE_ROOT` read from the
running process as that one name:

    ~/.local/state/hexapod/tts-voices -> /voices (ro)  and  /config (rw)
    .../run_server.py -> /srv/run_server.py (ro)
    .../voice_store.py -> /srv/voice_store.py (ro)
    dir-mounts of the checkout: 0
    TTS_VOICE_ROOT=/config

**Seed verified byte-for-byte before the switch**: `voice.wav` `3833d22d…`
464,684 B, `voices.json` `2f7e1aab…` 349 B, `speakers/ref_voice.pt` `00fa8b55…`
37,045 B.

### The well-formed probe

    POST /voices  200   probe_119, clip 12,844 B, ref_text 31 chars
    stored        ~/.local/state/hexapod/tts-voices/probe_119-44920737.wav
    new root's voices.json   349 -> 588 B      CHANGED
    tracked voices.json      2f7e1aab… 349 B   UNTOUCHED
    git status deploy/tts-qwen3-vc/            0 dirty

### `speakable_now: false` IS WRONG, and that answers Part A

The route's reply said the voice is spoken "after the unit restarts". It spoke
**immediately, no restart**. And a 200 was not taken as proof — the same text
through both voices, with a determinism control:

| voice | bytes | sha12 |
| --- | --- | --- |
| `ref_voice` | 215,084 | `f0bb5e0fa53d` |
| `probe_119` | 295,724 | `f542b86c2c0a` |
| `ref_voice` again | 215,084 | `f0bb5e0fa53d` |

`ref_voice` byte-identical twice makes synthesis deterministic for a fixed
text+voice, which is what makes the middle row evidence: different bytes, so the
new voice was genuinely used and not silently replaced by a fallback.

**So upstream's `openai_server` does re-read its voice table after startup.** The
unit's header carried that as `[UNVERIFIED, 2026-09-30 (task 126)… Brief 119 Part
A reads it. Until then this is a claim, not a fact.]` It is now a fact, in the
**opposite direction** from the assumption, and both `speakable_now: false` and the
`restart` advice in `run_server.py`'s reply are over-cautious.

### Three findings the probe produced

**1. The container writes root-owned, mode 0600 — an operability regression the
move introduced.** Under the old mount the files were ryan's; `voices.json` came
back `-rw------- root root` and **could no longer be read** by the operator: no
sha check, no inspection, no backup, without root this box's worker does not have.
The directory is still ryan's, so unlink works and read does not. Wants a `--user`
on the `docker run` or a umask, which is a unit change and therefore its own
window.

**2. MY OWN ERROR, caught by the route's own report.** Cleaning up, I ran `rm` on
the probe's `.wav` without thinking that the index would not follow — **one of two
files that are one record**. `GET /voices` reported it honestly as
`probe_119 … clip: false`. The store was then restored to **exactly its seeded
state**: the root-owned `voices.json` unlinked, the tracked seed copied back, the
probe's embedding removed. All three files byte-identical to the seed and
ryan-owned again; `GET /voices` reads `voices: ['ref_voice']`, `orphans: []`. That
`GET /voices` reports `clip` and `orphans` at all is what made the mistake visible
in one call.

**3. A removed voice answers 200 with a 44-byte render**, a header and no audio,
rather than 404. A silent success in the convincing-zero family. Recorded, not
chased.

### Speech unchanged, byte-identically

After all of the above, `ref_voice` on the same text returns **215,084 bytes,
sha12 `f0bb5e0fa53d`** — the same bytes as before the probe sequence. Not "a 200":
the same audio.

---

## gx10-2, window 3: `--user 1000:1000` and the four follow-ups (2026-10-02)

    STOP        2026-10-02T02:46:10.658Z
    START       2026-10-02T02:46:12.545Z
    HEALTH 200  2026-10-02T02:46:56.076Z
    OUTAGE      45.4 s     MainPID 2250263, NRestarts 0

### The close was five steps, and the order is the finding

**Steps 1 and 2 would both have passed on a box that could not write.** The image's
own files are root-owned, so a container that cannot write where it needs to still
starts and still answers a health probe. So:

| | check | what it proves |
| --- | --- | --- |
| 1 | `/health` 200 | the process is alive |
| 2 | synthesis 200, **215,084 B, sha12 `f0bb5e0fa53d`** | it can READ the store — and the same bytes as before all three windows |
| 3 | `POST /voices` 200, `speakable_now: true` | **it can WRITE** |
| 4 | the written files are `ryan ryan`, `sha256sum` succeeds | it wrote as the owner, which was the point |
| 5 | store byte-identical to seed | nothing of the probe survives |

That ordering is gx10-1's generalisation applied literally: **test the operation the
change could break, not the operation that proves the process is alive.** `/health`,
`attached: 0` and a 200 with plausible audio are three instances of one fault — a
reading that answers a question nobody asked.

`docker inspect` reads `User=1000:1000`. **Window 2's defect is closed and
measured**: `voices.json` came back `ryan ryan` and the owner could read it, where
after window 2 it was `root root` and `sha256sum` on it failed.

**A precision, because the fix is narrower than it looks:** `--user` changed
**ownership, not mode**. The files are still `-rw-------`. Sufficient, since the
owner was who was locked out, but anyone expecting group-readable writes needs a
umask and will not get it from this line.

### The four follow-ups, landed at f2576306

1. **`speakable_now` is true and the restart advice is gone.** `UNIT` and
   `RESTART_REASON` were *removed* rather than left unused, because
   `RESTART_REASON`'s text was the disproved claim itself. A dead constant whose
   words are wrong is worse than no constant: the next reader believes it.
2. **The docstring states that synthesis does not validate the voice id**, with the
   measurement. Planning ruled the real fix onto the brain's side rather than a
   middleware reading request bodies on the 20 ms synthesis path, whose failure
   mode is every request hanging.
3. **`--user 1000:1000`**, verified above.
4. **`orphan_embeddings`**, earned by my own window-2 mistake, and **fired live**:

       entry removed, stray embedding left:  ['probe_user-8a7c2e60.pt']
       stray removed:                        []

   **And a near-misreport worth more than the field.** With the index entry still
   present it read `[]` — **correctly**, because an embedding a live entry names is
   not an orphan. The orphan condition needed the entry removed first. Stopping at
   the empty list would have had me filing my own new field as broken, which is the
   convincing-zero fault pointed at an instrument I had just written.

### Two cross-box notes from the same hours

**The console needed no code change**, and that is the record of tolerance paying:
`console/voice.py:255` is `if not body.get("speakable_now")` and `:256` is
`body.get("restart") or {}`, so flipping the field and dropping the block could not
break it. The test and the module docstring were mine to change, because splitting
a measurement from the sentence describing it across two receipts would have left
the file contradicting the route for a window — the fault this very commit removed
from `voice_store.py`.

**The version has a FOURTH place and it is generated.** `body` 0.8.6 landed in
`__init__.py`, `pyproject.toml` and `test_import_smoke.py`'s pinned `VERSIONS`
(three places, and gx10-1's report is that the third is the one that noticed) — but
not in `uv.lock`, where the editable member's version also lives. The first
`uv run` on that tree regenerates it and leaves a dirty tree: here it refused a
push with *"cannot pull with rebase: You have unstaged changes"* on a file nobody
had touched. Checkable rather than asserted: `git log -1 -- uv.lock` was
`4cf1e3b9`, the **0.8.5** bump, which *did* carry the lock. **The generated place
is the one no pinned literal can catch, because nothing asserts it** — it simply
stops a push on a box that did not make the change. Both boxes diagnosed it within
minutes and git dropped the duplicate commit.

### Task 119 on gx10-2: three windows

    window 1  33.0 s   Parts C and E land; the store still in the checkout
    window 2  44.4 s   Part B: the store leaves the checkout
    window 3  45.4 s   --user 1000:1000 and the four follow-ups

Ryan lost three turns, all inside window 2 (22:55:36Z, 22:55:38Z, 22:56:11Z), read
from his turn stamps against the unit's. The first turn after spoke for 25 s.
`ref_voice` renders the same 215,084 bytes, sha12 `f0bb5e0fa53d`, before and after
all three.
