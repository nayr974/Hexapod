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
