# The Pi's Reachy Mini daemon: the wedge, its recovery, and its open API

**This file is not like the others in `docs/rules/`.** Every other document here
extracts rules from `~/Repos/RRRobot` — code this project owns, is replacing, and can
change. This one extracts from **`reachy_mini` 1.10.0 on the robot's Pi**: code we do
not own, cannot change, and cannot test against. It exists because two of its
behaviours have already cost this project real time — one deadlock that needed Ryan's
`sudo` and one unauthenticated API that nothing can bind — and because both outlive the
old app. `body-motion.md` and `body-camera.md` document an app being retired. **Nothing
here is retired by the rewrite.** Every app this robot ever runs stands on it.

## Provenance

Read **read-only over ssh** (`ssh pollen@10.0.0.43`) on **2026-09-17 between
09:00Z and 09:04Z** (the Pi runs **BST, UTC+1**, so its own clock read
`10:00–10:04 +0100`; every Pi stamp below is converted to Z or carries its offset).
Nothing on the Pi was written, no app was started or stopped, and no `sudo` was run.

| | |
|---|---|
| package | `reachy_mini` **1.10.0**, `/venvs/mini_daemon/lib/python3.12/site-packages/` |
| host | `reachy-mini`, Linux `6.12.62+rpt-rpi-v8` aarch64 (Debian `1:6.12.62-1+rpt1`) |
| unit | `reachy-mini-daemon.service` ("Reachy Mini AP Launcher Service"), `User=pollen`, `Restart=on-failure` |
| ExecStart | overridden by `/etc/systemd/system/reachy-mini-daemon.service.d/override.conf` (dated 2026-05-19) to `/opt/reachy_overrides/daemon_launcher.sh` → `python -u /opt/reachy_overrides/daemon_main.py --wireless-version --no-wake-up-on-start --no-media` |
| process | pid **2298875**, started **2026-09-15 20:10:27 +0100 = 19:10:27Z** |
| API | `0.0.0.0:8000`, `ss -ltn` on the Pi |

**PATHS BELOW ARE PI PATHS, NOT REPO PATHS.** `manager.py` means
`/venvs/mini_daemon/lib/python3.12/site-packages/reachy_mini/apps/manager.py`
(21,560 B, sha256 `c4df2595…18876`); `abstract.py` and `robot/backend.py` are under
`…/reachy_mini/daemon/backend/` (sha256 `6feaa7e3…b55c9f` and `16d3dae8…bcdd57`);
`apps.py` is `…/reachy_mini/daemon/app/routers/apps.py` (sha256 `8bf14c9c…c4c91d2`).
Line numbers are from the files as read on that date.

**The running daemon is the one Ryan restarted out of the wedge.** Its start time,
19:10:27Z on 2026-09-15, is the `sudo` restart of results 39 F.1 — the same minute as
that section's 19:10:46.071Z reading. This file's subject is not hypothetical and its
recovery has been used once.

---

## 1. The `STOPPING` wedge: an app stop that succeeds and then deadlocks the manager

### 1.1 The block, as it runs

`AppManager.stop_current_app` (`manager.py:301`) does five things in order, and the
order is the whole fault:

    301  async def stop_current_app(self, timeout: float | None = 20.0) -> None:
    305      # refuses if state is DONE or STOPPING -> "No app is currently running"
    311      self.current_app.status.state = AppState.STOPPING
    323      os.kill(process.pid, signal.SIGINT)
    329      await asyncio.wait_for(process.wait(), timeout=timeout)   # 20 s
    331      except asyncio.TimeoutError:
    336          self._kill_process_tree(process.pid); process.kill()
    342      self.current_app.monitor_task.cancel()                    # releases the lock
    348      # ---- return to zero ----------------------------------------------
    351      _, _, dist_to_sleep = distance_between_poses(
    352          backend.get_current_head_pose(), backend.SLEEP_HEAD_POSE)
    354      if dist_to_sleep <= SLEEP_POSE_MAGIC_DISTANCE:     # 10.0 magic-mm, :26
    356          backend.set_motor_control_mode(MotorControlMode.Disabled)
    357      else:
    362          backend.enable_motors()                        # NOT in a try
    364          try:
    373              await backend.goto_target(head=INIT_HEAD_POSE, ..., duration=1.0)
    378          except Exception as e:                         # only this is guarded
    383      self.current_app = None                            # the LAST line

**`self.current_app = None` is line 383 and the return-to-zero block is lines 348–381.**
Anything that raises out of that block leaves `current_app` set with
`status.state == STOPPING`, for ever, on a robot whose app is already gone.

### 1.2 Why no API call recovers it

| call | answer, in the wedged state | source |
|---|---|---|
| `POST /api/apps/stop-current-app` | **400** `"No app is currently running"` | `manager.py:305-307` (STOPPING is one of the two refused states), `apps.py:167-176` |
| `POST /api/apps/start-app/<any>` | **400** `"An app is already running"` | `manager.py:144`; `is_app_running()` at `:99-106` counts **STOPPING** as running |
| `POST /api/apps/restart-current-app` | **400**, same reason via `is_app_running()` | `manager.py:385-390` |
| `POST /api/daemon/restart` | 200, and **does not fix it** | it restarts the *backend* in-process; the apps manager's `current_app` is untouched |

**The two messages are false in opposite directions and there is no third call.** The
daemon's own `daemon.stop()` docstring already knew: *"If restart-in-place is ever
added, force-release the `LOCAL_APP` state here before restart."* Restart-in-place was
added; the force-release was not (results 39 F.1).

### 1.3 The one exception that will do it, and it is a `RuntimeError`

The 2026-09-15 stop returned **HTTP 400** with
`{"detail":"Motor communication error! Check connections and power supply."}`. That is
not the route rejecting the request — it is `apps.py`'s `except RuntimeError` catching
a **motor-bus error raised out of the return-to-zero block** and rendering it in the
shape of an ordinary rejection. **A 400 from `stop-current-app` is therefore ambiguous
by construction**: it is either "there was nothing to stop" or "the app stopped and the
daemon then broke". Read the body, and then read `current-app-status`.

`enable_motors()` (`robot/backend.py:352`) is four bus writes —
`set_stewart_platform_position`, `set_body_rotation`, `set_antennas_positions`,
`enable_torque` — and it sits at `manager.py:362`, **outside** the `try` that starts at
`:364`. The `goto_target` under it is guarded and warns (`:378-381`); the four writes
above it are not.

---

## 2. The symptom, precisely enough to tell it from a slow stop

A stop that is merely slow and a stop that has wedged look identical for the first
twenty seconds. **All five of these hold for the wedge and not for a slow stop:**

1. **`GET /api/apps/current-app-status` reports `"state":"stopping"` for longer than
   about 21 s and never changes again.** The daemon's own budget is the 20 s of
   `asyncio.wait_for` at `manager.py:329`, after which it SIGKILLs the process tree;
   the return-to-zero adds at most the 1.0 s `goto_target` at `:373`. Nothing in this
   path can legitimately sit in `stopping` past that.
2. **The robot app lock is `free`**: `GET /api/daemon/robot-app-lock-status` →
   `{"state":"free","holder_name":null}`. This is the discriminator that costs
   nothing. `monitor_process`'s `finally` releases the lock whenever the subprocess
   exits, *"no matter how: clean exit, crash, SIGKILL, OOM, or cancellation"*
   (`manager.py:284-289`), and `stop_current_app:342` cancels that task
   before the return-to-zero block runs. **So the lock is already free while the status
   still says `stopping`.** A genuinely slow stop still holds `local_app`.
3. **The app process is gone.** `ps` on the Pi shows no app process, and the app's own
   port refuses connections (the shell's `:8765`; the old app's `camera/latest.jpg`
   answered `000` on 2026-09-15).
4. **A second stop and a start both answer 400, and their messages contradict each
   other** ("No app is currently running" / "An app is already running"). That pair is
   the fingerprint; neither message alone is.
5. **The journal shows the stop finishing and the zero block not.**
   `journalctl -u reachy-mini-daemon` carries `Stopping app <name>` and then either
   `App stopped successfully` or `App did not stop within timeout, forcing
   termination`, and then **no** `Returning robot to zero position` completing.

**What is NOT the symptom**: a 400 from the stop on its own (§1.3), and a
`stopping` under 20 s (that is the daemon working).

## 3. The recovery, which is `sudo` and therefore Ryan's

**The only fix is a restart of the daemon *process*.** Nothing in the daemon's API
clears it and nothing this project runs can.

    sudo systemctl restart reachy-mini-daemon.service

Run on the Pi (`ssh pollen@10.0.0.43`). What it costs, so nobody runs it casually:

* **It takes the robot's camera, motors and audio down with it** — the daemon owns the
  serial bus (`daemon.py:871` is the only caller of `find_serial_port`) and the SDK
  websocket every app speaks. Any app still running dies with the cgroup.
* **The app does not reliably come back by itself.** `startup-app` is set (`body`,
  read 2026-09-17T09:03:39Z), but the startup app is armed to an **antenna touch on an
  idle robot** (`startup_app.py:173-174`, `:220-229`), not to a daemon restart. Start
  it by hand and confirm, never assume:

      curl -s -X POST http://192.168.88.2:8000/api/apps/start-app/body
      curl -s       http://192.168.88.2:8000/api/apps/current-app-status

* **The backend comes back limp.** After the 2026-09-15 restart `/api/daemon/status`
  read `motor_control_mode: disabled` at 19:10:46.071Z (results 39 F.1), and Ryan's
  next observation was that the robot did not leave its rest position. That is the
  daemon's state after a restart, not a fault in the app that starts next.

## 4. Can the app avoid it? One lever, and it is not the one the samples suggest

**The short answer: no, not in general. The app cannot guard the daemon's code, and the
one thing it can change costs more than it saves.**

### 4.1 The two samples prove nothing about the two apps

The record holds **one stop of the old app that wedged** (2026-09-15 18:07:42Z, results
39 F.1) and **one stop of each app that did not** (2026-09-17 07:38:58Z and 07:37:46Z,
results 40). **That is one sample each and it must not be read as a property of either
app.** The daemon's own reading of the same event agrees: minutes after the wedge
`/api/daemon/status` was clean — backend ready, control loop 49.68 Hz, `nb_error: 0`,
`error: null` — so the bus glitched transiently and the exception landed on the one
line in that block with no `except` around it.

**And the mechanism says the app was not involved at all.** On the wireless robot the
**daemon** owns the serial bus; an app reaches the motors only through the daemon's
SDK websocket, and `find_serial_port` has exactly one caller in the daemon
(`daemon.py:871`) and none in any app path. By the time `stop_current_app:348` runs,
**the app process is already dead** (`:329` or `:336`) and its monitor task cancelled
(`:342`). The bus traffic that can glitch is the daemon's own, issued after the app no
longer exists. **Nothing an app does at exit is in that window.**

### 4.2 The one lever: the sleep-pose branch, and the arithmetic that closes it

`manager.py:354` is the only fork an app can steer. If the head is within
`SLEEP_POSE_MAGIC_DISTANCE = 10.0` magic-mm of `backend.SLEEP_HEAD_POSE` when the app
dies, the daemon takes the limp branch — `set_motor_control_mode(Disabled)`, which is
**one** bus write and is a no-op entirely when the mode is already `Disabled`
(`robot/backend.py:614-615`). Otherwise it takes `enable_motors()` + a 1 s interpolated
`goto_target`: four unguarded bus writes and roughly fifty more at the control loop's
~50 Hz.

**The shell cannot reach that branch, and the arithmetic is not close.** The shell's
teardown parks the head with `ParkVoice` (`body/src/body/motion/voices.py:1573-1577`,
a repo path), which pulls every channel to **zero** —
the neutral pose, `INIT_HEAD_POSE = np.eye(4)` (`reachy_mini/reachy_mini.py:54`).
Against `SLEEP_HEAD_POSE` (`abstract.py:1214`) that is:

| | |
|---|---|
| translation | 48.76 mm |
| rotation | 24.36° |
| the daemon's "unhinged" sum (`interpolation.py:200-202`, 1° ≈ 1 mm) | **73.12 magic-mm** |
| the threshold | **10.0** |

Computed here from the two constants as read on the Pi, with the daemon's own formula
re-implemented — **not** run against the daemon. It is 7.3× outside the radius, so no
rounding or calibration residual brings it inside.

**The lever would cost the robot's posture.** Reaching the limp branch means every app
exit leaves the robot slumped in the sleep pose and detorqued, instead of standing at
neutral — and the known-state-on-start rule (results 38 F.28) exists because the next
app inherits whatever the last one left. Trading a standing robot for a *reduced*
chance of a daemon bug is the wrong trade, and it is a reduction and not a fix:
`set_motor_control_mode` at `:356` is **also** outside any `try`.

### 4.3 What the app can do, and it is all the shell does

**Stop inside the daemon's budget.** A SIGKILL at `:336` is the daemon doing the app's
job, and it is the path that produced the ERROR-held app of task 38 window 5. The
shell's `TEARDOWN_BUDGET_S` is **10.0 s**, half the daemon's 20, and that is the whole
of the app's contribution. **A shell that cannot stop inside the daemon's budget is a
bug in the shell** — already the rule in `CLAUDE.md`; this file is why.

---

## 5. The daemon's app API is unauthenticated on every interface

Read 2026-09-17T09:01Z. The daemon listens on **`0.0.0.0:8000`** and there is no token,
no bearer and no allow-list on any route: `POST /api/apps/stop-current-app`,
`start-app/<name>`, `restart-current-app` and `PUT /api/apps/startup-app` are open to
anything that can reach either of the Pi's addresses (`192.168.88.2` on the head link
`eth1`, `10.0.0.43` on `wlan0`). **This cannot be fixed from the app side and it cannot
be fixed from this repo**: the bind address is the daemon's, the daemon is
Pollen's, and the only lever is a packet filter, which is `sudo` on the Pi and
therefore Ryan's.

**The Pi's filter stack, checked rather than assumed** (2026-09-17T09:00Z, no `sudo`):
`nftables` **1.1.3-1** is installed with `/usr/sbin/nft` present; **there is no
`iptables` binary at all** (`/usr/sbin/iptables` and `/sbin/iptables` both absent);
`nftables.service` is **disabled**; `/etc/nftables.conf` is the stock Debian skeleton —
`flush ruleset` and three empty `inet filter` chains with no policy statement, so
accept. The `ip_tables`/`x_tables` legacy modules are loaded with a zero refcount and
`nf_tables` is not loaded, which is consistent with **no ruleset in force**; that last
step is an inference, because `nft list ruleset` needs root.

**The rule is written out in `docs/results/40-thin-body-app-slice-4.md` Part C.3, with
its way back and the address it must not lock out.** It is not reproduced here because
it has a live caveat that belongs beside its measurement: **Ryan's "Reachy Mini
Control" desktop app reaches the daemon over the LAN from `10.0.0.32`**, proved from
the daemon's own access log, so the brief's "loopback and the head link" would take his
only app-and-volume control away.
