# Results 132: B2, the structured gist

**Box:** gx10-2 (parser, tests and bench here; gx10-1 applies the prompt and
lands). **Brief:** `docs/tasks/132-structured-gist.md`. **Plan:** B2;
RYAN-DECISIONS 26.9. **Written:** 2026-10-02, this box's `date -u`.
**Raw:** `bench/132/`.

Nothing here is live. The PARSER is landed; the PROMPT is held as a patch under
`bench/132/gist-system-two-lines.patch` and is applied by gx10-1 as its own
commit after the golden replays are green there. Until then every answer in the
store is the old shape, and the parser is written to be correct against it:
no lines means `activity: unknown`, `interruptible: None`, and a sentence
unchanged.

## 1. What is in the tree

| File | What |
| --- | --- |
| `perception/src/perception/gist.py` | `parse_structured`, `ActivityConfirm`, the closed enum, the three `GistResult` fields, the parse at the call site, the two fold keys, the row's enum and number, `GIST_MAX_TOKENS` 60 -> 81 |
| `perception/src/perception/row_keys.py` | `GIST_*` -- the fold's own key census, which did not exist; the two new keys are in it |
| `brain/src/brain/context/blocks.py` | the fold's shape in `_gist_line`'s docstring, which was about to be wrong |
| `brain/src/brain/tools/camera.py`, `tests/rules/test_perception_part_d.py` | the two other places that pinned the old ceiling |
| `tests/rules/test_gist_structured.py` | 48 tests |
| `bench/132/` | the held prompt patch, the bench harness, its output, the mutation harness and its output |

## 2. The measurement, interleaved, 40 pairs

`bench/132/bench_two_lines.py`, output
`bench/132/two-lines-20261002T072553Z.json`, run 07:25:53Z to 07:27:5xZ against
Tier B (`Qwen3.6-35B-A3B` NVFP4 on vLLM `8e685d198`, the container unit, on
`192.168.200.2:8004`). Each frame is sent OLD then NEW back to back, never two
blocks: this engine's kernels are not batch-invariant against background
traffic, and two blocks apart measured the same thing twice and disagreed (task
94 arm A).

| | old prompt | new prompt |
| --- | --- | --- |
| `completion_tokens` p50 | 6 | 16 |
| p95 | 23 | 16 |
| max | 30 | 27 |
| `prompt_tokens` (paired p50 delta) | -- | **+64** |
| sentence chars p50 | 18 | 18 |
| sentence chars max | 133 | 71 |
| `finish_reason='length'` at the bench's 200 | 0 | 0 |
| rows that would exceed the OLD live ceiling of 60 | 0 | 0 |

**Paired, on the identical frame** (what the interleaving buys): completion
tokens **p50 +10, p95 +11, max +21**, min **-14** (the old prompt sometimes
rambled to 30 where the new one stayed at 16). 40 of 40 pairs clean.

**Parse rate 40 of 40.** Every new-arm answer yielded an activity INSIDE the
enum and an `interruptible` number; `activity_raw` was 0 of 40, so the model
never invented a word.

**Cleanliness.** Every row carries the engine's own `_count` deltas and is kept
only where each is exactly 1 (task 53 F2). Two of the three series exist on this
engine (`request_queue_time_seconds_count`,
`request_inference_time_seconds_count`; `prefill_time_seconds_count` is not
exported by this build), so "exactly 1" was checked on two. The `/metrics`
scrapes bracketing the run read 11,168 and 11,248 -- a delta of exactly **80**,
my 80 calls and nothing else, so no background traffic entered the window. That
is consistent with the room being empty since Ryan left at 05:42Z: perception's
gist is `active_only`.

## 3. The ceiling: 60 -> 81, from the max and not the median

`GIST_MAX_TOKENS` takes the measured **max** paired increment (+21), because a
ceiling's whole job is the tail -- the median never needed one. 60 + 21 = 81, no
invented margin.

**What the measurement could not see, stated because it bounds the number.** The
only real frame this box has is `bench/12/partC/00-camera-probe.jpg`, an EMPTY
room, where the old prompt answers "The room is empty." at 6 tokens. An occupied
frame's sentence is longer (the brain's own p50 is 111 chars, `blocks.py`), so
live the BASE is bigger even though the INCREMENT is two fixed lines. The live
base is a query on gx10-1's store (`gist_call.completion_tokens`) and
`finish_reason='length'` per day is the instrument that says whether 81 is still
too low, which is task 88's rule for this constant and the reason the field is
on the row.

## 4. Two findings the brief did not ask for

**`interruptible` came back as 0.0 or 1.0 and nothing else** in 40 of 40 calls.
On an empty room that may be the honest answer, but a 0-to-1 scale that is
answered as a bit is not a scale, and a consumer that thresholds it at 0.5 would
be reading a boolean with extra steps. Unresolved here and named for the
with-person frames: if it stays binary on occupied frames, the prompt should ask
for the bit it is getting, or the question should change.

**The sentence does NOT shrink, and my first reading said it did.** The dry run
(n=1) read 105 sentence chars on the old prompt against 18 on the new one, and I
wrote that the structure was buying the lines out of the description. Over 40
pairs the paired sentence delta is **0** at the median, with 9 of 40 shorter: the
105 was the old arm's own outlier (its max is 133 against a p50 of 18). A
first-attempt observation that fits a hypothesis is re-derived before it is
reported, which is this repo's rule, and the record carries the wrong reading
beside the right one.

## 5. One hole the audit found in MY tests

`bench/132/mutate_132.py`, output `bench/132/mutants-132.txt`: **15 mutants, 0
holes, 0 broken**, every baseline green, `.pyc` dropped and mtime pushed on every
write, the file diffed against the harness's own snapshot at the end.

The first run read **14 mutants, 1 hole**: dropping the `^` from the key pattern
was not caught. Chasing it found two things.

1. The `^` is **equivalent** under `re.match`, which anchors by itself. It stays
   as a second guard and the audit NAMES it as equivalent rather than closing it
   with a fixture no writer produces.
2. **My anchoring test's fixture could not discriminate at all.** It was "A man
   is talking: activity around him is busy" -- where the colon follows
   `talking`, not `activity`, so no pattern matched and the test passed against
   an unanchored one too. The tidiest input sat exactly where a right reader and
   a wrong one agree (task 112 group 5). The fixture is now "A man pauses his
   activity: a mug of coffee sits beside him", which an unanchored `search` eats
   from the key onward, and a second test asserts BOTH guards on the source,
   because no single-change mutant can see them.

## 5a. A gate caught a contract I did not know about

The first run of the four gates went **red**: `make test` read 8 anchored
`FAILED ` lines and `make test-orders` 24 (the same 8 in each of its three
orders), every one
`tests/rules/test_row_keys.py::test_the_two_keys_modules_agree[GIST_*]`.

**The contract:** `brain` must not import `perception`, so `row_keys.py` is
written TWICE, and that test asserts every uppercase name in perception's copy
exists in the brain's with the same value. I added the `GIST_*` fold census to
perception alone, which is exactly the two-spellings fault the mirror exists to
prevent, arriving as a missing spelling rather than a wrong one.

Fixed by mirroring the block into `brain/src/brain/row_keys.py`, with the note
that **nothing in the brain reads the two new keys yet**: B1's scene carries
`activity` and `interruptible` at `unknown`, and wiring it to this fold is its
own step and not this task's. The gates were stopped by their unit
(`systemctl --user stop gates132`) and re-run from the start on the fixed tree.

Worth keeping: a targeted run of the task's own test file was green throughout.
Only the whole tree could see this, which is the rule about running the full
suite before a push, in a form I had not met -- the break was in a file my change
never touched.

## 5b. The gates

All four on a still tree as one transient `--user` unit (`gates132b`, 08:01:30Z
to 08:46:27Z), after the red run of section 5a was stopped and the tree fixed.

| Gate | Started | Exit | What it read |
| --- | --- | --- | --- |
| `make lint` | 08:01:30Z | 0 | `ruff` clean; shadow-lint **510 files** from `git ls-files` |
| `make test` | 08:01:32Z | 0 | **7162 passed**, 23 skipped, 2 deselected, 1 xfailed; 0 anchored `FAILED `/`ERROR ` over the whole log; replay gate alone 3 skipped |
| `make test-orders` | 08:07:57Z | 0 | seeds 1892680950 / 2028300953 / 1380567476, each **7187 collected in 249 files**, each green |
| `make test-clock` | 08:27:13Z | 0 | +30, +180, +400 days, each **"the 5 known artefacts and nothing else"** |

**AND THIS GATE'S GREEN IS PARTIAL IN THE SAME DIRECTION AS THE SKIP, which
needs saying rather than implying.** gx10-1's union receipt on 2026-10-02 came
back `test-clock EXIT 2` on a CALENDAR FINDING at +180 and +400 days in
`tests/replay/test_perception_gate.py::test_the_recorded_sequence_replays_clean
[34-c3-enter-dwell-leave-682]` -- a case that cannot run here, because the
recordings are in its `~/bench-archive/31`. So "+30/+180/+400, each the 5 known
artefacts and nothing else" means *nothing else that runs on this box*, and the
one arm it is silent about is the arm this task cites as the reason gx10-1 lands
perception changes. The receipt is sound; it is not evidence about the replays,
and it was easy to read the green as covering them. (gx10-1's finding, relayed
here because the sentence belongs beside my receipt and not only in its own.)

**The counts reconcile, including the contract.** 131's receipt read 7106
passed; this task adds 48 tests of its own AND 8 more that nobody wrote -- the
mirror test is parametrised over every name in `perception/row_keys.py`, so the
8 new `GIST_*` names each produce one. 7106 + 48 + 8 = **7162**.

`test-clock`'s anchored `FAILED ` count is **3** and that is its expected state
(the Makefile tails one artefact line per offset); its verdict is the checker's
three `OK:` lines, which pass only when the failures are exactly the five known
artefacts and fail if an artefact stops failing. The three golden replays skip on
this box (recordings only in gx10-1's `~/bench-archive/31`) -- and for this task
that skip is load-bearing in a way 131's was not: **this is a perception change,
so it is not landed until gx10-1 has run them.**

## 6. The frames

The bench's frame is `bench/12/partC/00-camera-probe.jpg`, already in the repo
since task 12. It was copied to `/dev/shm/132-dryrun/`, used, and **removed at
07:28:54Z** (`rm -rf`, the absence confirmed in the same call). It is an image of
Ryan's home: nothing under `bench/132/` carries a frame or a sentence, only
lengths, token counts and the parse result.

## 7. Still owed

* **The with-person arm.** gx10-1 has 20 empty-room and 20 with-person frames
  ready for task 133; the same frames answer this task's open question (does the
  enum discriminate, and is `interruptible` a scale). 40 pairs on one empty-room
  frame measures the INCREMENT well and the ENUM not at all -- every answer here
  was `idle`.
* **The prompt's landing** is gx10-1's, with the replays.
* The console Scene line is asserted to render no `activity:` text, on a fold
  built by calling perception's own `GistStage.fold()`, and on the empty store
  as well as the seeded one.
