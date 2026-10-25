# 274: the camera recovers on paper when the fetch is refused

**This file is 274's record and it is filled step by step.** The brief
(`docs/tasks/274-the-camera-recovers-on-paper-when-the-fetch-is-refused.md`, as
amended four times on 2026-10-24) orders step 0a FIRST, before 274 arms, because
274 is FULL and 274's own receipt runs the path step 0a repairs. So step 0a is
section 0a below and nothing else is written yet; steps 0, 1, 2, 3, 4, 5 and 6
append their own sections under their own numbers as they land. A heading with
`PENDING` under it has not been done, not been done and left unwritten.

**Serves `docs/architecture/personality.md` section 2 (row 2.1, the blind-room
block) — and STEP 0a MOVES NO ROW, which is the right answer rather than an
exemption.** 274's landing moves 2.1: that is the brief's instruction and it is
the camera's state machine, steps 0 through 3. Step 0a changed `tools/window_receipt.sh`
and `tests/test_window_receipt.py` and nothing else (`git diff --numstat`, two
files, below). That script is the instrument that certifies a tree and pays for
the engine outage a FULL receipt takes; nothing it touches is reachable from the
robot's behaviour, speech, perception, expression or console, so there is no row
to move and the audit's `Dated 2026-10-24` line stands untouched. The same
argument is made in results 273 for the same reason, and it is made again rather
than cited because a gate that reds on omission is cheaper than the twelve-minute
suite behind it. Row 2.1 moves when 274's steps 0-3 land.

## PROVENANCE IS MARKED ON EVERY FIGURE, and there are FOUR labels

Three were named in the instruction to this writer and a fourth had to be added,
because putting this writer's own readings under one of the other three is
exactly the blur the instruction forbids:

- **measured by the orchestrator (gx10-1)** — the orchestrating session's own
  commands on this box, 2026-10-25 ~04:50-05:35Z.
- **agent-measured (build agent)** — the build agent's own run, artefacts under
  `/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/274a-build/`.
- **relayed from gx10-2** — handed to this box by the other box, reproduced in
  source here where reproducible and labelled where not.
- **re-measured here (results agent, gx10-1, 2026-10-25 05:35-05:38Z)** — this
  writer's own commands, output under
  `/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/274r-results/corroborate.txt`.

Where two labels measured the same thing and disagree, BOTH figures are here with
the method that produced each, and the sentence says which is published and why.
Six figures handed to this writer did not survive being read; they are section
0a.16 and the brief itself carries two of them.

---

# 0a. The serve wait tells a blind log reader from a stale engine

## 0a.1 What shipped, in one list

Code landed at **`43f66b72e8217d6558c449abad0a79dd6f04a539`**, tree
**`e1b5513824fe7fd10d0db76063513b7204dca8f1`**, base `3dd1038a`, on origin.
Receipt `gates274a`, **LIGHT**, sum-of-exits 0 over 2 gates.

`git diff --numstat 3dd1038a 43f66b72`, re-measured here:

```
254	3	tests/test_window_receipt.py
141	6	tools/window_receipt.sh
```

`2 files changed, 395 insertions(+), 9 deletions(-)`. `tools/window_receipt.sh`
711 → **846** lines; `tests/test_window_receipt.py` 983 → **1234** lines, 30 → 35
test arms. `bash -n` exit 0.

1. **The read is bounded** (`:182`, `:428`). `SERVE_LOG_TAIL_N=3000` with its
   derivation in the comment above it, and `docker logs --timestamps --tail
   "$SERVE_LOG_TAIL_N"` where an unbounded read stood.
2. **The verdict line carries its own coverage** (`:429-437`). Entry count,
   oldest, newest and the last serve line, each captured on its own statement,
   printed in the sentence and not beside it.
3. **A coverage assertion, and a new rc 6** (`:447-456`). A read whose newest
   entry predates this start says nothing about the engine; it now says so,
   under its own return code, naming the LOG READER as the subject.
4. **rc 5 is now sound and says why** (`:471-475`). It carries a line stating
   that coverage HELD, which is the thing that makes it a reading about the
   engine. rc 0 is untouched (`:466`); `SERVE_LINE_TS` is still set on that
   branch alone.
5. **Both callers of `start_engine` read its rc** (`:641-652`, `:710-720`), and
   each had a second latent fault of its own (section 0a.7).
6. **The window's cost line tells the two absences apart** (`:793-801`).
7. **Five new test arms**, four of them red on the pre-fix file, every one of the
   five red under at least one named mutation (sections 0a.8, 0a.9), plus one
   pre-existing arm whose fixture was amended because the old fixture was itself
   an instance of the defect (section 0a.10).

And three things that were READ and deliberately NOT fixed here, all three routed
into **274 step 6**: `window_receipt.sh`'s absence from `SHARED_INFRA` (0a.13),
thirteen moved line-number citations in live code (0a.14), and gx10-2's 93
finding (0a.15).

---

## 0a.2 The defect is CURRENT, not potential

Pre-fix (`tools/window_receipt.sh` at **`3dd1038a`** — see 0a.16 item 6 for why
that is the right revision to cite and not `origin/main`):

| line | what stood there |
| --- | --- |
| `:363` | `local started; started=$(docker inspect ... '{{.State.StartedAt}}')` |
| `:372` | `last=$(docker logs --timestamps qwen38-flash 2>&1 \| grep 'Application startup complete' \| tail -1 ...)` — no `--since`, no `--tail` |
| `:374` | `if [[ "$last" > "$started" ]]; then` |
| `:381-383` | the fresh branch: `SERVE_LINE_TS`, "serve line is NEWER than this start -- up", `return 0` |
| `:384` | `else log "  SERVE LINE IS STALE -- 200 without a fresh startup line, NOT calling it up"; return 5; fi` |
| `:657-666` | downstream: `COST_END_KIND="NOT A SERVE LINE: start_engine rc=$ERC, so the engine never confirmed up and THIS WINDOW IS STILL OPEN..."` |

The unbounded read, agent-measured and re-verified by the orchestrator:
**508,637 stdout + 5,690 stderr entries, 120,637,893 bytes**, oldest
`2026-10-02T20:55:12Z`, newest **`2026-10-24T10:00:33.376640517Z`** — the power
cut. The container's `.State.StartedAt` is **`2026-10-24T18:21:18.137353984Z`**
(re-measured here, byte-identical), eight hours later. The newest
`Application startup complete` line the unbounded read can see is
`2026-10-24T03:20:52Z`, and all 43 of them are pre-cut.

So `[[ "$last" > "$started" ]]` is **false by construction on this box today**. A
FULL receipt arming now would stop the engine, declare its Tier A outage, sit on
rc 5 for the whole window, print "SERVE LINE IS STALE" — a sentence about the
ENGINE — and reach `:666`'s "THIS WINDOW IS STILL OPEN" with the restore guard
left armed. The hang the brief predicted is not a risk; it is the state of the
box. That is why step 0a before 274 was right, and it is also why the finding is
not that a verdict *could* be wrong but that one *was*: the pre-fix code was
reading a pre-start serve line and blaming the engine for it.

---

## 0a.3 `--since` IS STRUCTURALLY BLIND, and the conclusion was right for a reason nobody had measured

`--since <StartedAt>` was the first repair proposed, by the brief's own amendment
and by the planning ruling. It is refuted.

The orchestrator told planning and gx10-2 that `--since` "returns zero on this
container in every form". **That premise was wrong in the forms it had not
tested**, and the build agent caught it. Three readings:

| form | agent-measured | measured by the orchestrator (~20 min later) | re-measured here (05:37:29Z) |
| --- | --- | --- | --- |
| `--since <StartedAt>` | 0 | — | **0** |
| `--since 1h` … `16h` | 0 | `16h` → 0 | `16h` → **0** |
| `--since 20h` | 1,622 (`08:56:00Z..10:00:33Z`) | **1,292** (`09:10:13Z..10:00:33Z`) | **492** (`09:37:33Z..10:00:33Z`) |
| `--since 24h` | 12,301 | — | **9,062** (`05:37:33Z..10:00:33Z`) |
| `--since 36h` | 26,299 | — | **24,939** (`17:37:35Z..10:00:33Z`) |

The counts move because the window is rolling and the log's newest entry is
fixed; they are three readings of a shrinking interval, not three readings of one
number, and none of them is published as a count of anything.

**The invariant is the finding, and it is the same in all three readings: every
`--since` form that returns anything at all has its newest entry at
`2026-10-24T10:00:33.376640517Z`.** `--since` cannot see this container's current
start. A `--since`-bounded serve wait would have moved the serve line from
wrongly-stale to **permanently absent** — the same outage with a new cause.

The conclusion the orchestrator drew survives. The premise it was drawn from did
not. **A conclusion that is right for a reason you have not measured is a
conclusion you do not yet own**, and it reached two other sessions before it was
owned; it is item 1 of section 0a.16.

**The cause of the boundary is below this box's access, and it is not guessed
anywhere in the committed code or in this file.** Re-measured here: driver
`json-file`; `.HostConfig.LogConfig.Config` is **`map[]`**, empty, so no rotation
is configured; `.LogPath` is
`/var/lib/docker/containers/5d9efa00.../5d9efa00...-json.log` and `ls` of it
returns `Permission denied` (rc 2) without sudo. The orchestrator attempted a
`sudo -n ls` of it; the harness classifier DENIED it, and it was outside
RYAN-DECISIONS 110's narrow grant regardless. It was reported and dropped, not
worked around (section 0a.16 item 2). The build agent's "a bad record at the cut"
idea is a hypothesis consistent with every reading taken, and it is deliberately
in neither the code nor this record.

### The deviation from planning's ruling, and planning's ruling on the deviation

Planning ruled that the serve wait "reads `docker logs --since <StartedAt>` of
the container it restarted". **That means is refuted by the measurements above**,
and the refutation is not a preference: the ruled means would have moved the
serve line from *wrongly stale* to *permanently absent* — the same outage with a
new cause, and a quieter one, because an absent line reads as a missing value
rather than a wrong one.

So the **intent** of the ruling was kept, item for item: a **bounded** read; a
stale verdict compared against **the container's own `StartedAt`** and not the
log's last line; and — added, because the measurement showed why it was needed —
**coverage asserted before any verdict is reached**. The **means** was changed
from `--since` to a `--tail` bound.

**Planning then ruled that the deviation stands**, in these words:

> a measured refutation of the means beats my ruling

That ruling has since **LANDED**, which makes it checkable rather than relayed:
274's brief at `origin/main` now carries it as the amendment of **2026-10-25
05:14Z**, which states that step 0a's ruled means "is REFUTED on this container by
measurement ... gx10-1's deviation stands: a `--tail` bound whose coverage is
printed in the verdict line and asserted to reach `StartedAt` before any verdict,
the intent (bounded read, stale verdict against the container's own start) kept."
The brief now says the new thing, so nothing downstream of it inherits the
refuted means.

An objection to a ruling goes to planning **before** acting, and it did. What is
worth recording is which half of a ruling an objection is allowed to touch: the
means was measured and could be refuted; the intent was a decision and was not
this box's to change.

---

## 0a.4 `--tail` WORKS, AND ITS CLIFF MOVES: no N is a safe maximum

Four readings of one quantity, taken over about 50 minutes.

**agent-measured**, ~04:5xZ: `--tail 2000` → 2,000; `12000` → 12,000; `14000` →
14,000; **`14971` → 14,971**, oldest `2026-10-24T18:21:24.232197232Z` (6.1 s
after `StartedAt`), holding **exactly one** serve line at
`2026-10-24T18:30:09.513002044Z`; **`14972` → 0**; `15000` → 29 entries, newest
`10:00:33Z`; `19000` → 4,029 entries, newest `10:00:33Z`.

**measured by the orchestrator**, ~20 min later: `--tail 14971` → 14,971
(`18:21:43Z..05:08:51Z`), `--tail 14972` → **14,972**, `--tail 15000` →
**15,000** (`18:21:24Z..05:08:51Z`). The cliff had moved.

**re-measured here**, 05:35-05:37Z, and bisected: `--tail 3000` → 3,000
(`22:30:07Z..05:35:01Z`); `14971`, `14972`, `15000` all return exactly N;
`16000` → **887** entries newest `10:00:33Z`; `17000` → 1,887; `18000` → 2,887;
`20000` → 4,893. Bisected between 15,000 and 16,000:

```
--tail 15113 -> 15,113 entries, oldest 2026-10-24T18:21:24.232197232Z
--tail 15114 -> 0 entries
--tail 15115 -> 1 entry,  newest 2026-10-24T10:00:33.376640517Z
--tail 15117 -> 3 entries, newest 2026-10-24T10:00:33.376640517Z
```

So the shape is exact, and stating it precisely matters more than the number:
**the largest working N equals the size of the current container region; N = size
+ 1 returns ZERO; and every N above that returns a DIFFERENT, SMALLER, OLDER
region** ending at the power cut. A larger bound buys no coverage at all — it
buys a different log. The region's oldest entry is fixed at
`2026-10-24T18:21:24.232197232Z` in both the agent's reading and this one, and
the region grew from **14,971 to 15,113 entries** in the ~35 minutes between
them.

**The rule, and it is the rule and not the number: NO SPECIFIC `--tail` N MAY BE
PUBLISHED AS A SAFE MAXIMUM.** The boundary is a moving function of a region that
only accumulates, and it was measured at three different values by three readers
in under an hour.

**A correction to 273's record, not a defect in it.** Results 273 section 7.1
asserts `--tail 8000` reaching `18:38:40Z` and `--tail 10000` jumping back to
`09:19:23Z`. Neither reproduces today, re-measured here: `--tail 3000` already
reaches back only to `22:30:07Z` and `--tail 10000` is comfortably inside the
current region. Those figures were **true when measured** and are a log of a
boundary that has since moved. They are left where they are, as results 193 and
209 are left in section 0a.14, for the same reason: a dated results file is a
record of what was true when written.

---

## 0a.5 N = 3000, and what the bound actually has to cover

`SERVE_LOG_TAIL_N=3000` at `tools/window_receipt.sh:182`, derived in the comment
at `:152-181` and quoted in full there. The derivation is the only thing that
licenses the number, so it is in the file next to it rather than only here.

What the bound has to cover is the entries written between `docker start` and the
moment the read runs — at most the 15-minute ceiling of the poll loop above it.
Measured inside the current start's own region:

| quantity | agent-measured | re-measured here (`--tail 15113`) |
| --- | --- | --- |
| entries from the region's start to its serve line | **253** | 254 |
| entries in the first 15 minutes | **810** | 811 |
| entries in the first 5 minutes | **139** | 140 |
| the serve line itself | `18:30:09.513002044Z` | `18:30:09.513002044Z` |
| serve lines in the region | 1 | 1 |

**The agent's figures are the published ones** — they are what the committed
comment states — and the re-measure agrees with each to **+1**. The difference is
an endpoint convention: this writer's `awk` filter includes the boundary entry at
each end and the agent's evidently excludes one. Both are the same measurement
and the disagreement is arithmetic on a boundary, not two readings; it is
recorded rather than rounded away because an off-by-one that cancels is how two
real errors hid inside one table on 2026-10-03.

So **3000 is 11.9× the measured need and 3.7× the 15-minute figure**, and it sits
an order of magnitude below the readable boundary, which only grows. And coverage
is asserted regardless (0a.6), so that the bound's adequacy is never something a
reader has to assume.

---

## 0a.6 The repair, by line

Every line below was re-read in this worktree at `43f66b72` before being cited.

- **`:182`** — `SERVE_LOG_TAIL_N=3000`, with the measurement comment above it,
  including the `--since` refutation and the explicit sentence that `.LogPath` is
  root-only "so the CAUSE of that boundary is below this box's access and is NOT
  stated".
- **`:428`** — `local logs; logs=$(docker logs --timestamps --tail
  "$SERVE_LOG_TAIL_N" qwen38-flash 2>&1)`, replacing the unbounded read.
- **`:429-436`** — `nlog`, `oldest`, `newest`, `last`, declared on one line and
  assigned on four separate statements. `nlog` is
  **`printf '%s\n' "$logs" | grep -c .`** and **not `wc -l`**: `printf '%s\n'`
  over an empty capture emits one empty line, so `wc` would report **1 entry over
  a read that returned nothing** — an empty instrument reporting a population of
  one. The comment at `:430-432` says so in the file.
- **`:437`** — the verdict line carries its own denominator:
  `serve-line read: --tail N returned <nlog> entries covering <oldest>..<newest>;
  last serve line <last>; this start <started>`, with `<none>` substituted for
  each empty field so an absence reads as an absence.
- **`:447-456`** — **the coverage assertion, and new rc 6.** It fires on
  `nlog -eq 0`, an empty `newest`, or `[[ "$newest" < "$started" ]]`. Its five log
  lines name the **LOG READER** as the subject, state explicitly that this is
  *not* "the serve line is stale" because that sentence is a claim about the
  engine, say that `/v1/models`' 200 is the only thing actually measured, and say
  that `.LogPath` needs sudo so the cause is not guessed here. `return 6`.
- **`:457-467`** — rc 0 unchanged. `SERVE_LINE_TS` is still set on this branch
  alone, which is 193 step 7's rule and the reason the window's end is not a
  clock reading.
- **`:468-475`** — rc 5 kept, and now carrying
  `(coverage HELD: the read's newest entry <newest> is at or after this start
  <started>, so this IS a reading about the engine -- see the UNMEASURABLE branch
  above for the case where it is not.)` That sentence is what makes rc 5 a reading
  about the engine rather than two findings sharing one return code.

The ordering is load-bearing and it is the ordering that was wrong before:
**coverage is asserted BEFORE any verdict is reached**, so the stale branch can
only be reached by a read that demonstrably reaches this start.

---

## 0a.7 Both callers of `start_engine`, and a second latent fault in each

Finding the callers was the point of reading them, and each held a fault that was
not the one step 0a went looking for.

**The `cd` abort, `:632-654` (the rc capture and its branches at `:641-652`).**
Pre-fix, `start_engine`'s rc on this path was **discarded entirely** — the call
was made and nothing read it. So every outcome of the restore there (confirmed up,
container dead, ceiling, stale, and now a blind reader) printed the same nothing,
and the guard was left armed with no line saying so. It is now captured into
`_crc`, logged, and given a branch for 6 that says the engine's state there is
**UNMEASURED rather than bad**. The behaviour is deliberately unchanged — no
disarm on any rc, `exit 90` — because an abort is not a clean finish, and a
redundant `docker start` against a running container is cheaper than a cancelled
timer. The argument is in the file at `:634-640`.

**The main dispatch, `:700-720`.** Pre-fix this was one line, `3dd1038a:593`:

```
  [ "$ERC" -eq 0 ] && disarm_guard || log "GUARD LEFT ARMED on purpose: the engine is not confirmed up"
```

It is now three explicit `if` branches, for **two** reasons and the second one was
not in the brief:

1. rc 6 needs its own arm. On 6 the guard **stays armed** and the log says the
   reason is the reader and not the engine (`:712-717`): an armed guard over a
   blind reader costs a redundant `docker start`; an unarmed one over an
   unmeasured engine is the 62-hour shape.
2. **The `&&`/`||` list would also have fired its second arm if `disarm_guard`
   itself failed** — printing "GUARD LEFT ARMED on purpose: the engine is not
   confirmed up" over an engine that WAS confirmed up and a guard whose state
   nobody had read. That is `never-pipe-a-command-whose-exit-gates-an-action` in
   an `&&`/`||` list, the same family as the four `| tail` instances of
   2026-10-16, and `set -e` does not stop a false `&&` list.

rc 5, 3 and 4 keep the original sentence **verbatim**, because a pre-existing arm
asserts that exact string.

**Downstream, `:793-801`.** `COST_END_KIND` had one sentence for every non-zero
rc. On 6, "the engine never confirmed up and THIS WINDOW IS STILL OPEN" is a claim
about the engine drawn from a reading about the reader, and its last clause ("the
real figure is larger") is a one-directional bound that rc 6 does not license. It
is split: rc 6 gets

> `NOT A SERVE LINE, AND THE WINDOW'S END IS UNMEASURABLE: start_engine rc=6 --
> the log reader could not see this container's start, so no serve line could be
> read and the engine was neither confirmed up nor found down. The end below is
> this script's clock, provisional. The real figure may be SMALLER than this (the
> engine may have served long before) or larger; this is not a bound in either
> direction.`

and every other rc keeps the old sentence unchanged.

**Checked clean:** a grep of `ERC` in the committed file returns 11 lines, all
accounted for; nothing else reads `$ERC` or a `start_engine` rc, and
`######## DONE (mode=$MODE four_gates=$FRC engine=$ERC)` at `:846` carries 6
through unchanged.

---

## 0a.8 The tests, and the PRE-FIX RED where two boxes of one measurement disagree

Harness: the existing `box` fixture (`tests/test_window_receipt.py:204`, PATH
replaced by the stub directory, with `_assert_stubs_first` at `:185` asserting the
stubs really are first before a single arm runs). **No new harness.** The `docker`
stub's `logs` branch grew two regions (`:92-107`):

- `WR_LOG_FILE` — the whole log, oldest first, `<ts> <text>` per line.
- `WR_LOG_FWD_CUT` — where a **forward**, no-`--tail` read stops.

A `--tail N` read returns `tail -n N` of the file; a forward read stops at the
cut. That **reproduces the measured asymmetry** of section 0a.4 rather than
inventing one, which is the whole reason the stub is allowed to behave two ways.
With both unset the stub gives the one-line answer every pre-274 arm gets, so no
existing arm changed its input. Helper `_log(tmp_path, name, *(ts, text))` at
`:345-355`; `SERVE_TEXT = "(APIServer pid=1) INFO:     Application startup
complete."` at `:342`, spelled as the live container spells it.

The five new arms, at their lines in the committed file:

| arm | line |
| --- | --- |
| `test_A_READER_THAT_CANNOT_SEE_THIS_START_IS_NOT_A_STALE_ENGINE` | `:1073` |
| `test_THE_SERVE_LINE_BEFORE_THIS_START_IS_NOT_THE_ONE_THIS_START_WROTE` | `:1114` |
| `test_THE_READS_COVERAGE_IS_PRINTED_IN_THE_VERDICT_LINE` | `:1149` |
| `test_A_COVERED_READ_WITH_NO_FRESH_LINE_IS_STILL_RC_5` | `:1175` |
| `test_THE_GUARD_IS_ARMED_BEFORE_THE_STOP_AND_DISARMED_THROUGH_THE_FIXED_WAIT` | `:1199` |

### The ruling's own mandated test

The planning ruling required "a test [that] seeds a log whose only serve line
precedes the start and one whose serve line follows it, the pre-fix code seen to
misread the first". That is
`test_THE_SERVE_LINE_BEFORE_THIS_START_IS_NOT_THE_ONE_THIS_START_WROTE`
(`:1114`): a serve line at `2026-10-19T08:00:00Z` (four hours before the start)
and another at `12:00:07Z` (7 s after it), with `WR_LOG_FWD_CUT` at `10:00:00Z`
between them. Pre-fix output, verbatim (agent-measured, reproduced by the
orchestrator):

```
  SERVE LINE IS STALE -- 200 without a fresh startup line, NOT calling it up
######## TIER A OUTAGE END (start_engine rc=5)
```

with the failure at the arm's `assert "serve line is NEWER than this start -- up"
in out` (`:1138`). The pre-fix code reading the PRE-START serve line and blaming
the engine for it, inside a test — which is the live defect of section 0a.2
reproduced at the bench.

### The pre-fix red: two figures, both published, one preferred

| reading | figure | method |
| --- | --- | --- |
| agent-measured | **3 failed, 32 passed, exit 1** | the build agent's own pre-commit run, with the test file in an intermediate state |
| measured by the orchestrator | **4 failed, 31 passed, exit 1** | reverting **only** `tools/window_receipt.sh` to origin's 711-line version against the **committed** test file |

**The orchestrator's figure is the published one**, because its method is the
cleaner of the two: committed tests against the pre-fix script, exactly one
variable moved. The agent's run was taken before the commit, with the test file
not yet in its final state, so its 3 is a reading of a tree that no longer exists.

The fourth failure is
`test_THE_GUARD_IS_ARMED_BEFORE_THE_STOP_AND_DISARMED_THROUGH_THE_FIXED_WAIT`,
and the consequence is worth stating because it changes what the arm is: the
guard arm is **load-bearing pre-fix**, not merely mutation-pinned. So **4 of the
5 new arms are red on the pre-fix file**, and the fifth
(`test_A_COVERED_READ_WITH_NO_FRESH_LINE_IS_STILL_RC_5`) is green pre-fix by
design — it asserts that the behaviour the repair did NOT change still holds —
and is pinned by a named mutation instead (0a.9).

### Post-fix, and the gates

| check | result | provenance |
| --- | --- | --- |
| `tests/test_window_receipt.py` | **exit 0, 35 passed in 4.30s** | agent-measured |
| the same file, re-run | **exit 0, 35 passed in 4.61s** | measured by the orchestrator |
| `ruff check` | 0 | agent-measured, and again in `gates274a`'s lint gate |
| `shadow_lint.py` | 0 (673 files clean) | agent-measured |
| `record_check.py` | 0 | agent-measured |
| `make lint` over the whole tree | exit 0 | measured by the orchestrator |
| `bash -n tools/window_receipt.sh` | exit 0 | agent-measured, re-measured here |

pytest printed no `skipped`, `deselected` or `xfailed` field for this file, so 35
passed is 35 collected and the total is its own denominator. There is no
`shellcheck` on this box, which is stated rather than left as a silent gap.

**An instrument fault the build agent self-reported, and it is in the record
because a self-caught instrument fault is worth more than a clean run.** Its
first `ruff` run printed "ruff exit code 0" while ruff had in fact found two
errors: it read `$?` **after an intervening `echo`**, so the 0 it printed was the
echo's. Both errors — an E501 on a 104-character test name and an F541 — are
fixed in the commit, and the re-run captured the rc on its own statement before
anything else ran. Same shape as the `| tail` family in CLAUDE.md, one layer in:
the exit status of the thing you care about must be read by the statement that
follows it and nothing else.

---

## 0a.9 The mutation record

Ten mutations were reported to this writer. **The matrix holds nine**, and it is
reproduced here as it stands rather than reconstructed to match the report
(section 0a.16 item 5). Source:
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/274a-build/mutations.json`,
read here, 1,842 bytes, carrying the agent's own `AGENT=274a-build` marker. Each
entry records an exit code of 1 and the arms that failed.

Method (agent-measured): each mutation applied to a pristine copy, `bash -n`
checked before running, and the file restored and verified **byte-identical by
sha256** after each. That sha is
`b56ea4b23136d73efdb6558f7b5f98480a23628ebee95adb958c4309c228af45`, re-measured
here against the committed `tools/window_receipt.sh` and identical — so the
restore claim is checkable and it checks out.

| mutant | arms it reds |
| --- | --- |
| **M1** collapse rc 6 into rc 5 (same number, same sentence) | `A_READER_THAT_CANNOT_SEE_THIS_START...` |
| **M2** delete the coverage assertion entirely | `A_READER_THAT_CANNOT_SEE_THIS_START...` |
| **M3** drop the `--tail` bound (back to the unbounded read) | `THE_GUARD_IS_ARMED..._WAIT`, `THE_SERVE_LINE_BEFORE_THIS_START...` |
| **M4** take the coverage out of the verdict line | `THE_READS_COVERAGE_IS_PRINTED_IN_THE_VERDICT_LINE` |
| **M5** flip the coverage compare (`newest > started`) | **7**: `AN_UNCONFIRMED_FINISH_LEAVES_THE_GUARD_ARMED`, `A_CLEAN_FINISH_STARTS_THE_ENGINE_AND_ONLY_THEN_DISARMS`, `A_COVERED_READ_WITH_NO_FRESH_LINE_IS_STILL_RC_5`, `A_READER_THAT_CANNOT_SEE_THIS_START...`, `THE_GUARD_IS_ARMED..._WAIT`, `THE_READS_COVERAGE_IS_PRINTED...`, `THE_SERVE_LINE_BEFORE_THIS_START...` |
| **M6** disarm the guard on rc 6 as well | `A_READER_THAT_CANNOT_SEE_THIS_START...` |
| **M7** rc 6 keeps its number but loses the reader from its sentence | `A_READER_THAT_CANNOT_SEE_THIS_START...` |
| **M8** `COST_END_KIND` stops distinguishing rc 6 | `A_READER_THAT_CANNOT_SEE_THIS_START...` |
| **M9** `SERVE_LOG_TAIL_N=1` (a bound too small to cover the start) | `THE_READS_COVERAGE_IS_PRINTED...`, `THE_SERVE_LINE_BEFORE_THIS_START...` |

**Every one of the five new arms has at least one reddening mutation, and none is
counted without one**, which is the only claim a mutation table is entitled to
make: 6 mutants for the rc-6 arm, 3 for the ruling's arm, 3 for the coverage-line
arm, 2 for the guard arm, and **1 (M5) for `A_COVERED_READ_WITH_NO_FRESH_LINE_IS_STILL_RC_5`**
— which is the arm that is green pre-fix, so M5 is the entire pin on it and is
named as such rather than left to be inferred from a count.

**M5 is the finding inside the table.** Flipping the compare's direction reds
**seven** arms, two of them pre-existing
(`AN_UNCONFIRMED_FINISH_LEAVES_THE_GUARD_ARMED` and
`A_CLEAN_FINISH_STARTS_THE_ENGINE_AND_ONLY_THEN_DISARMS`). That is the pin that
the DIRECTION of the coverage compare is load-bearing and not decoration: an
inequality written the other way round passes `bash -n`, reads plausibly, and
turns the whole repair into its own mirror image.

**One name in the matrix does not exist in the committed file.** The matrix spells
the guard arm `test_THE_GUARD_IS_ARMED_BEFORE_THE_STOP_AND_DISARMED_THROUGH_THE_REPAIRED_WAIT`;
the committed arm is `..._THROUGH_THE_FIXED_WAIT` (`:1199`), and no arm named
`..._REPAIRED_WAIT` is in the file. The arm was renamed between the mutation run
and the commit. The mutation result is still a result about that arm — it is the
only guard arm in the file and M3 and M9's behaviour matches it — but the matrix
cannot be checked against the committed file by name, and that is stated rather
than silently mapped.

---

## 0a.10 AN AMENDED PRE-EXISTING ARM, WHICH IS ITSELF THE FINDING

`test_AN_UNCONFIRMED_FINISH_LEAVES_THE_GUARD_ARMED` (`:766`) is a pre-274 arm,
and its pre-274 fixture was an instance of the very conflation step 0a exists to
fix. Pre-fix (`3dd1038a:716-730`) it drove the subject with
`WR_SERVE_AT="2026-10-19T11:00:00.000000000Z"` against a start of `12:00:00Z`,
which through the old stub was a log holding **ONE entry**: a serve line an hour
BEFORE the start.

That is a read whose **newest** entry predates the start — the **blind-reader
shape**, not a stale engine. So the arm proved rc 5, and asserted the guard stayed
armed, over a reading that contained **nothing about the engine at all**. The
exact conflation 274 step 0a was written to fix was sitting inside the test suite
that was supposed to pin the behaviour, and it had been green for as long as the
arm had existed.

What changed and what did not:

- **The fixture moved** (`:789-792`): three entries now — the serve line at
  `11:00:00Z`, and two post-start entries at `12:00:04Z` and `12:00:36Z` — so
  the read's newest entry is after the start, **coverage HOLDS**, and the only
  thing missing is a fresh serve line. That is a reading about the engine, and
  rc 5 is what it means.
- **Its own assertions are unchanged**, byte for byte: `SERVE LINE IS STALE`,
  `GUARD LEFT ARMED on purpose: the engine is not confirmed up`, the effect
  assertion that no guard-timer stop follows the `docker start`, and
  `THIS WINDOW IS STILL OPEN`. The arm still tests the thing it was written to
  test.
- **The docstring records why the fixture moved** (`:778-787`), in the file, and
  points at the arm that now carries the reader-fault half
  (`test_A_READER_THAT_CANNOT_SEE_THIS_START_IS_NOT_A_STALE_ENGINE`).
- **It is reddened by M5**, not by a mutation of its own. The report to this
  writer said M10; there is no M10 (0a.16 item 5).

A test that is green over a subject it does not discriminate is the `a-green-that-means-nothing`
family, and this one is the sharper variety: it was green over the *right* return
code for the *wrong* reason, which no count of passing arms would ever have
surfaced.

---

## 0a.11 The receipt — and what it did NOT exercise

`gates274a`, LIGHT, `four_gates.sh exited 0`. Log
`/home/ryan/bench-archive/274a/gates274a.log`, receipt
`/home/ryan/bench-archive/274a/gates/receipt.txt` (4,647 bytes), both read here.
Measured by the orchestrator; every figure below was re-read from those two
artefacts by this writer.

```
RECEIPT end 2026-10-25T05:24:41Z sum-of-exits 0 over 2 gates: lint 0 test 0
HEAD 43f66b72e8217d6558c449abad0a79dd6f04a539
TREE e1b5513824fe7fd10d0db76063513b7204dca8f1
dirty-lines-before 0 / dirty-lines-after 0
```

### The suite delta: COLLECTED IS A PROPERTY OF THE TREE, PASSED AND SKIPPED ARE PROPERTIES OF THE BOX

That is the rule, and it is stronger than the habit it came from. 273 left it as
"compare on collected, never on passed", which reads as a trick for avoiding
phantom deltas. It is not a trick: **collected is what the tree declares, passed
and skipped are what a box could run, and that asymmetry is the only thing that
makes cross-box arithmetic possible at all.** A delta on passed between two boxes
is a reading about two boxes' dependencies; a delta on collected between two trees
is a reading about the trees.

| receipt | box | tree | passed | skipped | xfailed | **collected** | deselected |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `gates273` | gx10-1 | `3f23a778` | 10,330 | 16 | 1 | **10,347** | 17 |
| `gates279b` | gx10-2 | 273's tree + a no-test commit | — | **14** | — | **10,347** | — |
| `gates274a` | gx10-1 | `e1b55138` | 10,335 | 16 | 1 | **10,352** | 17 |
| `gates269d` | gx10-2 | `cde415c2` | 10,346 | **15** | 1 | **10,362** | — |

`gates273` and `gates274a` are measured by the orchestrator and re-read here from
the artefacts on this box. `gates279b` and `gates269d` are **relayed from
gx10-2**; their artefacts are on that box and have not been re-derived here, which
is stated rather than blurred into the two figures that were.

**`gates274a` against `gates273`: Δ +5 collected, exactly the five new arms,
nothing unexplained.** Deselected is 17 in both and cancels. Passed also moved +5
here, by luck: both receipts ran on the same box with the same 16 skips.

**Two independent confirmations that the luck is luck.**

1. **`gates279b` (relayed from gx10-2), the first instance, already in 273's
   record.** Over the SAME tree as `gates273` plus a commit carrying no tests, it
   read the same **10,347 collected** with **14** skips against this box's **16**.
   Same tree, same collected, different skips, therefore different passed. One
   figure was invariant across the boxes and the other two were not.
2. **`gates269d` (relayed from gx10-2), new on 2026-10-25.** gx10-2 pushed 269 at
   `447b2c89` on base **`43f66b72`** — step 0a — LIGHT, tree `cde415c2`, lint 0 /
   test 0, sum-of-exits 0 over 2 gates: **10,346 passed, 15 skipped, 1 xfailed =
   10,362 collected**. Against this box's 10,352 that is **+10, exactly their ten
   new arms** (8 in `tests/test_269_the_reverie_card_reads_its_own_domain.py`, 2 in
   their step-4 sweep). Their box skipped **15** where this one skipped 16, so
   **passed was not comparable between the two boxes at all**, and the collected
   delta still landed exactly on the arm count.

**And that retires an instrument question 273 left open.** 273 asked for a `-rs`
run to settle which single test accounted for the two-skip difference between the
boxes. It never needed one: the difference is in a quantity that is not supposed
to agree across boxes, and the quantity that is supposed to agree did. The right
answer to a figure that differs between the boxes is to establish which of the two
it is a property of, not to go and find the row.

**Two smaller relayed facts, and they are the reason 269 was independent of step
0a** (both relayed from gx10-2): their rebase onto `43f66b72` was **clean, no
conflict**, so 0a's 846-line `window_receipt.sh` collided with nothing of theirs;
and **269's results contain zero `--tail` figures** — they checked rather than
assumed. So the moving-cliff correction of section 0a.4 has nothing of theirs to
touch and applies to 273's record alone.

### AND THE RULE IS NOT A LAW: 34 ARMS COLLECT ZERO ON THIS BOX

**The caveat is gx10-2's and it is the half that makes the rule true:** collected
is box-invariant **only while nothing PREVENTS collection**. A skip is collected
and counted; a **column-0 `pytest.importorskip` is not collected at all**, and
neither is anything below it. CLAUDE.md already carries that half at `:792-794`
with the enumeration that finds the class —
`^[A-Za-z_][A-Za-z0-9_]* *= *pytest\.importorskip` — and their citation resolves,
checked here.

Run here, that enumeration returns **exactly three** instances in the tree:

| file:line | module | resolves in this box's venv? |
| --- | --- | --- |
| `tests/rules/test_perception_frame_snapshot.py:20` | `numpy` | yes |
| `tests/body/test_shell_wsclient.py:29` | `websockets.sync.server` | yes |
| **`tests/rules/test_perception_sev.py:81`** | **`cv2`** | **NO** |

Re-measured here: `cv2` raises `ModuleNotFoundError: No module named 'cv2'` in
this box's venv, rc 1. So **`tests/rules/test_perception_sev.py`'s 34 arms collect
ZERO here, and `gates274a` was green over a tree whose 34 perception-severity arms
never ran in this receipt.**

**It does not touch the +5 arithmetic.** The 34 are absent from BOTH sides of the
`gates273`→`gates274a` comparison, so the delta is sound. What it does is make the
receipt's green **narrower than the collected total makes it look**.

**And the receipt is NOT silent about it, which is worth stating because the
instrument working is as much a finding as the instrument failing.**
`gates274a/gates/receipt.txt:35-38` prints the whole class with its denominator:

```
module-skips 1 of 3 declared file(s) stop collection here: 34 test(s) uncollected,
  17 collected, of 372 test_*.py scanned [/home/ryan/Repos/Hexapod/.venv/bin/python]
    rules/test_perception_sev.py:81 needs cv2: 34 test(s) UNCOLLECTED by make test
      -- make test-overlay (the fifth step inside the receipt's test gate since
      2026-10-13; the workspace venv deliberately carries no cv2,
      deploy/perception.service:193)
```

So a reader of the **receipt** knows; a reader of the **number 10,352** does not.
That is a reason to carry the skip set with the total, which is this repo's rule
already, rather than a reason to distrust the receipt.

**And a defect found in that very line while reading it, which belongs in step 6
with the others.** The citation it prints, `deploy/perception.service:193`, does
**not** resolve to anything about `cv2`: at `origin/main` that line is
`# idle. It is off in the .example and it is off unless this file turns it on,`,
mid-paragraph about `PERCEPTION_ALLOW_APP_RESTART`. The claim it is making is
true and is stated in that file at **`:106-117`** ("THE TWO DECODERS ARE AN
OVERLAY, NOT A WORKSPACE DEPENDENCY ... opencv-python-headless 5.0.0.93") and at
**`:233`**, the `ExecStart` that carries `--with
opencv-python-headless==5.0.0.93`. The writer is
`tools/module_level_skips.py:65-66`, a hard-coded string in live code, and it is
**printed into every receipt a reader will open**. Same class as the thirteen in
0a.14 — a line-numbered citation in live printed text pointing at the wrong line —
and routed the same way: reported, not fixed here.

**One correction to how this was handed over, and it changes the consequence.**
The 34 are not arms this box *cannot* run. `Makefile:77-79`'s `test-overlay`
target runs them as `uv run --with opencv-python-headless==5.0.0.93 pytest -q
tests/rules/test_perception_sev.py` — the module is injected for that invocation —
and `tools/four_gates.sh:1451-1466` runs `make test-overlay` as the **fifth gate,
in FULL and explicitly not in LIGHT**, with its own log, its own census either
side and its own `GATE test-overlay exit N` line. `gates274a` was LIGHT, so the
fifth gate did not run. **274 is FULL by path, so 274's own receipt runs those 34
arms** — outside the `make test` collected total, in a gate of their own.

**The rule, in four parts. The first is this box's; (2), (3) and (4) are
gx10-2's.** Three are here and the fourth follows the detector subsection below,
because it only makes sense once the detector is explained:

1. **Collected is the tree's figure; passed and skipped are the box's.** A
   cross-box delta is meaningful on the first and not on the other two.
2. **That holds only while every module collects on both boxes**, and a column-0
   `importorskip` — or any module that fails to import above the arms — breaks it
   **silently**, because the arms are never offered to the runner at all.
3. **The discriminator for the broken case is a collected delta with no arm
   change.** That is the shape that otherwise reads as an unexplained delta and
   sends a reader hunting for a test that does not exist; it is the only signal
   the case gives.

**CONFIRMED BY GX10-2, and it is no longer an inference.** The question was
prompted by arithmetic: `gates269d` reconciled at exactly +10 against this box's
10,352 for 10 new arms, and had `cv2` resolved in their `make test` venv their
collected would have exceeded this box's by **34 + 10**. It did not, so the
question was put to them directly rather than left deduced. **Relayed from
gx10-2, measured on their box:** `cv2` raises `ModuleNotFoundError` there too,
and `pytest tests/rules/test_perception_sev.py --collect-only -q` prints "no
tests collected in 0.05s". Their other two column-0 instances **do** collect
(`test_perception_frame_snapshot` 11 arms, `test_shell_wsclient` 6) — the same
picture as this box. So `cv2` is the only dead one on **either** box, and the
invariance observed twice held **because both boxes lack the same module**: a
property of how the dependency is laid out, not a law about collection.

**THE 34 ARMS RUN AND PASS, with no install.** The command is in the
`importorskip`'s own reason string, and it was run rather than reasoned about.
**Measured by the orchestrator (gx10-1):** `uv run --with
opencv-python-headless==5.0.0.93 pytest tests/rules/test_perception_sev.py -p
no:randomly -q` → exit 0, **34 passed in 27.43 s**. **Relayed from gx10-2:** 34
passed in 26.50 s on their box.

**And the shared venv was not mutated by it**, which matters because that venv is
the **LIVE BRAIN's** (`/home/ryan/Repos/Hexapod/.venv`) and a `uv run` in it is a
small publish. Measured by the orchestrator, either side of the run: **5 `.pth`
files md5-identical, 129 site entries identical, manifest md5
`4df4464c7159f02973f9908ac69944a3` both times**, and `cv2` still absent from the
venv itself afterwards. gx10-2 independently checked the same five `.pth` md5s on
their box. Re-measured here afterwards, as a post-reading only — **this writer has
no before-reading of its own and says so**: the five `.pth` files are present with
md5s `7e37471b`, `aec63ca6`, `f5ca546a`, `82a187da`, `a47a5925`, and
`site-packages/cv2` does not exist (rc 2). So the ephemeral overlay is clean, and
the 34 arms are **runnable on demand on both boxes** without touching anything.

**AND DO NOT INSTALL IT — the ephemeral `--with` is the lever and installing is
the foot-gun.** The pyproject reading is gx10-2's and it checks out here.
`opencv-python-headless` is in `perception/pyproject.toml`'s **optional** extras
only, `cpu` at `:33` and `faces` at `:64`, and that file's own comment at
`:34-43` says the extras are "installed by NOTHING automatically" and spells out
why `faces` must never become a workspace dependency: `onnxruntime-gpu`
"installs over the same `onnxruntime` package directory that
`brain/pyproject.toml:15` puts in the LIVE brain's venv for Silero VAD and
bge-small, so a `uv sync` that pulled it in would break the brain's VAD at its
next start." CLAUDE.md carries the same rule at `:211-212` ("Never `uv sync
--all-extras` on a brain box"). Installing would also move that box's collected
by 34 and **break the cross-box arithmetic this section just established**. Two
independent reasons, one of them the robot's voice.

### The detector, and why 34 arms stayed dead across every receipt either box has taken

**This is the generalisable part and it is gx10-2's.** A **skipped arm is
visible**: the test gate prints skip reasons and reports the live set by count,
so a skip leaves a trace a reader can follow. **A file that never collects prints
nothing at all** — it is not in the runner's population, so there is no arm to
skip, no reason to print, and no row in any summary.

That is why **34 green arms stayed dead across every receipt either box has ever
taken** and nobody noticed. Not one of them failed. Not one of them was skipped.
They were never offered.

**It is the same shape as gx10-2's 93 finding** (0a.15): the instrument reports
on what it reached, and what it could not reach leaves no trace. There, the
VERDICT block reported confidently on a receipt from another run; here, the test
gate reports confidently on a population that is missing a file. In both cases
the output reads as complete.

**So the rule gets a fourth part, and it is the one that makes part (3)
necessary:**

4. **The broken case is invisible to the gate's own output.** A collected delta
   with no arm change is not merely *a* detector — it is the **only** detector
   available, because the gate cannot report an absence it never saw. Which is
   also the reason to compute the delta at all rather than read the total and
   move on.

**The 274 disposition.** Resolved, and by a gate that already exists — see the
retraction immediately below. **Baseline, measured by the orchestrator: the 34
pass on the current tree** (`origin/main` plus step 0a, commit `43f66b72`), so if
274 reds any of them it is 274's doing and not a pre-existing red.

### RETRACTED: THE ARMS WERE NEVER DEAD, AND THIS FILE IS THE THIRD TIME THE CLAIM HAS BEEN MADE

**This section originally stated that "34 green arms have never been run by any
receipt on either box" and put a question to Ryan on that premise. BOTH WERE
WRONG, and the question is withdrawn** — it asked him to rule on whether
receipts should cover arms his FULL receipts already cover.

`make test-overlay` (**`Makefile:77-79`**) runs exactly
`uv run --with opencv-python-headless==5.0.0.93 pytest -q tests/rules/test_perception_sev.py`,
the very command this section had proposed as new work. `tools/four_gates.sh:1455`
is `test "$MODE" = FULL || continue`, `:1458` runs that target, `:1463` records
`GATE test-overlay exit N`, and `tests/test_four_gates.py:1215` asserts that line
for a red one. `four_gates.sh:1451` says it outright: "AND NOT IN LIGHT:
`make test-overlay` is the fifth gate".

**THE ACCURATE SENTENCE, with the date that makes it true** (gx10-2's correction,
verified here): the 34 arms run as the fifth gate of **every FULL receipt taken
since 2026-10-13**, and in **no LIGHT receipt**, by the classifier's own design.
`make test-overlay` entered `four_gates.sh` at **`d4da41bb`, 2026-10-13**, whose
subject is *"task 160: the receipt prints what it did not collect, then runs it"*.
So the retraction's first draft — "every FULL receipt on either box has run all
34 arms" — is itself wrong in the other direction for any receipt before that
commit. Both overshoots came from stating a scope wider than the measurement.

**AND THE REPO HAD ALREADY SETTLED THIS, TWICE.**
`docs/results/160-gates-whose-coverage-is-invisible.md:38-42`, 2026-10-13, reads:
*"The brief was right to ask, and my proposal's wording was wrong. **"34 tests
have never run anywhere" is not true.** What is true is narrower and worse in a
different way: they have a target, the target is in no gate, and no results file
records a run of it."* Results 158 made the claim, 160 refuted it **and then
closed the gap it had documented** — which is why its title is *gates whose
coverage is invisible* — and this file made it a third time. Three results
files, one fact.

**How the error was produced, because the shape is the finding.** Three
independent confirmations that `cv2` is absent (an import, `--collect-only`
returning rc 5, the venv's own site listing), a correct reading of CLAUDE.md's
column-0 `importorskip` rule, and a peer confirming the same on their box — and
**not one grep of the `Makefile` for a target naming that file.** Every
instrument run was sound and not one of them had the question's subject. The
peer's and this box's agreement corroborated nothing, because the command each
of us "found" came from the `importorskip`'s own reason string, which is also
where the make target got it: two readers sharing one source. It is the same
fault as section 0a.2's — a conclusion drawn from a surface that was never
read — and it is the second time in this one session that the repo held the
answer in a line nobody had opened.

**What survives, and it is gx10-2's:** an uncollected file leaves no trace in the
gate's own output, so a skipped ARM is visible and a file that never collects is
not. That is exactly why the overlay gate was invisible from `make test`'s
output, and results 160 built an entire task on it. It does not license the
conclusion drawn from it here. The census of column-0 `importorskip` modules with
each one's resolve verdict on the box, in the receipt line, is ruled into 280.

**The box-specific line, which is a property of THIS BOX and not of the tree**
(`gates274a/gates/test.log:1199`):

```
tokenizers: 5 declared, 2 resolved, 3 skipped by name on this box
  (Qwen/Qwen3.5-4B, unsloth/Qwen3.6-35B-A3B-NVFP4, unsloth/Qwen3.8-27B-NVFP4)
```

gx10-2 resolves 4 and skips 1 (relayed from gx10-2). The line is quoted with its
box named because a figure that differs between the boxes is not a figure about
the tree, and a detection floor does not travel between boxes.

**Censuses** `foreign=0` throughout, with one `census during test: foreign=0
matched=2 own-cgroup=2` whose two matches are this receipt's own `uv run pytest`
and its `pytest -q` child, named on the `MIDGATE-OWN` lines with `etimes=2`. The
`MIDGATE PASS` line says why that matters: the receipt's own pytest was SEEN by
the tracked matcher, so the bracket zeros are readings and not arithmetic.

**The arm, and 273's carrier working for a second consecutive receipt.**

| quantity | epoch | ISO |
| --- | --- | --- |
| `ExecMainStartTimestamp` (unit start) | 1792905172 | **2026-10-25T05:12:52Z** |
| unit deadline (`ceiling=5100`) | 1792910272 | 2026-10-25T06:37:52Z |
| ref expiry (`margin=120`) | 1792910392 | 2026-10-25T06:39:52Z |

```
WINDOW RELEASED  refs/push-take/receipt-gx10-1-1792910270
ARM_WATCHER WINDOW ref=refs/push-take/receipt-gx10-1-1792910392 ...
ARM_WATCHER WINDOW carrier=refs/push-take/receipt-gx10-1-1792910392 (273: the arm
  re-stamped the window onto the deadline of the unit itself; the ExecStopPost was
  baked with refs/push-take/receipt-gx10-1-1792910270)
ARM_WATCHER DONE unit=gates274a result=success exit=exited status=0 at=2026-10-25T05:24:41Z
WINDOW HELD TO ITS CEILING  refs/push-take/receipt-done-gx10-1-1792910392
```

The ref the pre-273 arm would have given this receipt expired at `06:37:50Z`,
**2 s before the unit it guards**; the carrier moved it to `06:39:52Z`. 273's
repair and its carrier working on a second receipt, visible in the artefact.

**LIGHT took no Tier A outage**, and the line says what that is and is not:

```
  cost: NO OUTAGE TAKEN. The window is [stop, serve line]; a LIGHT receipt has
  no stop and no serve line, so there is no window to cost. NOT ZERO -- not
  measured, because nothing was taken away. Tier A served throughout.
```

**AND THIS IS THE HONEST LIMIT OF THIS RECEIPT: a LIGHT receipt never stops the
engine, so `gates274a` did not exercise the repaired serve wait at all.** It never
called `start_engine`; the log says `NO OUTAGE TO END` and `engine=na`. What the
receipt certifies is that the suite is green over the repair, and the five new
arms exercise the repair with stubs. **274's own FULL receipt is the first live
end-to-end exercise of the repaired path**, and the whole reason step 0a landed
first is that the path 274's receipt is about to run was broken.

## 0a.12 The push

Measured by the orchestrator, recorded beside the receipt:
`43f66b72e8217d6558c449abad0a79dd6f04a539`, tree
`e1b5513824fe7fd10d0db76063513b7204dca8f1`, base `3dd1038a`, pushed
**2026-10-25T05:31:35Z** via `tools/push_gate.sh --push`, **PUSH EXIT 0**. The
gate crossed this box's own green receipt window
`refs/push-take/receipt-done-gx10-1-1792910392` for the push and released it, then
took and released `refs/push-take/gx10-1-1792907189` (expiry
`2026-10-25T05:46:29Z`) for its own 900 s hold. `origin/main` is `43f66b72`,
confirmed here by `git fetch` and `git rev-parse origin/main`.

---

## 0a.13 Receipt mode, and a structural gap one level up (ruled into 274 step 6)

`tools/receipt_mode.py` on this diff, quoted from the receipt header:

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test
  infrastructure, and nothing collected only by test-overlay
span: 2 path(s) (origin/main..HEAD)
```

exit 0. The classification is correct on the list as the list stands — and the
list is the finding.

`SHARED_INFRA` (`tools/receipt_mode.py:81-87`) holds `tests/conftest.py`,
`tools/pytest_clock_shift`, `pyproject.toml`, `Makefile` and **`tools/four_gates.sh`**,
the last of those on the module's own stated ground (`:29-34`, rule 3): "a
receipt script cannot certify a change to itself under its own reduced mode". It
does **not** hold `tools/window_receipt.sh`.

So the script that **stops the engine, pays for the window and arms the restore
guard** certified a change to itself under the reduced mode. That is rule 3's own
hazard one level up, and it is not a near miss: the change step 0a made is to the
engine-restart path, and LIGHT is precisely the mode that never runs it (0a.11).

**Planning ruled `window_receipt.sh` joins `SHARED_INFRA` in 274 step 6**, on the
list's own stated ground — explicitly not a question for Ryan, because it is the
existing rule applied one level up rather than a new rule. FULL is already 274's
mode, so it costs 274 nothing. Relayed against bridge id `9f65cc0f`, and since
**LANDED** in 274's brief at `origin/main` as item (2) of the amendment of
**2026-10-25 05:14Z**, on the same stated ground (see 0a.16
item 6 on what that identifier is and is not).

---

## 0a.14 THIRTEEN moved citations in live code, not twelve (ruled into 274 step 6, not fixed here)

The diff moves line-numbered citations of `window_receipt.sh` that live in other
files' code and comments. Each mapping below was verified **here** by locating the
cited line's content in both revisions, not by arithmetic on the diff.

| cited span | now at | cited from |
| --- | --- | --- |
| `:24` | `:24` **unchanged** | `arm_watcher.sh:940` |
| `:78` | `:78` **unchanged** | `test_arm_watcher.py:789`, `test_four_gates.py:4149`, `test_window_receipt.py:366`, `:499`, and `window_receipt.sh:34` itself |
| `:272-273` | **`:303-304`** | `four_gates.sh:1205`, `push_gate.sh:986` |
| `:351` | **`:382`** | `arm_watcher.sh:215` (printed exemption-table text) |
| `:498-502` | **`:589-593`** | `four_gates.sh:876` |
| `:512-528` | **`:603-619`** | `four_gates.sh:854` |
| `:521-528` | **`:612-619`** | `test_four_gates.py:3957` |
| `:567` | **`:676`** | `four_gates.sh:661`, `test_four_gates.py:4310` |
| `:572` | **`:681`** | `four_gates.sh:699`, `test_four_gates.py:4331`, `:4504` |
| `:593` | **GONE** — the behaviour is now at `:719` | `arm_watcher.sh:215` |
| **`:711`** | **`:846`** | **`arm_watcher.sh:1165`** |

**That last row was not in the list handed to this writer, and it is the
thirteenth citation site.** `arm_watcher.sh:1164-1166` reads "**THE REAL
DISCRIMINATOR IS THE RECEIPT'S OWN LAST LINE**, which `window_receipt.sh:711`
writes as `######## DONE (mode=<m> four_gates=<N> engine=<N>)`". Pre-fix `:711`
was that `log` line and was the file's last line; post-fix `:711` is
`disarm_guard` inside the dispatch, and the DONE line is `:846`. So a citation
naming the arm watcher's own green/red discriminator now points at an unrelated
statement. Counting sites rather than spans: **13 moved, one of them pointing at
a line that no longer exists at all.**

**`arm_watcher.sh:215` is the one to land first.** It is a live exemption-table
row whose text is **printed to a reader** during every arm, it carries **two**
citations, and one of the two (`:593`) no longer exists in the file. A reader is
being handed a line number to go and look at.

274's brief at `origin/main` says **twelve** (the amendment of 2026-10-25 05:14Z,
item 3: "moves the twelve line-numbered citations of `window_receipt.sh` in live
code ... the one naming a line that no longer exists first"). Counted here it is
thirteen, and the thirteenth is the one in `arm_watcher.sh:1165`. Whoever lands
step 6 should work from the table above and not from the count.

**Not fixed here, and the reason is the test clause.** Fixing them means editing
`tools/four_gates.sh`, `tools/arm_watcher.sh` and `tools/push_gate.sh`, and the
test clause would then require running those whole files' suites — which means
running `four_gates.sh`, which the build brief forbade. Reported, routed, and
named rather than quietly carried.

Dated results files (`docs/results/193`, `209`, and others) also carry
`:272-273`. They are **deliberately left alone**, as logs of what was true when
written — the same decision section 0a.4 makes about 273's `--tail` figures.

---

## 0a.15 gx10-2's 93 FINDING: ONE MISSING ASSERTION, and the comment whose own argument it falsifies

**Attribution, and it is not one voice.** gx10-2 **originated** the finding: their
`gates269b` voided at 93 and they read their own log. The orchestrator on gx10-1
**verified the mechanism in source** and added the `RMODE` read. gx10-2 then took
it to the **root cause** and found the `:611-616` witness argument, and they are
right.

**Relayed from gx10-2.** On a 93 the output-directory refusal fires **before any
gate writes**, so `receipt.txt` is never replaced and the `######## VERDICT`
block printed the LEFTOVER receipt of the previous run verbatim — `HEAD 311f167d`,
`TREE 725d2148` — while line 15 of the same log carried the tree actually under
test. Their `gates269b` voided at 93 because they handed `window_receipt.sh` the
flat `~/bench-archive/269`, which already held `gates269`'s artefacts (their own
argument, not the refusal); `gates269` itself had voided at 97 on their own
still-running background pytest, 2 pids at `etimes=401`.

**Verified in source on this box, not taken on their word.** At origin/main
(`43f66b72`): `R="$OUT/gates/receipt.txt"` at **`:728`**, read under `[ -f "$R" ]`
at `:729`. A 93 fires BECAUSE `<OUT>/gates` is occupied, so the leftover file is
the very thing that makes that test true. `stat -c %s "$R"` at `:734` then reports
a plausible byte count beside it.

**And the root cause is wider than "the tree id is wrong", and wider than "two
reads are wrong".** `:735` greps `^GATE |sum-of-exits|^TREE|^HEAD|dirty-lines|^VOID|^  CENSUS-PROC|^census`
out of `$R` and prints it indented. `:744` reads `RMODE` out of the **same** `$R`
and compares it against this run's `$MODE` at `:745`. **Nothing anywhere asserts
that `$R` is this run's file.** So on a 93 it is not the tree id that is wrong and
it is not two reads that are wrong: **every line the VERDICT block prints is the
previous run's.** One missing assertion, not a list of affected reads — and that
is the statement, because a list invites fixing the items on it.

What the two reads then do, each in its own register:

- The **tree id beside the verdict** is CLAUDE.md's own discriminator for telling
  an unchanged red from a real one. On a 93 it names the wrong tree, so the
  discriminator reports agreement between two different trees.
- The **mode check** exists to catch a window paid for under one classification
  and certified under another. On a 93 it can print "mode agrees: this wrapper
  and the receipt header both say LIGHT" about a different run entirely, or
  invent a MODE DISAGREEMENT between two runs that never disagreed.

**The sharpest part, and it is gx10-2's.** The comment at `:737-743` argues that
the mode line is a **WITNESS** precisely *because* it is downstream of
`four_gates.sh`'s own decision: "The header line is downstream of THEIR decision,
so it is a witness; printing `$MODE` twice would not be." **That argument is
correct, and it names the one property the line loses the moment the file belongs
to another run.** A witness is only a witness to the event it was present at. So
the guard's own stated justification is falsified by the exact case it fails in:
the comment is right about the mechanism and **silent about its precondition**.
That is the `a-comment-that-prescribes-the-report` family in its quietest form —
prose that is true, that a later reader will rely on, and whose subject can go
absent without a word of the prose changing.

**Ruled fix shape** (planning, bridge id `e61777b5`, and since **LANDED** in 274's
brief at `origin/main` as the amendment of **2026-10-25 05:17Z**, which carries
`tools/window_receipt.sh:727-742` with "verify this" against it — that span does
resolve at origin/main, and the amendment records the orchestrator's framing
rather than gx10-2's root cause, so the single-missing-assertion statement above
is this file's addition to it), into 274 step 6: assert the
receipt's own `^TREE` against this run's tree **before quoting anything from it**,
say "NOT this run's" on a difference, with a test that plants a stale receipt
under a 93. A **content** assertion, not a status one, and **not** an mtime
inference — an mtime is a fact about when a file was written and the question is
whose run wrote it.

**Bound the defect honestly.** `gates274a`'s own VERDICT block printed the
**CORRECT** tree and HEAD (`TREE e1b55138`, `HEAD 43f66b72`, both matching line
15's `######## tree ... HEAD ...`), and its `mode agrees` line is about its own
receipt, because its output directory `~/bench-archive/274a` was fresh. **The
defect is specific to the occupied-directory path**, and saying so is part of the
finding rather than a softening of it.

---

## 0a.16 Corrections to the record, and to what this writer was handed

### The orchestrator's own faults, in its own words

1. **"`--since` returns zero on this container in every form."** Wrong in the
   forms it had not tested, and stated to planning and to gx10-2 **before**
   testing them. The build agent caught it. The conclusion survived; the premise
   did not. A conclusion that is right for an unmeasured reason is not yet owned,
   and this one had already travelled to two other sessions.
2. **Bundled a `sudo -n ls` of the root-only `.LogPath` into a probe.** Denied by
   the harness classifier, and outside RYAN-DECISIONS 110's narrow grant
   regardless. Reported and dropped, not worked around — but it should not have
   been in the command.
3. **A take-watcher whose pattern was narrower than its population.** It grepped
   `receipt-gx10-2-` and printed "ORIGIN FREE" when gx10-2's ref had been
   re-stamped by 240(b) to `receipt-done-gx10-2-` — a different string for the
   same hold. Origin was **not** free: `push_gate.sh` refuses the other box's
   `done-` ref with "the other box's receipt came back GREEN and holds origin for
   its push". It was caught by reading the gate before acting on the signal, not
   by the instrument. The `print-what-the-pattern-matched` family, in the
   orchestrator's own instrument, on the same night it wrote a brief about an
   instrument's coverage.
4. **`pgrep -a -u ryan python` returned 0 while a receipt was running pytest.**
   `comm`-exact matching cannot see `python3` or `uv`, so the 0 was a reading
   about the pattern and not about the box. Nothing was drawn from it. It is
   recorded because an unvalidated 0 that happens to be harmless is the same
   instrument as one that is not.
5. **The 93 finding was framed one level short, twice.** The first framing was
   "the tree id is wrong"; the second, after adding the `RMODE` read, was "the fix
   covers the whole VERDICT block, not just the tree id". Both are still lists of
   affected reads. **The real statement is that the block needs ONE assertion
   about whose file it is reading**, and it was gx10-2 who got there. Enumerating
   the symptoms of a missing precondition is not the same as naming it, and a list
   invites a fix per item.

### Figures and citations handed to this writer that did not survive being read

6. **The defect's line numbers were labelled `origin/main` and belong to
   `3dd1038a`.** `origin/main` moved to `43f66b72` when step 0a was pushed at
   05:31:35Z, and its `tools/window_receipt.sh` is the 846-line **post-fix** file.
   `:363`, `:372`, `:374`, `:381-383`, `:384` and `:657-666` are the **pre-fix**
   file at `3dd1038a`, where all six resolve exactly. Section 0a.2 cites them that
   way. This is `a-citation-right-when-written-moved-by-another-commit` with the
   shortest possible fuse: the moving commit was the one the citations were
   written about.
7. **The brief's own citation is wrong, and it was never right.** 274's step 0a
   amendment (brief line 58) cites **`:375`** for `[[ "$last" > "$started" ]]`. It
   is **`:374`**; `:375` is the first line of the comment inside the fresh branch.
   The amendment's other three citations (`:372` the unbounded read, `:384` the
   `return 5`, `:666` "THIS WINDOW IS STILL OPEN") all resolve exactly in the
   pre-fix file. This is the same off-by-one the orchestrator made in 273's
   reading of this file, and it propagated from there into the brief. **A citation
   right when written and wrong one commit later is one fault family; a citation
   that was never right is another, and this is the second.**
8. **gx10-2's relayed line numbers for the 93 finding are in the pre-fix file's
   numbering, and one is off by one even there.** Checked against origin/main as
   instructed, where none of the three resolves:

   | relayed | pre-fix (`3dd1038a`) | origin/main (`43f66b72`) |
   | --- | --- | --- |
   | `:609`, the `^TREE`/`^HEAD`/`^GATE`/`sum-of-exits` grep | it is **`:608`**; `:609` is the `^(FAILED\|ERROR)` grep over the gate logs | **`:735`** |
   | `:611-616`, the witness argument | the comment is **`:610-616`** | **`:737-743`** |
   | `:617`, the `RMODE` read | **`:617`**, exactly | **`:744`** |

   Section 0a.15 cites origin/main throughout. The two relayed spans and the
   orchestrator's own span for the same block (`:727-742`, which does resolve at
   origin/main) were in **two different files' numbering in one message**, which
   is the provenance hazard itself and not a clerical one: both sets read as
   plausible and neither carries its revision.
9. **Four spans handed to this writer start or end a line or two off**, and the
   exact ones are used in 0a.6 and 0a.7: the `cd`-abort repair is `:641-652`
   (given as `:641-651`); the three-branch dispatch is `:710-720` with its comment
   at `:702-709` (given as `:706-721`, which starts mid-comment and ends on the
   outer `else`); the `COST_END_KIND` split is `:797-801` with its comment at
   `:793-796` (given as `:795-801`); `SHARED_INFRA` is `:81-87` (given as
   `:81-86`, which stops before the closing paren). `record_check.py`'s check is
   `:217-228` (given as `:218-228`, the docstring's first line), and
   `tests/test_window_receipt.py`'s helper block is `:340-355` with `SERVE_TEXT`
   at `:342` (given as `:342-357`, whose last two lines are blank).
10. **The assert in the ruling's mandated test is at `:1138`, not `:1123`.**
    `:1123-1125` is the **docstring** recording the pre-fix red; the assertion
    that failed is `:1138`. The quoted failure text is correct.
11. **The test file's line count was handed over as 1213 (+257); it is 1234.**
    `983 → 1234` is **+251 net**, which is 254 insertions and 3 deletions
    (`git diff --numstat`). 257 is the *changed-line* total for that file, which
    is insertions **plus** deletions. The same conflation is in the script's
    figure: `711 → 846` is +135 net (141 insertions, 6 deletions), not +147. The
    reconciliation closes exactly: 254 + 141 = 395 insertions and 3 + 6 = 9
    deletions, matching `2 files changed, 395 insertions(+), 9 deletions(-)`.
12. **Ten mutations were reported; the matrix holds nine**, M1 through M9, and
    there is **no M10**. The amended pre-existing arm of 0a.10 is reddened by
    **M5**, not by M10. Section 0a.9 reproduces the matrix as it stands. The claim
    the table is entitled to — every new arm red under at least one mutation —
    holds on nine.
13. **`9f65cc0f` and `e61777b5` do not resolve as git revisions in this
    repository** (`git cat-file -t` → `Not a valid object name`, after a fetch),
    and nothing on this box resolves them except this writer's own transcript of
    the message that carried them. They are bridge message ids, which is an
    address for a ruling, and they are recorded as such in 0a.13 and 0a.15 rather
    than as commits. **But both rulings have since LANDED and are therefore
    checkable after all**, which is the thing to go and look for before recording
    a ruling as relayed: 274's brief at `origin/main` carries the deviation and
    the `SHARED_INFRA` addition as the amendment of 2026-10-25 **05:14Z** and the
    93 fix shape as the amendment of **05:17Z**. Sections 0a.3, 0a.13 and 0a.15
    cite the amendments as the record and the bridge ids as the address. A cited
    brief is checked for whether it has landed; this one had, twenty minutes
    before this file was written.

---

## 0a.17 What step 0a does NOT do, and the state that would change each number

- **The coverage assertion is ONE-SIDED, and this is measured rather than
  reasoned.** `:447` asserts that the read reaches **forward** to this start
  (`newest >= started`). It does **not** assert that the read reaches **back** to
  it (`oldest <= started`). Re-measured here at 05:35Z against the live container
  (`started` = `18:21:18Z`, eleven hours earlier): `--tail 3000` returns 3,000
  entries, `oldest 2026-10-24T22:30:07Z`, `newest 2026-10-25T05:35:01Z`, and
  **zero** serve lines. Run against that read, the repaired wait would find
  coverage HOLDING (newest is after the start), find no fresh serve line, and
  return **rc 5** — printing "coverage HELD ... this IS a reading about the
  engine" over a read that does not contain the start's serve line at all. So the
  comment's claim at `:180-181`, that "a bound that turns out to be too small
  reads as UNMEASURABLE -- never as a verdict about the engine", holds in the
  forward direction only and is wider than what the code asserts.
  **The operational exposure today is nil and bounded as such**: `start_engine`
  reads the log within seconds to at most 15 minutes of the `docker start` it just
  performed, and the measured need in that span is 253 entries against a bound of
  3000. The exposure needs a 11.9× rise in start-up log verbosity. The exact
  discriminator, for whoever closes it, is `oldest <= started`; `nlog < N` is a
  cheaper sufficient one, since a read that returned fewer entries than it asked
  for was not truncated.
- **34 perception-severity arms were not collected by this receipt** and are not
  in its 10,352 (`tests/rules/test_perception_sev.py:81`, `cv2` absent in this
  box's venv, re-measured here). They run in FULL's fifth gate, which LIGHT does
  not run. The state that would change this is `cv2` in the workspace venv, which
  `deploy/perception.service:106-117` and `:233` deliberately keep out (it is an
  overlay, not a workspace dependency) — and installing it is refused for two
  reasons, one of them the brain's VAD. **274 needs no cross-box step for this:**
  the 34 run and pass ephemerally on both boxes and the baseline is green on
  `43f66b72`. What is left open is Ryan's: whether a receipt should certify them
  at all. Section 0a.11 carries all of it, with the detector and the stale
  citation found in the receipt's own skip line.
- **`gates274a` did not exercise the repaired path.** It is LIGHT; it never called
  `start_engine` (`engine=na`). The arms exercise the path with stubs. 274's FULL
  receipt is the first live exercise (0a.11), and this entry is here so that
  nobody reads a green LIGHT receipt as evidence about the restart.
- **N = 3000 is not a maximum and no maximum is published.** The readable boundary
  was 14,971 / ≥15,000 / **15,113** at three readings inside one hour (0a.4). The
  state that would change the derivation is the engine's start-up verbosity; the
  state that would change the boundary is anything that touches the container's
  log file, which is root-only.
- **The cause of the `--since` blindness and of the `--tail` cliff is NOT
  established.** `.LogPath` needs sudo. The code says so where it matters and
  guesses nothing, and neither does this file.
- **Twelve of the thirteen moved citations still point at the wrong lines**, and
  one points at a line that is gone (0a.14). Routed to step 6. So does
  `tools/module_level_skips.py:65-66`'s `deploy/perception.service:193`, which
  every receipt prints (0a.11).
- **`window_receipt.sh` is still absent from `SHARED_INFRA`** (0a.13). Routed to
  step 6, where it costs nothing because 274 is FULL.
- **The 93 defect is unfixed** (0a.15). Routed to step 6.
- **No audit row moved** and `personality.md` is untouched by step 0a. Row 2.1
  moves with 274's steps 0 through 3.

---

## 0a.18 The closing reading: a tool's verdict is about its own subject

Three findings came out of one night and they are not three.

Step 0a split rc 5 from rc 6 because a verdict about the **LOG READER** was
printing as a verdict about the **ENGINE** — and not hypothetically: on this box,
today, the unbounded read could not see the running container's start at all, so
the sentence a FULL receipt would have printed was about an engine the instrument
had no reading of. gx10-2's 93 is a verdict about the **WRONG TREE**, and by the
root cause they found it is not the tree id alone: with no assertion about whose
file is open, **every line** the VERDICT block prints is another run's. And the
amended pre-existing arm was a verdict about an **engine** drawn from a log that
contained nothing about it — the conflation sitting inside the suite that was
supposed to pin the behaviour, green for as long as it had existed.

One proposition: **a tool's verdict is about its own subject, and it is entitled
to no other.** The three failures differ only in which subject went absent — the
engine, the run, the engine again — and in each case the instrument stayed
confident, because nothing in any of the three printed the one fact that would
have shown the subject missing: the denominator of its own reading.

The two halves close on each other. **The tree id beside the verdict is
CLAUDE.md's own discriminator for telling an unchanged red from a real one** — the
line you check when a gate comes back red twice and you need to know whether
anything moved. That is the exact line the 93 defect falsifies, and it falsifies
it silently, with a plausible byte count printed next to it. An instrument that
has lost its subject does not read as broken. It reads as an answer.

Which is why the shape of this repair is not a better comparison but a
**coverage line inside the verdict sentence**, and a return code whose message
names the reader. Not so that the tool is right more often — so that when it is
not reading its subject, it says so in the sentence a reader will actually see.

---

# 0. The per-row truth

PENDING.

# 1. The false recovery, by the production path

PENDING.

# 2. The eight unclosed outages

PENDING.

# 3. `blind_for_s`

PENDING.

# 4. Replays and the ordered restart

PENDING.

# 5. The before/after census, and row 2.1

PENDING.

# 6. The routed items

PENDING — carries: `window_receipt.sh` into `SHARED_INFRA` (0a.13), the thirteen
moved citations (0a.14), gx10-2's 93 finding (0a.15), and the `object.leave`
comments against their docstring (the brief's 20:47Z amendment, results 277
section 6).
