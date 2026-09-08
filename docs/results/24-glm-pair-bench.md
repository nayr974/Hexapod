# Task 24 results: GLM-5.3-Flash on the pair

Two workers write this file, each under its own box heading. Raw output under
`bench/24/gx10-1/` and `bench/24/gx10-2/`.

## Restore list (gx10-1)

The robot's services on this box are **down for the day** on Ryan's word
("shut down the robot services for today", 2026-09-08) and are **not started
until Ryan says**. When he does, in this order, each waiting for the one before:

1. `systemctl --user start tier-a-vllm.service` — wait for
   `http://127.0.0.1:8000/health` 200 (prefix warm follows on its own).
2. gx10-2's three engines must be up first on the fabric arm the brain is
   still configured for: `brain.env` names `192.168.200.2` for Tier B, TTS
   and STT (commit 135f292; `make speech-remote SPEECH_HOST=10.0.0.46` if
   gx10-2's engines are back on Wi-Fi instead). The brain's barriers wait
   for TTS and STT there, 600 s each.
3. `systemctl --user start brain.service` — wait for
   `http://127.0.0.1:18792/health` 200; the Pi's app reconnects on its own
   (sockets on `192.168.88.1:18792` and `:18800`), as it did at 02:20Z.

Nothing else was disarmed. The nightly window at 08:45Z will find no brain;
that is recorded in task 21 Part C's write-up, not fixed here.

## gx10-1 (node 1)

### Part A: the services down

Stopped at 03:07:10Z (`brain.service`) and 03:07:15Z (`tier-a-vllm.service`),
both by the orchestrator, no sudo; the three local speech units were already
inactive since task 19. Raw: `bench/24/gx10-1/01-part-a-stop.txt`.

| | before | after |
|---|---|---|
| MemFree | 43.5 GB | 104.9 GB |
| MemAvailable | 57.2 GB | 118.6 GB |
| GPU resident processes | Tier A EngineCore 55,915 MiB; gnome-remote-desktop 449 MiB | gnome-remote-desktop 449 MiB (the desktop session, noted, not killed) |
| free disk on `/` (holds `/var/tmp`) | | 624 GB of 916 |

The Pi's app keeps reconnecting to `192.168.88.1`; that is fine and left alone.

