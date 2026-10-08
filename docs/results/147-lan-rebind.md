# Results 147 Part A: the speech services rebound onto the LAN (gx10-2)

**Box:** gx10-2. **Written:** 2026-10-08 by the gx10-2 session. **Brief:** task 147 Part A.
**Cause:** Ryan removed the fabric cable; both boxes, the robot and the internet are on
one small Ethernet switch, so every `192.168.200.x` address is dead and the robot was
deaf and mute until the speech services were reachable over the LAN.

## 0. DONE — the line gx10-1 was gated on

> speech bound at **10.0.0.45**: STT `ws://10.0.0.45:18801`, TTS `http://10.0.0.45:8013`,
> Tier B `http://10.0.0.45:8004`, all answering at **2026-10-08T02:58:23Z**

Codes behind "answering", because listening is not serving: STT `:18801` → **404** on a
plain GET (a ws endpoint refusing a non-upgrade request, which only a live server does),
second pass `:18804` → **404**, TTS `/health` → **200**, Tier B `/v1/models` → **401**.

**The 401 is the point, not a nuisance.** 200 there would mean the engine is up and
**unauthenticated**, which is task 102 B's fault exactly (the successor unit loaded the
API key for the docker client and never forwarded it, so :8004 answered 200 where the
4B had answered 401 — an engine up and open). Both codes mean "up"; only one means the
same server.

`ss -ltn`: **0 listeners on 192.168.200.x, against a denominator of 20 listening
sockets** — so the zero is a reading and not an empty instrument. The only `0.0.0.0` is
sshd:22, which is the system's and not this task's.

| | |
|---|---|
| interface chosen | `enP7s7` — wired, carrier 1, **1000 Mb/s full duplex**, default-route metric **100** |
| not chosen | `wlP9s9` at 10.0.0.46, same subnet, metric 600; Wi-Fi measured **74 ms** from this box and is not a speech path |
| address method | **DHCP** (`dynamic`, 83,686 s lease when read) — see §4, this is the open risk |
| fabric adapter | **untouched**: not disabled, no driver or power-state change (RYAN-DECISIONS 47) |

## 1. THE ADDRESS WAS IN TWO FILES, NOT ONE

The brief named `deploy/gx10-2/box.env`'s `HEXAPOD_BIND_ADDR`. That is where the six
units read it, by `EnvironmentFile`, and the installed units on this box are **symlinks
into `deploy/gx10-2/`** — so the working tree *is* the live config and there is no
install step (`make units-install` is never run here).

**The second copy was `deploy/gx10-2/hexapod-1hz-sampler.py:26`,
`TIERB = "http://192.168.200.2:8004/metrics"`** — hardcoded, in a script whose unit has
**no `EnvironmentFile` at all**, so it could not have read the variable even if someone
had thought to. Its failure mode is the quiet one: the sampler's Tier B column would
have read as *"Tier B has no metrics"* rather than as a wrong address, for as long as
anybody looked.

Fixed by parsing `box.env` — the file beside it — with a non-executing parser, one key by
name, falling back to loopback. Not by adding an `EnvironmentFile` to the unit, because
the installed units are symlinks into this directory and a **unit-file** change needs a
`daemon-reload` that a **value** change does not. One source of truth, no unit change.
`TTS` in that sampler stays on `127.0.0.1` deliberately: the sampler runs on the box that
serves it, so loopback is the shortest path and is immune to whatever the LAN address
becomes.

## 2. THE RESTART LOOP WAS THE BOOT, NOT THE EDIT

Found in `start-post` with no container running and a restart counter of 3 (and 10 on
`stt-second-pass`). The journal's last line for that attempt was
`OSError: [Errno 99] Cannot assign requested address` at **02:41:42Z** — *before* the
`box.env` write at 02:42:24Z.

**The box had been rebooted.** The units are `enabled`, so they came up at boot against
the dead fabric address and entered a restart loop. Established rather than assumed, by
driving the hypothesis both ways:

```
host bind 10.0.0.45:18004      OK
host bind 192.168.200.2:18004  OSError errno=99 Cannot assign requested address
host bind 127.0.0.1:18004      OK
container bind 10.0.0.45 (--network host)   OK
```

So errno 99 is exactly what the old address gives and the new one does not, on the host
*and* inside a `--network host` container — which is the unit's own network mode. The
failing processes were reading the old value.

**And the stale attempt was stopped rather than waited out**, which is the "a readiness
barrier is a BOUND, not a wait" rule: tier-b's `ExecStartPost` polls
`${HEXAPOD_BIND_ADDR}:8004/v1/models` for 300 × 2 s, so the unit sat `activating
start-post` for ten minutes over a server that had already died. `systemctl stop`, then
`reset-failed`, then a fresh start.

## 3. THE START ORDER IS NOT THE STOP ORDER, AND A BARRIER SETS IT

My first plan had TTS last. It is third, because
`stt-nemo-speech`'s **`ExecStartPre` polls `${HEXAPOD_BIND_ADDR}:8013/health` for up to
600 s and refuses to start the STT engine without it.** So:

`tier-b-qwen36-a3b` → (watchdog) → `tts-qwen3-vc` → `stt-nemo-speech`

with `stt-second-pass` and `hexapod-1hz` independent. Tier B took **4 min 5 s** from start
to serving (02:51:35Z container up → 02:55:40Z first 401), which is the model load; TTS
then came up in 48 s and STT cleared its barrier 6 s later. The reverse order is the
*stop* order, for the same dependency: TTS `Requires` Tier B, so stopping Tier B first
pulls TTS down instead of letting it close.

`hexapod-1hz` was restarted **after** the sampler fix, because it had started before it
and a process reads its script once.

Every pid was checked to postdate the edit, with a timezone-free instrument:

| unit | MainPID | started | bound |
|---|---|---|---|
| `box.env` written | — | **02:42:24Z** | — |
| `stt-second-pass` | 48200 | 02:47:06Z | `10.0.0.45:18804` |
| `tier-b-qwen36-a3b` | 49506 | 02:51:35Z | `10.0.0.45:8004` |
| `tts-qwen3-vc` | 51988 | 02:55:59Z | `10.0.0.45:8013` |
| `stt-nemo-speech` | 66359 | 02:56:42Z | `10.0.0.45:18801` |

## 4. OPEN, AND IT IS RYAN'S: THE ADDRESS IS A DHCP LEASE

10.0.0.45 is `dynamic`, 83,686 s remaining when read. **So the brain's STT, TTS and
Tier B endpoints are now pinned to something that can change at renewal, and the failure
mode is the one just lived through**: the services bind fine, the brain cannot reach them,
and nothing in any row says why. Raised to gx10-1 and to the planning session as a
decisions item rather than a to-do; **Ryan ruled "static seems like the way to go" and
that is task 148**, whose results carry the exact file and commands (this worker has no
sudo).

## 5. MY OWN INSTRUMENT FAULTS IN THIS TASK

Both are in CLAUDE.md already and both were mine to avoid.

1. **`ps -o lstart=` prints LOCAL time and I fed it to `date -u -d`**, which reads it as
   UTC — so four pid start times came out seven hours early and would have "proved" the
   processes predated the edit that fixed them. **This is the `uptime -s` fault I
   diagnosed in my own NVRM block four hours earlier**, made again with a different
   command. Re-derived with `ps -o etimes=` (seconds since start), which carries no
   timezone at all, and §3's table is that reading.
2. **Backticks inside a double-quoted `echo` ran as commands** and sprayed 80 lines of
   `date` output through a diagnostic. Harmless here and exactly the shape CLAUDE.md
   records from the `git commit -m` fragment that ate a clause.

And one assertion of mine failed on my own prose: `assert "192.168.200.2" not in got`
after the sampler edit, because the comment I wrote **cites** the old address as the
record of what it was. The `pressure=0.0` fault (139.1) in a different file — a substring
pin matching its own documentation. Re-checked by excluding comment lines.

## 6. UNTESTED, in CLAUDE.md's sense

* **No turn has gone through this path.** The services answer their own health and
  model endpoints on the new address; **nothing has yet carried Ryan's voice over it.**
  The first real turn is the first exercise of the rebound path, and the thing to read
  then is the brain's own `runs` rows rather than these four status codes.
* **The 1hz sampler's Tier B column has not been read since the fix.** It should now
  show metrics rather than a gap; a gap there still would mean the port or path moved,
  not the address.
