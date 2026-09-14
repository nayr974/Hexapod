# Results 37: the thin body app, slice 1

`gx10-1`, 2026-09-14. Brief: `docs/tasks/37-thin-body-app-slice-1.md`.
Raw under `bench/37/gx10-1/`.

---

## Part B.1: the Pi read, before anything is installed

Read 2026-09-14 02:2x–02:5xZ, **strictly read-only**. The robot was never
interrupted: the app answered `{"name":"rrrobot","state":"running","error":null}`
throughout and `NRestarts=0` on the daemon, verified again at 02:57Z. 30 raw
files, 220 KB, under `bench/37/gx10-1/partB/`.

### B.1.1 "Current app" is in memory and nowhere else

`AppManager.current_app` is set at `manager.py:293-297` and cleared to `None` at
`:383`. **No name file, no path, no config entry, no symlink.** So:

* `restart-current-app` (`manager.py:385-397`) reads the name off the process
  that is *running right now*, stops it, and starts the same name. It cannot
  select anything else, and on a fresh daemon it has nothing to select — the
  route answers **400**.
* Selection is `POST /api/apps/start-app/{app_name}`, one at a time; a second
  `start_app` while one is up raises and returns 400. **To switch: stop, then
  start by name.**

**The brief's "unless the daemon's selection needs a console click" is answered:
it does not, and no Ryan step is needed for it.** The daemon API is
**unauthenticated** and reachable from gx10-1 on both addresses — verified here,
not taken from the report: `current-app-status` → **200** with no token, and
`startup-app` → `{"startup_app":null}`. The boot journal shows the switch already
being driven that way by a plain HTTP client at `10.0.0.32`:
`stop-current-app → 400`, then `start-app/rrrobot → 200`.

### B.1.2 A child app cannot have its own journal identity through stdout

Results 35 recorded that the app's output lands under
`daemon_launcher.sh[<pid>]`. **Confirmed in outcome and corrected in mechanism.**
All **95,537** unit entries this boot carry `SYSLOG_IDENTIFIER=daemon_launcher.sh`,
`_COMM=python`, `_PID=925` — **the daemon's pid**. And it is not inherited file
descriptors: `manager.py:203-208` starts the app with `stdout=PIPE, stderr=PIPE`
and `:239-263` reads it line by line and **re-emits it through the daemon's own
logger**, mapping stderr to WARNING, or ERROR when the line matches
`Error:`/`Exception:`/`Traceback`/`ERROR`.

**Consequence for Pi-side list item 8**: no child app can ever get its own
`SYSLOG_IDENTIFIER` or `_PID` this way. To be findable by `journalctl -t`, the
new package must write to `/run/systemd/journal/socket` itself — possible
without sudo (the socket is `srw-rw-rw-`, and the app's cgroup is
`0::/system.slice/reachy-mini-daemon.service`, so direct writes still answer
`journalctl -u`), but **neither `systemd` nor `cysystemd` is importable in
apps_venv**, so it is a hand-rolled datagram or nothing.

### B.1.3 The way back's weak point is on gx10-1, not on the Pi

The live `.env` is `/venvs/apps_venv/lib/python3.12/.env`, 12,934 bytes, sha256
`63cd6722…`, 40 active keys. Both recorded values still stand:
`FACE_WIDE_SERVICE_URL` on the brain's feed (line 105) and
`ASD_BINDER_ENABLED=false` (line 194); the token is 43 characters, the
console-token shape, not the old 48.

Three `.env.bak-*` files sit beside it on the Pi, and the oldest is
byte-identical to `body/env/history/20260907T211956Z-deploy.env`. **But the
newest file in that history on gx10-1 is `20260912T230141Z-pull.env` at 12,919
bytes — gx10-1 holds no copy of the live 12,934-byte file.** The only copies of
the current `.env` are on the Pi's SD card, whose journal is volatile and whose
disk is 91 % full. **`make robot-pull-env` is step 0 of Part B.2**, and the read
deliberately did not run it, because it writes to the repo and this was a read.

A second thing the read found in passing: the `.env`'s location is **an accident
of install depth**, not a configured path — `config.py:15-16` takes
`Path(__file__).parent.parent.parent`, which lands on
`/venvs/apps_venv/lib/python3.12` only because of where the package is installed.
**Any package installed into the same venv that copies this idiom loads the same
file.**

### B.1.4 There is no SDK pin, and the daemon re-pins it every boot

`reachy_mini 1.10.0` in both venvs; `rrrobot 0.2.566`; Python 3.12.12; the two
venvs symlink one interpreter. `find /venvs -name '*.lock' -o -name
'requirements*.txt' -o -name 'uv.lock'` returns **only uv's venv mutexes** — no
lockfile, no requirements file anywhere in `/venvs`, and `rrrobot`'s metadata
asks only for `reachy_mini>=1.7.0`.

What sets the version is `startup_check.check_and_sync_apps_venv_sdk()`, which
compares the daemon's own SDK against apps_venv's **and reinstalls apps_venv's to
match**, every boot. **So Ryan's option-1 experiment — pinning back to 1.8.4, the
camera-wedge correlate — cannot be done in apps_venv alone**: the daemon would
re-sync it forward on the next boot unless the daemon venv is pinned too.

### B.1.5 The measured constraints B.2 has to live inside

* **Running is strictly exclusive.** The daemon enforces one app at a time.
  Installation beside the old app is fine; **running beside it is not possible**,
  so Part C.1's "the shell's boot time, memory and CPU beside the old app's"
  cannot mean concurrently. That is a decision the brief has to make, not a
  measurement.
* **Disk: 14 G total, 12 G used, 1.3 G free, 91 %** — verified here — with
  apps_venv already **1.9 G** across 139 distributions. A second package goes in
  `--no-deps` or not at all.
* **An app that exits is not restarted.** `monitor_process` sets `DONE`/`ERROR`,
  logs, releases the robot lock, and stops. The unit's `Restart=on-failure`
  covers the **daemon**, not the app. So 6.6's measured fault — the old app
  exiting two minutes in with no gateway — leaves the robot appless until someone
  POSTs.
* **The Pi boots with a wrong clock and steps it hours later.** `RTC time: n/a`;
  the boot journal starts 12:16:14 BST and timesyncd logged **a +5 h 21 m step**
  at 17:37:22, after the daemon had been running five minutes by its own
  reckoning. **The shell's `frame_ts` and uptime must come from
  `CLOCK_MONOTONIC` with a separate "wall clock synced" flag**, or the first
  frames after every power cut carry timestamps hours in the past and the brain
  believes them.
* **Port 8765 is free the moment the old app stops** — the shell can take it and
  perception's poll URL need not change. And `/camera/latest.jpg` carries **no
  timestamp header today**: `Server`, `Date`, `Content-Type`, `Content-Length`,
  `Cache-Control`, `ETag`, and nothing else. Item 5's header does not exist yet.

### B.1.6 The one thing only Ryan can do, and exactly why

**Making the robot start any app automatically after a reboot.**
`PUT /api/apps/startup-app` is an unauthenticated call anyone could make — but
the unit runs `--no-wake-up-on-start`, so the startup app fires only from the
first **wake-up hook** or the **antenna-touch** watcher. Both are physical.
Nothing over the network wakes the robot into that path. Closing Pi-side item 12
therefore needs either his hand on an antenna after each boot, or a change to how
the daemon is launched — a sudo-level unit edit, and his.

**And the read's own recommendation, which I take**: B.2 should leave
`startup_app` at `null`, and record that in the way back. Setting it would fix
the appless-after-power-cut hole, but it would also make a reboot *during the
measurement window* come back on the **new** app rather than the old one — which
fails unsafe. Left null, a power cut mid-slice fails safe to **no** app.

### B.1.7 The way back, recorded before anything is installed

Written as a numbered procedure in `bench/37/gx10-1/partB/`, with a check after
every step and the two traps on the card: an app that exits **cleanly** becomes
`DONE`, so `restart-current-app` answers 400 for ever and only
`start-app/rrrobot` recovers it; and `--force-reinstall --no-deps` is deliberate,
because dropping `--no-deps` on a 91 %-full disk is how a half-installed venv
happens.

**"It worked" is four things, not one**: the status route says `running`; a
`rrrobot.main` process exists whose parent is the daemon; `/camera/latest.jpg`
answers 200 with a JPEG; and the `camera_pipeline` sink lines are in the journal
— whose **absence** is the fault signature results 34 recorded, and which nothing
else in the app's log will tell you.

### B.1.8 Step 0 done: gx10-1 now holds the bytes the robot is running

`make robot-pull-env`, 2026-09-14T03:02:50Z — read-only on the Pi by its own
contract (*"Nothing is written to the Pi by this tool"*), dry-run first.

    body/env/robot.env                            12,934 bytes
    body/env/history/20260914T030250Z-pull.env    12,934 bytes
    sha256  63cd6722486a217c2af74abd7f49137f981a9aa92ad05af00b8ac26537232f31

**That digest is the one the Pi read recorded from the live file**, so the gap
in B.1.3 is closed: the way back no longer depends on the Pi's SD card. The
previous newest entry was `20260912T230141Z-pull.env` at 12,919 bytes — the
15-byte difference was the ASD edit of 2026-09-13 02:49Z, and it had never been
pulled. Both files are gitignored (they carry tokens) and are on the box, not in
the repo.

**Nothing reached the robot.** Verified after the pull: the Pi's `.env` is
unchanged at 12,934 bytes, mtime **2026-09-13T03:49:40Z**, same digest; the app
still answers `{"name":"rrrobot","state":"running"}`. The tool's closing line —
*"`make robot-deploy` will now run"* — is a **next-step hint in its own output,
not an action**; `robot-pull-env` and `robot-deploy` are separate targets and
only the first was invoked. Recorded because the sentence reads like a statement
of fact and is not one.
