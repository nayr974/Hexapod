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
(`tests/test_engine_boot_verification.py::test_288_B`), which the pre-fix code passed by refusing to tail at all and
which must keep holding now that it does.

The depths are `TAIL_DEPTHS = (5_000, 40_000, 120_000, 200_000)` and the
FIRST whose window PARSES wins. They are sized from this engine's measured
log rate, about 35,000 lines a day while serving (32,349 on 2026-10-23,
38,059 on 2026-10-22), so they reach a boot roughly 3 hours, 1 day, 3.4 days
and 5.7 days old. **The ladder takes the first that parses and not the first
that looks deep enough, because coverage is not monotone in the depth** --
133,000 delivered 128 lines where 132,000 delivered 132,000 (section 1.3).
`tests/test_engine_boot_verification.py::test_288_G` drives that shape.

Each read is its own attempt: a windowed call that times out no longer takes
the fallback down with it. That is not hypothetical. The windowed call
measured **1.035 s** against this container's log -- about 646,000 lines, which
is 514,327 to the stopping point plus the 132,000 the tail reaches past it --
and `TIMEOUT_S` is 2.0 s, so it is one busy day from raising
`TimeoutExpired` out of the function whose fallback exists for its failure
(`tests/test_engine_boot_verification.py::test_288_F`).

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
(`tests/rules/test_boot_probes_retry.py::test_288_D`).

TWO CORRECTIONS I MADE TO MY OWN FIRST CUT, both of them holes of the same
shape:

- The exception path `continue`d past the bound, so a probe that RAISES every
  time -- the alignment probe while Tier A refuses -- would still have
  re-attempted for ever. Visible in `errors` rather than silent, and
  unbounded all the same. A bound that holds only for the quiet failure has a
  hole in exactly the shape of the loud one (`tests/rules/test_boot_probes_retry.py::test_288_C`).
- The primary windowed read's exception propagated out of `read_window`, so
  the route that exists for its failure was disabled by it (2.1,
  `tests/test_engine_boot_verification.py::test_288_F`).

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

## 3. Step 3: the publish -- ON ORIGIN, NOT IN FORCE, AND THE GATE IS SHUT

### 3.1 What landed, where

**ON ORIGIN: 5e1a1b0879374f39b0e1d38f80d69345077606d1, tree
5f33032f667a57fbd24b3fdbe1a61327cd275232, at 2026-10-29T02:29:44Z**, by
`tools/push_gate.sh --push-docs-union b363a1f0eef7a0be6d4230bf07dbfb53aa22e411`.
Landed test, run here after a fetch: `git merge-base --is-ancestor
5e1a1b08 origin/main` exits 0.

Three pushes were needed and the two refusals are the record of why:

- **gates288** was green on tree `5c93648...` over base `5f556b83`, and gx10-2
  then landed 292 steps 2-3 (`9ed5e36f`, brain code) by the planning session's
  ordering. A rebase that brings CODE voids a receipt, so that green is
  SUPERSEDED, not quoted. My window take ref was released early, at
  2026-10-29T01:57:51Z, so nothing of mine held their push.
- **The re-arm on the union hit exit 11** (origin moved to `9d6db788` during
  the 41 s precheck; nothing was armed, no ref taken, no log written) and was
  re-chained.
- **gates288b** was green on the union tree `b363a1f0...`, and `--push` then
  refused on the ancestor test because the planning session landed `9e8080db`
  (docs) inside the window. The incoming span was `docs/CURRENT.md` and
  `docs/HANDOFF-PLANNING-SESSION.md` only, so the union route applied: it
  asserted my code subtrees equal the receipted tree, re-ran `make lint` AND
  the full suite on the union (`UNION-TEST 10680 passed, 16 skipped, 17
  deselected, 1 xfailed`; `5 passed, 2 skipped` replay), and pushed.

### 3.2 The live tree is fast-forwarded and the code is NOT IN FORCE

`/home/ryan/Repos/Hexapod` was fast-forwarded to `5e1a1b08` at
2026-10-29T02:30:43Z, `git status --porcelain` 0 lines before and after. The
span `4b5b99ea..5e1a1b08` carries **five code paths, all under `brain/src`**
and none under `perception/`, `mind/` or `body/`:

```
brain/src/brain/app.py              288
brain/src/brain/boot_probes.py      288
brain/src/brain/engine_boot.py      288
brain/src/brain/integrations/roon.py        292 steps 2-3 (gx10-2)
brain/src/brain/integrations/supervisor.py  292 steps 2-3 (gx10-2)
```

No `deploy/` path and no `pyproject.toml`/`uv.lock` in the span, so `make
units-install` is a no-op for it and no dependency moved. The small-publish
instrument agrees: **5 of 5 `.pth` files in the live venv sha256-UNCHANGED**
across the pull (`_editable_impl_body`, `_editable_impl_brain`,
`_editable_impl_mind`, `_editable_impl_perception`, `_virtualenv`), count
printed rather than remembered.

**THE IN-FORCE READING IS NEGATIVE AND UNAMBIGUOUS.** `brain.service`
`ExecMainStartTimestamp` is 2026-10-26 06:44:55 UTC; every changed module's
`.pyc` is older than its own source, read 2026-10-29T02:32:42Z:

| module | source mtime | `__pycache__` `.pyc` mtime |
|---|---|---|
| `brain/engine_boot.py` | 2026-10-29 02:30:42 | 2026-09-26 01:43:45 |
| `brain/boot_probes.py` | 2026-10-29 02:30:42 | 2026-10-24 03:25:11 |
| `brain/app.py` | 2026-10-29 02:30:42 | 2026-10-26 05:15:34 |
| `brain/integrations/roon.py` | 2026-10-29 02:30:42 | 2026-10-26 06:44:56 |
| `brain/integrations/supervisor.py` | 2026-10-29 02:30:42 | 2026-10-14 15:50:17 |

A `.pyc` older than its SOURCE is the definitive not-in-force reading, and it
is the whole table rather than one row. **Both 288 and 292 steps 2-3 are on
disk and neither is running.**

### 3.3 THE QUIET GATE IS SHUT, AND IT IS SHUT BY 288'S OWN FAULT

The gate was run bare, its exit captured, and the restart branched on it in
one statement -- never a pipeline. It returned **exit 1, GATE SHUT**, so
**nothing was restarted**. Clauses 1, 3, 4 and 5 are OPEN (clause 3: Tier A
answers `/v1/models` 200 on the port read from its own argv; clause 5: his
quiet 36,255.2 s, courtesy WAIVED at 0 s by standing word).

**CLAUSE 2 is the shut one -- "no engine-side ERROR run since the engine last
began serving" -- and its own output says it could not find the serve line,
in 288's exact words:**

```
serve line: ABSENT (bounded on StartedAt)  [docker logs qwen38-flash]
no 'Application startup complete' line. StartedAt 2026-10-26T04:57:55.290Z;
windows read -- boot StartedAt..+3600s: 0 entries; tail 4000 entries: 4000
entries 2026-10-29T00:26:53.404Z..2026-10-29T02:31:35.729Z; wide
StartedAt..now (the hole): 0 entries; HOLE 239338s between the boot window's
end 2026-10-26T05:57:55.290Z and the tail's oldest entry, so `--since
StartedAt` (to now) was read as well; `--since` IS CONTRADICTED on this
container (0 entries over a window the tail read entries inside), so an
ABSENT serve line here is UNMEASURED, not a quiet engine
engine-side ERROR runs since serve: 2  (ERROR rows since serve 6 of 250 all-time)
breakdown: {'ENGINE-SIDE TierUnavailable (tier a)': 2, 'not engine-side AmbientHeld': 4}
```

**That is a SECOND, INDEPENDENT INSTRUMENT measuring 288's mechanism**, by a
different tool, at a different hour, with its own words for it: a `--since`
window reading 0 entries where the tail reads entries inside the same window.
`tools/quiet_gate.py` reached the same verdict about the same container
without any knowledge of this task, which is the corroboration section 1.3
could not give itself.

And the consequence is circular and worth stating plainly: **the gate that
must approve 288's publish is blinded by the fault 288 fixes.** Unable to
bound clause 2 at the serve line (2026-10-26T05:06:56.590Z, which section 1.4
read out of the log by tail), it fell back to `StartedAt` 2.8 days earlier and
swept up two ERROR runs from the engine's own cold load.

**THE TWO RUNS, READ, so the report is actionable rather than a shrug:**

```
sqlite3 ...?mode=ro "SELECT id, ts, substr(error,1,60) FROM runs
  WHERE state='ERROR' AND ts >= '2026-10-26T04:57:55.290Z' ORDER BY id;"
16872 | 2026-10-26T05:05:53.632Z | TierUnavailable: tier a is not answering: ConnectError(...
16874 | 2026-10-26T05:05:54.211Z | TierUnavailable: tier a is not answering: ConnectError(...
```

Both are at **2026-10-26T05:05:5xZ, about 63 seconds BEFORE that boot's
`Application startup complete` at 05:06:56.590Z**: they are the engine coming
up, not a sick engine, and they are 2.8 days stale. The live control, read in
the same call at 02:32:11Z: the newest run of any state is 17199 at
2026-10-29T01:50:12.398Z, state FINAL. With the bound at the serve line both
ERRORs fall before it and clause 2 would be OPEN.

**I DID NOT RESTART.** The rule is "if the gate is SHUT, do not restart;
report the shut clause and stop", and it is not weakened by my being able to
explain the clause -- explaining a red is exactly how an agent talks itself
past one, and this box's own fault family is acting past a check it had just
printed. The precedent for proceeding exists (290 step 2b restarted after
verifying from the gate log that the shut clause's runs sat inside 280's
outage window) but it was a judgement taken by a session that owned it, and
the instruction governing this task says stop.

**SO THE PUBLISH IS OWED, and one gate-chained brain-only restart does it**
for both 288 and 292 steps 2-3 together. Three things a later reader needs:

1. **Any brain start now publishes both.** The code is on disk and
   `brain.service` `uv run`s from the working tree, so whoever next starts the
   brain -- a deliberate publish, a crash, a reboot -- puts 292's leak fix and
   288 in force. There is no state in which the tree is pulled and the next
   child runs the old code.
2. **A brain-only restart is the right unit.** Nothing under `perception/`,
   `mind/` or `body/` changed, and perception does not import `brain` at all:
   `grep -rn "import brain" --include=*.py perception/src` returns 0 lines,
   and 0 files under `perception/`, `mind/` or `body/` name `engine_boot` or
   `boot_probes`.
3. **Re-run the gate at the moment of the restart, do not trust this reading.**
   Clause 2's input is the same unmeasured serve line until 288 is in force,
   so it will very likely read SHUT again for the same stale pair; that is a
   decision for whoever owns the restart, not a thing to assume away here.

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

**THE ARM NAMES BELOW ARE SPELLED FROM THE REPO ROOT** because the two test
files both number their 288 arms from A: `test_288_C` alone resolves against
the wrong one. (They were bare names in the commit that landed the code; that
is this file's own fault, corrected in the docs commit that carries section
3's step line.)

### 3.4 THE EXCEPTION WAS RULED, VERIFIED HERE ON FOUR LEGS, AND THEN REFUSED AT THE PERMISSION BOUNDARY

The planning session ruled clause 2 an explained exception -- the same ruling
and the same evidence as 2026-10-26 06:44Z -- and required the box to verify it
rather than take it on the ruling. **All four legs verified by me, read-only,
and none of them relayed:**

1. **The two runs sit inside gates280's outage window**, read from
   `/home/ryan/bench-archive/280/gates280.log` and not taken from the message:

   ```
   :38  2026-10-26T03:34:24.600Z ######## TIER A OUTAGE START
   :39    stop at 2026-10-26T03:34:24; state exited (...); TierA=000 (expect 000)
   :43  2026-10-26T04:57:55.266Z docker start qwen38-flash
   :44    TierA 200 after ~546s; serve-line read: --tail 3000 returned 3000 entries
          covering 2026-10-26T02:01:40.617209151Z..2026-10-26T05:06:57.274894243Z;
          last serve line 2026-10-26T05:06:56.590556448Z;
          this start 2026-10-26T04:57:55.290192328Z
   :46  2026-10-26T05:06:57.360Z ######## TIER A OUTAGE END (start_engine rc=0)
   ```

   The window is **[2026-10-26T03:34:24, 2026-10-26T05:06:56]** and runs 16872
   (05:05:53.632Z) and 16874 (05:05:54.211Z) are inside it, 63 s before its end.

   **AND THAT LOG IS A THIRD INDEPENDENT WITNESS FOR 288.** `four_gates.sh`'s
   own serve-line read is `--tail 3000`, and it WORKED on this container on
   2026-10-26 -- returning the serve line the quiet gate cannot see today. The
   same question, the same container, two answers, decided by `--tail` against
   `--since`. 288's fix is the read `four_gates.sh` was already doing.

2. **Clause 2 is the ONLY shut clause**, re-read 2026-10-29T02:38:51Z: clauses
   1, 3, 4 and 5 OPEN, shut-clause count 1, clause number 2.
3. **No third run has appeared.** The engine-side set is still exactly
   `16872,16874`; the other four ERROR rows in the window are `AmbientHeld`,
   which the gate itself classifies "not engine-side". Live control in the same
   call: the newest run of any state is 17199, FINAL, 2026-10-29T01:50:12.398Z.
4. **The gate still says its serve-line read is unmeasured**, verbatim and
   quoted here because a crossing is reasoned on the record or it is silent:

   ```
   CLAUSE 2  SHUT    no engine-side ERROR run since the engine last began serving
       serve line: ABSENT (bounded on StartedAt)  [docker logs qwen38-flash]
       bound       2026-10-26T04:57:55.290Z  (StartedAt (serve line ABSENT); clause 3
                   answered 200, so the engine IS serving and a run older than the
                   container cannot be evidence about it)
       no 'Application startup complete' line. ... boot StartedAt..+3600s: 0 entries;
       tail 4000 entries: 4000 entries 2026-10-29T00:48:22.108Z..2026-10-29T02:38:52.599Z;
       wide StartedAt..now (the hole): 0 entries; HOLE 240626s ...; `--since` IS
       CONTRADICTED on this container (0 entries over a window the tail read entries
       inside), so an ABSENT serve line here is UNMEASURED, not a quiet engine
   ```

**SO THE EXCEPTION HOLDS AND THE RESTART STILL DID NOT HAPPEN, FOR A DIFFERENT
REASON: `systemctl --user restart brain` WAS REFUSED AT THIS BOX'S PERMISSION
BOUNDARY, classified `[Production Deploy]`.** The restart was chained to the
four verifications in one statement, so nothing was acted on before they were
read; the whole statement was denied.

**That refusal is not a thing to route around and was not routed around.** The
rule is that a permission denial stops the work and is surfaced, never retried
by another route and never asked of a peer -- and a ruling from the planning
session cannot grant it, because an agent's message is not the permission
system. There are obvious second routes here (stop-then-start, or killing the
child under `Restart=always`) and none was tried. **The publish is therefore
owed to whoever holds that permission, which means Ryan or the planning
session's own hand.**

Everything that needs no permission is done, so the restart is one command
with its paired reading already taken:

- the live tree is at `f8a873b1`, clean, `make units-install` a no-op;
- the baseline for the after-read is section 4A.2's last row, re-taken at
  **2026-10-29T02:39:06.763Z**: subject pid 1139568 `Name=brain` (resolved by
  `pgrep -P` from the `uv` launcher 1139542), **threads 369**, VmRSS 958,016 kB,
  fd_total 47, 1 socket to the core's port, 24 TCP total; perception control
  1002481 alive at 34 fds / 65 threads;
- the reconnect rate beside it, per whole minute: **1,384 at 02:36, 1,670 at
  02:37, 1,422 at 02:38**;
- the step line owed with the restart is section 3.2's `.pyc` table re-read
  after it, plus both spans named: `4b5b99ea..5e1a1b08` for the code
  (288's three modules and 292's two) and `..f8a873b1` for the records.

## 4A. 292's leak: the before-reads this box owed, and a correction to the subject

Not 288's subject. The planning session assigned the publish's before-and-after
control to this task because one restart carries both landings, so the
before-reads are here and the after-reads are owed with the restart.

### 4A.1 The subject is resolved by `pgrep -P`, never `MainPID`

`brain.service` `MainPID` is **1139542, `Name=uv`** -- the launcher. The brain
is its child, **1139568, `Name=brain`**, and every reading below names which
pid it came from. An after-read resolved differently from a before-read would
compare a brain against a wrapper and call the leak fixed; the reader refuses
rather than guesses, printing `SUBJECT ABSENT ... NOT ZERO, UNRESOLVED` if no
child is `Name=brain`. The control is perception's live child, 1002481,
`Name=perception-tick`, read in the same call so it is a control and not a
blind zero.

### 4A.2 THE SOCKET COUNT IS CHURN, NOT THE LEAK -- a correction

Relayed, measured by the planning session at 2026-10-29T01:58:40Z on pid
1139568: **116 of 131 TCP sockets to the core's port, 488 threads against
perception's 65, VmRSS 958,568 kB, `Max open files` 500,000 so file
descriptors are not the mechanism.** Its own earlier "~430 leaked clients" was
arithmetic and is refuted by that count; 116/488/958 MB is what travels.

**Measured by me on the same pid four minutes later, and it does not hold
still.** Four samples, 45 s apart, counts only, the remote address never
printed:

| read (UTC) | sockets to the core's port | threads | fd_total | VmRSS kB |
|---|---|---|---|---|
| 01:58:40 (planning session) | 116 | 488 | 168 | 958,568 |
| 02:03:08 | 1 | 366 | 45 | 956,596 |
| 02:03:53 | 1 | 366 | 48 | 956,596 |
| 02:04:38 | 8 | 383 | 53 | 956,832 |
| 02:05:23 | 1 | 366 | 45 | 956,596 |
| 02:31:35 (immediately pre-restart-attempt) | 1 | 369 | 46 | 957,624 |

**So the socket count swung 116 -> 1 -> 8 -> 1 on one pid with no restart, and
it cannot be the before/after discriminator**: a post-restart reading of 1
would be indistinguishable from this floor. The planning session's 116 is a
real BURST and not a wrong reading -- 488 threads at that instant minus the
366 floor is 122, which is the 116 sockets plus change, so the two agree -- but
a burst is not an accumulation. This is the churn trap in socket form: the
sockets are opened and closed per reconnect cycle, and what ACCUMULATES is one
`_socket_watcher` thread per leaked client, which `roonapi` never exits
without `stop()` (results 292 section 1.1).

**THE DISCRIMINATING INSTRUMENT IS THE THREAD COUNT, and a second one
corroborates it through an independent route: the reconnect line rate.**
`~/.local/state/hexapod/log/brain.log`, marker `Socket connection lost! Will
try to reconnect in 20s`, per whole minute, read 2026-10-29T02:31:13Z:

```
1414  2026-10-29 02:18      1400  02:23      1410  02:26
1678  2026-10-29 02:19      1682  02:24      1644  02:27
1478  2026-10-29 02:20      1614  02:25      1386  02:28
1546  2026-10-29 02:21                       1688  02:29
1642  2026-10-29 02:22                       1656  02:30
```

**About 1,500 such lines a minute, steady over thirteen consecutive whole
minutes; 1,718,158 all-time.** And it closes on the thread count
arithmetically: 366 watcher threads retrying on `roonapi`'s 21 s sleep is
about 1,050 a minute, and 369 threads with the bursts on top is the right
order for 1,386-1,688. Two instruments, two sources, one quantity.

For comparison and not as a figure of mine: results 290 measured **18 reconnect
CYCLES a minute** over 89 minutes on a child a few hours old. The rate above is
on a child 2.8 days old. The two are consistent with accumulation, and the
cycle-to-line conversion is not attempted here.

### 4A.3 What is owed with the restart

The after-reads, same reader, same `pgrep -P` resolution: thread count and the
per-minute reconnect rate on the new child immediately after, and again after
at least one scrobbler cycle (`SCROBBLE_CRON` is `*/10 6-23 * * *`, results 292
section 1.2), because an immediate reading only shows that a restart empties
the leak -- which results 290 already established -- and the question 292
answers is whether it REFILLS. The authority for the site is results 292
section 1.2 on origin, which corrects its own brief's amendment: the 600 s
clock is the scrobbler's `now_playing_source`, not `IntegrationRunner`, which
registers a family on a transition. I read section 1.2, not the amendment.

## 5. The gates, and what they ran

### 5.1 The pre-fix red, seen before the green was trusted

The thirteen new arms were run against a worktree at `origin/main` with ONLY
the two test files copied in, module `__file__` asserted at
`/home/ryan/b288/pre/brain/src/brain/engine_boot.py`:

```
12 failed, 1 passed, 17 deselected
```

The one that passes pre-fix is `tests/test_engine_boot_verification.py::test_288_B` (the tail must answer the window
it was asked), and that is correct and said out loud: the pre-fix code has
that property because it never tails, and the arm exists to keep it once the
code does. Everything else is red: the two `TypeError`s on
`max_attempts`, the reason codes, the routes, the ladder, the window filter,
and the two arms that drive the pre-fix counter's own shape.

### 5.2 The receipts, both of them

Read from the SMALLEST files in each gate's output directory and from
`receipt.txt`, never from the runner's scrollback.

**gates288b -- THE ONE THAT WAS PUSHED.** Tree
`b363a1f0eef7a0be6d4230bf07dbfb53aa22e411`, HEAD `d54f91fac`, `dirty 0` at the
start and `dirty-lines-after 0` at the end.

```
######## MODE LIGHT  (classifier rc=0, tool tools/receipt_mode.py)
GATE lint exit 0  2026-10-29T02:01:54Z -> 2026-10-29T02:01:59Z
GATE test exit 0  2026-10-29T02:01:59Z -> 2026-10-29T02:14:55Z
  10680 passed, 16 skipped, 17 deselected, 1 xfailed, 253 warnings in 694.53s
  5 passed, 2 skipped, 10707 deselected, 2 warnings in 78.74s
  per-file tests/rules/test_boot_probes_retry.py: 12 passed in 0.23s
  per-file tests/test_engine_boot_verification.py: 18 passed in 0.36s
RECEIPT end 2026-10-29T02:14:57Z sum-of-exits 0 over 2 gates: lint 0 test 0
```

BOTH pytest summaries are above, which is the point of reading them both: the
replay invocation is the second line, `5 passed, 2 skipped`, and the
`10707 deselected` on it is its OWN expression's and not the live set. The
skip set: 16 skipped plus the `module-skips` line's **34 tests UNCOLLECTED by
`make test`** in `tests/rules/test_perception_sev.py` (a column-0
`importorskip("cv2")`, run by `make test-overlay`), named rather than left to
be inferred from a total. No gate was skipped. `nvrm-in-window 0` over a
denominator the receipt prints itself (0 kernel lines in-window against 1,691
since boot by the same mechanism), so the zero is a reading.

**gates288 -- SUPERSEDED, recorded because a green that was voided is still
part of the record.** Tree `5c9364844c14954dcc7de2da794ff46ce874dcb1`, LIGHT,
`sum-of-exits 0 over 2 gates: lint 0 test 0`, `10645 passed, 16 skipped, 1
xfailed` plus `5 passed, 2 skipped`, ended 2026-10-29T01:56:38Z. It is NOT the
receipt for what landed: gx10-2's 292 brought brain code afterwards and a
rebase over code voids a receipt.

`make precheck` was green before each arm, which is what the arm refuses
without (exit 98 since 247): `PRECHECK GREEN tree 5c93648...` (1,645 passed
over 45 selected files) and `PRECHECK GREEN tree b363a1f0...`.

### 5.3 A SLIP OF MINE, inside the first window, and why it did not reach the push

About 50 seconds after arming gates288 I edited `docs/results/288-...md` in
the worktree to qualify two test citations, and reverted it 20 seconds later
at 01:44:16Z -- a dirty tree inside a receipt window, which is the thing a
receipt's tree id exists to exclude. It did not touch the receipt, and the
gate's own instruments are what say so rather than my recollection: the lint
gate ran 01:43:09Z -> 01:43:14Z, BEFORE the edit; the test gate (01:43:14Z ->
01:56:36Z) reads no docs file; `dirty-lines-after` is 0. And the receipt that
was pushed is gates288b, armed 18 minutes later over a tree built from the
reverted file. The correction itself is in the docs commit that carries
section 3, lint-gated by the union route on its own push.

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
- **The last step needs a permission this box does not have.** Restarting the
  brain was refused here as a production deploy, so the publish is his or the
  planning session's to take -- one command, with everything else already done
  and the before-reading already on the record.
- **One thing is owed, and it is a judgement rather than a chore.** The fix is
  on origin and on the robot's disk, but it is not running: publishing it needs
  one brain restart, and the restart gate said no. It said no for a stale
  reason -- the two errors it found are the engine finishing its own startup on
  2026-10-26, a minute before it began serving, and the robot has answered
  normally ever since -- but a gate that says no is a gate that says no, so
  nothing was restarted. Whoever takes that restart also puts the music fix
  (292, from the other box) in force in the same move, because both are on
  disk now.
- **And his music is still broken until that restart happens.** The leak is
  live: about 1,500 "socket connection lost" lines a minute right now.
