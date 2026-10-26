# 288: the engine boot probe re-attempts for ever and never lands

**Serves `docs/architecture/personality.md` section 9 (the hands) only by the health surface; no audit row moves unless the fix touches a faculty.** Box: **gx10-1** (the probe reads this box's engine; the read is here and so is the fix if it is in the comparison's inputs; a code change goes through a worktree and the receipt). Results: `docs/results/288-the-engine-boot-probe-never-lands.md`. Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-26 02:16Z, from results 286's 3.9 part. Order on gx10-1: after 280, before 283. Third person.

## Why

252's deferred boot probe was exercised live for the first time at the 01:46:03Z restart on 2026-10-26 and did not recover: `/health.boot_probes` at 02:03:00Z read `outstanding: ["engine_boot"]`, `attempts: 9`, `recovered: {}`, `errors: 0`, while the engine was serving (clause 3 answered 200; the child's own prefix warm returned tokens at 01:46:24Z). Nine `engine_boot_verified` rows were written on the 120 s cadence. `brain/boot_probes.py` `_attempt` calls `_verify_engine_boot` and reads `engine_verification.status`; a status that stays `unavailable` or `pending` with no exception is a verification that cannot succeed under the conditions it runs in, not an engine that is down. A probe that re-attempts for ever with zero errors is a counter that cannot fail (CLAUDE.md: split it into numbers that discriminate).

## Steps

1. Read the nine rows (`engine_boot_verified`, bounded to the 01:46:03Z child) and the status each carried; follow `_verify_engine_boot` and `engine_boot.compare_boot` to the one input that keeps the status at `unavailable`/`pending` (the container's boot log read, the container name, the served pair, the compare's expected set) and name it with the value it had at 02:03Z. The read is a docker inspect or a narrow log grep, never `docker exec`.
2. If the input is a reading the box can make, fix the reading in a worktree with a test reproducing the stuck status on the pre-fix code; if it is a condition (the engine was recreated and the log the compare wants is gone), the probe gives up after a stated bound with a row saying why (`gave_up`, the reason), and `recovered`/`outstanding`/`gave_up` discriminate; `errors` counts exceptions only, as now.
3. Publish at the next gated restart (one unit); the step line reads `/health.boot_probes` after the settle, both branches named.
4. Results: the input, the before and after snapshot, the rows.

Constraints: `-m "not live"`; no `docker exec`; a read out of an image is `create`/`cp`/`rm` to `/dev/shm`; report once at DONE in the fixed shape.
