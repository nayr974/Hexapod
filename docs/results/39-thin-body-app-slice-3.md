# Results 39: the thin body app, slice 3: the ears and the voice

`gx10-1`, 2026-09-15. Brief: `docs/tasks/39-thin-body-app-slice-3.md`.
Raw under `bench/39/gx10-1/`. Follows results 38 (slice 2 closed with the gate
met and the hunting's cause open).

**Every stamp names its clock.** gx10-1 is UTC; the Pi is **BST, UTC+1**.

---

## Part A: the audio rules, with the plumbing from the start

`docs/rules/body-audio.md` — **127 rules and 48 plumbing items across 20
sections**, read-only, nothing lifted. Landed **`4e14288`**.

**Hash corrected 2026-09-16.** This line read `f867ee6` until the close was
written. That commit was rewritten by a rebase across the two boxes and is not
in `main`'s history; `4e14288` is its replayed twin and the content is
identical, checked by `git patch-id --stable` rather than by the message.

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

> **DATED CORRECTION, 2026-09-25 (task 111 A.1): 0.256 s IS THE WRONG DEPTH.**
> The arithmetic is kept; the number in it is four times too large. body 0.8.3
> established on 2026-09-24 that the running app reads
> `audio_detail.backend.output_latency_s = **0.064**` — one 1024-frame period,
> not the 4096-frame ring — so the over-claim is **0.064 s**, about **1.3×**
> the 50 ms constant rather than more than 5×. The argument is unchanged and
> the conclusion still holds (the model over-claims by the whole device depth
> and nothing logs the error); its magnitude does not. Full correction at the
> end of the "Untested until the robot" block below; source
> `body/src/body/shell/audio.py:67-80` and `:717-739`, commit `9a6ba7d0`.

### D.2 A fourth failure, found while writing, and it reaches into Part E

**`audio.end` means the GATEWAY stopped sending, not that the listener stopped
hearing — up to 3 s apart** on a 256 ms buffer plus the queue. [**2026-09-25:
0.064 s, not 0.256 s** — see the correction above. The mechanism is unchanged
because the queue, not the device, is what makes the gap seconds wide.] The `end` frame now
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
256 ms dmix patch is still on the robot's `/etc/asound.conf` (**read
2026-09-16: that file does not exist; the config is `~/.asoundrc` and the 256 ms
is confirmed — see the dated correction below**).

**Discharged on the robot, 2026-09-15, written here 2026-09-16 so the list does
not outlive it** (raw: `bench/39/gx10-1/partF1/01-window-reads.txt`). Three of
those five ran in F.1 and this file never said so:

* **`PortAudioBackend`** — `audio_detail.state: ok`, both devices named
  (`reachymini_audio_src` / `reachymini_audio_sink`), 34,065 blocks in,
  `send_failures 0`, `dac_time_faults 0`, `input_overflows 8`;
* **`build_doa`/`DoADevice`** — the array is there: **10,777 reads**, see the
  DoA subsection in F.1 below;
* **`_set_realtime_priority`'s success path** — **`rt_priority: "SCHED_RR 50"`**.
  On this box only the `PermissionError` branch had ever run, so the robot is
  the first machine to take the other one, and it took it.

**Still untested after F.1**: the big-endian byteswaps (this host is
little-endian and nothing else is coming), `load_sounddevice` past its first
`except` (it imported), `DoADevice` past its own (it did not raise), and
`/etc/asound.conf` — **nobody has read it**, so the 256 ms dmix figure every
buffer argument in Part D rests on is still an inherited number.

**Dated correction, 2026-09-16, by this section's author — the number is right
and the filename never existed.** Read on the robot at the start of task 40
(read-only `ssh`, nothing touched): **`/etc/asound.conf` does not exist**
(`ls: cannot access '/etc/asound.conf': No such file or directory`). The
configuration is in **`~/.asoundrc`**, and it confirms the figure exactly —
`reachymini_audio_sink` is `dmix` and `reachymini_audio_src` is `dsnoop`, both
`period_size 1024`, `buffer_size 4096`, `rate 16000`, so **4096 ÷ 16000 = 256 ms**
with a 64 ms period. Both are the shared-access plugins rather than `hw:0,0`
direct, which is what lets the daemon and an app hold the device at once.

**So every buffer argument in Part D stands, and its citation did not.** Had the
number been wrong, the citation could never have caught it: the path it named has
never existed on this robot. *An inherited number cited from a file that is not
there is a reader with no writer wearing a filename* — this slice's own fault
family, found one more time in this slice's own prose. Full reading in results 40.

**SECOND DATED CORRECTION, 2026-09-25 (task 111 A.1) — and this one is to the
NUMBER, not the citation.** The 2026-09-16 correction above closed the citation
question and said "every buffer argument in Part D stands". **Every buffer
argument in Part D rests on 256 ms and the app has never seen 256 ms.**

body **0.8.3** (`9a6ba7d0`, 2026-09-24) records that the running shell reports
`audio_detail.backend.output_latency_s = **0.064**` on `/status` — PortAudio's
own `stream.latency` for the stream the app opened — and carries the correction
in two places in the source, `body/src/body/shell/audio.py:67-80` ("THE 256 ms
FIGURE WAS CORRECTED ON 2026-09-24 (body 0.8.3) … THE RUNNING APP DOES NOT READ
256 ms") and `:717-739`.

**The two readings agree about the file and disagree about the depth.** The
`~/.asoundrc` table read for results 40 is a `buffer_size 4096` ring (256 ms at
16 kHz) with a `period_size 1024` (64 ms). 0.064 s is exactly that period. So
the ring is as deep as it was read, and **the depth the app is entitled to
reason with is one period, a quarter of the figure every argument in Part D
took**. Concretely: D.1 arm 3's over-claim is 0.064 s (≈ 1.3× the 50 ms
constant), not 0.256 s (> 5×); D.2's "up to 3 s apart" keeps its mechanism,
which was always the send queue and not the device.

**No behaviour moves.** `DevicePosition.played_samples` reads the device and
never used the figure; this is a correction to the record and to three
docstrings. **And the third row of the untested list above is NOT closed by
it**: HEAD's own docstring records rules 19.7 as unresolved, because
`output_latency_s` says nothing about which `buffer_size` line is in force
today, and the readings that would settle that (`/etc/asound.conf` and
`~/.asoundrc` on the Pi, `hw_params` while the app speaks) need a shell on the
robot.

**How this was established**, 2026-09-25 at HEAD `39458ba3`:
`body/src/body/shell/audio.py` and `body/pyproject.toml` (body is 0.8.4) read in
the tree; the 0.8.3 commit found with `git log -S"THE 256 ms FIGURE WAS
CORRECTED"`. Nothing was sent to the robot and no shell was taken on it. The
staleness was flagged by `docs/results/111-phase-5-carried-items.md` §6.2.1 and
re-derived here rather than accepted from it.

(Also read, and on no path the shell uses: this Pi carries PipeWire's ALSA
drop-ins while `~/.asoundrc` points `pcm.!default` at `hw:0,0`. The shell names
`reachymini_audio_src` and `reachymini_audio_sink` explicitly and never asks for
`default`, so that disagreement waits for the first thing that does.)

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

**Corrected 2026-09-16, and the correction is larger than a hash.** Both halves
of the paragraph above are now false, and they failed in opposite directions.

* **`7513b09` is not in `main`.** It was rewritten by a rebase across the two
  boxes. Its replayed twin `f6ce240` **does not carry the contract files at
  all** — checked, not assumed: `git show --stat f6ce240` is two results files
  and nothing else, and the two commits' patch-ids differ.
* **The rebase put them where they belonged.** In `main`'s history the two
  contract files are in **`949ebbe`** — *"brain: the ingest counter, the gates
  keyed on playback, the double tap (task 39 Part E)"* — a commit whose message
  describes exactly the change they are part of. `git log -S'position_source'
  -- docs/contracts/body-protocol-v2.md` returns `949ebbe` and `0125aac` (the
  `volume` frame) and nothing else.

**So the mis-staging this paragraph exists to compensate for no longer exists,
and the compensation is what broke.** A pointer whose whole job is to reach a
commit the log cannot find is the most expensive possible place to write a hash
that the log cannot find either: it fails silently, it fails to the one reader
who needed it, and it looks like diligence while doing it. The durable form is
the `-S` query above, which searches content and survives any rebase — and it
is written here rather than the hash for that reason.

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

---

## Part F.1: the ears window, written out before it is run

Planning's instruction, 2026-09-15: *"write into results 39 the F.1 procedure as a
numbered step list with the `.env` keys that go in and come out, so the window is a
read of a list, not an improvisation."*

Everything below is written **before** the window. Nothing in this section is a
measurement; every value the window produces is an angle-bracket placeholder, and
the window fills them in. The reason for writing it now is the one results 38 F.29
paid for: at 03:20 in the morning the way back was **announced before it was true**,
and the missing half — *a person seen* — was the half that would have caught it. A
list read off a page cannot skip a confirmation the way a person composing one can.

**The robot is at 0.4.0 already** (installed 16:50:10Z, five pre-flight checks
green). F.1 installs nothing. It is an `.env` edit, a switch, one spoken sentence,
and the way back.

### The four decisions already taken, and why

**1. F.1 runs with motion OFF and camera ON.** This is a choice, not an
inheritance.

* **Camera on**, because perception's feed is `http://192.168.88.2:8765/camera/latest.jpg`
  and the shell owns that port during the window. With the camera off, perception
  goes dark for the whole window, the self-heal has something to act on, and the
  way back's last confirmation — *perception sees a person* — has nothing to read.
  The gaze relay also keeps running, so the room is still being watched.
* **Motion off**, because a head that is moving is a microphone that is moving, and
  three of F.1's readings (`mic.bytes_sent`, the heard text, `position_source`) are
  about what the microphone did. Servo noise, the neck's own motor hum and a
  changing mouth-to-mic geometry are three confounds this window does not need to
  carry, and window 4 already showed how expensive an unnamed confound is.
* **Audio-with-motion is F.2, not F.1.** It is a real question — whether the head
  moving degrades what the brain hears — and it gets its own window with its own
  read. Naming it here stops it being smuggled into this one.

With motion off, `status.motion` reads **`unknown`** and the `gaze` / `look_at`
frames the relay pushes reach a body with no consumer for them. **That is the
configuration, not a fault**, and it is written here so nobody reads a zero in a
motion counter as a regression.

**2. The self-heal is disarmed around the window, and the re-arm time is
recorded.** Same as slice 1 C.0/C.6 and slice 2 window 1. The camera is on this
time, so `latest.jpg` should answer 200 throughout and the gate should have nothing
to act on — which is exactly what was said before window 1, where the pipeline
played and served nothing for 117 seconds. The disarm costs two perception restarts
of about a third of a second; the arm-through case costs a mid-window app restart
under a measurement.

**3. The robot is NOT switched over until Ryan says he is at it.** The ears window
is short and its subject is a sentence only he can say. Switching early buys
nothing and idles the shell on his robot — deaf to the old app's behaviours — for
an unknown time. Step 9 is a **wait**, and it is a step so that it is not skipped.

**4. The voice keys are already on the robot and are not touched.** `CORTEX_WS_URL`
and `CORTEX_AUTH_TOKEN` are both present in the robot's `.env` as of the
2026-09-14T03:02:50Z pull (`body/env/robot.env`, checked **by key name only**), and
`config.py` reads exactly those two spellings before falling back to
`BODY_VOICE_URL` / `BODY_VOICE_TOKEN`. So the gateway needs **no `.env` edit**, and
neither key appears in the in/out table below. Step 4 confirms their presence, by
name, and never prints either value.

### The `.env` keys: what goes in, and what comes out

The robot's `.env` is `/venvs/apps_venv/lib/python3.12/.env` — the literal path,
named and never derived (B.1.3). Baseline before the window: **12,934 bytes,
sha256 `63cd6722…`**, with every `BODY_*` key **absent**.

| key | value in | in at step | out at step | re-read confirms absent (step 26) |
|---|---|---|---|---|
| `BODY_AUDIO` | `1` | 7 | 26 | ☐ |
| `BODY_CAMERA` | `1` | 7 | 26 | ☐ |

**Two keys, and that is the whole edit.** A blank in the last column is a key left
on the robot.

And the keys the brief named that are deliberately **not written**, each with the
reason, so their absence is a decision and not an omission:

| key | not set, because |
|---|---|
| `BODY_MOTION` | the default is already `False` (`config.py`), and the file does not contain the key. Writing `BODY_MOTION=0` would add a key to take out again for no change in behaviour. **Motion-off is confirmed at step 11 from `/status` → `config.motion_enabled: false`** — the shell's own effective value, which is a stronger check than the file being right |
| `BODY_EYES` | defaults **ON**, deliberately (results 38 F.28: the eyes must not depend on a key being remembered). Setting `BODY_EYES=1` is a no-op with a removal step attached. Eyes-on is confirmed at step 19 from `eyes_detail` |
| `BODY_CAMERA_JPEG_FPS` | left at the 0.4.0 default **8.0**. The 15 fps of windows 4–5 was the *tracking* lever, and tracking is not this window's subject; perception ran fine on 8 fps in window 2. One fewer key in is one fewer key to take out |
| `CORTEX_WS_URL`, `CORTEX_AUTH_TOKEN` | already in the file (above). Confirmed present at step 4 by key name; never printed, never edited |

### The house rules, encoded in the steps below

* **The way back is two calls with the stop confirmed between them.** A SIGKILLed
  app is held by the daemon in **ERROR**, and `start-app/<other>` then fails
  *silently* until a second `stop-current-app` clears it (results 38 F.29; window 5
  cost 3 min 44 s to exactly this). Steps 21–25 are five steps and not one.
* **No step is reported before its own confirmation returns.** The confirmation is
  part of the step, not a follow-up.
* **The Pi runs BST (UTC+1); the GX10s run UTC.** Every Pi journal read below uses
  `journalctl --utc -o short-iso`, so there is nothing to convert. If a line is ever
  quoted from a default-format read, it is **converted** (minus one hour) and said
  to be converted — labelling it is not enough.
* **A bare `Z` is this box's own `date -u`**, read in the same call as the sentence
  that quotes it.
* **Kill by PID only**, never `pkill -f`, and never the shell's `$!` for a `uv run`
  wrapper. Nothing in this procedure kills anything; the daemon stops the app.
* **A count is reported with the query that produced it, in the same message.**
* **Ledger cutoffs are ISO**: `strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-N minutes')`.
  **Never `datetime('now', …)`** — the store's `ts` carries a `T` and a `Z`, so a
  `datetime()` cutoff (`2026-09-15 17:04:00`) compares as a string against
  `2026-09-15T17:04:00.123Z` and silently matches everything. Take the cutoff a
  second or two *before* the moment of interest as well: a fractional `ts` at the
  cutoff second sorts *below* a whole-second cutoff (`.` < `Z`).
* **`perception.env` is never `cat`-ed.** It carries a Tier B key; a bare `cat`
  publishes it into the session. Read it with a grep for the one key wanted.

---

### The procedure

**On gx10-1 unless a step says otherwise. `ssh` to the robot is `pollen@10.0.0.43`
(Wi-Fi); HTTP to the robot is over the direct link, `192.168.88.2`.**

**1. Stamp the start.**

    date -u +%Y-%m-%dT%H:%M:%S.%3NZ        # <start time, gx10-1 date -u>

**2. Baseline the robot, before anything is touched.** Three reads, all
read-only, and all three must pass before the window is allowed to begin.

    curl -s http://192.168.88.2:8000/api/apps/current-app-status
    # expect {"name":"rrrobot","state":"running","error":null}
    curl -s -o /dev/null -w '%{http_code}\n' http://192.168.88.2:8765/camera/latest.jpg
    # expect 200
    ssh pollen@10.0.0.43 '/venvs/apps_venv/bin/pip show body | head -2'
    # expect Version: 0.4.0

**3. Baseline the brain's ingest counter, BEFORE the switch.** This is the
reading that makes the window's zero legible.

    curl -s http://127.0.0.1:18792/health \
      | python3 -c 'import json,sys; v=json.load(sys.stdin)["voice"]; print(v["mic_ingest"]); print(v["playback"])'

`voice.mic_ingest` **must not be `null`** — `null` means the gateway is not mounted
and nothing is being counted. Record `armed`, `bytes`, `measured_s`, `mic_sockets`
as `<mic_ingest before>`.

**4. Confirm the two voice keys are on the robot, by name only.**

    ssh pollen@10.0.0.43 "grep -c '^[[:space:]]*\(export \)\?CORTEX_WS_URL=' /venvs/apps_venv/lib/python3.12/.env; \
                          grep -c '^[[:space:]]*\(export \)\?CORTEX_AUTH_TOKEN=' /venvs/apps_venv/lib/python3.12/.env"

Two `1`s. **Counts, never values.** If either is `0`, stop: the shell will start
with `voice_url` empty and the window has no gateway to reach.

**5. Disarm the self-heal, and confirm it from a live row.** Edit
`PERCEPTION_ALLOW_APP_RESTART` to `0` in `~/.config/hexapod/perception.env`
(a backup sits beside it), then restart perception and read the **tick**, not the
file:

    grep -n '^PERCEPTION_ALLOW_APP_RESTART=' ~/.config/hexapod/perception.env
    systemctl --user restart perception
    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, json_extract(json,'\$.restart_armed'),
             coalesce(substr(json_extract(json,'\$.restart_block_reason'),1,60),'(none)')
      FROM ledger WHERE json_extract(json,'\$.event')='tick_started'
      ORDER BY id DESC LIMIT 2;"

**The newest row must read `restart_armed` = 0** with the reason
`PERCEPTION_ALLOW_APP_RESTART is set to '0', which is not a yes`. A file that says
`0` and a tick that says armed is a disarm that did not happen. Record
`<disarm ts>`. **The grep, not `cat`** — the file carries a Tier B key.

**And the row's `ts` must be later than the restart**, which is a stronger
requirement than "the newest row" and the reason is a mechanism worth knowing at
three in the morning: **`tick_started` is a START-UP row, not a heartbeat.**
Dry-run against the live store at 2026-09-15T17:08:43Z: perception is running and
writing (`gist_call` at 17:08:54.840Z), and yet the newest `tick_started` row is
**2026-09-15T03:22:22.523Z** — fourteen hours old, from the last restart, reading
`restart_armed = 1`. The row beneath it is `03:12:15.895Z` with `0`.

So the confirmation works **because the disarm restarts perception**, and it is
only a confirmation of *this* disarm if its row is newer than the restart. Two
stale rows, one armed and one disarmed, are sitting there right now waiting to be
misread by an `ORDER BY id DESC LIMIT 2` taken in a hurry. Compare the `ts`
against the `date -u` taken in the same call as the restart, and if it has not
moved, the restart is what failed — not the edit.

**6. Back the robot's `.env` up, on the Pi, and record what it was.**

    ssh pollen@10.0.0.43 'F=/venvs/apps_venv/lib/python3.12/.env; \
      cp -p $F $F.bak-f1; stat -c "%s %y" $F; sha256sum $F $F.bak-f1'

Expect **12,934 bytes** and sha256 `63cd6722…` on both. gx10-1 also holds a
byte-identical copy at `body/env/robot.env`, so the way back does not depend on the
Pi's SD card.

**7. Append the two window keys.**

    ssh pollen@10.0.0.43 'printf "BODY_AUDIO=1\nBODY_CAMERA=1\n" >> /venvs/apps_venv/lib/python3.12/.env'

**8. Re-read the file by key name and confirm exactly two keys were added.**

    ssh pollen@10.0.0.43 'grep -n "^BODY_" /venvs/apps_venv/lib/python3.12/.env; \
      stat -c "%s" /venvs/apps_venv/lib/python3.12/.env'

Expect exactly `BODY_AUDIO=1` and `BODY_CAMERA=1`, and **12,961 bytes**
(12,934 + 27). Any other `BODY_*` line is a key from an earlier window that was
never removed, and it is removed now before the switch.

**9. WAIT for Ryan. Do not switch until he says he is at the robot.** This step
exists so that it is not skipped. Announce that everything up to the switch is
done, that the robot is still on `rrrobot`, and what the switch will do.

**10. Switch to the shell.** Stop, confirm the stop, then start — never a start on
an unconfirmed stop.

    curl -s -X POST http://192.168.88.2:8000/api/apps/stop-current-app
    # poll until the current app is neither "body"/"rrrobot" running nor state ERROR:
    curl -s http://192.168.88.2:8000/api/apps/current-app-status
    curl -s -X POST http://192.168.88.2:8000/api/apps/start-app/body
    curl -s http://192.168.88.2:8000/api/apps/current-app-status
    # expect {"name":"body","state":"running",...}

**If `current-app-status` shows `state: ERROR`** — `"Process exited with code -9"`
or anything else — **a second `stop-current-app` is required before any
`start-app` will take.** A `start-app` POST that returns and does not take is the
window-5 failure, and it is silent.

**11. Confirm the shell is serving, and confirm the configuration it actually
took.** Boot to `healthz` 200 was 0.668 s without the camera and 4.493 s with
motion; allow the camera's device open.

    curl -s -o /dev/null -w '%{http_code}\n' http://192.168.88.2:8765/healthz
    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; d=json.load(sys.stdin); c=d["config"]; \
        print(d["version"], d["pid"]); \
        print({k:c[k] for k in ("camera_enabled","motion_enabled","audio_enabled","eyes_enabled","voice_url","voice_token_len","env_file","env_keys_used")})'

Four things must be true here and each is a decision from this section:
`version` **0.4.0**; `camera_enabled` **true**; `motion_enabled` **false**
(decision 1, confirmed from the shell rather than from the file);
`audio_enabled` **true**; `voice_url` **non-null** and `voice_token_len`
**non-zero** — the length, never the token.

**12. Confirm the ears and the voice opened.**

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; a=json.load(sys.stdin)["audio_detail"]; \
        print(a["state"], a["unavailable"], a["last_fault"]); \
        print(a["backend"]); print(a["doa"]); print(a["mic"])'

`state` must be **`ok`**. `unknown` or `unavailable` names the import or the device
that failed and the robot is deaf and mute for the window — which ends it. Record
`backend.rt_priority` (`SCHED_RR 50`, or `SCHED_OTHER` for want of `CAP_SYS_NICE`,
in which case the robot sounds subtly worse and said so once at boot), and
`doa.present` with `doa.absent_reason` — **Part D.7's answer, which only the robot
has.** Record `mic.bytes_sent` now as `<bytes at t0>`.

**13. Announce the switch.** The app, the version, the pid, `audio_detail.state`,
the camera's 200, and the fact that motion is off on purpose. Nothing about the
sentence yet — it has not been said.

**14. The sentence.** Ryan says `<sentence Ryan says>` at `<time, gx10-1 date -u>`.
Then, in one read:

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; a=json.load(sys.stdin)["audio_detail"]; \
        print("mic", a["mic"]); print("pos", a["position_source"], a["position_device_reads"], a["position_fallbacks"]); \
        print("voice", a["voice"]); print("idle_s", a["idle_s"])'
    curl -s http://127.0.0.1:18792/health \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["voice"]["mic_ingest"])'
    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, role, substr(text,1,200) FROM turns
      WHERE session_id='reachy'
        AND ts > strftime('%Y-%m-%dT%H:%M:%SZ','now','-3 minutes')
      ORDER BY ts DESC LIMIT 6;"

Five readings, and each is reported with what it settles:

| reading | what it must say |
|---|---|
| the `user` turn's `text` | **the heard text against what he actually said** — quoted both ways, his words and the STT's, never one standing in for the other |
| `mic.bytes_sent` | risen from `<bytes at t0>`. Audio is leaving the robot |
| `voice.mic_ingest.bytes` / `mean_bps` | risen from step 3's baseline. Audio is **arriving at the brain** — the body's counter and the gateway's counter are two different claims and both are needed. `mean_bps` is `null` below one bucket of armed time; that is "not yet", not a fault |
| `position_source` | **`device`**. `latency` is the stand-in; **`buffer` means no gate threshold may be tuned against this window** |
| `voice.delays` | every inter-session sleep in order. Nothing below 0.25 is reachable; a run doubling to 5.0 is an accept-then-close being **absorbed** rather than stormed |

**15. The mute press** (console button, or the double tap on the head — both end in
the same `state.mute`, which is Ryan's design and `MuteSwitch` is its only writer).
Read *immediately* after the press and again ~10 s later:

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; m=json.load(sys.stdin)["audio_detail"]["mic"]; \
        print(m["muted"], m["bytes_sent"], m["dropped_muted"], m["sent"], m["offered"])'

**`mic.bytes_sent` must stop rising** while `dropped_muted` rises. That is A.2's
live privacy fault fixed on the hardware: a muted robot that keeps streaming
28.3 kB/s is the thing this gate exists to stop. `voice.mic_ingest.bytes` on the
brain must stop rising with it — and `silent_s` / `quiet` on the live socket row is
how a muted socket is told from one that never opened. If the tap was the trigger:

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, json_extract(json,'\$.event'), json_extract(json,'\$.muted')
      FROM ledger WHERE source='gateway'
        AND json_extract(json,'\$.event') IN ('body.gesture','body.touch')
        AND ts > strftime('%Y-%m-%dT%H:%M:%SZ','now','-5 minutes')
      ORDER BY id DESC LIMIT 8;"

**16. Unmute, and confirm the microphone comes back.** Same read as step 15:
`muted` false, `bytes_sent` rising again. A mute that cannot be lifted is worse
than one that never engaged.

**17. The gain — Ryan's *"the console doesn't change the volume of the robot"*,
on the hardware.** Read the block, have him move the console's volume, read it
again:

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; a=json.load(sys.stdin)["audio_detail"]; \
        print(a["gain"]); print(a["speaker"]); print(a["run"])'

`gain.available` must be **true** (`false` is exactly the `audioop`-is-gone state,
where the slider does nothing and the robot still talks). `gain.level` is what the
console last sent, `gain.factor` what a sample is multiplied by, `gain.changes`
counts the levels applied this process. **The orthogonality property is the point**:
the pre-flight showed 512 bytes in and 512 bytes out at every level on the robot,
so `speaker`'s sample counts and `run.written_samples` must **not** move with the
level. If they do, what the brain believes it heard moves with the volume, and the
fix that shipped is dangerous.

**18. Stamp the end of the measured part.** `date -u` on gx10-1;
`<end time, gx10-1 date -u>`. The window is bounded at **fifteen minutes** from
step 10, the bound every window in slices 1–3 has used.

**19. The eyes.** Read the surface and ask Ryan what the face is doing:

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["eyes"])'

`enabled` true, `state` **`ok`**. The requirement is results 38 F.28's: **a known
state on start and a known state on stop**, because the board shows whatever the
last app left and a face that depends on the previous app made Ryan doubt a real
measurement. `<what Ryan says the eyes are doing>`.

**20. Announce, before the way back is started**: the sentence and the heard text,
the two byte counters, the mute result, `position_source`, the gain, the eyes, the
delays, the DoA answer and `rt_priority`. Then say the way back is beginning.

**21. Stop the shell, and CONFIRM the stop.**

    curl -s -X POST http://192.168.88.2:8000/api/apps/stop-current-app
    curl -s http://192.168.88.2:8000/api/apps/current-app-status

Poll until the current app is **neither the shell nor in `ERROR`**. **If it is in
`ERROR` — `"Process exited with code -9"` — POST `stop-current-app` a second
time and confirm again.** No `start-app` is issued until this returns clean.
Nothing is reported as restored yet.

**22. Read the teardown table off the Pi's journal, in UTC.** This is Part B's
first real measurement and the way back is the only place it can be taken.

    ssh pollen@10.0.0.43 'journalctl --utc -o short-iso -t hexapod-body -n 60 --no-pager'

Record, as a table with one row per step:

| what | expected |
|---|---|
| the summary line | `teardown: 10 steps in <X>s (budget 10.00s); every step completed; 1 step(s) follow this line, where the journal closes` — **that line is the pass.** `abandoned: <name>` names a guilty step and is still a *successful* stop. **It says 10, not 11, and that is correct**: `Report.summary` counts the results it has when it is emitted, and the plan's eleventh step is the one that closes the journal |
| the step lines | prefixed `<i>/11`, ten of them under `-t hexapod-body`: `audio, status, link, pose_out, motion, sdk, eyes, poller, camera, http`, each with its own duration; bounds `0.75, 0.10, 0.50, 0.10, 3.00, 0.50, 1.50, 0.10, 3.00, 0.25` against `journal`'s `0.20`, summing to 10.00 exactly |
| the eleventh line, `11/11 journal` | **it will not be in `journalctl -t hexapod-body`.** `run_step` logs a step's result *after* running it, and this step closes the journal writer — so its own line falls back to stdout, where the daemon re-emits it under `daemon_launcher.sh` (B.1.2). Look for it with `journalctl --utc -o short-iso -u reachy-mini-daemon`, and record its absence from the shell's own journal as expected rather than as a lost line |
| `audio` (step 1 of 11) | first, because it is the only step with a frame to send on the way out (`chat.abort`, reason `shutdown`) and the microphone is the most privacy-carrying thing the app owns. **Over 0.75 s means the two PortAudio closes are the hang** |
| the camera's two half-lines | `threads joined in X; calling set_state(NULL)` then `pipeline stopped in Y`. **If the second is absent, `set_state(NULL)` is the hang** |
| the `sdk` step's duration | if it overruns, the SDK teardown is the hang and the camera is not |
| the daemon's verdict | **DONE, not ERROR**, and no `"Process exited with code -9"` |

`journal` runs *after* the summary line, so the line says `1 step(s) follow this
line, where the journal closes` — that is the design, not a truncation. **Results 39
B.5 item 2 is wrong on the format it predicted** (*"ten `teardown step i/10 <name>:`
lines"*): the prefix is `<i>/11`, because `run_plan` takes it from `len(steps)`.
The count of ten is right, for the reason in the row above.

**23. Start the old app, and confirm it is running.**

    curl -s -X POST http://192.168.88.2:8000/api/apps/start-app/rrrobot
    curl -s http://192.168.88.2:8000/api/apps/current-app-status
    # expect {"name":"rrrobot","state":"running","error":null}

**24. Confirm the camera answers 200.** The device reopen took ~29 s after the
window-1 switch, so poll rather than conclude:

    curl -s -o /dev/null -w '%{http_code}\n' http://192.168.88.2:8765/camera/latest.jpg

**25. Confirm perception sees a person. This is the step that makes step 23 a fact
rather than an intention** (results 38 F.29), and the count is reported with the
query that produced it:

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, json_extract(json,'\$.event'), json_extract(json,'\$.id')
      FROM ledger WHERE source='perception'
        AND json_extract(json,'\$.event') IN ('person.enter','person.identity_resolved')
        AND ts > strftime('%Y-%m-%dT%H:%M:%SZ','now','-4 minutes')
      ORDER BY id DESC LIMIT 6;"
    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT COUNT(*) FROM ledger WHERE source='perception'
        AND json_extract(json,'\$.event')='camera_fault'
        AND ts > strftime('%Y-%m-%dT%H:%M:%SZ','now','-4 minutes');"

A `person.enter` row after the restore, and **zero `camera_fault` rows** since it.
A 200 says the app is serving; these rows say the robot is working.

**26. Restore the `.env`, and re-read it to confirm both keys are gone.** This is
the step the in/out table's last column is checked against.

    ssh pollen@10.0.0.43 'F=/venvs/apps_venv/lib/python3.12/.env; \
      cp -p $F.bak-f1 $F; stat -c "%s" $F; sha256sum $F; grep -c "^BODY_" $F || true'

**12,934 bytes, sha256 `63cd6722…`, and `grep -c "^BODY_"` = 0.** Byte for byte
what it was. Then tick both boxes in the in/out table; a box left blank is a key
left on the robot.

**27. Re-arm the self-heal, and confirm it from a live row. Record the re-arm
time.** Set `PERCEPTION_ALLOW_APP_RESTART` back to its original value, restart
perception, and read the tick:

    grep -n '^PERCEPTION_ALLOW_APP_RESTART=' ~/.config/hexapod/perception.env
    systemctl --user restart perception
    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, json_extract(json,'\$.restart_armed'),
             coalesce(substr(json_extract(json,'\$.restart_block_reason'),1,60),'(none)')
      FROM ledger WHERE json_extract(json,'\$.event')='tick_started'
      ORDER BY id DESC LIMIT 2;"

**`restart_armed` = 1 with no block reason**, and `<re-arm ts, gx10-1 UTC>` goes
into the results beside `<disarm ts>` and the elapsed disarmed time. Again: the
grep, never `cat` — and again, **the row's `ts` must be later than this restart**,
for step 5's reason: `tick_started` is written at start-up, so an unchanged `ts`
means perception did not come back and the self-heal is still disarmed. Leaving it
disarmed is the failure this step exists to prevent, and it is silent.

**28. Report, with every confirmation returned.** The switch time, the window's
span and the disarmed span, the readings of steps 12–19, the teardown table, and
each of steps 21–27 with the confirmation that closed it. **Nothing in that report
is written before its own confirmation has come back** — which is the one rule
window 5 broke, and the reason this list exists.

### What ends the window early

Three things, and each is a stop rather than a workaround:

* `audio_detail.state` is not `ok` at step 12 — the ears did not open, and there is
  nothing to measure. Go to step 21.
* `voice_url` is empty or `voice_token_len` is 0 at step 11 — the shell has no
  gateway; step 4 should have caught it, and if it did not, that is the finding.
* the fifteen-minute bound from step 10. A window that runs long stops being
  comparable with the five before it.

**And one thing that is not a stop**: the robot being down. Ryan, 2026-09-15 —
*"you don't have to concern yourself with robot downtime while we're building the
robot, it's expected that the robot will be down or have issues."* What is not
excused is a restore reported before it is true.

---

## D.5 (measured): the mute does not stop the microphone — 22.1 MB under a pressed button

D.5 was written from a code read: `audio_subprocess.py:3490-3504` keeps sending
under the mute, and the old app *looks* muted only because the onset emit honours
the flag. On 2026-09-15 Ryan pressed the console's mute and held it, and the claim
became a number.

**No robot contact.** Every read below is on gx10-1 — the brain's own `/health`
and the store. The old app is on the robot, unchanged, throughout.

### The press landed. All three writes, in 3 ms.

| write | value | at (gx10-1 UTC) |
|---|---|---|
| `state.mute` | `true` | **17:10:46.539Z** |
| `knobs.robot.mute` | `1` | 17:10:46.542Z |
| ledger `console` / `mute` | `muted=1, source=console` | 17:10:46.542Z |

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "SELECT key, json, updated_at FROM state WHERE key='mute';"
    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, source, json_extract(json,'\$.action'), json_extract(json,'\$.muted'),
             json_extract(json,'\$.source')
      FROM ledger WHERE json_extract(json,'\$.action') IN ('mute','unmute')
      ORDER BY id DESC LIMIT 6;"

So this is **not a lost press**, and Part E's one-mute path wrote the row, the
mirror and the ledger together — which is exactly what the `MuteSwitch` exists to
guarantee and what the `Hub`/`ConsoleAPI` argument-order fault would have broken.

### And the microphone never stopped

Read from `curl -s http://127.0.0.1:18792/health` → `voice.mic_ingest`, four times,
each with `date -u` in the same call:

| read | at | `bytes` | `rate_bps` | `silent_s` | `quiet` |
|---|---|---|---|---|---|
| 1 | 17:11:13.230Z | 42,217,472 | 32,007.8 | 0.012 | `False` |
| 2 | 17:11:29.709Z | 42,745,856 | 32,014.0 | 0.049 | `False` |
| 3 | 17:12:15.418Z | 44,206,080 | 31,951.1 | 0.055 | `False` |
| 4 | 17:23:17.310Z | 65,388,544 | 32,089.2 | 0.009 | `False` |

**The deltas, computed from the byte counter rather than read off its own rate
field**, so the two do not share a bug:

| span | bytes | seconds | B/s |
|---|---|---|---|
| 1 → 2 | 528,384 | 16.550 | 31,926.5 |
| 2 → 3 | 1,460,224 | 45.636 | 31,997.2 |
| **1 → 4** | **23,171,072 (22.1 MB)** | **724.079** | **32,000.8** |

16 kHz × 16-bit mono is **32,000 B/s exactly**. Over twelve minutes of held mute
the measured rate is **+0.00 %** off it, and the longest silence the socket ever
saw was **55 milliseconds**.

**The case is the bad one, and now it is a number**: the mute reaches the brain
and the robot keeps streaming at full rate. Ryan's microphone is live for the
entire time his console says it is muted. The brain is simply not *acting* on what
it hears, which is a different property from not hearing it, and only one of those
is what a mute button promises.

### What this settles for the redesign

Ryan's instruction stands — *"the mute action can trigger the console's mute, it
does not need a separate mute mechanism"* — and this measurement says what the one
mute has to **do**, not just where it lives:

* **The gate has to be on the sending side**, in the shell's `MuteGate.send`, which
  is already the single `send_bytes` call site (AST-checked). A mute enforced only
  at the brain leaves 32 kB/s crossing the network and arriving at a gateway that
  must then be trusted to discard it.
* **`mic_ingest` is the check that this ever works.** The counter now exists, it is
  on `/health`, and a muted socket must read `bytes` flat and `quiet: true`. That
  is a check that can be **seen to fail** — and it has been, here, against the old
  app.
* **`silent_s` is the discriminator** between "muted" and "quiet room": a muted
  socket sends nothing and `silent_s` climbs with `armed_s`; a quiet room sends
  32 kB/s of near-silence and `silent_s` stays at milliseconds, which is precisely
  what these four reads show.

### Owed: the unmute edge

**Not taken.** A watcher polled `state.mute` every 5 s for ten minutes and timed
out at 17:23:05Z with the mute still held; read 4 confirms `state.mute = true` and
the newest ledger row still the 17:10:46.542Z `mute`. Ryan had not released it
within the window, and nothing here will ask him again mid-slice — the muted half
is the half that carries the finding, and the release edge only adds symmetry.

It is written down rather than quietly dropped: **if the bytes do not change on
release either, that is the same fault seen from the other side.** The watcher's
timeout is in `bench/39/gx10-1/partD5/01-mute-ingest.txt` with the reads, the
deltas, and a note that an earlier five-read sampler took three because its
`nohup`'d child was killed with its parent's process group.

### D.5 closed: the unmute edge, and a caveat about the counter's own denominator

Ryan released the mute at **18:05:16.662Z** (`state.mute` false, ledger
`console`/`unmute`, `source=console`). A watcher armed at 17:53:42.820Z caught it
and took three reads. The old app was still the running app throughout.

| read | at | `bytes` | `silent_s` |
|---|---|---|---|
| 0 (muted) | 17:53:42.821Z | 123,732,992 | 0.019 |
| 1 (+1.7 s after release) | 18:05:18.379Z | 145,974,272 | 0.036 |
| 2 | 18:05:33.404Z | 146,455,552 | 0.026 |
| 3 | 18:05:48.429Z | 146,936,832 | 0.008 |

**Across the release: 481,280 bytes per 15.025 s in both intervals — 32,031.9 B/s,
identical either side.** The muted span before it read 31,976.2 B/s. The unmute
edge is **invisible in the byte stream**, which is the same fault seen from the
other side and closes D.5 with both edges: *the old app's mute changes nothing
about what leaves the robot, in either direction.*

**A caveat found while computing this, and it matters for every window that reads
this counter.** The third interval appears to run at 22,766 B/s if the registry's
`measured_s` is used as the denominator — and that is wrong. `measured_s` is a
**sum of armed seconds across sockets**, not a wall clock. Two sockets opened and
closed inside that interval, each taking **zero bytes**:

    2026-09-15T18:05:54.451Z  346fe805  bytes=0  armed_s=11.267
    2026-09-15T18:05:41.434Z  271f5da5  bytes=0  armed_s=0.868

so `measured_s` advanced 21.140 s while the clock advanced 15.025 s. Those two rows
are the counter working exactly as designed — *a socket that received nothing still
writes its row, and that row is the measured zero* — but it means:

* **a rate over a span is computed against the wall clock or against one socket's
  own `seconds`**, never against the registry's `measured_s`;
* `bytes / measured_s` **understates** the rate whenever an idle socket is open,
  and the understatement is invisible unless the socket count is read beside it.

The **−0.2 %** cumulative-vs-trailing agreement recorded in E.2 is unaffected — it
was taken with `open: 1` and a single socket — but the general form of that check
needs the socket count beside it, and this is the paragraph that says so.

---

## F.1, first attempt: the daemon deadlocked itself on the way out

**The window did not open.** The shell never started. What follows is a fault in
the **robot daemon**, found by running the list, and it is recorded here because
it is now a permanent hazard for every switch this project will ever do.

### What happened

| time (gx10-1 UTC) | event |
|---|---|
| 18:07:42.402Z | `POST /api/apps/stop-current-app` (step 10) |
| 18:07:48Z | daemon logs `App stopped successfully`, then `RobotAppLock: released by local app 'rrrobot'` |
| 18:07:48Z | the same POST returns **HTTP 400**: `{"detail":"Motor communication error! Check connections and power supply."}` |
| 18:07:48Z → | `current-app-status` answers `rrrobot` / **`stopping`** / `error: null`, and does not change |

**The old app really is gone**, confirmed three ways rather than inferred: `ps` on
the Pi shows only pid 925 (the daemon itself) — no `rrrobot`, no coral sidecar;
`camera/latest.jpg` answers **000**, connection refused; and the brain's
`mic_ingest` shows `open: 0`, `rate_bps: 0`, the socket closed at 18:07:46.436Z
with 150,707,200 bytes. The robot lock is **free**
(`{"state":"free","holder_name":null}`).

### The deadlock, from the daemon's own source

Read read-only on the Pi, `reachy_mini/apps/manager.py`:

* `stop_current_app` (:301) sets `state = STOPPING`, stops the process, cancels the
  monitor task, then runs a **return-to-zero** block, and only at the very end does
  `self.current_app = None`.
* In that block, `backend.enable_motors()` is **not inside the try/except** — only
  the `goto_target` below it is. The motor-bus error propagated out of the
  coroutine **before `current_app` was cleared**.
* `is_app_running()` (:99) counts `STOPPING` as running → `start-app` answers
  **"An app is already running"**.
* `stop_current_app` (:303) raises **"No app is currently running"** when the state
  *is* `STOPPING` → a second stop cannot clear it.

**Both messages are false, in opposite directions, and between them no API call
recovers it.** Tried and all 400: a second `stop-current-app`, `start-app/body`,
`start-app/body/no-evict`.

**The motor error was transient.** `/api/daemon/status` minutes later: backend
ready, `motor_control_mode: enabled`, control loop **49.68 Hz**, `nb_error: 0`,
`error: null`. The bus glitched during the stop and the exception happened to land
on the one line in that block with no `except` around it.

**And `/api/daemon/restart` does not fix it** — that endpoint is
`daemon.restart()` = stop + start of the *backend*, in-process. `daemon.stop()`'s
own docstring says why:

> *"A local-app hold is not force-released here because the daemon is going down;
> the lock object dies with the process. **If restart-in-place is ever added,
> force-release the `LOCAL_APP` state here before restart.**"*

Restart-in-place **was** added. The force-release **was not**. So the apps
manager's `current_app` survives the endpoint, and so does the wedge. The only fix
is a restart of the daemon **process**, which is `sudo` and therefore Ryan's.

### What this changes for every future switch

**`stop-current-app` returning 400 is not a failed stop.** It stopped the app and
then died on the way out. A procedure that reads the HTTP status as the stop's
verdict gets the opposite of the truth — which is why the list's confirmation is
`current-app-status`, `ps`, the camera port and the mic socket, and not the POST's
return code. That was already the rule; this is the first time it was the
difference between "the stop failed" and "the stop succeeded and the daemon then
broke".

**`stopping` is a terminal state, not a transient one.** Window 5's lesson was that
`ERROR` needs a second stop. This is worse: `STOPPING` cannot be cleared by any
call, and the way back from it is not in the daemon's API at all. Any future
procedure that polls "until the app is neither running nor in error" must **bound
the poll** and treat a `stopping` that outlives the daemon's own 20 s kill budget
as this fault, by name, rather than polling for ever.

### F.1 note: the head stayed in rest, and what the old app does that the shell does not

Ryan, 2026-09-15 during the window: *"the robot did not exit its rest position when
the app started."*

**Expected for this window, and worth saying precisely why.** Motion is off by
decision 1, so the shell constructs no robot sink and commands no pose; and the
daemon had just been restarted out of the deadlock above, which leaves the backend
limp — `/api/daemon/status` at 19:10:46.071Z read `motor_control_mode: disabled`.
So the head sat where the restart left it. Nothing in the shell was going to move
it, and nothing tried.

**What the old app does, read-only from `RRRobot/robot/src/rrrobot/main.py`:** it
does **not** call the daemon's `wake_up`. `_run_inner` (:874-879) calls
`_init_robot_pose` (:814-829) on a worker thread and then sleeps 2 s:

    self.robot.enable_motors()
    neutral = create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)
    self.robot.goto_target(head=neutral, antennas=[0.0, 0.0],
                           duration=2.0, body_yaw=0.0)

wrapped in a `try/except` that logs and continues. So the old app **asserts a known
pose at start**, fail-soft, and that assertion is the entire reason the robot
visibly "wakes" when it starts. The shell inherits whatever the daemon left.

### The question this raises, recorded rather than answered

**Should the shell assert a known head pose on start when motion is off?** This is
the eyes' rule pointed at the neck — *known state on start, never inherited* —
which the eyes earned in Part C for exactly this reason.

The tension is real and it is not a small edit:

* **For**: a robot whose posture depends on what ran before it is a robot whose
  posture is a function of history, which is the property Part C removed from the
  eyes. Ryan noticed within seconds, which is the usual sign that a default is
  wrong.
* **Against**: `BODY_MOTION=0` currently means *the shell constructs no SDK client
  at all*. Asserting a pose would open the motion seam in the one configuration
  that exists to keep it shut, and this window's own reason for motion-off is that
  a moving head is a moving microphone.

So the shapes worth weighing, none chosen here: a **pose assert that is not the
motion system** (enable, goto neutral, release — a bounded one-shot on the same
SDK seam `close_robot_sink` already owns); or **motion-off meaning exactly what it
says**, with the rest position documented as the expected start state and the
window's write-up saying so; or **a third key** (`BODY_POSE_ON_START`), which is a
key that must then be remembered, and results 38 F.28 is the argument against that.

**It is not decided during a window**, and it is not built during Ryan's windows —
Part G's rule. It goes to the next brief with this section as its input.

---

## Part F.1: the ears window — the ears work, and the robot can only speak once

**Ran 2026-09-15, 19:10:52Z (switch) to 19:26Z (last read), gx10-1 UTC.** Raw in
`bench/39/gx10-1/partF1/01-window-reads.txt`. The window was preceded by a
50-minute outage that was **not** the shell's doing — see the daemon deadlock
above — and the whole procedure was run off the F.1 step list.

### The switch, and the shell's own account of itself

| step | reading |
|---|---|
| `start-app/body` | posted 19:10:52.286Z, `starting` in 0.142 s |
| running | 19:10:57.651Z, steady to 19:11:12.764Z |
| `healthz` | 200 at 19:11:21.031Z |
| version / pid | **0.4.0** / 2298934 |
| config, read from the **running shell** | `camera_enabled True`, **`motion_enabled False`**, `audio_enabled True`, `eyes_enabled True` |
| voice | `voice_url ws://192.168.88.1:18800/v1/realtime`, `voice_token_len 43` (the length, never the token) |
| `env_keys_used` | `REACHYD_URL, REACHYD_TOKEN, BODY_CAMERA, BODY_AUDIO, CORTEX_WS_URL, CORTEX_AUTH_TOKEN` |

`motion_enabled False` confirmed from the process is decision 1 checked the way the
`.env` cannot check it.

### THE EARS WORK, and they beat the old app on the same sentence

Ryan said the same sentence twice, 17 minutes apart, in the same room — once to the
**old app** and once to the **shell**. This is the comparison the window existed for
and it was not planned; it fell out of the daemon outage:

| heard by | at | transcript |
|---|---|---|
| **old app** | 18:05:42.167Z | "The ears window is open. **A nine** Counting one, two, three, four, five" |
| **the shell** | 19:22:28.026Z | "The **year's** window is open and **I'm** counting one, two, three, four, five." |

Ryan's words were *"The ears window is open, and I am counting one, two, three, four,
five."* The shell's ears got every content word but "ears" → "year's"; the old app
lost "and I am" entirely and turned it into "A nine". **Same microphone, same room,
same STT engine — the difference is the path to it.**

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, role, substr(replace(text,char(10),' '),1,140)
      FROM turns WHERE ts > '2026-09-15T19:10:52Z' ORDER BY ts LIMIT 12;"

### The mic path, measured

| reading | value |
|---|---|
| `bytes_sent` (shell) | 24,932,352 over the window |
| `blocks_in` | 1,029 → **24,453** |
| **`blocks_dropped_full`** | **41, and it did not move** while he spoke |
| `dropped_no_socket` | 64, all before the link came up |
| `send_failures` | **0** |
| `dropped_muted` | 0 |
| brain socket `ba881995` | 24,934,400 bytes, `rate_bps` 32,157.8, `silent_s` 0.007, `quiet False` |

**`blocks_dropped_full` is a startup artefact, not back-pressure** — the number to
watch was whether it grew under speech, and it did not move once across 23,424
blocks.

### `position_source: device`, confirmed live

The brain's playback registry during the window:

    playback: {'sessions': 1, 'refused': 0, 'sources': {'reachy': 'device'},
               'frames': {'reachy': 56}, 'trusted': []}

**`sources: {reachy: device}` is Part E's `position_source` proven on hardware** —
the body's own device clock, not `buffer` and not `unread`, so the playback-keyed
gates were fed the number they were written for. `trusted: []` on the later read is
**not** a fault: `trusted` requires `fresh`, and by then the last playback frame was
minutes old. A stale window abstaining is the design.

### The gain block, and the eyes

`gain: {available True, changes 0, factor 1.0, level 100, unavailable_reason None}` —
`audioop` resolved on the robot, at unity, with the multiply skipped. **The eyes were
lit, confirmed by Ryan's own eye**, which is the only instrument for that one.

**`changes 0` is the whole of what that block says, and it is less than it
looks** — see *what this window did not run*, below.

### The DoA answer, which only the robot had — and a field that contradicts it

**Written 2026-09-16 from `bench/39/gx10-1/partF1/01-window-reads.txt`, the
19:29:04.715Z snapshot. It was read during the window and never written up**,
which is the same defect as a measurement that exists only in chat: the raw
held the answer to a question D.7 said only the robot could answer, and the
prose went to press without it.

    "doa": {"present": true, "reads": 10777, "speech_reads": 581,
            "errors": 0, "last_error": null,
            "absent_reason": "the array has not been probed yet"}

**D.7's *undetermined from this box* is discharged: the array is there.** 10,777
successful `get_DoA()` reads across the window, 581 of them while the gate
thought there was speech, **zero errors**. `reachy_mini` is not installed on
gx10-1 and there is no ReSpeaker here, so this reading could only ever have come
from the robot, and now it has.

**And the field that was supposed to make this legible says the opposite.**
`absent_reason` reads *"the array has not been probed yet"* **beside
`present: true` and 10,777 reads**. D.8 caught `absent_reason` being *null*
beside `present: false` — *"which cannot tell 'no array' from 'nobody
looked'"* — and fixed it; the fix is now producing the mirror fault, a
never-cleared reason asserting nobody looked while the counter beside it says
somebody looked ten thousand times.

**It is not a DoA fault; it is a reader that cannot disagree with its own
subject.** A field that says the same thing whatever the probe did is exactly
this slice's *check that measures nothing*, and the pre-flight could not catch
it because on gx10-1 `present` is always false, which is the one case where the
string is true. **What Pi-side item 10 asked — what the array exposes, and
whether it rides on `sensors` — is answered on the first half and open on the
second**: the values are read and nothing carries them anywhere.

### What this window did NOT run, and what is therefore still untested

**Steps 15, 16 and 17 of the twenty-eight were skipped**, and until this
paragraph was added on 2026-09-16 nothing in this section said so. They were
dropped live when *"the robot answered me in text and did not speak"* took the
window over — the driven-socket break below — and the diagnosis was the right
call. **Reporting the window as though the list had been finished was not.**

| step | what it was for | what the raw says instead |
|---|---|---|
| **15** | the mute press: `mic.bytes_sent` must stop rising while `dropped_muted` rises | `muted: false`, **`dropped_muted: 0`**, `send_failures: 0` — the gate has never been closed on the hardware |
| **16** | the unmute: the microphone comes back | never reached |
| **17** | Ryan moves the console's volume; the next buffer's amplitude changes and the `playback` frames do not | **`gain.changes: 0`**, `level 100`, `factor 1.0` — **the gain has never been changed on this robot, only read at unity** |

**Two things this slice most believes it proved are therefore still owed on
hardware**, and both are named at the top of the close's untested list:

* **Part D.3's mute, the privacy path.** D.3 said it plainly at the time — the
  test proves *the body does not call send*, not that nothing arrives at the
  gateway — and named the ingest counter as the check that would close it. The
  counter exists, it was watched all evening, and **it has never once watched a
  muted body**. What it *has* measured is the old app failing the same check:
  22.1 MB under a held button (D.5). **The counter-case is proven and the case
  is not**, which is the wrong way round for a privacy claim.
* **Part D.9's `volume` frame.** The pre-flight exercised the gain in-process on
  the robot at three levels with 512 bytes in and 512 out at each, and that is
  the orthogonality property, not the frame. **Console slider → route → frame →
  wire → `apply` → the speaker has never run end to end.** Ryan's complaint —
  *"the console doesn't change the volume of the robot"* — is the thing this
  part exists to fix, and it is the one sentence no reading in this file yet
  contradicts.

Both cost one console press each, and neither needs a wheel.

### THE BREAK: a driven socket speaks exactly one reply

**The robot heard every line and answered every line in text, and said exactly one
of them out loud.**

| stage | verdict |
|---|---|
| mic → brain | works |
| STT → turn | works — `voice: turn ended (silence:0.35)` at 19:22:28.019Z |
| turn → LLM reply | works — assistant turns at 19:22:36.575Z and 19:23:17.584Z, `finish_reason stop` |
| **reply → TTS** | **dead** |
| TTS → playback | one reply only |
| playback → sound | one reply only |

`POST http://192.168.200.2:8013/v1/audio/speech` appears **twice** since the switch —
19:13:29.024Z and 19:13:32.779Z — and never again. `tts_trace` has exactly **one**
row (19:13:41.249Z, 2 clauses, 50 chunks, 764,160 bytes, **15.92 s** at 24 kHz), and
the shell's speaker reports `samples_written 257,920` with `underruns 1`, consistent
with that one reply and nothing after it.

**The evidence that names the mechanism is `decode_pacing`, the same field on both
runs:**

| run | `hold_release` | `hold_s` |
|---|---|---|
| 19:13:31 — spoke | **`audio_sent`** | 0.145 |
| 19:23:17 — silent | **`cap`** | **4.001** |

The gateway waited out its full 4 s cap for an audio-sent event that could never
arrive, then wrote the turn anyway. That is why it presents as *"the robot ignored
me"* and not as an error.

**The cause, in the gateway's own words** (`brain/src/brain/gateway_voice/session.py:1898-1905`):

    # The reply this socket was speaking is over: `audio.cancelled` is
    # its terminal, and the Pi opens a new socket for the next reply.
    self._driven_done = True

`on_run_text` (:1426) opens with `if self._driven_done: return`, and :1475 states that
**both** terminal paths set it — `_end_audio`'s `audio.end` and `_cancel_tts`'s
`audio.cancelled`. So a driven socket is permanently spent after its first reply, and
every later reply's text is discarded **silently**: no TTS request, no error frame,
no row saying "refused". :1406's docstring says it outright — *"A driven socket
speaks exactly one reply."*

**The old app satisfied it; the log proves it.** `attached as driven speech` appears
with a *different* socket id each time — `652346e2`, `99303165`, `b00323c1`,
`9435c183`, `fd458f12`, `acb8d228`, `8c660995`, and `271f5da5` / `346fe805` at 18:05.
**Those last two are the zero-byte sockets from D.5's unmute edge, now explained**:
they are the old app opening a speech socket per reply, taking no microphone bytes on
it at all. The shell attached **once**, `ba881995` at 19:13:28.135Z, and that is the
only attach line in the window.

**This is the fault family pointed outward.** Task 39's pre-flight rule is *"a
docstring that names a caller is checked for a caller that exists"*. This is the same
fault aimed at a **peer's behaviour** — an assumption about how the other side opens
its sockets, asserted in a comment, with no check anywhere. Neither the body's tests
nor the contract conformance suite could catch it, because **both sides are
individually correct**. Body protocol v2 chose one duplex socket for the body's
lifetime deliberately (Part D); the gateway's one-reply-per-socket is the v1 shape
left standing.

**Decision (planning, 2026-09-15): the contract changes, not the shell.** A driven
socket may speak many replies in sequence; `_driven_done` becomes per-reply state
cleared when a new run attaches. The v1 path stays byte-identical — one reply then
close is a special case of many.

### Found, not fixed: the store socket is dropping oversized lines

Unrelated to F.1 and worth its own item. `brain/src/brain/store/server.py:194` calls
`reader.readline()` on an asyncio stream whose default limit is 64 KiB, and a line
over that raises:

    asyncio.exceptions.LimitOverrunError: Separator is found, but chunk is longer than limit
    → ValueError: Separator is found, but chunk is longer than limit
      (store/server.py:194, in _serve)

**304,957 incidents**, first at **2026-09-14 04:37:28**, continuing now:

    grep -c "^ValueError: Separator is found" ~/.local/state/hexapod/log/brain.log   # 304957
    grep -B 8 "Separator is found" ~/.local/state/hexapod/log/brain.log | grep -oE "^2026-09-[0-9]{2}" | sort | uniq -c
    # 149952  2026-09-14
    # 155001  2026-09-15

That is roughly **2.6 a second**, every one of them a write that did not land, and
the client is never told. **Open question for the next slice: which client writes a
line longer than 64 KiB to `/run/user/1000/hexapod/store.sock`?** An embedding row
and a large perception payload are the two candidates worth checking first. It goes
on the Phase 4 next-slice list, not into this window.

### F.1 close: the teardown measured on the robot, and the eleventh line found where it was predicted

**The stop, 2026-09-15:** posted 19:30:32.416Z, returned **`null`** — no error — in
**1.598 s**. `current-app-status` **`null`** and the robot lock **free** at
19:30:39.402Z. No `ERROR`, no second stop, no deadlock: the shell stops the way the
old app did not.

**The eleven steps, from the robot's own journal** (`journalctl --utc -o short-iso
-t hexapod-body`), against the bounds compiled into the plan:

| # | step | took | bound |
|---|---|---|---|
| 1 | audio | 0.111 s | 0.75 |
| 2 | status | 0.000 s | 0.10 |
| 3 | link | 0.002 s | 0.50 |
| 4 | pose_out | 0.000 s | 0.10 |
| 5 | motion | 0.000 s | 3.00 |
| 6 | sdk | 0.000 s | 0.50 |
| 7 | eyes | 0.303 s | 1.50 |
| 8 | poller | 0.001 s | 0.10 |
| 9 | camera | 0.501 s | 3.00 |
| 10 | http | 0.078 s | 0.25 |
| 11 | journal | 0.001 s | 0.20 |

    body.app: teardown: 10 steps in 0.997s (budget 10.00s); every step completed;
              1 step(s) follow this line, where the journal closes

**0.998 s against a 10.00 s budget**, every step inside its own bound, `audio` first
and `journal` last. The camera's own lines are there too — threads joined in
0.444 s, pipeline stopped in 0.054 s — inside the camera step's 0.501 s.

**And B.5's corrected prediction was exactly right, in all three particulars.** The
prefix is `i/11`; the summary counts **10** because `Report.summary` reads
`self.results` before the journal step runs; and the eleventh line does **not**
appear under `-t hexapod-body` at all. It is under the daemon's unit, re-emitted by
the launcher after the shell's journal writer has closed:

    2026-09-15T19:30:33Z  daemon_launcher.sh[2298875]: reachy_mini.apps.manager.runner - INFO -
      hexapod-body: body.app: teardown step 11/11 journal: ok in 0.001s (bound 0.20s)

Then `App stopped successfully` and `RobotAppLock: released by local app 'body'` at
19:30:34Z. **A prediction corrected before the window is a window not spent
explaining a discrepancy** — this one cost nothing to read because the correction
told the reader which unit to look in.

**Back up, and left running** per Ryan's *"we don't need to switch back to the old
app if we're progressing on the new one"*: `start-app/body` posted 19:31:02.042Z,
returned `starting` in 0.127 s, `running` by 19:31:08.623Z and steady through
19:31:20.707Z; **camera 200 and `healthz` 200** at 19:31:23.749Z.

**The way back is no longer part of every window.** The shell is the running app
from here; the old app stays installed and startable, which is the fallback and is
proven rather than re-proven per window. The self-heal stays **disarmed** for as
long as the shell is the running app — disarmed at 18:07:06.579Z, and the re-arm
belongs to whichever window hands the robot back.

---

## F.1b: the gateway learns to speak twice

The fix for F.1's break, landed the same evening at **`dcdf087`**. The decision was
planning's: **the contract changes, not the shell** — body protocol v2 chose one
duplex socket for the body's lifetime deliberately (Part D), so the gateway's
one-reply-per-socket is the v1 shape left standing.

### The shape

`_driven_done` becomes **per-reply state**. `DRIVEN_REPLY_STATE` is a module-level
dict of *name → opening value*; `_begin_reply()` sets exactly those. All fourteen
readers were audited, and **four of them — the floor's `Speaker` probe, the attach
guard, `drop_speech` and `_end_audio` — now read one predicate**,
`_reply_in_progress()`, so the probe and the guard cannot drift apart. It is still
two attribute reads with no await, because `holds_floor` is called with the floor's
lock held.

**The reset is guarded by a test, not by care.** The per-reply dataclass was
considered and rejected for a reason worth recording: those fields are shared with
drive mode and read at roughly a hundred sites, and *a dataclass only protects the
fields somebody remembered to put in it*. Instead
`test_no_per_reply_state_survives_into_the_next_reply` photographs the socket's own
scalars at its first attach and again at its third — **with a cancelled reply in
between, so the barge path's flags are exercised** — and requires them equal apart
from an explicit `CUMULATIVE` allowlist. A per-reply field added later and left out
of the dict **fails that test without anyone extending it**. Writing it found two
real leaks in the first draft.

`_utterance_open` is deliberately **not** in the dict: an open `audio.start` is not
something an attach may silently forget, so the attach is refused while one is open.

**And the silent discard is now loud.** `on_run_text` returned on `_driven_done`
with no log, no error frame and no row — that silence is the only reason three lost
replies left no trace but a `decode_pacing` row waiting out its cap.
`_note_late_text` now says so, once per reply rather than once per delta.

### It was in a contract, not only in comments

`docs/contracts/voice-protocol-v1.md` **§10.1** — *"How many | exactly one per
socket"* — plus §10.2, §10.3 and §10.4. All amended, the schema's `driven`
description with them, and a **§10.7 change log added** because the file had none:
it freezes a wire lifted from RRRobot. The sentence that makes the change safe is
**"one reply then close is a special case of many"** — the v1 old-app path is
byte-identical.

### Two findings from the fix

* **The clearing hook already existed.** The shell sends a driven `tts` **per
  reply** on its one socket (`body/shell/audio.py` `begin_speech`), so
  `attach_driven` was already being called four times and returning at its first
  line. No new frame, no shell change, nothing to reinstall on the Pi.
* **`RunObserver.attach` was not idempotent** — a sink listed twice would have
  spoken the reply **double**. Fixed. Otherwise `driven.py` needed no behavioural
  change: every terminal path already detaches, which is correct, because `_begin`
  drops sinks bound to the previous run.

### Seen to fail, and honest about the one that cannot

`bench/39/gx10-1/partF1/02-seen-to-fail.txt`. Run 1 against `HEAD` **cannot even
collect** the test file (`ImportError: DRIVEN_REPLY_STATE`); run 2 shims that one
import, prints the diff, and gives **`FFF.FF`**, each failure naming the reply that
never reached its terminal. **The v1-shape test passes before and after by
construction** — it is the regression guard on the half that must not move — and the
evidence file says so rather than dressing it up as a fifth failure. **321 passed**
across the gateway, contract, turn-marks and playback suites.

### Published, and the shell re-attached by itself

| step | reading |
|---|---|
| `make units-install` | 19:59:06.653Z |
| restart, clean tree at `dcdf087` | 19:59:12.569Z, returned in **0.304 s** |
| `systemctl --user show` | `MainPID 2360040`, `TimeoutStopUSec 10s`, `KillMode control-group` |
| brain `/health` | `status: ok` at 19:59:31.535Z |
| **the shell's link** | `connected True`, **`connects 2`, `reconnects 1`, `hello_seen 2`**, `identity_verified True`, `may_speak True`, `last_close_code 1012`, `backoff_s 1.0` |
| `mic_ingest`, new socket | `a09b9a5b`, 548,864 bytes, `rate_bps` 31,812.1, `quiet False` |
| the shell | still 0.4.0, untouched, `audio state ok`, `send_failures 0` |

**The body was not reinstalled and not restarted.** The reconnect is the shell's own
backoff doing what D.3 measured, and `hello_seen 2` is the second handshake on a
process that has only ever had one socket open at a time.

### The six checks the next window reads, in order of strength

1. brain log: `voice: socket <id> attached as driven speech (reply 2 on this
   socket)`, then 3, 4 — **the same socket id with an incrementing count**. The
   counter is new and exists for exactly this: before, the log showed nine different
   socket ids for the old app and one line for the shell.
2. `POST /v1/audio/speech` **at least once per reply**, not two for the window.
3. `decode_pacing`: `hold_release: "audio_sent"` with a sub-second `hold_s` on the
   2nd, 3rd and 4th runs — **not `"cap"` at 4.001 s**. That row caught the fault and
   is the cleanest instrument for the fix.
4. `turn_marks`: one row per reply, all `driven: true`, **one shared `socket_id`**,
   distinct `run_id`s.
5. `speech_outcome` on each assistant turn = `spoken`, not NULL.
6. **Negative check**: no `was handed N chars after its reply ended` warning. If it
   appears, a reply was still dropped — and the record now says so out loud.

### Two decisions taken, neither built during the window

* **`_tts_failed` becomes per-reply state** in `DRIVEN_REPLY_STATE`, **after F.2**.
  On a lifetime socket a sticky failure mutes the whole session; the shell already
  reports its own audio faults, and *a reply that failed is one row, not a mute
  robot*. That resolves contract **ambiguity 8** in the other direction, with a
  change-log line and a test seen to fail: **a failed reply followed by a spoken one
  on the same socket**.
* **The body-side gap goes to the Phase 4 next-slice list**, not fixed here.
  `_on_assistant_delta` refuses to attach while its current run is neither ended nor
  cancelled, and `run.ended` is only set by `audio.end`; so a run that streams **and
  finishes** while the previous reply is still playing, uncancelled, never gets a
  driven request. Any later delta recovers it, so it bites only a run with no deltas
  after the previous reply's `audio.end` — a console-submitted turn while the robot
  is talking. The fix is `begin_speech` re-arming on **run end** rather than on
  delta, which is a shell change with a reinstall.

---

## The store was dropping every room update, and the bound it violated was its own

Found while answering a question about the camera during F.1, and fixed the same
evening at **`6f1b0d0`**. It had been running for a day and a half.

### The symptom Ryan heard

Every reply all evening was about being blind — *"I've been blind for seventeen
hours"*, *"the camera's been dark since Sunday"*. **The camera was fine.**
Perception's newest `tick_summary` at 20:43:20.732Z: **481 ticks, `in_hz` 8.005,
`fresh_hz` 5.559, zero `camera_fault` rows**, `gist_call` ok on a real 1920×1080
frame, and a direct read of `latest.jpg` answering 200 with `X-Frame-Age-Ms`
**192.592**.

What was wrong was the **record**. `state.room_now` — the row the brain reads to
know whether it can see — was **frozen at 2026-09-15T03:22:16.650Z**, seventeen
hours old, saying `camera_ok: false, camera: "error", people: 0`. The robot was
telling its owner the truth about what it could read.

### The cause: a declared bound that nothing enforced, guarding a check that could never fire

`brain/src/brain/store/server.py` has declared `MAX_LINE = 8 MiB` since task 31,
**with a comment justifying the number** — and never passed it to asyncio.
`asyncio.start_unix_server` defaults its `StreamReader` to **64 KiB**, so
`readline()` raised `LimitOverrunError` → `ValueError` straight out of `_serve`,
killed the connection, and **put nothing on the wire**. The `len(line) > MAX_LINE`
check twelve lines below was **unreachable code**: `readline()` had already raised.

**The real bound was 128× smaller than the number written two lines above it.**

That is this slice's fault family in its purest form — not a reader with no writer
but a *bound with no enforcer*, with a dead check standing where the enforcement
was supposed to be, and both sides reporting healthy while every write died.

### What it cost, with the queries

| reading | value |
|---|---|
| `grep -c "^ValueError: Separator is found" ~/.local/state/hexapod/log/brain.log` | **304,957** since 2026-09-14T04:37:28 |
| `grep -c "set failed" ~/.local/state/hexapod/log/perception.log` | **154,149** |
| of those, `state[room_now]` | **153,876** |
| `state.room_now` last landed row | 1,807 bytes, 03:22:16.650Z |

Perception logged every failure — `store[perception] set failed: store socket
closed mid-call; state[room_now]` — several times a second, for seventeen hours, on
a path nobody was watching. The brain logged a stack trace with no key in it. **No
health surface on either side carried the fact.**

### The fix is the declared number, not a new one

`limit=MAX_LINE` on both the server and the client. Choosing the number already in
the file makes the declared bound the real one rather than adding a second number
to disagree with it. 8 MiB is ~4,600× a healthy room row and 160× the largest live
`state` row. **Length-prefixed framing is the correct shape and is named at the
constant as Phase 4 next-slice work: this raise is a bound, not a design.**

**And it answers now instead of dying.** An over-long line gets the dispatcher's own
error shape — `{"id": null, "ok": false, "error": {"type": "LineTooLong", …}}` — so
`StoreClient` re-raises it like any other `StoreError` and **the connection
survives**. Both silent `return`s in `_serve` are replies.

**And both sides count it where a health read looks.** `/health.store_server` now
carries `{path, clients, max_line, refused, oversize}` — and `StoreServer.refused`
had carried the comment *"for `/health`"* since task 31 with **nothing ever reading
it**, so that gap closed too. Perception's `tick_summary` gains a `store` block and
a scalar `faults.store_writes` beside its existing five. On 2026-09-14/15 that
would have read **~2,800 per 60 s window for seventeen hours**.

**Seen to fail**: a 70 KiB line against `HEAD`'s server, in a scratch copy with
`git show HEAD:…server.py` first on `PYTHONPATH` so the working tree is never
touched — 4 failed carrying the exact live text, 4 passed after. **610 passed**
across the store, perception, row-key and console suites.

### Confirmed live

| reading | value |
|---|---|
| brain restart | 20:58:11.586Z on `6f1b0d0`, session confirmed quiet first |
| perception restart | 20:58:17.189Z |
| `/health.store_server` | `max_line 8388608`, `refused 0`, `oversize 0` |
| `ValueError` after the restart | **0** |
| perception `set failed` after its restart | **0** |
| `tick_summary.store` | `{calls 275, failures 0, consecutive_failures 0, ok true}` |
| **`state.room_now`** | `ts 21:00:25.132Z`, `camera ok`, **`people 1`, `names ["Ryan"]`** |

### A correction to my own instrument, recorded because the number was sent

My first count of "`ValueError` incidents since the restart" read **308,032** and was
**wrong**. I used `awk '$0 >= "2026-09-15 20:58:12"'`, but the `ValueError:` lines
carry **no timestamp**, and `"V"` sorts above `"2"` — so every such line in the
whole file matched. Anchored by line number instead, the answer is **0**. The
instrument was broken, not the fix; and it is the same shape as the `datetime()`
cutoff fault from this morning — **a filter that silently does not filter**.

Two more corrections to claims I had already sent: **`mind.predict` (52,492 bytes)
was never at risk**, because the brain writes it in-process and never over the
socket; and **the brain has no production store client at all** — `StoreClient`
appears only in tests, so the brain's surface for this fault is the server-side
counters.

### Filed, not fixed

* **The room row's real disease is `objects`.** `perception/src/perception/room.py:709`
  folds `objects.model.admitted()` — *every object ever admitted* — rather than the
  `located()` filter directly below it. `admitted` is sticky and never cleared
  (`objects.py:450`); `object_should_leave`'s own docstring says it *"Returns False
  for every real input on this slice"*; and startup rehydrates up to
  `OBJECT_REHYDRATE_LIMIT = 1000` straight back to `admitted=True`
  (`objects.py:613-636`, `:367`). At ~120 bytes each, **~540 objects crosses 64 KiB
  and 1,000 reaches ~120 KB**. `roster`, `identity_states`, `events` and `gaze` are
  all bounded, and no embeddings reach the row. **8 MiB buys ~70,000 objects of
  headroom, not a cure** — the row grows monotonically with every object ever seen
  and will re-cross any limit eventually. Phase 4 next-slice item.
* **`brain/src/brain/console/health.py:372`** still answers *"perception is Phase 4;
  no perception process exists yet"* while perception is running — a second check
  that measures nothing, on the same endpoint.

  > **DATED CORRECTION, 2026-09-25 (task 111 A.2).** The line is now
  > `health.py:388` (the citation rotted) and it was worse than "a check that
  > measures nothing": it was **pinned in place** by a contract test,
  > `tests/contract/test_console_api.py:561`, which asserted the exact
  > sentence. Both were changed in one commit today: the reason now names
  > perception's own unit and says its health is read from the rows it writes
  > to the store (`source='perception'`, **140,225** rows,
  > 2026-09-11T23:56:34.817Z → 2026-09-25T19:54:38.797Z). `available` stays
  > `False` and still means what it meant — the brain never imports perception
  > and has no reachability probe for it; putting perception in `UNITS` is the
  > real fix and is a restart. **NOT YET LIVE**: this is a tree change, no
  > restart was taken, so the running brain still answers the old sentence
  > until Ryan restarts it.

---

## Part F.2: the scripted conversation, with a barge and a silence

**Ran live with Ryan, 2026-09-15, 21:49:03.129Z to 21:50:52.882Z (gx10-1 UTC),** on
the same running shell as F.1 — no switch, no restart. Raw in
`bench/39/gx10-1/partF2/`.

### Why live and not the replay, recorded as the gate's reading

The brief offered results 30 Part C's recording replayed against the shell. **It
cannot be done without breaking a rule.** The recording can only be injected at the
gateway, which means either the live `reachy` session — *the live session is never a
bench* — or a bench session, which would exercise **none** of the robot's
microphone, speaker, echo or playback-position path. F.2's entire subject is
barge-in **against the robot's own voice in the room**, and a replay cannot produce
that. So the gate is read as the live conversation's shape against the recording's:
turns match, barge cancels and clears, echo never fires, first-clause floor held.

### Part 1 — a clean exchange

> *"Tell me a few sentences of what you see in the room right now."* — 21:49:03.129Z

| reading | value |
|---|---|
| reply | 21:49:15.757Z, **`spoken`**, **37,640 ms** |
| terminal | `turn_marks` reason **`audio_end`** at 21:49:39.987Z, `driven: true` |
| socket | `d92d8569` |
| gate | `presence:present rest:awake floor:solo`, `admit: true`, speaker `speaker_1` |

**`presence:present` is the store fix showing up in the gate's own trace.** Every
gate row before 21:00 tonight read `presence:daemon-stale`. The brain could not see
him; now it can, and the gate says so.

### Part 2 — the barge

> *"Now tell me the whole story of what happened here tonight slowly."* — 21:49:57.540Z
> then, **0.7 s into the reply's audio**: *"Stop. What time is it?"* — 21:50:15.544Z

The `speech_dropped` row, in full, is the best single artefact this slice has
produced:

| field | value | what it settles |
|---|---|---|
| `why` | `barge` | |
| `barge_fired` | **`true`** | |
| **`barge_audible_source`** | **`playback`** | **the body's own playback frame decided audibility — not the gateway's send state.** Part E's whole design, on hardware |
| **`barge_position_source`** | **`device`** | the device clock, trusted; not `buffer`, not `unread` |
| `barge_echo` | **`no_text_match`** | the heard words are not the words being played, so this is a person, not an echo |
| `barge_gate` | `onset_during_playback` | |
| `heard_text` / `heard_words` / `heard_kind` | `"Stop"` / 1 / `partial` | it fired on a **one-word partial** |
| `heard_ms_before_abort` | **766.2 ms** | |
| `speaking_audio_ms` | **11,240** | audio *sent* |
| `speaking_elapsed_ms` | **8,921** | audio *elapsed* |
| `unspoken_chars` | 90 | never spoken |
| `spoke` | `true` → `speech_outcome` **`cut`** | some of it was heard, so `cut` and not `cancelled` |

**`speaking_audio_ms` 11,240 against `speaking_elapsed_ms` 8,921 is `audio.end` ≠
end of playback, measured in the field**: **2.3 s** of this reply had been sent and
not yet heard at the moment of the barge. That is the gap Part D named and the
reason the echo check keys on position rather than on the send.

**And the reply after the barge spoke, on the same socket**: 21:50:20.555Z,
`decode_pacing` `hold_release: "audio_sent"` at `hold_s` **0.517**, `speech_outcome`
**`spoken`**, 17,920 ms, `audio_end` at 21:50:31.088Z, socket `d92d8569`
throughout. **F.1b's fix exercised under a live barge** — the cancel path leaves the
socket able to speak, which until tonight was only a fixture's claim.

### Part 3 — the silence, and the reading no window had ever taken

> *"Count from one to twenty."* — 21:50:41.436Z, then **Ryan said nothing at all.**

| reading | value |
|---|---|
| reply | 21:50:44.984Z, **`spoken`**, **13,160 ms**, `hold_release: audio_sent` at 0.557 s |
| terminal | `audio_end` 21:50:52.882Z |
| **`speech_dropped` rows during the count** | **ZERO** |

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT COUNT(*) FROM ledger WHERE source='gateway'
        AND json_extract(json,'\$.event')='speech_dropped'
        AND ts BETWEEN '2026-09-15T21:50:44Z' AND '2026-09-15T21:50:54Z';"   -- 0

**The robot counted to twenty out loud, into its own microphone, and did not
interrupt itself.** The mic was live throughout — `bytes_sent` climbing, `muted`
false — so the gateway heard every word of it and did not treat one of them as a
person taking the floor. This is the echo gate's first exercise in a real room, and
it is the half that cannot be tested any other way.

### The gate's four items

| item | reading | row |
|---|---|---|
| turns match the recording's shape | 3 asks, 3 replies, 1 barge | `02-turns.txt` |
| barge cancels **and clears** | `barge_fired true`, then the next reply `spoken` on the same socket | `speech_dropped` + `decode_pacing` 21:50:20.555Z |
| echo never fires | zero `speech_dropped` across 13.2 s of the robot's own voice | the count above |
| first-clause floor held | `first_clause_spoken_chars` 12 / 67 / 47, none below the floor | `decode_pacing` ×3 |

### What fired that should not have, and what did not fire that should

**Nothing.** No false barge, no dropped reply, no late-text warning, no
`speech_dropped` outside the one Ryan caused.

**One field is empty and worth naming rather than passing over**: `barge_votes` is
`[]` on the barge row. The verdict came from `barge_gate: onset_during_playback` —
the arming path — so no per-rule votes were recorded. **A vote list that is empty on
the one path that fires is a field that cannot disagree with its verdict**, which is
this slice's own definition of a check that measures nothing. It is not a fault in
the barge; it is a gap in the record of *why* the barge was right. Filed for the
next slice.

**Separately, and not F.2's subject**: asked the time at 21:50:15Z (22:50 BST), the
robot answered *"Two fifty. Tuesday afternoon."* — the day is right and the hour is
not, and `tool_loop` for that run shows `iterations: 0, calls: 0`, so it answered
from context rather than reading a clock. **The robot has no clock it consults.**
Filed; it is the same family as every other fault tonight — an answer with no
instrument behind it.

### Ryan's judgement of the voice

Asked, through planning, to set aside *what* the robot said and judge the voice
itself — the timing of when it starts and stops, whether it talks over him or
leaves him hanging, and whether interrupting it felt natural or like fighting it.

> **"it felt natural"**

Recorded 2026-09-15T22:04:37Z (gx10-1 UTC, read in the same call as this line). **The voice is done
for this slice.** No threshold is tuned on the strength of a passing measurement:
the numbers said the machinery was right and the only remaining question was the
one no row can answer.

---

## After the voice: a failed reply is one row, and the robot can make a sound that is not speech

Two brain-side changes that follow from the body holding **one socket for its whole
life** instead of one per reply. Committed at **`ebd269a`**.

**Hash corrected 2026-09-16.** This read `b916bfc` until the close was written;
that commit was rewritten by a rebase and is not in `main`. `ebd269a` is its
replayed twin, content identical by `git patch-id --stable`.

### `_tts_failed` becomes per-reply — and the flag that must NOT

Sticky for the socket's life was harmless when the Pi opened a socket per reply.
On a lifetime socket it means **one TTS backend blip mutes the robot until the app
restarts**. Planning's sentence, which is the whole rule: *a reply that failed is
one row, not a mute robot.*

**The divergent reader was a setter, and moving the flag alone would have made
things worse.** `_observer is None` — *"this brain has no run watcher"* — borrowed
the same flag. That is a property of the **build**, set once at socket open and
still true on reply 200; cleared per reply it would have re-errored on **every
reply for ever**. It is now its own sticky `_driven_unavailable`. **The split is
proved by a test nobody edited**: `tests/contract/test_voice_protocol_v1.py::`
`test_a_driven_request_with_no_run_watcher_is_tts_unavailable` passes
**unmodified**, which is the evidence that the amendment is scoped to the TTS
backend and reaches nothing else.

**And the gate had to move too.** `on_tts` tested the flag at its very first line,
**above** the driven dispatch, so it dropped the next reply's *attach* rather than
the failed reply's remaining clauses — and `_begin_reply()` runs *inside*
`attach_driven`, below the line that returned, so the clear could never have been
reached. A per-reply flag behind a socket-level gate is a fix that reads correct
and does nothing.

**No consecutive-failure bound, deliberately, with the argument recorded** — this
was asked for explicitly and the answer is no:

* a bound of N is **the same fault at N instead of 1**: silent for good on reply
  N+1, app restart to recover;
* what makes unbounded safe is that **nothing retries** — one health check per
  *reply*, and a reply exists only because a person spoke, so the rate is the
  conversation's, not a loop's;
* and the thing being failed over is **`tts-qwen3-vc`, a unit the console restarts
  mid-conversation** (it is in `ROBOT_ACTIONS`; a voice clone does exactly that), so
  a sticky flag would **routinely outlive the outage that set it**.

`_tts_failures` counts consecutive failures for the log and **decides nothing** —
a number that moves, not a gate. Contract **ambiguity 8 is marked RESOLVED** with a
§10.7 change-log entry and a new §10.4 row for the unreachable-backend case.

### `build_sfx` gets its caller: the robot has never made a sound that was not speech

`brain/src/brain/body/v2.py:564` `build_sfx` **had no caller anywhere in the
brain**, while the shell has handled `sfx` frames all along with nine banks and
**361,564 bytes** of synthesised audio loaded and `sfx.played` at **0** for the life
of the project. A builder with no sender — and the practical cost was measured
tonight: with no non-speech sound available, **the speaker path could not be tested
without a full LLM reply**, which is what left the 19:13 question open for an hour.

**Two events, both evidenced from the old app rather than chosen:**

| event | shape | source (read-only) |
|---|---|---|
| filler on a long hold | `THINKING_DELAY_S = 1.0`, armed on an ack with a **real** `run_id`, cancelled by the first delta | `audio_coordinator.py:107`, armed `:1762`, null-run early return `:1746-1752` |
| tool chirp | on `tool_call`, **start only** | `main.py:641-643` — exactly one such broadcast in the whole old brain, so there is no end event to chirp on |

**The median case makes no sound at all**: a reply that starts inside a second
cancels the filler before it plays.

**The bank is `ambient`, not `thinking`, and that is a measured choice.** The old
app looped `_ambient_bank` and reached `_thinking_bank` only through the fallback
`self._ambient_bank or self._thinking_bank` (`audio_subprocess.py:2443`), which
never fired — **the `thinking` bank has never played a clip in service**. The shell
reproduces the old level split in its render (`think * 0.6` against `think`), so
sending `thinking` would be **louder than anything Ryan has ever lived with**.
Asserted on the rendered bytes, not on the name.

**A closed set on both sides**: `v2.SFX_BANKS` raises on any other name, exactly as
`build_look_at` does for `LOOK_KINDS`, and a test asserts `v2.SFX_BANKS` equals the
shell's own `SfxBanks().names()` — the two-sided conformance this repo already uses
for `POSITION_SOURCES`. **`beeps_enabled` was checked, not assumed**: contract 4.7
puts that gate on the **body** (*"a body that reconnected to a brain that forgot
still cannot make a noise it was told not to"*), so the brain does not refuse, and a
test asserts that direction.

**The console can now play a beep**, behind the same token as every other robot
action: `"beep"` joins `ROBOT_ACTIONS` and the route authorises **before** it looks
at the action, so membership is the whole wiring and no new auth path exists. This
is the control that makes the speaker testable with no reply at all — `sfx.played`
is the read, and `sfx.dropped_beeps_off` / `sfx.dropped_unknown_bank` are the two
ways it can fail quietly.

### Owed: the `ack` chirp, not built and not guessed

The one real candidate left out. The old app gated it on
`play_chirp = not (reply_was_audible or clobbered_tts)` with **one chirp per
utterance** (`audio_coordinator.py:1589-1591`) — **state this tap does not have**.
Building it would mean inventing the state, and the sound is Ryan's to want or not.

**Recorded as the shape it would take** if he says yes: the gate is *"no audible
reply and not clobbered"*, once per utterance, which needs the tap to know whether
the reply that just ended was heard (the `speech_outcome` it already writes) and
whether a clobber occurred. Asked of him; if he has not answered by the time the
wheel lands, it is not built and this paragraph is the record.

**He answered, and it was built. See *The acknowledgement chirp* below**
(2026-09-16 pointer; it landed at `84d50e4` the same night). **The shape above
is wrong in its first term and the section says how**: *"no audible reply"* is
not a fact the tap has to wait for, because the old app never waited for it
either — its rule reads backwards, not forwards. This paragraph is left as
written because the mistake in it is the finding.

---

## Part G, the build: the body follows again — and "abandoned" turned out to mean "unsupervised"

Three items in one wheel, **body 0.5.0**, sha256
`5e6869146286ec3214c5de5e9b7c22530508bf9503fecb354d87c10538fc181b`, 43 files,
`Requires-Dist` **0**, installed on the robot 2026-09-15 22:45:10Z.

### The body-follow lift

The SDK's automatic body yaw is **spill, not follow** (settled by the read above),
so the old app's **five-second consensus** had to be lifted. `BodyFollow` is a state
machine over **one number — the *commanded* head yaw** — and a monotonic clock;
arbitration lives in the single place a body yaw leaves the package and returns the
**larger absolute of spill and follow, sign preserved**, which is §7's rule that *a
joint at its limit must not wait on a slow consensus loop*.

Carried with citations: the 5 s hold, 8° jitter, 5° dead zone, 90° clamp; the window
measured on the **commanded** yaw rather than the demand; the dead zone measured
against the body **target** rather than its position; **a fire clears the window
rather than restarting it**; and a brief dropout inside `face_lost_delay` not
resetting the window — which in the old app fell out of a call site and is a named
method here.

**Dropped, and the reason is itself a finding**: `_BODY_FOLLOW_OMEGA = 1.5` and
`_ZETA = 1.0` are **dead code in the old app** — defined, commented at length,
referenced by nothing in the whole checkout. The ramp is the integrator's own
channel, as its own line says. A fresh instance of rules §17's family, found by
lifting rather than by reading.

**The clock is `time.monotonic`**, not the wire clock: this measures how long *this
body's* head has been still, and rules 19.3 says the motion system has one
clock-domain crossing and this is not it.

**The flag is asserted, never inherited**, and its record is three distinct readings
on `/status` — `null` (never asserted), `asserted: true`, `asserted: false` with the
error. Confirmed live at 22:47:49Z: `{"requested": true, "asserted": true, "error":
null}`.

### The orphaned run, bounded by measurement

Cleared on the link's reconnect — through `_cancel_run`, **not** `run = None`, so the
epoch bumps and stale PCM stops landing — and on `UNSTARTED_RUN_DEADLINE_S = 15.0`
for the brain that dies **without** a close frame, which is the case that has no
reconnect to hang a fix on.

**The 15 s is justified against tonight's own numbers**: the gateway's clause hold is
capped at 4.0 s and was **measured at its cap** (`hold_release: "cap"`, `hold_s`
4.001), and `t_first_chunk_ms` across F.2's four `tts_trace` rows is 575–599 ms — so
the slowest measured attach-to-first-audio is **≈4.6 s**. Fifteen is more than 3× it
and not less than the module's own backstop for a run that *did* start: **a run that
never started is not more urgent than one that stalled mid-reply.**

### The start pose, and the two faults it found on the robot

Built as task 40 B.2 specifies, **landed early** (pointer: task 40 B.2) because Ryan
noticed the rest pose within seconds and Part G's window runs with motion **on**,
where a head at rest under lit eyes would contaminate the judgement that window
exists to collect.

**Every call individually guarded, including `enable_motors()`** — the one line the
daemon left bare, and a transient motor-bus error through it deadlocked the daemon
tonight and cost fifty minutes.

Then it ran on the robot, and **both** of the following are true of the same start:

| the journal, 22:47:31Z | `/status`, 22:47:49Z |
|---|---|
| `start assert start_pose: OVERRAN its 4.00s bound and was ABANDONED on thread body-teardown-start_pose` | `step: {bound_s 4.0, elapsed_s 4.001, outcome "overran"}` |
| `start pose: {… 'pose': None …}` | `pose: {attempted true, enabled_motors true, goto true, goto_s 2.0, settled_s 0.0, errors []}` |

**Fault 1 — the bound was timing a network connect, not a motion.** The app started
at 22:47:26Z and `SDK seam built` landed at **22:47:31Z**: constructing `ReachyMini`
on this Pi takes **~4.5 s**, which alone exceeds the entire 4.0 s bound before a
single pose call is made. The bound exists to stop a *motion* hanging.

**Fault 2, the serious one — an abandoned step kept running and rewrote its own
verdict's evidence.** At 22:47:31Z the step was declared overrun and abandoned with
`pose: None`. The abandoned thread then **carried on**, completed the pose, and
filled the record in; `borrowed client released` at 22:47:33Z. A reader at 22:47:49Z
sees a **fully successful pose sitting under an `overran` outcome**, with nothing on
the row to say which came first.

**So "abandoned" meant *unsupervised*, not *stopped*** — and the head did reach
neutral, about a second and a half after we had declared the attempt given up on.
**Two readings of one event that disagree, produced by our own abandonment path.**
It is the fault family this entire slice has been finding, and this time we built it
ourselves, which is the sharpest possible evidence that naming a family is not the
same as being immune to it.

**Why this blocks Part G's window rather than merely annoying us**:
`start_pose.step.outcome` is the field the window reads to decide whether the head's
state at window start is trustworthy. With the bound firing on **every healthy
start**, it reads `overran` every time. **A check that fails on every good run tells
you nothing** — the sentence this slice has now written five times.

### 0.5.1's shape, decided before it was built

* the client borrow moves **outside** the pose step, with its own bound and its own
  line if the construction needs one — it is a network service and can hang too;
* the pose bound then covers only the pose calls, justified against the measured
  2.0 s goto plus daemon round trips;
* the abandonment **either truly cancels, or the late completion is recorded as its
  own timestamped fact under the `overran` outcome** — never a success overwriting
  the evidence the verdict was computed from;
* `settled_s: 0.0` is made to say **which** it means: skipped because the bound
  fired, or never waited at all;
* and `run_step`'s *"the stop carries on without it"* is fixed for a step that runs
  at **start** — the same borrowed-wording family as the `label` parameter.

### A trap worth carrying out of this slice

From the seen-to-fail work: **CPython stores a `.pyc`'s source mtime at one-second
resolution.** A restore landing in the same second as the reversal's compile left the
interpreter running **reversed bytecode against correct source**, with
`inspect.getsource` showing the right code beside it. Any edit–run–revert loop on
this box clears `__pycache__` before its result is believed.

### Three confirmations nobody set out to collect

Read at **2026-09-15T22:55:46.187Z** (gx10-1 UTC, same call), eight minutes after the
0.5.0 publish, while Ryan was using the robot in the ordinary way. Nothing was
touched to produce them.

**1. The robot made a sound that is not speech, for the first time in this project's
life.**

    curl -s http://192.168.88.2:8765/status | python3 -c '…["audio_detail"]["sfx"]'     -> played: 13
    curl -s http://127.0.0.1:18792/health | python3 -c '…["body"]["sfx"]'
      -> {armed: 4, filler_sent: 1, filler_stopped: 1, cancelled_before_sound: 3, tool_sent: 0}

**The asymmetry is the design, not a partial failure.** Four replies armed the 1.0 s
filler timer; **three were cancelled before any sound** because the reply began
inside a second; one was slow enough to play. *The median case makes no sound at
all*, which is what the old app's own comment said it should do. `build_sfx` had no
caller for the life of the project until tonight.

**2. The arrival wake fired — and could not have done this morning.**

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, role, substr(replace(text,char(10),' '),1,80), speech_outcome
      FROM turns WHERE ts > '2026-09-15T22:47:26Z' ORDER BY ts LIMIT 8;"

    2026-09-15T22:52:48.677Z | user      | [camera-presence] Ryan just arrived. It has been about 15 minutes…
    2026-09-15T22:52:50.257Z | assistant | Hey Ryan.                                            | spoken

**That row exists because perception can write `state.room_now` again.** Until
21:00 tonight the room model had been frozen since 03:22 reading `camera_ok: false,
people: 0`; the robot could not have known he walked in. The store fix paid for
itself in a behaviour nobody set out to test.

**3. Four replies in ordinary use, all spoken, all on one socket.**

    22:48:58.291Z  "It's a nice mug. What are you saying about it?"     spoken
    22:50:41.942Z  "Hold it up to the camera and I'll take a look."     spoken
    22:51:37.142Z  "That's the desk. What about it?"                    spoken
    22:52:50.257Z  "Hey Ryan."                                          spoken

**F.1b's fix running unattended**, in conversation rather than under a window, with
the per-reply TTS flag live. Four for four.

And the baseline the reconnect test will be measured against: the shell's `run`
field shows a **completed** run (`started: true, ended: true, written_samples
26,240`) rather than the unstarted orphan shape, with `orphans_cleared: 0` — the
correct reading for a session in which nothing has gone wrong.

### The quiet gate, named

Both remaining publishes (the 0.5.1 wheel, and the brain restart that carries the
chirp) wait for a window that meets **both** conditions, with the ISO cutoff form:

* **no non-terminal run** on `reachy` — newest row per `run_id` not in
  `FINAL, SILENT, ABORTED, ERROR`;
* **at least five minutes since the last turn** on that session.

Ryan's standing rule is that a restart mid-use is expected during the build, so
**the gate is for the measurement's cleanliness and the record, not for his
uptime** — a restart landing inside a run produces exactly the orphan this wheel
exists to fix, and a publish measured across someone's conversation is a publish
whose readings cannot be trusted afterwards.

---

## body 0.5.1 on the robot: the bound now times what it names

**Written 2026-09-16.** 0.4.0 and 0.5.0 each got a wheel table and a pre-flight
table in this file; **0.5.1 got neither**, and until this section it existed
here only as *"the robot is at body 0.5.1 already"* in G.1's preamble and as an
`ok` in F.3's step-11 row. It is the wheel every reading in both G windows was
taken on, so it gets the same treatment the two before it got.

### The wheel

| | |
|---|---|
| version | **0.5.1** (from 0.5.0) |
| sha256 | `9cca2bafb0d6a809f6cd5c5ac9304fc407669da6356e611813e61e0b0df47d9b` |
| bytes | 336,102 |
| files | **43** — the same 43 as 0.5.0; no module added, `shell/app.py`, `shell/teardown.py` and `motion/sdk.py` edited |
| `Requires-Dist` | **0** |
| `Requires-Python` | `<3.13,>=3.12` |
| copied to the Pi | 2026-09-15 **23:04:58.024Z** (gx10-1 clock) |
| install line | `pip install --force-reinstall --no-deps body-0.5.1-py3-none-any.whl` |
| installed | 2026-09-15 **23:05:07.120Z** |
| `pip show body` on the Pi, after | `Version: 0.5.1` |

**The sha256, the file count, the version, `Requires-Dist 0` and both start
bounds were re-read out of the wheel on gx10-1 on 2026-09-16** while writing
this — `body/env/wheels/body-0.5.1-py3-none-any.whl` is still on disk — rather
than copied from the publishing session's report. The two Pi-side stamps and
the pre-flight table below are that session's own reads and **their raw is the
handoff commit `d53f5ef`, not a file under `bench/39/`**, which is itself part
of what this section is closing.

### What changed, and why each is a correction rather than a feature

| 0.5.0 did | 0.5.1 does |
|---|---|
| one 4.0 s bound over *borrow a client* **and** *move the head* | the borrow is its own step with its own bound, **`START_CLIENT_BOUND_S = 10.0`**, because constructing `ReachyMini` on this Pi takes **~4.5 s** and is a network service that can hang on its own account |
| `START_POSE_BOUND_S = 4.0` covering both, so it fired on **every healthy start** | the same 4.0 s now covers only the pose calls, justified against the measured 2.0 s goto plus daemon round trips — and F.3 measured it at **2.01 s** |
| an abandoned step carried on and **overwrote the evidence its own verdict was computed from** | the late completion lands in **`after_abandonment`** as its own timestamped fact under the `overran` outcome; `pose` is no longer where a reader learns what happened |
| `settled_s: 0.0` meaning either *skipped because the bound fired* or *never waited* | a settle **sentence** that says which |

**`START_CLIENT_BOUND_S = 10.0` and `START_POSE_BOUND_S = 4.0`, read out of the
wheel itself** — not out of the tree, which is the same distinction the
teardown bounds get. Neither takes a second from `TEARDOWN_BUDGET_S`; the start
asserts are separate one-shots on separate bounds.

### The pre-flight on the robot, before the two G windows

Six checks, none of which opens a device or constructs a robot. As reported by
the publishing session:

| # | check | result |
|---|---|---|
| 1 | ten modules import | all import |
| 2 | the teardown plan on the robot's own copy | **11 steps, sum 10.0 against a 10.0 budget** — unchanged by the start-step split, which is the property the split had to have |
| 3 | all four seams resolve there | `audioop`, `sounddevice`, `gi`/`Gst`, `serial` — Python **3.12.12**, `audioop` in `sys.stdlib_module_names` |
| 4 | the pose factory against the SDK's | `identical`, worst **4.44e-16** over 7 samples |
| 5 | the gain, on the robot | 100 → 10000, 50 → 5000, 10 → 1000; **512 bytes in, 512 bytes out at every level** |
| 6 | the two start bounds from the robot's own copy | `START_CLIENT_BOUND_S` **10.0**, `START_POSE_BOUND_S` **4.0** |

**Check 2 is the one that had to be run.** Adding a step at *start* is exactly
the diff shape Part B made impossible at *stop* — bounds that must sum to the
budget exactly — and the check proves the start split did not quietly borrow a
teardown second.

**Its first motion-on exercise is G.1 step 11**, and that is where the fix is
actually confirmed: `client_step: null`, `borrowed_client: false`,
`step: {bound_s 4.0, elapsed_s 2.01, outcome "ok"}`, `after_abandonment: []`.
0.5.0 read `overran` there on every healthy start; **a check that fails on
every good run tells you nothing**, and this is the reading that says it stopped.

---

## The acknowledgement chirp: the rule turned out to be retrospective

**Landed `84d50e4`, 2026-09-15, written up 2026-09-16.** Ryan, asked whether he
wanted it: **"yes I would like an acknowledgement chirp"**. The section above —
*"Owed: the `ack` chirp, not built and not guessed"* — is the last thing this
file said about it until now, and it was wrong within the hour.

### The finding: both terms of the old app's rule are facts about the PAST

The old app's whole rule is one line (`audio_coordinator.py:1589-1591`):

    play_chirp = not (reply_was_audible or clobbered_tts)
    if supersedes_run_id is not None:      # MERGE resend: one chirp per
        play_chirp = False                 # utterance

**Read as English it sounds predictive** — *don't chirp if a reply is coming* —
and that reading is what made the chirp look unbuildable from this tap, because
it would need state about a reply that has not happened. **Read around it, both
terms turn out to be retrospective:**

* `reply_was_audible` is `phase is ReplyPhase.SPEAKING` (`:1508`), sampled
  **before this utterance is routed**. It means *"the robot was talking when you
  talked"*, not *"the robot will talk"*.
* `clobbered_tts` (`audio_ipc.py:316-324`) is *"this final interrupted TTS audio
  that was already playing"*. Also past tense.
* And the app's own comment says so: *"`play_chirp` carries the barge-in skip
  condition (no chirp piled on top of a just-cleared speaker)."*

**So "no audible reply is coming" was never a thing the old app tested**, and
the state the owed-paragraph said the tap was missing was state the old app did
not have either. The chirp fires at the **ack** (`:1759-1760`), in the same
breath as arming the filler.

### The decision point, and why there is no bound

**The `user_message_ack` frame carrying a real `run_id`** is the first instant
every fact the rule needs is certain, and none of them can change afterwards:

* *the turn was admitted* — `run_id` is null exactly when a gate dropped it
  (contract 4.2), and a gate decision is final;
* *the robot was audible when the person spoke* — the ack is observed
  **synchronously on the broadcast**, before the run observer's pump has resumed,
  so `speaking` still holds the previous reply's answer at the moment the rule
  asks;
* *the person cut the previous reply off* — the `run_state: aborted` terminal
  with one of the body's closed reasons has already gone out.

**A later decision point was considered and rejected on this slice's own
numbers.** Waiting for the forward-looking fact — the run reaching a terminal
with `speech_outcome: silent`, or no driven socket attaching — is knowable, but
only afterwards: F.2 measured the clause hold **at its 4.0 s cap**
(`hold_release: "cap"`, `hold_s` 4.001) and `t_first_chunk_ms` at **575–599 ms**
across four `tts_trace` rows, so the slowest measured attach-to-first-audio is
**≈4.6 s**. A chirp that waits for certainty arrives four and a half seconds
after the person stopped talking, at someone who has moved on. **A late chirp is
worse than none**, so there is no timer and no bound: the rule is evaluated
once, at the ack, and the answer is already known.

The same measurement is why the chirp needs no guard against the reply it
precedes: the `ack` bank renders at **180 ms** (`ACK_MAX_S = 0.25`, asserted)
and the **fastest** first chunk measured all evening is 575 ms. The clip is over
before the reply's first PCM — which is the property `filler_sounds.py:10-20`
wrote down (*"total duration <250 ms so it never overlaps with the actual TTS
reply"*) and which tonight's numbers confirm on this stack rather than on that
one.

### The bank is `ack`, and that is proven on the rendered bytes

Same method that chose `ambient` over `thinking`: **the name is not the
evidence**. What the old app actually played for the acknowledgement is
`filler_sounds.build_bank()`, and its render has three properties — peak 0.18,
pitch **ascending** in every clip, every clip at most **180 ms**.

**Decoding all nine of the shell's rendered banks, `ack` is the only one that is
all three**: 0.180 peak, 0.180 s, and a second half higher than the first
(511→878, 544→989, 478→833 Hz). `greeting` is the other ascending bank and
renders at 0.360 s, over `ACK_MAX_S`; `clobber` descends (707→507); `reject` and
`face_lock` are flat single tones. `tests/rules/test_body_sfx.py` asserts this
on the decoded PCM.

### One bit added, and no counter of utterances

*One chirp per utterance* needs no utterance counter and the module deliberately
does not add one: **one ack is one admitted utterance** (contract 4.2, one
`chat.send` → one ack), and the MERGE resend the old app suppressed separately
arrives here as the body's `superseded` / `superseded_merge` abort reason — the
same terminal a barge produces, caught by the same predicate. So the two old
suppressions collapse into one, and the only new state is a single latched bit,
`_clobbered`, per session.

`CLOBBER_ABORT_REASONS` is `barge_in`, `superseded`, `superseded_merge`, checked
member by member against `v2.ABORT_REASONS` + `LEGACY_ABORT_REASONS` by a test,
for the reason `SFX_BANKS` is checked against the shell's asset list: **a reason
spelled wrong here is a suppression that silently never fires.** The engine's own
causes (`preempt`, `stall-timeout`, `shutdown`, `queue-age-cap`, `reset`) are
deliberately absent — nobody spoke — and an abort the body sent with no reason at
all is caught by `why.is_body_barge` instead.

### The health read is a ratio, and the sum accounts for every utterance

`utterances`, `ack_sent`, `ack_suppressed_speaking`, `ack_suppressed_clobbered`,
all on the snapshot. **The read is `ack_sent / utterances`, never the raw
count**, and the three lower numbers sum to the top one by construction — so a
chirp that silently stops firing shows up as a ratio falling rather than as a
counter that merely stopped moving, and *which* suppression took it is on the
same read. `speaking` is tested before `clobbered`, and the clobber bit is
cleared either way so it cannot survive into the next utterance.

**Untested on hardware, and named as such**: no reply has been audible at an ack
and no clobber has occurred since it landed, so **both suppressions have fired
only in tests**. The seen-to-fail evidence is
`bench/39/gx10-1/partG/09-ack-chirp-seen-to-fail.txt`. It is in the close's
untested list with what would exercise it.

---

## Part G.1: the body-pivot window, written out before it is run

Written **before** the window, for F.1's reason and the one results 38 F.29 paid
for: *a list read off a page cannot skip a confirmation the way a person composing
one can.* Nothing below is a measurement. Every value the window produces is an
angle-bracket placeholder and the window fills it in.

**The robot is at body 0.5.1 already** (installed 2026-09-15T23:05:07Z) and the
shell is the running app. G.1 installs nothing. It is an `.env` append, one restart
of the app that is already running, two holds by a person standing still, and a
judgement asked once.

**What this window asks, in one sentence.** Ryan, window 4: *"The body itself no
longer pivots after a gaze comes to a rest."* The five-second consensus is now in
the package (`body/motion/bodyfollow.py`, lifted in Part G's build). **Does the body
turn, and does the head re-centre as it does?**

### The decisions already taken, and why

**1. Motion ON, camera ON, audio left as it is.** Motion is the subject; the camera
is the loop. The body pivot is not visible without a face to track, and the face
reaches the body only through perception's `gaze` frames, which need the camera the
shell owns. Audio stays on because it is already on and turning it off would be an
`.env` edit with no bearing on the question.

**2. The camera goes to 15 fps in the same append, the key serves BOTH windows, and
then it STAYS.** Results 38 F.27 settled it on the same bytes: **7.30 Hz read *"less
natural, hunting"*; 7.98 Hz read *"perfectly acceptable, and slightly better than
the old app"*.* A pivot judgement taken at the 0.4.0 default of 8 fps would be taken
through the hunting Ryan already rejected, and his answer would be about the
tracking, not the body. So `BODY_CAMERA_JPEG_FPS=15` goes in **here** and not in G.2,
because G.2 runs on this same process and **a config key is read once, at start**:
there is no way to arm it for G.2 without a restart, and G.2's whole shape is that it
does not restart. One append, two windows.

**And neither it nor `BODY_MOTION` comes out at either close.** Ruled 2026-09-15 with
the user's authority: *the shell is the robot's app now by Ryan's word, and task 40
Part B item 1 makes them defaults anyway, so the file and the process must agree at
every close; a restart from any point lands the same shell that is running.* Task 40
B.1 as written: `BODY_CAMERA`, `BODY_AUDIO` and `BODY_MOTION` **"default on in the
shell's config"**, and the robot's `.env` then carries **"only what the defaults
cannot"** — which is exactly what a 15 fps jpeg sink is while the shipped default is
8.0, and task 40 Part A goes on to measure perception's pull at 15 against that sink.
So `BODY_MOTION` is a key that is about to become a default and the fps key is a key
the default cannot express; both stay, and the robot's normal state after these two
windows is the shell exactly as it is running.

**Dated pointer, 2026-09-15 (written after this paragraph was):** task 40 B.1 has
since been amended at **`6b7c097`** to **name the fps key as the fourth**, with its
default moving to Part A's measured rate so that it leaves the `.env` alongside the
other three, and G.2's close figures cited as the *before*. The paragraph above was
written against B.1 as it then read — which named three keys and not this one — and
is left as written rather than rewritten, because the distinction it drew (a key
about to become a default, versus a key the default cannot express) is the reason
the amendment was asked for. After `6b7c097` both keys are in the first category.

**3. The self-heal is already disarmed and STAYS disarmed.** Newest `tick_started`
row on this box at the time of writing: **2026-09-15T20:58:19.453Z,
`restart_armed` 0**, reason *"PERCEPTION_ALLOW_APP_RESTART is set to '0', which is
not a yes"* — the disarm has stood since 18:07:06.579Z. This window does not arm it
and does not disarm it. **The re-arm belongs to whichever window hands the robot
back to the old app**, and this one does not: the shell is the running app and stays
so. Step 4 confirms the disarm from a live row rather than assuming it.

**4. The gaze journal is armed BEFORE the switch, not after.** Results 38 F.16 is
the whole reason: the instrument existed, was designed for exactly this, and *"simply
was not switched on"*, which cost window 4 its round trip. And here it costs more
than a round trip — **the journal is the only place the DEMANDED head yaw is
recorded**, and the spill half of the arbitration is a function of the demand.
Without it, step 16 cannot check the arbitration by hand at all. Arming it takes a
perception restart, so it goes in the same restart that re-confirms the disarm: one
restart, two confirmations.

**5. The start assert is read FIRST, before Ryan does anything.** With motion ON the
manager's sink already exists, so **the client step must not run at all**:
`client_step: null`, `borrowed_client: false`. If the client step ran with motion on,
the shell borrowed a client it did not need and a second client was on the daemon
during a motion measurement — which invalidates everything after it.

**6. `motion.gaze.body_follow.bound` is read before the window is allowed to
proceed, and a `false` ENDS it.** `BodyFollow.head_yaw_source` is optional and `None`
is a real state: the consumer is constructed before the manager exists and the source
is bound a line later (`bodyfollow.py`, and `tests/body/test_shell_motion_wiring.py`
asserts the binding happened). **`bound: false` and "the body never followed" look
identical from the room** — a body that does not turn, and no error anywhere. It is
rules 19.4's family: *"gaze never sees a camera, the head never follows a face, and
nothing errors."* If it is false, the window cannot answer its question and there is
nothing to be gained by asking Ryan to stand still for ten seconds.

**7. Nothing is tuned in this window.** Same rule as windows 4 and 5, and it has
already paid twice: window 5's read refuted a diagnosis a tuning would have shipped
with Ryan's judgement as its evidence.

### The `.env` keys: what goes in, and what comes out

The robot's `.env` is `/venvs/apps_venv/lib/python3.12/.env` — the literal path,
named and never derived (B.1.3). **Baseline at this window's entry: 12,961 bytes**,
carrying `BODY_AUDIO=1` and `BODY_CAMERA=1` from F.1. The pristine pre-F.1 file is
`$F.bak-f1`, 12,934 bytes, sha256 `63cd6722…`.

**What this table is for, now that nothing comes out of it.** It is not a list of
debts to unwind. It is **what this window put there and what the file must read
afterwards** — the close reads the file back by key name, key count, byte count and
sha256 whether or not anything is removed, and **a mismatch at the close is still
exactly the failure it always was**: a second append, an editor's newline, a key
written twice, or a hand that edited the robot between the windows. Nothing coming out
does not make the read optional. It makes the read the whole of the step.

| key | value in | in at step | out at step | re-read at the close confirms |
|---|---|---|---|---|
| `BODY_MOTION` | `1` | 6 | **left in by ruling** — the shell is the robot's app by Ryan's word and task 40 B.1 makes it a shell default, so the file and the process must agree at every close | ☐ present, `=1`, inside the recorded sha256 |
| `BODY_CAMERA_JPEG_FPS` | `15` | 6 | **left in by ruling** — same reason; B.1 leaves the `.env` carrying "only what the defaults cannot", and 15 is what the shipped default of 8.0 cannot | ☐ present, `=15`, inside the recorded sha256 (and again at G.2's close) |

**Two keys in, neither out.** The close (step 20) records **12,999 bytes, four
`BODY_*` lines and the file's sha256**, and G.2's close records the same three again
and compares them. A key left on the robot is now the intended state rather than a
debt — but an **unrecorded** file is still the failure, because G.2, and task 40 after
it, inherit the file itself and not a memory of it.

And on gx10-1, not the robot, and **this one does come out** — the ruling above is
about the robot's two `.env` keys and does not reach this one. The difference is not
where the file lives; it is what the key does:

| key | file | value in | in at step | out at step | re-read confirms absent |
|---|---|---|---|---|---|
| `PERCEPTION_GAZE_JOURNAL` | `~/.config/hexapod/perception.env` | `<journal path>` | 8 | **G.2 step 16** | ☐ (G.2's box) |

`BODY_MOTION` and `BODY_CAMERA_JPEG_FPS` **configure the robot**, and leaving them is
precisely what makes a restart land the app Ryan is using. `PERCEPTION_GAZE_JOURNAL`
**arms an instrument** on this box. It is an unbounded append at the frame rate, it
writes to disk continuously whether or not anything reads it, and after G.2's step 10
nothing reads it — a writer with no reader, which is the fault this slice has named
twice, and this one costs disk for as long as it stands.
`gaze_roundtrip.GazeJournal` says it itself: *"UNBOUNDED APPEND, ARMED BY ENV, OFF BY
DEFAULT … The unit must not carry `PERCEPTION_GAZE_JOURNAL` outside a window."*

The keys deliberately **not** written, each with its reason, so the absence is a
decision and not an omission:

| key | not set, because |
|---|---|
| `BODY_AUDIO`, `BODY_CAMERA` | **already on the robot and deliberately left there.** The shell is the running app and stays so past both windows; removing them would deafen and blind a robot Ryan is using. They are F.1's keys and, under the same ruling as the two above — task 40 B.1 makes both of them shell defaults too — they stay. Recorded here so the 12,961 baseline is not read as a leak |
| `BODY_CAMERA_LORES_FPS` | the 0.4.0/0.5.1 default is **already 15.0** (`shell/config.py:200`). The lever measured in windows 4–5 was the **jpeg** sink, which is what `/camera/latest.jpg` serves and what perception polls. One key, not two |
| `BODY_EYES` | defaults ON deliberately (results 38 F.28). Setting it is a no-op with a removal step attached. Eyes-on is confirmed at step 11 from `eyes_detail` |
| `PERCEPTION_ALLOW_APP_RESTART` | **not touched.** It is already `0` and stays `0`. Confirmed at step 4 from a live row, never from the file |

### The house rules, encoded in the steps below

* **The way back is two calls with the stop confirmed between them.** A SIGKILLed app
  is held by the daemon in **ERROR** and `start-app/<name>` then fails *silently*
  until a second `stop-current-app` clears it (results 38 F.29; window 5 cost 3 min
  44 s to exactly this). This window restarts the app it is already running, and that
  restart is still four calls and not one.
* **No step is reported before its own confirmation returns.** The confirmation is
  part of the step, not a follow-up.
* **The Pi runs BST (UTC+1); the GX10s run UTC.** Every Pi journal read below uses
  `journalctl --utc -o short-iso`, so there is nothing to convert. Any line quoted
  from a default-format read is **converted** (minus one hour) and said to be
  converted — labelling it is not enough.
* **A bare `Z` is this box's own `date -u`**, read in the same call as the sentence
  that quotes it.
* **Kill by PID only**, never `pkill -f`. Nothing here kills anything; the daemon
  stops the app.
* **A count is reported with the query that produced it, in the same message.**
* **Ledger and store cutoffs are ISO**:
  `strftime('%Y-%m-%dT%H:%M:%SZ','now','-N minutes')`. **Never `datetime('now', …)`**
  — the store's `ts` carries a `T` and a `Z`, so a `datetime()` cutoff
  (`2026-09-16 00:04:00`) compares as a string against `2026-09-16T00:04:00.123Z` and
  silently matches everything. Take the cutoff a second or two *before* the moment of
  interest as well: a fractional `ts` at the cutoff second sorts *below* a
  whole-second cutoff (`.` < `Z`).
* **`perception.env` is never `cat`-ed.** It carries a Tier B key; a bare `cat`
  publishes it into the session. Read it with a grep for the one key wanted, and
  edit it with a command that does not print it.

---

### The procedure

**On gx10-1 unless a step says otherwise. `ssh` to the robot is `pollen@10.0.0.43`
(Wi-Fi); HTTP to the robot is over the direct link, `192.168.88.2`.**

**1. Stamp the start.**

    date -u +%Y-%m-%dT%H:%M:%S.%3NZ        # <start time, gx10-1 date -u>

**2. The quiet gate. Both conditions, and the ISO cutoff form.** The gate is for the
measurement's cleanliness and the record, not for Ryan's uptime — his standing rule
is that a restart mid-use is expected during the build. A restart landing inside a
run produces exactly the orphan 0.5.1 exists to clear, and the orphan counters are
read in this window.

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT r.run_id, r.state, r.ts FROM runs r
        JOIN (SELECT run_id, MAX(id) AS id FROM runs
               WHERE session_id='reachy' GROUP BY run_id) m ON r.id = m.id
       WHERE r.state NOT IN ('FINAL','SILENT','ABORTED','ERROR')
       ORDER BY r.ts DESC LIMIT 10;"
    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT COUNT(*) FROM turns WHERE session_id='reachy'
        AND ts > strftime('%Y-%m-%dT%H:%M:%SZ','now','-5 minutes');"
    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, role FROM turns WHERE session_id='reachy' ORDER BY ts DESC LIMIT 1;"

**Zero rows from the first, `0` from the second.** The third is reported beside them
as `<last turn ts>` so the five minutes is a fact and not an inference. **Never
`datetime('now', …)`.** If the gate is not met, wait — it is a wait, not a warning.

**3. Baseline the robot, before anything is touched.** Four reads, all read-only, all
four must pass.

    curl -s http://192.168.88.2:8000/api/apps/current-app-status
    # expect {"name":"body","state":"running","error":null}
    curl -s -o /dev/null -w '%{http_code}\n' http://192.168.88.2:8765/camera/latest.jpg
    # expect 200
    ssh pollen@10.0.0.43 '/venvs/apps_venv/bin/pip show body | head -2'
    # expect Version: 0.5.1
    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; d=json.load(sys.stdin); \
        print(d["version"], d["pid"], d["health"]["uptime_s"])'

Record `<pid before>` — step 11 must show a **different** pid, which is how a restart
that did not happen is told from one that did.

**4. Confirm the self-heal is still disarmed, from a live row and not from the
file.**

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, json_extract(json,'\$.restart_armed'),
             coalesce(substr(json_extract(json,'\$.restart_block_reason'),1,60),'(none)')
      FROM ledger WHERE json_extract(json,'\$.event')='tick_started'
      ORDER BY id DESC LIMIT 2;"

Newest row **`restart_armed` = 0**. **`tick_started` is a START-UP row, not a
heartbeat** — it is written when perception starts and not again — so this read says
what perception was armed with when it last came up, which is what matters. Record
`<disarm ts as read>` and the elapsed time since. If it reads `1`, the disarm lapsed
and the window stops here: a mid-window app restart under a measurement is the thing
the disarm exists to prevent.

**5. Back the robot's `.env` up, on the Pi, and record what it was.**

    ssh pollen@10.0.0.43 'F=/venvs/apps_venv/lib/python3.12/.env; \
      cp -p $F $F.bak-g; stat -c "%s %y" $F; sha256sum $F $F.bak-g; grep -n "^BODY_" $F'

Expect **12,961 bytes**, identical sha256 on both, and exactly two `BODY_*` lines:
`BODY_AUDIO=1` and `BODY_CAMERA=1`. Any third is a key from an earlier window that
was never removed, and it is removed now, before the append.

**6. Append the two window keys.**

    ssh pollen@10.0.0.43 'printf "BODY_MOTION=1\nBODY_CAMERA_JPEG_FPS=15\n" \
      >> /venvs/apps_venv/lib/python3.12/.env'

**7. Re-read the file by key name and confirm exactly two keys were added.**

    ssh pollen@10.0.0.43 'F=/venvs/apps_venv/lib/python3.12/.env; \
      grep -n "^BODY_" $F; stat -c "%s" $F'

Expect four `BODY_*` lines and **12,999 bytes** (12,961 + 14 + 24). The arithmetic is
written out because a byte count that does not match is a second append, an editor
that added a newline, or a key written twice — and all three are silent.

**8. Arm the gaze journal on gx10-1, and confirm it from a live row.** The journal
path is `<journal path>` = `bench/39/gx10-1/partG/gaze.jsonl` under the repo. Arm it
with a command that never prints the file:

    mkdir -p ~/Repos/Hexapod/bench/39/gx10-1/partG
    grep -c '^PERCEPTION_GAZE_JOURNAL=' ~/.config/hexapod/perception.env || true
    printf 'PERCEPTION_GAZE_JOURNAL=%s\n' \
      "$HOME/Repos/Hexapod/bench/39/gx10-1/partG/gaze.jsonl" \
      >> ~/.config/hexapod/perception.env
    grep -c '^PERCEPTION_GAZE_JOURNAL=' ~/.config/hexapod/perception.env   # expect 1
    date -u +%Y-%m-%dT%H:%M:%S.%3NZ; systemctl --user restart perception
    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, json_extract(json,'\$.stages.gaze.sink_detail'),
             json_extract(json,'\$.restart_armed')
      FROM ledger WHERE json_extract(json,'\$.event')='tick_started'
      ORDER BY id DESC LIMIT 1;"

Three things in that one row, and all three are required:

* `sink_detail.journal` **names the path**, and `counters.journal_errors` is `0`.
  Window 5's own phrasing: *armed and verified from the row before the switch.* A
  `sink_detail` with no `journal` key is an arming that did not take.
* `restart_armed` is still **`0`** — the restart did not lose the disarm.
* **the row's `ts` is LATER than the `date -u` taken in the same call as the
  restart.** `tick_started` is a start-up row, so an unchanged `ts` means perception
  did not come back and both confirmations above are reading a stale row. If it has
  not moved, the restart is what failed, not the edit.

**The grep, never `cat`** — the file carries a Tier B key.

**9. WAIT for Ryan. Do not restart the app until he says he is at the robot.** This
step exists so that it is not skipped. Announce that everything up to the restart is
done, that the shell is still running on the old configuration, and what the restart
will do: bring the same app back up with motion on and the camera at 15 fps, which
costs him the robot for about twenty seconds.

**10. Restart the shell at the gate. Stop, confirm the stop, then start.**

    curl -s -X POST http://192.168.88.2:8000/api/apps/stop-current-app
    # poll until the current app is neither "body" running nor state ERROR:
    curl -s http://192.168.88.2:8000/api/apps/current-app-status
    curl -s -X POST http://192.168.88.2:8000/api/apps/start-app/body
    curl -s http://192.168.88.2:8000/api/apps/current-app-status
    # expect {"name":"body","state":"running",...}
    curl -s -o /dev/null -w '%{http_code}\n' http://192.168.88.2:8765/camera/latest.jpg
    # expect 200 — poll; the device reopen took ~29 s after the window-1 switch

**If `current-app-status` shows `state: ERROR`** — `"Process exited with code -9"`
or anything else — **a second `stop-current-app` is required before any `start-app`
will take.** A `start-app` POST that returns and does not take is the window-5
failure, and it is silent. Nothing is reported as restarted until the 200 returns.

**11. READ FIRST, BEFORE RYAN DOES ANYTHING. The start assert, and the configuration
the shell actually took.**

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; d=json.load(sys.stdin); s=d["start_pose"]; c=d["config"]; \
        print(d["version"], d["pid"]); \
        print("client_step", s["client_step"], "borrowed", s["borrowed_client"]); \
        print("step", s["step"]); print("after_abandonment", s["after_abandonment"]); \
        print("sealed_at", s["sealed_at"]); print("aby", s["automatic_body_yaw"]); \
        print("pose", s["pose"]); \
        print({k:c[k] for k in ("motion_enabled","camera_enabled","camera_jpeg_fps", \
                                "camera_lores_fps","audio_enabled","eyes_enabled")}); \
        print("eyes", d["eyes"]); print("seam", d["motion_seam"])'

Eight things must be true, and each is a decision from this section or from Part G's
build:

| reading | must say | if it does not |
|---|---|---|
| `pid` | **different from `<pid before>`** | the restart did not happen; everything after is measuring the old configuration |
| `version` | `0.5.1` | wrong bytes |
| `client_step` | **`null`** | **with motion ON the client step must not run at all** — the manager's sink already exists. A client step that ran means the shell borrowed a second client onto the daemon during a motion measurement |
| `borrowed_client` | **`false`** | same |
| `step.outcome` | `ok`, `bound_s` 4.0, `elapsed_s` around 2.0 | 0.5.0's `overran` on every healthy start is what 0.5.1 fixed; an `overran` here says the fix did not land |
| `after_abandonment` | **`[]`** | a non-empty list is a late completion under an `overran` verdict — the fault 0.5.1 made legible, and the evidence must be read from the list, never from `pose` |
| `automatic_body_yaw` | `{requested: true, asserted: true, error: null}` | `asserted: false` means the daemon did not take the IK spill flag, and the IK's 65° backstop is whatever the last app left it at |
| `pose` + `pose.settle` | `attempted true, enabled_motors true, goto true`, and a settle **sentence** saying which of the two zeros `settled_s` is | a bare `settled_s: 0.0` is the reading 0.5.1 made say which it means |
| `config.motion_enabled` | **`true`** | the append did not take — read from the shell, never from the file |
| `config.camera_jpeg_fps` | **`15.0`** | decision 2 did not take, and Ryan's judgement would be taken through window 4's hunting |

`config.camera_lores_fps` is expected at its default **15.0** and is reported so the
two rates are never confused. `eyes.enabled` true and `eyes.state` `ok` — results 38
F.28's rule, a known state on start, so a lit or black face is never a confound in a
judgement again.

**12. READ SECOND: `bound` must be true. This is the read that decides whether the
window can answer its question at all.**

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; \
        print(json.load(sys.stdin)["motion"]["gaze"]["body_follow"])'

Expect `bound` **`true`**, `hold_s` **5.0**, `fires` 0, `resets` 0, `reads_failed` 0,
`target_deg` 0.0, `head_deg` `<a number or null>`, `stable_for_s` `<null or a
number>`.

**`bound: false` ENDS THE WINDOW** and it is not a small finding. It means nothing
wired `MovementManager.get_commanded_head_yaw` into `BodyFollow.head_yaw_source`, so
the consensus can never fire and no amount of standing still will make it. **From the
room that is indistinguishable from "the body never followed"**, which is the exact
sentence this window exists to test — so a window run past a `false` here would
produce a confident, wrong answer to Ryan's question. Go to step 20.

`reads_failed` climbing on later reads is the other half of the same fault: a source
that raises on every tick is a body-follow that silently never fires, counted rather
than swallowed. Report it whenever it is non-zero, with the read that produced it.

**13. Baseline the counters, before Ryan moves.** These are the numbers steps 15 and
16 are deltas against, and they are taken while the room is still.

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; d=json.load(sys.stdin); \
        print("bf", d["motion"]["gaze"]["body_follow"]); \
        print("gaze", {k:d["motion"]["gaze"][k] for k in \
              ("acquires","releases","lock_drops","fallback","target_track_id")}); \
        print("md", d["health"]["motion_detail"]); \
        print("pose_out", d["pose_out"]); \
        print("run", d["audio_detail"]["run"], \
              d["audio_detail"]["orphans_cleared"], \
              d["audio_detail"]["last_orphan"], \
              d["audio_detail"]["unstarted_run_deadline_s"])'

Record `<fires t0>`, `<resets t0>`, `<completions t0>`, `tick_hz` (window 4 measured
**46.98**; the constants were tuned at that rate), and the orphan block — the restart
at step 10 is exactly the event `orphans_cleared` was built for, and
`run.attached_for_s` beside `unstarted_run_deadline_s` **15.0** is how a run that
attached and never started is told from one that is merely young.

**14. Announce, then Ryan. His instruction, in his words, and the pauses ARE the
measurement.**

Say to him, verbatim:

> *"Stand where the robot can see you and give it a couple of seconds to find your
> face. Then move off to one side — your left — until you're well off to the side of
> it, far enough that it has to turn its head a long way to keep looking at you. Stop
> there, and then stand still for a slow count of ten: don't step, don't turn your
> head, just watch it. Tell me when you start counting and tell me when you get to
> ten. Then do the same thing on the other side. There are two holds and the standing
> still is the measurement — the robot needs five unbroken seconds of your head not
> moving before it will do anything at all."*

Record `<hold 1 start, gx10-1 date -u>`, `<hold 1 end>`, `<hold 2 start>`,
`<hold 2 end>` — each taken in the same call as the sentence that quotes it.

**Why the hold is ten seconds and not five.** `HOLD_S` is 5.0 s of the *commanded*
head yaw staying inside an 8° jitter window; the anchor re-seats on every excursion
past 8°, so a five-second instruction buys a five-second window only if he is
perfectly still from the first instant. Ten gives the window room to form after he
has settled. And the fire needs more than the window: `|head − body target|` must
exceed the **5° dead zone**, which is why the instruction says *well off to the
side* and not *a little to one side*.

**15. The reads that show the pivot.** Take this read at the end of each hold, in the
same call as a `date -u`, and again ~5 s later so the spring's approach is visible
rather than inferred:

    date -u +%Y-%m-%dT%H:%M:%S.%3NZ; curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; d=json.load(sys.stdin); \
        b=d["motion"]["gaze"]["body_follow"]; \
        print(b["fires"], b["target_deg"], b["head_deg"], b["anchor_deg"], \
              b["stable_for_s"], b["resets"], b["reads_failed"]); \
        print(d["pose_out"]["completions"], d["pose_out"]["moving"], d["pose_out"]["last"])'

Four readings, and each is reported with what it settles:

| reading | what it must say |
|---|---|
| `fires` | **incremented by 1 per hold**, from `<fires t0>`. Zero fires across two ten-second holds with `bound: true` is the finding, and it is a different finding from `bound: false` |
| `target_deg` vs `head_deg` | at the fire, `target_deg` lands at the **commanded head yaw**, clamped to ±90°. They should agree to within the retarget epsilon. `target_deg` landing at something unrelated to `head_deg` means the arbitration, not the consensus, chose it — see step 16 |
| `head_deg` after the fire | **falls toward the dead zone.** This is the head re-centring, and it happens through the camera: the camera rides on the head which rides on the body, so as the body turns toward the face the face's pixel bearing shrinks, and perception's composed head-frame target — `yaw_deg = head_yaw_deg − bearing`, an **absolute** head angle, not a correction — comes back toward centre by about the body's turn. It therefore takes a perception frame (7–8 Hz) plus the head channel's spring, not one tick. **A `head_deg` that does not fall is the loop not closing**, and it means either the body servo did not physically move or the camera did not see it move |
| `pose_out.completions` | rising. If it is flat, the head is not moving at all and the body-follow numbers are about a head that is not being driven |

**And the body yaw is read from TWO witnesses, not one.** The second is the Pi's own
journal, in UTC, taken after both holds:

    ssh pollen@10.0.0.43 'journalctl --utc -o short-iso -t hexapod-body -n 200 --no-pager' \
      | grep -E 'body follow|motion seam|start assert'

The fire writes one line per fire and it carries the whole state at the fire:

    body follow: target <a> deg -> <b> deg (head <c> deg commanded, head-body <d> deg, stable <e>s)

`<b>` must equal the `target_deg` step 15 read, `<c>` the `head_deg`, and `<e>` must
be **≥ 5.0**. Two independent records of one event that agree is the standard this
slice set after 0.5.0 produced two readings of one start that disagreed; if they
disagree here, **the journal is the record and `/status` is the reconstruction**, and
the disagreement is the finding.

**Recorded as NOT read, and it is a decision:** the robot's **physically present**
body yaw is not read from the SDK in this window. There is no present-position read
anywhere in this tree — not in the shell, not on `/status`, not on any HTTP route
(`ROUTES` is four entries and none of them is a pose) — so taking one would mean
constructing a **second `ReachyMini` client** on the Pi while the shell holds the
first, during a motion measurement. That is a heavier intervention than the reading
is worth, and the third witness that costs nothing is **Ryan's eyes**, which step 18
asks for. The two witnesses above are the shell's own record of the value it sent to
the SDK seam and the Pi journal's independently-stamped record of the same fire.

**16. The reads that show follow and spill are NOT fighting.** This is the subtle
one, and it is why the journal is armed.

The two rules are different in kind, and the arbitration is one line —
`arbitrate(spill, follow)` returns the **larger absolute, sign preserved**:

* **spill** is immediate and per-tick, a function of the **demanded** head yaw:
  `alpha = min(1, (|yaw| − 40°)/60°) × 0.5`, `body = yaw × alpha`. Zero below 40°,
  and **never more than half the demand**.
* **follow** is a 5 s consensus over the **commanded** head yaw, sticky, clamped
  ±90°, and a fire clears the window rather than restarting it.

Both self-attenuate as the body turns, for step 15's reason: the demand shrinks
because the camera moved. So **the healthy signature is one step and then decay** —
`fires` +1, `target_deg` steps once and holds, `head_deg` decays toward the dead
zone, and nothing oscillates.

The demand is not on `/status`. It is in the journal, as the emitted frame's
`target.yaw_deg`, which is why step 8 is a precondition for this step:

    tail -n 400 ~/Repos/Hexapod/bench/39/gx10-1/partG/gaze.jsonl \
      | python3 -c 'import json,sys,math
    for line in sys.stdin:
        r=json.loads(line); f=r["frame"]; t=f.get("target")
        if not t: continue
        d=abs(t["yaw_deg"]); a=min(1.0,max(0.0,(d-40.0)/60.0))*0.5
        print(round(r["at"],3), f["ts"], round(t["yaw_deg"],2), "spill", round(t["yaw_deg"]*a,2))'

**What a fight looks like in the numbers.** Each of these is a stop-and-report, not a
tuning:

| signature | what it would mean |
|---|---|
| **`fires` climbing about once a second** | impossible by construction — a fire sets `_stable_since = None`, and a new fire needs a fresh 5 s window inside an 8° jitter band. `fires` rising faster than once per ~5 s means either `HOLD_S` is not being honoured or the **body's own motion is re-anchoring the window**: follow moves the body, the head re-centres, the commanded yaw moves more than 8°, a new window anchors, five seconds later it fires again — a body marching round in 5 s steps instead of turning once |
| **`target_deg` alternating between two values while `head_deg` is roughly constant** | follow and spill disagreeing in **sign**. The arbitration takes the larger absolute and preserves its sign, so two stable inputs cannot alternate; alternation means the demand and the commanded yaw have opposite signs. That is a convention fault, exactly the family `headframe.py` was written to make impossible, and it is reported as one |
| **`target_deg` larger in absolute value than BOTH the hand-computed spill and `head_deg`** | the two were **summed** rather than arbitrated. `bodyfollow.arbitrate`'s docstring names this as one of the two obvious-and-wrong forms and `tests/body/motion/test_body_follow.py` fails it — so it would mean the running bytes are not these bytes |
| **spill taking the body over while follow's target stands** | legitimate **only** when the demand exceeds **twice** the follow target, because spill is capped at half the demand. Read the demand from the journal and check the arithmetic before calling it a fight; a body that visibly moves further than the head is pointing during a big off-axis swing is spill doing its job, which is *"a joint at its limit must not wait on a slow consensus loop"* |
| **`fires` incrementing while `target_deg` does not change** | the retarget epsilon path — the head is past the clamp and the body is already at it. `fires` should not increment in that case; if it does, the counter is counting non-events |

**17. Stamp the end of the measured part.** `date -u` on gx10-1;
`<end time, gx10-1 date -u>`. The window is bounded at **fifteen minutes** from step
10, the bound every window in slices 1–3 has used.

**18. Ryan's judgement of the pivot, asked ONCE, through planning, in his own
words.** Ask exactly this, and nothing else:

> *"Watching the robot and nothing else: while you were standing still, did its body
> turn round to face you, and did its head come back towards the middle as the body
> turned? Does that turn look deliberate, or does it look like a snap, or a drift?
> I'm only asking about the body turning — not about anything it said or didn't
> say."*

Record his answer **verbatim**, as `<Ryan's judgement, verbatim>`, and do not
paraphrase it into the result. Asked once: window 4's judgement was taken once and
carried the whole slice's gate, and a second ask after a read has been taken is a
question about the read.

**The question is about the pivot only.** The robot's speech, the eyes, the tracking
smoothness and the 15 fps are all live in this window and none of them is what is
being asked. If he volunteers something about them it is recorded as a separate
observation with its own heading, not folded into the pivot's answer.

**19. Capture the evidence, before anything is unwound.**

    mkdir -p ~/Repos/Hexapod/bench/39/gx10-1/partG-window
    curl -s http://192.168.88.2:8765/status \
      > ~/Repos/Hexapod/bench/39/gx10-1/partG-window/01-status.json
    ssh pollen@10.0.0.43 'journalctl --utc -o short-iso -t hexapod-body -n 400 --no-pager' \
      > ~/Repos/Hexapod/bench/39/gx10-1/partG-window/02-journal.txt
    wc -l ~/Repos/Hexapod/bench/39/gx10-1/partG/gaze.jsonl
    # record the line count as <journal lines at G close> — G.2 slices from here

**The gaze journal is NOT truncated and NOT disarmed.** G.2 runs on it, and the line
count recorded here is how G.2's slice is taken without a restart.

**20. The close: the `.env` read back and recorded, with nothing taken out.**

Under the ruling both keys stay, so this close is a read and not an edit. It is not
skippable for that: it is the step that proves the file is what this window thinks it
is, before G.2 inherits it.

    ssh pollen@10.0.0.43 'F=/venvs/apps_venv/lib/python3.12/.env; \
      stat -c "%s" $F; grep -c "^BODY_" $F; grep -n "^BODY_" $F; \
      sha256sum $F $F.bak-g'

**12,999 bytes**, `grep -c "^BODY_"` **4**, and the four lines `BODY_AUDIO=1`,
`BODY_CAMERA=1`, `BODY_MOTION=1`, `BODY_CAMERA_JPEG_FPS=15`. Record the sha256 of `$F`
as `<sha after G.1>`; it must **differ** from `$F.bak-g`'s, because `$F.bak-g` is the
pre-append entry state and is the way back, not the target. Then tick both boxes in
the in/out table — the box now means *confirmed present and recorded*, not *confirmed
absent*.

Anything else is the failure this read exists for, and all of it is silent: a fifth
`BODY_*` line is a hand that edited the robot mid-window, 12,961 bytes with a sha
equal to `$F.bak-g` is an append that was undone, and any other byte count is a second
append or an editor's newline. G.2 would inherit every one of them.

**And then, in the same step, read the running process and report BOTH facts
together:**

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; c=json.load(sys.stdin)["config"]; \
        print(c["motion_enabled"], c["camera_jpeg_fps"], c["env_file"])'

`motion_enabled` **`true`**, `camera_jpeg_fps` **`15.0`**, and `env_file` naming the
literal path above. **The file and the running process agree**, and that is the point
of the ruling rather than an accident of it: **a restart of the app from this point —
one the daemon initiates on its own, or a power cycle — lands the same shell that is
running now.** G.2 still depends on this process staying up, but for its counters
rather than for its configuration, and that is the first thing G.2 confirms.

**21. What is deliberately left as it is.** Reported as a list, so none of it is
mistaken for an oversight:

* **the shell is left running**, on `body` 0.5.1, motion on, camera at 15 fps;
* **the self-heal stays disarmed** — the re-arm belongs to whichever window hands the
  robot back to the old app, and this is not it. Report `<disarm ts as read>` and the
  elapsed disarmed time so the debt is visible;
* **`BODY_MOTION` and `BODY_CAMERA_JPEG_FPS` stay in the file**, by the ruling above,
  and the file's sha256 at this close is recorded as `<sha after G.1>`;
* **`PERCEPTION_GAZE_JOURNAL` stays armed** and appending, out at G.2 step 16 — the
  one key of the four that does come out, for the reason in its own table above;
* `BODY_AUDIO` and `BODY_CAMERA` stay, for the reason in the table above.

**22. Report, with every confirmation returned.** The restart time and the two pids,
the window's span, the start assert's eight readings, `bound`, the two holds with
their timestamps, `fires`/`target_deg`/`head_deg` per hold, the journal's fire lines
beside the `/status` readings as two witnesses, the fight table with whichever row
fired or the statement that none did, Ryan's judgement verbatim, the orphan counters
across the restart, and the close's two facts. **Nothing in that report is written
before its own confirmation has come back** — the one rule window 5 broke, and the
reason this list exists.

### What ends the window early

Four things, and each is a stop rather than a workaround:

* **`motion.gaze.body_follow.bound` is `false` at step 12.** Nothing wired the
  commanded head yaw; the consensus cannot fire and the window's question cannot be
  answered. It is a real finding and it is a bigger one than a body that did not
  turn. Go to step 19.
* **`client_step` is not `null` or `borrowed_client` is `true` at step 11.** With
  motion on the client step must not run; a second client on the daemon during a
  motion measurement invalidates what follows.
* **`config.motion_enabled` is `false` at step 11.** The append did not take. Fix the
  file and restart, or stop — but do not measure a motion-off robot for a pivot.
* **the fifteen-minute bound from step 10.** A window that runs long stops being
  comparable with the six before it.

**And one thing that is not a stop**: the robot being down. Ryan, 2026-09-15 —
*"you don't have to concern yourself with robot downtime while we're building the
robot, it's expected that the robot will be down or have issues."* What is not
excused is a restore, or a restart, reported before it is true.

---

## Part G.2: the decay window — the WAITING decay candidate, written out before it is run

Written **before** the window, same as G.1 and for the same reason. It runs
**immediately after G.1**, on the same running process, and it inherits G.1's close
exactly: motion live in the process **and `BODY_MOTION=1` still in the file beside
`BODY_CAMERA_JPEG_FPS=15`**, so the file and the process agree; the gaze journal still
armed and appending; the self-heal still disarmed.

**What this window asks, in one sentence.** Results 38 F.27: *"The WAITING decay is
the one candidate left, and the journal now exists to test it against."* **Does the
WAITING decay account for the direction reversals, or does it not?**

### What results 38 actually claimed, and what it left open

Read before writing this, and it is worth restating because three of the four
candidates are already dead and the fourth has been quietly promoted twice:

* **F.12** measured the hunting: 254 paired completions, **94 reversals (37 %)**,
  median |delta| 0.86°, p95 16.95°, and a band table in which **beyond 30° the
  reversal rate roughly doubles (65 %, 62 %) and the median correction grows about
  ninefold (7.27°, 5.25°)**. That table is the instrument this window re-populates.
* **F.13** ruled out candidate 4 (spring constants against tick rate: the integrator
  ran at 46.98 Hz, the rate the constants were tuned at), ruled *in* candidates 1 and
  2 as one mechanism (an edge boost tuned for 25 Hz running on a 7.3 Hz loop), and
  left **candidate 3, the WAITING decay, "NOT ruled out, as a secondary"** — *"It
  governs a lost face, and a face is likelier to be lost at the frame edge, where a
  lost lock's last `head_gain` is also held."* It explicitly could not be the primary,
  *"because the hunting Ryan describes happens while the face is tracked."*
* **F.26** then **refuted the primary**: 2,789 gaze frames, 300 completions, **296
  paired, every one with `head_gain == 1.0`, and 106 of them (36 %) still reversed**.
  The edge boost was never applied in the 600 ms before any completion anywhere in
  the window. *"The hunting happens where no boost exists, so the edge gain cannot be
  how the rate hurts."*
* **F.27** recorded the honest limit of that read: window 5 **sampled near centre —
  215 of 232 completions inside 15°** — so *"its bands are not comparable to window
  4's, and no trend is read across two differently-sampled distributions."*

**So what is actually open is narrower than "is the WAITING decay the cause".** Two
separate things are open and this window must not merge them:

1. **Window 4's distance dependence has no mechanism.** Every band figure at 30°+
   rests on **17 and 8 completions**. It has never been re-measured at the faster
   frame rate, and it might not survive re-measurement.
2. **The WAITING decay is the last named candidate for it**, and it has never been
   isolated from the frames at all — not in window 4, where the journal was not
   armed, and not in window 5, where nobody stood at the edge.

### The candidate, stated precisely, before any data

Stated now so it cannot be restated afterwards to fit what came back.

During WAITING the consumer holds the **last** target while
`waiting_weight = max(0, 1 − elapsed/5.0)` decays linearly to zero, and it holds the
**last lock's `head_gain`** with it (`gaze.py:_waiting_target`, rules 7). A
re-acquire inside the 5 s does **not** arm the acquire ramp — *"since that path was
holding the last target anyway"*. So on a re-acquire the weight steps from whatever
the decay had reached back to **1.0 in one tick**, against a target that may have
moved while the head was being pulled by a decaying hold.

**The candidate: reversals are produced at the WAITING boundary** — the head drifts
under the decaying hold, the re-acquire snaps the weight back, and the correction
that follows is the reversal. It predicts distance-dependence for free, because a
face is lost more often at the frame edge, which is where window 4's rate doubled.

**This is an instrument window, not a tuning window.** Nothing is changed in it.

### The decisions already taken, and why

**1. It runs on the SAME running shell. No switch, no restart.** Three reasons and
each has a price attached:

* a restart costs the start assert, the neutral pose, and about twenty seconds of
  Ryan's robot for nothing this window needs;
* **it would buy nothing.** The old reason for refusing one was that G.1's close took
  `BODY_MOTION` out of the file, so a restart would have landed a motion-off shell.
  Under the ruling that is no longer true: the file carries `BODY_MOTION=1` and
  `BODY_CAMERA_JPEG_FPS=15`, and a restart lands **this same shell**. What is left is a
  restart that changes the process without changing a single thing this window
  measures — and the first read of this window confirms the process is still the one
  G.1 left;
* and a restart resets every counter the two windows are meant to be read across.

**2. 15 fps, and the key is already in.** `BODY_CAMERA_JPEG_FPS` (`shell/config.py`;
the 0.4.0/0.5.1 default is **8.0**) is the key, and **15 rather than 8 because on the
same bytes it was the difference between two judgements**: 7.30 Hz read *"less
natural, hunting"*, 7.98 Hz read *"perfectly acceptable, and slightly better than
the old app"* (results 38 F.25/F.27). Window 5's 36 % reversal figure — the number
this window's table is compared against — **was measured at 15 fps**, so measuring
this one at 8 would compare two different loops and call the difference a decay.

It is in the in/out table below, and it went in at **G.1 step 6**, not here, because
**a config key is read once at start** and this window restarts nothing. That is the
whole reason G.1 and G.2 share one append.

`BODY_CAMERA_LORES_FPS` is **not** touched: its default is already 15.0, and the
sink this window's rate is about is the **jpeg** one, which is what
`/camera/latest.jpg` serves and what perception polls.

**3. The journal is already armed, and this window takes a slice of it by LINE
OFFSET, not by a restart.** Disarming and re-arming it to get a clean file would cost
a perception restart in the middle of a measurement whose subject is a perception
frame stream. The line count recorded at G.1 step 19 is the slice point, and `tail -n
+N` is the whole mechanism.

**4. Ryan is asked for no judgement in this window.** Its answer is in the rows. He
is asked to stand somewhere and to be told when to move, and that is all — a
judgement asked here would be a judgement about the 15 fps tracking, which window 5
already took.

**5. Nothing is tuned.** Step 12 is that sentence as a numbered step, because it has
been the sentence that mattered in four consecutive windows.

### The `.env` keys: what goes in, and what comes out

This window adds nothing to either file. The table therefore says **what it must find
and what the files must read at its close** — the same purpose G.1's has, and the
reason the table survives a window in which only one of three keys moves.

| key | file | value in | in at step | out at step | re-read at the close confirms |
|---|---|---|---|---|---|
| `BODY_MOTION` | robot `/venvs/apps_venv/lib/python3.12/.env` | `1` | **G.1 step 6** | **left in by ruling** — the shell is the robot's app by Ryan's word and task 40 B.1 makes it a shell default, so the file and the process agree at every close | ☐ present, `=1`, inside the recorded sha256 |
| `BODY_CAMERA_JPEG_FPS` | robot, same file | `15` | **G.1 step 6** | **left in by ruling** — same reason; B.1 leaves the `.env` carrying "only what the defaults cannot", and 15 is what the shipped default of 8.0 cannot | ☐ present, `=15`, inside the recorded sha256 |
| `PERCEPTION_GAZE_JOURNAL` | gx10-1 `~/.config/hexapod/perception.env` | `<journal path>` | **G.1 step 8** | 16 | ☐ confirmed **absent** |

**One key out, two recorded in place, none in.** The ruling is about the robot's
`.env`: those two keys **configure the robot**, and leaving them is what makes a
restart land the app Ryan is using. `PERCEPTION_GAZE_JOURNAL` is not a robot key at
all — it **arms an instrument** on this box, it is an unbounded append at the frame
rate, and after step 10 nothing reads it. An armed journal nobody reads is a writer
with no reader that goes on writing to disk, so it comes out at step 16 and its
re-read confirms it absent.

Not touched, with reasons: `BODY_AUDIO` / `BODY_CAMERA` (F.1's, shell defaults under
task 40 B.1 as well, and the shell stays the running app),
`PERCEPTION_ALLOW_APP_RESTART` (`0`, and it stays `0`).

The robot file's byte arithmetic across both windows, written out so a mismatch is
caught rather than reasoned about. It moves once and then stands:

| point | bytes | `BODY_*` lines |
|---|---|---|
| G.1 entry | 12,961 | `BODY_AUDIO`, `BODY_CAMERA`; this is `$F.bak-g`'s sha |
| after G.1 step 6 | 12,999 | + `BODY_MOTION`, + `BODY_CAMERA_JPEG_FPS` |
| G.1 close, step 20 | 12,999 | unchanged — four lines, sha recorded as `<sha after G.1>` |
| G.2 close, step 15 | **12,999** | unchanged — four lines, sha **equal to `<sha after G.1>`** and **not** to `$F.bak-g`'s |

`$F.bak-g` is no longer the state a close returns the file to; it is the way back if
the file ever has to be restored, and each close's sha256 must **differ** from it. A
close that reads 12,961 and matches `$F.bak-g` means something outside these windows
undid the append — and the running shell would then be one restart away from changing
underneath Ryan, which is the state the ruling exists to prevent.

### The house rules, encoded in the steps below

Every rule from G.1 carries unchanged: the two-call way back with the stop confirmed
between (this window does not use it, and it is still what a failure falls back to);
no step reported before its own confirmation returns; the Pi is BST and every Pi line
is **converted**, not merely labelled, with `journalctl --utc -o short-iso` used so
there is nothing to convert; a bare `Z` is this box's own `date -u` read in the same
call; kill by PID, never `pkill -f`; **a count carries the query that produced it**;
ISO cutoffs and **never `datetime('now', …)`**; `perception.env` is grepped, never
`cat`-ed.

One more, and it is this window's own: **the instrument is dry-run against known
data before it is pointed at new data.** Step 0 below.

---

### The procedure

**All on gx10-1 unless a step says otherwise.**

**0. BEFORE the window: write the reversal-table script and prove it on window 5's
own journal.** The script is `bench/39/gx10-1/partG-decay/reversals.py` and it is
written, run and checked **before Ryan is asked to stand anywhere**. A script first
run on the window's own data is an instrument nobody has tested, and this window has
one shot at populating the edge bands.

    uv run python bench/39/gx10-1/partG-decay/reversals.py \
      --gaze bench/38/gx10-1/window5/gaze.jsonl \
      --store ~/.local/share/hexapod/hexapod.db \
      --since 2026-09-15T03:12:50Z --until 2026-09-15T03:24:13Z

It must reproduce **F.26 exactly**: `n = 296`, `head_gain == 1.0` for all 296,
**106 reversals (36 %)**, median |delta| **0.92°**. If it does not, the script is
wrong and the window has no instrument. Report which of the two files
(`gaze.jsonl`, 3,234 lines, or `gaze-final.jsonl`, 3,232) reproduced it, because
they are not the same file and only one of them is what F.26 read.

**What the script computes, as rules and not as a description:**

1. **Pairing** is `perception.gaze_roundtrip.pair` and nothing else — the first
   `moving: false` completion whose own preceding `moving: true` edge is at or after
   the gaze frame's `ts`, bounded by `MAX_START_LAG_S = 0.400`. Second completions
   and `unmatched_already_moving` are reported, never folded in. The completions come
   from the ledger, `source='gateway'`, `writer='brain.body'`,
   `json.event = 'body.pose'`, and the pairing reads the **ledger `ts` column**, never
   the Pi's `pose.ts` — the forbidden subtraction the module makes impossible.
2. **The sign convention.** Order the paired completions by their completion time.
   `delta_i = yaw_i − yaw_{i−1}` on the completion's `yaw_deg` (contract head frame,
   **positive left**). A **reversal** is `sign(delta_i) != sign(delta_{i−1})` with
   both non-zero. The first two completions of a run produce no reversal verdict.
3. **The bands** are window 4's, unchanged, so the tables can be laid beside each
   other: `|yaw_i|` in **0–15°, 15–30°, 30–45°, 45°+**. Per band: `n`, reversals,
   reversal rate, median |delta|.
4. **`head_gain`** is recomputed from the journal with the body's own
   `body.motion.gaze.edge_gain_from_image` over the frame's `image` bbox — it is
   **not** a field on the wire. Reported per completion for window 5 comparability,
   and expected at 1.0 for most of them again.
5. **The WAITING classification**, which is this window's new column. A gaze frame
   carries its own `ttl_ms` (400 in the journalled frames). A **WAITING interval**
   opens when the gap between successive **target** frames exceeds that `ttl_ms`, and
   runs for `FACE_LOST_DELAY_S = 5.0 s` from the last target frame before the gap; an
   explicit `target: null` release opens one at the release. A completion is
   **WAITING-touched** if its commanding frame falls inside a WAITING interval or is
   the **first target frame after one** (the re-acquire, which is the boundary the
   candidate is about). Everything else is **clean**.
6. **The output** is two tables: the four bands over all paired completions, and the
   four bands split WAITING-touched / clean, each cell carrying its `n`.

**1. Stamp the start, and re-take the quiet gate.** It is a second window and it gets
its own gate — the same two queries and the same ISO form as G.1 step 2. Report the
zero-row result and the `0` with the queries that produced them.

**2. Confirm nothing switched and nothing restarted.** This is the read that makes
"the same running shell" a fact rather than an assumption.

    curl -s http://192.168.88.2:8000/api/apps/current-app-status
    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; d=json.load(sys.stdin); c=d["config"]; \
        print(d["version"], d["pid"], d["health"]["uptime_s"]); \
        print(c["motion_enabled"], c["camera_jpeg_fps"], c["camera_lores_fps"]); \
        print(d["motion"]["gaze"]["body_follow"]["bound"], \
              d["motion"]["gaze"]["body_follow"]["fires"]); \
        print(d["health"]["motion_detail"]["tick_hz"], d["pose_out"]["completions"])'

`name` **`body`**, `state` **running**; `pid` **identical to G.1's post-restart
pid**; `uptime_s` consistent with the elapsed time since G.1 step 10;
`motion_enabled` **true**; `camera_jpeg_fps` **15.0**; `body_follow.bound` **true**
and `fires` **carried over from G.1** rather than zero. **A pid that changed still
ends this window**, and the reason is no longer the configuration — under the ruling
the file carries both keys, so a restart lands this same shell — it is the
**counters**: `fires`, `resets` and `pose_out.completions` are read as deltas against
G.1's, a restart zeroes all three along with the orphan block, and the two windows
stop being one series. Record `<completions t0>` and `<fires t0>`.

**3. Confirm the journal is still armed AND still writing.** Two different claims:

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, json_extract(json,'\$.stages.gaze.sink_detail')
      FROM ledger WHERE json_extract(json,'\$.event')='tick_started'
      ORDER BY id DESC LIMIT 1;"
    date -u +%Y-%m-%dT%H:%M:%S.%3NZ; wc -l ~/Repos/Hexapod/bench/39/gx10-1/partG/gaze.jsonl

`sink_detail.journal` names the path and `counters.journal_errors` is `0`; and the
line count is **higher than `<journal lines at G close>`**. The row says it was armed
at start-up; only the growing file says it is writing now. `journal_errors` rising is
a disk or path fault and the journal *never costs a frame*, so it fails silently by
design — which is why it is read.

**4. Mark the slice.** In one call, so the two are the same instant:

    date -u +%Y-%m-%dT%H:%M:%S.%3NZ; wc -l ~/Repos/Hexapod/bench/39/gx10-1/partG/gaze.jsonl

Record `<N0>` and `<slice start, gx10-1 date -u>`. **This window's frames are lines
`N0+1` onward**, and its completions are the ledger rows at or after `<slice start>`.

**5. Confirm completions are arriving at all, before Ryan is asked to do anything.**
This is capture 2's check and it is the one failure that would otherwise be
discovered after the robot was handed back.

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT COUNT(*) FROM ledger WHERE source='gateway' AND writer='brain.body'
        AND json_extract(json,'\$.event')='body.pose'
        AND json_extract(json,'\$.moving')=0
        AND ts > strftime('%Y-%m-%dT%H:%M:%SZ','now','-2 minutes');"

**Zero means the body is not reporting and the whole measurement is not happening.**
Window 5's rate for scale, with the query that produced it: **333** completions
between `2026-09-15T03:12:50Z` and `2026-09-15T03:24:13Z` — about **0.49/s**, so a
three-minute leg is roughly **88** completions and the 40-per-band floor in step 11 is
reachable. Report the count with its query, every time.

**6. Announce, then Ryan. His instruction, in his words.**

Say to him, verbatim:

> *"This one is about where you stand, not what you say. Stand out at the far left
> edge of what the camera can see — far enough that you're only just still in the
> picture — and stay out there. Every twenty or thirty seconds, look away from the
> robot for a second or two, the way you'd glance at your phone, then look back at
> it. I'll say 'swap' when I've got enough, and you move to the far right edge and do
> the same. Four legs, about three minutes each. You don't have to talk to it — just
> stay out at the edge."*

**Why each half of that is there:**

* **the edge** is the sampling fix. Window 5 put **215 of 232 completions inside
  15°**, which is why its bands cannot be compared with window 4's. The camera's
  horizontal field is **98°** (`IMX708_WIDE_HFOV_DEG`, and it is 98 and not the
  datasheet's 102, which is the diagonal), so the frame edge is about **±45°** — the
  two bands that have never carried more than 17 completions;
* **the deliberate look-aways** are the WAITING generator, and they are the ordinary
  behaviour the decay was written for: *"a phone glance, looking at a screen,
  side-eye"*. Without them there are no WAITING intervals and step 11 has one column
  and no comparison. Every twenty to thirty seconds over four three-minute legs is
  roughly **24–36 WAITING intervals**;
* **four legs, left/right/left/right**, so a one-sided asymmetry — a lamp, a window,
  the room — shows up as a left/right difference rather than as a distance effect.

**7. How he is told when to move.** Not by a timer alone. Every 30 s, read the leg's
completion count with the query that produced it, and call `swap` when the leg has
**≥ 40** completions or **3 minutes** have passed, whichever comes first:

    date -u +%Y-%m-%dT%H:%M:%S.%3NZ; sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT COUNT(*) FROM ledger WHERE source='gateway' AND writer='brain.body'
        AND json_extract(json,'\$.event')='body.pose'
        AND json_extract(json,'\$.moving')=0
        AND ts > '<leg start ts>';"

Say the word **"swap"** and nothing else — a mid-window explanation of what is being
counted is a mid-window instruction to stand differently. Record
`<leg n start>`/`<leg n end>` for all four.

**8. Watch for the two things that would invalidate the legs**, once per leg, in the
same call as the count:

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; d=json.load(sys.stdin); g=d["motion"]["gaze"]; \
        print(g["target_track_id"], g["locked_track_id"], g["acquires"], \
              g["releases"], g["lock_drops"], g["fallback"]); \
        print(d["health"]["motion_detail"]["tick_hz"], \
              d["health"]["motion_detail"]["faults"]); \
        print(d["camera_pipeline"])'

`lock_drops` climbing hard means the track is churning rather than being lost and
re-found, and a churned track is a different target, not a WAITING hold —
`_on_new_target` runs the acquire ramp for it, which the WAITING path deliberately
does not. `tick_hz` must stay near **47**; the jpeg sink must hold near **15**
(window 4 measured `jpeg_sink` 14.70 Hz, faults 0). Report both per leg.

**9. Stamp the end of the measured part.** `date -u`; `<end time>`. Bounded at
**fifteen minutes** from step 4 — four three-minute legs plus the reads. If the legs
overrun, the window stops with three legs and reports three, rather than running long
and becoming incomparable with the six before it.

**10. Slice the journal and compute the table.**

    mkdir -p ~/Repos/Hexapod/bench/39/gx10-1/partG-decay
    tail -n +<N0+1> ~/Repos/Hexapod/bench/39/gx10-1/partG/gaze.jsonl \
      > ~/Repos/Hexapod/bench/39/gx10-1/partG-decay/gaze-decay.jsonl
    wc -l ~/Repos/Hexapod/bench/39/gx10-1/partG-decay/gaze-decay.jsonl
    uv run python -m perception.gaze_roundtrip \
      --gaze ~/Repos/Hexapod/bench/39/gx10-1/partG-decay/gaze-decay.jsonl \
      --store ~/.local/share/hexapod/hexapod.db \
      --out ~/Repos/Hexapod/bench/39/gx10-1/partG-decay/roundtrip.json
    uv run python ~/Repos/Hexapod/bench/39/gx10-1/partG-decay/reversals.py \
      --gaze ~/Repos/Hexapod/bench/39/gx10-1/partG-decay/gaze-decay.jsonl \
      --store ~/.local/share/hexapod/hexapod.db \
      --since '<slice start>' --until '<end time>' \
      --out ~/Repos/Hexapod/bench/39/gx10-1/partG-decay/reversals.json

Report, together and each with the `n` that produced it: the paired count, the band
table, the WAITING/clean split, the WAITING interval count, and the `head_gain`
distribution. And report the **band population** plainly — if 30–45° and 45°+ again
carry single-digit `n`, say so first, before any rate is quoted from them.

**11. THE READ: confirm or refute. Both outcomes are stated HERE, before the data,
and the window cannot be talked into either.**

The comparison is **within this window only**. Window 4's bands were sampled
differently and window 5's were sampled near centre; neither is a control for this
one. The pre-committed thresholds:

* **the floors**: `n ≥ 40` in the WAITING-touched subset, `n ≥ 40` in the clean
  subset, and `n ≥ 40` in the two edge bands (30–45° and 45°+) combined;
* **the margin**: **≥ 15 percentage points** between the two subsets' reversal rates.

**CONFIRMED — the WAITING decay is the mechanism — if and only if:** the
WAITING-touched subset's reversal rate exceeds the clean subset's by **≥ 15 points**
with both floors met, **and** the clean subset's edge bands fall back toward its
centre bands — i.e. removing the WAITING-touched completions removes most of the
distance dependence. Then the decay is named as the mechanism, the fix is designed
against it in a later slice, and *nothing is changed in this window*.

**REFUTED — the WAITING decay is NOT the mechanism — if:** the two subsets' reversal
rates are within **15 points** of each other with both floors met, **or** the clean
subset alone still shows the edge bands reversing at roughly double its centre bands.
Then **the last named candidate is gone**: reversals happen where no boost exists
(F.26) and where no WAITING happened (here), and the honest next step is a **new
candidate list**, not a tuning of the decay. That is the same shape as F.26's
pre-written wrong branch, which fired — *"then the rate is not the mechanism, this
change should come out rather than be tuned"* — and it is written before the read for
exactly that reason.

**And a third landing that is neither, stated so it cannot be reported as a
refutation:** if either floor is unmet, the window is **under-powered**. Report the
`n` that did pair, per band and per subset, say plainly that the question is still
open, and do not compute a rate from single digits. Window 4's 65 % came from
**17 completions** and it has driven two windows of work.

**A fourth possibility that is a finding in its own right:** if the overall reversal
rate at the edges has **collapsed** relative to window 4 — the 30–45° band coming
back near the centre bands' rate at a healthy `n` — then **the distance dependence
did not survive the frame-rate change**, the thing the WAITING decay was nominated to
explain no longer exists, and there is nothing left to fix. Report it that way rather
than as a refutation of the decay.

**12. NOTHING IS CHANGED IN THIS WINDOW.** As a step, because it is the step that has
mattered most. No constant is touched, no key is added, no build is installed, and no
tuning is proposed inside the report of the read. **Tuning comes after the baseline,
never instead of it** — F.24's sequencing is the reason there is a result in results
38 at all: installing the boost first would have clamped `head_gain` to 1.0
everywhere and *deleted the independent variable the read correlates against*. The
same trap is live here: any change to the WAITING decay, made before this read,
deletes the WAITING/clean split.

**13. Capture the evidence.**

    curl -s http://192.168.88.2:8765/status \
      > ~/Repos/Hexapod/bench/39/gx10-1/partG-decay/01-status.json
    curl -s http://127.0.0.1:18792/health \
      > ~/Repos/Hexapod/bench/39/gx10-1/partG-decay/02-brain-health.json
    ssh pollen@10.0.0.43 'journalctl --utc -o short-iso -t hexapod-body -n 400 --no-pager' \
      > ~/Repos/Hexapod/bench/39/gx10-1/partG-decay/03-journal.txt

`roundtrip.json`, `reversals.json` and `gaze-decay.jsonl` are already there from step
10. The files are written; **they are not committed and not `git add`ed** — the
orchestrator commits.

**14. Read the orphan counters across both windows, before the close.** Free, and it
is the first ordinary use of 0.5.1's clearing path across an app restart:

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; a=json.load(sys.stdin)["audio_detail"]; \
        print(a["orphans_cleared"], a["last_orphan"], a["unstarted_run_deadline_s"]); \
        print(a["run"])'

`unstarted_run_deadline_s` **15.0**; `run.attached_for_s` beside it is how a run that
attached and never started is told from one that is merely young. `orphans_cleared`
**0** with a completed `run` is the correct reading for two windows in which nothing
went wrong — and it is reported as a reading, not as a pass.

**15. The close, part one: the robot's `.env` read back and recorded, with nothing
taken out.**

Under the ruling both robot keys stay. The close is a read, and it is the read that
hands task 40 a file it can trust rather than a memory of one:

    ssh pollen@10.0.0.43 'F=/venvs/apps_venv/lib/python3.12/.env; \
      stat -c "%s" $F; grep -c "^BODY_" $F; grep -n "^BODY_" $F; \
      sha256sum $F $F.bak-g'

**12,999 bytes**, `grep -c "^BODY_"` **4**, the four lines `BODY_AUDIO=1`,
`BODY_CAMERA=1`, `BODY_MOTION=1`, `BODY_CAMERA_JPEG_FPS=15`, and a sha256 **equal to
`<sha after G.1>` and different from `$F.bak-g`'s**. Tick both boxes — here the box
means *confirmed present and recorded*. An sha that moved between G.1's close and this
one, with no step in between that touched the file, is a hand or a script editing the
robot mid-window; it is the finding, and it is reported as one rather than corrected
quietly.

Then, in the same step, read the running process and report both facts together:

    curl -s http://192.168.88.2:8765/status \
      | python3 -c 'import json,sys; c=json.load(sys.stdin)["config"]; \
        print(c["camera_jpeg_fps"], c["motion_enabled"], c["env_file"])'

`camera_jpeg_fps` **15.0**, `motion_enabled` **true**, `env_file` the literal path.
**The file and the process agree, and a restart from any point — the daemon's, task
40's, or a power cycle — lands the same shell that is running.** Say it in the report,
in those words, because task 40 inherits it: its Part B item 1 turns these switches
into shell defaults and records **"the `.env` before and after by key count and
sha256"**, and the *before* is the pair recorded here.

**16. The close, part two: disarm the gaze journal on gx10-1.** **This one does come
out, and the ruling that leaves the robot's two keys in does not reach it.** Those two
configure the robot, and leaving them is what makes a restart land the app Ryan is
using; this one arms an instrument on this box. It is an unbounded append at the frame
rate, it keeps writing to disk whether or not anything reads it, and after step 10
nothing does — a writer with no reader. *"The unit must not carry
`PERCEPTION_GAZE_JOURNAL` outside a window."*

The perception restart below is **this window's only restart, and it is on gx10-1, not
the robot**: the shell stays up, its counters stand, and nothing about the robot's
`.env` is touched by it.

    cp -p ~/.config/hexapod/perception.env ~/.config/hexapod/perception.env.tmp-g2
    grep -v '^PERCEPTION_GAZE_JOURNAL=' ~/.config/hexapod/perception.env.tmp-g2 \
      > ~/.config/hexapod/perception.env
    rm -f ~/.config/hexapod/perception.env.tmp-g2
    grep -c '^PERCEPTION_GAZE_JOURNAL=' ~/.config/hexapod/perception.env || true   # expect 0
    grep -n '^PERCEPTION_ALLOW_APP_RESTART=' ~/.config/hexapod/perception.env
    date -u +%Y-%m-%dT%H:%M:%S.%3NZ; systemctl --user restart perception
    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, json_extract(json,'\$.stages.gaze.sink_detail'),
             json_extract(json,'\$.restart_armed')
      FROM ledger WHERE json_extract(json,'\$.event')='tick_started'
      ORDER BY id DESC LIMIT 1;"

Three confirmations from that one row, and the third is the one that is silent if it
fails:

* `sink_detail` has **no `journal` key** — it is back to `{"sink":"file","path":
  "/run/user/1000/hexapod/gaze.json","keep":16,…}`;
* `restart_armed` is still **`0`** — the restart did not re-arm the self-heal;
* **the row's `ts` is later than the `date -u` in the same call as the restart.**
  `tick_started` is a start-up row; an unchanged `ts` means perception did not come
  back, and then the journal is still armed and nobody can tell from the file.

**The grep, never `cat`.** Both greps, and neither prints a value.

Record the journal's final size and line count, and say plainly how many megabytes
were written where.

**17. What is deliberately left as it is.**

* **the shell is left running** on `body` 0.5.1 — motion on, camera at 15 fps, **in
  the process and in the file**, which is the whole of the ruling: the robot's normal
  state from here is the shell exactly as it is running, and a restart does not
  change it;
* **the self-heal stays disarmed.** Report the disarm's start and the total elapsed
  disarmed time. **The re-arm belongs to whichever window hands the robot back to the
  old app**, and neither of these two does. It is a debt and it is reported as one
  every time it is left standing;
* the robot's `.env` is byte-identical to its state **after G.1 step 6** — 12,999
  bytes, four `BODY_*` lines, sha `<sha after G.1>`. `$F.bak-g` holds the pre-append
  entry state and is the way back, not the target.

**18. Report, with every confirmation returned.** The slice bounds and `N0`; the four
legs with their timestamps and per-leg counts, each with its query; the band table;
the WAITING/clean split with both `n`s; which of the four landings in step 11 the
data produced, named as the one that was written before the read; the `head_gain`
distribution; the two close steps with their confirmations; and the disarmed-time
debt. **Nothing in that report is written before its own confirmation has come
back.**

### What ends the window early

* **the pid changed at step 2.** The process restarted. What is running is the *same*
  shell — the file carries both keys — but every counter this window reads as a delta
  against G.1 has been zeroed, so nothing measured after that is comparable with G.1
  and the two windows are no longer one series. Report it and stop.
* **`journal_errors` is non-zero or the file is not growing at step 3.** The gaze
  side is not being recorded and there is no table to compute. It fails silently by
  design, which is why it is checked before Ryan is asked to stand anywhere.
* **zero completions at step 5.** The body is not reporting; the whole measurement is
  not happening.
* **the instrument failed its dry-run at step 0.** The window does not run at all
  until the script reproduces F.26's 296 / 106 / 36 %.
* **the fifteen-minute bound from step 4.**

**And, as in G.1, one thing that is not a stop**: the robot being down. What is not
excused is a count reported without its query, a rate quoted off single digits, or the
gaze journal left armed past step 16.

## Part F.3 (G.1 measured): the body follows again — and the residual Ryan sees is the dead zone

**Ran 2026-09-16, 01:03:27.117Z (start stamp) to 01:13:29.083Z (close), gx10-1 UTC.**
Run off the G.1 step list above, every step confirmed before it was reported. The
gaze journal for both windows is `bench/39/gx10-1/partG/gaze.jsonl`.

**What it settles, first:** the body pivots to follow Ryan under the shell, 0.5.1's
start step lands inside its bound, and the **off-centre residual he can see with his
own eye is `DEAD_ZONE_DEG = 5.0` doing exactly what it says.** What it does *not*
settle is the stability window: the 8° jitter test is applied to the head **demand**,
which carries the tracker's own noise, so it can be broken with the subject
motionless. That is a different fault from the one he guessed at, and it is a
perception fault, not a motion one.

### The gate, the append, and the switch

| step | reading |
|---|---|
| start stamp | 01:03:27.117Z |
| quiet gate | zero non-terminal runs; **0** turns in 5 min; last turn 00:49:00.790Z |
| baseline | app `body`/`running`, camera 200, version **0.5.1**, pid **2479594** |
| self-heal | disarmed, confirmed from a **live** `tick_started` row at 2026-09-15T20:58:19.453Z, `restart_armed` **0** |
| `.env` backup `$F.bak-g` | **12,961** bytes, sha `0a3cdf34…`, **two** `BODY_*` lines |
| append | `BODY_MOTION=1` + `BODY_CAMERA_JPEG_FPS=15` → **12,999** bytes, **four** `BODY_*` lines |
| the arithmetic | 12,961 + 14 + 24 = 12,999, exact — no editor touched anything else |
| journal armed | verified from a live row at 01:04:32.878Z, **later than** perception's restart at 01:04:30.324Z; `sink_detail.journal` names the path; `journal_errors` **0**; `restart_armed` still **0** |
| stop / start | stop 01:04:54.577Z clean; start 01:05:07.124Z; `running` 01:05:11.232Z; camera 200 at 01:05:15.257Z |

The byte arithmetic is in the record because it is the cheapest possible proof that
the append is an append. A file that is 12,999 bytes by a different route is a file
something else has edited.

### Step 11: the read taken before Ryan moved at all

This is the read the whole window was built around — the shell's own account of its
start, taken while the room was still.

| item | reading | why it is in the table |
|---|---|---|
| pid | **2570385**, different from 2479594 | the restart really happened |
| version | 0.5.1 | the build under test |
| `client_step` / `borrowed_client` | **`null`** / **`false`** | motion is on, so the client step **must not** run — and it did not |
| `step` | `{bound_s 4.0, elapsed_s 2.01, outcome "ok"}` | **0.5.0 overran here on every start.** 2.01 s against a 4.0 s bound |
| `after_abandonment` | `[]` | no orphan block to clear |
| `automatic_body_yaw` | `{requested true, asserted true, error null}` | asserted, not merely requested |
| `pose` | `{enabled_motors true, goto true, goto_call_s 2.009}` + the settle sentence | where the 2.01 s went |
| `config` | `motion_enabled true`, `camera_jpeg_fps 15.0`, `lores 15.0` | the two appended keys, read back **from the process** |
| eyes | enabled / ok | |

**Step 12**, the read that decides whether this window can answer its question at all:
`body_follow.bound: true`, `hold_s 5.0`, `reads_failed 0`. **Step 13 baseline**:
fires 3, resets 0, `pose_out` completions 14, edges 29, `frames_emitted` 267.

### The fires, from the Pi's own journal

`journalctl --utc -o short-iso -t hexapod-body`, so there is no BST to convert. Every
line below carries `stable ≥ 5.0 s` — the five-second consensus was met before each
one:

```
01:05:20  target   0.0 ->  22.5  (head 22.5 commanded, head-body 22.5, stable 5.0s)
01:05:26  target  22.5 ->  27.6  (head 27.6, head-body  5.1, stable 5.8s)
01:05:31  target  27.6 ->  20.4  (head 20.4, head-body -7.2, stable 5.0s)
01:05:49  target  20.4 ->  26.5  (head 26.5, head-body  6.1, stable 5.0s)
01:05:55  target  26.5 ->  31.5  (head 31.5, head-body  5.0, stable 5.8s)
01:06:18  target  31.5 ->  26.5  (head 26.5, head-body -5.1, stable 23.9s)
01:06:34  target  26.5 -> -12.1  (head -12.1, head-body -38.5, stable 5.0s)
01:06:39  target -12.1 -> -18.2  (head -18.2, head-body -6.1, stable 5.0s)
01:06:48  target -18.2 -> -12.8  (head -12.8, head-body  5.4, stable 8.8s)
01:06:57  target -12.8 ->  53.2  (head 53.2, head-body 66.1, stable 5.0s)
01:07:04  target  53.2 ->  58.8  (head 58.8, head-body  5.5, stable 5.0s)
01:07:20  target  58.8 ->  53.2  (head 53.2, head-body -5.6, stable 15.4s)
01:07:32  target  53.2 ->  11.6  (head 11.6, head-body -41.6, stable 5.0s)
01:07:51  target  11.6 ->  35.2  (head 35.2, head-body 23.6, stable 5.0s)
```

Read the `head-body` column down: a large first move, then a **5-to-6 degree**
follow-up, then nothing until the head moves somewhere else. That column is this
window's central fact and it is the answer to Ryan's question below.

### The three holds, and the hold that produced nothing

**Holds 1 and 2 have no start word**, and the record says so rather than inventing
one. Ryan, verbatim: *"I did not originally move left. I'm not following your requests
in realtime."* So the two early holds are bounded by the fires, not by an instruction,
and nothing here is timed against a word that was not said when it was written.

**Hold 3 is bounded at both ends by receipt stamps: 01:08:41.596Z → 01:08:47.783Z.**

**It produced zero fires, and zero is the correct answer.** Head-body was **0.6°** at
the start and **2.1°** at the end, both inside `DEAD_ZONE_DEG = 5.0`: the body was
already where the head was pointing, so there was nothing to fire for. The hold is in
the record because it is the negative that makes the positives mean something.

Two further readings from that six seconds:

* `stable_for_s` went **7.64 → 13.83**, a rise of **6.19 s** against **6.187 s**
  between the two receipt stamps — three milliseconds apart. The instrument and the
  wall clock agree, and the consensus counter is counting real time;
* the journal shows **15 frames with a target** in the hold, **target yaw span
  3.86°**, `x_mid` **0.480–0.508**, a span of **0.028**. He was still, and the
  instrument says so independently of him.

### Ryan's judgement, and what the record says back

> *"just me in the room, the body doesn't seem to perfectly center it's close but off
> by some degrees. It does correct it self over time. Moves, pauses, moves, pauses,
> moves. Maybe it's too sensitive to my head motion and only moves when I'm perfectly
> still?"*

Three claims, taken one at a time against the rows above.

**"close but off by some degrees" is `DEAD_ZONE_DEG = 5.0`.** Every fire in the
journal ends at a head-body offset of **5.0–6.1°**, because the consumer stops asking
once the error is inside the dead zone. The residual he is seeing is the constant,
working. It is not drift and it is not a calibration error.

**"Moves, pauses, moves, pauses, moves" is the five-second consensus walking in
steps.** `hold_s 5.0` means the body will not move until the head demand has been
stable for five seconds, so a continuous head motion is served as a staircase by
construction. That is the design, not a defect in it.

**"Maybe it's too sensitive to my head motion" is supported by measurement — with a
correction to what "my head motion" means.** The rolling 5-second wander of the
**head demand** across the session:

| statistic | rolling 5 s wander of the head demand |
|---|---|
| p50 | **8.5°** |
| p75 | **14.2°** |
| p90 | **30.9°** |
| within `JITTER_DEG` 8.0 | **47.0 %** (1,548 of 3,292 windows) |

**Fewer than half the five-second windows in the whole session were quiet enough to
pass the 8° test.** And during hold 3, when he was genuinely still by two independent
measures, the rolling wander still **reached 8.8°** (p50 5.7°) — over the threshold,
with the subject motionless.

> **CORRECTION, 2026-09-17T08:24:59Z, by this paragraph's author (task 40 B2 item 1).**
> **That sentence attributes the 8.8° to the wrong five seconds.** The window
> that reaches it is anchored at **01:08:36.661Z** and ends at
> **01:08:41.660Z**; hold 3 begins at **01:08:41.596Z**. **4.935 of its five
> seconds lie before the hold** — it measures the approach, while the head was
> still converging and his bbox was still moving, and the arithmetic of a
> rolling window carried the value forward onto a stamp it does not cover.
>
> **Inside the hold the demand wandered 3.86°**, less than half the gate, and
> **1.92°** on `get_commanded_head_yaw`, which is the signal the gate actually
> reads. Re-measured here from the same frozen journal: 16 lines, 15 targets,
> yaw span **3.86°**, `x_mid` span **0.0277**, one `track_id` and one label.
> **Every number in the paragraph above reproduces exactly** — 3.86, 5.7, 8.8,
> 0.028 — so what is wrong is the *reading*, not the measurement, and the
> table's own numbers stand.
>
> **Hold 3 also could not have fired under any setting of either constant**,
> which is the part no one had looked at: the last target frame is at
> **+1.816 s** of a 6.187 s hold, the tracker released him at +1.931 s, and for
> the remaining **4.37 s** `BodyFollow` sat in `hold_window()`, which by
> construction neither advances the window nor clears it. **There was nothing
> to fire on.** The zero fires are credited above to `DEAD_ZONE_DEG`; that is
> true and it is the smaller half of the answer.
>
> **What survives, and it is the important half**: the gate *is* tripped by the
> tracker and not by Ryan. Sized properly in results 40, the cost is **10 missed
> stretches in 169** — about one body-turn in seventeen — and in each of the ten
> the demand swung **9–15°** while his bbox centre moved **≤ 0.030**. Still a
> perception finding, still the same signal as G.2's identity churn; only the
> magnitude and the exhibit change. `JITTER_DEG` stays at **8.0**: the
> pre-committed procedure that went looking for the right threshold returned
> **8.97°**.
>
> (One number I do not reproduce: the 8.82° is **8.66°** on the exact bounds
> quoted here. The difference is which frame anchors the rolling window and it
> changes nothing, but it is not worth leaving unsaid.)

**The mechanism: the 8° test is applied to the head DEMAND, and the head demand
carries the tracker's own noise.** So the stability window can be broken by detection
jitter alone. His hypothesis is right that the gate is being tripped too easily; it is
wrong only in whom it is tripped by. **That is a perception finding, not a motion
one** — and G.2's identity churn below is the same signal seen from the other end.

### This is not a regression: the old app's four constants, and one correction owed

| constant | old app (`docs/rules/body-motion.md` §7, `camera_worker.py:131-138`) | the shell |
|---|---|---|
| hold | 5.0 s | **5.0 s** |
| jitter | 8° | **8°** |
| dead zone | 5° | **5°** |
| clamp | ±90° | **±90°** |

**All four identical.** The old app left the same residual by the same constant, in
the same room, for the same reason. What changed tonight is not the behaviour but the
visibility of it: the fire lines now say `head-body 5.1` out loud. **This is the
behaviour Ryan already had, newly instrumented.**

**A correction owed to the rules file.** `docs/rules/body-motion.md` §7 also lists a
spring `ω 1.5 / ζ 1.0` among the body-follow values. Those are `_BODY_FOLLOW_OMEGA`
and `_BODY_FOLLOW_ZETA`, and they are **dead code in the old app, referenced nowhere
in the checkout** — found when the lift dropped them and nothing missed them. The
rules file documents them as live constants and it should not. **Planning owns that
fix and will cite this line.**

### G.1 close, 01:13:29.083Z

| check | reading |
|---|---|
| `.env` | **12,999** bytes, **4** `BODY_*` lines in order, sha **`919074db…`** |
| sha vs `$F.bak-g` | **different** (`0a3cdf34…`) — and different is the **correct** direction |
| process | 0.5.1, pid **2570385 unchanged**, `motion_enabled true`, `camera_jpeg_fps 15.0` |
| `body_follow` | fires **42**, resets **1**, `reads_failed` **0**, `bound` **true** |

The sha comparison runs the way round the ruling requires. **A file that matched the
backup at the close would mean the window's append had been undone** — and the
running shell would then be one restart away from changing underneath Ryan. It does
not match, the file and the process agree, and **a restart from here lands the shell
that is running.**

---

## Part F.3 (G.2 measured): the decay window — the distance dependence collapsed, and the WAITING comparison is under-powered

**Ran 2026-09-16, 01:14:35.870Z (leg 1) to 01:28:34.132Z (the extra leg's end),
gx10-1 UTC**, on the same process G.1 left — pid 2570385 throughout, no restart, no
switch. Frozen journals and the instrument are in `bench/39/gx10-1/partG-decay/`.

**The landing, before anything else.** Of the four landings written down in step 11
before the read, **two came back**:

1. **THE DISTANCE DEPENDENCE COLLAPSED.** On the clean subset the reversal rate is
   **24 / 29 / 25 / 30 %** across the four bands, on n = 113 / 84 / 209 / 137. Window
   4 claimed *"beyond 30° the rate roughly doubles"* — 65 % and 62 % — **on n = 17 and
   n = 8**. Those two bands now carry **209 and 137 completions** and read **25 % and
   30 %** against **24 %** at centre. **The thing the WAITING decay was nominated to
   explain does not exist.** Overall 27.3 %, against window 4's 37 % and window 5's
   36 %.
2. **THE WAITING COMPARISON IS UNDER-POWERED, by three completions.** WAITING-touched
   n = **37** against the pre-committed floor of **40**. It reads **41.2 %** against
   clean **26.3 %** — a gap of **14.9 points against a pre-committed margin of 15**,
   missed by **a tenth of a point**.

**The pre-commitment earned its keep tonight.** Without it, a 41 % against a 26 % on
n = 37 would have been written up this evening as the WAITING decay CONFIRMED. It is
under its own floor on both counts, so it is not confirmed — **and it is not refuted
either.** It is the same candidate it was, now with a number attached and a sample
size that says the number cannot be trusted yet.

### The procedural miss, stated plainly

**G.2 step 0 requires the reversal script written and proven against window 5's
journal BEFORE the window runs. It was not.** Leg 1 started at 01:14:35 and the script
was built while Ryan was standing at the edge.

The window was not spoiled — the analysis is entirely offline, the frames were being
recorded by perception and not by the script, and the script was proven against window
5 before a single number below was read off it. But **the instrument was untested at
the moment its data was being made**, and that is precisely the condition step 0
exists to prevent. If the script had turned out to need a field the journal was not
carrying, the legs would have been unrepeatable and Ryan's fourteen minutes gone. It
is recorded as a miss, not as a near-miss.

### `x_mid` could not classify the legs, and that is itself a finding

The plan classified the four legs by the face's horizontal position in the frame.
**It cannot be done, and the reason is structural: the camera is on the head, and the
head tracks the person.** Someone at the far edge of the **room** therefore sits at
the **centre of the frame**, because the head has turned to put them there.

The proof is a single call at 01:18:47, all three numbers from the same instant:

| reading | value |
|---|---|
| `x_mid` p50 | **0.437** — near the middle of the frame |
| gaze target yaw | **99.8°** — near the edge of the room |
| head pose yaw | **91.67°** — the head, turned to do it |

**So the legs are classified by gaze target yaw in the body frame**, which is the
quantity that actually says where in the room he stood. `x_mid` stays in the record as
what it really is: a reading of **tracking quality**, not of position.

**A sign note, as measured and no further.** Ryan called it *"the right edge"* and the
head went to **+99°**, which the contract head frame calls positive-**left**. A person
standing to the robot's left is on the observer's right when facing it, so the two
descriptions are not necessarily in conflict. This record says **"the positive-yaw
side, which Ryan called right"** and does not assert which of the two is wrong,
because nothing in this window measured it.

### The four legs

From the frozen final journal, by gaze target yaw:

| leg | from → to | s | n | yaw p10 | yaw p50 | yaw p90 |
|---|---|---|---|---|---|---|
| CENTRE control | 01:11:35 → 01:17:41 | 366 | 2,693 | −7.0 | **0.5** | 7.7 |
| POSITIVE edge | 01:17:54 → 01:19:51 | 117 | 821 | 57.2 | **99.2** | 101.1 |
| NEGATIVE mid | 01:20:26 → 01:21:45 | 79 | 577 | −42.3 | **−36.3** | −29.2 |
| NEGATIVE edge | 01:26:08 → 01:28:34 | 146 | 1,070 | −100.0 | **−85.8** | −40.7 |

**The negative edge leg is an extra leg**, and it was asked for because the first pass
left the 45+ band single-sided: the negative side had topped out at **−36°** while the
positive side sat at +99°. A band populated from one side only is a band that cannot
tell distance from direction. Ryan gave ninety more seconds and it became a true
mirror — **−94.1° median against +99.2°**. The watch that detected the shortfall and
then the extra leg is `partG-decay/extra-leg-watch.txt`.

### The instrument did not reproduce F.26 — and that is a correction to results 38

Step 0's own command, run against window 5's journal at the cutoff the plan wrote
(`--until 2026-09-15T03:24:13Z`), returns **n = 325, 119 reversals (36.8 %), median
0.94** — against F.26's published **296 / 106 (36 %) / 0.92**. The plan said a
mismatch means the script is wrong. It was not. **Two mechanisms were found, both
verified, and both are faults in F.26 rather than in the script:**

1. **F.26 was taken mid-window.** Its *"2,789 gaze frames"* is the journal's line
   count at **03:19:27.054** and its *"300 completions"* the ledger count at
   **03:19:29.06** — both read while window 5 was still running. `--until
   03:24:13Z` is simply **not the cutoff F.26 read**. At F.26's own read point the
   journal carries 2,789 in-window frames and the ledger 297 completions, which is
   where its numbers came from.
2. **At that cutoff, F.26 folded in the completions rule 1 forbids.** Under F.26's own
   definition — every completion in the window except the first, **296 of 297**,
   paired or not — the script reproduces it **exactly**: **n = 296, reversals = 106,
   35.8 % → 36 %, median |delta| 0.9169 → 0.92.** All three to the digit.

**So step 0 rule 1's "reported, never folded in" is a *correction* to F.26, not a
restatement of it.** Under rule 1, the same window at the same read point gives n =
290 and 106 reversals — and the fact that 106 appears at both cutoffs is
**coincidence, not agreement**: the two 106s are computed over different completion
sets. The proofs are `proof-window5-gaze.txt`,
`proof-window5-gaze-final.txt` and `proof-window5-at-F26-read-point.txt`.

**Nothing was tuned to hit a target.** The reproduction was obtained by implementing
F.26's definition and running it, not by adjusting rule 1 until the published number
appeared.

**And a naming trap, documented so nobody falls into it twice.** Window 5's
`gaze-final.jsonl` (3,232 lines) is a **byte-exact prefix** of `gaze.jsonl` (3,234) —
it is missing the last two frames, both of them written after window 5's stop. **The
file called "final" is the EARLIER snapshot.** The two produce **identical tables**;
they differ only in the line, candidate and `unmatched_no_completion` counts, which is
why the difference has never mattered and why it would be easy to miss. The same trap
is disarmed for this window by naming: `gaze-window.jsonl` and
`gaze-window-final.jsonl` below.

### The table

    uv run python bench/39/gx10-1/partG-decay/reversals.py \
      --gaze bench/39/gx10-1/partG-decay/gaze-window-final.jsonl \
      --store ~/.local/share/hexapod/hexapod.db \
      --since 2026-09-16T01:14:35Z --until 2026-09-16T01:28:34.132Z

```
journal lines       10170  (in window 6135, targets 6124, releases 11)
pose edges          1174  (starts 587, completions 587)

PAIRING   paired completions (n) 580   [864 pairings collapsed]
          unmatched_already_moving 1209  <- reported, never folded in
          second_completions          7  <- reported, never folded in
HEAD_GAIN == 1.0: 579 of 580;  > 1.0: 1  (max 1.3195)
WAITING   22 intervals (gap 11, release 11)
          completions waiting 30, reacquire 7, clean 543
```

**TABLE 1 — all paired completions**

| band | n | verdicts | reversals | rate | median \|delta\| |
|---|---|---|---|---|---|
| 0–15 | 115 | 113 | 29 | 26 % | 0.78 |
| 15–30 | 89 | 89 | 25 | 28 % | 0.80 |
| 30–45 | 217 | 217 | 57 | 26 % | 0.95 |
| 45+ | 159 | **124** | 37 | 30 % | 0.65 |

n 580, deltas 579, verdicts 543, reversals **148**, **27.3 %** of verdicts, median
**0.80**, p95 9.22.

**TABLE 2a — WAITING-touched** — n 37, verdicts 34, reversals 14, **41.2 %**, median
0.85, p95 55.29

| band | n / verdicts / reversals | rate | median \|delta\| |
|---|---|---|---|
| 0–15 | 2 / 2 / 2 | 100 % | 4.69 |
| 15–30 | 5 / 5 / 1 | 20 % | 0.74 |
| 30–45 | 8 / 8 / 5 | 62 % | 1.40 |
| 45+ | 22 / 19 / 6 | 32 % | 0.76 |

**TABLE 2b — clean** — n 543, verdicts 509, reversals 134, **26.3 %**, median 0.80,
p95 8.31

| band | n / verdicts / reversals | rate | median \|delta\| |
|---|---|---|---|
| 0–15 | 113 / 111 / 27 | 24 % | 0.78 |
| 15–30 | 84 / 84 / 24 | 29 % | 0.81 |
| 30–45 | 209 / 209 / 52 | 25 % | 0.94 |
| 45+ | 137 / 105 / 31 | 30 % | 0.62 |

### Three readings that change how that table is read

**1. The 45+ band is contaminated by the yaw soft limit.** **39 of its 159
completions sit at exactly ±91.673°** — the joint's soft limit — and they produce
**36 zero deltas**, which correctly yield no verdict. This matters for how the band is
read, not only for how it is divided: **at the limit, "no reversal" means the joint
cannot move**, not that the head is settled. The script computes that band's rate on
its **124 verdicts** and says so, rather than dividing by n and quietly crediting the
mechanical stop with stability.

**2. The first non-unity `head_gain` this instrument has ever seen.** One row, on a
re-acquire at 86.11°, at **1.3195**. It decides nothing — 579 of 580 are still exactly
1.0, and the edge boost remains refuted as the primary. But F.26's *"`head_gain` ==
1.0 everywhere"* is **no longer a blanket fact**, and anything built on it as one
needs this line.

**3. The edge bands are populated at last.** **376 of 580 completions beyond 30°**,
against window 4's 25 and window 5's near-zero. **F.27's non-comparability objection
is answered by this window's sampling** — the bands can now be laid beside each other
because they are no longer built from single digits. That is exactly what the four
legs bought, and it is why the extra leg was worth ninety seconds of Ryan's evening.

### The clamp was reached, for the first time

`target_deg 90.0` against `head_deg 91.67` at the positive edge — **the first time
`MAX_DEG = 90.0` has been hit on this robot.** At 99° the head **cannot** re-centre:
the body is out of travel and the person is 9° beyond where the body can go. Whether
90 is the right clamp for this body is a results question and not tonight's; what is
settled is that the room is bigger than the clamp, and that a person at the edge of it
will sit outside the body's reach.

### The invalidators, and the health of the run

None triggered.

| invalidator | reading |
|---|---|
| `body_follow.reads_failed` | **0** |
| `body_follow.bound` | **true** |
| `lock_drops` | **0** |
| motion faults | **0** across **63,465** poses at **43.17 Hz** |
| slow sends | 12 |
| fires / resets | **101 / 1** cumulative at the close, against 42 / 1 at G.1's — **59 fires** in this window |

### The tracker's identity churn — a perception finding, and the same signal as G.1's

**57 acquisitions and 21 releases, for one man in one room**, and worse at the edge.
The 21 releases are confirmed independently in the combined journal for both windows.

**The journal's own evidence that these are not phantom faces**: of the tracks, **four
swept 0.35–0.85 of the frame width** — that is a person moving — and the **only
stationary one lasted three frames, 0.37 s**, at the frame edge. Wall art or a
reflection would have been there for the whole four minutes; a 0.37 s stationary track
is a flicker, not a second person.

**This is a perception finding, not a motion one — and it is the same signal whose
noise breaks G.1's 8° jitter test.** The two windows found the same thing from
opposite ends: the tracker's output is noisy enough to trip a stability gate applied
to the head demand, and noisy enough to lose and re-acquire one stationary man
fifty-seven times in fourteen minutes.

### G.2 close, 01:28:58.921Z

| check | reading |
|---|---|
| `.env` | **12,999** bytes, **4** `BODY_*` lines, sha **`919074db…`** — **unchanged from G.1's close**, as the ruling requires, both keys left in |
| process | 0.5.1, pid **2570385**, `motion_enabled true`, `camera_jpeg_fps 15.0` |
| file vs process | **they agree** — a restart from here lands the shell Ryan has been using |
| gaze journal | disarmed 01:29:05.334Z, confirmed from a **live** `tick_started` row at **01:29:07.602Z** (later than the restart): **no `journal` key in `sink_detail`**, `restart_armed` still **0** |

**Two frozen journals, and both are named so nobody analyses the wrong one:**

| file | lines | what it is |
|---|---|---|
| `gaze-window.jsonl` | 7,365 | through the first "done" — **without** the extra leg |
| `gaze-window-final.jsonl` | 10,170 | **with** the extra leg; this is the file every table above was computed from |

**The debt this window hands on, unchanged and unpaid:** the self-heal is still
disarmed. The row confirming the disarm is 2026-09-15T20:58:19.453Z with
`restart_armed 0`, and it was still 0 at both closes — so it has stood at least the
**4 h 30 m** from that row to G.2's close. **The re-arm belongs to whichever window
hands the robot back to the old app, and neither of these two did.** It is reported as
a debt every time it is left standing.

---

## The close: what landed, what is untested, and what this slice hands on

Written 2026-09-16 against the whole of this file, the brief
(`docs/tasks/39-thin-body-app-slice-3.md`) and this session's commits from
`0125aac` to `8c1d783`. **Nothing below is a new measurement**; it is the
record of what the sections above add up to.

**The brief's other number, measured here as it asked**: target 4k lines, and
this file closes at **4,734**.

**A note on this section's own edits.** The close was written first as an
append, against a file whose earlier sections were byte-identical to what the
windows left. Sweeping it found six places where the record was behind what had
shipped (the last subsection lists them), and four of those would have let this
close certify holes it did not know about — so on 2026-09-16 those six sections
were amended in place, **each with a dated line saying what it read before and
none of the original prose deleted**. Everything else above this line is
unchanged, and the amendments are the only edits to sections older than this
one.

**The brief's gate, read first.** Phase 5's section-7 gate had four items and
this slice owed the fourth: *a scripted conversation with barge-in matches the
recorded one*. **It is met** — F.2 ran live on the robot with three asks, three
replies and one barge; the barge cancelled and cleared, the next reply spoke on
the same socket, the echo gate never fired across 13.2 s of the robot counting
to twenty into its own microphone, and the first-clause floor held on all three
(`first_clause_spoken_chars` 12 / 67 / 47). Ryan's judgement of the voice,
asked once: **"it felt natural"**. The other three items stood throughout:
motion tests passed in results 38, tracking was judged no worse on 0.3.1, and
the old app is still installed and startable — proven at 19:30Z on the F.1 way
back, and not re-proven per window since, by Ryan's *"we don't need to switch
back to the old app if we're progressing on the new one"*.

**What the robot can do now that it could not on 2026-09-14.** It hears through
the shell and hears better than the old app did on the same sentence in the
same room; it speaks, and goes on speaking past its first reply; it can be
interrupted and knows the difference between a person and its own voice,
because the body tells it what the speaker has actually played; it makes a
sound that is not speech, for the first time in this project's life; its body
pivots to follow a person again; and its head leaves rest at start instead of
inheriting whatever the last app left. **What it still cannot do is go quiet
when its owner presses mute** — that fix is written, tested and installed, and
has never been exercised on the hardware. It is the first item of the untested
list below and it is the one that matters most.

### 1. What each part landed, with its commit

Three commits this file cited by hash were **not in `HEAD`'s history** — they
were rewritten by a rebase across the two boxes. All three have been corrected
in place above, each with a dated line saying what it read before; the table
gives the hash a reader can now find. The note after the table says why one of
the three mattered far more than a typo would.

| part | what it was | what landed | commit |
|---|---|---|---|
| **A** | the audio rules extracted before anything was lifted, with the plumbing section from the outset | `docs/rules/body-audio.md`, **127 rules and 48 plumbing items across 20 sections**; 35 cited files re-diffed byte-identical *that day*; 330 citations bounds-checked, 8 misquotes caught; two of the brief's premises corrected (the 1.5 s self-mute does not run; the filler banks are not files); the live mute fault found by hand and measured passively at 28.3 kB/s | **`4e14288`** (was cited as `f867ee6`; corrected in place), bench `cd9b42e` |
| **B** | the shell's teardown, bounded, before the audio | `TEARDOWN_BUDGET_S = 10.0` across ten steps, each timed and logged; a `Step` cannot be built without a finite bound and the bounds must sum exactly; two of three suspects refuted on code and my own three-identical-journals evidence withdrawn | `4577962` |
| **B** (second half) | the SDK closed explicitly rather than at interpreter exit | an eleventh step, `sdk`, calling what `__del__` calls and not what `__exit__` does | `9efd6f2` |
| **C** | the eyes | lifted from task 38 with results 38's requirement — a known state on start **and** on stop, the wake queued by the controller so no caller can forget; `set_on_emotion`'s first writer in this package | `caaa603` |
| **D** | audio in the shell | `shell/audio.py` (2,528 lines) and `shell/sfx.py`, one duplex socket, one send path behind `MuteGate`, the device's own playback position, SFX synthesised in stdlib with no asset declared; three named first-window failures each prevented and each seen to fail; a fourth found while writing — **`audio.end` is not the end of playback** | `25db6d4` |
| **D.9** | the console volume, which had never reached the robot | an additive v2 `volume` frame, the gain applied in the output callback via `audioop.mul` behind a guard that names the 3.13 removal, and the orthogonality property asserted rather than noted | `c237f4f` → `1a36a1d` → **`0125aac`** |
| **E** | the gates move to the gateway | `ingest.py`, `playback.py`, `gates.py`, `body/gesture.py`, `body/mute.py`; the mic-ingest counter the brief asked for and Part A had to work around; the echo check keyed on position first with text as a second vote; `audio.end` made unkeyable in four places plus an AST check | `949ebbe` |
| **E.2** | the ingest rate read against itself | the 9.7 % overcount fixed and the `max(BUCKET_S, …)` floor reinstated after I dropped it | `1f14e4c` |
| **E.4** | `position_source` into contract 3.8 | prose, schema, `x-emitter-required`, change log, conformance both directions, and the body and brain constants pinned equal | **`949ebbe`** — *not* `7513b09` as E.4 said, and not its replayed twin either; see the note below the table |
| **B.6** | task 34 D.3's STT backoff, carried code with no evidence since it was written | exercised for the first time by a deliberate STT restart on gx10-2: **29 Pi reopens served, 3 dials, 25 held-off refusals**, the 250 → 500 → 1000 ms ladder read off the countdown lines, and the reset confirmed by absence | `bcb24bd`, `81580e4` |
| **the console aside** | not this task; recorded because the fault family is the slice's own | one missing parenthesis had killed the console's whole inline script since 2026-09-13 and it rendered identically to a working page | `6b7facc` |
| **the wheel** | body **0.4.0** on the robot, five pre-flight checks green | the first publish of anything in this slice to the hardware; `Requires-Dist` 0, the gain confirmed on the robot at three levels with 512 bytes in and 512 out at each | `4203c72` |
| **F.1** | the ears window | **the ears work and beat the old app on the same sentence**; `position_source: device` proven on hardware; `send_failures 0`; the teardown measured at **0.998 s against a 10.00 s budget** with every step inside its own bound, and B.5's corrected prediction right in all three particulars. **Partly landed, and the section now says so**: steps 15–17 of the 28 — the mute, the unmute and the gain — **were not run**, dropped live when the driven-socket break took the window over; and the DoA answer the window was the only place to take sat unwritten in the raw. Both were written into F.1 on 2026-09-16 | procedure `285c254`, `2fbb583`; results `6b2c91b`, `7462c87`; the first attempt and the daemon deadlock `c8f6bef`, `14da976` |
| **F.1's break** | a driven socket spoke exactly one reply and discarded the rest silently | found from `decode_pacing`'s `hold_release: cap` at 4.001 s — an assumption about a peer's behaviour, asserted in a comment, with no check anywhere, and both sides individually correct | diagnosed in `6b2c91b` |
| **F.1b** | the gateway learns to speak twice | `_driven_done` becomes per-reply through `DRIVEN_REPLY_STATE`; four readers collapsed onto one predicate; contract v1 §10.1–10.4 amended and a §10.7 change log added to a file that had none; the silent discard made loud | fix `dcdf087`, results `e712d14` |
| **the store fix** | outside every part; found while answering a question about the camera | `MAX_LINE = 8 MiB` had been declared since task 31 and **never passed to asyncio**, so the real bound was 64 KiB and `state.room_now` had been frozen **seventeen hours**; 304,957 brain-side incidents and 153,876 perception-side. The fix is the declared number, the over-long line now gets an error reply instead of a dead connection, and both sides count it where a health read looks | fix `6f1b0d0`, results `a2fb4ea` |
| **F.2** | the scripted conversation, the plan's gate | read live rather than replayed, with the reason written down; the `speech_dropped` row is the best single artefact this slice produced — `barge_audible_source: playback`, `barge_position_source: device`, `speaking_audio_ms` 11,240 against `speaking_elapsed_ms` 8,921, which is **`audio.end` ≠ end of playback measured in the field** | `f0bb7c3`, Ryan's judgement `fcbb47f` |
| **after the voice** | two brain-side changes that follow from one lifetime socket | `_tts_failed` per-reply with the divergent reader split off as `_driven_unavailable`, no consecutive-failure bound and the argument recorded; `build_sfx` gets its caller, so the robot can make a sound that is not speech; `beep` joins `ROBOT_ACTIONS` | **`ebd269a`** (was cited as `b916bfc`; corrected in place), results `8535508` |
| **G, the build** | body **0.5.0** | the five-second consensus lifted as `BodyFollow` over one number and a monotonic clock, arbitrated against spill by larger-absolute-sign-preserved; the orphaned run cleared on reconnect and on a 15 s deadline; the start pose landed early from task 40 B.2. The spring constants `ω 1.5 / ζ 1.0` were **dropped because they are dead code in the old app** | `4aa1c71`, results `f8c24bb`, `c9ee935` |
| **0.5.1** | the correction to 0.5.0, decided before it was built | the client borrow moved outside the pose step with its own 10.0 s bound (constructing `ReachyMini` takes ~4.5 s and alone exceeded the 4.0 s bound, so the check failed on every healthy start); an abandoned step can no longer rewrite its own verdict's evidence — the late completion lands in `after_abandonment` as its own timestamped fact. **It had no results section until 2026-09-16**; it has one now — *body 0.5.1 on the robot*, with the wheel table, the six pre-flight checks, and G.1 step 11 as its first motion-on exercise | `5103020` |
| **the ack chirp** | Ryan: *"yes I would like an acknowledgement chirp"* | the old app's one-line rule turned out to be **retrospective** — both its terms are facts about the past — so the decision point is the `user_message_ack` frame, the first instant every fact it needs is certain; a later point was rejected on this slice's own measurement (~4.6 s slowest attach-to-first-audio, and **a late chirp is worse than none**). The `ack` bank was chosen **on the rendered bytes**, not on the name. **It had no results section until 2026-09-16**; it has one now — *The acknowledgement chirp: the rule turned out to be retrospective* — and the owed-paragraph above it now points forward instead of contradicting it | `84d50e4`, seen-to-fail `bench/39/gx10-1/partG/09-ack-chirp-seen-to-fail.txt` |
| **G.1 / G.2** | both windows written out as step lists before they were run | nine contradictions found in the writing; the keys ruled to stay in the robot's `.env` by Ryan's word, and fourteen places had quietly assumed they would not | `b8d6a50`, `6aff7a9`, `454d987` |
| **F.3 (G.1 measured)** | the body-pivot window | **the body follows again** — 42 fires, `bound: true`, 0.5.1's start step `ok` at 2.01 s of a 4.0 s bound. Ryan's residual is `DEAD_ZONE_DEG = 5.0` working; his *"moves, pauses, moves"* is the five-second consensus walking in steps; his *"too sensitive to my head motion"* is **right about the gate and wrong about whose motion** — the 8° test is applied to the head *demand*, which carries the tracker's noise, and was broken with him motionless | `8c1d783` |
| **F.3 (G.2 measured)** | the decay window | **the distance dependence collapsed**: 24 / 29 / 25 / 30 % across four bands on n = 113 / 84 / 209 / 137, against window 4's claimed doubling to 65 % and 62 % on n = 17 and n = 8. The WAITING comparison is **under-powered by three completions and a tenth of a point** — and the pre-commitment is what stopped it being written up as confirmed | `8c1d783` |
| **the rules-file correction** | `docs/rules/body-motion.md` §7 documented two dead constants as live | fixed by planning, citing F.3's line | `38a590a` |
| **the results-38 correction** | F.26's reproduction | the script reproduced F.26 **to the digit** only under F.26's own definition, taken mid-window at 03:19Z, which folds in the completions step 0's rule 1 forbids — so results 38 now carries a dated correction written by its author | `570bc2e`, `9d05fc8` |

**Why the three rebased hashes are worth a paragraph rather than a footnote.**
Two of them are clean swaps, verified by `git patch-id --stable` rather than by
the message: Part A's `f867ee6` → **`4e14288`** and the post-voice brain
commit's `b916bfc` → **`ebd269a`**, content identical in both cases.

**E.4's is not a swap, and checking the mapping rather than accepting it is
what found that.** Its dated pointer exists *for exactly this problem* — *"this
line is how the next reader gets there"* — and the hash it handed the reader,
`7513b09`, is not in `HEAD`. Its replayed twin `f6ce240` turns out **not to
carry the contract files at all**; in `main`'s history they are in **`949ebbe`**
(*"brain: the ingest counter, the gates keyed on playback, the double tap (task
39 Part E)"*), a commit whose message describes precisely the change they belong
to. **The rebase fixed the mis-staging the paragraph was written to compensate
for, and left the compensation standing.** So the pointer was doubly wrong: an
unresolvable hash, attached to a fault that no longer existed. It has been
corrected in place with the durable form — `git log -S'position_source' --
docs/contracts/body-protocol-v2.md`, which searches content and survives any
rebase.

**The general lesson is cheap and this slice paid for it twice**: a hash written
into a results file is a reader-with-no-writer waiting to happen the moment
anyone rebases, and a pointer whose own subject is *"the commit message does not
mention this"* is the worst possible place to learn it. **A content query does
not rot.**

### 2. The untested rules

CLAUDE.md: *"A rule that cannot be exercised yet is recorded as untested, not
as implemented."* Everything below shipped in this slice and **has not been
exercised on the hardware**. Two of these were found by sweeping this file
against the raw reads rather than by remembering them, which is the argument
for the sweep.

**The first two rows are the two this slice most believes it proved.** They are
first on purpose: both are Part D claims with a green suite, a pre-flight and a
prose section behind them, and **neither has ever run on the robot**, because
F.1's steps 15, 16 and 17 were skipped when the driven-socket break took that
window over. A part that is tested everywhere except the one place it is for is
the shape this whole file has been finding in other people's code.

| what is untested | why it could not be exercised | what would exercise it |
|---|---|---|
| **1. the shell's `mute` — the whole privacy fix** | **F.1 steps 15 and 16 were not run**, and no mute has been set since the shell became the running app: `mic.muted false`, **`dropped_muted 0`**, `send_failures 0` on every read taken. D.3 said plainly that the test proves *the body does not call send*, not that nothing arrives — and the arrival half is still owed. **The counter-case is measured and the case is not**: the old app streamed 22.1 MB under a held button (D.5), so the check has been seen to fail and never seen to pass | a console mute or a double tap with the shell running, read as `mic.bytes_sent` flat **and** `voice.mic_ingest.bytes` flat with `quiet: true` on the socket. One console press |
| **2. the `volume` frame end to end** | **F.1 step 17 was not run.** `gain.changes 0`, `level 100`, `factor 1.0` for the life of the shell — **the gain has never been changed on this robot, only read at unity**. What ran on the hardware was the pre-flight's in-process levels (100 / 50 / 10, 512 bytes in and out at each), which is the orthogonality property and not the frame: console slider → route → frame → wire → `apply` → speaker has never run | Ryan moving the console slider while the shell is running: the next buffer's amplitude changes, `gain.changes` increments, and `played_samples` / `heard` / `position_source` do **not** move. One console slider drag |
| the **double tap** end to end — `gesture.py`, `mute.py`, `MuteSwitch.for_hub` | no double tap has been delivered to the brain. The argument-order fault E.6 found would have fired on the *first* one, which is a measure of how untested this path is | Ryan tapping the head twice, 0.15–1.4 s apart, more than 10 s after a start |
| `TOUCH_WARMUP_S = 10.0` | the same; and its failure mode is a robot that mutes itself on every start, which nothing has yet had the chance to do | a double bump inside ten seconds of a start, suppressed and logged |
| **0.5.1's orphan-run clearing**, both paths — the reconnect `_cancel_run` and `UNSTARTED_RUN_DEADLINE_S = 15.0` | `orphans_cleared: 0` at both G closes, correctly. **The quiet gate that keeps a publish clean is precisely what prevents a run being in flight at a restart** — the two G windows were gated on *no non-terminal run and five minutes since the last turn*, which is the exact condition under which the orphan cannot exist | a brain restart or a link drop deliberately taken **inside** a reply, announced, with `orphans_cleared` and `last_orphan` read after. It cannot be got for free by waiting |
| the **`ack` chirp's two suppressions** — `reply_was_audible`, and `CLOBBER_ABORT_REASONS` | built and unit-tested the same night (329 lines of seen-to-fail evidence), but **no TTS failure and no clobber has occurred since it landed**. Every chirp so far has fired on a clean ack | talking over the robot mid-reply and then speaking again: the barge writes the abort reason, the next ack must be silent |
| `_tts_failed` per-reply, and the `_driven_unavailable` split | **no TTS backend failure has happened** since it landed. The test that proves the split is scoped is a test nobody edited, which is evidence about the change and not about the robot | restarting `tts-qwen3-vc` mid-conversation — which the console does as a `ROBOT_ACTION` already, so this is a deliberate act and not a wait |
| the playback-keyed gates' **`latency` position source** | `position_source: device` and `position_fallbacks: 0` on every read the robot has produced. **Only `device` has ever been seen**; `latency` and `buffer` are both unreached code on this hardware | a backend whose output callback carries no `outputBufferDacTime` — a different device, or PortAudio on a host API that does not report it |
| `echo_position` and `echo_refuted_by_position` | F.2's one barge wrote `barge_echo: no_text_match`. The position-first verdicts — the outcomes the Pi could never produce and the whole reason the check moved — have **never been written in production** | a partial whose text matches what is being spoken: the robot repeating a phrase back, or a person reading the reply aloud |
| `HALLUCINATION_TIERS`, carried **off** | not merely untested: rules 6's own finding is that the cascade is **fully inert under cortex**, and three of the four tiers need per-word logprobs and word timestamps `NeMo-Speech` does not emit | an STT that emits logprobs and word timings, at which point the numbers are re-derived rather than switched on |
| the **crowd / name gate** (`faces >= 2 and not wake_name_heard`) | **nothing fills `faces` or `wake_name_heard`** — the room count does not reach the gateway. A test asserts `_barge_input` fills neither and **fails the day somebody does**, which is the right shape for this | perception's room count wired into the gateway's barge input (Phase 4 work) |
| `TTS_SPEAKER_PREFILL_MS` (80 ms) and `SPEAKER_HIGH_WATER_S` (3.0 s) | carried numbers whose stated reason is a LAN hop the plan removes; `exercised=False` in `gates.CARRIED` with an owner file that exists | measuring underruns on the body's own speaker at and either side of 80 ms. F.1 saw `underruns 1` on one reply and nothing has been read against it |
| `THINKING_SUPPRESSED_WHILE_TTS` | `exercised=False`; it needs a reply to arrive while TTS is already active, which the median case makes impossible — three of four fillers were cancelled before any sound | a second turn admitted while the robot is still speaking |
| the **teardown's abandonment path**, and the `os._exit(0)` behind it | every one of the eleven steps completed on the one measured stop (0.998 s of 10.00). The only abandonment this project has ever seen was 0.5.0's **start** step, which is a different code path | a stop with a genuinely hung step. B.3's honest limit stands unchanged: a thread in uninterruptible kernel sleep cannot be abandoned at all |
| 0.5.1's `after_abandonment` list | `[]` on every read, correctly — nothing has overrun since the bound was fixed | the same event as the row above |
| the store's `LineTooLong` **reply** path, and `refused` / `oversize` | `refused 0, oversize 0` since the fix. The 8 MiB bound has not been approached; what was proven was the 64 KiB fault, against `HEAD`'s server in a scratch copy | a line over 8 MiB — which the `objects` fold will eventually produce, and which is the argument for length-prefixed framing rather than a larger number |
| `classify_error` and the two-member `FATAL_ERROR_CODES` | **no `error` frame has arrived from the gateway** in any window. The unknown-and-absent-code branch is the one most likely to run first and is the one least likely to be noticed | an STT or TTS error on the duplex socket, which B.6's restart produced on gx10-2's side but not as a frame to this body |
| the `sfx` **tool chirp**, and the console's `beep` action | `tool_sent: 0`; no tool call has run while the shell was the app, and the console beep has not been pressed. `sfx.dropped_beeps_off` and `sfx.dropped_unknown_bank` are the two ways it fails quietly and both read zero | a tool-calling turn; and one press of the console's beep, which exists precisely to make the speaker testable with no reply at all |
| the eyes driven by the **`emotion` frame** | the eyes have been lit from the controller's own queued wake in every window. `set_on_emotion` has a writer now and **no `emotion` frame has been sent to the robot** | a reply carrying an emotion tag, or a console-driven `emotion` frame |
| the big-endian byteswaps; `load_sounddevice` past its first `except`; whether the 256 ms dmix patch is still on `/etc/asound.conf` | what is left of D.9's own untested list after its discharge was written in on 2026-09-16. **Three of its five members had run on the robot and the list never said so** — `PortAudioBackend`, `build_doa`, and `_set_realtime_priority`'s **success** path (`rt_priority: "SCHED_RR 50"`; only the `PermissionError` branch had ever run on this box). `/etc/asound.conf` is the one that still matters: **nobody has read it**, and the 256 ms dmix figure every buffer argument in Part D rests on is an inherited number | a big-endian host for the first (none is coming); one read of `/etc/asound.conf` for the third, which is a read-only `ssh` and costs nothing |
| **DoA on `sensors`** | the array itself is no longer untested — F.1 measured **`present: true`, 10,777 reads, 581 speech reads, 0 errors**, written into F.1 on 2026-09-16 and discharging D.7's *undetermined from this box*. **What is untested is that the values go anywhere**: Pi-side item 10 asked whether direction of arrival rides on `sensors`, and nothing carries it | deciding whether DoA belongs on `sensors` at all, and if not, recording it as read-and-unused rather than leaving a probe whose output has no consumer |
| `gates.CARRIED`'s own `exercised` flags | hand-maintained, and at least one is now stale: `THINKING_DELAY_S` is marked `exercised=False` and **was exercised in production** on 2026-09-15 at 22:55Z — four arms, one sound, three cancelled before any sound. `ACK_CHIRP_GATE` is still `False` although the chirp shipped | a test that fails when a flag disagrees with a counter the health surface already carries — the same shape as the reason-with-no-writer check in E.3 |

### 3. The open items, each with its home

Not a wish list. Every row names where it goes, and three of them are already
closed by a commit in this session's log.

| item | home |
|---|---|
| **The hunting has no candidate left.** The WAITING decay was never the primary (F.13: the hunting happens while the face is tracked), it is now under-powered as a secondary by three completions, and **the distance dependence it was nominated to explain has collapsed** at proper sampling. The honest next step is a **new candidate list**, not a tuning of the decay | **task 40 Part B.2**, which already carries this slice's motion findings (`418a151`) |
| **The 8° jitter test is applied to the head demand**, which carries the tracker's noise: 47.0 % of five-second windows passed it across the whole session, and it was broken at 8.8° with Ryan motionless by two independent measures. **A perception fault, not a motion one** | **task 40 Part B.2**, and the perception side of the Phase 4 next-slice list |
| **The tracker's identity churn** — 57 acquisitions and 21 releases for one man in one room, worse at the edge, with the journal's own evidence that these are not phantom faces. The same signal as the row above, seen from the other end | as above |
| **The body's 90° clamp was reached on both sides**, for the first time on this robot: `target_deg 90.0` against `head_deg 91.67`. At 99° the head cannot re-centre because the body is out of travel. **Whether 90 is right for this body** is not a rows question | **needs Ryan** (it is a judgement about his room), then task 40 Part B.2 with the measurement above as its input |
| **The shell has no sfx guard of its own.** The brain's `speaking` suppression is the only thing between a chirp and a spoken reply; the body plays whatever `sfx` bank it is sent. The ack clip is 180 ms against a 575 ms fastest first chunk, so the margin is real — and it is a margin, not a gate | **task 40** — a shell change, and therefore a wheel and a reinstall |
| **`superseded` and `superseded_merge` fall through `why._REASON_WHY`.** The map carries only the v1 spelling `superseded-merge`; v2's `ABORT_REASONS` are the underscored pair, so a v2 body's supersede lands on `WHY_BODY_ABORT` by the origin fallback instead of `WHY_SUPERSEDED`. Verified on code today. The chirp's own `CLOBBER_ABORT_REASONS` gets it right, which is how the two spellings were noticed | **task 40** (brain), with the fixture-day test the gateway's rules require |
| **The `objects` fold.** `room.py:709` folds `objects.model.admitted()` — every object ever admitted — rather than the `located()` filter directly below it; `admitted` is sticky, never cleared, and rehydrated up to 1,000 at start. **8 MiB buys ~70,000 objects of headroom, not a cure**: the row grows monotonically and will re-cross any limit | **Phase 4 next-slice list** |
| **`brain/console/health.py`'s `_perception_health`** still answers *"perception is Phase 4; no perception process exists yet"* while perception is running and writing the room row. A second check that measures nothing, on the same endpoint as the one that was fixed. (The line number this file gives, `:372`, moved when the store fix landed; it is the function, not the line) | **Phase 4 next-slice list** **[CORRECTED 2026-09-25, task 111 A.2: changed in the tree, together with the contract test that pinned the sentence (`tests/contract/test_console_api.py:561`), driven once against the old string to see it fail; the line is `health.py:388` now, not `:372`; NOT live until a restart.]** |
| **Length-prefixed framing for the store socket.** Named at the constant in the same diff as the fix, and said there in as many words: *this raise is a bound, not a design* | **Phase 4 next-slice list** |
| **Which client writes a line longer than 64 KiB** was the open question when the fault was found; the `objects` fold is now the answer's leading candidate and the two items should be read together | **Phase 4 next-slice list** |
| **`begin_speech` re-arming on run end rather than on delta.** A run that streams and finishes while the previous reply is still playing, uncancelled, never gets a driven request — a console-submitted turn while the robot is talking. Any later delta recovers it | **Phase 4 next-slice list**, filed at F.1b; a shell change with a reinstall |
| **`barge_votes` is `[]` on the one path that fires.** The verdict came from the arming path, so no per-rule votes were recorded. A vote list that is empty exactly when the gate fires **cannot disagree with its verdict** — this slice's own definition of a check that measures nothing | **task 40** or the next gateway slice; it is a gap in the record of *why*, not a fault in the barge |
| **The robot has no clock it consults.** Asked the time it answered *"Two fifty. Tuesday afternoon."* with `tool_loop` showing `iterations: 0, calls: 0` — the day right, the hour wrong, answered from context | **task 40 / behaviour**; filed, not this slice's subject |
| **The daemon's `STOPPING` wedge.** `enable_motors()` sits outside the try/except in `stop_current_app`, `is_app_running()` counts `STOPPING` as running and `stop_current_app` refuses a second stop in that state, so **no API call recovers it** and `/api/daemon/restart` does not either — the force-release its own docstring asks for was never added when restart-in-place was. The only fix is a daemon **process** restart, which is `sudo` | **needs Ryan** for the recovery; and every future procedure bounds its "poll until neither running nor error" and names this fault rather than polling for ever |
| **The self-heal has been disarmed since 2026-09-15T18:07:06.579Z** — at least 4 h 30 m at G.2's close, and still disarmed. The re-arm belongs to whichever window hands the robot back to the old app, and neither G window did | **task 40's first window**, or **needs Ryan** if the shell is to stay the app indefinitely — in which case the self-heal's relationship to the shell is a design question and not a debt |
| **F.1's steps 15–17 were never run** — the mute, the unmute and the gain on the hardware. Written into F.1 on 2026-09-16 with the raw that shows it (`dropped_muted 0`, `muted false`, `gain.changes 0`); the *record* is fixed and the *measurement* is still owed. They are the hardware half of Part D's privacy fix and the whole of Part D.9's point | **task 40's first window**; one console press and one slider drag |
| **DoA's `absent_reason` contradicts its own `present`.** It reads *"the array has not been probed yet"* beside `present: true` and 10,777 reads. D.8 built that field to tell *"no array"* from *"nobody looked"* and the fix now produces the mirror fault: a never-cleared reason asserting nobody looked while the counter beside it says somebody looked ten thousand times. **A field that says the same thing whatever the probe did is a reader that cannot disagree with its own subject** — and the pre-flight could not catch it, because on gx10-1 `present` is always false, which is the one case where the string is true | **task 40 Part D item 10**, which expected DoA open: the array half is **closed** by F.1's read, and this field is what is left of the item. A body change, so a wheel |
| **`gates.CARRIED`'s `exercised` flags are stale in the code.** `THINKING_DELAY_S` is marked `exercised=False` and was exercised in production on 2026-09-15 at 22:55Z — armed 4, `filler_sent` 1, `cancelled_before_sound` 3; `ACK_CHIRP_GATE` is still `False` although the chirp shipped at `84d50e4`. **A flag claiming untested after the thing has run is the same fault family as a rule recorded implemented before it could run** — CLAUDE.md's sentence read backwards — and it is worse than the original, because the untested list is the one place a reader trusts to be pessimistic. Not edited here; recorded | **a brain change, next slice.** The durable form is not a hand-maintained boolean but a test that fails when a flag disagrees with a counter the health surface already carries — the same shape as E.3's every-declared-reason-has-a-writer check |
| **The G.1 and G.2 evidence captures named in their own step lists were never taken.** `partG-window/01-status.json`, `partG-window/02-journal.txt`, and `partG-decay/01-status.json` / `02-brain-health.json` / `03-journal.txt` do not exist under `bench/39/`, and `partG-window/` was never created. **The evidence is not lost — it is somewhere else**: the canonical 10,404-line gaze journal with its sha256, `JOURNALS.md`, the reversals instrument and its outputs, and F.3's own prose, which carries the fire lines, the band tables and the counters. What is gone is the two `/status` snapshots and the Pi journal dump as *files*. **A step list that names a capture nobody takes is a check that measures nothing** — the fault this slice has named in five other people's code, committed here in a procedure this session wrote, and not noticed until the close swept the directory | **the record** — task 40's first act: either take the equivalent captures on the next window, or amend the step lists so they name what is actually kept. A procedure that is routinely half-run stops being a procedure |
| **Three commit hashes in this file were not in `HEAD`** (§1 above). **Corrected in place on 2026-09-16**, each with a dated line saying what it read before; E.4's needed more than a swap, because the rebase had also undone the fault its pointer existed to compensate for | **closed here.** What planning may still want is the general rule: a results file cites content queries, not hashes, wherever the hash is the only route to the thing |
| **`docs/rules/body-motion.md` §7's dead spring constants** — documented as live body-follow values, referenced nowhere in the old app's checkout | **closed**: planning fixed it at `38a590a`, citing F.3 |
| **F.26's method correction** — the published figures were read mid-window and fold in completions the pairing rule forbids | **closed**: results 38 carries a dated correction by its author at `570bc2e` and `9d05fc8` |
| **The start-pose question** — *should the shell assert a known head pose when motion is off* — raised in F.1 and deliberately not answered in a window | **closed**: moved into task 40 B.2 (`a364bd1`) and landed early in 0.5.0 (`4aa1c71`), because Part G's window runs with motion on and a head at rest under lit eyes would have contaminated the judgement |
| **The console's inline-script syntax check in `make test`, plus a reachable-handler assertion, and `Cache-Control: no-cache` on the console's HTML** | **next-slice items 12 and 13**, filed when the console aside was written |

### What this slice got wrong, and corrected itself on

The close should not read as a victory lap, and this slice does not support
one. Its own corrections, in the order they happened:

* **B.1** — I reported that every stop had been a SIGKILL from three identical
  journal endings. True, and it proves less than I claimed: a 0.2 s stop and a
  19.8 s stop leave an identical journal, and two of those three apps restored
  cleanly. **I read an instrument that cannot tell the cases apart as though it
  could** — this slice's own fault family, pointed at my reasoning.
* **A.3** — two of the brief's premises were wrong and had to be corrected
  before anything was lifted.
* **E.2** — my first repair of the ingest rate dropped the `max(BUCKET_S, …)`
  floor and reinstated a 132 MB/s reading from a 24 µs-old socket.
* **B.5** — the teardown-journal format it predicted was wrong, corrected
  before the window, and the correction was right in all three particulars.
* **The `ValueError` count** — my first "incidents since the restart" read
  308,032 because the lines carry no timestamp and `"V"` sorts above `"2"`.
  Anchored by line number the answer is **0**. The instrument was broken, not
  the fix, and it is the same shape as the `datetime()` cutoff fault from the
  same morning.
* **0.5.0's start pose** — we built an abandonment that did not stop anything.
  The abandoned thread carried on, completed the pose and **rewrote the
  evidence its own `overran` verdict had been computed from**. Two readings of
  one event that disagree, produced by our own code, hours after naming that
  family. Naming a family is not the same as being immune to it.
* **G.2 step 0** — the brief required the reversal script proven against window
  5 *before* the window ran. It was not; it was built while Ryan stood at the
  edge. The analysis is offline and nothing was spoiled, but **the instrument
  was untested at the moment its data was being made**, which is the exact
  condition step 0 exists to prevent. Recorded as a miss, not a near-miss.
* **`x_mid`** — the plan's leg classifier cannot work, because the camera is on
  the head and the head tracks the person, so the edge of the room is the
  centre of the frame. Withdrawn mid-analysis and replaced by gaze target yaw.
* **F.26** — reproduced exactly, and the exactness is what exposed two faults
  in the original rather than in the script.

### And the corrections this close itself forced

Writing the close swept the whole file against the raw and the log, and found
**six places where this file was behind what had shipped**. Four of them would
have let the record certify holes it did not know it had, so all six were fixed
in the sections themselves on 2026-09-16 rather than only noted here — each with
a dated line saying what it read before, in the file's own idiom, and none of
the original prose deleted:

| what was wrong | where it is fixed |
|---|---|
| **F.1 read as though the window completed.** Steps 15–17 — the mute, the unmute, the gain — were dropped live when the driven-socket break took over, and nothing said so. The two claims this slice most believes it proved were resting on it | F.1, *What this window did NOT run*; and rows 1 and 2 of the untested list |
| **The DoA answer sat in the raw and never reached the prose**, which is the same defect as a measurement that lives only in chat. And `absent_reason` contradicts the `present` beside it | F.1, *The DoA answer*; D.9's list; a new open item |
| **0.5.1 had no landing record**, although every reading in both G windows was taken on it | *body 0.5.1 on the robot* |
| **The `ack` chirp's last word here was that it does not exist**, hours after it shipped — with a finding the owed paragraph could not have predicted, that the old app's rule is *retrospective* and therefore decidable at the ack | *The acknowledgement chirp*; the owed paragraph now points forward |
| **three rebased commit hashes**, one of them a pointer whose only job was to be findable, attached to a fault the rebase had already undone | Part A, E.4, the post-voice section |
| **D.9's untested list outlived its own discharge** — three of its five members had run on the robot | D.9 |

**The shape of all six is one shape, and it is this slice's own.** Every one is a
record that disagrees with a reading taken the same day: a list that says
untested after the thing ran, a field that says nobody looked beside a counter
of ten thousand looks, a paragraph that says not built beside the commit that
built it, a pointer that cannot resolve, a window reported as though its last
five steps had happened. **This file spent four thousand lines finding that fault
in the old app, the SDK, the daemon, the store and the console, and produced six
instances of it in itself.** Naming a family is not the same as being immune to
it — which is the sentence Part G already had to write once tonight about code
we had just built, and this is the second time in one slice.

**What is deliberately *not* patched above are the measurements themselves.** The
mute has still never been closed on the hardware and the volume slider has still
never been moved. Writing down that a thing is untested is not the same as
testing it, and the close is careful about which of the two it just did.
