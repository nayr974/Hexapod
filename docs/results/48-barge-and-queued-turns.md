# Task 48: barge, and turns that queue behind their own replies

**Box:** gx10-1 (the voice gateway and the run engine). **Raw:**
`bench/48/gx10-1/`. **Opened** 2026-09-19 07:22Z. **A read — nothing is changed
by this task.**

## What Ryan said

2026-09-19, relayed through the planning session, verbatim:

> *"When the robot is interrupted, the barge logic doesn't work as I'd expect. It
> does cut off the current utterance, but when multiple phrases are said such
> that the VAD activates but then speech continues, it commits multiple turns
> that are both replied to. I've also observed respones queue up, even when the
> barge cuts it off it is still responding to the next, earlier, turn."*

**Three distinct claims, and they are not the same defect:**

1. **A pause inside one utterance produces two turns**, and both are replied to.
2. **Replies queue**, so a reply arrives for a turn that has been overtaken.
3. **A barge cancels the current reply but not the queued ones**, so the robot
   answers an earlier turn after being interrupted.

## Why this is task 48 and not task 47

Results 47 established that **91 % of Ryan's turns end on the gateway's own
`silence:0.35` path**, that `eos → commit` is **352 ms** — the window itself —
and that in **60 of 66 turns the microphone was still delivering audio when the
commit went out.**

**That eager commit is the front of this mechanism too.** A 0.35 s pause
mid-sentence does not only risk truncating the tail (47); it **ends the turn and
starts another**, which is claim 1. **The two tasks share a cause and differ in
what it costs**, so they are read separately and their fixes are not assumed to
be the same fix.

## Scope

Session `reachy` since **body 0.8.0 went live 2026-09-18T16:32Z**, plus tonight's.
`reachy-iv` reported separately and **never pooled**. Store
`/home/ryan/.local/share/hexapod/hexapod.db`, opened **`mode=ro`**.

## Rules this task is held to

* Every number carries **n, population, span, and the query that produced it.**
* **Label INFERRED where inferred**; documentation is not a measurement of the
  running system.
* **An impossible result is the instrument before it is a finding** (task 47: a
  join that returned twenty empty finals).
* **A decomposition that fits is not one that happened** (task 46 Part Q); a
  stage named as the cause is shown saying so in its own row.
* **The ledger counts survivors; the engine is occupied either way** (task 42):
  a population read off written rows is not the population the system processed.

## Candidates, to be sized rather than chosen

* **A continuation window**: a final arriving within N s of the previous commit,
  **before that run's first audio**, aborts it and joins the texts as one turn.
  **N is sized from the measured gaps, not picked.**
* **Barge semantics**: the newest utterance cancels the current reply **and every
  queued reply to earlier turns**.

**Neither is chosen here.** This file measures; Ryan decides.
