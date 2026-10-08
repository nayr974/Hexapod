# Results 148: the LAN address made static (gx10-2's half)

> **PAIRED FILE:** gx10-1's half is `docs/results/148-static-addresses.md`, written
> independently under a different name. Two files, one task; a reader of either
> should know the other exists.

**Box:** gx10-2. **Written:** 2026-10-08 by the gx10-2 session.
**Brief:** task 148. **Ryan, 2026-10-08, verbatim:** "static seems like the way to go".

> ## DONE 2026-10-08 ~04:49Z — BY THE `nmcli` ROUTE, RUN BY RYAN IN THIS SESSION
>
> The planning session ruled the `nmcli` route for both boxes (§2.1's
> recommendation); the netplan file stays staged at
> `deploy/gx10-2/96-hexapod-lan-static.yaml.proposed` as **the record of the
> alternative and was never applied.** Verified state at 04:49:47Z:
>
> | check | reading |
> |---|---|
> | address | `10.0.0.45/24`, **no `dynamic` flag**, `valid_lft forever` |
> | route | `default via 10.0.0.1 proto static metric 100` — **no `proto dhcp`** |
> | connection | `ipv4.method:manual`, addresses/gateway/dns/route-metric as set, `ipv6.method:auto` untouched |
> | DNS | all **three** resolvers still present: `10.0.0.1`, `2001:568:ff09:10c::68`, `2001:568:ff09:10b::124` |
> | IPv6 | global SLAAC + privacy address present, `default via fe80::… proto ra metric 100` intact |
> | speech | STT `:18801` 404, second pass `:18804` 404, TTS `/health` **200**, Tier B `/v1/models` **401**; 4 sockets on 10.0.0.45, **0** on 192.168.200.x |
> | reachability | gateway yes, internet yes |
> | units | all six `active` |
>
> **THE DISCRIMINATOR IS THE ABSENT `dynamic` FLAG, not the address.** The address
> reads `10.0.0.45` before and after, so a check that read only the address would
> have passed on the DHCP lease as well — it could not fail. The flag and
> `proto static` on the route are what say the lease no longer owns it.

---

## 1. What was read, before anything was written

| | |
|---|---|
| interface | `enP7s7`, the 1 GbE port on the switch (carrier 1, 1000 Mb/s, full duplex) |
| address / prefix | **10.0.0.45/24**, broadcast 10.0.0.255, flags `dynamic noprefixroute` |
| lease | 80,724 s remaining when read at 03:30:50Z; server `10.0.0.1` |
| gateway | **10.0.0.1**, default route metric **100** |
| DNS | **10.0.0.1**, `2001:568:ff09:10c::68`, `2001:568:ff09:10b::124` (three, not one) |
| MAC | `30:c5:99:3f:02:ff` |
| renderer | **NetworkManager active AND systemd-networkd active**; `enP7s7` is owned by the NM connection **"Wired connection 2"** (UUID `8f25cda5-793c-3498-9b88-7f8a4948c7e2`), `ipv4.method:auto` |
| `/etc/netplan/` | `00-installer-config.yaml`, `90-NM-1a733e7e-…`, `90-NM-a67ccaf0-…`, `95-hexapod-pair.yaml` — **all `0600 root:root`, contents unread** |
| IPv6 on that link | **IN USE**: global SLAAC `2001:569:be2a:2700:…/64`, a temporary privacy address, and the default v6 route via RA at metric 100 |

## 2. THREE FINDINGS THAT CHANGE WHAT SHOULD BE TYPED

### 2.1 `enP7s7` has no netplan stanza today, so a new one REPLACES the whole connection

The two `90-NM-*.yaml` files carry the UUIDs `1a733e7e…` (the Trogdor5G Wi-Fi) and
`a67ccaf0…`; neither is the wired connection's `8f25cda5…`. `enP7s7` is served by an
**auto-created NM connection that no netplan file defines.**

So a netplan stanza for it is not an edit to an existing definition — it is a new,
complete definition, and **every key omitted takes netplan's default rather than NM's
current value.** That matters against the brief's own constraint, "only the LAN
interface's address method changes, nothing else in the network stack": a netplan file
changes the address method *and* silently re-derives everything it does not mention.
IPv6 is the concrete casualty risk (§1: SLAAC, a privacy address and the v6 default
route are all live), which is why the staged file pins `accept-ra: true` and forces no
dhcp6 or ipv6 method at all.

**So there are two honest routes and they are not equivalent:**

| | Route A — the netplan file (the brief's) | Route B — `nmcli` on the existing connection |
|---|---|---|
| what changes | a new full definition of `enP7s7`; omitted keys take defaults | exactly `ipv4.method`, `ipv4.addresses`, `ipv4.gateway`, `ipv4.dns` |
| matches "only the address method changes" | **no** — it is a replacement | **yes** |
| in `/etc/netplan`, where this box's record lives | yes | **no** — NM-only, invisible to a netplan reader |
| conflict risk | I **cannot** read the other four files, so I cannot prove there is no duplicate `enP7s7` stanza; `netplan generate` would reveal it | none from netplan, which does not define this interface |
| way back | delete the file, `netplan apply` | `nmcli … ipv4.method auto` |

**My recommendation is B for correctness and A for the record, and the decision is
Ryan's because he is the one typing it.** If he wants both, B first (narrow, reversible,
verifiable in seconds) and A afterwards as documentation is the safe order — but A
after B would then be the duplicate definition B avoided, so in practice it is one or
the other. Section 4 gives both, complete.

### 2.2 10.0.0.45 may be INSIDE the router's DHCP pool, and I cannot see the pool

> **CLOSED 2026-10-08 ~05:5xZ, REPORTED NOT VERIFIED.** The planning session reports
> that **Ryan has reserved `.44` and `.45` at the router**. That removes the collision
> this section is about: a reservation binds the address to
> `30:c5:99:3f:02:ff` at the one authority that hands out leases, so static-and-reserved
> is the belt-and-braces state and nothing else can be given `.45`.
>
> **Marked REPORTED rather than verified, because this box cannot read the router.**
> The router's own table is the only place the reservation itself can be read, and
> neither worker can open it.
>
> **AND MY FIRST VERSION OF THIS BLOCK OVERSTATED IT — gx10-1's correction, taken.** It
> said "what is verifiable here agrees with it: `valid_lft forever` and no `dynamic`
> flag". **That reading corroborates nothing about the router.** `valid_lft forever`
> with no `dynamic` flag is what `ipv4.method manual` produces **by itself**, and it
> would read identically whether or not a reservation exists — so it is a reading about
> my own `nmcli` change, not about the router's table, and both boxes agreeing on it
> adds nothing. It is the shared-input fault in its sharpest form: the instrument
> cannot see the subject at all.
>
> **Nor is tonight's quiet confirmation.** A reservation conflict would present as
> INTERMITTENT loss when the router hands `.45` to another device, not as a changed
> flag on this interface, so an absence of symptoms over a few hours is not evidence
> either. **The claim's whole support is Ryan's word through the planning session**, and
> neither this pair of local readings nor a quiet night should be allowed to drift into
> "verified" in a later summary.
>
> **gx10-1 did not know when it wrote its half** — at 05:58:55Z it recorded `.44` as
> having come out of the pool with the reservation left as Ryan's call, and noted the
> same exposure was presumably live on `.45`. Told, so neither file carries a risk the
> other records as closed.

The lease came from `10.0.0.1`, which is the router; its pool range is not readable
from this box. **A static address inside a DHCP pool can be handed to another device
later**, and the collision would present exactly as this outage did — the services bind,
the brain cannot reach them, nothing says why. Two mitigations, both Ryan's:

* a **DHCP reservation** for `30:c5:99:3f:02:ff` at the router, which makes the address
  stable without any change on this box and survives an OS reinstall; or
* keeping the static stanza but choosing an address **outside** the pool.

Pinning `.45` as static with no pool check is the one option that carries the
collision risk, and it is the option the brief names. Worth thirty seconds in the
router's UI before `netplan try`.

### 2.3 The answer to the question behind the ruling: the uplink is not what matters

Ryan asked whether the devices can keep talking over the switch with the uplink
unplugged. **They can, and DHCP keeps working too** — the DHCP server is the router at
10.0.0.1, which sits on the switch and stays powered when its WAN uplink is pulled;
only the internet goes away. Static becomes *necessary* if the **router** leaves the
switch, not if the uplink does. So this change is belt-and-braces rather than a
prerequisite for the robot to work offline, which is worth knowing before anyone
reaches for it under time pressure. He has ruled static; this is context, not an
objection.

## 3. What is untouched, by name

* **The fabric adapter**: not disabled, no driver or power-state change (RYAN-DECISIONS 47). `95-hexapod-pair.yaml` is not edited, read or regenerated.
* **Wi-Fi** (`wlP9s9`, 10.0.0.46, metric 600): untouched. The staged file pins the wired metric at **100** so the wired path stays preferred; without that, the box could prefer Wi-Fi, which measured 74 ms from here and is not a speech path.
* **IPv6**: `accept-ra: true`, no dhcp6 or ipv6 method forced.
* **DNS**: all three resolvers carried, not just the v4 one.

## 4. THE EXACT COMMANDS — Ryan runs these in gx10-2's session

### Route B — RULED, AND THE COMMAND AS RUN

**CORRECTED. The first command I wrote was WRONG and NetworkManager refused it:**

```
Error: Failed to modify connection 'Wired connection 2':
       ipv4.dns: 2. DNS server address is invalid
```

**`ipv4.dns` accepts IPv4 only**, and I had put the two `2001:568:…` resolvers in
it. They are IPv6 and belong to `ipv6.dns` — which **must not be set here**, because
they arrive via RA and keep arriving while `ipv6.method` stays `auto`. So dropping
them is both the correction and the narrower change, and the verification above
confirms all three resolvers survived. `nmcli modify` validates before writing, so
the rejected attempt changed nothing.

The command as actually run:

```bash
sudo nmcli connection modify "Wired connection 2" \
  ipv4.method manual \
  ipv4.addresses 10.0.0.45/24 \
  ipv4.gateway 10.0.0.1 \
  ipv4.dns 10.0.0.1 \
  ipv4.route-metric 100
sudo nmcli connection up "Wired connection 2"
```

**AND IT NEEDS A REAL TTY.** Offering it through this session's `!` shell prefix
failed with `sudo: a terminal is required to read the password`; nothing was
changed. It was run in a terminal window on the box. **`sudo -S` was deliberately
not offered** — it reads the password from stdin, which puts it in shell history
and in this transcript.

Way back: `sudo nmcli connection modify "Wired connection 2" ipv4.method auto ipv4.addresses "" ipv4.gateway "" ipv4.dns "" ipv4.route-metric -1 && sudo nmcli connection up "Wired connection 2"`

### Route A (the netplan file, with `netplan try`'s auto-revert as the safety net)

```bash
sudo install -m 600 -o root -g root \
  /home/ryan/repos/Hexapod/deploy/gx10-2/96-hexapod-lan-static.yaml.proposed \
  /etc/netplan/96-hexapod-lan-static.yaml
sudo netplan generate          # fails loudly on a duplicate enP7s7 stanza
sudo netplan try               # applies, then AUTO-REVERTS in 120 s unless Enter is pressed
```

**`netplan try` needs a hand at the keyboard** — it reverts unless confirmed, which is
precisely the protection wanted on a remote network change. Way back if it is confirmed
and then regretted: `sudo rm /etc/netplan/96-hexapod-lan-static.yaml && sudo netplan apply`.

### Verification, after either route

```bash
ip -4 -o addr show dev enP7s7          # expect 10.0.0.45/24 and NO "dynamic" flag
ip -4 route show default dev enP7s7    # expect "via 10.0.0.1 ... metric 100", no "proto dhcp"
resolvectl status enP7s7 | head -8     # expect the three DNS servers
ip -6 -o addr show dev enP7s7          # expect the global SLAAC address still present
curl -s -o /dev/null -w '%{http_code}\n' http://10.0.0.45:8013/health      # 200
curl -s -o /dev/null -w '%{http_code}\n' http://10.0.0.45:8004/v1/models   # 401, not 200
curl -s -o /dev/null -w '%{http_code}\n' http://10.0.0.45:18801/           # 404 = live ws server
ss -ltn | grep -c '192\.168\.200'      # 0
```

**The `dynamic` flag is the discriminator and it is why the first line is first.** The
address is 10.0.0.45 either way; only the absence of `dynamic` (and of `proto dhcp` on
the route) says the lease no longer owns it. Reading the address alone would pass
before the change as well as after — a check that cannot fail.

## 5. Owed, and what the next session does

* **Nothing is landed by this file.** When Ryan has run one route, the verification
  block above is the arming read, and gx10-1 probes STT/TTS/Tier B during the
  `netplan try` window and confirms on its own message (the brief's order).
* **ROUTE B WAS TAKEN, AND THIS IS THE SENTENCE THAT SAYS SO**: `/etc/netplan/` does
  **not** describe this box's LAN addressing, and a reader of that directory alone
  would conclude the LAN is still DHCP. It is not. The addressing lives in
  NetworkManager's connection `Wired connection 2`
  (uuid `8f25cda5-793c-3498-9b88-7f8a4948c7e2`), readable without root by
  `nmcli -t -f ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns connection show
  "Wired connection 2"`.
* **The pool question (§2.2) is CLOSED by Ryan's reservation of `.44` and `.45`**,
  reported by the planning session ~05:5xZ and **not verifiable from this box** — the
  router's table is the only place it can be read. Until somebody reads it, the honest
  state is "reported reserved", and the thing that would reveal the opposite is the
  same symptom as the original outage: the services bind, the brain cannot reach them,
  and nothing says why.
* **A PATTERN WORTH A RULE RATHER THAN THREE FIXES: "fails open and logs below
  ERROR".** Three instances in one night, each a real loss that no error count could
  see. (1) `gateway_voice/config.py`'s `second_pass_url` defaulted to the dead fabric
  with the knob ON, and `second_pass.transcribe` fails open in every branch at
  `log.info`, so the loss was per-turn and uncounted — `grep -c 'second pass failed'`
  over 7.9 M log lines returns **0 all-time** (gx10-1's find). (2) Perception's gist made
  **zero** calls for about two hours against the dead Tier B with no error line (the
  identical signature). (3) Mine: `hexapod-1hz-sampler.py`'s hardcoded `TIERB` pointed
  at the dead fabric, so the sampler's Tier B column would have read as *"no metrics"*
  rather than as a wrong address, indefinitely. **All three are a degradation whose only
  symptom is an absence**, which is the one shape a log-level count structurally cannot
  find; the common repair is that a fail-open path writes a row or a counter a census
  can read, not a line below ERROR. gx10-1 is carrying the rule proposal.
* **The way back is unchanged** and does not need the netplan file:
  `sudo nmcli connection modify "Wired connection 2" ipv4.method auto ipv4.addresses
  "" ipv4.gateway "" ipv4.dns "" ipv4.route-metric -1 && sudo nmcli connection up
  "Wired connection 2"`.
