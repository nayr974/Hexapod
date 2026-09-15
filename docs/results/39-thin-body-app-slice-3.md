# Results 39: the thin body app, slice 3: the ears and the voice

`gx10-1`, 2026-09-15. Brief: `docs/tasks/39-thin-body-app-slice-3.md`.
Raw under `bench/39/gx10-1/`. Follows results 38 (slice 2 closed with the gate
met and the hunting's cause open).

**Every stamp names its clock.** gx10-1 is UTC; the Pi is **BST, UTC+1**.

---

## Part A: the audio rules, with the plumbing from the start

`docs/rules/body-audio.md` — **127 rules and 48 plumbing items across 20
sections**, read-only, nothing lifted. Landed `f867ee6`.

**The plumbing section is there from the outset rather than bolted on**, which is
task 38's lesson paid forward: the camera was rebuilt from 94 extracted rules and
produced **zero frames on the robot**, because the extraction recorded decisions
with reasons and had nowhere to put `emit("pull-sample")` — a line with no reason,
only a consequence.

### A.1 Verified, not inherited

All **35 cited files** re-diffed **byte-identical** to `rrrobot-0.2.566` *on
2026-09-15*, rather than inheriting task 38's check of the day before — that fact
has a short shelf life and stops being true the moment anyone deploys.

**330 citations bounds-checked and 44 attributed quotes verified inside their
cited ranges**, which caught **8 misquotes** before they shipped — including a log
line written as *"the STT stream closed"* where the code says *"scribe stream
closed — reconnecting"*. A citation is spot-checked before it ships.

### A.2 A live privacy fault: mute does not stop audio leaving the robot

Verified by hand in the source before it was reported. `audio_subprocess.py:3490-3504`:

    if self._cortex_stt:
        # cortex owns turn-detection: stream every (non-muted) chunk -- ...
        if pcm.size and self._scribe is not None:
            ...
            await self._scribe.send_pcm(pcm, commit=False)
        was_speaking = speaking_now
        continue                                    # <-- unconditional
    if speaking_now and self._scribe is not None and self._should_send_to_scribe():

**The branch checks neither `_is_mic_muted()` nor `_should_send_to_scribe()`**, and
the `continue` means the checked path below is never reached. `_cortex_stt = True`
is hard-set at `:1519` with no other assignment, so the live path is the only
path. The comment directly above it says *"stream every **(non-muted)** chunk"*.

**And it looks muted from the room.** `_is_mic_muted()` *is* honoured for the
speech-onset emit (`:3399`), so on a mute the robot stops beeping, stops taking
the listening pose and stops reacting. Everything observable says muted. The
stream continues underneath.

**Measured from our side, passively, no Pi contact** (`bench/39/gx10-1/partA/`):

    ss -tni   192.168.88.1:18800 <- 192.168.88.2   (the voice socket)
    05:08:16.323Z  bytes_received 67,329,357
    05:08:36.338Z  bytes_received 67,896,267
    -> 566,910 bytes / 20.0 s = 28.3 kB/s = 1.70 MB/min

A second independent sample at 05:21:47Z read **25.7 kB/s**. Cumulative 67.3 MB
received against 4.5 kB sent. 16 kHz int16 mono continuous is exactly 32.0 kB/s,
so the microphone sends **essentially all the time, speech-independently**.

**The instrument the brief asked for did not exist.** `Session.on_binary`
(`gateway_voice/session.py:929`) is where the Pi's PCM arrives and it counts
nothing; `pcm_bytes`/`pcm_seconds` on the `turn_marks` rows are the **speaker**
side (`session.py:624` says so). So the reading was taken from the kernel's own
socket counters instead, and **Part E gains a mic-ingest counter** because of it.

**Why a console-mute test cannot discriminate**, and why one was not run
unilaterally: if the rate does not fall, there are **two** explanations — the Pi
never applied the mute (it can ignore that frame, and did for eight hours on
2026-09-12) or it applied it and streams anyway. Only the second is the finding.
What separates them is observable **in the room** and not on this box: on a mute
the robot visibly goes quiet. Robot quiet **and** the rate holding is the fault.
And a console mute is an **action on Ryan's live session**, not a read.

**Ryan's decision** (option a): the old app is left as it is, and the mute is
redesigned rather than patched — see A.4.

### A.3 Two corrections to the brief's premises

* **The 1.5 s self-mute window does not run.** It sits behind
  `if not self._cortex_stt`, which is never true; ~250 lines of `_mic_consumer`
  are unreachable. Carrying it would re-break endpointing on the duplex socket —
  the code says so itself. **Not carried.**
* **The filler banks are not files.** Everything is synthesised in numpy at boot
  and the tool chirp is embedded as zlib+base64 in the `.py`. Its stated reason —
  that `prompts/default.txt` is absent from the deployed wheel — is **false**:
  `pyproject.toml:120` declares it and it **is** in wheel 0.2.566.

### A.4 One mute, owned by the brain — Ryan's design

> *"I would like the robot's 'double tap' action to persist, but the mute action
> can trigger the console's mute it does not need a separate mute mechanism."*

So: the body reports the double tap as **raw touch edges** (contract 3.6,
edge-triggered, **the body judges nothing**); the brain recognises the gesture and
toggles the **same** mute state the console's button sets; the brain sends the
`mute` frame; the body honours it by sending **no audio at all**, with the beep
and the pose agreeing with the wire.

**This removes work rather than adding it**, and it kills a class of bug by
construction: with no local mute state on the body, there is nothing for the
console's to disagree with. The body holds **no mute opinion**, said in a
docstring with Ryan's decision as the reason so nobody adds one back as a fix.

**The gesture was always the mute.** `TOUCH_BUMP_COOLDOWN_S`'s own comment is
*"debounce the mute toggle"* (`config.py:573`) — so this is not a new coupling,
it is the existing one moved to where the state lives.

**The trap in moving it**, already recorded in `body-motion.md` before it was
needed: the gesture is two spikes `0.15 s`..**`1.4 s`** apart with a `2.0 s`
cooldown — but `DoubleBumpDetector.__init__`'s own default is
**`max_gap_s = 0.9`**, and `config.py:572` names 0.9 as the value **measured
wrong**: *"Hardware 2026-07-11: natural bump-bump cadence measured ~1.0–1.1 s;
0.9 expired real pairs"*. The old app never hits it because `TouchSensor` passes
the config's 1.4. **A brain-side lift on the constructor's defaults would make the
gesture intermittently dead and read as a flaky sensor.**

Two more the brain inherits: **`TOUCH_WARMUP_S = 10.0 s`**, inside which a double
bump is detected, logged and **suppressed** because motor enable and the neutral
goto read as touch — whoever owns the gesture owns that, or the robot mutes itself
on every start; and the negative result worth not re-trying, a head-pet detector
that *"lived here briefly — removed 2026-07-11, the pose-disturbance signal wasn't
reliable enough"*.

### A.5 A second live fault, marked as risk rather than observation

**Eight fire-and-forget `create_task` calls keep no task reference**, and three
fail **silently and totally**: `_start_mic_and_signal_ready` (**the mic never
starts**, while *"Audio subprocess ready"* still logs), `sess.end()` (never leaves
SPEAKING) and `sess.abort()` (no `tts_cancel`). Not observed firing — recorded as
risk. The correct idiom is already written one file over, in
`audio_coordinator._spawn_action_task`.

---

## Part B: the shell's teardown, bounded

Landed `4577962`, with the SDK step at `9efd6f2`. **Before the audio, because
every window ends with a stop.**

### B.1 My evidence was wrong, and the correction is the finding

I reported that **every** stop had been a SIGKILL, from three identical journal
endings — windows 3, 4 and 5 all ending at `Movement loop stopped`.

**That is true and proves less than I claimed.** Nothing between `motion.stop()`
and the end logged *anything*, so **a 0.2 s stop and a 19.8 s stop leave an
identical journal**. And windows 3 and 4 **restored cleanly**, which means those
apps exited inside 20 s and were **DONE, not ERROR** — an ERROR app is precisely
what makes the next `start-app` fail silently, as window 5 proved.

**So the overrun was window 5's alone**, and is load or state dependent. I read an
instrument that cannot tell the cases apart as though it could: this slice's own
fault family, pointed at my reasoning rather than at the code.

### B.2 Two of the three suspects refuted on code

* **`poller.stop()` cannot block** — it is `self._stopping.set()` with **no join**
  (`framesource.py:415`).
* **`http_server`'s join is a no-op** — `daemon_threads = True`
  (`httpapi.py:252`) makes CPython drop every handler thread.
* **`camera.stop()` is the only step with an unbounded call under it**: four joins
  at 2 s each, then `set_state(NULL)` with **no timeout at all**.

**And a hypothesis the journal cannot exclude**: `ReachyMini` was constructed in
`motion/sdk.py` and **closed nowhere**, so its teardown ran at **interpreter
exit** — which produces exactly the same journal.

### B.3 The bound is 10.0 s, and it is a decision

`TEARDOWN_BUDGET_S = 10.0`, across nine — now ten — named steps, each timed and
logged.

* **What it owes the daemon**: 20 s is the **failure line, not a target**. A
  budget set at the failure line has no margin for what this box cannot measure —
  a `set_state(NULL)` that has never run here, an SDK teardown never watched.
  Half the daemon's budget is a 2× factor for all of it at once.
* **What it owes the next app**: the daemon holds the robot lock across the whole
  stop, so every teardown second is a second the robot has no app. Results 38 F.29
  measured 3 min 44 s when it went wrong. **10 s makes a stop a beat, not an
  outage.**
* **Why not smaller**: `motion` keeps its share because it **parks the head**, and
  cutting that short leaves the head where the next app inherits it — the fault
  the eyes' known-state rule exists to stop.

**A step that overruns is abandoned** on its own daemon thread and the next step
runs; `main` then forces the process out with **`os._exit(0)`** — 0 deliberately,
because 0 is DONE and DONE is what the way back handles. A non-zero code would
signal the problem by **breaking the restore**, since ERROR is what blocks the
next `start-app`.

**Made impossible**: a `Step` cannot be constructed without a finite positive
bound; the bounds must sum to the budget **exactly**, so a new step must take its
seconds from a step that has them **in the same diff**; and a test walks the
shell's own attributes so **every stoppable it holds must be in the plan by
identity**.

**The instrument caught a real fault on its first run**: `http: OVERRAN its 0.50s
bound`, for no reason but CPython's 0.5 s `serve_forever` default. Now 0.1 s, and
it completes in 0.008 s.

**Seen to fail**: reverting the join timeout reproduces window 5 **verbatim** —
`SIGKILL after 20.0s, "Process exited with code -9", state ERROR`.

### B.4 The SDK closed explicitly, and why not `__exit__`

Reading the SDK first changed what to call. On the robot, 2026-09-15:

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        if self._media_released:
            self.acquire_media()          # <-- RE-ACQUIRES THE CAMERA
        self.media_manager.close()
        self.client.disconnect()

**Two of those three lines are wrong for this shell.** It **re-acquires media** on
the way out — a camera grab during teardown — and closes a `media_manager` this
shell never opened, because the shell owns its camera through GStreamer directly.

`__del__` does the one line that matters, and its own docstring says why: *"The
client is disconnected explicitly to avoid a thread pending issue."* **A pending
thread at garbage collection is exactly the shape being chased**, so the `sdk`
step calls the same thing, at a moment we choose, inside a bound.

**A test was asserting position rather than behaviour**: inserting one step moved
`camera` from 7/9 to 8/10 and broke two hardcoded literals for the wrong reason.
They are derived from `TEARDOWN_BOUNDS_S` now.

### B.5 What the next window reads, needing no iteration

1. `teardown: N steps in X.XXXs (budget 10.00s); every step completed` — **that
   line is the pass**. `abandoned: <name>` names the guilty step and is still a
   *successful* stop.
2. **Ten `teardown step i/10 <name>:` lines**, each with its own duration — the
   first real measurement of `motion`, `sdk`, `camera` and `http` teardown costs
   on the robot, and what decides whether the bounds were right.
3. The camera's two half-lines: `threads joined in X; calling set_state(NULL)`
   then `pipeline stopped in Y`. **If the second is absent, `set_state(NULL)` is
   the hang.**
4. The `sdk` step's own duration. **If it overruns, the SDK teardown is the hang
   and the camera is not.**
5. Then the daemon side: the app must be **DONE, not ERROR**, and no
   `"Process exited with code -9"`.

**Honest limit**, in both docstrings: **a thread in uninterruptible kernel sleep
cannot be abandoned** — results 34's wedged encoder in `v4l2_m2m_fop_poll`, where
*"the process cannot even exit"*. The daemon's own SIGKILL did not survive that
either. Not made worse, not fixed.

---

## Part C: the eyes

Built in task 38 (`caaa603`) and landed here with results 38's requirement.

**A known state on start and on stop**, so no app inherits the last app's
expression. Both halves have tests:
`test_a_started_controller_ends_lit_with_no_caller_involved` and
`test_stop_blanks_the_eyes_and_closes_the_port`.

**The requirement came from the robot, not from design.** Window 4 ran the shell
with the eyes **black**; window 5 ran **the same build** with them **lit**. Same
bytes, nothing in the package touching them either time — so the board was showing
whatever the *previous* app left, because the LED controller holds colour and
smoothing in its own firmware. **Ryan doubted a measurement because of it, and was
right to.**

**The lift's own window-1 moment**: `start()` blanks the eyes and waits for
`wake()`, synced to the old app's startup greeting. **This shell has no greeting.**
Lifted verbatim, the eyes would have stayed **black until the first `emotion`
frame** — reproducing exactly the state Part C exists to remove. Fixed
structurally: the controller queues its own wake once the port is open, so no
caller can forget.

`set_on_emotion` had **no writer in this package** until now — one of results 38
F.1's three docstrings naming a caller that does not exist. This is its first.

---

## Aside: the console had been dead since 2026-09-13, and looked perfect

Not part of this task, recorded because the fault family is the slice's own.

Ryan opened the console for the first time and the Unlock button did nothing.
Every server-side read came back clean: served bytes **identical** to disk and to
HEAD, no CSP header, one `<script>` and one `</script>`, every element id present
exactly once, one properly closed `<form>`, no unsupported syntax, `sessionStorage`
already inside `try/catch`, and no top-level statement above the binding that
could throw.

**The cause was one missing parenthesis** in the perception faults view
(`378b652`, task 33 Part C), found with `node --check` on the extracted script —
**on the planning session's box, because gx10-1 has no JavaScript engine at all**.
The instrument was on the wrong machine.

**Why nobody noticed for two days**: the page is a single 1,282-line inline
script, and the gate is visible **by default** in the markup while `#chrome` and
`#view` carry `hidden`. **A script that dies on its first line renders identically
to one that ran perfectly and is waiting for a token.** There is no failure state
to see. *"The served page is correct"* and *"the console works"* were two
different facts all evening.

**And the console's tests never loaded the page.** They exercise the API the
console calls, which is why they stayed green across a change that broke every
button. **A test that asserts the server's half of a client-server pair proves
nothing about the client** — task 34's reader-naming-a-key-no-writer-writes, one
layer up.

Fixed and published without a restart (the brain serves `console/` from disk); the
served sha256 changed from `6e57b330…` to `e1da4d96…`. Two items follow: a
syntax check in `make test` **plus a reachable-handler assertion** (a parse-only
check would not catch a handler bound to an id that no longer exists), and
`Cache-Control: no-cache` on the console's HTML.

---

## Part D: audio in the shell

Landed `25db6d4`. **645 body tests, ruff clean, teardown bounds sum to 10.00
across eleven steps.** Nothing on the robot; no audio device opened anywhere.

One module (`shell/audio.py`, 2,528 lines) and the sfx bank (`shell/sfx.py`), with
`PortAudioBackend` behind a `backend_factory` seam — the camera's shape, so every
test drives the real service over a fake device.

### D.1 The three failures written down in advance, each prevented and each seen to fail

**1 — the `error` frame on one duplex socket.** `classify_error` reads the frame's
own code, **`error` first and then `code`**, because the wire spells it `error`:
a reader that knew only `code` would be task 34's `pcm_sec`/`pcm_seconds` fault
with **the robot's hearing** as the cost. `FATAL_ERROR_CODES` is a **closed
two-member set**; everything else — **including unknown and absent codes** — ends
the speech run and **keeps the session**.

The asymmetry is the argument, and it belongs in the record: *a wrongly-dropped
session costs deafness plus a diarizer renumber; a wrongly-kept one costs a
stalled reply that the 10 s backstop ends* — and the gateway **closes the socket**
for anything genuinely fatal, so the close path sits under the whole table.

Seen to fail: the deployed STT handler's shape on one socket, written out, tears
STT down on a `tts_backend` error — 5 failures including exactly that row.

**2 — the storm is on the CLOSE path, not the connect path.** The sleep is on
**every** session end and the doubling is decided by contract 2.4's close-shaped
predicate, so **64 ms is unreachable by construction** (floor 250 ms). Tested
against a **real loopback server that completes the handshake and closes 4502** —
not a mocked close: delays came out `[0.25, 0.5, 1.0, 2.0, 4.0, …]`. Seen to fail
twice: the deployed loop against the same server sleeps `[]`, and moving the delay
back inside the connect-failure branch gives `min(delays) == 0.0`.

**3 — the position is the device's.** `DevicePosition` reads the output callback's
`outputBufferDacTime` — **the symmetric application of `io.py:110-116`'s mic
argument, which was never made on the speaker**. `played = first_sample + (now −
dac_time) × rate`, clamped. Against a modelled 256 ms dmix buffer the deployed
`pushed − buffered` model **over-claims by 0.256 s**, more than **5×** its own
50 ms constant.

### D.2 A fourth failure, found while writing, and it reaches into Part E

**`audio.end` means the GATEWAY stopped sending, not that the listener stopped
hearing — up to 3 s apart** on a 256 ms buffer plus the queue. The `end` frame now
waits for the device to drain, with a 20 ms floor and a 5 s outer bound, and
nothing blocks on it.

**No gate may key on `audio.end` as the end of playback.** Every playback-keyed
rule in Part E inherits that.

### D.3 The mute has one send path

`wsclient.send_bytes` is referenced **exactly once** in the module, inside
`MuteGate.send` — **checked by AST** — and `MicUplink` is handed `gate.send` and
never holds a socket. With mute set: **0 bytes, 0 sends, 50 counted drops**, and
the listening cue never fires **because it is downstream of the bytes**, not a
second check that could disagree.

**What that proves and what it does not**, said in the test's docstring and in
`MuteGate`'s: it proves **the body does not call send**. It does **not** prove
that nothing arrives at the gateway — the per-session ingest counter is **Part
E's** and did not exist, which is why Part A had to measure with kernel socket
counters. That is the one claim that matters for privacy and it is owed.

Seen to fail twice: a mutation that lets 1,024 bytes leave, and the deployed
branch written out verbatim — **50 kB leaves while muted**.

**Ryan's decision is load-bearing rather than incidental.** `_is_muted()` carries
his words verbatim, and `test_the_body_holds_no_mute_opinion_of_its_own` walks
every `.py` in the package to assert `state.muted` has **exactly one writer**
(`frames.apply`'s `mute` branch) and that `DoubleBump` / `double_tap` /
`toggle_mute` / `set_mic_muted` appear **nowhere**. Seen to fail by adding a local
toggle back: `assert 2 == 1`.

**And no keepalive silence.** Its stated trigger is the dead self-mute window, and
the one time it would fire on this body is **while muted** — which is audio
leaving a muted robot. Liveness rests on the gateway's ping; `audio_detail.idle_s`
is the watch. Recorded as a risk, not hidden.

### D.4 SFX synthesised, and a licence not claimed

Every clip is `math` / `array` / `random` as **int16 LE bytes** — which is what the
speaker stream and the wire already want, so nothing converts anything. **No asset
is declared.**

`body` is stdlib-only, so **there is no numpy to synthesise with**; and the old
tool chirp is five CC0 recordings embedded as zlib+base64. Copying 60 kB of that
out of a read-only checkout **would carry a licence claim that could not be
checked** — and its stated reason for embedding (that the prompt file is absent
from the deployed wheel) is **false**.

### D.5 A fourth `SEAMS` entry, and an inference upgraded to a measurement

`sounddevice` → `shell/audio.py`. **The agent did not claim to have listed
`apps_venv`**, because it could not reach the Pi: it reasoned from
`rrrobot-0.2.566`'s `Requires-Dist` plus the fact that 28.3 kB/s of microphone
audio was **observed working** that day, and said that is what it was.

**Confirmed read-only afterwards: `sounddevice` 0.5.5 imports on the robot.** All
four seam entries are now **measured** rather than three, and the packaging
docstring records which and when.

**numpy is not a fifth entry and must not become one**: `RawInputStream` /
`RawOutputStream` hand the callback a plain buffer.

### D.6 Where the audio step's seconds came from

**0.75 s, taken from five steps whose work is either measured or a single
in-process call with no I/O and no join.** No step that moves metal, opens a
device or joins a thread gave up a millisecond: `http` 0.50 → 0.25 (**the only
measured step** — `ok in ~0.1 s` on the robot, so 0.25 is 2.5× a measurement),
`status`/`pose_out`/`poller` 0.25 → 0.10 each (an `Event.set()`), `journal`
0.25 → 0.20 (a real syscall, so it keeps the most).

**`eyes` was checked first and gave nothing** — its own `stop()` joins at 2.0 s
then sleeps 0.3 s, so 1.50 is already **over-subscribed, not over-provisioned**.

**`audio` is step 1 of 11**: it is the only step with a frame to send on the way
out (`chat.abort` reason `shutdown`), and the microphone is the most
privacy-carrying thing the app owns.

### D.7 DoA: undetermined from this box, and the body says so at runtime

`reachy_mini` is not installed on gx10-1 and there is no ReSpeaker here.
`build_doa` probes with a **public** `get_DoA()` rather than the private
`_respeaker` the deployed app reads, because `AudioDoA()` does not raise without a
device. `/status` carries `doa.present` **with `doa.absent_reason`** — never null,
so *"no array"* and *"nobody looked"* are distinguishable.

### D.8 The pre-flight caught two more faults no test had

Running the **production entry point** on this box — `python -m body.main` with
`BODY_AUDIO=1`, no robot — found:

* `position_source` defaulted to **`"buffer"`** — the **alarming** value, the one a
  window is explicitly told not to tune a gate against. Now `"unread"`.
* `doa.absent_reason` was **null beside `present: false`**, which cannot tell *"no
  array"* from *"nobody looked"*.

Both fixed with tests in the same diff. **That is the third and fourth fault the
entry-point pre-flight has caught that the suite did not** (the first two: the
missing robot sink in results 38, and the http bound overrunning CPython's default
in Part B).

### D.9 What the first audio window reads, in one call

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["audio_detail"])'

| field | what it settles |
|---|---|
| `state == "ok"` | a device opened. `unknown` + `unavailable` names which import or device failed, and the robot is deaf and mute for the window |
| `mic.bytes_sent` rising | audio is leaving. **With the console mute on it must stop rising**; if it keeps rising, either the shell has the deployed fault or the brain never sent the frame — and `mic.muted` separates those two |
| `position_source == "device"` | the `playback` frames are the device's own position, which Part E's playback-keyed rules assume. **`buffer` means no gate threshold may be tuned against it** |
| `voice.delays` | every inter-session sleep in order. Nothing below 0.25 is reachable; doubling to 5.0 is an accept-then-close being **absorbed** rather than stormed |

Then `doa.present` / `doa.absent_reason` (D.7's answer, which only the robot has),
`backend.rt_priority` (`SCHED_RR 50`, or `SCHED_OTHER` for want of `CAP_SYS_NICE`
— the robot will sound subtly worse and will have said so once at boot), and in
the journal the **eleven-step teardown table with `audio` first**: if step 1
overruns 0.75 s, the two PortAudio closes are the hang and that is the line that
names it.

**Untested until the robot**: every line of `PortAudioBackend`, `load_sounddevice`
past its first `except`, `build_doa`/`DoADevice` past theirs,
`_set_realtime_priority`'s **success** path (no `CAP_SYS_NICE` here — only the
`PermissionError` branch has run), the big-endian byteswaps, and whether the
256 ms dmix patch is still on the robot's `/etc/asound.conf`.

### B.6 The STT reconnect backoff, exercised for the first time

**Task 34 D.3 moves off the untested list.** It has been carried code with no
evidence since it was written; a deliberate restart of `stt-nemo-speech` on
**gx10-2** exercised it, and the rows below are what the gateway did.

#### gx10-2's section, in its words

> Every stamp from its own `date -u` (the box is UTC; its local PDT is minus
> seven): **stop issued 2026-09-15T06:11:08.228Z**, **systemctl returned
> 06:11:18.676Z**, **first real transcript 06:11:21.807Z** — a real WebSocket
> transcription of its 29 s clip with diarization on, polled once a second, a
> first partial at 32.7 ms with 75 words all carrying a speaker; **one attempt
> failed before it succeeded, so the engine was listening and not yet
> transcribing at about 06:11:20**. **13.6 s deaf**, the unit active with
> `NRestarts 0` and `--diar-model` in argv; three restarts of that unit now at
> **14.0, 13.7 and 13.6 s**.

Its box, its unit, its clock. gx10-1 did not touch it.

#### What the gateway did, 06:11:18–06:11:22Z [gx10-1 UTC]

    Pi socket reopens SERVED by the gateway .......... 29
    gateway STT connect attempts actually DIALLED .....  3
    held-off refusals, no dial made ................... 25

**That ratio is the whole claim.** The gateway keeps accepting the Pi's reopens
and holds its **own** STT attempts. Results 34 measured the untreated case at
**47 reconnects in two bursts with nothing rate-limiting the gateway**; this is
the same shape of event, absorbed.

**The ladder**, read off the countdown lines (which report the *remaining* hold):

| after | remaining, as observed | the hold was |
|---|---|---|
| 1 failure | 187, 118, 60 ms | **250 ms** |
| 2 failures | 437, 373, 309 … 54 ms | **500 ms** |
| 3 failures | 937, 874, 809 … 42 ms | **1000 ms** |

**250 → 500 → 1000**, exact doubling from 250 ms, which is D.3's *"250 ms doubling
to 5 s"* verbatim. The ceiling was never approached: the engine came back on the
third dial.

**The reset is confirmed by absence, checked rather than assumed**: `STT
diarization accepted on epoch 258f0a94` at **06:11:20.231Z**, and **zero**
`held off` lines after it — 0 in the following 70 s and 0 since. Had it not reset,
the next transient would have started at 2 s.

**The reconnect is a new session, not just a new socket:**

    06:11:18.383Z  stt_diarization accepted  socket 2a7126fc  epoch e7b42062
                   "2 of 2 words on the completed event carried a speaker"
    06:11:20.231Z  stt_diarization accepted  socket ea0842fc  epoch 258f0a94
                   "session.updated echoed speaker_diarization: true"

A **new speaker epoch**, which is task 34's rule working — the engine renumbers
from zero on reconnect and says nothing, so `speaker_epoch` stays the gateway's
own mint. And **diarization was re-asked and re-accepted within 2.0 s** of the
socket ending: the thing that would silently not happen if `session.update` went
after the first audio frame.

#### The two boxes agree to the second

Our first refused dial — `not reachable: [Errno 111] Connect call failed` — is
**06:11:18.437Z**, *before* gx10-2's `systemctl` returned at **06:11:18.676Z**,
which is right: the socket died when the process did. Our accepted session at
**06:11:20.231Z** is **1.6 s before** its poller saw a transcript at 06:11:21.807Z,
which fits its own note that the engine was listening but not yet transcribing at
about 06:11:20.

#### The wire watch's negative, which is a result

**It did not fire, and that is correct.** The watch reads the Pi-to-gateway voice
socket, and **the gateway never went down — only STT behind it**. So the Pi kept
streaming throughout and the byte rate never crossed the threshold.

**The Pi's microphone stream is independent of STT's availability**, which is
exactly why the gateway has to absorb the storm rather than the Pi.

#### gx10-2's second finding, and its mirror here

> systemd's *"unit file changed on disk"* warning is **mtime-based, not
> content-based** — it fired on a file rewritten with identical content by a pull
> three days ago — and so is **neither necessary nor sufficient**.

**We have the mirror of that already**: task 36 A.6, where the repo's
`TimeoutStopSec=10` sat beside an installed unit still at 30 s, so a stop would
have measured the old one. **One warns without a change; the other changes without
a warning.** The check is **argv against the file plus the engine's own start
line**, and `systemctl --user show` rather than the file — now cited both ways in
the restart rule.

#### gx10-2's third finding: a false alarm caught before it left the box

The two findings above are recorded. A third never reached gx10-1 as a claim, and
is written here because **it would have been an expensive false alarm** and because
the instrument, not the system, was the thing at fault.

Part of the pre-stop risk read was *does a restart preserve the API key* — the
unit passes it as `$STT_API_KEY_ARG`, unquoted, from
`~/.config/hexapod/speech-box.env`. Sourcing that file in a shell and reading the
variable returned **empty**, which reads as *the service comes back keyless and
open on the LAN*.

**That test could not read that file.** The value is `--api-key <64 chars>` — 74
characters **containing a space** — so `. file` in a shell parses it as
`VAR=--api-key` followed by a command to run, sets the variable for that one
command, and leaves nothing behind. **systemd's `EnvironmentFile` parser is not
shell**: it keeps the whole string, and the unit's *unquoted* `$STT_API_KEY_ARG`
is then split by systemd into two argv entries. Results 22 verified exactly that
with `systemd-run` (`argc=2` when set, `argc=0` when empty), and the running
process carried `--api-key` in argv from that same file, unchanged since
2026-09-07. **A restart keeps the key**, and the restart confirmed it.

**The shape is the week's**: an instrument that cannot read what it is pointed at,
returning a value that looks like a finding. It joins the 0-byte backfill file, the
`ip route get` that resolves through a default, the byte counters that return to
zero between transactions, and the "changed on disk" warning that fires on an
mtime. **The difference here is only that it was checked before it was said.**

#### What was verified before the stop, since a live path was being taken down

Recorded because the discipline is the reusable part, not the outcome:

| checked | result |
|---|---|
| systemd's cached `ExecStart` vs the file | agreed — `--diar-model` already in the cache, so a stale cache was harmless and **no `daemon-reload` was needed** |
| the diarizer model on disk | 147,075,776 bytes with its `.verified` marker |
| uncommitted changes to the unit | none |
| the API key across a restart | preserved — see above |
| this box's own quiet-window proxy | 1 idle STT socket, 0 TTS POSTs in 120 s, last synthesis 2 h 40 m earlier, 0 Tier B sockets |
| **the actual gate** | **not closeable here** — "no run in flight on `reachy`" lives in gx10-1's store, and a run can exist before any audio does. Asked for and given: zero non-terminal runs, last FINAL at 03:27:56Z |

**The proxy was not treated as the gate.** It is good evidence that nothing was
speaking and no evidence at all about what the brain had started.
---

## The body pivot, settled by a read — and a scope correction

### Ryan's scope, verbatim, 2026-09-15

> *"from my perspective the rewrite wasn't intended to cover the development of
> the hexapod robot, just the Reachy Mini brain/cortex functionality. If the
> teensy helps solidify some contracts as part of this, fine, but there is no leg
> rig or robot balance intended at this time."*

So Phase 6's base and the walking layout are **out of the rewrite's scope for
now**; contracts may name them, nothing is built for them.

**The consequence for this work**: the body pivot Ryan missed in window 4 is
**the Reachy Mini's own body-yaw servo**, not a future base's. Results 38 F.14
assigned its restoration to *"the base's … through `base_state` and `look_at`"* —
**that is withdrawn**, and body-follow comes back into the shell. Results 38 gets
a dated pointer rather than a rewrite; it was right on the day it was written.

### The SDK does not provide the pivot

Read on the robot, 2026-09-15, read-only. Both methods are **thin wrappers that
send a command to the daemon**, so the behaviour is not in the SDK at all:

    set_automatic_body_yaw(enabled: bool) -> SetAutomaticBodyYawCmd
    set_target_body_yaw(body_yaw: float)  -> SetBodyYawCmd   (radians)

The daemon routes the first to `head_kinematics.set_automatic_body_yaw`, which
sets one flag read in `AnalyticalKinematics.ik`
(`kinematics/analytical_kinematics.py:80-96`):

    if self.automatic_body_yaw:
        # inverse kinematics solution that modulates the body yaw to
        # stay within the mechanical limits (max_body_yaw)
        # additionally it makes sure the relative yaw between the body and
        # the head stays within the mechanical limits (max_relative_yaw)
        reachy_joints = self.kin.inverse_kinematics_safe(
            _pose.tolist(), body_yaw=body_yaw,
            max_relative_yaw=np.deg2rad(65), max_body_yaw=np.deg2rad(160))
    else:
        # direct inverse kinematics solution with given body yaw
        # it does not modify the body yaw

**So "automatic body yaw" is body SPILL, not body FOLLOW.** It turns the body only
as far as needed to keep the head **reachable** — relative yaw within **65°**, body
within **160°** — and does nothing when the head is comfortably inside its limits.
**It has no notion of a gaze coming to rest, no timer and no re-centring**, which
is exactly the behaviour Ryan reported missing.

**And its constructor default is `True`**, so the shell has been getting spill
**for free all along**: the `body_yaw` the manager sends through `set_target` is a
**request the IK may modulate**. That is consistent with task 38 Part D's
deliberate choice — carry body spill, do not carry the five-second consensus. The
two were always separate, and the SDK only ever had the half we already had.

### What this settles, and what it saves

The brief's choice — *"the smaller of 'the SDK does it' and 'the old app's
five-second consensus lifted'"* — **resolves to the lift**, because the SDK does
not do it. That is a slice of wrong work avoided by a read rather than found by a
window.

**The flag is asserted explicitly at start rather than inherited**, the same rule
the eyes earned: a robot whose behaviour depends on what a default happened to be
is a robot whose behaviour depends on what ran before it.

**Recorded as unread**: whether automatic body yaw is *currently enabled on the
running daemon*. That is a live read that would touch the robot, and the
constructor default is not evidence about the running instance. It is read in the
window that lands the lift, which comes **after** the head judgement — so a
pivoting body never confounds the head read.

---

## Part E: the brain half — ingest, the gates, the double tap

Written by the orchestrator on 2026-09-15 because the implementing agent and
this session would otherwise both have held this file. The agent's own note:
*"Part E is not written — the brief asked for a report, and CLAUDE.md says a
commit is not a record."* Correct, and this is it.

### E.1 The microphone-ingest counter

`brain/src/brain/gateway_voice/ingest.py` (new). `MicIngest` per socket, a
process-wide `IngestRegistry`, the same shape as `FLOOR`/`HEARD`. A window reads
it in **one call** — `GET /health` → `voice.mic_ingest` — with process totals, a
live rate, and one row per open socket (capped at 8, `listed` beside `open` so
truncation is visible). No second endpoint, no `ss`, no log scrape.

**`note()` is the first statement of `Session.on_binary`, before every guard**,
because the subject is arrival on the wire, not acceptance.
`tests/rules/test_mic_ingest.py` AST-walks the real method and fails if it is
not first. A closed session still counts arrivals, and counts them again as
dropped.

**Zero and not-measured are three different readings**, which is the whole point
of the counter:

| read | means |
|---|---|
| `voice.mic_ingest: null` | the gateway is not mounted — the **only** thing that means nothing was measured |
| `{bytes: 0, measured_s: 0.0}` | untested |
| `{bytes: 0, measured_s: 812.4}` | thirteen minutes of **measured silence** |

Closed sockets' totals survive in the registry, so a health read cannot report
zero for a process that took 67 MB.

### E.2 The rate fix, and its verification after the restart

The first implementation read **9.7 % high**: `_trim` keeps **11** buckets and the
denominator was **10**. The repair divides by the span actually covered:

```python
oldest_index = self._buckets[0][0]
covered = (at - self.armed_at) - oldest_index * BUCKET_S
span = max(BUCKET_S, min(covered, self.armed_s(at)))
return round(total / span, 1) if span > 0 else 0.0
```

**My first attempt at that fix dropped the `max(BUCKET_S, …)` floor** and
reinstated the `132,100,444 B/s` reading a 24 µs-old socket had produced — caught
immediately by the agent's own regression test for that incident. The floor is
not decoration; it is the fix for a fault that already happened once.

**Verified live on the running brain after the restart**, not in a fixture:

| read | value |
|---|---|
| cumulative (`bytes / measured_s`) | **32,002 B/s** |
| trailing 10 s window (`rate_bps`) | **31,932 B/s** |
| disagreement | **−0.2 %** (was **+9.7 %**) |

Two numbers that can disagree, made to meet. That is the check the first
implementation did not have.

### E.3 The gates, keyed on `playback` — and the trap made impossible

`playback.py` and `gates.py` (both new). Decision order, and what each rule
actually keys on:

| gate | keys on | writes |
|---|---|---|
| `audible` | the body's `playback` frame; the gateway's send state only as a guarded fallback | `not_audible` |
| `echo` | **playback position first**, text substring as the second vote | `echo_position` / `echo_text_only` / `echo_refuted_by_position` / `no_text_match` |
| `trust_words` | the partial's word count (≥3 skips the run gate) | `short_partial` |
| `speech_run` | continuous Silero speech since onset, on the endpointer's *audio* clock | `speech_run_too_short` |
| `cooldown` | 2.5 s, or 1.2 s with a run ≥ 0.8 s | `cooldown` |
| `name_gate` | 2+ faces without a wake name | `crowd_without_name` |

The echo check's third outcome is the one the Pi could never make: text matched,
but the device says those words **have not been played yet** → **not an echo**,
on the row as `echo_refuted_by_position`.

**`audio.end` is not the end of playback** (Part D), so keying on it is made
impossible in four places rather than warned about in a docstring:

1. `PlaybackTracker.note` **raises** on any frame whose type is not `playback`.
2. `PLAYBACK_STATES` is the contract's closed four; there is no state named for a
   send.
3. The **only** position accessor is `PlaybackWindow.heard_through_s()`, which
   returns `None` unless a real frame from a trusted source produced it — no
   number derived from the send state exists to compare against.
4. The send state reaches `gates.py` only as the boolean `gateway_sending`
   (never `speaking`), behind `DRAIN_GUARD_S = 3.0` — exactly Part D's measured
   gap.

Plus an AST check over both gate files that fails on the identifiers `_speaking`,
`_utterance_open`, `speaking`, `audio_end` and on any comparison against
`"audio.end"`. **Seen to fail against the deployed trigger.**

**A structural change the numbers forced**: Silero calls `speech_start` at
0.10 s and rules 4's floor is 0.4 s, so a gate evaluated at the trigger would
have **failed every barge for ever, with a plausible reason on every row**. The
onset now *arms*; the table is re-asked on each audio frame and each partial.

**A deleted reason**: `position_untrusted` was drafted and removed before it
shipped — no path produced it. A test asserts every member of `BARGE_REASONS` is
produced by some path, `missing == set()`. A declared reason nothing writes is a
row field that can only ever be absent — the same fault family as a reader with
no writer.

### E.4 `position_source` — where it landed

Added to contract 3.8 (prose, schema, `x-emitter-required`, CHANGE-LOG,
conformance both directions), `body/frames.py`, `body/shell/audio.py` and
`brain/body/v2.py`. **Absent reads as `unread`, never `device`**;
`TRUSTED_SOURCES = {device, latency}`, and anything else makes `heard_through_s()`
return `None` so no threshold is ever computed.

**Dated pointer, 2026-09-15**: the two contract files landed in **`7513b09`
("results: the body pivot settled by a read…")**, whose message says nothing
about them — I staged them with `git add docs/` while the agent held them. The
content is intact (`tests/contract/test_body_protocol_v2.py`: 136 passed), the
record is what was wrong. Searching the log for `position_source` will not find
that commit; this line is how the next reader gets there.

### E.5 The double tap, and one mute

`body/gesture.py` and `body/mute.py` (new). Constants lifted with citations
spot-checked against the read-only checkout: `BUMP_MIN_GAP_S = 0.15`,
`BUMP_MAX_GAP_S = 1.4`, `BUMP_COOLDOWN_S = 2.0`, `TOUCH_WARMUP_S = 10.0`.

**The old app's `DoubleBumpDetector` default of `max_gap_s = 0.9` is measured
wrong**, and is made unreachable twice: `DoubleTap.__init__` takes **no gap
argument at all** (asserted on its signature), and `Thresholds.__post_init__`
refuses `max_gap_s < 1.2`. Seen to fail: 0.9 fires on **none** of 1.0 / 1.05 /
1.1 s; the shipped 1.4 fires on all three.

`Tap` has **no `__bool__`**, so `if detector.update(...)` is a `TypeError` rather
than a bug. The warm-up lives inside the detector, on the **body's** clock
(`status.uptime_s`) bounded by socket connect time — a brain restart never mutes
the gesture and a reconnect never re-arms it.

**Ryan's instruction, verbatim**: *"I would like the robot's 'double tap' action
to persist, but the mute action can trigger the console's mute — it does not need
a separate mute mechanism."* So `MuteSwitch` is the **only writer of
`state.mute`**, asserted by an AST walk over all of `brain/src/brain` — and the
check was **seen to find the console's own pre-fix line**.

### E.6 The pre-flight found a fault no test had

`app.py` passed `self.hub.broadcast` straight into `MuteSwitch(broadcast=…)`.
**`Hub.broadcast(session_id, frame)` and `ConsoleAPI.broadcast(frame, session_id)`
take their arguments in opposite orders**, and every test used a double with the
console's shape. The first real double tap would have raised `'str' object has no
attribute 'get'` **after** the `state.mute` row and the knob mirror were written:
store muted, wire never told, button reading "muted", microphone still
streaming — the exact two-sources-of-truth failure the module exists to prevent,
produced by the wiring rather than the logic. Fixed with `MuteSwitch.for_hub`.

That is the sixth fault this slice's pre-flight-against-the-target's-shape has
caught that no test did.

### E.7 Verification

`tests/rules` + `tests/body` + `tests/contract`: **4906 passed, 11 skipped**
(154 s). `ruff` clean on every file touched; `tools/row_keys_lint.py` clean
across 18 registered files. Seen-to-fail evidence in
`bench/39/gx10-1/partE/01-seen-to-fail.txt`: 12 named cases plus five checks run
against input that must fail them.

### E.8 The restart, and the safety property it rests on

`make units-install` at **16:49:08.997Z**, restart at **16:49:09.173Z** on a clean
tree at **`0125aac`**, returned in **0.360 s**. `systemctl --user show` after the
install: `TimeoutStopUSec=10s`, `KillMode=control-group`, `MainPID=2218462`. The
robot reconnected at **16:49:12.270Z**.

**The safety property was asserted rather than reasoned about**: on the deployed
topology the mic socket's `_speaking` is never true and the old app sends no
`playback` frame, so the `audible` gate answers `silent` and the gateway's barge
stays inert — exactly as before the restart.
`test_the_deployed_topology_is_unchanged_by_this_part` pins it.

### E.9 Untested until the robot

Recorded in `gates.CARRIED` with `exercised=False` and an owner file that exists:
`TTS_SPEAKER_PREFILL_MS` (80 ms), `SPEAKER_HIGH_WATER_S` (3.0 s), `ACK_CHIRP_GATE`,
`THINKING_DELAY_S` (1.0 s), `THINKING_SUPPRESSED_WHILE_TTS` — with a test
asserting their values against `docs/rules/voice-gateway.md` so they cannot drift
while nobody runs them. `HALLUCINATION_TIERS` is carried **off**: rules 6's own
finding is that the cascade is fully inert under cortex, and three of four tiers
need per-word logprobs this STT does not emit. The **crowd/name gate is inert in
production** — nothing fills `faces` or `wake_name_heard`, and a test asserts
`_barge_input` fills neither and **fails the day somebody does**. Everything
playback-keyed is untested until a body sends `playback` frames, which is Part F.

---

## The robot was running 0.3.1: the wheel, and the pre-flight before F

### The gap, stated plainly

The robot was running **body 0.3.1**, which predates **all of task 39**: the
audio module, the sfx bank, the eyes' known-state fix, the bounded eleven-step
teardown, the SDK close and the volume gain. Every one of them existed only in
the tree. A restart is a publish — but only of the box whose tree it runs from,
and the Pi runs an **installed wheel**, so for the robot the publish is the
install.

### The wheel

| | |
|---|---|
| version | **0.4.0** (from 0.3.1) |
| sha256 | `9fcf4d46d3fad1141c0dafa9f8d1638368692d7802dc1ae40b70c052682a0363` |
| files | 42, including `shell/audio.py`, `shell/sfx.py`, `shell/eyes.py`, `shell/teardown.py`, `motion/sdk.py` |
| `Requires-Dist` | **0** |
| copied to the Pi | 2026-09-15 **16:50:02.416Z** (gx10-1 clock) |
| install line | `pip install --force-reinstall --no-deps body-0.4.0-py3-none-any.whl` |
| installed | 2026-09-15 **16:50:10Z** |
| `pip show body` on the Pi, after | `Version: 0.4.0`, `Requires:` **empty** |

`--no-deps` is not a convenience: `dependencies = []` is the packaging rule, and
`SEAMS` is now a literal list — one entry per allowed non-stdlib name with the
module that may import it and why. Anything the wheel would have pulled is
something the robot's own venv is supposed to provide.

### The pre-flight, on the robot, before the first audio window

Five checks. None opens a device or constructs a robot.

| # | check | result |
|---|---|---|
| 1 | nine modules import | `body.main`, `shell.app/audio/sfx/eyes/camera/teardown`, `motion.sdk/gaze` — all import |
| 2 | all four seams resolve **there** | `audioop` (gain), `sounddevice`, `gi`/`Gst`, `serial` (eyes) — Python **3.12.12**, `audioop` present in `sys.stdlib_module_names` |
| 3 | the teardown plan on the robot's own copy | **11 steps, sum 10.0 against a 10.0 budget**, order `audio, status, link, pose_out, motion, sdk, eyes, poller, camera, http, journal` — `audio` first |
| 4 | the pose factory against the SDK's | `verdict: identical`, worst **2.22e-16** over 7 samples — the SDK seam survived the bump |
| 5 | **the gain, on the robot** | level 100 → peak 10000 (unity, multiply skipped); 50 → 5000; 10 → 1000; **512 bytes in, 512 bytes out at every level** |

The robot's `.env` reads `camera False | motion False | audio False | jpeg_fps 8.0`
— the window keys are not added yet, which is expected: they are set in the window
and unset after it.

**Check 5 is the orthogonality property confirmed on the hardware rather than in
a fixture.** The sample count does not move with the level, so what the brain
believes it heard cannot move with the volume — which is precisely the coupling
that would have made Ryan's *"the console doesn't change the volume of the robot"*
fix dangerous to ship blind.

**No seventh fault was found.** The pre-flight that caught six is green, and the
slice is **ready for F.1**, which needs one spoken sentence from Ryan.
