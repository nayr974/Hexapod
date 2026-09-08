# gx10-1's internet through gx10-2, over the ConnectX-7

Written on `gx10-2` 2026-09-07. **Ryan applied this on 2026-09-08**, with
one correction and one addition that are folded in below: ufw was not
running (section 0), so it had to be enabled first (section 3a). Every step
is Ryan's, with `sudo`. The worker has applied nothing and changed nothing
on the box — not an address, a firewall rule, a sysctl, a NetworkManager
profile or a unit — either to write this file or to verify it.

> **Read section 3b before applying anything.** Sections 3 and 3a describe a
> ufw configuration that was superseded hours after it was written: Ryan
> decided against running a packet filter on this box and replaced it with an
> nftables ruleset that does NAT and MSS clamping only. They are kept intact
> because a recipe applied and then reversed is more useful whole than tidied
> away, and because section 3b's account of what replaced them is where the
> night's incident starts. **No service on this box needs an allow rule.**

**State as verified read-only at 2026-09-08T01:33Z, after Ryan's run:**

```
enp1s0f0np0    192.168.200.2/30  mtu=9000  carrier=1
enP2p1s0f0np0  192.168.201.2/30  mtu=9000  carrier=1
192.168.200.0/30 dev enp1s0f0np0 proto kernel scope link src 192.168.200.2
192.168.201.0/30 dev enP2p1s0f0np0 proto kernel scope link src 192.168.201.2
default via 10.0.0.1 dev enP7s7 metric 100      (wired, temporary)
default via 10.0.0.1 dev wlP9s9 metric 600      (Wi-Fi, the standing fallback)
/proc/sys/net/ipv4/ip_forward = 1
/etc/ufw/ufw.conf: ENABLED=yes

engine listeners, still on Wi-Fi (section 5 not applied):
  10.0.0.46:8004   10.0.0.46:8013   10.0.0.46:18801   (+127.0.0.1:8013)
STT socket:  ESTAB 10.0.0.46:18801 <- 10.0.0.44:35368   lastrcv 56 ms
engines:  tier-b-vllm 735161, tts-qwen3-vc 736972, stt-nemo-speech 737520
          all active, NRestarts=0
```

The netplan of `netplan-gx10-2.yaml` is applied and correct: both fabric
NICs hold their /30 at MTU 9000. The robot is still talking.

One thing to watch rather than act on: that STT socket shows
`retrans:0/11`, `dsack_dups:2`, `rcv_ooopack:50` and a congestion window
collapsed to `cwnd:2 ssthresh:2`. It is carrying audio fine
(`lastrcv` 56 ms), and this is what a Wi-Fi path looks like under
retransmission — which is the argument section 5 is making, and a number to
compare against if the speech hop ever does move to the fabric.

The design point, after the planning session's amendment: **nothing here
names this box's uplink.** The wired port is temporary — the robot will be
mobile — and Wi-Fi stays the secondary link on both boxes. So the NAT
follows whatever interface carries this box's default route at the time,
and the forward rules name only the *fabric* interfaces, which are the
ones that will not change.

---

## 0. What the box actually reports

**`enP7s7` is up, and it is the same house LAN — not a second uplink.**

```
enP7s7   UP  10.0.0.45/24  carrier=1  speed=1000Mb/s  Twisted Pair  mtu=1500
wlP9s9   UP  10.0.0.46/24
default via 10.0.0.1 dev enP7s7 proto dhcp src 10.0.0.45 metric 100
default via 10.0.0.1 dev wlP9s9 proto dhcp src 10.0.0.46 metric 600
```

It came up at **2026-09-07T23:24:52Z** (`NetworkManager: dhcp4 (enP7s7):
new lease, address=10.0.0.45`, connection `Wired connection 3`) and took
the default route at metric 100, ahead of Wi-Fi at 600. Same gateway
`10.0.0.1` as Wi-Fi.

This box therefore already has exactly the arrangement the amendment
describes: two uplinks, wired preferred, Wi-Fi as the standing fallback,
both on the same LAN. The rules below are written against that shape and
keep working when the wired port is unplugged and Wi-Fi becomes the
default on its own.

gx10-1 is not gaining internet it lacked — it has Wi-Fi at `10.0.0.44`
today. It is gaining a better path, and getting its bulk traffic off the
Wi-Fi that the robot's speech is sharing.

**Timing note, since it would be natural to connect the two events:**
`enP7s7` came up at 23:24:52Z. The robot's unresponsiveness was reported
around 20:40Z, nearly three hours earlier, and the engines were serving
normally at 21:06Z. The wired port cannot have caused it.

**The box's firewall is `ufw` — but it was NOT running.**

**Correction, 2026-09-08, after Ryan applied this recipe.** The first
version of this file said "ufw, active and enabled". That was wrong, and
section 3's `ufw reload` printed `Firewall not enabled (skipping reload)`
to prove it: `ufw status` was **inactive**. ufw was installed and
configured, and nothing was filtering.

The mistake was reading the wrong thing. `systemctl is-enabled ufw` and
`is-active ufw` both said `enabled` / `active`, and I took that for the
firewall's state. It is not. ufw's systemd unit is active whenever the unit
is installed; whether the *firewall* is up is `ENABLED=` in
`/etc/ufw/ufw.conf`, which `ufw status` reads. The two are independent, and
the unit says `active` over a firewall that is doing nothing.

`/etc/ufw/ufw.conf` is mode **644** — world-readable. The authoritative
source was available to a plain `grep` the whole time and I used a proxy
for it instead. That is the lesson worth keeping from this: when a check is
cheap and direct, a plausible indirect signal is not a substitute for it.

What the state actually was, and is now:

```
before:  ufw status = inactive          ENABLED=no    nothing filtering
after:   ufw status = active            ENABLED=yes   section 3a's rules
nftables      disabled / inactive        (/etc/nftables.conf exists, unused)
iptables      v1.8.10 (nf_tables backend)
/etc/default/ufw: DEFAULT_INPUT_POLICY="DROP"  DEFAULT_FORWARD_POLICY="DROP"
```

The choice to extend ufw rather than write an nftables ruleset still
stands, and is in fact stronger than the reason first given: ufw was not
merely the incumbent, it was a firewall already configured and simply never
switched on. Turning it on is a smaller change than introducing a second
manager of the same `nf_tables` backend.

**So this file does not write an nftables ruleset.** `ufw` and a separate
`nftables.service` are two managers of one `nf_tables` backend; enabling
the second alongside the first is how a box ends up with a firewall nobody
can reason about. Everything below extends ufw, which is what is already
running and what will still be running after a reboot.

---

## 1. IP forwarding

`net.ipv4.ip_forward` currently reads **`1`** — but only because Docker set
it at runtime. It is in no config file, so it is not a property of the box,
it is a side effect of a daemon. Make it explicit:

```
sudo install -m 644 -o root -g root /dev/stdin /etc/sysctl.d/99-hexapod-forward.conf <<'EOF'
# gx10-1 reaches the LAN and the internet through this box over the
# ConnectX-7 fabric (bench/17/pair/forwarding-gx10-2.md). Docker also turns
# this on at runtime; this file is what makes it true without Docker.
net.ipv4.ip_forward=1
EOF
sudo sysctl --system
```

**The trap, and it is a real one.** `/etc/default/ufw` sets
`IPT_SYSCTL=/etc/ufw/sysctl.conf`, which means **ufw re-applies its own
sysctl file every time it reloads**, and that file does not enable
forwarding. A `/etc/sysctl.d/` setting survives a reboot and is then
silently reverted by the next `ufw reload`. Both must be set.

**`/etc/ufw/sysctl.conf`** — add this line (the stock file ships it
commented out). Note the slashes: that file uses `/` separators, not `.`.

```
net/ipv4/ip_forward=1
```

---

## 2. NAT and MSS clamping, tied to the route and not to an interface

These go in `/etc/ufw/before.rules`, in `*nat` and `*mangle` blocks placed
**above** the existing `*filter` line at the top of that file. Change
nothing else in it.

```
# --- hexapod pair fabric: gx10-1's egress through this box ---------------
# bench/17/pair/forwarding-gx10-2.md. The two /30s are the two virtual NICs
# of the one QSFP cage; both are configured because NCCL_IB_MERGE_NICS=1
# needs both, so either can source forwarded traffic.
#
# NO `-o` HERE, ON PURPOSE. The uplink is not named: MASQUERADE rewrites the
# source to whatever address the chosen route's interface holds, so this
# rule is correct on wired today, on Wi-Fi when the wired port is unplugged
# (the robot is going mobile), and on whatever replaces either. The only
# exclusion is the fabric itself -- `! -d` keeps a packet that is going back
# out the fabric from being masqueraded.
*nat
:POSTROUTING ACCEPT [0:0]
-A POSTROUTING -s 192.168.200.0/30 ! -d 192.168.200.0/30 -j MASQUERADE
-A POSTROUTING -s 192.168.201.0/30 ! -d 192.168.201.0/30 -j MASQUERADE
COMMIT

# The fabric is MTU 9000 and every uplink this box has is 1500. Without
# this, TCP through here negotiates an MSS the return path cannot carry and
# large transfers hang rather than fail: the box sends ICMP frag-needed and
# PMTU discovery then depends on nothing along the path dropping ICMP, which
# is not safe to assume on the open internet. `--clamp-mss-to-pmtu` takes
# the MTU from the route actually chosen, so it too needs no interface name
# and stays right when the uplink changes.
*mangle
:FORWARD ACCEPT [0:0]
-A FORWARD -p tcp --tcp-flags SYN,RST SYN -s 192.168.200.0/30 ! -d 192.168.200.0/30 -j TCPMSS --clamp-mss-to-pmtu
-A FORWARD -p tcp --tcp-flags SYN,RST SYN -s 192.168.201.0/30 ! -d 192.168.201.0/30 -j TCPMSS --clamp-mss-to-pmtu
COMMIT
# --- end hexapod pair fabric ---------------------------------------------
```

---

## 3. The forward rules: out of the fabric to anywhere else, and nothing else

`DEFAULT_FORWARD_POLICY` stays **`DROP`**. Do not change it to `ACCEPT` —
that forwards anything between any two interfaces.

ufw evaluates route rules in the order they are added and takes the first
match, so **the two denies must be added first**:

```
# 1. never between the two fabric NICs -- they are two views of one cable to
#    one peer, and routing between them is meaningless
sudo ufw route deny  in on enp1s0f0np0   out on enP2p1s0f0np0
sudo ufw route deny  in on enP2p1s0f0np0 out on enp1s0f0np0

# 2. then: out of either fabric NIC to anywhere else. No `out on` clause, so
#    this follows the uplink of the day rather than naming one.
sudo ufw route allow in on enp1s0f0np0   from 192.168.200.0/30
sudo ufw route allow in on enP2p1s0f0np0 from 192.168.201.0/30
```

**There are deliberately no rules in the reverse direction.** Return
traffic for a connection gx10-1 opened is accepted by ufw's own
`ESTABLISHED,RELATED` state match at the top of the forward chain. An
`in on <uplink> out on <fabric>` allow rule would let the LAN open *new*
connections into gx10-1, which is the one thing this must not do.
Conntrack gives the return path for free; an explicit rule would give away
more than that. This is also why nothing here names the LAN interface:
there is no rule for it to appear in.

Enable and check:

```
sudo ufw reload
sudo ufw status verbose                                  # the two denies, then the two allows
sudo iptables -t nat -S POSTROUTING | grep 192.168.20    # the two MASQUERADE rules
sudo sysctl net.ipv4.ip_forward                          # must still be 1
```

Run that last check **after** `ufw reload`, not before — it is section 1's
trap, and this is how you catch it.

### gx10-1's side (not this box's, and not applied here)

Its interface names must be read on that box; the launch plan warns against
assuming they match this one's, and that applies to netdevs as well as to
RDMA devices.

```
# on gx10-1, once its netplan is applied:
default via 192.168.200.2 dev <its fabric NIC>  metric 100
default via <its Wi-Fi gw>  dev <its Wi-Fi NIC> metric 600   # keep this
```

**gx10-1 always exits through this box's best uplink.** It sends everything
to `192.168.200.2`; this box then chooses between wired and Wi-Fi by its
own route metrics, and the masquerade follows that choice with no
configuration on either side. When Ryan unplugs the wired port for the
robot to move, gx10-1's traffic moves to this box's Wi-Fi by itself.

**It falls back to its own Wi-Fi only if the fabric itself is down.**
That fallback is carrier-driven: if the DAC is unplugged or this box powers
off, gx10-1's fabric NIC loses carrier, its `metric 100` default is
withdrawn, and the `metric 600` Wi-Fi default takes over. Keeping that
lower-priority Wi-Fi default in place is the whole of the insurance and
costs nothing. **The gap it does not cover** is this box being *up with the
link up but not forwarding* — the first seconds of a reboot, or a botched
`ufw reload`. Carrier is fine, so gx10-1 keeps sending into a black hole.
That is a real hole; it is small, and closing it properly means a health
check rather than a route metric.

**DNS for gx10-1:** the router's resolver first, a public one second, both
reached through the masquerade either way.

```
10.0.0.1        # the router, same resolver this box uses on either uplink
1.1.1.1         # second, so a router reboot does not take name resolution with it
```

---

## 3a. Turning ufw on — the step this file originally missed

Because ufw was inactive, section 3's rules had nothing to load into.
**These come first.** They are what Ryan ran on 2026-09-08, recorded here so
the recipe is complete and so the box can be rebuilt from this file alone.

```
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp

# the three speech engines, to the LAN and to both fabric subnets
sudo ufw allow from 10.0.0.0/24      to any port 8004,8013,18801 proto tcp
sudo ufw allow from 192.168.200.0/30 to any port 8004,8013,18801 proto tcp
sudo ufw allow from 192.168.201.0/30 to any port 8004,8013,18801 proto tcp

sudo ufw --force enable
```

Then section 3's route rules, then `sudo ufw reload`, which now does
something.

**Why 22/tcp first, and why it is not optional.** `default deny incoming`
takes effect the instant `enable` runs. Without an SSH allow already in
place, enabling ufw over SSH locks the operator out of the box mid-command.
This box is usually reached over Remote Control rather than SSH, which
makes it *easier* to forget, not safer to omit.

**Why the fabric subnets are listed separately from the LAN.** The engines
bind `10.0.0.46` today, so the LAN rule is the one carrying the robot's
speech right now, and the two fabric rules are inert. They are added now
anyway so that section 5's bind-address move is a one-line change to
`box.env` and not a change to `box.env` *plus* a firewall rule discovered at
the worst moment. The cost of an unused allow to a /30 that only one machine
can be on is nothing.

**The robot kept talking through the enable, and the reason is worth
knowing.** Established connections survive `ufw enable` — conntrack matches
them before any new rule is consulted — so the brain's live STT WebSocket
was never cut. It has since reconnected on a new port (`10.0.0.44:35368`,
where it was `:59238`) and been accepted, which is the actual evidence that
the allow rules are right: a rule that only *seemed* to work would have
failed at that reconnect, not at the enable.

**From now on, any new service on this box needs its own `ufw allow`.**
This is the standing consequence of section 3a and the thing most likely to
cost an hour later. Until 2026-09-08 nothing was filtered and any port a
process bound was reachable from the LAN. That is no longer true. A new
engine, a new metrics endpoint, a debug server, a second TTS on another
port, a `python -m http.server` to move a file between boxes — each needs

```
sudo ufw allow from <source> to any port <port> proto tcp
```

or it will bind successfully, log nothing, and simply not be reachable. The
failure mode is a connection timeout on the *client*, on the other box, with
a healthy-looking server here — which is exactly the shape of the two hours
that gets spent looking at the server first. `sudo ufw status verbose` is the
first thing to check when a service on this box is unreachable and its own
log looks fine.

Docker is the one exception, and not a welcome one: it writes its own
`iptables` rules and a published container port bypasses ufw entirely. The
TTS container publishes on `10.0.0.46:8013` and reaches the LAN whether ufw
allows it or not. The allow above is still written, because the day that
container is run without `-p` or behind a different network mode, the rule
is what keeps it working.

---

## 3b. Superseded, 2026-09-07/08: no firewall at all

**Sections 3 and 3a were superseded the same night they were written.** Ryan
decided against running a packet filter on this box, and applied the change
himself. Recorded here rather than by deleting sections 3 and 3a, because a
recipe that was applied and then reversed within hours is more useful intact
than tidied away — and because the state it left behind is what the incident
below came out of.

### What is in place

```
/etc/ufw/ufw.conf:  ENABLED=no
ufw unit:           is-enabled=disabled   is-active=active
nftables unit:      is-enabled=enabled    is-active=active
/proc/sys/net/ipv4/ip_forward = 1
```

Note the ufw unit still reads `is-active=active` with the firewall disabled.
That is the same trap section 0 corrects: the unit's state and the
firewall's state are independent, and `ufw.conf`'s `ENABLED=` is the
authority. It is world-readable (mode 644), which is the sudo-free check.

`nft list ruleset` needs root and was not attempted. `/etc/nftables.conf` is
world-readable and is the authoritative source, so it was read instead:

```
#!/usr/sbin/nft -f
table ip hexapod
flush table ip hexapod
table ip hexapod {
  chain postrouting {
    type nat hook postrouting priority srcnat; policy accept;
    ip saddr 192.168.200.0/30 ip daddr != 192.168.200.0/30 masquerade
    ip saddr 192.168.201.0/30 ip daddr != 192.168.201.0/30 masquerade
  }
  chain forward {
    type filter hook forward priority mangle; policy accept;
    ip saddr { 192.168.200.0/30, 192.168.201.0/30 } tcp flags syn tcp option maxseg size set rt mtu
  }
}
```

It carries the NAT and the MSS clamp of section 2 and nothing else: **no
filter table, no input chain, forward policy accept.** The two masquerade
rules and the clamp are the same logic section 2 proposed in iptables
syntax, which is what `iptables-translate` had rendered them as.

### What this changes about sections 3 and 3a

- **Section 3's `ufw route` rules are gone** and are not needed. Forwarding
  is unrestricted; the `forward` chain exists only to hold the MSS clamp and
  its policy is `accept`.
- **Section 3a's whole premise is void. No service on this box needs an
  allow rule, now or in future.** That paragraph was the most load-bearing
  thing in the file — a new engine or debug server that binds and is
  silently unreachable — and it no longer applies. Anything that binds an
  address here is reachable from anything that can route to it.
- **What protects the three engines is now authentication, not the
  network.** Task 22's keys are doing that work alone: `tier-b-vllm` and
  `tts-qwen3-vc` require a bearer token, `stt-nemo-speech` takes its key as
  an `Authorization` header. That is a real control and it is the one that
  was always doing most of the work — the LAN is Ryan's house network and
  the exposure was recorded in task 17 Part C.1 — but it is worth naming
  plainly that the belt is gone and only the braces remain.
- **Section 3a's `allow 22/tcp` warning is moot**, and so is the ordering
  hazard that made it matter.

### The one thing this cost, and it was not small

The first version of `/etc/nftables.conf` began with **`flush ruleset`**.
`nftables.service` started at **01:38:10Z**, nineteen hours after the Docker
daemon, and that flush deleted the `nat` `DOCKER` chain Docker creates at
daemon start and rebuilds at no other time. The TTS engine is
containerised and publishes with `-p`, so from that moment it could not be
started — while the already-running container went on serving, because
published ports also traverse the userland `docker-proxy`, which a flush
does not touch.

Nothing showed it. No unit failed, no log line appeared, `/health` answered
200. Ten minutes later the fabric cutover restarted TTS and it failed 45
times; the robot had no voice for 29 minutes. Ryan restored it with
`sudo systemctl restart docker` and scoped the flush to `table ip hexapod`,
declaring the table first so the flush is idempotent — which is the version
quoted above.

**The standing rule that came out of it**, also in `deploy/gx10-2/README.md`:

> nftables on `gx10-2` is never reloaded while Docker is up without running
> `sudo systemctl restart docker` afterwards.

The scoped flush removes the known trigger, not the class. The full account
is the dated incident section in `docs/results/22-speech-box-keys.md`.

### One consequence for section 5, which has since happened

Section 5 proposed moving the speech engines onto the fabric and argued
against it. **It was done on 2026-09-08T02:20Z anyway, on Ryan's word**, and
the numbers vindicate the move itself: `cwnd` 2 → 10, `ssthresh` 2 → 67065,
`retrans` `0/11` → none, ICMP RTT ~17 ms → 0.26 ms. The objection recorded
there is not answered by those numbers and still stands — the engines name
one address, the fabric is one cable a person can unplug by moving the
robot, and the rollback is `HEXAPOD_BIND_ADDR=10.0.0.46` plus restarting all
three units **by name**, since nothing restarts STT when TTS restarts.

With no firewall, that rollback needs no rule on either address, which is
the one way tonight's change made it simpler.

---

## 4. What this deliberately does NOT do

- **No forwarding from Wi-Fi into anything.** `wlP9s9` appears in no rule.
  It is only ever a *destination* of forwarded fabric traffic, by being the
  default route — never a source. With `DEFAULT_FORWARD_POLICY="DROP"`,
  traffic arriving on Wi-Fi to be forwarded is dropped, as it is today.
- **No inbound to gx10-1.** No DNAT, no port forwarding, no allow rule in
  the uplink→fabric direction. Masquerade is stateful: only flows gx10-1
  opened come back. Nothing on the LAN or the internet can reach gx10-1
  through this box.
- **No forwarding between the two fabric NICs** — denied explicitly, first,
  before the allows.
- **No NetworkManager profile is touched.** The Wi-Fi and wired profiles
  stay exactly as they are; nothing here changes a metric, a route or a
  connection. The netplan drop-in of `netplan-gx10-2.yaml` covers only the
  two fabric NICs and is rendered by networkd, which netplan keeps NM's
  hands off.
- **No IPv6 forwarding.** The uplink has global IPv6 from DHCPv6
  (`2001:569:be27:5e00::/64`) and the fabric has none. Adding IPv6 here
  would mean giving gx10-1 a globally routable address behind no firewall
  of its own. Out of scope; raise it as its own decision.
- **It does not touch the speech engines**, their units, or
  `HEXAPOD_BIND_ADDR`. Section 5 is a separate, scheduled change.

**One caveat that is not this file's doing.** Docker is installed and
manages its own `iptables` rules; its `FORWARD` jumps sit ahead of ufw's.
They match `docker0` traffic and return, so the rules above are still
reached — but if forwarding ever behaves in a way these rules do not
explain, `sudo iptables -S FORWARD` is the first place to look, and
`DOCKER-USER` is the chain to put any override in.

---

## 5. Moving the speech hop off Wi-Fi — proposed, for a scheduled window

With the fabric up, the robot's speech no longer has to cross Wi-Fi at all.

**The one-line change**, in `deploy/gx10-2/box.env`:

```
HEXAPOD_BIND_ADDR=192.168.200.2
```

That file exists precisely so this is one line: the three overlays read it
with `EnvironmentFile=` and spell `${HEXAPOD_BIND_ADDR}` rather than a
literal. Its header already anticipates this case in as many words — "when
the 200G QSFP56 DAC is in, set it to the ConnectX-7 address instead.
Nothing else changes."

**The three URLs gx10-1's `~/.config/hexapod/brain.env` would then use:**

```
BRAIN_TIER_B_URL=http://192.168.200.2:8004
BRAIN_VOICE_TTS_URL=http://192.168.200.2:8013
BRAIN_VOICE_STT_URL=ws://192.168.200.2:18801/v1/realtime
```

**Why this is a scheduled window and not a step to take now.** It requires
restarting all three engines and then the brain, and these are the robot's
live speech path. Task 22 measured what that costs: the STT cutover took
**1.41 s** of no ear, against the ~12.5 s predicted, because the old engine
held the brain's socket open through the whole bounded stop. That number is
the argument for doing it in a window rather than the argument for doing it
casually — it is small because the stop is bounded and the order was
planned, not because a restart is free.

**Two things to settle before that window:**

1. **Which fabric address the engines bind.** `192.168.200.2` uses one of
   the two virtual NICs; the other carries nothing but NCCL. The pair bench
   stops the engines for its duration, so speech and collective traffic
   never actually overlap — but that is a scheduling constraint to state,
   not to assume.
2. **The fallback, and it is sharper now.** Bound to `192.168.200.2` the
   engines are unreachable if the DAC is unplugged, and — unlike gx10-1's
   internet, which fails over to Wi-Fi by carrier — **the robot's speech has
   no second path**: `BRAIN_VOICE_*` names one address. Wi-Fi at
   `10.0.0.46` is reachable as long as the box is up at all. Given the robot
   is about to become mobile and the wired port temporary, the fabric is the
   one link that a person can disconnect by moving the robot. A rollback
   line — set `HEXAPOD_BIND_ADDR` back to `10.0.0.46`, restart the three —
   belongs in the window's plan, and the case for making this change at all
   is weaker than it looks.

---

## 6. The dependency this creates, stated plainly

**After sections 2–5, gx10-1's internet and the robot's speech both ride
this box.** They are one dependency with one failure mode:

- **A reboot of `gx10-2` takes both down together.** Today a reboot here
  costs the robot its voice and ears and nothing else; gx10-1 keeps its own
  internet over Wi-Fi. Afterwards the same reboot also takes gx10-1's
  preferred path — no package installs, no model pulls, no `git fetch`, no
  `gh` at full speed — for as long as this box takes to come back, plus
  however long the three engines take to reach `/health`. gx10-1's Wi-Fi
  fallback covers the internet half; nothing covers the speech half.
- **The two halves fail differently, which is the part worth remembering.**
  gx10-1's internet fails *over* — carrier drops, the route is withdrawn,
  Wi-Fi takes it. The robot's speech fails *closed* — one address, no
  fallback, deaf and mute until the link or the bind address comes back.
- **This box now has three jobs**: the robot's speech, gx10-1's egress, and
  one rank of the pair bench. The pair bench already requires stopping the
  engines; it would now also interrupt gx10-1's preferred path. That is not
  an argument against any of it, but it is an argument for the pair bench
  having a window with both consequences written down, and for `gx10-1`
  being the head rank, as the launch plan already recommends.
- **It concentrates the blast radius of a mistake.** Section 3's rules are
  narrow on purpose for that reason: everything not named is dropped, and
  widening anything takes adding an interface by name.
