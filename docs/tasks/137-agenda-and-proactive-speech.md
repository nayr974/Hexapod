# Task 137: E1 the agenda and its writers, E2 the proactive submitter and the history label (code and tests on gx10-2; landed by gx10-1)

**Box:** gx10-2 builds; gx10-1 lands. **Written:** 2026-10-02T23:4xZ by the
planning session. **Results:** `docs/results/137-agenda-and-speech.md`; raw
under `bench/137/`. **Packages:** plan E1 and E2
(`docs/architecture/social-autonomy-plan.md`), design 3.5, 3.8, 3.9. E3 (L4
words with caps) is a later brief, after E2 lands and a Tier B bench of the
caps.

## Build to the plan's text, with these fixed points

- **E1** (`mind/src/mind/agenda.py`: schema, TTLs, best-moment matching, the
  same-day decline rule; `rituals.py`, `intentions.py`, `becoming.py`,
  `loom.py`, `reverie.py` gain `agenda_items()`; the proposal spool's rows
  migrate with a migration whose dry run removes the bookkeeping row too).
  Tests: each writer's items built by calling it; expiry under `test-clock`
  (no literal stamp a TTL reads); "once per day per person" with the zone
  named (`America/Vancouver`, the scheduler's) and the day from the row's own
  stamp; a raised item not re-raised the same day. Depends on D1 (on origin).
- **E2** (`brain/src/brain/social/submit.py`; `brain/turn/engine.py:4542-4553`,
  the user row for `trigger == "proactive"` carrying the fixed marker and
  `source="social"`; `brain/context/history.py:1293-1297`, rows with `source
  == "social"` rendered as the ROBOT'S OWN prompt, never as the user's;
  `deliver.py:537-543`, the inner voice's grounding block, the same;
  `mind_loop/loop.py:576-578`'s `SpeechHold.admission()` reused). Each
  citation re-read before use; the history rendering is the one place a
  wrong label puts the robot's words in Ryan's mouth, so its test seeds a
  social row through the engine's own writer and asserts the rendered line
  is the robot's.
- **Pre-checks before a submit, each a SHUT/OPEN pair through the entry
  point:** rest depth under the damper (the gain clamps at any depth, D2);
  the speech hold open; no active run on `reachy` (the latest state per
  run_id); TTS answering (one request). **Deviation from the plan's list:**
  `state.mute` is NOT a pre-check. RYAN-DECISIONS 27: "muting should not
  silence speech"; mute means stop listening only, and D2 already carries
  mute as the 1800 s post-unmute damper. A muted robot may remark; the
  record says so.
- BUSY or pre-emption -> `delivered: false` with the reason; the call at
  `AMBIENT_PRIORITY`, registered abortable (a voice turn cancels it, the
  priority system working); the directive's prefix cost read from
  `prompt_tokens_cached` before and after.
- Knob `BRAIN_SOCIAL_SPEECH` (allowlist form, default off; helpers read the
  live value, off). Nothing speaks until gx10-1 arms it in its own announced
  restart, after 135/136's knobs have their measures and the scene is armed;
  Ryan's setting (26.1) governs the first week's rate, read on his turns.
  CORRECTED 2026-10-03: his word was "Warm" (RYAN-DECISIONS 26, 2026-09-30),
  not "cautious", which was the recommendation; the prior is Beta(4, 4) and
  rungs 4-5 cost 8 and 14; brief 138 carries it right. A `/metrics` snapshot is stored before that landing.
- **Measure (at arming, gx10-1):** remarks per day; replies per remark; TTFT
  of Ryan's turns that collide with a remark (results 106's collision
  instrument). **Acceptance:** zero history lines rendering a social row as
  his; every undelivered remark carries a reason; the collision TTFT reported.

## Rulings 2026-10-02 23:46Z (gx10-2's questions, before a line was written)

- **The spool migration is CARRY-OVER ONLY (reading a):** the agenda is new
  storage; migration 0019 copies any unexpired spooled proposal into it with
  its origin recorded as the spool, and the proposal spool stays untouched as
  the inner voice's and rituals' live path (loop.py:406, 627, 660, 690, 879;
  rituals.py:427's double-greet guard; docs/contracts/store.md:932-938 freezes
  the three keys). The plan's "rows migrate" is withdrawn as written: a
  replacement would change the knob-OFF path at the landing restart, which
  "nothing speaks until armed" forbids in the sense that matters, and a
  dual-read is two sources of truth. The contract gains one paragraph naming
  the agenda beside the spool, never an amendment of the three-key rule.
- **The agenda is `state` rows, not a table** (every mind faculty persists as
  one `state` row; a table would put the item list in front of the console
  and recall by default, against design 3.9), so the migration is
  state-to-state.
- The speech-hold pre-check is `not hold.held()` with the inversion named
  (`SpeechHold.held()` is True when SHUT; `_hold.admission` is
  `voice_admission.busy`).
- engine.py:4551 admits a third `source` value ("social") rather than
  passing one through; history.py's user arm and deliver.py:541's hardcoded
  `"Ryan" if role == "user"` are the two sites that today would render the
  robot's directive as his, both fixed and both tested through the writer.

## Rulings 2026-10-03 00:31Z (gx10-2's report at the gates)

- **Migration 0020 is part of E2** (the `turns.source` CHECK constraint admits
  'social'; a full `turns` rebuild on 0002's method copying the LIVE column
  set). gx10-1 measures its cost on a `VACUUM INTO` copy of the live store
  before the landing unless the table is empty by then; the landing restart's
  outage carries it.
- **The person-vocabulary mismatch is a named gap, not papered over:** a
  ritual's person is `slug(name)` ("ryan") and the social layer's `present`
  carries roster keys (`id:Ryan`, `anon:<hex>`); no resolver exists. Ruled: a
  ritual's items carry `target=None` with the slug in `meta`, the consequence
  PINNED by a test (an arrival item is offered regardless of who arrived), and
  the resolver is its own small task (E1.1): a lookup through the persons
  store's own name-to-key mapping (`people.py`'s identity resolution, read
  from the writer), never `"id:" + slug`. Until E1.1 lands the first-sight
  ritual's targeting is untested on the robot and the arming's measure says so.
- **`agenda.collect` gets its job in this task,** registered under
  `BRAIN_SOCIAL_SPEECH` with the knob-off arm tested as the no-op (the D2
  pattern); dead storage with no reader is the reader-with-no-writer fault from
  the other side (becoming's `intentions` field, declared `consumed_by
  ("goals",)` with no module ever registered under it, is the precedent gx10-2
  found: the agenda is its first consumer).
- The double route (a loom/reverie arm at rung 2 through curiosity and at rung
  4 through the agenda) is watched at the arming, joined by the curiosity key
  in the item's meta, not resolved now.

## Landed 2026-10-03 02:54:25Z (gx10-2), and E1.1 opened

On origin, each verified by `merge-base --is-ancestor` after the push:
7be55055 (E1: agenda.py, five writers, migration 0019, the contract
paragraph, the dry-run script), 83c7e0f8 (E2: submit.py, both render sites,
`BRAIN_SOCIAL_SPEECH`, migration 0020), bc3b8ca6 (`mind_agenda` behind the
knob; the clock-domain fix), 6fd22ee4 (docs: three receipts into bench/137,
results 137 section 8). Receipt gates137c on tree 58744cce: lint 0; test 0
(7,420 passed, 23 skipped, 2 deselected, 1 xfailed); orders 0 x3; clock 0 at
every offset; three replay skips named (two recordings on gx10-1, the cv2
overlay); no perception code touched. Twelve docs-only commits landed during
the chain and were taken by the docs-only route (lint on the union, zero read
dependencies), accepted: that is the case the exception exists for. Owed by
gx10-1: 0020's cost on a `VACUUM INTO` copy, then the restart carrying 135
Part B and 137, then the section 6 measures at arming.

**E1.1 (gx10-2, next):** the slug-to-roster-key resolver, as ruled on
2026-10-03 00:31Z: a lookup through the persons store's own name-to-key
mapping (`people.py`'s identity resolution, read from the writer and the
fixture built by calling it), never `"id:" + slug`; a ritual's item carries
`target` when exactly one roster key resolves and `None` with the reason in
`meta` otherwise (two keys for one name is the invented join); the pinned
test that an arrival item is offered regardless of who arrived FLIPS and is
replaced by the discriminating fixture (the untidy one: a name with two
roster keys, a name with none, an `anon:` key with no name). Knob-off
behaviour unchanged. Results into results 137 section 9. Then the Tier B
bench of E3's caps (its own brief, after E1.1). Also owed by gx10-2, docs
only: a dated note beside `docs/results/model-performance-readiness-gx10-2.md`
:585-587, whose quoted `PASS 30 recorded checks ...` is the harness's old
output FORM (gx10-1 now emits `PASS-WITH-1-NOT-RUN 42 recorded checks, 1 NOT
RUN`, 7da5aaf3); the count is still true of gx10-2's byte-unchanged file.

## Rules carried

Fixtures by calling the writers; sequences not predicates; each new check
seen to fail first; the mutation audit on a green baseline with unique
anchors; both row_keys modules in one commit; the four gates on a still tree,
the receipt retaken on the union, the skipped replays named; rows carry kinds,
times and counts, never words (a remark's TEXT is the robot's conversation
with Ryan and stays in the store; the ledger row carries its length and its
reason). The submitter's directive is OURS and may be recorded verbatim; the
history it is rendered beside is HIS and is never printed.

## Not in scope

E3's words and caps, F, G, the Pi.
