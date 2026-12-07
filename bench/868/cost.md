# 868 cost read: does a wrong page cost the reply? (2026-12-07 16:2xZ, gx10-1, read-only)

The sample is 120 of the 357 live wrong draws (`live_size.md`), taken with `random.Random(8680).sample` (`cost_sample.json`). `cost.py` (run as in `live_size.md`) reads his turn and the robot's real reply, and renders the wrongly drawn page's section as it does now with `render_page_on_turn(room=100000)`. View and instruction lines are stripped, because all 120 turns predate 866's publish at 08:28Z. What the marker saw is in `cost_shown.jsonl`. The card is today's card, not necessarily the one that rode.

A blind marker (`cost_marking.md`) answered whether the reply used or leaned on the page (`cost_marks.jsonl`):
- yes 1 (turn 47833: "I'll take it over Sir Buddy Butt.", from the names card)
- no 89
- cannot tell 30, of which 20 had no reply and 10 only echo his "robot"

Token cost of the section (`approx_tokens`, `cost_tokens.json`): median 161, p90 173.

Time to first sound is not attributed per section in the logs. The Tier A stream_turn rows since 12-05 (n=9,245, uncached tokens 0–20,000) give a slope of 0.563 ms per uncached token. So the estimate is about 90 ms at the median and 97 ms at p90, on 1 turn of his in 6.3.
