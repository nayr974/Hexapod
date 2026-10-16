# Results 208: a social run still dies on its own speech hold after the 2026-10-13 fix

Brief: `docs/tasks/208-a-social-run-still-dies-on-its-own-speech-hold.md` (the
planning session, 2026-10-16), with a mid-read sharpening from the orchestrator
relayed at ~16:0xZ (`tool_iterations > 0` on the 18, plus a demand for the base
rate) which this section answers in §5.
Box: gx10-1 for section 1 (the store, read-only) — gx10-2 builds and adds the
later sections.
Author: gx10-1, 2026-10-16.

**Serves `docs/architecture/personality.md` section 3.6** ("L4 words with caps;
the proactive submitter"). **No row of `personality.md` moved by this section
and none should yet**: the brief puts the dated 3.6 note at step 4's publish,
after gx10-2's fix is green and restarted. Section 14's `Dated 2026-10-16` line
is left exactly as 202's push left it.

**PROVENANCE.** Every figure is marked. *(measured here)* = measured by me in
this session against the live store, read-only, with the query printed beside
it. *(established)* = carried in from the brief's §Why, i.e. the orchestrator's
own reads at 15:5xZ and 16:1xZ — **not re-laundered into a fresh measurement**,
though §2 says which of them I sanity-checked and which changed under me.
*(source read)* = read by me in the live tree `/home/ryan/Repos/Hexapod` (never
written to) at the commit the running brain names. *(gx10-2, relayed)* = their
tree read, relayed through the orchestrator, **not verified by me** unless a
line says I verified it.

Store access throughout:
`sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)`.
**Kinds and counts; no text.** No transcript, clause, scene, intent, agenda id,
agenda subject, `Item.ident()` or coordinate appears below, by construction: the
only free-text value printed anywhere in this section is `runs.error`, which is
the gateway's own generated string, and the only identifiers are run ids,
session ids, commit hashes, stamps and key NAMES.

## 1. What this section claims

1. The split is datable **exactly**, without inference from a commit stamp,
   because the `brain_started` ledger row **carries the commit it imported**.
   The first restart carrying f79bf1c5 is **2026-10-13T05:33:58.876Z** (§2).
2. **Exactly one** of the 18 self-held social runs is after it:
   `rd9d19c72d90b`, 2026-10-16T07:39:07.707Z (§3).
3. **The brief's candidate is SUPPORTED on that one run, and REFUTED as a
   description of the 18** (§4, §5). That run made **2 tool calls**; the other
   17 made **0**. The orchestrator's widened prediction — that all 18 carry
   `tool_iterations > 0` — is **refuted 17 times out of 18**, and the two
   populations are two different faults wearing one error string.
4. Tool-calling is **not** a near-universal property that would explain
   nothing: the base rate among social runs is **2 of 161** (§5).
5. **The population grew by one while I was reading it**, and the 27th row is
   NOT one of the 18 (§6). It is a hold with **no owner named at all** — a
   third shape, and plausibly the `SpeechHold.admission` hazard the brief
   carries from gx10-2.
6. **One query does not reconcile 17/18 against 16** (§8). I stopped, as the
   brief directs.
7. Two instruments the brief asked me to read do not exist or do not measure
   what their names say (§7). Said as ABSENT and as a mislabel, not as zeros.

It does **not** propose the fix as decided, build anything, run any test, or
claim the receipt or the publish. No file in `/home/ryan/Repos/Hexapod` was
written. Nothing was restarted.

## 2. Dating the split, and it does not need the commit stamp

**The instrument records it.** `brain_started` is a ledger row whose key census
*(measured here)* is:

```sql
select distinct j.key from ledger, json_each(ledger.json) j
 where json_extract(ledger.json,'$.event')='brain_started' and ts > '2026-10-10';
```

→ `agrees, agrees_reason, brain_version, branch, commit, commit_source,
disk_snapshot, engine, engine_snapshot_source, event, git_error, lock, pid,
repo, tree_dirty, tree_dirty_paths, tree_verified, ts`.

`commit_source` on every such row reads *(measured here)*: **"git rev-parse HEAD
in the tree this module was imported from, read at start"**. So the restart's
own row says which commit the running brain's source came from, and the split
needs no argument from the commit's timestamp.

155 `brain_started` rows all-time, all `writer='brain.app'`, all
`source='gateway'` *(measured here)*:

```sql
select writer, source, count(*) from ledger
 where json_extract(json,'$.event')='brain_started' group by 1,2;
```

**The boundary.** For every restart from 2026-10-12 on I took the row's commit
and asked git whether f79bf1c5 is its ancestor *(measured here)*:

```sql
select ts, substr(json_extract(json,'$.commit'),1,12),
       json_extract(json,'$.tree_dirty'), json_extract(json,'$.pid')
  from ledger where json_extract(json,'$.event')='brain_started'
   and ts>='2026-10-12' order by ts;
```

then, per row, in the live tree: `git merge-base --is-ancestor f79bf1c5 <commit>`.

| restart (ts) | commit | carries f79bf1c5 | `tree_dirty` |
| --- | --- | --- | --- |
| 2026-10-13T00:56:19.198Z | `df2835e1f0f6` | no | 0 |
| 2026-10-13T03:07:25.186Z | `0738fcc52082` | **no** | 0 |
| **2026-10-13T05:33:58.876Z** | **`f79bf1c5bf0a`** | **YES** | **0** |
| 2026-10-13T13:20:51.806Z | `5206d59adbab` | yes | 0 |
| … 24 further restarts to 2026-10-16T11:36:02.609Z | | all yes | mixed |

**The split restart is 2026-10-13T05:33:58.876Z**, pid 631945, and its commit is
f79bf1c5 *itself*, not a descendant. Every one of the 24 later restarts carries
it; the restart immediately before does not. *(measured here)*

**A correction to the brief's stamp.** The brief gives the commit as
"committed 2026-10-13T04:33:47+00:00". That is the **author** date. `git log -1
--format='author=%aI committer=%cI' f79bf1c5` *(source read)* gives
`author=2026-10-13T04:33:47+00:00 committer=2026-10-13T05:33:26+00:00` — one
hour apart. The split restart is **32 seconds after the committer date**, not
62 minutes after it. This changes nothing about the verdict (the restart's own
row names the hash) but it does change the brief's remark that
`r6c9cee5be8a9` at 04:31:20.555Z is "2.4 minutes BEFORE that commit's stamp":
measured against the committer date it is **62.1 minutes** before, and against
the restart that carried the code, **62.6 minutes** before. It is pre-fix on
every reading.

### Residual uncertainty, stated

- **What `tree_dirty` can and cannot rule out.** The split row reads
  `tree_dirty=0`, so the live tree had no uncommitted modification at import,
  which rules out the one scenario that would matter — f79bf1c5's hunks locally
  reverted while HEAD still named it. **But 18 of the 28 restarts from
  2026-10-12 on read `tree_dirty=1`**, and for those the imported source could
  differ from the commit named on the same row. *This does not touch the
  verdict*: both post-fix subjects' serving processes read `tree_dirty=0` (§3).
- **`tree_verified` is 0 on every row in the window** *(measured here)*. I did
  not read what writes it, so I do not know whether 0 means "checked and not
  verified" or "not checked". **Treated as UNMEASURED, not as a negative.**
- **Nothing in the store proves file CONTENT**, only the tree's HEAD and dirty
  flag at process start. `tree_dirty` is the only check that exists and it
  reads 0 where it matters.
- **The boundary is not load-bearing anyway.** §3 identifies each subject's
  serving process directly, so the verdict rests on "this run's own process
  imported a commit containing the fix", not on a date comparison.

## 3. Of the 18, how many are after that restart: ONE

```sql
with w as (
  select run_id,
         min(case when state='PENDING' then ts end) as pend,
         min(case when state='ERROR'   then ts end) as err
    from runs where run_id in (…the five subjects…) group by run_id)
select w.run_id, w.pend, w.err,
 (select count(*) from ledger l
   where json_extract(l.json,'$.event')='brain_started'
     and l.ts > w.pend and l.ts < w.err) as restarts_between,
 (select substr(json_extract(l.json,'$.commit'),1,12)||' @ '||l.ts
    from ledger l where json_extract(l.json,'$.event')='brain_started'
     and l.ts <= w.pend order by l.ts desc limit 1) as serving_process
 from w order by w.pend;
```

**Post-fix: 1 of 18** *(measured here)*.

| run_id | ERROR ts | serving process (its own `brain_started`) | that commit carries f79bf1c5 | `tree_dirty` | restart between PENDING and ERROR |
| --- | --- | --- | --- | --- | --- |
| `rd9d19c72d90b` | 2026-10-16T07:39:07.707Z | `7c7ab1a98da0` @ 2026-10-16T02:11:50.155Z | **yes** | 0 | **0** |

**Pre-fix: 17 of 18**, the newest three taken as the brief's controls:

| run_id | ERROR ts | serving process | carries fix | restart between PENDING and ERROR |
| --- | --- | --- | --- | --- |
| `r17c29d221d68` | 2026-10-12T23:26:23.686Z | `ee1da7d1f84a` @ 2026-10-12T22:40:00.387Z | no | 0 |
| `re13198179440` | 2026-10-13T03:35:08.204Z | `0738fcc52082` @ 2026-10-13T03:07:25.186Z | no | 0 |
| `r6c9cee5be8a9` | 2026-10-13T04:31:20.555Z | `0738fcc52082` @ 2026-10-13T03:07:25.186Z | no | 0 |

**No restart sits between any subject's PENDING and its ERROR** — zero for all
five runs read, including the 27th of §6. So **none of these is "a hold that
outlived a process"**, and that different fault is excluded by measurement
rather than by assumption. *(measured here)*

I did **not** need to assume which process served the 07:39:07.707Z row, as the
brief warned: it is the one started 2026-10-16T02:11:50.155Z, and the only
`brain_started` row later than that before the row is **none** (the next is
09:51:41.731Z). *(measured here)*

## 4. The five subjects, column by column

### 4.1 `decode_pacing`'s `requests` — and the figure is NOT a request count

Census first. `decode_pacing` is `writer='brain.turn'`,
`json_extract(json,'$.event')='decode_pacing'`, **3,988 rows**, and `requests`
is non-null on **3,960 of them** *(measured here)*:

```sql
select j.key, count(*) from ledger, json_each(ledger.json) j
 where ledger.writer='brain.turn'
   and json_extract(ledger.json,'$.event')='decode_pacing' group by 1 order by 2 desc;
```

Value census over the 3,960: `1` → 1,644, `2` → 2,316, null → 28
*(measured here)*.

**The label is not the arithmetic.** `engine.py:5242` *(source read)* writes
`"requests": run.bursts`, and the engine keeps a **separate** counter
`run.requests_sent` (incremented at `:3907` and `:3940`). So the field named
`requests` on this row is the **burst count**, not the number of gateway
requests the run sent. The post-fix run sent **three** gateway requests (two
logged, one held and unlogged — §7) and this field reads **1**. Reported as the
brief asked, with the mislabel stated.

| run_id | `requests` (= `run.bursts`) | `bursts` | `mode` | `hold_s` | `hold_release` | `abort_used` | `head_end` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `r17c29d221d68` (pre) | 2 | 2 | `first_clause_hold` | 0.609 | `audio_sent` | 1 | — |
| `re13198179440` (pre) | 2 | 2 | `first_clause_hold` | 0.508 | `audio_sent` | 1 | — |
| `r6c9cee5be8a9` (pre) | 2 | 2 | `first_clause_hold` | 0.500 | `audio_sent` | 1 | — |
| **`rd9d19c72d90b` (post)** | **1** | **1** | `first_clause_hold` | **0.0** | **`""`** | 0 | `false` |
| `r2218fbfb29ab` (§6) | **NO ROW** | — | — | — | — | — | — |

**A second instrument says "tool turn" independently.** `engine.py:3060-3072`
*(source read)* documents this exact triple as the signature of a request that
ended in `tool_calls`: *"both tool turns of 2026-09-19 show `requests: 1,
hold_s: 0.0, hold_release: ""` and `head_end: false`"* — because a request that
ends in `tool_calls` "returns above that hold and goes to `_tool_loop`, so the
hold never armed". `rd9d19c72d90b` matches that signature on all four fields;
the three controls match the paced-with-a-hold shape instead. This is
corroboration from a row written by a different code path than the tool record,
which is why it is here.

### 4.2 Whether a tool call is recorded — I used BOTH candidates and they agree

The brief named a `tool_loop` row *or* the turn's tool record, and flagged that
a `tool_calls` TABLE also exists. **I read both, because a single source could
be blind**, and I report both:

- **`tool_calls` TABLE** — columns `id, ts, writer, run_id, name, arguments,
  result, ms, error`. 573 rows, writers `brain.turn` (569) and
  `brain.turn.enrolment_wake` (4) *(measured here)*. `run_id` is a real column,
  so no JSON path can be guessed wrong here. This is the **primary** reading.
- **`tool_loop` ledger row** — `writer='brain.turn'`,
  `$.event='tool_loop'`, **4,650 rows**, every one carrying `calls`,
  `iterations`, `tools_offered`, `max_iterations`, `cap_hit`, `final_no_tools`,
  `run_id`, `session_id`, `ms` *(measured here)*. `request1_finish_reason` is
  on 1,034 of 4,650 and `refused_read_only` on 238 of 4,650, so **those two are
  ABSENT rather than zero on the rows that lack them** and the table below says
  ABSENT where that is the case.

```sql
-- primary
select run_id, ts, writer, name, ms, (error is not null)
  from tool_calls where run_id in (…the five…) order by run_id, ts;
-- corroborating
select json_extract(json,'$.run_id'), json_extract(json,'$.calls'),
       json_extract(json,'$.iterations'), json_extract(json,'$.tools_offered'),
       json_extract(json,'$.request1_finish_reason'),
       json_extract(json,'$.refused_read_only')
  from ledger where writer='brain.turn'
   and json_extract(json,'$.event')='tool_loop'
   and json_extract(json,'$.run_id') in (…the five…);
```

| run_id | `tool_calls` rows | `tool_loop.calls` | `.iterations` | `.tools_offered` | `.request1_finish_reason` | `.refused_read_only` |
| --- | --- | --- | --- | --- | --- | --- |
| `r17c29d221d68` (pre) | **0** | 0 | 0 | 3 | `aborted:first_clause` | ABSENT |
| `re13198179440` (pre) | **0** | 0 | 0 | 3 | `aborted:first_clause` | ABSENT |
| `r6c9cee5be8a9` (pre) | **0** | 0 | 0 | 3 | `aborted:first_clause` | ABSENT |
| **`rd9d19c72d90b` (post)** | **2** | **2** | **2** | **10** | **`tool_calls`** | **1** |
| `r2218fbfb29ab` (§6) | 0 | 0 | 0 | 10 | ABSENT | 0 |

The two post-fix tool calls, by **name only** (names are not transcript; their
`arguments` and `result` are not read or printed): `remember_fact` at
07:39:05.022Z and `INSTEAD` at 07:39:07.619Z, **both with a non-null `error`
and `ms=0`**, the error class being that the tool "is not available on this
turn" *(measured here)* — i.e. both were **refused**, which is what
`read_only=True` on a social run means and what `refused_read_only=1`
independently records. **The refusal did not spare the run**: the follow-up
request is sent either way, and that follow-up is the one that dies.

`max_iterations` is 8 on all five rows and `cap_hit` is false on all five, so
the cap is not in play. *(measured here)*

### 4.3 The gateway row for the held request — and the held request HAS NO ROW

Stated plainly because it is the brief's own warning about zeros: **the gateway
writes no ledger row for a request it refuses with `AmbientHeld`.** This is a
closed count, not a failed grep *(measured here)*:

```sql
select writer, source, count(*) from ledger where json like '%AmbientHeld%' group by 1,2;
-- → 0 rows
select writer, count(*) from ledger where json like '%ambient_held%' group by 1;
-- → 0 rows
select json_extract(json_extract(json,'$'),'$.error'), count(*) from ledger
 where writer='model_gateway'
   and json_extract(json_extract(json,'$'),'$.error') is not null group by 1;
-- → GeneratorExit 2611, TierUnavailable 1424, CancelledError 694,
--    AmbientAborted 450, DeadlineExceeded 116, EngineError 6.  No AmbientHeld.
```

**Zero rows in the whole 1.88 M-row ledger contain the string `AmbientHeld`,
and `model_gateway.$.error` has six values, none of them it.** So the brief's
"the gateway's error row for the held request" is **ABSENT by construction**,
for all 27 rows and not only mine. The only record of the held request anywhere
is `runs.error`.

What I can read instead is **every gateway request the run DID send**, by
`tags.run_id`. `model_gateway` is a `ledger.writer` (54,689 rows,
`source='model_gateway'`), double-encoded, so the path is
`json_extract(json_extract(json,'$'),'$.…')`. Its tags **key** census, all-time
*(measured here)* — **key names only, which is what the brief asked for**:

```sql
select t.key, count(*) from ledger,
  json_each(json_extract(json_extract(ledger.json,'$'),'$.tags')) t
 where ledger.writer='model_gateway' group by 1 order by 2 desc;
```

→ `consumer` 54,361 · `session` 8,260 · `run_id` 7,768 · `burst` 6,333 ·
`component` 339 · `tool` 240 · `tier` 210 · `detail` 210 · `kind` 83 ·
`ambient_exempt` 46 · `phase` 1. Denominator: **54,684 of 54,684** rows carry a
tags **object**, so `burst` is ABSENT on 48,351 rows rather than false on them.

Per subject *(measured here)*, **tag KEYS only**, with `run_id` and `consumer`
printed because the brief permits them:

```sql
select json_extract(json_extract(l.json,'$'),'$.tags.run_id'), l.ts,
       json_extract(json_extract(l.json,'$'),'$.tags.consumer'),
       json_extract(json_extract(l.json,'$'),'$.priority'),
       json_extract(json_extract(l.json,'$'),'$.error'),
       json_extract(json_extract(l.json,'$'),'$.finish_reason'),
       (select group_concat(t.key) from
          json_each(json_extract(json_extract(l.json,'$'),'$.tags')) t),
       json_extract(json_extract(l.json,'$'),'$.method'),
       json_extract(json_extract(l.json,'$'),'$.total_ms'),
       json_extract(json_extract(l.json,'$'),'$.ttft_ms')
  from ledger l where l.writer='model_gateway'
   and json_extract(json_extract(l.json,'$'),'$.tags.run_id') in (…the five…)
 order by 1, l.ts;
```

| run_id | gateway row ts (row is written at request END) | `consumer` | `priority` | **tag keys** | `finish_reason` | `error` | `total_ms` | `ttft_ms` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `r17c29d221d68` (pre) | 2026-10-12T23:26:23.072Z | `turn` | 1 | `consumer,run_id,session,`**`burst`** | ABSENT | `GeneratorExit` | 2579.6 | 1619.0 |
| `re13198179440` (pre) | 2026-10-13T03:35:07.693Z | `turn` | 1 | `consumer,run_id,session,`**`burst`** | ABSENT | `GeneratorExit` | 3102.5 | 1833.2 |
| `r6c9cee5be8a9` (pre) | 2026-10-13T04:31:20.053Z | `turn` | 1 | `consumer,run_id,session,`**`burst`** | ABSENT | `GeneratorExit` | 2610.0 | 1570.5 |
| **`rd9d19c72d90b`** | 2026-10-16T07:39:05.022Z | `turn` | 1 | `consumer,run_id,session,`**`burst`** | **`tool_calls`** | ABSENT | 4593.6 | ABSENT |
| **`rd9d19c72d90b`** | 2026-10-16T07:39:07.619Z | `turn` | 1 | `consumer,run_id,session` — **NO `burst`** | **`tool_calls`** | ABSENT | 2511.1 | 730.1 |
| `r2218fbfb29ab` (§6) | **NO GATEWAY ROW AT ALL** | — | — | — | — | — | — | — |

`consumer='turn'` and wire `priority=1` on all five logged rows. **1 is
`AMBIENT_PRIORITY`** (`brain/src/brain/scheduler/nightly.py:80`,
`AMBIENT_PRIORITY = 1`) *(source read)*, which is why the gateway classifies
these requests as ambient — the brief is right that the word describes the
REQUEST and not the run, and nothing below calls this population ambient.

### 4.4 The post-fix run reconstructed from its own rows

Gateway rows are stamped at request **end**, so `end − total_ms` gives the
start. All figures *(measured here)*:

| moment | source | what |
| --- | --- | --- |
| 07:38:59.459 | `runs` PENDING | run admitted, priority 20, `gates:not-voice` |
| ~07:39:00.429 | gateway row 1, `end − total_ms` | **request 1** sent, tags include `burst` |
| 07:39:05.022 | gateway row 1 | request 1 ends `tool_calls`, 87 completion tokens, **`ttft_ms` ABSENT** (no token was spoken) |
| 07:39:05.022 | `tool_calls` | tool call 1 recorded, refused |
| ~07:39:05.108 | gateway row 2, `end − total_ms` | **request 2** sent — tags `consumer,run_id,session`, **no `burst`** |
| **07:39:05.838** | `runs` STREAMING, `ttft_ms=6378` | **the first token of the run** — 730 ms into request 2, matching row 2's `ttft_ms=730.122`. **This is the token that takes the `SpeechHold`.** |
| 07:39:07.619 | gateway row 2 + `tool_calls` | request 2 also ends `tool_calls`, 38 tokens; tool call 2 recorded, refused |
| **~07:39:07.62–.70** | **NO ROW ANYWHERE** | **request 3** — the second post-tool follow-up — is refused `AmbientHeld` |
| 07:39:07.707 | `runs` ERROR, `total_ms=8246` | `AmbientHeld: … (first token of rd9d19c72d90b)` — **its own id** |

So the run was killed by a hold that **its own second request's first token had
taken 1.87 s earlier**, while trying to send its **third** request — the
follow-up to its second refused tool call.

The three controls, by contrast, sent **one** visible request each, all
`burst`-tagged, all torn down with `GeneratorExit` when the run aborted, all
with `request1_finish_reason='aborted:first_clause'` and **zero tool calls**.
Pre-fix, `_is_holder_continuation` did not exist at all, so for them the
`burst` tag bought nothing.

## 5. The verdict on the tool-call candidate

### 5.1 SUPPORTED on the post-fix run, in the precise form the brief predicted

The brief predicted: *"the post-fix run(s) made a tool call"*, because every
request after a tool call goes through `_request_for`, which stamps no `burst`
key, and `_is_holder_continuation` refuses a request without `BURST_TAG` before
it ever asks about the owner.

Measured, and it holds on every term:

- `rd9d19c72d90b` made **2 tool calls** (`tool_calls` table, 2 rows) and
  **2 tool iterations** (`tool_loop.calls=2`, `.iterations=2`), with
  `request1_finish_reason='tool_calls'`. *(measured here)*
- Its surviving post-tool request **carries no `burst` tag** while its first
  request does — the one-row-to-one-row contrast in §4.3 is the cleanest form
  this evidence can take. *(measured here)*
- `decode_pacing` independently shows the tool-turn signature the engine's own
  docstring pre-registered (`requests:1, hold_s:0.0, hold_release:""`,
  `head_end:false`). *(measured here, signature from a source read)*

I also verified gx10-2's two source claims myself *(source read; their find,
my verification)*:

- `grep -n "_request_for\|_burst_request\|BURST_TAG" engine.py gateway.py`:
  `_request_for` is **defined at `engine.py:3931` and called at exactly one
  site, `engine.py:2723`**; `_burst_request` is defined at `:3900` and called
  at **`:2849` and `:3341`**, both paced paths. Confirmed as relayed.
- **`gateway.py:166` carries a stale premise**, and this is **gx10-2's find,
  not mine** — I only confirmed it against the store. The comment reads: *"The
  three other places that put a `run_id` TAG on a gateway request —
  `engine.py`'s `_request_for` (**a run's FIRST request**) and
  `turn/enrolment_wake.py`'s two calls — carry no `burst` tag and are therefore
  never exempt."* The parenthesis is true only of a run that never calls a
  tool. `rd9d19c72d90b`'s row at 07:39:07.619Z is a `_request_for` build that
  is the run's **second** logged request, and the unlogged one that died was its
  **third**. The premise is stale **inside the file that documents the fix**,
  which is how the hole survived its own review.

### 5.2 REFUTED as a description of the 18 — the orchestrator's widened prediction

The orchestrator's sharpening asked for `tool_iterations > 0` **on the 18**, and
said both outcomes were publishable. **It is refuted on 17 of the 18**
*(measured here)*, over the whole population rather than a sample:

```sql
select r.admission_priority, r.ts, r.run_id,
 (select json_extract(l.json,'$.iterations') from ledger l
   where l.writer='brain.turn' and json_extract(l.json,'$.event')='tool_loop'
     and json_extract(l.json,'$.run_id')=r.run_id) as iters,
 (select json_extract(l.json,'$.calls') from ledger l
   where l.writer='brain.turn' and json_extract(l.json,'$.event')='tool_loop'
     and json_extract(l.json,'$.run_id')=r.run_id) as calls,
 (select count(*) from tool_calls tc where tc.run_id=r.run_id) as tc_rows
 from runs r where r.error like '%AmbientHeld%'
 order by r.admission_priority, r.ts;
```

Every one of the 27 rows has a `tool_loop` row, so **nothing here is a
missing-row zero**:

| group | n | `iterations > 0` | `tool_calls` rows > 0 | `tools_offered` |
| --- | --- | --- | --- | --- |
| the 18 social self-held runs, **pre-fix** | 17 | **0** | **0** | 3 on all 17 |
| the 18 social self-held runs, **post-fix** | **1** | **1** | **1** (2 calls) | **10** |
| priority-40 controls *(established: 8; §6 says why I read 8)* | 8 | 1 (`r4369eef1a553`, 2026-09-19) | 1 | 3 on all 8 |

**So there are two faults with one error string.** The 17 pre-fix deaths are the
2026-10-13 dropped-owner defect: a `burst`-tagged first-clause continuation
held because the hold could not name its owner. f79bf1c5 fixed that and the
store shows it: **no pre-fix shape has recurred in the 3 days 2 hours between
the split restart and `rd9d19c72d90b`.** The one post-fix death is a **new,
narrower** path that f79bf1c5 left open. Folding them into one count of 18
would have mis-stated both.

### 5.3 The base rate the orchestrator demanded, with its denominator

The social population is defined by a `brain.social.submit` row carrying the
run's id. **Census the column first**: `brain.social.submit` is a
`ledger.writer` (2,019 rows, `source='social'`), its `$.event` value is
`social.submit` — **not** `brain.social.submit`, and a filter on
`$.event='brain.social.submit'` returns a **clean zero on all 27 rows**, which I
ran first and discarded. Its keys are `why, shut, run_id, reason, event,
directive_chars, delivered, agenda_id, admission` (all 2,019) and `rest_factor`
(67). **`run_id` is non-null on only 161 of 2,019** *(measured here)*, so the
join's denominator is 161, not 2,019:

```sql
select count(*), sum(json_extract(json,'$.run_id') is not null)
  from ledger where writer='brain.social.submit';            -- 2019 | 161
select substr(ts,1,10), count(*), sum(json_extract(json,'$.run_id') is not null)
  from ledger where writer='brain.social.submit' and ts>='2026-10-13'
 group by 1 order by 1;    -- 47|47, 24|24, 36|36, 15|15
```

Coverage is **complete from 2026-10-13 on** (47/47, 24/24, 36/36, 15/15), so
"is this run social" is a reliable test over the post-fix window, which matters
for §5.4. *(measured here)*

**Base rate** *(measured here, one pass in Python over `ledger` and `runs`
because the correlated-subquery form did not finish in 120 s)*:

| population (distinct `run_id`) | n | with a tool call | rate |
| --- | --- | --- | --- |
| priority-20 `gates:not-voice` runs, all | 245 | not computed | — |
| …of those, **social** (own `submit` row with `run_id`) | **161** | **2** | **1.2%** |
| …social **and** `AmbientHeld` | **18** | **1** | 1 of 18 |
| …social and **not** `AmbientHeld` | **143** | **1** | 1 of 143 |

Every one of the 161 has a `tool_loop` row, so there is no missing-row zero in
that denominator. **Tool-calling is rare among social runs — 2 of 161 — so
"the post-fix run made a tool call" is not a property that is almost always
true and explains nothing.** It is the rarer half of a 2-run class.

And the tool path on social runs is **new**. `tools_offered` eras over all 4,650
`tool_loop` rows *(measured here)*: 7 → to 2026-09-12, 8 → to 2026-09-18,
9 → from 2026-09-18, **3** on 233 rows to 2026-10-14T18:53, **4** on 6 rows on
2026-10-14, **10 on 114 rows from 2026-10-14T16:37:13.867Z**. Among the 161
social runs: `offered=3` → 104 runs, **0** with a tool call; `offered=9` → 26
runs, **0**; `offered=4` → 6 runs, **1**; `offered=10` → 25 runs, **1**. All 17
pre-fix deaths were offered **3** tools; both 2026-10-16 rows were offered
**10**. **The three controls the brief chose are therefore imperfect controls on
exactly the axis that matters** — they could barely reach the tool path — and
that is a limitation of the control, not a weakness in the verdict, since the
verdict rests on the post-fix run's own two rows.

### 5.4 The scrutiny that nearly broke it, and what it leaves UNMEASURED

Per the rule about scrutinising a confirming reading harder, I asked whether a
non-`burst` `_request_for` continuation at priority 1 **after** a first token is
*sufficient* to be held. **It is not** *(measured here)*. Over all 413
`tool_loop` rows after the split restart:

| population, after 2026-10-13T05:33:58.876Z | n | `AmbientHeld` | FINAL |
| --- | --- | --- | --- |
| `iterations >= 1`, any gate | 45 | **1** | 43 |
| `iterations >= 2`, any gate | 9 | **1** | 8 |
| `iterations >= 3`, any gate | 4 | **0** | 4 |
| `iterations >= 1`, `gate='gates:not-voice'` | 30 | **1** | 28 |
| `iterations >= 2`, `gate='gates:not-voice'` | 7 | **1** | 6 |

Of the 9 runs with ≥2 tool iterations after the fix, **8 reached FINAL** — and
reading their gateway rows, six of them sent **three to nine** non-`burst`
`_request_for` requests at wire priority 1, every one of them after their own
first token, and none was held. `r9ebce8994845` sent **nine**. So the mechanism
is **not** "≥2 tool iterations" and **not** "a non-burst priority-1 request
after a first token".

**What separates them, measured:** all 8 survivors are **not social** — none has
a `brain.social.submit` row carrying its run_id, and §5.3 shows that test is
complete over this window, so this is a real absence and not a coverage gap.
`rd9d19c72d90b` is the only social run among the 9.

**What separates them, from the source and NOT from the store:** the hold is
taken by `app.py:_on_speech(active=True, run_id=…)` → `scheduler.hold(reason,
run_id=run_id)` at **`app.py:2910`**, whose caller is the **voice gateway's TTS
observer** (`gateway_voice/driven.py`), and whose docstring says it reports
"from the first streamed token until the last audio chunk is out"
*(source read)*. A run whose text is never **spoken** therefore takes no hold,
and its own continuations are never tested against one. That is the obvious
discriminator and it is consistent with every row above — but it is a **source
reading, not a measurement**, and I am marking it so.

**And it cannot be measured from the store at all** *(measured here)*:

```sql
select writer, json_extract(json,'$.event'), count(*) from ledger
 where json_extract(json,'$.event') like '%hold%'
    or json_extract(json,'$.event') like '%exempt%' group by 1,2;
-- → 0 rows
```

**No ledger event anywhere names a speech hold, its acquisition, its release or
an exemption.** The `ambient_exempt` **tag** exists on 46 `model_gateway` rows,
but all 46 are the 08:45Z nightly: `consumer,component,ambient_exempt`,
priority 2, no `run_id` *(measured here)* — a different consumer entirely, not
the turn engine's self-exempt counter. **So "was the hold actually held when
request 3 was built" is UNMEASURED and unmeasurable from this store.** It is
precisely what gx10-2's step-2 reproduction on the real objects decides, and it
is the one term of the mechanism I am handing over unproven rather than
asserting.

**Net verdict: SUPPORTED.** The candidate's falsifiable terms — a tool call on
the post-fix run, and a non-`burst` `_request_for` build as the shape of the
request that died — are both measured true on the only post-fix row, against a
1.2% base rate. The candidate as a theory of **all 18** is **REFUTED**, and its
sufficiency is **refuted** by the 8 survivors, leaving the hold-was-held term
UNMEASURED.

## 6. The population is 27 rows, not 26 — and the 27th is a THIRD shape

The brief's §Why gives **26 rows all-time** *(established)*, and says the
2026-10-16T07:39:07.707Z row is the newest row in `runs`. **Both were true when
measured and neither is true now.** Re-read *(measured here)*:

```sql
select ts, run_id, session_id, state, admission_priority, gate
  from runs where error like '%AmbientHeld%' order by ts;
select count(*), count(distinct run_id) from runs where error like '%AmbientHeld%';
```

→ **27 rows, 27 distinct run ids.** A 27th appeared at
**2026-10-16T15:57:39.407Z**, `r2218fbfb29ab`, session `reachy-iv`,
`admission_priority=20`, `gate='gates:not-voice'` — i.e. **during this read**.
The newest row in `runs` is now `r0875390eec93` FINAL at
2026-10-16T15:59:54.868Z. Every other figure of the brief's §Why that I
re-measured held exactly: 26 of 26 pre-existing rows on `gates:not-voice`
(27 of 27 now), the 2026-09-19T22:09:08.625Z first row, the 8-at-40 / 18-at-20
split, and 18 of 18 of the priority-20 social rows naming their own run_id as
holder.

**The 27th is not one of the 18, and it is not the post-fix defect either:**

- It carries **no `brain.social.submit` row** with its run_id, so the brief's
  clean "priority 20 ⟺ social" equivalence **no longer holds**: it is now
  **18 of 19** priority-20 rows that are social. *(measured here)*
- Its error **names no owner**. Error-shape census over all 27
  *(measured here)* — `select count(*), length(error), error like '%first token
  of%' from runs where error like '%AmbientHeld%' group by 2,3` → **25 rows at
  106 chars naming a holder**, one at 99 chars and one at 89 chars naming none.
  The 99 is `r2218fbfb29ab`: `… the robot is speaking (the robot is
  speaking)`. The 89 is `rb10a362a25a8` (2026-10-02, priority 40):
  `… (audio.start)`.
- It has **no gateway row, no `STREAMING` row, no `decode_pacing` row**, 0 tool
  calls, and `total_ms=783`. It was refused **at admission**, before it sent
  anything. *(measured here)*

A hold with **no owner** is the shape the brief's own hazard describes —
gx10-2's unverified read that `SpeechHold.admission` is a holder that never
calls `hold()`, so `run_id` stays `None` and `is_held_for(None)` matches
nothing. **I did not verify that and I am not claiming it.** What I am claiming
is the measurement: a third shape exists, it is 1 of 27, it appeared today, and
**it must not be folded into either of the other two.** It is owed to planning,
not briefed by me.

## 7. Instruments: one ABSENT, one mislabelled, one of my own that failed

- **ABSENT, not zero**: no ledger row records a request refused with
  `AmbientHeld` (§4.3), and no ledger event records a speech hold at all
  (§5.4). The held request — the actual subject of this task — is visible
  **only** as a string in `runs.error`. Any future count of this defect's
  exposures has to come from `runs`.
- **Mislabelled**: `decode_pacing.requests` is `run.bursts`
  (`engine.py:5242`), not the number of requests sent; `run.requests_sent`
  exists separately and is not on the row (§4.1).
- **My own instrument failed mid-read, and it is recorded because it could have
  confirmed me.** I was running queries through a one-line helper script in the
  session scratchpad under a generic name. A **concurrent sub-agent of the same
  session overwrote that file**, and one of my calls returned *that agent's*
  output — a body-rest and gaze-policy census — **under my query, exit 0**. It
  did not corrupt a figure in this file: the substituted output was so plainly
  about another subject that it could not be mistaken for an answer to mine,
  and I re-ran every query of that call from a uniquely-named path with printed
  markers, which is the source of §5.4's two results. But a collision whose
  output had merely *resembled* an answer would have been taken for one.
  **A shared scratchpad path is not a private instrument when sub-agents run
  concurrently**; the fix is a per-agent directory and a marker in the output.

## 8. The 17/18-against-16 reconciliation: ONE QUERY DOES NOT GIVE IT

CLAUDE.md's 2026-10-13 entry says "16 of 16 social runs that sent a second
request since 2026-10-06T01:19:58Z". The same two figures are in the fix's own
docstring, `gateway.py:197-199` *(source read)*: *"16 of 16 social runs that
sent one, against 0 of 26 that did not."*

The one query the brief allows *(measured here)*:

```sql
select coalesce((select json_extract(l.json,'$.requests') from ledger l
                  where l.writer='brain.turn'
                    and json_extract(l.json,'$.event')='decode_pacing'
                    and json_extract(l.json,'$.run_id')=r.run_id),'NO-ROW') as dp_requests,
       count(*)
  from runs r
 where r.error like '%AmbientHeld%' and r.ts >= '2026-10-06T01:19:58'
   and exists (select 1 from ledger l2 where l2.writer='brain.social.submit'
                and json_extract(l2.json,'$.run_id')=r.run_id)
 group by 1;
```

→ **`1` → 1, `2` → 17.** Seventeen and one. **It does not give 16**, on the most
favourable grouping available (the 17 pre-fix rows are exactly the ones whose
`decode_pacing` says a second burst was sent; the post-fix row reads 1 because
it was a tool turn, §4.1).

**So: one query does not reconcile them, and I stop here as the brief
directs.** The two populations are genuinely different — runs that *sent a
second request* versus runs that *ERRORed `AmbientHeld`* — and the 16 is a
figure from the fix's own docstring, not one I can reproduce from the store with
a single query. **16 and 18 are not the same count and are not reported as
one.** What a multi-query reconstruction would cost is not spent, and the
difference is left open for whoever owns that entry.

## 9. What this hands gx10-2

- The defect is **1 row of 27**, `rd9d19c72d90b`, 2026-10-16T07:39:07.707Z,
  served by a process that imported f79bf1c5 with a clean tree.
- Its shape, from four independent rows: **2 tool calls, both refused
  read-only; `request1_finish_reason='tool_calls'`; the surviving post-tool
  request tagged `consumer,run_id,session` with NO `burst`; the tool-turn
  `decode_pacing` signature.** The request that actually died left no row
  anywhere.
- The brief's step-2 pair is therefore the right test and step 1 does not
  refute it. **The term step 1 could not measure** is whether the hold was held
  when that third request was built — no store row can say — so the
  reproduction on the real objects is load-bearing and not a formality.
- Two things found on the way that are **not** the fix and are **not mine to
  decide**: `gateway.py:166`'s "a run's FIRST request" is a stale premise
  (gx10-2's find, confirmed here against the store), and the 27th row is a
  third shape with no owner named, owed to planning.
- The `AmbientHeld` refusal has **no ledger instrument**. If `note_self_exempt`
  is to be the counter that shows the fix working, nothing in the store
  currently records either the exemption or the refusal, and the 46
  `ambient_exempt`-tagged rows are the nightly's, not the turn engine's.

---

# Sections 10 onward: the fix (gx10-2)

Box: gx10-2. Author: gx10-2, 2026-10-16. Brief steps 2, 3 and the code half of
step 4. **Serves `docs/architecture/personality.md` section 3.6** ("L4 words
with caps; the proactive submitter"), and **moves its audit row**: the dated
208 note lands with this push, marked IN THE TREE, NOT YET LIVE, with the
first clean three-request remark owed to the row at gx10-1's next gated
restart. Section 14's `Dated` line becomes "4.1 moved by 202 and again by 206,
3.6 by 208".

**PROVENANCE, same marking as section 1.** *(measured here)* = run by me on
gx10-2 in this session, with the command beside it. *(source read)* = read by
me in `/home/ryan/repos/Hexapod` at the commit named. *(gx10-1, relayed)* =
their store read, not verified by me — **and this box cannot verify any of
it**: gx10-2 has no `hexapod.db` and must never have one, so every store
figure below is section 1's or a peer message's and is marked as such.

## 10. The fix, and what it is NOT

`brain/src/brain/gateway/gateway.py`, `_is_holder_continuation`, one condition
removed *(measured here, `git show 222ce6ee`)*:

```diff
     tags = getattr(req, "tags", None) or {}
-    if not isinstance(tags, Mapping) or BURST_TAG not in tags:
+    if not isinstance(tags, Mapping):
         return False
     asks = getattr(hold, "is_held_for", None)
     if not callable(asks):
         return False
     try:
         return bool(asks(tags.get(RUN_ID_TAG)))
```

Everything below that line is untouched. The owner half is
`SpeechHold.is_held_for`, unchanged: a hold with no owner matches nothing,
`None` does not match `None`, and a non-string or empty id on either side is
an absent id. The three refusal shapes (`is_held_for` raising, a valve that
has none, tags that are not a mapping) are untouched and are **re-driven** by
208's arms, because until 208 they were unreachable on a `_request_for`
request: the `burst` line returned False above them and the owner half was
never consulted on that builder at all.

**What the fix is not.** It is not a change to `submit.py`'s
`wire_priority=AMBIENT_PRIORITY`, which is what lets Ryan's voice cancel a
remark; it is not a new exemption tag; and it adds no `/health` key and no
ledger row (§13).

## 11. The arms, and the six that were red on the pre-208 source

NINE new arms in `tests/rules/test_yield.py` section 5b-208, plus one
existing arm inverted — ten in all. *(The writer commit's message said
"eleven"; it was counted from the draft and not from the diff, and the
message is corrected in an amend that leaves the receipted TREE untouched.)* The whole file: **68 passed in 1.49 s** after the fix
*(measured here, `pytest tests/rules/test_yield.py -p no:randomly`)*.

**Red on the pre-208 source, run before the fix was written** *(measured here,
the same command on `0e14ae0c`'s source with the arms added)*:

| arm | the assertion that failed |
|---|---|
| `test_the_holders_own_post_tool_request_is_not_held_by_its_own_hold` | `the holder's own post-tool request was held by its own speech hold: the hold protects this run's audio and this request IS that audio` |
| `test_the_same_pair_off_the_literal_tags_agrees_with_the_builders` | `assert 'held' == 'out'` |
| `test_an_ambient_call_under_the_holders_id_is_exempt_from_208` | `assert 'held' == 'out'` |
| `test_an_unreadable_owner_still_holds_on_the_builder_208_admits` | `assert False` (no warning line: the owner half was never reached) |
| `test_a_tool_calling_social_run_reaches_final_with_three_requests` | `AssertionError: the tool loop's three requests` (two were sent) |
| `test_THE_SAME_RUN_ON_THE_REAL_SOURCE_SPEAKS_ITS_WHOLE_REPLY` | `assert (2 == 3)` |

Green before and after, and therefore the guards rather than the subject:
`test_a_different_runs_post_tool_request_is_still_held`,
`test_the_admission_holder_refuses_a_foreign_request_after_the_widening`,
`test_every_site_that_can_stamp_a_run_id_tag_is_declared`, and
`test_THE_PRE_208_SOURCE_KILLS_THE_SAME_RUN_AT_REQUEST_THREE` (on a pre-fix
tree the reverse-apply patches the function to what it already is, so its pass
there is a tautology and its pass on the FIXED tree is the measurement).

### 11.1 Step 2's pair, on the real builders

The brief asked for the 2026-10-13 fix's own method: real objects. The arm
builds a real `RunEngine` (`store=None, gateway=object(), assembler=None`, the
construction `tests/test_turn_sampling_body.py` already uses) and a real `Run`
whose turn carries `wire_priority=AMBIENT_PRIORITY`, then calls
`engine._request_for(run)` and `engine._burst_request(run, ...)` and sends both
through a real `ModelGateway` with a real `SpeechHold` owned by that run.

Read off the real builders *(measured here)*: both carry `run_id`, both are
tier a at priority 1, and `"burst" not in first.tags and "burst" in
burst.tags`. That is the whole defect in one line of assertion, and it is the
line section 1 reconstructed from the store's tags column.

**Why a second arm spells the tags literally.** The file's existing convention
("an expectation computed by the code under test is not an expectation") says
not to import the shape from the engine. The two readings disagree here and
both are right about a different failure: the builder arm would pass on an
engine that had stopped stamping `run_id` at all, and the literal arm would
pass on a tree whose builders no longer produce these tags. Both are kept, and
the pair is the assertion.

### 11.2 The consumer end to end, three requests, FINAL

`test_a_tool_calling_social_run_reaches_final_with_three_requests`: one social
run at `AMBIENT_PRIORITY` through the **real** `ModelGateway` over
`httpx.MockTransport` (no name resolved, no socket opened), a real
`SpeechHold`, a real `ToolRegistry`, and the real `RunEngine`. A gateway
double cannot answer this arm, because the subject IS
`ModelGateway._check_ambient_hold` and a double does not have one.

The script is the live run's shape: request 1 asks for a tool and finishes
`tool_calls`; request 2 speaks and asks again; request 3 is the tool loop's
tools-free finish. **The hold is taken by the broadcast sink on the run's
first `assistant_delta`**, which is production's own shape — nothing in the
brain decides to hold; `app.py`'s `_on_speech(active=True, run_id=...)` is
called by the TTS observer when the first token reaches the speech path.

Measured: `[bool(b.get("tools")) for b in sent] == [True, True, False]`, both
tool calls ran, `hold.run_id == run_id`, `hold.held() is True`, the terminal
frame is `final`, the reply is whole on the wire, and
`hold.self_exempt_by == {"gateway:turn": 1}`.

**Source and store agree on the same three-step shape, independently.**
gx10-1's reconstruction from the store (relayed 18:5xZ) is tool 1 at
07:39:05.022, first token 05.838, tool 2 at 07:39:07.619, refused 88 ms later;
this arm is the same sequence built from the source with no sight of those
rows. Neither was derived from the other.

### 11.3 The reverse-apply, with its denominator

`test_THE_PRE_208_SOURCE_KILLS_THE_SAME_RUN_AT_REQUEST_THREE` monkeypatches
`gateway._is_holder_continuation` with the pre-208 function copied byte for
byte from `git show 0e14ae0c:brain/src/brain/gateway/gateway.py`, and drives
**the same fixture** as §11.2. On the fixed tree:

- `len(sent) == 2` — request 3 never reached the engine;
- the terminal frame is `error`;
- `hold.held_by == {"gateway:turn": 1}` and `self_exempt == 0`.

**The denominator is the point.** "The run died" is worth nothing unless the
patched site was reached, because a fixture that never got to request 3 reads
the same. The patched function appends to `reached` on every call and to
`refused` when it returns False at the `burst` line: `reached == ["turn"]` and
`refused == [run_id]`. The arm then undoes the patch and asserts the module's
function is the real one **by identity**.

Its "after" is a separate arm (`test_THE_SAME_RUN_ON_THE_REAL_SOURCE_...`)
rather than a second half of the same test, because a reverse-apply whose
before and after share a store is how a before-and-after that reads equal gets
written (178's `git stash`).

### 11.4 The dropped-owner mutant

Driven, not reasoned about *(measured here)*: `is_held_for`'s two refusals in
`_is_holder_continuation` replaced by `return True`, the file restored from a
byte snapshot afterwards and asserted equal by bytes **and** by `git diff`
being byte-identical to what it was before the run (the 2026-10-13 post-condition
rule). **Nine arms go red**, four of them 2026-10-13's and three of them 208's:

```
test_a_priority_one_tier_a_call_is_held_whoever_issues_it
test_a_hold_with_no_owner_exempts_nothing_at_all
test_a_different_runs_continuation_is_still_held
test_an_owner_that_cannot_be_read_holds_rather_than_exempts
test_a_different_runs_post_tool_request_is_still_held
test_the_admission_holder_refuses_a_foreign_request_after_the_widening
test_an_unreadable_owner_still_holds_on_the_builder_208_admits
test_a_priority_one_tier_b_call_is_held_at_the_gateway
test_nothing_but_the_turns_own_request_is_issued_while_it_speaks
```

So the 2026-10-13 arms still catch it, and 208's widening did not weaken them.

### 11.5 The admission holder, re-driven

`SpeechHold.admission` is the fifth holder and never calls `hold()`: under
`voice_admission.busy`, `held()` reads True with `since is None` and
`run_id is None`. 208 widens the half that sits *above* the owner check, so
this is re-driven rather than assumed: with the admission holder up, both a
`_request_for` and a `_burst_request` under the (absent) owner's id are HELD,
`is_held_for(None)` and `is_held_for(SOCIAL_RUN)` are both False, and
`self_exempt == 0` with `held_count == 2` *(measured here)*.

### 11.6 gx10-1's requested arm was already in, and here is the population it needed

gx10-1 asked (18:5xZ) for an arm pinning that **a hold owned by another run
still holds**, since dropping `BURST_TAG` rests the exemption entirely on the
owner match. Two arms already do exactly that —
`test_a_different_runs_post_tool_request_is_still_held` (208's, on the
`_request_for` shape) and `test_a_different_runs_continuation_is_still_held`
(2026-10-13's, on the burst shape) — and both are in §11.4's mutant-caught
list, which is the stronger statement: they are not merely present, they are
the arms that fail when the owner half is removed.

What they lacked is their population, which is gx10-1's and is recorded here
rather than in the docstring because the receipt was already running against
this tree when the message arrived *(a docstring edit would have voided it;
the citation moves into the file on the next commit that touches it)*:

- **8 priority-40 rows, 2026-09-19 to 2026-10-06, each naming a DIFFERENT run
  as the holder, 0 of 8 carrying a `brain.social.submit` row** *(gx10-1,
  relayed; section 1 §1)*. These are the hold working. After 208 they must
  still be refused, which is what the two arms assert on the real objects.

### 11.7 The denominator behind "the widening is safe", settled by predicate

The widening reaches only runs that are HOLDING, and **a run that never speaks
never holds** — the hold is taken on the speech path (§14). The measured
denominator is the post-fix non-social runs that made a tool call after their
own first token and were never held.

**THE FIGURE MOVED TWICE BEFORE IT WAS A FIGURE, AND THE TWO READINGS WERE
NEVER THE SAME POPULATION.** The amended brief (`593b3c7f`) says eight runs
sending 3 to 9; gx10-1's 18:5xZ message says twenty-seven sending 1 to 8. Both
the size and the range differ, in opposite directions, which is the tell: a
disagreement in both terms at once is usually two predicates, not one wrong
number. gx10-1 settled it at 19:2xZ with one query each *(gx10-1, relayed;
gx10-2 has no store and must never have one, so none of this is re-measured
here)*:

| | predicate | n | range | held |
|---|---|---|---|---|
| **A** | `max(json_extract(json,'$.iterations')) >= 2` on `writer='brain.turn'` | 8 | iterations 2..8 | 0 of 8 |
| **B** | at least one `tool_calls` row strictly after that run's first `STREAMING` row | 30 | tool calls 1..8 | 0 of 30 |

Both non-social, post-fix (`ts >= 2026-10-13T05:33:58.876`), `gates:not-voice`.
**A is a strict subset of B**; B adds 22 single-call runs. A's ids:
`r9ebce8994845`, `ra8e1650e4450`, `r8d0114f53769`, `r805dea9f90b8`,
`rfd6720f78afc`, `r36109ec2c11d`, `r5457b2c01164`, `rc57593b78559`.

**The objects counted were never requests.** Both earlier sentences, the
brief's and mine relaying it, said "`_request_for` requests"; the queries count
**iterations** (A) and **tool-call rows** (B). Neither session ever counted
requests. Recorded because the wrong noun is what made two readings of
different things look like one reading that moved.

**And 27 became 30 between two reads of a live table** (18:5xZ and 19:2xZ;
three runs arrived in between). A count from `runs` or `ledger` carries its
read time or it is not a count — the query-in-the-same-call rule, from the
side where nothing was stale and the table simply grew.

**The sentence this section supports**, in gx10-1's own narrowing:

> 30 non-social post-fix runs made at least one tool call after their own
> first token and none was held; all 30 have `spoken_ms` NULL, so none ever
> took a hold, which is why widening the exemption cannot reach them.

**`spoken_ms` NULL is the load-bearing term and the count is not.** The count
says only that the branch is well travelled; what makes the widening safe is
that the exemption is asked only of a run that is holding. So the figure is
cited for traffic and §14's assumption is what the safety rests on — and §14 is
exactly the term neither box has measured.

### 11.7a gx10-1's near-miss inside the settlement, which is the same fault twice in one day

Its first attempt at predicate A read `$.tool_iterations` and got NULL on 29 of
30, so the subset read **0** and it nearly reported that the 8 could not be
reproduced. The real key is `$.iterations`: **3,130 rows carry it, and
`tool_iterations` exists on exactly 4 rows all-time** — a spelling one word
longer than the real one, on a JSON path that returns a clean zero rather than
an error (`pcm_sec` against `pcm_seconds`, the oldest entry in this project's
rules file, arriving again). Caught only because "0 of 30" contradicted a
figure it had already relayed, which is the same "too tidy to believe" check
that caught `social=1` on 31 of 31 (§15). Both of today's instrument faults
from that box were caught by a reading being *implausibly clean*, and neither
by the instrument saying anything about itself.

## 12. `BURST_TAG`: what it was for, and where that argument lives now

The brief asked for this decided by reading what else can carry the holding
run's id. Read by AST over `brain/src/brain` *(measured here)*, the sites that
put a `run_id` key in a request's `tags` are four:

| site | priority it passes | can it reach the exemption |
|---|---|---|
| `RunEngine._burst_request` | `_wire_priority(run)` — AMBIENT_PRIORITY for a social run | yes, and it is the holder's own audio |
| `RunEngine._request_for` | the same | yes, and it is the holder's own audio |
| `enrolment_wake.extract` | `priority=self.priority`, the ENGINE's default (0 on the one engine `app.py` builds), never the turn's `wire_priority` | no — `_check_ambient_hold` returns before the exemption below `AMBIENT_PRIORITY` |
| `enrolment_wake.extract_assent` | the same | no |

So `BURST_TAG` keeps **no role in the decision**. The two named candidates for
the hole it guarded do not have the key to it: `mind.intent` stamps
`tags={"consumer": "mind.intent"}` and no `run_id`
(`mind_loop/residents.py`), and the floor classify stamps `kind` and is exempt
by path. The tag is still stamped by `_burst_request` (it names which burst a
request is) and the constant stays, documented as withdrawn from the decision.

**The closed-set argument moves from a comment into a test that can fail.**
This is the point of the change and not a tidy-up. The old comment said *"THE
RIDE SURFACE IS A CLOSED SET OF ONE … `_request_for` (a run's FIRST
request)"*, and that parenthesis **asserted a property the code does not
have** — one call site, inside `_stream_continuous`, re-entered after every
tool pass. A comment cannot fail, so it stood for three days while the thing
it described killed a run.
`test_every_site_that_can_stamp_a_run_id_tag_is_declared` walks the brain by
AST, names each site by **(file, enclosing function)** rather than by a line
number (the stale-citation rule's birth case: a brief's own edit moves the
lines it cites), and asserts the set EQUAL. It was **driven once against a
planted fifth site** — a `"run_id": "planted"` added to `residents.py`'s
`mind.intent` tags — and failed with
`added: {('brain/mind_loop/residents.py', 'extract_intents')}`, the file
restored by bytes with `git diff --quiet` clean afterwards *(measured here)*.

**Two limits of that census, stated in the test rather than implied.** It sees
`tags={...}` dict LITERALS only, so a tags dict built up in variables is
invisible to it; and it asserts `files > 100` so a walk that reads nothing
announces itself rather than passing (a check that cannot express its own
failure is the night of 2026-10-03's seventh blind instrument).

## 13. The no-row ruling, tested against the tree rather than accepted

gx10-2 asked for a ledger row per hold decision, on the ground that the
gateway writes nothing for an `AmbientHeld` refusal and the fix would be
unfalsifiable in the field. The planning session ruled no new row. **I withdrew
the objection on evidence before building, and the evidence is in the tree, not
in the ruling** *(source read, 2026-10-16)*:

- `SpeechHold.note_self_exempt` (`brain/scheduler/hold.py:310`, read 2026-10-16T19:0xZ), called from
  `gateway.py`'s `_check_ambient_hold` after `held()` has said yes — so it
  counts exactly the population that used to raise `AmbientHeld`;
- `SpeechHold.health()` (`hold.py:336`, read in the same hour) carries `run_id`, `self_exempt` and
  `self_exempt_by`;
- `mind_loop/loop.py:1137` puts that dict on `/health.mind.hold` as
  `"hold": self._hold.health()` (read in the same hour).

gx10-1 withdrew its own instrument claim the same day on the same surface
(`59005ed0`: 22 keys listed on `/health.mind.hold`), so the ruling stands
two-sided. The refusal side is the `runs` row in ERROR carrying the string,
which is how this defect was found at all and what the next census reads.

**What is still true and is not an argument for a row**: a refusal and an
exemption are read from two different places (a `runs` row and a `/health`
counter), the counter is process-lifetime and resets on every restart, and
neither is in the ledger. The behavioural instrument is the one the brief
names — a tool-calling social run reaching FINAL with three requests — and
§11.2 is that instrument offline. If the publish (step 4) shows either surface
cannot be read, that is a finding and the row comes back as a decision.

## 14. The one assumption the verdict stands on, named as untested

**A run whose text is never SPOKEN takes no hold**, because the hold is taken
through `Brain._on_speech(active=True, run_id=...)`, whose only production
caller is the voice gateway's per-session observer (`gateway_voice/driven.py`,
`_accept_on_speech`; the implementors are enumerated and closed at three in
that file's own header). That is read from source and not measured on the box,
by either session.

*(The brief cites `app.py:2910`; read in this hour it is `app.py:2885`, and
the method's own docstring names the observer as the reporter. The line moved,
the fact did not — but a `file:line` not read in the hour is a guess, so the
citation here is the method's NAME and the line is dated.)* It is what reconciles the mechanism with the post-fix
non-social runs that sent non-burst `_request_for` requests after their own
first token and were never held (§11.7), and it is carried in §11.2's fixture
as the sink that takes the hold on the first `assistant_delta` — the fixture
*encodes* the assumption, so the arm cannot test it.

**It is untested until one SPOKEN non-social run is read.** The read is owed at
the publish and is cheap: a non-social run with a non-NULL `spoken_ms` that
sent a post-tool `_request_for`, and whether `/health.mind.hold.self_exempt`
moved for it.

## 15. gx10-1's `fetchone()` fault, recorded verbatim because it is the general case

Recorded at the brief's instruction, in gx10-1's own words as relayed:

> `fetchone()` on an aggregate always returns `(0,)`, which is truthy, so
> `1 if row else 0` printed `social=1` for 31 of 31.

The shape is the one this project keeps paying for from a new direction: the
instrument could not express its own negative. `COUNT(*)` never returns no
row, so the truthiness of the row says nothing about the count, and every run
printed the same 1 whatever the store held — a convincing constant, not a
reading. The discriminator is the VALUE (`row[0]`), and the rule it belongs
under is the denominator rule: a verdict is read against a control that must
differ, and `social=1` for 31 of 31 is a column that never varied.

### 15.1 And its sibling from section 1 §7, with the generalisation gx10-1 added

gx10-1's own scratchpad collision belongs beside it, and the half that
generalises is not the overwrite:

> The dangerous property is not that a file was overwritten; it is that the
> substituted output was **a well-formed measurement of the wrong subject**,
> returned under my query at exit 0. Noise would have been caught instantly.
> What nearly shipped was a clean census of body-rest and gaze-policy rows
> standing in as an answer about speech holds, and it survived only because
> the subject was obviously wrong on sight. A count, a timestamp or a rate
> would have passed.

The repair is two-part: per-agent scratch directories, and **a marker line
inside every instrument's own output naming the query it answers**, because an
output that cannot say what it asked cannot be audited afterwards. gx10-1
records the brief-side half as its own: the pytest clause was in all three of
its parallel briefs and the scratch clause in none.

## 16. The receipt

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test infrastructure,
        and nothing collected only by test-overlay
span: 3 path(s) (origin/main..HEAD)
RECEIPT start 2026-10-16T18:52:30Z
HEAD 222ce6eee82186a457fef3b5ba602858910311ed
TREE dcc4488240fb5a91deeb1be140c05f4daea7fb85
dirty-lines-before 1   (`?? receipt.txt`, the receipt's own file)
grid: NOT CONSULTED -- no --window-minutes given (declared outage: none)
GATE lint exit 0  2026-10-16T18:52:31Z -> 2026-10-16T18:52:35Z
GATE test exit 0  2026-10-16T18:52:35Z -> 2026-10-16T19:01:35Z
MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20 after 3s
  9015 passed, 14 skipped, 13 deselected, 1 xfailed, 261 warnings in 537.07s (0:08:57)
dirty-lines-after 5    (the five receipt artefacts, all untracked)
nvrm-in-window 0  (1665 kernel lines since boot by the SAME --since form, so the bound works)
RECEIPT end 2026-10-16T19:01:36Z sum-of-exits 0 over 2 gates: lint 0 test 0
```

**GREEN, first run, LIGHT.** `sum-of-exits 0 over 2 gates` is a different
instrument from `over 5` and the two are not a series (161).

The watcher: `tools/arm_watcher.sh --task 208 --unit gates208 --ceiling 1800
--workdir /home/ryan/repos/Hexapod -- /home/ryan/repos/Hexapod/tools/four_gates.sh
/home/ryan/repos/Hexapod`, absolute path and `WorkingDirectory` both, first log
line read before it was called started, `ARM_WATCHER DONE ... status=0 at
2026-10-16T19:01:36Z`. Log mirrored at `~/bench-archive/208/gates208.log` and
the receipt at `~/bench-archive/208/receipt-gates208.txt`, paths another
session can open.

**Announced per run, not per task.** gx10-1 was told directly at 18:53Z: tree
`dcc44882`, due 19:10Z, hold to 19:25Z. It held and said so, and its own stage-4
harness commit (`17b53aa3`, LIGHT, 10 paths all under `bench/194/stage4/`) did
not move origin inside the window.

**MIDGATE, read and not assumed.** `own-cgroup=2` on attempt 2, with both pids
named (`uv run pytest` and the inner `.venv/bin/python .venv/bin/pytest -m`),
so the ten bracket zeros are readings. A denominator that is structurally zero
reads like a quiet box; this one was shown non-zero in the real window.

### 16.1 The live-set series, sixth point, and the delta is the arms

| receipt | box | passed | replay-run deselected | first-pytest deselected |
|---|---|---|---|---|
| gates204c | gx10-2 | 8991 | 9016 | 13 |
| gates204d | gx10-2 | 8992 | 9017 | 13 |
| gates203 | gx10-2 | 8998 | 9023 | 13 |
| gates203b | gx10-1 | 8997 | 9023 | 13 |
| gates206b | gx10-2 | 9006 | 9031 | 13 |
| **gates208** | **gx10-2** | **9015** | **9040** | **13** |

**+9 passed and +9 deselected**, which is exactly the nine new arms (the tenth
is the inverted arm, which replaced one that already existed and so is net
zero). The replay figure moves with the suite and the **13 never moves**: it is
the live set plus the replay-marked tests, and gx10-1's row is what makes it
box-independent. The reconciliation is per file and not a net (183's lesson):
all nine are in `tests/rules/test_yield.py`, 68 collected there against 59
before.

**And the 34 that no `make test` has ever run are still 34**:
`rules/test_perception_sev.py` stops collection at its column-0
`pytest.importorskip("cv2")`, printed by the receipt's own module-skips line.
208 touches none of them.

## 17. What this task owes, and to whom

1. **The publish (step 4), gx10-1's gated restart.** The step line reads
   `/health.mind.hold.self_exempt` and `.self_exempt_by` before and after the
   first tool-calling social run, and that run's state. The 3.6 audit row's
   note is already in the tree marked **IN THE TREE, NOT YET LIVE** and gains
   the stamp of the first clean three-request remark at that restart.
2. **§14's assumption**, until one spoken non-social run is read.
3. **§11.7's population: SETTLED 19:2xZ** (two predicates, not one wrong
   number) and no longer owed. What the section now leans on is §14's
   assumption, not the count.
4. **The 27th row** (`r2218fbfb29ab`, the inner life's, refused at admission
   with no owner named) is section 1's finding and goes to brief 198's class
   census. It is NOT 208's and this file claims no mechanism for it.
5. **Not owed, and said so plainly**: no new ledger row (§13), no change to
   `submit.py`'s wire priority, and no `/health` key.
