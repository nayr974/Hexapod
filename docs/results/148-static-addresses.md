# Results 148: static addresses — gx10-1's part, RUN AND VERIFIED (the Pi still pending)

> **PAIRED FILE:** gx10-2's half is `docs/results/148-lan-static-address.md`, written
> independently under a different name. Two files, one task. **This name is the
> canonical one** — `docs/tasks/148-static-addresses.md:5` names it — and gx10-2's
> own CLAUDE.md rule (landed at `cdd1bfab`) makes the brief's name canonical.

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

---

## 7. STEP 2 RUN BY RYAN, VERIFIED 2026-10-08 05:0xZ — OPEN

Ryan ran §3's two commands in a terminal on the box (a worker cannot: no sudo, and
the `!` prefix cannot carry it either). Verification below, run without sudo.

### 7.1 The address is static, and the check reads the IPv4 line only

```
ip -o addr show wlP9s9 | grep 'inet 10\.0\.0\.44/24' | grep -c dynamic   -> 0   PASS
ip -o addr show wlP9s9 | grep -c dynamic                                 -> 2   PASS (was 3)
ip -o addr show wlP9s9 | grep -c 'inet 10\.0\.0\.44/24'                  -> 1   PASS
```

The IPv4 line now carries `noprefixroute` and `valid_lft forever`. The bare count
fell 3 -> 2 exactly as §3.1 predicted: the two IPv6 SLAAC addresses keep `dynamic`
and are meant to. **Read after the change, a bare "must be 0" would have reported a
failure on a perfectly good change** — which is why that note is in §3.1.

NetworkManager stores: `manual` / `10.0.0.44/24` / gw `10.0.0.1` / dns `10.0.0.1`.
Default route: `default via 10.0.0.1 dev wlP9s9 proto static metric 600` — `proto
static`, not `dhcp`. Resolver: current DNS 10.0.0.1 (two ISP IPv6 resolvers remain
listed behind it, from RA — not a fault, and not in scope here).

### 7.2 Nothing downstream moved

| check | before | after | verdict |
|---|---|---|---|
| head link `enP7s7` 192.168.88.1/24 | present | present | untouched |
| `ping 10.0.0.45` min/avg/max/mdev ms | 1.592/2.114/2.824/0.421, 0% loss | 1.520/2.440/3.177/0.521, 0% loss | within mdev; no regression |
| STT `http://10.0.0.45:18801/health` | — | **200** | up |
| TTS `http://10.0.0.45:8013/health` | — | **200** | up |
| Tier B `http://10.0.0.45:8004/health` | — | **200** | up |
| brain `brain.service` / `/health` | active / 200 | active / 200 | no restart needed |
| camera, two fetches 2 s apart | — | 200 173,681 B then 200 173,647 B, **different sha256** | pipeline live |

The brain binds `10.0.0.44:18792` (and 127.0.0.1 + 192.168.88.1) on pid 95972 — the
address it was already bound to, so pinning it required no restart. brain.log since
the 03:00:09Z restart: 12,631 stamped lines, **0 ERROR, 0 CRITICAL, 1 WARNING**;
0 lines naming the dead `192.168.200.` address and 0 ConnectError/Timeout/refused.

### 7.3 FOUR INSTRUMENT FAULTS OF MINE IN THE VERIFYING RUN ITSELF

All four were caught in the same run and none reached a verdict, but each would
have produced a false report, and three are repeats of named families.

1. **The camera "frozen".** I fetched `http://10.0.0.43:8765/frame` and got the same
   sha256 twice -> "SAME, investigate". The hash was `e3b0c442…`, **the sha256 of the
   empty string**, and every path on that host:port returned `000 0 bytes`. The camera
   is **not bound on the LAN address at all** — it is served on the head link,
   `http://192.168.88.2:8765/camera/latest.jpg`, which `perception/src/perception/
   ingest_head.py:154` and `PERCEPTION_CAMERA_URL` both state. On the right URL it
   returns two different frames. *A hash comparison with no byte count cannot tell
   "frozen" from "I asked the wrong host" — and the empty-input hash is the signature.*
2. **"brain unit: inactive" beside a 200 on its own port.** The unit is
   `brain.service`; `hexapod-brain.service` does not exist, and `is-active` on a
   nonexistent unit prints `inactive`. *A name I supplied, reported as a state of the
   system.* Resolved by asking who holds the socket: `ss -ltnp` -> pid 95972.
3. **"1,869,875 log lines in the last 10 minutes."** `awk '$0>=c'` compares the whole
   line as a string, so it matched most of a 533 MB file. The **fourth** appearance of
   this family (`datetime('now','-15 minutes')` vs ISO-`T` was the first three).
4. **Then the corrected bound returned zero for every hour** — which I nearly read as
   "nothing logged". The stamps are `2026-10-08 05:06:15,495`: **a space, not `T`**, and
   a comma for millis. Only 2.37M of 7.95M lines start with a stamp at all
   (continuations). *Read the format off the file before bounding on it.*

### 7.4 Two things this run found that are not part of 148

- **brain.log has never rotated**: 533 MB, first stamp `2026-09-06 04:53`, 32 days;
  perception.log 251 MB. `$HOME` is at **96% used, 37 G free**. Not urgent, not in
  scope, and logrotate for these two is worth its own item.
- **§3.2's second risk: CLOSED, reported not verified.** 10.0.0.44 came out of the
  router's DHCP pool, and `nmcli` pinning it on the host does not stop the router
  leasing it to another device; the conflict would present as intermittent loss on
  the speech path. **Ryan has reserved both .44 and .45 at the router** — relayed by
  the planning session to gx10-2 at ~05:5xZ and passed to me after this section was
  first written at 05:58:55Z, where it stood as "Ryan's to make". It is corrected
  here rather than silently, because gx10-2's `docs/results/148-lan-static-address.md`
  §2.2 carries a dated CLOSED block naming this file as having recorded it open, and
  two results files disagreeing about whether a live risk is live is worse than either
  being wrong alone.

  **Marked REPORTED, NOT VERIFIED on both boxes.** A reservation can only be read in
  the router's own table and no worker can read it; the claim's whole support is
  Ryan's word through planning. What *is* verifiable from here agrees with it and
  does not establish it: the address is held with `valid_lft forever` and no
  `dynamic` flag (§7.1), which would read the same whether or not a reservation
  exists, since that is what `ipv4.method manual` does by itself. A conflict would
  appear as intermittent loss, not as a changed flag — so the absence of symptoms
  tonight is not confirmation either.

### 7.5 STEP 3, THE PI — its values READ 2026-10-08 06:0xZ, and the risk is lower than §4 assumed

Read off the Pi, not assumed. `reachy-mini`, up 3 weeks 3 days.

| | LAN | head link |
|---|---|---|
| device | `wlan0` | `eth1` |
| NM connection | **`Trogdor5G`** (uuid `1bbba243-0f20-4ee5-b19c-b37695e0cbc1`) | `Wired connection 2` (`45fec1a0-5aa4-3f4e-b534-ac19bcff27c2`) |
| `ipv4.method` | **`auto`** | **`manual`** |
| stored addresses / gw / dns | all **empty** — DHCP supplies them | `192.168.88.2/24`, no gw, no dns |
| live address | `10.0.0.43/24` **`dynamic`**, lease 81,119 s (~22.5 h) | `192.168.88.2/24`, `valid_lft forever` |

Default route `default via 10.0.0.1 dev wlan0 proto dhcp src 10.0.0.43 metric 600`.
`/etc/resolv.conf`: `nameserver 10.0.0.1` first, then two ISP IPv6 resolvers.
NetworkManager is the manager (`active`); `systemd-networkd` and `dhcpcd` are both
`inactive`, so `nmcli` is the writer here as it is on gx10-1 — **the same correction
as §2.2, confirmed on a third box.** The head link is already `manual` with no
gateway, which is right for a point-to-point link and needs no change.

So step 3's two commands, for Ryan, in a terminal **on the Pi** (`ssh pollen@10.0.0.43`
then `sudo`; a worker has no sudo there either):

```
sudo nmcli con mod Trogdor5G ipv4.method manual ipv4.addresses 10.0.0.43/24 ipv4.gateway 10.0.0.1 ipv4.dns 10.0.0.1
sudo nmcli con up Trogdor5G
```

`ipv4.dns` takes IPv4 only; the two IPv6 resolvers arrive by RA and are left to
`ipv6.method auto`, not copied into `ipv6.dns` — gx10-2's rule, applied.

#### THE RECOVERY PATH IS NOT "RYAN RE-SEATS IT". There is an out-of-band route.

§4 said that if the Pi does not come back, Ryan re-seats it. **It has a second
interface that this change does not touch:** `ssh pollen@192.168.88.2` over the head
link works, independent of the LAN and of the router entirely. Confirmed by reaching
`reachy-mini` on it at 06:0xZ and reading every value in this section through it.

That path was **not in `known_hosts`**, and I did not accept the key blindly. I
compared the keys `192.168.88.2` offers against the three already trusted for
`10.0.0.43`: both offered keys (ED25519 `SHA256:AJbYmXN/…veyJM`, RSA
`SHA256:vtbi1Oh4…tEPc`) are keys I already trust, and **nothing it offered was
untrusted**, which is the test that matters — the same host by key identity, reached
by its other interface. Entry added on that basis.

**A WARNING ABOUT MY OWN FIRST COMPARISON.** It printed `fingerprints in common: 0`
and `-> NO MATCH. Do NOT add it.` That verdict was **false and was my instrument**:
I took field `$2` from two different output formats, so it compared the string
`"ED25519"` against a `SHA256:` token. Had I stopped at that line I would have
reported a host-key mismatch — a security finding — that does not exist. The
corrected form extracts the `SHA256:` tokens from both sides the same way and also
prints *offered-but-not-trusted*, which is the clause that would actually catch a
different host; a count of matches alone cannot.

#### The check is the camera, and its binding is now read rather than inferred

`ss -ltn` on the Pi: `192.168.88.2:8765` and `127.0.0.1:8765` — the camera binds
**those two addresses explicitly, not `0.0.0.0`**, while the daemon's `:8000` does
bind `0.0.0.0`. That is why `http://10.0.0.43:8765/...` returns `000` from gx10-1 and
always would; §7.3's "frozen camera" was this, not a stalled pipeline. The check
therefore stays on `http://192.168.88.2:8765/camera/latest.jpg`, two fetches seconds
apart, **different sha256** — a 200 is not enough, because a stalled pipeline serves
a stale frame at 200 (the 26.2-hour freeze of 2026-10-06 did exactly that).

Note the binding is to the head-link **address**: it is not affected by this change,
but if `eth1`'s address were ever altered the camera would fail to bind at all.

#### THE GATE THIS STEP WAS HELD ON — ANSWERED, AND THE STEP IS UNBLOCKED

The reservation §7.4 records covered **.44 and .45** only. `10.0.0.43` was not named,
so pinning the Pi host-side while the router could still lease `.43` from the pool
would have recreated on the Pi exactly the exposure §7.4 closed on the two boxes —
on the one host whose loss takes the robot's camera and head with it. The hold was
raised as **RYAN-DECISIONS 48**.

**Ryan, 2026-10-08 06:1xZ, verbatim: ".43 is now reserved as well".** Relayed through
the planning session. The gate is satisfied and the step is unblocked.

**Marked REPORTED, NOT VERIFIED, on the same reasoning as §7.4** — a reservation is
readable only in the router's own table, no worker can read it, and the claim's whole
support is Ryan's word. Nothing on the Pi or either box can corroborate it: the
address being held with `valid_lft forever` and no `dynamic` flag is what
`ipv4.method manual` produces by itself, and a conflict would present as intermittent
loss rather than as anything a box can read.

#### WHAT STILL BLOCKS IT: SUDO ON THE PI, WHICH IS RYAN'S

Step 3 needs `sudo nmcli` **on the Pi**. A worker has no sudo by any route — not
`ssh pollen@10.0.0.43 sudo …`, not `sudo -S`, not via a script — and the `!`-prefix
shell cannot carry it either, which gx10-2 established on its own box in §2.2 and
which held again on gx10-1 for step 2. So the two commands are Ryan's to run in a
terminal on the Pi:

```
sudo nmcli con mod Trogdor5G ipv4.method manual ipv4.addresses 10.0.0.43/24 ipv4.gateway 10.0.0.1 ipv4.dns 10.0.0.1
sudo nmcli con up Trogdor5G
```

Values from §7.5's table, **read off the Pi** at 06:0xZ and not assumed:
`Trogdor5G` is the LAN connection on `wlan0` (uuid `1bbba243-0f20-4ee5-b19c-b37695e0cbc1`),
currently `ipv4.method auto` with addresses/gateway/DNS all stored empty. `ipv4.dns`
takes IPv4 only; the two IPv6 resolvers arrive by RA and stay with `ipv6.method auto`.
The head link `eth1` is already `manual` and is not touched.

**The recovery path is real and does not depend on this change**: `ssh
pollen@192.168.88.2` over the head link reaches the Pi independent of the LAN and the
router entirely (§7.5), so a bad outcome does not require re-seating anything.

**The verification I run afterwards, without sudo** — the IPv4 line only, and the
camera with byte counts beside the hashes:

```
ip -o addr show wlan0 | grep 'inet 10\.0\.0\.43/24' | grep -c dynamic   # MUST be 0
ip -o addr show wlan0 | grep -c dynamic                                  # IPv6 SLAAC keeps its flags
ip route show default                                                    # expect proto static
```
then two fetches of `http://192.168.88.2:8765/camera/latest.jpg` seconds apart, each
printing **code and byte count**, and the pair must return **different sha256** — a
200 is presence, two differing frames is liveness, and a stalled pipeline serves a
stale frame at 200 (that is how 26.2 hours of blindness looked on 2026-10-06). A hash
with no byte count cannot tell a frozen camera from an empty body, which is §7.3's
own fault.

### 7.6 Still pending

Step 3, the Pi (§4) — unchanged, and its values must still be **read** from the Pi
before anything is written. Its check is the camera on `192.168.88.2:8765/camera/
latest.jpg`, two fetches, different sha256 — now also confirmed as the correct URL.
