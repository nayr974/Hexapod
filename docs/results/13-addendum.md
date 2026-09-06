# Task 13 addendum: two bounded checks on the TTFT gate item

**What and why.** Task 13 left one acceptance item uncalled — "TTFT at the desk
at or under 1.5 s" (`docs/results/13-console-and-golden-tests.md` D.4 and D.7)
— and named a single thing that would close it: one re-run of task 12's release
arm on this HEAD. Reviewing that, the planning session asked for two bounded
checks. Verbatim:

> (1) The live turns paid ~0.82 s for the floor classifier. With no perception,
> state.room_now should be absent and the floor gate should take the solo
> bypass; check whether a Part F or Part E fixture row is still in the live
> store making the room look occupied, and if so remove it and record the TTFT
> on ten harness turns after, so the gate's TTFT item is measured on the brain
> as it will actually run. (2) The release-arm rerun on this HEAD you named as
> closing the TTFT item: run it, ten turns, and report the p50. Push both as a
> task 13 addendum.

**Where.** `gx10-1`, 2026-09-06 **20:23–20:57 UTC**. HEAD **a239fb8**, working
tree clean apart from `bench/13/addendum/` itself. The brain was the one
already running — `brain.service` `MainPID 1078906`, `NRestarts=0`, active
since 19:55:29Z — and **it was not restarted**. A restart was considered and
rejected on the code: `GateStack._decide` reads the room row from the store on
every turn (`brain/src/brain/turn/gates.py:1190`, `room = read_room(self.store)`),
so nothing about the room state is cached in memory and there was nothing a
restart could have cleared. No unit was started, stopped or restarted in this
pass.

**Versions** (`bench/13/addendum/00-versions.txt`, captured 20:27:47Z):

| | |
|---|---|
| HEAD | `a239fb8e0c1af9cdfc22dcab51d481230c1e7ba0` |
| kernel | `Linux 6.17.0-1032-nvidia #32-Ubuntu SMP PREEMPT_DYNAMIC aarch64` |
| OS | Ubuntu 24.04.4 LTS |
| GPU / driver | NVIDIA GB10, `580.173.02` |
| CUDA | 13.0, V13.0.88 |
| uv / python | `uv 0.12.9`, `Python 3.12.14` (never the system python) |
| Tier A | `unsloth/Qwen3.8-27B-NVFP4` as `tier-a`, `127.0.0.1:8000`, `max_model_len 65536` |
| Tier B | `Qwen/Qwen3.5-4B` as `tier-b`, `127.0.0.1:8004`, `max_model_len 16384` |
| brain unit | `MainPID 1078906`, up 19:55:29Z, `NRestarts=0` |
| knobs (anchor grep only, no value beyond the two named) | `BRAIN_DECODE_PACING=first_clause_hold` (line 97), `BRAIN_FIRST_CLAUSE_RELEASE=event` (line 98); `BRAIN_GATE_{PRESENCE,REST,FLOOR}`, `BRAIN_FLOOR_CLASSIFIER`, `BRAIN_FLOOR_CLASSIFY_TIER`, `BRAIN_FLOOR_N_PRESENT_FRESH_S`, `BRAIN_GATE_PRESENCE_FRESH_S` all **absent** = the code defaults |
| `/health` at the start | `gates {presence: shadow, rest: shadow, floor: shadow}`, `decode_pacing {mode: first_clause_hold, release: event, hold_max_s: 4.0, abort: true, request1_max_tokens: 40}`, `history {session: reachy, turns: 314, blocks: 7, tokens: 10166}`, `prefix_tokens 15680`, `schema_version 6` |

Raw data: `bench/13/addendum/` — `SUMMARY.md`, `COMPARE.md` (+ `compare.py`),
`00-versions.txt`, `check1/`, `check1-perturbed/`, `check2/`, `03-solo-confirm/`.

**Ryan was absent.** No turn in this pass was spoken by a person. Everything
reached the robot the way every arm since task 10 has: ten recorded LibriSpeech
utterances fed to the brain's own microphone socket by `bench/10/mic_feed.py`
with `--drive-speak 0`, so the Pi's driven socket is the only speaker, plus one
read-only `journalctl` pull from the Pi over ssh.

---

## Check 1

### The answer first

**Yes, a fixture row is still in the live store. No, it is not what makes the
floor classifier run, and it was not deleted.** The floor gate was *already*
taking the solo bypass before this pass touched anything, and had been since
17:26:44Z.

### The row, verbatim

`bench/13/addendum/check1/01-store-state-before.txt`, captured 20:28:23Z from
`file:~/.local/share/hexapod/hexapod.db?mode=ro`:

```
  id=5  key='room_now'
    writer     = 'bench.11.partD.fixture'
    ts         = '2026-09-06T13:03:52.999Z'
    updated_at = '2026-09-06T17:26:43.120Z'
    json       = {"ts": "2026-09-06T17:26:31.120Z", "camera_ok": true, "people": 1,
                  "unknowns": 1, "last_present_ts": "2026-09-06T17:26:31.120Z",
                  "names": ["Ryan"], "gaze": {"Ryan": "2026-09-06T17:26:40.120Z"}}
    -> payload ts age at capture: 10913 s
```

It is `bench/11/partD/fixture_rows.py`'s `state_rows()["room_now"]` exactly —
`WRITER = "bench.11.partD.fixture"`, `people 1 + unknowns 1`, `ts` stamped 12 s
before the write. Its `updated_at` of **17:26:43.120Z** is the last tick of
task 12 arm B's `fixture_keepalive.sh` (that arm's own
`bench/12/release/runs/event/fixture-keepalive.log` and its `samplers.txt` pid
885149). The same writer owns the twelve `self.*` `state` rows and all four
`entities` rows, all with the same `updated_at`.

The only other `state` row matching `room|rest|presence|daemon` is `rest`,
written by the real writer `brain.turn.gates`. There is no `presence.*` or
`daemon.*` row at all — no perception service exists on this box yet.

### Why that row does not make the classifier run

Three windows read the same `state.room_now`, and they are different lengths:

| window | constant | file:line | what it decides |
|---|---|---|---|
| 60 s | `VOICE_PRESENCE_FRESH_S` | `brain/src/brain/turn/gates.py:126` | presence: older ⇒ `daemon-stale` ⇒ respond |
| **90 s** | `FLOOR_N_PRESENT_FRESH_S` | `brain/src/brain/turn/gates.py:198` | **`n_present`: older ⇒ 1 ⇒ the solo bypass** |
| 360 s | `ROOM_FRESH_S` | `brain/src/brain/context/blocks.py:53` | the Room model block: older ⇒ "Blind" |

The floor gate calls the classifier only after it has failed both early exits
(`brain/src/brain/turn/gates.py:1338-1370`):

```
1338    n_present = n_present_from(room, wall, fresh_s=self.config.floor_n_present_fresh_s)
...
1360    if score.name_hit:  return Ruling(False, "floor:name", ...)
1362    if score.solo:      return Ruling(False, "floor:solo", ...)
...
1368    verdict = await self._classify(...)
```

and `score.solo` is `n_present <= 1` (`gates.py:803`), with

```
480  def n_present_from(room, now, *, fresh_s) -> int:
487      if not isinstance(room, Mapping):        return 1
489      ts = _epoch(room.get("ts"))
490      if ts is None or (now - ts) > fresh_s:   return 1
491      return _count(room.get("people")) + _unknowns(room)
```

So **the exact condition that triggers the classifier is: a `state.room_now`
row whose payload `ts` is younger than 90 s AND whose `people + unknowns` is at
least 2, on a voice turn that is not a continuation and does not contain a wake
name.** A missing row, and a row older than 90 s, both give `n_present = 1` and
both take `floor:solo`. The fixture row's `ts` was 10,913 s old, so it was
already producing the solo bypass — it is stale data, not occupancy.

What made the classifier run in task 12 was not the row's presence but
`bench/11/partF/fixture_keepalive.sh` rewriting it every 120 s. That script
exists precisely to hold the row inside a freshness window, and with it running
the row is 12–132 s old, i.e. inside the 90 s floor window for about 78 s of
every 120 s cycle. It has not run since 17:26:43Z.

### The store agrees, before anything was touched

`bench/13/addendum/check1/01-store-state-before.txt`, same capture:

* the **last 30 `runs` rows on session `reachy`** (10 distinct runs, 20:06–20:18Z):
  `floor:solo` **30 of 30**, `floor:shadow:*` **0**, classifier **0**;
* over the whole `runs` table, the last row whose floor gate did anything other
  than solo/name/off is **2026-09-06T17:26:44.618Z** — the last turn of task 12
  arm B.

And the fourteen live robot turns that produced task 13's 1,439 ms p50 all read
`floor:solo` too (checked run by run; `bench/13/live/22-reachy-runs.txt` lists
them). **This corrects D.4**, whose table row for those turns says the
classifier "ran (voice path)". It did not, on any of the fourteen.

### The decision: not deleted, and why

The peer's instruction was conditional — *"check whether … a fixture row is
still in the live store **making the room look occupied**, and if so remove
it"*. The row does not make the room look occupied; the gate already reads it
as blind. The instruction's other branch therefore applies, and no row was
deleted. Three further reasons, all measured rather than asserted:

1. **Deleting it changes no gate outcome.** With the row: `n_present = 1` →
   `floor:solo`. Without it: `n_present = 1` → `floor:solo`. The only change is
   the presence gate's trace string, `presence:daemon-stale` → `presence:no-perception`
   (`gates.py:457-477`), and both of those fail open and admit.
2. **Deleting it changes the prompt by ~15 tokens.** Rendering
   `blocks.render_room` against the live store three ways (working in
   `bench/13/addendum/` notes, reproduced below) gives
   `"Blind: the room model is stale (3 h ago, the freshness window is 360 s).
   The roster is withheld."` = 31 approx tokens with the row, against
   `"Blind: no room model has been written yet."` = 16 without it. At the
   0.48–0.93 ms per uncached token fitted in `bench/12/ttft/ANALYSIS.md` that
   is 7–14 ms of TTFT — below the run-to-run noise of these arms by two orders
   of magnitude.
3. It is data this session did not create, on a live store, and the working
   agreement says not to delete such data unless the task needs it. It did not.

**What it would take to make the classifier skip if it were running** (for the
record, since nothing here needed it): a room row younger than 90 s showing at
most one occupant, which is what real perception will write for a one-on-one
conversation; or `BRAIN_FLOOR_CLASSIFIER=0`; or `BRAIN_GATE_FLOOR=off`. No code
was changed.

**The deployed consequence, and it is the important one:** the floor classifier
is *not* on the one-on-one path at all. `n_present` is `people + unknowns`, so
Ryan alone at the desk is `n_present = 1` → `floor:solo` → no Tier B call, with
real perception exactly as without it. The 0.82 s the classifier costs is paid
only when the room genuinely holds two or more people and the utterance neither
names Reachy nor continues a run.

### Confirming the solo bypass on the next turn

`bench/13/addendum/03-solo-confirm/00-one-turn.txt`, 20:46:15Z, one
`bench/12/partE/one_turn.py` turn on session `addendum13-probe` after check 2's
keepalive had been stopped and the row had aged past 90 s again:

```
runs.gate: 'presence:daemon-stale rest:awake floor:solo'
runs row:  state=FINAL prompt_tokens=15975 cached_tokens=15680 uncached=295 ttft_ms=266
-- tier-b floor-classify rows for this run: **0**
```

Every ledger row that turn wrote is listed in that file: one `tier=a` `turn`
call, two `tier=embed` recall calls, and nothing on Tier B.

### The arm: ten harness turns, the brain as it will actually run

No `fixture_rows.py`, no keepalive, no restart. `bench/13/addendum/check1/`.

```
$ bash bench/12/partE/box_snapshot.sh "..." > check1/box-before.txt
$ uv run python bench/10/mic_feed.py --drive-speak 0 --inputs bench/10/inputs.tsv \
      --out bench/13/addendum/check1 --label check1-as-it-will-run \
      --turn-timeout 420 --driven-grace 240
$ uv run python bench/10/pi_summary.py --chain check1/chain.json --out check1/measure.md \
      --ssh --journal-out check1/pi-journal.txt        # read-only, masks token=
$ uv run python bench/12/partE/arm_summary.py  check1 ...   > check1/arm-summary.md
$ uv run python bench/11/addendum/pacing_rows.py check1 ...  > check1/pacing-rows.md
```

20:49:12–20:55:32Z. Samplers `bench/05/gpu_sample.sh` (1 Hz) and
`bench/12/partE/metrics_sample.sh` (1 Hz), both stopped by the PID in
`check1/samplers.txt`. The knob is confirmed live three ways: the anchor grep
above, `/health.decode_pacing.release = "event"`, and `hold_release_mode:
"event"` on **10 of 10** `decode_pacing` ledger rows.

#### Per turn

| # | run | gate | Tier B classify ms | TTFT chain `send>delta` s | runs.ttft_ms | eos>final s | eos>first audio s | first clause>first audio s | runs.total_ms | requests | hold_s / release / mode | prompt | cached | uncached |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r108bd114471a` | `presence:daemon-stale rest:awake floor:solo` | none | 1.768 | 662 | 0.394 | 3.582 | 0.905 | 5452 | 2 | 0.803 / audio_sent / event | 29130 | 28224 | 906 |
| 2 | `r084744e4b4b8` | `presence:daemon-stale rest:awake floor:solo admission:queued` | none | - | 1470 | - | - | 3.139 | 16107 | 2 | 0.957 / audio_sent / event | 29190 | 28224 | 966 |
| 3 | `r60be8bfbceeb` | `presence:daemon-stale rest:awake floor:solo` | none | 0.730 | 727 | 0.393 | 2.746 | 0.918 | 10304 | 2 | 0.808 / audio_sent / event | 29185 | 28224 | 961 |
| 4 | `r7ef5f2881a7b` | `presence:daemon-stale rest:awake floor:solo` | none | 1.424 | 723 | 0.393 | 2.833 | 0.916 | 5661 | 2 | 0.796 / audio_sent / event | 29151 | 28224 | 927 |
| 5 | `rafad60aaf752` | `presence:daemon-stale rest:awake floor:solo` | none | 0.746 | 740 | 0.365 | 3.338 | 0.914 | 31707 | 2 | 0.806 / audio_sent / event | 29384 | 28224 | 1160 |
| 6 | `r4b72bf738bf0` | `presence:daemon-stale rest:awake floor:solo` | none | 0.773 | 770 | 0.396 | 11.235 | 1.562 | 16396 | 2 | 0.840 / audio_sent / event | 29270 | 28224 | 1046 |
| 7 | `rf106ac6cbee5` | `presence:daemon-stale rest:awake floor:solo` | none | 2.620 | 1412 | 0.393 | 6.572 | 1.934 | 14683 | 2 | 0.800 / audio_sent / event | 28680 | 28224 | 456 |
| 8 | `rc113b1ef79a1` | `presence:daemon-stale rest:awake floor:solo admission:queued` | none | - | 2983 | - | - | 1.285 | 10041 | 2 | 1.067 / audio_sent / event | 28698 | 28224 | 474 |
| 9 | `rc6a98e924895` | `presence:daemon-stale rest:awake floor:solo` | none | 1.503 | 1500 | 0.397 | 3.313 | 0.916 | 12718 | 2 | 0.801 / audio_sent / event | 28766 | 28224 | 542 |
| 10 | `r2e076d487720` | `presence:daemon-stale rest:awake floor:solo` | none | 1.918 | 1915 | 0.365 | 10.569 | 1.052 | 46774 | 2 | 0.910 / audio_sent / event | 28786 | 28224 | 562 |

`TTFT chain` is `send → first delta` off the mic socket's own `turn_marks` row
— the number task 12's D.4 quoted as "TTFT p50 1.204 s", and the only one of
the two that contains the gates. `runs.ttft_ms` starts at `_start_run`
(`brain/src/brain/turn/engine.py:696-704`), which the engine reaches only after
`GateStack.decide` has returned, **so `runs.ttft_ms` never contains the floor
classifier.** Both are reported throughout because task 13 quoted one and task
12 quoted the other. Recall, underruns, the token budget and the gate ledger
rows per turn are in `check1/arm-summary.md`; the hold's extra fields are in
`check1/pacing-rows.md`.

#### The percentiles

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| **TTFT, chain `send > first delta`** | 8 | **1.424 s** | 2.620 s | 0.730 | 2.620 |
| `runs.ttft_ms` (post-gate) | 10 | **770 ms** | 1,915 ms | 662 | 2,983 |
| eos → final | 8 | 0.393 s | 0.397 s | 0.365 | 0.397 |
| eos → first TTS request | 10 | 2.677 s | — (p95 9.674) | 1.100 | 9.674 |
| eos → first audio | 8 | 3.338 s | 11.235 s | 2.385 | 11.235 |
| first clause → first audio | 10 | 0.918 s | 1.934 s | 0.905 | 3.139 |
| `hold_s` | 10 | 0.806 s | 0.957 s | 0.796 | 1.067 |
| prompt / cached / uncached tokens | 10 | 29,130 / 28,224 / 906 | 29,270 / 28,224 / 1,046 | | |
| requests per turn | 10 | 2 | 2 | 2 | 2 |
| recall total ms | 10 | 22.9 | — | 12.2 | 34.9 (deadline 400, over: none) |
| **Tier B floor-classify calls** | 10 | **0** | **0** | **0** | **0** |

* **Gate traces**: `presence:daemon-stale rest:awake floor:solo` on **10 of 10**
  (two of them also `admission:queued`). No `floor:shadow:*`, no classifier.
* **Underruns** (Pi side, `check1/measure.md`): 21 over the 10 joined turns,
  10,242 chunks ⇒ **0.205 per 100 chunks** (task 12 arm B: 0.224).
* **Tier B did not move**: `tier-b-vllm.log` gained **0 lines** across the whole
  arm (`check1/tier-a-window.txt`). That is the independent check on the ledger.
* **Tier A log**: 493 new lines, **0** `ERROR|Traceback|Exception|CRITICAL`, **0**
  `400 Bad Request`, 27 chat completions.
* **`brain.log`**: 219 new lines, **0** `ERROR|Traceback|CRITICAL`.
* **`/metrics` 1 Hz**, 416 samples: `running` max **2**, `waiting` max **1**,
  both 0 at the end. The 2 is two ambient robot turns landing inside the window
  (below).
* **GPU 1 Hz**, 427 samples: 34.97 W p50, 79.95 W max, 96 % util, 56 C p50, 70 C max.
* **Pi journal** pulled read-only (`check1/pi-journal.txt`); `pi_summary.py`
  found no `token=` to mask in this window and **0** unmasked secrets were
  written.

#### The arm that was rerun, and why

`bench/13/addendum/check1-perturbed/` is check 1's first attempt
(20:29:26–20:35:39Z) with `perturbation.txt` beside it. Three turns the arm did
not feed landed inside its window — the robot's own ambient turns on session
`reachy`, all `floor:solo` — `/metrics` read `running = 2`, and four of the ten
turns lost their Pi-side audio marks to the contention (`chunks 0`,
`buffered at end ~48 KB`), so `eos → first audio` had n=4 and three turns
released the hold on the 4 s `cap`. It is kept rather than discarded, exactly
as task 12 kept `runs/event-perturbed/`, because its own headline agrees:
**0 of 10** Tier B classify calls, `floor:solo` **10 of 10**, `tier-b-vllm.log`
**0 new lines**, `runs.ttft_ms` p50 **1,455 ms**, chain TTFT p50 2.156 s (n=7).

Its `runs.ttft_ms` p50 of 1,455 ms is worth keeping for one reason: task 13's
fourteen live robot turns gave **1,439 ms** on the same measure
(`bench/13/live/22-reachy-runs.txt`). The two agree to 16 ms, which is the
closest thing this pass has to a control.

---

## Check 2

The release-arm rerun, like-for-like with task 12 arm B (`event`): the same ten
inputs, the same flags, and **with** the fixture rows and the keepalive that
arm had, so the two-occupant room makes the floor gate call the classifier.

```
$ uv run python bench/11/partD/fixture_rows.py --store ~/.local/share/hexapod/hexapod.db
  wrote 18 row(s) as writer 'bench.11.partD.fixture'          # 20:37:57Z
$ bash bench/11/partF/fixture_keepalive.sh <log> 120 &        # pid 1112151
$ uv run python bench/10/mic_feed.py --drive-speak 0 --inputs bench/10/inputs.tsv \
      --out bench/13/addendum/check2 --label check2-like-for-like \
      --turn-timeout 420 --driven-grace 240
$ kill 1112151 1112152 1112153                                # 20:44:48Z, by PID
```

20:38:18–20:44:32Z. The keepalive ticked four times (20:38:05, 20:40:06,
20:42:06, 20:44:06 — `check2/fixture-keepalive.log`) and was stopped by PID; no
`fixture_keepalive` or `fixture_rows` process survived it (checked). The knob
is again confirmed three ways, with `hold_release_mode: "event"` on 10 of 10
`decode_pacing` rows.

**Fixture handling.** Because check 1 deleted nothing, nothing had to be
recreated for check 2 beyond the ordinary fixture write above, and nothing was
deleted after it. Stopping the keepalive returns the store to the state check 1
found it in: the same 18 rows by the same writer, ageing past the 90 s floor
window within 90 s and past the 360 s block window within 6 minutes. The
20:46:15Z confirmation turn above is that state being read as `floor:solo`
again, 87 s after the last keepalive tick. The final store snapshot is
`check1/03-store-state-after.txt`.

#### Per turn

| # | run | gate | Tier B classify ms | TTFT chain `send>delta` s | runs.ttft_ms | eos>final s | eos>first audio s | first clause>first audio s | runs.total_ms | requests | hold_s / release / mode | prompt | cached | uncached |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `re0a92c9e0e92` | `presence:present rest:awake floor:shadow:classifier:ambient` | 826.5 | 3.424 | 1487 | 0.393 | 4.926 | 0.803 | 3008 | 1 | 0.000 /  / event | 28761 | 26656 | 2105 |
| 2 | `r5584bb1f8a8b` | `presence:present rest:awake floor:shadow:classifier:ambient` | 830.2 | 3.553 | 1496 | 0.393 | 5.772 | 0.911 | 18515 | 2 | 0.800 / audio_sent / event | 28854 | 28224 | 630 |
| 3 | `rbaf17a6bfd80` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | 831.5 | 2.338 | 1502 | 0.393 | 4.648 | 0.913 | 11192 | 2 | 0.800 / audio_sent / event | 28859 | 28224 | 635 |
| 4 | `rab401df8fd61` | `presence:daemon-stale rest:awake floor:solo admission:queued` | none | - | 2602 | - | - | 3.387 | 13747 | 2 | 3.274 / audio_sent / event | 28718 | 28224 | 494 |
| 5 | `rc5a9b3481b19` | `presence:present rest:awake floor:shadow:classifier:ambient` | 827.6 | 3.104 | 1555 | 0.393 | 5.434 | 0.919 | 15932 | 2 | 0.808 / audio_sent / event | 28943 | 28224 | 719 |
| 6 | `rffd9db9bcf55` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | 826.9 | 3.624 | 1572 | 0.365 | 5.309 | 0.917 | 11307 | 2 | 0.800 / audio_sent / event | 28963 | 28224 | 739 |
| 7 | `r5c46def6d1d0` | `presence:daemon-stale rest:awake floor:solo` | none | 2.295 | 1584 | 0.393 | 4.726 | 0.919 | 24470 | 2 | 0.810 / audio_sent / event | 28989 | 28224 | 765 |
| 8 | `r91c518e893b9` | `presence:present rest:awake floor:shadow:classifier:ambient` | 831.1 | - | 1631 | - | - | 0.914 | 7078 | 2 | 0.809 / audio_sent / event | 29010 | 28224 | 786 |
| 9 | `rd3de965e1a8a` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | 836.3 | 2.511 | 1669 | 0.367 | 5.111 | 0.912 | 28413 | 2 | 0.806 / audio_sent / event | 29123 | 28224 | 899 |
| 10 | `r98152385ac44` | `presence:present rest:awake floor:shadow:classifier:ambient` | 828.6 | 2.560 | 1728 | 0.393 | 5.284 | 0.918 | 12151 | 2 | 0.807 / audio_sent / event | 29167 | 28224 | 943 |

#### The percentiles

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| **TTFT, chain `send > first delta`** | 8 | **2.560 s** | 3.624 s | 2.295 | 3.624 |
| `runs.ttft_ms` (post-gate) | 10 | **1,572 ms** | 1,728 ms | 1,487 | 2,602 |
| eos → final | 8 | 0.393 s | 0.393 s | 0.365 | 0.393 |
| eos → first TTS request | 9 | 4.199 s | 4.861 s | 1.655 | 4.861 |
| eos → first audio | 8 | 5.111 s | 5.772 s | 4.648 | 5.772 |
| first clause → first audio | 10 | 0.914 s | 0.919 s | 0.803 | 0.919 |
| `hold_s` | 10 | 0.806 s | 0.810 s | 0.000 | 0.810 |
| prompt / cached / uncached tokens | 10 | 28,943 / 28,224 / 739 | 29,123 / 28,224 / 943 | | |
| requests per turn | 10 | 2 | 2 | 1 | 2 |
| recall total ms | 10 | 27.4 | 33.5 | 14.7 | 33.5 (deadline 400, over: none) |
| **Tier B floor-classify calls** | 10 | **8 turns** | | 826.5 ms | 836.3 ms |

* **Gate traces**: `floor:shadow:classifier:ambient` on **8 of 10**
  (`presence:present` on 5, `presence:daemon-stale` on 3, tracking where in the
  120 s keepalive cycle the turn landed), and `floor:solo` on the two turns
  whose room row had aged past 90 s. That mix is the same one task 12 arm B
  had (6 classifier, 4 solo) and is the fixture's cycle, not a code difference.
* **The classifier call itself**, `model_gateway` rows with
  `tags.kind = "floor-classify"`, tier `b`, `deadline_s 1.0`, `priority 1`,
  `cached_tokens 0`: **8 calls**, 826.5–836.3 ms, prompt 279–301 tokens,
  completion 15 on all eight, `error: null` on all eight.
  `tier-b-vllm.log` gained 24 lines and **8** `POST /v1/chat/completions` — the
  independent count agrees exactly. For contrast, the store's whole history of
  this call holds 77 rows, of which **8 are `CancelledError` at 1001–1003 ms**:
  the `FLOOR_CLASSIFY_DEADLINE_S = 1.0` fail-open (`gates.py:205`) firing, which
  is what produced the `floor:shadow:margin:ambient` traces in the 13:00–17:00
  history rather than `floor:shadow:classifier:ambient`. None fired in this arm.
* **It is sequential, not overlapped.** `check2/classifier-timeline.txt`: on
  every turn that called it, the classify ledger row lands **2–8 ms** before the
  run's first `runs` row. So the 0.83 s is additive to the chain TTFT and
  absent from `runs.ttft_ms`, which is what the two columns show.
* **Underruns**: 23 over the 10 joined turns, 9,620 chunks ⇒ **0.239 per 100
  chunks** (task 12 arm B 0.224, check 1 0.205).
* **Tier A log**: 449 new lines, **0** `ERROR|Traceback|Exception|CRITICAL`,
  **0** `400 Bad Request`, 23 chat completions. `brain.log`: 203 new lines,
  **0** errors, **0** `floor: classifier overrode the margin`.
* **`/metrics` 1 Hz**, 393 samples: `running` max **1**, `waiting` max **0** —
  a clean arm, no foreign turn inside the window.
* **GPU 1 Hz**, 403 samples: 35.05 W p50, 80.46 W max, 96 % util, 57 C p50, 68 C max.
* **Pi journal** read-only, nothing to mask, **0** unmasked secrets written.

---

## The three arms side by side

`bench/13/addendum/COMPARE.md`, built by `compare.py` from each arm's own
`store-snapshot.sqlite`, so one piece of arithmetic covers all three. p50 / p90,
nearest rank.

| metric | task 12 arm B `event` | check 1 — as it will run | check 2 — like-for-like |
|---|---|---|---|
| **TTFT, chain `send > first delta`, s** | **1.204** / 5.381 (n=8) | **1.424** / 2.620 (n=8) | **2.560** / 3.624 (n=8) |
| `runs.ttft_ms` (post-gate), ms | 370 / 3,577 (n=10) | 770 / 1,915 (n=10) | 1,572 / 1,728 (n=10) |
| eos → final, s | 0.393 / 0.394 | 0.393 / 0.397 | 0.393 / 0.393 |
| **eos → first audio, s** | **3.378** / 6.441 (n=8) | **3.338** / 11.235 (n=8) | **5.111** / 5.772 (n=8) |
| first clause → first audio, s | 0.908 / 2.470 | 0.918 / 1.934 | 0.914 / 0.919 |
| `hold_s`, s | 0.795 / 0.802 | 0.806 / 0.957 | 0.806 / 0.810 |
| prompt tokens | 16,185 / 16,531 | 29,130 / 29,270 | 28,943 / 29,123 |
| cached tokens | 15,680 | 28,224 | 28,224 |
| uncached tokens | 505 / 851 | 906 / 1,046 | 739 / 943 |
| underruns per 100 chunks (10 joined) | 0.224 (27/12,070) | 0.205 (21/10,242) | 0.239 (23/9,620) |
| turns that called the Tier B classifier | 6 of 10 | **0 of 10** | 8 of 10 |
| the classifier call | 823.5–836.4 ms | — | 826.5–836.3 ms |

And the same TTFT split by whether the gate called the classifier, which is the
one comparison that controls for the arm:

| arm | classifier turns | solo turns | difference |
|---|---|---|---|
| task 12 arm B | n=6, chain TTFT p50 **1.790 s** | n=4, **1.074 s** | +0.716 s |
| check 2 | n=8, **3.104 s** | n=2, **2.295 s** | +0.809 s |
| check 1 | — | n=10, **1.424 s** | — |

Both within-arm differences sit on the measured 0.83 s call. **Across** arms
they do not: check 2's whole-arm p50 is 1.136 s above check 1's, and only
0.83 s of that is the classifier. The rest is Tier A's own variance at this
prompt size — `check2/classifier-timeline.txt` reports Tier A's own burst-1
`ttft_ms` p50 as **757 ms** in check 1 against **1,537 ms** in check 2 and
**1,438 ms** in the perturbed check 1, which had no classifier at all. So the
cross-arm gap is not attributed to the classifier beyond its own 0.83 s.

---

## The TTFT gate item after both

The item (`docs/results/13-console-and-golden-tests.md` D.4): **"TTFT at the
desk at or under 1.5 s"**. Two numbers, as asked:

| | TTFT p50 | p90 | against the 1.5 s bar |
|---|---|---|---|
| **the like-for-like rerun** (check 2 — task 12 arm B's procedure, fixture room of two, classifier on 8 of 10) | **2.560 s** | 3.624 s | **over, by 1.06 s** |
| **the as-it-will-run arm** (check 1 — no fixture write, no keepalive, `floor:solo` 10 of 10, no Tier B call) | **1.424 s** | 2.620 s | **p50 inside, by 76 ms; p90 over by 1.12 s** |

Read on `runs.ttft_ms` instead — the clock task 13 quoted for the live turns —
the same two arms are **1,572 ms** and **770 ms**, against the fourteen live
robot turns' 1,439 ms.

**The item still does not hold as stated, and this pass changes the reason it
does not.** Three things follow from the measurements above:

1. **The like-for-like rerun the gate named is done, and it lands over the bar
   at 2.560 s p50** — more than double task 12 arm B's 1.204 s on the identical
   procedure. The difference is not the release knob and not the classifier: it
   is the conversation history Part E put into the prompt, which took cached
   tokens from 15,680 to 28,224 and prompt tokens from ~16.2k to ~29.0k.
2. **On the path the robot will actually take, the classifier is not there at
   all.** `n_present = people + unknowns`, and a one-on-one conversation is
   `n_present = 1` → `floor:solo` → no Tier B call, with real perception exactly
   as without it (`gates.py:480-491`, `gates.py:803`, `gates.py:1362`). The
   0.83 s is paid only in a room of two or more where the utterance neither
   names Reachy nor continues a run. So the honest number for "TTFT at the desk"
   is check 1's **1.424 s p50** — inside the bar, but by 76 ms, with a p90 of
   2.620 s and four of the eight clean turns over 1.5 s.
3. **D.4's decomposition needs two corrections, and neither helps the item.**
   (a) Its table says the fourteen live robot turns' classifier "ran (voice
   path)". It did not: all fourteen read `floor:solo` (checked run by run
   against the live store). (b) Those fourteen were measured on `runs.ttft_ms`,
   which starts after `GateStack.decide` returns
   (`brain/src/brain/turn/engine.py:696-704`), while task 12 arm B's 1.204 s was
   the chain's `send → first delta`. The two were compared as if they were the
   same clock; they are not, and the classifier can only ever appear in the
   second. Arm B's own `runs.ttft_ms` p50 is **370 ms**, not 1.204 s.
4. **Of D.4's two named levers, the first is now measured to be worth nothing on
   this path** (the classifier is already skipped when Ryan is alone) and the
   second was spent by E.14. What is left is the history region itself: check 1
   and task 12 arm B differ by 13k cached tokens and 0.22 s of chain TTFT
   (1.424 vs 1.204) — but by 423 ms of Tier A's own burst-1 TTFT (757 vs 334 ms),
   which is the part that scales with the prompt.

**Still not called, and what is still missing.** Ryan was absent again, so the
item's own words — "at the desk" — are still measured by a harness feeding
recorded speech into the microphone socket, with the reply spoken once by the
Pi. The ten spoken turns with a person at the robot remain the only thing that
would settle it. What this pass removes from the list is the release-arm rerun:
that is now done, twice, on this HEAD.

---

## Deviations and failures

1. **No fixture row was deleted.** Check 1's instruction was conditional on the
   row making the room look occupied; it does not. Reasoned above with file:line
   and with the ~15-token, 7–14 ms cost of the alternative. Nothing in the live
   store was written by this pass except `bench/11/partD/fixture_rows.py`'s own
   18 rows during check 2 (its normal, idempotent write) and the rows the brain
   wrote for itself while serving the 30 turns.
2. **Check 1 was run twice.** The first attempt took three ambient robot turns
   inside its window and lost four turns' Pi-side audio marks; it is kept whole
   in `check1-perturbed/` with `perturbation.txt`, and its TTFT agrees with the
   rerun's. Task 12's release pass handled its own perturbed arm the same way.
3. **`/metrics` read `running = 2` and `waiting = 1` during check 1's rerun**
   as well, from two ambient robot turns (`rb532629a1d8e`, `rc0026a82cc01`, both
   `floor:solo`). Check 2 was clean at `running = 1`. The robot's own microphone
   is live in an empty room and commits ambient utterances; every arm since task
   12 has had some of this, and the run ids are listed per arm in
   `ttft-and-tierb.md` so any turn can be checked against the window.
4. **`00-versions.txt` records one wrong probe.** Tier B was first curled on
   port 8001, which returned nothing; the engine is on **8004**. Both the empty
   result and the correct one are in the file — the failure is recorded, not
   overwritten.
5. **A stale background shell from an earlier session** (`pid 253653`, an
   `until ! pgrep -f bench/10/mic_feed.py` wait loop left over from task 10's
   `c3-continuous` arm) was found running and was **not** killed: it is not this
   task's process, it touches no unit and no store. It is noted because it polls
   `pgrep` every 10 s and will appear in any process listing of this window.
6. **`first clause > first audio` on check 1 turn 6 is 1.562 s and turn 2 is
   3.139 s**, against 0.9 s on the rest; those are the two turns that queued
   behind an ambient robot turn. Check 2, which had none, is 0.803–0.919 s across
   all ten.
7. Not verified: anything requiring a spoken turn, a restart, or a code change.
   No unit was restarted, `make test` was not run, no code under `brain/` was
   touched, and nothing was committed or pushed.
