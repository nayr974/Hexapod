# 243: the brain waits for its engine before it serves

Box: **gx10-1**. Step 0 by a read-only agent (`read243`), 2026-10-22
14:0x-14:2xZ. Steps 1 and 2 by the orchestrating session in a worktree at
`/dev/shm/hexapod-243-build`, built on `origin/main` `cf29be92`. This file is
written by the step-0 agent, which holds its own figures; every number below
carries whether it was **measured here** (by `read243`, on this box, read in
the same call as the sentence quoting it), **builder-measured** (the build
session's reading, recorded as handed over and not re-taken), or
**re-derived here** (a builder figure this agent took again itself).

Serves `docs/architecture/personality.md` section 2.5 (hearing: a turn that
reaches the brain is answered, never dropped into an engine that is not there)
and section 14's rule. **No audit row of `personality.md` moved, and none
should yet**: steps 1 and 2 are a commit, not a publish. Nothing has been
installed and no unit has been restarted, so the robot's behaviour is
unchanged by this file. The 2.5 annotation belongs to step 3.

Store read `read-only` throughout (`sqlite3 -readonly
/home/ryan/.local/share/hexapod/hexapod.db`). Code read from the live tree
`/home/ryan/Repos/Hexapod` at `450228fb`; records read from `origin/main`.
The box power-cycled 2026-10-22, boot `-1` ending 08:15:36Z and boot `0`
beginning 08:16:32Z (`journalctl --list-boots`), so every figure about the
morning is bounded on both sides by that boot's own markers.

**THE BRIEF'S CENTRAL PREMISE DOES NOT HOLD, and it is the premise step 1 was
written on.** Brief 243 step 1 asks for `wait-engine.sh tier-a` *"(or the
worker's name)"* to be written, *"reading the engine's port the way
`tools/quiet_gate.py` does, from `docker inspect` `.Path` and `.Args`, never a
literal"*. `deploy/wait-engine.sh` has accepted a `tier-a` target since task
19 Part A.1 (`:71`, `:135-136`), and that target already resolved the live
port: `deploy/wait-engine.sh tier-a --print-url` prints
`http://127.0.0.1:18300/health`, exit 0, and the engine answers that URL
**200** (both measured here; both also taken independently by the build
session before the build, which additionally counted `wait-engine.sh tier-a`
in the LOADED `ExecStartPre` value and got **0**, `grep -c` exit 1, read on
its own line). The gap was never the script. The gap was that the unit never
called it. The consequence is that step 1 changed **two** files and left
`deploy/wait-engine.sh` untouched, which is the step-0 read paying for itself.

## 1. The six things to read first

1. **`wait-engine.sh` needed no change.** The `tier-a` target existed and
   resolved the live port from `BRAIN_TIER_A_URL`. Section 2.1.
2. **The loaded unit was byte-identical to the tracked one and to
   `origin/main`'s**, so nothing was owed from a past edit and the absence was
   the design, not a missed `make units-install`. Section 2.2.
3. **The measured fault re-derives, with two corrections**: the engine was
   ready at 08:25:39.310Z, not 08:25:54Z, so the gap is **4 min 35.3 s**; and
   **zero turns of any source** fell in it. Section 2.3.
4. **Cold loads are 532-543 s over n=3, and a warm start is not
   distinguishable from a cold one** -- the hard-power-cycle load was faster
   than two page-cache-warm ones. Section 2.4.
5. **The brain's 2-minute prefix warm self-heals; the stable-prefix alignment
   latches.** The latch cost **5 h 33 m** of unaligned serving on 2026-10-22,
   against 4 min 35 s of unavailability. Sections 2.5 and 5.
6. **Past a barrier's bound the unit would retry forever**, because
   `StartLimitIntervalSec` is 10 s and an attempt costs 603-1860 s. Section
   2.6.

## 2. Step 0: the premises, re-read

### 2.1 `wait-engine.sh`: its targets, and how each finds a port

`deploy/wait-engine.sh:71` accepts `tier-a|tier-b|tts|stt`. Resolution is
three-deep and first-hit-wins (`:145-150`), per target: the explicit health
knob (`BRAIN_TIER_A_HEALTH_URL` and its three siblings, `:135-142`); failing
that, the service URL the brain itself dials (`BRAIN_TIER_A_URL`) with
`/health` derived from it by `derive_health` (`:102-119`, scheme + authority +
`/health`, `ws` becoming `http`, any path, query or fragment dropped);
failing that, this file's own loopback literal, `http://127.0.0.1:8000` for
`tier-a` (`:136`). Each env read is one key by name out of `$BRAIN_ENV_FILE`
(`env_value`, `:92-99`: `sed -n "s/^[[:space:]]*${key}=//p" | tail -n 1`,
never sourced, never printing a line).

**No target resolves a port from the engine's live argv, and none reads a
literal in practice.** Measured here: `tier-a --print-url` gives
`http://127.0.0.1:18300/health` (exit 0) -- the live engine's port, from the
env file. The literal is reached only when the key is unset, and `:8000`
answers nothing on this box (curl exit 7, HTTP code `000`, measured here).
The ExecStartPre line names no address at all, for any target.

What it treats as up is `curl -sf -m 2 "$url"` (`:160`). **`-f` means a
non-2xx is not up**: a `/health` behind a key would answer 401 and read as
down. The engine's `/health` is **200** today (measured here).

**The bound is 600 PROBES, not 600 seconds** (`:61-63`: `tries=600`,
`interval=1`, `probe_timeout=2`; the loop at `:158-168`). Per-probe cost,
measured here: a refused connection **5.4 ms**, a dropped packet (to an RFC
5737 TEST-NET address, so nothing on this LAN was probed) **2.010 s**. So the
same `600` is ~603 s of wall clock against a refusing loopback engine and up
to **~1806 s** against an unreachable host -- and the refusal line prints
`$((i * interval))`, i.e. "600 s", in both cases (`:170`). That line is a
reading to distrust. Past the bound the script exits **1** (`:171`).

To do what `tools/quiet_gate.py` does would need four things `wait-engine.sh`
has none of (it contains no `docker` at all; `grep -c docker` = 0, exit 1,
read on its own line): the container name (`BRAIN_ENGINE_CONTAINER`, default
`qwen38-flash`, `brain/src/brain/app.py:1439`); a `docker inspect --format`
read of `.Path`/`.Args` (`tools/quiet_gate.py:1276-1296`); a last-wins
`--port`/`--host` parser handling `--port=18300`, a dangling flag and
`0.0.0.0`/`::` (`_last_flag_value:1215-1236`, `tier_a_url_from_argv:1239-1275`);
and an **unreadable-argv exit distinct from down** (`EngineArgvUnreadable`,
`:1209`), which is the whole reason the gate's mechanism exists. The live argv
confirms the gate's reading: 43 tokens, `--host 127.0.0.1 --port 18300`
(`docker inspect`, measured here).

### 2.2 The unit's `ExecStartPre`, as systemd reports it

`systemctl --user show brain.service -p ExecStartPre`, four entries, in order
(measured here, 14:0xZ): `/bin/mkdir -p /home/ryan/.local/state/hexapod/log`;
`/bin/mkdir -p /home/ryan/.local/share/hexapod`;
`/home/ryan/Repos/Hexapod/deploy/wait-engine.sh tts`; `... wait-engine.sh
stt`. All four `ignore_errors=no`; all four `status=0`; all four at 13:54:03.
**The brief is confirmed exactly.**

`FragmentPath=/home/ryan/.config/systemd/user/brain.service`. `diff` against
`deploy/brain.service` in the live tree exits **0**, and `git diff
origin/main -- deploy/brain.service deploy/wait-engine.sh` is empty: loaded,
live-tree and `origin/main` are one file. **Nothing was owed from a past
edit** -- the absent Tier A barrier was the design and not a stale install.
(Careful reading: `systemctl --user cat` prepends a `# <path>` header line, so
its line numbers run one ahead of the tracked file's. Results 153 names that
trap; it is why the comparison above is a `diff` and not a line count.)

Failure-path properties, from `show` and not from the file (measured here):
`Restart=on-failure`; `RestartUSec=5s`; `TimeoutStartUSec=21min` (1260 s,
directive at `deploy/brain.service:414` pre-build); `TimeoutStopUSec=10s`;
`SuccessExitStatus=143`; `RuntimeDirectory=hexapod`;
`RuntimeDirectoryMode=0700`; `Type=simple`; `NRestarts=0`;
`ExecMainStartTimestamp=Thu 2026-10-22 13:54:03 UTC`.

### 2.3 The measured fault, re-derived

**The brain side.** `brain_started` at **2026-10-22T08:21:04.020Z**, from
`ledger`. The event key and the source were both censused before the filter,
per the rule: today's `source` values are `perception` 31401, `gateway`
31222, `social` 2292, `model_gateway` 794, `scheduler` 690, `memory` 495,
`predict` 264 and fourteen smaller, and **`brain` is not among them**; a
census of `json_extract(json,'$.event') LIKE '%start%'` over today returns
exactly two keys, `gateway|brain_started|2` and `perception|tick_started|2`.
All-time `brain_started` count is **179**. Both `brain_started` rows today:
08:21:04.020Z and 13:54:04.086Z.

**That same row is the primary evidence the engine was down**, and it is
better than any inference from the engine's side: its `$.engine` object reads
`"url":"http://127.0.0.1:18300/v1/models"`, `"reachable":false`,
`"error":"ConnectError: [Errno 111] Connection refused"`, `"probe_ms":3.4`,
with `agrees` NULL and `agrees_reason` *"the engine did not answer
(ConnectError: [Errno 111] Connection refused)"*. The brain recorded its own
blindness at the instant it started serving.

**The engine side**, `docker logs --timestamps qwen38-flash`: container start
**08:16:43.0375Z** (`docker events`, retained); `Application startup
complete` **08:25:39.3103Z**; first `GET /v1/models ... 200`
**08:25:54.1629Z**. There are **3** `Application startup complete` lines today
(08:25:39, 11:24:05, 13:10:31) and 38 all-time.

So, with the serve line as the engine's readiness:

| from | to | span |
|---|---|---|
| `brain_started` 08:21:04.020Z | serve line 08:25:39.310Z | **275.29 s = 4 min 35.3 s** |
| `brain_started` 08:21:04.020Z | first `/v1/models` 200 08:25:54.163Z | 290.14 s = 4 min 50.1 s |
| container start 08:16:43.038Z | serve line 08:25:39.310Z | 536.27 s = 8 min 56.3 s |
| container start 08:16:43.038Z | first 200 08:25:54.163Z | 551.13 s = 9 min 11.1 s |

The brief's "4.8 minutes" and step 1's "9 min 11 s" are both rows 2 and 4:
they measure when something first **asked**, not when the engine was **ready**.
The 14.85 s between the serve line and the first probe is nobody looking.

**How many of his turns fell in the window: zero.** `turns` in
`[08:21:04.020Z, 08:25:54Z]` returns **0 rows of any source** -- not zero of
his, zero of all. `turns.source` census for today: NULL 32, `voice` 12,
`presence` 7, `social` 4, `web` 1. His population, `source IN ('voice','web')`:
**13 today**, **4504 all-time**, first today 02:42:38.542Z, **last ever
05:44:39.129Z** -- two hours and thirty-one minutes before the power cycle.
`runs` in the same window: **0 rows of any state**, so `state='ERROR'` is 0,
against an all-time ERROR denominator of **213 of 16059 runs**. Widening to
08:16:00-09:00:00Z still returns no `runs` rows at all.

**Say it plainly: the fault is real and its realised cost on 2026-10-22 was
nothing.** The brief's "any turn of his WOULD have been a `TierUnavailable`
ERROR run" is a sound counterfactual and the exposure was zero. A fault with
no exposure in its window is still the fault; the honest figure is zero and
the reason is that he was asleep.

### 2.4 The cold-load figures the bound is derived from

| start | -> `Application startup complete` | `Model loading took ... seconds` | provenance |
|---|---|---|---|
| 08:16:43.0375Z (power cycle, cold page cache) | 08:25:39.310Z -- **536.27 s** | 465.509 s | measured here |
| 11:15:02.8339Z (gates241 `docker start`) | 11:24:05.675Z -- **542.84 s** | 472.512 s | measured here; start stamp from `journalctl --user -u gates241` |
| 13:01:38.9444Z (gates241b `docker start`) | 13:10:31.158Z -- **532.21 s** | 457.739 s | measured here; start stamp from `journalctl --user -u gates241b` |
| 2026-10-10 00:16:31.811Z (**a stop**, not a start) | 00:25:52.948Z -- 561.14 s | 456.451 s | the span is relayed from `docs/results/130-phase-a-arming.md:1914-1916`; the serve line and the load figure measured here |
| 2026-10-10 04:0xZ (start not recoverable) | 04:03:10.106Z | 478.968 s | measured here |

Spread of container-start-to-serve (n=3, the only three with a known start):
**10.63 s**; max **542.84 s**; mean 537.1 s. Spread of `Model loading took`
(n=5, the one figure comparable across all five): **22.52 s**, min 456.451 s,
max 478.968 s.

**A warm start and a cold start are not distinguishable in these figures.**
The 08:16 start followed a hard power cycle, so the engine's mmapped NVFP4
table and its 26.82 GiB PLE table were out of page cache entirely; its model
load was 465.509 s, which sits **between** the two starts taken minutes after
the same engine was stopped with its pages still resident (457.739 s and
472.512 s). On this box, over this population, the page cache does not show up
in the load figure at all.

A bound has to clear **542.84 s** measured, and **561.14 s** if a `docker stop
-t 30` is inside the window. `wait-engine.sh`'s existing 600 probes is ~603 s
of wall clock against loopback, so the margin over the worst figure available
is about **42 s**. **No single number is recommended here**; the distribution
is the record and section 4.2 decision 3 says what was chosen and why.

### 2.5 Does a brain that starts with Tier A down degrade anywhere else

One thing recovers on its own and three latch.

**Self-heals: the prefix warm.** `brain/src/brain/app.py:3781` and `:3825`,
on a 2-minute schedule. Measured in `brain.log` (counts and
pattern-restricted greps only; the file carries transcripts):
`context: prefix warm failed (tier a is not answering: ConnectError('All
connection attempts failed'...))` at 08:21:04,203, 08:23:04,355 and
08:25:04,544 -- and then **nothing until 10:06:06,957**. The engine's serve
line is 08:25:39.310Z, so the warm that fired at about 08:27 succeeded, with
no restart and no intervention. The brief's "the warm loop ... included" does
not hold: the HTTP path rebuilds per request and the loop retries.

**Latches, all three one-shot at process start:**

1. **The stable-prefix alignment.** `_align()` is called once, at
   `brain/src/brain/app.py:2395`; its failure path (`:4405-4412`) logs a
   warning and returns, leaving `self.aligned` None. Measured:
   `context: aligning the stable prefix` at **08:21:03,137**, then
   `context: Tier A /tokenize is unreachable ([Errno 111] Connection refused);
   serving the unaligned prefix` at **08:21:03,157** -- twenty milliseconds
   later -- and then **no `prefix aligned` and no `prefix REaligned` line
   anywhere between 08:11:07,587 and 13:54:03,899**. Full stamp census of the
   three alignment phrases over today: `aligning the stable prefix` twice
   (08:21:03,137 and 13:54:03,604), `prefix aligned` once (13:54:03,899),
   `prefix REaligned` twice (08:11:07,587 and 13:54:06,741), `prefix alignment
   disabled` never. **The brain served an unaligned prefix for 5 h 33 m**,
   from 08:21:03 to the 13:54:03 restart. Section 5 holds this one.
2. **The `models.lock`-against-engine comparison on the start row.**
   `start_rows` probes once (`app.py:796-797`) and the verdict is written into
   the one `brain_started` row; for that boot `agrees` is NULL.
3. **Engine boot verification.** One task, created once at `app.py:3267`
   (`_verify_engine_boot`, `:5693`). Its ledger rows today:
   `08:21:05.779Z | unavailable | ValueError: boot identity unavailable |
   lock_agrees NULL | block_agrees NULL` against
   `13:54:05.325Z | verified | lock_agrees 1 | block_agrees 1`. The matching
   log line, `engine verification: engine boot verification unavailable`,
   appears exactly once today, at 08:21:05,779.

Nothing in `mind/` touches Tier A at startup: one comment,
`mind/src/mind/vitals.py:64`. The "inner life" half of the brief's sentence
finds no startup-time Tier A dependency.

### 2.6 `Restart=on-failure` past a barrier's bound

**It restarts, and nothing stops it.** Two measured precedents on this box,
from `journalctl --user -u brain.service`:

* **The exit-code path, 2026-09-25.** `08:17:35 brain.service: Control
  process exited, code=exited, status=1/FAILURE` -> `Failed with result
  'exit-code'` -> `Failed to start brain.service` -> `08:17:40 Scheduled
  restart job, restart counter is at 1` -> `08:18:11 Started`. A *control
  process* exiting 1 is an `ExecStartPre`, so **a barrier's refusal is a unit
  failure and `Restart=on-failure` brings it back after `RestartSec=5s`**, the
  2026-09-25 task 108 rule confirmed on this unit's own journal. The script's
  exit-1 path is exercised in production: **3** `wait-engine: tts did not
  answer` lines across `brain.log*` (twelve generations, `zgrep` on a narrow
  pattern; the live file holds none, which is why a single-file grep would
  have read zero).
* **The timeout path, 2026-10-08.** `02:17:13 Failed with result 'timeout'`
  -> restart counter 1 -> `02:38:19 Failed with result 'timeout'` -> restart
  counter 2 -> `02:43:23 Failed with result 'signal'`. The period is **21 min
  06 s** = `TimeoutStartSec` 1260 s + `RestartSec` 5 s. It was ended by an
  operator's signal, not by systemd.

**The start limiter cannot end it.** Loaded values (measured here):
`StartLimitBurst=5`, `StartLimitIntervalUSec=**10s**`, `RestartUSec=5s`. One
failed attempt costs the barrier's bound (~603 s loopback) or
`TimeoutStartSec`, both two orders of magnitude larger than the 10 s window,
so five attempts can never fall inside one interval and the unit retries
**indefinitely**, at roughly one attempt every bound-plus-five-seconds. The
2026-10-08 pair is that loop, observed twice before a human stopped it.

**And the clock budget breaks with a third barrier.** `TimeoutStartSec=1260`
was documented as 600 + 600 + 60 (`deploy/brain.service:406-413` pre-build).
Three 600-probe barriers make the nominal 1860, so a three-barrier unit left
at 1260 would die on the *start timeout* before the third barrier ever reached
its own bound -- which is the 2026-10-08 failure mode already happening on
two. It is not hypothetical slack either: on the 2026-10-22 boot the TTS
barrier cleared on **probe 257** (`wait-engine: tts healthy at
http://HOST:8013/health (probe 257)`, the speech host by role, measured here),
so ~260 s of the 1260 was already spent before a Tier A barrier would have
begun. Section 4.2 decision 3 is what was done about it.

## 2.7 The barrier's own clock: SEVEN cycles, every one 603.6 s

**The amendment's own figures are wrong, and that is the first finding.** The
`AMENDMENT 2026-10-23 21:48Z` says *"the barrier cycled at 600 s once and
1202 s twice from one script"*, carrying forward section 8.3's table. There
were **eight start attempts and seven barrier exhaustions**, and every one of
the seven took **603.6 s**. Nothing cycled for 1202 s.

Measured here on gx10-1, 2026-10-23 23:36Z, worktree `/home/ryan/b243clock/wt`
at `origin/main` `8335b114`, tree `482f092c`:

```
journalctl --user -u brain.service --since "2026-10-23 03:45:00" \
  --until "2026-10-23 05:15:00" -o short-iso-precise --no-pager
```

| attempt | Starting | Failed / Started | seconds | gap before |
|---|---|---|---|---|
| 1 | 03:52:19.086 | 04:02:22.642 | **603.556** | -- |
| 2 | 04:02:27.788 | 04:12:31.473 | **603.685** | 5.146 |
| 3 | 04:12:36.534 | 04:22:40.202 | **603.668** | 5.061 |
| 4 | 04:22:45.288 | 04:32:48.889 | **603.601** | 5.086 |
| 5 | 04:32:54.036 | 04:42:57.631 | **603.595** | 5.147 |
| 6 | 04:43:02.780 | 04:53:06.364 | **603.584** | 5.149 |
| 7 | 04:53:11.538 | 05:03:15.214 | **603.676** | 5.174 |
| 8 (cleared) | 05:03:20.282 | 05:10:08.865 | **408.584** | 5.068 |

The arithmetic is computed here from those stamps (`python3`, same session).
The gaps are `RestartSec=5s` (`deploy/brain.service:530`, read here at
`origin/main`) plus systemd's own scheduling, and `NRestarts=7` is the seven
restarts that produced attempts 2 through 8.

**And the corroborating record, which section 8.3 did not have: the barrier's
own seven refusal lines.** `ExecStartPre` inherits the unit's
`StandardError=append:...brain.log` (`deploy/brain.service:539-540`), so they
are in the brain's log and not in the journal. Measured here:

```
grep -n "wait-engine:" /home/ryan/.local/state/hexapod/log/brain.log
```

**22 lines, of which 7 are refusals and all 7 read `in 600 s (600 probes,
-m 2)`**, at `brain.log:5870-5876`; the clear is `brain.log:5877`,
`wait-engine: tier-a healthy at http://127.0.0.1:18300/health (probe 407)`,
with `tts` and `stt` on probe 1 at `:5878-5879`. Seven refusals in the log and
seven 603.6 s attempts in the journal is a **1:1 match with a denominator** --
the three cycles section 8.3 could measure were 3 of 7, and the four it
declined to assume about look exactly like the three.

## 2.8 So what were the "600 s" and the "1202 s"

Both questions the amendment asks are answered, and neither answer is a sleep
that overran or a probe that hung past its timeout.

**THE 1202 s WAS A SECOND INVOCATION** -- the third of the amendment's three
hypotheses. Section 8.3's cycle 2 is `04:02:40 -> 04:22:42`, which brackets
journal attempts **2 and 3** (04:02:27.788 -> 04:12:31.473 and
04:12:36.534 -> 04:22:40.202); its cycle 3 is `04:22:57 -> 04:42:59`, which
brackets attempts **4 and 5**. `2 x 603.6 + 5.1 = 1212.3`, and the relayed
end-stamps are 2 s early and the start-stamps 12-20 s late, which is the
residue. **The relayed stamp set was missing the intermediate `Failed` and
`Scheduled restart` rows, so two consecutive barrier runs were read as one**,
and section 8.3's refutation of the `600 x ~2 s` arithmetic was right for the
right reason: there was no 1202 s cycle to explain.

**THE 586 s ALSO RESOLVES, and it resolves the way section 8.3 predicted it
would have to.** That section flagged 586 s as *"below the floor the stated
mechanism allows"* and said *"it needs re-deriving before anyone reasons from
the 586 s"*. Re-derived here: attempt 1 ran 03:52:19.086 -> 04:02:22.642 =
**603.556 s**. The relayed start stamp of `03:52:39` was **20 s late**. The
floor argument was sound and the figure that violated it was the artefact.

**Consequence for 8.5's reconnect reading:** the brain's absence was
03:52:19.086 -> 05:10:08.865 = **4,669.8 s (77.8 min)**, not the 77.5 min
computed from the late stamp. The reconnect finding itself is untouched.

**AND THE 603.6 s IS EXACTLY WHAT THE LOOP PREDICTS, which is how we know the
sleeps did not overrun.** One iteration is `curl` plus `sleep 1`. The clear on
attempt 8 took 408.584 s over 407 probes with 406 sleeps, so the probe cost is
`(408.584 - 406) / 407` = **6.3 ms** -- the 4 ms loopback refusal plus a
fork/exec of `curl`. Carried to 600 probes: `599 sleeps + 600 x 0.0063` =
602.8 s, plus the script's own startup, against 603.6 s measured. The owner's
STEP 0 figure of *"about 603 s on a refusal"* (brief 243, 2026-10-22 14:15Z) is
**confirmed live to within a second**, by seven independent instances.

**THE DEFECT, CONFIRMED AT ITS LINE AND ITS MAGNITUDE STATED HONESTLY.**
`deploy/wait-engine.sh:170` at `origin/main` `8335b114` (tree `482f092c`, read
here; the amendment's citation of tree `7c39eba1:170` is correct and the line
had not moved) is

```bash
echo "wait-engine: $engine did not answer $url in $((i * interval)) s ($i probes, -m ${probe_timeout}); refusing to start ..." >&2
```

Seven lines printed **600 s** where the clock gives **603.6 s**: an
under-report of 3.6 s, **0.6%**. That is the whole realised error, and it is
small because the subject was a *loopback* refusal. The reason to fix it is
the other arm: `tts` and `stt` point at `192.168.88.3` (`brain.log:5878-5879`,
measured here), and a dropped SYN there makes every probe cost its full
`--max-time 2`, so the same line would print **600 s** against a true
**~1806 s** -- a factor of three, in the direction that reads as reassuring.
**`i * interval` is the sum of the sleeps; it is a lower bound that is typeset
as a measurement.**

## 2.9 The fix: the clock, and the probe's ceiling

`deploy/wait-engine.sh`, this commit. Two changes and one repair of my own.

**1. ONE STAMP, TAKEN AT ENTRY.** `started_epoch="$(date -u +%s)"` sits above
the argument parser, before any file is read, and `elapsed_s ()` is
`now - started_epoch`. Epoch seconds and a subtraction, never
`date -d "$STAMP +1 minute"`, which parses `+1` as a zone. Both output lines
now carry it:

* refusal: `did not answer <url> in <N> s elapsed (<i> probes at <interval> s,
  --max-time <t>)` -- the clock first, **the count beside it** as the amendment
  asks, and the two never multiplied together again.
* success: `healthy at <url> (probe <i>, <N> s elapsed)`. This is the figure
  the live arm wanted and did not have: `brain.log:5877` recorded *probe 407*
  and not the *408.6 s* the brain was absent for.

**2. THE PROBE'S CEILING, AND A CORRECTION TO THE BRIEFING I WAS GIVEN.** My
instructions said *"No probe has an explicit ceiling"*. **That is false.**
`wait-engine.sh:160` at `origin/main` already read
`curl -sf -m "$probe_timeout" "$url"`, and `-m` **is** `--max-time`: the
ceiling has been there since task 19 Part A.1 and the refusal line has been
printing it (`-m 2`) all along. The amendment's own wording -- *"give every
probe an explicit ceiling (`curl --max-time`)"* -- is satisfied in substance
before this commit. What this commit does is (a) spell it `--max-time` in the
brief's own words so deleting it is a visible edit, and (b) **pin it**, by a
test that reads what the probe was *called with*. An unpinned correct property
is a gap; it was unpinned. **No connect timeout was added**: the brief does not
ask for one, `--max-time` bounds the whole operation including name resolution
on this box (`curl --version` reports **AsynchDNS**, curl 8.5.0, measured
here), and the two addresses the barrier dials are literal IPs.

**3. A FAULT OF MINE, CAUGHT BY ITS OWN NEW TEST.** `usage ()` is
`sed -n '2,30p' "${BASH_SOURCE[0]}"` -- the help text **is** the first 29 lines
of the file. I wrote the new explanatory paragraph into the header, which
pushed the `Exit status:` block out of that range, and `--help` began
truncating mid-sentence. The paragraph now sits below the `====` banner, and
`test_the_help_text_survived_the_header_edit` pins the coupling, which nothing
did before.

**What was deliberately NOT changed.** `tries=600` / `interval=1` stand: the
owner's STEP 0 decision kept *"the 600-PROBE bound unchanged with its
loopback-against-LAN asymmetry written down"*, and the amendment asks for a
clock and a ceiling, not a new bound. A wall-clock deadline on the loop is now
*cheap* to add (the stamp exists) and is **recorded here as a candidate, not
taken**: it would convert the bound from 600 probes into N seconds, which is a
contract change and the owner's call.

## 2.10 Does the bound fit a real cold engine

**It fits, with 8.8% of margin, and the margin is the finding.**

The barrier's bound is **603.6 s** of wall time on a loopback refusal (2.8,
seven instances). Cold loads of `qwen38-flash`, every one to the engine's own
serve line:

| when | start -> serve line | seconds | provenance |
|---|---|---|---|
| 2026-10-22 (x3) | -- | 536.27, 542.84, 532.21 | **relayed** (brief 243 STEP 0) |
| 2026-10-23 05:00:53.320 -> 05:10:08.038 | | **554.7** | **relayed** (results 243 8.2, from `gates251c.log:32`) |
| 2026-10-23 23:22:32.528 -> 23:30:59.742 | | **507.2** | **measured here** |

Tonight's figure, measured here at 23:44Z:

```
docker inspect -f '{{.State.Running}} {{.State.StartedAt}} {{.RestartCount}}' qwen38-flash
  -> true 2026-10-23T23:22:32.528095489Z 0
grep -n "TierA 200 after" /home/ryan/bench-archive/251/fgguard251.log
  -> :32  TierA 200 after ~516s; last serve line 2026-10-23T23:30:59.741743116Z; this start 2026-10-23T23:22:32.528095489Z
```

`23:30:59.742 - 23:22:32.528` = **507.214 s** in which the container existed
and the robot could not use it. **That 507 s is outage the robot really
suffered, not an overcount** -- `tools/window_receipt.sh:375-380` records this
exact error in the other direction (*"taking the `docker start` as the end
reported 15 minutes on 2026-10-15 where the robot-facing figure was 26.7"*) and
`:658-659` sets `COST_END="$SERVE_LINE_TS"` for that reason. The composition is
*weight load with all five gates already green*, so it is the fastest end of
the distribution, not an error in anyone's figures.

**So: 603.6 s of bound against a worst measured load of 554.7 s = 48.9 s of
margin, 8.8%.** A load 9% slower than the slowest ever measured here costs one
extra restart cycle -- which is **not** a failure (`Restart=on-failure` brings
the unit back, and attempt 8 above is that mechanism working) but is **+609 s
of brain absence**, and the brain would print `600 s` about it. With the clock
in place it will print the truth. **The bound is adequate and thin**; widening
it is `tries`, and it is the owner's call, not this commit's.

## 2.11 THREE INSTRUMENTS NOW ANSWER "IS THE ENGINE UP", AND ONLY TWO ASK IT

Worth naming together, because the same receipt chain holds all three (read
here at `origin/main` `8335b114`, tree `482f092c`):

1. **`tools/four_gates.sh:932`** -- `docker inspect -f '{{.State.Running}}
   {{.State.StartedAt}} {{.State.FinishedAt}}'` on the name mapped at `:903`.
   **Container state. It does not ask the engine anything and it does not
   wait.** It is corroboration by its own comment (`:930`), and `:949` says of
   the script *"This script contains no docker line and never stops
   anything"*, which is true of **stopping and starting**: `command -v docker`
   at `:891` and the `inspect` at `:932` are read-only.
2. **`tools/window_receipt.sh:373-382`** -- polls, then ends the window only on
   a serve line **NEWER than this start**, with an absent one meaning ABSENT
   and never zero. **Asks the engine's own log, and waits.** The worked example
   of the right discriminator.
3. **`deploy/wait-engine.sh`** (this commit) -- `GET /health` at the address
   the brain itself dials. **Asks the engine's HTTP listener, and waits.**

**The third one is in the right family, and the live arm proves it rather than
asserting it.** `/health` on this engine answers 200 only once the model
serves, and on 2026-10-23 the serve line was **05:10:08.038** while the
`tier-a` barrier returned **05:10:08** status=0 (results 243 8.2, relayed from
`systemctl --user show`): the two agree to the second. The barrier reads
neither container state nor a port opening nor a process's existence.

**And the same defect, in a second file, out of this span.**
`tools/window_receipt.sh:373` prints `~$((i*6))s` -- a poll count times a 6 s
interval, a **grid and not a clock**, exactly `wait-engine.sh:170`'s family.
Tonight it printed `~516s` where the true span was 513.4 s (relayed, measured
by another agent on this box and verified by the planning session). **Not
changed here**: it is outside this span and inside another box's live receipt
path tonight. It is a candidate for the same repair -- a start stamp and a
subtraction -- and this is the record of it.

## 2.12 The tests, and the five arms that RED against the unfixed script

`tests/deploy/test_unit_barriers.py`, new section at the end: **8 arms**.

**None of them can start a real engine or a real wait.** Each puts a `curl` of
its own first on `$PATH` that appends its argv to a log and exits from the
environment; the barrier is pointed at `192.0.2.42` (RFC 5737 TEST-NET-1,
unroutable) through `BRAIN_TIER_A_HEALTH_URL`; `BRAIN_ENV_FILE` is a path under
`tmp_path` so `~/.config/hexapod/brain.env` is never opened; and the script is
driven **bare** -- `subprocess.run([script, ...])`, never a pipeline whose exit
would be the last command's. The pins are on **what the probe was called
with**, read out of the stub's recording, not on a grep of the script: a
ceiling present in the source but not passed to the process cannot satisfy
them.

**THE MUTANT WAS SEEN TO FAIL FIRST.** The eight arms were run against the
UNFIXED script before the fix was trusted. Method, in the worktree:
`git diff deploy/wait-engine.sh` saved to the agent scratch dir,
`git checkout HEAD -- deploy/wait-engine.sh`, run, `git apply` the patch back,
and the restore asserted **byte-identical by sha256**
(`f36018691c659a7f0f53b6343c829c0bf6dfb8e137c0a11252823b6243a58371` before and
after).

| arm | unfixed | what it would have let through |
|---|---|---|
| `test_the_refusal_reports_the_clock_and_not_the_sum_of_its_sleeps` | **RED** | counter 3 vs clock ~6.5 s: the stub blocks 1.5 s, longer than `--interval 1` |
| `test_the_elapsed_figure_is_the_clock_when_the_counter_says_zero` | **RED** | `--interval 0` makes `i*interval` **0**; the pre-fix line read "in 0 s" after waiting 2.1 s |
| `test_the_success_line_reports_the_clock_too` | **RED** | the cleared barrier printed a probe number and no seconds |
| `test_every_probe_carries_an_explicit_max_time_ceiling` | **RED** | the ceiling, over 4 of 4 probes, in the brief's own spelling |
| `test_the_ceiling_is_the_probe_timeout_and_not_a_literal` | **RED** | `--probe-timeout 7` reaching the probe as `--max-time 7` |
| `test_the_barrier_in_these_arms_never_reaches_a_real_engine` | green | THE CONTROL: 3 tries -> 3 recorded stub calls, with its denominator |
| `test_the_timeout_path_still_exits_nonzero_and_names_its_subject` | green | the contract pin: `exit 1`, empty stdout, url + "refusing to start" in stderr |
| `test_the_help_text_survived_the_header_edit` | green | pins `usage ()`'s `sed -n '2,30p'` coupling -- which my own first draft broke |

**The three green arms pin nothing new and are declared as such.** Two are the
control and the pre-existing contract; the third pins a coupling that was
unpinned and that I had already broken once in this commit.

**WHY NO `gate_now` HERE, stated because the rule says to reach for it.**
`tools/pytest_clock_shift` moves Python's calendar clock and **not**
`time.monotonic` (`tools/pytest_clock_shift.py:89-90`, read here). These arms
compare a **duration** the script computed from bash's `date -u +%s` against a
**duration** measured with `time.monotonic`; a constant offset cancels out of
both, so there is no two-clock-domain crossing to cure. `gate_now()` is for a
fixture that builds a **stamp** a shell tool will read, which none of these do.
The elapsed assertions are two-sided -- at least the blocking time, so the
counter cannot satisfy them, and at most the measured wall plus one second, so
a raw epoch second or the stamp itself cannot satisfy them either.

## 2.13 The publish shape, prepared and NOT performed

**`deploy/wait-engine.sh` is a unit script, so this is a publish**, and the
restart is not taken here.

* **`make units-install`: APPLIES, and it is a NO-OP for this commit.** On
  gx10-1 the installed units are *copies*: `make units-install` creates the log
  directory and copies `deploy/*.service` into `UNIT_DIR` with the repo path
  rewritten (pinned by `tests/deploy/test_unit_barriers.py`). gx10-2's units are
  symlinks into `deploy/gx10-2/` whose header forbids the target; **that is not
  gx10-1's case**. But `brain.service` itself is **unchanged** by this commit
  (`git diff --name-only` has no `deploy/brain.service`), and the installed unit
  invokes the script by absolute path from the live tree
  (`ExecStartPre=/home/ryan/Repos/Hexapod/deploy/wait-engine.sh tier-a`, read
  here from `systemctl --user show -p ExecStartPre brain.service` at 23:35Z).
  **So the publish is the `git pull` in the live tree, and `make units-install`
  is a no-op that should still be run and recorded.**
* **The unit file and `systemctl --user show` AGREE, checked because a
  disagreement would have been a finding.** Five `ExecStartPre`, three naming
  `wait-engine.sh` in the order tier-a, tts, stt, `TimeoutStartUSec=31min`
  (= `TimeoutStartSec=1860`, `deploy/brain.service:527`), `Restart=on-failure`,
  `StartLimitIntervalUSec=10s`, `StartLimitBurst=5`. Measured here, 23:35Z,
  one call. The loaded unit's five entries all carry
  `start_time=[Fri 2026-10-23 20:49:49 UTC]`.
* **The span, the commit and what goes live.** Built on `origin/main`
  `8335b114`, tree **`482f092c`** (verified before anything ran); the code
  commit is **`3a2babed`**, tree **`824609b3`**, and this results commit
  follows it. `git diff --name-only 482f092c..<this tree>` names exactly
  **three** paths: `deploy/wait-engine.sh` (the only one that goes live),
  `tests/deploy/test_unit_barriers.py` and this file.
* **`origin/main` MOVED while this was being built, and it is said here rather
  than discovered at the push.** It was `8335b114` / tree `482f092c` at the
  fetch and is `8cf79de9` / tree `ae57c39e` by 2026-10-24 00:0xZ -- three
  commits from the other box (240 b, 262, results 251 section 17). A worktree
  shares its refs with `/home/ryan/Repos/Hexapod`, which is how it arrived
  mid-build. `git diff --name-only 8335b114 8cf79de9` touches **none** of this
  branch's three paths, so the rebase is clean; every `origin/main` citation in
  2.7 to 2.13 was read at `8335b114`, tree `482f092c`, and says so.
* **No restart, no outage, no receipt was taken by this build.** Tier A had
  just come back up (`StartedAt` 23:22:32.528Z, `RestartCount` 0, measured
  here) and another box was mid-receipt.

## 2.14 What this does not verify

* **THE NEW CEILING HAS NEVER BEEN EXERCISED BY A REAL SLOW ENGINE. Only by a
  stub.** Every figure in 2.12 comes from a `curl` the test wrote, blocking for
  a time the test chose, with `tries` between 3 and 9. The fixed script has not
  run inside `ExecStartPre`, has not waited on the real engine, and has not
  printed a single line into `brain.log`. The 603.6 s and 408.6 s of 2.7 were
  produced by the **unfixed** script; the fixed one's own refusal line is
  unobserved outside pytest. Section 8's own lesson applies to this commit:
  *a fix whose verification needs an expensive occasion can sit correct and
  unverified for days, and its record will read as proven by tests the whole
  time.*
* **The live arm this owes** is the same shape 243's barrier already owed: a
  cold or absent Tier A with an ordered brain restart, read for a refusal line
  whose elapsed figure matches `journalctl`'s per-exec span to within a second,
  and a clear line whose elapsed matches the brain's absence. It is discharged
  by the next occasion of that condition, for any reason.
* **The 8.8% margin of 2.10 is not a measurement of the worst case**, only of
  the worst case *measured here*. Five cold loads is the whole population
  (3 relayed, 1 relayed, 1 measured here) and none of them was on a box under
  load or after an NVMe eviction, which CLAUDE.md records as a thing that
  happens to this engine's PLE table.
* **The LAN asymmetry is reasoned, not measured.** The *"~1806 s against a
  printed 600 s"* of 2.8 is arithmetic from `tries`, `interval` and
  `--max-time`; no run with dropped packets to `192.168.88.3` was taken, and
  taking one would mean breaking the speech path.
* **Nothing here measures `tools/window_receipt.sh:373`.** Its 513.4 s is
  relayed; this section did not re-derive it and did not touch the file.
* **No `personality.md` row moved and none should.** This is a reporting fix in
  a deploy script the architecture of record does not describe, exactly as
  section 8.6 says of the defect it found.

## 3. What did not reproduce

The most valuable part of a step 0. Five of these correct brief 243, two
correct the orchestrating session's own prompt to the step-0 agent, and one is
a record elsewhere in the tree.

1. **"`wait-engine.sh tier-a` needs to be written"** (brief step 1). The
   target exists (`:71`, `:135-136`) and resolved `http://127.0.0.1:18300/health`
   before any of this work. Step 1 touched two files and not that one.
2. **"the engine answered `/v1/models` 200 only at 08:25:54Z"** (brief, The
   fault, measured). 08:25:54.163Z is the first **request**. The engine was
   ready at 08:25:39.310Z, 14.85 s earlier. The gap is **4 min 35.3 s**, and
   "4.8 minutes" measures the probe's lateness, not the engine's.
3. **"the 2026-10-22 load took 9 min 11 s from container start to 200"**
   (brief step 1). Container start to serve line is **536.27 s = 8 min
   56.3 s**. 9 min 11.1 s is container start to the first probe.
4. **"a bound ... derived from ... the 2026-10-10 boots in results 153"**
   (brief step 1). `docs/results/153-logs-and-silent-declines.md` holds **no
   boot figures**. It cites one number -- 9 min 21 s, at its line 947 -- to
   `docs/results/130-phase-a-arming.md`, and that number is a **stop**-to-serve
   span including a 20.3 s test arm and a `docker stop -t 30`, not a cold load.
   The real 2026-10-10 figures had to be taken from the engine's own log
   (section 2.4, rows 4 and 5).
5. **"the warm loop and the inner life included"** (brief step 0). The warm
   loop **recovered unaided** at about 08:27 and needed nothing. The thing
   that stayed broken for 5 h 33 m is the prefix **alignment**, which the
   brief does not name, and `mind/` has no startup Tier A dependency at all.
6. **"eight of his turns into a dead engine"** on 2026-10-13 07:04-07:48Z
   (brief, The fault, measured). Measured in that window: **7** `runs` rows
   with `state='ERROR'` (and 7 `PENDING`), and **3** turns with `source IN
   ('voice','web')`. Neither figure is eight, and the two are different
   populations -- ERROR *runs* are not *his turns*.
7. **"any turn of his WOULD have been a `TierUnavailable` ERROR run"**
   (brief). Sound as a counterfactual; the realised count is **0 turns of any
   source and 0 `runs` rows of any state** in the window, against 4504 of his
   turns all-time and 213 ERROR runs all-time.
8. **"4 `Application startup complete` lines as of 13:53Z"** (the
   orchestrating session's prompt to `read243`). There are **3** today and 38
   all-time.
9. **`origin/main:docs/CURRENT.md`** says the live tree on gx10-1 is
   `7d603663`; it is `450228fb`. That line is stamped 08:3xZ and the file's own
   rule is that a stale stamp loses to the handoff, so this is a note and not a
   fault -- but step 3's reader must not take that hash.

One premise this read could **not** settle: the barrier's wall bound end to
end. Per-probe costs were measured (5.4 ms refused, 2.010 s dropped) and the
arithmetic follows from them, but `wait-engine.sh` was not driven to its 600th
probe, which would have been a 10-to-30-minute foreground run and is a step-1
test rather than a step-0 read. The measurement that would settle it is a
`--tries 5 --probe-timeout 2` run against a black-holed address with the
elapsed time read either side; it is cheap and nobody has taken it.

## 4. Steps 1 and 2: the barrier and its pins

Builder-measured throughout except where marked re-derived. Worktree
`/dev/shm/hexapod-243-build`, `HEAD 1a77f35d`, `TREE d99a985e`, clean, one
commit on `cf29be92`.

### 4.1 What changed

Two files: `deploy/brain.service` and `tests/deploy/test_unit_barriers.py`,
`+401 -14`. **`deploy/wait-engine.sh` is untouched** (re-derived here: `git
diff --name-only cf29be92..HEAD` lists exactly those two paths). No code under
`brain/`, `perception/`, `mind/` or `body/` moved.

The unit now carries five `ExecStartPre` entries, of which three call the
waiter (re-derived here from the worktree file, `grep -nE '^ExecStartPre='`):
the two `mkdir`s at `:344` and `:349`, then `wait-engine.sh tier-a` at
`:364`, `tts` at `:372`, `stt` at `:382`. `TimeoutStartSec=1860` at `:527`.
`systemd-analyze --user verify deploy/brain.service` exits **0** (re-derived
here, read on its own line).

**Order: Tier A first, then tts, then stt.** The justification recorded at the
site is explicit that this is **not** about wall time -- the engines come
ready roughly together, so whichever barrier runs first absorbs the wait and
the rest clear on their first probe -- but about **which engine a refusal
names**. Tier A is the root of the chain, so when the chain is down the first
barrier to refuse is the one naming the cause rather than a symptom. It is
also the same chain order the two speech barriers were already kept in.

**`TimeoutStartSec` 1260 -> 1860**, keeping the unit's existing convention of
600 nominal per barrier plus 60 s of slack. The builder **did not rewrite the
comment at `:63`**, and that restraint is worth recording: that line is a
*historical* record of task 09 Part B's 660 -> 1260 decision, not a live
directive. It gained a forward pointer -- "(243 made it THREE barriers and
1860; the number and its arithmetic live with the directive, at
TimeoutStartSec below)" -- and the derivation went **with the directive**
instead. A historical line and a live directive are different objects, and
editing the first as though it were the second is how a record turns into a
log; this project has already filed that fault once
(`prose-about-deployment-is-not-an-instrument`).

### 4.2 The six decisions, as decisions

Owned by the orchestrating session, recorded here with their reasons. None of
these is an open question.

1. **The env route, not the engine's argv.** The barrier resolves Tier A
   through `BRAIN_TIER_A_URL`, the key the brain itself dials, so it barriers
   on **what the brain will actually reach**. That is the invariant section
   2.5 of `personality.md` states: a turn is answered, never dropped into an
   engine that is not there. Reading the container's argv would be right about
   what the engine is *serving*, and the two answers differ only when
   `brain.env` is stale -- in which case the brain is misconfigured whichever
   address the barrier probes, and a barrier that passed would be the worse
   outcome. The argv route would also cost a container name, an argv parser,
   and a third exit status for unresolvable-versus-down, in a script that has
   no notion of any of them. The brief's "never a literal" still holds: the
   `:8000` fallback is reachable only with the key unset, and the ExecStartPre
   line names no address.
2. **`/health`, not a completion -- recorded as an explicit DEPARTURE from
   brief 243 step 1**, which asked for *"a real completion with room to
   answer, not the route alone"*. On this engine the `/health` 200 and the
   serve line are the same readiness (section 2.4, n=3), so it is not "the
   route alone" in the way `/v1/models` would be. **What was traded away,
   stated**: a completion would additionally catch a model that is loaded,
   serving `/health`, and unable to **generate**. It would need a POST with a
   body, the served id `qwen3.8-flash-next`,
   `chat_template_kwargs.enable_thinking: False`, and a `max_tokens` large
   enough not to read as broken on a thinking model -- none of which fits a
   three-knob curl script. If that failure is ever actually seen, the unit
   names the line to change.
3. **`TimeoutStartSec` to 1860**, three nominal barriers plus 60 s. The unit
   now says in terms that 600 per barrier is a **nominal convention and not a
   worst case**: three barriers against three unreachable hosts would be
   ~5400 s and would still be running when this clock fires, and a chain that
   far gone should refuse to start rather than wait ninety minutes. What 1860
   *is* sized for is the measured cold load, 532-543 s over n=3 with a
   `docker stop -t 30` adding up to 30 s inside a receipt window.
4. **The probe bound unchanged at 600**, with the asymmetry written down
   rather than designed around: 600 probes is ~603 s against a refusing
   loopback Tier A and up to ~1806 s against a dropped packet on the LAN arm,
   and the refusal line prints "600 s" either way. 600 is the shape task 09
   Part B tested, and `TimeoutStartSec` is the real ceiling.
5. **The `_align()` latch is out of scope and filed separately.** The barrier
   removes the boot race; it does not touch the latch. Section 5.
6. **The `curl -sf` reads-401-as-down exposure is out of scope and noted at
   the site.** The TTS and STT barriers already carry it identically, nothing
   in this chain is keyed today, and a change here would be a change to all
   three.

### 4.3 The tests, and three deliberate reds

**Green:** `142 passed, 0 skipped`, pytest exit 0, at `HEAD 1a77f35d` /
`TREE d99a985e` (builder-measured; not re-taken here, because step 0's pytest
clause stands). The skip set is **empty** and `-rs` printed no skip section,
so the count travels as passed-plus-skipped with the set named, per the rule.
The population is the four test modules that **read the unit file**, found by
`git ls-files 'tests/**' | xargs grep -l 'brain\.service'` and then filtered
to readers: `tests/deploy/test_unit_barriers.py`,
`tests/deploy/test_perception_unit.py`, `tests/rules/test_body_gaze_relay.py`,
`tests/rules/test_brain_shutdown.py`.

The new pins are two, and they are the two a future edit can break
independently. `test_the_three_barriers_are_in_chain_order_and_the_timeout_pays_for_them`
asserts the order `['tier-a','tts','stt']`, that every target is one the
script's `case` actually knows, and that `TimeoutStartSec` equals
`len(barriers) * nominal + 60` -- where `nominal` is **read out of
`wait-engine.sh`'s own `tries=` default**, never retyped, so the unit's
arithmetic cannot drift from the barrier's. It also asserts the derivation is
written down beside the number. The second group drives Tier A's URL
resolution through `--print-url` against fixture env files in `tmp_path`
(never the real mode-600 file), covering all three levels of the first-hit-wins
order, a `derive_health` path/query/fragment table, an empty assignment
falling back rather than probing nothing, the environment beating the file,
and a scheme-less value **refused with exit 2 and empty stdout**.

That last one is where the brief's step-2 arm was reframed, and the file says
so. Brief 243 asked for *"the barrier's port resolution driven against a fake
`docker inspect` with the port in `.Args`, a wrong-port 000 refused as
unresolvable rather than read as dead"*. Decision 1 made the fake `docker
inspect` the wrong test -- there is no `docker` call in the path under test
and a fake one would pin a mechanism deliberately absent -- so the
"unresolvable, not dead" half is pinned in the env idiom instead: a malformed
`BRAIN_TIER_A_URL` exits **2**, prints nothing on stdout, and says "no
scheme" on stderr. The empty-stdout half is the load-bearing one, because
`url="$(derive_health ...)" || exit 2` leaves `url` empty on the failure path,
and a barrier that went on to probe an empty URL would be a refusal wearing a
measurement's clothes.

**The three deliberate reds** (builder-measured). Each was mutated, run,
reverted with `git checkout --`, and the committed file's sha256 re-matched
afterwards:

| # | mutation | result |
|---|---|---|
| A | the `tier-a` `ExecStartPre` removed | `AssertionError: ['tts','stt'] == ['tier-a','tts','stt']`, exit 1 -- and the pre-existing pin fired too, `assert 2 == 3` |
| B | `TimeoutStartSec` 1860 -> 1260, barriers intact | `3 barriers x 600 + 60 slack, but the unit says TimeoutStartSec=['1260']`, exit 1 |
| C | a fourth barrier added, timeout untouched | fails on the **order** assertion, exit 1 |

**Red C's honest limit, as the builder stated it and not softened.** C fires
on the order assertion, not the arithmetic one. So "adds a fourth barrier
without touching the timeout" does fail -- but it fails *via order*, which
means C alone is not evidence that the arithmetic assertion can fire. **Red B
is what proves that**, and without B that half of the pin would have been a
green-first arm: an assertion passing under its own live subject, which this
project has three instances of in one night already
(`a-green-that-means-nothing`). The reds are run precisely so that this
distinction is visible instead of assumed.

### 4.4 A step-0 miss, caught by an existing pin

`test_the_brain_barriers_call_the_env_driven_waiter` asserted `len(barriers)
== 2` and named `tts` then `stt` by index. **Step 0 did not find it.** The
step-0 read looked at `tests/deploy/test_unit_barriers.py` only for whether a
tracked-unit pin existed, saw that it did, and did not read what it asserted
-- so the step-0 report named no test that the build would have to update.
The pin went red on the build and was updated to three-in-order, keeping its
own absolute-prefix half that the new pin does not carry.

Recorded as a miss rather than passed over, because it is also the system
working: **a pin that fires on the change it was written for is the outcome
the pin is for.** The fault on the reading side is the familiar one -- a
search of the places a contract lives that returns a true result with no
signal about its own coverage (`enumerate-the-class-not-the-shape`). Step 0
established that a pin existed; it did not enumerate what the pin asserted,
and the two are different questions.

### 4.5 Two faults the builder caught in its own work

1. **A comment that would have broken a future count.** The first draft of the
   unit's new section quoted `grep -c 'wait-engine.sh tier-a'` as the way to
   re-check the barrier's presence -- inside the unit file, which now names
   that target in prose both above and below the Exec line. A future count
   would have returned 2 against one real barrier: a pool counted as a
   population, which is the `print-what-the-pattern-matched` family. The
   comment now says to count `^ExecStartPre=` matches and to print them.
2. **`ruff format --check` fails on that test file, including pre-existing
   lines**, and was left alone. `make lint` carries no formatter, so this is
   not a gate, and reformatting would have put a large unrelated diff inside
   243's commit. Named here so the next person to open the file is not
   surprised by it.

### 4.6 The gates that were run

Builder-measured, at `HEAD 1a77f35d` / `TREE d99a985e`: `ruff check` exit 0,
`tools/shadow_lint.py` exit 0, `tools/record_check.py` exit 0,
`systemd-analyze --user verify deploy/brain.service` exit 0 (this last
re-derived here). **No `make lint` and no `make test` were run in the
worktree by the builder, on purpose.**

The reason was recorded here as "`make lint` creates a `.venv` inside the tree
and the push gate refuses a tree containing one (exit 11)", and that is
**too broad as written**. `make lint` creates a `.venv` in the tree only when
`UV_PROJECT_ENVIRONMENT` is unset. The receipt below ran both gates in this
same worktree and left no `.venv`, because `window_receipt.sh` and the push
gate both derive `UV_PROJECT_ENVIRONMENT` from `--git-common-dir` and point it
at the live venv; the push gate prints that derivation and then prints
`no-venv-in-tree`. So the hazard is an *unset variable*, not `make lint`, and
the standing rule is to set it rather than to avoid the target. Corrected here
because the broad form would tell the next session that a worktree cannot be
linted at all, and the 250 MB `.venv` that cost `gates241` an exit 11 was
created by exactly the unset-variable case.

### 4.7 The receipt: `gates243b`, green with the engine SERVING

**Measured here.** `gates243b`, a transient `--user` unit, launched
2026-10-22T17:18:11Z over this span rebased onto `4813839d`:

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test infrastructure, and nothing collected only by test-overlay
span: 3 path(s) (origin/main..HEAD)
HEAD b589d49be2174c7074f777e4f71da3dfb3c3caf6
TREE 8e246a33a7a59d9b606a385b581ae2fe54df1661
RECEIPT end 2026-10-22T17:29:48Z sum-of-exits 0 over 2 gates: lint 0 test 0
```

`dirty-lines` 0 before and after, `import-site: 4 of 4 resolved inside
/dev/shm/hexapod-243-build`, and `MIDGATE PASS test: own-cgroup=2 on attempt
2 of 20 after 3s`, so the census bracket zeros are readings. The suite:
`9869 passed, 16 skipped, 17 deselected, 1 xfailed, 281 warnings in 596.03s`,
then the replay pass `5 passed, 2 skipped, 9896 deselected in 88.74s`, over
355 `test_*.py` scanned. 690 s wall, 7 min 31.759 s CPU, 2.4 G peak.

**The engine served throughout, and that is the point of this receipt rather
than an incidental property of it.** `pre-state: running TierA=200`, then
`NO TIER A OUTAGE -- this span classifies LIGHT`, and `grid: NOT CONSULTED --
no --window-minutes given, so this receipt makes no claim about the brain's
job grid`. The first attempt at this receipt, `gates243`, read **RED** against
a live engine on nine arms of `tests/test_four_gates.py` — which established
that this box could not pass a LIGHT receipt at all while Tier A was serving,
and which is what task 251 was then built to fix. **So `gates243b` is 251's
acceptance in the engine state 251 was about**, taken on a tree that also
carries 251 and 244, and it is the narrowest possible demonstration: the same
classification, the same box, the same engine up, two gates instead of a red.

**One clause of this receipt is vacuous and the receipt says so itself.**
`nvrm-in-window 0` is printed beside `in-window nvrm=0 kernel-lines=0`, so
**nothing at all was logged inside the window** — the NVRM zero is an absence,
not a reading about the window. What is verified is the *mechanism*:
`since-mechanism-check` reads 1444 kernel lines since boot by the same
`--since` form, and 0 there would void every NVRM row. `gates251` had 4
kernel lines in-window and so had a real in-window denominator; this one does
not. Recorded rather than read as a quiet pass, because an instrument with an
empty denominator exits 0 for the same reason a working one does.

## 5. The latch: 243's neighbour, and NOT 243's subject

Marked as its own section because it is the larger fault and because reading
the barrier as covering it would be wrong.

`_align()` is called **once**, at `brain/src/brain/app.py:2395`, inside
`start()`. Its failure path (`:4405-4412`) catches, logs
`context: Tier A /tokenize is unreachable (...); serving the unaligned
prefix`, and returns, leaving `self.aligned` None. Nothing re-runs it on the
engine's return. The three things that can is a tool-family change
(`_on_tools_changed`, `:4414`, scheduling `realign_and_rewarm`), the nightly
prelude rebuild, and a restart.

**Measured, 2026-10-22** (section 2.5 carries the full stamp census): the
alignment attempt at 08:21:03,137, the failure 20 ms later at 08:21:03,157,
and **no `prefix aligned` and no `prefix REaligned` line between 08:11:07,587
and the 13:54:03,899 restart**. The brain served an unaligned stable prefix
for **5 h 33 m**. The engine came back at 08:25:39.310Z and the 2-minute warm
loop recovered at about 08:27 -- and could not fix this, because the warm
warms whatever prefix the assembler holds and the alignment is what decides
what that prefix is.

**So the proportions are the other way round from the brief's.** The
unavailability was 4 min 35 s with zero exposure. The degradation that
outlived it was 5 h 33 m of serving at the cache residency the alignment
exists to buy -- task 03's 898 uncached tokens and 1.0 s TTFT, and Part C's
14,400-token prefix with 14,112 cached on the second turn, both figures the
unit's own `WHAT THE BRAIN ITSELF DOES AT STARTUP` comment carries.

Two sibling one-shots latched on the same boot, from the same cause:

* **the `models.lock`-against-engine comparison** on the `brain_started` row
  (`app.py:796-797`), `agrees` NULL for that boot, so that boot has no record
  of whether the engine's snapshot matched the manifest; and
* **engine boot verification** (`_verify_engine_boot`, one task at
  `app.py:3267`), which recorded
  `unavailable / ValueError: boot identity unavailable / lock_agrees NULL /
  block_agrees NULL` at 08:21:05.779Z, against `verified / 1 / 1` at
  13:54:05.325Z after the restart.

**This is the `open_ledger` shape's third instance.** The canonical one is
`perception/src/perception/tick.py`'s `open_ledger`, which connects once per
process, so a missing store socket at start meant 12.5 minutes of log-only
ticking that read healthy on every surface but the one that mattered; the
second is the in-process `briefing_read` registration whose only two writers
are job edges, withdrawn for 2.5 h by a restart while the shipped predicate
read `fresh=True`. Here it is three readings of Tier A taken once at start and
never again. The shape is the same each time: a dependency sampled at process
start, where the dependency's later recovery cannot help because nothing
re-samples it, and every downstream surface reads healthy.

**The barrier removes the boot race and does not touch the latch.** A Tier A
that dies *after* the barrier clears -- which is every engine restart, every
receipt window, every recreate -- still latches the brain unaligned until the
next restart or nightly rebuild. `app.py` is untouched by 243 and the unit
says so at the barrier's own comment. This needs its own brief.

## 6. Step 3: the publish -- OWED

Not taken. `make units-install`, the gated restart and the step line are the
orchestrating session's, and nothing in this file should be read as a claim
about the installed unit: as of this commit the loaded unit is still the
four-entry one in section 2.2, `TimeoutStartUSec=21min`. **The receipt is NOT
owed and is not part of this section** — it was taken separately as
`gates243b` and is recorded in section 4.7; section 4.6 used to say "the
receipt is step 3's", which conflated certifying the change with installing
it. They are different acts and only the second is still outstanding.

What the install must show, read back from `systemctl --user show` and not
from the file:

* `TimeoutStartUSec=**31min**` (1860 s). It reads `21min` today.
* **five** `ExecStartPre` entries, of which **three** name `wait-engine.sh`,
  with **tier-a first**, then tts, then stt. Count `^ExecStartPre=` and print
  the matches; do not `grep -c` the target name, which the unit's prose now
  also contains (section 4.5).

And the live arm the brief asks for -- an engine stop and a brain restart
inside a receipt window, read as `brain_started` **after** the engine's serve
line and not before -- is step 3's too. Its results go in this section.

## 7. Method notes

* Every store read was `sqlite3 -readonly`. Source and event keys were
  censused before any filter on them (section 2.3); `source='brain'` has never
  existed, and a zero from a filter on a value that does not exist is
  indistinguishable from an empty table.
* `brain.log` carries transcripts, so every read of it was a count or a
  pattern-restricted `grep -o` whose matched text is printed in full above.
  The speech engines are named by role; the one barrier line quoted has its
  host replaced with `HOST`.
* `grep -c` returns 1 on zero matches, and the loaded-unit count in the lead
  paragraph is exactly that case: 0 matches, exit 1, read on its own line. No
  conclusion in this file is drawn from the exit status of a pipeline.
* The engine container `qwen38-flash` was never stopped, started, restarted or
  `rm`ed, and no `docker exec` was run. `docker inspect`, `docker logs
  --timestamps` and `docker events` are reads.
* The dropped-packet probe cost (section 2.1) was measured against
  `192.0.2.1`, an RFC 5737 TEST-NET-1 address, so nothing on this LAN was
  probed and the figure cannot be read as a claim about any box.
* `systemctl --user` was used only with `show`, `cat`, `status` and
  `list-units`. No write verb, no `daemon-reload`, no `make units-install`.

## 8. The live arm, both halves: the barrier observed under a real outage

This is the arm section 6 owed -- an engine stop and a brain restart inside a
receipt window, read as the brain's main process starting **after** the
engine's serve line. It is numbered 8 rather than folded into section 6 so
that section 6's statement of what was owed stays readable as what it was.

**THE OCCASION ARRIVED BY ACCIDENT, AND THAT IS THE FIRST FINDING.** This arm
needs a FULL receipt, because only a FULL stops Tier A. It got one on the back
of `gates251c`, whose span had nothing to do with 243. Measured here from
`/home/ryan/bench-archive/251/gates251c.log:8-11`:

```
######## MODE FULL  (classifier rc=1, tool .../tools/receipt_mode.py)
    mode: FULL
    reason: FULL: tools/four_gates.sh is shared test infrastructure (tools/four_gates.sh), which reaches tests this span does not name
    span: 2 path(s) (origin/main..HEAD)
```

`tools/four_gates.sh` is in `tools/receipt_mode.py`'s `SHARED_INFRA` tuple
(`:81-86`, re-read at `origin/main`), so a two-path change to the gate wrapper
forced a seventy-minute engine outage that 243 could ride. **Had that change
not happened, this arm would still be unobserved.** The general statement is
the one worth keeping: **a fix whose verification needs an expensive occasion
can sit correct and unverified for days**, and its record will read as proven
by tests the whole time. 243's barrier had been in the tree and live since its
publish with no run that had ever exercised it against a real absence.

### 8.1 First half: the restart blocks in `ExecStartPre`

With Tier A `exited`, `systemctl --user --no-block restart brain.service` left
the unit (relayed from the observing session's `systemctl --user show`):

```
MainPID=0  ActiveState=activating  SubState=start-pre
```

**`start-pre` is the whole claim of the first half.** The unit is not failed,
not timed out and not serving: it is held in `ExecStartPre`, which is what a
barrier is supposed to look like from outside. A brain that started anyway
would read `ActiveState=active` here with an unaligned prefix behind it, which
is the pre-243 behaviour and section 2.3's measured fault.

### 8.2 Second half: the main process starts after the serve line

Read from systemd's own per-exec record rather than from a log grep, because
`brain.log` cannot say when `ExecStartPre` returned (relayed, `systemctl --user
show brain.service`):

```
ExecStartPre=/home/ryan/Repos/Hexapod/deploy/wait-engine.sh tier-a
  ran 2026-10-23T05:03:20Z -> 2026-10-23T05:10:08Z  status=0   (408 s)
ExecMainStartTimestamp = 2026-10-23T05:10:08
```

And the engine's own last serve line, measured here from
`gates251c.log:32`:

```
TierA 200 after ~414s; last serve line 2026-10-23T05:10:08.038143159Z; this start 2026-10-23T05:00:53.32049468Z
```

**So: serve line 05:10:08.038, `ExecStartPre` returns 05:10:08 status=0,
`ExecMainStartTimestamp` 05:10:08.** The brain's main process starts after the
engine serves, and **the barrier is what makes it so** -- the ordering is not
luck, because the 408 s the barrier spent is exactly the interval in which an
unbarriered brain would have started and latched unaligned.

Two further readings:

* **The `tts` and `stt` barriers each cleared at 05:10:08 on probe 1.** They
  run after tier-a (`deploy/brain.service:364`, `:372`, `:382`, tier-a first,
  measured here at `origin/main`), and both speech services had been up
  throughout; the tier-a barrier absorbed the entire wait. Their probe-1 clear
  is the evidence that the barrier chain costs nothing once its subject is up.
* **The engine's cold load was 554.7 s**, not 408 s: started
  05:00:53.320 and serving 05:10:08.038 (computed here from the two stamps on
  `gates251c.log:32`). The barrier only began waiting at 05:03:20, so it
  observed 408 s of a 555 s load. **The 408 s is the barrier's wait, not the
  engine's load time**, and the two are not interchangeable.
* **The engine was started by the GUARD, not by the receipt's own
  `start_engine`.** The guard was armed at 03:50:52 to fire at 05:00:52
  (`gates251c.log:25`); the container's `StartedAt` is 05:00:53.320, and the
  receipt's own `docker start qwen38-flash` ran at **05:03:19.527**
  (`gates251c.log:31`) against an already-running container. **The guard
  ceiling fired inside the serve wait** -- the receipt did not lose anything by
  it here, but the record should not be read as "the receipt restored the
  engine at 05:03:19".

### 8.3 A PRE-REGISTERED PREDICTION, REFUTED

Written down before the stamps were read: **`TimeoutStartSec` would fire
first.** It is 1860 s (`deploy/brain.service:527`, measured here;
`TimeoutStartUSec=31min`, relayed from `show`). **It never fired.**

The barrier cycles, relayed stamps with the arithmetic computed here:

| cycle | from | to | seconds |
|---|---|---|---|
| 1 | 03:52:39 | 04:02:25 | **586** |
| 2 | 04:02:40 | 04:22:42 | **1202** |
| 3 | 04:22:57 | 04:42:59 | **1202** |
| final (cleared) | 05:03:20 | 05:10:08 | 408 |

with 15 s between cycles both times, and `NRestarts=7` (relayed). **3 barrier
cycles are measured here out of 7 restarts counted** -- the denominator is
stated because the other four have no stamps in this record and must not be
assumed to look like these.

**Why the prediction was wrong, and this part IS explained:** the barrier gives
up on its own bound before the unit's timeout can be reached.
`deploy/wait-engine.sh:157-171` loops `while i < tries`, and on exhaustion
prints its refusal and `exit 1`; `tries=600`, `interval=1`
(`wait-engine.sh:61-62`, measured here). A failing `ExecStartPre` fails the
start, and `Restart=on-failure` (`brain.service:529`) restarts it. So the unit
never spends 1860 s in a single start attempt -- the longest measured attempt
is 1202 s. **`TimeoutStartSec` is not the binding constraint; `tries ×
interval` is.** The prediction was wrong because it named the outer bound when
an inner one terminates first.

**600 s VS 1202 S FROM ONE UNCHANGED SCRIPT IS UNEXPLAINED, and is recorded as
an open question rather than a cause.** Cycle 1 is 586 s and cycles 2 and 3 are
1202 s each, from the same `tries=600 interval=1` with no edit between them.

**The obvious cause was measured and refuted.** The tier-a URL is loopback, and
**a closed loopback port refuses in 4 ms** (measured), so `curl -m 2` returns
on connection refusal and does not spend its timeout. `-m 2` probe timeouts are
therefore not the mechanism.

**And the arithmetic does not fit either, which is the sharper refutation.**
The seductive fit is "600 probes × ~2 s = 1202 s", but that omits `interval`:
one iteration is `probe + sleep 1`, so if every probe burned its full `-m 2`
the cycle would be 600 × 3 s = **1800 s**, not 1202. To land on 1202 s each
iteration must cost 2.003 s, i.e. a **~1.0 s** probe, which is neither the 4 ms
refusal nor the 2 s ceiling. **An arithmetic fit is not a cause, and this one
is not even a fit** -- it only looked like one because the term that was
dropped is the one with a known value.

**A DISCREPANCY IN THE FIGURES THIS SECTION WAS GIVEN, stated rather than
smoothed:** cycle 1 is **586 s**, and 586 s is **below the floor the stated
mechanism allows**. 600 iterations of `probe + sleep 1` cannot take less than
600 s, and with a 4 ms refusal the floor is ~602 s. So cycle 1 was not a
600-probe exhaustion, and either its stamps bound something other than one
barrier run or `tries` was not 600 for it. **It is called ≈600 s in the
handover and it does not compute**; whichever of the two it is, it needs
re-deriving before anyone reasons from the 586 s.

### 8.4 `wait-engine.sh:170` reports the sum of its sleeps as elapsed time

```bash
echo "wait-engine: $engine did not answer $url in $((i * interval)) s ($i probes, -m ${probe_timeout}); refusing to start ..." >&2
```

`$((i * interval))` is **the sum of the sleeps**, and it equals wall time only
when probes are instant -- i.e. **never in the case the refusal exists for**,
since a probe that is instant is a port that answers or refuses at once. On the
1202 s cycles this line would have said **"600 s"**. Found by this read, at
`origin/main`, and not fixed here: it is a code change and this section is a
measurement.

### 8.5 Reconnect from the dialling side, and my own grep fault beside it

The reading gx10-2 asked for: after a brain absence of **77.5 min**
(03:52:39 -> 05:10:08, computed here; the handover said 79 minutes, and the
stamps it supplied give 77.5 -- the difference is which end is the restart
command and which is the serve line), **the brain's `tts` and `stt` each
answered on probe 1**, and `brain.log` holds **0 timestamped
reconnect/websocket lines after 05:10**. Nothing had to be re-dialled by hand
and nothing flapped on the way back up.

**The fault that nearly buried that, and it is mine.** An unanchored
`reconnect|websocket` grep over `brain.log` returned **766 of 768 matching
lines**, which read as a reconnect storm. Normalising the matched text showed
**every one was `roonapi`** -- a music integration, not a speech service and
not the brain's own dialling. Counted properly: **383 connect/lose cycles
between 03:31:12 and 03:52:15**, which is 1,263 s, **one every 3.30 s**. They
were **cleared by the restart**: 8 roon lines after 05:10, core reachable, 0
flaps in the following 7 min. **A grep wider than its subject counted a pool
and called it a population**, and the population it reported was 766 lines
about something else.

**`brain.log.1` rotated at 186 MB**, against 1-26 MB on other days, which is
consistent with the roon flapping running far longer than this window.
**This is a dated observation with no live subject, not a present defect:**
the flapping stopped at the restart and nothing here measures it since, so it
must not be carried forward as an open fault. It is recorded so that whoever
sees a 186 MB rotation knows what it was.

**And a bracketing fault worth its own paragraph.** To restrict `brain.log` to
after the restart I used

```
awk '$1" "$2 >= "2026-10-23 05:10"'
```

which **admits every untimestamped line**, because uvicorn's lines begin
`INFO:` and `"INFO:"` sorts above `"2026-..."` in a string compare. **A string
compare used as a time filter fails OPEN on exactly the lines whose time cannot
be established** -- the ones a time filter exists to exclude. The failure
direction is the dangerous one: it inflates an "after the restart" count with
lines that may predate it, and it does so silently, because the admitted lines
look like ordinary matches. Any count in this section taken after 05:10 was
re-derived with a timestamp-anchored pattern.

### 8.6 What section 6 still owes, and what this closes

* **Closed by this section:** the live arm -- the brain's main process starting
  after the engine's serve line, under a real outage, read from systemd's
  per-exec record.
* **Confirmed at source, not by the loaded unit:** `deploy/brain.service` at
  `origin/main` has **five** `ExecStartPre` entries, **three** naming
  `wait-engine.sh`, **tier-a first** (`:364`, then tts `:372`, then stt
  `:382`), and `TimeoutStartSec=1860` (measured here, `grep -c '^ExecStartPre='`
  = 5, matches printed). Section 6 asked for this read back from `systemctl
  --user show`; the barrier demonstrably ran in 8.2, so the install has
  happened, but **this section did not run `systemctl` and the figures above
  are the FILE's, not the loaded unit's.**
* **Still open:** the **latch** of section 5 is untouched, as section 5 says.
  The barrier removes the boot race only; a Tier A that dies *after* the
  barrier clears still latches the brain unaligned, and this run is an instance
  of exactly the event that does it.
* **Still open:** the **586 s vs 1202 s** question of section 8.3, and the
  figure-level discrepancy in the 586 s itself.

**No row of `docs/architecture/personality.md` moved for section 8**, and none
should: this is a measurement of a barrier the record already carries, and
section 8.4's finding is a reporting bug in a deploy script the architecture of
record does not describe.
