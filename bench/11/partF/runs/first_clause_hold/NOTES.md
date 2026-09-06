# Arm 2, `first_clause_hold`: what the rows say

Window 13:18:37 – 13:24:11Z, brain `MainPID=537634` (restarted 13:18:01Z),
baselines `ledger` 440 / `runs` 282. Ten of ten utterances produced a run, all
ten `FINAL`, and every `decode_pacing` row reads
`"mode": "first_clause_hold"` — the knob loaded.

**The hold did not hold.** Seven turns ran the continuation and every one of
them released on `audio_sent`; `hold_s` was **0.000 s on three of them** and
0.753 s at the maximum, p50 0.252 s. The reason is arithmetic, not a bug in the
wait: request 1 is `burst_tokens` = **40** tokens (`_stream_first_clause_hold`
takes `min(self.pacing.burst_tokens, budget)`, not `first_burst_tokens`), and
this box decodes at 6–7 tok/s, so request 1 alone runs ~6 s — longer than the
~3.3 s the TTS takes from the clause to the first audio frame. The first audio
is therefore already sent before the hold begins, and
`_await_first_clause_hold` returns on its first poll. Task 10's
`paced_first_clause`, which *did* move first audio (3.656 s p50 there), opened
with **24** tokens.

What the mode did deliver is a second full-prefix request per turn: `requests`
2 on seven turns, `continuation_prompt_tokens` 16,069–16,205, `runs`
`prompt_tokens` 32,098–32,370 and `cached_tokens` 31,360 — two 15,680-token
prefixes per reply. The gap that re-prefill leaves in the delta stream is
where the extra underruns come from: **17 over 9 joined turns, 0.277 per 100
chunks**, against arm 1's 9 over 10 and 0.083.

**Read `uncached` per request, not per turn.** `runs.prompt_tokens` and
`runs.cached_tokens` are the sum over a turn's requests, so a 2-request turn's
`prompt - cached` is two tails, not one. `arm-summary.md` prints
`uncached/request` beside it and checks the 500-token budget against that.

**Two endpointer splits.** `r276294825990` ("Thinking of all this. I") and
`r2a699af82956` ("I may as well go and visit the king.") are the halves the
audit marks `*** NOT ONE OF THE TEN ***`. In the second case the harness kept
the id of the **first** half (`r7003c34ea8fd`, user text "Seeing that I am so
fine."), so turn 8's row is anchored on `speech_end` and counts as clean while
describing a fragment; its numbers are short for that reason and not because
the mode was fast. `r9cb77591942f` has no Pi row in the join, so the arm has 9
joined turns for the underrun and `behind` columns and 10 everywhere else.

**Two other things the replies show, neither of them Part F's business.**
`r1a3d65c9ecaf` produced `SAY: STAY_SILENT` and ended `FINAL` again — the same
structural-silence miss arm 1 recorded, reproduced. And `r9cb77591942f`'s
reply opens "The user is sending a poetic line that seems to be from a novel or
literary work. Let me think about" — 331 completion tokens of visible
deliberation spoken aloud over 124 s. Both are recorded, neither was changed.

**One line of `pi-journal.txt` was redacted.** The Pi logs its own connect URL,
and that URL carries the voice token in the query string. Line 133 of this
arm's journal had it; the token value alone was replaced with
`token=<REDACTED …>` and nothing else in the file was changed. Arm 1's journal
did not contain it. `bench/10/pi_summary.py` should mask this at capture time.
