# Results 292: the Roon socket flaps a quarter of an hour after the brain starts

**Serves `docs/architecture/personality.md` section 9 (the hands: the Roon
tools).** Box: **gx10-2**, steps 2 and 3 (the library's build path, read; the
fix at 222's seam and the storm detector). Brief:
`docs/tasks/292-the-roon-socket-flaps-after-the-brain-starts.md`. Step 1
(gx10-1, the log's shape) had NOT landed when this ran -- there is no section
of its own below and nothing here re-measures the live brain. Step 4 (the
gated restart and the read) is gx10-1's and is OWED. Receipt by the
classifier, mode as it falls, the reason line quoted in section 8. Written
2026-10-29 (this box is `America/Vancouver`; every stamp below is UTC and read
from this box's clock in the same call as the sentence quoting it).

---

## 1. The premises, re-read against origin before anything was built

Origin was at `5f556b83` at the fetch; the worktree rebased onto it clean. The
brief's amendment, results 290 sections 1.2a and 1.2b, results 286 and results
287 were read in full rather than from their summaries, and the installed
`roonapi` 0.1.6 was read at
`/home/ryan/repos/Hexapod/.venv/lib/python3.12/site-packages/roonapi/`.

### 1.1 The leak's mechanism: CONFIRMED at the library

`RoonApi.__init__` ends with `threading.Thread(target=self._socket_watcher)`,
`daemon = True`, started. `_socket_watcher` loops `while not self._exit`, and
the only writer of `_exit` on `RoonApi` is `stop()`, which also calls
`self._roonsocket.stop()`. So a client dropped without `stop()` reconnects for
the life of the process, exactly as results 290 section 1.2a says. The
reconnect sleep is `while not self._exit and count < 21: count += 1;
time.sleep(1)`, which is the 21.02 s that section measured from the log.

**AND `stop()` IS A REAL REAPER, not a flag.** `_socket_watcher`'s inner sleep
tests `_exit` every second and the outer loop tests it again, so a stopped
client's thread is gone within its current one-second tick plus the 2 s poll.
That is why the fix below can close a client synchronously and not wait.

### 1.2 The brief's amendment names the WRONG ONE of the two construction sites

The amendment says: "the integration probe runs every 600 s (`next_probe_s
600`, read from the child), each probe builds the family again through
`_family` and `RoonAdapter(host, port, token)`". **The first half is right and
the second is not, and the correction matters because it is where the 600 s
clock actually lives.**

`IntegrationRunner.apply` (by symbol,
`brain/src/brain/integrations/base.py`) calls `_register()` only under
`outcome.ok and not self.registered`, and `_register` sets `self.registered =
True` on the first successful `register_family`. A steadily reachable core
therefore builds the family **once**, not once per probe; the family site
leaks one client per **down-to-up transition**, which is rare.

The site that runs on a 600 s clock is the **scrobbler**.
`now_playing_source`'s inner `source()` carried the same expression -- `built =
adapter or RoonAdapter(host, port, token)` -- and
`brain/src/brain/mind_loop/briefing_music.py`'s `SCROBBLE_CRON` is
`"*/10 6-23 * * *"`: **one call every 600 s**, each of which reaches
`adapter.zones()` and so `RoonAdapter.connect()` and so a new `RoonApi`.

Two independent corroborations that this is the right site, neither of them
mine to re-measure:

* results 290 section 1.2a's first cycle is at **05:30:00Z**, a `*/10`
  boundary, with the brain started at 05:15:34Z -- a cron boundary, not a
  probe offset;
* its growth curve is one new loop roughly every eight minutes over an hour
  (1 at 05:30, 8 at 06:33), which is a 600 s cadence read through 300 s
  samples.

**This is a correction to a brief and not a refusal of it.** Both sites had
the defect and both are fixed; what changes is which one the measured 600 s
clock belongs to, and therefore which arm is the headline reading. It is
driven rather than argued, in
`test_THE_FAMILY_BUILDER_RUNS_ON_A_TRANSITION_NOT_ON_EVERY_PROBE`: six ok
probes build the family once, a down-and-up builds it a second time, and the
client count stays at one through all of it.

### 1.3 What 286 and 287 left standing, re-read

286 fixed the browse field (`input`, not `search_input`) and 287 added one
retry on roonapi's abandoned 2.5 s poll, **deliberately kept off `play_key`'s
action browse** -- re-issuing a call the core may already have received would
be a second play. Nothing in this task touches either. `read_twice`,
`BrowseMarks` and the `play_key` source assertion
(`test_A_RE_READ_IS_NEVER_HANDED_AN_ACTION_TO_RE_ISSUE`) are unchanged, and
the arm added in section 3.4 below asserts the storm reaches `timeout` through
287's path rather than around it.

### 1.4 222's seam is the right seam and is still installed

`install_keepalive_fix` rebinds the MODULE attribute
`roonapi.roonapi.RoonApiWebSocket`, which `_server_setup` resolves at call
time, so every socket a reconnect builds is ours. Results 290 section 1.2b
established that the installer never reported a failure in 30,500
roonapi-bearing lines. **That is why the detector needs no seam of its own**:
the class 222 already installs is the one object every socket in the process
passes through.

---

## 2. What was built

Three things, all in `brain/src/brain/integrations/roon.py` plus one line of
wiring in `brain/src/brain/integrations/supervisor.py`.

### 2.1 `RoonClients`: ONE client per core, built once, reused

A module-level holder (`roon.CLIENTS`) keyed by `(host, port)`. Both
construction sites now read `adapter if adapter is not None else
held.get(host, port, token)`; the `adapter=` injection seam that every test
and the pairing script use is untouched.

**The cache could not live in the adapter.** `RoonAdapter.connect` has always
memoised its own `RoonApi`; what leaked was the ADAPTER. The holder is
therefore above it.

**The token is still read on every call.** That late binding is what Ryan's
Enable click needs -- the token file appears with the brain already running --
and it is preserved: `get()` compares the token and rebuilds only on a change.

### 2.2 The old client is CLOSED on any rebuild

`RoonAdapter.close()` is new: it drops the client and calls `RoonApi.stop()`.
Three details that are the whole of it:

* **Idempotent and never raising.** A repair on a probe's path cannot be
  allowed to fail the probe.
* **It refuses to stop a client it does not own.** `_owned` is set only in
  `connect()`; an `api=` handed in by a test or the pairing script is dropped,
  not stopped, because a repair reaching outside its own object is how the
  next class of fault starts.
* **A `roonapi` with no `stop()` is a logged False**, not an AttributeError:
  the shape changing must not take the music down with it.

`RoonClients._close` counts every release and every successful stop;
`close_all()` is wired to the integration's `aclose`, so shutdown reaps the
threads instead of leaving them.

**A rebuild that leaves the previous client open is the leak in a new place**,
which is why the storm repair in 2.3 goes through `close_all()` and why
`test_A_TOKEN_CHANGE_REBUILDS_AND_STOPS_THE_CLIENT_IT_REPLACES` asserts the
replaced client's `stopped` flag and not just the live count.

### 2.3 `SocketWatch`: the storm detector, with three states and a repair

The counter rides on the class 222 already installs: `KeepaliveSafeRoonSocket`
gains a `run()` override that calls `super().run()` and, in a `finally`,
reports the death to the watch **only when the library's own `failed_state` is
set**. That flag is True only on the branch that logs `Session unexpectedly
disconnected!`; a socket WE stopped took the `_exit` branch and leaves it
False. **Our own reaping is therefore not counted as a flap**, or the detector
would feed itself the evidence for its next rebuild
(`test_OUR_OWN_REAPING_IS_NOT_COUNTED_AS_A_FLAP`).

The sweep runs on the integration's probe -- the heartbeat this integration
already has -- after the probe and inside a `contextlib.suppress`, so a broken
detector cannot withdraw the music tools
(`test_THE_PROBE_RUNS_THE_SWEEP_AND_THE_SWEEP_NEVER_FAILS_THE_PROBE`).

On a storm: close every client, let the next caller build one, clear the
window, write **one** `roon_socket_storm` ledger row (`source: integration`,
carrying `reconnects`, `window_s`, `threshold`, `clients`, the boot-wide
`disconnects` and `action`). A second storm inside `STORM_HOLD_S` sets
`halted`, writes the row with `action: halted`, puts `STORM_HALTED_LINE` on
the integration's status line, and stops trying. No restart is ever taken: the
brief is explicit that a recurrence must be caught by an instrument, and the
brain restart is gx10-1's and Ryan's.

---

## 3. THE READING: the client count over time

**WHERE THIS COUNT WAS TAKEN, SAID PLAINLY FIRST.** The live brain and its
Roon core are on **gx10-1**, and restarting it is not this task's to do. No
turn, probe or replay went to the live core or the live brain from this box;
nothing was sent to either. So the count below is taken **in a harness on
gx10-2**, against the production construction path, with the one object that
leaks swapped for a counting stand-in **on the installed package**, which is
the name `RoonAdapter.connect` resolves (`from roonapi import RoonApi`, inside
the method, at call time). The arms drive the real `connect()` and the real
`close()`. A count of our own adapter stub would have counted our idea of the
leak.

### 3.1 What was counted, and how

A live client is a `RoonApi` instance that has been constructed and not
`stop()`ped -- precisely the thing that carries a `_socket_watcher` thread.
One **interval** is one 600 s tick's worth of work on the measured clock: one
call through the construction site. Six intervals, because that is the span
results 290 section 1.2a measured the growth over (one loop at 05:30:00Z,
eight at 06:33Z: an hour).

### 3.2 The series, pre-fix beside production

`tests/rules/test_roon_client_leak.py`,
`test_THE_CLIENT_COUNT_OVER_SIX_INTERVALS`, one harness and one counter
parametrised over the two shapes:

| interval | pre-fix shape (`origin/main` blob `2b4812c0`) | production |
| --- | --- | --- |
| 1 | 1 | 1 |
| 2 | **2** | 1 |
| 3 | **3** | 1 |
| 4 | **4** | 1 |
| 5 | **5** | 1 |
| 6 | **6** | 1 |

Total clients ever constructed: **6 against 1**.

**THE DEFECT IS REPRODUCED ON THE PRE-FIX CODE**, which is the arm that makes
the flat column mean something: a flat count with nothing to be flat against
is a number. The pre-fix column is the expression both sites carried at
`origin/main`, written out in `_pre_fix_interval` because the production line
is gone and an arm that cannot state the defect cannot show it was removed.

### 3.3 The same reading through the two real call sites

* `test_THE_SCROBBLER_IS_THE_600_s_CLOCK_AND_IT_HOLDS_ONE_CLIENT`: six calls
  through the production `now_playing_source` source -- the `*/10` job's own
  entry point -- live clients `[1, 1, 1, 1, 1, 1]`, `CLIENTS.built == 1`.
* `test_THE_FAMILY_BUILDER_HOLDS_ONE_ADAPTER_ACROSS_SIX_BUILDS`: six family
  builds, `CLIENTS.built == 1`, `CLIENTS.live() == 1`.
* `test_THE_FAMILY_BUILDER_RUNS_ON_A_TRANSITION_NOT_ON_EVERY_PROBE`: six ok
  probes through the real `IntegrationRunner` build the family once; a
  down-and-up builds it twice; the client count is 1 throughout.
* `test_NEITHER_CONSTRUCTION_SITE_STILL_BUILDS_ITS_OWN_ADAPTER`: the detector
  is to count the surface's call sites and read which branch each drives, so
  both sites are asserted at the source to reach the holder and to carry no
  `or RoonAdapter(` in code (comment lines excluded, because the comment above
  each site quotes the removed line on purpose).

### 3.4 What a search does inside a storm: nothing had to change

The brief asks that `roon_search` inside a storm report `timeout` and not
`library`. **It already did, and the arm is a pin rather than a fix.** Read at
the library: when the socket is down `RoonApiWebSocket.send_request` logs
`Connection is not (yet) ready!` and returns `False`; `RoonApi._request` then
polls `results.get(False)` for its 2.5 s and returns `None`. So every call
inside the storm has the shape of an abandoned poll, which 287's second
reading turns into `BrowseTimeoutError` and 256 kept out of `library`.
`test_292_A_SEARCH_INSIDE_A_SOCKET_STORM_IS_A_timeout_AND_NOT_library`
(`tests/rules/test_roon_adapter_against_the_library.py`) asserts the library
premise at its source and then the adapter's refusal slug through `_refusal`.

---

## 4. The detector, and the three states it refuses to collapse

An instrument that answers `0` whether it is watching a quiet core or watching
nothing at all agrees with every verdict. `SocketWatch.reading()` therefore
returns one of four states, and the order they are tested in is the rule:

| state | when | `reconnects` |
| --- | --- | --- |
| `unreadable` | the keepalive class is not installed, so no disconnect would ever reach the counter | **`None`**, never 0 |
| `storm` | the count is at or over the threshold | the count |
| `not_applicable` | installed, but **no client has connected in this process** | the count (0) |
| `ok` | installed, a client has connected, the count is under the threshold | the count |

* **`unreadable` carries `None` and not `0`** because a number there reads as
  "none happened". A failed install is not a fact about the sockets.
* **The positive observation is tested BEFORE the client proof.** A storm is
  something seen and needs no corroboration; it is the negative claim, "no
  storm", that must prove its subject existed. Testing `not_applicable` first
  would have let nine cycles read as "nothing to watch" if `note_client` had
  ever failed (`test_A_STORM_IS_REPORTED_EVEN_IF_NO_CLIENT_WAS_EVER_COUNTED`).
* **The proof is taken at the one line that opens a socket**,
  `RoonAdapter.connect()`, and not at `__init__`: building an adapter opens
  nothing. `test_THE_PRODUCTION_connect_IS_WHAT_PROVES_THE_SUBJECT` drives it
  through the production path rather than by calling `note_client` by hand.
* **The negative control is the half that makes the positive one mean
  something.** The threshold arm is parametrised at `STORM_RECONNECTS - 1`
  (expects `ok`) and `STORM_RECONNECTS` (expects `storm`): the detector is
  seen NOT to fire before it is trusted to fire.
* **The boot-wide total survives a repair.** `clear_window()` empties the
  window and leaves `disconnects`, because a counter a repair resets is a
  counter that cannot show the repair ran.
* `test_THE_INSTALLED_CLASS_STILL_SETS_failed_state_ON_THE_UNEXPECTED_BRANCH`
  is the ground truth the absence depends on: if upstream renames that flag
  the counter reads zero for ever, and this arm goes red instead.

---

## 5. The two constants, derived from measurements and not chosen

No date literal is written anywhere in this landing. Three interval literals
are, and each is derived:

* **`RECONNECT_PERIOD_S = 21.02`** -- results 290 section 1.2a paired each
  `Will try to reconnect in 20s` with the `Session unexpectedly disconnected!`
  that followed it over the last 30 pairs: min 21.014 s, median 21.018 s, max
  21.037 s, and the library's own `while count < 21: time.sleep(1)` is why.
  **Nothing waits on this value.** It is the divisor the threshold is derived
  from.
* **`STORM_WINDOW_S = 60.0`** -- the unit the one measurement of a storm is
  stated in (23 cycles per minute at eight concurrent loops), so the threshold
  is comparable with the measurement without a conversion in between.
* **`STORM_RECONNECTS = 9`** -- in 60 s one reconnect loop can produce at most
  `ceil(60 / 21.014) + 1 = 4` cycles (three whole periods plus a boundary
  straddle at each end), so two concurrent loops can produce at most 8. Nine
  cannot be reached by fewer than three concurrent loops. **A core that has
  genuinely gone away -- one client, reconnecting for ever -- never trips
  it**, and neither does one client losing its socket while a second is built.
  The healthy base rate the zero is read against is **zero**: the 06:44:55Z
  child had 0 cycles at +15 min and the two read-only probes saw 0 of 38
  (results 290 sections 1.2a and 2.8). At the measured storm rate of 23 a
  minute, the detector fires about 24 s into the window.
* **`STORM_HOLD_S = 600.0`** -- one whole accrual interval, measured: the
  scrobble job is `*/10` and the integration probe's backoff maximum is 600 s
  (`integrations/base.py` `MAX_INTERVAL_S`). One hold covers exactly one
  opportunity for a leak to accrue by some other route.

**N IS STATED HERE BECAUSE STEP 1 HAD NOT LANDED.** The brief says N comes
from step 1's healthy base rate; step 1 (gx10-1) has no results file at
`5f556b83`. The base rate used is the one already in the record, results 290's
two zeros, named above. **If step 1 measures a non-zero healthy rate, the
threshold is the thing to re-derive**, and it is one named constant with its
arithmetic in a comment beside it.

---

## 6. What the building found

### 6.1 The double was one method behind, and the guard caught it

`tests/rules/test_roon_transport.py`'s
`test_THE_FAKE_ADAPTER_CARRIES_EVERY_METHOD_THE_TOOLS_CALL` went red the
moment `RoonAdapter.close` existed: "the fake is missing ['close']". That is
the rule working -- a method added to a task's calls is mirrored on the DOUBLE
-- and the fake now carries `close` with a counter of its own.

### 6.2 The brief's premise about `_family` (section 1.2 above)

Corrected and driven. It is the one finding here that changes what a reader of
the brief would believe.

### 6.3 Nothing on this box can show the fix on the live brain

The count in section 3 is a harness count. **The leak's cure is not
demonstrated on the robot by this landing** and cannot be: the brain, its
core, its store and its restart are gx10-1's. Step 4 is where that reading
lives, and its shape is already written into the brief -- cycle counts at +15,
+30 and +60 minutes and the storm row's count over the next day, read as a
zero against its base rate.

### 6.4 One module-level singleton, declared

`roon.CLIENTS` and `roon.SOCKET_WATCH` are process-wide by design (the socket
instance is replaced on every reconnect, so a per-instance counter resets at
the event worth counting). The new test file's autouse fixture swaps and
restores both **and** `roonapi.roonapi.RoonApiWebSocket`, because a leak
between tests that looked like the fix working is exactly this task's fault
family one level up.

---

## 7. `docs/architecture/personality.md`

**Section 9's Roon row MOVED** by this landing (gx10-2, 2026-10-29), and
section 14's `Dated` line re-dated in the same push. The row's new clause says
what 292 steps 2-3 changed, that it is IN THE TREE and NOT YET LIVE, and that
gx10-1's step 4 publish is the read it is owed. No other row moved: nothing
here touches the mind, the social layer, perception's outputs or the body's
expression. The prose of the section is the planning session's and is
untouched; only the audit row and the audit's date were edited, which is a
worker's part.

---

## 8. The receipt

`gates292a`, **LIGHT**, armed 2026-10-29T01:46:41Z on tree
`ef9d48216d0a7a42b23848cffea411ee5004bd7b`, HEAD `9ed5e36f`. No mode was named
before arming; the classifier's line, quoted verbatim from
`~/bench-archive/292/gates292.log`:

```
######## MODE LIGHT  (classifier rc=0, tool .../tools/receipt_mode.py)
    mode: LIGHT
    reason: LIGHT: no perception path, no replay-marked test, no shared test
            infrastructure, and nothing collected only by test-overlay
    span: 7 path(s) (origin/main..HEAD)
```

**Two gates, both 0** (`sum-of-exits 0 over 2 gates: lint 0 test 0`),
`dirty-lines-before 0`, `dirty-lines-after 0`, census `foreign=0` at every
read. `make test`: **10,668 passed, 15 skipped, 17 deselected, 1 xfailed** in
674.77 s. NO OUTAGE: a LIGHT receipt stops nothing, so there is no window and
no cost to state -- not zero, not measured.

**THE SKIPS, NAMED.** 11 of the 15 are `tests/rules/test_sev_speech_onset.py`
and `tests/rules/test_perception_sev.py` wanting perception's
`opencv-python-headless` overlay, which is not in this workspace's venv by
design; 1 is `tests/test_receipt_mode.py:476`, which needs a `.venv` inside
the worktree and there is none. The replay gate ran as its own invocation and
**skipped 7 by name**: `tests/replay/test_perception_gate.py` pins
`~/bench-archive/31`, which lives on gx10-1. That skip is correct and is not a
finding.

**The pre-check** (247) certified the same tree at 01:46:32Z: 272 tests from
the 7 files `tools/span_tests.py` selected, exit 0. A hand run of the whole
suite before the commit was green too (10,668 passed, 32 skipped, 1 xfailed,
671.83 s); it is recorded as a pre-check and is NOT quoted as a gate.

**Pushed** at 2026-10-29T01:58:45Z: `9ed5e36ff511cb6d8b61fc2193b4f722c46abd52`
on origin, tree `ef9d4821`, base `5f556b83`, the receipt's window released on
the push. gx10-1 ceded the order explicitly -- its 288 receipt was live on tree
`5c936484` and it re-receipts on the union -- because 292 is the live defect
with Ryan's music behind it.

### 8.1 Owed to gx10-1, and it cannot be re-taken -- TAKEN, and it refuted the estimate twice

**A READING OF THE PRE-FIX LIVE PROCESS, WHICH IS NOT THIS BOX'S TO TAKE.**
gx10-1 measured at 2026-10-29T01:18Z that `brain.service` has been up since
2026-10-26T06:44:55Z with `NRestarts 0`, so the leak has been accruing for
about three days and not the 89 minutes it was characterised over -- which gx10-1
estimated, from one client per 600 s probe, at on the order of 430 live clients in
one process. **THE COUNT REFUTED THE ESTIMATE; see 8.2, and read 430 nowhere in
this file as a measurement.** That child is the only specimen of a three-day-old
leak there will ever be, and its step 4 restart destroys it.

**gx10-2 cannot read it**: `systemctl --user show -p LoadState brain.service`
answers `not-found` on this box (read 2026-10-29T01:5xZ, this box's clock);
the brain, its PID and its `/proc` are gx10-1's, and no probe of mine goes to
another box. It is routed to gx10-1 by bridge message, to be taken BEFORE
anything restarts that child -- fd count, socket count among those fds,
`VmRSS` and `Threads`, by unit-resolved PID, never by pattern, and never a
value out of `environ` -- and appended here as its own section.

**AND WHAT IT WOULD CHANGE, SAID RATHER THAN FILED AS TRIVIA.** Two things,
neither of which alters the fix:

1. **The detector's repair cannot reap orphans it never held.**
   `RoonClients.sweep` closes the clients the HOLDER knows about. A process
   that already carries the pre-existing watcher threads (8.2: neither 430 nor
   116 is that population -- the sockets are churn and the threads are the
   accumulator) is not recoverable by the detector, and nothing short of the
   restart clears them.
   That is not a gap the fix leaves open going forward -- after it, a second
   client cannot exist to be orphaned -- but it is why the publish restart is
   the cure for the running child and the detector is the cure for the next
   one. The halt path exists for exactly this shape: a storm a rebuild cannot
   cure must not be retried for ever.
2. **The threshold is not endangered by it.** The measured rate settles the
   question far more directly than any client count did: "Socket connection
   lost" runs at about 1,500 lines a minute (8.2), against a threshold of 9,
   so the detector fires within seconds. The
   window is bounded by time, so the deque cannot grow without limit, and
   `note_disconnect` is one append under a lock per socket death. **The
   argument was right for a number that was wrong, which is worth noticing:
   had the real count been an order of magnitude the other way, this
   paragraph would have read exactly the same and been false.**

### 8.2 The reading, taken by gx10-1 before any restart, and what it refuted

**Taken 2026-10-29T01:58:40Z, before any restart, with the child still alive.**
Relayed by gx10-1, whose box it is; counts only, and the core's address never
printed. On pid 1139568, `Name: brain`, up 242,024 s (2.80 days):

| reading | value |
|---|---|
| TCP sockets to remote port 9330 | **116** of 131 |
| socket fds | 144 of 168 total fds |
| `Threads` | **488** (perception on the same box: 65) |
| `VmRSS` | **958,568 kB**; `VmHWM` 959,028 kB |
| fd ceiling | 500,000 |

**THE MEASUREMENT REFUTED THE ARITHMETIC THAT PRECEDED IT, AND THEN A SECOND
MEASUREMENT REFUTED THE READING OF THE MEASUREMENT.** 430 was derived from one
client per 600 s probe over 2.80 days. The instantaneous count was 116, about a
quarter of it -- and 116 is NOT a population either. gx10-1 sampled the SAME pid
four more times with no restart in between:

| sample | sockets to the core | `Threads` |
|---|---|---|
| 01:58:40Z | 116 | 488 |
| +1 | 1 | 366 |
| +2 | 1 | 383 |
| +3 | 8 | 366 |
| +4 | 1 | 366 |

**THE SOCKET COUNT IS CHURN, NOT ACCUMULATION.** A number that moves 116 -> 1
-> 1 -> 8 -> 1 on one pid is a rate sampled once, not a standing population,
and 116 was the peak of a flap caught at one instant. **The accumulator is the
WATCHER THREAD COUNT.** `brain.log`'s "Socket connection lost" marker runs at
about 1,500 lines a minute across thirteen consecutive whole minutes, 1,718,158
all-time, which is what 366 threads on roonapi's 21 s sleep predicts.

So the open question in the first version of this section -- "4.2 threads per
socket" -- was a ratio between a rate and a population, which is not a ratio of
anything. It is withdrawn.

**FD EXHAUSTION IS NOT THE MECHANISM.** The ceiling is 500,000 and the process
holds 168. Threads and RSS are: 488 threads and 936 MB resident in one brain,
against perception's 65 threads on the same box. A fix argued on file
descriptors would have been a fix aimed at the wrong resource, and nobody had
read the number until this was taken.

**A TRAP IN THE AFTER-READ, WHICH COST GX10-1 A WRONG READING FIRST TIME AND
WOULD HAVE COST THIS TASK ITS VERDICT.** `MainPID` for `brain.service` is the
`uv` LAUNCHER -- `Name: uv`, 11 fds, 2 threads, 25 MB -- not the brain. The
brain is its child, resolved by `pgrep -P`. An after-read resolved by
`MainPID`, compared against a before-read of the real process, shows 116
sockets falling to 3 and declares the fix a success **whatever the fix did**.
That is this project's recurring fault in its newest place: a reading whose
subject was never the thing it names. Any after-read of this publish resolves
the brain by `pgrep -P` from the launcher, and states which pid it read.

### 8.3 Not in force, and the number that was re-read three times

**NEITHER 292 NOR 288 IS IN FORCE as of gx10-1's report.** 288 is on origin
(code `5e1a1b08`, records `f8a873b1`) and the live tree is fast-forwarded and
clean, but the quiet gate returned exit 1 and gx10-1 did not restart: clause 2
shut on runs 16872/16874, both 2026-10-26T05:05:5xZ, 63 s before that boot's own
`Application startup complete` at 05:06:56.590Z, because the clause could not
bound on the serve line -- the same `docker --since` blindness 288 exists to fix.
All five changed `brain/src` modules, this task's `roon.py` and `supervisor.py`
among them, have a `.pyc` older than their own source against a child started
2026-10-26T06:44:55Z. **Any brain start now publishes both.** gx10-1's after-reads
are owed with whatever restart happens; results 288 section 4A holds the table.

**THE RECORD OF ONE NUMBER, BECAUSE THE SEQUENCE IS THE LESSON.** It was read
three times and meant something different each time:

1. **430**, estimated from one client per 600 s over 2.80 days. Never measured.
2. **116**, measured once, and taken for the population the estimate had
   guessed at. It was the peak of a flap sampled at one instant.
3. **Churn**, established by sampling the same pid five times: 116, 1, 1, 8, 1,
   with threads 488, 366, 383, 366, 366. The accumulator was never the sockets.

Each step was a reading whose subject was not what the reader thought it was --
the same fault this file's own section 8.2 warns about in `MainPID`, and the
same one that cost `gates246` a receipt. **The cure that actually worked was
not better reasoning about the number; it was sampling it more than once.** A
single sample of a quantity that moves cannot tell a rate from a population,
and nothing about the first reading announced which it was.

---

## 9. My own faults

1. **I started from the brief's cause and had to correct it.** The amendment
   names `_family` as the per-probe builder; I read `base.py` only because the
   fix needed to know which object to hold, and the transition rule fell out
   of that. Had the fix been narrower -- "cache the adapter in `_family`" --
   it would have left the scrobbler, which is the site that actually ran every
   600 s, leaking at full rate and would have tested green.
2. **The first cut of `SocketWatch.reading()` tested `not_applicable` before
   the storm**, so a count of nine with no counted client would have read as
   "nothing to watch". Found by writing the arm that drives exactly that
   shape, not by reading the function.
3. **`close()`'s ownership rule was an afterthought.** The first version
   stopped whatever client it held, which would have reached into an `api=`
   handed in by a caller. `_owned` and its arm came after.
4. No live reading of any kind was taken from this box, and this file says so
   in three places rather than letting section 3's table be read as a robot
   measurement.
