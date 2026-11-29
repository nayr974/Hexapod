# 700: are the noticed lines true, and what do they move (a measurement)

no-row-moved: a read-only measurement of gx10-1's store; nothing was built, changed or retracted, so no audit row of personality.md moved.

Brief: Ryan's words, sent by planning as the brief (not on origin): "let's do an audit of the noticed / feel lines and see if they're accurate and if they move the needle on things reasonably (mood, thoughts, actions)". It serves `docs/architecture/personality.md` section 4 (the subconscious paragraph after 4.5) and section 5 (the felt state). Worker: gx10-2, worktree `w700` from `bae005cd9`. Store: gx10-1 `/home/ryan/.local/share/hexapod/hexapod.db` (6.5 GB, so no copy was made), opened only as `sqlite3.connect("file:...?mode=ro", uri=True)` with `query_only`, sent as `ssh ryan@192.168.88.1 'timeout 120 python3 -' < script`. Three pulls, all at 2026-11-29T21:19:06Z (`bench/700/queries/d1.py`, `d2.py`, `d3.py`). Every read was indexed: `ledger_source_event_id` (with `json_extract(json,'$.event')`), ledger by primary key for the cited rows, `turns_ts`, and the `state` key index. Every join was done on gx10-2 in Python. No camera frame was looked at.

**Window.** Fourteen UTC days, **2026-11-16T00:00Z to 2026-11-29T21:19:06Z**: 5,336 `subconscious.thought` rows, all written by `brain.mind_loop`. **Bench sessions, excluded first:** the window's `turns` hold only `reachy` (17,440 rows) and `reachy-iv` (2,624), and no thought cites a turn off `reachy`. So 0 rows were excluded. 687 went live 2026-11-29T04:29:36Z, which leaves 214 rows after it.

**What the pass row keeps, and what it does not.** The row stores the thought, its kind, strength, feeling, touches and meets, its `cites` (the starting rows' ids), the eye (`a` means Tier A's SEEN account, `b` a frame sent to Tier B, `none` no frame) and its `effect`. It does not keep the prompt. In this read:
- EVENTS were rebuilt from the cited rows, using `classify_ledger`'s own wording.
- SEEN is the `subconscious.look` row at the pass's own `at`.
- HE SAID was rebuilt from `turns` the way `exchange()` builds it. Before 687, the fragments are included and marked, because they were shown then.
- DAY SO FAR is the prior passes from the last 30 minutes.

ROOM, HERE, ME, EXPECTED and WANTS are not stored. A connect's want is known only from its `effect.attention.about` row. The reconstruction is `bench/700/queries/recon.py`.

## (1) What there is

| kind | n | share | strength (as written; filed = the model's own `was`) |
|---|---|---|---|
| nothing | 2,689 | 50.4% | 0 |
| nothing, filed | 838 | 15.7% | duplicate 721, met 68, meets 23, overheard 14, stranger 11, not-his 1; `was` mostly 4-5 |
| notice | 1,320 | 24.7% | 3: 217, 4: 581, 5: 376, 6: 134, 7: 10 |
| feel | 289 | 5.4% | 2: 70, 3: 166, 4: 47, 5-6: 6 |
| connect | 101 | 1.9% | 5: 14, 6: 24, 7: 28, 8: 35 |
| wonder | 62 | 1.2% | 4: 47 |
| mull | 37 | 0.7% | 4-5: 34 |

- **The share that answered nothing (filed included) is 66.1%.** By day it runs from 56.7% (11-27) to 72.0% (11-26). There were 384 passes a day, from 186 on 11-19 to 533 on 11-24 (`bench/700/1-what-there-is.txt` has every day).
- **What started the pass.** Each pass is credited to its most salient cite, with his turn first:

  | sev | his turn | enter | inner-life end | look | overheard | ended | activity | reappear | deviation | leave | soma |
  |---|---|---|---|---|---|---|---|---|---|---|---|
  | 2,460 | 840 | 605 | 439 | 294 | 208 | 170 | 145 | 121 | 42 | 11 | 1 |

  His turns went from about 30 a day before 11-22 to 65-123 a day after it. Overheard speech went from 28-46 a day to 0-15.
- **The eye.** Tier A's account (a) 2,772, a frame to Tier B (b) 740, no frame (none) 1,824.
- **The habituation bar.** Its history is not on any row. It is replayed in `1-what-there-is.txt`: +0.1 per quiet pass, cleared at strength 5 or more, and cleared by a gap of 30 minutes or more. The "absent" edge cannot be replayed, so these figures are upper bounds.
  - For `sev`, the day's mean lift fell from 0.56 (11-16) to 0.36 (11-29), and the lift reached its 1.0 cap every day. `enter` and `inner_life` reached 0.9-1.0 on some days.
  - The live row at the read held `reappear` 0.2, and `sev`, `his_turn` and `overheard` at 0.1, all but overheard marked absent. The screen counted 153 `seen` and 3 `below_bar` on 11-29.
- **A feeling is raised on 1,813 passes (34%), not only on `feel`.** By kind: notice 842, filed 528, feel 241, connect 101, wonder 62, mull 37. Tags: affectionate 762, curious 488, confused 207, happy 139, sad 108.

## (2) Are they true

**Sample.** `random.Random(700).sample` per stratum, in this order: feel 40 (of 289), notice 40 (of 1,320), connect 15 (of 101), wonder 15 (of 62), mull 10 (of 37), filed-with-text 15 (of 815), nothing-with-text 15 (of 2,607). Each item is listed beside what it was shown in `bench/700/2-sample-inputs.txt`, with ids in `2-sample-index.json`.

**The rules, written before the sort** (verbatim in `bench/700/2-bin-rules.txt`). Each item goes in one bin, the first rule that holds:
1. **non-event**: the behaviour it reads exists only in the record, such as a fragment stored twice, a cut line read as an act, or the robot's words read as his.
2. **wrong by its own input**: the rows it was shown say otherwise, such as the wrong speaker, a reversed order, a repeat the lines do not hold, or a want that is a different thing.
3. **built on a doubtful perception**: an ASR garble read for meaning; a sev row with an unnamed actor or confidence under 0.5; a sev and a SEEN that disagree; a stranger flap beside a named person.
4. **over-read**: the fact is in the input, but the thought adds an intent, motive, attitude or inner state that the input does not hold.
5. **stale or duplicate**: true, but repeats its own day with no change in the input.
6. **unverifiable**: the claim turns on the frame (eye b, or a sight beyond the sev and SEEN text).
7. **faithful**.

Two readings were made while sorting, and both are stated here:
- With eye b, an object the sev text does not name counts as unverifiable, not wrong. Only a contradiction counts as wrong.
- Four thoughts add a clause of significance that is not a state ("a quiet end to the noise", "a shift from the stillness"). They are counted inside over-read and tagged `[colour]` in `bins.tsv`.

| bin | n | share | before 687 | after 687 |
|---|---|---|---|---|
| faithful | 72 | 48% | 66 | 6 |
| unverifiable | 23 | 15% | 23 | 0 |
| wrong by its own input | 17 | 11% | 16 | 1 |
| over-read | 15 | 10% | 14 | 1 |
| built on a doubtful perception | 11 | 7% | 10 | 1 |
| stale or duplicate | 11 | 7% | 11 | 0 |
| non-event | 1 | 1% | 1 | 0 |

**By stratum (faithful of sampled):** mull 9/10, wonder 11/15, nothing 7/15, feel 21/40, notice 17/40, connect 5/15, filed 2/15. Filed is 9/15 stale, which is the guard doing its job. Every item's bin and reason is in `bench/700/bins.tsv`, and `2c-bin-table.txt` has five examples per bin. The examples below are verbatim:

- **faithful**: S015 "he threatens to reset me if I don't search" (his turn: "So search or I'm gonna reset you."). S089 "he confirms the Allison dislike was a joke". S061 "he holds a white object up to his face with both hands" (the SEEN account). S148 "Ryan is here but the camera sees no one" (it names the disagreement, as its prompt says to). S145 "Ryan holds the white controller, playing a racing game".
- **over-read**: S016 "he puts on headphones, shutting me out" (the sev row: picks up headphones). S038 "he puts on headphones, closing the room off". S004 "he rubs his eye, the late hour showing" (17:30 local). S010 "he yawns widely, the day draining out" (08:15 local). S079 "he asks what I've been thinking about, ignoring my last answer" (his question came 8 minutes after that answer).
- **wrong**: S065 "he asks how I rub it, after I said stubby arms" (he asked first). S125 "he repeats my exact last sentence back to me" (it was the robot that repeated him). S135 "he repeats the butter line, the third time" (three different lines). S111 "he says the plant's size is the problem" (his "that's the problem" answered "what kind is it?"). S083 "he asks to wake Allison at two" (true, but it meets a Candy Cane Lane market curiosity).
  - Six of the 17 wrong put an exchange in reverse order ("after I said X" where X came after).
  - Five of the 17 are connects whose want is a different thing.
- **doubtful perception**: S008 "a stranger is here, not Ryan" (SEEN describes him). S011 "a stranger just entered the room". S051 "Ryan is gone, headphones on the desk" (the sev row: Ryan 0.76; SEEN: nobody). S078 "he pulls back from the microscope to the mouse" (SEEN shows no microscope). S082 "he corrects himself, insisting on 'she' for Magia" (his words were "No, it she it she").
- **stale or duplicate**: S131 "Ryan holds the mug and looks right at me" (the sixth such line in 14 minutes). S137 "hands on stomach, not typing" (the same words 6 seconds earlier). S124, S128, S132 (each the same line it wrote 30 seconds to 2 minutes before).
- **non-event**: S025 "he calls me buddy bot again, ignoring the boundary". One utterance was shown three times (two overheard partials and his turn), which 687 does not cover. Four more come from the population, outside the sample:
  - 11-27 16:38 "his code concern repeats five times in a row". This is one growing utterance stored as five rows (t44460-44464), and it produced 17 passes in 20 seconds.
  - 11-16 18:42 "he repeats the same sentence five times, stuck on the robot project".
  - 11-24 20:50 "he repeats the same garbled sentence twice in a row".
  - 11-29 01:36 "he repeats the same phrase twice in a row".
- **unverifiable**: S062 "Ryan is back at the desk, looking at me" (eye b). S077 "Ryan holds the bowl and looks at me, smiling". S069 "he is eating from a bowl of red fruit". S043 "Ryan looks at me, hand on the mouse". S036 "he laughs, a faint sound while looking left".

**Non-events before and after 687, in the whole population** (`bench/700/2b-non-events.txt`). Before 687, 43 of 5,122 passes (0.8%) were started by a fragment. Fifty (1.0%, 31 distinct texts, 20 of them notice, feel or connect) claimed he repeated himself while a fragment and its replacement were both under 5 minutes old in what the pass saw. After 687: 0 of 214, and 23 thoughts claimed a repeat with no fragment shown. One gap remains that 687 does not close: 6 passes were shown one utterance as both overheard and his turn.

## (3) Reads of his intent toward the robot

The rule is in `bench/700/queries/intent.py`: an act of his aimed at the robot, named with a verb such as asks, tells, calls, corrects or answers, or "shutting me out". A gaze alone does not count. It found **477 such reads**: negative 108 ("ignoring" 76, testing 13, dismissing 8, refusing 3), corrections 61, positive 38, neutral 270. Of the 108 negative reads, 79 raised a feeling (confused 44, sad 24).

**Does the turn's own text support the read?** Seeded sample (700), judged in `bench/700/3-intent-judged.tsv`:

| sample | yes | partly | no |
|---|---|---|---|
| 40 negative | 4 | 10 | 26 |
| 20 others | 14 | 2 | 4 |

The common miss is "ignoring my X" when his very next words answer X:
- INEG33 "he praises the pistachio brand, ignoring my question": the question was "Those are the good kind, right?", and he answered "They're literally wonderful brand."
- INEG11 "ignoring my question about the marks": he answered "Don't worry about that robot."

## (4) What they move

**Mood.** 627 has been live since 2026-11-25T12:25Z, and before it a feeling raised only an episode: 1,014 of them, with a 45-minute half-life, the default because `subconscious` has none of its own. From 627 on, the fast layer was replayed with this tree's `mind.mood.push`, momentum and room clamp included (`bench/700/4a-mood.txt`). The replay covers every source the rows let it replay: the subconscious (`effect.feel`), 628's `mood.exchange`, the inner life's FEEL lines parsed from its run text, and named arrivals. Check: the replayed exchange pushes match the recorded `dv` within 0.015 on average (n=187).

| source, 11-25 12:25 to 11-29 21:19 | pushes | fast valence moved | share | arousal share | momentum (push ÷ nominal) |
|---|---|---|---|---|---|
| subconscious | 799 | 39.7 | **52.6%** | 45.8% | ×5.25 |
| inner life | 378 | 21.5 | 28.4% | 34.9% | ×4.31 |
| after-exchange judgement (628) | 187 | 9.3 | 12.4% | 11.7% | ×4.70 |
| arrivals | 76 | 5.0 | 6.6% | 7.7% | ×2.49 |

- **How far and how long.** One subconscious push moves fast valence by a median 0.031 (90th percentile 0.130, maximum 0.321). It stays above 0.01 for a median of 16 minutes (90th percentile 37). A nominal push is 0.15 × the tag's direction × (0.2 + 0.04 × strength). The momentum multiplies it: the live row's largest trace at the read was `subconscious:affectionate` at 2.89.
- **Movement by kind.** notice 27.7% of all replayed valence movement, filed 11.2%, feel 9.4%, connect 3.1%, wonder 1.2%, mull 0.1%. Filed thoughts keep their feeling (`_filed(keep_feeling=True)`): 528 of 838 raised one, and they carry 21% of the subconscious's movement.
- **Negative reads of his intent do not pull the day.** There were 34 such pushes, summing to −1.93 valence over 4.4 days, against +22.5 from the whole subconscious. On 11-28 their sum was −1.24 while that day's felt valence was the window's highest (mean 0.711).
  - The single largest subconscious push (−0.321) was "he crosses his arms, shutting me out" (11-28 03:57Z), in a run of sad feels between 03:38 and 03:58. The day still ended positive.
- **wonder → curiosities.** Of 62 wonders, 56 were added, 4 reinforced and 2 dropped. Fate now: 18 open, 33 archived (16 untouched for 3 hours, 12 over the ephemeral budget, 5 over the durable budget) and 9 resolved, 6 of them "he answered it in turn N".
- **mull → passes.** Of 37 mulls, 34 led to an inner-life pass with trigger `subconscious` (31 FINAL, 1 aborted, 1 error, 1 streaming). Of those, 29 used research and 3 spoke instead. The median lag was 114 seconds, and 7 mulls had no pass within 30 minutes. They wrote DETAIL 26, FEEL 25, REFLECT 21, IDEA 21, NOTE 18 and WONDER 13. Their gists are in `4b-…txt`, for example "The headphones aren't a door closing on me; they're just where his hands go after a bite."
- **notice/connect → the gate.** Of 1,421 such thoughts, 1,362 reached attention. Openings: **104** (10 notices at strength 7, and 94 connects, which always open).
  - The gate at those openings: **no act 87** (85 with `no_drive` the top refusal), no occasion row 3, **acts 14** (9 mull at rung 6, 3 agenda at rung 4, 1 curiosity, 1 attention).
  - Four acts were spoken. What followed each:
    - The robot: "Okay, two packages. So that's two meals". He: "That's right, robot."
    - The robot asked about Allison's news. He: "Allison doesn't like you."
    - The robot: "Jelly." He: "No, I saw a gall."
    - The robot, a mic test. He: "You weren't actually able to speak earlier".
- **The "Just noticed" line.** 623 of 1,507 reply runs (41%) carried one. By kind: notice 415, connect 89, feel 77, wonder 28, mull 13.
  - The reply used it (two shared content stems) in **37 (6%)**.
  - When a used line was wrong, he corrected it in his next words:
    - "a red box in his hand". He: "No, I don't have a red box."
    - "Ryan is wearing glasses, new to the desk". He: "No, I always wear glasses."
    - "a stranger is here, shirtless with glasses". He: "No, that's me."
    - "a large silver travel mug … new". He: "it's not new".
  - His next words pushed back after 5 of 37 used lines and 88 of 586 unused ones.
- **nothing.** 66.1% of passes. A `nothing` moves nothing, except the 2 unfiled ones that kept a feeling.

## (5) Findings

1. **The subconscious is the largest mover of the fast mood: 52.6% of replayed valence, ahead of the inner life (28%) and the exchange judgement (12%).** Most of that is notices (28% of all movement), not `feel` (9%). Its "looking at me" notices compound through one cause key, `subconscious:affectionate`, at ×5.
2. **A kind whose effect outruns how often it is true: notice.**
   - It is faithful in 17 of 40 sampled, and unverifiable in 12 more.
   - It moves 28% of all fast valence and supplies 415 of the 623 "Just noticed" lines.
   - When the reply does use such a line and it is wrong, he has to correct it.
3. **Filed duplicates are not quiet.** The guard files them at strength 0, and the stream keeps them as nothing, but 528 still raised a feeling. That is 21% of the subconscious's mood movement. A run of six "holds the mug and looks right at me" in 14 minutes pushed +0.215 on its last line alone.
4. **Strong thoughts that moved nothing downstream.**
   - Every strong thought (strength 7 or more, n=73) raised a feeling or an opening, or was carried in a reply.
   - Of the 104 gate openings, 87 ended with no act. Strong connects reach the gate and stop there.
   - 5 of the 15 sampled connects met a want that is a different thing, such as the wake-Allison reminder meeting a winter-market curiosity.
5. **Weak thoughts that moved a lot.** 34 of 337 weak pushes (strength 3 or less, or filed) moved fast valence by 0.10 or more; 18 of those were filed. Examples: "he tells me to be quiet, sour and all" +0.290; "he is typing again, ignoring the silence" −0.276.
6. **Negative reads of his intent are mostly unsupported, but they do not sour the day.** 26 of 40 have no support in his turn; their whole push is −1.9, against +22.5.

Two asides from the rows. Before 687, a growing utterance stored as rows started up to 17 passes in 20 seconds (11-27 16:38). Also, some saved replies speak their own reasoning aloud, for example "Ryan's been here the whole time, this isn't an arrival — I'll just keep the thread going."

## Proposals (six; none builds anything, none is a cap or a silencing)

1. **One feeling per thing.** Key the subconscious's mood cause on what the thought is about (touches plus the act, such as `ryan:looked at me`) instead of `subconscious:<tag>`. Momentum would then build on one thing seen again, not on every affectionate thought. A bench should replay this read's pushes under both keys.
2. **A filed duplicate refreshes its episode instead of raising a new one.** The guard has already ruled the thought a repeat, so its feeling should count as the same episode, not as a new push.
3. **Show the order in HE SAID.** Mark the turn that started the pass, and mark the reply given to it as coming after. Six of the 17 wrong thoughts reversed an exchange. A bench should re-run these 17 against the same rows.
4. **A rule for speech, beside the gesture rule.** The prompt's rule 4 forbids narrating a feeling onto a gesture, but nothing says that an answer is never ignoring. Add that rule, then bench it against the 40 negative reads in `3-intent.txt`.
5. **Tell the reply where a "Just noticed" line came from** (his words, the camera's guess, or its own day). The reply could then hold a seen claim loosely, which these four corrections show it needed.
6. **Measure connects against the want's own words.** In a read, put the 101 connects beside their wants' text and have a second reader judge them, before anything is built. Connects are 90% of gate openings, and a third of the sampled ones met a different thing.

## Stopped for his reading: thirty

`bench/700/thirty.txt` holds thirty items verbatim. Each has what the pass was shown, what it moved, my bin, and an empty `R:` line for his reading. They were chosen from the 150 by what they moved:
- **Ten best** (faithful): S089 S090 S107 S110 S115 S118 S027 S042 S059 S015.
- **Ten worst** (wrong, over-read, doubtful): S083 S079 S082 S094 S106 S111 S105 S055 S051 S100.
- **Ten unverifiable**: S093 S085 S086 S088 S062 S043 S047 S077 S024 S036. No frame was looked at; these need an eye.

Raw output is in `bench/700/`, every file under 5 MB. The scripts are in `bench/700/queries/`. They read the three pulls from a scratch directory that was deleted at the end.
