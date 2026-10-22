# 243: the brain waits for its engine before it serves

Box: **gx10-1** (the brain unit; `deploy/brain.service`, `deploy/wait-engine.sh`). Author: the planning session, 2026-10-22 08:32Z, on gx10-1's item 0 read of the 2026-10-22 reboot. Serves **`docs/architecture/personality.md` section 2.5** (hearing: a turn that reaches the brain is answered, never dropped into an engine that is not there) and section 14's rule. Third person. Order on gx10-1: after 241.

## The fault, measured (gx10-1, 2026-10-22 08:2xZ; results 243 carries the queries)

After the 08:15Z power cycle the brain's `ExecStartPre` list is two `mkdir`s, `wait-engine.sh tts` and `wait-engine.sh stt`, nothing for Tier A, so `brain_started` landed at 08:21:04.020Z while the engine answered `/v1/models` 200 only at 08:25:54Z: 4.8 minutes in which any turn of his would have been a `TierUnavailable` ERROR run, and the quiet gate's clause 3 (the engine answering) would have read SHUT on a brain that was `active`. The same shape bit on 2026-10-13 07:04Z to 07:48Z (eight of his turns into a dead engine) from the other side. The brain's own `wait-engine.sh` exists for exactly this and is pointed at the two speech services and not at the one the turn cannot proceed without.

## Steps

0. **Re-read the premises** (`wait-engine.sh`'s targets and how it finds a port, since Tier A's is read from the engine's live argv by the quiet gate and never remembered; the unit's `ExecStartPre` as `systemctl --user show` reports it after `make units-install`; whether a brain that starts with Tier A down degrades anywhere else, the warm loop and the inner life included; what `Restart=on-failure` does when a barrier's bound passes, the 2026-09-25 shape: a barrier is a BOUND, and past it the unit fails and the restart policy brings it back). Record what does not reproduce.

1. **A Tier A barrier** beside the two speech barriers: `wait-engine.sh tier-a` (or the worker's name) reading the engine's port the way `tools/quiet_gate.py` does, from `docker inspect` `.Path` and `.Args`, never a literal; a bound long enough for a cold engine load (the 2026-10-22 load took 9 min 11 s from container start to 200; the bound is derived from that record and the 2026-10-10 boots in results 153, with the figure and its source in the unit's comment), and the failure past the bound left to the restart policy as the TTS barrier already is. The barrier asks for a real completion with room to answer, not the route alone (the served model id is `qwen3.8-flash-next`; `max_tokens=8` on a thinking model reads as broken and is not).

2. **Tests**: the barrier's port resolution driven against a fake `docker inspect` with the port in `.Args`, a wrong-port 000 refused as unresolvable rather than read as dead; the unit file pinned to carry the third barrier beside the two (a test over the tracked unit, as 149's RuntimeDirectory pin is).

3. **The publish**: `make units-install`, `systemctl --user show -p ExecStartPre brain` read after the install (the three barriers by name), the gated restart, and the step line reading the new child's first rows; an engine stop and restart of the brain inside a receipt window is the live arm, read as `brain_started` AFTER the engine's serve line, not before.

## Acceptance

Results 243; receipt by `tools/receipt_mode.py` (deploy and tools: the classifier's call; FULL through `tools/window_receipt.sh` if it says so), announced to gx10-2. The 2.5 row annotated.
