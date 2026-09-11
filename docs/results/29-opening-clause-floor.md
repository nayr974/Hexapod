# Task 29 results: the opening clause's floor, where the opening is actually cut

Brief: `docs/tasks/29-opening-clause-floor.md`.

**State at the time of writing, 2026-09-11T18:38Z.** The floor lives in the turn
engine (`BRAIN_FIRST_CLAUSE_MIN_S`, default 0.0) and, since `578d1f9`, reaches the
gateway's session cutter through one resolver, so **one knob sets both cutters**.
`BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS` (fd29951) remains the floor for drive-mode
sockets and every mode that is not `first_clause_hold`. The brain runs under its
unit with `BRAIN_FIRST_CLAUSE_MIN_S=2.0` and the session knob unset.

---

## Part A — correcting item 4 of the brief

**The brief's item 4 was wrong, and this document carried it before the live step
disproved it.** It said the session knob is "the floor for sockets that cut their
own opening (drive-mode sockets, and any mode other than `first_clause_hold`)".

**The session cutter also re-cuts the `first_clause_hold` opening.** Measured, run
`rbca4b25d2703`: the engine cut a **51-character** head under the floor, and the
gateway's session `ClauseCutter` re-cut it to `"Ryan."` — 5 characters, 960 ms of
audio, and a **+351.1 ms dry gap** before clause 1, with the engine floor live.

So the two knobs were not alternatives for different paths. **On the driven path
both were required**, and setting only one left the underrun in place.

**That also retires this project's reading of the morning's `elicit-min20` arm.**
Its 7-character openers — *with the session knob at 20* — were recorded as "the knob
never reached the cut". It had reached it. The engine had already handed it a short
head. **Each cutter was being defeated by the other's absence**, and the failure did
not present as a broken knob; it presented as a plausible wrong diagnosis, which is
worse. That is why the fix is one knob rather than a documented pair.

## The audio a clause buys is affine, and the "varying exchange rate" was not varying

Fitted over **833 clauses** from 2026-09-11's `tts_trace` rows (characters are
post-`parse_tags`, audio from `bytes / (24000 × 2) × 1000`):

| population | n | a (ms) | b (ms/char) | residual p5 | sd | chars |
|---|---:|---:|---:|---:|---:|---|
| **clause 0 only** | 158 | **843.6** | 57.073 | −886.0 | 588.3 | 5–82 |
| clauses 1+ only | 675 | 665.6 | 60.478 | −930.0 | 887.5 | 1–196 |
| all clauses | 833 | 697.8 | 60.146 | −913.9 | 840.0 | 1–196 |

**`audio_ms = a + b × stripped_chars` explains every per-character figure recorded
in results 28 as evidence of a varying rate:**

| chars | predicted | implied ms/char | results 28 recorded |
|---:|---:|---:|---|
| 5 | 999 ms | 199.7 | **192** (turn 2's `"Ryan."`, 960 ms) |
| 7 | 1,119 ms | 159.8 | **217** (the probe, 1,520 ms) |
| 63 | 4,487 ms | 71.2 | **~77** (substantial clauses) |

The rate is constant at ~60 ms/char. What varies is how much of a short clause is
the **fixed 698 ms** of lead-in and trailing pause. A "2.8× spread in the exchange
rate" is `a + b·n` read as if it were `b·n`, and both boxes recorded it as a
property of the engine.

It also retires this document's own arithmetic: sizing 20 characters at "the worst
observed rate, 77 ms/char" gave 1,540 ms, and the affine model gives **1,901 ms**.
The estimate was close by luck — it used the long-clause rate for a short clause,
where the fixed term dominates.

**Clause 0 is a different population**, which gx10-2 detected from six elicited
openers running +1,474 ms against the all-clause fit. Six points could establish the
direction and not the magnitude; **158 settle it**: clause 0's intercept is
**843.6 ms against 665.6** for everything after it, 178 ms more fixed cost per
opening. Its effect on the floor is **one character** — 36 from the clause-0 fit
against 37 from the all-clause fit — so **37 stands and is conservative under
both.**

**The scatter matters more than the coefficients.** Residual sd is **840 ms against
predictions of 1,600–2,983 ms — 34 %**. The fit describes the trend well and
predicts any single clause poorly, which is why the floor is derived from the **p5
lower bound** rather than the mean and cannot under-buy. Two tidy coefficients hide
that, and the coefficients are what the next reader sees first.

## Why the acceptance is the margin and not the audio

An earlier acceptance — "clause 0's audio ≥ 2,000 ms" — **cannot fail**, checked
against six known-good and known-bad runs before being adopted:

| arm | run | chars | audio | ≥ 2,000 ms | slack |
|---|---|---:|---:|---|---:|
| both floors, passed | `r1cb8acfea4b1` | 33 | 4,000 ms | PASS | −748.4 |
| both floors, passed | `rdb7681b7175f` | 36 | 3,840 ms | PASS | −759.0 |
| both floors, passed | `rbc41ab1c60c3` | 38 | 4,960 ms | PASS | −1,059.3 |
| engine only, **failed** | `r29ae8a0e0a45` | 33 | 3,680 ms | PASS | −711.2 |
| engine only, **failed** | `r9823dacd9764` | **15** | 3,120 ms | **PASS** | −546.7 |
| engine only, **failed** | `r41a92effbd46` | 30 | 4,560 ms | PASS | −1,260.6 |
| the defect | `rbca4b25d2703` | 5 | 960 ms | fail | **+351.1 DRY** |

2,000 ms is the floor's **design target**, and the mechanism over-delivers against
it by about 2×, so a bar set at the target passes the arm that failed. Run 2 is the
15-character opener with the tag bug live and clears it by 56 %.

**Two defects, two checks:**
* **runway** — `slack ≤ 0`, the margin between clause 0's audio and clause 1's first
  byte. It has a natural zero, it is the quantity the floor exists to protect, and
  in the table above the defect is the only positive number.
* **tags** — the **stripped** count at or above the floor, with the **raw** count
  beside it in the same `decode_pacing` row. No audio-based criterion can see this:
  a tag-padded opener still buys plenty of audio when the words around it are real,
  which run 2 demonstrates at 15 spoken characters and 3,120 ms.
