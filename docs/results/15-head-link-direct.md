# Task 15: the head link, direct

Brief: `docs/tasks/15-head-link-direct.md`. Ryan cabled a USB Ethernet adapter
on the Reachy's USB-C host port straight to the GX10's Ethernet port, which no
longer carries the LAN. The brief asks this session to bring that link up,
describe it, measure latency and loss and throughput against the Wi-Fi path,
then move the robot's sockets onto it and measure the camera over it.

**Status at the close of task 15** (checked 2026-09-07, after the last
measurement): the robot is on the head link and only on it — `rrrobot 0.2.565`
running with `REACHYD_URL=ws://192.168.88.1:18792/robot` and
`CORTEX_WS_URL=ws://192.168.88.1:18800/v1/realtime`, both WebSockets
`ESTABLISHED` from `192.168.88.2` (peer ports `55502` on 18792 and `53850` on
18800, the same ones accepted at 02:54:47–48Z). The brain is
`brain.service` `active`, **`MainPID=1921923`**, `ActiveEnterTimestamp`
**2026-09-07 02:54:45Z**, `NRestarts=0`, with
**`BRAIN_HOST=127.0.0.1,10.0.0.44,192.168.88.1`** — three addresses, the link
one added in D.1 and Wi-Fi kept only as the address a redeploy can reach.
`enP7s7` holds `192.168.88.1/24`; the link answers at 1.76 ms mean with 0 %
loss. **The addresses are static NetworkManager profiles**, not link-local —
Ryan ran the two `nmcli` commands the planning session recommended, at
00:34:20Z, on both ends. **Step 0's Wi-Fi fallback for the robot is gone by
design**: `REACHYD_URL` and `CORTEX_WS_URL` are literal strings the robot
re-dials forever with no candidate list, so while they name `192.168.88.1` a
link outage makes the robot deaf and mute; `10.0.0.44` stays in `BRAIN_HOST`
only so a *redeploy* can put the robot back in one command.

**No code changed anywhere in task 15.** `git diff <commit>^..<commit> --stat --
brain mind tests` is empty for every one of the seven task-15 commits
(`27105b9`, `69c6cbf`, `1824fa6`, `b68ae81`, `30e7db1`, `441ba7f`, `5302d84`),
so `make test` was not run. The non-empty `6e3146b..HEAD` range diff under
`brain/` and `tests/` belongs entirely to task 14's `baf8e15` and `14e4c31` and
to the brain-core ruling in `1d8e530`.

**Written by four agents of one session, over the night.** The first
(2026-09-07 00:00Z–00:25Z) did Part A, Part B and Part C, and Part D step 0, and
explicitly held D.1–D.4 back because Part A found the link had no address that
stayed. Task 14's Part F was running ten-turn arms on the robot over Wi-Fi
throughout that hour; every transfer there was gated on that agent not being
mid-arm, and the gate results are in the logs. **The second agent
(2026-09-07 01:55Z–02:35Z) did Part D steps 1 to 4**, after Ryan authorised the
two `nmcli` commands Part A.4 asked for and both ends took static IPv4
(`bench/15/partD/00-gx10-link-address.txt`). **A third agent
(2026-09-07 02:55Z–03:22Z) did Part E**, boxed to 90 minutes, with the robot
carrying live conversation throughout; it changed nothing on either machine.
**A fourth agent (2026-09-07 03:02Z–03:30Z) closed D.3 and D.4** from Ryan's own
spoken turns and his live unplug, read-only. Several of these ran concurrently:
where a section says "another agent"/"a second agent was on the box", it means
another agent of *this* session, not a separate Claude session on another
machine.

**Which numbers are the record.** For the link's turn latency the record is
**D.3 (b)**, Ryan's 21 spoken turns at 02:59–03:05Z: `eos → first audio`
**2.863 s p50 / 7.639 s p90**, `eos → final` **0.398 s**. The two harness arms
in **D.3 (a)** are kept but are **contaminated** — five ambient turns each, four
queued admissions each, a second agent's priority-1 Tier A load on the same
engines, and a mic feed that dials loopback rather than crossing the link — so
their `eos → first audio` figures (6.226 s and 14.756 s) are **not** the link's
number. For the failure mode the record is **D.4 (b)**, the live unplug
(03:00:59.966Z → 03:01:03.258Z, 3.292 s): nothing disconnected, nothing
reconnected, and the 30 s backoff cap was never approached. **D.4 (a)** is a
prediction read off the code and not one of its predicted events occurred,
because the outage was too short to be noticed; its reading of the reconnect
intervals is still confirmed, by the 02:54:45Z brain restart in the same
journal (scribe +2.016 s, `/robot` +3.036 s).

*(Commit hashes quoted below are the current ones. Two rebases and one
`filter-branch` on 2026-09-07 rewrote the hashes the agents saw at the time;
the messages are unchanged.)*

## Header: request, versions, times

| | |
|---|---|
| worked | 2026-09-07 **00:00Z to 00:25Z**, on `gx10-1`, alongside another agent's task 14 Part F arms |
| repo HEAD | `69c6cbf` "Task 15 Part D step 0: brain rebound to loopback and Wi-Fi, robot on 10.0.0.44" |
| GX10 | DGX OS / Ubuntu 24.04.4 LTS aarch64, kernel `6.17.0-1032-nvidia`, NVIDIA GB10 |
| robot | `reachy-mini`, Raspberry Pi CM4, Debian, kernel `6.12.62+rpt-rpi-v8`, clock UTC+1 |
| NetworkManager | 1.46.0 on the GX10 (`MainPID=1702`, active since 2026-09-06 05:51:50Z); NetworkManager on the Pi too (`MainPID=746`), no systemd-networkd, no DHCP client |
| `ping` | iputils 20240117 on the GX10, iputils 20240905 on the Pi |
| `curl` | 8.5.0 on the GX10, 8.14.1 on the Pi |
| python | 3.12.14 under `uv` on the GX10, 3.13.5 system on the Pi |
| `ethtool` | present on the GX10, **absent on the Pi** |
| brain | `brain.service` (user unit); at the start of this task `MainPID=1429060`, restarted by that other agent at 00:09:59Z to `MainPID=1435702`; `BRAIN_HOST=127.0.0.1,10.0.0.44`, port 18792 |
| raw output | `bench/15/link.md`, `bench/15/partA/`, `bench/15/partB/`, `bench/15/partC/`, `bench/15/scripts/`, `bench/15/step0/` |

Every command that produced a number is in the file named beside it. Nothing
was changed on either end: no `nmcli connection add/modify/up`, no `sudo`, no
brain restart, no robot deploy, no `.env` edit.

### Header for the Part D.1–D.4 agent

| | |
|---|---|
| worked | 2026-09-07 **01:55Z to 02:35Z**, on `gx10-1` — **not alone on the box**, see the row below |
| repo HEAD at the start | `f287ace` "Task 14 Part F: …" — **but the tree was not clean and this box was not free.** A second agent of this session (pid 43442) was working here throughout and committed `baf8e15` "Task 14 review fixes" at 02:18:20Z, inside the second ten-turn arm; see D.3.0 and `bench/15/partD/11-d3-concurrent-session.txt` |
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

**Part A.2 was therefore recorded as blocked for Ryan**, with the commands above;
he ran them at 00:34:20Z and Part D took the link from there.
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

Every batch was preceded by the interference check the other agent's arms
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
agent can cross-check them against its arms: the Wi-Fi batches ran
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

D.0 to D.2 ran once. D.3 and D.4 each have two passes, in the order the night
took them: **D.3 (a)** the harness arms, **D.4 (a)** the failure mode read off
the code, then **D.3 (b)** Ryan's spoken turns and **D.4 (b)** his live unplug.
The (b) passes are the record; the (a) passes are kept for what they show about
contention and about the code, and are marked where they are superseded.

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
is carried into D.4 (a).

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
per reply and closed at `audio.end` (D.4 (a) explains). Twelve further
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

### D.3 (a) Ten harness turns on the link — **done, twice; both arms are contended, and both are superseded by D.3 (b)**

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
read-only masked Pi journal. **One thing "on the link" does not cover in these two arms.** `bench/10/mic_feed.py`
runs on the GX10 and dials the brain over **loopback** —
`connect: ws://127.0.0.1:18800/v1/realtime?session=reachy&drive=1&speak=0`
(`turns/mic_feed.stdout.txt:2`) — so the harness's *input* half never touches
the head link at all. What crosses the link in these arms is the TTS audio out
to the robot (D.3.3) and the robot's own two sockets. `send → first delta` and
everything upstream of it are loopback numbers here. D.3 (b) does not have this
problem: Ryan's speech comes up the robot's own `CortexSttClient` socket, which
is on the link.

**The mind loop was on and stayed on** (`LOOP=1
YIELD=1`, `/health.mind.enabled true`) for the whole of both arms, exactly as
the brief requires; its holds and the robot's own ambient turns were live
throughout — and so, it turned out, was another of this session's agents' load on the same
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

**And another of this session’s agents was on the box.** Discovered after the arms, checking
`git status`: a second agent of this session on `gx10-1` (pid 43442, `claude --resume`,
started 2026-09-06 05:56:59) was running **task 14 Part F.6's cancellation
probe and the live contract smoke test against the same Tier A and Tier B
engines throughout**, and committed `baf8e15 "Task 14 review fixes"` at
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
arms. This agent had started on the assumption that the box was its own and
that HEAD was `f287ace` with a clean tree; neither was true. **Nothing was done about it**: the
other agent was not interrupted and none of its files were touched.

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

| | **task 13 check 1** (as it will run) | **task 14 Part F** | **D.3 (a) arm 1, link** | **D.3 (a) arm 2, link** |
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
| **another agent's Tier A/B requests inside the window** (invisible to the ledger) | 0 | 0 | **3** priority-1, 300-token | **4** live-smoke, 20-token × 2 tiers |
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
busy, the mind loop's straddle (Part F's finding) was live, and **a second agent
of this session was putting priority-1 Tier A load on the same engines from
outside the brain**, where the ledger cannot see it. What *can* be said cleanly:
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
| D.3 (a) arm 1 | **link** | 4 | 418 | 0.72 | **23.0 / 71.2** | 2.5 | 1,719 / 3,735 |
| D.3 (a) arm 2 | **link** | 7 | 4,728 | 0.27 | **66.9 / 81.4** | 4.1 | 3,726 / 5,901 |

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

### D.4 (a) The failure mode read off the code, and what Ryan's unplug should show — **a prediction, written before the unplug; superseded by D.4 (b)**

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

**Both are done now**, on 2026-09-07 between 02:59Z and 03:05Z, and the two
sections that follow record them. The unplug did **not** reproduce the sequence
predicted above — see D.4 (b) for why, and for what
the 02:54:45Z brain restart in the same journal did confirm.

### D.3 (b) Ryan's spoken turns, 2026-09-07 — **done; these are the record for the link**

Worked 03:02Z–03:30Z on `gx10-1`, **read-only**: nothing was restarted, deployed,
killed or sent to the robot; every python is `uv run` (uv 0.12.9, python 3.12.14);
the store was opened `mode=ro`; the Pi was touched only by `ssh pollen@10.0.0.43`
reads. Repo HEAD `1d8e530`. Raw evidence:
**`bench/15/partD/20-d3-ryan-turns.md`** (produced by
**`bench/15/partD/20-ryan_turns.py`**) and the masked journal
**`bench/15/partD/21-d3-pi-journal-masked.txt`**.

| | |
|---|---|
| the turns | **21 of Ryan's own spoken turns**, session `reachy`, 02:59:13Z–03:04:57Z, on the head link |
| window | 02:54:45Z (a brain restart, below) to a **03:05:00Z cutoff this agent chose**; the conversation was still going at the cutoff and later turns are deliberately out of the table |
| brain | `brain.service`, **restarted at 02:54:45.23Z by `systemctl`** (clean stop/start, not a crash), `MainPID=1921923`, `NRestarts=0`, `ActiveEnterTimestamp 02:54:45Z`. Not this agent's restart; recorded because it resets every counter below |
| robot | `rrrobot 0.2.565`, unchanged; both sockets on `192.168.88.1` |
| Pi journal | `uv run python bench/10/pi_summary.py --ssh --since @1788749640 --until @1788750360 --journal-out bench/15/partD/21-d3-pi-journal-masked.txt`, 3,023 lines. **`mask_secrets` replaced 1 URL query secret at capture; the file's own check reports 0 unmasked `token=`** (the one occurrence reads `?token=<REDACTED>`) |
| Part E | **another agent was pulling camera frames over the same link throughout**, and 8 of the 21 turns spoke through one of its windows. Its files were read, never written |

**How these are told apart from the harness's turns.** `bench/10/mic_feed.py`
dials `/v1/realtime?session=reachy&drive=…` itself, so in D.3's arms the *mic*
`turn_marks` row carries `drive=1`, `driven=0`, **a `run_id`**, and one
socket id for the whole arm (arm 2: `3e8401b5`, on 7 of its 17 rows —
`bench/15/partD/turns/chain.json`). Ryan's turns come up the robot's own
persistent `CortexSttClient` socket: **every** mic row here is
`drive=false, driven=false, run_id=null, socket_id=3d58db93` (22 rows in the
window, 18 `speech_end` and 4 `commit`, one socket for the whole session), and the spoken row is a separate `driven=true`
row on a per-reply socket. No `mic_feed.py` process was running. The mic row is
therefore paired to its reply **by time**, not by run id — the worst pairing in
the table is **62 ms** and none is outside 200 ms.

#### D.3.5 Per turn

`eos>final` is the mic row's own chain; `TTFT` is `runs.ttft_ms`;
`eos>1st audio` and `total` are the driven row's marks re-based on the mic row's
`anchor_ts`; `underruns`, `behind` and `chunks` are the Pi's `ws-speak summary`
joined by run id; `behind %` is `behind_ms` over the reply's own wall, the same
normalisation D.3.3 used.

| # | turn (UTC) | run | state | anchor | STT text | eos>final s | TTFT s | eos>1st clause s | **eos>1st audio s** | 1st clause>audio s | total s | underruns | behind % | chunks | prompt / cached | Part E pull |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 02:59:13.358 | `r882ae001b3f4` | FINAL | speech_end | "Hi Richie." | 0.405 | 0.212 | 1.784 | **2.970** | 1.186 | 3.92 | 1 | 30.6 | 66 | 17,445 / 17,248 | none |
| 2 | 02:59:21.361 | `r171fc7dc07cf` | FINAL | speech_end | "What are you up?" | 0.396 | 0.220 | 1.319 | **2.199** | 0.880 | 10.56 | 1 | 34.5 | 234 | 19,024 / 18,816 | none |
| 3 | 02:59:32.374 | `r15686f9ff727` | FINAL | speech_end | "Okay, that's good." | 0.399 | 1.659 | 6.245 | **8.274** | 2.029 | 11.72 | 0 | 0.0 | 136 | 20,694 / 20,384 | none |
| 4 | 02:59:46.339 | `r3186d171c539` | ABORTED | speech_end | "No, I'm I've had a few tomatoes" | 0.398 | 0.609 | - | **-** | - | - | - | - | - | - | none |
| 5 | 02:59:48.239 | `r40a74eb0d22a` | FINAL | speech_end | "If you leave some. I'll eat" | 0.477 | 3.656 | 5.635 | **6.513** | 0.877 | 13.58 | 0 | 41.8 | 254 | 22,421 / 21,952 | none |
| 6 | 03:00:03.974 | `rc1824462a1a8` | FINAL | speech_end | "Yes, re you're gonna get tomatoes." | 0.395 | 0.430 | 1.994 | **2.863** | 0.869 | 14.65 | 1 | 24.1 | 446 | 25,503 / 25,088 | none |
| 7 | 03:00:27.559 | `r842b4fdb80f5` | FINAL | speech_end | "Did you say that you're a vegetable adjacent robot?" | 0.408 | 0.777 | 6.277 | **7.639** | 1.362 | 23.50 | 2 | 67.0 | 690 | 27,074 / 26,656 | link-5fps |
| 8 | 03:02:25.284 | `r427a7b6a1046` | FINAL | commit | "Hi." | 0.047 | 0.211 | 0.478 | **1.356** | 0.878 | 7.42 | 2 | 73.4 | 198 | 17,448 / 17,248 | link-10fps |
| 9 | 03:02:43.349 | `ra0aabbe1298d` | FINAL | commit | "You're kind of echoing again." | 0.054 | 0.292 | 1.046 | **1.916** | 0.870 | 4.96 | 1 | 29.2 | 154 | 19,105 / 18,816 | link-15fps |
| 10 | 03:02:50.377 | `r886e81ec1b5a` | FINAL | speech_end | "Yeah, if it's just me maybe cause my door's open." | 0.460 | 2.030 | 4.309 | **5.179** | 0.870 | 16.38 | 1 | 25.3 | 492 | 20,780 / 20,384 | link-15fps |
| 11 | 03:03:14.006 | `r530dc4fe248f` | FINAL | speech_end | "No wait'." | 0.406 | 0.236 | 0.868 | **1.939** | 1.071 | 2.89 | 4 | 0.0 | 32 | 22,149 / 21,952 | link-15fps |
| 12 | 03:03:17.403 | `r9a2c679abb37` | ABORTED | speech_end | "Saying the same things that. or." | 2.400 | - | - | **-** | - | - | - | - | - | - | link-15fps |
| 13 | 03:03:24.451 | `rf380cf109331` | FINAL | speech_end | "It's not too bad." | 0.415 | 3.324 | 3.974 | **6.248** | 2.274 | 7.06 | 1 | 19.4 | 66 | 23,807 / 23,520 | link-15fps |
| 14 | 03:03:42.271 | `rb1eb7966687e` | FINAL | speech_end | "I don't think we get there yet." | 0.393 | 0.320 | 1.501 | **2.383** | 0.883 | 3.32 | 1 | 6.7 | 70 | 26,979 / 26,656 | link-15fps |
| 15 | 03:03:46.008 | `ra1529689ed20` | ABORTED | commit | "That's" | 0.041 | - | - | **-** | - | - | - | - | - | - | none |
| 16 | 03:03:49.446 | `r027a53035c4a` | ABORTED | speech_end | "I wonder if as we un" | 0.396 | - | - | **-** | - | - | - | - | - | - | none |
| 17 | 03:03:51.458 | `rc06b97ca1285` | FINAL | speech_end | "There's like a" | 0.420 | 0.611 | 1.524 | **2.286** | 0.762 | 3.48 | 2 | 0.0 | 110 | 28,526 / 28,224 | none |
| 18 | 03:04:34.366 | `rf211deeb8642` | FINAL | speech_end | "We've done everything we can access on this side." | 0.392 | 0.330 | 1.504 | **2.376** | 0.872 | 8.75 | 3 | 73.9 | 212 | 17,666 / 17,248 | wifi-10fps (Wi-Fi) |
| 19 | 03:04:49.619 | `r72dfffe26417` | ABORTED | speech_end | "We were just down there" | 0.397 | 0.222 | 0.736 | **1.622** | 0.885 | 2.51 | - | - | - | - | wifi-10fps (Wi-Fi) |
| 20 | 03:04:52.057 | `ra067df6ecf96` | ABORTED | speech_end | "At the inch of the yellow" | 0.409 | 2.228 | 3.137 | **4.008** | 0.871 | 4.95 | - | - | - | - | wifi-10fps (Wi-Fi) |
| 21 | 03:04:56.581 | `r6d6ae9f57de3` | FINAL | commit | "Building right." | 0.090 | 2.943 | 5.170 | **6.048** | 0.878 | 17.09 | 3 | 71.3 | 448 | 20,687 / 20,384 | none |

Turn 4 was superseded 1.9 s later by turn 5 and turns 12, 15, 16, 19, 20 the same
way — Ryan talking over the reply, `ABORTED` at equal priority, exactly the
mechanism D.3 (a) arm 2's turn 5 showed. **15 of 21 reached `FINAL`.** Turns 8, 9,
15 and 21 are anchored on **`commit`**, not `speech_end`: the brain ended those
by `partial_stall` rather than by VAD, and `commit` is end of speech *plus* the
~0.35 s hold, so their `eos>final` (0.041–0.090 s) is short by it and they are
**not one population** with the other 17 — `turn_chain.py`'s warning, obeyed.
The gate was `presence:no-perception rest:awake floor:solo` on **20 of 21** and
`floor:name` on the one that opened with "Hi Richie."

#### D.3.6 The percentiles, and the reference the brief asked for

| | **task 13 check 1** | **task 14 Part F** | **D.3 (a) arm 2 (harness, link)** | **D.3 (b) Ryan, link** | Ryan, `speech_end` rows only |
|---|---|---|---|---|---|
| when | 2026-09-06 20:49Z | 2026-09-07 00:37Z | 2026-09-07 02:12Z | **2026-09-07 02:59–03:05Z** | same |
| who spoke | `mic_feed` over `inputs.tsv` | same | same | **Ryan, live** | |
| turns / FINAL | 10 / 10 | 10 / 10 | 9 / 10 | **21 / 15** | 17 / 13 |
| **eos → first audio p50** | **3.338 s** | **4.631 s** | 14.756 s | **2.863 s** (n=17) | **2.970 s** (n=14) |
| eos → first audio p90 / max | 11.235 / 11.235 s | 19.717 / 19.717 s | 22.308 / 22.308 s | **7.639 / 8.274 s** | 7.639 / 8.274 s |
| eos → first audio min | 2.385 s | 3.172 s | 1.832 s | **1.356 s** | 1.622 s |
| first clause → first audio p50 | 0.918 s | 0.997 s | 2.773 s | **0.878 s** | 0.883 s |
| send → first delta (TTFT) p50 | 1.424 s | 1.765 s | 9.101 s | **0.609 s** (n=18) | 0.609 s |
| eos → final p50 | 0.393 s | 0.393 s | 0.421 s | **0.398 s** | **0.405 s** |
| total (eos → audio.end) p50 | — | — | 44.54 s | **7.420 s** | 8.750 s |
| underruns / chunks | 21 / 10,242 | 16 / 3,234 | 13 / 4,728 | **23 / 3,608** | |
| **underruns per 100 chunks** | **0.205** | **0.49** | **0.27** | **0.64** | |
| behind, % of the reply's own wall, p50 / p90 | — | 46.7 / 80.5 | 66.9 / 81.4 | **29.2 / 73.4** | |
| prompt / cached tokens p50 | 29,130 / 28,224 | 22,394 / 21,952 | 23,915 / 23,520 | **20,780 / 20,384** | |
| `brain.log` ERROR / Traceback / CRITICAL | 0 | 0 | 0 | **0** | |

**This is the first arm on the link that beats both references, and the reason
is not the link.** `eos → final` — the span that is almost pure brain — is
**0.398 s** against check 1's and Part F's 0.393 s and arm 2's 0.421 s: unchanged
to 5 ms, for the fourth time. What moved is everything downstream of the prompt:
Ryan's replies are short (32–690 chunks, p50 198) and his prompt is **20,780 /
20,384 cached** against arm 2's 23,915, so **TTFT p50 is 0.609 s against arm 2's
9.101 s** and `first clause → first audio` is back to **0.878 s**, inside
check 1's 0.918 s. The load that broke arm 2 — five ambient turns, four queued
admissions, another agent's priority-1 Tier A probes — is simply not here.
So the honest reading is the mirror of D.3.2's (the arms'): **the link did not make the turn
faster; the room got quiet and the replies got short, and `eos → final` proves
the brain did not change.** Against the brief's question, `eos → first audio` on
the head link with a live speaker is **2.863 s p50 / 7.639 s p90**, under check
1's 3.338 s and Part F's 4.631 s — but with 21 turns of unequal, unscripted
speech it is not a like-for-like replacement for either.

Underruns are the one number that is *worse*: **0.64 per 100 chunks** against
0.205 / 0.49 / 0.27 / 0.72 — inside arm 1's figure and above the rest. Four of
the 23 are on one 32-chunk reply (turn 11, `"Noted."`, 2.89 s), where four
underruns on 32 chunks is a start-up artefact, not a stream problem; drop that
turn and it is 19 / 3,576 = **0.53 per 100**.

#### D.3.7 Part E's frame pulls were live for 8 of the 21 turns, and cost nothing measurable

Part E's windows, read from `bench/15/partE/runs/*.summary.json` (that agent's
files, read only): `link-5fps` **03:00:31–03:01:30Z** (8.82 Mbps on the wire),
`link-10fps` **03:01:36–03:02:36Z** (19.91 Mbps), `link-15fps`
**03:02:42–03:03:42Z** (27.97 Mbps), and a Wi-Fi control `wifi-10fps`
**03:03:56–03:04:56Z** against `10.0.0.43`, which does not touch the link.

| | turns | eos → first audio p50 / p90 | eos → final p50 | total p50 |
|---|---|---|---|---|
| audio overlapping a pull **on the link** | **8** (7 with audio) | **2.383 / 7.639 s** | 0.406 s | 7.059 s |
| no pull on the link at the time | 13 (10 with audio) | 2.970 / 8.274 s | 0.397 s | 10.562 s |

**No penalty is visible**, and the split is too small and too confounded (the
long pre-unplug replies are all in the "no pull" half) to call it a benefit
either. What *can* be said flatly is that nothing broke: over the whole window
the Pi logged **0 `cortex stt send failed`** after the 02:54:47Z reconnect, **`dropped_total=0` on every `mic-health` line**, and no audio drop of any kind; the brain logged **0
ERROR/Traceback/CRITICAL** since the restart; and `ss` shows the same two peers
on the link now as at 02:54:48Z. A 28 Mbps camera pull and a 24 kHz TTS stream
coexisted on the link for a whole minute without either noticing the other.

### D.4 (b) The live unplug, 2026-09-07 — **done; this is the record, and it did not reach the failure mode**

Ryan pulled the cable and put it back. Full record:
**`bench/15/partD/22-d4-outage.txt`** (both ends' carrier evidence, both sockets,
the Pi's app log and Part E's frame trace). Everything below is read-only; no
`sudo` was used or needed — `journalctl -b -k`, `journalctl -b -u
NetworkManager`, `dmesg -T` and `ip -s link` all answered on both machines.

**The outage was 3.292 seconds, and that is short enough that nothing in D.4 (a)'s
failure mode happened at all.**

| | |
|---|---|
| unplug | `Sep 07 03:00:59.965840 gx10-1 kernel: r8127: enP7s7: link down` |
| replug | `Sep 07 03:01:03.257873 gx10-1 kernel: r8127: enP7s7: link up`, with `NetworkManager[1702] device (enP7s7): carrier: link connected` in the same millisecond (03:01:03.257399) |
| **outage length** | **3.292 s** on the GX10's carrier; the robot's `eth1` carrier came back at **03:01:03.951Z** (`NetworkManager[746]`, Pi clock UTC+1 03:01→04:01), i.e. **3.985 s** measured GX10-down → robot-up |
| **detection, GX10 side** | **none.** No `/robot` disconnect, no `voice: socket closed`, no `connection closed` in `brain.log` between 03:00:50.651Z and 03:02:25.542Z |
| **detection, robot side** | **none.** Zero `BrainTransport reader ended`, zero `scribe stream closed`, zero `cortex stt send failed` in the whole 02:54:00–03:06:00Z journal outside the 02:54:45Z restart |
| **replug → `/robot` reconnected** | **n/a — `/robot` never disconnected.** `robot robot-3f75cb70` has been connected since 02:54:48.322Z and `ss -tnp` still shows `192.168.88.1:18792 ← 192.168.88.2:55502`, the same peer port the brain accepted then |
| **replug → STT reconnected** | **n/a — the scribe socket never closed.** `voice: STT session 1` opened 02:54:47.340Z; `192.168.88.1:18800 ← 192.168.88.2:53850` is still the same peer port |
| **replug → first TTS success** | the next per-reply TTS socket was accepted at **03:02:25.542Z**, `+82.284 s` after carrier-up — but that is bounded by **Ryan's silence**, not by the link. The first successful payload of any kind across the link after the replug is Part E's frame at **03:01:04.252Z, +0.995 s** |
| **did the 30 s cap bite** | **no.** `_reconnect_with_backoff` never ran: zero attempts, so the backoff never left zero, let alone reached 30 s |
| carrier counters | both ends `carrier_changes 6, up 3, down 3`; `enP7s7` `rx_errors 0 tx_errors 0 tx_dropped 21` (20 at 02:32Z, so **+1** across the unplug); `eth1` `rx_dropped 391 tx_dropped 109`, no baseline |

**Why nothing noticed.** Both URLs are literal addresses on interfaces whose
profiles are `ipv4.method manual`, and NetworkManager **did not deactivate
either profile**: there are **zero** `state change` lines on either end since
02:55, `enP7s7` still holds `192.168.88.1/24` on the same
`ActiveConnection/30`, and `eth1` still holds `192.168.88.2/24`. The addresses
and routes therefore never left, and both TCP connections simply retransmitted
across the gap and carried on. `websockets` 15.0.1's `ping_interval=20 s /
ping_timeout=20 s` — D.4 (a)'s "up to ~40 s on an idle socket" — never came near
firing on a 3.3 s hole. *(Why NM rode it out without a state change is not
verified here: NM 1.46 logged nothing at all on the down edge, on this unplug or
on the 2026-09-06 23:51 one, so its carrier grace is inferred from the absence
of lines, not read from a setting.)*

**So D.4 (a)'s written prediction is neither confirmed nor refuted by this unplug.**
Not one item on its list — the addresses vanishing, `retrying in 1s, 2s, 4s, 8s,
16s, 30s`, all speech lost, a new `robot robot-<newid>` — occurred, because the
premise (an outage long enough to be noticed) did not. What the same journal
*does* carry is a **second natural experiment on the same three sockets**: the
02:54:45.23Z `systemctl` restart of `brain.service`, which reproduces D.4 (a)'s
reading of the code to the millisecond —

| socket | closed | first attempt | reconnected | interval logged |
|---|---|---|---|---|
| scribe (`CortexSttClient`, 18800) | 02:54:45.292Z | 02:54:45.296Z, `ECONNREFUSED` | **02:54:47.308Z, +2.016 s** | "retrying in 2s" — the flat 2 s |
| `/robot` (`BrainTransport`, 18792) | 02:54:45.294Z | 02:54:46.305Z, `ECONNREFUSED` | **02:54:48.330Z, +3.036 s** | "retrying in 1s" — the first step of 1 s doubling to 30 s |

— with **62 `cortex stt send failed: CortexSttClient not started`** in the 2.0 s
the scribe was down, i.e. every mic chunk in an outage dropped and not buffered,
exactly as D.4 (a) said and as the D.1 restart showed. **The cap is still
unmeasured**, and so is the `ENETUNREACH`/`EADDRNOTAVAIL` replug race Part B
warned about: reaching either needs an outage longer than NetworkManager's
carrier grace, so that the profile actually deactivates and the address goes
away. A ~30-second pull would do it.

**The one turn Ryan spoke into the gap, and what happened to it.** The Pi's VAD
logged `User stopped speaking (duration=1.60s)` at **03:01:03.383Z**, inside the
outage. No `scribe-final` followed it, no run was created, no reply was spoken —
there is a **117.7 s** hole between the `scribe-utterance gap_s` of the turn
before (03:00:27Z) and the one after (03:02:25Z). **The link did not eat it.**
The Pi's own reason is in the journal three seconds later:
`transcription gated: no face detected (TRANSCRIBE_REQUIRE_FACE) — speech
ignored` at 03:01:06.583Z, after face track `fe4843` was evicted at 03:00:58Z
and before `ba200f` appeared at 03:01:06Z. *(That the face left the frame
because Ryan reached for the cable is the obvious reading and is not evidence;
what the journal says is that the face was gone and the speech was dropped for
that reason.)* Every mic chunk in that gap was captured (`dropped_total=0`)
and the STT socket was up the whole time.

**Part E's 5 fps pull is the third witness, and the only thing that actually
broke.** Its window straddles the outage, and its own row log
(`bench/15/partE/runs/link-5fps.jsonl`, read only) times it independently: the
GET issued at **03:00:59.201Z** was in flight when the carrier dropped and died
on its 4 s client timeout at 03:01:03.210Z — the run's single `errors: 1`; the
next GET, issued 03:01:03.210Z, completed at **03:01:04.252Z** with a 1,042.6 ms
RTT; the 25 requests behind it drained at ~15 ms each over the next 0.4 s, and
`schedule_late_ms_p95` for that run is **2,066 ms** against 0.0 for the 10 and
15 fps runs. The Pi logged the matching casualty at 03:01:04Z: a
`BrokenPipeError` out of `debug_api.py:_serve_camera_jpeg` writing to
`('192.168.88.1', 40584)`, the abandoned connection. **A 3.3 s carrier loss cost
one camera frame, one broken pipe and about a second of pull backlog, and cost
the voice path nothing at all.**

## Part E: the camera over the link

**Written by a third agent of this session, 2026-09-07 02:55Z to 03:22Z, on `gx10-1`, boxed to
90 minutes.** The block the first session recorded above is gone: both ends took
static IPv4 in Part D, and the first thing this agent did was confirm that
`GET http://192.168.88.2:8765/camera/latest.jpg` answers **200 `image/jpeg`,
252 347 B, 17.8 ms total, 1.5 ms connect** over the link, and that the daemon's
`:8000/api/camera/specs` answers over it too (`bench/15/partE/07-link-reachability.txt`).
Everything below is over the link at `192.168.88.2` unless it says Wi-Fi.

> **The first agent's placeholder, kept because it is the before-picture.**
> It recorded that "neither the Reachy daemon (`:8000`) nor `rrrobot`'s debug
> API (`:8765`) can be reached over the link at all" — both bind `0.0.0.0`,
> IPv4 only, and the link had no IPv4 address — and, for scale, the same pull
> over Wi-Fi in Part C: "45 frames of about 235 KB each make 10 MB in ~2.45 s,
> i.e. **4.3 MB/s and about 54 ms per frame round trip**, against 11.6 MB/s for
> a single bulk stream on the same path — so that path is request latency and
> CM4 JPEG encode, not bandwidth, exactly as task 07 concluded." Part D's static
> addresses removed the block; E.2 below re-measures that 54 ms as 51.7 ms p50
> on Wi-Fi and 21.1 ms p50 on the link.


### Header for the Part E agent

| | |
|---|---|
| worked | 2026-09-07 **02:55:50Z**, first command, to **03:22Z** — **26 minutes** of the brief's 90-minute box; the 75-minute stop-measuring mark was never reached, and the spare time went into the 180 s confirmation run and reading the brain's own log |
| repo HEAD at the start | **`1d8e530`** "brain-core §8: the summariser's silence-deferred fold…" — **not** the `14e4c31` the brief named; the planning session had committed since. Two untracked `bench/15/partD/20*`,`21*` files from a fourth agent of this session were present and were left alone |
| brain | `brain.service` `active`, `MainPID=1921923`, `NRestarts=0`, **`ExecMainStart 02:54:45Z`** — i.e. it was restarted 65 s before this agent's first command, by something that was not this agent. Not touched here |
| robot | `rrrobot 0.2.565` running, `RRRobot` source `487a4db`, read-only over `ssh pollen@10.0.0.43` (Wi-Fi) throughout. **Nothing was written to the robot**: only `GET`s of the camera routes over the link, and read-only `ssh` (`ps`, `cat`, `ls`, `v4l2-ctl` queries, `gst-inspect-1.0`, `top -b`, `journalctl`) |
| Ryan | **speaking to the robot through the whole hour** — twelve `ws-speak` replies land inside the five measurement windows, and the journal shows live STT (`commit-gate`, `transcription gated`), so every number below is under real audio load, not on an idle robot |
| GX10 | DGX OS / Ubuntu 24.04.4 aarch64, kernel `6.17.0-1032-nvidia`, NVIDIA GB10, driver **580.173.02** |
| Pi | Debian, kernel `6.12.62+rpt-rpi-v8`, `v4l2-ctl` present, **GStreamer 1.26.2**, clock UTC+1 |
| tooling | `uv` 0.12.9, python 3.12.14; `Pillow` (via `uv run --with pillow`), `av` 18.1.0, `PyNvVideoCodec` 2.2.2 — all in throwaway `uv` environments, nothing installed into system Python and no system package installed |
| raw output | `bench/15/partE/` (`01`–`16`, `README.md`, `pull_frames.py`, `run_window.sh`, `nvdec_probe.py`, `runs/`). Frames and the synthetic clip are **not** in the repo — see "Archived off-repo" at the end of this Part |

---

### E.1 Scoping: how the camera is actually served today

The single most important finding, and it is not what `REWRITE-PLAN.md` 3.2
assumes: **the Reachy daemon does not own the camera any more, and there is no
daemon camera pipeline to tee off.**

```
$ ps -eo pid,ppid,etime,pcpu,cmd            # bench/15/partE/01-pi-processes.txt
356899     1  58:39  39.2  python -u /opt/reachy_overrides/daemon_main.py \
                            --wireless-version --no-wake-up-on-start --no-media
356974  356899  58:26  58.2  /venvs/apps_venv/bin/python -u -m rrrobot.main
357020  357011  58:10  48.6  .../rrrobot/coral/sidecar.py … yolov8n-face_320_edgetpu.tflite
357025  356974  58:10  15.9  rrrobot spawn (audio)
357011  356974  58:15   3.8  rrrobot spawn (vision)
```

`--no-media` is set deliberately by `/opt/reachy_overrides/daemon_launcher.sh`
(`bench/15/partE/15-pi-daemon-launcher.txt`), whose own comment says it: *"the
daemon does NOT own the camera/mic/WebRTC. rrrobot owns the camera in-process
(camera_pipeline.py, RRROBOT_OWN_CAMERA=1)… This removes the daemon's camera
pipeline entirely — no tee/IPC, no camera grab at boot."* The systemd drop-in
`/etc/systemd/system/reachy-mini-daemon.service.d/override.conf` sets
`REACHY_CAMERA_MODE=R2304x1296at30fps` and replaces `ExecStart` with that
launcher.

**The pipeline that exists** is one `Gst.parse_launch` string built in
`RRRobot@487a4db robot/src/rrrobot/camera_pipeline.py:321-358`, inside
`rrrobot.main` (pid 356974). Reconstructed from the source and the constants at
`:77-100`:

```
libcamerasrc af-mode=continuous
  ! video/x-raw,format=YUY2,width=2304,height=1296,framerate=30/1
  ! tee name=cam
  cam. ! queue leaky=downstream max-size-buffers=2 ! identity drop-probability=0.333
       ! v4l2convert … ! video/x-raw,format=BGR,width=320,height=180
       ! appsink name=lores_sink   drop=true max-buffers=1 sync=false     (20 fps cap, tracker)
  cam. ! queue leaky=downstream max-size-buffers=2 ! identity drop-probability=0.500
       ! v4l2convert … ! video/x-raw,format=I420,width=1920,height=1080
       ! v4l2video31jpegenc name=jpeg_enc ! image/jpeg
       ! appsink name=jpeg_sink    drop=true max-buffers=1 sync=false     (15 fps cap, /camera/latest.jpg)
  cam. ! queue leaky=downstream max-size-buffers=2 ! identity drop-probability=0.167
       ! v4l2convert … ! video/x-raw,format=BGR,width=960,height=540
       ! appsink name=hd_sink      drop=true max-buffers=1 sync=false     (25 fps cap, ASD mouth crop)
```

So: **GStreamer, `libcamerasrc`, in `rrrobot`'s own process, with a three-way
`tee` and plain `appsink`s** — no v4l2 capture by hand, no `picamera2`, and no
IPC. Scaling is hardware (`v4l2convert` → `bcm2835-codec`), JPEG compression is
hardware (`/dev/video31`, `bcm2835-codec-encode_image`, exposed to GStreamer as
`v4l2video31jpegenc`), and DMABUF import is on so the tee's ISP buffers are not
copied.

**The JPEG route.** `GET :8765/camera/latest.jpg`, served by `rrrobot`'s stdlib
`ThreadingHTTPServer` debug API (`debug_api.py:451-452` → `_serve_camera_jpeg`
at `:216`). Its fast path is `cam.get_latest_jpeg()` (`:227`) — the bytes the
hardware encoder already produced — and the response carries
`ETag: "<salt>-j<seq>"` where `<seq>` is that encoder's capture sequence number
(`:230`); the software `cv2.imencode` path at `:271` is the fallback for an
older daemon and is **not** in use (every ETag this agent saw carried the `j`
prefix). Measured headers, `bench/15/partE/08-jpeg-headers.txt`:

```
HTTP/1.0 200 OK
Server: BaseHTTP/0.6 Python/3.12.12
Content-Type: image/jpeg
Content-Length: 251188
Cache-Control: no-cache
ETag: "6a9e1a48-j28437"
```

**No capture timestamp on the frame.** The JPEG's EXIF is a Broadcom TIFF block
with `ImageWidth/ImageLength/Model/XResolution/…` and an Exif IFD of
`ExifVersion/ComponentsConfig/FlashPixVersion/ColorSpace/PixelXDimension/
PixelYDimension` — **no `DateTime`, no `DateTimeOriginal`, no `SubSecTime`**
(`bench/15/partE/08-jpeg-headers.txt`). So the brief's fallback applies: per-frame
latency below is the **request round trip**, and the ETag sequence is used
instead as the frame-identity signal (fresh frame vs. the same frame served
twice).

**Is there an H.264 or RTP path with no patch? No.** Four independent checks:

| check | result | file |
|---|---|---|
| the daemon's own API surface | **98 routes**, and not one video route: `/api/camera/specs` is the only camera route at all; no `/stream`, no `/webrtc`, no RTSP, no RTP | `10-daemon-routes.txt` |
| the daemon's WebRTC branch | **deliberately `fakesink`ed.** `/opt/reachy_overrides/daemon_main.py:360-419` replaces `GstMediaServer._build_rpi_encoder_branch` with a `fakesink` because the Pi's `v4l2h264enc` cannot take the 2304x1296 sensor mode and its caps failure tore down the whole shared `tee` | `06-pi-daemon-override.txt` |
| the daemon runs `--no-media` | so `GstMediaServer` is never constructed at all — the fakesink patch is now moot, and there is no daemon pipeline of any kind | `15-pi-daemon-launcher.txt` |
| `rrrobot`'s own pipeline | three branches, all above; **no H.264 branch, no RTP payloader, no network sink** | `camera_pipeline.py:344-358` |

**What can be measured without patching:** exactly the JPEG pull (E.2), plus CM4
CPU, plus the app's own camera-consumer health from its journal counters. That
is what E.2 does.

**What needs a patch, and whose:** an H.264 branch. It is **not** Pollen's daemon
— that file is now irrelevant to the camera. It is **`RRRobot`'s own
`robot/src/rrrobot/camera_pipeline.py`**, one more `branch(...)` call at `:353`,
which is our code and Phase 5's body app. Details in E.3.

**What needs Ryan:** nothing for E.1 or E.2 as it turned out — but adding the
H.264 branch means a `make robot-deploy` of a modified `rrrobot`, i.e. an app
restart, which is his call and out of this task's scope by the brief.

---

### E.2 The no-patch measurement: JPEG frames over the link

`bench/15/partE/pull_frames.py`, driven by `run_window.sh`. Requests are issued
on a fixed schedule from one thread (a new TCP connection each time — the Pi's
`BaseHTTPServer` is HTTP/1.0 and closes); Pillow decoding runs on a 3-thread
pool so a slow decode cannot bend the request schedule. `decode_ms` is
`Image.open` + `load` only; `downscale_total_ms` is the whole of
`brain.tools.camera.downscale` — decode, `convert("RGB")`, LANCZOS to 640 px,
re-encode JPEG q80 — which is what the camera tool actually costs per frame.

60 s per window, back to back, `192.168.88.2` over the link; one Wi-Fi arm at
10 fps to `10.0.0.43` for comparison. `top -b -d 5` sampled the CM4 over Wi-Fi
ssh during each window, so the sampler never rode the link being measured.

#### The table

| | requested fps | **achieved fps** | **fresh-frame fps** (unique ETag) | RTT **p50** | RTT **p95** | RTT max | TTFB p50 | frame size p50 | on-the-wire | errors |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline (no pull) | — | — | — | — | — | — | — | — | — | — |
| **link 5 fps** | 5 | **5.00** | 4.00 | **20.06 ms** | **31.86 ms** | 1042.6 ms | 6.92 ms | 230 485 B | 8.8 Mbps | 1 / 300 |
| **link 10 fps** | 10 | **10.01** | 6.19 | **21.06 ms** | **31.00 ms** | 235.5 ms | 6.69 ms | 248 814 B | 19.9 Mbps | 0 / 600 |
| **link 15 fps** | 15 | **15.01** | 6.76 | **21.09 ms** | **29.22 ms** | 41.9 ms | 6.78 ms | 237 079 B | 28.0 Mbps | 0 / 900 |
| **Wi-Fi 10 fps** | 10 | 9.94 | 4.52 | **51.72 ms** | **69.80 ms** | 2107.4 ms | 17.81 ms | 242 768 B | 19.1 Mbps | 4 / 600 |

Decode on the GX10, same windows:

| | **decode p50** | decode p95 | **downscale-to-640 total p50** | total p95 |
|---|---|---|---|---|
| link 5 fps | **4.32 ms** | 5.40 ms | **15.97 ms** | 17.70 ms |
| link 10 fps | **3.88 ms** | 4.57 ms | **15.21 ms** | 16.25 ms |
| link 15 fps | **5.17 ms** | 7.54 ms | **17.19 ms** | 30.75 ms |
| Wi-Fi 10 fps | 4.07 ms | 7.04 ms | 15.66 ms | 29.89 ms |

CM4 CPU, `top -b -d 5` per-process means over each window, first sample dropped
(`bench/15/partE/runs/cm4-cpu.txt`; percentages are of one core, the CM4 has
four):

| | system busy | daemon 356899 | **rrrobot.main 356974** | coral 357020 | rrrobot audio 357025 | rrrobot vision 357011 | sum |
|---|---|---|---|---|---|---|---|
| **baseline, no pull** | 46.5 % | 42.1 % | **61.0 %** | 48.4 % | 16.6 % | 3.7 % | 171.8 % |
| link 5 fps | 45.3 % | 41.6 % | **58.6 %** | 47.5 % | 16.0 % | 3.6 % | 167.3 % |
| link 10 fps | 45.9 % | 41.1 % | **62.1 %** | 47.4 % | 15.1 % | 3.7 % | 169.3 % |
| link 15 fps | 47.0 % | 42.4 % | **62.0 %** | 46.9 % | 16.3 % | 3.5 % | 171.1 % |
| Wi-Fi 10 fps | 48.2 % | 42.0 % | 61.7 % | 48.0 % | 16.7 % | 3.8 % | 172.2 % |

**Pulling 15 frames a second off the CM4 costs it about one percentage point of
one core.** That is the whole point of the hardware-JPEG branch: the frame is
already compressed and cached before the request arrives, so serving it is a
socket write. Every column above is inside the sample-to-sample spread of the
baseline.

#### Five things the table says

1. **The link is 2.5x better than Wi-Fi on the thing that matters.** 21.1 ms p50
   / 29.2–31.9 ms p95 against **51.7 ms p50 / 69.8 ms p95**, and the tails are a
   different species: the link's worst window had one 1.04 s outlier in 1 800
   requests, Wi-Fi had a 2.1 s outlier plus **four consecutive 4 s timeouts**
   (a ~16 s hole at t=19.9–31.9 s) in 600. Wi-Fi lost 4 frames; the link lost 1.
2. **The GX10 decodes far faster than the robot can produce.** 3.9–5.2 ms to
   decode a 1920x1080 JPEG, 15–17 ms for the whole camera-tool downscale. The
   round trip is four to five times the decode.
3. **The frame rate ceiling is the CM4's JPEG branch, not the link.** Requested
   15 fps was *delivered* 15.01 times a second, but only **6.76 fresh frames a
   second**: 495 of 900 responses repeated the previous ETag. The robot's own
   journal agrees exactly — `jpeg_sink` logs **6.9 to 9.3 Hz** in every window
   including the baseline, against the 15 fps the branch is configured for
   (`camera_pipeline.py` `jpeg_fps=15.0`). Polling faster than ~8 Hz buys
   nothing but bytes.
4. **Bandwidth is not close to being the constraint.** 28.0 Mbps at 15 fps
   against Part C's 147–178 Mbps on this link.
5. **Round trip against the plan's budget.** `REWRITE-PLAN.md` 3.2 budgets 100
   to 150 ms round trip for the gaze loop. Frame-fetch-plus-decode on the link is
   **21.1 + 15.2 ≈ 36 ms p50, ≈ 47 ms p95** — a quarter of the budget, on
   1080p MJPEG-by-polling, with no H.264 anywhere. What the budget does *not*
   cover, and what E.3 is about, is that the fresh-frame rate is 6.8 fps and the
   frame's own age (encode-to-request) is unmeasurable without a timestamp.

#### Did the app's own camera consumers stay healthy? Yes

From the robot's journal for the same five windows
(`bench/15/partE/runs/health-by-window.txt`, journal masked before it touched
disk with `bench/10/pi_summary.mask_secrets`, **0 unmasked `token=`**):

| | camera-tick Hz | lores_sink Hz | **jpeg_sink Hz** | hd_sink Hz | inference ms/frame |
|---|---|---|---|---|---|
| baseline | 24.4 | 15.5 | **7.9** | 25.9 | 57.8 |
| link 5 fps | 24.5 | 15.0 | **8.3** | 24.4 | 58.8 |
| link 10 fps | 24.4 | 14.5 | **8.2** | 25.4 | 60.6 |
| link 15 fps | 24.5 | 16.0 | **7.9** | 24.5 | 62.8 |
| Wi-Fi 10 fps | 24.4 | 15.8 | **8.0** | 25.4 | 58.2 |

(medians of the app's own 5-s and 10-s counters.) The tracker's 320x180 stream,
the ASD 960x540 stream and the 24 Hz camera worker tick are flat across every
window. The one drift is **face inference: 57.8 → 62.8 ms/frame median at 15 fps,
+8.6 %** — small, monotonic in pull rate, and the only sign in the whole record
that the pull is felt at all. `dropped_total` on the mic stayed 0; `asyncio_q`
stayed 0.

Two error classes appeared in the windows and neither is caused by the pull in a
way this record can prove:

* `rrrobot.camera_worker: Camera worker tick error: v must be in [0, 1296], got
  0.0` (`AssertionError` out of `look_at_image`) — **6 occurrences, all inside a
  2-second burst at 04:00:54–04:00:56 Pi time**, inside the 5 fps window. The
  same assertion fires **12 times in the preceding hour**, i.e. it is a
  pre-existing app bug that fires in bursts when a face reaches the frame edge,
  and half of the hour's bursts happened to land in our five minutes. Recorded,
  not attributed.
* `BrokenPipeError: [Errno 32] Broken pipe` out of `socketserver.py:845
  self._sock.sendall(b)` — **twice**, at 04:01:04 and 04:04:43 Pi time. That is
  the debug API failing to finish writing a JPEG to a client that walked away,
  and the clients that walked away were **ours**: both follow this agent's own
  4 s `urllib` timeouts. It is our tool's footprint on the robot's log, and it is
  harmless — the handler thread dies, the next request is served.

#### The audio side, which the brief asked to watch

The adapter shares a USB 2.0 bus with the Reachy's audio device, and Ryan was
talking to the robot throughout. Per-window from `mic-health` and `ws-speak`
(`bench/15/partE/runs/audio-effects.txt`):

| | mic `dropped_total` | mic `input_overflow_total` | callback gap max | `adc_latency_max` | TTS `underrun_chunks` per reply |
|---|---|---|---|---|---|
| baseline (03:00:03–03:00:31) | **0** | **0** | 64 ms | 64 ms | 0, 1 |
| link 5 fps | **0** | **0** | 64–66 ms, **one 126 ms** at 04:01:08 | 64 ms, one 128 ms | 2 |
| link 10 fps | **0** | **0 → 14** (see below) | 64–65 ms, **one 130 ms** | 64 → **156 ms**, then 92 ms | 2 |
| link 15 fps | **0** | 14 (flat) | 64–65 ms | 92 ms | 1, 1, 4, 1 |
| Wi-Fi 10 fps | **0** | 14 (flat) | 64 ms | 92 ms | 1, 2, 3 |

**The one real audio-side effect in the record**: in the single 5-second
`mic-health` sample ending **04:02:38.397 Pi time (= 03:02:38Z)**,
`input_overflow_total` stepped **0 → 14** (`last5=14`), `emitted` for that
5 s dipped 156 → **141** buffers, the callback gap max went 65 → **130 ms**, and
`adc_latency_max` went 64 → **156 ms and then stayed at 92 ms for the rest of the
hour**. That sample covers 03:02:33Z–03:02:38Z, which is **the last 3 seconds of
the link-10 fps window plus the 2-second gap after it** — i.e. right at the
window boundary, where the puller was tearing down its connection pool and the
`top` ssh session was ending. It happened **once**, never repeated at 15 fps (a
50 % heavier pull), and `dropped_total` never left 0, so no microphone audio was
actually lost. It is recorded as a real observation and an unproven attribution:
14 ALSA input overflows and a permanent 64 → 92 ms step in reported ADC latency
coincident with the end of a 10 fps pull.

Everything else on the audio side is clean: **`dropped_total` 0 in all 66
samples**, `asyncio_q` 0 throughout, **zero STT send failures**, zero
`reconnect`, zero `disconnected`, one `transcription gated: no face detected`
(normal). TTS `underrun_chunks` ran 0–4 per reply *including at baseline* and
shows no trend with pull rate; the same replies show `behind` of 0–15 182 ms,
which task 15 Part D.3.3 already established is decode-bound, not network-bound.

#### The confirmation run: 10 fps for three minutes

Because the overflow step above was the one loose thread, the 10 fps window was
re-run at **three times the length** (`link-10fps-repeat180`, 03:16:28Z–03:19:28Z,
`bench/15/partE/runs/link-10fps-repeat180.summary.json`, health in
`repeat-health.txt`):

| | 60 s run | **180 s re-run** |
|---|---|---|
| requests | 600 | **1 800** |
| errors | 0 | **0** |
| achieved fps | 10.01 | **10.00** |
| fresh-frame fps | 6.19 | 6.06 |
| RTT p50 / p95 | 21.06 / 31.00 ms | **20.90 / 30.52 ms** |
| RTT max | 235.5 ms | **45.22 ms** — no outlier at all in three minutes |
| mic `dropped_total` | 0 | **0** |
| mic `input_overflow_total` | 0 → 14 | **14, flat across all 43 samples — not one new overflow** |
| `jpeg_sink` / `lores_sink` / `hd_sink` Hz | 8.2 / 14.5 / 25.4 | 7.7 / 15.3 / 24.8 |
| error-ish journal lines | 3 | **0** |
| CM4 system busy / `rrrobot.main` | 45.9 % / 62.1 % | **46.1 % / 62.0 %** (37 samples) |

**So the 14 overflows did not recur**, under a pull three times as long at the
same rate. Combined with their absence at 15 fps, the fair reading is that they
were not caused by the pull; they are left in the record as an observation with
a timestamp rather than as an effect. The re-run also gives the longer-horizon
point the 60 s windows could not: **1 800 consecutive requests, zero failures,
a 45 ms worst case.**

One GX10-side drift is worth noting because it is *not* the robot: decode rose
from 3.88 ms p50 to **7.11 ms** and the full downscale from 15.21 ms to
**30.06 ms** between the two runs, with the robot's own counters flat. That is
load on this box, not on the link or the CM4, and it is a reminder that the
camera tool's cost is measured on a shared machine.

The **brain's** side is clean. `journalctl --user -u brain.service` is the wrong
place to look — it holds 5 lines in half an hour, because the brain logs to
`~/.local/state/hexapod/log/brain.log`. That file carries **766 lines across the
five 60 s windows and the 180 s re-run**, and in those lines: **zero `ERROR`,
zero `WARNING`, zero mentions of `camera`, `underrun` or `disconnect`**, and no
`turn_mark` rows (none of Ryan's turns in this stretch went through the harness's
ledger). So there is no brain-side sign of the pull at all
(`bench/15/partE/16-brain-log-window.txt`).

---

### E.3 H.264: the number could not be taken, and here is exactly what it needs

E.1 settled the condition: **the robot exposes no H.264 and no RTP path without
a patch.** By the brief that ends E.3's measurement, and what follows is the
"exact list" it asks for instead — plus the one half of the number that could be
taken without touching the robot at all.

#### The GX10 half, measured

The decode side is not going to be the problem, and it is worth having the number
before Phase 5 designs around it. `bench/15/partE/nvdec_probe.py` encodes a
synthetic 60 s 1280x720p15 H.264 elementary stream on the GX10 with libx264 shaped
like what the CM4 encoder would emit (baseline profile, **`bf=0`** — the CM4
encoder reports `video_b_frames min=0 max=0`, so no B-frame reordering delay
exists on that path at all — `g=60`, 4 Mbps, achieved 4.29 Mbps), then decodes it
through **NVDEC** with `PyNvVideoCodec` 2.2.2 at `DisplayDecodeLatencyType.LOW`:

| | value |
|---|---|
| frames | 900 |
| wall | 2.138 s |
| **throughput** | **421 fps** (28x real time for 15 fps) |
| first frame (decoder session warm-up) | 78.98 ms |
| **per-frame decode p50** | **2.363 ms** |
| per-frame decode p95 | 3.768 ms |
| per-frame decode max | 7.699 ms |

NVDEC on this GB10 reports H.264 8-bit 4:2:0 **supported**, 48x64 to 8192x8192,
one decoder engine (`bench/15/partE/14-gx10-nvdec-caps.txt`). Against
`REWRITE-PLAN.md` 3.2's 100–150 ms budget, **the GX10's decode is 2.4 ms** — 2 %
of the low end. The clip is synthetic, so this is the decode floor for that
geometry, not an end-to-end number.

**But NVDEC is not reachable by the obvious routes on this box, and Phase 5 must
know that** (`bench/15/partE/12-gx10-nvdec.txt`): `libnvcuvid.so.580.173.02` and
`libnvidia-encode.so.580.173.02` are installed, but there is **no `ffmpeg` at
all**, **no NVIDIA GStreamer plugins** (`nvv4l2decoder`, `nvh264dec`, `nvdec`,
`vaapih264dec` and even `avdec_h264` all absent; only `rtph264depay` and `udpsrc`
are there), and the **PyPI `av` 18.1.0 wheel is software-only** — its codec list
is `h264` (libavcodec) and `h264_v4l2m2m`, with `drm` the only hardware device
type. The route that worked with no system package is **`uv run --with
PyNvVideoCodec`**, whose aarch64 wheel (25 MiB) installs and drives NVDEC
directly. Anything that wants NVDEC through GStreamer or PyAV on this box needs
a system package or a source build, and neither was done here.

#### The CM4 half: what a tee branch needs, precisely

**Which file.** Not Pollen's daemon — `--no-media` means there is no daemon
pipeline. It is **`RRRobot robot/src/rrrobot/camera_pipeline.py`**, one added
`branch(...)` in `_build_pipeline_str` at **`:344-358`**, alongside the three
that are there. `RRROBOT_OWN_CAMERA=1` and the launcher's `--no-media` are the
two switches that put it there (`daemon_launcher.sh`, "Revert the bypass: drop
`--no-media` here AND set `RRROBOT_OWN_CAMERA=0`").

**Which elements, and they are all present on the Pi**
(`bench/15/partE/05-pi-gst-elements.txt`, GStreamer 1.26.2):
`v4l2h264enc` **PRESENT** (rank primary+1, `Codec/Encoder/Video/Hardware`,
`/usr/lib/aarch64-linux-gnu/gstreamer-1.0/libgstvideo4linux2.so`),
`v4l2convert`, `rtph264pay`, `udpsink`, `v4l2jpegenc`, `libcamerasrc`, `appsink`
all present; `x264enc` absent, which is correct — software H.264 on a CM4 is not
the plan. The branch, following the shape of the existing JPEG branch:

```
cam. ! queue leaky=downstream max-size-buffers=2
     ! identity drop-probability=0.500                     # 30 fps source → 15 fps
     ! v4l2convert output-io-mode=dmabuf-import capture-io-mode=dmabuf
     ! video/x-raw,format=I420,width=1280,height=720
     ! v4l2h264enc output-io-mode=dmabuf-import extra-controls="controls,video_bitrate=4000000,h264_i_frame_period=15,video_gop_size=15"
     ! video/x-h264,level=(string)3.1,profile=(string)baseline
     ! rtph264pay config-interval=1 pt=96
     ! udpsink host=192.168.88.1 port=<p> sync=false
```

**Encoder capability, measured, not assumed** (`v4l2-ctl` on `/dev/video11`,
`bench/15/partE/11-pi-h264-encoder-limits.txt`):

| | |
|---|---|
| device | `/dev/video11`, `bcm2835-codec-encode`, driver `bcm2835-codec` 6.12.62, V4L2 M2M multiplanar |
| capture formats | **`H264`** and `MJPG` |
| **frame sizes** | **stepwise 32x32 to 1920x1920, step 2x2** |
| output formats | `YU12`/`NV12`/`I420`/`BGR3`/`YUYV`/… — the ISP's formats go in directly, no software convert |
| **bitrate** | 25 kbps to **25 Mbps**, step 25 kbps, default 10 Mbps, VBR and CBR |
| **B-frames** | `video_b_frames min=0 max=0` — **none, ever**. No reordering latency |
| GOP / I-period | default 60, settable 0…2^31 |
| level | up to **4** (default 4); QP 20…51 |

So the plan's "the CM4's hardware H.264 encoder tops out at 1920 wide" is
confirmed and slightly sharper: **1920x1920**, which means **both** the plan's
720p and 1080p rows fit, and the reason the SDK's WebRTC branch had to be
fakesinked was that it was fed the **2304x1296** full-sensor mode — 2304 > 1920 —
not that 1080p is out of reach. Feeding `v4l2h264enc` from a `v4l2convert` scaled
to 1280x720 or 1920x1080, exactly as the JPEG branch already does, avoids the
caps failure entirely.

**Expected CPU cost.** From the shape of the existing branch rather than from the
encoder docs, because the measurement was not takeable: the 1920x1080 hardware
JPEG branch, running at 8 Hz on the live pipeline through the same
`v4l2convert` + hardware codec + DMABUF import, is inside the noise of
`rrrobot.main`'s 61 % baseline (E.2's CPU table). A 1280x720p15 H.264 branch is
**fewer pixels per frame** (0.92 Mpx vs 2.07 Mpx), **fewer frames per second than
the tee already carries**, and lands on a *different* hardware block
(`/dev/video11` encode vs `/dev/video31` encode_image) while sharing the ISP
scaler. The honest expectation is single-digit percent of one core in
`rrrobot.main` plus the codec block's own time, and **it is an expectation, not a
measurement.**

**Does the branch wedge the shared pipeline? The historical answer is "it
depends which pipeline", and that is the finding.** `REWRITE-PLAN.md` 3.2 asks
this because it happened once. Both accounts are in the source:

* **On the daemon's pipeline: yes, it wedged.** `/opt/reachy_overrides/daemon_main.py:237-244`:
  *"adding this branch's `v4l2convert` + `v4l2video31jpegenc` to the daemon's
  live pipeline wedged the WHOLE shared pipeline (lores + full-res + jpeg all
  stopped delivering — sockets bound, zero frames)… Leave FALSE until the branch
  is validated"*, and `ENABLE_JPEG_BRANCH = False` to this day.
* **On `rrrobot`'s in-process pipeline: no, and it is in production right now.**
  `camera_pipeline.py:14-22`: *"The wedge is specific to the daemon's IPC-sink
  topology (multiple `unixfdsink`/`shmsink` wait-for-connection sinks); an
  in-process pipeline with plain appsinks does not have it (verified standalone:
  2304x1296 → tee → [lores + hardware-JPEG] runs clean)."* E.2 measured that
  claim from the outside: a three-branch tee including a hardware-encoder branch,
  `jpeg_sink` at 7.9–8.3 Hz and `lores_sink` at 15–16 Hz and `hd_sink` at
  24–26 Hz, flat under a 15 fps external pull, for an uninterrupted hour.

So the plan's fear is **specific to the architecture the plan assumed**, and that
architecture is gone. The tee branch goes into our own pipeline, which has
already survived exactly this kind of addition. That is a materially better
starting position than 3.2 records, and it is still **not** evidence that an
`v4l2h264enc` branch specifically runs clean — the encode block is a different
device and the only way to know is to add it and look.

**What Phase 5 has to do, in order:**

1. Add the branch above to `camera_pipeline.py` behind an env switch
   (`RRROBOT_H264_BRANCH`, default off), mirroring `ENABLE_JPEG_BRANCH`'s
   caution.
2. `make robot-deploy` and restart the app (Ryan's call, app restart is routine).
3. Watch the three existing counters for a wedge: `lores_sink`, `jpeg_sink`,
   `hd_sink` Hz in the journal — E.2's table above is the before.
4. Time the encode side. There is no capture timestamp today; the branch should
   carry one (an RTP timestamp is native, or an SEI). Without it neither this
   task nor Phase 5 can separate encode latency from transport.
5. Decode on the GX10 with `PyNvVideoCodec` (2.4 ms/frame, measured) — **not**
   with GStreamer or PyAV, neither of which can reach NVDEC on this box without a
   system package.

**What was deliberately not done, and why.** A standalone
`gst-launch-1.0 videotestsrc ! v4l2h264enc ! fakesink` on the Pi would have
priced the encoder without touching `rrrobot`. It was **not run**: `v4l2h264enc`
and the live pipeline's three `v4l2convert` instances are the *same*
`bcm2835-codec` block, and the daemon's own history is a codec-branch addition
wedging a live pipeline. Spending the robot's working camera to save Phase 5 one
number is not a trade this task is allowed to make. The encoder's capabilities
were read instead, with `v4l2-ctl` queries that do not stream.

---

### Archived off-repo

Per the rule Ryan issued during this session (no file over 5 MB under `bench/`), the
raw frames and the synthetic clip live on `gx10-1` at `~/bench-archive/15/partE/`
and are **not** in the repo. `bench/15/partE/` holds only the derived tables, the
per-frame JSONL (≤ 611 KB each), the masked journal window, the scripts and
`README.md`. Every sha256 below was re-verified at review time.

| file | bytes | sha256 |
|---|---|---|
| `~/bench-archive/15/partE/link-5fps-sample.jpg` | 251 063 | `68e4391998afd61e18e854ec0be0537e0f31de82dd4a42d0361388b8f89aa7d9` |
| `~/bench-archive/15/partE/link-10fps-sample.jpg` | 248 406 | `97b194934d002bfaeaa43d7aebbe749ce525bcf4a4b151906a9c9655f79b2d0b` |
| `~/bench-archive/15/partE/link-15fps-sample.jpg` | 241 695 | `8d852e3e791f58dc941a25ab4aaa19bb17697ada8b66001773e85eded31fc795` |
| `~/bench-archive/15/partE/wifi-10fps-sample.jpg` | 245 922 | `223c79879eb70ea78290aa78db2df7ce8c646c03c77435e14a688356006a9a85` |
| `~/bench-archive/15/partE/link-10fps-repeat180-sample.jpg` | 255 663 | `990ab2fa3e236a6469563a680218d8de4c4e0457215af26f4858f80b9924f373` |
| `~/bench-archive/15/partE/synthetic-1280x720p15-60s.h264` | 32 139 146 | `8e4f61309d349d02c1d133467e9b4aaf71d45460f1806f1c96a56e9831e88116` |

One sample frame per window, the 180 s re-run included; the 2 700 frames actually pulled were decoded
and discarded, never written to disk.

### `REWRITE-PLAN.md` 3.2's table, annotated by Part E

Part C annotated the link's throughput rows. Part E adds the camera rows and the
two numbers 3.2 says Phase 1 must produce.

| 3.2's row | 3.2 says | Part E measured |
|---|---|---|
| H.264 720p at 15 fps — 3 to 5 Mbps | "fits" | **fits, and the encoder exists**: `/dev/video11` does H.264 to 1920x1920 at 25 kbps–25 Mbps with no B-frames; 4.29 Mbps for this geometry on the synthetic clip, against 147–178 Mbps of link. **No such stream exists today** — it needs the branch in E.3 |
| H.264 1080p at 15 fps — 6 to 10 Mbps | "fits" | **fits and is now known to be reachable**: 1920x1080 is inside the encoder's 1920x1920 ceiling. The SDK's WebRTC branch failed because it was fed 2304x1296, not because 1080p is too big |
| MJPEG 720p at 15 fps — 25 to 40 Mbps | "fits" | **measured, at 1080p, which is harder**: 15.01 fps of 1920x1080 JPEG = **28.0 Mbps sustained for 60 s**, 0 errors in 900 requests, 21.09 ms p50 / 29.22 ms p95 round trip. Fits with 5x headroom |
| Raw 720p BGR at 15 fps — ~330 Mbps | "no" | unchanged; Part C's 147–178 Mbps says no |
| "encode-plus-decode latency for the gaze loop (budget 100 to 150 ms)" | to measure in Phase 1 | **decode: 2.363 ms p50** (NVDEC, 720p15 H.264, synthetic source). **Encode: not measurable** — no H.264 path exists without a patch. The **JPEG-by-polling** equivalent *is* measured end to end: **21.1 ms fetch + 15.2 ms decode-and-downscale ≈ 36 ms p50, ≈ 47 ms p95**, a quarter of the budget. Frame *age* at the robot is unmeasurable: the JPEG carries no capture timestamp |
| "whether adding the branch wedges the shared pipeline the way the hardware JPEG branch did" | to measure in Phase 1 | **the question has changed shape.** The daemon runs `--no-media`; there is no daemon pipeline to wedge. The wedge was specific to the daemon's `unixfdsink`/`shmsink` topology; `rrrobot`'s in-process tee already carries a hardware-encoder branch (`v4l2video31jpegenc`) in production, and E.2 measured all three of its branches flat under a 15 fps external pull. **Not yet proven for `v4l2h264enc` specifically**, which is a different codec device — E.3 lists what would prove it |
| "the CM4's hardware H.264 encoder tops out at 1920 wide" | asserted | **confirmed and sharpened: 32x32 to 1920x1920, step 2x2** (`v4l2-ctl -d /dev/video11 --list-formats-ext`) |
| the polling rate the gaze loop can actually have | not in 3.2 | **~6.8 fresh frames/s**, capped by the CM4's JPEG branch (`jpeg_sink` 6.9–9.3 Hz against a 15 fps configured cap), not by the link. Requesting 15 fps yields 15 responses and 6.8 new pictures |


## Acceptance

| the brief asks | state |
|---|---|
| `bench/15/link.md` names both ends, addresses, speed and how they came up | **done** — both ends, MAC, driver, USB topology, 1000 Mb/s full duplex, the static `192.168.88.1/24` and `.2/24` Ryan set at 00:34:20Z and the `nmcli` commands that set them, and the DHCP-cycling state they replaced |
| Part B's table, both paths, from the robot's side | **done** — ping at 1 Hz and 10 Hz, TCP connect and HTTP, both paths; the brain's `/health` over the link is `ECONNREFUSED` by design (Part D.1) and is recorded as such |
| Part C's transfers both ways, both paths | **done** — three runs each of four combinations, plus the camera-frame path over Wi-Fi |
| Part D: the robot connected on the link **with the token** | **done** (D.1, D.2) — `BRAIN_HOST=127.0.0.1,10.0.0.44,192.168.88.1`, the brain restarted once and logged `serving … ws://192.168.88.1:18792, … ws://192.168.88.1:18800`, `/health` over the link answers **10/10 at 6.20 ms p50 total, 2.08 ms p50 connect** from the robot against 21.97 / 4.37 ms over Wi-Fi, and both sockets are on the link, evidenced four ways (brain accept lines with peer `192.168.88.2`, `ss -tn`, the Pi's masked journal, and the app's `Bearer` token accepted). Wheel `0.2.564 → 0.2.565`, code unchanged (`RRRobot 487a4db`) |
| Part D: the ten-turn table | **done, with a caveat that is itself the finding** (D.3 (a)) — two arms, `bench/15/partD/turns-perturbed/` and `bench/15/partD/turns/`, 10 of 10 runs and 9 of 10 FINAL in each. **Neither is like-for-like with the addendum's 3.338 s or Part F's 4.631 s**: five ambient turns landed inside each window against two in each reference, four turns per arm were `admission:queued`, arm 2's replies were three to five times longer, **and a second agent of this session was running priority-1 Tier A probes on the same engines throughout** (`bench/15/partD/11-d3-concurrent-session.txt`). `eos → first audio` p50 6.226 s (n=2) and **14.756 s** (n=6). `eos → final` is unchanged at **0.421 s**. 0 Tier A errors, 0 over the recall deadline, solo bypass 10 of 10 |
| Part D: the drop behaviour recorded or marked as needing Ryan | **done** (D.4 (a) and (b)) — the code read, `bench/15/partD/09-d4-failure-mode.md`: three sockets, their exact retry intervals (1 s doubling to 30 s on `/robot`; immediate-then-2 s on the scribe; one attempt per reply on TTS), **no Wi-Fi fallback — the URLs are literal**, what the brain does (nothing; it is the server), and a measured natural experiment from the D.1 restart (+2.03 s and +3.06 s). **The live unplug/replug is now done** (D.4 (b), `bench/15/partD/22-d4-outage.txt`) — and it **did not reach the failure mode**: the carrier was down **3.292 s** (`kernel: r8127: enP7s7: link down` 03:00:59.966Z → `link up` 03:01:03.258Z; robot `eth1` back 03:01:03.951Z), NetworkManager deactivated neither profile so both static addresses stayed, and **both WebSockets rode through on TCP retransmission** — no disconnect on either side, no reconnect attempt, **the 30 s cap never approached**, and the same two peer ports are still established. The only casualty was Part E's in-flight frame GET (one timeout, one `BrokenPipeError` on the Pi, first frame back **+0.995 s** after carrier-up). The 02:54:45Z brain restart in the same journal reproduces the coded backoff exactly (**scribe +2.016 s**, **`/robot` +3.036 s**, 62 dropped mic chunks). **Still unmeasured: the 30 s cap and Part B's replug race**, which need an outage long enough for NM to drop the address |
| Part D: ten spoken turns | **done** (D.3 (b)) — **21 turns Ryan spoke himself**, 02:59:13Z–03:04:57Z on the link, none harness-fed (the robot's own `CortexSttClient` socket `3d58db93`, `run_id` null on every mic row, no `mic_feed.py` running). 15 of 21 `FINAL`, 6 `ABORTED` by supersede. **`eos → first audio` p50 2.863 s / p90 7.639 s** — under task 13 check 1's 3.338 s and task 14 Part F's 4.631 s — with `eos → final` unchanged at **0.398 s** and TTFT p50 **0.609 s**; underruns 23 / 3,608 = 0.64 per 100 chunks; 0 brain errors, 0 STT send failures, 0 mic drops. **Not like-for-like with either reference**: unscripted speech, short replies, a quiet room, and a cutoff that agent chose while the conversation was still running. Raw: `bench/15/partD/20-d3-ryan-turns.md`, `21-d3-pi-journal-masked.txt` |
| Part E: the scoping record | **done** (E.1) — the daemon runs `--no-media` and owns no camera; `rrrobot` owns it in-process, one `libcamerasrc` → `tee` → three `appsink`s pipeline (`camera_pipeline.py:321-358`); the JPEG route is `debug_api.py:216` serving the hardware encoder's cached bytes with the capture sequence in the ETag; **no H.264 and no RTP path exists without a patch**, established four ways (`bench/15/partE/01`,`05`,`06`,`10`,`15`) |
| Part E: the no-patch measurements | **done** (E.2) — 5 / 10 / 15 fps over the link and 10 fps over Wi-Fi, 60 s each, 2 700 requests; **21.1 ms p50 / 29.2 ms p95** on the link against **51.7 / 69.8 ms** on Wi-Fi; 15.01 fps achieved but only **6.76 fresh frames/s**, capped by the CM4's JPEG branch; **CM4 CPU flat** (`rrrobot.main` 61.0 % baseline → 62.0 % at 15 fps); the app's own `lores`/`jpeg`/`hd` sinks unchanged; face inference +8.6 % at 15 fps; audio: `dropped_total` **0** in all 66 samples, zero STT send failures, and **one** step of 14 ALSA input overflows at the 10 fps window boundary, recorded and not attributed |
| Part E: the H.264 number or the exact list of what it needs | **the list** (E.3), because the condition failed — no H.264 path with no patch. The list names the file (`RRRobot robot/src/rrrobot/camera_pipeline.py:344-358`, **not** Pollen's daemon), the branch string, every element verified present on the Pi, the encoder's measured limits (`/dev/video11`, H.264 to **1920x1920**, 25 kbps–25 Mbps, **no B-frames**), the expected cost with its reasoning, and the five steps Phase 5 takes. **The GX10 half was measured anyway**: NVDEC decodes 720p15 H.264 at **2.363 ms p50**, 421 fps — reachable only via `uv run --with PyNvVideoCodec`, since this box has no `ffmpeg`, no NVIDIA GStreamer plugins and a software-only `av` wheel |
| `REWRITE-PLAN.md` 3.2's table annotated with the measured rows | **done** — the link rows in Part C, and the **camera rows plus 3.2's two Phase-1 questions** in Part E's closing table (the MJPEG row measured at 1080p, 28.0 Mbps; the H.264 rows' encoder confirmed at 1920x1920; encode-plus-decode answered as far as it can be; the wedge question re-framed, because the pipeline 3.2 feared for no longer exists) |

## Housekeeping and what was not verified — the Parts A–C session

*(Everything in this section is as of that agent's close, 2026-09-07 00:25Z.
The items marked **superseded** were answered later the same night.)*

**Cleaned up** (`bench/15/partC/09-cleanup.txt`): the GX10 test server (pid
1433781) and the robot test server (pid 332394) were both stopped **by PID**,
port 18999 is free on both ends, `/tmp/bench15` is gone from the Pi,
`console/bench15-throughput-10MB.bin` is deleted, and the one-line `.gitignore`
entry that covered it while it existed has been removed again. `git status` is
clean of both. Nothing else on either machine was changed: no `nmcli`
modification, no `sudo`, no brain restart, no deploy, no `.env` edit. The
robot's app was `running` before and after, and both its sockets were still
established to `10.0.0.44:18792` and `10.0.0.44:18800` at 00:25Z — D.2 moved
them to `192.168.88.1` at 01:58Z.

**Not verified:**

* **That the link survives a stable address.** — **superseded in part.** Every
  number above was taken inside a 181-second NetworkManager activation window.
  Ryan's `nmcli` commands landed at 00:34:20Z; the link then held a static
  address for the rest of the night, and D.4 (b) rode a 3.3 s cable pull without
  either profile deactivating. A reboot is still untested. `eth1`'s `tx_dropped`
  rising 4 → 36 across the link transfers still has no baseline.
* **Throughput while the robot is actually working.** The link transfers ran in
  a window where the other agent was not mid-arm, by design. What a 10 MB
  burst on a USB bus shared with the Reachy's isochronous audio does to that
  audio has not been measured, and it is the obvious thing to watch in Part D.3.
* **Latency under load.** The pings were idle-path pings. No measurement here
  says what the link's p95 becomes while a camera stream is on it. (D.3.7 is the
  nearest thing: 8 spoken turns overlapped a link pull with no penalty visible,
  but that is turn latency, not the link's own p95.)
* **The brain over the link, at all.** — **superseded by D.1 and D.2.** At this
  agent's close `/health`, `/robot` and `/v1/realtime` had only been measured
  over Wi-Fi and were `ECONNREFUSED` over the link by construction; D.1 added
  the link address to `BRAIN_HOST` and D.2 moved both sockets onto it.
* **The camera over the link, at all.** — **superseded by Part E.** Blocked on
  IPv4 at this agent's close; the static addresses removed the block and E.2
  measured 2 700 frame pulls over the link.
* **`ethtool` on the Pi.** Not installed, so the adapter's own view of its
  negotiated speed, its ring sizes and its offloads is unread; sysfs was used
  instead, and its `duplex: half` is not to be believed.

## Housekeeping and what was not verified — the Part D.1–D.4 agent

**What changed, and it is the complete list.**

| where | before | after |
|---|---|---|
| `~/.config/hexapod/brain.env` line 38 | `BRAIN_HOST=127.0.0.1,10.0.0.44` | **`BRAIN_HOST=127.0.0.1,10.0.0.44,192.168.88.1`** (`sed -i` on that anchor only; still `600 ryan`, still 106 lines) |
| `body/env/overrides.env` line 38 | `REACHYD_URL=ws://10.0.0.44:18792/robot` | **`ws://192.168.88.1:18792/robot`** |
| `body/env/overrides.env` line 50 | `CORTEX_WS_URL=ws://10.0.0.44:18800/v1/realtime` | **`ws://192.168.88.1:18800/v1/realtime`** |
| the robot's `.env` | the same two URLs on `10.0.0.44` | the same two on `192.168.88.1`, written by `make robot-deploy`, `chmod 600`, previous kept at `body/env/history/20260907T015742Z-deploy.env` |
| the robot's wheel | `rrrobot 0.2.564` | `0.2.565` — the deploy tool's own patch bump; **the code is unchanged**, `RRRobot` still `487a4db` |

**What was deliberately not changed.** No `sudo` on either end. No `nmcli` on
either end (the static addresses were already in place before this agent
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

**The state the robot was in at this agent's close** (`bench/15/partD/12-final-state.txt`,
02:32:37Z; the brain was restarted again at 02:54:45Z to `MainPID=1921923` — see
the status block at the top of this file for the state now). `rrrobot 0.2.565` `running`; both sockets established on the head
link (`192.168.88.1:18792 ← 192.168.88.2:54130`, `192.168.88.1:18800 ←
192.168.88.2:39560`, plus one live per-reply TTS socket); the brain listening on
all six address/port pairs with `NRestarts=0` and `MainPID=1802041`; `/health`
`ok`; the mind loop on; `enP7s7` `192.168.88.1/24` with 0 % loss over 10 packets
at 1.76 ms mean. All six background PIDs this agent started are gone, each
stopped by the PID in its own `*.pid.txt`. **Nothing was reverted** — the
two-minute revert rule in the brief was never triggered.

**Not verified, as of this agent's close** (three of these were closed later the
same night; they are marked):

* **The live unplug and replug.** — **superseded by D.4 (b).** Ryan was absent
  at this agent's close, so D.4 (a) is the code plus a *service-restart* natural
  experiment, which is not the same failure: a restart keeps the address and
  returns `ECONNREFUSED`; a cable pull removes it. Ryan pulled the cable at
  03:00:59.966Z; the outage was 3.292 s, too short for either NetworkManager
  profile to deactivate, so nothing disconnected and **`/robot`'s
  replug-to-reconnected gap and the 30 s cap are still unmeasured** — they need
  an outage long enough for the address to go away (~30 s).
* **Ten spoken turns.** — **superseded by D.3 (b).** Ryan spoke 21 turns on the
  link at 02:59–03:05Z.
* **A ten-turn arm on the link that is comparable to the references.** Both D.3
  arms ran against a live room — five ambient turns each against two in check 1
  and two in Part F — **and against a second agent of this session's priority-1 Tier A
  probes on the same engines** (`bench/15/partD/11-d3-concurrent-session.txt`),
  so `eos → first audio` on the link is measured but not comparable. A third
  arm, taken when the robot's microphone is quiet **and this box has one agent
  on it**, is what would answer the brief's question. D.3 (b) is the nearest
  thing that exists, and it is Ryan's unscripted speech, not `inputs.tsv`.
* **Whether the link changes TTS chunk delivery at all.** D.3.3 says the
  available measure (`behind_ms`) is decode-bound, not network-bound, and
  therefore cannot separate the paths. A per-chunk arrival trace under a fixed
  synthetic reply would; this task did not take one.
* **The link over hours, or across a reboot.** It has now held a stable address
  for about two hours with 0 % loss and `enP7s7` `rx_errors 0 tx_errors 0`
  (`tx_dropped 20` since the profile was reactivated at 00:34Z, against Part
  C's unexplained 4 → 36 with no stable address). That is better evidence than
  Part C had, and still not a day.
* **Part E.** — **superseded by Part E.** Untouched at this agent's close. The
  block Part A recorded is gone: the link now has an IPv4 address and E.1
  confirmed `192.168.88.2:8765` and `:8000` both answer over it. (Part E also
  corrected the assumption behind that block: the JPEG route belongs to
  `rrrobot`'s debug API on `:8765`; the Reachy daemon on `:8000` runs
  `--no-media` and owns no camera at all.)

## Housekeeping and what was not verified — the Part E agent

**What changed on either machine: nothing.** No `sudo` on either end, no
`nmcli`, no brain restart (the brain's `MainPID=1921923` and `NRestarts=0` are
the same before and after; its `ExecMainStart 02:54:45Z` predates this agent's
first command by 65 s and was not this agent's doing), no `make robot-deploy`,
no `.env` edit, no wheel bump, no unit touched on the Pi. The **only** traffic to
the robot was `GET`s of `:8765/camera/latest.jpg`, three `GET`s of
`:8000/api/camera/specs` and `:8000/openapi.json`, and read-only `ssh` — `ps`,
`ls`, `cat`, `v4l2-ctl` **queries only** (`--info`, `--list-formats`,
`--list-formats-ext`, `-L`, `--list-devices`; nothing that streams), 
`gst-inspect-1.0`, `top -b`, and `journalctl`. No `gst-launch-1.0` was run on the
Pi, deliberately — see E.3's closing paragraph.

**Process hygiene.** The only background processes this agent started were the
per-window `ssh … top -b -n <n>` samplers, each launched from `run_window.sh`
with its PID captured in `$!` and `wait`ed on; each `top` exits on its own sample
count. Nothing was killed by pattern, and no `pkill` was run. Every python ran
under `uv run` in a throwaway environment (`--with pillow`, `--no-project --with
av --with PyNvVideoCodec --with numpy`); nothing was installed into system python
and no system package was installed on either machine.

**Secrets.** The Pi journal was masked by `bench/10/pi_summary.mask_secrets`
**before** it reached disk; the masker reported 0 substitutions and an
independent `token=` scan of the written file finds **0**. `brain.env` was read
only through `grep -c`-style checks that print no values. Nothing was committed
and nothing was pushed; `git status` before this agent already showed two
untracked `bench/15/partD/20*`,`21*` files belonging to a fourth agent of this
session, which
were left alone.

**One correction made outside Part E.** The file's opening paragraph said "Part E
is still not done"; that sentence is now updated to point at this agent. No
other text written by the first two agents was altered.

**Not verified, for Part E:**

* **Frame age.** The single biggest hole. The JPEG carries **no capture
  timestamp** — no EXIF `DateTime`, nothing in the headers but an ETag sequence —
  so nothing here says how old a frame is when the GX10 finishes decoding it.
  Everything reported is request round trip. With `jpeg_sink` running at ~8 Hz,
  the frame's own age is somewhere in 0–125 ms of encoder period plus the
  pipeline's own depth, and that term is **not in** the 36 ms this Part measures.
  A capture timestamp on the branch is E.3 step 4 for exactly this reason.
* **The encode half of 3.2's number.** Not measurable without a patch, by
  construction. Only the decode half (2.363 ms, NVDEC, synthetic source) exists.
* **That a `v4l2h264enc` branch runs clean on the live pipeline.** The existing
  hardware-JPEG branch does, and E.2 measured that; the H.264 encoder is a
  different codec device and nothing here tests it. The expected CPU cost in E.3
  is reasoned from the JPEG branch's measured cost, not measured.
* **The one audio anomaly.** 14 ALSA input overflows and a permanent 64 → 92 ms
  step in `adc_latency_max`, in one 5-second sample straddling the end of the
  10 fps window. It happened **once**, did not repeat under a 50 % heavier pull,
  and **did not repeat under a 180 s re-run of the same 10 fps pull** (43 further
  `mic-health` samples, not one new overflow). `dropped_total` never left 0. The
  balance of evidence is that the pull did not cause it, but the room was never
  quiet, so causation is **not established** either way.
* **Anything at 720p.** Every JPEG measured is 1920x1080, because that is what
  the branch produces; 3.2's MJPEG row is 720p and this Part clears it at the
  harder resolution rather than at the stated one.
* **A quiet-room arm.** Ryan was speaking to the robot throughout, twelve TTS
  replies land inside the windows, and the CM4 was at ~46 % busy before the first
  request. These are loaded-robot numbers, which is the honest condition, but no
  idle-robot comparison exists.
* **NVDEC through GStreamer or PyAV.** Established as *absent* on this box, not
  as impossible; a system package or a source `ffmpeg` build would change that
  and neither was attempted.
* **The link over a longer horizon, and under a camera stream plus a turn.**
  Every window here is 60 s with nothing else on the link but the app's two
  sockets. What a sustained 28 Mbps camera pull does to `eos → first audio` was
  not measured.

## Housekeeping and what was not verified — the D.3/D.4 read-only agent

Worked **2026-09-07 03:02Z to 03:30Z** on `gx10-1`, repo HEAD `1d8e530`, while a
third agent of this session was running Part E on the same box and the same link. **Nothing was
changed anywhere.** No `sudo`; no restart, deploy, `.env` edit or `nmcli`; no
process started or killed; nothing sent to the robot but `ssh pollen@10.0.0.43`
reads and `bench/10/pi_summary.py --ssh`'s single `journalctl` pull. The store was
opened `mode=ro` through a URI on every read; `~/.local/state/hexapod/log/brain.log`,
`journalctl --user`, `journalctl -b -k`, `journalctl -b -u NetworkManager`,
`dmesg -T`, `ip -s link`, `ss` and `nmcli` were read-only and **none of them was
refused without `sudo`** on either machine. Every python is `uv run`. Nothing was
committed or pushed. Files added: `bench/15/partD/20-ryan_turns.py`,
`20-d3-ryan-turns.md`, `21-d3-pi-journal-masked.txt`, `22-d4-outage.txt`.
`bench/15/partE/` was read and never written.

**No secret was printed or written.** `pi_summary.mask_secrets` masked **1** URL
query secret at capture, before the journal reached disk; both new evidence files'
own checks report **0** unmasked `token=` (the single occurrence in each reads
`?token=<REDACTED>`).

**Not verified:**

* **The 30 s backoff cap, still.** The unplug was 3.292 s — under NetworkManager's
  carrier grace, so the profiles never deactivated, the static addresses never
  left, and both WebSockets retransmitted through the hole without a single
  reconnect attempt. The cap needs an outage long enough for the address to go
  away; **a ~30-second cable pull would do it**, and it is the one measurement
  D.4 still owes.
* **Part B's `EADDRNOTAVAIL`/`ENETUNREACH` replug race.** Same reason: the address
  was never removed, so the race was never run.
* **Why NetworkManager rode out the carrier loss.** NM 1.46.0 logged *nothing* on
  the down edge — not on this unplug and not on the 2026-09-06 23:51 one — so the
  absence of a `state change` line is the whole evidence. The grace period itself
  was not read from a setting.
* **A like-for-like arm.** These 21 turns are Ryan talking, not `inputs.tsv`:
  unscripted, unequal, mostly short replies, six superseded by his next sentence,
  four ended by `partial_stall` on a `commit` anchor rather than by VAD. They beat
  both references on `eos → first audio`, and that is a statement about the room
  and the reply lengths, not about the link. `eos → final` at 0.398 s is the only
  span here that is comparable to anything.
* **The turn table's right edge.** The conversation was still running at the
  **03:05:00Z cutoff this agent chose**; turns after it exist in the store and
  are not in the table.
* **Whether Part E's pull costs the voice path anything.** 8 turns spoke through a
  link pull and 13 did not, and the two halves' `eos → first audio` p50 (2.383 s
  vs 2.970 s) differ in the *wrong* direction for a cost — the split is small and
  confounded by reply length, and it does not settle the question either way.
* **The one utterance lost in the gap.** It was dropped by the robot's own
  `TRANSCRIBE_REQUIRE_FACE` gate, which the journal states; that the face left the
  frame *because* Ryan reached for the cable is inference, not measurement.

### Housekeeping: the two D.3 store snapshots moved to the archive (2026-09-07T03:24Z)

Under the size rule Ryan issued during Part E (no file over 5 MB under
`bench/`), the two D.3 snapshots were copied to `~/bench-archive/15/partD/`
and removed from the working tree. They **remain as blobs in the local,
unpushed commit `b68ae81`** ("Task 15 Part D: the robot's sockets on the head
link"), which was made before the rule arrived, so this is a forward move in the
working tree and not a history rewrite. **Pushing task 15 as it stands would
put 24.9 MB of `.sqlite` under `bench/15/` into `origin`**; if the size rule is
meant to bind the pushed history too, `b68ae81` has to be rewritten before the
push, and that is a decision for Ryan and the planning session, not this task.

```
d3e2b04fced68c58eb87a8f392958e83be699df7c131becb4ab9d4f0bc3fb885  ~/bench-archive/15/partD/turns-store-snapshot.sqlite            (12,615,680 B)
de8eafb05b40f613f2673d7a4a56642ad0592119ea42b3b0e847917b703e3b2d  ~/bench-archive/15/partD/turns-perturbed-store-snapshot.sqlite  (12,312,576 B)
```
