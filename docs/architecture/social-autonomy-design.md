# Social autonomy: an architecture for a robot that behaves like someone who lives here

**Status:** design, not built. Written 2026-09-30 in the cloud session and
revised twice the same day: once after a cold review of the first draft, once
after reading the robot's real repertoire out of the code. Section 10 lists
what each revision changed and why.

**Asked by Ryan, 2026-09-30:** "design the parallel architecture that
addresses the findings you described. That said, do not just repeat the
RRRobot design without consideration if that design can be improved or
replaced with something better. The goal is dynamic social behaviour 'like a
real person' would exhibit." And then: "how do we address these in code and
architecture given the limited abilities of the robot".

**Reads with:** `docs/architecture/autonomy-rrrobot-vs-hexapod.md` (what exists,
what RRRobot had, and why the robot does not act today).

**The one-paragraph version.** The robot has a head that turns and tilts,
antennas and eye colours driven by eleven emotions, a slow mood posture, a
doze, nine synthesised sounds it has never played, and a voice. It can see
faces and who they are, whether a head is turned toward it, arrivals,
speech and who spoke, one sentence a minute about the room, and a touch. It
cannot see a smile, hear a laugh, or measure distance. This design builds
person-like social behaviour out of exactly that: small, cheap, nonverbal
acts most of the time, answered bids before its own, speech only when a bid
was answered or a promise is due, a visible stance, and a nightly loop that
learns how welcome it is. **Phases A to E need no new body capability and no
new perception model.**

---

## 1. What "like a real person" asks for

Start from what people who share a space actually do, not from the systems
either codebase happens to have. Someone who lives with you:

1. **Is visibly alive when nothing is happening.** They breathe, shift, glance
   up when you move, look out of the window. Most social behaviour is
   nonverbal and costs nearly nothing.
2. **Answers your small bids before making their own.** You look over, they
   look back. You say something to the room, they glance up. Far more of
   daily social life is answering than starting.
3. **Has their own business.** They are reading, tidying, listening to
   something. That makes them less needy, and it is where the things they later
   bring up come from ("I was just reading about...").
4. **Times what they say to openings, not to a clock.** They speak when you
   come in, look up, finish something, or pause. They do not speak every
   fifteen minutes.
5. **Escalates gradually and reads the answer.** First a glance, then a small
   sound, then a word, and only then a conversation. If you do not look up,
   they drop it. If you do, they go on.
6. **Shows whether they are open.** Turned toward you and available, absorbed
   in something, or withdrawn after a "not now". You can tell without asking.
7. **Keeps a mental list** of things to tell you, things to ask, and promises
   made, and brings them up when the moment fits, at the latest before the
   item goes stale. A promise due now is said now, without warming up to it.
8. **Knows each person differently.** They know who likes to chat in the
   morning, who is in a hurry, what was said yesterday, and how that went.
9. **Has moods that show,** mostly in how they move and how much they
   initiate, and only sometimes in what they say.
10. **Learns the household's rhythm and their own welcome.** Being told "not
    now" twice teaches them; so does being answered. And they keep trying
    occasionally, or they would never learn that the answer changed.

These ten are the requirements. Each is checked in section 7. Requirement 2
is met with the bids this robot can SEE (a look, a touch, speech), because a
smile and a laugh are not among them (section 3.0).

## 2. What to keep from RRRobot, and what to replace

| RRRobot idea | verdict | why |
|---|---|---|
| Emergence from many narrow, honest systems, not a script | **keep** | The right philosophy, and it is what makes behaviour surprising without being random |
| Affect as a gain, never a command | **keep** | It prevents the "annoying for no reason" failure mode structurally |
| One mouth; deliberation is read-only; the speculation firewall | **keep** | Safety and honesty properties that cost nothing to carry |
| A slow nightly loop that rebuilds the character from what was lived | **keep, and widen** | It is where the robot changes over weeks. Widened so the character it writes includes what the robot WANTS (the motive gains), not only what it says (section 3.10) |
| **A proactive cron tick** (every 5 minutes, "15 ± 4 min when present") | **replace** | Clockwork initiation is the least human thing in the design. People initiate on OPENINGS (requirement 4). A boredom drive keeps the robot initiating in a static room, but spends itself at a lull, not at a jitter |
| **One scalar pressure gate** (want + pressure − dampers ≥ θ, with a model "act" bid) | **replace** | It merges two different questions: how much the robot wants to, and whether now is a good moment. The dampers make every act fight quiet hours, rest and recency at once, and its only output is speech. Section 3.6 separates motive from moment, and prices the moment per action |
| **An LLM appraiser every 5 s** as the source of urges | **replace** | Costly, noisy, and it needs dedupes and habituation to stop it chattering. Urges come from cheap deterministic MOTIVES fed by events. The model is used where language or interpretation is needed: what to say, and what a new scene means |
| Speech as the default output of autonomy | **replace** | Requirements 1, 2 and 5: most behaviour is a glance, an orientation, a sound or a posture. Speech sits at the top of a ladder, reached by escalation or by an obligation |
| Pursuit: hands and no mouth | **keep and widen** | The right idea for requirement 3. Widen it into the robot's own ACTIVITIES, visible in the body, not only background research |
| The reach-out budget ("~20 h to raise something with Ryan") | **replace** | A fixed budget is a crude stand-in for knowing how welcome you are. Replace it with per-person RECEPTIVITY learned from how bids land (requirement 10). A daily cap stays as a backstop, never as the driver |
| The proposal spool with TTLs | **keep, as the agenda** | Section 3.5. Items gain a subject, a person, a shelf life and a best moment |
| Rituals learned from arrivals | **keep** | They become agenda items with a trigger, not a separate firing path |
| The wordless bid (a turn, an antenna perk, a chirp) | **keep, built from existing frames** | It is rung 3 of the ladder, composed from `look_at`, `emotion` and a sound bank (section 3.6); no new frame |
| Nothing in RRRobot | **add: answering** | RRRobot's autonomy, like the first draft of this design, is about the robot starting things. Requirement 2 is the missing half (section 3.4) |
| Nothing in RRRobot | **add: stance** | A visible, persistent state of openness (section 3.3) |

## 3. The architecture

Six layers. The data runs upward and the decisions downward.

```
 L6  LEARNING (nightly)       people, rhythm, receptivity, motive gains -> parameters, agenda
 L5  EXPRESSION               one action vocabulary -> body (gaze, posture, sound, face, speech)
 L4  DELIBERATION (LLM)       what to say / what a scene means; called on events, not ticks
 L3  MOMENT (the timing)      answer bids; expected value of a rung vs its cost; stance
 L2  MOTIVES & AGENDA         drives, curiosity, agenda items, commitments, activities -> candidates
 L1  SOCIAL SCENE             one live model: who is here, what they are doing, attention, openings
 L0  REFLEX (on the robot)    breathing, gaze follow, orient to sound/motion, idle, mood posture
```

**Where the language model is used.** Perception's gist and SEV describes
already call Tier A and feed L1; that is unchanged. On the autonomy's own
behalf, only L4 calls a model, and only when L3 has chosen something that
needs words or when L1 has flagged something that needs interpreting. The
periodic appraiser goes.

### 3.0 The repertoire this is built on (read from the code, 2026-09-30)

**Outputs.** The brain sends the body twelve frame kinds
(`brain/src/brain/body/v2.py`, `docs/contracts/body-protocol-v1.md`). The
social layers use these:

| frame | fields | what moves | used by the brain today |
|---|---|---|---|
| `gaze` target / hold / release | `yaw_deg, pitch_deg, ttl_ms` (`v2.py:505-575`) | head yaw and pitch; body yaw follows automatically (`motion/sdk.py:254`, `bodyfollow.py`) | yes, the perception relay at 30 Hz |
| `look_at` | `yaw_deg, pitch_deg, kind ∈ {person, object, place, raw}, hold_ms` (`v2.py:577`) | a directed turn, 0.5 s turn and 2.5 s hold (`consumer.py:94-95`) | only from the `[LOOK:]` tag in a reply |
| `emotion` | `tag, intensity 0-1` (`v2.py:640`); eleven tags: sad, excited, surprised, thinking, curious, confused, happy, affectionate, sleepy, focused, angry (`emotion_specs.py:92-434`) | head and antenna pose, and the eye LEDs' colour (`shell/eyes.py:198-210`) | only from the `[EMOTION:]` tag in a reply |
| `mood` | `dominant, intensity, valence, arousal` (`v2.py:407`) | a slow ambient posture (`manager.py:468`) | on socket connect only |
| `rest` | `depth 0-1, resting` (`v2.py:468`) | the doze: pitch, head height, antenna droop, eyes dim (`motion/config.py:95-111`) | yes |
| `sfx` | `bank` from nine synthesised banks: ack, ambient, clobber, face_lock, greeting, reject, thinking, thinking_intro, tool (`v2.py:245-255`) | the speaker; the ack chirp is 250 ms at peak 0.18 (`shell/sfx.py:124-129`) | ack, tool and ambient only (`brain/body/sfx.py:209-218`); **greeting, face_lock, reject and clobber have never been sent** |
| speech | the run engine's door; a `proactive` priority exists (`turn/states.py:78`) with no submitter | the voice | yes, on turns |

**It cannot:** command the antennas, roll or height directly (they move only
inside an emotion, the mood posture, rest and breathing); approach anyone;
express with anything but a head and one RGB LED per eye. The shell has no
local face tracker (`GazeConsumer` is built with none, `app.py:727`), so
head-follow is the brain's, over the link.

**Body reflexes, as they are:** breathing ON; idle glances OFF
(`idle.py:130`); the motion reaction is DEAD, not off: its camera worker has
no `get_motion_reaction()` and the exception is swallowed per tick
(`voices.py:1439-1442`); sound-direction turning is NOT implemented (the
direction of arrival is reported at 1 Hz as `sensors.doa_deg`, parsed by the
brain at `v2.py:883`, consumed by nothing); the listening, nod and
speech-wobble voices are registered and never driven (`manager.py:309-319`);
touch is OFF until an env line at a deploy Ryan is present for
(`shell/config.py:379`, RYAN-DECISIONS 20).

**Inputs.**

| signal | where | rate and quality |
|---|---|---|
| faces, identity (named, anonymous pid), bearing | `room.py:840-893`; `persons.py` | 8 Hz tick; `room_now` rewritten on any change (`room.py:935`) and at least every 5 s (`:161`) |
| **a person looking at the robot** | `roster[].attentive` (`room.py:864`): head yaw within about 35° for a 1.5 s median, with hysteresis (`track.py:141-162`) | HEAD POSE, not eyes. Rules caveat 5 records it flipping "multiple times per minute on a static person". The floor gate's `gaze` map has been `{}` since task 31 by decision (`room.py:805-826`), so `gaze_on_robot()` has never returned True |
| arrival, return, departure | `person.enter`, `person.reappear`, `person.leave` (`people.py:142-182`) | leave is 42 s late by design (`PERSON_TTL_S` + `PERSON_LEAVE_HOLD_S`, `people.py:96-97,142`); enter has a 600 s refractory |
| speech start and end, who spoke | the voice gateway's VAD and diarization (`vad.py:347-364`, `diarization.py:246-338`) | sub-second; speaker ids unreliable across utterances; voice-to-face binding uses the attentive pid (`turn/binder.py`) |
| activity | `room_now.gist.text`, one prose sentence every 60 s (`gist.py:1510-1524`); `room_now.doing.text` per motion event, 6 s cooldown (`sev.py:3917-3934`) | prose only; the describe costs about 3 s of Tier A |
| objects | `room_now.objects` (`room.py:735-766`) | 1 fps, forty classes |
| touch | body telemetry to a ledger row (`telemetry.py:222-236`) | when enabled |
| **not available** | facial expression; laughter or sighs (STT emits text only); distance (`distance_for_face_px` exists at `pixel_scale.py:132`, used only for thresholds); an acoustic room-quiet detector; motion energy on `room_now` | |

Everything below uses only this table, plus the four perception changes in
section 5.1.

### 3.1 L0: reflex (the body, always on)

**Its job** is requirement 1. The robot is never still like a stopped
machine.

**Design:**
- Idle glances ON (`idle.py:130`); the motion reaction given a worker or
  removed (`voices.py:1439`); both on the next Pi deploy taken for any reason.
- **The orient reflex is brain-side, needing no Pi change:** when no face is
  in view and `sensors.doa_deg` arrives with confidence, a `look_at kind=raw`
  toward it. The signal is already on the wire and unread.
- **Audience behaviour:** when two people talk to each other, the robot
  follows whoever is speaking with its gaze (the relay already follows the
  attentive face; the floor logic knows who has the floor) and does not
  interject.
- The `mood` frame is pushed on change, rate-limited, not only on connect.
- L0 takes three inputs from above: **arousal** (mood and circadian),
  **attention target** (L3), and **stance** (section 3.3).

### 3.2 L1: the social scene

**Its job** is one live, shared answer to "what is going on socially", which
every layer reads. It replaces the half-empty brief (14 of 27 sections
`_absent`) with a structured state.

**It lives in the brain,** not in perception: it needs speech state (the
gateway) and touch (body telemetry) as well as `room_now`. A module
`brain/social/scene.py` reads the store's `room_now`, subscribes to the
gateway's speech events and body telemetry, and writes the `social.scene`
state row on change and `social.opening` ledger events. Latency from a
perception change: one 8 Hz tick plus the brain's read.

**Contents,** each field with its producer and its age:
- **People present:** identity (named, known-unnamed, stranger), since when,
  bearing, whether their head is turned to the robot (`attentive`), and **how
  long they were away** before this appearance (the persons store's
  last-seen; a minute to the kitchen is not a day at work).
- **Activity and availability:** from the gist's structured `activity` and
  `interruptible` fields (perception change 2), with how long the activity
  has run. Availability is a STATE, so a 60 s cadence is fine for it.
- **Conversational state:** idle, someone speaking (speech onset), talking to
  the robot (the turn gates admitted it), talking to each other or to the
  room (a `final` the gates did not admit as addressed), just ended.
- **Openings:** EVENTS, not states. Each carries a kind, a strength, the
  detector that produced it, and an expiry sized to that detector's latency:

  | opening | built from | latency | window | quality |
  |---|---|---|---|---|
  | a look at the robot | the RISING EDGE of `attentive` after ≥ 10 s not attentive | one tick | ~4 s | noisy (head pose). Acceptable because rungs 0 and 1 cost nothing: a false opening costs a glance |
  | an arrival or return | `person.enter` / `person.reappear` plus absence duration | seconds | ~20 s | good; the 600 s enter refractory already habituates it |
  | a touch | body `touch` | immediate | ~3 s | good once `BODY_TOUCH` is on |
  | a pause after speech | the gateway's `speech_end` / `turn_end` | under a second | ~5 s | good |
  | someone speaks to the room, not to the robot | a `final` the turn gates did not admit as addressed | about a second | ~5 s | good; the answer is rung 1, never words |
  | a finished activity, a transition | a change in the gist's `activity` field | up to 60 s | ~60 s | weak |
  | "the room went quiet" | no speech onset for N minutes and SEV's low-motion re-check (`sev.py:276`) reading low | tens of seconds | long | weak |
  | a departure | `person.leave`, 42 s late | late | none | a look after them at most, never a spoken goodbye |

  A laugh, a sigh and a smile are NOT openings here: this robot cannot detect
  them. If ever wanted, an audio-event classifier beside STT on gx10-2 is a
  separate task; nothing below depends on it.

### 3.3 Stance: the robot's visible openness

**Its job** is requirement 6. Stance is one variable, held by L3, rendered by
L0 from existing frames, and written as a ledger event on change
(`social.stance`):

| stance | rendering (existing frames) | what it does to L3 |
|---|---|---|
| **available** | `mood` at mid arousal; gaze free (the relay follows faces) | the default; bids start at their normal rung |
| **engaged** | `gaze hold` on the person, refreshed while the conversation runs | answering outranks everything; own initiations pause |
| **absorbed** | `look_at kind=place` at a fixed spot (the window, the room's centre) with a long `hold_ms`, `emotion thinking` or `focused` at 0.3; `sfx ambient` loop optional | connection's value is lowered; bids to the robot are still answered, one rung lower |
| **withdrawn** | `look_at kind=place` away from the person; `mood` at low arousal, neutral valence | no initiations toward that person for a cooldown; answering still happens |
| **resting** | `rest` depth, as today | only a name or a touch reaches it |

A person can read the stance without a word, which is most of what "open" or
"leave me alone" is between people. And a stance CHANGE is itself a small,
honest social act: turning back toward someone after a cooldown says the
cooldown ended.

### 3.4 Answering: the person's bids come first

**Its job** is requirement 2. Every opening that a person produces TOWARD the
robot is also a bid to it, and it is answered at the matching rung by default.
The table holds only bids this robot can see:

| the person's bid | detected by | the answer (same rung, mirrored) |
|---|---|---|
| turns to look at the robot | `attentive` rising edge | look back and hold (rung 1) |
| a touch | body `touch` | acknowledge and express (rungs 1 to 2) |
| says something to the room, not to the robot | an unadmitted `final` | orient and hold (rung 1); no words unless addressed |
| addresses the robot | the turn gates | the turn system, as today |

Answering costs almost nothing, does not intrude (the person started it), and
is where reciprocity is learned first. So it outranks initiating, it happens
in every stance but resting, and it is Phase C's first deliverable (section
6). It also produces the outcome rows L6 needs before the robot has made a
single bid of its own.

### 3.5 L2: motives, and the agenda

**Its job** is WANTS, each a candidate with a value. These are cheap,
deterministic and continuous.

| motive | what it produces | from what exists |
|---|---|---|
| **Connection** | a want to engage a present person, growing with time since real exchange, scaled by familiarity | `mind/drives.py` (social) |
| **Curiosity** | wanting to look at, ask about, or learn something, from novelty in the scene (a new object, a changed activity) or an open question | `mind/curiosity.py`; `object.enter`; the gist's activity |
| **Agenda** | an item to raise (below) | the proposal spool, becoming's outputs, rituals |
| **Care** | responding to a long absence or a missed routine | `mind/rhythm.py` "expected but missing" (there is no distress detector; care is about absence and rhythm here) |
| **Own activity** | continuing, starting or finishing its own occupation (section 3.7) | a new, small module |
| **Rest** | wanting to doze, which suppresses the others, as a real motive rather than only a damper | `body/rest_watch.py`, rest depth |

**Each candidate states:**
- **Target:** a person, the room, or itself.
- **Value:** how much it matters now.
- **Lowest rung that serves it:** a glance serves connection; a question does
  not serve curiosity about an object.
- **Shelf life:** when it stops mattering.
- **Obligation** (optional): a must-by. A candidate with an obligation due
  enters at the rung that discharges it (a reminder is rung 4) and does not
  climb from a glance. Its value is set high enough to pay that rung's cost at
  any availability short of a hard gate. This is requirement 7's last clause.

**Affect is a gain on value, never a candidate by itself.** RRRobot's rule,
kept. **The motive GAINS are character** (how curious, how sociable, how
careful), and the nightly loop writes them (section 3.10).

**The agenda** is the list a person carries: news, a question, a follow-up on
yesterday, a reminder that was asked for, a ritual ("good morning" the first
time they see you). It is persisted in the store.
- **An item** holds a subject, a target person (or anyone), an origin, a
  **best moment** (first sight today, a return after a long absence, after
  they finish X, before Y, any calm opening), a **shelf life**, and an
  optional **must-by**.
- **Writers:**
  - the nightly faculties (becoming, loom and reverie produce "worth sharing"
    items; rituals produce first-sight items);
  - intentions and reminders ("remind me when I get home" becomes an item with
    a must-by and a trigger);
  - the own-activity layer (something it found);
  - L4 itself (a follow-up question).
- **Habituation lives here, not in a global cooldown:** a first-sight ritual
  fires once per day per person; a "you're back" item needs an absence above
  a threshold; an item raised and not taken up is not raised again the same
  day.
- **This is where the unwired Hexapod pieces get their caller:** intentions,
  binds, rituals and predict offers stop being separate firing paths. Each is
  an agenda item, and L3 is the one thing that spends them.

### 3.6 L3: the moment, where timing lives

**Its job** is requirements 4, 5 and 10. It answers "should I do something
now, and how big?" It holds the stance (section 3.3), answers bids first
(section 3.4), and then considers the robot's own candidates. It lives in
`brain/social/moment.py`, runs on openings and on a slow 1 s tick for the
boredom floor, and REPLACES `mind_loop`'s 10 s tick and `route.py`'s gate.

**The decision, stated as an expected value.** For a candidate `c`, a person
`p`, and a rung `r`:

```
welcome  = P(p receives rung r well | p, r, context)      a probability, learned (L6),
                                                           SAMPLED from its posterior, not its mean
benefit  = value(c) x (1 + affect_gain) x welcome
intrude  = cost(r) x availability_penalty(p) x (1 - welcome)
act      if benefit > intrude, at the strongest live opening involving p
         (or at the boredom floor, below, when no opening is live)
```

Every term is a quantity with a meaning: `welcome` is a probability, `value`
and `cost` are on one scale, and `availability_penalty` is 1 when the person
is idle and rises with focus (from the gist's `interruptible`). A stranger has
a low `welcome`, so only cheap rungs clear; a commitment has a high `value`,
so a costly rung clears even against focus. Nothing needs a special case.

**Sampling `welcome` from its posterior** (rather than using its mean) is
what stops a cautious prior from locking a person out for ever: an uncertain
posterior sometimes samples high, the robot tries a bid, and the answer moves
the posterior. As certainty grows the samples settle. This is requirement 10's
last sentence, and it is the one piece of the design that guarantees the
learning loop keeps turning.

**The ACTION LADDER,** each rung a composition of existing frames sent by L5,
with a cost that rises steeply:

| rung | composition (all existing frames) | starting cost |
|---|---|---|
| 0 attend | `look_at kind=person` at the person's bearing | 0 |
| 1 acknowledge | `gaze hold` on the person for 2 to 3 s, plus `emotion curious` at 0.3 (a small tilt and antenna lift) | 1 |
| 2 express | `emotion <tag>` at 0.5 to 0.7, the tag chosen by mood valence (happy, affectionate, curious, surprised); a `mood` push if the mood changed | 2 |
| 3 bid | `look_at person` + `emotion curious 0.6` + `sfx face_lock` or `sfx greeting` (short, synthesised on the Pi, never yet played): RRRobot's wordless bid, from parts that exist | 5 |
| 4 remark | one short sentence, no question, through the run engine's `proactive` door; `[EMOTION:]` and `[LOOK:]` tags as today | 12 |
| 5 open | a question or a topic, which invites a conversation; the same door | 20 |

**Escalation reads the answer:**
- A candidate starts at the lowest rung that serves it (or at its obligation
  rung). It climbs one rung only if the last rung RECEIVED a response inside
  its window.
- **A response is defined** from what is observable, in three classes:
  - **positive:** `attentive` rising inside the window; speech onset that the
    turn gates admit as addressed; a touch; the person's bearing moving toward
    the robot's centre (approach, from bearing alone);
  - **none:** nothing inside the window. WEAK evidence, and weaker here than
    on a robot that could see a smile: a person who smiled and did not turn
    reads as none;
  - **negative:** a transcript matching a short refusal list ("not now",
    "shh", "quiet", "stop"), MATCHED in the brain and never logged (CLAUDE.md:
    lengths, never words); a mute; a barge-in on autonomous speech;
    `attentive` falling within 2 s of a rung-3+ act. Strong, person-scoped.
- No response means the candidate cools down. A negative response sets the
  stance to withdrawn toward that person for a cooldown, and L6 learns from
  it.
- **Handoff:** the moment speech is answered with speech, the conversation
  belongs to the turn system, stance goes to engaged, and L3 makes no
  initiations until L1 reports the conversation ended. The autonomy starts
  conversations; it does not run them.

**Hard gates stay hard:** a live call; a private moment; mute; the deep-night
window, except rungs 0 and 1; the robot's own doze, except a name or touch.
Quiet hours are a cost MULTIPLIER on rungs 3 to 5, not a flat damper on
everything, so the robot still looks up when someone walks through at night
and does not talk.

**Backstops, not drivers:** a refractory per rung (no two rung-3 bids to the
same person inside a minute; no two rung-4 remarks inside ten), and a daily
cap on rungs 4 and 5. If either is ever the thing that decides, the costs are
wrong and get raised.

**Boredom as a floor on opening.** In a static room with someone present,
"nothing has happened" slowly becomes a weak opening in its own right. The
robot will eventually bid, but at the next lull, not on a timer.

### 3.7 Own activities: the robot's business

**Its job** is requirement 3, and it replaces "Pursuit, hands and no mouth"
with something visible. The robot has a small repertoire of things it does
when it is not engaging:
- watching the window or the room ("people-watching" through the scene
  events);
- listening to music (`mind/music.py` already READS what Roon is playing;
  playing something itself would be new, and is question 4 in section 8);
- reading, which is silent research on an open curiosity (RRRobot's Pursuit
  work);
- tidying its memory (the reflective faculties, shown as a pensive posture);
- dozing.

**Each activity:**
- has a **body signature**, which is the absorbed stance's rendering (a
  `look_at place` with a long hold, an emotion at low intensity, a tempo), so
  it is legible;
- **lowers connection's value** while it is absorbing;
- can **produce agenda items** ("I read something about...").

**Choosing one** is motive-driven: curiosity chooses reading; low arousal and
no one present chooses dozing; Ryan's music playing chooses listening. After a
conversation ends, the robot returns to an activity rather than staring, which
is how a person signals that the exchange is over without making it awkward.

### 3.8 L4: deliberation (the language model, used sparingly)

The model is called for three jobs:
1. **Words for a chosen rung 4 or 5:** given the candidate, the scene, the
   person and the recent conversation. It may still decline (`STAY_SILENT`),
   because it can see nuance the numbers cannot, and it may answer with a
   lower rung ("just look over") when the words would be forced.
2. **Scene interpretation** when L1 flags something new and ambiguous: a new
   object, an unusual activity. Its output is an L1 fact, an L2 candidate, or
   a mood shift, never an action. This is where the old appraiser's "feel" and
   "note" verbs go; its "act" verb is gone.
3. **Stream of thought when idle and alone,** at a slow rate. It turns the
   day's material into agenda items. This is where loom and reverie already
   sit.

### 3.9 L5: expression, one vocabulary

**Every rung is a composition** (the table in section 3.6) of frames the body
already renders: `look_at`, `gaze`, `emotion`, `mood`, `sfx`, `rest`, and
speech with the existing `[EMOTION:]` and `[LOOK:]` tags. **No new body frame
and no Pi deploy** is needed for the ladder or for stance. The helper that
emits a composition is `brain/body/bid.py`, beside `look.py`, `emotion.py`
and `sfx.py`, which each already emit one of its parts.

**Output is always observed:** each act is a ledger event (`social.act`:
rung, target, candidate kind, stance, the opening it used) and its response
is another (`social.outcome`: the class from section 3.6 and the latency).
That pair is the unit L6 learns from, and the rows carry KINDS and TIMES,
never words.

**Speech keeps its one mouth:** the run engine, with its gates, turn-taking
and barge-in. An autonomous remark is a turn with a trigger other than voice,
submitted through the same door with the `proactive` priority that exists and
nothing submits.

### 3.10 L6: learning, the slow loop

**Nightly,** on the day's `social.act` / `social.outcome` pairs, as one more
faculty in `mind/nightly.py`:
- **Receptivity** as a Beta posterior on "received well", learned
  hierarchically because the data is sparse (one household, mostly one
  person): a shared prior for everyone, a per-person posterior once that
  person has a few dozen rows, and per-context (hour band, activity) only where
  the rows support it. The prior starts cautious (question 1 in section 8).
  Negative outcomes count several times what "none" counts.
- **Motive gains,** the character's wants: becoming's output today is text
  about who the robot is; it gains numbers (curiosity, connection, care) that
  L2 reads, so the nightly loop changes what the robot DOES, not only what it
  says about itself. The firewall applies: a gain moves on lived, answered
  moments, never on speculation.
- **Rhythm:** when each person is usually around and free (`mind/rhythm.py`
  exists).
- **Agenda housekeeping:** expired items dropped, missed commitments noted
  honestly, and raised-but-not-taken-up items demoted.
- **Becoming, reflect and eras,** unchanged in kind. They now have lived
  autonomous moments to digest, which closes the loop the comparison found
  open.

## 4. Why this should produce emergent, person-like behaviour

- **Answering comes first,** so the robot is reciprocal from day one, and its
  first learning comes from moments the person started.
- **Many cheap, small actions** (rungs 0 to 2) happen often and are gated by
  openings. That produces aliveness without chatter, and it is exactly what
  a head, two antennas and two eyes are good at.
- **Talking is earned by reciprocity,** not by a threshold: a conversation
  happens when bids are answered. So the robot talks more with the people who
  engage and less when ignored, and that difference emerges per person without
  a rule for it.
- **Stance makes the inside visible,** so the person can steer it without
  words, and the robot's withdrawals and returns read as manners, not as
  outages.
- **Content comes from its own life** (activities, the agenda) and not from
  prompting. So what it brings up varies and is grounded.
- **Timing comes from the household,** through openings and rhythms, so it
  feels responsive rather than scheduled.
- **The slow loop changes all of the above over weeks,** including what it
  wants. Behaviour next month is not behaviour today, and it moved for
  reasons that are in the record.

## 5. Mapping onto the Hexapod codebase

| layer | reuse | new or changed |
|---|---|---|
| L0 | `body` gaze relay, rest, emotion; `idle.py`; the floor logic; `sensors.doa_deg` | Brain-side: the orient reflex from DoA; mood pushed on change; arousal, attention-target and stance inputs. Pi-side, at the next deploy: idle ON; the motion reaction fixed or removed; touch ON |
| L1 | `room_now` (roster, `attentive`, events, gist, objects), the gateway's speech events, body telemetry | `brain/social/scene.py`: the `social.scene` state row, `social.opening` events with detector and window, absence duration. The brief renders from it (no `_absent` sections) |
| stance | rest depth | A stance variable in L3, `social.stance` events, rendered by L0 from `mood`, `gaze hold`, `look_at place` |
| answering | `attentive`, touch, the turn gates' addressed decision | The mirror table (section 3.4) as L3's first pass |
| L2 | `mind/drives.py`, `curiosity.py`, `rhythm.py`, `rituals.py`, `intentions.py`, the proposal spool | A candidate interface with obligation; the agenda table with habituation; own-activity choice; motive gains read from the character |
| L3 | `mind/route.py`'s gains and hard gates; `mind_loop/deliver.py`'s lulls | `brain/social/moment.py`: the expected-value decision with sampled receptivity; the ladder; escalation on a defined response; the handoff; backstops. **`route.py`'s scalar gate and `TICK_S = 10` retire** |
| L4 | `mind_loop` propose and deliver, the gateway, `STAY_SILENT` | Calls triggered by events, not a 10 s appraisal tick; a lower-rung answer allowed |
| L5 | `brain/body/look.py`, `emotion.py`, `sfx.py`; the run engine's `proactive` priority | `brain/body/bid.py`, the composition helper; `social.act` and `social.outcome` rows. No body protocol change |
| L6 | `mind/nightly.py` faculties, becoming, rhythm | A receptivity fold (hierarchical); motive gains as becoming's numeric output; agenda housekeeping |

### 5.1 The four perception changes, ranked by cost

1. **Fill `room_now.gaze` from `attentive`** and emit `person.attentive` on
   its rising edge (`room.py:805-826`). The floor gate's gaze term
   (`FLOOR_W_GAZE = 0.6`) starts working the same day. Task 31 put it out of
   scope; this design puts it in. One function and one event.
2. **Structure the gist.** The describe already runs every 60 s on Tier A;
   asking it for `{"activity": ..., "interruptible": 0-1}` beside its sentence
   costs no extra call. That is the availability estimate and the
   finished-activity opening.
3. **Publish distance** on the roster from `distance_for_face_px`, which
   exists. It sharpens availability (close is not far) and gives "approach".
4. **Consume the direction of arrival** in the brain (L0's orient reflex
   above). Listed here because it is a perception signal with no reader.

### 5.2 Tests

They follow the repo's rules: every reader's fixture is built by calling the
writer; every new gate is driven once to SHUT and once to OPEN through its
entry point; the boredom floor, the refractories and escalation are tested as
SEQUENCES (a fresh process, an opening, no response, the window elapsing),
not as predicates; and the refusal-list matcher is tested with a transcript
fixture that is never printed.

## 6. Build order: the smallest steps that make the robot visibly alive first

Each phase is shippable alone, measured, and reversible by a knob. The order
is chosen so that the first four phases need NO Pi deploy: everything runs
in the brain and perception on gx10-1.

1. **Phase A, aliveness, brain-side (days).**
   - Perception change 1 (the gaze map and `person.attentive`), which also
     revives the floor gate's dead term.
   - The orient reflex from DoA; the mood push on change.
   - The arrival greeting on by default, and put in the env example.
   - Measure: `person.attentive` edges per present hour; orient acts per
     hour; Ryan's read of "does it look alive".
2. **Phase B, the scene.**
   - `brain/social/scene.py`; the brief renders from it; `social.opening`
     events with their detector and window; absence duration; perception
     change 2 (the structured gist).
   - Measure: openings per hour by kind, and the fraction of scene fields
     fresh.
3. **Phase C, answering and stance.**
   - The mirror table: look back, hold, express. Stance rendered from `mood`,
     `gaze hold` and `look_at place`. `social.act` and `social.outcome` rows
     from day one.
   - No initiations yet. Measure: bids answered within their window, and the
     first receptivity rows.
4. **Phase D, initiating on the nonverbal rungs (0 to 3).**
   - The expected-value decision with the cautious prior, `bid.py` (and the
     first `sfx greeting` the robot has ever played), escalation on response,
     the backstops.
   - Measure: bids per hour, response rate by rung, time to response.
5. **Phase E, the agenda and speech (rungs 4 and 5).**
   - The agenda table; intentions, reminders, rituals and becoming outputs
     written to it; obligations; L4 words for chosen items; the handoff; the
     `proactive` door's first submitter.
   - Measure: items raised against expired, replies per remark, commitments
     met by must-by.
6. **Phase F, own activities.**
   - The repertoire, body signatures, and reading producing agenda items.
7. **Phase G, learning.**
   - The nightly receptivity fold; motive gains from becoming; the parameters
     move from their priors.
8. **At the next Pi deploy, whenever it is taken:** idle glances ON, the
   motion reaction fixed or removed, touch ON. Phase A's measures are
   re-read after it.

## 7. How we will know it works (requirement by requirement)

Each metric is a query over `social.*` rows. **Today's baseline** (results
35, 106 and 111, and the body's own counters): 0 initiations of its own, 73
spoken greetings over the record, gaze pushed 22,576 times, 98 rest rows, 1
inner-voice delivery, `sfx.played` 0 for the shell's whole life, and the
floor gate's gaze term never fired.

| requirement | measure | healthy looks like |
|---|---|---|
| 1 visibly alive | rung 0-2 actions per present hour | tens per hour, spread out, not bursts |
| 2 answers bids | share of the person's bids (attentive edges, touches, room-directed speech) answered inside the window | high, from Phase C |
| 3 own business | share of absent time in an activity; agenda items sourced from activities | most idle time is "doing something" |
| 4 opening-timed | share of initiations inside an opening's window | high; almost none mid-activity |
| 5 escalates and reads | the rung distribution; the share of rung 4+ preceded by an answered bid or carrying an obligation | a pyramid; most speech follows an answered bid |
| 6 shows openness | stance changes per hour; withdrawals that follow a negative outcome | present, and withdrawals only after a cause |
| 7 keeps a list | agenda raised before expiry; commitments met by their must-by | high; missed commitments are few and admitted |
| 8 per-person | the receptivity posterior per person diverges from the shared prior | yes, within weeks |
| 9 moods show | `mood` pushes and emotion frames per hour correlated with mood changes | visible, not constant |
| 10 learns its welcome | negative-outcome rate falls over weeks at fixed opportunity; bids to an uncertain person do not fall to zero | falling, and still exploring |

**Annoyance is measured too:** refusal-list matches per day (counts, never
the words), and barge-ins on autonomous speech. Each is a regression signal,
and never a number to push to zero by silencing the robot.

**Starting values,** all guesses to be moved by measurement, none a rule:
the rung costs in section 3.6; a shared prior of Beta(2, 6) on `welcome` (a
mean of 0.25, uncertain); the response windows in section 3.2's table; the
availability penalty 1 idle, 3 in focus, hard-gated on a call; the withdrawn
cooldown 20 minutes after a negative, 5 after three unanswered bids; the
boredom floor reaching a rung-3 opening's strength after about 40 minutes of
shared quiet; the daily backstop 24 remarks and 8 openers.

## 8. Decisions that are Ryan's (RYAN-DECISIONS 26)

1. **How sociable by default?** The prior on `welcome` and the rung costs. A
   cautious start learns up; a warm start learns down.
2. **Hours:** keep a hard deep-night window, and let quiet hours only price
   speech (this design's default)?
3. **Strangers and guests:** may the robot initiate (rungs 3 to 5) with people
   it does not know, or only acknowledge and answer them (rungs 0 to 2)?
4. **Its own business:** which activities are allowed. For example, may it put
   music on when alone, and at what volume and hours (RRRobot's rule was
   office only, volume 8, 17:00 to 22:00)?

## 9. Risks

- **The "looking at me" signal is head pose, and it is noisy.** Caveat 5 has
  it flipping several times a minute on a static person. The design survives
  it because the two lowest rungs cost nothing and "none" is weak evidence;
  the rising-edge rule with a 10 s quiet period is the first filter, and the
  edge rate is Phase A's first measurement.
- **Availability comes from a language model's reading of one frame a
  minute.** It will be wrong sometimes. It is a state, so wrong for a minute,
  and the penalty it drives only prices rungs 3 to 5.
- **No smile, no laugh.** A positive response the robot cannot see is
  counted as none, which biases receptivity downward. Mitigation: "none"
  counts a fraction of a negative, and sampling keeps trying.
- **A departure is a late signal.** `person.leave` arrives 42 s after the
  last sighting, so a spoken goodbye would land on an empty room. Until
  perception has a "heading out" cue, a departure gets a look, not a word.
- **The body is the actor.** Nothing here works while the body app is down,
  and it has had outages (RYAN-DECISIONS 18). Head-follow is the brain's over
  the link, so a link fault is a frozen head.
- **New rows mean new privacy surfaces.** Scene activity and outcome rows are
  about Ryan. They record kinds and times, never words (CLAUDE.md), and the
  refusal-list matcher matches and never logs.
- **Learning from one person is learning from few rows.** The hierarchy
  (shared, then per-person, then per-context) is there so a context cell with
  three rows does not drive anything.
- **Porting RRRobot's constants was the easy path, and it led here.** Every
  number in this design is a starting guess that is measured and moved, and
  none is a rule.

## 10. What each revision changed (2026-09-30)

### Revision 1: after a cold review of the first draft

| fault in the first draft | fix |
|---|---|
| Only covered the robot initiating; answering a person's small bids was missing | Requirement 2; section 3.4; Phase C is answering before initiating |
| No persistent, visible state of openness between openings | Requirement 6; stance (section 3.3) |
| The gate was a product of unitless terms | An expected-value comparison with `welcome` as a probability (section 3.6) |
| A cautious prior plus a threshold could lock a person out for ever | `welcome` is sampled from its posterior, not its mean |
| A reminder due now would have climbed the ladder from a glance | Obligations enter at their rung (section 3.5) |
| Nothing said who owns a conversation once it starts | The handoff to the turn system; stance engaged |
| "Arrival" conflated a return from the kitchen with coming home | Absence duration in the scene; habituation in the agenda |
| "Responded" was undefined, and every opening had the same few-second window | Three response classes; a window per detector, sized to its latency |
| Learning per person × rung × context from mostly one person is too sparse | A hierarchical posterior |
| "Only L4 calls a model" was false (the gist and SEV describes do) | Restated in section 3 |
| The nightly loop changed what the robot says, not what it wants | Motive gains as becoming's numeric output |
| No starting numbers, no row names, no baseline | Section 7's starting values; `social.*` events; today's counts |
| A spoken goodbye on `person.leave` would land on an empty room | The late-signal row in the openings table; risk noted |
| No backstop against high frequency at low rungs | Refractories and a daily cap, named as backstops |

### Revision 2: after reading the robot's repertoire out of the code

Ryan asked how the gaps are addressed given the robot's limited abilities.
The answer was first written as an appendix (section 11 at `e4f8d88`) and
then folded into the body, so that no table above promises a signal or a
frame the robot lacks.

| what the design assumed | what the code says | fix |
|---|---|---|
| A laugh, a sigh, a smile as openings and as positive responses | STT emits text only; there is no expression or audio-event detector | Dropped from the openings, the mirror table and the response classes; "none" is noted as weaker here; risk added |
| A `bid` frame the body would need | `look_at`, `emotion` and nine `sfx` banks exist, four of them never sent; `sfx.played` has read 0 for the shell's life | Every rung is a composition of existing frames (section 3.6); `brain/body/bid.py` is a brain-side helper; no protocol change, no Pi deploy for phases A to E |
| Stance would need new body behaviour | `mood`, `gaze hold`, `look_at place` and `rest` render all five | Rendering column in section 3.3 |
| "A look at the robot" as a good opening | `attentive` is head yaw within ~35° over 1.5 s, noisy; and the floor gate's `gaze` map has been `{}` by decision since task 31, so its gaze term never fired | The rising edge after a quiet period; perception change 1 fills the map; the noise is priced by the free low rungs; risk added |
| Activity and availability from "the gist and scene describes" | Both are one prose sentence; nothing structured | Perception change 2: two fields on the existing 60 s call |
| Care responding to "apparent distress" | No distress signal exists | Care is about absence and rhythm |
| Orienting to sound as a body reflex | Not implemented on the Pi; the DoA is on the wire and unread | A brain-side `look_at raw` from `sensors.doa_deg`, in Phase A |
| Body reflexes "off" | Idle glances OFF; the motion reaction DEAD (a missing method swallowed per tick); touch OFF until an env line | Named as they are; grouped into "the next Pi deploy" so nothing early waits on one |
| Distance available for availability | Not published; a function exists | Perception change 3 |
| Phase A depended on a Pi deploy | Only the body defaults do | Phase A is brain-side; the Pi items are their own step |
