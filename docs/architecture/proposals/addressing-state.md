# Proposal: when the robot listens, and when it only overhears

Author: the planning session, 2026-10-18 22:4xZ, on Ryan's ask (verbatim: "I'd
like you to think of a more natural / complex / dynamic addressing or wake word
style behavior. The robot often overhears conversations not intended for it, but
I don't want to manage muting and unmuting it all the time. General idea: It
responds when a new arrival happens, or when addressed by it's name (Reachy) or
as "Robot". Once addressed, it responds without being addressed with natural
flowing communication. Once a conversation decays, it goes into it's muted /
unaddressed state and does not respond to speech unless addressed. If it opens
up a conversation, it will hear a response without being addressed - but if
refuted (eg. told "I'm busy" or a variation such as "Not now") or ignored, it
quickly goes back to it's muted / unaddressed state. Flesh out this idea with
specific behavior and propose a design to me"). A PROPOSAL, not architecture of
record until Ryan rules (RYAN-DECISIONS 94); personality.md sections 2.5, 3.2 and
3.3 take the ruled form.

## What exists, which this builds on rather than replaces

- The three turn gates (`brain/turn/gates.py`), presence then rest then FLOOR,
  all in SHADOW today (they log what they would do and admit everything). The
  floor gate is RRRobot's group-turn-taking floor, ported: a NAME BYPASS (the
  robot's name in the text clears any bar), a SOLO BYPASS (one person present
  means respond to everything), an ENGAGEMENT decay (`E = exp(-dt/25 s)` while
  the speaker is the last person the robot answered: "conversation-mode as a
  decay, not a timed mode"), gaze-at-robot evidence, a busyness bar from how
  many are talking and present, and a Tier B classifier verdict with a 1 s
  deadline that fails open. Wake names: `reachy` and the transcription aliases
  (`Richie`, `Reggie`, `Ricci`, `Vg`, `Vee gee`), matched on word boundaries.
- The decision engine's ADDRESSED question (`brain/decision/questions.py`:
  robot, room, another person, self; floor 0.9; shadow, its verdict reaches no
  gate; one-sided: only the three non-robot answers can ever suppress).
- `turns.source = 'overheard'`: speech stored with no run, no reply, counted by
  kind (`engine.overheard`).
- The told-silent damper: `TOLD_SILENT_RE` stamps a global `told_silent_at`
  the social gate consumes as a damper on the robot's own bids.
- The focus level F per person (3.1), half-life 407 s, follow at 0.6, release at
  0.25, which decides the head; and the openness variable (3.2): available,
  engaged, absorbed, withdrawn, resting.
- The console mute: the microphone off, brain-side, surviving restarts.

So the pieces of Ryan's design exist as separate shadows. What is missing is
one STATE that says whether the robot is in a conversation, written down,
driving the floor gate in enforce mode, and ending for the reasons he names.

## The design: one addressing state, three values

`state.social.addressing` per room (one robot, one conversation at a time),
with a transition row on every change (`social.addressing` in the ledger: from,
to, reason, who, the utterance's LENGTH only). The values:

**CLOSED** (his "muted / unaddressed"). Speech is transcribed and stored as
`overheard` and never answered. Four things and only four open it:

1. **Its name**: `reachy`, `robot`, and the aliases, on a word boundary (the
   name bypass as today, `robot` added to the list; "robotic" must not hit, the
   `preachy` rule). The utterance that carried the name is answered.
2. **An arrival**: a person minted or recognised after an absence (the presence
   path's greeting, 210's arrival wake). The robot greets, and the state goes
   to OPENING (below), not OPEN: a greeting is an offer, not a conversation.
3. **A touch or a console action** (the existing wake paths).
4. Optionally, and off by default: the decision engine saying "addressed to the
   robot" at or above 0.9 WITH the speaker's gaze on the robot inside the 4 s
   gaze window. Named so Ryan can switch it on later; the design does not need
   it to work.

Nothing else: not the solo bypass (one person present talking on the phone is
exactly the case he describes), not a sentence that merely sounds like a
question.

**OPEN** (his "once addressed, it responds without being addressed"). Every
utterance from the person it is open with is answered, name or no name, through
the ordinary turn engine. Two refinements keep it natural:

- A second person's speech while OPEN is answered only if the decision engine
  says it was for the robot (or it carries the name); otherwise it is
  overheard. So Ryan talking to the robot while Allison talks to Ryan does not
  pull the robot into their exchange.
- An utterance the decision engine says was addressed to another person, at or
  above 0.9, is overheard even from the open person (the one-sided rule: the
  engine can only suppress, never open).

OPEN ends ("the conversation decays") on the first of:

- **Decay**: no exchange (a turn of his answered by the robot) for the open
  window. Proposed: the window IS the head's engaged band, so the robot listens
  without its name exactly while it is looking at you as engaged: F at or above
  0.6, which after 227 is about five minutes from the last exchange (one knob,
  `FOCUS_FOLLOW_CROSS_S` 300 s; shorten to 120 s if five minutes feels long).
  One state for the eyes and the ears, so what the body shows is what the ears
  do.
- **A dismissal**: "not now", "I'm busy", "quiet", "stop", "later", "go to
  sleep" and the rest of `TOLD_SILENT_RE`, or the decision engine's RESPONSE
  question reading the reply as a refusal: CLOSED at once, plus the existing
  told-silent damper so it does not open a new conversation itself for its
  cooldown.
- **Departure**: the open person leaves the room (`person.leave`).
- **The mute**: the console mute is the hard override and stays.

**OPENING** (his "if it opens up a conversation, it will hear a response"). The
robot has just spoken first: a greeting on an arrival, a remark, a question.
For a REPLY WINDOW (proposed 12 s, the scene's own `reaching.pair` closed window
is about 10 s) it listens to the person it spoke to without the name:

- a reply (any utterance from that person the decision engine does not call a
  dismissal) makes it OPEN;
- a refusal makes it CLOSED at once, with the told-silent damper and a
  receptivity mark against bidding to that person for a while (the posterior
  3.8 already learns from delivered acts);
- silence to the window's end makes it CLOSED quietly, and counts as "ignored"
  for the same posterior (an ignored opening is the strongest signal the robot
  has that now was wrong).

A robot-initiated remark while already OPEN changes nothing (the conversation is
already on).

## What the person sees and hears

- CLOSED: the robot behaves as today's "available": exploring with check-ins,
  greeting arrivals, glancing when looked at, saying nothing to speech. The
  console shows CLOSED and the count of overheard utterances since.
- OPEN: following the person (3.1), answering freely, glances away (226).
- OPENING: looking at the person it spoke to, for the window, then back.
- A one-line "I'll leave you to it" is NOT said on a dismissal: the robot goes
  quiet, which is what was asked for.

## What it costs and what it risks

- A missed name (the transcriber's `Reggie`/`Richie`/`Ricci` problem) leaves
  the robot CLOSED when he wanted it; the alias list already carries the known
  mis-hearings, and the console shows the overheard count so a missed address
  is visible. He can also open it by looking at it and speaking, if the optional
  fourth opener is on.
- A false open from "robot" in ordinary speech ("the robot vacuum") is one
  answered sentence and then OPEN for the window; the dismissal closes it in one
  word. Acceptable, and counted so the rate is known.
- The decision engine moves from shadow to consulted for TWO one-sided
  decisions (suppress a non-robot utterance while OPEN; read a dismissal). It
  fails open to today's path and writes its row either way.
- The solo bypass goes. That is the one behaviour change with teeth: alone in
  the room, the robot no longer answers everything.

## Build shape (one brief, two boxes)

1. The state and its transitions in the brain's turn gates (the floor gate
   becomes this state machine, in ENFORCE for `voice`), with `robot` added to
   the wake names and the solo bypass removed; the state persisted and
   published; a row per transition; the console's badge.
2. The decision engine's two consulted decisions, one-sided, with their rows.
3. The reply window after a robot-initiated utterance, wired at the one place
   the robot speaks first (`perform` and the presence greeting), with the
   posterior mark on refusal or silence.
4. The eyes-and-ears unification: OPEN is the engaged band of the focus level
   (reads F; writes nothing to it), so 227's inputs decide both.
5. Tests drive the state machine through its transitions from writer-built rows
   (the name, the arrival, the decay, each dismissal phrase, the departure, the
   reply, the refusal, the silence), and the live read is a day of transition
   rows: opens by reason, closes by reason, overheard count while CLOSED, and
   his word on whether it feels right.

## Open to Ryan (RYAN-DECISIONS 94)

- The open window: the engaged band as proposed (about five minutes after the
  last exchange), or a shorter fixed window (60 to 120 s)?
- The reply window after the robot speaks first: 12 s?
- Add `robot` as a wake word (yes, per his words), and any other?
- The optional opener (addressed-to-robot plus gaze, no name): off at first?
- Should a dismissal also put the robot to a short "withdrawn" (no bids to that
  person for 10 minutes), or only close the conversation?
