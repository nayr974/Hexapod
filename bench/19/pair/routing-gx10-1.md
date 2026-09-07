# Outbound over the fabric: what `95-hexapod-pair.yaml` changes on gx10-1

Written 2026-09-07 by the `gx10-1` worker session. **Nothing here has been
applied.** The file this note describes is `bench/19/pair/netplan-gx10-1.yaml`,
a file in the repo only; it has not been copied under `/etc`, and `netplan` has
not been run. Every "before" number below was read from this box read-only, no
sudo. Probe: `bench/19/pair/00-connectx7-probe-gx10-1.txt`.

## The state before

```
$ ip route show
default via 10.0.0.1 dev wlP9s9 proto dhcp src 10.0.0.44 metric 600
10.0.0.0/24 dev wlP9s9 proto kernel scope link src 10.0.0.44 metric 600
172.17.0.0/16 dev docker0 proto kernel scope link src 172.17.0.1 linkdown
192.168.88.0/24 dev enP7s7 proto kernel scope link src 192.168.88.1 metric 100
```

```
$ nmcli -f ipv4.route-metric,ipv4.dns,IP4.DNS connection show Trogdor6G
ipv4.route-metric:                      -1
ipv4.dns:                               --
IP4.DNS[1]:                             10.0.0.1
```

`ipv4.route-metric: -1` means the profile does not set one, so NetworkManager
uses its Wi-Fi default and the route lands at **600**. `resolvectl status` shows
the same link also holds two IPv6 resolvers from DHCP
(`2001:568:ff09:10c::68`, `2001:568:ff09:10b::124`).

The two fabric NICs are up at 200 Gb/s with no address and no route.

## What changes

One thing: **a default route on the first fabric NIC**, plus a nameserver on the
same NIC.

```
default via 192.168.200.2 dev enp1s0f0np0 proto static metric 100
```

Outbound traffic that has no more specific route — the internet — leaves over
the 200G DAC to `gx10-2`, which masquerades it onto its wired uplink. Metric
**100** beats the Wi-Fi default's 600, so the fabric wins while it is there.

### What does **not** change

| | why |
|---|---|
| **The robot's head link** `192.168.88.0/24 dev enP7s7` | a /24 link route beats a default route regardless of metric. Both live sockets to the Pi (`192.168.88.1:18792` and `:18800` to `192.168.88.2`) keep the same path. `enP7s7`'s NetworkManager profile is not edited. |
| **The house LAN** `10.0.0.0/24 dev wlP9s9` | same reason. This is how the speech engines on `gx10-2` at `10.0.0.46` are reached, and how the LAN reaches this box inbound at `10.0.0.44` for console and SSH. Unchanged in both directions. |
| **The Wi-Fi profile** `Trogdor6G` | not touched. Its default route stays in the table at metric 600, below the fabric's 100. |
| **The second fabric NIC** `enP2p1s0f0np0` | address and MTU only. No route, no nameservers. It exists so NCCL can merge two HCAs, not as a second path out. |
| **DNS in practice** | `10.0.0.1` is on `10.0.0.0/24`, which has its own link route via Wi-Fi. So resolver traffic does **not** traverse the fabric and does not break if `gx10-2`'s masquerade is off. |

### Why `10.0.0.1` as the nameserver

It is the resolver this box already uses (`resolvectl status`, Link 7 `wlP9s9`,
`DNS Servers: 10.0.0.1 …`), it is the house router, and — per the row above — it
stays reachable directly over Wi-Fi rather than through `gx10-2`. **If `gx10-2`'s
wired uplink turns out not to be on the same house LAN**, so that `10.0.0.1` is
not the right resolver for the path the traffic now takes, swap the line in the
yaml for a public resolver:

```yaml
      nameservers:
        addresses: [1.1.1.1, 9.9.9.9]
```

That is the fallback line, and it is the one to use if name resolution is the
thing that breaks after apply.

## The check after apply

Ryan runs these on this box once `sudo netplan apply` has run on **both** boxes.

```
ping -c 5 192.168.200.2
ip route get 1.1.1.1
curl -sI https://example.com
ss -tn | grep 192.168.88.1
ip route show default
```

Expected:

1. `ping -c 5 192.168.200.2` — 5 replies from `gx10-2` over the fabric.
2. `ip route get 1.1.1.1` — names `dev enp1s0f0np0` and `via 192.168.200.2`,
   with `src 192.168.200.1`. If it still names `wlP9s9`, the route did not take.
3. `curl -sI https://example.com` — an HTTP status line. This is the one that
   tests `gx10-2`'s masquerade, not just the route. A route with no masquerade
   behind it gives a hang or a timeout here while step 2 still looks right.
4. `ss -tn | grep 192.168.88.1` — still **two** established sockets to
   `192.168.88.2` (ports 18792 and 18800). The robot's head link is untouched.
5. `ip route show default` — **two** default routes: the fabric at metric 100 and
   Wi-Fi `via 10.0.0.1 dev wlP9s9 … metric 600` still present.

Also worth one look, since the plan makes a point of it:
`cat /sys/class/net/enp1s0f0np0/mtu` and the same for `enP2p1s0f0np0` should
both read **9000**, on both boxes, and should be re-checked after every reboot —
a firmware capsule reboot has been seen resetting one side to 1500, and that
surfaces as `IBV_WC_RETRY_EXC_ERR(12)` on large transfers, not as an MTU error.

## The honest caveat about the fallback

The Wi-Fi default staying at metric 600 protects against the fabric route
**going away** — cable out, link down, or the file removed. It does **not**
protect against `gx10-2` being powered off, hung, or simply not masquerading
while the DAC still shows carrier: in that case the metric-100 route is still in
the table, still preferred, and outbound traffic blackholes. The symptom is
step 3 failing while steps 1 and 2 look fine, or step 1 failing too. The revert
below is the fix, and it needs a hand on this box.

Inbound is not affected by any of that: the LAN still reaches `10.0.0.44` and
the Pi still reaches `192.168.88.1`, so a console or SSH session from the LAN
survives a dead fabric and can be used to run the revert.

## The revert

Any one of these, all Ryan's sudo:

```
sudo rm /etc/netplan/95-hexapod-pair.yaml && sudo netplan apply
```

removes the addresses and the route together — back to exactly the "before"
table above.

To keep the fabric addresses but stop using it for outbound, delete the
`routes:` and `nameservers:` blocks from `/etc/netplan/95-hexapod-pair.yaml` and
`sudo netplan apply`. To keep the route but demote it below Wi-Fi, change its
`metric: 100` to a number above 600 (e.g. `metric: 700`) and apply.

`sudo netplan try` gives a 120 s auto-revert and is worth using for the first
apply, precisely because a wrong default route is the kind of change that can
cut the session making it.

## Applying is Ryan's sudo step

```
sudo install -m 600 -o root -g root \
  /home/ryan/Repos/Hexapod/bench/19/pair/netplan-gx10-1.yaml \
  /etc/netplan/95-hexapod-pair.yaml
sudo netplan try
sudo netplan apply
```

Nothing on this box was configured by the session that wrote this.
