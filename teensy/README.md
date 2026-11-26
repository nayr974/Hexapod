# teensy

Firmware for the Teensy 4.1. For now it is bring-up: USB serial and
Ethernet, proving the build, the flash and the link. Later it becomes the
robot control interface: a UART to the motor controller, and Ethernet to
the higher-level host, relaying commands between them.

This is a PlatformIO project, not a `uv` package, and is not part of the
root workspace.

## Toolchain

- PlatformIO Core 6.2.0, installed in its own venv at
  `%USERPROFILE%\.platformio\penv`:
  `python -m venv %USERPROFILE%\.platformio\penv` and then
  `%USERPROFILE%\.platformio\penv\Scripts\pip install platformio`.
- Platform `teensy@6.0.0`, pinned in `platformio.ini`: Teensyduino 1.62
  (`framework-arduinoteensy` 1.162.0) and GCC 15.2.1. The first build
  downloads them into `%USERPROFILE%\.platformio\packages`.
- Library `ssilverman/QNEthernet@0.37.0`, pinned in `platformio.ini`. It is
  the lwIP-based driver for the on-board Ethernet chip, and it is licensed
  **AGPL-3.0-or-later**: firmware built with it carries AGPL obligations if
  it is ever distributed.

## Build, flash, monitor

From this folder (`pio` is `%USERPROFILE%\.platformio\penv\Scripts\pio.exe`):

```
pio run                  # build
pio run -t upload        # build and flash through PJRC's Teensy Loader
pio device monitor       # serial console, Ctrl+C to quit
```

`upload_protocol = teensy-gui` opens the Teensy Loader window. That route
can reboot the board into its bootloader whatever USB type it is running.
If a flash hangs, for example after a crash that disabled USB, press the
board's program button.

Close every serial monitor before uploading. The reboot request travels
through the COM port, so while another program holds the port, `pio run -t
upload` still prints SUCCESS but the board is not reflashed. On 2026-10-08
that happened twice: the tick count kept running for 50 s with no restart.
A flash is confirmed by its effect (the uptime restarting, the new
behaviour), never by pio's SUCCESS line.

## What it does

**USB serial.** The firmware is built as USB type Serial, so the board shows
up as a COM port (VID 16C0, PID 0483). At boot it prints a banner with the
build stamp, the MAC address and the Ethernet chip it found. Nobody has
captured that banner yet: after each flash the port only became readable
about 16 s into the boot, long after the banner was printed. Then once a
second it toggles the LED and prints:

```
tick N, uptime M ms, die T C, link up|down, ip A.B.C.D
```

It echoes back any bytes it receives. Lines printed while no program has
the COM port open are discarded, so connect before the event you want to
see.

**Ethernet.**
- **DHCP lease:** it takes a lease, sending the DHCP hostname
  `hexapod-teensy`. The router does not publish that name in DNS, so use
  the address. The address is a lease, not a reservation, and can change.
- **Ping:** it answers.
- **TCP echo, port 7:** one client at a time. The loop reads only as many
  bytes as the send buffer can take. That lets TCP slow the sender down
  instead of dropping bytes, and it never blocks the main loop. The future
  relay needs the same pattern.

**Why the switch light was dark.** The Ethernet chip's 50 MHz clock comes
from the processor, and the processor only starts it when firmware calls
`Ethernet.begin()`. Firmware with no Ethernet code (the first hello world)
leaves the chip unclocked, so the switch sees no link whatever the cable
and jack are doing.

## Checking the link

```
ping 10.0.0.48
python teensy/tools/echo_check.py 10.0.0.48
```

`echo_check.py` uses only the standard library. It does two things on one
connection:
- 200 small round trips, which must come back byte-exact;
- 1 MiB of random bytes sent and received at the same time, which must come
  back identical.

It exits 1 on a mismatch or a short read.

## Verified

2026-10-08, from Ryan's Windows box. The box is on Wi-Fi at 10.0.0.32, so
the throughput below is limited by the Wi-Fi leg, not the Teensy.

**Hello world (no Ethernet code):**
- **Before:** the board (USB serial number 21155850) was running a Raw HID
  program (PID 0486), so it had no COM port.
- **After the flash:** it came back as PID 0483 on COM5. The tick lines
  read at 1 s intervals, and a sent `ping` came back in the echo.
- **Switch:** the port light stayed dark.

**Ethernet build:**
- **Link and lease:** within 17 s of boot the link was up with a DHCP lease
  of 10.0.0.48.
- **ARP:** this box's ARP table showed `04-e9-e5-20-48-01` for that
  address, which is in PJRC's address range.
- **Ping:** 14 of 14 replies, 1 to 6 ms.

**`echo_check.py`, three consecutive connections:**
- **Small round trips:** 200 per connection, 0 mismatches, p50 2.0 ms,
  max 19 ms.
- **Bulk:** 1 MiB identical each time, at 2.25 to 2.64 MB/s each way.

**A fault the check caught:** the first echo build ignored `write()`'s
partial return. Its bulk arm stalled after 200 good small round trips, and
the TCP echo section above describes the fix.

**Size:** 125,748 bytes of code; 22,048 bytes of RAM1 variables and 55,712
of RAM2. The build had no warnings.
