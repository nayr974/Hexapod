# Where initiative dies: a read of the code, 2026-11-12 04:35Z

A design read, not a measurement (BUILD, NOT MEASURE). Five code readers and
one store read (gx10-2, 04:25Z, gx10-1, one name per environ read) behind
Ryan's words of this night (decision 170): "Right now, the robot is okay as a mostly passive assistant, but I'm still only barely seeing signs of dynamic behavior." and "I'd hope for a richer variety of goals and interests that it actively pursues".
Every claim names its line; the briefs it produced are 449-453.

## What the store says (14 robot-days from 2026-10-29T11:00Z)

`agenda.raised` by origin: loom 32, reverie 23, inner_life 22, topic 10,
ritual 4, goal 4, relief 2, expectation 2 (99; no spoken filter on the row).
The 77 loom/reverie/inner_life raises predate 369 (landed 2026-11-05; since
then those origins are never due, agenda.py:378). Since 369 the robot raises
something of its own about three times a day. `social.initiate` 4,870 rows;
the only `why` values are speaking 313 and asleep 153. Knobs on the running
brain: BRAIN_SOCIAL_ANSWER=1, BRAIN_GAZE_POLICY=0; BRAIN_MOOD_ON_CHANGE,
BRAIN_MIND_EYES, BRAIN_MIND_EXPECTATION, BRAIN_MIND_RELIEF and
BRAIN_TOPIC_RAISE_MIN_WORK unset (their code defaults hold). 438 counted 36
live / 565 ever curiosities, 15 ever led anywhere, 0 promoted, 4 goals none
done, `mind.interests` never written.

## The map: five places where a want stops

1. **A curiosity has routes but no runner.** `RESOLVE_ROUTES=("search","look",
   "observe","asked")` (curiosity.py:663): look and observe have no caller;
   the inner life's search RESOLVE writes its own closure and bypasses
   `curiosity.resolve` (inner_life.py:2331-2365, no `resolve_via`); the nightly
   resolve passes no via and no source (curiosity.py:1103), so a resolution is
   frivolous by construction. `trigger.classes` is written and never matched
   against perception; the `("OPPORTUNITY", _absent)` arm (brief.py:479) is
   unbuilt; `TRIGGER_REFRACTORY_S=3600` is never read; a spike comes only from
   a re-add. Promotion is impossible: no caller passes `ephemeral=True` to
   `add`. The one act a curiosity can cause is a rung-2 glance+curious 0.4
   (curiosity.py:399), which habituates the row that caused it. In the prompt
   it is three lines under "I hold these quietly" (blocks.py:1646, 1816).
2. **The inner life can think but has one act verb.** Verbs GOAL NOTE REFLECT
   REMEMBER FEEL WONDER IDEA RESOLVE DETAIL REACT (deliver.py:290-302). REACT is
   the only act: once per scene pass, origin `reaction`, shelf 120 s, immediate
   only inside IMMEDIATE_BAND (0.6,0.6) or on a conversation match, 8 per day
   (SCENE_CAP_PER_DAY). A WONDER reaches him only through a topic after two
   pieces of work (topics.py:485). Tools are read-only behind the wall
   (registry.py:145,681). No reader turns a curiosity into a look.
3. **Goals are minted from the robot's own digest and echo.** The nightly goals
   pass (goals.py:1044) reads the day summary, 12 events, 8 themes, 8 intentions
   and the current goals; never his turns, his topics, curiosities or taste.
   The digest echoes the goals as "## Working toward" (becoming.py:960), which
   the next pass reads back. NEW_MAX 1 per night, ACTIVE_CAP 5, raised once per
   PROACTIVE_COOLDOWN_S (3 d) behind `_bright`; no step between turns (the
   enrichment goals are a separate ladder, create_enrichment :1342). Interests:
   the `"interests": 44` slot is reserved and nothing writes `mind.interests`;
   the old rule stands in `docs/rules/mind-faculties.md:489-503` (signed charge,
   core |>=0.5| 56 d half-life else 4 d, cap 16, META CAP 2).
4. **The gate is only asked at an opening, and two openings exist.**
   `Scene.openings_for` writes the attentive look (away >=10 s, held 5 s, once
   per episode; scene.py:861-870) and the activity change (scene.py:876-887).
   `arrival`, `pause_after_speech` and `ambient_gate` are declared
   (rows.py:186-189) and never emitted. No opening and no obligation: the gate
   is never asked (moment.py:3057). Floor RUNG_COST[4]=8.0 x penalty 1.0/3.0;
   intention 12, ritual 9, reaction 9 and obligation 30 clear on value alone;
   goal 6, topic 5-7, expectation 5, deliberation 4 and relief 4 need banked
   pressure (<=+1.2 per cost refusal, 300 s half-life; the drop at moment.py:
   3603 applies only to a cooled item). Gain 0.25 only for a present target;
   mood is not a gain. BRAIN_SOCIAL_SPEECH defaults False (app.py:1277).
   Two dead parts: `_decide` passes no `muted` (moment.py:3217) so the mute
   damper (:4728, :5069) never fires; the production Gate is built with no rng
   (app.py:3233) so welcome is always 0.5 and epsilon never fires (:5221, :5409).
5. **The room's events are rows, not reactions.** person.enter/leave is a
   sighting row (loop.py:1525); object.enter arms nothing; a scrobble is a row.
   The SEV floor 0.6 with 8 passes a day means under 1% of ~875 events a day
   reach an act, and every one is speech. A looked-at glance/curious 0.2 sits
   behind BRAIN_SOCIAL_ANSWER (on) in bid.rung_for, which answers only the
   attentive and ambient kinds (bid.py:125-133). Mood as posture is behind
   BRAIN_MOOD_ON_CHANGE (off in code, mood_push.py:47).

## What the briefs build

- **452** the cheapest visible change: the activity-change and arrival openings
  get a wordless answer; a scene arming below the speech band gets a glance;
  mood shows as posture.
- **453** the gate's two dead parts (mute damper, rng).
- **449** the pursuit loop: a curiosity's route is run (look on an OPPORTUNITY
  match, search through the one resolver with a source, ask as an agenda item
  that clears the gate), nightly resolutions labelled, promotion reachable.
- **450** the interests engine: a deterministic `mind.interests` row from four
  sources with the s13 decay and meta cap, read by relief and the nightly, and
  one Self-block line.
- **451** goals from his life: his turns and interests as inputs, the digest
  echo broken, a step a day on an active goal, one self-referential goal at most.

Not built, by rule: no scheduled behaviour, no measurement arm; the inner voice
proposes no action (decision on the inner voice, 2026-10-14); speech stays with
the agenda and the one social decider.

## Second pass (2026-11-12 05:17Z): three checks on the briefs

- **Vocabulary.** 17 of 764 model-written trigger classes equal a detector label;
  the detector is YOLO-World with 40 classes baked at export, lowercase with `_`
  (detect_objects.py:105-112); the thought arms carry themes. Ruled into 449
  (8)-(11): one normaliser both sides, three arms on the `object.enter` edge.
- **Framing.** AGENTS.md:97/107/161 let the robot raise a want only under a Self
  hint that has never rendered, gated on `proactivity.reach_out`, which nothing
  writes (self_block.py:568-573, goals.py:518-526). On his turns the robot is
  told never to bring up a goal or a question. Brief 454. The body without
  speech: a glance at a person, a low emotion, a tick; no code aims the head at
  an object (look.py:465 is the one caller, inside a reply); BRAIN_GAZE_POLICY
  off; nothing reads a scrobble. Ruled into 452 (6)-(8); the INSTEAD menu
  mismatch into 453 (4).
- **Openings and the empty hours.** 131 shipped one of four detectors; ambient
  and pause are unbuilt residue, no rule refuses them; no "gone quiet" edge
  exists and a timer is forbidden (personality.md:40-42). Brief 455: ambient and
  pause as wordless occasions, `quiet_settled` as a full one. Absent, the robot
  reads for about two hours (READ bypasses the gate, activities.py:1557) then
  sleeps; an IDEA lives six hours (inner_life.py:478); no morning surfacing;
  ORDER 70 `correspond` is an empty slot. Brief 456.
