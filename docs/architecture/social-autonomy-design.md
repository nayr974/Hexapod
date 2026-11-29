# Social autonomy: an architecture for a robot that behaves like someone who lives here

**Status:** design, not built. **Revision 4**, 2026-09-30, carrying Ryan's
rulings on RYAN-DECISIONS 26 (section 8) onto revision 3, which followed five
adversarial reviews (`docs/results/128-adversarial-reviews.md`; the verbatim
reviews are `bench/128/cloud/review-{1..5}-*.md`). Section 10 lists what each
revision changed. The implementation plan is
`docs/architecture/social-autonomy-plan.md`.

**Asked by Ryan, 2026-09-30:** "design the parallel architecture that
addresses the findings you described. That said, do not just repeat the
RRRobot design without consideration if that design can be improved or
replaced with something better. The goal is dynamic social behaviour 'like a
real person' would exhibit." Then: "how do we address these in code and
architecture given the limited abilities of the robot". Then: "do a set of
adversarial reviews of that document ... address the results and then write
an implementation plan".

**Reads with:** `docs/architecture/autonomy-rrrobot-vs-hexapod.md` (what
exists, what RRRobot had, and why the robot does not act today).

**The one-paragraph version.** The robot has a head the brain steers through
one gaze slot, antennas and eye colours driven by eleven emotions, a slow mood
posture, a doze, nine synthesised sounds of which six have never played, and
a voice. It can see faces and who they are, whether a head is turned toward
it (noisily), arrivals, speech and who spoke, one sentence a minute about the
room, and a touch that already means "mute". It cannot see a smile, hear a
laugh, or measure distance. This design builds person-like behaviour out of
that: a gaze that is not a stare, answered bids before its own, small acts
most of the time, speech only when a bid was answered or a promise is due, a
visible openness, and a nightly loop that learns how welcome it is without
ever being trained silent by what it cannot see. It keeps RRRobot's damper
invariant, its exemption of bids from blame, its held queue and its
cooldowns, and it drops nothing of RRRobot's without saying so.

---

## 1. What "like a real person" asks for

Someone who lives with you:

1. **Is visibly alive when nothing is happening,** and is not staring at you
   while it waits. Most social behaviour is nonverbal and costs nearly
   nothing.
2. **Answers your small bids before making their own.** You look over, they
   look back. You say something to the room, they glance up. Far more of
   daily social life is answering than starting.
3. **Has their own business.** Reading, tidying, listening. It makes them
   less needy, and it is where what they later bring up comes from.
4. **Times what they say to openings, not to a clock.** When you come in,
   look up, finish something, or pause.
5. **Escalates gradually and reads the answer.** A glance, then a small
   sound, then a word, then a conversation; and they drop it if you do not
   look up.
6. **Shows whether they are open,** so you can tell without asking.
7. **Keeps a mental list** and brings it up when the moment fits; a promise
   due now is said now.
8. **Knows each person differently.**
9. **Has moods that show,** mostly in how they move.
10. **Learns the household's rhythm and their own welcome,** and keeps
    trying occasionally, or they would never learn the answer changed.

These are the requirements; section 7 checks each. Requirement 2 is met with
the bids this robot can SEE (a turn of the head, speech); a smile and a laugh
are not among them, and a touch is spoken for (section 3.0).

## 2. RRRobot: what is kept, what is changed, and what is not carried

The first drafts got RRRobot wrong in four rows; the loyalist review
(`bench/128/cloud/review-2-rrrobot.md`) corrected them against the code at
`3d074cd`. The table now says what RRRobot did.

| RRRobot mechanism | what it did (cited) | verdict |
|---|---|---|
| Emergence from many narrow, honest systems | the design philosophy | **keep** |
| Affect as a gain that cannot blow through a live damper: `drive_net = max(0, bid+pressure−dampers)`, gain applied to `drive_net`, positive gain clamped to 0 at night (`route:449-453, 518-533, 469-476`) | the one structural safety invariant | **keep, exactly** (section 3.6) |
| One mouth; read-only deliberation; the speculation firewall | | **keep** |
| The nightly loop (becoming, reflect, eras) | | **keep, and widen** so it writes motive gains (3.10) |
| The proactive tick: `*/5 8-22`, a present gap of 15 ± 4 min re-rolled per tick, rituals claimed first, needs pick the lane (`tick:63-65, 810, 985`) | opening-blind in its cadence, opening-aware in its lanes | **replace the cadence** with openings; **keep** the lane idea as motives |
| The S1 appraiser: deterministic needs, lane election, the intent binder, the opportunity and intention scanners and the rhythm comparator all run BEFORE the model; the model is skipped on an unchanged brief and never runs in an empty room (`drives.py:5-9`; `IV:2046, 2161-2258, 2496, 3646-3658, 3803-3806`) | the design's "deterministic motives fed by events" already existed | **keep the deterministic half.** What is replaced is `ACT_BID = 16 > θ = 14`, the model's own act judgement as a gate term (`route:44`), and the 5 s ceiling |
| The Glance: a camera frame on every appraisal, a 15 s floor on a static scene, the Watcher's episode for habituation (`IV:3060-3063, 3206-3231, 3801-3802`) | scene understanding at ≤ 15 s with memory | **not carried in the first phases,** and named as a loss: this design's scene is one gist a minute. Revisit in Phase F with an event-gated frame |
| Tiers hold/feel/note/act; a thin connection act became the wordless bid; feel nudged mood at ≤ 1/45 s (`route:24, 607-622`; `IV:4098-4106`) | the ladder existed; its lower rungs never rendered because `REACHYD_MOODPUSH=0` (`AGENTS.md:158`) | **keep;** L5 is the rendering RRRobot lacked, not a speech-first design replaced |
| Answering: an `affectionate 0.4` emote-back on a directed gesture regardless of gate tier (`IV:1911-1943`); arrival and stranger-dwell wakes; the engagement valve on 2 s of gaze; face-lock chirp, nod, ListeningVoice, DoA turn on the Pi | RRRobot answered everything but a bare look, which it treated as a window for its own initiations | **keep as a port;** the one addition is answering a bare look (3.4) |
| The reception dampers: told_silent with a 600 s half-life lifted by an address; a 7-day hush score; standing pulls halving per unmet fire; **bids exempt from rebuff attribution** ("a hush after a wordless perk is ambient", `IV:2635, 2647`; `route:49, 94-98, 323-330`) | every reception term decays; bids are never blamed | **keep all four** (3.6, 3.10) |
| The ~20 h reach-out budget: an anti-nag on the robot's OWN raises, spent only when gate-open and engaged, refunded if never voiced, never spent by rituals (`tick:80, 830-851, 936-950`) | not a welcome model | **replaced** by the per-person posteriors, with its refund rule kept as "not raised again the same day" |
| **No daily act cap**, removed 2026-06-13 on Ryan's word (`route:36-38`); the 40 is the tick's present-day backstop | a ruling | **kept as ruled:** no cap in this design; the question is put to him again in section 8 with his ruling as the default |
| The held queue at the focus boundary: cap 5, TTL 900 s, flushed oldest-first when the valve opens, gates re-checked, binds and due intentions exempt (`IV:57-62, 2970-3024`) | | **keep** (3.5) |
| Dedupes and cooldowns: `_is_dup_impulse`, `_scene_sig`, per-scanner refractories, the recency ramp, respool declines, row TTLs (`IV:178-249, 1551-1554`; `route:45`; `ivp:41-56`) | | **keep, as ports;** section 3.5's habituation names them |
| Activity-novelty: canonicalisation, a 2-gist confirm and a 3/3 vote, because the free-text scene signature flaps (`activity_novelty.py:5-10`; `IV:185-192`) | | **keep** for the gist's activity field (3.2) |
| The C1 activity picker: research/watch/write/listen with weights, recency damping and availability, "variety by PRESSURE, not a rotation scheduler"; solo work discharges restlessness; `pursuit_note`s; the artifact shelf (`tick:356-363, 443-500, 623-638`; `drives.py:129-169`) | | **keep the picker rule, the residue and the discharge;** the body signature is the addition (3.7) |
| The stance vector readiness/approach/warmth/talk as a mood-derived gain and a prompt line (`mood.py:500-580`) | a different thing under the same word | **kept as is;** this design's visible state is renamed OPENNESS (3.3) |
| CONVERSING damps only the connection lane; RESTING is continuous and a strong pull is how the inner voice wakes; a mute stamps told_silent ~30 min after unmute (`route:50-61`; `IV:2922-2934`) | three semantics the first drafts lost | **keep all three** (3.6) |

**Not carried, with the reason each** (from review 2, finding 12):

| RRRobot piece | why not carried now | status |
|---|---|---|
| correspond (a written, zero-interruption channel) | fits requirement 7 better than speech; needs a console surface | **loss; revisit** after Phase E |
| the 20-min intent binder ("I'm thirsty" bound to a mug appearing, `route:129-153, 252-269`) | needs the object stream and a careful privacy read | **loss; revisit** with the agenda |
| taste-verdicts, concept tastes, `taste_gain` | learning taste from what the robot said; no daytime consumer here yet | later |
| the IV self-effects GOAL/NOTE/REFLECT/REMEMBER (`ivp:60-62, 113-127`) | L4 job 1 gains a self-effect channel in Phase E | Phase E |
| the feel tier as continuous appraisal | mood moves on events and on the gist's affect read; the 1/45 s nudge is not needed with no 5 s tick | dropped, stated |
| things; soma beats; the Watcher's pull intensity; the look errand; the frustration outlet; rhythm-deviation and predict-surprise minting | each is a candidate source; the candidate interface takes them one at a time | later, as candidate writers |

## 3. The architecture

```
 L6  LEARNING (nightly)       people, rhythm, receptivity, motive gains -> parameters, agenda
 L5  EXPRESSION               one action vocabulary -> body; delivered-or-not is recorded
 L4  DELIBERATION (LLM)       what to say / what a scene means; capped, ambient priority
 L3  MOMENT (the timing)      answer bids; drive x welcome vs cost; openness; the gaze policy
 L2  MOTIVES & AGENDA         drives, curiosity, agenda, obligations, activities -> candidates
 L1  SOCIAL SCENE             one live model: who is here, what they do, attention, openings
 L0  REFLEX                   breathing, the relay's gaze, idle, orient, mood posture
```

**Where the language model is used.** Perception's gist and SEV describes
already call Tier A and feed L1. On the autonomy's own behalf only L4 calls a
model, on events, under per-job hourly caps, at ambient wire priority and
registered as abortable for Ryan's turns (3.8). From 2026-10-13 a second
model, the DECISION ENGINE (3.11), answers the layers' closed questions with a
probability per option; it generates nothing and enters in shadow first.

### 3.0 The repertoire this is built on (read from the code, 2026-09-30, corrected by review 4)

**Outputs.** Body protocol v2 (`docs/contracts/body-protocol-v2.md` 4.10-4.12;
`brain/src/brain/body/v2.py` builds fifteen outbound types). The social layers
use:

| frame | fields | what moves | used by the brain today |
|---|---|---|---|
| `gaze` target | `yaw_deg, pitch_deg, ttl_ms` (`v2.py:505`) | head yaw and pitch; body yaw follows (`motion/sdk.py:254`, `bodyfollow.py`) | the perception relay, ~5.5 Hz fresh (`gaze_relay.py`) |
| `gaze` hold | `hold{yaw,pitch}, ttl_ms` (`v2.py:548`) | pins the head, suppresses the local tracker; **released by the next relay target** (`body/frames.py:873-875`, contract rule 2) | perception, for recordings |
| `look_at` | `kind ∈ {person, object, place, raw}, hold_ms` (`v2.py:577`) | `person`: a provisional gaze target superseded by the next relay frame (`body/motion/gaze.py:393-397, 608-612`); other kinds: an open-loop `DirectedTurnVoice` that silences gaze for turn+hold, no cancel (`manager.py:445-458`) | the `[LOOK:]` tag only; the person branch is off by Ryan's word (RYAN-DECISIONS 16, `look.py:49-63`) |
| `emotion` | `tag, intensity` (`v2.py:640`); eleven tags (`emotion_specs.py:92-434`) | head and antenna pose, eye colour on each bump (`manager.py:407-417`, `eyes.py:198-210`); head pulls fade in 3 s, half-lives 4 s; additive, never cleared; **not suppressed in rest** (`voices.py:588-592`) | the `[EMOTION:]` tag only |
| `mood` | `dominant, intensity, valence, arousal` (`v2.py:407`) | the sustained ambient posture (`manager.py:468-473`) | on socket connect only; converge state, so a push must also write the row |
| `rest` | `depth, resting` (`v2.py:468`) | the doze (`motion/config.py:95-111`) | yes |
| `sfx` | `bank` of **eleven** (`v2.py:245-262`, nine until body 0.8.6): `face_lock` is a 45 ms tick "I have you", `greeting` the boot sound, the family "reads as a UI sound rather than the robot trying to talk"; gated on the `beeps` knob; serial with speech in one FIFO (`audio.py`'s `_on_sfx`) | the speaker | ack, tool, ambient from the brain; **`mute_on` and `mute_off` are played by the BODY ITSELF** on a mute transition and are never sent as frames (body 0.8.6, 2026-10-01); six never played at all |
| speech | the run engine's `proactive` door, priority 20 (`turn/states.py:78`), no submitter; the presence/rest/floor gates run for `voice` only (`gates.py:1316-1320`); no mute gate; BUSY behind any active run (`engine.py:1118-1122`); the turn text is persisted as a `role=user` row (`engine.py:4542-4553`) | the voice | yes, on turns |

**Two robot paths:** `hub.broadcast` arms the overflow abort of the active
run; `hub.broadcast_robot` is lossy and never aborts (`hub.py:137-183`).
Everything social uses the second.

**It cannot:** command antennas, roll or height directly; approach; express
with more than a head and one RGB LED per eye. The shell has no local face
tracker (`app.py:727`), so the head is the brain's over the link.

**Body reflexes:** breathing ON; idle glances OFF (`idle.py:130`); the motion
reaction DEAD (no `get_motion_reaction` exists; `voices.py:1440-1442`
swallows); no sound-direction turn: the `sensors` frame is parsed by
`v2.parse` but never dispatched to it (`server.py:99-104, 650`), so the DoA
is on the wire and dropped; `nod_acknowledge` and `set_listening` have no
callers (`manager.py:464, 484`); touch OFF until an env line
(`shell/config.py:379`), and a knock is half of the mute gesture
(`brain/body/mute.py:1-13`, RYAN-DECISIONS 20).

**Inputs.**

| signal | where | rate and quality |
|---|---|---|
| faces, identity, bearing | `room.py:840-893`; `persons.py`; `persons_store.py:20-33` (`last_seen`, a 3600 s absence reset) | 8 Hz; `room_now` rewritten on any change (`room.py:935`) or every 5 s (`:161`) |
| a head turned to the robot | `roster[].attentive` (`room.py:864`): head yaw ≤ 0.35 ratio for a 1.5 s median, hysteresis to 0.47 (`track.py:141-162`); flips several times a minute on a static person (`docs/rules/perception.md:71`); `track.py:1141-1152` computes `attentive_flip` per transition with no ledger writer | HEAD POSE, not eyes; the floor gate's `gaze` map is `{}` by decision (`room.py:805-826`) and the contract defines it as the pose worker's ±10° (`store.md:742`) |
| arrival | the `wake` ledger row (`arrival:<name>` after 300 s, `unknown:<pid>:dwell` after 20 s), the ONLY presence trigger by construction (`presence.py:28-52`); `person.enter`/`reappear`/`leave` are records (emitters `people.py:821-874`; leave 30 + 12 s late, `persistence.py:179`, `people.py:142`) | seconds |
| speech start and end, who spoke | the gateway's VAD and diarization (`vad.py:347-364`, `diarization.py:246-338`) | sub-second; speaker ids unreliable across utterances |
| addressed or not | the gate row (`ledger source='gateway' kind='gate'`, `trace` carrying `floor:shadow:...` or `floor:classifier:ambient`); all three gates default to `shadow` and admit everything (`gates.py:49-55`) | per turn |
| activity | `room_now.gist.text`, one sentence every 60 s under a 60-token ceiling with no env override (`gist.py:173, 207-213`); `room_now.doing.text` per SEV event | prose; the description is deliberately NOT on the ledger row (`gist.py:1200-1231`) |
| objects | `room_now.objects` (`room.py:735-766`) | 1 fps |
| **not available** | expression; laughter or sighs; distance (`pixel_scale.py:132` exists, used for thresholds only); an acoustic room-quiet reader; SEV's motion metric on `room_now`; a conversation-end marker (only per-utterance `turn_end` and two silence proxies, `residents.py:655-668`) | |

**The brain's read of `room_now`:** by `store.get` on demand, or a
`Store.register_view_hook` that runs synchronously inside the store's socket
handler (`store.py:388-417`), i.e. inside perception's 25.4 ms write. A hook
may enqueue; it may not compute.

### 3.1 L0: reflex, and the gaze policy

**Its job** is requirement 1, including its second clause: alive, and not a
stare.

**The relay is the one writer of the gaze slot.** No layer sends `gaze
hold` or `look_at` for social purposes; both are released or superseded by
the relay within a frame (systems 1, 2). Instead `GazeRelay` gains a
**policy** L3 sets, and the relay chooses what target to push:

| policy | what the relay pushes | used for |
|---|---|---|
| `follow(person)` | that person's face, as today | engaged; answering a look |
| `glance(person, dwell_s)` | that face for `dwell_s`, then back to the previous policy | the acknowledge rung |
| `explore(period_s)` | idle targets from `ExploreBuckets` (`idle.py`, off today) at the idle slew (35°/s, `idle.py:156`), with a check-in glance at any present person every `checkin_s` | available (the default when nobody is engaging), absorbed |
| `away(person)` | targets that exclude that person's bearing | withdrawn |
| `orient(bearing)` | one target at a DoA bearing, when the relay's `last_push_at` is older than the target TTL | the orient reflex |

**Focus decides between them** (RYAN-DECISIONS 26.6: "Focus on a person
should decay based on interaction"). L3 keeps a focus level `F(p)` in [0, 1]
per present person. Interaction raises it: an addressed utterance or a reply
of the robot's sets it to 1, an answered bid adds 0.3. Silence decays it with a
20 s half-life, counted from the later of the last `turn_end` and the end of
the robot's own speech. The policy follows `F`:

| focus | policy | glances away |
|---|---|---|
| `F ≥ 0.6` (an active conversation) | `follow(person)` | occasional only: one 0.6-1.5 s look aside every 15-40 s while he speaks, somewhat more often while the robot speaks (a speaker looks away to think; a listener looks at the speaker) |
| `0.25 ≤ F < 0.6` (the conversation trailing off) | `follow`, with a look aside every 6-12 s that grows longer each time | |
| `F < 0.25` (silence) | `explore`, a new goal every **16-40 s** (doubled from 8-20 by RYAN-DECISIONS 43), with check-ins at a rate that falls with `F`: 30-90 s just after a conversation, 60-120 s once it has fully decayed | the head is in the room; it does not hold his gaze |

**AMENDED 2026-10-05 BY RYAN (RYAN-DECISIONS 43, task 142 Part 1): the half-life is
DERIVED so that a level raised to 1.0 is still in `follow` about 300 s later.** It was 20 s,
at which `follow` ended at 14.7 s -- "the head stops following about fifteen seconds after a
turn", which is what he objected to. `FOCUS_HALF_LIFE_S = 300 / log2(1 / FOCUS_FOLLOW_F)` =
407.07 s, so a conversation that stops leaves `follow` at **300 s** (five minutes) and
reaches the room policy at **814 s** (about 13.6 minutes). The old 40 s was "close to the
scene's `ended` field (25 s after the last `turn_end`, 3.2)" and the new 814 s is nowhere
near it -- deliberately: `ended` is about the conversation and `F` is about where the head
looks, and his ask is that the head keep looking after the conversation has ended. A look from him in silence is answered
with a `glance`, which does not raise `F`; only an exchange does. (AMENDED
2026-10-06 by RYAN-DECISIONS 43, his words of 2026-10-05: "noticing attention
from a person (looking at the robot)" is an attention input. A look still gets
the glance, and from task 142 Part 2 it ALSO raises `F` by about 0.2, so three
looks reach the follow band and one alone leaves it silent; a turn still SETS
1.0 where a look ADDS, so no amount of looking is as strong as one exchange.
The robot's own thought about a present person adds about 0.1. Sound from a
person's bearing is RETIRED as an input: the array's `doa_deg` is an unsigned
half-plane magnitude, 0 negatives in 101,387 rows, so it cannot tell a person
at +30 from a sound at -30; results 142 section 11.2.) So the
baseline is a room-watching robot that looks up at you, not a robot locked on
your face. "Look back" becomes a visible act again: a turn from
elsewhere to the person. This is brain-side code in the relay, no Pi change.

**Also at L0:**
- the `mood` frame pushed on change, rate-limited, and the row written so a
  reconnect converges to the same posture (systems 15);
- the orient reflex: a dispatch arm for the `sensors` frame and a telemetry
  row (code 5), a confidence floor, two consecutive 1 Hz samples ≥ 60° off
  the current yaw, and the `orient` policy for one glance (HRI 11);
- audience behaviour with two people talking: `follow` switches to the new
  speaker only after 2 s of speech from the new bearing (HRI 14);
- at the next Pi deploy: idle glances ON, the motion reaction given a worker
  or removed, a non-lexical vocalisation bank (3.6).

### 3.2 L1: the social scene

**Its job** is one live answer to "what is going on socially", replacing the
half-empty brief. It lives in the brain (`brain/social/scene.py`), because it
needs the gateway's speech state and body telemetry as well as `room_now`,
and because perception cannot write brain state over the socket (ACL,
`presence.py:134-140`).

**Feed:** a store view hook on `state.room_now` that ENQUEUES the new row to
the scene task (never computes in the hook), plus the gateway's speech events
and the gate rows. Latency from a perception change: one 8 Hz tick, the 25 ms
write, the queue.

**Contents** (`social.scene`, a state row on change):
- **People:** identity (named, anonymous pid, stranger), since when, bearing,
  `attentive` (level), the current attentive EPISODE's start, and the absence
  before this appearance (from `persons_store` `last_seen`).
- **Activity and availability:** the gist's `activity` (a CLOSED ENUM chosen
  in perception: idle, desk, eating, talking, moving, resting, unknown) and
  `interruptible` (0-1), as sibling keys of `text`, never inside it, confirmed
  across two gists before a change is believed (RRRobot's activity-novelty
  rule). Availability is a state; a 60 s cadence is fine for it.
- **Conversation:** idle; someone speaking; talking to the robot (the gate row
  admitted it as addressed); talking to the room (the gate row's trace says
  ambient); and **ended**, defined as a conjunction with numbers: no
  non-terminal run on `reachy`, `state.voice.speaking` false, no speech
  onset busy, and 25 s since the last `turn_end` (the audio tail after FINAL
  is p50 9.3 s, p95 30.4 s, `gist.py:231-239`). Written as a field with its
  own test sequence (systems 4).
- **Openings** (`social.opening` ledger events), each with a kind, strength,
  detector and window:

  | opening | built from | window | quality |
  |---|---|---|---|
  | a look at the robot | `person.attentive_flip` to true after ≥ 10 s not attentive (a new ledger event from the transition `track.py` already computes; perception change 1) | the attentive EPISODE | noisy head pose; free rungs absorb the noise |
  | an arrival or return | the `wake` row plus absence duration | ~20 s | good; perception's re-greet rules already habituate it |
  | a pause after speech | the gateway's `turn_end` | ~5 s | good |
  | someone speaks to the room | a gate row whose trace reads ambient | ~5 s | good; habituated in answering (3.4) |
  | a finished activity | a confirmed change of the gist's `activity` enum | ~60 s | weak |
  | a departure | `person.leave`, 42 s late | none | a look at most, never a spoken goodbye |
  | "the room went quiet" | **needs a reader** SEV's motion metric is not on `room_now`; listed in 5.1 as a later change | | not in the first phases |

  Not openings on this robot: a laugh, a sigh, a smile (undetectable) and a
  touch (it is the mute gesture; rules 2).

### 3.3 Openness: the robot's visible state

(Renamed from "stance": RRRobot's `Stance:` is a mood-derived gain and prompt
line, `mood.py:500-580`, and stays as it is.)

**Its job** is requirement 6. Openness is one variable held by L3, persisted
in `state.social.moment` (3.6), written as `social.openness` on change, and
rendered as a MOTION PATTERN through the gaze policy and `mood`, never as a
pose that decays in seconds (HRI 4):

| openness | rendering | effect on L3 |
|---|---|---|
| **available** | the focus policy (3.1): `explore` with check-ins while `F` is low; `mood` mid arousal | bids at their normal rung |
| **engaged** | the focus policy at high `F`: `follow(person)` with occasional glances away; the listening voice when the Pi drives it | answering outranks everything; connection initiations pause; curiosity's rungs 0-2 continue (RRRobot's lane scoping) |
| **absorbed** | `explore` among 2-3 nearby targets every 3-8 s, a check-in every 60-120 s; `mood` low arousal; NO emotion re-bumps and NO ambient loop | connection's value lowered; a look is still answered one rung lower |
| **withdrawn** | `away(person)`; `mood` low arousal, neutral valence; **no display change beyond returning to an activity** (a turn-away reads as sulking, HRI 5) | no initiations toward that person until the cooldown ends; answering continues |
| **resting** | `rest` depth, continuous (RRRobot's), and L3 suppresses its own emotion frames while `resting` because the body does not (systems 11) | a name, a touch that is not a mute pair, or an obligation whose value clears the rest damper reaches it |

### 3.4 Answering: the person's bids come first

**Its job** is requirement 2. RRRobot answered gestures, arrivals, strangers,
touch and sound; what it did not do was answer a bare look (review 2,
finding 3). The table holds what this robot can see:

| the person's bid | detected by | the answer |
|---|---|---|
| turns to look at the robot | the start of an attentive episode | if the policy is not already `follow`, a `glance` (rung 0); antennas at rung 1 if the episode lasts ≥ 2 s |
| says something to the room | a gate row reading ambient | a `glance` on the first such utterance after ≥ 5 min of quiet; the next two in 5 min are ignored (habituation in answering, HRI 11) |
| addresses the robot | the turn system | as today |
| a touch | | **not a bid** (RYAN-DECISIONS 20) |

Answering outranks initiating, happens in every openness but resting, and its
outcome rows go to the ANSWERED posterior, never pooled with initiations
(HRI 8).

### 3.5 L2: motives, and the agenda

**Its job** is WANTS, each a candidate with a value. `mind/drives.py`
supplies integrating LEVELS (`social_level` from presence samples and the
last exchange, `tick()` returns `{drive: level}`, `drives.py:100-166`); the
candidate wrapper is new.

| motive | candidate | from |
|---|---|---|
| connection | engage a present person; value = the social level, scaled by familiarity | `drives.py` |
| curiosity | look at or ask about a new object or a changed activity | `curiosity.py`; `object.enter`; the gist enum |
| agenda | an item to raise | below |
| care | a long absence or a missed routine (no distress detector exists) | `rhythm.py` |
| own activity | continue, start or finish an occupation | 3.7 |
| rest | doze, a continuous damper on the rest | `rest_watch.py` |

**Each candidate states** target, value (in cost units, section 7's scale),
the lowest rung that serves it, a shelf life, and an optional **obligation**
(a must-by) that enters at its own rung (a reminder is rung 4) with value
enough to clear any availability short of a hard gate.

**Pressure integrates.** A candidate's value carries RRRobot's per-drive
pressure with a 5-minute half-life (`route:290-304`), so wants below
threshold accumulate rather than vanish (review 2, finding 5).

**The held queue** (RRRobot's, `IV:57-62`): a candidate that loses only to
availability is held (cap 5, TTL 900 s) and re-tried at the next opening with
every gate re-checked; obligations are exempt.

**Affect is a gain on drive,** applied after the dampers (3.6), and the
motive GAINS are character, written nightly (3.10).

**The agenda** persists in the store: subject, target, origin, best moment,
shelf life, optional must-by. Writers: the nightly faculties, intentions and
reminders, own activities, L4. **Habituation is RRRobot's, ported:** a
first-sight ritual once per day per person (the ritual daily cooldown); a
"you're back" item needs an absence above the persons store's 3600 s reset;
an item raised and not taken up is not raised again the same day (the
respool decline rule, `ivp:56`). Intentions, binds, rituals and predict
offers become agenda items; L3 is the one thing that spends them.

### 3.6 L3: the moment

**Its job** is requirements 4, 5 and 10. It lives in `brain/social/moment.py`,
runs on openings and on a 1 s tick for the boredom clock and the held queue,
holds openness and the gaze policy, answers bids first, then considers its
own candidates. **It replaces the mind loop's APPRAISE and ROUTE jobs by
name**; the PRESENCE and RESIDENTS jobs stay on `TICK_S` (code 1). Of
`route.py`, the pressure formula, the dampers and the hard gates move here;
`match_intent`, `fire_intent`, `record_bind`, `TOLD_SILENT_RE` and
`DURABLE_STATE` stay where `intentions.py` imports them (code 2).

**The decision,** RRRobot's damper invariant kept and the welcome term added:

```
drive    = max(0, value(c) + pressure(c) − dampers(p, r))     dampers: quiet hours, told_silent,
                                                               rest depth, recency, conversing
                                                               (connection only), post-unmute
gain     = affect_gain, clamped to ≤ 0 while rest depth > 0 (low energy)
welcome  = P(p receives rung r well | p, r, context)          learned (3.10); ONE draw per
                                                               (person, rung) per episode
benefit  = drive × (1 + gain) × welcome
intrude  = cost(r) × availability_penalty(p) × (1 − welcome)
act      if benefit > intrude, at the strongest live opening involving p,
         or from the held queue at the next opening
explore  with probability ε per (person, day) a rung ≤ 3 candidate bypasses
         `welcome` once, so a person the robot has stopped bidding to is tried
```

A damper that dominates zeroes the drive and no gain recovers it (RRRobot's
`route:449-453`). One draw per episode, never per tick, so the bid rate is
the posterior's and not the tick's (HRI 2). Every term has a scale in section
7.

**The ladder,** ordered by MOTION MAGNITUDE on this body (HRI 7), each rung a
composition sent by L5 with what renders today and what needs the Pi:

| rung | what it is | rendering today (no Pi change) | after the next Pi deploy | cost |
|---|---|---|---|---|
| 0 glance | turn to the person and back | gaze policy `glance(person, 1.5 s)` | | 0 |
| 1 perk | antennas up, hold the glance | `glance(person, 3 s)` + `emotion curious 0.2` (eyes will change; accepted with RYAN-DECISIONS 26.6) | an antenna-only pull | 1 |
| 2 vocal bid | a short non-lexical sound with a rising contour, at the end of the turn toward the person | `glance` + `emotion curious 0.4` + `sfx face_lock` (a UI tick, labelled as the stand-in) | a bank of 3-5 vocalisations ("hm?", "oh", an in-breath), never `greeting` | 3 |
| 3 display | an emotion at ≤ 0.4 chosen by mood valence (affectionate, curious, happy at low intensity; never `surprised`) | `emotion <tag> ≤ 0.4`; not while speaking; not stacked on a reply's own tags | | 5 |
| 4 remark | one short sentence, no question | the `proactive` door, through the submitter below; content from the agenda or own activity, **never from the gist's description of the person** (HRI 7) | | 12 |
| 5 open | a question or a topic | the same door | | 20 |

**Escalation** climbs one rung per attentive EPISODE on a positive response,
never per edge (HRI 1). **Responses on LEVEL:**
- **positive:** `attentive` held for ≥ 2 s of the window after the act;
  speech the gate row admits as addressed; the bearing moving toward centre;
- **none:** nothing inside the window. **Not evidence** for the posterior
  (HRI 8); the candidate cools down;
- **negative:** a `TOLD_SILENT_RE` match (the existing constant,
  `route.py:171-173`, now person-scoped; the phrase list is his to extend;
  AS BUILT on 2026-10-13 this clause is NOT wired: the match stamps a global
  `told_silent_at` damper and `bid.verdict_for` reads the attentive level
  alone, gx10-2's reading at 158 steps 5-8; a design statement with nothing
  behind it until a person-scoped wiring is a brief's item); a
  barge-in on autonomous speech; `attentive` low for ≥ 10 s after a rung ≥ 3
  act. **Rungs ≤ 2 are exempt from negative attribution** (RRRobot's
  doctrine). A negative sets withdrawn toward that person for the told_silent
  half-life (600 s, `route.py:80`), lifted early by an address.

**Mute is a state, not a response** (rules 3): while `state.mute` is true,
rungs 4-5 and every speech-derived opening and class are off and no outcome is
scored; after an unmute a 30-minute quiet damper applies (RRRobot's).

**The proactive submitter** (systems 3) reads `state.mute`, the rest depth,
the speech hold and the active run before submitting; a BUSY or a preemption
is recorded as `delivered: false`, never as "none"; the turn's user-row text
is a fixed marker the history renderer labels as the robot's own prompt,
never rendered as Ryan's; the call rides `AMBIENT_PRIORITY` and registers as
abortable.

**Handoff:** when speech is answered with speech, openness goes to engaged,
connection initiations pause, rungs 0-2 for curiosity continue, and L3
resumes when the scene's `ended` field flips.

**Night is energy, not a gate** (RYAN-DECISIONS 26.2: "I'd rather this be a
system that gives the robot less energy / makes it fall asleep faster at
night"). RRRobot's deep-night window (`route.py:94`, 02-06) is NOT carried as
a gate. Night acts through the rest scalar (`RestScalar`, `turn/gates.py:567-
761`), in two changes behind `BRAIN_REST_CIRCADIAN` (default off):
- **Drowsiness comes faster the deeper the night.** Today `tau_s()` halves tau
  in one step inside quiet hours (23-08, `gates.py:194-195`, `:661-666`). It
  becomes a smooth curve on local hour: 1x through the day, ramping from
  21:00 to 2x at 23:00, to 4x from 01:00 to 05:00, and back to 1x by 08:00.
  At 4x a 60-minute tau is 15 minutes, so a quiet room takes the robot from
  awake to drowsy (W 0.35) in about 16 minutes at 3 a.m. against 63 at noon.
- **A wake at night lifts it less.** `wake()` sets W to 1.0 today
  (`gates.py:681-690`). It sets W to a circadian ceiling instead: 1.0 by day,
  falling to 0.6 at 03:00. The ceiling stays above the drowsy threshold, so
  a woken robot is awake and answers normally, but after about 8 minutes of quiet at 3 a.m. it is
  drowsy again (from 0.6 at tau 15 min), against 63 at noon.
Low energy reaches L3 through the rest damper (22 × depth, section 7) and the
gain clamp above. So a late-night initiative has to clear a damper that grows
with the night instead of hitting a wall, and a robot that is dozing does not
start anything short of an obligation. Answering is unchanged: the turn path's
wake and the "resting answers only its name" rule (`gates.py:347`) stay as
they are.

**Hard gates:** a private moment (two or more known present, not addressed: rung 0
only, through the relay); `live_call` only once it has a producer (it has
none, `docs/rules/mind-inner-voice.md:519`). The `beeps` knob gates every
`sfx`.

**Backstops, not drivers, and no daily cap** (RRRobot 13): a per-rung
refractory (rung 2: 60 s per person; rung 4: 600 s), derived by query over
`social.act`, never a counter. If a refractory ever decides, the costs are
wrong.

**Persistence** (systems 8): openness, the current episode, the held queue,
the boredom clock and the per-person cooldowns live in one
`state.social.moment` row written on change and loaded at boot.

**Boredom** drives an OWN ACTIVITY change, visible through the gaze policy; a
bid to a person needs an agenda item behind it, or the robot has nothing to
say and does not pretend to (HRI 10).

### 3.7 Own activities

**Its job** is requirement 3. RRRobot's C1 picker is kept (`tick:443-459`:
weight × recency damping × availability, "variety by pressure, not a rotation
scheduler"), with its residue (`pursuit_note`s become agenda items) and its
discharge (an activity lowers restlessness, `drives.py:129-169`). The addition
is the body signature: each activity is an `absorbed` gaze pattern with its
own targets and tempo (watching: the room; reading: a fixed spot with slow
saccades; listening: slow arousal; dozing: rest). After a conversation ends
the robot returns to an activity rather than staring.

All four activities are allowed (RYAN-DECISIONS 26.4): watching, reading
(silent research on its curiosities), dozing, and music. Music keeps RRRobot's
rule: the office zone, volume 8, 17:00 to 22:00 local, only with someone
present, never while a conversation is live, and stopped by any "be quiet"
match. It needs a Roon play transport: this port has the status reader only
(`integrations/roon.py`, `NOT_BUILT`), so music lands last.

### 3.8 L4: deliberation

Three jobs, each with an hourly call cap (systems 10), at ambient wire
priority, abortable, and preceded by a `/metrics` snapshot when landed:
1. **words for a chosen rung 4 or 5** (cap: the rung-4 refractory's rate; it
   may decline with `STAY_SILENT` or answer with a lower rung);
2. **scene interpretation** on a confirmed activity change or a new object
   (cap 6/h; it may carry a frame, RRRobot's Glance, in Phase F);
3. **stream of thought when idle and alone** (loom and reverie, as today).

### 3.9 L5: expression

`brain/body/bid.py` composes each rung from the gaze policy, `emotion`,
`sfx` and the proactive submitter, and sends every lossy frame through
`broadcast_robot` (systems 11). Each act is a `social.act` row (rung, target
key, candidate kind, openness, opening, **`delivered`** from the queued count)
and its response a `social.outcome` row (class, latency). Outcomes are scored
only on delivered acts. No emotion frame while `speaking`; none while
`resting`. The `social` ledger source is new (`schema.sql:143-148`) and is
kept OUT of recall's `LEDGER_SOURCES`; its rows carry kinds and times, never
words.

### 3.10 L6: learning

Nightly, one more faculty:
- **Two receptivity posteriors per person,** answered and initiated, never
  pooled (HRI 8), Beta with a nightly DISCOUNT (a window, not counts;
  RRRobot 2), hierarchical: a shared prior, per-person after a few dozen
  rows, per-context only where the rows support it. Positive and negative
  update; "none" does not. Stored under `mind.people.<key>.*` so the wipe
  takes them (RYAN-DECISIONS 23/25); strangers may reach every rung
  (RYAN-DECISIONS 26.3) from the shared prior, with a told_silent or a
  withdrawal held for the visit only, and no per-pid cell is kept for an
  unknown face.
- **Motive gains** as becoming's numeric output, moved only on lived,
  answered moments.
- **Rhythm; agenda housekeeping;** becoming, reflect and eras unchanged in
  kind.

### 3.11 The decision engine: a probability head for the closed questions (added 2026-10-13)

**Asked by Ryan, 2026-10-13, verbatim:** "that decision engine result sounds
genuinely useful" ... "yes let's add the decision engine to the overall
architecture and identify where it's usage belongs. Besides what you pointed
out, where else in the social autonomy design should it fit given the goal of
complex autonomous social behavior?"

**What it is.** `vllm-sr/d3-flash` (8.39B on Qwen3.5-9B; the GGUF served by
`llama-server` on gx10-2, results 157). It takes a state as text and a fixed
list of questions, each with a closed set of options, and returns a
PROBABILITY per option in one non-causal pass. It generates nothing and has
no parser. Measured on gx10-2 (results 157, gx10-2's figures): twenty
identical requests gave twenty bit-identical vectors; about 109 ms at the
robot's real question length; 12.5 GiB resident; 3.16 s to load. Text only
until the published mmproj (0.6 GB) is benched; a vision arm is a later
measurement, not a dependency.

**Why it belongs in this design.** Every layer above L0 contains closed
decisions, and today each of them is made in one of two ways that the record
shows failing: a GENERATIVE model asked for JSON and parsed (the gist's
`interruptible` agreed with itself 3 of 19 times on identical frames, results
132; 138's interpretation kind passed its self-agreement rule only by both
sides answering `unclear`), or a HEURISTIC that cannot see meaning (a regex for
"be quiet", a 25 s timer for "the conversation ended", a gate row whose three
gates default to `shadow` and admit everything, 3.0's inputs table). A
deterministic, calibrated probability over a fixed vocabulary is the structure
the rules in this file keep asking for: it survives the reproducibility rule
by construction, it carries its own confidence, and it costs a tenth of a
second instead of a 3 s generation. It is the robot's SNAP JUDGEMENT; L4 stays
the robot's words.

**Where it sits.** On the speech box, bound to the switch address like the
other speech services (`192.168.88.3:8020`, keyed like Tier B: 401 without
the key), called by the brain over the link with a hard budget (250 ms) and a
FAIL-OPEN to today's path that WRITES A ROW (`social.decision` with
`fallback: true`), by the rule that a fail-open path leaves a count. His words
reach it live the way they already reach STT and Tier B; nothing of his is
stored on gx10-2, and the decision row carries the question kind, the option
vocabulary, the probabilities and the chosen option, never the state text.

**The principle for where it fits and where it does not.** It fits a
decision that is (a) closed, with 2 to 6 options, (b) made from text the
brain already has (a transcript, the gist's sentence, the scene row), (c) made
often enough or badly enough today that a tenth of a second buys something,
and (d) whose wrong answer is recoverable. It does NOT fit a continuous
quantity (focus, drive, pressure, cost: those stay arithmetic), an open
vocabulary (what to say: L4), anything needing the image (until the vision
arm is measured), or a decision whose error is an outage (the engine's own
priority system stays code).

**The decision points, by layer.** Each row names the question, its options,
what decides it today, and what the engine's answer replaces. The first two
are the ones Ryan was pointed at; the rest fall out of reading the layers for
closed questions.

| # | layer | question (state -> options) | today | what changes | first |
|---|---|---|---|---|---|
| D1 | L1 scene, 3.2 | **addressed:** was that utterance to the robot, to the room, to another person, or self-talk? state: the final transcript, who is present, the conversation state | the gate row admits everything (`shadow`); DoA retired as an input (142 section 11.2); RYAN-DECISIONS 45 open | the `talking to the robot` / `talking to the room` conversation states and the "speaks to the room" opening get a real discriminator; the overheard-speech behaviour (held until the stack exists) becomes buildable | yes |
| D2 | L3/L6, 3.6 responses | **response class:** after an act or a reply, was the person's next utterance engaged, a brush-off, or unrelated? state: the act kind and the utterance | `attentive` level alone (`bid.verdict_for`); CORRECTED 2026-10-13: `TOLD_SILENT_RE` has never classified a response, it stamps one GLOBAL `told_silent_at` with no person and no act, read by the gate as a damper; 158 computes it as a sibling flag on the D2 row, deciding nothing, so the two are comparable for the first time | the posterior (3.10) learns from meaning instead of a regex; "be quiet" said kindly and "sure, go on" said flatly stop being the same class | yes |
| D3 | L4 pre-gate, 3.8 | **worth it now:** given the agenda item and the scene, raise it now, hold it, or drop it? | the LLM may answer `STAY_SILENT` after a full generation (its "two outs", l4.py:438-467) | a 109 ms pre-gate before a 3 s call; the hold reasons become a vocabulary the held queue can act on; the hourly L4 cap is spent on items the engine says are live | yes, shadow |
| D4 | L1 scene, 3.2 | **conversation closed:** did that exchange end, is it continuing, or was it handed to someone else? state: the last two or three turns | a conjunction with a 25 s timer (`conversation_ended`, scene.py:173) | `ended` flips on a closing exchange ("ok, thanks") in a second instead of 25, and does NOT flip on a pause mid-thought; the handoff (3.6) and the focus decay read it | second |
| D5 | L1 scene, 3.2 | **activity and interruptible:** from the gist's sentence, which enum and how interruptible? | the gist's generative pick, confirmed across two gists (3 of 19 self-agreement, results 132) | the enum is chosen by the probability head over the gist's TEXT, deterministic, the two-gist confirm kept; `interruptible` becomes a calibrated number consumed by the availability penalty | second |
| D6 | L3 barge, 3.6 and the gateway | **interruption intent:** when he speaks while the robot speaks, is it a stop, a backchannel ("mm-hm"), speech to someone else, or a new turn? state: the partial transcript | VAD cuts on any speech; the 03:35Z collision (handoff) is this family | the robot keeps talking through a backchannel and yields at once to a stop; the barge-in negative (3.6) is attributed only to a real stop | third, on the partial stream |
| D7 | L3 hard gate, 3.6 | **private moment:** two or more known present and not addressed: is this a private exchange or an open room? state: the last turns between them | a count (two or more known present) | rung 0 only when private; the room re-opens when the exchange is open | third |
| D8 | L4 job 2, 3.8 | **scene interpretation kind** (138's vocabulary) | telemetry by ruling after the degeneracy pass | the closed kind comes from the head over the gist text; L4 writes words only when the kind is informative | third |
| D9 | the turn path, 3.4 | **reply shape:** does this utterance want an answer, an acknowledgement, or nothing? | every admitted turn gets a full reply | a nod or a short sound answers an aside; the voice is spent on questions; this is where "like a real person" shows most for the least | after D1 |

**Not on the list, and why:** rung choice (priced arithmetic, 3.6); the
welcome draw (a learned posterior, 3.10); any gaze decision (the relay's
policy is set by focus and openness, numbers); SEV's event vocabulary (a
perception question, text from a frame; it waits on the vision arm and a
labelled set, brief 157's scope rule).

**How it enters: consumed from the first restart, with the fallback doing the
safety work (RYAN, 2026-10-13: "instead of a long data collection period, how
could we impliment it?").** The first draft of this section had a week of
shadow before anything consumed an answer; Ryan declined the wait, and the
guard moves from the data to the threshold:
- **A confidence threshold per question.** An answer COUNTS only when the top
  option's probability is at or above the question's threshold (0.8 to start;
  0.9 where a wrong answer suppresses an answer he expects). Below it, today's
  path decides. Every decision writes one `social.decision` row carrying the
  engine's answer, the live path's answer, which one was consumed, and the
  outcome the store later records (did a run reach FINAL, did he keep talking,
  did the posterior score it); so the row set is the same as a shadow's, read
  while the behaviour is already live.
- **Questions enter in order of what a wrong answer costs.** D3 first (a wrong
  `hold` is one remark fewer); D2 second (a wrong class moves a posterior by
  one row); D1 last and ASYMMETRIC: `robot` changes nothing from today, and
  `room` / `other_person` / `self` suppresses an answer only at or above 0.9,
  with the console marking the turn as not addressed so he can see why the
  robot stayed quiet. The robot cannot be made worse than today without the
  reason on the screen.
- **Labels come from him in twenty minutes, not from a week.** One scripted
  session on his word: talk to the robot; talk to someone else in the room;
  mutter at the screen; interrupt it once with "stop" and once with "mm-hm".
  He names the order afterwards and the planning session matches it to the
  rows by time: a few dozen labelled decisions for D1, D2 and D6 in an
  evening, from him knowing what he did, no words copied anywhere.
- **The reading is daily, not weekly:** agreement with the live path, the
  share of decisions above the threshold, and the outcome column against the
  consumed answers, per question, as a query the planning session runs; a
  threshold or a knob moves on it the same day. The labelled text fixture
  problem (results 157: one set of 40 in the repo) is answered by these rows
  and his session, not by inventing labels.

**What it costs the design.** One more service on the speech box (12.5 GiB
of a pool that serves four), one more link call on some turns (250 ms budget,
in parallel with STT's final where it can be), one new row kind, one knob per
question. Nothing moves out of L4 or L3; the engine answers questions the
layers already ask.

## 4. Why this should produce person-like behaviour

- The gaze policy makes the baseline a room-watcher that looks up at you, so
  a glance is an act and a stare is not the default.
- Answering comes first and is learned separately, so the robot is
  reciprocal from day one and its initiations are not trained by its answers.
  **SCOPED 2026-10-03 (task 139.6), after the arming's first hour showed what the
  unscoped form costs:** an opening answered this tick blocks an initiation **at that
  person** and nothing else. An obligation, a want aimed at somebody else in the room and
  an untargeted want (rhythm's deviations carry no target) all still reach the gate,
  because none of them can talk over the exchange the robot has just joined. The first
  implementation discarded the whole OCCASION, and on a box where the answerer answers
  every attentive opening whose policy is not already `follow` that starved the initiate
  path completely — four openings, four answers, the gate never asked once — which looked
  from outside exactly like a gate that had refused.
- Small acts are free and gated by openings; speech is earned by an answered
  bid or owed by a promise.
- The damper invariant means a "not now" cannot be overridden by a good mood,
  and the exemption of bids from blame means a quiet person does not train
  the robot silent.
- Openness is visible, and a withdrawal is only what the robot stops doing.
- Content comes from the agenda and its own activities, never from describing
  the person.
- The gate is a rule, and it is meant to be; the variety comes from the
  inputs, which is what RRRobot said too.

## 5. Mapping onto the codebase

| layer | reuse | new or changed |
|---|---|---|
| L0 | `gaze_relay.py`; `idle.py`'s `ExploreBuckets`; `mood`; `sensors` on the wire | the relay's POLICY interface; the `sensors` dispatch arm and row; mood pushed on change with the row written; Pi step: idle ON, motion reaction fixed or removed, a vocalisation bank |
| L1 | `room_now`, the gate rows, the gateway's speech events, `persons_store.last_seen`, `residents.py`'s lull | `brain/social/scene.py`; the view hook that enqueues; `social.scene`, `social.opening`; the `ended` field; `person.attentive_flip` as an event (perception change 1) |
| openness | rest depth; `mood` | the variable, its rendering through the policy, `social.openness` |
| answering | the attentive episode, the gate row trace | L3's first pass, with habituation |
| L2 | `drives.py` levels, `curiosity.py`, `rhythm.py`, `rituals.py`, `intentions.py`, the proposal spool, RRRobot's picker rule | the candidate wrapper; pressure with a half-life; the held queue; the agenda table; own-activity choice |
| L3 | `route.py`'s formula, dampers and hard gates (moved); `TOLD_SILENT_RE` (reused, person-scoped); `residents.py`'s lull | `brain/social/moment.py`; the APPRAISE and ROUTE jobs retired by name; `state.social.moment` |
| L4 | `mind_loop` propose/deliver, `STAY_SILENT`, ambient priority | per-job caps; the proactive submitter's checks and marker text; the history renderer's label |
| L5 | `look.py`, `emotion.py`, `sfx.py`; `broadcast_robot`; the `proactive` door | `brain/body/bid.py`; `social.act` with `delivered`; `social.outcome`; the `social` source excluded from recall |
| L6 | `mind/nightly.py`, becoming, rhythm | the two-posterior fold with discount; `mind.people.*`; motive gains |

### 5.1 Perception changes, ranked by cost

1. **`person.attentive_flip` as a ledger event** from the transition
   `track.py:1141-1152` already computes; `room_now.gaze` stays `{}` and
   `test_perception_room.py:702-704` stays as it is. The floor gate is NOT
   touched by this design; if its map is ever filled that is its own brief,
   benched in shadow with the verdict flips counted and the key spelling
   asserted against `Turn.speaker` (systems 5, rules 5, code 4).
2. **The gist's `activity` enum and `interruptible`** as sibling keys of
   `text`, parsed in perception's fold; `GIST_MAX_TOKENS` raised by the
   measured cost and `finish_reason='length'` re-read after landing; the
   prompt change is a prompt landing on the prompt Ryan ruled on 2026-09-24
   (rules 11); confirmed across two gists before a change is believed.
3. **Distance** on the roster from `distance_for_face_px`.
4. **SEV's motion-low on `room_now`** (for the room-quiet opening; later).

### 5.2 Tests, by the repo's rules

Every reader's fixture is built by calling the writer; every gate is driven
once to SHUT and once to OPEN through its entry point; the episode logic, the
held queue, the refractories and escalation are tested as SEQUENCES (a fresh
process, an opening, no response, the window elapsing, a restart mid-cooldown);
the `TOLD_SILENT_RE` scope test carries a fixture of sentences that must NOT
match; every window and cooldown derives from `now`, never a literal stamp,
and runs under `make test-clock`; "once per day" names its zone (the
scheduler's `America/Vancouver`) and its stamp source; every `query` passes
`order`; the moment's process singletons are swapped and restored per test
file; a guard that must be seen raises `BaseException`; the pipeline knob
(moment vs the old route job) is set in every helper from the live value; the
scene renders against the empty store; the assembler is driven by its caller;
the mutation audit runs on an unmutated green baseline.

## 6. Build order

Each phase names its box, what it needs, and its measure; the plan
(`social-autonomy-plan.md`) carries the work packages, gates, landing steps
and acceptance. Phases A to E need no Pi deploy.

1. **A, the gaze policy and the scene's inputs** (gx10-1, brain and
   perception): the relay's policy with `explore` and `glance`; the
   `sensors` arm; mood on change; `person.attentive_flip`; the greeting's env
   line added to `deploy/brain.env.example` (the code default stays off,
   rules 12). Measure: attentive episodes per present hour; time the head
   spends on the person versus exploring.
2. **B, the scene** (gx10-1): `scene.py`, the hook, `social.opening`, the
   `ended` field, the structured gist with its ceiling. Measure: openings per
   hour by kind; `finish_reason='length'` count.
3. **C, answering and openness** (gx10-1): the mirror table with habituation,
   openness rendered, `state.social.moment`, `social.act`/`outcome` with
   `delivered`. Measure: looks answered inside the window.
4. **D, initiating on rungs 0-3** (gx10-1): `moment.py` with the damper form,
   one-draw-per-episode, the held queue, refractories by query, `bid.py`.
   Measure: bids per hour by rung; response rate by rung; refractory hits
   (should be ~0).
5. **E, the agenda and speech** (gx10-1): the agenda table and its writers,
   obligations, the proactive submitter and the history label, L4 words with
   caps, a `/metrics` snapshot before. Measure: items raised vs expired;
   replies per remark; TTFT under collision.
6. **F, own activities and the Glance** (gx10-1).
7. **G, learning** (gx10-1, nightly).
8. **Pi step,** when a deploy is taken for any reason and after the stand-down
   lifts: idle ON, the motion reaction, the vocalisation bank, touch ON on task
   118's body, by the wheel route and the daemon's two-call way back (RYAN-
   DECISIONS 18, 20).

## 7. How we will know it works

Baseline (results 35, 106, 111; the body's counters): 0 initiations, 73
greetings, gaze pushed 22,576 times, 98 rest rows, 1 inner-voice delivery,
`sfx.played` 0, the floor gate's gaze term never fired.

| requirement | measure | healthy |
|---|---|---|
| 1 alive, not staring | rung 0-2 acts per present hour; share of present time the policy is `follow` | tens per hour; follow well under half |
| 2 answers bids | share of attentive episodes answered inside the window | high, from Phase C |
| 3 own business | share of absent time in an activity; agenda items from activities | most |
| 4 opening-timed | share of initiations inside an opening's window | high |
| 5 escalates | **REWORDED 2026-10-03: the gate cannot escalate.** `moment.py` assigns `rung = candidate.lowest_rung` and nothing raises it, so the rung distribution is the FACULTY MIX (curiosity 2, rhythm 3, agenda 4) and a pyramid would be evidence about how often each faculty fires, not about escalation. What is readable: the share of rung 4 acts preceded by an answered episode or carrying an obligation, which is a claim about WHEN the agenda raises rather than about a ladder. An escalating gate is a design choice nobody has made; if it is wanted, a candidate states a floor and the gate chooses above it, and this row becomes measurable again | the mix of the three producers; rung 4 mostly after an answer or on an obligation |
| 6 openness | `social.openness` changes per hour; withdrawals only after a negative | present |
| 7 keeps a list | raised before expiry; must-bys met | high |
| 8 per-person | posteriors diverge from the shared prior | within weeks |
| 9 moods show | `mood` pushes per hour correlated with mood changes | visible |
| 10 learns its welcome | negative rate falls at fixed opportunity; ε-bids never zero | falling, still exploring |

**Annoyance:** `TOLD_SILENT_RE` matches inside response windows per day
(counts); barge-ins on autonomous speech. Regression signals, never pushed to
zero by silencing the robot.

**Starting values,** guesses to be moved, WARM by RYAN-DECISIONS 26.1: costs
0/1/3/5/5/14 (rung 4 was 8 until 696, Ryan 2026-11-29: "Let's go with 5."); `value` in cost
units: connection level 0-10, curiosity 0-8, an agenda item 4-12 by origin,
an obligation 30; rhythm 6.0 flat; pressure half-life 300 s; dampers in the same units: quiet
hours 8 on rungs ≥ 2, told_silent 26 decaying at 600 s, rest 22 × depth,
recency 40 decaying at 600 s, conversing 20 on connection, post-unmute 10 for
1800 s; `affect_gain` in [−0.5, +0.5]; the shared prior Beta(4, 4) on
`welcome` (mean 0.5, learning down from "not now"), discounted nightly by 0.9; ε = 0.05 per person per day;
availability penalty 1 idle, 3 in focus (**WIRED 2026-10-03 by task 139.5 and not before:
`Gate.decide` had taken the argument since 136 with no caller ever passing one, so every
floor was `cost x 1.0` and the focused state cost a want nothing. RYAN-DECISIONS 38,
"looser": at this figure a full-strength curiosity, 8.0 after 139.1, reaches `act_p` 10.0 at
a lone present person and so affords rung 2's floor of 9.0 but not rung 3's 15.0 -- his
ruling implemented by the number already written here rather than by a new constant. The
admissible band is 2.0 <= penalty < 3.333, pinned in
`tests/rules/test_social_rungs.py`. Focus is the PERSON'S: an untargeted want is never in
focus, because there is nobody to interrupt**); windows per detector in 3.2; the
boredom clock 40 min to an activity change; refractories rung 2 60 s, rung 4
600 s; **no daily cap**; focus: interaction to 1, an answered bid +0.3,
half-life 20 s, thresholds 0.6 and 0.25; the circadian tau multiplier 1x-4x and
the wake ceiling 1.0-0.6.

**The two conversions into those units** (task 139.1, 2026-10-03). The values
above are the gate's units; a faculty's own scale is not, and the first wired
initiate path (139) showed that neither source converted, so NO candidate at
rungs 0-3 could ever clear its cost and a MOMENT arming would have measured a
path that decides nothing. Both are starting values like the rest of this
section, and both now live beside their reason in the code as well as here:

- **Curiosity: `value = effective_salience x 8`** (`curiosity.VALUE_PER_SALIENCE`).
  Salience is 0 to 1 and this line prices curiosity 0 to 8, so the raw number was
  eight times too small: at a lone present person's `affect_gain` 0.25 a maximal
  salience reached `act_p` 1.25 against rung 2's floor of 3.0. At 8 a freshly
  armed question (`ARM_SALIENCE` 0.5, value 4.0, `act_p` 5.0) clears rung 2 and
  one decayed below salience 0.3 does not, which is the threshold the scale is
  for: a fresh question earns a bid and a stale one does not.
- **Rhythm: a flat 6.0** (`rhythm.RHYTHM_VALUE`), ruled 2026-10-03. It clears
  rung 3's floor of 5.0 at gain 0 and at a lone person's 0.25 (`act_p` 7.5), and
  asks for rung 3 (it sat under rung 4's 8.0 at that gain too; since 696 a
  remark costs 5.0 and the rung asked for is what holds it), so a ripened
  deviation can be expressed and can never buy SPEECH -- "the room is quieter than this hour usually is" is
  a feeling about the day, not news. It is flat because rhythm has no magnitude:
  `compare` discards the quantities it decided on and a `Deviation` carries only
  `(kind, text)`. The confidence gate is the 600 s ripening (rule 157), so a
  deviation that reaches a candidate has already persisted.

- **Stimulation: `value = restless_level x 16`** (`drives.VALUE_PER_RESTLESS`,
  brief 202, 2026-10-16). The need is 0 to 1 and a `mull` costs 11.0, so the raw
  level would have been refused on cost for ever behind a gate that looked as if
  it was deciding (139.1 in a third source, found by gx10-2 before it shipped).
  At 16 a fully starved need thinks on its own, a half-starved one (8.0) must
  accumulate event pressure first, and the crossing at an idle untargeted want is
  restless 0.6875, 167.8 minutes of quiet on the 75-to-210-minute ramp. At night
  the same 16.0 meets quiet hours and rest depth in the dampers, which is where
  "not while sleeping" lives: the need itself is never zeroed (201), and a starved
  enough need with enough pressure still wins, which is the gradient (RYAN-
  DECISIONS 83). A starting value, read against the first day's mull rate.

**IF the arming shows rhythm never acting or always acting,** the thing to build
is a per-kind strength from what `compare` already reads -- the distance of
`presence_p` below `PRESENCE_UNEXPECTED_BELOW`, of `presence_p` above
`ABSENCE_UNEXPECTED_ABOVE`, of `music_p` above `MUSIC_ABSENT_AT` -- scaled into
the same 0-8 band, so a mild deviation sits under rung 3 and a stark one over
it. It is deliberately NOT built now: a second gate on a magnitude nobody has
specified would be inventing the quantity it gates on, and the flat value is the
measurement that says whether it is needed.

**Every source's value range is printed beside the floor it must clear** by
`tests/rules/test_social_value_scales.py`, which fails if any source cannot
reach its own lowest rung. That table is the check this section's units were
missing for four phases.

## 8. Ryan's rulings (RYAN-DECISIONS 26, answered 2026-09-30)

| # | question | ruling | where it lands |
|---|---|---|---|
| 1 | how sociable to start | warm | section 7: Beta(4, 4), rungs 4-5 cost 8 and 14 |
| 2 | hours | night lowers energy and brings sleep sooner; no hard window | 3.6 "night is energy"; plan G3 |
| 3 | strangers | may start conversations | 3.10; nothing kept past the visit |
| 4 | own activities | all four; music on RRRobot's rule | 3.7; music waits on a Roon play transport |
| 5 | a daily cap | none | 3.6 backstops |
| 6 | gaze at his desk | focus decays with interaction; occasional glances away in conversation; no held gaze after silence | 3.1 focus table |
| 7 | the refusal words | unchanged | `TOLD_SILENT_RE` as is |
| 8 | a knock | mute only | 3.2, 3.4 |
| 9 | the activity enum | yes | 3.2; the wipe covers the rows |

One default the design takes without a question, because the ruling does not
reach it: no receptivity posterior is stored for an unknown face (3.10). It
changes if strangers who come back often should be learned like residents.

## 9. Risks and failure modes

| condition | what L3 does | what is recorded |
|---|---|---|
| body app down | `broadcast_robot` queues nothing; acts carry `delivered: false`; no outcome scored | `social.act` rows with `delivered: false` |
| perception down | `room_now` stale; no openings; the boredom clock pauses (no "present") | none |
| gx10-2 down (STT, TTS) | rungs 4-5 fail at the submitter's TTS check; speech openings vanish; rungs 0-3 continue | `delivered: false` on speech |
| mute | rungs 4-5 and speech classes off; no outcomes; the post-unmute damper after | `social.openness` unchanged |
| brain restart | `state.social.moment` reloads openness, the episode, the queue and cooldowns | the boot's first rows |
| link fault | the relay stops pushing; the body holds its last target; the design cannot fix a frozen head from the brain | |

Other risks: the head-pose signal is noisy (priced by free rungs and the
10 s edge filter); availability is a model's reading of one frame a minute
(a state, wrong for a minute); no smile means "none" is common (so it is not
evidence); a departure is late (a look, never a goodbye); posteriors from one
person are few rows (hierarchy); every number here is a starting guess.

## 10. What each revision changed (2026-09-30)

**Revision 1** (after a cold review of the first draft): answering, stance,
the expected-value gate, sampling, obligations, the handoff, absence
duration, response classes, hierarchical learning, motive gains, starting
values, the late departure, backstops. The table is in `git show
4988e85:docs/architecture/social-autonomy-design.md` section 10.

**Revision 2** (after reading the repertoire): the inventory, laughter and
expression dropped, compositions instead of a bid frame, openings with
detectors, phases without a Pi deploy. The table is in `git show
e71290e:...` section 10.

**Revision 3** (after five adversarial reviews; verification in results 128):

| theme | what was wrong | fix |
|---|---|---|
| head ownership | `gaze hold` is released by the next relay frame; `look_at person` is superseded in a tick; `look_at place/raw` silences gaze with no cancel; three stances rendered identically; the default gaze was a stare | the relay owns the slot; L3 sets a POLICY (follow, glance, explore, away, orient); openness is a motion pattern; no holds, no `look_at` |
| the response signal | rising-edge positives could not fire while the person kept looking; head-pose negatives cost 20 min of turning away; "none" ratcheted the posterior down | level-based classes per episode; rungs ≤ 2 exempt from blame; "none" is not evidence; withdrawn is only what the robot stops doing |
| the gate | per-draw sampling made a Poisson process; affect could scale benefit without bound; no value scale; a daily cap reversed Ryan's ruling; the held queue was dropped | one draw per episode plus an ε floor; RRRobot's `max(0, ·)` before the gain and the night clamp; a value table; no cap; the held queue |
| rulings | touch as a bid (the mute gesture); mute as a rebuff; `look_at` at people (entry 16); the greeting default | touch removed; mute a state with a post-unmute damper; no `look_at person`; the env line only |
| the record | the `activity` field would store the description of Ryan; raw enters as triggers; a second refusal list; `TICK_S` retirement would retire the greeting; `route.py` hosts intents | a closed enum as a sibling key, the `social` source out of recall; the wake row; `TOLD_SILENT_RE` reused; APPRAISE and ROUTE retired by name; the formula moves, intents stay |
| the proactive door | voice-only gates, no mute gate, BUSY, the text persisted as Ryan's | the submitter's checks; `delivered`; a marker text with a renderer label; ambient priority |
| RRRobot | four "replace"/"add" rows mischaracterised it; dedupes and the picker claimed as new; pieces dropped silently | section 2 rewritten with citations; a "not carried" table |
| operations | nothing survived a restart; failure modes unstated; L4 uncapped; the structured gist collided with the 60-token ceiling; the DoA frame is never dispatched; "conversation ended" had no detector | `state.social.moment`; the failure table; per-job caps; sibling keys and a raised ceiling; a dispatch arm; the `ended` conjunction |
| citations | the v1 contract, `sev.py:276`, `manager.py:309-319`, `deliver.py`'s lulls, four banks, the emitters' lines | corrected in 3.0 |

Findings checked and rejected or narrowed are listed in results 128
section 3.

**Revision 4** (Ryan's rulings on RYAN-DECISIONS 26, 2026-09-30):

| ruling | what changed |
|---|---|
| warm | prior Beta(2, 6) to Beta(4, 4); rung 4-5 costs 12/20 to 8/14 |
| night as energy | the 02-06 hard gate and the night gain clamp removed; the rest scalar's night step becomes a circadian tau curve plus a lower wake ceiling at night; the gain clamps on rest depth instead |
| strangers may start conversations | strangers reach all rungs from the shared prior; nothing kept past the visit |
| all activities, music on RRRobot's rule | music named with its rule and its missing transport |
| gaze decays with interaction | a per-person focus level chooses between follow (with occasional glances away), a trailing-off follow, and explore with check-ins |
