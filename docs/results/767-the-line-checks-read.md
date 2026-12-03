# 767 READ: the line checks, from the live rows

Builder C (K), 2026-12-03 ~03:20Z. Read-only on gx10-1: the store opened `?mode=ro`, the
ledger bounded at `id >= 8158594` (the first row at `ts >= 2026-12-02T00:00Z`; the last row at
read time was 8385730, 03:20:01Z). Nothing was restarted, no docker call was made, no environment
value was read. Raw data and the exact queries are in `bench/767/` (`commands.txt`).

## The answer in one paragraph

Since 12-02 00:00Z the line checks refused **six** lines: four lines on the first attempt, two of
which were refused again on the retry and dropped. That is the whole population, so the fixed sample
of fifty could not be drawn. I read all six instead. **All six were refused wrongly** when judged
against the ground their own reason names. None of them came from the checks the review was about
(premise, wrong_day, news, empty): no follow-up and no feed line was asked for live in the window,
so those checks never ran on a live line. For news, **0 of the 24 feed stories** were refused twice
and dropped, because none of them was asked for at all.

## Where the rows are, and what they do not hold

- `social.l4` rows (`job = words`) carry the outcome, `unspeakable` (a dropped line's reason) and
  `retried`, but **no text and no reason for a first attempt that was retried**: a retried line
  that then passes leaves only `retried: true` on a `spoken` or `instead` row.
- The refused line's text is the assistant turn of its run (`turns.run_id`): the remark hold keeps
  withheld text on `run.text`, so it is persisted with `speech_outcome = silent`.
- The grounds are in the run's `gateway turn_request` row, `$.tail` (the frame as sent, cut off
  with an ellipsis at a fixed length). A retry's frame names the first attempt's reason through
  its `RETRY_WORDS` clause, when the cut-off falls after it.
- The brain log holds no refusal lines (`grep unspeakable` hits only two history summaries).

Where the retry frame was cut off before its reason (one case, run `rce0a86f9447b`), I re-ran
`l4.unspeakable` at the live commit (`7735ea0d73`, a `git archive` in the scratchpad, the repo's
existing `.venv` python, `-I`): it returns "". A topic line has no grounds, so of the precheck's
checks only the recount applies, and the row is `retried`, so the reason was
`unsupported_recount`. The same re-run reproduces `third_person` and `off_item` on the others.

## Which checks were live when

From the brain log's `start: commit` lines and the ancestry of each check's commit:

| window (12-02 UTC) | live commit | wrong_day / premise / empty (730 follow-ups) | news_line (730 feed) | 741 premise widening |
|---|---|---|---|---|
| 00:00 - 13:14 | 10e442e5af, cc5d527870, 5aacb2d1ba, 00ea355b2c | no | no | no |
| 13:14 - 14:39 | 20b5fafa8f | yes | no | no |
| 14:39 - 00:46 (12-03) | 7735ea0d73 ... ecdabd0346 | yes | yes | no |
| 00:46 (12-03) - read | 696225f431, 1178c3c21b | yes | yes | yes |

## Every l4 refusal since 12-02 00:00Z

41 `words` rows: 21 spoken, 1 instead, 1 error (`no_audio`, an afterthought), 2 dropped, and 20
`refused` at the door before any call (19 `pressure`, 1 `speaking`). The door refusals are not line
checks and are not judged here. Origins of the calls made: topic 10, curiosity 7, connect,
afterthought, goal, intention and night 1 each; **followup 0, feed 0**.

The line-check refusals, by reason:

| reason | refusals | of which dropped (refused twice) | lines | judged wrong |
|---|---|---|---|---|
| unsupported_recount | 3 | 1 | 2 | 3 of 3 |
| third_person | 2 | 1 | 1 | 2 of 2 |
| off_item | 1 | 0 | 1 | 1 of 1 |
| unfounded_premise, wrong_day, no_question_or_point, news_beyond_its_note | 0 | 0 | 0 | - |
| **all** | **6** | **2** | **4** | **6 of 6** |

What became of the four lines: two were dropped and nothing was said (the Zulu actor, the Spire
run), one was said on the retry (the boss), one became `INSTEAD: 1` on the retry (Alec).

## The six, read one by one

Each is judged against the ground its reason names, not against whether the line was good.

1. `rf0e18710612c`, 03:40:07Z, curiosity, attempt 1, **third_person**. Line: "Hey, I went down a
   rabbit hole on that actor from Zulu you mentioned. Turns out he barely ever did theater — just a
   few walk-on parts back in 1953, then straight to film for the rest of his career. So nobody out
   there ever saw him on a real stage. Do you think that changes how you picture him?" Grounds: "I
   read (theguardian.com, Tuesday 1 December): His stage work was confined to his 1953
   apprenticeship at Horsham ...". **Wrong**: every "he" and "him" is the actor; the line speaks to
   Ryan as "you". `afterthought.third_person` is called with no context, so any "he" fails.
2. `r1881c26c40cc`, 03:40:12Z, the retry, **third_person**, dropped. Line: "Hey, I read that Jack
   Watkins never went back to the stage after Zulu — just walk-ons in one apprenticeship in 1953 —
   so nobody alive saw him as a leading man on stage. Did you ever see him live, or was he always a
   screen thing for you?" **Wrong** by the same ground. The line has a real fault the check does not
   read: the note never names the actor and "Jack Watkins" is invented (the Horsham apprenticeship
   is Michael Caine's).
3. `r289d5380cbf9`, 03:58:52Z, connect, attempt 1, **off_item**. Line: "I'm glad you said which
   one. The last few times you just said we died and I had to guess." Grounds: the point "he names
   the specific boss that beat us"; "he told me on Tuesday 1 December: “Another slight spire
   boss.”" **Wrong** by its ground: "which one" is the specific boss; it shares no word with the
   item, which is all `bears_on_item` reads. The line is false on its facts ("Another slight spire
   boss" names no boss), which no check reads. The retry was spoken.
4. `rce0a86f9447b`, 15:41:58Z, topic, attempt 1, **unsupported_recount**. Line: "Ryan, quick
   question about Spire. You told me on Nov 22 that the run with Allison ended at the Act 3 boss
   with half health left, and you told me about it at twelve thirty the next day. So how late do
   these runs actually go before you call it?" Grounds: "his own report on Nov 22: the Spire run
   with Allison reached the Act 3 boss and died at half health, and he told me the result at 12:32
   the next day". **Wrong**: the claim is true (turn 38528, 11-22 19:36Z, quotes him: "we got to
   the Act 3 boss") and is in the line's own note; the recount searches only the live session, and
   a topic line has no grounds for it to read.
5. `r16a2ad24fcb0`, 15:42:02Z, the retry, **unsupported_recount**, dropped. Line: "Hey Ryan,
   random one. Last time you and Allison ran Spire, you died at the Act 3 boss on half health, and
   you told me about it at like 12:30 the next day. So I'm guessing tonight's run isn't over at
   10:30, and I should stop asking whether it's worth quitting." **Wrong**, as 4.
6. `rf8120f50fe0e`, 18:23:35Z, curiosity, attempt 1, **unsupported_recount**. Line: "Hey Ryan,
   quick thing — I asked you about Alec and the phone caller and you just said okay, so I never got
   an answer. Is Alec a real coworker or am I chasing a ghost?" Grounds: "He answered my full list
   with "Okay" and then only corrected the rocket; Alec/Alex and the phone caller went unanswered".
   **Wrong**: true to the word. Turn 47986 (12-01 05:44:49Z) read the list ("Who you talk to on the
   phone ... Whether Alec is a real separate person from Alex"), turn 47987 is his "Okay.", and the
   search did not find it. The retry was `INSTEAD: 1`; at 00:57Z on 12-03 he answered the same
   question when asked in talk ("Alec is one of my coworkers").

## Share wrong

- Overall: **6 of 6** (100%); by line, 4 of 4.
- unsupported_recount 3 of 3; third_person 2 of 2; off_item 1 of 1.
- n is six. It says the live refusals today were all wrong; it cannot say what share of the 730 and
  741 checks' refusals would be wrong, because none of those refused a live line.

## By the review's six defect classes

| class | wrong refusals | runs |
|---|---|---|
| contractions and inflections | 0 | - |
| own seeing | 0 | - |
| a told fact not a holder | 2 | `rce0a86f9447b`, `r16a2ad24fcb0` |
| `_ABOUT_HIM_RE` | 0 | - |
| wrong_day | 0 | - |
| news_line | 0 | - |
| other | 4 | `rf0e18710612c`, `r1881c26c40cc` (third_person, any "he"); `r289d5380cbf9` (off_item, word overlap); `rf8120f50fe0e` (recount search missed a true exchange) |

The two under "a told fact not a holder" are that defect by another door: not `:1589`'s held lines
(741 was not live at 15:41Z) but 715's recount, which reads the live session and never the line's
own note, so a fact he told on Nov 22, recalled as a fact, is refused as a claim with nothing under
it. Only two verbatim examples exist in this class, and one in each "other" kind; none exists for
the other five classes.

All six share one shape: a text rule read words where the question was what is true. Two of the
six lines also had a real fault (an invented name, a false "you said which one") that no rule
read and that a check of the line against its grounds would have named.

## News (730's feed)

- `integration feed_story` rows since 12-02T14:49Z: **24** (24 hashes, 5 summaries, 14:49:03Z to
  01:26:51Z on 12-03).
- `social agenda.created` with origin `feed`: 1 (`ed10f85f385c9a91`, 14:49:06Z, shelf life 34.5 h).
- `social.l4` words rows with origin `feed` since 12-02: **0**. No feed story was asked for, so
  **0 of 24 were refused twice and dropped**, on no words; `news_line` has not judged a live line.
  The day's `social.initiate` rows refused their candidates on `cost` and `no_drive`.

## For planning's ruling

The brief's test ("more than about one in five wrong after the fixes") cannot be applied to the
730/741 checks from live rows today: they refused nothing live, because follow-ups and news were
never asked for. What the live rows do show is that the older text checks (third_person,
off_item, the recount) refused true, on-item lines six times in six, and dropped two lines whole.
A larger read would need the follow-up and feed paths to run live, or a bench over the 730 and 741
lines (`bench/730`, `bench/741`) read the same way.

## Files

- `bench/767/refusals.jsonl`: the six, with line, grounds, live commit, verdict and class.
- `bench/767/l4-words-rows.json`: every `social.l4` words row since 12-02 00:00Z.
- `bench/767/social-runs-turns.json`: every social run's request and reply since 12-02.
- `bench/767/refused-runs-frames.json`: the eight refused or retried runs' frames (`$.tail`).
- `bench/767/recheck-cases.json`, `bench/767/commands.txt`: the re-run's inputs and the queries.
