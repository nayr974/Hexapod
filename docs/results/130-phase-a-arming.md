# Results 130: arming phase A on the robot, one knob per restart

**Box:** gx10-1. **Brief:** `docs/tasks/130-phase-a-arming.md` (55e9eec0).
Started 2026-10-02T05:43Z on Ryan's word, *"autonomy is the next effort, start
that next"*.

## 1. A4's measure: `person.attentive_flip`, no restart

**It is live and emitting, and the measure is a FINDING rather than a pass.**

### The census first, as the brief requires

    SELECT DISTINCT json_extract(json,'$.event') FROM ledger
     WHERE source='perception' AND id >= 887101

**24 distinct events**, `person.attentive_flip` among them. The bound is the
perception child's **own** `tick_started` -- id **887101**,
**2026-10-01T23:06:52.796Z** -- found with `LEAD(ts) OVER (ORDER BY id)` so a
later boot cannot be borrowed; its `next` is NULL, so this boot is still open and
the upper bound is the read's own instant, **2026-10-02T05:43:07.846Z**.

### The count

    SELECT COUNT(*), MIN(ts), MAX(ts) FROM ledger
     WHERE json_extract(json,'$.event')='person.attentive_flip' AND id >= 887101
    -> 230   23:06:55.187Z -> 05:42:11.553Z

**230 flips**, every one on `key='id:Ryan'` (`identity='Ryan'`, `pid='450ed9'`),
**116 to `attentive=false` and 114 to `attentive=true`** -- balanced to two, which
is what a transition counter should look like and is also what rapid oscillation
looks like.

### The rate, on two presence bases that disagree

| basis | present time | flips/present hour |
|---|---|---|
| `person.enter`/`person.leave` pairs on `id:Ryan` (48 rows, one interval still open) | **2.31 h** | **99.7** |
| sum of the flips' own `prior_s` (needs no pairing) | **1.99 h** | **115.3** |
| wall span, for scale | 6.59 h | 34.9 |

**Both are reported and neither is preferred**; they agree within 14%, which is
the useful part -- the rate is ~100/present hour either way.

### The dwell distribution, which is the number that matters

`prior_s` over all 230 flips: **min 0.429, p25 6.58, median 13.86, p75 32.13,
max 405.6 seconds.**

**So the median attention state lasts fourteen seconds and a quarter of them last
under seven.** Ryan sat at a desk. **A person at a desk does not change what he is
attending to a hundred times an hour**, so on its face this channel is measuring
head-pose jitter at least as much as attention.

The writer has hysteresis and it is not enough: `people.py:607` emits once per
transition of `attention_state`, and `:270-278` records that this is deliberately
**not** the published roster flag, with `Track._update_attention` holding the flag
below `ATTENTION_MIN_SAMPLES`. That floor exists; the dwell distribution says it
is set for a different question than "is he attending to the robot".

### Why this is worth raising NOW

    grep -rn "PERSON_ATTENTIVE_FLIP|attentive_flip" brain/src mind/src body/src
      minus row_keys.py  ->  0 references

**Nothing reads it.** It is declared in both row-key vocabularies, written by
perception, and consumed by no one. **So the rate is free to question today and
expensive to question once a gaze policy or a wake rule is hanging off it** --
which is exactly what task 130's next steps arm. A signal that flips every
fourteen seconds will chatter through any consumer that treats it as a state.

**Recommendation, not a change:** before anything consumes A4, decide what dwell
a consumer needs and give the flip a hold to match -- or have the consumer read
the roster's `attentive` with its own hysteresis and leave this row as telemetry.
**Not a decision for this session**, and no code was touched.

### Not established

- Whether 100/present hour is *wrong* rather than merely surprising. There is no
  acceptance line for A4 in the brief and no consumer to disappoint yet.
- Whether the flips cluster (a few bursts of jitter) or spread evenly. The
  quartiles suggest both regimes are present -- a p25 of 6.6 s beside a max of
  405.6 s -- but the burst structure is unread.
- "At his desk" is taken from presence on `id:Ryan`, not from any desk-specific
  reading. The brief's phrase is honoured by the presence filter and nothing more.

### One thing in the census that is mine, not A4's

`swallowed_exception` appears since this boot: **126 rows at
`site='ingest_head.fetch'`, 02:09:11.660Z -> 02:09:20.871Z**, 125
`ConnectionRefusedError` and one `ConnectionResetError`. **That is the body 0.8.6
deploy window** (02:09:02 -> 02:09:20), when I had the Pi's app stopped and
perception's camera ingest was refused. Benign, caused by me, and recorded so the
next reader of this boot's swallow census does not chase it.

## 2. `BRAIN_GAZE_POLICY=1` (A1 + A2): armed 05:49:42Z, measure PENDING his presence

### The step line

**Gate and restart in ONE chained call**, as the brief requires
(`quiet_gate.py --window-seconds 900 && systemctl --user restart brain`): all four
clauses OPEN, chained exit **0**, taken **2026-10-02T05:49:42.438Z**.

    his last turn   2026-10-02T05:24:44.549Z
    elapsed         1,498 s as at 2026-10-02T05:49:42Z   PRINTED, not waited on (his word)
    commit          8b9134fd, `merge-base --is-ancestor HEAD origin/main` -> YES
    brain/ tests/   0 dirty paths
    MainPID         1374513 -> 1737109    child holding the store 1374518 -> 1737117
    unit            active/running, NRestarts=0, ActiveEnter 05:49:45Z
    first minute    203 lines, WARNING 0, ERROR 0, Traceback 0

**Knobs from the CHILD's environ, one name each, matched:**
`BRAIN_GAZE_POLICY=1`, `BRAIN_LOOK_AT_PERSONS=1`, `BRAIN_RECAP_TAIL_LINES=0`,
and **`BRAIN_MOOD_ON_CHANGE` and `BRAIN_REST_CIRCADIAN` both ABSENT** -- steps 3
and 4 have their own restarts.

**The knob proved from the running process, not from the file:**

    2026-10-02 05:49:46,145  brain.app: gaze relay: policy explore (BRAIN_GAZE_POLICY=1)

### The knob's first row

`social.gaze_policy` -- **all-time count 7, so these are the first ever written:**

    05:49:51.148Z  {"from": "explore", "policy": "orient", "ttl_s": 3.0}
    05:49:54.156Z  {"from": "orient",  "policy": "explore"}
    05:50:06.596Z  {"from": "explore", "policy": "orient", "ttl_s": 3.0}
    05:50:09.630Z  {"from": "orient",  "policy": "explore"}

Kinds and keys only, no bearing, as the plan's A1 "Rows" line requires.

### `/health`, key list first

`body` key list: `brain_id, emotion, gaze_relay, gesture, instance_id, look_at,
mood_push, orient, rest_watch, sfx, source, telemetry`.

    body.gaze_relay.policy  {"policy": "explore", "since_s": 5.32, "checkin": false,
                             "counts": {"changes": 10, "checkins": 0, "synthetic": 305,
                                        "passed": 0, "dropped": 0}}
    body.orient.counts      {"orients": 5, "samples": 58, "near": 3, "refractory": 3,
                             "busy": 2, "unpaired": 45, "face_on_slot": 0,
                             "low_confidence": 0}
    body.mood_push          PRESENT, value **null**

**`mood_push` is null, NOT absent, and the difference is the point.** My first
read of this called it "absent from the key list" and that was wrong -- the key is
in the list with a null value, which `app.py:4847` documents as the honest OFF
state. **A key present and null is not an absent key**, and reporting one as the
other is how a knob gets called unwired.

### THE MEASURE IS NOT TAKEN, and the condition that will take it

**He left the room at 05:42:54.698Z (`person.leave`), seven minutes before the
restart.** At 05:51:50Z: `room_now.n_present` **0**, roster **0 rows**,
`faces.json` carries `faces: []`.

**So the numbers above were produced in an EMPTY ROOM and are not the measure.**
Specifically:

- `gaze_relay.counters` reads **`polls` 1,664, `absent` 1,664, `frames_new` 0,
  `seen` false, `last_refusal` 'absent'** -- the gaze document
  `/run/user/1000/hexapod/gaze.json` **does not exist**. That is **not a fault**:
  `PERCEPTION_GAZE_PATH` is set in perception's child environ, its siblings
  `faces.json` and `frame.jpg` are both fresh (05:51), and the writer has nothing
  to write because there are no faces. The sink is armed and the input is empty.
- **305 `synthetic` pushes and 5 orients happened with no face tracked at all.**
  For `Explore` that is plausibly correct -- exploring an empty room is what it is
  for -- but it means `face_on_slot: 0` and "the share of orients followed by a
  face within 5 s" are **0 of 5 for want of a face**, not for want of the policy
  working.

**The brief's A1/A2 measure needs him present and silent at his desk for two
hours**, and none of it can be read from an empty room: share of present time in
`Follow` against `Explore`, a check-in glance per 90 s (`checkins` is **0** after
five minutes with nobody there), the relay's 5.5 Hz +/- 0.5 (the relay is pushing
synthetic frames, not relayed ones), and zero orients while a face is tracked.

**Recorded as UNTESTED with its condition, per the brief's acceptance line: the
measure begins at his next `person.enter` and needs two hours of presence.** I
will take it from an ordinary working stretch rather than ask him to sit for it,
and say which stretch it was.

**And the definition carried forward unchanged, as ruled:** "at his desk" is
presence on `id:Ryan` and nothing desk-specific, until B2's activity enum exists.

### 2.1 His eye on it after an hour, and what the motion is NOT

**Ryan, verbatim, 2026-10-02 06:5xZ:** *"I would say the robot is a little too
active in looking around right now while idle. I would half the frequency of
movement and speed of movement for these idle motions"*.

That is this section's "how it reads to a person" reading, and it is a rejection
of a tuning rather than a bug report. Ruled: `EXPLORE_PERIOD_S (4.0, 10.0) ->
(8.0, 20.0)` and `SLEW_DEG_PER_S 35.0 -> 17.5` for synthetic targets only,
`CHECKIN_S` unchanged, in a worktree with the Explore sequence tests re-anchored
and its own gated restart. **The two-hour measure runs under the NEW constants** --
a measure of a behaviour he has rejected is not wanted.

**And the body's own idle motion is ruled out of scope ON EVIDENCE, not by
assumption.** `body/src/body/motion/idle.py:130` has its own
`REFRESH_SLEW_DEG_PER_S` path with `IDLE_REFRESH_ENABLED = False`, marked "needs
live validation". Read from the **running** body's `/status`:

    motion key list     ['emotion', 'gaze', 'glances', 'look_at', 'sfx']
    motion.idle         ABSENT from the key list -- the module is not constructed
    motion.refresh      ABSENT
    config keys naming idle/refresh   NONE
    motion.glances      {"enabled": false, "active": false, "fired": 0, ...}

**An absent status block is stronger than a knob reading false:** the refresh
module is not instantiated at all, and the other body-side candidate, `glances`,
is `enabled: false` with `fired: 0`. **So the motion he watched is entirely the
brain's gaze policy**, which makes halving the brain's constants both the right
scope and a sufficient one -- and if he says it is still too active after the
restart, that is not the Pi's doing either.

### Contention between `[LOOK:*]` and the policy -- unread, and why

The brief asks which wins when a `[LOOK:*]` resolution and the policy both want
the head. **Not readable yet:** it needs a `[LOOK:*]` resolution and a policy
state concurrent in one window, and there has been neither a resolution nor a
face since the restart. The eleven resolutions on the record are all from the
previous boot, before A1/A2 existed. It goes with the two-hour measure.

## 4. `BRAIN_REST_CIRCADIAN=1` (A6): armed 05:56:39Z, OUT OF ORDER, with the reason

**Taken before step 3, which is a deviation from the brief's one-knob-at-a-time
order and is recorded as one.** The grounds, ruled by the planning session: A6's
first whole night is tonight (22:56 PDT in the curve's own zone, and he left at
05:42:54Z), so waiting costs a night; A6's instrument (`body.rest` rows,
time-to-resting by hour) is disjoint from A1/A2's (`social.gaze_policy` rows,
relay rate, orient hits, check-ins); A1/A2's measure needs him **present** and
A6's needs him **absent**. **Step 3 (A3, mood on change) still holds** until
A1/A2 has its two hours.

**Checked here rather than taken on report:** `gaze_policy.py` references
rest/circadian **0 times**.

### The step line

Gate and restart chained, **chained exit 0**, taken **05:56:39.565Z**.

    his last turn   2026-10-02T05:24:44.549Z
    elapsed         1,915 s as at 2026-10-02T05:56:39Z   printed, not waited on
    local (curve)   2026-10-01 22:56 PDT, America/Vancouver
    commit          320dd29b, ancestor of origin/main -> YES
    brain/ tests/   0 dirty
    MainPID         1737109 -> 1783393    child 1737117 -> 1783400
    unit            active/running, NRestarts=0, ActiveEnter 05:56:42Z
    first minute    199 lines, WARNING 0, ERROR 0, Traceback 0

**Knobs from the CHILD's environ:** `BRAIN_REST_CIRCADIAN=1`,
`BRAIN_GAZE_POLICY=1`, `BRAIN_LOOK_AT_PERSONS=1`, `BRAIN_RECAP_TAIL_LINES=0`;
**`BRAIN_MOOD_ON_CHANGE` ABSENT** (step 3 holds) and
**`BRAIN_REST_CIRCADIAN_TZ` ABSENT** deliberately -- the default *is* the zone.

### THIS KNOB IS READ BY AN ALLOWLIST, AND THE OTHER TWO ARE DENYLISTS

`gates.py:442-443`:

    rest_circadian=(get("BRAIN_REST_CIRCADIAN") or "").strip().lower()
                   in ("1", "true", "yes", "on")

**So a typo here is OFF.** `BRAIN_GAZE_POLICY` and `BRAIN_LOOK_AT_PERSONS` go
through `app._flag`, which is a **denylist** where only `0/false/off/no/empty`
are off and **a typo is ON**. **Three knobs on this box, two polarities, opposite
failure modes.** Recorded in the env file beside the line, because the next person
to set one of these from memory has a 50% chance of being wrong about what a
misspelling does.

Zone: `REST_CIRCADIAN_TZ = "America/Vancouver"` (`gates.py:223`), whose last DST
transition is 2026-03-08 under tzdata 2026c -- BC permanent DST, so it never falls
back again and the curve's hour needs no fold handling.

### The knob's first row, and its effect proved by the quantities it moved

**`body.rest`, the last row with the knob OFF against the first with it ON:**

| | OFF, 05:54:46.324Z | ON, 05:56:43.221Z |
|---|---|---|
| `tau_mult` | **2.0** (flat) | **1.9726** |
| `tau_s` | 1800.0 | **1825.0** |
| `wake_ceiling` | **1.0** | **0.8703** |
| `depth` | **0.0** | **0.03** |
| `w` | 0.368 | 0.345 |
| `mode` | enforce | enforce |

**Three quantities left their flat defaults within two seconds of the restart**:
`tau_mult` off its hard 2.0, `wake_ceiling` down from 1.0, and `depth` up from
0.0. At 22:56 local that is a curve pulling the ceiling down and adding depth,
which is what a circadian curve at night is for. **The knob is proved by what it
changed, not by its label** -- and `mode: enforce`, so it is acting rather than
shadowing.

### The confound to read tonight, and one claim of it I could NOT verify

The ruling names a confound: the rest scalar's frame gate reaches the relay sooner
at night under the curve, so **fewer relay frames and fewer orients overnight
would be A6's doing, not A1/A2's**. The instruction is to read the relay counters
at the moment `resting` begins so the two stay separable.

**Counters captured at 05:56:39Z, immediately BEFORE this restart, as the
baseline:**

    gaze_relay.counters  polls 10,983   absent 10,983   frames_new 0
                         delivered 2,006   pushed/synthetic 2,008   no_client 2
    gaze_relay.policy    policy orient, since_s 2.214, ttl_s 3.0,
                         changes 63, checkins 0, synthetic 2,008
    orient.counts        orients 32, samples 382, near 41, refractory 64,
                         busy 15, unpaired 230, face_on_slot 0

**What I could not verify: the path.** `gaze_relay.py` contains **no reference to
rest, tau_mult or a rest scalar** -- its two "rest" hits are the English word. So
if the curve reduces relay frames it does not do so inside the relay, and the
effect would have to arrive via the body's own rest state rather than the brain's
relay. **I am recording the confound as real to watch and its mechanism as
unestablished**, rather than repeating a path I could not find. The empirical read
is the same either way.

`resting` is **False** at the first row, so the resting-onset read is pending
tonight.

### 4.1 The resting-onset watcher, and two flaws in it before it ran a night

The instruction is to read the relay counters **at the moment resting begins**,
because the `body.rest` row is durable in the ledger and **`/health` is live-only**
-- the pairing exists nowhere else and cannot be recovered after the fact. Two
flaws were found and fixed before the night ran on it, neither by me alone.

**Flaw 1, mine, and the one that would have cost the measurement silently: the
first watcher's ceiling was 3,500 s -- fifty-eight minutes -- on an eight-hour
night.** It would have expired about 06:55Z, and had resting begun at 01:00 PDT
its "no resting all night" report would have been **true of its window and false
about the night**. An instrument reporting its own boundary as the world's
behaviour. The ceiling is now **14:30Z = 07:30 PDT**, derived from the clock
rather than from a duration, and when it fires it says in terms that **the absence
IS the reading, not a missing measurement.**

**Flaw 2, caught by the planning session: `setsid nohup` is NOT detached from the
reaper.** CLAUDE.md's entry of 2026-09-21 03:55Z records that the reaper is
**cgroup-scoped**, that `setsid nohup` changes the session and process group while
staying in the terminal's cgroup, and that the fifth kill that night took exactly
such a job. **Checked here rather than taken on report:**

    my shell  0::/user.slice/.../app-org.gnome.Terminal.slice/vte-spawn-8eff9115-....scope
    pid 1790810 (setsid nohup)   -- IDENTICAL cgroup

So "detached, the reaper has no claim on it" was **wrong**, and the parent pid of
2131 I cited as evidence said nothing about the cgroup at all.

**The swap, as a step line with both pids:**

    stopped   pid 1790810 and its child 1790839, by PID (never pkill -f)
    relaunched systemd-run --user --unit=a6-resting-onset --collect
    new pid   1792502, invocation f9e65ba4eea944e49673d8fbc59c68db
    cgroup    0::/user.slice/.../app.slice/a6-resting-onset.service   -- DIFFERENT
    unit      active/running; re-ARMED 06:02:54Z, same armed-since 05:56:42Z

**The measure now depends on neither this session nor the harness's memory
judgement**, which was the whole point.

### 4.2 WHERE THE MORNING READ STARTS -- the literal paths

**Read this file first:**

    ~/bench-archive/130/a6-resting-onset.log   <- durable, OUTSIDE the repo, start here
    /tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/a6-resting-onset.log
                                               <- the live source the watcher appends to

**The durable copy is deliberately NOT in the repo, and that cost two mistakes to
learn.** The mirror first wrote to `bench/130/`, which produced, in order: a
tracked file a live writer was rewriting every 60 s (my own standing constraint,
broken); then, after `git rm --cached` left it untracked locally while it was
still tracked upstream, **`git rebase` refused outright** --
*"Please move or remove them before you switch branches... could not detach
HEAD"* -- because checking out origin's version would clobber an untracked local
file. **A live process writing into a git worktree blocks every checkout of
anything that touches its path.** The writer now targets `~/bench-archive/130/`,
outside the repo, where no checkout can collide with it; `bench/130/` will receive
one deliberate copy at the end, committed once with s4's reading.

**The scratchpad path is SESSION-SPECIFIC**, so a morning read from a different
session has a different scratchpad and would not find it by its own path -- which
is why the literal string is written out here. `/tmp` on this box is **ext4, not
tmpfs** (checked: `findmnt --target /tmp` -> ext4 on `/dev/nvme0n1p2`), so it
survives a reboot; the risk is not the filesystem but nobody knowing the name.

A second transient unit, **`a6-mirror`** (also `--collect`), copies the source
into `bench/130/` every 60 s and takes a final copy when the source carries a
terminal line. **And it distinguishes the two silences, which is the point of it:**

- source carries `DONE` / `CEILING FIRED` -> `MIRROR FINAL`, the reading is complete;
- the watcher unit is gone with **no** terminal line -> `MIRROR NOTE ... THIS IS A
  LOST MEASUREMENT, not a quiet night`, and exit 1.

**Both units are `--collect`**, so neither leaves a dead unit in the user manager
and **neither verdict is ever read from `systemctl show` after collection** -- the
log is the record, read by anchored lines.

**AND A RULE I BROKE IN THE ACT OF WRITING THIS SECTION.** I `git add`ed
`bench/130/a6-resting-onset.log` and pushed it **while the mirror unit was
rewriting it every 60 seconds** -- against my own standing constraint, *never
git-add a file a running writer holds*. The snapshot that reached origin caught
`ARMED` and one `WAIT` line and was stale within a minute, and leaving it tracked
would have made the tree dirty under `bench/` at every restart check and invited a
mid-run state into some later commit.

**Untracked with `git rm --cached`, which left the file on disk for the writer --
and that half-state immediately broke the next rebase.** Untracked locally,
tracked upstream, and git will not clobber an untracked file to check one out:
`rebase` aborted with *"could not detach HEAD"*. **So `git rm --cached` was the
wrong fix; the right one was to stop writing into the worktree at all.** The
mirror now targets `~/bench-archive/130/`, the stale repo copy was deleted
(nothing lost -- the watcher's own log is authoritative and untouched), and the
rebase then went through clean.

The rule, restated so the next person does not have to rediscover it in this
order: **a live writer's file does not live in the worktree.** The repo receives
**one** deliberate copy after the source carries `MIRROR FINAL` or
`LOST MEASUREMENT`, committed with s4's reading beside it. The repo is for what
the run concluded, not for a tail of it taken at an arbitrary second.

**What is lost if everything fails:** the `body.rest` row with `resting=true` is
durable in the ledger and recoverable at any time. **Only the relay/policy/orient
counters AT THAT INSTANT are unrecoverable**, because `/health` is live-only. That
is precisely the pairing these two units exist to secure, and the mirror's
distinction above is what stops its absence being read as a quiet night.

### Acceptance: UNTESTED, with the condition

The plan's A6 measure is over a whole night from `body.rest` rows -- W, depth,
`tau_mult`, `wake_ceiling`, and time from the last turn to `resting` by hour
against the same hours a week earlier, hours read in `America/Vancouver`. **The
night began at 22:56 PDT and is in progress.** It is recorded as untested with
exactly that condition: the measure can be taken after the night completes, and
the week-earlier comparison needs 2026-09-24/25's rows, which exist (4,672
`body.rest` rows all-time).
