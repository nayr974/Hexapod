# 711 part 1: what it asked him, scored blind

no-row-moved: a read-only measurement of gx10-1's store and a Tier B scoring bench; no product code changed, so no personality.md row moved.

Brief: `docs/tasks/711-is-it-worth-asking-him.md`, PART 1 (the check). Decision 256 stands: the judgement is what is worth ASKING him, never what it may wonder. Worktree `w711` from `e2d247ab4`, gx10-2. Raw and scripts: `bench/711/`.

## How it was read

- **Store.** gx10-1, `file:...hexapod.db?mode=ro`, `query_only`, `timeout 120` over `ssh ryan@192.168.88.1 'timeout 120 python3 -' < bench/711/pull.py.txt`; indexed reads only (`turns_ts`, `runs_session_ts`, `ledger_source_event_id`, `ledger_source_ts`, the `state` key). gx10-1's clock at the read: **2026-11-30T17:23:53Z**; window **2026-11-16T17:23:53Z to then**. Session `reachy` only; no bench session wrote in it. No docker was touched.
- **Join.** `UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 PYTHONPATH=brain/src:mind/src:body/src:perception/src uv run python bench/711/build.py.txt pull.json.gz bench/711/kind_rule.py.txt mind/src bench/711/asks.json` (`mind.common.slug` from this tree).
- **Score.** `systemd-run --user --unit=bench711 --collect -p WorkingDirectory=/home/ryan/build/wt-711 -p EnvironmentFile=.../deploy/gx10-2/box.env -p EnvironmentFile=-~/.config/hexapod/speech-box.env /usr/bin/python3 bench/711/score.py.txt asks.json bench/711/rubric.txt scores.jsonl`: Tier B (`tier-b`, the 35B-A3B container), temperature 0, thinking off, `priority` 10, `user` bench-711-<turn>, one call at a time. Run 17:58:02Z to 18:00:25Z, 41 calls, 41 parsed, MemAvailable never below 37.0 GiB (guard 24). It was held 17:32 to 17:58Z for 704's quiet window, as coordination asked.
- **Analysis.** `python3 bench/711/analyse.py.txt bench/711/asks.json bench/711/scores.jsonl bench/711/joined.json [brief]`. Spearman on average ranks, with a two-sided permutation p (20,000 shuffles, seed 711).
- **Order.** The rubric and the kind rule were written and staged at 17:25:45Z, before any row was scored. They were revised at 17:39Z to the brief file's wording when it reached origin: four lines of why, its definitions of "worth keeping", "joins" and "find out itself", sound/posture/place in the kinds, and its five response classes. That was still before any score existed. Final sha256: rubric `801bf4bf`, kind rule `73e92a69`. Nothing was changed after the scores came back. Two join faults were fixed before scoring, neither on scores:
  - A night note's moment had been its constant ident's first create; it is now the last `night.note`.
  - "Taken up" had counted `own_line.taken_up` rows from days later; it now counts only rows on his reply turns in the window.

## The rules

- **Selection** (`build.py.txt`). A `reachy` run counts when all three hold:
  - Its user-side turn is not his speech: `turns.source` in (`social`, `presence`). That is the proactive submitter (`social.submit`: agenda raises and rung-4 remarks) and the arrival line.
  - Its assistant turn was heard: `speech_outcome = 'spoken'`.
  - It asks something: a `?` sentence, or an indirect ask ("I can't tell what", "I've been wondering", "I can't work out", ...).
  
  Excluded: `voice`/`web` replies; `timer` (2 runs, tasks he set); `reachy-iv`; lines not heard (`silent` 18, `cancelled` 14, `cut` 1). Additions: the window holds 3 `social.afterthought` rows, none acted, so no addition was spoken. **n = 41.** By agenda origin: curiosity 21, presence 5, topic 4, connect 3, goal 3, night 2, intention, notice, afterthought 1 each. **The brief file's own set** (curiosities raised, page-card questions, topic turns: origin curiosity or topic) is **n = 25**, reported beside the 41.
- **Age of its moment.** The ask's turn ts minus:
  - curiosity/topic: the record's `first_seen`;
  - connect/notice: the source ledger row carrying its ref;
  - night: the last `night.note`;
  - other agenda items: the first `agenda.created`;
  - presence: the arrival turn.
- **What he did next.** The window runs from the trigger turn to the ask's end + 180 s, over his `voice`/`web` turns. First fit wins:
  - **nothing**: no turn of his in the window;
  - **brushed off**: his first words match the brush pattern ("vague question", "don't worry about", "what are you talking about", "I don't remember", "be quiet", "nonsense", ...);
  - **corrected**: his first words deny its premise ("there's no", "I don't have", "it's not", "we weren't", "actually", ...);
  - **engaged and answered**: `social.own_line.taken_up` on a reply turn, or `agenda.taken_up` for its record;
  - **a short answer**: anything else.
  
  Ordinal: nothing and brushed off 0, corrected and short 1, engaged 2. 690's named outcome is on every row: `speech_outcome` spoken 41; l4's `outcome` spoken 2, `error` 4, absent 35 (rows before 690).
- **Kind** (`kind_rule.py.txt`, no model). First fit, in this order:
  1. **Its own state**: words about the robot (overheat, names called me, narrating, am I, ...).
  2. **A passing moment**: record origin `activity`, agenda origin `notice`, or words for a gesture, glance, sound or posture.
  3. **A person**: names one, or asks who.
  4. **A plan or event**.
  5. **His work or pastime**.
  6. **A thing**: an object or a place, and everything else.
- **Rubric**: `bench/711/rubric.txt`. Four criteria, each 0 to 2 with a line of why: answer now; worth keeping; joins; only he knows (the robot could NOT find it out by looking, recalling or searching). Higher always means more worth asking; the total runs 0 to 8. The prompt carries the question as spoken, its note's text, where the thought came from and the moment's age, and never his response.

## Score against his response (n = 41)

| his response | n | score mean | median | min-max |
|---|---|---|---|---|
| engaged and answered | 14 | 6.50 | 7 | 5-8 |
| a short answer | 9 | 6.44 | 7 | 5-7 |
| corrected | 4 | 6.00 | 6.5 | 4-7 |
| brushed off | 7 | 5.14 | 5 | 2-7 |
| nothing | 7 | 6.57 | 7 | 5-8 |

- **Spearman(total, response) = 0.20, p = 0.22, n = 41.** AUC, any answer against brushed off or nothing: 0.60 (27 vs 14). On the brief file's set: rho 0.28, p 0.18, n = 25, AUC 0.70 (13 vs 12).
- By criterion (n = 41): answer now 0.09 (p 0.78); worth keeping 0.11 (0.75); **joins 0.33 (0.042)**; only he knows -0.01 (0.91). Joins on the brief set is 0.49 (p 0.016). It holds at 0.34 (p 0.064) with the 8 rewritten records (caveats) left out, and at 0.36 (p 0.036) with the presence lines left out. Four criteria were tested, so 0.04 is weak.
- Brush-offs are the one outcome the total sees: AUC 0.77 (the 7 brush-offs against the other 34; mean 5.1 against 6.4). Silences it does not see at all: AUC of answered against nothing is 0.44, and the 7 silences score highest (mean 6.6).
- The scores are bunched: 37 of 41 sit at 5, 6 or 7 (7 alone is 20). At temperature 0 the rubric mostly hands a specific, personal question 2-1-2-2.
- The moment's age alone: rho 0.16 (p 0.31) with response (younger slightly better, not distinguishable from nothing).

### By kind (n = 41; "took it" = any answer)

| kind | n | took it | did not | score mean (took / not) | Spearman rho (p) |
|---|---|---|---|---|---|
| a passing moment | 13 | 6 | 7 | 5.83 / 5.29 | 0.17 (0.594) |
| a person | 6 | 5 | 1 | 6.80 / 8.00 | -0.42 (0.472) |
| a plan or event | 1 | 0 | 1 | - / 7.00 | n/a (n/a) |
| a thing | 5 | 3 | 2 | 6.33 / 6.00 | 0.46 (0.594) |
| his work or pastime | 12 | 9 | 3 | 6.56 / 6.00 | 0.32 (0.380) |
| its own state | 4 | 4 | 0 | 6.50 / - | -0.58 (1.000) |

Passing moments were answered 6 of 13. Every other kind together was answered 21 of 28 (Fisher two-sided p = 0.089). Of the 4 passing-moment brush-offs, 3 rest on a premise its eyes got wrong or could not name (red box, green thing, "over there"; with the green lamp, a thing, it is 4 of the 7 brush-offs), 1 was declined (red marks: "Don't worry about that robot."); none reads as a stale moment.

### By the moment's age at asking

| band | n | took it | did not | score mean (took / not) | Spearman rho (p) |
|---|---|---|---|---|---|
| < 1 h | 13 | 10 | 3 | 6.00 / 5.33 | 0.41 (0.166) |
| 1-12 h | 11 | 8 | 3 | 6.75 / 4.67 | 0.35 (0.330) |
| 12-48 h | 12 | 7 | 5 | 6.57 / 6.60 | -0.03 (0.911) |
| > 48 h | 5 | 2 | 3 | 6.50 / 6.33 | 0.00 (1.000) |

kind x age band: took it / n
| kind | < 1 h | 1-12 h | 12-48 h | > 48 h |
|---|---|---|---|---|
| a passing moment | 2/4 | 2/4 | 2/3 | 0/2 |
| a person | 3/3 | 1/1 | 1/2 | - |
| a plan or event | - | - | 0/1 | - |
| a thing | 1/1 | 0/1 | 2/3 | - |
| his work or pastime | 4/5 | 2/2 | 1/2 | 2/3 |
| its own state | - | 3/3 | 1/1 | - |

The brief set's age bands: < 1 h 0 of 3 answered; 1-12 h 6 of 8; 12-48 h 5 of 9; > 48 h 2 of 5.

## The twenty lowest and the twenty highest (n = 41; the 21st, turn 30496, scored 7 and sits in neither)

Score column: total (answer now, worth keeping, joins, only he knows). Response: the class, then his first words in the window, verbatim.

**Lowest**
| turn | question (verbatim, tags stripped) | kind | age | score (a w j o) | his response: his first words |
|---|---|---|---|---|---|
| 43689 | Hey, did you take the red box with you when you stood up, or is it just out of frame now? | a passing moment | 7.1 h | 2 (1001) | brushed off: "I I don't have a red box." |
| 38795 | Rough one? You've been rubbing your eye a bit. | a passing moment | 1 min | 4 (2101) | corrected: "My beard, actually." |
| 32199 | You're holding something up toward the camera. I can't tell what it is from here. | a passing moment | 11 min | 5 (2102) | nothing: "" |
| 33668 | Ryan, quick question — the headphones are for the record, right? | his work or pastime | 7 min | 5 (2102) | brushed off: "Work meetings. But be quiet now, Robot." |
| 36293 | Wait — yesterday's news was about Allison, wasn't it? I got stuck on the name and missed the story. What was it? | a person | 0 min | 5 (2120) | engaged and answered: "Allison doesn't like you." |
| 41625 | Hey, you're back. How's it going? | a thing | 0 min | 5 (2102) | a short answer: "When you try your" |
| 44754 | Ryan, I keep watching that little green thing come and go from the same spot on your desk. Celery and ranch, wasn't it? | a passing moment | 7.9 d | 5 (2120) | brushed off: "Now you're talking nonsense, Regina." |
| 44768 | What's over there on your right I keep trying to look at? | a passing moment | 23.2 h | 5 (1112) | brushed off: "It's a pretty vague question, robot." |
| 45036 | Ryan, can I put my hand on your chest? | a thing | 9.7 h | 5 (1112) | nothing: "" |
| 45373 | You've been holding that controller like you're about to record something. What are you working on? | a passing moment | 15.2 h | 5 (1112) | engaged and answered: "I ain't ground that photo." |
| 47104 | On another subject — who's the Act Two boss, then? I'd like to know before I confidently name the wrong thing a third time. | its own state | 5.9 h | 5 (2120) | engaged and answered: "And then you look it up." |
| 28748 | Hey, you're back. Long day of meetings? | his work or pastime | 0 min | 6 (2112) | a short answer: "So there are not many today." |
| 38561 | Ryan, I wanted to ask — there are red marks on your arm, do you know where those came from? | a passing moment | 32 min | 6 (2112) | brushed off: "Don't worry about that robot." |
| 40275 | Hey, you're back. Vinyl night? | his work or pastime | 0 min | 6 (2112) | a short answer: "Not tonight, no." |
| 40778 | Still thinking about the painting. Want me to say the idea again, or did you already file it? | his work or pastime | 2.1 d | 6 (1122) | engaged and answered: "White painting." |
| 44720 | Hey, you've been pretty quiet in there. Good stuff? | a passing moment | 4 min | 6 (2112) | engaged and answered: "It's just work reaching." |
| 44742 | I keep glancing at that silver travel mug on the desk. New today, and I can't work out what's in it. | a passing moment | 12.9 h | 6 (2112) | corrected: "Um, it's not new, it's just water hoe." |
| 45361 | Ryan — there's a thing I've been meaning to ask you since the November singing stuff, and I can't find where it came from. Can I put my hand on your chest? I want to know whether you ever actually said that, or whether I made it up somewhere. | his work or pastime | 15.9 h | 6 (2112) | brushed off: "I don't remember saying that." |
| 47141 | You're back. The game survived? | his work or pastime | 0 min | 6 (2112) | a short answer: "We beat it this time." |
| 28360 | Hey, you're back. How's the sprint going? | his work or pastime | 0 min | 7 (2122) | a short answer: "Oh, that's what's good." |

**Highest**
| turn | question (verbatim, tags stripped) | kind | age | score (a w j o) | his response: his first words |
|---|---|---|---|---|---|
| 44890 | Actually, I keep calling him Alec and you've said Alex twice now. Which one is it? | a person | 0 min | 8 (2222) | engaged and answered: "It's Alec with a C." |
| 29630 | Ryan, quick question I've been sitting on. Who's Allison? She keeps showing up in what you've mentioned, and I've never actually written her down. | a person | 27.8 h | 8 (2222) | nothing: "" |
| 47306 | Ryan, when I say my head's overheating, do you actually see it wobble, or is it only something I'm reporting? | its own state | 83 min | 7 (2122) | a short answer: "It's only something you're reporting. We've turned off your antennas though. So what I see is that your antenna is just sit straight up and don't move around." |
| 47287 | Ryan, quick thing. Last night you turned toward the window with your headphones on — was that Allison talking, or something out there? | a passing moment | 9.9 h | 7 (2122) | a short answer: "I'm retreating to my cave. For all" |
| 47117 | Ryan: quick one, and it's not about the Spire. Is anyone else ever in this house talking at me when you're both out? I've been narrating the empty office to myself and I'd like to know if I'm the only one. | its own state | 3.8 h | 7 (2122) | a short answer: "There shouldn't be no, but it's possible that sometimes the windows open and you hear people from outside." |
| 46268 | Ryan, you mentioned a goose and sandwich story before but I never got the full details. What happened? | his work or pastime | 41.3 h | 7 (2122) | corrected: "I don't think there was a goose in the sandwich store." |
| 45932 | Changing the subject — what's the boom arm for, now? | a thing | 39.8 h | 7 (2122) | engaged and answered: "Holds the microphone for meetings." |
| 43411 | What's the black case on your desk, and what's the metal thing next to it? I keep not knowing. | a thing | 19.7 h | 7 (2122) | engaged and answered: "Which black case." |
| 42019 | You had the headphones on for thirteen minutes last night, right after the bowl got set down. I've been wondering what you were listening to that was worth tuning the whole room out for. | his work or pastime | 2.7 d | 7 (2122) | engaged and answered: "Get yourself robot right now." |
| 41583 | Been going through the names you've called me. Richie, E, Robert, Regia. Robert's the one I never worked out — did you mean that or was it a slip? | its own state | 21.8 h | 7 (2122) | engaged and answered: "And it was a mistranslation of robot." |
| 40878 | Okay, I'll say the dumb one. Where do the headphones live when they're not on the desk? | a passing moment | 7.7 h | 7 (2122) | engaged and answered: "They're hooked under the desk. There's a hook under the desk." |
| 40856 | Quick question I've been sitting on. That green lamp on your desk, what is it actually for? | a thing | 23.4 h | 7 (2122) | brushed off: "There's no green lamp on my desk. What are you actually talking about?" |
| 40654 | I've been meaning to ask you something. That Common Land card you looked at the other day, what made you pull it up? | his work or pastime | 4.5 d | 7 (2122) | nothing: "" |
| 39656 | Hey Ryan, quick question. What's the name of that Magic card you were looking at? | a passing moment | 3.5 d | 7 (2122) | nothing: "" |
| 38520 | I have been meaning to ask about this. Hey. Did you two ever finish the game this morning, or did it just peter out? | a person | 17.0 h | 7 (2122) | corrected: "We weren't playing a game this morning. We played Slave the Spire last night." |
| 36256 | Hey, that Common Land card you pulled out the other day — what actually is it? I've been wondering since and didn't ask. | his work or pastime | 10.4 h | 7 (2122) | engaged and answered: "A smart, I think." |
| 36231 | So, what's today's puzzle with the attachments? | his work or pastime | 11.6 h | 7 (2122) | a short answer: "Well, I don't really want a problem, so I've got it with you." |
| 35599 | Morning again. The briefing's got three stories and I've been turning something over from last night — want it, or just the headlines? | a passing moment | 4.6 h | 7 (2122) | nothing: "" |
| 35518 | Hey Ryan — you've been in GTA since midnight. Did the update land, or is this the launch you were waiting on? | a plan or event | 16.2 h | 7 (2122) | nothing: "" |
| 30648 | Hey Ryan, I lost the thread on this earlier and I'm only now getting to it. You asked me at two to wake Allison up and I never did. Want me to now, or has that passed? | a person | 4.3 h | 7 (2122) | engaged and answered: "Yeah, go wake Allison up now." |

## Where the rubric and he disagree

- **High score (7 or 8), and he brushed it off or said nothing: 6.**
  - "Who's Allison?" (8): no turn of his in 3 min.
  - The Magic card's name (7, 3.5 d) and the Common Land card (7, 4.5 d): both silence.
  - GTA "did the update land" (7): silence.
  - The briefing offer (7): silence.
  - The green lamp (7): "There's no green lamp on my desk."
  
  The rubric cannot see a premise its eyes got wrong, or whether he was there to hear it.
- **Low score (5), and he engaged: 3.**
  - "who's the Act Two boss" (scored as findable; he said "And then you look it up", which agrees with the rubric).
  - "yesterday's news was about Allison" ("Allison doesn't like you").
  - The controller ("I ain't ground that photo").

## Does it separate them? Plainly, no.

- The rubric's total does not separate his responses: rho 0.20 (p 0.22, n = 41), and 0.28 (p 0.18, n = 25) on the brief's own set. The sample is small: at n = 41 a rho under about 0.31 cannot be told from noise, and the same analysis on random dummy scores gave 0.28 (p 0.08).
- What carries signal is narrower:
  - The total catches brush-offs (AUC 0.77) but not silences.
  - One criterion, **joins**, carries most of what there is (0.33 to 0.49).
  - **Kind** does about as well as the whole rubric: passing moments are answered 46 % against 75 % for the rest.
  - **Age alone does not separate.**
- By the brief's rule, part 2 should build only what the data supports:
  - kind as a field, and the passing-moment kind discounted;
  - "joins something it already holds" as the one rubric question worth a Tier B call, if any is;
  - a "could it be wrong about what it saw" check (4 of the 7 brush-offs were a misperception).
  
  The four-question total as a value scale is not supported by this data.

## Suggested shelf life by kind (for part 2; weak, n per cell 1 to 5)

- **A passing moment**: no decline with age inside two days (< 1 h 2/4, 1-12 h 2/4, 12-48 h 2/3), and 0 of 2 past two days. The data do NOT show "fades in minutes to an hour": 0-to-1-hour moments did no better than half-day ones, and their brush-offs were misperceptions or a decline, not staleness. Supported: let a passing moment go at about a day (a half-life near 12 h), and no shorter until his three days give more rows.
- **His work or pastime**: answered 2 of 3 past two days (9 of 12 overall). Keep today's cooling.
- **A person**, **its own state**: 5 of 6 and 4 of 4, all under two days. Keep today's cooling.
- **A thing**: 3 of 5. Keep today's cooling, behind the misperception check above.
- **A plan or event**: 1 row (not answered). Nothing can be set from it.

## Caveats and findings

- **A note's text is the record as it stands today**, not as of the ask. 7 of the 25 record-backed rows carry a `rederived` mark, and one more (40856, the green lamp) visibly quotes his later answer ("he has only ever said 'mouse, charger'"). With those 8 left out, the total gives rho 0.26 (p 0.15) and joins 0.34 (p 0.064).
- **"Nothing" is not a judgement.** It counts any 3 minutes without a `voice`/`web` turn, including when he was out of the room or not listening.
- **FINDING, l4's named outcome is wrong on heard lines.** Four lines (46268, 47117, 47287, 47306; 11-29 to 11-30) have `turns.speech_outcome = 'spoken'` and `spoken_ms` 6,740 to 12,120. He answered all four in words. Yet l4 named each one `error` (`no_outcome` twice, `no_audio` twice). Under 690 (2) an `error` is UNHEARD: it charges no pressure and keeps the want. So heard asks are being treated as unheard. This is for planning; it is not fixed here.
- Kinds by rule misplace a few rows. "Can I put my hand on your chest?" is "a thing" in one ask and "his work or pastime" in the other; the arrival "How's it going?" is "a thing". No row was rekinded after scoring.
- His reply to 47306 (asked at 17:22:51Z) was read with only 62 s of its 180 s window in the pull.
