# Social autonomy: an architecture for a robot that behaves like someone who lives here

**Status:** design, not built. Written 2026-09-30 in the cloud session.

**Asked by Ryan, 2026-09-30:** "design the parallel architecture that
addresses the findings you described. That said, do not just repeat the
RRRobot design without consideration if that design can be improved or
replaced with something better. The goal is dynamic social behaviour 'like a
real person' would exhibit."

**Reads with:** `docs/architecture/autonomy-rrrobot-vs-hexapod.md` (what exists,
what RRRobot had, and why the robot does not act today).

---

## 1. What "like a real person" asks for

Start from what people who share a space actually do, not from the systems
either codebase happens to have. Someone who lives with you:

1. **Is visibly alive when nothing is happening.** They breathe, shift, glance
   up when you move, look out of the window. Most social behaviour is
   nonverbal and costs nearly nothing.
2. **Has their own business.** They are reading, tidying, listening to
   something. That makes them less needy, and it is where the things they later
   bring up come from ("I was just reading about...").
3. **Times what they say to openings, not to a clock.** They speak when you
   come in, look up, finish something, pause, or sigh. They do not speak every
   fifteen minutes.
4. **Escalates gradually and reads the answer.** First a glance, then a small
   sound or a smile, then a word, and only then a conversation. If you do not
   look up, they drop it. If you do, they go on.
5. **Keeps a mental list** of things to tell you, things to ask, and promises
   made, and brings them up when the moment fits, at the latest before the
   item goes stale.
6. **Knows each person differently.** They know who likes to chat in the
   morning, who is in a hurry, what was said yesterday, and how that went.
7. **Has moods that show,** mostly in how they move and how much they
   initiate, and only sometimes in what they say.
8. **Learns the household's rhythm and their own welcome.** Being told "not
   now" twice teaches them; so does being laughed with.

These eight are the requirements. Each is checked in section 7.

## 2. What to keep from RRRobot, and what to replace

| RRRobot idea | verdict | why |
|---|---|---|
| Emergence from many narrow, honest systems, not a script | **keep** | The right philosophy, and it is what makes behaviour surprising without being random |
| Affect as a gain, never a command | **keep** | It prevents the "annoying for no reason" failure mode structurally |
| One mouth; deliberation is read-only; the speculation firewall | **keep** | Safety and honesty properties that cost nothing to carry |
| A slow nightly loop that rebuilds the character from what was lived | **keep** | It is where the robot changes over weeks, and Hexapod already runs it |
| **A proactive cron tick** (every 5 minutes, "15 ± 4 min when present") | **replace** | Clockwork initiation is the least human thing in the design. People initiate on OPENINGS (requirement 3). Keep a boredom drive so the robot still initiates in a static room, but spend it at an opening, not at a jitter |
| **One scalar pressure gate** (want + pressure − dampers ≥ θ, with a model "act" bid) | **replace** | It merges two different questions: how much the robot wants to, and whether now is a good moment. The dampers make every act fight quiet hours, rest and recency at once, and its only output is speech. Section 4 separates motive from moment, and prices the moment per action |
| **An LLM appraiser every 5 s** as the source of urges | **replace** | It is costly and noisy, and it needs dedupes and habituation to stop it chattering. Urges should come from cheap deterministic MOTIVES fed by events. The language model is used where language is needed: deciding what to say, and interpreting a scene when something new happened |
| Speech as the default output of autonomy | **replace** | Requirement 1 and 4: most behaviour should be a glance, an orientation, a sound or a posture. Speech sits at the top of a ladder, reached by escalation |
| Pursuit: hands and no mouth | **keep and widen** | It is the right idea for requirement 2. Widen it into the robot's own ACTIVITIES, visible in the body, and not only background research |
| The reach-out budget ("~20 h to raise something with Ryan") | **replace** | A fixed budget is a crude stand-in for knowing how welcome you are. Replace it with per-person RECEPTIVITY learned from how bids land (requirement 8) |
| The proposal spool with TTLs | **keep, as the agenda** | Section 3.4. Items gain a subject, a person, a shelf life and a best moment |
| Rituals learned from arrivals | **keep** | They become agenda items with a trigger, not a separate firing path |

## 3. The architecture

Six layers. The data runs upward and the decisions downward. **Only layer 4
calls a language model.**

```
 L6  LEARNING (nightly)       people, rhythm, receptivity, what worked -> parameters, agenda
 L5  EXPRESSION               one action vocabulary -> body (gaze, posture, sound, face, speech)
 L4  DELIBERATION (LLM)       what to say / what a scene means; only when chosen
 L3  MOMENT (the timing)      openings x receptivity x cost-of-rung -> which rung, now or wait
 L2  MOTIVES & AGENDA         drives, curiosity, agenda items, commitments, activities -> candidates
 L1  SOCIAL SCENE             one live model: who is here, what they are doing, attention, openings
 L0  REFLEX (on the robot)    breathing, gaze follow, orient to sound/motion, idle, mood posture
```

### 3.1 L0: reflex (the body, always on)

**Its job** is requirement 1. The robot is never still like a stopped
machine.

**It exists today, partly.** Gaze relay and body-follow are live. Idle glances
(`body` `idle.py:130`) and the motion reaction are off, and the mood posture
is sent only when the socket connects.

**Design:**
- Idle glances, orienting to sound (the direction of arrival) and to motion,
  and mood posture are ON by default.
- They are modulated by two scalars from above: **arousal**, from mood and
  the circadian rhythm, and **attention target**, from L3.
- The mood frame is pushed on change, rate-limited, and not only on connect.
- The body needs no brain round trip to look alive. The brain steers it; it
  does not animate it.

### 3.2 L1: the social scene

**Its job** is one live, shared answer to "what is going on socially", which
every layer reads. It replaces the half-empty brief (14 of 27 sections
`_absent`) with a structured state.

**Contents,** each field with its producer and its age:
- **People present:** identity (named, known-unnamed, stranger), since when,
  where they are, and whether they are looking at the robot (the turn gates
  already read a per-speaker at-robot stamp, `gaze_on_robot()`,
  `brain/turn/gates.py:534-553`).
- **Activity:** each person's apparent activity, from the gist and the scene
  describes, with how long it has run.
- **Conversational state:** idle, someone speaking (speech onset), talking to
  the robot, talking to each other, just ended.
- **Openings:** EVENTS, not states: an arrival, a return after an absence, a
  look at the robot, a finished activity, a pause after speech, a sigh or
  laugh, a touch, "the room just went quiet". Each carries a strength and an
  expiry of a few seconds.
- **Availability:** a per-person estimate of how interruptible they are now.
  It comes from their activity (deep focus, a call, eating, idle), time of day,
  their recent reactions, and whether they are talking.

**Producers are perception's existing streams:** `person.enter`,
`person.leave` and `person.reappear`, per-person gaze, the gist, scene
events, speech onset, the floor's engagement score, touch and rest. The brain
already reads most of these for the turn gates. This layer makes them the
autonomy's input too.

### 3.3 L2: motives

**Its job** is WANTS, each a candidate with a value. These are cheap,
deterministic and continuous.

| motive | what it produces | from what exists |
|---|---|---|
| **Connection** | a want to engage a present person, growing with time since real exchange, scaled by familiarity | `mind/drives.py` (social) |
| **Curiosity** | wanting to look at, ask about, or learn something, from novelty in the scene or an open question | `mind/curiosity.py`; scene events |
| **Agenda** | an item to raise (section 3.4) | the proposal spool, becoming's outputs, rituals |
| **Care** | responding to apparent distress, a long absence, or a missed routine | `mind/rhythm.py` "expected but missing"; mood reads |
| **Own activity** | continuing, starting or finishing its own occupation (section 3.6) | a new, small module |
| **Rest** | wanting to doze, which suppresses the others, as a real motive rather than only a damper | `body/rest_watch.py`, rest depth |

**Each candidate states:**
- **Target:** a person, the room, or itself.
- **Value:** how much it matters now.
- **Lowest rung that serves it:** a glance serves connection; a question does
  not serve curiosity about a sound.
- **Shelf life:** when it stops mattering.

**Affect is a gain on value, never a candidate by itself.** RRRobot's rule,
kept.

### 3.4 The agenda: things to bring up

A person carries a short list: news, a question, a follow-up on something
said yesterday, a reminder that was asked for, a ritual ("good morning" the
first time they see you). The agenda is that list, persisted in the store.
- **An item** holds a subject, a target person (or anyone), an origin, a
  **best moment** (arrival, first sight today, after they finish X, before Y,
  any calm opening), a **shelf life**, and a **must-by** for commitments.
- **Writers:**
  - the nightly faculties (becoming, loom and reverie produce "worth sharing"
    items; rituals produce first-sight items);
  - intentions and reminders ("remind me when I get home" becomes a
    commitment with a trigger);
  - the own-activity layer (something it found);
  - L4 itself (a follow-up question).
- **This is where the unwired Hexapod pieces get their caller:**
  intentions, binds, rituals and predict offers stop being separate firing
  paths. Each is an agenda item, and L3 is the one thing that spends them.

### 3.5 L3: the moment, where timing lives

**Its job** is requirements 3, 4 and 8. It answers "should I do something
now, and how big?"

**For each candidate against the current scene:**

```
fit      = value(candidate) x (1 + affect_gain)
opening  = strongest live opening involving the target (0 if none), plus a small idle floor
receptive= learned receptivity of that person, now, for this rung (L6)
cost     = interruption cost of the rung given the person's availability
act if     fit x opening x receptive > cost(rung)
```

**The ACTION LADDER** has a cost per rung that rises steeply. Each rung
serves a candidate that is allowed that rung:

| rung | example | base cost |
|---|---|---|
| 0 attend | look toward someone | ~0 |
| 1 acknowledge | look and hold, a small head tilt, an antenna twitch | low |
| 2 express | a posture or emotion shift, a small sound | low-mid |
| 3 bid | turn, look, a short chirp or "hm?", wordless (RRRobot's bid, generalised) | mid |
| 4 remark | one short sentence, no question | high |
| 5 open | a question or a topic, which invites a conversation | highest |

**Escalation reads the answer:**
- The candidate starts at the lowest rung that serves it. It climbs one rung
  only if the last rung RECEIVED a response within a few seconds: a look back,
  a smile or motion, speech.
- No response means the candidate cools down.
- An explicit rejection ("not now", "shh", turning away) gives a strong,
  person-scoped cooldown, and L6 learns from it.

This is Gottman's "bids for connection" made mechanical. Most bids are small,
and it is the answers that decide whether a conversation happens.

**Hard gates stay hard:**
- a live call;
- a private moment;
- mute;
- the deep-night window, except rungs 0 and 1;
- the robot's own doze, except a name or touch.

Quiet hours become a cost MULTIPLIER on rungs 3 to 5, not a flat −22 against
everything. So the robot still looks up when someone walks through at night,
and does not talk.

**Boredom as a floor on opening.** In a static room with someone present,
"nothing has happened" slowly becomes a weak opening in its own right. The
robot will eventually bid, but at the next natural lull, not on a timer.

### 3.6 Own activities: the robot's business

**Its job** is requirement 2, and it replaces "Pursuit, hands and no mouth" with
something visible. The robot has a small repertoire of things it does when it
is not engaging:
- watching the window or the room ("people-watching" through the scene
  events);
- listening to music (`mind/music.py` already READS what Roon is playing;
  playing something itself would be new, and is question 4 in section 8);
- reading, which is silent research on an open curiosity (RRRobot's Pursuit
  work);
- tidying its memory (the reflective faculties, shown as a pensive posture);
- dozing.

**Each activity:**
- has a **body signature** (a posture, gaze pattern and tempo), so it is
  legible;
- **lowers connection's value** while it is absorbing;
- can **produce agenda items** ("I read something about...").

**Choosing one** is motive-driven: curiosity chooses reading; low arousal and
no one present chooses dozing; Ryan's music playing
chooses listening.

### 3.7 L4: deliberation (the language model, used sparingly)

The model is called for three jobs:
1. **Words for a chosen rung 4 or 5:** given the candidate, the scene, the
   person and the recent conversation. It may still decline (`STAY_SILENT`),
   because it can see nuance the numbers cannot.
2. **Scene interpretation** when L1 flags something new and ambiguous: a new
   object, an unusual activity, someone upset. Its output is an L1 fact or an
   L2 candidate, never an action.
3. **Stream of thought when idle and alone,** at a slow rate. It turns the
   day's material into agenda items. This is where loom and reverie already
   sit.

**This replaces the 5 s appraiser.** The model is asked when there is
something to say or something to understand, not on every tick.

### 3.8 L5: expression, one vocabulary

**Every rung maps onto one action set** the body already renders or can
render: gaze target, posture and emotion, antenna, sound, and speech with the
existing `[EMOTION:]` and `[LOOK:]` tags.

**Output is always observed:** L5 reports what was done, and L1 reports the
response. That pair is the unit L6 learns from.

**Speech keeps its one mouth:** the run engine, with its gates, turn-taking
and barge-in. An autonomous remark is a turn with a trigger other than voice,
submitted through the same door.

### 3.9 L6: learning, the slow loop

**Nightly,** on the day's `(action, rung, context, response)` rows:
- **Receptivity per person × rung × context** (time of day, activity). A
  simple Bayesian rate (a Beta posterior on "responded positively") is enough
  to start, with a prior that starts cautious.
- **Rhythm:** when each person is usually around and free (`mind/rhythm.py`
  exists).
- **Agenda housekeeping:** expired items dropped, missed commitments noted
  honestly.
- **Becoming, reflect and eras,** unchanged. They now have lived autonomous
  moments to digest, which closes the loop the comparison found open.

**Firewall kept:** only what was actually voiced and answered is written back
as lived; speculation stays tagged reflective.

## 4. Why this should produce emergent, person-like behaviour

- **Many cheap, small actions** (rungs 0 to 2) happen often and are gated by
  openings. That produces "aliveness" without chatter.
- **Talking is earned by reciprocity,** not by a threshold: a conversation
  happens when bids are answered. So the robot talks more with the people who
  engage and less when ignored, and that difference emerges per person without
  a rule for it.
- **Content comes from its own life** (activities, the agenda) and not from
  prompting. So what it brings up varies and is grounded.
- **Timing comes from the household,** through openings and rhythms, so it
  feels responsive rather than scheduled.
- **The slow loop changes all of the above over weeks.** Receptivity, the
  agenda sources and the rhythm move, so behaviour next month is not behaviour
  today.

## 5. Mapping onto the Hexapod codebase

| layer | reuse | new or changed |
|---|---|---|
| L0 | `body` gaze relay, rest, emotion; `idle.py` | Idle and orient ON; mood frame pushed on change; arousal and attention-target inputs |
| L1 | perception events, `room_now`, gaze, gist and scene events, speech onset, the floor's engagement score | A `social_scene` state row with a writer, openings as ledger events, the availability estimate. It replaces `brief.py`'s `_absent` sections (the brief renders from it) |
| L2 | `mind/drives.py`, `curiosity.py`, `rhythm.py`, `rituals.py`, `intentions.py`, the proposal spool | A candidate interface; the agenda table; own-activity choice |
| L3 | `mind/route.py`'s gains and hard gates; `mind_loop/deliver.py`'s lulls | Motive × opening × receptivity against the rung cost; the ladder; escalation on response. **`route.py`'s scalar gate retires** |
| L4 | `mind_loop` propose and deliver, the gateway, `STAY_SILENT` | Calls triggered by events, not a 10 s appraisal tick |
| L5 | body frames, emotion and look tags, the run engine's door | A `bid` frame; rung-to-action mapping; outcome rows |
| L6 | `mind/nightly.py` faculties, becoming, rhythm | A receptivity fold; agenda housekeeping |

## 6. Build order: the smallest steps that make the robot visibly alive first

Each phase is shippable alone, measured, and reversible by a knob.

1. **Phase A, aliveness (days).**
   - L0 defaults: idle glances, orienting and the mood push on change.
   - The arrival greeting on by default, and put in the env example.
   - Measure: body actions per hour while present, and Ryan's read of "does it
     look alive".
2. **Phase B, the scene.**
   - The `social_scene` writer from existing perception; the brief renders
     from it (no empty sections); openings as events.
   - Measure: openings per hour by kind, and the fraction of scene fields
     fresh.
3. **Phase C, the moment and the ladder (rungs 0 to 3).**
   - L3 with a cautious prior, only nonverbal rungs, plus the `bid` frame.
   - Measure: bids per hour, response rate, time to response.
4. **Phase D, the agenda and speech (rungs 4 and 5).**
   - The agenda table; intentions, reminders, rituals and becoming outputs
     written to it; L4 words for chosen items.
   - Measure: items raised against expired, and replies per remark.
5. **Phase E, own activities.**
   - The repertoire, body signatures, and reading producing agenda items.
6. **Phase F, learning.**
   - The nightly receptivity fold; the parameters move from their priors.

## 7. How we will know it works (requirement by requirement)

Each metric is a query over ledger rows written by L5 and L1.

| requirement | measure | healthy looks like |
|---|---|---|
| 1 visibly alive | rung 0-2 actions per present hour | tens per hour, spread out, not bursts |
| 2 own business | share of absent time in an activity; agenda items sourced from activities | most idle time is "doing something" |
| 3 opening-timed | share of initiations within 3 s of an opening | high; almost none mid-activity |
| 4 escalates and reads | the rung distribution; the share of rung 4+ preceded by an answered bid | a pyramid; most speech follows an answered bid |
| 5 keeps a list | agenda raised before expiry; commitments met by their must-by | high; missed commitments are few and admitted |
| 6 per-person | the receptivity posterior per person diverges from the prior | yes, within weeks |
| 7 moods show | posture changes per hour correlated with mood changes | visible, not constant |
| 8 learns its welcome | rejection rate falls over weeks at fixed initiation opportunities | falling |

**Annoyance is measured too:** "not now" and "shh" counts per day, and
barge-ins on autonomous speech. Each is a regression signal, and never a
number to push to zero by silencing the robot.

## 8. Decisions that are Ryan's (RYAN-DECISIONS 26)

1. **How sociable by default?** The prior's starting receptivity and the rung
   costs. A cautious start learns up; a warm start learns down.
2. **Hours:** keep a hard deep-night window, and let quiet hours only price
   speech (this design's default)?
3. **Strangers and guests:** may the robot initiate (rungs 3 to 5) with people
   it does not know, or only acknowledge them (rungs 0 to 2)?
4. **Its own business:** which activities are allowed. For example, may it put
   music on when alone, and at what volume and hours (RRRobot's rule was
   office only, volume 8, 17:00 to 22:00)?

## 9. Risks

- **Openings are only as good as perception.** A missed look-back reads as a
  rejection. Mitigation: learn slowly, count only explicit verbal rejections
  as strong, and require several unanswered bids before a person's
  receptivity moves.
- **The body is the actor.** Phase A depends on the body app being up. It has
  had outages (RYAN-DECISIONS 18), and nothing here works while it is down.
- **New rows mean new privacy surfaces.** Scene activity and outcome rows are
  about Ryan. They record kinds and times, never words (CLAUDE.md), and the
  console shows them behind the token like everything else.
- **Porting RRRobot's constants was the easy path, and it led here.** Every
  number in this design (costs, priors, windows) is a starting guess that is
  measured and moved, and none is a rule.
