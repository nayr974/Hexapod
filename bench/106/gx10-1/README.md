# bench/106/gx10-1 — the scripts and raw output behind results 106

Landed **2026-09-25 ~11:2xZ** by a records task, off the gx10-1 session
scratchpad, so that every script `docs/results/106-sev-describe-cost-and-visibility.md`
cites resolves in the repo. **Nothing here was re-run to land it** — the files are
byte-for-byte the ones that produced the published numbers, mtimes preserved.

Results 106 is one file with four parts written by three sittings:

| part | written | scripts |
|---|---|---|
| A, B, C.1 (READ half) | 2026-09-25 06:0x–06:2xZ | `series.py` … `poll.sh` below |
| E (design only) | 2026-09-25 06:3x–06:4xZ | `e1.py` … `e10.py` |
| D (WRITE half, in a worktree) | 2026-09-25 06:3x–08:1xZ | `rk_block.py`, `rk2.py`, `dropq.py`, `run.sh`, `run-plain.sh`, the receipts |
| A.1.4 denominator correction | 2026-09-25 ~10:5xZ | `denom.py`, `denom.txt` (already committed) |

## Store access — read this before running anything here

**Every `.py` in this directory that opens the brain's store opens it READ-ONLY**,
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro` with `uri=True`. Checked
file by file at landing time; there is no read-write open in the directory.
Columns are selected by name and no script selects or prints `turns.text`, a
`turn_cut` `partial`, or SEV scene text.

Two scripts (`attrib.py`, `gwday.py`) do `SELECT json` on `model_gateway` rows.
That is deliberate and not the leak the privacy rule names: those rows are
double-encoded (`json_type()='text'`), so `json_extract` cannot reach into them
and the blob has to be `json.loads`-ed twice in Python. Both scripts print only
named keys (`tier`, `tags.consumer`, token counts, `latency_ms`) and never the
object. A reader modifying them must keep that property.

**Two scripts WRITE to repository source files** and are the exception to
everything above — see `rk_block.py` and `rk2.py`.

---

## Parts A, B and C.1 — the read half (all read-only, 2026-09-25 06:0x–06:2xZ)

| file | what it produced | cited by |
|---|---|---|
| `load.py` | the counter-reset scan (`described` decreasing between consecutive `tick_summary` rows) that picked the 09-24T08:25:33Z epoch | "The window, and why" — the reset list. **Not named in the file's script list at line 7–9**; it is the first script of the sitting. |
| `series.py` | the per-calendar-day SEV counter table plus the chosen epoch, from `tick_summary` deltas | "The window, and why" (line 50: 09-21 rejected for its 851 failed calls) |
| `hourly.py` | describes per hour and the non-event fraction over the epoch | **A.1.1** (heading names it) |
| `idle.py` | the two regimes — room empty vs occupied — and the describes-per-minute histogram | A.1.1, line 82 |
| `b1.py` | the non-event fraction banded by the minute's describe rate, and the fires → calls reconciliation | A.1.1 line 92 ("~72 % in every regime and at every rate"); its docstring says B.1 because it was written for B.1 and used in A.1.1 |
| `poll.sh` | 30 samples of the engine's `/metrics`, 60 s apart, filtered to the vLLM series → **`metrics_series.txt`** | A.1.2, line 120 |
| `metrics_series.txt` | the derived table `poll.sh` wrote, 06:07:35Z → 06:36:5xZ; the input of `mdelta.py`, `attrib.py`, `reg.py` | A.1.2 |
| `mdelta.py` | the first-to-last delta over that series: 135 completions, 7.50/min, the engine busy fraction | A.1.2, line 120 |
| `attrib.py` | attribution of that window's completions between SEV and the gateway's tier-A rows: 56 SEV describes vs the gateway rows | A.1.2, line 137 |
| `reg.py` | the per-interval two-variable least squares, inference seconds ~ describes + tier-A calls, and the 3.36–3.42 s/describe range | A.1.2, line 143 |
| `a1.py` | the A.1 reader: the zero-returning controls driven first, then `sev_event` token/`call_ms` distributions and the `call_ms ~ completion_tokens` regression | header list only (line 7) |
| `a14.py` | A.1.4's first pass: `sev_aborted`/`sev_held` by regime, and Ryan's turns whose PENDING falls in a known describe window | header list only (line 7); A.1.4 |
| `abortcost.py` | what the aborted describes cost the turn that caused them, against a no-abort/no-hold control | A.1.4, line 186 |
| `gap.py` | the eight post-abort turns, printed with each describe's start offset and remaining time | A.1.4, line 275 |
| `a2.py` | **A.2 pass 1** — the four arms (in-flight / ended ≤1 s / ≤2 s / clear ±10 s), the power line written before the deltas, the uncached-token confounder | A.2, line 317 |
| `a2b.py` | **A.2 pass 2** — Mann-Whitney with tie correction, the bootstrap CI on the median difference, the band-matched comparison, and TTFT against the describe's *remaining* time | A.2, line 317 |
| `a2c.py` | **A.2 pass 3** — remaining vs total duration as the predictor, and the arm split at the first `sev_aborted` row | header list only (line 7) |
| `replay.py` | the B.1 replay table: levers L1–L6 against the epoch's real triggers, with misses and emitted-misses per lever | **B.1**, line 407 |
| `replay2.py` | lever L3′ — the presence gate extended to the motion path — replayed exactly, per day, plus the arrival-lag count | **B.1**, line 407. Results 106 line 441 records that its numbers "are **unsound for that reason and are not reported here**"; the script is kept because the refutation is the finding. |
| `gwday.py` | the gateway's under-reporting: 4.14× for SEV's calls, 7.50× for total tier A over the epoch | **B.2**, line 481 |

`a2.py` → `a2b.py` → `a2c.py` are three successive passes over the same
population, not three revisions of one file: **`a2.py` and `a2b.py` produced the
published A.2 numbers**, `a2c.py` is the follow-up that chose *remaining* over
*total duration* as the predictor. None supersedes another.

Already committed, from the ~10:5xZ correction sitting:

| file | what it produced | cited by |
|---|---|---|
| `denom.py` | the A.1.4 denominator both ways (279 "at all" vs 261 "reached a first token"), read-only | A.1.4, "THE DENOMINATOR, NAMED (corrected 2026-09-25 ~11:0xZ)", line 242 |
| `denom.txt` | that script's output | same |

## Part E — the ambient hold, design only (all read-only, 2026-09-25 06:3x–06:4xZ)

Results 106 line 706 cites these as `…/scratchpad/106/e1.py … e10.py`. **They were
never under `scratchpad/106/`; they were written to the scratchpad root.** The
names are right and the path was wrong; see the dated correction in the results
file. Only `e1.py`, `e3.py`, `e7.py` and `e10.py` are named individually there —
the other six are inside the `e1 … e10` range and are listed here for the first
time.

| file | what it produced | cited by |
|---|---|---|
| `e1.py` | the eight in-flight turns identified by PENDING timestamp, with their `gate`, `admission_priority` and `turns` metadata (role/source/speaker/ts — no text) | E.0.2 |
| `e2.py` | the `gate` × `admission_priority` breakdown of the era's turns: 320 at priority 100, 64 at `gates:not-voice` | E.0.3 |
| `e3.py` | A.2's arms re-run inside each admission class, reproducing 25 / 8 / 2,014 / 784 / 280 exactly | **E.0.3**, line 770 |
| `e4.py` | the ledger events and `turns` rows carrying the `gates:not-voice` run ids | E.0.2 |
| `e5.py` | seconds since the last `person.enter`/`reappear` for each of the eight, and uncached-token medians per class | E.0.4 |
| `e6.py` | the lead: wake row → `wake_delivered` → run PENDING, for the not-voice runs | E.0.4, E.2 |
| `e7.py` | the powered version of E.0.3: MWU, bootstrap CI and the MDE line for the not-voice and voice arms separately | **E.0.3**, line 770 |
| `e8.py` | `wake_delivered` `spoke`/`why` counts and the wake-row → delivered lag, including the never-delivered count | E.2 (failure mode 2, the swallowed append) |
| `e9.py` | how many event-describes start inside `[wake row, run terminal]` — the cost of a hold left set | E.4 |
| `e10.py` | the eight turns with the `wake` row placed relative to the describe's own start: 5 covered by the hold, 2 by the abort, 1 lost | **E.6**, line 1102 |

## Part D — the write half (2026-09-25 06:3x–08:1xZ, in a `git worktree` on `/dev/shm`)

`rk_block.py` and `rk2.py` are **not** revisions of one another and neither is a
reader:

| file | what it did | cited by |
|---|---|---|
| `rk_block.py` | **WRITES.** Adds `SEV_CALL`, the `sev_call` key block, its `Surface` entry and its `__all__` names to `perception/src/perception/row_keys.py` **and** `brain/src/brain/row_keys.py`, with the D.1 docstrings. Anchored by `assert src.count(anchor) == 1` on five anchors, so it refuses a tree it does not recognise. | D.1 (uncited by name) |
| `rk2.py` | **WRITES.** The D.4 follow-up to `rk_block.py` on the same two files: `SEV_PAUSED` and `SEV_RESUMED`, the runtime pause's two edge events. Runs *after* `rk_block.py`, not instead of it. | D.4 (uncited by name) |
| `dropq.py` | read-only. The `sev_dropped` / `sev_*` event census and the `clips_dropped` vs `dropped_*` counters on the epoch's first and newest `tick_summary` — the source of the 13-row disagreement the `sev_dropped` must-fail receipt asserts. | D (uncited by name) |
| `run.sh` | the worktree's pytest runner **with the cv2 overlay on `PYTHONPATH`**, resolved out of the uv cache. **Superseded as the whole-tree runner** — running everything under it is the fault results 106 records at line 1574, and it is why two tests passed in the worktree and were red on the live tree. Kept because it is still the correct runner for `tests/rules/test_perception_sev.py`, which carries `pytest.importorskip("cv2")` and genuinely needs `make test-overlay`. | line 1574 |
| `run-plain.sh` | the second runner, no cv2 anywhere — **the mode `make test` runs in**, and the one that reproduced the live tree's failure on the first try. This is the runner behind the published receipt. | **lines 1553, 1574** |

Both runners hard-code the worktree at `/dev/shm/hexapod-106d`, which no longer
exists; `run.sh` also hard-codes a uv cache archive hash. They are records of what
ran, not commands to re-run as-is.

### The Part D receipts

Ten `.ids` files, 104 lines each: the sorted `FAILED`/`ERROR` test ids from the
five paired whole-tree runs (`b*` = pristine baseline checkout, `t*`/`tree` =
this branch). **All ten are byte-identical**, which is the receipt for results
106's claim that "the failure sets are identical — `comm` on the sorted id lists
returns nothing in either direction", and that it stayed true across every merge
the branch took while the live tree moved:

| pair | taken | tree | overlay |
|---|---|---|---|
| `base.ids` / `tree.ids` | 07:09Z | off `45139cbd` | cv2 on both sides (superseded) |
| `b2.ids` / `t2.ids` | 07:31Z | merged onto `6da78b8a` | cv2 on both sides (superseded) |
| `bp.ids` / `tp.ids` | 07:56Z | merged onto `0f31d9cf` | **no cv2** |
| `bf.ids` / `tf.ids` | 08:04Z | merged onto `2253c33d` | **no cv2** — the published table |
| `b3.ids` / `t3.ids` | 08:11Z | `2253c33d`, retaken | **no cv2** |

`hexapod-base.final.txt` and `hexapod-106d.final.txt` (08:04Z) are the full `-q`
pytest captures of the published pair — the pristine `2253c33d` checkout and this
branch, no cv2 on either side. They carry the 85 failure tracebacks and 19 errors
that back the claim that the 104 are sparse-checkout artefacts.

**One caveat on these two captures, found at landing time and not resolved
here.** Each ends inside `short test summary info`: pytest's final
`N passed, M skipped` line is not in the capture. Counting the progress markers
gives 6,083 passed / 11 skipped on the baseline and 6,136 / 11 on the branch,
against the results file's 6,090 / 133 and 6,143 / 133. The **+53 delta and the
104-item failure set reproduce exactly** from these files; the absolute totals do
not, because roughly 128 progress markers (nearly all skips) are missing from the
capture along with the summary line. Treat these two files as the receipt for the
delta and for the failure set, and the results file's table as the receipt for the
absolute totals.

## Deliberately NOT landed

* `scratchpad/106D/sev.bak`, `sev.bak2` (188 KB each) — mid-edit copies of
  `perception/src/perception/sev.py`, a tracked file. Git holds the before
  (`45139cbd`) and the after; a third copy in `bench/` is a second source of truth
  for a file that has one.
* `scratchpad/106D/hexapod-base.2.txt`, `hexapod-106d.2.txt` (07:19/07:31Z, cv2 on
  both sides) — the receipt results 106 itself marks superseded.
* `scratchpad/106D/hexapod-base.plain.txt`, `hexapod-106d.plain.txt` (07:5xZ) — the
  first no-cv2 pair, on `0f31d9cf`; superseded by the 08:04Z pair. Their `.ids`
  (`bp`/`tp`) are landed.
* `scratchpad/106D/hexapod-base.f2.txt`, `hexapod-106d.f2.txt` (08:11Z) — the
  retake seven minutes after the published pair; three more tests on the pristine
  side, identical failure set. Their `.ids` (`b3`/`t3`) are landed.
* `scratchpad/106/FINDINGS.md` (36 KB) — the draft whose text became Parts A, B and
  C.1 of the results file, header and all. The results file is the record; a
  second copy under `bench/` is a record that can diverge from it.
* `scratchpad/106/m0.txt` (62 KB) and `m0.stamp` — one raw unfiltered `/metrics`
  scrape at 06:07:10Z, taken before `poll.sh` started. Nothing cites it and nothing
  reads it; `metrics_series.txt` is the derived table and it is landed.
* `scratchpad/106/poll.log` — zero bytes.
