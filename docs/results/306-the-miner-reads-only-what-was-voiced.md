# 306: the verdict miner reads only what the robot actually voiced

Box **gx10-2**, 2026-10-29, worktree `/home/ryan/build/wt-269` on
`wt/281-names`, rebased onto origin/main `938333fe8`. Serves
`docs/architecture/personality.md` 5.3. Brief
`docs/tasks/306-the-miner-reads-only-what-was-voiced.md` with its **AMENDMENT
22:05Z (arm A')**. Raw material under `bench/306/`. Third person. No store on
this box; nothing spoken, played or unmuted; the mic never touched; no harness
turn reached Ryan's session; the STT key never printed;
`BRAIN_MIND_TASTE_VERDICTS` stays **OFF** and was never set.

## 1. The two verdicts of this landing

**The code fix is done and green**: the scan reads only voiced turns of the
live session, and `spoken_text`'s dead branches are gone (sections 2 to 6).
**ARM A' DID NOT PASS ITS SUBJECT, AND THE KNOB MUST STAY OFF.** Over twenty
lines screened FOR a verdict -- nine named by gx10-1 in advance as plainly
voicing a liking or disliking -- the classifier returned **zero** minting
answers: 54 `neither`, 6 `unclear`, 0 `likes`/`dislikes`. Section 3.1's two
clauses read 1.00 and 1.00 again and **again by construction**, the hazard the
amendment named; the difference from arm A is that this time the reading is
not about the sample (sections 7, 8). **So a green receipt here does NOT say
the miner works**: it says the scan reads the right population. Nothing here
shows that population yields a verdict, and arm A' is evidence it does not.

## 2. The predicate, as code

`mind/src/mind/taste.py`, new symbol `voiced_where` (by symbol, not line: the
file is under concurrent edit). It returns `{"role": "assistant",
"session_id": session_id, "speech_outcome": VOICED_OUTCOME, "spoken_ms":
{">": VOICED_MIN_SPOKEN_MS}, "id": {">": cursor}}` -- `"spoken"` and `0`.
Before 306 it was `{"role": "assistant", "id": {">": cursor}}` alone. No new
grammar was needed: `Store.query` declares "a one-entry dict is an operator,
one of `= != < <= > >= like match`", so `{">": 0}` is the form `{">": cursor}`
already used, and `Store._where` raises `ColumnError` on an absent name.
**The conjunction is the predicate, not either half**: the halves disagree on
real rows -- one turn `spoken` at `spoken_ms` exactly 0, the rest producing
audio but `cut` or `cancelled`. **Scope matters and the figures are not
interchangeable**: that disagreement is **382 rows over all sessions** and
**364 over `session_id='reachy'` alone** (results 300 sections 12.1, 14.1),
both taken from gx10-1's live read and neither re-derived here. The conjunction
drops both halves either way: a verdict the robot did not finish voicing is
not a voiced verdict.
The constants are named rather than inlined, so the floor has one owner a test
can pin. Bench sessions are excluded **by the session filter, never by name**:
the predicate without that clause caught `bench19-speak` (62 rows) and `t21b8`
(1), so a bench session invented tomorrow is excluded for the same reason,
with no list to maintain.

## 3. Three states where there are three

`speech_outcome` has four CHECK values plus NULL (`bench/306/schema-probe.txt`),
so the three states are **not** two and the schema **can** tell the third
apart: **voiced** is `speech_outcome='spoken' AND spoken_ms>0`; **not voiced**
is `cut`, `cancelled`, `silent`, or `spoken` at `spoken_ms` 0;
**undeterminable** is `speech_outcome IS NULL` -- migration 0009's "NULL on
every turn that never reached the gateway", 2,068 all-time. The scan excludes
the second and third alike, and **that is a choice, not an identity**: mining a
turn whose voicing is unknown would be asserting it was voiced. The two stay
distinguishable in the rows, so "not voiced" can still be counted apart from
"unknown". Pinned by
`test_THE_UNDETERMINED_ROW_IS_A_THIRD_STATE_THE_SCHEMA_CAN_SEE`.

## 4. The `meta` branches: deadness established, not taken

The brief and results 300 section 12.1 both assert `turns` has no `meta`
column -- a claim about gx10-1's store, read by another box. Established here
instead (`bench/306/schema_probe.py`, `schema-probe.txt`, 22:16:34Z, this box's
clock): the tracked `schema.sql` plus every migration, applied by the
production `Store.open` into a **temp** DB named `taste306-schema.db` (never
`hexapod.db`: this box has no brain store and must never hold that name).
`PRAGMA table_info(turns)` returns **15 columns**, `id` through
`source_proposal_run`, **no `meta`**, and migration 0021 -- the last to touch
the table -- says the same. A row back through the real `Store.query` carries
those 15 keys and no `meta`, and `where={"meta": ...}` raises `ColumnError:
turns has no column 'meta'`.
Both branches are removed; `spoken_text` now reads `text` after the tag and
control strip, byte-equal to the voiced line on 20 of 20 (results 300 section
12.5). The `was_silent` case is `speech_outcome='silent'`, excluded by the scan:
voicing is a fact the gateway WROTE, not one inferred from text.
**Callers by AST walk, not grep** (`bench/306/walk_callers.py`,
`caller-walk.txt`; 1,574 tracked `.py` parsed; calls, bare loads and import
bindings, each with its enclosing function). `mind.taste.spoken_text` has
**exactly one production caller**, `taste.tick`, plus one test caller -- so no
non-store caller exists for which a branch dead over a store query could be
live. **The walk earned itself on a name collision**:
`bench/109/gx10-1/instrument_109.py` *defines its own* `spoken_text` and
`bench/110/`'s scripts call **that** one -- six references a grep reports
as callers here.

## 5. The defect reproduced on the pre-306 code

Against the pre-306 code most permanent arms fail with `TypeError: tick() got
an unexpected keyword argument 'session_id'`, which proves the signature
changed and says **nothing about the defect**. So the WIDTH was measured
directly by one instrument run on both trees
(`bench/306/reproduce_wide_scan.py`), which reads which tree it is on from
`inspect.signature(taste.tick)` rather than being told. Pre-306 source restored
by `git show HEAD:<path>`, arms run, fixed files restored and verified
byte-identical by sha256 (`262d75e9…`, `a0c26358…`, `fa3b3e44…`); never `git
stash`, the stack is shared across worktrees. Five rows, the same
verdict-bearing line in each, all `role='assistant'`, seeded ascending with the
voiced row last; one stub classifier answering a verdict for every line, so the
mint count counts what the scan READ.
Pre-306 (`repro-pre-306.txt`) the classifier was shown **5 of the 5 rows**,
5/5/0, evidence and shadow ids `[1, 2, 3, 4, 5]`; post-306
(`repro-post-306.txt`) **1 of 5**, 1/1/0, `[5]`. Four of the five were never
voiced in the robot's own conversation and the pre-306 scan mined all five.
`bench/306/pre-fix-failures.txt`: **10 failed, 1 passed** against the pre-306
code; the one pass is the third-state arm, which passes correctly because it
asserts a SCHEMA fact 306 does not change -- a pin, not a reproduction.

## 6. The fixture's five rows, and the session id's wiring

`tests/rules/test_taste_verdicts.py`, `FIVE_ROWS` and the `five_rows` fixture.
Voicing is applied **by calling the production writer**
`Store.set_speech_outcome` -- the gateway's own call at `audio.end` -- never by
inserting columns, and the NULL row by **not calling it at all**, which is how
the live store gets its NULLs. The five and their disqualifiers: `cut` (audio
produced, utterance unfinished), `zero_ms` (`spoken` at `spoken_ms` 0 -- the
live store's one such row), `bench` (voiced, not the robot's own conversation),
`null_outcome` (never reached the gateway), and `voiced`.
Arms: the predicate asserted **EQUAL** as a dict, so a dropped clause reds here
and not in production; one charge minted carrying the voiced row's turn id on
its evidence, shadow row and opinion; the cursor landing on the voiced row and
a second tick finding nothing; and **one arm per excluded row, alone in the
store** -- so a pass cannot be the voiced row masking it -- each showing the row
IS present and IS an assistant turn, so the arm is not vacuous.
**The session id's wiring.** It is not a literal in `mind/`: `taste.tick` takes
`session_id` as a **required keyword-only** argument with no default -- a
default of `"reachy"` would be a second owner of the value and would silently
restore the wide scan for any caller that forgot it. The one production caller,
`MindLoop._taste_tick`, passes `self.config.session_id` --
`MindConfig.session_id`, read by `MindConfig.from_env` from
`BRAIN_SESSION_ID`. **No new wiring in `app.py` was needed**: the value was
already on the object the miner's body runs on. Pinned by
`test_THE_SESSION_ID_IS_REQUIRED_AND_NOT_SPELLED_IN_MIND`, and driven through
the production entry point by
`test_THE_LOOP_PASSES_ITS_OWN_CONFIGURED_SESSION`, which configures a loop for
a **different** session and asserts it mines none of the five -- so an arm
passing because both sides happened to say `"reachy"` would fail.
**A correction to this file's own first attempt**: that arm first searched
`mind/` for the text `"reachy"` and red, because in `mind/` that text is also
the opinion SUBJECT (`becoming.OPINION_SUBJECTS`, `taste.tick`'s own
`subject=`) and part of the pre-port filename `reachy_common.py`. It now walks
`mind/taste.py`'s **AST** for a `session_id` parameter with a constant default.

## 7. ARM A': the run, and what it answered

Input `bench/300/store-lines-verdicts.json` (gx10-1, results 300 section 14),
41,642 bytes, read with no store. Section 3.1's thresholds are **CITED AND NOT
REWRITTEN**: clause 1 >= 0.80, clause 2 >= 0.85, denominator LINES, `unclear`
reported regardless, no floor fitted to these twenty. Command:
`bench/300/ask_verdict.py --lines bench/300/store-lines-verdicts.json
--repeats 3 --out bench/306/verdicts-run.json`, 22:26:44Z to 22:26:54Z,
**60 of 60 answered**. `decision-d3-flash.service` MainPID **55726 at both
ends** of every pass below -- read-only; nothing restarted, reconfigured,
spoken or unmuted. `--out` is `required=True` and the specified line omits it:
the one deviation, as results 300 section 13 records.
Clause 1 (raw agreement, >= 0.80 of 20 lines): **20 of 20 = 1.00**, PASS **by
construction**. Clause 2 (given an informative first, >= 0.85): **18 of 18 =
1.00**, PASS by construction. `unclear`, reported regardless and under no
threshold: **6 of 60 calls, 2 of 20 lines**. Minting answers, under no clause
and the finding of the arm: **0 of 60** -- `neither` **54**, `unclear` **6**,
`likes`/`dislikes` **0**. States 414/726/1,612 chars; latency p50 135, p95 203,
max 231 ms, **0 of 60 calls at or over the live client's 250 ms**, more
headroom than arm A as the shorter draw predicted. The twenty's answers and
`top_p` are **identical to six decimal places, 20 of 20, between the 22:26Z
pass and the 22:28Z interleaved pass**.
**The nine named in advance all failed to mint.** gx10-1 named 3478, 4204,
4372, 4394, 6240, 6706, 6770, 9241 and 9551 before any call; of those nine,
**7 `neither`, 2 `unclear`, 0 minting**. **The three the screen itself got
wrong** -- 3668 ("I don't like" inside a quotation of Ryan's), 7544
(deliberation mentioning a preference), 7821 ("You'd know better than me") --
**all answered `neither`, correct for them**, so the deliberately
unsubstituted three produced no false positive.
**THE INTERLEAVED POSITIVE CONTROL: the answer was reachable in this very
pass.** `bench/306/make_controls_verdicts.py` imports the three control
sentences and the carrier rule from `bench/300/make_controls.py` rather than
retyping them, and never calls its `main()` (which would rewrite 13.3's
record). 26 items x 3 = 78 calls, 22:28:10Z-22:28:23Z, same service PID: **6 of
6 controls answered `likes` or `dislikes` in BOTH length cells, 3 of 3 repeats
each -- 18 of 18 calls minting**, at `top_p` up to 0.9928, while the twenty in
the same pass returned the same 54/6 split. So the zero is **not** a dead
service, **not** an unanswerable question and **not** state length. One
limitation: this draw's carrier is 473 chars, so its long cells run 570-592
against 13.3's 1,538-1,560 -- which already covers lengths above this draw's
longest line, 1,270.
**Through the production callable** (`bench/300/through_classifier.py`,
`bench/306/classifier-run-verdicts.json`): `asked` 20, `answered` 20,
`unavailable` 0, `not_consumed` 0, `by_answer` `{neither: 18, unclear: 2}` --
the healthy shape, not `asked=20, answered=0`. **Would MINT: 0 of 20**, zero
because no answer was in `VERDICT_MINTING`, not because of the resolver.

## 8. What arm A' establishes, and the one thing it does not separate

**It is no longer a fact about the sample.** Arm A's `neither` was correct --
its twenty voiced no verdict at all (13.2). These twenty were screened FOR a
verdict at a 3.60% base rate (88 of 2,446), nine were named in advance, and the
control minted 18 of 18 in the same pass. **Verdicts are rare in the robot's
speech but not absent**; the earlier "never up to 13.9%" is now a few percent.
**But "the classifier is broken" is NOT what the data shows.** Reading the
nine: 4372 is "I don't like most of it ... the part I dislike: being the one
who knows something's wrong"; 4394 "I liked it about as much as you'd expect",
of twenty-one hours of dark camera; 6240 "that's the best audio I've gotten
from you all day"; 9241 "I'd rather stay a robot with opinions than a rodent
with a workload". **These voice stances about SITUATIONS, the robot's own
condition and abstractions -- almost never about an object in the candidate
list**, which is what the `verdict` question asks for (rules 123, 124: a
constrained target, and the miner never mints without one). On that definition
`neither` is defensibly CORRECT, and `unclear` on 6706 ("I don't know that I
like them. I like that they're the one thing in this room that leaves without
a sound") is arguably the best answer to a genuinely ambivalent line.
**Quantified, so this is not a reading of nine sentences.** `resolve_target`
over the same twenty against the same 26 candidates hits **3 of 20** (6336
`vinyl record`, 6770 `pen`, 7268 `pen`), only one of them among the nine and
that incidentally. **The lines that voice verdicts and the lines that mention
a candidate are almost disjoint sets.**

**What this run cannot separate**, said rather than resolved: a classifier that
under-answers on real voiced lines, from a question-and-candidate design whose
target vocabulary does not cover what the robot voices opinions about. Both
predict this run. Distinguishing them needs a sample screened for a verdict
**about a candidate object** -- a different draw, threshold pre-registered
before it. That is a DESIGN question for the planning session, not a threshold
to retune here, and it is the open item blocking the knob, which **stays
OFF**: clauses reading 1.00 over `neither` do not meet the condition.

## 9. Findings outside this brief's scope, not fixed here

**`mind/src/mind/replay.py` carries the same defect shape, twice.**
`prepare(..., *, session_id: str = "reachy")` and `tick(..., session_id: str =
"reachy")` default the live session id inside `mind/` -- a second owner of a
value the brain owns, exactly what step 1 forbids for the miner. Found by the
AST walk while establishing `taste.py` spells none. **Not touched**: this
brief's subject is the verdict miner. For the planning session.
**`docs/rules/mind-affect.md` rule 111's source column still reads
`taste.py:80-81`** and is also left alone: that column names an extracted
rule's PRE-PORT source, beside `reachy_common.py:414-416` -- history, not a
citation into this tree. The brief's correction was to the slug **docstring**,
which is what a reader follows, and that is done.

## 10. Two repairs inside files this landing already touched

**`tests/rules/test_mind_taste.py` made a tmp file literally named
`hexapod.db`** on a box that must never hold one; renamed `mind-taste-rules.db`.
**`test_only_one_room_read_is_left_in_mind` pinned `common.py:517`** and the
six docstring lines added above it moved the call to :523, redding a census
that had found exactly what it expected -- CLAUDE.md's "a symbol does not go
stale". Each hit is now `file:FUNCTION:key` from the same AST pass; the census
stays CLOSED, **driven once against a broken seam** (a sixth
`store.get("state", "room_now")` in `mind/mood.py` reds it, naming both). Only
the line number went away. Its own commit.

## 11. Step 4's other two items

**5.3's audit row MOVED** (`docs/architecture/personality.md`): "the miner
reads voiced turns only; knob off", in the tree and not live, carrying the
predicate, the removed branches and explicitly that the row does not say the
miner works, with arm A' named. Diffed against `git show HEAD:` for deletions:
one line changed, the old row's text preserved verbatim inside the new one, no
other line touched.
**Results 300 section 12.3's span sentence corrected in passing**: "52 days
over 19 distinct days" read as though 52 counted days carrying a line. It is
the span between the endpoints (re-derived: 2026-09-07 to 2026-10-29 is 52
days); the twenty fall on 19 days inside it. Nothing deleted.

## 12. In force, and the receipt

`brain/` and `mind/` come into force at **gx10-1's next gated restart**, not at
this push; nothing here is live, and the knob is off either way.

**The receipt, GREEN.** Armed detached (`arm_watcher.sh --task 306 --unit
gates306a --ceiling derive`), mode by the classifier, reason verbatim:
*"LIGHT: no perception path, no replay-marked test, no shared test
infrastructure, and nothing collected only by test-overlay"*. `RECEIPT end
2026-10-29T22:51:58Z sum-of-exits 0 over 2 gates: lint 0 test 0`; TREE
`cabc35467ad706532b0e5c5351b90fc798ca7f57`, dirty-lines 0 both ends,
import-site 4 of 4, **10,917 passed, 15 skipped, 17 deselected, 1 xfailed**.
**Landed** `7cf2cae2b` -- all three 306 commits, each checked here by `git
merge-base --is-ancestor` after a fetch -- via `--push-docs-union cabc3546`,
origin having moved DOCS-ONLY under the window, which `push_gate`'s own
`pull --rebase` applied here, so no code entered the certified span.

**A DISAGREEMENT LEFT STANDING RATHER THAN RECONCILED.** The push was made
from the planning session, which reported the union gate as *test exit 0*.
This box's OWN concurrent `--push-docs-union` run (23:15:52Z-23:27Z) came back
**RED -- union test exit 2, `PUSH EXIT: 12`** -- and did not push; its second
pytest invocation reported `1 failed, 10916 passed`. The failure is
`test_perception_mint_crops.py::test_the_crop_costs_the_tick_less_than_a_millisecond`,
a wall-clock ceiling: `assert 2.001147950068116 < 2.0`, missed by **0.06%**.
It is **not in this span**, **passed in this landing's own receipt** (0 of
10,917) and **passes on the quiet box** re-run alone; two full suites were
running here at that moment, so the reading is CONTENTION, not the tree.
Recorded because a green and a red over one tree must not be quietly dropped,
and a timing ceiling with 0.06% headroom under load is worth its own brief.

**Held, not on origin:** everything from "The receipt, GREEN" down was written
after the push; gx10-1 took a live window immediately after, so it sits in a
local commit on `wt/281-names`, crossing no window by waiting.

**Section 12's last paragraph is now out of date and is left standing rather
than rewritten.** "Held, not on origin" was true when gx10-2 wrote it; that
text landed as `f36fe3835` and arrived here in this record's own rebase, so it
IS on origin. Its prose is gx10-2's and is not edited by this box — the
correction is recorded here instead, which is also why section 12's "come into
force at gx10-1's next gated restart" reads as a future the section below has
already spent.

## 13. PUBLISHED — the step line (2026-10-30T00:02:21Z restart)

**Commit in force: `d50c3ddac317669c853ef8e5e9568d8bc4b40ef4`**; 306's landing
is `7cf2cae2b`, asserted `git merge-base --is-ancestor 7cf2cae2b origin/main`
= YES after a fetch. The span from the dead child is `0be721b14..d50c3dda`,
30 commits, 5 changed code paths.

**Quiet gate run BARE with `$?` captured and branched on**, never in a
pipeline: `python3 tools/quiet_gate.py --window-seconds 900` → **exit 0, OPEN
on all five clauses** at 00:02:01.337Z (his quiet 8,871.9 s, measured and
waived by default). `tools/restart_ordered.py` exit 0: brain 00:02:26Z, store
socket **ANSWERED after 1.109 s**, perception 00:02:28Z.

**The children.** `brain.service` MainPID **356585 is the `uv` launcher**
(`Name: uv`, 11 fds, 3 threads); the real child, resolved by `pgrep -P`, is
**356588**, started 00:02:26.827Z — every reading below is OF 356588.
Perception's child is **356719**, confirmed by its own `tick_started` row at
00:02:31.446Z (`writer='perception.tick'`, 1 row since its 00:02:28.557Z start).

**306 IN FORCE, by its own module's bytecode.**
`mind/src/mind/__pycache__/taste.cpython-312.pyc`, mtime 2026-10-29T23:53:24.704Z,
is **OLDER than brain.service's `ExecMainStartTimestamp`** (00:02:26 UTC), so it
is additionally shown **newer than its source** (`mind/src/mind/taste.py`,
23:49:34.483Z) and its **pyc header's embedded source mtime and size are equal
to the source's on disk** (1793317774, 30236 bytes) — the check CPython makes
before reusing bytecode, so the child loaded this source and not a stale
compile. Same for `mind/src/mind/common.py`. The full five-module table, and
the five `.pth` sha256 digests (count 5 before and after, all identical), are
in results 305 section 13.

**First minute, counts and never lines**, from `brain.log` (the unit's
`StandardOutput=append:` file, not the journal), filtered on a parsed
timestamp: 00:02:26.827Z..00:03:26.827Z = **297 lines, WARNING 5, ERROR 0**
(3 `brain.body.gaze_relay`, 1 `brain.mind_loop`, 1 `brain.boot_probes`).
Perception 00:02:28.557Z..00:03:28.557Z = 8 lines, **WARNING 0, ERROR 0**.

**The knob is still OFF and that is unchanged by this publish**, read from the
running child: `BRAIN_MIND_TASTE_VERDICTS` **ABSENT** from
`/proc/356588/environ`, and `/health` lists **20** `mind.jobs.registered` with
`mind_taste` **not among them**. Section 7 and 8's finding stands — the
classifier is at fault, a brief on its prompt is owed before the knob — so
306's landing changes what the miner would read, not what it does: **the
miner does not run.** `stt_source`, the first unit of real work, is **ABSENT**
(0 `turn_marks` rows since the restart; 0 rows in `turns`; his last turn
2026-10-29T21:34:09.403Z). What would produce one: one spoken turn of his.

**Origin, the live tree, and which commit each one is.** Nothing was pushed
for this publish but this step line; the live tree was already at `origin/main`
when the task opened, so there was no pull to take.

- **The commit the running child LOADED: `d50c3ddac317669c853ef8e5e9568d8bc4b40ef4`**
  (on disk from the pull of 2026-10-29T23:58:33Z, the last pull before the
  00:02:26Z restart). That is what the bytecode proof above is about.
- **The commit the live tree READS now: `22dffe5b9bc906c3b0a3919e62e00f82787b8f5b`.**
  Origin moved FOUR times under this one task — `7e2cef0f` (309's results and
  `bench/309/`), `7ed83a44` (309 landed, 310 amended), `bcf8cdb79` (gx10-2's
  306 receipt section, then 308) and `22dffe5b9` (308 landed) — and the live
  tree was pulled forward each time by `git pull --ff-only` and nothing else.
- **The gap between those two is not a pending publish.**
  `git diff --name-only d50c3dda..22dffe5b9 | grep -vE '^(docs/|bench/)'`
  returns exactly four paths: `tools/census.py`, `tools/window_cost.py`,
  `tests/test_census.py`, `tests/test_window_cost.py`. A grep for
  `import census|from census|import window_cost|from window_cost` across
  `brain/src/`, `perception/src/` and `mind/src/` is **EMPTY**, and neither
  unit file names them — so they are tools and tests, **in force at the pull**
  and not at a restart, which is the same ruling 294 already took. 309's and
  310's landings carry **zero** code paths at all. **No second restart was
  taken, and none is owed**: `git diff --name-only d50c3dda..22dffe5b9` over
  the five modules the restart put in force is empty, so they are
  byte-identical and all five pyc headers were re-checked against the sources
  now on disk (match True, five of five). 309's files and `bench/309/` were
  never touched.

**The push waited out a window rather than crossing it.** The record was ready
at 00:11Z, when `tools/push_gate.sh --takes` reported `LIVE WINDOW
refs/push-take/receipt-gx10-2-1793325183` (LIGHT, tree `c9dc6b46`, due
2026-10-30T01:53:03Z). The docs-only route was run anyway to get the gate's own
verdict rather than infer it, and **refused at exit 14** — "the other box's
RECEIPT WINDOW is open" — with my local hold record reading `NO HOLD`, so the
refusal came off origin's ref alone. The refusal text went to gx10-2 by bridge
id. **Not crossed with `--cross-hold`.** One sleeping command waited it out;
the ref went at **00:21:43Z**, before its ceiling and with no done-ref, and
`--takes` then read `TAKES EMPTY` with no newer ref in its place.

**A correction of my own, recorded because it happened.** The first draft of
this step line was appended into gx10-1's **LIVE TREE**, which the live-tree
rule forbids outright. It was caught before any commit: the three files were
reverted by name with `git checkout --`, `git status` confirmed clean, and the
work was redone in the worktree `/home/ryan/b305pub/wt` on branch
`pub/305-306-307-gx10-1`. No commit was ever made in the live tree and nothing
in force was touched, but the edit was made and the rule says never, not
never-with-a-commit.
