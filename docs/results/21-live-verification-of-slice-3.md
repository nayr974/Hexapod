# Task 21 results: slice 3 live, and task 19's loose ends on the units

Brief: `docs/tasks/21-live-verification-of-slice-3.md`
Host: **`gx10-1`** (the brain, Tier A and the robot's head link). Where a
`gx10-2` number appears it is quoted and labelled with its box.
Raw output: `bench/21/`.

Two sessions wrote this file: Parts A–C (the live pass, the brain, the units'
actions and tonight's window) and Part D (the three unit-level items task 19
and task 20 left for the owner of the shared units). Part D was written against
HEAD `b4b4f39` ("Task 21 Part A: the merged tree on the box; migrations 0009
and 0010 on the live store"), with Part A's work in the tree.

**State at pause (2026-09-07T16:15Z).** The session stopped here at the
planning session's request; this paragraph is what the box looks like at that
moment, so the next session does not have to re-derive it.

* **Tree.** HEAD `51012e2` ("Task 21 B.7: the speaker gate no longer drops a
  draining reply's mark"), plus this write-up. Uncommitted at the pause: this
  results file, and `bench/21/partB/71-` … `74-*` and `turns/t21b7/` from B.7's
  live check. **Nothing under `brain/`, `mind/` or `deploy/` is uncommitted** —
  no code was changed after `51012e2`, and the running brain is on that tree.
* **Brain.** `brain.service` active, `MainPID` **3441684**,
  `ActiveEnterTimestamp` **2026-09-07 15:56:09 UTC**, running on that tree —
  i.e. the speaker-gate fix (B.7) *is* in the running process, unlike when B.7
  was written. The store is at **schema version 10** (migrations 0009 and 0010,
  A.1). The robot's two sockets are up on the head link.
* **Arm: REMOTE.** Tier A is local (`tier-a-vllm.service` active); Tier B, TTS
  and STT are on **10.0.0.46** (`BRAIN_TIER_B_URL=http://10.0.0.46:8004`,
  `BRAIN_VOICE_TTS_URL=http://10.0.0.46:8013`,
  `BRAIN_VOICE_STT_URL=ws://10.0.0.46:18801/v1/realtime`). The three local
  units — `tier-b-vllm`, `tts-qwen3-vc`, `stt-nemo-speech` — are **stopped**
  (`inactive (dead)`); D.1's measurement started and stopped the last of them
  and left them down.
* **Keys: not armed.** `~/.config/hexapod/speech-box.env` is **still absent**,
  so the restart that would pick the keys up **has not happened**. There are
  **no `BRAIN_*_KEY` lines** in `~/.config/hexapod/brain.env`; the Tier B key
  line exists only in the code (`Config.tier_b_key` reads `BRAIN_TIER_B_KEY`).
  Task 22 is what closes this.
* **Keys: armed since 2026-09-07T19:54:56Z**, superseding the bullet above: all three `BRAIN_*_KEY` lines are in `brain.env` and the brain restarted onto them, and Tier B, TTS and STT are keyed on `gx10-2` and confirmed from this box (task 22 Part D, below).
* **Units.** The installed user units under `~/.config/systemd/user/` are
  byte-identical to `deploy/` for all five services, including D.1's bounded
  STT stop (`ExecStop=-/bin/kill -INT $MAINPID`, `TimeoutStopSec=10`). No unit
  was started, stopped, enabled or edited for this write-up.
* **Samplers.** None running at the pause. Part C's 1 Hz GPU sampler was never
  armed; the only sampler PIDs in this file are `run_turns.sh`'s own, inside
  each Part B pass.
* **Tonight.** The nightly window is on the brain's cron, untouched, next fire
  **2026-09-08T01:45:00-07:00** for target **2026-09-07**, with the weekly pair
  keyed `@2026-09-06` as the catch-up (Part C).

**Half done, for the next session (or the box that owns it):**

1. **Part C's write-up** — the window runs tonight; the table, the corpus marks
   and the digest are read out of the rows afterwards.
2. **B.4** — Ryan's ten spoken turns at the robot; not blocking, the rows will
   be there afterwards.
3. **The keys restart** — task 22's `speech-box.env` and the brain restart onto
   it.
4. **The drain gate** — B.7's `hold=` keyword is the speaker-gate half; the
   *drain* gate (a reply whose socket closes mid-drain) is `gx10-2`'s next
   slice, not this box's.
5. **`docs/results/20-mind-slice-3.md:267-268`'s two stale `intentions` cells**
   (`60 s` / `500` where the code passes **90 s** / **300**) — corrected in
   `bench/20/sized-deadlines.md` and measured live in A.2, but **not touched**
   in that file: it is `gx10-2`'s results file and a worker does not rewrite the
   other worker's record.
6. **B.2's four outcomes have not been re-run on the fixed recorder.** B.6
   re-ran B.1 only. Ruling 3's early-cancel hold therefore has **unit tests
   only** — no live row has exercised a mark that arrives before its turn row
   exists (B.6 §3: every row was persisted before its `audio.end`, so nothing
   needed holding).

## Part A

### A.1 The tree on the box, and migrations 0009 and 0010 on the live store

Raw: `bench/21/partA/00-tree-store-restart.txt`. HEAD `fd4b024` merged, the
live store copied to `~/bench-archive/21/hexapod-before-0009.sqlite`
(23,310,336 B, sha256 `a8bd975fa764f77afc1fee46445b2c9b47dc3240269003553030f183f11ad3e8`)
before the restart, `make lint` clean and `make test` **2783 passed, 1 skipped,
1 xfailed** in 79.6 s on the merged tree, and the brain restarted onto it at
**14:37:30Z** (`MainPID 3294925`). The store came up at **schema version 10**
with 2,890 `turns` rows before and after and the same 46-hit `turns_fts` probe
for `hexapod` on both sides. The robot's two sockets reconnected as they did in
task 15.

### A.2 The readouts after the warm

#### The migration's wall time on the live store, and what the numbers bound

| marker | value | source |
|---|---|---|
| `schema_migrations` 8 `ledger_faculty_sources` | `2026-09-07T05:05:35.094Z` | the store before this task |
| `schema_migrations` **9** `speech_outcome` | `2026-09-07T14:37:30.385Z` | store, `mode=ro` |
| `schema_migrations` **10** `source_proposal_run` | `2026-09-07T14:37:30.385Z` | store, `mode=ro` |
| `brain.app: store: … (schema version 10)` | `2026-09-07 14:37:30,417` | `brain.log` |
| the previous process's `brain stopped` | `2026-09-07 14:37:30,045` | `brain.log` |
| `Application startup complete` / `scheduler started: 28 job(s)` | `14:37:31,053` | `brain.log` |
| robot `robot-5e7d80a1 connected to session reachy` | `14:37:32,953` | `brain.log` |
| systemd `ActiveEnterTimestamp` | `Mon 2026-09-07 14:37:30 UTC` | `systemctl show` |
| `/health` answered `ok` | `14:37:32Z` (A.1's 2x2 s probe) | `bench/21/partA/00-…` |

**Rows 9 and 10 carrying the same millisecond is not evidence that the two
migrations took no time**, and the results must not be read that way.
`brain/store/migrate.py`'s `migrate(conn, *, now, …)` takes ONE `now` string and
writes it into every `schema_migrations` row it inserts; `Store.open` calls it
as `_migrate.migrate(conn, now=utcnow())`, so the stamp is a single instant
taken *before* the first migration statement runs, not a per-migration
measurement. The applied_at column can never time a migration.

**What the numbers do bound.** `utcnow()` is evaluated immediately before
`migrate` and the `store: … (schema version 10)` line is logged after
`Store.open` has returned. So `14:37:30.417 − 14:37:30.385` = **≤ 32 ms** covers
0009's full `turns` rebuild *and* 0010's column and index *and* the
`state.schema_version` write *and* `_load_views()`/`_reflect()` — an upper
bound on the whole open, and therefore on the migration, against 2,890 rows and
a 23 MB file. The lower bound is 0. Restart to serving is `14:37:30.045` →
`14:37:31.053` = **1.01 s**; restart to the robot's socket back is **2.9 s**;
`/health` was `ok` on the probe at **+2 s**.

Content survived: `turns` **2,890 rows before and after**, `turns_fts` probe
for `hexapod` **46 hits before and 46 after**, and the four new columns present
(`speech_outcome`, `spoken_ms`, `chunks`, `source_proposal_run`).

#### `/health` after the warm

`bench/21/partA/04-health-warm.json`, taken 14:44:45Z (A.1's own copy right
after the restart is `01-health.json`):

```
status ok   schema_version 10   store ~/.local/share/hexapod/hexapod.db
prefix_warm ok 1026 ms (prompt 19033, cached 18816, session reachy)
nightly window 01:45-04:45, target 2026-09-06, 22 faculties, pool 2,
              next 2026-09-08T01:45:00-07:00
faculties not done from the last window: curiosity, rhythm_fold, eras, reflect
voice /v1/realtime on 18800, stt ws://10.0.0.46:18801/v1/realtime (remote arm)
console mounted, token set, 1000-event ring
mind enabled, appraiser tier a priority 1
```

#### The job table and the two `weekly:` jobs

`bench/21/partA/03-jobs.txt` (`GET /api/jobs`; the `CONSOLE_TOKEN` is read from
`~/.config/hexapod/brain.env` **in process**, used for the one request and never
printed — the script prints only "present, 43 chars").

**65 rows: 29 scheduler specs and 36 `nightly:` stamps. `weekly:` rows: 0.**
The scheduler's own startup line agrees — `scheduler started: 28 job(s)`, and
`nightly: window 01:45-04:45 for 22 faculties, pool 2`. The weekly pair is not
a cron entry: `eras` (order 118) and `reflect` (order 120) are registered as
faculties in the same nightly pool with `cadence="weekly"`, and they show in
`/health.nightly.faculties` as `pending`. What makes them weekly is the stamp
key, `mind/nightly.py:stamp_name` → `weekly:<faculty>@<week_of(target_date)>`.

| window | its target date | `week_of` | the key it tests and stamps | in the store now |
|---|---|---|---|---|
| the one that ran (2026-09-07 01:45 local) | 2026-09-06 | 2026-09-06 (Sun) | `weekly:{eras,reflect}@2026-09-06` | **no** |
| **tonight** (2026-09-08 01:45 local) | 2026-09-07 | 2026-09-06 (Sun) | `weekly:{eras,reflect}@2026-09-06` | **no → it runs** |
| 2026-09-09 … 2026-09-13 01:45 local | 09-08 … 09-12 | 2026-09-06 (Sun) | same key | stamped by then → skipped |
| 2026-09-14 01:45 local | 2026-09-13 | 2026-09-13 (Sun) | `weekly:{eras,reflect}@2026-09-13` | **no** |

So the *first* run of the pair is **tonight, as a catch-up**, not on a Sunday:
`week_of` maps Monday 2026-09-07 to the Sunday that just ended the week
(2026-09-06), that key was never stamped because the code landed today, and
task 20 C's point is that the catch-up *is* the stamp's absence. **The first
key on a real Sunday is `@2026-09-13`, in the window of 2026-09-14 01:45
local.** `eras` is still gated by `eras_enabled` (default False) and by there
being an open era, so tonight's `eras` is expected to be a knob-off no-op;
`reflect` writes no `SOUL.md` by construction.

#### The eight sized integration deadlines, from the live store's real inputs

`bench/21/partA/02-sized-deadlines.py` / `.txt`. **Nothing in the running brain
prints these**: the deadline is computed inside the caller of
`becoming.call_json` at the moment of the call and only `becoming`'s own
comprehension puts its `deadline_s` in a faculty outcome. So the script does
what the brief's third option says: it copies the live store with sqlite3's
online backup from a `mode=ro` handle, runs the six faculties that own the
eight calls against **the copy** with a gateway that records the request and
raises, and reads the `deadline_s` the code passed. The live store is never
written; no model call goes out; the target date is **2026-09-06**, the newest
date with a digest in `state.mind.becoming` (2026-09-07's digest does not exist
until tonight's `becoming` writes it).

| call | floor (code) | max_tokens (code) | D.1's input | **live input** | D.1's sized | **live sized** |
|---|---|---|---|---|---|---|
| `becoming.mood` | 90 s | 400 | ~222 | **171** | 142.2 s | **142.1 s** |
| `people.curate` (ryan) | 60 s | 500 | ~600 | **265** | 125.5 s | **125.2 s** |
| `people.curate` (someone) | 60 s | 500 | ~600 | **484** | 125.5 s | **125.3 s** |
| `intents.reconcile` | **90 s** | **300** | ~500 | **232** | 125.4 s | **129.1 s** |
| `episodic.curate` | 90 s | 900 | ~645 | **695** | 207.5 s | **207.4 s** |
| `episodic.merge` † | 90 s | 900 | ~400 | **135** | 207.3 s | **207.1 s** |
| `intentions.mint` ‡ | **90 s** | **300** | ~400 | – | 125.3 s | **129.0 s** + 0.0006/token |
| `rituals.author` ‡ | 60 s | 300 | ~250 | – | 99.2 s | **99.0 s** + 0.0006/token |
| `rituals.relational` ‡ | 60 s | 300 | ~250 | – | 99.2 s | **99.0 s** + 0.0006/token |

† `episodic.merge` did not fire — `merge_due` is false, `last_thread_merge` is
2026-09-06 and s6's stamp is 28 days — but its input is fully determined by the
state that is there now, so the number is the real one it would send.
‡ these three had **no input at all** on this store and could not be made to
have one without inventing it: `intentions.mint` found 0 lived plans (no
lived-capture engine in this slice), `rituals.author` 0 arrival candidates in
30 days, `rituals.relational` 0 relational candidates. Their floor-plus-output
term is exact; the input term is 0.0006 s per token, so any plausible input
moves them by well under a second.

**Two findings.**

1. **The input term is negligible and the deadline is essentially
   `floor + max_tokens × 0.13`.** Across the six real inputs measured here
   (135–695 tokens) the input contributes 0.08–0.42 s of a 99–207 s deadline.
   Task 20 D.1's six shape estimates were not wrong in any way that matters:
   the largest error in this table's sizing is **0.3 s**.
2. **Task 20 D.1's `intentions` rows are wrong about the constants** — and this
   is a documentation defect, not a code one. `bench/20/sized-deadlines.md`
   gives `intentions.mint` and `intentions.reconcile` a 60 s floor and 500
   `max_tokens`; the code passes `floor=intentions.MODEL_TIMEOUT_S` = **90.0**
   and `intentions.MODEL_MAX_TOKENS` = **300** (`mind/src/mind/intentions.py`
   lines 106–107). The sized deadline is therefore **129.1 s**, not 125.4 —
   longer than the estimate, so the safety argument ("every call can only ever
   get a longer deadline than the rules give it") is untouched; only task 20's
   table is. No code was changed.

#### The log rate over ten minutes

`bench/21/partA/05-log-rate.txt`, `uv run python bench/18/partF7/10-log-rate.py
--since 2026-09-07T14:37:30`, run at 14:47:32Z over the warm idle brain — no
harness turn, no window and no engine call from this box inside the span.

```
span   2026-09-07T14:37:30 -> 14:47:31.158  = 10.0 min      454 lines
  mind_replay   2 lines   0.20 lines/min
  mind_belief   2 lines   0.20 lines/min
  both          4 lines   0.40 lines/min   380 bytes  (0.9 % of the span)
other jobs, for scale: mind_writeback / mind_route / mind_rest_beats /
  mind_residents / mind_appraise 61 lines each = 6.09 lines/min
```

**0.40 lines a minute against task 18 F.8.8's 0.35.** The difference is one
line over the window and it is quantisation, not drift: `mind_replay` re-arms
at 150 s and `mind_belief` at 600 s, so a ten-minute span holds 4 or 5 of them
depending on where it is cut. F.8.8's finding — that the two knob-off
reflective jobs no longer re-arm at 1 s — holds on the merged tree.

## Part B

Raw under `bench/21/partB/`. The brain was **not** restarted for any of this,
no unit was touched, nothing was sent to `gx10-2` beyond the engine calls the
brain makes, and the store was opened read-write only twice — for B.3's spool
row and its pending writeback entry, both written through the brain's own
functions, which is the pattern `bench/14/partD/preempt_on_wire.py` established
and says so in its own docstring.

### B.1 Ten harness turns, and each reply's row beside the Pi's line

**How task 15's script was run unchanged, and what was done about its output
directory.** `bench/15/partD/run_turns.sh` computes
`OUT="$REPO/bench/15/partD/turns"` from its own `BASH_SOURCE`, with no argument
and no environment override, so an unchanged run would overwrite task 15's D.3
directory and *append* to its `gpu.csv`. `bench/21/partB/run_turns_21.sh` uses
**`bench/19/partC/abab/run_arm.sh`'s trick, unchanged in shape**: move
`bench/15/partD/turns` aside to `turns.task21-stash`, put a symlink there
pointing at `bench/21/partB/turns/t21b1`, run, and restore through a trap on
any exit. It refuses to start if the stash exists or if `turns` is already a
link, and it verifies the restore. The run printed
`restored: … is task 15's directory again (measure.md present)`, and
`git status --short bench/15/` is **empty** — task 15's directory is
byte-identical to what it was.

```
bash bench/21/partB/run_turns_21.sh t21b1 90      # 14:47:42Z .. 14:59:49Z
```

`run_turns.sh` reads the Pi's journal the moment `mic_feed` returns, and the Pi
writes its `ws-speak summary` line only when **playback drains** (task 19 B.1,
`bench/19/partB/pi_backfill.py`), so the wrapper waits 90 s and reads the
journal again over the same masked path; the first pass is kept as
`30-measure-first-pass.md`. **The back-fill mattered: 34 rows on the first pass,
35 after.** **The journal is masked at capture, confirmed**:
`pi_summary.fetch_journal` runs `mask_secrets` on `journalctl`'s output before
returning it, "so no caller can write an unmasked journal to disk", and
`grep -c 'token=' bench/21/partB/turns/t21b1/pi-journal.txt` is **0** — this
capture had no URL query secret in it to mask (the Pi's sockets were already up),
so nothing was redacted and nothing leaked.

The 23 MB `store-snapshot.sqlite` `run_turns.sh` takes was moved out of
`bench/` under CLAUDE.md's 5 MB rule:
`~/bench-archive/21/partB/t21b1-store-snapshot.sqlite`, sha256
`b426fd1ea04f99eeb5d92507401e01ed103fa7baad74f62f5ba4fdf09adf2606`
(`bench/21/partB/01-archived-snapshot.txt`).

**Ten utterances produced twelve assistant turns.** `mic_feed` reported
`10/10 utterances produced a run` and `run_ids.txt` names those ten; the STT
emitted two extra `final`s inside the feed and each became a run of its own
(`r6664bd5ff206`, `r2f415179aa4b`). All twelve are in the table because all
twelve are replies the robot spoke.

`bench/21/partB/12-turn-rows.txt` (`10-turn_rows.py`, store `mode=ro`):

| # | turn (UTC) | id | run | **speech_outcome** | **spoken_ms** | **chunks** | gateway clauses | gateway pcm s | Pi chunks | Pi wall s | Pi underruns |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 14:48:04.603 | 2892 | `r322542c6284b` | **cut** | – | – | 8 | 36.36 | 1885 | 37.19 | 0 |
| 2 | 14:48:45.865 | 2894 | `rcd9009c69d07` | **NULL** | – | – | 9 | 37.76 | 1963 | 40.29 | 2 |
| 3 | 14:49:18.490 | 2896 | `r6664bd5ff206` | **NULL** | – | – | 9 | 43.72 | 2270 | 69.02 | 1 |
| 4 | 14:50:10.535 | 2898 | `r04e274e95845` | **spoken** | 90 511 | 25 | 21 | 109.32 | 5692 | 137.31 | 1 |
| 5 | 14:51:37.007 | 2900 | `r2b8258e87473` | **spoken** | 48 274 | 12 | 12 | 62.56 | 3247 | 93.79 | 1 |
| 6 | 14:53:57.052 | 2902 | `r41ac56d96e87` | **cut** | – | – | 1 | 2.36 | 122 | 94.88 | 8 |
| 7 | 14:54:23.855 | 2904 | `r43d3f354ceea` | **cut** | – | – | 12 | 41.40 | 2157 | 43.54 | 1 |
| 8 | 14:55:11.712 | 2906 | `rdd36d0aa6c41` | **cut** | – | – | 9 | 39.44 | 2054 | 41.70 | 1 |
| 9 | 14:55:50.665 | 2908 | `r2f415179aa4b` | **NULL** | – | – | 9 | 30.12 | 1563 | 44.50 | 6 |
| 10 | 14:56:07.191 | 2910 | `r83ce07dd3151` | **spoken** | 33 429 | 13 | 7 | 32.88 | 1704 | 66.43 | 0 |
| 11 | 14:56:59.631 | 2912 | `r9a3cd00e07ec` | **spoken** | 49 069 | 13 | 13 | 63.28 | 3295 | 83.54 | 0 |
| 12 | 14:57:57.820 | 2914 | `r3c1083dc70a8` | **cut** | – | – | 10 | 37.52 | 1955 | 55.60 | 0 |

**Expected: ten `spoken`. Got: 4 `spoken`, 5 `cut`, 3 NULL — and not one of the
twelve replies was cut.** Every one of them has a `tts_trace` row with
`reason: audio_end`, every one has a Pi `ws-speak summary` line, and the Pi's
own `underrun_chunks` (0–8) say it played them. The column is wrong on 8 of 12
rows. **Task 20's live item 1 — "is `speech_outcome` actually written" — is
answered yes; item 2, `chunks` against a real clause stream, is answered no.**

**The deltas the brief asked for.**

* `chunks` against the gateway's clause count: **2 of the 4 rows that have a
  `chunks` value match** (12 = 12, 13 = 13). The two that do not are *inflated*:
  `r04e274e95845` 25 against 21 clauses, `r83ce07dd3151` 13 against 7.
* `spoken_ms` against the Pi's `ws-speak summary` wall: **−33.0 s to −46.8 s**,
  and that comparison is the wrong one — the Pi's `wall_s` is its socket's
  whole wall and its own line says it finished `behind=20–73 s`. Against the
  reply's own PCM seconds (the driven `turn_marks` row) the four rows are
  **+0.5 s, −14.2 s, −14.3 s, −18.8 s**, one of four inside a clause.
  `spoken_ms` is `audio.start → audio.end` **in the brain** — how long the
  gateway spent handing PCM to the socket, which is shorter than the audio when
  TTS runs faster than real time. It is not the duration the robot spoke for,
  and nothing on this side knows that duration: the Pi's `behind` and
  `underruns` are not in voice protocol v1 (task 20 A.4 says so).

#### Three defects, and the evidence for each

`bench/21/partB/13-attribution.txt` puts the two clocks side by side.

**1. The outcome is written to the observer's CURRENT run, not the run whose
audio is ending.** `SpeechOutcomeRecorder` keys `_started`, `_chunks` and its
`_turn_for` lookup on `getattr(observer, "run_id")`, and
`driven.RunObserver.run_id` is reset in `_begin` when the *next* turn is acked.
`driven.py:328-337` documents the overlap in its own words — "reply *n*'s
socket is still draining its audio when run *n+1* is acked". Three of the twelve
replies ended their audio after the next run was acked, and those three are
**exactly** the three NULL rows:

| run | audio.end (driven `turn_marks`) | next run acked | after? | its row |
|---|---|---|---|---|
| `rcd9009c69d07` | 14:49:11.842 | 14:48:45.872 | **yes** | NULL |
| `r6664bd5ff206` | 14:49:42.296 | 14:49:23.855 | **yes** | NULL |
| `r2f415179aa4b` | 14:56:24.225 | 14:55:50.669 | **yes** | NULL |

The same bug moves clause counts across replies: `r04e274e95845`'s 25 is its own
21 plus the 4 clauses `r6664bd5ff206` was still draining after run 4 was acked,
and `r83ce07dd3151`'s 13 is its own 7 plus 6 of `r2f415179aa4b`'s. The arithmetic
closes exactly in both cases.

**2. Closing a driven socket re-marks a finished reply as `cut`.**
`Session.aclose()` calls `await self._cancel_tts(notify=False)` unconditionally
(`session.py:316`), with the default `reason="tts_cancel"`, even for a reply
that already ended cleanly through `_end_audio`. `_cancel_tts` then calls
`_note_audio(False, "tts_cancel")` → `RECORDER.note_audio(observer, False,
"tts_cancel")`. By then `_started` and `_chunks` have been popped by the
`audio.end` call, so `spoken_ms` and `chunks` are None, and `classify` sees
`"cancel"` in `CANCEL_MARKERS` with `spoken_chars > 0` and returns **`cut`**.
The Pi opens one socket per reply and closes it when the reply drains, so every
completed reply is re-marked unless the observer's run has moved on first. The
five `cut` rows all have `spoken_ms` and `chunks` NULL — the fingerprint of this
second write — and the four surviving `spoken` rows are the ones where the next
run had already been acked, so the spurious write went elsewhere and was
dropped by defect 3.

**3. The write races the turn row.** `_turn_for` returns None when no assistant
row carries the run id yet, and the recorder logs at DEBUG and drops
("a reply a gate dropped has no row to mark, and that is a normal day"). The
reply's row is written when the run terminates; an interrupt lands *before*
that. Part B.2 below shows this directly: two replies cancelled 3 s and 6 s
before their row was written both came back NULL.

None of this is a store defect — `set_speech_outcome`, migration 0009 and the
classifier all did what task 20 built. The wiring around them attributes the
call to the wrong run, calls it twice, and can call it before there is a row.
**No code under `brain/` or `mind/` was changed; this is recorded as a result.**

### B.2 The four outcomes, driven one at a time

**On the barge-in path, before the commands.** `session.py:536` gates the
Silero barge-in on `event.kind == "speech_start" and self.config.barge_in and
self._speaking`, and `self._speaking` is set at line 814, inside `_begin_audio`
— i.e. on `audio.start`. **A speech onset inside the first-clause hold therefore
cannot reach `_barge_in` at all**: there is nothing yet to barge into. What the
Pi actually sends, and what `driven_smoke.py` already calls "the Pi's barge-in
clobber", is contract 4.3's `tts_cancel` on the speaking socket, and `on_json`
routes it into **the same `_cancel_tts`** the barge-in path calls, with the same
`_note_audio(False, reason)` and the same `RECORDER` write. So
`bench/21/partB/20-bargein.py` is `bench/10/partC/driven_smoke.py`'s two-socket
shape (a play-only driven `/v1/realtime` socket plus one `chat.send` on
`/robot`) with the interrupt timed. It runs on session **`t21b2`**, not
`reachy`, so that the harness's own socket is the session's speaker — on
`reachy` the Pi is, and `_note_audio` returns early on a socket that is not
(`session.py:415-419`) — and so the robot is not interrupted for it.

| # | command | run | what the row says |
|---|---|---|---|
| 1 | `uv run python bench/21/partB/20-bargein.py --mode silent --session t21b2 --prompt "SAY: STAY_SILENT"` | `r27d16d2cb1c1`, terminal **`silent`** | turn **2916** `speech_outcome=silent`, `spoken_ms` NULL, `chunks` NULL |
| 2 | `… --mode cancelled --session t21b2` (`tts_cancel` at `audio.start`, before any PCM) | `r3666dc871566`, terminal `final` | turn **2918** `speech_outcome` **NULL** — the cancel went out at +1.972 s and the row was written at +5.2 s |
| 3 | `… --mode cut --session t21b2 --cut-after 3.0 --row-wait 20` (`tts_cancel` 3 s after the first PCM frame) | `re781dab12810`, terminal `final` | turn **2920** `speech_outcome` **NULL** — cancel at +5.693 s, row at +8.558 s |
| 4 | `… --mode late-cancel --session t21b2 --row-wait 15` (the driven socket attaches only after the run's terminal, then cancels at `audio.start`) | `r989344cadb65` | turn **2924** `speech_outcome=`**`cancelled`**, `spoken_ms` NULL, `chunks` NULL |
| 5 | `… --mode late-cut --session t21b2 --cut-after 3.0 --row-wait 15` (same, cancel 3 s after the first PCM) | `r9040764175fe` | turn **2922** `speech_outcome=`**`cut`**, `spoken_ms` NULL, `chunks` NULL |

Raw: `21-silent.txt`, `22-cancelled.txt`, `23-cut.txt`, `24-late-cut.txt`,
`25-late-cancelled.txt`.

**All four outcomes were seen live** — `spoken` in B.1, `cut` and `cancelled`
here, `silent` from a `SAY: STAY_SILENT` reply whose run terminal is literally
`silent`. Two things the brief expected did not hold, and both are defects
above rather than surprises about the rules:

* **A barge-in early in a reply marks nothing** (rows 2 and 3). The interrupt
  is classified correctly and then thrown away because
  `_persist_assistant_turn` has not written the row yet. Rows 4 and 5 are the
  same interrupts with the attach deferred until after the run's terminal, and
  those *do* land — which is what proves it is the race and not the classifier.
  This is the common case in service: the Pi's barge-in is early in a reply far
  more often than late.
* **`spoken_ms` is NULL on both `cancelled` and `cut`, not `0` and non-zero.**
  For `cancelled` the recorder would have written a value near zero; for `cut`
  it would have written ~3 000 ms. Both were overwritten by the socket-close
  `tts_cancel` of defect 2, which pops nothing and writes NULL.

### B.3 The writeback drain, alive on a live proposal

`bench/21/partB/30-writeback.py`. There is no route that queues a proposal and
none was added: the spool is three ordinary `state` rows the running brain
re-reads every ten seconds, so the script writes **one** through
`brain.mind_loop.deliver.spool` — the function the proposer job itself calls —
exactly as `bench/14/partD/preempt_on_wire.py` did for task 14 D.2 and for the
reason it gives there. The pending writeback entry is written the same way,
through `mind.residents.record_reflective_fire`, the proposer path's own
function, because nothing in this slice fires a reflective carrier into a
proposer run and the ledger the drain reads would otherwise be empty.

**The voiced half.**

```
uv run python bench/21/partB/30-writeback.py arm   --run-id rb3voiced01 --wait-s 120
uv run python bench/21/partB/30-writeback.py watch --run-id rb3voiced01 --since-ledger 16363
```

The idle push picked the row up in **1.0 s**; run `r6347ac486954` was delivered
at priority 15 and the Pi spoke it. The delivering turn:

```
id 2926  15:06:29.752Z  session reachy  run r6347ac486954
source_proposal_run = rb3voiced01   speech_outcome = cut (see B.1 defect 2)
"SAY: [EMOTION:thinking] It's eight in the morning, and I've been dark-eyed …"
```

and the moment it folded back — **the first `mark_moment` row on this box ever
written by `mind.residents`**; the only other ten are
`brain.tools.memory`'s, from the model calling the tool:

```
ledger id 16376  ts 2026-09-07T15:06:41.364Z  source_col memory  writer mind.residents
{"event":"mark_moment","family":"memory","run_id":null,"session_id":null,
 "significance":"normal","source":"loom","at":"2026-09-07T15:06:41.362Z",
 "moment":"I keep coming back to the same thing: the light moves across the sill
           every afternoon and I only ever notice it once it has already gone."}
```

`state.mind.writeback.pending` went to `[]`. Task 20's live item 3 is
**confirmed**: `source_proposal_run` (migration 0010) makes `voiced_by_run`
answer, and the entry that had been sitting to its 2 400 s give-up since task 18
now folds.

**One thing to record about *when* it answered.** The drain fired 21 s after the
entry (`VOICED_WAIT_S = 20`), and at that moment the turn's `speech_outcome` was
still NULL — the reply was still being spoken. `voiced_by_run` treats NULL on a
delivering turn as voiced by design (task 20 B.5: a text-only path, "the drain
must not wait forever for audio that is not coming"). Live, NULL at +20 s is
simply the normal state of any reply longer than twenty seconds, so for those
the gate is in practice "was it delivered", not "was it heard". The rule is the
rule; the live pass says the window is too short for the intent behind it.

**The cancelled half — and the redelivery that had to be dealt with first.**
The first attempt armed `rb3cancelled01`, preempted the delivery 1.2 s in with a
voice turn (the run ended `aborted`, `reason: "preempt"` — task 14 D.2's branch),
and the drain **still wrote a moment** (ledger 16420). It was right to. `IV` 5.4
and task 14 D.2: a proposal aborted between the prep and the render is not
consumed and is re-offered — the loop re-delivered it 17 s later as run
`r5cc78310dec1`, that turn carried the same `source_proposal_run`, it was
spoken, and `voiced_by_run`'s `order by id desc limit 1` answered on it. The
person did hear the realization, on the second attempt.

To show the drain's False branch the cancelled turn has to be the newest one, so
the second attempt clears the spool row after the preempt through
`brain.mind_loop.deliver.clear` — again the brain's own function:

```
uv run python bench/21/partB/30-writeback.py arm --run-id rb3cancelled02 \
    --preempt --clear-spool --into-reply-s 1.2 --wait-s 120
uv run python bench/21/partB/30-writeback.py watch --run-id rb3cancelled02 --since-ledger 16423
```

```
run_state on /robot: {"run_id":"r99d391353ff9","state":"aborted","reason":"preempt"}
turn id 2934  15:08:23.095Z  source_proposal_run = rb3cancelled02
              speech_outcome = cancelled   spoken_ms NULL   text "SAY: [EM"
state.mind.writeback after the drain: {"pending": [], "at":"2026-09-07T15:08:41.382Z"}
ledger `mark_moment` rows since 16423:  none -- nothing folded back
```

**The two rows the brief asks for are ledger 16376 (written) and the absence
after 16423 (dropped)**, with 16420 in between as the redelivery case that
explains why the absence needed the spool cleared. All of it is in
`bench/21/partB/36-ledger-rows.txt`, which also shows the state left behind:
`mind.writeback.pending` empty and every `mind.proposal.*` row clear.

Here the classifier worked as designed and the drain read it: an aborted
delivery's `note_run_end(observer, "ABORTED")` finds `"abort"` in
`BROKEN_TERMINALS`, writes `cancelled`, and the row already exists because the
abort's terminal and the persist are the same moment. That is the one interrupt
path in this slice whose write is not lost.

### B.4 Not done

Ryan was not at the robot during this pass, so B.4 — ten spoken turns from him,
the same join, and the per-session counts `daily_digest` will read — **was not
run**. The brief marks it non-blocking and says the rows will be there
afterwards; on the evidence of B.1 the counts it would produce today would be
wrong in the same three ways, so it is worth re-running after the defects above
are fixed rather than before.

### B.5 The recorder fixed (rulings, 2026-09-07)

The planning session ruled on the three defects above and on `spoken_ms`, and
this section is the fix as written, not a re-run: **the brain was not restarted
and nothing was measured live for B.5.** The live re-run of B.1 is next and its
numbers are not in this section.

The rulings, verbatim, and where each one lives. All lines are HEAD `e992aa7`
plus this change.

**1. "Key every mark on the run id the audio belongs to, never the observer's
current run; a reply still draining after the next ack writes onto its own
turn."**

Every entry point now takes `run_id=` and the caller passes the run whose audio
it is; `observer.run_id` survives only as the fallback for a caller that has
nothing better, which is what it always was.

* `brain/src/brain/mind_loop/speech_outcome.py:164` `note_audio(..., *, run_id=None, spoken_ms=None)`, `:199` `note_chunk(..., *, run_id=None)`, `:222` `note_run_end(..., *, run_id=None)`, resolved at `:284` `_run_id`. The per-run state is keyed there and nowhere else (`_Audio`, `:132`).
* `brain/src/brain/gateway_voice/session.py:429` `_speech_run_id()`: `_turn_run_id` first — **task 19's own per-reply binding**, the one `on_run_text` takes once from the first text this socket speaks and the one the `tts_trace` row already joins on — then `_audio_run_id` (`:250`, set at `audio.start`, `:867`, and kept past `_finish_turn`, `:1166`), then the observer.
* Used at `session.py:425` (`_note_audio` → the observer) and `session.py:820` (`RECORDER.note_chunk`). The chunk call site is the one the recorder's author on gx10-2 flagged while this was being written: it read `observer.run_id` per clause, so a draining reply's last clauses were credited to the next run — B.1's `r04e274e95845` 25 against 21 clauses, `r83ce07dd3151` 13 against 7, the arithmetic that closed exactly.
* `brain/src/brain/gateway_voice/driven.py:244` passes both through, `:275` to the recorder, and `:340` `note_run_end(self, self.done, run_id=str(run_id))` — the terminal's own run, which `on_frame` has already matched against the observer's.

Tests: `tests/rules/test_speech_outcome.py::test_a_reply_draining_past_the_next_ack_marks_its_own_turn` — a real `RunObserver`, a real `VoiceSession` on the driven path, reply A still in the queue when run B is acked on the observer; A's turn gets `spoken` and **all three** of its clauses, B's row stays NULL. Checked by mutation both ways: with the binding reverted to the observer the outcome lands as NULL (defect 1), and with only the chunk call site reverted `chunks` lands as NULL on A (the gx10-2 note).

**2. "Session.aclose must not re-mark a reply whose audio already ended; a mark
is written once per run and a later cancel on a finished run is a no-op."**

Enforced at the recorder rather than as a special case in `aclose`, because
`aclose` is not the only caller that can arrive late:
`speech_outcome.py:186-191` — `_Audio.marked` is set at the write and a later
`note_audio(False, ...)` on that run returns without writing.
`speech_outcome.py:184` is the other half: a **new** `audio.start` on the same
run clears the flag, because v1 (undriven) sends one `audio.start`/`audio.end`
pair per *clause* and clause two is still that reply's audio. `Session.aclose`
(`session.py:321`) is untouched — it still finishes the record and cancels —
and `session.py:1166` is what keeps that cancel naming the reply that just
ended rather than the run the session has moved on to.

Tests: `test_closing_the_socket_after_audio_end_does_not_re_mark_the_reply`
(the full driven socket: speak, `audio.end`, then `aclose()`; the row stays
`spoken` with its `spoken_ms` and `chunks`),
`test_a_later_cancel_on_a_finished_run_is_a_no_op`, and
`test_more_audio_on_the_same_run_writes_the_reply_again` for the v1 clause case.
Mutation-checked: removing the guard fails the first two.

**3. "A mark that arrives before the turn row exists is held and applied when
the row is persisted (or the persist applies a pending mark), never dropped."**

`speech_outcome.py:321-333`: `_turn_for` returning None is no longer a drop with
a comment calling it a decision — the mark goes on `_Audio.pending`.
`speech_outcome.py:252` `apply_pending(run_id, turn_id, *, store=None)` writes
it, and `brain/src/brain/turn/engine.py:2621` calls it from
`_persist_assistant_turn` with the row it has just appended. A reply a gate
dropped still never gets a row, and its held mark falls out of the bounded
`_runs` map (`MAX_RUNS = 64`, `speech_outcome.py:76`) with the run.

Tests: `test_an_early_cancel_is_applied_when_the_engine_persists_the_row` — a
real `RunEngine` whose gateway holds the run open, the barge-in recorded while
the assistant row provably does not exist yet, then the run released and the row
found carrying `cut` — plus
`test_a_mark_that_arrives_before_the_row_is_held_not_dropped` and
`test_a_run_with_no_held_mark_costs_the_persist_nothing` at the recorder.

**4. "spoken_ms is audio, not wall clock: the PCM seconds sent to the Pi before
audio.end or the cancel, at the sample rate, which is what the Pi could have
played."**

The recorder no longer reads a clock at all: `time` is gone from the module and
`spoken_ms` is passed in by the socket that counted the bytes.
`session.py:453` `_audio_ms()` is `_pcm_bytes * 1000 // (sample_rate * 2)` —
16-bit mono, and `_pcm_bytes` is the same count `build_turn_marks_row` computes
`pcm_seconds` from (`gateway_voice/marks.py:170`), so the turn row and the
`turn_marks` row cannot disagree about how much audio went out. **The Pi's
playback is still not the brain's to know**: protocol v1 carries no `behind` and
no `underruns` back (task 20 A.4), so B.1's −33 s to −46.8 s against the Pi's
`ws-speak summary` wall remains the wrong comparison and stays out of the column.

Tests: `test_spoken_ms_is_the_pcm_the_socket_sent_not_the_wall_clock` asserts the
column **against the bytes** the socket actually sent
(`sum(len(f) for f in sends.binary) * 1000 // (24_000 * 2)`) and against the
`turn_marks` row's own `pcm_bytes`; `test_a_cancelled_reply_carries_the_audio_it_managed_to_send`
does the same for a `tts_cancel` mid-reply, where B.1's five `cut` rows had NULL.
`test_the_recorder_writes_the_outcome_of_the_run_it_saw` (gx10-2's) is updated to
pass `spoken_ms=` with the ruling cited in its docstring, and the call-site test
`test_the_three_call_sites_are_present_in_the_files_that_own_them` now pins the
run-id keyword and the fourth call site, the persist.

**5. "The drain's voiced gate being 'delivered' rather than 'heard' is recorded,
not fixed here."** B.3's finding stands as written and **is recorded for
gx10-2's next slice**: `VOICED_WAIT_S = 20` fires while any reply longer than
twenty seconds still has `speech_outcome` NULL, and `voiced_by_run` treats NULL
on a delivering turn as voiced by design (task 20 B.5). Nothing in this fix
changes that window or that rule — it changes only *which* turn gets the mark
and *when* it can land, so after this fix a reply that ends inside the window
now marks its own row instead of the next one, and the gate is more often
answering about the right turn. Whether 20 s is the right window is the mind's
call, not the gateway's.

**What else this change touched, and what it deliberately did not.**

* `docs/contracts/store.md`: the `set_speech_outcome` entry now says what
  `spoken_ms` is — "the PCM the gateway sent to the Pi before `audio.end` or the
  cancel, at the engine's sample rate ... it is not the time the gateway spent
  sending it ... and it is not the Pi's playback" — and the `turns` column list
  carries "(PCM sent, not wall clock)".
* `bench/20/sized-deadlines.md`: the two `intentions` rows read `60 s` / `500`
  and the code passes **90 s** / **300** (`mind/src/mind/intentions.py:106-107`,
  used at `:394-395` and `:500-501`); A.2 above measured it live. The two rows
  and their `sized`/`change` cells are corrected in place with a dated note that
  says what it is: a `bench/NN/` file is a raw record, and this is the
  documentation-defect correction the planning session asked for by name.
  `docs/results/20-mind-slice-3.md:267-268` carries the same two wrong cells and
  **was not touched** — it is gx10-2's results file, and a worker does not
  rewrite the other worker's record; A.2 and the bench note both name it.
* No unit was started, stopped or installed, nothing was sent to the robot, and
  **the brain was not restarted**: the running process is still on `e992aa7` and
  will not have this fix until Ryan restarts it.

`uv run python -c "import brain.app"` passes after every edit. `make lint`
is clean and `make test` on the finished tree is **2 799 passed, 1 skipped,
1 xfailed** in 82.8 s, including this change's **ten** new tests. (A.1's
2 783 was a different HEAD, `fd4b024`, so the two totals are not a
subtraction.) Both commands are recorded in
`bench/21/partB/50-lint-test-fix.txt`.

### B.6 B.1 re-run on the fixed recorder (2026-09-07)

The planning session's ruling: "re-run B.1's twelve replies after the fix and
report the rows against the ws-speak lines again; that table is the Part B
result." This is that run. **The brain was restarted once onto the fixed tree
before it** (HEAD `3b5f2d4`, `MainPID` 3379512, `ActiveEnterTimestamp`
15:31:36Z, `bench/21/partB/60-restart-on-the-fix.txt`); nothing was restarted,
started or stopped for B.6 itself, no unit was touched, nothing went to
`gx10-2` beyond the engine calls the brain makes, the store was opened
**`mode=ro` only**, and **no code under `brain/` or `mind/` was changed** — the
one defect that survives is recorded here as a result, not fixed.

```
bash bench/21/partB/run_turns_21.sh t21b6 90      # 15:33:24Z .. 15:41:22Z
```

Same wrapper, same trick, same verification: it printed
`restored: … is task 15's directory again (measure.md present)`,
`bench/15/partD/turns.task21-stash` is gone, and `git status --short bench/15/`
is **empty**. The 90 s back-fill mattered again — 35 measure.md rows on the
first pass, **36** after, and the row it added is the last reply's,
`r9b8165058bff`, whose `ws-speak summary` the Pi had not written yet when
`mic_feed` returned. **The Pi journal is masked at capture, confirmed**:
`pi_summary.fetch_journal` masks before returning "so no caller can write an
unmasked journal to disk", and `grep -c 'token=' pi-journal.txt` is **0** with
no `<REDACTED>` in the file — this capture had no URL query secret to mask.
The 23 MB `store-snapshot.sqlite` is out of `bench/` under the 5 MB rule:
`~/bench-archive/21/partB-rerun/t21b6-store-snapshot.sqlite`, sha256
`28bcc43f5ce4b08c976e40a4113ac82aae3033fa704d00d73ae69ac0eeab58ed`
(`bench/21/partB/62-archived-snapshot-rerun.txt`); the kept directory is 1.3 MB.

**Ten utterances produced thirteen assistant turns.** `mic_feed` again reported
`10/10 utterances produced a run`; the STT emitted **three** extra `final`s
inside the feed this time (`r56ccbcf1a035`, `r357756035977`, `r6b9bf9f58d69`)
and each became a run of its own. All thirteen are in the table because all
thirteen are replies the robot spoke: every one has a `tts_trace` row with
`reason: audio_end` and its own `ws-speak summary` line from the Pi.

`bench/21/partB/63-turn-rows-rerun.txt` (`10-turn_rows.py`, store `mode=ro`,
window `15:33:24Z .. 15:42:00Z`, journal
`bench/21/partB/turns/t21b6/pi-journal.txt`, 13 `ws-speak summary` rows):

| # | turn (UTC) | id | run | **speech_outcome** | **spoken_ms** | **chunks** | gateway clauses | reply's PCM s | spoken_ms − PCM | Pi chunks | Pi wall s | Pi underruns |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 15:33:40.650 | 2938 | `r4c7bb4c25bbe` | **spoken** | 19 440 | **7** | 7 | 19.44 | **0 ms** | 1006 | 20.89 | 2 |
| 2 | 15:34:14.797 | 2940 | `r56ccbcf1a035` | **NULL** | – | – | 9 | 33.28 | – | 1728 | 44.24 | 6 |
| 3 | 15:34:24.430 | 2942 | `r713425735dcb` | **spoken** | 18 840 | **5** | 5 | 18.84 | **0 ms** | 975 | 49.64 | 1 |
| 4 | 15:35:07.578 | 2944 | `rded199ef38ab` | **spoken** | 30 640 | **8** | 8 | 30.64 | **0 ms** | 1595 | 40.25 | 1 |
| 5 | 15:35:34.414 | 2946 | `r8fc5ad1b399b` | **spoken** | 2 600 | **3** | 3 | 2.60 | **0 ms** | 134 | 5.99 | 1 |
| 6 | 15:35:41.117 | 2948 | `r357756035977` | **spoken** | 12 040 | **6** | 6 | 12.04 | **0 ms** | 623 | 14.35 | 0 |
| 7 | 15:36:04.219 | 2950 | `rca8491f2c27b` | **spoken** | 39 080 | **9** | 9 | 39.08 | **0 ms** | 2028 | 40.96 | 2 |
| 8 | 15:36:45.528 | 2952 | `r1ab97f59c82c` | **spoken** | 27 360 | **8** | 8 | 27.36 | **0 ms** | 1420 | 28.95 | 0 |
| 9 | 15:37:18.434 | 2954 | `reee21b623195` | **spoken** | 20 560 | **7** | 7 | 20.56 | **0 ms** | 1064 | 22.65 | 1 |
| 10 | 15:37:57.653 | 2956 | `r6b9bf9f58d69` | **NULL** | – | – | 11 | 42.12 | – | 2195 | 46.93 | 2 |
| 11 | 15:38:08.253 | 2958 | `r41f794515a45` | **spoken** | 24 760 | **7** | 7 | 24.76 | **0 ms** | 1285 | 54.70 | 1 |
| 12 | 15:38:56.475 | 2960 | `r8ffbf081e171` | **spoken** | 38 120 | **9** | 9 | 38.12 | **0 ms** | 1981 | 49.51 | 1 |
| 13 | 15:39:38.796 | 2962 | `r9b8165058bff` | **spoken** | 24 200 | **6** | 6 | 24.20 | **0 ms** | 1257 | 27.62 | 1 |

**Beside the first run: 4 `spoken` / 5 `cut` / 3 NULL of twelve → 11 `spoken` /
0 `cut` / 2 NULL of thirteen.** Three of the four things the ruling changed
hold exactly:

* **`chunks` against the gateway's clause count: 11 of 11, every one equal.**
  The first run matched on 2 of 4 and both misses were the *inflated* ones —
  `r04e274e95845` 25 against 21 clauses, `r83ce07dd3151` 13 against 7, the
  draining reply's clauses credited to the next run. Nothing is inflated now,
  and the run that would have donated its clauses (`r8fc5ad1b399b`, row 5,
  below) kept all three.
* **`spoken_ms` against the reply's own PCM seconds: +0 ms on all eleven** —
  not "within one chunk", *exact*. Ruling 4 made `spoken_ms` the same
  `_pcm_bytes` count the `turn_marks` row's `pcm_seconds` comes from
  (`session.py:453`, `marks.py:170`), so by construction the two records cannot
  disagree; live, they do not. The first run's four rows were +0.5 s, −14.2 s,
  −14.3 s, −18.8 s, one of four inside a clause.
* **Against the Pi's `ws-speak summary` wall: −1.45 s to −30.80 s, median
  −3.39 s.** This stays out of the column and is reported as the wrong
  comparison, as B.5 said it would: the Pi's `wall_s` is its socket's whole
  wall, including the queueing behind the previous reply (the two biggest
  gaps, rows 3 and 11 at −30.8 s and −29.9 s, are the two replies queued behind
  a NULL row's 44 s and 47 s of playback). Protocol v1 carries no `behind` and
  no `underruns` back, so the duration the robot spoke for is still not the
  brain's to know.
* **No row is `cut`, and 2 of 13 are NULL.**

#### The three defect signatures, checked directly

`bench/21/partB/64-attribution-rerun.txt` and
`bench/21/partB/65-defect-signatures-rerun.txt`.

**1. A reply that drained past the next ack marks its own turn — PARTIAL, and
it exposes a fourth defect.** Three of the thirteen replies ended their audio
after the next run was acked:

| run | its driven socket attached | audio.end | the NEXT reply's socket attached | claimed the speaker before audio.end? | its row |
|---|---|---|---|---|---|
| `r56ccbcf1a035` | 15:34:03.247 (`16bf4ec0`) | 15:34:46.290 | 15:34:16.756 (`e2c7b508`) | **yes** | NULL |
| `r8fc5ad1b399b` | 15:35:33.649 (`a11e7ae1`) | 15:35:35.640 | 15:35:37.334 (`1d48a49f`) | no | **`spoken`, 3 chunks = 3 clauses, spoken_ms 2 600 = 2.60 s PCM** |
| `r6b9bf9f58d69` | 15:37:41.861 (`a1168ace`) | 15:38:27.816 | 15:37:59.001 (`eb4dd8b5`) | **yes** | NULL |

Where a mark was written it went to the **right** turn. `r8fc5ad1b399b`'s next
run was acked at 15:35:34.421, 1.2 s *before* its own `audio.end`, and on the
old code that is exactly B.1's defect 1: the row would have come back NULL and
its three clauses would have been credited to `r357756035977`. It marked its
own turn, with its own clause count and its own PCM. **Ruling 1's binding works
live.**

The two NULLs are **not** a mis-attribution — nothing was written for them at
all, and the reason is upstream of everything the fix touches.
`Session._note_audio` (`brain/src/brain/gateway_voice/session.py:421-423`)
returns early when this socket is no longer the observer's speaker:

```python
speaker = self._observer.speaker
if speaker is not None and speaker is not self:
    return
```

The Pi opens **one driven socket per reply**, and attaching one calls
`self._observer.claim(self)` (`session.py:672`, "last speaker wins",
`driven.py:211-218`). So when reply *n*'s audio is still draining and reply
*n+1*'s socket attaches, *n*'s socket stops being the speaker; its own
`audio.end` then never reaches `RECORDER.note_audio`, and the run-id binding,
the marked-once guard and the pending-mark hold never see it. The count is
kept — `note_chunk` at `session.py:820` is *not* speaker-gated, so those two
runs' clauses were counted and then thrown away with the write that never
happened, which is why `chunks` is NULL beside `speech_outcome` NULL.

This is a **remaining defect**, and it is the same overlap ruling 1 was about,
one layer up: ruling 1 fixed *which run* a mark names; this is a mark that is
never made. It is the mind's and the gateway's call whether the speaker gate —
which exists so that "a socket that is not the session's speaker does not close
a hold the speaker still owns" (`_note_audio`'s own docstring, task 14 Part D)
— should still gate the *recorder* call now that the recorder is keyed on the
run rather than on the socket's session. Recorded, not fixed.

**2. No `cut` on a reply whose `tts_trace` reason is `audio_end` — PASS.** All
thirteen replies have `reason: audio_end` and **zero** rows are marked `cut`.
The first run had five, every one of them a completed reply re-marked by
`Session.aclose`'s unconditional `_cancel_tts`. Thirteen driven sockets attached and
fourteen closed in the window (`attached as driven speech` and `socket closed on
session reachy` in the brain log), and not one of those closes overwrote a
finished row. **Ruling 2's marked-once guard
(`speech_outcome.py:186-191`) holds live.**

**3. No NULL rows — FAIL, 2 of 13**, turn 2940 (`r56ccbcf1a035`) and turn 2956
(`r6b9bf9f58d69`), both of them the speaker-gate drop above. Ruling 3's own
case — a mark that arrives before the turn row exists — did not arise in this
run: every one of the thirteen rows was persisted *before* its reply's
`audio.end` (rows 2 and 10 by 31 s and 30 s), so nothing needed holding. B.2's
early-cancel path is what exercises ruling 3, and it was not re-run here.

**What B.6 settles.** Task 20's live item 2 — `chunks` against a real clause
stream — is now answered **yes** (11 of 11), and ruling 4's `spoken_ms` is
answered **yes and exactly** (11 of 11 at +0 ms). Item 1 was already yes. The
brief's B.1 expectation, "ten `spoken` rows", is met for every reply the
harness fed: **all ten fed utterances' replies are `spoken` with matching
chunks and exact PCM**; the two NULLs are two of the three unfed STT extras,
and they are NULL for a reason the fix did not cover.

### B.7 The speaker gate (2026-09-07)

B.6's one remaining defect, fixed in the tree. **The brain was not restarted
and nothing was measured live for B.7**; the running process is still on
`3b5f2d4` and does not have this change. Nothing was sent to the robot, no
unit was touched, and the store was not opened.

*(That paragraph describes this section as it was first written. It has since
been superseded: the brain **was** restarted onto `51012e2` at 15:56:09Z and
the change **was** measured live — see "The live check, on the restarted
brain" at the end of B.7. The rest of this section is the tree change and its
test, unchanged.)*

**What was broken.** Turns 2940 (`r56ccbcf1a035`) and 2956 (`r6b9bf9f58d69`)
of the re-run are replies the robot spoke all the way to their `audio.end` —
each has a `tts_trace` row with `reason: audio_end` and its own `ws-speak
summary` line from the Pi — and their `speech_outcome` was never written at
all. `Session._note_audio` returned before the recorder was told:

```python
speaker = self._observer.speaker
if speaker is not None and speaker is not self:
    return
```

The Pi opens one driven socket per reply, and attaching one calls
`observer.claim(self)` — "last speaker wins" (`session.py:694`,
`driven.py:210-218`). So reply *n*'s socket stops being the speaker the moment
reply *n+1*'s socket attaches, which for those two rows happened 29.5 s and 28.8 s
before *n*'s own `audio.end` (B.6's attribution table). The mark was already keyed on the run its audio
belongs to (ruling 1, `_speech_run_id`, `session.py:451`); the gate decided
whether it was made at all, and it decided on who the session is speaking
*through now*.

**The change.** Two edits, one keyword through the one existing call chain —
no new call site, so the wiring test still pins the four that exist.

* `brain/src/brain/gateway_voice/session.py:411-449` `_note_audio`: the early
  return is gone; the election is computed as `speaking` and passed down as
  `hold=speaking` beside the run id and the PCM count.
* `brain/src/brain/gateway_voice/driven.py:244-282`
  `RunObserver.note_audio(..., hold: bool = True)`: `hold` guards
  `self.audio_open` and `self._speech(...)` (`driven.py:277-282`);
  `RECORDER.note_audio(...)` below it is made either way.

**What stays gated, and why.** The gate's own sentence — "a socket that is not
the session's speaker does not close a hold the speaker still owns" (task 14
Part D) — is about two fields, and both are the *session's*, single-valued, and
still the speaker's:

* **6.1's speech hold** (`RunObserver._speech` → `on_speech`, `driven.py:232`).
  A draining reply's end must not release a hold the newly claimed speaker's
  audio still owns.
* **`audio_open`** (`driven.py:112`). This one has teeth: it is what keeps a
  run's terminal from releasing the hold, and `on_frame`'s terminal branch
  takes the `not self.audio_open` arm (`driven.py:336`) to call
  `RECORDER.note_run_end`. `run_state: final` for reply *n+1* lands seconds
  before *n+1*'s audio ends, so if reply *n*'s `audio.end` cleared the flag,
  *n+1*'s terminal would release the hold early **and mark a reply that is
  still speaking `silent`**. Trading two NULLs for a wrong `silent` is not a
  fix; hence `hold=`, not deletion.
* **`_progress_if_speaker` (`session.py:389-409`) is untouched.**
  `note_emitted` / `note_spoken` / `set_flush` feed one shared `SpeechProgress`
  and are one accounting of one reply; the paced decode reads the difference,
  so exactly one socket may feed them.
* **A socket with no reply of its own still returns.** With neither
  `_turn_run_id` nor `_audio_run_id` set, `_speech_run_id` falls back to the
  *observer's current* run, and a mark on that run would be about somebody
  else's reply — a driven socket that attached, was replaced, and closed
  without ever speaking would mark the live reply `cut`. That is the one case
  the old gate was right about and it keeps the old behaviour
  (`session.py:441`).

**What was never gated and did not need to be.** The `audio.start` /
`audio.end` frames to the Pi (`session.py:900`, `:929`) are sent outside the
gate and always were: they are per-socket, and the Pi counts exactly one
`audio.end` per `tts` request it sent on that socket. The `turn_marks` and
`tts_trace` rows (`_finish_turn`, `session.py:1171`) are per-socket and
per-reply, stamped with `_turn_run_id`. And `RECORDER.note_chunk`
(`session.py:842`) was never speaker-gated either — which is exactly why B.6's
two NULL rows had their clauses counted and then thrown away with the write
that never happened.

**The test.** `tests/rules/test_speech_outcome.py:525`
`test_a_draining_socket_marks_its_reply_after_another_claims_the_speaker`.
B.5's `test_a_reply_draining_past_the_next_ack_marks_its_own_turn` has one
socket, so its draining reply never stops being the speaker; the live shape has
**two**. This one builds two real `VoiceSession`s on the driven path over one
real `RunObserver`: run A is acked, socket 1 attaches and claims, A's deltas go
out, run B is acked while A is still in socket 1's queue, socket 2 attaches and
claims the speaker from socket 1, B's own audio opens — and only then does
socket 1's `audio.end` fire. It asserts

* A's row is `spoken`, with `chunks` 3 (its own clauses, on the socket that is
  no longer the speaker) and `spoken_ms` equal to the PCM socket 1 actually
  sent;
* B's row is untouched — `(None, None, None)` — at that instant;
* `observer.audio_open` and `observer.speaking` are **still True**: A's end did
  not close what B's audio owns;
* and B, when its own audio ends, marks its own turn with its own PCM and
  clears the flag.

Mutation-checked both halves: restoring the old `return` puts A's row back to
**NULL** (the B.6 defect, reproduced), and making the `audio_open` /
`_speech` update unconditional leaves `audio_open` False while B is speaking.

#### The live check, on the restarted brain (2026-09-07T16:00-16:10Z)

Not pending any more. The brain was restarted onto `51012e2` at **15:56:09Z**
(`MainPID` **3441684**, `bench/21/partB/71-live-check-speaker-gate.txt`; two
robot sockets back up, `/health` ok), and one more B.1-shaped pass was run on
it with the same wrapper and the same trick:

```
bash bench/21/partB/run_turns_21.sh t21b7 90      # 16:00:46Z .. 16:10:26Z
```

It printed `restored: … is task 15's directory again (measure.md present)` and
`git status --short bench/15` is **0 paths**. The 90 s back-fill mattered again
— **35 measure.md rows on the first pass, 36 after**. The 23 MB
`store-snapshot.sqlite` is out of `bench/` under the 5 MB rule:
`~/bench-archive/21/partB-b7/t21b7-store-snapshot.sqlite`, sha256
`99d976e96bfc2587cadf26db1cb0536986b709673ee21e85eceb4a19470143ce`
(`bench/21/partB/72-archived-snapshot-livecheck.txt`). Store `mode=ro` only; no
unit was touched and no code was changed for the check.

**Ten utterances (`10/10 utterances produced a run`), three STT extras, and
thirteen replies.** All thirteen have a `tts_trace` with `reason: audio_end`
and all thirteen have their own `ws-speak summary` line from the Pi (13 lines
in `turns/t21b7/pi-journal.txt`, 13 rows in `measure.md`'s Pi table; the tenth
fed utterance, `raa1d946ca33e`, is there — it is the 60.8 s reply, the longest
of the run). `bench/21/partB/73-attribution-livecheck.txt`
(`11-attribution.py`, window `16:00:45Z .. 16:10:30Z`):

| # | run | turn | **outcome** | **spoken_ms** | **chunks** | gateway clauses | PCM s (`measure.md`) | spoken_ms − PCM | Pi wall s | fed? |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r6fad46ab2ba2` | 2964 | **spoken** | 24 440 | **8** | 8 | 24.44 | **0 ms** | 25.13 | fed 1 |
| 2 | `r548db2b200eb` | 2966 | **spoken** | 23 280 | **6** | 6 | 23.28 | **0 ms** | 27.66 | fed 2 |
| 3 | `rfc927227e940` | 2968 | **spoken** | 39 960 | **9** | 9 | – | – | 56.63 | STT extra |
| 4 | `r4733c75f5116` | 2970 | **spoken** | 33 040 | **7** | 7 | 33.04 | **0 ms** | 55.79 | fed 3 |
| 5 | `r118773a3d896` | 2972 | **spoken** | 48 720 | **8** | 8 | – | – | 50.68 | STT extra |
| 6 | `rdf40f70ecf4f` | 2974 | **spoken** | 12 040 | **6** | 6 | 12.04 | **0 ms** | 42.75 | fed 4 |
| 7 | `r5a905b46cb30` | 2976 | **spoken** | 39 080 | **9** | 9 | 39.08 | **0 ms** | 45.64 | fed 5 |
| 8 | `r38a157971706` | 2978 | **spoken** | 27 760 | **8** | 8 | 27.76 | **0 ms** | 29.54 | fed 6 |
| 9 | `r81ce5c5821d1` | 2980 | **spoken** | 26 560 | **5** | 5 | 26.56 | **0 ms** | 28.18 | fed 7 |
| 10 | `re0fc59e37c31` | 2982 | **spoken** | 51 080 | **13** | 13 | – | – | 65.17 | STT extra |
| 11 | `r221de921c9de` | 2984 | **spoken** | 28 440 | **7** | 7 | 28.44 | **0 ms** | 72.85 | fed 8 |
| 12 | `r8c102c34e05f` | 2986 | **spoken** | 37 280 | **10** | 10 | 37.28 | **0 ms** | 53.79 | fed 9 |
| 13 | `raa1d946ca33e` | 2988 | **spoken** | 60 800 | **14** | 14 | 60.80 | **0 ms** | 68.83 | fed 10 |

**13 `spoken`, 0 `cut`, 0 NULL of 13.** Against B.6's **11 / 0 / 2 of 13**: the
two NULLs are gone and nothing was traded for them.

* **`chunks` against the gateway's clause count: 13 of 13, every one equal.**
  B.6 was 11 of 11 over the rows that had a value; the two rows that had none
  now have one, and theirs match too.
* **`spoken_ms` against the reply's own PCM: +0 ms on all ten fed replies**
  (the chain table carries `pcm s` only for the fed runs). Exact, as in B.6 —
  ruling 4 makes the two records the same `_pcm_bytes` count.
* **Against the Pi's `ws-speak summary` wall: −0.69 s to −44.41 s, median
  −8.03 s.** Still the wrong comparison, still reported outside the column, for
  the reason B.5 and B.6 give: the Pi's `wall_s` is its socket's whole wall
  including the queueing behind the previous reply (the −44.41 s row,
  `r221de921c9de`, is the one queued behind the 65 s `re0fc59e37c31`), and
  protocol v1 carries back neither `behind` nor `underruns`.

**Did a reply drain past the next ack and mark its own row? Yes — four of
thirteen, and all four are the shape B.7 was written for.** Every one of the
four had the *next* reply's driven socket claim the speaker (`observer.claim`)
seconds before its own `audio.end`, which on the B.6 code is exactly the
`_note_audio` early return that left turns 2940 and 2956 unmarked
(`bench/21/partB/74-speaker-claim-livecheck.txt`, brain.log's `attached as
driven speech` lines):

| run | next socket claimed the speaker | its own `audio.end` | claimed BEFORE its end by | its row |
|---|---|---|---|---|
| `r548db2b200eb` | 16:01:39.702 | 16:01:54.754 | **15.05 s** | `spoken`, 6 chunks = 6 clauses, 23 280 ms = 23.28 s PCM |
| `rfc927227e940` | 16:02:13.718 | 16:02:24.037 | **10.32 s** | `spoken`, 9 chunks = 9 clauses, 39 960 ms |
| `r118773a3d896` | 16:03:28.754 | 16:03:50.907 | **22.15 s** | `spoken`, 8 chunks = 8 clauses, 48 720 ms |
| `re0fc59e37c31` | 16:06:21.586 | 16:07:04.986 | **43.40 s** | `spoken`, 13 chunks = 13 clauses, 51 080 ms |

Each marked **its own** turn, with **its own** clause count and **its own**
PCM, on a socket that had already stopped being the session's speaker — the
22 s and 43 s margins are larger than the 29.5 s and 28.8 s that produced B.6's
two NULLs, so the case is not a near miss. **The speaker gate no longer drops a
draining reply's mark, live.**

And nothing was traded for it: **thirteen driven sockets attached and fourteen
closed** in the window (the same 13/14 as B.6) and **not one close overwrote a
finished row** — zero `cut` on thirteen `audio_end` replies, so ruling 2's
marked-once guard still holds; and no reply was marked `silent` while it was
still speaking, so the `hold=` half — keeping `audio_open` and the 6.1 speech
hold with the *current* speaker — did what it was written to do.

**What is still not measured.** Ruling 3's early-cancel hold: as in B.6, every
one of the thirteen rows was persisted before its reply's `audio.end`, so
nothing needed holding, and B.2's four outcomes have not been re-run on the
fixed recorder. That path has unit tests only.

`uv run python -c "import brain.app"` passes after every edit. `make lint` is
clean and `make test` on the finished tree is **2 815 passed, 1
skipped, 1 xfailed** in 86.4 s, including this change's one new test. (B.5's
2 799 was HEAD `e992aa7`; this run is `397d967` plus this change, so the two
totals are not a subtraction.)
Both are recorded in `bench/21/partB/70-lint-test-speaker-gate.txt`.

### B.8 B.2 re-run on the fixed recorder (2026-09-07)

B.7 closed with "B.2's four outcomes have not been re-run on the fixed
recorder ... that path has unit tests only". This is that re-run, and it is
also the first live exercise of **ruling 3**, the early-cancel hold, which
neither B.6 nor B.7 could reach: in both of those every row was persisted
*before* its reply's `audio.end`, so nothing ever needed holding.

**The brain was not restarted and no code was changed for B.8.** The running
process is `MainPID` **3629002** (child 3629012), started **19:54:56Z** on
`720b288` for task 22's key cutover, with the remote arm and the three keyed
engines; the recorder and the gateway it carries are unchanged since
`8b32fac` (B.7's speaker-gate commit, 15:56:09Z), so this is the fixed
recorder with all four rulings in it. No unit was touched, nothing was sent to
`gx10-2` beyond the engine calls the brain makes, the store was opened
**`mode=ro` only**, and every run was on the probe session **`t21b8`** — never
`reachy`. The `reachy` session was independently busy through the whole window
(its own VAD turns and driven speech sockets are in `89-brain-log.txt`); none
of that came from these runs, which only ever opened sockets on `t21b8`, and
**the robot did not speak for B.8**.

#### The commands, and what each one produced

`bench/21/partB/20-bargein.py` unchanged — B.2's script, B.2's modes. Nine
runs, 20:16:36Z .. 20:33:41Z. Two shapes carry over from B.2 and one is new:

* `--mode cancelled` / `--mode cut` cancel **at `audio.start`** and **3 s after
  the first PCM frame**; both interrupts land seconds before
  `_persist_assistant_turn` writes the row, which is what B.2 found and what
  ruling 3 is for.
* `--mode late-cancel` / `--mode late-cut` attach the driven socket only after
  the run's terminal, so the row already exists — the controls.
* `--mode hold --hold-at S` cancels S seconds after the attach **without
  waiting for `audio.start`**: the interrupt inside the first-clause hold that
  B.2's own docstring says a Silero onset cannot produce (`session.py:603`
  gates the barge-in on `self._speaking`, set at `:885` in `_begin_audio`, so there is
  nothing to barge into before `audio.start`; the Pi sends contract 4.3's
  `tts_cancel` instead, into the same `_cancel_tts`). Three holds were run at
  **0.3 s**, **0.6 s** and **1.2 s**, and the last of them is the only shape in
  this task that produces `cancelled` with `spoken_ms` **0**. `--hold-at 900`
  is the same mode with its cancel scheduled past the end of the reply, i.e. a
  driven socket that plays to `audio.end` with no interrupt — the `spoken`
  control.

| # | command (all `uv run python bench/21/partB/20-bargein.py … --session t21b8`) | run | turn | **outcome** | **spoken_ms** | **chunks** | raw |
|---|---|---|---|---|---|---|---|
| 1 | `--mode silent --prompt 'SAY: STAY_SILENT'` | `ra58b70c3b28f` (terminal **`silent`**) | **3220** | **silent** | NULL | NULL | `81-silent.txt` |
| 2 | `--mode cancelled --row-wait 20` | `r4fb61a42bad7` | **3224** | **cancelled** | **301** | NULL | `82-cancelled.txt` |
| 3 | `--mode cut --cut-after 3.0 --row-wait 20` | `r51e3384e13f7` | **3228** | **cut** | **4 320** | **3** | `83-cut.txt` |
| 4 | `--mode hold --hold-at 0.3 --row-wait 20` | `r4561638eb69e` | **3230** | **silent** | 0 | NULL | `84-hold300.txt` |
| 5 | `--mode hold --hold-at 0.6 --row-wait 25` | `r77e60bd387fc` | **3238** | **silent** | 0 | NULL | `85-hold600.txt` |
| 6 | `--mode hold --hold-at 1.2 --row-wait 25` | `r763f64bea29c` | **3244** | **cancelled** | **0** | NULL | `86-hold1200.txt` |
| 7 | `--mode late-cancel --row-wait 15` | `r964801a7f8ce` | **3252** | **cancelled** | **301** | NULL | `87-late-cancel.txt` |
| 8 | `--mode late-cut --cut-after 3.0 --row-wait 15` | `r4599d49b53e8` | **3256** | **cut** | **3 880** | **1** | `87b-late-cut.txt` |
| 9 | `--mode hold --hold-at 900 --row-wait 30` | `r8503ef05a621` | **3258** | **spoken** | **24 440** | **4** | `88-spoken.txt` |

**All four outcomes, on the fixed recorder, one at a time**: `silent` (1, the
tag-only reply, terminal literally `silent`), `cancelled` with `spoken_ms` **0**
(6), `cut` with `spoken_ms` **> 0** (3, 8), `spoken` (9) — plus two more
`cancelled` (2, 7) and two more `silent` (4, 5) whose numbers are the findings
below.

#### The rows beside their `tts_trace` and `turn_marks` (store `mode=ro`)

`bench/21/partB/89-rows.py`, output `89-rows.txt`. The last column is ruling 4's
arithmetic done from the gateway's own byte count, `pcm_bytes * 1000 // (rate * 2)`
at 24 kHz 16-bit mono:

| turn | run | outcome | spoken_ms | chunks | `turn_marks` reason | `pcm_bytes` | `pcm_seconds` | `tts_trace` clauses | bytes → ms |
|---|---|---|---|---|---|---|---|---|---|
| 3220 | `ra58b70c3b28f` | **silent** | NULL | NULL | – (no driven socket) | – | – | – | – |
| 3224 | `r4fb61a42bad7` | **cancelled** | 301 | NULL | `tts_cancel` | 14 474 | 0.302 | 1 | **301** |
| 3228 | `r51e3384e13f7` | **cut** | 4 320 | 3 | `tts_cancel` | 207 360 | 4.32 | 3 | **4 320** |
| 3230 | `r4561638eb69e` | **silent** | 0 | NULL | – (`run_id` null) | – | – | – | – |
| 3238 | `r77e60bd387fc` | **silent** | 0 | NULL | – (`run_id` null) | – | – | – | – |
| 3244 | `r763f64bea29c` | **cancelled** | 0 | NULL | `tts_cancel` | 0 | 0.0 | 1 | **0** |
| 3252 | `r964801a7f8ce` | **cancelled** | 301 | NULL | `tts_cancel` | 14 474 | 0.302 | 1 | **301** |
| 3256 | `r4599d49b53e8` | **cut** | 3 880 | 1 | `tts_cancel` | 186 240 | 3.88 | 2 | **3 880** |
| 3258 | `r8503ef05a621` | **spoken** | 24 440 | 4 | `audio_end` | 1 173 120 | 24.44 | 4 | **24 440** |

**Ruling 4 holds on 6 of 6 rows that have a gateway row — exactly, to the
millisecond**, including the `cut` the brief asks about by name: turn 3228's
`spoken_ms` 4 320 **is** the 207 360 bytes the socket sent before the cancel, at
24 kHz. It is the same `_pcm_bytes` count `turn_marks`' `pcm_seconds` comes from
(`session.py:475` `_audio_ms`, `marks.py:170`), so the two records cannot disagree, and
live they do not. **Two rows have `spoken_ms` 0 with no gateway row at all**
(3230, 3238): their `turn_marks` carries `run_id: null` because the socket was
cancelled before it had bound a reply, so it is not joined here — the mark still
landed on the right turn, through `_speech_run_id`'s observer fallback.

**Note on the harness's own line.** `pcm bytes … (at cancel: 0)` in every raw
file is a **harness artefact**, not the brain's count: `20-bargein.py` reads its
own counter inside the `if pcm == 0:` branch, before adding the first frame. The
brain's count is `turn_marks`' `pcm_bytes`, and the harness's *total* `pcm bytes`
agrees with it on every run (14 474, 207 360, 0, 14 474, 186 240, 1 173 120).

#### Ruling 3: the race was hit, five times, and the row carries the mark

The recorder's "held … until its turn is written" line is `log.debug` and the
brain runs at INFO, so the ordering is shown from outside the process instead.
`bench/21/partB/80-race_probe.py` polls the store at **20 Hz** (`mode=ro`, a
fresh connection per poll so WAL commits are seen) and prints the instant each
new row **first becomes visible** and what its three columns were **at that
instant**, then every later change to them. That separates the two cases
cleanly:

* the row **appears already carrying** the outcome → the mark was made before
  the row existed, held on `_Audio.pending`, and written by
  `_persist_assistant_turn`'s `apply_pending` (ruling 3);
* the row **appears NULL and changes later** → no race; the recorder found a
  row that was already there.

The mark's own instant is the gateway's `turn_marks` row, written by
`_finish_turn` immediately after `_cancel_tts` → `_note_audio`:

| turn | mark (`turn_marks` ts) | row persisted (`turns.ts`) | probe's first sighting | mark → row | held? |
|---|---|---|---|---|---|
| 3220 | – | 20:16:37.515 | 20:16:37.544 already **`silent`** | – | indeterminate at 50 ms (terminal and persist are the same instant) |
| 3224 | **20:17:25.718** | 20:17:32.264 | 20:17:32.305 already **`cancelled`**, `spoken_ms` 301 | **6.55 s before** | **yes** |
| 3228 | **20:18:45.065** | 20:18:48.628 | 20:18:48.660 already **`cut`**, 4 320, 3 | **3.56 s before** | **yes** |
| 3230 | **20:19:39.541** | 20:19:52.528 | 20:19:52.530 already **`silent`**, 0 | **12.99 s before** | **yes** |
| 3238 | **20:22:48.990** | 20:23:04.415 | 20:23:04.465 already **`silent`**, 0 | **15.43 s before** | **yes** |
| 3244 | **20:26:08.498** | 20:26:21.568 | 20:26:21.582 already **`cancelled`**, 0 | **13.07 s before** | **yes** |
| 3252 | 20:29:31.586 | 20:29:29.942 | 20:29:29.962 as **`silent`** → **20:29:31.595 `cancelled`, 301** | 1.64 s *after* | no |
| 3256 | 20:33:06.266 | 20:33:01.573 | (probe window expired — the reply took 134.6 s to its terminal) | 4.69 s *after* | no |
| 3258 | 20:33:41.636 | 20:33:30.523 | 20:33:30.539 as **NULL** → **20:33:41.677 `spoken`, 24 440, 4** | 11.11 s *after* | no |

**Ruling 3's case is answered live, and the brief's own shape is row 3244**: a
barge-in **1.174 s** into the reply, before `audio.start` and before any PCM,
against an assistant row that was not written for another **13.07 s** — and the
row is `cancelled` with `spoken_ms` 0 the moment it exists, not NULL. Rows 3224
and 3228 are the two interrupts B.2 recorded as marking *nothing* (turns 2918
and 2920, "the cancel went out at +1.972 s and the row was written at +5.2 s");
run for run, on the fixed recorder, they now read **`cancelled`** and **`cut`**.
Both of B.2's dropped marks are rows 2 and 3 here, and B.2's other
complaint — `spoken_ms` NULL on `cancelled` and `cut` — is ruling 4's, answered
in the table above.

The three controls are the other half of the proof: 3252, 3256 and 3258 all had
their rows first, and their marks arrive **after** — 3258's transition from NULL
to `spoken` is the recorder taking the ordinary path, 11.1 s after the persist,
and it is what the held rows would have looked like if nothing held them.

**Rulings 1 and 2, incidentally, again.** Every mark in the table landed on its
own run's turn (ruling 1); and row 3258's driven socket **closed 2 ms after its
`audio.end` mark** (`89-brain-log.txt`, `socket closed on session t21b8`
20:33:41.638 against the mark at 20:33:41.636) and the row stayed **`spoken`**
for the four minutes the probe watched — the `aclose` cancel wrote nothing
(ruling 2).

**One row was written twice, correctly.** Turn 3252's row appeared carrying
**`silent`** — `note_run_end` on a terminal that found no speaker attached,
which is what `late-cancel` arranges — and then the deferred driven socket
attached, spoke 301 ms of the tail and was cancelled, and the row became
**`cancelled`** 1.6 s later. That is `_Audio.marked` being cleared by a fresh
`audio.start` (`speech_outcome.py:184`), by design for v1's clause pairs, and it
is the first live sighting of that path: "one mark per run" means one mark per
*audio*, not one write per row, and a reply that speaks after its terminal
correctly overwrites the `silent`.

#### Two findings, recorded and not fixed

**1. A barge-in inside the first-clause hold reads `silent`, not `cancelled`.**
Rows 4 and 5 (turns 3230, 3238) are the brief's own sentence — "a harness
barge-in inside the first-clause hold" — and they do **not** produce
`cancelled`. `classify` (`speech_outcome.py:114`) takes its first branch:

```python
if not audio_started and emitted_chars <= 0:
    return "silent"
```

and inside the hold `emitted_chars` is still 0, because the hold is exactly the
window before the first clause is emitted. The two runs cancelled at **+272 ms**
and **+570 ms** against first deltas at **+831 ms** and **+932 ms**; the third,
at **+1 174 ms** against a first delta at **+940 ms**, is past it and reads
`cancelled`. So the boundary is the first delta, not `audio.start`, and it sits
**inside** the first-clause hold rather than at either end of it: the hold is
`hold_max_s = 4.0` and the first delta lands ~0.9 s in, so roughly the first
second of every reply classifies an interrupt as "this reply never had audio at
all". The mark is *held and applied* correctly — ruling 3 works on these two
rows, 13.0 s and 15.4 s ahead of their persists — it is the outcome that is
wrong. In service this is the common barge-in: the Pi cuts in while the robot is
still winding up, and the corpus reads an interrupted reply as one that never
tried to speak. **Ruling 3 is
confirmed; the classifier's `silent`/`cancelled` boundary is a defect, and it is
the mind's call, not this task's.**

**2. `cancelled` with `spoken_ms` 301, twice.** Rows 2 and 7 cancel at
`audio.start` — the moment the brief calls "before any audio" — and read
`cancelled` with **301 ms** of `spoken_ms`, because by the time the cancel is
processed the gateway has already pushed the first clause's single 14 474-byte
chunk. The two halves are both right and they measure different things:
`classify` asks "was any of it *heard*" from `SpeechProgress.spoken_chars`,
which is credited per completed clause and was still 0; `spoken_ms` is ruling
4's "PCM *sent*", which was 301 ms. B.2's expectation, "`spoken_ms` zero" for
`cancelled`, holds only when the cancel precedes the first chunk — which is row
6, and it is exact (`pcm_bytes` 0 → `spoken_ms` 0). Worth writing down because
a reader of the column will otherwise take `cancelled, 301` for a contradiction.

**And one smaller thing.** `chunks` is *clauses whose PCM was credited*, not
clauses requested: turn 3256's row says **1** where its `tts_trace` says **2**
clauses (the cut landed inside clause two), while the completed replies match
exactly (3228: 3 = 3; 3258: 4 = 4). B.6's and B.7's "chunks equal the gateway's
clause count" is a statement about replies that finish; on a `cut` the row is
correctly the smaller number.

#### What B.8 settles, and what it does not

* The brief's B.2 line — `cancelled` and `cut` with `spoken_ms` zero and
  non-zero, a tag-only reply `silent` — is **met on the fixed recorder**: turn
  3244 `cancelled`/0, turn 3228 `cut`/4 320 (= its 207 360 PCM bytes at
  24 kHz), turn 3220 `silent`, and turn 3258 `spoken`/24 440 as the fourth
  outcome in the same session.
* **Ruling 3 is no longer unit-tests-only.** Five of nine marks were made
  before their row existed, by 3.6 s to 15.4 s, and all five rows carried the
  mark at the instant they first appeared.
* **Ruling 4 is exact live on `cancelled` and `cut`, not just on `spoken`** —
  B.6 and B.7 could only check it on replies that ran to `audio.end`.
* Not verified here: nothing about the Pi. These runs' speaker is the harness's
  own socket on `t21b8`, so there is no `ws-speak summary` line to join, and
  what the Pi would have played is still not the brain's to know. B.4 (ten
  spoken turns at the robot) remains Ryan's.

**Files** (all small; nothing added to `~/bench-archive/`):
`80-race_probe.py` (the 20 Hz read-only probe), `81-silent.txt`,
`82-cancelled.txt`, `83-cut.txt`, `84-hold300.txt`, `85-hold600.txt`,
`86-hold1200.txt`, `87-late-cancel.txt`, `87b-late-cut.txt`, `88-spoken.txt`,
each with its `*-probe.txt` beside it; `89-rows.py` and `89-rows.txt` (the rows
with their `tts_trace` and `turn_marks`); `89-brain-log.txt` (the window's
`brain.log` lines, scheduler and `httpx` dropped).

## Part C

**Not yet run: it runs tonight.** The window is the brain's own cron entry,
untouched — `nightly: window 01:45-04:45 for 22 faculties, pool 2`, next fire
**2026-09-08T01:45:00-07:00** (A.2's job table), **target date 2026-09-07**.
The weekly pair rides that same window as the catch-up: `eras` (order 118) and
`reflect` (order 120) key `weekly:{eras,reflect}@2026-09-06` — Sunday
2026-09-06, unstamped — so tonight is when they first run, and the first
real-Sunday key `@2026-09-13` waits for the window of 2026-09-14 (A.2's table).

**No samplers are armed for it.** GPU at 1 Hz through the window was not
started; there is no sampler PID to record and none to stop. (The
`bench/05/gpu_sample.sh` and `bench/12/partE/metrics_sample.sh` processes that
appear in Part B's runs are `run_turns.sh`'s own, started and stopped inside
each harness pass, and none is running at the pause.)

Everything the brief asks for here is to be written **next session**, after the
window, from rows that will already exist on the box: the 22-faculty table with
each sized deadline beside the time the call actually used, and the eight
integration prompts' real input sizes, from the `jobs` rows and the scheduler's
lines; the `daily_digest` count of spoken against attempted replies per session
from the `turns` rows the new `speech_outcome` column now carries; the corpus's
marks as becoming saw them from the rendered corpus for the target date (or its
first and last 40 lines if it is long); and the digest in the robot's words from
the `ledger`/`state` rows. Nothing about Part C is measured in this file, and no
number for it is claimed.

## Part D: the units

Three items, all code and decisions; **no unit was started, stopped, restarted
or installed by this part**, and `make units-install` was not run. The one
number Part D.1 wants — what a stop costs before and after — is a measurement
of a live unit, and the session that owns unit actions on this box runs it with
the script written here. Everything else is settled.

### D.1 The STT engine's stop: no route, no better signal, so a bounded kill

**The problem, from task 19 B.2 and E.2**: `systemctl --user stop
stt-nemo-speech` took **60 s** and left the unit `failed (Result: timeout)`,
`ExecMainCode/Status 2 / 9` — SIGKILL. The journal:

```
10:32:54 Stopping stt-nemo-speech.service...
10:33:54 stt-nemo-speech.service: State 'stop-sigterm' timed out. Killing.
10:33:54 Killing process 43533 (nemo-speech) with signal SIGKILL.
10:33:54 Main process exited, code=killed, status=9/KILL
10:33:54 Failed with result 'timeout'.
```

That minute is paid by every `make speech-remote` / `make speech-local` and
every restart of the engine; it was 60 of the 70 s task 19 B.2 measured for a
whole arm switch.

**The brief's three routes, checked in order, against this release**
(`nemo-speech-0.1.0-linux-aarch64-cuda13`, the tarball under
`~/build/nemo-speech/`; read-only — the docs, `serve --help`, and the shipped
binary's disassembly):

| route | what is there | verdict |
|---|---|---|
| (a) an HTTP shutdown route | the whole surface is `GET /`, `GET /health`, `GET /ready`, `GET /version`, `GET /v1/models` and six `POST /v1/...` inference routes (`share/doc/nemo-speech/docs/api.md`, "Service"). `serve --help` has no shutdown or drain flag; `http.*` — the complete listener key list in `server.md` — is host, port, api-key, tls-cert, tls-key, cors-origin, playground, threads, max-upload-mb, read-timeout, write-timeout, access-log, log-format | **none exists** |
| (b) SIGINT instead of SIGTERM | the usual cpp-server story is not this engine's. `bin/nemo-speech` is stripped, so this is read off `objdump -d`: the serve path installs **both** signals with the **same handler** — `mov w0,#0x2` (SIGINT) then `mov w0,#0xf` (SIGTERM), same `x1`, two `bl signal@plt` at `0xe7e54`/`0xe7e68`, restored in pairs at `0xe81a4`/`0xe81b0` and `0xeb0b4`/`0xeb0c0`. The only other `signal()` calls in the binary are SIGSEGV/SIGFPE crash handlers and a SIGINT-only CLI path. `server.md` says the same thing in prose: *"SIGINT/SIGTERM stops HTTP admission and releases loaded models"* — one sentence, both signals | **the same ask, not a better one** |
| (c) a shorter `TimeoutStopSec` with the reason in the unit | the signal is caught and the shutdown does not finish | **this is the fix** |

**What the change is** (`deploy/stt-nemo-speech.service`, with the whole
argument above written into the unit under `THE STOP: 60 s, AND WHAT IT IS`):

```
ExecStop=-/bin/kill -INT $MAINPID
TimeoutStopSec=10          # was 60
```

`-` so a race with an already-exited process is not a failed stop (the same `-`
`tts-qwen3-vc.service`'s `ExecStop` carries); `$MAINPID` because the house rule
is to stop a process by PID and never by pattern. `KillSignal=SIGTERM`,
`KillMode=control-group` and `Restart=on-failure` are unchanged, so after the
`ExecStop` returns systemd sends SIGTERM as it always did and escalates to
SIGKILL — now at 10 s.

**The measurement basis for the 10** — the number is not a guess and not a
measurement of the hang: *every stop of this engine that has ever COMPLETED
did so in under 4 s.* The hand-run smoke logged `serve session finished`, freed
`:18801` and returned the 1,134 MiB **within 4 s**
(`bench/09/partB/10-smoke-serve.txt`), and `systemctl --user stop` returned in
under a second in task 09 Part B. 10 s is 2.5x the slowest completed stop.

**The hypothesis the measurement can settle, stated so it can be wrong.** The
stops that returned instantly had *no client attached* (task 09's smoke, and
the 04:52 stop in the journal, engine 59 s old, no model resident). The stop
that hung had one: the voice gateway holds **one WebSocket per session** for as
long as the Pi is bound, and PID 43533 had been up 1 d 4 h 36 m. An HTTP server
that waits for its in-flight handlers cannot finish while a realtime socket is
open, and this binary has no drain deadline of its own — the tarball's
`riva_server` documents one ("drains active RPCs for up to 10 seconds"), and it
is a different binary. So `bench/21/partD/measure_stt_stop.sh` takes
`--hold-client`.

**What was deliberately NOT added: `SuccessExitStatus=SIGKILL`.** It cannot
make a killed stop clean — `Result=timeout` is set *by* the escalation, not by
the exit status — and it would make an OOM kill a success, so `Restart=on-failure`
would stop bringing the microphone back. Pinned by a test.

**The measurement, to be run by the session that owns unit actions.**
`bench/21/partD/measure_stt_stop.sh <label> [--hold-client] --yes`: it prints
the *installed* unit's `ExecStop`/`TimeoutStopUSec`/`KillSignal` first (so the
record cannot be wrong about which text was measured), starts the unit, waits
for `/health`, times `systemctl --user stop`, then reads
`ActiveState`/`SubState`/`Result`/`ExecMainCode`/`ExecMainStatus`/`NRestarts`
and the journal back, checks the port is free, and resets the failed state so
the box is left as it was found. It refuses to run if the unit is already
active, if nothing answers on `127.0.0.1:8013/health` (the unit's third
`ExecStartPre` is a 600 s barrier on the local TTS engine, so a start on the
remote arm would hang for ten minutes), or without `--yes`.

**Run it once before `make units-install` and once after** — the installed copy
in `~/.config/systemd/user` is still task 19's text (checked while writing
this: `TimeoutStopUSec=1min`, no `ExecStop`, `ActiveState=failed`,
`Result=timeout`), so no unit file has to be swapped by hand for the "before"
pass and none is restored after; the only thing that changes the installed text
is `make units-install` between the two:

```
bench/21/partD/measure_stt_stop.sh before --yes
bench/21/partD/measure_stt_stop.sh before --hold-client --yes
make units-install
bench/21/partD/measure_stt_stop.sh after --yes
bench/21/partD/measure_stt_stop.sh after --hold-client --yes
```

| pass | client | stop time | `Result` | `ExecMainCode / Status` |
|---|---|---|---|---|
| before (`TimeoutStopSec=60`, no `ExecStop`) | none | *(pending)* | *(pending)* | *(pending)* |
| before | held open | *(pending)* | *(pending)* | *(pending)* |
| after (`TimeoutStopSec=10`, `ExecStop`) | none | *(pending)* | *(pending)* | *(pending)* |
| after | held open | *(pending)* | *(pending)* | *(pending)* |

Expected, and worth checking against: **before/no client ≈ 1 s, success**;
**before/client held 60 s, `timeout`, 2 / 9**; **after/client held ≈ 10 s,
`timeout`, 2 / 9** — a 50 s saving per arm switch — and, if (b) is wrong about
the shared handler mattering, **after/no client ≈ 1 s**. Task 19's own numbers
say the first and second rows; only the third is new.

### D.2 The repo path in the units: task 19's decision stands, and its scope

**The decision, re-read and kept.** The committed units go on spelling one
absolute path (`/home/ryan/Repos/Hexapod`) and `make units-install` rewrites it
to `$(CURDIR)` on the `WorkingDirectory` and `Exec*` lines of the copy it
installs. The three alternatives the brief names lose on facts, not taste:
`%h` reaches the home directory and not a checkout inside it; a `REPO=` line in
an env file cannot be used by `WorkingDirectory=` or by an `Exec*` **binary**
path, which systemd resolves before any `EnvironmentFile=` is read; and a
per-box overlay of the whole unit is a fork to maintain — which is exactly what
`gx10-2` already carries for its bind address, and why its units diverged.

**The unit tests pass on both checkouts, by construction.** They compare the
committed unit text against `UNIT_REPO_PATH` read out of the `Makefile` — the
same string the install-time `sed` replaces — and never against the running
checkout's own path. `test_units_install_rewrites_the_repo_path_into_the_installed_units`
runs the real recipe into a temp `UNIT_DIR` from a temp checkout at
`<tmp>/repos/Hexapod` (lower case, gx10-2's spelling) with a fake `systemctl`
on `$PATH`, and reads the installed copies back. `tests/deploy` is **72 passed**
here; nothing in it reads `$HOME` or this box's unit directory.

**What this changes for `gx10-2`'s worker — three things, none of them urgent,
all of them in that box's own files** (`deploy/gx10-2/` was read here and not
edited):

1. **The overlays must go on spelling their own absolute paths.**
   `units-install` globs `deploy/*.service` **only**; `deploy/gx10-2/*.service`
   is not copied, not rewritten and not installed by it. Those three files keep
   `/home/ryan/repos/Hexapod` in `EnvironmentFile=`, `ExecStartPre=` and
   `Documentation=` as they do today. Nothing to change.
2. **Do not run `make units-install` on `gx10-2` while the overlays are
   linked.** `deploy/gx10-2/README.md` installs them with
   `systemctl --user link /home/ryan/repos/Hexapod/deploy/gx10-2/<unit>`, which
   puts a **symlink into the checkout** at each of those three unit names in
   `~/.config/systemd/user`. The recipe's `cp -v deploy/*.service $(UNIT_DIR)/`
   follows a symlink and writes **through** it: it would overwrite the overlay
   file *in the git checkout* with gx10-1's shared unit (LAN bind address gone,
   Tier A health gate back), and the `sed -i` that follows would then replace
   the link with a regular file, leaving the damage in the checkout and the
   installed unit detached. Demonstrated on two throwaway files rather than
   asserted: `bench/21/partD/symlink_clobber_demo.sh`, output in
   `bench/21/partD/symlink-clobber.txt`. If that box ever wants the target, the
   safe form is `cp --remove-destination` (or `install -m 644`) — a Makefile
   change, and this task did not make it.
3. **`HEXAPOD_REPO` in `deploy/gx10-2/box.env` is not read by any unit.** It is
   defined ("the repo path", with the case difference explained) and referenced
   by none of the three overlays — they spell the path literally. Harmless, but
   it is documentation rather than a knob, and a reader who changes it will
   change nothing.

**And one carry-over from D.1 for that box**, since the overlay is a fork of
this unit and gets none of its edits: `deploy/gx10-2/stt-nemo-speech.service`
still has `TimeoutStopSec=60` and no `ExecStop`, so `gx10-2` — which is the box
actually serving the robot's STT on the remote arm — still pays the full minute
on every stop and still ends `failed (Result: timeout)`. The two lines above
apply unchanged (the engine, the release and the binary are identical); that
box's worker owns the file and the measurement on that box.

**The header text was sharpened**, in all five units in `deploy/`, with the
scope of the rewrite and the symlink hazard — the part of the decision a reader
on the other box needs and task 19's text did not say. Nothing functional
changed in the other four units; `systemd-analyze --user verify` is silent on
all five.

### D.3 The console's jobs listing hides the stamps

**The arithmetic (task 20 D.4).** The nightly window writes one `jobs` row per
(faculty, target date) as its completion stamp — `nightly:<faculty>@<date>`,
and since task 20 `weekly:<faculty>@<sunday>` too
(`mind/src/mind/nightly.py:stamp_name`). 22 faculties a night is **154 rows a
week** against `/api/jobs`'s 1,000-row read; within about six weeks the real
jobs are gone from the listing entirely.

**The change** (`brain/src/brain/console/api.py`):

* `GET /api/jobs` **excludes** keys with the `nightly:` and `weekly:` prefixes
  by default (`STAMP_PREFIXES`).
* `GET /api/jobs?stamps=1` includes them. `stamps=0|false|no|off` is the
  default spelled out; anything else is a 422 with the offending value, the way
  `?limit=` already behaves.
* The response gains `stamps` (what was asked for), `stamps_hidden` (how many
  the read skipped) and `limit` (`MAX_LIMIT`, which the route always applied
  and never reported). The `jobs` array and `scheduler` object are unchanged.
* **The row cap counts after the filter.** A filter applied to the first 1,000
  rows would still show nothing but stamps once there are 1,000 of them, so the
  read pages the table in key order (`WHERE key > <last>`, `key asc`,
  `JOBS_SCAN_PAGE = 1000`) and keeps only what survives, stopping at
  `MAX_LIMIT` kept rows, the first short page, or `JOBS_SCAN_MAX = 50,000` rows
  read. One extra store read per 1,000 stamps; the store's `where` grammar has
  no `NOT LIKE` and this route does not add one to it.

**The console** (`console/index.html`, the Ledgers view's jobs card): a
`stamps` select beside the existing `name` and `show` filters — `hidden`
(default) / `shown` — which is the only thing that puts `?stamps=1` on the
request, and the card's note line now reads `N of M job(s) · K stamp(s)
hidden`, so the rows that are not shown are still counted where they were
dropped.

**The contract**: `docs/contracts/console-api.md`'s route row is now
`GET /api/jobs?stamps=`, with an additive bullet in the integrations notes that
states the default, the flag, the two response fields and that the cap counts
after the filter.

**Tests** (`tests/contract/test_console_api.py`, additive — 70 → **73 passed**):

* `test_the_jobs_listing_hides_the_nightly_and_weekly_stamps_by_default` — four
  nights of stamps plus a weekly one seeded beside the fixture's real `digest`
  job; the default listing is `["digest"]` and `stamps_hidden` equals what was
  written.
* `test_the_stamps_flag_puts_them_back` — `?stamps=1` returns all of them,
  `?stamps=0` returns one, `?stamps=maybe` is a 422.
* `test_the_jobs_row_cap_counts_after_the_stamp_filter` — 1,078 stamp rows and
  a real job keyed `zz_real_job`, which sorts *after* every `nightly:`/`weekly:`
  key and so is exactly the row a cap-before-filter read would lose; it is in
  the default listing, and `?stamps=1` is still capped at `MAX_LIMIT` rows.

`tests/contract/test_console_spa.py` (17 passed) is unchanged and still holds:
the SPA calls no route outside the contract and the bundle stays under its size
caps.

### Part D files

| file | change |
|---|---|
| `deploy/stt-nemo-speech.service` | D.1: `ExecStop=-/bin/kill -INT $MAINPID`, `TimeoutStopSec=60`→`10`, the `THE STOP` header block with the three routes and the measurement basis; D.2 header text |
| `deploy/brain.service`, `deploy/tier-a-vllm.service`, `deploy/tier-b-vllm.service`, `deploy/tts-qwen3-vc.service` | D.2 header text only (the rewrite's scope and the symlink hazard); no directive changed |
| `bench/21/partD/measure_stt_stop.sh` | D.1's measurement, to be run by the session that owns unit actions |
| `bench/21/partD/symlink_clobber_demo.sh`, `bench/21/partD/symlink-clobber.txt` | D.2's evidence for the `cp`-through-a-link hazard |
| `brain/src/brain/console/api.py` | D.3: `STAMP_PREFIXES`, `_flag`, `_is_stamp`, `_job_rows`, the `/jobs` route |
| `console/index.html` | D.3: the `stamps` toggle and the hidden count |
| `docs/contracts/console-api.md` | D.3: the route row and one additive bullet |
| `tests/deploy/test_unit_barriers.py` | D.1: four additive tests (68 → 72 passed) |
| `tests/contract/test_console_api.py` | D.3: three additive tests (70 → 73 passed) |

`uv run pytest tests/deploy tests/contract/test_console_api.py` → **145
passed** (4.1 s), `tests/contract/test_console_spa.py` → **17 passed**,
`make lint` → `All checks passed!`. `make test` was not run by this part (the
session that owns the brain runs it) and is not claimed here. Nothing under
`bench/21/` is over 5 MB (the two files are a script and 7 lines of output).

#### D.1 measured (orchestrator, 2026-09-07T15:13–15:20Z; bench/21/partD/10-*, 11-*)

Local Tier B and TTS were started only so the STT unit's own barrier would
clear; the brain stayed on the remote arm throughout.

| unit text | client | stop wall | Result | ExecMainCode / Status |
|---|---|---|---|---|
| task 19's (no ExecStop, TimeoutStopSec=60), no client | none | 0.12 s | success | 1 / 0 |
| this task's (ExecStop -INT, TimeoutStopSec=10), no client | none | 0.16 s | success | 1 / 0 |
| task 19's, the gateway's WebSocket attached (task 19 Part A, 10:32:54–10:33:54Z) | held | 60.0 s | timeout | 2 / 9 (SIGKILL) |
| this task's, a client held by the script | held | **10.17 s** | timeout | 2 / 9 (SIGKILL) |

So the engine exits at once with no client and never exits while a client
is attached, SIGINT or SIGTERM alike (the two share one handler); the
bounded timeout is what the unit can do, and it takes the arm switch's
stop from 60 s to 10 s. The unit still ends `failed` (Result=timeout) in
that case; `SuccessExitStatus=SIGKILL` was deliberately not added (it would
also bless an OOM kill). The real fix is in the engine: a stop that closes
its open sessions.

## Task 22 Part D: the cutover, gx10-1's half (2026-09-07)

Brief: `docs/tasks/22-speech-box-keys.md`, Part D. That task's box is `gx10-2`
and it writes its half at `docs/results/22-speech-box-keys.md`; this section is
the other half, written here because the half is `gx10-1`'s — the brain, its
`brain.env`, and the ledger and log rows that say whether the keyed engines
still answer it. Every step below was **confirmed from this box before `gx10-2`
moved to the next engine**. Times are UTC on 2026-09-07. Raw output under
`bench/22/`, files listed at the end. No key value is printed here, in
`bench/22/`, or in anything this session committed.

The order is the planning session's revision of the brief's, and the reason is
`gx10-2`'s Part B finding that an engine ignores a key until it is configured to
check one: so the brain could take **all three keys first**, harmlessly, while
every engine was still keyless, and each engine then flipped against a brain
that was already ready for it. The brief's order (engine first, brain after)
would have spent a fail-closed minute on each of the three.

### Step 0: the keys into the brain, and the restart

`~/.config/hexapod/speech-box.env` arrived mode 600 carrying the three names
`BRAIN_TIER_B_KEY`, `BRAIN_VOICE_STT_KEY`, `BRAIN_VOICE_TTS_KEY`. All three were
appended to `~/.config/hexapod/brain.env` (mode 600, 5,850 bytes after; three
added, none replaced), **values read and written in-process and never echoed** —
not to a terminal, a file under `bench/`, or the log.

| | |
|---|---|
| 19:54:54Z | three key lines appended to `brain.env` |
| 19:54:56Z | `systemctl --user restart brain.service` on `720b288`, `MainPID` **3629002** |
| 19:54:58Z | `/health` ok, schema 10, the robot's two head-link sockets up |
| 19:54:58.1Z | STT **session 1** open on `ws://10.0.0.46:18801/v1/realtime` |

Both engine wait-barriers cleared on their first probe (`tts healthy … (probe 1)`,
`stt healthy … (probe 1)`), which is the first evidence that `/health` staying
open is what task 19's readiness gates need. Record:
`bench/22/00-keys-restart-gx10-1.txt`.

### The three engines, step by step

Each row is `gx10-2`'s step time, then this box's confirmation, then what was
checked from here and what it returned. `gx10-2`'s times are quoted from its
half; everything in the last two columns was measured on `gx10-1`.

| engine | `gx10-2`'s step | this box's confirmation | what was checked from here | result |
|---|---|---|---|---|
| **Tier B** `:8004` | restarted 19:55:59Z → `/health` 200 **19:58:36Z** → keyed 19:58:53Z | **19:59:38 – 20:00:25Z** | keyless `GET /v1/models`; wrong key; keyed (Bearer from `brain.env`); `/health`; `/metrics`; and **one real Tier B call by the brain**, provoked on the probe session | **401** body `{"error":"Unauthorized"}` · **401** · **200** · 200 · 200 · `mind.intent` at **19:59:49.619Z**, 123 prompt / 37 completion tokens in 2,409 ms, `error None`; **zero** 401 lines for `:8004` in `brain.log` |
| **TTS** `:8013` | restarted 20:01:04Z → `/health` 200 **20:01:42Z** → keyed 20:01:58Z | **20:02:40 – 20:03:00Z** | keyless `POST /v1/audio/speech`; wrong key; keyed; `/health` keyless; and **a spoken reply through the brain's own speak path** (`bench/19/partB/speak_trace.py --cell remote-idle --via tts --runs 1`, play-only, robot silent) | **401** body `{"error":"Unauthorized"}` · **401** · **200, 149,804 bytes** · 200 `{"status":"ok","model_loaded":true}` · the reply: **77 chunks**, first chunk **568.04 ms**, **18.72 s of audio in 14.817 s** (RTF 1.2635), send-lag p50 1.025 ms, LAN hop 11.84 ms, `tts_trace` closed 20:02:58.715Z with 77 chunks / 4 clauses; **zero** 401 lines for `:8013` |
| **STT** `:18801` | stop issued **20:03:34.904Z** → stopped **20:03:45.156Z** (**10.25 s**) → `/health` 200 **20:03:47Z** | **20:03:57Z** (keyless pair), **20:04:49Z** (socket probes), **20:05:33 – 20:11:06Z** (harness) | keyless `/v1/realtime` upgrade; keyless `GET /v1/models`; `/health`; the four keyed/wrong-key socket forms (below); the brain's own reconnect; and **ten harness utterances transcribed through the keyed engine** on session `t22-probe` | upgrade **HTTP 401** · **401** · 200 `{"status":"ok","version":"0.1.0"}` · see the key-form table · brain back on its own in **1.41 s** · **8/10** utterances produced a run (the harness's usual split), transcripts clean, **no further drops** |

**The keyless pair across the STT flip is the sharpest single measurement in this
half.** The same probe ran twice, 68 seconds apart, on either side of `gx10-2`'s
STT restart:

| | 20:02:49.035Z | 20:03:57.038Z |
|---|---|---|
| `ws /v1/realtime`, no key | **opened** — `how=upgrade accepted`, 18.1 ms, first frame the engine's `session` event | **refused** — `HTTP 401 at the upgrade`, 13.4 ms |
| Tier B `/v1/models`, no key | 401 | 401 |
| TTS `/v1/audio/speech`, no key | 401 | 401 |
| all three `/health`, no key | 200 / 200 / 200 | 200 / 200 / 200 |

Tier B and TTS were already keyed by 20:02:49Z, so their "before" is the 401 they
had just started returning; STT is the one engine this box caught **open** and
then **closed**, and that boundary is the measurement. `bench/22/10-pre-keyless-gx10-1.txt`
carries both runs — the earlier one transcribed by hand from its stdout, because
the subcommand writes one file and the second run overwrote the first (the two
differ only in a closing verdict block, which was changed from the brief's static
"expect 200s" — already wrong by then — to a verdict computed per engine).

### The STT restart: the engine was down 12.5 s, the brain's ear for 1.4 s

The brain reconnects on its own; nothing on this box was touched.

| | |
|---|---|
| 20:03:34.904Z | `gx10-2` issues the stop. **The brain notices nothing** — the old process keeps the session alive through the whole stop |
| 20:03:44.883Z | `voice: STT socket ended (no close frame received or sent)` — the socket dies at the SIGKILL, **9.98 s after the stop was issued** |
| 20:03:44.936Z, .940Z | two `STT push failed` tracebacks, mic frames already in flight (`gateway_voice/stt.py:189`) |
| 20:03:45.008Z → 20:03:46.221Z | **20** `STT engine not reachable` warnings, **~65 ms apart, flat, no backoff** — and each retry re-opened the robot's gateway session, 21 open/close pairs on session `reachy` in 1.4 s |
| 20:03:45.156Z | `gx10-2` reports the unit stopped: **10.25 s** of stop |
| 20:03:46.296Z | **STT session 2 open.** The brain's ear was gone for **1.413 s** |
| 20:03:47Z | `gx10-2`'s `/health` returns 200 — **~0.7 s after the socket was already accepted** |
| 20:05:33.483Z | STT session 3, opened by the harness's own connection. No drop after it |

So the two boxes measured two different numbers for the same event and both are
right: `gx10-2`'s engine was down **12.48 s**, and the robot was deaf for
**1.41 s**. The 10.25 s stop is task 21 D.1's bound behaving exactly as measured
there (10.17 s with a client held) — the engine never closes its sessions on a
signal, and this box's brain is precisely the long-lived client that makes the
0.12 s no-client path unreachable. Task 22's own prediction of "about 12 s of no
ear" was wrong, in the robot's favour.

Ten harness utterances then ran through the keyed engine, 20:05:37 – 20:11:06Z,
`mic_feed` on session `t22-probe` with the robot silent. Transcripts came back
verbatim — "Mother dear father, do you hear me?", "He is supposed to sign all the
cheques of the concern.", "Thinking of all this, I went to sleep." — and
end-of-speech to final transcript was **p50 0.401 s,
p95 0.407 s over the 8 runs** (min 0.377, max 0.407). The keyed socket costs the
transcript path nothing measurable.

### Which key form the WebSocket honours

Probed from this box at 20:04:49Z with the `websockets` library, key values never
printed. This is the observation `gx10-2`'s Part A said only the window could
make, and its answer agrees with the same probe run on its own box.

| form | result |
|---|---|
| neither header nor query | **refused, HTTP 401** |
| `Authorization: Bearer` header only | **opened** |
| `?api_key=` query only | **opened** |
| wrong key in the header | refused, HTTP 401 |
| wrong key in the query | refused, HTTP 401 |
| HTTP side: `/health` keyless / `GET /v1/models` keyless | 200 / 401 |

**Both forms work alone, so the brain sending both is unnecessary and header-only
is safe.** Sending both was the right call under Part A's uncertainty — the
vendor's docs say only that a WebSocket client *may* use the query parameter, and
guessing wrong would have failed a cutover on the robot's live speech — but the
uncertainty is gone. Dropping the query parameter is `gx10-1`'s to make, and it
also retires `deploy/gx10-2/README.md`'s caution about the key reaching an access
log. Not done mid-cutover, and not done in this write-up.

### What this half found

1. **The brain reconnects to STT on its own.** No intervention, no restart, no
   supervision: socket dead at 20:03:44.883Z, session 2 at 20:03:46.296Z. The arm
   switch survives an engine restart without anyone on this box acting.
2. **The retry is a 65 ms spin with no backoff, and it is worth capping.** Twenty
   attempts in 1.4 s is harmless at this duration and would not be at a longer
   one — a minute-long outage is ~900 attempts, 900 warnings, and 900 gateway
   session re-opens on the robot's socket. The churn on session `reachy` (21
   open/close pairs) is the part that is not obviously free. `gx10-1`'s to fix.
3. **The engine's downtime and the robot's deafness are different numbers.** The
   old STT process held the brain's session through the entire 10 s stop and only
   dropped it at the SIGKILL, so `gx10-2` measured 12.5 s and this box measured
   1.4 s. Only the second one is the robot's.
4. **The engine accepts a socket upgrade before `/health` says 200** — session 2
   opened ~0.7 s ahead of the health flip. `/health` is a conservative readiness
   signal for this engine, not a tight one; nothing depends on that today, but a
   barrier tuned to it will over-wait, not under-wait.
5. **All three engines refuse, and the bodies are not uniform.** Tier B and TTS
   return `{"error":"Unauthorized"}`; STT returns its vendor's envelope. The
   status is the contract; the body is each vendor's, and anything on this box
   that matches on a body will break on one of the three.
6. **`/health` is open on all three, keyed or not** — 200 on every probe in both
   the pre and post runs, and both of the brain's `wait-engine` barriers cleared
   on probe 1 at 19:54:58Z. Task 19's readiness barriers and the units'
   `ExecStartPre` gates are unaffected by the cutover.
7. **Nothing on the brain's side failed closed.** Across 19:54Z – 20:12Z there is
   **not one 401 or `Unauthorized` line in `brain.log`** for `:8004`, `:8013` or
   `:18801`. Every call the brain made after 19:54:56Z carried its key, including
   the `mind.intent` call at 19:59:49Z, four TTS requests during the spoken reply,
   and the Tier B calls behind the ten harness turns.

### Files

| file | what it holds |
|---|---|
| `bench/22/check_engine.py` | the whole of this half, one subcommand per engine. `uv run python bench/22/check_engine.py pre` (run first, engines keyless), then `tier-b`, `tts`, `stt` after `gx10-2` keys each. Each writes `bench/22/1x-<name>-gx10-1.txt` and prints the same lines. Keys are read in-process from `brain.env` and never printed, written or passed on a command line. Its docstring records why `mind.intent` is the reliable Tier B trigger and the floor classifier is not (`mind_loop/loop.py:88` `TICK_S = 10`; `residents.py:309` tags `{"consumer": "mind.intent"}`), with a fallback that waits for a natural `mind.preoccupation` row |
| `bench/22/00-keys-restart-gx10-1.txt` | step 0: the three names into `brain.env`, the restart, `MainPID`, both wait-barriers |
| `bench/22/10-pre-keyless-gx10-1.txt` | the keyless pair either side of the STT flip, both runs |
| `bench/22/11-tier-b-gx10-1.txt` | Tier B: the probes and the brain's own `mind.intent` row |
| `bench/22/12-tts-gx10-1.txt` | TTS: the probes and the spoken reply's trace |
| `bench/22/13-stt-gx10-1.txt` | STT: the pre-restart mark, the reconnect lines, the socket probes, the ten harness turns |
| `bench/22/tts-check/remote-idle/1/run.json`, `chunks.csv` | the spoken reply's 77 chunks (`bench19-speak-trace/1`) |
| `docs/results/22-speech-box-keys.md` | **`gx10-2` writes its half there** — the engines' side of every step above, the units and their overlays, and the key file itself |

The probe turn's own run row is also a check on task 13's seal: `prompt_tokens`
16,171 with `cached_tokens` **15,680**, which is the `bootstrap+prelude` sealed
figure recorded in `bench/22/21-prefix-with-persona.txt` — the stable prefix was
whole in the cache on the first turn after the 19:54:56Z restart.

Nothing in this half restarted an engine, touched `gx10-2`, or moved the robot;
the one spoken reply was play-only with the robot silent, and the ten harness
utterances ran with `speak=False`.

### Speech onto the cable (2026-09-08)

The three speech engines moved from `gx10-2`'s Wi-Fi address `10.0.0.46` to its
200G fabric address `192.168.200.2` — Ryan's word was getting speech "onto the
cable". The planning session's overlap plan was the shape of the night: **restart
the brain the moment Tier B answers on the fabric**, so the robot pays one outage,
the engines' own start time, and not two. The link is task 22 Part C's /30 —
`enp1s0f0np0`, `192.168.200.1/30`, MTU 9000, RTT ~0.3 ms against Wi-Fi's ~3.5 ms
(0.26 ms against ~17 ms from `gx10-2`).

| time (UTC) | what |
|---|---|
| 01:38:10Z | `gx10-2` enables `nftables.service` — the step that broke TTS (below) |
| 01:51:20Z | `gx10-2`'s Tier B answers `/health` on `192.168.200.2:8004` (this session's 5 s watcher) |
| **01:51:27Z** | `make speech-remote SPEECH_HOST=192.168.200.2` on `135f292`: three URLs written, brain restarted; old `MainPID` 3639241 (up since 2026-09-07T20:45:49Z) stops |
| 02:01:32Z | attempt 1 fails: `wait-engine: tts did not answer http://192.168.200.2:8013/health in 600 s` |
| 02:01:37Z / 02:11:41Z / 02:11:46Z | attempt 2 starts, fails the same way, attempt 3 starts |
| **02:20:18Z** | TTS answered on `:8013` at 02:19:14Z and STT on `:18801` at 02:20:19Z (watcher); `Started brain.service`, `MainPID` **3935738**, `/health` 200 at 02:20:22Z |
| 02:23:40 – 02:23:51Z | one harness turn, spoken by the Pi; first Tier B call on the fabric |

**The two barrier timeouts were `gx10-2`'s, and this box did nothing about them.**
The unit's `ExecStartPre` barriers (`deploy/wait-engine.sh`, 600 probes at 1 s,
`curl -m 2`, TTS first then STT) twice refused to start the brain because TTS was
not there. From `gx10-2`'s worker: `nftables.service` started at 01:38:10Z, **19 h
after the Docker daemon**, and `/etc/nftables.conf` began with `flush ruleset`,
wiping the nat `DOCKER` chain that Docker only rebuilds at daemon start. TTS then
failed to start **45 times**; the rule it could not insert was the loopback publish
`-d 127.0.0.1 --dport 8013`, present regardless of the bind address — **a flip back
to Wi-Fi would have failed identically**. The old container served only through
`docker-proxy` until the restart destroyed it. Ryan fixed it with `sudo systemctl
restart docker` and narrowed `nftables.conf` to flush only `table ip hexapod`; the
standing rule there from tonight is that nftables is never reloaded while Docker is
up without restarting Docker afterwards. Two more facts from that side: **all three
engines must be restarted by name** — nothing restarts STT when TTS restarts, the
units gating on health only at start, so `gx10-2`'s worker restarted STT itself
(2.5 s to listening) — and all three now `LISTEN` on `192.168.200.2` (`:8004`,
`:8013`, `:18801`) plus the TTS container's loopback publish `127.0.0.1:8013`, with
**nothing left on `10.0.0.46`**.

`Restart=on-failure`, `RestartUSec=5s`, carried the brain through without anyone
touching this box: three attempts, `NRestarts=2`, the third took. The barrier lines
carry no timestamp of their own — they are the `ExecStartPre`'s stdout — so the
probe numbers place them: probe 445 from the 02:11:46Z start is ≈ 02:19:11, probe
66 after that ≈ 02:20:17, both within seconds of what the watcher saw outside.

Total no-brain time was **01:51:27Z → 02:20:18Z, 28 m 51 s**. The honest note: the
robot had no voice from 01:51Z regardless, TTS being down on `gx10-2` for that
whole window — the brain waited on the engine the robot was waiting on, and what
the overlap plan bought was the absence of a *second* outage.

Verified from this box after the start, each with its evidence. No `401` and no
`Unauthorized` line for `:8004`, `:8013` or `:18801` appears anywhere after
02:20:18Z: Part D's keys still fit at the new address.

| # | check | time (UTC) | evidence |
|---|---|---|---|
| 1 | both barriers cleared at the new address | ≈02:19:11 / ≈02:20:17 | `tts healthy … (probe 445)`, `stt healthy … (probe 66)`, `brain.log:113095-6` |
| 2 | STT session open on the fabric | 02:20:20.272Z | `voice: STT session 1 open on ws://192.168.200.2:18801/v1/realtime` |
| 3 | prefix warm on the new process | 02:20:21.922Z | sealed reseed 14112 → 17248 tokens, 2 blocks; `prefix warm 2195 ms`, prompt 17451 / cached 14112 |
| 4 | cortex socket re-attached, `:18800` | 02:20:20.263Z | `192.168.88.2:53606 - "WebSocket /v1/realtime?token=<masked>" [accepted]`, 0.55 s after the brain listened |
| 5 | body-protocol socket re-attached, `:18792` | 02:20:29.061Z | `192.168.88.2:45198 - "WebSocket /robot" [accepted]`, `robot robot-b1a30a98 connected to session reachy` |
| 6 | first Tier B call on the fabric | 02:23:51.411Z | `POST http://192.168.200.2:8004/v1/chat/completions "HTTP/1.1 200 OK"`; **ledger id 19616**, `tier "b"`, `complete_json`, consumer `mind.intent`, ttft 1630.18 ms, total 1630.205 ms, 113 prompt / 18 completion tokens, `error null` |
| 7 | one harness turn spoken in the room | 02:23:40 – 02:23:46Z | `turns` id 3302, `speech_outcome = spoken`, `spoken_ms = 1400`, `chunks = 1` |

The turn was one utterance, not ten. `bench/22/run_turn_22.sh` calls the driver the
ten-turn wrapper calls — `bench/10/mic_feed.py` — directly, with the same arguments
and a one-row inputs file (`bench/22/inputs-1turn.tsv`, row 1 of
`bench/10/inputs.tsv` verbatim), so task 21's symlink stash was not needed and
nothing under `bench/15` or `bench/21` was touched. `--drive-speak 0`: the Pi's
driven socket was the only speaker, and the reply was played in the room.

| | |
|---|---|
| heard / said | "Mother dear father, do you hear me?" → "I'm here." — **1 clause**, 4 TTS chunks, 57,600 bytes, 1.2 s of audio |
| eos → final transcript / first TTS request | 393.294 ms / 1.019 s (task 09: 2.07 s) |
| TTS engine first byte / eos → first audio sent | 685.238 ms after the request / 1.705 s (task 09: 5.03 s) |
| the Pi | `ws-speak summary … wall=2.38s first_text_at=8ms spoken=12 chars underrun_chunks=1 buffered_at_end=0 ws_arrival[chunks=72 slow=1 max_gap=523ms behind=504ms]` |

The STT socket on the fabric against the Wi-Fi one. The lifetimes are not
comparable — Wi-Fi ~5 h and 61 MB, fabric minutes — so rtt, minrtt and MTU are the
reading, and retrans says "nothing yet", not anything about the long run.

| reading | rtt ms | minrtt ms | cwnd | ssthresh | retrans | bytes_sent | bytes_retrans | mss/pmtu |
|---|---|---|---|---|---|---|---|---|
| Wi-Fi, 01:41:42Z | 3.475/0.617 | 1.463 | 19 | 19 | 0/130 | 61,447,537 | 138,904 | 1448 / 1500 |
| fabric, 02:22:48Z (before the turn) | 0.698/0.723 | **0.042** | 10 | — | — | 4,774,618 | — | 8948 / 9000 |
| fabric, 02:24:58Z (after the turn) | 0.853/0.694 | **0.042** | 10 | — | — | 8,943,988 | — | 8948 / 9000 |
| fabric, 02:48:30Z (new socket after gx10-2's reboot, the harness turn and three of Ryan's turns) | 0.985/0.704 | **0.034** | 10 | — | — | 3,816,939 | — | 8948 / 9000 |

A dash is a field `ss` does not print: no `ssthresh` and no `bytes_retrans` means
the connection has never left slow start and has never retransmitted. Minimum round
trip fell **1.463 ms → 0.042 ms**, a factor of 35, and the segment went from 1448 to
8948 bytes on the 9000-byte path. The flip back is the same one line with the old
host: `make speech-remote SPEECH_HOST=10.0.0.46`.

Raw: `bench/22/41-fabric-cutover-gx10-1.txt` (timeline, journal, barrier lines and
arithmetic, the turn, the sockets); `bench/22/42-stt-socket-fabric-early-gx10-1.txt`
with `bench/22/40-stt-socket-wifi-baseline-gx10-1.txt` (the `ss` readings verbatim);
`bench/22/run_turn_22.sh`, `bench/22/inputs-1turn.tsv`, `bench/22/43-run_turn_22.log`,
`bench/22/turn/22-fabric/` and `bench/22/44-archived-snapshot.txt` (the turn, its
artefacts, the 24 MB snapshot kept out of `bench/`).

#### Two interruptions in the first half hour (02:32 and 02:43Z)

**gx10-2's TTS hung at about 02:32Z.** Ryan was at the robot: the VAD beep
fired and no reply came. From this side every step but the audio worked, and
the planning session got the lines at 02:36Z: STT finals arrived on the fabric
and became turns ("Are you there?" 02:34:52, "Hello Richie." 02:35:11), Tier A
answered (ttft 271 ms), the text streamed to the Pi (ws-speak wall 33.7 s,
993 chars), but `turns.speech_outcome` read `silent` for the last three runs
and the Pi's `ws_arrival` showed **0 audio chunks** where earlier runs had
hundreds. The last TTS 200 was 02:31:39Z; after that the brain's speak path
opened its socket but never logged the `GET /health` or `attached as driven
speech` lines, and two of its connections to 192.168.200.2:8013 sat ESTAB
unanswered. `/health` on 8013 accepted TCP and returned nothing in 8 s, twice.
The Pi was innocent this time: mic `muted=0`, camera 24.5 Hz, no gating line.
Tier A, Tier B and STT all answered within 2 ms. Nothing on this box was
changed; the fix was gx10-2's. Raw: the lines are quoted in the 02:36Z message
to the planning session and in `bench/22/45-gx10-2-reboot-watch-gx10-1.txt`.

**gx10-2 was hard-reset at 02:43Z.** Ryan could not log into its desktop and
powered it off. Watched read-only from here, per the planning session's
request, with the times from this box's journal and a 2 s health poll:

| event | time (UTC) |
|---|---|
| fabric link down on both NICs (gx10-2 off) | 02:43:25 |
| fabric link up on both NICs (gx10-2 booting) | 02:43:42 |
| brain begins its STT reconnect spin (`STT engine not reachable`) | 02:44:07.951 |
| 192.168.200.2 answers ping | by 02:45:44 (first check) |
| Tier B `/health` 200 on the fabric | 02:45:55 |
| TTS `/health` 200 | 02:46:40 |
| STT `/health` 200 | 02:46:42 |
| brain: `STT session 3 open on ws://192.168.200.2:18801/v1/realtime` | 02:46:41.418 |
| harness turn r6bccef852ea2: heard, replied, **spoken** (24,000 ms, 7 chunks) | 02:47:00–02:47:24 |
| first Tier B call after the reboot, ledger 19736, 200, ttft 1,660 ms | 02:47:31 |

The brain reconnected on its own; no restart here and no switch to Wi-Fi. The
spin cost 2,381 warning lines in 2 m 33 s (about 15 a second, the 65 ms
no-backoff retry task 22 recorded), which is the one thing worth a later brief.
The fabric came back at 9000 on both sides: `ping -M do -s 8972` passed on both
/30s after the reboot (0.183 and 0.320 ms average) and both NICs still read
MTU 9000, so the plan's warning about a reboot resetting one side to 1500 did
not bite. The harness reply reached the Pi with 1,226 audio chunks, 1 underrun,
but 21 s behind on a 27 s reply (59 slow chunks); an earlier 47 s reply before
the hang was 32 s behind. The fabric is not the cause (minrtt 0.034 ms); that
is TTS production rate on gx10-2's GPU beside Tier B and STT, the shape task 15
saw on one GPU, and it belongs to the next measurement, not to this cutover.
The 24 MB store snapshot the turn took is archived as
`~/bench-archive/22/t22d-reboot-store-snapshot.sqlite` (sha256 in
`bench/22/44-archived-snapshot.txt`); the socket reading is
`bench/22/46-stt-socket-fabric-after-turns-gx10-1.txt`.

## Incident addendum: the robot went silent (2026-09-07T21:07–21:21Z)

Ryan reported the robot not responding at ~21:14Z. Checked in the planning
session's order, each step read-only until the fix (`bench/21/partB/90-incident-camera-black.txt`):

1. **Brain and sockets: healthy.** `/health` ok on loopback and 192.168.88.1
   (MainPID 3639241 since 20:45:49Z, NRestarts 0); both robot sockets
   established from 192.168.88.2 since 20:45:52Z; no error lines.
2. **Engines: healthy.** STT session 1 open on 10.0.0.46:18801 since 20:45:51Z
   with no drop; the brain transcribed every utterance in its own log
   ("turn ended … 'Are you there?'" at 21:14:14Z); Tier B, TTS and Tier A calls
   succeeding; Ryan's turns produced 18 runs until 21:06:34Z, then none —
   turn_marks rows at 21:07:08, 21:07:11, 21:13:54, 21:14:14 and 21:14:40Z with
   no run behind them, i.e. the Pi never sent `chat.send` over /robot.
3. **The Pi's app log (journalctl -u reachy-mini-daemon, BST):** since 11:26
   local, 5,556 lines of "transcription gated: no face detected", and for
   every utterance "mic-muted: dropping transcript '…'" / "speech onset
   ignored". The app's `TRANSCRIBE_REQUIRE_FACE` gate mutes the mic when no
   face has been seen, so the transcripts the brain produced were dropped on
   the Pi before submission. Why no face: the camera pipeline had stopped
   producing frames — `GET :8765/camera/latest.jpg` returned 503 over the link
   (the same camera served 240 KB frames at 30 ms this afternoon) while the
   camera worker still ticked at 24.8 Hz with `cacheread avg=0`; the daemon
   kept reporting the app `running`.
4. **Tier A: healthy** (turn rows and warm calls through 21:06Z).

**Fix (21:18–21:21Z).** The daemon exposes no stop-app route and start-app
refuses while an app runs ("An app is already running"), so the restart went
through the deploy's own routine path: `make robot-deploy ROBOT_FLAGS=--yes`
(same wheel, same merged .env, daemon restart over SSH, start-app), finished
21:20:17Z. After it: `camera/latest.jpg` 200 with 168,747 B at 21:21:32Z; the
app's log shows lores 14 fps / jpeg 8.4 / hd 19–25 fps, "wide-face service
recovered", the tracker attending a face at 22:21:11 local, and no gating or
mute lines since; the brain's /robot socket back at 21:20:24Z and the voice
socket at 21:20:46Z. No engine on gx10-2 was touched; the face gate was not
overridden.

**For Phase 5 (recorded as the planning session asked):** a black camera on
the Pi silences the robot entirely, because the body app's transcript gate
needs a face — a body-app dependency Phase 5 should remove. The camera
pipeline died silently this morning while the app and the daemon reported
running; the robot's own digest for 2026-09-06 ("I explained my camera has
been black") noticed it before anyone did. Also: this incident's load on the
box was one agent reading logs; no build or test ran during Ryan's session.

**Second report, 21:30–21:33Z: "the robot says STT is down."** Not an
outage. The Pi's voice socket was accepted on every open since the redeploy
(eight accepts, no 401/403), its scribe was receiving partials and
utterances, the redeploy had pulled the live env first (merged = pull +
overrides, URLs on 192.168.88.1, tokens unchanged), and the brain's STT
session to 10.0.0.46 transcribed every one of Ryan's turns, each answered
and spoken. The sentence was the model's own reply at 21:28:44Z to "Why is
transcription reading Richi as Ricci?": "STT (the speech-to-text part) has
been offline for most of the day … it's worse right now because STT's been
down for hours and the fallback's doing its best" — a confabulation with no
basis in its context or the store and no fallback in the system. What is
real is transcription accuracy on proper nouns ("Richie" -> "Ricci",
"Allison" inserted, "voice" -> "vice"). Nothing changed. Two follow-ups for a
brief: a truthful one-line engine-health fact in the Self block so the robot
can answer questions about its own hearing without inventing status, and
"Richie" in the STT/wake alias list if Ryan uses it for the robot.

## Acceptance

Item by item, as they stand at the pause (2026-09-07T16:15Z). Part C is the one
criterion that is not met, and it is not met because it has not run yet.

- **Part A: the migration on the live store recorded; the brain warm with the
  weekly jobs armed; the eight deadlines as computed.** **Met.** The migration
  is bounded at ≤ 32 ms with the reason the `applied_at` stamps cannot bound it
  written down; 2,890 `turns` rows and the 46-hit FTS probe survived; the brain
  is warm at schema 10; `eras` and `reflect` are armed as weekly faculties and
  will first run **tonight, as the catch-up for Sunday 2026-09-06**, with the
  first real-Sunday key `@2026-09-13`; all eight deadlines are computed from the
  live store's own inputs, and task 20 D.1's `intentions` rows are corrected.
  The log rate is 0.40 lines/min against F.8.8's 0.35. Pointers:
  `bench/21/partA/00-tree-store-restart.txt` and A.2's four tables.
- **Part B: the marked rows beside the Pi's lines, all four outcomes seen live,
  the drain's two ledger rows.** **Met for B.1–B.3, and the column is now right
  live.** All four outcomes were produced live (B.2) and the drain folded a real
  proposal back for the first time (`ledger` 16376) and dropped a cancelled one
  (nothing after 16423, B.3). B.1's first run marked **8 of 12 replies wrongly**
  — 5 spurious `cut`, 3 NULL, none of the twelve actually cut — through three
  wiring defects; the planning session ruled on all three plus `spoken_ms`, B.5
  is the fix, B.6 is the re-run on it (**11 `spoken` / 0 `cut` / 2 NULL of 13**,
  `chunks` = clauses on 11 of 11, `spoken_ms` = the reply's own PCM on 11 of 11
  at +0 ms), and B.7 fixed the one defect B.6 left — the speaker gate that
  dropped a draining reply's mark entirely. **B.7's live line, on the brain
  restarted onto `51012e2`:** the B.1-shaped pass of 16:00:46Z–16:10:26Z gives
  **13 `spoken`, 0 `cut`, 0 NULL of 13** (against B.6's 11 / 0 / 2), `chunks`
  equal to the gateway's clause count on **13 of 13**, `spoken_ms` equal to the
  reply's own PCM at **+0 ms on all ten fed replies**, and **four of the
  thirteen replies drained past the next ack with the next socket having
  claimed the speaker 10.3–43.4 s before their own `audio.end` — every one of
  the four marked its own row**, with its own clause count and its own PCM.
  Thirteen sockets attached, fourteen closed, no close overwrote a finished
  row. Rulings 1, 2 and 4 hold live. **B.8 (2026-09-07T20:16–20:33Z) re-runs
  B.2's outcomes on the fixed recorder and closes ruling 3**, which until then
  had unit tests only: nine driven runs on session `t21b8` give **`silent`
  (turn 3220), `cancelled` with `spoken_ms` 0 (3244), `cut` with `spoken_ms`
  4 320 = its 207 360 PCM bytes at 24 kHz (3228), and `spoken` (3258)**;
  `spoken_ms` equals the gateway's own `pcm_bytes` at the sample rate on **6 of
  6** rows that have a gateway row, now including `cancelled` and `cut`; and
  **five of the nine marks were made 3.6–15.4 s before their assistant row
  existed, and every one of the five rows carried its outcome at the instant it
  first appeared** — a 20 Hz read-only probe watched each row materialise,
  against three controls whose marks arrive after the persist and whose rows
  appear NULL first. Two findings are recorded and not fixed: a barge-in inside
  the first-clause hold classifies as **`silent`** rather than `cancelled`
  (before the first delta `emitted_chars` is 0, so `classify` takes its
  `silent` branch — turns 3230 and 3238), and a cancel at `audio.start` reads
  `cancelled` with `spoken_ms` **301** because that much PCM had already left
  (turns 3224, 3252). Raw:
  `bench/21/partB/71-live-check-speaker-gate.txt`,
  `73-attribution-livecheck.txt`, `74-speaker-claim-livecheck.txt`,
  `turns/t21b7/`, and B.8's `80-race_probe.py`, `81-*` .. `88-*`,
  `89-rows.txt`, `89-brain-log.txt`.
- **Part B.4: not done.** Ryan's — ten spoken turns at the robot, whenever
  convenient; the brief marks it non-blocking and says the rows will be there
  afterwards.
- **Part C: the window table with sized deadlines, the corpus marks, the
  digest.** **Pending — it runs tonight**, 2026-09-08 01:45 local, target
  2026-09-07, with the weekly pair keyed `@2026-09-06` as the catch-up. No
  samplers are armed. The table, the sized deadlines beside the times the calls
  used, the corpus marks and the digest are to be written next session from the
  `jobs` / `ledger` / `state` rows and the rendered corpus. Nothing is claimed
  for it here.
- **Part D: the three items measured or decided and recorded.** **Met.** D.1 is
  **measured**, not just decided: 0.12 s (task 19's unit, no client) and 0.16 s
  (this task's, no client), both `success`; with a client held, 60 s → **10.17
  s**, both `timeout`/SIGKILL — the bounded stop takes an arm switch's cost from
  60 s to 10 s, and the real fix is named as the engine's
  (`bench/21/partD/10-*`, `11-*`). D.2 is **decided** — the absolute repo path
  stays, scoped, with the `cp`-through-a-symlink hazard demonstrated and the
  consequence for `gx10-2`'s overlays written out for that box's worker. D.3 is
  **built** — the `nightly:`/`weekly:` filter, the stamps toggle, three tests
  and the contract line.
- **`make test` and `make lint` clean; nothing over 5 MB under `bench/`.**
  **Met.** `make test` **2 815 passed, 1 skipped, 1 xfailed** in 86.35 s and
  `make lint` `All checks passed!`, both in
  `bench/21/partB/70-lint-test-speaker-gate.txt`. Nothing under `bench/21/` is
  over 5 MB (`find bench/21 -size +5M` is empty; `bench/21` is 3.6 MB): each of
  the three harness passes' 23 MB `store-snapshot.sqlite` was moved to
  `~/bench-archive/21/` with its sha256 recorded (`01-`, `62-` and
  `72-archived-snapshot*.txt`).
