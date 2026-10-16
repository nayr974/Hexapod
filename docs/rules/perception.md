# Perception: extracted rules and constants

Source: `C:\Repos\RRRobot` at `3d074cd` (2026-09-07), read 2026-09-11. Perception is
`service/app/` (the Mac-side presence daemon plus the FRS HTTP service); the body side that
consumes it is `robot/src/rrrobot/`. Paths are relative to that repo; line numbers are from
the files as read. Dates come from code comments or the introducing commit (`git log -S`).
Git history starts 2026-06-09 (`8cd60b7 Initial commit`); a comment that says "2026-05" is
older than the history and is quoted as the comment says it. "reason not recorded" means
neither the comment nor the commit body gives a reason for the specific value.

Port note vocabulary: **carry** (verbatim), **re-derive** (keep the rule, re-measure or
re-implement the value), **drop** (not carried).

Every constant below is an `os.environ` read with a code default unless marked "hard-coded".
The live `service/.env` is gitignored and lives on the Mac; no live value here was read
from it. Comments and dead code in this tree mislead (section 15); every "reason" is what
the source says, not necessarily what runs.

---

## 1. Room model: persistence, admission, forgetting, two viewpoints

Owner: `service/app/room_model.py` (`RoomModel`, pure Python, one `RLock`). Two writers:
the tick loop for people, the object worker for objects (`room_model.py:376-381`).

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Persistence ramp per object sighting | `+0.25`, clipped at 1.0; a new entity starts at 0.25 | `room_model.py:50`, `975-976`, `1028` | "Persistence ramps up by `ADMIT` per sighting (clipped at 1.0) and decays linearly over `OBJECT_TTL_S`" (`room_model.py:44-49`, initial commit 2026-06-09); numeric value: reason not recorded | carry |
| Linear decay, objects | `persistence -= dt / 300 s` each tick | `room_model.py:57`, `1321-1322` | "Raised 60→300s (2026-06-18): the robot is stationary in a mostly-static room, so a remembered object is almost certainly still where it was — a long memory is honest" (`room_model.py:51-56`, `5697ff9`) | re-derive: the reason is "stationary robot", which the hexapod is not |
| Linear decay, people | `persistence -= dt / 60 s`; **people do not ramp**: every sighting sets persistence to 1.0 | `room_model.py:84`, `613`, `642`, `1348-1349` | "Person decay is gentler — the face tracker upstream already debounces … Raised 30→60s (2026-06-18). ⚠️ This delays person.leave / departure-event routing … by up to ~30s" (`room_model.py:80-83`) | carry the shape; re-derive 60 s against the plan's departure latency |
| Admit threshold, objects | `0.35` (`admitted=True` and `object.enter`) | `room_model.py:58`, `986-995`, `1036-1044` | "~2 sightings to admit (after boost)" (`room_model.py:58`); value: reason not recorded | carry |
| Forget threshold, objects | `< 0.10` **and** `head_positions_since_seen >= 2` -> `object.leave` and delete; never-admitted entities below 0.10 drop silently | `room_model.py:59-60`, `1323-1337` | "'leave' is only declared when the object has been absent across multiple distinct head positions over the decay window" (`room_model.py:12-15`); "the ego-motion sanity check" (`room_model.py:48-49`) | carry the rule; the plan turns "head positions" into viewpoints with a translation term |
| Forget threshold, people | `age > 60 s` **and** `persistence < 0.05` -> `person.leave` via `_hold_leave`; no viewpoint condition | `room_model.py:85`, `1350-1358` | none beyond the decay comment above | carry; note the plan's "forget below 0.10" is the object number |
| What counts as a new viewpoint | `bump_head_position()` when the LK camera-motion estimate is `>= 1.0 px`; increments `head_position_index` and every object's `head_positions_since_seen` unless just seen | `presence.py:2695-2702`, `215`; `room_model.py:1282-1304` | "so the room model can distinguish 'object hasn't been seen because the camera's been pointed elsewhere' from 'object genuinely left the room'" (`presence.py:2698-2701`) | re-derive: the plan uses TF pose, not optical flow |
| In-view grace | `4.0 s` since last sighting = "currently in view" | `room_model.py:61`, `1533-1536` | reason not recorded | carry |
| **Person admission, HEXAPOD (task 35 B.1 as corrected by C, 2026-09-13)** | an anonymous track becomes a person in `entities` when **`MINT_FRAMES` `8` detections have landed on it inside `MINT_WINDOW_S` `5.0 s`** — the same floor section 5 applies to EMBEDDINGS to mint a pid, applied here to DETECTIONS. **Presence is counted over detections; identity is counted over embeddings; one constant, two counters, two questions.** "Consistent" means the same thing on both sides: the ledger's hits cluster above `ANON_THETA_PRE`, these are put on one track by section 4's association. A `known` track is admitted outright (section 2). The floor gates the **birth** of a row only: an existing row keeps being sighted through whatever the ledger calls the face afterwards (section 5, "Room-model keying") | `perception/src/perception/people.py` (`PeopleModel.admitted`, `_bind`); `track.Track.seen_at`, `detections_in` | results 34: eleven anonymous persons minted in a room Ryan had left, 07:17Z–07:37Z, eight of them alive 42.1–42.3 s — `PERSON_TTL_S` 30 + `PERSON_LEAVE_HOLD_S` 12 to the tenth, the lifetime of a face seen once. Three floors existed and disagreed (ledger 8-in-5, tracker 3.0 s of any track, bank nothing). **B.1 first counted the floor over the ledger's embeddings and that was wrong**: a face past section 4's `MAX_YAW_RATIO` `0.7` is never embedded, so **a person standing in profile — turned to a screen, talking to someone else — was never admitted and never counted, for as long as they stood there**, and `brain/turn/gates.py` returns `nobody-visible` on an empty count while its own `n_present_from` returns `1` when blind. The gate has already chosen to answer rather than go silent; the floor now sits on the same side | **supersedes** section 5's "unknown enters held `3.0 s`", which is deleted, not re-timed. **Costs, taken knowingly:** a picture caught in one head glance is counted present for up to 42 s (what it must not get is a BANK — section 5's dwell gate), and `n_present` reads 0 for the first `0.875 s` of a new face at 8 Hz |
| **A row keyed on a track id is never persisted, HEXAPOD (task 35 C, 2026-09-13)** | a person with no name and no pid is `tr:<track_id>` (section 5's ladder) and is published in `state.room_now` — roster row, `unknowns`, `n_present` — but **no `entities` row is written for that key** | `perception/src/perception/room.py` (`RoomStage.entity_rows`) | section 5's own principle: "the face tracker churns hard (**589 track births/day, 77 % die `identifying`**), so anything keyed on a track id starves the moment a still person's bbox shifts". Such a row can never be matched, merged, named or retired, and `entities` cannot delete one; the 3.0 s floor had already left 64 of them on gx10-1 (`SELECT count(*) FROM entities WHERE key LIKE 'tr:%'`) and a lower floor would leave more. Nothing the presence floor exists for is lost: `gates.py` reads `state.room_now` | new; `entities` is the durable WHO table and a track id is not a who |
| **The arrival wake and the re-enter are checked where the KEY changes, HEXAPOD (task 35 C, 2026-09-13)** | when a live row moves up section 5's ladder (`tr:` → `anon:<pid>` → `id:<name>`), the room re-asks the two identity-shaped questions the enter pass asks of a newborn row: a same-key re-enter within `PERSON_ENTER_REFRACTORY_S` `600 s` is `person.reappear`, and otherwise a name that has not been seen for `REGREET_AFTER_SECONDS` `300 s` mints `arrival:<name>`. `person.enter` is **not** re-emitted | `perception/src/perception/people.py` (`PeopleModel._rekeyed`) | the enter pass answered both at the moment the ROW WAS BORN, which was safe only while the 3.0 s hold outlasted section 2's 2.0 s strict entry. It has not been true on this box for some time: of the 372 `person.enter` rows from the store's first (2026-09-12T01:34:40.868Z) through 2026-09-13T10:37:17.983Z on gx10-1, **329 are keyed `anon:<pid>`, 34 `tr:<id>` and 9 `id:<name>`** (`SELECT json_extract(json,'$.key') … WHERE event='person.enter'`), so the arrival wake was reachable on about one entry in forty — **the window said "2026-09-13" and the figure is all-time as of the read** (~33 h over two days; gx10-1's rebuild 2026-09-28 got 267, 325, 376 and 376 for four readings of the day, and 372 for none of them), and **4 of the 9 `id:` are restart rehydrations** (44 % of the cell against 1.5 % of `anon:` and 0 of 34 `tr:`, which is the control), so 9 is right for REACHABILITY — a rehydrated enter has `identity` set and reaches `_maybe_arrival_wake` — and 5 is the figure for recognition on sight and task 35 Part A's arithmetic fix could not reach the rest | new; this is what task 32 D.2's "greeting by name on return" actually depends on |
| **Occupancy is one pass, HEXAPOD (task 35 B.3, 2026-09-13)** | `names`, `unknowns`, `n_present`, the tri-state and every roster row's `in_view` flag come from a single walk of `entities` (`PeopleModel.occupancy`), and the in-view rule is applied to the age **as published** — `round(now - last_seen, 3)` — so a consumer re-deriving membership from the row it holds gets the same answer as the count on the row | `perception/src/perception/people.py` (`Occupancy`, `PersonEntity.age_s`); `room.RoomStage.payload` stamps the roster from the pass | `34-c3-enter-dwell-leave` tick 157, t 19.626 s: the published `n_present` read **1** while the roster held **2** rows whose published ages (0.0 s, 4.0 s) both sit inside the 4.0 s grace. One entity's true age was 4.0000-and-a-bit s; the count decided from the raw float, the roster published the rounded one. `brain/src/brain/turn/gates.py:481` reads `n_present` to decide whether the robot is alone | new rule; the 4.0 s grace itself is unchanged |
| Object match across frames | same class and (same 4x4 grid cell **or** IoU `>= 0.25`); cell wins | `room_model.py:70`, `396`, `940-969` | "Stops the 'wall of 58 picture_frames' pathology where head-pan displacement broke pure-IoU matching" (`room_model.py:65-69`) | re-derive in the map frame |
| Per-frame boost once | `begin_object_frame(seq)` so N detections of one class boost once per frame | `room_model.py:884-891` | quoted at `884-890` | carry |
| Sweep event | `scene.sweep_complete` after 8 head positions **and** 60 s | `room_model.py:462-471`, `1295-1304` | "Pre-fix, the time floor was missing and the daemon emitted a sweep every ~2 seconds at 4 FPS with continuous head animation" (`room_model.py:466-467`) | drop unless the renderer keeps the "last room sweep" line |
| Lighting hysteresis | class changes after 2 consecutive ticks; `scene.lighting_change` emitted at most every 45 s; classes dim `< 0.30`, normal `< 0.65`, bright | `room_model.py:102`, `421`, `1207-1236`; `presence.py:3050-3061` | "kills the dim<->normal flicker spam" (`room_model.py:1228-1229`) | carry |

## 2. Identity entry, hysteresis, unknown-stable, motion guard

Owner: `presence.py` `Track._recompute` (`1262-1333`), run every tick a track has a
detection. Votes are `(identity, confidence)` over the last `WINDOW_FRAMES` observations.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Voting window | `WINDOW_SECONDS = 10.0` -> `WINDOW_FRAMES = 40` at a 0.25 s tick | `presence.py:293`, `302` | "identity voting smooths over this much history" | carry |
| Strict entry | `age >= 2.0 s` **and** best share `>= 0.70` **and** best mean cosine `>= 0.40` -> `status="known"`, label set | `presence.py:275-276`, `284`, `1284-1290` | "Lowered 2026-05 (3→2s known, 6→3s unknown) once SCRFD-1280 + CoreML AdaFace + the frontality gates made recognition reliable enough" (`270-274`); "Lowered 0.5→0.4 2026-05: the 70 % vote-share gate above is the real confidence guard … At 0.5 the strict entry test could take 30+ s to clear; at 0.4 it commits in ~2 s" (`278-283`) | carry; re-measure the 0.40 floor on the new embedder |
| Hysteresis hold | already known on the **same** label, share `>= 0.50` and mean `>= 0.30` keeps it | `presence.py:287-288`, `1295-1302` | "Prevents flicker when a few borderline frames slip through … Only the *same* label is held" (`285-286`, `1291-1294`); values: reason not recorded | carry |
| Unknown-stable | `age >= 3.0 s` and none-share `>= 0.70` (the same `LABEL_AGREEMENT`) -> `unknown_stable`; else `identifying` | `presence.py:289`, `1306-1311` | lowered 6->3 s 2026-05 (`270-271`); value: reason not recorded | carry |
| Motion-validated guard | `unknown_stable` with `motion_validated=False` is forced back to `identifying` with no label; `known` is never demoted | `presence.py:1313-1323` | "a frame never matches an enrolled embedding — so a recognized person who stands/sits still … must NOT be demoted/dropped. Recognition is a far stronger real-face signal than motion" (`1316-1320`) | carry |
| `MIN_BBOX_MOTION_PX` | `5.0` px range of bbox centre over the window, needs `>= 4` samples; once set stays set | `presence.py:421`, `1180-1198` | "picture frames and other static YuNet hallucinations never cross this bar"; "a real person who later sits very still is still a real person" (`1146-1150`, `1184-1185`) | re-derive: pixel value is tied to the 2304-wide frame |
| Gallery match | cosine `>= MATCH_THRESHOLD 0.4` names the frame; score = mean of top-`SCORE_TOPK=3` sims per person | `config.py:25`, `31-33`; `gallery.py:193-215`; `presence.py:2785-2792` | "Top-K mean is more robust than max against a single outlier embedding in the gallery" (`gallery.py:197-201`) | carry |
| Inline embed failure | `embed_ok=False` skips `update_obs` so no `None` vote is injected | `presence.py:2771-2775`, `2819` | "no None injection that could flip a known track to unknown_stable" | carry |
| `needs_more_samples` | known with rolling conf `< 0.5` for `60 s` | `presence.py:291-292`, `1325-1333` | reason not recorded | drop (feeds the top-up shell-out, which the plan replaces) |
| **Strict entry IS the admission floor for a named track, HEXAPOD (task 35 B.1, 2026-09-13)** | a track that has reached `known` enters `entities` at once, with no further hold and without waiting for the anonymous ledger: it has already served `2.0 s` of `70 %`-agreeing votes at mean cosine `>= 0.40`, which is longer and stricter than section 5's mint | `perception/src/perception/people.py` (`PeopleModel.admitted`, `_maybe_enter`) | the 3.0 s unknown-enter hold existed for "a 2s face-lock wobble"; a track through this row is not a wobble. Deleting the hold must not make a named person wait on a pid the gallery path never needs | carry the exemption that was already there, now stated |

## 3. Attention as head-yaw ratio

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Yaw ratio | `abs(nose_x - eye_centre_x) / (mouth_y - eye_y)` from the 5 ArcFace landmarks | `align.py:71-99`; `presence.py:2830-2832` | "≈0.3 at 30°, ≈0.5 at 45°, ≈0.8 at 60°" (`presence.py:391-397`, `884-888`) | carry |
| `ATTENTION_YAW_MAX` | median `<= 0.35` -> attentive | `presence.py:314`, `1212-1217` | "This is head-pose attention, not pupil gaze" (`306-311`); value: reason not recorded | carry |
| `ATTENTION_YAW_HYST` | stay attentive until median `> 0.35 + 0.12`; hard-coded | `presence.py:316`, `1214-1215` | "so a momentary glance away doesn't flip it" | carry |
| Window | `ATTENTION_WINDOW = 6` frames (~1.5 s at 0.25 s), `ATTENTION_MIN_SAMPLES = 2`; hard-coded | `presence.py:312-313`, `1207-1211` | quoted above | carry as seconds |
| Where it goes | `faces.json.attentive`, `presence.json.attentive`, `room_model.gaze = "camera"/"away"`, event `person.attentive_flip` | `debug_http.py:921`; `presence.py:1730`, `3030-3031`; `room_model.py:701-709` | ROOM.md **omits** it: "the signal flips too often (multiple times per minute on a static person)" (`room_renderer.py:88-91`) | carry the flag; decide a consumer (today only the body's ASD binder and the event stream see it) |
| **`person.attentive_flip` is a ledger row, one per transition, HEXAPOD (social-autonomy A4, 2026-09-30)** | one `perception` ledger row each time a PERSON's flag changes value, carrying `key`, `identity`, `pid`, `attentive` (the new value) and `prior_s` (seconds the previous value held). No row for a person's first reading, none while the value holds, none on a leave, and none from a track whose flag was not computed that tick (fewer than `ATTENTION_MIN_SAMPLES` yaws: a new track taking over a live row reads the dataclass default `False`, which is not a reading). `prior_s` of the first flip counts from the first reading, so it is a lower bound. Not in `ROOM_EVENT_TYPES`; `room_now.gaze` stays `{}` | `perception/src/perception/people.py` (`PeopleModel._attention_flips`, `attention_read`); the name and keys in both `row_keys.py` modules | the design's "a look" opening is "to true after >= 10 s not attentive", which needs the prior state's length on the row; the tracker's own per-track `attentive_flip` compares against the default `False`, so every track first read as attentive reported a flip out of nothing, and it had no ledger writer | new; the flag's computation is unchanged. The flip rate per present hour is to be measured on the replays and live (plan A4) |

## 4. Four-phase association, merges, camera-motion compensation

Owner: `TrackManager.assign` (`presence.py:1357-1544`), preceded by the LK shift.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Phase 1, live tracks | greedy on score `0.4*IoU + 0.6*cos` when both sides have an embedding, threshold `0.3`; else bare IoU `>= 0.2`; IoU is against the velocity-predicted bbox | `presence.py:365-367`, `352`, `1372-1405`, `1384-1386` | "DeepSORT-style … The greedy sort takes the highest-scoring matches first so close-but-similar pairs … never displace correct matches" (`1373-1381`); weights: reason not recorded; `IOU_MATCH`: "lenient enough to tolerate head motion between 500 ms ticks" (`352-353`, stale: ticks are 250 ms) | carry the shape; re-derive weights |
| Velocity prediction | mean velocity over the last <=3 deltas, offset capped at one bbox short side, w/h held | `presence.py:1219-1260` | "capped at one bbox short-side to avoid runaway extrapolation" | carry |
| Phase 2, graveyard resurrection | dead `< 30 s`, IoU `>= 0.2` on the last bbox; a `known` dead track also needs cos `>= 0.40` | `presence.py:321`, `324`, `1407-1441` | "a DIFFERENT person standing where a known track died must NOT inherit its identity history" (`1424-1428`) | carry |
| Phase 3, new tracks with NMS | unmatched detection overlapping a **matched** live track at IoU `> 0.4` is dropped; overlapping an **unmatched** one is absorbed into it; else new 6-hex id | `presence.py:359`, `1464-1519` | "SCRFD emitted TWO boxes for one face this tick (a split detection)" (`1469-1475`) | carry |
| Phase 4, ageing | `misses > TRACK_TTL_MISSES` (`4.0 s` -> 16 ticks) moves the track to the graveyard | `presence.py:294-303`, `1523-1542` | "Shorter = orphan tracks from robot-head pans … die faster … Resurrection (30s bbox / 300s identity) still covers legitimate brief absences" (`295-301`) | carry |
| Graveyard purge | after `max(30, 300) s` | `presence.py:1347-1355` | | carry |
| Identity merge | a track that just turned `known` adopts the newest dead track with the same label dead `< 300 s`, inheriting `first_seen` | `presence.py:334`, `1546-1580`, `2920-2928` | "Safer than extending RESURRECT_WINDOW_SECONDS (which is bbox-based) because identity is verified before merging" (`329-333`); 300: reason not recorded | carry |
| Embedding merge | every currently-detected track with an embedding merges into an **orphan** live track (`misses > 0`) or a dead track `< 120 s` old when cos `>= 0.5`; older `first_seen` survives; runs after identity merge | `presence.py:343-344`, `1582-1684`, `2935-2936` | "conservative (above gallery MATCH_THRESHOLD) because both embeddings come from real face crops in the same lighting / pose context" (`338-341`); "a merge candidate must NOT be another currently-detected track … Two faces detected in the same frame are two distinct people by construction" (`1597-1602`) | carry; the concurrent-detection exclusion is the multi-person rule |
| Camera-motion compensation | sparse 50-point LK (`winSize 21`, 3 levels), points inside track bboxes +10 % masked, median vector, applied when `|dx|+|dy| >= 1.0 px` to live and dead bboxes, centres and landmarks | `presence.py:209-215`, `3204-3282` | "an orphan track at the user's *previous* position can't IoU-match … a fresh track gets forked (and absorbed later by embedding-merge — but the brief fork still costs a wake cycle)" (`200-208`) | re-derive: the plan's head pose comes from the body, and the frame is decoded once |
| Detection gates | bbox short side `>= 140 px`; eye-line roll `<= 45°`; yaw ratio `<= 0.7` | `presence.py:347`, `390`, `397`, `807-841` | "Lowered 180→140 so two people standing back from the camera (faces ~180-260 px) don't flicker in/out" (`348-351`); "purpose is purely to keep tracks ALIVE through head turns" (`386-389`) | re-derive the pixel floor per input resolution |

## 5. Anonymous ledger and one wake per person

Owner: `service/app/persons.py` (`AnonLedger`), introduced 2026-07-05 (`0f3a208`).
Keyed on AdaFace embeddings only: "track ids appear nowhere in it" (`persons.py:6-7`).

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Why | "The face tracker churns hard (589 track births/day, 77% die `identifying`), so anything keyed on a track id starves the moment a still person's bbox shifts" | `persons.py:4-6` | 2026-07-05 | carry the principle |
| `ANON_THETA` | `0.48` assignment bar vs the best prototype (max, not top-k) | `persons.py:40-42`, `86-92` | "Oracle-seeded … 0.48 is the seed until a post-deploy tuning session posts the measured θ. Working bracket 0.38-0.5" | re-derive: never tuned (commit body: "tuning session after ~1h") |
| `ANON_THETA_PRE` | `θ - 0.08 = 0.40` for provisional clustering | `persons.py:43-46` | "so a birthing person's own frames stick together before its bank exists" | carry |
| Hysteresis | a person matched within `1.5 s` is preferred at `θ - 0.05` | `persons.py:47-50`, `231-233` | "so a boundary face doesn't flap between assign & mint" | carry |
| Absorb | learn a prototype only at cos `>= 0.6`; bank `K = 12`, one per (brightness, yaw, roll) bucket, replace the most redundant when full | `persons.py:51-55`, `290-321` | "match generously, learn conservatively — the anti-drift defense" | carry |
| Mint | `8` consistent provisional hits within `5.0 s`; provisional cluster dropped after `10 s` unseen; the provisional id becomes the pid | `persons.py:56-60`, `278-286`, `335-348` | "so every downstream key … stays continuous across the mint boundary" (`13-16`) | carry |
| Consolidate and decay | every 60 s: merge persons with `>= 3` prototype pairs at cos `>= 0.6`; drop persons unseen `14` days | `persons.py:61-66`, `386-415`; `presence.py:233`, `2312-2346` | "mirrors maybe_embedding_merge" | carry |
| **Consolidate's `>= 3` counts PAIRS, so it is a structural precondition, HEXAPOD (task 113 A, 2026-09-26)** | the row above reads "merge persons with `>= 3` prototype pairs at cos `>= 0.6`". The count is over the **cross product**: `pairs = sum(1 for p in a.prototypes for q in b.prototypes if cosine(p.vector, q.vector) >= CONSOLIDATE_MIN_COS)` (`persons.py:971-973`), so two banks of size m and n can reach 3 only when **`m*n >= 3`**. Consolidate is therefore **structurally incapable** of merging two pids that each hold one or two prototypes, however well they agree, and `CONSOLIDATE_MIN_COS` 0.6 is not the binding constraint in that case | `perception/src/perception/persons.py:971-973`; the constants at `:149-150` | task 113 Part A: the bank-size histogram over the pids in 486 within-visit key pairs is `{0: 360, 1: 12, 2: 5, 4: 1, 5: 1, 6: 1, 10: 1, 12: 3}`, so only **38 of 486** pairs hold two banks that could satisfy the count — and the **single most-agreeing pair in the whole table** (two banks at **0.7256** today, one prototype each, no recorded edge) is one of the ones that cannot. Lowering the cosine floor would not have merged it | new; amends the carried row's reading, not its numbers |
| Dwell | a gap `> 5.0 s` restarts the visit; `> 3600 s` clears `wake_fired` | `persons.py:67-71`, `294-300` | "so a returning stranger re-greets next week" | carry |
| One wake per person | `dwell_s >= 20 s` and `not wake_fired`, from live tokens only; `mark_wake_fired` | `persons.py:72`, `359-369`; `presence.py:221`, `1955-1971` | "Fire ONCE per anon person … (not per track id — the old 56-wakes/day per-fragment spam dies)" (`presence.py:217-220`); 20 s: spec `face-identity-v2-anonymous-persons-SPEC-2026-07-05.md:121`, reason not recorded | carry |
| **A SECOND LATCH BESIDE `wake_fired`, AND "ONE WAKE PER PERSON" NOW MEANS ONE SPEECH ACT, HEXAPOD (task 210, 2026-10-16)** | the row above is the SPEAKER's: `unknown:<pid>:dwell` asks a stranger their name and `wake_fired` holds it to one per visit. 210 adds a SILENT wake -- `arrival:anon:<pid>`, minted at the ledger's mint, which ends sleep so a person walking in is looked at and says NOTHING -- and it carries its own latch, `Person.arrival_wake_fired` / `arrival_wake_fired_at`, merge-sticky at both in-memory merge sites and across `persons_store`'s, persisted on the same row, cleared by the Dwell row's existing `> 3600 s` clause and no new one. **The two latches are deliberately NOT shared**: an arrival that consumed `wake_fired` would mean no stranger is ever asked their name again, and the symptom would be an absence. **AND THE SPELLING OF THE CARRIED ROW IS WITHDRAWN**: `len(wakes) == 1` was "one speech act per person per visit" only while every wake spoke, and five test files held that spelling and went red on 210 (`test_perception_room`, `_tracker`, `_persist` x3, `_identity_linger` x2). They count SPEAKING wakes now, told apart by the one function that decides it (`brain.mind_loop.presence.arrival_key`), never a retyped string. A NAMED `arrival:<name>` is a greeting, not a silent wake, and keeps its own gates (the 300 s re-greet clause and the 600 s refractory); only the silent kind takes the new latch. | `perception/src/perception/persons.py` (`Person.arrival_wake_fired`, `AnonLedger.arrival_wake_due`, `mark_arrival_wake_fired`); `people.py` (`PersonsStage`'s drain, the one object holding both the model and the ledger); `persons_store.py` (the row and the merge) | Ryan, 2026-10-16 18:1xZ: "the robot no longer reacts quickly when I walk in ... I would still expect a mainly idle robot to at least look at a new track sooner". Ruled by the planning session the same evening after two stops from gx10-2. **THE LIMIT, RECORDED AND NOT FIXED:** a per-pid latch cannot see a returning person at arrival time, because a re-mint is a new pid and the only thing that re-unifies pids is Consolidate -- every 60 s, needing `>= 3` prototype pairs that accrue only after the 20 s dwell -- while the arrival wake fires at ~3 s. So a stranger who re-mints inside the hour can draw a second SILENT wake; its cost is a wake and never speech. gx10-1's census: 26 % of returns are inside 300 s and **1.5 % of those carry a pid never seen before** (12 events in fifteen days), the ceiling on that exposure | new; the carried row's numbers stand, its spelling does not |
| Unknown-arrival mood refractory | one "someone new appeared" nudge per `600 s`; the wake itself is per pid | `presence.py:222-230`, `1900-1909` | "In dim light one still stranger can mint several distinct pids (noisy embedding), each re-firing the surprise nudge" (2026-07-11 `ab16d6b`) | carry as a rule on the mind side |
| Occupancy | `unknown_count = len(live_tokens)` incl. un-minted clusters; `assign_tick` runs on every tick | `persons.py:351-356`; `presence.py:2849-2862` | "code-review FATAL-1: an empty tick must clear _live_tokens, or unknown_count freezes … permanently defeating the voice gate's nobody-visible drop" (`presence.py:2849-2852`) | carry |
| Room-model keying | `id:<name>` else `anon:<pid>` else `tr:<track_id>`; token churn on one live track migrates the entity | `room_model.py:492-508`, `537-554` | phantom-flap fix 2026-07-11: "the 7-rows-for-1-human / 8-enter flood" (`room_model.py:537-546`) | carry |
| Enter/leave hysteresis | unknown enters held `3.0 s`; leaves held `12.0 s` and cancelled by a re-enter; same-pid re-enter within `600 s` becomes `person.reappear` | `room_model.py:109-117`, `628-633`, `648-669`, `1360-1367`, `1380-1385` | "a 2s face-lock wobble emitted a full person.leave+person.enter pair into ROOM.md and the inner-voice brief" (`432-437`, `7215701` 2026-06-09) | carry |
| **`person.leave` lags the last sighting by a floor of 42 s, HEXAPOD (task 113 A, 2026-09-26)** | the hysteresis row above is upstream's; on this stack `PeopleModel._maybe_leave` (`people.py:788-806`) fires only after `age > PERSON_TTL_S` **30.0** (`persistence.py:179`) **and** `persistence < PERSON_FORGET_TH` **0.05** (`persistence.py:186`), and then holds a further `PERSON_LEAVE_HOLD_S` **12.0** (`people.py:141`). So **any consumer measuring an interval off `person.leave` is 42 s late by construction**, and the leave is not the moment the person stopped being seen | `perception/src/perception/people.py:141`, `:788-806`; `persistence.py:179`, `:186`. **LINE CORRECTED 2026-09-27 (task 112 C.16, gx10-2): `_maybe_leave` is now `:834`**, moved by C.13's `_resolution_evidence` and the emit-site comment above `class PeopleModel`. `:141` (`PERSON_LEAVE_HOLD_S = 12.0`) is unmoved, and the 42 s floor is unchanged. | task 113 Part A: **343 of 486** within-visit key pairs (70.6 %) take their predecessor's stamp from a `person.leave`, and reading that stamp as the last sighting moves the overlap class from **126** pairs to **260** — a 2x error in the class that decides whether two keys were concurrent. The lower bound is a floor, not an estimate: the enter also lags its first detection | new; the carried row stays. A gap measured between keys carries both the raw and the floor-corrected column, or it carries neither |
| **Banking moves from mint to dwell, HEXAPOD (task 35 B.2, 2026-09-13)** | a pid **learns a prototype only** once it has been present past `ANON_WAKE_DWELL_S` `20 s` **and** is attentive (section 3's yaw ratio, the track's median-with-hysteresis flag, not a raw per-frame yaw). The mint no longer banks at all. The absorb rule itself is unchanged: cos `>= 0.6`, `K = 12`, one per (brightness, yaw, roll) bucket | `perception/src/perception/persons.py` (`bank_is_open`, `AnonLedger._assign_one`, `_mint`) | results 34: `anon:cda8c2` lived 58.7 s, was never seen again, and holds **ten prototypes**. A bank is what the gallery matches against, so every phantom bank is a standing chance to match a real person to a ghost. 20 s already says how long a stranger must be there before the robot may care about them; the bank gets the same number rather than a second one | new gate in front of the carried "Absorb" row; nothing about `face_prototypes`' shape changes |
| **One bank per person, kept, HEXAPOD (task 35 C.1, 2026-09-13)** | when a pid resolves to a **labelled** person — the track's vote names it (section 2) and `entities.face_person_id` on the named row says which pid that name's bank is keyed by — the pid's prototypes are absorbed into the labelled person's bank by the **unchanged** absorb rule (cos `>= 0.6`, `K = 12` by bucket) and the pid is **retired**: dropped from the ledger, published in `state.perception.persons.merged`, and not reloaded by `LedgerStore.load` at the next restart. A labelled person never has two banks. A prototype under the absorb bar is **refused** and the pid is retired anyway | `perception/src/perception/persons.py` (`AnonLedger.merge_into`), `people.py` (`PersonsStage._merge_resolved_pids`), `gallery.py` (`Gallery.pid_for`), `persons_store.py` (the `merged` map) | results 34: Ryan's `face_id` drifted `450ed9` → `7e02e9` **while he sat continuously in frame**; twelve fresh prototypes were banked under the orphan while `id:Ryan.face_person_id` still pointed at the old one. Task 34 Part C merged the two rows and **nothing kept the merge merged**. On gx10-1 at 10:40Z **four** pids had resolved to "Ryan" (`450ed9` 31, `7e02e9` 9, `bc079e` 1, `d7c99f` 1) and three of them were orphans. The cosine bar is why this is not a dictionary move: the gallery names a frame at a 0.4 top-3 mean, and 0.6 on the best single prototype is this section's "learn conservatively" | new; the absorb rule, `K`, the buckets and `face_prototypes`' shape are all unchanged. **The store has no delete**, so the retired rows stay and the LOADER is what stops reading them — the same answer this file's 14-day rule already takes |
| **The merge's own record does not survive a restart, and the comment says it does, HEXAPOD (task 113 A, 2026-09-26)** | the row above publishes a retirement into `state.perception.persons.merged`, and **the record is lost at LOAD, not at save**: `load` reads the stored map only for `into` (`:467-469`, `retired = {pid: row["into"]}`), then installs a **three-field stub** on the fresh ledger (`:499-500`, `setdefault(pid, {"pid", "into", "restored_from_store"})`, which always fires because the map is empty), and the next `save` republishes that stub (`:680`). So `by`, `had`, `absorbed`, `refused` and `rekeyed` are dropped by the reader and then made durable by the writer. **The comment two lines above asserts the opposite** — "The map is restored onto the ledger as well as applied here, so the NEXT save re-publishes it" (`:464-466`) — which is true of `into` and of nothing else: the comment-versus-line fault, and the reason the fix belongs at `load`. `consolidate`'s merges have **no other sink** (`persons.py:1011-1014`, which writes `by: "consolidate"` into exactly the map that is about to be stubbed), so after a restart no merge can be attributed to `merge_into` rather than to `consolidate` | `perception/src/perception/persons_store.py:464-469`, `:499-500`, `:680`; `persons.py:1011-1014` | task 113 Part A: **48 of 48** records in the live `state.perception.persons.merged` carry only `pid`, `into` and `restored_from_store`. Part A therefore had to record the merge route as a NAMED UNKNOWN: the history cannot say which mechanism joined any pair it did join. Worth fixing before any re-identification work, whose acceptance will want to see `consolidate` fire | new; amends the row above, which is otherwise unchanged. The fix is on the save side, not the rule. **CORRECTED 2026-09-27 (task 112 C.16, gx10-2): THIS DEFECT IS FIXED and the three citations have moved.** Task 113 B.0 made `load` carry the whole stored merge record through instead of installing the three-field stub, so `by`, `had`, `absorbed`, `refused` and `rekeyed` survive a restart; the row's present tense is now history. At today's HEAD the comment is `persons_store.py:521`, the `retired` read `:532` and the former stub site `:586` (whose line now begins "This used to seed..."), moved by B.0 itself and again by C.12's `_expired_banks`. The `at` of a merge is still deliberately absent -- it is `time.monotonic()`. |
| **The visit's evidence is not a bank, HEXAPOD (task 35 B.2, 2026-09-13)** | a minted pid keeps the cluster's vectors as in-memory `evidence` — same absorb shape, matchable by `best_cos`, **never written to `face_prototypes`, never read by the gallery** — and it is dropped `PROV_TTL_S` `10 s` after the visit ends, the provisional cluster's own horizon. A pid that never earned a bank is then unmatchable by anything, for ever | `perception/src/perception/persons.py` (`Person.evidence`, `remember`, `_expire_evidence`) | without it a pid with an empty bank scores `best_cos` 0.0, so the same face re-clusters and **re-mints a new pid every ~1 s** — a mint storm far worse than the phantoms. With it, a face carried across one head glance gets a pid, gets no bank, and ten seconds later cannot be matched to a real person | new; the durable half of the ledger is exactly `Person.prototypes` and nothing else |
| **A mint is photographed, HEXAPOD (task 35 D, 2026-09-13)** | on every mint perception writes the **face crop** (padded 35 %, longest edge 320 px) and the **frame** (longest edge 640 px, so never larger than the faces feed's `frame{w,h}`) with a `mint.json` beside them, under `~/bench-archive/perception/mints/<pid>/` — **on the box, never under `bench/`**. They are dropped when an **enrolment** resolves that pid to a person (`gallery.pid_for(label) == pid`) or when the **14-day sweep** drops its ledger row, and **not** when a merge retires it. The tree is a **ring**: `MAX_MINTS` 256 or `MAX_TOTAL_BYTES` 64 MB, whichever binds first, oldest evicted. The crop is neither a bank nor evidence: nothing matches against it and no decision reads it | `perception/src/perception/mint_crops.py`; `people.PersonsStage._write_mint_crops`, `_drop_expired_crops`, `_merge_resolved_pids`; `persons.AnonLedger.take_expired`; `brain/console/api.py` (`GET /api/perception/mint-crop`) | results 34: eleven anonymous persons minted in an empty room left **a bearing and nothing else**, and Ryan's two answers about what is on that wall — "no, there isn't", then "possibly actually, there are two small pieces of art that have a face on the wall" — could be checked against nothing. **A merge must not drop**: it runs on the gallery's 0.4 top-3 mean, and Part C found `bc079e` and `d7c99f` had each "resolved to Ryan" while clearing nothing at the 0.6 absorb bar, so a ghost-match that dropped crops would delete the only picture of the thing it was wrong about | new. The tick pays **0.400 ms p95** for two array copies (`bench/35/gx10-1/35d-crop-cost.json`); the encode and the write are a worker thread's, and **72 kB** is one mint |

## 6. Identity linger

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `IDENTITY_LINGER_S` | `600.0` s | `presence.py:328` | "absence-of-evidence is not evidence-of-absence (the 'miss Ryan while looking at him' fix)" (`325-327`, `7215701` 2026-06-09); value: reason not recorded | carry |
| Tri-state | `present` = live known track; `uncertain` = confirmed within 600 s **and** some unresolved track is in frame; absent omitted | `presence.py:1688-1706` | "Consumers … must treat `uncertain` as not-absent" | carry into `entities.confidence` |
| `identity_last_seen.json` | written at most every 30 s, immediately on a departure; ghosts pruned against the gallery on reload and boot | `presence.py:304`, `2990-3003`, `3331-3355` | "so the ledger can never outlive the gallery" | carry the reconcile |

## 7. Wake vocabulary and the events that reach the model

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `arrival:<name>` | on absent->present transition of a known name, only if last seen `>= 300 s` ago; text `[camera-presence] <name> just arrived …`; `directive` = greeting guidance | `presence.py:101`, `2073-2084` | "Greet a known person who reappears after this much absence"; 300: reason not recorded | carry |
| `unknown:<pid>:dwell` | one per anon person at 20 s dwell; text asks the model to `[LOOK:<pid>]` and ask the name | `presence.py:1955-1971` | section 5 | carry |
| Transport | `POST {REACHYD_URL}/v1/wake` `{prompt, kind:"presence", source:"presence", directive}` on a daemon thread, timeout `180 + 15 s` | `presence.py:105-109`, `1930-1953` | "Wake events run a full agent turn (Claude call); 10 s wasn't nearly enough" | re-derive: the plan's wake goes through the store or socket |
| Mood nudges ride along | `arrival_warm/arrival/arrival_cool` by `people.json` warmth (`>= 0.3`, `<= -0.1`) and `unknown`, plus an emotion episode | `presence.py:1886-1927` | "Magnitudes live only in mood.py … pass the preset name, not numbers" | carry the shape in the mind rules |
| The four event types in ROOM.md | `person.enter`, `person.leave`, `person.identity_resolved`, `scene.lighting_change`; at most 5, within a 60 s window | `room_renderer.py:47`, `52-55`, `640-647`; `room_model.py:62` | "Internal events (object.enter for routine classes, sweep_complete, status_change) are intentionally omitted" (`48-51`) | carry |
| Other emitted types | `person.status_change`, `person.attentive_flip`, `person.reappear`, `person.<pose action>`, `object.enter`, `object.leave`, `object.characterized`, `scene.sweep_complete`, `scene.what_changed` | `room_model.py:580-708`, `748-753`, `988-1044`, `1082-1087`, `1232-1236`, `1276-1280`, `1300-1304`, `1326-1333` | | carry the names as the ledger `perception` vocabulary |
| Events the VLM sees | only `person.enter` with `identity=None` and `object.enter` (`ENRICHMENT_ROUTES`); known enters and leaves are forwarded to `person_events.jsonl` | `enrichment_worker.py:160-170`, `305-372` | "a stranger's exit fires nobody's trigger" | re-derive with Tier B |
| Event queue cap | 500, drop oldest | `room_model.py:1387-1391` | "a stalled consumer can't grow this unbounded" | carry |

## 8. Characterization cache

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Class cache | `class -> (text, ts)`, TTL `24 h`, applied to a new entity only when it has **no** `instance_id` | `room_model.py:71-78`, `453-458`, `1000-1022`, `1090-1101` | "we know what the mug looks like, but the *current* mug entity has no description because its predecessor died and the enrichment cooldown blocked a fresh VLM call" (`74-77`); 24 h: "refresh-rate vs staleness balance" | carry |
| Instance precedence | with an `instance_id` the description comes from the object gallery; no class fallback | `room_model.py:1000-1022` | "borrowing another instance's description … misleads the agent" | carry |
| Back-fill | same class **and** same instance only | `room_model.py:1064-1081` | quoted at `1064-1071` | carry |
| Persistence | `state/room_characterizations.json`, saved when dirty at most every 30 s and on stop; dirty flag cleared only after a successful write | `presence.py:183-184`, `2965-2969`, `3394`; `room_model.py:1169-1199` | "a transient OSError used to flip the flag back to False before the write was attempted" | carry |
| Purge on load | drop cached text matching `blurry|blurred|motion-streaked|indistinct|unclear|out of focus|too dark to|illegible` | `room_model.py:1146-1157` | "Review 5.2: drop cached artifact-prose ('dark blurry teapot')" | carry |

## 9. Rendering as a pure function; gist folded at publish

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `render(snapshot, gist, sev) -> str` is pure | disk I/O only in `load_scene_gist` and `load_sev_events`, called by the publisher | `room_renderer.py:23-26`, `516-521`; `presence.py:3119-3131` | "the enrichment worker renders WITHOUT the fold so Qwen output never feeds back into a Qwen prompt as ground truth" (`25-26`) | carry |
| Gist fold | `notable_objects` join the Objects line as `<name> (vlm)` unless they collide with a YOLO class by normalized name, head noun or token set; `one_liner` (<=140 chars) plus up to 3 `scene_words` join Scene; withheld when `last_good.ts` older than `180 s` | `room_renderer.py:232-238`, `250-270`, `345-397`, `482-513`, `597-610` | "The deterministic stack stays authoritative on conflict" (`19-21`); 180: "The gist engine runs every 60s when the room is active" | carry |
| SEV "Happening" block | knob `sev_room_consume` default off; events `<= 360 s`, top 6 by salience, Jaccard `0.6` dedup | `room_renderer.py:403-409`, `418-474` | "validate-first" (`429-430`) | re-derive with the plan's mind |
| ROOM.md write | every tick, only when the text changed | `presence.py:3111-3131` | "at 4 Hz this saves ~4 mkdir + tmp-write + rename cycles per second" | carry; the store renders views |
| Person line | `**name** (conf, present Ns)` or `unknown person \`tid\``; pose Activity line only when `<= 10 s` old | `room_renderer.py:68-106` | | carry |
| Off-camera recall | "Recently seen (off-camera)" with coarse direction phrases from stored azimuth (15°/50°/105°/165° buckets) | `room_renderer.py:172-204`, `566-585`; `spatial.py:115-147` | "The robot is stationary, so these directions stay valid while the object is out of frame" | re-derive in the map frame |

## 10. Ingest as it exists

| item | value | source |
|---|---|---|
| Frame source | HTTP GET `http://10.0.0.43:8765/camera/latest.jpg` from the robot's debug API; no RTSP, no H.264 anywhere in `service/` | `presence.py:63`; `debug_api.py:119`, `128`, `216-285` |
| What the robot serves | hardware-encoded JPEG, `1920x1080`, quality `65`, `~6 fps` from the daemon's tee branch (`v4l2video31jpegenc`); fallback software `cv2.imencode` of the full `2304x1296` frame at quality 65 | `robot/tools/camera_override/daemon_main.py:222-232`; `jpeg_camera.py:16-29`, `69-76`; `debug_api.py:243-283` |
| Sensor mode | `R2304x1296at30fps` (IMX708 wide, 2x2 binned, HFOV 98°) | `daemon_main.py:21`, `110`; `_camera_override.py:50-73`; `spatial.py:34-38` |
| Conditional GET | `If-None-Match` / `If-Modified-Since`; 304 = "unchanged"; ETag salted per boot | `presence.py:558-575`; `debug_api.py:146-149`, `227-241` |
| Fetch pipeline | 2 overlapped fetches in a thread pool, FIFO harvest, 3 s per-request timeout, 10 s result wait, byte-identical repeat treated as unchanged | `presence.py:112-115`, `564`, `1782-1792`, `2634-2661` |
| Measured | "2 parallel fetches = 4.3 native frames/s, 4 = 12.3 … the radio has ~30 Mbps headroom" (2026-07-02); one serial fetch "~0.41 s … ≈ 2 Hz" | `presence.py:1782-1789`, `2635-2637` |
| Decode | `cv2.imdecode` to BGR, `cvtColor` to RGB, once per tick; published to a single-slot `FrameSlot` for the object, pose, depth and enrichment workers | `presence.py:2612-2617`, `2728`; `frame_slot.py:1-12` |
| Tick | `TICK_SECONDS = 0.25`, fixed-period loop with resync when behind; `EngagementValve.update()` after every tick | `presence.py:111`, `3515-3531` |
| Tick phases | fetch, decode, motion, detect, identify (inline align + embed + gallery), assign, update (votes, attention, ledger, crops), publish; per-phase ms kept in a 200-sample window | `presence.py:2619-3081`, `192` |
| Measured cadence | on the M2 Mac with SCRFD-1280 on CoreML: p50 total 97 ms (decode 24, motion 4, detect 54, identify 10, publish 0.7), p95 147, "could plausibly run at 10 Hz" | `service/SERVICE_SPEC.md:237-252` (undated table; the optimisation log around it is "2026-05") |
| Early returns | 304: `_publish()` only, tracks untouched and `room_model.tick` not called; error: `assign([])` ages tracks, then publish | `presence.py:2663-2673` |
| Camera health | `dark_s` counts continuous fetch failures; `camera_ok = dark_s < 15 s` in `room_now.json` | `presence.py:545-551`, `3171-3178` |
| Commanded pose | daemon polls `GET /commanded_pose.json` every 0.2 s (2 s timeout): `head_yaw_rad`, `head_pitch_rad`, `body_yaw_rad`, `ts`; azimuth = `sign * (body + head)`; "moved" when a poll-to-poll jump `> 0.052 rad` | `presence.py:73-77`, `612-724`; `debug_api.py:453-458`; `spatial.py:60-98` |
| Bearing trust gate | a sighting gets a bearing only when the pose is `<= 1.0 s` old and still for `>= 0.3 s` | `presence.py:81-85`, `2212-2241` |
| Worker cadences | object detector `1.0` fps, gated on a person seen within `300 s`; pose `4` fps ceiling ("a 5fps target was unreachable by construction (measured 3.5)"); depth demand-driven, `>= 2.0 s` apart | `presence.py:126-136`; `config.py:108-110`, `170` |

## 11. Models as they exist

| model | file, runtime, input, thresholds | source |
|---|---|---|
| Face detector (recommended) | InsightFace SCRFD-10GF `models/scrfd_10g_1280.onnx`, ONNX Runtime with `ORT_PROVIDERS` (CoreML on the Mac, CPU otherwise), letterbox `1280x1280`, score `0.5`, NMS `0.4`, strides 8/16/32, 2 anchors | `config.py:53-73`, `189-202`; `detector.py:201-379` |
| Face detector (code default) | YuNet 2023mar via `cv2.FaceDetectorYN`, score `0.6`, NMS `0.3`, top-k `50`, input size set to the frame; `DETECTOR` defaults to `"yunet"` | `config.py:35-51`; `detector.py:127-197` |
| Face embedder | AdaFace IR-101 MS1MV2 `models/adaface_ir101.onnx`, 112x112 ArcFace-aligned tiles, 512-d L2-normalized, hflip TTA on, fixed batch of 2 | `config.py:22-23`, `183-187`, `204-218`; `model.py:64-121`; `align.py:1-28` |
| Embedder provider | CPU by default: "AdaFace IR-101 measures ~10× SLOWER on CoreML than CPU on M2"; but `SERVICE_SPEC.md:315` says the PReLU rewrite made CoreML "~4 ms" and added `EMBEDDER_USE_COREML` | `config.py:204-218`; `SERVICE_SPEC.md:315` |
| Face tracker | custom greedy IoU plus embedding (section 4), no Kalman | `presence.py:1336-1684` |
| Object detector | YOLO-World-v2 `models/yolo_world.onnx`, vocabulary baked at build (`scripts/build_yolo_world.py`, sidecar `.classes.json`), imgsz from sidecar (default 640), score `0.35`, class-aware NMS `0.45`; `person` ignored on ingest; aliases `laptop`/`monitor` -> `screen`, `water_bottle` -> `bottle` | `config.py:75-88`; `object_detector.py:31-250`; `room_model.py:311-353` |
| Object encoder | DINOv2-small `models/object_encoder.onnx`, 224 input, 384-d, CPU EP ("DINOv2-small partitions to 64 CoreML segments") | `config.py:90-98`; `object_encoder.py:79-97` |
| Pose | yolov8n-pose `models/yolov8n-pose.onnx`, 640 letterbox, conf `0.45`, up to 3 persons, NMS 0.5; **off by default** | `config.py:100-118`; `pose_detector.py:21-126` |
| Depth | Depth Anything V2 Small `models/depth_anything_v2s_266x476.onnx` CPU 2 threads ("~155 ms / ~300 MB on the M2"), or a metric `.mlpackage` on CoreML GPU ("~310 ms for the ViT-B @518x924"); **off by default**; foreground `< 0.30` = background, 2 samples, EMA 0.5, stale 90 s, move 0.25 diag | `config.py:154-173`; `depth_estimator.py:10-20`, `58-90` |
| Camera motion | OpenCV sparse LK, 50 grid points, 80 px margin | `presence.py:3204-3266` |
| Robot-side (body) trackers | MediaPipe (code default, no 5-pt landmarks), YuNet (~20 ms at 320x180, 2 threads), Coral `yolov8n-face_320_edgetpu.tflite` full-frame (~18 fps, score 0.4, IoU 0.5) | `robot/src/rrrobot/config.py:117-140`; `coral/sidecar.py:1-30`; `vision/yunet_tracker.py:1-20`; `vision/mediapipe_tracker.py:1-13` |

## 12. Gaze feedback path

Today the body **pulls** faces from the service; nothing is pushed to it. There is no gaze
frame in `docs/contracts/body-protocol-v1.md`: sections 3 and 4 list `chat.send`,
`chat.abort`, `chat.overheard`, `chat.bind` up and twelve frames down, none carrying a face
or a head target. The plan's `gaze` frame at 10 to 15 Hz is new work.

| item | value | source |
|---|---|---|
| Feed | `GET :18791/faces.json` from the daemon's debug HTTP server, rebuilt per tick from live tracks (`misses == 0`) | `debug_http.py:6`, `17`, `894-935`; `robot/docs/wide-face-integration.md:33-50` |
| Fields | `ts`, `camera` (`new`/`unchanged`/`error`), `frame{w,h}` of the decoded JPEG, `faces[{track_id, status, label, pid, attentive, bbox[x,y,w,h] px, landmarks 5x[x,y] px}]` | `debug_http.py:911-935` |
| Body poll | `FACE_WIDE_POLL_HZ = 4.0`, 1.0 s timeout, bearer header optional; pixels normalized by `frame`; snapshot stale after `1.5 s` | `robot/src/rrrobot/config.py:175-185`; `wide_face_client.py:102-154`, `170-182`; `main.py:775-776` |
| Selection | active `[LOOK:<label|track_id|pid>]` (TTL 2.0 s) > sticky current track > largest bbox | `wide_attention.py:35-41`, `149-235` |
| What reaches the tracker | `CmdAttendFace(bbox_norm, track_id)` resent every poll; hint usable for 2.0 s; a different `track_id` drops the local lock | `main.py:783-789`; `vision_bridge.py:438-459`; `vision_subprocess.py:138-142`, `649-676` |
| Latency claim | "stale by roughly 0.3–1 s relative to the live camera … it must never drive the fine tracking servo" | `wide-face-integration.md:52-55` |
| Body's own loop without a feed | 25 Hz tick, inference ~12-15 Hz on 320-wide frames; locked: ROI crop `2.4x` face, min side 110, snapped to 32 px (~17 ms); acquiring with no hint: full frame (~53 ms) throttled to 5 Hz; primary needs 3 hits at conf `>= 0.60`; local `FaceTracker` IoU 0.15, 1.5 s grace, centre-distance fallback 4 face widths | `camera_worker.py:57`, `113`, `473`; `vision_subprocess.py:70-135`; `config.py:151`; `vision/face_tracker.py:99-136` |
| Head command | `EvtFaceDetected` eye centre -> `look_at_image` (K from 98° HFOV) -> `AttentionTarget` with a smoothstep acquire ramp -> the spring voices | `camera_worker.py:1565-1724`; `_camera_override.py:130-207` |
| Reverse channel | the body pulls `GET /object_bearing?ref=` (no `/attention` prefix; corrected 2026-09-12 from the deployed Pi's installed bytes, `debug_http.py:170`, after this row's transcription would have 404'd every `[LOOK:object]` into a silent debug log) and `/attention/refresh_target?long=` (`debug_http.py:172`) for `[LOOK:object]` and idle glances; `refresh_target` picks the most overdue entity by age over horizon (people 30 s, objects 120 s), skips anything inside a 4 s in-view grace, and reads `attentive` nowhere; yaw envelope 60°, explore ±120° in 12 buckets | `debug_http.py:447-480`; `room_model.py:95-99`, `1411-1517`; `camera_worker.py:606-625` |
| Other consumers of the feed | DoA-to-face speaker naming (stale 1.5 s) and the ASD mouth binder (`ASD_BBOX_FRESH_S 0.40`, "p90 of faces.json staleness") | `main.py:601-613`; `config.py:584-593` |
| Differences from the contract | pull vs push; pixels of a variable frame vs the plan's head-frame target; no rate or freshness field; auth is a grace-listed open path (`DEBUG_HTTP_OPEN_PATHS`) | `debug_http.py:6-8`, `58-60` |

## 13. Room model writes

Every write is an atomic tmp-then-rename. The rewrite's brain reads `state.room_now` and
`entities` through `docs/contracts/store.md`; the mapping column says what today's file
lacks against that contract.

| file | cadence | fields | source | store mapping |
|---|---|---|---|---|
| `state/room_now.json` | every 20 s wall clock, heartbeat even if unchanged | `ts` (epoch), `camera_ok` (`dark_s < 15`), `camera_dark_s`, `objects[]` (admitted classes), `people[]` (known names), `unknown_count` | `presence.py:3170-3200` | `state.room_now` needs ISO `ts`, `people` as an int, `unknowns`, `last_present_ts` (absent today), `gaze` (lives in `present_set.json`), `names` (today's `people`) |
| `state/present_set.json` | every tick, only with `PRESENCE_MULTIPERSON` (default off) | `ts`, `known[]`, `unknown_count`, `gaze{ident:{at_robot, last_at_robot_ts}}` from pose `at_robot`/`gaze_raw`; memory pruned at 300 s | `presence.py:3139-3167`; `config.py:119-123` | the floor gate's `gaze` map; note it needs pose on |
| `state/presence.json` | every tick | `updated_at` ISO, `identity_states{name: present|uncertain}`, `persons[]` (pid, dwell_s, crop_count, prototypes, live, live_track_ids, eligible, wake_fired, last_seen_age_s), `tracks[]` (track_id, status, identity, pid, confidence, first_seen, seconds_present, misses, needs_more_samples, attentive) | `presence.py:1709-1734`, `3093-3110`; `persons.py:435-454` | `entities` rows of kind `person`, source `head` |
| `ROOM.md` | every tick when changed | section 9 | `presence.py:3119-3131` | a rendered view, never read back |
| Person entity (in memory) | per sighting | `track_id, identity, status, confidence, attentive, gaze, first_seen, last_seen, present_duration_s, persistence, sightings, pose_state, pose_activity_text, pose_updated_at, distance_m (EMA 0.5, restart after 10 s), azimuth_rad, elevation_rad, bearing_conf, bearing_n, last_bearing_ts`; snapshot adds `last_seen_age_s`, `pose_age_s` | `room_model.py:137-198`, `711-736`, `1547-1560` | `entities.pose` is a map pose; today's bearing is robot-relative and stationary-only |
| Object entity (in memory) | per detection frame | `object_id, class_label, first/last_seen_ts, last_bbox, last_score (max), sightings_count, persistence, head_positions_since_seen, admitted, characterized, last_cell, instance_id, foregroundness, fg_samples, fg_bbox, fg_updated_at, fg_head_pos, distance_m, azimuth_rad, elevation_rad, bearing_conf, bearing_n, last_bearing_ts`; bearing overwritten, no EMA | `room_model.py:201-283` | `entities` kind `object`, `confidence` = persistence |
| Freshness stamps | `snapshot()["now"]` is the **frame** clock and freezes when the camera dies; folds use wall clock | `presence.py:3135-3137`; `room_renderer.py:353-355` | measure freshness from `ts`, never from `updated_at` (`store.md`) |
| `state/identity_last_seen.json` | 30 s throttle, immediate on departure | `{name: epoch}` | `presence.py:304`, `2990-3003` | a `people` fact, not a store row |
| `state/persons.json` | every 60 s consolidate pass and on stop | `{version, persons[Person.to_json]}` incl. 512-d prototypes | `persons.py:139-151`, `457-468` | `embeddings` or a perception-owned file |
| `state/room_characterizations.json` | 30 s debounce | `{version, entries{class:{text, ts}}}` | `room_model.py:1184-1188` | `state` row |
| `state/object_gallery/` | flush 30 s, evict unseen 7 d hourly | per-class instance embeddings and descriptions | `presence.py:137-144`, `2976-2987` | perception-owned |
| `state/pose.json` | per pose cycle (<= 4 Hz) | `ts`, `people[{identity, score, state{gaze,posture,hands,engagement}, gaze_target, activity, distance_m, keypoints 17x[x,y,c]}]`, `events[]` | `pose_worker.py:838-846`, `928-934` | no robot-side reader today (`robot/src` mentions `pose.json` only in a comment) |
| `state/person_events.jsonl` | on notable events | `{ts, action, identity, target, confidence}`; `arrived`/`left` for known people only | `enrichment_worker.py:316-329`, `340-372`; `pose_worker.py:685-698` | `ledger` rows, source `perception` |
| `state/engagement.json` | every loop iteration | `deep_focus|available|receptive` plus signals | `engagement.py:1-16`; `presence.py:3505-3522` | mind rules |
| `state/embeddings.jsonl` | every 4th tick, rotate at 200 MB | every detected face's embedding, label, pid, pose metrics | `presence.py:476-484`, `2878-2899` | drop after θ is tuned ("~1.2 GB/day at full rate") |
| `state/face-crops/<name>|anon/<pid>/` | per crop gate | JPEG q90 + `.meta.json` (brightness, landmarks, yaw_ratio, eye_angle_deg) + `.npy`, cap 100 per dir | `presence.py:374-378`, `2499-2585`, `974-1126` | perception-owned |

## 14. Dropped by the plan (`REWRITE-PLAN.md` 6.3)

- **YuNet**: `detector.py:127-197`; it is still the **code default** (`config.py:38`), selected
  away only by `.env`.
- **The 1920 SCRFD variant**: `service/tools/make_scrfd_hires.py` (2026-06-27 `59c81d6`),
  "1920→~93ms on the Mac's CoreML"; the robot's JPEG branch was sized to it ("1920x1080 …
  matches the wide-face SCRFD-1920 input", `daemon_main.py:226-227`). Whether the live `.env`
  points at 1280 or 1920 is not in the repo.
- **The CoreML depth path**: `depth_estimator.py:13-15`, `64-72` (`.mlpackage` via coremltools,
  `DEPTH_COMPUTE_UNITS`), `service/tools/coremlify_depth_metric.py`.
- **The semantic keyword stoplists**: `pose_worker.py:47-60` (`FURNITURE_WORDS`, `DECOR_WORDS`,
  `FOOD_WORDS`) and `_is_background_class` (`174-178`).
- **The debug HTTP server**: `debug_http.py` (959 lines, 20 endpoints listed at `12-30`), port
  `PRESENCE_DEBUG_HTTP_PORT`. Note it also serves `faces.json`, `/frame/latest.jpg` (the SEV
  detector's camera) and the two `/attention/*` bearing routes; dropping it drops the gaze feed
  unless section 12's frame replaces it.
- **FRS as a separate HTTP service**: `main.py:128-275` (`/health`, `/identify`, `/enroll/{name}`,
  `/embed`, `/gallery`, `DELETE /gallery/{name}`, port 18790). The daemon inlined identify in
  2026-05 (`SERVICE_SPEC.md:316`) and now calls FRS only for `/embed` in `cull_dir` and `/enroll`
  in the adopt handshake (`presence.py:1058`, `2493`).
- **`config.py.pre-rewrite`**: 44 lines, present at `service/app/config.py.pre-rewrite`.
- **Both plists and the stale systemd unit**: `service/presence-daemon.plist`,
  `service/face-recognition.plist`, `service/face-recognition.service` (paths under
  `/home/administrator/face-recognition-service`, a host that no longer exists).

## 15. Caveats

1. **`presence.py`'s docstring is three generations stale**: "runs YuNet locally, batch-identifies
   detected faces against the local FRS … Runs at ~1 Hz. Single-threaded" (`presence.py:1-14`).
   The code runs SCRFD if configured, identifies inline, ticks at 4 Hz, and has eight threads.
2. **Which detector and which embedder provider run is not readable from the repo.**
   `DETECTOR` defaults to `yunet` with a comment recommending `scrfd` (`config.py:35-38`); the
   embedder defaults to CPU with a "10× slower on CoreML" comment (`config.py:204-209`) that
   `SERVICE_SPEC.md:315` contradicts (CoreML "~4 ms" after the PReLU rewrite). The latency table
   in `SERVICE_SPEC.md:242-252` assumes SCRFD-1280 on CoreML.
3. **Two frame sizes.** `MIN_FACE_PIXELS` is documented "at 2304x1296 source" (`presence.py:348`),
   `faces.json`'s docstring says 2304x1296 (`debug_http.py:901`), and `SERVICE_SPEC.md:245` says
   "JPEG decode at 2304×1296"; the daemon's hardware JPEG branch serves 1920x1080
   (`daemon_main.py:229-230`) behind a master switch (`233-236`). A 140 px floor means a different
   physical face size on each path.
4. **People do not ramp.** The plan's "+0.25 per sighting" and "forget below 0.10" are object
   rules; a person is set to 1.0 on every sighting and forgotten at 0.05 after 60 s
   (section 1).
5. **The attention flag has no prompt consumer.** ROOM.md omits it on purpose
   (`room_renderer.py:88-91`), `person.attentive_flip` is not in `USEFUL_EVENT_TYPES` and the
   enrichment worker ignores it (`enrichment_worker.py:333`). The floor gate's gaze comes from the
   pose worker's `at_robot` (±10°, exit debounce 1.2 s, `pose_state.py:37-58`), which is off by
   default (`config.py:104`), so `present_set.json.gaze` is empty in the default configuration.
6. **`person.enter` VLM characterizations go to a log line only** (`enrichment_worker.py:841-846`:
   "Person characterizations don't have a structured 'attach' method yet").
7. **`attach_scene_what_changed` and `SceneContext.what_changed_text` are dead**: the producer
   was deleted (review 4.3, `room_model.py:298-300`) and the Changes line removed 2026-06-20
   (`room_renderer.py:618-626`). The snapshot still carries the fields.
8. **A 304 streak looks like presence.** The unchanged branch never ages tracks or ticks the room
   model (`presence.py:2663-2667`), and `camera_ok` only counts fetch failures (`545-551`); a
   camera that freezes on one frame keeps everyone present until the fetch errors.
9. **`IOU_MATCH`'s reason cites "500 ms ticks"** (`presence.py:352-353`); the tick is 250 ms.
10. **The embedding-merge history "cap" is a no-op**: the slice at `presence.py:1677` keeps the whole
    concatenation.
11. **`_ATTEND_HINT_MAX_AGE_S`'s comment says main resends "every ~250 ms"** (`vision_subprocess.py:138`),
    which only holds at the default 4 Hz poll.
12. **`wide-face-integration.md:33` says `faces.json` is unauthenticated**; `debug_http.py:3-8` says
    bearer-gated with `faces.json` on a grace list "until its next deploy".
13. **`ANON_THETA = 0.48` was never tuned**: "seed until a post-deploy tuning session posts the
    measured θ" (`persons.py:40-42`); the commit body scheduled the session "after ~1h" (2026-07-05)
    and `EMBEDDINGS_LOG_ENABLED` is still on by default (`presence.py:476-479`).
14. **Constants whose numeric value has no recorded reason** (mechanism is recorded in each case):
    `DEFAULT_OBJECT_SIGHTING_BOOST 0.25`, `DEFAULT_OBJECT_ADMIT_TH 0.35`, `DEFAULT_OBJECT_FORGET_TH 0.10`,
    `DEFAULT_OBJECT_LEAVE_HEAD_POSITIONS 2`, `DEFAULT_PERSON_FORGET_TH 0.05`, `DEFAULT_IN_VIEW_GRACE_S 4.0`,
    `object_match_iou 0.25`, `LABEL_AGREEMENT 0.7`, `LABEL_AGREEMENT_HOLD 0.5`, `LABEL_MIN_MEAN_CONF_HOLD 0.3`,
    `UNKNOWN_STABLE_SECONDS 3.0`, `MIN_BBOX_MOTION_PX 5.0`, `ATTENTION_YAW_MAX 0.35`, `ATTENTION_YAW_HYST 0.12`,
    `ASSIGN_ALPHA_IOU 0.4`, `ASSIGN_BETA_EMBEDDING 0.6`, `ASSIGN_COMBINED_THRESHOLD 0.3`, `IOU_MATCH 0.2`,
    `NEW_TRACK_NMS_IOU 0.4`, `TRACK_TTL_SECONDS 4.0`, `RESURRECT_WINDOW_SECONDS 30`, `RESURRECT_MIN_COS 0.40`,
    `IDENTITY_MERGE_WINDOW_SECONDS 300`, `EMBEDDING_MERGE_THRESHOLD 0.5`, `EMBEDDING_MERGE_GRAVEYARD_WINDOW 120`,
    `IDENTITY_LINGER_S 600`, `REGREET_AFTER_SECONDS 300`, `ANON_WAKE_DWELL_S 20` (which task 35 B.2 also made
    the banking floor, deliberately without giving it a second number), `PERSON_ENTER_STABLE_S 3.0` (**deleted**
    in task 35 B.1: the admission floor is `MINT_FRAMES`/`MINT_WINDOW_S`, named once, in `persons.py`),
    `PERSON_LEAVE_HOLD_S 12.0`, `PERSON_ENTER_REFRACTORY_S 600` ("Reuses the ~600s identity-linger horizon"),
    `DEFAULT_CHAR_CACHE_TTL_S 24 h`, `SCENE_GIST_MAX_AGE_S 180`, `MATCH_THRESHOLD 0.4`, `SCORE_TOPK 3`,
    `MINT_FRAMES 8`, `MINT_WINDOW_S 5.0`, `PROV_TTL_S 10`, `TTL_DAYS 14`, `DWELL_CONTINUOUS_GAP_S 5.0`,
    `ABSENT_RESET_S 3600`, `K_PROTOTYPES 12`, `CONSOLIDATE_MIN_PAIRS 3`, `BEARING_MIN_STABLE_S 0.3`,
    `BEARING_POSE_MAX_AGE_S 1.0`, `FACE_WIDE_POLL_HZ 4.0`, the 1.5 s stale window, the 2.0 s hint and LOOK TTLs.
15. **Two "attentive" definitions coexist**: the track's yaw-ratio flag (section 3) and the pose
    machine's `at_robot` (`pose_state.py:37-43`); `room_model.gaze` carries the first, `present_set.gaze`
    the second.

## Not found

- Any RTSP, H.264 or NVDEC path in `service/` (grep for `rtsp`, `h264`, `nvdec`, `gst` in
  `service/app` returns nothing; the only decoder is `cv2.imdecode`).
- Any push of a face or gaze target from perception to the body; the body polls (section 12).
- A `person` ramp; a viewpoint condition on `person.leave` (section 1).
- The live `.env` for `service/` (detector choice, SCRFD size and path, embedder provider,
  `PRESENCE_ENABLE_POSE`, `PRESENCE_MULTIPERSON`, `PRESENCE_ENABLE_DEPTH`, `FACE_WIDE_SERVICE_URL`,
  `PRESENCE_DEBUG_HTTP_PORT`) and the robot's `HEAD_TRACKER_TYPE` in use.
- A measured tick cadence on the current host after the 1920 re-export or the 1920x1080 JPEG branch;
  `SERVICE_SPEC.md:237-252` is the SCRFD-1280 CoreML table.
- A recorded date for `SERVICE_SPEC.md`'s latency table (the log around it says 2026-05).
- A body-side reader of `state/pose.json`; `POSE_PUBLISH_PATH`'s comment says "for the gaze layer"
  (`config.py:103`) but `robot/src` only mentions the file in `debug_api.py:455-456`.
- Every item of `REWRITE-PLAN.md` 6.3's keep list was found; nothing on that list is missing from
  the source.
