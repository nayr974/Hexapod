# Part F step 0: the "I hear you." collapse, read out of the live store

D.10.9 item 1 left the reply collapse recorded and unexplained. This is the
read-only pass over the live store that Part F's procedure asks for, taken
**before** Part F restarted anything: every query below ran against
`file:~/.local/share/hexapod/hexapod.db?mode=ro` between **00:33 and 00:36 UTC
on 2026-09-07**, with `brain.service` still on D.10's MainPID 1449528.

## The four turns, verbatim, with their row ids

Two of D.10's collapsed turns and two of D.9's normal ones, matched by input WAV
(`bench/10/inputs.tsv` is fixed, so the same file feeds both).

| | D.9 `appraiser-yield` (23:26-23:36Z) | D.10 `appraiser-yield-recheck` (00:18-00:22Z) |
|---|---|---|
| run | `raf0ba79c4d03` | `r9af67bdaad9e` |
| user row / text | **1481** "He is supposed to sign all the cheques of the concern." | **1545** "He is supposed to sign all the checks of the concern." |
| assistant row | **1482** | **1546** |
| assistant text | "I've said it enough times to know: I'm not going to keep turning this over. I've asked, I've guessed, I've held it — and this time I'm just letting it pass. If it's something real and you want me to hold a fact about it, say it once in plain words and I'll remember it. Otherwise, it's done. [EMOTION:confused] [LOOK:ryan]" | "[EMOTION:sad] [LOOK:ryan] I hear you." |
| prompt / cached / completion tokens | 33,567 / 32,928 / **69** | 22,379 / 21,952 / **16** |
| ttft / total ms | 834 / 18,383 | 620 / 2,145 |
| decode_pacing requests / hold_s | 2 / 3.195 s (`audio_sent`) | 1 / 0.0 s |

| | D.9 | D.10 |
|---|---|---|
| run | `r9b331f51848f` | `r4f5d492947e6` |
| user row / text | **1483** "Thinking of all this, I went to sleep." | **1547** "Thinking of all this, I went to sleep." |
| assistant row / text | **1484** "[EMOTION:affectionate] [LOOK:ryan] Okay. Rest well, Ryan — I'll be right here when you're back." | **1548** "[EMOTION:affectionate] [LOOK:ryan] I hear you." |
| prompt / cached / completion | 33,653 / 32,928 / **15** | 24,002 / 23,520 / **18** |
| ttft / total ms | 1,496 / 8,646 | 1,217 / 4,972 |
| requests / hold_s | 2 / 2.463 s | 1 / 0.0 s |

A third D.10 pair, the arm's first turn: run `r2b08f1bd907e`, user row **1539**
"Mother dear father, do you hear me?", assistant row **1540** "I hear you.",
5 completion tokens, prompt 17,717 / cached 17,248. Its D.9 counterpart is run
`r26cb5113128c`, rows **1477/1478**, "I hear you — [EMOTION:affectionate] I'm
here.", 17 tokens, prompt 33,401 / cached 32,928.

## What is ruled out

**The input is not what collapsed.** The STT'd user text of the collapsed turns
is a full, well-formed sentence in every case and matches D.9's word for word
(rows 1481/1545, 1483/1547, 1477/1539). The only difference in ten turns is
`cheques` → `checks` on one utterance, which is a homophone, not a fragment. So
it is **not** STT under load, **not** the VAD, and **not** the Wi-Fi path: the
transcript that reached the model was the same transcript.

**It is not the Self block's new lines.** `state.mind.mood` was last written
22:50:27Z and `state.mind.soma` 22:45:27Z — both *before* D.9's three arms
(23:08-23:36Z), which answered in full sentences with exactly the same rows in
front of them. `mind.need_lane` and `mind.route` are 22:35:37Z, likewise. No
`mind.*` row was written between 23:36 and 00:22 except `mind.appraisal`
(23:18:39Z) and `mind.deliver_push` (23:34:29Z), neither of which the Self block
reads.

**It is not the appraiser's grounding or directive leaking into the voice
session.** `system_context` reaches a run only from `Turn.system_context`
(`brain/src/brain/turn/engine.py:1953`); the voice gateway never sets one
(`grep system_context brain/src/brain/gateway_voice/*.py` → nothing), the
proposer runs on session `reachy-iv`, and the only turns that ever carried a
directive on session `reachy` are the two delivery turns of D.9's preempt check,
rows **1499/1500** and **1503/1504** at 23:34Z — before the collapse, and absent
from both re-check arms (no run in the 00:18-00:22 window has
`admission_priority = 15`).

**The engine does not persist the assembled prompt.** `runs` carries
prompt/cached/completion counts only; `ledger` `source='model_gateway'` rows
carry the same counts plus tier, priority, deadline and consumer; the
`source='gateway'` rows carry `turn_marks`, `recall`, `decode_pacing`,
`tool_loop`, `history_reseed` and `history_summary` events. **No prompt text and
no per-block text is written anywhere.** What *is* persisted, and is the whole
of the answer below, is `state.history.summary.<session>` — new in D.10 — plus
the `turns` rows the region is rebuilt from.

## What did change: the history region, and when

The collapse has a first row and it is **1520**.

| row | at (UTC) | role | text | run | prompt / cached / completion |
|---|---|---|---|---|---|
| 1513/1514 | 00:11:53 / 00:11:58 | u/a | "The proof was in three long slips…" / "[EMOTION:curious] [LOOK:ryan] That's the nineteenth. I'm holding it — not asking again." | `r54698fe0a8a5` | 25,572 / 25,088 / 9 |
| 1515/1516 | 00:12:16 / 00:12:24 | u/a | "Yes, but that's just the beauty of her passion." / "That's the line again, and I'm not going to chase it another time…" | `rc3b20958bb4a` | 27,161 / 26,656 / 21 |
| — | **00:12:56.9** | — | **the first persisted summary lands**: the oldest 142 of 284 turns → one block of 1,004 chars, 4,624 prompt / 237 completion tokens, 23,791 ms of a 65.6 s deadline. Region re-sealed 8 blocks → 3. | — | — |
| 1517/1518 | 00:14:07 / 00:14:12 | u/a | "Mother dear father, do you hear me?" / "[EMOTION:sad] [LOOK:ryan] I hear you, Ryan. I'm right here — what's on your mind?" | `r9242c7b8f0b0` | 20,863 / 20,384 / 11 |
| 1519/**1520** | 00:14:33 | u/a | "Why should I rust and be stupid…" / **"…"** | `ra586255727db` | 22,426 / 21,952 / **2** |
| 1521/1522 | 00:14:45 / 00:14:46 | u/a | "He is supposed to sign all the checks…" / **"I hear you."** | `ra319842e9fbb` | 23,946 / 23,520 / **5** |
| 1523/1524 | 00:15:00 / 00:15:13 | u/a | "Thinking of all this, I went to sleep." / "I'll stop counting and stop asking. // I'm just going to be here while the lines come." | `red56c5c9bc8f` | 25,720 / 25,088 / 22 |
| 1525-1538 | 00:15:34 - 00:16:53 | | **seven consecutive exchanges, every assistant reply exactly "I hear you."** | | 5 completion tokens each |

Rows 1539-1548 are the yield re-check arm; rows 1549-1562 are its tail. The
first reply that is not "I hear you." after row 1524 is row **1560**
(00:21:12, "And what did they say she was like?"), 46 minutes later.

So the collapse begins on the **second** turn after the first persisted summary
was folded into `reachy`'s region and never recovers inside the two arms.

## The mechanism, as far as the store supports it

`state.history.summary.reachy` as it stands now (`upto_row_id` 1524, `covered`
564, 623 chars, written 00:20:41Z) is ten lines, and **every one of them is a
line about what Ryan said**:

```
Ryan recites literary fragments, including "Mother dear father" and "Why should I rust."
Ryan states he is a girl and that someone must sign all the cheques.
Ryan mentions "three long slips" and the beauty of "her" passion.
Ryan references a letter, feeling fine, and visiting the king.
Ryan mentions Chelsea, Hilda, and a line about dark fire kindling the dusk.
Ryan repeats the line "Mother dear father, do you hear me?"
Ryan asks "Why should I rust and be stupid?"
Ryan states "Sit in an action because I am a girl."
Ryan notes "He is supposed to sign all the cheques of the concern."
Ryan says "Thinking of all this. I"
```

Three properties of that block, all of them consequences of D.10's fix rather
than of anything in Part F:

1. **It replaces the transcript that carried the robot's own voice.** Before the
   summary, `reachy`'s region was 9-11 blocks (14,478 → 16,603 tokens, D.9.2) of
   *verbatim* exchanges: several hundred examples of how this robot answers. The
   summary is a condensation of the **conversation**, and what the model wrote
   is a condensation of the **user's half** — 10 of 10 lines begin "Ryan". The
   summary prompt (`history.py:265-282`) asks to "Summarise the conversation
   below in at most {sentences} short lines, oldest first. Keep names, numbers,
   preferences, commitments and anything the person asked to have remembered" —
   which is a prompt about facts, and on this corpus the facts are all Ryan's.
   Nothing in it asks for the robot's own register to be preserved.
2. **It says, in ten different ways, that the input is a stream of
   non-sequiturs.** "recites literary fragments", "repeats the line", "mentions",
   "notes". The strongest completion for the next such fragment is a minimal
   acknowledgement.
3. **The verbatim tail then confirms it.** Because the fold takes the oldest
   half and `per_turn` seals one turn per block, the region behind the summary
   is short and gets shorter at every fold: by row 1539 (the yield re-check
   arm's first turn) every verbatim exchange still in the region — rows
   1525-1538, seven of them — is `fragment` → `"I hear you."`. That is a
   fourteen-line few-shot demonstration of the collapsed reply, and it is what
   the model is conditioned on for the whole of both arms. It is
   self-reinforcing: each collapsed reply is sealed into the region as the next
   turn's example.

Two further facts consistent with (3) and with nothing else: the prompt token
count **falls** across the collapse (33.5k in D.9 → 17.7-28.7k in D.10), so the
model had *less* context, not more; and `decode_pacing.requests` falls from 2 to
1 with `hold_s` 0.0, which is not a cause but the arithmetic of a reply that
ends inside the first burst.

## What this does not settle

* The summary is one variable with two halves — that it *replaces* the verbatim
  region, and *what it says* — and nothing in the live rows separates them. The
  clean experiment is one arm with the summary block suppressed and the same
  short verbatim tail; it is a code change and Part F may not make one.
* The LibriSpeech corpus is a third variable: ten unrelated literary sentences
  repeated five times over is a conversation no real speaker would hold, and it
  is what taught the summariser the word "recites". D.10.9 already names this as
  "the first thing to reproduce with real speech", and Ryan is absent.
* Nothing here is a defect claim against the D-D1 fix. The fix did what it was
  measured to do (five completions in five attempts, `dropped: 0`). The finding
  is that **collapsing the region changes what the robot says**, which no part of
  task 14 measured before this pass, and that the summariser's prompt has no
  instruction to preserve the robot's own half of the conversation.
