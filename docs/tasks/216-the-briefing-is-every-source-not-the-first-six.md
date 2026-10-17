# Task 216: the briefing is every source, not the first six (gx10-2 builds; gx10-1 publishes and reads the next fill)

Box: gx10-2 for the code (`mind/src/mind/briefing.py`, `brain/src/brain/integrations/briefing.py`'s comment, tests). gx10-1 for the publish and the read of the first summary after it.
Results: `docs/results/216-the-briefing-is-every-source-not-the-first-six.md`.
Author: the planning session, 2026-10-17. **Serves `docs/architecture/personality.md`
section 9** (the briefing: "five items from every source, summarised once").
Ryan, 2026-10-17 06:18Z, verbatim: "the robot only seems to see some news headlines, but I thought there was a variety of sources such as much reviews and hocket reddits, is the briefing only taking a top 5 overall instead of from each source?"

## What is known before the brief is sent (read 2026-10-17 06:18Z in the tree at origin/main; every writer named was read)

- Decision 72 (2026-10-14, "the top 5 from each source would be fine. Keep
  reddit feeds") landed as `ITEMS_PER_SOURCE = 5` in the FETCH
  (`integrations/briefing.py:104`), so the cache holds five headlines from each
  answering source, 86 at the last fill, in `BRIEFING_SOURCES` order. Results
  175 wrote "every source that answers reaches the summary". It reaches the
  CACHE.
- The SUMMARY cuts the cache to 30 in that same order: `mind/briefing.items`
  (`mind/briefing.py:180-204`) dedupes by headline and stops at `ITEM_LIMIT = 30`
  (`:97`), and both the three-hourly summary (`integrations/briefing.py:1339`,
  `rows = items(record)`) and the nightly digest (`mind/briefing.py:279`) read
  through it. Thirty of eighty-six in source order is the first SIX sources,
  which are the news feeds at the head of the env var's list (results 170's
  per-source table named that order "an accident"). gx10-1's 05:5xZ read of the live
  summary row says exactly this: 30 items over 18 sources. The music reviews,
  the hockey subreddits and everything past position six never reach the model.
  Results 170 found this truncation at the fetch; decision 72 moved it one stage
  downstream, where the sentence that said it was gone did not look.
- The prompt is a NEWS prompt: `mind/briefing.prompt` (`:209-237`) says "the
  news briefing the household hears in the morning", "the {STORIES_MIN} to
  {STORIES_MAX} stories that matter most", 5 to 7 stories. Even with every
  headline present, a model told to pick the news that matters most picks news.
- `integrations/briefing.py:83-86` says the summary "takes the top 30 (s21's own
  top 30)"; s21 scored items and the port carries no score (`NOT_CARRIED`), so
  the 30 is a cap over an unranked list, not a top.

## Steps

1. **Every cached headline reaches the model.** RULED BY RYAN 2026-10-17 06:39Z, verbatim:
   "We decided on top 5 from each source, no 30 story cap was mentioned. Remove the cap." So `ITEM_LIMIT` is REMOVED, not raised and not made round-robin:
   `items()` keeps the dedupe and nothing else bounds it; the fetch's five per
   source (decision 72) is the only cap, and `MAX_ITEMS` stays the fetch's
   safety bound as results 175 described it. The worker reads the prompt's size
   at 86 headlines (`ITEM_CHARS` 300 at most each) against `SUMMARY_DEADLINE_S`
   and `MODEL_TIMEOUT_S` and records both; a size problem is reported, never
   answered with a cap.
2. **The prompt asks for the household's briefing, not the news.** The system
   text names the kinds the sources carry (local news, national news, music
   reviews and releases, hockey, technology, the weather line) and asks for
   stories ACROSS them, at least one from each kind that has a headline, the
   count staying {STORIES_MIN} to {STORIES_MAX} unless the worker finds the
   kinds cannot fit and says so. The kind comes from the source's host, a small
   closed table in `mind/briefing.py` (the worker builds it from the eighteen
   hosts in results 170's table; an unknown host is "other", never dropped). The
   rendered list groups headlines under their kind so the model sees the shape.
3. **The sentence that was wrong is corrected where it stands.** Results 175's
   "every source that answers reaches the summary" gains a dated correction;
   `integrations/briefing.py:83-86`'s "top 30" comment says what the code does.
4. **Tests, red first.** (a) An 86-item cache spanning eighteen hosts renders
   every host into the prompt (pre-fix: six); (b) the prompt names the kinds
   and groups under them; (c) the dedupe still drops a wire story carried by
   two feeds; (d) a mutant restoring a list-order cut goes red on the LAST
   source's presence, not the first's.
5. **Publish and read (gx10-1).** LIGHT receipt on gx10-2, announced per run;
   gx10-1 publishes at its next gated restart and reads the first summary after
   it: `items` and `sources` on the `briefing_summarize` row, the summary's
   STORIES count, and how many distinct kinds the stories cover (a count by
   host-kind, never a headline). Before and after, same query.
6. **The architecture of record.** Section 9's prose already says five from
   every source; the worker moves the briefing row's note and says so.

## Done means

Every cached headline in the prompt, grouped by kind; the prompt asking across
kinds; the before/after read showing more than six sources behind the stories;
results 175 and the comment corrected. Not done: a cap in list order anywhere
between the fetch and the model.
