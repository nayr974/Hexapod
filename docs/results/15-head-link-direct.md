# Task 15: the head link, direct

Brief: `docs/tasks/15-head-link-direct.md`. Ryan cabled a USB Ethernet adapter
on the Reachy's USB-C host port straight to the GX10's Ethernet port, which no
longer carries the LAN. The brief asks this session to bring that link up,
describe it, measure latency and loss and throughput against the Wi-Fi path,
then move the robot's sockets onto it and measure the camera over it.

**This session did Part A, Part B and Part C, and Part D step 0 (recorded
earlier, summarised below). Parts D.1 to D.4 and Part E were explicitly held
back: the switch to the link is a later decision, and Part A found a reason to
hold it — the link has no address that stays.** Task 14's Part F was running
ten-turn arms on the robot over Wi-Fi throughout; every transfer here was gated
on that session not being mid-arm, and the gate results are in the logs.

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
That is the state this task measured against, and it is still the state now.

### D.1 to D.4 — **not done, deliberately**

Out of this session's scope: the switch to the link is a later decision, and
Part A gives the reason to defer it. **D.1 cannot be done usefully until the
link has a stable address** — adding `fe80::828c:65d4:93c6:ad3a` to
`BRAIN_HOST` would bind an address that NetworkManager deletes for five
minutes out of every eight, and a zoned IPv6 literal in `REACHYD_URL` and
`CORTEX_WS_URL` is a fight D.2 does not need. Run Ryan's two `nmcli` commands
from Part A.4 first; then D.1 is `BRAIN_HOST=127.0.0.1,10.0.0.44,192.168.88.1`
and D.2 is the usual `make robot-pull-env` / `make robot-deploy` with the two
URLs on `192.168.88.1`.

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
| Part D: the robot connected on the link, the ten-turn table, the drop behaviour | **not done** — step 0 complete and recorded; D.1–D.4 held for the address decision |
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
