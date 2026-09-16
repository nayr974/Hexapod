# Task 40 results: the shell as the robot's app, and the phase's close

Brief: `docs/tasks/40-thin-body-app-slice-4.md` at `254a454`. Raw under
`bench/40/gx10-1/`. Started 2026-09-16T02:08:42Z (gx10-1 UTC).

**The robot at this slice's start**: `body` **0.5.1** (installed
2026-09-15 23:05:07Z, sha256 `9cca2baf…d47d9b`), the shell is the running app
with motion, camera and audio on and the camera's jpeg sink at 15 fps, the
self-heal is disarmed, and the `.env` carries four `BODY_*` keys at 12,999
bytes, sha256 `919074db…`.

---

## E.3 carried forward: the inherited number, and the file it was cited from

**Taken first because it is a read and costs nothing**, and because results 39's
close named it the one inherited figure nobody had ever checked: *"whether the
256 ms dmix patch is still on `/etc/asound.conf`"* — the number every buffer
argument in results 39 Part D rests on.

**`/etc/asound.conf` DOES NOT EXIST on the robot.**

    ssh pollen@10.0.0.43 'ls -l /etc/asound.conf'
    ls: cannot access '/etc/asound.conf': No such file or directory

The configuration is in **`~/.asoundrc`** (i.e. `/home/pollen/.asoundrc`), and
**the number is right**:

| device | type | `period_size` | `buffer_size` | `rate` | buffer in ms |
|---|---|---|---|---|---|
| `reachymini_audio_sink` | `dmix` | 1024 | 4096 | 16000 | **256.0** |
| `reachymini_audio_src` | `dsnoop` | 1024 | 4096 | 16000 | **256.0** |

4096 frames ÷ 16000 Hz = **256 ms** exactly, and the period is 64 ms. Both the
sink the shell writes to and the source it reads from are the shared-access
plugins, not `hw:0,0` direct — which is what lets the daemon and the app hold
the device at once, and is the mechanism behind the old app's *"already
present in apps_venv"* audio arrangement.

**So the figure was correct and its citation was not**, which is the part worth
recording. Nobody had opened the file; had the number been wrong, the citation
would never have caught it, because the path it named has never existed on this
robot. An inherited number cited from a file that is not there is a reader with
no writer wearing a filename — the slice's own fault family, found one more time
in its own prose.

**Also read, and it changes nothing here but is worth knowing**: ALSA on this Pi
also carries PipeWire's drop-ins (`/etc/alsa/conf.d/50-pipewire.conf` and
`99-pipewire-default.conf`), while `~/.asoundrc` sets `pcm.!default` to
`hw:0,0` directly. The shell never asks for `default` — it names
`reachymini_audio_src` and `reachymini_audio_sink` explicitly
(`config.py`'s `mic_device`/`speaker_device`) — so the default's disagreement
with PipeWire is not on any path the shell uses. It would be on the path of
anything that opened `default`.

---

## The robot went half-deaf, and it was a mixer control nothing of ours reads

Ryan, 2026-09-16 ~03:40Z: *"after a period of absence… the robot answers when I talk.
However, immediately after if I try to reply to it again it does not pick up my
subsequent speech. It seems then deaf for tens of minutes."*

### What the record said

**The VAD had produced no event since 2026-09-15T21:50:41Z** — the last line of
results 39 F.2. Every turn after it ended by **`partial_stall`**, never by
`silence:`:

| hour (UTC) | `silence` | `partial_stall` |
|---|---|---|
| 09-15 19 | 10 | 2 |
| 09-15 20 | 15 | 39 |
| 09-15 21 | **4** | 39 |
| 09-15 22 → 09-16 03 | **0** | 43 |

`partial_stall` is the fallback: it catches an utterance only when STT emits a
partial and then goes quiet long enough for the stall timer. So the robot answered
sometimes and ignored him otherwise — his "tens of minutes", exactly.

**Ruled out with reads, not reasoning**: zero `speech_dropped` rows and every gate
row `admit: 1` (nothing was heard and refused); the mic path healthy — 312 MB sent,
`blocks_dropped_full 0`, `dropped_muted 0`, `muted false`, 32,047 B/s; the orphan
latch **not** implicated (`orphans_cleared: 1`, `why: "no audio within the unstarted
bound"` — **0.5.1's 15 s bound fired in production and cleared it**, which is that
untested rule exercising itself); and the model fine — `load_vad` builds and
responds offline on this box. **STT found speech in the same bytes Silero rejected**:
90 partials, 27 finals.

### The cause, dated to the second and attributed

    amixer -c 0   'Headset',0   Capture 0 [0%] [-60.00dB] [on]   (both channels)
    /var/lib/alsa/asound.state (2026-09-09): value.0 60, value.1 60, dbvalue 0

The live mixer sat **sixty decibels below its own saved state**. The daemon's route
agreed: `GET /api/volume/microphone/current` → **`{"volume": 0}`**, where my own
transcript has it at **100 at 2026-09-15T19:24:12.847Z**.

**The daemon's access log dates the change and names the route:**

    2026-09-15T20:44:25Z  10.0.0.32  POST /api/volume/set              200
    2026-09-15T20:44:27Z  10.0.0.32  POST /api/volume/microphone/set   200
    2026-09-16T04:17:21Z  10.0.0.32  POST /api/volume/microphone/set   200   ← the restore

`10.0.0.32` is **a machine on Ryan's LAN, through the dashboard route** — not
gx10-1, which appears in the same log as `192.168.88.1` doing my two GETs at 19:24.
**Nothing of ours touches that API**: `brain/`, `body/` and `perception/` contain no
reference to `api/volume`, `volume/microphone` or `set_microphone`, and neither did
the old app.

### Why it took two hours to bite, and why my own publish looked guilty

The change landed at **20:44:27** and the VAD went on working until **21:50:41** —
through the whole of F.2. The shell's capture stream had been open since 20:09:34,
*before* the change. **The next time it opened a new stream was 22:47:26: my own
0.5.0 app restart.** The first hour with zero `silence` ends is the 22:00 hour.

So the gain applied to the next stream, not the running one, and **my restart is
what applied someone else's earlier change.** The diff had already cleared that
publish — it touched nothing between `on_binary` and the endpointer, and `vad.py`
and `turn_end.py` have not changed since 2026-09-11 — but without the diff it would
have been the obvious culprit, and it was innocent.

### The measurement, on his voice, in his room

| | loudest 1 s window | peak | whole capture |
|---|---|---|---|
| **before**, mic 0 %, 10 min (04:05–04:15Z) | rms 0.00024, **−72.6 dBFS** | **33** of 32768 | −85.5 dBFS |
| **after**, mic 100 %, 2 min (04:19–04:21Z) | rms 0.19975, **−14.0 dBFS** | 32768 | −28.3 dBFS |

**Peak ratio 992.9× = 59.9 dB**, against a control that moved sixty. The old app's own
hardware audit (`RRRobot/robot/docs/audio-hallucination-filtering.md:1673`,
2026-06-10) records *"ALSA capture pinned at max… quiet-room ambient peak RMS ≈
70–290"* — the before capture peaked at **33** across ten minutes with him talking.

Not clipping: 72 samples of 1,920,000 at or near full scale, **0.0037 %**.

### The pass

    04:23:39  VAD speech_end (0.67 s voiced)  →  turn ended (silence:0.35): 'Jumbo'
    04:23:56  VAD speech_end (1.25 s voiced)  →  turn ended (silence:0.35): 'The remodel lies'
    04:24:15  VAD speech_end (2.14 s voiced)  →  turn ended (silence:0.35): "You're lying about not hearing me"

First `silence:` ends in **six and a half hours**. Raw under `~/bench-archive/40/`
(`ryan-10min-0405Z.raw`, `after-gain-0419Z.raw`, `ambient-probe-0353Z.wav`) — **these
are recordings of Ryan's room, taken for this measurement**, and they are kept off
`bench/` deliberately.

### The Pi-side item this earns

**Nothing of ours asserts the capture gain at start, and nothing reports it.** A
robot whose ears depend on a mixer value no component reads is a robot whose hearing
is a function of history — the eyes' rule (results 38 F.28), one layer lower. The
shell should read the capture gain at start and either assert it or put it on
`/status` beside the mute and the volume that are already there. Until it does, the
only instrument that catches this is a person asking *"is it hearing me now"* six
hours later. **Task 40's list, next wheel.**

Silero's threshold is **absolute** (0.5 on the model's own probability), while STT
normalises — so of the two consumers of one audio stream, only one degrades
silently. That asymmetry is why the fault presented as *intermittent hearing*
rather than as *no hearing*.

---

## Part A.2: the pull at 15 measured against the pull at 8

Both in one session of one shell, `body` 0.5.1, camera sink at 15 fps, ten minutes
each. `bench/40/gx10-1/partA/{at-8hz,at-15hz}.txt`, each number with the command
that produced it.

| | 8 Hz (03:42–03:52Z) | 15 Hz (04:26–04:36Z) |
|---|---|---|
| `pull_hz`, from the live `tick_started` row | 8.0 | **15.0** (`max_pull_hz` 15.0) |
| `in_hz` | 7.99–8.01 | 14.75–15.00 |
| `fresh_hz` | 7.21–7.64 | **10.71–11.30** |
| **`frames_fresh / frames_in`** | **0.900–0.954** (median 0.917) | **0.720–0.753** (median **0.746**) |
| `faults.overruns` per 60 s | 0–1 | **0–16, 58 in ten windows** |
| `stages.total` p95 | 40.8–49.1 ms (slot 125 ms) | 39.2–55.2 ms (**slot 66.7 ms**) |
| `fetch` p95 | 17.3–18.3 ms | 17.0–18.1 ms |
| shell CPU on the Pi | **41.9 %** of one core | **43.2 %** |
| shell RSS | 155 MB | 154 MB |
| `camera` / `dark` / `errors` / store failures | ok / 0 / 0 / 0 | ok / 0 / 0 / 0 |

**THE GATE IS NOT MET.** Part A's own gate is *"92 percent or more fresh polls at a
tick no worse than results 38's"*. At 15 Hz the pull gets a fresh frame on **74.6 %**
of polls, and it accrues overruns the 8 Hz pull did not.

**But the raise is not worthless, and the two readings must not be confused**:
fresh frames per second went **7.32 → 11.11, up 52 %**, for **1.3 points of one
core** on the Pi. More frames arrive; a smaller fraction of polls carry one.

**And the number that actually decides it**: the encoder is not serving 15. Results
38 measured `jpeg_sink` at 14.70 Hz on a shell doing camera and little else; this
shell is also running motion at 44 Hz, the body-follow consensus, audio and the
voice socket. At 11.1 fresh frames a second the pull at 15 is **asking for frames
faster than they are made** — which is the exact condition `MAX_PULL_HZ` exists to
refuse, now met from the other side.

**So A.3 is indicated by the brief's own rule** — *"the stream is measured only if
the pull at 15 cannot reach the encoder's rate"* — and it cannot. What A.3 must
settle first, before any H.264 branch: **whether the encoder's rate fell because the
shell is now doing everything at once**, which is a cheaper question than a new
transport and is answered by reading `jpeg_sink` on this shell rather than by
building anything.
