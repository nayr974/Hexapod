# The head link: both ends, as measured

Task 15 Part A. Every brief that names the head link reads this file.
Measured 2026-09-07 00:00Z to 00:10Z on `gx10-1` and `pollen@10.0.0.43`.
Raw output: `bench/15/partA/`.

## Status, one line

**The link is up, fast and permanently addressed.** GX10 `enP7s7`
**`192.168.88.1/24`**, robot `eth1` **`192.168.88.2/24`**, 1000 Mb/s full
duplex, **1.7 ms mean round trip, 0 % loss**, and the robot's two brain sockets
run on it. Use `192.168.88.1` for anything on the robot that dials the brain and
`192.168.88.2` for anything on the GX10 that dials the robot.

### The addresses, and how they got there

The rest of this file records the link **as first found** (Part A, 00:00Z), when
both ends ran a NetworkManager profile expecting DHCP from the LAN, both failed,
and both then *removed* the IPv6 link-local address for a five-minute backoff —
so the link was addressable for only about three minutes in every eight. That
was Part A's headline finding and it is kept below because it is why the
addresses are static now.

**Ryan ran the two `nmcli` commands in "Option 1" below at 2026-09-07 00:34:20Z**
(`bench/15/partD/00-gx10-link-address.txt`). Since then:

| | |
|---|---|
| GX10 `enP7s7` | `192.168.88.1/24`, `Wired connection 3`, `ipv4.method manual`, `ipv4.never-default yes`, `ipv6.method link-local` |
| robot `eth1` | `192.168.88.2/24`, `Wired connection 2`, the same three settings |
| round trip | 1.90 ms mean when set; **1.67 ms mean, 0 % loss** over 20 packets after the D.3 arms; 1.76 ms at the close of the task |
| the DHCP churn | **gone** from both journals |
| what runs on it | the robot's `/robot` socket (`ws://192.168.88.1:18792/robot`) and its voice socket (`ws://192.168.88.1:18800/v1/realtime`), plus Part E's camera pulls from `http://192.168.88.2:8765/camera/latest.jpg` |
| a 3.3 s cable pull | survived without either profile deactivating: the addresses never left and both WebSockets rode through on TCP retransmission (`docs/results/15-head-link-direct.md`, D.4 (b)) |

**Not a link-local fallback.** These are static profiles Ryan set on the
planning session's recommendation. Step 0's Wi-Fi fallback for the robot's URLs
is gone **by design**: `REACHYD_URL` and `CORTEX_WS_URL` are literal strings the
robot re-dials forever, with no candidate list, so while they name
`192.168.88.1` a link outage makes the robot deaf and mute until the link
returns. `10.0.0.44` is kept in `BRAIN_HOST` only so that a *redeploy* can put
the robot back in one command.

## The GX10 end — as first found, 00:00Z

| | |
|---|---|
| interface | `enP7s7` (altname `enP7p1s0`), the box's built-in port |
| MAC | `30:c5:99:3f:6a:d5` |
| driver | `r8127` 11.014.00-NAPI, `bus-info 0007:01:00.0` |
| carrier | `1` (`/sys/class/net/enP7s7/carrier`) |
| negotiated | **1000 Mb/s, full duplex, auto-negotiation on**, MDI-X on, twisted pair |
| link partner advertises | 10/100/1000baseT — so the partner is a gigabit PHY, not a 100 Mb one |
| the port can do | up to 10GbE (10/100/1000/2500/5000/10000baseT supported) |
| MTU | 1500 |
| address | `fe80::828c:65d4:93c6:ad3a/64` scope link `noprefixroute` — **IPv6 link-local only, and only while NetworkManager is mid-activation**. No IPv4 at all, not even `169.254/16` |
| NetworkManager | 1.46.0, `Wired connection 3` (`ca5b37b7-c3ee-3905-a1db-fdc5efcf4239`), auto-generated, `autoconnect yes`, priority -999 |
| profile IP config | `ipv4.method auto` (DHCP), `ipv4.link-local 0 (default)`, `ipv4.may-fail yes`; `ipv6.method auto` (RA), `ipv6.may-fail yes` |
| device state | `70 (connecting (getting IP configuration))` while trying, `30 (disconnected)` during backoff |

`ethtool enP7s7` prints `netlink error: Operation not permitted` and then falls
back to the ioctl path, which returns everything above; no field was actually
withheld. `ethtool -i`, `-k` and `-S` all answered without sudo.

## The robot end — as first found, 00:00Z

| | |
|---|---|
| interface | `eth1` (ifindex 18); `eth0` is the Reachy's unused internal port, state DOWN/unavailable |
| MAC | `9c:69:d3:4c:cc:c1` |
| hardware | **ASIX AX88179 Gigabit Ethernet**, USB ID `0b95:1790` |
| driver | `cdc_ncm` (the adapter is in CDC-NCM mode, not the `ax88179_178a` vendor mode) |
| USB attachment | `platform/scb/fe9c0000.xhci/usb1/1-1/1-1.2/1-1.2.1` — **USB 2.0 High-Speed, 480 Mb/s**, behind two cascaded hubs (Terminus `1a40:0101` → Huasheng `214b:7260`) |
| shares that 480 Mb/s bus with | the **Reachy Mini Audio** device (`38fb:1001`, three isochronous audio interfaces, bandwidth-reserved), the Reachy Mini Eyes (`2e8a:10fc`) and a Google `18d1:9302` on usbfs |
| sysfs | `carrier 1`, `speed 1000`, `duplex half` (cdc_ncm reports the PHY rate and a bogus duplex; the GX10 end negotiated full duplex, which is what the wire actually did), MTU 1500 |
| `ethtool` | **not installed on the Pi** — `bash: ethtool: command not found`. Speed/duplex read from sysfs instead |
| address | `fe80::cc0:6cb1:816e:f2e5/64` scope link `noprefixroute` — same story as the GX10: IPv6 link-local only, present only while NetworkManager is mid-activation |
| NetworkManager | `Wired connection 2` (`45fec1a0-5aa4-3f4e-b534-ac19bcff27c2`), auto-generated, `autoconnect yes` |
| profile IP config | `ipv4.method auto`, `ipv4.link-local 0`, `ipv4.may-fail yes`, `ipv6.method auto`, `ipv6.may-fail yes` — byte for byte the GX10's configuration |
| how it came up | NetworkManager, nothing else. `systemd-networkd` is **not running** (`networkctl` fails on `/run/systemd/netif`), there is no `dhcpcd`/`dhclient` process, and the Reachy daemon does not touch it |

The Pi's clock is UTC+1; its journal timestamps are one hour ahead of the
GX10's for the same epoch (`1788739277` reads `01:01:17` there, `00:01:16` here).

## Subnet and scope — as first found, 00:00Z

*(Superseded: the link is `192.168.88.0/24` since 00:34:20Z. See the top.)*

There is **no subnet**. Both ends have exactly one address on the link and it
is an IPv6 link-local `fe80::/64` with a zone id, so every use of the link has
to name the interface: `fe80::828c:65d4:93c6:ad3a%eth1` from the robot,
`fe80::cc0:6cb1:816e:f2e5%enP7s7` from the GX10. Routing on both ends is
`fe80::/64 dev <if> proto kernel metric 1024` and nothing else — no default
route, no IPv4 route, no gateway. The robot's default route stays on `wlan0`
via `10.0.0.1`, which is correct: the link must not carry LAN traffic.

## Do the two ends see each other — as first found, 00:00Z

Yes, whenever the addresses exist.

* GX10 → robot, `ping -c 5 -W 2 fe80::cc0:6cb1:816e:f2e5%enP7s7` at 00:01:23Z:
  5/5, `rtt min/avg/max/mdev = 1.533/2.104/3.186/0.591 ms`.
* robot → GX10, `ping -c 5 -W 2 fe80::828c:65d4:93c6:ad3a%eth1` at 00:01:35Z:
  5/5, `rtt min/avg/max/mdev = 1.504/1.677/2.176/0.251 ms`.
* Neighbour discovery works both ways and resolves to the right MACs:
  `fe80::cc0:6cb1:816e:f2e5 lladdr 9c:69:d3:4c:cc:c1 REACHABLE` on the GX10,
  `fe80::828c:65d4:93c6:ad3a lladdr 30:c5:99:3f:6a:d5 REACHABLE` on the robot.
* There is no ARP, because there is no IPv4.

## What was missing, and the exact commands Ryan ran

*(Resolved 2026-09-07 00:34:20Z with Option 1 below. Kept as the record of why
the profiles are static.)*

**Missing: an address that stays.** Both ends run `ipv4.method auto` against a
cable with no DHCP server on it. NetworkManager tries DHCP for 45 s, fails
(`ip-config-unavailable`), retries three more times, then drops the connection
to `disconnected` for **five minutes** — and a disconnected NM device has *no*
addresses, so the IPv6 link-local goes away with it. Measured directly in
`bench/15/partA/09-gx10-nm-cycle-watch.txt`: address and 1.5 ms pings up to
`00:02:42Z`, then `30 (disconnected) | (none) | UNREACHABLE` from `00:02:47Z`
to `00:07:42Z`, back at `00:07:48Z`. `bench/15/partA/11` confirms the robot's
`eth1` is bare at the same moment; the two ends cycle in lockstep, about
0.6 s apart, because they were plugged in together.

**Nothing here can be fixed without `nmcli connection modify`, which needs
polkit on the GX10 and sudo on the Pi. Both are Ryan's.** Two options.

### Option 1, recommended: a static /24 on the link

Gives an IPv4 literal, which is what `BRAIN_HOST`, `REACHYD_URL` and
`CORTEX_WS_URL` want — a zoned IPv6 literal in a WebSocket URL is a fight.
`192.168.88.0/24` collides with nothing here (LAN is `10.0.0.0/24`, docker is
`172.17.0.0/16`). `never-default yes` keeps the LAN default route on Wi-Fi.

On the **GX10**, as `ryan`:

    nmcli connection modify 'Wired connection 3' \
      ipv4.method manual ipv4.addresses 192.168.88.1/24 ipv4.gateway '' \
      ipv4.never-default yes ipv6.method link-local
    nmcli connection up 'Wired connection 3'

On the **robot**, over ssh as `pollen@10.0.0.43`:

    sudo nmcli connection modify 'Wired connection 2' \
      ipv4.method manual ipv4.addresses 192.168.88.2/24 ipv4.gateway '' \
      ipv4.never-default yes ipv6.method link-local
    sudo nmcli connection up 'Wired connection 2'

Then the GX10 is `192.168.88.1` on the link and the robot is `192.168.88.2`,
both permanently, across reboots and replugs.

### Option 2, minimal: let NetworkManager assign IPv4 link-local

No addresses to choose, but they are `169.254/16` and can change.

On the **GX10**:

    nmcli connection modify 'Wired connection 3' ipv4.method link-local ipv6.method link-local
    nmcli connection up 'Wired connection 3'

On the **robot**:

    sudo nmcli connection modify 'Wired connection 2' ipv4.method link-local ipv6.method link-local
    sudo nmcli connection up 'Wired connection 2'

Either option also stops the 45-second DHCP churn in both journals.

**Also missing: any IPv4-only service on the robot.** Both the Reachy daemon
(`:8000`) and `rrrobot`'s debug API (`:8765`) bind `0.0.0.0` — IPv4 only
(`bench/15/partC/05-pi-listeners.txt`) — so neither was reachable over the link
at all while the link had no IPv4 address. That includes the camera JPEG route
task 15 Part E needs, and it is not something a `BRAIN_HOST` change fixes; it
needed Option 1 or Option 2 above. **Resolved**: with the static addresses,
`GET http://192.168.88.2:8765/camera/latest.jpg` answers 200 `image/jpeg` over
the link in 17.8 ms, and `:8000/api/camera/specs` answers too
(`bench/15/partE/07-link-reachability.txt`).

**One correction to the sentence above, from Part E.** The camera is **not** the
Reachy daemon's. `/opt/reachy_overrides/daemon_launcher.sh` starts the daemon
with `--no-media`, so it constructs no media server and owns no camera pipeline;
`rrrobot` owns the camera in-process (`RRROBOT_OWN_CAMERA=1`,
`camera_pipeline.py`), and the JPEG route is **`rrrobot`'s** debug API on
`:8765`. `:8000` is the daemon's control API only. See Part E.1.

**One behaviour to code around, whichever option is chosen:** for a second or
two after the link's address is (re)added, connecting from it fails with
`EADDRNOTAVAIL` — 18 of 20 TCP connects failed that way 1 s after an
activation, and 20 of 20 succeeded 8 s later (`bench/15/partB/02` against
`bench/15/partC/06`). Anything that dials over the link on link-up must retry
rather than treat the first failure as final.

**Also missing, and downstream of Part D step 1** (**resolved**: `BRAIN_HOST` is
`127.0.0.1,10.0.0.44,192.168.88.1` since 01:55:49Z, and `/health` over the link
answers 10/10 at 6.20 ms p50 total, 2.08 ms p50 connect from the robot)**:** at
the time of this measurement the brain bound only the addresses in
`BRAIN_HOST`, then `127.0.0.1,10.0.0.44`
(`ss -tlnp`: `10.0.0.44:18792`, `10.0.0.44:18800`, `127.0.0.1:18792`,
`127.0.0.1:18800`). Nothing of the brain answers on the link, so `/health`
over the link returns `ECONNREFUSED` — measured, `bench/15/partB/02`. That is
Part D step 1's job and is deliberately not done here.

## Files

| file | what |
|---|---|
| `bench/15/partA/01-gx10-enP7s7.txt` | carrier, sysfs, `ethtool`, `ethtool -i` |
| `bench/15/partA/02-gx10-nmcli.txt` | `nmcli --version`, `connection show`, `dev status`, `dev show enP7s7` |
| `bench/15/partA/03-gx10-profile.txt` | the full `Wired connection 3` profile |
| `bench/15/partA/04-robot-eth1.txt` | `ip addr`, driver, sysfs, the `ethtool` refusal |
| `bench/15/partA/05-robot-nmcli.txt` | the robot's NM view and profile list |
| `bench/15/partA/06-gx10-first-ping.txt` | first ping GX10 → robot, `ip neigh` |
| `bench/15/partA/07-robot-first-ping.txt` | first ping robot → GX10, `ip neigh`, routes |
| `bench/15/partA/08-gx10-nm-journal.txt` | the DHCP-fail/reactivate loop in NM's journal |
| `bench/15/partA/09-gx10-nm-cycle-watch.txt` | 5 s samples of state + address + reachability across a full cycle |
| `bench/15/partA/10-robot-nm-journal.txt` | the same loop on the robot, plus "no systemd-networkd, no dhcp client" |
| `bench/15/partA/11-robot-eth1-during-backoff.txt` | the robot's `eth1` bare while the GX10 is in backoff |
| `bench/15/partA/12-robot-usb.txt` | `lsusb -t`, the AX88179 at 480 Mb/s behind two hubs beside the audio device |
| `bench/15/partA/13-gx10-extras.txt` | `nmcli general logging`, `ethtool -S/-k`, interface counters |
| `bench/15/partC/05-pi-listeners.txt` | the daemon and the debug API bound `0.0.0.0`, IPv4 only |
| `bench/15/partD/00-gx10-link-address.txt` | the static addresses as Ryan set them, 00:34:20Z |
| `bench/15/partE/07-link-reachability.txt` | the robot's camera route answering over the link |
| `docs/results/15-head-link-direct.md` | the full task 15 record: Parts A–E, the turn latency on the link, the unplug |
| `bench/15/scripts/` | every script that produced the numbers, with a README |
