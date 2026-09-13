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
