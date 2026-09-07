# Task 15: the head link, direct

Brief: `docs/tasks/15-head-link-direct.md`. Ryan cabled a USB Ethernet adapter
on the Reachy's USB-C host port straight to the GX10's Ethernet port, which no
longer carries the LAN. The brief asks this session to bring that link up,
describe it, measure latency and loss and throughput against the Wi-Fi path,
then move the robot's sockets onto it and measure the camera over it.

**Written by two sessions.** The first (2026-09-07 00:00Z–00:25Z) did Part A,
Part B and Part C, and Part D step 0, and explicitly held D.1–D.4 back because
Part A found the link had no address that stayed. Task 14's Part F was running
ten-turn arms on the robot over Wi-Fi throughout that hour; every transfer there
was gated on that session not being mid-arm, and the gate results are in the
logs. **The second session (2026-09-07 01:55Z–02:25Z) did Part D steps 1 to 4**,
after Ryan authorised the two `nmcli` commands Part A.4 asked for and both ends
took static IPv4 (`bench/15/partD/00-gx10-link-address.txt`). Part E is still
not done.

## Header: request, versions, times

| | |
|---|---|
| worked | 2026-09-07 **00:00Z to 00:25Z**, on `gx10-1`, alongside the other session's task 14 Part F arms |
| repo HEAD | `9715968` "Task 15 Part D step 0: brain rebound to loopback and Wi-Fi, robot on 10.0.0.44" |
| GX10 | DGX OS / Ubuntu 24.04.4 LTS aarch64, kernel `6.17.0-1032-nvidia`, NVIDIA GB10 |
| robot | `reachy-mini`, Raspberry Pi CM4, Debian, kernel `6.12.62+rpt-rpi-v8`, clock UTC+1 |
| NetworkManager | 1.46.0 on the GX10 (`MainPID=1702`, active since 2026-09-06 05:51:50Z); NetworkManager on the Pi too (`MainPID=746`), no systemd-networkd, no DHCP client |
| `ping` | iputils 20240117 on the GX10, iputils 20240905 on the Pi |
| `curl` | 8.5.0 on the GX10, 8.14.1 on the Pi |
| python | 3.12.14 under `uv` on the GX10, 3.13.5 system on the Pi |
| `ethtool` | present on the GX10, **absent on the Pi** |
| brain | `brain.service` (user unit); at the start of this task `MainPID=1429060`, restarted by the other session at 00:09:59Z to `MainPID=1435702`; `BRAIN_HOST=127.0.0.1,10.0.0.44`, port 18792 |
| raw output | `bench/15/link.md`, `bench/15/partA/`, `bench/15/partB/`, `bench/15/partC/`, `bench/15/scripts/`, `bench/15/step0/` |

Every command that produced a number is in the file named beside it. Nothing
was changed on either end: no `nmcli connection add/modify/up`, no `sudo`, no
brain restart, no robot deploy, no `.env` edit.

### Header for the Part D.1–D.4 session

| | |
|---|---|
| worked | 2026-09-07 **01:55Z to 02:35Z**, on `gx10-1` — **not alone on the box**, see the row below |
| repo HEAD at the start | `f287ace` "Task 14 Part F: …" — **but the tree was not clean and this box was not free.** A second Claude session (pid 43442) was working here throughout and committed `ebe3a11` "Task 14 review fixes" at 02:18:20Z, inside the second ten-turn arm; see D.3.0 and `bench/15/partD/11-d3-concurrent-session.txt` |
| the head link | **static IPv4 on both ends**, set by the planning session on Ryan's authorisation at 00:34:20Z: GX10 `enP7s7` **192.168.88.1/24** on `Wired connection 3` (`ipv4.method manual`, `never-default yes`, `ipv6.method link-local`), robot `eth1` **192.168.88.2/24**. `ping -c 5` 1.90 ms mean at the time it was set; 1.67 ms mean and 0 % loss over 20 packets after the ten-turn arms |
| brain | `brain.service` (user unit); `MainPID=1481302` at the start, **restarted once** at 01:55:49.881Z to `MainPID=1802041`, `NRestarts=0` after. `BRAIN_HOST` `127.0.0.1,10.0.0.44` → **`127.0.0.1,10.0.0.44,192.168.88.1`**. `LOOP=1 YIELD=1`, on before and after |
| robot | `rrrobot` **0.2.564 → 0.2.565** (the deploy tool's own patch bump); `RRRobot` source at **`487a4db`** on `hexapod/tts-driven`, read-only apart from that bump |
| `uv` | 0.12.9 (aarch64), python 3.12.14 |
| `websockets` on the Pi | **15.0.1** (`ping_interval=20 s`, `ping_timeout=20 s`, `open_timeout=10 s`) |
| ssh to the robot | `pollen@10.0.0.43` over Wi-Fi throughout — the link carries the app's sockets, never the deploy or the journal pull |
| raw output | `bench/15/partD/` (`00`–`12`, `run_turns.sh`, `compare.py`, `turns/`, `turns-perturbed/`); final state in `12-final-state.txt` |

The mind loop was **on for all of Part D** and stayed on: `/health.mind.enabled
true` before and after every step, `mind_appraise` and `mind_residents:intents`
held by the pacing hold throughout, and ten of the robot's own ambient turns ran
inside the two ten-turn windows. Part F's straddle finding is therefore live in
every D.3 number.

## Part A: bring the link up and describe it

Full record: **`bench/15/link.md`** — that is the file every later brief reads.
Summary here.

### A.1 The GX10 end, `enP7s7`

Carrier is up and the link negotiated **1000 Mb/s full duplex**, auto-negotiation
on, MDI-X on, twisted pair (`bench/15/partA/01-gx10-enP7s7.txt`). The port
itself supports up to 10GbE; the link partner advertises 10/100/1000baseT, so
1000 is the ceiling the adapter offers. Driver `r8127` 11.014.00-NAPI at
`0007:01:00.0`, MAC `30:c5:99:3f:6a:d5`, MTU 1500.

`ethtool enP7s7` prints `netlink error: Operation not permitted` **and then
answers anyway** through the ioctl path — the refusal is recorded, but no field
was actually withheld. `ethtool -i`, `-k` and `-S` all answered without sudo.
`nmcli general logging` is at INFO across all domains, and
`journalctl -b -u NetworkManager` was readable without sudo.

The address is **`fe80::828c:65d4:93c6:ad3a/64` scope link, IPv6 link-local
only**. No IPv4 at all — not a DHCP lease, not a `169.254/16` fallback.

NetworkManager holds it with the auto-generated profile **`Wired connection 3`**
(`ca5b37b7-…`), which is the LAN profile it had: `ipv4.method auto`,
`ipv4.link-local 0 (default)`, `ipv6.method auto`, both `may-fail yes`. There is
no DHCP server on the cable, so **it cycles**, and the brief's warning about
cycling turned out to be the headline finding — see A.4.

### A.2 The robot end, `eth1`

The adapter is an **ASIX AX88179 Gigabit Ethernet** (`0b95:1790`), bound by the
**`cdc_ncm`** driver — the adapter is in CDC-NCM mode, not the `ax88179_178a`
vendor mode. `carrier 1`, `speed 1000`, MTU 1500. `duplex` reads `half` in
sysfs, which is `cdc_ncm` filling in a field it does not know; the GX10 end
negotiated full duplex and that is what the wire did.

`ethtool` **is not installed on the Pi** (`bash: ethtool: command not found`),
so speed and duplex came from sysfs (`bench/15/partA/04-robot-eth1.txt`).

The USB topology matters more than the PHY rate
(`bench/15/partA/12-robot-usb.txt`):

```
/:  Bus 001.Port 001: root_hub, xhci-hcd/1p, 480M
    |__ Port 001: Hub (Terminus 1a40:0101), 480M
        |__ Port 001: Reachy Mini Audio (38fb:1001) - 3 isochronous audio ifaces
        |__ Port 002: Hub (Huasheng 214b:7260), 480M
            |__ Port 001: cdc_ncm  <- the AX88179, 480M
            |__ Port 002: Google 18d1:9302 on usbfs
            |__ Port 003: Reachy Mini Eyes (2e8a:10fc), 12M
```

A gigabit adapter on a **USB 2.0 High-Speed 480 Mb/s** bus, behind two cascaded
hubs, **sharing that bus with the Reachy's audio device**, whose isochronous
interfaces reserve bandwidth. `REWRITE-PLAN.md` 3.2's "~250 to 300 Mbps real"
for a USB 2 gigabit adapter is the right order of magnitude and Part C measures
what this particular chain actually delivers.

How it came up: **NetworkManager and nothing else.** `systemd-networkd` is not
running (`networkctl` cannot reach `/run/systemd/netif`), there is no `dhcpcd`
or `dhclient` process, and the Reachy daemon does not touch it. The profile is
`Wired connection 2` (`45fec1a0-…`), byte for byte the same auto-generated DHCP
profile as the GX10's. Address: `fe80::cc0:6cb1:816e:f2e5/64`, IPv6 link-local
only, same as the other end.

### A.3 Do the two ends see each other

Yes, whenever the addresses exist (`bench/15/partA/06`, `07`):

| direction | command | result |
|---|---|---|
| GX10 → robot | `ping -c 5 -W 2 fe80::cc0:6cb1:816e:f2e5%enP7s7` | 5/5, min/avg/max/mdev **1.533/2.104/3.186/0.591 ms** |
| robot → GX10 | `ping -c 5 -W 2 fe80::828c:65d4:93c6:ad3a%eth1` | 5/5, min/avg/max/mdev **1.504/1.677/2.176/0.251 ms** |

Neighbour discovery resolves both ways to the right MACs
(`fe80::cc0:6cb1:816e:f2e5 lladdr 9c:69:d3:4c:cc:c1 REACHABLE` on the GX10,
`fe80::828c:65d4:93c6:ad3a lladdr 30:c5:99:3f:6a:d5 REACHABLE` on the robot).
There is no ARP because there is no IPv4. Neither end has a route over the link
beyond `fe80::/64 dev <if> proto kernel metric 1024`; the robot's default route
is still `10.0.0.1 dev wlan0`, which is correct.

### A.4 What is blocked, and why it matters more than the numbers

**The link has no address that stays.** Both ends run `ipv4.method auto` against
a cable with no DHCP server. NetworkManager tries DHCP for 45 s, fails with
`ip-config-unavailable`, retries, and after four attempts drops the device to
`disconnected` for five minutes — **and a disconnected NM device has no
addresses at all, so the IPv6 link-local goes away with it.**

Measured directly, 5 s samples of state + address + reachability across two
full cycles (`bench/15/partA/09-gx10-nm-cycle-watch.txt`):

```
00:02:17Z  -> 70 (connecting (getting IP configuration))   addr present   ping 3.25 ms
00:02:47Z  -> 30 (disconnected)                            addr absent    UNREACHABLE
00:07:48Z  -> 70 (connecting (getting IP configuration))   addr present   ping 174 ms
00:10:49Z  -> 30 (disconnected)                            addr absent    UNREACHABLE
```

**181 s up, 301 s down, an 8-minute cycle at 37.6 % duty.** The robot's `eth1`
is bare at the same moments (`bench/15/partA/11`), because both ends were
plugged in together and their NetworkManagers are 0.6 s apart. And inside each
up-window the link still blacks out for 2 to 3 s at every 45 s DHCP retry —
Part B measured exactly that.

Two consequences beyond Part D:

* **The brain answers nothing over the link.** It binds only what `BRAIN_HOST`
  names, today `127.0.0.1,10.0.0.44`; `ss -tlnp` shows four sockets on those
  two addresses and none on the link. `/health` over the link is
  `ECONNREFUSED`, 20/20 (`bench/15/partB/02`). Part D step 1's job.
* **Neither the Reachy daemon nor `rrrobot`'s debug API is reachable over the
  link at all.** Both bind `0.0.0.0` — IPv4 only
  (`bench/15/partC/05-pi-listeners.txt`) — and the link has no IPv4 address.
  So Part E's JPEG pull over the link cannot be done until an IPv4 address
  exists on the link; this is not something a `BRAIN_HOST` change fixes.

**The exact commands for Ryan** (both need polkit on the GX10 and `sudo` on the
Pi, so both are his; the full reasoning and a link-local alternative are in
`bench/15/link.md`). Recommended, because `BRAIN_HOST`, `REACHYD_URL` and
`CORTEX_WS_URL` all want an IPv4 literal and a zoned IPv6 literal in a WebSocket
URL is a fight:

On the **GX10**, as `ryan`:

```
nmcli connection modify 'Wired connection 3' \
  ipv4.method manual ipv4.addresses 192.168.88.1/24 ipv4.gateway '' \
  ipv4.never-default yes ipv6.method link-local
nmcli connection up 'Wired connection 3'
```

On the **robot**, over ssh as `pollen@10.0.0.43`:

```
sudo nmcli connection modify 'Wired connection 2' \
  ipv4.method manual ipv4.addresses 192.168.88.2/24 ipv4.gateway '' \
  ipv4.never-default yes ipv6.method link-local
sudo nmcli connection up 'Wired connection 2'
```

`192.168.88.0/24` collides with nothing here (LAN `10.0.0.0/24`, docker
`172.17.0.0/16`); `never-default yes` keeps the default route on Wi-Fi. After
that the GX10 is `192.168.88.1` on the link and the robot `192.168.88.2`,
permanently, and the 45-second DHCP churn stops in both journals.

**Part A.2 is therefore recorded as blocked for Ryan**, with the commands above.
Everything else in Part A was completed, and Parts B and C were measured inside
the up-windows.

## Part B: latency and loss, the link against Wi-Fi

All of it measured **from the robot's side** (`ssh pollen@10.0.0.43`), because
that is where the gaze loop's round trip is felt. Link target
`fe80::828c:65d4:93c6:ad3a%eth1`; Wi-Fi target `10.0.0.44` over `wlan0`
(SSID Trogdor5G). Raw: `bench/15/partB/01` (Wi-Fi ping), `02` (link ping and
TCP/HTTP), `03`/`04` (percentiles parsed from the per-packet `time=` lines).

**`ping -i 0.1` needed no privilege on the Pi** — iputils 20240905 allowed the
100 ms interval as `pollen`, verified against loopback first
(`bench/15/partB/00-robot-tooling.txt`), so 10 Hz is the real 10 Hz and no
fallback interval was used.

### Ping

| path | rate, duration | tx/rx | loss | min | **p50** | **p95** | p99 | max |
|---|---|---|---|---|---|---|---|---|
| **head link**, `eth1` | 1 Hz, 120 s (00:08:22Z) | 120/113 | **5.83 %** † | 1.440 | **1.830** | **2.364** | 3.155 | 3.600 ms |
| **head link**, `eth1` | 10 Hz, 30 s (00:07:52Z) | 300/300 | **0 %** | 1.390 | **1.780** | **2.260** | 2.500 | 6.610 ms |
| **Wi-Fi**, `wlan0` → 10.0.0.44 | 1 Hz, 120 s (00:04:54Z) | 120/120 | **0 %** | 2.330 | **5.895** | **10.005** | 11.262 | 13.200 ms |
| **Wi-Fi**, `wlan0` → 10.0.0.44 | 10 Hz, 30 s (00:06:54Z) | 300/300 | **0 %** | 2.040 | **5.380** | **9.972** | 13.407 | 17.500 ms |

† **The link's 5.83 % is NetworkManager, not the cable.** `ping -O` named the
seven packets that got no reply, and they fall in three bursts at exactly the
45-second DHCP-retry boundaries:

```
gap of 2 s at seq 10-11    ~ 00:08:31Z
gap of 2 s at seq 55-56    ~ 00:09:16Z
gap of 3 s at seq 100-102  ~ 00:10:01Z
```

The 10 Hz run, which fitted between two retries, lost nothing out of 300. So
the link's real loss is 0 % and its real availability is "0 % loss for 43 s,
then 2 to 3 s of nothing, forever" — which is a configuration defect with a
two-line fix (Part A.4), not a property of the hardware.

### TCP connect and HTTP round trip, 20 samples each

Raw sockets on the Pi's `python3`, so a zoned IPv6 literal and an IPv4 literal
go through identical code (`bench/15/partB/02`, `bench/15/partC/03`).

| path | endpoint | TCP connect p50 / p95 / max | HTTP p50 / p95 / max | note |
|---|---|---|---|---|
| Wi-Fi | **brain `/health`** `10.0.0.44:18792` | 5.97 / 8.23 / 8.85 ms | **16.46 / 21.10 / 21.37 ms** | 20/20, `HTTP/1.1 200 OK`, 4015 B |
| Wi-Fi | GX10 test server `10.0.0.44:18999` `/index.html` (50 873 B) | 5.36 / 8.42 / 11.88 ms | 31.50 / 39.29 / 40.92 ms | 20/20 |
| **head link** | GX10 test server `[fe80::828c…%eth1]:18999` `/index.html` (50 873 B), **first attempt, 00:07:47Z** | 3.22 / 3.98 / 4.07 ms ‡ | 9.09 / 10.50 / 10.74 ms | TCP 2/20 ‡, HTTP 20/20 |
| **head link** | the same, **retried settled, 00:23:55Z** | **2.12 / 2.43 / 3.68 ms** | **8.71 / 10.18 / 10.31 ms** | 20/20 and 20/20 |
| **head link** | **brain `/health`** `[fe80::828c…%eth1]:18792` | — | — | **0/20, `ECONNREFUSED`** |

‡ Only 2 of 20 TCP connects succeeded on the first attempt: the other 18 got
`EADDRNOTAVAIL`, because the batch fired 1 s after NetworkManager re-added the
link-local address and the kernel had no usable source address yet. The HTTP
loop 2 s later was 20/20, and the retry in the next window — fired 8 s after the
activation instead of 1 s — was 20/20 on both. **That is the number to quote:
TCP connect p50 2.12 ms and a 50 KB HTTP fetch p50 8.71 ms over the link,
against 5.36 ms and 31.50 ms over Wi-Fi from the same server.** It is also a
small warning for Part D: for a second or two after the link comes up, a socket
bound to it will fail with `EADDRNOTAVAIL`, so the robot's reconnect logic needs
to tolerate that and retry rather than treat it as a hard failure.

**The brain is not reachable over the link and that is expected**, not a
failure of the link: `BRAIN_HOST=127.0.0.1,10.0.0.44` and the brain binds only
what that names. Adding the link address is Part D step 1, deliberately not
done here. The GX10 test server — a plain `http.server` rooted at the repo's
`console/`, bound to `::` on 18999 so **the same server answers on both paths**
— exists so the link's TCP and HTTP cost could still be measured and compared
like for like. It is stopped at the end of this task.

### The one sentence the brief asked for

Task 09 recorded, from this same robot with `ping -c 5`, **3.286 ms p50 over
the wired LAN** to the GX10's old `10.0.0.42` and **88.470 ms p50 over Wi-Fi**
to `10.0.0.44`: the head link's **1.83 ms p50 / 2.36 ms p95** beats the old
wired LAN by roughly half and the bad-night Wi-Fi figure by about 48×, but
tonight's Wi-Fi measured **5.90 ms p50 / 10.0 ms p95**, so the honest reading is
that the link is about **3.2× faster than Wi-Fi at its best and 4.2× tighter at
p95**, and the 88 ms number was Wi-Fi on a bad night — which is exactly the
variance that makes Wi-Fi marginal for the gaze loop and the link worth having.
Over HTTP the same ratio holds: 9.1 ms p50 on the link against 31.5 ms p50 over
Wi-Fi for the identical 50 KB fetch from the identical server.

## Part C: throughput

There is no `iperf3` on either end, so the brief's method: a 10 MB file of
random bytes served over HTTP, three runs per direction per path, timed with
`curl -w '%{time_total} %{speed_download}'`.

**What served what.** The brain does serve the file: `console/` is mounted at
`/console/` with `StaticFiles(directory=…, html=True)` and the bundle is
deliberately unauthenticated (`brain/src/brain/console/__init__.py:141-151`),
so any file dropped in `console/` is served, and `console/bench15-throughput-10MB.bin`
was fetched from `http://10.0.0.44:18792/console/…` at 200 with the full
10 485 760 bytes. But **the brain binds only `BRAIN_HOST`, so it answers on
Wi-Fi and not on the link.** To get a like-for-like number on both paths, a
plain `python3 -m http.server`-equivalent rooted at the same `console/`
directory was run on the GX10, bound to `::` on port 18999 so the *same server*
answered `10.0.0.44` and the link's link-local. For the other direction the Pi
ran `python3 -m http.server 18999 --bind :: --directory /tmp/bench15` (tmpfs,
so the SD card is not the bottleneck), started with its PID recorded and
stopped by that PID and nothing else. Both servers and both files are gone at
the end of this task.

Every batch was preceded by the interference check the other session's arms
need (no run on session `reachy` in the last 90 s and `/health` answering);
`bench/15/partC/01-interference-checks.txt` and the `# window N interference
gate` lines in `06` carry the results. The first link window, 00:15:55Z, came
back `WAIT` and was skipped; the batch ran in the next window at 00:23:55Z with
`CLEAR`, and re-checked `CLEAR` afterwards.

### The transfers

| direction | path | server | run 1 | run 2 | run 3 | **mean** | **Mbps** |
|---|---|---|---|---|---|---|---|
| **GX10 → robot** | **head link** | GX10 test server | 22.88 | 21.71 | 22.20 | **22.26 MB/s** | **178** |
| **GX10 → robot** | Wi-Fi | **the brain's `/console/`** | 11.31 | 11.52 | 10.82 | 11.22 MB/s | 90 |
| **GX10 → robot** | Wi-Fi | GX10 test server | 10.91 | 11.13 | 11.19 | 11.07 MB/s | 89 |
| **robot → GX10** | **head link** | robot test server | 18.29 | 18.22 | 18.46 | **18.32 MB/s** | **147** |
| **robot → GX10** | Wi-Fi | robot test server | 11.86 | 11.62 | 11.20 | 11.56 MB/s | 93 |
| robot → GX10 | Wi-Fi | **camera frames**, `:8765/camera/latest.jpg`, 45 frames of ~235 KB | 4.37 | 4.30 | 4.21 | 4.29 MB/s | 34 |

All 10 485 760 bytes, HTTP 200, every run. Exact timestamps for every transfer
are in `bench/15/partC/03`, `04` and `06`, to the millisecond, so the other
session can cross-check them against its arms: the Wi-Fi batches ran
00:12:06.0–00:12:11.0Z and 00:12:23.3–00:12:33.4Z, the link batch
00:23:57.9–00:24:00.7Z.

Two rows that are failures, and expected ones:

* `http://[fe80::828c…%eth1]:18792/console/…` from the robot: **`curl exit=7`,
  connection refused** — the brain does not bind the link (Part D.1).
* `http://[fe80::cc0:6cb1…%enP7s7]:8765/camera/latest.jpg` from the GX10:
  **`curl exit=7`** — `rrrobot`'s debug API binds `0.0.0.0`, IPv4 only, and the
  link has no IPv4 address. Part E is blocked on this until Ryan's `nmcli`.

### What the numbers say

**The link is about 2× Wi-Fi in both directions** — 178 Mbps against 89 down to
the robot, 147 against 93 up from it — and it is **asymmetric**: the CM4 sends
17 % slower than it receives, which is the USB 2.0 CDC-NCM path and the CM4's
CPU, not the cable. Against `REWRITE-PLAN.md` 3.2's own expectation of
"~250 to 300 Mbps real" for a USB 2 gigabit adapter, **the measured 147 to
178 Mbps is 40 % short**, and the reason is visible in `lsusb -t`: an AX88179
in CDC-NCM mode, behind two cascaded hubs, on a 480 Mb/s bus it shares with the
Reachy's isochronous audio device.

The robot's app stayed healthy across all of it: `rrrobot` `state: running`
before and after, the camera route still answering 200 with a ~207 KB frame,
`eth1` `rx_errors 0 tx_errors 0` (`bench/15/partC/07`, `08`). `eth1`'s
`tx_dropped` did move 4 → 36 across the link transfers, which is worth a second
look once the interface has a stable address and can be watched for longer than
three minutes.

### `REWRITE-PLAN.md` 3.2's table, annotated with the measured rows

Measured head link: **178 Mbps GX10 → robot, 147 Mbps robot → GX10.** The
camera flows robot → GX10, so 147 Mbps is the number that matters.

| Stream | Needs | 3.2's estimate for a USB 2 gigabit adapter | **measured head link (147 Mbps up)** |
|---|---|---|---|
| H.264 720p at 15 fps | 3 to 5 Mbps | fits | **clears, ~30 to 50× headroom** |
| H.264 1080p at 15 fps | 6 to 10 Mbps | fits | **clears, ~15 to 25× headroom** |
| MJPEG 720p at 15 fps | 25 to 40 Mbps | fits | **clears, ~3.7 to 5.9× headroom** |
| Raw 720p BGR at 15 fps | ~330 Mbps | no | **does not clear** — 147 Mbps is 45 % of it, and even the 178 Mbps direction is only 54 % |

So the link clears the top three rows and confirms the fourth as impossible,
exactly as 3.2 predicted, but with less margin than 3.2 assumed: the estimate
column should read **~150 to 180 Mbps real**, not 250 to 300, for *this*
adapter on *this* USB chain. The MJPEG row survives that correction with
headroom to spare, so the choice between H.264 and MJPEG for the gaze loop is
still a latency and CPU question, not a bandwidth one.

For comparison, **Wi-Fi at 89 to 93 Mbps also clears the top three rows**
(MJPEG 720p with 2.2 to 3.6× headroom) — bandwidth was never the argument for
the link. Latency and determinism are: 1.83 ms p50 against 5.90, 2.36 ms p95
against 10.0, and a wire that does not contend with the house.

## Part D: the robot's sockets on the link

### D.0 Ryan's interim, done 2026-09-06 23:56Z — **complete**

Full record: **`bench/15/step0/00-rebind-and-deploy.txt`**. Summary:
`BRAIN_HOST` went from `127.0.0.1,10.0.0.44,10.0.0.42` to
`127.0.0.1,10.0.0.44` (the `.42` address died with the LAN cable), the brain
restarted at 23:56:07Z and answered `/health` within 6 s with `NRestarts=0`,
and it logged `serving /robot and /v1/realtime on ws://127.0.0.1:18792,
ws://10.0.0.44:18792, ws://127.0.0.1:18800, ws://10.0.0.44:18800`. The robot
was then deployed with `REACHYD_URL=ws://10.0.0.44:18792/robot` and
`CORTEX_WS_URL=ws://10.0.0.44:18800/v1/realtime`, `rrrobot` came back running,
and both sockets were verified from the brain's log and from `ss`
(`10.0.0.44:18792 <- 10.0.0.43:53678`, `10.0.0.44:18800 <- 10.0.0.43:52288`).
That is the state Parts A to C measured against. **It is no longer the state
now**: D.1 and D.2 below moved both URLs onto `192.168.88.1` on 2026-09-07
at 01:55Z and 01:58Z, and `10.0.0.44` is kept in `BRAIN_HOST` only as the
address a redeploy can fall back to.

### D.1 The brain bound to the link, and `/health` answered on it — **done**

Full record: **`bench/15/partD/01-d1-brain-rebind.txt`** (the box side) and
**`bench/15/partD/03-d1-health-from-robot.txt`** (the robot side).

`BRAIN_HOST` went from `127.0.0.1,10.0.0.44` to
**`127.0.0.1,10.0.0.44,192.168.88.1`** by `sed -i` on the one anchor line
(line 38); the file is still `600 ryan`, still 106 lines, and no other line was
read or written. `uv run python -c 'import brain.app'` printed `import ok`
before the restart, as the rule requires.

**The one restart**, 01:55:49.881Z, returned at 01:55:50.255Z. `/health` polled
every 2 s read `warming` at t+4 s and **`ok` at t+6 s (01:55:54Z)** with
`prefix_warm.ok = true, ms = 1929` — the prefix warmed and the seal reseeded
(`history_turns 36`, one block). `NRestarts=0`, `MainPID=1802041`,
`ActiveEnterTimestamp = 01:55:50 UTC`. That is the **only** brain restart in
Part D; nothing else on the box was restarted, and no tier, TTS or STT unit was
touched.

The startup line names the link address:

```
brain.log:18318
2026-09-07 01:55:51,181 INFO brain.app: brain: serving /robot and /v1/realtime on
  ws://127.0.0.1:18792, ws://10.0.0.44:18792, ws://192.168.88.1:18792,
  ws://127.0.0.1:18800, ws://10.0.0.44:18800, ws://192.168.88.1:18800
```

with uvicorn's own six lines beside it and six listeners in `ss -tlnp`
(`127.0.0.1`, `10.0.0.44`, `192.168.88.1` × 18792, 18800). Wi-Fi was kept
deliberately: the robot needs a fallback a redeploy can reach, and every
ssh-side tool on this box dials `10.0.0.44` or loopback.

**From the robot, over the link** (`ssh pollen@10.0.0.43` over Wi-Fi; only the
`curl` target is the link), 10 samples each, same 4,697-byte `/health` body,
`http_code=200` on 20 of 20:

| path | endpoint | TCP connect p50 / p90 / max | starttransfer p50 | **total p50 / p90 / max** |
|---|---|---|---|---|
| **head link** | `http://192.168.88.1:18792/health` | **2.08 / 3.00 / 3.02 ms** | 4.50 ms | **6.20 / 7.35 / 7.62 ms** |
| Wi-Fi | `http://10.0.0.44:18792/health` | 4.37 / 6.53 / 9.39 ms | 15.26 ms | 21.97 / 27.95 / 28.29 ms |

**3.5× faster end to end and 2.1× on the connect**, from the same host to the
same process at the same second. Raw TCP connects from the Pi's `python3`
(no HTTP) were **10/10 to `192.168.88.1:18792` (p50 1.45 ms) and 10/10 to
`192.168.88.1:18800` (p50 1.40 ms)** — that is Part B's `ECONNREFUSED` row
closed.

**No `EADDRNOTAVAIL`, and no retry was needed.** Part B's warning applies for 1
to 2 s after an address is *re-added*; the static addresses had been up for
**81 minutes** by then (set 00:34:20Z, `bench/15/partD/00-gx10-link-address.txt`),
so there was no race to hit. The warning still stands for the unplug case and
is carried into D.4.

### D.2 The robot's two sockets moved onto the link — **done**

Full record: **`bench/15/partD/04-d2-deploy.txt`**; the robot's own journal,
masked at capture, is **`bench/15/partD/05-d2-pi-journal-masked.txt`**.

`make robot-pull-env` at 01:56:42Z, exit 0. `body/env/overrides.env` then took
`sed -i` on its two anchor lines only (38 and 50):

```
REACHYD_URL=ws://192.168.88.1:18792/robot
CORTEX_WS_URL=ws://192.168.88.1:18800/v1/realtime
```

`make robot-deploy ROBOT_FLAGS=--yes` ran 01:56:59Z → **exit 0 at 01:58:03Z**.
The tool's masked diff showed exactly the two intended changes and nothing else:

```
~ CORTEX_WS_URL: 'ws://10.0.0.44:18800/v1/realtime' -> 'ws://192.168.88.1:18800/v1/realtime'
~ REACHYD_URL:   'ws://10.0.0.44:18792/robot'       -> 'ws://192.168.88.1:18792/robot'
```

The `.env` was written to `/venvs/apps_venv/lib/python3.12/.env` and `chmod
600`, with the previous one kept at `body/env/history/20260907T015742Z-deploy.env`;
the daemon restarted, its API answered after 13.2 s, and `rrrobot` reported
`running` on the first poll. **No unmasked `.env` and no key was printed at any
point**, and the journal above was masked by `pi_summary.mask_secrets` *before*
it reached disk (it replaced 2 URL query secrets; the file's own token check
reports **0** unmasked `token=` occurrences).

**Both sockets on the link, four independent ways:**

| view | evidence |
|---|---|
| brain log, `/robot` | `brain.log:18506` `INFO: 192.168.88.2:54130 - "WebSocket /robot" [accepted]`, then `:18508` `2026-09-07 01:58:09,638 … robot robot-528d4697 connected to session reachy` |
| brain log, voice | `brain.log:18521` `INFO: 192.168.88.2:39560 - "WebSocket /v1/realtime?token=<masked>" [accepted]`, then `:18523` `2026-09-07 01:58:32,108 … voice: socket open on session reachy (drive=False, speak=True, driven_ok=True, vad=True)` |
| `ss -tn`, brain side | `192.168.88.1:18792 ← 192.168.88.2:54130` and `192.168.88.1:18800 ← 192.168.88.2:39560` (`ss -tnp` names `brain`, pid 1802051, fd 20) |
| the robot's journal (masked) | `02:58:09.644 rrrobot.brain_bridge: BrainTransport connected to ws://192.168.88.1:18792/robot` and `02:58:32.083 rrrobot.voice.cortex_client: cortex STT WS connected (ws://192.168.88.1:18800/v1/realtime?token=<REDACTED> sr=16000)` (Pi clock is UTC+1, so 01:58:09.644Z and 01:58:32.083Z) |

`ss` sometimes shows a **third** connection on 18800: the TTS socket is opened
per reply and closed at `audio.end` (D.4 explains). Twelve further
`192.168.88.2 - "WebSocket /v1/realtime" [accepted]` lines follow in the log,
one per reply, all from the link peer — no frame after the deploy came from
`10.0.0.43`.

**App version and wheel.** The version is **not** unchanged, and it could not
be: `make robot-deploy` runs RRRobot's `deploy_to_robot_mac.sh`, which bumps the
patch version in `robot/pyproject.toml` and rebuilds. **`rrrobot 0.2.564 →
0.2.565`**, wheel sha256 `fdc6f8e1…` → `03f643bf…`, **both exactly 3,242,527
bytes**, and `RRRobot` is still at **`487a4db` on `hexapod/tts-driven`** with
`robot/pyproject.toml` as its only modified file. So the *code* is unchanged and
the wheel differs only in its version metadata — the same thing step 0 recorded
when it went 0.2.563 → 0.2.564. Nothing else about the robot was touched.

**No failure to record.** The app connected on the first attempt on both
sockets; no `EADDRNOTAVAIL`, no IPv4 route problem, no revert. The two-minute
revert rule the brief set was never reached.

### D.3 Ten harness turns on the link — **done, twice, and both arms are contended**

Scripts and raw: **`bench/15/partD/run_turns.sh`** (task 14 Part F's
`run_turns.sh` with the output path changed and nothing else), the arms in
**`bench/15/partD/turns-perturbed/`** and **`bench/15/partD/turns/`**, the
shared checks in **`bench/15/partD/08-d3-checks.txt`**, the chunk-timing
comparison in **`bench/15/partD/07-d3-chunk-timing.txt`** (produced by
`bench/15/partD/compare.py`).

Both arms are task 13 addendum check 1's procedure exactly: `bench/10/mic_feed.py`
over `bench/10/inputs.tsv` with `--drive-speak 0`, **no fixture rows**, **no
presence keepalive**, **no restart inside the arm**, the two 1 Hz samplers
stopped by the PID in `samplers.txt`, and `pi_summary.py --ssh` for the
read-only masked Pi journal. **The mind loop was on and stayed on** (`LOOP=1
YIELD=1`, `/health.mind.enabled true`) for the whole of both arms, exactly as
the brief requires; its holds and the robot's own ambient turns were live
throughout — and so, it turned out, was a second session's load on the same
engines. That, not the link, is the headline below.

#### D.3.0 The room was talking and the box was shared, and that is the result

The `state.room_now` row is `{}` with no `ts` (written by
`bench.14.partD.presence` on 2026-09-06T13:03Z), so the floor gate took its
solo bypass on **10 of 10** turns in both arms with the trace
`presence:no-perception rest:awake floor:solo` and **zero Tier B floor-classify
calls** — the same bypass check 1 and Part F saw, reached by the
`no-perception` branch rather than their `daemon-stale` branch. The mind loop
ticked `absent` throughout (6 and 5 ticks inside the two windows), made **0 appraisals**, and wrote
**0 `source='appraiser'` ledger rows**.

**And a second session was on the box.** Discovered after the arms, checking
`git status`: another Claude session on `gx10-1` (pid 43442, `claude --resume`,
started 2026-09-06 05:56:59) was running **task 14 Part F.6's cancellation
probe and the live contract smoke test against the same Tier A and Tier B
engines throughout**, and committed `ebe3a11 "Task 14 review fixes"` at
02:18:20Z — inside arm 2's window. Full evidence:
**`bench/15/partD/11-d3-concurrent-session.txt`**. Their own notes date the
three probe runs at **02:02:44, 02:04:04 and 02:05:39** — all three inside arm
1 — each **one priority-1 Tier A request with `max_tokens=300`**, and their
uncancelled control took **48.79 s at 6.1 tok/s**, which their notes attribute
to "the load the box was carrying": that load was arm 1. Four `test_live_smoke`
runs (`bench/08/live/20260907T0213…`–`0215…`) land inside arm 2. These requests
go straight to `127.0.0.1:8000` and `:8004`, so they are **invisible in the
brain's `model_gateway` ledger** and visible only in `/metrics` — which is
exactly where arm 1 reads `running 3, waiting 2` against 2/1 in both reference
arms. The brief said this box was this session's alone and HEAD was `f287ace`
with everything pushed; neither was true. **Nothing was done about it**: the
other session was not interrupted and none of its files were touched.

What was *also* not quiet is the robot's microphone. The Pi's `ws-speak summary`
rows name **five ambient turns inside arm 1's 3.7 minutes and five inside arm
2's 7.1 minutes** — turns the harness did not feed, raised by the robot's own
ear (one of them 91.7 s long and 590 characters). They show up as
`admission:queued` on the harness turns (**4 of 10** in arm 1, **4 of 10** in
arm 2), as **5 and 4 `ABORTED` runs**, and as `/metrics running` maxing at
**3** in both. Part F's window had **two** ambient rows; check 1's had two.
**This is three to five times the contention either reference arm ran under**,
and it is the dominant term in every latency number below.

Arm 1 ran 02:02:20–02:06:02Z. It was interrupted so badly that only **one** of
its ten turns is `clean` by task 10's rule (the mic row anchored on
`speech_end`) and only two carry an `eos → first audio`. It is kept, as task 13
kept `check1-perturbed`, because its own headlines still agree. Arm 2 was rerun
at 02:12:12–02:19:28Z after three minutes with **zero** runs started; the room
started talking again 2.5 minutes in, and this time the replies were much
longer (392–696 spoken characters against Part F's median 127), so arm 2 has
five clean turns but far worse absolute times.

#### D.3.1 Arm 2 per turn (02:12:18–02:19:25Z, `bench/15/partD/turns/`)

`TTFT` is the chain's `send → first delta`; `total` is `eos → audio.end`.

| # | run | clean | eos→final | TTFT s | eos→tts req s | **eos→first audio s** | first clause→audio s | total s | underruns | prompt / cached / uncached | requests | hold s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r28ecf844c528` | y | 0.393 | 1.464 | 2.151 | **3.063** | 0.912 | 36.93 | 2 | 19,229 / 18,816 / 413 | 2 | 3.025 |
| 2 | `r9d5691a60848` | n | – | – | 4.067 | **5.767** | 1.700 | 46.91 | 2 | 20,944 / 20,384 / 560 | 2 | 4.002 (`cap`) |
| 3 | `rcb46f54e6ed3` | y | 0.479 | 13.937 | 16.097 | **18.869** | 2.773 | 50.59 | 3 | 25,591 / 25,088 / 503 | 2 | 4.001 (`cap`) |
| 4 | `r8eb13bc1f6e6` | n | – | – | – | – | – | – | – | 28,428 / 28,224 / 204 | 2 | – |
| 5 | `r84e77e38578e` | n | – | – | – | – | – | – | – | – | 2 | – |
| 6 | `r12ad4e45c743` | n | – | – | 1.250 | **1.832** | 0.581 | 29.66 | 0 | 17,948 / 17,248 / 700 | 2 | – |
| 7 | `rb8aa542ee813` | y | 0.480 | 9.101 | 9.706 | **14.756** | 5.050 | 44.54 | 5 | 20,858 / 20,384 / 474 | 2 | 4.001 (`cap`) |
| 8 | `r791c622f4cf3` | n | – | – | – | – | – | – | – | 23,915 / 23,520 / 395 | 2 | – |
| 9 | `r862c87a3d863` | y | 0.414 | 11.180 | 13.589 | **22.308** | 8.720 | 40.76 | 0 | 25,620 / 25,088 / 532 | 2 | 4.001 (`cap`) |
| 10 | `r568cd42f0da4` | y | 0.421 | 2.593 | 3.495 | – | – | – | 1 | 28,669 / 28,224 / 445 | 2 | 0.000 |

Turn 5 is the arm's one `ABORTED` run (superseded by the next turn at equal
priority); 9 of 10 reached `FINAL`. Turns 2, 3, 6 and 7 carry
`admission:queued`.

Arm 1's per-turn table is in `bench/15/partD/turns-perturbed/arm-summary.md`;
its two turns with an `eos → first audio` read **3.486 s and 6.226 s**, its one
clean turn's `eos → final` is 0.426 s and its TTFT 3.786 s.

#### D.3.2 The percentiles, against the two references

| | **task 13 check 1** (as it will run) | **task 14 Part F** | **D.3 arm 1, link** | **D.3 arm 2, link** |
|---|---|---|---|---|
| when | 2026-09-06 20:49Z | 2026-09-07 00:37Z | 2026-09-07 02:02Z | 2026-09-07 02:12Z |
| link to the robot | wired LAN, 3 ms | Wi-Fi, 3.3 ms | **head link, 1.67 ms mean** | **head link, 1.67 ms mean** |
| knobs | no loop in the tree | `LOOP=1 YIELD=1` | `LOOP=1 YIELD=1` | `LOOP=1 YIELD=1` |
| presence fixture | none | none | none | none |
| gate, 10 of 10 | `presence:daemon-stale … floor:solo` | same | `presence:no-perception … floor:solo` | same |
| turns / reached FINAL | 10 / 10 | 10 / 10 | **9 / 10** (1 ABORTED) | **9 / 10** (1 ABORTED) |
| **clean turns** (anchored on `speech_end`) | 8 | 9 | **1** | **5** |
| ambient turns inside the window | 2 | 2 | **5** | **5** |
| `admission:queued` turns | 2 | 1 | **4** | **4** |
| **another session's Tier A/B requests inside the window** (invisible to the ledger) | 0 | 0 | **3** priority-1, 300-token | **4** live-smoke, 20-token × 2 tiers |
| **eos → first audio p50** | **3.338 s** | **4.631 s** | 6.226 s (n=2) | **14.756 s** (n=6) |
| eos → first audio p90 / max | 11.235 / 11.235 s | 19.717 / 19.717 s | 6.226 / 6.226 s | **22.308 / 22.308 s** |
| eos → first audio min | 2.385 s | 3.172 s | 3.486 s | **1.832 s** |
| first clause → first audio p50 | 0.918 s | 0.997 s | 4.117 s | **2.773 s** |
| send → first delta (TTFT) p50 | 1.424 s | 1.765 s | 3.786 s (n=1) | **9.101 s** (n=5) |
| eos → final p50 | 0.393 s | 0.393 s | 0.426 s (n=1) | **0.421 s** (n=5) |
| total (eos → audio.end) p50 | — | — | 22.49 s (n=2) | **44.54 s** (n=6) |
| underruns / chunks | 21 / 10,242 | 16 / 3,234 | 3 / 418 | **13 / 4,728** |
| **underruns per 100 chunks** | **0.205** | **0.49** | 0.72 | **0.27** |
| prompt / cached tokens p50 | 29,130 / 28,224 | 22,394 / 21,952 | 24,141 / 23,520 | **23,915 / 23,520** |
| uncached per request p50 / over the 500 budget | — / — | 223.5 / 1 of 19 | 313.0 / 3 requests | **251.5 / none** |
| requests per turn p50 | 2 | 2 | 2 | **2** |
| recall total ms p50 / over the 400 ms deadline | 22.9 / none | 27.8 / none | 32.1 / none | **28.4 / none** |
| `hold_s` p50 / releases on `cap` | 0.806 / 0 | — / 1 | 1.783 / 3 | **4.001 / 4** |
| holds / releases / expiries (inside the arm) | — | 12 / 12 / 0 | 16 / 17 / 0 | **16 / 16 / 0** |
| held ambient job fires | — | 40 | **33** | **74** |
| appraisals ran / timed out | — | 0 / 0 (gated absent) | **0 / 0** (gated absent) | **0 / 0** (gated absent) |
| Tier B floor-classify calls | 0 / 10 | 0 / 10 | **0 / 10** | **0 / 10** |
| `mind.intent` Tier B calls / under TTS | — | — | 13 / **0** | **10 / 0** |
| `history_summary` calls / failed | — | 1 / 0 | 1 / 0 | **1 / 0** |
| delivery runs (priority 15) | none | none | **none** | **none** |
| GPU power p50 / p90 / max | 34.97 / — / 79.95 W | 35.98 / 56.42 / 75.25 W | 38.33 / 60.83 / 82.89 W | **36.62 / 54.81 / 81.35 W** |
| `/metrics` running / waiting max | 2 / 1 | 2 / 1 | **3 / 2** | **3 / 1** |
| `tier-a` ERROR / Traceback / `400 Bad Request` | 0 | 0 | **0** | **0** |
| `brain.log` ERROR / Traceback / CRITICAL | 0 | 0 | **0** | **0** |

**How to read that, honestly.** The head link **did not make the turn faster,
and nothing here says it made it slower**. The three things that moved are all
on the Tier A side of the socket: five ambient turns instead of two, four
queued admissions instead of one, and replies three to five times longer.
`eos → final` — the one span that is almost pure brain, no TTS, no contention —
is **0.421 s against check 1's 0.393 s and Part F's 0.393 s**, i.e. unchanged
to 28 ms. `recall total`, `requests per turn`, `cached tokens` and the gate
trace are all where the references left them. What blew up is `TTFT` (9.101 s
p50 against 1.765 s), and `yield-rows.md` shows why: **44 Tier A `turn` calls in
arm 2's seven minutes**, a `history_summary` that took 27.6 s of its deadline
*under TTS*, and decode running at 3.3–4.9 tok/s while audio is going out.

The honest verdict for the brief's question — the link against the addendum's
**3.338 s** and Part F's **4.631 s** — is that **this pair of arms cannot
answer it**. Neither is like-for-like with either reference, and there are now
three recorded reasons rather than an argument: the robot's own microphone was
busy, the mind loop's straddle (Part F's finding) was live, and **a second
session was putting priority-1 Tier A load on the same engines from outside the
brain**, where the ledger cannot see it. What *can* be said cleanly:
**10 of 10 turns produced a run and 9 of 10 reached FINAL on the link, in both
arms; no Tier A or brain error; nothing over the recall deadline; the solo
bypass held 10 of 10; and the sockets never dropped** — `ss` showed the same two
peers before and after both arms and `NRestarts` is still 0.

#### D.3.3 The Pi's TTS chunk arrival over the link vs Wi-Fi

`bench/15/partD/07-d3-chunk-timing.txt`. The Pi writes, per reply,
`behind=<ms>` (the summed per-chunk arrival deficit,
`rrrobot/audio_subprocess.py:873`), `slow=<n>` (chunks later than their
playback deadline), and `max_gap=<ms>`.

| arm | path | joined rows | chunks | underruns/100 chunks | **behind, % of the reply's own wall** p50 / p90 | slow, % of chunks p50 | max_gap ms p50 / max |
|---|---|---|---|---|---|---|---|
| task 14 Part F | Wi-Fi | 9 | 3,234 | 0.49 | **46.7 / 80.5** | 3.0 | 1,457 / 3,772 |
| D.3 arm 1 | **link** | 4 | 418 | 0.72 | **23.0 / 71.2** | 2.5 | 1,719 / 3,735 |
| D.3 arm 2 | **link** | 7 | 4,728 | 0.27 | **66.9 / 81.4** | 4.1 | 3,726 / 5,901 |

**This measure does not isolate the link, and the numbers say so**: `behind_ms`
is the gateway failing to *produce* chunks at real time, not the network
failing to carry them, and it moves with Tier A's decode rate — which is why
arm 1 (short replies, 23 %) and arm 2 (long replies under heavy contention,
67 %) straddle Wi-Fi's 47 % rather than sitting under it. The one number that
would be network-shaped, `max_gap`, tracks the same thing: its p50 rises with
reply length, not with the path. **Nothing in the chunk timing is consistent
with the link being worse, and nothing in it proves the link is better**;
bandwidth was never the constraint here (24 kHz PCM down is ~0.4 Mbps against
Part C's 178 Mbps on the link and 89 on Wi-Fi). The measurement that *would*
separate them is a per-chunk arrival trace under a fixed synthetic reply, and
this task did not take one.

Underruns per 100 chunks — 0.27 (arm 2) and 0.72 (arm 1) against Part F's 0.49
and check 1's 0.205 — say the same: inside the noise of the two references, in
both directions.

#### D.3.4 What else ran during

Both arms: `tier-a-vllm` **0** `ERROR|Traceback|Exception|CRITICAL` and **0**
`400 Bad Request` in the journal and the log; `brain.log` **0**
`ERROR|Traceback|CRITICAL` across the whole of Part D (1,399 new lines);
`tier-b-vllm.log` gained 104 lines, all from the mind loop's
`mind.intent` job — **0** floor-classifier calls, as the ledger says.
`/metrics` sampled at 1 Hz, 223 and 422 samples, `running` max 3 in both,
`waiting` max 2 then 1, both 0 at the end. The **ten ambient turns** are named
with their run ids, end times, wall times and chunk counts in
`bench/15/partD/07-d3-chunk-timing.txt`. The mind's hold stopped **33** ambient
job fires in arm 1 and **74** in arm 2 (151.6 s and 351.6 s of hold), took
16 holds in each, released every one, and **expired 0 times** in both.

### D.4 The failure mode, and what Ryan's unplug should show — **written; the live unplug needs Ryan**

Full record, with the line numbers: **`bench/15/partD/09-d4-failure-mode.md`**,
supported by **`bench/15/partD/10-d4-outage-log-rate.txt`**. Read-only, from
`~/Repos/RRRobot` at **`487a4db`** on `hexapod/tts-driven` and this repo at
`f287ace`. Summary:

**There are three sockets, not two,** and they behave differently.

| socket | who reconnects | interval |
|---|---|---|
| `/robot` 18792, `BrainTransport` | `_reconnect_with_backoff` (`brain_bridge.py:228-245`) | sleep **1 s, doubling to a 30 s cap**, forever |
| `/v1/realtime` 18800 **mic up**, `CortexSttClient` | `_reconnect_scribe` (`audio_subprocess.py:4446-4477`) | **immediate first attempt, then a flat 2 s**, forever |
| `/v1/realtime` 18800 **audio down**, `CortexTtsClient` | nobody | **one attempt per reply**; on failure that reply is silent and the next reply opens a fresh socket |

**It will not fall back to Wi-Fi.** `REACHYD_URL` and `CORTEX_WS_URL` are read
once as literal strings (`config.py:109`, `config.py:28`) and every reconnect
path re-dials the same string. There is no candidate list, no DNS name, no
health-based failover anywhere in the robot. With both URLs on `192.168.88.1`,
**a link drop makes the robot deaf and mute until the link returns**, even
though `10.0.0.44` is still listening. The Wi-Fi listener in `BRAIN_HOST` is
kept so that a *redeploy* can put the robot back in one command — not so that
the running app can choose it.

**The brain does nothing, by design.** It is the server. `/robot`'s `finally`
runs `hub.unregister(client)` (`body/server.py:198`, `body/hub.py:115-122`),
which pushes the close sentinel and ends the pump; `Hub.broadcast` then
iterates an empty client tuple and frames are dropped silently. The voice
handler's `finally` runs `session.aclose()` and logs `voice: socket closed`
(`gateway_voice/server.py:203-208`). A run in flight is not aborted; it finishes
into nothing. When the robot's own loops come back the brain accepts with a
**new** client id.

**Detection is not instant on an idle socket.** `websockets` 15.0.1 on the Pi,
library defaults `ping_interval=20 s`, `ping_timeout=20 s`, so an idle `/robot`
can take **up to ~40 s** to notice. The mic socket is never idle for long (it
has its own keepalive) and notices at once.

**The natural experiment.** The D.1 restart at 01:55:49.9Z dropped both sockets
while they still pointed at Wi-Fi, and the Pi's journal timed the recovery:
`scribe stream closed — reconnecting` +0.00 s, the scribe's immediate attempt
failing +0.01 s, `Scribe WS reconnected` **+2.03 s**; `BrainTransport reader
ended` +0.00 s, `reconnect failed … retrying in 1s` **+1.03 s**,
`BrainTransport reconnected` **+3.06 s**. Exactly the backoff as written. It is
**not** the unplug: a service restart leaves the address, route and ARP in
place and returns `ECONNREFUSED`, whereas a cable pull removes the address
(both profiles are `ipv4.method manual` now) and returns
`ENETUNREACH`/`EADDRNOTAVAIL`, with Part B's 1-to-2-second race on the replug.
During the 1.9 s outage the journal filled at a **measured 32.2 lines/s** with
`cortex stt send failed: CortexSttClient not started` — every mic chunk in an
outage is dropped, not buffered.

**Ryan's unplug/replug should show**, in order: both addresses vanish; within
~1 s (busy) or up to ~40 s (idle) the Pi logs the reader ending and the scribe
reconnecting; the brain logs one `robot … disconnected` and one `voice: socket
closed` and loses both `192.168.88.2` peers from `ss`; during the outage
`retrying in 1s, 2s, 4s, 8s, 16s, 30s, 30s …` on `/robot` and every 2 s on the
scribe, with all speech lost and all replies silent; on replug one failed
attempt in the first second or two, then the scribe back within **≤ 2 s** and
`/robot` back on its next scheduled attempt — **which is the number worth
writing down, because a long outage can cost up to 30 s more**; then a new
`robot robot-<newid> connected` in the brain's log. **If anything reconnects to
`10.0.0.44`, the URLs were not what this record says.** The live unplug is
**Ryan's step and is not done** — he was absent, as were the brief's ten spoken
turns.

## Part E: the camera over the link — **not done**

Out of this session's scope (it follows task 14's Part F). One finding from
Part A that Part E needs before it starts: **neither the Reachy daemon (:8000)
nor `rrrobot`'s debug API (:8765) can be reached over the link at all.** Both
bind `0.0.0.0`, IPv4 only (`bench/15/partC/05-pi-listeners.txt`), and the link
has no IPv4 address. Part E's "JPEG frames pulled over the link at 5, 10 and
15 fps" is blocked on Ryan's `nmcli` commands, not on anything in the app —
and it is blocked in a way that adding the link address to `BRAIN_HOST` does
not fix.

For scale, the same pull measured over Wi-Fi in Part C: 45 frames of about
235 KB each make 10 MB in ~2.45 s, i.e. **4.3 MB/s and about 54 ms per frame
round trip**, against 11.6 MB/s for a single bulk stream on the same path — so
that path is request latency and CM4 JPEG encode, not bandwidth, exactly as
task 07 concluded.

## Acceptance

| the brief asks | state |
|---|---|
| `bench/15/link.md` names both ends, addresses, speed and how they came up | **done** — plus what is missing and the exact commands for Ryan |
| Part B's table, both paths, from the robot's side | **done** — ping at 1 Hz and 10 Hz, TCP connect and HTTP, both paths; the brain's `/health` over the link is `ECONNREFUSED` by design (Part D.1) and is recorded as such |
| Part C's transfers both ways, both paths | **done** — three runs each of four combinations, plus the camera-frame path over Wi-Fi |
| Part D: the robot connected on the link **with the token** | **done** (D.1, D.2) — `BRAIN_HOST=127.0.0.1,10.0.0.44,192.168.88.1`, the brain restarted once and logged `serving … ws://192.168.88.1:18792, … ws://192.168.88.1:18800`, `/health` over the link answers **10/10 at 6.20 ms p50 total, 2.08 ms p50 connect** from the robot against 21.97 / 4.37 ms over Wi-Fi, and both sockets are on the link, evidenced four ways (brain accept lines with peer `192.168.88.2`, `ss -tn`, the Pi's masked journal, and the app's `Bearer` token accepted). Wheel `0.2.564 → 0.2.565`, code unchanged (`RRRobot 487a4db`) |
| Part D: the ten-turn table | **done, with a caveat that is itself the finding** (D.3) — two arms, `bench/15/partD/turns-perturbed/` and `bench/15/partD/turns/`, 10 of 10 runs and 9 of 10 FINAL in each. **Neither is like-for-like with the addendum's 3.338 s or Part F's 4.631 s**: five ambient turns landed inside each window against two in each reference, four turns per arm were `admission:queued`, arm 2's replies were three to five times longer, **and a second Claude session on this box was running priority-1 Tier A probes on the same engines throughout** (`bench/15/partD/11-d3-concurrent-session.txt`). `eos → first audio` p50 6.226 s (n=2) and **14.756 s** (n=6). `eos → final` is unchanged at **0.421 s**. 0 Tier A errors, 0 over the recall deadline, solo bypass 10 of 10 |
| Part D: the drop behaviour recorded or marked as needing Ryan | **done as far as it can be** (D.4) — `bench/15/partD/09-d4-failure-mode.md`: three sockets, their exact retry intervals (1 s doubling to 30 s on `/robot`; immediate-then-2 s on the scribe; one attempt per reply on TTS), **no Wi-Fi fallback — the URLs are literal**, what the brain does (nothing; it is the server), and a measured natural experiment from the D.1 restart (+2.03 s and +3.06 s). **The live unplug/replug is Ryan's and is NOT done** |
| Part D: ten spoken turns | **not done — needs Ryan.** He was absent |
| Part E: the scoping record and the no-patch measurements | **not done** — one blocking fact recorded above |
| `REWRITE-PLAN.md` 3.2's table annotated with the measured rows | **done** — in Part C |

## Housekeeping and what was not verified

**Cleaned up** (`bench/15/partC/09-cleanup.txt`): the GX10 test server (pid
1433781) and the robot test server (pid 332394) were both stopped **by PID**,
port 18999 is free on both ends, `/tmp/bench15` is gone from the Pi,
`console/bench15-throughput-10MB.bin` is deleted, and the one-line `.gitignore`
entry that covered it while it existed has been removed again. `git status` is
clean of both. Nothing else on either machine was changed: no `nmcli`
modification, no `sudo`, no brain restart, no deploy, no `.env` edit. The
robot's app was `running` before and after, and both its sockets are still
established to `10.0.0.44:18792` and `10.0.0.44:18800`.

**Not verified:**

* **That the link survives a stable address.** Every number above was taken
  inside a 181-second NetworkManager activation window. What the link does over
  an hour, across a replug, or across a reboot is unknown until Ryan's `nmcli`
  commands land. In particular `eth1`'s `tx_dropped` rising 4 → 36 across the
  link transfers has no baseline to be judged against.
* **Throughput while the robot is actually working.** The link transfers ran in
  a window where the other session was not mid-arm, by design. What a 10 MB
  burst on a USB bus shared with the Reachy's isochronous audio does to that
  audio has not been measured, and it is the obvious thing to watch in Part D.3.
* **Latency under load.** The pings were idle-path pings. No measurement here
  says what the link's p95 becomes while a camera stream is on it.
* **The brain over the link, at all.** `/health`, `/robot` and `/v1/realtime`
  were only ever measured over Wi-Fi; over the link they are `ECONNREFUSED` by
  construction. Part D.1.
* **The camera over the link, at all.** Blocked on IPv4, as recorded in Part E.
* **`ethtool` on the Pi.** Not installed, so the adapter's own view of its
  negotiated speed, its ring sizes and its offloads is unread; sysfs was used
  instead, and its `duplex: half` is not to be believed.

## Housekeeping and what was not verified — the Part D.1–D.4 session

**What changed, and it is the complete list.**

| where | before | after |
|---|---|---|
| `~/.config/hexapod/brain.env` line 38 | `BRAIN_HOST=127.0.0.1,10.0.0.44` | **`BRAIN_HOST=127.0.0.1,10.0.0.44,192.168.88.1`** (`sed -i` on that anchor only; still `600 ryan`, still 106 lines) |
| `body/env/overrides.env` line 38 | `REACHYD_URL=ws://10.0.0.44:18792/robot` | **`ws://192.168.88.1:18792/robot`** |
| `body/env/overrides.env` line 50 | `CORTEX_WS_URL=ws://10.0.0.44:18800/v1/realtime` | **`ws://192.168.88.1:18800/v1/realtime`** |
| the robot's `.env` | the same two URLs on `10.0.0.44` | the same two on `192.168.88.1`, written by `make robot-deploy`, `chmod 600`, previous kept at `body/env/history/20260907T015742Z-deploy.env` |
| the robot's wheel | `rrrobot 0.2.564` | `0.2.565` — the deploy tool's own patch bump; **the code is unchanged**, `RRRobot` still `487a4db` |

**What was deliberately not changed.** No `sudo` on either end. No `nmcli` on
either end (the static addresses were already in place before this session
started). No system Python — every python here is `uv run`. No tier, TTS or STT
unit restarted; the brain restarted **once**, for D.1, behind `uv run python -c
"import brain.app"`, and `NRestarts` is still 0. `make robot-deploy
ROBOT_FLAGS=--yes` was the only action taken on the robot besides the read-only
journal pulls and `mic_feed`'s turns on session `reachy` with `--drive-speak 0`.
No `pkill`, no pattern kill: the four background processes the two arms started
were each written to a `*.pid.txt` and stopped with `kill <pid>`
(`turns/samplers.txt`, `turns-perturbed/samplers.txt`). No secret was printed:
`brain.env` was only ever `grep`ed on `^BRAIN_HOST=` and `sed -i`ed on that
line, the deploy tool's diff is masked, and the Pi journal was masked by
`pi_summary.mask_secrets` **before** it reached disk (the files' own token
checks report **0** unmasked `token=`). Nothing was committed or pushed and
`make test` was not run.

**The state the robot is in now** (`bench/15/partD/12-final-state.txt`,
02:32:37Z). `rrrobot 0.2.565` `running`; both sockets established on the head
link (`192.168.88.1:18792 ← 192.168.88.2:54130`, `192.168.88.1:18800 ←
192.168.88.2:39560`, plus one live per-reply TTS socket); the brain listening on
all six address/port pairs with `NRestarts=0` and `MainPID=1802041`; `/health`
`ok`; the mind loop on; `enP7s7` `192.168.88.1/24` with 0 % loss over 10 packets
at 1.76 ms mean. All six background PIDs this session started are gone, each
stopped by the PID in its own `*.pid.txt`. **Nothing was reverted** — the
two-minute revert rule in the brief was never triggered.

**Not verified, for Part D:**

* **The live unplug and replug.** Ryan's step, and he was absent. D.4 is the
  code plus a *service-restart* natural experiment, which is not the same
  failure: a restart keeps the address and returns `ECONNREFUSED`; a cable pull
  removes it. The number nobody has is **`/robot`'s replug-to-reconnected gap
  against the length of the outage**, which is where the 30 s backoff cap bites.
* **Ten spoken turns.** Also Ryan's, also not done.
* **A ten-turn arm on the link that is comparable to the references.** Both D.3
  arms ran against a live room — five ambient turns each against two in check 1
  and two in Part F — **and against a second Claude session's priority-1 Tier A
  probes on the same engines** (`bench/15/partD/11-d3-concurrent-session.txt`),
  so `eos → first audio` on the link is measured but not comparable. A third
  arm, taken when the robot's microphone is quiet **and this box has one session
  on it**, is what would answer the brief's question.
* **Whether the link changes TTS chunk delivery at all.** D.3.3 says the
  available measure (`behind_ms`) is decode-bound, not network-bound, and
  therefore cannot separate the paths. A per-chunk arrival trace under a fixed
  synthetic reply would; this task did not take one.
* **The link over hours, or across a reboot.** It has now held a stable address
  for about two hours with 0 % loss and `enP7s7` `rx_errors 0 tx_errors 0`
  (`tx_dropped 20` since the profile was reactivated at 00:34Z, against Part
  C's unexplained 4 → 36 with no stable address). That is better evidence than
  Part C had, and still not a day.
* **Part E.** Untouched. The block Part A recorded is now gone — the Reachy
  daemon (`:8000`) and `rrrobot`'s debug API (`:8765`) bind `0.0.0.0`, and the
  link now **has** an IPv4 address, so both should be reachable at
  `192.168.88.2`. That was not tested here.
