# The mis-transcribed name: the read before the build (2026-09-18)

Ryan, ~17:0xZ: *"The old app had a list of 'mis-translated' names to be replaced with "Reachy", like
"Ritchie", "Ricci", can we copy that list and logic?"*

---

## The decisive fact: the model sees "Richie", and it has been coping with it for eleven days

**Nothing in this brain rewrites transcript text.** In **3,324 real user turns** (2026-09-06 →
2026-09-18):

    "Reachy"   0 occurrences
    "Richie"  44        "Reggie"   8        "Ricci"   7

**The robot's own name never once reaches it.** And it is not a silent failure — **30 assistant
turns echo the mishearing back**:

> 2026-09-15 — *"Rich, Richie, Reachy — pick one, they're all mine"*
> 2026-09-17 — *"I misheard you earlier — Rich for Reachy, Ricci for me."*

**The robot has been apologising for a mistake it did not make.** The console renders `turns.text`,
so Ryan has been reading the mishearing too.

## What the old app did: it rewrote the text upstream of everyone

**In the STT service, not the gateway and not the Pi.** Logic
`RRRobot/cortex/app/substitutions.py:41-111`; list `RRRobot/cortex/config/stt_substitutions.json`.
`realtime.py:373` — `final_msg = {"type": "final", "text": apply_substitutions(text)}` — plus
partials (`:533`, `:539`) and batch (`batch.py:92`).

**So the brain and the console never saw "Richie" at all.** The stated reason
(`substitutions.py:5-6`): *"parakeet.cpp is greedy-only (no decoder biasing hook), so a surface
rewrite is the only lever."*

### The list, verbatim — all `word_boundary: true, case_insensitive: true`

    Richie -> Reachy      Rachine -> Reachy     Reggie  -> Reachy
    Ritchie -> Reachy     Ricci   -> Reachy     Richia  -> Reachy
    Reachie -> Reachy     Sydney  -> Sidney     (a person, not the robot)

`docs/rules/voice-gateway.md:100-116` already carries all eight with the port note *"carry: re-check
whether the chosen STT runtime has a biasing hook"*. **The rule was written down and the port took
half of it.**

## What this brain inherited: the detect-only half

The old app **also** pulled the list for wake purposes — `RRRobot/brain/reachyd/main.py:141-169`,
explicitly *"belt-and-suspenders … Cortex already rewrites these upstream"*. **That second,
detect-only consumer is the one this brain has**, at `gates.py:137-156`, feeding **only** the name
gate (`all_names` → `name_in` → `name_hit`). Pure `re.search`, no substitution.

**The belt was carried and the braces were not** — and the belt was the redundant one.

**No refresh path exists.** `console/api.py:1190-1213` accepts `PUT /api/stt/substitutions` and
returns **`"applied": False`** with *"This brain has no STT substitution service."* The row has
never been written. `tests/golden/test_substitutions.py` states it outright: *"there is no
substitution service in this brain … 0 carried."*

**Checked where a rewrite would have to live, and it is absent at every one** — `_on_final`
(`session.py:2502`), `Turn(text=…)` (`:2624`), **`body/server.py:512` `chat.send` which is the
deployed path**, `chat.overheard` (`:541`), and `engine.py` (the only `.text =` is a coalesce join).

## Sizing: small, with two real traps

**Frequency: 58 of 3,324 turns, 1.7%**, spread evenly across all eleven days (6,9,1,5,10,7,2,2,7,7,2)
— **steady, not a spike**, so it will not fix itself.

**The work is ~60–90 lines**: a `fixups.py` carrying the eight rules verbatim with `\b` +
`IGNORECASE` and **exact strings, never fuzzy** — commit `cc0bd41` already priced that:
*"edit-distance scores 'reach'/'preachy' above the real mishearings"*. One call site covers both
submitters.

**TRAP A — there is nowhere to keep the original.** The `turns` table has no `text_original`
column. *"Keep the original on the row"* needs a **migration**, and that is the only non-trivial
part.

**TRAP B — "Richie" and "Reggie" are real given names; "Ricci" is a real surname.**
`brain/src/brain/tools/reserved_names.py:196-198` already prices it: *"a real Richie pays one
extra…"*. **A blanket rewrite makes a guest named Richie unnameable in the transcript** — the robot
would record a person's name as its own.

**Two smaller notes**: a third copy of the list lives at `enrolment_wake.py:180` and would need to
stay in sync; and `Sydney → Sidney` is a *person*, deliberately excluded at `gates.py:144-146` —
carry it only if that is in scope.

**The failing test**: `assert Turn(text="Hey Richie").text == "Hey Reachy"` — fails today.

---

# The build and the publish

**Committed `5b30e32`, published 2026-09-18T18:22:21Z**, two hours inside the 20:30Z clock.
Raw under `bench/45/gx10-1/verification.txt`.

## The publish

    18:22:20Z   tree clean (0 modified) · quiet gate direct read: 0 busy runs
    18:22:21Z   systemctl --user restart brain          (no units-install needed: no unit changed)
    18:22:28Z   brain active · /health 200
    18:22:38Z   shell link connected · brain_id hexapod-a0f61bf09f7d

**The tree-clean check sits beside the gate read deliberately** — a restart publishes the disk, and
two sub-agents had been editing `brain/` earlier in the evening.

## The eight rules, as the constant carries them

    Richie  -> Reachy     Rachine -> Reachy     Reggie -> Reachy
    Ritchie -> Reachy     Ricci   -> Reachy     Richia -> Reachy
    Reachie -> Reachy     Sydney  -> Sidney     <- a person's spelling, not the robot's name

**File order preserved from `RRRobot/cortex/config/stt_substitutions.json`.** Ryan asked for all
eight (*"All of the examples were common transcription errors of the spoken 'Reachy', so acceptable
that 'Reggie' is included"*). **His message spelled the target "Sideny"; the rule uses the file's
`Sidney`**, verified at `stt_substitutions.json:33-34`, and his wording appears **only** in the
comment. A relayed typo in a substitution table would introduce the error the table exists to fix.

### The wake set is DERIVED, so the exclusion is a fact of the data

    MISHEARD_AS_REACHY : ('Richie','Ritchie','Reachie','Rachine','Ricci','Reggie','Richia')
    SEEDED_WAKE_ALIASES: ('Richie','Ritchie','Reachie','Rachine','Ricci','Richia')
    DEFAULT_WAKE_NAMES : ('Reggie','Reachy')
    all_names          : ('reggie','reachy','richie','ritchie','reachie','rachine','ricci','richia')
    Sydney/Sidney in wake set: False

**Same tuples, same order as before the change** — checked against a reading taken this morning
while three separate copies still existed. **A ninth rule cannot teach the robot a new name: if the
replacement is not `Reachy`, it is not a wake name.**

## The spot check

    'that sermon was preachy'     -> unchanged      'Hey Richie, are you there?' -> 'Hey Reachy, …'
    'reach for it'                -> unchanged      'tell Sydney about it'       -> 'tell Sidney …'
    'Ricciardo drove well'        -> unchanged      'a rich reachyness'          -> unchanged

## The mutation proof, and what it actually shows

**Dropping `\b` at `fixups.py:130`** reddens three tests and produces:

    'Ricciardo drove well'  ->  'Reachyardo drove well'

**A real person's name mangled into the robot's own.** File restored byte-identical, verified by
`diff`.

**And the mutation is more precise than "the boundary protects real words".** `preachy` and
`reachyness` survive *even without* `\b` — because no key is `reach` or `reachy`. **The boundary
protects words that CONTAIN a mishearing as a substring**: `Ricciardo` (Ricci), `Richies` (Richie),
`parachine` (Rachine). That is the real exposure, and it is a surname, a plural and a noun.

The builder separately proved the fuzzy trap by swapping in a `difflib` matcher — **the exact shape
`cc0bd41` rejected** — which reddens all six trap pairs including *"that sermon was **reachy**"*.

## Tests

**41 tests, every one seen red before green** (`tests/rules/test_fixups.py`). **210 re-run by the
orchestrator** across `test_fixups`, `test_gates`, `test_substitutions`, `test_import_smoke` — exit 0.
**Every must-not-match sits beside a must-match**, so a rewrite that did nothing could not read as
success.

## Where the original lives — no migration

`turns` has **no** `text_original` column and adding one is a **full rebuild** under `0002`'s rule.
So `_record_name_fixup` (`engine.py:3794`, called `:1896` and `:1005`) writes **one ledger row**:

    {"event":"stt_name_fixup", "run_id", "session_id", "turn_id", "text_raw", "text"}

— the **exact shape `_record_stripped_cues` and `_record_pacing` already use.** `Turn.text_raw`
(`turns.py:51`) carries it in memory. **One row per rewritten turn and none for the other 98.3 %**,
so the record costs nothing on turns that need nothing.

## The three apply sites

    body/server.py:530    chat.send       <- THE DEPLOYED PATH (the Pi submits over /robot)
    body/server.py:559    chat.overheard
    gateway_voice/session.py:2644

**Not in the engine**: typed console text is not a transcript, and rewriting it would correct
something nobody misheard.

## Untested — and it is the whole live half

**Everything above is static. Not one of these has happened, because Ryan has not spoken since
16:32:57Z — 110 minutes at the time of writing:**

* **the rewrite landing on a real turn** — `text` reading `Reachy`, the `stt_name_fixup` row on the
  ledger with the mishearing in `text_raw`;
* **the gate waking on rewritten text live** — it now sees `Reachy` where it saw `Richie`;
* **no apology for a mishearing** — the behaviour Ryan actually noticed;
* **and every one of the 0.8.0 audio measurements**: turn-end → first-heard, tag-to-sound error,
  the filler flush at run start. `emotes {queued 0, fired 0, dropped 0}`, `filler_flushes 0`,
  `first_speech_out null`.

**All four wait on the same event: him speaking once.**

---

# It landed: his robot heard its own name

**Ryan, 2026-09-18, verbatim:** *"…Yes, the name is coming in right now"*

**The first two rewrites in the system's life, from the ledger:**

    21:43:19  run rfcf5d04b93ec
      text_raw : 'Hi Richie, how are you?'
      text     : 'Hi Reachy, how are you?'

    21:46:08  run r403be43a4c95
      text_raw : "Oh, you're a weird one, Richie."
      text     : "Oh, you're a weird one, Reachy."

    select json from ledger where json_extract(json,'$.event')='stt_name_fixup'

**The model, the console and the ledger's `turns.text` all read "Reachy". The mishearing is
preserved in `text_raw` on the row** — so nothing is lost and the correction is auditable, which is
what the no-migration route was chosen to give.

**Both were `Richie`**, the most common of the eight and 44 of the 58 alias turns in the eleven-day
read. **Two rewrites in four minutes of conversation** — against **zero** occurrences of "Reachy"
in 3,324 prior turns.

## The untested items his turns closed

* **the rewrite landing on a real turn** — closed, twice, with `text_raw` beside each;
* **no apology for a mishearing** — closed: **no assistant turn in this session mentions
  mishearing, misheard, or "pick one"**, against **30 such turns in the eleven days before.**

## Still open

* **the gate waking on rewritten text** — his turns did not need a wake (the robot was already in
  conversation), so `name_hit` was not the thing admitting them. **Untested, not failed.**
* `Sydney → Sidney` has not fired; no person of that name has been spoken of.
