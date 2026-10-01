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

> **DATED CORRECTION, 2026-09-25 (task 111 A.1): THE FILE READ ABOVE STANDS;
> THE NUMBER EVERY BUFFER ARGUMENT USES DOES NOT.** Kept as written, because
> the read was real and so was the citation fault it found. What follows is
> what body **0.8.3** established on **2026-09-24** and what it does to the
> arguments that rest on this section.
>
> **The app does not see 256 ms. It sees 64 ms.** The running shell reports
> `audio_detail.backend.output_latency_s = 0.064` on `/status`
> (2026-09-24T00:0xZ) — PortAudio's own `stream.latency` for the stream the
> app opened. The correction is carried in the source at
> `body/src/body/shell/audio.py:67-80` ("THE 256 ms FIGURE WAS CORRECTED ON
> 2026-09-24 (body 0.8.3)") and again at **`:717-739`** ("HOW DEEP THAT BUFFER
> IS, CORRECTED 2026-09-24"), landed in `9a6ba7d0`, "body 0.8.3: the per-reply
> speaker record, the underrun line, and the 256 ms correction". (Note the
> second citation: `docs/results/111-phase-5-carried-items.md` gives it as
> `:712-726`; at HEAD `39458ba3` the block runs `:717-739`.)
>
> **The two readings do not contradict each other, and that is the point.**
> The table above is the `~/.asoundrc` DECLARATION: `buffer_size 4096` at
> 16 kHz = 256 ms of ring, `period_size 1024` = 64 ms. 0.064 s is exactly that
> period. So the ring is as deep as this section read it, and the depth the
> app is entitled to reason with is one period, a **quarter** of the figure
> every argument took.
>
> **What moves.** results 39 D.1 arm 3 says the deployed `pushed - buffered`
> model "over-claims by 0.256 s, more than 5× its own 50 ms constant": on the
> app's own reading it over-claims by **0.064 s**, about 1.3× that constant.
> D.2's "up to 3 s apart" keeps its mechanism — the send queue, not the device
> — with 0.256 replaced by 0.064. No behaviour moves: `DevicePosition.played_samples`
> reads the device and never used the figure, which is why this is a
> docstring-and-record correction and not a fix.
>
> **What is still open.** HEAD's own docstring (`audio.py:727-739`) records
> rules 19.7 as **unresolved**: `output_latency_s` says nothing about which
> `buffer_size` line is in force today, and the three readings that would
> settle it (`/etc/asound.conf` and `~/.asoundrc` on the Pi, and
> `/proc/asound/card*/pcm*p/sub0/hw_params` while the app speaks) need a shell
> on the robot. So "THE THIRD IS CLOSED" in row 20 below is true of the
> 2026-09-17 read of the config file and **not** true of the question the row
> names.
>
> **How this was established**: `body/src/body/shell/audio.py` and
> `body/pyproject.toml` (body is **0.8.4**) read at HEAD `39458ba3` on
> 2026-09-25; the 0.8.3 commit found with `git log -S"THE 256 ms FIGURE WAS
> CORRECTED"`. Nothing was sent to the robot for this correction and no shell
> was taken on it.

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

### A.3 step 1: the encoder did not slow down, and the gate rewards polling slowly

**Read on the running shell, 06:01–06:02Z, with everything on** — motion at 44 Hz,
the body-follow consensus, audio, the voice socket:

    body.camera: jpeg_sink 164 frames / 10.0s = 16.4 Hz
    body.camera: jpeg_sink 162 frames / 10.0s = 16.2 Hz
    body.camera: jpeg_sink 146 frames / 10.0s = 14.6 Hz
    body.camera: jpeg_sink 131 frames / 10.1s = 13.0 Hz
    body.camera: jpeg_sink 143 frames / 10.0s = 14.3 Hz
    body.camera: jpeg_sink 143 frames / 10.1s = 14.2 Hz
    body.camera: jpeg_sink 146 frames / 10.1s = 14.5 Hz

**13.0–16.4 Hz, median ≈ 14.4.** Results 38's 14.70 Hz on an idle shell **stands
under full load**. The encoder did not fall, and the hypothesis that it had is
refuted before anything was built on it.

**Which means 11.1 is not the encoder's rate.** The shell's own frame sequence says
so directly — `last_seq` deltas from the same `tick_summary` rows that gave the
fresh counts:

| | shell produced (seq/s) | perception saw (`fresh_hz`) | captured |
|---|---|---|---|
| 8 Hz pull | 14.20–15.57 | 7.21–7.64 | **49 %** |
| 15 Hz pull | 13.99–15.75 | 10.71–11.30 | **74 %** |

**The shell produces ~14.9 frames a second in both configurations.** At 8 Hz
perception cannot see more than 8 of them and catches 7.3. At 15 Hz it could in
principle catch all 14.9 and catches 11.1.

### The gate and the frames pull in opposite directions

A poll cannot capture what it does not ask for, and asking at the production rate
does not capture it either — because **both rates jitter**. The sink ranges 13.0 to
16.4 Hz over 10 s windows; the pull is regular. When production momentarily exceeds
the poll, frames are overwritten unseen; when it falls below, polls return repeats.
Both reduce the count, and at 15 against 14.9 we measured **74 %** where a perfectly
regular producer would have given 99 %.

So the two readings the brief asks for move against each other:

| poll | distinct frames captured | fresh fraction | the brief's 92 % gate |
|---|---|---|---|
| 8 | 7.3 (49 % of those made) | 91 % | **PASS** |
| 15 | 11.1 (74 % of those made) | 75 % | fail |
| ~25 (not run) | approaching 14.9 | ~60 % | fail |

**The 92 % gate rewards polling slowly.** A pull at 11 would read ~95 % fresh and
capture *fewer frames than 15 did* — it would pass the gate by asking for less. That
is worth saying plainly because it was nearly the decision: *"set the pull to the
encoder's measured rate with everything on, about 11"* reads 11.1 as the encoder's
rate, and 11.1 is what a 15 Hz poll captured of a 14.9 Hz source.

### What this says about A.3, against my own expectation and planning's

**A polling transport cannot have both.** To capture nearly every frame the poll must
run well above production, which drives the fresh fraction down by construction; to
hold a high fresh fraction the poll must run below production, which discards frames
the encoder already paid for. **A push does not alias**: each frame is sent once, as
made, and both numbers go to one.

That is an argument *for* the section-9 branch rather than against it, and it is the
opposite of what both sessions expected going in. It is not yet a recommendation —
the wedge row's own warning ("adding an H.264 branch wedges the Reachy's camera
pipeline") is a measured risk against a measured benefit of about **3.8 frames a
second**, and 11.1 may simply be enough for tracking. **Results 38 is the place that
answers "enough"**, and until it does, the honest position is that the pull rate is a
choice between two numbers that cannot both be maximised, not a number to be tuned
until the gate passes.

### Part A's gate, rewritten — and why the original wording measured the wrong thing

**The brief's wording was**: *"92 percent or more fresh polls at a tick no worse than
results 38's."* **That is the wrong quantity**, and this window is what showed it.

`frames_fresh / frames_in` is a property of **the poll**, not of the feed. It rises
when the pull asks for less and falls when it asks for more, and it reaches 1.0 in
the limit of asking for nothing. A gate on it alone is satisfied by slowing down: a
pull at 11 would have read about 95 % and delivered **fewer frames than the 15 that
failed**. The number perception actually consumes — the number results 38's tracking
work moves on — is **distinct frames per second**.

**The gate is therefore read as: captured frames per second, at overruns near zero.**
The fresh fraction stays in the table as the diagnostic it is (it tells you how much
of the poll is wasted on repeats, which is a cost in fetches, not in frames), and the
92 % is recorded as the brief's original wording with this paragraph as the reason it
moved. Planning is amending the brief with the same sentence.

**The cost of a wasted poll is one fetch**: `fetch` p95 sat at 17.0–18.3 ms in every
configuration, unchanged by the rate. A repeat costs that and nothing downstream —
`decode` only runs on a fresh frame (`n` in the stage table equals `frames_fresh`,
not `frames_in`). **`faults.overruns` is the cost that decides against going higher**,
because an overrun means the tick did not fit its slot and the loop resynced.

### The wedge row, closed by measurement

Section 9's row — *"Adding an H.264 branch wedges the Reachy's camera pipeline"* — is
**closed without building one**, and the closing sentence is planning's:

> *A push would capture every frame; the poll captures 74 % of 14.9 and that exceeds
> the rate at which the tracking gate was met.*

The supporting numbers: results 38 met the Phase 5 tracking gate — *"tracking feels
no worse than today"*, on Ryan's own judgement — while perception was capturing
**7.3 distinct frames a second**. Tonight's poll captures **11.1 at 15 Hz**, and the
hunting that motivated two windows of tuning **collapsed at proper edge sampling**
(results 39 F.3: clean-subset reversal rates 24 / 29 / 25 / 30 % across the four
bands, where window 4 had claimed a doubling beyond 30° on n = 17 and 8). So the feed
is already above the rate at which the only human judgement on tracking was given.

**The H.264 push stays a later item, with both halves written beside it**: a measured
benefit of about **3.8 frames a second** (14.9 produced against 11.1 captured), and
the row's own measured risk, which is that the branch has wedged this pipeline
before. It is not built in this slice.

### Part A, the three rows as one table

Ten minutes each, one session, one shell (`body` 0.5.1), camera sink at 15 fps
throughout, `bench/40/gx10-1/partA/at-{8,15,14}hz.txt`. **The gate is captured frames
per second at overruns near zero**; the fresh fraction is the diagnostic beside it.

| | **8 Hz** | **15 Hz** | **14 Hz** |
|---|---|---|---|
| `pull_hz`, from the live `tick_started` row | 8.0 | 15.0 | **14.0** |
| `in_hz` | 7.99–8.01 | 14.75–15.00 | 13.89–14.01 |
| **CAPTURED frames/s (`fresh_hz`)** | **7.32** | **11.11** | **10.77** |
| of the ~14.9 the shell makes | 49 % | 74 % | 72 % |
| fresh fraction (diagnostic) | 0.917 | 0.746 | **0.762** |
| **`faults.overruns` per 10 min** | 1 | **58** | **7** |
| `stages.total` p95 | 40.8–49.1 ms | 39.2–55.2 ms | **36.4–48.4 ms** |
| slot | 125 ms | 66.7 ms | 71.4 ms |
| `fetch` p95 | 17.3–18.3 ms | 17.0–18.1 ms | 17.0–18.2 ms |
| shell CPU on the Pi | 41.9 % of a core | 43.2 % | — |
| `camera` / `dark` / `errors` / store failures | ok / 0 / 0 / 0 | ok / 0 / 0 / 0 | ok / 0 / 0 / 0 |

**14 is the rate.** It captures **10.77 frames a second against 15's 11.11 — three
percent fewer — for an eighth of the overruns (7 against 58)**, and its p95 is the
lowest of the three. 15 buys 0.34 frames a second and pays 51 overruns for them.

And against 8, which passed the brief's original gate: **14 captures 47 % more frames
a second** (10.77 against 7.32) for six more overruns in ten minutes and no change in
fetch cost, camera health or store writes.

`MAX_PULL_HZ` stays **15**: it is the ceiling the encoder was measured serving on an
idle shell (results 38 window 4, `jpeg_sink` 14.70 Hz) and confirmed under full load
here (13.0–16.4 Hz, median ~14.4). **The ceiling is a refusal; the default is a
choice.** They are different numbers for a reason and the docstring says so.

**Left running at 14** — `PERCEPTION_PULL_HZ=14` in `~/.config/hexapod/perception.env`,
perception restarted on it at 06:05:10.353Z on a clean tree at `526aa78`, confirmed
from the live row (`pull_hz 14.0`, `max_pull_hz 15.0`) and **still holding nine hours
later**: the `tick_summary` at 15:32:44.479Z reads `in_hz 14.007`, `fresh_hz 10.626`,
`overruns 0`, `camera ok`. That nine-hour run is the soak this rate did not otherwise
get.

## Part B.3: the startup app set from this side — and a 200 that changed nothing

**The way back, read first**: `GET /api/apps/startup-app` → `{"startup_app": null}` at
2026-09-16T15:35:09.456Z. That null is the way back and is recorded before the write.

**A fault found in the doing, and it is this slice's own family:**

    PUT /api/apps/startup-app  {"app_name":"body"}    -> 200  {"startup_app": null}

**A 200 that accepted an unknown field, wrote nothing, and answered with the
unchanged value.** FastAPI ignored `app_name`, defaulted the real field to null, and
returned it — so the response *looks* like a successful read-back of a successful
write and is neither. Had I not read the response body against what I sent, this
would have been recorded as done. **The schema's own field name is `startup_app`**,
read from the daemon's `openapi.json` rather than guessed a second time:

    PUT /api/apps/startup-app  {"startup_app":"body"}  -> 200  {"startup_app": "body"}
    GET /api/apps/startup-app                          -> 200  {"startup_app": "body"}
    confirmed 2026-09-16T15:35:38.654Z

**What this actually does on this daemon**, from results 37 B.1/B.2 and confirmed
here by reading the unit rather than assuming it: the daemon runs

    /etc/systemd/system/reachy-mini-daemon.service.d/override.conf
      ExecStart=/opt/reachy_overrides/daemon_launcher.sh
    daemon_launcher.sh:41
      exec python -u /opt/reachy_overrides/daemon_main.py --wireless-version \
           --no-wake-up-on-start --no-media

**`--no-wake-up-on-start` means the startup app does not start at boot.** It fires
from the wake-up hook or the antenna-touch watcher, both physical. So B.3 is set and
read back, and **what it is worth is untested until Ryan touches an antenna** — that
is his step, recorded under "when Ryan is back", not something this side can exercise.

## Part B.4: the sudo line, written out and NOT run

The line that would make the robot start the shell after a power cycle is a **one-word
edit to a file this worker may not write**, on a unit it may not reload. It is written
here exactly, with its way back, and it is **Ryan's to run or not**:

    # make the daemon wake the robot at boot, so the startup app (now `body`) starts:
    sudo sed -i 's/ --no-wake-up-on-start//' /opt/reachy_overrides/daemon_launcher.sh
    sudo systemctl restart reachy-mini-daemon

    # the way back, exactly as it is now:
    sudo sed -i 's|--wireless-version|--wireless-version --no-wake-up-on-start|' \
        /opt/reachy_overrides/daemon_launcher.sh
    sudo systemctl restart reachy-mini-daemon

**Read the file before running either** — the line is `daemon_launcher.sh:41` today
and a `sed` against a moved line is a silent no-op, which is the fault this section
already caught once in the same hour.

**What it costs if it goes wrong**: the daemon restart is the operation that cleared
the wedge on 2026-09-15 (results 39), so it is known-safe on this robot; and
`--no-media` stays, because the shell owns the camera. **What it buys**: the robot
comes back by itself after a power cycle instead of waiting for a hand. **The reboot
test is his too** — a power cycle is his hand, and the reads that follow it (boot
stamp after the NTP step, the app running, camera answering, perception seeing a
person, each with the clock) are queued under "when Ryan is back".

## E.3 row 1 closed: the shell's mute, both edges, on the new shell

Results 39's close put this at the **top** of the untested list, with the sentence that
made it first: *"the counter-case is measured and the case is not — the old app
streamed 22.1 MB under a held button (D.5), so the check has been seen to fail and
never seen to pass."* Both edges are now measured, on `body` 0.6.0, and neither was
arranged: Ryan muted the robot from the console at 04:35 and released it at 17:54.

**THE HOLD.** `state.mute = true` at **2026-09-16T04:35:22.656Z** (ledger row:
`console` / `mute` / `source: console`), held **13 h 19 m**. Read at 16:09:38Z, with
the shell 90 seconds into its 0.6.0 start:

| | |
|---|---|
| shell `mic.muted` | `true` |
| shell `mic.bytes_sent` | **0** |
| shell `mic.blocks_in` | 1,924 |
| shell `mic.dropped_muted` | **1,924** |
| gateway socket `c20e154d` | `bytes` **0** over 61.5 s armed, `rate_bps` **0.0**, `quiet` **true** |

**Every block the microphone produced was dropped at `MuteGate.send`, and not one byte
left the robot.** 1,924 in, 1,924 dropped, zero sent — and the gateway, a different
process on a different host counting independently, saw the same zero.

**THE RELEASE.** `state.mute = false` at **2026-09-16T17:54:34.762Z** (`console` /
`unmute`). Read 58.6 s later at **17:55:33.411Z**:

| | at the hold | 58.6 s after release |
|---|---|---|
| shell `mic.muted` | true | **false** |
| shell `mic.bytes_sent` | 0 | **1,878,016** |
| shell `mic.dropped_muted` | 1,924 → 198,698 | **198,698, flat** |
| shell `mic.send_failures` | 0 | 0 |
| gateway `bytes` | 0 | **1,878,016** |
| gateway `rate_bps` | 0.0 | **31,919.3** |
| gateway `quiet` | true | **false** |

**The two counters agree to the byte** — 1,878,016 on the shell and 1,878,016 at the
gateway, one on the Pi and one on gx10-1, neither reading the other. And 1,878,016 ÷
31,919 B/s = **58.8 s**, against 58.6 s of wall clock between the ledger's unmute row
and the read: the byte count and the clock agree to a fifth of a second.

`dropped_muted` **stopping** at 198,698 is the other half of the proof. During the
hold it climbed with every block; at the release it froze and `bytes_sent` began. A
mute that merely stopped *counting* would look the same in `bytes_sent` alone.

**What this closes**: results 39 D.3's claim was that the body *does not call send* —
proved in a test, unexercised on hardware. It is now measured from both ends, in both
directions, on the robot, with 198,698 dropped blocks and zero bytes as the hold and a
byte-exact agreement across two hosts as the release. **The privacy fix is no longer
an untested rule.**

**And a fault it rules out by measurement**: the old app's mute changed nothing about
what left the robot (results 39 D.5: 22.1 MB under a held button, 32,000.8 B/s, +0.00 %
of full rate). The shell's mute is the opposite reading on the same instrument.

## The model was handed a ticket number instead of a name

Ryan, 2026-09-16 ~16:20Z: *"it keeps telling me 'Ryan's voice confirmed from lip
motion match' :)"* and, minutes later, *"the diarization is still reading
speaker_1"*. **One fault, one line, and the brain already knew the answer it was
throwing away.**

### Where it entered

`brain/src/brain/context/assembly.py:613` renders the user's turn for the model as

    user = f"{speaker}: {user_text}" if speaker else user_text

and `engine.py` passed **`run.turn.speaker` — the raw diarizer tag**. So every turn
reached the model as `speaker_1: Hi Richie Robot`, and the model, told that on every
turn, reasoned about `speaker_1` and said so to him.

**Meanwhile the binding was working perfectly.** `speaker_bindings`, one row per
turn, all resolved by face:

    355 | 20d821c0:4757:speaker_1 | 17:56:42.484Z | brain.turn | Ryan | 450ed9 | 0.959 | face
    354 | 20d821c0:4755:speaker_1 | 17:56:18.229Z | brain.turn | Ryan | 450ed9 | 0.989 | face
    353 | 20d821c0:4753:speaker_1 | 17:56:04.628Z | brain.turn | Ryan | 450ed9 | 0.870 | face

**The identity was resolved and discarded at the prompt boundary** — a writer whose
answer no reader uses, one layer above the ones this slice keeps finding.

### What changed, and what deliberately did not

Resolved **once**, in `_drive`, immediately after the binding that turn wrote, and
memoized on the `Run`: `_messages_for` runs again for every burst of a paced reply and
every post-tool continuation, so a fresh lookup there would let a late `chat.bind`
rename the speaker **halfway through the model's own turn**.

**The brief named `engine.py:1804` as a second call site. It is not one.** That is the
`user_message` frame's `speaker=`, which contracts 4.2/4.10 require to carry the
**raw** tag with the resolved name beside it in `label` — and `console/index.html:632`
reads `d.speaker`, not `d.label`. Changing it would have broken the wire and the
console. Only `label=` moved, through the same resolution, so the frame and the
prompt can no longer disagree.

**Unbound voices keep their tag.** An unknown speaker being visibly unknown is
information the model should have; the fix is not "always show a name".

**Seen to fail**, on the text the gateway was actually handed:

    AssertionError: assert 'Ryan: Hi Richie Robot' in '...speaker_1: Hi Richie Robot'

**248 passed** across the binder, engine, context, history, key, seq-floor,
integration and prefix-warm suites. `turns.speaker` is **pinned raw by its own test**,
because the binding key is composed from it.

### The history half: built, then removed on Ryan's word

Fixing only the tail would have produced a prompt reading `speaker_1:` above and
`Ryan:` below — **which a model can read as two people in the room**, a worse fault
than the one being fixed. The history half was therefore written (192 lines in
`history.py`, plus `assembly.py` and `binder.py`) and then taken out, because Ryan
ruled: *"the history does not need to be updated. We will likely reset the
conversation log completely when done."*

**So this is a known state, not a miss**: past turns still render the raw tag, the
two-people reading is possible until the log is reset, and it is his call and recorded
as his.

**Taking half a change out was the risky part, and it nearly shipped broken.** The
agent had refactored `label_for`'s body into a new `binder.bound_name` shared by both
halves; reverting `binder.py` left `engine.py` calling a function that no longer
existed. **The tree imported cleanly and would have failed on the first bound turn.**
`label_for`'s original body was restored by hand and the four history tests came out
with it. The tests caught it; the import did not. That is the restart rule's own
warning — *"imported cleanly that second and had been broken the minute before"* —
met from the direction of a revert rather than a change.

### The confirmation, and the honest shape of it

Restarted 2026-09-16T18:17:48.741Z on `ae8c0e8`, gate by the **direct read** (zero
non-terminal runs; the five minutes not waited because this was a fix he was waiting
on). The shell's run field after: a **completed** run, `orphans_cleared 0` — nothing
to clear, so no app restart.

**The assembled prompt is not logged and not stored** — no prompt logging in
`assembly.py` or `engine.py`, and zero ledger rows carrying a rendered user line. So
the confirmation is a **reproduction, not a transcript**: the engine's own `label_for`
body run against the live store read-only, per turn, with the same `binding_key` and
the same fall-through. Read 2026-09-17T07:23Z, his ten most recent user turns:

| turn | renders as | |
|---|---|---|
| 4989, 4987, 4985 (07:20–07:21Z) | **`Ryan:`** | bound, face 450ed9, 0.938–0.964 |
| 4973, 4969, 4949 | **`Ryan:`** | bound |
| 4967, 4965, 4963, 4961 (19:32Z) | `speaker_1:` | **no binding row — the correct rendering** |

**Six of ten reach the model as his name.** The four that do not are unbound, and
what they are is the explanation: *"Never never never never never gonna…"*, *"I know
you ain't wearin nothing under…"* — **singing, or a television**, at 19:32, where a
face match at the instant of speech is exactly what one would not expect. The turns
either side came back bound the moment he spoke to it again.

**And the narration nearly stopped**: assistant turns mentioning `speaker_1`,
`speaker one`, `lipmotion` or `lip motion` went **6 in the 77 minutes before the
restart to 2 in the thirteen hours after** — and both of those are him asking and the
robot answering, not the robot volunteering it. The verbatim status line, *"Ryan's
voice confirmed from lipmotion match."*, three times as a bare turn with no emotion
tags, **has not appeared once since.**

### What he cannot see, and why that is correct

He said he could not see the label in the UI. **The bound name never reaches the UI.**
The console reads `d.speaker`, the raw tag, by contract; the name rides in `d.label`
beside it. So the console showing `speaker_1` is correct and says nothing about what
the model receives. Making it visible is a **console change, Phase 7's list** — not a
sign this fix missed.

### Open, with its home

**The binder misses turns where the face is not matched at the instant of speech** —
four of his last ten. That is not the prompt's fault and not this fix's; it is the
binder's coverage, and it goes on the **Phase 4 next-slice list** with the singing
turns as its worked example. The separable behaviour half — *an internal confirmation
spoken aloud; no rule says an internal note is not the user's business* — stays on
that list too, as a rule for the full stack.

## Part B.5: the fallback proved, once

The Phase 5 gate's fourth item is *"the old app can still be started as a fallback"*.
It has been asserted since slice 1 and **never exercised since the shell became the
running app**. Proved here once, both directions, each step confirmed before the next
was taken (CLAUDE.md's way back), at the gate: **zero non-terminal runs, last turn
982 s old.**

| step | at (gx10-1 UTC) | read |
|---|---|---|
| stop the shell | 07:37:46.524Z | returned `null`; `current-app-status` **`null`** and lock **free** at 07:37:55.103Z |
| start `rrrobot` | 07:38:02.618Z | `starting`, then **`rrrobot running`** at 07:38:07.735Z |
| the old app's camera | — | 000, 000, 000, then **200 at 07:38:34.407Z** — about 32 s from start to serving |
| **a person seen** | 07:38:51.219Z | `room_now`: `camera ok, people=1, names=["Ryan"]`, ts 07:38:50.155Z |
| stop `rrrobot` | 07:38:58.958Z | returned `null`; `current-app-status` **`null`** at 07:39:08.297Z |
| start `body` | 07:39:15.748Z | **`body running`** 07:39:19.879Z, **camera 200 at 07:39:23.902Z** |
| the shell, after | 07:39:33.319Z | **0.6.0**, pid 377136, camera/audio/motion **all true**, jpeg 15.0, `run: None`, audio ok, mic unmuted, link connected, `may_speak` |
| a person seen again | 07:39:40.781Z | `room_now`: `camera ok, people=1` |

**The whole excursion cost 1 min 37 s**, 07:37:46 to 07:39:23, and the robot was
without an app for two windows of about 16 s and 8 s inside it.

**What it proves, precisely**: the old app starts from a stopped shell, serves its
camera, and is seen by perception as a working robot with Ryan in the room — and the
shell comes back the same way, on its **defaults**, with no `BODY_*` key in the
`.env` at all (B.1 took the last four out). The fallback is not a claim any more.

**Two readings worth keeping.** The old app took **~32 s** from `running` to camera
200 where the shell takes **4–8 s** — the shell's own start is four to eight times
faster, which is the practical form of the 3.50 % / 25.5 MB against 84.65 % / 220.9 MB
that slice 1 measured. And **neither stop wedged the daemon**: both returned `null`
cleanly, where the same call on this same old app deadlocked the manager in `STOPPING`
on 2026-09-15 and cost a `sudo` restart. One sample each way; the wedge is a bus
glitch during the daemon's own return-to-zero, not a property of the app.

**The old app is not started again in this slice.** The shell is the robot's app.

## The second instance: the speaker is 13 dB down, and it was the same minute

Ryan, 2026-09-17 ~07:50Z: *"I've noticed the robot is quieter than before. I think we
had a 6db audio boost in the old version of the robot code, perhaps monkeypatching the
SDK code."*

**It is thirteen decibels, it is the card's own playback control, and it was set two
seconds before the microphone was zeroed, by the same hand.**

| | live, 2026-09-17T07:41Z | saved, `asound.state` 2026-09-09 |
|---|---|---|
| `'PCM',0` Front Left | `47 [78%] [-13.00dB]` | `value.0 60`, `dbvalue.0 0` |
| `'PCM',0` Front Right | `47 [78%] [-13.00dB]` | `value.1 60`, `dbvalue.1 0` |
| `'PCM',1` (mono) | `60 [100%] [0.00dB]` | 60 |
| daemon `GET /api/volume/current` | `{"volume": 78}` | — |

**And the setter was already in the log we read last night:**

    2026-09-15T20:44:25Z  10.0.0.32  POST /api/volume/set              200   ← the speaker
    2026-09-15T20:44:27Z  10.0.0.32  POST /api/volume/microphone/set   200   ← the microphone

**Two seconds apart, one dashboard session.** The microphone cost six hours of
diagnosis on the night; the speaker sat in the same two lines of the same log
untouched until he mentioned it. `'PCM',1` is still at 0 dB exactly as `'Headset',1`
was while the capture side sat at zero — **the same fault shape on the other direction
of the same card.**

### The 6 dB boost is not in the old code

Searched rather than assumed. `grep -rniE "6 ?db|gain.*2\.0|SPEAKER_GAIN|TTS_GAIN|`
`OUTPUT_GAIN|normali[sz]e|pyloudnorm|loudness|limiter|compress"` over
`RRRobot/robot/src/rrrobot/` and `RRRobot/cortex/` returns **nothing on the playback
path**: the `normalize` hits are text normalisation for echo comparison and TTS text,
and the `volume` hits are the *input* volume gate. **No monkeypatch of the SDK's
audio, no output-side normalisation, in either the old app or the old cortex.** His
recollection is not reproducible from the code, and saying so is better than letting a
hunt for a remembered boost displace the 13 dB that is measurably there.

### And the path did not change between the apps

The old app wrote to **`reachymini_audio_sink`** through `sounddevice`/PortAudio
(`audio_subprocess.py:9`, `:19`, `:411`); the shell's `speaker_device` default is the
**same string** (`config.py:392`). Same dmix plugin, same `~/.asoundrc`, same 256 ms
buffer. **Nothing about the output path is different** — which is what makes the
mixer value the whole of it.

Our own chain is at unity and reads so live: `gain: {available true, changes 0,
factor 1.0, level 100}`, with `audioop.mul` skipped entirely at level 100.

### The restore, written and not run

    # through the daemon's own route, so its state and ALSA agree afterwards:
    POST /api/volume/set  ->  100          # the control that reports 78 today
    # or the card directly:
    amixer -c 0 sset 'PCM',0 60            # the saved 0.00 dB
    amixer -c 0 sset 'PCM',0 47            # the way back, exactly as it is now

**His ears, his call.** And worth saying when it is offered: restoring it will make
the robot louder than he has heard it since Monday — and if that turns out to be *too*
loud, then 78 % was a deliberate choice worth keeping rather than a fault to correct.

### The Pi-side item now has two instances

**Nothing of ours reads or reports the sound card's gains at start — capture or
playback — so both drifts were invisible until a person noticed.** The capture side
cost six hours and a live diagnosis; the playback side sat unnoticed for two days.

**One `/status` block carrying both, read at start, would have caught each within a
minute.** That is task 40 B3's item — the shell asserts or at least reports what it
finds — and it now has two worked examples rather than one, on the same card, from
the same two HTTP calls, two seconds apart.

## Part B2 items 2–4: the clamp read rather than assumed, and two findings filed

### B2.2 — 90° is the old app's number, and the hardware allows 160°

G.2 reached `MAX_DEG` on both sides for the first time: `target_deg 90.0` against
`head_deg 91.67` at the positive edge, and −94.1° median on the negative. At a person
near 100° **the head cannot re-centre, because the body has run out of travel and the
person is ten degrees beyond it.**

The brief asked for the SDK's and the daemon's own limits **read, not assumed**:

| | value | source, read on the robot |
|---|---|---|
| **the hardware joint** | **±160.0°** (±2.793 rad) | `descriptions/reachy_mini/urdf/robot.urdf`, joint `yaw_body`, `lower -2.793 upper 2.793` |
| **the SDK's IK** | **160°** body, 65° head-to-body | `kinematics/analytical_kinematics.py:88-89`, `max_relative_yaw=deg2rad(65)`, `max_body_yaw=deg2rad(160)` |
| **the shell** | **90.0°** | `motion/bodyfollow.py` `MAX_DEG` |

**So 90 is not the hardware's number and it is not the SDK's — it is the old app's**,
and results 38 §7 records where it came from: *"Raised 60° → 90° to match the body
channel's wider soft limit… with the prior 60° clamp, a head sustaining 70–80° during
face tracking left the body 10–20° behind."* It was raised once already, for exactly
the reason G.2 hit again one step further out.

**There is 70° of unused travel**, and the hardware and the SDK agree on it
independently. The brief says *change nothing unless the hardware allows more and the
results say so* — **the hardware allows more and this is the results saying so**. But
raising a clamp moves the robot further, in a room with a person in it, and its effect
is a thing Ryan sees rather than a number this side can check: **it is recorded here
as licensed, not taken**, and it wants a window and his eye, not a wheel and an
assertion.

The measured case for it, in one line: at the positive edge the body stopped at 90.0°
while the head held 91.67° and the person stood at ~99°; with the SDK's own 160° the
body could have taken all of it and the head could have come back to centre, which is
the whole point of "head leads, body absorbs, head re-centres".

### B2.3 — the yaw soft limit's zero deltas, and the rule for every future table

At the edge, **39 of the 45+ band's 159 completions sat at exactly ±91.673°** — the
yaw soft limit — producing **36 zero deltas**. A zero delta correctly produces no
reversal verdict, so that band's rate was computed on **124 verdicts, not 159**, and
`reversals.py` says so in its own output rather than dividing by `n`.

**The rule, for any future table**: at a joint's limit *"no reversal"* means **the
joint cannot move**, not *"the head is settled"*. The two are indistinguishable in the
delta and opposite in meaning, so completions pinned at the limit are excluded from
the verdict count and **the exclusion is reported beside the rate**. A table that
silently divided by `n` would read the clamp as good behaviour.

### B2.4 — the perception findings, filed not fixed

**The tracker's identity churn.** The shell's counters read **57 acquisitions and 21
releases** across the two windows, for **one person, alone in one room** — worse at
the edge, where a face at 45° is a harder detection than one at centre. The journal is
the independent witness and it agrees on the shape while disagreeing on the number:
**9 distinct `track_id`s and 10 id switches** in the same period. Both are true of
different instruments — the shell counts acquisitions, the journal carries tracks —
and quoting one against the other is how a future reader concludes one is broken.

**And the journal rules out the room as the cause**: four of the five tracks swept
0.35–0.85 of the frame width, and the only stationary one lasted **three frames,
0.37 s**, at the right edge. Ryan's two wall-art faces would have been there for the
whole four minutes at a constant x. It is one moving person re-identified, not
competition.

**A `head_gain` of 1.3195**, once, on a `reacquire` completion at 86.11° — **the first
non-unity edge gain this instrument has ever seen**. One row decides nothing, but
results 38 F.26's *"head_gain == 1.0 everywhere"* is no longer a blanket fact.

Both are **perception findings, not motion ones**, and both go on the **Phase 4
next-slice list**. The churn is also the same signal whose noise breaks the
body-follow stillness test (B2.1), which is why it is worth fixing once rather than
compensating for twice.

### The speaker restored, and a correction to the microphone's recorded mechanism

Ryan set it himself. Read back **2026-09-17T07:45:55.485Z**, both instruments:

    GET /api/volume/current   ->  {"volume": 100}
    amixer -c 0 'PCM',0       ->  Front Left:  Playback 60 [100%] [0.00dB] [on]
                                  Front Right: Playback 60 [100%] [0.00dB] [on]

    daemon access log:  07:44:35Z, 07:44:51Z, 07:44:53Z  10.0.0.32  POST /api/volume/set  200

Back to the saved state, by the same route and the same address that lowered it.

**AND THE QUESTION THAT CAME WITH IT FORCES A CORRECTION TO WHAT I WROTE LAST NIGHT.**
Asked whether the running stream takes the new playback value or needs a reopen, the
answer is that **`PCM Playback Volume` and `Headset Capture Volume` are controls on the
card, not on the stream** — ALSA applies them in the device, so they take effect
immediately in both directions, on whatever is already playing or recording.

Which means **the mechanism I recorded for the microphone is probably wrong.** Results
40 says: *"the gain applied to the next stream, not the running one, and my restart is
what applied it."* That was inferred from a 66-minute gap — the mic was zeroed at
20:44:27 and the VAD went on working until 21:50:41 — and it is not the only
explanation of that gap, nor now the likeliest.

**The simpler one fits every row**: 21:49–21:50 was **F.2**, where Ryan stood in front
of the robot speaking deliberately for a scripted window — *"Stop. What time is it?"*,
*"Count from one to twenty."* **Loud, close speech at −60 dB can still cross Silero's
0.5; normal speech across the room cannot.** After F.2 he went back to ordinary
conversation at ordinary distance, and the VAD never fired again. No stream reopen is
needed to explain it.

**So the corrected reading is**: the attenuation applied at 20:44:27 and was
immediate; what changed at 22:47 was not the gain but the *kind of speech* being
offered to it. My 0.5.0 restart is doubly exonerated — the diff cleared it, and now
the mechanism that made it look guilty turns out not to have been a mechanism at all.

**The honest state of it**: neither reading is proved from the record, because nothing
measured the level between 20:44 and 21:50. The card-control fact is solid; the
inference built on top of it is what I am withdrawing. **A mechanism that fits is not
a mechanism that is shown**, and last night I wrote the fitting one as though it were
the shown one.

**No app restart is therefore needed for the volume**, and none was taken. If the
robot is still quieter than he remembers now that it is back at 0 dB, the remaining
difference is not a mixer value and the next place to look is the TTS engine's own
output level on gx10-2 — which is a measurement, not a search of the old code, since
the old code has already been searched and has no boost in it.

#### The instrument, so it is shown and not merely argued

I wrote the paragraph above from what ALSA *ought* to do, which is the habit this
slice keeps catching. Read on the Pi at **2026-09-17T08:49:13+01:00 = 07:49:13Z**:

    numid=5,iface=MIXER,name='PCM Playback Volume'
      ; type=INTEGER,access=rw---R--,values=2,min=0,max=60,step=0
      : values=60,60   | dBminmax-min=-60.00dB,max=0.00dB
    numid=10,iface=MIXER,name='Headset Capture Volume'
      ; type=INTEGER,access=rw---R--,values=2,min=0,max=60,step=0
      : values=60,60   | dBminmax-min=-60.00dB,max=0.00dB

    card 0: USB-Audio - Reachy Mini Audio (Pollen Robotics, usb-fe9c0000.xhci-1.1)
    ~/.asoundrc: default = type hw; sink = dmix; src = dsnoop.  No softvol.
                 No `control` line anywhere in ~/.asoundrc or /etc/asound.conf.

**Three things fall out of that listing.**

**One: there is no user-space volume in the chain at all.** dmix and dsnoop mix and
split; neither scales. The only gain between the app and the air is the card's own.
So a volume change cannot be something a stream picks up at open time — there is no
open-time code path for it to be baked into.

**Two: both controls are the same control.** `iface=MIXER`, `rw`, 0–60, −60.00 dB to
0.00 dB — USB Audio Class feature units on the device, one per direction, identical in
kind and range. **The asymmetry I recorded could never have been real**, because there
is nothing structurally different about the two sides to carry it. That is the part I
could have checked last night with one `amixer controls` and did not.

**Three: −60 dB is the floor, not an attenuation.** `values=0` is min, the bottom of
the control's range. The mic was not turned down; it was turned **off as far as the
hardware goes**, and anything the VAD still heard at 21:50 got there on room
loudness alone.

**So the mechanism is refuted, not doubted.** The gain applied at 20:44:27 and my
22:47 restart applied nothing. What is still unproved is the positive claim — that
F.2's close, scripted speech is what carried the VAD through to 21:50:41 — because
nothing measured the level in that hour. **That one stays an explanation that fits,
and is labelled as one.**

Capture reads 60/60 = 0.00 dB in the same call, so both directions are back at the
saved state and the robot's ears and mouth are whole.

## Found while preparing Part C: the shell's one state-changing route has no guard either

Part C.3 asks for the brain's daemon-reaching routes to be *"verified by a request
without the token answering 401, with the command."* Reading the source at
**2026-09-17T08:14:52Z** before writing that check, the check cannot pass on the
shell's side, because **there is nothing there to answer 401**.

    body/src/body/shell/httpapi.py   grep -iE 'token|auth|401|bearer'  ->  no match
    body/src/body/shell/config.py:172   http_host: str = "0.0.0.0"
    body/src/body/shell/config.py:45    DEFAULT_HTTP_PORT = 8765

`POST /app/restart-previous` (`httpapi.py:351`) is the shell's **only** route that
changes anything, and it is unauthenticated on **all interfaces**. Anyone who can
reach the Pi on either of its addresses can restart the robot's app.

**The defence that is written down is a defence against accidents, not against an
actor.** `httpapi.py:196` says it plainly: *"It is POST so that nothing which merely
READS this server — a browser, a poller, a health check — can trip it."* That reasoning
is sound and it is doing its job; it simply answers a different question from the one
C.3 asks. **A route hardened against being tripped is not a route hardened against
being called.**

So this is the same finding as item 15's, one layer in: the daemon's app API is
unauthenticated on both of the Pi's addresses, and **the shell we are replacing it with
inherits the property rather than fixing it.** Worth saying because the shell is ours
and the daemon is not — the thing we cannot fix and the thing we can had been carrying
the same weakness, and only one of them had it written down.

**What is NOT claimed here**: that the port is reachable from outside the two networks,
or that no packet filter stands in front of it. I did not check, and on the Pi I cannot
— nftables is behind sudo and sudo on the Pi is Ryan's. The claim is exactly what the
three lines above show: **the application imposes no guard and binds every interface.**
C.3's nftables item is where the network half belongs, and this is the reason it is not
optional.

## Part C.1's premises, read before building on them — two are stale

C.1 opens: *"The perception unit's `AppRestarter` names the old app… Its idle gate has
never passed (results 36 Part B) and is fixed or removed with the decision, not left."*
Read at the source at **2026-09-17T08:16Z**, **neither clause is true of the code that
is there now**, and the decision C.1 asks for is narrower than it looks.

**One: the restarter names no app at all.**

    ingest_head.py:148   RESTART_ROUTE = "/api/apps/restart-current-app"
    ingest_head.py:1296  req = urllib.request.Request(url, data=b"", method="POST")

An **empty body**. No app name is sent, and `grep -E 'rrrobot|app_name|APP_NAME'` over
the file returns nothing. `restart-current-app` *"reads the name off the process running
RIGHT NOW"* (`body/src/body/shell/wayback.py:8`), so the restarter already restarts
whatever is current — **which is option one of C.1's own two choices, already built.**
With the shell as the app and the shell running, this route points at the shell today.

**Two: the idle gate was fixed four days ago, by task 36 Part L.**

`StoreIdleProbe.idle` (`ingest_head.py:1128`) now windows by `ts`, orders `id desc`,
and takes the newest row **per `run_id`**. The broken version — newest PENDING-or-
STREAMING row in an append-only table, which in that table means the newest such row
*ever written* — is preserved in the comment above it together with the measurement
that convicted it: **2503 runs, zero with a non-terminal newest row, and the old query
still returned one.** "Has never passed" is the history of the bug, not the state of
the code. **The brief's "is fixed or removed with the decision, not left" is already
discharged.**

**So what is actually open is one question, not three.** Not "retarget it" — it is
targeted. Not "fix the gate" — the gate is fixed. The question is **whether an outside
process should restart the shell at all**, given that the shell reports its own camera
fault (task 38) and that `restart-current-app` answers 400 for ever once an app is DONE
(results 37 B.1.7) — so the restarter can act only while the shell is alive, which is
exactly the case the shell can already report on itself.

**And one thing I have NOT established**: whether the fixed gate has ever returned
`True` in the four days since. It is fixed in shape and proved against the old data; a
gate that is correct and still never passes would look identical from the source. That
is a ledger read, it is not done, and until it is, "the gate works" is a claim about the
query and not about the robot.

## Part C.1's ledger read: the gate has passed, once — and the fire did not land

Read from `~/.local/share/hexapod/hexapod.db` (read-only) at
**2026-09-17T08:19:00Z**. The self-heal has considered acting **three times in its
life**, and the ledger holds all three with their reasons:

| ts (UTC) | event | why |
|---|---|---|
| 2026-09-12T18:31:47.825Z | suppressed | `robot not idle: a run is in flight (r591c451ab2e6)` |
| 2026-09-14T05:25:10.694Z | suppressed | `blocked: PERCEPTION_ALLOW_APP_RESTART is set to '0'` |
| 2026-09-14T17:59:54.085Z | **requested** | `camera dark >= 120 s; no run in flight, nothing speaking` |

**So the answer to the open question is yes: the fixed gate has passed.** The third
row's `why` ends in `no run in flight, nothing speaking`, which is `StoreIdleProbe.idle`
returning True verbatim. It is not a gate that is correct on paper and never fires.

**The second row is the task 37 window, seen from the other side.** Results 37 says the
self-heal would really have fired mid-measurement; here is the row where it tried, at
**05:25:10.694Z**, and the only thing between it and the robot was the switch we were
holding by hand. The account and the ledger agree to the millisecond.

### And the one time it fired, the POST did not land

    event            app_restart_requested
    url              http://192.168.88.2:8000/api/apps/restart-current-app
    dark_s           123.013
    status           None
    error            TimeoutError: timed out
    next_allowed_at  2026-09-14T18:59:54.085Z

**`status: None`.** Not a 400, not a 500 — no answer at all, and then a one-hour
cooldown. The self-heal's entire operational history is one attempt that timed out.

**Whether it worked anyway is a question this system cannot answer, and that is the
finding.** A client timeout says nothing about what the server did. The camera's own
rows around it:

    17:57:51.072Z  dark begins
    17:59:54.085Z  the POST is logged, timed out
    17:59:54.193Z  dark -> error        (it got worse, not better)
    18:00:41.001Z  error -> healthy     (46.9 s after the request)

46.9 s is *consistent* with a restart — results 37 C.9 puts the device reopen at ~29 s
after an app switch — and it is **not evidence of one**. The Pi's own journal would
settle it and no longer reaches: its oldest entry is 2026-09-15T17:23:01+01:00 =
**16:23:01Z**, a day and a half after the event. **The record is gone and we get to keep
the ambiguity.**

**What the instrument records is the request's failure, not the action's outcome.** A
self-heal that cannot tell whether it healed is the same fault family as a check that
measures nothing — it produced a row, the row is true, and the row does not answer the
question the mechanism exists to answer.

### The state it is in right now

Disarmed, and disarmed consistently — which is worth saying because "a restart is a
publish" cuts both ways and a stale disk value beside a live armed process would be the
worst of both:

    perception.env:160          PERCEPTION_ALLOW_APP_RESTART=0   (file mtime 2026-09-16 06:05:10 UTC)
    /proc/2859841/environ       PERCEPTION_ALLOW_APP_RESTART=0
    perception.service          active (running), ExecMainStartTimestamp 2026-09-16 06:05:10 UTC

The process started **at the file's own mtime**, so the running tick is the file. No
divergence. (Same read: `PERCEPTION_PULL_HZ=14` live, which is the pull rate Part A's
table measured and not the 15 fps sink — the distinction that cost a round trip
earlier is visible here in one line.)

### What this does to C.1's decision

It strengthens retirement, and for a reason better than the ones already listed. The
existing arguments are that the shell reports its own camera fault and that
`restart-current-app` answers 400 for ever on a DONE app. **The ledger adds a third: the
one time the condition arose for real, the actuator could not be delivered and left no
way to find out if it had been.** An automatic action that fires once every several days,
cannot confirm its own effect, and sits behind a switch we keep at 0 is not a safety net;
it is a thing we would have to re-verify every time we trusted it.

**NOT claimed**: that the timeout was caused by whatever darkened the camera. The camera
is served by the app on 8765 and the restart goes to the daemon on 8000 — two servers on
one Pi, and a shared cause is a guess. What is shown is only that the POST got no answer.

## Part B2 item 1: the stillness test is not broken, and hold 3 was not the hold

**Decided 2026-09-17 from G.2's frozen journal, offline, on gx10-1. No robot
contact, no wheel, no edit to `body/`.** The argument was written first and
timestamped (`bench/40/gx10-1/partB2/ARGUMENT.md`, 07:47:10Z) before a single
line of the journal was read into a statistic, because a number chosen after
the data is a fit and not a decision.

**The ruling: leave `JITTER_DEG = 8.0` and `HOLD_S = 5.0` alone.** The
pre-committed rule's own number is **8.97°**, and a procedure that goes to the
data to find where the threshold belongs and returns a value **0.97° from the
shipped constant** has measured that the constant is right. The patch that
would implement 9.0 is written out, unapplied, in
`bench/40/gx10-1/partB2/DECISION.md`, with the two documentation rows that
would have to ride with it.

### The premise, corrected by the frames it was drawn from

Results 39 F.3 reads: *"during hold 3, when he was genuinely still by two
independent measures, the rolling wander still reached 8.8° — over the
threshold, with the subject motionless."* Hold 3 is the only window in the
record bounded at both ends by receipt stamps, **01:08:41.596Z →
01:08:47.783Z**, and it is the window the whole item rests on. Read frame by
frame:

| reading | value |
|---|---|
| journal lines inside the hold | **16** — 15 targets, **1 release** |
| first / last target frame | **+0.064 s** / **+1.817 s** from the start stamp |
| **tracked span** | **1.752 s of the 6.187 s** |
| the release | **+1.931 s**, and no target frame after it |
| target frame rate inside the hold | **2.42 Hz** against the journal's 7.26 Hz |
| track ids / labels inside | **{5} / {Ryan}** — no churn |
| target yaw span | **3.86°** — F.3's number, reproduced |
| x_mid | **0.480–0.508**, span **0.028** — F.3's numbers, reproduced |
| **max \|demand − the window's anchor\|** | **3.86°** — *inside* the 8.0 gate |
| max \|commanded head yaw − anchor\| | **1.92°** |

**The 8.82° window is real and it is not the hold.** It is anchored at
01:08:36.661Z and ends at 01:08:41.660Z: **4.935 s of its five seconds lies
before the hold began.** It measures the approach — the head still converging,
his own bbox still moving — and the arithmetic of a rolling window carried it
forward onto a stamp it does not cover. Inside the hold the demand wandered
**3.86°**, less than half the gate.

**And hold 3 could not have fired under any setting of either constant.** For
**4.37 of its 6.19 s the tracker had released him**; `gaze._drive_body_follow`
was in `BodyFollow.hold_window()`, which by construction neither advances the
window nor clears it. F.3 credits the zero fires to `DEAD_ZONE_DEG` and that is
true as far as it goes — head-body was 0.6° and 2.1° — but the larger half of
the answer is that for most of the hold there was nothing to fire on. **The
correction owed to the record is to a reading, not to a measurement**: every
number in F.3's hold-3 paragraph reproduces exactly.

### The two distributions, and the witness that is not the signal under test

The independent witness of stillness is the frame's own `image` bbox centre —
perception's raw observation, not the demand. The bound is **not chosen**: it
is hold 3's own measured `x_mid` span, 0.028, rounded to **0.03**, with 0.10
(>3×) as "demonstrably moving" so the classes cannot touch. Measured on the
same journal, a unit of `x_mid` is worth **94.1°** of demand, so the still
bound is **2.82°** wide and the moving bound **9.41°**.

Note what a near-constant bbox centre asserts: the camera rides the head, so it
means **the person is still AND the head has settled** — the conjunction, and
the stricter reading, which is the one favourable to the gate. Those are
exactly the windows in which the gate ought to pass.

**10,024 rolling 5 s windows, one anchored at every target frame:**

| | n | p05 | p50 | p95 | max | within `JITTER_DEG` 8.0 |
|---|---|---|---|---|---|---|
| **demonstrably STILL** | 5,782 | 0.51 | 3.45 | **8.97** | 15.28 | **91.5 %** |
| middle | 3,225 | 5.47 | 10.46 | 17.64 | 29.49 | 26.3 % |
| **demonstrably MOVING** | 1,017 | **13.49** | 29.95 | 95.14 | 98.43 | **0.0 %** |

**The distributions do not overlap anywhere near the gate.** Every threshold
from **6.5° to 19.0°** passes ≥ 80 % of still windows and ≤ 20 % of moving
ones, and **8.0 is inside that band**. The still bound carries none of this:
at 0.02 / 0.03 / 0.04 / 0.05 the STILL p95 reads 7.54 / 8.97 / 10.54 / 12.06.

**This is what F.3's 47 % was measuring.** Fewer than half the session's
windows passed the 8° test because **fewer than half the session's windows are
a still person** — 58 % of the whole journal's windows are still, 32 % are
mid-motion and 10 % are unambiguous movement, and the last two *should* fail.
The 47 % is a fact about the session, not a verdict on the gate.

### One instrument correction: the gate does not use the statistic F.3 used

`BodyFollow.update` compares each sample to the window's **anchor**. A rolling
max-minus-min is the stricter statistic: a window whose span is 8.5° trips the
gate only if some sample is more than 8.0 from the *first* one.

| thr 8.0, raw demand | span ≤ 8 | the gate's own anchor rule holds 5 s |
|---|---|---|
| STILL | 91.5 % | **92.8 %** |
| middle | 26.3 % | **43.7 %** |
| MOVING | 0.0 % | 2.2 % |
| all | 61.2 % | **67.8 %** |

And the gate does not read the demand at all. It reads
`MovementManager.get_commanded_head_yaw`, which is `channels[CH_HEAD_YAW].p`
(`manager.py:1111`) — **the position of a critically damped spring at
ω ≈ 7.45 rad/s.** On that signal the still windows pass at **93.6 %** by span
and **94.1 %** by the anchor rule. **A filter was already in the path before
this item proposed adding one.**

### The three shapes, each priced on the same frames

**Shape 1, a filtered demand — refuted, and one variant is actively unsafe.**

| signal | STILL p95 | STILL within 8° | **MOVING within 8°** |
|---|---|---|---|
| raw demand (F.3's signal) | 8.97 | 91.5 % | 0.0 % |
| **commanded head yaw — today's actual signal** | 8.51 | **93.6 %** | 1.9 % |
| + a causal 5-tap (0.6 s) median | 8.92 | 92.1 % | 1.1 % |
| a median over the whole hold | 7.75 | 95.3 % | **53.2 %** |

A median on top of the spring buys **0.6 percentage points**. The only filter
that buys real ground gives **53.2 % of demonstrably moving windows a pass** —
it teaches the robot to turn its body toward someone who is walking. That was
priced in the argument before the run and it disqualifies the shape.

**Shape 2, a wider window — the number exists, and the second column kills
it.** The shipped `BodyFollow` was imported and driven at 47 Hz over the whole
10,404-line journal, the consumer's four-way dispatch reconstructed from each
frame's own `ttl_ms` and `FACE_LOST_DELAY_S`. **Calibration first: today's
constants on the raw demand replay to 98 fires against the 98 the window
really recorded** inside this journal (101 at G.2's close, 3 at G.1 step 13);
on the simulated commanded yaw, 104. The replay is good as a count.

| variant | fires | **of which during demonstrable stillness** |
|---|---|---|
| **today** — hold 5.0, jitter 8.0 | **104** | **76** |
| jitter 9.0 — the derived number | 109 | 78 |
| jitter 12.0 | 120 | 75 |
| jitter 16.0 | 126 | 77 |
| hold 8.0, jitter 8.0 | 77 | 58 |
| shape 1, 5-tap median | 103 | 77 |
| shape 1, median over the hold | 86 | 61 |

**Read the second column down.** Widening from 8° to 16° buys **22 extra fires,
of which one lands while he is demonstrably still.** The other twenty-one are
the body turning toward a person who is moving — the sticky, visible, wrong
error the consensus exists to prevent. Lengthening the hold to 8 s instead
costs 27 fires and 18 of the still ones.

**Shape 3, left as is — taken.**

### What the gate actually costs Ryan, which is the number the complaint needs

A per-window pass rate is the wrong unit: the window has to survive the whole
five seconds, and a break does not cost one window, it costs every second
already banked. Measured as **178 contiguous stretches of demonstrable
stillness, 1,096 s (union) of the journal's 1,431 s, 169 of them at least as
long as the hold** — time from the start of stillness to the first surviving
consensus, floor 5.00 s:

| | reached a consensus | p50 | excess |
|---|---|---|---|
| raw demand @ 8.0 | 151 / 169 — 89 % | 5.12 s | 0.12 s |
| **commanded @ 8.0 — today** | **159 / 169 — 94 %** | 5.12 s | 0.12 s |
| commanded @ 9.0 | 162 / 169 — 96 % | 5.12 s | 0.12 s |
| commanded @ 12.0 | 166 / 169 — 98 % | 5.12 s | 0.12 s |
| commanded @ 16.0 | 169 / 169 — 100 % | 5.12 s | 0.12 s |

**When the gate fires it is never late — 5.12 s against a 5.00 s floor, in
every variant.** Its failure is a clean miss, and it misses **10 stretches in
169**. All ten are **5.1–7.1 s long**; all ten die on **exactly one reset** — a
stretch barely longer than the hold cannot afford a single break. None carries
an id change. In each, the demand swung **9–15°** while his bbox centre moved
**≤ 0.030**.

**That is Ryan's complaint, confirmed and correctly sized.** The demand does
carry motion he did not make. It costs him about **one body-turn in seventeen**
stretches of holding still — not the one-in-two the 47 % figure implies. The
spring already in the path rescues **8** of the 18 stretches the raw demand
would lose; a median rescues **1** more; the whole remaining ten cost 16° and
twenty-one wrong turns.

### What was bought and what was paid

**Bought:** no new failure mode and no wheel spent on a one-degree constant,
and the four body-follow constants stay **identical to the old app's** — which
is the row in F.3 that makes *"this is the behaviour Ryan already had, newly
instrumented"* provable rather than asserted.

**Paid:** he keeps losing roughly one body-turn in seventeen stretches of
holding still, always on a stretch only a second or two longer than the hold.
He also keeps the staircase (`HOLD_S`, by design) and the 5–6° residual
(`DEAD_ZONE_DEG`, settled in F.3). **If he raises stillness again, this gate is
not the thing to change:** a demand that swings 9–15° while his bbox moves
0.030 is perception's, and it is the same signal as the identity churn already
on the Phase 4 list.

### Where the judgement is, stated plainly

**Measured:** every table above; the 98-fire calibration; hold 3's frames; the
distributions and their separation; the filter comparison; the 10 missed
stretches; the 8.97° p95.

**Judgement, and reversible by the orchestrator:** that 8.97 being 0.97° from
8.0 is a finding that the constant is right rather than an instruction to move
it. The pre-committed rule, read to the letter, selects 9.0°; its measured cost
on this journal is **zero** moving-window false-passes and its measured benefit
is **five fires, two of them during stillness, in twenty-four minutes**. The
patch is written out in `bench/40/gx10-1/partB2/DECISION.md` and can be taken
as-is if that trade is judged worth a wheel — it is one constant, one comment,
and two documentation rows (`docs/rules/body-motion.md` §7's "identical" claim,
and F.3's four-constant table) that must move with it.

**One hypothesis of mine was wrong and is recorded as wrong:** the argument
predicted that identity churn would be what breaks the gate during stillness.
It is not — **488 of the 493 failing still windows (99.0 %) are oscillatory**,
and only 5 carry a step or an id change. The churn is real and it is what
silenced hold 3; it is not what trips the jitter test.

## Part C.1, decided: the actuator is retired, the alarm is kept

**Decision taken 2026-09-17, on the ledger read above.** The self-heal's
**restart action** is retired for the thin shell. Its **dark-camera detection** stays
exactly as it is.

**Three reasons, and the third is the one the ledger bought:**

1. **The shell reports its own camera fault** (task 38) on `/status`, so an outside
   observer is no longer the only witness that the camera is dark.
2. **`restart-current-app` answers 400 for ever once an app is DONE** (results 37
   B.1.7), so the POST can act **only while the shell is alive** — precisely the case
   the shell can already report on itself. **It cannot reach the failure it would be
   most wanted for.**
3. **The one time it fired, the instrument recorded the request's failure and not the
   action's outcome.** One attempt in the mechanism's life, `status: None`,
   `TimeoutError`, and a camera that went healthy 46.9 s later for reasons we cannot
   name. A self-heal that cannot tell whether it healed is not a safety net; it is a
   thing that must be re-verified every time it is trusted.

### What actually changed, which is less than it sounds

**No code path was removed, because there was none to remove — the POST has never been
on by default.** `ARM_ENV` must say yes, `under_test()` refuses it outright whatever the
environment says, and `tests/deploy/test_perception_unit.py:123-124` already binds the
deployed env to `PERCEPTION_ALLOW_APP_RESTART=0` and asserts `=1` is absent. Planning
asked for "removed or left disarmed by default with the reason in its docstring,
whichever is smaller", and **disarmed-with-the-reason is smaller by a wide margin**:
removal would touch 39 references in `ingest_head.py`, 20 in `tick.py`, the `row_keys`
events, the console's perception view and four test files, to delete a mechanism that is
already off.

So the change is the reason, written where someone stands when they are about to turn
it on:

    perception/src/perception/ingest_head.py   AppRestarter.__doc__  -- the decision, the three
                                                                        reasons, and what is kept
    deploy/perception.service                  the arming comment    -- "retired for the thin shell:
                                                                        leave it at 0"

`tests/deploy/test_perception_unit.py` and `tests/rules/test_perception_ingest.py`:
**47 passed.** The guard that enforces the decision already existed; what it lacked was
a statement of why it should never be lifted.

### The two things deliberately left running

**The alarm.** `CameraHealth` still goes DARK, `camera_fault` rows are still written
every 10 s, and the state still reaches `/health` and the console. **Retiring the
actuator does not retire the alarm** — the detection is the half that has always worked,
and it is how this fault has actually been seen every time.

**The counterfactual row.** `consider()` still runs and still records its suppressions.
That is deliberate: a row saying *"this is where a restart would have fired"* is dated
evidence, and it is evidence **the Pi does not keep** — when this was written the daemon
journal's oldest entry was 2026-09-15T17:23:01+01:00, about a day and a half of
retention. The 2026-09-14 05:25:10.694Z row is exactly that: the task 37 window, proved
from the ledger rather than from the account of it.

## Part B3 steps 1 and 3: the card's gains read at start, and the ratio that makes the next drift a number

Built 2026-09-17 on gx10-1, on top of `d42d695`. `body` 0.6.0 → **0.7.0**. **Published
to the repo, not to the robot**: the shell runs from its own installed wheel on the Pi,
so none of this is live until a redeploy at the gate.

### The shape is a FLOOR, not a value, and the reason is a rule this project already has

The brief said the shell *"asserts the known value (the eyes' rule: a known state on
start, never inherited)"*. The eyes' rule is right and the obvious reading of it here is
wrong, because of a second rule in the same file: **a restart is a publish**, and
restarts are frequent. Ryan drives the playback control himself — `POST /api/volume/set`
at 07:44:35Z, 07:44:51Z and 07:44:53Z — so a shell that slammed a hardcoded value would
overwrite his dial on every publish, and the robot's volume would become a function of
how recently something restarted.

So what is asserted is a floor. Below it the control is raised and the shell reports what
it found; at or above it **nothing is written**. That keeps his intent wherever he
plausibly has one and still makes the silent-deafness fault impossible, **because the
fault was the control at the bottom of its range, not at a value anyone chose.**

### The floor values, and which are measured and which are judged

Both controls are INTEGER 0..60 mapping linearly to −60.00 dB .. 0.00 dB, so each floor
is a specific integer with a specific dB meaning.

| control | floor | dB | basis |
|---|---|---|---|
| `numid=10 'Headset Capture Volume'` | **60** of 60 | 0.00 dB | **measurement** |
| `numid=5 'PCM Playback Volume'` | **0** (never raises) | — | **judgement** |

**Capture, from measurement — and the caveat is part of the choice.** The record holds
exactly two operating points of this control and they are the endpoints. 60 works: three
turns ending `silence:0.35` at 04:23:39–04:24:15Z on 2026-09-16, the first `silence:`
ends in six and a half hours, taken minutes after the restore. 0 is silent for about
seven hours while STT goes on transcribing. The old app ran pinned at max for its whole
life and `asound.state` of 2026-09-09 saves 60/60. **Nothing between has ever been
measured, so 60 is the only value proved *sufficient* and is not a demonstrated
*minimum*, and the constant says so about itself.**

**Why no lower floor with a margin could be justified.** The old app's audit puts
quiet-room ambient peak RMS at 70–290 with the control at max; the probe during the
fault measured 12 at −60 dB. Sixty decibels is a factor of a thousand and **70/1000 is
0.07, not 12** — so the bottom of this control's range is dominated by the converter's
own noise floor and the two ambient numbers **do not define a line to interpolate on**.
Silero's 0.5 is a probability from a model, not a level, and nothing in this repo has
measured that probability against this room at a known attenuation. **Any intermediate
floor would be a round number wearing an argument.** The measurement that would let it
come down is a sweep of `numid=10` against VAD events on one voice in this room; it is a
window on the robot and **it has not been run.**

**What the capture floor costs, said out loud:** the dashboard's microphone slider does
not survive a restart below 100. Deliberate — nothing on the record shows Ryan ever
lowering the microphone on purpose, and the only lowering there has ever been is the one
he complained about — and it is `BODY_CAPTURE_GAIN_FLOOR`, an `.env` line, not a
redeploy. Not a clipping risk: at 60, with him close and deliberate, **72 samples of
1,920,000** were at or near full scale. 0.0037 %.

**Playback, from judgement, and labelled as such.** There is no measurement saying a
playback floor is unnecessary; there is an argument, and it is the asymmetry of the two
fault shapes. **A capture gain at the bottom is silent** — the only instrument was a
person asking "is it hearing me", and it ran seven hours. **A playback gain down is
audible to anyone in the room**: Ryan noticed thirteen decibels himself and said so. A
floor here would fight him on the one control he actually uses. Same mechanism, no
special case, and `BODY_PLAYBACK_GAIN_FLOOR` is there if an evening ever costs what a
night did.

### `amixer`, not the daemon's route — and one reason settles it on its own

1. **The route is a proxy and this is a direct read.** It answers 0–100: 47 of 60 reads
   as 78, 60 reads as 100. It cannot express −13.00 dB, cannot say which of the card's
   controls it touched, and it rounds. **The whole fault was invisible because nobody
   read the decibels.**
2. **A Python ALSA binding is not available and cannot be.** `body/pyproject.toml`
   declares `dependencies = []` because the wheel installs on the robot with `--no-deps`
   — the SD card is 91 % full — so a declared dependency is a promise the install path
   cannot keep. `subprocess` is the standard library. **This one decides it without the
   others.**
3. **Every other device read in this shell is direct**: pyserial for the eyes, GStreamer
   for the camera, PortAudio for the audio. The only daemon HTTP in the shell is
   `wayback.py`, which is an *action*.
4. It does not depend on the daemon being well. Either way the read is on its own thread
   under a bounded `subprocess.run(timeout=2.0)`.

**The one argument for the route, which is a real cost of this choice and is
UNVERIFIED.** A write through the route leaves the daemon's state and ALSA agreeing
afterwards; a write through `amixer` may leave the dashboard's slider showing the old
number until the daemon next reads the card. Proving it either way needs a write to the
live robot's mixer, which this task forbids. It is bounded by the fact that **a raise
happens only from below the floor**, i.e. only in the fault case, and `/status` records
the raise and the value it raised from.

Cost measured, not assumed: `/usr/bin/amixer`, alsa-utils 1.2.14, already on the Pi;
`pollen` is in group `audio` (both read 2026-09-17T07:54:05Z). Two `cget` calls once per
start, on a worker thread, never per tick.

### A NUMID IS AN ADDRESS, NOT AN IDENTITY — found on this box, not reasoned about

    gx10-1, 2026-09-17:  amixer -c 0 cget numid=10
      numid=10,iface=MIXER,name='IEC958 Playback Default',index=1

Card 0 on gx10-1 is the HDMI audio. The call **exits 0** and returns a completely
different control. A floor applied by numid alone, after a firmware update or a card
renumbering on the Pi, would write to whatever now sits at that address. So the
control's **name is checked against the spec before its value is judged and long before
anything is set**, and a mismatch is a fault — the card's gains are then unknown, which
is the state this service exists to make loud. Seen to fail: with the check removed, a
control named `'Mic Boost'` at numid=10 is raised to 60 and the log says so.

### And the old app's own note about these controls is wrong, which is the root cause

`RRRobot/robot/src/rrrobot/config.py:241-250`, of `MIC_GAIN`: *"This is the only working
mic-level control on this robot: the USB audio card's ALSA mixer controls are decorative
and the daemon's PipeWire-based volume UI acts on an empty audio graph."*
`docs/rules/body-audio.md` section 2 carried that forward as *"a hardware fact about this
robot"*.

**It is refuted by measurement** — results 40's before/after on Ryan's voice is a peak
ratio of 992.9× = **59.9 dB** against a control that moved sixty. **That belief is why
nothing in `brain/`, `body/` or `perception/` ever read the control**, and therefore why
one instance cost six hours and the other sat unread for two days. Section 2's port note
is corrected in place and points at section 21.2; **the quote stays**, because the old
code really does say it and the next reader has to see both.

### What is on the surface

`/status` gains a `gains` block — **never `null`**; with `BODY_MIXER=0` it reads
`disabled` with the reason, because *"nobody looked"* and *"looked and found nothing
wrong"* must not be the same reading.

Per control: `values`, `db`, `min`/`max`, `floor`, `floor_db`, `floor_basis`
(`measurement` | `judgement` | `configured`), `floor_reason`, `below_floor`, `raised`,
`found`/`found_db` (what it was before a raise), `error`, and **`source` — the exact
argv that produced the reading**, so a reader can run it and get the same number.
`state` uses `eyes.state`'s vocabulary: `unknown` while the worker is still looking
(**never `ok`**), `disabled`, `fault` on any unreadable control **or a raise that was
attempted and did not take**, `ok` otherwise.

It is **local only** and deliberately not a field on the frozen v2 `status` frame.
`health()`'s `audio` stays what it is: whether a **device opened**. **A card that opened
at −60 dB is a healthy device at a useless level**, and collapsing those two into one
word is how this stayed invisible for seven hours.

**Nothing here can stop the shell starting or serving.** The reads, the parse and any
raise are on the service's own daemon thread — `EyesController.start()`'s contract
exactly. It takes no teardown step: **the plan is still eleven**, so the journal's
teardown table keeps its shape on the robot.

### C.3's shell half, and the bind hazard resolved rather than implemented

`http_host = "0.0.0.0"` becomes `http_hosts = ("127.0.0.1", "192.168.88.2")`. A wildcard
in `BODY_HTTP_HOST` is refused with the default kept and the reason on `/status`.

**The hazard was that `httpapi.serve`'s "a refused bind is worth failing the start for"
was written against a port conflict — the only way a `0.0.0.0` bind can fail — and
binding a named interface introduces a second way the rule was never written for.** A
robot whose eth1 is down at boot would have had no app at all, which is strictly worse
than the exposure being fixed: an unreachable port is an inconvenience, a robot with no
app is an outage.

Resolved: **the first address (loopback) is required and its failure stays fatal** —
loopback is up on any box that booted, so it can only fail the *original* way, which is
what makes the old rule exactly right for it and wrong for the head link — and every
other address is best-effort, logged at ERROR with an `http.bind_errors` row on
`/status`. **A head link that is down is a status fault, not a dead robot.** One
tightening beyond the leaning: if the required address fails, **every already-opened
socket is closed before raising**, so a half-open surface nobody owns cannot survive
`stop()`. The docstring now states both failure modes and which one the split is for.

Also corrected: `brain/src/brain/tools/config.py`'s `DEFAULT_CAMERA_URL` moves off
`10.0.0.43` to the head link, so **the default and the deployment agree** instead of the
default being masked by an env override that someone could drop.

### Step 3: the rule, and the ratio

`docs/rules/body-audio.md` **section 21** carries the rule with its five-row symptom
table (`partial_stall` and never `silence:N`; STT healthy; gates admitting; the mic path
carrying bytes; the person reporting *intermittent* hearing), both dated instances with
the daemon's own log lines, the floors with their basis, and the two things that **fit
and are not shown** — the ambient numbers not defining a line, and F.2's close speech as
the explanation of the 66-minute gap.

`GET /health` → **`voice.vad_per_turn`**:

    {"events": 14, "turns": 7, "per_turn": 2.0, "recent_turns": 7,
     "recent_per_turn": 2.0, "pending": 0,
     "kinds": {"speech_start": 7, "speech_end": 7},
     "reasons": {"silence": 7}}

Healthy is **about 2.0** — a `speech_start` and a `speech_end` per turn. The fault of
2026-09-15 reads **0.0** with `turns` climbing and `reasons.partial_stall` taking every
one. **`null` is not `0.0`**: a ratio with no denominator is not a measurement, and a
fresh brain reports `null`.

`recent_per_turn` over the last twenty turns is the field to read, and **that is the
whole point rather than a refinement: the gain changed mid-session and the brain never
restarted**, so by the time Ryan complained a lifetime mean carried hours of healthy
turns. Staged in the tests: twenty healthy turns then ten deaf ones leaves the lifetime
mean at **1.33** — a number nobody would blink at — while the recent window is already
at 1.0, and ten more put it on the floor.

The denominator is taken in `_emit` and **not** `_finalize`, because the commit watchdog
can follow a `_finalize` that got no engine final, and a turn counted at both would be
**one turn with two denominators** — a ratio drifting downward on a healthy session,
read as this very fault.

### Seen to fail

Eight mutants, each reverted, each named with the tests that went red — the floor
comparison, the raise, the `cset` read-back, the control-name check (where the log
showed a stranger's control raised to 60), the `gains` block, `gains.start()`, the naive
"any bind failure is fatal", and the wildcard check. Plus `note_event` and `note_turn`.
**37 new tests, and every fault test has a partner run on the same counter with input
that flips it**, so none can pass vacuously. Re-run here across the touched files: **128
passed**.

### Untested until the robot, and recorded as such

* **The raise has never run against the card.** Every test drives an injected fake; the
  robot's mixer was deliberately not written to. `pollen` being in group `audio` is not
  proof a `cset` takes.
* **Whether the daemon's dashboard slider follows an `amixer` write** is unknown, and
  cannot be known without that write.
* **The capture floor is not a demonstrated minimum**, only the value proved sufficient.
* **The LAN exposure is still live.** Measured from gx10-1 at 2026-09-17T08:38:57Z:
  `http://10.0.0.43:8765/healthz` answers **200** on the running `body 0.6.0`. It closes
  at the redeploy, not at this commit.

## The 0.7.0 window, opened and closed without the publish

**08:56:17Z → 08:58:38Z on 2026-09-17. Two minutes twenty-one seconds of downtime, and
the robot came back on the version it went down on.** The install was refused by this
session's permission classifier, as it was on 2026-09-14, and the window was closed
rather than worked around.

### The gate, both halves, and the direct read is the one that passed it

    26 runs in the previous two hours, ZERO with a non-terminal newest row
    last turn 2026-09-17T07:54:07.125Z, one hour and two minutes before the stop

The **direct read** is the gate — a run whose newest row is `PENDING` or `STREAMING`,
counted per `run_id` the way task 36 Part L taught it — and it came back zero. The
five-minute proxy was satisfied twelve times over and was not what the decision rested
on.

### The pre-flight, all of which survives the abort

| | |
|---|---|
| wheel | `body-0.7.0-py3-none-any.whl`, **358,763 bytes** |
| sha256 | `f65ded7359c5154646864030c8c934209d155291579de0671b1279afd6978ec1`, **matching on both boxes** |
| contents | **44 files**, `Requires-Dist` **0**, `Requires-Python <3.13,>=3.12` |
| way back | `/tmp/body-0.6.0-py3-none-any.whl` on the Pi; `body/env/wheels/body-0.6.0-py3-none-any.whl` here |
| robot `.env` | `/venvs/apps_venv/lib/python3.12/.env` — **no `BODY_` keys at all**, and it names neither `0.0.0.0` nor `10.0.0.43` |
| build line | `uv build body --wheel -o body/env/wheels` |

Pre-state at 08:56:08Z: **LAN `healthz` 200** — the exposure, live — head link 200 on
`body 0.6.0`, camera 200 at **161,644 bytes**, app `running` / `source_kind installed`,
and both gains 60/60 = 0.00 dB on the daemon's routes and on `amixer`.

### The order is what made the abort clean, and it was chosen for that

Planning's instruction was to set the capture control to 30 immediately before the app
restart, so the shell's raise would be exercised against the real card for the first
time. **I sequenced it after the install — stop, install, set 30, start — rather than
before**, precisely so that a refused install would leave nothing to unwind.

It did. The refusal landed between the stop and the install, so **the microphone was
never moved**: it read 60/60 = 0.00 dB at 08:58:38Z, unchanged from 08:56:08Z. Had the
gain been set first, a refused install would have left the robot half-deaf with no
publish to explain it — the exact shape of the fault this whole part exists to close.

### The refusal, verbatim, and where it went

    ssh pollen@10.0.0.43 '/venvs/apps_venv/bin/pip install --force-reinstall \
        --no-deps /tmp/body-0.7.0-py3-none-any.whl'
    -> Permission for this action was denied by the Claude Code auto mode classifier.

**It was not routed to the planning session or to gx10-2.** A peer running what this
session was refused launders the refusal, and that rule does not bend because the reason
for a refusal looks arbitrary. It went to Ryan, as it did on 2026-09-14.

### The way back, confirmed step by step

    08:56:17Z  POST stop-current-app
    08:56:21Z  current-app-status -> null          (stopped, and NOT error)
    08:56:48Z  head-link healthz -> curl (7)       (confirmed down)
    08:58:31Z  POST start-app/body -> "starting", then "running" in the same second
    08:58:38Z  healthz {"app":"body","ok":true,"version":"0.6.0"}
    08:58:38Z  camera 200, 159,274 bytes
    08:58:38Z  amixer numid=10 -> 60,60 / 0.00 dB

**No step was reported before its own confirmation returned.**

### Two things found while the window was open, both mine

**`make robot-build-wheel` builds the OLD APP's wheel, not the shell's.** Its help text
says *"uv build the Pi wheel into body/env/wheels; robot untouched"*, and it does that
for `rrrobot`, from **`~/Repos/RRRobot`** — Ryan's repo. I ran it before reading it. It
wrote into that repo's **pre-existing untracked `robot/build/` directory** (created
2026-09-07 21:19), leaving `robot/build/bdist.linux-aarch64` with today's mtime. **No
tracked file changed.** The one modification `git status` reports there — `M
robot/pyproject.toml`, version 0.2.556 → 0.2.566 — has mtime **2026-09-07 21:19:43 and
is not mine**. Both are **left exactly as they are**: cleaning Ryan's repo is no more
mine to do than modifying it. The shell's wheel is built with `uv build body --wheel -o
body/env/wheels`, and that is now written down where the wrong target isn't.

**A hung process of my own had been on the Pi for two days.** Pids 1461958/1461960, the
`build_motion_seam()` pre-flight from **2026-09-15T00:07:46Z**, elapsed **2 d 8 h 49 m**
when found. It held **no device fds** — checked before touching it — so it was not the
cause of anything and it was not holding the motion bus. It was a leak I simply had not
looked for. Killed by PID, both confirmed gone. **The pre-flight rule says run the
production entry point before a window; it does not say anything about what to do with
the process afterwards, and for two days nothing did.**

### The brain's half published on its own, deliberately apart from the shell's

**09:01:55Z → 09:02:00Z, five seconds.** The gate was re-read in the same minute and was
still clean: **26 runs in two hours, zero non-terminal**, last turn 07:54:07.125Z, 67
minutes earlier. `git status -- brain/` was empty, so the restart published exactly what
was committed and nothing that was merely on disk.

**Why separately, when planning's sequence had it inside the shell's window**: two
changes in one publish is how a regression becomes unattributable. The brain's half —
`voice.vad_per_turn`, the two counter calls in `turn_end.py`, and the camera-URL default
— has nothing to do with the shell's wheel, so publishing them together would have
bought one window and cost the ability to say which one broke anything. **Separating
them costs five seconds.**

Confirmed after:

    voice.vad_per_turn = {"events":0,"turns":0,"per_turn":null,"recent_turns":0,
                          "recent_per_turn":null,"pending":0,"kinds":{},"reasons":{}}

**`per_turn` is `null`, not `0.0`, on a fresh process** — the distinction the field was
built around, seen working on the first read rather than asserted in a test. A ratio
with no denominator is not a measurement, and a brain that has answered nobody yet must
not look like a brain that has gone deaf.

The shell reconnected on its own: `link.attempts 5`, `brain_identity` naming the new
instance `ff8ebf24f4f8`, session `reachy`, protocol `body/2`. `store_server` still
reports `max_line 8388608, refused 0, oversize 0` — the task 39 readline fix, still
holding across a restart.

**Still 0.6.0 on the robot.** The shell's half of this publish is waiting on the install.

## Part C.2: the daemon wedge — the mechanism says neither app was involved

Written 2026-09-17T09:17:08Z. The daemon's return-to-zero block was read once more, **read-only over
ssh on the Pi**, and the question C.2 asks — *"whether the shell's own stop can avoid
the bus glitch"* — has a clean answer that the two samples do not give: **no, and the
reason is that the app is already dead when the dangerous code runs.**

### Where it is, and it is not where the brief says

The brief names *"pid 925, `/opt/reachy_overrides/daemon_main.py`"*. Both are off by one
step and the correction matters for anyone following the instruction:

* **pid 925 is gone.** The daemon is **pid 2298875**, started
  **2026-09-15 20:10:27 +0100 = 19:10:27Z** — which is the `sudo` restart of results 39
  F.1, so **the process serving the robot right now is the one Ryan pulled out of this
  very wedge.** 925 is the pid in the oldest retained journal line
  (2026-09-15T17:23:01+01:00 = 16:23:01Z), i.e. the daemon *before* that restart. Pid
  **926** today is `shutdown_monitor.py`, a different service.
* **`daemon_main.py` is a wrapper, not the daemon.** 1,052 lines of camera monkey-patch
  that `runpy`s the real `app.main`. The stop path is in the installed package:
  **`/venvs/mini_daemon/lib/python3.12/site-packages/reachy_mini/apps/manager.py`**,
  `reachy_mini` **1.10.0**, sha256 `c4df2595…18876`. **All line numbers below are Pi
  paths, not repo paths.**

### The block, and the four unguarded bus writes

`AppManager.stop_current_app` (`manager.py:301`) ends with `self.current_app = None` at
**`:383`**, *after* a return-to-zero block at `:348-381`. Anything raising out of that
block leaves `current_app` set at `STOPPING` for ever. `is_app_running()` (`:99-106`)
counts `STOPPING` as running, so `start-app` answers *"An app is already running"*
(`:144`); `stop_current_app` refuses a second stop in that state (`:305-307`) with *"No
app is currently running"*. **Two 400s whose messages contradict each other, and no
third call.**

The exception lands on `backend.enable_motors()` at **`:362`**, which is **outside** the
`try` that opens at `:364`. `enable_motors` (`robot/backend.py:352`) is four bus writes;
the `goto_target` below it is one and is guarded. `/api/daemon/restart` does not clear
it — the force-release its own `daemon.stop()` docstring asks for was never added.

### What I went looking for, and found: the app is not in the window

**The mechanism is worth more than the two samples and it says the difference between
them is not a property of either app.**

1. **On the wireless robot the daemon owns the serial bus.** `find_serial_port` has
   exactly one caller in the daemon (`daemon.py:871`) and none in any app path; an app
   reaches the motors only through the daemon's SDK websocket. **No app issues a bus
   transaction, ever.**
2. **By the time `:348` runs the app process is already dead** — SIGINT and a 20 s
   `wait_for` at `:329`, or SIGKILL at `:336` — **and its monitor task is cancelled**
   at `:342`. The bus traffic that can glitch is the daemon's own, issued after the app
   no longer exists. **Nothing an app does at exit is inside that window.**

### The one lever an app has, and the arithmetic that closes it

`manager.py:354` forks on the head's distance from the sleep pose. Inside
`SLEEP_POSE_MAGIC_DISTANCE = 10.0` magic-mm the daemon takes a limp branch — one bus
write, and none at all when the mode is already `Disabled` (`robot/backend.py:614-615`).
Outside it, `enable_motors()` plus a 1 s `goto_target`.

**The shell cannot reach that branch and it is not close.** `ParkVoice`
(`body/src/body/motion/voices.py:1573-1577`) pulls every channel to **zero**, the
neutral pose `INIT_HEAD_POSE = np.eye(4)` (`reachy_mini/reachy_mini.py:54`, a Pi path).
Against `SLEEP_HEAD_POSE` (`abstract.py:1214`):

| | |
|---|---|
| translation | 48.76 mm |
| rotation | 24.36° |
| the daemon's own sum, 1° ≈ 1 mm (`interpolation.py:200-202`) | **73.12 magic-mm** |
| the threshold | **10.0** |

**Computed here from the two constants as read on the Pi, with the daemon's formula
re-implemented — not run against the daemon.** 7.3× outside the radius; no rounding
brings it in. And reaching it would mean every app exit leaves the robot slumped and
detorqued instead of standing at neutral, to buy a *reduction* and not a fix:
`set_motor_control_mode` at `:356` is also outside any `try`.

**So the honest statement of the two samples is:** one stop of the old app wedged
(2026-09-15 18:07:42Z), one stop of each app did not (2026-09-17 07:37:46Z and
07:38:58Z). **One sample each, and the source gives no mechanism by which the app could
be the variable.** What the shell can do is what it already does: stop inside the
daemon's budget. `TEARDOWN_BUDGET_S = 10.0`, half of the daemon's 20.

### Where it is written, and why a new file

**New file: `docs/rules/pi-daemon.md`.** Both candidates were read first.
`body-motion.md` opens with a provenance header binding every path in it to
`~/Repos/RRRobot` at `487a4db`, verified byte-for-byte against the installed wheel —
**Pi paths from a package this project does not own would break that contract on its
first line.** And the deciding argument is the shelf life: `body-motion.md` documents an
app being retired, while **nothing in this wedge retires.** Every app this robot ever
runs stands on `stop_current_app`. `docs/rules/README.md` carries a paragraph saying
this is the one non-RRRobot document here and why.

It holds the provenance (versions, digests, the BST note), the block with its line
numbers, the five-point symptom, the recovery, and section 4's answer to "can the app
avoid it". **The symptom's cheap discriminator is the lock**, and it is the part that
saves the hour:

    GET /api/apps/current-app-status      ->  "state":"stopping",  never changes
    GET /api/daemon/robot-app-lock-status ->  {"state":"free","holder_name":null}

`monitor_process`'s `finally` (`manager.py:284-289`) releases the lock whenever the
subprocess exits *"no matter how"*, and `:342` cancels that task **before** the
return-to-zero block. **So a wedged stop reads `stopping` with the lock already free,
while a genuinely slow stop still holds `local_app`.** The wait is bounded at about
21 s: the 20 s of `:329` plus the 1.0 s `goto_target` of `:373`, and nothing legitimate
sits past that.

### The recovery line, written and NOT run

    sudo systemctl restart reachy-mini-daemon.service

**Not run: it needs `sudo` on the Pi and `sudo` on the Pi is Ryan's.** Its costs are in
the rule file: it takes the camera, motors and audio down with it; the backend comes
back **limp** (`motor_control_mode: disabled` at 19:10:46.071Z on 2026-09-15, results
39 F.1); and **the app does not reliably come back by itself** — `startup-app` is set
(`body`, read 2026-09-17T09:03:39Z) but the startup app is armed to an **antenna touch
on an idle robot** (`startup_app.py:173-174`, `:220-229`), not to a daemon restart.
Start it by hand and confirm.

### One thing the record gains: a 400 from `stop-current-app` is ambiguous by construction

The 2026-09-15 stop returned 400 with *"Motor communication error!"*. That is not the
route rejecting the request — it is `apps.py`'s `except RuntimeError` (`:174`) catching
**a motor-bus error raised out of the return-to-zero block** and rendering it in the
shape of an ordinary refusal. The stop had already succeeded. Read the body, then read
`current-app-status`.

## Part C.3, the brain's half: 401 verified, and there is no brain route that reaches the daemon

### The finding that comes before the check

**No route in `brain/` reaches the Pi daemon at all.** Searched at
**2026-09-17T08:58Z**: `grep -rn "api/apps\|restart-current-app\|current-app-status\|:8000"
brain/src/brain/` returns only `127.0.0.1:8000`, which is **tier-A vLLM on this box**,
not the Pi. The only brain reference to the robot's own HTTP is
`brain/src/brain/tools/config.py:51`, `DEFAULT_CAMERA_URL` — a GET of a JPEG. The
daemon-reaching process on this box is **perception**'s `AppRestarter`
(`PERCEPTION_DAEMON_BASE=http://192.168.88.2:8000`), and Part C.1 retired its action.

So what C.3 can actually verify is the console's **app-controlling** surface:
`POST /api/robot/{action}` with `ROBOT_ACTIONS = ("start", "stop", "restart", "deploy",
"volume", "mute", "unmute", "beep")` — systemd on this box for the first four, body v2
frames to the running shell for the rest.

### The command and its exact output

The brain is **port 18800, not 8800** (`ss -ltnp`, 2026-09-17T08:58:43Z: three listeners,
`127.0.0.1`, `10.0.0.44` and `192.168.88.1`, pid 3468645). The probe is deliberately
`__not_an_action__`: `api.authorize(request)` is `console/api.py:1111` and the action
check is `:1112`, so **an unknown action proves the ordering** — 401 means auth ran
before dispatch — and it cannot act on the live robot even if the guard were broken.

    $ curl -s -w '%{http_code}\n' -X POST http://127.0.0.1:18800/api/robot/__not_an_action__
    {"error":{"code":401,"message":"a valid CONSOLE_TOKEN bearer token is required","detail":{"carriers":["Authorization: Bearer <token>","?token=<token>"]}}}
    401

Three more, same body, **2026-09-17T08:59:19Z** — including `beep`, the one action that
would be audible if the guard had not held:

    POST /api/robot/volume -> 401
    POST /api/robot/beep   -> 401
    GET  /api/health       -> 401

And with a **wrong** bearer, on all three bound addresses, **2026-09-17T08:59:28Z**:

    POST http://127.0.0.1:18800/api/robot/__not_an_action__    (bad bearer) -> 401
    POST http://10.0.0.44:18800/api/robot/__not_an_action__    (bad bearer) -> 401
    POST http://192.168.88.1:18800/api/robot/__not_an_action__ (bad bearer) -> 401

**No token value was read, printed or needed** — a request *without* one is the test.
`authorize` (`console/api.py:452-465`) compares with `hmac.compare_digest`, and a brain
with no `CONSOLE_TOKEN` mounts **no console at all** (`app.py:1571`), so "open console"
is not a mode this brain has.

**What is proved:** the console's app-controlling routes answer 401 to an
unauthenticated request on every address the brain listens on, and the guard runs before
the action is looked at. **What is not proved:** anything about `/api/events` or the
realtime socket, which were not probed.

## Part C.3, the nftables half: written out, NOT run, and the brief's address list would break the robot's control

### Checked, not assumed: the Pi has nftables and no iptables at all

Read **2026-09-17T09:00Z** on the Pi, no `sudo`:

    dpkg -l | grep nftables               ->  nftables 1.1.3-1
    /usr/sbin/nft --version               ->  nftables v1.1.3 (Commodore Bullmoose #4)
    ls /usr/sbin/iptables /sbin/iptables  ->  No such file or directory  (both)
    systemctl list-unit-files             ->  nftables.service   disabled   enabled
    /etc/nftables.conf                    ->  the stock Debian skeleton: flush ruleset and
                                              three empty inet filter chains, no policy line
    lsmod                                 ->  ip_tables (refcount 0), x_tables; nf_tables ABSENT

**So nftables is the only option and, as far as can be seen without root, nothing is in
force.** That last clause is an **inference** — `nft list ruleset` needs root — from
`nf_tables` not being loaded and the service being disabled.

### THE RULE AS BRIEFED WOULD CUT OFF RYAN'S ROBOT CONTROL, AND THIS IS MEASURED

The brief says *"restricting the daemon's port to localhost and the head link
(192.168.88.1)"*. **Every client IP in the daemon's retained journal**
(2026-09-15T17:23:01+01:00 = 16:23:01Z to now), with the query that produced it:

    journalctl -u reachy-mini-daemon --no-pager | grep -oE "INFO - [0-9.]+:[0-9]+" \
      | sed 's/INFO - //; s/:[0-9]*$//' | sort | uniq -c | sort -rn

| source | requests | who |
|---|---|---|
| **10.0.0.32** | **35,490** | Ryan's **Reachy Mini Control desktop app**, over Wi-Fi |
| 192.168.88.1 | 149 | gx10-1 over the head link (perception's restarter, our probes) |
| 127.0.0.1 | 8 | the app itself |
| 10.0.0.44 | 6 | gx10-1 over the **LAN** |

**99.5 % of the daemon's traffic is the address the brief's rule would drop**, and it is
the only way Ryan drives the robot's volume and app list. The proof is his own actions —
the same three writes results 40 Part B3 is built on, seen from the daemon's side:

    Sep 17 08:44:35 +0100  10.0.0.32  "POST /api/volume/set HTTP/1.1" 200
    Sep 17 08:44:51 +0100  10.0.0.32  "POST /api/volume/set HTTP/1.1" 200
    Sep 17 08:44:53 +0100  10.0.0.32  "POST /api/volume/set HTTP/1.1" 200

= **07:44:35Z / 07:44:51Z / 07:44:53Z**. And the web dashboard on `:8000/` answers *"Web
Dashboard Deprecated … replaced by the Reachy Mini Control desktop app"*, so the desktop
app is not one option among several; it is the only one.

**It would also break our own redeploy**: `body/deploy/_common.py:57` defaults
`ROBOT_HOST` to **10.0.0.43**, so `robot_deploy.py` stops and starts the app over the
LAN unless `ROBOT_HOST=192.168.88.2` is set.

So the line below carries **three** accepts, not two. Dropping the third is a decision
about Ryan's own tooling and is his to take, not the brief's to assume.

### The lines, for Ryan, NOT RUN

    # One dedicated table, so the way back is one line and the stock ruleset is untouched.
    sudo nft add table inet hexapod
    sudo nft 'add chain inet hexapod input { type filter hook input priority 0 ; policy accept ; }'
    sudo nft add rule inet hexapod input iif lo tcp dport 8000 accept
    sudo nft add rule inet hexapod input ip saddr 192.168.88.1 tcp dport 8000 accept
    sudo nft add rule inet hexapod input ip saddr 10.0.0.32 tcp dport 8000 accept
    sudo nft add rule inet hexapod input tcp dport 8000 drop

**The way back, one line, complete:**

    sudo nft delete table inet hexapod

That is the whole reason for a dedicated table rather than rules added to `inet filter`:
the table did not exist before, so deleting it restores the prior state exactly and
there is no rule handle to find. Check with `sudo nft list table inet hexapod`, and from
gx10-1 with no `sudo` at all:

    curl -s -o /dev/null -w '%{http_code}\n' --max-time 5 http://10.0.0.43:8000/api/apps/current-app-status     # expect 000
    curl -s -o /dev/null -w '%{http_code}\n' --max-time 5 http://192.168.88.2:8000/api/apps/current-app-status  # expect 200

**To survive a reboot** it has to be in `/etc/nftables.conf` — which begins `flush
ruleset`, so the block goes after the stock table — and `nftables.service` has to be
**enabled**, which it currently is not:

    table inet hexapod {
        chain input {
            type filter hook input priority 0; policy accept;
            iif lo tcp dport 8000 accept
            ip saddr 192.168.88.1 tcp dport 8000 accept
            ip saddr 10.0.0.32 tcp dport 8000 accept
            tcp dport 8000 drop
        }
    }

    sudo systemctl enable --now nftables.service

The way back from the persistent half is deleting that block and
`sudo systemctl restart nftables.service`; `sudo systemctl disable --now nftables.service`
returns the box to where it is today.

### What about this rule I could NOT verify, said plainly

* **Whether any ruleset is loaded now.** Inferred from `lsmod` and the disabled unit;
  `nft list ruleset` needs root. If something else is already filtering, a second base
  chain at the same priority is still safe (a `drop` anywhere is final), but "nothing is
  in force" is not proved.
* **Whether `10.0.0.32` is Ryan's only client.** It is the only non-gx10-1 address in
  the journal, but the journal retains about two days. A phone or a second laptop that
  has not connected since 2026-09-15 would not appear.
* **`drop` versus `reject`.** `drop` makes a blocked client hang until its own timeout —
  right against a scanner, confusing against a person. Chosen for the scanner; flagged
  because the next person to debug it will see a hang, not a refusal.
* **IPv6.** The daemon binds `0.0.0.0` (IPv4 only), so the `ip saddr` accepts cannot
  match an IPv6 packet and it falls to the final `drop`. That is reasoning about the
  ruleset, not a test of it.
* **Nothing was run.** Not the rule, not the way back, not `nft list`. `sudo` on the Pi
  is Ryan's.

### And the exposure is still live, measured

**2026-09-17T09:09:27Z**, from gx10-1 with no token:

    http://10.0.0.43:8765/healthz                     -> 200   (the shell, body 0.6.0)
    http://10.0.0.43:8000/api/apps/current-app-status  -> 200   (the daemon)

The shell's live `/status` reads `version 0.6.0`, `http.port 8765`, `bound: true` —
**the pre-B3 wheel, still binding `0.0.0.0`.** C.3's shell half closes at the redeploy,
not at the commit; the daemon's half does not close at all without the line above.

## Part C.4: closed by retirement — and the guard the brief cites is not the guard

**Verdict: the item is closed, and the closure as the brief describes it was not sound.**
Two things had to be fixed to make it true.

### One: the AST walk does not cover this key, shown rather than argued

`eca8169`'s walk (`tests/body/test_shell_wayback_and_config.py`,
`test_every_body_key_is_read_through_pick_not_the_process_environment`) filters on
`key.startswith("BODY_")`. Run **verbatim** over a `load` that reads
`REACHY_CAMERA_MODE` straight out of `os.environ`:

    task 38 walk, run verbatim over a load that reads REACHY_CAMERA_MODE from os.environ
    offenders = []

**It passes the exact wrong form.** It is the guard for the shell's own keys and for no
others, and citing it for item 16 would have been a checker that reads a key the writer
does not use — the fault this project has now found four times.

The guard that does exist is structural, not asserted: `body/src/body/shell/config.py`
reads the four `OLD_APP_CAMERA_KEYS` from **`file_values` alone** — *"Read, never
obeyed"* — never through `pick` and never through `environ.get`. **Now asserted too**,
two tests beside the task 38 walk:
`test_the_old_apps_camera_keys_are_never_read_from_the_process_environment` and its
seen-to-fail partner (which also asserts that the task 38 walk finds **nothing** to
complain about in the same bad source, which is the whole point). **Seen to fail against
the real file**: with `config.py`'s dict comprehension mutated to
`environ.get("REACHY_CAMERA_MODE")` the test goes red naming the key; reverted,
`git diff` clean. `tests/body/test_shell_wayback_and_config.py`: **21 passed** (19
before).

### Two: `REACHY_CAMERA_MODE` IS set on this robot, and `body-camera.md` said it was not

The brief's note is right that the shell defines `ENV_CAMERA_MODE`. Chasing it found
something better. Read on the Pi **2026-09-17T09:03Z**, read-only:

    /etc/systemd/system/reachy-mini-daemon.service.d/override.conf   (root, dated 2026-05-19)
      Environment="REACHY_CAMERA_MODE=R2304x1296at30fps"

and the daemon copies its **whole environment** into every app it starts —
`app_env = os.environ.copy()`, `reachy_mini/apps/manager.py:189` (a **Pi path**),
scrubbing only eight `GST_*`/`XDG_*` keys, of which this is not one. The old app's own
docstring says so out loud: *"set by the daemon's systemd drop-in, which child processes
typically inherit"* (`RRRobot .../_camera_override.py:17-19`).

**So `docs/rules/body-camera.md` section 11's row was wrong** — it read "commented out
in `robot.env`" as "unset", and concluded *"mode discovery takes section 9's second path
every boot"*. It takes the **first** path, every boot, and has since 2026-05-19.
Corrected in place as **section 11.1**, with the original conclusion quoted, section 9's
row pointed at it, and the lesson stated: a key can be set in three places on this robot
and that file had read one.

**It never was a fault**, because the drop-in and the daemon agree, so both paths return
the same string. It is a reading, and the reading was wrong.

**Not verified:** that the value is present in the *app's* environment by direct
observation. `/proc/<pid>/environ` of the running shell is refused to an unrelated ssh
session under Yama `ptrace_scope`, and reading it needs `sudo` on the Pi. The claim
rests on the drop-in plus `manager.py:189` — source, not a live read — and is flagged
here rather than stated as measured.

### What this means for the closure

| | |
|---|---|
| Does `REACHY_CAMERA_MODE` change the shell's behaviour? | **No.** The shell hardcodes `CAM_WIDTH = 2304` / `CAM_HEIGHT = 1296` in its own GStreamer pipeline (`body/src/body/shell/camera.py:132-133`) and reads no mode from anywhere. |
| Does the shell read the key from the process environment? | **No, and now guarded.** File only, for reporting. |
| Is item 16 closed by retirement? | **Yes** — the process-environment read was `_camera_override.py`'s, and `_camera_override.py` goes with the old app. |
| Is the AST walk of `eca8169` the guard? | **No.** Two new tests are. |

**One thing deliberately left open, because it is a behaviour change and this task does
not publish one.** The shell's `/status` reports `old_app_camera` from the robot's `.env`
only, so `REACHY_CAMERA_MODE` reads as **absent** there while it is in fact
`R2304x1296at30fps` in the process every app inherits. The live shell's own config line
shows it: `'old_app_camera': {'RRROBOT_OWN_CAMERA': '1'}` (Pi journal,
2026-09-17 09:58:35 +0100 = **08:58:35Z**). That is *"nobody looked"* and *"looked and
found nothing"* collapsed into one reading — the shape B3's `gains` block exists to
avoid — in an instrument rather than in behaviour. **Recorded, not fixed**: reporting the
inherited value means reading `os.environ` for these keys, which is the very form the new
guard forbids, so it needs a second field with its own name rather than a one-line
change.

---

# Part D: the Pi-side list, closed item by item

Written 2026-09-17, from gx10-1 (UTC). Every live read below was taken between
**09:22:32Z and 09:32:15Z** against the running system: the shell is `body`
**0.6.0**, started **2026-09-17 09:58:35 +0100 = 08:58:35Z** (`uptime_s 1436.6` at
09:22:32Z); the brain started **09:01:57Z**; perception has been up since
**2026-09-16 06:05:10Z**. **The Pi runs BST**, so every journal line quoted from it
carries `+0100` and its UTC conversion.

## The list, and its count

**The canonical list is the handoff's**, `docs/HANDOFF-PLANNING-SESSION.md:3838`,
*"The Pi-side list (consolidated 2026-09-13 01:05Z), the inputs to Phase 5's thin
body app"*. It is **unambiguously sixteen**, numbered `(1)`…`(16)` in one paragraph
by the handoff's own hand, with `(12)` appearing twice — once as the original item
and once as *"(12, refined)"* — and no gaps. **The numbering below is that
paragraph's, unchanged.** Nothing was renumbered and nothing was invented.

**There is a seventeenth**, earned by this task and not yet on that list: the sound
card's gains, which this file raised twice today (*"The Pi-side item this earns"*
and *"The Pi-side item now has two instances"*). It is **not** numbered here,
because inventing a sixteenth-plus-one into a consolidated list is the thing the
brief warned against; it is written out below the table for planning to add.

## The rule this table is built on

**No row is closed by assertion.** Each closed row names the read: a store row with
its query, a header dump, a journal line with its host and offset, a `/status` field
with its value and the second it was read, or a `file:line`. Where I believe an item
is closed and cannot produce such a read, the row says **"believed closed, no read
found"** and names the read that would close it. Three verdicts only: **closed**,
**open**, **believed closed, no read found** — plus **re-read after 0.7.0** for the
rows whose closing read cannot be taken until the wheel that is built, committed and
**not installed** goes on.

## The sixteen

| # | the item, in the list's own words (abridged) | verdict | the read that shows it |
|---|---|---|---|
| **1** | the object look breaks inside the app between `core_tools.look("shelf")` and the body turning; `wide_attention.py` treats a LOOK as a person while `core_tools` runs the object path first | **believed closed, no read found** | The named mechanism is `wide_attention.py`'s and **goes with the old app**. The shell has one branch instead: `body/src/body/motion/consumer.py:219-250`, object → `look_yaw_with_hold`, person → the gaze slot. The decision is results 38 D.4 (`38:1021`), made against the real motion code. **No read shows the shell turning on a look**: `motion.look_at` reads `{as_target: 0, open_loop: 0}` live at 09:22:43Z, and `grep -rn open_loop bench/39 bench/40` returns **0 hits** — the counter has never been captured with a value. See below. |
| **2** | `chat.abort` carries no reason on any path, so every body abort is `body_abort` in the ledger | **CLOSED** | **The last `why=body_abort` row in the store is 2026-09-15T16:36:33.630Z**, and there are **205** of them from 2026-09-11T20:16:45.124Z. Since then **27** body aborts, every one carrying its reason: `why=barge_in, reason=barge_in, origin=body`, 2026-09-15T20:43:13.893Z → **2026-09-17T07:51:10.439Z**. Queries below. |
| **3** | the Pi's disposition of each final it receives is never reported, so "Hey Rich" could not be attributed | **CLOSED** | The shell has no dispositions left to report — *"the body submits every final and judges nothing"* (`body/src/body/shell/audio.py:2293-2311`) — and the two counters that prove it were read equal on the robot: `"finals": 4, "finals_submitted": 4` in the F.1 snapshot, `bench/39/gx10-1/partF1/01-window-reads.txt:118-119`, header stamp **2026-09-15T19:29:04.715Z** (gx10-1 UTC). |
| **4** | the Pi reopens its voice socket every 64 ms when the STT is down (47 reconnects in two bursts), with no backoff | **CLOSED** | **The body's own backoff ladder, read non-empty on the robot for the first time**: `audio_detail.voice` at 09:22:43Z reads `delays [0.25, 0.5, 1.0, 2.0]`, `backoff_s 2.0`, `attempts 5`, `connects 2`, `reconnects 1`, `last_error "connect: ConnectionRefusedError: [Errno 111] Connection refused"`. Floor 0.25 s (`body/src/body/frames.py:51-53`); 64 ms is unreachable by construction. The gateway half was exercised live in results 39 B.6 (`39:539`). |
| **5** | no frame timestamp on `latest.jpg` (ETag is a counter, `Date` is one second), so perception's latency cannot be split from the link's | **CLOSED** | Header dump from gx10-1 at **09:23:03Z**: `X-Frame-Ts: 2026-09-17T09:23:03.680Z`, `X-Frame-Ts-Mono: 319579.399648`, `X-Frame-Age-Ms: 126.449`, `X-Frame-Intake-Ms: 0.072`, `X-Frame-Interval-Ms: 34.106`, `X-Frame-Seq: 21924`, `X-Clock-Synced: 1`. The split that nests is results 38 F.4 (`38:1284`): `intake < 0: 0`, `dwell < 0: 0`. Perception consumes it (`perception/ingest_head.py:536,560`) and the live room row carries the result: `state.room_now` at 09:31:41.279Z, `last_frame_ts` + `frame_age_s`. |
| **6** | the head pans uncommanded and nothing can hold it, so no recorded sequence with a person is reproducible | **CLOSED** | results 38 D.2 (`38:1068`): the four `gaze.hold` properties as tests, the seen-to-fail reproducing **task 31 C.3's ruined take** exactly. Measured with a person on the robot in results 39 F.3 (`39:4066`), every fire line carrying `stable ≥ 5.0 s`, and re-argued frame by frame in this file's B2 item 1 (`40:1035`). Live at 09:22:43Z: `motion.gaze.body_follow {bound: true, hold_s: 5.0, anchor_deg 0.0}`. **One gap named, not papered over**: a brain-sent `gaze.hold` has never been counted on the robot — `motion.gaze.holds 0`, `hold_releases 0` at 09:22:43Z. |
| **7** | the pushed `gaze` and `head_pose` frames, the camera-motion compensation and the two-viewpoint forgetting that depend on head pose | **CLOSED, with one mechanism found today** | Body → brain, live: shell `pose_out {frames_emitted 13271, frames_sent 13235}`, last frame `{"type":"pose","yaw_deg":0.0,"pitch_deg":-5.0,"moving":false,"ts":"2026-09-17T09:22:43.338Z"}`; the brain counting the other end at 09:24:32Z, `body.telemetry.poses 12326` since 09:01:57Z. Perception → body, live: `stage_counters` in the `tick_summary` written 09:23:42.566Z — `gaze {targets_built 516058, targets_sent 516058, targets_dropped 0}`, `gaze.sink_detail {writes 517079, errors 0}`. Loop closed end to end in results 38 F.10 (`38:1392`). **The mechanism found today is below and is not a fault.** |
| **8** | the app writes no log at all, so none of the above can be traced from the Pi's side | **CLOSED** | `journalctl -t hexapod-body` answers on the Pi. Live shell surface at 09:22:43Z: `journal {identifier: "hexapod-body", socket: "/run/systemd/journal/socket", sent: 606, fell_back: 0, degraded: false}`. A line, quoted with its offset: `Sep 17 08:50:04 +0100` = **07:50:04Z**, `body.motion.manager: vector-motion: 217 poses committed in last 5s … head[roll=0.0° pitch=-7.6° yaw=-1.0°]`. results 37 (`37:303`) is where the requirement was stated — a hand-rolled datagram writer or nothing, because `manager.py` re-emits every child's stdout under the daemon's own identity. |
| **9** | `camera_look` in the contract is an example, not a frame | **CLOSED by decision** | `docs/contracts/body-protocol-v2.md:1389-1394`: `tool_call`'s only body consumer was the floppy-seek sound, which 5.1/6.6 move to the brain as `sfx` (4.12), so *"the v2 body has no `tool_call` consumer by design, not by accident"* and the proposal's sentence is honoured verbatim. Evidence row: results 37 (`37:120`), `grep -rn 'frames\.tool_call(' brain/src/` → **1**, a sound cue. `camera_look` appears once in the whole v2 contract and nowhere in `body/`, `brain/`, `perception/`. |
| **10** | direction of arrival for two-person speaker binding | **OPEN** — array half discharged, consumer half not built | Live at 09:22:43Z: `audio_detail.doa {present: true, reads: 14315, speech_reads: 1718, errors: 0}` — the array is read and working, discharging results 39 D.7's *undetermined from gx10-1*. **Nothing consumes the values.** And the field beside them still contradicts them: `absent_reason: "the array has not been probed yet"` next to `present: true` and 14,315 reads. **Home: the brain's two-person speaker binding (Phase 4 next-slice list) for the consumer; the `absent_reason` fix is a body change and rides a wheel.** |
| **11** | the old app's camera pipeline dies silently about every two days while the app reports running; Phase 5's app must report a dead pipeline as a fault | **CLOSED** | results 38 C.5 (`38:615-624`): a real pipeline failure produced **130 faults in 62 seconds**, both branches marked `stalled: true`, `camera: "fault"`, `state: "fault"`, and the last fault's words on `/status` — *"On the old app this failure mode has no surface at all"*. The threshold is **seen to fail** (`38:555`): the shipped one reports a stalled appsink at **3.5 s**; raised to 60 s the same test fails with *"the stall was never reported"*. Live healthy read at 09:22:43Z: `camera_pipeline {state: "ok", faults: 0, last_fault: null}`, `jpeg_sink 14.47 Hz`, `lores_sink 15.76 Hz`, `stalled false` on both. |
| **12** / **(12, refined)** | the app does not return on its own after a power cycle; the unit runs `--no-wake-up-on-start`, so a startup app fires only from a physical hook | **OPEN — Ryan's hand** | Everything this side can do is done and read back: `startup_app` = `body`, written and confirmed **2026-09-16T15:35:38.654Z** (Part B.3 above, including the 200 that accepted an unknown field and changed nothing), re-read **2026-09-17T09:03:39Z**. The blocker is `daemon_launcher.sh:41`'s `--no-wake-up-on-start`, read rather than assumed (B.3), and results 37 B.1.6 (`37:376-381`). The one-word sudo edit and its way back are written out in **Part B.4 and NOT run**. |
| **13** | the Pi has no RTC and a volatile journal, so every stamp between boot and the NTP jump is hours early and prior boots are unrecoverable | **OPEN — hardware, not this rewrite's; the mitigation is live** | The flag exists and reads true: shell `clock {wall_clock_synced: true, clock_steps: 0, last_step_s: null}` at 09:22:43Z, and `X-Clock-Synced: 1` on the camera header at 09:23:03Z, which is what gates `X-Frame-Ts` being emitted at all. First recorded in results 37 C.8 (`37:759`). **The volatile-journal half is live and was hit twice in this task**: the daemon's journal retains ~2 days, so `10.0.0.32`'s 35,490 requests (Part C.3) and `pid 925` (Part C.2) are both bounded by retention, not by absence. **Home: Ryan's hand** (an RTC is hardware). |
| **14** | `_handle_look` treats any `found: true` as one open-loop yaw with no lock; a `kind: person` answer must arm the selector instead | **OPEN by its flag — and the thing it was waiting for is built** | The brief expected this open, and it is; but the reason it was open has changed. **The Pi half exists**: `body/src/body/motion/consumer.py:231-238` sends a `kind: person` look to the gaze slot as a provisional target and **never** through `look_yaw_with_hold` — because `DirectedTurnVoice.GAZE_SUPPRESSION` is `0.0` (`voices.py:1499`; this row cited `:1502`, and results 38 D.12 records moving the citation 1499 -> 1502 before its own commit, so the line has moved and the number is worth re-reading rather than trusting -- CORRECTION 2026-10-01), so the obvious implementation would silence the very mechanism the answer depends on (results 38 D.4, `38:1021-1043`). **Both halves of the switch are still off**: `brain/src/brain/body/look.py:108` `LOOK_AT_PERSONS = False` (cited `:103` here), and `PERCEPTION_OBJECT_BEARING_PERSONS` is **absent** from `~/.config/hexapod/brain.env` (grepped for that key alone; exit 1), default false at `brain/console/perception_views.py:1151-1152`. **Home: a brain slice — a flag flip and one live judgement, not a Pi change.** |
| **15** | the daemon's app API answers unauthenticated on both of the Pi's addresses; Phase 5's body protocol must not leave the robot's app selection open to the LAN | **OPEN on the daemon (Ryan's hand) · the shell's own half: re-read after 0.7.0 · the wedge half closed** | **The exposure, measured 2026-09-17T09:30:07Z from gx10-1 with no token**: `http://10.0.0.43:8000/api/apps/current-app-status` → **200**, `http://10.0.0.43:8765/healthz` → **200**, `http://192.168.88.2:8765/healthz` → **200**. The nftables lines and their one-line way back are written out in Part C.3 and **NOT run** — `sudo` on the Pi is Ryan's, and the brief's own address list would have cut off 99.5 % of the daemon's traffic, which is Ryan's desktop app. **The wedge half is closed as a reading**: `docs/rules/pi-daemon.md` and Part C.2 — the app is already dead when the dangerous code runs, and the one lever an app has is **7.3× outside** its radius (73.12 magic-mm against 10.0). |
| **16** | the old app's `_camera_override` reads `REACHY_CAMERA_MODE` from `os.environ` nineteen lines before `main.py` loads the `.env`, defended only by a comment | **CLOSED by retirement — and the guard the brief cited is not the guard** | Part C.4 above. The task 38 AST walk (`eca8169`) filters on `key.startswith("BODY_")` and **passes the exact wrong form** when run verbatim over a `load` that reads `REACHY_CAMERA_MODE` from `os.environ` — citing it would have been a checker that reads a key the writer does not use. Two new tests guard it instead, with a seen-to-fail against the real file: `tests/body/test_shell_wayback_and_config.py`, **21 passed** (19 before). And the key **is** set on this robot — `/etc/systemd/system/reachy-mini-daemon.service.d/override.conf`, read 2026-09-17T09:03Z — which corrected `docs/rules/body-camera.md` section 11 rather than the code. |

## Item 2, closed: the queries, because the count is the claim

Both over the live store, read-only, ISO cutoffs:

    sqlite3 -readonly "file:$HOME/.local/share/hexapod/hexapod.db?mode=ro" \
      "SELECT MIN(ts), MAX(ts), COUNT(*) FROM ledger
        WHERE json_extract(json,'\$.why')='body_abort';"
      ->  2026-09-11T20:16:45.124Z | 2026-09-15T16:36:33.630Z | 205

    sqlite3 -readonly "…?mode=ro" \
      "SELECT json_extract(json,'\$.why'), json_extract(json,'\$.reason'),
              json_extract(json,'\$.origin'), COUNT(*), MIN(ts), MAX(ts)
         FROM ledger
        WHERE json_extract(json,'\$.event')='run_aborted'
          AND ts >= '2026-09-15T03:20:00Z' GROUP BY 1,2,3 ORDER BY 4 DESC;"

| `why` | `reason` | `origin` | n | first | last |
|---|---|---|---|---|---|
| `superseded` | `superseded-merge` | body | 154 | 2026-09-15T03:27:28.486Z | 2026-09-15T18:05:42.165Z |
| **`barge_in`** | **`barge_in`** | **body** | **27** | **2026-09-15T20:43:13.893Z** | **2026-09-17T07:51:10.439Z** |
| `body_abort` | `user` | body | 17 | 2026-09-15T07:46:43.391Z | 2026-09-15T16:36:33.630Z |
| `shutdown` | `shutdown` | engine | 2 | 2026-09-15T19:59:12.707Z | 2026-09-15T20:58:11.789Z |

`why=body_abort` is, verbatim, *"the body sent `chat.abort` and did not say which of
its reasons it was"* (`brain/turn/why.py:164-181`), and the contract's prediction was
that *"the count of those rows becomes a count of v1 bodies"*
(`body-protocol-v2.md:346-356`). **That is what the store shows.**

**And the seventeen `body_abort` rows that fall after the shell first ran are not
the shell's, by construction rather than by timing.** Their reason is `user`, and
`user` is not in the shell's closed set: `body/src/body/frames.py:63-70` defines
`ABORT_REASONS = ("barge_in", "superseded", "superseded_merge", "stale_ack",
"shutdown")` and `frames.chat_abort` **raises `ValueError`** on anything else
(`frames.py:201-212`). A v2 shell cannot emit that row. I did not have to date the
changeover to say so, which is the better argument; the dating merely agrees —
`body 0.4.0 starting` in the Pi journal at `2026-09-15 20:10:53 +0100` =
**19:10:53Z**, between the last `body_abort` and the first labelled barge.

## Item 1: what is missing is one counter, and the object it was aimed at is at -0.1°

**The model has been emitting object looks into the shell.** 32 turns carry a
`[LOOK:` tag in the last three days, the most recent an **object**:

    sqlite3 -readonly "…?mode=ro" \
      "SELECT ts, substr(text, instr(text,'[LOOK:'), 40) FROM turns
        WHERE text LIKE '%[LOOK:%'
          AND ts >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-3 days')
        ORDER BY ts DESC LIMIT 12;"

      2026-09-17T07:52:12.492Z | [LOOK:desk] I'm just here.
      2026-09-17T07:21:12.648Z | [LOOK:ryan] I've been listening to how q…
      2026-09-17T02:15:45.713Z | [LOOK:450ed9] Hey — I don't have your fa…

**`[LOOK:desk]` at 07:52:12.492Z is the closing read, and it was thrown away by a
restart 66 minutes later.** `motion.look_at.open_loop` is the only instrument —
`_on_look_at` writes no log line (`consumer.py:219-250`) — and the shell restarted at
08:58:35Z, so the counter reads 0 today. `grep -rn open_loop bench/39 bench/40` → **0
hits**: it has never been captured with a value, because F.1's window ran with motion
**off** by design (`39:1058`).

**And the turn would have been invisible even with a camera on it.** `desk` sits at
`bearing_deg -0.1` in the live room row (`state.room_now`, 09:31:41.279Z), so a
correct open-loop look at it commands a tenth of a degree. **The counter is not a
convenience here; it is the whole instrument.**

**The read that closes item 1**, and it costs one turn: with motion on, any
`[LOOK:<object>]` at a bearing worth seeing, then `/status` showing
`motion.look_at.open_loop` **0 → 1** across the window, with the Pi journal's
`vector-motion` head yaw beside it. **Home: the shell's next window** — not a slice's
worth of work, one read somebody has to remember to take.

## Item 7: a mechanism found today — the brain's restart deletes perception's gaze document

Not a fault in effect, and recorded because the instrument it damages is the one
anybody would reach for.

At **09:25:19Z** `/run/user/1000/hexapod/` held `faces.json` and `store.sock` and
**no `gaze.json`** — while perception's own sink counted **517,079 writes, 0
errors**, and the running perception process really does carry
`PERCEPTION_GAZE_PATH=/run/user/1000/hexapod/gaze.json` (read from
`/proc/<pid>/environ`). The brain's relay agreed from the other side: `polls 38880 /
absent 38880 / pushed 0`, `last_refusal "absent"`, at 09:24:32Z.

    systemctl --user show brain      -p RuntimeDirectory -p RuntimeDirectoryPreserve
      ->  RuntimeDirectory=hexapod      RuntimeDirectoryPreserve=no
    systemctl --user show perception -p RuntimeDirectory
      ->  RuntimeDirectory=            (empty)

**`brain.service` owns that directory and systemd deletes it on every stop.** The
brain restarted at **09:01:57Z**; perception has been running since 2026-09-16
06:05:10Z and never noticed. `faces.json` came back within a tick because perception
writes it unconditionally; `gaze.json` did not, because `perception/gaze.py:747`
returns `None` when nobody is present, and the room has read `n_present 0` since
`last_present_ts 2026-09-17T08:54:05.139Z`.

**Why it is not a fault**: `GazeDocument._write` does `target.parent.mkdir(parents=
True, exist_ok=True)`, so the first target after a brain restart recreates both the
directory and the document. The path self-heals.

**Why it is worth writing down anyway**: the relay's `absent` counter now means three
different things — *not armed*, *nobody to look at*, and *the brain deleted the file
out from under the writer* — and only the third is surprising. That is the
"nobody looked" / "looked and found nothing" collapse this file has already named
twice today, in a third place. **Not fixed here** (it is a unit-file question and a
counter shape, neither of which this task publishes); recorded for the next
perception or brain slice.

**What I did NOT verify**: that `gaze.json` reappears when a person does. Nobody has
been in the room since 08:54:05Z and I will not arrange one. The read that settles it
is one person in frame plus `ls` on the path and the relay's `pushed` counter moving
off zero.

## The rows that must be re-read after 0.7.0

`body` **0.7.0** is built and committed (`0873892`) and **not installed**; the robot
runs 0.6.0 and the install is in front of Ryan. These rows are **not closed now and
not left blank** — each names the read that will close it. I checked the 0.7.0 diff
for any other row in the same position and found none: the commit touches
`config.py`, `httpapi.py`, `app.py`, the new `mixer.py`, and a brain half that is
already published separately.

| row | what 0.7.0 changes | the read that closes it, after the redeploy |
|---|---|---|
| **item 15, the shell's own half** | `http_host "0.0.0.0"` becomes `http_hosts ("127.0.0.1", "192.168.88.2")`; a wildcard is refused with the default kept and the reason on `/status` (`config.py:226-230, 584-589`) | From gx10-1, no token: `curl -o /dev/null -w '%{http_code}' --max-time 5 http://10.0.0.43:8765/healthz` → **000**, and `http://192.168.88.2:8765/healthz` → **200**. Then `/status` `http.hosts == ["127.0.0.1", "192.168.88.2"]` with `http.bind_errors` **empty** and `config.http_hosts_fault` **null**. Today, 09:30:07Z, the first of those reads **200**. |
| **the gain floors** (the seventeenth item, below) | the shell reads **both** card controls at start and raises only below a floor, reporting what it found (`mixer.py`, `/status` `gain`) | `/status` `gain` carrying both controls with their **dB**, the capture control at or above the floor, and `amixer -c 0 cget numid=10` on the Pi (read-only, second witness) agreeing with it. **The raise has never run against this card** — recorded untested in the B3 section above and still untested. |
| **item 15's teardown half** | **nothing.** The 0.7.0 diff does not touch the teardown | Said here so the next reader does not wait for it: `TEARDOWN_BUDGET_S = 10.0` against the daemon's 20 is unchanged, and Part C.2's conclusion — that no app is inside the dangerous window at all — does not depend on the wheel. |

## The seventeenth item, for planning to number

**Nothing of ours reads or reports the sound card's mixer gains at start.** Two
instances on one card in one week, both found by a person rather than by an
instrument: the **capture** control at the bottom of its range cost six hours of a
robot that answered only when shouted at (dated and attributed above), and the
**playback** control sat 13 dB down for two days. 0.7.0 is the fix and it is not
installed. **This is task 40's own item and it belongs on the Pi-side list as (17),
added 2026-09-17** — written here rather than inserted into the handoff's paragraph,
because renumbering a consolidated list from a results file is how a list stops being
canonical.

## What I could not verify, said plainly

* **Item 1's live read** — the counter that would close it was reset by a restart
  before anyone read it. Named above; not taken.
* **Item 6's `gaze.hold` on the robot** — `holds 0` / `hold_releases 0` live. The
  hold's four properties are tests and the body-follow hold is measured with a
  person; a brain-sent `gaze.hold` frame has never been counted on hardware.
* **Item 3's counters today** — `finals 0 / finals_submitted 0` at 09:22:43Z, because
  Ryan muted the robot from the console at **2026-09-17T07:53:54.786Z** (`console` /
  `robot_action` / `remote 10.0.0.32`) and `mic.muted` has been true for the shell's
  whole life this boot (`dropped_muted 45139`, `blocks_in 45139`, `bytes_sent 0`).
  The closing read is the one from 2026-09-15; today's cannot be taken and should not
  be arranged.
* **Whether `gaze.json` returns with a person** — above.
* **Item 16's value in the app's own environment** — unchanged from Part C.4:
  `/proc/<pid>/environ` of the shell is refused across ssh sessions under Yama, and
  reading it needs `sudo`. The claim rests on the drop-in plus `manager.py:189`.
* **Item 15's network half** — nothing was run: not the nftables rule, not the way
  back, not `nft list ruleset`. And *"nothing is in force today"* remains an
  inference from `lsmod` and a disabled unit, not a measurement.
* **The daemon's journal retains about two days.** Every count taken from it in this
  task — the client-address table, the pid history — is bounded by that and not by
  absence.

## Part E.1: the Phase 5 gate, the four items, with the number

`REWRITE-PLAN.md:1337-1339` states the gate in one sentence: *"Gate: motion tests
pass, a scripted conversation with barge-in matches the recorded one, tracking feels
no worse than today, and the old app can still be started as a fallback. Target 4k
lines."* Four items. **"Target 4k lines" is not a fifth gate item** — it is a target
with Ryan's judgement attached, and it is E.2's.

Each row below carries the results section that meets it and **the number**, not a
claim that it is met.

| # | the item, as the plan writes it | the results section | the number |
|---|---|---|---|
| 1 | *"motion tests pass"* | **results 38 D.1.5**, with D.1.6 beside it | **160 of 163 passed unchanged on the first run** after the lift from `RRRobot@487a4db`. The other three were **already red against the unlifted source** — `test_manager_constructs_with_default_voices` asserts 6 voices where `_always_on` holds 9; `test_breathing_voice_oscillates_head_tz_and_antennas` samples a phase-integrated voice as `sin(2πft)`; `test_tick_calls_set_target` asserts antennas exactly `0.0` against breathing's `3.17e-05` sway — **each reproduced to the last digit against the original modules before a character was changed**. Four lifted modules (`bus.py`, `channels.py`, `integrator.py`, `emotion.py`) changed by **0 lines**. D.1.6 added **14 conformance tests** for `motion_detail`. Live witness at **2026-09-17T09:24:34Z**: `poses_committed 66,884`, `sends_attempted 66,884`, `sends_acknowledged 66,884`, `faults 0`, `tick_hz 46.97`, `send_hz 42.98`, `max_send_ms 8.1`, `slow_sends 5`, `rt SCHED_RR 40` |
| 2 | *"a scripted conversation with barge-in matches the recorded one"* | **results 39 F.2, and no other read stands in for it** | Ran live **2026-09-15T21:49:03.129Z → 21:50:52.882Z**. The gate's own four sub-readings: turns match — **3 asks, 3 replies, 1 barge**; the barge cancels **and clears** — `barge_fired true`, `barge_audible_source playback`, `barge_position_source device`, `barge_gate onset_during_playback`, heard `"Stop"` on a **one-word partial 766.2 ms before the abort**, `speaking_audio_ms 11,240` against `speaking_elapsed_ms 8,921` (**2,319 ms sent and not yet heard**), `unspoken_chars 90`, `speech_outcome cut`, and the next reply **`spoken` on the same socket `d92d8569`**, `hold_s 0.517`, **17,920 ms**; echo never fires — **zero `speech_dropped` rows** across **13.2 s** of the robot counting to twenty into its own live microphone (the query is in F.2); first-clause floor held — `first_clause_spoken_chars` **12 / 67 / 47**, none below the floor. Part 1's reply **37,640 ms**, terminal `audio_end` 21:49:39.987Z, gate trace `presence:present rest:awake floor:solo` |
| 3 | *"tracking feels no worse than today"* | **results 38 F.25** (window 5), with F.26 and its dated correction | Ryan's own words, after the app was verified four ways: **"right now it is perfectly acceptable, and slightly better than the old app."** The number beside the judgement, from F.26: measured target rate **7.98 Hz** (window 4: 7.30 Hz), **n=296** paired completions, **106 reversals (36 %)**, median \|delta\| **0.92°**, and **`head_gain == 1.0` on every one of them** — the edge boost was never applied, so the boost cannot be the mechanism. Corrected 2026-09-16 by the section's own author: at the window's stated bounds the sample is **n=325, 119 reversals (36.8 %), median 0.94°**; **the original numbers stand, their derivation does not** |
| 4 | *"the old app can still be started as a fallback"* | **results 40 Part B.5** | Proved **once, in both directions**, 2026-09-17: shell stopped **07:37:46.524Z**, `rrrobot` **running 07:38:07.735Z**, its camera **200 at 07:38:34.407Z** (**~32 s** from running to serving), a person seen — `room_now camera ok, people=1, names=["Ryan"]` — **07:38:51.219Z**; stopped **07:38:58.958Z**, `body` **running 07:39:19.879Z**, camera **200 at 07:39:23.902Z** (**4–8 s**), `0.6.0` pid 377136 with camera/audio/motion all true and `run: None`. **1 min 37 s** end to end, the robot without an app for two windows of about **16 s** and **8 s**, and **neither stop wedged the daemon** |

**Three things this table is careful about.**

**The conversation gate is results 39 F.2 and nothing else.** Since the shell became
the running app the store has recorded **59 `speech_dropped` rows, all 59 with
`why: barge`**, and **24 `run_aborted` rows with `reason: barge_in`** —

    sqlite3 -readonly "file:$HOME/.local/share/hexapod/hexapod.db?mode=ro" \
      "select count(*) from ledger where json_extract(json,'\$.event')='speech_dropped'
         and ts>='2026-09-15T22:00:00Z';"                                    -- 59

— and **none of that is the gate**. A count of barges in ordinary use is not a
scripted conversation compared against a recording; it does not test the turn shape,
the first-clause floor, or the echo silence. The gate item asks for a *match*, and
F.2 is the only read that took one.

**Item 1's number is from the lift, not from today's suite.** The current suite is
**756 tests across 30 files in `tests/body`** (E.2's count) and it is a much larger
thing than the 163 motion tests the gate item names; it is context, not the gate.

**Item 3 is a judgement and is recorded as one.** The number beside it is what the
instrument read while he was judging; it does not make the judgement, and F.26's
correction is quoted rather than hidden because a reader re-running that section
over the window's stated bounds gets a different sample.

---

## Part E.3: the untested-rules list for the shell, re-read row by row

Results 39's close (`f9ce32d`) carries this list as **22 rows** in its section 2,
each with what would exercise it. **This is that list, in its original order and
numbering, with what this slice did or did not do to each.** No row is merged, none
is invented, none is dropped.

### Four instrument warnings, so the numbers below are read correctly

1. **The brain restarted at 2026-09-17T09:01:57Z** (`systemctl --user show
   brain.service -p ActiveEnterTimestamp --value`, read 09:31:27Z). Every counter
   under `/health`'s `body` key — `sfx.*`, `gesture.*`, `telemetry.touches` — is
   therefore **thirty minutes old** and is evidence about the last half hour and
   nothing else. Where a row needed a longer window I used the store's **ledger**,
   which survives restarts, and the query is beside the count.
2. **The shell restarted at 2026-09-17T08:58:36Z** (`uptime_s 1953.7` at
   09:31:09.329Z). Every `/status` counter is that young. `orphans_cleared: 0` in
   particular is **not** evidence that no orphan has ever been cleared — row 5.
3. **The Pi runs BST (+0100)**; `date` on the Pi in the same call read
   `2026-09-17T10:26:11+0100`. Every journal stamp below is **converted**, not
   merely labelled: `Sep 17 08:45:20 +0100` is **07:45:20Z**. The Pi journal for
   `hexapod-body` retains back to `2026-09-15T20:10:53+01:00` = **2026-09-15T19:10:53Z**;
   anything earlier is out of retention, which is not the same as absent.
4. Every ledger cutoff is an **ISO literal**, never `datetime('now', …)`.

### The 22 rows

| # | the row, as results 39 wrote it | what this slice did to it |
|---|---|---|
| **1** | **the shell's `mute` — the whole privacy fix** (F.1 steps 15 and 16 never ran; `dropped_muted 0`, counter-case measured on the old app and the case never) | **CLOSED, both edges, and then again.** results 40 "E.3 row 1 closed": the hold **2026-09-16T04:35:22.656Z → 17:54:34.762Z** (13 h 19 m) read `muted true`, `bytes_sent 0`, `dropped_muted 1,924 → 198,698`, and the gateway socket `c20e154d` **`bytes 0`, `rate_bps 0.0`, `quiet true`** — a different process on a different host counting independently. The release, read **58.6 s** later: `bytes_sent` **1,878,016** on the shell and **1,878,016** at the gateway, **byte-exact across two hosts**, `rate_bps 31,919.3`, and `dropped_muted` **frozen** at 198,698. A **second, unarranged instance** is live now: muted from the console at **2026-09-17T07:53:54.786Z** (ledger `robot_action` / `mute` / `source: console`); at **09:31:09.329Z** the shell reads `blocks_in 60,949`, `dropped_muted 60,949`, `bytes_sent 0`, `send_failures 0`, and the gateway socket `834d5a08` (armed 09:01:59.454Z) reads `bytes 0`, `silent_s 1,749.9`, `quiet true`. **F.1 steps 15 and 16 are both covered. Step 17 is not this row's and is not covered here — it is row 2** |
| **2** | **the `volume` frame end to end** (F.1 step 17 never ran; `gain.changes 0`, `level 100`, `factor 1.0` for the life of the shell — "console slider → route → frame → wire → `apply` → speaker has never run") | **THE PREMISE IS STALE. The frame half has run on the robot; the speaker half has not.** At **09:31:09.329Z**: `gain.changes` **1**, `level` **80**, `factor` **0.8** — not 0, 100 and 1.0. The store carries **ten** `robot_action` / `volume` rows since 2026-09-15T22:00Z, the last at **2026-09-17T07:45:20.107Z** at `level 80`; and the Pi journal carries **`body.audio: speaker level 100 -> 80`** at `Sep 17 08:45:20 +0100` = **07:45:20Z** on pid **377136**, matching the console row to the second. That is the live slider drag landing on the running shell: **console slider → console route → `volume` frame → wire → `frames.apply` → `BodyState.volume` → `Gain.set_level`, exercised in production.** (The same line repeats at `09:58:38 +0100` = **08:58:38Z** on pid 462714 — the current process taking the level from the brain's state at hello, which is the reconnect path, not a drag.) **What has NOT run is the audible half**: `speaker.samples_written` is **0** on this process, so no reply has been scaled at 0.8 and no amplitude has been measured. `apply()` at a non-unity factor and "the next buffer's amplitude changes" remain unproved. **Half-closed, and the closed half is the half a fixture could never reach.** What closes the rest: one reply played at a level other than 100 with the amplitude read |
| **3** | the **double tap** end to end — `gesture.py`, `mute.py`, `MuteSwitch.for_hub` | **UNTESTED, unchanged.** `body.gesture` at 09:31:09.329Z reads `detected 0, fired 0, toggles 0, errors 0` — but on a brain 29 minutes old, so that read proves nothing. The durable instrument does: **zero touch or gesture rows in the ledger since 2026-09-15T22:00:00Z** (the two `%touch%` hits are the word "touched" inside curated `episode` rows), and **every** `robot_action` mute/unmute row in that span carries `"source": "console"`. No double tap has reached the brain |
| **4** | `TOUCH_WARMUP_S = 10.0` | **UNTESTED, unchanged.** Same read, same reason: `suppressed.warmup 0`, and nothing has bumped the head at all, inside ten seconds of a start or outside it |
| **5** | **0.5.1's orphan-run clearing**, both paths — the reconnect `_cancel_run` and `UNSTARTED_RUN_DEADLINE_S = 15.0` ("the quiet gate … is precisely what prevents a run being in flight at a restart") | **SPLIT, AND THE ROW AND THE BRIEF ARE BOTH STALE ON ONE HALF.** **The 15 s bound has fired in production twice.** (a) 2026-09-16, already in results 40: `orphans_cleared: 1`, `why: "no audio within the unstarted bound"`. (b) **Again today**, Pi journal `2026-09-17T08:53:32+01:00` = **07:53:32Z**, pid 377136: *"run `rfbe2f7029fe5` has been attached for 15.0s with no audio.start and no audio at all (bound 15s); treating it as gone so the next reply can attach."* Cross-host confirmation from the brain's own ledger: `tool_loop` for **`rfbe2f7029fe5`** at **07:53:23.578Z** (`iterations 0, calls 0`) and **no `tts_trace` row for that run at all** — the brain opened a run, no audio ever came, and the body's own bound released it 15 s after attach. That is exactly the shape the constant exists for. **The brief's stated reason for keeping this row untested is not the reason**: "the quiet gate keeps it from ever firing at a publish" is true and beside the point — it did not fire at a publish, it fired inside Ryan's own conversation. The gate forecloses one cause, not the rule's exercise. `orphans_cleared` reads **0** now only because the process that counted it was replaced at 08:58:36Z. **The reconnect path is still untested**: no *"the brain link reconnected … while run … was in flight"* line anywhere in the Pi journal's full retention, and the one reconnect since (the brain's 09:01:57Z restart) found the shell holding `run: null` |
| **6** | the **`ack` chirp's two suppressions** — `reply_was_audible`, and `CLOBBER_ABORT_REASONS` ("no TTS failure and no clobber has occurred since it landed") | **THE TRIGGER HAS FIRED REPEATEDLY; THE OUTCOME IS NOT READABLE.** "No clobber has occurred" is stale: **59 `speech_dropped` rows, all with `why: barge`**, and **24 `run_aborted` rows with `reason: "barge_in"`**, since 2026-09-15T22:00:00Z — and `barge_in` is the **first member of `CLOBBER_ABORT_REASONS`** (`brain/src/brain/body/sfx.py:223`). So the suppression's input has arrived dozens of times. **What I cannot read is whether the next ack went silent**: `ack_sent 0`, `ack_suppressed_speaking 0`, `ack_suppressed_clobbered 0` at 09:31:09.329Z, on a brain that started at **09:01:57Z**. Those are half-hour counters, not the slice's. **Not closed — and not for the reason results 39 gave.** What closes it: those three counters read at a stamp with a barge behind them **in the same brain process** |
| **7** | `_tts_failed` per-reply, and the `_driven_unavailable` split | **UNTESTED, unchanged.** **Zero** ledger rows matching `tts_failed` or `driven_unavailable` since 2026-09-15T22:00:00Z, and the twelve `tts_trace` rows between **07:51:10.437Z** and **07:54:03.718Z** today all carry chunks (2 to 45) with `truncated: false` — the backend was working. The two journal lines *"no TTS audio for 10s; ending the run"* at **07:52:06Z** and **07:52:48Z** are the run-level `END_IDLE_GRACE_S` backstop, **not** a backend failure, and they do not touch this row (they do exercise a bound that is not on this list, which is worth someone's note) |
| **8** | the playback-keyed gates' **`latency` position source** | **UNTESTED, and the read differs from results 39's in a way that is not a regression.** At 09:31:09.329Z: `position_source` **`"unread"`**, `position_device_reads` **60,948**, `position_fallbacks` **0**. Results 39 read `device` on every read. `DevicePosition.source` starts at `"unread"` and is written only when a position is actually computed (`audio.py:1180-1188`), and nothing has played on this process. **`latency` and `buffer` are still unreached code on this hardware**, and `position_fallbacks` has never been anything but 0 |
| **9** | `echo_position` and `echo_refuted_by_position` | **UNTESTED — and the row is now stronger than results 39 could make it.** The string `echo_position` has **never appeared in the ledger at all** (`select count(*) … where json like '%echo_position%'` → **0**, over the whole table, no cutoff). And every one of the **59** barge rows since 2026-09-15T22:00:00Z reads **`barge_echo: no_text_match`**. So it is not that the position-first path had no opportunity: **59 opportunities all took the text branch.** What would exercise it is unchanged — a partial whose text matches what is being spoken |
| **10** | `HALLUCINATION_TIERS`, carried **off** | **Unchanged, and still not merely untested**: the cascade is fully inert under cortex and three of four tiers need per-word logprobs and word timestamps `NeMo-Speech` does not emit. Nothing in this slice touched it. It closes by re-derivation against a different STT, not by being switched on |
| **11** | the **crowd / name gate** (`faces >= 2 and not wake_name_heard`) | **UNTESTED, unchanged.** `wake_name_heard` has **never** appeared in the ledger; the ten rows matching `"faces"` since 2026-09-15T22:00:00Z are `speaker_bound` and `tick_started` rows — a **different consumer** of the same word. The room count still does not reach the gateway's barge input. Phase 4/6 work, explicitly not this slice's |
| **12** | `TTS_SPEAKER_PREFILL_MS` (80 ms) and `SPEAKER_HIGH_WATER_S` (3.0 s) | **UNTESTED, unchanged.** The constants are on the surface and correct — at 09:31:09.329Z `prefill_samples` **1280** (= 80.0 ms at 16 kHz) and `high_water_samples` **48000** (= 3.00 s) — with `underruns 0`, `clears 0`, `samples_written 0`: nothing has been played against them on this process. **Results 39 F.1's `underruns 1` on one reply is still the only datum**, and nothing has been measured at or either side of 80 ms. `gates.CARRIED` still carries both at `exercised=False`, correctly |
| **13** | `THINKING_SUPPRESSED_WHILE_TTS` | **UNTESTED and unreadable today.** `body.sfx` at 09:31:09.329Z: `filler_sent 0`, `filler_stopped 0`, `cancelled_before_sound 0`, `waiting 0` — on a brain 29 minutes old, so a zero that means nothing. `exercised=False` in `gates.CARRIED` at HEAD. Nothing in this slice arranged a second turn admitted while the robot was still speaking |
| **14** | the **teardown's abandonment path**, and the `os._exit(0)` behind it | **UNTESTED, and results 39's sentence is confirmed rather than overturned.** The **only** abandonment in the Pi journal's whole retention is `2026-09-15T23:47:31+01:00` = **2026-09-15T22:47:31Z**, pid 2465844: *"start assert start_pose: OVERRAN its 4.00s bound and was ABANDONED on thread body-teardown-start_pose; the stop carries on without it"* — which is **0.5.0's start step**, exactly the different code path results 39 named. This slice took two stops (**07:37:46.524Z**, B.5; **08:56:17Z**, the 0.7.0 window) and neither had a hung step. B.3's honest limit stands: a thread in uninterruptible kernel sleep cannot be abandoned at all |
| **15** | 0.5.1's `after_abandonment` list | **UNTESTED, correctly `[]`.** `[]` on all six starts visible in the journal (`2026-09-16 00:05:37 / 02:05:14 / 05:19:25 / 17:08:35 +0100`; `2026-09-17 08:39:22 / 09:58:38 +0100`) and on the live read at 09:31:09.329Z, beside `step: {bound_s 4.0, elapsed_s 2.012, outcome "ok"}`. Same event as row 14 |
| **16** | the store's `LineTooLong` **reply** path, and `refused` / `oversize` | **UNTESTED, unchanged.** `store_server` at 09:31:09.329Z: `max_line 8,388,608`, **`refused 0`, `oversize 0`**, `clients 1`. The 8 MiB bound has not been approached. The `objects` fold that will eventually produce the line is out of this slice's scope by the brief's own "Out of scope" |
| **17** | `classify_error` and the two-member `FATAL_ERROR_CODES` | **UNTESTED, unchanged.** `voice.errors_total 0`, `errors_by_code {}` at 09:31:09.329Z. **One thing worth stating so it is not misread**: `voice.last_error` shows `connect: ConnectionRefusedError: [Errno 111] Connection refused` with `refusals 3` — that is a **connect** failure at start-up, not an `error` **frame** on the duplex socket, so it never reaches `classify_error`. No `error` frame has arrived from the gateway in any window |
| **18** | the `sfx` **tool chirp**, and the console's `beep` action (`tool_sent: 0`; "no tool call has run while the shell was the app") | **THE TOOL HALF'S PREMISE IS REFUTED; THE BEEP HALF STANDS; AND THE AUDIBLE HALF IS FLAGGED, NOT ASSERTED.** **Eight tool-calling turns** have run since the shell became the app — `tool_loop` rows with `calls > 0`, 2026-09-16T04:26:59.950Z through **2026-09-17T07:53:59.594Z** — and the Pi journal shows a **`tool` sfx frame reaching the body** two seconds earlier, at `08:53:57 +0100` = **07:53:57Z**. So "no tool call has run" is wrong. **What I could not establish is whether the chirp was audible**: that journal line is `body.motion.consumer` saying *"accepted and not played: audio is slice 3 (contract 4.12)"*, which is the **motion leg's deliberate no-op**; the audio leg (`AudioService._on_sfx`, which increments `sfx_played` and writes the clip) logs nothing when it succeeds, and `sfx.played 0` on the current process says only that nothing has played since 08:58:38Z. **The console `beep` is clean and untested**: the ledger holds **no** `robot_action` row with `action: "beep"` at any time — the only actions ever recorded are `mute` (3), `unmute` (4), `volume` (10). One press still closes it |
| **19** | the eyes driven by the **`emotion` frame** | **UNTESTED, unchanged.** `eyes.counts.emotion 0`, `unknown_emotion 0`, `last_emotion null`; `motion.emotion` `applied 0 / cleared 0 / last_tag null / unknown_tag 0`; and **zero ledger rows carrying an `"emotion"` key** since 2026-09-15T22:00:00Z. The eyes have been lit from the controller's own queued wake throughout (`counts.wake 1`, `rest 2`). `set_on_emotion` still has a writer and no sender |
| **20** | the big-endian byteswaps; `load_sounddevice` past its first `except`; whether the 256 ms dmix patch is still on `/etc/asound.conf` | **THE THIRD IS CLOSED — AND THE CITATION IT RESTED ON WAS WRONG.** results 40's "E.3 carried forward": **`/etc/asound.conf` does not exist on the robot**. The configuration is `/home/pollen/.asoundrc`, and **the number is right**: `reachymini_audio_sink` (dmix) and `reachymini_audio_src` (dsnoop) both `period_size 1024`, `buffer_size 4096`, `rate 16000` → 4096 ÷ 16000 = **256.0 ms exactly**, period 64 ms. So the inherited figure every buffer argument in results 39 Part D rests on is **confirmed**, and **its citation named a path that has never existed on this robot** — had the number been wrong, the citation could never have caught it. The live read agrees the shell names those two devices and not `default` (`mic_device reachymini_audio_src`, `speaker_device reachymini_audio_sink`, 09:31:09.329Z). **The other two thirds stay untested**: the big-endian byteswaps (no big-endian host is coming) and `load_sounddevice` past its first `except` |
| **21** | **DoA on `sensors`** (the array discharged; what is untested is that the values go anywhere) | **RECORDED AS READ-AND-UNUSED, WITH THE CONSUMER NAMED — which is the disposition the row asked for, not an exercise.** The array is healthy and growing: at 09:31:09.329Z `present true`, **`reads 19,329`**, **`speech_reads 2,382`**, `errors 0`, `last_error null` (results 39 F.1's 10,777 / 581 / 0, later). **Nothing consumes the values**: no field of any frame the body sends carries a direction, and the named consumer — **the brain's two-person speaker binding** — is a later **brain** slice, not this one. So: present, read, unwired, with the consumer named and the wiring deliberately not done. **One cosmetic fault found while reading it**: `doa.absent_reason` still reads `"the array has not been probed yet"` beside `present: true` — a reason field left over from before the probe succeeded, the same reader-with-no-writer family this project keeps finding. Filed, not fixed |
| **22** | `gates.CARRIED`'s own `exercised` flags | **UNTESTED, and the staleness results 39 named is still in the tree.** Read at HEAD (`brain/src/brain/gateway_voice/gates.py:610-658`): `THINKING_DELAY_S` is still `exercised=False` although it was exercised in production on 2026-09-15 at 22:55Z, and `ACK_CHIRP_GATE` is still `False` although the chirp shipped. **No test that fails when a flag disagrees with a counter has been added.** The flags are still hand-maintained and still wrong |

### DATED CORRECTIONS TO THE 22-ROW TABLE, 2026-09-25 (task 111 A.1)

**Additive. Every row above stays as it was written on 2026-09-17**; these four
say what is true now and how it was established. The reason they are here rather
than in the rows: a results file is a claim about a live system and the system
changed under it (CLAUDE.md), and three of these four read as SETTLED to anyone
who reads the table alone. Every citation below was checked at HEAD `39458ba3`
on 2026-09-25; the store reads are read-only counts (`file:...?mode=ro`,
`uri=True`), keys selected by name, no row text read.

**Row 14, the teardown — "results 39's sentence is confirmed" is contradicted by
a LATER SECTION OF THIS SAME FILE.** "AND 0.7.0's TEARDOWN DID NOT FINISH"
(`40:2663`) records a teardown that printed steps **1/11 to 4/11** and then
nothing: no steps 5 to 11, no summary line, the last line written fourteen
seconds in and **four seconds past `TEARDOWN_BUDGET_S = 10.0`** — and **no
abandonment line either**, which is what row 14 was about. So the table's
"confirmed" is confirmed only of the 0.6.0 `stop-current-app` sample, and a
reader of the table alone takes the teardown as healthy. The code is unchanged
since (`git log --since=2026-09-17 -- body/src/body/shell/teardown.py
body/src/body/main.py` is empty; `body/src/body/main.py:58-97`). **Production
status today is UNKNOWN**, not untested: there is **no teardown sink** — zero
ledger events matching `%teardown%` over the whole table — and the Pi journal is
volatile and retains only from 2026-09-23T08:10Z. Row 15 (`after_abandonment`)
is the same event and the same unreadability. Task 111 B.2 takes it, and the
item it must deliver is the SINK, not another window.

**Row 18, the `sfx` tool chirp and the console `beep` — the tool half's headline
reads as the chirp working, and it was not working.** "THE TOOL HALF'S PREMISE
IS REFUTED" was right that tool-calling turns had run; the cue still could not
be heard. Task 73 found it **deterministically deleted** by the `audio.start`
filler flush before it ever reached the speaker, fixed it, and Ryan confirmed by
ear; results 77 Part A then replaced the synthesised bank with a real recording.
The durable instrument is there now: **41** `body.sfx` rows with `bank='tool'`,
2026-09-23T11:17:24.714Z → 2026-09-25T16:46:23.292Z (393 `body.sfx` rows in
all). **The beep half is still OPEN and is stronger than the row could say**: the
`robot_action` census is `mute` **83**, `unmute` **81**, `volume` **21** —
**no `beep` row has ever been written**, `SELECT COUNT(*) ... WHERE
json_extract(json,'$.action')='beep'` → **0** over the whole table. One console
press closes it.

**Row 19, the eyes driven by the `emotion` frame — CLOSED, by Part F of this file,
about eleven hours after this table said UNTESTED, and never struck from it.**
`40:3049-3057`: "The body received it, and the eyes moved" — `motion.emotion
applied 3`, `eyes counts.emotion 4`, `last_emotion "affectionate"` on both
surfaces at 2026-09-17T20:21Z. Durable since: **536** `body.emotion` ledger rows,
2026-09-17T20:15:58.776Z → 2026-09-25T18:19:07.601Z. A file that answers its own
table and does not go back to it is the same fault as a stale citation, in one
document.

**Row 20 — SPLIT: the third is SUPERSEDED, the first is still open, the second is
part-stale.** (a) **The 256 ms figure**: corrected to **64 ms** by body 0.8.3 on
2026-09-24; the full correction is at the head of this section ("DATED
CORRECTION, 2026-09-25" under "E.3 carried forward"), and the short of it is that
`~/.asoundrc`'s 4096-frame ring is as this file read it while the app's own
PortAudio reading is one **period**, `output_latency_s = 0.064`
(`body/src/body/shell/audio.py:67-80` and `:717-739`, `9a6ba7d0`). **"THE THIRD
IS CLOSED" is true of the config read and not of the question**: HEAD's docstring
still records rules 19.7 as unresolved. (b) **The big-endian byteswaps are still
unexercised** and structurally so — this host and the Pi are both little-endian;
the sites are `body/src/body/shell/sfx.py:246, 444` and
`body/src/body/shell/audio.py:844, 1840, 1855`. (c) **`load_sounddevice` past its
first `except` is part-stale**: its docstring at `audio.py:510-530` still says
"UNTESTED UNTIL THE ROBOT: every line below the first `except`" and "this
function has only ever raised here", and the **success** path has run on every
robot start since the shell became the app — the speaker is demonstrably open
(**78** `body.speaker` rows, 2026-09-24T00:59:22.439Z → 2026-09-25T18:19:11.119Z,
with samples written and underruns counted), which is not reachable without that
import returning. Only the `except OSError` branch (PortAudio's own `.so`
missing) is unexercised, and the docstring does not say so.

### What this re-read changed, and it is four rows, not none

The instruction was to re-read the list rather than mint a new one. Re-reading it
found **four rows whose premise no longer holds**, and every one of them was a row
the record believed it understood:

1. **Row 2.** `gain.changes` does not read 0. It reads **1**, `level 80`, and the
   frame path **ran live at 07:45:20Z** with the console row and the Pi journal line
   agreeing to the second. The handoff's *"the shell's gain is unity at level 100
   (changes 0, factor 1.0)"* was true at 07:42Z and was overtaken three minutes later.
2. **Row 5.** The 15 s unstarted-run bound is **not** untested. It has fired **twice**
   in production, once already in results 40 and once more today with a brain-side
   run id to match. And the reason given for expecting it never to fire — the quiet
   gate — forecloses only the publish case; both firings were ordinary conversation.
3. **Row 18.** **Eight** tool-calling turns have run while the shell was the app, and
   a `tool` sfx frame reached the body. Only the *audible* half is still open, and
   the instrument that would settle it does not log.
4. **Row 6.** *"No clobber has occurred since it landed"* is stale by **59 barges**.
   The row is still open, but for a different reason than it says: the outcome
   counters were zeroed by a brain restart, not never written.

Row 9 also survives in a stronger form (59 chances, all taken by the text branch),
and row 20's third is closed by a read whose main finding is that the **citation**
was wrong rather than the number.

### On 0.7.0: no row of the twenty-two is gated on it

`body` **0.7.0** is built and committed (`0873892`) and **not installed** — the
install was refused by this session's permission classifier and is with Ryan. The
robot runs **0.6.0** (`/status` `version 0.6.0`, 09:31:09.329Z).

**No row above is marked "re-read after 0.7.0", and that is a finding rather than an
omission.** 0.7.0 touches `body/src/body/shell/app.py`, `shell/config.py`,
`shell/httpapi.py` and the new `shell/mixer.py`, plus brain-side files. **It does not
touch `shell/audio.py`, `motion/`, or the eyes** — which is where all twenty-two rows
live. The two teardown test files it edits (`test_shell_teardown.py`,
`test_shell_no_exit.py`) change by **2 and 13 lines** of test text, which is not a
behaviour change to rows 14 or 15. What 0.7.0 does add — the card's capture and
playback gains read at start and reported, and the LAN bind closed — are **new
surfaces answering the Pi-side item this slice earned**, and they belong on the next
slice's untested list, not on this one's.

### What stays untested, in one line

Rows **3, 4, 7, 8, 10, 11, 12, 13, 14, 15, 16, 17, 19, 22** stay untested, each with
the read that would close it unchanged from results 39. Row **1** is closed. Rows
**2**, **5** and **20** are **half-closed**, and each names the exact remaining read:
one reply played at a level other than 100 with the amplitude measured (2); a brain
restart or link drop taken deliberately **inside** a reply (5); a big-endian host and
a `load_sounddevice` second `except` (20). Rows **6**, **9**, **18** and **21** are
open with **corrected premises**, which is the more useful state than the tidy one
they were in.

## Part E.2: the size, with the two numbers it actually has

Measured on gx10-1 at **2026-09-17T09:22:36Z**, with the command the brief asks for:

    find body/src -name '*.py' -print0 | xargs -0 wc -l | tail -1
      -> 22618 total

| | lines | share |
|---|---|---|
| **`body/src` total, by `wc -l`** | **22,618** | — |
| code | **8,951** | 39.6 % |
| docstrings | 7,229 | 32.0 % |
| comments | 3,520 | 15.6 % |
| blank | 2,918 | 12.9 % |
| **prose (docstring + comment)** | **10,749** | **47.5 %** |

    tests/body: 16,953 lines, 30 files, 756 tests

**Against the plan's 4k target that is 5.65× by the line count the brief names, and
2.24× by code alone.** Both numbers are here because handing over only one of them
would decide the question this section exists to put to Ryan.

**The sentence beside the number.** Nearly half of `body/src` is prose, and in this
project that is a policy rather than an accident: the docstrings are where provenance
lives. It is not a neutral observation about style — **several of this week's findings
came out of reading one.** The "decorative mixer controls" note that explained why
nothing in three packages ever read the capture gain; the one-socket-per-reply contract
that explained a shell that spoke once and never again; the `restart-current-app`
comment that showed the restarter names no app; `httpapi.py:196`'s defence, which is
sound and answers a different question from the one C.3 asks. **A 4k-line shell with
the same behaviour and none of that prose would have shipped every one of those faults
unexplained.**

That is the case *for* the number, and it is not a defence of all of it. **Whether
22,618 is over-build is Ryan's judgement**, as Phase 4's close was, and this section
takes no position beyond making sure both numbers reach him.

### The gaze relay's `absent`, resolved by measurement rather than left as a worry

Part D records that `brain.service` declares `RuntimeDirectory=hexapod` with
`Preserve=no`, so **every brain restart deletes `/run/user/1000/hexapod` including
perception's `gaze.json`** — and after my 09:01:55Z restart the relay has read
`absent` on every one of 58,583 polls. That is the exact shape of *a writer publishing
where nobody reads*, so it was worth a read rather than a reassurance.

**It is an empty room, not a broken path.** Two consecutive `tick_summary` rows one
minute apart, 09:34:43.190Z and 09:35:43.200Z:

    gaze.ticks              1,384,970 -> 1,385,810   (+840, exactly frames_in)
    gaze.targets_built        516,058 ->   516,058   (unchanged)
    gaze.sink_detail.writes   517,079 ->   517,079   (unchanged)

**The stage is ticking and building nothing**, because there is nobody in view — and
perception holds **no open fd on the deleted file** (`/proc/2859841/fd` carries none,
deleted or otherwise), so it writes atomically and will recreate `gaze.json` the moment
it has a target. `faces.json` in the same directory has an mtime of 09:35, which is the
directory being written to normally after the restart.

**What survives is the instrument fault, not a robot fault**: the relay's `absent`
counter reads the same for *no person in view*, *the file deleted by a brain restart*,
and *perception is down*. Three states, one reading. Recorded, not fixed — it needs a
second field, not a one-line change, which is the same shape as C.4's `old_app_camera`
row.

## 0.7.0 on the robot: the window, and the raise met the real card

**Ryan ran the install from his own shell. Window 16:02:37Z → 16:03:16Z on 2026-09-17,
thirty-nine seconds.** Verified here rather than taken on report: `pip show body` on the
Pi read **0.7.0** while `healthz` still read **0.6.0** — installed and not yet running,
which is the mirror state the "a restart is a publish" rule exists for, seen plainly for
once.

**The gate, direct read**: 1 run in the previous two hours, **zero non-terminal**;
`audio_detail.run.ended` **true** read immediately before the stop. Last turn
15:54:05.323Z — Ryan was back and had been talking to it, which is why the run field was
read rather than the clock trusted.

### Read before the publish, because the restart destroys the evidence

The pre-state is saved whole; three counters in it settle open rows and would have been
gone a minute later:

    speaker.samples_written  93,923        with gain.factor 0.8, level 80, changes 1
    mic.muted                true          dropped_muted 794,039, sent 0, bytes_sent 0
    doa                      present true  reads 251,704, speech_reads 39,268

**E.3 row 2 is now fully closed, and it closed on its own while we waited.** The row
said the slider-to-speaker path had never run; the morning's re-read found the
`set_level` half had run and the audible half had not (`samples_written 0`). **93,923
samples have now been written with the factor at 0.8** — Ryan came back and talked to
it. Nobody arranged that; the row closed because the robot was used.

### The capture control set below its floor, on purpose

`POST /api/volume/microphone/set {"volume": 30}` — field name read from the daemon's
`openapi.json` first, not guessed, which is the habit the `startup-app` 200-that-wrote-
nothing earned. Read back on both instruments at 16:03:01Z: the route **30**, the card
**18/18 = −42.00 dB**.

### The raise, on hardware, first time

    "capture": { "name": "Headset Capture Volume", "numid": 10,
                 "found": [18,18], "found_db": -42.0,
                 "values": [60,60], "db": 0.0,
                 "below_floor": true, "raised": true,
                 "floor": 60, "floor_basis": "measurement",
                 "source": "amixer -c 0 cget numid=10" }
    "playback": { "name": "PCM Playback Volume", "numid": 5,
                  "values": [60,60], "db": 0.0,
                  "below_floor": false, "raised": false, "found": null,
                  "floor": 0, "floor_basis": "judgement" }
    "raised": ["capture"], "faults": [], "state": "ok", "finished": true,
    "read_at": "2026-09-17T16:03:17.287Z", "elapsed_s": 0.067

**Every test of this had driven an injected fake. It works on the card.** It found
−42 dB, named the control it was looking at, raised it to the floor, and said what it
raised from — 0.067 s on a worker thread, and the shell served `/healthz` throughout.
**The playback control was read and left alone**, `found: null` because nothing was
found to correct, which is the asymmetry the floors were designed around doing exactly
what it was designed to do.

Three witnesses at 16:03:26Z: `/status` as above, `amixer` reading **60,60 / 0.00 dB**
on both controls, the daemon's routes reading **100** for both.

**And that closes something B3 recorded as UNVERIFIED — partly.** B3 said a write
through `amixer` might leave the daemon showing the old number until it next read the
card. **The daemon's own route read 30 before the raise and 100 after, with only
`amixer` having written**, so the route is a live read of the card and does not go
stale. **What is still not shown is the dashboard's slider**, which is a client that may
cache; I cannot see Ryan's screen and am not going to infer it from the route.

### The LAN is closed

    curl http://10.0.0.43:8765/healthz   ->  curl: (7) Connection refused   (http=000)
    curl http://192.168.88.2:8765/healthz -> {"app":"body","ok":true,"version":"0.7.0"}
    curl http://192.168.88.2:8765/camera/latest.jpg -> 200, 185,874 bytes

    http.hosts        ["127.0.0.1", "192.168.88.2"]
    http.binds        both bound: true, error: null
    http.bind_errors  []
    http.config_fault null

**That port answered 200 from the LAN for every hour of this slice until 16:03:41Z.**

`run: null` and `orphans_cleared: 0` — nothing orphaned by the stop.

### The teardown, and whose it was

    step 4/11 pose_out ok 0.000s (bound 0.10s)   step 8/11 poller ok 0.000s (bound 0.10s)
    step 5/11 motion   ok 1.476s (bound 3.00s)   step 9/11 camera ok 0.082s (bound 3.00s)
    step 6/11 sdk      ok 0.004s (bound 0.50s)   step 10/11 http  ok 0.044s (bound 0.25s)
    step 7/11 eyes     ok 0.304s (bound 1.50s)   step 11/11 journal ok 0.000s (bound 0.20s)

    "teardown: 10 steps in 2.027s (budget 10.00s); every step completed;
     1 step(s) follow this line, where the journal closes"

**This is 0.6.0's teardown, not 0.7.0's** — it is the stop that opened the window, and
the app being stopped was the old one. 2.027 s of a 10 s budget, every step completed.
**0.7.0's own teardown has not run yet** and will be read at the next stop; the plan is
still eleven steps, which is what B3 promised and what this table confirms it did not
change.

### The mute survived the publish, and that is the contract working

`mic.muted` read **true** after the restart. The shell's own default is
`muted: bool = False` (`frames.py:504`), so it did not come up deaf on its own — **the
brain re-sent the mute on reconnect**, which is what "2.1, absolute state" is for. A
rule exercised in production rather than in a test, and worth saying because the
alternative reading — a shell that comes up muted after every publish — would have been
a serious fault and looks identical from the one field.

## The three rows re-read, after 0.7.0

Taken at **16:03:26Z–16:03:41Z on 2026-09-17**, immediately after the window above. All
three are answered; two close, one was already answered and stays answered.

| row | verdict | the read |
|---|---|---|
| **item 15, the shell's own half** | **CLOSED** | `http://10.0.0.43:8765/healthz` → `curl: (7) Connection refused`, **http=000**. `http://192.168.88.2:8765/healthz` → **200**, `{"app":"body","ok":true,"version":"0.7.0"}`. `/status`: `http.hosts == ["127.0.0.1","192.168.88.2"]`, both `bound: true` with `error: null`, **`http.bind_errors == []`**, `http.config_fault == null`. The same first read returned **200** at 09:30:07Z this morning and at every hour before it. |
| **the gain floors** (item 17) | **CLOSED, and the raise is no longer untested** | `/status.gains`: capture `found [18,18]` / `found_db −42.0` → `values [60,60]` / `db 0.0`, `below_floor true`, `raised true`, `name "Headset Capture Volume"`, `faults []`, `elapsed_s 0.067`. Second witness `amixer -c 0 cget numid=10` → **60,60 / 0.00 dB**. Third, the daemon's route → **100**. Playback read and **not** raised, `found null`. |
| **item 15's teardown half** | **unchanged, as predicted** | 10 steps in **2.027 s** against the 10.00 s budget, every step completed, step 11 after the journal closes. Still eleven steps. Note it is **0.6.0's** teardown — the stop that opened the window — so 0.7.0's own runs at the next stop. |

**Two corrections to the reads as they were written**, both mine to make because I wrote
the rows and the field names turned out not to be what I had named:

* the block on `/status` is **`gains`**, plural, not `gain`. `gain` exists and is a
  different thing — `audio_detail.gain`, the shell's **software** level, which read
  `level 80, factor 0.8` throughout and was not touched.
* the wildcard-refusal field is **`http.config_fault`**, not `config.http_hosts_fault`.

Neither changes a verdict. Both are the same small fault the slice keeps finding — **a
reader naming a key the writer does not write** — and they are worth the two lines
because a row whose closing read names the wrong field is a row that cannot be
re-checked by the next person.

**What is still open on item 15 is the daemon's own port**, which is Ryan's `sudo` and
whose rule is written out in Part C.3 with its three accepts and its one-line way back.
`http://10.0.0.43:8000/api/apps/current-app-status` still answers **200** from the LAN
with no token. **The shell no longer adds to that exposure; the daemon still is it.**

## Part B.4 run, by Ryan, and 0.7.0's teardown did not finish

**Ryan ran B.4's two lines himself at 16:33:20Z on 2026-09-17** — the `sed` removing
`--no-wake-up-on-start` from `/opt/reachy_overrides/daemon_launcher.sh`, then
`sudo systemctl restart reachy-mini-daemon`. Watched from gx10-1 with reads only. **The
edit does what the results predicted, and the restart turned up something the results
did not.**

### The edit, and the auto-start

    /opt/reachy_overrides/daemon_launcher.sh:41, before:
      exec python -u .../daemon_main.py --wireless-version --no-wake-up-on-start --no-media
    after:
      exec python -u .../daemon_main.py --wireless-version --no-media

    16:33:20Z  sudo systemctl restart reachy-mini-daemon   (the Pi's own sudo log)
    16:33:46Z  daemon stopped, "Consumed 1d 10h 59min 3.218s CPU time"; new daemon pid 983464
    16:34:03Z  current-app-status -> "body" running          (17 s after the daemon came up)
    16:34:06Z  body.app: body 0.7.0 starting: pid=983551     (20 s after)

**The daemon started the shell by itself.** `startup_app` was already `"body"` and the
flag's removal is what lets the daemon act on it. No `start-app/body` was needed and
none was sent.

### The start read, on 0.7.0, after a daemon restart

    healthz          {"app":"body","ok":true,"version":"0.7.0"}, pid 983551
    camera           200, 178,923 bytes
    gains            state ok, raised [], capture [60,60] 0.00 dB, below_floor FALSE
                     playback [60,60] 0.00 dB, raised false
    http.hosts       ["127.0.0.1","192.168.88.2"], bind_errors [], config_fault null
    LAN              10.0.0.43:8765 -> http=000, still closed
    run              None; orphans_cleared 0
    link             connected, attempts 1
    mic.muted        TRUE, sent 0, dropped_muted 248 and climbing

**`raised: []` is the answer to a question worth asking**: a daemon restart does **not**
reset the card. The capture control was found already at 60 and left alone, which is the
floor doing the quiet half of its job — the half that never shows up in a log.

The app's own start line carries the bind: *"local surface on 127.0.0.1,
192.168.88.2:8765"*. Start pose asserted `ok in 2.011s (bound 4.00s)`; camera
`2304x1296@30fps -> lores 320x180 @15.0fps, JPEG 1920x1080 (q65) @15.0fps`;
`MovementManager started (vector motion @ 47.0 Hz)`, `SCHED_RR 40`; brain socket up on
the first attempt.

**`mic.muted` is still true.** Ryan has not unmuted at the console, and the day's
judgement is not fair while the robot cannot hear him.

### AND 0.7.0's TEARDOWN DID NOT FINISH

This restart was supposed to give us 0.7.0's eleven-step table. **There is no table.**

    17:33:20+01:00  body.main: signal SIGTERM received; stopping
    17:33:20+01:00  body.app: body stopping (uptime 1806.0s)
    17:33:20+01:00  teardown step 1/11 audio:    ok in 0.113s (bound 0.75s)
    17:33:20+01:00  teardown step 2/11 status:   ok in 0.000s (bound 0.10s)
    17:33:20+01:00  teardown step 3/11 link:     ok in 0.002s (bound 0.50s)
    17:33:20+01:00  teardown step 4/11 pose_out: ok in 0.000s (bound 0.10s)
    17:33:20+01:00  body.motion.manager: Stopping MovementManager...
    17:33:20+01:00  body.main: signal SIGINT received; stopping        <- a SECOND signal
    17:33:23+01:00  body.motion.manager: Movement loop stopped
    17:33:23/24     body.camera: jpeg_sink ... / lores_sink ...        <- camera still running
    17:33:34+01:00  body.camera: jpeg_sink 154 frames / 10.1s = 15.3 Hz   <- the last line it ever wrote
                    (process gone by 17:33:46; pid 956712 no longer exists)

**Steps 5 through 11 never logged, and the summary line never printed.** Searched the
whole journal from 17:33:00 to 17:40:00 for any `teardown step 5..11` or any
`teardown:` summary from pid 956712: **nothing**. The last thing it wrote was a camera
statistic at **17:33:34 = 16:33:34Z, fourteen seconds after the teardown began and four
seconds past `TEARDOWN_BUDGET_S = 10.0`**, with the camera threads still ticking — so
step 9 had not run either.

**What I will NOT claim: that this is 0.7.0's fault.** The two samples differ in **two
variables at once**. The complete table earlier today — 10 steps in 2.027 s, every step
completed — was **0.6.0 under `stop-current-app`**. This one is **0.7.0 under a daemon
restart**. One sample each, two variables, and Part C.2 spent a morning on exactly why
that does not license an attribution.

**What the log does show is a mechanism, and it points at the stop path rather than the
version.** A daemon restart takes the SDK websocket away from under the app *while it is
tearing down*: **118 `motion fault` lines in three seconds**, `set_target:
ConnectionClosedError: received 1012 (service restart)` becoming `ConnectionError: Lost
connection with the server.` Step 5 is `motion`, bound 3.00 s. The movement loop stopped
at +3 s — exactly its bound — and **step 5's own completion line never printed**, so it
hung after the loop stopped rather than before. Under `stop-current-app` the daemon
stays up, the SDK stays connected, and motion completed in 1.476 s.

**And a second signal arrived mid-teardown**: SIGTERM at 17:33:20, SIGINT at 17:33:20,
both logged by `body.main`. Whether the second re-enters the stop path is not something
the log answers and I did not read the code for it here. It is named because two
signals inside one second is the kind of thing that turns a bounded teardown into an
unbounded one, and because **nothing in the eleven-step design was written against the
case where the thing being torn down is also being removed.**

**This is an open item, not a closed one.** What would settle it is one stop of 0.7.0
through `stop-current-app` — the same path 0.6.0's good table came from — which
separates the version from the stop path and costs one window. Recorded and **not run**,
because the robot has just come up and Ryan's day on 0.7.0 starts now.

### One instrument note from the same lines

**118 journal lines for one event.** `body.motion.health` logs one line per fault with
no rate limit, so a single cause — the daemon going away — wrote 118 lines in three
seconds. It is how the teardown's own lines got buried, and it is the reason the
"steps 5–11 are missing" reading needed a deliberate grep rather than a scroll. Filed,
not fixed.

### A method fault of my own, because it generalises a rule we already have

Watching for the daemon's restart, my first loop asked the Pi
`pgrep -f "daemon_main.py --wireless"` — and **the pattern matched the ssh command
carrying it**. It reported the daemon as having restarted, twice, one second apart, with
two plausible-looking pids, while **pid 2298875 was alive the whole time**. Caught in ten
seconds by asking `ps -p 2298875` instead, and the second watch tested the pid's
existence rather than a string.

**`CLAUDE.md`'s "kill by PID only, never `pkill -f`" turns out to be about finding a
process, not only about killing one.** A pattern broad enough to find the target is
usually broad enough to match the command that went looking — the same fault wearing a
read instead of a write, and the read version is worse in one respect: it fails
*silently and plausibly*, with a pid that looks like an answer.

## The read that separates the version from the stop path

**Taken at the start of the day rather than after it, because it costs forty seconds and
the alternative is a day spent not knowing.** Gate: 1 run in two hours, **zero
non-terminal**, `run: None` read immediately before, last turn 15:54:05.323Z, robot
muted. Window **16:37:30Z → 16:38:09Z, thirty-nine seconds.**

**0.7.0, stopped through `stop-current-app` — the same path 0.6.0's good table came
from:**

    17:37:30+01:00  body.main: signal SIGINT received; stopping      <- ONE signal
    17:37:30+01:00  body.app: body stopping (uptime 204.3s)
                    step 1/11 audio    ok 0.154s (bound 0.75s)
                    step 2/11 status   ok 0.000s (bound 0.10s)
                    step 3/11 link     ok 0.002s (bound 0.50s)
                    step 4/11 pose_out ok 0.000s (bound 0.10s)
    17:37:33+01:00  step 5/11 motion   ok 2.775s (bound 3.00s)
                    step 6/11 sdk      ok 0.004s (bound 0.50s)
                    step 7/11 eyes     ok 0.302s (bound 1.50s)
                    step 8/11 poller   ok 0.001s (bound 0.10s)
    17:37:34+01:00  step 9/11 camera   ok 0.109s (bound 3.00s)
                    step 10/11 http    ok 0.070s (bound 0.25s)
    17:37:34+01:00  "teardown: 10 steps in 3.419s (budget 10.00s); every step completed;
                     1 step(s) follow this line, where the journal closes"

**Eleven steps, every one completed, 3.419 s of a 10 s budget. The version is
exonerated and the stop path is the variable.** 0.7.0's teardown is not broken; what
broke was a teardown running while the daemon underneath it was being removed.

### And the same table says why that path is the one that fails

| | step 5, `motion` | of its 3.00 s bound |
|---|---|---|
| 0.6.0, `stop-current-app`, 16:02Z | **1.476 s** | 49 % |
| **0.7.0, `stop-current-app`, 16:37Z** | **2.775 s** | **92.5 %** |
| 0.7.0, daemon restart, 16:33Z | never completed | past it, and past the whole budget |

**Step 5 has 0.225 s of headroom on the good path.** It is not that the daemon restart
made motion hang from a standing start — it is that **motion is the step with almost no
margin, and the daemon restart is the one event that takes its transport away while it
runs.** The 118 `ConnectionClosedError: received 1012 (service restart)` lines are that
transport dying, and they land inside the step least able to absorb it.

**What I am NOT concluding: that 1.476 → 2.775 s is a 0.7.0 regression.** One sample
each again, at different uptimes (0.6.0 had been up hours, 0.7.0 for 204.3 s) and with
different in-flight motion. **It is a number to watch, not a finding**, and it is written
down so the next teardown table has something to be compared against instead of being
read alone.

### The way back, confirmed

    16:38:03Z  current-app-status -> running
    16:38:09Z  healthz {"app":"body","ok":true,"version":"0.7.0"}
    16:38:09Z  camera 200, 212,060 bytes
    16:38:10Z  gains state ok, raised [], capture [60,60] 0.00 dB, playback [60,60] 0.00 dB
               http.bind_errors [], config_fault null, run None, link connected
    16:38:11Z  LAN 10.0.0.43:8765 -> http=000

### One wrinkle found by being the first outside consumer of `/status.gains`

My read at **16:38:09Z** got the `gains` block **without its `capture` and `playback`
keys** and raised a `KeyError`; the read at 16:38:10.425Z had them. The block is
documented as *never `null`* — and it isn't — but **its children are absent for about a
second after start, while the worker thread is still looking.** `state` is `unknown`
then, which is the design working; what is not designed is that a consumer indexing
`gains["capture"]` crashes rather than seeing a state it can branch on.

**Filed, for the next wheel**: either the two controls are present from the first read
with `values: null`, or the contract says out loud that they are absent until
`finished`. I hit it on my first attempt, which is a fair indication of how the next
reader will meet it.

### Two items for the next wheel, from the daemon-restart teardown

1. **Step 5 should treat a closed SDK socket as already stopped and not spend its
   bound.** A `1012 (service restart)` close arriving mid-teardown means the thing motion
   is trying to stop is already gone; waiting 3 s for it, and then failing to move on, is
   the whole failure.
2. **`body.motion.health` needs a rate limit on its fault lines.** 118 journal lines for
   one cause, which buried the teardown's own output and made the missing steps a
   grep-only finding.

## The boundary was wrong, and a later cutoff is weaker, not safer

Part E.3's rows were queried from **`ts >= '2026-09-15T22:00:00Z'`**. **The shell actually
became the running app at `2026-09-15T20:10:52+01:00` = `2026-09-15T19:10:52Z`**, read
from the Pi's daemon journal — the first `Starting app body` / `start-app/body 200` pair
that took, bracketed on the earlier side by the old app still logging at
2026-09-15T16:35:53Z. So every one of those rows left **2 hours 49 minutes unexamined.**

**And the instinct that a later cutoff is "conservative" is exactly backwards.** A later
cutoff is a **narrower** window; finding zero in it establishes nothing about the hours
it excludes. For a row whose whole content is *"this has never happened while the shell
was the app"*, a cutoff after the boundary is **weaker evidence, not safer evidence** —
it is the `datetime()` and `awk`-cutoff family again, wearing the opposite sign: not a
cutoff that silently matches everything, but one that silently matches too little.

**So I re-ran them over the true window.** The gap holds **2,010 ledger rows**, so it is
a populated window and not a formality:

    2026-09-15T19:10:52Z .. 22:00:00Z     touch 0 · gesture 0 · tts_failed 0
                                          driven_unavailable 0 · wake_name_heard 0
                                          "emotion" 0 · robot_action 0
                                          speech_dropped 10

**Every absence row survives**, and now rests on a window that was actually looked at.
Row 19's is worth restating because it is this afternoon's subject: **zero rows carrying
an `"emotion"` key since 19:10:52Z**, over the whole true span, cleanly quoted.

**Three counts increase, and one row gets stronger:**

| | as written | corrected |
|---|---|---|
| `speech_dropped` (barges) | 59 | **69** |
| `run_aborted` with `reason: barge_in` | 24 | **27** |
| row 9's `barge_echo` verdicts | 59, all `no_text_match` | **69, all `no_text_match`** |

**Row 9 is the one that gains.** Its point was that `echo_position` has never fired
despite the opportunity; the opportunity was **69** occasions, not 59, and every one of
them took the text branch. The verdict is unchanged and the evidence behind it is
fifteen per cent larger.

**The rows are left as written and corrected here**, with their original queries intact,
because a results file that silently rewrites its own numbers is worth less than one
that shows where they moved.

## The emotion frame's sender

`v2.build_emotion` (`brain/body/v2.py:628`, contract 4.12, docstring *"What `[EMOTION:x]`
in the delta text used to be"*) had **five hits in the tree: the definition, the `__all__`
export, three test call sites. No caller.** `emotion` is in `V2_ONLY_ROBOT_FRAMES`, so
there was no v1 fallback either. The tag has been parsed the whole time —
`context/emotion_tags.py:235`, consumed at `gateway_voice/session.py:2613` to arm an
`EmotionSpan` — so it has shaped how every reply **sounded** and moved nothing.

How much nothing, from this box's own store at **2026-09-17 17:32Z**:

    SELECT text FROM turns WHERE role='assistant'
      AND ts >= '2026-09-15T19:10:52Z'
      AND ts <  strftime('%Y-%m-%dT%H:%M:%SZ','now');   -- count /\[EMOTION:(\w+)\]/

**330 assistant turns, 265 with a tag, 598 tags** — thinking 232, angry 100, curious 83,
focused 57, happy 54, sad 28, confused 25, affectionate 15, surprised 3, **amused 1** —
none of which reached the emotion stack. Per reply 0:65 1:74 2:99 3:46 4:42 5:4; **the
most any one reply carried is five.** This is the brain's `turns` table, **a different
instrument from the Pi-journal count**, and it returns the same numbers including the
single out-of-set `amused`.

`brain/body/emotion.py` is the missing hop, wired at `app.py:1470` outside `sfx_tap`,
which is outside `look_at_tap`. It is `look.py`'s shape — the robot is served first, the
watch never breaks the broadcast, and **it matches on the accumulated reply text rather
than on each delta.** The fault that shape refuses is this tag's own: `rc6c907da4b13`,
an `[EMOTION:` split across two deltas, matched neither strip and **was spoken aloud
three times in one reply.** The grammar is not re-spelled — `parse_tags` is the one
parser.

### The four decisions, and what is proved about each

**The eleven are applied before the frame is built.** `build_emotion` validates nothing —
unlike `build_sfx` and `build_look_at`, which raise — and `_validate_out` runs only under
`BRAIN_DEBUG_FRAMES`, so an out-of-set tag would reach the Pi and die in a `log.warning`
invisible at INFO on the robot. The filter is **the prompt's own near-miss table**
(`prompts/AGENTS.md:66`, all 27 pairs), and a test parses that paragraph and asserts the
table equals it, so the two cannot drift. Anything unknown after mapping is dropped,
counted and **named** — `health.body.emotion.unknown_values` carries the word, because
the fix for a dropped value is always a prompt change and a bare count cannot name it.
**Proved**: an unfiltered frame is refused by the wire schema and returns `False` from
the body's router with `emotion.unknown_tag == 1`. **Merely fits**: that the eleven are
the only values the model will emit in future — **one of 598 already was not.**

**Many per reply, not one per run.** `LookAtTap` spends one look per run because 4.11 is
a one-shot turn; this is deliberately the other way round — the prompt asks for the tag
*"multiple per reply, freely mid-sentence"*, the body's `queue_emotion` is an additive
bump with per-emotion decay, and **the old app fired one tool call per occurrence**
(`audio_coordinator.py:1914` → `core_tools._handle_emotion`). A `spent` index over the
re-parsed buffer stops a tag being sent twice. `MAX_FRAMES_PER_RUN = 16` is a bound
around **the measured maximum of five**, counted as `capped`, not silent.

**The alpha is the old app's own number, verified rather than adopted.**
`RRRobot motion/manager.py:295` is `queue_emotion(self, emotion_name, delta: float = 0.8)`
and `tools/core_tools.py:404` — the only caller on the tag path — **passes no delta**, so
every `[EMOTION:x]` the robot has ever acted on was a raw bump of 0.8. `MAX_INTENSITY` is
1.5 in both trees (`motion/emotion.py:31`; the body's is a lift of the same line).

    wire alpha = 0.8 / 1.5 = 0.53333...  ->  0.533    (build_emotion rounds to 3, v2.py:637)
    body raw   = 0.533 * 1.5          =      0.7995   (consumer.py:105, raw_intensity)
    0.7995 against 0.8 = 0.0005 low = 0.06 %

The rounding is the wire's, not a choice, and the only cut anywhere downstream
(`PRUNE_THRESHOLD`) is two orders of magnitude away. A test asserts the round trip
through **the body's own `raw_intensity`**, not against a retyped constant.

**And the per-run count is a `body.emotion` ledger row, not a column on `runs` — which
is a deviation from the brief, recorded here rather than left to be found.** `runs`
(`store/schema.sql:75`) has no column for it and no free-form field; migration 0002's
rule forbids a bare `ADD COLUMN`, and `_append_run_row` is the engine's while this tap is
outside the engine **by construction**. The row carries `run_id`, so it joins to `runs`
in one query, and it wears `source='gateway'` / `writer='brain.body'` beside `body.pose`,
`body.touch` and `body.gesture`. **If the count belongs on `runs` itself it is a
migration plus an engine-to-tap handle — a bigger change than the frame it records** —
and that call is planning's, not mine.

### Seen to fail, actually run

**Removing the accumulation** (`run.text = delta` instead of `+=`) turned
`test_a_tag_split_across_two_deltas_still_expresses` red at
`assert [f["tag"] for f in down.of("emotion")] == ["confused"]` →
`AssertionError: assert [] == ['confused']`, and the three-way split test the same way.
**Nothing else in the file went red** — which is exactly why both split tests exist
rather than one.

**Removing the filter** turned three red, the first being
`assert ['flabbergasted', 'happy'] == ['happy']`, then the prompt-mapping test at
`assert ['amused'] == ['happy']`, then the ledger-row count at `assert (3 == 2)`.

Both behaviours restored. **414 tests pass** across the new file, `test_body_look_at`,
`test_body_sfx`, `test_row_keys`, `test_emotion_tags`, `test_shell_eyes`,
`test_body_protocol_v2` and `test_frame_consumer`; the row-keys lint reports 19
registered files clean.

### What is NOT proved, and needs the robot

**Nothing in this change has run against the real engine broadcast.** The premise it
rests on — that the delta text on the wire still carries the tag — was established by
**reading** `turn/engine.py:2668-2677` → `_emit_delta:3578` → `frames.assistant_delta`
(the v1 builder; the text is touched only by the silence hold, which returns it unchanged
after classification, and the echo filter). **Read, not observed live.** `/health` at
17:38Z shows the sibling tap idle since the brain started at 09:01:57Z — `look_at: {asks:
0, sent: 0}`, the shell muted since 07:53Z — so the accumulate-then-parse shape has no
live evidence from today either. The first exercise of both is the quiet-gated restart
with the run field read after; **the eyes changing colour is Ryan's to notice.**

**Untested by design, recorded rather than silently absent**: the tap never sends
contract 4.12's `tag: null` clear. The old app had no caller for it on the reply path
either — bumps decay on their own half-life — so a clear at the terminal would be new
behaviour that cuts an expression off mid-decay.

### And a citation I passed on twice without checking

I quoted **`look.py:1425`** to planning and to Ryan for *"the tag stays in the delta text
for the deployed app's own parser"*. **`brain/src/brain/body/look.py` is 309 lines.** The
claim is right and the site is `turn/engine.py`; the line number came out of a subagent's
report and I relayed it into two messages without opening the file. **A file:line is a
claim like any other**, and this one would have sent the next reader to a line that does
not exist.

### Published, and both ends are now instruments

**Brain restarted 17:45:23Z → 17:45:26Z, about three seconds.** Gate on the direct read:
1 run in two hours, **zero non-terminal**, last turn 15:54:05.323Z; `git status -- brain/`
empty, so the restart published what was committed and nothing that was merely on disk.

    GET /health   body.emotion = {"sent": 0, "mapped": 0, "dropped": 0, "capped": 0,
                                  "runs_with_a_tag": 0, "unknown_values": {},
                                  "rows": 0, "row_errors": 0, "live_runs": 0,
                                  "alpha": 0.533}

**`alpha` is on the surface rather than buried in the module**, so the number the old app
bequeathed can be read off the running brain instead of trusted from a docstring.

The shell reconnected to the new instance `a8f612b27e80` on its own; `run: None`,
`orphans_cleared: 0`, still `0.7.0`, still muted. The receiving counters are the other
half of the instrument and read the same zeros:

    /status  motion.emotion = {"applied": 0, "cleared": 0, "last_tag": null, "unknown_tag": 0}

**So the next tagged reply is now readable from both ends at once** — `sent` on the brain
against `applied` on the body, with `dropped` and `unknown_tag` as the two ways it can go
wrong and neither of them silent. **Nothing will move until Ryan unmutes**, which is the
same gesture the day on 0.7.0 is waiting on.

## Part F, the live half: the chain ran, and three counters disagree

**2026-09-17, about 20:15:56Z to 20:17:28Z. Ryan unmuted for roughly twenty-one seconds
and the robot's eyes changed colour for the first time in its life.**

The watch fired at **20:16:49Z** (`state.mute=false`, `mic.muted=False`); he re-muted at
**20:17:00.037Z**, writer `brain.console`. The mic carried **664 blocks / 679,936 bytes**
in that window — about 21 s of audio at 32 ms a block, which is longer than the 11 s
between the two stamps because the watch polls at 15 s and caught the unmute late.

### What he said, and what the robot did with it

    20:15:56.574Z  user       [camera-presence] Ryan just arrived. ~106 minutes since you last saw them.
    20:15:58.774Z  assistant  [EMOTION:thinking] Hey, you're back.
    20:16:42.485Z  user       How's my energy robot?
    20:16:46.153Z  assistant  [EMOTION:thinking] Alive. Slower than I'd like ...
    20:17:20.335Z  assistant  [EMOTION:happy] ... PROPOSE [greeting] ... [EMOTION:happy]
    20:17:28.166Z  assistant  [EMOTION:affectionate] Good to have you in it again.

**And the VAD fired**, which is its own first: `vad_per_turn` reads
`{"events": 2, "turns": 1, "per_turn": 2.0, "reasons": {"silence": 1}}` — a
`speech_start` and a `speech_end`, the turn ending on **`silence`** and not on
`partial_stall`. **That is the microphone fault of 2026-09-15 shown to be gone, on the
instrument built to show it, without anyone arranging a test.**

### The tap, from the brain's side

    body.emotion   sent 5 · mapped 0 · dropped 0 · capped 0
                   runs_with_a_tag 4 · rows 4 · row_errors 0 · alpha 0.533

Four ledger rows, one per run, and they explain the 5 against 4:

    rf6558c6f9ff7  sent 1  ['thinking']
    r025d2be80f6a  sent 1  ['thinking']
    rab2b81e800f8  sent 2  ['happy', 'happy']     <- one turn, two tags
    rf68a331daba3  sent 1  ['affectionate']

**`mapped 0` and `dropped 0` mean every tag in the window was already one of the
eleven** — the near-miss table and the unknown-value counter were not needed and are
therefore untested in production, which is worth saying rather than claiming they work.

### The body received it, and the eyes moved

    motion.emotion  applied 3 · cleared 0 · last_tag "affectionate" · unknown_tag 0
    eyes            counts.emotion 4 · unknown_emotion 1 · last_emotion "affectionate"
                    writes 43 · last_rgb [0, 65, 170]   (back to idle: the bump decayed)

`last_emotion "affectionate"` on **both** surfaces, matching the last tag the brain sent,
at a timestamp that matches the reply. **The hop that did not exist this morning carried
a real emotion to a real robot tonight**, and `affectionate` is `(255, 50, 150)` in the
eyes' palette — pink.

### AND THE THREE COUNTERS DO NOT AGREE, WHICH IS RECORDED BEFORE IT IS EXPLAINED

    brain sent      5
    body  applied   3
    eyes  emotion   4    of which unknown_emotion 1

**No two of those numbers match, and the eyes' fourth enqueue carried a name their own
palette does not have** — while every tag the brain sent (`thinking`, `happy`,
`affectionate`) **is** in that palette, and the body's `unknown_tag` is 0.

Three things this could be, none of them established yet:

* **the two `happy` frames never left the brain.** That run is an inner-voice/proposal
  turn, not a spoken reply. If the tap counted a send that never reached the wire, then
  **`sent` is a builder-with-no-sender in miniature and the counter is lying** — the
  exact fault family this whole part was built to close.
* **something other than the emotion hook drives the eyes**, with a name outside the
  palette. `applied 3` against `emotion 4` says the eyes were lit once by something else.
* **the counters are each correct and count different events**, in which case nothing is
  broken and the **names** are misleading — which is still worth fixing, because three
  numbers that cannot be compared are three numbers nobody will compare.

**Written down now, unexplained, deliberately.** The counters keep moving, Ryan is in the
room, and the full snapshot of all four surfaces at 20:21Z is saved off-tree. The
explanation goes below this section when it is established, and if the leading
hypothesis is wrong that will be said here in the same words it was proposed.

### The three counters explained: two mechanisms, one defect, and a counter that lies

Established by reading, and every term re-checked here rather than taken on the
report. **The leading hypothesis was right about the outcome and wrong about the
mechanism, and the mechanism is the part worth keeping.**

#### Why 3 of 5 applied: the two `happy` frames were built, counted, and delivered to nobody

**`rab2b81e800f8` ran on session `reachy-iv`, not `reachy`.**

    SELECT DISTINCT run_id, session_id FROM runs WHERE ts >= '2026-09-17T20:15:00Z';
      rf6558c6f9ff7  reachy        r025d2be80f6a  reachy
      rab2b81e800f8  reachy-iv     rf68a331daba3  reachy

That is the Inner Voice proposer's own session (`mind_loop/deliver.py:113`). `Hub.broadcast`
(`body/hub.py:137-158`) iterates **only the clients registered under that exact session
id**; the shell connects on a bare `/robot` and registers as `reachy`
(`body/server.py:80,298`). **Nothing registers a robot client on `reachy-iv`**, so the
broadcast looped over an empty list. 5 − 2 = 3, and the body's `unknown_tag 0` rules out
a refusal at the far end.

**And the proof is not arithmetic.** That run was the only one of the four that made tool
calls — three of them — and the sfx tap sends a `tool`-bank frame per call:

    brain  sfx  ack_sent 4 · tool_sent 3 · filler_sent 3
    body   sfx  banks {"ack": 3, "ambient": 4}   <- no "tool" key exists at all

**`ack` is short by exactly one run's worth; `tool` is short by all of it.** The shell
counts sfx *unconditionally* before any gate (`motion/consumer.py:298-305`), so a
missing bank means the frame never arrived. **Every frame of that run reached no one —
this was never an emotion bug, it was the whole session.**

**And it must be that way.** Had `reachy-iv` carried a robot client, the shell would also
have received that run's `assistant_delta` and tried to **speak the proposal out loud**:
*"He's asking directly. PROPOSE [greeting]: …"*. The isolation is load-bearing and the
behaviour is right. **Only the accounting is wrong.** Worth one line in the contract,
though: 4.13 makes the `inner_voice` and `iv_proposal` **frame types** web-only and says
nothing about an IV run's ordinary frames — those stay off the robot **only because the
session happens to have no robot client**, which is a reliance nothing writes down.

#### The eyes' fourth enqueue: a literal that is not in the palette

    body/src/body/shell/app.py:729
        self.eyes.express("curious" if listening else "neutral")

    EMOTION_RGB keys: angry excited confused happy focused curious thinking
                      sad sleepy affectionate surprised      "neutral": NOT PRESENT

So the worker takes `eyes.py:971-977` — `unknown_emotion += 1`, `continue`, eyes
unchanged. The arithmetic closes exactly: `express` has two callers, the manager hook
(`app.py:668`) and this line; `queue_emotion` has one caller in the whole body package,
so the hook fired exactly `applied` = 3 times; `_set_listening` is edge-triggered and the
window held one utterance, so one `True` and one `False`. **3 + `"curious"` = 4 enqueued;
`"neutral"` = the 1 unknown.** `counts["idle"]` reads 0, which independently proves
`set_idle()` has never been called in this app's life.

**And the eyes' own comment says this is impossible.** `eyes.py:973-976`: *"Should be
unreachable: `EMOTION_RGB`'s keys are asserted equal to the specs' keys, which are the
wire's enum."* **It is reached on every single utterance**, because the eyes have a
second driver that is not the wire and never passes through the enum. That is this
slice's own fault family — **an assertion in prose about a path nobody checked** — and
nothing in `tests/` exercises `app.py:729` against the palette.

The visible cost is mild: the cyan holds 3.5 s and self-decays, so the eyes do return —
just not on the user's last word, which `app.py:707` says was the intent.

#### Which of these is a defect, plainly

**`applied 3` against `emotion 4` is NOT a defect.** They count different events and both
count them correctly: the body counts wire frames applied, the eyes count every
emotion-shaped enqueue actually rendered, from either driver. **The eyes are the more
honest number.**

**`sent` is misnamed and its docstring is false, and that IS a defect.**
`emotion.py:292-296` says *"`sent` is frames on the socket"* and `_write_row`'s field
comment repeats it. For `rab2b81e800f8` that sentence is untrue: `sent: 2`, on the
socket **0**. It counts frames handed to `downstream`, which for a session with no robot
client means handed to nobody. **This is the builder-with-no-sender in miniature, in the
very counter built to close that family** — and it is not confined to emotion:
`sfx.ack_sent`, `tool_sent`, `filler_sent` and `look_at.sent` all carry the same claim.
The ledger row at least carries `session_id` so a reader can tell; `/health`'s aggregate
`sent: 5` cannot.

**The `"neutral"` literal is a defect**, small and real.

#### The fixes, described and not made

**A.** `app.py:729` becomes `express("curious")` when listening and **`set_idle()`** when
not — the documented "ease back to the idle colour", the same bounded non-raising
enqueue, matching the author's stated intent. With a test asserting **every literal the
shell passes to `express` is a key of `EMOTION_RGB`**, which is the assertion that would
have caught this before the window.

**B.** The counter, smallest first: **rename `sent` → `built`** in `emotion.py`, `sfx.py`
and `look.py` and fix the two false docstrings — zero coupling, zero behaviour change,
and the number stops claiming something it cannot know. Or make it knowable: pass the
taps a `reaches_robot(session_id)` predicate off the hub and split `sent` from
`no_robot`, so `/health` says *"two frames were built for a session the robot is not
on"* in the counter itself. **The same predicate would stop the sfx tap arming a filler
loop for a run nothing will hear**, which is the larger waste of the two.

Neither is made here. **A needs an app restart and Ryan is in the room**; B needs a brain
restart; and the day on 0.7.0 that E.4 depends on has just started.

### The day on 0.7.0 is counted in open-mic hours, and the instrument records it

Ryan, 20:3xZ: *"I'll unmute it for now, but I need to mute it for work meetings."* So the
day E.4 rests on is **hours with the microphone open**, not wall hours, and a muted
stretch is a meeting rather than a fault.

**Checked before relying on it, because a measure nobody can reconstruct is not a
measure.** Every transition is a `robot_action` ledger row — not a `state` row, which
holds only the current value and would have made the day unrecoverable:

    2026-09-17T07:20:07.270Z  unmute   remote 10.0.0.32  source console
    2026-09-17T07:53:54.786Z  mute
    2026-09-17T20:16:38.781Z  unmute
    2026-09-17T20:17:00.038Z  mute
    2026-09-17T20:33:54.790Z  unmute      <- the day's clock starts here

**And it closes the earlier window to the millisecond.** 20:16:38.781Z → 20:17:00.038Z is
**21.257 s** — against the 664 mic blocks at 32 ms that read **21.2 s** on the shell's own
counter, two instruments on two boxes agreeing without being asked to. My watch saw it at
20:16:49Z, ten seconds late, which is the 15 s poll and not a discrepancy.

**The starting state, so the day has a beginning that can be differenced against:**

    body 0.7.0 · gains.raised [] · capture 0.00 dB · http.bind_errors []
    mic.muted false · sent 1616 and climbing · run ended
    vad_per_turn  events 2 · turns 1 · per_turn 2.0 · reasons {"silence": 1}
    body.emotion  sent 5 · mapped 0 · dropped 0 · rows 4 · alpha 0.533

When E.4 is asked, the open hours are the sum of unmute→mute spans from those rows, and
they are reported **beside** the wall hours rather than instead of them.

#### Superseded twenty minutes later, by Ryan, and he is right

*"Why does it need to be unmuted if I'm not interacting?"* — and the section above has no
answer to that. **Open-microphone hours measure the robot's availability, not its use**,
and E.4 asks for his judgement of *the robot as it runs*, which is a judgement about
occasions of use. A robot sitting unmuted in an empty room for eight hours would have
scored eight hours of a day that never happened.

**So the measure is interaction, and mute is his normal state between uses.** When the
judgement is asked, what gets reported beside the wall hours is **user turns and distinct
sessions of use since 0.7.0 went on at 16:03:16Z**, from the same `turns` table the rest
of this file counts from.

The mute rows stay useful — they date the occasions and they closed the 21.257 s window
to the millisecond above — but they are **not the denominator**. I had the instrument
right and the quantity wrong, and the correction took one sentence from the person whose
judgement it is.

### The reachy-iv explanation, confirmed live rather than read

A second conversation at **20:38:25Z–20:39:17Z** produced four more tagged runs, and the
arithmetic closes **exactly**:

    rc372a6d85603  reachy     sent 1  ["thinking"]
    r02c6bea118c4  reachy-iv  sent 1  ["thinking"]        <- no robot client on that session
    r1543aa3e3ce4  reachy     sent 2  ["thinking","curious"]
    rb2bb1e9773dc  reachy     sent 1  ["thinking"]

    brain  sent 10   (5 + 5)
    body   applied 7 (3 + 4)
    10 - 7 = 3  =  the two `happy` on reachy-iv, plus this one `thinking` on reachy-iv

**Five new sends, one on `reachy-iv`, four applied.** The gap is the session every time and
nothing else, so tonight's explanation is no longer a reading of `hub.py:137-158` — **it
predicted the next window's numbers before they happened and they came back exact.**

`last_tag "thinking"` on the body and `last_emotion "thinking"` on the eyes: violet,
`(175, 55, 255)`.

**And the microphone is well.** `vad_per_turn` over six turns:
`{"events": 14, "turns": 6, "per_turn": 2.333, "recent_per_turn": 2.333, "reasons":
{"silence": 6}}` — **every one of six turns ended on `silence`, none on `partial_stall`.**
Against 2026-09-15, where the ratio was 0.0 and every turn ended by stall, on the same
instrument.

**The eyes' arithmetic does not close as cleanly and is left open**: `emotion 12`,
`unknown_emotion 5`, against `applied 7`. 7 + 5 = 12 fits only if all five non-hook
enqueues were `"neutral"` and none was `"curious"`, which the listening edge should not
produce. **Recorded as not understood** rather than fitted — the `"neutral"` defect is
already filed for the next shell wheel and this is the same surface, but the counts do
not yet say one thing.

## The robot speaking its thinking aloud: hypothesis two, with a mechanism

Ryan, 20:4xZ: *"I notice that the robot speaks aloud it's internal thinking. I'm not sure
if `<think>` tags are being ignored, or the model is returning thought as untagged
speech."*

**It is the second, and the tags are not being ignored because they were never emitted.**

### The row that decides it

**Turn 6316, 2026-09-17T20:37:29.225Z, run `r04278abfb974`, session `reachy`** — the
robot's own, not the proposer's. The entire stored text:

    Ryan's speaking directly to me with just "The." — possibly a partial utterance or a
    test. I should respond briefly and naturally, without treating it as a wake.  Given
    my stance (

No `<think>` wrapper, no `[EMOTION:]` tag, cut mid-sentence. **And it was spoken**:
`tts_trace` reads `4 clauses, 44 chunks, 618,240 bytes, audio_seconds 12.88,
truncated false`. **Nearly thirteen seconds of deliberation out loud.** The user turn it
answered, at 20:37:25.634Z, was the single word **`The.`**

### Two facts that close the question together

    SELECT COUNT(*) FROM turns WHERE text LIKE '%think>%';   ->  0     (the whole table, ever)

    brain/src/brain/turn/engine.py:2720
        elif isinstance(delta, ReasoningDelta):
            # Reasoning never reaches the robot socket or TTS
            pass

**`<think>` has never appeared in a stored turn in the system's life, and the reasoning
channel is hard-blocked from speech by code.** So had the model put this in `reasoning`,
Ryan would have heard silence. It was spoken; therefore it arrived in `content`.

### The mechanism, and it is a configuration doing exactly what it was told

The separation **is** enabled — the live Tier A (`qwen3.8-flash-next` on `:18300`, not
the inactive `tier-a-vllm.service`, which serves a different model) runs with
`--reasoning-parser qwen3`. And the brain sends `enable_thinking: false`
(`gateway/gateway.py:1013`). The live chat template then does this:

    {%- if enable_thinking is defined and enable_thinking is false %}
        {{- '<think>\n\n</think>\n\n' }}

**With thinking off, the template pre-closes an empty think block in the prompt.** The
model therefore begins generating **already outside** `<think>` and cannot tag its
reasoning even if it wants to — and this model's own template default is
`reasoning_effort: xhigh`. **A reasoning-first model denied its scratchpad does the
deliberation in the open, in `content`, and nothing strips it because there is nothing
to strip.**

**Labelled honestly**: the configuration facts are proved; *that the pre-closed block is
why the model deliberates in content* is a reading of the template against the model's
default, **not a measurement**. The probe that would settle it is one non-live request
with `enable_thinking: true` on a bench session, comparing where the deliberation lands.
**Not run, because the robot is live and Ryan is using it.**

### My own hypothesis was wrong, and the timeline refutes it

I proposed that burst 1's `GeneratorExit` cut the stream mid-reasoning and burst 2
resumed with the parser's state lost — the split-tag family again. **It is refuted by the
clause timeline.** The leak is in **burst 1's first clause**, before any boundary exists:
`decode_pacing` gives `first_clause_chars 50 / first_clause_tokens 19 / first_burst_tokens
24`, and `tts_trace` clause index 0 is `"Ryan's speaking directly to me with just \"The.\","`
cut and sent to the engine at **579.774 ms**, inside burst 1's first 24 tokens. The
`GeneratorExit` **ended** burst 1 at that clause boundary; it did not corrupt anything,
and there was no reasoning state to lose.

And the related worry does not apply either: **the strip is not per-delta.**
`session.py:1435` applies it to the accumulated hold buffer, `strip_reasoning_tags(self._hold
+ text)`, which is immune to a split marker.

### It is chronic, not new, and he has been hearing it for a week

| day | reachy | reachy-iv |
|---|---|---|
| 09-17 | 1 | 2 |
| 09-16 | **4** | 1 |
| 09-15 | 1 | 1 |
| 09-13 | 1 | — |
| 09-12 | 1 | 1 |
| 09-11 | **5** | — |
| 09-06 | **19** | — |

**The four on 2026-09-16 were all spoken**, 3,560 ms each. Tonight's 12.88 s is the
longest. The trigger looks like a degenerate prompt — a one-word user turn — which is a
**gate question and deliberately kept separate from the leak**: whether `"The."` should
have opened a turn at all.

### And the isolation is whole, which was the thing worth checking

**No `reachy-iv` text has ever reached TTS.** All **50** `reachy-iv` assistant turns ever
written carry `speech_outcome` NULL and **0 ms** spoken, and there are **zero**
`tts_trace` / `turn_marks` / `decode_pacing` rows on that session in the whole store.

**And my framing of why was wrong in a way that helps.** I told the investigation that
"the body link and the voice path are not the same path" and to watch for a hole between
them. They *are* the same path: `gateway_voice/driven.py:143` is
`self._client = self.hub.register(self.session_id, "voice")` — **the voice gateway is an
ordinary hub client**, driven by the same `Hub.broadcast` Part F proved. There is one
isolation mechanism, not two, and Part F's proof already covered voice.

### One latent gap, recorded and not fixed

**The `driven` path — the one the robot uses — never calls `strip_reasoning_tags`.**
`session.py:1407` returns early on `frame.get("driven")`, and the driven enqueue at
`:2666` passes the clause through untouched; the only strip site is `:1435`, on the
client-cut branch below that return. So task 26's DeepSeek fault — a bare leaked
`</think>` — **would be spoken aloud on the shell today.** It has not happened, because
no turn has ever carried the marker. **A reader with no writer, not a live bug**, and it
belongs on the untested-rules list rather than in a fix.

## The emotion animations do play, and the head tilts nineteen degrees

Ryan: *"I also am not seeing the emotion animations play even though the tags appear in
the transcription."*

**They play. Measured on the robot, not modelled.** The shell's own 5 s diagnostic line
carries commanded head roll in degrees beside the live emotion intensities, and it moved
on every bump tonight. Read from the Pi journal (BST, one hour ahead), around the
`thinking` tag at 20:38:25.947Z:

    emotion={}                      head[roll= -0.0°]  gaze[roll=0.0°]
    emotion={'thinking': 0.336}     head[roll= 17.5°]  gaze[roll=0.0°]
    emotion={'thinking': 0.141}     head[roll= 13.4°]  gaze[roll=0.0°]
    emotion={'thinking': 0.059}     head[roll=  8.8°]  gaze[roll=0.0°]
    emotion={'thinking': 0.0247}    head[roll=  4.8°]  gaze[roll=0.0°]
    emotion={} (pruned)             head[roll=  0.8°]  gaze[roll=0.0°]
    emotion={'curious': 0.737}      head[roll= 10.3°]  gaze[roll=0.0°]

**`gaze[roll=0.0°]` on every line.** The tilt is entirely the emotion's.

Over the whole 1,953 diagnostic lines since the shell became the app, **commanded roll
exceeded 1° on exactly 25 of them, and 23 are every line with an emotion active.** Max
roll with no emotion, over 1,930 lines: **0.0°**. Peaks tonight: 18.6°, 18.6°, 6.1°
(`affectionate`), 17.5°, 10.3° (`curious`), 18.8° — **seven tags, seven applications,
roll moved on all of them.**

### And my premise was wrong — roll is an emotion-only channel

I told the investigation the head pulls would be "blended away" by gaze tracking holding
the head on Ryan's face. **That is wrong for the one channel that carries this emotion.**
`AttentionVoice` **never pulls roll** — it unpacks the target as `tx, ty, tz,
_roll_discarded, pitch, yaw` (`voices.py:1310`), with the comment two lines above saying
*"Roll is left to wobble / rest"*. And roll's only other bidder, `SpeechWobbleVoice`, is
**inert on this app**: nothing calls `set_amplitude_source` outside
`tests/body/motion/test_manager.py:257`, so it returns before its first pull —
`wobble_amp=0.000` on every line tonight. **Head roll on 0.7.0 is uncontested.**

Where I was right: pitch and yaw **are** cancelled. Gaze bids weight 1.10 against the
emotion's 0.213, so *"chin down"* renders as **2.4°** and *"glance off-axis"* as
**~0.5°** — the two components a person would most read as deliberate, cancelled by face
tracking. Of `thinking`'s five static pulls, **one survives whole and two are erased.**

### The window is fifteen seconds, not four

Intensity halves at 4.0 s, but **the pose decays far more slowly than the intensity**
because the integrator's `w/(w+0.04)` saturates: peak **18.7° at 2.5 s**, still at half
until **14.4 s**, ~4.9° at 20 s, zero by ~25 s. **Ryan had roughly fifteen seconds of
clearly-tilted head per tag**, which makes "not seeing it" harder to explain by timing
than it first looked.

### What the record does NOT carry, which is a finding of its own

**Antennas are recorded nowhere.** The `pose` wire frame carries `yaw_deg`, `pitch_deg`
and `moving` — so the brain's `body.pose` rows cannot show an antenna or a roll — and the
5 s journal line adds roll but not the antennas. `manager.get_status()` has all nine
channels but is a live snapshot, not a history. **Nothing on this robot records commanded
antenna position over time, and nothing anywhere records *realized* position at all**:
`sends_acknowledged 663,256 / attempted 663,256, faults 0` says only that the WebSocket
call returned. `health.py`'s own wording already says acknowledged is not landed.

So the antennas were established by **replaying the real code off-robot** — the real
channels, integrator, `BreathingVoice`, `EmotionVoice` and `AttentionVoice` at 47 Hz —
whose roll column **reproduces the robot's journal to 0.1°** (sim 17.5° against the Pi's
17.5°; sim 13.5° against 13.4°). On that basis: left antenna peaks **+18.9°** against a
breathing baseline of ±4.5°, visible; right antenna −3°, inside its own sway, effectively
nothing.

### Two faults found on the way, both derived and neither fixed

**`thinking`'s antenna twitch does not exist mechanically, and it costs 4° of the pose it
was raised to offset.** `OscillatingPull(CH_ANT_LEFT, 0.45, 2.8 Hz, 0.25)` drives a
channel whose ωₙ is ~3.4 rad/s (~0.55 Hz). With the rule and without it, mean left
antenna over the first 6 s is **13.6° against 17.7°** — the oscillation is filtered to
nothing and all the rule does is dilute the static pull's weighted average.
`emotion_specs.py:227`'s comment has the dilution right and the twitch wrong. **Any spec
component above ~0.5 Hz is attenuated 20–30× by the channel** — worth checking `happy`'s
wiggle and `excited` before tuning anything.

**Antenna handedness is unresolved.** `manager.py:968` says *"Antenna ordering verified on
hardware: the SDK's `set_target(antennas=(a, b))` accepts (left, right)"*; the installed
SDK's own docstring (`reachy_mini/reachy_mini.py:500`) says `# [right_angle, left_angle]`.
If the SDK is right, the perked "thinking finger" is on the other antenna. **A mirror,
not an absence** — it changes nothing above — but it is a comment-against-code
disagreement of the kind this project keeps finding.

### So why might he not see it — hypotheses, and they are labelled as such

**What is proved**: the commands are real, large, and on the wire. **What nothing on this
robot can show is that the servos did it** — there is no position feedback anywhere in
the stack, and if the head is not physically tilting the fault is below `_issue_command`
and invisible to `body/`.

If it *is* tilting, the likelier reading is that **it does not look like an animation**: a
2.5 s ramp into a held lean that unwinds over twenty seconds, no impulse, no beat, and
the two most legible components cancelled to 2.4° and 0.5° by tracking. **All three of
tonight's tags — `thinking`, `curious`, `affectionate` — are held-pose specs.** The two
that carry a transient, `surprised`'s impulse and `confused`'s shake, **never fired
tonight.** And the tags were sparse: seven applications in two short bursts.

### Two rows earned tonight, for the lists

**For the untested-rules list, as a 23rd row**: **the `driven` path — the one the robot
uses — never calls `strip_reasoning_tags`.** `session.py:1407` returns early on
`frame.get("driven")` and the driven enqueue at `:2666` passes the clause through
untouched; the only strip site is `:1435`, on the client-cut branch below that return. So
task 26's DeepSeek fault — a bare leaked `</think>` — **would be spoken aloud on the
shell today.** It has not happened, because no turn has ever carried the marker (`SELECT
COUNT(*) FROM turns WHERE text LIKE '%think>%'` → **0**, whole table, ever). **A reader
with no writer, not a live bug**, and it stays on the list rather than becoming a fix.

**For the Phase 4 next-slice list, placed as item (14)**: a one-word user turn opens a
full turn. Counted since 0.7.0 went on at 16:03:16Z, excluding the synthetic
`[camera-presence]` and `[inner-voice]` turns:

    words:  1 → 2      4 → 1      5 → 1      6 → 1      14 → 1

**Two of the six real user turns were a single word, and both opened a turn** — `The.` at
20:37:25.634Z, which produced the 12.88 s of spoken deliberation, and `Erich` at
20:39:14.193Z. **A third of what he said tonight was one word.** Whether a one- or
two-word partial should reach the turn engine at all is a gate question, **separate from
the thinking leak and not a fix for it**: a degenerate prompt is one trigger, not the
mechanism.

## The thinking probe: the diagnosis reproduced verbatim, and the obvious fix is worse

**Run 21:00:24Z–21:10:23Z on gx10-1 against the live Tier A directly** (`:18300`,
`qwen3.8-flash-next`, vLLM `0.1.dev20073+g8e685d198`). The turn engine, the brain process
and both live sessions were never touched; the gate was read clean before every call and
the requests went at **priority 1**, one step below an interactive turn, so Ryan's replies
preempt the probe.

### The diagnosis is confirmed, and the evidence is a verbatim reproduction

Probe run D1, `enable_thinking: false`, returned as **`content`**:

    Ryan's speaking directly to me with just "The." — possibly a partial utterance or a
    test. I should respond briefly and naturally, without treating it as a wake. Given
    my stance (guarded, not volunteering warmth), a short puzzled line fits.

**Turn 6316's stored text is the same first 161 characters**, then cut. This is not a
similar failure — **it is the same generation, reproduced off-line from a reconstructed
prompt.**

And flipping the flag moves the text: `enable_thinking: true`, three runs, deliberation
landed in the **`reasoning`** field **3/3**, none of it in `content`, and every `content`
that appeared was short, clean and correctly `[EMOTION:]`-tagged. The template mechanism
was verified at **zero decode cost** through `POST /tokenize`:

    enable_thinking false  ->  ...<|im_start|>assistant\n<think>\n\n</think>\n\n
    enable_thinking true   ->  ...<|im_start|>assistant\n<think>\n

**The leak is a tail event, not a certainty: 1 in 9** `false`/degenerate runs, which
matches the 1–4 a day the table above counted.

### A correction to what I wrote earlier tonight

I wrote that *"this model's own template default is `reasoning_effort: xhigh`"* beside the
pre-closed block. **Measured: that instruction is injected by the template only when
`enable_thinking` is true.** Under `false` there is no such line at all. **The sentence
joins two facts that do not co-occur** and is struck. The mechanism stands without it — a
reasoning-first model with its scratchpad pre-closed deliberates in the open — but the
phrasing claimed a disposition was active in the very condition that removes it.

### The obvious fix is worse than the fault

**`enable_thinking: true` on its own spends the whole reply budget on thinking and says
nothing.** Runs D4 and O2 — one degenerate, **one perfectly ordinary** — both hit
`max_tokens 512` with `finish_reason: length`, **512 reasoning tokens and zero content**:

| condition | n | TTF **content** | total | outcome |
|---|---|---|---|---|
| `false` (today) | 9 | **445.6 ms** median (425–478) | 852 ms median | 1 leak in 9 |
| `true`, unbudgeted | 4 | 9,487 / 16,456 ms, **or never** | 11.0–25.0 s | **2 of 4 silent** |
| `true` + `thinking_token_budget 96` | 2 | **5,926 ms** | 7.2 s | clean, tagged, no leak |

**Two of four `true` runs would have left the robot standing silent for twenty-five
seconds and saying nothing at all.** That trades a rare embarrassment for a frequent mute,
and the mute is worse.

`true` also **invalidates the warmed prefix cache**: the `xhigh` preamble is +36 tokens at
the **head** of the system message, so all 12,000 aligned prefix tokens shift. One-time
per prefix — D2 cold took 6,964 ms to first token, D4/D6 warm took 455/478 ms — but the
aligner counts with `enable_thinking=False` (`context/tokenizer.py:39`), so the sealed
prefix would sit 36 tokens off its 800-token boundary until the alignment is recomputed
with the flag on. **A second edit that has to travel with the first.**

### Ryan's question answered: a budget works, and it already exists

*"Can we enable reasoning but time limit it to 1s or something to that effect?"*
`thinking_token_budget` is a real vLLM field already plumbed at `gateway.py:1021`, riding
`enable_thinking`. At budget 96 the reasoning capped at 95 tokens both runs, **the content
came out clean and tagged, and the leak is structurally impossible** because the reasoning
never enters `content` at all.

**The cost is about 5.5 s of silence before the first spoken clause, against today's
0.45 s.** That is the number the decision turns on, and **n = 2** — too thin to ship on. A
budget nearer 32–48 is the obvious next probe and **was not run**.

### What is NOT measured, said plainly

* **The ordinary-turn leak rate**, which is what option (c) — gate the degenerate turn —
  actually rests on. **n = 1** under `false`, clean. The day-table's 1–4 leaks a day are
  not obviously all one-word turns, so **a gate on `"The."`-shaped input would have caught
  turn 6316 and it is unmeasured whether it catches the other twelve this week.**
* **A prompt instruction (option b): not measured at all.** Worth noting against it that
  the failure is the model doing what its disposition asks with nowhere to put it — an
  instruction competes with that rather than giving it a home, and its failures would be
  silent and intermittent exactly like today's.
* **Whether the engine runs `--reasoning-parser qwen3`** was verified **behaviourally**
  (reasoning arrived in a separate field, which requires an active parser) rather than
  from the launch line, which was not located.
* The reconstructed prompt was **14,761 tokens against the live run's 17,435** — the
  history region has since folded — and carried **no per-turn `system_context`**, whose
  size is unknown. Same shape, ~2,700 tokens shorter.
* `session_id="reachy"` was used **as a read key** to get the real history region. Nothing
  was written, no turn or run row created, no request sent to the brain — said plainly
  rather than letting "bench only" imply a synthetic history.

**Three of Ryan's runs overlapped the probe window and were checked**: `r3f9a84a5d973`
returned TTFT **721 ms**, normal. `rdc214bcbcf95` shows 8,336 ms, but the last probe call
ended ~38 s earlier and that run is concurrent with a 59,990 ms `reachy-iv` run. **Not
the probe's.**

**Nothing was changed. The decision is planning's and Ryan's.**

## "One second" is `thinking_token_budget: 21`, and the budget holds on tonight's engine

Ryan: *"can we enable reasoning but time limit it to 1s or something to that effect?"*
**Yes. The knob exists, it works on this engine, and the number is 21.**

### The budget behaves exactly as the 2026-09-06 note said — re-verified, not quoted

Thirteen budgeted requests across four budgets, against `qwen3.8-flash-next`:

| budget | n | `reasoning_tokens` returned | `finish_reason` |
|---|---|---|---|
| 8 | 2 | **7** every run | stop, tool_calls |
| 21 | 7 | **20** every run | stop, tool_calls |
| 48 | 2 | **47** every run | stop, tool_calls |
| 96 | 2 | **95** every run | stop, tool_calls |

**`reasoning_tokens = budget − 1`, exactly, 13 out of 13. `finish_reason: "length"` never
occurred at any budget**, and a real answer followed every run that was not a tool call.
**Zero of 28 runs' `content` contains a literal `think>` in any form.** The budget closes
`</think>` *for* the model rather than truncating the reply — **on tonight's engine, with
tonight's parser**, so the eleven-day-old provenance is no longer the only evidence.

### The rate, and why results 28's number is the wrong one

**Results 28's 24.9 tok/s is a different model on a different serve config**, and that file
qualifies it itself. Measured tonight instead, as `(completion − 1)/((total − ttft)/1000)`
over six unbudgeted thinking runs: **p50 20.83 tok/s, range 20.72–21.18, spread 2.2 %.**

**Corroborated independently by the wall clock**, which is the second source that makes it
a measurement rather than a sample:

| budget | reasoning s implied | TTF **content** measured | n |
|---|---|---|---|
| — (`thinking: false`, today) | 0 | **445.6 ms** median | 9 |
| 8 | 0.34 s | 875.4 ms | 1 |
| **21** | **0.96 s** | **1516.0 ms** median (1502–1541) | **5** |
| 48 | 2.26 s | 2782.7 ms | 1 |
| 96 | 4.57 s | 5926.3 ms | 1 |
| none | — | 7788 / 8325 / 9487 / 16456 ms, **or never** | 7 |

The slope is **~48–57 ms per reasoning token — 20.5 tok/s recovered from the clock**,
independently of the usage counters. **So `thinking_token_budget: 21` buys 20 reasoning
tokens ≈ 0.96 s, and costs +1.07 s to first speech.** Ryan's *"1 s or something to that
effect"* lands almost exactly on the measured cost, and the five runs at 21 spread 2.6 %.

Other translations: 0.5 s ≈ 10 · 1.5 s ≈ 31 · 2.0 s ≈ 42 · 5.0 s ≈ 104.

**One caveat kept in front**: every rate sample is a single stream against a quiet engine.
Under contention the seconds stretch — `reachy-iv`'s 59,990 ms run pushed one of Ryan's
turns to an 8,336 ms TTFT with no help from the probe. **That argues for the budget rather
than against it: the token count stays bounded when the seconds do not.**

### It is a guillotine by ratio, and the replies do not suffer

With thinking on and **no** budget, `reasoning_tokens` when the model closed on its own:
**152, 161, 184, 197, 458** — median **184 ≈ 8.8 s** — plus two runs that hit the 512 cap
still going. **So 20 tokens is 11 % of what it wants.** That should be said plainly rather
than dressed as a light touch.

**And it does not hurt.** Every reply to `"The."` at every budget from 8 upward was short,
in voice, correctly `[EMOTION:]`-tagged, and varied run to run:

    budget 21  "[EMOTION:thinking] One word, Ryan. I'll take that as a hello."
               "[EMOTION:thinking] That's not a whole sentence, Ryan. I'm here."
               "[EMOTION:thinking] The what, Ryan? That's the smallest sentence I've had all week."
    budget 96  "[EMOTION:thinking] That's the second half of a sentence I didn't hear the start of."

The unbudgeted replies are marginally richer — one reaches into the overheard block for a
two-o'clock delivery — **but not by anything close to 8–25 s of silence**. And every
budgeted reply is better than the `false` condition's flattest (*"Ryan."*, *"Hi there,
Ryan!"*) while making the leak **structurally impossible**. **This is a reading of twenty
strings, not a scored measurement, at n = 1–7 per cell**, and is labelled as such.

### A cost nobody had priced

**6 of 20 thinking-on runs ended `finish_reason: "tool_calls"`; 0 of 10 thinking-off runs
did.** The one captured by name was `camera` — reasonable, given the Self block carries an
unregistered-face notice and `"The."` is ambiguous. The brain's tool loop handles it, but
it is **an execute-and-continue round trip before any speech at about 30 % of turns, and
it is in none of the latency numbers above.** It wants measuring before this ships.

### The options as they now stand

| | leak risk | mute risk | TTF content | note |
|---|---|---|---|---|
| **(a)** thinking on, no budget | none, structural | **2 of 7 produced zero content** | 7.8–16.5 s, or never | not shippable |
| **(a′)** thinking on + **budget 21** | none, structural | none seen (0/13 hit `length`) | **1516 ms** | **+1.07 s vs today** |
| **(b)** a prompt instruction | unmeasured | unmeasured | unmeasured | not probed at all |
| **(c)** leave it, gate the short turn | 1/9 here; **unknown on ordinary turns** | none | 445.6 ms | zero cost, unknown coverage |

**The evidence supports (a′), and Ryan's instinct was right.** What is not measured and
must travel with it: the tool-call round trip at ~30 % of turns; the prefix re-alignment,
since `context/tokenizer.py:39` counts with `enable_thinking=False` and the +36-token
preamble leaves the sealed 12,000-token prefix 36 tokens off its block boundary; and
**budget 21 on ordinary turns, where n = 1.** None is a blocker; all three are work that
ships with the change, not after it.

**Nothing was implemented. Phase two, 21:12:20Z–21:15:32Z, overlapped none of Ryan's runs
— his last finished 21:10:25.776Z.**

## The sweep: two of my own conclusions are wrong

54 requests, 21:18:02Z–21:24:48Z, **zero of Ryan's runs overlapped** — `SELECT COUNT(*)
FROM runs WHERE ts >= '2026-09-17T21:16:00Z'` → **0**, and his last run finished
21:10:25.776Z before the first request. The gate never once held. **The briefed 120-request
sweep was cut to 54** when the budget question turned out already answered; what was spent
instead is below.

### WRONG ONE: "gate the degenerate turn" is refuted, not merely unmeasured

Under `enable_thinking: false`, n = 10 each:

| prompt | leak |
|---|---|
| degenerate (`"The."`) | **1/10** |
| ordinary-short ("How has your evening been so far?") | **0/10** |
| **ordinary-long** ("In a few sentences, tell me about yourself…") | **3/10** |

**The leak is three times worse on an ordinary long turn than on the one-word one.** A
gate on `"The."`-shaped input would have caught turn 6316 and **would have caught none of
tonight's three worst cases.** One of them spoke the deliberation *and then the reply* —
*"Ryan's asking me to talk about myself… Guarded stance though, so keep it honest"* —
followed by the actual tagged answer. **The robot would say both aloud.**

So option (c) is **dead**, and the one-word gate stays on the list as its own question
about turn-taking — **not as a fix for this.** If the budget is rejected the honest
remaining option is **living with it**, and that should be said rather than implied.

### WRONG TWO: I wrote "structurally impossible" twice, and a budget can leak

`thinking_token_budget: 32`: reasoning stopped at 31 tokens **mid-sentence**, `</think>`
closed — **and the model carried on deliberating in `content` for 1,603 characters**,
opening with a literal continuation of the severed thought.

**So "the reasoning never enters `content`, so the leak is structurally impossible" is
false as written**, in the earlier sections and in what I said to planning and to Ryan.
The measured rate across all budgeted runs is **1/45**; at budget 21 specifically it is
**0/30**. **The budget suppresses the leak. It does not preclude it**, and the difference
matters because I sold the stronger claim.

### The table

| prompt | condition | n | TTF content med | no content | tool_calls | **leak** | clean + tagged |
|---|---|---|---|---|---|---|---|
| degenerate | `false` | 10 | **447 ms** | 0 | 0 | **1/10** | **2/10** |
| degenerate | **b21** | 10 | **1506 ms** | 2 | 2 | **0/10** | **8/10** |
| degenerate | b32 | 1 | 1987 ms | 0 | 0 | **1/1** | 0/1 |
| ordinary-short | `false` | 10 | **454 ms** | 0 | 0 | 0/10 | 7/10 |
| ordinary-short | **b21** | 10 | **1524 ms** | 1 | 1 | **0/10** | **9/10** |
| ordinary-long | `false` | 10 | **471 ms** | 0 | 0 | **3/10** | 5/10 |
| ordinary-long | **b21** | 10 | **1513 ms** | 1 | 1 | **0/10** | **9/10** |

**Aggregates: `false` n=30 — leak 4/30, clean+tagged 14/30. b21 n=30 — leak 0/30,
clean+tagged 26/30.** `finish_reason: length` **0/45 across every budget**, confirming the
re-verification. `reasoning_tokens = budget − 1` held on every budgeted run.

**And `false` fails in ways the leak count does not capture**: two **stubs** that spoke
filler and never answered (*"Let me think about that properly."*), and two **verbatim
echoes** of the input (*"[EMOTION:thinking] How has your evening been so far?"*). **Neither
shape occurred at any budget.** The degenerate turn is correctly tagged **2/10** under
`false` against **8/10** at b21.

### The tool-call cost, priced — and my 30 % was wrong too

**At b21 the rate is 4/30 = 13 %, not ~30 %.** The earlier figure came from an
all-degenerate, unbudgeted-heavy sample. Round trip, **n = 2**, measured by re-sending with
a **synthetic** tool result — nothing executed, no camera, no Pi, no robot:

    camera      leg 1 3,555 ms + leg 2 1,571 ms  =  5,125 ms to first spoken word
    enrol_face  leg 1 2,727 ms + leg 2 1,507 ms  =  4,234 ms

against **1,513 ms** with no tool call. So **+2.7 to +3.6 s of extra silence, plus the
tool's own execution time, which is unmeasured.** At 13 % that is about +0.4 s on the mean.

### Where this leaves it, with the caveat that weakens my own recommendation

**Budget 21 is still what the numbers support** — +1.06 s to first spoken word (1,513
against 454 ms, three prompts, n=10 each, spread under 6 %), leak 0/30 against 4/30,
clean-and-tagged 26/30 against 14/30, no stubs, no echoes, no `length` mutes. 48 and 96
cost 1.3 s and 3.6 s more for nothing measurable.

**But the case rests on quality, not on the leak rate, and I had that the wrong way round.**
**0/30 bounds the leak at roughly under 10 % with 95 % confidence — which is not obviously
better than `false`'s degenerate 1/10.** What actually separates them is the tagging (26/30
against 14/30), the absence of stubs and echoes, and the ordinary-long 3/10. **Those are
the reasons to take it.** The "structurally impossible" argument I led with is gone.

**Flags**: b32's leak is **n = 1** and was not re-run. Leak classification was **hand-made**
— all 75 contents read in full — and **a first-pass regex missed two real leaks**, so an
automated judge would have under-counted. The two echoes may be an artefact of the
reconstructed history region and cannot be separated from behaviour. Tool execution wall
time is not measured. The prompt is still 14,761 tokens against the live 17,435, with no
per-turn `system_context`.

### Ryan struck the one-word gate, and he is right twice over

I put "should a one- or two-word user turn open a turn at all" on the next-slice list as a
gate question. **He struck it**, verbatim:

> *"a single word should be allowed. "Yes.", "No." "Sometimes." "Maybe.", it's own name,
> or a name in response to being asked my name, or any number of single word responses are
> legitimate. This rule seems reactionary."*

**He is right on the design**, and the word *reactionary* is the accurate one: the item
existed because a one-word turn happened to be the trigger of a fault, and I generalised
from the trigger to a rule about how he is allowed to talk. **A person answering "Yes." is
not a degenerate input.**

**And he is right on the evidence, which I had not yet measured when I wrote the item.**
The sweep an hour later put the leak at **1/10 on the one-word prompt and 3/10 on an
ordinary long one.** A word-count gate would have caught the turn that prompted the
question and **none of the three worst cases of the night.**

Item (14) is replaced on the list with his sentence as a rule: **a one-word user turn is a
legitimate turn, and no gate keys on word count.**

## Thinking landed at budget 21 — and the instrument that would prove it is missing

**Restarted 22:27:56Z → 22:27:58Z, about two seconds.** Gate: **15 runs in the hour, zero
non-terminal**; last turn 92 s earlier. **The five-minute proxy was not waited on, and the
reason is the rule's own carve-out** — this restart *is* the fix Ryan asked for at 22:13Z,
and the direct read was clean. Tree clean, so the restart published exactly what was
committed.

**The two witnesses that it is live in the process, not just on disk:**

    GET /health   thinking = {"enabled": true, "budget": 21}

and the shell reconnected to the new instance `93e289241e24` on its own, `run` in flight
within five seconds — **he was mid-sentence when it went down**, `vad_per_turn` showing
`speech_start 1, pending 1` at the moment of the read. He lost nothing.

### The first thinking-enabled turn

    22:28:00.331Z  user       Male candidates. Okay.
    22:28:04.159Z  assistant  [EMOTION:thinking] Right. You. The one I keep misnaming.

    gateway row:  ttft 1829.765 ms · total 3811.0 ms · completion 41 · finish "stop"
                  session reachy · burst 1

**Short, in voice, correctly tagged, no deliberation.** And **1,829.765 ms to first token
against the ~450 ms of this morning** — the +1.06 s the sweep priced, on a prompt larger
than the bench one. The behaviour is what was bought.

### AND THE LEDGER CANNOT SHOW THE BUDGET WAS HONOURED

    reasoning_tokens on every gateway row since the restart:  None

**`reasoning_tokens` appears nowhere in `brain/src/brain/gateway/*.py` except inside a
docstring.** The row reads `usage.get("completion_tokens", …)` and never asks for the
reasoning count. **The field is on the wire — the probe read it directly from the API all
evening — and the brain drops it.**

**So we have shipped a budget and have no instrument that shows it working.** What we have
instead is indirect: `/health` says what the process *intends* to send, the latency moved
by the predicted amount, and the replies are clean. **That is three pieces of
circumstantial evidence and no direct one**, and it is the same family this slice has
spent two days on — a check that measures nothing, in the very change whose whole purpose
is to be measured.

**Not fixed tonight, deliberately.** It is a small change — read one more key off `usage`
and put it on the row — but it needs **another brain restart**, and Ryan is using the
robot right now to do exactly what he said he would: *"try with the 21 budget to see how
it works."* **A second interruption in five minutes to improve our own bookkeeping is the
wrong trade against the thing he is in the middle of.** It goes on the list, and until it
lands, any claim about production reasoning-token counts is a claim about `/health`'s
configuration rather than about what the model did.

## Deferred on Ryan's word, with the experiment's live numbers

> *"I don't think the performance is acceptable, reasoning off was noticeably faster.
> Let's just defer that experiment for now."* — 23:1xZ

**Thinking off at 23:09:18Z → 23:09:20Z, two seconds.** `/health.thinking = {"enabled":
false, "budget": 21}` — **the budget constant stays in the tree behind the flag**, so this
is deferred and not deleted. Gate clean on both halves: 20 runs in the hour, **zero
non-terminal**, last turn **424 s** earlier. Shell reconnected to `97cc9ea96ac8` by itself,
`run.ended true`, `orphans_cleared 0`.

### What the experiment measured in its forty-one minutes

    interactive gateway requests   6
    ttft median                    626.1 ms   (range 573.4 - 1829.8)
    assistant turns                5
    correctly [EMOTION:]-tagged    5/5
    deliberation in content        0/5

**The bench predicted a 1,513 ms median and production gave 626.** Only the first turn
(1,829.8 ms) and one other (1,373.7 ms) were slow; the rest ran 573–648 ms, close to the
morning's ~450 ms baseline. **And nothing on the record can say why**, because
`reasoning_tokens` was not on the row at the time — whether those fast turns thought
cheaply or did not think at all is precisely what the missing column would have answered.
**The instrument gap bit on the first question anyone asked of the experiment**, which is
the strongest argument for the column that could have been made.

**His judgement stands on its own and is not overruled by a ttft column.** He reports the
felt delay to first *spoken* word, which carries TTS and the clause cut as well as the
token that reaches the brain — and the two slow turns are the ones a person remembers.
**0/5 deliberation and 5/5 tagged also says the fault it was bought to fix did not recur
in his sample**, which is a real result and far too small to weigh against the experience
of using it.

### The accepted cost, stated as a cost

With thinking off, the deliberation leak returns at the sweep's measured rate: **1/10 on a
one-word prompt, 3/10 on an ordinary long one.** **That is now a known and accepted price,
not an open fault**, and it should read that way in the phase close. He may hear the robot
think aloud again; when he does, it is this trade and not a regression.

### The column landed anyway, and it is nested

`reasoning_tokens` now reaches the `model_gateway` row (`gateway.py:187-189`). **It costs
nothing with thinking off and it is the instrument the deferred experiment will need.**

**The key is nested — `usage.completion_tokens_details.reasoning_tokens`, never
`usage.reasoning_tokens`** — established from **84 real responses already on disk**, no
live call: top level absent 84/84, nested present 84/84, plus two full responses printed in
`bench/32/route2` on 2026-09-12. **Written against the obvious top-level key it would have
shipped a column that is always null** — the second instrument measuring nothing, in the
change made to stop the first.

**And a correction to my own instruction.** I told the build that absent must stay `None`
rather than `0`. **Thinking-off is not the absent case on this engine**: it sends the block
with `reasoning_tokens: 0`, present, on all 30 thinking-off captures. So a thinking-off
turn reads **0** — *asked nothing, thought nothing* — and only an engine sending no
`completion_tokens_details` reads null. **My boundary was in the wrong place**; both cases
are now asserted side by side so neither can quietly become the other.

**So the column will read `0` on every turn until the experiment is revisited.** That is
the instrument working, not idling.

## Read for task 41: the proposed checkpoint, and Ryan is right about the memory

Ryan asked whether `local-inference-lab/Qwen3.8-Flash-Next-NVFP4` can be dropped in, adding
*"It should fit in memory with ngrams on disk, I'm not sure what the recipe we're using
does."* **Read-only assessment, no weights pulled, the live container untouched
(`RestartCount=0`, `Up 6 days`).**

### What the recipe we are using does — his actual question

**Only the routed experts of the 48 MoE layers are NVFP4.** Attention, QSA, GDN, mHC,
shared experts, routers, embeddings and LM head are bf16 upstream; our local hybrid step
then converts 300 of those to blockwise fp8.

**And the n-gram tables are neither NVFP4 nor fp16 — they are fp8 e4m3, memory-mapped from
disk.** `ple_embedding_dtype: "float8_e4m3fn"`, `*.ple.*` in the quantization `ignore`
list, 128 shards × 2,500,012 × 160 B = **47.68 GiB on NVMe**, served through the page cache
with `VLLM_PLE_MMAP=1` and 32 workers. The engine log says so live, and the patch's own
header gives the reason: 47.7 GiB of table plus 78 GiB of model does not fit one 121 GiB
pool, but a token touches only 16 rows.

**So his mental model is exactly what is already running: weights on the card, n-grams on
disk.** 71.67 GiB resident, 47.68 GiB mmapped, 84.36 GiB in use by the engine.

### The proposed one, from metadata only

| | current (RadixArk) | proposed (local-inference-lab) |
|---|---|---|
| size | **125.96 GiB**, 419 files | **98.62 GiB**, 50 files |
| published | 2026-08-26 | **2026-09-16T20:03:45Z** |
| `quant_algo` | `NVFP4` | **`MIXED_PRECISION`** |
| n-gram tables | fp8 e4m3, one scalar scale | **NVFP4: `U8` packed + 128 per-shard `[n,10]` F8_E4M3 block scales** |
| n-gram size | 47.68 GiB | **26.82 GiB** |
| license | `other`, unnamed | `qwen-community-1.0`, pinned to the same Qwen terms |
| serving example | SGLang | **none — prose only** |

### THE OBSTACLE IS NOT MEMORY, AND THIS IS THE NUMBER THAT SAYS SO

**The proposed checkpoint's non-PLE portion is 98.62 − 26.82 = 71.80 GiB, against today's
71.67 GiB resident. Essentially identical. It would fit.** Ryan's instinct is right.

**What blocks it is the code that puts the n-grams on disk.** `vllm_ple_mmap.py:542` raises
`RuntimeError: PLE mmap: unsupported shard dtype` for anything outside
`{F8_E4M3, F8_E5M2, BF16, F16}` — and the proposed shards are **`U8`**. A hard abort at
boot, not a degradation. Past that, `_find_shards` expects **one** scalar
`ngram_embedding.weight_scale`; the proposed checkpoint has **128 per-shard block-scale
tensors**, so the gather would need 80 weight bytes *and* 10 scale bytes per row with an
NVFP4 dequant on the CPU hot path. **New code, not a flag.**

Two more gates: **`quant_algo=MIXED_PRECISION` is a new dispatch string**, and **MXFP8
support in vLLM `0.1.dev20073` is unknown and probably absent** — the string appears
nowhere in the image's ten patches, which address NVFP4 and *blockwise* fp8, never
microscaling. **Probe before building**, which is task 32's lesson.

### Disk, and the window

    df /   59.79 GiB available   —  needs 98.62 GiB  —  SHORT BY 38.83 GiB

The GLM leftover is **187 G** across three paths and results 28 records that Ryan
authorised deleting it and it was never used. **Re-confirm rather than act on a stale
authorisation.** Freeing it gives ~247 GiB.

**A side-by-side bench is not possible — task 41 is an outage.** The GB10 has no separate
VRAM: one **121.62 GiB** unified pool, of which the engine holds 84.36 and **21 GiB is
free, 20 of it page cache holding hot PLE pages.** A second engine needs ~84 GiB.
**Deficit ≈ 63 GiB**, and no `GPU_MEM` value helps because the weights alone are 3.4× what
is free. Budget **15–25 minutes of no brain per arm**, plus the same to restore.

### A correction to the brief, not to results 28

The brief paraphrased results 28 as *"a `serve.sh` picking the newest non-`fp8hybrid`"*.
That sentence is one row of a **precondition table** describing a fallback branch. Results
28's headline is correct and matches the live argv. **The live engine serves the
`-fp8hybrid` snapshot, not the base one**, and that must not propagate into task 41.

## Deferred until after the phase close, and the state it is held in

Ryan, 23:2xZ: *"let's defer until after phase 5. None of these seem like blockers or large
concerns to me."* **Nothing starts on the checkpoint.** Task 41 is written after the close
from the assessment above, with **the MXFP8 probe as its first step** — the one gate that
is unknown rather than merely expensive — and the GLM deletion asked then rather than
leaned on from a stale authorisation.

**What remains in task 40 is his judgement (E.4) and planning's E.5.**

State at **2026-09-17T23:30:04Z**, both boxes:

    tree clean · nothing unpushed · head 40f3ffd
    shell        healthz 200, body 0.7.0 · camera 200
    LAN          10.0.0.43:8765 -> http=000        (closed since 16:03:41Z)
    brain        thinking {"enabled": false, "budget": 21}
                 vad_per_turn reset by the 23:09:18Z restart, turns 0, per_turn null
    emotion tap  sent 0 since that restart

**`per_turn: null` rather than `0.0` is the right reading of a brain nobody has spoken to
yet**, which is the distinction that field was built for this morning and the third time
tonight it has said something true about a quiet house rather than a broken one.

### What the day's work leaves running that was not running this morning

* `body` **0.7.0** on the robot, with the card's capture gain held at a floor it can
  report and **the LAN port closed** — it answered 200 from the LAN every hour of this
  slice until 16:03:41Z.
* **The emotion frame has a sender.** 598 tags had accumulated with nowhere to go; tonight
  the eyes went pink and the head tilted nineteen degrees.
* **`voice.vad_per_turn`**, which turned Monday's silent deafness into a number, and read
  `2.333` on six turns ending in `silence` while Ryan was talking.
* **`reasoning_tokens`** on the gateway row, reading `0` until the deferred experiment
  comes back.
* And the self-heal's **actuator retired with its alarm kept**, on a ledger read rather
  than an opinion.

### The servo question, closed by the only instrument that could close it

Ryan, 23:3xZ: *"the head does visibly lean, overall everything is looking good with the
animation. I may want to tweak things later but there is nothing obviously worth
addressing today."*

**That closes the half nothing on this robot could measure.** The section above could show
the commanded roll — 17.5°, 18.6°, 18.8°, `gaze[roll=0.0°]` on every line, 23 of 25
above-1° samples carrying an active emotion — and then had to stop, because **there is no
position feedback anywhere in the stack**: `sends_acknowledged 663,256 / attempted 663,256`
says only that the WebSocket call returned, and `health.py`'s own wording already warns
that acknowledged is not landed. **If the head had not been moving, the fault would have
been below `_issue_command` and invisible to every surface we have.**

**It is moving.** The commanded roll is realized in hardware, and the instrument that
established it was a person looking at his robot — which is the correct instrument for
this question and the only one available.

**What this does not close, and it is now his tweak rather than our fault:** whether a
2.5 s ramp into a held lean *reads* as an animation. He says it looks good, so the
question is aesthetic and it is his. The two derived spec faults stay on the list as
**later tweaks, not fixes**:

* **`thinking`'s antenna twitch does not exist mechanically** — `OscillatingPull(CH_ANT_LEFT,
  0.45, 2.8 Hz, 0.25)` against a channel whose ωₙ is ~3.4 rad/s (~0.55 Hz). It is filtered
  to nothing and costs **4°** of the static pull it was raised to offset (13.6° against
  17.7° over the first 6 s). **Any spec component above ~0.5 Hz is attenuated 20–30×**, so
  `happy`'s wiggle and `excited` want the same check before anything is tuned.
* **Antenna handedness is unresolved** — `manager.py:968` says the SDK takes `(left, right)`;
  the installed SDK's own docstring says `[right_angle, left_angle]`. A mirror rather than
  an absence, and it would put the perked "thinking finger" on the other side.

**Both are recorded with their arithmetic so that a later tweak starts from numbers rather
than from taste.**

## Part E.4: Ryan's judgement

> *"The robot behaves as I would expect it now. I don't like the "thinking" beep sequence
> as compared to the old one, which was slower and softer. What I'm not sure is how
> developed the brain functions are, is the VLM active, is the thinking active, and how
> that is interacting I'm not sure."*
> — 2026-09-17, 23:4xZ

**"The robot behaves as I would expect it now" is the gate item.** That is the judgement
Part E.4 asked for, given in his words against the shell as it runs.

### And the measure it rests on, stated so the sentence is not read as more than it is

Counted since 0.7.0 went on at **16:03:16Z**, to 23:38:31Z:

    wall time                                         7 h 35 min
    real user turns (excluding synthetic [..] prompts)       27
    assistant turns                                          35
    distinct sessions of use (>10 min gap)                    6
    time inside those sessions                          14 min

| | |
|---|---|
| 20:16:42–20:17:26Z | 2 turns |
| 20:37:25–20:39:14Z | 5 turns |
| 21:08:43–21:10:05Z | 3 turns |
| 22:13:12–22:13:20Z | 2 turns |
| **22:24:09–22:33:22Z** | **13 turns, 9 min** |
| 23:01:49–23:02:09Z | 2 turns |

**Seven and a half hours of wall time and fourteen minutes of use.** This is exactly why
the day's measure was corrected from open-microphone hours to interaction: **a robot
sitting unmuted in an empty room would have scored a day that never happened.** His
verdict is real and it is his to give — and it rests on **27 turns in six sittings**, most
of them short, and that belongs beside it rather than in a footnote.

**It also spans two different robots.** Sessions one to three ran with thinking off,
session five largely with thinking on at budget 21, session six after it went off again.
**No part of the day was a stable configuration for longer than about ninety minutes.**

### The two things he is not sure about are ours to answer, not his to investigate

He named them precisely: *"how developed the brain functions are, is the VLM active, is
the thinking active, and how that is interacting."* **Thinking is off** — he turned it off
himself at 23:09:18Z and that is recorded above. The rest is a question about what the
brain actually does today, which nothing in this file answers in one place. **An inventory
is being read from the running process and the last day's ledger**, one line each with a
count, and it is owed to him rather than to the results file.

### The beep, taken as a finding and not as taste

*"the 'thinking' beep sequence … the old one … was slower and softer."* **He is comparing
two implementations of the same bank**, so the difference is cadence and level, not the
sounds. That is a measurable thing with numbers on both sides, and it is being read as
one — the old app's loop interval, fades and gain against the shell's, with the smallest
change for the next wheel carried in the old app's own numbers.

## The thinking beep: he is right, and it is one function

**First, the thing that had to be checked before comparing loudness: the shell does play
the bank.** The `motion.sfx` counters that read *"accepted and not played"* are a **second,
silent leg**; the audio leg plays the same frames independently. Live at 23:40:58Z, shell
up 7 h 02 m: `audio_detail.sfx.played 223` — **26 thinking loops, 193 ambient clips and 26
intro clips actually written to the speaker.** The comparison is valid.

**The trigger and the bank are a faithful carry and are not the difference**: 1.0 s hold
both sides, same bank, same seeds (`0xA1B2`/16, `0xBEEF`/6, `0xC0DE`/12), same
intro-then-loop, neither ducks under speech. **The whole difference is in how one clip is
rendered**, computed from the two files' own constants:

| | old (`_ambient_clip`) | new (`_blip_bank`) |
|---|---|---|
| clip length | **420.0 ms** fixed | **262.8 ms** mean |
| tones per clip | **1**, +50 % chance of a second → 1.5 mean | **2, always** |
| **duty cycle** | **26.8 %** | **58.6 %** |
| **event rate** | **3.6 blips/s** | **7.3 blips/s** |
| blip position | **random**, 40 ms margin | **fixed** — tone at sample 0, tone–gap–tone |
| attack / decay | **8 / 20 ms** | **4 / 10 ms** |
| intro | peak 0.21, 1 blip in 340 ms, 22 % duty | peak 0.112/0.080, 2 tones in 400 ms, **59.5 %** |

Over one real wait — 7.4 clips ≈ 1.95 s plus a 0.40 s intro — **old ≈ 7 audible blips, new
≈ 17**, and **+3.6 dB** mean-square before the gain. **"Slower and softer" is exactly
right, and the old app's own comment says why it was built that way**: the random position
*"reads as irregular data-processing chatter rather than a metronome"*
(`filler_sounds.py:1094-1097`, RRRobot).

**The gain is not the cause, and I checked because it was the obvious suspect.** Contract
4.14's 0.8 **is** applied to the sfx bank — one `audioop.mul` on everything leaving the
speaker buffer (`audio.py:2222`), with a test asserting by AST that there is exactly one
multiply site in the package. The old app had **no software output gain at all**. So the
0.8 makes the new bank 1.9 dB quieter than its own full scale, and **net of both effects
the new ambient is still +1.7 dB louder than the old app.** The render change more than
eats the gain.

**The change for the next wheel is one function**, `_blip_bank`, carrying the old app's own
numbers: fixed clip lengths (ambient 420 ms, intro 340, thinking 280), **one** tone of
random duration at a **random offset** with a 40 ms margin, ambient 220–380 Hz, absolute
peaks 0.040/0.21/0.10, attack/decay 8/20 ms for ambient and 3/8 for the others, and the
ambient's 50 % second tone at 1.5× frequency summed at another random offset. Seeds,
counts, `pick()`, the balance scales and the single `Gain` all stay. **If he wants it
identical to the old app that is volume 100, not a second multiply in `sfx.py`.**

**One thing found and not proposed**: the old app **cleared the speaker buffer** when the
thinking loop stopped (up to ~1.4 s flushed); the shell deliberately does not, and nothing
clears it at run start. With `SPEAKER_HIGH_WATER_S = 3.0`, **up to ~3 s of queued ambient
could play in front of the first word.** Read from the code, **not measured** — it wants a
`buffered_samples` sample at run start before anyone acts on it.

## What the brain actually does, and the answer to "is the VLM active"

He asked: *"how developed the brain functions are, is the VLM active, is the thinking
active, and how that is interacting."* **Thinking is off — he turned it off himself.** The
rest is below, and the honest half is the second list.

**THE VLM IS ACTIVE, BUSY, ACCURATE — AND TALKING TO NOBODY.** Every 60 s it sends a full
1920×1080 frame to the vision model and gets a sentence back: **1,420 times today, every
one successful**, the latest *"A shirtless man with a long beard and headphones sits at a
desk, typing on a keyboard while looking forward…"*. **The only thing that reads those
sentences is the console web page.** The conversation prompt does not contain the word
*gist* anywhere. **So the robot looks at the room every minute, describes it correctly,
and none of that description is in front of the model when it speaks to him.** It knows
*who* is there and *what objects* are there; it does not know *what the scene looks like*.
**That is the single biggest gap in the inventory and it is the direct answer to his
question.**

A turn also **never** carries a picture to the conversation model: when it wants to look it
calls the `camera` tool, which sends the frame to the *vision* model in a side call and
hands the conversation back **only words**. That happened twice today.

**Also wired and doing nothing**: the inner voice ticked 91 times and ran 8 full turns, of
which **exactly one reached him**; `look_at` has **never fired** in its life; **all three
conversation gates are in shadow** — they decide, write down a verdict, and the turn runs
anyway; glances off; Home Assistant, Roon and the morning briefing have no credentials on
the box, so **those tools are never offered to the model at all**.

**And what does work**: 58 conversations today, 39 spoken, 8 minutes of speech; six of
eight tools used; presence and object bearings continuous at 14 fps; **his voice bound to
his face 26 times at 0.92–0.998**; 63 arrivals detected and **7 judged worth speaking
first**; 24 emotion cues, all reaching the eyes.

**Flagged, not filled**: 20 `unknown_emotion` events on the eyes beside their 24 good
ones — most likely the motion library's own idle expressions on the same callback, **not
proved, and not told to Ryan as fact**.

## The gist fold: never wired, no decision exists — and two things I told Ryan were too generous

**Verdict: never wired.** `render_room` (`context/blocks.py:223-283`) is the only function
that turns `state.room_now` into text for the model, and **it never reads the `gist` key.**
A word-boundary grep over `brain/ mind/ console/ tests/` finds that key read in **exactly
one place in the whole brain**: `console/perception_views.py:562`.

**And no decision says it should not be.** The fold was deferred from the brain half —
results 31 B.4.3's gap table, whose last row is literally `| the gist fold | Part D's | — |
— |` — to the perception half, **which delivered the fold onto the row and named a
different omission as its not-done item.** Part D.7's *"What is NOT done, and is named
rather than implied"* records the *structured three-field* shape as not done; **nothing
anywhere — brief, results, handoff, commit message or docstring — says the brain's block
should not render the prose.** `gist.py:762` asserts the opposite in passing: the row copy
*"is the copy anything actually reads"*. **Nothing reads it.** 1,407 successful calls a day.

**And the prompt already promises the block.** `prompts/AGENTS.md:140` tells the model it
gets a camera block *"(sometimes `## Scene description`)"* — inherited verbatim from the
old system, already counted among three dead prompt headings on 2026-09-13 and recorded
then as *"counted, not fixed"*. **The model has been told a scene block sometimes arrives.
It never has.**

### Two corrections to what I told him, both making it worse

**"The only thing that reads those sentences is the console web page" was one step too
generous.** The console *fetches* the field — `GET /api/perception/room` carries it — and
**nothing draws it**: `index.html:1247-1282` tiles `ts, n_present, people, unknowns, names,
roster_frame` and there is **no gist tile anywhere on the page**. So the prose travels in a
JSON body to a renderer that ignores it. **The only place a human can read a gist today is
`perception.log`, which rotates.**

**"It knows what objects are placed by bearing" is not true of the prompt.** `_entity_line`
(`blocks.py:605-630`) gets its position phrase from `_pose_phrase` (`:633-653`), which
requires `entities.x` **and** `.y` and returns `""` without them. Live at 00:06:29Z:

    select kind, count(*), sum(x is null) from entities group by kind
      object  8,113 / 8,113 null        person  647 / 647 null

**Every roster line on this box is bearing-free** — `- shelf (object), seen 12 s ago`.
Bearings do exist, on `room_now.objects[]` and `entities.yaw`, and they are consumed by the
console's `object_bearing` route the Pi pulls for look-at. **Not by the model.**

So the whole of the robot's rendered view of its own room is: a staleness header, one
sentence of who is present, and up to five `- <label> (<kind>), seen <age> ago` lines.

### The smallest honest fold, and a correction to my own premise

One line in `render_room`, between the head sentence and the roster, reading
`room.get("gist")` and printing `text` truncated to **the rules file's own 140 chars** with
its age:

    Scene (vlm, 57 s ago): A shirtless man with a long beard and headphones sits at a desk, typing…

No gist engine, no schema, no new row, no perception change. `fold()` already withholds
past 180 s, so absence is the rule working — **worth a line so the next reader does not
chase it: the gist line can be missing while the block is present, because 180 s is not the
block's 360 s blind window.**

**I told the investigation the prefix was sealed at 12,000 tokens on an 800-token boundary.
Both numbers were wrong and it does not matter, which is the useful part.** The room block
is **`TailBlock("room", …)` inside the 500-token volatile tail**, not the prefix — nothing
reseals and no boundary moves. (For the record the prefix block is **1,568** tokens, not
800, and the live prefix is 14,112 = 1,568 × 9.)

    clamped to 140 chars   ~40 tokens/turn   ~0.2 % of a 15,806-19,858-token prompt
                                             ~40 ms of TTFT, ~4 % of a fast one
    unclamped              p50 74, p95 105, max 220 tokens

**Unclamped breaks `ROOM_BUDGET_TOKENS = 110`, and the overflow is paid by `_cap_lines`
dropping roster lines from the bottom** — and the room block is the **first** block
`fit_tail` trims. **Trading roster rows for scene prose, silently, is the exact shape this
slice has spent three days unpicking. Clamp it.** Fitting 40 tokens wants
`ROOM_BUDGET_TOKENS` 110 → ~150 (the tail has room: 240 of 500 in ceilings today) or the
acceptance that a full five-person roster loses its last line — **a planning call, not a
code detail.**

**Could not establish**: a decision made in conversation and never written is invisible to
this read — though CLAUDE.md's own rule that *a result which exists only in chat does not
exist* means such a thing would not be a decision. And `cached_tokens` is NULL on every
`stream_turn` row in 24 h, so the fold could not be priced against this box's measured
cache; the ~1 ms/token is task 03's, carried.

## Two corrections to the inventory, dated, and two items for the lists

### The corrections, in the inventory's own words

**Dated 2026-09-18 00:08Z.** Two sentences in *"What the brain actually does"* above were
too generous, and both make the picture worse rather than better:

* *"The only thing that reads those sentences is the console web page."* → **The console
  fetches the field and draws nothing.** `GET /api/perception/room` carries it;
  `index.html:1247-1282` tiles `ts, n_present, people, unknowns, names, roster_frame` and
  there is **no gist tile anywhere on the page**. The prose travels in a JSON body to a
  renderer that ignores it. **The only place a human can read a gist today is
  `perception.log`, which rotates.**
* *"It knows what objects are placed by bearing."* → **Not in the prompt.** `_pose_phrase`
  (`blocks.py:633-653`) requires `entities.x` **and** `.y` and returns `""` without them.
  Live at 00:06:29Z: **object 8,113 of 8,113 null, person 647 of 647 null.** Every roster
  line on this box is bearing-free — `- shelf (object), seen 12 s ago`.

### Item for the Phase 7 console list

**The console fetches the gist and draws nothing.** The field is on
`GET /api/perception/room` and no tile renders it, so the one sentence the robot writes
about its own room every sixty seconds — **1,407 of them a day** — is invisible on the
surface built to show the room. A tile is a few lines of `index.html` beside the ones that
already read that response.

### Item for the Phase 4 next-slice list — perception

**Every roster line the model sees is bearing-free, and the data exists.** `entities.x` and
`.y` are **null on all 8,113 objects and all 647 persons**, so `_pose_phrase` returns `""`
on every row; meanwhile `entities.yaw` **is** populated and **the console's
`object_bearing` route consumes it** — it is what the Pi pulls for look-at. So the bearing
is known, is served to one consumer, and is absent from the one that talks.

**Two ways to close it, and the read comes first**: either `_pose_phrase` reads `yaw`, or
perception fills `x` and `y`. **Which was intended is not established** — `x`/`y` are in
the schema and nothing writes them, which is its own small instance of the week's fault
family, and the answer decides whether this is a brain change or a perception one.

**Both are written here rather than into the handoff** because planning committed the
Phase 5 close and the Phase 7 list at 00:06Z, minutes before this, and two sessions editing
one list is the conflict this project keeps avoiding on purpose. **They are theirs to
lift.**

### The fold published, and a number I corrected in the wrong direction

**Brain restarted 00:22:57Z → 00:22:59Z, two seconds.** Gate clean: 17 runs in two hours,
**zero non-terminal**, last turn 80 minutes earlier. Tree clean, so the restart published
exactly what was committed. Shell reconnected to `83aec8da04dc` on its own; `run.ended
true`, `orphans_cleared 0`, thinking still off.

**And a correction to a correction.** An hour ago I wrote that my *"prefix sealed at
12,000 tokens on an 800-token boundary"* was wrong on both numbers, and recorded the
replacement as **14,112 = 1,568 × 9**. **The live surface disagrees with the replacement,
not with the original:**

    GET /health   prefix_tokens = 12000        (read 00:23:14Z)
    align.py:61   DEFAULT_BLOCK_TOKENS = 1568

**12,000 is not a multiple of 1,568** — 1,568 × 7 is 10,976 and × 8 is 12,544 — and 12,000
**is** 800 × 15. So the number I originally gave was the live one, and I replaced it with a
figure read from a constant and a commit rather than from the running process. **Which of
the two the aligner is actually using, and why they disagree, is NOT ESTABLISHED here** and
is left as a read rather than guessed at.

**None of it changes the thing that mattered**: the room block is a `TailBlock` in the
500-token volatile tail, not in the prefix, so **nothing reseals and no boundary moves**
whichever number is right. But *"I corrected a figure I had measured, using one I had not"*
is the shape worth recording — a live read beats a constant, and I had the live read first.

### Corrected by task 41 Part A: MXFP8 is present, and the grep that missed it was mine

**Results 40's read told Ryan that MXFP8 support in vLLM `0.1.dev20073` was "unknown and
probably absent". It is present.** Task 41 Part A found the registry, the dispatch, a
compiled MX CUTLASS kernel, and `MIXED_PRECISION` as a first-class `quant_algo` — and ran
the **proposed checkpoint's own `hf_quant_config.json`** through the engine's resolver:
**544 of 544 declared layers resolve, 467 of them to MXFP8, zero unresolved**, with a
doctored `MXFP6` entry as a negative control falling through to `UnquantizedLinearMethod`
so the pass is not vacuous.

**The premise was true and the conclusion did not follow, which is worth more than the
correction.** The evidence was *"MXFP8 appears nowhere in the image's ten patches"* — and
that is still true, re-verified: the grep exits 1 over all 25 files in
`~/Repos/qwen3.8-Flash-DGX`. **But the patches are a delta on top of an upstream image,
and upstream already had it. A grep over what we wrote says nothing about what we started
from.** I read our own diff and reported it as a property of the engine.

**A second trap sat behind the first**: the compiled symbols are spelled **`mxf8`**, not
`mxfp8`, so `grep -ic mxfp8` over every `.so` returns **0** while
`matmul_mxf8_bf16_{tn,nn}` and a `SM100_MMA_MXF8F6F4…<e4m3,e4m3,float,ue8m0>` CUTLASS
template are sitting there. **Two greps, both honest, both answering a question adjacent
to the one asked.**

**What it changes**: task 41 does **not** close as *blocked on the engine*, and there is
no upgrade to scope. **What it does not change**: `config.json` confirms
`ple_embedding_dtype: "nvfp4"` and **0 of the 544 quantized layers name ngram or ple**, so
the n-gram loader is untouched by this — `vllm_ple_mmap.py:542` still aborts on `U8`, disk
is still 38.83 GiB short, and a side-by-side bench is still impossible. **Three of the four
gates stand.**

### Corrected by task 41 arm 1: the prefix block is settled, and the page-cache figure is not what I wrote

**Two numbers from the 2026-09-17 reads are corrected by a measurement taken at 03:09–03:11Z
on 2026-09-18.**

**The prefix discrepancy is settled, and it was neither of my guesses.** I wrote 12,000 on
an 800-token boundary, corrected it to 14,112 = 1,568 × 9, then withdrew that when
`/health` read 12,000 and left "which the aligner uses" as **not established**. It is
established now, off the live surface:

    /health   prefix_tokens 12000
              prefix_block {"tokens": 800, "source": "env", "detail": "BRAIN_PREFIX_BLOCK"}

**`BRAIN_PREFIX_BLOCK=800` is set in the running brain's environment**, and `align.py`'s
`DEFAULT_BLOCK_TOKENS = 1568` is **the fallback branch, never reached when the override is
set.** So 12,000 = 800 × 15 is the aligner doing exactly what it is configured to do —
**and `/health` was reporting which branch won all along**, in a field I had not read.
*Which* of 800 and 1,568 is right for this engine is a separate question and still open.

**And "20 GiB of page cache holding hot n-gram pages" does not reproduce.** `mincore(2)`
over all ten table files says the cache holds **2.91 GiB of 47.68 — 6.1 %** (twice, and
3.02 GiB after a load), corroborated by the engine's own `RssFile: 3.21 GiB`. `free` does
show ~18 GiB of buff/cache; **about a sixth of it is the table.**

**That weakens an argument I recorded in B.2's favour.** I wrote that the packed table
being 21 GiB smaller "should cache better, an effect this prototype cannot show, running in
the packed path's favour". **At 6 % residency the cache holds about the same slice of
either size**, so the advantage is much smaller than stated — and it explains why arm 1
finds the *cold* gather to be the common case rather than the exception.
