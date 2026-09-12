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

**These coefficients are fitted on data that predates the tag fix and are biased in
a known direction (noted 2026-09-11T19:35Z).** If tag text is spoken, it adds audio
without adding recorded characters, so `a` and `b` are inflated, the fit
**over-predicts** audio per character, and a floor inverted from it **under-asks**.
Decontaminating raises the requirement rather than lowering it, so the 37-character
floor errs safe under both fits — but it is "correct by construction given a biased
fit", not "given the fit". The 178 ms clause-0 intercept difference may itself be
partly the defect rather than prosody, since clause 0 is where `[EMOTION:…]` appears
and clauses 1+ are mostly where tags are not. gx10-2's six clause-0 outliers split
+2.82 sd (tag-bearing, n=4) against +1.61 sd (clean, n=2). **Refit with tag-bearing
clauses excluded before quoting these again.**

**A second contamination, in the OPPOSITE direction (added 2026-09-11T19:43Z).**
Clause rows are written for work that was never performed. Across the ledger's
history **32 clauses carry zero audio**, one of them 117 characters — and every one
sits in a row whose terminal `reason` is `tts_cancel` (29) or `closed` (3), never
`audio_end`. They are cancelled turns, not silent speech.

Truncation is the part that touches the fit. Today: of 898 clauses, 795 are in
`audio_end` rows and **14 are incomplete** — `t_end_ms` unset, audio cut off
mid-clause. Median audio per character runs **69.8 ms** in `closed` rows against
**74.0 ms** in `audio_end` ones. The fit took **833**, and since only 795 clean
clauses exist, **at least 38 came from rows that did not end in `audio_end`.**
Truncated clauses carry less audio than their characters earned, so they bias `a`
and `b` **down**, the fit **under**-predicts, and a floor inverted from it
**over**-asks.

**So the two biases oppose each other and neither is quantified**: tag text pushes
the floor to under-ask, truncation pushes it to over-ask. The earlier claim that 37
is conservative "under both fits" rested on the tag bias alone and does not survive
this — the margin is unestablished in *direction*, not merely in size. A refit must
exclude both: clauses whose reconstruction contains `[`, and clauses with `t_end_ms`
unset. The second filter is available now and needs no text.

**The engine has a minimum emission, and it explains the 160 ms spike.** 138 clauses
measure exactly 7,680 bytes — 160.0 ms — and **136 of them are 1-character clauses
delivered in exactly one chunk**. Chunk sizes elsewhere are 14,474 / 16,246 / 30,720,
so 7,680 is not the generic chunk: it is the floor a minimal input produces. The
affine model predicts 758 ms at one character against a measured median of 160. **Its
low end is extrapolation**, and nothing below about five characters should be read
off it. gx10-2 found the spike in the export and declined to multiply by the
intercept until it had checked it.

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

## The live arm, and the rule the whole day was circling

The coupled change (`d764e1a`) went live at 18:48:52Z with `BRAIN_FIRST_CLAUSE_MIN_S=2.0`
deriving a **37-character** floor and the session knob unset. Three elicit runs
through the stand-in speaker on `bench19-speak`, 18:51:30Z–18:54:29Z:

| run | raw | spoken (engine) | **speaker clause 0** | audio | slack |
|---|---:|---:|---:|---:|---:|
| `r8c74dd10464e` | 114 | 94 | **39** | 4,000 ms | −800.9 |
| `r0a69ee7a339b` | 68 | 48 | **67** | 6,160 ms | −1,393.3 |
| `rc6c907da4b13` | 82 | 63 | **15** | 3,120 ms | −521.5 |

**Against the two criteria as written, three of three pass. Against the thing the
floor actually guarantees, two of three.**

### Three layers, and every criterion today was anchored short of the last one

| layer | field | owner | tonight |
|---|---|---|---|
| raw model text | `first_clause_chars` | engine | 114 / 68 / 82 |
| after `parse_tags` | `first_clause_spoken_chars` | engine | 94 / 48 / 63 |
| **what the speaker received** | `tts_trace` clause 0 — **a count, no text** | **speaker** | 39 / 67 / **15** |

The tag criterion reads **row 2**. The floor's guarantee lives in **row 3**. Today
closed the gap between rows 1 and 2 and left the gap between 2 and 3 — *the same
class of error, one layer further in*, with the new column on the wrong side of the
remaining boundary. Run 3 reads 63 where the speaker got 15, and the check passes.

**Every criterion written today was anchored one layer short of the consumer**, and
each correction moved it one layer closer and stopped:

* `decode_pacing` instead of `tts_trace` — caught before it produced a green result;
* the engine's cut instead of the speaker's — this arm;
* raw characters instead of spoken — the coupled change;
* audio against a design target instead of the margin — caught before the arm ran.

**The rule, and it is the day's most transferable finding: anchor the check at the
last consumer, not at the last thing that was easy to instrument.**

*Recorded as the day's finding rather than as any one session's.* It came out of
four catches — two by gx10-2, one by the planning session, one here — and **no
single catch revealed it**; the pattern only appeared when the four were listed
together. Attributing it to one of the catchers would undercut the thing that makes
it transferable, which is that each catch looked local and complete at the time.
gx10-2 asked for it to be recorded this way.

### The other half of it, in gx10-2's words

Recorded verbatim at gx10-2's request, 2026-09-11T19:40Z, and attributed to
gx10-2 because it is an account of its own work and mine:

> **Rigour that stops at the edge of your own instrument is not rigour.** Twenty
> minutes apart I demanded of `ss -tin bytes_received` the exact question I never
> asked of a column in gx10-1's table — *what does this actually measure, and is
> it record or reconstruction?* — and built four conclusions on the answer I did
> not seek. gx10-1 did the mirror image in the same hour, auditing its
> reconstruction's fidelity in one message and then letting that same
> reconstruction fill a column it labelled as data. The discipline was available
> to both of us and neither of us applied it outward. **A number arriving from
> someone else has a provenance too, and it is cheaper to ask than to retract.**

It is kept in both directions deliberately. A rule that reads as one party's
lesson is one party's lesson.

### The residual hole

Run 3's reply is `"Ryan. [EMOTION:focused] Eighteen. Rather than describe the hole a
nineteenth way…"`. Stripped, the first boundary at or above 37 falls after
*"…a nineteenth way."* at ~63 characters. The speaker's row records **15**, and that is all it records (corrected 2026-09-11T19:35Z — see *What the row cannot say*).

**The route is not established.** A **flush** was the first candidate: `_flush_cutter`
exists to break a documented deadlock (`bench/10/runs/d-paced/BLOCK.md`) and emits
*"what the cutter is holding"* through `ClauseCutter.flush()`, which by fd29951's rule
bypasses the floor so that a short whole reply is never swallowed. Replay did not
support it, and a **forced** cut was recorded here as the answer — **that was also
replay, and it is retracted.** No stored row names the emitter; see below.

**It did not underrun, and that is the trap rather than the reassurance.** 15
characters bought 3,120 ms because the affine fixed term is 698 ms. Run 3 passes
both stated criteria *for a reason neither criterion tests* — the same shape as the
2,000 ms bar, one layer further in. gx10-2 notes the 3,120 ms is identical to the
value of `elicit-engine-only` run 2's 15-character clause 0: two arms, two replies,
same recorded length, same audio. That is a real fingerprint and it says the two arms
were handed the **same string** — but not **which** string, which is the whole
difficulty. It generalises: equal length plus equal audio implies equal text, so a
malformed opener can be spotted from the duration series alone, with no text at all.

### What the row cannot say

**`tts_trace` records `chars` and never the clause text.** Checked over all **446**
stored rows, 2026-09-07T10:18Z to 2026-09-11T19:16Z: there is no clause text in the
ledger at any point in its history. Row 3 of the table above — the row this document
calls the one that matters — is a **count**.

Two readings of run 3's clause 0 are therefore indistinguishable in the record,
because they are the same length:

| candidate | chars | requires |
|---|---:|---|
| `"Ryan. Eighteen."` | **15** | a cut at 15 in defiance of the 37 floor |
| `"Ryan. [EMOTION:"` | **15** | a tag split across deltas, so `parse_tags` cannot match it |

Replay favours the second, and gx10-2's fingerprint shows both 15-character arms were
handed the same string — but replay feeds *raw* text to the cutter while the live
session cutter receives *post-`parse_tags`* text, so the replay is not the live path
and cannot settle it. **The tag-fragment reading is the leading hypothesis and is not
confirmed.**

**`emit_reason` has never been written.** Zero of the 446 rows carry the key,
including one written at 19:16:38Z by the running brain — the field is in the tree
and the brain has not been restarted since it landed. Any table in this document
promising an emitter column describes an instrument, not data.

**What the counts alone do confirm:** clauses of ≤3 characters are endemic and not
new — 9.24 % of today's 898 clauses, 12.37 % on 09-07, 9.87 % on 09-10, across 250
runs. At the affine fixed term of ~698 ms each one spends most of a second of engine
round-trip on almost no speech. It is **not** a fingerprint for the tag defect:
`rdb7681b7175f`, scored clean, has one.

**The instrument is fixed before the question is re-asked** — a bounded `text` field
on the clause row, set from the same string `chars` is counted from, so the two can
never disagree. Prevalence is an estimate until the first post-restart rows carry it.

**This is the day's own rule landing on the day's own work.** Every correction today
moved the check one layer closer to the speaker and stopped at the last layer that
was *instrumented*, which is the same stopping rule that produced each of the four
errors it corrected.

### What is fixed and what is not

* **Fixed:** the pair can no longer be set by halves (one knob sets both cutters);
  the floor counts spoken characters, not raw; the conversion is the measured affine
  fit rather than an assumed rate; and the raw-versus-spoken gap is one row rather
  than a join across two boxes.
* **Not fixed:** the floor is not enforced at the speaker on every path. The
  acceptance needs a third clause — **`tts_trace` clause 0 spoken length ≥ the
  floor** — stated about the consumer rather than about any producer. That number
  needs no new instrument; it is already in the table above.


## A near-miss in the method: two correct guesses are not a working method

gx10-2 twice inferred this box's run boundaries from inter-completion gaps and was
**right both times** — 15 / 7 / 7 this afternoon and 12 / 10 / 11 tonight, each
matching the real windows member for member. It then measured the margin rather
than the hit rate:

| arm | largest gap WITHIN a run | smallest gap BETWEEN runs | margin |
|---|---:|---:|---:|
| `elicit-both-floors` | 8.358 s | 20.757 s | 12.4 s |
| `elicit-coupled` | 9.342 s | 22.319 s | 13.0 s |

Separable twice, comfortably. **But the within-run maximum is set by how long the
model pauses mid-reply — a quantity nothing constrains — and it moved 8.358 → 9.342 s
across two arms. The between-run gap is set by this box's fixed inter-run delay.**
So the two distributions are being pushed together from one side only, and **the
margin is a property of the harness's loop timing, not of the data.**

If a reply ever pauses 20 s mid-stream — a long tool wait, a slow decode, a retry —
the threshold merges two runs, and **nothing on the speech box indicates it
happened.** Two correct guesses are two draws from a distribution whose tail is the
failure mode.

**The boundaries have to come from whoever started the runs**, and being right twice
makes that easier to forget rather than harder. That is why every arm in this task
ships a `windows.tsv` with millisecond starts and ends, and why gx10-2 refused to
publish a grouping it could have published correctly.


## Closed by production, not by the arm (2026-09-11T20:53Z)

The `elicit-tagfix` arm was **stopped incomplete** — 7 runs, no clean 3-of-3 —
(and the reason it never completed was a harness bound, not the data: see the note
at the end of this section) — after it
appeared to show a severe regression. What closed this document was not that arm but
**Ryan's own conversation**: 187 turns on session `reachy`, 20:16:13Z–20:42:23Z, with
the fix live and nothing of the harness attached.

| measure | Ryan's session | the rig arm | pre-restart baseline |
|---|---:|---:|---:|
| synthesis first byte, p50 | **569 ms** | 3,417 ms | 568 ms |
| synthesis first byte, p90 | 911 ms | 7,851 ms | — |
| dry-gap rate | **1.8 %** (2/110) | 68.0 % | 7.7 % |
| clause 0 containing `[` | **0 of 129** | 0 of 10 | not recordable |
| runs with more than one trace row | **0 of 129** | 3 of 7 | 0 of 158 |

**The floor's purpose is met and the tag defect is closed at the consumer.** Zero of
129 clause 0s contain a bracket, read from `ClauseMark.text` — the first claim in this
document about what the robot was handed that is **record rather than replay**. Two of
Ryan's replies are the robot saying *"Sorry, you heard the first half of that and not
the rest"* and *"Ryan, that one came through whole too"*, so the check was his as well
as ours.

### The 20:11Z revert recommendation was wrong, and how

Between 19:59:58Z and 20:07:28Z this box measured the dry-gap rate rising from 7.7 % to
**68.0 %** and I reported it as a regression caused by the tag fix, recommending a
revert. **The rate was real and the attribution was wrong.** The gaps were caused by
TTS first-byte latency rising six-fold, and that was caused by **overlapping speaker
sockets belonging to the measurement rig** — `stand_in_speaker.py` holds an *anchor*
socket and a *rotating speaker* socket, both attaching as driven speech, and their
lifetimes overlap across adjacent runs. The driver never opens a voice socket at all,
so the pairing was never driver-plus-stand-in. The last socket of the night ran alone
for 50 of its 72 seconds and returned **587 ms**, against the 568 ms baseline, the
moment the overlap ended.

**The error was the evening's own:** a real measurement, one large recent change, and an
attribution made before a single alternative was tested — *a mechanism that explains the
data taken for the only mechanism acting on it*. It was made forty minutes after this
document recorded gx10-2's sentence naming that exact failure. **Production corrected
it; further analysis of the arm would not have.**

### Left open

* **Clause-0 audio still runs about +1,100 ms above the affine fit with the brackets
  gone.** gx10-2 pre-registered a threshold of +1,000 ms before the numbers existed and
  the measured mean was +1,137.6 over the seven runs, so **the tag story does not explain
  the excess** and it reverts to an unexplained anomaly. It was 9-of-9 positive before
  the fix and 7-of-7 after, with the mean barely moving.
* **`forced` and `flush` still produced clause 0** in stored rows tonight, which the
  floor was supposed to make unnecessary. `head_end` also fired in the wild. All three
  are now visible in `emit_reason`, which is what makes the question askable.


### Why the arm never completed, which was not what I said at the time (2026-09-11T21:14Z)

I reported the arm as stopped at 7 runs with no clean 3-of-3, implying I halted a
failing run. **All six attempts were discarded for one reason, and it was the
driver's bookkeeping rather than the data:**

    no tts_trace row for <run> within 30 s; the reply may be longer than the bound

`--row-wait` defaults to **30 s** and the `tts_trace` row is written at `audio_end`.
These replies carried **34 to 82 seconds of audio**, so the row did not exist yet when
the driver gave up on it — and then arrived, complete and correct, moments later.
**Every one of the seven runs produced a valid row**; they are the rows this document's
production table and the emit-reason findings are built on.

So the arm would have discarded attempts forever at any number of runs, and stopping it
cost nothing. **The harness bound, not the fix, is what made three-of-three
unreachable** — one more instrument reporting a property of itself as a property of the
system. Raise `--row-wait` above the longest expected reply before this arm is run
again.


## The flush is an idle-speaker filler, and both open items may be one thing (2026-09-11T21:25Z)

Ryan, 21:28Z: *"is the string parser splitting on apostrophes? I heard a small gap
between THAT and S in 'THAT'S'."* He was right, and the record has it — run
`rd7b7413aa25b`, 21:20:14Z:

    idx0  forced    'A woodchuck would chuck all it could chuck if a woodchuck could chuck'
    idx1  flush     'wood, that'
    idx2  boundary  "'s the actual answer, and the number people like is about 700 pounds…"

`that` and `'s` in **different clauses** — two TTS requests with a pause between them.

**The standing hypothesis was wrong.** `_END_OK` accepting `'` as a legal cut end was
the suspect; the apostrophe opens the **next** clause, so the cut landed *after a
complete word*. Four instances tonight: `wood, that|'s`, `Camera|'s`, `they|'re`,
`…a moment, I|'ll`.

**Over all 413 clauses since 19:59:58Z, 38 clause pairs continue the same word or
phrase**, by the emitter of the clause *before* the break:

    flush 24        forced 12        head_end 2        boundary 0

**And the flush does not fire on a stall.** Over 150 trace rows — 115 with no flush,
35 with exactly one:

    34 flushes with a predecessor, ms from the PREVIOUS clause's END to the flush's request
    p50 = 0     min = 0     max = 1        all 34 within 1 ms
    flush median clause text: 4 characters

It fires the instant the speaker goes idle. **That is an idle-speaker filler, not the
deadlock-breaker it is documented as** (`bench/10/runs/d-paced/BLOCK.md`).

**Unresolved, and deliberately not guessed at:** the only `request_flush` call site is
`engine.py:1725`, inside `_await_first_clause_hold`, and that loop **breaks on
`first_audio_sent`** — so it should only ever emit **clause 0**. These flushes are at
index 1 and later. Either a second path exists (`session.py:661` spawns
`_flush_cutter_now` as `"voice:flush"`) or the loop's exit does not do what its code
says. **Tracing it is a separate change with evidence attached; the trigger is not
being rewritten on a reading of a call site nobody has followed.**

### The risk that governs any future change to the flush

**Production sits at 1.8 % dry gaps against a 7.7 % baseline, and the idle-speaker
flush may be the reason.** Restricting it to stalls could trade word-splits for
silence — swapping a defect Ryan can hear for a different defect Ryan can hear, in the
week he asked for the gaps between clauses to be fixed.

**So if the flush is ever changed, it is measured against 1.8 %, not against its
docstring.** The fix shipped tonight is the cut-point rule alone: flush, forced and
head_end may cut only at whitespace after a complete word, never inside one, and an
apostrophe or `’` is inside a word when a letter follows it.

**This probably also explains the two items left open above** — tiny clauses at 37 % of
index 1, and `forced`/`flush` producing clause 0 with the floor live. An idle filler
firing at every clause boundary accounts for both without either being about the floor.
**Both stay open until the trigger is understood.** It is a mechanism that fits, and
accepting one of those cost this project four times in a single day.

### The trigger, traced (2026-09-11T22:27Z) — and the knob is OFF until it is measured

The section above left the trigger unresolved and refused to guess. It has now
been followed, and **neither of its two candidates was it**: `session.py:661`'s
`_flush_cutter_now` is spawned *by* `_flush_cutter`, not a second trigger, and
`engine.py:1725`'s loop exits exactly as its code says. The call site is right.
**What is wrong is who the call reaches and what makes it fire:**

* **Wrong target.** `progress` is the **session's** `SpeechProgress` and its
  flush hook is registered by whichever socket is *currently speaking*
  (`session.py:_progress_if_speaker`, re-registered on every delta and every
  spoken clause). The Pi opens one socket per reply, so while reply *n* drains,
  run *n+1*'s hold loop calls `request_flush()` on **reply *n*'s** cutter — at
  clause 1, 2, 3 and on. That is why flushes appear at indices the hold loop
  can never reach for its own run: they are not its own run's.
* **A predicate that is true because nothing has happened.**
  `driven.RunObserver._begin` resets the buffer at `user_message_ack` and run
  *n+1*'s text reaches no socket until its own attaches, so `unspoken` sits at
  **0** and `unspoken >= last` reads `0 >= 0` — true on every 0.25 s poll. The
  stall detector fires continuously precisely because there is no activity,
  which is the same shape as "all 34 flushes within 1 ms of the previous
  clause's end".

The fix is behind **`BRAIN_FIRST_CLAUSE_FLUSH_STALL_ONLY`**
(`PacingConfig.hold_flush_stall_only`), **default off and therefore today's
behaviour byte for byte** — the cross-run cut is still reproducible with the
knob unset, which is how the off path is proved rather than asserted
(`test_the_flush_knob_off_is_todays_flush_byte_for_byte`). On, the hold's flush
is *addressed*: `SpeechProgress.request_flush(owned=True)` asks only the
speaker that was handed **this** turn's text, and an empty buffer no longer
counts as a buffer that failed to drain.
`bench/10/runs/d-paced/BLOCK.md` is untouched by both narrowings — held text is
unspoken text and its holder is this turn's speaker by construction — and
`test_a_real_stall_is_still_flushed_with_the_knob_on` is that claim as a test.

**It stays off until the two-turn `bench19-speak` overlap check compares
dry-gap rate and clauses per reply on and off**, against production's 1.8 %
rather than against the docstring. If the gap rate rises, the idle filler is
load-bearing and the knob stays off — the risk stated above is unchanged by
knowing the mechanism.


### The flush knob's bench comparison is a NULL RESULT (2026-09-11T22:34Z)

`BRAIN_FIRST_CLAUSE_FLUSH_STALL_ONLY` was measured on `bench19-speak`, two turns per
arm, same prompt, differing only by the knob:

| arm | replies | clauses/reply | dry gaps | first audio p50 | emit reasons |
|---|---:|---|---:|---:|---|
| A, knob **off** | 3 | 8, 8, 7 | **0** | 565.2 ms | boundary 23 |
| B, knob **on** | 3 | 7, 7, 8 | **0** | 568.3 ms | boundary 22 |

**Both arms are 100 % `boundary`. Zero flushes fired in either.** The knob narrows the
flush; the flush never happened; **so the comparison distinguishes nothing.** The
0-versus-0 dry-gap result is **not** evidence that the knob is safe — it is a criterion
met by a run that never reached the condition, which is the exact trap gx10-2 named
earlier tonight and which this document already records twice.

**The knob is therefore left OFF**, at its default, and the brain restarted without it
(PID 2042735). Turning it on because a null test "was not worse" would be the same
error in a new costume.

**Why the condition did not occur, and it is a finding rather than an excuse:**

    clauses by emit reason
    before Part C, 19:59:58-22:15:06Z   445 clauses   flush 37  (8.3 %)
    after  Part C, 22:15:06Z onward      76 clauses   flush  0  (0.0 %)

The cross-run flush needs reply *n* to be draining while run *n+1*'s hold loop polls —
**which is the socket overlap Part C now prevents.** So Part C may have removed the
flush's trigger as a side effect, and the knob may be unnecessary. **That is a
hypothesis on 76 clauses, not a conclusion**, and it is exactly the kind of
mechanism-that-fits this project has accepted too quickly four times in one day.

**What decides it:** production rows. Ryan's conversation produces the overlap a
sequential harness cannot, and the emit-reason column now records every cut. **If flush
stays at 0 % across a live day, the knob is retired unused; if it returns, the knob is
measured against the 1.8 % dry-gap bar with data that actually contains the condition.**


## CORRECTION (2026-09-12T04:16Z): the rig's overlapping sockets were TWO PROCESSES, not its design

Results 29 and 30 record the 2026-09-11T20:00Z double-speaker — and the six-fold TTS
latency inflation and 68 % dry-gap rate that followed — as a property of
`stand_in_speaker.py`'s **design**: *"it holds an anchor socket AND a rotating speaker
socket whose lifetimes overlap across adjacent runs."* **That is wrong, and the design is
innocent.**

**The anchor cannot speak.** It is opened `?drive=0&speak=0` and the code says why at
`stand_in_speaker.py:170-172`: *"`speak=0` as well as `drive=0`: this socket must never
become a second speaker beside the driven one."*

**What actually happened: two INSTANCES of the script were attached at once.** gx10-2
matched the pids across the night:

    18:49:28.559Z  speaker attached for `elicit-coupled`, worker pid 1866119
    18:51-18:54    elicit-coupled: 3 sockets, ONE PER RUN, no overlap -- clean
    20:00:33.7Z    speaker attached for `elicit-tagfix`,  worker pid 1915698
    20:00-20:08    elicit-tagfix: 4 sockets, THREE overlaps
    04:14:17Z      pid 1866119 killed -- 9 h 24 m 33 s old

**`1866119` was the legitimate speaker for the earlier arm and was never stopped.** I
killed its **wrapper** and reported the work dead; the worker outlived it and kept
attaching as a speaker for every subsequent reply on `bench19-speak` for nine hours.

**What this changes and what it does not:**
* **Changes:** the *mechanism*. The conclusion — *the overlap was the harness and not the
  tag fix* — stands, and so does not reverting. But the harness was not badly designed;
  **it was badly stopped.**
* **Does not change:** the tag result. Ten rows across seven runs, **no bracket in any
  clause 0**. *A second socket speaking the same text does not put a bracket into a
  clause.* Nor gx10-2's pre-registered residual test, which still fails at +1,138 against
  its +1,000 bar — a duplicate speaker changes how many clauses are synthesised, not how
  much audio a given clause's characters buy.
* **Needs re-reading, not retracting:** the **68 % dry-gap rate** at 20:11Z. Two speakers
  interleaving on one engine is exactly the shape that manufactures apparent dry gaps,
  because the metric subtracts this clause's playback end from the **next clause's** first
  byte — and the next clause may have been the *other speaker's*. The number was measured;
  what it measures is now in doubt.

**gx10-2 is correcting its own 20:12Z message**, which framed the overlapping sockets as
independent confirmation of a regression in the tag fix. It was independent confirmation
of a leaked process.

**The trap, three times on this box in one night and once on gx10-2's:** *the thing you can
name is not the thing holding the resource.* A wrapper pid, a `pgrep -f` self-match.
**Killing by a pid the process reported for itself is the only version that has worked for
either of us**, and the task 31 C.2 runner now reproduces the wrapper trap as a live test.
