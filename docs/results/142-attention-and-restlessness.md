# Results 142: attention that lingers on the person (PARTS 0 AND 2)

> ## PAUSE STATE — gx10-2, 2026-10-06T07:3xZ (Ryan: "after the current tasks are complete let's shut down for now")
>
> **PART 3 IS NOT STARTED.** It was not within one receipt of done — no line of it is
> written — so this box stopped at a clean committed point rather than beginning a
> build it could not finish. Nothing of gx10-2's is uncommitted and nothing is unpushed.
>
> **LANDED ON ORIGIN (gx10-2), each verified by `merge-base --is-ancestor` after its push:**
>
> | hash | what | receipt |
> |---|---|---|
> | `22f041ea` | 141 commit 2a: the two receptivity posteriors, `people.record_key_for`, the nightly faculty at order 97 | `gates141c2`, four exits 0, 7,874 ×4 |
> | `1d1552e8` | 141 commit 2b: the gate's INITIATED draw, the answerer's plainer rule, and the four unwired things | same |
> | `64a31241`, `3efbe927`, `cf35b116` | results 141, `bench/141`, the query plan, the receipt and hashes | same |
> | `c484c832` | 142 Part 2: a look and the robot's own thought raise attention | `gates142p2`, four exits 0, 7,887 ×4 |
> | `36a904c2`, `86f37b5c`, `d935a797` | `tools/four_gates.sh` tracked and tested; §11.2's wording; the lost `DIR="$1"` | `gates4gates2`, four exits 0, 7,924 ×4 |
>
> **BUILT AND UNPUSHED: nothing.** **WORKTREES: none** beyond the main checkout.
> **TRANSIENT UNITS: none** left (all `--collect`ed). **WATCHERS: none running**, verified
> by a `/proc` walk excluding the searcher's own pid.
>
> **THE SPEECH PATH IS LEFT SERVING, read by LISTING the unit names rather than guessing
> them:** `stt-nemo-speech`, `stt-second-pass`, `tier-b-qwen36-a3b` (+ its watchdog),
> `tts-qwen3-vc` and `hexapod-1hz` are all `loaded active running`, untouched by this
> session. `tier-b-vllm.service` reads `not-found`, which is the EXPECTED state of the
> superseded 4B unit: it was installed by `link` and `disable` removes a linked unit, so
> the way back is `link` then `enable --now`, not two commands. **My first read of this
> asked for `nemo-speech` and `qwen3-35b-a3b`, both `not-found`** — the LoadState-first
> rule caught it as "I could not find it" rather than "it is not running", which is the
> difference that once started a 27B stand-in beside the live engines (task 99 G.1).
>
> **THE KNOB'S WINDOW, NOT A PRESENT TENSE — SWEPT 2026-10-09T19:07:24Z.** This paragraph
> read "`BRAIN_SOCIAL_MOMENT=0` on the robot since 2026-10-06T03:24:17.528Z" and
> that stopped being true twice. The knob went to **1 at 2026-10-08T08:04:14.606Z**
> (brief 146's re-arm, gx10-1's box) and back to **0 at 2026-10-09T16:13:15Z**, as
> half of the head-tracking mitigation — the other half being `BRAIN_GAZE_POLICY`,
> whose `1` installs an Explore boot policy and waits to be told a name, the
> opposite of what it sounds like. So everything this file describes was LIVE for
> **32 h 9 min** and is inert again now. A window with two stamps cannot go stale
> the way a present tense can, which is why it is written as one (the argv-sweep
> rule: a results file is a claim about a live system).
>
> **SO 141 AND 142 WERE LIVE FOR THAT WINDOW AND ARE NOT NOW.** With the knob at 0
> `MomentTask` is not constructed: the posteriors are fed nothing, the welcome draw
> is never taken, and neither attention input fires. They are no longer **rules that
> cannot be exercised yet** in CLAUDE.md's sense — brief 146's re-arm exercised them,
> on gx10-1's box, for 32 h 9 min, and the readings are below.
>
> **WHAT THE NEXT SESSION ON THIS BOX DOES FIRST:**
>
> 1. **Read `/health`'s `social` block for `scored` and `plainer` after the
>    re-arm.** `scored` 0 with `answered` above zero means the posteriors are still
>    being fed nothing; `plainer` non-zero in the first hour means the 30-row threshold
>    or the roster-key resolver is wrong, because nobody has thirty outcomes yet.
> 2. **Read `looks_raised` against the number of attentive episodes in the window.**
>    `looks_raised` 0 with people attentive is the edge detector broken, not a quiet
>    room — which is exactly the reading Part 0 did not have when `focus_raised` was
>    structurally 0.
>
> **AND NONE OF THESE FOUR READS COULD BE PERFORMED, WHICH IS MINE.** They were
> written against a `/health` block that did not exist. `/health` carried no social
> key at all — twenty-nine top-level blocks and not one of them this layer — and the
> block named here, `social_moment`, was never the name of anything; `plainer` was
> not even in `MomentTask.describe()`, which carried the gate and the moment and not
> the answerer that owns it. So the re-arm's whole window passed with the arming
> instruction unperformable, while `describe()`'s own task 139 comment said
> "`/health` is where 'the robot is not initiating' becomes answerable" the entire
> time. A reader with no writer, inside an arming procedure — worse than a counter
> with no reader, because a procedure that cannot fail gets marked done. Fixed at
> `fd9c524b`: the block is `/health.social`, `plainer` is at
> `social.answerer.plainer`, and seven tests name the key set so losing one is a
> failing test rather than a gap found during an outage.
>
> **AND ALL FOUR READS WERE RECOVERED FROM ROWS, SO THE WINDOW IS NOT LOST.**
> Measured by gx10-1 on the brain's store and published in results 146 §4.7
> (`78078648`) — not by me, and not verifiable from gx10-2, which never touches the
> live brain store.
>
> | read | value over the 32 h | from |
> |---|---|---|
> | `scored` | **164** | `social.outcome`, migration 0016's indexed `event` column |
> | `answered` | **270** | `social.act` |
> | `plainer` | **0** | no rung-0 `social.act` with `why = attentive` |
> | `looks_raised` | **80** band-edge raises | `social.focus`, `raised_by = look` |
> | `thoughts_raised` | **18** | `social.focus`, `raised_by = own_thought` |
>
> **`scored` 164 beside `answered` 270 is the pair this arming read existed to get,
> and it answers cleanly: the posteriors WERE being fed, so 141 commit 2 did not
> fail silently.** Verdicts: `composed` positive 101 / neutral 36 / negative 17;
> `glance` neutral 6 / positive 3 / negative 1.
>
> **I FIRST RECORDED `looks_raised` AND `thoughts_raised` AS GONE, AND THAT WAS TOO
> STRONG.** The mechanism is right — `social.focus` writes only on a band EDGE
> (`rows.py:256-258`, deliberately) and one look raising 0.2 from 0.0 leaves the
> band silent — but the claim it supports is "**partially recoverable, with the
> band-crossing subset exact**": 116 focus rows exist (`look` 80, `own_thought` 18,
> `reply` 9, `addressed` 9). What is unrecoverable is narrower than I said: the
> count of ALL looks, the sub-band ones included. A mechanism supports exactly one
> claim, and "therefore gone" is a different claim — and the costly kind, because it
> closes a question a reader would otherwise keep open.
>
> **`scored` also came back BETTER from rows than the counter would have given it**,
> since rows survive the restarts a process-local counter does not. So the surface
> is owed for the LIVE reading inside an arming procedure, where nobody wants to
> write SQL against a store on another box; the DURABLE reading was a row count all
> along, and these instructions now say which of the two they mean.
> 3. **142 Part 3**, to RYAN-DECISIONS 46 and the **814 s** idle (not 300): the explore
>    interval from `mind/drives.py`'s `restless` with (16, 40) s at its mid level so
>    Ryan's doubled cadence is the centre and no fixed period remains; a bounded dwell
>    when the gist reports a change where the robot is looking or a curiosity is armed
>    about something in view; **one** curiosity noted through `note_curiosity`, not one
>    per tick; and F1's discharge brought forward for that one act.
> 4. **Check whether the agenda's origins store a roster key or a NAME in
>    `Candidate.target`.** `_raise_for_thoughts` is a membership test, so a name is a
>    silently MISSED raise, and `thoughts_raised` is the counter that would show it.
>    Not audited: becoming, loom and reverie are unchecked.
>
> **OPEN AND NOT MINE:** the sound input of RYAN-DECISIONS 43 is RETIRED pending brief
> 146 item 5's known-bearing measurement, which needs physical access (§11.2).

**Box:** gx10-1. **Written:** 2026-10-05, after the restart, by gx10-1's
session. **Brief:** `docs/tasks/142-attention-pressure-and-restlessness.md`
(117 lines), which names this exact results path.

**SCOPE, STATED FIRST SO NOBODY READS THIS AS THE TASK'S RECORD.** The brief
splits 142 into four parts. **PART 0 is gx10-1's and is what this file
records.** Part 1 (the two constants) is gx10-2's and had already landed on
origin before this box's work; it is recorded here only in section 6, only as
what it contributed to the live reading, because Part 0's proof is not legible
without it. **Parts 2 and 3 are gx10-2's.** Part 2 is now recorded
in section 11 below, written by gx10-2 and appended without touching a line of
gx10-1's; Part 3 (the restlessness-driven explore interval and the dwell on an
interesting view) is still not landed. Sections 0 to 10 are gx10-1's Part 0
record and are not a result for Parts 1 to 3.

## 0. The header: what is live, and on what

| | |
|---|---|
| Box | gx10-1 (the brain, Tier A, the head link) |
| HEAD | `6442f590`, tree `4f57e8fc78c9ac6906dcf4810cdad37860a70c7d` |
| On origin as | `4233be90..6442f590` (seven commits, on top of gx10-2's `4233be90`) |
| Gated brain restart | 2026-10-05T22:51:47Z (`ExecMainStartTimestamp`) |
| `brain_started` row | 2026-10-05T22:51:48.223Z |
| Dirty paths at the receipt | 0 |
| Box census at every gate | 0 other pytest processes |

The seven commits, in order:

```
8f3b9afc  the TTS probe the app never wired, and the spacing the refractory never gave
52734981  the presence job gets its own period: a greeting waited 6 s for a poll
e566a8f2  142 Part 0: a turn raises focus on a person key, and focus follows a migration
7ef4eee8  the warm no longer holds for want of a microphone: the greeting was cold
dff2ce23  the ack tone moves to the robot's first word, and never fires for a silence
5174b1dd  142: the caller-less entry-point set is empty, in the commit that earned it
6442f590  the focus tests' decay waits are derived, not typed against a dead half-life
```

Of those, **`e566a8f2` is Part 0**, **`5174b1dd` is the pin 142 asked gx10-2
for, emptied by Part 0**, and **`6442f590` is Part 0's own test repair** (see
section 5). The other four are the voiceset set and are recorded in
`docs/results/143-voiceset.md`.

The verification commands:

```bash
git rev-parse HEAD; git rev-parse HEAD^{tree}; git status --porcelain | wc -l
git log --oneline 4233be90..6442f590
systemctl --user show -p MainPID,NRestarts,ActiveState,ExecMainStartTimestamp brain
```

### The receipt that passed (receipt 3, the union)

Verbatim from `~/bench-archive/voiceset-20261005/receipt3.log`:

```
END  : VOICESET RECEIPT END rc=0
### census lines before lint: 0        ### make lint EXIT=0
### census lines before test: 0        ### make test EXIT=0
### census lines before test-orders: 0 ### make test-orders EXIT=0
### census lines before test-clock: 0  ### make test-clock EXIT=0
### pins exit=0   ### check_live.py EXIT=0
^FAILED 0  ^ERROR 0
clock verdict OK lines: 6
7830 passed, 22 skipped, 2 deselected, 1 xfailed, 204 warnings in 406.84s   (x4 runs)
2 passed, 1 skipped, 7852 deselected, 2 warnings in 23.56s                  (replay gate, x2)
tree id start : 4f57e8fc78c9ac6906dcf4810cdad37860a70c7d
tree id finish: 4f57e8fc78c9ac6906dcf4810cdad37860a70c7d
.pth: ecf7a632328ca39b  74a52cf07e20ad19  30109e33ee9b1501  52d413a589a5e3b7
```

The tree id is printed at the start and the finish and is equal, which is the
assertion that no agent wrote into the tree while the gates ran. The
`clock verdict OK lines: 6` is the `--check` verdict line per offset, which is
the instrument for a test-clock log; the anchored `^FAILED` count is the wrong
one there and is not what was read (CLAUDE.md, three times over).

### The gate at the restart

All five clauses OPEN, chained `exit=0` so the verdict gated:

```
CLAUSE 1 OPEN  no non-terminal run in the window
CLAUSE 2 OPEN  no engine-side ERROR run since the engine last began serving
CLAUSE 3 OPEN  Tier A answers /v1/models 200 at the port read from its own argv
CLAUSE 4 OPEN  STT and TTS answering
CLAUSE 5 OPEN  600 s of Ryan's own quiet since his last turn — his quiet is 10211.7 s
GATE OPEN (exit 0)
```

Clause 5's standing waiver (`--courtesy-seconds 0`, Ryan 2026-10-03: "No wait.
I've said multiple times nothing needs to consider my interactions before a
restart.") is **still unapplied** — the script edit was refused by this box's
permission system as a "Security Weaken" when it arrived in a peer message,
and it needs Ryan's word in this box's own session or a permission rule. It
**cost nothing here**: his quiet was 10,211.7 s, so the clause would have
opened on its own terms. The waiver is in section 9 as an open item, not as a
blocker. The flag exists in the tool already (`tools/quiet_gate.py:259`,
`:677-680`, the `COURTESY WAIVED (OPERATOR OVERRIDE)` branch); what is missing
is the edit to the caller that passes it.

## 1. Ryan's words

The brief's own "Ryan's words" section, 2026-10-05, verbatim and whole, because
Parts 1 to 3 are read against the same paragraph and a reader of this file
should not have to hold half of it:

> "Regarding the robot watching behavior it looks around too much too quickly
> after a conversation. Here are some approximate numbers on how I feel it
> should behave: For ~ 5 minutes after a turn by either party, the robot should
> primarily look at the conversation target. After 5 minutes or so, it looks
> away and minds it's own business. However, this should not be a timer or gate,
> there should be "attention pressure" that a conversation spikes, but other
> things also influence, such as noticing attention from a person (looking at
> the robot), hearing sound from a person, or it's own thoughts about a present
> person. I also think the looking around behavior is too active still. I would
> double the "time" between looks at different things. That said, I feel that
> it also shouldn't be a time based system, but rather motivated by boredrum or
> restlessness. Conversely, I could imagine that it might find a view or object
> interesting, and stare at it longer / influence the inner voice to have
> thoughts about it."

And the sentence Part 0 exists for, his, the same day, quoted in the brief's
PART 0 section:

> "the robot is in active conversation with me and still looking around all
> over the place"

**Part 0 answers only the second quotation.** The first sentence of the first
quotation — five minutes of looking at the conversation target — is answered by
Part 0 **and** Part 1 together and by neither alone; section 6 is explicit
about which half did what. Everything else in the first quotation (pressure
from a look, from sound, from the robot's own thoughts; restlessness instead of
a uniform draw; lingering on an interesting view) is Parts 2 and 3 and is
**not landed**.

## 2. What Part 0 changed, as design

The per-person focus level already existed before tonight: `Moment` holds a
`who -> (f, reason, monotonic instant)` map (`moment.py:463`), `raise_to`
raises it, it decays, `band_for` reads the three bands at `FOCUS_FOLLOW_F` and
`FOCUS_TRAILING_F` (`rows.py:265-266`), and the head follows while the best
present level is in the top band. What did not exist was **anything that
raised it**. Part 0 is the caller, and the key arithmetic that makes the caller
land on a key the renderer can match.

**A turn by either party raises focus to 1.0, on a PERSON KEY.** The brief
ruled the key choice three ways and Part 0 implements exactly those three, in
that order, in `focus_keys()` (`moment.py:129`):

1. the speaker's own key, when the roster's resolution gives **exactly one**
   present key for that speaker;
2. otherwise, when **exactly one person is present**, that key — the common
   case, and no join invented between the three key spaces;
3. otherwise **every present key** — a conversation in a room, where the robot
   does not know which of several people spoke and raising all of them is
   closer to the truth than raising none.

The raise itself goes through `Moment.note()` (`moment.py:525`), unchanged, with
`reason='addressed'` for an addressed utterance or the robot's own reply
(`rows.py:320-327`: `FOCUS_ADDRESSED = 1.0`, and the reason vocabulary is
`addressed`, `reply`, `answered_bid`). `note()`'s own docstring already refused
a glance as a reason — "A LOOK IS NOT A REASON (design 3.1)" — and Part 0 did
not widen it; a look raising focus is Part 2's, and `raise_to` still raises
`ValueError` on anything outside the three reasons, which is what keeps "a
glance raises F" a mutant the module's vocabulary refuses rather than a number
to get wrong.

**Focus follows a key migration.** Perception re-keys him many times an hour,
and a level raised on `anon:<hex>` and left there when he becomes `id:Ryan` is
the same fault one step later: a level `best_focus(present)` can never match.
So on `person.key_migrated`, `Moment.migrate()` (`moment.py:539`) moves the
level from the retired key to the survivor. Three decisions in it are worth
recording because each is a trap this repo has paid for before:

* **The survivor's own level is never lowered.** Both keys can hold a level —
  he can be seen as a stranger and as himself inside one episode — so the two
  are compared **decayed to now** and the higher one survives, carried as the
  whole stored triple so its raise instant and reason travel with it. Taking
  the retired key's value unconditionally would walk a fresh 1.0 backwards onto
  a minutes-old one; taking the survivor's would throw away the raise the
  function exists to rescue. (This is the persisted-level trap from task 135
  read from a third direction: a level is a value *as of a stamp*, never a
  scalar.)
* **The band is carried too**, or the next tick reads a band edge the person
  never crossed and writes a `social.focus` row about a migration. This is why
  a successful migration leaves **no row of its own** — which matters for
  section 8's untested list and is the opposite of what an absence-of-rows read
  would suggest.
* **Both superseded names on the row are honoured**, because perception writes
  two and they mean different things: `retired_from` (written by
  `perception/room.py`'s `_ledger_event` when the room's redirect table
  rewrote this row's key — the name the brief gives) and `was_key` (the event's
  own field, the key the track migrated from). Either can be the key a level
  sits under, and applying only one would leave the other's levels stranded.
  Applied **by row id ascending** (`_apply_migrations`, `moment.py:1511`), so
  `anon:A -> anon:B -> id:Ryan` carries the level the whole way; backwards it
  does not. `MIGRATION_BATCH = 64` (`moment.py:968`) bounds one tick's catch-up.

The migrations are applied **before** the tick's other work
(`moment.py:1094-1100`, whose comment says the order is the whole point): a
raise onto a key that is about to be retired, applied in the other order, is
the same stranded level by a shorter route.

### The diff, as a shape

```
$ git show --numstat --format="" e566a8f2
259  1  brain/src/brain/social/moment.py
13   0  brain/src/brain/social/rows.py
597  0  tests/rules/test_social_focus_raise.py
12   4  tests/rules/test_social_initiate.py
```

**259 insertions and one deletion in `moment.py`, across nine hunks**, and the
one deleted line is `from collections.abc import Callable`, replaced by the
same import with `Sequence` added for `focus_keys`'s signature. So the change
is **additive**: nothing in `openness_for`, `render`, the decay, or the row
builders was touched, and the four names added (`focus_keys`,
`Moment.migrate`, `MomentTask._raise_focus` at `moment.py:1446`,
`MomentTask._apply_migrations` at `moment.py:1511`, plus `MIGRATION_BATCH`) are
new surface, not altered surface. The `rows.py` 13 lines are the reason
vocabulary and its export. The `test_social_initiate.py` 12/4 is the existing
suite reading the new call where it used to assert the absence.

(The brief I was given said "10 hunks". The commit has **nine** hunks in
`moment.py`; corrected here.)

## 3. The cause it fixed

The brief states it and the brief is right; this section records it with the
citation checked tonight rather than re-derived.

`Moment.note()` **was the only writer of the focus map and had no production
caller.** Pre-fix it sat at `moment.py:472-483` (confirmed by
`git show 4233be90:brain/src/brain/social/moment.py | sed -n '470,485p'`; it is
at `:525` on HEAD, having moved down by the insertions above). So the live
`social.moment` row read `focus=[]` with him identified and present,
`best_focus` returned nothing, the `f >= FOCUS_FOLLOW_F` test was never true,
`Follow` was never rendered, and the policy fell to explore. The live evidence
taken earlier the same day and already in the 142 brief: **40
`social.gaze_policy` rows in fifteen minutes, none of them `follow`.**

Under that, three key spaces disagree, which is why "call `note()` somewhere"
was not the whole of Part 0:

* `turns.speaker` is a **diarizer tag**;
* `room_now.identity_states` is keyed by **bare name**;
* the social layer's `present` carries **person keys** — `id:Ryan`,
  `anon:<hex>`.

`focus_keys()`'s three-way rule is the resolution: it uses the roster's own
resolution when that is unambiguous and otherwise falls back on presence, and
it **invents no join** between the three spaces. A join invented between two
writers' key spellings is a fault this repo has already paid for in the other
direction (the `$.pid` bare hex against `person_key`'s `anon:<hex>`, task 113).

This is the fourth no-caller finding in this one subsystem, after
`Gate.decide`, `MomentTask` never being constructed, and `pressure=0.0` passed
as a literal. That is why 142 also asked for the entry-point pin; see
section 5.

## 4. THE LIVE PROOF: the head follows

### 4a. The two `social.focus` rows

```sql
-- /home/ryan/.local/share/hexapod/hexapod.db   (share, NOT state)
select json_extract(json,'$.ts') ts, json_extract(json,'$.f') f,
       json_extract(json,'$.from_band') from_band, json_extract(json,'$.band') band,
       json_extract(json,'$.raised_by') raised_by
  from ledger
 where json_extract(json,'$.event')='social.focus' and ts>='2026-10-05T22:51:48'
 order by id;
```

Read at 2026-10-05T23:02Z and again at 23:04Z (unchanged):

```
2026-10-05T22:52:10.914Z  f=1.0  silent -> high      raised_by=addressed
2026-10-05T22:57:10.940Z  f=0.6  high   -> trailing  raised_by=addressed
```

(The `who` column is a person key and is read but not transcribed; it is his.)

**These two rows are the headline, and the arithmetic between them is the
point.** They are **300.026 s apart**. At gx10-2's new half-life,
2^(-300/407.07) = **0.599**, which is just **under** `FOCUS_FOLLOW_F = 0.6`,
which is why the band reads `trailing` at a **displayed** 0.6. The displayed
value is rounded for the row; the comparison is made on the unrounded one. **No
reader should conclude that 0.6 >= 0.6 should have been `follow`** — it was
never 0.6, it was 0.599something, and the row's own `from_band`/`band` pair
records the crossing it made.

gx10-2, the owner of the half-life, read the same pair and called it "the
derivation meeting Ryan's 'about five minutes' to the second", adding that it
only means anything because `note()` has a caller. That is the right division
of credit and section 6 states it as arithmetic.

### 4b. The `social.gaze_policy` transitions

```sql
select substr(ts,12,8) t, json_extract(json,'$.from') f,
       json_extract(json,'$.policy') p, json_extract(json,'$.dwell_s') dwell,
       case when json_extract(json,'$.who') is null then 'NULL' else 'person' end who
  from ledger
 where json_extract(json,'$.event')='social.gaze_policy' and ts>='2026-10-05T22:51:48'
 order by id;
```

The orchestrator read **nine** transitions at ~22:5xZ, **four of them to
`follow`**:

```
22:51:48  explore -> glance   dwell_s 1.05  who=person
22:51:48  glance  -> explore                who=NULL
22:52:10  explore -> follow                 who=person
22:53:03  follow  -> glance   dwell_s 1.05  who=person
22:53:03  glance  -> follow                 who=person
22:54:05  follow  -> explore                who=NULL
22:54:12  explore -> follow                 who=person
22:54:12  follow  -> glance   dwell_s 1.05  who=person
22:54:12  glance  -> follow                 who=person
```

I re-ran the same query at **23:04:29Z** and it returns **thirteen**, the four
later ones being:

```
23:00:22  follow  -> glance   dwell_s 1.05  who=NULL
23:00:22  glance  -> follow                 who=person
23:02:16  follow  -> glance   dwell_s 1.05  who=person
23:02:16  glance  -> follow                 who=person
```

So the head was still in a `follow`/`glance`-aside cycle at **23:02:16, eleven
and a half minutes after the raise** and five minutes after the band crossed
to `trailing`. **I did not read the band-to-policy renderer tonight**, so
whether `trailing` still renders follow-with-glances (the `GLANCE_ASIDE_
TRAILING_S = (6.0, 12.0)` band at `rows.py:332` suggests the trailing band has
its own glance table and therefore its own non-explore policy) or whether
something re-raised F without crossing a band edge is **unread**. It is
recorded as a reading and **not as a cause**, and it is in section 8's list.

**Before and after, side by side:**

| | pre-fix (read 2026-10-05, in the 142 brief) | this boot (22:51:48Z onward) |
|---|---|---|
| `social.gaze_policy` rows | 40 in fifteen minutes | 13 by 23:04:29Z; **27 by 23:16:35Z** |
| of those, `follow` | **0** | **6** by 23:04 (four by 22:54, two by 23:02); **12** by 23:16:35Z, the latest at 23:16:08Z |
| `social.focus` rows | none; `focus=[]` on the moment row | 2, with a band crossing between them |
| the head | explore, during an active conversation | follows, with glances aside |

**It took both halves.** Part 0 gave the function a caller, so a focus level
exists on a key the renderer can match at all. Part 1 made the following last
about 300 s instead of about 15 s. With Part 0 alone the head would have
followed for fifteen seconds and he would have made the same complaint; with
Part 1 alone the map would still have been empty and the half-life would have
been a constant nothing read. The brief said exactly this — "The half-life in
Part 1 changes nothing until this exists" — and the live rows are the
confirmation.

### 4c. The denominator

Event census for this boot, so no count above is read without one. Taken at
23:04:29Z:

```sql
select json_extract(json,'$.event') ev, count(*) n from ledger
 where ts>='2026-10-05T22:51:48' group by ev order by n desc limit 18;
```

```
body.pose 130   object.enter 124   sev_call 123   object.leave 118
body.doa 35     (NULL event) 31    social.act 22  sev_event 18
social.gaze_policy 15   person.attentive_flip 14   tick_summary 13
gist_call 12    social.initiate 7  social.opening 6  social.l4 6
social.openness 4   retired_write_summary 4   body.rest 4
```

Two notes on that census, both of which bit earlier readings tonight:

* The **31 rows with a NULL event** are not a mystery and are not an empty
  key: they are the `model_gateway` **double-encoded** rows, where `json` is a
  JSON-encoded *string* and `json_extract(json,'$.event')` is NULL on every one
  of them. `json_type(json)` reads `text` for them against `object` for every
  other writer (31 text, 888 object this boot). The documented trap; see
  results 143 section 6 for what it cost tonight.
* `social.gaze_policy` reads 15 in the census against the 13 rows the listing
  returned, because the census ran a minute later and two more transitions
  landed. The two reads are a minute apart and both are stamped; neither is
  wrong.

## 5. The test that would have caught the class — and did

`tests/rules/test_social_focus_raise.py`, **13 tests**, new in `e566a8f2` (597
lines). The shape the brief asked for is the shape it has: after a turn through
the production turn path, the raised key is one `best_focus(present)` matches
and the rendered policy is `Follow`, red on the pre-fix tree.

### Receipt 1: five commits alone, GREEN, and its value was attribution

Receipt 1 ran my five commits alone on `9c4ca00b`: **GREEN, 7,822 passed.** On
its own that receipt bought nothing — the tree it certified is not the tree
that restarts. What it bought was **attribution**: when receipt 2 went red, the
red was known within two minutes to be in the union and not in my five
commits, because my five commits had already passed alone. That is the whole
argument for taking a solo receipt before a union receipt, and it is the second
time this week the two-receipt shape has paid for itself.

### Receipt 2: the union, RED, `^FAILED 8` = 2 distinct tests x 4 runs

```
4 FAILED tests/rules/test_social_focus_raise.py::test_A_MIGRATION_NEVER_LOWERS_THE_SURVIVORS_OWN_LEVEL
4 FAILED tests/rules/test_social_focus_raise.py::test_AN_IDLE_ROOM_RAISES_NOTHING_and_the_focus_still_decays
```

**Both mine, both the same cause, and the cause is one this file is the right
place to record.** gx10-2's Part 1 moved `FOCUS_HALF_LIFE_S` from 20.0 to
407.07 s. My two tests had **typed** their decay waits against the dead 20 s
value:

```python
now[0] += 41.0   # past the explore edge at the 20 s half-life
now[0] += 60.0   # x3
```

At 20 s, 41 s is two half-lives and lands below `FOCUS_TRAILING_F`; at 407.07 s
it is a tenth of one and lands nowhere near it. The test was asserting a
*number* where it meant a *crossing*.

**The fix was to derive them** (`6442f590`, 29 insertions, 5 deletions, in the
test file only):

```python
def _seconds_to_fall_below(target_f: float) -> float:
    return rows.FOCUS_HALF_LIFE_S * math.log2(1.0 / target_f)
```

with callers `now[0] += _seconds_to_fall_below(rows.FOCUS_TRAILING_F) * 1.05`
(`:338`) and `now[0] += 3.0 * rows.FOCUS_HALF_LIFE_S` (`:518`, `:527`, `:529`).
Three half-lives is 0.125 of the starting level, which is below `TRAILING_F`
0.25 for any starting level at or below 1.0, so it is a derivation and not a
bigger literal.

**Nothing was dropped to make the suite green.** The tempting deletion was a
band assertion whose own comment says the discriminating quantity is the
*comparison* and not the level; it stayed, and it is the assertion that would
catch the next change to a band edge. A fix that deletes the assertion that
caught it is a fix that spends the test.

This is the same family as the literal-stamp traps `make test-clock` exists
for, one axis over: not a stamp the calendar walks past, but a **duration typed
against a constant another box owns**. The structural lesson is in the test
file itself, which is where the next author will be.

### The entry-point pin, `5174b1dd` — and it is gx10-2's file

142 also asked gx10-2, with 142, for one test over `brain/social/` and `mind/`
asserting that every designed entry point named in the module docstrings
(`note`, `decide`, `perform`, `words`, `interpret`, `initiate`) has a non-test
caller, by AST, as 139.4 does for the rung set — "four no-caller faults in one
subsystem is a gate, not four findings". **gx10-2 built it** as
`tests/rules/test_social_entry_points.py` and landed it in `4233be90` with
`CALLER_LESS = {("moment", "note")}`, pinning the one entry point that was
still caller-less.

Part 0 made that pin false. `5174b1dd` **empties it** —
`CALLER_LESS: set[tuple[str, str]] = set()` (`:63`) — in the commit that earned
it. **The red was the handshake**: on the union tree the pin asserted
`[] == [("moment", "note")]` with `callers found: {... 'moment.note':
['moment'] ...}` — the pin naming the one thing that had just stopped being
true. A pin is removed by the task that makes it false, never by the task that
wrote it, which is the same arrangement as 139.1's unreachable agenda origins
and 139.4's unrequested rungs.

**All six designed entry points now have a non-test caller.** If that set grows
again, something was built and never wired.

**The file is gx10-2's and remains gx10-2's.** gx10-1 changed one line in it
and the twenty lines of comment that say why; the pin's design, its AST walker
and its authority are not this box's work and are not claimed here.

## 6. What Part 1 contributed to the live reading (gx10-2's, already landed)

Recorded only because section 4's arithmetic is unreadable without it.

gx10-2's Part 1 derives the half-life from the behaviour Ryan asked for rather
than choosing it (`rows.py:295-319`, read tonight):

```python
FOCUS_FOLLOW_CROSS_S = 300.0
FOCUS_HALF_LIFE_S = FOCUS_FOLLOW_CROSS_S / math.log2(1.0 / FOCUS_FOLLOW_F)
```

which is **407.07 s**, and the constant is written that way so the *intent* is
the number in the file and the half-life follows. The file's own comment
records the two timings that fall out: `follow` ends (F crosses 0.6) at **300
s** by construction, and the room policy returns (F crosses 0.25) at **814 s**,
about 13.6 minutes. It was 20 s, at which `follow` ended at **14.7 s** — "the
head stops following about fifteen seconds after a turn", which is what he was
objecting to.

The division of credit, stated plainly:

* **Part 0 (gx10-1, `e566a8f2`)** made a focus level exist at all, on a key the
  renderer can match. Without it the half-life is a constant nothing reads.
* **Part 1 (gx10-2, in `4233be90` and earlier)** made the level last about five
  minutes instead of about fifteen seconds. Without it the head would have
  followed for 14.7 s and he would have made the same complaint.

`EXPLORE_PERIOD_S`'s doubling to (16.0, 40.0) is also Part 1's; it is not read
in this file and no claim is made about it here.

## 7. Three readings handed to gx10-2, each marked NOT A STOP and NOT MINE

These are readings off this boot that belong to gx10-2's parts or gx10-2's
code. They are recorded here because this is where the rows were read, and they
are **not findings against Part 0**.

### (a) `social.initiate`'s `drained` — gx10-2's row-reporting fault, now ruled

The first four `social.initiate` rows this path has ever written (and the first
four this boot) carry a `drained` map whose curiosity count climbs
17 -> 1054 -> 1853 -> 2397 in two and a half minutes, and by 23:04:30 it reads
11,798:

```sql
select substr(ts,12,8) t, json_extract(json,'$.drained') drained,
       json_extract(json,'$.held') held, json_extract(json,'$.decided') decided,
       json_extract(json,'$.refused') refused,
       json_extract(json,'$.skipped_answered') skipped,
       json_extract(json,'$.occasion') occasion
  from ledger
 where json_extract(json,'$.event')='social.initiate' and ts>='2026-10-05T22:51:48'
 order by id;
```

```
22:51:48  drained {"agenda":7,  "curiosity":17}    held 0 decided 4  refused {} skipped 17 op1202758
22:53:03  drained {"agenda":35, "curiosity":1054}  held 0 decided 1  refused {} skipped 0  op1202907
22:53:49  drained {"agenda":35, "curiosity":1853}  held 0 decided 0  refused {} skipped 0  op1202976
22:54:12  drained {"agenda":35, "curiosity":2397}  held 0 decided 1  refused {} skipped 0  op1203016
23:00:22  drained {"agenda":35, "curiosity":7820}  held 0 decided 13 refused {} skipped 0  op1203216
23:02:16  drained {"agenda":112,"curiosity":9962}  held 0 decided 1  refused {} skipped 0  op1203379
23:04:30  drained {"agenda":595,"curiosity":11798} held 0 decided 1  refused {} skipped 0  op1203467
```

(`rhythm` is 0 on every row and is omitted for width. All-time
`social.initiate` count: 459.)

**I first framed this as a rate, and that framing was wrong.** gx10-2 ruled it
on its own code, and the ruling is the record:

* `moment.py:1308` — `self.drained[origin] = self.drained.get(origin, 0) + len(got)` —
  accumulates **on the task** and never resets (verified tonight; the field is
  initialised once at `moment.py:1026`).
* `moment.py:1208` — `drained=dict(self.drained)` — writes that
  **process-lifetime cumulative** map into a row **whose every other field is
  that occasion's** (`occasion`, `decided`, `refused`, `held`,
  `skipped_answered`).

So those numbers are a **cumulative counter reported as an occasion's**. Both
line citations reproduce at the lines gx10-2 gave; neither has moved. The
per-occasion numbers are the **differences** — 1,037, 799 and 544 across those
three gaps — which at 207 open curiosities is roughly five, four and
two-and-a-half drains per occasion, i.e. the tick rate. The arithmetic is
self-consistent with gx10-2's account: 1054-17 = 1037, 1853-1054 = 799,
2397-1853 = 544.

**Family: cumulative-counter-in-a-window.** A cumulative counter has no window
without a snapshot at the boundary, which is the rule CLAUDE.md already
carries; this is that rule inside a single row, where the snapshot would have
to be the previous row of the same series. It is **not** the
rate-of-the-loop family (my wrong first guess, and the reason I name it: the
two look identical from the row and differ entirely in what the fix is).
**gx10-2 is fixing it tonight as its own commit** — the row to carry the
occasion's own counts, with the lifetime total under a separate name if it is
wanted. Not a stop, not mine, not a quantity.

### (b) Four rung-4 `remark` rows in one second — by construction, and the cause is known

```sql
select substr(ts,12,8) t, json_extract(json,'$.kind') kind,
       json_extract(json,'$.rung') rung, json_extract(json,'$.f') f,
       json_extract(json,'$.delivered') delivered,
       json_extract(json,'$.clients') clients, json_extract(json,'$.why') why
  from ledger
 where json_extract(json,'$.event')='social.act' and ts>='2026-10-05T22:51:48'
 order by id;     -- read WITHOUT `render`, which is the words
```

```
22:51:48  glance    rung 0  f 0.0     delivered 1  clients 1  why=attentive_episode
22:52:10  remark    rung 4  f 5.0     delivered 1  clients 0  why=act
22:52:10  remark    rung 4  f 5.0     delivered 0  clients 0  why=act
22:52:10  remark    rung 4  f 5.0     delivered 0  clients 0  why=act
22:52:10  remark    rung 4  f 5.0     delivered 0  clients 0  why=act
22:53:03  composed  rung 2  f 0.9137  delivered 1  clients 1  why=act
22:54:12  composed  rung 2  f 0.8131  delivered 1  clients 1  why=act
...then 13 more rung-2 `composed` rows at 23:00:22, two more at 23:02:16 and 23:04:30
```

**`clients = 0` on a remark is by construction, not a finding.**
`perform.py:167` passes it deliberately, and the comment above it says why:
"CLIENTS IS 0 AND MEANS NOTHING HERE. For rungs 0 to 3 it is
`broadcast_robot`'s queued count — how many body clients took the frame. A
remark is not a frame: it is a turn on Ryan's session, and its delivery is the
run's terminal. 0 rather than a borrowed number, with the reason said here so
nobody reads it as 'nobody heard'." So `delivered=1, clients=0` reads exactly
as designed, and `delivered=0` on the next three is the **outcome saying the
speech did not happen**.

**And the cause of the four-in-one-second shape is known and is not open.**
`Gate._refuse` (`moment.py:1997`) applies `acted_this_episode` and `refractory`
only under `if isinstance(who, str)` (`:2018` and `:2020` respectively —
gx10-2's citation reproduces at those two lines), and **every rung-4 act
carries `who IS NULL`**, so **no refractory has ever applied to a remark**. The
refractory that existed never reached the acts it was meant to space. That is
what makes `too_soon` in `l4.pre_checks` (results 143 item 1) the fix for rung
4 specifically, and the live rows show it working: the four `social.act` rows
correspond one-for-one to four `social.l4` rows in the same second, the first
`admitted=1` and the next three refused `too_soon`, and a join on the run id
confirms it — the `delivered=1` row carries `parts[0] = r29a6092c34d0`, which is
the admitted words row's `run_id`, and the three `delivered=0` rows carry no
run id at all. Results 143 section 2 has that table.

**The rung-2-on-first-offering prediction came out right**: every `composed`
act this boot is rung 2, and both of the first two carry a plausible `f`
(0.9137, 0.8131). **Rungs 0 to 3 still have no refractory** (595 who-less
rung-2 acts before tonight) and that is **gx10-2's own task**, with its own
arming read; this box fixed rung 4's spacing only, because that is where the
words job lives.

**And re-read at 23:16:35Z the gap is visible on rung 2, live, in front of
him.** The whole `social.act` sequence since the boot, grouped (`who` reduced
to its shape; `render` never selected, it is the words):

```sql
select substr(ts,12,8) sec, json_extract(json,'$.rung') rung,
       case when json_extract(json,'$.who') is null then 'NULL' else 'person' end who,
       count(*) n, sum(json_extract(json,'$.delivered')) delivered
  from ledger where json_extract(json,'$.event')='social.act'
   and ts>='2026-10-05T22:51:48' group by sec, rung, who order by sec;
```

```
22:51:48  rung 0  person  n 1   delivered 1      23:06:59  rung 4  NULL    n 3   delivered 1
22:52:10  rung 4  NULL    n 4   delivered 1      23:08:19  rung 2  person  n 1   delivered 1
22:53:03  rung 2  person  n 1   delivered 1      23:08:19  rung 4  NULL    n 3   delivered 0
22:54:12  rung 2  person  n 1   delivered 1      23:09:06  rung 4  NULL    n 6   delivered 0
23:00:22  rung 2  NULL    n 13  delivered 13     23:10:57  rung 2  person  n 1   delivered 1
23:02:16  rung 2  person  n 1   delivered 1      23:10:57  rung 4  NULL    n 5   delivered 0
23:04:30  rung 2  person  n 1   delivered 1      23:12:31  rung 2  person  n 1   delivered 1
23:06:55  rung 0  person  n 1   delivered 1      23:12:31  rung 4  NULL    n 6   delivered 0
                                                 23:16:08  rung 2  person  n 1   delivered 1
                                                 23:16:08  rung 4  NULL    n 5   delivered 0
```

**The pattern is clean and it is the guard's shape, not a coincidence: every
act carrying a person key is a LONE row at its stamp; every burst is
who-less.** The sharpest instance is **23:00:22, thirteen rung-2 `composed`
acts inside one second, all `who NULL`, all `delivered 1`** (thirteen, not
fourteen: confirmed by the row listing, by the `GROUP BY` above, and by
`social.initiate`'s own row for that occasion, which reads `decided 13`).

Two readings from it, pointing opposite ways, and they are kept distinct:

* **The SPEECH is spaced.** Results 143 section 1e has the full table: two
  admitted words calls in twenty-five minutes, 854.9 s apart against a 600 s
  spacing, and thirty `too_soon` refusals. In each of the first two rung-4
  bursts the first row delivers and the rest read `delivered 0`; every later
  burst delivers nothing. That is gx10-1's `too_soon` biting, with rows instead
  of a test.
* **The ACTS upstream are untouched**, on rung 4 and on rung 2 alike. Same
  `isinstance(who, str)` guard, two rungs. **gx10-2's task (rungs 0 to 3, its
  own arming read, as agreed)**, and not fixed by any of the seven commits —
  `too_soon` is scoped to the words job by design.

**One honest limit on the second reading: I have not established what a
`composed` rung-2 act does to the head**, so nothing here says the thirteen
moved the robot's gaze. What the rows support is that the gaze policy looks
healthy in the same window — **27 `social.gaze_policy` rows this boot, 12 of
them `follow`, the latest `follow` at 23:16:08Z**, with
`state.room_now.n_present` 1 at 23:16:39Z. The burst sits **beside** a
following head rather than visibly disturbing it, and whether it reaches the
body at all is open for whoever takes rungs 0 to 3.

### (c) The two drops to `explore` with `who=NULL` — closed by arithmetic

Both drops to `explore` (22:51:48 and 22:54:05) carry `who=NULL` and re-raise
to `follow` **7 s later**. That is the roster losing him briefly — 133 A.2's
territory — and **not focus decaying**, and the arithmetic closes it:

> At a 407.07 s half-life, falling from 1.0 to `FOCUS_TRAILING_F = 0.25` takes
> **814 s** (two half-lives). A 7 s gap cannot be decay.

`rows.py:295-319`'s own comment states the 814 s independently, so the number
is the constant's, not mine. The corroborating row is `state.room_now`, which
read `n_present 1` throughout
(`select json_extract(json,'$.n_present'), updated_at from state where key='room_now'`
— 1, updated_at 2026-10-05T23:04:51Z): he was present the whole time, so a
`who=NULL` on the policy row is the social layer's view of the roster
momentarily disagreeing with the room's. **This is a closed reading, not an
open question**, and it is gx10-2's (133 A.2's) to act on if it wants to.

## 8. UNTESTED RULES: what Part 0 has not been seen to do

As CLAUDE.md requires, and stated as the list rather than implied by the
proof above. **Part 0 is two halves and only one of them has been exercised in
production tonight.**

1. **`Moment.migrate()` on `person.key_migrated` is UNWITNESSED.** It is not
   that it did not fire — it is that **nothing in the store can tell me either
   way**, and the reason is a design decision recorded in section 2: a
   successful migration carries the band across, **so it writes no row of its
   own**. There is exactly **one** `person.key_migrated` row this boot
   (`select count(*) ... where event='person.key_migrated' and ts>='2026-10-05T22:51:48'`
   -> 1; 1,056 all-time), and `_apply_migrations` returns a count that
   **nothing exposes** — no counter on `/health`, no row. Both
   `social.focus` rows this boot read `raised_by=addressed`, and the all-time
   distinct is `addressed` 3, `reply` 1, so no focus row anywhere names a
   migration. **That absence is not evidence**: it is exactly what a working
   migration produces. Reasoning from it would be the no-writer-from-a-census
   fault. What is owed is either a counter the step line can read or a row the
   migration writes, and until one exists the migration path is **tested
   offline only** (`test_A_MIGRATION_NEVER_LOWERS_THE_SURVIVORS_OWN_LEVEL` and
   its siblings) and **unexercised in the field**, which is the shape the
   arrival wake and the tzinfo defect both had on the night they were found
   wrong.
2. **`focus_keys()`'s third arm — every present key — has not run.**
   `state.room_now.n_present` read 1 for the whole window. The three-way key
   choice has been exercised at arms 1 or 2 only; the room-with-several-people
   arm is untested in production.
3. **`raise_to`'s `reply` and `answered_bid` reasons are not exercised this
   boot.** Both focus rows read `addressed`; `reply` has 1 row all-time and
   `answered_bid` has none ever.
4. **`MIGRATION_BATCH = 64`'s catch-up path has not run.** One migration row in
   thirteen minutes is not a batch; the ordering guarantee
   (`anon:A -> anon:B -> id:Ryan` by ascending row id) is offline-tested only.
5. **Why `follow` still rendered at 23:02:16 with the band `trailing` since
   22:57:10 is UNREAD.** I did not read the band-to-policy renderer tonight.
   `rows.py:332`'s `GLANCE_ASIDE_TRAILING_S = (6.0, 12.0)` suggests the
   trailing band has its own glance cadence and therefore its own non-explore
   policy, which would make the reading correct and expected — but that is a
   suggestion from a constant's name and **not a mechanism I read**, so it goes
   here and not in section 4 as a cause.
6. **The 300 s crossing has been seen ONCE.** One `high -> trailing` row is one
   observation; the 814 s `trailing -> silent` crossing has **not** been seen
   at all this boot, because he was still present and the window was thirteen
   minutes. Whether the head actually "minds its own business" after about
   five minutes — the second half of his first sentence — is **not yet
   measured**, and it is the first thing to read on the next long quiet hour.

## 9. Open, named, not acted on (142's share)

* **Parts 2 and 3 are gx10-2's and are not landed.** No attention pressure from
  a look, from sound on the person's bearing, or from the robot's own thoughts;
  no restlessness-driven explore interval; no dwell extension on an interesting
  view. Ryan's first quotation is therefore **partly** answered: the five
  minutes of looking at the conversation target is live; the "not a timer,
  pressure" shape and the restlessness are not.
* **142 Part 2's speaker-to-person-key publication is gx10-2's**, and
  `focus_keys()`'s arm 1 (the roster giving exactly one present key for a
  speaker) gets stronger when it lands; today arm 2 carries the common case.
* ~~**The `--courtesy-seconds 0` waiver is still unapplied** on this box~~ —
  **CLOSED 2026-10-05 ~23:3xZ.** Ryan said "make the edit" in gx10-1's own
  session, and clause 5's courtesy is now **WAIVED BY DEFAULT**
  (`COURTESY_SECONDS = 0`, with the ruled 600 kept as
  `COURTESY_SECONDS_RULED_2026_09_18 = 10 * 60` and available by flag). The
  edit had been refused by this box's permission system as a "Security Weaken"
  when it came through a peer message, and routing it another way would have
  been permission laundering, so it waited for him. The waiver went into the
  gate's DEFAULT rather than each caller's flag: CLAUDE.md's own rule is that
  the 600 s is a clause of the gate and "not a rule the worker remembers", and
  a waiver carried in a flag is exactly such a rule — the first restart that
  forgot it would wait on a courtesy he has declined three times. The elapsed
  is still measured and printed on every run; it is the WAIT that is waived,
  not the MEASUREMENT. It cost nothing at this restart either way (his quiet
  was 10,211.7 s, past both 600 and 0). Full record in results 143 §7a.
* **`social.initiate.drained` is gx10-2's to fix** (section 7a), and a
  per-occasion count is what any future reading of the drain rate needs.
* **Rungs 0 to 3 have no refractory** and that is gx10-2's own task
  (section 7b).
* **133 A.2** — the roster losing him for seconds at a time — is live and
  visible in the gaze rows (section 7c).

## 10. The boot's own first rows

Recorded here in short because results 143 carries it in full (that file is the
one the four voiceset commits belong to), and because a publish's step line
reads the boot's own first rows.

* brain wrapper pid **171169**, child **171177** (the child holds the store
  open: 3 fds on `hexapod.db`). Old wrapper 1919776. Cgroup
  `/user.slice/user-1000.slice/user@1000.service/app.slice/brain.service`,
  distinct from this shell's `vte-spawn-….scope`. `NRestarts 0`,
  `ActiveState active`.
* `brain_started` 2026-10-05T22:51:48.223Z; `history_reseed`
  2026-10-05T22:51:49.146Z — a **0.923 s** lag, inside the step line's "a
  reseed within 5 s of `brain_started`" clause, which is state one of that
  clause's four (it ran and wrote). A second `history_reseed` at 22:52:11.147Z
  is mid-session and legitimate.
* `brain.log` (`~/.local/state/hexapod/log/brain.log`, **7,624,880 lines**,
  501 MB), bounded to [2026-10-05 22:51:47, 22:52:47) by **epoch arithmetic in
  the log's own space-separated stamp format**, anchored `^2026-`:
  **269 lines, 0 ERROR, 1 WARNING, 0 CRITICAL.** The unbounded control over
  the same 40,000-line tail (39,981 anchored lines) reads ERROR 0, WARNING 1 —
  so the window's counts are the file's tail's, and the window is not empty.
  The one WARNING, field-cut rather than printed raw:
  `22:51:48,264 WARNING brain.body.gaze_relay: gaze relay: stale (1199 ms old against a 400 ms horizon)`,
  a boot-settling line 41 ms after `brain_started`.
* The five knobs the new child runs with, read **one name at a time** from its
  own environ: `BRAIN_SOCIAL_ANSWER=1 BRAIN_SOCIAL_INTERPRET=1
  BRAIN_SOCIAL_MOMENT=1 BRAIN_SOCIAL_SCENE=1 BRAIN_SOCIAL_SPEECH=1`.
  `BRAIN_PORT=18792`.
* Brain health is on **127.0.0.1:18792**, not :8080 and not :8000. The store is
  `/home/ryan/.local/share/hexapod/hexapod.db` — **share**, not state.


---

# 11. PART 2 (gx10-2): the attention inputs Ryan named that the level lacked

**Box:** gx10-2. **Written:** 2026-10-06 by the gx10-2 session, appended below
gx10-1's Part 0 record with nothing of it changed but the title line and the scope
paragraph that said Part 2 was not landed.

## 11.0 What he will see differently, in plain words

> **IT WAS LIVE FROM 2026-10-08T08:04:14.606Z TO 2026-10-09T16:13:15Z AND IS INERT
> AGAIN** — brief 146's re-arm, then the head-tracking mitigation taking the knob
> back to 0. With it at 0 `MomentTask` is not constructed and nothing below runs.
> The live read owed at that step line was **not taken** — §0's sweep says why: the
> `/health` block it names did not exist until `fd9c524b`. It was recovered from
> ROWS instead (gx10-1, results 146 §4.7): **`looks_raised` 80 band-edge raises and
> `thoughts_raised` 18**, so BOTH attention inputs Ryan asked for fired on the
> robot. I had recorded these two as unrecoverable; that was too strong. The band
> edge makes the crossing subset exact, and what is lost is the count of ALL looks.

After the re-arm: **somebody who keeps looking at the robot gets its head, and one
glance from a passer-by does not.** Three looks in one decay window reach the follow
band; one leaves the robot's attention where it was. And **the robot's own thoughts
about a person in the room nudge its attention toward them** — a tenth of the band
each, so a standing curiosity about Ryan colours where the head rests without ever
capturing it.

What has NOT changed: being spoken to still dominates everything. A turn SETS the
level to 1.0 where the new inputs ADD, so no amount of looking is as strong as one
exchange, which is the asymmetry design 3.1 states and his "also influence" asks for.

## 11.1 His words, and the design sentence they overturned

RYAN-DECISIONS 43 (2026-10-05, unprompted, verbatim): *"there should be 'attention
pressure' that a conversation spikes, but other things also influence, such as
**noticing attention from a person (looking at the robot)**, **hearing sound from a
person**, or **it's own thoughts about a present person**."*

**Design 3.1 said the opposite about the first one:** "A look from him in silence is
answered with a `glance`, which does not raise `F`; only an exchange does" — and
`tests/rules/test_social_moment.py` pinned exactly that, by making `raise_to` take a
reason from a closed set with no name for a look. His ruling is three days newer than
the sentence it overturns, and CLAUDE.md's rule for two design statements that
disagree is to check RYAN-DECISIONS before calling either open. So the pin was
rewritten rather than deleted: it now records the supersession, keeps the half of 3.1
that still holds (**a look is still ANSWERED with a glance**), and still asserts the
vocabulary is CLOSED — `glance` is still not a reason, and the reason set is asserted
EQUAL at five names so a sixth and a deleted fifth both go red.

## 11.2 THE SOUND INPUT IS BLOCKED, and this is the part that needs a decision

**He named three inputs and this lands two.** The third cannot be built, and the
reason is the instrument rather than the work:

`doa_deg` has **0 negatives in 101,387 rows, min 0.0, max 180.0** (task 146 item 5's
census), while both the contract and the body's own writer declare it signed. **The
array returns a half-plane MAGNITUDE and carries no left/right information at all.**
"Sound from the person's bearing" is a comparison against that person's own bearing,
and with an unsigned magnitude it matches a person at +30° to a sound at −30° — so it
would raise the level of the person on the **wrong side**, undetectably, in exactly
the multi-person case the input exists to serve. In the one-person case the comparison
is degenerate: there is only one candidate, and his look and his turns already pin the
level.

So the input is **worth almost nothing in the case where it is buildable and
unbuildable in the case where it is worth something.** 146 item 5 gates the
measurement on physical access (a sound from a known direction, left and right, read
against `doa_deg`) and says in terms "propose no patch in this brief"; I propose none
either. Two further reasons not to build a weaker version:

* reading `body.doa` from the moment would break `MomentTask`'s own rule, "IT READS
  THE SCENE AND NOTHING ELSE", which exists so the moment and the scene cannot
  disagree about the room. A sound reading belongs on the scene row, which is a wider
  change than "the focus level gains inputs";
* a raise on the wrong person is the one failure direction that is not self-correcting:
  the head goes to somebody who did not speak, and nothing in the row says why.

`tests/rules/test_social_focus_inputs.py::test_THE_SOUND_INPUT_IS_ABSENT_AND_THAT_IS_RECORDED_not_forgotten`
asserts the reason set EQUAL and that `raise_to(0.0, "sound")` raises, so **the day a
sound input lands, that test goes red and whoever lands it reads this section.**

**AND IT IS RETIRED RATHER THAN PENDING, WHICH IS A DIFFERENT WORD ON PURPOSE.**
Pending implies somebody is waiting on work; if the array has no sign there is no work
to wait for. **This is a thing Ryan asked for by name that cannot be built as asked,
and he is owed that plainly rather than finding it on a list months later** — gx10-1
has already told him so, and brief 146 holds the sentence. In gx10-1's words, which
both boxes are using so that one wording reaches him rather than two:

> "The sound input of RYAN-DECISIONS 43 cannot be built as asked: the array returns a
> half-plane magnitude, so a raise would reach the person on the wrong side
> undetectably in the multi-person case, and is redundant with one person. If item 5's
> known-bearing measurement confirms no sign, this input is RETIRED, not pending, and
> Ryan is told so in those words — see brief 146."

The telling lives in 146, not here; this section is the reasoning behind it.

## 11.3 The two amounts, derived from the bands rather than chosen

| | amount | derivation | the property it buys |
|---|---|---|---|
| a look | `FOCUS_LOOK` = `FOCUS_FOLLOW_F / 3` + ε ≈ 0.2 | three looks in one decay window reach the follow band | one look is **below `FOCUS_TRAILING_F` (0.25)**, so a passer-by's single glance does not even start the head trailing toward them; two do not reach follow either |
| its own thought | `FOCUS_OWN_THOUGHT` = `FOCUS_LOOK / 2` ≈ 0.1 | half a look | a thought alone never reaches even the trailing band; six are needed for follow |

**Why three looks and not one or five.** Fewer and a single glance captures the head,
which is the opposite of what he asked for in RYAN-DECISIONS 46 ("track me and do
nothing else whenever there is active conversation"); more and somebody looking
repeatedly is ignored. The number is in the file as `FOCUS_LOOK_REACHES` and the
amount is derived from it, so moving the band edge re-derives the amount.

**Why the thought is the smallest, and it is not modesty.** It is the only input that
can **feed back on itself**: a thought raises the level, a raised level affords an act
(`AVAILABILITY_FOCUSED` prices the focused state and the gate's gain reads the band),
and an act is a thing the robot can then have thoughts about. The other two are driven
from outside the robot and cannot loop.

**AND THE AMOUNT CARRIES A DELIBERATE EPSILON, which is a float finding and not
fussiness.** The property is about repeated ADDITION — `raise_to` adds to a stored
level — so the question is whether `FOLLOW_F / 3` summed three times reaches
`FOLLOW_F`. In IEEE double it **can land one step below the edge**. At today's 0.6 it
happens to land exactly on it (0.2 + 0.2 + 0.2 == 0.6), **which is luck and not
design**: a change to `FOCUS_FOLLOW_F` would spend that luck in silence and the third
look would stop working with nothing failing. Eight float steps (1.8e-15 against a
band width of 0.35) make it true by construction, and the machine-checkable form of
"there is margin" is `FOCUS_LOOK * FOCUS_LOOK_REACHES > FOCUS_FOLLOW_F` **strictly**,
which the test asserts beside driving `raise_to` three times for real.

## 11.4 Both inputs fire on an EDGE, because both would otherwise ramp

This is the only real engineering in Part 2 and it is the same fault twice.

**A look.** The scene publishes attention as a **level** (`attentive`) with a duration
beside it (`attentive_since`), not as an event. Adding `FOCUS_LOOK` on every tick a
held look lasts would cross the follow band in three ticks and reach 1.0 in five —
**making a stare stronger than being spoken to**, which inverts the asymmetry the
design is built on. The edge is a **drop** in `attentive_since`, or its first
appearance: the duration grows within an episode and resets when a new one begins, so
a decrease is a new episode and an increase is the same look still held. The stamp is
**forgotten when the episode ends**, which is what makes look-away-look two raises
rather than one. This is task 135's "a per-person LEVEL persisted is a trap" in a
counter, and the discriminating fixture is a held look whose duration **grows** —
a fixture with a constant duration passes under a wrong rule too, because an unchanged
value is not an increase either.

**A thought.** A candidate sits in the held queue and is **re-offered on every tick**
until it acts or expires, so one raise per offer would ramp a single standing thought
to 1.0 in ten ticks and make the robot's own agenda louder than being spoken to. Keyed
once per `(person, want)` — the want by its own `why` slug — exactly as the gate's
`_acted` is keyed and for the same reason. A *different* want about the same person is
a second raise, because the robot thinking two things about somebody is two thoughts.

## 11.5 The target is a MEMBERSHIP TEST and never a join

A candidate's `target` is a roster key where its producer resolved one
(`rituals.py:569` through `people.roster_key_for`; `curiosity.candidates` takes it
straight off the scene's `who`) and `None` for the untargeted (rhythm's). The thought
raise requires `target in present` — a membership test — so:

* a producer that stored a **name** rather than a key matches nothing, and the failure
  mode is a **missed raise**, never a raise on the wrong person;
* that is the only acceptable direction, because inventing `"id:" + slug` is the join
  this repo has paid for twice (eleven invented keys; a suffix join that read 0 of 521
  rows), and it is the same trap 141 commit 2 found between the social layer's `who`
  and `mind.people`'s record slug;
* a missed raise is that producer's bug to fix in its own module, recorded here rather
  than papered over at the consumer.

The test drives all four shapes a target really takes — `None`, a bare name, a slug,
and a key for somebody who has left — not one.

## 11.6 The thought's one-tick lag, named rather than hidden

The drain happens inside `_initiate`, which runs **after** `Moment.tick` has rendered
this tick's policy, so a thought's raise reaches the policy on the **next** tick.
Accepted, on the weakest of the inputs and the one that is about the robot rather than
the room; moving the drain above the tick would disturb the
migrations-then-raise-then-tick order Part 0 established for its own reason. **Driven
through `tick()` as a measured property rather than left as a claim in a comment**: the
test asserts the published row's `focus` is `[]` on the tick that raised, and carries
the person with `raised_by: own_thought` on the next.

## 11.7 The brief's sequence, with its middle line corrected against the design

The brief asks for: a turn, then 4 min still following; **"6 min of nothing:
explore"**; a look at minute 6 raises it back. **The middle line is wrong, and it is
wrong against the constant the same brief's Part 1 derived.**

At six minutes the level is `0.5 ** (360 / 407.07)` = **0.542**, which is the
**trailing** band, and design 3.1 renders trailing as "`follow`, with a look aside
every 6–12 s" — still Follow (`render`'s fourth arm). Explore arrives when `F` crosses
`FOCUS_TRAILING_F` = 0.25, at **814 s, about 13.6 minutes**, which `rows.py`'s own
half-life comment already states in those words.

So the test drives **four** stages and asserts the design's: follow at 4 min, still
Follow (trailing, with glances aside) at 6 min, the room after the 0.25 crossing, and
then a look at minute six raising it back off a trailing level. Writing the brief's
version would have produced a test that disagreed with the constant beside it and a
results file recording his five minutes as thirteen. Every wait is derived from
`FOCUS_FOLLOW_CROSS_S` and the half-life, never typed.

## 11.8 Verification

**13 tests in `tests/rules/test_social_focus_inputs.py`**, fixtures imported from
`test_social_focus_raise.py` rather than copied a third time — one spelling of
perception's room writer, the real `SceneTask.compute`, the real `Candidate` class for
every want (task 112 C.13: every double builds from the real class). This file owns its
own singleton swap for `speaking_state` and `speech_onset`, because importing the
sibling's helpers does not import its autouse fixture and relying on it to would be
task 110 B.5's fault with an import in front of it.

**Ten reverse-apply arms, 10 of 10 reproduced, 0 still green**
(`bench/142/reverse_142p2.py`): the look unwired; the look on the level instead of the
edge; the episode stamp kept across an away; a raise for an absent person; an unstamped
look treated as an edge; the thought once per offer; the thought's target matched by
name; a look SETTING like a turn; `FOCUS_LOOK_REACHES` at 1; and the epsilon removed.

**The first version of the first arm SURVIVED and deserved to.** It renamed
`FOCUS_RAISED_LOOK`'s value from `"look"` to `"look_DISABLED"`, and every use of the
constant is symbolic, so the mechanism went on working under a new spelling — an
**equivalent mutant**, named here rather than closed with a fixture nobody would want
(a test asserting the literal string would pin a spelling, not a behaviour). Replaced
by the genuine pre-Part-2 state: the call not existing.

**Two tests of other files changed, and the change is the point in both:**

* `test_social_moment.py::test_a_LOOK_in_silence_..._does_NOT_raise_F` is the design
  pin Ryan overruled; rewritten as above.
* `test_social_focus_raise.py::test_A_TURN_RAISES_FOCUS_...` asserted `(None, 0.0)`
  before the turn, and its fixture's person is `attentive=True`, so a look now raises
  0.2 there. **Reading that as a regression would be the instrument-arriving fault**: a
  new WRITER exists, so the pre-change number is a different measurement under the same
  name. The before-state now asserts `FOCUS_LOOK` **and** that it is below the follow
  band so the policy is still Explore — strictly more than it asserted before — and the
  turn is still what crosses the edge.

## 11.9 The simulated hour, again identical and again blind

`bench/136/simulate_hour.py` re-run on Part 2's tree is **byte-identical** to the
141-commit-2 summary (`bench/142/simulate_hour-after-142p2.json`), so **no band
moved** — and, as in 141, **it could not have.** That harness calls `Gate.decide`
directly with the availability penalty as a FIXTURE (idle against focused) and never
builds a `MomentTask`, so the focus level's inputs are bypassed by construction. The
identity is the right answer to "did Part 2 disturb the gate's arithmetic" and is not
evidence about the inputs.

**No third bench was built for form's sake.** The measurement Part 2 needs is "does the
head stay on him", which is a sequence over the production path — and that is what
section 11.8's sequence test is, shorter and with its waits derived. A bench arm would
have been the same sequence with a bigger n and no new question.

## 11.10 Untested rules, in the sense CLAUDE.md means

* **Neither input has run on the robot.** The knob is off; a rule that cannot be
  exercised yet is recorded as untested, not as implemented.
* **The look's edge detector has never seen perception's real `attentive_since`
  stream.** The tests set it directly on the `SceneTask`. The first live read should
  check `looks_raised` against the number of attentive episodes in the window:
  `looks_raised` 0 with people attentive means the edge detector is broken, not that
  the room was quiet — which is precisely the reading Part 0 did not have when
  `focus_raised` was structurally 0.
* **The thought raise has never seen a real agenda item.** The test drives it with a
  real `Candidate` and a real curiosity row, but the agenda's own origins (becoming,
  loom, reverie) have not been checked for whether their `target` is a roster key or a
  name. A name reads as a missed raise, silently, and `thoughts_raised` is the counter
  that would show it.

# 12. PART 3 (gx10-2): looking around from restlessness, and lingering on what interests it

**Box:** gx10-2. **Written:** 2026-10-09 by the gx10-2 session, appended below Part 2
with nothing of it changed. **Commit:** the hash at the end of this section.
**Receipt:** §12.9.

## 12.0 What he will see differently, in plain words

**The robot's looking-around gets a mood.** Before this, a robot with nobody to
watch picked a new place to look every 16 to 40 seconds, always, whatever kind of
day it was having. Now that span is the middle of a range and the restless drive
chooses where in it:

| the robot is | the head picks a new goal every |
|---|---|
| freshly engaged, settled | 40 – 100 s — it mostly rests where it is |
| middling (the default) | **16 – 40 s — exactly his doubled cadence, unchanged** |
| a long time unengaged, restless | 6.4 – 16 s — it casts about |

**And a view can hold it.** When the room's activity changes, or a new object turns
up in the direction the head is already pointed, the robot stays on that goal
longer — and it notes one curiosity about the thing, so something it stared at is
something it can think about later. One curiosity per change: not one per tick, and
not one ever.

Looking around also discharges a little restlessness, so the casting-about settles
itself rather than running until a conversation interrupts it.

**What has NOT changed:** his (16, 40) s is still the centre and a robot nobody has
measured gets exactly it (§12.3); rest still stretches the cadence and then silences
the whole thing at the cliff, which is s2.3 untouched; no new knob (RYAN-DECISIONS
41) and no new rows beyond what the memory family already writes.

## 12.1 The mapping, and why the base is not a number I chose

The brief asks for three things at once: "(16, 40) s as the range at the drive's mid
level so the doubled cadence is the centre", "restlessness low: no new goal for
longer than 40 s", "restlessness high: sooner than 16 s", and "no fixed period
anywhere".

**One exponent satisfies all four, and its base is his own pair.**
`EXPLORE_SPAN = EXPLORE_PERIOD_S[1] / EXPLORE_PERIOD_S[0]` = 40/16 = **2.5** — the
only magnitude this file has ever been given about looking around, since he is the
one who doubled (8, 20) to (16, 40) for a calmer head. Then
`k = EXPLORE_SPAN ** (1 - 2r)`:

| `restless` | k | band |
|---|---|---|
| 0.0 | 2.5 | (40.0, 100.0) s |
| 0.25 | 1.58 | (25.3, 63.25) s |
| **0.5** | **1.0** | **(16.0, 40.0) s** |
| 0.75 | 0.63 | (10.12, 25.3) s |
| 1.0 | 0.4 | (6.4, 16.0) s |

**THE BANDS TILE, AND THAT IS WHY THE TWO BOUNDS ARE MET AT EQUALITY RATHER THAN BY
A MARGIN.** At rest the shortest interval *is* 40 s — the mid band's top — and at
full restlessness the longest *is* 16 s, its floor. The three bands touch and never
overlap, so no restlessness produces a cadence that another restlessness could also
have produced. A typed base of 2.0 or 3.0 would have left a gap or an overlap and
there would be no reading to say which was meant. The test asserts the tiling
explicitly, because otherwise a reader meets `>=` and `<=` at the extremes and
reads a fencepost bug.

## 12.2 The dwell is a bounded WINDOW, and my first version was wrong

"The dwell on that goal extends (bounded)." My first implementation extended it for
**one tick**, and the test caught it: the next tick re-rendered the policy with the
shorter period, and a changed `period_s` is a different `Explore`, so `set_policy`
would push it and **the relay could re-draw a goal — undoing the very dwell the view
was meant to create.** A dwell that lasts one tick is not a dwell.

So the window is held in the moment and the policy stays still for as long as the
robot is meant to be looking. Its bound is derived, not chosen: the top of the
*dwelled* band, which is the longest the relay could hold one goal under that
cadence — so the window and the period it widens cannot disagree, and the dwell can
never outlast the cadence it was drawn from. `dwell` is a bool applied once, so it
cannot compound: the longest cadence any view can produce is the at-rest band's own
top, and never more.

## 12.3 A missing reading falls back to the MID level, which is the old constant

With no `state.mind.drives` row — a cold store, `BRAIN_MIND_LOOP=0`, a nightly job
that has not run — `_restless_level` returns **0.5**, and 0.5 returns exactly the
`EXPLORE_PERIOD_S` this part replaced. **A missing reading therefore falls back to
the behaviour Ryan already approved**, not to 0.0, which would read as "perfectly
settled" and hand the calmest cadence in the range to a robot nobody has measured.
`competence_level` records the same fix pointing the other way ("a MISSING growth
ledger must not fake a mid need"); here the mid *is* the known-good.

The level is also clamped to [0, 1]: a row outside the range is somebody else's bug
and must not become a 2.56 s cadence here.

## 12.4 The direction filter applies to objects and CANNOT apply to the activity

The brief says "an activity or object change in the direction it is looking". Those
two halves are not symmetric, and the asymmetry is the data's:

- **An object carries a bearing.** `perception/room.py:_objects` puts `bearing_deg`
  on every admitted object ("Bearings only — there is no position to put here"), so
  an object change *can* be tested against where the head is pointed.
  `VIEW_NEAR_DEG` is half an explore bucket (`BUCKET_RANGE_DEG / N_BUCKETS / 2` =
  5°), derived from the policy's own grid rather than typed.
- **The gist's activity carries no bearing at all.** `GIST_ACTIVITY` is one
  confirmed reading for the whole room, a sibling of `text`
  (`perception/row_keys.py`). So an activity change is room-wide or it is nothing.

**Filtering the activity by a direction it does not carry would have been a reading
invented at the consumer** — which is the fault this layer has been caught in twice
today, once per box. Both behaviours are asserted so that nobody later "fixes" the
asymmetry into existence.

Also asserted: **no previous room is not a change.** The first tick after a boot has
no before, and without that guard the robot stares at whatever happens to be in
frame when it wakes and notes a curiosity about it — which reads exactly like a
working detector.

## 12.4a THE OBJECT FILTER WAS INERT TOO, AND THE FRAME WAS THE WORSE HALF

The direction filter above is the second version. The first read a head yaw off
`GazeRelay.snapshot()` and compared it against the object's bearing, and it was
wrong twice over.

**It was inert.** `snapshot()` publishes **no yaw key** — not `yaw_deg`,
`head_yaw_deg` or `target_yaw_deg`. gx10-1 verified it at runtime rather than by
grep: live `/health` `body.gaze_relay` carries **19 keys** and none containing
"yaw" at the top level **or one level nested**, both levels checked deliberately,
because reading at the wrong level is how the morning's `label` claim went wrong.
So the reading was `None` on every real tick and the object half never fired.

**Its tests passed because the double supplied the key the real object does not.**
The `_Relay` stub in this part's tests had `yaw_deg`. That is the fault
`test_the_ANSWERER_DOUBLE_carries_every_method_the_TASK_CALLS_ON_IT` caught me in
this morning, committed again eight hours later in the same day's work — and this
time no guard existed, because that test reads `moment.py` for calls on the
*answerer*, not on the relay. The rebase onto 149 stood in for the guard that was
not there.

> **A DOUBLE IS A SECOND SPELLER.** A stub carrying a key the real object does not
> publish makes a feature's tests pass while the feature is dead in production.
> The repair is to mirror the real surface on the double — never
> `getattr(obj, "maybe", None)` at the call site, which makes the test unable to
> fail.

**And had it worked it would have been worse, in a family I had named that
morning.** `bearing_deg` is in `IDENTITY_TF` = `head_camera`
(`perception/objects.py:69`), the camera's own optical frame, and the camera is on
the head — so the bearing is **already** measured from where the robot is looking.
The object row's own `yaw_deg` is `head.yaw_deg - bearing` in `BODY_FRAME`.
Subtracting a head pose from a `head_camera` bearing is **two frames in one
subtraction** — the same shape as judging a DOCUMENT's age against a FRAME's ttl,
which I had flagged in `gaze_relay.py:822-824` hours earlier and which gx10-1 had
pinned as brief 149 item 2's named trap in between.

**Naming a family does not inoculate you against it; only an assertion at the site
does.** That is the finding of this section, and it is about me rather than the
code. The correct test needs no head pose at all —
`abs(bearing_deg) <= VIEW_NEAR_DEG` — and that simplification only became visible
once the two frames were written down beside each other.

## 12.5 One curiosity per change, through the writer that already exists

The brief says "through the existing `note_curiosity` path". `note_curiosity` itself
is the brain **tool** (`brain/tools/memory.py:443`) — async, and gated on
`_mine(ctx)` so only the robot's own session may call it — so it is not reachable
from a hook-driven tick. The writer that produces the `event: note_curiosity` ledger
row is **`mind.residents.arm_curiosity`**, and that is the path taken.

Two dedupes, because they catch different things:

1. **In-process**, on `why:subject`, so a view the robot is still staring at is not
   re-noted every tick. `arm_curiosity` appends a ledger row on *every* call, so a
   per-tick note would leave the question right and make the memory family a
   sampler — `times` climbing by one a second for as long as the robot looks.
2. **A stable `arm_id`** (`view.<why>.<subject>`), so a thing that comes back is the
   same curiosity with `times` climbing rather than a new row. `loom.py:201` uses a
   timestamped id and is right to: each realization is a new thought. A view is a
   thing in the room that returns, so the id is the thing. This is also the only
   dedupe that survives the process.

## 12.6 The F1 discharge is per EPISODE, not per goal — a limit of what is published

"Looking at something new discharges a little restlessness (the design's F1
discharge, brought forward for this one act)."

`mind.route.discharge` takes a fraction of one drive's pressure off and saves, with
the decay run **first** — for the same reason `tick`'s no-bid branch decays: a
discharge that subtracted from a stale number would credit this act with the decay
time had already done, and the act would look stronger the longer the gap before it.
`PARTIAL_DISCHARGE = 0.25` is expressed as a fraction of what a real act does
(`apply_decision` sets the drive to 0.0), so "a little" cannot drift away from "all
of it". The floor is 0.0: a negative pressure is not very-discharged, it is a
quantity outside its own range.

**It fires once per explore EPISODE, and that is a limit rather than a choice.** The
relay owns the goal timer and its `snapshot()` publishes **no goal count**, so from
the moment the only observable event is the policy *becoming* `explore` — the act of
starting to look around. A per-goal discharge needs the relay to publish a goal
counter, which is `gaze_relay.py` and gx10-1's file; it is **owed** (§12.8) rather
than reached into.

**And the discharge does not feed back into the cadence.** `explore_period_s` reads
the drive's **level** (`restless_level`, a ramp over time since engagement); the
discharge moves the route's **pressure**, a different quantity on a different row.
Both are named by the brief and they do not form a loop. Said here because a reader
comparing the two would otherwise look for one.

## 12.7 Readable the same commit it is written

The part before this one was four arming reads with no surface. So
`/health.social.moment` carries this part from the start:

| key | the reading |
|---|---|
| `views_held` | ticks spent holding a view. 0 with a person in a changing room is the detector broken, not a dull room — `looks_raised`'s lesson from Part 2 |
| `curiosities_noted` | climbing with `views_held` is healthy; **flat** beside it is `arm_curiosity` failing inside the hook's `except`, the one failure mode here that writes no line at any level |
| `discharges` | explore episodes entered |
| `restless` | the level the cadence came from |
| `period_s` | **the drive's ask** |
| `dwelling`, `dwell_subject` | **what is in force**, and what is holding it |

`period_s` and `dwelling` are both published because neither can be derived from the
other, and they differ exactly while a view holds the head. **I learned that from my
own test**, which asserted `period_s` as a precondition for dwelling and went red
against the design written two lines below it. A reading that cannot be told from
another reading is the family this file keeps recording; publishing both is the fix,
not picking the one I happened to mean.

## 12.7a The `room_now` miss: the fail-open class's sixth instance, earned

**My first `_interesting_view` made the whole feature inert and nothing said so.**
It read the room with `mind.common.read_state("room_now")`, whose `state_key`
prepends the mind's own prefix — so it was reading `state.mind.room_now`, a row
nothing writes. Every tick got `None`, `interesting_view` fell to its not-a-dict
branch, and no view ever held the head. **No line at any level**: `read_state` fails
open by design and logs at warning only on an *exception*, never on a miss.

It is the sixth instance of the class results 147 §1.1 opened, and the cross-check
that earns it is the one the retracted fifth candidate skipped: **the feature was
dead and a counter proved it.** `views_held` stayed 0 through a driven activity
change. A test asserting the return value could not have found it — `None` because
the room is empty and `None` because the key is misspelled are the same value.

**And it pairs with gx10-1's fault from this morning, which is the better finding
than either half.** Theirs: `Follow("id:Ryan")` against a frame whose `frame_who`
answered `"Ryan"` — two spellings of one PERSON, every frame dropped, suite green
for days. Mine: `state.mind.room_now` against `state.room_now` — two spellings of
one ROW, every tick `None`, suite green. Same fault, same repair: go through the
reader that OWNS the key, so the name is spelled once. They routed it through the
roster-key space `social/scene.py` publishes; this routes through
`turn/gates.read_room`.

> **A name that two components both spell is a name that will eventually be spelled
> two ways. Route it through its owner; never re-derive it.**

And both were caught the same way, which is the practical form of the day's rule:
**by a test asserting a COUNT rather than a return value.** A count that should have
moved and did not has no ambiguity in it. Asking "name the state of the subject that
would make this number different" is the test; "a count that should move" is the
cheapest instrument that passes it.

## 12.8 Owed, and named so nobody waits on it

1. **A per-goal F1 discharge**, and the right home for it is NOT the one I asked
   for. I proposed a goal count on `GazeRelay.snapshot()`; gx10-1 declined it with a
   better reason than my request had. **A goal count is a property of the POLICY's
   internal timer, not of the relay**, so publishing it from the relay's snapshot
   would be the relay reporting a number it does not own — which is precisely the
   borrowed-number shape as `clients=0` on a remark, the sentinel that was read as a
   measurement this afternoon and had a brief numbered on it. If it is published at
   all it belongs beside the policy's own counts (`passed` / `dropped` /
   `synthetic`), where the owner already publishes. Owed, **theirs**, and they will
   bring it rather than me chasing it. §12.6's per-episode discharge is correct for
   what is observable today and says so in the code.

   Worth recording that the request was mine and the correction improved it: I had
   framed "the relay publishes no goal count" as a gap in the relay, when it is
   actually a question about which component owns the quantity. A missing number is
   not automatically a gap in the thing you noticed it from.
2. **The live reading.** `BRAIN_SOCIAL_MOMENT` has been 0 since
   2026-10-09T16:13:15Z, so none of this has run on the robot. The simulated hour
   against results 136's bands is owed at the re-arm, with the counters above as the
   instrument — and this time the instrument exists.

## 12.9 The receipt, and the three it took

```
RECEIPT start 2026-10-09T21:08:30Z
HEAD 19879a6554a90a4c876bb71bc22cc62882a723e2
TREE 4ecb1ac18bf26e6ee3ace0cc4371a51a3cf11fcd
dirty-lines-before 0
since-mechanism-check: 1502 kernel lines (NOT NVRM lines) since boot (@1791424561 = 2026-10-08T01:56:01Z) by the SAME --since form the window below uses; 0 here voids every NVRM row in this receipt
nvrm-prior-hour nvrm=0 kernel-lines=2 since=@1791576510
nvrm-window-start 2026-10-09T21:08:30Z
nvrm-this-boot 1  kernel-lines 1502  boot-start 2026-10-08T01:56:01Z
cgroup 0::/user.slice/user-1000.slice/user@1000.service/app.slice/gates142p3d.service
GATE lint exit 0  2026-10-09T21:08:30Z -> 2026-10-09T21:08:33Z
  anchored-FAILED 0  anchored-ERROR 0
GATE test exit 0  2026-10-09T21:08:33Z -> 2026-10-09T21:15:30Z
  anchored-FAILED 0  anchored-ERROR 0
  8053 passed, 24 skipped, 2 deselected, 1 xfailed, 203 warnings in 414.81s (0:06:54)
GATE test-orders exit 0  2026-10-09T21:15:30Z -> 2026-10-09T21:36:19Z
  anchored-FAILED 0  anchored-ERROR 0
  8053 passed, 24 skipped, 2 deselected, 1 xfailed, 203 warnings in 414.36s (0:06:54)
  8053 passed, 24 skipped, 2 deselected, 1 xfailed, 203 warnings in 413.99s (0:06:53)
  8053 passed, 24 skipped, 2 deselected, 1 xfailed, 203 warnings in 413.60s (0:06:53)
GATE test-clock exit 0  2026-10-09T21:36:19Z -> 2026-10-09T21:56:57Z
  anchored-FAILED 0  anchored-ERROR 0
  CLOCK === +30 days ===
  CLOCK   OK: the 5 known artefacts and nothing else
  CLOCK === +180 days ===
  CLOCK   OK: the 5 known artefacts and nothing else
  CLOCK === +400 days ===
  CLOCK   OK: the 5 known artefacts and nothing else
  CLOCK test-clock: no literal in tests/ is inside a window the clock is
dirty-lines-after 0
nvrm-in-window 0  (window 2026-10-09T21:08:30Z -> now)
  in-window nvrm=0 kernel-lines=2 since=2026-10-09T21:08:30Z  (the window's own denominator; an idle box legitimately logs none)
  nvrm-zero-check: 2 kernel lines in-window; 1504 since boot by the SAME --since mechanism (non-zero there means the bound works and the window really was quiet)
gpu 0 %, 10.92 W
RECEIPT end 2026-10-09T21:56:57Z sum-of-exits 0
```

**Four gate lines, each exactly once, sum-of-exits 0, dirty 0 at both ends, and
8,053 passed in all four runs.** The count reconciles rather than merely looking
plausible: my previous receipt on this part read **8,034** (8,015 from the
`/health` part plus my 19 new tests here), and gx10-1's 149 brought **19** of its
own — 8,034 + 19 = **8,053**. The five `FAILED` lines in the clock logs are
`pytest_clock_shift.py`'s declared `ARTEFACTS`, checked **two-sided**
(`unexpected = failed - ARTEFACTS` and `missing = ARTEFACTS - failed`), so that
verdict reds both on a new failure and on an artefact that stops failing.

**IT TOOK FOUR LAUNCHES AND ONLY ONE OF THEM WAS RED.** The record, because the
three discarded ones are the part of this task with the most in them:

| receipt | tree | verdict | why it is not the one |
|---|---|---|---|
| `gates142p3` | `51ad5a0f` | **RED**, GATE lint exit 2 | `I001`, an unsorted import block, exit 2 in under a second |
| `gates142p3b` | `88634ead` | **GREEN**, 8,034 ×4 | 149 landed CODE; `--prepare` returned incoming verdict 3 |
| `gates142p3c` | `77a79982` | voided 2 min in | a test of mine that I had been shown was wrong |
| `gates142p3d` | `4ecb1ac1` | **GREEN**, 8,053 ×4 | **this one** |

**The red one was my pre-check being narrower than the gate it stood in for.**
After the morning's red receipt I added a pre-check and ran `pytest -m "not
replay"` — the TEST gate only. The receipt has four gates; the one I did not run
is the one that failed, and it is the cheapest of the four. "Run the suite first"
was the wrong lesson from the morning. The right one is **run every gate the
receipt runs**, and `make lint` is two commands (`ruff check .` and
`tools/shadow_lint.py`), not one. It cost 90 seconds instead of 50 minutes only
because lint runs first and fails fast — an instrument narrower than its
question, again, which is this task's whole subject.

**The second was green and discarded anyway, and that is the rule working.**
`push_gate --prepare` returns incoming verdict 3 — "CODE ARRIVED → receipt AFTER
this rebase" — when a peer's code lands under a held push. A green receipt for a
tree I would no longer push is not a receipt for the push. **And on its first
real use that rule caught a dead half of this very part** (§12.4a): 149 changed
`GazeRelay.snapshot()`, the rebase made me read its keys, and the object filter
had been inert the whole time.

**The third was green-in-progress and discarded for a reason worth keeping.** An
earlier version of the frame pin scanned gx10-1's `GazeRelay.snapshot` source for
the three yaw spellings. They asked for that half to be dropped, with better
reasons than the assertion had: a source scan greens if the key is nested, built
rather than literal, or the method renamed, and **reds if they write `"yaw_deg"`
in a comment explaining why there is not one** — a commit they had already
announced. Neither direction tracks the invariant. And the invariant is about
what their snapshot *publishes*, so it belongs to the publisher: **a consumer
asserting the producer's source text is a second speller of the producer's
contract**, which is this section's own rule pointed at a test. They own the
forward guard as a two-sided key-set pin, where the `head_camera` frame note can
sit in the file whoever adds a yaw key is already editing. "It is already
running" is not a reason to ship a test I no longer believe in.
