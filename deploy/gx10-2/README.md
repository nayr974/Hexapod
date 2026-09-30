# `deploy/gx10-2/`: the second box's unit overlays

These are **overlays, not edits**. The shared units in `deploy/` are `gx10-1`'s
and are not touched by this box (task 17 brief, Part B.4). Each file here is the
shared unit with a small, listed set of changes; `diff` the pair to see them.

Written in task 17. Results: `docs/results/17-gx10-2-baseline-and-speech-box.md`.

## The one knob: `box.env`

`box.env` holds the values that differ per box, and all three units read it with
`EnvironmentFile=`. **`HEXAPOD_BIND_ADDR` is the single place the listen address
lives** — change it there, `systemctl --user restart` the three units, and
nothing else needs editing. That is deliberate (planning-session ruling,
2026-09-06), because this box's address is expected to move at least twice:

| When | `HEXAPOD_BIND_ADDR` |
|---|---|
| Today | `10.0.0.46` — the **Wi-Fi** address, `wlP9s9` |
| When Ryan restores the wired 10 GbE link | `10.0.0.45` — `enP7s7` |
| When the 200G QSFP56 DAC is in | the ConnectX-7 address |

**CORRECTED 2026-09-30 (task 126):** the DAC went in on 2026-09-08, and since
then `box.env` has read `HEXAPOD_BIND_ADDR=192.168.200.2`, the ConnectX-7
address on the /30 point-to-point link to gx10-1 (`192.168.200.1`). Its own
comment, lines 15-21, records the change and the flip back
(`HEXAPOD_BIND_ADDR=10.0.0.46`). The table above is the plan as written on
2026-09-06; the file is what the units read.

Today's value is Wi-Fi for a recorded reason: `enP7s7` has had **no carrier**
since the 2026-09-06 23:30 boot, after holding `10.0.0.45` earlier the same day.
See task 17 Part A, difference 3. The engines are bound to the LAN address and
**never to `0.0.0.0`**, per the brief.

## Network exposure, and the keys — task 22

**Since task 19 this box is the robot's speech path.** `gx10-1`'s brain uses
these three engines for every turn, so the exposure below is not an experiment's
risk any more, it is the robot's.

Bound on `10.0.0.46` (never `0.0.0.0`), each engine now takes a key
(**CORRECTED 2026-09-30, task 126:** bound on `192.168.200.2` since 2026-09-08,
per `box.env`; TTS is also published on `127.0.0.1:8013`):

| Port | Engine | Key comes from | Guarded | Left open |
|---|---|---|---|---|
| `8004` | Tier B (vLLM) | `VLLM_API_KEY` in the key file | `/v1`, `/v2`, `/inference`, `/cohere` | `/health`, `/metrics`, `OPTIONS` |
| `8013` | TTS (our wrapper) | `TTS_API_KEY`, passed into the container | everything else | `/health`, `OPTIONS` |
| `18801` | STT (NeMo-Speech.cpp) | `$STT_API_KEY_ARG` (`--api-key <key>`) | `/v1/*`, including `/v1/realtime` | `/health`, readiness, version, playground |

All three refuse with **401**. `/health` is open on all three deliberately:
task 19's readiness barriers and the units' own `ExecStartPre` gates poll it
without a key, and they must keep working.

### Where the keys live, and why the units still start without them

`~/.config/hexapod/speech-box.env`, mode 600, outside this repository and
gitignored by name as well. Each unit reads it with `EnvironmentFile=-` — the
leading `-` makes it optional, so a box without the file starts **keyless**
rather than failing, which is what keeps a fresh box bootable.

Two of the three needed care to make "no key file" mean "no key" rather than
"broken command line":

- **Tier B has no `--api-key` flag in the unit at all.** vLLM reads
  `VLLM_API_KEY` from the environment and filters an empty one out
  (`api_server.py:285`), so both states are handled with no conditional. A
  literal `--api-key ${VAR}` would have left a flag with no value and vLLM would
  have eaten the next argument as its key.
- **STT carries the whole flag in one variable**, `$STT_API_KEY_ARG`, unquoted.
  NeMo-Speech.cpp has no environment variable for its key, only the flag.
  systemd splits an unquoted `$VAR` on whitespace and yields **zero** arguments
  when it is empty — verified with `systemd-run`, not assumed: key present gives
  `argc=2`, empty and unset both give `argc=0`. `box.env` defines it empty; the
  key file overrides it.

### The STT key is a header, and that is measured

The brain sends `Authorization: Bearer` and **nothing in the URL**. Task 22 Part
D probed the upgrade four ways from this box and again across the LAN from
`gx10-1`, agreeing: the header alone opens, the query parameter alone opens,
neither is HTTP 401, a wrong key either way is 401.

Before that was measured the client sent both, because `docs/api.md` says only
that "WebSocket clients *may* use `?api_key=`" and the engine's own playground
uses the query parameter — guessing wrong would have failed the cutover on the
robot's live speech. The earlier caution here said the key would reach an access
log if anyone added `--access-log` to the STT unit. **That caution is gone**: the
key is no longer in the URL, so `--access-log` is now safe to add.

### `/health` lags the WebSocket on this engine by about 0.7 s

Also from Part D, and it cuts the other way from what you would assume. On the
20:03:34.9Z restart the brain's session 2 opened at 20:03:46.296Z while
`/health` did not return 200 until 20:03:47Z.

So `/health` is a **conservative** readiness signal for STT: the engine is taking
sessions before it says it is ready. A barrier that waits for `/health` is
correct and simply waits a little longer than it must — which is the right
direction for a barrier to be wrong in. Do not invert it: nothing here says a
`/health` 200 can be treated as anything but ready.

### What is still not protected

No TLS. The keys cross the LAN in the clear, so anyone who can already watch the
Wi-Fi can lift them. That is Phase 5's problem and is deliberately out of task
22's scope: the LAN is Ryan's, and the head link is a cable.

## Never reload nftables while Docker is up

**Reloading nftables on this box without restarting Docker afterwards takes
the robot's voice away.** The rule, in full:

> nftables on `gx10-2` is never reloaded while Docker is up without running
> `sudo systemctl restart docker` afterwards.

Docker creates its `nat` and `filter` chains when the daemon starts and
never rebuilds them until it starts again. A `flush ruleset` deletes them.
The TTS engine is the only containerised one of the three, and it publishes
with `-p 127.0.0.1:8013:8000` and `-p ${HEXAPOD_BIND_ADDR}:8013:8000`, so
without those chains it cannot start at all:

```
docker: Error response from daemon: failed to set up container networking:
Unable to enable DNAT rule: (iptables failed: iptables --wait -t nat -A DOCKER
-p tcp -d 127.0.0.1 --dport 8013 -j DNAT --to-destination 172.17.0.2:8000
! -i docker0: iptables: No chain/target/match by that name.)
```

**What makes this expensive is the delay before it shows.** A running
container keeps serving after the flush, because published ports also
traverse the userland `docker-proxy`, which nftables does not touch. So
nothing fails, no unit goes red and `/health` answers 200 — until the next
restart of the TTS unit, which may be hours or days later and will look
like a fault in the TTS engine or in whatever change prompted the restart.
On 2026-09-08 that gap was ten minutes and it cost 29 minutes of no voice;
the full account is the dated incident section in
`docs/results/22-speech-box-keys.md`.

`/etc/nftables.conf` was amended the same night to flush only its own table,
which removes the known trigger:

```
#!/usr/sbin/nft -f
table ip hexapod
flush table ip hexapod
table ip hexapod { ... }
```

That is the idempotent form — the table is declared before it is flushed, so
a first run works too. **It does not remove the class of failure.** Anything
that flushes the whole ruleset does the same damage: a package postinstall,
a hand-typed `nft flush ruleset`, or a future edit that restores the blanket
form. Hence the rule rather than only the fix.

**The check, when the TTS unit will not start.** If the log carries `No
chain/target/match by that name`, it is this, and the cure is
`sudo systemctl restart docker` followed by
`systemctl --user start tts-qwen3-vc`. Note that the failing rule names
`127.0.0.1` — the loopback publish — so **changing `HEXAPOD_BIND_ADDR` does
not work around it**, on any address.

## The STT engine does not release its sessions on a signal

An upstream defect, measured by task 21 on `gx10-1` (results 21 Part D) and
recorded here because it is the reason `stt-nemo-speech.service` carries a
bound rather than a default.

| | stop time |
|---|---|
| no client attached | **0.12 – 0.16 s**, clean |
| client attached, SIGINT or SIGTERM | **never returns** |
| client attached, with the bound below | **10.17 s** (was 60 s) |

SIGINT and SIGTERM are registered with the same handler — task 21 disassembled
the binary to check, and `server.md` says so in prose — so the signal is not
missed and SIGINT is not a better ask. The shutdown simply does not finish while
a realtime socket is open, and the engine has no drain deadline of its own.

**On this box it is always the bounded path.** `gx10-1`'s brain holds one
long-lived WebSocket to this engine for as long as the Pi is bound, so there is
no idle moment when this box's STT has no client. Every restart takes the slow
path, and before the bound every restart cost the robot 60 seconds of no ear.

```
ExecStop=-/bin/kill -INT $MAINPID     the documented ask; `-` so a race with an
                                      already-exited process is not a failure
TimeoutStopSec=10                     the bound; this is what makes it fast
```

Ten seconds is still ten seconds of deafness per STT restart, which is why STT
is last in the cutover order and why a restart of it is scheduled rather than
routine. If upstream ever closes its sockets on a signal, this drops to the
0.12 s the engine manages with no client attached and the bound stops mattering.

## What changed, per unit

All three, in common:

1. **Path case.** `gx10-1` uses `/home/ryan/Repos/Hexapod` (capital R); this box
   is `/home/ryan/repos/Hexapod`. Every absolute path is rewritten. This alone
   would stop the shared units from starting here.
2. **`EnvironmentFile=`** pointing at `box.env`.
3. **Bind address** taken from `${HEXAPOD_BIND_ADDR}` instead of a literal
   `127.0.0.1`.

`tier-b-vllm.service`

- `After=network.target tier-a-vllm.service` -> `After=network.target`.
- **The Tier A health gate is removed.** The shared unit waits up to 600 s for
  `127.0.0.1:8000/health` before starting. Tier A stays on `gx10-1`, so nothing
  ever answers on `:8000` here and the shared unit would fail every start.
- `--gpu-memory-utilization 0.20` is **unchanged**, per the brief: same fraction
  as the first box, and the memory left over is recorded rather than tuned.

`tts-qwen3-vc.service`

- `tier-a-vllm.service` dropped from `After=`. `Requires=tier-b-vllm.service`
  is kept — Tier B does run on this box.
  **CORRECTED 2026-09-30 (task 126):** since task 102 (2026-09-25) Tier B is
  `tier-b-qwen36-a3b.service`, and this unit reads
  `Requires=tier-b-qwen36-a3b.service` and `After=... tier-b-qwen36-a3b.service`
  (its own `After=` and `Requires=` lines). `tier-b-vllm.service` is the way back,
  documented in `tier-b-qwen36-a3b.service`'s header. `stt-nemo-speech.service`
  still names `tier-b-vllm.service` in its `After=` (`:286`); ordering against a
  unit that is not loaded is a no-op, so it is harmless and left for gx10-2 to
  tidy at its next edit of that unit, since a directive change needs a reload
  on the box.
- The Tier B health gate now polls `${HEXAPOD_BIND_ADDR}:8004`, since that is
  where Tier B listens here.
- **Published on both addresses.** `docker run -p` takes repeats, so the
  container is mapped to `127.0.0.1:8013` *and* `${HEXAPOD_BIND_ADDR}:8013`.
  This is the one engine that can serve loopback and the LAN at once.
- The `ExecStartPre` image-id guard is kept, with **this box's** image id: the
  image is built locally on each box and the two ids are not expected to match.
  See "the image id" below.

`stt-nemo-speech.service`

- `tier-a-vllm.service` dropped from `After=`.
- The TTS health gate now polls `${HEXAPOD_BIND_ADDR}:8013`.
- `--host ${HEXAPOD_BIND_ADDR}`.

## Loopback, and where it is lost

The brief asks for the LAN address "as well as loopback", and also for "only the
LAN interface, never `0.0.0.0`". Those pull against each other for the two native
servers: `vllm serve --host` and `nemo-speech serve --host` each take **one**
address. Binding the LAN address is the requirement that matters — it is what
`gx10-1`'s brain needs — so Tier B and STT listen on `${HEXAPOD_BIND_ADDR}`
only, and `curl http://127.0.0.1:8004/health` will *not* answer on this box. Use
the LAN address from here too. The TTS container is mapped to both because `-p`
allows it. Recorded rather than worked around; running a second listener per
engine to recover loopback would be a change the brief did not ask for.

## Installing

```bash
systemctl --user link  /home/ryan/repos/Hexapod/deploy/gx10-2/tier-b-vllm.service
systemctl --user link  /home/ryan/repos/Hexapod/deploy/gx10-2/tts-qwen3-vc.service
systemctl --user link  /home/ryan/repos/Hexapod/deploy/gx10-2/stt-nemo-speech.service
systemctl --user daemon-reload
loginctl enable-linger ryan     # needs Ryan; see the results file
```

Start order is Tier B, then TTS, then STT — each unit's health gate enforces it.
