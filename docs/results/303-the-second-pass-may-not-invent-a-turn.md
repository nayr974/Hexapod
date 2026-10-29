# 303: the second pass may not invent a turn; the clip gets a left bound without a VAD edge; the console shows who was bound

Box **gx10-2**, 2026-10-29. Brief `docs/tasks/303-the-second-pass-may-not-invent-a-turn.md`.
Serves `docs/architecture/personality.md` sections **2.5** (Hearing) and **11**
(the console); both audit rows moved, 2.5's prose untouched. Raw material under
`bench/303/`. Third person. Steps 1, 2, 3 and 5 are gx10-2's; **step 4 is
gx10-1's** and its section is below this one, written by that box.

Sites are cited **by symbol**: the gateway is under concurrent edit.
## 0. The verdict, one line each

1. **No turn from nothing.** No streaming text AND a clip VAD peak under threshold: `transcribe` makes **no request at all** and commits nothing — one `turn_marks` row, `stt_source: second_pass_no_speech` with a `second_pass_reason`, no `turns` row.
2. **A left bound without a VAD edge.** `UtteranceBuffer.seal` names which of **three** bounds a clip got and applies `MAX_NO_ONSET_CLIP_S` (10.0 s) where it can; `second_pass_lead_s` is written there too.
3. **The console renders the binding** — bound name, else raw tag, else `untagged`; `you` is reserved for `source='web'`.
4. **302 predicted the fix would add a fourth predicate to `_emit_final`. It did not**, and that pin is still green. Section 4.

## 1. No turn from nothing

### 1.1 The rule, and why it is two terms and not one

`transcribe` gained one branch, above the request and below `not pcm`:

    n_stream == 0 and peak_prob is not None and peak_prob < vad_threshold

Both halves are required. Streaming text present means the streaming model
heard words, and results 301 part 6 established that the other 15 second-pass
rows in his window all had some, so the refusal costs a real short reply
nothing. A peak at or over threshold means the VAD heard energy — and its own
open is `prob >= threshold`, so the refusal must not fire where the VAD would
have opened; the boundary is driven.

**THE THIRD TERM IS AN OBSERVABILITY TEST AND IT IS THE ONE A TWO-CASE FIX
GETS WRONG.** `peak_prob is None` means the VAD scored **no frame** over this
clip — no model, no onnxruntime, a socket that fed none: the subject not
observed, not a reading of zero. Reading it as zero would make a VAD-less build
refuse every turn it ever heard. `second_pass_vad_peak` is `None` there, never
0.0.

### 1.2 Where the measure came from

Results 302 section 4 found no measure of speech on a clip at all: "a second of digital silence reads exactly as a second of his voice". This landing pays that cost. Three slots were added — `_vad_frames`, `peak_prob`, `bound` — fed from `vad.on_frame`, **the same tap `cut.CutTap.note` already sat on**, because the per-window probability exists nowhere else and must come from the same 512 samples. The slot is single, so `session.__init__` now assigns `self._note_vad_frame`, which calls the cut tap first and unconditionally. The added audio-path cost is a counter and a compare.

The peak is over the **buffer's span**, which contains the clip, so it can describe a window the onset trim dropped. That direction is deliberate: a peak under threshold over the wider span proves the narrower clip was under it too, and a peak over threshold from dropped audio can only make the gateway commit, never refuse.

### 1.3 The pre-fix reproduction

`bench/303/prefix_reproduction.py` loads the **committed pre-fix text** of
`second_pass.py` with `git show` and imports it under a private name — not a
re-implementation, not a mutation, nothing written to the tree — and runs the
fixture and a control through both. Output in `bench/303/prefix-reproduction.txt`:

| arm | code | stream | peak | `stt_source` | text | `has_speech` | turn? |
|---|---|---|---|---|---|---|---|
| fixture | pre-fix | 0 | 0.0018 | `second_pass` | `'Thank you.'` | True | **YES** |
| fixture | fixed | 0 | 0.0018 | `second_pass_no_speech` | `''` | False | no |
| control | pre-fix | 9 | 0.9972 | `second_pass` | `'Thank you.'` | True | YES |
| control | fixed | 9 | 0.9972 | `second_pass` | `'Thank you.'` | True | YES |

The fixture is results 301's 18:40:25.984Z row field for field: `streaming_chars`
0, an empty partial, 2.944 s of clip, VAD peak **0.0018** against its **0.5**
threshold (its own `turn_cut` row, 18:40:25.740Z), 113 ms after the
18:40:22.706Z unmute. The control is the same two words spoken, with his real
18:40:27.907Z peak. The verdict column is the gateway's own `has_speech`.

### 1.4 What the capture leaves behind, end to end

`test_the_capture_ends_with_one_countable_row_and_no_turn` drives `_emit_final`
with the fixture and a `_post` double that **raises if called**. No
`chat.send`; one `turn_marks` row with `stt_source` `second_pass_no_speech`,
`second_pass_reason` `no_streaming_text_and_vad_under_threshold`,
`streaming_chars` 0, `second_pass_vad_peak` 0.0018, `second_pass_clip_s` 2.944,
`second_pass_bound` `no_onset`; and one `turn_null_run` row with gate
`gateway:no-speech`.

**The order was not changed.** Results 302 pinned that `_maybe_second_pass`
runs above `has_speech`. It still does. What changed is that the answer is not
written over the streaming final, so that guard — which was always there — has
an empty string to judge.

### 1.5 The 291 question, and the open edge

Results 291 section 4.3 (relayed mid-task): his real 18:40:27.981Z utterance
(`r253a58b883fe`) has **zero** `turn_marks` and `tts_trace` rows all-time,
because the 18:40:27.886Z row carries the PHANTOM's reply run `r2c6005d2de5a`
together with that real clip's fields (2.176 s, 21 chars). So "suppress the
phantom" had to be checked for whether it **drops** the next capture's row
rather than returning it.

**It does not, and the mechanism is not obvious.** A *submitted* turn does not
write its row in `_emit_final`: the row is written by `_finish_turn` when that
turn's **reply** ends. The phantom's reply was still open when the real final
arrived, so the real capture's `_maybe_second_pass` set `self._stt_source` and
the phantom's `_finish_turn` **took** it. A *refused* capture closes inside
`_emit_final`, writes its own block to its own row and leaves `_stt_source`
None, with no open reply to inherit anything.
`test_a_refused_capture_does_not_swallow_the_next_turn_s_marks` drives the
sequence: two captures, two rows, each with its own numbers, and
`assert s._stt_source is None` between them is the whole of the answer.

**OPEN EDGE, NAMED PLAINLY.** This landing does not settle the run-id
attribution. `_finish_turn` takes `run_id` from `self._turn_run_id`, so a
phantom that still *submitted* would still swallow; that is 291's territory.
303 removes the occasion, not the mechanism.

## 2. A left bound that does not need a VAD edge

### 2.1 Three states, because there are three

`UtteranceBuffer.seal(max_no_onset_s=MAX_NO_ONSET_CLIP_S)` runs once per final,
**above** the read of `lead_s`/`seconds` and above `take` — it drops bytes, so it
moves both; the order is pinned from the AST.

| `second_pass_bound` | when | what happens |
|---|---|---|
| `onset` | `mark_onset` ran | 297's trim, **unchanged** |
| `no_onset` | the VAD scored frames and never opened | the last 10.0 s before the final; `lead_s` records the drop |
| `unclassified` | the VAD scored **no** frame | nothing trimmed, the pre-297 behaviour stands |

`truncated` is **not** cleared by `seal`, unlike `mark_onset`: there the onset
said where the utterance began, so the cap's drop was provably outside it. Here
nothing says that.

### 2.2 The constant: the query, the n, and what it does not rest on

`bench/303/derive_bound.py` prints the query and the n;
`bench/303/bound-derivation.txt` is its output. The population is results 301's
own, read from `bench/301/301-reads.txt` — **gx10-2 has no store and must never
have one**, so no live read was taken here.

    SELECT ts, json_extract(json,'$.second_pass_clip_s')  AS clip_s,
               json_extract(json,'$.second_pass_lead_s')  AS lead_s,
               json_extract(json,'$.second_pass_truncated') AS trunc,
               json_extract(json,'$.streaming_chars')     AS str_ch
     FROM ledger WHERE source='gateway'
       AND json_extract(json,'$.event')='turn_marks'
       AND json_extract(json,'$.reason')='final'
       AND json_type(json,'$.second_pass_clip_s') IS NOT NULL
     ORDER BY ts;

All-time control, same source and event, grouped by `json_type`: **real 16,
null 16, key absent 13,715** — the 297 fields landed on 2026-10-29, so **16 is
the whole population**, not a window of it.

**THE POPULATION THAT WOULD SIZE THE CONSTANT IS n = 2 AND IT CANNOT.** Real
speech with no onset (`trunc` 1, `lead_s` 0.0, `str_ch` > 0) is two rows —
18:51:26.052Z and 18:56:46.118Z — and **both sit at the 60 s cap**, so their
speech length is not recoverable from the row.

**WHAT THE CONSTANT RESTS ON INSTEAD.** The only measured clip-length
distribution the rows carry: real speech with an onset-bounded clip, **n = 13**,
lengths 1.204 / 1.652 / 1.908 / 2.1 / 2.132 / 2.176 / 2.26 / 2.292 / 2.388 /
2.708 / 2.752 / 2.868 / **3.348** s, each including `ONSET_PRE_ROLL_S` 0.5, so
the longest utterance *body* measured is 2.848 s. **`MAX_NO_ONSET_CLIP_S` =
10.0 s is three times that maximum: a margin, not a bound.**

**THE COST IS NAMED, NOT ELIMINATED.** An utterance longer than 10.0 s that the
VAD never opened on would be clipped at the head. The record holds no such row,
and `MAX_BUFFER_S`'s note puts Ryan's longest recorded turn at 35.3 s of audio —
above this bound. The case is **narrowed**, not argued away: the bound applies
only where the VAD was observed to run and never opened, itself evidence
against a long utterance, and a build that scored no frame is `unclassified`.

**AND A CAVEAT THE DERIVATION PRINTS.** On today's rows `lead_s` 0.0 with
`trunc` 0 is ambiguous — both "the onset marked and found nothing in front" and
"no onset ever marked and the cap never bit". The fixture row is the second and
`derive_bound.py`'s classifier would read it as the first; it is excluded only
because `str_ch` is 0, and two of population 2's 13 rows carry that signature. `second_pass_bound` ends the ambiguity, which is why gx10-1's
after-read needs no inference.

### 2.3 297's fixtures

`test_a_clip_with_an_onset_is_unchanged_by_this_landing` drives a 30 s
onset-bounded clip — far past the new bound — and asserts 297's trim untouched.
`test_the_no_onset_bound_keeps_the_tail_and_not_the_head` asserts the **bytes**:
a bound that kept the wrong end would pass every length assertion and hand the
engine the room instead of the words.

## 3. The console renders the binding

`turn/binder.py` gains `label_for(store, speaker, speaker_epoch, turn_seq)` —
the bound name from `<epoch>:<turn_seq>:<speaker_N>`, else the raw tag, else
`None`, never raising. **It is the one owner, and `RunEngine.label_for` now
delegates to it in a single line** (pinned from the AST): a second speller is
how two renderers come to disagree, and the resolution already existed —
results 301 shows `speaker_bindings` holding `Ryan` at 0.982 for the very turn
the console labelled `speaker_1`.

`console/events.py:with_speaker_label` puts `speaker_label` on every **user**
row — present and null when there is no tag, so the page never branches on a
row's vintage — called from both row sources: `/api/turns` and `store_tap`'s
`turn` event. One function, so a turn drawn live and the same turn after a
reload cannot carry different names. The row is **copied**, never mutated.

The chooser is now a named method:

    userLabel(row) {
      if (row.source === "web") return "you";
      return row.speaker_label || row.speaker || "untagged";
    },

**THE RENDERER IS PINNED AS SOURCE, AND WHY.** There is no JavaScript engine on
this box — re-checked on this venv: no `quickjs`, `dukpy`, `js2py`,
`py_mini_racer` or `STPyV8` — the same absence section 11's own 191 clause
records as "THE FIRST LOOK IS STILL OWED". A Python re-implementation would be
a second speller agreeing with itself, so the chooser is pinned whole as text
and the three rows the brief names (bound, tagged-unbound, untagged voice) are
driven through the **real server-side resolution** that feeds it. They land on
`Ryan`, `speaker_2`, `untagged` — none of them `you`. gx10-1's publish is the
first execution.

## 4. 302's tests: which fuses blew, and one that did not

All 23 of 302's pinning tests are kept. **Four blew and were flipped; three
more were amended because they stayed green while describing something else.**

| 302 test | blew? | why, and what it pins now |
|---|---|---|
| `test_the_clip_buffer_holds_no_measure_of_speech_at_all` | **RED** | `__slots__` was five, is eight. 302 priced this ("a speech test cannot be written from what the buffer carries"); 303 paid it. Now pins that the **bytes** still carry nothing — the measure is beside the audio, which is why `peak_prob` can be `None` |
| `test_nothing_on_the_second_pass_path_asks_whether_there_was_speech` | **RED** | the central fuse: seven branch conditions became ten, two of them speech questions. Now pins exactly one weighing the peak against a threshold, exactly one asking whether it was measured, the other six still naming no energy quantity |
| `test_transcribe_never_compares_the_two_char_counts` | **RED** | `n_stream` was read five times, all arguments; it is read seven and **one is a test**. The half that still stands — the two char counts are still never weighed against each other — is kept and the single `Compare` is pinned |
| `test_the_console_has_exactly_one_user_label_chooser_and_it_is_a_fallback` | **RED** | both halves. The fallback was `"you"` and is `"untagged"`; the resolved name was absent and is read first. Still pins one chooser, still a fallback |
| `test_a_silent_clip_and_an_empty_streaming_final_still_become_a_turn` | green | **a change of subject, not of verdict**: with no `peak_prob` passed it is now the *unmeasured* case. A second arm with the fixture's own peak commits nothing |
| `test_a_phantom_final_and_a_real_short_reply_leave_identical_evidence` | green | still true **with** streaming text — the second pass still never weighs its answer. A second arm with it empty, the case the phantom was in, separates them on `reason` |
| `test_without_an_onset_the_clip_is_everything_since_the_previous_final` | green | `take` alone is unchanged, but production calls `seal` first. Amended to assert `BOUND_UNCLASSIFIED` — the one case 303 deliberately left alone |
| `test_exactly_three_predicates_stand_between_a_final_and_a_chat_send` | **green, and that is the finding** | 302 wrote "a fourth term — the natural shape of the fix — reds this test and names itself". **303 added no term**: it returns the empty streaming final instead of the invention, so the guard already there does the refusing. A fix needing no new predicate is smaller than one that does, and the before-picture showed it |
| `test_mark_onset_has_exactly_one_production_call_site`, `test_the_buffer_is_taken_before_the_flag_is_consulted` | green | still one onset site (`seal` is not a second one) and the take is still above the flag |

## 5. The record

Three row keys added, declared in `brain/row_keys.py`, written by
`build_turn_marks_row` and present-and-null on every row:
`second_pass_reason`, `second_pass_vad_peak`, `second_pass_bound`. One new
`stt_source` value, `second_pass_no_speech`, so the refusal is a `GROUP BY`
and not a parse. `second_pass_vad_peak` is `None` and never 0.0 when the VAD
scored nothing — the distinction the refusal turns on.

Audit rows moved: **2.5**'s second-pass row and **11**'s console row, both marked IN THE TREE and NOT YET LIVE, plus the dated paragraph at the head of section 14. 2.5's prose is the planning session's and was not edited.

## 6. What gx10-1's publish is owed

The brief's step 4, at the one gated restart carrying 300 and 303: `stt_source: second_pass_no_speech` rows (count, with the all-time control); any second-pass turn with `streaming_chars` 0 after the restart (**must be 0**, with the all-time control); clips at the cap since the restart (**must be 0** among turns whose `second_pass_bound` is `no_onset` — now a read and no longer an inference); and the console's label on his next voice turn. Results 301's 16-row table re-run as the after-read over the same filter.

Two notes. The gateway-side proof of "no turn" is the `has_speech` branch and an **empty `final` frame**; on the deployed `drive=0` socket the Pi decides whether a transcript becomes a turn, and that it refuses an empty one is gx10-1's to confirm on the first row. The run-id attribution of section 1.5 is untouched.

## 7. Constraints kept

Worktree only; no live service touched; nothing spoken, played or unmuted; the STT key never printed, read or put on a command line. No store was opened — gx10-2 has no `hexapod.db` and every population here comes from `bench/301/`. All tests are `not live` and none opens a socket, calls a model or needs the GPU. **Origin had moved twice** when this work started (`c83b204b0` then `c4dbb2549`, both docs-only, `a9e4e393b` an ancestor of both) and a third time before the arm; the worktree was fast-forwarded each time.

### 7.1 The calendar, since the receipt fell LIGHT

A LIGHT green is absent about the calendar, not clean. Audited rather than assumed: `grep` over both changed test files finds **one** date literal, in a module docstring, and the only clock call is `time.monotonic()` — monotonic, not calendar — standing in for `_on_final`'s own line. Both files were then run under `pytest_clock_shift` at **+30, +180 and +400 days**: 40 passed at each (`bench/303/clock-shift.txt`). The whole-suite `make test-clock` was not run; what is proven is the change, at the shape's own three offsets.

## 8. The receipt

Unit `gates303a`, armed detached with a per-run archive directory, ceiling
DERIVED 6177 s. **The mode is the classifier's; its reason line, quoted:**

    mode: LIGHT
    reason: LIGHT: no perception path, no replay-marked test, no shared test
            infrastructure, and nothing collected only by test-overlay
    span: 18 path(s) (origin/main..HEAD)

`RECEIPT end 2026-10-29T20:23:05Z sum-of-exits 0 over 2 gates: lint 0 test 0`,
HEAD `ceea84395`, **tree `49403190bc3043c3b7e773b40deae3210af3b379`**,
dirty-lines 0 either side, `import-site: 4 of 4 resolved inside` the worktree,
census foreign=0 at every edge, MIDGATE PASS on attempt 2 so the bracket zeros
are readings. Suite **10,897 passed, 15 skipped, 17 deselected, 1 xfailed**;
the live set is out of scope by count and the replay set is
collected-and-not-run under LIGHT, both named by the gate. Per-file after the
suite: 302's file 23 passed, 303's 17 passed. NVRM 0 in-window against 2
kernel lines, 2,465 since boot by the same mechanism.

Take ref `refs/push-take/receipt-gx10-2-1793310977`, due 21:54:17Z, announced
to both sessions by bridge id once armed. Pushed as soon as green: **ON ORIGIN
`ceea843956aceecaf8f92977ad774efbc9f1caaa` at 2026-10-29T20:23:52Z**, window
released 90 minutes early, no take ref left on origin. Origin moved a **third**
time between precheck and arm (`cdd87e4c8`, docs-only); `arm_watcher.sh`
refused the arm, the worktree was rebased, the precheck re-taken on the new
tree and the window armed again — the edge that refusal exists for.

---

## gx10-1, step 4: the publish

*(gx10-1's section; left for that box.)*
