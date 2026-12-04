# The follower: the small model reads the talk as it happens (draft 2)

Status: DRAFT 2 for Ryan's reaction, 2026-12-02 (draft 1 was the thread note alone; his replies added the follower and three behaviours on it). Nothing is built. Numbers are from `docs/results/743-what-yielding-to-the-voice-costs.md` (review/743, 74e379c67) and `docs/results/737-the-inner-life-audit.md` (review/737). Code names not read by the author are marked (verify).

His words (2026-12-02): "Do we have any background reasoning that acts in the short term, during an active conversation. I know we have the subconcious, but something that might reason about and hold the next step in a conversation?"; "Let's hold on the conversation reasoning, although I do want it the voice dropouts don't allow for much background thinking."; "do you think we can make this work without too much contention?"; "Let's measure the unknown and then draft the design".

## 1. The gap

Each reply is written from the transcript and the blocks around it. Nothing holds, between two turns, what the two of them are on, what is open between them, or what the robot would do next.

| Fault seen | What was missing |
|---|---|
| 12-02 15:11Z: "I literally have no idea what you're talking about." answered with pistachios | That it had just asked him something, and what |
| 12-02 18:02Z: "What did you say?" answered with the day before's cucumber exchange | Its own open question (oranges) and when it was asked |
| 12-01: the white phone asked again after his answer | That the question was closed in this talk |
| Decision 331: no question he finds interesting follows from the talk in hand | A next step held from the last exchange |

733 and 733b patch the first two in code (the own-line block, its time, "say that again"). The note is the general form.

## 2. The room, measured (743)

| Window | Tier A idle | gx10-2 GPU idle | Note |
|---|---|---|---|
| While he speaks | 65.2% | 91.8% | STT's GPU time is not recorded |
| Audio after synthesis ended | 18.1% | 9.7% | Already filled: afterthought, 725's judgement, appraisal |
| Between turns | 41.4% | 73.9% | |
| Two minutes after a talk | 48.5% | 91.7% | |

- 725's after-exchange judgement (Tier B, prompt 777 tokens, output 19, 0.7 s clear) starts 184 ms after synthesis ends and ends before his next speech onset on 93.1% of 200 exchanges (88.9% when he returns inside 3 s).
- Free GPU between synthesis end and his next onset: 2.0 s at the median, 0.4 s in the fastest quarter of his returns.
- Tier B decodes at about 60.6 tokens a second: 25 more output tokens cost about 0.4 s, 60 cost about 1.0 s.
- A background Tier A call does not displace the reply's cached prefix (TTFT 734 ms after one, 690 ms without).
- Neither engine can pause and resume a request; both can prioritise; an abort costs about 150 ms.

Conclusion: a note of about 25 output tokens rides the existing judgement call inside the room that exists at the median. A deeper pass on Tier A during a talk is not available.

## 3. The design

### 3.1 The note

One row, `state.social.thread` (verify the key space), rewritten after each exchange, dropped when the conversation ends.

| Field | Content | Bound |
|---|---|---|
| `on` | The subject in hand, in his words where he named it | 6 words |
| `open` | At most two things open between them, each with a kind and a cite: `asked` (a question of the robot's he has not answered: its turn id), `owed_by_him` (he said he would come back to it: his turn id), `owed_by_me` (it said it would look or tell: its turn id) | Each cite checked in code to be a turn shown to the call; no cite, no item |
| `move` | One of `rest`, `follow` (on what he just said), `tell` (an agenda item linked to `on`), `ask` (the open `asked` item again) | `rest` is the default and needs no reason |
| `since` | The turn the subject began at | Set in code |

- The time of each open item is set in code from its turn, in 733b's bands ("about 2 hours ago").
- The note is the robot's read of the talk: standing `thought`. 741 words it as such in any prompt.

### 3.2 Who writes it

- 725's after-exchange judgement (`brain/src/brain/mind_loop/curiosity_answers.py`) gains the three fields in its reply schema. One call, no new request. The previous note and the last three exchanges are in its prompt (about +150 prompt tokens, cached after the first).
- Output grows from about 19 to about 45 tokens: about 0.75 s clear.
- If his onset arrives first the call is aborted and re-asked as today, and the previous note stands. In the fastest quarter of his returns the note lags one exchange. That is accepted: the note is context and the reply always has his new words.
- Not built now: letting the call run on through his speech. gx10-2's GPU is 91.8% idle then, but STT shares it and its load is unmeasured (section 6, item 1).

### 3.3 Who reads it

| Reader | Use |
|---|---|
| The reply (Tier A) | A block of at most 60 tokens at the changing tail of the prompt, after the cached prefix: "Where we are, as I read it: on {on}. Open: I asked him {x} {when}; he has not answered. If it fits: {move}." The note is frozen at his speech onset, so a speculation and its commit read the same text |
| 506's own-line block (`own_line.block`) | Stays, made in code. The note cites it and does not replace it |
| The agenda's `link` term | An item whose subject matches `on` is linked to the talk, in place of the match on his last three turns |
| 719's hand-back | Becomes `move: follow`. No separate mechanism |
| The end of the talk | `owed_by_him` items are handed to 730's follow-ups as candidates with their cites; `owed_by_me` items become goals or findings to tell. Nothing else outlives the conversation |

The reply stays the one actor in talk. The note informs it; it decides nothing, and no line is spoken because the note said so.

### 3.4 Pressure on the move

No cap. `follow` and `ask` carry a cost that grows with each of the robot's consecutive replies that ended in a question and with a low liveliness level (`mind.engagement`), and the frame says how many of its last replies ended in one. `tell` needs an agenda item that is due on its own price.

### 3.5 The follower: the small model follows the talk (direction, from his reply to draft 1)

His words (2026-12-02): "What about the small model following the ongoing conversation. Right now, the benefit may not be huge but one challange I haven't really set you on yet is better handling of multi-person conversations where deciding when to speak is essentially impossible for this version of the robot".

The writer in 3.2 becomes a follower: one Tier B pass per finished utterance, addressed to the robot or overheard, that rewrites the note. Built for one person now, shaped so several people are an extension and not a rewrite.

| Part | Now (one person) | Later (several people) |
|---|---|---|
| Trigger | Each utterance STT finalises, whoever spoke; today an overheard line ends at `turn_null_run` and nothing reads it in the moment | Same |
| Prompt | The talk so far as an append-only transcript with STT's speaker labels, so only the new utterance is uncached; the previous note | Same, plus who is in view and who looks at the robot (perception's roster) |
| Note fields added | `speakers` (labels heard in this talk), `to_me` (was the last utterance addressed to the robot: yes, no, unclear), `role` (in the talk, beside it) | `addressee` per utterance, `floor` (held by whom, open), `role` gains "invited" |
| Readers | As 3.3; `to_me` is offered to the addressing gate as one more signal beside the wake name | The decider prices a line by role and floor: beside a talk it stays silent; in it, it bids |
| Room | gx10-2's GPU is 91.8% idle while he speaks and 73.9% between turns (743); the follower stays off it while a reply is synthesised, as 675b has it | Same; several speakers leave less idle time, to be measured |

Two limits stated now:
- The follower reads text about a second behind. It can say whether the robot is in a conversation and whether it has something worth saying. It cannot find the moment: gaps between people are about 200 ms and the robot's first word is about 2.7 s after speech ends (743). The moment needs a turn-taking signal from the audio (voice activity projection, section 8), and a way to claim the floor before the words exist: a look or the antennas, which the rungs already have.
- Overheard speech stays `heard` (741): the follower may use it to place the talk, never as something told to the robot.

Not briefed: the several-people decider. Multi-person handling stays out of scope until he sets it.

### 3.6 Three behaviours on the same reader (his word, 2026-12-02: "1-4 sound good, 5 and 6 sound tricky and not for today")

Offered six uses of the small model once it no longer collides with the voice (744: the fast mask, the 8-bit voice, Tier B sharing the GPU during synthesis), he took four: the follower itself (3.1 to 3.5) and the three below. Reading his tone before the reply, and watching him while it speaks, are not designed.

One reader, two triggers, so the three do not become three callers:

| Trigger | Schema | Output | Clear time at 60.6 tok/s |
|---|---|---|---|
| A stable partial of his speech (the streaming pass's text unchanged for a stated time, or a clause end) | slim: `react`, `lookups` | about 15 tokens | about 0.25 s |
| An utterance finalised | full: the note (3.1, 3.5), `react`, `lookups` | about 60 tokens | about 1.0 s |

**Starting lookups before he finishes.** Today Tier B's late context starts at his commit (+670 ms after speech ends, done at +1,177 ms; 743) and the reply's request is already out at +701 ms, so what it finds is folded in late or re-issued (42 calls, 38 yielded, 27 re-issued in three days). The slim pass names memory and web lookups from the stable partial; they run while he is still speaking; at commit the final text is compared with the partial by content words, and a lookup whose words did not survive is dropped and re-issued as today. Web text stays fenced data. His onset no longer cancels a lookup that is his own turn's.

**Reacting while he talks.** The slim pass may name one wordless act for what he just said: a look, a tilt, an antenna movement, with one of the existing emotions; `none` is the default and needs no reason. It is performed at the wordless rungs through the one decider, which prices it (a cost that grows with each act in the same utterance, and with his looking away). No sound: there is no echo gate (the STT onset read of 12-02), so a sound of the robot's would be transcribed into his turn. The act lags his words by about a second; that suits a nod and not a laugh on the beat.

**Acting on what it sees him doing.** `l4.interpret` already returns a closed kind for the scene (settled_in, about_to_leave, focused_on_something, looking_for_something, resting, with_someone_else, unclear) and no decision reads it (audit row 3.6, scene interpretation). Wired, each as a weight and never a rule:

| Kind | Effect |
|---|---|
| `about_to_leave` | A due follow-up or telling prices higher for a short shelf (last chance), a long item prices lower; a goodbye is offered through the agenda |
| `focused_on_something` | Every unprompted line pays an added floor weight while it holds |
| `looking_for_something` | If he has named a thing (the follower's `on`), where and when the robot last saw it is offered from the object rows; with nothing named, an attentive look and nothing said |
| `with_someone_else` | The follower's `role` reads "beside" unless he addresses it |

Every line that comes of these is worded as the camera's account ("it looked like you were heading out"), 741's rule. Before anything is wired the kinds are scored from rows that exist: after `about_to_leave`, did `person.leave` follow inside ten minutes; after `looking_for_something`, did he ask where something was. A kind that does no better than chance is not wired.

## 4. Failure modes

| Risk | Answer |
|---|---|
| A question on the end of every reply | 3.4's cost; `rest` the default; the bench counts replies ending in a question, old against new |
| An open item that was never said | Cites checked in code; an item with no cite is dropped |
| A wrong subject steers the reply | The block is worded as the robot's read; his words come first in the frame |
| The reply parrots the note | The frame bars quoting it; l4's echo check (verify) |
| A stale note in fast talk | Accepted, one exchange; the own-line block is made in code each turn |
| TTFT | About +60 uncached tokens on a median of 631. To be measured against `docs/rules/turn-latency-invariants.md` before the landing |

## 5. Landings

| # | Landing | Tests (each fails on today's code) |
|---|---|---|
| F0 | The proofs in section 6, items 1 and 5; no behaviour | |
| T1 | The note written by the follower at each finalised utterance; `on` and `open` read by the reply; the console's conversation view shows the note per exchange | "What did you say?" after an unanswered question of its own yields a reply that holds the question; an open item with no cite is dropped; the note is the same text for a speculation and its commit; a talk's end drops the note |
| T2 | `move`, with 3.4's cost; 719 folded in; the `link` term reads `on` | With three replies ending in a question the move is `rest`; a due agenda item on the subject yields `tell`; a lively talk and a statement of his yields `follow` |
| T3 | The hand-off at a talk's end to follow-ups and goals | "I'll tell you after the meeting" yields a follow-up candidate citing his turn |

| F2 | Lookups from a stable partial | A lookup named from a partial is running before his commit; one whose words did not survive the final text is dropped and re-issued; his onset does not cancel his own turn's lookup |
| F3 | A wordless act while he talks | `none` yields no act; a second act in one utterance prices above the first; no audio is played while he speaks |
| F4 | The scene's kind read by the agenda, for the kinds that pass section 6 item 5 | `focused_on_something` raises the floor; `about_to_leave` raises a due follow-up and lowers a long item; a line from a kind is worded as how it looked |

T1 fixes plain faults and carries no question of taste. F2 is a latency change, measured. T2, F3 and F4 are for his ear. Order: F0, T1, F2, F3, F4, T2, T3. All of it waits on 747, 748 and 749 (the voice no longer needs Tier B stopped).

## 6. Proof

1. A bench on recorded audio, not his session: the first STT pass with a Tier B call in flight against none. The follower (3.5) depends on it: if STT is unchanged, the pass runs through speech and the lag in 3.2 goes away; if not, the follower runs only between utterances.
2. Notes written offline for 50 of the week's exchanges, including the three faults in section 1: his reading of whether each is right.
3. Twenty exchanges on a bench session, old replies against new, verbatim: replies ending in a question, replies that hold the open item, TTFT.
4. Falsifier: if fewer than four notes in five are right by his reading, the fields are wrong and T2 does not land.
5. The scene's kinds scored from a week of rows, as 3.6 states; and, for F3, the slim pass run offline over fifty of his utterances with the act it would have named beside his words, for his reading.

## 7. Answered by him (2026-12-02)

| # | Question | His answer | Effect |
|---|---|---|---|
| 1 | "I'll look that up" said in a talk: a task afterwards, or only if he asks again? | "I would expect it's a task or immediate action, depending on the context." | An `owed_by_me` item whose route is a lookup (memory, web) starts at once, off the voice path, and what it finds is told through 730's `found` at the next opening; one that cannot be done now becomes a goal at the talk's end (T3) |
| 2 | `follow` in a quiet talk: never, or rarely? | "Not never." | 3.4's cost is high at low liveliness and never a bar |
| 3 | A movement in the middle of his sentence, or only at his pauses? | "A movement from it is welsome in the middle of my sentances." | F3's slim pass acts on a stable partial, mid-sentence |
| 4 | `about_to_leave`: bring a held item forward, or hold everything? | "I'm not sure how this would be determined, but held." | While the kind holds, every unprompted line pays an added floor weight and nothing is brought forward; a goodbye may still be offered. How it is determined: `l4.interpret`'s kind, wired only if section 6 item 5 shows it predicts a leaving better than chance |

## 8. What the research says (checked 2026-12-02 against the pages named; "not verified" where only a listing was read)

| Finding | Source | Use here |
|---|---|---|
| Speaker change happens at transition-relevance places | Sacks, Schegloff and Jefferson 1974, *Language* 50: 696-735 | The follower's `floor` field, later |
| Gaps between turns are of the order of 200 ms (mean +208 ms over ten languages for yes/no answers), while planning an utterance takes over 600 ms, so listeners project turn ends | Stivers et al. 2009, *PNAS* 106(26); Levinson and Torreira 2015, *Frontiers in Psychology* 6:731 | Why a text reader a second behind cannot find the moment (3.5) |
| Hearers are ratified or not, addressed or unaddressed; bystanders and eavesdroppers stand outside | Goffman 1981, "Footing" (read through Goodwin and Goodwin's summary; primary text not verified) | `to_me`, `role` |
| Voice activity projection predicts each speaker's coming voice activity from audio, and turn shifts and backchannels from that; real time at 14.6 ms a frame on a CPU; the model is dyadic, one channel a speaker | Ekstedt and Skantze 2022, arXiv 2205.09812; Inoue et al. 2024, arXiv 2401.04868 | The audio signal the several-people stage would need; not a drop-in for one microphone and many voices |
| A region of low pitch cues a backchannel, weakly: 18% against 13% chance in English | Ward and Tsukahara 2000, *Journal of Pragmatics* 32: 1177-1207 | F3 is chosen from his words, not from prosody; the prosodic cue alone would not carry it |
| Understanding is grounded to a criterion sufficient for the purpose, and what that costs depends on the medium | Clark and Brennan 1991, "Grounding in communication" | `open`: what has not been grounded between them |
| Multi-party addressee detection fuses head pose and gaze with speech cues | Bohus and Horvitz 2010, ICMI-MLMI; Johansson and Skantze 2015, SIGDIAL | `to_me` takes the roster and who looks at the robot, later |
| Topics shift stepwise ("topic shading") as well as at boundaries | Schegloff and Sacks 1973, *Semiotica* 8(4); Jefferson, *Structures of Social Action* ch. 9 | `move: tell` from the subject in hand, with no announcement |
| A partner that discloses first draws more disclosure (shown for computers; robots not verified) | Moon 2000, *Journal of Consumer Research* 26(4) | Outside this design; bears on first-person inner lines (740) |
| Proactive speech is taken worse when the person is busy; "better when relevant to the activity" is asserted more than measured | Cha et al. 2020, *IMWUT* 4(3); Reicherts et al. 2021, CUI | The added floor weight while focused; no claim that relevance buys welcome |
| Deciding when to speak among several people is open: triadic and multimodal projection models report next-speaker accuracy of 0.51 to 0.67 with no live latency; a working robot that speaks when looked at or after a long silence reports a mean delay of 1.35 s | Elmers et al. 2025, arXiv 2507.07518; Qi and Skantze 2026, arXiv 2606.16731; Abbo et al. 2025, arXiv 2503.15496 | His words stand: it is "essentially impossible for this version"; the follower is groundwork, not the answer |
