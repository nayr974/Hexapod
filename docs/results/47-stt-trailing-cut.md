# Task 47: the transcriber cutting the end of an utterance

**Boxes:** gx10-1 (the voice gateway and the turn's marks) and gx10-2 (the STT
service). **Raw:** `bench/47/gx10-1/`. **Opened** 2026-09-19 04:08Z.

## What Ryan said

2026-09-19, relayed through the planning session, verbatim:

> *"I think the transcriber is cutting off the last half second or second of
> audio sometimes"*

## Scope

A read. **Nothing is changed by this task** — it decides what the next brief is
about. Population: Ryan's voice turns since **body 0.8.0 went live at
2026-09-18T16:32Z**, plus tonight's. Session `reachy`, with `reachy-iv` reported
separately and **never pooled with it**; turns before and after 16:32Z are never
pooled without saying so.

## The four candidates, to be ranked by what the rows show

1. An **endpoint firing on a within-utterance pause**.
2. A **final taken before the STT's last chunk**.
3. **Audio after `eos` dropped at the gateway.**
4. **The shell's capture** — body 0.8.0, live 16:32Z, the one change that could
   have introduced it.

## The reads

* **The cut, measured**: words present in the last partial and absent from the
  final. If partials are not retained, that is the finding.
* **Which of `docs/rules/voice-gateway.md`'s six turn-end paths fired**, per turn,
  with the `eos` → `final` gap. *A path that takes the final early is a different
  defect from one that waits.*
* **Post-`eos` audio**: did audio keep arriving after the final was taken, and was
  it forwarded to the STT or dropped — bytes and frames either side of the stamp.
* **The shape of the loss**: mid-word, or a lost short trailing word. These
  implicate different stages. Three examples quoted with their `run_id`s.

## A boundary, stated so the result is read correctly

**The live STT configuration on gx10-2 is not readable from gx10-1**: this
session's standing constraint is that no worker touches gx10-2 — no ssh, no HTTP,
no metrics scrape. Any endpointing or trailing-silence values cited in the gx10-1
sections below are **documentation, not measurements of the running process**, and
are labelled as such wherever they appear.

**Until gx10-2's section lands, candidate 1 can be neither confirmed nor ruled out
from this box**, and no gx10-1 section may claim otherwise.

## gx10-2: the STT's live configuration

*Reserved for the gx10-2 session (`gx10-2-composed-quokka`), read-only on its own
box: the endpointing and trailing-silence values as the running process has them,
each value's source, the model and revision, and the service version.*

*(pending)*

## Rules this task is held to

* Every number carries **n, population, span, and the query that produced it.**
* **Label INFERRED where inferred**; documentation is not a measurement of a live
  system.
* This box is UTC; another host's stamps carry that host's offset.
* **An arithmetic coincidence is not a mechanism, and a decomposition that fits is
  not one that happened.** A stage named as the cause must be shown saying so in
  its own row. *(Earned in task 46 Part Q.)*
