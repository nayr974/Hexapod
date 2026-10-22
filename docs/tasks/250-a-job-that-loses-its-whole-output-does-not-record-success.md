# 250: a job that loses its whole output does not record success

Box: **gx10-2** (`brain/integrations/briefing.py` and the `jobs` writers); **gx10-1** publishes. Author: the planning session, 2026-10-22 11:30Z, on gx10-1's gates241 cost line (results 241's receipt part). Serves **`docs/architecture/personality.md` section 9** (the briefing is produced or its absence is visible, never a green blank) and section 14's rule. Third person. Order on gx10-2: after 244.

## The fault, measured (gx10-1, 2026-10-22 11:2xZ, from the ledger)

Inside the gates241 outage `briefing_fetch` fired 10:17:00.105Z, ran 185.5 s, 18 sources and 86 items, `jobs.last_status` success. `briefing_summarize` fired 10:20:05.623Z and wrote status `unavailable` with reason `TierUnavailable: tier a is not answering`, items 78, STORIES 0, then wrote status `success` 2.2 ms later. Ryan got no briefing this morning and every status a reader of `jobs` can see is green; the only trace is a ledger row whose status is a word that is not an error. (`boundary_0400` and `prefix_rewarm` fired at 11:00:00Z inside the same outage with a clean 119.3 ms success and no reason field, a reading that cannot tell a lost call from a made one; the same shape, recorded as the finding and not claimed either way.)

## Steps

0. **Re-read the premises** (every writer of `jobs.last_status` for the briefing legs and for `prefix_rewarm`; where `unavailable` is written and what writes `success` after it; whether any job's success is conditioned on its output being non-empty; 238's `Digest.newest` fallback and what the summary reads when the day's stories are 0). Record what does not reproduce.

1. **A job's status follows its output**: a summarise leg whose model call failed records a terminal status that is not `success` (`unavailable` stays the leg's `last_status`, with its reason and the counts items 78 / stories 0 on the row), the fetch leg's success stands because its output exists, and `prefix_rewarm` records whether its call reached the engine (a reason or a `TierUnavailable` on refusal), so a window's cost can count it. No retry policy changes here; 232's retry shape is reused if a retry is wanted.

2. **Tests**: a fixture with Tier A refusing (the gateway raising `TierUnavailable`) driven through the summarise leg asserting the terminal status and the counts on the row; a reverse-apply showing the pre-fix `success` after `unavailable`; the rewarm leg's refusal recorded.

3. **The read** (gx10-1): the next receipt window's cost line counts these rows by status, and the first morning after the landing reads the briefing's status against what reached Ryan.

## Acceptance

Results 250; receipt LIGHT by the classifier (brain), announced to gx10-1. The 9 row annotated.
