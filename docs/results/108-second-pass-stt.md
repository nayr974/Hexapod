# Task 108: the second-pass transcriber (gx10-2)

Brief: `docs/tasks/108-second-pass-stt.md`. Ryan, 2026-09-25T06:49Z:
*"Let's build and enable the second-pass transcriber. Keep the silence
threshold as a future option."*

Raw under `bench/108/`.

# Part A — the service

## A.1 The unit

`deploy/gx10-2/stt-second-pass.service`, Parakeet TDT 0.6b v3 q8_0 on
**`192.168.200.2:18804`**, in the shape task 107 left the other two speech
units. As installed, read back rather than assumed:

    UnitFileState=enabled        LoadState=loaded
    Restart=always               RestartUSec=5s
    TimeoutStartSec=300          ActiveState=active / running
    ExecStartPost=/bin/sh -c 'for i in $(seq 1 120); do
        curl -sf -m 2 http://${HEXAPOD_BIND_ADDR}:18804/health >/dev/null
        && exit 0; sleep 1; done; echo "..." >&2; exit 1'

The three address checks the brief asks for:

| probe | result |
|---|---|
| `192.168.200.2:18804/health` | 200 |
| `192.168.200.2:18804/v1/models` | 401 — keyed |
| `127.0.0.1:18804` | **000** — fabric-bound; the 000 is the binding working, not an outage |
| `ss -ltn` | `LISTEN 192.168.200.2:18804` only — never `0.0.0.0`, never loopback |

**The key is the same value as the streaming engine's**, established from the
box rather than from the unit's wording: both units pass `--config
/home/ryan/.config/hexapod/stt-api-key.yaml`, that file holds one `api-key`
line, and the same secret returns 200 on `:18801` and 200 on `:18804`. So the
brain sets nothing — `config.py` reads `BRAIN_VOICE_SECOND_PASS_KEY` and falls
back to `BRAIN_VOICE_STT_KEY` — and no value has to cross a message. It is not
on any argv.

**No `Requires=` and no barrier**, deliberately: this is an optional
improvement behind a flag that defaults off, so it must neither tear anything
down nor be torn down, and the voice path has to keep working when it is
absent.

Two `ExecStartPre` checks so a bad start fails at START and not at the first
turn: the key file, and the model at its pinned revision.

### The first start, and the restart policy driven

Linked (never `make units-install`), `daemon-reload`, enabled. **First start
under the watchdog** — guard up first awaiting the unit's MainPID, resolved
after 12.1 s, floor `MemAvailable < 16 GiB` and ceiling `pressure > 20` with a
3-sample dwell. **No announced outage**, and the reasoning rather than the
assertion: stage 1 measured this model at ~1.1 GiB beside a serving Tier B
against 56 GiB available and pressure 0.00. It went under the watchdog anyway
because a first *unit* start is the transient the rule is about.

The policy was **driven** while nothing depended on the unit:

    06:59:59.658Z  SIGTERM to MainPID 870380, by PID
    07:00:04       systemd: "Scheduled restart job, restart counter is at 1"
    07:00:05.794Z  /health 200

**6.6 s, recovered with no hand**, `NRestarts=1`.

### `--access-log`, added before it was asked for

The unit logs completed request lines — `method path status remote`, **no
body**, so no audio and no text. It was added before the flag is ever switched
on, because the claim to be checked at gx10-1's flag-OFF restart is *"no
request reached this engine"*, and without a log this box can only say *"no
connection at this instant"*. Those are different statements and the weaker one
has already cost this project twice (results 105 B.9).

The brain is `192.168.200.1` and this box's own readiness probe is
`192.168.200.2`, so the two are distinguishable without parsing anything.

## A.2 The hour, with TTS beside it

`07:01:30.357Z .. 08:00:14.316Z`, **n=3,524 samples** at 1 Hz.

| | min | p50 | max |
|---|---|---|---|
| `MemAvailable` | 54.22 | 54.91 | 55.10 GiB |
| GPU memory, all processes | 51,646 | 51,646 | 51,646 MiB |
| GPU utilisation | 0 | 6 | 96 % |
| `pressure_some_avg10` | 0.00 | 0.00 | **0.00** |
| **second pass's own GPU** | 911 | 911 | **911 MiB** |

**Pressure did not leave 0.00 for a single sample in the hour.** Against the
56.1 GiB baseline before the unit existed, the host cost is **~1.2 GiB** —
consistent with the ~1.1 GiB stage 1 measured by a different route (a process
started by hand rather than a unit).

The GPU utilisation max of 96% is **Tier B serving**, not this unit: the second
pass received no request all hour (0 rows from `192.168.200.1` in the access
log).

**The 911 MiB comes from two pids and that is worth stating.** I restarted the
unit at 07:37:21Z to add `--access-log`, so 870671 covers 07:01–07:37
(n=2,151) and 925291 covers 07:38–08:00 (n=1,334) — and **both read 911 MiB
min/p50/max**. That makes the constant the model's footprint rather than one
process's luck, which is a better reading than a single-pid hour would have
given; it was an accident of my own restart and is not presented as design.

### TTS beside it: 30 syntheses, 0 failures

One short synthesis every two minutes throughout. mean **1,580 ms**, median
1,552, stdev 158, range 1,375–2,302.

**Did the voice pay anything? No, and here is the arithmetic rather than the
claim.** First half mean 1,548 ms, last half 1,613 ms — **+65 ms against a
pooled stdev of 158 ms, so within noise.** The last half's own stdev is 217
against the first half's 24, i.e. the difference is one or two slow syntheses
(max 2,302 ms) and not a drift.

I would not report +65 ms as a cost, and I do not report it as proof of no
cost either: **30 samples with an outlier cannot resolve 65 ms.** What the hour
supports is that nothing degraded visibly and nothing failed.

## A.3 A caveat for the next reader of the 1 Hz record

The sampler's file is read **positionally** here. `hexapod-1hz-sampler.py`
records that a 13-name header sat over 12-field rows from 2026-09-23T23:24Z.
Checking the files rather than the source narrows it usefully:

    2026-09-23.tsv   header 12 / rows 12   OK
    2026-09-24.tsv   header 13 / rows 12   MISMATCH
    2026-09-25.tsv   header 12 / rows 12   OK

So the bug was fixed on 09-24 and **only that one file** carries the bad
header. **No change to the sampler was needed** — my first attempt to read
`COLS` with a regex was garbled by inline comments and would have had me
"fixing" something already fixed. This hour is in `2026-09-25.tsv`, correctly
headed, and was read positionally regardless.

## A.4 Found while locking the model, not mine, fixed

`check-models.sh` had been printing *"93/94 ... Do not start them"* for every
unit **since task 72**: `deploy/tts-qwen3-vc/run_server.py` grew 9,171 →
17,763 B in `c07bbb19` ("the TTS service gets a clock") and the lock was never
regenerated. A stale gate is worse than none — it gets ignored, and then it
cannot report the failure it exists for.

Regenerated as one entry in its own commit, and **asserted about the running
file rather than the tree**: `deploy/tts-qwen3-vc` is bind-mounted at
`/config` (`docker inspect`) and the unit runs `python3 /config/run_server.py`
(`:432`), so the container executes the tree file itself — no copy, same
inode; the file's mtime (2026-09-23 01:40:30 PDT) precedes the container's
start (2026-09-24 22:41:59 PDT) by ~45 h, so the running process loaded these
bytes; and `git status`/`git diff HEAD` on the path are empty, so the on-disk
bytes are the committed bytes. After: **94/94 files OK**, exit 0.

The parakeet row also moved `opt` → `req` with its label `stt-tdt-rescore` →
`stt-second-pass`, because a unit now loads it and a miss must fail the boot
check. Its sha256 and size were verified against the file on disk before the
flag was changed.

## Part A: state

The unit is enabled, active, serving, and **not in the voice path** — the
gateway flag defaults off and gx10-1 lands it off for one restart's sanity
before turning it on. Part B is built (see the task file and `2253c33d`);
Part C is gx10-1's live read.
