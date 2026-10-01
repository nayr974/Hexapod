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

