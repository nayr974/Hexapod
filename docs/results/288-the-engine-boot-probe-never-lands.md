# 288: the engine boot probe re-attempts for ever and never lands

Brief: `docs/tasks/288-the-engine-boot-probe-never-lands.md` (the planning
session, 2026-10-26 02:16Z, from results 286's 3.9 part). Box: **gx10-1**.
Worker: gx10-1's 288 subagent, 2026-10-29.

**Serves `docs/architecture/personality.md` section 9 only by the health
surface.** The fix is inside the brain's boot verification and its retry loop;
no faculty, no output of the robot and no console surface changes.

no-row-moved: the brain's boot verification is not a faculty; nothing the
robot does, says or shows changes, so no row of `personality.md` moves and
the audit's `Dated 2026-10-26` line stands

Receipt by the classifier, LIGHT. Its reason line, verbatim from
`tools/receipt_mode.py` over this span's six paths:

    mode: LIGHT
    reason: LIGHT: no perception path, no replay-marked test, no shared test
            infrastructure, and nothing collected only by test-overlay

## 1. Step 1: the input, and the value it had

### 1.1 The rows, and how much bigger the window is than the brief's

The brief's subject is nine rows over sixteen minutes. The fault did not stop
there and had not when the brief was written: it has been running for **five
days** and was still running when this task started.

`engine_boot_verified` by day and status, all-time (gx10-1 store, read-only):

```
sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro' \
  "SELECT substr(ts,1,10) d, json_extract(json,'$.status') st, COUNT(*)
     FROM ledger WHERE source='gateway'
      AND json_extract(json,'$.event')='engine_boot_verified'
    GROUP BY d, st ORDER BY d;"
```

| day | verified | unavailable |
|---|---|---|
| 2026-09-26 .. 2026-10-23 | 106 (last 2026-10-24T09:28:35.728Z) | 6 |
| 2026-10-24 | 9 | 166 |
| 2026-10-25 | 0 | 720 |
| 2026-10-26 | 0 | 716 |
| 2026-10-27 | 0 | 712 |
| 2026-10-28 | 0 | 712 |
| 2026-10-29 (to 01:36:11Z) | 0 | 43 |

720 a day is 86,400 / 120 exactly: the cadence, uninterrupted. **3,069 rows,
every one `unavailable`, from 2026-10-24T18:30:12.928Z to
2026-10-29T01:36:11.348Z, and `errors` 0 throughout.** The six `unavailable`
rows before 2026-10-24 are one-offs at single boots (one row each on 10-12,
10-14, 10-18, 10-22), which is the pre-252 shape: one attempt per start.

The last `verified` row, 2026-10-24T09:28:35.728Z, carries
`started_at = 2026-10-24T03:12:23.471887804Z`, `boot_block` 1600 and
`boot_snapshot` `7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd`. **That stamp is
the discriminator and section 1.3 says why.**

The retry loop's own rows, `boot_probe`, all 15 of them all-time:

| ts | probe | landed | attempts | delay_s |
|---|---|---|---|---|
| 2026-10-24T03:25:12.424Z | engine_boot | 0 | 0 | |
| 2026-10-24T03:25:13.765Z | engine_boot | 1 | 1 | 0.0 |
| 2026-10-24T04:51:02.045Z | engine_boot | 0 | 0 | |
| 2026-10-24T04:51:03.551Z | engine_boot | 1 | 1 | 0.0 |
| 2026-10-24T09:28:34.119Z | engine_boot | 0 | 0 | |
| 2026-10-24T09:28:35.730Z | engine_boot | 1 | 1 | 0.0 |
| 2026-10-24T18:30:11.740Z | engine_boot | 0 | 0 | |
| 2026-10-24T20:54:35.916Z | engine_boot | 0 | 0 | |
| 2026-10-25T09:05:15.149Z | engine_boot | 0 | 0 | |
| 2026-10-25T14:55:41.657Z | engine_boot | 0 | 0 | |
| 2026-10-25T18:20:02.193Z | engine_boot | 0 | 0 | |
| 2026-10-25T23:21:17.663Z | engine_boot | 0 | 0 | |
| 2026-10-26T01:46:03.863Z | engine_boot | 0 | 0 | |
| 2026-10-26T05:15:36.296Z | engine_boot | 0 | 0 | |
| 2026-10-26T06:44:57.172Z | engine_boot | 0 | 0 | |

Three deferral-and-landing PAIRS on 2026-10-24 before the box lost power
(each landing on its first re-attempt, 1.3 to 1.6 s later, `delay_s` 0.0 at
the row's rounding), and then **nine deferrals with no second row of any
kind** -- one per brain start. The alignment probe has never deferred once.

That table is the fault in the record's own words: 252 made the deferral
readable and the recovery readable, and "it never landed" is still only the
ABSENCE of the second row, which is the absence 252 was written to abolish.

### 1.2 The one input: the boot-log read, and its value is the empty string

`BootProbes._attempt` (`brain/src/brain/boot_probes.py`, `_attempt`) calls
`Brain._verify_engine_boot`, which calls `engine_boot.read_boot` and then
`compare_boot`; `compare_boot` copies `boot['status']` through untouched when
it is not `verified`, so the status `outstanding()` reads is `read_boot`'s.
Inside `read_boot` the chain is: `docker inspect` for identity, then ONE
`docker logs` call bounded to the boot, then `parse_boot` over its text.

**The input that keeps the status `unavailable` is that log read, and its
value at 02:03Z was the empty string.** Driven here against the live
container from this task's worktree -- the PRE-FIX module, asserted by
`__file__` -- at 2026-10-29T01:27Z:

```
module: /home/ryan/b288/wt/brain/src/brain/engine_boot.py
docker inspect --format {"Id":...,"Image":...,"State":...} qwen38-flash
                                                   392 bytes, 1 line
docker logs --timestamps --since ... --until ...        0 bytes, 0 lines
read_boot: {"status": "unavailable",
            "reason": "ValueError: boot identity unavailable",
            "block": null, "repo": null, "snapshot": null}
```

Byte-identical to all 3,069 rows. `parse_boot('')` raises
`ValueError('boot log lacks SERVE, attention block, or resolved snapshot')`;
`read_boot` catches it inside itself, which is why **`errors` is 0**: the
exception never reaches `_attempt`, so the loop sees a clean, failed answer
and asks again in 120 s.

The engine was and is serving, measured in one call at
2026-10-29T01:38:41Z: `GET http://127.0.0.1:18300/v1/models` -- the port taken
from the live argv, `docker inspect --format '{{json .Args}}'` -- answers
**200** with one model id, `qwen3.8-flash-next`, and the container's own log
carries `POST /v1/chat/completions ... 200 OK` at 2026-10-29T01:21:59.872Z.

### 1.3 WHY the window is empty: docker's forward log read stops at the power cut

The container is `qwen38-flash`, `State.StartedAt`
**2026-10-26T04:57:55.290192328Z**, running. The window `read_boot` asks for
is `[StartedAt, StartedAt + 30 min]`. Measured on this box, 2026-10-29
01:2xZ, same container, same serving process:

| call | lines |
|---|---|
| `docker logs --timestamps --since 2026-10-24T09:00:00Z --until 2026-10-24T09:30:00Z` | 915 |
| `docker logs --timestamps --since 2026-10-24T10:00:00Z --until 2026-10-24T11:00:00Z` | 11 |
| `docker logs --timestamps --since 2026-10-26T00:00:00Z --until 2026-10-26T01:00:00Z` | **0** |
| `docker logs --timestamps --since 2026-10-26T04:57:55.290192328Z --until +30m` | **0** |
| `docker logs --timestamps --since 2026-10-29T01:00:00Z --until 2026-10-29T01:30:00Z` | **0** |
| `docker logs --timestamps` (no filter) | 514,327, last line 2026-10-24T10:00:33.376640517Z |
| `docker logs --timestamps --tail 100` | 100, 2026-10-29T01:20:58Z to 01:22:59Z |

**Every time-filtered window after 2026-10-24T10:00:33.376640517Z returns
zero lines, including the live one, which `--tail 100` demonstrably can
read.** That instant is the last line written before gx10-1 lost power at
2026-10-24T10:00:00Z (`docs/CURRENT.md`: "WENT DOWN HARD 2026-10-24
10:00:00Z ... the power was off").

The depth boundary is sharp and pins the mechanism:

| `--tail n` | lines | first | last |
|---|---|---|---|
| 100,000 | 100,000 | 2026-10-26T00:27:26Z | live |
| 120,000 | 120,000 | 2026-10-24T23:24:58Z | live |
| 132,000 | 132,000 | 2026-10-24T18:37:08Z | live |
| **133,000** | **128** | 2026-10-24T09:55:19Z | **2026-10-24T10:00:33.376640517Z** |

So the json-file log is rotated into at least two files; the older one's last
entry is the last thing written before the power cut, the newer one begins at
2026-10-24T18:37:08Z, and **docker's FORWARD reader -- which is what any time
filter uses -- terminates at the end of the older file instead of continuing
into the newer one.** A `--tail` that seeks past that point lands in the
older file and hands back LESS than a shallower one did.

PROVENANCE, because two claims here are not the same kind. The BEHAVIOUR
above is measured by me on this box in the calls shown. The attribution to a
partial json entry left by the power cut is INFERRED: the files under
`/var/lib/docker/containers/` need root, this box has none, and the brief's
constraints forbid routing around that. The fix does not depend on which it
is -- it depends only on the measured behaviour.

### 1.4 The reading IS one the box can make, so this is step 2's first branch

The same boot, tailed rather than windowed, has all three anchors
`parse_boot` needs:

```
docker logs --timestamps --tail 100000 qwen38-flash | grep -n ...
  2026-10-26T05:06:13.800703625Z ... Setting attention block size to 1600 tokens
  2026-10-26T05:06:56.590556448Z ... Application startup complete.
  model='/root/.cache/huggingface/hub/models--local-inference-lab--
         Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd'
```

The boot is in the log. It is unreadable only through the call the code makes.
And the same question answered for 02:03Z on 2026-10-26: the engine boot
running then is the one whose `Application startup complete.` is stamped
2026-10-25T23:17:55.942483738Z (the last before 02:03Z; the engine restarted
six times between the power return and 2026-10-26T05:06Z), which sits in the
newer file and is therefore tail-readable and window-blind in exactly the
same way. **The value the brief asks for, at 02:03Z, is zero lines from a log
that held the boot.**

ONE BOOT IS GENUINELY GONE and it is worth naming because it is the other
branch's real instance: the post-power-return boot of 2026-10-24T18:2xZ falls
in the gap between the two files (the newer one starts at 18:37:08Z), so no
read this box can make recovers it. The brain child that started at
18:30:11Z could not have verified its engine by any route. That is the
condition, and section 2.2 is why the probe now stops instead of asking for
ever about it.

## 2. Step 2: the fix

### 2.1 The reading: the window is fetched a second way, and filtered HERE

`brain/src/brain/engine_boot.py`. The windowed read stays FIRST and unchanged
-- one cheap call, correct whenever docker's forward reader is healthy. When
its text does not parse, `read_window` tails the log and applies the SAME
window itself, by each line's own `--timestamps` stamp (`window_lines`,
`stamp_of`).

**Why that is not the thing the pre-288 comment refused.** The old comment
says "do not use `--tail`: Docker applies tail before time filtering, which
can hide an old boot even when its log exists", and it is right: a tailed
read can hand back a NEWER boot's lines for an OLDER boot's question, and
`parse_boot` takes the LAST match it finds. Filtering the tailed text here
keeps the window exact, so the parser still sees one boot. That invariant is
now pinned by an arm that asks for the old boot out of a log holding both
(`test_288_B`), which the pre-fix code passed by refusing to tail at all and
which must keep holding now that it does.

The depths are `TAIL_DEPTHS = (5_000, 40_000, 120_000, 200_000)` and the
FIRST whose window PARSES wins. They are sized from this engine's measured
log rate, about 35,000 lines a day while serving (32,349 on 2026-10-23,
38,059 on 2026-10-22), so they reach a boot roughly 3 hours, 1 day, 3.4 days
and 5.7 days old. **The ladder takes the first that parses and not the first
that looks deep enough, because coverage is not monotone in the depth** --
133,000 delivered 128 lines where 132,000 delivered 132,000 (section 1.3).
`test_288_G` drives that shape.

Each read is its own attempt: a windowed call that times out no longer takes
the fallback down with it. That is not hypothetical. The windowed call
measured **1.035 s** against this container's log -- about 646,000 lines, which
is 514,327 to the stopping point plus the 132,000 the tail reaches past it --
and `TIMEOUT_S` is 2.0 s, so it is one busy day from raising
`TimeoutExpired` out of the function whose fallback exists for its failure
(`test_288_F`).

### 2.2 The bound: `outstanding`, `recovered` and `gave_up` discriminate

`brain/src/brain/boot_probes.py`. 252 argued that a probe simply asked again
cannot LATCH, and that is a different property from being able to GIVE UP.
`BOOT_PROBE_MAX_ATTEMPTS = 30` on the 120 s cadence is 3,600 s, **4.1 times
the engine's own 877.2 s readiness barrier** (results 265, 42 served cold
loads, worst 584.5 s; results 270's evicted load took 508.690 s). A probe
still outstanding an hour after a boot is not waiting for the engine.

At the bound the probe writes a third kind of `boot_probe` row --
`gave_up: true`, `reason`, `max_attempts` -- and stops being attempted.
`/health.boot_probes` gains `gave_up` and `max_attempts`, and the three
numbers now have three subjects: `outstanding` is "has not landed", computed
from the brain this instant and never remembered; `recovered` is "deferred
and landed later", with when; `gave_up` is "no longer being attempted", with
why. `errors` still counts EXCEPTIONS only, as the brief requires -- which is
exactly why the five days read `errors: 0`.

**It is not a failure cache**, which was 252's whole argument and had to
survive: a give-up is dropped the moment the probe stops being outstanding,
so whoever lands it (`_on_tools_changed`'s realign, the nightly rebuild)
clears it untold, and a probe that goes outstanding again is attempted again
(`test_288_D`).

TWO CORRECTIONS I MADE TO MY OWN FIRST CUT, both of them holes of the same
shape:

- The exception path `continue`d past the bound, so a probe that RAISES every
  time -- the alignment probe while Tier A refuses -- would still have
  re-attempted for ever. Visible in `errors` rather than silent, and
  unbounded all the same. A bound that holds only for the quiet failure has a
  hole in exactly the shape of the loud one (`test_288_C`).
- The primary windowed read's exception propagated out of `read_window`, so
  the route that exists for its failure was disabled by it (2.1, `test_288_F`).

### 2.3 The reason the row could not say which: five words, not one type

`read_boot` raises `ValueError` in three different places and the row carried
`type(exc).__name__ + ': boot identity unavailable'` and nothing else, so
`ValueError: boot identity unavailable` was the whole answer for "the engine
is not running", "the boot is not in any readable log" and "the engine
changed while I read it" alike: 3,069 rows that cannot say which. `read_boot`
now also returns `reason_code` from a closed vocabulary of five -- ALL OUR OWN
WORDS, never docker's output, so the no-credentials contract the reason
string already keeps is untouched -- and `log_route` (`since` or `tail:<n>`),
and `Brain._record_engine_boot` puts both on the `engine_boot_verified` row.
The give-up row's `reason` is that same code.

## 3. Step 3: the publish

PENDING at the time this section was written; appended after the gated
restart below.

## 4. The before and after snapshot

### 4.1 Before, read live from the brain's own route

`curl http://10.0.0.44:18792/health`, brain child 1139568, up since
2026-10-26T06:44:55Z (`ExecMainStartTimestamp`, `NRestarts=0`):

```
read at 2026-10-29T01:38:47Z (`date -u` in the same call as the curl)
boot_probes: {"period_s": 120.0, "outstanding": ["engine_boot"],
              "attempts": {"engine_boot": 1985}, "recovered": {},
              "deferred_at": {"engine_boot": 1792997097.17213}, "errors": 0}
engine_verification: {"status": "unavailable",
              "reason": "ValueError: boot identity unavailable",
              "block_agrees": null, "lock_agrees": null,
              "warnings": ["engine boot verification unavailable"]}
```

`deferred_at` is 2026-10-26T06:44:57Z: the probe has been outstanding for the
whole 2.86 days of this child -- **1,985 attempts, 0 errors, 0 recoveries** --
and 1,985 `engine_boot_verified` rows under this pid alone (count read
2026-10-29T01:36:11Z). `engine_verification` was read from the same response;
its stamp is the same call's.

### 4.2 After, the fixed reader driven against the SAME live engine, pre-deploy

The fixed module, same worktree, `__file__` asserted, same container, 01:30Z:

```
module: /home/ryan/b288/wt/brain/src/brain/engine_boot.py
inspect ...                                     392 bytes,      1 line,  0.009 s
logs --timestamps --since 2026-10-26T04:57:55Z        0 bytes,  0 lines, 1.035 s
logs --timestamps --tail 5000                   981,305 bytes,  5,000 lines, 0.036 s
logs --timestamps --tail 40000                9,520,557 bytes, 40,000 lines, 0.197 s
logs --timestamps --tail 120000              29,430,287 bytes, 120,394 lines, 0.622 s
inspect ...                                     392 bytes,      1 line,  0.024 s
read_boot: {"status": "verified", "reason": null, "reason_code": null,
            "log_route": "tail:120000", "block": 1600,
            "repo": "local-inference-lab/Qwen3.8-Flash-Next-NVFP4",
            "snapshot": "7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd",
            "started_at": "2026-10-26T04:57:55.290192328Z"}
```

**`verified`, on the subject that has answered `unavailable` 3,069 times.**
The snapshot is the one the last `verified` row of 2026-10-24 carried and the
one `deploy/models.lock` names -- `lock_tier_a` over this worktree's
`deploy/models.lock` returns `repo
local-inference-lab/Qwen3.8-Flash-Next-NVFP4`, `snapshot
7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd`, `error None`, read
2026-10-29T01:38:41Z -- so `block_agrees` and `lock_agrees` both have real
values on both sides again. Whole read 2.163 s wall; no single
subprocess exceeded 1.035 s against the 2.0 s per-call ceiling.

THE STATE THAT WOULD CHANGE THESE NUMBERS, named so it is an instrument and
not a reading: a container recreate (a new `StartedAt` whose boot is inside
the newest log file) makes the `since` route answer again and `log_route`
reads `since`; a boot older than 200,000 lines of serving, or one in the gap
between two rotated files, makes every route fail and the probe writes one
`gave_up` row with `boot_not_in_readable_log` instead of 720 rows a day.

## 5. The gates, and what they ran

### 5.1 The pre-fix red, seen before the green was trusted

The thirteen new arms were run against a worktree at `origin/main` with ONLY
the two test files copied in, module `__file__` asserted at
`/home/ryan/b288/pre/brain/src/brain/engine_boot.py`:

```
12 failed, 1 passed, 17 deselected
```

The one that passes pre-fix is `test_288_B` (the tail must answer the window
it was asked), and that is correct and said out loud: the pre-fix code has
that property because it never tails, and the arm exists to keep it once the
code does. Everything else is red: the two `TypeError`s on
`max_attempts`, the reason codes, the routes, the ladder, the window filter,
and the two arms that drive the pre-fix counter's own shape.

### 5.2 The receipt

Appended below with its verdict file and sum-of-exits.

## 6. What Ryan is told, in plain words

- **The robot's self-check on its own engine has been failing for five days,
  and the engine was fine the whole time.** When the brain starts it reads
  the engine container's boot log to confirm which model is actually loaded
  and with which settings. Since the power cut on 2026-10-24 that read has
  come back empty -- not because the log is missing, but because the way the
  code asks for it stops at the moment the power went off. The check now asks
  a second way and gets the right answer: the model and settings match what
  the manifest says they should be.
- **Nothing he saw was affected.** This check does not gate anything; it
  writes a warning and a row. What it cost was the robot's ability to say
  "yes, the engine I am talking to is the one I think it is" -- and 3,069
  identical rows in the store.
- **And it now knows how to stop asking.** A check that cannot succeed used
  to retry every two minutes for ever with no errors recorded, which looks
  identical to a check that is patiently waiting. After an hour it writes
  down that it gave up and why.
- Nothing is owed from him for this task.
