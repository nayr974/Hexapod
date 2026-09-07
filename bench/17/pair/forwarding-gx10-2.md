# gx10-1's internet through gx10-2, over the ConnectX-7

Written on `gx10-2` 2026-09-07. **Nothing here has been applied.** Every
step below is Ryan's, with `sudo`. The worker changed no address, no
firewall rule, no sysctl, no NetworkManager profile and no unit to produce
this file.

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

**The box's firewall is `ufw`, active and enabled — not nftables.**

```
ufw           enabled / active
nftables      disabled / inactive        (/etc/nftables.conf exists, unused)
iptables      v1.8.10 (nf_tables backend)
/etc/default/ufw: DEFAULT_INPUT_POLICY="DROP"  DEFAULT_FORWARD_POLICY="DROP"
```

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
