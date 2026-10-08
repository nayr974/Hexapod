# Results 148: static addresses — gx10-1's part, PREPARED NOT RUN

**Box:** gx10-1. **Written:** 2026-10-08 ~03:1xZ by gx10-1's session.
**Brief:** task 148. **Ryan, 2026-10-08, verbatim:** *"static seems like the way
to go"*.

> **NOTHING IN STEP 2 OR 3 HAS BEEN RUN.** Both need `sudo`, and a worker does
> not use `sudo` (CLAUDE.md). The exact commands are in §3 and §4 for Ryan to
> run in this session, as the brief directs.

---

## 1. THE STATE, read 2026-10-08 03:1xZ

| interface | address | flag | connection | manager |
|---|---|---|---|---|
| `wlP9s9` **WIFI** | **10.0.0.44/24** | **`dynamic`, lease 22 h** | `Trogdor6G` (uuid `82a79774-42ac-4c79-a1e6-edd5483ef004`) | NetworkManager |
| `enP7s7` wired | 192.168.88.1/24 | `noprefixroute`, **no `dynamic`** | `Wired connection 3` (uuid `ca5b37b7-…`) | NetworkManager |

* Default route: `via 10.0.0.1 dev wlP9s9 proto dhcp src 10.0.0.44 metric 600`.
* DNS: **10.0.0.1** (link 7, `wlP9s9`; `enP7s7` has `Current Scopes: none`).
* `NetworkManager` **and** `systemd-networkd` are both active.
* `nmcli -f ipv4 con show Trogdor6G` → **`ipv4.method: auto`**, with
  `ipv4.addresses`, `ipv4.gateway` and `ipv4.dns` all `--`.

### 1.1 THE HEAD LINK IS ALREADY STATIC — step 3's premise is half met here

`Wired connection 3` already reads `ipv4.method: manual`, `ipv4.addresses:
192.168.88.1/24`, no gateway. **So this box's side of the head link needs no
change at all**, and the only address of mine that is dynamic is the LAN one.

## 2. TWO CORRECTIONS TO THE BRIEF, found by reading rather than assuming

### 2.1 THIS BOX'S LAN IS ON WIFI, NOT ON THE SWITCH

The brief's premise is *"the boxes and the robot keep talking over the switch
with the router's uplink unplugged"*. **gx10-1 reaches the LAN over `wlP9s9`,
wireless** — its wired port is the Pi head link. `ip route get 10.0.0.45` returns
`dev wlP9s9`, so **the brain's STT, TTS and Tier B traffic now crosses wifi to
the access point and back down to the switch.** Consequences worth stating:

* With the router's uplink unplugged the LAN survives (the AP is the router) —
  but **if the router itself is off, this box loses the LAN entirely and with it
  the robot's voice**, while gx10-2 and the Pi, both wired to the switch, would
  still see each other. The switch is not a fallback for gx10-1.
* **Baseline measured now, because the fabric figures it will be compared against
  were a dedicated wired point-to-point link:** `ping 10.0.0.45` ×5 →
  **min/avg/max/mdev 1.592 / 2.114 / 2.824 / 0.421 ms, 0% loss.**

### 2.2 `netplan try` IS THE WRONG WRITER FOR THIS INTERFACE

The brief says write a static stanza, `netplan generate`, `netplan try`. On this
box the LAN connection is **owned by NetworkManager**, and
`/etc/netplan/90-NM-82a79774-….yaml` is **generated from it** — the `90-NM-*`
files are NM's output, not its input. Hand-writing a stanza there would be
overwritten on the next NM write, and a competing netplan file for an
NM-managed wifi connection is a second source of truth for one interface.
**`nmcli` is the writer here; netplan is the artefact.** (All seven
`/etc/netplan/*.yaml` are `-rw------- root`, so unreadable to me — their content
is inferred from `nmcli`, and that inference is why the commands below use
`nmcli` and touch no file directly.)

## 3. STEP 2, EXACTLY — for Ryan to run in this session

**Same address, so `brain.env`, the head link and every fixture stay as they are
and no brain restart is needed.**

```bash
sudo nmcli con mod Trogdor6G \
    ipv4.method manual \
    ipv4.addresses 10.0.0.44/24 \
    ipv4.gateway 10.0.0.1 \
    ipv4.dns 10.0.0.1
sudo nmcli con up Trogdor6G
```

### 3.1 Then the verification, which I can run without sudo

```bash
# THE IPv4 LINE ONLY. A bare `grep -c dynamic` returns 3 here, not 1: the two
# IPv6 SLAAC addresses carry `dynamic` too and are MEANT to, so "must be 0"
# would read as a failed change after a perfectly good one. Caught before this
# file was committed.
ip -o addr show wlP9s9 | grep 'inet 10\.0\.0\.44/24' | grep -c dynamic   # MUST be 0
ip -o addr show wlP9s9 | grep -c dynamic                                  # still 2 (IPv6), not 0
nmcli -f ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns con show Trogdor6G
ip route show default                          # via 10.0.0.1 dev wlP9s9, no 'proto dhcp'
resolvectl status | grep -A3 'Link 7'          # Current DNS Server: 10.0.0.1
curl -s -o /dev/null -w '%{http_code}\n' http://10.0.0.45:18801/health   # 200
curl -s -o /dev/null -w '%{http_code}\n' http://10.0.0.45:8013/health    # 200
curl -s -o /dev/null -w '%{http_code}\n' http://10.0.0.45:8004/v1/models # 401
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:18792/health   # 200
```

### 3.2 THREE RISKS, named before the command is run

1. **`nmcli con up` HAS NO ROLLBACK TIMER.** `netplan try` reverts after 120 s if
   nobody confirms; `nmcli` does not. A wrong value leaves this box off the LAN
   with no automatic way back. **Mitigated by who runs it:** Ryan, at a local
   terminal, with the Pi head link (`192.168.88.1`, wired, already static and on
   a different connection) unaffected either way. The way back is
   `sudo nmcli con mod Trogdor6G ipv4.method auto` and `con up` again.
2. **THE ADDRESS MUST BE OUTSIDE THE ROUTER'S DHCP POOL, OR RESERVED FOR THIS
   MAC.** Keeping the current address as a static one is the brief's whole point
   — but 10.0.0.44 was *issued from the pool*, so unless it is excluded or
   reserved, **the router may later hand 10.0.0.44 to another device and produce
   an address conflict**, which presents as intermittent loss rather than a
   clean failure. **A DHCP reservation on the router achieves the same fixity
   without that risk and is the safer form of the same decision.** This is
   Ryan's to choose; it is not a reason to delay the static address, only a
   thing to know. The same applies to gx10-2's 10.0.0.45 and the Pi's 10.0.0.43.
3. **The LAN drops for a moment on `con up`, and the speech path rides it** — so
   STT/TTS are briefly unreachable and any voice turn in flight dies. Downtime is
   not a concern (Ryan, repeatedly), and the robot is muted right now in any
   case, so there is nothing in flight to lose.

IPv6 stays SLAAC/dynamic on `wlP9s9`; only IPv4's method changes. Nothing here
touches the fabric adapter — no driver, no power state (RYAN-DECISIONS 47).

## 4. STEP 3, THE PI — prepared, not run, and its premise re-checked

The Pi is reachable and healthy right now: the daemon answers 200 with app
`body` `running`, and the camera returns genuinely different frames. Its LAN
address is 10.0.0.43 and the head link is 192.168.88.2.

**Before any command runs, the Pi's own current values must be read**, because
this box cannot see them and the brief's "same address, gateway, DNS" has to come
from the Pi, not from an assumption:

```bash
ssh pollen@10.0.0.43 "nmcli -t -f NAME,DEVICE,TYPE,STATE con show --active; \
    ip -o addr show; ip route show default; resolvectl status | head -30"
```

Then, with those values substituted (shown here with the address the Pi
currently has — **do not run it until the read above confirms the connection
name, prefix, gateway and DNS**):

```bash
ssh pollen@10.0.0.43 "sudo nmcli con mod '<CONNECTION NAME FROM THE READ>' \
    ipv4.method manual ipv4.addresses 10.0.0.43/<PREFIX> \
    ipv4.gateway <GATEWAY> ipv4.dns <DNS>; \
    sudo nmcli con up '<CONNECTION NAME FROM THE READ>'"
```

**The check, and it is the camera rather than the address:** the daemon's
`/api/apps/current-app-status` answering `running`, and **two camera fetches
several seconds apart returning DIFFERENT sha256** — a stalled pipeline serves a
stale frame at HTTP 200, which is how 26.2 hours of blindness looked on
2026-10-06 (results 146 §0). A 200 alone is not a check.

**If the Pi does not come back, Ryan re-seats it** (the brief). A worker cannot
`sudo systemctl restart reachy-mini-daemon` on the Pi, which is the only lever
when the daemon's own state field sticks (task 111).

## 5. STEP 1: gx10-2 goes first, and I am waiting on it

The brief's order is gx10-2 first on 10.0.0.45, then my probe and a "still
answering" message back to it. **gx10-2's old session went offline in the reboot
and Ryan is starting a new one; I have had no `netplan try` message from it.**
Probed at 03:1xZ and again before writing this, all three answer from here
(STT /health 200, TTS /health 200, Tier B /v1/models 401, against the dead
fabric's 000 as a control), so **nothing on gx10-2 has moved yet** and my probe
is ready the moment it says it has run the command.

## 6. What is NOT in this file

147 Part B's tracked-tree sweep (the dead address still in `quiet_gate`'s
defaults, `speech-arm.sh`, four source files and six tests) — that is 147's
record and comes after this, by the brief's own order.
