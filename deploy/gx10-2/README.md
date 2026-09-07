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

Today's value is Wi-Fi for a recorded reason: `enP7s7` has had **no carrier**
since the 2026-09-06 23:30 boot, after holding `10.0.0.45` earlier the same day.
See task 17 Part A, difference 3. The engines are bound to the LAN address and
**never to `0.0.0.0`**, per the brief.

## Network exposure — read this before starting anything

**None of the three engines authenticates.** Binding them to `10.0.0.46` puts
an unauthenticated STT WebSocket, an unauthenticated TTS synthesis endpoint and
an unauthenticated OpenAI-compatible LLM on Ryan's home LAN, reachable by
anything on `10.0.0.0/24` — including the Wi-Fi, which is where this address
lives today. That is a deliberate, recorded choice for an experiment on a home
network (task 17 brief, Part C.1), not a design for anything exposed further.

Concretely, on `10.0.0.46`: **`:18801`** STT (HTTP + WebSocket `/v1/realtime`),
**`:8013`** TTS, **`:8004`** Tier B (OpenAI-compatible; will answer any prompt
from any host on the LAN). Do not port-forward any of them, and do not put this
box on an untrusted network while the units are enabled.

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
