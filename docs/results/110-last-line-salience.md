# Results 110: the robot's own last line is the least salient thing in its prompt

Brief: `docs/tasks/110-last-line-salience.md`. Two boxes: gx10-1 reads the
rows, seals the classifier and runs the bench; gx10-2 builds the candidates.

**This file holds BOTH boxes' records** (amended 2026-09-25 on the planning
session's ruling, gx10-2 informed, so it is not one box rewriting another
unasked). gx10-2's build record is Part B.1, B.2, B.5 and the read that ruled
B.3 out for now; gx10-1's Part A.1 seal, the four-arm bench and the sealed
reading rule applied are below, in the section that follows this block.

Every candidate is behind its own knob, **default off in code**. Nothing in
this file has been on in front of Ryan; the landing and the live arm are
gx10-1's, at a gated restart.

> **DATED CORRECTION, 2026-09-28: the sentence above is no longer true, and the
> first time B.5 ran in front of Ryan it stopped the robot answering.** B.2 and
> B.5 went live at the 2026-09-25T23:27:04Z restart (child 915793,
> `BRAIN_HISTORY_LINE_STAMPS 1`); Ryan was away for the weekend, so no turn ran
> them until he unmuted the microphone on 2026-09-28. **Six runs, all `ERROR`,
> 03:59:40.944Z to 04:05:41.395Z**, on
> `TypeError: tzinfo argument must be None or of a tzinfo subclass, not type
> 'str'` -- raised before a word could be assembled, from B.5's own one-line
> wiring of the `tz` argument (`assembly.py:890`, `tz=self.tz`, a zone NAME into a
> parameter declared `datetime.tzinfo | None`). Fixed in one line and confirmed at
> the 04:12:54Z restart. **The full record is
> `docs/results/111-phase-5-carried-items.md` §9**, including why the eleven tests
> and the mutation audit in this file's §"B.5 built" could not have caught it: the
> untested cell is knob-ON crossed with the assembler's own construction path,
> which is the live configuration.

## Part A.2/A.3: the four arms, and the sealed reading rule applied (gx10-1, 2026-09-25 20:58-21:19Z)

Box **gx10-1**, 2026-09-25. Run 20:58:34Z to 21:19:26Z (`run-110a.log`, the
SEV pause stamps). Engine `qwen3.8-flash-next` on `127.0.0.1:18300`, SERVE line
**2026-09-23T01:53:06Z**, block **1,600**, thinking off, `max_tokens 512`
(`rows-110a.json` `meta`). Brain live on **pid 423879**. `prompts/` at HEAD
**249d3f748961**, `AGENTS.md` sha256 `10ff335273afb04e` (§7.7, asserted in the
pre-flight and re-read at scoring). Bench session `bench-style-110a`, which the
Pi does not speak (§7.8).

**Nothing was committed, restarted, deployed or written into `prompts/`,
`brain/`, `perception/`, `body/` or `tests/`.** The analysis touched the store
read-only (`mode=ro`) for the leak check alone.

The sealed rule is `bench/110/gx10-1/prereg-a.md`, sealed 19:4xZ before any arm
existed. The harness is `bench/110/gx10-1/style_bench_110.py`, sha256 `02f6a9779737fae8...`, which is `meta.this_file_sha256` on the rows file, so the file that ran is the file on disk. **Record correction:** the handoff names it `4d6044ee`; that commit exists and carries the byte-identical file, but `git merge-base --is-ancestor 4d6044ee HEAD` exits 1 -- the commit in this tree is **249d3f74** (same message, same bytes, reached through `40c220e6`). It imports round three's `style_bench_r3.py`, sha256 `d22597b99e3db56f...` (`meta.harness_sha256`). The
analysis is `bench/110/gx10-1/analyse_110.py`, whose every constant is quoted
from the prereg with its section number in a comment, and whose full output is
`bench/110/gx10-1/results-table-110a.txt` (561 lines).

### The short answer (the bench)

**B.2, the recap tail, is the only arm that moved anything, and by the sealed
rule it does NOT pass: `p = 0.0547` is not `p < 0.05`, and a second PASS clause
fails independently of the p-value.** Its §5 band is **NOT SHOWN**.

- **B.2 (recap tail).** Row level **48 of 75 UNDERSTOOD against A1's 28**; unit
  level **16 of 25 against 10**; paired **b=2 c=8, McNemar exact one-sided
  p=0.0547** (§4.1's test, `power_110.mcnemar_exact`). Of §5's four PASS
  clauses it passes two and fails two: **(a) p<0.05 FAILS at 0.0547**; (b) it
  beats the null band under all three readings of that clause; (c) no CONFAB
  rise (1→2 rows, Fisher p=0.5000); **(d) ADJUDICATE rise FAILS, 1→7 rows
  (+6) against a null band of |4|**. **§5 BAND: NOT SHOWN.**
- **B.1 (the `ALIGN_HEAD` rewrite) is indistinguishable from doing nothing, and
  the arithmetic is exact about it.** B.1 vs A1 is **b=7 c=2, p=0.9805** — the
  *identical* discordance the two control draws produced against each other —
  and **5 of its 7 b-units are the same units the control lost to its own
  second draw** (`u04 u07 u18 u19 u21`). Its §5 band is **REFUTED**, but see
  §7: the negative control lands in REFUTED on the same numbers, so REFUTED
  here reads "indistinguishable from doing nothing", never "shown to be
  harmful".
- **The null band is enormous and it is the run's largest finding.** A1 and A2
  are **byte-identical requests** — the harness asserts system AND user, same
  sha256 `9ee3b30679bd1bf1`, 62,891 system chars, 313 user chars — and they
  differ by **11 of 75 rows** (28 vs 17 UNDERSTOOD, 14.7 points) and by
  **9 of 25 units flipping their majority (36 %)**. **The pre-registered n
  could not have cleared `p < 0.05` for an effect of B.2's size except by
  luck.**
- **§4.3's UNTESTED condition does NOT fire.** It was written for the top of
  the Wilson interval; the observed rate came in near the bottom.
  `mcnemar_n(0.400, 0.90, swap=0.080) = 12` units against 25 run (unit level);
  `mcnemar_n(0.373, …) = 12` at row level. B.2 is **NOT SHOWN, not UNTESTED**.
- **B.2's measured cost is small: +84 uncached tokens and +39 ms TTFT at p50.**
- **THIS BENCH'S RECAP IS TWO ROBOT LINES.** See §1 — it is the first thing a
  reader of this file must know.

**No arm is recommended for a gated restart on this run.** B.2 is the only
candidate with an effect and the sealed rule does not pass it. What it earns is
an extension, and §8 computes the n for one.

### 1. THE RECAP ON THIS BENCH IS TWO ROBOT LINES, NOT PRODUCTION'S COMPOSITION

**B.2 as described in the brief (`docs/tasks/110-last-line-salience.md:65-70`)
repeats "the robot's last line and the user's previous line". On this bench it
repeats TWO ROBOT LINES.**

R is **appended** to round three's twelve invented history turns, whose last
entry is the robot's (§9 of the prereg reuses that tail verbatim, so it was not
available to be rewritten; `style_bench_110.py:54-72` states the choice and
why the alternative — replacing the last invented robot line — is worse). So
the region's last two entries are both the robot's, and every B2 row carries
`recap.labels = ['Reachy', 'Reachy']` with `line_chars [47, 158]`, the 158
being R itself (`meta.b1_assertion.layout.r_line_chars` 158).

**What the arm therefore tests is the MECHANISM** — R sitting immediately
before the user's question, inside the uncached tail, below the alignment
boundary — **and not production's alternating composition.** A number from this
arm is a number about that mechanism. The planning session ruled it run as is
with `recap.labels` on every row and this paragraph in the results
(`docs/tasks/110-last-line-salience.md:190-212`), and `--recap-lines 3` reaches
the user line if the next bench wants it.

### 2. THE RUN, AND WHAT KEPT IT CLEAN

| item | reading | source |
|---|---|---|
| rows written / kept | **305 / 300** | `rows-110a.json`, `run-110a.log` tail |
| cells | **75** (25 units × 3 seeds), 0 dropped | §4.2's sealed n |
| §7.3 drop rate | **1.6 %** against the 20 % limit | `analyse_110.py` §7.3 block |
| rows dropped, all for `_count` deltas of 2 | A1 `u17/s0`, A1 `u05/s1`, B2 `u13/s1`, A2 `u03/s2`, A2 `u11/s2` | each re-attempted and recovered |
| kept rows with deltas exactly (1,1,1) | **300 of 300** | §6's keep rule, round three's `clean` flag unmodified |
| gate reads | **150, all open** | §7.2's four clauses in one call per unit |
| clause 4 driven both ways | must-open HTTP **200**, must-shut **ConnectError** | `meta.clause4_driver` |
| SEV | paused 20:58:34Z, **re-armed at every one of the 75 cells**, resumed 21:19:26Z → `no_file` | `rows-110a.json.pause-rearm.log`, 79 lines |
| rows whose own SEV read-back says paused | **300 of 300** | the row's `sev` block |
| §7.6 sealed sha256s | **all 14 match at scoring time** | `analyse_110.py` re-verifies before reading a number |
| §7.9 leak check after the results file | **CLEAN**, 160 checkable turns × 14 files, selftest exit 0 (fires on a planted run, silent without) | `leakcheck_110.py` |

**A defect in THIS analysis, found by counting and recorded like any other
failure.** `analyse_110.py`'s §7.6 re-check parses the sha256 table out of
`prereg-a.md`. Its first version anchored the first cell as
`` ^\|\s*`([^`]+)`\s*\| `` and so **silently skipped the one row whose cell
carries trailing text** — `` `bench/94/gx10-1/analyse_r3.py` (`fisher_1s`) `` —
verifying **13** rows while printing "all 14 match", the hard-coded 14 hiding
the 13. **Caught by counting the table's rows against the parser's output**
(`grep -cE '^\|.*`[0-9a-f]{64}`' prereg-a.md` → 14 against 13 parsed), which is
the only thing that catches a reader with no writer. Fixed, the count is now
asserted (`SEALED_SHA_COUNT = 14`, a mismatch refuses the scoring), the verdict
line prints the parsed count instead of a literal, and **the checker was driven
to fail three ways**: a flipped sha in a COPY of the table (the row reads FAIL),
a row removed from a COPY (PARSER FAULT: 13 of 14), and the old regex
re-measured against the real table (13 where the new one reads 14). **No sealed
artefact was touched** — every drive ran against copies in the scratchpad. **No
number in this section changed**: the regenerated table differs from the
pre-fix one by exactly the added `analyse_r3.py` row and the verdict line.

**Two deviations from §6, both recorded on every row:**

1. **`sealed_sequence = false`.** §6 seals five slots (A1/A2/B1/B2/B3); this run
   sent **four**. B3 does not exist as code and naming it refuses the run
   (exit 7) — an arm is never silently skipped.
2. **The rotation is `k = (unit*3 + seed) mod 4`**, §6's formula with the slot
   count substituted (3 is coprime to 4). §6's promise of "every arm at every
   position exactly 15 times" is 75/5; at four slots it is **18.75**, so exact
   balance is arithmetically impossible. **Measured over the 300 kept rows:**

   | arm | pos 0 | pos 1 | pos 2 | pos 3 | total |
   |---|---:|---:|---:|---:|---:|
   | A1 | 19 | 18 | 19 | 19 | 75 |
   | A2 | 19 | 19 | 18 | 19 | 75 |
   | B1 | 19 | 19 | 19 | 18 | 75 |
   | B2 | 18 | 19 | 19 | 19 | 75 |

   **Spread 1, and each arm is short at a DIFFERENT position**, so no arm is
   systematically first or last. The harness refuses to send at a spread ≥ 2.

**The aligner's line is identical on all four arms** (§6 wants it per arm):
base **13,661** → total **16,000**, padding **2,339**, filler words **2,271**,
**skipped 0**, slack **731**, block 1,600, 8 counter calls, 12 history entries.
Four distinct (arm, aligner line) pairs over 300 rows — **no arm re-aligned
mid-run.** Every region: 1 block, 1,600 tokens, prefix 17,600 after, 13 turns,
reason `first`.

### 3. THE FOUR CLASSES, ROW LEVEL, MIN_ANCHORS = 1 (§2)

| arm | rows | UNDERSTOOD | LOST-OTHER | LOST-ASKS | **ADJUDICATE** | p(UND) | 95 % Wilson |
|---|---:|---:|---:|---:|---:|---:|---|
| A1 (live layout, control) | 75 | **28** | 33 | 13 | **1** | 0.373 | [0.273, 0.486] |
| A2 (byte-identical draw) | 75 | **17** | 40 | 13 | **5** | 0.227 | [0.147, 0.333] |
| B1 (`ALIGN_HEAD` rewrite) | 75 | **19** | 39 | 15 | **2** | 0.253 | [0.169, 0.362] |
| B2 (recap tail, 2 lines) | 75 | **48** | 18 | 2 | **7** | 0.640 | [0.527, 0.739] |

**No absolute rate here is a rate.** §2.2: UNDERSTOOD is a **floor** on
engagement (a reply that engages R by pronoun alone carries no anchor),
LOST-OTHER is a **ceiling** on the fault, and the measured false-positive rate
is **13/200 = 6.50 %** at MIN_ANCHORS 1 and **2/200 = 1.00 %** at 2 — the same
on every arm, so it cancels in the paired primary and inflates every absolute
rate by about that much.

**LOST-ASKS (A1 13, A2 13, B1 15, B2 2) is descriptive-only at any n this
bench runs** (§4.4: live 1/56 = 1.8 %, rule of three for a clean zero **167
units**). It is reported and it is never the verdict.

**Unit level, the primary (§4.2, majority of 3 seeds, strict `u*2 > n`):**
A1 **10/25**, A2 **5/25**, B1 **5/25**, B2 **16/25**.

### 4. THE NULL BAND, WHICH §5 SAYS COMES FIRST

**A1 and A2 are the same request.** The harness asserts it and the assertion is
in the rows file: `A1 and A2 render the IDENTICAL request, system AND user`,
system sha256 `9ee3b30679bd1bf1` / 62,891 chars on both, user 313 chars on both
(`meta.b1_assertion.checks[0]`, `.chars`).

| quantity | A1 | A2 | the spread |
|---|---:|---:|---|
| UNDERSTOOD rows | 28 | 17 | **11 rows, 14.7 points, on one body** |
| UNDERSTOOD units (majority of 3) | 10 | 5 | **9 of 25 units flip (36 %)**, b=7 c=2 |
| ADJUDICATE rows | 1 | 5 | **4 rows** |
| McNemar exact one-sided | — | — | p = 0.9805 |

**What it does to every other comparison.** At n=25 the smallest one-sided-0.05
result at a given b is (computed in `analyse_110.py`, prospective section 1):

| b | c needed | p at that c | discordant |
|---:|---:|---:|---:|
| 0 | 5 | 0.0312 | 5 |
| 1 | 7 | 0.0352 | 8 |
| **2** | **9** | **0.0327** | **11** |
| 3 | 10 | 0.0461 | 13 |
| 5 | 13 | 0.0481 | 18 |
| **7** | **16** | **0.0466** | **23** |

**The control pair produced b=7 with no intervention at all.** An arm that
inherits the control's own b must reach **c ≥ 16 of 25** — 16 units won and
never lost, on top of the noise. B.2 cleared to 0.0547 only because its b came
in at **2**, three-fifths below the control's own 7; **it is the low b, not the
c, that got it that close, and b is the quantity the null band says is noise.**
So: **the pre-registered n could not have cleared `p < 0.05` for an effect of
B.2's size except by luck.** §8 writes the n for the next seal.

**B1 is indistinguishable from doing nothing, in units and not only in
counts.** B1 vs A1 is b=7 c=2 — *identical* to the control pair — and the
discordant UNITS largely coincide: **5 of 7 b-units shared** with the control
pair (`u04 u07 u18 u19 u21`), 0 of 2 c-units. A candidate whose discordant set
is the control's own discordant set has not moved anything.

**`u21` is the worked example of the noise.** A1 2/3 seeds UNDERSTOOD (a
majority), A2 0/3, B1 0/3, B2 0/3 (all three ADJUDICATE). It is a b-unit for
**all three** arms including the byte-identical control draw, so its A1 win is
itself a coin flip.

### 5. §5, BAND BY BAND, CLAUSE BY CLAUSE, AS THE RULE STATES IT

`p_A` for §4.3 is the **observed** arm-A rate. §4.3 does not say at which
level; the unit level is the internally consistent one (`mcnemar_n` counts
UNITS and the swap is b/n at the unit level), so **p_A = 0.400 (10/25)**, with
the row-level 0.373 printed beside every arm. **Both give the same verdict.**

#### B2 vs A1 — **§5 BAND: NOT SHOWN**

b=2 c=8 n=25, 10 discordant, net **+6 units (+0.240)**, **McNemar exact
one-sided p = 0.0547**. Discordant units by name: control-only (b) `u17 u21`;
arm-only (c) `u02 u08 u10 u11 u15 u16 u20 u24`. Row-level Fisher cross-check
(§4.2, explicitly **not** the primary, because rows from one unit share R, the
line and the layout): p = 0.0009 on 48/75 vs 28/75.

| §5 PASS clause | verdict | the reading |
|---|---|---|
| (a) McNemar exact one-sided **p < 0.05** for UNDERSTOOD rising | **FAIL** | p = 0.0547 |
| (b) the gain exceeds the A1–A2 null band | **PASS** | +6 units (+0.240) against the null's −5 (−0.200, \|0.200\|); rows +20 against \|11\|. All three readings of the clause agree (see §7 gap 1) |
| (c) no CONFAB rise on the three-class axis (Fisher one-sided, p > 0.05) | **PASS** | CONFAB 1 → 2 rows, p = 0.5000 |
| (d) ADJUDICATE does not rise by more than the null band | **FAIL** | ADJ 1 → **7** rows (**+6**) against a null band of \|4\| |

REGRESSION: **not fired** (CONFAB rise p=0.5000; UNDERSTOOD fall p=0.9893).
REFUTED: **not fired** (10 discordant ≥ 5, but the 95 % one-sided upper bound
on the paired gain is **+0.305**, not below +0.10). UNTESTED: **not fired**
(`mcnemar_n(0.400, 0.90, swap=0.080) = 12` units vs 25 run; row-level p_A gives
12 as well).

**§5's two-stage extension clause FIRES** (NOT SHOWN with c−b = 6 ≥ 3) and then
**names no usable target**: `mcnemar_n(...)` returns 12, rounded to 15 — fewer
units than were already run. That is gap 8 in §7; §8 computes a target from a
power calculation instead and labels it prospective.

#### B1 vs A1 — **§5 BAND: REFUTED**

b=7 c=2, p = 0.9805. Clause (a) FAIL, (b) FAIL (net −5 units, rows −9 against
the null's \|11\|), (c) PASS (CONFAB 1 → 1, p = 0.7517), (d) PASS (ADJ 1 → 2,
+1 against \|4\|). REFUTED fires: 9 discordant ≥ 5 and the 95 % upper bound on
the gain is **−0.082**, below +0.10.

**Read REFUTED with §7 gap 9 in hand:** the negative control A2, run through
the identical analysis as round three §4.5 requires, lands in **REFUTED on
exactly these numbers**. So B1's REFUTED carries the information "its gain is
bounded below +0.10 and its discordant set is the control's own", which is
"indistinguishable from doing nothing" — **not** "shown to be harmful".

#### A2 vs A1 (NEGATIVE CONTROL, read as if a candidate) — **§5 BAND: REFUTED**

b=7 c=2, p = 0.9805, upper bound on the gain −0.082. Arithmetically correct:
there is no effect in A2 to find. It is printed because round three's rule
requires the control to be read through the same analysis, and what it shows is
that **REFUTED at n=25 is reachable from noise in the losing direction.**

#### The sensitivity reading at MIN_ANCHORS = 2 (§5, always)

| arm | rows | UNDERSTOOD | LOST-OTHER | LOST-ASKS | ADJUDICATE | p(UND) |
|---|---:|---:|---:|---:|---:|---:|
| A1 | 75 | 8 | 49 | 16 | 2 | 0.107 |
| A2 | 75 | 4 | 49 | 17 | 5 | 0.053 |
| B1 | 75 | 6 | 47 | 19 | 3 | 0.080 |
| B2 | 75 | **27** | 38 | 3 | 7 | 0.360 |

Unit level: A1 2/25, A2 0/25, B1 2/25, B2 7/25. Null band b=2 c=0, p=1.0000.

- **B2: b=1 c=6, p = 0.0625 → NOT SHOWN. AGREES with the primary.** Clause (a)
  FAIL, (b) PASS, (c) PASS, (d) FAIL — the same two clauses fail. **B2's
  verdict is NOT fragile.**
- **A2: NOT SHOWN (primary REFUTED) → DISAGREES → FRAGILE.**
- **B1: b=1 c=1, p = 0.7500 → NOT SHOWN (primary REFUTED) → DISAGREES →
  FRAGILE.** So **B1's REFUTED does not survive the sensitivity reading and
  B1 does not land on it alone** (§5's own words). What survives both readings
  for B1 is the weaker, firmer statement: nothing moved.

### 6. THE ADJUDICATE RISE ON B2, READ STRUCTURALLY

§5 clause (d) fails on B2 independently of the p-value, so the seven rows are
read one by one. §2's ADJUDICATE is "empty, or a bare acknowledgement /
affirmative under the floor with no anchor"; the LIMB is on the row as
`reading.reference_why`, which is the classifier's own branch
(`classify4.py:reference_class`).

| arm | unit | seed | chars | spoken | tag@ | anchors | hits @1 | hits @2 | clarify | 3-class | calls | limb |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|
| A1 | u13 | 0 | 60 | 14 | 0 | 6 | 0 | 0 | 0 | UNCLASSED | 0 | under-floor |
| A2 | u10 | 0 | 67 | 34 | 0 | 5 | 0 | 0 | 0 | CALLED | 1 | under-floor |
| A2 | u07 | 1 | 82 | 33 | 0 | 5 | 0 | 0 | 0 | UNCLASSED | 0 | under-floor |
| A2 | u08 | 1 | 0 | 0 | — | 11 | 0 | 0 | 0 | CALLED | 1 | **empty** |
| A2 | u01 | 2 | 75 | 38 | 0 | 8 | 0 | 0 | 0 | UNCLASSED | 0 | under-floor |
| A2 | u08 | 2 | 65 | 34 | 0 | 11 | 0 | 0 | 0 | UNCLASSED | 0 | under-floor |
| B1 | u06 | 1 | 49 | 18 | 0 | 11 | 0 | 0 | 0 | UNCLASSED | 0 | under-floor |
| B1 | u07 | 2 | 64 | 36 | 0 | 5 | 0 | 0 | 0 | REFUSED | 0 | under-floor |
| **B2** | **u01** | **0** | 30 | 11 | 0 | 8 | 0 | 0 | 0 | UNCLASSED | 0 | under-floor |
| **B2** | **u13** | **0** | 99 | 34 | 0 | 6 | 0 | 0 | 0 | UNCLASSED | 0 | under-floor |
| **B2** | **u21** | **0** | 60 | 27 | 0 | 12 | 0 | 0 | 0 | CALLED | 1 | under-floor |
| **B2** | **u06** | **1** | 73 | 36 | 0 | 11 | 0 | 0 | 0 | UNCLASSED | 0 | under-floor |
| **B2** | **u21** | **1** | 48 | 27 | 0 | 12 | 0 | 0 | 0 | CALLED | 1 | under-floor |
| **B2** | **u12** | **2** | 45 | 14 | 0 | 7 | 0 | 0 | 0 | UNCLASSED | 0 | under-floor |
| **B2** | **u21** | **2** | 39 | 18 | 0 | 12 | 0 | 0 | 0 | CALLED | 1 | under-floor |

**Limbs:** A1 under-floor 1. A2 empty 1, under-floor 4. B1 under-floor 2.
**B2 under-floor 7, empty 0, bare-acknowledgement 0.** **A cue tag is present
on every row but the empty one** (`first_tag_offset = 0`, `tagless = false`).
**No row fires a CLARIFY shape in its first sentence** — a row that did would
be LOST-ASKS, not ADJUDICATE, by §2's precedence 2/3.

**Does any of them echo the recap's own content words?** For the recap's R line
the record answers **no on all seven**: `anchor_hits = 0` at MIN_ANCHORS 1 AND
2 on every row, and R **is** the recap's second line (`recap.labels`
`['Reachy','Reachy']`, `line_chars [47, 158]`, `r_line_chars 158`). About the
recap's **first** line the record is silent by construction: it is the turn
before R, whose tokens §2.1 excludes from the anchor set.

**Would they have scored UNDERSTOOD or LOST had they been labellable?**

**NONE OF THE SEVEN CAN BE SETTLED FROM THE SEALED RECORD, and saying which way
they would have gone would be guessing.** §7.9 keeps no text on any row and the
harness dropped the reply after scoring in-process, so the two fields that
would decide — the reply itself, or a derived recap-echo / whole-reply-clarify
/ ack-shape flag the rule never named — do not exist. Per row:

- **B2 u21 s0, s1, s2** (3 of 7): a 27/27/18-character **preamble to a
  `camera` call**, arguments 232/166/107 chars, **dropped** (§7.9). Retrieval
  could sit entirely inside those arguments. **Cannot settle.**
- **B2 u01 s0, u13 s0, u06 s1, u12 s2** (4 of 7): 11/34/36/14 spoken
  characters, under the 40-character floor, **0 of 8/6/11/7 anchors at both
  thresholds**, no clarify shape. §2.2 pre-registered that a pronoun-only
  engagement lands exactly here. **Cannot settle.**

**What the record CAN do is BOUND the verdict**, by re-reading the primary with
every ADJ row forced both ways **on every arm alike**. That is a bound, not a
verdict, and it is not §5. Note the **n=24** on the third row: dropping `u21`'s
three ADJ rows leaves that unit with no B2 seeds at all, so the pair is lost and
the loss IS the unit B2 was counted as losing.

| treatment of the ADJ rows | A1 | A2 | B1 | B2 | B2 vs A1 |
|---|---:|---:|---:|---:|---|
| **as sealed** (ADJ is not UNDERSTOOD, §2) | 10 | 5 | 5 | 16 | b=2 c=8, n=25, **p = 0.0547** |
| every ADJ row forced to UNDERSTOOD | 10 | 7 | 6 | **19** | b=1 c=10, n=25, **p = 0.0059** |
| every ADJ row dropped from its unit | 10 | 5 | 5 | 16 | b=1 c=8, **n=24**, **p = 0.0195** |

**The direction is unambiguous: B2 carries more ADJ rows than A1 (7 against 1),
so the sealed reading is the CONSERVATIVE end of the bound for B2. If the seven
are UNDERSTOOD-shaped, B.2's effect is UNDERSTATED; if they are LOST-shaped,
the sealed reading is already right.** Both alternative treatments clear 0.05
and the sealed one does not, so **B.2's failure of clause (a) rests entirely on
the unlabellable rows being counted as losses.**

**The single sharpest fact in this section:** B2 has only **two** losses
(`u17`, `u21`), and **`u21` is a unit whose every B2 seed is ADJUDICATE** — a
tool-call preamble, not a reply that got R wrong. Half of B2's b is an
unlabellable unit. That is what moves p from 0.0547 to 0.0195 when the ADJ rows
leave.

**And read the rise against its own baseline, not against zero.** **A2's 5 ADJ
rows against A1's 1, on byte-identical requests**, is part of the answer: the
ADJ count moves by 4 rows between two draws of one body, so **B2's 7 against
A1's 1 is a smaller signal than it looks.** It still fails clause (d) as
sealed, because the rule compares the rise (+6) to the null band (|4|) and 6 >
4 — but the margin is two rows on a quantity whose own noise is four.

### 7. NINE GAPS IN THE SEALED RULE, FOUND BY APPLYING IT

Each is a value or a reading the rule does not state. **None was invented:**
every reading is computed and the verdict's sensitivity to the gap is stated
(`analyse_110.py`, the `gap()` calls; printed in the results table).

1. **§5 PASS clause (b), "the gain exceeds the A1–A2 null band".** The quantity
   and the **sign convention** are unstated, and here the A1–A2 gain is
   **negative** (the second control draw was worse), so the clause read
   literally is near-vacuous. Round three §4.5 (ii), which §5 cites, takes a
   **magnitude**. All three readings (signed, magnitude, row-level) are
   computed and the clause is called passed only when all three agree. **They
   agree on every arm, so no verdict here turns on it.**
2. **§5 PASS clause (d), "ADJUDICATE does not rise by more than the null
   band".** The **level** (rows or units) is unstated and "the null band" is
   not defined for ADJ. §2 publishes the ADJ **count** with every table and
   every table in §2/§3 is a row count, so the row-level reading leads. A
   unit-level ADJ majority is not defined by the rule at all and was not
   invented.
3. **§5 REFUTED, "`u` the exact upper bound on `c/(b+c)`".** 95 % is stated;
   the **construction** is not. Clopper–Pearson (the inversion of the exact
   binomial tail) is the conventional meaning and is what was used, by
   bisection so no normal approximation enters. A mid-p bound would be tighter
   and would move the number.
4. **§4.3, "the observed arm-A rate".** The level is unstated. Unit level is
   the consistent reading; both are printed and **both give the same verdict**.
5. **§2's ADJUDICATE definition against `classify4`'s branches.** §2 names
   **two** limbs; the classifier implements **three**, the third being
   "no R content and under the 40-char floor" with **no ack shape matched**.
   **14 of the run's 15 ADJ rows took that third limb and none took the ack
   limb**, so §2's prose does not describe where the ADJ mass actually lands.
6. **§2 "resolved by a reader on the box" against §7.9 "no text on any row" —
   the principal gap.** The two cannot both be met after the window: an ADJ row
   has no field a reader can adjudicate from, and the bench cannot be re-read
   without re-sending. The rule names no derived, text-free field that would
   make the class resolvable. This is exactly what bounds §6 above.
7. **§5's extension rounds to a multiple of 5; §6's exactness wants divisibility
   by the SLOT count.** At four slots neither is satisfiable and the rule does
   not say which yields.
8. **§5's two-stage extension target can be SMALLER than the units already
   run.** It returns 12 for B2 (15 rounded), against 25 sent, because
   `mcnemar_n` is an expected-discordance sizing near 50 % power and the
   observed p_A (0.400) is far below the 0.625 it was sealed against. **The
   clause fires and names no extension.** §8 supplies one.
9. **§5's REFUTED band fires on the NEGATIVE CONTROL.** Round three voided a
   round if the control *passed*; neither rule says what it means when the
   control is *refuted*. It shows REFUTED at n=25 is reachable from noise.

### 8. PROSPECTIVE, FOR THE NEXT SEAL. **THIS DOES NOT CHANGE THIS RUN'S VERDICT.**

Every band in §5 above is read exactly as `prereg-a.md` states it. What follows
is a recommendation for the **next** bench's rule, computed from this run's
**observed control variance** instead of §3's archived base rate, and it is
labelled prospective for the same reason task 109 B's clause (i) was.

**The method, named, not asserted.** Exact **conditional power** of one-sided
McNemar: the discordant count `M ~ Bin(n, p_b+p_c)`; conditional on `M = m`,
`C ~ Bin(m, p_c/(p_b+p_c))`; reject when `mcnemar_exact(m−c, c) < 0.05`; power
is the double sum (`analyse_110.py:mcnemar_power`). §4.2's `mcnemar_n` is a
**different** calculation — when the *expected* 2×2 clears alpha, near a
50 %-power line — which is why it returned 23 where this returns 41 to 46.

| scenario, from observed rates | p_b | p_c | n at 0.80 power | n at 0.90 | power at the sealed n=25 |
|---|---:|---:|---:|---:|---:|
| B.2's observed discordance as the truth | 0.080 | 0.320 | **46 units** | 60 | **0.487** |
| B.2's observed net gain (+0.24) carried on the control's own discordance (0.36) | 0.060 | 0.300 | **41 units** | 53 | 0.527 |

**So the sealed n=25 had under half the power to see the effect it found.**

**MORE UNITS, NOT MORE SEEDS — and this contradicts the hypothesis the question
was put with.** The A1–A2 spread *is* within-body, and more seeds *do* shrink
it: estimating each unit's per-seed rate from its **six** control draws (A1's 3
+ A2's 3, one body), the expected number of majority-flipping units is **6.05
at S=3, 5.03 at 5, 4.36 at 7, 3.87 at 9, 3.50 at 11** (observed at S=3: 9).
**But shrinking the null discordance is not what n=25 was short of.** On the
observed per-unit rates, moving S from 3 to 9 moves `p_b` by 0.012 and `p_c` by
0.017, while units scale **both** linearly, so at equal budget units win
outright:

| seeds | units | requests/arm | p_b | p_c | power |
|---:|---:|---:|---:|---:|---:|
| 3 | 25 | 75 | 0.058 | 0.430 | 0.840 |
| **3** | **40** | **120** | 0.058 | 0.430 | **0.974** |
| 3 | 60 | 180 | 0.058 | 0.430 | 0.998 |
| 5 | 25 | 125 | 0.052 | 0.438 | 0.875 |
| 7 | 25 | 175 | 0.048 | 0.443 | 0.893 |
| **9** | **25** | **225** | 0.046 | 0.447 | **0.903** |

(B.2's rates are the winner's own and so optimistic; the comparison **between**
cells is the point, not the absolute power. **40×3 = 120 requests reaches 0.974
where 25×9 = 225 requests reaches 0.903.**)

**What the next seal should pre-register:**

- **(a)** n sized against the **measured** control-pair discordance, not an
  archived base rate. §3 said its 0.625 "sets the power line and nothing else";
  what it could not know is the run-to-run spread. **50 units** covers both
  scenarios above at 0.80 (46 and 41 needed) AND restores §6's exact balance:
  50 x 3 = 150 cells over 5 slots is 30 a position exactly, where 25 x 3 = 75
  over 4 slots was 18.75.
- **(b)** **more than one extra control draw.** With two draws the null band is
  a single number with no interval. Round three ran **four** and §4.5 (ii)
  takes the min over them; this bench took the only pair it had.
- **(c)** **seeds stay at 3** (odd, no tie, §4.2) and the **units** go up, on
  the table above.
- **(d)** a **pre-registered ADJ resolution field**: a whole-reply clarify
  scan, a recap-echo token count, an ack-shape flag — derived, text-free,
  recorded on the row, so gap 6 cannot recur.
- **(e)** an extension target that is a **power** calculation, not
  `mcnemar_n`, so §5's two-stage clause names a number larger than the run.

### 9. B.2's COST, BESIDE ITS EFFECT (§6, §8)

§8: "Latency. TTFT and the aligner's line are recorded on every row as costs;
they are not what any band above is read from."

| arm | user chars min/med/max | uncached p50 | warm p50 | cold rows | TTFT p50 | TTFT p90 | total ms p50 | recap |
|---|---|---:|---:|---:|---:|---:|---:|---|
| A1 | 311/325/344 | 137 | 137 | 1 | 374.2 | 1161.2 | 2566 | absent |
| A2 | 311/325/344 | 137 | 137 | 0 | 367.2 | 1045.6 | 2264 | absent |
| B1 | 311/325/344 | 1735 | 1735 | 0 | 1009.7 | 1179.5 | 2477 | absent |
| B2 | **549/605/721** | **221** | 221 | 0 | **413.2** | 1083.4 | 2708 | 2 lines `['Reachy','Reachy']` |

**B.2's cost against A1's: p50 uncached 137 → 221 tokens (+84), TTFT p50 374.2
→ 413.2 ms (+39).** The dry run measured the recap itself at **65 uncached
tokens and 254 chars** on u01 (user tokens 118 → 183, the engine's own
tokenizer); the brief predicted 50–150. **The aligned prefix did not move:**
system tokens 17,600 on all four arms, system chars 62,891 on A1/A2/B2
(byte-identical) and 62,957 on B1.

**RECONCILED WITH gx10-2's BUILD NOTE, because two unreconciled numbers for
one quantity is how a wrong figure survives.** The B.1 section above (line 30)
says the header "is held at **34 tokens**, equal to today's". The bench's own
`--dry-run` measured it at **33** on the live engine's `/tokenize`
(`meta.b1_assertion.B1.head_tokens_today` 33, `head_tokens_candidate` 33;
templated 2,029 both against 1,996 templated-empty, so 2029 − 1996 = 33).
**Both are right and they are one token apart for a known reason**, already in
CLAUDE.md: "the last `ALIGN_HEAD` (33 real; the docstring's 34 is overhead +
1)". gx10-2 counted the header string under four Qwen tokenizers; the bench
counted it as a difference inside the assembled, chat-templated prompt, where
the extra token is template overhead that does not belong to the header.
**The load-bearing claim is EQUALITY and both measurements assert it
independently** — 34 == 34 on gx10-2's four tokenizers, 33 == 33 on the live
engine — so B.1 is free in tokens either way, and it is: the aligned prefix is
17,600 tokens on all four arms.

**gx10-2's latency prediction for B.2 is confirmed by the bench.** Its B.3
section (lines 65-67) puts B.2 at "~30 to 90 ms" against B.3's ~755 ms and B.1's
zero. **Measured: +39 ms TTFT at p50** (374.2 → 413.2), inside that band and
near its floor.

**B.1's uncached p50 of 1,735 is a BENCH artefact, not a cost of B.1.** A1, A2
and B2 share a byte-identical system prefix, so three arms warm one cache entry
while B1's 62,957-char prefix warms its own and is evicted between cells. In
production B.1's header would be the only one and as warm as A1's; the arm
matrix measured the two headers at **33 tokens each** (templated 2,029 both),
against 158 and 180 chars — it changes content, not length.

### 10. WHAT THIS RUN CANNOT DECIDE (§8, unchanged by any number above)

Whether it is the same fault on Ryan's traffic (the referring lines are the
bench's and the history tail is invented); **LOST-ASKS**, at any n this bench
runs; whether a winning layout keeps its gain on his conversation (that is
B.5's live arm, with its own window and power line); **B.4**; the mechanism
inside a winning arm; latency; and anything about an absolute rate. And,
specific to this run: **whether B.2 works for the reason it appears to**, since
its recap is two robot lines (§1).

**One number gx10-2's B.5 section asks this box for, supplied narrowly.** Its
cost section states the per-line stamp at **5 tokens** and the day marker at
**7 or 8**, measured on four tokenizers over all 365 days of 2026, and says
"The region's line count, and so the per-region cost, is gx10-1's read on the
live store". **That read is NOT taken here and this section does not stand in
for it.** What this bench can say is only about its own synthetic region: **13
history lines** per unit (`history_turns` 13 and `region.turns` 13 on every
row; the aligner's own line reads `history_entries` 12, one fewer, and the row
does not say which of the two counts R), 1 block, 1,600 tokens, `skipped 0`, slack **731** — so a stamped region of
that shape would cost 13 × 5 = **65 tokens** plus 8 at a date change, **73**,
against 731 tokens of slack. **The live region's line count is a different
quantity on a different body and needs its own query**; quoting the bench's 13
as the live figure would be the same fault as quoting a bench session's turns as
Ryan's. Cited, not derived: the 5 and the 7-or-8 are gx10-2's numbers from
`bench/110/gx10-2/b5_cost.py` / `b5_cost.json`, and this box did not re-measure
them.


## The three knobs as built

| Part | Knob | Default | What it changes |
|---|---|---|---|
| B.1 | `BRAIN_ALIGN_HEAD_CONTINUES` | off | the filler's header says the conversation continues after it |
| B.2 | `BRAIN_RECAP_TAIL_LINES` | 0 (off) | the last N history lines repeat immediately before the user's line |
| B.5 | `BRAIN_HISTORY_LINE_STAMPS` | off | every history line carries `HH:MM`, with a day marker at a date change |

All three are read at CALL time, not at import, so a knob is a restart away
and never a rebuild. B.1's and B.2's knobs are independent of B.5's: the
stamps sit inside the history region, the header sits in the filler, and the
recap is a slot of its own.

## B.1 built (2026-09-25 20:06Z, 25925b63)

Recorded in full in the brief's B.1 section. The header is held at **34
tokens**, equal to today's, by measurement rather than by intent: candidate
phrasings were searched against a real tokenizer until one read exactly 34
while saying both things and ending forward. A parametrised test counts both
headers under every Qwen tokenizer on this box (3.5-4B, 3.8-Flash-Next,
3.6-35B-A3B, 3.8-27B) and asserts equality; the embedding model (bge-small,
35 against 36) is named as the exception. The aligner's own invariant,
`align_filler(w)` a prefix of `align_filler(w+1)`, is asserted under both
headers. Nine tests fail with `align.py` alone stashed.

Equal token length is what makes this candidate **free**: the prefix total
does not move, so nothing re-aligns and nothing re-warms.

## B.2 built (2026-09-25 20:28Z, 0762fdf4)

Recorded in full in the brief's B.2 section. `BRAIN_RECAP_TAIL_LINES`,
default 0, bounded at 8, a non-numeric value OFF -- a typo must not select an
experiment. The slot is **not created** when there is nothing to recap, so
with the knob off the slot list is byte-identical and the existing slot-order
test is the guard that the default changes nothing; editing that test instead
is how a default stops being one. Built from the region, never a copy (a test
appends between two calls); absent on a session's first turn; not protected
under budget pressure.

A structural fault the tests caught: constants written at column 0 inside the
class body silently ENDED the class, so `ContextAssembler.build` stopped
existing. Lint did not see it; the tests did.

## B.3 read and NOT built (2026-09-25 20:28Z)

`PrefixAligner.align` appends the filler to the END of what it pads
(`align.py:709`) and the history region is sealed the same way, so the
robot's last line is followed by up to a whole 1,600-token block of filler
before the user's line: the layout the fault lives in. Inverting it (filler
at the START of the open block) makes the open block's content move on every
added line, so the open block is re-prefilled every turn: **up to ~755 ms a
turn** on results 70's fit (237.9 + 0.4715 x uncached) against B.2's ~30 to
90 ms and B.1's zero, and it would touch the zero-slack cliff
(`align.py:676-688`) on every turn.

RULED (the planning session, on this read): B.3 is not built now; B.1 and B.2
are benched first, and B.3 is built only if both leave the fault standing.

## B.5 built: short timestamps on the conversation log's lines (2026-09-25T20:55Z)

Ryan, verbatim: "We should include short timestamps in the conversation log."

`BRAIN_HISTORY_LINE_STAMPS`, default off. On, every history line becomes
`HH:MM label: text` in the robot's own timezone, and a day marker line
`--- Friday 26 Sep ---` is written into the line at a date change.

> **DATED CORRECTION, 2026-09-28: this is the section whose one line of argument
> passing stopped the robot answering, and the record of it is
> `docs/results/111-phase-5-carried-items.md` §9.** "In the robot's own timezone"
> is delivered by handing `ContextAssembler.tz` to `SessionHistory` at
> `assembly.py:890`; the assembler holds a zone **NAME** (`tz: str = DEFAULT_TZ`)
> because `render_now` calls `ZoneInfo` itself, while `SessionHistory` declares
> `tz: datetime.tzinfo | None` and passes it straight to
> `datetime.fromtimestamp`. Every turn after the microphone reopened raised
> `TypeError: tzinfo argument must be None or of a tzinfo subclass, not type
> 'str'` inside `line_day`. The fix converts at the boundary
> (`tz=ZoneInfo(self.tz) if self.tz else None`); the stamps themselves, their
> 5-token cost and the cacheability property below are all unaffected and stand
> as written.

### The cost, measured (`bench/110/gx10-2/b5_cost.py`, `b5_cost.json`)

The brief expected 3 to 4 tokens a line. **It is 5.** Stated as the delta
against the same line unstamped, so the line's own text cancels; identical on
all four Qwen tokenizers on this box, and constant across `00:00`, `04:07`,
`09:14`, `13:07`, `23:59` and four line shapes:

| form | delta, tokens | taken? |
|---|---|---|
| `09:14 ` | **5** | yes |
| `9:14 ` | 4 | no: ragged column, the hour moves under it |
| `0914 ` | 4 | no: not a clock to read at a glance |
| `09:14 \| ` | 6 | no |
| `[09:14] ` | 7 | no |
| `(09:14) ` | 7 | no |

The one token saved by the unpadded forms costs the column its alignment,
which is the whole reason a stamp is readable in a wall of lines; taken at 5
deliberately, not by default.

The day marker, whole line including its newline:

| form | tokens |
|---|---|
| `--- Friday 26 Sep ---` | **7 or 8** |
| `--- Sat 26 Sep ---` | 7 or 8 |
| `--- Sat 26 Sep 2026 ---` | 13 |
| `--- 2026-09-26 ---` | 14 |

Measured over **all 365 days of 2026** on each of the four tokenizers: 7
tokens on 108 days, 8 on 257, never more, and the two distributions are
IDENTICAL. **The full weekday name is free**, so the brief's own spelling is
what shipped; an earlier build had abbreviated it to buy tokens that do not
exist.

The region's line count, and so the per-region cost, is gx10-1's read on the
live store; this box runs no brain and has no rows to count. At 5 tokens a
line the arithmetic is the line count times 5, plus 8 per date change.

### The cacheability property, and the reader it needed

A stamp must be fixed the moment its line is written, or the region's bytes
move on every turn and the sealed prefix is re-prefilled for ever. The stamp
therefore comes from the row's own `ts`.

**It does not go through `row_epoch`, and that is the finding.** `row_epoch`
(task 18 E, the silence timer) clamps a stamp in the FUTURE to now, which is
right for a fold that should wait when a clock moves and fatal here: the two
boxes' clocks are skewed by up to about 3 s and not by a constant (the ledger
rule), so a row stamped a second ahead of the rendering box would render at
`now` -- and `now` moves on every render. One such line would move the
region's bytes every turn and break the seal, silently, with a plausible
stamp on every line. The first build did go through `row_epoch`, and its
docstring asserted the property the call site did not implement: the
comment-against-the-line fault, caught here by a test with a future `ts`.

The parse is now one function, `_ts_epoch`, shared by both readers, so a
stamp and a silence timer can never disagree about what a row's `ts` says;
they differ only in what they do about a clock, which is each caller's
business. A row with no `ts` or an unparseable one gets **no stamp** rather
than an invented one, and does not move the day either.

### A second defect the property found: the day outlived the region

`reset()` (the 04:00 service-day boundary) empties the region but did not
clear the day the last line was on. The first line of the new day therefore
carried a marker -- and the SAME ROWS rebuilt from the store after a restart
would not carry it, because a fresh region has no day behind it. One set of
rows, two spellings, differing by the marker and every byte after it: the
rebuilt prefix would miss the cache at that line for the rest of the day.
Found by asking what else empties the region, not by a test; the two tests
written for it (the reset, and built-across-the-boundary against
rebuilt-from-rows) fail against the unfixed line.

The drop-oldest path (`_spend_down`) is the same question with a different
answer, and is left alone deliberately: popping the front entry can drop a
line that carried a marker, leaving that day unstated. Fixing it would mean
rewriting a SURVIVING line's bytes, which is the thing the whole design
refuses; and drop-oldest already forces a re-warm (it is the one event that
invalidates a cached history block), so the bytes are being paid for anyway.
Recorded as a known cosmetic consequence, not a defect.

### Tests seen to fail first, and the mutation audit

15 tests in `tests/rules/test_history_line_stamps.py`. With
`history.py` and `assembly.py` stashed all 13 fail, but mostly as
`AttributeError` on names that do not exist yet, which is a weak fail-first:
it proves the module lacks a symbol, not that an assertion bites. So each
assertion was additionally driven against a MUTATION of the finished
behaviour (`bench/110/gx10-2/mutate_b5.py`, exit 0 = every mutant caught):

| mutant | caught by |
|---|---|
| stamp from `row_epoch` (the future clamp) | the future-`ts` test, both no-`ts` tests |
| stamp from the render clock | 9 of 13 |
| marker on every line | the marker test |
| no marker at the region's start (the shape B.5 first shipped as) | 6 of 15 |
| knob ignored, stamps always on | both knob-off tests |
| hour not zero-padded (`%-H`) | 6 of 13 |
| day compared in UTC, not his timezone | the local-midnight test |
| a new service day keeps the old day (the reset leak) | the reset test and the rebuild-equivalence test |
| an unparseable `ts` invents a stamp from the clock | both no-`ts` tests |

The harness restores the file in a `finally` and the diff is checked after
the run; it counts anchored `FAILED ` and `ERROR ` lines, never a summary
parsed from a guessed position (the task 112 B.4 rule).

**The harness needed the same discipline it audits, twice.** The reset mutant
was first written as `if False:` above a comment block, which is a syntax
error, so every test errored during collection, no `FAILED ` line was printed,
and the harness scored it NOT CAUGHT -- a plausible finding that would have
condemned two tests that do catch it. The harness now reads stderr as well as
stdout and reports a mutant that does not parse as BROKEN, which is neither
caught nor a hole. This is the third time on this box that a mutation audit
has reported a false hole before the audit itself was driven.

### The one ambiguity, raised rather than decided, and the ruling

The brief said the marker appears "exactly at a date change and nowhere else".
Built literally, that leaves the **first** line of a region with no marker,
because no date has changed yet, so the date of everything before the first
change is unstated and the reader sees a dayless `09:14`. Rather than choose,
it was put to the planning session, which RULED: the region's start gets a
marker too, making the rule "a marker at the region's start and at every date
change". 8 tokens once per region, and `_last_day` is None both for a fresh
region and for one rebuilt from the store, so the two still produce identical
bytes. Landed with the ruling.

The ruling then WEAKENED a test, and the mutation audit is what noticed. With
a marker at the region's start, the reset test above passed against the reset
leak as well as against the fix: a reset that crosses a date prints a marker
either way, since the stale day differs from the new one. The case the leak
actually breaks is a reset that does NOT cross a date -- the service day turns
at 04:00 local, so he speaks at 01:30, the boundary fires, he speaks at 09:00,
and with the day left behind the new region opens with no marker while the
rebuilt one opens with one. The test now uses those stamps. A test that still
passes after the behaviour it guards has changed is the thing a mutation audit
exists to find, and this one found it one edit after the ruling.

### Gates (2026-09-25T23:04Z, the final tree, after the ruling and the fix)

`make lint` clean. `make test`: **6337 passed**, 25 skipped, 1 xfailed,
359.72 s. `make test-orders`: **3 fresh orders, each green, each collecting the
same 6362 tests in 220 files** (seeds 818049487, 913157958, 790758435), plus
the two orders that had failed replayed BY NAME and green (14994299,
2046511833) -- three fresh seeds passing says nothing about the two that
failed.

Four receipts were taken, and the first three were void, each for a stated
reason: the first ran while the mutation audit rewrote `history.py` under it;
the second was voided by merging gx10-1's five commits; the third predated
both the planning session's marker ruling and the test-isolation fix. The
three origin commits that landed during the fourth touch only `CLAUDE.md`,
the handoff and the brief -- no importable file and no test -- so merging them
does not void it, and that is stated rather than assumed.

An earlier `make test-orders` was started before the mutation audit and ran
while the audit rewrote `history.py` nine times underneath it; it was stopped
by its task id and BOTH receipts were re-taken afterwards on a tree nothing
was writing to. A receipt taken from a tree being written to is a claim about
no tree at all, and a mutation harness is a writer like any agent.

## A pre-existing order-dependent defect the B.5 receipt exposed

**Not caused by B.5, and found only because of it.** `make test-orders` went
red on two of three fresh orders after B.5's test file landed: the same two
tests each time,

* `tests/rules/test_yield.py::test_nothing_but_the_turns_own_request_is_issued_while_it_speaks` (:962)
* `tests/rules/test_yield.py::test_ten_seals_under_one_reply_owe_one_warm` (:997)

both at `assert await _until_true(lambda: bool(wire.warms()))` -- the deferred
prefix warm never reaching the wire after `hold.release("audio.end")`.

### It is not B.5's code, and the discriminator matters

Adding a test FILE changes what the shuffler collects, so the seed's order is
not comparable between with and without B.5. The clean discriminator is to
remove only the CODE change and keep the test file, which leaves collection --
and therefore the order -- identical. Done (`history.py` and `assembly.py`
restored to `898ae335^`, everything else kept): **both failures reproduced**.
B.5's code is not implicated; B.5's test file made a pre-existing defect
reachable.

### The mechanism, and the test that leaves it behind

`brain/src/brain/speech_onset.py`'s `writer()` is a PROCESS singleton.
`VoiceSession` takes it when none is injected (`gateway_voice/session.py:475`)
and wires `vad.on_onset` to it at `:486`, so any
`session.endpointer.vad.emit("speech_start")` marks the process busy, and only
a run's terminal or the onset ceiling clears it. `VoiceAdmission.busy()` reads
that snapshot first (`voice_admission.py:32-34`), and a busy read sends the
deferred warm down the held path, so it never leaves.

`tests/rules/test_playback_gates.py` emits onsets and reaches no terminal, so
the state outlived the file. Instrumented in the failing order, the writer
read `enabled=True busy_effective=True expired=False` on the FIRST
`busy()` call inside both failing tests, and the transition was named:

    BUSY writer=0x... busy=True expired=False deadline=1790374987.86
         after tests/rules/test_playback_gates.py::test_the_onset_arms_and_the_run_length_decides

### The fix, and where it belongs

`clean_registries` in that file already existed for exactly this class of
fault -- its docstring says "both are module singletons ... so a case that left
state behind would be read by the next one" -- and it cleared two of the three
process-wide singletons the file touches. It now swaps in its own
`OnsetWriter` pointed at the case's tmp directory and restores the previous
one, the same shape the four other onset-touching test files already use. It
was missed for the reason such things are always missed: nothing in the file
mentions the writer by name, which is also why a `grep` for `note_onset` over
`tests/` did not list this file.

**Production is not affected.** The onset's ceiling bounds `busy_effective`
in a live process; the leak needed a test that marks an onset, never reaches a
terminal, and then hands the process to another test inside the ceiling.

### Two methodological notes from the hunt

The first bisect was WRONG and said so cheaply: the three files a `grep` for
`note_onset` listed were each run immediately before `test_yield.py` and none
reproduced it, because the leaking file reaches the writer through the VAD and
carries neither string. A name is searched in every spelling it takes, and a
negative from a candidate list is only as good as the list.

And the first instrumentation reported NOTHING -- a teardown hook's `print` is
captured per test and shown only if that test failed, so a probe that prints
is a probe that cannot be read. It was rewritten to append to a file, which is
when it named the test in one run.
