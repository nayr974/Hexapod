# bench/07/partB — the LAN path to the Reachy Mini

Task 07 Part B. Everything here is **read-only against the robot**: the
inventory was read out of the RRRobot source, and the only traffic sent to the
Pi was ICMP echo, TCP connects, and HTTP GETs on routes whose handlers are
documented read-only in `endpoints.md`. No POST, no acting route, no SSH login.

## Files

| File | What |
|---|---|
| `endpoints.md` | The inventory: every port, route and method the Pi exposes, read from `/home/ryan/Repos/RRRobot` with `file:line` for each, split into read-only and acting. Written before any packet was sent. |
| `reachy-address.txt` | The Reachy's LAN address. Supplied by Ryan through the planning session, 2026-09-06. |
| `probe.sh` | The whole measurement, one script. |
| `logs/00-context.txt` | Interface state, routes, `nmcli device status` at measurement time. |
| `logs/10-avahi-browse.txt` | `avahi-browse -a -t -r`, verbatim. |
| `logs/11-mdns-resolve.txt` | `avahi-resolve` for `reachy-mini.local` / `reachy.local`, reverse lookup of the address, and `getent hosts` for both names. |
| `logs/20-neighbours.txt` | `ip neigh` and `arp -an`, verbatim, taken before the pings. |
| `logs/22-neighbour-after-ping.txt` | `ip neigh` again after the pings, which is where 10.0.0.43's MAC appears. |
| `logs/21-pi-ouis.txt` | The 10.0.0.0/24 neighbours filtered to Raspberry Pi OUIs (b8:27:eb, dc:a6:32, e4:5f:01, d8:3a:dd, 2c:cf:67). |
| `logs/30-ping-enP7s7.txt`, `logs/30-ping-wlP9s9.txt` | Raw 60-packet pings, one per interface. |
| `logs/31-ping-stats.txt` | p50 / p95 / max / min / mean / loss, parsed from the per-reply lines. |
| `logs/40-tcp-connect.txt` | TCP connect time, five per port, to 8765 / 8000 / 7860 / 22. |
| `logs/50-http-probes.txt` | The read-only GETs with `time_connect time_total http_code size_download`. |
| `logs/5x-body-*.head4k` | First 4 KB of each response body. `probe.sh` also writes a full `5x-body-*.raw` beside each; only the truncated copies are kept in the record. |
| `logs/5x-camera-frame.jpg` | The camera frame, kept whole — absent after both 2026-09-06 runs because port 8765 was refused. Never committed: only its size and sha256 go in the record. |
| `logs/51-daemon-root.txt` | The daemon's root page probe (its size is why the transfer test failed). |
| `logs/52-http-roundtrip.txt` | 30 GETs of that 4 KB page — HTTP request latency over Wi-Fi, the partial stand-in for the missing bandwidth number. |
| `logs/53-app-status-watch.txt` | Ad-hoc. The app's `state` and port 8765 sampled every 10 s for 100 s on 2026-09-06 (re-run). |
| `logs/54-cortex-reachability.txt` | Ad-hoc. Ping + bare TCP connect to `10.0.0.26:18800/:18801` — why the rrrobot app exits. No bytes sent. |
| `logs/60-websocket.txt` | The WebSocket that mDNS found, and why it was not connected to. **Curated; `probe.sh` overwrites this with inferior generic text — restore it after a re-run (see below).** |
| `logs/70-transfer.txt` | Why the transfer test was not possible, with the failed attempt verbatim. Written by `probe.sh`. |
| `logs/71-throughput-30x-camera.txt` | Ad-hoc. 30 sequential GETs of `/camera/latest.jpg` with per-request size, time and body sha256 → MB/s p50/p95 and effective fps. Produces no number while 8765 is refused. |
| `logs/adhoc-2026-09-06/` | The five files the re-run had to preserve (`22-`, `51-`, `52-`, `60-websocket`, `70-transfer`) as they stood after the first run, with `SHA256SUMS.txt`. |

## Reproducing

Prerequisites on the GX10: `avahi-browse`, `avahi-resolve`, `curl`, `ping`,
`getent`, `ip`, `arp`, `python3`. All were present 2026-09-06. `iperf3` was
**not** installed, which is why the transfer test takes the shape it does.

```bash
cd /home/ryan/Repos/Hexapod
bash bench/07/partB/probe.sh              # address from reachy-address.txt
bash bench/07/partB/probe.sh 10.0.0.43    # or pass one
```

The script rewrites the files it owns under `logs/` — see the caveat below.
**Task 07 review pass, before you re-run it:** `probe.sh` does NOT write
`22-neighbour-after-ping.txt`, `51-daemon-root.txt` or `52-http-roundtrip.txt`
— those came from ad-hoc commands the script does not contain, and the results
file quotes numbers from all three. It DOES overwrite `60-websocket.txt` and
`70-transfer.txt` with its own generic text, which predates the mDNS discovery
of `ws_path=/ws/sdk` and does not name it. Copy those five files aside, or fold
the ad-hoc commands into the script, before re-running.

The script needs no sudo, and it skips a ping and says so if the interface's
`operstate` is not `up`, rather than producing a misleading failure.

**What the 2026-09-06 re-run did about it, and what you should do:** the five
were copied to `logs/adhoc-2026-09-06/` with `SHA256SUMS.txt` (verified with
`sha256sum -c`) *before* the script ran. Afterwards `60-websocket.txt` was
restored from that copy — the script's generic replacement is a regression, so
**always restore it**. `22-`, `51-` and `52-` were re-run by hand and now carry
the re-run's numbers. `53-`, `54-` and `71-` are also ad-hoc and not in the
script. Do the same next time:

```bash
cd /home/ryan/Repos/Hexapod/bench/07/partB/logs
mkdir -p adhoc-$(date -u +%F)
for f in 22-neighbour-after-ping.txt 51-daemon-root.txt 52-http-roundtrip.txt \
         60-websocket.txt 70-transfer.txt; do cp -p "$f" adhoc-$(date -u +%F)/; done
sha256sum 22-* 51-* 52-* 60-* 70-* > adhoc-$(date -u +%F)/SHA256SUMS.txt
bash bench/07/partB/probe.sh
cp -p bench/07/partB/logs/adhoc-$(date -u +%F)/60-websocket.txt bench/07/partB/logs/
```

`probe.sh` also leaves a full `5x-body-*.raw` beside each truncated body; the
re-run removed the three that were byte-identical to their `.head4k` copies,
per the convention above. **The camera JPEG is never committed** — only its
size and sha256, which `logs/71-throughput-30x-camera.txt` records per fetch.

## Regenerating the inventory

`endpoints.md` is hand-written from reading, not generated. The starting
points, if it needs re-deriving after RRRobot changes:

```bash
cd /home/ryan/Repos/RRRobot
grep -rn "HTTPServer\|server_port\|bind(\|\.listen(\|AF_INET" robot/src --include=*.py
sed -n '410,464p' robot/src/rrrobot/debug_api.py    # the whole dispatch table
grep -rn "ws://\|http://" robot/src/rrrobot --include=*.py
grep -rn ":8000/api" robot/*.sh robot/*.bat robot/src
```

The safety rule that made the read-only/acting split decidable: on port 8765,
a route acts if and only if its handler reaches `_dispatch`
(`robot/src/rrrobot/debug_api.py:287`) or `_clear_emotions` (`:172`). Apply
that same test to any route added later.

## The rule this directory was run under

Part A of task 07 was free to take the GX10's interfaces down for a cold-start
test. No measurement here was started until
`bench/07/logs/partA-network-window-done` existed; the gate and the outcome are
recorded in `docs/results/07-phase2-box-kickoff.md` under Part B.


## Outcome, first run 2026-09-06 02:0x UTC

The Reachy answered on the network and Pollen's daemon answered on :8000, but
the **rrrobot app was not running** (`/api/apps/current-app-status` -> `null`,
port 8765 refused), so none of the app's own endpoints — the read-only ones
included — could be exercised, and the camera frame that was to carry the
transfer test was unavailable. Starting the app is an acting endpoint and was
not called. `enP7s7` had no carrier all session, so the Ethernet ping is
missing for a physical reason, not a software one. Full account in
`docs/results/07-phase2-box-kickoff.md`, section "Part B: the LAN path to the
Reachy".

## Outcome, re-run 2026-09-06 03:12-03:21 UTC, app started

Ryan started the app; **it did not stay up**, so port 8765 was refused again
and there is still no throughput number.

- The daemon reported `state:"running"` at ~03:13 UTC, then `state:"error"`,
  `Process exited with code 1`. The traceback is in
  `logs/5x-body-8000-app-status.head4k`.
- Cause: `RuntimeError: Audio subprocess error before ready: TimeoutError:
  timed out during opening handshake` (`rrrobot/audio_bridge.py:353,:390`) —
  the cortex link `ws://10.0.0.26:18800/v1/realtime`
  (`robot/src/rrrobot/config.py:28`). `10.0.0.26` drops ICMP 3/3 and times out
  on TCP connect (`logs/54-cortex-reachability.txt`). The debug API binds at
  `robot/src/rrrobot/main.py:1019-1026`, downstream of `await
  self.audio.start()` at `:964`, so **8765 cannot open while cortex is down**.
  Restarting the app on the Reachy will not fix it.
- Wi-Fi ping, 60 packets at 1 Hz: 0 % loss, p50 5.900 / p95 9.764 / max
  16.000 ms (first run: 0 %, p50 7.375 / p95 13.740 / max 110.000 ms). Both
  runs found the Reachy idle.
- `enP7s7` still `operstate=down`, unplugged. **The Ethernet row is still
  empty.** `ws://10.0.0.43:8000/ws/sdk` was again not touched.

Full account: `docs/results/07-phase2-box-kickoff.md`, "Part B" →
"Addendum 2026-09-06: rrrobot app running".

The blocker is no longer "start the app". It is **cortex on `10.0.0.26`, or a
`CORTEX_WS_URL` override at launch**. After that, `probe.sh` plus the three
ad-hoc logs fill in every empty row.
