# Social autonomy: an architecture for a robot that behaves like someone who lives here

**Status:** design, not built. Written 2026-09-30 in the cloud session;
**revised the same day** after a review of the first draft (the review's
findings are in section 10, so a reader can see what changed and why).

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
2. **Answers your small bids before making their own.** You look over, they
   look back. You laugh at something, they smile. You sigh, they glance up.
   Far more of daily social life is answering than starting.
3. **Has their own business.** They are reading, tidying, listening to
   something. That makes them less needy, and it is where the things they later
   bring up come from ("I was just reading about...").
4. **Times what they say to openings, not to a clock.** They speak when you
   come in, look up, finish something, pause, or sigh. They do not speak every
   fifteen minutes.
5. **Escalates gradually and reads the answer.** First a glance, then a small
   sound or a smile, then a word, and only then a conversation. If you do not
   look up, they drop it. If you do, they go on.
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
    now" twice teaches them; so does being laughed with. And they keep trying
    occasionally, or they would never learn that the answer changed.

These ten are the requirements. Each is checked in section 7.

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

### 3.1 L0: reflex (the body, always on)

**Its job** is requirement 1. The robot is never still like a stopped
machine.

**It exists today, partly.** Gaze relay and body-follow are live. Idle glances
(`body` `idle.py:130`) and the motion reaction are off, and the mood posture
is sent only when the socket connects.

**Design:**
- Idle glances, orienting to sound (the direction of arrival) and to motion,
  and mood posture are ON by default.
- They are modulated by three inputs from above: **arousal** (from mood and
  the circadian rhythm), **attention target** (from L3), and **stance**
  (section 3.3), which sets the resting posture.
- **Audience behaviour is a reflex:** when two people talk to each other, the
  robot follows whoever is speaking with its gaze and does not interject. The
  floor logic already knows who has the floor.
- The mood frame is pushed on change, rate-limited, not only on connect.
- The body needs no brain round trip to look alive. The brain steers it; it
  does not animate it.

### 3.2 L1: the social scene

**Its job** is one live, shared answer to "what is going on socially", which
every layer reads. It replaces the half-empty brief (14 of 27 sections
`_absent`) with a structured state.

**Contents,** each field with its producer and its age:
- **People present:** identity (named, known-unnamed, stranger), since when,
  where they are, whether they are looking at the robot (the turn gates
  already read a per-speaker at-robot stamp, `gaze_on_robot()`,
  `brain/turn/gates.py:534-553`), and **how long they were away** before this
  appearance (a minute to the kitchen is not a day at work).
- **Activity:** each person's apparent activity, from the gist and the scene
  describes, with how long it has run.
- **Conversational state:** idle, someone speaking (speech onset), talking to
  the robot, talking to each other, just ended.
- **Openings:** EVENTS, not states. Each carries a kind, a strength, the
  detector that produced it, and an expiry. The expiry depends on the
  detector's latency, because a slow detector reports an opening that is
  already old:

  | opening | detector | typical latency | window |
  |---|---|---|---|
  | a look at the robot | faces, per frame | well under a second | ~4 s |
  | an arrival or return | `person.enter` / `person.reappear` | seconds | ~20 s |
  | a touch | body touch | immediate | ~3 s |
  | a pause after speech | speech onset / end | under a second | ~5 s |
  | a laugh, a sigh | STT or audio events | about a second | ~5 s |
  | a finished activity, a task transition | the gist (periodic) or a SEV describe (~3 s each) | many seconds | ~60 s, and weaker |
  | "the room went quiet" | speech onset absent, motion low | tens of seconds | long, weak |
  | a departure | `person.leave` | LATE, by design: 42 s after the last sighting (`PERSON_TTL_S` + `PERSON_LEAVE_HOLD_S`, `perception/people.py:96-97,142`) | not an opening for speech; a look after them at most |

- **Availability:** a per-person estimate of how interruptible they are now,
  from their activity (deep focus, a call, eating, idle), time of day, their
  recent reactions, and whether they are talking. It is a STATE, so its slow
  detectors are fine.

**Producers are perception's existing streams:** `person.enter`,
`person.leave` and `person.reappear`, per-person gaze, the gist, scene
events, speech onset, the floor's engagement score, touch and rest. The brain
already reads most of these for the turn gates. This layer makes them the
autonomy's input too.

**Rows:** the scene is a `state` row (`social.scene`) rewritten on change,
and each opening is a ledger event (`social.opening`), so the metrics in
section 7 are queries.

### 3.3 Stance: the robot's visible openness

**Its job** is requirement 6, and it is the thing the first draft lacked
between openings. Stance is one variable, held by L3, rendered by L0, and
written as a ledger event on change (`social.stance`):

| stance | what it looks like | what it does to L3 |
|---|---|---|
| **available** | turned toward the room or the person, upright, glancing | the default; bids start at their normal rung |
| **engaged** | oriented to one person, tracking them | answering outranks everything; own initiations pause |
| **absorbed** | in an own activity (section 3.7): a posture and gaze pattern for it | connection's value is lowered; bids to the robot are still answered, one rung lower |
| **withdrawn** | after a rejection or a run of unanswered bids: turned slightly away, quieter | no initiations toward that person for a cooldown; answering still happens |
| **resting** | the rest depth that already exists | only a name or a touch reaches it |

A person can read the stance without a word, which is most of what "open" or
"leave me alone" is between people. And a stance CHANGE is itself a small,
honest social act: turning back toward someone after a cooldown says the
cooldown ended.

### 3.4 Answering: the person's bids come first

**Its job** is requirement 2. Every opening that a person produces TOWARD the
robot is also a bid to it, and it is answered at the matching rung by default:

| the person's bid | the answer (same rung, mirrored) |
|---|---|
| looks at the robot | look back and hold (rung 1) |
| looks and smiles, or laughs | an expression (rung 2) |
| a touch | acknowledge and express (rung 1 to 2) |
| says something to the room, not to the robot | orient and hold (rung 1); no words unless addressed |
| addresses the robot | the turn system, as today |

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
| **Curiosity** | wanting to look at, ask about, or learn something, from novelty in the scene or an open question | `mind/curiosity.py`; scene events |
| **Agenda** | an item to raise (below) | the proposal spool, becoming's outputs, rituals |
| **Care** | responding to apparent distress, a long absence, or a missed routine | `mind/rhythm.py` "expected but missing"; mood reads |
| **Own activity** | continuing, starting or finishing its own occupation (section 3.7) | a new, small module |
| **Rest** | wanting to doze, which suppresses the others, as a real motive rather than only a damper | `body/rest_watch.py`, rest depth |

**Each candidate states:**
- **Target:** a person, the room, or itself.
- **Value:** how much it matters now.
- **Lowest rung that serves it:** a glance serves connection; a question does
  not serve curiosity about a sound.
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
(section 3.4), and then considers the robot's own candidates.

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
is idle and rises with focus. A stranger has a low `welcome`, so only cheap
rungs clear; a commitment has a high `value`, so a costly rung clears even
against focus. Nothing needs a special case.

**Sampling `welcome` from its posterior** (rather than using its mean) is
what stops a cautious prior from locking a person out for ever: an uncertain
posterior sometimes samples high, the robot tries a bid, and the answer moves
the posterior. As certainty grows the samples settle. This is requirement 10's
last sentence, and it is the one piece of the design that guarantees the
learning loop keeps turning.

**The ACTION LADDER** has a cost per rung that rises steeply:

| rung | example | starting cost |
|---|---|---|
| 0 attend | look toward someone | 0 |
| 1 acknowledge | look and hold, a small head tilt, an antenna twitch | 1 |
| 2 express | a posture or emotion shift, a small sound | 2 |
| 3 bid | turn, look, a short chirp or "hm?", wordless (RRRobot's bid, generalised) | 5 |
| 4 remark | one short sentence, no question | 12 |
| 5 open | a question or a topic, which invites a conversation | 20 |

**Escalation reads the answer:**
- A candidate starts at the lowest rung that serves it (or at its obligation
  rung). It climbs one rung only if the last rung RECEIVED a response inside
  its window.
- **A response is defined** by observable signals, in three classes:
  - **positive:** a look back inside the window, speech toward the robot, a
    smile or laugh, a touch, approaching;
  - **none:** nothing inside the window (weak evidence; the person may not
    have noticed);
  - **negative:** "not now", "shh", "quiet", a mute, turning away right after
    the act, a barge-in on autonomous speech (strong evidence, person-scoped).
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
- has a **body signature** (a posture, gaze pattern and tempo), so it is
  legible: it is the absorbed stance's rendering;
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
   object, an unusual activity, someone upset. Its output is an L1 fact, an
   L2 candidate, or a mood shift, never an action. This is where the old
   appraiser's "feel" and "note" verbs go; its "act" verb is gone.
3. **Stream of thought when idle and alone,** at a slow rate. It turns the
   day's material into agenda items. This is where loom and reverie already
   sit.

### 3.9 L5: expression, one vocabulary

**Every rung maps onto one action set** the body already renders or can
render: gaze target, posture and emotion, antenna, sound, and speech with the
existing `[EMOTION:]` and `[LOOK:]` tags.

**Output is always observed:** each act is a ledger event (`social.act`:
rung, target, candidate kind, stance, the opening it used) and its response
is another (`social.outcome`: the class from section 3.6 and the latency).
That pair is the unit L6 learns from, and the rows carry KINDS and TIMES,
never words (CLAUDE.md).

**Speech keeps its one mouth:** the run engine, with its gates, turn-taking
and barge-in. An autonomous remark is a turn with a trigger other than voice,
submitted through the same door (the `proactive` priority that exists and
nothing submits).

### 3.10 L6: learning, the slow loop

**Nightly,** on the day's `social.act` / `social.outcome` pairs:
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
  openings. That produces aliveness without chatter.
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
| L0 | `body` gaze relay, rest, emotion; `idle.py`; the floor logic | Idle and orient ON; mood frame pushed on change; arousal, attention-target and stance inputs; audience following |
| L1 | perception events, `room_now`, gaze, gist and scene events, speech onset, the floor's engagement score | The `social.scene` state row with a writer; `social.opening` events with detector and window; absence-duration; the availability estimate. It replaces `brief.py`'s `_absent` sections (the brief renders from it) |
| stance | rest depth | A stance variable in L3, `social.stance` events, L0 rendering |
| answering | `gaze_on_robot()`, touch, speech onset | The mirror table (section 3.4) as L3's first pass |
| L2 | `mind/drives.py`, `curiosity.py`, `rhythm.py`, `rituals.py`, `intentions.py`, the proposal spool | A candidate interface with obligation; the agenda table with habituation; own-activity choice; motive gains read from the character |
| L3 | `mind/route.py`'s gains and hard gates; `mind_loop/deliver.py`'s lulls | The expected-value decision with sampled receptivity; the ladder; escalation on a defined response; the handoff; backstops. **`route.py`'s scalar gate retires** |
| L4 | `mind_loop` propose and deliver, the gateway, `STAY_SILENT` | Calls triggered by events, not a 10 s appraisal tick; a lower-rung answer allowed |
| L5 | body frames, emotion and look tags, the run engine's `proactive` priority | A `bid` frame; rung-to-action mapping; `social.act` and `social.outcome` rows |
| L6 | `mind/nightly.py` faculties, becoming, rhythm | A receptivity fold (hierarchical); motive gains as becoming's numeric output; agenda housekeeping |

## 6. Build order: the smallest steps that make the robot visibly alive first

Each phase is shippable alone, measured, and reversible by a knob.

1. **Phase A, aliveness (days).**
   - L0 defaults: idle glances, orienting and the mood push on change.
   - The arrival greeting on by default, and put in the env example.
   - Measure: body actions per hour while present, and Ryan's read of "does it
     look alive".
2. **Phase B, the scene.**
   - The `social.scene` writer from existing perception; the brief renders
     from it (no empty sections); `social.opening` events with their detector
     and window; absence duration on appearances.
   - Measure: openings per hour by kind, and the fraction of scene fields
     fresh.
3. **Phase C, answering and stance.**
   - The mirror table: look back, hold, express. Stance rendered by the body.
     `social.act` and `social.outcome` rows from day one.
   - No initiations yet. Measure: bids answered within their window, and the
     first receptivity rows.
4. **Phase D, initiating on the nonverbal rungs (0 to 3).**
   - The expected-value decision with the cautious prior, the `bid` frame,
     escalation on response, the backstops.
   - Measure: bids per hour, response rate by rung, time to response.
5. **Phase E, the agenda and speech (rungs 4 and 5).**
   - The agenda table; intentions, reminders, rituals and becoming outputs
     written to it; obligations; L4 words for chosen items; the handoff.
   - Measure: items raised against expired, replies per remark, commitments
     met by must-by.
6. **Phase F, own activities.**
   - The repertoire, body signatures, and reading producing agenda items.
7. **Phase G, learning.**
   - The nightly receptivity fold; motive gains from becoming; the parameters
     move from their priors.

## 7. How we will know it works (requirement by requirement)

Each metric is a query over `social.*` rows. **Today's baseline** (results
35, 106 and 111): 0 initiations of its own, 73 spoken greetings over the
record, gaze pushed 22,576 times, 98 rest rows, and 1 inner-voice delivery.

| requirement | measure | healthy looks like |
|---|---|---|
| 1 visibly alive | rung 0-2 actions per present hour | tens per hour, spread out, not bursts |
| 2 answers bids | share of the person's bids (looks, touches, laughs) answered inside the window | high, from Phase C |
| 3 own business | share of absent time in an activity; agenda items sourced from activities | most idle time is "doing something" |
| 4 opening-timed | share of initiations inside an opening's window | high; almost none mid-activity |
| 5 escalates and reads | the rung distribution; the share of rung 4+ preceded by an answered bid or carrying an obligation | a pyramid; most speech follows an answered bid |
| 6 shows openness | stance changes per hour; withdrawals that follow a negative outcome | present, and withdrawals only after a cause |
| 7 keeps a list | agenda raised before expiry; commitments met by their must-by | high; missed commitments are few and admitted |
| 8 per-person | the receptivity posterior per person diverges from the shared prior | yes, within weeks |
| 9 moods show | posture changes per hour correlated with mood changes | visible, not constant |
| 10 learns its welcome | negative-outcome rate falls over weeks at fixed opportunity; bids to an uncertain person do not fall to zero | falling, and still exploring |

**Annoyance is measured too:** "not now" and "shh" counts per day, and
barge-ins on autonomous speech. Each is a regression signal, and never a
number to push to zero by silencing the robot.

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

- **Openings are only as good as perception.** A missed look-back reads as
  "none". Mitigation: "none" is weak evidence, negatives must be explicit, the
  windows are sized to the detector, and sampling keeps trying.
- **A departure is a late signal.** `person.leave` arrives 42 s after the
  last sighting, so a spoken goodbye would land on an empty room. Until perception
  has a "heading out" cue, a departure gets a look, not a word.
- **The body is the actor.** Phase A depends on the body app being up. It has
  had outages (RYAN-DECISIONS 18), and nothing here works while it is down.
- **New rows mean new privacy surfaces.** Scene activity and outcome rows are
  about Ryan. They record kinds and times, never words (CLAUDE.md), and the
  console shows them behind the token like everything else.
- **Learning from one person is learning from few rows.** The hierarchy
  (shared, then per-person, then per-context) is there so a context cell with
  three rows does not drive anything.
- **Porting RRRobot's constants was the easy path, and it led here.** Every
  number in this design is a starting guess that is measured and moved, and
  none is a rule.

## 10. What the review of the first draft changed (2026-09-30)

The first draft was reviewed cold the same day. Its faults, and the fix each
became:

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

## 11. Building it on the robot we have: each gap against the real repertoire

Added 2026-09-30 after Ryan asked how the gaps are addressed "given the
limited abilities of the robot". Everything in this section was read from the
code in this tree the same day; each row cites its site. The short answer:
**phases A to E need no new body capability and no new perception model.**
They compose frames the body already renders and signals perception already
publishes, plus four small perception changes. Two things the design named
(laughter and facial expression) cannot be detected on this robot and are
dropped from the tables above; the design does not depend on them.

### 11.1 What the robot can do (outputs), verified

The brain sends the body twelve frame kinds (`brain/src/brain/body/v2.py`,
`docs/contracts/body-protocol-v1.md`). The ones the social layers use:

| frame | fields | what moves | used by the brain today |
|---|---|---|---|
| `gaze` target / hold / release | `yaw_deg, pitch_deg, ttl_ms` (`v2.py:505-575`) | head yaw and pitch; body yaw follows automatically (`motion/sdk.py:254`, `bodyfollow.py`) | yes, the perception relay at 30 Hz |
| `look_at` | `yaw_deg, pitch_deg, kind ∈ {person, object, place, raw}, hold_ms` (`v2.py:577`) | a directed turn, 0.5 s turn and 2.5 s hold (`consumer.py:94-95`) | only from the `[LOOK:]` tag in a reply |
| `emotion` | `tag, intensity 0-1` (`v2.py:640`); eleven tags: sad, excited, surprised, thinking, curious, confused, happy, affectionate, sleepy, focused, angry (`emotion_specs.py:92-434`) | head and antenna pose, and the eye LEDs' colour (`shell/eyes.py:198-210`) | only from the `[EMOTION:]` tag in a reply |
| `mood` | `dominant, intensity, valence, arousal` (`v2.py:407`) | a slow ambient posture (`manager.py:468`) | on socket connect only |
| `rest` | `depth 0-1, resting` (`v2.py:468`) | the doze: pitch, head height, antenna droop, eyes dim (`motion/config.py:95-111`) | yes |
| `sfx` | `bank` from nine synthesised banks: ack, ambient, clobber, face_lock, greeting, reject, thinking, thinking_intro, tool (`v2.py:245-255`) | the speaker; the ack chirp is 250 ms at peak 0.18 (`shell/sfx.py:124-129`) | ack, tool and ambient only (`brain/body/sfx.py:209-218`); **greeting, face_lock, reject and clobber have never been sent** |
| speech | the run engine's door; a `proactive` priority exists (`turn/states.py:78`) with no submitter | the voice | yes, on turns |

**What it cannot do:** no direct antenna, roll or height command (they move
only inside an emotion, the mood posture, rest and breathing); no approach or
locomotion; no hands; the eyes are one RGB LED each. The body has no local
face tracker in the shell (`GazeConsumer` is built with none, `app.py:727`),
so head-follow is the brain's over the link.

**Body reflexes, as they are:** breathing ON; idle glances OFF
(`idle.py:130`); the motion reaction is dead, not off: its camera worker has
no `get_motion_reaction()` and the exception is swallowed per tick
(`voices.py:1439-1442`); sound-direction turning is NOT implemented (the
direction of arrival is reported at 1 Hz as `sensors.doa_deg`, parsed by the
brain at `v2.py:883`, and consumed by nothing); the listening, nod and
speech-wobble voices are registered and never driven (`manager.py:309-319`);
touch is OFF until an env line at a deploy Ryan is present for
(`shell/config.py:379`, RYAN-DECISIONS 20).

### 11.2 What the robot can see (inputs), verified

| signal | where | rate and quality |
|---|---|---|
| faces, identity (named, anonymous pid), bearing | `room.py:840-893`; `persons.py` | 8 Hz tick; `room_now` rewritten on any change (`room.py:935`) and at least every 5 s (`:161`) |
| **a person looking at the robot** | `roster[].attentive` (`room.py:864`): head yaw within about 35° for a 1.5 s median, with hysteresis (`track.py:141-162`) | HEAD POSE, not eyes. Rules caveat 5 records it flipping "multiple times per minute on a static person". And the floor gate's `gaze` map has been `{}` since task 31 by decision (`room.py:805-826`), so `gaze_on_robot()` has never returned True |
| arrival, return, departure | `person.enter`, `person.reappear`, `person.leave` (`people.py:142-182`) | leave is 42 s late by design; enter has a 600 s refractory |
| speech start and end, who spoke | the voice gateway's VAD and diarization (`vad.py:347-364`, `diarization.py:246-338`) | sub-second; speaker ids unreliable across utterances; voice-to-face binding uses the attentive pid (`turn/binder.py`) |
| activity | `room_now.gist.text`, one prose sentence every 60 s (`gist.py:1510-1524`); `room_now.doing.text` per motion event, 6 s cooldown (`sev.py:3917-3934`) | prose only, no structured field; the describe costs about 3 s of Tier A |
| objects | `room_now.objects` (`room.py:735-766`) | 1 fps, forty classes |
| touch | body telemetry to a ledger row (`telemetry.py:222-236`) | when enabled |
| **not available** | facial expression; laughter or sighs (STT emits text only); distance (`distance_for_face_px` exists at `pixel_scale.py:132` and is used only for thresholds; the largest box is "nearest"); an acoustic room-quiet detector; motion energy on `room_now` | |

### 11.3 The ladder, composed from existing frames

No `bid` frame is needed. Each rung is a small composition L5 sends:

| rung | composition (all existing frames) |
|---|---|
| 0 attend | `look_at kind=person` at the person's bearing |
| 1 acknowledge | `gaze hold` on the person for 2 to 3 s, plus `emotion curious` at 0.3 (a small head tilt and antenna lift) |
| 2 express | `emotion <tag>` at 0.5 to 0.7, chosen by mood valence (happy, affectionate, curious, surprised); a `mood` push if the mood changed |
| 3 bid | `look_at person` + `emotion curious 0.6` + `sfx face_lock` or `sfx greeting` (short, already synthesised, never yet played) |
| 4 remark, 5 open | the run engine with the `proactive` priority; `[EMOTION:]` and `[LOOK:]` tags as today |

The `bid` frame in section 5 becomes a brain-side helper (`brain/body/bid.py`)
that emits that composition and writes the `social.act` row; the body's
protocol does not change, which keeps phases A to D off the Pi deploy path.

### 11.4 Stance, rendered with what exists

| stance | rendering |
|---|---|
| available | `mood` at mid arousal; gaze free (the relay follows faces) |
| engaged | `gaze hold` on the person, refreshed while the conversation runs |
| absorbed | `look_at kind=place` at a fixed spot (the window, the room's centre) with a long `hold_ms`, `emotion thinking` or `focused` at 0.3, `sfx ambient` loop optional |
| withdrawn | `look_at kind=place` away from the person, `mood` at low arousal and neutral valence |
| resting | `rest` depth, as today |

### 11.5 Openings, with the detector each one has

| opening | built from | quality, and what to do about it |
|---|---|---|
| a look at the robot | the RISING EDGE of `roster[].attentive` after ≥ 10 s not attentive | noisy head-pose proxy. It is acceptable because rungs 0 and 1 cost nothing: a false opening costs a glance. The same edge fills the floor gate's dead `gaze` map (perception change 1, below) |
| arrival, return | `person.enter` / `person.reappear` plus absence duration from the persons store's last-seen | good; the 600 s enter refractory already habituates it |
| a pause after speech | the gateway's `speech_end` / `turn_end` | good |
| someone speaks to the room, not to the robot | a `final` transcript the turn gates did not admit as addressed | good; the answer is rung 1, never words |
| a touch | body `touch` | good once `BODY_TOUCH` is on |
| a finished activity, a transition | a change in the gist's structured `activity` field (perception change 2) | slow (60 s cadence), weak; window 60 s |
| the room went quiet | no speech onset for N minutes and SEV's low-motion re-check (`sev.py:276`) reporting low | derivable in the brain from rows it has; slow, weak |
| a laugh, a sigh, a smile | **dropped**: not detectable here | if ever wanted: an audio-event classifier beside STT on gx10-2, a separate task |
| a departure | `person.leave`, 42 s late | a look after them at most |

### 11.6 Responses, from what can be observed

| class | signals available |
|---|---|
| positive | `attentive` rising inside the window; speech onset with the turn gates admitting it as addressed; a touch; the person's bearing moving toward the robot's centre (approach, from bearing only) |
| none | nothing inside the window |
| negative | a transcript matching a short refusal list ("not now", "shh", "quiet", "stop"), MATCHED in the brain and never logged; a mute; a barge-in on autonomous speech; `attentive` falling within 2 s of a rung-3+ act |

No smile or laugh in the positive class, which is why "none" is weak
evidence: a person who smiled and did not look reads as none.

### 11.7 The four perception changes, ranked by cost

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
4. **Consume the direction of arrival:** when no face is in view and
   `sensors.doa_deg` arrives with confidence, `look_at kind=raw` toward it.
   The orient reflex, brain-side, no body change.

Body-side, and only when a Pi deploy is taken for other reasons: idle glances
ON (`idle.py:130`); the motion reaction either given a worker or removed
(`voices.py:1439`); touch ON in the env.

### 11.8 Where the code lives

- **L1 in the brain,** not perception: the scene needs speech state (the
  gateway) and touch (body telemetry) as well as `room_now`. A small module
  `brain/social/scene.py` reads the store's `room_now`, subscribes to the
  gateway's speech events and body telemetry, writes `social.scene` and
  `social.opening`. Latency: one 8 Hz tick plus the brain's read.
- **L2 and L3 replace `mind_loop`'s tick,** not sit beside it: `route.py`'s
  gate and `TICK_S = 10` retire; `brain/social/moment.py` runs on openings
  and on a slow 1 s tick for the boredom floor. The mind faculties
  (`drives`, `curiosity`, `rhythm`, `rituals`, `intentions`) stay where they
  are and gain the candidate interface.
- **L5 is `brain/body/bid.py`** and the run engine's `proactive` door.
- **L6 is one more nightly faculty** in `mind/nightly.py`.
- **Tests** follow the repo's rules: every reader's fixture is built by calling
  the writer; every new gate is driven once to SHUT and once to OPEN; the
  boredom floor and the refractories are tested as sequences, not predicates.
