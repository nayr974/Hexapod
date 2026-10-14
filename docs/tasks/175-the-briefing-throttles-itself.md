# Task 175: the briefing fetch throttles itself (gx10-2, after 174)

Box: gx10-2 (`brain/src/brain/integrations/briefing.py` is brain code it
builds; no live unit on gx10-2 imports it, so the worktree rule is scoped
off there, task 111's ruling). gx10-1 publishes with a brain restart at the
next gated restart it takes. Results: `docs/results/175-the-briefing-throttles-itself.md`.
Author: the planning session, 2026-10-14, from gx10-1's results 170 section 12.
**Serves `docs/architecture/personality.md` section 9** (the hands: the briefing).

## The fault (read in the hour this brief was written)

- Results 170 section 12 (gx10-1): on the first real fill (13:17:03Z) 14 of
  18 sources answered ok. The four failures are three reddit feeds at 429 and
  one host at 403 with a 7,355-byte body. The four reddit URLs are adjacent in
  `BRIEFING_SOURCES`; the first answered 200 and the next three 429. That is
  our own request rate, and it repeats on every fire (`FETCH_CRON = "17 */3 *
  * *"`, briefing.py:100), so 3 of 18 sources are lost permanently.
- `fetch_handler`'s feed loop (briefing.py:624-641) is sequential and un-paced:
  `for url in probe.sources: response = await client.get(url, timeout=
  FETCH_TIMEOUT_S)`; nothing reads `Retry-After`, nothing spaces requests to
  one host, and a 429 is recorded as `ok False, status 429` and never retried.
- The client sends `USER_AGENT = "Reachy/1.0 (briefing cache)"` (briefing.py:
  130, set at :239). Reddit documents that generic or unidentified agents are
  rate-limited hard and asks for a descriptive agent naming the application;
  whether the 429s are the rate, the agent, or both is a measurement, not a
  guess, and it is step 1.
- What is NOT the fault: the per-source row already carries `status`, `bytes`,
  `truncated`, `items` on an HTTP answer (223029d9) and `error` as
  `TypeName: message` on an exception (briefing.py:619, :640; 3c8c9c75), so a
  timeout and a 403 are already distinguishable from the row. gx10-1's item
  (b) in its 15:5xZ report is refuted at the writer; build nothing for it.

## Steps

1. **Measure before changing.** From gx10-2, with the probe's own client
   (`BriefingProbe._open`, same agent, same timeouts), fetch four public
   reddit RSS feeds of your choosing back to back as the loop does today, and
   record per request: status, `Retry-After` if present, `X-Ratelimit-*`
   headers if present, elapsed. Then the same four with a 2 s gap between
   requests to the same host. Then the same four back to back with a
   descriptive agent (`Reachy/1.0 (+https://github.com/nayr974/Hexapod;
   briefing cache)` or the form reddit's API rules ask for). Record the
   three arms as a table (hosts, statuses, headers; never bodies). A 403 host
   with a large body is tried once with the descriptive agent and the status
   recorded; no further chase.
2. **Per-host pacing at the writer.** The feed loop keeps a last-request
   stamp per host (`_host(url)`) and awaits the gap before the next request to
   the same host; the gap is a module constant with the measured value and
   its arm cited in the comment. A 429 or 503 carrying `Retry-After` (seconds
   form; the HTTP-date form is treated as absent) is retried ONCE after that
   wait, bounded by a constant cap (so a hostile header cannot hold the job),
   and the row carries `retried: true` and the final status. The whole fetch
   stays bounded: state the worst-case duration (18 sources, every one
   retried at the cap) in the docstring and keep it under the job's own
   interval by a wide margin.
3. **The agent, if step 1 says so.** If the descriptive agent changes the
   reddit answer in step 1, `USER_AGENT` takes that form with the arm cited;
   if it does not, it stays and the results say so.
4. **Fixtures by calling the writer through `httpx.MockTransport`** (the seam
   `tests/rules/test_briefing_weather_and_family.py:183-275` already uses):
   a handler that answers 429 with `Retry-After: 1` on the second request to a
   host and 200 on the retry, asserting the row (`status 200, retried true`)
   and the gap observed by the handler's own stamps; a handler that answers
   429 for ever, asserting one retry and `ok False, status 429`; a handler
   that counts requests per host and asserts no two to one host inside the
   gap. Reverse-apply the loop change and show the first fixture's row
   reading `status 429` with no retry (the defect) in the results. The
   mind-loop clock is injected where the wait is measured; no `sleep` in a
   test.
5. **Receipt and hand-off.** Four gates on gx10-2 (replays skipped by count,
   named); announce the receipt to gx10-1 directly; gx10-1 publishes at its
   next gated brain restart, and the step line reads the first post-restart
   `briefing_fetch` fill's per-source `ok` count and the retried count
   against 170's 14 of 18.

## Amended 2026-10-14 17:1xZ (gx10-1's second sample and its cap read)

- **The cap is the larger fault.** `MAX_ITEMS = 100` truncates `collected` in
  FETCH ORDER: on the 16:17Z row 259 items were fetched, 100 kept, and eight
  sources (positions 8 to 18, the reddit 200 included) contributed 0; the
  briefing is cbc + dailyhive + pitchfork + weather by the accident of env-var
  order (gx10-1's table, results 170 section 12's correction). **Step 2b,
  engineering:** the 100 kept are taken round-robin across sources that
  yielded items (one from each in turn until the cap), so every answering
  source reaches the summary; `MAX_ITEMS` stays 100; the fixture asserts a
  18-source fill keeps items from every source and the per-source share
  differs by at most one. Which sources rank above others is RYAN-DECISIONS
  72, not this brief.
- **Reddit's limiter is one request per 60 s per host** (gx10-2's step 1,
  `x-ratelimit-remaining 0.0` after one request), so pacing four reddit feeds
  is 180 s against `FETCH_WALL_CAP_S`. Do not raise the wall cap for it: the
  per-host gap and the one Retry-After retry stay as step 2 says, bounded by
  the cap, and a source the cap leaves unfetched is recorded on its row as
  `skipped: wall_cap` (a recorded skip, never a silent absence). How many
  reddit feeds the list carries is decision 72 (recommended one); the env
  edit is gx10-1's on his word.
- **Two reading rules for step 1:** the 429s did NOT clear across the three
  hours between fires, so recovery is measured from a quiet start or it
  measures our own job; and the two boxes share one egress, so an arm on
  gx10-2 shares reddit's budget with gx10-1's live fetch at :17 every three
  hours and is timed away from it, the fire's stamp noted in the results.
  `ok` counts across fires compare two populations (14 then 15 with no code
  change); statuses are read per host.

## Ruled 2026-10-14 17:14Z (Ryan, decision 72, verbatim: "the top 5 from each source would be fine. Keep reddit feeds.")

- **Step 2b is now: the first FIVE items of every source that answered, in
  that feed's own order**, concatenated in source order (18 sources, at most
  90 items, under `MAX_ITEMS`, which stays). Not round-robin; a per-source
  constant `ITEMS_PER_SOURCE = 5` with his ruling cited. The fixture asserts
  exactly five from a 20-item source, all of a 3-item source, and no source
  dropped; reverse-apply shows positions 8-18 contributing 0.
- **All four reddit feeds stay.** So step 2's per-host pacing covers them at
  reddit's measured one request per 60 s per host, and `FETCH_WALL_CAP_S`
  RISES to cover 18 sources with four paced same-host requests plus one
  Retry-After retry each (state the arithmetic in the constant's comment;
  300 s is the expected order, still a small fraction of the three-hour
  interval). `skipped: wall_cap` stays as the recorded outcome if the cap
  is ever reached. The paragraph above saying the cap is not raised is
  superseded by his word.

## Out of scope

- The 403 host beyond one agent attempt (a site that blocks fetchers is its
  decision).
- Anything about the summary, the family or the schedule.

## Acceptance

- Results 175 with the three-arm table, the reverse-apply reading, the
  worst-case duration, the row-shape change named (both `row_keys` modules if
  a declared key set covers it; check `tests/rules/test_row_keys.py` first);
  the first live fill after publish with its ok count.
- Report once at done.
