# Results 33: perception enabled, the Pi on the gaze feed, the console sees the room — gx10-1

Task `docs/tasks/33-perception-enabled.md`. Ryan's word, 2026-09-12 20:40Z:
*"beside re-measurement, let's continue with the phase."*

## Part A.1 — task 31 Part E's four gates

### Gate (a) — the deployed tick names its stages and its runtime: PASSES

`ledger` **33769**, 2026-09-12T19:02:43.125Z, from a start through the deployed
entry point with the unit's own launch line:

    stages    ["detect","identify","assign","update","objects","room","faces_feed"]
    detector  tensorrt      embedder  tensorrt      decoder  nvimgcodec

**Seven stages, not six** — `objects` joined at task 31 Part D. Nothing fell back
to CPU; `runtime_attempts` reads `["tensorrt: ok (11.3.0.99)"]` on all three.

**Why this gate exists:** the deployed entry point had been building the tick with
**no stages at all**, so the unit would have published `n_present: 0` for a room
with people in it and looked healthy (task 31 Part E). Every detector figure
before 2026-09-12T03:12Z came from bench smoke scripts assembling the pipeline by
hand. The gate is met only by a row from a deployed start, and this is one.

### Gate (b) — the render never instructs the question, and names known people: PASSES

Live at **19:15:08Z**, against the live store:

    Seen 1 s ago. Ryan is here.
    - Ryan (person), seen 1 s ago

The standing `"1 person (0 known, 1 unidentified)"` tally is gone. **That tally is
what made the robot ask Ryan his name on every turn after he had answered it** —
nothing ever instructed it to ask; the count did the work of an instruction (task
32 Part C.2, and its revert check: restoring the old head fails five tests, first
on the tally assertion). `test_three_turns_from_a_stranger_never_re_ask_after_the_wake`
and `test_the_head_never_tells_the_model_to_do_anything` are green.

### Gate (c) — a perception restart with Ryan present produces no second greeting: NOT RUN

Needs him in frame with wakes armed, two minutes, once, on his presence. **The
offline half is proved** (task 32 A.2: a second process on a different monotonic
base loads the persisted ledger and mints no second wake, with three controls),
and the bank has survived five stop/start cycles tonight — **19 prototypes, and
`wake_fired` clearing only when the row is cleared between a stop and a start.**
The live half waits for him.

### Gate (d) — the dark-camera self-heal, armed on Ryan's word: RECORDED

**The brief said "the unit's env sets it". It did not, twice over:**
`~/.config/hexapod/perception.env` **did not exist** (the unit takes it with a
leading `-`, so it would have started anyway, self-heal unarmed and nothing
saying so), and `deploy/perception.env.example` ships
`PERCEPTION_ALLOW_APP_RESTART=0` **deliberately**, with its own reasoning above
the line:

> *"ARMS THE ONE REQUEST THIS PROCESS MAKES THAT CHANGES THE ROBOT. … IT SHIPS
> OFF. … Turn it on only on the deployed box, and only when you mean the robot's
> app to be restartable without a human."*

So this was not a gate to record but **a decision to put to Ryan**. Put to him at
21:24Z; **his answer at 21:28Z was "yes."** `~/.config/hexapod/perception.env` was
written from the example at 21:30Z, mode **600**, with
`PERCEPTION_ALLOW_APP_RESTART=1` and his word and the date beside the line.

**The bounds, which are what he agreed to:** after
`PERCEPTION_RESTART_AFTER_DARK_S` = **120 s** of *continuous* dark **with the
robot idle** (no run in flight, nothing speaking), the tick POSTs
`restart-current-app` **once**, records it in the ledger, and does not ask again
for `PERCEPTION_RESTART_COOLDOWN_S` = **3600 s**. A test run can never issue it
whatever the key says (`under_test()` blocks it unconditionally).

**Why it was armed — three camera outages, none self-healed:**

| when | how long | how it ended |
|---|---|---|
| 2026-09-11 | ~14 h dark | by hand, 23:02:42Z, in 51 s |
| 2026-09-12 12:06Z → 18:30Z | ~6 h | by hand, 18:35Z |
| — | — | both would have healed in 120 s with this set |

The second died **while the tick was stopped for task 31 Part D**, so no tick was
running to notice. **The self-heal only helps a robot whose tick is up**, which is
the argument for enabling the unit rather than running it by hand.

**And the restart POST returns nothing on success.** At 18:35Z it gave `http=000`
after a 20 s timeout and the camera was already back: **a restart that succeeds
cannot answer the request that caused it.** Read as a failure it would have been
retried.

### The gist is NOT configured, deliberately, and Part A.3 needs it

`gist.py:244-246` reads `PERCEPTION_GIST_URL/KEY/MODEL`, falling back to
`BRAIN_TIER_B_URL/KEY/MODEL` — which live in `brain.env`, **a file this unit does
not read**. So `build_stages` attaches no gist stage and records why
(`tick.py:845`). The two ways to close it are both decisions and neither was taken
without a word: **copy the three values here** (which duplicates a token into a
second file, and two copies of a secret is two things to rotate), or **add a
second `EnvironmentFile=` for `brain.env`** (no duplication, but it hands
perception every brain secret it has no business holding). Recorded in the env
file itself so the next reader meets it. **Part A.3's "what the gist cost speech"
cannot be measured until one is chosen.**

## Part D — the binder's blocker, read

**Verdict: the diarizer tag DOES NOT EXIST.** Nothing drops it and nothing
declines to send one it has — it is never manufactured.

**The deciding line is `brain/src/brain/gateway_voice/protocol.py:80-92`**, whose
own docstring says it: *"Contract 5.2, with the four diarization fields absent. …
`DIAR_ENABLED` is off in this build (no diarizer is wired at all)."* The `final`
frame is `{"type": "final", "text": text}` and nothing more.

**Universal, not a subset** — read-only over the live store:

    turns, source=voice, role=user:  n = 2327
      with_speaker = 0     with_epoch = 0
      2026-09-06T07:14:33Z .. 2026-09-12T20:21:59Z
    speaker_bindings:               0 rows

**Not one row in the store has ever carried a tag.**

**Where it stops, and what is already correct.** Hops 7–13 — the Pi's
`cortex_client`, its relay, `chat.send`, `body/server.py`, `_persist_user_turn`,
`label_for` — are **complete and correct**. The Pi already relays
`speaker`/`speaker_epoch` verbatim. **A tag placed on the `final` frame would
reach `turns.speaker` with no change on the Pi and no change in the body server.**

**The STT service can diarize and is not asked.** Over the gateway's own client
and key (never printed): `GET /v1/models` returns one model, capability
`transcription`, no diarizer; the unit's own record says no `--diar-model`; and
`bench/09/partB/STT-GATEWAY-HANDOFF.md:150` says *"No diarization. The contract's
`speaker` / `speaker_epoch` are null."* But the build reports `diarization` among
its features and `diar_streaming_sortformer_4spk-v2` is indexed and pullable.
**It is a loading and request decision, not a capability gap.**

**What would have to change, described and not built** (the fix is the next
brief's): load the diarizer on gx10-2's STT unit; ask for it in
`stt.py:380-388`'s `session.update`; carry it on `SttEvent`; mint an 8-hex
`speaker_epoch` per STT socket **and re-mint on the task 30 socket recycle**,
since speaker ids are call-local; and put **all four** diarization fields on
`final()` together, because contract 5.2's `dependentRequired` makes a partial set
invalid. **A second, latent stop must be fixed at the same time:**
`session.py:1696-1706`'s `submit_turn` hardcodes `speaker=None`, which is not on
today's path (that socket is `drive=0`) but would write NULL on every `drive=1`
socket even with a working diarizer.

**One stale document found:** `RRRobot/FACE_SPEAKER_BINDING.md:50` still claims
the diarizer is "already live on this host". The Pi's STT socket terminates at the
**brain** on `192.168.88.1:18800`, not at cortex, so none of that code runs.

**Task 32's relaxation was justified on this evidence and remains so:** route 2's
precondition was changed from "the speaker the binder ties to X" to "one attentive
person in view" precisely because the first can never be true on this robot.

## Owed by the next slice: the two-row person

Ryan is **two rows** in `entities`, and both truthfully display "Ryan":

    anon:450ed9   label "Ryan"   enrolled_by "conversation"   face_person_id 450ed9   12 prototypes
    id:Ryan       label "Ryan"   enrolled_by NULL             face_person_id NULL      0 prototypes

**This is migration 0011's design, not a bug:** enrolment **rekeys** `anon:<pid>`
to `id:<name>` and **does not delete**, which is exactly why 0011 declined a
UNIQUE index on `face_person_id` — one pid legitimately names two rows across
that seam, and a UNIQUE would have failed perception's write at the moment
enrolment succeeded (task 32 Part A.1, recorded before it could happen).

**The consequence a reader meets:** the obvious key, `id:Ryan`, shows **an empty
bank and no pid**; the whole 12-slot bank and the `enrolled_by` are on the
anonymous row. Part C's person page therefore joins the two on **pid and on
label** and says which it matched on, and the room page lists both rather than
deduplicating — **truthful and linked, rather than tidy and wrong.**

**The merge is owed by the next slice and was deliberately not done tonight.**
Merging means deciding which key survives, what happens to the prototypes'
`person_key`, and what a consumer holding the old key should see — a schema-level
decision, not a tidy-up, and not one to take at midnight after a live check.
