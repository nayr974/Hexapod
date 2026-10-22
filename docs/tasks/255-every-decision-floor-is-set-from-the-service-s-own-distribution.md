# 255: every decision floor is set from the service's own distribution, and `addressed` is asked

Box: **gx10-2** (`brain/decision/questions.py`, `brain/social/decide.py`, `brain/decision/client.py`); **gx10-1** runs the held-out measurement and publishes. Author: the planning session, 2026-10-22 20:37Z, on gx10-1's control read for decision 99 (results 253's 5.4 part, 76ce26a1). Serves **`docs/architecture/personality.md` section 2.5** (the addressed classification) and section 3.3 (the decision engine's four questions), and section 14's rule. Third person. Order on gx10-2: FIRST, before 254.

## The fault, measured (gx10-1, 2026-10-22 20:4xZ; the queries in results 253's 5.4 part)

`SELECT json_extract(json,'$.kind'), COUNT(*) FROM ledger WHERE json_extract(json,'$.event')='social.decision' GROUP BY 1` reads worth 598, response 23, addressed 0: the `addressed` question has NEVER decided in production, so 158's audit row ('it classifies and writes rows on the robot') is false and the 2.5 row is corrected. And no question on this service has ever reached 0.9: 498 live decisions over nine days, maximum `top_p` 0.8326. `worth` (floor 0.8) has NEVER cleared its floor in 598 decisions since 2026-10-13 (0.3534 to 0.7088, median 0.4036, deciles 0.385 to 0.443, a nearly flat distribution over its options; every row `consumed: false`), so the decision engine changed nothing the robot did for nine days. `response` is the positive control: 2 of 10 clear 0.8 and read `consumed: true`, so the consumer works and the zeros are the floors. `dismissal` (0.9) 0 of 40. The service is a classifier over a closed option set (`client.py:476` reads a probability map; identical input gives identical `top_p` to sixteen figures), so its probabilities are a per-question calibration, not confidence in the sense the floors assumed.

## Steps

0. **Re-read the premises** (why `addressed` is never asked: the caller 158 built, whether it is wired on the voice path or sits behind a knob or a constructor nobody calls, the `Gate.decide` shape; what each unconsumed question leaves the robot doing today, per `questions.py`'s 'both leave the robot on today's path'; whether `decide.py:340`'s `replace(..., consumed=False)` forces the `worth` zeros independently of the floor, which 253's results say is unsettled; the service's probability shape per question). Record what does not reproduce.

1. **`addressed` asked**: the voice path puts the question on every turn in SHADOW as 158 intended, writing its row with the probability map, so a distribution exists before any floor is chosen. No gate consumes it until step 3.

2. **Held-out sets, one per question**, twenty constructed items each (ten positives, ten false friends in the question's own terms), fixed in results 255 BEFORE any call, disjoint from 253's twenty; run by gx10-1 against the service directly (the service is on gx10-2; a gx10-2 receipt window is a hard exclusion), each asked twice (the reproducibility clause stated in pairs, and noted as vacuous for a classifier, kept for the day the service changes).

3. **Floors from the distribution**: for each question the floor is the lowest value that rejects every false friend in its held-out set with a stated margin, written into `DEFAULT_MIN_P` with the set, the date and the figure in the comment, and the env knobs kept; where no floor separates the positives from the false friends (a flat distribution, `worth`'s shape), the question is recorded as not yet usable and stays unconsumed by design rather than by accident, with a row that says so. The dismissal's floor also carries Ryan's asymmetry (RYAN-DECISIONS 99: err toward talking).

4. **An inert floor announces itself**: a question whose floor has not been cleared in N decisions (N from its rate, about a day's worth) writes one row and raises a line on `/health.social.decision` naming the question, its floor and its observed maximum, so a copied floor cannot sit silent for nine days again.

5. **Tests**: each floor pinned to its set's figure; a fixture feeding a flat distribution asserts the not-usable row; the inert-floor line driven at N and at N minus one; the `addressed` row written on a fixture voice turn.

6. **The read** (gx10-1, after the publish): a week of `social.decision` rows per question, cleared against total, beside the before-figures above.

## Acceptance

Results 255; receipt by the classifier (brain; FULL if a row key is added), announced to all three sessions. The 2.5 and 3.3 rows annotated. RYAN-DECISIONS 99 points here.
