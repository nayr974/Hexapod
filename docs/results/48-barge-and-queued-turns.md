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

---

# Part A — all three claims confirmed, with three different mechanisms

Read 2026-09-19 08:32–08:55Z. Store `mode=ro`, nothing changed, no turn sent.
Raw: `bench/48/gx10-1/`.

## The instruments, before the numbers

**`audio.cancelled` is not a ledger row** — it is a wire frame only
(`session.py:2385`), sent only if audio had already started. The barge census is
**`run_aborted` (n=12, all `why=barge_in`)** plus **`speech_dropped` (n=25)**.

**All 25 `speech_dropped` rows are `role=speaking`, `queue_depth=0`. Not one
`role=queued` row exists.** And what writes nothing at all: a barge on an empty
floor (`floor.py:286-290`), a suppressed barge (`session.py:2491`), a
`speech_dropped` whose `run_id` is falsy (`session.py:2042`), and — the one that
matters most — **a coalesce (`engine.py:801-828`), whose only trace is a `" / "`
inside the turn text.**

**And a user turn row's `ts` is its admission time, not its commit time**: 31 of
147 user rows sit >150 ms from any final. **So the pair population was built on
`reason=final` `turn_marks`, not on turn rows.** Building it on turn rows would
have mis-ordered the very sequences under study.

## (1) The rows

145 finals, session `reachy`, 2026-09-18T16:32Z → 08:32Z, 144 adjacent pairs.
`reachy-iv` produced **zero** finals — nothing to pool, and nothing pooled.

Gap, commit(n) → speech-start(n+1) (start INFERRED from eos − diarized
`speaker.turn` width, n=135): **p5 0.47 · p10 0.76 · p25 11.4 · p50 21.1 s**.
Fully-measured alternatives: commit→eos **p5 1.32 / p50 22.2**; commit→commit
**min 0.96 / p5 1.92 / p50 22.6**.

**n = 18 pairs under 2 s.** Seven are 2-chains; **two runs of three; one run of
eight**:

> **08:10:53.996 → 08:11:11.090, eight finals** —
> `Reggie Reggie Reggie` / `Screen` / `I'm on top` / `I'm mine in the morning. Is
> that` / `That's what he was gonna say` / `I mean that's not a bad` / `` / `Not`

**One conversation shredded into eight commits**, producing **5 runs, 4 barge
aborts and 5 replies**, four of them spoken aloud in part.

**Coalescing fired four times in sixteen hours** — turn ids 6647, 6649, 6651,
6717 carry `" / "`. **5 of 145 finals (3.4 %) were absorbed; 139 got their own
run and their own reply.**

## (2) The rules as written — documentation, not measurement

* `docs/rules/voice-gateway.md:3,15-17` **declares itself a static read of
  RRRobot and warns it may be stale.**
* **On a final arriving during an in-flight run, `voice-gateway.md` is silent at
  the run level.** Its only row (`:96`) is about TTS audio. The governing text is
  `docs/rules/brain-core.md:24-26` — depth-1 queue, `" / "` coalesce, 800-char
  cap — with `:52` *"never drop a real user turn"*. Supersede exists only if the
  body sets `supersedes_run_id` (`brain-core.md:162-163`).
* **On what a barge cancels: `voice-gateway.md:83` says the reply's audio only**;
  `body-audio.md:215` adds the body's speech queue; and
  `docs/contracts/body-protocol-v1.md:574-576` **states the hole outright** —
  *"`chat.abort` cannot cancel a queued run."*

**The old app had already solved this.** `RRRobot
robot/src/rrrobot/voice/turn_route.py:46-50` carries a four-way speaker-aware
route — **NEW / MERGE / OVERHEAR / SUPERSEDE** — with **`MERGE_WINDOW_S = 12.0`**
and `MERGE_MAX_CHARS = 800` (`:39-40`); MERGE **aborted the in-flight run and
resent the joined text** (`audio_coordinator.py:1536-1539`). Its own docstring
(`turn_route.py:6-9`) says the speaker-blind version made *"ONE spoken utterance
become many brain turns."* **That is Ryan's claim 1, named in the old app's
source before this one was written.**

## (3) The code — and claim 1's exact mechanism

**`_barge_in` (`session.py:2502`) does four things** (`:2525-2532`): send
`barge_in`, `clear_floor`, `_cancel_tts`, `_finish_turn`. **It never touches
`RunEngine`.** The run dies only via a Pi round trip
(`body/shell/audio.py:2491` → `_cancel_run` → `chat_abort` →
`brain/body/server.py:532-546`).

**Voice never preempts voice**: voice and web are both priority 100
(`states.py:67-83`), so a new turn on a busy session takes the equal-priority
path `_queue_locked` (`engine.py:743-782`) — empty slot → QUEUED; occupied slot
with a queued turn under 30 s old → `_coalesce` (`:801-828`).

> **So the first and second finals of a continuation can never coalesce: the
> first is ACTIVE, not queued. Only the third and later merge.**

**That is claim 1's mechanism, exactly.** It also explains the 3.4 % coalesce
rate: coalescing only ever sees the overflow.

**What `abort` actually covers.** `floor.barge` (`floor.py:329-370`) covers the
speaking reply's audio and queued **speech**. `RunEngine.abort`
(`engine.py:900-963`) covers **the active run only** — its own docstring at
`:915-916`: *"an abort naming a queued run is a silent no-op and that turn still
runs."* It covers neither engine-queued runs nor ambient work.

**And the line that turns a hole into a behaviour**: `_finalize` defaults
**`promote=True`** (`engine.py:906`, `3597`), and `body/server.py:541-546`
**passes no override** — so **a barge does not merely fail to cancel the queued
turn, it starts it.**

## (4) Claim 3's row exists — six times

**6 of the 12 barge aborts are followed 1 ms later by a `runs` PENDING row for
the promoted queued turn.**

```
08:11:07.378  run_aborted r470181c02fc6  barge_in  heard='I mean'
08:11:07.379  runs PENDING r8cdae8b65c7a  "I'm mine in the morning. Is that match? / That's what he was gonna say."
08:11:08.188  runs STREAMING              -> spoke 640 ms, barged again at 08:11:10.382

08:11:10.388  run_aborted r8cdae8b65c7a  barge_in  heard='No.'
08:11:10.389  runs PENDING rfeb40a584a83  "I mean that's not a bad guess. / No."
              -> outcome=spoken, spoken_ms=12320
```

**That second block is Ryan's sentence, literally**: *"even when the barge cuts it
off it is still responding to the next, earlier, turn."* The 12.3 s of speech at
08:11:15 answers material from five seconds earlier — and four seconds after
that, the fragment `Not` gets its own run and its own reply: *"Not what? The
sentence got cut off."*

## (5) Candidates, sized — nothing chosen

Coverage of a continuation window N on commit(n) → final(n+1), 144 pairs:

| N | 1.0 | 1.25 | 1.5 | 2.0 | 3.0 | 4.0 | 5.0 | 8.0 | 12.0 |
|---|---|---|---|---|---|---|---|---|---|
| caught | **0** | 3 | 4 | 9 | 18 | 22 | 25 | 30 | 35 |
| % of 144 | 0.0 | 2.1 | 2.8 | 6.2 | 12.5 | 15.3 | 17.4 | 20.8 | 24.3 |

Restricted to the 35 pairs plausibly one utterance (arrival ≤12 s): **25 % →
1.98 s · 50 % → 2.99 s · 70 % → 4.67 s · 90 % → 8.98 s.**

**N below 1.0 s catches nothing**, and that is structural: `eos → commit` is
already 352 ms and the final lands ~470 ms after eos, so **the floor on any
arrival gap is ~1 s.** RRRobot's own merge window was **12.0 s**.

**The candidate's second clause — *"before that run's first audio"* — is the
stronger filter, and it would have caught none of them.** In the run of eight,
**every one of the four barges arrived after the previous run's first audio**. A
window gated only on N ≤ 3 s would have caught five of the seven pair boundaries.

**The barge-semantics candidate** ("cancel the current reply and every queued
reply to earlier turns") changes exactly the six promotions above: it would have
suppressed **12,320 + 640 + 21,000 + 18,360 ms** of speech answering overtaken
turns. **It would not have reduced the number of committed turns** — that is
claim 1's fix, not this one.

## What must not be quoted from Part A

* **"Coalescing handles continuations."** It absorbed **3.4 %**, and by
  construction it cannot see the first-to-second boundary at all.
* **Any N as chosen.** Ryan chooses; these are coverage levels.
* **The 12 barge aborts as the barge count.** A barge on an empty floor, a
  suppressed barge, and a coalesce all write nothing.
* **`voice-gateway.md` as the rule.** It declares itself a possibly-stale static
  read; `brain-core.md` and `body-protocol-v1.md` govern.

---

# Part C.0 — the run of eight, predicted BEFORE the build exists

**Written 2026-09-19 08:41Z, with no route, no merge and no barge change on
disk.** Pre-registered so it cannot be fitted to whatever gets built.

**The semantics ruled** (from Ryan's words and the old app): **the newest
utterance wins** — a barge cancels the current reply *and every queued reply to
earlier turns*, and `_finalize` does **not** promote on a barge — and **a
continuation is one turn**: a final from the same speaker inside the merge window
aborts the in-flight run and resends the joined text, **regardless of whether
audio has started**. Defaults carried from RRRobot: **12.0 s**, **800 chars**.

## The input, unchanged, from Part A's rows

08:10:53.996 → 08:11:11.090, **eight finals in 17.09 s** (mean gap 2.44 s, every
gap well inside 12.0 s):

`Reggie Reggie Reggie` / `Screen` / `I'm on top` / `I'm mine in the morning. Is
that` / `That's what he was gonna say` / `I mean that's not a bad` / `` / `Not`

**What it actually did:** 5 runs, 4 barge aborts, **5 replies**, four spoken
aloud in part — including 12,320 ms answering material five seconds overtaken.

## What the ruled semantics must produce

1. **One turn, not eight.** Every gap is inside the window, so each final merges
   into the live turn.
2. **Seven aborted runs and one spoken reply** — each arriving final aborts the
   in-flight run and resends; only the last survives to speak.
3. **Zero promoted replies.** No `runs PENDING` row 1 ms after a `run_aborted`.
4. **Zero replies to overtaken turns.** The single reply answers the **joined**
   text, and no reply answers a fragment that a later fragment superseded.
5. **The joined text contains all eight fragments in order**, under the 800-char
   cap (these total far below it).
6. **The empty final (`''`) must not create or extend a turn**, and must not be
   joined as an empty segment.

**If the build produces eight turns, or any promoted reply, or a reply to a
superseded fragment, it has not implemented the ruling** — whatever the unit
tests say.

## The thing this prediction cannot settle

**Same-speaker.** The old app's route was **speaker-aware**; this one has a
diarizer label. **Every merge above assumes all eight fragments carry the same
speaker label.** If the diarizer splits them, the route will not merge them and
the prediction fails **for a reason that is not the route's logic**. Part A must
read what same-speaker meant in `turn_route.py` against what the label means
here, and **OVERHEAR and SUPERSEDE are lifted only where the label decides them
and recorded untested where it does not.**

---

# Part A.2 — the old app's route, and the veto tested against the rows

Read 2026-09-19 08:44–08:52Z. `~/Repos/RRRobot` read-only and unmodified; store
`mode=ro`; nothing changed.

## The four cases, and the thing to notice in them

`turn_route.py:67-91`:

```python
    if i.phase_idle:
        return Route.NEW
    same_speaker = bool(i.speaker) and bool(i.inflight_speaker) and i.speaker == i.inflight_speaker
    if (same_speaker
            and i.speaker_epoch == i.inflight_epoch      # never merge across a diarizer reconnect
            and i.inflight_age_s < MERGE_WINDOW_S
            and len(i.inflight_text) + len(i.text) < MERGE_MAX_CHARS):
        return Route.MERGE
    ...
    return Route.SUPERSEDE
```

**`same_speaker` requires both labels truthy AND equal — a positive-identity
test.** So in the old app **an absent label falls through to SUPERSEDE**, which
means **RRRobot's route would have failed the mid-sentence pause case too**
whenever the diarizer went quiet or renumbered.

**The veto ruled for this build is therefore an improvement on the old app, not a
port of it.** That is worth saying plainly: we are lifting its structure and
**correcting its test**.

## The constants are unsourced — both of them

**`MERGE_WINDOW_S = 12.0`: no derivation exists anywhere searched.** The
implementation plan states *"`_MERGE_WINDOW_S = 12` (staleness)"* with no number
behind it; the commit does not mention it. **`MERGE_MAX_CHARS = 800`** mirrors
`_SUPERSEDED_MAX_CHARS`, whose comment is a **rationale** ("can't grow without
bound"), not a measurement — and this repo's `QUEUE_COALESCE_MAX_CHARS = 800`
cites *that* circularly.

**Both are carried as the old app's values, unsourced.** Part A §5's coverage
table is the only sizing evidence that exists, and it is what Ryan reads.

## MERGE's order of operations, which lifts verbatim

`supersedes_run_id` is **captured before the cancel clears it**; the cutoff
directive is rendered only if the reply was audible; the text is joined; the
cancel bumps the generation, records the dropped run, spawns `chat.abort`, **and
calls `interrupt()` only when the reply was audible**; `play_chirp=False`; the
speaker/epoch/timestamp are **re-stamped, so the window re-extends per fragment**;
and batched finals park until the ack so the supersede chain cannot break.

## Same speaker then, versus the label now

**Then**: a **transcript-level** speaker (`speaker_0..3`) plus a per-connection
`speaker_epoch`; a reconnect renumbers from `speaker_0` with a fresh epoch —
hence the epoch guard. **A per-connection cluster label, not an identity.**

**Now**: the STT tags **words**, not turns; there is no transcript-level speaker
and no change signal, and the gateway reduces by majority. Its own docstring is
the honest statement: within one transcription the ids are *"a stable identity
handle"*; **"Across an utterance boundary they cannot be relied on, and that is
the strongest true statement available."**

**Same family of signal, weaker instrument — but with one signal RRRobot never
had: `speaker_bindings`, keyed `<epoch>:<turn_seq>:<speaker_N>`, face-bound to a
name and never inherited by a later turn.**

## The veto against the rows

**The eight fragments (08:10:53.996–08:11:11.091Z, n=8):** **all eight
`speaker_1`, `split=false`, `majority_fraction=1.0`, one socket.** Four of the
five committed turns are **face-bound to `Ryan`** (0.939–0.983).

> **7 of 7 boundaries permitted. Zero refusals, and none on a confirmed
> difference. Part C.0's assumption holds on the worst observed case.**

**The 35 plausibly-one-utterance pairs (arrival ≤12 s, of 143 adjacent):**

| outcome | n |
|---|---|
| permit — both labelled, same | 19 |
| permit — label absent or refused on one side | **12** |
| permit — cluster differs but **the bound name is the same (`Ryan`)** | **2** |
| refuse — cluster differs, neither side name-bound | 2 |

**Zero pairs refuse on a name difference.** And the two in the third row are the
decisive ones: at 08:16:01Z the cluster label **flipped mid-conversation while
the person did not**, and the binding says `Ryan` at 0.916. **A merge gated on
cluster equality would have wrongly refused both.**

Of the two refusals, one has a plausible second witness (a track entered with no
leave) and the other had only `id:Ryan` present — **so the second witness clears
it and the merge is permitted.**

> **At most 1 of 35 pairs refuses, and that one rests on an inferred presence
> count. 12 of 35 have no usable label at all and are carried by the window.**

**So the label cannot carry the merge, and does not need to.** The rule falls to
**the window plus the room's presence count**, and **the label is recorded
UNTESTED as a veto**: it never fired on a name, and fired on a cluster difference
twice where the name proved it wrong.

**An instrument gap the build must close**: `n_present` is **not recorded per
turn** — 16 rows exist in the whole store, none after 01:57Z — and it is computed
live from `state.room_now` (`brain/turn/gates.py:512-524`). **The veto's second
witness is therefore unauditable today**, and every presence claim above is
INFERRED from `person.enter`/`leave` transitions.

## Which of the four can be lifted today

**MERGE needs a label only to veto; OVERHEAR and SUPERSEDE need one to decide.
That is the line.**

* **NEW** — liftable, needs no label.
* **MERGE** — **liftable today**, with the veto **inverted** from RRRobot's
  positive test. Veto sources ranked: **bound name differs** (authoritative) >
  **cluster differs AND `n_present` > 1** (second witness — *and `n_present` must
  be recorded on the row or the veto is unauditable*). Absent or refused label →
  **merge**.
* **OVERHEAR** — **guesswork today; record UNTESTED.** It must positively
  identify a *different known* speaker in order to decline to cancel a reply, and
  the cluster label cannot supply that: it flipped on the same person twice in 35
  pairs and was absent on 12. The destination exists (`turns.source='overheard'`)
  and the wake-names exist; **only the identity half is missing.** It becomes
  implementable when **both** sides are name-bound — true for 2 of 35 pairs.
* **SUPERSEDE** — **liftable as the fallback** (it is "everything else" and needs
  no label), **but its speaker-discriminating sense is UNTESTED**: "a different
  speaker with the name" cannot be told from a wobbling cluster today.

## What must not be quoted from Part A.2

* **"We ported the old app's route."** We lifted its structure and **corrected its
  speaker test**; the original would have failed this case too.
* **12.0 s or 800 chars as validated.** Both unsourced.
* **Any presence count as recorded.** `n_present` is not on the rows.

---

# Part C.1 — the replay, scored against the prediction

Built 2026-09-19 08:49–09:28Z. The prediction in C.0 was published **before any
route existed**; this is what the build actually produced, point by point.

| C.0's prediction | outcome |
|---|---|
| 1. One turn, not eight | **PARTIAL** — one reply, one assistant row, one joined text, `merged_fragments=6` — **but 7 user `turns` rows** |
| 2. Seven aborted runs, one spoken reply | **SIX aborted, one spoken** |
| 3. Zero promoted replies | **met** |
| 4. Zero replies to overtaken turns | **met** |
| 5. Joined text, all fragments in order, under the cap | **met** |
| 6. The empty final creates no turn and joins no empty segment | **met** |

## Point 2: the prediction was internally inconsistent, and the build found it

**C.0 predicted seven aborts. Six is correct, and the reason is C.0's own point
6.** Seven counts an abort for the empty final — which point 6 forbids. **Eight
finals, one of them empty, give seven runs, six aborted, one spoken.** The
prediction contradicted itself and the replay is what exposed it.

**That is the value of pre-registering.** A prediction written afterwards would
have said six, matched, and taught nobody anything.

## Point 1: partial, and the remainder is not the route's to fix

One reply, one joined text — **but `turns` is append-only**, and "revise the row
in place" needs an `UPDATE` this store has only for `speech_outcome`. So the
fragments each leave a row even though they produce one turn. **That is a store
contract change, not a route change**, and it is recorded here rather than
asserted away or quietly dropped from the prediction.

## The route as built

`route_final`: idle → NEW; **empty final → NEW** (point 6 as a *route condition*,
not a caller's courtesy); veto → SUPERSEDE; `age ≥ window` or `joined ≥ cap` →
SUPERSEDE; else MERGE.

**`merge_veto` is "NOT a different confirmed speaker", never "the same
speaker"**, ranked: both bound names present and differing → **refuse**; **bound
names agree → permit, cluster not consulted** (the 08:16:01Z case); `n_present ≤
1` → permit; absent label → permit; **differing epoch → permit**; cluster differs
**and** `n_present > 1` → refuse.

**The differing-epoch permit is a documented departure from RRRobot**, which
vetoed on it. The reasoning: across an epoch the labels are **incomparable, not
disagreeing** — and a veto needs a *confirmed difference*. The module comment
carries the numbers: **RRRobot's positive-identity gate refuses 14 of 35 pairs; a
cluster-equality gate wrongly refuses 2.**

**OVERHEAR is not built and is recorded UNTESTED** in the docstring with its
reason. **SUPERSEDE's speaker-discriminating sense is likewise UNTESTED**; it is
lifted as the fallback only.

**Not ported, and recorded as such**: the batched-final park, because `submit` is
awaited here and the run id is in hand.

## The barge

`abort(..., drop_queued=)`; `body/server.py` computes `barge = why.is_body_barge(reason)`
and passes **`promote=not barge, drop_queued=barge`** — so a barge no longer
*starts* the queued earlier turn, and the drop **writes a row** carrying the
barging run's id.

## The instruments Part A had to work around

`speech_cancelled` (`audio.cancelled` as a row, written on **every** cancel, with
`notified` recording whether the frame went), `turn_merged`, `turn_coalesced`
(with `capped`), `queued_run_dropped`, and `turn_admitted` carrying **`commit_ts`,
`commit_source`, `commit_to_admit_ms`, `n_present`, `n_present_fresh`,
`merged_fragments`**. Five surfaces, five fixtures, `row_keys_lint` clean on 20
files.

## One thing weaker than specified, said out loud

**The veto's first witness on the *arriving* fragment.** A fragment has no
`turn_seq` yet, so it can carry no `speaker_bindings` row of its own;
`_recent_bound_name` resolves it by walking back up to 8 turn seqs for its
`(epoch, speaker_N)`. **Unresolvable → None → not a difference → merge.** It is
weaker **only in the permissive direction**, and it is commented as such at the
call site.

## Tests

`tests/rules/test_turn_route.py`, 13 tests. **Before** (pre-build configuration —
`merge_window_s=0.0`, barge abort with no override): C.0 gives `aborted=0,
spoken=2, assistant_rows=2`, and the barge issues **2 stream requests** — the
queued earlier turn promoted — with **zero** `queued_run_dropped` rows.
**After**: 13/13.

**Whole tree: `5657 passed, 12 skipped, 1 xfailed`** (`-p no:randomly`), ruff
clean on every file touched.

## What must not be quoted from Part C.1

* **"One turn, not eight" as met.** One *reply* and one joined text; **seven turn
  rows remain**, pending a store-contract change.
* **The epoch permit as RRRobot's behaviour.** It is a deliberate departure.
* **The veto as symmetric.** Its arriving-side witness is weaker, and permissive
  when it fails.

## The publish

**Restart taken 2026-09-19 09:29:31Z, announced before it was taken; brain up at
09:29:34Z on `f5f0250`.** The shell reattached 1.7 s later —
`robot robot-89091e99 connected to session reachy` at 09:29:35.748 — with the
voice socket open (`drive=False, speak=True, driven_ok=True, vad=True`) and the
gaze relay up. `/health`: `prefix_tokens 14400`, `max_blocks 16`, `open_mics 1`,
periodic warm running with **0 errors**. Body telemetry live, **0 errors**. Run
field clean.

**101 lines since startup-complete, zero ERROR, CRITICAL or Traceback.**

### And the route is still entirely unexercised

**No turn has arrived since the restart.** Ryan last spoke at **09:10:09Z**,
nineteen minutes *before* it. As of 10:59Z: **0 turns, 0 runs, and zero rows on
every one of `turn_merged`, `queued_run_dropped`, `turn_coalesced`,
`speech_cancelled` and `turn_admitted`.**

**So nothing here is evidence that the route works on real speech.** Its first
evidence is his next utterance. The build satisfies C.0's replay from recorded
rows; **it has never run against a live microphone.**

### Two readings of my own that were wrong, recorded because the pattern is one thing

Shortly after the restart I reported tracebacks and nearly chased them. They were
the **old process tearing down**. The filter was
`awk '$0 >= "2026-09-19 09:29:40"'`, and a continuation line reading `Traceback
(most recent call last):` **starts with `T`, which sorts after `2`** — so **every
traceback in the file passed it.**

Minutes later, checking the shell, I read `body: {connected: null, robot: null,
version: null, session: null}` and was about to report it detached. **Those four
keys do not exist**; `body` carries `brain_id`, `instance_id`, `telemetry`,
`gaze_relay`, `rest_watch`, `sfx`, `look_at`, `emotion`, `gesture`, `source`.

**Both are the same error as this task's own "median cut 6 words": an absence my
query manufactured, read as a fact about the system.** The rule that catches all
three is already in this file — **an impossible result is the instrument before
it is a finding** — and *"the robot silently detached at the exact moment of a
clean restart"* should have failed it on sight.

**One item recorded, not chased**: `sqlite3.ProgrammingError: Cannot operate on a
closed database` on the shutdown path — a writer outliving its reader.

---

# Part D — the route on Ryan's live speech, content and all

**19:56Z, 2026-09-19.** The first real exercise of the route, and the first
evidence that is not a replay.

## The sequence, with its text

```
19:56:34.392  user   "Yeah, we're good. We're fluffy, but they were like W a little bit watery."
19:56:37.461  turn_merged fragment_seq 1
19:56:37.463  user   "... Yeah, I'm just curious. So much"                 merged_fragments 1
19:56:39.426  turn_merged fragment_seq 2
19:56:39.431  user   "... On you and I."                                   merged_fragments 2
19:56:40.961  turn_merged fragment_seq 3
19:56:40.965  user   "... Unfortunate."                                    merged_fragments 3
19:56:46.525  assistant — ONE reply
```

**The joined text the last run carried:**

> *"Yeah, we're good. We're fluffy, but they were like W a little bit watery.
> Yeah, I'm just curious. So much On you and I. Unfortunate."*

**And the reply answered both halves of it:**

> *"[EMOTION:thinking] Watery fluffy is just the same thing said twice.
> [LOOK:ryan] Too much heat, too slow — the water leaves the eggs and sits on
> top. High and fast is the whole trick.*
> *On you and I — yeah. Unfortunate, and I don't have a fix for it."*

**Four fragments, one turn, one reply, and the reply addresses the whole
utterance rather than its first fragment.** The runs behind it: five started,
four aborted `why=superseded`, **one FINAL.**

**The join is a space, not `" / "`** — matching RRRobot's MERGE
(`text = f"{prev} {text}"`) rather than the queue's coalesce separator, which is
what Part A specified.

## All eight merges of the evening

| at | fragments | outcome |
|---|---|---|
| 19:56:07 → :12 | 2 | one reply — *"Ryan, I don't have eggs…"* |
| 19:56:18 → :21 | 3 | one reply — *"Right. Salt and pepper…"* |
| 19:56:37 → :40 | 3 | one reply — the sequence above |

**Eight `turn_merged` rows across three utterances, each collapsing to a single
reply.** `merged_fragments` increments 0→1→2→3 within each, and `fragment_seq`
matches.

## What this shows, and what it does not

**It shows the control flow and the content.** Against this morning's untreated
run of eight — **five runs, four barge aborts, five replies, four spoken aloud in
part** — the same shape of speech now produces **one reply that answers what he
actually said.**

**It does not show the barge's queue-drop working.** `queued_run_dropped` is **0**
and `queue_depth` is **0 on all 25 `speech_cancelled` rows** — **nothing has
queued**, because the merge catches continuations before they reach the queue.
**That is the right kind of zero and it is not evidence.**

## And the fragments show task 47's defect, unchanged

Read the fragments as text: **"like W a little bit watery"**, **"So much"**,
**"Okay, what else? Just. I"**, **"Ah, wha"**. **The merge is joining fragments
that are themselves cut mid-phrase** — which is exactly the **0.35 s eager
commit** results 47 measured, and it is untouched by this task.

**So 47 and 48 are visibly separate problems in the same rows**: task 48 stopped
the robot answering four times; **task 47's cut is still shredding the sentence
before 48 ever sees it.** The joined text is right *given the fragments*; the
fragments are not what he said.

## What must not be quoted from Part D

* **"The barge semantics are proven."** Only the merge path fired; the queue-drop
  has had no occasion.
* **The joined text as what Ryan said.** It is what the STT gave us, and 47's
  cut is in it.
* **n=3 utterances** as a rate of anything.

# Part E — the confirmation read after the 21:34 restart, and the empty set in it

**Continues Part D; it does not replace it.** Part D is still the route's live
evidence. This part exists because the **twelve turns of
2026-09-19T22:07:17.366Z–22:13:17.858Z** were read as task 48's confirmation,
and they are not one. Read-only, `sqlite3 -readonly`, every number beside its
query.

**Why those twelve were read at all:** the brain was restarted at
**21:34:11.042Z** — `select key, ts, updated_at, writer from state where
updated_at>='2026-09-19T21:33:00Z' and updated_at<='2026-09-19T21:36:00Z"` →
`schema_version | … | 2026-09-19T21:34:11.042Z | brain.store.migrate`. The twelve
are the first live turns after it.

## The honest half first: the twelve exercise the route not at all

**Adjacent utterance gaps.** `with u as (select id, ts, row_number() over (order
by ts) rn from turns where session_id='reachy' and role='user' and
ts>='2026-09-19T22:07:00Z' and ts<='2026-09-19T22:14:00Z') select a.id||'->'||
b.id, round((julianday(…b.ts…)-julianday(…a.ts…))*86400.0,3) from u a join u b on
b.rn=a.rn+1`:

| pair | gap |
|---|---|
| 6815→6817 | **23.932 s** |
| 6817→6819 | **23.750 s** |
| 6819→6822 | **62.271 s** |
| 6822→6825 | **29.183 s** |
| 6825→6827 | **202.763 s** |

**n = 5 adjacent pairs, zero inside the 12.0 s window.** The tightest is
23.750 s — **1.98× the window**.

And the window is not the only condition. `engine._route_for` is reached only
from inside `if turn.priority <= active.priority`, i.e. **only while a run is
still in flight**. Every previous run had reached FINAL first: slack between
FINAL and the next final was **18.939 / 20.414 / 50.834 / 23.467 / 199.053 s**.
Ryan did not speak over the audio either — reconstructing playback end as
`anchor_ts + marks_ms.first_audio + pcm_seconds` from `turn_marks`, the silence
before each next utterance was **3.514 / 11.232 / 20.763 / 7.135 / 187.683 s**.

`select json_extract(json,'$.run_id'), json_extract(json,'$.merged_fragments')
from ledger where source='gateway' and json_extract(json,'$.event')=
'turn_admitted' and json_extract(json,'$.session_id')='reachy' and
ts>='2026-09-19T22:05:00Z'` → **`merged_fragments: 0` on all six.**

## Both controls, beside their zeros

A zero that cannot fail is not a measurement. Both of these were run twice, the
second time on a window known to contain the thing:

```
select count(*) from runs
 where ts >= strftime('%Y-%m-%dT%H:%M:%SZ','2026-09-19 22:07:17')
   and ts <= strftime('%Y-%m-%dT%H:%M:%SZ','2026-09-19 22:13:18')
   and state='ABORTED';
```
→ **window = 0**, **control at 19:56:00–19:57:00 = 11**.

```
select count(*) from ledger where source='gateway'
 and json_extract(json,'$.event') in ('run_aborted','speech_dropped','speech_cancelled')
 and ts >= '2026-09-19T22:07:00Z' and ts <= '2026-09-19T22:14:00Z';
```
→ **window = 0**, **control at 19:56:00–19:57:10 = 40**.

(`turns.ts` is ISO-8601 with a `T`; the `strftime('%Y-%m-%dT%H:%M:%SZ', …)` form
is load-bearing. `datetime('now', …)` matches every row of the day, because
`'T'` (0x54) sorts above `' '` (0x20).)

**So: reading the twelve turns as a confirmation of task 48 is reading an empty
set.** Six well-spaced exchanges, no collision, no barge, no merge. They confirm
only that the route stayed out of the way of speech that never needed it. That
is worth knowing and it is not what it was taken for.

## What the store does confirm, and where it lives

`select count(*) from ledger where json_extract(json,'$.event')='turn_merged'` →
**8, all time**, spanning **19:56:07.205Z .. 19:56:40.961Z** — 33 seconds,
**pre-restart**. Control on the same extractor: `turn_admitted` → 48 rows. **All
eight merges in the store's entire history are Part D's burst**, and task 51's
cutter fix and the console fix were not yet running under them.

Every merge sat well inside the window — `inflight_age_s` **3.227, 5.742, 1.204,
1.719, 0.978, 3.069, 1.964, 1.531 s** against `window_s: 12.0`, `veto: null`,
`n_present: 1` on all eight. **Every pair inside the window merged; none was
vetoed.**

## Ryan's complaint, and that it does not reproduce

> *"I've also observed responses queue up, even when the barge cuts it off it is
> still responding to the next, earlier, turn."*

**The queue was empty at every barge.** `select ts, run_id, why, queue_depth,
unspoken_chars from ledger where source='gateway' and event='speech_dropped' and
ts>='2026-09-19T19:56:00Z' and ts<='2026-09-19T19:57:10Z'` → 4 rows, **all
`queue_depth: 0`**:

```
19:56:15.394Z rda6483c5aa41 barge queue_depth=0 unspoken=39
19:56:18.522Z r37711c4c855d barge queue_depth=0 unspoken=0
19:56:25.301Z rffda966543d4 barge queue_depth=0 unspoken=11
19:56:33.173Z r91f177f5e877 barge queue_depth=0 unspoken=4
```

**And not one superseded fragment-run ever produced a reply.** `select run_id,
count(*) from turns where role='assistant' and run_id in ('r91f7cc713540',
'r8a217c38a3cf','r50663ef49f33','r2338c551f159','r1e0770766e94','r36da510ef25f',
'r2f3162a86c84','r27cbb1058cc4') group by 1` → **empty**. Control, identical
form on the three runs that survived their chains → **`rda6483c5aa41=1`,
`rffda966543d4=1`, `ra1607cf57d4c=1`**. Eight superseded runs, eight assistant
rows that do not exist; three surviving runs, one row each.

**The line doing it is `engine.py:3995`** —
`if state is not RunState.ABORTED or reason != MERGE_REASON:` — which skips
`_persist_assistant_turn` on a `superseded-merge` abort. `why.py:156` maps that
reason to the `run_aborted` row's `why=superseded`, which is what the eight
engine-origin aborts of the burst carry; the three `why=barge_in, origin=body`
aborts **do** write their partial rows, and that asymmetry is deliberate.

**The complaint does not reproduce in these rows.** Every barge found an empty
queue, every supersede wrote no reply, and each reply that was spoken belonged to
the newest turn at that instant.

## The merge-quality question — the failure mode worse than the problem

Two genuinely separate questions welded into one answer is the way this route
fails badly. **Zero instances in the eight.**

* **Chain B** — *"Okay, what else? Just. I Salt and pepper. All"* — is an ugly
  join, and it is **STT shredding one breath-run**, not two thoughts: the gaps
  are **1.204 / 1.719 / 0.978 s**. Merging is the right call and the ugliness is
  task 47's, as Part D already says.
* **Chain C** is the arguable one. *"…a little bit watery."* and *"Yeah, I'm just
  curious. So much On you and I. Unfortunate."* can be read as two thoughts, and
  a strict reading would call them two turns. Gaps **3.069 / 1.964 / 1.531 s**,
  `n_present: 1`, bound name `Ryan` where present — and **the weld cost nothing**,
  because the reply answered both halves (Part D quotes it in full).

## One thing in these rows that is NOT the route working

Turn **6787** was admitted with `text = ''`, `speaker: null`, `trigger: "voice"`,
`via: "voice"` (`turn_admitted` 19:56:15.577Z, run `r37711c4c855d`) and bought a
full run **and a spoken-then-cut reply** — *"Ah, there it is. The two Ryans are
back to being one."* `route_final` refuses an empty final (Part C.0 point 6) —
but **only on the collision path**. Here the previous run had been barge-aborted
176 ms earlier (`run_aborted` rda6483c5aa41 at 19:56:15.401Z), so nothing was in
flight and the ordinary NEW path admitted it.

**An empty voice final can still buy a run and a reply when the slot happens to
be free.** Outside the ruling as written. Recorded, not chased.

## What must not be quoted from Part E

* **"The twelve turns confirm the route."** They contain no collision at all.
  This is the part that says so.
* **"The barge queue-drop is proven."** `queue_depth: 0` at every barge means
  **the queue never filled**, which is the merge catching continuations upstream.
  It is the right kind of zero and it is still not evidence that the drop works.
* **n=8 merges / 3 chains / 33 seconds** as a rate of anything.
* **The 19:56 rows as post-restart evidence.** They are two hours before it.
