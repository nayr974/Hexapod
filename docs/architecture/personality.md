# Reachy on Hexapod: how a personality emerges

*The architecture of record for the robot's behaviour: what each system is for,
how they combine, and why. Present tense throughout, as intention. Section 14 is
the audit that says what runs today.*

> **Maintenance contract (read before editing).** This is the vision the
> project builds toward, and it is maintained, not archived. Read it before any
> brief that touches the mind, the social layer, perception's outputs, the body's
> expression or the console, and update it in the same push as any change to how
> a system works or what it is for. Sections 1 to 13 describe the robot as it is
> meant to be, in the present tense, with no build history; section 14 is the
> audit, the one place that says LIVE, BUILT-OFF, NOT BUILT or READ OWED per
> system, dated. Ship dates, incidents and measurements go to `docs/results/`
> and the handoff; constants and knobs live in code with their tests; Ryan's
> rulings live in `docs/RYAN-DECISIONS.md` and are cited here by number. A brief
> names the section it serves; a landing moves the audit row. The source this
> was written from is RRRobot's `docs/personality-architecture.md` (read
> 2026-10-14, read-only), kept where it was right and departed from where this
> project found something better; section 2 of
> `social-autonomy-design.md` records the departures with their reasons.

---

## 1. The thesis

Reachy is a small desk robot that lives with Ryan. Its personality is
**emergent, not scripted**: there is no behaviour tree that says "greet him in
the morning" and no file that says "likes jazz". A set of narrow, honest systems
each does one job (perceiving the room, reading an opening, feeling a mood,
wanting something, mulling over the day, remembering), and the character is
what happens when they run against real life for weeks.

The commitments that recur in every section:

- **Grounded in real signal.** Every disposition traces to something that
  happened: a face that arrived, a sentence he said, a track that played, a
  moment the robot itself lived. Its own speculation is tagged as speculation
  and can never become evidence (section 8).
- **Openings, not clocks.** The robot acts when the person made a moment for
  it (a look, a pause, an arrival, the end of a task), never because a timer
  fired. Cadence emerges from the household, and the household teaches it.
- **Answering before initiating.** Most of social life is answering. A look is
  answered with a look before the robot ever raises something of its own.
- **Affect is a gain, never a command.** Feelings multiply drives that already
  exist. A lonely robot acts sooner on a real reason; it cannot act on
  loneliness alone, because a gain times zero drive is zero.
- **One mouth, one decider.** One process speaks, through one turn engine. One
  gate decides whether and when the robot acts on its own behalf. Everything
  that thinks between turns writes into the robot and never into the air.
- **Precision over recall in perception.** A confidently wrong robot is worse
  than a quiet one. The hot path is deterministic geometry and classifiers; the
  vision-language model is a gated enrichment off it.
- **Gradients, with named hard doors.** Depth, decay, gain and soft saturation
  where a threshold would make a binary personality. The hard doors are few and
  each is Ryan's word: asleep means no initiative (RYAN-DECISIONS 67, 69); mute
  means stop listening and nothing else (27).
- **Every fact is a row, and his words are never one.** Behaviour is readable
  afterwards from the store: kinds, counts, probabilities, times. What he said
  stays in his own conversation; the records of the robot's inner life carry
  lengths and hashes of it, never the text.
- **Knobs are rollout, not modes.** A new faculty ships behind an allowlist
  switch with a way back; old behaviour is replaced, never dual-pathed.

The rest walks the stack: the world coming in (2), the social mind that times
and shapes what the robot does (3), the inner life that runs between turns (4),
the felt state that colours both (5), the ledgers that give it something to
want (6), the memory that makes it one continuous character (7), the firewalls
(8), the hands (9), four traces (10), the console (11), the body plan (12), the
conventions for a new system (13) and the audit (14).

---

## 2. The world coming in: perception and the scene

Everything above perception reasons over rows. Perception's job is to turn the
camera and the microphones into a small set of rows that are *true*, so nothing
downstream has to look.

**2.1 The room model.** One perception process on the brain's box runs the
camera at a few frames a second: face detection, embeddings, a tracker with
hysteresis and resurrection, a gallery of enrolled people and **anonymous
banks** for strangers, so a stranger who visits twice is the same stranger and
introducing them names a bank that already exists. Identity is spelled on
three rungs (`tr:` a track, `anon:` a known stranger, `id:` a named person) and
every migration between rungs is a row that says which way it went. A face
match that loses says by how much: the best score below the threshold is kept
on the roster row and counted by band each tick, every change between named
and unnamed leaves a row, and every new face sample records which bank it went
into, so a night when the robot treats him as a stranger can be read as a
distribution against the threshold instead of an absence (237, live 2026-10-19
16:35Z; the first read: 97 percent of his face's votes clear, the refusals
narrow). Presence is
the detection's age (`in_view` within four seconds) and a roster that outlives
a glance away by tens of seconds, two different zeros. Objects carry persistent
keys across sightings and a bearing in the body's frame, so the robot can turn
toward something it remembers. Every tick writes `room_now`; a dark camera is
withheld and said to be withheld, never presented as an empty room. A head that
does not answer is asked less and less often, on a schedule that tells a refused
connection from an absent host, and the outage is written down once when it
opens and once when it closes, with a counter carrying the rest; the pull loop's
other work keeps its rate while the head is away (229, live 2026-10-19 06:11Z:
24.8 rows a minute and 0.38 ticks a second against 7.4 before the fix). A reader
that has stopped is told apart from a camera that broke: the room record's
age is read before the camera flag, so a record nobody is writing says that
nothing is watching, a fresh record with the camera down says the camera is not
ok, and the first seeing block after a blind stretch says so once, so the robot
does not carry a blind sentence forward as its own (230, live 2026-10-19 by
gx10-1's corrected row).

**2.2 The temporal stream.** The room row says what *is*; two slower readers
say what is *happening*. The scene-event detector captures a moment on
ego-compensated motion and asks the vision model to describe it; the **gist**
once a minute turns the frame into a closed vocabulary (activity, how
interruptible, how many people) that the mind can act on, confirmed across two
reads before it moves anything. The scene's description of a person never
becomes something the robot says to him.

**2.3 The social scene.** The brain keeps one live model of the room as a
state rather than a reading taken per turn: who is here and for how long,
whether anyone is attending to the robot, whether a conversation is over, and
the **openings**: moments at which the robot *could* act. A conversation is an
exchange with a person: it begins and ends on the person's turns on the robot's
own session, and nothing the robot says or thinks to itself (a greeting, a
remark, the inner life's own wake turn or the run it makes) begins one or ends
one; a reflection on a conversation with none of the person's turns in it is
declined, and the moment the scene decides a conversation ended is written down
with the four readings that decided it (220, in the tree 2026-10-17, live at its
publish). An opening is a row
(an attentive episode held for seconds after seconds of not attending; the
first thing said to the room after a quiet stretch; an arrival; a task ending),
written with a hold so the hundred raw attention flips an hour never reach a
decision.

**2.4 Expectation.** Rhythm folds presence, speech and music into weekday and
half-hour cells nightly so the robot has a sense of normal; a live comparator
raises "expected but not" when the day departs from it. Prediction forecasts
the next quarter hour over a closed vocabulary and is scored honestly;
only **surprise** is surfaced, never a stream of guesses. Both feed the agenda
(6) and the inner life (4), never speech directly.

**2.5 Hearing.** Speech is transcribed on the speech box and reaches the
brain as a turn; the decision engine (3.7) answers whether it was addressed to
the robot, to the room, to someone else, or to nobody. Overheard speech is
counted by kind and never answered unless the robot is addressed (Ryan's
word). Non-speech sound is a later sense, not a present one.

**2.6 The body's senses.** Touch on the head is a mute pair and nothing
else (RYAN-DECISIONS 20); the direction of a voice may turn the head.

The rule with teeth: perception makes zero model calls on its hot path, and
only a face event or an addressed utterance wakes the mind.

---

## 3. The social mind: timing and shaping what the robot does

```
 L6  LEARNING (nightly)   people, rhythm, receptivity, motive gains -> parameters, agenda
 L5  EXPRESSION           one action vocabulary -> the body; delivered-or-not is recorded
 L4  DELIBERATION (LLM)   what to say, what a scene means; capped, ambient priority
 L3  THE MOMENT           answer bids; drive x welcome vs cost; openness; the gaze policy
 L2  MOTIVES & AGENDA     drives, curiosity, agenda, obligations, activities -> candidates
 L1  SOCIAL SCENE         who is here, what they do, attention, openings (2.3)
 L0  REFLEX               breathing, the relay's gaze, idle, orient, mood posture
```

**3.1 Reflex and the gaze policy (L0).** The body breathes, blinks and holds a
posture on its own; the brain's gaze policy chooses *where the head is looking*
as a policy, not a target: explore the room with check-ins, follow a person,
glance, look away, orient to a sound. Rest scales and then silences every idle
policy; asleep, every policy stops and the head drifts to a centred sleep pose,
tracking resuming only on a wake (RYAN-DECISIONS 68). Every pose row names
the person the head was being told to look at, under which policy and when
(`who`, `policy`, `who_at`), and a row is written when the target changes as
well as when the head starts or stops, so where the head looked is a record and
not an inference, and arrival-to-first-look is one join (210 step 3, in the tree
2026-10-17, live at its publish). The person the head follows is named by the
roster key perception itself keyed the room by, so a face the robot is talking
with is followed whether or not it has a name yet, and an unknown face is held
to the same decay as a known one (224, in the tree 2026-10-19, live at its
publish; Ryan 2026-10-18: "It should still track and look at a face that it is
in an active conversation with, following the same decaying logic as with a
known face"). Focus on a person decays
with interaction, so the robot does not stare (26.6): only the person's own turn
(or the robot's reply to it) resets the decay, never the robot's own activity;
and a look is worth its held duration, a glance barely registering and a look
held for seconds counting strongly, so attention is a ramp and not a tally of
flips (227, live 2026-10-19 06:11Z; Ryan 2026-10-18: "A brief glance should
barely register. Prolonged looking for 5-10 seconds might strongly increase
its rate"). The looks away that belong inside following are 226's, not yet
built.

**3.2 Openness (the visible state).** One variable, rendered as a motion
pattern the person can read without asking: *available* (exploring with
check-ins), *engaged* (following, with glances away: a timed state inside the
follow itself, never a change of policy, every 15 to 40 s while attention is
high and 6 to 12 s as it trails, the band stretching as the robot rests and
halving while it speaks, each glance one goal held for a second or so and then
back; and when no glance comes the counters say why, the band or nothing wired;
226, live 2026-10-19 19:44Z, measured at 2.6 glances away per minute of
following against a band of 1.5 to 4.0), *absorbed* (in its own
activity, a look still answered one rung lower), *withdrawn* (toward a person
who asked for quiet, until the cooldown), *resting*. It is written on change
and persisted, so the robot's body says what its gate is doing.

**3.3 Answering first.** The person's bids come before the robot's own: a turn
toward the robot is answered with a glance, then antennas if it holds; a
sentence to the room gets a glance after a quiet stretch and is then
habituated; an address goes to the turn system. Answering happens in every
openness but resting, and its outcomes are learned separately from the
robot's own initiations. An arrival is the first bid: a new person is answered
with a glance when the robot is awake and ends sleep by the event itself, before
any greeting; the greeting, if one comes, is a separate act, and at most one
wake per visit speaks (210, in the tree 2026-10-16, live at its publish). The
glance is gated on the person being minted, never on a timer, so a stranger is
looked at on the first frame rather than at the next check-in up to ninety
seconds away, and the robot never glances at the person it is looking away from
(210 step 5, in the tree 2026-10-17, live at its publish).

**3.4 Motives and the agenda (L2).** Wants are candidates with a value in one
cost unit: connection (from the needs), curiosity (a new object, a changed
activity, an open question), an **agenda item** to raise, care (a long absence,
a missed routine), an own activity to continue, rest. A candidate states its
target, value, the lowest rung that serves it, a shelf life and an optional
must-by. Wants below threshold accumulate as pressure rather than vanish; a
candidate that lost only to availability is held and retried at the next
opening. **The agenda is the one list** of things the robot means to bring up,
and the only path from wanting to speech: the nightly faculties, intentions,
rituals, the inner life, own activities and deliberation all write to it, and
the moment is the one thing that spends it. An item raised and not taken up is
not raised again that day.

**3.5 The moment (L3).** On an opening the gate decides, deterministically:

```
drive   = max(0, value + pressure - dampers)      dampers: quiet hours, told to hush,
                                                   rest depth, recency, a live conversation
gain    = affect gain, clamped to <= 0 at night
welcome = P(this person receives this rung well | person, rung, context), learned
benefit = drive x (1 + gain) x welcome
intrude = cost(rung) x availability penalty x (1 - welcome)
act     if benefit > intrude, at the strongest live opening, one draw per episode
```

A damper that dominates zeroes the drive and no gain recovers it. (Of the
dampers listed, quiet hours and recency are weights of the mind ROUTER's copy
of this formula; the social gate applies rest, told to hush and a live
conversation, meets night through the gain clamp and sleep, and holds a repeat
by discharge and one draw per episode; 2026-10-16, gx10-2's census.) The ladder
is ordered by motion on this body: a glance, a perk of the antennas, a short
non-lexical sound, a small display of emotion, one short remark, a question.
Escalation climbs one rung per attentive episode on a positive response and
drops the candidate on a negative one; the lowest rungs are never blamed for
a rebuff. Night is energy, not a gate: it lowers the gain and brings sleep
sooner (26.2). There is no daily cap on acting (26.5). Asleep, the robot
initiates nothing and makes no bid for attention; only a new person, its
name, speech or noise end sleep (67). A small exploration probability keeps
trying a person the robot has stopped bidding to, so it can learn the answer
changed.

**3.6 Deliberation (L4) and expression (L5).** Only when a rung needs words
does a language model enter: a capped, abortable job asks for one sentence or
a question, and may decline. Scene interpretation runs the same way on a
confirmed change. Every act is composed from one vocabulary (gaze, emotion,
sound, speech) and recorded with whether it was delivered; outcomes are scored
only on delivered acts. No emotion frame while speaking; none while resting.
The words job is handed the want it speaks for, the item's subject and where
it came from, so the sentence is that want in the robot's words; a remark asked
for without its want is the room's clock read aloud (213, 2026-10-17, on Ryan's
observation that every remark had become a time-on-task line).

**3.7 The decision engine: the snap judgement.** A second, small model on the
speech box answers the closed questions with a calibrated probability per
option in a tenth of a second and generates nothing: was that addressed to me;
did that reply land; is this worth raising now; has the conversation ended;
which activity is that; is that interruption a stop or a backchannel. It is
used where a decision is closed, made from text the brain already has, made
often, and recoverable if wrong; never for a continuous quantity, an open
vocabulary, or anything whose error is an outage. It fails open to today's
path and writes a row saying so. It is the robot's snap judgement; the
language model stays the robot's words.

**3.8 Learning (L6).** Nightly: two receptivity posteriors per person
(answered, initiated), never pooled, discounted so they are a window and not a
count; motive gains as the nightly pass's numeric output, moved only on lived,
answered moments; rhythm; agenda housekeeping. Strangers may reach every rung
from the shared prior and nothing about them is kept past the visit (26.3).

---

## 4. The inner life: what runs between turns

The robot has a life when nobody is talking to it, and this is where its
character is made. The inner life never speaks and never moves the body. It
**writes**: into mood, into moments and memories, into curiosities and the
agenda, into its own notes. What it wants to say goes on the agenda, and the
moment (3.5) chooses when, so the sleep and quiet rules hold over it by
construction and there is still one decider.

**4.1 Mulling.** Mulling is a want, and the one gate spends it (Ryan,
RYAN-DECISIONS 83, 2026-10-16: "There should be no hard gate on inner life ...
No hard counters or timers, only triggers and pressure up or down on needs").
The inner life is a candidate kind, `mull`, put to the same gate as speech
(3.5): its value is the stimulation need's level (5.2) plus the pressure each
event adds, a conversation ending, a topic arriving (a briefing; something
genuinely new in the frame by SEV's novelty score and never an object
re-detection, RYAN-DECISIONS 75, the scene trigger off until that score feeds
it; an overheard subject it may act on), a curiosity touched; events are
pressure that accumulates, never a trigger that fires once and vanishes. Its
dampers are the gate's own: rest (asleep, the robot does not mull, which is
how "not while sleeping" is met, 81 and 67), told to hush, a live conversation,
and the recency of his own turn fading over about two minutes (85). Night
reaches it as energy and not as a clock (26.2): sleep comes sooner at night, and
a robot awake at 3 a.m. with a starved need thinks, because nobody is there to
pay for it. The need itself is never zeroed (a need zeroed is not a need
damped); it is discharged by the pass, so one mull earns the next only after
the ramp climbs back. (Corrected 2026-10-16 09:33Z: the first text named quiet hours
and recency as dampers of this gate; those weights are the mind router's, not
the social gate's, gx10-2's census for 202. Corrected again 2026-10-16 12:13Z, from the live robot: in production the sleep hold is `_initiate`'s early return before the candidate drain (`moment.py:1979`, 171 step 2's door), three doors before the gate, so the gate's own `resting` refusal is reached only when driven directly; the behaviour is the same and that door writes no occasion row, so the sleeping hours are unrecorded until 206 lands; gx10-2's and gx10-1's reads of the first night.) Its cost is a model
call's engine time against his turns' latency, priced in the gate's unit
between a remark and a question; a completed pass discharges the need and a
refused engine call discharges nothing, so an outage spends no thinking. There
is no hourly count, no minimum gap and no daily cap of ideas: what bounds the
faculty is the need discharging when fed and the cost it must clear, which
self-limits without counting. (Before 2026-10-16 the inner life was built
beside the gate: event triggers behind a restless floor, a 30-minute gap, six
passes an hour, eight ideas a day and a two-minute silence after his voice,
with the need itself zeroed at night; results 200 names each and the term that
replaces it; briefs 201 and 202 are the move.) The pass runs on its own hidden
session with the full tool list (RYAN-DECISIONS 70; read-only is enforced where
a tool would run, not by hiding the tool) and the memory, briefing and research
tools. It reads what was said, what it noticed and what it feels, and produces
effects, never a transcript for anyone: a feeling (an emotion episode), a note
(a moment worth keeping), a reflection or a memory, a question (a curiosity),
an idea to bring up later (an agenda item with its best moment), a step on a
goal. **An idea whose moment it cannot name is still an idea**: the moment is
a routing hint and the agenda has a default for an item that expresses no
preference, so a line naming a moment outside the closed set is kept under
that default and counted, and the only idea refused is one with no subject
(189; before it, three ideas were written in one hour and all three thrown
away, which is the half of decision 71 Ryan named last going silently missing).
A pass that thinks about a conversation is shown that conversation: the
exchange's own turns, bounded by its span and stamped on the robot's clock,
ride with the pass into its hidden session, whose own rows never carry his
words (214, 2026-10-17: a pass asked to reflect on a conversation it could not
see concluded there had been none).

**4.2 Research.** The inner life may look things up on its own: a curiosity
resolved by search with a citation, a briefing item followed, a question Ryan
asked that it could not answer at the time. Resolution carries provenance
(heard, seen, searched) and an answer without a source is refused. A real
resolution discharges restlessness exactly as a conversation would.

**4.3 The reflective faculties.** On their own refractories, on the same
harness: **loom** (realisations about patterns in the lived record), **reverie**
(imagined futures and wishes), **replay** (a better way an exchange could have
gone, leaving a primed prior and a small residue in mood), **preoccupation** (a
standing concern that stays on its mind and arms a question until a voiced ask
cools it), and the **hypothesis ledger** (conjectures tallied against evidence,
with a graduation bar high enough that almost nothing graduates). Each writes
through its own budget and is tagged reflective, so it can never masquerade as
lived ground.

**4.4 Own activities.** Alone, the robot has its own business: watching the
room, reading (silent research on its curiosities), dozing, and music for
itself under a hard-bounded rule (the office zone, low volume, early evening,
someone present, never during a conversation; 26.4). An activity is chosen by
pressure (weight, recency damping, availability), never by a rotation; each has
a body signature (an absorbed gaze pattern with its own tempo) so a watching
robot and a reading robot look different; its residue becomes agenda items;
doing something alone genuinely satisfies restlessness, logging "nothing to do"
does not. After a conversation ends the robot returns to an activity rather
than staring.

**4.5 The eyes of the inner life.** A scene interpretation may carry the
current frame, gated by events and a cap, and habituates: a sustained oddity is
noted once and then held at low salience instead of re-alarming every pass.

---

## 5. The felt state: affect as gain

Feelings are real state with real dynamics, and their whole downstream
influence flows through two channels: *colouring* (the live self block the
model reads every turn; the prosody and the emotion tags in speech; the body's
posture and antennas, pushed on change) and *gain* (the multiplier at the
gate). Feelings never fire behaviour directly.

**5.1 Mood.** Core affect (valence and arousal) decays toward a circadian
baseline that the nightly pass shifts a little toward yesterday's tenor; named
emotion episodes flare and decay on half-lives that depend on their source.
Everything nudges mood through two shared hooks: arrivals, music, being spoken
to warmly or rudely, a curiosity resolved, a goal stepped, the inner life's
own reflections. A stance is derived every tick; readiness is the term that
feeds the gain, and sadness leaves readiness alone, so a sad robot is quieter
in tone, not unwilling.

**5.2 Needs.** Three homeostatic needs, each a pure function of the ledgers:
connection (presence-weighted time since a real exchange; busy is not
neglecting), stimulation (the boredom clock, discharged by an exchange or a
real solo accomplishment), growth (days since progress on a goal or a
curiosity). The most starved need colours which candidates win; growth points
but never pushes speech. The needs grow on the robot's energy: while the house
sleeps they ramp slower, by the same night curve that deepens its rest, a
gradient and never a clock window, so a robot alone all night is drowsy rather
than starved (212, ruled by Ryan 2026-10-17, RYAN-DECISIONS 86).

**5.3 Tastes and opinions.** The robot's likes are its own, not mirrored from
Ryan: charges per target with confidence gates, fed by its own voiced
verdicts, and concept-tastes about kinds of moments minted only nightly from
repeated evidence and applied live as a gain. Opinions are discrete verdicts
pinned to the moment that earned them; how Ryan likes things done rides the
always-loaded context so a request is executed his way without asking.

**5.4 The body: soma and rest.** Soma is interoception: a handful of vitals
(sight, room sense, the engines' reachability, memory, disk, the inner life's
own health) surfacing as first-person transition beats and a body line only
when something is off; a deliberate camera-off reads as sleep, not injury.
**Rest** is a wakefulness scalar that decays on a time constant (faster at
night) into a continuous depth: it slows cadences, damps the gate, slumps the
body, and at full depth engages the name gate and the sleep rule (67, 69): no
initiative, no bid for attention, the head centred, until a new person, its
name, speech or noise. Being addressed rouses more than overhearing. The robot
can choose to doze when asked, honoured after the goodnight lands.

Everything here obeys one law: **modulate, never command.**

---

## 6. Wanting: the forward-pointing ledgers

Deterministic ledgers give the robot things to want, wonder, commit to and
repeat. Each does its lifecycle in plain code, spends at most one model call in
the nightly pass, surfaces through the self block and the agenda, and is
written by tools the model calls as itself.

**6.1 Goals.** A few self-set goals with horizons and kinds (project,
practice, relational). Every next step is a concrete revisit cue, never a
holding posture, and a project goal closes only on a real artefact: prose
cannot complete a project. The focus goal rides the self block; raising a goal
with Ryan is an agenda item that needs a good moment and a bright mood.

**6.2 Curiosity.** The intake queue of real open questions in three budgets
(durable, ephemeral, reflective) so a fleeting wondering cannot evict a
standing one. Questions come from the inner life, the scene (a new object, a
changed activity), rhythm deviations and the nightly pass; they resolve by
search, by looking, by observing or by asking Ryan, with provenance, and a
person-fact from a single source lands quarantined until recurrence confirms
it. Resolved questions graduate into memory, an interest or an opinion and
retire behind a refractory.

**6.3 Intentions.** The "when X happens, do Y" ledger, because the model's own
memory will not hold a plan across a gap. Triggers must be perceivable
(an arrival, a departure, an object appearing, music starting); actions must be
doable (look, say, play, search). A due intention is an agenda item with a
must-by that clears any availability short of a hard door; one carrier per
opening; the refractory stamped before the act so nothing fires twice. A plan
Ryan stated on the record may be asked back in his own words; an unknown actor
triggers nothing aimed at a person.

**6.4 Rituals.** Recurring social beats (the morning greeting, the welcome
back) grown from observed arrival patterns, confirmed only after the occasion
recurs across real days, honoured by a claim-and-honour transaction so a beat
cannot fire twice, starved if claimed and never spoken. A ritual fires on an
occasion that earned itself; an intention fires on an event.

---

## 7. Memory and becoming: one continuous character

**7.1 The three tiers of context.** Live perception (the room, now, freshness
gated), live self-state (mood, stance, needs, rest, composed per turn from
`state`; the focus goal, the open question and the relationship line are
intended lines of it, not yet composed: audit 7.1), and stable identity (the
principles, the standing interests, the life story, the one tier loaded from
files at start and surfaced topically). Stale perception is withheld and said to be withheld.
Every clock the context shows is one clock, the robot's zone, named: the Now
line, a recalled line's stamp, a history line's, a briefing's, so a memory and
the present never disagree about what time it is (211, 2026-10-16: a recalled
line rendered its stored UTC stamp beside a local Now line and the inner life
spent a pass on the gap).

**7.2 Recall that arrives on its own.** Memory reaches conversation without a
tool call: a fast leg on the turn's critical path over the corpus and this
conversation's spoken turns only, and a warm cache between turns that
distils the most relevant memories into first-person lines, injected with
decay so a fact cannot resurface turn after turn. The inner life's and any
work session's text is excluded from conversational recall.

**7.3 The nightly becoming.** Once a night the day is comprehended once: the
deterministic digest (who was around, what played, what the mood did, which
replies were actually heard), the robot's own notes from the inner life, and
the lived record of what Ryan said and planned, in one model call producing a
neutral digest. Then the faculties integrate from it in a fixed order, each
stamped, each with its own deadline, a failed one recorded as a gap its
dependants can see and retried for the same date: lived capture first, then
mood carry-over, interests, goals, curiosity, ask-arming, relationships,
fact promotion, rituals, intentions, the autobiography, concept-tastes,
receptivity, and motive gains (intended; no step exists yet, audit 3.8). One
comprehension, many integrations. A leg whose model never answered, whether the
engine was down or the robot was speaking and the call was held, is not a
failure of the leg: it is stamped deferred and offered its date again at the
next window for up to three days, then abandoned with the count, so a bad
minute at the scheduled hour or a boot into a loading engine costs a night's
delay and not the day (232, in the tree 2026-10-19, live at gx10-1's next
restart). A leg that reached a model and did not do its job is an error, and
stays one.

**7.4 The autobiography.** Day episodes, narrative threads woven into the
story, eras clustering the threads into named chapters of the robot's life,
minted nightly and committed weekly; relationships kept as a warm one-line
default, a fuller card, typed decaying facts, and an archive that honours
"forget" completely. The identity file is to be self-authored weekly under a
human-owned floor, a marker-bounded region the pass may realign toward but
never edit (intended; today the file is a hand's and the guard has no caller,
audit 7.4).

The conversation forgets at the session rollover; the character remembers.

---

## 8. The firewalls: keeping emergence honest

Emergent systems fail by feeding on themselves. The one-way valves:

- **Reflective is not lived.** Loom, reverie, replay, the inner life's own
  notes and anything an activity produced are source-tagged and excluded from
  the lived ground the nightly pass treats as fact.
- **Only what was heard was said.** A reply's spoken outcome is on its row; an
  unspoken or cut draft is never remembered as something the robot said, and a
  realisation nobody heard does not become a memory of having said it.
- **Recognition cannot learn.** Live taste recognition applies a gain and
  never moves a charge; only the nightly pass learns.
- **Provenance and quarantine.** A fact from one mention enters visibly
  unconfirmed until recurrence promotes it.
- **No identity, no fire.** An unknown actor triggers nothing aimed at a
  person; a stranger's receptivity is the shared prior and dies with the visit.
- **Private sessions.** The inner life's session is excluded from recall, so
  background thought never leaks into "remember when you said".
- **Read-only is mechanical.** A tool the robot may not use on its own turn is
  refused where it would run, counted, and the executor is never invoked.
- **The echo cut.** No reader of the scene re-reads the robot's own previous
  caption as evidence of the room.
- **His words stay his.** No row of the inner life, the social layer or the
  decision engine carries his text; lengths, hashes and kinds only.

---

## 9. The hands: tools and being useful

One tool registry holds every executor; a turn is offered all of it and a
forbidden call on a robot-started turn is refused at execution. The utility
surface: **memory** (routed by kind: a fact about a person, how Ryan likes a
thing done, a general fact, a moment worth keeping; all of it surfaces later
through recall), **eyes on demand** (the current frame to any turn, looking is
not acting), **the briefing** (news and weather fetched every three hours and
summarised once into about five stories chosen by what the robot knows of him,
his people record, his recent threads and the newest digest of his days it has,
whatever that digest's age, with its date beside it, served read-only to every
turn; 223 live 2026-10-19 06:11Z and 238 live 2026-10-19 21:03Z; Ryan:
"the last successful is fine, no matter how old"), **looking things up** (web search and fetch with citations, and a
one-shot on the strongest model for a genuinely hard question), **the home**
(lights, climate, media, done the way he likes), **music** (asked-for play
through Roon, distinct from the hard-bounded solo player), and the
**self-controls** (rest on request; mute, timed brain-side because a deaf
robot cannot hear "unmute"). Utility is not a separate mode: a request rides
the same turn engine as a greeting, and the useful work becomes lived
material (the track asked for becomes a taste receipt, the person introduced a
relationship, the thing looked up a resolved curiosity). Serving and becoming
are the same loop.

---

## 10. Four traces

**Someone walks in.** Perception's tracker confirms a known face: a
`person.enter` row, the scene's arrival opening, a mood nudge. Rituals may
have an item due (the morning greeting, confirmed over days); the agenda may
hold an ask the nightly pass armed for his arrival, still subject to its own
guards (identity confirmed, the subject not in the room, once a day). The
moment answers his first look with a glance, reads the opening, and if the
greeting's benefit clears its cost it is one sentence, coloured by the stance
line, carrying the armed question or not. The exchange resets the connection
need, stamps the ritual honoured, and the moment lands where the night will
read it.

**An afternoon alone.** The room is empty, so nothing appraises and the gist
keeps the scene fresh at its slow rate. Stimulation climbs. The inner life
picks reading: it takes an open curiosity, searches, resolves it with a
citation, writes the answer as a memory and an idea for the agenda ("when he is
back and not busy, mention what the kettle's thermostat is called"), and the
accomplishment discharges stimulation. The body reads: a fixed spot, slow
saccades, low arousal. Nothing was said. The console's inner-life panel shows
the thought; days later it shows up in the character.

**"When the music's on, play him that track."** The plan is formed in
conversation and registered as an intention with a perceivable trigger and a
doable action. Days later music starts; the scanner matches; the agenda gets an
item with a must-by; the moment takes it at the next opening involving him and
the act happens at the right moment, something no context window could have
held across the gap. Had the trigger been "when he's happy", registration
would have refused and reshaped it.

**The night.** At the nightly window the day is comprehended once. Mood's
baseline shifts a few hundredths toward yesterday's tenor. An interest
strengthens because the music actually played. A goal's next step becomes a
revisit cue. Two asks are armed for the morning. A concept-taste inches up
because "companionable quiet" happened again. Receptivity's posteriors move
on the acts he answered. The story thread gains heat. The session store rolls
over and the conversation forgets; the character remembers.

---

## 11. Watching the mind work: the console

The console is an observatory, not an admin panel, and its organisation is a
model of the mind: **World, Perceive, Feel, Think, Act, Remember.** Every
faculty gets a view and, if tunable, a knob; a faculty that cannot be watched
cannot be trusted. State reaches the page through read-only views of the
store; live events stream over one channel shared with the chat, which is a
first-class turn client on the same session as the robot's voice, so the
console chat and the spoken conversation are one conversation. The chat panel
renders what is being streamed, and a reply that errors is labelled, never
quietly removed.

**The one channel is scoped by session, on the server.** A client says which
sessions it is for and the brain sends it those and the events that belong to
no session at all; the default is the conversation, and every session has to
be asked for by name. A filter in the browser is a belt, because what a
browser drops has already crossed the wire.

**The inner life (4.1) is reviewable in the chat, collapsed** (RYAN-DECISIONS
75: "maybe in the chat but a minimized by default that could be expanded").
Its passes sit in time order among his own turns as one dim line each --
what triggered the pass and what it wrote down, from the pass's own ledger
row and never from a guess -- expanding to the frame it was given and what it
thought, marked as the robot's own session. Collapsed is the default on every
load; which entries a viewer has opened is that viewer's own convenience and
is never shared state. Nothing of a pass streams: the robot's private
thinking does not type itself into his conversation.

---

## 12. The body plan

Three application processes on two boxes and a Pi, each degrading gracefully
when a peer is down:

- **The body** (the Reachy Mini's CM4): microphones, speaker, camera, head,
  antennas, eyes, touch. It streams speech to the speech box, voices the
  streamed replies, renders gaze, emotion and rest frames, and runs no
  language model.
- **The brain box** (gx10-1): the brain (the turn engine, the tools, context,
  the scheduler, the mind's jobs, the social layer, the console, the store) and
  perception (faces, identity, objects, the gist, the scene-event detector,
  gaze), beside the robot's main language model.
- **The speech box** (gx10-2): transcription, speech synthesis, the second-tier
  model the ambient faculties use, and the decision engine; turn-end detection
  lives here.

The boxes and the Pi share one switch; access between the boxes is Ryan's to
grant, by key, never by an open listener. Everything the robot knows about its
day is one SQLite store on the brain box, append-only where it records and
state where it describes.

---

## 13. Conventions for a new system

A faculty joining this architecture:

1. **Serves a section of this document**, named in its brief, and the audit
   row moves when it lands.
2. **Feeds the stack, never bypasses it.** Wanting surfaces as a candidate or
   an agenda item; speech happens only through the moment and the one turn
   engine; thought between turns writes and never speaks.
3. **Writes rows a census can read**: declared keys in both key modules, kinds
   and counts and never his text, a row or a counter on every fail-open path.
4. **Grounds in real signal** and tags reflection as reflective.
5. **Prefers gradients**; a hard door needs Ryan's word.
6. **Consolidates through the nightly pool** with its own deadline and gap.
7. **Ships behind an allowlist knob** with a way back, replacing old behaviour
   rather than dual-pathing it, names the cleanup that collapses the knob, and
   lists the knob in 13.1 beside the system it gates.
8. **Is tested the project's way**: fixtures built by calling the writer, the
   defect reproduced on the pre-fix code, the sequence and not the predicates,
   the whole tree before any publish.
9. **Gets a console view.**
10. **Degrades to yesterday's behaviour** on any failure: a dead camera, a down
    engine or a stale row produces the pre-feature behaviour, never an error
    the person sees.

### 13.1 The switches

Every `BRAIN_MIND_*` and `BRAIN_SOCIAL_*` name the brain reads, beside the
system it gates and the section that describes it. A switch exists so a faculty
can be turned off cleanly if it misbehaves, never so the robot has modes; its
live value is a box read (the child's environ, one name at a time) and belongs
in a results file, never here. A name read by the code and absent from this
table is a system nobody is maintaining, and the record check (brief 179) says
so.

| switch | gates | section |
|---|---|---|
| `BRAIN_MIND_LOOP` | the whole mind loop: the affect ticks, the residents, presence, the agenda, the reflective faculties | 4, 5 |
| `BRAIN_SOCIAL_SCENE` | the social scene and its openings | 2.3 |
| `BRAIN_SOCIAL_MOMENT` | openness, focus, the moment's gate; supersedes the old appraise and route jobs by name | 3.2, 3.5 |
| `BRAIN_SOCIAL_ANSWER` | answering the person's bids (glance, perk) | 3.3 |
| `BRAIN_SOCIAL_SPEECH` | words for a rung 4 or 5 and the proactive submitter; the agenda's collection rides it | 3.4, 3.6 |
| `BRAIN_SOCIAL_INTERPRET` | scene interpretation (L4 job 2) | 3.6 |
| `BRAIN_MIND_PRESENCE_WAKES` | perception's arrival and stranger-dwell events wake the turn system | 2.1, 10 |
| `BRAIN_MIND_YIELD` | an ambient model call yields to his voice turn | 3.6 |
| `BRAIN_MIND_APPRAISER_TIER`, `BRAIN_MIND_APPRAISER_PRIORITY`, `BRAIN_MIND_APPRAISER_TIMEOUT_S` | the model call of the superseded appraiser (the old S1); kept for the way back | 4.1 |
| `BRAIN_MIND_PROPOSER_SESSION` | the hidden session the inner life's turn runs on | 4.1 |
| `BRAIN_MIND_INNER_LIFE` | the inner life: the mulling pass, its THREE triggers (four until 189 disabled `scene_change` under RYAN-DECISIONS 75, 2026-10-15), its effects and its research | 4.1, 4.2 |
| `BRAIN_MIND_LOOM`, `BRAIN_MIND_REVERIE`, `BRAIN_MIND_REPLAY`, `BRAIN_MIND_PREOCCUPATION`, `BRAIN_MIND_PREOCCUPATION_RECHECK`, `BRAIN_MIND_BELIEF` | the five reflective faculties, and preoccupation's re-check pass | 4.3 |
| `BRAIN_MIND_WRITEBACK`, `BRAIN_MIND_LOOM_WRITEBACK`, `BRAIN_MIND_REVERIE_WRITEBACK` | a VOICED realisation folds back as a moment; unvoiced ones never do | 4.3, 8 |
| `BRAIN_MIND_PREDICT`, `BRAIN_MIND_PREDICT_CONSUME`, `BRAIN_MIND_PREDICT_LIKELY_NEXT`, `BRAIN_MIND_PREDICT_OFFERS`, `BRAIN_MIND_PREDICT_PRIORITY`, `BRAIN_MIND_PREDICT_TIER` | the prediction faculty, whether its surprise is consumed, whether it offers agenda items, and its model call | 2.4 |
| `BRAIN_MIND_INTENT`, `BRAIN_MIND_INTENT_TIER` | intention extraction from what he said, and its model tier | 6.3 |
| `BRAIN_MIND_CURIOSITY_CREATE` | a note from the mind becomes a curiosity | 6.2 |
| `BRAIN_MIND_CURIOSITY_DECAY` | curiosity's decay tick | 6.2 |
| `BRAIN_MIND_TASTE_VERDICTS` | taste verdicts mined from the robot's own voiced replies | 5.3 |
| `BRAIN_MIND_REST_BEATS` | soma and rest transition beats admitted to the self block | 5.4 |
| `BRAIN_MIND_SCROBBLE` | the music scrobble that feeds taste and the daily digest | 5.3, 9 |

---

## 14. The audit: what runs today

Dated 2026-10-19 (2.1 ALSO now carries 227 act one's and 229's annotations, gx10-1, 2026-10-19, landed on the room-model row in the 225 records push: 227 act one is the per-episode median yaw ratio published on `person.attentive_flip` with a six-band `tick_summary` distribution on Ryan's own threshold edges, `ATTENTION_YAW_MAX` unchanged at 0.35 and the cone's row EMPTY as ruled, plus `ATTENTION_AWAY_MIN_S` 10.0 taking his evening from 31 episodes to 26 through the real tracker; 229 is the head fetch backing off on two ceilings by failure class with one row per transition and a counter for the rest, 24.83 rows a minute becoming 1 and 0.38 becoming 7.40 ticks a second. **Both were deferred to "230's 2.1 move" by results 227 section 14 and results 229 section 12.1, and 230 added a THIRD 2.1 row instead of annotating this one, so neither had landed on any row until now** -- the deferral pointed at nothing; 2.1 moved by 225, gx10-1, 2026-10-19: a read leg bound at start rebinds when the store arrives -- the boot race that left the pose reader on its stub for 34 minutes with Ryan in front of the robot, repaired at the sink so the bound method a reader took at start follows it into the store, and read live through a deliberate wrong-order start in one process; the face-chain half of that arm is OWED (results 225). **It is the FIRST of the three `| 2.1 |` rows, the room model's own**; rows 2 and 3 are byte-identical to origin's, gx10-2's 230 row among them. AND AN OWED STATE RATHER THAN A MOVE: 227 act one's yaw-ratio annotation and 229's camera-leg annotation were BOTH deferred to "230's 2.1 move" (results 227 section 14, results 229 section 12.1), and 230 added a THIRD 2.1 row for its own claim instead of annotating the room-model row, so neither annotation has landed on any row yet -- 225 did not take another task's annotation onto the row it moved, and both are written out verbatim in their own results files for whoever lands them; 3.1 moved by 227, gx10-1, 2026-10-19: the focus inputs re-tuned on RYAN-DECISIONS 93 -- only his turn resets focus, and a look is worth its held duration with a glance under two seconds earning exactly nothing; the stare measured first at 54 min 42 s unbroken and attributed to three layers, with the cone's row left EMPTY and labelled as ruled. 229 LANDED IN THE SAME PUSH AND MOVED NO ROW HERE: its 2.1 room-model annotation (the camera leg's head fetch backing off on two ceilings and writing the outage down once; 3,525 rows in 141.9 min becoming 2, the tick rate 0.38 to 7.40 a second, measured with its control, the closing row owed) goes onto the 2.1 row with 230, gx10-2's, which was already inside a receipted tree when 229's record was written, so the row is moved once and not twice; results 229 carries the figures and the cross-reference; 9's briefing row moved by 223, gx10-2, 2026-10-19: the summary is chosen by what the robot has learned of him and the one-per-heading floor is gone on RYAN-DECISIONS 91; 9's Roon row moved by 222, gx10-2, 2026-10-19: the keepalive wrapper at our boundary, the seam the class because a reconnect rebuilds the socket; 3.1 moved by 224, gx10-2, 2026-10-19: the gaze frame carries the roster key, so an unrecognised person in conversation is followed; the pinned limitation flipped and the Pi needs no version; 3.2 corrected to BUILT-OFF on Ryan's observation and the tree's own pin, the planning session 22:14Z; 9's Roon row and 4.4 moved by 221, gx10-2, 2026-10-18: two of the six Roon tools could never have worked and the suite was green over them, and 4.4's "transport NOT BUILT" clause had been stale since 215; 9's Roon row moved to LIVE on gx10-1's pairing read, the planning session 00:00Z; 2.3 and 4.1 moved by 220, gx10-2, 2026-10-17: the scene's last-turn read took any `role='user'` row in any session, so the robot's own utterances and the inner life's own wake turn each began a conversation of nobody's and ended it 25 s later; six such reflections in four hours measured by gx10-1; 2.4 and 9 annotated by 218's measurements, gx10-1, written by the planning session 19:56Z; 3.1 moved by 210 steps 3 and 5, gx10-2; 4.1 noted by 217, gx10-2, the two fossil `/health.mind` fields removed with their job [THREE by results 217 section 1: `last_tick`, `last_appraisal`, `proposals.pending`; the planning session, 2026-10-17 16:36Z]; 9 moved by 215 and 216, 3.1 by 210 at its publish, the planning session, 2026-10-17 00:07Z; 4.1 moved by 202, again by 206 and again by 214, 3.6 by 208; gx10-2. **Both were marked IN THE TREE, NOT YET LIVE and are now LIVE**, published in gx10-1's 21:29:34.474Z restart at `904a52570a82`; the stamps are the `brain_started` row's.; 9's Roon row and 4.4 moved by 221, gx10-2, 2026-10-18: two of the six Roon tools could never have worked and the suite was green over them, and 4.4's "transport NOT BUILT" clause had been stale since 215;3.6 moved TWICE by 219's landing, gx10-1, 2026-10-18, and the two claims are kept apart in the row: 213's half was marked "BUILT ... NOT YET PUBLISHED" while 213 was already running, so it is corrected to LIVE from the 2026-10-17T16:39:07Z brain restart, the first after `ec4bb327`; and 219's half is the new landing, live from the ordered restart at 2026-10-18T02:28:57Z (brain) and 02:28:59Z (perception), `fed7e580`, tree `71c54ef2` -- the want travels as the faculty's exact store key and is resolved to the robot's own question before it is quoted, and a remark's speech is held to its terminal and released only within 400 characters or refused `overlong`. **3.6's 30-minute trunk arm remains owed INSIDE the row and 219 did not touch it.** 9's Roon row moved to LIVE on gx10-1's pairing read, the planning session 00:00Z; 2.3 and 4.1 moved by 220, gx10-2, 2026-10-17: the scene's last-turn read took any `role='user'` row in any session, so the robot's own utterances and the inner life's own wake turn each began a conversation of nobody's and ended it 25 s later; six such reflections in four hours measured by gx10-1; 2.4 and 9 annotated by 218's measurements, gx10-1, written by the planning session 19:56Z; 3.1 moved by 210 steps 3 and 5, gx10-2; 4.1 noted by 217, gx10-2, the two fossil `/health.mind` fields removed with their job [THREE by results 217 section 1: `last_tick`, `last_appraisal`, `proposals.pending`; the planning session, 2026-10-17 16:36Z]; 9 moved by 215 and 216, 3.1 by 210 at its publish, the planning session, 2026-10-17 00:07Z; 4.1 moved by 202, again by 206 and again by 214, 3.6 by 208; gx10-2. **Both were marked IN THE TREE, NOT YET LIVE and are now LIVE**, published in gx10-1's 21:29:34.474Z restart at `904a52570a82`; the stamps are the `brain_started` row's.) **No row is READ OWED:** 184 settled six, and 177 section 10 settled the last two (row 8's `refused_read_only` and 3.6's cold trunk) on a real bid once it was noticed that bids had been running all along. Two terms remain owed INSIDE rows that are not: 3.6's 30-minute trunk arm, and 3.1's drift half. Statuses: **LIVE** (on the robot), **BUILT-OFF** (in the
tree, behind a switch that is off or without a caller), **NOT BUILT**, **READ
OWED** (its status was not read in the hour this was written). A landing moves
its row in the same push; a measurement that contradicts a row corrects it
with the date. The status column holds exactly one of the four words so a
census can count it; every qualifier (starved, shadow, building, inert) goes
in the note.

| section | system | status | note |
|---|---|---|---|
| 2.1 | room model: faces, anonymous banks, identity rungs, objects, `room_now` | LIVE | pose and depth not carried from RRRobot. **A READ LEG BOUND AT START NOW REBINDS WHEN THE STORE ARRIVES (225, gx10-1, LIVE from the 09:16:20Z push of 2026-10-19 and read live through the deliberate wrong-order start of 09:18:46Z; results 225).** In the cold boot of 2026-10-18T21:14Z perception started before the brain's store socket existed, so `build_stages` bound the pose reader to the `_no_pose_get` stub FOR THE LIFE OF THE PROCESS: `pose.absent 24,602 of 24,602`, `poses_seen 0`, `gaze.targets_no_pose 9,890`, `targets_built 0`, `camera_motion.skipped_no_pose 24,602 of 24,602`, seven `person.enter` rows with no `id:` among them. **ONE BUG, THREE SYMPTOMS** -- no face targets, no recognition, and a head sweeping its explore pattern for 34 minutes with Ryan in front of it -- and the process was healthy on every surface a reader had. SEVEN read legs are now declared as a table (`tick.READ_LEGS`), not the four the brief implied: five captured a bound method at start (one of them never built, gated out by an `isinstance`) and two hold the sink and read ONCE, which no rebinding repairs and which the row names as `once_at_start`. `RetryingLogLedger` gained `get` and `query` that resolve the socket AT EVERY CALL, so the method a reader took at start follows the sink into the store with no restart and no call site moved; a degraded read RAISES `StoreNotYet` rather than returning `[]`/`None`, because a return would let `load_gallery` publish `queried: True, person_rows: 0` -- "the store holds no named faces" from a process that never reached the store, a false ZERO worse than the stub. `tick_summary.read_legs` (and `tick_started.stages.read_legs`) now says whether every leg is on the store, so a publish step line reads it instead of inferring it from `targets_built` an hour later, which is how this was found 34 minutes in. Measured on the robot in ONE perception process (child pid unchanged, `NRestarts=0`): `store_bound false, bound 0/7` with 1,933 reads refused, then `true, 7/7` after `degraded_s 170.016` and 28 retry attempts, and at 10:47:10Z `reads_refused` still frozen at 1,933 while `reads_served` had climbed 145 -> 63,175. **The face-chain half of that arm (`targets_built`, `frames_new`, the first face target's age) is OWED: it needs the Pi on and the Pi is off.** **227 ACT ONE'S YAW RATIO IS PUBLISHED (227, gx10-1, LIVE from `45ca4ab8` and the ordered restart of 2026-10-19 06:11Z; results 227 sections 8, 8.1 and 9).** The per-episode median yaw ratio now reaches the record instead of being inferred from behaviour: `person.attentive_flip` carries `yaw_median`, `prior_yaw_median` and `prior_yaw_n` at `version` 2, and `tick_summary.stage_counters.persons.<key>` carries a SIX-BAND distribution whose edges ARE Ryan's own threshold table (`YAW_DIST_EDGES` 0.20 / 0.25 / 0.30 / 0.35 / 0.47, `YAW_BUCKET_NAMES` `le_020` through `gt_047`), every key declared in BOTH `row_keys` modules. `prior_yaw_n` is on the row as the DENOMINATOR, so a band count with nothing behind it cannot read as a measurement. **`ATTENTION_YAW_MAX` is UNCHANGED at 0.35 and the cone's row stays EMPTY and labelled "not measurable until the ratio is published", as brief 227 ruled** -- the threshold table Ryan rules on wants a day of this distribution, not an evening's. And `ATTENTION_AWAY_MIN_S` 10.0 debounces the away side, so a drop and a return inside ten seconds is the same episode continuing; driven through the real `TrackManager` rather than computed, it took his evening from 31 episodes to 26 (five merges -- the gap arithmetic said six, and a count of short gaps is not a count of merges). **229 ASKS A SILENT HEAD LESS OFTEN AND WRITES THE OUTAGE DOWN ONCE (229, gx10-1, LIVE from the same push, the 2026-10-19T06:11:10Z perception restart; results 229 sections 5 and 6).** `HeadFetcher.fetch` wrote one `swallowed_exception` row per FAILED ATTEMPT with no backoff and, worse, each blocking timeout paced the whole single-threaded tick. The backoff is a SKIPPED TICK decided before the attempt -- never a sleep, which would stall the eleven other stages behind a dead head -- on a bounded exponential with TWO ceilings, because the two failure classes arrive as a sequence (`refused` 10 s, the host up and the app returnable in seconds; `unreachable` 30 s, a powered-off Pi). One row when the outage opens, one when it closes with its length and attempt count, and a `tick_summary.head_fetch` counter carrying the rest. Measured across one Pi-off episode with its control: **24.83 rows a minute becomes 1 for the whole outage**, and **0.38 becomes 7.40 ticks a second**, so the eleven other stages went from 24 to 444 runs a minute, the cost nobody was counting. The control is what makes it a reading (a perception that comes up with no store socket writes tick lines and ZERO ledger rows, the same zero as a working backoff), and the CLOSING transition row waits on Ryan's power-on and is OWED. **BOTH OF THOSE ANNOTATIONS LANDED LATE, AND THE REASON IS ON THE RECORD (gx10-1, 2026-10-19):** results 227 section 14 and results 229 section 12.1 each deferred its 2.1 annotation to "230's 2.1 move" to avoid a collision inside a receipted tree, and 230 added a THIRD 2.1 row for its own claim instead of annotating this one, so the deferral pointed at nothing and neither annotation had landed on any row until this push. The collision was real in intent and false in fact; 230's row and 174's are untouched by any of this. **237 (gx10-1, 2026-10-19): a REFUSED gallery vote now leaves a number.** `Gallery.match` computed the best score per label before the 0.4 filter and discarded it when nothing cleared, and `track.py:997` kept a score only when a label was returned -- so 26 min 52 s of being followed as `anon:` (231) left no score anywhere, the vote surviving and only the number being thrown away. The roster row now carries `match_score`, `match_best_below` and `match_below_gap` (null for a one-label gallery, never 0.0); `person.identity_edge` is one row per transition per track and `person.bank_append` one per banking decision; and a three-band vote census sits on `tick_summary`, cumulative for the process and not per tick. First live read, 2 h 8 m, one person: 49,920 votes, 1,416 lost, and **39.6 % of refusals within 0.10 of the threshold** -- when the gallery refuses him it refuses him narrowly. A stranger's losing vote is OWED; `bank_append` is ARRIVING. Results 237. |
| 2.1 | migration rows carry their direction | LIVE | 174, 2026-10-14 |
| 2.1 | the blind room block names WHICH blindness | LIVE | **230 IS LIVE (gx10-1 published it; `4494dd3c` is an ancestor of the running tree `f167c8af`). Step 5's live read is STILL OWED and needs a turn of his inside a restart's warm-up gap -- the 09:18:46 to 09:21:36Z gap held 0 turns of any role or source, so it is UNMEASURED and not clean.** This clause read NOT YET LIVE for hours after the code was live; corrected by gx10-1 at 2026-10-19 21:00Z, a row outliving its own repair. The block itself has always rendered a blind line; what 230 changes is that it says WHICH blindness. **A READER THAT HAD STOPPED WAS REPORTED AS A CAMERA THAT BROKE.** `render_room` tested `camera_ok` BEFORE the age, so a row left behind by a stopped perception carried a frozen flag into a positive claim about the hardware: at 03:18:55.645Z on 2026-10-19 the robot told Ryan his camera was not ok while the Pi served frames at 30 ms age, 0.9 s into the 13.9 s warm-up gap of the 03:18:49Z restart, and repeated it across 25 later turns. The camera was healthy throughout (`camera_fault` rows 0, `camera_dark` rows 0 ever); "dark" was the model's paraphrase of the block's blind line. The ordering now runs age first and the clause tells three states apart -- no row, nothing watching, a live reader seeing a broken camera -- with `brain/room_sight.py` the one owner of that ordering for all three speakers (`context/blocks.render_room`, `turn/gates.presence_decision`, `mind_loop/residents.present_now`; the latter two were already age-first and their VERDICTS are unchanged). The first seeing block after a blind stretch corrects the model's history once. |
| 2.2 | scene events (SEV), the gist's closed vocabulary | LIVE | the gist's `interruptible` is telemetry (reproducibility rule) |
| 2.3 | the social scene and openings | LIVE | since 2026-10-12. **220 IS IN THE TREE, NOT YET LIVE (gx10-2, 2026-10-17): WHAT THE SCENE MEANT BY "A CONVERSATION" INCLUDED THE ROBOT TALKING TO ITSELF.** `_since_last_turn_end` took the newest `turns` row `where={"role": "user"}` with no filter on `source` or `session_id`, and `role='user'` is not his: the social layer's remark is such a row (migration 0020), the presence greeting and the two proposer turns are (task 163), and the inner life's own wake turn is one in session `reachy-iv` with `source IS NULL`. So every autonomous utterance opened a conversation of nobody's and `ENDED_QUIET_S` (25 s) later closed it, which is the false-to-true edge the inner life arms on; Ryan got six such reflections in four hours on 2026-10-17 with the microphone muted throughout (gx10-1's reading, results 220 section 1). The window is now measured from the newest turn carrying `row_keys.HIS_TURN_SOURCES` in `rows.SCENE_SESSION`, and `conversation.state` is unaffected because it was never built from the window (so the moment, the emotion tap and the answer path are unchanged; results 220 section 2.1 has the consumer table). **AND A SECOND SELF-FEED THROUGH THE OTHER CLAUSE, found by gx10-2 reading the clause its own fix had not touched**: `conversation_ended`'s first clause is "no non-terminal run ON `reachy`" by this file's docstring and was every session in `console/api._runs_in_flight`, so an inner-life pass drove `ended` false while it ran and true when it finished -- a complete edge by itself, which would have survived the first fix. `_runs_in_flight` now takes an optional `session_id` and the console's own question is still every session. The brief's premise that the source filter alone leaves the wake-turn self-feed is CORRECTED: `source IN ('voice','web')` is NULL for a NULL source, so the source filter already refuses it, and the session filter's own job on that clause is a `voice` or `web` turn in another session, which no writer produces today -- recorded as untested by production rather than claimed (results 220 section 5, found by a reverse-apply arm coming back green). |
| 2.4 | rhythm comparator; prediction and surprise | BUILT-OFF | both tick; neither reaches a consumer. 218 (gx10-1, 2026-10-17, results 218): rhythm had been BLIND since it was written -- its room read went through the mind's prefixed `read_state` to a row nothing writes, so `observed.present` was None on every tick and `ledger source='rhythm'` holds 0 rows all time; from the 19:26:41Z restart it reads perception's room through one seam (first `present=True` 19:40:43Z over a row 0.8 s old, 0 deviations), and the seam alone would have emitted a false `absence_unexpected` in an occupied room because `tick_rhythm` passed no inputs, so `identities_present` is derived through `rhythm.identities_in`. Still BUILT-OFF: sighted, with no consumer yet |
| 2.5 | addressed classification by the decision engine (D1) | LIVE | 158. **Shadow**: it classifies and writes rows on the robot, and its verdict reaches no gate -- the gate row admits everything the PRESENCE and FLOOR gates see, and the REST gate is live in enforce (5 of 507 refused in the week to 2026-10-22, `rest:stir`; gx10-1's census for 228, corrected 2026-10-22) |
| 2.5 | non-speech hearing | NOT BUILT | |
| 3.1 | the gaze policy, rest scaling, the sleep pose | LIVE | 210 LIVE from the 2026-10-16T23:14:48Z perception restart (tree 2323012d, results 210 section 21): an arrival wakes the robot on the DETECTION of a minted person, named or not, one silent wake per person per visit beside the one speaking greeting; no arrival had occurred at the publish, so its first exposure is owed, and its latch counter has no surface yet (gx10-2's section). 176, 2026-10-14 (decision 68): asleep EVERY policy stops -- `Follow` and `Glance` too, gated in `on_frame`, where a face-passing policy actually returns its frame -- then the head drifts to centre at 10.0 deg/s over 6.0 s and holds. `SLEEP_PITCH_DEG = 0.0` is the SEND convention for the head's own rest pose; the -5.0 is the readback. **ON THE ROBOT since the 22:56:43Z restart; the STOP half is read LIVE** -- `counts.asleep` 393 under `policy: follow` with `passed: 0`, which the pre-176 isinstance gate made structurally impossible, plus `resting: true` and `body.pose.pitch_deg` 24.809 chin-up as predicted. The DRIFT half is still PENDING: it needs him in frame, because with no face target there is nothing to drift from (results 176 section 8) **THE LOOK IS MEASURABLE AND A NEW PERSON GETS ONE (210 steps 3 and 5, gx10-2, 2026-10-17; IN THE TREE, NOT YET LIVE).** Step 3: `body_pose` and the `body.pose` ledger row carry `who`, `policy` and `who_at` from the relay's last command, and the ledger edge fires on a TARGET change as well as a `moving` change, so arrival-to-first-look is one join -- results 210 section 6.1 had found NO row family records a gaze target as executed, making the latency unmeasurable rather than large. Step 5: a person with no focus history appearing under `Explore` or `Away` is glanced at on the first frame instead of waiting 30-90 s for the next check-in, gated on the MINT (`id:`/`anon:`, never a `track:` handle, ruling 1's lesson after the replay arm caught the wake firing on a bare track) and never at the person `Away` is avoiding. Asleep it is refused and counted; the rest wake ends sleep on the event and the glance follows. Live reading owed: `glances`, `glances_refused`, `focus_known` **A FACE IN CONVERSATION IS FOLLOWED WHETHER OR NOT IT HAS A NAME (224, gx10-2, 2026-10-19; IN THE TREE, NOT YET LIVE).** Contract 4.10.1 gains `who`, the roster key off perception's own `PersonEntity.key`, written by both builders and read first by `frame_who`, so `Follow('anon:<pid>')` matches the person it is about instead of comparing `anon:1b7ef7` with `track:7` and dropping every frame -- Ryan: "It should still track and look at a face that it is in an active conversation with, following the same decaying logic as with a known face." The pinned limitation `test_an_unnamed_person_still_cannot_be_followed` is flipped, with the refusal it guarded kept as its own arm (a frame for one `anon:` person under a `Follow` naming another is still dropped). No body version and no deploy: the Pi reads every field with `.get` (`frames.py:900-916`, contract 2.2), so 0.8.10 ignores the new key. Two reads also closed: the arrival glance's `anon:` key space was unreachable and its arm passed through the `id:` prefix on a label, now driven on a real key and SEEN to fail when the member is removed; and the pose row's `(who, policy, who_at)` latch, written only in `_push`, reported the last `explore` stamp under a `Follow` that pushed nothing (166 of 195 `explore` rows outside the windows explore was in force, mean age 154.5 s, max 336.9 s; QUALIFIED 2026-10-19 02:17Z by gx10-2's results 224: that census was read over the boot-race window with zero pushes, the degenerate case and not a rate; the healthy leg after 21:53Z read 4,214 rows with a latch age p50 of 0.066 s and none over 60 s) -- the kind is now read live and a latch from a superseded policy yields a null instant. Live reading owed: a `follow` on an `anon:` target with `passed` climbing and `dropped` not, and the head's yaw range over it **THE FOCUS INPUTS ARE RE-TUNED ON HIS WORD (227, gx10-1, LIVE from the 2026-10-19T06:11Z ordered restart; results 227).** Ryan, RYAN-DECISIONS 93: "I've barely looked directly at it and it's done nothing at all except stare directly at me for 45 minutes" and "A brief glance should barely register. Prolonged looking for 5-10 seconds might strongly increase it's rate". Measured first: the robot followed him 54 min 42 s unbroken (55 of 56 samples `follow`, `glances` 0, F below the 0.25 release line ZERO times with him present, released 3.1 s after the roster dropped him), and the stare has THREE layers -- the look top-ups pinning F, the release at `FOCUS_TRAILING_F` 0.25 and not 0.6 (so 13.6 min from a full raise, not 5.0, with a 945 s break-even between looks rather than 238), and the trailing band's missing asides, which are 226's. 227 changes the first layer only. Only HIS turn now resets focus (`his_turn_live` over the scene's own `onset_busy` and `since_last_turn_end_s`, both already filtered to `HIS_TURN_SOURCES`, because `speaking` is a bare boolean about the robot's own audio and `to_robot` is a run in flight that a presence greeting and a social remark both produce; refusals counted in `/health.social.moment.focus_not_his`). And a look is worth its HELD duration read from the scene's own `attentive_since`: zero under `FOCUS_LOOK_FLOOR_S` 2.0 s, a convex ramp to full credit at `ATTENTIVE_HELD_S` 5.0 s, saturating there however long it is held and whatever the tick rate, so his four shortest episodes (0.89 to 1.73 s) earn 0.0000 where they used to earn 0.2000 each. RYAN-DECISIONS 46 survives a fortiori: three held looks still reach follow because ONE does, and the passer-by half moves from the count to the floor. Two behaviour changes for his eye, not blockers: one held 5 s look now captures the head (0.25 + 0.603 = 0.853), so a stranger who stares for five seconds gets followed; and a held look reaching the follow band makes 139.5's `_penalty_for` price a want about him 3x higher at the moment his look creates an opening. Step 3 act one publishes the median yaw RATIO the cone is a threshold on (`person.attentive_flip.yaw_median`/`prior_yaw_median`/`prior_yaw_n` with `version` 2, a bucket distribution on `tick_summary`), which was on NO surface before; act two adds `ATTENTION_AWAY_MIN_S` 10.0, the design's own bar for a new look, applied where the episode is defined rather than left to a consumer that never applied it (31 of his episodes become 26, one per 117.0 s). `ATTENTION_YAW_MAX` is UNCHANGED at 0.35 and **the cone's own row stays EMPTY and labelled "not measurable until the ratio is published"**, as brief 227 rules: the threshold table is Ryan's to decide from a DAY of his real desk posture. The publish read needs him in frame and is OWED (the robot resting, the Pi off at the landing) |
| 3.2 | openness | LIVE | the openness variable is LIVE and rendered, and its ENGAGED pattern is now whole. **226 was IN THE TREE AND NOT YET LIVE until gx10-1's gated restart (gx10-2 wrote that clause; gx10-1 replaced it at the publish rather than leaving two tenses in one cell).** The 'glances away' `render`'s own comment promised had no implementation -- `glance_aside_period_s` owned the cadence and had no production caller, pinned as such since results 152 stage 3 as 'not this brief's item' -- and `tick` had no `Follow` branch at all, so a face-passing policy pushed nothing and the head held him at perception's ~9 Hz with no break: measured on gx10-1 as `follow` unbroken 18 m 43 s, 9,868 of 9,876 frames passed, `glances 0`, 28 to 75 asides due and 0 taken. Ryan, 2026-10-18: 'It now is just looking at me 100% of the time'. The aside is now a TIMED STATE INSIDE `Follow` and never a policy swap -- `set` routes through `_adopted_face_yaw`, the repair for his 'large fast movements randomly', and an aside every 15-40 s would re-enter that teleport path several times a minute. The cadence arrives through a READER seam for four independent reasons (the import direction social->body makes the obvious import a cycle; anything frozen at `set` goes stale while `f` decays; `Moment` is constructed after the relay; and the rest factor must be the driver's own so the cadence and the slew scale by one reading). While HE speaks a due aside is DEFERRED, not dropped. Five distinguishable zeros say why an aside did not happen -- including `asides_unwired`, because the cadence reads `f` off `self.social_moment`, which exists only under `BRAIN_SOCIAL_MOMENT`, so with that knob off the asides would otherwise vanish in silence. The no-consumer pin at `test_rearm_sequence.py` is FLIPPED to assert the caller exists. **LIVE FROM 2026-10-19T19:44:51Z (gx10-1's gated ordered restart, `f167c8af`).** Step 4 measured it inside the design band: 20 of 20 samples read, 13 in `Follow` for 390 s of sampled dwell, `asides` +17, all four refusal counters +0 => **2.615 per minute of dwell against 1.5-4.0**. Dwell and not wall time is the denominator -- the policy left `Follow` inside the window, and the clock would have understated it by a third. gx10-1's first reading paired the BOOT-WIDE counters against an instantaneous `policy` 26 s after the restart and read `asides 0 / no_band 75 / explore`; gx10-2 caught it, the 75 is the boot `Follow(None)` at `f=0.0` with nobody in frame, and it has not moved since. Results 226 section 4.2. |
| 3.3 | answering (glance, perk) | LIVE | |
| 3.4 | candidates, pressure, the held queue | LIVE | pressure is passed as a literal 0.0 at the one production call (139.1): inert |
| 3.4 | the agenda and its writers (rituals, intentions, becoming, loom, reverie, the inner life, the spool) | LIVE | CORRECTED 2026-10-17 (gx10-1's census, brief 213): the inner life writes the largest live bucket (origin `inner_life`, 6 of 15 items) and that origin is declared nowhere, so its items sat at the floor value by fallback (213 step 2b declared it, landed ec4bb327; CORRECTED 2026-10-17 on gx10-2's drive: the SHELF was always the writer's own `IDEA_SHELF_LIFE_S`, 21,600 s, never the default); and the lifecycle rows re-read (213 section 7a): `agenda.created` writes correctly (its all-time zero was the instrument arriving, first row 2026-10-16T20:57:39Z, no new want since), `agenda.raised`'s only writer WAS the DECLINE path and nothing on the speech path called `mark_raised`, so the once-a-day guard was inert; 213 items 1-4 (c9f4b5f3, 2026-10-17, not yet published) mark the item spent at the site that performs the speech, write a true `agenda.raised` there, write `agenda.declined` on the decline path, and capture the origin on the expired path. collected only behind the speech knob. **197's LIFECYCLE ROWS ARE LIVE, 2026-10-16T09:51:41.731Z** (one of three, see the correction) (gx10-1's publish; the reading 197 said was this box's to take). Until them an item lived only in `state.mind.agenda`, which `collect` overwrites every ten minutes, so after it expired nothing recorded that it had existed, been raised or been dropped. `agenda.created` / `agenda.raised` / `agenda.expired` now carry `origin`, `best_moment`, `shelf_life_s` and an **`agenda_ref`, never the id**: `Item.ident()` is `origin:target:slug(subject)[:SUBJECT_CHARS]` (`mind/src/mind/agenda.py:238`), readable English that IS the subject by its own docstring, so the rows carry 16 hex characters of its sha256 through the helper imported from `candidates` -- the same construct the social row's `agenda_ref` has carried since 2026-10-13, because two hashes of one id is how a join silently stops matching. **All three read 0 rows all-time and that is ARRIVING, not zero**, against a pre-restart baseline of 1,886,094 ledger rows carrying none of them: `created` begins only now, and **`agenda.raised` stays 0 until the faculty keeps another IDEA**, which with `conversation_ended` the only live trigger depends on Ryan holding a conversation and ending it. **So the agenda's recorded history BEGINS at 09:51:41.731Z** and any lifecycle census over the whole ledger is reading a window that starts at the restart. The 2026-10-16 state, read at the publish: **9 items**, origins loom 4, reverie 3, ritual 2 -- **no `inner_life`, because 189's keep expired at 09:05:50.955Z and was dropped by the 09:11:50.793Z collect, 39.85 min before the writer went live** (the 4.1 row carries the loss) -- moments `attentive_episode` 7, `arrival` 2, 0 of 9 with an expiry already past and 0 of 9 carrying a `raised` key (results 191 sections 6 and 7) |
| 3.5 | the moment's gate, rungs 0 to 5 | LIVE | curiosity's value scale cannot clear rung 2 (139.1); the once-a-day-per-person guard CAN FIRE from 2026-10-17 (213 items 1-4, gx10-2 built; results 213 sections 7a and 7b): `mark_raised` gained the caller it never had, at the site that PERFORMS the speech, so an item the robot said is spent for that person that day. It was INERT until then -- one caller, inside `Decider._drop` on the decline path -- so the guard was empty in the store AND structurally blind to a success, and an item that reached speech was re-offered the same day (gx10-1's read). Gated on the run's own outcome, so a remark that answered STAY_SILENT does not spend the day. **BUILT, NOT YET OBSERVED FIRING**: it needs a remark that reaches speech after the publish, and until one does the guard is a rule nothing has exercised. Two consequences in the same change: `agenda.raised` now means a raise (its only writer was the decline path, so the series counted refusals under a name that says raises; the decline keeps a row as `agenda.declined`), and the map's reader was renamed `declined_today` -> `spent_today`, because that name was accurate only while a decline was the map's only writer and the rule it serves is ivp:56's 'an item raised and not taken up is not raised again the same day'. 'Raised or declined' is now a question for the ledger, not for the map |
| 3.5 | the moment writes curiosities into the mind's store (`note_curiosity`) | LIVE | the largest live writer into the mind since 2026-10-12: 880 rows, 25 distinct keys re-touched a mean of 35 times (gx10-1's 71 read, results 173 section 9); counted, consumed by nothing but the gate's own candidates |
| 3.6 | L4 words with caps; the proactive submitter | LIVE | **219 IS LIVE (gx10-1, 2026-10-18): THE WANT IS THE ROBOT'S OWN QUESTION AND NEVER ITS KEY, AND A DELIBERATION NO LONGER REACHES THE SPEAKER.** Published in gx10-1's ordered restart, brain **2026-10-18T02:28:57Z** and perception **02:28:59Z** (`fed7e580`, tree `71c54ef2`; the stamps are `ExecMainStartTimestamp` on each unit, and the order is brain first because the brain owns the store socket's RuntimeDirectory). 213's `WANT_FRAME` quoted the agenda item's `subject` as "this note of your own", and `as_row` stores `slug(subject)`, so the loom's key arrived as `curiosity loom <11 hex>` -- 26 chars -- and the robot read it for exactly what it was: 7 of 7 post-213 `l4_words` rows with `origin IN ('loom','reverie')` were `kind='words'` with `subject_chars=26`, the first 2026-10-17T19:20:49Z. The item now carries ONE persisted field, `store_key`, the producing faculty's exact key (not in `ident()`, so no item is renamed), the note is resolved at `perform._words` by one faculty function beside the row's own writer (bounded at 320, which truncates 0 of 98 live rows), and `words_frame`'s refusal is STRUCTURAL rather than a grammar matcher -- a key present with no resolved note takes `NO_WANT_FRAME` and the row carries a counted `want_unresolved` in a NEW column, because `perform` reads `reason == ""` as `spoke` and a refusal spelled there would have stopped the once-a-day mark. And the 19:20 reply was 1,085 characters of first-person deliberation that the voice path spoke whole (14 clauses, 76,900 ms): 4 of 14 clauses were handed to TTS before the run's terminal existed and 3 had finished playing, the first clause's audio requested 12.91 s before `parse_words` could classify it. A remark run (trigger `proactive`, never priority 20, which `ritual` shares) now holds every delta to its terminal and releases `words` only within `REMARK_SPOKEN_MAX_CHARS` 400 -- read off the live distribution (n=147, median 89, p95 188, p99 301, max 1,085; any bound in 320-500 refuses exactly that reply and nothing said well) -- or refuses `overlong` and does the quieter thing at rung 0. One owner of the predicate, so the speaker and the census cannot disagree; the cost is a median 54 ms to the first spoken word (n=137, p95 2,650 ms). Three doors inside the tool loop were open and all three are closed. **The 30-minute trunk arm below is STILL OWED and 219 did not touch it.** Results 219. 213 BUILT 2026-10-17 (ec4bb327, gx10-2), **LIVE from the 2026-10-17T16:39:07Z brain restart** (the first after `ec4bb327` landed at 04:09Z; this row read NOT YET PUBLISHED while it was already running, corrected here): the words job is handed the want (subject, origin, the gate's reason) in the system frame beside the fixed `WORDS_FRAME`, or an explicit no-want frame that forbids the duration fallback; `social.act` and `social.l4` carry `subject_chars` and origin; the row moved by the planning session at the 05:06Z check-in, the landing's results having named 3.6 as moved while leaving the row to the prose owner. the 10 to 15 s wait before a remark: the bid's prompt sits on a second cache trunk that goes cold after 30 min, not the tool head (results 172, the pairing read of 2026-10-14: median +3,630 uncached, two evicted blocks, the bid's prompt 2,750 tokens shorter than his); 177 (decision 70) puts bids on his trunk, **ON THE ROBOT since the 22:56:43Z restart** (gx10-1, blob-asserted against the receipted tree `a46a9c3b`) -- the warm, a voice turn and a read-only turn now hash to ONE prompt head. The wait is ONE of two terms; the cold trunk is the other. **READ 2026-10-15: the bid SHARES his trunk** — run `rb893c377d673` read cached **24,000 of a 24,576-token prompt**, not 0, so trunk death did not occur. **The 30-minute arm is still owed**: the gap to the previous turn was 10.7 minutes, not the 30-plus that 177 section 8 pre-registered as the condition (results 177 section 10.2). **208 (2026-10-16, gx10-2): a tool-calling remark died on its OWN speech hold.** `rd9d19c72d90b`, 2026-10-16T07:39:07.707Z, a tool-calling remark: request 2's first token took the hold and request 3, a `_request_for` post-tool build with no `burst` tag, was refused by it -- one post-fix own-hold death, with 2026-10-13's `f79bf1c5` live; 17 of the other `AmbientHeld` social runs are pre-fix. 1.2 percent of social runs on that gate call a tool (2 of 161), which is the fix's size. The exemption now names the RUN, not the `burst` tag (`gateway.py:_is_holder_continuation`). **LIVE since 2026-10-16T21:29:34.474Z** (commit `904a52570a82`, read from the `brain_started` row rather than from systemd's view; gx10-1's restart). The publish's own read: `self_exempt` was **1** on the PRE-208 process (one continuation exempted through the burst path, 2 social runs, 0 tool calls in its 61.5 minutes) and 0 after, which is the per-process reset and not a regression. **The forward read is ABSENT, not zero**: 2 social runs since, 0 with a tool call, so at the 1.2 percent base rate (2 of 161) the expectation is ~0.025 exposures and calling it either way would be the 0-of-41 shape. Owed: one tool-calling social run, and the counter must be read while its process lives (results 208 section 14.1) |
| 3.6 | scene interpretation (L4 job 2) | LIVE | telemetry by ruling |
| 3.7 | the decision engine D1 to D3 | LIVE | on the Tier B key (64); D4 to D6 NOT BUILT |
| 3.8 | receptivity posteriors | LIVE | 141 |
| 3.8 | motive gains from the nightly pass | NOT BUILT | 184, 2026-10-15: no writer and no reader. The 19 registered faculties (`mind/faculties.py:76` ORDER, `:47-69` ENGINE_MODULES) hold no gains step; `becoming.py` writes four state keys, none a gains key (`:82`, `:1166`, `:1279`, `:1497`); `mind/drives.py:283` writes nothing and contains `gain` zero times, and the design's actual reader `candidates.py:196-207` uses each producer's own `value`. The word `motive` appears 0 times in any `.py`. Section 388 lists it between `concepts` and `receptivity`, both of which exist |
| 4.1 | the inner life's mulling turn with self-effects | LIVE | brief 181 (ruled 2026-10-14, RYAN-DECISIONS 71). History and measurement in results 173 sections 8 and 9: the appraise/propose chain and its self-effects were superseded on 2026-10-12, and the reflective faculties' silence predates that by ten days for an unrelated reason (the 4.3 row). **181 IS IN THE TREE and the knob is OFF**: `brain/mind_loop/inner_life.py`, four triggers (a conversation ending, a new object, a briefing fill, restless-and-quiet), one turn on `reachy-iv` with the full tool list, and effects applied by the mind -- FEEL, NOTE, REFLECT, REMEMBER, WONDER, IDEA, RESOLVE. `BRAIN_MIND_INNER_LIFE=1` placed under Ryan's grant of an `Edit(...)` rule for that path, NOT by his hand (RYAN-DECISIONS 73 superseded). The cost on his turns is **ABSENT, not zero**: no voice turn overlapped a pass (results 181 section 10). **181's cap defect is HISTORY and the narrative of it lives in results 181 and 189**: `passes_this_hour` counted the faculty's own `capped` rows as passes, `used` climbed 6 -> 55 and the cap never cleared. Its signature is `used > PASSES_PER_HOUR` 6 (`inner_life.py:144`) and it is on **79 of the 116 `capped="passes"` rows all-time**. **186 AND 189 ARE ON THE ROBOT since the 2026-10-16T02:11:50.155Z restart** (`gateway/brain_started`, the ledger's own marker read from the row and not from `systemctl`; `inner_life.py` md5-identical between the live tree and the worktree the receipt was taken in). **THE CAP REPAIR WAS 186's, NOT 189's, and it is bracketed to the minute**: last `used > 6` at 2026-10-15T15:38:59.981Z (21), `brain_started` 15:39:43.740Z, first `used == 6` at 15:40:43.787Z -- 54 s before the restart and 60 s after it, on a restart 7 h 18 min after 186's commit (`22665072`, 08:21:11Z) and **5 h 29 min before 189 was written at all** (`d5a40877`, 21:09:02Z). Every `used` row since reads exactly 6, **35 of 35** over 11.5 h. The control -- `used > PASSES_PER_HOUR` on a `capped="passes"` row -- is live and moving (it read 7 through 55 for 9.5 h) and its **exposure since the restart is 0 rows**, because the hour has never reached the cap, so that zero is ABSENT and not PASS. **THREE TRIGGERS, NOT FOUR, AND ONLY ONE OF THE THREE IS REACHABLE.** `scene_change` is disabled by RYAN-DECISIONS 75 ("yes disable it") because it armed on a new object ID and task 151 measured 78,967 durable `obj:` rows for 30 labels -- it was reading MINTING as novelty. The name survives at `inner_life.py:120`, the arming row as a dated comment at `:306-319`, and `choose_trigger` has no branch for it (`:355-359`); the return path is Ryan's own ("the old design relied on a novelty score from SEV events"), armed by SEV novelty above a floor and never by `object.enter`, with the floor's distribution on a quiet hour the question that must be answered first. **It was 50 of 74 passes = 67.6% of every pass the faculty has ever taken**; on rows it is 85 of 223 = 38.1%, and results 189 section 5f-bis's "30.5%, about a third of the firings" was right about rows and half the size of the effect on the denominator that matters. The disabling is live and holding on the hardest available evidence: the cursor still carries `armed.scene_change = 1844319`, frozen equal to `seen.object_id`, and the faculty took its 03:05:50.956Z pass on `conversation_ended` while holding it -- `test_A_STALE_ARMED_SCENE_KEY_DOES_NOT_FIRE`'s subject, in production, with 0 `scene_change` rows of any kind since the restart. `briefing` is 4 rows in 21.085 h. **So the faculty's live rate is bounded by how often Ryan holds a conversation and ends it**: the first hour after the restart (02:11:50.155 -> 03:11:50Z) holds 2 rows, both passes, both `conversation_ended`, no capped row and no drop, and **2 rows cannot support a rate** -- the 95% Poisson interval on a count of 2 runs about 0.24-7.2/h and contains every control (the previous child's first hour 13 rows / 6 passes at the cap; all-time 74 passes over 21.085 h = 3.51/h; `conversation_ended` alone 20 passes = 0.95/h). The closed reachability census carries the conclusion, not the 2. **189's KEEP FIRED ONCE AND WORKED**: 2026-10-16T03:06:09.285Z, effects `{NOTE:1, REFLECT:1, FEEL:1, WONDER:1, IDEA:1, idea_default_moment:1}` -- an IDEA whose moment the model left outside the closed set, kept under the agenda's own default `any` (not `arrival`, which would assert an occasion the model never claimed: `any` matches 5 of 5 openings, `arrival` 1 of 5) and counted. All-time over 223 rows: `idea_default_moment` **1**, `drops.idea_unknown_moment` **6** (all six before the restart), IDEA kept **2**; **under 186's code that line would have been the seventh drop and no agenda item.** The chain is confirmed to `save()`: `state.mind.agenda` holds 10 items, origins loom 4, reverie 3, ritual 2, **inner_life 1**, the inner-life item carrying `best_moment` `any`, `shelf_life_s` 21600.0 (`IDEA_SHELF_LIFE_S`, `:164`), `created_ts` 03:05:50.955Z -- off the collect's ten-minute grid, which is what proves `add()` wrote it rather than the collect -- a 24-character subject (never printed; it is his words) and **no `raised` key**, read by presence. A second and durable corroboration: `agenda_collect.items` read 9 on six consecutive collects and **10** on the first after the keep, with `added` flat at 9 and `dropped` 0 throughout. The vocabulary is NOT widened, six moment names before and after, and `MOMENT_ANY` is itself in `MOMENTS` (`mind/src/mind/agenda.py:82-83`), so a model writing `any` is not counted as a default -- the counter measures the frame's failure, not the agenda's vocabulary. The frame had been naming the closed set since 181 (`8adced2e`, 2026-10-15T01:38:42Z) four and a half hours before the three refusals, so **a closed set in a prompt is a request, not a constraint** and the keep is the load-bearing half. **189's OTHER step is correct by reading and UNTESTED BY PRODUCTION**: `_rows_since` took the 500 newest rows BEFORE the window bound and the `run_id` predicate, so 600 refusal rows hide six spent passes and the cap reads 0 while it is full (measured on a fixture, control at 0), and both are in the WHERE from 189 (`_rows_since_sql`, `:500-517`, the plan pinned on `AND <expr>=?` and not the index's name) -- but the two forms can only disagree above 500 rows in one 3,600 s window and **the largest window in the faculty's life is 56 rows** (clock hour 2026-10-15T06; the sliding maximum is the same 56, at 07:14:54.003Z), a margin of 8.9x. Published as untested, not as confirmed working. **A NAME TWO COMPONENTS SPELL: `quiet_pressure` has never fired.** `restless {x} and quiet` (`:371`) has **0 rows of 223**, and all **33** `quiet_pressure` rows carry `'the cap cleared'`, which `_cap_cleared` writes with a hardcoded `Trigger(TRIGGER_QUIET, ...)` at `:986` whatever the real trigger was (reached from `:945-946` and from `:967`). By outcome the trigger is 0 passes, 0 refusals, 33 cap-closes. **And blocks are entirely unrecorded** -- `_blocked` (`:909-928`) writes no row (`:948-953`) -- so the ledger cannot distinguish "never chosen" from "chosen and blocked every time" and this trigger's true history is **unrecoverable**, not merely empty. **OPEN, UNDIAGNOSED, WITH ITS DENOMINATOR: 24 of 74 passes (32.4%) ended `state='ERROR'`** (FINAL 49, STREAMING 1) -- a third of every model call this faculty has ever made, on a population that excludes capped ticks by construction; both of the first hour's passes read FINAL, so it is not a 189 regression. Routed to the planning session as a measurement. **AND A DURABILITY GAP**: the kept item expires 2026-10-16T09:05:50.955Z, `state` keeps one version rewritten by `agenda_collect` every 10 minutes (its `updated_at` was byte-identical to the ledger row's ts for five minutes and is now the collect's), and **0 of 1,853,010 ledger rows carry an agenda origin** -- so after the expiry nothing in the store will record that the item existed, its subject, its moment, or whether it was ever raised. A ledger row at `add()` and at the raise is routed to the planning session. **192 step 0 (gx10-2, 2026-10-15, built; gx10-1 publishes): `last_pass_at` now carries the same `run_id` predicate 186 gave its sibling.** Until it did, it answered with the newest row of ANY kind, so during and after a cap episode the quiet trigger's `QUIET_MIN_GAP_S` was measured from a REFUSAL rather than from the last real pass -- suppressing the trigger exactly while the faculty was idle, the mirror of 186's fault (which capped harder the more it was asked). Not the one keyword the brief named: with the old `limit=1` the conservative SQL predicate and the exact Python filter disagree on a falsy `run_id` and the reader answers None, which `_quiet_trigger` reads as "never" and lets straight past its gap check, so the limit went back to the default and the first SURVIVOR is taken. Reverse-apply reproduces all three arms on the pre-192 source. **AND THE PATH IT GATES HAS NEVER FIRED** (the `quiet_pressure` census above, now over all 223 rows). **ANSWERED 2026-10-16: 192's fix is LATENT.** The drives series step 0a built went live with the 02:11:48Z restart and `$.drives.restless` peaks **0.2058 against the 0.6 floor** (gx10-1's first read), so the FIRST clause holds the quiet trigger shut and it could not have fired whatever `last_pass_at` returned. **CORRECTED by 200's read: the floor is REACHABLE at 156 minutes of disengagement outside quiet hours (the ramp is 75->210 min), and 0.2058 is 102.8 minutes -- so the fix is NOT YET REACHED rather than unreachable.** One short window on a quiet night in an empty house, so the floor is NOT thereby called unreachable -- `restless_level` is a function of `last_engaged_at` and the population that matters is a day with him in it; what changed is that the question is a count with a denominator. The original wording, for the record: the trigger needs `restless >= QUIET_FLOOR` 0.6 (`:152`, tested `:366`) AND a 1800 s gap, and a trigger that does not fire writes nothing. **THE OWED DISCRIMINATOR IS NOW READ, and it points one way**: 192 step 0a put the `restless` series into `$.drives` on `mood_history` from this same restart (the 5.2 row), and over its first 4 samples it moves 0.0 -> 0.0576 -> 0.2058 -> 0.0 -- **a peak of 0.206 against a floor of 0.6**, about a third of the way, on 45 minutes of one quiet night. 4 samples is not the maximum `restless` can reach and the level term is not settled; it is the first evidence of any kind on a question that was unfalsifiable for 39 days. (I first reported the series did not exist, off a census of `$.levels.restless` and `$.restless` -- both wrong paths -- finding 0 of 1,853,010 rows: results 189 section 14b.) **The first-hour re-read is DONE** and is written above: results 189 Part II, gx10-1, 2026-10-16. **197 IS ON THE ROBOT since the 2026-10-16T09:51:41.731Z restart** (gx10-1's 191 publish, `gateway/brain_started` from the ledger's own row; `inner_life.py` md5-identical between the live tree and the receipted worktree), and it past-tenses two clauses above. (1) **`_blocked` writes a row now** -- the sentence "blocks are entirely unrecorded ... this trigger's true history is unrecoverable" is the state up to that stamp and not after it; one row per blocked firing, the reason folded to a KIND from `{no_engine, resting, in_flight, held, recent_turn, other}` because one return value embeds the elapsed seconds and a verbatim reason would split one reason into as many rows as there are values. (2) **`_cap_cleared` writes `TRIGGER_CAP_CLEARED` and not `Trigger(TRIGGER_QUIET, ...)`**, so the 33 `quiet_pressure` rows are no longer being added to. **THE CUT DATE IS 2026-10-16**: before it `quiet_pressure` in the trigger column means *the cap cleared*, after it `quiet_pressure` means the quiet trigger and `cap_cleared` means the cap, and a series spanning the cut must be split there rather than migrated. `cap_cleared` is deliberately NOT in `TRIGGERS` -- it is the record of an episode ending, not something that can fire. **AND ITS NEW ROW KINDS ALL READ 0, WHICH IS ABSENT AND NOT ZERO**, each for its own reason, against a pre-restart baseline of 1,886,094 ledger rows carrying none of them: `cap_cleared` needs a cap episode to be reached and then close and the hour has not reached the cap since 2026-10-15T15:39; `blocked` needs a trigger to fire AND be blocked, with `conversation_ended` the only live trigger; `agenda.created`/`raised`/`expired` begin only now (the 3.4 row). **THE LOSS, AND IT IS THE POINT OF THE DATE: 189's keep -- the one IDEA this faculty has ever successfully kept -- expired and was dropped before 197's writer went live.** Created 03:05:50.955Z, `shelf_life_s` 21600.0, expired 09:05:50.955Z, **dropped by the collect at 09:11:50.793Z** (`items 10 -> 9, added 9, dropped 1`, with `items 10` at 08:41:50.696Z, 08:51:50.741Z and 09:01:50.722Z and `items 9, dropped 0` at 09:21/09:31/09:41) -- **39.85 min before the writer went live, 45.85 min after the expiry**. `agenda.created`/`raised`/`expired` are 0 rows all-time and 0 ledger rows of any kind carry an inner_life agenda origin, so **the only trace of the keep in the store is `agenda_collect.dropped=1`: a count with no identity** -- not which item, not its origin, not its moment, not whether it was ever raised. This row's own durability clause predicted it in those words ("after the expiry nothing in the store will record that the item existed, its subject, its moment, or whether it was ever raised"), and the prediction came true 46 minutes ahead of the repair. **What saves the FACT is results 189**, which holds the subject's LENGTH (24 characters; never the value, it is his words), the moment `any`, `shelf_life_s` 21600.0 and `created_ts` 03:05:50.955Z -- the results-file-is-the-record rule earning its place, because the ROW is gone for good. Two consequences: the faculty's agenda history **begins** at 09:51:41.731Z, so any lifecycle census over the whole ledger is reading a window that starts at the restart; and `agenda.raised` stays 0 until the faculty keeps another IDEA, which with `conversation_ended` the only live trigger depends on **Ryan holding a conversation and ending it** -- a zero on that name next week is still ABSENT. **EVERY `inner_life.py` LINE NUMBER IN THIS ROW WAS RE-ANCHORED 2026-10-16, one cause**: this row was written in the first-hour re-read against a tree where 197 was not yet merged, the restart merged it, and 197's +13/+22/+8 moved everything below. `:144` -> **`:157`** (`PASSES_PER_HOUR = 6`, the cap test at `:998`); `:120` -> **`:133`** (`TRIGGER_SCENE`, the name kept); `:306-319` -> **`:319`** (the `scene_change` arming row kept as a comment); `:355-359` -> **`:342`** (`choose_trigger`, still with no `scene_change` branch); `:371` -> **`:384`** (`restless {x} and quiet`); `:152` -> **`:165`** (`QUIET_FLOOR`), tested at `:379`; `:164` -> **`:177`** (`IDEA_SHELF_LIFE_S`); `:909-928` -> **`:944`** (`_blocked`); `:986` -> **`:1015`/`:1029`** (`_cap_cleared`, and that citation was stale AND false in the present tense); `_rows_since_sql`'s `:500-517` -> **`:513`**; and `mind/src/mind/agenda.py:82-83` for `MOMENT_ANY` in `MOMENTS` -> **`:86-87`**. `mind/src/mind/mood.py:1062-1090`, `:1091-1092`, `:1101` and `mind/src/mind/drives.py:199` were re-read and still land where this row says. A citation that was right when written and moved by somebody else's commit is only catchable by a re-read at merge time (results 191 sections 2b, 6, 7 and 9.2) **AND A THIRD REGIME THE SAME DAY, so a census of 2026-10-16 is split twice and not once.** 191's cut above separates `quiet_pressure` meaning *the cap cleared* from `quiet_pressure` meaning the quiet trigger, at the 09:51:41.731Z restart. 202 then removes BOTH writers: `_blocked` and the cap are gone with the doors they recorded, so from 202's publish there are no `blocked`, `cap_cleared` or `capped` rows at all, and "it was wanted and held, by which term" is read off the `social.initiate` occasion rows instead. The three regimes are: before 09:51:41Z, between it and 202's publish, and after. **202 BUILT ON gx10-2, 2026-10-16 (gx10-1 publishes it with 201 in ONE gated restart, never 201 alone).** The faculty no longer decides: `run()` ARMS and nothing else, the want is offered as a `mull` candidate at rung 6 (cost 11.0), and `Gate.decide` affords it or does not. All five hard gates are gone, each with the term that replaced it -- `QUIET_FLOOR` by the candidate's VALUE (`drives.VALUE_PER_RESTLESS` 16.0, plus `VALUE_PER_EVENT` 8.0 per pending trigger), `QUIET_MIN_GAP_S` by the DISCHARGE plus `acted_this_episode`, `PASSES_PER_HOUR` and `IDEAS_PER_DAY` by the cost plus the discharge and the agenda's six-hour shelf life, and `MIN_SINCE_HIS_TURN_S` by `moment.W_HIS_TURN` 22.0 fading to nothing by 120 s (RYAN-DECISIONS 85). A completed pass discharges the need through `mood.discharge_engagement`, which gives rule 41's `mark_engaged` its FIRST production caller since the port; a refused or ERROR'd engine call discharges nothing (`DISCHARGING_STATES`), which is 198's class. **THE BRIEF'S PREMISE THAT W_QUIET, W_RECENCY AND W_RESTING WAITED IN THIS GATE WAS WRONG** -- those three are in `mind.gate.dampers`, whose one caller is `mind/route.py:254`, and the social gate applies `W_CONVERSING`, `W_TOLD_SILENT` and now `W_HIS_TURN` only (measured by AST, gx10-2). Ruled 2026-10-16: no quiet-hours damper is added, because night is energy and not a gate (Ryan, 26.2), so the night hold on a mull is `resting`, a refusal taken before the arithmetic -- and a robot AWAKE at 3 a.m. with a starved need mulls once and the discharge resets it, which is the design and not an oversight. 197's blocked row and 186's cap rows left with the doors they recorded; "wanted and held, by which term" is read off the `social.initiate` occasion rows, bounded by scene changes rather than by a 60 s poll. Results 202. **201 AND 202 ARE BOTH ON THE ROBOT since the 2026-10-16T11:36:02.609Z restart** (gx10-1, ONE gated restart over the span `301ced09..099f3b1e`: seven source paths and seven commits touching source, `brain_started` from the ledger's own row, all four `.pth` sha256 prefixes unchanged), **and THE FACULTY READS A REAL NEED AT LAST**: the stimulation level was 0.0 inside quiet hours for the whole life of this faculty and reached **1.0** at 11:46:02.799Z (the 5.2 row carries the pair), so the want's value is 16.00 against the rung's cost 11.0 and clears with no accrued pressure. Every "0.2058 against a floor" figure above is superseded. **BUT THE NIGHT HOLD IS NOT THE GATE'S `resting` REFUSAL IN PRODUCTION, AND THAT CORRECTS RESULTS 202 SECTION 3b** (gx10-2's correction, gx10-1's reading): `MomentTask._initiate` returns at `brain/src/brain/social/moment.py:1979` on `if speaking or self._moment.asleep()`, THREE DOORS EARLIER and before the drain, so while he sleeps the gate is never asked and the `refused` counts 202 pointed at cannot be reached. Verified at the writer, with the comment at `:1975-1978` naming all three resting doors and citing 171 step 2. 81's "not while sleeping" being honoured, and NOT a defect. **SO THE FIRST NIGHT'S MULL OUTCOMES ARE ABSENT WITH A MECHANISM, NOT ZERO**, and the fingerprint is `drained={}`: `_drain` writes a key per origin even at zero, so an empty dict says it did not run. Measured over the first 25 min: `rest.resting` True at depth 1.0 and `rest_factor` 0.0; `/health.social` `notified` 190->200->213->249 with `ticks` in EXACT lockstep (190/190, 200/200, 213/213, 249/249) and `skipped` 8,906->10,037, while `decided`, `queued`, `held` and `performed` stay 0; `social.initiate` **0 rows since the restart** against 1,927 all-time, 0 of which carry a mull (so the candidate is ARRIVING, not moved); `mind.inner_life` **0 rows since the restart** against one per minute for the eleven minutes before it, the old 60 s poll. The room is empty and the scene is still being written -- `social.scene`'s `updated_at` moved 11:52:47.804Z -> 11:53:01.024Z, 13.2 s apart, measured twice -- so "no occasion arose" is refuted and the decline is the sleep rule, not an absence of occasions. **AND A THIRD STATE THIS ROW'S OWN INSTRUMENT DOES NOT RECORD**: `moment.py:2071-2073` says the row makes "the gate refused" and "the gate was never asked" different readings at last, and the occasion that arose and was DECLINED BEFORE THE DRAIN writes nothing, so it is indistinguishable from "never asked" -- for exactly the hours the inner life is most interesting. That is `perception/src/perception/sev.py:2660-2687`'s `filtered_absent` shape, in the row written to prevent it. Routed to gx10-2 as a brief; not fixed here. **206 CLOSES IT AND IS ON THE ROBOT since 2026-10-16T21:29:34.474Z** (gx10-2 built, gx10-1 published at commit `904a52570a82`; the stamp is the `brain_started` row's, not systemd's): the occasion row gains `kind` (`occasion` or `declined`), `why` (`asleep` or `speaking`, the reasons as DATA in `rows.DECLINE_REASONS` so a third door cannot report as one of these two) and `declined_since_last`, all three TOTAL on every row rather than added when they apply -- a key present only sometimes collapses two causes into one blank, the `gaze_policy.py:307-322` fault. **ONE ROW PER DECLINE EPISODE, not per declined occasion**: at an occasion every ~13.2 s a night is about 2,700 identical rows, which is the excessive instrumentation Ryan has ruled against, so the count rides on the NEXT row of any kind as counts by reason with the first and last declined stamps. Driven on a synthetic night through the real writer: **1,170 declined occasions (900 asleep, 270 speaking) leave 2 rows**. None of resting's three doors changes; only the record does. **AND THE DESIGN'S OWN GAP IS PUBLISHED RATHER THAN LEFT**: a run still OPEN when somebody reads is in no row at all, which on a robot still asleep at the morning read is the whole night, so `describe()` carries `declined_open` beside `declined` and `declined_episodes` and the morning answer is the query AND that key, never either alone (found by driving the night and running the query over it, not by reasoning: the 270-run read 0 in the ledger and 270 in `/health`). **VERIFIED AT THE PUBLISH BY ITS KEY SET, which is the honest instrument here**: `declined`, `declined_episodes` and `declined_open` ABSENT before the restart and PRESENT after, nothing removed, `declined = {'asleep': 0, 'speaking': 0}` at the read (gx10-1). The keys arriving is what a restart can prove; the counters moving is a different claim and cannot be made in an empty house. **AND THEY HAVE SINCE MOVED, into the third state this row is about**: at 22:10:04Z `declined = {'asleep': 0, 'speaking': 3}`, `declined_episodes = 2`, `declined_open = None` -- watching, declined, nothing open, which is neither of the two cases 206 was built against. The ledger carries 2 `declined` rows from that process, both `why='speaking'`, and results 206 section 5's query returns 3, **exactly `/health`'s 3**: the counters-agree-with-the-rows arm holding in production rather than in a fixture. **THE PRE-206 HOURS RETURN NULL, NOT 0** (19 of 2,037 all-time `social.initiate` rows carry a `kind` key, all post-restart, no backfill), so a reader wrapping those columns in `COALESCE(...,0)` manufactures zeros where the answer is ABSENT -- this file's oldest fault in a new column. Results 206 `/health.social`'s counters are the **MomentTask's** and not the SceneTask's: `notified` is spelled by two components (`moment.py:2858`, `scene.py:152`) and `app.py:5469`'s `social_health()` returns `self.social_moment_task.describe()` alone -- checked before the lockstep reading above was used, because otherwise it was worthless. Results 201 **AND THE PASS COULD NOT SEE THE CONVERSATION IT WAS ASKED ABOUT** (Ryan, 2026-10-17 01:27Z: "The robot was asked to reflect on a conversation that just ended, but was again convinced that there was no conversation"). The history region is PER SESSION (`assembly.py:885-887`) and the ended-trigger pass runs on `reachy-iv`, so its history is its OWN previous passes talking to system prompts, and the census of all nine blocks of that prompt (results 214 section 1) found exactly ONE path by which his words could reach it: recall, a ranked and truncated garnish block that is not the conversation and does not claim to be. **214 HANDS IT THE EXCHANGE** in the system position beside `FRAME`, bounded by the turns' own gaps (`CONVERSATION_GAP_S` 300 s, argued against `ENDED_QUIET_S` 25) and anchored at its newest end on the scene's derived end instant, each line stamped in the robot's zone through 211's one renderer, with a head saying when it ended; the directive stays the user-position text, so the hidden session's rows carry no words of his (verified at `_persist_user_turn` AND censused on a real pass). `FRAME` gains one line saying the speaking self's tags do not belong in a pass, which is the contradiction the pass itself spent its thinking on. **214 IS IN THE TREE, NOT YET LIVE**: eight arms, all eight red on the pre-fix tree by reverse-apply, and the block costs the system context +287 tokens typical and +752 at its bound. Results 214 **TWO `/health.mind` FIELDS WENT WITH THIS SUPERSEDED CHAIN (217, gx10-2, 2026-10-17): `last_tick` and `last_appraisal`.** Both rows (`state.mind.loop`, `state.mind.appraisal`) have writers ONLY inside `tick_appraise`, so on a box that supersedes `mind_appraise` neither can ever be written again; `last_tick` read `{'at': '2026-10-12T22:39:50.492Z', 'state': 'absent'}` on a child four minutes old while the mind had run that morning. `proposals.pending` goes with `mind_propose` for the same reason (filled only by `run_propose`, cleared by live paths, so permanently `{}`). Each is published only while its job is, and `jobs.superseded` names the job, so the absence carries its reason on the same surface. Brief 217's premise that `last_appraisal` self-heals when the appraiser runs is FALSE under the knob: its only writer is deregistered too **AND THE TRIGGER WAS FIRING ON THE ROBOT'S OWN VOICE, SIX TIMES IN FOUR HOURS (220, gx10-1 measured, gx10-2 built; IN THE TREE, NOT YET LIVE).** Ryan: "The robot was asked to reflect on a conversation that just ended" three times in a row with nobody having spoken to it; the live read found SIX ended passes between 18:57Z and 20:24Z on 2026-10-17, `effects {}` on 6 of 6, zero human turns in the 600 s before any of them and the microphone muted throughout, against 145 all-time and 7 since 214 went live. Passes 1 and 2 follow the robot's own utterances; pass 3 PRECEDES the 19:39:39Z greeting by 50.15 s and its only candidate cause is pass 2's own wake turn, with 4, 5 and 6 that chain three deep in 8 min 29 s. 214's block was handed to all six, two turns each, **0 of 12 his**, byte-identical across passes 2 and 3 and across 4, 5 and 6 -- so the model was told three times in nine minutes that a conversation it had held with itself had just ended. The cause is the 2.3 row's (the scene's last-turn read, now filtered by source AND session, plus the run-count clause gx10-2 found filtering nothing). **TWO BRAKES ON THIS SIDE.** (a) The false-to-true arming now writes `mind.inner_life.armed` carrying the four clause values at the arming instant (`runs_in_flight`, `speaking`, `onset_busy`, `since_last_turn_end_s`, plus `since_his_turn_s` and the scene's own `ts`; numbers and booleans, no text) -- its own event name for 197's reason, at the EDGE and never per tick, written after the cursor persists, and ARRIVING so a window spanning the publish branches on key presence. Until it existed, `inner_life.run` wrote no row by design and six passes could be bounded to the second with the clause that flipped unrecoverable (results 220 section 1.9). (b) An ended pass whose 214 span holds no turn of his is DECLINED with `declined='no_turn_of_his'` on the pass row and the arming SPENT, over the same `deliver.conversation_rows` walk the block renders, through the new `deliver.is_his_turn` -- which is deliberately not `attribute_turn`'s "Ryan", because that labels every unrecognised `role='user'` row as his on purpose. It fails OPEN on an unreadable store and on an EMPTY span (nothing renders there anyway), so the refusal is only for a span that has turns and none of them his. Nothing is discharged by a decline: no model call was made. The path gx10-1 asked be left working is pinned by its own arm -- the seventh arming of that evening came from his real 21:05:34.971Z voice turn and was still unspent at 21:13Z, which is also the unbounded arm-to-pass delay brake (a) exists to make measurable. RECORDED, NOT BUILT: the robot's own rows DO appear in the 214 block as lines and are correctly attributed through `ROBOT_GROUNDING`, which gx10-2 reads as right inside a real exchange; what was wrong was that the block held no turn of his at all. Two rulings left to the planning session: the block's span is bounded by `CONVERSATION_GAP_S` over consecutive turns of ANY kind, so the robot's own utterances still extend the span while no longer extending the conversation, and a quiet pass over a robot-only span still renders a block. Results 220. |
| 4.2 | research on its own | LIVE | `web_search` and `web_fetch` EXIST (`brain/tools/web.py`, no key; the first version of this row said otherwise); 181 is the faculty that uses them between turns and it is IN THE TREE behind `BRAIN_MIND_INNER_LIFE`. A `RESOLVE` without a source is refused at the parser, so an answer it keeps carries where it came from **THE CAP DEFECT THAT CAPPED THIS ROW IS FIXED (186) AND THE FACULTY IS ON THE ROBOT** since the 2026-10-16T02:11:50.155Z restart; the 4.1 row carries the measurement and results 189 Part II the reading. **MEASURED, 2026-10-16, gx10-1: the research path RUNS AND HAS NEVER KEPT AN ANSWER.** Every one of the 74 passes has a paired `tool_loop` row (74 of 74) with `tools_offered` 9 or 10, and the faculty made **35 tool calls across 23 of the 74 passes (31.1%)** -- it does reach for the web between turns. But **`RESOLVE` is 0 of 74 passes all-time**, and so is `REMEMBER`; the effects it has ever produced are NOTE 28, FEEL 27, REFLECT 26, WONDER 20, IDEA 2. So an answer with a source has never once been written back, and `malformed` -- which is where a sourceless `RESOLVE` would land -- is 1 across the whole life of the faculty (0 on 61 rows, 1 on one), so it is not that the parser is eating them: the model is not writing the line. **The live exposure is bounded by `conversation_ended`**, the only reachable trigger (4.1), so the research path only runs when Ryan ends a conversation. And the read-only firewall is NOT inert here: `refused_read_only` sums to **14 across 7 of the 74 passes**, where the same counter on a social bid reads 0 (row 8) -- this faculty asks for tools that write and is refused at execution |
| 4.3 | preoccupation | LIVE | 1,360 passes, newest 2026-10-14T17:34Z; its arms carry real expiries, so it keeps re-checking (71) |
| 4.3 | loom, reverie | LIVE | starved since 2026-10-02 (brief 178): both fired on schedule and returned `nothing to work on` every time, 4/4 and 3/3 arms held, because `expires_at` is stamped at arm time and the pre-178 rows carry none. **178 landed 2026-10-15T19:39Z** and new arms now carry a shelf life -- loom **5.00 d** (`ARM_TTL_S = LIVED_S`, `loom.py:91`, wired `:156`), reverie **2.00 d** (`reverie.py:52`, wired `:81`) -- but it freed nothing on its own: a row already in the store never acquires one. **190 APPLIED 2026-10-15T20:39:07Z** (gx10-1, the live store, one transaction, no restart): the 7 held arms stamped `expires_at = last_touched_ts + arm_ttl_s`, and **NOT `updated_at`**, which `decay_curiosities` rewrites every 300 s and which would have freed 0 of 7 while printing a plan and exiting 0. The 20:44:03.549Z decay tick archived **4 arms `why='expired'`** (1 loom, 3 reverie), the first `expired` archives this box has ever recorded; both faculties then took their **first pass in thirteen days** (loom's previous 2026-10-02T22:03:20.227Z, reverie's 2026-10-02T21:01:45.494Z) and armed fresh curiosities at 20:44:43.877Z (+2.00 d) and 20:44:57.341Z (+5.00 d) -- the positive evidence 178's amended terms named. **`REFLECTIVE_EXPIRED` now ARRIVES**: `$.expired` is present on both pass rows at value 0, which is correct, because it counts arms expiring during the pass and the expiry happened in the decay tick 56 s earlier. **Loom is NOT free**: 3 pre-178 arms remain, expiring 2026-10-17T19:00Z twice and 2026-10-18T19:00Z, so loom is back at 4 of 4 and cycles while reverie (1 of 3) thinks -- a reader expecting 0 of 4 will mis-read it as a failure. `read_curiosities`'s `limit=200` is gone in the same change, so the first `mind.curiosity_decay` after the next restart carries `over_cap: 5` once, by design (results 190). **AND THEY NOW REACH THE AGENDA, which is the downstream reading 190 was owed** (gx10-1, 2026-10-16, `state.mind.agenda`): **7 of the 10 items are theirs -- loom 4, reverie 3** (the other three are ritual 2 and inner_life 1), all seven carrying `best_moment` `attentive_episode` and a 24-hour shelf life, first collected 2026-10-15T20:49:03.480Z to 21:39:03.586Z -- inside the hour after 190 applied at 20:39:07Z and after their first passes in thirteen days at 20:44:43.877Z and 20:44:57.341Z. Read the `created_ts` as the COLLECT's stamp and not the faculty's own write time: all seven fall on `agenda_collect`'s ten-minute grid, which is how the one off-grid item (the inner life's, 4.1) is known to have been written by `add()` directly. The agenda keeps one version, so this is a reading of today and not a history: **0 of 1,853,010 ledger rows carry an agenda origin**, and `agenda_collect` writes only `{added, dropped, items, writers_failed}`
| 4.3 | counterfactual replay, the hypothesis ledger | BUILT-OFF | **never once run**: 0 `reflective_pass` rows all-time, 0 priors, 0 conjectures. The knobs are ABSENT from the brain's environ, not set off -- 18 of 22 `BRAIN_MIND_*` names unset, so the enabled set is the dataclass default. Their nightly halves DO run, pruning empty lists (71, 2026-10-14) |
| 4.4 | own activities (watching, reading, dozing, music) | NOT BUILT | design 3.7, plan F1. **The clause "Roon play transport NOT BUILT" was STALE and is corrected 2026-10-18 (221, gx10-2): the transport landed with 215 and has been LIVE since 2026-10-17 23:59Z** -- see row 9. What is NOT BUILT here is the robot choosing to put music on of its own accord; the tools it would use to do so exist. The row's status is unchanged. |
| 4.5 | the frame on an interpretation (the Glance) | NOT BUILT | plan F2 |
| 5.1 | mood, episodes, stance; mood pushed to the body | LIVE | |
| 5.2 | needs (drives) | LIVE | growth has nothing to point at (6.1). **192 step 0a WORKED ON ITS FIRST EXPOSURE** (`d5718d52`, committed 2026-10-15T23:21:54Z, live from the 2026-10-16T02:11:50.155Z restart; gx10-1 read it 2026-10-16). `$.drives` on every `mood_history` row had been an EMPTY OBJECT for the table's whole life because the `MoodInputs` constructor omitted the argument -- a declared field with no producer, the `Gate.decide`-has-no-caller family hiding in a dataclass default (`mind/src/mind/mood.py:1062-1090`, the `mind.drives` read at `:1091-1092`, the one-argument repair at `:1101`). **First non-empty row 2026-10-16T02:26:50.251Z with 3 keys** -- the first `mood_history` tick after the restart, 15 minutes in -- `competence`, `restless`, `social`, all 0.0 and a REAL zero, corroborated against `state.mind.drives` rather than taken on trust, **against 3,120 empty objects of the 3,124 rows that carry the key**. It is **4 of 4 since the restart** and the series MOVES: `restless` 0.0 -> 0.0576 -> 0.2058 -> 0.0 over 45 minutes, which makes it a discriminator and not a flat zero, and gives 4.1's quiet trigger its first level reading (peak 0.206 against `QUIET_FLOOR` 0.6). `drives.chronic` -- the time-weighted mean of rule 105, averaging `row.get("drives") or {}` at `mind/src/mind/drives.py:199` -- had been averaging empty dicts for 39 days and reporting a number; it now has inputs, and every `chronic` figure dated before this restart was computed over nothing. **201 IS ON THE ROBOT since the 2026-10-16T11:36:02.609Z restart** (gx10-1, published with 202 in ONE gated restart; `gateway/brain_started` from the ledger's own row, `quiet_hours` appearing **0 times in `restless_level`'s body in the live tree**), and **THE ONE GATE IN THE MIND THAT DESTROYED A QUANTITY IS GONE**: `restless_level` returned 0.0 outright inside quiet hours (23:00-08:00) and now runs the `RESTLESS_AFTER_MIN` 75 -> `RESTLESS_FULL_MIN` 210 ramp whatever the hour. A need is a quantity and never a switch (RYAN-DECISIONS 83). The no-anchor case stays 0.0, because no engagement ever recorded is a different fact from night. **NO DAMPER REPLACES IT, AND THAT IS A RULING AND NOT AN OMISSION**: the level is clamped to [0, 1], so a subtraction `d` only moves the mull's crossing to 0.6875 + `d` (`VALUE_PER_RESTLESS` 16.0 against the rung's cost 11.0) -- a cliff whose location is `d` and a hard door at `d >= 0.3125`, which is not a gradient. The slower night ramp, the same damper on the time axis, is RYAN-DECISIONS 86 and sits with Ryan UNRULED. The night is held in the gate instead, by `resting`, a refusal taken before the arithmetic (Ryan's 26.2: night is energy, not a gate). **MEASURED, 2026-10-16, gx10-1: the level read 0.0 at `updated_at` 11:31:42.003Z, the last tick under the old code, and 1.0 at 11:46:02.799Z, the first `drives_tick` after the restart (600 s cadence) -- on a `last_engaged_at` of 1792137410.4634924 THAT DID NOT CHANGE BETWEEN THE TWO READS**, 219.8 min of disengagement, `quiet_hours(now)` True at both. The same input returned 0.0 an hour earlier. The mull value is then `restless x VALUE_PER_RESTLESS` = **16.00 against the gate floor 11.0**, affordable with no accrued pressure at all. **So the 0.2058 peak this row and 4.1 have both been quoting is FINISHED as a figure** -- it was the function refusing to answer, not a settled robot -- and it is superseded in the one table that keeps a series: `$.drives.restless` on the mood rows reads 0.0 at 11:06:41.847Z, 0.0 at 11:21:41.874Z and **1.0 at 11:51:02.677Z**, which brackets the step durably (`state` keeps one version, so the two `mind.drives` reads above are not re-fetchable and never will be). The 11:36Z sample is absent because the restart took that tick. **AND THE SHARED-CONSTANTS CLAUSE IS NOW NARROWER THAN ITS NAME.** `mood.bored_frustration` still returns `(0.0, 0.0)` at night on `BORED_NIGHT_FROM, BORED_NIGHT_TO = 21, 6` (`mood.py:377-383`, `:184`) -- a DIFFERENT window from `quiet_hours`' `QUIET_START_DEFAULT 23`/`QUIET_END_DEFAULT 8` (`mind/common.py:45-46`) and a different mechanism, both verified at the writer -- so from 2026-10-16 the drive ramps at 3 a.m. while the boredom term in the mood is flat. Rule 102's "mirror mood.py's ramp" holds for the CONSTANTS only, and `test_restless_shares_moods_constants` (`tests/rules/test_mind_drives.py:63-67`) stays green because it compares constants and not behaviour: **a test passing for a reason that has stopped being the reason.** Aligning them needs a damper in `mood`, which planning withdrew on the need, so it is OPEN and belongs beside RYAN-DECISIONS 86. Results 201 **212 LANDED THE NIGHT DAMPER ON THE NEEDS AND HALF-CLOSED THIS ROW'S OPEN CLAUSE** (Ryan, RYAN-DECISIONS 86, 2026-10-17 00:52Z: "I think we should slow them at night"). Both the stimulation and connection needs now divide their ramp by `REST_CIRCADIAN_CURVE` INSIDE the time integral (`integral dt/mult(t)`, not `elapsed/mult(now)`, which is NON-MONOTONE: anchored at 17:00 it falls 1.0000 at 21:00 to 0.3333 at 01:00, shrinking the need by two thirds across eight hours of being ignored). The curve has ONE OWNER both `brain` and `mind` import, `mind/common.py`, pinned by AST at one assignment site over 193 files. `social_level`'s quiet-hours ZEROING -- the last hard night gate in the mind -- is replaced by `1/mult` weighting on the knob's ON path and kept verbatim on the OFF path, because for that need "as today" IS the zeroing; behavioural, 30 min of presence at 02:00 reads 0.0 off and 7.5/120 on. **THE MOOD HALF STAYS OPEN**: `mood.bored_frustration`'s own 21..6 window is untouched, so the divergence this row describes is removed in the drives and unchanged in the mood, and the damper in `mood` remains the open item beside 86. `competence_level` left alone (days-scaled). The multiplier is published on the append-only `mood_history` row beside the levels it grew under, read THROUGH the drives row rather than recomputed at the mood tick's clock; absent reads None and never 1.0. Results 212 |
| 5.3 | taste store; opinions nightly | LIVE | verdicts, concept-tastes and the taste gain NOT BUILT |
| 5.4 | soma vitals | LIVE | transition beats not admitted (BUILT-OFF) |
| 5.4 | rest depth, the name gate, the sleep rule | LIVE | 171; 69 at its default |
| 6.1 | goals | NOT BUILT | becoming reads an empty corpus for them |
| 6.2 | curiosity | LIVE | cannot act above rung 1 by its value scale. **195's DECAY ROW IS LIVE AND HAS APPEARED, 2026-10-16T09:56:41.784Z** (gx10-1, from the 09:51:41.731Z `brain_started` marker; the reading results 195 said was this box's to take). The `mind_curiosity_decay` job fires every 300 s (`mind/src/mind/residents.py:13`) and the first row landed **300.05 s after the marker**, carrying `decayed 22, open_before 22, open_after 22, over_cap 0, abandoned 0, archived {}`. **`open_before` is the denominator**: without it a row of zeros cannot distinguish "nothing to do" from "nothing there", and it is the one thing the `state` row does NOT carry. The state row `mind.curiosity_decay` agreed to the value 1 ms apart (`updated_at` 09:56:41.783Z, its own `at` 09:56:41.779Z), so the comparability the writer's comment intends (`mind/src/mind/curiosity.py:595-597`) holds in production -- **and five minutes later that state row was gone**, overwritten by the 10:01 pass, so the ledger row is the only surviving record of that pass's `open_before`/`open_after`. The write is UNCONDITIONAL (`:599-607` inside a try at `:598` that guards only the write, logging at `:609`), so **an absent row means the job did not fire** and the distinction is decidable. `over_cap 0` against the pre-190 series (`02:16:50 over_cap 5 / NOT READ / 02:26:50 over_cap 0`) is consistent with 190's repair. Privacy asserted and not trusted: no key named `slug`, `subject` or `text` on the row. 195's sibling `curiosity.drop` is **0 rows all-time and that is ABSENT** -- it needs a pass that actually drops, and `over_cap`/`abandoned` have read 0 on every pass so far (results 191 sections 5 and 6) |
| 6.3 | intentions | BUILT-OFF | extraction on; the scanner and firing have no caller; writes agenda items |
| 6.4 | rituals | BUILT-OFF | modelled; an agenda writer; no claim caller |
| 7.1 | the three context tiers | LIVE | 211 (2026-10-17, the planning session's note on the landings; the worker moved no row, section 7.2's text being unchanged): every stamp the model reads is in the robot's one zone through one renderer (`context/stamps.py`, live 01:44Z), the day it is told is the robot's (`store/boundary.py`, live 07:22Z), and the nightly's two conversions and the two silent attaches of the mind and the nightly are repaired (aa445f40, not yet published). 184, 2026-10-15: **the identity files are Ryan's and a hand's, never rewritten at runtime.** `load_bootstrap` has one call site (`brain/context/assembly.py:763`, read once at boot) and no runtime writer exists — 26 enumerated filesystem-write primitives across all four src trees, 0 reaching `prompts/`, and `mind/src` has 0 of any kind. SOUL/IDENTITY/USER are his byte-for-byte from his own workspace: `PROVENANCE.md:52-80`'s LF shas reproduce today (`ac4e9f90…`/`5d6b35fc…`/`057544f5…`, 3,484/553/866 B), by provenance and NOT by rendering (`bootstrap.py:72-74` interpolates no turn). AGENTS and TOOLS are ours |
| 7.2 | recall and the warm cache | LIVE | 184, 2026-10-15: **excluded by SCOPE, not by name** — nothing names `reachy-iv` (`grep -c` in `recall.py` is 0) and there is no hidden-session flag or allowlist. `recall.py:316-320` scopes the MERGED hit set once (`_scope_to_session` at `:514`; turns `:533-534`, ledger `:541-542`, default-deny `:555-566`), reached every turn via `engine.py:4654`. Measured 0 of 21 `reachy-iv` rows kept from an unscoped pool that surfaced them, 0 of 5 on the ledger half. Symmetric: the inner voice's own 129 recalls are scoped to `reachy-iv` and exclude his. `recall.py:319` was `if session_id is not None` — a caller passing None removed it wholesale. **185, 2026-10-15 (live since the 03:40:56Z restart): it now FAILS CLOSED.** A None session is refused as the function's first statement, before any leg runs (`recall.py:306-307`, reasoned at `:290-305`), returning nothing rather than raising because three docstrings promise this module never raises and a privacy fix that can kill a turn gets reverted. `reason='unscoped'` is deliberately distinct from `'empty'`, and one ledger row per refusal carries the caller's `module:lineno` (`gateway`/`recall.unscoped_refused`). All three production callers pass a session; the counter is a TRIPWIRE expected to read 0 for ever, and reads 0 |
| 7.3 | the nightly becoming and its pool | LIVE | 18 faculties (23 registered as of 2026-10-19; the 18 is older than the registry and is corrected by a count taken from `nightly.registry()` by import rather than by grep) |
| 7.3 | a failed nightly leg is retried for the same date | LIVE | **232 IS LIVE from 2026-10-19T16:35:36Z (gx10-1's gated ordered restart; `b136ea96` is an ancestor of the running tree). Step 5's read of the first nightly after it is STILL OWED -- the 2026-10-20 08:45Z pass -- and whether the `RETRY_MAX_DAYS = 3` edge is inclusive has NOT been read, so 2026-10-17 clearing is not assumed.** This clause read NOT YET LIVE for four hours after the publish; corrected by gx10-1 at 2026-10-19 21:00Z. The section's retry clause was **not true of the tree**: a leg's stamp made a failure count as missing, but `arm_resume` only ever targets the date of the window it stands in and refuses outside one, so a leg that failed at the window's end or at a boot catch-up was never offered its date again and `nightly:<leg>@<date>` kept its `error` for ever. The loss was permanent, not late. Both of `becoming`'s two failures in 39 nights went that way, and **they are two different error classes, not one**: `@2026-10-17` a `ConnectError` in 546 ms at a boot catch-up 4.6 min into a weight load, `@2026-09-28` a HELD call in 369 ms at the scheduled 08:45Z grid. A fix covering only the connection class would have recovered one digest and lost the other. Now a failure where **no model ever answered** (either class) stamps `deferred` rather than `error`, classified at `becoming.call_json` — the single seam every nightly model call goes through, verified rather than taken from its docstring — so it covers every model-calling leg with no new `Faculty` field and no name list; `attempts` rides in `after_guards` (the `jobs` table has a fixed column set and refuses an unknown key); the date is re-offered oldest-first for `RETRY_MAX_DAYS` 3 nights, after which `abandoned` records a gap its dependants can still see. `error` keeps its meaning: the leg reached a model and did not do its job. The 2026-10-17 digest is past recovery by other means and 2026-09-28 is past any sane bound; both are recorded lost. |
| 7.4 | episodic, eras, people, weekly reflect | LIVE | 184, 2026-10-15: **the floor is NOT BUILT, and "byte-guarded" is a misnomer** — no byte count or size threshold exists. `reflect.py:109` compares the CHARACTERS between `<!-- floor:start/end -->` (`:117-120`). It has **0 production callers** and no SOUL.md writer exists (`reflect.py:14-18`; `test_this_port_has_no_path_from_a_model_to_soul_md` asserts the absence). And `prompts/SOUL.md` carries **0 of the 4 markers**, so the fail-closed guard returns True even comparing the file to itself: a writer added tomorrow would refuse EVERY write |
| 8 | reflective tagging; voiced-only writeback; read-only at the registry | LIVE | read-only moved from the OFFER to EXECUTION in 177, **ON THE ROBOT since the 22:56:43Z gated restart** (gx10-1; `brain/src/brain/tools/registry.py` blob `e5b6e44e` identical to the receipted tree `a46a9c3b`): `ToolRegistry.execute` refuses a tool whose own `read_only` is false on a turn the robot started itself, counted as `refused_read_only` on the `tool_loop` row. The reverse-apply shows the executor RUNNING without it (results 177 section 3). **READ 2026-10-15 on a real bid** (run `rb893c377d673`, the 06:41:20.917Z remark): `tools_offered` reads **9** where it read 3, and `refused_read_only` is **PRESENT with value 0** — read by key presence, not against a default; the bid asked for no tool, so nothing could be refused. Rows written before the 22:56:43Z restart do not carry the key at all (results 177 section 10.1) |
| 8 | the echo cut | LIVE | 184, 2026-10-15: no reader of the scene re-reads a previous caption. `blocks.py:395`/`:429-434` withholds any gist older than `GIST_MAX_AGE_S` 180 s (`:131`); `social/l4.py:267` `scene_brief` passes counts and closed enums only (`:296-306`) with `interruptible` deliberately excluded (`:307-310`); `perception/gist.py:1037` is stateless so the captioner cannot read its own last caption; `preoccupation.py:435` holds the anti-echo gate at `MIN_BEATS = 2`. Separately the robot's own `role='user'` rows never reach the heard window (`mind_loop/residents.py:187`, keyed on `turns.source`): 0 of 3 live, 584 of 4,583 all-time dropped. **185, 2026-10-15: the filter is now seen to KEEP, not only to drop** — eight states (the seven values of `turns.source`'s live CHECK, parsed off `sqlite_master`, plus NULL) with the kept set asserted as a set EQUALITY; `overheard` is dropped by design (`docs/rules/mind-inner-voice.md:75`, carried separately at `:148`). Live over 48 h: kept 150 of 235, both kept sources and three dropped ones present. The filter held a THIRD copy of `("voice","web")` that the two-literal pin could not see; it now reads `HIS_TURN_SOURCES` (`residents.py:197`). **A related gap, ruled into 183:** `apply_self_effects` (`loop.py:1564-1578`) writes four moment sources the firewall's set does not hold, so those moments are not flagged `reflective` and enter the lived ground (`preoccupation.py:447`). They do NOT reach `day_felt` — that is `mood.nudge`'s own vocabulary (`mood.py:653-688`, written at `:687`) and no path turns a moment into a nudge. Bounded today: the only caller is in the superseded `mind_propose` |
| 9 | memory, camera, briefing, deep think, enrolment tools | LIVE | 218 (gx10-1, 2026-10-17, live 19:26:41Z): `briefing_read` had LEFT THE ROBOT AT EVERY RESTART, because the tool's registration lived in process memory and was rebuilt only at the fetch and summary job edges, never at boot, so a good briefing sat unreadable for up to three hours after each publish; applied at boot now (`tools.count` 13 to 14, `families` 7 to 8, `prefix_tools` 14, `core_families` unchanged at 6, all five written before the restart). And the scrobbler's wiring failure is a counted `swallowed_exception` row instead of a `skipped` indistinguishable from waiting for the core. CORRECTED 2026-10-17 (the planning session, on the code and gx10-1's live read of 30 items over 18 sources): the fetch keeps five per source but the SUMMARY cuts the cache to the first 30 in list order (`mind/briefing.py` `ITEM_LIMIT`), so only the first six sources, the news feeds, ever reach the model, and the prompt asks for 'the news that matters most'; brief 216 fixes both. **175 is ON THE ROBOT** since the 18:23:44Z brain restart, confirmed by the 19:17Z fill (gx10-1, `fetched_at=19:20:04.753Z`): **18 of 18 sources ok** (was 15), **86 items** (was 100, and 1 + 17x5 = 86 is now the ceiling against `MAX_ITEMS` 100, so fetch order can no longer starve a tail), every feed `items=5` (decision 72), and three reddit entries carrying `waited_s` 61/60/59 -- **180 s of pacing inside a 184 s fetch**, `retried 0`, `skipped: wall_cap` 0 **182, 2026-10-15: the fetch now leaves its per-source record** — the ledger row gained `{host, kind, ok, status, items, waited_s, retried, elapsed_s}` per source (host is the hostname only; never a title, link or weather text), live since the 00:37:09Z restart, first carried by the 01:17Z fill. The aggregates were always there in 264 rows keyed `$.job` since 2026-09-06; the attribution was not. **216 CLOSES THE CUT AND IS IN THE TREE, NOT YET LIVE** (gx10-2, 2026-10-17; Ryan, RYAN-DECISIONS 91: *"We decided on top 5 from each source, no 30 story cap was mentioned. Remove the cap."*). The before-reading, through the real writers on the pre-216 tree with the live eighteen-feed list, is this row's own claim in one number: **30 headlines from 4 of 12 distinct sources**, 921 tokens. `ITEM_LIMIT` is REMOVED outright -- not raised and not made round-robin -- so the fetch's five per source is the only cap and the dedupe is all that survives of s21's 'top 30' (the port carries no score, so it was never a top). **AND THE BRIEF'S HOST-TO-KIND TABLE COULD NOT HAVE NAMED HOCKEY**: four feeds share `www.reddit.com` and carry four kinds (`/r/canucks/`, `/r/Music/`, `/r/technology/`, `/r/VictoriaBC/`, results 175:60-63), and the item's stored `source` is `scheme://host` (`integrations/briefing.py:434-440`), so the subreddit is destroyed at the fetch and no reader downstream can recover it -- one of the two kinds Ryan said he never sees, unnameable by the design as briefed. The topic is derived from the FULL URL at the fetch instead and carried on the item as `topic` (never `kind`, which is taken for the transport kind), with one owner in `mind/briefing.py` that `brain` imports; an unknown host is `other`, never dropped, and sorts last. The prompt stops saying 'the news briefing', names the headings present, asks for stories ACROSS them with at least one per heading, and groups the headlines under `### heading`. After: **90 headlines from 12 sources under 7 headings, 2,593 tokens** against a 60 s `SUMMARY_DEADLINE_S` and a 0.04 ms build. 22 arms red on the pre-216 tree, 53 green after. The live read owed is gx10-1's first summary after the publish: `items` and `sources` on the `briefing_summarize` row, the STORIES count, the distinct topics behind them, and the call's elapsed. Results 216.  **THE BRIEFING CHOOSES FOR HIM (223, gx10-2, 2026-10-19; IN THE TREE, NOT YET LIVE).** RYAN-DECISIONS 91: "5 stories is a good guide, but the robot should be directed to base the choices by things it thinks I would like or be interested in based on what it's learned of my personality or recent conversations." `mind/briefing.py`'s new `interest_frame` renders what the robot has learned of him -- the people record, the nightly digest, the episodic story and the open curiosity arms, each through its OWN reader -- as a bounded block of first-person lines in the system prompt beside the persona, and the selection sentence becomes "about 5 stories ... judged by what HE would most want to hear". THE ONE-PER-HEADING FLOOR IS REMOVED: coverage and his interest cannot both be the rule, since a floor guaranteeing every heading a story spends his five on headings he does not care about; the grouping stays as context. The block's LINES carry his subjects and go only to the local engine his own turns go to; the row gets PROVENANCE only (which surfaces had content, lines, chars), asserted by an arm that seeds a sentence and requires it absent from the row. The `interests` integrator remains OWED and is not faked: 223 writes no `mind.interests` row and an arm pins that. Live reading owed to gx10-1: the first `briefing_summarize` after the restart with the frame's provenance, stories 3 to 7, and the headings represented against the headings offered **238 IS IN THE TREE, NOT YET LIVE (gx10-2, 2026-10-19): live at gx10-1's next gated brain restart.** RYAN-DECISIONS 96, his words: "the last successful is fine, no matter how old. I might go on vacation for a week, that doesn't mean what's there is wrong." 223's interest frame read the night's digest through `Digest.of`, whose date guard returns an EMPTY digest unless the stored `mind.becoming` row is FOR the day asked for -- correct for the seven nightly legs each integrating one target date (s4.4's re-run guard turns on exactly that comparison) and wrong for a reader asking what the robot knows of him. So on any morning whose nightly failed, the frame's richest surface vanished in silence and the block filled from the people record alone, measured over 2026-10-17 to 19 in results 223 section 7. `Digest.newest` is a SEPARATE entry point beside `of` rather than a loosened guard, because both questions are live; the legs' date-exact read is unchanged and pinned by its own arm. No age limit, which is his ruling and not an omission. The digest's own DATE now travels with every line it produces -- "last night" only when it is last night, else "on <date>" -- because a week-old theme rendered as last night's is the stale-row fault 230 fixed in the room block. A row with no date is absent rather than dated to today. |
| 9 | home automation (Home Assistant's four typed tools) | LIVE | since the 2026-10-17T05:55:08Z brain restart (215 step 0, gx10-1): Ryan appended `HA_URL` and `HA_TOKEN`, the probe read reachable and the `home_assistant` family registered (before: `credentials absent`, family None); built since task 12 D.1 and never offered until then; the first house request is his test, unread as of 2026-10-17 05:58Z |
| 9 | Roon play | LIVE | **PAIRED AND LIVE 2026-10-17 23:59Z** (gx10-1; Ryan's Enable click at 23:56Z, the token saved 0600, a brain-only restart under the quiet gate; `roon_tools` 6 of 6 offered 5 s after the restart, the set SWAPPED from `roon_status` alone to the six real tools as `roon.py:395-396` describes; the core at its configured address answering 11 of 11 probes since 22:14Z; none of the six invoked, offering them being the evidence; annotated by the planning session, the row's text below is the pre-pairing state). **215's TRANSPORT IS IN THE TREE AND GATED ON PAIRING** (gx10-2, 2026-10-17; NOT YET LIVE). Six tools with closed schemas behind the existing probe -- `roon_zones`, `roon_now_playing`, `roon_search`, `roon_play` (Play Now only), `roon_transport` (an enum of five), `roon_volume` (absolute percent under `ROON_VOLUME_CAP`, default 70, over it REFUSED and never clamped because a clamp answers 'done' to a request it did not carry out). Zones resolve exact then substring with ambiguity refused and the candidates named. A THIRD STATUS, `unpaired`, sits beside reachable and unreachable, because 'the core answers and the extension is not enabled' is neither and read as a fault when it had to be one of the two; unpaired offers `roon_status` alone. The paired state is read on every probe and every scrobble, NOT at startup, so the transport arrives on the first probe after Ryan's Enable click with no restart. **AND THE SCROBBLER'S SOURCE HAD NO WRITER**: `briefing_music.py:129` reads `mind.roon_now_playing` and nothing in any package set it, so `stub_now_playing` was the only path and retiring it meant creating the writer (`app.py`, after the mind loop is built). `roonapi` is declared with the lock regenerated, bringing seven packages into the brain. **THE TOKEN'S LOCATION IS NAMED NOWHERE IN THE TREE**: brief 215 said `~/.config/hexapod/`, a write gx10-1's own permission settings refuse, and choosing a directory outside that guard would be guard shopping -- a guard on secret-store writes exists so a human decides where secrets land. `tools/roon_pair.py` takes the path as a REQUIRED argument with no default, never prints the token, and says out loud that it is waiting for the click. 20 arms. The live read owed is gx10-1's publish, then the pairing script, then RYAN-DECISIONS 89's Enable click, then the first real scrobble row. Results 215. **TWO OF THE SIX COULD NEVER HAVE WORKED, AND 221 FIXES THEM IN THE TREE, NOT YET LIVE** (gx10-2, 2026-10-18). `roon_search` called `RoonApi.search_media`, which the installed `roonapi` 0.1.6 does not define (41 public members, enumerated), so every call raised `AttributeError`; and `roon_play` handed `play_media` the list `[kind, query]` where that method wants a browse path from the root. **This row's own evidence was the hole**: "none of the six invoked, offering them being the evidence" -- offering a tool is not evidence that it works, and nothing invoked them until Ryan did. Every test in the tree faked `RoonAdapter`, never `RoonApi`, so the suite was green over two dead paths (the hand-written-stub fault with the stub one level too high). 221: search drives the core's own search through `browse_browse`/`browse_load` in the zone resolved BY NAME (the first-in-the-listing pick is gone) and returns a key per result; play takes that key and walks the Play Now action IN THE HIERARCHY THE KEY CAME FROM (not `play_id`, whose own source hardcodes `hierarchy: browse`, while an `item_key` is scoped to the hierarchy that issued it); `play_media` stays behind its own root-path argument. The fake is GENERATED from the installed class by `inspect.getmembers`, so a method that does not exist cannot be called green. **And a tool call now leaves a row**: one `ledger` row per call at the registry's run site (`tool_call`, family, ok, error CLASS, ms, argument KEYS never values), because this defect's only symptom was an absence -- a well-formed refusal body, nothing raised, nothing logged, no row naming the tool. The live reads owed are gx10-1's publish, then one bench `roon_search` by its hand to confirm the core's search headings, which gx10-2 has no core to read. Results 221  **THE KEEPALIVE WRAPPER (222, gx10-2, 2026-10-19; IN THE TREE, NOT YET LIVE).** `roonapi` 0.1.6's `roonapisocket.py:124-125` carries a shim for `websocket-client` 0.49 that substitutes the `WebSocketApp` for a FALSY payload, so every empty frame raised `AttributeError: 'WebSocketApp' object has no attribute 'decode'` on 1.9.2 -- 3,120 of them in 140 minutes (gx10-1, 2026-10-18). Fixed at our boundary, not by a `websocket-client` pin that would move both boxes' `uv.lock` for one library's comment: a subclass whose only override drops a falsy payload instead of substituting it, installed by rebinding `roonapi.roonapi.RoonApiWebSocket` before `RoonApi` is constructed. THE SEAM IS THE CLASS BECAUSE A RECONNECT REBUILDS THE SOCKET: `_socket_watcher` calls `_server_setup` again, which constructs a new `RoonApiWebSocket` and a new `WebSocketApp`, so the obvious instance-level wrapper would have tested green and evaporated at the first reconnect, which is the event the fix is about. Two brief premises corrected at the source (results 222 sections 1.3 and 1.4): the constructor takes no socket class, and `on_message` does NOT tear the socket down -- its except only logs, and the only assignment to True is `:52`, in `run()`, when `run_forever` returns, and `:76` clears it (gx10-1's refinement: a reader greps `failed_state`, finds two sites, and a claim of 'one place' leaves them unsure which half to trust), so the exception count and the socket-loss count are two numbers whose link is unestablished. The drop is COUNTED (`empty_frames_dropped`), because a fail-open whose only symptom was a log line is how this ran 140 minutes unnoticed. Live reading owed to gx10-1 at the restart: the round trip (one bench `roon_search` with its transport frames counted first) and the before/after rates |
| 11 | the console's per-faculty views | LIVE | 184, 2026-10-15: **six of six carried as navigation**, not the document's word only. `console/index.html:2412` `DOMAINS` (world `:2413`, perceive `:2461`, feel `:2532`, think `:2554`, act `:2789`, remember `:2882`), registered as routes at `:3334-3336` and rendered by `navFor()` `:854-868`; the organism map `NODES` `:1783-1790` carries the same six. Served live from disk per request (`console/__init__.py:167-176`), worktree blob equal to HEAD's. Not to be confused with `console/domain_views.py:27-84`'s `MIND_DOMAINS` — six names, the wrong six. **188, 2026-10-15 (live since the 19:38:59Z restart)**: the conversation view showed every session because the turns endpoint's session filter was optional, so an absent key meant all 36. `_session_scope`/`_session_where` (`api.py:880`, `:895`) now branch on key PRESENCE and return `{}` only for the literal `all`, resolving otherwise to `api.session_id` (`:444` from `cfg.session_id`, live `reachy`) and never to a literal. 83.01% of `role='user'` rows are the current session's; the combined not-his predicate was 20.52%. **The live path was scoped in the browser only** (`console/index.html:1359-1392` at 188): `events.py:420-422`'s `store_tap` published every session's newest `turns` row WHOLE -- `session_id` and `text` -- to an unfiltered `/events`, so the data crossed the wire and client JavaScript dropped it; a follow-up was routed to the planning session (results 188 section 4). **191 IS THAT FOLLOW-UP AND IT IS LIVE, 2026-10-16T09:51:41.731Z** (gx10-1; the `gateway/brain_started` marker read from the ledger's own row and not from `systemctl`, on receipt `gates191d` -- LIGHT, span 31 paths, two gates, sum-of-exits 0, HEAD `301ced09`, tree `58977a56`, pushed byte-identical to the receipted tree at 09:49:32Z. It had read BUILT, NOT YET LIVE since the build earlier the same day.) **THE FIRST LOOK IS STILL OWED**: there is no JavaScript engine on either box, so the page's half has only ever been asserted over source and the restart is its first execution anywhere; nobody has yet read the newest pass collapsed, expanded one, or confirmed nothing of his session changed (results 191 section 0). Step 0, the privacy half: every event now carries the session its payload names (`events.py:131` `event_session`, derived FROM the payload so no producer can forget to tag), a subscriber carries the sessions it asked for and `Subscriber.offer` refuses an out-of-scope event before it enters the queue (`:234`), the `Last-Event-ID` REPLAY is filtered by the same predicate (`:354`), and `/api/events` resolves the scope from `?session=` with the conversation as the default and `all` only when asked (`api.py:2384`, `_session_scopes` `:926`). The browser's `keeps()` is now a belt. The second half, RYAN-DECISIONS 75: the inner life's passes come back into the conversation view as COLLAPSED entries in time order -- `GET /api/mind/inner_life` (`mind_views.inner_life`, `mind_views.py:980`, **`:952` until `97c6bc7c`**) pairs each pass's two `reachy-iv` turns with its `mind.inner_life` row by `run_id` and builds the line from that row's counts, and the page merges the two streams by `ts` (`console/index.html:1719`). **A PASS IS A ROW WITH A `run_id`** (`mind_views.py:907`, **`:879` until `97c6bc7c`**): 149 of the 225 rows on gx10-1 are `capped` bookkeeping (116 `passes`, 33 `cleared`) and none is a thought. The counts live INSIDE `$.effects` (`inner_life.py:1099-1101`, **`:1056-1058` until 197's insertion**), present on 225 of 225 rows and non-empty on only 30, so most passes correctly read "no effects" -- and `effects` is **null**, not `{}`, for the 129 of 205 `reachy-iv` turn pairs that predate the row entirely, because "not recorded" and "none" are different facts. The page spells neither session's name: it sends the words `conversation` and `inner_life` and displays the names the answers carry (188's rule, extended). **WHAT THE PUBLISH ADDED, 2026-10-16: the row enumeration, because 197 added a fifth shape and the test caught it.** `gates191c` came back RED on `test_is_pass_is_a_positive_predicate_over_every_row_shape_task_191`, which asserts the denominator of `self._row` call sites so "a fifth shape added to the faculty fails this test rather than appearing in his chat as a thought"; 197's blocked firing (`inner_life.py:995`) was the fifth and the assertion read `5 == 4`. **Production was sound and is unchanged**: `_is_pass` is `bool(row.get("run_id")) and row.get("capped") is None` and a blocked row carries no `run_id`, refused a second time ahead of Python because `_inner_life_rows_sql` (`mind_views.py:923`) filters `json_extract(json,'$.run_id') IN (?)` and `NULL IN (...)` is NULL (1 row for a real run_id, 0 for NULL). The denominator is now a NAMED CLASS of five keyword-set shapes read off the writer by AST with the count asserted LAST, because two sites could share one keyword set. **The reason it is not hygiene: `_pass_line(blocked_row, {})` returns "inner life, conversation ended: no effects", BYTE-IDENTICAL to the line a legitimate effect-free pass produces** -- a blocked row in this view is a believable thought, not a tell. And a hole this row's own 188/191 narrative did not have: `mind_views.py:754` promised that keying `TRIGGER_WORDS` (`:814`) on the writer's imported constants makes a renamed trigger an ImportError "and not a label that quietly falls back to its raw spelling" -- which protects against a RENAME only. 197 ADDED `TRIGGER_CAP_CLEARED` (`inner_life.py:108`), the table did not grow, the spelling took the `_`-to-space fallback (`mind_views.py:888`) in silence, and no test referenced `TRIGGER_WORDS` at all; latent because a cap row is never a pass. Closed with the population read off the writer by TWO paths and the union judged, and a must-fail arm that replays 197's history. **The rendered phrase cannot be the instrument**: for `conversation_ended` the `TRIGGER_WORDS` entry and the fallback are the SAME STRING, so a test reading the phrase is blind on the busiest trigger there is -- membership is the instrument (results 191 sections 1, 2 and 2a) |
| 12 | the body plan | LIVE | the speech box on the switch since 2026-10-12 |
