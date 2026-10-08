# Task 148: static addresses on both boxes and the robot (gx10-2, then gx10-1, then the Pi through gx10-1)

**Boxes:** gx10-2 first, gx10-1 second, the Pi third through gx10-1's head
link. **Written:** 2026-10-08 by the planning session. **Results:**
`docs/results/148-static-addresses.md`, a section per device.

## Ryan's words (2026-10-08, verbatim)

> "can all of the boxes run on a static IP that can remain working if I plug
> or unplug the LAN?" ... "but will the devices be able to communicate with
> the LAN cable unplugged directly over the switch?" ... "static seems like
> the way to go"

The requirement: gx10-1, gx10-2 and the robot keep talking to each other
through the switch with the router's uplink unplugged, across reboots. That
needs each device to know its own address without DHCP.

## The shape, so nothing else moves

**Each device keeps the address it has now as its static address.** Then the
brain's env (task 147's three URLs on `10.0.0.45`), the head link's address,
the console URL and every test fixture stay as they are, and no restart of the
brain is needed. The subnet, gateway and DNS are read from the live
configuration (`ip -4 addr`, `ip route`, `resolvectl status`), never typed.

The cost of keeping the current addresses: the router's DHCP pool may still
contain them, so a later lease to another device could collide. **Ryan's line
at the router**, recorded in RYAN-DECISIONS 47: exclude or reserve the three
addresses there. The brief does not wait on it; the collision is a later
hazard, the dead robot is now.

## Rules that bind here

Network configuration is a system setting the workers do not change without
Ryan's word; **his word is above, scoped to this: the LAN interface's address
becomes static, nothing else in the network stack changes** (no firewall, no
fabric adapter change, no DNS change beyond carrying the current servers
forward). `sudo` is needed for netplan and for the Pi; if a worker's
permission system refuses it, the worker writes the exact file content and
command into the results, says so, and Ryan runs it in that worker's session
(the pattern of decisions 39 and 42), never routes it through the other box.
The netplan apply is done with `netplan try` where it exists (it reverts
after 120 s unless confirmed), the confirmation taken only after the box is
reached from the OTHER box on the same address.

## Per device, in order

### gx10-2 (first; the speech services live here)

1. Read and record: the LAN interface name, its address and prefix
   (`10.0.0.45/24` expected), the gateway, the DNS servers, the current
   netplan files under `/etc/netplan/` (names and content; they are not
   secrets), and whether the interface is managed by netplan/networkd or
   NetworkManager (`networkctl status`, `nmcli dev` if present).
2. Write a netplan file that sets that interface to the same address
   statically with `dhcp4: false`, the gateway as a default route, the same
   DNS servers; leave the fabric interface's stanza as it is (down, untouched).
   Print the file; `netplan generate` for syntax; `sudo netplan try`.
3. During the try window gx10-1 probes STT/TTS/Tier B on `10.0.0.45` as in
   task 147 Part B; on its "still answering" message confirm the try. (If the
   try window is too short for the message, apply and verify in the next
   step; an unreachable box is Ryan's cable to re-seat, and he is at the
   boxes.)
4. Verify: `ip -4 addr` shows the address with no `dynamic` flag, no DHCP
   client lease renewing for that interface, the speech units still active,
   gx10-1's probes 200/200/401. Record every command.

### gx10-1 (second; the brain)

Same four steps for its own LAN interface, keeping its current address;
gx10-2 does the cross-probe (brain `/health` and the console port). The Pi's
head link (`BRAIN_BODY_*` or whatever key names carry the Pi's address; print
KEY NAMES only) is read to confirm it carries the Pi by address or by name.

### The robot (third, through gx10-1's head link; `sudo` on the Pi)

1. Read how the Pi is on the switch now (wired `eth0` or Wi-Fi) and how its
   address is set (NetworkManager connection, `nmcli con show`); record its
   current address.
2. Set the active connection to the same address statically
   (`nmcli con mod <name> ipv4.method manual ipv4.addresses <addr>/24
   ipv4.gateway <gw> ipv4.dns <dns>`), re-activate it; the daemon's
   `/api/apps/current-app-status` and the camera's 200 are the check from
   gx10-1, and `pip show body` is not touched. If the Pi reconnects on a new
   address or does not come back, Ryan re-seats or power-cycles it; the brief
   says so because the Pi has no second route in.
3. The way back for every device is the recorded previous netplan or nmcli
   state, kept beside the results.

## Done

Results 148 with, per device: before and after `ip -4 addr` and `ip route`,
the file or nmcli state written, the cross-probe from the other box, and one
unplug test if Ryan is willing: with the switch's uplink out, gx10-1 probes
gx10-2's TTS and the Pi's daemon; both answer. One report per box at done.
