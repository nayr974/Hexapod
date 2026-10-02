# Results 133: a self-started turn confirms the person before it speaks

**Box:** gx10-1. **Brief:** `docs/tasks/133-phantom-confirmation-before-speech.md`.
Started 2026-10-02T06:5xZ on Ryan's report. Part A is read-only; no restart.

## Ryan's words (verbatim, 2026-10-02 06:4xZ)

"the robot occassionally sees phantoms and asks for names. Typically it takes a
camera read, then determines nobody is actually in frame but asks for a name
anyways or for the phantom to move closer. Instead of the active speech turns
handling this, maybe the inner voice should run this same style of confirmation
before actioning a speaking turn"

## A.1 The census first, each name against its writer

| name | writer |
|---|---|
| `wake` | `brain/row_keys.py:459`; the mind loop's presence wake, `mind_loop/loop.py:140-183` behind `BRAIN_MIND_PRESENCE_WAKES` |
| `camera` (tool) | `brain/tools/camera.py:677` |
| `tool_calls` columns | `id, ts, writer, run_id, name, arguments, result, ms, error` |
| `turn_admitted.trigger` | `'presence'` for a wake, `'voice'` for him |

## A.2 THE DOMINANT MECHANISM IS THE BRIEF'S THIRD: THE READ IS NEVER MADE

    SELECT json_extract(json,'$.session_id'), COUNT(*) FROM ledger
     WHERE json_extract(json,'$.event')='turn_admitted'
       AND json_extract(json,'$.trigger')='presence' AND ts>='2026-09-28T00:00:00Z'
     GROUP BY 1
    -> session 'reachy': 72        (the only session with presence wakes in the window)

Per-run, joining `tool_calls` on `run_id` for `name='camera'` and `turns` for the
assistant outcome:

| since the 09-28 B.3-B.6 landing | | the week before, 09-21 to 09-28 | |
|---|---|---|---|
| presence runs (session `reachy`) | **72** | | **51** |
| made a camera read | **2** | | **2** |
| spoke (`spoken`/`cut` and `spoken_ms`>0) | **66** | | **45** |
| read AND spoke | **1** | | **2** |

**So 70 of 72 presence wakes spoke without reading the camera at all.**

**And the reads are not merely unattributable — that was checked first:**

    SELECT COUNT(*) FROM tool_calls WHERE name='camera' AND ts>='2026-09-28T00:00:00Z'
    -> 12,  of which 0 have a null run_id
    their runs' triggers: ('voice','reachy') 10 runs, ('presence','reachy') 2 runs

**Every camera call in the window is attributable, so the 2 is real and not an
artefact of the join.**

**What this does to his sentence, stated without resolving it by assumption.** He
said the robot *"occasionally sees phantoms"* and then *"typically it takes a
camera read"* — so his "typically" may be scoped to *when it sees a phantom*, and
phantom wakes may simply be 2 in 72. **The mechanism to fix is the same either
way, and it is the brief's third candidate rather than its first.**

## A.3 On BOTH of the two that did read, the read landed after STREAMING began

    r7ddb76c0d7d9   admit 09:04:19.726   STREAMING 09:04:21.355
                    camera read 09:04:37.471  ok=true, 8,691 ms, description 816 chars
                    FINAL 09:04:44.191   -> spoken, 26,170 ms
    r4dd7b8d5f8f0   admit 00:15:43.862   STREAMING 00:15:50.047
                    camera read 00:16:02.728  ok=true, 12,680 ms, description 1,339 chars
                    FINAL 00:16:09.570   -> cancelled, 0 ms

**The read began 16.1 s and 12.7 s AFTER the run was already STREAMING.** So the
brief's second candidate is confirmed too, on the whole of its population: the
turn had committed to speaking before the read was requested.

## A.4 THE FINDING THAT RESHAPES PART B: the camera tool has no verdict

Key-name census over **all 189** camera results, not one row:

    ok 189 (bool)   description 177 (str)   frame 177 (str)   tier 171 (str)
    error 12 (str)  aborted_for_voice 5     look_ms 5         onset 5 (dict)

    keys matching person|people|present|nobody|count|face|empty|roster:  NONE

`description` is prose: n=177, min 61, median 98, max 1,908 chars.

**So the brief's step 2 — "how many of those reads found no person, by its key" —
cannot be answered as written, because there is no such key.** "Nobody is in
frame" exists only inside the model's own paragraph.

**And that reframes the cause.** The model is not ignoring a verdict; **there is
no verdict for anything to ignore.** It writes a description, reaches a conclusion
in prose, and then acts on its own recollection inside a turn already committed to
speech.

**Part B accordingly (ruled by the planning session, recorded here):** the
confirmation **cannot read the roster alone, because the roster IS the phantom** —
the detector tracked a false face, so `n_present` says 1. **The camera's
description is the independent modality**, so it becomes structured: the describe
call gains a closed second question, **`people_in_frame: <int>`**, parsed into a
sibling key of `description` and stripped from the prose (task 132's two-line
technique; unparseable → null), added to the result's documented key list and its
test. **The wake path FAILS CLOSED:** the inner voice reads before any speaking
turn, and only `people_in_frame >= 1` actions one; null or 0 writes the
confirmation row and ends. The prompt line's **parse rate is measured on a Tier B
stand-in first** (40 frames, with and without a person, interleaved) before it
lands on Tier A's camera prompt. The cost to a real greeting — wake to first
speech, before and after — is a number to be reported, not assumed small.

## A.5 Not established

- Whether the 2 reads are the phantom instances he means, or whether phantom
  wakes and camera reads are independently rare. Separating them needs a phantom
  marker on the wake, which does not exist.
- The spoken shape (name-asks, come-closer asks) is **not counted here.** With a
  population of 2 read-and-spoke turns, a classifier over the robot's words would
  be describing two sentences, and the brief's purpose for that count — sizing the
  residue — is already answered by 70-of-72.
