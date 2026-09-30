# Adversarial review 4 of 5: code grounding

Reviewer brief: break every "X exists at file:line", "X is never called",
"X is small" claim by reading the tree. Read-only. Verbatim agent output,
2026-09-30.

---

1. Retiring `TICK_S = 10` retires the presence wakes and the residents job, which the design keeps. `brain/mind_loop/loop.py:1041,1045,1052,1068`: `TICK_S` paces ROUTE_JOB, APPRAISE_JOB, RESIDENTS_JOB and PRESENCE_JOB. The presence wake IS the arrival greeting (results 35:1751). `tests/rules/test_mind_loop.py:779-781` asserts `every_s == 10` for appraise, route and residents. CONFIRMED. Breaks the build order. Fix: retire the appraise and route jobs by name; keep or re-pace presence and residents explicitly.

2. `route.py` cannot be "retired" as a gate: it hosts `match_intent` (:689), `fire_intent` (:718), `record_bind` (:808), `TOLD_SILENT_RE` (:171); `mind/intentions.py:81-82` imports `DURABLE_STATE` and `LEDGER_SOURCE` from it; hard gates at :401-413. No production caller of the three functions. CONFIRMED. Wrong scope. Fix: say which of the five parts retire and which move.

3. The refusal-phrase matcher already exists with its own cooldown. `mind/route.py:171-172` `TOLD_SILENT_RE = r"\b(be quiet|not now|shut up|hush|quiet down|leave me alone|stop talking)\b"`; `brain/mind_loop/route_effects.py:423-432` `capture_told_silent` runs it over `residents.heard_window(...)` in a 20 s window and stamps `told_silent_at`; `route.py:79-81` `W_TOLD_SILENT = 26.0`, `TOLD_SILENT_HL_S = 600.0`. Global, not person-scoped; matches neither "shh", "quiet" nor "stop". CONFIRMED. Duplicate mechanism. Fix: reuse, add person scope, reconcile 600 s with 20 min.

4. Perception change 1 is not "one function and one event": `docs/contracts/store.md:742` defines `gaze` as the pose worker's `last_at_robot_ts` (the +-10 deg definition); `tests/rules/test_perception_room.py:702-704` asserts `payload["gaze"] == {}` and `gaze_on_robot(...) is False`; `docs/rules/perception.md:71` names the event `person.attentive_flip`, and `track.py:1141-1152` already computes `"attentive_flip": flipped` per transition (nothing turns it into a ledger event). CONFIRMED. Wrong scope. Fix: name the store.md edit and the test; emit the transition track.py already produces as `person.attentive_flip`.

5. The `sensors` frame is dropped before the cited parser runs. `brain/body/server.py:99-104` `BODY_TELEMETRY_FRAMES = {pose, touch, imu_event, speaker_report}`; `:650` dispatches only those to `v2.parse`; the chain ends at `:674` with no else, so `sensors` never reaches `v2.parse`. On the wire: yes (results 111:338, `doa.present true`). CONFIRMED. Wrong mechanism. Fix: the orient reflex needs a dispatch entry and a telemetry method.

6. "Twelve frame kinds (`v2.py`, `body-protocol-v1.md`)": `body-protocol-v1.md:260-483` lists twelve and none of gaze/look_at/emotion/sfx; those are `body-protocol-v2.md:892-1083` (4.10-4.12, thirteen kinds); `v2.py` builds 15 outbound types. CONFIRMED. Stale citation.

7. `sev.py:276` is `COOLDOWN_S = 6.0`, not a low-motion re-check; the `_room_active` note at :270-272 points at `gist.py:786-791`. CONFIRMED. Stale citation.

8. `manager.py:309-319` is the wobble's `_amplitude_source` comment only; nod and listening are true by a different route: `manager.py:464` `nod_acknowledge` and `:484` `set_listening` have no callers in body/src (`app.py:820` sets the shell's own flag). CONFIRMED. Stale citation.

9. "`mind_loop/deliver.py`'s lulls" live in `residents.py:662-665` (`IDLE_DELIVER_AFTER_S`, returns "lull"/"mid-conversation"); the closest existing "opening" notion in the tree. CONFIRMED. Stale citation.

10. Six banks have never been sent, not four: `thinking` and `thinking_intro` appear in brain/src only in the bank list. CONFIRMED. Nit.

11. `people.py:142-182` is constants; the emitters are `people.py:821-874`; `PERSON_TTL_S = 30.0` is `persistence.py:179`; `ROOM_EVENT_TYPES` at :176-179 lacks `person.reappear`. CONFIRMED. Nit.

12. `mind/drives.py` does not have the interface 3.5 assumes: `social_level(...)` from presence samples and `read_last_exchange_ts`, `tick()` returns `{drive: level}`; no familiarity, target, rung or shelf life. CONFIRMED. Partial reuse.

13. Companion citations off: 22,576 is at results 111:520 (not :335); `presence_wakes: bool = False` is `loop.py:152` (not :140). CONFIRMED. Nit.

Checked and correct: v2.py bank list/mood/rest/gaze/look_at/emotion/doa lines; consumer.py:94-95; sdk.py:254; eleven EmotionSpecs; eyes.py:198-210; manager.py:468; motion/config.py:95-111; shell/sfx.py:124-129; shell/config.py:379; idle.py:130; app.py:727. Motion reaction DEAD (manager.py:300-301 always-on; no `get_motion_reaction` anywhere in body/src; voices.py:1440-1442 swallows). states.py:78 `proactive: 20` with no production submitter; `ritual` at :79 likewise. `mood` only at connect (server.py:294 via ConvergeState). room.py:161/:735-766/:805-826/:864/:935; gates.py:206/:546-547; track.py:141-162. people.py:142 (12 s), :147 (600 s); vad.py:347-364; diarization.py:246-338; binder.py:302-305; gist.py:1510-1524, GIST_EVERY_S=60 at :173; sev.py:3917-3934; telemetry.py:222-236; pixel_scale.py:132 used only at :216,250. match_intent/fire_intent/record_bind/rituals.claim (:521): no production callers. soma.py:409; brief.py:444-472 fourteen `_absent`; loop.py:555; route.py:62-88. Proposal spool: deliver.py:107 STATE_PREFIX, :463 pick; rituals.py:170. Persons store `last_seen`/`visit_start`, 3600 s absence reset (persons_store.py:20-33). Nothing named stance, receptivity, habituation, bid composition, social scene, social.* rows or an outcome row exists in brain/ or mind/.
