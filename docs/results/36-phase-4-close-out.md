# Results 36: the Phase 4 close-out

`gx10-1`, 2026-09-13 evening onward. Brief:
`docs/tasks/36-phase-4-close-out.md`. Raw under `bench/36/gx10-1/`.

---

## Before anything else: the crops answered the drift, and it is a man's hand

Task 35 Part D's mint crops went live at 20:52:18Z. By 21:51 there were four,
and they settle a question three results files have carried as a mystery.

    ~/bench-archive/perception/mints/
      968b92  21:21:25Z  bearing  8.55°  score 0.648  yaw_ratio 0.304  identifying, label None
      b9cb88  21:22:03Z  bearing -0.59°  score 0.517  yaw_ratio 0.242  unknown_stable
      026385  21:22:10Z  bearing  2.43°  score 0.543  yaw_ratio 0.182  unknown_stable
      7e15a1  21:51:40Z  bearing -1.14°  score 0.590  yaw_ratio 0.352  known, label Ryan

**Three of them were opened and looked at. All three are Ryan with his hand
over the side of his face, headphones on, in profile** — a man working with his
chin on his fist. Not art on a wall, not a reflection, not a detector habit.

**That is the `face_id` drift, and it was never a clustering bug.** A
hand-occluded face embeds nowhere near his bank: `anon:968b92`'s five
prototypes score **0.267 to 0.330** best-single-cosine against his canonical
twelve, against `ANON_THETA` **0.48**. The ledger does exactly what it is told —
mints a new pid — and does it again a minute later. Four re-mints in the hour
the crops have been live. Every "his `face_id` drifted while he sat continuously
in frame" line in results 33, 34 and 35 is this.

Part D was built to make the next phantom a picture someone could look at. It
answered a different question on its first night, and answered it in one look.

### And it exposes a live defect that Part G does not cover

Eight minutes after task 35 Part G landed:

    21:21:43.200Z  wake  kind "unknown:968b92:dwell"  pid 968b92  dwell_s 20.006

G.2 withholds the unknown dwell wake when the pid is bound to a **labelled**
person. A re-mint under occlusion is **not labelled** — `status: identifying`,
`label: None` — so the gate correctly did not fire and the wake went out. It was
silent only because the brain's cursor was still parked at that minute. **It is
not silent now.** The next time he rests his chin on his hand for twenty
seconds, the robot greets him and then asks him who he is: the exact complaint
he made on the morning of the 13th, arriving by a different road.

Recorded, not fixed here. The fix is upstream of every threshold — **a face the
detector can see is occluded should not mint, should not bank, and should not
wake** — and nothing in the row measures occlusion today (`score`, `yaw_ratio`,
`quality` and the landmark spread are what exist). That is a brief item.

---

## Part F: the match threshold, measured

The brief asks for the distribution "from the rows since the repair (every
identity resolution carries its best cosine, or is made to)". **No resolution
row carries it** — `SELECT DISTINCT key FROM ledger, json_each(ledger.json)
WHERE source='perception'` has no cosine-shaped key — so that reading would need
a code change and then days of waiting. **It is not necessary: the vectors are
still in the table**, 44 live and the 68 the repair deleted inside its own
archive, and the cosine is a function of them. The whole distribution was
recoverable in an evening, from the same numbers the rules compare.

Measured at 2026-09-13T21:57:46Z against a frozen copy —
`~/bench-archive/36/hexapod-36f-20260913T2157Z.db`, sha256
`e96479acab0c1a4d017ce8e8ac5751e4045fe2fdc34118139c19bb29c94093fd`, 58,474,496
bytes — because the live table is moving: he was re-minting while the first run
was going, and two runs twenty minutes apart disagreed. Script
`bench/36/gx10-1/cosine_distribution.py`, report `36f-cosine-distribution.json`.

### F.1 Three thresholds live on this quantity and two of them are not the same quantity

| constant | value | what it is measured on |
|---|---|---|
| `gallery.MATCH_THRESHOLD` | 0.4 | `Match.score`, the **top-3 mean** cosine of a face against a bank (`gallery.py:68,154`) |
| `persons.ANON_THETA` | 0.48 | the **best single** cosine; under it a face re-mints as a new pid |
| the absorb bar | 0.6 | the **best single** cosine; over it a prototype joins a bank |

Task 35 C.4's "0.499 and 0.468" were best-single cosines, not gallery scores.
**Comparing the 0.4 with the other two is how a number gets tuned against the
wrong distribution**, and it is the first thing to say because the brief, the
rules file and three results files all name them in one breath.

### F.2 The distribution

Best single cosine against Ryan's canonical twelve. Three prototypes scoring
`>= 0.99999` were excluded and counted: they are the repair's own absorbed
copies — the same vector in two banks — and would have put a spike at the top of
the re-mint population that is not a re-mint at all.

| population | n | min | p50 | p95 | max |
|---|---|---|---|---|---|
| **within his own bank**, leave-one-out | 12 | **0.4215** | 0.6898 | 0.8574 | 0.8574 |
| **his re-mints**, the pids the repair merged | 34 | 0.0721 | 0.4230 | 0.7829 | 0.7953 |
| **the deleted phantoms** | 68 | 0.0189 | 0.1528 | 0.5242 | 0.5381 |

**His own bank's internal spread reaches down to 0.4215** — below `ANON_THETA`
0.48. Two genuine views of the same man already score under the bar that decides
whether he is a new person.

### F.3 No bar separates the populations, and that is the answer

| bar | his re-mints refused | phantoms matched to him |
|---|---|---|
| 0.40 | 16 / 34 | **15 / 68** |
| 0.45 | 18 / 34 | 7 / 68 |
| **0.48** (today) | 22 / 34 | 6 / 68 |
| 0.50 | 22 / 34 | 6 / 68 |
| 0.55 | 26 / 34 | 0 / 68 |
| 0.60 | 28 / 34 | 0 / 68 |

Every bar is wrong in one direction or the other. Lower it to stop the drift and
phantoms match him; raise it to keep phantoms out and more of his own face
becomes a stranger. **The distribution does not support a tuning**, which is what
the brief asked it to establish, and it is a stronger answer than a number.

### F.4 The re-mint population is bimodal, and only one mode is a threshold problem

| pid | n | min | p50 | max | what the crop or the row says |
|---|---|---|---|---|---|
| `anon:7e02e9` | 9 | 0.539 | 0.693 | 0.795 | his face, plainly — 3 of its 12 absorbed at 0.6 |
| `anon:bc079e` | 10 | 0.311 | 0.448 | 0.512 | borderline |
| `anon:d7c99f` | 4 | 0.376 | 0.442 | 0.537 | borderline |
| `anon:968b92` | 5 | 0.267 | 0.277 | 0.330 | **the hand over his face** |
| `anon:f1d0c1` | 6 | 0.072 | 0.088 | 0.165 | not his face at all — see F.5 |

`7e02e9` is a threshold question: his face, scoring 0.54–0.80, and the absorb bar
at 0.6 took three of nine. `968b92` is not: the embedder is looking at a hand,
and **no bar rescues a vector that is not of the thing it is supposed to be of.**
Half the drift is upstream of every number in F.1.

### F.5 A correction on my own work, from these numbers

On the night of the 13th I widened the repair's notion of "resolved" to **any
perception row carrying a pid and a labelled identity**, and reported that it
saved six prototypes of Ryan's in `anon:f1d0c1` from deletion. **The cosines say
`f1d0c1` is not his face**: 0.072 to 0.165 against his bank. Its only two rows
are a `person.enter` keyed `anon:f1d0c1` at 04:28:28Z and a `person.leave` keyed
`id:Ryan` **sixteen hours later** at 20:29:59Z — and the pid on a leave row is
the *entity's current* pid, not evidence about whose face the bank holds.

So the widening kept a bank the narrow rule would have cleared. **No harm was
done** — nothing of it was absorbed (every prototype is far below the 0.6 bar),
Ryan's twelve are untouched, and keeping is the conservative direction — but the
justification was wrong in substance. **"Carries a pid and a labelled identity"
is not the same claim as "this bank is that person's face."** Only the vectors
say that, and I did not look at them until now.

---

## Part E: the instrument's quiet gate, through the run

### E.1 It was not checked at the start either

The brief and results 33 A.3.6 both say the gate is checked at a run's start and
not during it. **Part E found there was no gate in the instrument at all** — not
at the start, not anywhere. The 60 s quiet gate lived in the *wrapper* around
`speak_trace.py`, so it did not travel with the instrument and **did not run for
the nine runs of 2026-09-13**. Confirmed by reading `one_run`, `main` and
`build_parser` end to end.

### E.2 The rule

> **A run is contaminated when the interval of any turn it did not itself start
> intersects the run's window, as closed intervals.**

Four decisions inside that sentence, each with its reason:

* **A turn is one `run_id`, not one row.** Run 8's contamination is three rows
  (`PENDING`/`STREAMING`/`FINAL`) and **one turn**. The count a results table
  quotes is the turn count; the row count is evidence beside it.
* **Its interval** is `[min(ts), max(ts)]` over its rows, with the start also
  derived as `terminal_ts − total_ms`. The two agree to within
  **−18.0 ms to +31.0 ms over 2,499 turns**. A turn with no terminal row is
  still decoding and runs to now (`SELECT COUNT(DISTINCT run_id) FROM runs WHERE
  run_id NOT IN (SELECT run_id FROM runs WHERE state IN ('FINAL','ABORTED',
  'ERROR','SILENT'))` → **0** today).
* **Intersection, not `ts BETWEEN`** — and this is the part that matters. The
  hand query in A.3.6 counted *rows inside the window*: it catches a turn that
  begins inside and one that ends inside, and is **blind to the worst case**, a
  turn admitted before the run and finished after it, which has no row in the
  window at all and reads clean while Tier A was busy for every second of the
  measurement. Not hypothetical: `SELECT run_id, session_id, state, ts, total_ms
  FROM runs ORDER BY total_ms DESC LIMIT 1` → `rdd727ec05094`, `reachy`,
  `ABORTED`, **753,606 ms** — thirty times a bench window.
* **Whose turns: everyone's except the run's own.** Tier A and the TTS are
  shared by every turn whatever session it is on, so a whitelist of `reachy`
  would pass silently for a turn on the console's session or a harness that does
  not exist yet. "Ours" is exactly the driver's own voice session, the busy
  probe's turn **when this run started one** (in a `-busy` cell the probe is the
  effect under study; in an `-idle` cell a stray `busy-probe` turn **is**
  contamination), and the traced turn itself under `--via run`, **by `run_id`
  only, never by session**, so a second `reachy` turn inside a run-borne trace
  is still caught.

### E.3 Seen to fail, six ways, and the two that matter are a pair

| mutant | the wrong rule | result |
|---|---|---|
| A | a row's `ts` inside the window — **the rule this replaces** | 5 failed, incl. the spanning-turn case |
| B | no exemption at all | 3 failed |
| C | a whitelist of `reachy` | 3 failed |
| **D** | `live_turns` returns `[]` — the passes-for-ever failure | **19 failed**, incl. run 8's flag |
| **E** | the intersection filter removed — everything contaminated | **12 failed**, incl. all eight clean runs |
| F | `cells.py` stops excluding | 1 failed |

**D and E are the pair**: D shows run 8's flag can fail, E shows the eight clean
verdicts can fail. Neither direction is a check passing over an empty list. 36
tests, `uv run pytest bench/19/partB/test_quiet_gate.py` → **36 passed in
0.26 s**, verified here after `pgrep -a pytest` came back empty.

### E.4 The nine, judged by rule

    1 contaminated, 32 clean, 0 not judged, of 33 run files

Run 8 names the turn that did it: `r4e0bc08f7c53` on `reachy`,
21:40:24.827Z–21:40:25.945Z, **1.118 s inside the window**. `cells.py` now
prints `Runs excluded by rule: 1 of 9`, a **runs used / excluded / unjudged**
triple per cell, and a section listing each excluded run with the RTF it would
have contributed and the query that condemned it — because **a cell whose median
silently dropped two runs is its own kind of lie**. Over the eight kept:
`remote-idle` first chunk p50 **582 ms (569–594)**, RTF **1.236**. A.3.6's figure,
now reached by rule instead of by hand.

**The nine `run.json` files were not rewritten.** Marking a raw run record after
the fact is the reconstruction-as-record hazard; `--in-place` exists and is one
flag away if the record should carry it, and that is a decision, not a tidy-up.

### E.5 Refuse, retry, or read something cheaper

* **Refuse when busy at the start: yes, default on.** Gate and through-run check
  call the same function, so they cannot drift apart. It refuses before anything
  is connected, submitted or written.
* **Retry automatically: no.** A retry inside the instrument turns one bench run
  into an unbounded number of turns while a person is in the room; replacing run
  8 with a second attempt numbered 8 makes the raw directory a reconstruction;
  and the wrapper that owns pacing already asks for N clean runs. **The
  instrument marks, the harness decides**, and a discarded run that still exists
  on disk is evidence.
* **Something cheaper than the store: no, and the store is the point.**
  `/health` is a snapshot with no per-turn window, so it can only answer "busy
  now" — the question that already missed run 8. Being durable is what let the
  nine be re-judged today without re-running anything.

### E.6 Two things this corrects in results 33, and one hazard left standing

The A.3.6 section is corrected in place: its series end was the harness's own
finish, **1.456 s after the last run ended at 21:44:05.940Z**; and the
contaminating turn's interval is **1.118 s**, not the 21:40:21–29 ledger span I
first quoted, which is the surrounding ledger activity plus the Pi's playback.

**`runs/remote-idle/` holds fifteen runs across two evenings and two software
states** — six from 2026-09-07 before the gist existed and nine from 2026-09-13 —
so a default `cells.py` prints one row whose median is a mix, for exactly the
reason run 8 was. Flagged by the part that found it and taken up as **Part E.2**:
a run-level provenance key (the brain and perception commits, the engine's model
and revision, the gist on or off, the instrument's own version), with `cells.py`
grouping by it and refusing to print one row across two states without saying so.

*One line, because the rule stands and reporting it is what makes it cost
nothing:* two intermediate mutant batches were run while another session's pytest
was live, against the rule; the recorded run above honoured it, with `pgrep -a
pytest` verified empty.
