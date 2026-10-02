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
  Ryan's cautious setting (26.1) governs the first week's rate, read on his
  turns. A `/metrics` snapshot is stored before that landing.
- **Measure (at arming, gx10-1):** remarks per day; replies per remark; TTFT
  of Ryan's turns that collide with a remark (results 106's collision
  instrument). **Acceptance:** zero history lines rendering a social row as
  his; every undelivered remark carries a reason; the collision TTFT reported.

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
