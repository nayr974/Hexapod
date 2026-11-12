# The subconscious: a design

Decision 173 (Ryan, 2026-11-12): "The 'subconcious' 'tier 1' layer (subconcious
-> inner life -> live turn) is supposed to drive a lot of the dynamic behavior
in the original architecture, but I see little evidence that it does much of
anything" / "Agree, bring it back. I think it's a critical piece, put some
significant time and effort into designing how it should best operate to drive
the behavior we're looking for before writing a brief". Decision 174: "it can
be disabled during speech if needed".

A design, not a brief and not a measurement. Built from four code reads (the
original as built, the retired chain in this tree, the engines and the feeds,
his recorded words and a day's events) and one store read by gx10-2
(05:28:54Z, read-only). Every number carries its source at the end.

## 1. What it is, in one paragraph

A small mind that notices. Whenever something changes in the room while
somebody is there, it is shown what changed, what the robot currently wants,
and what it has already noticed today, and it has ONE short thought. The
thought is one of six kinds. Each kind writes into a place that already
exists (mood, a question, the inner life, the gate's candidates); none of them
speaks or moves the body. The one social decider still decides everything the
robot does. The subconscious is what gives it something to decide about.

## 2. Why the last one did little, here and in the original

| what went wrong | where | the answer in this design |
|---|---|---|
| it was blind: no frame, 14 of 27 inputs empty | here | 13 of those inputs now have a producer and a renderer; the frame rides visual events (section 5) |
| it thought on a clock, mostly about nothing: 60% "hold" | both | it runs on a change, never on a tick (section 4) |
| it repeated itself: 43,000 thoughts, 59% on one word; the same alarm 8 times in 10 | original | it carries its own day as a running stream and is told not to re-note what has not changed, the one fix the original measured as working (section 6) |
| its notes went nowhere: written to a file nothing read | both | every kind has a named reader, and a test fails if one loses it (section 7) |
| it was slow: 3.2 s a call, on the engine his voice needs | here | Tier B on the second box, about 0.4 s, paused while anyone speaks (section 5) |
| its "act" made a second decider that spoke around the gate | here | it has no act verb; it can only feed the gate (section 7) |
| it died unnoticed for a month | here | health shows its last pass and last error; silence is visible (section 9) |
| words never met sights: 0 of 26 binds; 17 of 764 watch words | both | meaning is matched by the model, against a short list of the robot's open wants (section 7, "connect") |

## 3. What he asked for, and where each ask lands

- "I've never heard the robot actively comment on something I've done ...
  highly novel events would evoke a reaction" (148) -> a strong `notice` flags
  an opening and the gate may speak or glance.
- "If I pick up the coffee a few minutes later that would be a good time for it
  to speak up on its own, even if the conversation is no longer open" (150) ->
  `connect`: what he said in the last half hour is in front of it when the
  camera reports what he does.
- "attention pressure ... noticing attention from a person, hearing sound from
  a person, or its own thoughts about a present person ... it might find a view
  or object interesting, and stare at it longer / influence the inner voice to
  have thoughts about it" (43) -> thoughts about one thing add up; the gate
  spends the sum; a `mull` hands it to the inner life.
- "analyzing what it's seeing, events, looking up information, and coming up
  with ideas for future conversation or that influence its own personality"
  (71) -> `wonder` and `mull`; nothing here proposes an act.
- "less bids with nothing to tell me" (141) -> anything it raises carries its
  thought as the reason.
- "it generally picks the same topic over and over" (118) -> the stream, and a
  thought about the same thing counts for less each time he lets it pass (119).
- "No hard counters or timers, only triggers and pressure" (83) -> no tick, no
  daily cap, no refractory constant; section 4.
- Asleep it does nothing (67). Toward overheard speech it thinks and never
  acts (his word of 09-11; 138).

## 4. When it runs: on a change, never on a clock

A pass is started by a row, not by a timer. The starting rows, all of which
exist today (about 1,300 a day while he is present):

- a camera event (SEV, about 875 a day with him as actor);
- a confirmed change of activity (about 120 a day);
- someone arriving, leaving or coming back;
- a look held at the robot;
- something said in the room, to it or not;
- a track starting;
- a label the room has not held inside the 30-day horizon (448);
- a rhythm deviation (something expected that did not happen);
- a body beat (soma transition);
- the inner life finishing a thought; a conversation ending.

Three rules shape the flow, none of them a counter:

1. **One pass at a time.** Events that arrive during a pass wait and are taken
   together by the next one (the five most salient). The call's own length is
   the only spacing.
2. **A scene that has not changed is not thought about again.** The old
   skip-if-unchanged key (relative ages and clock stripped) is kept. A quiet
   afternoon produces few passes because little changes, not because a cap
   says so.
3. **Energy thins it.** The salience an event needs rises with rest depth, so
   a drowsy robot notices less and a sleeping one nothing. Nobody present: no
   passes.

**Paused during speech** (decision 174): from his speech onset until the
robot's reply has finished playing, no pass starts, and one in flight closes
its own socket on the onset, the way the gist does. Events from that window
are taken by the first pass after it.

## 5. Where it runs and what it costs

**Tier B, on gx10-2.** About 0.4 s for a text pass and 0.7 s with the frame,
against 3.2 s for the old appraiser on Tier A. At 1,300 passes a day that is
ten to fifteen minutes of one engine's day. Tier A, the engine his first word
waits on, is not touched: every recorded collision there cost his turn a second
or more.

**The frame rides visual events only** (camera event, new label, arrival,
activity change): one 640 px image, as the gist sends. The original's first
lesson is that it worked because it saw. Sound and inner events go as text.

**The small decision model is not used in the first version.** It can only
pick among two to six fixed options and writes no words. Its one natural job
here, "which of the robot's wants does this touch", is done inside the same
Tier B call for free, and Tier B at 0.4 s removes the need for a cheaper filter
in front. The brain also marks every question to it "not usable" today for a
reason nobody has read. It stays a later option if the pass rate ever needs a
filter.

**Two things on gx10-2 to settle in the build.** Tier B's unit has lost its
priority flag (it serves first come, first served, and the floor classifier on
his turn's path shares it), so the flag is restored. And the brain cannot abort
an in-flight Tier B call, so this consumer aborts itself.

## 6. What it is shown

Four parts, in an order that keeps the engine's cache warm (fixed first,
growing last):

1. **Who it is** (fixed, about 1,200 tokens): the original's identity and its
   hard-won rules, kept nearly word for word: "You notice ABSENCE before
   presence"; "warmth often shows up as RESTRAINT"; "name the thing, don't
   dissolve it into mood"; "an absence is news once"; strength and kind are
   separate judgements; never identify a person from the image; when eyes and
   instruments disagree, the disagreement is the fact.
2. **What it wants right now** (rewritten only when the day's stream resets):
   up to twelve numbered lines: open questions, active goals with their next
   step, interests, armed intentions, the topic being worked on. Each has an
   id the thought can point at.
3. **Its day so far** (append-only): each earlier pass as two short lines,
   what changed and what it thought. Told plainly: this is what you already
   noticed, not evidence about the room; do not note it again unless it has
   visibly changed. Reset when the room has been empty half an hour or the
   stream reaches about 8,000 tokens, leaving a carry-over of a few lines.
4. **What just changed** (fresh): the starting events in their own words; the
   room block and the gist line; who is here, how long, what they are doing,
   whether they are looking at it; what he said in the last half hour, by turn
   id; anything expected that has not happened; mood and the strongest need;
   and the frame when the event is visual.

The echo cut holds: its own earlier thoughts are fenced as its own, and the
robot's own captions are never offered as evidence.

## 7. What it says, and what each kind does

One flat line, five fields: `thought` (fourteen words at most, naming the
thing), `kind`, `strength` 0-10, `touches` (an id from part 2, or a person or
label from part 4, or empty), `feeling` (one of the eleven emotions, or empty).

| kind | meaning | what it writes | who reads it |
|---|---|---|---|
| `nothing` | seen, not worth a thought | one line in the stream | itself (habituation) |
| `feel` | a passing tone | a mood episode with the feeling, intensity from strength | mood, then posture (452 turns that on) and the voice's colour |
| `notice` | this is worth attention | attention on `touches` (below) | the gate, as a candidate |
| `connect` | this meets something said, asked, wanted or intended | a spike on the touched question, goal step or intention, plus one agenda item citing both rows | the gate; 449's pursuit; the intentions matcher |
| `wonder` | a question worth holding | a question (ephemeral, citing the event's row, through 443's duplicate check) | curiosity, and 449's routes |
| `mull` | worth real thought later | a new trigger on the inner life carrying the thought | the inner life, with its tools |

A `feeling` may ride any kind, so a `notice` can also tint mood.

**Attention, the missing seam.** Today nothing can add pressure to the gate
except the gate refusing something. The design adds one: attention per target
(a person, an object, a want). A `notice` adds its strength; it fades with a
five-minute half-life and tops out, as the original's pressure did. The gate
gets a fifth candidate source that offers the strongest attention as a want
whose cheapest form is a look at the thing (452's look-at-object) and whose
dearer forms are a sound and then words. So three small thoughts about the
same mug add up to a look; one strong thought can be worth a sentence.

**Asking the gate now.** The gate is consulted only at an opening. A thought
of strength 7 or more, or any `connect`, writes an opening of a new kind,
`noticed`, so the gate is asked at once. Weaker thoughts wait for the next
natural opening (his look, a pause, the quiet edge of 455). The subconscious
flags; the gate, with every damper it has (his recent turn, told to hush,
focus, rest, mood), decides whether anything happens and how small.

**What reaches his turn.** The most recent thought of strength 5 or more, if
under ten minutes old, is one line in the robot's context on his next turn
("Just noticed: ..."), beside the inner life's last thought (128). So in
conversation it can speak from what it just saw without any gate at all. This
is the "subconscious -> inner life -> live turn" path, restored.

**It never**: speaks, moves, calls a tool, writes a fact about a person,
or answers overheard speech (a pass started by overheard speech may only
`feel`, `wonder` or `mull`, and writes no opening).

## 8. What keeps it from becoming noise

- **The stream** (section 6) is the main defence; it is the only one the
  original measured as working.
- **A duplicate guard in code**: a thought that shares more than half its words
  with one from the last ten minutes, at strength 3 or less, is filed as
  `nothing` (443's overlap function).
- **Let-pass cooling**: when attention on a target was offered and he did not
  respond, the next thoughts about that target count for half, recovering over
  a day (the rule of 119, already in the agenda's cooling).
- **Fixtures**: a label inside the 30-day horizon is not "new"; the pass is
  started by the appearing, never by the sitting there (449's rule).
- **Affect is a gain**: mood and needs scale how much a thought's strength
  counts; they never start one.
- **No identity, no fire**: a stranger gets `feel` and `nothing` only.

## 9. What it leaves alone, and how it fails

- The moment gate, its rungs and costs, the agenda, the inner life's own
  triggers: unchanged. The old appraise, route, propose and deliver jobs stay
  retired; their call, schema check and brief builder are reused under a new
  name, the proposer is not.
- Every row it writes is tagged as its own and stays out of the lived record
  the nightly treats as fact (section 8 of personality.md).
- One knob. Off, or Tier B unreachable: no passes, and the robot behaves as it
  does today. Health carries the last pass, today's count by kind and the last
  error, so a month of silence cannot happen again unseen. The console shows
  the stream.

## 10. How it is built: two briefs, then tuning by reading

1. **The noticing** (first): the starting rows and the one-at-a-time flow, the
   prompt and its four parts, the stream, the speech pause, Tier B's priority
   flag, health and the console; kinds `nothing`, `feel`, `wonder`, `mull`, and
   the line in his turn. After this the robot visibly feels and wonders and
   the inner life has material.
2. **The attention** (second, after 452 and 449): the attention seam and the
   gate's fifth source, the `noticed` opening, `notice` and `connect`. After
   this it looks at things, and speaks up when what you do meets what you said.

The prompt is the whole feature, and the original needed a tournament to get
from 19% to 63% on its own test set. Rather than a bench first, the first
brief's DONE prints the first hour's thoughts (forty lines), and the prompt is
tuned from reading them, with him.

## 11. Choices that are his

1. **May a thought make the robot speak outside a conversation?** The design
   says yes, through the gate, when strength is 7 or more or the thought
   connects to something he said. The cautious alternative is looks and sounds
   only at first. Recommended: yes; it is what 148 to 150 ask for.
2. **Overheard speech**: think only, never act, as he ruled. The design keeps
   that. Loosening it (so "where's my mug", said to someone else, can connect
   to the mug later) is his to say.
3. **The frame on every visual event.** Recommended. The alternative is text
   only, which is cheaper and is how the last one went blind.
4. **The small decision model**: left out of the first version (section 5).

## Sources

- The original as built: `C:\Repos\RRRobot\workspace-engines\scripts\`
  `inner_voice.py`, `inner_voice_route.py`, `inner_voice_brief.py`,
  `watcher_episode.py`, the four `inner_voice_prompt*.txt`;
  `docs/build-notes/multimodal-cognition-watcher-spike-2026-07-11.md`
  (the Watcher's measured habituation) and
  `unconscious-thoughts-redesign-2026-06-29.md` (43k thoughts, 59%, "architectural,
  not promptual").
- The retired chain here: `brain/src/brain/mind_loop/loop.py:1081-1240`
  (tick_appraise), `:2133-2160` (superseded jobs), `brief.py:467-495`,
  `appraise.py`, `route_effects.py:297-349`; seams: `mind/agenda.py:2089`,
  `mind/curiosity.py:304/481/597`, `inner_life.py:369/897`,
  `social/scene.py:446`, `mind/intentions.py:331`, `social/moment.py:3437-3466`.
- Store read, gx10-2, gx10-1 clock 05:28:54Z: appraiser rows 3,306 (hold 1,992,
  note 1,119, act 129, feel 41), 09-06 to 10-10, p50 3,186 ms; decision service
  p50 94 ms, 3 calls in 7 days; per-day events 11-05 to 11-11.
- Engines: `deploy/` unit `tier-b-qwen36-a3b.service:115-133` (no priority
  flag), results 102:206-220 (gist 370 ms p50 with one image),
  `gateway.py:808-818` (abort registry is Tier A only),
  `docs/rules/turn-latency-invariants.md`.
- His words: `docs/RYAN-DECISIONS.md` 43, 67, 71, 83, 118, 119, 141, 148, 149,
  150, 173, 174.
