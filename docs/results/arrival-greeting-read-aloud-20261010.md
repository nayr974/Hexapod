# FINDING: the arrival greeting is cut on its first clause, then continued into a 30-second recitation

**Unnumbered** — a finding from Ryan's own report, not the results of a brief.
**Ryan, 2026-10-10 02:4xZ, verbatim:** *"the arrival messages are being read aloud now"*.

## Plain words

**The robot is not reading the arrival directive aloud.** What happens is that its
greeting gets **cut on its first clause**, the turn then **continues from the cut
point**, and the continuation runs to **345–471 characters / 26–35 seconds**. A
two-second "hello" became a half-minute monologue, which from the room sounds exactly
like a message being recited.

## What was tested and REFUTED, so nobody re-derives it

Each by hash and length only — the directive is ours but his turns are quoted inside
it, so no text was printed at any point.

| hypothesis | test | result |
|---|---|---|
| the robot speaks the **directive** | 149-char directive, sha `687f322aa30cd292`, window-scanned across both replies | **not present anywhere** |
| the robot speaks the **arrival message** | the 90/91-char synthesised `user` turn, window-scanned | **not present; 0 shared leading characters** |
| greeting **more often** than before | `wake_delivered` with `spoke=1` | **2 of 57 today; 7 of 309 on 10-09; 7 of 289 on 10-08; 22 of 744 on 10-03 — ~2-3% every day, NOT elevated** |
| a **tool call** lengthened it | `tool_loop.calls` | **0 on both, and 0 on the known-good 10-09 greeting too** |
| `max_tokens` was raised | `turn_request.max_tokens` | **512/492, unchanged for three days** |

## What the measurement does say

| day | arrival greetings | avg chars | avg spoken | runs taking a 2nd request |
|---|---|---|---|---|
| **2026-10-10** | 2 | **408** | **30.2 s** | **2 / 2** |
| 2026-10-09 | 7 | 56 | 2.2 s | 0 / 7 |
| 2026-10-08 | 7 | 61 | 3.1 s | 1 / 7 |
| 2026-10-06 | 6 | 74 | 4.5 s | 1 / 6 |
| 2026-10-05 | 8 | 36 | 2.1 s | 0 / 8 |
| 2026-10-03 | 22 | 181 | 10.9 s | 11 / 22 |
| 2026-10-02 | 25 | 156 | 9.1 s | 15 / 25 |

**The second request tracks the length across every day in the table** — 0/7 at 56
chars, 11/22 at 181, 2/2 at 408. It is the mechanism, and it is **not new**.

**THE WRITER, named:** `tool_loop.request1_finish_reason`.

```
  the known-good 10-09 greeting : stop                   -> 1 request,  74 chars,  2.8 s
  tonight 01:42:38             : aborted:first_clause   -> 2 requests, 471 chars, 34.5 s
  tonight 02:46:47             : aborted:first_clause   -> 2 requests, 345 chars, 25.9 s
```

The first clause is **aborted**; the engine then issues request 2 with
`continue_final_message=True` (`engine.py:426`: *"the request opens with the rest of a
sentence"*), and the continuation is what he hears. Identical directive
(`687f322aa30cd292`), identical tool count, `calls: 0`, `truncated: 0`,
`cap_hit: False`, `iterations: 0` on all three.

`aborted:first_clause` is itself pre-existing — 3 on 10-09, 13 on 10-08, 25 on 10-06,
7 on 10-05. **What is new is the pairing: an arrival run that aborts.** On 10-09 all
seven arrival runs finished `stop`, so none of that day's three aborts was an arrival.

## What this is NOT, and what I did not do

**Nothing published tonight touches this path.** The 23:22Z restart carried
`c56fe367` (a `/health` key-set pin, a policy counter, prose) and the 00:28Z restart
carried 151's `objects.py` — perception's matcher. Neither is in the turn engine, the
wake path or the clause pacer.

**I did not disarm it.** The knob would stop the continuation, which leaves the
greeting **cut off mid-clause** instead of long — plausibly worse, and a behaviour
change he would hear immediately. That is his call, not mine.

## n = 2, and the honest bound

**Two arrivals is not a rate.** At 10-02/10-03's 50-60% second-request rate, two in a
row is p ≈ 0.25-0.36 — unremarkable. **So "the arrival greeting is now always long"
is not established**, and the next arrival is the cheap test. What IS established is
the mechanism: abort on the first clause → continuation → long speech.

## The next read, bounded in advance

On the **next** `wake_delivered` with `spoke=1`: `tool_loop.request1_finish_reason`,
the count of `turn_request` rows for that `run_id`, and the assistant turn's
`length(text)`/`spoken_ms`. If `stop` and one request and ~56 chars, tonight was two
unlucky draws. If `aborted:first_clause` again, the abort is the thing to chase — and
the question becomes **why the first clause aborts on an arrival**, which is the pacer
and not the greeting.

---

## (b) ANSWERED: the abort is DELIBERATE. It is the decode pacer, working as designed.

Read from the pacer's own `decode_pacing` row, not inferred. `BRAIN_DECODE_PACING` is
**`first_clause_hold`** on the live brain (read from the child's environ), and
`app.py:1448-1452` states what that mode does: *"the hold is sized by
`request1_max_tokens` (the ceiling request 1 is issued with, which is `burst_tokens`
with the abort on …) and bounded by `hold_max_s`."*

| | tonight 01:42 / 02:46 | the known-good 10-09 greeting |
|---|---|---|
| `requests` | **2** | **1** |
| `abort_used` | **true** | **false** |
| `first_clause_chars` / spoken | 54 / 53 | 74 / 27 |
| `first_clause_tokens` | 20 | 27 |
| `request1_max_tokens` | 512 | 512 |
| `hold_s` | **0.579 / 0.494** | 0.0 |
| `hold_release` | `audio_sent` | — |
| `hold_max_s` | 4.0 | 4.0 |
| `continuation_prompt_tokens` | **18,120 / 19,709** | **null** |

**So `aborted:first_clause` is not a failure and nothing is broken upstream of it.**
The mode exists to get first sound out fast: request 1 is issued, the first clause (54
chars, 20 tokens) is paced out, **audio is sent at ~0.5 s**, and request 1 is then
**aborted on purpose** — `hold_release: "audio_sent"`, well inside the 4.0 s
`hold_max_s`. The utterance is finished by request 2.

**Why 10-09's greeting did not abort:** `abort_used: false` — that reply *finished
inside the first clause*, 74 chars and done, so no continuation was needed. Tonight's
replies ran past one clause, the designed abort fired, and the continuation completed
them.

### So (a) and (b) converge on one defect, and it is not the abort

**CORRECTED 2026-10-10 ~03:25Z — the sentence this whole section was built on was
false. What it said:** *"Nothing tells the continuation that the utterance was a
greeting."*

**It does.** `base` is rendered ONCE at `engine.py:2932` and `_burst_request` reuses it
verbatim (`messages = list(base)`, `engine.py:3598`); the directive is merged into the
**leading system message** (`assembly.py:1186`) from a slot declared `protected=True`
(`assembly.py:1153`), so the fitter cannot trim it. The store says the same without
reading one character of text — `directive_chars` / `directive_sha` are written per
request (`rows.py:678-680`), and on BOTH runs BOTH request rows read:

    run_id         idx  dir_chars  dir_sha8   max_tokens
    r93355599b875   1      149     687f322a      512
    r93355599b875   2      149     687f322a      492
    r33101183152b   1      149     687f322a      512
    r33101183152b   2      149     687f322a      492

The 149-character arrival directive — the one that asks for **one short line** — is in
request 2's prompt, in the protected system slot, both times. The continuation is not
blind. **It was told, and it wrote 345–471 characters anyway.**

**The true claim is mechanical, not informational: nothing BOUNDS the continuation by
the directive.** The model is asked for one short line and handed a 492-token ceiling
over an **18,120-token** prompt; the directive is advice and the ceiling is the only
enforcement. That is the defect. The first clause was 54 characters; the finished
utterance was 345–471.

**What the error cost:** a prompt-side fix is NOT ruled out by the premise I published,
because the premise was wrong. It is still not the fix I am taking — the reason is in
THE BOUND below — but it was never refuted here, and this file implied it had been.

**And this sharpens the correction to the ruling's premise.** The ruling supposed a
continuation is *"bounded by the first request's REMAINING budget"*. The pacer's own
row refutes it: `request1_max_tokens` is **512** on both the aborted and the
unaborted turn, and request 2 was issued with **492**.

**CORRECTED 2026-10-10 ~03:25Z, and this one was mine twice over.** I wrote that 492
was "decremented by nothing that relates to how much had already been spoken". It is
decremented by *exactly* that: `budget -= produced` (`engine.py:2966`) where `produced`
for an aborted request 1 is `max(1, len(text) // 3)` (`engine.py:3147`) — a
three-chars-a-token estimate of the clause just spoken. 512 − 20 = 492 reproduces it.
The decrement is not unrelated to the speech; **it is charged against the whole REPLY
cap, so one spoken clause leaves ~96% of the cap standing.** That is why the request
budget is the wrong bound — not because it ignores what was said, but because what was
said is 4% of what it allows.

**And `request1_max_tokens: 512` is not this mode's ceiling.** `_request1_tokens`
returns the WHOLE budget when `self.pacing.hold_abort and run.tool_specs`
(`engine.py:3190-3191`); only otherwise does it return
`min(pacing.request1_max_tokens, budget)`, which with the abort on is the pacer's
`burst_tokens` = **40** (`pacing.py:668`, `pacing.py:268`). The store confirms the
branch took the tools arm: **9 tools offered on all four request rows** of the two
runs. So 512 is the tool narrowing, and a tools-free greeting will read 40 on that
field — a future reader comparing rows must not call that a change. It does not touch
the diagnosis: the abort ended request 1, not the ceiling.

**53 characters had been spoken and 492 tokens remained available.** A bound on the *request* cannot fix this;
the bound has to be on **the utterance** — the directive's own size, or a small
multiple of the first clause — or the ruled test passes while Ryan still hears a
monologue.

### What is NOT established

**Why tonight's replies exceeded one clause when 10-09's did not.** The directive is
byte-identical (`687f322aa30cd292`), the tool count, `thinking` and `max_tokens` are
unchanged. The candidates are the engine restart at 00:16-00:25Z (which cleared its
prefix cache and came back 6.5 GB larger) and the `system_sha` difference
(`1976f026ee9c5c2f` → `dc599821a0d4cb20`) — **neither tested, and n = 2.** It does not
block the fix: bounding the utterance makes the length safe whichever way that falls.

## THE BOUND — the decision, made as owner, 2026-10-10 ~03:30Z

Planning's ruling: bound the continuation by **what the utterance was for** — the
directive's size, or the first clause's length, my call to make and record. I am taking
**neither of those two as stated.** The bound is:

> **Gate** on `run.turn.trigger == presence.TRIGGER` **and** a non-empty
> `run.turn.system_context`. **Magnitude** `max(FLOOR, k × run.first_clause_spoken_chars)`.
> **Mechanism** a stream cut at a sentence end inside the continuation, not a
> `max_tokens` ceiling.

**AMENDED 2026-10-10, AT IMPLEMENTATION — do not quote the paragraph above without
the addendum at the end of this section.** Two things in it were wrong as written: the
gate needed a **third clause** (it was reachable from Ryan's own speech through the
engine's merge), and the magnitude is a bound **plus at most one sentence**, not a
ceiling.

Three reasons, each of which killed one of the simpler forms:

**1. The directive's SIZE moves opposite to its subject.** The arrival directive is 149
characters — the store's own `directive_chars` — and asks for one short line. The
`unknown:<pid>:dwell` directive (`_unknown_dwell`, `presence.py:240`) asks for one brief
question, and its longest source literal is **1043** characters: roughly **7×** the
directive buying *shorter* speech. (The honest caveat: 1043 is the source literal and
149 is the rendered length. The arrival pair bounds the gap between those two measures
— its longest literal is 139 and it renders to 149 — so the offset is a name, not an
order of magnitude. Measured with `ast` over the literals, lengths only, after a first
crude extractor of mine returned 0 literals for `_arrival` and was therefore no
instrument at all.) Sizing a reply cap on directive length would
give the terser utterance the larger budget. This is the same fault family as the
`len(GIST_SYSTEM) < len(DESCRIBE_SYSTEM)` proxy already recorded in CLAUDE.md: a
measure that correlates with its subject in the cases you looked at and inverts in the
cases you did not. What the directive licenses is its **presence**, not its length.

**2. The first clause's length, applied unconditionally, truncates Ryan.** His spoken
turns take this identical path — `aborted:first_clause` ran 3× on 10-09, 13× on 10-08,
25× on 10-06, 7× on 10-05, and those are his turns, not greetings. A legitimate
400-character answer opening with a 50-character clause would be cut to `k × 50`. **A
bound that truncates ordinary conversation is a worse bug than the monologue it fixes.**
The gate is what makes the magnitude safe, and it is safe *by construction rather than
by tuning*: the deployed Pi never sends a `system_context` (`body/shell/audio.py` calls
`frames.chat_send` without it and `body/frames.py` omits the key when `None`), so
`run.turn.system_context is None` on everything Ryan says. The `trigger` clause is in
the gate as well as the `system_context` test because the inner voice (`deliver.py`)
and the social remark (`social/submit.py`) also carry directives on session `"reachy"`
and also take the hold path — and both want an ordinary-length line.

**3. A `max_tokens` bound cannot be tested, in this repository, today.** No test double
in `tests/` generates according to `max_tokens` — `BurstGateway` and `ScriptedGateway`
emit their whole script and then a scripted `UsageDelta`. So with a ceiling-shaped fix,
"total spoken chars within the bound" is `len(sink.reply())`, which is the script: the
same length before and after the fix, **green on pre-fix code**. The alternative is to
teach the double to truncate at `max_tokens × chars-per-token`, which puts a fourth
chars↔tokens ratio into a double shared across at least three test files — *a second
speller of the engine's own arithmetic, living in the test tree.* The stream cut makes
`len(sink.reply())` engine-bounded, so every existing double works unchanged and the
greeting arm is red on pre-fix by construction. The test's shape decided the fix's
shape, and that is the right way round.

The mechanism also answers my own earlier objection to disarming the pacer — that it
leaves the greeting cut off mid-clause. `cut_at_sentence_end` is already imported into
`engine.py`, and the cut lands on a sentence boundary rather than wherever a token
ceiling falls. And it keeps the bound in the units the complaint is in: Ryan hears
*seconds*, and the only measured chars↔time arithmetic in the brain is
`PacingConfig.first_clause_min_chars` (`audio_ms = 697.80 + 60.146 × spoken_chars`),
whose docstring declares itself the one place that conversion happens. A chars-shaped
bound needs no new constant; a token-shaped one needs a fourth.

**`k` and `FLOOR` are not set from the two bad runs.** Sizing a bound on the n=2 that
produced it is sizing on the evidence. They come from the known-good days' first-clause
distribution (36–74 spoken chars, 2.1–4.5 s) with headroom, and `FLOOR` exists so a
5-character clause cannot produce a 15-character cap — results 29's own precedent for
exactly that failure. On the live numbers k=3 gives 54 → 162 chars ≈ 10.4 s by the
regression above: a **loosening** of the good days and a 2–3× tightening of the 345–471
we are fixing.

**The instrument, and it does not exist yet — stated precisely, because my first
version of this sentence was too wide.** `_record_pacing` (`engine.py:4763`) *does*
record four `continuation_*` fields: `continuation_prompt_tokens`,
`continuation_sent_ms`, `continuation_first_delta_ms`, `continuation_first_token_ms`.
What it does not record is **anything about what request 2 was allowed or produced** —
no ceiling, no length. The row tells you when the continuation was sent and how big its
prompt was, and nothing about its output. So today nothing records what request 2 was
allowed. The fix adds
`continuation_bound_chars` to that dict deliberately — that is the field a live read of
the next arrival is asserted against, in both directions. The row's existing key test is
containment (`assert key in row`), not equality, so adding it reds nothing; it has to be
added on purpose or it will not be there.

**The two-sided pin the test must carry** — a one-sided floor would pass a bound that
fires on everything:

- *Upper side, the bug:* a greeting arm whose script is a 400-character reply, asserting
  `spoken_len(sink.reply()) <= bound`. Red pre-fix: the double emits all 400.
- *Lower side, the cure being worse:* the **same** long script on a `trigger="voice"`
  turn with no `system_context`, asserting `gateway.completed[1] is True` and the full
  script length. `completed[index]` is the producer's own witness that request 2 ran to
  the end, and it goes `False` the moment the engine closes the stream early — the same
  instrument the existing abort test already uses for request 1.
- Keep the existing exact-number assertion on `gateway.requests[1].max_tokens` so the
  budget arithmetic cannot drift silently under the new bound.

**One hole, named rather than closed.** If a greeting's continuation calls a tool, the
post-tool pass goes continuous and `_request_for` issues `max_tokens=self.max_tokens` —
**the full cap again, not the remaining budget**. A bound living only in
`_stream_first_clause_hold` does not cover that pass. Both live runs recorded `calls: 0`,
so it is not what happened tonight; it is the next thing that will, and whoever
implements this should say in the commit whether they closed it or left it.

### ADDENDUM, 2026-10-10, written at implementation and ruled as owner

Two defects in the decision above were driven by an adversarial review of the
implementation and confirmed by reading the code. Both are corrected here; the three
pillars — gate, magnitude, stream cut — stand.

**1. THE GUARANTEE IS `bound + at most one sentence`, NOT `<= bound`.** The pin above
says "asserting `spoken_len(sink.reply()) <= bound`". That is not what ships, and the
exact ceiling it describes could not be built without a worse bug. `cut_at_sentence_end`
returns **every** completed sentence in the buffer, so an implementation that refuses the
sentence which would cross the bound emits **nothing at all** from the continuation
whenever the first sentence alone exceeds the headroom — and the reply then ends wherever
request 1's abort fell, which is mid-word. On a 54-character clause the headroom is ~66
spoken characters and a 32B model's sentence runs 60–120, so that is the **common** shape.
Built that way and run, a 100-character first sentence produced exactly
`"…take care of all of that, and h"` and nothing else: a half-greeting, audible, on most
arrivals.

So the engine **releases the sentence that crosses the bound and then cuts the stream.**
The utterance can exceed the bound by one sentence and can never be a half-greeting. The
partial-clause-prefix alternative was refused as well: it puts a second cut rule in the
engine competing with the voice gateway's own `ClauseCutter`
(`brain/src/brain/gateway_voice/tts.py:1698` — the cutter is in THIS process, not on the
Pi; there is no cutter in `body/` at all, which is a misattribution worth correcting
wherever it appears). A slightly-long greeting is a far better failure than a greeting
that stops mid-word. On the live numbers: bound 144, reply 165, against the 451 the same
script produces unbounded.

**2. THE GATE NEEDED A THIRD CLAUSE. It was reachable from Ryan's own speech.** The safety
argument above — "the deployed Pi never sends a `system_context`, so it is `None` on
everything Ryan says" — is true of what the Pi **sends** and false of what the gate
**reads**, because the gate reads the turn after the engine's merge. `_merge_locked`
(`engine.py:978`, the directive carry at `:1030-1045`) mutates the **incoming** turn,
which keeps its own `trigger`, and combines directives. A presence wake arriving within
`MERGE_WINDOW_S` (12.0 s, `turn_route.py:111`; `route_final` has no trigger condition) of
a live voice turn is priority 30 against 100 (`turn/states.py:67-80`), so it routes and
merges — and the result is `trigger="presence"` **with** a directive whose text is Ryan's
question. Driven end to end: merged user row, `continuation_bound_chars: 144`, the reply
cut. Nothing in `tests/rules/test_decode_pacing.py` saw it because all of its engines pin
`merge_window_s=0.0`, which never takes the merge route at all.

The third clause is **`run.turn.merged_fragments == 0` and `not run.turn.text_joined`**.
`via` does not catch it: the merge never re-stamps `via` and a wake's own `via` is `None`.
`text_joined` is a new engine-internal flag set by **both** joins, because `_coalesce`
(`engine.py:1209`) returns the QUEUED turn and would produce the same shape while leaving
`merged_fragments` at 0. That coalesce half is **latent, not live, and was probed rather
than argued**: `_queue_locked` refuses the queue slot to anything under `USER_PRIORITY`
(`engine.py:1144-1147`, `Admission.BUSY`), presence is 30, so a wake can never occupy it.
A test pins that refusal, so a change to the admission policy reds and names the cost.

**3. The instrument could not read its own result, and now can.**
`continuation_bound_chars` alone writes the same row for a bound that fired and a bound
that was never reached, so the receipt could not tell "it worked" from "it discarded the
greeting". The row now carries `continuation_bound_hit` (`None` unbounded / `False` not
reached / `True` cut) and `reply_spoken_chars` (the utterance's own length, on every hold
turn, so the distribution the constants were sized on keeps being measured). **And the
three token counts on a cut turn mean "not measured", not "zero":** the usage block is the
last chunk of a stream, so a disconnected request 2 is never priced and
`continuation_prompt_tokens` reads 0 — indistinguishable from a perfect prefix-cache hit.
`continuation_bound_hit` is the field that says which it was.

**4. It is not only the arrival greeting.** Every `presence` wake carrying a directive is
in scope, and `_unknown_dwell` is the second one — also a directive, also
`trigger="presence"`, so the dwell name-ask is bounded by this too. Intended (it asks for
one brief question), but it has to be said: the constants were sized on the arrival pair,
and calling the gate "the arrival greeting" hides a second population inside it.

**5. One claim elsewhere in the tree is now false and is qualified where it lives.**
`engine.py` `_stream_once` says "the frames are the same either way … the Pi sees the same
text, later", and `tests/rules/test_decode_pacing.py`'s header quotes the same brief. A
bounded turn's reply is **shorter** than what the model wrote, and its continuation is
released a sentence at a time rather than a delta at a time. The per-run frame contract —
one ack, N deltas, one terminal — is untouched, and every turn outside the gate is
byte-identical to the pre-bound engine.

**Still not established, and not to be filled by argument:** why 10-10's replies exceeded
one clause when 10-09's did not. n=2. The two candidates (the 00:16–00:25Z engine restart
clearing the prefix cache, the `system_sha` change) are both outside the brain's turn
path. The one precedent in the tree is `test_presence_greeting_latency.py`, which records
a cold 22,882-token prefill as the cause of a *different* greeting anomaly on 2026-10-05.
The bound above is correct whether or not that question is ever answered — which is why
it is not waiting on it.
