# Task 210: a new person gets a look, and ends sleep, by the EVENT, not by a greeting (gx10-2 builds; gx10-1 reads step 1)

Box: gx10-2 for the code (`brain/src/brain/body/gaze_policy.py`,
`brain/src/brain/social/moment.py`, `brain/src/brain/turn/gates.py`'s
`RestScalar` and whatever consumes the roster's arrivals in the brain, tests).
gx10-1 for step 1 (the store, read-only) and the publish. Results:
`docs/results/210-a-new-person-gets-a-look-and-ends-sleep-by-the-event.md`, one
file, gx10-1's section first. Author: the planning session, 2026-10-16.
**Serves `docs/architecture/personality.md` sections 3.1 and 3.3** (where the head
looks is a policy, and the person's bids come before the robot's own: an arrival
is the first bid) and the rest paragraph of section 5 ("no initiative ... until a
new person, its name, speech or noise"). It moves the 3.1 row at the publish.

## Ryan, 2026-10-16 18:1xZ, verbatim

"Maybe this is expected, but the robot no longer reacts quickly when I walk in.
Even if we are being conservative with reacting to camera tracks because of the
ghosts, I would still expect a mainly idle robot to at least look at a new track
sooner. Obviously this comes with caveats, not to look away if we're in active
conversation for example."

## Why (the planning session's read of the tree, 2026-10-16 18:2xZ; every citation read this hour)

Nothing in the brain reacts to the EVENT of a person appearing. Two mechanisms,
awake and asleep, and the design says both should.

**Awake and idle.** Openness `available` renders `Explore`
(`moment.py:302-336`, `render`), and `Explore` is "watch the room; check in on a
present face now and then" (`gaze_policy.py:335-341`): the check-in is drawn
from `CHECKIN_S = (30.0, 90.0)` (`gaze_policy.py:177`) and dwells
`CHECKIN_DWELL_S` 1.5 s, so a person who walks into an empty room is first
looked at when the NEXT check-in falls due, 30 to 90 s later, unless one happens
to be due already. `Follow(who)` is named only at openness `engaged` or once the
person's focus reaches the trailing band (`render`, `:320-326`), and focus
builds from interaction on a half-life of about 407 s (`rows.py:377`, the
2026-10-13 change). The driver's `tick` (`gaze_policy.py:822-884`) has no branch
for "a who I have not seen appeared"; a new track is a face frame like any
other. Section 3.3 says "a turn toward the robot is answered with a glance" and
section 1 lists "an arrival" among the events the robot acts on; the gaze policy
does not know arrivals exist.

**Asleep.** Design 67 (Ryan, 2026-10-14: "besides when a new person is detected")
and personality.md:201-202 and :355 say a new person ends sleep. In the code the
only arrival wake is `self.rest.wake(...)` inside the TURN gate
(`gates.py:1643`, `turn.trigger in ("voice", "web", "presence")`), which runs
only when a `presence` turn, a greeting, is submitted; that path is the mind's
presence job under `BRAIN_MIND_PRESENCE_WAKES` (`loop.py:226,290`,
`deploy/brain.env.example:1141` sets it 1, the LIVE value is read from the child's
environ by gx10-1) and only for a wake whose `speaks` is true
(`presence.py:578`). And perception emits `person.reappear`, not `person.enter`,
for a return within `PERSON_ENTER_REFRACTORY_S` 600 s of a leave
(`people.py:160,1200,1236`), so a person moving about the house is an arrival the
greeting path never sees. With decision 68 live (asleep, every policy stops,
tracking too), a sleeping robot in an empty house does not look at him when he
walks in and stays asleep until he speaks. The wake is a side effect of a
greeting that may not come; design 67 makes it a property of the detection.

**The ghosts.** Perception's conservatism is `KNOWN_MIN_AGE_S` 2.0
(`track.py:66`) and the roster's `in_view` (a detection inside 4.0 s). A glance
at a track that then proves a ghost costs one glance; the greeting path's
caution (identity, dwell, refractory) is about SPEAKING to a stranger and stays
where it is. Ryan has said a glance is worth it.

## Ruling (the planning session's)

1. **An arrival glance.** When a `who` not in the driver's recent set appears on
   the roster (perception's `person.enter` or `person.reappear`, or the first
   face frame carrying a new `track:`/`id:` after the 2 s age gate; the worker
   picks the one source that is earliest and already on the wire, and names it),
   and the policy in force is `Explore` or `Away`, the driver glances toward the
   new face within about one second, dwells the glance-aside dwell, and resumes.
   Under `Follow(who)` for a DIFFERENT person (a conversation in progress) there
   is no glance (Ryan's caveat); under `Orient` the reflex finishes first. The
   glance is the lowest rung (section 3.4) and is never a bid: no eyes, no
   antennas, no sound. One glance per arrival; a track that flickers in and out
   is one arrival per `PERSON_ENTER_REFRACTORY_S`-shaped refractory of the
   driver's own (the worker sizes it from the roster's leave gating, 42 s, and
   records why).
2. **An arrival ends sleep by the event.** The rest scalar's `wake("presence")`
   fires on the arrival EVENT itself (the same source as the glance), not only
   inside a presence turn, so it is independent of `presence_wakes`, of
   `speaks`, and of enter-against-reappear. Design 67's words are the spec:
   "a new person is detected". A `stir` is not enough: 68 stops every policy
   while `resting`, and a robot that opens its eyes but does not look is the
   freeze 68 was written to avoid. The greeting path keeps its own wake call
   (idempotent). Being woken by an arrival still produces no bid: the glance,
   the eyes coming up per the rest frame, nothing else; whether it then speaks is
   the one decider's.
3. **No new knob.** The two are the design's own behaviour under 3.1 and 67.
   `BRAIN_MIND_PRESENCE_WAKES` keeps its meaning (whether a greeting may be
   SUBMITTED) and nothing else.

## Steps

1. **gx10-1, read-only, minutes.** For Ryan's arrivals today (voice turns and
   `person.enter`/`person.reappear` rows on the `id:` rung, by hour): whether the
   robot was `resting` at each (the rest rows nearest before), the live value of
   `BRAIN_MIND_PRESENCE_WAKES` in the brain child's environ (that one name,
   printed alone), the count of `presence` turns today against the arrival
   count, and for three arrivals the latency from the arrival row to the first
   gaze frame toward him (`body.gaze` or the relay's rows, by name from the
   census). Kinds, counts and latencies; no text. Written into results 210
   section 1, pushed docs-only, gx10-2 told directly.
2. **gx10-2.** The arrival source chosen and named; the glance (ruling 1) with
   its arms: a new who under `Explore` glanced within 1.0 s of its first frame;
   the same under `Away`; NO glance under `Follow(other)`; one glance for a track
   that flickers three times in 10 s; a ghost (a track that never reaches the
   age gate) glanced at zero times. Reverse-apply: the pre-210 driver under
   `Explore` first looks at the new face only at a check-in, measured as the
   wait in a driven sequence with the check-in draw pinned.
3. **gx10-2.** The wake (ruling 2) with its arms: `resting` true, an arrival
   event, `w` at the wake ceiling and `resting` false on the next tick with
   `presence_wakes` OFF and no turn submitted; the same for a `reappear` inside
   600 s; the greeting path's own wake still idempotent; the 68 arms (asleep,
   every policy stops) still green with no arrival; the reverse-apply on the
   pre-210 source showing the robot still `resting` after the event.
4. The 3.1 audit row and section 3.3's text: the planning session writes the
   prose line ("an arrival is answered with a glance; a new person ends sleep by
   the event") at the landing; the worker moves the row.
5. **gx10-1, the publish** (the gated restart that carries 206 and 208 can carry
   this; the step line names each): the first arrival after the restart read for
   the glance latency and, if the robot was resting, the wake row.

## Acceptance

Results 210 with gx10-1's section 1, both reverse-applies, the arms, the receipt
in the classifier's mode, and the 3.1 row moved. Code to origin when green and
gx10-1 told directly "210 on origin at <hash>". Report once at done. Order on
gx10-2: 208 (in hand), then 210 BEFORE 209, 207, 199, because this is the robot's
behaviour in front of Ryan and those are tooling.
