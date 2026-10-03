# Task 130: arm phase A on the robot, one knob per restart, each with its measure

**Box:** gx10-1. **Written:** 2026-10-02T05:39Z by the planning session on
Ryan's word ("autonomy is the next effort, start that next", 2026-10-02
05:3xZ). **Results:** `docs/results/130-phase-a-arming.md`; raw under
`bench/130/`.

## Goal

Phase A's code (results 129; plan `docs/architecture/social-autonomy-plan.md`
Phase A) is on the robot with every knob off: the brain child started
02:35:53Z on the f36ed1e0 lineage with migration 0018 applied; perception
started 23:06:50Z with A4 (`person.attentive_flip`) live and no knob. What
remains of results 129 section 8 is step 5, the arming, plus A4's measure.
Each knob goes live in its OWN announced restart with the plan's measure read
after it, so a change in the robot's behaviour has one cause.

## Order

1. **A4's measure first, no restart:** `person.attentive_flip` rows since the
   perception child's own `tick_started` (bounded below by it, above by now;
   never "the newest"); flips per present hour on Ryan at his desk, with the
   query. If zero rows exist, read the WRITER (`people.py`'s emitter beside
   `person.reappear`) before calling it absent; the census (`SELECT DISTINCT
   json_extract(json,'$.event')` over `source='perception'` since that tick)
   is the first move.
   **Done 2026-10-02 05:48Z (results 130 s1, 8b9134fd): 230 flips on id:Ryan in 6.59 h,
   116 false / 114 true, 99.7 to 115.3 per present hour on two presence
   bases, dwell median 13.9 s (p25 6.6, max 405.6): head-pose jitter as much
   as attention; nothing in brain/, mind/ or body/ reads the event. RULED:
   the flip row stays TELEMETRY as written (no hold in perception; a hold
   there would hide the instrument); its first consumer, task 131's "look at
   the robot" opening, applies its own hysteresis (the design's >= 10 s not
   attentive before, plus attentive held >= 5 s, chosen from this
   distribution's p25). The gaze policy reads none of it (gaze_policy.py has
   no attentive reference), so step 2 proceeds now.**
2. **`BRAIN_GAZE_POLICY=1`** (A1 + A2 together, as the plan lands them). Env
   line in the gitignored brain env; gated restart. Measure over the following
   two hours of Ryan present: share of present time in `Follow` against
   `Explore` from `social.gaze_policy` rows; at least one check-in glance per
   90 s while he is at his desk and silent; relay frame rate 5.5 Hz +/- 0.5
   (results 111's instrument); orient acts per hour and the share followed by a
   face within 5 s; zero orients while a face is tracked. Acceptance per the
   plan's A1/A2. The look knob (`BRAIN_LOOK_AT_PERSONS=1`, live since
   02:06:56Z) stays on; read whether a `[LOOK:*]` resolution and the policy
   ever contend for the head, and record which wins.
   **Armed 2026-10-02 05:55Z record (results 130 s2, 320dd29b): 05:49:42.438Z, child
   1737117, zero WARNING/ERROR in the first minute, `policy explore` from the
   boot line, seven `social.gaze_policy` rows (explore/orient alternating,
   kinds only). The measure is UNTESTED: Ryan left at 05:42:54Z, the room is
   empty (n_present 0, faces []), the relay's 1,664 `absent` polls are an
   empty input and not a dead producer, and the 305 synthetic pushes and 5
   orients had no face to find. The two hours begin at his next
   `person.enter`, taken from an ordinary working stretch and named.
   **Ryan's eye, 2026-10-02 06:52Z, verbatim: "I would say the robot is a little too
   active in looking around right now while idle. I would half the frequency
   of movement and speed of movement for these idle motions". RULED: halve
   both for Explore now, before the two-hour measure, since a measure of a
   behaviour he has already rejected is not wanted: `EXPLORE_PERIOD_S` (4.0,
   10.0) -> (8.0, 20.0) and `SLEW_DEG_PER_S` 35.0 -> 17.5 for synthetic
   (explore) targets only, face-follow slew unchanged, `CHECKIN_S` unchanged
   with its measured rate reported to him; in a worktree with the sequence
   tests re-anchored, its own gated restart; the A1/A2 measure then runs
   under the halved constants with the check-in acceptance rebased to the
   new period (gaze_policy.py:89, :109).**
   **Ryan's second rule, 2026-10-02 07:15Z, verbatim: "more feedback on the looking
   around, if the robot is falling asleep it should essentially stop moving.
   The closer to falling asleep, the less the movement. Once the eyes are
   blank it should stop completely." RULED (s2.3, the landing after the
   halving): the gaze policy reads the rest state the brain already holds
   (`RestScalar`'s depth and `resting`, `gates.py:567-761`; the `body.rest`
   row's W/depth/resting is the record of it; read it in process, never from
   the row) and scales Explore by (1 - depth): the period divided by it, the
   yaw range and the slew multiplied by it, so motion falls in proportion as
   drowsiness rises; at `resting` true (the band where the eyes are off)
   Explore and Away push nothing and Orient is off too; waking (the
   name-gate, speech) is the scalar's existing business and is not touched.
   Tests: the sequence awake -> drowsy -> resting -> wake with the goals per
   minute and the yaw range read at each step, a must-fail that ignores depth,
   and the fixture built by driving the scalar, never by setting depth by
   hand. Task 131's code (on origin at b4d48582, knob off) rides this restart
   with BRAIN_SOCIAL_SCENE left off; it is armed later in its own restart. The
   A1/A2 two hours start after THIS restart, not the halving's.**
   **Corrected 2026-10-02 07:18Z (gx10-1's read; my ruling was unachievable): 131's
   code is already on origin, the halving's push needs the rebase that brings
   it, and both units run from the tree, so the HALVING's restart runs 131's
   code with the knob off; there is no push of the halving that does not
   publish 131 on this box (the pull is the publish). Effect nil (knob off in
   code, absent from brain.env, allowlist-parsed), but the record says which
   restart ran it. The isolated receipt on eb1112a8 finishes (disjoint files,
   so a later red has an owner), then the UNION receipt including the three
   golden replays that only this box can run, then push, then the gated
   restart carrying the halving and 131-with-knob-off; then s2.3's own
   receipt and restart; then the two hours. s2.3's (1 - depth) has a FLOOR
   with its reason (depth can reach 1.0 before `resting` flips, and the
   period divides by it); Orient's test asserts both full speed awake and
   silence at resting.**
   **The floor ruling REFUTED 2026-10-02 07:38Z from gates.py:747, :175-176, :894-897:
   depth = (0.35 - W) / 0.20 reaches 1.0 at exactly W = rest_at = 0.15, where
   `resting` flips, so the factor reaches zero where the motion stops anyway
   and there is no cliff to smooth; the only other number the hysteresis
   offers (exit factor 0.30 at depth 0.70) would pin the factor flat across
   the last 20.2 awake minutes before sleep, the stretch Ryan watches. No
   floor; rest_factor = 1 - depth, the derivation in the module. Shipped
   stop: goal at origin, slew 0, finite schedule asserted finite, no rng draw
   (a first cut's `math.inf` period was a latent freeze after wake). Pitch
   scaled with yaw; buckets swept at yaw / factor; Follow and Glance not
   scaled (not idle motion). The agent refused the relayed ruling on
   arithmetic; recorded as the wanted behaviour. OPEN at the landing: the
   snapshot's new `rest` block and `counts.asleep` against any console
   snapshot-key whitelist (swept before the step line).**
   RULED on order: step 3 (A3) HOLDS until A1/A2 has its two hours; step 4
   (A6) is taken out of order NOW, because its first whole night is tonight,
   its instrument (`body.rest` rows) is disjoint from A1/A2's (`social.gaze_
   policy` rows, relay rate, orient hits), and A1/A2's measure needs Ryan
   present while A6's needs him absent; the one interaction, the rest
   scalar's frame gate reaching the relay sooner at night, is named in s4 as
   the confound to read, and gaze_policy.py and rest_watch.py reference each
   other nowhere (checked). A deviation from one-at-a-time, recorded as one.**
3. **`BRAIN_MOOD_ON_CHANGE=1`** (A3), its own restart. Measure: `mood` frames
   per hour against mood-row changes per hour; a reconnect converges to the
   pushed posture (read on the next body reconnect, whenever one happens).
4. **`BRAIN_REST_CIRCADIAN=1`** (A6), its own restart, taken so the first
   night under it is a whole night. Measure over that night from `body.rest`
   rows: W, depth, `tau_mult`, `wake_ceiling`; time from the last turn to
   `resting` by hour, against the same hours of the week before. The zone is
   the scheduler's (`America/Vancouver`, no fall-back after 2026-03-08 in
   tzdata 2026c); hours are read in it.
   **A6 armed 2026-10-02 06:00Z record (results 130 s4, 21a5dbc9): 05:56:39.565Z, 22:56
   PDT, child 1783400, zero WARNING/ERROR; proved by what it moved within two
   seconds: tau_mult 2.0 -> 1.9726, wake_ceiling 1.0 -> 0.8703, depth 0.0 ->
   0.03, mode enforce. The planning session's "frame gate reaching the relay"
   confound was NAMED WITHOUT READING THE PATH: gaze_relay.py has no reference
   to rest or tau_mult, so if the curve reduces relay frames overnight it is
   through the body's own rest state, mechanism unestablished; the relay
   counters at 05:56:39Z (polls 10,983 all absent, synthetic 2,008, changes
   63, checkins 0, orients 32, face_on_slot 0) are the separable baseline, and
   a bounded watcher captures them at the first resting=true row, reporting a
   night with no resting explicitly. Acceptance untested until the night ends
   (the week-earlier rows exist among 4,672 body.rest rows).**
   **The engine's reservation (entry 36, ruling (c)), the path read 2026-10-02 16:38Z:**
   my pointer at `deploy/model-performance-d9d10/` was wrong; its README calls
   its 0.753/96g values historical fixtures. The live recreate is
   `deploy/qwen38-mia-recreate.sh` (1,474 lines), and the utilisation is NOT
   a free flag there: upstream `start.sh:458-487` DERIVES it from this box's
   MemTotal and `HOST_RESERVE_GIB` (GMU = floor((MemTotal - reserve) /
   MemTotal, 3 d.p.); 30 GiB gives 0.753), `--memory` is derived from GMU
   (`int(GMU x 121.63 + HOST_SLACK_GIB 5)` = 96g), and the script's invariant
   at `:828-831` is ENFORCED (`fail` on any other pair), written after
   attempt 2 at reserve 26 was killed. So the lever is `HOST_RESERVE_GIB`,
   raised from 30 so that start.sh writes about 0.700 (reserve 36 gives
   0.704 / 90g; 37 gives 0.695 / 89g; gx10-1 computes and names the pair),
   and `GMU_SERVED` / `MEM_SERVED` in the recreate script move to the new
   pair in the same commit as a NAMED deviation with the NVRM finding as its
   reason, the header's invariant comments re-dated, and the diff
   expectations at `:1128-1130` updated. `tests/test_quiet_gate.py:146`
   carries 0.753 in `LIVE_ENGINE_ARGV`, a parser table ("never a call to the
   live docker"), so it exercises the port read and does not assert the live
   value; it is updated to the new argv so the fixture matches what runs,
   which makes the change code-bearing and the four gates apply.
   `check_live.py`'s role after the boot is read from its source first.
   **Corrected and RULED 2026-10-02 16:43Z (gx10-1's provenance read):** `serve.sh` is a
   different launcher whose first act is `docker rm -f`; never run. The live
   path is `live_plan.py` (capture, create-stopped, check-stopped, cutover by
   rename); `0.753` at `:89` is a drift tripwire and stays; the change is the
   reviewed delta. The engine step is therefore: (1) in a worktree at
   origin/main, the four-line change to `proposed_args` (delete `:116-118`'s
   D9/D10 mutations, a different experiment; add `--gpu-memory-utilization
   0.700`; fix `check_live.py:375`'s `--max-num-seqs == "8"`), the pins
   re-frozen (`final-hashes.json`, `SHA256SUMS`) against the 394-line tooling
   with the drift recorded (the pins were stale since Sep 25), the quiet-gate
   argv table updated, the four gates, pushed alone; (2) `capture` ->
   `create-stopped` -> `check-stopped`, read-only to the running engine, the
   verdict and the exact delta reported to the record BEFORE any cutover; (3)
   the cutover as its own announced step at the direct gate, the boot two-step
   with `RestartPolicy: no` until `/v1/models` 200, the old container renamed
   and never removed, the way back the rename reversed. HOST_RESERVE_GIB
   defaults to 26 and HOST_SLACK_GIB to 10 in start.sh (the live launch
   overrode both); `GPU_MEMORY_UTILIZATION` is a caller pin start.sh accepts
   (warning only when ABOVE the cap), so the pin is the lever here, not the
   reserve. Provenance of the live container rests on its own inspect
   (`.last_launch.sh` is a sibling invocation); the D9/D10 cutover never
   happened and its plan.json is stale.
   **Read (3), named 2026-10-03 00:06Z:** the device-side quantity readable BEFORE a
   replay child starts is `nvidia-smi --query-compute-apps=used_memory`
   summed (84,039 MiB at 00:1xZ; the worker at 82,535 MiB against 73,181 at
   boot, grown 9.1 GiB under traffic, so it moves); `/proc/driver/nvidia`
   exposes no device figure, pynvml is not importable and is not installed
   into the live venv for an instrument, and `vllm:kv_cache_usage_perc`
   measures occupancy inside a fixed reservation and is probably orthogonal.
   Recorded at each replay child's start beside its outcome and its NVRM
   count across the next arms; a floor is written on it only once it is shown
   to move with the outcome. The engine fix is PARTIAL (one 4-line event at
   00:01Z after six clean arms). **Early negative (2026-10-03 00:29Z):** the sum read
   84,039 MiB just after the FAILING arm and 84,039 MiB just after the
   PASSING arm twenty minutes later on the same tree; both readings were
   taken after the arms, not at the children's start, so this does not kill
   the candidate, but it is the first evidence and unfavourable. The sum moves
   on the hour scale with load (73,181 -> 82,535 MiB as the KV cache filled)
   and may not move on the seconds scale of a context acquisition; read (3)
   keeps it but does not lead with it, takes the reading AT the child's start,
   and its honest possible outcome is "no pre-spawn predictor exists on this
   platform", in which case the trigger's remedy is named as a tolerance and
   not disguised. Tally: 7 of 8 arms since the cutover passed; the one failure
   is bracketed by passes on the identical tree.
   1 Hz sampler across the re-run read the compute-apps sum rising from
   84,039 to 84,793 MiB while the child held its context (a 754 MiB cost at
   the child's own time scale); the two identical post-hoc readings were both
   taken AFTER the child released it. The wrong moment, not the wrong
   quantity. Read (3)'s number: the pre-spawn sum must leave about 754 MiB of
   device headroom, and whether the failures sit where the margin is thin is
   measurable.
5. Then results 118 **8.5** (`samples_out`) and **8.11** (the deferred tap
   tone, body 0.8.7), in that order, as already queued.

## Every restart's step line

The quiet gate in the same chained call (`python3 tools/quiet_gate.py
--window-seconds 900 && systemctl --user restart brain`), the 600 s since his
last turn PRINTED with its instant and not waited on (his word, 2026-10-02);
the commit (`merge-base --is-ancestor`); the child pid that holds the store;
the knobs read from the CHILD's environ, one name each, value matched never
printed; WARNING and ERROR counts in the first minute (counts, never lines);
the boot's first rows against the previous boot's, bounded by this boot's
`brain_started`; and the knob's first row (`social.gaze_policy`; a `mood`
frame; `body.rest` with `tau_mult`). `/health`'s `body.gaze_relay.policy`,
`body.orient` and `body.mood_push` read after each restart, the key list
first. A knob's effect is proved by the quantity it changes, never by its
label.

## Rules carried

No edits to `brain/` in the live tree (a worktree if any code change is
needed; none is expected). `git status` clean under `brain/` and `tests/` at
every restart. Every count with its query and its time. Rows carry kinds,
times and lengths, never words; no `SELECT json` on a text-bearing source;
`brain.log` greps return counts. Ryan talks to the robot only when asked:
step 2's measure needs him present and silent at his desk for two hours; say
through the planning session when that window is wanted, or take it from an
ordinary working stretch and say which. His eye on how the head's motion
under `Explore` reads is a question for him, recorded in RYAN-DECISIONS by
the planning session, not by you. A step line goes to the record (results
130, pushed) first and to this channel second.

## Acceptance

Four results sections (A4 measure; A1/A2; A3; A6) each with the step line,
the knob's first row, the measure with its query, and the plan's acceptance
line answered yes or no with the number. Any package whose measure cannot be
taken yet (no night, no reconnect) is recorded as untested with the
condition that will test it.
