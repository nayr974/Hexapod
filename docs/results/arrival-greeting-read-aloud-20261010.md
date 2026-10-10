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

**Nothing tells the continuation that the utterance was a greeting.** It is issued as
a fresh request with its own ceiling over an **18,120-token** continuation prompt, and
a model given that much context and no utterance-level bound writes at length. The
first clause was 54 characters; the finished utterance was 345–471.

**And this sharpens the correction to the ruling's premise.** The ruling supposed a
continuation is *"bounded by the first request's REMAINING budget"*. The pacer's own
row refutes it: `request1_max_tokens` is **512** on both the aborted and the
unaborted turn, and request 2 was issued with **492** — a *fresh* ceiling, decremented
by nothing that relates to how much had already been spoken. **53 characters had been
spoken and 492 tokens remained available.** A bound on the *request* cannot fix this;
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
