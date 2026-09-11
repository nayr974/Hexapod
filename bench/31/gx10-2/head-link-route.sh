#!/usr/bin/env bash
# gx10-2's half of reaching the Reachy's head link.  WRITE-ONLY ARTEFACT: this
# script is NOT run by the worker session.  Ryan runs it with sudo when he
# chooses, and it pairs with bench/31/gx10-1/head-link-forward.nft.sh, which must
# be installed on gx10-1 FIRST -- without the forward chain and the masquerade
# there, this route sends packets into a box that will not pass them on.
#
#   today:  192.168.88.2 resolves via the DEFAULT route to the house router
#           10.0.0.1, which knows nothing of the head link.  Measured 23:00Z:
#           ping 3/3 lost, curl exit 28 (timeout), `ip route get` -> via 10.0.0.1.
#   after:  192.168.88.0/24 -> 192.168.200.1 (gx10-1 on the fabric) -> enP7s7
#           -> 192.168.88.2 (the Pi), gx10-1 masquerading so the Pi can reply.
#
# Facts it rests on, all measured on gx10-2 on 2026-09-11 and not assumed:
#   enp1s0f0np0     192.168.200.2/30   fabric plane A; gx10-1 at .1, pings 1/1
#   enP2p1s0f0np0   192.168.201.2/30   fabric plane B, unused here
#   enP7s7          10.0.0.45/24       house LAN, currently carries the default
#   ip route get 192.168.88.2  ->  via 10.0.0.1 dev enP7s7   (the wrong route)
set -euo pipefail

FABRIC_IF=enp1s0f0np0        # this box's plane-A fabric leg, verified with `ip -br -4 addr`
GW=192.168.200.1             # gx10-1 on plane A -- it holds the head link, and it replies
HEAD_NET=192.168.88.0/24     # the Pi's network; the Pi itself is .2

# --- the one route ---------------------------------------------------------
# `replace`, not `add`, on purpose: `add` fails with "File exists" the second
# time this is run, and a half-applied script is worse than an idempotent one.
# NOTE this does NOT fill a gap.  192.168.88.2 already resolves here, via the
# default.  This is a MORE SPECIFIC match (/24 beats /0) that wins over it, so
# do not gate it on "no route exists" -- there is one, and it is the wrong one.
ip route replace "$HEAD_NET" via "$GW" dev "$FABRIC_IF"

echo "gx10-2: route installed."
echo "to remove it:  sudo ip route del $HEAD_NET via $GW dev $FABRIC_IF"

# --- verification ----------------------------------------------------------
# Check the ROUTE before reachability.  A future failure of this path looks
# identical from here to today's failure -- both are a timeout -- so the next
# hop is the only thing that distinguishes "the route is gone" from "the far
# end is down".  Run these three as three separate observations, not one.
echo
echo "verify, in this order:"
echo
echo "  1. the next hop -- the only check that is specific to THIS change"
echo "     ip route get 192.168.88.2"
echo "     want:  192.168.88.2 via 192.168.200.1 dev $FABRIC_IF src 192.168.200.2"
echo "     if it still says 'via 10.0.0.1 dev enP7s7', the route did not take."
echo
echo "  2. the link"
echo "     ping -c3 192.168.88.2"
echo "     want:  3 received.  Measured before this change: 3 transmitted, 0 received."
echo
echo "  3. the camera -- a DIFFERENT question from 2, and it must be its own row"
echo "     curl -s -m4 -o /dev/null -w '%{http_code}\\n' http://192.168.88.2:8765/camera/latest.jpg"
echo
echo "  the two failures that look alike and are not:"
echo "    curl exit 28, http_code 000  ->  THE LINK.  No HTTP response reached this"
echo "                                    box at all.  This is what was measured at"
echo "                                    23:00Z before the route existed."
echo "    HTTP 503                     ->  THE CAMERA.  The path works end to end;"
echo "                                    the Pi answered and has no frame."
echo "    HTTP 200                     ->  both fine."
echo "  Recording a 503 as 'unreachable' merges a working link with a dark camera."

# --- persistence -----------------------------------------------------------
# This route is runtime-only and does NOT survive a reboot.  The fabric
# addresses on this box are rendered by netplan from
# /etc/netplan/95-hexapod-pair.yaml (mode 600, root -- this session could not
# read it, only identify it via `networkctl status enp1s0f0np0`, which reports
# /run/systemd/network/10-netplan-enp1s0f0np0.network).  If the route should
# persist, it belongs in that file as a `routes:` entry on enp1s0f0np0, added
# the same way the addresses are, rather than as a bare `ip route` in rc-local.
# Left deliberately unwritten here: this session cannot read that file, and
# guessing at the surrounding YAML would risk the fabric both engines depend on.
