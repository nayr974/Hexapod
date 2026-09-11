#!/usr/bin/env bash
# Let gx10-2 reach the Reachy's head link through gx10-1.  WRITE-ONLY ARTEFACT:
# this script is NOT run by the worker session.  Ryan runs it with sudo when he
# chooses.  Everything it adds lives in one nftables table so it can be removed
# in a single command, the same shape as gx10-2's egress table.
#
#   today:  gx10-2 -> 192.168.88.2 goes out of its DEFAULT route, via the house
#           router 10.0.0.1, which knows nothing about the 192.168.88.0/24 head
#           link, so curl hangs and exits 28 (timeout) rather than being refused.
#   after:  gx10-2 -> 192.168.200.1 (this box, over the 200G fabric) -> enP7s7
#           -> 192.168.88.2 (the Pi), with this box masquerading so the Pi
#           replies to an address on its own /24.
#
# Written 2026-09-11.  Facts it rests on, all measured on gx10-1:
#   enP7s7        192.168.88.1/24    the head link, Pi at 192.168.88.2
#   enp1s0f0np0   192.168.200.1/30   fabric, gx10-2 at 192.168.200.2
#   enP2p1s0f0np0 192.168.201.1/30   second fabric leg, unused here
#   /proc/sys/net/ipv4/ip_forward = 1   (already on; this script does not change it)
set -euo pipefail

HEAD_IF=enP7s7              # the head link, to the Pi
FABRIC_IF=enp1s0f0np0       # the 200G leg gx10-2 arrives on
HEAD_NET=192.168.88.0/24    # the Pi's network
PEER=192.168.200.2          # gx10-2 on the fabric

# --- gx10-1: one table, nothing outside it -------------------------------
# `add table` is idempotent; `flush table` makes re-running this safe.
nft add table inet hexapod_headlink
nft flush table inet hexapod_headlink

# Forwarding, both directions, scoped to these two interfaces only.  The policy
# is accept because this chain exists ONLY to permit this path; it does not
# filter anything else and has no bearing on other chains.
nft add chain inet hexapod_headlink forward '{ type filter hook forward priority filter; policy accept; }'
# gx10-2 -> Pi: only traffic arriving on the fabric and leaving on the head link.
nft add rule inet hexapod_headlink forward iifname "$FABRIC_IF" oifname "$HEAD_IF" ip saddr "$PEER" ip daddr "$HEAD_NET" accept
# Pi -> gx10-2: only replies to connections this box already knows about.
nft add rule inet hexapod_headlink forward iifname "$HEAD_IF" oifname "$FABRIC_IF" ct state established,related accept

# NAT.  The Pi has no route back to 192.168.200.0/30, so its replies would go to
# its own default and vanish.  Masquerading rewrites the source to 192.168.88.1,
# which the Pi answers directly.  Scoped to traffic LEAVING the head link and
# addressed to the head network -- nothing else on this box is affected.
nft add chain inet hexapod_headlink postrouting '{ type nat hook postrouting priority srcnat; policy accept; }'
nft add rule inet hexapod_headlink postrouting oifname "$HEAD_IF" ip daddr "$HEAD_NET" masquerade

echo "gx10-1: table inet hexapod_headlink installed."
echo "to remove it entirely:  sudo nft delete table inet hexapod_headlink"

# --- gx10-2: the one route, run THERE, not here --------------------------
# NOTE the route does not fill a gap -- gx10-2 already resolves 192.168.88.2 via
# its default (10.0.0.1).  This adds a MORE SPECIFIC match that wins over it.
# So do not gate it on "no route exists"; there is one, and it is the wrong one.
cat <<'PEER_CMDS'

Run on gx10-2 (its fabric interface name may differ; check `ip -br addr`):

  # more specific than the default, so it takes precedence for the head link
  sudo ip route add 192.168.88.0/24 via 192.168.200.1 dev <gx10-2 fabric iface>

  # to make it survive a reboot, add it the way that box's other fabric
  # addresses are rendered (networkd on this pair), not with a bare ip route.

VERIFY on gx10-2 -- the next hop, not reachability alone.  A future failure of
this path would look identical to today's (a timeout), so check the ROUTE first:

  ip route get 192.168.88.2          # want: via 192.168.200.1, dev <fabric iface>
  ping -c3 192.168.88.2              # want: replies, ~2 ms
  curl -s -m4 -o /dev/null -w '%{http_code}\n' http://192.168.88.2:8765/camera/latest.jpg

Two failures that look alike and are not:
  exit 28 / no reply      -> the LINK: the route or the forward path is wrong
  HTTP 503                -> the CAMERA: path fine, the Pi has no frame
PEER_CMDS
