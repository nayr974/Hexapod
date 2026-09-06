# Task 15: the head link, direct

Ryan has connected the Reachy to the GX10 directly: a USB Ethernet adapter
on the Reachy's USB-C host port, cabled to the GX10's Ethernet port, which
no longer carries the LAN. This is the head link `REWRITE-PLAN.md` 3.2 and
decision 4 name as the primary path, wired and deterministic, and the
measurement Phase 1 deferred for lack of hardware. This task brings the
link up, measures it against the Wi-Fi path, moves the robot's sockets
onto it, and takes the first measurements of the camera path over it.

Two consequences to handle first. The GX10's `10.0.0.42` is gone with the
LAN cable, so the robot's `REACHYD_URL` and `CORTEX_WS_URL`, which point
there, are dead, and the brain's bind list names an address that no longer
exists. The GX10 now reaches the LAN only over Wi-Fi at `10.0.0.44`, and
the robot reaches the GX10 either over the LAN via Wi-Fi or over the new
link. Parts A to D restore the robot's connection on the better path
before anything else; Part E is the camera and is bounded.

Runs alongside task 14's Part F, which needs the robot connected; do Parts
A to D of this task before that hour, and Part E after it. No sudo. If an
address has to be configured by hand on either end, record the exact
command needed and ask Ryan; link-local addresses, if both ends assigned
them, are enough for everything here.

Results go to `docs/results/15-head-link-direct.md`. Logs and measurements
under `bench/15/`.

## Part A: bring the link up and describe it

1. On the GX10: `enP7s7` carrier, negotiated speed and duplex from
   `ethtool`, the address NetworkManager gave it (link-local `169.254/16`
   expected with no DHCP), and whether the connection profile is the LAN
   one it had (if the profile still expects DHCP from the LAN, note that
   the interface may cycle; record `nmcli dev show enP7s7`).
2. On the robot, over SSH on the Wi-Fi path (`pollen@10.0.0.43`, the GX10's
   own key): the USB Ethernet adapter's interface name, driver, negotiated
   speed, address, and how it was brought up (the daemon, the OS, or
   nothing). Read-only; if it has no address, record the command that
   would give it one and stop for Ryan.
3. Confirm the two ends see each other: `ip neigh`, ARP, a first ping.
   Record both addresses and the subnet in `bench/15/link.md`; every later
   brief that names the head link reads this file.

## Part B: latency and loss, the link against Wi-Fi

From the robot's side, since that is where the gaze loop's round trip is
felt: `ping` at 1 Hz for 120 s, and at 10 Hz for 30 s, over the direct
link and over Wi-Fi to `10.0.0.44`, p50, p95, max, loss. TCP connect and
HTTP round trip to the brain's health endpoint over each. State in one
sentence how the link compares to the Wi-Fi numbers task 07 and 09
recorded (3 ms wired LAN, 88 ms Wi-Fi from the robot).

## Part C: throughput

No `iperf3` exists on either end. The brain serves a 10 MB static file
under `/console/` for the test, and the robot's app serves camera frames;
measure a 10 MB transfer each way over the link and over Wi-Fi, three
times each, MB/s, and remove the test file afterwards. This is the head
link number `REWRITE-PLAN.md` 3.2 budgets H.264 and MJPEG against; say
which rows of its table the link clears.

## Part D: the robot's sockets on the link

0. First, before Parts A to C, Ryan's interim: point the robot at the
   Wi-Fi address now. Drop `10.0.0.42` from `BRAIN_HOST`, keep loopback
   and `10.0.0.44`, restart the brain, deploy the robot with both URLs on
   `10.0.0.44`, verify both sockets. That restores the robot for task 14's
   Part F while the link is validated. The switch to the link below
   happens only once Parts A to C show it is up and better.
1. Add the GX10's link address to `BRAIN_HOST`, restart the brain (it
   warms), and verify `/health` on the link address from the robot.
2. `make robot-pull-env`, then `make robot-deploy` with `REACHYD_URL` and
   `CORTEX_WS_URL` overrides pointing at the link address; app restart is
   routine. Verify both sockets from the brain's log and the robot's
   journal, with the token.
3. Ten harness turns as task 13's addendum ran them, on the link; report
   the table against the addendum's as-it-will-run arm. If Ryan is at the
   robot, ten spoken turns.
4. Record the failure mode: what the robot does if the link drops (unplug
   is Ryan's step; if he is present, one unplug and replug with the app's
   reconnect timing from its journal).

## Part E: the camera over the link, bounded to 90 minutes

`REWRITE-PLAN.md` 3.2 wants two numbers: encode plus decode latency for
the gaze loop (budget 100 to 150 ms round trip) and whether adding an
H.264 branch wedges the shared camera pipeline. Scope before touching:

1. Read, over SSH, read-only, how the Reachy's daemon serves the camera
   today (the SDK's pipeline, the JPEG route the Pi app's debug API uses,
   whether any RTP or H.264 output exists) and what RRRobot's camera path
   on the Pi does (`robot/src/rrrobot/_camera_override.py` and the debug
   API). Record what can be measured without patching the daemon and what
   would need a patch or Ryan.
2. Measure what needs no patch: JPEG frames pulled over the link at 5, 10
   and 15 fps for 60 s each, per-frame latency from capture timestamp if
   the frame carries one, else request round trip, frame size, CPU on the
   CM4 during the pull (`top` over SSH), and whether the app's own camera
   consumers stayed healthy.
3. If the daemon exposes an H.264 or RTP path with no patch, one 60 s
   session at 720p 15 fps decoded on the GX10 with NVDEC through GStreamer
   or PyAV, decode latency per frame, and the CM4 CPU while encoding. If it
   does not, record exactly what a tee branch would need and stop; that is
   Phase 5's body app work, and this task does not patch the daemon.

## Acceptance

- `bench/15/link.md` names both ends, addresses, speed and how they came
  up.
- Part B's table, both paths, from the robot's side.
- Part C's transfers both ways, both paths.
- Part D: the robot connected on the link with the token, the ten-turn
  table, and the drop behaviour recorded or marked as needing Ryan.
- Part E: the scoping record and the no-patch measurements; the H.264
  number or the exact list of what it needs.
- `REWRITE-PLAN.md` 3.2's table annotated in the results with the
  measured rows.

## Ryan's parts

- Be reachable for an address on either end if link-local did not happen.
- If present: ten spoken turns on the link, and one unplug and replug.

## Out of scope

Patching Pollen's daemon, body protocol v2, perception, the Pi Zero AP,
and any engine or model change. If something blocks a step, record it and
continue.
