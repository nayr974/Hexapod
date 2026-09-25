# Results 110: the robot's own last line is the least salient thing in its prompt

Brief: `docs/tasks/110-last-line-salience.md`. Two boxes: gx10-1 reads the
rows, seals the classifier and runs the bench; gx10-2 builds the candidates.

**This file holds gx10-2's BUILD record only** (Part B.1, B.2, B.5, and the
read that ruled B.3 out for now). A.1's sealed classifier and every bench arm
are gx10-1's and are not here; a section below with no numbers is a section
whose work is the other box's, not a section whose work is missing.

Every candidate is behind its own knob, **default off in code**. Nothing in
this file has been on in front of Ryan; the landing and the live arm are
gx10-1's, at a gated restart.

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
