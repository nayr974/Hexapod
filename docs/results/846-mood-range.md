# 846: the mood's range over 14 days (a read; nothing built)

Ryan: "it seems mostly happy all the time". Read 2026-12-06 08:20-08:36Z, gx10-1 store `mode=ro`, code at `d38abac05`.
**Day boundary:** the note day, 04:00-04:00 America/Vancouver = 12:00Z-12:00Z (PST): `date(datetime(ts,'-12 hours'))`.
Window `ts >= 2026-11-22T12:00Z`: 11-22 to 11-24 are before 626/627 (landed 11-25 ~09Z); 12-05 is partial (56 ticks).
**Rows:** `ledger source='mood'`: `mood_history` (one per 15-min tick: felt `v`/`a`, `v_slow`, `v_fast`, grid `label`; no episodes, no line) and `mood.exchange` (one per appraisal).
Each `[tag]` names a query in `bench/846/queries.sql`; its rows are in `bench/846/output.txt` under the same tag.

## 1. Valence and arousal by day [Q1v] [Q1a] [Q1cap]

| day | n | v p10 | p50 | p90 | v>=0.95 | a p50 | a>=0.95 | a<=0.05 |
|---|---|---|---|---|---|---|---|---|
| 11-22 | 90 | 0.178 | 0.238 | 0.269 | 0.000 | 0.396 | 0.000 | 0.000 |
| 11-23 | 88 | 0.186 | 0.260 | 0.283 | 0.000 | 0.365 | 0.000 | 0.000 |
| 11-24 | 88 | 0.167 | 0.225 | 0.244 | 0.000 | 0.376 | 0.000 | 0.034 |
| 11-25 | 93 | 0.268 | 0.759 | 0.984 | 0.161 | 0.540 | 0.086 | 0.022 |
| 11-26 | 89 | 0.351 | 0.704 | 0.971 | 0.112 | 0.575 | 0.079 | 0.000 |
| 11-27 | 90 | 0.328 | 0.779 | 0.967 | 0.178 | 0.682 | 0.111 | 0.000 |
| 11-28 | 83 | 0.413 | 0.712 | 0.946 | 0.084 | 0.566 | 0.060 | 0.000 |
| 11-29 | 85 | 0.378 | 0.739 | 1.000 | 0.176 | 0.488 | 0.118 | 0.000 |
| 11-30 | 90 | 0.473 | 0.767 | 0.971 | 0.144 | 0.672 | 0.100 | 0.000 |
| 12-01 | 89 | 0.427 | 0.668 | 0.945 | 0.079 | 0.691 | 0.090 | 0.000 |
| 12-02 | 89 | 0.295 | 0.554 | 0.910 | 0.056 | 0.579 | 0.056 | 0.000 |
| 12-03 | 94 | 0.261 | 0.570 | 0.968 | 0.117 | 0.725 | 0.138 | 0.000 |
| 12-04 | 81 | 0.421 | 0.702 | 0.997 | 0.136 | 0.739 | 0.173 | 0.000 |
| 12-05 | 56 | 0.403 | 0.610 | 0.953 | 0.125 | 0.618 | 0.143 | 0.000 |

All deciles per day are in output.txt (`Q1v`, `Q1a`). Within 0.05 of the valence floor (-0.5): **0 of 1,205 ticks** on every day [Q1cap]; lowest tick in 14 days 0.098 (12-03) [Q1v].
Since 11-25 (939 ticks) [Q5bands]: v>=0.95 **12.5%**; v at or under the rest 0.28 **3.7%**; under the warm-band edge 0.15 **0.2%**. Before (266 ticks): 92.5% under rest, 0 over 0.34.
The felt mood is mostly the SLOW layer: mean `v_slow` 0.581, mean `v_fast` +0.098; fast min -0.532, max +0.656 [Q1all].
By local hour (11-25 on) [v_by_hour_pst]: mean v bottoms at **0.391 at 05h** and peaks 0.860 at 18h. It never gets back to 0.28 overnight; the slow layer rises in 06h-01h only [slow_up_by_hour].

## 2. The named mood by day [Q2label] [Q2k_all] [Q2k_day]

Three names exist: the grid `label` (console series, history rows), the prompt's line (`mood_line`: the dominant episode's tag if one is >=0.20, then "underneath, <feel_words>"), and the console overview's `suggested_emotion`. History rows keep only the grid label and v/a; the line's leading episode tag is not recorded, so its valence word is recomputed from v.
- Grid label, all 1,205 ticks: bright 40.2%, content 29.0%, mellow 15.4%, drowsy 13.1%, restless 1.9%, subdued/steady/alert 0.1% each; **irritable, sullen, angry, weary: 0** [Q2label_all].
  By day: bright is 0-2% on 11-22 to 11-24, then 42-64% every day (12-03: 63.8%) [Q2label]. bright/content/mellow are all the grid's "warm" band.
- Line word step k = round((v-0.28)/0.1) [Q2k_all]: k<0 (sour words) 9.6% overall; since 11-25 on 4 of 939 ticks [Q2k_day].
  k>=3 ("happy"/"warm" or above) is 41-77% of each day from 11-25 [Q2k_day]; k>=7 ("exhilarated"/"blissful", the top word) 12.6%.

## 3. Episodes by source and sign (what the rows record)

Exchange appraisals, 1,264 rows [Q3x_landed] [Q3x_tot]: nothing 724, liked 361, disliked 47, failed 132 (114 of them on 12-05) [Q3x_day].
| | n | mean strength | applied dv sum | nominal dv sum (0.06 x strength) | mean dv | 
|---|---|---|---|---|---|
| liked | 361 | 1.06 | +118.408 | +22.98 | +0.328 (max 3.654) |
| disliked | 47 | 1.28 | -5.081 | -3.60 | -0.108 (min -0.476) |
Liked: disliked = **7.7:1 by count, 23.3:1 by applied push**. Momentum multiplied likes by 5.2 and dislikes by 1.4. Feelings named [Q3x_feeling]: liked→happy 255, affectionate 40, excited 28; disliked→sad 25, confused 6, angry 4.
Ten most frequent liked causes [Q3x_top_liked] (who stripped): shared something it cares about 187 (mean dv +0.334), teased it 42, shared a good morning 24 (+0.533),
shared interest in coffee 11, thanked it 7, greeted it 7, confirmed action 6, shared coffee 5, woke it 4, talking with me 4 (+1.898). Disliked [Q3x_top_disliked]:
teased it 14 (-0.122), ignored its question 10 (-0.129); every other cause 1-2.
Subconscious feelings, 1,858 of 5,779 thoughts [Q3sub]: affectionate 724, curious 513, happy 226, focused 42, excited 23, surprised 8 (positive 1,536) vs confused 193, sad 100 (negative 293; angry 0).
Mean intensity 0.30-0.41 (0.2 + 0.04 x strength). Nominal fast push: **+55.24 vs -9.57** [Q3sub_nominal]. The multiplier applied is not recorded.
Other recorded sources: inner-life FEEL effects 1,126 over 1,965 passes, tags not recorded [Q3il]; engagement moves the mood hears: rise at >=0.5 695 (half a like each), miss 145 (half a dislike) [Q3eng];
wakes 61 rested (+0.04) vs 16 groggy (-0.035), from `grep -a -o "rest: woke [a-z]*"` over brain.log, .1 and `zgrep -a` over .2-.11.gz. Not recorded as rows: arrivals, objects, music, standing appraisals, curiosity and goal emotes.

## 4. The arithmetic that holds it up

- **Exchange:** 64% land nothing. A like of strength 1 pushes the fast layer +0.06 (`LIKE`), strength 2 +0.12; times `1 + |trace| + 0.25 x other same-sign traces`.
  The trace halves every 30 min (`HL_TRACE_MIN`); the fast layer halves every 10 min (valence) and 12 (arousal).
- **Slow layer:** decays to its baseline (`BASE_V` 0.28 + offsets; 0.3001 on the row at the read) at **240 min** (`HL_VALENCE_MIN`). Every `nudge` lands here through `soft_add`, which scales an upward step by (1-v)/(1-baseline).
  Writers: arrival +0.12, or +0.20 warm; curiosity resolve +0.15; goal done +0.20; music; objects +-0.18 x charge (live only since 829, 12-05 ~23Z).
  The state's last ten nudges at the read were 8 object (net +0.32) and 1 tick, 1 replay [nudge]. The day's lived total (`day_felt`, clamped to +-1) read **1.0 on every day 11-25 to 12-04** [dayfelt].
  The slow layer rose on 12-20 ticks a day, net upward steps 1.07-2.10 a day [slow_steps]. At slow 0.6 the decay is ~0.048/h, and one +0.15 resolve adds 0.086.
- **The cap:** felt = clamp(slow + fast, -0.5, 1.0), recomputed after every decay (`felt`, `publish_felt`). A push into the fast layer is held to the room the slow layer leaves (`_room_add`), so the fast value itself banks little: slow+fast > 1.0 on 34 of 938 ticks, mean excess 0.03, max 0.113 [Q4excess].
  **The trace banks it.** It grows by the push's full strength whether or not there was room, and it multiplies the next push the same way. Hence a "liked" applied at 3.65 when 0.06 was asked [Q3x_landed]. At the read, "curious" held trace 2.60 ("again and again").
  A dislike spends only its own cause's trace, so the positive traces stay.
- **The last five negative episodes** [Q4neg]: 12-06 02:36-03:31Z, two dislikes (-0.156, -0.161) and three subconscious sad/confused. Felt valence was 1.0 before and **1.0 at the next tick** on four of them; the label stayed bright on all five.
  The fifth tick read 0.798. Last five dislikes [Q4neg_last5_exchange]: before → next tick 1.0→1.0, 1.0→1.0, 0.495→0.817, 0.96→0.961, 0.813→1.0. None was visible at a 15-min tick; each was back at or above its start within 0.8-11.8 min.

## 5. What of the mood reaches him

- **Prompt (Self block line 1, `mood_line`, no episode).** From `mind.mood.feel_words`/`stance` at a=0.4 | 0.7:
  - v=1.0: "Mood: blissful, even" | "exhilarated, keyed up".
  - v=0.5: "comfortable, even" | "cheerful, keyed up".
  - v=0: "unhappy, even" | "annoyed, keyed up".
  - v=-0.2: "sad" | "angry"; v=-0.5: "desolate" | "seething".
  The Stance line "Warm — lead with it, openly" holds from v>=0.34, on 91.6% of ticks since 11-25. Approach saturates at v>=0.58, 66.0% [Q5bands].
  With an episode >=0.20 the line leads with its tag, e.g. at the read "Mood: curious — …; underneath, exhilarated, lively".
- **Voice:** every reply starts in `voice_mood`: the dominant episode, or the side-of-rest tag at |v-0.28|/0.5. Above rest that tag is happy, excited or affectionate.
  It is spoken (the `subtle` register, e.g. "speak happily, warm and bright") from v>=0.455, on 78.3% of ticks, and at full strength from v>=0.78, on 37.8% [Q5bands].
- **Tags in his replies** (assistant turns, 3,718; 1,548 with a tag) [Q5turns] [Q5tag]: happy 714 (41% of 1,752 tags), thinking 438, curious 249, affectionate 126, sad 66, surprised 48, sleepy 37, excited 27, confused 26, angry 14, focused 7.
  So `happy` is the tag too. Sad+angry+confused = 6.1%. Happy per day roughly doubled after 11-25 (25-36 → 29-93) [Q5tag_day].
- **Body:** the mood frame carries `suggested_emotion`, its intensity and v/a. `HOLD_MOOD_POSTURE = False` (629r), so the body holds no posture and plays only a low arrival gesture when the dominant tag changes.

## Finding

**Saturating (arithmetic): yes, the main cause.** The slow layer averages 0.58 against a 0.28 rest. It never decays back overnight (05h floor 0.39), and `day_felt` is pinned at 1.0 every day.
Trace momentum multiplies likes 5.2x (118.4 applied vs 23.0 asked) and keeps 12.5% of ticks at the cap, where a dislike changes nothing visible.
**Naming: yes.** The grid's warm band starts at 0.15, under the rest, so 84.6% of ticks are bright/content/mellow and no tick is irritable, sullen or angry.
Voice colour is positive on 78% of ticks, and `happy` is 41% of reply tags.
**Inputs: rare and weak.** Liked vs disliked is 361:47 (7.7:1) by count and 23:1 by push; subconscious nominal pushes are +55 vs -10; no tick came within 0.05 of the floor.
All three hold. The arithmetic is what turns ordinary input bias into a pinned mood.

## Could not read
- Arrival, object, music, standing-appraisal, curiosity and goal episodes: no row records them (only the state's last 10 nudges).
- The line's leading episode tag per tick: `mood_history` has no episodes or `mood_line`.
- Curiosity `resolved_at` shows bursts at 03h/05h with no slow lift, so resolve counts were not used as nudge counts.
- Inner-life FEEL tags: counted only.

## Audit row
No row of `docs/architecture/personality.md` moved: 846 is a read that changes nothing; section 5's row 5.1 moves with the builds it informs (847, 848).
