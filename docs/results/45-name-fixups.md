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
