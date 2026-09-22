# Task66 GX1 closeout

At 2026-09-22T21:42:31Z the engine remained stopped after the unchanged memory
watchdog's deliberate stop.  Brain and perception remained active and brain
health reported `ok`; effective pacing remained `first_clause_hold` with event
release, 2.0-second opening floor, 4.0-second cap and abort enabled.  This is a
retained working configuration, not a newly proven speed gain.

The final bounded offline supervisor qualification passed nine positive and
negative checks.  It rejects the earlier canned-text/simulated-hold seam,
enforces aggregate dispatch and request ceilings, preserves every operator-env
byte outside the one allowlisted pacing key, rolls an uncommitted pacing change
back through independent restoration, restores producers after watcher death,
and exercised the complete 600-s recovery-verification loop with fake adapters.
No engine, brain, TTS or environment change occurred during preparation.

The repository-required publication command was attempted once in independent
`hexapod-task66-gx1-tests.service` with a 2-GiB/1800-second ceiling.  It did not
run a suite: `make test` reported `No rule to make target 'test'`.  No alternate
or repair cycle was started after Ryan's stated final-test boundary.  The
focused nine-check supervisor qualification above is the test evidence for
these GX1-only files; whole-tree test coverage remains unavailable in this
closeout.

The recovery path is independent of the deferred comparative Task66 window. It
reuses the exact Task64 plan, image, container identities, argv, precision and
watchdog.  The service saves producer states, checks current source/health/
quiet/unit/listener/memory gates, stops producers, changes only the stopped
candidate's restart policy from `unless-stopped` to the actor's required `no`,
and invokes the qualified actor.  The actor restores and reads back
`unless-stopped` at readiness.  Both `finally` and `ExecStopPost` restore the
original producer states, with the previously qualified 300-second stop
timeout.

After readiness, recovery makes one private local completion and records no
response text. It verifies brain/voice/STT/TTS health and both head-link sockets,
then checks container identity, restart count, restart policy, memory and the
unchanged watchdog once a second for ten minutes, with repeated service and
link health probes. A failure is terminal for this recovery attempt; guards are
not weakened and the engine is not repeatedly booted.

`BRAIN_DECODE_PACING=off` is not selected.  The published GX2 result is an
offline synthetic-PCM qualification and explicitly does not establish live TTS
performance or physical acoustics.  The live comparative Task66 window and MTP
remain deferred.

Recovery was launched once at 2026-09-22T21:46:25Z from published commit
`b073e6f5`. systemd refused before `ExecStart` with `209/STDOUT`: the command
set the `/dev/shm` record pathname but had not created its directory before
systemd resolved `StandardOutput=append:<record>/service.log`. `ExecStopPost`
was refused for the same setup reason. The supervisor did not enter, producers
were never stopped, and the candidate was never started or changed. Readback
afterward was `brain=active`, `perception=active`, watchdog inactive, candidate
stopped with exit 0, OOM false, restart count 0 and policy `unless-stopped`.

Ryan's boundary made a recovery failure a concrete blocker with no repeated
boot. No second launch was attempted. The command in `README.md` now records
the missing `install -d -m 700 "$record"` prerequisite for a future reviewed
session, but that corrected launch is unexecuted. The robot is therefore not
claimed working: its brain, speech services and head link remain up, while its
Tier A model engine remains down.

## 2026-09-22 22:02–22:18Z: the corrected launch failed at its own mkdir; the fallback boot restored the robot

**The corrected command in `README.md` cannot succeed as written.** It instructs
`install -d -m 700 "$record"` first, but `recovery_supervisor.py:241` calls
`record.mkdir(parents=True, exist_ok=False)`. Run once at **22:03:14.979Z** from
HEAD `460351da`, with the `install` line and `--expected-head` set to that HEAD,
it raised at preflight:

```
File "…/bench/66/gx10-1/recovery_supervisor.py", line 241, in preflight
    record.mkdir(parents=True, exist_ok=False)
FileExistsError: [Errno 17] File exists: '/dev/shm/task66-recovery-20260922T220314Z'
hexapod-d9d10-policy.service: Main process exited, code=exited, status=1/FAILURE
```

The `209/STDOUT` note above describes the **previous** launch shape, which carried
`StandardOutput=append:<record>/service.log` and therefore needed the parent to
exist. **This command has no append target**, so the `install` line only
guarantees the supervisor's own `exist_ok=False` fires. One of the two has to
go. **The supervisor was not repaired**, per the standing order. The record
directory was left empty, **the candidate was never started or changed**
(`qwen38-flash` 7908ecbe0d0a, `Exited (0)`, policy `unless-stopped`, restarts 0),
and no second launch was attempted.

**The fallback boot, taken 22:04:02.141Z and announced.** `docker start` of the
stopped source container — no recreate, no argv change:

| | |
|---|---|
| container | `qwen38-flash-retained-654c40bdb5f6` (task 58 boot 3) |
| image | `vllm/vllm-openai:qwen38-flash-next`, id `d464f3b466fa` |
| argv | 39 elements unchanged; `VLLM_HOST_IP=127.0.0.1`, `GLOO_SOCKET_IFNAME=lo` (D8 intact) |
| watchdog | `hexapod-memwatch-qwen38-flash-retained-654c40bdb5f6`, unchanged floors: `MemAvailable<6GiB, MemFree<2GiB (while MemAvailable<10GiB); trigger=5 consecutive samples; grace=30s` |
| served | **22:13:09.188Z** (`Application startup complete`), 9 m 7 s after start |
| block / KV | **1,600**; **13.99 GiB, 1,089,488 tokens** at 262,144 |
| policy | `unless-stopped`, restarts 0 (read back after serve) |

**The brain's pin already matched the printed block (1,600), so no brain restart
was taken.** `/health` reads `prefix_block 1600`, `prefix_tokens 16000`.

**Health at the close:** brain `active`, perception `active`, Tier A
`/v1/models` 200 serving `qwen3.8-flash-next` (root
`local-inference-lab/Qwen3.8-Flash-Next-NVFP4`), STT `192.168.200.2:18801/health`
**200**, TTS `192.168.200.2:8013/health` **200**, and **both head-link sockets
established** from the Pi: `192.168.88.1:18800 <- 192.168.88.2:46302` and
`192.168.88.1:18792 <- 192.168.88.2:39480`.

**The warm, filling as the align rule predicts** (one prefill chunk per pass):

```
22:15:05.538  ttft 9884.7 ms  prompt 17453  cached     0      (cold, first after the boot)
22:17:07.578  ttft 1708.8 ms  prompt 17453  cached 14400      (floor 16000; one pass short)
```

**A crossing of mine, recorded as one.** Reading the voice URLs out of
`brain.env` I grepped the prefix `^BRAIN_VOICE_STT`, which also matched
`BRAIN_VOICE_STT_KEY`, and its value was printed into my session transcript. The
correction is an exact anchor — `grep -m1 '^KEY_NAME='` — never a prefix. Planning
ruled no rotation: Ryan's 2026-09-21 ruling stands ("rotating STT keys between two
private boxes seems like overkill for a hobby robot project") and the key
authenticates only across the fabric link, so this is a leak into a transcript
without an exposure. Nothing was moved on either box.
