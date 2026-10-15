# Task 184: the owed reads of the audit

Box gx10-1, read-only: no window, no restart, nothing written to the live tree.
Brief `docs/tasks/184-the-owed-reads.md` (the planning session, 2026-10-15).
Serves `docs/architecture/personality.md` sections 3.8, 7, 8 and 11. All reads
taken 2026-10-15T01:44Z–02:10Z against `84c24fe9`; every citation re-read at
the moment of citing.

## 0. The six, and the two that are NOT in this task

| row | was | now |
|---|---|---|
| 3.8 motive gains | READ OWED | **NOT BUILT** |
| 7.1 identity files are Ryan's | READ OWED | **LIVE** |
| 7.2 private-session exclusion | READ OWED | **LIVE** |
| 7.4 the soul floor | READ OWED | **NOT BUILT** |
| 8 the echo cut | READ OWED | **LIVE** |
| 11 the six-domain map | READ OWED | **LIVE** |

The audit carries **eight** owed rows, not six. The two outside this task are
3.6's cold trunk and row 8's `refused_read_only`, both created on 2026-10-14
publishing 177, and both owed on a BID — the robot has not bid since the
restart, so neither can be read with nobody present. They are not work 184
skipped.

## 1. Row 3.8, motive gains from the nightly pass — NOT BUILT

**No writer, and no reader either.** Established from source by following
calls; the store is corroboration and could not carry this on its own.

- The nightly faculties are a closed registry: **19 names**
  (`mind/faculties.py:76` `ORDER`, `:47-69` `ENGINE_MODULES`), none a gains
  step. The two neighbours `personality.md:388` lists beside "motive gains" —
  `concepts` and `receptivity` — are both present, so the document describes a
  sequence built either side of an absent step.
- The design names `becoming` as the writer
  (`docs/architecture/social-autonomy-design.md:532`). `becoming.py` writes
  four state keys and none is a gains key: `:82`, `:1166`, `:1279`, `:1497`.
- The reader does not exist either. `mind/drives.py:283` writes nothing and
  contains the substring `gain` **zero times**; the design's actual named
  reader is `candidates.py` (`social-autonomy-plan.md:505`), where
  `candidates.py:196-207`'s `value` is each producer's own.
- **The word `motive` occurs 0 times in any `.py` in the repository** and 18
  times in prose.

**The brief asked us to assert the writer's key and the reader's key are the
same string. That assertion is vacuous and the vacancy is the finding** —
there is no key on either side to compare. Reporting "the keys agree" would
have read as a working mechanism.

Not to be confused with the gains that DO exist: `mind/gate.py:203` `Gains`,
`need_gain`/`mood_gain`/`taste_gain`, composed at `mind/route.py:239-252`.
Those are section 3's affect-as-gain, a different quantity, computed per
decision and never persisted by the night.

No knob question arises: BUILT-OFF presupposes a writer, and naming a knob
would have been an invention.

## 2. Row 7.1, whether the identity files are Ryan's — LIVE

**Who writes them: a hand, and nothing at runtime.** `load_bootstrap` has one
non-test call site (`brain/context/assembly.py:763`, inside
`ContextAssembler.__init__`), itself constructed once at `brain/app.py:2123` —
so the files are read **once at boot**, with no hot reload and no second
reader.

"No runtime writer" is established with a denominator rather than a grep: the
class of filesystem-write primitives (`write_text`, `open(...,'w'/'a'/'x')`,
`os.replace`, `shutil.copy*`) across all four `src` trees and `tools/` is
**26 sites** — `brain/src` 6, `mind/src` **0**, `perception/src` 13,
`body/src` 0, `tools` 1 — and **none can reach `prompts/`**. `mind/src` has no
write primitive of any kind, so the nightly pass cannot write a file at all; it
writes the store. Corroborated where it would have gone: `mind/reflect.py:14-18`
declines to write `SOUL.md` by construction.

| file | bytes | lines | sha256[:16] | writer |
|---|---|---|---|---|
| `prompts/AGENTS.md` | 25750 | 184 | `d970c787c1358aef` | a hand |
| `prompts/SOUL.md` | 3484 | 27 | `ac4e9f909bbbd180` | a hand |
| `prompts/TOOLS.md` | 15836 | 200 | `1d3e5d0255c0e2ab` | a hand |
| `prompts/IDENTITY.md` | 553 | 14 | `5d6b35fcfeae2b9d` | a hand |
| `prompts/USER.md` | 866 | 19 | `057544f5413fd289` | a hand |

**Are they his words? Yes — three of them, by PROVENANCE and not by
rendering.** The tier template does not interpolate his turns:
`bootstrap.py:72-74` joins each file's own bytes under a `## NAME.md` header,
with no store read. So RYAN-DECISIONS 73 A.2's "a tier that renders his turns
is his" is not what makes these his. What makes them his is
`prompts/PROVENANCE.md:52-80`: `SOUL.md`, `IDENTITY.md` and `USER.md` are a
byte-for-byte copy of his own workspace files, and **PROVENANCE's recorded LF
shas reproduce exactly today** — `ac4e9f90…` / `5d6b35fc…` / `057544f5…` at
3,484 / 553 / 866 B, identical to the table above. `AGENTS.md` and `TOOLS.md`
are ours. No file carries the `<!-- PLACEHOLDER:` marker
(`becoming.py:245-246`), counted over whole files rather than the detector's
first 400 chars.

One qualification the record itself supplies (`PROVENANCE.md:61-64`): part of
`SOUL.md`'s authored half was rewritten weekly by the OLD robot's `reflect.py`,
so it is his file without every line being his typing. Which lines are which is
a byte-level question deliberately not opened.

## 3. Row 7.2, the private-session exclusion — LIVE

**And the row's wording is wrong about the mechanism.** `reachy-iv` is not
excluded by name, not by a hidden/private flag, and not by an allowlist:
`grep -c 'reachy-iv' brain/context/recall.py` is **0**. It is excluded by
SCOPE — every hit is dropped unless it belongs to the turn's own session.

- `recall.py:316-320` applies the rule **once over the merged set** of all
  three legs, not inside each leg.
- `_scope_to_session` (`recall.py:514`): turns at `:533-534` keep a hit only if
  its row carries this session; ledger at `:541-542` keeps a row carrying no
  session or this one; `:555-566` default-deny for any other source table.
- The legs carry no session predicate at all (`_turns_fts_leg` at `:495`,
  corpus-wide), which is what makes the scope load-bearing.
- Reached on every turn: `brain/turn/engine.py:2467` → `_prepare_recall`
  (`:4613`) passes `session_id=run.session_id` at **`:4654`**, whose comment at
  `:4646-4653` records defect D-E4, the 2026-09-06 cross-session leak this
  fixed. Wired at `app.py:2361`; `BRAIN_RECALL` is ABSENT from the child's
  environ, so `app.py:1477`'s default `True` is in force.

**The count, with a denominator proved capable of being non-zero.**
`reachy-iv` holds **258** `turns` rows (129 user, 129 assistant), all in
`turns_fts`. Unscoped, the production leg SQL really does surface them — a
`"the"` probe at limit 1000 returned 21 `reachy-iv` rows. Scoped, on a `reachy`
turn: **0 of 21** kept, and 0 of 258 whole-session. Ledger half: **0 of 5**.
Recall is not idle — 4,417 `recall` rows, newest 2026-10-15T01:21:48Z.

**Two qualifications the row must carry.** The exclusion is *symmetric and
generic*: the 129 recall calls made ON `reachy-iv` are scoped to `reachy-iv`,
so his rows are excluded from the inner voice's recall by the same line, and
`reachy-iv` is excluded exactly as 33 other sessions are. Nothing is "hidden".
And `recall.py:319` is `if session_id is not None` — **any caller passing
`None` removes the exclusion wholesale**, which the docstring at `:267-269`
states ("leaves the store corpus-wide").

## 4. Row 7.4, the identity file's byte-guarded floor — NOT BUILT

**"Byte-guarded" is a misnomer.** There is no byte count, no size threshold and
no numeric floor constant anywhere. `reflect.py:109` `floor_would_change`
compares the CHARACTERS between two HTML-comment markers:
`:117-120` is `old, new = between(before, FLOOR_MARKERS), between(after, …)`,
`None` on either side returns `True`, else `old != new`. The module docstring
says "bytes" and returns a `str` slice; the document inherited the word.
Anyone sent looking for a minimum file size finds nothing.

**The guard is written and tested and has zero production callers.** Five tests
pass, both branches driven:
`tests/rules/test_mind_weekly.py` — `collected 16 items / 11 deselected / 5
selected`, `5 passed`. One of them is
`test_this_port_has_no_path_from_a_model_to_soul_md`, asserting
`not hasattr(reflect, "apply_to_soul")` — **a test whose subject is the absence
of the writer.** That is deliberate and documented (`reflect.py:14-18`), not an
oversight. Production call sites of `floor_would_change` or
`authored_would_change`: **0**; the only references outside the two `def`s are
six lines inside that test file.

### 4.1 AND THE MARKERS ARE NOT IN THE FILE, WHICH INVERTS THE READING

Two independent agents read the same `prompts/SOUL.md` (`sha256 ac4e9f90…`,
3,484 B) and reported opposite things: one that all four markers were present
exactly once each, one that none were. **Zero is correct**, counted literally:

    <!-- floor:start -->  0      <!-- authored:start -->  0
    <!-- floor:end -->    0      <!-- authored:end -->    0

Driven through the guard's own functions against the real file:

    between(SOUL, FLOOR_MARKERS)      is None : True
    floor_would_change(SOUL, SOUL)            : True     <- an IDENTICAL file
    authored_would_change(SOUL, SOUL)         : True

The guard is fail-closed, and with no marker pair in the file it returns `True`
for a no-op. **A `SOUL.md` writer added tomorrow would refuse EVERY write**, not
locate the floor — which is the opposite of what the first report concluded.
The wrong report was the reassuring one, and the only reason it was checked is
that two readings of the same bytes disagreed. Agreement between them would
have published the comfortable answer.

## 5. Row 8, the echo cut — LIVE

**The brief described a different firewall from the one the row names.**
`personality.md:422` is: *"No reader of the scene re-reads the robot's own
previous caption as evidence of the room"* — the scene and the caption. "The
robot's own voiced words not folded back as his" is a different §8 bullet,
under the other row 8. Both were settled; this row carries the document's.

The class of scene-caption readers was enumerated and each read:

1. `brain/context/blocks.py:395` `_gist_line`, `:429-434`: a caption older than
   `GIST_MAX_AGE_S = 180.0` (`blocks.py:131`) is withheld outright. Only the
   current caption renders, with its age printed; no previous caption is
   carried forward.
2. `brain/social/l4.py:267` `scene_brief` — "NO TRANSCRIPT, EVER, AND BY
   CONSTRUCTION RATHER THAN BY OMISSION". The payload is counts and closed
   enums (`:296-306`); no caption text reaches it. `:307-310` excludes
   `interruptible` deliberately: *"Feeding one model's unstable output to
   another as fact is how a number nobody can reproduce acquires authority"* —
   the echo cut, written at the site.
3. `perception/gist.py:1037` `describe_messages` is stateless: system prompt
   plus the image. The captioner cannot read its own last caption.
4. `mind/preoccupation.py:435`'s anti-echo gate, `MIN_BEATS = 2` (`:86`).

**The other bullet, measured.** The robot's own `role='user'` rows never reach
the mind's heard window: `brain/mind_loop/residents.py:187` keys on
`turns.source`, and `:186` advances the cursor before the test so a rejected
row is never reconsidered. Inside the row's own 3,600 s retention the robot
wrote **3** `role='user'` rows of its own (`source='social'`), the cursor sits
at `MAX(id)` so all three were presented to the filter, and the downstream
state holds **0 items** — **0 of 3**, rows shown present pre-filter and absent
downstream. All-time, 584 `role='user'` rows are not his and all are dropped.

### 5.1 A blind control, reported as ABSENT

`preoccupation.py:447`'s reflective clause was **evaluated 1,156 times and
refused 0**. That is not the firewall working: refusing needs two distinct
cited beats all reflective, and only **2** reflective moments exist in the
whole store (245 moments, both reflective ones `loom`, 2026-09-07). The state
that would change the number is the inner life running and writing
`inner_life*`-sourced moments in volume. **ABSENT, not zero.**

### 5.2 A LIVE GAP: the writers and the readers do not share a vocabulary

`brain/mind_loop/loop.py:1564-1578` (`apply_self_effects`, Task 14's proposer
path) writes moment sources `inner_voice`, `reflection`, `reflect`, `remember`
and `goal`. `REFLECTIVE_SOURCES` contains **only `reflection`** of those five,
and `mood.py:683` splits on `":"`, so no prefix-stripping rescues them. Four of
five of the robot's own thoughts are therefore not flagged `reflective`. One
such row is already in the store (`source='reflect'`, 1 row).

**CORRECTED 2026-10-15T02:1xZ, by gx10-2, before this went further.** The
sentence first published here said those moments "move the day's felt valence
as though Ryan had said them". **They cannot, and the error is that one set
governs two different vocabularies:**

| vocabulary | consumer | what it decides |
|---|---|---|
| MOMENT sources | `residents.Moment.reflective` (`:124`), read at `preoccupation.py:447` | whether a moment is lived ground a faculty may cite |
| NUDGE sources | `mood.nudge` (`mood.py:653-688`) | whether a nudge touches `day_felt` |

`day_felt` is written at **`mood.py:687` and nowhere else**, inside `nudge`,
and `mood.py:683`'s firewall is inside that same function — so it filters NUDGE
sources, not moment sources. **No path turns a moment into a nudge:** all three
`mark_moment`/`admit_moment` implementations (`route_effects.py:330-348`,
`residents.py:261-297`, `tools/memory.py:418-441`) mention neither `nudge` nor
`mood` nor `day_felt`. And every live `nudge` caller passes `"music"`
(`mood.py:922`), `"object"` (`:960`), `"tick"` (`:1177`) or `RESIDUE_SOURCE`
`"replay"` (`replay.py:296`) — **not one passes `inner_voice`, `reflect`,
`remember` or `goal`.** Those four cannot reach the valence firewall in either
direction. `raise_episode` (`mood.py:704-725`) consults neither
`REFLECTIVE_SOURCES` nor `day_felt`, so `apply_emotion`'s `source="inner_voice"`
default (`route_effects.py:304`) is an EPISODE source and is not this.

**The real harm is smaller and it is still worth closing:** unflagged, those
moments enter the LIVED GROUND, and `preoccupation.py:447` requires at least
one non-reflective beat. Planning has ruled the four names into the owner's
set in 183.

**One consequence of the widening that deserves saying out loud**
(`preoccupation.py:83`): `SLICE = (("lived", 7), ("felt", 4),
("inner_voice", 3), ("soma", 2))` — a faculty that DELIBERATELY samples three
`inner_voice` moments as an ingredient. It selects by source name, so the slice
still fills; what changes is that those three stop counting as non-reflective
beats at `:447`, where `lived`'s 7 carries the guard.

**And this is the second time today I was right that a gap existed and wrong
about its mechanism** — the first was 170 §12.7's "no row at all". The
conclusion is the part I act on; **the mechanism is the part another reader
builds on**, and only one of those two was load-bearing for anyone but me.

**Bounded: it has no live caller today.** `apply_self_effects`' only production
call site is `loop.py:778`, inside `run_propose()` (`:728-804`), bound at
`:1334` as `PROPOSE_JOB`'s handler — and with `BRAIN_SOCIAL_MOMENT=1`, read
from the running child's own environ, `mind_propose` is **superseded**. The
live registry confirms the outcome rather than the input: 20 registered jobs,
`superseded: ['mind_appraise', 'mind_propose', 'mind_route']`. (`mind_deliver`
IS registered — it was reported orphaned alongside, and is not — but its
handler is not the caller, so the bound holds.) The one stored row is what a
retired writer leaves behind.

**181 is clean and this is not its defect.** `inner_life.py:91` composes
`MOMENT_SOURCES = (SOURCE, f"{SOURCE}_reflect", f"{SOURCE}_remember",
f"{SOURCE}_goal")` and writes exactly those (`:511`, `:516`, `:519`, `:554`);
all four are in the set. The gap goes live the moment anyone re-arms the
proposer or calls `apply_self_effects` from something new.

## 6. Row 11, the six-domain map as navigation — LIVE

Six of six, by name, in the document's order, and carried twice.

`console/index.html:2412` `const DOMAINS`, entries at `:2413 world`,
`:2461 perceive`, `:2532 feel`, `:2554 think`, `:2789 act`, `:2882 remember`;
`:3334-3336` registers each as a `mode:"home"` route, rendered by `navFor()`
(`:854-868`). The organism map carries the same six as `NODES`
(`:1783-1790`), and `FLOWS` (`:1600-1615`) names them as hops.

| route | label | sections |
|---|---|---|
| `#/world` | World | Room, Objects, People |
| `#/perceive` | Perceive | Camera, Describes, Hearing, Faults |
| `#/feel` | Feel | Mood now, Valence, Arousal, Drives, Rest, Opinions |
| `#/think` | Think | Decisions, What it was told, Domains, Rhythm, Curiosities, Reverie, Rhythm row, Preoccupation, Intentions |
| `#/act` | Act | Conversation, Speech today, Runs, First sound, Mute, Body pose, TTFT, Total run time, Where the time went |
| `#/remember` | Remember | Becoming, Episodes, People |

Live, not merely committed: `brain/console/__init__.py:167-176` mounts
`StaticFiles` from disk per request, so no restart gates it; the running
brain's own log line reads `console: serving /console/ from
/home/ryan/Repos/Hexapod/console`; and the worktree blob equals HEAD's.

**A trap recorded for the next reader:** `brain/console/domain_views.py:27-84`
defines `MIND_DOMAINS` with exactly six entries — preoccupation, curiosity,
opinions, intentions, reverie, belief. Six names, the WRONG six: it is the
mind-state whitelist behind `#/think/<domain>`. A grep for "six domains" lands
there first.

## 7. What these reads could not establish

- **The live `BRAIN_PROMPTS_ROOT` value.** PRESENT in the child's environ, so
  the code default is not in force and the resolved path is not published by
  any log line or `/health` key. The files in §2 are the repo's; that they are
  the ones loaded is circumstantial (the unit's `WorkingDirectory` and a
  relative default), not proved from the process.
- **The vector leg of recall was not exercised** — `embeddings` is a `vec0`
  virtual table and plain `sqlite3` cannot open it. The scope runs after the
  merge, so it covers that leg by construction, but unmeasured.
- **No positive control for `mine_utterances`.** The 0-of-3 shows the filter
  dropping; no window was available in which his `voice` rows were KEPT, and no
  test drives a `social`-source row through it. The filter at
  `residents.py:187` is a check that has never been seen to fail.
- **PROVENANCE's CRLF source hashes cannot be re-derived here** — RRRobot's
  clone does not contain commit `3d074cd`. The LF shas, which are the half that
  was checkable, reproduce.

## 8. Three prose corrections this task creates, for the planning session

These are prose, not audit rows, and are not changed here.

1. `personality.md:388` lists "motive gains" inside an integration order whose
   step does not exist (§1).
2. §7.4's "The identity file is self-authored weekly under a human-owned floor"
   has no self-authoring half, and "byte-guarded" names a threshold that does
   not exist (§4).
3. §7.1 says "the three context tiers have identity files"; only the stable
   identity tier loads from disk. The other two render from `state` rows per
   turn (`blocks.render_room`, `blocks.render_self`). §7.1's self tier also
   names "the focus goal, the open question, the relationship line", all three
   of which were removed or never built (`context/self_block.py:30-32`,
   `:40-60`; `SELF_LINES` at `blocks.py:889-905`).

## 9. A near miss worth keeping

Checking PROVENANCE's hashes, one read used `git cat-file blob` on an object
**absent** from the clone and got `e3b0c44298fc…` three times — the sha256 of
nothing — which reads exactly like "the hashes do not match". It was one
sentence from being filed as a provenance failure. `git cat-file -t` says the
object is absent. **Absent and mismatched are different answers, and
`e3b0c442` is the signature of the first.**
