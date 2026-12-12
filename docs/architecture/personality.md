# Runa on Hexapod: how a personality emerges

*The architecture of record for the robot's behaviour: what each system is for,
how they combine, and why. Present tense throughout, as intention. Section 14 is
the audit that says what runs today.*

*New here? The [README](../../README.md) is the short overview, with diagrams, and links into the sections below.*

> **Maintenance contract (read before editing).** This is the vision the
> project builds toward, and it is maintained, not archived. Read it before any
> brief that touches the mind, the social layer, perception's outputs, the body's
> expression or the console, and update it in the same push as any change to how
> a system works or what it is for. Sections 1 to 13 describe the robot as it is
> meant to be, in the present tense, with no build history; section 14 is the
> audit, the one place that says LIVE, BUILT-OFF, NOT BUILT or READ OWED per
> system, dated; a landing replaces its audit row with a short current-state entry and
> never appends to it, and every landing that changes a system driving behaviour
> revises the readable sections in the same step (decision 249: "From now on,
> architecture.md should be revised after every change that changes the systems that
> drive behavior."). Ship dates, incidents and measurements go to `docs/results/`
> and the handoff; constants and knobs live in code with their tests; Ryan's
> rulings live in `docs/RYAN-DECISIONS.md` and are cited here by number. A brief
> names the section it serves; a landing moves the audit row. The source this
> was written from is RRRobot's `docs/personality-architecture.md` (read
> 2026-10-14, read-only), kept where it was right and departed from where this
> project found something better; section 2 of
> `social-autonomy-design.md` records the departures with their reasons.

---

## 1. The thesis

Runa is a small desk robot that lives with Ryan. It was called Reachy, the
name of its body (a Reachy Mini), until 2026-12-12, when he gave it the name
it had said it liked best (decision 416; 971). The name is held in one place
in code (`fixups.CANONICAL_NAME`, with the former name beside it) and every
prompt, address word and listened-for name derives from it; it still answers
to Reachy, and the names it answers to are a live console setting
(`robot.wake_names`). Internal keys that are not its name to anyone (the
session ids, the subject key `reachy`) keep theirs. Its personality is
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
- **Every fact is a row, and his words may be one.** Behaviour is readable
  afterwards from the store: kinds, counts, probabilities, times, and the text
  itself where a faculty keeps it; the console shows him all of it. There is no
  privacy rule in this system (Ryan, 2026-10-23, decision 107: "this is my
  personal hobby project for me myself and I"). What never becomes a row is a
  secret: tokens, keys, the env files that hold them; that rule is security and
  stands. Counts and lengths remain the default in records and messages only to
  save tokens.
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

<a id="s2-1"></a>
**2.1 The room model.** One perception process on the brain's box runs the
camera at a few frames a second: face detection, embeddings, a tracker with
hysteresis and resurrection, a gallery of enrolled people and **anonymous
banks** for strangers, so a stranger who visits twice is the same stranger and
introducing them names a bank that already exists. Identity is spelled on
three rungs (`tr:` a track, `anon:` a known stranger, `id:` a named person) and
every migration between rungs is a row that says which way it went. An arrival is
one wake: a newcomer the gallery has not yet named is held for an identity grace, and
the wake that reaches the brain is the named one at the entry's own time, or the
anonymous one once the grace lapses; a newcomer gone inside the grace wakes nothing
(358, on 357's read of two wakes per entry). A face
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
gx10-1's corrected row). A camera is RECOVERED only on a fresh observation,
never on a fetch that was merely refused, and a perception stop carries the
open outage so the next child can close it (274, live 2026-10-25: 26 of 39
earlier recoveries were paper); the stall is one row and a console line (272).
The boxes fix the camera themselves: when it has been faulted longer than a
bound, perception climbs a ladder, the Pi's own app way back first, one root
daemon restart second, a give-up row third, one row per rung, each refusal
scoped so the give-up is always written (275, armed live 2026-10-25 18:20Z on
Ryan's three env lines; the first live firing is owed to a real stall). The rungs
finish what they start: a rung that stops the body starts it again and waits for a
fresh frame, and the give-up row names the step it ended on (601, 606). The
bound is a PROTECTION FLOOR, not a prediction: it sits just above the longest
outage that healed on its own (205.7 s over 39 merged episodes, results 275's
6 part), because the record shows outage length says nothing about whether the
camera will come back by itself; the robot cannot tell a stall from a self-heal
in progress, and the price of never interrupting one is about 97 s more
blindness on a stall that never heals. A perception cold start that finds no
frames is not a camera stalling under watch and is outside the population.

One face, one key. Perception mints no new stranger while the people in frame are no
more than the people it has already identified: a second box overlapping a named face
is that person detected twice, and a face it cannot match while only he is in the room
is him, not a visitor. When the frame holds more people than names the stranger is
minted as before; the accepted cost is a real stranger who arrives alone within ten
minutes of his last sighting, who is not minted until the count shows somebody
unaccounted for (414). The inner life reads the same count, so a fresh key on a face
already identified starts no thought about an arrival (413). A stretch in which the
detector finds no face at all on fresh frames is one row with the frame's age beside
it, so "it did not see me" can be told from "the camera was stale" (241).

The room also holds what is playing. The music zone tells the brain of each change as
it happens, a track starting or a stop, each new track is one row, and a slower tick
asks the zone as well and rebuilds a link that has gone quiet; a link that is down or
was never authorised says which (510). That is where "music started" (6.3), the track
that feeds taste (5.3) and the transcript's label for sound picked up while music
played (7.1) come from.

<a id="s2-2"></a>
**2.2 The temporal stream.** The room row says what *is*; two slower readers
say what is *happening*. The scene-event detector captures a moment on
ego-compensated motion and asks the vision model to describe it; the **gist**
once a minute turns the frame into a closed vocabulary (activity, how
interruptible, how many people) that the mind can act on, confirmed across two
reads before it moves anything. How interruptible he looks counts once two gists in a row
agree (774 measured that agreement at 18 of 19), and it does one thing: a line the robot
starts while the camera has him busy is written knowing so, and may be a short check
that he is free; his yes brings the held question, anything else leaves it held. Talk in the room that is not addressed to the robot no longer costs it that reading: a gist cut short by a voice that turns out to be overheard is made again at once (897). Overheard talk is itself a ground (898; decision 381): how much speech not addressed to it there has been since he arrived, fading by half each minute (a console setting), weighs against a line it would start and is told to the line as a second reason he may be busy, so it may check first or stay silent; it is a weight that enough pressure outweighs, and talk from before he came into view counts for nothing. Inside a talk the same holds (904; decision 383): when the reply reads a line as not meant for it, it says nothing, the conversation goes back to overhearing and the line is kept as overheard, and a reply talked over before a word is heard, or a voice matched to nobody in view, adds to the doubt that closes a conversation. Beside that the robot has its own choice, which opens its answer on a line of its own, and when that choice is silence nothing is spoken and nothing is asked again (897). It
raises no price and is no rule the words follow (Ryan, 2026-12-03, decision 341: "this shouldn't be a hard rule or a explicit script it reads"; "I don't want the cost raised yet, I just want the hedging"). What the two readers were shown is kept, as an
instrument and not a sense: a scene event's frames before the downscale with the
description returned, and the gist's frame with its reading when nothing else was kept
for five minutes, a clip at most once a minute, on gx10-1 for two days (781). From those kept items he freezes one sample on the
console's Yardstick page and marks each reading (how many people, who, doing what, free
or occupied, the description right or wrong); every reader tried later is scored on that
one set (780, decision 348). That set is a measuring stick for a general reader and never the
reader's specification: no instruction is written from what a handful of his marked items share, and
no list of named situations or gestures is something to detect (decision 371; 861's three tries at
fitting the free-or-occupied answer to his marks each bent the reading of what he was doing, and
nothing of it landed). The gesture arms (802) are closed with it: a wave or a pointed finger belongs
in the description when it happens. The same page runs a guided gesture session: it prompts
him one gesture at a time, near then far, with lookalikes that are no gesture, and for
the session every frame is kept as it arrives, so the labels come from the script; a
landmark model and the vision readers are scored on it as a bench arm, and no live
gesture event is built from it (802, decision 358). The scene's description of a person never
becomes something the robot says to him. Not everything the scene reader writes is an
activity: "nothing happening", a sentence about the camera, the view or the robot
itself, and a description of a person are each refused by kind before they can be
confirmed as usual, called novel or raised, and one already written is withdrawn by a
row of its own, never deleted (396, 397, 408).
A striking scene event reaches the mind, not only the log: the strongest events of the
last three minutes are in the room the mind reads, and one with novelty and salience
both high, or one that matches something said in the last hour, is a candidate to
react to, spoken at once rather than waiting for an opening; a reaction just spoken
raises the bar for the next, the raise halving every minute, and no count of the day
refuses one (Ryan, 2026-11-06, decisions 148 to 150: "there should be a
treshhold where something causes the robot to immediately speak"; "If I pick up the
coffee a few minutes later that would be a good time for it to speak up on its own,"
so the reach back is an hour, not the open flag; 380, 382, 384). What is usual is
learned, not assumed: an activity seen twice within ten minutes is confirmed, named
novel the first time and returning after that, and only the novel one is worth a
word (381). What paces the scene is pressure, not a cap: an arming raises the bar
for the next for under a minute, each scene pass that ran adds a smaller raise that
halves over three hours, and an event novel enough clears both (384).
What is very new to its eyes is a want to speak (592; Ryan, 2026-11-22, decision 211:
"Something very novel could break the pressure to speak up about it."). Each scene
event is judged as a notice by meaning, not by wording: its description is compared
with every scene the robot has stored and every line it has said aloud, and its
novelty falls as its nearest neighbours come closer, what is seen weighing twice what
is done. The want is the novelty times the agenda's top value: a faint notice is no
item, and one that clears a remark's cost opens an occasion of its own, so the gate is
asked at once. While the microphone is muted a notice is measured and remembered and
writes no item; rest and the mute hold over it as over everything, and nothing counts
notices.
<a id="s2-3"></a>
**2.3 The social scene.** The brain keeps one live model of the room as a
state rather than a reading taken per turn: who is here and for how long,
whether anyone is attending to the robot, whether a conversation is over, and
the **openings**: moments at which the robot *could* act. A conversation is an
exchange with a person: it begins and ends on the person's turns on the robot's
own session, and nothing the robot says or thinks to itself (a greeting, a
remark, the inner life's own wake turn or the run it makes) begins one or ends
one; a reflection on a conversation with none of the person's turns in it is
declined, and the moment the scene decides a conversation ended is written down
with the four readings that decided it (220). An opening is a row
(an attentive episode held for seconds after seconds of not attending; the
first thing said to the room after a quiet stretch; an arrival; a task ending),
written with a hold so the hundred raw attention flips an hour never reach a
decision.

<a id="s2-4"></a>
**2.4 Expectation.** Rhythm folds presence, speech and music into weekday and
half-hour cells nightly so the robot has a sense of normal; a live comparator
raises "expected but not" when the day departs from it. Prediction, which
forecast the next quarter hour over a closed vocabulary, was retired on 2026-12-02
(739): over a week it scored no better than the usual day and nothing read it; its
rows are kept. The comparator feeds the agenda (6) and the inner life (4), never
speech directly; a pass the inner life makes on a deviation is told in words what it
expected and did not get (311). A
ripened deviation is also a candidate at the moment itself, for a wordless display of
emotion and nothing spoken (139).

<a id="s2-5"></a>
**2.5 Hearing.** Speech is transcribed on the speech box and reaches the
brain as a turn. Every utterance is heard twice: a streaming transcriber gives the
words as they come, which is what a barge-in rides on, and when the utterance ends a
stronger speech model re-reads that utterance's own audio and its text is the one the
turn carries, because the streaming one damages names. Neither listen is right alone on a
very short turn ("Hey Robot." against "A robot?"), so when the two differ in words the
reading that did not stand rides his turn's tail as one line beside his words (779), and
one sealed sentence says that what is said to it is machine-heard, that a word which does
not fit is read as the like-sounding word that does, without remark, and that it asks only
when nothing fits and the answer turns on it (775; decision 342). The second listen has a
deadline (400 ms by default since the clip grew, 746; one second with the model he chose: Ryan,
2026-10-25, decision 112, "I'd like to try granite as the second term live" and "lets
up that to a second of latency") and falls back to the streaming words on any failure.
Since 2026-12-07 the second listen is Cohere Transcribe 2.0 on the second box (decision
376; 883): on 313 of his kept turns it was right in 31 of the 35 disagreements with
Parakeet v2 that could be judged, at 131 ms typical and 211 ms at the 95th percentile
through the live route; Parakeet v2 stays served beside it as the way back.
It hears the utterance from 0.65 s before the voice detector opened (the console's
`hearing.pre_roll_s`; decision 346, 1.0 s under 746), or from one second before the
streaming pass's first word when that came earlier (746), and it may not invent a turn: when the
streaming pass heard no words and the voice detector never crossed its threshold,
nothing is sent and no turn is written (297, 303). The streaming words stand whole when
the clip began after their first word or the second listen holds under half of them, and
their leading words are kept when the second listen is the rest; the turn's row names
the rule that applied (746). On a brief utterance the streaming words stand whenever the
two differ in words (1.2 s of voiced speech or less; the console's
`hearing.first_stands_under_s`, 0 ends the rule; 782): on the night of 2026-12-04 he said
"the fridge" four times and the second listen's "The French" stood each time,
and across that night's turns the streaming listen was the right or nearer one on every
brief pair that differed, the second on none; on long turns the second is the better.
The streaming model runs with a right context of 6 frames (16 ms later at the final,
names right 33 of 51 against 26 on the bench; 778). The streaming words' head is not kept
when it only repeats the second listen's own opening (the streaming pass stuttering:
"I'd remove that I'd remove that robot."); the second stands (788). A turn of his is
never closed empty while a second listen is coming: when the streaming socket ends or
the commit fails after speech was heard, the turn is held for the second listen on the
audio already buffered and settles on it (`first_pass_lost`; 800: at 03:41Z on
2026-12-05 a turn was closed empty 40 ms before the second listen's words, the
gateway's own error frame having ended the session). The brief-turn
setting has run at 1.0 s since 2026-12-04 17:59:56Z: every pair where the streaming listen
was right is 0.96 s or under, and at 1.02 s "Did you remember?" stood over the
second listen's right "Did you remove it?". Every word that reaches him, by the
voice, the console or the turn's row, passes one owner (`mind/words.py: words_for_him`),
which drops a line-start `SAY:` wherever it stands: the old robot's wake grammar, which
this brain never had and its instructions no longer teach (788). The same owner drops a
history label at a reply's head (`head_labels()`: a timestamp or a role or turn tag, the
form the record of the conversation is shown to the model in), so a reply that echoes
its own history's framing is spoken, shown and stored without it (792; 1 of 458 replies
in three days opened with one). When he asks for
something to be removed, the removal is made or the reply is not spoken: `forget_fact`
takes back a fact he told it or a question of its own by its key (archived as retracted,
off every page at once, nothing deleted), and a reply that claims a removal no write tool
made is held and asked again once with the tools (790). It can take back a fact or a
page line; it cannot erase the record of the conversation, and says so. Whether a turn was addressed to the
robot is the conversation state of 3.2, not a model's judgement: the decision engine's
`addressed` question ran only as a shadow beside that state, its right and wrong
answers carried the same confidence, and it is switched off on his word (decision 129:
"turn off the decision engine for now"). Whose voice it is comes from the camera,
because nothing here recognises a voice: with exactly one attentive person in frame the
turn is bound to that face, and carries a name only if the face already has one; with
two people in frame nothing is bound, since a spoken turn brings no direction to tell
them apart. Overheard speech is
counted by kind and never answered unless the robot is addressed (Ryan's
word). His own unmute by the console is evidence that the next line is to the robot
(decision 356: "if I unmute it's probably _to_ talk to the robot"): it halves in 30 s
(`hearing.unmute_half_life_s`) and with each line since, gaze adds to it, music or a
second voice outweighs it, and alone it opens an unnamed first line up to its half-life
after the unmute; the turn's row names it when it carried the decision (801). Non-speech sound is OUT OF SCOPE (Ryan, 2026-10-31, decision 131: "Non-speech
hearing mark as out of scope"); it is not a later sense of this rewrite.
Overheard speech is never his turn: what holds the robot's own remarks and its inner
voice is an addressed turn of his, while the onset of any voice still defers an aside
until the ruling is in, so nothing talks over him; a ruling marks the one utterance it
was made on (387, 389). A barge-in is on his words, not only on the detector's onset:
a turn of his admitted while the robot is audible cuts the reply at the first trusted
partial or at commit, and the body speaks the second reply when the first ends, never
keeping it silently as text (Ryan, 2026-11-07: "the speech for the first audio response
is not clobbered and the second audio response does not get generated"; 388). A one-
or two-word turn whose words the robot itself just spoke is its own echo and cuts
nothing; "Stop" still does (389). A turn of his is never cut by what is not his: a turn
the robot starts itself (an arrival, a remark, a task, the inner life) waits behind his
and yields, and only his own barge-in or his own next words end a turn of his (530).
<a id="s2-6"></a>
**2.6 The body's senses.** Touch on the head is a mute pair and nothing
else (RYAN-DECISIONS 20); the direction of a voice may turn the head. The body
reports that direction on a scale of 0 to 180, with 90 straight ahead and the low end
to the robot's left: a voice from ahead turns nothing, and a voice from one side turns
the head toward that side (652b, 652c; the side was settled from Ryan standing to its
left on 2026-11-26, after the reading had been taken as centred on zero, which turned
the head away from a voice in front of it).

The rule with teeth: perception makes zero model calls on its hot path, and
only a face event or an addressed utterance wakes the mind.

---

## 3. The social mind: timing and shaping what the robot does

```
 L6  LEARNING (nightly)   people, rhythm, receptivity, motive gains -> parameters, agenda
 L5  EXPRESSION           one action vocabulary -> the body; delivered-or-not is recorded
 L4  DELIBERATION (LLM)   what to say, what a scene means; paced, ambient priority
 L3  THE MOMENT           answer bids; drive x welcome vs cost; openness; the gaze policy
 L2  MOTIVES & AGENDA     drives, curiosity, agenda, obligations, activities -> candidates
 L1  SOCIAL SCENE         who is here, what they do, attention, openings (2.3)
 L0  REFLEX               breathing, the relay's gaze, idle, orient, mood posture
```

<a id="s3-1"></a>
**3.1 Reflex and the gaze policy (L0).** The body breathes, blinks and holds a
posture on its own; the brain's gaze policy chooses *where the head is looking*
as a policy, not a target: explore the room with check-ins, follow a person,
glance, look away, orient to a sound. Rest scales and then silences every idle
policy; asleep, every policy stops and the head drifts to a centred sleep pose,
tracking resuming only on a wake (RYAN-DECISIONS 68). Every pose row names
the person the head was being told to look at, under which policy and when
(`who`, `policy`, `who_at`), and a row is written when the target changes as
well as when the head starts or stops, so where the head looked is a record and
not an inference, and arrival-to-first-look is one join (210 step 3). The person the head follows is named by the
roster key perception itself keyed the room by, so a face the robot is talking
with is followed whether or not it has a name yet, and an unknown face is held
to the same decay as a known one (224; Ryan 2026-10-18: "It should still track and look at a face that it is
in an active conversation with, following the same decaying logic as with a
known face"). Focus on a person decays
with interaction, so the robot does not stare (26.6): only the person's own turn
(or the robot's reply to it) resets the decay, never the robot's own activity;
and a look is worth its held duration, a glance barely registering and a look
held for seconds counting strongly, so attention is a ramp and not a tally of
flips (227, live 2026-10-19 06:11Z; Ryan 2026-10-18: "A brief glance should
barely register. Prolonged looking for 5-10 seconds might strongly increase
its rate"). When his turn arrives and a named person is in the room, it raises
the focus of that named person alone, and a handle that has left the room with
its focus run down is forgotten, so two handles for one face cannot pull the head
off him (242). The looks away that belong inside following are 3.2's (226).

An emotion never turns the head or the body (decisions 146, 147): yaw belongs to the
gaze alone, and an emotion shows in roll, pitch, height and the antennas; the specs
refuse a yaw pull at import (377, 379). In an open conversation the head stays on him:
a glance aside waits while it is his turn, comes at most once a minute, keeps his face
in the camera's frame, and always ends with a return to him; no activity or policy swap
moves the head between turns (378).
A lost face is not a departure: while the room still holds him present (the same ten
minutes 7.1 keeps his name), the head waits on his last bearing rather than drifting
home, and releases only when he is seen to leave, the room expires him, or the robot
sleeps; when his face re-keys to a new track the follow moves with it (Ryan, 2026-11-07,
decision 151; 386).

The head moves, then looks. The camera rides the head, so while it follows a person a
new look opens only on a frame taken after the head settled on the last one, each step
covers half of what is left, and an error inside two degrees sends nothing, which keeps
a still room from wobbling the head (469). A sound the head has already turned to stays
the same source until its bearing moves more than twenty degrees, fifteen seconds pass
in silence or a face appears, so an empty room does not flip the head between exploring
and orienting (469).

Speaking up, the robot turns to its listener first. Before any line it says with no
turn of his before it (an item from the agenda, a greeting at an arrival, the ask of a
stranger's name) the head turns to the person it is addressing, to where he is if he is
in view and otherwise to where he was last seen, and stays on him through the line. The
hold is a claim on the head, a pressure that halves every three minutes and ends when
the line's speech ends, when he answers or when he leaves; a reply to his own turn is
unchanged (Ryan, 2026-11-13, decision 182: "It should always attempt to look in the
direction the person it is addressing was last seen if speaking up"; 473, 474, 493).
<a id="s3-2"></a>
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
who asked for quiet, while the dismissal's pressure outweighs the want), *resting*. It is written on change
and persisted, so the robot's body says what its gate is doing.
A window of the robot's own opens only on speech or on him: words delivered to an
occupied room, a greeted arrival, or his addressing it; a glance, a refused act, an
undelivered decision and an empty room open nothing, and the hold on the head arms
once per window and releases once at its close (385, which found 26 of 33 windows in
an evening were opened by glances).
Whether a voice is addressed to the robot is a state, not a score. A
conversation opens on its name, or on a reply inside the reply window after the robot
finishes a sentence it started. The window is about a minute and a half (94 s): it is
set between his measured reply gaps and the gaps of his unrelated speech, with his
thirty seconds as its lower bound, it is counted from the end of the robot's speech as
the room heard it, and it does not run while the robot is still speaking (296, 260).
Open, it stays open through pauses and
glances away, and closes only when the person has been out of view for a full
30 seconds, when their attention has dropped after that window, on the mute,
or on a confirmed dismissal, which also wins over the name said in the same
breath. Closed, the robot overhears and answers nothing without its name, with one
exception: a question the robot has itself put to him leaves the floor open to his
answer until he answers, changes the subject or the conversation ends, never over a
mute or "be quiet" of his and never to another speaker's voice (520, decision 194).
When the room has just been seen, the camera is working and nobody is in view, none
of that admits a voice: it is answered only when it carries the robot's name, each
time, and no reply window opens behind it; a question waiting on him ends when he
leaves and goes back among the unasked ones, and nothing is said unprompted to an
empty room. The name must be a call: the name alone, the name opening the
utterance after greeting or attention words only, or the name closing it, set off by a
pause or with four or fewer words ahead of it. A name inside a sentence about the robot
is a mention and is refused like any other speech with nobody in view, and a near-name
the recogniser heard is corrected only where it would be a call (671; Ryan, decision
269: "1, only a direct call wakes it."). A camera that is dark is "cannot see" and changes nothing; a room record gone stale past 60 s is unknown, and then only its name admits a line (745; 643;
Ryan, 2026-11-26, decision 243: "there should have been logic that keeps is silent if
nobody is being tracked"). He counts as in view for a minute after the camera
last saw him, by the camera's own record and not by when he last spoke, so a glance
away or a restart of the brain does not empty the room: when and where he was last
seen are read back from the store at every start, and with nothing to read the buffer
counts from the start itself, so knowing nothing is never taken for an empty room
(652a, 652d). And the room counts
as empty only on evidence, because the camera sees only where the head points: nobody
seen for two minutes, and the camera having since looked at his last known direction
and found nobody there. Until both hold his voice is answered as before, and a turn
that arrives while he is out of the picture is answered at once while the gaze goes
back to where he was; seeing him there resets it (652; Ryan, 2026-11-26, decision 254:
"If the robot glances away for a few seconds, it does not reply. There should be a
longer buffer, and maybe a check for a last known person's direction to see if they're
still there before the stop listening behavior is triggered"). A
lost camera track is "cannot see", never "left" (228, 259, 260; Ryan's rulings
94, 103). The eyes say which mode the robot is in: while the conversation is closed
and it only overhears, they rest at a paler, very slightly dimmer shade, half-way from
the idle blue to white; while it is open or opening, actively listening, they rest at
the idle blue, and the expression cues play over whichever rest is current (Ryan,
2026-11-01, decision 140, correcting 356's per-utterance cue: "I want the eyes to
remain pale while it is in the mode that overhears speech"; 361, replacing 356). The
body learns the mode from the `conversation` field the brain stamps on every gaze
frame; a brain restart leaves it unknown, resting blue, until the next frame, and a
frame that stops arriving holds the mode it last named (361). The mode reaches the
body on its own frame whatever the gaze's age, a resting robot included, and moves
no head (363). A wordless bid, a glance or a sound,
opens no reply window: after it, speech is admitted by the name, an arrival or an
already open conversation and by nothing else; only a spoken remark waits for a
reply (a remark the robot raised unprompted records whom it spoke to, so his reply has
someone to be addressed to, and a spoken question keeps waiting until it is answered; 520),
and what he says after the robot has spoken to him is his turn by any route: the floor
is read from the robot's newest spoken line to him, whichever path spoke it (a reply, a
remark, a briefing offer, a task told, a greeting), a line that asked nothing holding
it for the reply window from its end (532, decision 196, on his report that "again it
overheard my answer after speaking up to me");
and an opening with no one attached admits nobody (Ryan, 2026-11-01, decision
138, "if no new person is detected ... and speech doesn't include Reachy or Ryan, it
shouldn't open the gate"; read: a glance's 30 s window admitted another person's words
and, an hour later, his own; 359). An
arrival is greeted once: when the arriving person has just
opened the conversation by voice, the arrival wake is consumed and not spoken, since
the greeting is no longer owed (Ryan, 2026-10-31, "the camera presence might be
firing twice"; read: the voice answer and the arrival greeting of one arrival, back
to back; 357).

<a id="s3-3"></a>
**3.3 Answering first.** The person's bids come before the robot's own: a turn
toward the robot is answered with a glance, then antennas if it holds; a
sentence to the room gets a glance after a quiet stretch and is then
habituated; an address goes to the turn system. Answering happens in every
openness but resting, and its outcomes are learned separately from the
robot's own initiations. An arrival is the first bid: a new person is answered
with a glance when the robot is awake and ends sleep by the event itself, before
any greeting; the greeting, if one comes, is a separate act, and at most one
wake per visit speaks (210). The
glance is gated on the person being minted, never on a timer, so a stranger is
looked at on the first frame rather than at the next check-in up to ninety
seconds away, and the robot never glances at the person it is looking away from
(210 step 5). **A hard dismissal
is a candidate phrase the engine is asked about, and a hedge counts as yes**:
the eight phrases are a CANDIDATE, the decision engine is asked whether the
sentence is telling the robot to be quiet, and every answer but an outright
`not_dismissal` withdraws that person's bids under a pressure that halves every
thirty minutes, so a plain want waits that long and a stronger one less, and that
halves every minute once he next speaks to it (RYAN-DECISIONS
98, his words: *"I'm worried these words / phrases will get caught out of
turn"* and *"let's make it not 15 minutes, let's make it 30 minutes"*; 106,
2026-10-24: *"I think A is fine. I don't want to have to name the robot for
C."*). A confirmed yes, a hedge, no answer, an unreachable service and none
configured all withdraw; only a confirmed no leaves the robot talking, and the
floor no longer gates this question (271; his two 2026-10-23 attempts sat under
it). The robot still answers the sentence that told it to be quiet (105, his
word: *"Yes."*). Each candidate writes a `social.dismissal` row with the
verdict, the probability, the phrase's index and the branch that acted, never
the sentence. An OPEN conversation also closes one reply window (3.2) after the robot
last finished speaking with no reply (`unanswered`; 104, his word: *"Yes."*;
the base is the body's own last-audio row, re-stamped when the speaker
finishes, not the turn's stamp: 260's second amendment, live 2026-10-25). "I'm busy" is on the candidate list ONLY -- the
global `told_silent_at` damper and task 158's sibling flag read the
unchanged seven, so the new phrase cannot reach the two readers the
confirmation does not cover (253).

The openings and their wordless answers (452, 455; no answer speaks, and the
greeting of an arrival stays with the wake path). The gate is asked at every
opening; at the two wordless ones it is offered the glance and emotion rungs
only, because answering overheard speech waits for the complete stack:

| opening | written when | answered with |
|---|---|---|
| `attentive_episode` | a look held 5 s after 10 s of not attending | a glance unless already following; the antennas if it holds |
| `ambient_gate` | a gateway gate row ending `:ambient` (the floor's drop: said to the room), when it clears the last such opening's pressure, which halves every five minutes: five quiet minutes for a voice alone, about two when a known person spoke | a glance unless already following; WORDLESS at the gate |
| `activity_change` | the gist's confirmed activity changes | a glance unless already following; `curious` 0.2 when the room is one named person |
| `arrival` | a `person.enter`, once per key per 300 s (perception's re-greet) | a glance toward the arrival unless already following |
| `pause_after_speech` | his turn ended 5 s ago with the robot silent, no onset and no run in flight, once per turn | nothing; WORDLESS at the gate |
| `quiet_settled` | a present person's focus band crosses into `silent` with no turn in flight, once until it leaves `silent` (an edge, not a clock) | nothing; a FULL occasion, so a goal, a topic or the mull can be spent, and an agenda item may be set to it |

A scene event that arms the inner life below the immediate band gets one glance
toward its source (`why: scene_arm`), priced by the pressure of the last act on that
person and by no count of the day; at or above the band the reaction is spoken (382). A glance
can be at a thing as well as a person: a scene object's label resolves through the
`[LOOK:]` tag's own route and its 2.5 s hold, and the head returns after it. A track
starting while he is present gets one `curious` 0.2 on the antennas (`why:
music_start`), once per track, outside the pressures on speech. At the two wordless
openings the gate has two candidates of its own, a glance toward whoever the opening
names and one small emotion taken from the mood, each worth just over its own rung's
cost, so they pass or fail on the gate's ordinary terms and are never held (467). The
room-talk opening is fed as well by speech the conversation state dropped as
overheard (461).

The robot follows the talk (750, 751, 755, 756). At each utterance a note is written of
where the talk is (`state.social.thread`): what it is on, at most two open items each
citing a turn, who is speaking and to whom, and a next move (rest, follow, tell, ask)
priced by how many of its replies in a row ended in a question and by quiet, never
barred by quiet alone. The move is `ask` only once he has spoken since the robot's
question and not answered it; while that question is the talk's last line the move is
`rest` (786: before it the note said `ask` on such a line in 21 of 24 runs, 3 of 24
after; the note's run-to-run agreement, about 9.5 of 12 on its three fields, is the
model's own and was not moved). The reply reads the note as one short slot, frozen at his onset.
While he is still speaking, a slim second-model pass on a stable partial starts his
turn's lookups, adopted at his commit when their words survived and dropped otherwise,
and may name one small wordless movement, performed at once through the one decider and
the one funnel. A lookup the robot said it owed starts at once and is offered as a
finding; at the talk's end his owed item is a candidate follow-up and the robot's own a
goal. A turn of his that asks for the line again, or says he did not hear, is never an
answer (764); a bare "What?" is no reading of the line, "I don't know" is no denial, and
asking again is anchored to what the robot said (767). A fragment of his speech is
clarified in the exchange it was heard in, or never (decision 359): a turn that was cut
off or ends mid-clause (read from how the turn ended: closed from a partial, a barge, a
dropped socket, a cut, a kept head, or words like "How about") mints nothing that
outlives the exchange, at every site that mints (the inner life's details, wonders and
ideas, a curiosity, a loom, a preoccupation, a follow-up, the note's open items at the
talk's end, the agenda, a goal), each refusal a `fragment.refused` row (a doubt about what it
heard, whether he said a word or what a garbled stretch was, is refused the same way,
reason `hearing_doubt`: it is a repair of the live exchange and never a thing to raise
later; 825, decision 360); an ask that was put to him and answered closes
its item whichever of the item's lines carried it and whichever row the answer was
booked to (`ask_answered`; 827; a reply that asks again or declines, a "what?", is no
answer: 828), and a line the check withheld is named on its retry's
row, the retry withdrawn if any of the first was heard; the reply may
still ask what he meant then and there. A volunteered line whose grounds have dates may
not carry a past day word they do not make true, "this afternoon" included (803: on
2026-12-05 it asked about "the game thing from this afternoon", minted thirteen days
earlier on "How about" and a calendar entry).

<a id="s3-4"></a>
**3.4 Motives and the agenda (L2).** A spoken act of the robot's own waits ten
seconds after its speech ends for his reply, a glance four (Ryan, 2026-10-30,
decision 127: "four seconds for a reply is too short, make it 10 seconds"; 329).
Wants are candidates with a value in one
cost unit: connection (from the needs), curiosity (a new object, a changed
activity, an open question), an **agenda item** to raise, care (a long absence,
a missed routine), an own activity to continue, rest. A candidate states its
target, value, the lowest rung that serves it, a shelf life and an optional
must-by. Wants below threshold accumulate as pressure rather than vanish; a
candidate that lost only to availability is held and retried at the next
opening. **The agenda is the one list** of things the robot means to bring up,
and the only path from wanting to speech: the nightly faculties, intentions,
rituals, the inner life, **expectation** (2.4's ripened deviations, the
sixth writer), own activities and deliberation all write to it,
and the moment is the one thing that spends it. As it stands today the list is
gathered every ten minutes from rituals, intentions, the nightly becoming, worked
topics (which carry the realisations, reveries and ideas, 369), expectation, goals
(the focus goal and each finding not yet told), the questions whose route is to ask
him (6.2) and the night's note (7.3); and five things are offered at once, outside that
round: a reaction to what he just did (2.2), a notice (2.2), the deliberation below, a
bid for a conversation chosen when restless (4.4) and a connection the subconscious
made (4). An item is worth what its kind of want is worth: a promise of the robot's
own (an intention) and a notice at most 12, a ritual, a question for him, a reaction
and the night's note 9, a goal 6, a worked topic 5 to 7, its own reflections 4, and
anything with a must-by 30 whatever wrote it, so no faculty can price its own promise.
A want that lost only to cost banks pressure while it waits, a little each second,
halving every five minutes, and a held want leaves only when its shelf life runs out
or the next full opening takes it; no count bounds what is held (590). Every act carries what caused it, the
thing that drew it or the drive by name, and the turn that follows a wordless act is
told so, including that there was nothing to say; a curiosity just acted on counts for
less for a day, and a run of empty bids to one person makes the next cost more (Ryan,
2026-11-05, decision 141: "when a bid comes the robot should know that it had nothing
to tell me but maybe the pressure that caused the bid"; 367). A topic is worked on
before it is brought up: a curiosity is the topic, a realisation, a reverie or an idea
about it joins it, nothing is raised from a single pass, and a topic may be raised only
after two pieces of work, valued by how much it has been worked; thinking the same
thing again is not work, and an idle mind works the topics still under that bar (Ryan,
2026-11-05, decisions 142 and 143: "these topics should flow through the curiosity or
other systems, where the robot can refine and reflect on a topic"; 369). The deliberation is asked directly:
for a known person who is present or arriving, with no conversation open and nothing
due for them, the mind asks itself what, if anything, it wants to say to them, and
writes nothing or one item; it only writes (364). A raise leaves a pressure on the
item and on its topic that halves every twelve hours; not taken up, the topic,
however it is next worded and whichever faculty words it, carries a weight that
doubles at each such raise (2, 4, 8, 16, 32), and a topic he took up carries the
heaviest, so it rests longest unless new work re-opens it; a want strong enough
clears any of these at any time, and no day boundary resets one (368). A finding
from a goal's own step (6.1) is an item kept until it is told: it suits any opening,
no shelf life expires it, its want halves every seven
days, and once told it is not offered again. The agenda has no limit of its own (589):
an item leaves only by ageing out or by being met, and the moment is offered every
due item, highest want first. The list is collected by one job (`mind_agenda`, under a 60 s
wall cap) that asks each faculty for its items; within one collect the pages, the facts
and the open questions are each read once and shared (807, 808), a question's twin among
the answered ones is found through a word index with the pairwise test's exact result
(810), a new line is checked against every open item's line for a repeat in other words
by one matrix product over line vectors held warm (`line_repeat.AgendaLines`, cosine 0.87;
854: until then the check had embedded every open line on each call and never finished
inside its deadline, so it had judged nothing since 11-30), a row the grounds of an item stand on is read once per collect and read again
only if the collect wrote it (812: 49,019 rows read by two faculties, then 1,645), and the
job's end row carries each faculty's seconds and rows (`stages`). A collect took 25 to
29 s on the live store before and about 7 s after. What it may bring up from talk is
read over the whole thirty days of the live session's turns, with no row limit (816: a
limit of 6,000 rows had begun to cut the window short); each turn's words are kept by
turn id in the warm state and made once. An item written before topics
existed is never raised: it is kept, marked superseded, and its text joins its topic (373).
A bid with nothing to say that he does not take up makes the next such bid wait, seven
minutes, then fifteen, thirty, an hour; his answer, his word to it, or an arrival clears
the count, and a bid that carries something to say is never held (374).
That run and the recent want-less acts it counts are state, not memory: a restart
changes nothing the room would notice, and in its first minute the robot delivers no
want-less act of any kind while it re-reads the room (387, 389).
<a id="s3-5"></a>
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
conversation, meets night through the gain clamp and sleep, prices a repeat by
the pressure each act of the episode leaves, and draws welcome once per episode;
2026-10-16, gx10-2's census. Since then it also applies the recency of his own turn,
fading to nothing over two minutes (202, decision 85), and the mute: while he has the
robot muted, and for thirty minutes after an unmute, a weight sits against the drive,
because an unmute is not an invitation (453).) The ladder
is ordered by motion on this body: a glance, a perk of the antennas, a short
non-lexical sound, a small display of emotion, one short remark, a question.
Escalation climbs one rung per attentive episode on a positive response and
drops the candidate on a negative one; the lowest rungs are never blamed for
a rebuff. Night is energy, not a gate: it lowers the gain and brings sleep
sooner (26.2). There is no daily cap on acting (26.5), and no count or timer
refuses an act: having just done a thing raises the floor for doing it again, the
raise halves with time, faster once he takes the line up, and a strong enough want
clears it. Each unprompted line adds 6.0 to the floor of the spoken rungs, halving
every thirty minutes and every five from his take-up; each act of an episode leaves
the same on that episode's later spoken rungs; a wordless act costs its own rung 5.0
more, fading over a minute. Every line of the robot's on a subject adds 12.0 to
anything else on that subject, halving every four hours while he ignores it and
every thirty minutes from his take-up, and nothing at all when he raised the
subject himself; one matcher (`mind.subject`) decides what is the same subject here
and for an interest's lookup (559); curiosity's re-arm, the fact leg's ranking and On my
mind's dedup still use their own older measures, which can disagree with it on a pair (558). At
an opening every candidate is priced together and the one with the most want left
after its pressures is performed first. Asleep, the robot
initiates nothing and makes no bid for attention; only a new person, its
name, speech or noise end sleep (67). The doors close before sleep itself: from the
depth at which the eyes blink heavily the robot makes no bid at any rung, answers no
opening and runs no scene pass, deliberation or activity, until a real wake (459,
decision 176; 5.4). A small exploration probability keeps
trying a person the robot has stopped bidding to, so it can learn the answer
changed. A want raised in words that he does not answer COOLS, by topic (the
referent tokens of its question, since an item's subject may be an opaque
store key, 309): its value is scaled down and its pressure dropped, the
cooling decaying back over about a day so the want may return if the robot
still holds it; his reply within the response window clears it; a near-
duplicate curiosity is refused at the arm, and the raised mark outlives the
item's daily expiry (Ryan, 2026-10-29: "if I don't respond to it I probably
don't care about that topic very much"; brief 310).

<a id="s3-6"></a>
**3.6 Deliberation (L4) and expression (L5).** Only when a rung needs words
does a language model enter: an abortable job asks for one sentence or
a question, and may decline. It is paced by pressure and not by a cap: each admitted
call leaves a weight on the next of its kind that halves every ten minutes, five from
his take-up of the line (484). A remark is bounded: the job may answer with a sentence
or two, with silence, or by choosing something smaller than a sentence (a glance, the
antennas, a show of feeling); every word is held until the reply has ended and is
released only if it is within 400 characters, and a longer one is refused and the
quieter thing done instead, so a deliberation is never read aloud (219). Scene
interpretation is a separate small call on the second-tier model: every five minutes
it reads the scene and returns one of a closed set of readings (settled in, about to
leave, focused, looking for something, resting, with someone else, unclear), and it is
recorded only; no decision reads it yet. Every act is composed from one vocabulary (gaze, emotion,
sound, speech) and recorded with whether it was delivered; outcomes are scored
only on delivered acts. No emotion frame while speaking; none while resting.
The words job is handed the want it speaks for, the item's subject and where
it came from, so the sentence is that want in the robot's words; a remark asked
for without its want is the room's clock read aloud (213, 2026-10-17, on Ryan's
observation that every remark had become a time-on-task line). The want a bid
was made for, at any rung, reaches the next conversation turn as one line of the
self block, so "what do you want?" after a glance can be answered with the thing
the robot meant to say; the line sits with the Self block after the history, in the
uncached tail, so remembering a want costs the prefix cache nothing (Ryan, 2026-10-31:
the robot had "no context as to why it made a bid or what it wants to talk about"; 355).
His conversation's prompt is kept the most recently used thing the engine holds, which
is the only protection the engine offers (it drops what was used least recently and
has no way to pin an entry): it is sent again at least once a minute whether or not
the inner voice is running, again when a burst of inner passes ends, and again when
the decider chooses to bid, and a bid, spoken or wordless, goes out when that has
finished, so his answer to a bid starts as fast as any turn; the inner voice's requests
yield to it, and each step of an inner pass adds to its prompt and rewrites none of
it (665; Ryan, decision 264: "it almost always takes a full 10+ seconds to reply, as
if the prompt is fully uncached").

How lively the talk is has a level of its own, for the person it is talking with, made
only from his turns: a turn with content raises it, more when it comes quickly or when he
starts it unprompted; an acknowledgement or a command leaves it; a miss cuts
it and a second returns it to nothing; "not now", a barge-in, a mute or rest end it; each
line the robot volunteers spends some; it halves in three minutes by itself. In a lively
exchange the reluctance to speak soon after his turn falls with the level, so that when
he says nothing for a moment after its reply the robot may turn the talk to something
of its own, once for each turn of his, saying that it is changing the subject; a
correction or an addition spoken for that reply takes the place of a turn of topic
(632; Ryan, decision 233 and decision 282: "barely speaking up on it's own and basically
never continuing a conversation on its own"). After a reply one quick check may add one
thing: a correction, said at once with its words made ready while the reply still plays;
an addition, said after the reply through the decider; a question is worked out and
recorded, not said (660; decision 281). A remark it decides to make must be heard and
fit to be heard: an attempt in which nothing was said charges nothing and keeps what it
wanted to say; the words must speak to him as "you", not narrate its own deliberation,
and be about the thing it was handed, with one more try before the line is dropped
unsaid; a ritual's greeting is exempt from the last of those (690: 39 of 104 remarks
decided in fourteen days were never heard, and ten of the 65 that were heard were a
bare greeting in place of the topic). A reply is never said twice around a tool call:
what the model repeats after the call is held back until it says something new (the
guard of 360, which had let a one-word opening through).

In a lively exchange the reply itself may go on: the two standing rules that end a reply
after a sentence and keep what is on its mind as background each carry their own
exception, that when the mood line says the talk is lively the reply may add one
sentence that moves it forward and may go on to something it holds that touches what
he just said; the mood line states only the fact (633, with 689's riders; on twenty
bench exchanges replies that went on rose from 11 and 10 to 14 and 15). The console's
conversation log shows, between the turns, the level after each turn of his with why it
moved, what the after-reply check thought of adding and what became of it, and what an
unprompted line was and rested on (691; Ryan, decision 283).

Four faults in what is heard were closed on 2026-11-29. An addition after a reply is
offered on the exchange's own state (`exchange_closed`), so it is no longer refused as a
closed conversation; one whose gist is his own turn restated is dropped (`restates_him`);
and an unprompted line's outcome follows the speech outcome alone: cut by him it is
`barged` with what was heard, played to its end it is `spoken` whatever onsets came, and
with neither by its expected end plus 3 s it is an error charged as unheard. The audio
follow runs off the moment loop, which keeps ticking while a remark plays (693). A trimmed
first chunk waits for the next piece before it is sent, the cushion uses the measured wait
between pieces, and the late lookup judgement is re-issued at clause 0's last chunk; on
his first eleven replies in-clause dries fell from 0.92 a reply to none (694). A reply
that opens by reading his own line back is held and dropped at the stream's boundary
(`ReadBackGuard`, 692). A head whose subject is the listener ("Ryan's just testing
whether I'm listening, so I'll keep it short") is held for twelve words like an
obligation head and dropped when it goes on to plan the reply; a vocative is exempt and a
directive read back is left to 398's guard. Three of 148 replies since 670 were such
leaks, and 184 other spoken texts pass byte-identical (73e63688). The filter recognises
reasoning by its wording and is not complete; 701 measures an opening written by the
brain itself.

Seven changes to how readily and how truly it speaks followed on 2026-11-29 and 30.
The damper after an unmute starts at 10 and halves every 120 s, and is 0 from his first
live-session turn after the unmute (695, 695b; the his-turn damper counts live-session
turns only). A remark costs 5; an obligation keeps its own cost of 8, so its timing is
unchanged; on 96 recorded occasions remarks afforded go from 33 to 54 (696). The agenda
shows one entry per record, names an idea by its subject, asks a page's question by its
display name and names a finding in ten words or fewer written by the reading pass (697
A; an idea's shape follows its own earlier lines, which 697 B addresses). The gate's
gain is 0.25 times the mood, need and taste terms at half their designed swing, capped
at 1.0 in quiet hours; it reaches only a want aimed at a person and moved 1 or 2 of 54
decisions (698). The subconscious is told that an answer is never ignoring and that a
reading of his attitude needs his words to hold it, is not shown one utterance twice,
and its Just-noticed line carries its source so a seen claim is held as seen (703 A;
order marks were tried and dropped). The connection need had read rows nothing wrote
since 2026-09-11 and was 0.0 throughout; the brain now writes a presence sample a
minute, only his words discharge the need, and a stale input is marked on /health and
the Feel page (705). 708 replayed a week of gate occasions with each input blanked:
welcome, banked pressure, the his-turn damper and mute decide; mood, need, taste,
cooling and the rhythm's expectations flipped nothing.

The rhythm's baseline had been folded from three days of rows that were not presence
samples and said he was never present; it is kept under a dated key and the live one
was refolded from 28 days of presence rebuilt from enter and leave rows (1.44 percent
disagreement with the gate's own room read), and an hour needs two folded days of its
class before it can raise a deviation (706). An offer after a reply now always leaves a
row; the door that refuses it is named by who shut it (`his_turn` or the robot's own
`speaking`); a follow-up waits for its own reply's audio; and an addition's bar rises
by 2.7 for each second the reply ran past 11.6 s, a correction exempt (693b). Under a
mute a correction of the reply just spoken skips the mute and post-unmute dampers and
nothing else does (693c; decision 295). Both are landed and unproven until a first
heard instance: of the eight offers before them four were priced out by the mute and
in four he spoke first, which is the design working (decision 216).

A press that is dropped for falling under the pressure floor no longer moves the
want's stamp, so time is credited from the last credited instant and a want asked
every second banks what one asked once a minute banks (699; a start-up tax, small in
effect). The two sealed lines now say the reply stops after answering and, when the
mood line says the talk is lively, goes on by exactly one sentence that moves it
forward; the tool section asks for one or two sentences after a tool comes back; an
admitted words call weighs against the next lull remark from its admission (709,
wording B from a bench of 60 turns). Placing the short-answer instruction in the tool
result's frame changed nothing (709b): the second leg retells what the tool returned,
and the lever left is the shape of the result. A second-listen transcript with any
letter outside the Latin script is refused and the first listen stands, as on a missed
deadline (710): the second listen's model was then multilingual (English-only v2 since 710b) and had answered in Cyrillic
eleven times in fourteen days, mostly on a name said to the robot.

A subconscious feeling's cause is keyed on what the thought is about (who and the
act), so momentum builds on one thing seen again and not across every thought of a
tag, and a thought filed as a duplicate refreshes its episode and pushes nothing (703
B): replayed over four days the subconscious's share of fast valence falls from 52.6
to 42.4 percent with each day's shape kept. The thinking filter was widened after 701
showed 23 of 300 raw replies opening as planning or narration: a head that narrates
him in the third person is dropped, what follows a dropped head is suspect until a
sentence addresses him, and a head naming the robot's own machinery is dropped unless
his turn asked about its workings. The voice's static cache is 1,024 and not 4,096
(704, option 1): the same audio byte for byte at 42 ms a step against 51.

Three more filter rules landed together: a reply's leading tag is held with its head
and goes or stays with it; every head rule decides on the prefix that has arrived at
its decision point, so the voiced text is the same however the stream splits (a
property test over 1,537 recorded texts and 27 rules; a tool identifier at the head is
caught, one deep in an answer to his question about its tools is spoken); and a lone
close tag discards what it closed that was not yet said. Taste has a live source (707):
a want from a record reads that record's history (passes, steps, reinforcements, days,
whether he took it up; a new record is neutral, spend only raises it, and only an
unanswered raise lowers it), and a want with no record reads the nearest of its
opinions by meaning at cos 0.78 or more, embedded when the want is made. The reflective
faculties keep their realisation as a thought, written in the first person, and say
what it is about: him, the world, itself, or its machinery (its trackers, frames, logs
and sensors, and its own hearing, seeing and remembering and their errors). One about
its machinery is kept as the pass's row and goes no further (740; decision 331: its
workings stay private). Separately they write one line to him of at most fourteen
words, or none; the line may be in the first person, never speaks of him as "the
user" or in the third person (a he, him or his that follows another name in the line, or
in the grounds of what it tells, is that other's and is let through: 873), never recounts an
exchange and never asks about an error of its own; only that line names an agenda item (697 B; on replay answerable names rose from 23 to 59 percent and the system's
words fell from 37 to 2).

A line that was heard is not called unheard: the gateway marks a clause as being
produced from its request to its end, and neither of l4's timers runs while one is
(seven lines spoken since 693 had settled as errors and kept their wants). The second
listen is `parakeet-tdt-0.6b-v2`, English only, converted on gx10-2 with the server's
own converter and live since 2026-11-30 19:37Z on Ryan's word, with the gateway reading
the served model's id from the server; 710's script guard stays. A new line to him that
means what an open item's line means reinforces that item (cosine 0.87 or more), a
WONDER carries its own line to him or none, a connect's item is named by the want it
meets, and the loom sees the robot's reply beside his turn (697c).

It never recounts an exchange that did not happen (715): a connect meets a want only by
the id the pass itself named, above a similarity floor; a want lends its name only as a
line to him and never as a recount; an IDEA becomes a curiosity only through the
line-to-him gate; an unprompted line that claims he said or did something, or that it
asked him something, is searched against his live-session turns off the loop and, with
no support, asked for once without the claim and otherwise dropped; when he asks when
something was said or to be shown the line, the frame carries a search of the log and
not-found is said as not found, with no time or occasion supplied; a told fact is filed
only when the robot's own heard line asked it; and recall searches his words on the
live session from any session, where the inner voice had searched only its own. A
curiosity carries its kind, a passing moment is discounted and let go at a day, a
question only its eyes reported is asked as a check, and his answers and brush-offs
move a kind's standing (711). A record's value and taste follow its recent yield,
measured against what the record already holds (712). A belief is a situation and an
outcome, held from a first confirmation and weakened only by a tested miss (713). The
voice decodes a clause's start over the reference's last 50 frames (704b step 1) from a
prompt re-ordered to end mid-phrase (714).

A thing it has raised is not raised again (716): each spoken line's said-lately weight
falls on every open item near it in meaning as well as in words; his challenge, denial
or "you already said that" is a refusal, and a confession of its own error that he has
heard is told once; neither is a take-up, an answer or a win; a refusal cools the
item's neighbours; and the agenda's sweep keeps cooling for every kind of item, where it
had dropped it ten minutes after it was set for all but topics. The reply's sampling is
a console setting (Settings, Voice), read at a run's first request; since 2026-12-01 the
reply runs at temperature 0.7 on his word, having sent none and run at 1.0 before. The
soul is a living document (686): observations about itself stand on lived rows on
distinct days in a self-ledger, a standing one may change the soul by one checked
sentence at the 04:00 re-seal, his first three changes and every change to a seeded
sentence wait for his approval, and fading alone never removes a seed. From its landing
until 2026-12-04 no observation could stand: the lived rows an observation cited were never
found (it cites his turn, whose reply is its own act; a taste cited a ledger id that was a
turn id), so every one stood on 0 days. 789 resolves them, keeps the raw citation on the
row, shows offered, resolved and unresolved on the Soul page, and repaired the 55 written
rows whose citations could be found; an observation that cites nothing it did cannot
stand, by design (126 of 167 from the inner life).

A passing gesture is not a thing to remark on (720, 723). The camera's lines that ride
a reply (Scene, Doing, Happening, the Just-noticed line) leave out a passing moment of
his body or posture; a scene event rides only if confirmed or scored 0.6 or more, ranked
by that score and never by novelty (of 1,622 events in three days, 130 ride); a
Just-noticed line is at most 600 s old; every camera line sits under one caution (its
own account, never fact, never his purpose); and his correction of a sighting closes
those scene events for the frames that follow. A curiosity about a moment of his body
starts at half worth, halves every ten minutes and is let go at an hour; a finding about
his body that only the camera saw is left out of a topic's words after the hour and
stays on the record; a lull's topic turn is asked for without example openers and writes
its own decision row.

A question he has answered is closed (725). Every line the robot speaks is booked for
what it asked: the row the line was given by id when a question is on it by meaning,
else the nearest open question, else a new question row minted from the spoken words (a
reply's question only when it asks about him and offers nothing). After his turn one
judgement is shown the booked rows first, as they were asked aloud (a loom or reverie
row too), and the six open questions nearest his words in meaning; a raise closes only
what its line asked, a line that was never spoken books and closes nothing, the robot's
own words are never his answer, and a request to be told is answered by nothing but the
telling. The open backlog is put to the same judgement once, yielding to the voice, and
is applied only after its dry run has been read.

A question he was not just asked aloud closes only on a statement (725c). For an open
question picked because his words were near it in meaning, and for a loom or reverie
row that was not voiced, a turn of his that is a question, a request or a command
answers nothing; the judgement must write the answer as one statement drawn from his
words, and code refuses it unless every content word is his or the question's own and
the statement adds something of his that the question did not hold; what his words
answered in the question that was voiced is not spent again on a neighbour. Each
refusal is on the ledger with its reason. A doubt leaves the question open. The
statement must also be on its question (725d): it shares a content word with that
question and is not made only of words the question already quotes, so one remark of his
closes no unrelated neighbour and a bare yes or no closes only the question that was
asked aloud; a command is a sentence that opens on a bare verb.

Where two things sit never makes them one thing (702e; decision 330). Box overlap
joins no names: the flip path and the nightly's pending pairs are gone. Two names
become one only by their words: text features at 0.95 or more, or, between 0.80 and
0.95, Tier B's answer on the two names alone, cached per pair, to "is every A a kind of
B?" asked both ways (702f): both yes is one name and joins; exactly one yes is a
relation (specific < general) and never an alias, so a remote control stays a remote
control and a soda can and a trash can stay two names; a part and its whole, a thing
and what holds or plays it, siblings and things that go together are different. An
alias group is one name's spellings: a join is refused, as a row naming the pair that
blocked it, unless every pair of the group is near-text, mutual or fixed, and the fixed
aliases are never re-pointed. A join is a row with its rule and evidence and can be
undone. A name related by kind to one already held is not new to the room. The look and
the detector disagreeing at a place is about that one thing and makes no alias: each
naming by the look and, a hundred times lighter, each detector sighting adds a decaying
weight to that name on the thing; the label is the heaviest name and moves only when
another passes it by one naming; of two related names on one thing the more specific is
kept, and the other names stay as also-called (702f). Two boxes are one thing named twice only at a
same-frame overlap of 0.9 or more, and a box is never matched to another name's thing
while that thing's own name is in the frame. The Objects page shows the room now first
(702d).

A thing the camera saw is asked about only when it matters to something (726). A row
whose every ground is the camera's (726b: read from the item's own grounds, for every
origin: a notice, a reaction, a connect, a loom row, a topic, a page question) is a
candidate for words by two doors only: it joins a held line that is not itself the
camera's and shares a subject word with it, or it is unusual (a label new to the room,
a notice at full novelty, a strong reaction to what just happened; a seen activity by
one over its sightings). His words or a sourced finding clear an item only when they
bear on its own point (726c). What does not reach words keeps its look and its
antennas and stays inner life. A reply of his that denies a
question's premise closes it, counts as a brush-off for its kind, retires the page's gap
line and corrects the sighting.

A reply does not ask again what he has answered (727). A line that was not heard is
not in the history as said: silent and cancelled drafts are left out, and a speak-first
line's control cue is stripped before it is recorded. When a reply opens with a
question, that question is compared by meaning with the questions of this session he
answered or whose premise he denied; on a match the run is dropped before any audio and
requested once more, told when it asked and what he said. The mood's cause names a
subject and never a question's wording.

The standing instructions say what is true (718). The identity files no longer tell
it of files, commands, tools, tags and wake-ups that do not exist, nor deny tools that
do; how a turn goes is one paragraph (answer what he said in one plain sentence, one
more when the talk is lively, each thing once); a barged reply is sealed in the history
only up to what the body played. `rest` is refused in code on an arrival and nowhere
else: on his own turn his words decide. A remembered fact is what he said, in his
meaning.

It tells what it has (728; the first landing of the redesign of what it brings up,
`docs/research/what-it-brings-up-design-2026-12-01.md`). Every unprompted line but an
afterthought is written on one frame in the first person, with him in the third, so a
sentence the model echoes is still true: that it has something of its own to tell him,
the point, where it comes from with each ground worded by its standing (he told it, it
read it, it worked it out as a guess not confirmed, it overheard it, the camera's
account of how it looked, its own earlier words which are not his), and what recall
holds on it. A finding, a topic with a sourced detail, a notice and a reflection are
told and do not end on a question; a row that is a question says what it knows, then
asks. A topic with a sourced detail leads with the detail. The line's recall is asked
with the note. Nothing is closed by this: only his answer closes a question.
A question row has its own frame (728b): it has a question to ask him, the answer is
his to give, and it never answers for him or speaks as "we" about what he does. A
connection whose event was only overheard makes no line.

What it has reaches the agenda (730; the redesign's second landing). Three producers
write to the one list and each item is worded by the telling frame. FOUND
(`mind/src/mind/found.py`): a question the inner life resolved by search, and a
sourced detail written by the pass that follows a conversation, is offered as a
telling of what it found, at once, grounded in the URL and the turn of his that
raised it, fresh for hours, told once. FOLLOW-UPS (`mind/src/mind/followups.py`): his
plans with a day, his ended calendar events, and at most three things a night that
one Tier A call over his own turns of the day finds worth coming back to, each cite
checked in code to be a turn of his; the day a follow-up falls on is worked out in
code; the line asks how it went, in his words, and is refused when it names a wrong
day, brings a premise its grounds do not hold, recounts what was not said, or is
empty; one that concerns health, a person or work pays an added weight while anyone
else is present and none when its subject is the talk in hand. FEED
(`mind/src/mind/feed.py`): each fetch writes one `feed_item` row per new title with
its link, the summariser's stories stand one at a time in its own order, and a story
is told as news, with nothing about him attached and no judge of relevance; the line
may say only that it read it, and its names, numbers and times must be the story's.
A story the morning briefing already gave him, or one near a story already told
(title embedding at 0.78), weighs little. Nothing is vetoed and no old writer is
removed.

A fourth producer writes what it has been into (752, `mind/src/mind/interests.py`): a
top interest or a strong taste of its own with evidence in the last seven days yields
one item, in code alone, grounded in that evidence and told once per piece of it; one
with no evidence this week yields nothing. Its price is the console setting
`price.base.interest` (8).

It looks before it asks (742, `telling.look`). For every item whose form is a question
the collect reads his turns on the subject, the facts in force, the subject's page, its
own findings and the day notes, and what it finds rides on the item as what it knows,
each line with its standing. With a line of his the item becomes a telling and a
question (`tell_ask`: it says what he said, then asks a short question); with only a
found line it is told; and its novelty falls by how much of the question those lines
already hold. A question he has answered is not raised again through a worked topic: a
row whose question shares three quarters of its content words with an answered one is
held back (764, `topics.answered_twin`). The overlap does not count the subject's own
name, so an unanswered question about a person he has spoken of keeps its price (773).

What it asks stands on something, and its answer to him stands on its own last line
(733, 733b). A resolver's "nothing settles it" is never a finding or a note; a quoted
phrase is traced to the turn that held it and worded as overheard when it was; an ask
with nothing of his and no source behind it is not raised. When he answers a line the
robot volunteered, the reply is built with that line in front of it: the newest line
is held in the history though its audio has not ended, the build made ahead of his
words carries it, and a notes page offered on his turn must match the line too. The
block that holds its last line says when it was said, in bands (just now, a few
minutes ago, about two hours ago), and his asking to hear it again keeps it. A
recalled fact carries its day, and a relative time inside an older fact is read as
that day.

A guess is said as a guess (741; Ryan: "I wonder if we can have the logic hedge at
assumptions or explicitely label things as a hypothesis but not confirmed"). What the
robot only saw, overheard or supposed about him is worded as its own impression ("it
looked like you were working on the mics") or asked openly, never stated as what he
did; a line worded as its own seeing needs a seen ground that holds the act. An item
whose only grounds are overheard is asked of him as overheard (758, his word of 12-02,
reversing 741's rule that it was never raised): the line says it overheard it, when, and
that it was not said to the robot nor part of a talk; it is priced as a thought is
(consequence 0.6), and a line that puts overheard words to him as "you said", or that
does not say it overheard, is refused once and asked again. A phrase it could not place
stays unasked (733), and an overheard ground beside a camera ground does not make the
item more than the camera's (766). A habit of his ("you've been playing ... almost every
night") is a claim about him however the sentence is built, and "I overheard" does not
soften it (764). The refusals do not catch a true line: a contraction or an inflection of
a ground's word, a fact he told recalled as a fact, a day word about now, and a true line
of news all hold (767). A thought whose cites are all the camera's rows is the camera's for 726's
doors. The inner life's faults found by the week's audit (737) are closed in 738:
replay reads the newest turns from where it stopped; a line counts as taken up only on
his first reply inside its window, never on a denial, silence or a bare wake word, and
a denial counts against the line's kind; a mull held or cancelled by his voice and a
subconscious pause are rows, and a mull's question cites what it rests on. Beliefs
tally from rows that exist (arrivals, leavings, the desk activity, drinking in the
camera's account, his words, music), and two opposite beliefs on one condition are
never both held (739).

What a thing is worth saying is a set of settings (740; the redesign's third landing).
The notice's scale (12 times novelty), the in-view salience (0.95), a worked topic's
base, per-work and cap (3, 1, 7), its own reflections (4), each of 730's producers'
base (8) and a cold question's base (5) are read each tick from the console's settings,
beside the faculty each prices. A cold question is multiplied by what hangs on it: 1.0
on a ground he told it (a plan, a person or a project of his), 0.6 on a finding or a
thought, 0.3 on the camera alone; being about him is not a told ground. A reaction to
his ordinary movement is priced at 0.15 and cannot reach the remark's floor inside its
shelf; one that follows his arrival or reappearance inside 120 s is priced whole. Not
built: a waiting goal step in the consequence, a held look in the voice class.

The robot knows when it cannot see (745). Perception's stages are built again until
they build, each failure an error row, and a restart that comes up without them is
reported as failed; the store socket takes one call at a time and a reply is matched
to its request. A room record older than 60 s (twelve of its writer's periods) is
unknown, not presence: addressing then admits only a line that carries its name, the
agenda drops the scene's people, and a reply's sight block says in words that it
cannot see the room right now and since about when, with the roster, the objects and
what was happening withheld. Room-sense goes degraded on the first bad reading and
names the missing stage, and every vital tick is a row. A sighting marks the names row
dirty (731). Pages that may be one subject are merged only through rulings that hold
(766): a pair once ruled two is not merged through a third page, a row moved between
two pages is not new evidence that they are one, no merge is made without its undo
row, the undo restores the keeper's charge and evidence, and several capitalised words
are a person only when they look like a name.

The detector looks for a list that moves (702b, 702c). YOLOE-26 s takes its class list
as an input of up to 160 names in three tiers: 96 standing names rebuilt each night, 48
recent names that three confirmed ticks have earned, and 16 trial names promoted only by
confirmation. An object is a thing in a place and its label is an
attribute with a history: a better name renames the thing and mints nothing, it decays
only on ticks when its name was listed and its place in view, and a curiosity about a new
object needs a new thing, never a new word, a trial name or a thing held under a former
name.

Each call is sampled for the work it does (721), and words it reaches for too often can
be turned down (722). Speaking (the reply, its speculative start, the unprompted lines)
takes the console's setting, 0.7 as first set; thinking (the inner voice and the
reflective faculties) 0.7 with top-p 0.8, top-k 20 and a presence penalty of 1.5; judging
and filing 0.2 with no presence penalty; describing what the camera shows 0.2; the
enrolment extractions keep the 0.7 they were measured at and the floor classifier stays
greedy. His word list (up to 24 words or short phrases) puts a bias on the first token
of each form of an entry at one of three strengths, or bans the form outright, on
speaking and, by a tick, on thinking, never on judging or describing; an entry whose
first token also starts other common words is shown with five of them and is saved only
on his confirmation.
A wordless act of the robot's own (a glance, a flash of the eyes, a small sound) is
told to his next turn in a slot of its own just above his words: the act as he saw it,
the reason in the robot's own words (a curiosity's own question, the opening it was
made at, or plainly that it was an idle impulse with nothing behind it), and that this
is the true answer if he asks what is up. It is spent once, and no reason is invented
(556; Ryan, 2026-11-18, decision 204: "The robot still doesn't seem to ever have a
reason for a bid when I ask it.").
The robot's own unprompted line also holds a protected slot there, with the finding
behind it and its pages, until he changes the subject or the conversation ends, and a
bare assent from him ("yeah", "go on", "why?") takes the subject up (506, 509; decision 191).

The second model works while the voice synthesises (749; the console's `voice.tier_b`,
`share` the default and `hold` the way back). The after-exchange judgement, the appraisal
and the afterthought's check start when the reply's text is final, and the subconscious,
the follower's note and the early lookups wait only for his turn. The afterthought's
offer still waits for the reply's audio, and his onset cancels what it cancelled before
(decision 216). When the engine that writes its replies is down (a refused or timed-out connection
opens the spell; the engine's next response closes it, no clock), his first turn is
answered once, aloud, that its thinking is offline for a few minutes; his later turns get
a glance and no speech, his words are kept for the first real reply, and a canned line
never stands in the conversation's record as a line of its own (842). A brain started while that engine is down does not wait for it:
the store socket opens first, one check of the engine follows, a refusal opens the same spell at boot, and the
model warm-up runs once when the engine first answers; the unit carries no wait on the engine, the voice server or
the transcriber, and the brain reaches each again when it comes up (862). Its stop is ordered the other way: everything handed the store at boot (the off-loop writer, the mind, the nightly pool, the day jobs, the passes around a reply) has its own named stop step before the store closes, the writer refusing new rows and then draining what it holds, so nothing reads or writes a closed store and no row is lost at a restart (878); every job the mind runs, and every thread such a job starts, is held to its stop step the same way (892). A call cancelled by his turn gives its connection back: each request gets one cancel and its close is awaited, a connection no request holds is closed before the next call takes a slot, and the pools' counts are on the health page (891; on 2026-12-06 a second cancel landing during the first one's close left connections held by nothing, and every Tier B call failed for 47 minutes with the engine idle). A reply finished while the voice socket is reconnecting is held for the socket that replaces it and spoken once, until his next turn is acknowledged or the run breaks; one that cannot be handed over is written as lost with its cause, so no reply is both unspoken and unrecorded (893). While the antennas are out for replacement the body is told they are absent, sends them nothing, and the brain starts the body's app itself when the daemon comes up with none running (894; decision 379). A speech request the voice server drops before any response
(a pooled connection it had closed at its 5 s idle limit) is retried once on a fresh
connection, and the client lets a connection go at 3 s, so a stale connection never
costs a reply (834). The voice runs on int8 weights (748, his choice of 12-02; `TTS_PRECISION`,
bf16 the way back), and its suppress mask is made in two writes, which on the bench took
its first byte beside a second-model call from about 2.6 s to under 1 s (747).

<a id="s3-7"></a>
**3.7 The decision engine: the snap judgement.** A second, small model on the
speech box answers the closed questions with a calibrated probability per
option in a tenth of a second and generates nothing: was that addressed to me;
did that reply land; is this worth raising now; has the conversation ended;
which activity is that; is that interruption a stop or a backchannel. It is
used where a decision is closed, made from text the brain already has, made
often, and recoverable if wrong; never for a continuous quantity, an open
vocabulary, or anything whose error is an outage. It fails open to today's
path and writes a row saying so. It is the robot's snap judgement; the
language model stays the robot's words. What runs of it today is narrower than that
list. One question decides something: whether a sentence is telling the robot to be
quiet (3.3). The verdict on a line the robot spoke (5.3) keeps the engine's closed
options, but the asking moved to the large model, because its target is generated
text that a closed question cannot carry (314). Addressed, landed and worth raising
are built and switched off on his word
(decision 129, 2.5); the conversation ending, the activity and the interruption are
not built. A floor that could never clear announces itself: per question the engine's
health shows the floor in force beside the highest confidence it has produced, and one
row is written when a floor has gone a long run of decisions uncleared (255).

<a id="s3-8"></a>
**3.8 Learning (L6).** Nightly: two receptivity posteriors per person
(answered, initiated), never pooled, discounted so they are a window and not a
count; motive gains as the nightly pass's numeric output, moved only on lived,
answered moments; rhythm; agenda housekeeping. Strangers may reach every rung
from the shared prior and nothing about them is kept past the visit (26.3).
A motive gain is one number per kind of want on the agenda, moved only by raises of
that kind that he answered or rebuffed, fading a tenth a night, held at 1.0 until ten
outcomes exist and kept between 0.6 and 1.4; it scales what an item of that kind bids
at the gate and never the order items are offered in, so a low gain cannot silence a
kind for good (325). What counts as his answer to a spoken act is one rule: a voice or
console turn of his inside the act's window, or a turn the microphone filed as
overheard when the act put words to him; never the robot's own rows and never its own
line heard back. The same rule settles a question it asked, the outcome of a remark
and the take-up of a bid's cause (571). A spoken raise that was cut off, or never
heard, earns no outcome (326 to 328).

---

## 4. The inner life: what runs between turns

The robot has a life when nobody is talking to it, and this is where its
character is made. The inner life never speaks and never moves the body. It
**writes**: into mood, into moments and memories, into curiosities and the
agenda, into its own notes. What it wants to say goes on the agenda, and the
moment (3.5) chooses when, so the sleep and quiet rules hold over it by
construction and there is still one decider.

His voice outranks all of it. From the moment a reply is coming (a turn of his by
voice or the console, a greeting, a remark of the robot's own, a delivered idea) until
that reply's last audio, one hold is up: no deferrable work starts under it, and work
already running is aborted, writes nothing, spends no want, stays due and runs again
afterwards. That covers the mull and its goal steps, the reflective faculties, the
subconscious, intention extraction, the camera's descriptions, the briefing's summary,
the summary of older turns (7.1), the nightly legs and their long embedding batches;
perception reads the same hold beside the onset of his voice and drops its own gist
and scene description. The one thing a reply may wait for is the summary of older
turns when the prompt has reached the model's limit (Ryan, 2026-11-23, decision 216:
"a voice turn absolutely should cancel anything that will cause a delay"; 596, 598,
599, 600). A cancelled call that was still waiting for a slot on the engine is cancelled
there too, posted or streamed: it sends nothing, hands its slot back and is resumed by
the same route as one cut in flight, and its row says which it was (`aborted_in`:
`waiting` or `in_flight`; 815, 817). A streamed call cut between its send and the engine's
first response is cancelled at once and its connection closed, not left to wait for
the response (819). When his turn instead takes a slot from a background call (the pool's
preemption, which reaches a stream at any point since 820), that call ends the same
way and resumes the same way, and its row says it was a preemption (`aborted_by`; 822).

The subconscious does not repeat itself (753): a thought as near in meaning as 0.78 to
one it still holds reinforces that one, with a count and a last-seen, and is no new
thought: it rides no reply and arms nothing. The hold halves every thirty minutes.

<a id="s4-1"></a>
**4.1 Mulling.** Mulling is a want, and the one gate spends it (Ryan,
RYAN-DECISIONS 83, 2026-10-16: "There should be no hard gate on inner life ...
No hard counters or timers, only triggers and pressure up or down on needs").
The inner life is a candidate kind, `mull`, put to the same gate as speech
(3.5): its value is the stimulation need's level (5.2) plus the pressure each
event adds, a conversation ending, an arrival, a topic arriving (a briefing; something
genuinely new in the frame by SEV's novelty score and never an object
re-detection, RYAN-DECISIONS 75; the scene trigger is back on that score since
decision 148, 2.2; an overheard subject it may act on), an expectation unmet (2.4), a
thought the subconscious hands up, a curiosity touched; events are
pressure that accumulates, never a trigger that fires once and vanishes. A want the
robot holds is a reason to think as well: a focus goal with no step, a goal whose step
is due, a day's want for a new goal and an interest with an open question under it each
add to the mull's value, a mull that ran about one spends it, it recovers over half an
hour, and the goal just stepped is passed over at the next mull, so the mind moves to
its next want without a timer (481, 483, 495). Something he asked it to think over
(decision 369) is such a want in its own right: the reply's `think_over` keeps the ask
as an item citing his turn, the open ask's want grows with the time since the ask or
its last pass, the mull that it raises works the ask whose want is highest, and any
pass on it, one that kept a note or one that only said what it meant to do, spends
that want, so the next pass waits for the want to regrow and is shown the earlier
pass's opening when that pass kept nothing (859, 859b, 859c). No count or interval
bounds the passes. There is one ask per subject: a new ask that repeats a held one, or
his word to keep thinking about it, joins the held ask, adds his turn to what it cites
and reopens it when he gave it more to work on; what he offered himself is kept on the
ask as his, apart from its own notes, and a note that repeats a kept note is not kept
(859d). The ask also carries one standing text, where its thinking stands: the
candidates still live with the reason for each, what is ruled out, what it leans to.
Every pass reads it after his words, and a pass restates it when a note has left its
window of twelve since the text was written, so older notes leave without loss (859e), or
when he has said something on the subject since: his words placed on the ask raise its
want, so a pass follows the talk and takes them into the text (890). When his turn is on an open ask's subject, his words are placed on the ask as he
says them and the reply is shown the ask's working: the standing text, the kept notes and
his last words on it, with one line that what is already put forward is not presented as
new (888; decision 378). No list of candidates with his verdict on each is kept: the
small model could not tell a candidate from a word on the real talk, so his words reach
the standing text through the ask's own passes. The block ends with what he already knows of it (926; decision 388): when it told him where it stood and what he answered, his words quoted and none of its own, since a line of its own listed there was copied back out as the next reply; from that it speaks of where it stands and what is new, and does not announce again what he has heard. A turn is on an ask only by the ask's subject and the names it is weighing, which each pass writes on the ask as a plain list beside the standing text, never by the general words of its question, its standing text or its notes, so the match does not loosen as notes gather (969: on 2026-12-11 the robot's own reply about streaming overlapped the name ask's text on two ordinary words, the block rode, and his next line was quoted to the reply as his answer on the name). Only a line of his starts the block riding; it carries to his next line while the reply between is itself on the ask, and "he answered" is written only inside such a run. In recall a standing ask is returned when his line is on it by that rule or scores at or over 0.60, in order of score with everything else and no longer ahead of it. An ask already told is thought over again when he has talked on it since. What the ask came to is one agenda item kept until told (3.4).
Nothing of the inner life starts while the engine-down spell is open (3.6's voice
paragraph, 842): the mull, the scene pass and the ask's backstop start nothing and
spend nothing until the engine answers, and a pass whose reply came back empty or
failed writes no turn and counts as not run (859c). Awake and idle, the mull has an occasion
of its own: on a tick with no opening and nothing owed it is put to the same gate, since
it intrudes on nobody, so thinking does not wait for him to look up (481). With no
event armed the pass works a topic, the live one with the most salience still under
the bar for raising it (3.4; 369). Its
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
refused engine call discharges nothing, so an outage spends no thinking; a pass that a
reply to him took is aborted, writes nothing, and is put to the gate again after the
reply (600; the hold above). There
is no hourly count, no minimum gap and no daily cap of ideas: what bounds the
faculty is the need discharging when fed and the cost it must clear, which
self-limits without counting. (Before 2026-10-16 the inner life was built
beside the gate: event triggers behind a restless floor, a 30-minute gap, six
passes an hour, eight ideas a day and a two-minute silence after his voice,
with the need itself zeroed at night; results 200 names each and the term that
replaces it; briefs 201 and 202 are the move.) A pass ends in one line of
thought in the robot's own voice, and that line, when it is newer than the last
turn, is shown once in the next turn's prompt as a thought of its own not said
aloud, distinct from the conversation and never a turn of it (Ryan, 2026-10-30,
decision 128; 330). The pass runs on its own hidden
session with the full tool list (RYAN-DECISIONS 70; read-only is enforced where
a tool would run, not by hiding the tool) and the memory, briefing and research
tools. It reads what was said, what it noticed and what it feels, and produces
effects, never a transcript for anyone: a feeling (an emotion episode), a note
(a moment worth keeping), a reflection or a memory, a question (a curiosity),
an idea to bring up later (an agenda item with its best moment), a step on a
goal, a detail learned about a question that stays open, a question resolved with its
source. A pass thinks, it does not answer: it has a prompt tail of its own, its
observation opens by saying it is private and nobody is there to answer, and a pass
that wrote a greeting or a reply instead of its lines is kept, marked, applies nothing
and is left out of the next pass's history (465; Ryan, 2026-11-12, decision 178: "the
robot frequently answers the inner life like it is replying to a turn, rather than
actually thinking over the prompt"). A thought is not written twice: the pass is shown
what its last six mulls of the past six hours left, and a note, reflection, memory,
question or idea that says the same as one of them is not applied (482). Each mull
leaves one row saying what it was about, which wants it carried, what it left (a step,
a finding, a question, a note or nothing) and, when it was held, by what.
**An idea whose moment it cannot name is still an idea**: the moment is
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

<a id="s4-2"></a>
**4.2 Research.** The inner life may look things up on its own: a curiosity
resolved by search with a citation, a briefing item followed, a question Ryan
asked that it could not answer at the time. Resolution carries provenance
(heard, seen, searched) and an answer without a source is refused. A real
resolution discharges restlessness exactly as a conversation would. **And it
takes its time**: between conversations nobody is waiting, so the inner life
gets the tool budget a voice turn cannot have and spends it on detail, searching
its own memory and the web to flesh out what it is curious about and writing
what it finds onto the curiosity with its source, not only opening questions or
closing them (258; Ryan, 2026-10-23: "when fast response time is less critical,
it can take the time to flesh out and refine its curiosities or thoughts with
detail"). A pass still yields to his voice, its web reads included: a search or a
fetch made for a pass is not started while a reply is coming and is cancelled under
way when one becomes certain (608). A quiet-room pass has sixteen lookups and ten
minutes where a voice turn has eight lookups (Ryan, 2026-11-24, decision 230: "It
becomes 16."; 621), and the goals between them take about a step an hour, a pressure
and not a schedule (decision 219: "Yes, I think it should do more on its own."). A pass
that reaches for a tool it no longer has is told so and concludes from what it holds,
rather than ending in an apology (610).

How it searches, and how it stays polite about it. A search goes to one site, yahoo,
the one public route that answers the robot, with no paid service and no key (Ryan,
2026-11-24, decision 218: "Lean into the one that works, yahoo. I want to avoid a paid
API."); Wikipedia is a lookup of one page by name, which the model asks for. Every
request to a site waits out that site's gap since the last one, whoever made either:
six seconds and a little jitter for yahoo, two seconds for Wikipedia. That is a
courtesy to someone else's site and never a limit on what the robot wants: it spaces
requests and refuses none (decision 229: "There should probably be a rate limit on
searches if we're doing 8-16 lookups?"; 620). A search his reply makes does not wait:
it goes at once, and the next research search waits a full gap from it (620b). A site
that turns the robot away is left to rest, the refusal a pressure on that route that
halves every thirty minutes; while it rests a research search is not made and says so,
and a reply's search still asks. A search that comes back empty and a page that cannot
be read are said plainly, naming the query or the page and why, and are never taken
for an answer; a step whose every search came back empty is not counted as an attempt,
the goal keeps its dead searches so the next step cannot make the same one, and a goal
whose step found nothing rests by its own pressure while another takes the turn (608,
611, 621).

<a id="s4-3"></a>
**4.3 The reflective faculties.** Each paced by its own pressure (a pass that ran
raises the bar for that faculty's next, the raise halving over the faculty's own
interval), on the same harness: **loom** (realisations about patterns in the lived record), **reverie**
(imagined futures and wishes), **replay** (a better way an exchange could have
gone, leaving a primed prior and a small residue in mood), **preoccupation** (a
standing concern that stays on its mind and arms a question until a voiced ask
cools it), and the **hypothesis ledger** (conjectures tallied against evidence,
with a graduation bar high enough that almost nothing graduates; it makes no model
call, only a tally). Each writes
through its own budget and is tagged reflective, so it can never masquerade as
lived ground. No count drops what any of them holds (590): a concern is kept until it
fades under its own strength or goes stale after seven days, and On my mind shows the
two strongest; a realisation or a reverie leaves by its own shelf life (five days and
two), or by being voiced, resolved or thought again.

<a id="s4-4"></a>
**4.4 Own activities.** Alone, the robot has its own business: watching the
room, reading (silent research on its curiosities), dozing, and music for
itself. Restlessness is deliberated, not executed: when restless, the robot asks itself
in its own voice what might relieve that and chooses among researching a topic it names,
going deeper on one of its curiosities, reflecting on memories, music (naming what to
play), a bid for a conversation (an agenda item for the one social decider, never speech
of its own), making something short to keep and perhaps share, watching, dozing or
nothing (Ryan, 2026-10-31, decisions 132 and 135; 344, 354). Music is offered only when
his rule allows it; the deliberation runs whether or not it does (the first live pass,
2026-11-01 17:58Z with music closed by the hour, chose to make: one short poem, offered
to the agenda). An enrichment is a goal: choosing to make, research, go deeper or
reflect sets out what it wants and a short plan, later passes take it a step at a
time, and finishing is what satisfies; the satisfaction is a feeling of its own that
fades by the mood's own pressures, and while it stands the robot knows what it
finished and holds the thing itself, so it can offer to share it (Ryan, 2026-11-05,
decisions 143 and 144: "create a _goal_ of writing a poem ... spend time working
towards that goal, and then satisfying itself by completing the goal"; 370). A goal of
this kind that is to research or go deeper reads: its reading steps are handed to the
inner life's reading pass under the quiet-room budget, and what it read is kept on the
goal with its sources (372); one left untouched for three days is set aside, never
deleted. His rule
(the office zone, low volume, early evening, never during a conversation; 26.4;
an empty room is no bar to its own music since decision 406, "The robot may play
music in an empty room") is the bounds, not the push. An activity is chosen by
pressure (weight, recency damping, availability), never by a rotation; each has
a body signature (an absorbed gaze pattern with its own tempo) so a watching
robot and a reading robot look different; its residue becomes agenda items;
doing something alone genuinely satisfies restlessness, logging "nothing to do"
does not. After a conversation ends the robot returns to an activity rather
than staring. Music he stops by hand stays stopped for the rest of that evening:
the layer reads the zone, a stop that is not its own is his, and his hand
outranks the rule's pressure (Ryan, 2026-10-31; 343). The level is set low before the
first note and put back after, and a start the player refused is recorded as refused,
never as music the robot began (318, 351).

<a id="s4-5"></a>
**4.5 The eyes of the inner life.** A scene interpretation may carry the
current frame, gated by events and a pressure, and habituates: a sustained oddity is
noted once and then held at low salience instead of re-alarming every pass. The
frame reaches the pass as a description of one downscaled frame, taken on a scene
change, an arrival or a long gap (the scene trigger is 2.2's, back since decision 148):
each look raises the bar for the next, the raise halving every thirty minutes and
twice as fast after a look that saw something new, and a scene event or an arrival
wants three times what the gap does. The pass's own look is the second-tier model's
(Tier B), and it is deferrable work: it does not start while a reply is coming, and one
cancelled under way is taken again after the reply (599). It is the subconscious's
frame (below) and the minute gist that the large model (Tier A) reads outside a
conversation, a plain account that says "cannot tell" where
it cannot; a live turn cancels that look at once
and it is not re-sent, and in a conversation, or when that look failed, Tier B looks
(476, decision 186). If a look by the large model is seen to cost the engine its warm
prefix, every look goes to the small model until the brain restarts (476). It is
never video features on the main engine (Ryan, 2026-10-31, decision 131:
"approve the camera frame"; 342).

**The subconscious: a small mind that notices.** Between the room and the inner life
sits a fast, small pass on the second-tier model that has one short thought about each
change in the room (Ryan, 2026-11-12, decision 173: "Agree, bring it back. I think it's
a critical piece"). A pass is started by something that happened, never by a tick: a
scene event, a change of activity, a look held, someone arriving or leaving, something
he said or something overheard, a track starting, an object new to the room, a
departure from the day's rhythm, a beat from the body, an inner-life pass or a
conversation ending. One pass runs at a time and takes the five most salient changes
waiting. Its thought is one of six kinds, each with a reader: nothing; a feeling (a
small mood episode); a wondering (a fleeting curiosity); something to mull (it arms the
inner life's pass, 4.1); a notice, or a connection to something the robot wants, which
is attention and reaches the gate (3.5). It never speaks and never moves the body (457,
458; decisions 173 to 175). What keeps it from chattering is not a counter. It gets
used to things: each pass about one kind of change that came to nothing raises the bar
for that kind, and a strong thought or the kind's return after an absence puts the bar
back; a sight already put to a pass during this visit starts nothing, the visit ending
when a named person leaves or arrives or the room empties, never on a clock; a thought
that repeats one made in the last ten minutes is filed and feeds nothing; the salience
a change needs rises as the robot rests, and with nobody present or the robot quiet
there is no pass at all (460, 466, 468). It is paused from the onset of his speech until
the robot's reply has finished playing (decision 174: "it can be disabled during speech
if needed"), and it hears what the robot itself said as text from the saved reply,
never from the microphone, so the echo cut (8) holds (464). Overheard speech may make
it feel, wonder or mull and nothing more (decision 175: "Let's go with think only").
On a visual change one frame goes with the pass, read as above. The pass reads the talk
as one numbered list in order, each line labelled from its row with who spoke and how, a
repeat marked by code; a thought names the lines it rests on by whose they are, and one
that puts a line under the wrong speaker is dropped (956). What it notices reaches
the reply: the strongest recent thought rides his next turn as one "Just noticed:"
line, and a thought a reply has carried is spent (463). Every row it writes is tagged
reflective.

---

## 5. The felt state: affect as gain

Feelings are real state with real dynamics, and their whole downstream
influence flows through two channels: *colouring* (the live self block the
model reads every turn; the prosody and the emotion tags in speech; the body,
which is sent the mood whenever it changes and shows the change as one low gesture
that fades, 5.1) and *gain* (the multiplier at the
gate). Feelings never fire behaviour directly.

As built the second channel is live. While a known person is present, the affect
product of three terms multiplies the VALUE of every want of the robot's own at the
gate, aimed at him or not (`brain/src/brain/social/moment.py`, `Gate.price`,
`felt_drive`; 698 and 698b, on Ryan's rulings of half the designed effect and of every
remark): mood 0.75 to 1.25, need 1.0 to 1.16, taste 0.8 to 1.2, the product capped at
1.0 in quiet hours. An obligation and a correction of its own reply are exempt, and a
want of zero drive is refused at every mood. On replay it speaks more (54 to 58 on 96
occasions, 35 to 42 over seven days), the gain falling when it is keyed up (13 to 19)
and a little lost when it is flat (20 to 18). The need's input was repaired in 705 and
taste's source is 707 (what a record has had spent on it, or the nearest opinion by
meaning). The stimulation need still enters as value (the mull, the activity picker).

<a id="s5-1"></a>
**5.1 Mood.** Core affect (valence and arousal) decays toward a circadian
baseline that the nightly pass shifts a little toward yesterday's tenor; named
emotion episodes flare and decay on half-lives that depend on their source.
Everything nudges mood through two shared hooks: arrivals, music, being spoken
to warmly or rudely, a curiosity resolved, a goal stepped, the inner life's
own reflections. A stance is derived every tick; readiness is the term that
feeds the gain, and sadness leaves readiness alone, so a sad robot is quieter
in tone, not unwilling.

Mood moves on two layers. The slow one is the baseline above. The fast one is
what just happened: each event that touches the robot leaves a trace keyed by
who did it and what it was, fading over about half an hour, while the felt
valence and arousal it moved fade in ten to twelve minutes. Traces give mood
*momentum*: a second kindness from the same person inside the fade lands
harder than the first, a second slight likewise, and other recent causes in
the same direction add a little; a cause that has faded is back to its plain
weight. Nothing counts events; the trace is the only memory. After each
exchange one second-tier judgement reads what was said and how, and names how
it landed on the robot and how strongly (most exchanges land as nothing); it
is deferrable work, started after the reply and dropped the moment Ryan
speaks. The judgement is shown the causes already standing for that person and
told to reuse their words for the same thing, which is what lets a repeat meet its
trace; an exchange he cut off, or one whose judgement his voice aborted, waits, and
the next exchange's one call covers them all (628). What the robot is told about
its own mood is one line: how it feels,
which way that is moving, and why; and the voice starts each reply from the
felt mood rather than from neutral, though under a floor of intensity the voice is
the model's own and the model's own emotion tags still decide a phrase (629). An
expression the model writes plays at the point in the audio where its tag stands. The
first one of a reply is the exception: it plays as speech starts when it is known by
then, and the moment it arrives when it is not. The prompt asks a reply to open with a
short spoken sentence and to put the tag straight after it, because a tag written ahead
of the first word cost about 0.4 seconds before anything could be said; the model does
so on about half its replies and leads with the tag on the rest. The first clip of a
reply is sent from its first sound, the voice model's own leading silence (150 to 1,010
ms measured) being dropped (662; Ryan, 2026-09-18: "it's critical that the emotions play
at the exact point in the audio where the tags appear"; decision 262: "Only the first one
would get pulled to the front"; decision 266: "Let's go with the try 2").
A tag written at the very end of a clause or of the reply plays when that clause's last
sound has played, and nothing is left waiting when a reply ends: what a reply that
played out had reached is played, and what a reply cut short by his voice had not is
dropped (662b; from 2026-09-18 until 2026-11-28 the body dropped every expression timed
at a reply's end; Ryan: "there was an emotion tag at the end that never acted").
The opening sentence goes to the voice the moment it ends, however short it is (Ryan,
decision 271: "Let's just do 1"; until then an opener under 21 characters waited for
more text, up to a second). The cut that drops the voice model's leading silence was
switched on on 2026-11-28 with a rule that cuts just ahead of the first rise (662c); on
the live voice a faint bed defeated that rule on about half of replies, so the rule now
measures the bed on the clip's own first tenth of a second and cuts just ahead of the
first sustained rise above it, and the first 1.6 seconds of each of the last 200
replies are kept on the brain's box so the rule can be re-derived from the real voice
(662d). The half second of silence itself had a cause: the reference recording the voice
is cloned from ended in the middle of a word, and the model, which continues the
reference, finished it with a pause before every reply; the voice is now built from
that recording with 0.3 seconds of silence after it, and a reply starts within about a
twentieth to a tenth of a second (674; Ryan, decision 272). A short opener no longer
starves what follows: the rest of the reply is written from the moment a short opening
sentence is cut, and after the speaker has run dry the next audio is released only
when enough is in hand to reach the piece after it (675; Ryan, decision 273: "I'm
talking about dropouts mid-word").
The rest of a reply is now written from the cut of its first sentence on every reply,
every sentence's clip is sent from its first sound, and the first piece of each is held
when the speaker would otherwise run dry before the next can arrive (675b). While a
reply is being voiced the second model does nothing of the brain's own on the voice's
GPU: a lookup judgement still running when the first clip is asked for is cancelled and
asked again once that clip's first sound is out, and the after-reply check and the other
after-exchange calls start at the reply's last voiced piece, not when its text is
finished (673: the after-reply check had been holding the voice at 0.72 of real time
through the second sentence, which was the mid-word dropout he heard). And a reply
starts being written at his pause, half a second before the turn is known to be over:
kept when nothing that would change the reply has changed by the time he has finished
(his words, who is speaking, what recall returned, what was waiting to be told him), the
lines that differ only because half a second passed being taken as they stood at the
pause, and thrown away the instant he goes on speaking or his words change (672, 683:
as first built it asked for an identical prompt and was kept on none of 23 live turns,
the pause not yet knowing who was speaking). The whole reply is one request to the
model: the first sentence is cut from the stream and the model writes on, where it used
to be stopped and asked again for the rest (680). A pause between the first and second
sentences is his to call natural, and he has (decision 276); a dropout inside a sentence
is the fault.

On the body a mood is a gesture, not a stance. When the dominant mood changes the
body plays one low arrival of that emotion, about a third the size of a reply's
emotion and with no swaying, and it fades as a reply's emotion does; a mood sent
again unchanged plays nothing, and between changes the body holds nothing for the
mood (470, 475; Ryan, 2026-11-13, decision 181: "Maybe it triggers every so often,
instead of a persistant movement. It looks drunk."). A standing posture for the felt
mood was built with the fast layer (629, decision 231) and is switched off since it
froze the head in an unexpected pose (629r); the mood still reaches the body at every
connect and on every change, no more often than every two seconds. A wordless display
of emotion at an opening takes its emotion from the mood, not from a fixed tag (467).

<a id="s5-2"></a>
**5.2 Needs.** Three homeostatic needs, each a pure function of the ledgers:
connection (presence-weighted time since a real exchange; busy is not
neglecting), stimulation (the boredom clock, discharged by an exchange or a
real solo accomplishment), growth (days since progress on a goal or a
curiosity). The most starved need colours which candidates win; growth points
but never pushes speech. The needs grow on the robot's energy: while the house
sleeps they ramp slower, by the same night curve that deepens its rest, a
gradient and never a clock window, so a robot alone all night is drowsy rather
than starved (212, ruled by Ryan 2026-10-17, RYAN-DECISIONS 86). What the robot does alone relieves the need that drove it by a share sized by what the act yielded, never by a full reset (919; decision 387): a pass that kept something eases boredom more than a dry one, a project step that moved its work eases boredom and growth, a finished stage or project most, and none of them sends a need to zero, so a bored robot works in a stretch that ends as the need is met. Loneliness is eased a little by absorbing work, the ease fading within hours, and cleared only by an exchange with a person; what it made or found while lonely is worth more to tell when he returns. One of those acts is exploring (928; decision 389): from what it likes, the interests it has worked and what its soul cares about, it picks a neighbouring subject and reads a source of its own choosing, keeps what it finds as an interest of its own origin, and tells it as something it found by itself; a source it keeps returning to joins a list of its own. Boredom counts only real engagement: a thought still fading is not one.

<a id="s5-3"></a>
**5.3 Tastes and opinions.** The robot's likes are its own, not mirrored from
Ryan: charges per target with confidence gates, fed by its own voiced
verdicts, and concept-tastes about kinds of moments, written by day when it voices a
verdict about something that is not a thing in the room, asserted only once they
have recurred on several nights, decayed nightly and applied live as a gain. The
verdicts are mined, not declared: a job reads only the replies the robot actually
finished speaking in the live conversation and asks the large model whether the line
voiced a liking or a disliking and of what; a verdict whose subject is only a pronoun
is dropped (300, 306, 314, 339). Opinions are discrete verdicts
pinned to the moment that earned them, one from each voiced verdict, deduplicated and
aged by the nightly pass; how Ryan likes things done rides the
always-loaded context so a request is executed his way without asking. Before a liking or disliking is written its origin is judged from cited rows (930; decision 391): its own (it leaned that way first, or came to it by its own reading or thinking), shared (he holds it too and it has grounds of its own), or caught from him, which is not written; overlap with him is never a mark against a taste and differing from him never a mark for one. The judgement reads the exchange itself, whole, from where the target was raised to the line the taste was taken from, with its own earlier record on the target (945; the first build read his last six turns and a word match, and judged the robot's refusal of butter in its joints as caught from him). Its reaction to something said or done to it (a name he gives it, a joke at its expense, a plan for its body) is its own, whoever raised it; caught means taking on his preference about some third thing (decision 396). The same judgement says what the target is: a thing in the world, written as a taste; a state or situation of the robot itself (the dark, being left, this loop), which is valid and is not a taste (decision 395) and is kept as a feeling about its circumstances, read by its mulling and its recall and by none of the taste readers; or unclear (the words alone do not say what is liked), which is written under the name the exchange gives it or not at all. One thing is one taste (947a; decision 400): wordings that differ only in case or punctuation, or were stored twice, are collapsed by code; two differently worded tastes are joined only when they sit in each other's six nearest, at or over a nearness of 0.80, carry the same sign, and the judge, shown both rows' exchanges, does not refuse; each join is a pointer row with the old wording kept and can be undone. The judge is not steady from run to run and reads a family as one thing, so joins are applied from a dry run he has seen (decisions 414, 415: 577 held tastes became 332; talking to him and conversation stand apart). How much a taste is held is arithmetic on its occasions, not a reading of how intense any one was (947b; decision 400): every exchange in which it showed the like or dislike is one occasion of one fixed size; the recent part fades by half in 21 days, the lasting part grows only when it returns after days apart, and a contrary occasion pulls the other way by the same step. A line it repeats word for word, or a second mention inside one exchange, is not a return (970). The miner still decides that an occasion happened and which way, and it names the thing; a label that is a phrase ("the whole thing") can gather occasions about different things, no nearness floor separated those from real tastes, and they are not cleaned by hand (decision 417). The miner runs when an exchange closes, as a deferrable call his voice cancels, so a first reaction is a held taste within the minute and not at the quarter hour (949). The design's third part, recognising a held taste when he raises it and letting the reply and the mood carry it, is not built: matched by nearness against today's labels it found 6 of 150 of his lines that named one and fired on ordinary talk.

A position is a view it reasons out and can be argued out of (762, the first landing of
`docs/research/reasoned-opinions-design-2026-12-02.md`; 863, 863c, 865). It is a field of a
subject's page with its own row, never in the card. The robot reasons it as itself (decision
373: "I don't like that neutral reasoner"): two calls that open with its soul, then what it
cares about and leans toward on the subject, then, muted and placed before the material, how
it is at the moment (the mood's word, its rest, what is on its mind), which may tint the
weighing and is never a reason. Neither call has the conversation or a memory tool. The first
is shown what it read on the subject, each row with its site (a sourced row is a source
whatever it mentions; what a row reports him as saying is not a reason), and its own earlier
thinking filed there; it searches once for the other side and writes a claim, two to four
reasons that cite rows shown and together rest on two outside sites (its own thinking may
stand beside them, never in their place), the case against and what would change it. That is
stored untested with the mood it was formed in. The second weighs what he has argued,
unattributed, and "moved" needs a defeated reason and a newer row. Nothing is formed on a
page where more than half of what it holds is facts about him or told by him, since such a
page has nothing independent to weigh, nor on a page named by a speaker label; a subject
that is about him, or about its own workings, is a subject like any other (decision 372). A
pass that forms nothing does not run again until the subject gains a source. Forming a
view is one held want of the mull, spent by each pass and recovering like the others, so
many open subjects are worked over days and not in a burst (864). What it reads
reaches a subject by meaning, not by shared words: each night every web read is put to the
pages nearest it and the pages it names, and one call files it to one of them or to none
(863b2; by words one read in five went to the wrong subject); its own notes and questions
on a subject it already holds reach the page the same way, by day as they are written (864). Since 932 the same holds for everything else that reaches a page: his turns (each read with the turns before it and the line it answers), its marked moments, the day's episode and the facts in force are put to the pages nearest them and one call says which they are about, none or several; until then they were filed on a shared word, and a blind marking of 200 memberships found about half did not belong. A link between two pages follows what it rests on: when the row behind it is no longer on both pages the link is withdrawn (935a; 1,936 of 2,743 links fell when the misfiled rows were taken off). And a link is made only by judgement (935b): a row on both pages proposes the pair, and the writer keeps it when the two pages' subjects connect, one naturally leading to the other, with the row as its named support; a shared surface word, a hub page or a third subject in the row is no connection (on 60 links marked blind, 6 of 7 related kept and 31 of 35 unrelated dropped). The memberships the old route filed on more than one shared word are judged the same way by a catch-up (936), its dry run read before anything is unfiled. A tested view reaches a
reply by itself in a short form (decision 374): the forming call also writes one or two
sentences in its own voice, and wherever the subject's card rides into a reply's context
that line rides after it as what it thinks, paid for by widening the budget and never by a
card line; the reply may say it, grant a point against it or leave it unsaid, and has no
way to change it. The whole view, with its reasons, the case against and what would change
it, is what a lookup of the subject returns (866). The page section is paid for by widening
the tail's budget by its own cost, in a room of its own, so nothing else in the tail (the late
lookups, a view line, the ask's working) cuts or crowds it out; if that room cannot hold it
whole it is left out whole, and the reply's row names each page his turn matched and why it
did not ride. Until 876 a turn that also carried late memory had its page cut to a heading
and half a summary (27 of 155 page sections in a week); 876 then sized it into what the late
lookups left, and from 12-07 17:38Z only 2 of 324 turns of his drew a page section, against
7 of 119 that day before (923). Where a view arrives
beside a remembered item it rides whole or not at all, and a reply's row names a view only
when its whole line was in the prompt (877). 876's own sizing then left the page no room whenever late memory was in hand, and for three days almost no page rode; since 923 the section has room of its own, and a page his turn matched that does not ride writes why. A view changes only
by reasoning, never in a reply (O2): when a talk has ended, the next pass reads it once, one
call for each tested view the talk touched, and sorts what he said: a new argument of his is
kept on the view as not yet weighed and raises the one want that works positions; his
disagreeing without an argument, an argument it has already weighed and a courtesy of its own
("fair point") change nothing. The re-weigh is a reasoning call of its own: it may hold, or
move only on a row newer than the view or one its own search brought back, and a revision
keeps the old view in its history with the call that changed it. Each reply's context row
names the views that rode into it. It tells a view
without being asked, once (decision 331): a view that becomes held, and each later change
of mind, is one candidate among the things it may bring up, worded from the view and its
strongest reason, priced as something it wants to share (level with an interest of its own,
halving every two days, a console setting; 923: before, a view ran at 1.3 to 7.4 against
floors of 6 to 11 and was never offered), and marked told only
when the line was actually spoken. Where a subject could hold a view and holds none, the
reply is told so: asked what it thinks, it may give a first reaction and call it that, never
a considered view; and the want that works positions takes first a subject that came up in a
talk with him, so forming follows what he talks about and the telling brings him the
outcome. A point it granted aloud is re-weighed ahead of the rest, and where it had stated
its view the outcome is told, whichever way it went. A source from a site the view was not
formed or last weighed on raises a re-weigh; the rows of its own passes raise nothing (867). A re-weigh with many new sources takes them a few to a call, the rest left unweighed and still wanting a pass, so its answer is never cut by its own length; a cut answer is known as too long and tried smaller, and a failed try is written on the page with its reason (907). The answer is held to its schema, each free line bounded and the cap set from the bounds, and a page whose call still fails at one argument rests, longer at each failure in a row, until a new source or an argument of his comes; no other page waits on it (927).
An untested position is never spoken. A subject started by day gets its card that day: the
write that gives a cardless page a member kicks the night's own card call for that one page,
as a call that yields to a reply, so the page can be drawn into a turn the same day and not
the next (869); a page already too long for a card is first digested the same way, span by
span, each call yielding to a reply and taken up again where it stopped (871). Which page a turn draws is still decided by words shared with the page's
names, and that is wrong about half the time (399 of 774 draws over two weeks of his turns,
the largest group on "robot" as a form of address). Two checks were tried and not landed: the
nearness of his turn to the card could not tell a subject from a word (868), and phrases the
card call wrote for each subject lost the single ordinary word he names most subjects by
(870). The matcher is left as it is, because a wrong page almost never reaches the reply (1
of 120 read against what was said) and costs about 90 ms of first sound on one turn in six;
a view riding on a wrong page is the case still unseen, and each reply's row names the views
that rode.

<a id="s5-4"></a>
**5.4 The body: soma and rest.** Soma is interoception: nine vitals (sight, room
sense, the engines' reachability, memory, disk (its own box's and the box that carries its voice, which reports its free space on the voice service's own health page: 661b), and of the physical body its motion,
a motor reporting overheating, any other motor fault, and the head not following where
it is sent) surfacing as a body line only when something is off. A vital is felt when
its state changes, once when a fault appears and once when it clears, never on every
tick; a fault already standing is felt once at the first look. Each such beat is
admitted as a moment of its day, so the agenda may offer it and the one decider may
let the robot speak of its own body, in its own words, with no alarm and no repeat
(653, 656, 655; Ryan, 2026-11-26, decision 257: "yes it can talk to it about its own
body"). The engines are probed where they run; the motors' faults reach it from the
body, which reads them from the motor service's own log because that service offers
them no other way, and no temperature is available. A deliberate camera-off reads as
sleep, not injury.
**Rest** is a wakefulness scalar that decays on a time constant (faster at
night) into a continuous depth: it slows cadences, damps the gate, slumps the
body, and at full depth engages the name gate and the sleep rule (67, 69): no
initiative, no bid for attention, the head centred, until a new person, its
name, speech or noise. Being addressed rouses more than overhearing. The robot
can choose to doze when asked, honoured after the goodnight lands. Only a person
reaching for it wakes it: his voice, the console, the greeting of an arrival, a timer
he set (6.3); a run the robot started itself, an inner-life pass or a remark, never
raises its wakefulness, and an unnamed arrival beside a named person already present
does not either. It also goes quiet before it sleeps: from the depth at which its eyes
blink heavily it makes no bid, and that holds until a real wake, so a stir does not
reopen the doors (459; Ryan, 2026-11-12, decision 176: "once the eyes start blinking
off, it should stop making bids").

A rest also ends by itself. A *sleep need* builds slowly while the robot is
awake and is spent while it rests; when it is spent, wakefulness rises on its
own and the robot surfaces. By day that makes a doze of some tens of minutes,
shallow, shown as a doze and not the full sleep pose, and anything that would
wake it brings it fully up at once. At night the body-clock curve holds the
need unspent, so sleep is deep and lasts until the curve lifts in the morning,
where what is left is spent quickly. It is a pressure with no nap timer and no
wake hour. How it woke shows through the fast layer of 5.1: surfacing by
itself, rested, is a small lift; being woken out of deep sleep is groggy for
some minutes; a wake out of a light doze is neither.

Everything here obeys one law: **modulate, never command.**

---

## 6. Wanting: the forward-pointing ledgers

Deterministic ledgers give the robot things to want, wonder, commit to and
repeat. Each does its lifecycle in plain code, is worked on by the nightly pass
and by the idle mind by day (how often is a pressure, never a count), surfaces
through the self block and the agenda, and is written by tools the model calls
as itself.

<a id="s6-1"></a>
**6.1 Goals.** A few self-set goals with horizons and kinds (project,
practice, relational), minted by the nightly pass or by the idle mind by day, each
citing what it grew from (his turns first) and carrying its first step. The night's
pass is shown his own turns of the day first, then the active interests, the topics
worked on and the questions resolved in the last week; a new goal that cites none of
what it was shown is refused, one about the robot's own workings is refused, and a
night mints two at most (451, 478, 479). No count caps the goals it holds (590): a goal
leaves the active set only by its own rule, paused after fourteen untouched days and
abandoned after forty-five (three times as long for an ongoing one), or done. How often
a goal is stepped is one pressure over all the goals together, left by the newest step
on any of them and halving every hour, and the goal that wants its step most clears
it: about twenty-four steps a day when that much is wanted, whatever the number of
goals (590, 621, decision 219). A step is one thing the robot does
itself (a web lookup, a recall of what he said, a watch of the desk) before it is a
question for him, never a holding posture, and a project goal closes only on a real
artefact: prose cannot complete a project. A step must be one the robot can take: one
that needs hands is no step, and the goal is asked once for another (482). What a step
finds is stored with its
sources, feeds an interest and becomes an agenda item (3.4); a finding not yet told is
never dropped to make room. A goal hears his answer: when a goal is raised in words
the raise is written on the goal, his reply inside the response window is written
beside it in his words and is the next step's input, and other goals holding the same
question are settled by that one answer (441, 444, 500). When a goal closes, the
closing pass may name a further question, which is a want for a follow-on goal that
cites the finding it grew from; a closed goal is never reopened (495). The focus goal rides
the self block of a turn on its subject and of an inner-life pass; raising a goal
with Ryan is an agenda item that needs a good moment and a bright mood. A PROJECT is a goal that is real work of its own (911; decisions 385, 386; design `docs/research/projects-design-2026-12-09.md`): grown from its own interests and not only from his turns, it carries a plan of three to seven stages, each with a checkable end, and a work document on its subject's page that every step adds to; a step works the current stage and the stage is done only when what the step wrote meets its end; a plan may be redone with its reason, the old one kept. Starting one is harder the more it already carries, steeply enough that it settles at one to five, and no count forbids. Among them, the one whose last step moved its work keeps its momentum (913): a step judged to have moved or ticked its stage raises that project's own want, so the next mull is likelier to take it again and it is not passed over; a step that wrote or found nothing, or was judged no further on, lowers it and it rests. Momentum decides which goal takes a step, never how many (219), and an ask of his raised in the same mull goes first. A project is finished only when every stage is done and its work holds the finished piece, checked on the work and never on a note's wording; finishing moves its mood by the effort the work took (its stages, the steps that moved it, the days it spanned), with no timer on the feeling, and that feeling weights the one offer it makes to share the piece, whose own text is in the turn when he says yes (914; decisions 143, 144, 385). He may hand it a project in his own words; that one starts whatever the number it carries and then counts toward the friction like any other (915). The project slot of the nightly pass and the day's propose is shown only what is its own (924): the interests it has worked (its own reads and findings kept on their pages, a step of a goal of its own, a liking it voiced), ranked by that work and its recency; its open questions of its own reading or thinking about the world; and the findings of its own lookups. A question or finding counts only on a page of the world: a subject page it found itself, holding no row of his, none the camera saw and no goal but its own. A camera noticing, a question held for him, a page question about him, his work or his people, and a person interest are left out, and an empty ground is a true answer. A structured (JSON) call sends no presence penalty (924). The pass row keeps the slot's answer, empty, absent or an offer with what became of it, and a `new` project resting only on his turns stays an ordinary goal, the row saying so.

<a id="s6-2"></a>
**6.2 Curiosity.** The intake queue of real open questions in four kinds
(durable, ephemeral, a glance at a thing, reflective) so a fleeting wondering cannot
evict a standing one. A durable question is never archived for being one too many (568):
all stay armed, and the eight with the most want are the ones priced at the gate
each tick. The same holds for every kind since 590: each leaves by its own rule
(resolved; a fleeting one untouched for three hours; any untouched for thirty days; a
reflective one at its expiry; a glance at what turns out to be a fixture), and the old
numbers are only how many of each kind the gate is offered per tick. A durable
question's want halves in five days (Ryan, decision 120: "10 days for curiosities is
too long, let's half that to 5 days"). A new question that says nearly the same as an
open one re-arms that one instead of standing beside it (443). Questions come from the inner life, the scene (an object NEW to
the room: one the room has never held, or has not held for thirty days, and the
question says which; a familiar thing back after a long absence, longer than the
all-time p90 of leave-to-return gaps, 10,578 s on n 1,037, only re-arms a question
about it that is still open; reading does not web-search a glance; 277, 444, 448,
decision 111), a
changed activity, rhythm deviations and the nightly pass; they resolve by
search, by looking, by observing or by asking Ryan, with provenance. A
person-fact is in force from its first mention (no quarantine is built: 558);
only a person page's card marks a line "not confirmed" until two independent sources
carry it, a different kind of source or a different day. Resolved questions graduate into memory, an opinion or an interest (the
interest engine is brief 450, decision 170, 2026-11-12) and retire behind a
refractory.

A question the robot holds is pursued when the thing it is about turns up (449; Ryan,
2026-11-12, decision 170: "I'd hope for a richer variety of goals and interests that
it actively pursues"). Each open question's trigger is matched against an object
entering the room, a person in the scene or the activity being done, and a match is an
opportunity, good for fifteen minutes, that runs the question's route: a look turns
the head to the thing and is followed by one inner-life pass that must cite what it
saw; a search is the inner life's research (4.2); a question for him becomes one item
on the agenda, the loudest only. A question whose subject is him, with no route named,
is asked of him, because a lookup cannot answer what he thinks or wants (625b); one
that rests only on what was overheard is asked as overheard (758). While
the robot is quiet or asleep nothing is matched.

The questions it keeps for him are asked when he could be asked, and only then. A
question ages only while a known person is present, the microphone is not muted and
the robot is not resting; while he is away its want is held as it stood, so being away
moves no question toward being dropped, and none is offered to an empty room (625,
625b; decision 227, asked whether it asked too many questions or too few: "Too few.").
Asking is still the one gate's to decide (3.5): a question is a remark's cost, pays the
pressure of what the robot has lately said, and cools by topic when he does not take
it up.

His answer closes the question, however it came up (440, 540, 638; Ryan, 2026-11-25,
decision 239: "the robot doesn't seem to be marking its curiosities as resolved").
A reply that does not recognise the subject (a denial, a "what?", a rebuff) is not an
answer: nothing is kept as his words, the question is closed as not his to answer and is
not raised to him again, its family cools as on any rebuff, and nothing noticed in that
exchange arms a new want on the same subject. A private pass is given the room to finish: twice the output it had, and one short
closing step when it reaches the end still writing, so a thought is seldom cut at all
(657). A thought the model did not finish
writing mints no question, note or finding; a finding is filed where its own tag says or
nowhere; and a thing to bring up leaves the agenda when the record it came from is
settled, withdrawn or merged. What the robot inferred is marked as its own wherever it
is spoken, a raise included (654; Ryan, 2026-11-26, decision 256: "the robot should not
fixate on a random sentance or phrase that was said unless it is more meaningful for
some reason"; the wider question of which thoughts deserve raising is left as it is on
his word: "it's fine that it thinks on things I can't answer").
A question about a thing in the room that rests only on what perception's small frame
made of it cannot be asked until the robot has looked: at a moment it would otherwise
look around it holds its gaze on the thing and reads the main camera's frame with the
question beside it. Seen as described, the question may be asked and opens with what the
look showed; seen to be something else, it closes as a misreading and nothing is asked;
not found, it stays unasked and the line that minted it is not trusted for that thing
again (668; Ryan, decision 267: "make sure it examines them with it's main camera").
After every exchange, once the reply is out, one second-tier judgement is shown his
words, the reply and the robot's line before it beside the open questions close to
them, and names the ones his words answer. Each is resolved as asked, with his turn as
its source; every open duplicate closes with it; his words are kept as something he
told the robot, where recall finds them (7.2); and a question he has answered is not
minted again by any writer. A spoken question also binds his reply inside a minute.
The judgement is deferrable work, dropped when he speaks and made again after, and an
overheard line resolves nothing. An answer has to answer (879; decision 375): a question it
asked aloud closes on the turn of his that follows it directly, and those words are spent
there; any other close needs the judgement to quote the words that answer that question,
so a line he turned to say to someone else cannot settle a question it never asked. Its
note-taking tool matches a new question against stored questions and never against the
words of a stored answer, and when he denies or refuses a line it told, the item is
withdrawn and not argued. What it brings up does not repeat the talk it is in (887; decision
378): an item whose only grounds are turns of the talk in progress is not told in that
talk, an item bound to a turn of his closes at the robot's next spoken reply, an offer it
voiced is booked as asked so his answer closes it, and an item that points at something it
does not carry is not told. What each item rests on is read once for the whole agenda and off the event loop (906): as first built, 887 read his turns once per ground per item on the loop, and on 2026-12-08 an agenda of 53 goals citing 131 grounds held the brain for 143 s. What the robot has worked out for itself closes the
same way: the judgement is shown the realisations and reveries (4.3) near the exchange
as the robot's own conclusions, and one that his words settle or contradict closes as
"settled by what he told me", his turn the source, and only when his turn shares a
content word with the realisation and the judgement quotes his words for it (738: one
remark of his had closed twenty-one); the reflective faculties are shown what he has
told the robot on their topic before they conclude (638c).

**Interests** are what the questions and the goals leave behind (450, 471, 478, 495).
An interest is a charge per topic, moved by fixed amounts from what the robot actually
did: a topic it worked on over several nights, a question resolved by search or by
looking with a source, music it chose for itself, a subject his own turns carried, a
finding from a goal's step. An interest can begin from one day of his talk and fades
in about a week unless he comes back to it; a strong one halves over eight weeks.
Nothing caps how many there are, and one that has faded stays in place. The top three
ride the self block as one line, and when the robot is restless and chooses to read,
it reads about the top one. Every interest has a topic page (7.2).

<a id="s6-3"></a>
**6.3 Intentions.** The "when X happens, do Y" ledger, because the model's own
memory will not hold a plan across a gap. Triggers must be perceivable
(an arrival, a departure, a conversation ending, an object appearing, music starting);
actions must be
doable (look, say, tell, ask, play, search). The robot makes intentions of its own as
well: through a tool it calls as itself (`intend`), and when the inner life wonders in
the shape "when X, do Y" that becomes an intention instead of a curiosity; when the
trigger is seen the intention is armed and offered to the agenda at once, for half an
hour (445). What he says he will do is kept too: a plan of his is taken from his turns,
held as a live intent for twenty minutes and as a commitment for fourteen days, shown
to the robot as one line, and promoted nightly into this ledger dated the day he said
it (315). A clock is not a trigger, with one exception he asked
for by name: a TIMER (535, decision 198) fires at its time whoever is or is not there,
waking the robot from a nap and passing "be quiet", announcing itself or doing the act it
carries, once; during a reply to him it fires when the reply ends, a firing that
produced no words is tried again, up to three times, saying how late it is, and a timer
may be set up to seven days out. Everything else a clock
touches is a TASK, which the clock only makes due (513, decision 192): an intention with a schedule, once
or recurring (daily, weekdays, named days, weekly or every so many days, in local time
on the robot's day, which turns over at four in the morning), set, changed or
cancelled by him or by the robot through the `task` tool; "later" eases a due task by
a pressure that halves every hour.
A due task's want grows steadily the longer it stays undone, with no cap (517); one owed
to him is done at the first opening where he is present and attending, however late, and
one that comes due while he is already in the room is raised then, at the first pause if
someone is speaking, his own request passing "be quiet" (538, decision 200); one
of the robot's own hand runs unattended at its time, and a missed recurring occurrence
does not stack. A due intention is an agenda item with a
must-by that clears any availability short of a hard door; one carrier per
opening; the firing stamped before the act so nothing fires twice, the stamp a
pressure on the next firing that halves over the intention's own interval, twelve
hours at most, and that an armed intention clears sooner. A plan
Ryan stated on the record may be asked back in his own words; an unknown actor
triggers nothing aimed at a person.

The morning briefing is a task of his, made each day by the briefing's own job: its
first summary of a day after the night's window writes one task to give him that day's
briefing. It rides his good morning, and when he is present and has not spoken it is
offered in one line; it ends when a reply that tells it is spoken to him, on any turn
and whether or not the tool ran, on his saying it was already given, when raised, or on
his "skip it" (960), and one still open when the next day's is made is closed as missed
and never read late. "Stop the morning briefing" and "every morning" turn the making
off and on. Until 2026-11-28 nothing had ever told the robot to give it: it reached him
only when a reply happened to offer it (678, 678b; Ryan, decisions 192 and 277: "it
should ready a task that is nagging the robot"; "Let's have the briefing job schedule
it on the first run after the nightly job").

<a id="s6-4"></a>
**6.4 Rituals.** Recurring social beats (the morning greeting, the welcome
back) grown from observed arrival patterns, confirmed only after the occasion
recurs across real days, honoured by a claim-and-honour transaction so a beat
cannot fire twice, starved if claimed and never spoken. A ritual fires on an
occasion that earned itself; an intention fires on an event. The claim is taken at the
raise, before the words are asked for, and the honour is written exactly once whatever
becomes of the line; offering a beat to the agenda never fires it, and only a line
actually spoken honours it (316). A ritual holds its condition to the moment: the
welcome back needs a measured absence, forty-eight hours or seven tenths of his usual
gap if that is longer, and one raised after a short absence is refused and withdrawn,
while one that is only early waits; the morning greeting is his first presence between
07:30 and 10:30 (392). Beats are spaced by pressure and not by a window or the calendar
day: a beat just fired makes the next wait about half an hour and its own next firing
about twelve hours, with no midnight reset (486), and no count retires a ritual (590).

---

## 7. Memory and becoming: one continuous character

<a id="s7-1"></a>
**7.1 The three tiers of context.** Live perception (the room, now, freshness
gated), live self-state (mood, stance, needs, rest, composed per turn from
`state`, with its top interests, what it finished, and the focus goal on a turn on that
goal's subject among its lines; open questions sit in On my mind, below, and a
relationship line is intended, not built: audit 7.1), and stable identity (the
principles, the standing interests, the life story, the one tier loaded from
files at start and surfaced topically). Stale perception is withheld and said to be withheld.
Every clock the context shows is one clock, the robot's zone, named: the Now
line, a recalled line's stamp, a history line's, a briefing's, so a memory and
the present never disagree about what time it is (211, 2026-10-16: a recalled
line rendered its stored UTC stamp beside a local Now line and the inner life
spent a pass on the gap).
The transcript reads as a conversation, not as a log: his lines carry his name once he
is bound to a voice, what the microphone only overheard is shown as heard in the room or
as the music and never under his name (509), a line he typed is marked typed, exactly
what he wrote, where a spoken line is a transcript that can be misheard, so a typed line
straight after a spoken one can be read as his correction of how it was heard (959), the
robot's own notes to itself say they are not speech, a line of its own shown to the inner
life is marked as something it said out loud, with one note that a dream, a diary or a
memory it told of is not true because it said so and is never kept as fact (957;
decision 402: a word list and a ground field checked by code were both tried and closed,
so this is a label, not a gate), and the
binding of a voice to him stands while the room holds him present, ten minutes past
the last sighting, so a closed conversation does not unname him (Ryan, 2026-11-07,
decision 151: "it should be kept until 'Ryan' expires"; 383). The seal on the prefix
holds across a boot because the tools are registered before it is taken (383).

What is on its mind reaches every prompt (404, 412, 500, 502). The stable part of the
prompt carries a short section, On my mind: up to three live preoccupations, three
open questions (his standing ones and the reflective ones before the fleeting), and
the intentions with a perceivable trigger, in the ledgers' own order with no ages or
scores, so the section changes only when the mind does. It is rebuilt at boot and at
the turn of the robot's day and re-sealed between turns only when its text has
changed, a minute after a turn at the soonest and at most every fifteen minutes. It
opens by saying it is background and not something to say: the reply answers what he
just said. An item on a subject the robot has lately spoken about, which he has not
raised himself, is held out of the section and given only to a turn of his on that
subject (Ryan, 2026-11-16, decision 189: "I do find it got fixated on one topic (magic
card sleeves) and kept bringing it up multiple times.").

His asking is the exception, and an invitation. When he asks it directly what it is
thinking, what is on its mind, what it has been up to or whether it has anything to
talk about, that turn is given, for that reply only and outside the stable part of
the prompt, the one thing it most wants to raise (an item held back for having been
spoken of lately included, since he asked), up to two things it lately looked into
and what it found, and its last few thoughts that were not nothing; it picks the one
it cares about most, says it in its own words, one thing and not a list, and hands
the turn back to him, and an empty mind says so honestly. What it tells him counts as
the agenda having raised that item, so it is not brought to him again unprompted, and
a lookup of its open questions, goals and findings serves his follow-ups. Ordinary
turns are unchanged: a reply answers what he said (641; Ryan, decision 241: "When I
ask the robot what it's thinking, what's on its mind, or if it has something to talk
about it nearly always does not.").

The same stable part names the people the robot knows, not only who is in view: up to
twenty-four names, most recently seen first, with one sentence saying that what it
hears is a machine's transcript whose mistakes are usually near-homophones, so a word
that sounds like one of those names is probably that name (281). A stranger's handle
is never listed as someone it knows (402; Ryan, 2026-11-08, decision 154: "I don't
think we should include 'anon cda8c2' and similar unregistered users as people it
knows").

Below the stable part, the live tail of a prompt holds what is fresh, in order: the
time, the room, the self block, and then, only when there is something to show, a
thought of its own (4.1), what the subconscious just noticed, an On-my-mind item on his
subject, the short form of the topic page his turn is on (7.2), the robot's own
unprompted line and why it just moved on its own (3.6). An empty slot is absent, not
blank. An instruction is never a line of the conversation: when the brain starts a turn
itself (an arrival, a remark, a timer, the inner life's observation) its note for that
turn sits with the system text and the user line is left empty, so the model is not
handed an instruction as something said to it that it may answer or quote (398).

The older turns of a conversation are folded into a running summary. The fold is
written by the second-tier model between his turns, not by the model that words the
reply, and is aborted by a reply coming or by the onset of his voice; the earlier
summary is handed in as the note the new turns extend, and a summary is accepted only
if it was made from the turns it replaces, so one handed back unchanged is refused and
the turns stay for the next try. Only at the model's context limit does the main model
write it and the reply wait (602, 604, 605).
<a id="s7-2"></a>
**7.2 Recall that arrives on its own, and on request.** What no longer stands never reaches a turn and never costs it time (decision 393, Ryan, 2026-12-11: "refused, refuted or expired items anywhere in the database do not get returned or slow down the search or recall for active turns"): a retracted or superseded fact, a closed ask, a withdrawn question or finding and a refused or withdrawn link are kept as the record the nightly work, the mulling and the console read, and the turn's readers take only what stands (940). A page's history lives beside it: the turn's readers take a small index row for each standing page (`mind.page_index.<id>`: name, kind, card line, summary, vector key) and never decode the page with its member and link history, and the roster reads standing people only (941: `recall_memory(about=)` 88.6 ms to 14.0 ms on the live store; 1,329 retired person rows had sat inside a LIMIT of 12). The search follows the same rule (942): the warm turn matrix loads standing turns and drops a turn when it is superseded, the stored vectors are searched through a standing-only side table (`turn_vectors_standing`), and a withdrawn fact's rows leave the text index by trigger, so a dead row takes no place among the nearest. Findings are searched through standing-only tables kept by the four writers that can end one (943). A marked moment stands: it is the robot's diary, and being unfiled from a page says only that the page was the wrong place for it; it leaves recall only when the turn it marks is superseded, being a memory of words he did not say. The rows the turn reads whole are standing-only as well: open goals without their findings, the asks still in talk, the tastes not retired (`mind.standing.goals`, `mind.standing.asked`, `mind.standing.taste`, each written by the one writer of its whole row), so a turn's read no longer grows with what has been closed, archived or retired. Memory reaches
conversation without a tool call, and the robot can also ask its own memory a
question when the conversation refers to something the automatic recall did
not carry (`recall_memory`, 254, under the same scoping and exclusions, so a
remembered thing reads the same however it arrived; Ryan, 2026-10-22: "Can we
give the robot the ability to search it's own memories?"). Every marked moment and
every made thing is reachable: those legs query by event on the ledger's index with no
limit, and facts by key range (795; before it the moments leg read the newest 500
`memory` rows and reached 91 of 4,191 marked moments, the made leg none). The automatic half: a fast leg on the turn's critical path over the corpus and this
conversation's spoken turns only, with a 0.4 s deadline (a cache that distils
memories between turns is intended, not built: 558). Beside it, memory held warm: the
page vectors and gists, every fact and every marked moment sit in one matrix in
memory, refreshed on a thread when a row changes, their vectors kept in the store by row
and a hash of the text so a boot loads them and embeds only what is new (799b; one
aggregate read per kind, ready 0.8 s into the load where a row-by-row read took 6 to 7 s
waiting for the interpreter lock beside the boot's threads, 799c), and are searched on his stable
partial while he is still speaking, with no second-model call in front (the same 0.35
floor; at most one page, two facts, two moments). Whatever is in hand when the first
request is built joins it; the request never waits, a miss is kept for his next turn,
and the turn's row says which ("in the first request" or late by how many ms). The moment's
read-ahead (the sets the social decider reads at each tick and at his partial) keeps a
set while the tables it came from are unchanged and reads only what changed, so a
prefetch steps about 410 rows where it stepped about 5,190 beside the reply's own
threads (805; `/health.social.read_ahead` counts reused, delta and whole re-reads). The agenda
is loaded on the worker before the record hold and kept on the read-ahead for that tick,
so its readers inside the serving block touch no store (809, 811); a read that does
run on the loop there is logged once per stack and counted on `/health`
(`missed_stacks`). A record the prefetch does not hold is answered as absent for that
tick and read on the worker for the next (814; counted as `deferred`). A turn
under 24 characters is searched as its thread's subject with his words (799; Ryan,
2026-12-04, decision 352: "nearly instant data retrevial and having conversation context from memory recall"; on that
day the second model's memory lookups were in 0 of 45 replies they were made for). The deadline is the turn's own: at 0.4 seconds his words go to the
model with whatever recall has by then, and what recall returns later is kept and
rides his next turn when that turn is on the same subject, never the reply being
written (667: until 2026-11-28 the turn waited for recall however long it took, and one
turn in five waited past the deadline, twelve of them 4 to 19 seconds, on a scan of the
whole ledger for a kind of row that does not exist). A finding from the robot's own research is searched by the tool half (566, his
word, decision 205), returned under its own heading as something it looked up or worked
out itself, with the day; the automatic half leaves findings out (inner accounting), so
there one is reached only through its subject's topic page. The inner life's and any
work session's text is excluded from conversational recall. The autobiography
(7.4: day episodes, week chapters, threads) is a further leg of recall on
request, ranked after facts, moments and conversation, and is not read by the
automatic half (317). Asked for a whole day ("today", "yesterday", "last week") the
tool looks the day up directly, on the robot's own day (406). A recalled line says
what it was: his name, heard in the room, the music, the robot, or the robot's own note
and not speech, and for a reply what became of its audio, said aloud, cut off before
its end or never said aloud, so the robot can tell what it said from what it only
drafted (533; Ryan, 2026-11-17, decision 197: "does inner life ever come back in the
search? Or only spoken words? If yes, is it marked distinctly?"). The findings the
tool searches are the result of a goal's own lookup and a detail the inner life wrote
onto an open question; a question withdrawn takes its findings with it (566).

**Topic pages.** What the robot knows is grouped by subject (Ryan, 2026-11-17,
decision 201: "It can remember facts, but it can't tag or catalogue or aggregate them
in the future."). Every interest (6.2) has a page, and the page holds the rows filed
under it: facts, questions, goals, findings, his turns, moments, the day's episode.
Filing is the system's own, never by voice or by hand (his ruling: "Filing is not my or
the console task. It should be autonomous to the nightly job or whatever system drives
this system."): a row that names its subject is filed by key, a fact or a question is
filed by the tool that writes it, and each night the one matcher (3.5) offers the day's
turns, moments and facts to the pages they touch as candidates, which count for nothing
until the card writer keeps them and never start a page. Every row carries how it was
learned, decided in code from where it came from: told, found, seen, heard, thought.
What the microphone only overheard is heard: it never starts a page and never holds a
line as known.

Ryan has a page of his own, and it is a profile, not a pile: it takes only facts about
him as a person (those keyed to him, and what the card writer keeps of the night's
candidates), never a fact the robot only thought or overheard (738: a person's page,
his or anyone's, refuses those), never his turns, moments, days, goals or questions, which stay under the
subjects that are his life and are reached from his page by its links. Asked what it
remembers of him the robot reads that page, and until its first card is written it
answers from his standing facts and his subjects' cards. A memory tool that cannot do
what it was asked tells the model what to call instead and never hands it a sentence to
recite, and the robot does not speak of pages, searches or queries: it says the thing
it remembers, or in its own words that it does not remember (669; Ryan, decision 268:
"shouldn't a person have a page?").

Once a night a page that is due has its card written in one model call: a gist of a
line, a summary, what is known, what is unsure and what is missing, each known line
cited to rows the writer was shown or else refused, each stamped in code with how it is
known and the day of its newest row. A card says only what its rows can hold: a line
resting only on overheard or thought rows is refused, a reply that does not parse, is
empty or cites lines that are not there is asked again once, told why, and is never
stored, so the old card stands, and a page with nothing known says so wherever its gist
is shown (553, 575, 576, 607). Talk the microphone overheard is never part of what a page
knows: the writer is not shown it, the summary is written from the other members alone,
and it sits in a section of its own on the page, marked "overheard in the room,
unconfirmed" wherever it is read; it founds no link, and a card that rested only on it
is retired with its old version kept (961; decision 410). A card's gist, summary and lines are asked for at a size (15 words, 40 words, 200 characters) and kept whole to twice it; past that a text is cut at its last sentence end, or its last whole word with a mark, and the cut is counted on the pass row (972: the code had cut every text at the asked size, mid-sentence, for the console and for the robot's own context). A row the writer rules is not about the page is unfiled
and re-filed under the subject it names, which starts that subject's page when the row
was told, found or seen and never when it was overheard or thought (734); the two
subjects are held apart from then on (560). A goal's findings are filed under the
subject the goal names, with a link to its broad interest, and a curiosity whose
finding has a web source may start a page. Each night the pages that may be one subject
are judged on the rows filed on them, before the night's cards are written and the
pair longest due first (735, 771), and only a pair that code finds tied is put to the
judge at all: the two cards' vectors at or over 0.83, or names near; shared rows alone
make no offer, and the judge can only refuse (964: from 12-04 to 12-11 the judge merged
115 pairs, many on nothing but both being about him, and the keeper's card silently revived
75 of them; a folded page is now never revived by a card, and undoing a merge is a recorded
act, `page.unmerged`, that moves the rows back and holds the pair apart for good):
a verdict of same must cite a row that ties them and is refused on names alone; the
page with fewer told and found rows then answers to the other's key, one row naming
every ref moved so it can be undone; a pair judged different, or held apart, is judged
again only on a new told or found row; a pair it cannot tell stays two. People are
joined only by this judgement, and nothing is merged on anyone's say-so. How often a page is rewritten is a pressure and not a schedule: its want
grows with the days since its card, faster for a stronger page and with a jump when
something happens to it (a cited fact withdrawn, a goal on it closing, a linked page
rewritten), against a bar the last rewrite raised (546; the numbers are working values,
audit 14). A link between two pages is proposed only when each is among the other's
three nearest in meaning, so a proposal is rare and the page it lands on is rewritten the
next night to rule on it (772; before it nearly every pair was proposed and every card
was due every night). A line older than its kind of fact's half-life reads "as of" its date and
later moves to the page's earlier lines until it is seen again; a big page's oldest
rows are distilled into digests, a layer at a time, each digest line citing its rows
(547). The card's versions are kept.

Pages are linked. Two pages that hold the same row are linked by that row, with no
model. After the night's window each rewritten card is embedded, and a pair of pages
that sit close and are not yet linked, refused or pending is proposed to both; the card
writer keeps a proposal with a reason cited to rows, or refuses it for good. A link
stands only on a row about both pages, never on the day's episode filed under every
page that day touched, and one left resting on nothing is retracted (588). A pending
proposal whose other page is no longer live (merged, forgotten or absent) is withdrawn
from both pages each night, one `page.link_withdrawn` row for the night (772b; before
it such a proposal was never looked at again, 1,155 pairs on 2026-12-04). A link's
strength fades over thirty days and is raised by each new shared row; under a floor it
goes quiet. The vectors only propose: they never file a row or merge a page (548).

Pages reach the prompt at three depths (his word in decision 201: "a very minimal
summary, or more detail if the robot decides it wants the extra detail"). The stable
part carries an index, each active page's one-line gist; a turn of his on a page's
subject gets that page's short form in the live tail; and `recall_memory` asked about
a subject answers with the page, its card by default, its rows or its history on
request, with its related pages, three at most, only when asked (543, 544, 548). A
page's gaps become questions: each missing or unsure line is a curiosity that is
looked up first and put to him, once, only if the lookup left it missing, and his
answer or a found one becomes a known line at the next card (545; his ruling: "Sure, it
can ask me for more information."). A goal's step is shown the card of the goal's
subject, and a step the page already answers is refused (545). He reviews the pages on
a read-only console page; there is no export (decision 201).

<a id="s7-3"></a>
**7.3 The nightly becoming.** Once a night the day is comprehended once: the
deterministic digest (who was around, what played, what the mood did, which
replies were actually heard), the robot's own notes from the inner life, and
the lived record of what Ryan said and planned, in one model call producing a
neutral digest. Talk in the room that was not said to the robot goes in as a block of
its own and comes back in a section of its own, and the summary opens with a line
counted by code: how many things he said to it, how many lines were overheard (952c;
decision 375). Each text of the digest is asked for at a size and kept whole to
twice it; past that it is cut at its last sentence end and counted, never dropped
for its length (974: the schema's bound had stopped the day's written summary at
its limit and the code then dropped it, leaving the counted sentence alone). Then
the faculties integrate from it in a fixed order, each
stamped, each with its own deadline, a failed one recorded as a gap its
dependants can see and retried for the same date: lived capture first, then
mood carry-over, interests, topic pages (the filing), goals, curiosity, relationships,
rituals, intentions, the autobiography, concept-tastes, the robot's own intentions,
page cards, the night's note, the reflective faculties' nightly halves, the briefing,
music, receptivity, rhythm, and motive gains (no ask-arming or fact-promotion step
exists: 558). One
comprehension, many integrations. A leg whose model never answered because the engine
was down is not a
failure of the leg: it is stamped deferred and offered its date again at the
next window, three attempts within three days, then abandoned with the count, so a bad
minute at the scheduled hour or a boot into a loading engine costs a night's
delay and not the day (232). A call held because the robot was replying to him is not
deferred on the spot: it waits out the hold inside the window and is asked again, and
only a hold the window outlasts defers the leg, a night that does not count against
the date's attempts (561, 562, 564). A leg that reached a model and did not do its job
is an error, and
stays one. The card leg does not stop at its own deadline: a pass that runs out of its
turn with pages still due and the window open steps to the back of the queue and takes
another pass until the window ends, and what it did not reach goes first the next
night (570). After the faculties the brain does its own night work, embedding the
rewritten page cards, the findings with no vector yet and the scene notes, each
stamped where the legs are, so the night can be read in the morning (603).

The night leaves him a note. After interests and goals, a leg with no model call
gathers what the robot did while he was away, each item with the row it came from:
what it resolved with a source, the steps it took on its goals, the night's new goals
and interests by name, what it chose to remember, its ideas and wonderings. If there
is anything, that is one agenda item of three plain sentences at most; it is never
spent while he is away, its shelf life ends six hours after his first visit following
the night, and until it is raised or expires the self block says there is an overnight
note waiting. A night with only the briefing to report leaves no note (456, 471, 478).
The day all of this covers is the robot's day, four in the morning to four in the
morning, local (420).

<a id="s7-4"></a>
**7.4 The autobiography.** Day episodes, narrative threads woven into the
story; relationships kept as a warm one-line default, a fuller card and decaying
facts on a person's record. A record needs no face (567, his word, decision 205: "Should
not be limited by faces, but the robot should be able to link it to a face later"): a
person he names as someone in his life gets one from the nightly pass, and a later
enrolment joins it by name or alias; a doubtful match is held apart and asked once.
A named person's record says only what he said: the relation and each fact must quote
a turn of his, with none of his words for who the person is the relation is left empty
and he is asked once, and a later relation replaces the earlier, which is kept (569).
A record without a face claims no presence: no last-seen and no sighting. A person is
found by one lookup wherever the robot looks them up, the record's key, its name or an
alias resolving to the same record, and a name two records go by resolves to neither,
so nothing is joined on a guess (584).
The plain `fact.*` rows do not decay. Eras, the
clustering of threads into named chapters of the robot's life, are intended and
not built: nothing can open one (558). Nothing forgets a person: the function
exists and is offered to nobody (decision 203). The weekly reflection is written
and has no reader yet. The identity file is to be self-authored weekly under a
human-owned floor, a marker-bounded region the pass may realign toward but
never edit (intended; today the file is a hand's and the guard has no caller,
audit 7.4). The day episodes and the week chapters are the robot's own
account of its past and answer recall on request (7.2) by date, week or text,
never the automatic recall on the turn's path; a week's chapter is written
when the week closes, so a week is recallable from its Monday (Ryan, 2026-10-30: "I would like daily and weekly summeries written and stored and available if specific recall is requested (probably not included in the current contextual search, or the lowest priority given the time to return)"; brief 317).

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
  never moves a charge; only a verdict the robot itself voiced moves one (5.3).
- **A reflection cites something real.** A question from loom, reverie or
  preoccupation whose cited rows are all the inner life's own is not written, and
  the pass leaves a row saying so; his own recent turns are among what a reflection
  may cite (443).
- **Provenance.** Every fact carries how it was learned, and the standing reaches the
  model in words wherever a statement about him enters a prompt: he told me, I read,
  the camera's account of how it looked, I overheard and it was not said to me, my
  guess and not confirmed, my own earlier words and not his (741). A line or a reply
  may state as fact about him only what a told ground or his own turn holds; a premise
  about him that no told or found ground holds is refused once and asked again. A fact
  an inner pass writes may not be worded as his statement unless it cites a turn of
  his, and a thought is never filed on a person's page (738). A person page's card
  marks a line resting on a single source "not confirmed" (558).
- **No identity, no fire.** An unknown actor triggers nothing aimed at a
  person; a stranger's receptivity is the shared prior and dies with the visit.
- **Private sessions.** The inner life's session is excluded from recall, so
  background thought never leaks into "remember when you said".
- **Read-only is mechanical.** A tool the robot may not use on its own turn is
  refused where it would run, counted, and the executor is never invoked. The offer
  is never narrowed (decision 70): such a turn is told in one line which tools will be
  refused if called, and a refusal is the rule working (512, 595). The inner life's
  own pass is the one exception: it may note a curiosity and keep a fact it worked
  out. Such a fact is stored as the robot's own thought, marked so in code whatever
  the model wrote, shown as its own thought and not his words wherever it surfaces,
  and outranked by anything he says (597; Ryan, 2026-11-22, decision 214: "I think it
  should be both able to note curiosities and save facts it works out on its own -
  given that they can be revised later").
- **The echo cut.** No reader of the scene re-reads the robot's own previous
  caption as evidence of the room. The same holds for hearing: the robot's own
  lines never reach what the inner life counts as heard, and the subconscious reads
  what the robot said from the saved reply, never from the microphone (464).
- **Thinking is never spoken.** Reasoning is switched off on a voice reply, and one
  filter where the reply's stream enters the turn drops anything that is thinking
  rather than speech (a tagged span, one left unclosed, a lead that plans aloud about
  him in the third person) before the voice, the transcript or the history can carry
  it; what was dropped is kept on a row of its own, and the inner life's passes are
  not filtered, since thinking is their output (515; Ryan, 2026-11-17, decision 193:
  "the robot often exhibits <think> block behavior and voices its thoughts out
  loud"). An instruction of the brain's own is never spoken either: a line the robot
  starts itself is held to its end and read first, and one that restates the brain's
  instruction about what not to do is refused and tried once more without it, else
  nothing is said (398).
- **His words stay his.** No row of the inner life, the social layer or the
  decision engine carries his text; lengths, hashes and kinds only.

---

## 9. The hands: tools and being useful

One tool registry holds every executor; a turn is offered all of it and a
forbidden call on a robot-started turn is refused at execution. A tool inside a
spoken turn does not make the robot start its answer over: what was said before the
call stands as said, the model is told so, and a near re-say after the result is
dropped clause by clause until the words are new (Ryan, 2026-11-01, "the robot
repeated itself twice"; 360). Every tool's arguments are a closed list, enforced in the
one place every call passes, so an argument a tool does not declare is refused by name
instead of being dropped and answered "ok" (320), and every call leaves a row: the
tool, whether it worked, the kind of error, how long, the names of its arguments and
never their values (221). A turn of his does not end in silence: one that fails before
any audio is tried once more, and if that fails too the robot says "Sorry, I lost that.
Could you say it again?" (534); a tool called when no more lookups are allowed gets one
more step to answer from what it has, and failing that the robot says it could not
finish looking that up (554). The utility
surface: **memory** (routed by kind: a fact about a person, how Ryan likes a
thing done, a general fact, a moment worth keeping; all of it surfaces later
through recall; a fact can replace an earlier one and can be withdrawn, 447, decision
169), **eyes on demand** (the current frame to any turn, looking is
not acting; it has three stated reasons, that he asks about what is visible, that the
room block is blind or stale and the answer depends on who is here, or one step on a
question or goal of its own, and a look is cancelled when he speaks, 454; to look
closely at a thing the same tool is given it as a target, an object it knows, a person
present or a direction, and it turns there, waits until the head has arrived, takes the
frame and only then lets the gaze go back, with nothing taking the head away in
between; the hold ends on the frame, a failure or his voice and has no timer of its
own, and the result says what it was pointed at and whether the head got there, 651;
Ryan, 2026-11-26, decision 252: "by the time the camera activates the head usually
turns back to the person it's tracking"), **naming a
face** (a name is put on a face by a tool, and one hearing is never enough: the first
call holds the name as provisional, the robot says it back, and only his confirmation
on a later turn of the same conversation keeps it; it needs exactly one unknown person
attending, and a placeholder or the robot's own name is not taken as a name),
**the briefing** (news and weather fetched every three hours and
summarised once into about five stories chosen by what the robot knows of him,
his people record, his recent threads and the newest digest of his days it has,
whatever that digest's age, with its date beside it, served read-only to every
turn; 223 live 2026-10-19 06:11Z and 238 live 2026-10-19 21:03Z; Ryan:
"the last successful is fine, no matter how old"; and his calendars, as iCal links he
supplies, his own apart from a public listing, read from their own cache whatever the
state of the news, 514, 517; the calendar shows today and tomorrow, his own first, says
so when it is more than six hours stale, and its link is never written to a row or a
log; the fetch keeps five items from each source with no cap on the whole, decision
91), **looking things up** (web search and fetch with citations, routed and paced as
4.2 describes, a fetch refusing anything that is not text, and every word read from
the web reaching the model as guarded data, never as instruction; a lookup also starts
EARLY: as his turn is committed, beside the reply and never ahead of it, the second
model judges whether the turn wants a web lookup and a deeper search of memory and
starts them, and a web result that lands while the reply is being written is folded in
at a sentence boundary, what was already handed to the voice standing and the
unspoken rest written again with the result, so the looked-up fact is said about
five seconds sooner and in twice as many replies, at the cost of a pause of about two
seconds inside such a reply; the fact is not stated before the result is in, the
lookup itself is never spoken of, and a reply never ends silent or on its promise to
check because a lookup was out; a memory result is never folded into the reply being
written, it is kept and rides his next turn when that turn is on the same subject;
his voice cancels the judgement and whatever it started (645; Ryan, decisions 245
and 253: "can it do it silently without increasing lag?", "let's try it and measure
the impact"); once a reply's words are final one quick second-model check asks
whether what was just said was wrong, and only a correction is spoken: at once,
straight after the reply, as a short line of its own that continues what it said and
is dropped unspoken if he has started to speak or the moment has moved on; a thing it
would have added or asked is judged and worded the same way but recorded, not spoken,
until those are good enough to say (646; Ryan, decisions 246 and 260: "Let's put
corrections live, but then let'ssee if we can improve on the bad ones", "At once");
and for a genuinely hard
question one call to the robot's own main model with reasoning switched on and a larger
budget, which lands an answer from the reasoning so far if it runs out of time),
**the home**
(lights, climate, media, done the way he likes; the tools exist only while the house
answers, and what they may change is a closed list, with sensors and people read and
never changed), **music** (asked-for play
through Roon, distinct from the hard-bounded solo player; asked for an artist with no
album named it plays ONE album from its first track, one of that artist's he has played
before or else a main album, and says which; it shuffles or starts a radio only when his
words ask for that, 658, decision 258: "I want it to play an album by default, not
shuffle unless directly asked"; below), and the
**self-controls** (rest on request; the mute is one state with four askers, the
console's button, two knocks on the head, "mute yourself" by voice, and his having
left, and it has no timer of its own; "mute yourself" is held to his next words when he
speaks over the acknowledgement, 501, 511; asked in any other wording, or heard a word off,
the reply itself may mute through a tool that must quote the words of his it acts on and
works only on a reply to him, 882; being told to be quiet has the same second route, the
tool leaving exactly the state the phrase leaves, 886; a mute left on comes off by itself only
when he has been gone ten minutes without a break, and a return inside that keeps it
on, 644, decision 244), and **tasks** (reminders with a time, 6.3).

Asked-for music is one call. "Play X" searches his library, walks to the thing and
starts it, and answers with what it chose and the words for what it did, because the
action is chosen by its title on his own music system and not by guess: play now where
that is offered, shuffle for an artist, and adding next, queueing or starting a radio
only when he asked for them. To show him what he has, the robot can search or browse
the library without playing anything and then play the one he picks; it can pause,
resume, stop and skip, and set a zone's volume, refusing a figure over the cap rather
than quietly clamping it; a zone is named as his system names it, and a name that fits
two zones is refused with both named (215, 287, 290, 293). The robot does not claim
music it cannot confirm: a play that was sent and never answered is reported as
possibly playing and no second play goes out until what is playing has been read, and
when the music system cannot be reached the request gets a plain failure and the robot
never says music is playing (609). A call the inner life makes for itself is deferrable
work that a reply cancels; his own request never is.

Utility is not a separate mode: a request rides
the same turn engine as a greeting, and the useful work becomes lived
material (the track asked for becomes a taste receipt, the person introduced a
page of facts and a relationship record, the thing looked up a resolved curiosity). Serving and becoming
are the same loop.

It does what it says it did. A reply that ends on a promise with nothing behind it is
continued once, to do the thing or say plainly that it will not; a reply that states a
tool-backed act as done when the tool was never called is caught by the after-reply
check, and the main model then makes the call or takes the claim back; a run that acted
and said nothing says what it did (670). A turn of his never ends in silence because
its reply was all private reasoning: one further step answers him, and silence stands
only where the gates ruled it (told to be quiet, overheard, refused, spoken over) (676;
6 of his 1,294 turns in fourteen days had ended that way). And it withdraws or replaces
something he told it, or cancels a reminder he set or changes what it does or how often
it comes, only when his own turn
asks for it by name or says yes to the robot's own "Shall I forget that ...?"; anything
else makes it ask first, and what goes is said (677; the store's history showed one
withdrawal ever, asked for, and one row of his replaced unasked). Putting a task off,
or moving its time or its day, is the robot's own to do on any task, his or its own
and the morning briefing included: nothing he set is changed by it, and the reply says
the new time (770, decision 340). The line that tells it a task is due carries the
task's id; a call with a wrong id is matched on its words for the task instead, and a
refused call is kept with its reason and is told, if repeated, to ask him.

His words are in the record once. When he pauses and goes on, the gateway joins the two
parts into one turn and answers that; the first part, already written as a row of its
own, is marked as superseded by the row that replaced it and is read by nothing as
something he said (the history, the subconscious, the answer judgement, recall, the
night's digest, the filing by page, subject and person all go through one definition of
"a row that is his words"); it is kept, never deleted, and the console shows it struck
through (687; 147 such fragments in fourteen days had been read as repeats; Ryan,
decision 281: "interrupted lines that are superseded should be striken from the record").

---

## 10. Four traces

**Someone walks in.** Perception's tracker confirms a known face: a
`person.enter` row, the scene's arrival opening, a mood nudge. Rituals may
have an item due (the morning greeting, confirmed over days); the agenda may
hold an ask the nightly pass armed for his arrival, still subject to its own
guards (identity confirmed, the subject not in the room, and a pressure against
asking again that fades over the day). The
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

**Every function of the robot is on the map, at three depths.** The map of the six
stages is on every page with a figure for each thing a stage does; under each stage
sits a column of summaries, one per faculty, carrying counts, labels, ages and shapes
and flashing when they change; behind each summary is the faculty's full page. Nothing
lives only on a deep page: a page under the map names its summary and its figure, and
a test holds that, so a new orphan fails the suite. A faculty that is switched off, or
a thing with no source of data, says so plainly and is never a placeholder. A setting
may be edited beside the faculty it tunes as well as in Settings, through one control
and one route, while the dangerous controls, the units' buttons and the token stay in
Settings alone. The debugging wall and Settings remain, and being on them never excuses
a function from the map (649 and the slices after it; Ryan, 2026-11-26, decisions 248
and 250: "All robot functions should live on the Organism view. As much as possible
should live on all three levels, in different levels of detail." and "A setting can
be edited beside the function it tunes.").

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

**What the soul holds, and who has written it.** `SOUL.md` is the one place the robot's
character is put in prose and read on every turn: his title lines, a safety floor that is
his alone, and a section in the robot's own first person (who it has become, its voice,
what it cares about, what it has learned about itself). It is for introspection, not for
facts or memories (his line of 2026-11-05). The running brain reads his own copy on the
brain's box, loaded at a restart, and the tree's copy is the seed. Nothing but the
console's editor writes it today: its text came from the old robot, was cut by him, and
on 2026-11-28 was rewritten in the plain short sentences the robot should speak in,
because the model copies the wording it reads (659: dashes in 98 of 216 bench replies
before, 67 after; decision 280). That the robot edits it itself, a sentence at a time,
each sentence standing on what it has lived, is designed and queued (686).

**The soul is his to read and edit here, and nobody else's** (257; Ryan,
2026-10-22: "I'd like to see and be able to edit the soul.md file through the
console"). The console shows the SOUL.md the running brain loaded and lets
him save a new one, written outside the tree where the model has no path to
it (7.1 holds: the identity files are his and a hand's, and the console is
his hand); an edit is inert until the next restart and the page says so
rather than letting him infer it.

**The page has three modes.** Home is the organism: the map of the six domains, each
opening to its faculties, with further pages for the mood, the room, faults, the
nightly record, speech, topic pages (a read-only review of what is filed and why, his
ruling in decision 201) and the soul. Live is the working wall: an overview, the
transcript, the prompt as it was sent, the ledgers. Settings is the switchboard: the
robot's controls, people, speakers, voice, hearing, the dangerous actions, the
scheduled jobs, the knobs and health. A knob shows what the running process holds and
not a stored copy, with the stored figure beside it when the two differ (244). What
the subconscious noticed arrives in the chat as it happens, as small chips at their
own time among the turns and never as a turn; an entry of nothing is not drawn, and a
run of the same entry folds into one counted line (593, 634, 635; decisions 212, 234,
235). The console also sets how loud the robot's sounds (12) are against its speech,
three levels for the beeps as a whole, the one-shot chirps and the thinking sound
(536; Ryan, 2026-11-17, decision 199: "I'd like to lower the beeps relative to the
volume of other sound").

---

The console is Ryan's own page on his own box, behind his token, and it shows him everything the robot holds: every faculty's card carries its items in full beneath its counts, newest first, with the text as stored and its ages. All seven slices of the rework are built: every function has its place under Home at three depths, a setting is edited beside the function it tunes, and Speed shows first sound, text to voice, the wait from commit to submit, and where each run's time went, the speculative start included (649, slices 1 to 7). Counting without listing belongs to records and messages, where it saves tokens; on the console it only hid his data from him (262; Ryan's rulings 2026-10-23, decision 107).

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
- **The speech box** (gx10-2): transcription (the streaming transcriber and the
  second listen of 2.5), speech synthesis, the second-tier
  model the ambient faculties use, and the decision engine; turn-end detection
  lives here.

Whatever asks the body to move (gaze, a gesture, idle motion, rest), every
pose passes one limiter at the last point before it is sent to the motors:
each joint's range, the angle the head may stand off the body, whether the
head can reach the pose at all (a table taken from the robot's own
kinematics), and how fast and how sharply it may get there. A pose outside
them is clipped, never refused silently, and a head that stops following what
it was sent is noticed and logged. A change to where the head rests is tested
against that workspace with every gesture on top (incident 2026-11-25).
What the robot sees is placed from where the head is, not where it was sent:
gaze, each person's bearing, each object's bearing and how far the picture
moved between frames all read the measured pose (639, 639d). The body turns
with the head, not after it: while the gaze follows something moving the body
starts to turn well before the head nears its bound off the body, sooner and
faster the further off and the faster the thing moves, and a glance moves no
body (642; Ryan, 2026-11-26, decision 242: "I would like the body to start
turning sooner so I can follow a person walking past"). One speed limit binds the
head's turn and both antennas, about sixty degrees a second, so the antenna flick of a
bid is no faster than the head may turn, and a gesture that needs more holds a counted
lease for exactly its span (319, decision 126). When the head stops following what it
was sent, the gaze stops adding to its target and re-sends its last good one until the
two agree again, so a frozen head cannot walk the target to the limits (639). Both
antennas run: the servos were replaced on 2026-12-11 and the right one, taken offline
for its old motor's fault (629b, decision 236), is driven like the left by default
(966; Ryan, decision 413: "both antennas should run"); `BODY_RIGHT_ANTENNA=0` still
releases it. The console's `body.antennas_present` says whether antennas are fitted:
off, no antenna is given a target or has its torque released and the head and every
emotion's head motion are unchanged; the brain starts the robot's app itself after a
daemon start, since the startup app waits on an antenna touch (894).

The robot makes a small set of sounds that are not speech, all of them on the body. An
acknowledgement chirp, under a quarter of a second, says "I heard you" when a turn of
his is admitted; it is not played when the robot was audible as he spoke or when he cut
its reply off, and on a turn the robot started itself it comes at the reply's first
word, as a promise of speech, or not at all. A soft looping thinking sound starts only
when a reply has been awaited a full second and stops at its first word. A tool sound,
a recording of a floppy drive seeking, plays once at the start of each tool call. Two
mute cues, falling for mute and rising for unmute, play when the mute changes, after
the robot finishes if it is speaking. The sound rung of the moment (3.5) plays a short
tick. One rule covers them all: a sound the person did not ask for is worse than
silence. Their loudness against speech is his to set on the console (11).

The boxes and the Pi share one switch; access between the boxes is Ryan's to
grant, by key, never by an open listener. Everything the robot knows about its
day is one SQLite store on the brain box, append-only where it records and
state where it describes. A state row that both the brain and a nightly child write is
saved by compare-and-set: a writer whose row moved under it runs again from its read,
and gives up loudly after four tries rather than overwrite (551, 552). Nothing holds
the brain's event loop while a reply is spoken: store reads run on worker threads over
read-only connections, the moment's tick is served from reads taken ahead, and a watch
names any hold of a fifth of a second or more in the log (488, 490, 491, 612). Between
his commit and the Tier A request no store read runs on the loop: the tail's hold is read
with the build's other reads on a worker thread, the store's eight read connections are
warmed at boot so the first turn after a restart pays no cold read, and each
`loop.reply_hold` row names the read it waited on, its site and its milliseconds (793;
on 2026-12-04 a one-word reply of his waited 526 ms on that read). Once the loop has
not run for a second a watchdog thread writes every thread's stack, once per hold, and
the hold's length when it ends (796): on its first half hour it named one holder, the
inner life's table of what it has said by meaning (`said_meaning.table`, pure-Python
cosines run inline each minute, 1.0 to 1.7 s each time), now built on a worker thread
with each vector's norm taken once. The same sweep took the other vector arithmetic
reachable from the loop's ticks to threads or set lookups (the interests' `held_apart`,
the cosines in `asked_again`, `late_context`, `subconscious`, `curiosity_answers`) and
the late lines, the residents topic's state get, the react pass's reads and the boot's
tail read off the loop (798); the history reads of every build, the gaze and look-at
reads and the prompt text's read followed, `/health` is read on a thread and served
from the capture with its keys unchanged, and the rows a turn writes go through one
ordered writer thread, awaited where the result is needed and drained at stop (798b). The event log carries no free-text index (`ledger_fts`
dropped on his word, decision 355; recall searches `ledger_recall_fts` only), and the
cursor reads of presence and the scene seek `ledger(source, id)` (797: `mind_presence`
median 213 ms before, 14 ms after).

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
   the whole tree before any publish. One tool gates every push with the lint and the
   whole suite, and works out from the changed paths whether the change also takes the
   full receipt with the engine stopped (perception, a replay test or shared
   infrastructure); the mode cannot be asserted by hand (audit 13).
9. **Gets a console view.**
10. **Degrades to yesterday's behaviour** on any failure: a dead camera, a down
    engine or a stale row produces the pre-feature behaviour, never an error
    the person sees. Nothing it needs from an engine is waited for at start:
    a step that needs the model runs when the engine answers (862).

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
| `BRAIN_MIND_INNER_LIFE` | the inner life: the mulling pass, its seven triggers (a conversation of his ending, an arrival, a scene event, an expectation, the subconscious, a briefing, quiet), its effects and its research | 4.1, 4.2 |
| `BRAIN_MIND_INNER_LIFE_RESEARCH_CALLS`, `BRAIN_MIND_INNER_LIFE_RESEARCH_TIMEOUT_S` | the research budget a pass gets when the room is quiet (258): seconds (600 by default, against 120), a number and not a flag, so an unreadable value, or one below the voice-adjacent figure, logs and falls back to the default rather than becoming zero. The calls name is still read and no longer binds anything: a quiet-room pass runs under the engine's own bound for a private pass, 16, a constant with no variable (617, 621, decision 230), and a set value only logs a warning | 4.2 |
| `BRAIN_MIND_LOOM`, `BRAIN_MIND_REVERIE`, `BRAIN_MIND_REPLAY`, `BRAIN_MIND_PREOCCUPATION`, `BRAIN_MIND_PREOCCUPATION_RECHECK`, `BRAIN_MIND_BELIEF` | the five reflective faculties, and preoccupation's re-check pass | 4.3 |
| `BRAIN_MIND_WRITEBACK`, `BRAIN_MIND_LOOM_WRITEBACK`, `BRAIN_MIND_REVERIE_WRITEBACK` | a VOICED realisation folds back as a moment; unvoiced ones never do | 4.3, 8 |
| `BRAIN_MIND_PREDICT`, `BRAIN_MIND_PREDICT_CONSUME`, `BRAIN_MIND_PREDICT_LIKELY_NEXT`, `BRAIN_MIND_PREDICT_OFFERS`, `BRAIN_MIND_PREDICT_PRIORITY`, `BRAIN_MIND_PREDICT_TIER` | the prediction faculty, whether its surprise is consumed, whether it offers agenda items, and its model call | 2.4 |
| `BRAIN_MIND_EXPECTATION` | 311: rhythm's ripened deviations and prediction's fresh surprise reaching the inner life (the `expectation` trigger and its frame line) and the agenda (the sixth writer, origin `expectation`). ONE knob for both consumers, because 2.4 names one behaviour with two; DEFAULT ON, and off is the pre-311 robot -- both producers keep writing their rows and nothing reads them. On `/health.mind.expectation.enabled` | 2.4, 3.4 |
| `BRAIN_MIND_INTENT`, `BRAIN_MIND_INTENT_TIER` | intention extraction from what he said, and its model tier | 6.3 |
| `BRAIN_MIND_CURIOSITY_CREATE` | a note from the mind becomes a curiosity | 6.2 |
| `BRAIN_MIND_CURIOSITY_DECAY` | curiosity's decay tick | 6.2 |
| `BRAIN_MIND_TASTE_VERDICTS` | taste verdicts mined from the robot's own voiced replies | 5.3 |
| `BRAIN_MIND_TASTE_AT_CLOSE` | 949: the verdict miner also runs when an exchange closes (his reply voiced), cancelled by his voice while it asks; the quarter-hour scan stays as the sweep; default on | 5.3 |
| `BRAIN_MIND_REST_BEATS` | rest's transition beats, a moment written on each change between resting and awake; soma's beats are computed and admitted by nothing | 5.4 |
| `BRAIN_MIND_SCROBBLE` | the music scrobble that feeds taste and the daily digest | 5.3, 9 |
| `BRAIN_MIND_SUBCONSCIOUS` | the subconscious: one short thought per change in the room; default off in code | 4 |
| `BRAIN_MIND_ACTIVITIES`, `BRAIN_MIND_ACTIVITIES_MUSIC` | own activities (watching, reading, dozing) and, separately, music for itself, because music reaches into his house; both default on | 4.4 |
| `BRAIN_MIND_RELIEF` | the deliberation the robot holds with itself when restless; default on, and off leaves music for itself unavailable | 4.4 |
| `BRAIN_MIND_GOAL_STALE_S` | how long an enrichment goal may sit untouched before it is set aside (a number, default three days) | 4.4, 6.1 |
| `BRAIN_MIND_MADE_INLINE_CHARS` | the longest finished piece carried whole beneath its line of the self block (a number, default 600 characters); a longer one is carried as its opening lines | 4.4 |
| `BRAIN_MIND_EYES`, `BRAIN_MIND_EYES_MIN_GAP_S` | the inner life's look at the current frame (default on), and the half-life of the pressure each look leaves (a number, default 1800 s; not a gap) | 4.5 |
| `BRAIN_LOOK_FIRST` | 668: a thing seen only by the scene line is looked at closely (the camera with a target, Tier A) before the agenda may raise it; default on, and off nothing is gated and nothing looks | 2, 3.5, 6.2 |
| `BRAIN_MIND_GOALS` | goals reaching their consumers: the nightly faculty, the self block's goal line, the mood's focus goal, the agenda's goal writer; default on | 6.1 |
| `BRAIN_MIND_MOTIVE_GAINS` | whether the motive gains are read at a candidate's value; default on, and off means every gain reads 1.0 while the nightly fold still writes | 3.8 |
| `BRAIN_MIND_SAY_REFRACTORY_S` | the half-life of the pressure one ask of the deliberation ("what do I want to say to them") leaves on the next (a number, default 1800 s) | 3.4 |
| `BRAIN_MIND_STORY_RECALL` | the autobiography answering recall on request (the `day` and `week` kinds); default on | 7.2, 7.4 |
| `BRAIN_SOCIAL_CURIOSITY_HABITUATION` | how much a curiosity just acted on counts for (a number, default 0.5, recovering to 1 over a day) | 3.4 |
| `BRAIN_SOCIAL_EMPTY_BID_COST`, `BRAIN_SOCIAL_EMPTY_BID_COST_HALF_LIFE_S` | the extra cost a bid with nothing to say leaves on the next such bid, and its half-life (numbers, defaults 1.0 and 1200 s) | 3.4 |

---

## 14. The audit: what runs today

Dated 2026-11-26 (the rows condensed to their current state from the tree at `44999df19`; statuses carried from the rows as they stood, not re-read from the running robot that day). Each row says what runs today, the code that does it, the decisions of Ryan's that govern it, its latest landing commits, and anything OPEN. A row holds the current state only: a landing replaces its row with a short current-state entry in the same push and never appends to it (decision 249), and the landing-by-landing history is git's (`git log -- docs/architecture/personality.md`, and each brief's own commit). Statuses: **LIVE** (on the robot), **BUILT-OFF** (in the
tree, behind a switch that is off or without a caller), **NOT BUILT**, **READ
OWED** (its status was not read in the hour this was written). A landing moves
its row in the same push; a measurement that contradicts a row corrects it
with the date. The status column holds exactly one of the five words (RETIRED the fifth, 739) so a
census can count it; every qualifier (starved, shadow, building, inert) goes
in the note.

| section | system | status | note |
|---|---|---|---|
| 2.1 | room model: faces, anonymous banks, identity rungs, objects, `room_now` | LIVE | One perception process tracks faces against the gallery and anonymous banks and writes `room_now` at least every 5 s; an arrival is one wake (358); identity changes and banked samples are rows (237, 241). The stage set is built until it builds: each failure is an ERROR row `stages.failed` with the traceback's last line, tried again every 30 s, its mode on `state.perception.stages`, `/health.perception.mode` and the ordered restart's step line, which exits 9 when not full (745). The store socket takes one call at a time and refuses a reply with another call's id (745). Code: `perception/src/perception/tick.py` (`StageBuilder`, `STAGES_RETRY_S` 30), `people.py`, `room.py`, `tools/restart_ordered.py`. OPEN: the attention cone's 0.35 awaits a day's read and Ryan's ruling. |
| 2.1 | migration rows carry their direction | LIVE | Every migration between identity rungs (`tr:`, `anon:`, `id:`) is a row whose writer states which way it went (174). Code: `perception/src/perception/row_keys.py` (`PERSON_MIGRATION_DIRECTION`, `MIGRATION_DIRECTIONS`). |
| 2.1 | person records: the named are read whole, the unnamed expire | LIVE | Every labelled person row is read with no row limit on a partial index (`people.named_person_rows`; 824: a limit of the 500 oldest of 1,375 rows hid a named person from the roster, the scene's who, rituals and the face gallery). A nightly leg (`people_expiry`) retires, never deletes, an `anon:` or `tr:` row with no label, not merged, last seen more than `people.unnamed_expire_days` ago (console setting, default 30, 15 to 365); a retired row is out of the gallery, the prompt roster and every count, and a face seen again is a new stranger (826). Code: `mind/people.py`, `mind/people_expiry.py`, `perception/gallery.py`. Decisions: 361. |
| 2.1 | the blind room block names WHICH blindness | LIVE | The room block the model reads says which blindness it is: no room record, a record nobody is writing, or a live reader seeing a broken camera, the age tested before the camera flag; the first seeing block after a blind stretch says so once (230). A reply reads the record unwatched past room-sense's bound (60 s): it says it cannot see the room right now and since about when, in 733b's bands, and carries no people, objects, activity or Just-noticed line from it (745). The console shows a camera outage in four states (272); a recovery is written only on a fresh frame (274). Code: `brain/src/brain/room_sight.py`, `brain/src/brain/context/blocks.py` (`render_room`, `pick_noticed`), `brain/src/brain/context/self_block.py`, `perception/src/perception/tick.py` (`late_close`, `late_fault`). Decisions: 109. |
| 2.1 | the music: what is playing, from the Roon zone | LIVE | The robot knows when music is playing: the Roon client's zone subscription scrobbles each track change as it happens instead of sampling every ten minutes, the tick also asks the core and rebuilds a client that has gone silent on an open socket, and a registration that never comes is bounded and read as unauthorised (510). Code: `brain/src/brain/integrations/roon.py` (`RoonAdapter.listen`, `RoonNowPlaying`), `brain/src/brain/mind_loop/briefing_music.py` (`MusicJobs.record_change`), the scrobble rule in `mind/src/mind/music.py`; `/health.mind.music.link` reads linked, unlinked or unauthorised; knob `BRAIN_MIND_SCROBBLE`. What he asks to hear is the same music: asked for an artist, the robot finds the artist's albums wherever Roon lists them (every page of the artist's page, a heading level below it, else the search's `Albums` for the artist, his library before the streaming service), plays one from track one and names it, and with no album anywhere starts nothing and asks (856; row 9). Landed: `67d925e0`, `6e16d189`, `cf2308cd`. |
| 2.1 | what the object detector looks for: three tiers of names | LIVE | YOLOE-26 s takes 160 names in three tiers (96/48/16); an object is a thing in a place with a name history (702b, 702c). Aliases only from near-text 0.95, a mutual Tier B kind answer and the fixed three (702f). A label is the heaviest name in a decaying table. A thing keeps its key while its box stays in its last box (768); a box that clause refuses lands on the thing of its name known within 5 deg, held or let go, across a restart (830). The place has a height: with both sightings pitched the 5 deg spans azimuth and body-frame elevation, so a shelf thing and a floor thing are two and a nod changes nothing (830b, 832). A box is placed through the head at its frame's capture, the row carrying `frame_at` and the pose's age against it (837). Code: `perception/src/perception/vocabulary.py`, `objects.py` (`_in_place`). OPEN: minted rows are not merged; expiry of rows that never recur. |
| 2.1 | the room's objects: a thing never seen again is deleted | LIVE | A nightly leg (`objects_expiry`) DELETES an object row seen on no note day after the one it was made on, made more than `objects.unseen_expire_days` ago (console setting, default 7, 3 to 365), and referred to by nothing: the names row, `room_now`, a state row naming its key or citing its sighting (a curiosity), perception's newest 1000, a merge. A thing seen again on another day is never touched. Its label's first and last sighting are kept first (`state.mind.objects.label_seen`), so a label whose rows are gone is never new to the room; its crops go with it; its ledger rows stay. One ledger row a night, out of recall; a night over 25,000 deletes nothing and warns, on the Objects card (831). Code: `mind/objects_expiry.py`, `Store.delete_if`, `tools/repair_831_object_expiry.py`. OPEN: the first run (305,940 rows on 12-06) is by hand, engine down. |
| 2.1 | crops of things for 736's same-thing read | LIVE | An instrument, not a sense: each detect hands its admitted things to a collector off the tick. A fixture is a name in a 10 deg bin of its bearing through the head; each gets at most one crop per 10 min, and every other thing in that frame is cropped with it. Crops and a JSON sidecar line (thing and fixture keys, name, time, head pose, box, size) stay on gx10-1 under a mode-700 directory; the collector keeps two UTC days, about 3k crops and 60-90 MB a day, and removes older days itself. A full queue or a tick already 250 ms in skips the crop (765). `PERCEPTION_THING_CROPS=0` ends it; its removal is 736's last step. Code: `perception/src/perception/thing_crops.py`, `objects.py`, `tick.py`. Landed: `701a8a597` (2026-12-04). |
| 2.2 | the scene collector: what the vision readers saw and said, for 780's yardstick | LIVE | An instrument, not a sense: a scene event whose clip went to the describer keeps its source frames (the Pi's JPEGs, before the downscale) with its id, trigger, description and whether his speech stopped it; a gist call keeps its one frame with its count, activity and interruptible. A clip at most every 60 s (~1.35 GB a day at the measured 104 KB a frame; rcpt8); a gist frame only after 5 min with nothing kept. One sidecar line per item; mode-700 day directories on gx10-1, two days, the collector's own prune sparing any file 780 hard-linked. Offers come off SEV's and the gist's workers, never raise; a full queue skips (781). `PERCEPTION_SCENES_KEPT=0` ends it. Code: `perception/src/perception/scenes_kept.py`, `sev.py`, `gist.py`, `tick.py`. Landed: `954874d5d` (2026-12-04). |
| 2.2 | the vision bake-off harness (787), scored on his yardstick labels | BUILT-OFF | A tool, not a sense, with no arm run yet: `tools/bakeoff.py` reads only the frozen `state.yardstick.sample` row and each clip's newest `yardstick.label` row (store `?mode=ro`), feeds one arm every item's frames from the hard links on gx10-1, and writes one line per item and arm under `bench/787/` (answers, wall time, tokens; ids and text, no frame). An arm's error is a row; a live arm runs under `benchguard`, stops at his onset and resumes. `score` gives right/n per stratum; `pairs` writes a blind description pair list, the arm names in a separate key. Before the freeze it runs unscored on 781's items. Code: `tools/bakeoff.py`. Landed: (787 part 1). |
| 2.2 | scene events (SEV), the gist's closed vocabulary | LIVE | The scene-event detector describes a moment and the minute gist names the activity, and both reach the mind: the room block carries Happening (last 180 s, top five by salience, strong or faint, with age) and a Doing line (380). A null, camera-subject or descriptive DOING is refused by class, retracted never deleted (396-408). An event at the immediate band, or matching a turn of the last hour, is reacted to at once (382). `interruptible` counts when two gists agree inside 180 s (774). A gist call is aborted at his onset or a certain reply, and made again at once when that onset is ruled overheard (`ONSET_OVERHEARD`) or the reply is over, not at the next tick (600, 897). Code: `perception/src/perception/{sev,gist,speech_onset}.py`, `brain/src/brain/speech_onset.py`, `mind/src/mind/seen_activity.py`, `brain/src/brain/{context/blocks,mind_loop/inner_life}.py`. Decisions: 148-150, 216. |
| 2.2 | scene events (SEV), the gist's closed vocabulary; what of the camera rides a reply (720) | LIVE | The detector describes a moment, the minute gist names the activity; a null, camera-subject or descriptive DOING is refused by class, retracted never deleted (396-408); an event at the immediate band, or matching a turn of the last hour, is reacted to at once (382). A reply is shown the camera only under its caution, worded as seen: a scene event that was confirmed or scored at the describe model's 0.6 (never by salience or novelty), a confirmed steady state, and a Just-noticed line under 600 s old (fresh too), none a passing moment about his body or posture (711's kind, mirrored) and none his correction closed. `blocks.py`, `sighting.py`, `social/sight_close.py`; turn_request `sightings`. Decisions: 148-150. |
| 2.3 | the social scene and openings | LIVE | The brain keeps one live model of the room (who is here, attention, whether a conversation is over) and writes openings as rows. A conversation is measured from his own voice or web turns on the robot's session, and the in-flight check reads that session alone, so the robot's own remarks and inner-life passes neither begin nor end one (220). A window of the robot's own opens only on words delivered to an occupied room, a greeted arrival or his address (385), and a delivered remark's window names whom it was aimed at: the item's person, else the one known person present, else the one its look names (394). Perception mints no new stranger id while the persons in frame are no more than the names the room holds (one face, one key), and the inner life's arrival edge reads the same census (413, 414). Code: `brain/src/brain/social/scene.py`, `rows.py` (`SCENE_SESSION`, `ENDED_QUIET_S` 25, `WINDOW_OPENERS`, `WINDOW_NONE_REASONS`), `moment.py` (`_note_spoke`), `addressing.py` (`who_source`), `brain/src/brain/mind_loop/presence.py:frame_census`, `perception/src/perception/people.py` (`_one_face_one_key`, `SAME_BOX_IOU` 0.3; `track.IDENTITY_LINGER_S` 600), `perception/src/perception/objects.py` (`STAGE_BLIND_MIN_S` 300); knob `BRAIN_SOCIAL_SCENE`. Decisions: 138. |
| 2.4 | rhythm comparator and expectation | LIVE | Via one room seam, a deviation is the day leaving its weekday/half-hour cells. The fold reads presence samples (705). 706: none under 2 folded days of a class; the old non-samples-as-absence baseline kept as `…retired-20261012`; `tools/rhythm_relearn.py` refolds 28 days from person rows unless >10% disagree; the fold reports days and samples, fails on none while perception runs; age on `/health`, Feel. A ripened deviation reaches the inner life (`expectation` trigger), the agenda (origin `expectation`, 5.0) and the moment (rung 3), never speech (311, 218); since 739 it is expectation's one source. Code: `mind/src/mind/rhythm.py`, `expectation.py`, `inner_life.py` (`TRIGGER_EXPECTATION`), `moment.py:_rhythm_candidates`; knob `BRAIN_MIND_EXPECTATION`. |
| 2.4 | prediction and surprise | RETIRED | Retired 2026-12-02 (739; Ryan: "Agree"): its forecasts scored no better than the usual day (737: Brier 0.341 against the null's 0.339 over 728 scored) and none was consumed, while each cost a Tier B call. No `mind_predict` job, no Tier B call, no nightly scoring, no `BRAIN_MIND_PREDICT*` knob; the surprise readers in `expectation.py` and `inner_life.py` are gone. Its `state.mind.predict` row and its `source = 'predict'` ledger rows stay; the console's Expectation page says retired, with the date and its last score. Code: `mind/src/mind/predict.py` (`RETIRED_ON`, `RETIRED_WHY`, `last_score`). |
| 2.5 | addressed classification by the decision engine (D1) | LIVE | A voice turn is decided by the addressing state, not a score: closed, the robot overhears it; its name, an arrival or a console message opens it; an unreadable roster admits as cannot-tell (228). With nobody in view, or a room row past 60 s, only its name admits (643, 745). His console unmute is graded evidence his next words are to it: halved every `hearing.unmute_half_life_s` (30 s) and by each line heard since, weighed with his gaze, and outweighed by music or a second voice; it opens by `unmute` where the question floor opens, its weighing on the gate row's `detail.addressing.unmute` (801). An overheard ruling marks only its line (387, 390); his words barge in (388). D1 is off (334, 335). Code: `social/addressing.py`, `social/unmute_evidence.py`, `body/mute.py` (`his_unmute`), `turn/gates.py` (`_unmute_evidence`, `_room_word`). Decisions: 61, 100, 129, 130, 140, 243. |
| 2.5 | the second pass: a stronger model re-reads the committed utterance | LIVE | After the streaming text (Nemotron) commits, Cohere Transcribe 2.0 (883, decision 376; `stt-second-pass-cohere`, gx10-2 :18807, offline, weights pinned in its unit; Parakeet v2 :18804 the way back) re-reads the clip from `hearing.pre_roll_s` before the VAD's open; its text stands, failing open at 400 ms; non-Latin refused (710). The first stands when the clip began after its first partial or the second keeps under half its words (746), or under `hearing.first_stands_under_s` voiced when they differ (782); a head the second lacks is kept (788); a lost first listen holds for the second (800). Each clip's `turn_marks` row names its run and what it became (884). Code: `gateway_voice/{second_pass,turn_end,session}.py`, `turn/capture_fate.py`. Decisions: 112, 136, 216, 342, 346, 376. OPEN: the 10 s bound. |
| 2.5 | non-speech hearing | NOT BUILT | OUT OF SCOPE by Ryan's word (decision 131: "Non-speech hearing mark as out of scope"); not to be briefed. |
| 3.1 | the gaze policy, rest scaling, the sleep pose | LIVE | The gaze policy decides where the head looks (explore, follow, glance, away, orient). A named follow steps half the error on a settled frame, nothing inside 2 deg; a lost face holds his last bearing while the room holds him; an aside comes at most once a minute and returns; asleep the head drifts to centre over 6 s. Off a face or target it looks 8 deg above level (same 16 deg spread), weighted by a map of where it settled on faces (`body.pose` rows, halving daily; under 50 looks the upward centre alone), inside 629c's limiter (640). Orient reads the array as 0 to 180, 90 ahead, below 90 left (652b, 652c), within 60 deg of ahead turning nothing. Code: `brain/src/brain/body/gaze_policy.py` (`PITCH_CENTRE_DEG`, `FaceMap`), `body/orient.py` (`DOA_LEFT_END`), `body/telemetry.py:settled_face_poses`. Decisions: 68, 182, 240, 254. Landed: `7e12e640`, `3f382c25`. OPEN: the attention cone (227). |
| 3.2 | openness | LIVE | One openness state (available to resting) is the head's pattern. A voice is addressed by a state machine: open on its name, an arrival, or his line after it spoke to him; closed on 30 s absence, focus decay, no reply, the mute or a dismissal. With the room fresh and the camera working, nobody in view is empty only after two minutes unseen (from the last frame showing anyone; knowing nothing, from the start) and a look at his last bearing finding nobody; until then his voice is answered and the head goes back there. In an empty room only a call is answered, however long alone (the name alone, opening the line, or closing it as an address); a mention is overheard (671) and nothing is said unprompted. A line it starts while the camera has him busy (`occupied`, or desk, eating, talking) carries that ground and may be a `FIRST` check; his yes offers the want first, a no holds it as one miss (774). Code: `social/addressing.py`, `social/perform.py` (`busy_ground`), `social/last_bid.py`, `social/question_floor.py`, `turn/gates.py`, `turn/look_back.py`. Decisions: 94, 103, 194, 220, 243, 254. Landed: `3180c8d4`, `12dde222`, `65a8ca40`. |
| 3.3 | answering (glance, perk); his turn's reply | LIVE | His bids come before the robot's own: a look gets a glance, then the antennas. A dismissal phrase withdraws that person's bids unless the decision engine answers `not_dismissal`; "be quiet" in other words, the reply's `go_quiet(his_words)` takes the same close, withdrawal, damper and silence, its `social.dismissal` `route` `tool` (886). On his turn another's turn never aborts it; an error before audio is retried once. At his pause the commit's memory lookup runs on his words so far and the turn is sent speculatively when it lands; the commit reuses it on the same words and adopts it when all the pause read agrees (683, 910). A line he talks past merges into his next run, marked `superseded_by` (687). Code: `turn/{engine,gates,late_context}.py`, `tools/quiet.py`. Decisions: 216, 220. Landed: `a937bb79`, `3180c8d4`. |
| 3.3 | his reply outlives a voice socket's reconnect; an unspoken reply is recorded (893) | READ OWED | A reply no socket has made a sound of, whose socket closed, is kept by the session's run watcher (it outlives the last socket while such a reply is held, or his final is out and its run not yet acked) and handed whole to the socket that replaces it, to that one socket only. The bound is an event: his next acked turn, or the run's broken terminal; past it the reply is `cancelled` with a `reply.lost` (`fault`, cause `socket closed, no successor` or `... his newer turn came first`); a run that ends final with words no socket attached to gets its `reply.lost` too. Code: `gateway_voice/driven.py` (`orphan`, `adopt`, `_held_run`, `RunObservers.release`), `session.py:_emit_final`. Pinned: `test_893_*`. Proof owed: a live reconnect spoken once. |
| 3.2 | inside an open conversation his line is admitted unless there is evidence against it (843, 843b, 843c, 904) | LIVE | A canned, fault, withheld or silent run renews nothing; the window runs from the robot's last real reply, a cut one included. Hard refusals: a known person called by name; a second diarizer tag with more than one in view. DOUBT (decision 368): a line off the robot's subject adds to it, quiet eases it, a fitting or direct line clears it; at `hearing.doubt_lines` (console, 4) it closes `doubt` until a direct opener. 904 (decision 383): a run aborted before any audio over talk adds 0.35, a voice bound to nobody in view 0.10; the reply's `not_for_me` tool closes it, speaks nothing and marks the turn overheard. Replay `bench/904/replay_openness.py`: the 12-08 call closes at 81 s, 0 of 137 others earlier. Code: `social/doubt.py`, `tools/not_for_me.py`. |
| 3.3 | the follower's note: where the talk is, as the robot reads it (750, 755, 786) | LIVE | `state.social.thread`: `on`, at most two cited `open` items (cite checked in code, else dropped), `speakers`, `to_me`, `role`, and `move` (rest; follow; tell, a due agenda item on `on`; ask, only once he has spoken since its question and not answered it, never while that question is the last line). follow and ask cost 0.34 per reply in a row ending in a question plus 0.6 times quiet; at 1.0 it rests. Written at each utterance (riding 725's call where it runs, else its own Tier B call); read as the 60-token `thread` slot, frozen at his onset, the move as "if it fits". An owed lookup starts at once via `found`; at the talk's end owed items become a follow-up or a goal. Live self-agreement on the three fields, 6 pairs each: 9.33/12 before 786, 9.67 after. NOT BUILT: `to_me` to the gate, a console view. Code: `social/thread_note.py`. |
| 3.4 | candidates and their pressure: how a refusal banks (699) | LIVE | Wants are candidates priced in one cost unit. A cost refusal banks pressure by the time since the last credited one, however often it is asked (0.02/s, half-life 300 s, cap 20; faded under 0.05, forgotten; 699). The pressure is per want (`source:target:why`), lives on the moment and survives a restart with its own half-life. Code: `mind/src/mind/candidates.py`, `brain/src/brain/social/moment.py`. Decisions 83, 127, 141, 187, 204. |
| 3.4 | candidates: held queue, outcome windows, want-less acts | LIVE | A want lost only to availability is held, uncounted, till the next full opening, its shelf (`QUEUE_TTL_S` 900) or the flush; re-held, it replaces (590). A spoken raise is scored from speech end (`SPOKEN_OUTCOME_WINDOW_S` 10, wordless `OUTCOME_WINDOW_S` 4; 326-329). Its own wordless act is one protected line at his next turn, what it saw and why, his true "what's up?" (556). An untaken want-less act costs more (`BRAIN_SOCIAL_EMPTY_BID_COST` 1.0, `BRAIN_SOCIAL_EMPTY_BID_COST_HALF_LIFE_S` 1200) and waits 7.5 min, doubling to 60 (367, 374); pauses and room talk get glance and emotion candidates (467); none want-less in `BOOT_HOLD_S` 60 after boot (387, 389). `BRAIN_SOCIAL_CURIOSITY_HABITUATION` 0.5, recovers in 24 h. Code: `candidates`, `moment.wordless_candidates`, `empty_bid`, `last_bid`, `curiosity`, `rows`. |
| 3.4 | the agenda and its writers (rituals, intentions, becoming, loom, reverie, the inner life, the spool) | LIVE | One list of things to raise, spent by the moment; twelve writers; `found`, `followups`, `feed`, `interest` told once. Value by origin 4 to 12, an obligation 30, x the motive gain; prices are console settings (740); an ask looks first (742). A FRAGMENT IS ASKED THEN OR NEVER (803): a turn of his cut off by its own record (closed from a partial, a barge or a dropped socket, voiced past the commit, a head kept, words ending mid-clause) grounds no curiosity, detail, loom arm, follow-up, talk carry-over, agenda item or goal; each refusal is a `fragment.refused` row; the reply may still ask. A DOUBT ABOUT WHAT WAS HEARD IS ASKED THEN OR NEVER (825): at the same sites, an ask about its own hearing (the minting call's `about_my_hearing` or WONDER's `HEARING`, a quoted stretch of a ground turn asked as heard as the backstop) is refused `hearing_doubt` (a `fragment.refused` row); the reply may still repair it in the moment. Any line with dated grounds is held to `wrong_day`. A LINE ALREADY OPEN IN OTHER WORDS IS NOT MINTED AGAIN (697c; working from 854, before which every call passed its 10 s deadline): the open items' line vectors are held warm (`memory_vectors`, `agenda:<key>` with its words' hash; loaded at boot by the warm memory's keeper, extended on an add, dropped on a close), a minting call embeds only its new line and compares by one matrix product at `LINE_REPEAT_BAR` 0.87. A REPEAT IS THE SAME QUESTION (854b): a line minted with a producer's head ("About <topic>: ", "To ask him about <topic>: ") is a repeat only when the whole lines AND the questions without their heads are both at the bar; the second vector is held beside the first (`<key>#question`). Code: `agenda.py`, `telling.py`, `fragment.py`, `hearing.py`, `brain/mind_loop/line_repeat.py`; the lines minted again while it was dead merged into the first by `tools/repair_855_repeated_lines.py` (by the same two-vector rule). Landed: 730, 740, 742, 752, 803, 854, 854b, 855. |
| 3.4 | his ask brought back, kept until told (859, 859b, 859d) | LIVE | An ask that came to something is ONE agenda item of origin `asked` (value 10, any opening), kept until told with no shelf life; its line names it by its subject as the thing he asked it to think over, and what it came to. Told once, then closed. If he asks first, its state rides his first request by the warm route (799). His "never mind" drops it by `think_over`'s `drop` or, when the run made none, by the backstop matching his words to one ask's subject; when it cannot tell which, nothing drops. Retracted, nothing deleted. One subject is one item (859d): an ask merged into another, or one open again on his word, has its agenda item taken off (what it came to stays on it as a note), so the board never holds two for one ask. Code: `mind/asked.py` (`item_for`, `note`, `told`, `withdrawal_target`, `drop_id`, `merge`, `_take_off_agenda`), `mind/reach.py`, `brain/context/warm_memory.py`. Landed: 859, 859b, 859d. |
| 3.4 | an item does not tell a talk what it just said (887) | LIVE | Each item's grounds are stamped at the agenda's first touch. Not submitted: one resting only on turns of the talk in progress (after the newest `conversation_ended` edge, `thread_note.talk_started`'s bound), or one whose line points at a thing it holds ("the name I've been saving") with no ground but his words. An item bound to his turn closes at the robot's next spoken reply (`agenda.fulfilled`), not at its 300 s. A no-question, no-frame line that tells an open offer ("Want to hear it?") by meaning is booked `offer`, so 879's asked-aloud rule closes it on his next turn. No timer or count. Code: `mind/talk_items.py`, `agenda.load`/`due_refusal`, `voiced.is_offer`, `curiosity_answers.book`. Landed: 887. |
| 3.5 | the moment's gate, rungs 0 to 5 | LIVE | At an opening it prices each candidate, performs the one with most want left (505): value (x worth 711, then x affect 698b) + banked pressure - dampers, against rung cost (remark 5.0, obligation 8.0) and a welcome drawn per episode. No count or timer refuses; each act and unprompted line raises the floor, decaying (477, 505). A line on an offer's subject adds 12.0, halving in 4 h, in 30 min once he takes it up; his challenge, denial or "you already said that" is no take-up (716). A subject is its words or its meaning: spoken lines and open items' own lines are embedded off the voice path each minute, and pairs at 0.78 cosine join (716). The row and Speaking up say "said N min ago: <line>". Matched off-loop before each tick (650). Code: `social/moment.py`, `mind/subject.py` (`W_SUBJECT`, `MEANING_BAR`), `mind_loop/said_meaning.py`. Decisions 83, 187, 189, 216.
| 3.5 | how lively the talk is (`mind.engagement`) | LIVE | One level per speaker of his turns, 0 to 1, in memory and `state.mind.engagement`, never in receptivity (632). His contentful turns raise it, more when quick, consecutive (momentum halving in 60 s) or unprompted, faster after a lively talk (a 30 min trace); a command or a short yes inside his task moves nothing; an unanswered or brushed-off remark takes 0.6 and a second in a row is baseline; not now, a barge-in stop, the mute and rest zero it; each line it volunteers spends 0.25; quiet halves it in 180 s. The gate cuts his turn's damper by 1 - level and a spoken rung's floor by 1 - 0.5 x level for what it starts, never an obligation or afterthought; the pause after its reply is a full occasion while raised, said as a change of subject. A bid at a raised level is filed in its own receptivity cell. Code: `mind/src/mind/engagement.py`. Decision 233. |
| 3.5 | what a lively talk changes in the reply, the mood and the gaze (633, 709) | LIVE | Reads 632's level, never copies its arithmetic. The tail's mood line states the fact: he is keeping his answers short (a miss or zero within 180 s), nothing (ordinary), or the talk is lively (level 0.5+). Lively's allowance is sealed once, byte-equal across states, inside each rule (709): the one plain sentence is the whole reply, and lively it may go on by exactly one sentence that moves the talk forward; On my mind comes in, lively, in exactly one sentence after the answer where it touches his turn. An item so taken up is raised (`taken_up`). A rise that leaves it lively lifts the fast mood half a like, a miss sours it half a dislike: one is nothing, a run builds. At full engagement asides are half as often and long. Part 2 waits on 619. Code: `mind/src/mind/engagement.py`. Decision 233. |
| 3.5 | the moment writes curiosities into the mind's store (`note_curiosity`); a thing seen is looked at before it is asked about | LIVE | The moment arms one curiosity for an object label new to the room or a changed activity. An agenda item whose only ground is a scene line about a thing (a detector glance, a wonder citing only scene rows, a scene pass's line naming a roster object) is not raised until a close look: at an idle look-around opening, by its want against the looks' pressure, `camera(target=)` with Tier A reading the frame beside its question; his voice cancels it. Seen: askable, spoken from the look; something else: retired as a misreading; not found: unaskable, its line not trusted again. `BRAIN_LOOK_FIRST`, on. Code: `mind/src/mind/sighting.py`, `brain/src/brain/body/look_first.py`. Decisions: 111, 216, 220. |
| 3.6 | L4 words with caps; the proactive submitter; the turn that answers it | LIVE | 1-2 sentences. The answer opens with its choice on its own line: `SAY:` then the line, STAY_SILENT, INSTEAD: n or FIRST: (774, 897); none is `unchosen`, never retried, and it and a silence keep their want (`l4.WANT_KEPT`). `spoken` at `audio.end`; unheard keeps its want (693). A withheld SAY is asked once more (690, 715, 741, 758, 897). Frame (728): the note, grounds, recall by standing; 788 `words_for_him`; 921: what he knows of it (`agenda.stamp_he_knows`, `telling.HE_KNOWS_WORDS`). 962: the floor is never cut, units go whole; no point, no frame (`l4.frame_units`). 967: a keyed item whose note does not resolve is closed at the collect (`agenda.close_unresolved`: `no_note`, `duplicate`), never framed. Code: `social/{l4,perform,submit,own_line}.py`, `turn/gates.py`, `turn/afterthought.py`. Decisions: 70, 187, 216, 264, 331. OPEN: cold trunk. |
| 3.6 | scene interpretation (L4 job 2) | LIVE | One Tier B call reads the scene row and returns a closed kind (settled_in, about_to_leave, focused_on_something, looking_for_something, resting, with_someone_else, unclear) and a one-line note; telemetry by ruling, read by no decision. No hourly cap: each call leaves 0.5 on the next, halving every 600 s (484). Code: `brain/src/brain/social/l4.py:interpret` (`BRAIN_SOCIAL_INTERPRET`, 20 s, 120 tokens), `brain/src/brain/mind_loop/loop.py:tick_interpret`, `rows.INTERPRET_KINDS`. |
| 3.6 | the engine down: his turn, and a start that never waits on it (842, 862) | LIVE | A refused or timed-out connect to Tier A opens a down spell (one `engine.down` row, felt); the engine's next response closes it (`engine.up`). In the spell his first turn gets the one spoken line, his later turns a glance, his words held for the first real reply. The brain's start waits on no engine: its unit has no engine barrier and no engine on `After=`, `TimeoutStartSec=60`; after the store socket it reads Tier A once, and a refusal opens the spell then. The seal and the startup warm are owed and run once, on the first `engine.up`; `/health.boot_engine` says which. Code: `brain/boot_engine.py`, `gateway/gateway.py` (`answers`, `engine_down`), `brain/app.py` (`_engine_at_boot`, `_run_owed_boot_work`), `turn/engine.py` (`_say_offline`), `deploy/brain.service`. Landed: 842, 862. |
| 3.7 | the decision engine D1 to D3 | LIVE | A small model on the speech box answers closed questions with a probability per option inside one 250 ms budget and fails open to the live path with a counted row. On the Tier B key (64). Built: `addressed` (D1), `response` (D2: did the reply land), `worth` (D3: raise, hold or drop), and since then `dismissal` (acts without its floor, 271) and the taste `verdict`. A floor that never clears announces itself on `/health.social.decision`. Code: `brain/src/brain/decision/` (`questions.py`: `DEFAULT_MIN_P` worth 0.8, response 0.8, addressed 0.9, `NOT_USABLE`; `client.py`: `DECISION_BUDGET_S` 0.250; `inert.py`), `brain/src/brain/social/decide.py`. Decisions: 61, 64, 106. OPEN: D4 to D6 (has the conversation ended, which activity, stop or backchannel) NOT BUILT; the code marks the worth and response floors as separating nothing and `addressed` as asked in shadow with no consumer (ruling 61). |
| 3.8 | receptivity posteriors | LIVE | Two Beta posteriors per identified person, answered and initiated, never pooled, fed from `social.outcome` rows through a cursor and discounted 0.9 a night; a stranger takes the shared prior. The initiated one sees spoken raises as well as glances (326). An outcome names what decided it, in precedence the decision engine, his reply, the attentive level: a turn of his inside a spoken act's window is positive, and since 571 one rule says what a reply is: his voice or web turn in the window, or a turn filed as overheard when the act put words to him, never the robot's own line heard back. Code: `mind/src/mind/receptivity.py` (`PRIOR_ALPHA`/`PRIOR_BETA` 4.0, `NIGHTLY_DISCOUNT` 0.9, `PER_PERSON_ROWS` 30), `mind/src/mind/cooling.py:is_reply`, `brain/src/brain/social/bid.py` (`Answerer.score`), `decide.py:first_utterance_in_window`. Decisions: 141. OPEN: no voice enrolment exists, so an overheard turn cannot be attributed to him by voice (571's ruling (b) fell back to (a)). |
| 3.8 | the nightly pass's goals integration | LIVE | The nightly pass has a `goals` step at order 46, between `interests` and `curiosity`; it is the consumer of the digest's `intentions` field (324). Off (`BRAIN_MIND_GOALS`), the agenda's goal writer is dropped and becoming resumes offering the digest's intentions. The account is 6.1's row. Code: `mind/src/mind/faculties.py` (`ORDER`), `mind/src/mind/goals.py`. |
| 3.8 | motive gains from the nightly pass | LIVE | A deterministic nightly faculty with no model call keeps one Beta posterior per agenda origin over `social.outcome` rows that carry an origin and a who; positives and negatives are evidence, a neutral moves nothing, and the counts are discounted 0.9 a night. The gain is clamp(0.6, 1.4, 2 x mean), held at 1.0 under 10 outcomes, and scales an agenda item's bid, never the order items are offered in (325); spoken raises feed it since 326. `BRAIN_MIND_MOTIVE_GAINS` (default on) gates the reader alone: off, every gain reads 1.0 and the faculty still writes. Code: `mind/src/mind/motive_gains.py` (order 99; `GAIN_MIN` 0.6, `GAIN_MAX` 1.4, `PER_ORIGIN_ROWS` 10, `NIGHTLY_DISCOUNT` 0.9), `mind/src/mind/agenda.py:to_candidate` (`gains`). |
| 3 | the brain's stop order: the store closes after its holders (867, 878, 892, 938, 939, 951) | READ OWED | Every holder `app.py` hands the store has a named stop step before `stop.store` (`STORE_HOLDERS`, or `STORE_INERT` with why). A thread outlives a cancel, so a step awaits its RUNNING threads (`store/holders.py`). At a stop a job still queued is dropped: cancelled, said by name at INFO, its caller reads `HolderStopped`; one cancelled while queued leaves the book at once (951: a ghost stood 2,018.8 s); one submitted after is refused (939). A job's cap counts its own work, not its wait for an executor thread (951b). A long job reads the stop between steps (938, 939). The stop's lines name job and call, queued and running. Inside the 3.0 s budget. Proof owed: a restart with 0 WARNING from the old brain. Pinned: `test_878_*`, `test_892_*`, `test_908_*`, `test_938_*`, `test_939_*`, `test_951_*`. Landed: 878. |
| 3 | the event loop's holds: named, and the heap a full collection walks kept small (885) | READ OWED | A hold samples the loop thread's stack while it lasts and names its frames, ours and the loop's CPU (885 (2)); `GET /api/debug/heap` (console token, off the loop) gives counts by type and the owners of what grew (885 (3a)). A thread's `Store.last_set` record is kept until its next write, not per key for the thread's life; after the start-up freeze the old generation's threshold is 636 generation-1 collections (12-08: 37 full a minute, 84.5 objects found each); the subconscious's offer reads on a thread. Proof owed: the hold rate and RSS over the same uptime after the restart. Pinned: `tests/rules/test_885*`. Code: `loop_watch.py`, `heap_census.py`, `store/store.py`, `scheduler/collector.py`, `mind_loop/subconscious.py`. |
| 3 | the engines' connection pools: a cancelled call cannot hold a connection (891) | READ OWED | 12-06 02:42-03:29Z every Tier B call failed `PoolTimeout` at 3 s, engine idle: httpcore 1.0.9 leaves a connection `ACTIVE` with no request when a second cancel lands inside its close of the first, and his turn cancels a call twice (the abort, then the consumer's own). A request task now gets one cancel (`cancel_once`, awaited via `guarded`), a stream closes on a task no cancel reaches (`closed`), and a connection no request holds is closed before the next call's slot (`Pool.reap`, WARNING). Both tiers. `/health.gateway.pool` and `pool_b`: slots, `conn_in_use`, `conn_idle`, `waiting`, `reaped`. Proof owed: `reaped` and `conn_in_use` after a day of his turns. Pinned: `tests/contract/test_891*`. Code: `gateway/pool.py`, `gateway/gateway.py`. |
| 4.1 | the inner life's mulling turn with self-effects | LIVE | `InnerLife.run` only arms; the want is a `mull` candidate at rung 6. The pass on `reachy-iv` reasons, then writes kept lines (FEEL, NOTE, REFLECT, REMEMBER, WONDER, IDEA, RESOLVE, DETAIL) and a THOUGHT, in 1,024 output tokens (657). At the bound one closing step (654). His spoken words carry `(machine-heard)`; a phrase it cannot place is asked as a check; history shows an earlier IDEA only if a sentence (697 B); an IDEA becomes a question only as a line to him, never a recount, and a line recounting an exchange rests on a shown live turn of his (715). A WONDER mints by its line to him after the bar, the wonder its thought; NONE keeps it a reflection (697c); a minted WONDER cites its pass and tool calls, and a mull his voice held or cancelled is a `mind.inner_life.held` row (738). Code: `inner_life.py`, `turn/engine.py`. Decisions: 71, 83, 187, 216. Landed: `311ae769`, 738. |
| 4.2 | research on its own | LIVE | Between conversations the inner life looks things up itself: a curiosity pass, or a goal's own-hand step (web, recall, watch), is a reading pass with read-only tools; each sourced line is kept and an unsourced one refused. 920: a goal's pass carries its id and every sourced line of it is the goal's finding, still filed on the curiosity it was tagged to; it runs under the reading budget (16 iterations, 600 s) whatever the room; a pass its deadline cut keeps the sourced lines it wrote; a web step that made no search is not an attempt. Code: `brain/mind_loop/inner_life.py` (`research_budget`, `cut_written`, `web_reads_of`), `brain/tools/web.py`, `mind/goals.py` (`findings_of`, `own_run`, `record_lookup`). Decisions: 70, 191, 216, 218, 219, 229, 230. Landed: `1f51e65c`, `3f382c25`, `3ae5ff39`. |
| 4.2 | he asked it to think it over (859, 859b-e, 888, 890, 926) | LIVE | His ask is kept by `think_over` or the backstop, one per subject, his words held beside it under one standing text. His turn rides the ask's block (`working_block`) and is placed on it (`place_talk`) when his turn shares a content word of its own subject or question, or THE ONE MATCHER joins the exchange to its standing text or notes; never by his placed words (926). A turn not about it does not bring it up. The block ends with what he already knows, stated in code from its HEARD lines (spoken or cut): when, a few words naming the offer, his answer verbatim, never its own sentence; then it speaks from there, never as news. A told ask he talks on since is worked again and restates (`workable`). Code: `mind/asked.py`. Landed: 859-859e, 888; 890 built; 926 built. |
| 4.3 | preoccupation | LIVE | A standing concern stays on its mind and arms a question until a voiced ask cools it; kept until under `ALIVE_AT` or stale seven days; On my mind shows the two strongest. Beats by who (697c), each with what is known: voice matched or not, anyone in view, overheard (879). The concern is its thought in "I" with what it is about (740); one about its machinery or hearing is never armed. When he denies the line told from it ("I didn't say that", own_line's `denied`), the item is withdrawn by a row naming his turn and its ground turns are marked not his (879, built, not landed). Code: `mind/preoccupation.py` (`ALIVE_AT` 0.25, `HALF_LIFE_S` 1 d, `STALE_AFTER_S` 7 d, `ARM_TTL_S` 2 d), `mind/turn_marks.py`, `social/own_line.py`. Decisions: 83, 187, 331, 339. Landed: 740. |
| 4.3 | loom, reverie | LIVE | Loom (patterns in the lived record) and reverie (futures, wishes): Tier B passes paced by pressure (900 s, 1500 s). Beats by who (697c), with what is known of each turn: voice matched or not, anyone in view, overheard (879). The realisation is its thought in "I", with what it is about (740); one about its machinery is never armed. Else a line to him, or NONE, and only it arms. An arm from a beat marked overheard carries `overheard_beats`; one whose every ground is a turn he denied is not armed, and an open item resting only on such turns is withdrawn (879, built, not landed). His words settle a realisation only when his turn shares a word the judgement quotes (738). Code: `loom.py`, `reverie.py`, `residents.py`, `turn_marks.py`. Decisions: 83, 142, 187, 331, 339. Landed: 738, 740. |
| 4.3 | counterfactual replay, the hypothesis ledger | LIVE | Counterfactual replay is on by default: a Tier B pass on a 600 s refractory reads the robot session's turns past its cursor, newest first, judges the latest exchange among them and moves its cursor to that reply, so the next pass reads from there (738: it read the oldest 200 turns and, its cursor at 206, judged nothing all week). It banks a prior by its shape (armed at the second sighting) and leaves a mood residue of 0.15 of what was felt, kept out of the day's lived feeling; it mints no curiosity. Each pass is a `reflective_pass` row (source `replay`). Code: `mind/replay.py` (`prepare`, `BATCH` 200, `REFRACTORY_S` 600, `ARM_AT_SEEN` 2, `RESIDUE_GAIN` 0.15), `brain/mind_loop/reflective.py` (job `mind_replay`); knob `BRAIN_MIND_REPLAY`. Decisions: 83. Landed: 738. OPEN: its first live pass is unread. |
| 4.3 | belief (the hypothesis ledger), split from counterfactual replay | LIVE | A belief is WHEN a situation (a time band, someone here or the room empty) THEN an outcome, each read off its own row (739): his words, music, an arrival or leave (`person.enter`, `person.leave`), desk work (`gist_call` reading `desk`), a drink (`sev_event` from `perception.sev` whose `doing` or `text` holds drink, drinks, drinking, drank, sip, sips, sipping or sipped), or quiet. An outcome whose source did not run tests nothing. Held from its first confirmation, weakened only by a tested miss, never dropped; of two opposite beliefs on one situation only the one the tally favours is held (739). One Self line while its situation is present; held words on `state.mind.belief.held`. Code: `mind/belief.py` (`truth`, `observe`, `_settle`). Decisions: 83, 292. |
| 4.3 | `mind_relief`, the deliberation before music | BUILT-OFF | The qualifier on BUILT-OFF: the deliberation has run on the robot (its first pass chose to make), but no enrichment goal had been read completing there and music, its first caller, is off there. When restlessness would reach past watching, the activity tick asks this Tier B faculty what would relieve it; it answers one choice (music naming what to play, read, watch, doze, research, a curiosity, remember, converse, make, or nothing), and make, research, go deeper and reflect each mint one goal with a plan of two to four steps that later passes take one step at a time. It is asked, never armed, and writes one `mind.relief` row per deliberation. Code: `mind/relief.py` (`REFRACTORY_S` 600, `TIMEOUT_S` 20, `GOAL_CHOICES`, `PLAN_MIN` 2, `PLAN_MAX` 4, `schema_for`), `brain/mind_loop/reflective.py` (`run_relief`, `run_goal_step`), `mind/goals.py` (`create_enrichment`); knob `BRAIN_MIND_RELIEF` (default on; off leaves music unavailable). Decisions: 83, 132, 135, 143, 144. OPEN: a live enrichment goal completing (`mind.made`, the satisfaction, the offer). |
| 4.4 | own activities (watching, reading, dozing, music) | BUILT-OFF | Off on the robot only for music (its knob); the picker runs (watching, dozing, reading) and music is asked of `mind_relief` inside his rule, volume capped (`own_over_cap`, `restore`). Since 958 his rule has no presence clause: its own music is on offer in an empty room (decision 406), six clauses; its own play at 8 and its own-initiative ceiling at 10 are unchanged. Since 928 relief may choose `explore`: one reading pass outward from its own ground (`explore.likes`, the taste seam; worked interests; the soul's care), a neighbour or a day's story on it, by pressure; his turn reruns it; it eases by `ACT_EXPLORE`'s share; a FOUND-marked finding mints an `own` interest; its sources go by use (928b: a read adds 0.2 of the room under 1, halving in 10 d unread; most used first, no gates; one opened per pass). Code: `activities.py`, `roon.py`, `explore.py`. Decisions: 26, 83, 132, 135, 143, 144, 387. Landed: `913e6735`. OPEN: music by his word; the first day's own interests and kept sources. |
| 4.5 | the frame on an interpretation (the Glance) | LIVE | An inner-life pass may carry one `What you see now:` block: a description of one frame from the camera tool's own executor, pinned to Tier B, the frame never stored. It looks when its want clears the pressure earlier looks left (each look 2.0, halving every 1800 s and twice as fast after a look that saw something new); a scene change or an arrival wants three times what a quiet pass does. A look matching the last gist is rendered as the room looking as it did, and a look is deferrable work a reply cancels. Separately, outside a conversation the subconscious's frame and the minute gist are read by Tier A, cancelled at his onset and never re-sent; a warm guard sends every look back to Tier B if a look is seen to evict the engine's warm prefix. Code: `brain/mind_loop/inner_life.py` (`_glance`, `camera_describe`, `eyes_pressure`, `EYES_TIER` b, `EYES_W` 2.0, `EYES_HL_S` 1800, `EYES_EVENT_WANT` 3.0, `EYES_NEW_HL_FACTOR` 0.5, `EYES_EVENT_TRIGGERS`), `brain/mind_loop/look.py` (`why_not_tier_a`, `look`, `check_warm`), perception's `gist.tier_for`; knobs `BRAIN_MIND_EYES` (default on), `BRAIN_MIND_EYES_MIN_GAP_S` (now the half-life, 1800). Decisions: 75, 83, 131, 148, 186, 187, 216. Landed: `9dace2ef1`, `1366cccb`. OPEN: a habituated look and a look opened by the gap alone were not yet read live. |
| 4 | the subconscious: one short thought per change in the room, on Tier B (design: `subconscious-design.md`) | LIVE | On in the robot's env. A 3 s pass starts on a row, not a tick (sev, activity, look, arrival/departure, his/overheard turn, track, new object, deviation, soma, pass or talk end); one at a time, top 5; kinds nothing, feel, wonder, mull, notice, connect. Habituates per kind, skips a sight seen this visit, hears its replies as text, pauses from his onset to reply end (738). A thought at `REPEAT_BAR` 0.78 to one still held reinforces it (count, last seen; a `subconscious.reinforced` row) and is no thought: rides no reply, arms nothing; the hold halves every `REPEAT_HALF_LIFE_S` 1800 (753). The strongest fresh thought rides his next turn as `Just noticed`, spent once. `subconscious.py` (`ENABLED_DEFAULT` False, `TAKE` 5, `HABIT_STEP` 0.1, `DUP_WINDOW_S` 600), `pick_noticed`; `BRAIN_MIND_SUBCONSCIOUS`; decisions 83, 173-175, 186. |
| 4 | the subconscious reads the talk as one numbered list and cites lines by whose they are (703, 956, 968) | LIVE | THE TALK: both sides and overheard lines that started it, the last 12 cut together, numbered in order, each `<n>. <ago>, <who> (<how>)`, head and typed-line sentence the reply's (959); the who and side from the row (his when bound to him or untagged, typed too; any other tag or name another speaker's; its own `me`); a repeat is code's `[same words as line k]`, one speaker's whole line again, 0.75 of each line's words (`same_line`, 968); past 280 chars `[cut]`. A thought files line numbers under his/mine/other and `seen` scenes apart: a number not shown or a turn in `seen` is dropped, a line under the wrong side drops the thought; `turn_ids` and the `Just noticed` source come from its cites (956). Feeling causes as 703. `subconscious.py` (`number_talk`, `check_cites`). |
| 4 | the night's note: what the absent hours did reaches him (`correspond`, nightly ORDER 70) | LIVE | A model-free leg of the nightly pass, run after interests and goals, gathers what the robot did since he last left (sourced resolutions, goal steps, the night's new goals and interests by title, things remembered, ideas and wonderings, the briefing's story count), each with its row id, and writes one `night.note` row. A gather with something in it mints one agenda item of origin `night`, at most three template sentences, whose shelf ends six hours after his first visit following the night and which never spends while he is away; the Self block says `Overnight: <n> things; the note is on my agenda.` until it is raised or expires. A gather of the briefing alone is no note. The same landings let one day's subject from his turns mint a weak interest and made the night's goals cite his turns by id. Code: `mind/correspond.py` (nightly ORDER 70, `AFTER` interests and goals, `ORIGIN` night, `VISIT_SHELF_S` 6 h, `SENTENCES_MAX` 3, `gather`, `agenda_items`), `brain/context/self_block.py` (the `Overnight:` line), `mind/interests.py`, `mind/goals.py` (`his_turns`, `retire_uncited`). Landed: `4f4a5ac2`, `007888ae`, `3f382c25`. |
| 4 | the inner life's scheduled jobs: their caps and the quarter hour | LIVE | Each scheduled mind job runs under a wall cap; a run over it writes one WARNING naming its call. A loop hold of 1 s or more logs every thread's stack once (796). His turn's store work is off the loop: history read ahead whole, `/health` read on a thread, writes through one ordered store writer (798, 798b). The moment's read-ahead keeps each held read until a store hook marks its rows changed, then reads only the marked keys as one row and freezes once; another process's commit (the writer's `data_version`) re-reads them whole, and one call is re-read every 30 s; `/health.social.read_ahead` gives rows and bytes per prefetch (805). Reads ordered off their filter have plans pinned to the live statistics. Code: `loop_watch.py`, `store/read_ahead.py`, `store/store.py` (`query_one_row`), `context/history.py`. |
| 5 | affect at the moment's gate: it scales every remark | LIVE | Three factors, each 1 + 0.5 x a `mind/gate.py` term (698, Ryan: "half the suggested effect"): mood 0.75 to 1.25 (readiness, designed 0.5 to 1.5), connection need 1.0 to 1.1575 (designed to 1.315), taste 0.8 to 1.2 (designed 0.6 to 1.4; 5.3's second row); product 0.6 to 1.736, capped at 1.0 in quiet hours (rule 140). It multiplies every want's value while a known person (`id:`, `anon:`) is present, aimed or not (698b, Ryan: "Mood should scale every remark"); the aimed gain is a flat 0.25 again. Exempt: an obligation, a correction of its own reply; absent and resting unscaled; a drive zero at its own value stays zero. Rows carry `affect` (terms, sources, factor, value after); Speaking up shows them. Code: `social/moment.py` (`AFFECT_SHARE` 0.5, `GAIN_PRESENT`, `affect_terms`, `affect_why`, `felt_drive`, `Gate._affect`). |
| 5.1 | mood, episodes, stance; mood pushed to the body | LIVE | Slow layer pulled to rest (`slow_return`, 48) under a fast offset held to its room; nothing banks at a cap (847). A trace fades in 30 min, renews toward 4 by shape, multiplier `1+2(1-e^(-x/2))` under 3, one exchange under 0.36 (948). Bands about rest, neutral within 0.10 (848). Felt pushes: unanswered line, dismissal, failed tool, engine down (`engine.down`/`engine.up`), a lost reply (`reply.lost` `fault`/`withheld`, 849; inside a down spell only the spell, 849b). Moves: `mood.move` or `mood_history`. Code: `mind/src/mind/mood.py` (`renew_trace`, `trace_mult`, `felt_row`), `brain/src/brain/mind_loop/felt_faults.py`. Decisions: 231. |
| 5.2 | needs (drives) | LIVE | Per drives tick: connection (presence-weighted min since his last voice or web line, full at 120), stimulation (75 to 210 min since engagement), growth (since the growth anchor, full at 1.5 d). 919: each solo act eases them by a share sized by its yield (`mood.RELIEF_SHARES`, reasons beside them), never a full reset; only his exchange clears connection; a decaying episode no longer moves the anchor; a finding kept while lonely weighs on its telling. Night curve on `BRAIN_REST_CIRCADIAN`. Code: `mind/src/mind/drives.py`, `mood.py` (`relieve`), `residents.py`. Decisions: 83, 86, 219. Landed: `d5718d52`. OPEN: boredom is zero 21 to 6 while the need ramps. |
| 5.3 | taste store; opinions nightly | LIVE | Tastes come from its own voiced verdicts (930, 930b) by cited row; 945's `target_is` sends a state of its own to `mind.circumstance`. 947a: one answer per thing per exchange; twins and judged joins are pointers (`joined_into`). 947b (0427bdf03), applied 2026-12-12 (`depth_on`, 495 occasions): one occasion per exchange at its own time, fixed s 0.6; L = K + R (R fades 21 d, K kept by spaced returns), freshness F; readers take `felt` or `pull`. 970 (a47628c05): one occasion per exchange across a join; a repeated line is `repeat_of`. 949: the miner also runs at each exchange's close (`BRAIN_MIND_TASTE_AT_CLOSE`), cancelled by his voice; the raised-taste match closed unbuilt (`bench/949/`). GAP: rule 52 matches by words; a phrase label can hold several things (417). Code: `mind/taste*.py`, `brain/mind_loop/loop.py`. Decisions: 400, 414, 415, 417. |
| 5.3 | taste at the gate: what it spent itself on, its opinions, and what its passes found | LIVE | A want from a record (topic, curiosity, goal) is read by its id: spent = ln(1+passes+steps) + 0.5 ln(1+reinforced) + ln(days) + ln 2 if taken up; taste = x/(1+x), x = spent x yield/1.486; left unanswered -0.7665 (707). A want with no record takes the nearest opinion at cosine 0.78+, embedded when made. YIELD (712): each pass leaves on the record whether it found something new against what it holds (words, and a finding within cosine 0.88 of one it holds is not new); the best recent one, halved every 2 passes, gives x0.25..1 on its agenda value (after 711's worth, before 698b's affect) and its spend; one new finding restores it; every pass on a topic feeds 484's offer bar. Code: `mind/spent.py`, `mind/recent_yield.py`, `mind_loop/want_taste.py`, `yield_near.py`. |
| 5.4 | soma vitals | LIVE | Soma ticks every 10 min over nine vitals (sight, room-sense, mind, memory-pressure, disk, motion, heat, motor-fault, head-follow), with hysteresis and a Self-block line while one is off; each beat is a moment, held while muted or resting (653), and every tick writes one `soma.tick` row with each vital's reading, status and bad count (745). Room-sense reads bad once `room_now` is older than 12 of its writer's 5 s periods (60 s), degrades at once, names the missing stage, and the residents spin arms a tick when the row crosses that bound (745). Mind probes the engines (656); heat and motor-fault name the joint (655); disk carries both boxes (661b). Code: `mind/src/mind/soma.py` (`TICK_EVENT`, `IMMEDIATE_DEGRADE`), `mind/src/mind/vitals.py` (`ROOM_UNKNOWN_AFTER_S`), `brain/src/brain/mind_loop/loop.py`. |
| 5.4 | rest depth, the name gate, the sleep rule | LIVE | Rest is a wakefulness scalar that decays (faster at night, on the night curve) into drowsy, resting and a continuous depth. From depth 0.3 the robot is quiet: no bid, latched until a wake lifts it above the drowsy line, so a stir does not reopen it. Only a person reaching for it wakes it (his voice, the console, a presence greeting, a timer); a run the robot started itself never does, and an unnamed arrival while a named person is present does not. A rest ends by itself: one sleep need builds to full in 180 min awake and is spent in 30 min resting by day, held unspent while the night curve is at its height (23:00 to 07:00); spent, wakefulness rises on its own. By day it is a shallow doze shown at half the sleep pose; the full pose comes only from deep sleep (0.4). How it woke is one push on the mood's fast layer: rested, groggy, or neither. The rest beat names its cause. Code: `brain/src/brain/turn/gates.py` (`RestScalar`, `REST_TAU_MIN` 60, `QUIET_DEPTH` 0.3, `REST_NEED_BUILD_MIN` 180, `REST_NEED_SPEND_MIN` 30, `REST_DOZE_FLOOR_W` 0.10, `REST_DEEP_AT` 0.4); `brain/src/brain/turn/states.py` (`WAKE_TRIGGERS`); `mind/src/mind/mood.py` (`RESTED_LIFT`, `GROGGY_DIP`); knobs `BRAIN_REST_CIRCADIAN`, `BRAIN_REST_TAU_MIN`. Decisions: 69, 198, 220, 238. Landed: `e4b8ef7b`. |
| 6.1 | goals and projects | LIVE | Self-set goals, minted at night or by day, no count cap; ~24 steps a day (219). A `project` of its own (385) gets a Tier A plan of 3-7 checkable stages, harder to start the more are held (386); a step writes a `page.work` row, a moved step keeps momentum (913); it closes on a final section, told once (914); he can hand it one (915). Night and day passes carry a `project` slot apart from `new` (916), shown only its own ground (924): interests it worked, by work and recency; questions and findings of its own on pages of the world, never the camera's or his. The row keeps the slot's answer; a `new` project on his turns alone stays ordinary. JSON calls send presence 0. 920: a web step about him is a recall or watch. Code: `mind/src/mind/goals.py`, `mind/src/mind/projects.py`. Decisions: 143, 144, 385, 386. Landed: `e0ee4c31`, `1f51e65c`, `3f382c25`. |
| 6.3 | intentions | LIVE | One ledger holds when-X-do-Y intentions, tasks with a time and timers. The robot sets its own through the `intend` tool or a 'when X, do Y' wondering of the inner life; triggers are a closed set (he arrives, he leaves, a conversation ends, a new object, music starts), a clock is refused, and an armed row is offered to the agenda for 30 min and fired before the act. A task carries a schedule (once, daily, weekdays, named days, weekly, every N days); the clock only makes it due, its want grows steadily with no cap, and 'later' eases it. One owed to him is raised at an opening, or at the first pause if it comes due while he is in the room, passing 'be quiet' and waking a drowsy robot; the robot's own waits. A timer fires at its time whoever is there, after a reply in flight, and is retried up to 3 times saying how late. His stated commitments are extracted, held 14 days and promoted nightly. Code: `mind/src/mind/intentions.py` (`WHENS`, `DOABLE`, `ARMED_SHELF_S` 1800, `TASK_HIS_WANT` 12.0, `TASK_OWN_WANT` 6.0, `TASK_GROW_S` 12 h, `EASE_HL_S` 3600, `TIMER_TRIES` 3, `REFRACT_W` 2.0); `brain/src/brain/mind_loop/timers.py`, `room_tasks.py` (1 s jobs, no knob); `brain/src/brain/tools/memory.py` (`intend`, `task`); `mind/src/mind/route.py` (`INTENT_TTL_S` 1200); knobs `BRAIN_MIND_INTENT`, `BRAIN_MIND_INTENT_TIER`. Decisions: 192, 198, 200. Landed: `26d915f3`, `1b4f1584`, `ce81c19c`. OPEN: the first live `intend` call or inner-life plan has not been read. |
| 6.2 | curiosity | LIVE | Open questions in four classes, uncapped; pursued by look, search or asking. His answer resolves it only if a line he heard asked it (715); a rebuff or challenge closes it as not his (654, 716). A PREMISE-DENIAL closes it too, counts as a brush-off, retires a page gap line and closes the sighting (726). WORTH (711): a kind; a passing moment x0.6, let go at a day; his body x0.5, gone in an hour (723); Tier B joins x0.8..1.2. CAMERA ALONE (726, 726b: by `telling`'s grounds; 726c: his words count if on its point; 741b: a finding never clears an ask, a tell only if it states it): words only if it JOINS a held line not the camera's (its own on a seen row is), sharing a subject word, or is UNUSUAL (a new label, an arrival, a wholly new notice 1.0; a seen activity 1/sightings). Code: `mind/worth.py`, `mind_loop/ask_worth.py`. Decisions 214, 239, 256. 790: he can have a question of its own taken back: `forget_fact` takes its `curiosity.*` key (shown beside its own line, `own_line.source_key`), 677's consent or his withdrawal word after its own line of the last 600 s; the row is archived `retracted` with `taken_back` and one `curiosity.taken_back` row, unfiled from every page now (`page.unfiled`) and never filed again (`pages.collect_keyed`); nothing deleted (`mind/curiosity.py:take_back`). |
| 6.2 | a question he has answered is closed and not asked again (725 to 725d, 727, 879, 889) | LIVE | Each spoken line is booked for what it asked (`mind.voiced`) by meaning (bge-small, 0.65). After his turn one Tier B call sees the booked rows and the nearest open rows; the engine serves it ahead of ambient Tier B work (`wire_priority` 0, still ambient to the brain) and one cut by his turn or timed out is made again once after it (889). A question asked aloud closes on his next turn, statement or not; every other close (neighbour, sweep, RESOLVE) needs a statement quoting his words on THAT question, a "did" his yes or no or two of its words (879; decision 375). An overheard turn resolves nothing. "Already answered" matches stored QUESTIONS only (879). 727: a reply's opening question he answered is dropped. Code: `mind/voiced.py`, `mind_loop/curiosity_answers.py`. Decisions 239, 339. |
| 6.4 | rituals | LIVE | Two seeded beats, the morning greeting (his first presence 07:30 to 10:30) and welcome back (after 48 h away, stretched by his cadence), and candidates confirmed after three occasions on three days; claimed before the words, honoured once, reconciled after 360 s, spaced by pressure, no active cap. 678's morning-briefing beat is CLOSED, kept, never fired (678b): the briefing is his daily task in 6.3's ledger, made by `briefing_summarize` at its first summary after the nightly window, yesterday's open one missed by 513's rule, ended when a reply that tells it is SPOKEN to him on any turn, tool or not (960: the speech outcome writes the one `given` mark every offer reads, a start settles it from the record, a part spoken leaves only the rest offered), on his "you gave it to me" (given, never stopped), raised, or skipped; 'stop the morning briefing' is one setting the job reads. Code: `mind/rituals.py` (`CLOSED_SEEDS`), `mind/intentions.py` (`make_briefing_task`, `briefing_given`, `set_briefing`). Decisions: 83, 187, 192. |
| 7.1 | the three context tiers | LIVE | A turn's prompt is three tiers. The sealed prefix: the identity files, read at boot and again at the 04:00 re-seal (the soul, 7.1's row), and the daily prelude with one sentence that a misheard word is read by what fits, said with or without a known person (`mind.common.MISHEARD_WORD_LINE`, 775), one that a line of his marked (typed) is exactly what he wrote, his other lines a transcript that can be misheard and a typed line straight after one often his correction (`mind.common.TYPED_LINE`, 959), People I know (its names line only) and `## On my mind` (up to three preoccupations and three curiosities, intentions with a perceivable trigger, an instruction that it is background, not something to say; no goal), built at boot and 04:00 and re-sealed off-turn only when its text changes, at most every 15 min; an item on a subject the robot lately spoke on is held out and given only to a turn of his on it. The history: his lines under his bound name (held while the room holds him, 600 s), an untagged typed line under his name, and a typed line headed `(typed)` from `turns.source` in the region, the tail and his last line alike, fixed as written (`mind.common.said_head`, THE TALK's renderer too; 959), overheard lines as `heard in the room` or `the music`, the robot's own notes marked not speech; the conversation's end is held out as the message tail, its hold read with the build's other reads off the loop at his commit, and kept where it was when that read is not there (793); a recalled line carries the same label and whether a reply was said aloud. The uncached tail: Now, the room, Self (the goal only on a turn on its subject), the inner life's last thought once, under 2 h old, and its own unprompted line until he changes the subject; on his voice turn whose listens differed in words, the other listen's reading as one line after his words (779). A brain note to a turn sits in the system position, never as a user line; every stamp is in the robot's zone. Code: `brain/context/assembly.py`, `blocks.py` (`ON_MY_MIND_HELD_AT`, `THOUGHT_MAX_AGE_S` 7200), `self_block.py`, `history.py` (`row_label`), `mind_reseal.py` (`ON_MY_MIND_RESEAL_MIN_S` 900), `brain/turn/binder.py` (`room_holds`); knob `BRAIN_CONTEXT_LAST_THOUGHT`, default on. A turn of his that `context/invited.py` reads as asking what is on its mind gets a tail section (`assembly.INVITED_SLOT`): the agenda's one item with held items included, two findings, two recent thoughts; a reply on it is a raise, origin `invited`; tool `on_my_mind` (641). Decisions: 128, 151, 189, 191, 197, 241. Landed: `d508bb53`, `74e17553`, `5c7aed95`. OPEN: a relationship line in Self is not built. |
| 7.1 | the standing instructions, the reply's tag, a barged line in the record (718, 841) | LIVE | The sealed identity text names only what runs (`[EMOTION:x]` and `[LOOK:x]` the only tags; census `tests/rules/test_718_...`). A turn answers what he said: one sentence and its `[EMOTION:x]`, at most 709's lively sentence, said once; Body Language says the tag plays on the head and antennas, names the eleven, one after the first sentence (841: tagged share 95% to 29% of model replies 11-29 to 12-06, none lost downstream). Wakes in plain words, bare `STAY_SILENT` (788); head labels dropped (792). A barged reply is sealed as heard. Code: `prompts/AGENTS.md`, `context/history.py`, `mind_loop/speech_outcome.py`. Decisions 319, 320. |
| 7.1 | the soul (SOUL.md) | LIVE | A view over `mind.self.*`: a SELF line, loom about itself, a stood concept taste, his "you're X" (one piece of evidence). Strength grows per distinct day of lived rows; a cited turn of his counts as the reply said in its run, a taste's receipts are its voiced turns (789); ITS OWN REPLY IS READ AS SAID (957, decision 402; the rests-on gate 957r was closed on its dry run, `bench/957/`): the inner life's grounding and conversation blocks label it `you said (out loud)` with one `deliver.SAID_NOTE`, and the subconscious prompt and the digest's ninth rule say the same; each offer keeps its raw refs, and the Soul page counts offered, resolved, unresolved. Halves in 90 days; 0.4 stands; seeds 0.5 leave only by a stood contradiction. A night's Tier A call writes one sentence and code places it (a drop makes no call), the rest byte-identical by construction (806); the 04:00 rebuild re-seals. The first three changes, and any to a seeded sentence, wait for his approval; his sentences, title and floor are out of reach; freeze, versions kept. Code: `mind/selfhood.py`, `console/soul.py`. Decisions: 220, 259. |
| 7.2 | recall (warm memory legs in the first request) | LIVE | Quick recall per turn (floor 0.35): a warm matrix of standing turns, vec0 before it on their side table (942). Memory legs (pages, facts, open asks, marked moments) start on his stable partial, refreshed on write, vectors in `memory_vectors` (799c). A row that no longer stands is no line (940): a withdrawn or lapsed fact (0036), a dropped ask, a retracted question or finding. A page is read by its index row (941); the roster, standing people only (0034). Findings: standing side tables kept by the four writers that kill one (0037); a moment stands unless its turn was superseded (943c). A cut-off structured call is one countable gateway row (943e). Goals, asks, tastes: standing rows, a retired taste off the turn (943d). Code: `context/warm_memory.py`, `context/recall.py`, `tools/memory.py`, `mind/pages.py`. Decisions: 83, 202, 352, 393. |
| 7.2 | a position on a page (reasoned opinions O1-O3; its view rides, is told); where a page begins; what goes on one; a link's ground | LIVE | Own field, never in the card: two Tier A calls as itself (865); ONE held want (864); `brief` rides a TESTED card in its own room. Placement is judged by MEANING, one Tier B call, never minting (932), written as judged (953); a lone read waits (922). A link follows its ground, withdrawn by row (935a, 942). Overheard talk is never what a page knows (961): its own section, unseen by the card writer, marked unconfirmed; it grounds and mints nothing. A merge needs a code tie (card cosine 0.83 or name 0.85) before the judge, who may only refuse; no card revives a folded page; `page.unmerged` by tool (964). A card's gist, summary and lines (and a digest's lines) are what the writer is asked for and kept whole to twice that; past it cut at a sentence end, else a whole word marked, counted `card.cut` on the pass row; the ceiling is measured on the guard; the cards the old cut left are counted and made due by tool (972). Code: `mind/position.py`, `mind/pages.py`, `mind/page_cards.py`, `mind/page_links.py`, `context/page_reads.py`. Landing: 762 to 972. |
| 7.3 | the nightly becoming and its pool | LIVE | A pool runs the faculties in one order, each stamped `nightly:<leg>@<date>`; a held call waits and is asked again. The digest reads the whole note day, in parts by its spans (853), each turn row shown with its token, speaker and local time; overheard talk is its own block and comes back in its own section; the summary opens with a line counted by code; a split day is joined by one final call (952c). Cites are data, unchecked. 974: each field's size is what the prompt asks; the schema's bound is a guard at twice it and the ceiling is measured on it; a text that reaches the guard is kept, cut at its last sentence end or else its last whole word with a mark, counted `texts_cut` on the digest row, never dropped. A `remake` mark has its date comprehended again. Code: `mind/cited.py`, `common.kept_whole`, `becoming.py`; `tools/catch_up_974_digest.py`. Decisions 201, 202, 375. |
| 7.3 | a failed nightly leg is retried for the same date | LIVE | A leg that failed with no model ever answering (the engine unreachable, or a hold the window outlasted) is stamped `deferred`, not `error`, and its date is offered again at later windows, oldest first, for at most three attempts inside a three-day lookback; after that it is `abandoned`, a gap its dependants can see. `error` keeps its meaning: the leg reached a model and did not do its job. `abandoned` is terminal and not success, reached by exhausting attempts or by a one-off repair that names its reason (the two legs frozen before the fix were closed that way). A night ended by a hold spends no attempt (the row above). Code: `mind/src/mind/nightly.py` (`deferrable_why`, `owed_dates`, `abandon_exhausted`, `STATUS`; `RETRY_MAX_ATTEMPTS` 3, `RETRY_LOOKBACK_DAYS` 3, `ABANDON_LOOKBACK_DAYS` derived as the lookback plus 1), `mind/src/mind/becoming.py` (`call_json`, `UNREACHABLE_PREFIX`). Landed: `b136ea96`, `fedf75064`, `f048d2d27`. OPEN: the ceiling of three is a choice, not a measurement; at the last read the abandon walk had never fired on the live store. |
| 7.4 | episodic, people, weekly reflect; eras NOT BUILT | LIVE | Day episodes, threads and a closing week's chapter, read on request by `recall_memory` `day`/`week`; raw days archived after 21. An episode keeps the digest's cited claims (each line's row tokens) and its overheard section as its own last line, never under People or Felt (952). A person's record: at enrolment or, faceless, for someone he names; a relation or fact stands on his cited words. The weekly reflection has no reader; eras none. Code: `mind/episodic.py` (`digest_text`, `OVERHEARD_LABEL`), `people.py`, `eras.py`, `reflect.py`. Decisions 125, 203, 205, 375. OPEN: `forget_person` not offered (203). |
| 8 | reflective tagging; voiced-only writeback; read-only at the registry | LIVE | A world-changing tool is refused on a turn the robot started (`refused_read_only`). An inner-life pass may only `note_curiosity` and `remember_fact`, as `standing: thought`; one worded as his statement needs his turn (738). Its question cites what recall gave it on the point, each row in its standing (a thought-fact traced to its seen row), a web read as found only if the note holds some of it, and a scene pass's seen row (741b). A line it starts states as fact about him only what he told it or it read (741, `l4.unfounded_premise`); cited scene events are the camera's. Its errors and workings stay private (740). A withdrawal needs his asking turn (677). Code: `registry.py`, `memory.py`, `telling.py`, `l4.py`. Decisions: 70, 214, 331. Landed: 741, 740, 741b. |
| 8 | the echo cut | LIVE | No reader of the scene re-reads a previous caption as evidence of the room. The context withholds any gist older than `GIST_MAX_AGE_S` 180 s; the L4 `scene_brief` passes counts and closed enums only, `interruptible` excluded; the gist captioner is stateless; preoccupation's anti-echo floor is `MIN_BEATS` 2. The robot's own `role='user'` rows never reach the inner life's heard window: the filter keeps `HIS_TURN_SOURCES` (`voice`, `web`) and drops the rest, `overheard` by design. Code: `brain/src/brain/context/blocks.py`, `brain/src/brain/social/l4.py` (`scene_brief`), `perception/src/perception/gist.py`, `mind/src/mind/preoccupation.py`, `mind/src/mind/residents.py`. OPEN: `apply_self_effects` writes four moment sources the firewall's set does not hold, so those moments are not flagged reflective; bounded, because its only caller is the superseded `mind_propose`. |
| 8 | thinking is never spoken | LIVE | No thinking or his line read back. Tier A pre-closes `<think>` (text plans); out: tagged spans, lone `</think>`+unsaid before, `Thinking:`, untagged plan heads (`reply_thinking`). A head, lead tags too, held by sentence, decided on its prefix, any split (`[` 41 max): thinking if planning/naming the turn; narrating him or machinery (`MACHINERY_NOUNS`, prompt nouns not his; kept on his why/how) goes with tags, then suspect by paragraph till said to him, turn talk out; vocative, "He's right", "She", 398's read-back kept. Wording only (11-29 3/148 leak, 701 20/23 held). His label+colon at the head go, words after, tags stripped (692). His turn, no call, none said (reasoning/empty/tags/read-back), silence unruled: tools-free step, reasoning on `reasoning`, 2nd counted, onset cancels (676). Code: think_filter.py, echo.py, _answer_silent. Decision 193. |
| 9 | memory, camera, briefing, deep think, enrolment tools | LIVE | One registry: memory, `camera`, `deep_think`, `enrol_face`, `rest`, web search/fetch, `briefing_read`; schemas closed at `ToolRegistry.execute`; a `tool_call` row each. `camera(target=...)` takes a roster object, a person here or a direction (else refused), holds the head there (`GazeRelay.hold_look`, one `gaze.hold`; tracking, policy, idle withheld) till the pose settles, releases on the frame, a failure or his voice, no timer; a bare call after its reply's `[LOOK:]` holds it. After a call AGENTS.md asks 1-2 sentences from the result, no retelling, more only if more; an asked-for briefing or reading is whole (709). Code: `tools/camera.py`, `body/close_look.py` (`AGREE_DEG` 5.7, `STILL_ROWS` 3), `body/gaze_relay.py`, `integrations/briefing.py`. Decisions 72, 91, 96, 252. Landed `ce81c19c`, `1074f85e`, `3655648a`. 790: a removal he asks is held to its terminal; a reply claiming it done or under way with no write tool run is not spoken and is re-asked once, tools offered (`engine.CLAIM_DO_IT_NOW`, `promise_continued` kind `claimed_write`); TOOLS.md says it can take back a fact or a page line and cannot erase the record of the conversation. |
| 9 | the mute by his voice: the phrase, or the reply's tool (501, 511, 882) | LIVE | "Mute yourself" and its two variants are read at the gate, ahead of the model, and his turn carries one short acknowledgement (501). Asked in other words, the reply may call `mute_microphone` with `his_words`, which must occur in his turn as transcribed, else refused; it is offered only on a reply to his voice or web turn (the list stays the head, decision 70; elsewhere the call is refused and a read-only tail names it), and not when the phrase fired (882). Either way the mute goes on when the acknowledgement drains, and his words over it take it back (511). The `body.mute_by_voice` row names its `route`, `phrase` or `tool`. Code: `social/addressing.py`, `turn/gates.py` (`note_mute_tool`), `tools/mute.py`, `body/mute.py`. |
| 9 | home automation (Home Assistant's four typed tools) | LIVE | Home Assistant's four typed tools (`ha_list_areas`, `ha_list_entities`, `ha_get_state`, `ha_call_service`) are offered while the probe reads the house reachable with `HA_URL` and `HA_TOKEN` set; without credentials the family is not registered. Calls are held to an allowlist of (domain, service) pairs with no payload beyond a light's brightness; sensors, people and trackers are read-only. Code: `brain/src/brain/integrations/home_assistant.py` (`DOMAINS`, `ALLOWED_SERVICES`, `CALL_TIMEOUT_S` 12 s). OPEN: his first house request was unread when the row was written. |
| 9 | Roon play | LIVE | Asked-for music goes through eight closed-schema Roon tools, offered once the extension is paired. `roon_play_music` is "play X" in one call; asked for an artist it plays ONE album by its `Play Album` `Play Now` (one he played before, by `mind.music.albums_played`, else a main album) and says which; `shuffle` (validated, `bad_shuffle`) only when he says shuffle or mix, `Start Radio` only when asked (brief 658, decision 258). The albums are found wherever Roon lists them: every page of the artist's page, one heading level below it, else the search's `Albums` rows naming the artist, library before the streaming service (`found_in`); a service artist's search hit is only `Shuffle`/`Start Radio`, which is why every artist ask after 658 shuffled. No album anywhere is `no_album`: nothing fires and the robot asks him (856). Every read is tried twice; an unanswered play is `play_unconfirmed` and latches the zone; a route down is `unreachable`. Code: `brain/src/brain/integrations/roon.py` (`_play_artist_album`, `_albums_under`, `_play_searched_album`, `build_transport`), `mind/src/mind/music.py`, `prompts/TOOLS.md`. Landed: `81d5d42b`, `a62a173c`, `bf99edf0`. OPEN: no per-zone volume defaults read. |
| 9 | early lookups, the fold and the afterthought (spec `late-context-design-draft.md` sections 3 to 6) | LIVE | A slim Tier B pass on his stable partial (0.6 s, or a clause end) starts web and memory lookups while he speaks; at his commit the surviving ones are the run's, the commit's judgement names lookups as before; his onset cancels all but his own turn's (751). Web results fold at sentence ends, memory ones held; a fold lap's last line, after the results, quotes the words already said aloud and allows a correction only as a new sentence (909). Clause 0 aborts Tier B calls, re-run at its last chunk (673, 694). A call-less promise is continued once (670). At the last voice chunk (675b) `turn/afterthought.py` offers a correction or an addition; none after his denial or "not now" (693). Code: `turn/{late_context,engine,echo}.py`. Landed: 909 (review/909). |
| 9 | the second model beside the voice: share or hold (749) | LIVE | The console's `voice.tier_b` (Speed card), read live: `share` (default) lets the Tier B calls held or aborted for the voice run when due while a reply is synthesised: the afterthought, the after-exchange judgement and the appraisal start at text-final; the subconscious, the follower's note, the history fold and the early lookups are neither held by the audio hold, aborted by a reply becoming certain nor yielded to clause 0; they wait only while his turn is in flight. `hold` is 673/675b's, the way back. His speech onset cancels what it cancels under either. Code: `gateway_voice/tier_b_yield.py` (`sharing`, `set_mode`), `scheduler/hold.py`, `gateway/gateway.py`, `console/knobs.py`. |
| 11 | the console's per-faculty views | LIVE | One page, three modes: Home (the map over World, Perceive, Feel, Think, Act, Remember), Live, Settings; each stage page has a card and a picture over each table (339). Speed shows each run's stages (672); the chat log draws what followed each turn (691). A page shows kept links only, people's pages apart from subjects; refused, withdrawn and proposed pairs sit in one collapsed list (937, 958; decision 403). The task list shows a recurring task's today (958). Tastes show like or dislike, strength, lasting, recent and freshness, and a row opens to its occasions, wordings and what was joined in; Projects have their own section beside Goals, each opening to its stages (973). Code: `console/index.html`, `brain/console/` (`domain_views`, `faculty_views`, `pages_views`). Decisions: 188, 248, 250, 251. OPEN: body readings (gap 7.12). |
| 11 | the vision yardstick (780), a frozen set he labels, and its guided gesture session (802a) | LIVE | Its material is 781's scene items, each with the reading returned. Settings' Yardstick page shows what is held; his button freezes about 120 by strata once (`set_if`, hard links into `~/bench-archive/perception/yardstick/`); each answer a `yardstick.label` row, never deleted. Its Gestures card (802a, built, no session run yet) guides one: 16 gestures and 6 lookalikes labelled none, NEAR then FAR; perception keeps every frame it receives, off the tick, under `~/bench-archive/perception/gestures/` (mode 700) until the stop or the 300 s bound (so a forgotten session cannot fill the disk); each prompt a `yardstick.gesture` row, a redo superseding. Its Blind pairs card (833, built) shows 787's pairs whose two texts differ (51 of 132), one clip at a time, the sides placed per pair by the brain and no arm named; four answers and a note, each a `yardstick.pair` row with the arms resolved from the key, which stays in `~/bench-archive/perception/yardstick/blind_pairs/` (mode 700); the tally by arm only when all are answered or he asks. Code: `brain/console/yardstick.py`, `gestures.py`, `blind_pairs.py`, `perception/gestures_kept.py`, `console/index.html`. Landed: `bb02b67c3`. |
| 12 | the body plan | LIVE | Three processes on two boxes and a Pi; body 0.8.34. One limiter passes every pose last; the body turns at 25 deg of head. Speech sways the head (840). Status carries motor flags, touch, emotion, eyes, tone (655). Right antenna offline (236). 894: console `body.antennas_present` (false; v2 `antennas` frame, converge step 7): no antenna target, no release, head unchanged; while false and no robot attached, the brain's 30 s poll makes one `start-app/body` per running-with-no-app state, with a ledger row (no env flag). A motion fault is counted always, logged first, second, then once a minute. Code: `body/motion/manager.py`, `health.py`, `brain/body/app_start.py`. Built: `review/894` (brief 894). OPEN: console cards; mood posture off (629r). |
| 13 | the publish convention: `tools/push_gate.sh`, the receipt mode, the `refs/push-take/` namespace | LIVE | `make lint` and `make test` gate every push; LIGHT adds the span's clock arms, FULL also the replay arms with the engine stopped; `test-orders` and the whole-tree clock run nightly (`NIGHTLY-VERDICT`; decision 344). Test runs go through one shard runner: MemAvailable-sized, count held to one collection, nice 19, refused beside another pytest. Every clock arm (+30/+180/+400, the 04:00 edge, 01:30 local) is sharded by it under one memory cap, each shard carrying its offset (804); a red arm names its finding, not an artefact. Gates end in GATE_END; GREEN only when every stage returned 0. Code: `tools/push_gate.sh`, `tools/test_shards.py`, `tools/clock_arms.py`, `tools/pytest_clock_shift.py`, `tools/seams.py`. Decisions: 76, 122. Landed: `873e216e5`. |
| 13 | convention 10: a down engine is yesterday's behaviour, and nothing waits on one at start (862) | LIVE | A faculty that needs an engine degrades when it is down and never holds the brain's start for it. The brain's unit carries no engine barrier (the `wait-engine.sh` tier-a, tts and stt steps are gone, `deploy/wait-engine.sh` stays for `deploy/speech-arm.sh`), no engine on `After=`, and `TimeoutStartSec=60` for the start alone; the store socket, the console and the body are served at once. A model step a boot owes (the seal, the startup warm) runs once when the engine first answers. Pinned: `tests/rules/test_862_the_start_never_waits_on_tier_a.py`, `tests/deploy/test_unit_barriers.py`. Code: `deploy/brain.service`, `brain/boot_engine.py`. Landed: 862. |

**The pressure terms, read from the code (507, the tree at `3f382c25`; re-checked entire by 527 at `748a5f83`: every constant's value and every computing function as stated, and no term added by 506-526 -- 513 and 517's task want was already here, 520's question floor and 506's `own_line` are no pressure).** Every term that replaced a timer, a cap or a refusal in 477, 481, 484-487, 493, 495, 497, 500 and 505, one line each: its weight at the act, its half-life (ignored; after his take-up where it has one), what adds to it, what clears it, and the function that computes it. All but the recent-act cost, the gaze claim and the held-want recovery are `mind/src/mind/common.py:pressure` (`weight x 0.5^(age/half-life)`, from the take-up on the faster half-life; no day boundary, no count); a want at or over the term goes. Every number was read from its constant on this tree. Left out on purpose: the counts 486 made competition (goal, ritual, interest and arm caps: the weakest gives way, nothing decays), the gate's banked want pressure (`Moment.pressure_of`, which adds to drive), and a finding's want halving every `goals.FINDING_WANT_HL_S` 7 d (a want, not a pressure). The lines below carry no leading pipe, so `tools/record_check.py` does not read them as audit rows; each term's status is that of its system's row above.

term (brief) | weight | half-life | what adds to it | what clears it | computed in
---|---|---|---|---|---
said (477) | `W_SAID` 6.0 per line | `SAID_HL_S` 1800 s; `SAID_ANSWERED_HL_S` 300 s from his take-up | each unprompted line, `reach_out.spend` in `perform._words` before the words; on a spoken rung's floor (4, 5) | decay; his take-up (`last_bid.take_up_run` -> `reach_out.answered`, and 506's `own_line.take_up_run`: his first turn after the line, a short assent or on its subject, inside `cooling.WINDOW_S` and no denial, 738; a premise denial judged after withdraws it, `reach_out.unanswered`); an unspoken run's line is taken back (`reach_out.release`); a line under `SAID_PRUNE` 0.05 dropped | `mind/src/mind/reach_out.py:line_pressure`, summed by `pressure_of`; read by `brain/src/brain/social/moment.py:Gate._said_pressure`
the Self hint's `unpressed` (477) | the said term | as said | as said | the hint shows while said is under `HINT_PRESSURE` 12.0 (2 x `W_SAID`) | `mind/src/mind/reach_out.py:conditions`
episode (505) | `EPISODE_W` 6.0 per act | `EPISODE_HL_S` 1800 s; none answered | each act the gate commits in the episode (`Gate._acted`, process memory): on a spoken rung every spoken act, on a wordless rung its own (subject, rung) | decay; a new episode reads none; a restart forgets it | `brain/src/brain/social/moment.py:Gate._episode_pressure`
subject (500, matcher 504) | `W_SUBJECT` 12.0 per line | `SUBJECT_HL_S` 4 h; `SUBJECT_ANSWERED_HL_S` 30 min from his take-up | every robot line in the live session on the offer's subject (`subject.match_words` with the store's `Lexicon`); spoken rungs only | decay; nothing at all when his turn it answered, or a later turn of his, is on that subject (508's `subject.turn_on_words`; 506: a short assent, `subject.assents`, says the line's subject back); parts under `SUBJECT_PRUNE` 0.05 not read | `mind/src/mind/subject.py:pressure_on`; read by `Gate._subject_pressure`; `ON_MY_MIND_HELD_AT` (`W_SUBJECT`/4 = 3.0) holds an On my mind item (`brain/src/brain/context/blocks.py:_Sieve`)
goal raised (484 (1), 500) | `RAISED_W` 24.0 | `RAISED_HL_S` 6 h; `RAISED_ANSWERED_HL_S` 2 h from his `he said:` after it | `last_proactive_at`: a goal raised in words, and a told finding (`goals.told`) | decay; his answer | `mind/src/mind/goals.py:raised_pressure`, the goal origin's bar through `moment.ORIGIN_BARS`
recent act (481) | `RECENT_ACT_COST` 5.0 | none: falls LINEARLY to 0 over `RECENT_ACT_FADE_S` 60 s (rungs 0 to 3; speech and the mull pay none) | a `social.act` row at the same (who, rung) | the fade | `brain/src/brain/social/moment.py:Gate._recent_act_term`
act (484 (12)) | `rows.ACT_W` 2.0 | `ACT_COOLDOWN_S` 30 s; none answered | the last act on a person (the moment's `_cooldowns`) | decay; the want is 1 for a glance plus 1 per `EPISODE_RUNG1_S` 2 s of attentive episode | `brain/src/brain/social/bid.py:_act_pressure`
withdrawal (484 (12)) | `WITHDRAW_W` 2.0 against `WITHDRAW_WANT` 1.0 | `addressing.WITHDRAW_S` 1800 s; `WITHDRAW_ANSWERED_HL_S` 60 s from his next voice turn (more than `WITHDRAW_TURN_GRACE_S` 10 s after) | a dismissal | decay; his next turn | `brain/src/brain/social/moment.py:Moment.withdraw_pressure`
exploration (486) | `EPSILON_W` 2.0 against `EPSILON_WANT` 1.0 | `EPSILON_HL_S` 12 h | each exploration decision for a person, fired or not | decay | `brain/src/brain/social/moment.py:Gate.epsilon_pressure`
room-talk glance (487 (3)) | `rows.AMBIENT_W` 2.0 against `AMBIENT_WANT` 1.0 (`AMBIENT_ID_WANT` 1.5 when a roster key spoke) | `AMBIENT_QUIET_S` 300 s | the last room-talk opening | decay | `brain/src/brain/social/scene.py:AmbientGateWindow.pressure`
L4 calls (484 (11), 709) | `rows.L4_W`: words 2.0, interpret 0.5 per call | `L4_HL_S` 600 s; words `L4_ANSWERED_HL_S` 300 s from his take-up | each admitted L4 call; a words call weighs from its admission, held in flight (`l4._WORDS_IN_FLIGHT`) until its row is written at its audio's end (709); a remark's want is `act_p / floor` (at least 1), an interpretation's 1 | decay; his take-up (words); an unreadable ledger is `L4_UNREADABLE` | `brain/src/brain/social/l4.py:pressure_of`
gaze claim (493 (3)) | `CLAIM_WEIGHT` 1.0 against `CLAIMANT_WANTS` (explore/away 0.25, glance/follow 0.5) | `speaking_state.CEILING_S` 180 s | an addressing claim (`GazeRelay.claim_head` from `Answerer.address`) | the line's speech end, his answer, his leaving; a want at or over it ends it; a look-aside waits under `ASIDE_WANT` 0.25 | `brain/src/brain/body/gaze_relay.py:GazeClaim.pressure` (the same shape, its own code)
immediate reaction (485 (1)) | `IMMEDIATE_W` 2.0 | `IMMEDIATE_HL_S` 60 s | the agenda's last immediate reaction (`immediate.last_at`) | decay | `brain/src/brain/mind_loop/say.py:immediate_pressure` (terms from `inner_life.py`)
arrival (485 (2)) | `ARRIVAL_W` 2.0 against `ARRIVAL_WANT` 1.0 (`ARRIVAL_ID_WANT` 1.5 an identity) | `ARRIVAL_HL_S` 3600 s | the key's last inner turn | decay | `brain/src/brain/mind_loop/inner_life.py:arrival_pressure`
topic offer (484 (10b)) | `OFFER_W` 2.0 x the strength it was offered at | `OFFER_HL_S` 3600 s | a topic offered to a pass | decay; a stronger topic | `brain/src/brain/mind_loop/inner_life.py:offer_bar`
scene (484 (8)) | `SCENE_ARM_W` 2.0 from the last arming, plus `SCENE_PASS_W` 0.25 per pass | `SCENE_ARM_HL_S` 45 s; `SCENE_PASS_HL_S` 3 h | an arming; each scene pass that ran | decay | `brain/src/brain/mind_loop/inner_life.py:scene_pressure`
eyes (484 (7)) | `EYES_W` 2.0 per look against `EYES_WANT` 1.0 (`EYES_EVENT_WANT` 3.0 for a scene or an arrival) | `EYES_HL_S` 1800 s (`BRAIN_MIND_EYES_MIN_GAP_S`); x `EYES_NEW_HL_FACTOR` 0.5 after a look that saw something new | each look | decay | `brain/src/brain/mind_loop/inner_life.py:eyes_pressure`
subconscious met (486) | `MET_W` 2.0 | `MET_HL_S` 12 h | the connect that passed on a want | decay; the want's row changing frees it | `brain/src/brain/mind_loop/subconscious.py:Subconscious.met_pressure`
subconscious repeat (753) | a kept thought's weight, 1 per sighting | `REPEAT_HALF_LIFE_S` 1800 s; let go under `REPEAT_HOLD_FLOOR` 0.5 | a new thought, and each thought at `REPEAT_BAR` 0.78 to it while held | decay | `brain/src/brain/mind_loop/subconscious.py:hold`
curiosity bubble (486) | `CURIOSITY_ATTEMPT_W` 2.0 and `CURIOSITY_CREATE_W` 2.0, the larger | `CURIOSITY_ATTEMPT_COOLDOWN_S` 90 s; `CURIOSITY_CREATE_REFRACT_S` 1200 s | the last attempt; the last create (a cold start stamps one) | decay | `brain/src/brain/mind_loop/route_effects.py:curiosity_pressure`
held wants (481, 492 (2), 495) | each want `VALUE_PER_HELD` 12.0 | a spent want recovers LINEARLY over `HELD_RECOVER_S` 1800 s; less `pressure(12.0, HELD_NOTHING_HL_S 600 s)` after a no-op and, for `goal_new`, `pressure(12.0, GOAL_NEW_HL_S 900 s)` after any attempt | a mull that ran about it (`spend_held`); a goal step that found nothing (`held_nothing`); a proposal attempt (`goal_new_at`) | the recovery; decay | `brain/src/brain/mind_loop/inner_life.py:held_wants`
agenda raise (485 (3)) | `RAISE_W` 2.0 | `RAISE_HL_S` 12 h | the item's `raised_at`, its family's `spent_ts`; per (origin, person) for `person_pressure` | decay | `mind/src/mind/agenda.py:raise_pressure`, `person_pressure`
agenda condition (486) | `CONDITION_W` 2.0 | `CONDITION_HL_S` 3600 s | a `superseded: condition` mark | decay | `mind/src/mind/agenda.py:condition_pressure`
agenda family (486) | `COOL_WEIGHTS` 2, 4, 8, 16, 32 by cooling step; `TAKEN_UP_W` 32.0 | `FAMILY_HL_S` 12 h | a raise he did not take up (`cooled_ts`); his take-up | decay | `mind/src/mind/agenda.py:family_pressure`
ritual spacing (486) | `SPACING_W` 2.0 | `SPACING_HL_S` 1800 s | the newest beat fired, any ritual | decay | `mind/src/mind/rituals.py:spacing_pressure`
ritual fired (486) | `FIRED_W` 2.0 | `FIRED_HL_S` 12 h | the beat's own `last_fired` | decay | `mind/src/mind/rituals.py:fired_pressure`
task want (513, 517) | the want itself: `TASK_HIS_WANT` 12.0 (his) or `TASK_OWN_WANT` 6.0 (its own) x (1 + hours undone / `TASK_GROW_S` 12 h); no cap | none: it grows; "later" subtracts `pressure(the want then, EASE_HL_S 3600 s)` | a task coming due (`refresh_tasks`); "later" (`eased`) | done at an opening; the ease's decay | `mind/src/mind/intentions.py:task_want`
intention refractory (486) | `REFRACT_W` 2.0 against 1.0 (`ARMED_WANT` 1.5 armed) | the row's refractory, capped at `REFRACT_HL_MAX_S` 12 h | the row's `last_fired_ts` | decay | `mind/src/mind/intentions.py:refractory_pressure`
music start (484 (12)) | `MUSIC_W` 2.0 against `MUSIC_WANT` 1.0 | `MUSIC_HL_S` 1800 s | the last scrobble | decay | `mind/src/mind/intentions.py:arm`
feel (486) | `FEEL_W` 2.0 against salience / `FEEL_WANT_DIV` 5 (at least `FEEL_WANT_MIN` 0.4) | `FEEL_HL_S` 45 s | the last feel | decay | `mind/src/mind/gate.py:gates`
soma rebound (486) | `REBOUND_W` 2.0 against `degrade_want` | `REBOUND_HL_S` = `REBOUND_S` 14400 s | the last recovery beat | decay | `mind/src/mind/soma.py:rebound_pressure`
opportunity (484 (2, 6, 10a)) | `W_OPPORTUNITY` 2.0 against `MATCH_WANT` 1.0 (a connect's strength raises it) | the row's refractory capped at `OPPORTUNITY_HL_MAX_S` 3 h; x `ANSWERED_HL_FACTOR` 0.25 once looked | the row's last opportunity | decay; the look (`looked_at`) | `mind/src/mind/pursuit.py:opportunity_pressure`
goal step and ask (484 (3)) | `STEP_W` 2.0 against `STEP_WANT` 1.0 (`STEP_ANSWER_WANT` 3.0 while his answer waits) | `STEP_HL_S` 12 h; `STEP_ANSWERED_HL_S` 3 h from his `he said:` | the last step, ask or rewrite (`STEP_AT_FIELD`, `STEP_ASKED_AT_FIELD`, `STEP_REWRITE_AT_FIELD`) | decay; his answer | `mind/src/mind/goals.py:stamp_pressure` via `step_held`
own-hand ask (498) | `STEP_W` 2.0 | `OWN_ASK_HL_S` 1800 s | the own-step ask (`OWN_ASKED_AT_FIELD`) | decay; a spent step clears the stamp (`record_lookup`) | `mind/src/mind/goals.py:own_askable`
rhythm mints (484 (4)) | `MINT_W` 1.0 per mint against `MINT_WANT_PER_DATE` 1.0 per date recurred | `MINT_HL_S` 12 h | each mint (`mint_stamps`) | decay | `mind/src/mind/rhythm.py:nightly`
seen activity (484 (5)) | `EVENT_W` 0.3 per event, `MINT_W` 0.6 per mint | `SURFACE_HL_S` 3 h | each surfaced event; each mint | decay | `mind/src/mind/seen_activity.py:_bar`
reflective faculty (484 (9)) | `FACULTY_W` 2.0 against 1.0 (mind_say's arrival `ARRIVAL_WANT` 2.5) | each faculty's refractory, handed to `due` as `refractory_s` | the faculty's last pass that ran | decay | `mind/src/mind/residents.py:due`
mood object (484 (10c)) | `OBJECT_W` 1.0 against the class's `abs(charge)` | `OBJECT_HL_S` 3600 s | a class's last reaction (`object_seen_at`) | decay | `mind/src/mind/mood.py:object_appraisal`
mood slow layer (rule 13, 848 (2)) | the distance `d` from the baseline; every nudge through `soft_add` | `HL_VALENCE_MIN` 240 min, and a pull growing with `d`: `d e / (1 + c abs(d) (1 - e))`, `c` the console setting `mood.slow_return` (default `SLOW_RETURN` 48, read each tick) | arrivals, music, objects, curiosity resolves, goals, replay residue (`nudge`) | decay toward the baseline | `mind/src/mind/mood.py:slow_return_decay`, `decay_state`
mood trace (627, 847) | each push's strength times the share that landed (none at a cap) | `HL_TRACE_MIN` 30 min | a push for its cause; it multiplies the next push the same way (`1 + abs(trace) + TRACE_CROSS_W` 0.25 x others) | decay; a push the other way unwinds it by what it applied | `mind/src/mind/mood.py:push`
mood: its line unanswered (848 (3)) | `UNANSWERED` = `DISLIKE` (-0.06, +0.03), cause `<who>:left it unanswered` | the fast layer's 10 min (valence), 12 min (arousal); its trace 30 min | a `social.own_line.unanswered` outcome | decay | `brain/src/brain/social/own_line.py:_not_taken_up` -> `mood.felt_row`
mood: dismissed (848 (3)) | `DISMISSED` = `DISLIKE`, cause `<who>:sent it away` | as above | a `social.dismissal` row that withdrew it | decay | `brain/src/brain/turn/gates.py:GateStack._dismissal_row` -> `mood.felt_row`
mood: a tool failed (848 (3)) | `TOOL_FAILED` (-0.03, 0), cause `self:<tool> failed` | as above | a `tool_calls` row with an `error`, a read-only refusal excepted | decay | `brain/src/brain/turn/engine.py:RunEngine._record_tool_call` -> `mood.felt_row`
mood: its engine down (849) | `ENGINE_DOWN` = `TOOL_FAILED` (-0.03, 0), cause `self:my thinking went offline` (tier a) | the fast layer's 10 min (valence); its trace 30 min | a down spell opening (842's `_note_unreachable`), one `engine.down` row (tier, spell, reason); its close is one `engine.up` row (spell, `length_s`) and pushes nothing | decay | `brain/src/brain/gateway/gateway.py:ModelGateway._note_unreachable`, `_reached` -> `spells` -> `brain/src/brain/mind_loop/felt_faults.py:engine_spell` -> `mood.felt_row`
mood: a reply lost (849, 849b) | `REPLY_LOST` = `TOOL_FAILED`, cause `self:a reply of mine was lost` (`fault`) or `self:a reply of mine was held back` (`withheld`) | as above | one `reply.lost` row per run (run id, reason, cause): at the terminal of a run on `REPLY_TRIGGERS` that ended ERROR or FINAL on 534's lost line (`fault`), none while its tier's down spell holds (842's notice and acks are the spell's own, 849b), or SILENT with the remark hold's line REFUSED by its line checks (`withheld`; the length bound and an afterthought's drop none, 849b); a TTS drop (`tts_unavailable`, `fault`); a finished reply no socket spoke before his next turn (`fault`, 893); an ABORTED run (his barge-in) none | decay | `brain/src/brain/turn/engine.py:RunEngine._note_reply_lost`, `brain/src/brain/app.py:Brain._addressing_reply_unspoken` -> `felt_faults.reply_lost` -> `mood.felt_row`
mood: time alone (848 (3)) | off the arousal baseline: `ALONE_FLAT_MAX` 0.18 x `x^2 (1 + c) / (1 + c x)`, `x = 1 - e` | `e` on `HL_AROUSAL_MIN` 90 min; `c` = `mood.slow_return` | the waking minutes since the room was last empty (`empty_since`) | anyone arriving clears `empty_since` | `mind/src/mind/mood.py:alone_flat`, `arousal_baseline`
page revision (546; WORKING VALUES, not measurements: design 3.9 (b)) | the want: `WANT_PER_DAY` 0.1 per day since the card x (1 + the page's `abs(charge)` + `WANT_PER_OPEN` 0.5 per open question or live goal), no cap, plus `JUMP` 1.0 per event, against the bar: `BAR_BASE` 1.0 + `BAR_RAISE` 2.0 from the last rewrite | the bar's raise: `BAR_HL_ACTIVE_S` 7 d (an active page), `BAR_HL_QUIET_S` 56 d (a quiet one); the want grows and does not decay | a rewrite (`card_at`) raises the bar; time since it grows the want; a jump (`page_cards.jump`): a cited row withdrawn or replaced, a `valid_until` passing (both through `page_cards.strike`), a row under a live digest leaving the page (547: `page_cards.restale`, once per digest going stale), a goal on the page closing (`pages._note_closed_goals`, once per goal); 548: a proposed link (`page_links.PROPOSED_JUMP` 3.0, the whole of the highest bar, so the page is due the next night; 772: proposed only between two pages each among the other's `RELATED_SHOWN` 3 nearest over all live pages and at or above `LINK_FLOOR` 0.35, and a page left with no pending proposal loses the jump, `drop_proposal_jump`), a linked page rewritten (`page_links.LINKED_JUMP` 0.25, once until spent, not from a quiet link) | the rewrite it brings about spends the jumps and raises the bar again; no count per night, no weekly job; the leg's deadline leaves the rest due, first the next night (`unreached_at`); 553: a card whose reply does not parse on its one retry is not a rewrite, so nothing is spent and the bar is not raised, and it goes first the next night too (`card_failed_at`, cleared by the card it brings about), with no count of failures across nights and no term added; 955: A CARD IS DUE ONLY WHEN ITS PAGE CHANGED: a carded page is due only when it gained a member since its card (`dirty`) or holds a proposed link or a closed goal to answer (`owed_answer`); the want against its bar no longer makes a page due on its own (it is kept on the run record), `digest_due` distils the next span once a night without cutting the card (`digest_owed`), and a card the cite check refused is not asked again until the page holds a member the refused call was not asked over (`card_refused_on`, cleared by a written card) | `mind/src/mind/page_cards.py:want`, `bar`, `wants_card`, `owed_answer`, `refused_unchanged`, `digest_owed`, `due_pages`
page link strength (548; WORKING VALUES: design 3.4) | `LINK_STRENGTH` 1.0 when kept, plus `LINK_RAISE` 0.5 per new shared row or a writer's keep again, at most `LINK_MAX` 2.0 | `LINK_HL_S` 30 d | a link kept (a shared row, `page_links.shared`; a writer's keep, `page_links.rule`) | decay; under `LINK_QUIET_UNDER` 0.1 it is quiet (kept, off `related`, nudges nothing) and the next shared row raises it again | `mind/src/mind/page_links.py:strength`, read by `refresh_related`, `nudge_linked` and the review page
