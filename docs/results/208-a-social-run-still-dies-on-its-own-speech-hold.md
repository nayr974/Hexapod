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
