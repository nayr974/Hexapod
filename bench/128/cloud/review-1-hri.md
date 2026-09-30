# Adversarial review 1 of 5: the HRI skeptic

Reviewer brief: a skeptic about whether the design produces behaviour "like a
real person" on a Reachy Mini. Read-only; code claims cite file:line; HRI
claims are labelled as reasoning. Verbatim agent output, 2026-09-30.
Verification by the session is in docs/results/128-adversarial-reviews.md.

---

1. The response class is a rising edge, and the act it scores was triggered by that same edge, so sustained attention scores as "none" and the ladder cannot climb legitimately. (3.6 vs 3.2.) After the robot answers a look the flag is already HIGH; a second rising edge inside ~4 s needs the flag to fall below 0.47 and rise above 0.35 through a 1.5 s median (`perception/src/perception/track.py:145-157`), which a person holding the gaze never does. Fix: response classes on LEVEL (attentive held >= 2 s of the window), one escalation per attentive EPISODE, never per edge.

2. Sampling `welcome` on every evaluation turns the cautious prior into a Poisson process with a rate set by how often L3 asks. `benefit > intrude` reduces to `w/(1-w) > cost.penalty/(value.(1+g))`; with value = cost, rung 3 idle fires at w > 0.5, P = 0.0625 per draw under Beta(2,6); redrawn every second at the floor that is a bid within ~16 s; in focus (penalty 3) w > 0.75, P ~ 0.0013, one per ~13 min. Geometric gaps: bursts, then the refractory decides, which 3.6 forbids. Fix: one draw per (person, rung) per EPISODE, no draw on the 1 s tick.

3. The baseline is a stare, so "attend" and "look back" carry no signal; rung 0 is a no-op. The relay prefers the attentive person (`perception/gaze.py:770-771`) at 30 Hz; the body follows continuously, decays 5 s after loss (`body/motion/attention.py:59`), holds calm 30 s (`gaze.py:167`); a `look_at kind=person` is "a provisional target until perception's next gaze frame supersedes it" (`body/motion/gaze.py:395-396, 610`). Rung 1's visible content is that tracking STOPS, antennas perk, eyes flash cyan (`shell/eyes.py:204`, per bump `manager.py:407-417`). Fix: invert L0: the resting gaze is the robot's own activity; face-following becomes a rung (turn from away, dwell 1-2 s, return); `ExploreBuckets` (`idle.py`) as the away-target source; eye colour reserved for rung 2+.

4. Four of five stances render with frames whose time constants are seconds, and three render identically. `focused` lifetime 3 s (`emotion_specs.py:411-429`); `thinking`/`curious` half-life 4 s (`:198, :245`), pruned at 0.015 (`emotion.py:42`), ~20 s from a 0.3 bump; `thinking` carries a 2.8 Hz antenna twitch and an off-axis yaw pull (`:216, :233-234`); `look_at place` is `DirectedTurnVoice` at PEAK_WEIGHT 4.0 suppressing gaze for the turn+hold (`manager.py:445-458`, `voices.py:1496`). Absorbed = withdrawn = dead link = a head fixed with breathing. Fix: stance as a MOTION PATTERN: absorbed = saccades among 2-3 targets every 3-8 s with a check-in glance every 30-90 s; withdrawn = the same minus the check-in; engaged = tracking ON, hold only during own speech; sustain via `mood` (`manager.py:468-473`), never re-bumped emotions.

5. The negative class fires on head-pose noise and the penalty is 20 minutes of turning away: sulking trained by noise. The flag flips "multiple times per minute on a static person" (`docs/rules/perception.md:71`; `room.py:815-817`). Fix: a head-pose negative only if attentive stays low >= 10 s after the act; withdrawn is about what the robot does NOT do, no display change; a spoken "not now" gets a nod (`manager.nod_acknowledge`, `:464-466`, undriven).

6. Rung 3's sound is a UI tick by its own file's design; `greeting` is the boot sound. `face_lock` is one 45 ms 1200 Hz tone at 0.10 peak, "I have you" (`shell/sfx.py:480-482`); `greeting` three rising tones, "The first sound the app makes" (`:469-477`); the family's constraint "reads as a UI sound rather than the robot trying to talk" (`:126-129`). Fix: a non-lexical vocalisation through the TTS path ("hm?", "oh", an in-breath), rising contour, 3-5 variants, at the END of a head turn.

7. The ladder's cost order is not its intrusiveness order on this body. `happy` at 0.6 is a 1.2 Hz antenna wag, 0.9 Hz body wiggle, 1.5 Hz head bounce (`emotion_specs.py:305-321`); `surprised` a jolt (`:170-189`): a dog-greeting for a glance. A "remark, no question" sourced from the gist is commentary on the person's activity, the creepiest thing a silent observer can do. Fix: order by measured motion magnitude (0 glance-and-return, 1 antenna perk, 2 vocalisation, 3 emotion display <= 0.4, 4 words); forbid rung-4 content sourced from the gist's description of the person.

8. Receptivity learns from the wrong population and its signal is biased downward by construction. Phase C rows are outcomes of ANSWERING, a different question from "welcomes my initiation"; pooling is the grouping fault. No smile, edge positives, noise negatives, none-as-fraction-negative: every path moves the posterior down. Fix: two posteriors (answered vs initiated); "none" is NOT evidence; exploration as a fixed floor probability per episode.

9. The gate is not runnable from the document: no value scale, no affect-gain range, no floor strength in the same units. Fix: state each motive's value range in cost units beside the costs, and a pre-registered reading of one hour at the prior.

10. The boredom floor produces a bid with nothing behind it. Fix: boredom drives OWN ACTIVITY change; a bid to the person only when the agenda has an item.

11. Answering room-directed speech with a turn, and orienting to every sound, is the robot reacting to muttering. `look_at raw` is an open-loop turn at PEAK_WEIGHT 4.0 suppressing gaze (`manager.py:445-458`). Fix: habituate in ANSWERING (orient on the first unadmitted final after >= 5 min quiet, ignore the next two in 5 min); DoA orient only >= 60 deg off current yaw, sustained over two 1 Hz samples; turn at the idle slew (35 deg/s, `idle.py:156`).

12. Engaged = gaze hold makes the robot LESS attentive while talking. A hold pins the pose and suppresses the tracker (`gaze.py:51-56`). Fix: engaged = tracking ON with listening/nod voices driven; hold only during the robot's own utterance.

13. Not modelled and cheap: (i) being talked ABOUT (third-person reference in an unadmitted final; answer is a look); (ii) joint attention (signed head-pose yaw + `room_now.objects` bearings); (iii) tone of room-directed speech; (iv) a 5-minute episode memory; (v) backchannel during the person's speech (NodVoice/ListeningVoice undriven).

14. "Audience behaviour" will ping-pong on diarization noise. Fix: switch only on a speaker change confirmed by >= 2 s of speech from the new bearing.

15. Care as "responding to a long absence" is tracking commentary at rung 4. Fix: absence items cap at rung 2 unless the person speaks first.
