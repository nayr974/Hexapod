# Task 170: the daily briefing exists (gx10-2 builds; gx10-1 publishes; Ryan names the sources)

Box: gx10-2 (brain code: `brain/integrations/briefing.py`, `mind/briefing.py`,
the tools registry). After 163. Results:
`docs/results/170-the-daily-briefing-exists.md`. Ryan's ask, 2026-10-14
05:0xZ: "can we also queue a fix or the implementation of the daily briefing?
the robot complains that it doesn't exist". Author: the planning session.

## What exists today (read 2026-10-14 05:0xZ; verify before building)

- `brain/src/brain/integrations/briefing.py`: the FETCH half (task 12 D.3).
  `BRIEFING_SOURCES` (`:57`, a comma-separated URL list read from
  `~/.config/hexapod/integrations.env`, 600, never printed) is EMPTY, so the
  probe answers `no sources configured` (`:132`, an absence, not an error),
  the `briefing_fetch` job records "skipped, no sources configured" and
  nothing fills `state.briefing.cache` (`{fetched_at, sources, items, ok}`,
  `:62-70`, `ITEMS_PER_SOURCE` 20). The tool FAMILY is stubbed to nothing
  (`:31-34`): "a `briefing_read` tool over an empty cache would be the
  2026-06-21 failure with a new name".
- `mind/src/mind/briefing.py`: the SUMMARISE half's reader, written for the
  nightly (task 18 D): `cache()` reads `state.briefing.cache`, `FRESH_S` 6 h,
  `ITEM_LIMIT` 30, `prompt()` asks for 5 to 7 stories, `nightly()` writes
  `mind.briefing`. It has consumed nothing because the cache has never been
  filled.
- The Self block prints one sentence from `integration.briefing`
  (`context/blocks.py:856`, `render_self`), today "no sources configured";
  that sentence is what the robot repeats when asked for the news or the
  weather, which is the complaint Ryan hears.
- The old robot's shape (docs/rules/mind-faculties.md section 21,
  brain-core.md:551-552): `briefing-fetch` at `0 6,9,12,15,18,21`, weather
  (Environment Canada) plus RSS feeds plus calendars; `briefing-summarize`
  at `1 6,9,12,15,18,21` after the fetch, 5 to 7 stories, `today.md`; a
  read-only `briefing` tool that returned the file. REWRITE-PLAN 6.4: the
  summarize job runs on Tier A at priority 2 when there is a fresh cache and
  writes "no news today" otherwise.

## Steps

0. **The sources are the old robot's** (Ryan, 2026-10-14 05:1xZ, verbatim:
   "same sources as the RRRobot implementation had"; RYAN-DECISIONS 66).
   Three kinds in the old fetch (`RRRobot workspace-engines/scripts/update-cache.py`,
   read-only clone, on gx10-1 at `~/Repos/RRRobot`): (a) seventeen public RSS
   feeds in `workspace-engines/scripts/feeds.txt` (`name | url` per line;
   CBC BC and Canada, Daily Hive, three Pitchfork, four Reddit, Saanich News,
   Times Colonist, Victoria Buzz, BBC world, CHEK, Stereogum, Ars Technica;
   commit ae4c0d9); (b) Environment Canada citypage weather for Victoria,
   `VICTORIA_SITE_CODE = "s0000775"` from `EC_BASE =
   https://dd.weather.gc.ca/today/citypage_weather/BC/<HH>/` (the latest
   `*_MSC_CitypageWeather_s0000775_en.xml` in the current or previous UTC
   hour, parsed as XML: `currentConditions` and the forecasts), NOT an RSS
   feed; (c) calendars from a `calendars.txt` in the Mac's workspace, PRIVATE
   URLs not in any repo; RYAN, 2026-10-14 09:1xZ: "ah, leave the calendars out
   for now", so no calendar reader is built and 66 is closed on news and weather.
   THE ENV HALF, corrected on gx10-1's live read (05:3xZ, from
   `/health.integrations.credentials`): `~/.config/hexapod/integrations.env`
   DOES NOT EXIST on gx10-1 (exists false, all four keys false; no file in
   that directory carries HA_TOKEN; Home Assistant is not configured there),
   so the write is a CREATE at 0600 with one key, not a modify. The feed
   URLs (the URL half of the seventeen `name | url` lines, by a parser) can
   be placed BEFORE this brief lands, since the fetch half already takes
   URLs; the `weather:s0000775` entry is placed only AFTER step 3's parser
   accepts that scheme (today `BRIEFING_SOURCES` is URLs only, `:56`, and
   `grep -rl weather brain/src/brain/` is 0 files; an unknown entry would
   silently contribute nothing beside seventeen that work). gx10-1's
   classifier refused the brain.env write for decision 64 as a Secret-Store
   write on a bare write, so this create is expected to be refused the same
   way: gx10-1 prepares the script (reads feeds.txt, writes the file, prints
   counts only) and the line is Ryan's to type in gx10-1's session, budgeted
   now rather than discovered at the publish. THE AFTER-INSTRUMENT needs no
   code: `/health.integrations.credentials` prints `exists` and a four-key
   boolean map; the step line reads `exists` false -> true and
   `keys.BRIEFING_SOURCES` false -> true, and the probe's `no sources
   configured` ending.
1. **The summarise job** (AMENDED 2026-10-14 07:2xZ on gx10-2's read: the
   first wording, a `jobs.yaml` cron at `1 6,9,12,15,18,21` with `after:
   briefing_fetch`, would have CRASHED THE BRAIN AT BOOT, because
   `scheduler/jobs.py:170-173` validates every `after` name against the file
   and `briefing_fetch` is a RUNTIME job added by `integrations.attach`
   (`supervisor.py:285-297`), and after 147 B.2 the brain refuses to boot;
   and the cron ran 16 minutes BEFORE each fetch, since the live
   `FETCH_CRON` is `17 */3 * * *` (`briefing.py:85`), not the old robot's
   `0 6,9,...`, so the summary would have read the previous fetch's cache and
   never once the fetch it is named after). The job is added at RUNTIME
   beside the fetch with NO cron: `briefing_fetch`'s spec gains
   `triggers=("briefing_summarize",)` (`JobSpec.triggers`, implemented at
   `scheduler.py:381` and live at `jobs.yaml:48`, `boundary_0400 ->
   prefix_rewarm`), and `briefing_summarize` keeps `after=("briefing_fetch",)`
   resolved through the ledger (`scheduler.py:266-275`) so a summary can never
   precede a fetch however it was armed. `FETCH_CRON` is NOT changed (a
   separate decision about how often the robot fetches news, not in Ryan's
   ask). It calls `mind/briefing.py`'s existing prompt and digest
   path on Tier A at the ambient priority (REWRITE-PLAN 6.4's "priority 2"
   re-read against today's `AMBIENT_PRIORITY`, the gateway's speech hold and
   the abort-for-voice rule, so a summary never costs his turn); writes
   `state.briefing.summary` `{at, for_date, stories: [...], text_chars,
   sha}` when the cache is fresh (`FRESH_S`) and `{at, no_news: true, reason}`
   otherwise (REWRITE-PLAN's "no news today"); the TEXT of the summary is the
   robot's, not his, and may be stored whole; the fetched headlines are
   public text and may be stored (they already are, in the cache). One
   job, one row, one `ledger` row per run with counts (stories, items read,
   sources ok/failed), never the text. The nightly's existing reader keeps
   working unchanged.
2. **The `briefing` tool family**, registered ONLY when
   `state.briefing.summary` exists and is fresh (within 6 h of its `at`), and
   withdrawn when it goes stale, by `register_family` /
   `withdraw_family` on the registry (CORRECTED by gx10-2: `unregister_family`
   does not exist) (the `rest` family at `app.py:2188`
   is the shape): one read-only tool, `briefing_read`, returning the
   summary's stories (and the weather line first if a source is weather)
   with its `for_date` and age. With no fresh summary the family is ABSENT,
   so the model cannot call it and improvise over an empty cache (the
   2026-06-21 rule). Tool-name uniqueness is `register_family`'s own raise
   (CORRECTED by gx10-2: `reserved_names.py` is the list of names `enrol_face`
   will not take from a person, nothing to do with tools); the Self block's sentence changes with the state: "no
   sources configured" (today), "the briefing fetched at HH:MM, N stories,
   ask me" (fresh), "no news today: <reason>" (stale or failed), each a
   state the model can read, none an apology.
2b. **The fetch sends a User-Agent** (gx10-1's live finding at the first
   fill, 2026-10-14 08:1xZ): `briefing.py:119-121` builds its httpx client
   with no `headers=`, and cbc.ca stalls the read for `python-httpx/0.28.1`
   specifically (ReadTimeout at 2, 5 and 10 s; `Reachy/1.0 (briefing cache)`
   200 in 0.164 s, curl 200 in 0.081 s, an EMPTY UA 200 in 0.090 s). The
   port dropped the one header the old script set on purpose
   (`USER_AGENT = "Reachy/1.0 (briefing cache)"`); restore it as a module
   constant, asserted on the client by a test. RULED on the probe: it reads
   `sources[0]` only (`:129-148`) and stays so as a cheap liveness probe; the
   per-source ok/failed counts the fetch already records are the instrument
   for the other sixteen, and the family's registration keys on the
   SUMMARY's freshness (step 2), never on the probe.
3. **The fetch half gets the weather, the old way.** `BRIEFING_SOURCES`
   today is RSS only (`:165-180`, titles by regex). Port the old
   `fetch_weather` (update-cache.py:50-112, 63 lines; the forecast loop and
   the return sit below the brief's first range of :50-75): list the datamart hour
   directory, take the latest `_s0000775_en.xml`, parse `currentConditions`
   and the forecast periods with the stdlib XML parser, one weather item
   first in the cache row with `kind: weather`; the source is declared by a
   `weather:s0000775` entry in `BRIEFING_SOURCES` (a scheme the parser
   recognises, never a second env key). Timeouts and per-source errors as the
   module already does; a failed weather fetch is a recorded skip, not an
   exit 1 (the old script's one hard failure, deliberately not carried).
4. **Driven arms**: a fixture feed served from `tmp_path` through the real
   fetch handler, the real summariser against a stubbed Tier A digest, the
   family appearing and disappearing on freshness through the registry
   (the registry's own tests), the Self block's three sentences, the
   "no news today" row on a stale cache, and the tool's answer through the
   production tool loop. Red on the pre-fix tree where the arms assert the
   family present. No real network in tests (`test_no_outbound_sockets`).
5. **Live**: the first `briefing_fetch` after Ryan places the sources fills
   the cache; the next `briefing_summarize` writes the summary; the family
   registers; gx10-1's step line at the publish reads `state.briefing.cache`
   `ok` and `sources`, the first summary row's counts, and the family's
   presence on the registry (`/health` tools block), never the text.

## Acceptance

- Results 170 with the job's first live run (counts), the family's
  registration read from `/health`, the Self block's sentence per state, the
  driven arms, and the decision-66 status (placed or not).
- One four-gate receipt announced to gx10-1; the publishing restart gx10-1's.
- Report once at done.
