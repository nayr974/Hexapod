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
| `logs/5x-camera-frame.jpg` | The camera frame, kept whole — absent on 2026-09-06 because port 8765 was refused. |
| `logs/51-daemon-root.txt` | The daemon's root page probe (its size is why the transfer test failed). |
| `logs/52-http-roundtrip.txt` | 30 GETs of that 4 KB page — HTTP request latency over Wi-Fi, the partial stand-in for the missing bandwidth number. |
| `logs/60-websocket.txt` | The WebSocket that mDNS found, and why it was not connected to. |
| `logs/70-transfer.txt` | Why the transfer test was not possible, with the failed attempt verbatim. |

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

It needs no sudo, and it skips a
ping and says so if the interface's `operstate` is not `up`, rather than
producing a misleading failure.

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


## Outcome, 2026-09-06

The Reachy answered on the network and Pollen's daemon answered on :8000, but
the **rrrobot app was not running** (`/api/apps/current-app-status` -> `null`,
port 8765 refused), so none of the app's own endpoints — the read-only ones
included — could be exercised, and the camera frame that was to carry the
transfer test was unavailable. Starting the app is an acting endpoint and was
not called. `enP7s7` had no carrier all session, so the Ethernet ping is
missing for a physical reason, not a software one. Full account in
`docs/results/07-phase2-box-kickoff.md`, section "Part B: the LAN path to the
Reachy".

Re-running `probe.sh` unchanged is the right move once Ryan starts the app and
plugs in Ethernet; it will fill in the empty rows without edits.
