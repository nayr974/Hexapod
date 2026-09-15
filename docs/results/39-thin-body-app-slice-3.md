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
