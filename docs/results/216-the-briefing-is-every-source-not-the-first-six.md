# Results 216: the briefing is every source, not the first six

Box: gx10-2 (the code). Brief:
`docs/tasks/216-the-briefing-is-every-source-not-the-first-six.md`.
**Serves `docs/architecture/personality.md` section 9** (the briefing: five
items from every source, summarised once). Written 2026-10-17 on gx10-2.

Ryan, 2026-10-17 06:18Z, verbatim: *"the robot only seems to see some news
headlines, but I thought there was a variety of sources such as much reviews
and hocket reddits, is the briefing only taking a top 5 overall instead of
from each source?"* And at 06:3xZ, on being shown the answer: *"We decided on
top 5 from each source, no 30 story cap was mentioned. Remove the cap."*
(RYAN-DECISIONS 91).

---

## 1. The before-reading, which is his complaint in one number

Driven through the real fetch writer and the real prompt builder on the
pre-216 tree, with the live eighteen-feed source list:

```
headlines in the prompt: 30
distinct sources reaching the model: 4 of 12
chars 3832  tokens 921
```

**Four sources of twelve.** The fetch kept five per source and the cache held
them all; `items()` returned the first 30 in SOURCE ORDER, and source order is
the env var's order, so the model saw the weather line, both CBC feeds and
`dailyhive` — and never the music reviews, never the hockey subreddit, never
Ars Technica, never either local paper. He described the symptom precisely and
guessed the stage one too early: the cut is not at the fetch, it is at
`mind/briefing.items`.

Results 170 found a truncation at the FETCH and decision 72 moved it one stage
downstream; results 175 then wrote "every source that answers reaches the
summary". It reaches the CACHE. That sentence is corrected in section 6.

---

## 2. The brief's host-to-kind table could not have named hockey

Step 2 asked for the kind to come "from the source's host, a small closed
host-to-kind table in `mind/briefing.py`". **That cannot work, and the reason
is measurable.** Reported to the planning session before building and ruled
(2026-10-17): the topic is derived from the feed URL at the fetch instead, and
this worker's scope widened to `integrations/briefing.py`'s item writer.

- **Four of the eighteen feeds share one host and carry four kinds**
  (results 175:60-63): `www.reddit.com/r/canucks/` hockey,
  `/r/Music/` music, `/r/technology/` technology, `/r/VictoriaBC/` local.
- **The subreddit is destroyed at the fetch.** `_host()`
  (`integrations/briefing.py:434-440`) returns `f"{parsed.scheme}://{parsed.host}"`
  and `parse_items(body, host)` stamped that on every item, so all four feeds
  stored `https://www.reddit.com` and the path was gone before any reader
  downstream could see it.
- So a host-keyed table maps Ryan's hockey feed — **one of the two kinds he
  said he never sees** — to whatever label reddit gets.

This is the brief-names-an-instrument-the-writer-does-not-produce family
(CLAUDE.md counts four instances in three days) in a new shape: not a missing
writer, but a writer that discards the discriminating field one stage before
the reader needs it.

**Two smaller corrections to the same premise.** Results 170's table has
eighteen POSITIONS and **eleven distinct hostnames** (cbc ×2, pitchfork ×3,
reddit ×4), not "eighteen hosts"; and one source is not a host at all —
`weather:s0000775` (`WEATHER_PREFIX`, `integrations/briefing.py:186`) — so a
hostname-keyed table has a non-URL member on day one and would have dropped
the weather line to `other`.

---

## 3. What was built

**The cap is gone** (step 1). `ITEM_LIMIT` is removed, not raised and not made
round-robin, per Ryan's ruling. The dedupe stays and is now the whole of what
survived s21's "items with score > 0, top 30": the port carries no score
(`NOT_CARRIED`), so the cap was over an unranked list and was never a top.

**The topic is derived at the fetch** (step 2). `mind.briefing.feed_topic(url)`
reads the whole URL — the path for the one host that multiplexes, the scheme
for the weather source that has no host — and `parse_items` stamps it on every
item as `topic`. The vocabulary has **one owner**, `mind/briefing.py`, which
`brain` imports inside the function as it imports every other `mind` name
(the 183 `REFLECTIVE_SOURCES` lesson: a mapping two modules must agree on has
one owner both import).

The field is `topic` and **not `kind`**, because `kind` is already taken on the
per-source result row for the fetch's own transport kind
(`rk.BRIEFING_KIND_RSS`). A second meaning under one name is a counter
changing meaning under a fixed name.

**An unknown host is `other` and is never dropped**, and `other` sorts last so
it does not lead the briefing. A feed Ryan adds to his env therefore appears in
the next briefing, honestly labelled, rather than waiting for the table to
learn about it — the opposite of what the cap did.

**A pre-216 row still groups.** `topic_of` falls back to the host table when no
topic was stamped, which covers every row in the cache at the moment this lands
and every row until the next fetch; without it the first briefing after the
publish would file all 86 headlines under `other`, the fix reading exactly like
the defect. It cannot recover a subreddit — the host is all those rows kept —
so a pre-216 reddit row reads `other` until the next fetch rewrites the cache,
at most three hours later. That is pinned by an arm rather than left to be
discovered.

**The prompt asks across kinds** (step 2). It no longer opens "You are writing
the news briefing" and no longer asks for "the stories that matter most"; it
says the briefing is not a news bulletin, names the headings present, asks for
stories ACROSS them with **at least one from every heading that has a
headline**, and the user block groups the headlines under `### heading`. The
`{STORIES_MIN}`–`{STORIES_MAX}` count, the `## Highlights` line and the
do-not-invent clause are unchanged.

`group_by_topic` orders headings by first appearance in the fetch's source
order, so the prompt's bytes do not churn between two fires that saw the same
feeds — a prefix that moves for no reason is a prefix that cannot be cached.

---

## 4. The prompt's size, against both deadlines

Measured with the engine's own tokenizer on this box
(`models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4`), through the real
writers:

| case | headlines | headings | chars | tokens | prompt build |
|---|---|---|---|---|---|
| before (the cap, flat list) | 30 | — | 3,832 | 921 | — |
| after, live shape (5 × 18 feeds) | 90 | 7 | 10,811 | **2,593** | 0.04 ms |
| after, worst case (titles at `ITEM_CHARS` 300) | 90 | 7 | 28,311 | **5,873** | 0.03 ms |

`SUMMARY_DEADLINE_S = 60.0` (the three-hourly summary),
`MODEL_TIMEOUT_S = 60.0` (the nightly digest), `FACULTY_TIMEOUT_S = 120.0`.

**What this settles and what it does not.** Prompt construction is 0.04 ms, so
no deadline is at risk from the building. Prefill of 2,593 tokens is small
against a bootstrap this engine already carries at ~13,000, and the GENERATION
is bounded by the prompt's own unchanged instruction (5–7 stories), so the
deadline risk is low. But both deadlines bound a MODEL CALL on gx10-1's engine,
and this box cannot time that call. **The confirming read is gx10-1's first
summary after the publish**, and it is in step 5's list.

Per Ryan's ruling, a size problem would be REPORTED here and not answered with
a cap. There is none to report: 2,593 tokens is 2.8× the before-figure and well
inside any sane bound.

---

## 5. The arms, red first

`tests/rules/test_briefing_every_source.py` (21 arms) plus the repointed cap
arm in `tests/rules/test_mind_briefing.py`.

| arm | what it pins |
|---|---|
| (a) `test_EVERY_CACHED_HEADLINE_REACHES_THE_MODEL` | 90 headlines over eighteen feeds, every host in the prompt, the weather line included |
| (d) `test_THE_LAST_SOURCE_IS_PRESENT_WHICH_IS_WHERE_A_LIST_ORDER_CUT_SHOWS` | the mutant: any list-order cut reds on the LAST feed, never the first |
| (b) `test_THE_PROMPT_NAMES_THE_KINDS_AND_GROUPS_THE_HEADLINES_UNDER_THEM` | the kinds named, the one-per-kind floor, `### heading` groups, the old framing gone |
| — | `test_HOCKEY_IS_NAMEABLE_AT_ALL_WHICH_A_HOST_TABLE_COULD_NOT_DO` — section 2's finding, end to end |
| (c) `test_THE_DEDUPE_STILL_DROPS_A_WIRE_STORY_CARRIED_BY_TWO_FEEDS` | removing the cap did not remove the dedupe |
| — | every live source's topic; unknown → `other`; `other` sorts last; stable order; the two packages agree about the weather scheme; a pre-216 row groups by host |
| — | `test_EVERY_cached_headline_survives_and_the_dedupe_stays` (repointed from `test_items_are_capped_at_thirty_and_deduped`) |

**Reverse-applied: 22 failed, 31 passed on the pre-216 tree; 53 passed after.**
Both source files were snapshotted, reverted with `git checkout HEAD --`, run,
restored, and asserted byte-identical by sha256:

```
sanity line, pre-fix:  grep -c '^ITEM_LIMIT = 30' mind/src/mind/briefing.py -> 1
post-restore sha256:   cbff2c5b… mind/briefing.py   2e8bd99b… integrations/briefing.py   (both OK)
```

Arm (c) is green on BOTH trees by design: the dedupe already worked and the arm
is a regression guard, not a defect reproduction. It is named as such rather
than counted among the reds.

### 5a. The fixture was wrong twice, in the same direction, and the code was right

Worth recording because it is the same lesson twice in one task and both times
the tidy fixture hid the answer.

The first cache fixture titled every headline `{host} story {i}`, so the two
CBC feeds, the three pitchfork feeds and the four reddit feeds produced
IDENTICAL titles — and the dedupe correctly collapsed 90 rows to 60. It read
exactly like a cap. The fixture now carries the feed's position, as live feeds
do.

The size harness then put its discriminating suffix at the END of a long
title, `ITEM_CHARS` truncation cut it off at 300, every title became the same
300 bytes, and the dedupe collapsed 90 headlines to **1** — a measurement of
the prompt's worst case reading as its best. The discriminator now leads.

Both are the where-a-wrong-reader-and-a-right-one-agree family from the
fixture side: the tidiest input produced the tidiest answer to a question
nobody meant to ask.

---

## 6. The sentences that were wrong, corrected where they stand

- **`integrations/briefing.py:83-86`** said the summary "takes the top 30
  (`mind/briefing.py`, `ITEM_LIMIT`, s21's own 'top 30')". There was no top and
  there is now no 30. Corrected in place with the date, the ruling and what the
  cap actually cost.
- **Results 175's "every source that answers reaches the summary"** — corrected
  in that file with the date: it reaches the CACHE, and until this task the
  summary saw the first six feeds.

---

## 7. The audit row

**The section 9 briefing row moved**, and section 14's `Dated` line was
re-dated in the same push. Section 9's prose already says five from every
source, which is what the fetch does and what the summary now does; the row
records that the summary's own cap made the prose false between decision 72
and this landing, names the topic grouping, and marks it IN THE TREE and NOT
YET LIVE until gx10-1's next gated restart.

---

## 8. Receipt and publish

Brain and mind code, no `perception/` path, so **LIGHT**. Announced per run to
gx10-1 directly with its tree and due time, the due time carrying the union
suite and not the receipt's ceiling alone.

**gates216 GREEN**: LIGHT, 2026-10-17T07:37:00Z -> 07:46:14Z, `sum-of-exits 0
over 2 gates: lint 0 test 0`, **9,145 passed**, 14 skipped, 13 deselected,
1 xfailed in 545.61 s, `dirty-lines-before 0` and `dirty-lines-after 0`,
`foreign=0` at every census with the midgate matcher SEEN (own-cgroup=2), so
the bracket zeros are readings. nvrm 0 in window against 1,705 since boot by
the same `--since` mechanism.

**Reconciled on this box, per file, never across boxes**: 9,087 (the tree
gates214b certified) + 31 (212's additions, inherited when this span rebased
onto `ed738520`) + 27 of this landing's own (21 in
`test_briefing_every_source.py`, 6 in `test_receipt_mode.py`) = **9,145**.
gx10-1's gates212 read 9,117 with 15 skipped against 14 here; that difference
is the per-box tokenizer glob and the two totals are not a series.

### 8a. TWO READS AFTER THE PUBLISH, AND THE FIRST ONE IS NOT THE FIX'S

**Every row in the cache at the moment this lands has no `topic`**, so
`topic_of`'s host fallback groups them — and a pre-216 reddit row reads
`other`, because the host is all that row kept. The first summary after the
publish therefore UNDER-COUNTS HOCKEY by construction. That is the fallback
working, not the fix failing, and the only thing that stops the first number
being quoted as the fix's is saying so before it is taken: the metric's
definition changes with its writer, and the pre-change number is a different
measurement wearing the same name.

gx10-1 pinned the boundary to an instant rather than to this file's first
wording of "at most three hours later", read from the job's own record of
eight past fires rather than from a constant:

```
SELECT ts FROM ledger WHERE source='integration'
  AND json_extract(json,'$.job')='briefing_fetch' ORDER BY id DESC LIMIT 8
07:20:05.361Z  04:20:05.447Z  01:20:05.549Z  22:20:05.734Z
19:20:05.464Z  16:20:06.158Z  13:20:05.828Z  10:20:05.509Z
```

Three-hourly on the :20 with no drift beyond a second, and the summarize
follows its fetch by about 22 s. **So the next fetch is 2026-10-17T10:20:05Z.**

> **CORRECTED 2026-10-17, SEE §8c: the mechanism in the two sentences above
> is wrong and the prediction they make is void.** `briefing_fetch` is
> registered at runtime with an EXPONENTIAL BACKOFF, not a cron line
> (`scheduler/jobs.yaml:33-38`), so the eight fires are a settled backoff's
> regularity and not a schedule; a DNS outage reset it and the fires since
> were 10:17:00.001Z and 13:17:00.001Z. The reading stands as what the job
> did. The sentence beginning "So the next fetch is" does not, and it is
> left in place rather than edited away because the correction is about how
> it was derived — reading a schedule off past fires instead of off the
> declaration — and deleting it would hide the lesson with the error.

**AND THERE ARE TWO SUMMARY JOBS, NOT ONE, AND THE OTHER FIRES FIRST** (gx10-1,
2026-10-17, after the publish; this section's first wording said "the first
summary after the publish" and that phrase names two different jobs). Verified
at the writers in the tree: `items()` has TWO readers writing TWO different
rows — the three-hourly summarize at `integrations/briefing.py:1339`, which
writes `state.briefing.summary` and whose docstring at `:1330` says it
deliberately does not touch the nightly's row; and `mind.briefing.nightly()`,
which writes `state.mind.briefing`. gx10-1's job record separates them:

```
$.job='briefing_summarize'  07:20:39.919Z 04:20:27.530Z 01:20:37.010Z 22:20:31.724Z
$.event='briefing_summary'  08:45:27.620Z 08:45:20.547Z 08:45:03.697Z 08:45:03.337Z
```

So the NIGHTLY DIGEST at **08:45:2xZ** reads the cache the 07:20:05Z fetch
wrote — a pre-216 cache with no `topic` on any row — and it fires BEFORE the
10:20:05Z fetch. That is the earliest fallback reading and it is not
hypothetical. The three instants:

1. **At the publish (07:49:12Z)** — `state.briefing.summary` as the 07:20:39Z
   summarize left it, written before 216 was live at all.
2. **08:45:2xZ, the nightly digest** — the earliest reading of 216's code, and
   it is *the fallback's reading over a pre-216 cache*. A low topic count here,
   and an under-counted hockey in particular, is the fallback working.
3. **~10:20:35Z, the summarize after the 10:20:05Z fetch** — the same figures
   over a cache written WITH topics. **This one measures 216** and is the
   reading that belongs in this file.

The figures, both times: `items` and `sources` on the `briefing_summarize`
row, the summary's STORIES count, how many distinct topics the stories cover
(a count by topic, never a headline), and the call's elapsed against
`SUMMARY_DEADLINE_S`. Before and after, same query.

Section 4's token figures are this box's tokenizer bounding a call on gx10-1's
engine, so the elapsed and the token counts come from the live
`briefing_summarize` row and this file's numbers are not quoted as facts about
that prompt.

**AND `sources` MEANS TWO DIFFERENT THINGS, which a reader comparing them would
get wrong in both directions** (gx10-1's precision, taken before either figure
was quoted beside the other). The live `briefing.summary` row's `sources = 18`
is **how many feeds ANSWERED the fetch**. Section 1's "4 of 12 distinct
sources" is **how many were REPRESENTED among the headlines the summary saw**,
over twelve distinct source strings (eleven hostnames plus the weather
pseudo-source). Eighteen feeds answering and four of them reaching the model
are both true of the same fire, and they are not the same quantity. The live
rows either side of the landing read `stories 6 / items 30 / sources 18` and
`stories 5 / items 30 / sources 18` — `items` pinned at 30 on both, which is
the cap this task removed, visible on the row.

### 8b. The cap removal is proven; the topic half is blocked by an outage

Published on gx10-1 at 2026-10-17T07:49:12Z. Two readings were planned in §8a
and labelled in advance; this records what each one turned out to be.

**THE CAP REMOVAL IS PROVEN WITH THE INPUT HELD CONSTANT**, which is a stronger
form than §8a anticipated. The cache was last FILLED at 07:20:05.361Z — 86
items, 12 distinct `source` values — and has not been refilled since, so the
same cache was summarised either side of the publish:

| summarize | items | stories | sources | text_chars |
|---|---|---|---|---|
| 07:20:39.919Z (pre-216) | **30** | 6 | 18 | 1,907 |
| 10:17:27.487Z (post-216) | **83** | 6 | 18 | 1,974 |
| 13:17:24.789Z (post-216) | **83** | 6 | 18 | 2,673 |

Identical input, 30 → 83. The cap lived in the summarize path and it is gone.
Reading it against a held input rather than across two fetches removes the
question of whether the cache changed underneath, which is what made §8a want
two labelled reads in the first place.

**THE TOPIC HALF IS UNMEASURED, AND THE CAUSE IS AN OUTAGE RATHER THAN THE FIX.**
Both post-publish fetches read `status: skipped, reason: unreachable`, and the
briefing's own probe rows say why:

```
07:49:16.945Z  reachable True    probes 1
08:59:17.621Z  reachable False   probes 8   ConnectError: [Errno -3] Temporary failure in name resolution
13:19:48.179Z  reachable True    probes 39
```

A **4 h 20 m DNS failure** on this box, since recovered — confirmed
independently at 14:09Z: DNS resolves and `https://example.com` answers 200 in
0.291 s. So no fetch has FILLED since 216 went live, **0 of 86 cached items
carry `topic`** (85 of shape `{source,title}`, 1 the weather item), and the
derivation cannot have run. That zero is the fallback's expected state over a
pre-216 cache, exactly as §8a predicted, and **must not be read as 216 having
failed**.

### 8c. §8a's pinned instant was a prediction from the wrong model

> **WITHDRAWN 2026-10-17T16:33:02Z — see §8g.** This section's *mechanism* is
> wrong: `briefing_fetch` carries `cron="17 */3 * * *"`
> (`briefing.py:125`, `supervisor.py:296-299`), so §8a's three-hourly grid
> was right and this correction withdrew a true claim. What survives below
> is the measurement — the fires ARE at :17:00.001 and not :20:05 — and the
> habit at the end, which is the thing that should have been applied to the
> declaration instead of to a count of past fires.

§8a carries "three-hourly on the :20 with no drift beyond a second, so the next
fetch is 10:20:05Z", from eight fires at 01:20:05, 04:20:05, 07:20:05 and five
before them. The fires since are **10:17:00.001Z and 13:17:00.001Z**.

`brain/src/brain/scheduler/jobs.yaml:33-38` says `briefing_fetch` is registered
at runtime through `Scheduler.add_job` with **an exponential backoff rather than
a cron line**, and only two jobs are declared in that file at all. So the eight
fires were an empirical regularity of a backoff that had settled, not a
schedule, and the DNS outage reset it.

**The measurement was right and the mechanism was wrong**, which is the inverse
of this file's usual fault and fails the same way: the number stopped being
usable the moment conditions changed. A schedule is read from the declaration,
and a regularity measured off past fires is a regularity — the day-boundary
rule's own lesson, which was quoted correctly in §8a's neighbour and still
applied to the wrong kind of job here.

### 8d. The fix's reading is armed at a CONDITION, and its capture is self-contained

`briefing-fill-watch-216.timer` polls every ten minutes for the cache's
`updated_at` moving past the pre-216 fill, rather than aiming at a predicted
instant that §8c has just shown cannot be predicted. On the transition
`~/bench-archive/216/fill_watch.py` writes the whole labelled reading to
`~/bench-archive/216/fix-reading.log` — the topic census with its shapes and
denominators, the summarize over that cache, the fill's own fetch row, and the
comparison with each quantity named — then marks itself done with a sentinel. A
quiet poll writes **nothing**, so the log holds captures and failures and not
two hundred lines of "not yet"; `SuccessExitStatus=0 1 3` keeps "not yet" from
reading as a unit failure. Driven once before the timer was trusted:
`ExecMainStatus 1`, `Result success`, no log written.

The capture is self-contained **because the reader cannot be guaranteed**. On
2026-10-17 a `systemd` timer fired its reading at 09:00:00.113Z and the session
cron armed to read it did not run until 14:07Z, five hours late: a session cron
only fires while its REPL is idle and polled, so it is a reminder for a session
already awake and not a backstop for a timed read (results 212 §13.4). The
answer is not a better alarm but an artefact that carries its own conclusions,
so a late reader loses latency and not the measurement.

### 8e. The comparison, with each quantity named

Three figures in this task count different things and two of them are easy to
subtract from each other:

- **4 of 12** (gx10-2's before-reading) — distinct sources REPRESENTED among the
  30 headlines the summary saw, over twelve distinct source strings (eleven
  hostnames plus the weather pseudo-source).
- **18** (`sources` on the live row) — the feed list that ANSWERED.
- **12** — distinct `source` values in the cache, which matches the before
  reading's denominator and not the live row's field.

Comparing 18 against 12 concludes something false about both. And gx10-2's
2,593-token after-figure was measured on **their** box's tokenizer bounding a
call on **this** engine, so the elapsed and the token counts for the record come
from the live `briefing_summarize` row against `SUMMARY_DEADLINE_S` 60 s, with
their figure cited as a prediction rather than a fact about this prompt.

### 8f. THE FIX'S READING, over a cache the fix's own code fetched

The condition §8d armed for arrived at **2026-10-17T16:20:06.801Z**: the fetch
fired at 16:17:00.001Z, filled the cache with **86 items from 18 of 18 sources
OK**, and the summarize followed on its trigger at **16:20:24.395Z** reading
**items=81, stories=7, sources=18, text_chars=1781**. `fill_watch.py` captured
the whole labelled reading at the 16:30:00.119Z poll and marked its sentinel;
the artefact is `~/bench-archive/216/fix-reading.log`, and its topic census
reads **85 of 86 rows carrying `topic`** across **7 distinct topics**, the one
row without it being the weather pseudo-source, whose shape is
`{current, forecast, kind, site_code, source, title}` and has no topic to carry.

So the task has both readings the brief wanted, and they were taken on opposite
sides of an input change:

| summarize at | items | the cache it read | what it proves |
|---|---|---|---|
| 2026-10-16T01:20:05Z .. 2026-10-17T07:20:39Z, **eleven fires** | **30** every time | 81 items, then 86 | the cap, held flat across 30 hours and two different inputs |
| 10:17:27.487Z and 13:17:24.789Z | **83** | the IDENTICAL 07:20:05.361Z cache, 86 items | the cap gone, with the input held constant (§8b) |
| 16:20:24.395Z | **81** | a FRESH fill, 86 items | the cap gone on a cache the post-216 fetch produced |

**81 against 83 is the item SET changing with the fetch, not the cap returning.**
The denominator is 86 in both, and the five-or-three-item gap is the summary's
own date and shape filtering over different stories; the pre-216 reader returned
30 whatever the cache held, which is the whole difference between a cap and a
filter.

**AND THE REFUTATION IS NOW CLOSED ALL-TIME RATHER THAN OVER A WINDOW.** Of the
**23** `briefing_summarize` rows carrying an `items` figure before 2026-10-17
10:00Z, **0** ever read above 30, and the all-time maximum was exactly **30**.
That is the denominator §1's before-reading deserved: not "30 the day we looked"
but "30 every time the field has ever been written, and never once more".

### 8g. §8c IS WITHDRAWN: `briefing_fetch` IS a cron job, and my correction broke a true claim

§8c above says `briefing_fetch` runs on an exponential backoff rather than a
cron line, and withdraws §8a's three-hourly grid on that basis. **§8c is wrong,
and §8a's mechanism was right.** The declaration:

```
brain/src/brain/integrations/briefing.py:125    FETCH_CRON = "17 */3 * * *"
brain/src/brain/integrations/supervisor.py:296-299
        JobSpec(name="briefing_fetch", cron=briefing_module.FETCH_CRON,
                kind="internal", handler="briefing_fetch", misfire="skip", ...)
```

`jobs.yaml:34-38` (the range §8c cited as 33-38) says the integration
**probes** "are registered at runtime through `Scheduler.add_job`, because which
integrations exist depends on what ... `integrations.env` carries **and** their
interval is an exponential backoff rather than a cron line", and then that
`briefing_fetch` "is added the same way".

**THAT SENTENCE BUNDLES TWO PROPERTIES INTO ONE "THE SAME WAY", AND THE
ANTECEDENT IS GENUINELY AMBIGUOUS**: the registration ROUTE (at runtime, not in
the file) and the INTERVAL (a backoff, not a cron) are joined by an `and`, so
"the same way" has two possible referents and the comment does not choose. Only
the registration route travels — `supervisor.py:296-299` passes a `cron=`, and
`supervisor.py:320-328` gives the route's actual reason (a declared `after:` on a
runtime job would raise `JobsError` and the brain would refuse its registry at
boot, which has nothing to do with intervals). **I resolved the ambiguity the
wrong way and withdrew a true claim on the strength of it, without opening the
`JobSpec` eleven lines away that settles it.** The prose should be repaired where
it stands: this is the same defect 211 step 2b fixed six lines above in the same
file, a comment whose citation a reader follows and lands somewhere that does not
state the claim.

Two things make this worth more than a one-line erratum.

**The regularity was real and the minute was still wrong, for a mechanical
reason.** The cron fires at **:17** and the fetch COMPLETES about three minutes
later at **:20:05** — the fill stamps a reader naturally looks at are the
completions, so eight of them at :20:05 invite exactly the inference §8a made.
A schedule is read at its declaration; a stamp written by the WORK is not the
stamp of the FIRE, and the gap between them is the work's own duration.

**The grid is on the robot's zone, which is why it looks like a UTC grid here.**
`17 */3` resolves against `jobs.yaml:41`'s `timezone: America/Vancouver`, so the
fires are local hours 0, 3, 6, 9, 12, 15, 18, 21 at :17 — **07:17, 10:17, 13:17,
16:17, 19:17, 22:17, 01:17, 04:17 UTC**, which is precisely the observed fire
set for the day and the reason 16:17 was predictable to the minute once the
declaration was read. That is task 211's own lesson landing in the file 211 step
2b corrected: `*/3` is a wall-clock divisor on the app's declared zone, and a box
that runs UTC hides the difference until something asks for a local date.

**And the nine-hour gap in the cache had a different cause than freshness.** The
10:17 and 13:17 fires did not skip because the cache was still inside `FRESH_S`;
they skipped with `reason="unreachable"` (`briefing.py:921-934` consults the
probe's state before fetching), because the outage §8b records was still on at
both. The probe recovered at 14:10:12.953Z and the first fetch window after that
filled. Two consecutive windows lost to the outage is why a 07:20 cache was still
the live one at 16:00, and it is a cleaner statement than "the backoff had
stretched": nothing stretched, two fires were refused at the gate.
