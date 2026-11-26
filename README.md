# Hexapod: a desk robot with a mind of its own

This repository is the mind of a small desk robot. The robot is a Reachy Mini: a head on a turning body, with a camera, microphones, a speaker, two antennas and lit eyes. It lives on Ryan's desk. It sees who is in the room, listens, talks, remembers, and has a life of its own between conversations.

Everything runs on two small computers beside it. No cloud model is involved: speech recognition, the voice, vision and the language models are all local. The internet is used only for what the robot looks up (web search, news and weather, calendars).

**The central idea: the personality is not written down anywhere.** There is no script that says "greet him in the morning" and no file that says "likes jazz". Many small systems each do one honest job (seeing the room, reading a good moment, feeling a mood, wanting something, thinking the day over, remembering), and the character is what appears when they run against real life for weeks.

This README is the ten-minute overview. The full design, with the reason behind each rule, is [docs/architecture/personality.md](docs/architecture/personality.md), and every part below links to its section there. That document ends with [a table of what actually runs today](docs/architecture/personality.md#14-the-audit-what-runs-today).

Why "Hexapod"? The project began as a plan for a six-legged walking base to carry the robot. The work so far is the robot's mind; [`teensy/`](teensy/README.md) is the first step toward moving.

## The ideas everything follows

| Idea | In plain words |
|---|---|
| Grounded in what happened | Every like, habit and opinion traces to something real: a face that arrived, a sentence he said, a track that played. Its own guesses are labelled as guesses and never become evidence. |
| Good moments, not clocks | The robot acts when a person made a moment for it (a look, a pause, an arrival), never because a timer fired. Answering a look comes before raising anything of its own. |
| Feelings adjust, never command | A mood makes the robot quicker or slower to act on a real reason. It cannot make it act with no reason. |
| One mouth, one decider | One part speaks. One part decides whether and when the robot acts on its own. Everything that thinks in the background writes notes and never speaks. |
| Quiet beats wrong | A confidently wrong robot is worse than a quiet one. "I cannot see" is said plainly and never passed off as "nobody is here". |
| Pressures, not caps | Nothing is limited by a count per day. Doing a thing makes doing it again cost more for a while, and a strong enough reason still gets through. The few hard rules are Ryan's: asleep, it starts nothing; muted, it is not listening. |
| Everything is on the record | What it saw, said, thought and decided is stored, and the console shows all of it. |

More: [1. The thesis](docs/architecture/personality.md#1-the-thesis).

## The whole robot in one picture

```mermaid
flowchart TD
    world["The world: Ryan, visitors, the room, music"]
    senses["Senses: camera, microphones, touch"]
    perceive["Perceive: who is here, what is happening, what was said"]
    social["Social scene: is a conversation open, is this a good moment"]
    feel["Feel: mood, needs, rest"]
    think["Think between turns: quick notices, thinking passes, research"]
    want["Want: goals, questions, plans, rituals"]
    agenda["The agenda: things to bring up"]
    decider{"The one decider: act now, and how?"}
    turn["The turn: prompt, reply, tools"]
    act["Act: voice, head, antennas, eyes, sounds"]
    memory[("Remember: one store")]
    night["Nightly work: the day summed up, topic pages, learning"]

    world --> senses --> perceive --> social
    social -->|"he spoke to it"| turn
    social -->|"a good moment"| decider
    perceive --> think
    think --> want --> agenda --> decider
    think --> feel
    feel -.->|"colours"| turn
    feel -.->|"turns up or down"| decider
    decider -->|"speak up"| turn
    decider -->|"glance or gesture"| act
    turn --> act --> world
    perceive & turn & think --> memory
    memory -->|"recall"| turn
    memory -->|"the lived record"| think
    memory --> night
    night --> want
    night -.-> feel
```

There are two ways to reach the voice. The short one is a turn: he speaks, it answers. The long one runs through thinking, wanting, the agenda and the one decider, and it is how the robot comes to say something nobody asked for. Memory feeds both: recall goes into every reply, and the day's record is what its thinking is about. The console arranges the same picture as six stages: World, Perceive, Feel, Think, Act, Remember.

## The core systems

### What comes in

The senses are few: a **camera** in the head, read a few times a second; **microphones**, which give speech and the direction a voice came from; and **touch**, where two knocks on the head mute or unmute it and mean nothing else. It also knows **what music is playing**, because the house music system tells it. Sounds that are not speech are deliberately out of scope.

Detail: [2.1 The room model](docs/architecture/personality.md#s2-1), [2.5 Hearing](docs/architecture/personality.md#s2-5), [2.6 The body's senses](docs/architecture/personality.md#s2-6).

### Making sense of it

Perception turns the camera into a few facts that are true, so nothing later has to look again: **who is here** (a named person, a stranger it has met before, or a face not yet identified), whether they are looking at the robot, and which **objects** are where. This fast path uses no language model, and a dark camera is reported as "cannot see", never as an empty room. Two slower readers say **what is happening**: one describes a moment when the picture changes, the other names the activity once a minute. Nothing recognises voices: a spoken line is tied to a face only when exactly one attentive person is in view.

From these the brain keeps one running picture of the **social scene**, including the **openings**: moments a person made in which the robot could act, such as a held look, a pause after speaking, an arrival or a change of activity. A learned sense of **the usual day** passes on only real surprises.

Detail: [2.1 The room model](docs/architecture/personality.md#s2-1), [2.2 The temporal stream](docs/architecture/personality.md#s2-2), [2.3 The social scene](docs/architecture/personality.md#s2-3), [2.4 Expectation](docs/architecture/personality.md#s2-4).

### Who it answers, and when

Whether a voice is meant for the robot is a state it keeps, not a guess made per sentence.

- **A conversation opens** on its name, on an arrival, or when he replies within about a minute and a half of the robot finishing something it said to him. It stays open through pauses and glances away, and closes when he has been out of view for thirty seconds, when its last line goes unanswered, on the mute, or on "be quiet".
- **Closed**, it overhears and answers nothing without its name. With **nobody in view** and the camera working, only its name gets an answer, and nothing is said unprompted to an empty room.
- **"Be quiet"** is checked by a small model, and unless the answer is a clear no the robot stops speaking up to that person; the hold fades over about half an hour.
- **Mute** is one switch (the console, two knocks on the head, or "mute yourself"). **Asleep**, the robot starts nothing; a new person, its name or speech wakes it.

The eyes show the mode: a paler shade while it only overhears, the usual blue while it listens.

Detail: [3.2 Openness](docs/architecture/personality.md#s3-2), [3.3 Answering first](docs/architecture/personality.md#s3-3), [2.5 Hearing](docs/architecture/personality.md#s2-5), [5.4 Soma and rest](docs/architecture/personality.md#s5-4).

### The turn

A turn is one exchange: he says something and the robot answers.

1. **Hearing.** Each utterance is heard twice: a fast transcriber gives the words as they come (which lets him interrupt), then a stronger model re-reads the same audio, because the fast one damages names.
2. **The prompt** is built in three tiers: a *stable part* that rarely changes (who the robot is, the people it knows, what is on its mind, a one-line index of what it knows about), the conversation so far, and a *live tail* that is fresh each turn (the time, the room, how it feels, a recent thought, something it just noticed). A memory search that must finish in under half a second adds what it recalls.
3. **The reply** is written by the main language model and streamed to the voice as it comes. Anything that is the model thinking rather than speaking is filtered out before it can be said.
4. **Tools** let a reply remember or recall, look through the camera, name a face, read the news, weather and calendar, search the web, think harder, work the lights and climate, play music, and set a reminder or a timer.
5. **Late lookups.** As he finishes speaking, a second, smaller model judges whether the turn needs a web search or a deeper memory search and starts them beside the reply. A web result that arrives while the reply is being written is folded in at a sentence boundary; a memory result is kept for his next turn.

If he speaks while it is talking, his words cut the reply. A short private check after each reply, to see whether one more thing is worth adding, is **planned** and not built.

Detail: [2.5 Hearing](docs/architecture/personality.md#s2-5), [7.1 The three tiers of context](docs/architecture/personality.md#s7-1), [9. The hands](docs/architecture/personality.md#9-the-hands-tools-and-being-useful), [the late-lookup design](docs/architecture/late-context-design-draft.md).

### The felt state

Feelings are real state with their own dynamics. They colour how the robot sounds and moves, and they make it quicker or slower to act; they never trigger an action by themselves. **Mood** has two layers: a slow daily baseline, and a fast layer for what just happened (a kind word, a slight, an arrival) that fades in minutes and lands harder when it repeats. Three **needs** (company, stimulation, growth) tilt what it wants next. **Rest** is how awake it is: wakefulness runs down, faster at night; a drowsy robot slows and goes quiet, and asleep it starts nothing. Its **vitals** (sight, room sense, whether its models answer, memory, disk) are mentioned only when one is off. Its **tastes and opinions** are its own, built from verdicts it actually voiced.

Detail: [5.1 Mood](docs/architecture/personality.md#s5-1), [5.2 Needs](docs/architecture/personality.md#s5-2), [5.3 Tastes and opinions](docs/architecture/personality.md#s5-3), [5.4 Soma and rest](docs/architecture/personality.md#s5-4).

### The inner life between turns

When nobody is talking to it the robot keeps living, and this is where its character is made. The inner life never speaks and never moves the body. It writes: feelings, notes, questions, ideas.

- **The subconscious**: a small, fast pass with one short thought about each change in the room.
- **Thinking passes**: private, slower thoughts about a conversation just finished, an arrival, something new in view, or a goal or question it holds. With nobody waiting, a pass may spend ten minutes and sixteen lookups **researching** a question, and it writes what it found with the source.
- **Reflective faculties** look for patterns in what it has lived, imagine futures, replay an exchange that could have gone better, and keep a standing concern in mind.
- **Its own activities**: watching the room, reading up on a curiosity, dozing, making something short (music for itself is built and switched off today).

His voice outranks all of it: while a reply is coming or being spoken, background work is not started, and work under way is dropped and run again later.

Detail: [4. The inner life](docs/architecture/personality.md#4-the-inner-life-what-runs-between-turns), [4.1 Mulling](docs/architecture/personality.md#s4-1), [4.2 Research](docs/architecture/personality.md#s4-2), [4.3 The reflective faculties](docs/architecture/personality.md#s4-3), [4.4 Own activities](docs/architecture/personality.md#s4-4), [4.5 The eyes of the inner life, then the subconscious](docs/architecture/personality.md#s4-5).

### Wanting

Plain lists in the store give the robot things to want, wonder about, commit to and repeat. **Goals** it sets itself, each grown from something real (his words first); a step is something the robot does itself, such as a lookup, before it becomes a question for him. **Curiosities** are its open questions; the ones only he can answer are kept for him and asked when he could be asked, and his answer closes them. **Interests** are what goals and questions leave behind: a charge per topic that fades unless something feeds it. **Intentions** are "when X happens, do Y" plans, because a language model will not hold a plan across days; a **reminder** waits for a good moment once due, and a **timer** is the one thing that fires on the clock. **Rituals** are recurring beats such as the morning greeting and the welcome back.

Detail: [6.1 Goals](docs/architecture/personality.md#s6-1), [6.2 Curiosity and interests](docs/architecture/personality.md#s6-2), [6.3 Intentions, reminders and timers](docs/architecture/personality.md#s6-3), [6.4 Rituals](docs/architecture/personality.md#s6-4).

### Speaking up unprompted

Everything the robot means to bring up goes on one list, **the agenda**: a ritual that is due, a finding from a goal, a question for him, an overnight note, a reaction to what he just did. One decider spends it. At each opening it weighs how much the robot wants the thing against how much it would intrude, and picks the smallest act that serves: a glance, a flick of the antennas, a small sound, a show of feeling, one short remark, a question. Only when words are needed is the language model asked for a sentence, and it may decline. Nothing is capped by a count. Each act leaves a **pressure**: a cost against doing the same kind of thing again, which fades with time and faster once he takes it up. Each night the robot also learns, per person, how welcome its glances and remarks have been.

Detail: [3.4 Motives and the agenda](docs/architecture/personality.md#s3-4), [3.5 The moment](docs/architecture/personality.md#s3-5), [3.6 Deliberation and expression](docs/architecture/personality.md#s3-6), [3.7 The decision engine](docs/architecture/personality.md#s3-7), [3.8 Learning](docs/architecture/personality.md#s3-8).

### Memory

Everything is kept in one store: a running record (turns, what was seen, every decision) and current state (mood, goals, open questions). Out of it the robot keeps **facts**, each marked with how it was learned (told, found, seen, heard or thought); **people**, a record per person; **topic pages**, what it knows grouped by subject, each with a short card whose every line cites the records behind it; and **its own story**, an episode per day and a chapter per week. Memory comes back automatically (a quick search adds what is relevant to every reply) and on request (the robot can search its memory, open a page, or look up a whole day).

Two rules keep it honest. Its own background thoughts are tagged and never counted as things that happened. And only what was actually heard counts as said: a reply that was cut off is not remembered as something it told him.

Detail: [7.1 Context](docs/architecture/personality.md#s7-1), [7.2 Recall and topic pages](docs/architecture/personality.md#s7-2), [7.3 The nightly becoming](docs/architecture/personality.md#s7-3), [7.4 The autobiography](docs/architecture/personality.md#s7-4), [8. The firewalls](docs/architecture/personality.md#8-the-firewalls-keeping-emergence-honest).

### The body

The brain picks where the head looks as a policy: explore the room, follow a person, glance at something, look away, turn to a voice. Interest in a person fades unless they speak, so it does not stare, and before it speaks up it turns to the person it is addressing. When the head follows someone walking past, the body starts turning early rather than waiting for the head to reach its limit. Every pose passes **one motion limiter** just before the motors: joint ranges, what the head can physically reach, and how fast it may get there. Feeling shows in the tilt and height of the head, the antennas and the eyes, never in where the head points; a change of mood plays one small gesture and lets go (a posture held for as long as the mood lasts is built and switched off). A few **sounds** stand in for words: a chirp for "I heard you", a soft thinking sound if a reply is slow, a tool sound, two mute cues.

Detail: [3.1 Reflex and the gaze policy](docs/architecture/personality.md#s3-1), [12. The body plan](docs/architecture/personality.md#12-the-body-plan).

### The console

The console is a web page served by the brain, for watching the mind work. It is a map of six stages (World, Perceive, Feel, Think, Act, Remember) at three depths: a figure on the map for each thing a stage does, a summary card per system, and a full page behind each card. It also holds the live conversation (typing there is the same conversation as speaking), the prompt exactly as it was sent, the robot's private thoughts folded away among the turns, and the settings.

Detail: [11. The console](docs/architecture/personality.md#11-watching-the-mind-work-the-console), [console/README.md](console/README.md).

## How the systems interact

### One spoken turn

```mermaid
sequenceDiagram
    actor R as Ryan
    participant B as Body on the Pi
    participant G as Brain
    participant S as Speech box
    participant M as Main model
    participant T as Tools and lookups

    R->>B: speaks
    B->>G: microphone audio
    G->>S: audio
    S-->>G: words as they come, then a second, stronger listen
    Note over G: Is it for me? Muted, asleep, conversation open, my name, anyone in view
    alt not for the robot
        G-->>G: kept as overheard, no reply
    else for the robot
        G->>B: a short chirp, meaning I heard you
        Note over G: Background thinking stops. Prompt built from the stable part, the live tail, quick recall
        par the reply
            G->>M: the prompt
        and an early lookup
            G->>T: second model judges, a web or memory search may start
        end
        M-->>G: the reply, streaming
        G->>S: text for the voice
        S-->>G: speech audio
        G->>B: speech audio, with head, antennas and eyes
        B-->>R: speaks
        opt a tool call, or a web result that lands mid-reply
            M->>T: tool call
            T-->>M: result
            Note over G,M: What was already said stands, and the rest continues with the result
        end
        Note over G: Afterwards the mood and open questions are updated, and thinking resumes
    end
```

The first decision is whether the words are for the robot at all; most overheard speech stops there. The lookup starts beside the reply, never ahead of it, so an ordinary answer is not delayed.

### The life between turns

```mermaid
flowchart TD
    change["Something changed: a scene, an arrival, words overheard, a track starting"]
    quiet["Nothing is happening and boredom builds"]
    held["A goal, question or interest it holds"]
    notice["Subconscious: one quick thought per change"]
    urge(["The urge to think"])
    mull["Thinking pass: private, with tools and time to look things up"]
    reflect["Reflective passes: patterns, wishes, replays, concerns"]
    inner["A feeling, a note, a fact it worked out"]
    question["A question"]
    finding["A goal step or a finding"]
    idea["Something to bring up"]
    agenda["The agenda: one list"]
    decider{"The one decider, asked at each opening"}
    say["One remark or a question, said aloud"]
    gesture["A glance, the antennas, a small sound"]
    later["Not now: the want keeps building"]

    change --> notice
    notice -->|"worth thinking over"| urge
    notice -->|"a notice"| decider
    quiet & held --> urge
    urge -->|"the decider allows it"| mull
    mull --> inner & question & finding & idea
    reflect --> question & idea
    question -->|"one for him"| agenda
    finding -->|"not yet told"| agenda
    idea --> agenda
    agenda --> decider
    decider --> say & gesture & later
```

A thought never reaches the voice directly. It can only leave something on the agenda, and the same decider that guards his attention chooses the moment. Thinking is itself a want that the decider grants, which is why the robot does not think while asleep or while he is talking to it.

### Mood

```mermaid
flowchart LR
    events["What just happened: warm or rude words, an arrival, music, a question answered, how it woke"]
    judge["After each exchange: how did that land?"]
    clock["Time of day"]
    yesterday["Yesterday's overall tone"]
    fast["Fast layer: fades in minutes, a repeat lands harder"]
    slow["Slow layer: a daily baseline, nudged each night"]
    mood(["Felt mood"])
    needs["Needs: company, stimulation, growth"]
    rest["Rest: how awake it is"]
    voice["Voice: each reply starts from the mood"]
    bodyshow["Body: one small gesture when the mood changes"]
    told["Prompt: one line on how it feels and why"]
    ready["The decider: how readily it speaks up or thinks"]

    events & judge --> fast
    clock & yesterday --> slow
    fast & slow --> mood
    mood --> voice & bodyshow & told
    mood -->|"multiplies a real want"| ready
    needs -->|"what it wants most"| ready
    clock --> rest
    rest -->|"damps, and asleep silences"| ready
```

Mood reaches behaviour through four doors only: the voice, a gesture, one line of the prompt, and a multiplier at the decider. A multiplier of a want that is zero is still zero, so a lonely robot acts sooner on a real reason and cannot act on loneliness alone. Sadness lowers its tone, not its willingness.

### Memory, from day to night

```mermaid
flowchart LR
    subgraph day["During the day"]
        said["What was said, and whether it was heard"]
        seen["Who came and went, what was seen, what played"]
        thoughts["Its own thoughts, tagged as its own"]
        kept["Facts, questions, goals, findings"]
    end
    store[("One store")]
    subgraph nightly["At night"]
        digest["One summary of the day"]
        pages["Topic pages filed, rewritten and linked"]
        ledgers["Goals, questions, interests, people and rituals updated"]
        story["A day episode, and a chapter when the week closes"]
        learn["Learning: mood baseline, the usual day, how welcome it is"]
    end
    subgraph back["How it comes back"]
        always["Always in the prompt: people it knows, what is on its mind, the page index"]
        quick["Quick recall on every turn"]
        asked["On request: search memory, open a page, look up a day"]
        morning["A note for him about what it did overnight"]
    end

    said & seen & thoughts & kept --> store
    store --> digest
    digest --> pages & ledgers & story & learn
    store --> quick & asked
    pages --> always & asked
    ledgers --> always & morning
    story --> asked
```

The day is read once, into a single summary, and every nightly job works from that. The conversation itself is forgotten when the session rolls over; what the night made of it is what persists. That is how the character stays continuous while the chat history does not.

## Hardware and processes

```mermaid
flowchart LR
    subgraph pi["The robot: a Reachy Mini and its own Pi"]
        body["Body app: microphones, speaker, camera, head, antennas, eyes, touch"]
    end
    subgraph box1["Brain box: gx10-1"]
        brain["Brain: turns, tools, the mind's jobs, the social layer, the console"]
        perception["Perception: faces, objects, the scene"]
        mainmodel["Main language model"]
        store[("One SQLite store")]
    end
    subgraph box2["Speech box: gx10-2"]
        stt["Speech to text: streaming, then a second listen"]
        tts["The voice: text to speech"]
        second["Second, smaller model"]
        snap["Decision engine: quick closed questions"]
    end
    browser["The console, in a browser"]

    body -->|"microphone audio, touch, sound direction"| brain
    brain -->|"speech audio, gaze, emotion, rest"| body
    body -->|"camera frames"| perception
    perception -->|"what it sees"| store
    brain --- store
    brain -->|"prompts"| mainmodel
    brain -->|"audio in, words out"| stt
    brain -->|"words in, audio out"| tts
    brain -->|"background judgements"| second
    brain -->|"was that a be quiet?"| snap
    perception -->|"describe this frame"| second
    browser --- brain
```

Three programs of the project's own (body, brain, perception) run beside the model services, and each keeps working in a reduced way when another is down. The **body** app on the robot's Pi owns the microphones, speaker, camera, motors, eyes and touch, plays the robot's sounds, applies the motion limiter, and runs no language model. The **brain** and **perception** share the brain box with the main language model. The speech box holds speech to text, the voice, the second model that background work uses, and the decision engine. The two boxes are small GPU computers (ASUS Ascent GX10); they and the Pi share one network switch, and everything the robot knows is one SQLite database on the brain box.

Detail: [12. The body plan](docs/architecture/personality.md#12-the-body-plan); the message formats between the parts are in [docs/contracts/](docs/contracts/README.md).

## Designed but not running yet

The architecture document describes the robot as it is meant to be; its [audit table](docs/architecture/personality.md#14-the-audit-what-runs-today) says what runs. The main gaps:

| Planned or switched off | State |
|---|---|
| A follow-up thought after a reply ("one more thing") | Planned: designed in the [late-lookup draft](docs/architecture/late-context-design-draft.md), not built |
| A held posture for the current mood | Built, switched off: it froze the head in an odd pose |
| Music the robot plays for itself | Built, switched off on the robot |
| A goal to make or study something, seen through to the finish | Built; not yet seen to complete on the robot |
| More quick judgements by the decision engine | Only "is that a be quiet?" decides anything; three more are built and off, three not built |
| Named eras of its life; an identity file it rewrites itself; a warm cache of memories between turns | Planned, not built |
| The right antenna | Offline for now (it stopped moving); the left antenna and the head carry every gesture |

## Repo layout

| Path | What it is |
|---|---|
| `brain/` | The brain process: the turn engine, prompt building, tools, the voice gateway, the social layer, the scheduler, the store, the console's API |
| `mind/` | The personality engines as a library: mood, needs, goals, curiosity, the agenda, rituals, topic pages, the nightly work |
| `perception/` | The camera pipeline: faces, identity, tracking, objects, the scene readers, gaze |
| `body/` | The thin app that runs on the robot's Pi |
| `console/` | The console: one HTML file, no build step ([README](console/README.md)) |
| `prompts/` | The robot's identity and instruction files, kept as reviewable text |
| `deploy/` | Service units, model manifests and container recipes for the two boxes |
| `tools/`, `tests/` | Developer tooling and the test suite; `make lint` and `make test` are the checks every change passes before it is pushed |
| `teensy/` | Firmware bring-up for a Teensy 4.1: the start of making the robot mobile ([README](teensy/README.md)) |
| `bench/`, `base/` | Raw output of measurements, one folder per task; a placeholder tree for the walking base |

| Document | What it holds |
|---|---|
| [docs/architecture/personality.md](docs/architecture/personality.md) | The architecture of record: what each system is for, how they combine, and what runs today |
| [docs/CURRENT.md](docs/CURRENT.md) | The live state of the robot and the work queue |
| [docs/RYAN-DECISIONS.md](docs/RYAN-DECISIONS.md) | Every question put to Ryan, with his answer in his own words |
| [docs/contracts/](docs/contracts/README.md) | The message formats between body, brain, models, store and console |
| [docs/rules/](docs/rules/README.md) | Behaviour rules carried over from the robot's earlier software, the incident log, and the rules that keep replies fast |
| `docs/tasks/`, `docs/results/` | The numbered work briefs, and the write-ups of measurements |
| [CLAUDE.md](CLAUDE.md), [AGENTS.md](AGENTS.md) | The working agreement for the coding sessions that build this |
| [DESIGN-SUMMARY.md](DESIGN-SUMMARY.md), [REWRITE-PLAN.md](REWRITE-PLAN.md), [RRROBOT-ONDEVICE-REVIEW.md](RRROBOT-ONDEVICE-REVIEW.md) | Older planning, kept for reference: the hardware study for the walking robot, the plan for rewriting the robot's earlier software, and the review that came before it |

## Where to read more

| Part of the robot | In the architecture document |
|---|---|
| The principles | [1. The thesis](docs/architecture/personality.md#1-the-thesis): the commitments every system keeps |
| The world coming in | [2.1 The room model](docs/architecture/personality.md#s2-1): faces, identity, objects, the camera's health<br>[2.2 The temporal stream](docs/architecture/personality.md#s2-2): scene events, the minute summary, reacting to something striking<br>[2.3 The social scene](docs/architecture/personality.md#s2-3): conversations and openings<br>[2.4 Expectation](docs/architecture/personality.md#s2-4): the usual day, prediction and surprise<br>[2.5 Hearing](docs/architecture/personality.md#s2-5): hearing twice, overheard speech, interruptions<br>[2.6 The body's senses](docs/architecture/personality.md#s2-6): touch and sound direction |
| The social mind | [3.1 Reflex and the gaze policy](docs/architecture/personality.md#s3-1): where the head looks<br>[3.2 Openness](docs/architecture/personality.md#s3-2): conversation open or closed, nobody in view, the eyes<br>[3.3 Answering first](docs/architecture/personality.md#s3-3): answering a look, dismissals, the table of openings<br>[3.4 Motives and the agenda](docs/architecture/personality.md#s3-4): the agenda and what each kind of want is worth<br>[3.5 The moment](docs/architecture/personality.md#s3-5): the one decider, its formula, pressures<br>[3.6 Deliberation and expression](docs/architecture/personality.md#s3-6): words for a remark, and telling him why it moved<br>[3.7 The decision engine](docs/architecture/personality.md#s3-7): quick closed questions<br>[3.8 Learning](docs/architecture/personality.md#s3-8): what is learned each night about being welcome |
| The inner life | [4.1 Mulling](docs/architecture/personality.md#s4-1): thinking passes<br>[4.2 Research](docs/architecture/personality.md#s4-2): looking things up alone, politely<br>[4.3 The reflective faculties](docs/architecture/personality.md#s4-3): patterns, wishes, replays, standing concerns<br>[4.4 Own activities](docs/architecture/personality.md#s4-4): watching, reading, dozing, music, making things<br>[4.5 The eyes of the inner life](docs/architecture/personality.md#s4-5): what it sees and, in the paragraphs after it, the subconscious |
| The felt state | [5.1 Mood](docs/architecture/personality.md#s5-1): the two layers<br>[5.2 Needs](docs/architecture/personality.md#s5-2): company, stimulation, growth<br>[5.3 Tastes and opinions](docs/architecture/personality.md#s5-3): its own likes and verdicts<br>[5.4 Soma and rest](docs/architecture/personality.md#s5-4): vitals, rest, sleep and waking |
| Wanting | [6.1 Goals](docs/architecture/personality.md#s6-1): goals and their steps<br>[6.2 Curiosity](docs/architecture/personality.md#s6-2): questions, the ones kept for him, interests<br>[6.3 Intentions](docs/architecture/personality.md#s6-3): "when X, do Y", reminders, timers<br>[6.4 Rituals](docs/architecture/personality.md#s6-4): the morning greeting and the welcome back |
| Memory | [7.1 The three tiers of context](docs/architecture/personality.md#s7-1): what goes into a prompt<br>[7.2 Recall](docs/architecture/personality.md#s7-2): recall, topic pages and their links<br>[7.3 The nightly becoming](docs/architecture/personality.md#s7-3): the nightly work and the overnight note<br>[7.4 The autobiography](docs/architecture/personality.md#s7-4): day episodes, week chapters, people<br>[8. The firewalls](docs/architecture/personality.md#8-the-firewalls-keeping-emergence-honest): what keeps it from feeding on itself |
| Tools | [9. The hands](docs/architecture/personality.md#9-the-hands-tools-and-being-useful): tools, news and weather, web lookups, the home, music |
| Worked examples | [10. Four traces](docs/architecture/personality.md#10-four-traces): an arrival, an afternoon alone, a plan kept, a night |
| The console | [11. Watching the mind work](docs/architecture/personality.md#11-watching-the-mind-work-the-console): the map, the chat, the identity file he can edit, the three modes |
| Body and machines | [12. The body plan](docs/architecture/personality.md#12-the-body-plan): machines, the motion limiter, sounds, the store |
| Adding a system | [13. Conventions](docs/architecture/personality.md#13-conventions-for-a-new-system): the rules a new system follows<br>[13.1 The switches](docs/architecture/personality.md#131-the-switches): every switch and what it gates |
| What runs today | [14. The audit](docs/architecture/personality.md#14-the-audit-what-runs-today): one row per system, with its status |
