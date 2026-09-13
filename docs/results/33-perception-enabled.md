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

### Gate (c) — a perception restart with Ryan present produces no second greeting: PASSES (2026-09-12T22:04Z)

Ryan in frame, wakes armed, the tick stopped **by the PID it reports for itself**
and started again **with nothing cleared** — the whole point being that it should
remember:

    22:01:59Z  before   camera_ok true, people 1, unknowns 0, persons row 1,693 B
                        cursor enabled, baseline ledger id 35036
    22:02:1xZ  STOP     PID 3053089, verified gone by kill -0
    22:02:22Z  START    load: persons 5, prototypes 23, state_rows 5,
                        persons_without_state 0, WAKE_FIRED 1
                        gallery: people 1, vectors 12
    22:04:37Z  after    NEW dwell wakes since 35036:            0
                        wake_delivered with spoke=true:         0
                        camera_ok true, people 1, unknowns 0, names ["Ryan"]

**Zero second greetings across two minutes with him sitting in front of it.** The
reloaded ledger carried `wake_fired: 1`, which is the flag that does the work,
and **the gallery came back non-empty for the first time ever — one person,
twelve vectors.** Until tonight `load_gallery()` was called with no query
callable and the gallery was empty by construction (task 32 Part A.2), so a
restart could not have recognised anybody even if the rows had existed.

**He stayed rendered by name through the restart**: `names: ["Ryan"]` before and
after.

## Part A.2 — the unit enabled (2026-09-12T22:05Z)

    22:05:0xZ  the manual tick stopped by its own PID 3186752, verified gone
    22:05:1xZ  deploy/perception.service installed to ~/.config/systemd/user/,
               daemon-reload
    22:05:20Z  systemctl --user enable --now perception.service
               -> symlink into default.target.wants, MainPID 3187211,
                  active (running), UnitFileState ENABLED

**Its own `tick_started` row, `ledger` 35081, 22:05:20.460Z** — which is the gate,
because a row from a bench assembly proves nothing:

    stages         ["detect","identify","assign","update","objects","room","faces_feed"]
    detector       tensorrt        decoder   nvimgcodec
    restart_armed  1                          <- the self-heal, ARMED
    gallery        people 1, vectors 12
    load           wake_fired 1
    room_now       camera_ok true, n_present 1, names ["Ryan"]

**`restart_armed: 1` is the first time that flag has ever been true on this box.**
Every manual launch across tasks 31, 32 and 33 recorded `restart_armed: false`
with the reason; it is true now because Ryan said yes at 21:28Z and the env file
exists. **The camera can now heal itself after 120 s of dark with the robot idle,
without waking anybody.**

### Gate (c), as it was before it ran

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

**And the restart POST's return code carries no information about success —
which is NOT what I first wrote here, and the counter-example was in our own
results file.** At 18:35Z tonight it gave `http=000` after a 20 s timeout and the
camera was already back, and I generalised that into *"a restart that succeeds
cannot answer the request that caused it."* **That is wrong.** Results 30 line
724 records the same route, thirty-six hours earlier:

    2026-09-11 23:02:42Z   POST .../api/apps/restart-current-app
                           -> HTTP 200, {"state":"starting"}

**Both calls succeeded. One answered, one did not.** So the rule is narrower and
duller than the one I reached for: **the POST's status tells you nothing either
way, and the only thing that does is `current-app-status` reaching `running`.**
`http=000` must not be read as failure — and `200` must not be read as proof.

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

## Part B — the Pi on the gaze feed: the procedure, and whose hands it is in

**Nothing on the robot was changed.** This part is the written change and the
evidence for who may run it.

**Verdict: `make robot-deploy` DOES carry the Pi's config — and it is still not
the way to make this change.** The brief's fork ("either Ryan runs it or, if the
deploy path carries the Pi's config, gx10-1 runs it") assumed those were the same
question. They are not: the deploy path carries the *key*, but there is no
config-only path through it, and two of the steps it always takes are Ryan's by
standing rule. **The change is his to make by hand, and the procedure below is
for him.**

### The feed, measured at the address the Pi would use, tonight

    GET http://192.168.88.1:18792/api/perception/faces.json     -> 200 in 2.1 ms
    x-faces-age-s: 0.017      cache-control: no-store
    {"ts":…,"camera":"new","frame":{"w":1920,"h":1080},
     "faces":[{"track_id":"beafb8","status":"known","label":"Ryan","pid":"450ed9",…}]}

Bearer gated (`CONSOLE_TOKEN`, `console/api.py:342-353`), served from the
head-link address because `BRAIN_HOST` names it (`127.0.0.1,10.0.0.44,
192.168.88.1`). **The document the Pi's deployed parser expects, with the
enrolment bank's name already on it** — `track_id` is 6 hex, which is what
`core_tools._TRACK_ID_RE` uses to tell a track id from a name, and
`wide_attention.select` filters on nothing else (`:149-200`).

### Does the deploy path carry it? Yes — the evidence

| step | file | what it does |
|---|---|---|
| `make robot-deploy` | `Makefile:91-92` | `python3 body/deploy/robot_deploy.py` |
| the env is this tool's, not the script's | `robot_deploy.py:15-18` | `-SkipEnv` is **always** passed; the `.env` is written here as *the pulled robot file plus `body/env/overrides.env` applied key by key* |
| the merge | `robot_deploy.py:297-303`, `_common.py:286+` | an active `KEY=` line is rewritten in place; an absent key is appended |
| the write | `robot_deploy.py:344-346` | `scp` to `<apps_venv>/lib/python3.12/.env`, `chmod 600` |

So two lines in `body/env/overrides.env` would reach the Pi. **Carried, without
question.** And the secret half is already solved in that path:
`FACE_WIDE_SERVICE_TOKEN=@secret:FACE_WIDE_SERVICE_TOKEN` in the tracked file,
resolved at deploy time from `~/.config/hexapod/robot-secrets.env` (0600) and
masked in every line the tooling prints (`_common.py:70-72`, `183-234`,
`266-284`). A literal there is a hard refusal, not a warning.

### Why gx10-1 may not run it anyway — three blockers, any one of them decisive

1. **Sudo on the Reachy.** `robot_deploy.py:322` and `:357` run
   `ssh … 'sudo -n systemctl restart reachy-mini-daemon'`, and the script it
   drives runs `sudo -n setcap` at `deploy_to_robot_mac.sh:298`. Ryan's rule:
   anything under sudo on the Reachy is his.
2. **It writes into `~/Repos/RRRobot`, which is read-and-cite-only.**
   `deploy_to_robot_mac.sh:167-171` *"Bumping patch version in pyproject.toml"*
   on **every** run. The clone is on `hexapod/tts-driven` @ `487a4db` with
   `robot/pyproject.toml` already modified from the 2026-09-07 deploy; a run
   would modify it again and build a wheel from Ryan's uncommitted tree.
3. **There is no config-only run.** The script call is unconditional
   (`robot_deploy.py:286-290`); `--build-only` stops *before* the robot entirely.
   Every flag that exists skips a side effect (EOU, PIDs, camera mode, Coral,
   setcap) — **none skips the wheel build and install.** A two-key change would
   rebuild and reinstall the app to deliver two lines.

The repository does hold one sudo-free write-to-the-Pi path —
`robot_rollback.py:100-101`, `156-163`: `--env-only --skip-daemon-restart
--skip-start-app` scps an `.env` and does nothing else. **But it only ever
restores a file from `body/env/history/`.** There is no forward-direction target.
It is step 6 below, the way back — not the way there.

### The way back, written before anything changes

The Pi's live `.env`, read read-only at 2026-09-12, `/venvs/apps_venv/lib/python3.12/.env`:

| line | key | value now |
|---|---|---|
| 105 | `FACE_WIDE_SERVICE_URL` | `http://10.0.0.6:18791/faces.json` |
| 106 | `FACE_WIDE_SERVICE_TOKEN` | `<masked:48 chars>` — the old FRS token, **not** `CONSOLE_TOKEN` (43) |
| 107 | `#FACE_WIDE_POLL_HZ=4.0` | commented out; the code default 4.0 stands (`config.py:188`) |

**And the record is provably current, which is the part that usually is not.**
Three files are byte-identical —

    1e030221e9f31bf234a64ef7f412edc127aefa7fd0aeca48c985ec42747f123c
      body/env/robot.env          (the pull, 2026-09-07T21:19Z)
      body/env/merged.env         (what was written)
      pollen@10.0.0.43:/venvs/apps_venv/lib/python3.12/.env   (live now)

— so **nothing has been hand-edited on the Pi since the last deploy**, and the
restore artefact already exists on disk as
`body/env/history/20260907T211956Z-deploy.env`.

### The procedure

**1. Re-prove the way back at the moment of the change** (the table above goes
stale the instant anyone edits the Pi):

    make robot-pull-env          # read-only on the Pi; writes body/env/robot.env
                                 # + body/env/history/<UTC>-pull.env, masked diff

**2. The URL.** `FACE_WIDE_SERVICE_URL=http://192.168.88.1:18792/api/perception/faces.json`
— the head link, port 18792 (`BRAIN_PORT`), the console's `/api` prefix, and it
**must end in `/faces.json`**: `core_tools` and `audio_coordinator` derive the
reverse channel by stripping exactly that suffix (see "what it costs" below).

**3. The token, and how it reaches the Pi without being printed.** Its source is
`CONSOLE_TOKEN` in `~/.config/hexapod/brain.env` on gx10-1 (0600, 43 chars) —
the same one bearer the whole console API takes. It travels on **stdin**, never
in a terminal, a file, an argv (visible in `ps` on the Pi) or a shell history:

    awk -F= '/^CONSOLE_TOKEN=/{print $2}' ~/.config/hexapod/brain.env \
      | ssh -i ~/.ssh/id_ed25519 pollen@10.0.0.43 'set -e
          IFS= read -r TOK
          E=/venvs/apps_venv/lib/python3.12/.env
          cp -p "$E" "$E.bak-t33B-$(date -u +%Y%m%dT%H%M%SZ)"
          umask 077; T=$(mktemp "$(dirname "$E")/.env.t33B.XXXXXX")
          while IFS= read -r l || [ -n "$l" ]; do case "$l" in
            FACE_WIDE_SERVICE_URL=*)   printf "%s\n" "FACE_WIDE_SERVICE_URL=http://192.168.88.1:18792/api/perception/faces.json" ;;
            FACE_WIDE_SERVICE_TOKEN=*) printf "%s\n" "FACE_WIDE_SERVICE_TOKEN=$TOK" ;;
            *) printf "%s\n" "$l" ;; esac
          done < "$E" > "$T"
          chmod 600 "$T" && mv "$T" "$E"
          grep -n "^FACE_WIDE_SERVICE_URL=" "$E"
          awk -F= "/^FACE_WIDE_SERVICE_TOKEN=/{print \"token length\", length(\$2)}" "$E"'

A line-for-line rewrite and not `sed -i`, because the replacement is a
credential: `sed`'s `&` and `\1` are live in the replacement text and `/` would
need escaping. The only thing it prints about the token is **43**, which is the
check: it must equal `awk -F= '/^CONSOLE_TOKEN=/{print length($2)}'
~/.config/hexapod/brain.env` and must no longer be 48.

**4. The restart, through the daemon's route** — no `systemctl`, no sudo:

    curl -m 25 -X POST http://192.168.88.2:8000/api/apps/restart-current-app
    curl -s     http://192.168.88.2:8000/api/apps/current-app-status   # until "running"

**The POST's own status code carries no information and must not be read as
one.** It answered `200 {"state":"starting"}` at 2026-09-11T23:02:42Z (results 30
`:724`) and `http=000` after a 20 s timeout at 2026-09-12T18:35Z (Part A above) —
**the same route, both outcomes, both successes.** The verification is
`current-app-status` reaching `running`, and nothing else. Do not POST twice.

**5. Prove the poll** from gx10-1 — read-only, and it has to be indirect because
the brain runs `access_log=False` (`app.py:2988-2993`, `3039-3044`):

    ss -tn state established '( sport = :18792 )' | grep 192.168.88.2

`httpx` keeps the connection, so one established socket from the Pi is the poll.

**6. The way back, executable and sudo-free:**

    make robot-rollback ARGS="--env-only --skip-daemon-restart --skip-start-app \
        --env body/env/history/20260907T211956Z-deploy.env"
    # then step 4 again

or, equivalently and by hand, `mv` the `.env.bak-t33B-*` step 3 left beside it.

**7. Make it survive the next deploy.** A hand edit lives on the Pi only until a
deploy runs from a stale pull: `robot_deploy.py:251-254` requires *a* pull, not a
*fresh* one. So after step 4, either run `make robot-pull-env` again (the edit
then rides through the merge untouched) or add to `body/env/overrides.env`:

    FACE_WIDE_SERVICE_URL=http://192.168.88.1:18792/api/perception/faces.json
    FACE_WIDE_SERVICE_TOKEN=@secret:FACE_WIDE_SERVICE_TOKEN

with the value appended once to `~/.config/hexapod/robot-secrets.env` (0600,
which today defines only `REACHYD_TOKEN`) by the same never-printed route:

    umask 077; awk -F= '/^CONSOLE_TOKEN=/{print "FACE_WIDE_SERVICE_TOKEN=" $2}' \
      ~/.config/hexapod/brain.env >> ~/.config/hexapod/robot-secrets.env

**Neither file was edited tonight.** Staging the override would put the change on
the next deploy whether or not anyone decided to make it.

### What the change costs: the reverse channel goes silent

`[LOOK:<object>]` and the idle glance derive their URLs from
`FACE_WIDE_SERVICE_URL` by swapping the `/faces.json` suffix —
`core_tools.py:265-276` (`base + "/object_bearing"`) and
`audio_coordinator.py:616-632` (`base + "/attention/refresh_target"`). **The
console API serves neither**; its only `/perception` routes are `frame`, `room`,
`person`, `faults`, `gallery`, `enroll` and `faces.json`
(`console/api.py:1080-1256`). Both consumers fail at `logger.debug` on a Pi
**whose log goes nowhere**, so after the change `[LOOK:<object>]` silently falls
through to the person path and the idle-refresh loop silently skips every cycle.

**And this is a working feature, not a dead one:** `10.0.0.6:18791` answered
tonight — `401` to an unauthenticated GET on `/faces.json`,
`/object_bearing` and `/attention/refresh_target` alike, 4.2 ms away, 0 % loss.
The old service is up and the Pi holds its token. **Say this in the announcement:
the trade is a fresher, enrolment-aware face feed for the object bearings.**
Repointing also does not stop the old service polling the Pi's camera; it keeps
its 4 Hz `/camera/latest.jpg` load on the Pi until someone stops it, which is on
a box that is not ours.

One correction to the rules while it is in view: `docs/rules/perception.md`
section 12 names the reverse routes `/attention/object_bearing` and
`/attention/refresh_target`. The service dispatches `/object_bearing` at
`debug_http.py:170` and `/attention/refresh_target` at `:172` — **only the second
carries the `/attention` prefix.**

### The gate's measurement: half of it cannot be taken the way the brief says

**The Pi reports neither a hint rate nor a staleness, and has no journal to
report them in.**

| what was asked | what exists |
|---|---|
| "the hint rate … it reports" | `WideFaceClient` logs a start line (`url`, Hz) at `:204-206`, a failure line at the 1st error and every 40th (`:239-251`), a recovery line (`:262-265`). **Nothing per poll, ever.** |
| "the staleness it reports" | staleness is computed and thrown away: `snap.is_stale(now, 1.5)` decides hint-or-clear in `main.py:772-783` and is never logged or exported |
| "from the Pi's journal (read-only)" | results 30 `:718` (the 14-hour dark camera) and results 31 `:176`: *"The Pi writes no log and `journalctl _PID=<app>` has no entries"* — its stdout is captured nowhere readable as `pollen` — **CORRECTED 2026-09-13: it is in the system journal under `daemon_launcher.sh[13629]`; `_PID=<app>` is empty because the app is a child. The substitute below was therefore unnecessary.** |

What *can* be recorded, and what the measurement should therefore be: the
established socket of step 5 — the poll is happening at all. Even the client's
failure lines are unreachable, since they go to the same vanished stdout. So
**the feed's own freshness must be sampled independently at 4 Hz from gx10-1**:
the brain keeps no access log, so the age the Pi's own poll saw is recorded
nowhere on either side of the link. The
two pollers are unsynchronised, which is exactly what makes an independent 4 Hz
sample an unbiased estimate of the age the Pi sees rather than a proxy for it.
Then the head's behaviour on a recorded sequence — the brief's own "otherwise".

**And the comparison has an answer before it is run, which should be stated so
the number is not mistaken for a verdict:** the feed arrives at 4 Hz / 250 ms
and seeds the *acquire* ROI only, for 2.0 s (`vision_subprocess.py:137-142`,
`:649-676`). It cannot beat — and is not competing with — the locked local loop
at ~17 ms. What it can replace is the **~53 ms full-frame cold acquire throttled
to 5 Hz**, and it brings an identity the Pi cannot compute. So *better* can only
mean faster reacquisition and a name; *worse* would mean **lost locks**, because
a changed `track_id` deliberately drops the local lock to re-acquire
(`vision_subprocess.py:655-676`). That is the thing to watch on the recorded
sequence, and it is the failure mode the plan's 6.3 fallback exists for.

**Not measured tonight: the change was not made.**

### Part B.3 — out of scope, and said so

The pushed `gaze` frame at 10–15 Hz and the head hold are **Phase 5's**. Today
the body pulls and nothing is pushed; `docs/contracts/body-protocol-v1.md` has no
frame carrying a face or a head target (rules 12, first paragraph). Nothing in
this slice proposes one.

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

## Part B — delegated by Ryan, and deferred anyway

**Ryan, 2026-09-12 22:10Z, relayed:** *"You can make the Pi change at your
discretion, I'm not needed."*

**It was not made, and the reason is not caution.** He gave that discretion
**before anyone told him what the change costs.** Pointing the Pi at
`/api/perception/faces.json` silences the reverse channel: `[LOOK:<object>]` and
the idle glance derive their URLs by **stripping `/faces.json`**
(`core_tools.py:265-276`, `audio_coordinator.py:616-632`), and the console API
serves **neither** route. Both would fail at `logger.debug` on a Pi whose log goes
nowhere — so the feature would not break loudly, it would **stop working
silently**. The old service at `10.0.0.6:18791` is up and answering right now.

**Discretion is not consent to a cost he was not shown.** The switch waits for
the two reverse-channel routes to exist on the console API from perception's room
model, which is task 34's first item; then the trade is free and no word is
needed for it.

The seven-step procedure above stands unchanged and is ready to run on that day.

## The committed token

`~/Repos/RRRobot/robot/.env.cleanup-bak` is tracked in git (`d974a34`,
2026-07-07), mode 664, and holds literal secrets including a
`FACE_WIDE_SERVICE_TOKEN`. Found read-only while establishing where the Pi's
token comes from; **not touched, not printed, not copied** — it is Ryan's repo and
read-and-cite-only. **Put to him at 22:05Z; his call, 22:10Z, is no action.**
Recorded here because a token in git history is not removed by deleting the file,
and the record should say that the decision was made rather than that the finding
was missed.

## Part E.1 — the measurement debt, and the hole it opened (2026-09-12T22:26Z)

**Recorded 2026-09-13T06:05Z. The work landed at `e43a164` and was never written
into a results file** — which is why it read as owed. **The commit is not the
record; this is.**

**One run, 21 repeats, 22:14:12Z–22:26:52Z**, shipped working tree, behind the
quiet gate (60 s of silence on `reachy`, abort by PID if he speaks; it never
aborted — his last turn was 20:22:04Z and the baseline id was unchanged at the
end). Raw under `bench/33/gate/20260912T221411Z-n21/`.

    A vocative       21/21   route2 21, model 14, provisional row 8
    B claim          20/21   route2 20, model  5, provisional row 20
    C negative       21/21   extraction ran on 0, enrolment written on 0
    D already known  13/21   route2  0, model 13, extraction null 10

**D is 13/21 and nothing is concluded from it.** It sits below `1cf0c86`'s 19/21
and the earlier 2/5 was five attempts against a prompt that had since moved
twice. **A count, not a verdict.**

**Two things from the same run bear on reading D:** eleven of its 21 attempts
never ran a *name* extraction at all — they ran an **assent** extraction, because
the model had written a provisional on turn 1 and `5cf1d53` derives the stage
from the provisional row. Only ten were plain `no-name`. So the gate file's own
header claim that *"the extraction returned null on all 21"* was false and is
corrected. **B's single miss** is the model calling `enrol_face({"name":
"ryan"})` in **lowercase**; the person *was* enrolled provisionally, since
`_confirm` matches case-insensitively, and the gate's metric is exact-case. The
metric is left alone so the counts stay comparable.

### Fixture A's assertion, rewritten rather than deleted

It read:

    # Route 2 proposes and NEVER confirms: a label is a kept name and only
    # the model, on a later turn, may earn one.
    assert not found["labels"], found["labels"]

**True of route 2 as `8d817be` shipped it; false after fix 5 and `5cf1d53`.** It
is now `assert_label_was_earned(...)`, which checks four things rather than
forbidding one: every label is on `anon:<pid>`; every name is allowed; every
label has an `enrol_face.confirmed` ledger row behind it; and **every
confirmation had a proposal of that name on a DIFFERENT `run_id`.** Strictly
more permissive than what it replaced, so **no count moved because of it** — and
it bit for real: **A wrote a label on 13 of 21 attempts and held every time**,
where the old assertion would have failed 13.

**The stale assertion was in THREE fixtures, not one.** B and D carried it with
the same false premise; **B survived the 20:30Z run only because a propose and a
confirm happened to land in one run.**

### B's `anon` miss, kept as a finding — and it was a hole

**`anon` was refused by nothing.** Not `NAME_RE` (*"anon" is exactly as
name-shaped as "Ryan"*), not `is_robot_name`, not the tool's own filter. **The
only thing that stopped a permanent `label: "anon"` at 20:23:52Z was `_confirm`'s
same-run rule**, because the model happened to make both calls on one turn.

**What it would have cost:** `anon:<pid>` is the gallery's row, a non-empty label
there **is** an enrolment, and `arrival:anon` fullmatches `presence.NAME_RE` —
**so the robot would have greeted a person by the name of not knowing them.**

Closed in task 34 at `b01908b` and `fccd96e`: a placeholder set refused always,
the robot's own names and mishearings refused once and **accepted on insistence**
by the same person in the same session on a **later run**, both paths, each word
carrying the cost of listing it.

### Not run, and why

**The gate is ~210 Tier A calls** — 42 completions each for A, B and D, 21 for C,
plus 63 side extractions, over 12.7 minutes. **My earlier figure of ~32 was
wrong.** Budget a quiet window against 210.

**C.3's person sequences still wait on Ryan's head-hold choice**, unchanged.

---

## Part A.3: the first day's numbers, taken 2026-09-13 after 15:00Z

Owed since the unit was enabled. Read from the ledger rows and from
`~/.local/state/hexapod/log/perception.log`, over 2026-09-13T00:00Z to
21:09Z. **Five of six items; the sixth needs Ryan's voice.**

### A.3.0 The day was not one instance, and it had a five-hour hole

Four `tick_started` rows today, so five instances counting the one running at
midnight (`SELECT ts, event, ticks FROM ledger WHERE source='perception' AND
event IN ('tick_started','tick_stopped') AND ts>='2026-09-13T00:00:00Z'`):

    stopped 01:15:01.106Z after  91,000 ticks | started 01:15:03.335Z
    stopped 03:35:46.127Z after  67,521 ticks | started 03:35:48.141Z
    stopped 07:09:07.915Z after 102,356 ticks | started 07:13:16.069Z
    stopped 20:49:31.207Z after 246,187 ticks | started 20:52:19.888Z  <- task 35's window

The 22:02:23Z manual tick of 2026-09-12 is excluded and labelled, as before.
Two windows come off availability: the **248 s** recorder window, and the
**19,178.7 s** camera outage of 11:21:09.074Z to 16:40:47.734Z — the robot lost
power, and the Pi did not bring its app back by itself (results 35's Pi read).

`SELECT COUNT(*), SUM(window_s), SUM(ticks) FROM ledger WHERE
event='tick_summary' AND ts>='2026-09-13T00:00:00Z'` → **1,250 windows,
75,707.6 s covered (21.03 h), 459,984 ticks**.

### A.3.1 Tick cost, split by camera health because the fault dominates it

A windowed summary cannot yield a true day percentile, so what is reported is
the **distribution of the per-window figures**, which is what the rows hold.

| | windows | ticks | seconds | median of p50 | median of p95 | worst tick |
|---|---|---|---|---|---|---|
| camera healthy | 942 | 451,627 | 56,470.4 | **34.9 ms** | **51.0 ms** | 647.1 ms |
| camera faulted | 308 | 8,357 | 19,237.2 | 3014.6 ms | — | — |

**Zero camera-healthy windows exceeded Phase 4's 97 ms gate on p95** (`sum(1 for
r in ok if r[4] > 97.0)` → 0). Of the day's 1,250 windows, 303 had a p95 over
the gate and 308 had `camera_ok` false — the two sets are the same event. The
faulted windows' 3014.6 ms p50 is the fetch timeout, not the pipeline: with the
Pi off, `fetch` blocks for its 3 s and the tick's `total` carries it. **The gate
is met, and it is only meaningful over healthy windows**; reporting the day
undivided would have failed a gate the pipeline passed.

After task 35's window, on the repaired table: 480 ticks in 60.008 s, total p50
**32.967 ms**, p95 45.091 ms, faults all zero.

### A.3.2 Camera faults and the self-heal

Three fault episodes today, by a gap>60 s grouping over `event='camera_fault'`:
20.2 s at 00:34:46.846Z, 20.3 s at 02:50:01.466Z, and the outage — 1,538 rows,
11:21:25.702Z to 16:40:42.325Z, max `consecutive` 7,868. Three
`camera_recovered` rows match them.

**The self-heal never fired, and could not have.** Every one of the 1,538 rows
is `state=error` with `dark_s 0.0` and `http_status null`
(`TimeoutError: timed out`, then `ConnectionRefusedError`), and
`AppRestarter.consider` (`ingest_head.py:1050`) returns None unless the state is
`CAMERA_DARK` — the 503 case, camera server up and handing out no frame. A
powered-off Pi refuses the connection, which is not dark. Summed over the day's
tick_summary rows: `restart_requests` **0**, `restart_suppressions` **0**,
`dark` **0**, `camera_dark_s` **0.0**, `errors` 8,491; and
`grep -c 'camera dark' perception.log` → **0**, the only line `_issue` writes.
The hourly hold-off was never touched because no request was issued. The design
met a case it was not built for by declining to act, which is the right
outcome: a POST to a dead Pi fixes nothing.

### A.3.3 Wakes delivered, and what the robot said

`SELECT delivered, COUNT(*) FROM ledger WHERE event='wake' AND
ts>='2026-09-13T00:00:00Z' GROUP BY 1` → **19 rows, every one `delivered: 0`**.
Over the store's life, 32 wake rows and **not one delivered**. The robot said
nothing, on any of them, all day.

The reason is not the one perception's own rows give. Their `why_not` is "no
wake transport for a second process" (`room.py:371`), which is perception's
in-process flag; the actual transport is the brain's mind loop reading the
ledger (`brain/src/brain/mind_loop/presence.py`, `BRAIN_MIND_PRESENCE_WAKES=1`
live). **That consumer has been wedged since 2026-09-12T19:20:22.934Z** at
ledger id 34130, `consumed: 184`, while the ledger ran on ~12,000 rows: its
batch of 50 rows past the cursor is 48 `tick_summary`, one `wake_delivered` and
one `object.enter`, none of which it owns, and the loop returns without saving
the cursor when nothing parsed. `mind_presence` reported success on every spin
throughout. That is task 35 Part F.

### A.3.4 Objects written per hour

`SELECT substr(ts,12,2), COUNT(*) FROM ledger WHERE event='object.enter' AND
ts>='2026-09-13T00:00:00Z' GROUP BY 1` → **416 rows over 26 labels**, from 15 in
hour 00 to a peak of 87 in hour 01, and **hours 12, 13, 14 and 15 empty** — the
outage, corroborating A.3.0's window from a second source entirely.

### A.3.5 The gist's Tier B cadence — it has run all day and never failed

Not in the ledger: the gist writes to `perception.log` only, which is itself
worth recording. 869 records parsed from it, 01:15:03.406Z to 21:09:22.431Z:

* **every one `ok: true`, tier `b`, `error: None`.** Zero failures.
* **cadence: median interval 60.1 s, p95 60.4 s**, against the 60 s rule
  (`docs/rules/perception.md` section 9). Minimum 19.3 s, and exactly one gap
  over 300 s: **19,198.1 s**, the outage again, from a third source.
* cost per call, on gx10-2's Tier B at `http://192.168.200.2:8004`:
  `call_ms` **p50 3864.4 / p95 5466.1 / max 8184.8 ms**; `encode_ms` p50 2.3 ms
  on this box; `jpeg_bytes` p50 49,869; `prompt_tokens` **306 on every single
  call**; `completion_tokens` p50 72 / p95 102 / max 142, **63,505 completion
  tokens** for the day.

### A.3.6 What the gist costs speech: nothing at the first byte, and real time while it is in flight

Run 2026-09-13 **21:39:41.655Z to 21:44:05.940Z**, on `bench19-speak` — its own
session, which the Pi never speaks — with the brain armed **remote**
(`BRAIN_VOICE_TTS_URL` → gx10-2:8013), so the cell is `remote-idle` and the
comparison is against that cell's six runs of 2026-09-07, taken before the gist
existed. Nine runs, numbered 7–15, `bench/19/partB/runs/remote-idle/`.

**The gist does not delay the first byte.** All nine: first chunk p50
**586.4 ms**, range 569.0–593.7, against the 2026-09-07 baseline's **579 ms
(567–654)**. There is nothing in it.

**It costs the stream while it is in flight, and the effect is a threshold, not
a slope.** Each run's window was intersected with the gist's own call windows
from `perception.log`. **The parenthetical this section first carried — "`ts` is
the call's end" — was wrong**, found by task 36 Part B: `ts` is the call's
**start**, and the log line is written at the end. Proved on a live line:
log-line stamp 22:47:08.717 minus json `ts` 22:47:06.060 = **2.657 s**, against
`call_ms` 2655.528 + `encode_ms` 1.632 = **2.657 s**. Recomputed with the window
as `[ts, ts + call_ms]`:

| run | first chunk ms | RTF audio s/wall s | gist overlap s | live `reachy` run in the window |
|---|---|---|---|---|
| 7 | 569.0 | 1.2445 | **0.00** | 0 |
| 8 | 593.7 | 0.8611 | 0.00 | **3** |
| 9 | 588.4 | 1.2383 | **0.00** | 0 |
| 10 | 593.5 | 1.2392 | 0.00 | 0 |
| 11 | 586.4 | 0.8957 | **8.90** | 0 |
| 12 | 573.9 | 1.2367 | 0.00 | 0 |
| 13 | 578.6 | 1.0020 | 6.56 | 0 |
| 14 | 576.4 | 1.2360 | 0.00 | 0 |
| 15 | 589.1 | 0.9625 | 6.00 | 0 |

**Run 8 is excluded and the reason is in the table**: a live `reachy` turn ran
inside its window — `SELECT COUNT(*) FROM runs WHERE ts BETWEEN … AND
session_id='reachy'` → 3 rows, which are **one turn**, `r4e0bc08f7c53`, PENDING
21:40:24.827Z to FINAL 21:40:25.945Z: **1.118 s inside the window**. Ryan spoke
to the robot while the bench was running. (The wider 21:40:21–29 span in the
first draft of this section is the surrounding *ledger* activity plus the Pi's
playback, `ws-speak` 21:40:25.529–21:40:28.679, which is in run 8's own
`pi.rows`. Both are real; only the turn's own `runs` interval is what the rule
measures — corrected by task 36 Part E.) The bench never reached the Pi, but
Tier A and the TTS are shared, so the number is contaminated. **That is a
finding about the instrument**: its quiet gate is checked at the start of a run
and not during one — and task 36 Part E found it was not even checked there: the
60 s gate lived in the wrapper, not in `speak_trace.py`, so it did not travel
with the instrument and did not run for these nine at all.

One correction to this section's own wording, from Part E: "`bench19-speak` is
not his session" is right, but "the driver writes no turn rows" would not be —
`SELECT COUNT(DISTINCT run_id) FROM runs WHERE session_id='bench19-speak'` →
**101**, all between 2026-09-11T17:21:45.909Z and 2026-09-12T05:01:48.072Z, none
inside these nine windows. The exemption for the driver's own session is
therefore named in code rather than assumed.

On the eight clean runs:

| | n | RTF p50 (range) | first chunk p50 |
|---|---|---|---|
| gist overlap **≥ 6 s** | 3 | **0.9625** (0.8957–1.0020) | 586.4 ms |
| gist overlap **< 6 s** | 5 | **1.2383** (1.2360–1.2445) | 576.4 ms |

The five low-overlap runs agree to within nine ten-thousandths of RTF, which is
what makes the other three legible. **A gist call that sits six seconds or more
inside the stream takes speech from 1.238 to 0.963 audio seconds per wall
second — from comfortably faster than real time to slower than it.** On this
18.72 s reply that is 15.1 s of wall becoming 19.4 s: **about 4.3 s of added
production, and the crossing of 1.0 is the part that matters**, because below it
the robot cannot keep its own mouth fed. **The correction does not change the conclusion, and sharpens it**: the three
slow runs keep 8.90, 6.56 and 6.00 s, and the five fast ones now read **exactly
0.00** where they showed 2.80 and 1.71. Every run that overlapped a call at all
was slow; every run that did not was fast. The grouped figures are unchanged to
four decimal places.

One reading is **withdrawn**: "a short tail overlap costs nothing" was an
artefact of the wrong timestamp — runs 7 and 9 did not overlap a call at all.
There is now **no measured case of a small overlap**, so the threshold between
six seconds and zero is **unprobed**. What these nine runs support is "a call
inside the stream costs it", not a figure for how little is harmless.

**Why: they are the same box.** The gist calls Tier B at
`http://192.168.200.2:8004` and the TTS engine answers at `192.168.200.2:8013`.
Every 60 s the gist takes 3.9 s at p50 and up to 8.2 s (A.3.5), and for that
window the TTS is sharing gx10-2 with it.

**What this does not say.** It is nine runs on one box on one evening, the Pi
column is empty on all of them (`bench19-speak` has no `ws-speak` row), and
`remote-busy` was not re-measured. The mechanism above is an inference from two
ports on one host, not a measurement of contention inside gx10-2 — that would be
a read on the other box and is not this task's.
