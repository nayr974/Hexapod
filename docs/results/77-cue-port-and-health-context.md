# Results 77: the disk-drive sound, and the robot stops being told things nothing verified

Box: **gx10-1**. HEAD **`9f80eedc`**, tree clean. Raw under `bench/77/gx10-1/`.
Written 2026-09-23 from `docs/tasks/77-cue-port-and-health-context.md`.

Ryan's report, which is the whole brief in two sentences: *"the tool sound
worked, but it's not the 'disk drive sound' that should have been ported from
the old app. Separately, the robot consistently complains that its functions
are down. I'm not sure if the health information is broken or just not
implemented yet. If broken, let's fix it. If not implemented, let's remove it
from the robot's context until working."*

**Both complaints were right, and the second one turned out to have two causes
of the same shape: the model is told things about itself that nothing
verified.** A dead check pointed at the wrong machine, and a bench fixture
sitting in the live prompt for seventeen days.

Where a query is printed below it is the read that produces the figure against
the live store (`~/.local/share/hexapod/hexapod.db`, schema at
`brain/store/schema.sql`); the figures and their timestamps are the working
session's, taken at the moments stamped.

---

## Part A — the cue is the recording now, not an imitation of its envelope

### A.1 The provenance, and why this morning's refusal was correct

The old app's tool sound is **not a synthesis and not Ryan's recording**. Its
own comment says what it is, at `RRRobot robot/src/rrrobot/audio/filler_sounds.py:143-145`:

    These are REAL 3.5" floppy-drive seek bursts (a freesound.org
    CC0 recording), trimmed to 5 distinct seeks, resampled to 16 kHz, level
    ~0.25 peak, and EMBEDDED here as zlib+base64 int16 PCM.

**CC0 is what makes the port clean — not ownership.** A CC0 dedication carries
no attribution requirement, so copying the samples into `body` needs no notice
and grants no claim. The origin is recorded in
`body/src/body/shell/sfx_tool_pcm.py`'s docstring because a reader deserves to
know what they are listening to, not because a licence demands it.

**The correction that belongs here as loudly as the finding:** body 0.8.1
refused to copy the blob on provenance grounds, and this morning a classifier
refused the same copy under "Sensitive-Source Provenance". **That refusal was
correct on the facts it had** — at the time the licence was unverified, and
`sfx.py` argued in its own comments that copying 60 kB of base64 out of a
read-only checkout "would carry a licence claim this session cannot check".
Task 77 went and read the licence. The refusal's *reason* stopped holding; the
refusal was not a false positive and is not recorded as one.

The second half of 0.8.1's argument — "a blob no test can read" — was simply
false. A test reads it fine, and two of them now do.

### A.2 What shipped, verified from inside the built wheel

`body/src/body/shell/sfx_tool_pcm.py` carries RRRobot's `_TOOL_SAMPLES_B64`.
The verification was run **from inside the built wheel, with the module's own
decoder** — not from the working tree, because the working tree is not what
goes onto the Pi:

    5 clips
    samples   [6080, 10240, 6080, 5760, 5760]
    seconds   0.38 / 0.64 / 0.38 / 0.36 / 0.36   (at 16 kHz)
    peak      8224 on every one of the five      (0.25098 full scale)
    pcm sha256  81166b3711e2585df61bbbcc1da13ad6e2d3e749689cf5f2a042d74f1e9ce86b

That digest is **byte-identical** to an independent decode of RRRobot's blob,
which is the assertion `test_the_tool_bank_is_the_old_apps_recording_sample_for_sample`
makes, and `test_the_tool_cues_pcm_is_inside_the_BUILT_wheel` is the one that
opens the wheel rather than the source tree.

    wheel sha256  59f115e3a265f3472fd99563fb2e76b8a4f05ef450e8954a00151229e9922163
    wheel bytes   435,314
    version       body 0.8.2  (body/pyproject.toml:60, body/src/body/__init__.py:6)

### A.3 Two constraints carried from the old app's comment, and one struck

**Carried: the PCM is embedded in a `.py`, never a package-data file.** The
old app's author verified this the hard way — a build declaring no
`package_data` shipped a wheel with `prompts/default.txt` **absent**, and
`prompts.py` fell back to an inline prompt with nothing erroring. Our `body`
wheel declares no package data either, and it is installed onto the robot with
`pip install --force-reinstall --no-deps` into a venv 139 distributions deep.
A silently missing asset there is a cue that stops playing with no log line.

**And the precedent is recorded as a precedent, not as a still-true claim
about that repo: RRRobot has since FIXED it.** `robot/pyproject.toml:118-120`
now declares

    [tool.setuptools.package-data]
    rrrobot = ["prompts/*.txt", "coral/models/*.tflite"]

with a comment that says why, and names the tool-chirp samples as the case
that chose embed instead. The reasoning still holds for *our* wheel; the
sentence "his wheel drops data files" no longer describes his repo.

**Struck: "MIXED OVER the ambient thinking loop".** The source comment's last
sentence says the clip is "played standalone when the speaker is idle, or
MIXED OVER the ambient thinking loop (the loop keeps flowing underneath)".
**That is false on this shell.** `shell/audio.py` drives one serial FIFO to the
speaker — body 0.8.1 corrected exactly this — so the cue *interrupts* the
ambient loop and the loop resumes after it. There is no mixer to do it with.
**The port carries the audio and not the assumption.**

### A.4 The test that would have failed on the true sound

This is the finding of Part A that outlives Part A.

0.8.1 shipped `test_the_tool_cue_is_a_burst_of_ticks_and_not_one_tone`. It
counted **runs of exact zero** in the clip to prove the cue was a burst of
ticks rather than a single tone. **A run of exact zeros is a property only a
synthesiser has.** The real recording holds **6 to 18 zero samples per clip
and no silent run at all** — a microphone does not produce digital silence
between seeks. The test passed the thing it was written against and would have
**failed the sound it was written to protect**.

Replaced by `test_the_tool_cue_is_a_recording_and_an_oscillator_cannot_fake_it`,
which measures autocorrelation and spectral flatness — quantities a tone
generator cannot fake in the direction of a recording:

    the ported recording     0.46 – 0.55
    the 0.8.1 synthetic tick 0.84 +
    a pure tone              0.995

Also added: `test_the_tool_cues_durations_and_peak_are_the_old_apps_five_seeks`
and `test_the_tool_bank_keeps_five_variants_and_the_random_pick`.

### A.5 The constants

    TOOL_MIN_S   0.30 -> 0.36    the recording's own shortest seek
    TOOL_MAX_S   0.64            the recording's own longest
    TOOL_PEAK    0.25            unchanged; still Ryan's knob

`TOOL_PEAK` is the one judgement in the file that is his. The recording's own
peak is 0.25098 (`sfx_tool_pcm.SOURCE_PEAK`); every sample is scaled by
`TOOL_PEAK / SOURCE_PEAK` and then by the family volume, so `TOOL_PEAK` still
means "peak full scale" and turning it moves the cue and nothing else
(`sfx.py:405-434`).

### A.6 Both clips, side by side

`bench/77/gx10-1/sfx/` — 16 kHz mono, all five variants in order, 0.35 s of
silence between, rendered at family volume 1.0 (the robot plays them through
`shell/audio.py`'s 0.75, so these are louder than the room):

    tool-0.8.1-synth.wav   0.392 / 0.445 / 0.522 / 0.541 / 0.447 s, peak 0.2500
    tool-ported.wav        0.380 / 0.640 / 0.380 / 0.360 / 0.360 s, peak 0.2500

The blob itself is not copied under `bench/` — it lives in
`body/src/body/shell/sfx_tool_pcm.py`, which is what the wheel ships.

---

## Part B — "my functions are down": a real check pointed at the wrong machine

### B.1 / B.2 The field, its source, and what it actually read

`mind/vitals.py`'s `MIND_UNITS` probed four **local systemd units**:

    tier-a-vllm.service
    tier-b-vllm.service
    tts-qwen3-vc.service
    stt-nemo-speech.service

On gx10-1 all four are **installed, `disabled`, and inactive/dead — their logs
stop 2026-09-08**. And not one of them is the thing the brain talks to:

* **Tier A** is the `qwen38-flash` **container** on `127.0.0.1:18300`
  (`BRAIN_TIER_A_URL`). The unit is a leftover.
* **Tier B, TTS and STT run on gx10-2** — `BRAIN_TIER_B_URL`
  `192.168.200.2:8004`, `BRAIN_VOICE_TTS_URL` `192.168.200.2:8013`,
  `BRAIN_VOICE_STT_URL` `ws://192.168.200.2:18801`. Their units live under
  `deploy/gx10-2/`. The copies under `deploy/` are gx10-1's leftovers and can
  never be active here.

So the probe read four units that were dead **by construction**, the vital
reported `bad` on every tick, and its line went into the Self block of every
turn:

    Part of my thinking is offline (unreachable: tier-a-vllm, tier-b-vllm,
    tts-qwen3-vc, stt-nemo-speech), ... now.

`mind.soma.vitals.mind.last_beat` reads `degraded` from **2026-09-07T15:07:31Z**.
**Sixteen days of a false claim.**

This is the verdict Ryan's question asked for: **not "never implemented" and
not "stale" — a real check, correctly implemented, aimed at things that are
not the system.** The machinery under it is fine and unchanged.

### B.3 What was true at the exact moment it said otherwise

Run `rdc5383699a89`, **15:42:51.077Z**, the turn in which it told Ryan *"my
eyes and ears have been out since yesterday morning"*:

    turns id 7371   source='voice'   15:42:50.773Z   his speech, transcribed  -> STT was up
    runs  rdc5383699a89                              the turn was served      -> Tier A was up
    turns id 7372   speech_outcome='spoken'  81,480 ms of reply               -> TTS was up

    sqlite3 ~/.local/share/hexapod/hexapod.db \
      "SELECT id, ts, source, speech_outcome FROM turns
        WHERE run_id = 'rdc5383699a89' ORDER BY id"

**Its eyes were never out either.** In the same `mind.soma` row the `sight`
vital read

    status      ok
    reason      "camera live"
    streak_good 158

and `read_sight` returns `ok` **only** when `camera_ok is True` — the bands are
checked in the source's order and `ok` is tested before the dark clock, for the
documented reason that "an EFF_DARK-only read would fabricate a false recovery
over a dark camera at the 03:45 kickstart" (`mind/vitals.py:161-170`).
Perception ran **13.8–14.0 Hz through 15:00–15:50** and a `[camera-presence]`
wake fired at **15:41:00**, ninety seconds before the sentence.

**The model was generalising from one vital's reason string.** The `mind`
vital said thinking was offline; the model turned that into "eyes and ears",
which no vital said and two vitals contradicted. That is worth stating
plainly, because it sets the size of the fix: a single unverified line in the
Self block does not stay in its lane.

### B.4 The fix, and the same fault pointing the other way

    MIND_UNITS: tuple[str, ...] = ()

and — this is the half that matters — `MindProbe._probe` no longer falls
through an empty loop:

    if not self.units:
        return Reading("unknown", "no engine units are probed on this box")

**An empty probe used to return `ok, "engines up"`.** That is the same fault as
the one `MIND_UNITS` carried, pointing the other way: a reading nothing
produced. "A beat never speaks a precision it did not measure" (`soma.coarse`)
— and a **status** is a measurement too.

`unknown` → no status change → rule 94 → no `Body:` line reaches the model.

**Confirmed live.** After the restart, `state.mind.soma` at
**2026-09-23T21:31:51Z**:

    sqlite3 ~/.local/share/hexapod/hexapod.db \
      "SELECT json FROM state WHERE key = 'mind.soma'"
    -> vitals.mind.status = 'unknown', vitals.mind.line = None

Tests: `test_the_mind_probe_reads_nothing_by_default_and_so_claims_nothing`
and `test_a_vital_the_probe_cannot_read_writes_no_body_line`.

**A box whose engines really are systemd units passes them in.** The machinery
below `MIND_UNITS` is unchanged and correct; it just has nothing to read by
default on this one.

### B.5 The integration lines are real reads and were left alone

The Home Assistant, Roon and briefing status lines (`INTEGRATION_LINES`,
`blocks.py`) are **correct real reads of a genuinely unconfigured
integration** — `"HA_URL, HA_TOKEN missing…"`. They say a true thing about a
thing that is not set up. Nothing changed.

---

## Part B, second half — a bench fixture in the live prompt for seventeen days

### The rows

**Every one of the twelve `state.self.*` rows in the live store was written by
`bench.11.partD.fixture`, `updated_at` 2026-09-06T20:44:06.647Z, and never
updated.**

    sqlite3 ~/.local/share/hexapod/hexapod.db \
      "SELECT key, writer, updated_at, json FROM state
        WHERE key LIKE 'self.%' ORDER BY key"

These are the strings, in full, because they are the finding:

    self.overheard   ["something about the kitchen light again", "a delivery at the door around two"]
    self.goal        "whether the kitchen light thing was ever actually resolved"
    self.intent      "ask about the delivery when there is a gap"
    self.needs       "nothing urgent; the left front knee servo is running warm"
    self.soma        {"text": "nominal; knee servo 47 C, battery 78 %"}
    self.taste       "Still turning over the Reich record from last night."
    self.concept     "Thinking about how a room sounds different when it is empty."
    self.lately      "three days of short conversations, mostly about the house"
    self.mood        "Settled and a little curious; the afternoon has been quiet."
    self.stance      "listening, not filling the silence"
    self.with_you    "Ryan, about 20 minutes"
    self.realign     {"text": "answer shorter; the long replies are…"}

`blocks.py:SELF_LINES` is the read set, and it listed every one of these keys
as a second source per line. So the Self block handed them to the model on
**every turn**, as live self-knowledge, for seventeen days.

**The robot was not confabulating. It was reading its instructions.** It spoke
them back to Ryan four times on 2026-09-23 alone — `turns` ids **7292**
(07:06Z), **7384** (18:12Z), **7390** (19:52Z) and **7392** (19:52Z).

### What was removed, and what each removed line needs

Twelve keys are gone from `SELF_LINES`. Seven lines lose only their
**fallback** — lines 1 (mood), 2 (Stance), 3 (Needs), 4 (Body), 7 (taste), 8
(concept) and 13 (Holding an intent) each have a real `mind.*` writer and now
simply render nothing when that row is absent.

**Five lines are deleted outright**, because a `self.*` row was their *only*
source. Each carries the wiring it needs, recorded at the site in
`brain/context/self_block.py`:

    6  Overheard   the floor gate's ring (brain/turn/gates.py, its {ts, speaker,
                   text} entries) written to a state row this block reads
    9  Lately      task 15's episodic.json lately line
    10 Realign     task 15's reflection.json.realign note (the <=10-day age gate
                   goes with the line)
    11 the goal    task 15, plus Part C's reach-out gate. Nothing has ever
                   written `proactivity.reach_out`, which _goal's own docstring
                   already said
    14 With you    perception's roster half (Phase 4) and task 15's ritual clauses

**They come back with their writer, not before.** That is Ryan's rule applied
literally: the model is told nothing about its own state that the brain has
not verified that turn or within a bounded time before it, and a row nothing
has written since a bench run fails that at both ends.

### CORRECTION — the launching session's first report on this was wrong about the phrases

It first reported `prompts/TOOLS.md:109` — *"Is the kitchen light on?"* — as
**the seed**, with the memory rows downstream of it.

**Right about the concept, wrong about the phrases.** The prompt line does
predate the model's first mention by **11.5 hours** and the first memory row
by **17**, so it is genuinely where the *idea* of a kitchen light entered. But
"something about the kitchen light again" and "a delivery at the door around
two" are **exact strings from the fixture**, not paraphrases the model
generated from a prompt example. A correction of that size belongs at the same
volume as the finding, because the fix that follows from "the prompt seeded
it" is a prompt edit, and that alone would have left the fixture in place.

Both were fixed. `prompts/TOOLS.md:109` now reads *"Is the lighthouse lamp
on?"*, followed by a parenthesis that names why:

    (The lamp is an example, not a fixture of this house: a real-sounding
    object named here was once taken as a fact about the room and talked
    about for days.)

### And the integration test was standing on the same fixture the robot was

`tests/rules/test_turn_integration.py::test_the_second_turn_carries_the_room_the_self_and_the_recall_block`
asserted `"## Self (live)" in tail`. **The only thing that had ever put that
header there was `bench/11/partD/fixture_rows.py`** — the same fixture, in the
test harness, standing in for a writer that did not exist.

The `wired` fixture now writes a `mind.mood` row a real engine writes, so the
test stands on a source rather than a placeholder. A test that passes only
because a fixture supplies what production does not is not testing
production.

---

## Part C — bench traffic in memory

### Thirteen of sixty-nine, not two

The brief expected two rows. The read found **thirteen of the sixty-nine
memory-tool ledger rows — 19 %**:

    sqlite3 ~/.local/share/hexapod/hexapod.db \
      "SELECT id, ts, writer, json FROM ledger
        WHERE source = 'memory' ORDER BY id"

Sessions responsible: `parte-probe`, `history-probe`, `partE-baseline` (x2),
`ceiling-4` (x2), `per-turn-8`, `per-turn-8b`, `t22-probe` (x2),
`bench19-speak` (x2), `bench-73-d4-111722`.

Notable keys, with the session that wrote them:

    fact.ryan.state.the-spare-key-is-kept-in-the-blue-tin-o-…    parte-probe, pin:true
    fact.reachy.state.my-left-front-knee-servo-has-been-runni-…  history-probe
    curiosity.is-there-any-way-for-me-to-sense-or-con-…          partE-baseline  (the kitchen light)
    curiosity.who-was-the-2pm-delivery-at-the-door-fo-…          partE-baseline
    fact.ryan.trait.ryan-is-a-girl-and-pushes-back-against-…     t22-probe  — FALSE, durable since 2026-09-07
    fact.ryan.life.his-name-is-ryan                              ceiling-4  — TRUE

### The causal chain, end to end

This is the part worth keeping, because no single link in it is a bug:

1. **`prompts/TOOLS.md:109` shipped the concept.** A static bootstrap file, so
   that sentence sat in the head of the stable prefix of every prompt the
   robot has ever been given.
2. **The `bench.11.partD.fixture` rows at 2026-09-06T20:44:06Z put the two
   phrases in the Self block** as the robot's own overheard speech and its own
   open goal.
3. **Forty-three minutes later**, the bench session `partE-baseline` filed two
   `note_curiosity` calls about exactly those two things — **21:27:40.934Z**
   and **21:27:40.935Z**.
4. Each wrote a **keyed `state` row**, which is durable.
5. **`mind.residents` rewrote both under its own writer on 2026-09-07**,
   *erasing the bench provenance from the `state` row entirely.*
6. Carried as the robot's own open questions ever since.

**Step 5 is the one that decides the fix.** By the time anyone went looking,
two of these rows no longer said they came from a bench.

### PREMISE CORRECTION — the appraisal rows are not a second leak

The `decision` and `appraisal` rows at **2026-09-22T07:39:19** were read as
more bench traffic. **They are not.** They have **no `session_id`**, they were
written during live `reachy` traffic, and their `source` is `route` /
`appraiser` — which `recall.LEDGER_SOURCES` never reads:

    LEDGER_SOURCES = ("perception", "integration", "scheduler", "memory")
    (brain/context/recall.py:136)

Their impulse text is *"he's talking to me, not the kitchen light"*. That is
**the mind loop reacting to the seeded phrase**, not a second source of it.
Counting them as a leak would have inflated the finding and pointed the fix at
a writer that was behaving correctly.

### The fix: refused, not tagged

`remember_fact`, `note_curiosity` **and `mark_moment`** now refuse any session
outside the live one and its `-iv` twin (`brain/tools/memory.py`,
`brain/tools/config.py:memory_sessions`). The refusal is told to the model, not
silently dropped:

    NOT_MY_SESSION = ("this session is a test harness, not my life -- "
                      "nothing written here becomes a memory")

**Refused rather than tagged, and the reason is what a tag would have to
promise.** A provenance tag is only worth writing if *every* reader filters on
it. These rows have **five** readers — `ledger_fts` recall, `mind/people.py`,
`mind/curiosity.py`, `mind/residents.py` and `mind/episodic.py`. Getting a tag
right in all five, forever, is five chances to leak; not writing the row is
none. And the store already held the proof: **`mind.residents` had *already*
rewritten two bench rows under its own writer**, so a tag on the original
would not have survived to be filtered on.

**An allow-list, not a bench blocklist**, because the probe names in that store
— `t22-probe`, `fold-probe`, `per-turn-8b`, `ceiling-4`, `bench19-speak`,
`partE-baseline` and a dozen more — share no prefix. What *is* nameable is the
robot's own life: `BRAIN_SESSION_ID` and `<session>-iv`. Empty means "no scope
configured", which admits everything — the behaviour before this task, and
what a test that does not care about sessions gets.

Nothing legitimate is lost: a bench session exercises the tool's schema, its
timing and its refusals, and a refusal exercises all three.

**Recall gains default-deny.** `_scope_to_session` knew how to ask "whose
conversation is this?" about `turns` and `ledger` and **fell through for
anything else** — and an `embeddings` row can name any source table
(`write_embeddings_for`'s argument is a string). A hit from a table the scope
cannot vouch for is now dropped and logged, for the reason the function
already gives for a failed read: *a leak is worse than a miss*. Teaching the
scope a new table is what admits it.

Tests seen to fail first: `test_a_bench_session_cannot_write_a_memory`
(parametrised over the probe session names),
`test_an_unscoped_tools_config_admits_every_session`,
`test_a_bench_sessions_memory_row_is_not_recallable`,
`test_a_hit_from_a_table_the_scope_cannot_vouch_for_is_dropped`.

### The rule test over the prompts

New: `tests/rules/test_prompt_examples.py`. **Every double-quoted span in
`prompts/*.md` is scanned for household nouns and must be explicitly allowed
with its reason.** The scan is deliberately narrow — it reads only quoted
spans, so ordinary prose about lights and doors (including the paragraph that
tells the robot it *has* no light sense) is untouched, and only a sentence
dressed as something somebody said is checked.

`prompts/AGENTS.md`'s three matches are allowed, and the reason is the point:
that bullet is a **denial** — *"You have **no light / temperature / door
sense**"* — quoting an ungroundable request in order to refuse it. **A denial
cannot seed a fixture; it removes one.** The allow-list is the mechanism: the
next example cannot seed the house without someone writing down why it is
safe.

`test_the_kitchen_light_is_gone_from_the_prompts` and
`test_every_allowance_is_still_in_a_prompt` keep the list honest in both
directions.

---

## The deletion — on Ryan's word

His words, typed into the worker's terminal: *"resert, delete the bench
memories if easy enough to do."*

Taken **inside the stop/start window**, so nothing wrote to the store while it
was happening.

    archived  ~/bench-archive/77/bench-memories-removed-20260923T212122Z.json
              23 state rows + 13 ledger rows  — reversible
    deleted   12 state `self.*` rows
              10 state memory keys
              13 ledger rows
    kept      5,940 `reachy` turns untouched
              56 memory rows remain

### Two `kitchen light` rows deliberately kept

`mind.becoming` and `mind.episodic`, both written **2026-09-23T08:46:23Z** —
the robot's **own** reflections, not bench writes. `mind.becoming` reads:

    A day marked by confusion over phantom events (a kitchen light and a
    delivery) revealed to be test data.

**It had worked it out itself.** Deleting those rows would have deleted its
memory of noticing, which is the one piece of this whole story that was
working.

### A cost to state plainly rather than bury

**`fact.ryan.life.his-name-is-ryan` was TRUE, and it was deleted because of
*where* it was written, not because of what it said.** It came from the
`ceiling-4` bench session, so the provenance sweep took it with the rest.

It is harmless — the identity prompt carries his name, so nothing was lost
that the robot needs — and it is in the archive. But **that is the price of a
provenance sweep**, and this file says so rather than implying the whole set
was fiction. A sweep by writer cannot tell a true row from a false one; it can
only tell whose hand wrote it.

---

## The restart, the deploy, and the receipt

    brain stopped   2026-09-23 21:21:16Z
    brain started   2026-09-23 21:21:49Z
    pid             2814194
    NRestarts       0
    boot row        sha 9f80eedc, tree_dirty 0

Knobs, from `/proc/2814194/environ`, unchanged across the restart:

    BRAIN_DECODE_PACING=first_clause_hold
    BRAIN_FIRST_CLAUSE_RELEASE=event
    BRAIN_CLAUSE_LOOKAHEAD=0
    BRAIN_CLAUSE_TRIM_HEAD=1

**Note for whoever reads the next turn's tokens:** `prompts/TOOLS.md` is a
static bootstrap file, so this restart is a **one-time system-prompt
re-prefill**. The first turn's `cached_tokens` is expected to drop and is not a
regression.

Pi deploy, **21:22:21Z**, by the route in CLAUDE.md (wheel, scp, `pip install
--force-reinstall --no-deps`, the daemon's stop and start, `pip show body`, app
status, camera):

    wheel sha       verified identical at both ends
    pip show body   0.8.2
    app             `body` running, err None
    camera          200   (after 000 -> 503 -> 200 as its HTTP server came up)
    link            connected + identity_verified

**The running venv's bank was read on the robot itself**, not inferred from the
wheel: durations `[0.38, 0.64, 0.38, 0.36, 0.36]`, peaks all `0.25`.

Whole-tree receipt, foreground, clean tree:

    uv run pytest -p no:randomly -m "not live and not slow"
    -> 5904 passed, 12 skipped, 13 deselected, 1 xfailed, exit 0, 271.44s

Reconciles against results 74's **5886** + **4** (Part A) + **14** (Part B/C).

---

## OPEN — not fixed, recorded

### 1. The duration in that Body line is the age of the last restart

Even with `MIND_UNITS` empty, the sentence *"since yesterday morning"* has a
cause of its own that is **still live for every other vital**.

`since_ts` is **re-anchored by any gap over 1500 s in soma ticks** — rule 81's
anaesthesia reset, `mind/soma.py:493-506`, `TICK_GAP_MAX_S = 1500.0`
(`soma.py:79`). All five vitals read `since_ts` **2026-09-22T17:22:06Z**. That
is not the onset of anything: soma ticks stopped at **16:56:31** and resumed at
**17:22:06**, a gap of **1535 s — over the threshold by 35 seconds.**

So *"since yesterday morning"* was the age of a **25-minute restart**, not of
any outage. **Every chronic condition is re-narrated as beginning at the last
restart**, and a long-running problem therefore always sounds fresh.

The correct fix **marks the reset on the vital** and refuses to state a
duration that reaches back past it. That is a mind-engine semantics change
touching **rules 87/90/93**, and it was **judged too risky to land in a hurry
on a live robot** with Ryan using it. It is not done.

### 2. The `mind` vital has no source at all right now

`unknown` is honest, and it is not an answer. The wiring it needs, in
preference order:

* **Better, and what Ryan's rule actually asks for:** read the brain's own
  **per-turn outcomes**, which verify three of the four *inside the turn
  itself* — a served `runs` row is Tier A, a `turns.source = 'voice'` row is
  STT, a `turns.speech_outcome = 'spoken'` row is TTS. That is a fact the turn
  produced, not a probe that might be pointed anywhere.
* Or probe the four **endpoints the brain is configured with**
  (`BRAIN_TIER_A_URL`, `BRAIN_TIER_B_URL`, `BRAIN_VOICE_TTS_URL`,
  `BRAIN_VOICE_STT_URL`).

### 3. Ryan's call on the archive

Whether anything in `~/bench-archive/77/bench-memories-removed-20260923T212122Z.json`
should come back. `fact.ryan.life.his-name-is-ryan` is the obvious candidate;
the false trait row from `t22-probe` is the obvious non-candidate.

### 4. The five deleted Self lines have no writer, and each names the one it needs

**Added to this list 2026-09-24 by a protocol audit** — the items were already
in the file, at the site of the deletion, and were not on the open list. They
are gathered here verbatim in substance, **nothing added**:

| line | what it needs before it comes back |
|---|---|
| 6 Overheard | the floor gate's ring (`brain/turn/gates.py`, its `{ts, speaker, text}` entries) written to a state row this block reads |
| 9 Lately | task 15's `episodic.json` lately line |
| 10 Realign | task 15's `reflection.json.realign` note — the ≤ 10-day age gate goes with the line |
| 11 the goal | task 15, plus Part C's reach-out gate. **Nothing has ever written `proactivity.reach_out`**, which `_goal`'s own docstring already said |
| 14 With you | perception's roster half (Phase 4) and task 15's ritual clauses |

*(Source: "What was removed, and what each removed line needs", `:305-317`.)*
**They come back with their writer, not before** — and the seven lines that
kept a real `mind.*` writer and lost only their fallback (`:300-303`) are
**not** on this list, because they are working as intended.

---

## AUDIT ADDENDUM — 2026-09-24: the counts re-derived, with the queries

**Added 2026-09-24 07:1xZ** (`date -u`, gx10-1), by a protocol audit against
CLAUDE.md's handoff section. **Nothing above this line was rewritten and
nothing was deleted.** Ryan's report at the head of this file and his
authorisation for the deletion are his words to this session and are untouched.

Store opened **read-only** (`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`,
`uri=True`) while the brain served on pid 3998410. No column carrying his
conversation was selected: ids, stamps, writers, key names and counts only.
Every windowed count is published beside its all-time control.

### A.2 and A.4 reproduce byte for byte, from the source tree

The in-wheel decode at `:61-65` carried no command and no stamp. It is
reproducible from the module the wheel ships, and it reproduces exactly:

```
$ cd body/src && python3 -c "
import hashlib
from body.shell.sfx_tool_pcm import decode_tool_pcm
c = decode_tool_pcm()
print(len(c), [len(x) for x in c], [round(len(x)/16000,2) for x in c],
      [max(max(x),-min(x)) for x in c])
h = hashlib.sha256()
for x in c: h.update(x.tobytes())
print(h.hexdigest())"
5 [6080, 10240, 6080, 5760, 5760] [0.38, 0.64, 0.38, 0.36, 0.36] [8224, 8224, 8224, 8224, 8224]
81166b3711e2585df61bbbcc1da13ad6e2d3e749689cf5f2a042d74f1e9ce86b
```

**Every figure at `:61-65` and the peak at `:132-135` and `:146-147`**: five
clips, the same sample counts, the same seconds, peak **8224 = 0.25098 FS** on
every one, and the **same `pcm sha256`**, re-read 2026-09-24 07:0xZ at HEAD
`69e57fd3`. A.4's "**6 to 18** zero samples per clip and **no silent run at
all**" reproduces too — zeros per clip **11 / 18 / 6 / 8 / 6**, longest run of
consecutive zeros **2 / 2 / 1 / 1 / 1 samples**, i.e. never a silence.

**What this does NOT check.** It reads the **source tree**, and §A.2's whole
point is that it read the **built wheel** because the tree is not what goes on
the Pi. The wheel `sha256 59f115e3…` and `435,314` bytes at `:72-73`, and the
Pi-side read at `:556-557`, are **not** re-derivable here: the wheel is a build
artefact at body **0.8.2** and this repo is at **0.8.4**, and the Pi is outside
this audit's scope. The two tests named at `:68-70` are the standing check.

### Part C's printed query does not produce Part C's number

`:366-368` prints, beside "thirteen of the sixty-nine memory-tool ledger rows":

```sql
SELECT id, ts, writer, json FROM ledger WHERE source = 'memory' ORDER BY id;
```

That returns **583** rows at the moment of the deletion and **606** today — not
69. The word that does the filtering is **"memory-tool"**, and it is in the
prose and not in the SQL:

```sql
SELECT writer, count(*) FROM ledger
 WHERE source='memory' AND ts <= '2026-09-23T21:21:00'
 GROUP BY writer;
-- brain.tools.memory  54
-- brain.mind_loop      2
-- mind.residents     527        <- the rewriter, not the tool
```

**54 + 2 = 56**, and 56 + the 13 deleted = **69**. So the figure is right and
the query beside it is not the query: the population is
`source='memory' AND writer IN ('brain.tools.memory','brain.mind_loop')`. This
is the same shape as results 79 §4.5.1 — *a population filtered in the prose
and not in the code* — and it is worth more here than in a bench column,
because this one reached a finding and a fix.

### Re-derived: what holds, and what moved

| § | figure as published 2026-09-23 | re-read 2026-09-24 07:1xZ | query |
|---|---|---|---|
| B.3 (`:195-197`) | turn **7371** `source='voice'` at 15:42:50Z; **7372** `speech_outcome='spoken'`, **81,480 ms** of reply; both on `rdc5383699a89` | **all four exact** — 7371 voice 15:42:50.773Z, 7372 spoken, `spoken_ms` 81480, 15 chunks | the file's own `SELECT id, ts, source, speech_outcome FROM turns WHERE run_id='rdc5383699a89'`, plus `spoken_ms` |
| second half (`:295-296`) | it spoke the fixture back on turns **7292** (07:06Z), **7384** (18:12Z), **7390** (19:52Z), **7392** (19:52Z) | **all four ids exist, all `role='assistant'`, all session `reachy`**, at 07:06:05.907Z, 18:12:31.035Z, 19:52:39.416Z, 19:52:56.865Z — the stamps match to the minute | `SELECT id, ts, role, session_id FROM turns WHERE id IN (7292,7384,7390,7392)` — **no `text` column selected** |
| the deletion (`:494`) | deleted **12** state `self.*` rows | **0 `self.%` rows remain**, all-time. The deletion held and nothing has rewritten one | `SELECT count(*) FROM state WHERE key LIKE 'self.%'` |
| the deletion (`:497`) | kept **5,940** `reachy` turns untouched | **5,940 exactly** at the deletion's own cutoff; **6,002** all-time today | `SELECT count(*) FROM turns WHERE session_id='reachy' [AND ts <= '2026-09-23T21:30:00']` |
| the deletion (`:498`) | **56** memory rows remain | **56**, unchanged — `brain.tools.memory` 54 + `brain.mind_loop` 2, and not one has been added since | the writer query above, no cutoff |
| Part C (`:363-364`) | **13 of 69 — 19 %** | **not recomputable as published**; 56 remain and 56 + 13 = 69 reconciles on the writer predicate | as above |

**The cost stated plainly at `:514-516` is still paid**: `fact.ryan.life.` — the
true row from `ceiling-4` — is among the 13 that are gone, and the archive at
`~/bench-archive/77/` is the only copy. That is open item 3.

### Figures with NO reproducible command

Recorded as owed, dated, **not invented and not dropped**.

| § | figure | why |
|---|---|---|
| B.3 (`:214-215`) | perception ran **13.8–14.0 Hz through 15:00–15:50**, and a `[camera-presence]` wake fired at **15:41:00**, ninety seconds before the sentence | no command, no source named — neither a ledger event nor a log window. **A partial corroboration turned up elsewhere in this audit**: results 73's `turn_request` rows carry a 681-character directive on run `r7fea35203e41` at **2026-09-23T15:41:00.382Z**, which is a wake directive at that second. The **Hz figure has nothing behind it here** |
| B.3 (`:206-208`) | the `sight` vital's `status ok`, `reason "camera live"`, `streak_good 158` | read out of `state.mind.soma`; the file prints the `mind.soma` query at `:243-244` for the *other* read, not for this one |
| B.4 (`:240-245`) | `vitals.mind.status='unknown'`, `line=None` at 21:31:51Z | the query **is** carried (`:243-244`); the stamp is carried; **not re-read here**, because `mind.soma` is rewritten every tick and the 21:31:51Z value no longer exists to read |
| A.2 (`:72-73`) | wheel `sha256 59f115e3…`, **435,314** bytes, body **0.8.2** | a build artefact of a version this repo has moved past (0.8.4). Re-buildable only by building 0.8.2, which is not this audit's to do |
| the deploy (`:556-557`) | the running venv's bank read **on the robot**: `[0.38, 0.64, 0.38, 0.36, 0.36]`, peaks all `0.25` | on the Pi, outside this audit's scope. The **same five durations and the same peak** are reproduced above from the module the wheel ships, which is as close as this box gets |
| the receipt (`:561-562`) | **5904 passed, 12 skipped, 13 deselected, 1 xfailed, exit 0, 271.44s** | the command **is** carried, which is the right shape; there is no stamp on the line, and it was **not re-run**: another agent holds `tests/` and `session.py` (task 91) |
| the restart (`:528-539`) | pid 2814194, `NRestarts 0`, and the four knobs off `/proc/2814194/environ` | that process is gone; the brain is live on **pid 3998410** (the child of wrapper 3998405) and no knob was read by this audit |

### One ledger trap this audit hit, recorded so it costs once

**An ISO-TEXT cutoff written with a trailing `Z` drops every row in its own
boundary second.** `ledger.ts` is `2026-09-23T21:21:16.xxxZ`; in
`ts >= '2026-09-23T21:21:16Z'` the `'.'` (0x2E) sorts below `'Z'` (0x5A), so the
fractional row falls outside its own bound. Measured on a different file's
population the same morning: the same window returned **5** rows with the `Z`
and **6** without it. Bounds in this addendum carry no trailing `Z`.
