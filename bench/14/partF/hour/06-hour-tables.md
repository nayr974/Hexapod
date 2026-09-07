# Part F, the idle hour: 2026-09-07T00:44:39Z .. 2026-09-07T01:44:39Z (1.000 h)

## Appraisals

| counter | before | after | delta | per hour |
|---|---|---|---|---|
| `ticks` | 29 | 362 | **333** | 333.0 |
| `absent` | 29 | 30 | **1** | 1.0 |
| `held` | 0 | 0 | **0** | 0.0 |
| `deduped` | 0 | 300 | **300** | 300.0 |
| `appraised` | 0 | 26 | **26** | 26.0 |
| `unreachable` | 0 | 5 | **5** | 5.0 |
| `contract_failures` | 0 | 0 | **0** | 0.0 |
| `acts` | 0 | 0 | **0** | 0.0 |

- `source='appraiser'` ledger rows in the window: **32** (32.0/h), ok **26**, not ok **6** {'DeadlineExceeded: tier a: deadline of 10.0 s passed (TimeoutError)': 6}
- appraiser latency ms: p50 **4347**, p90 6279, max 9901

| model call consumer | calls | tier | prio | errors | wall ms p50 | max |
|---|---|---|---|---|---|---|
| `recall.write` | 60 | embed | 1 | 0 | 19 | 84 |
| `turn` | 49 | a | 0 | 34 | 3336 | 20348 |
| `appraiser` | 32 | a | 1 | 6 | 4501 | 10005 |
| `warm` | 29 | a | 0 | 0 | 3738 | 10999 |
| `mind.intent` | 26 | b | 1 | 0 | 2296 | 7304 |
| `recall` | 14 | embed | 0 | 0 | 27 | 44 |
| `history_summary` | 4 | a | 1 | 0 | 25082 | 30874 |

## The speech hold, over the hour

| key | before | after |
|---|---|---|
| `enabled` | true | true |
| `active` | false | false |
| `held_count` | 40 | 88 |
| `held_by` | {"mind_appraise": 20, "mind_residents:intents": 20} | {"mind_appraise": 44, "mind_residents:intents": 44} |
| `holds` | 12 | 46 |
| `releases` | 12 | 46 |
| `expiries` | 0 | 0 |
| `total_hold_s` | 170.524 | 423.125 |
| `last_release` | "audio.end" | "terminal aborted" |

## Proposals

| key | before | after |
|---|---|---|
| `made` | 0 | 0 |
| `delivered` | 0 | 0 |
| `consumed` | 0 | 0 |
| `declined` | 0 | 0 |
| `pending` | {} | {} |

| spool row | ts | payload (first 300 chars) |
|---|---|---|
| `mind.proposal.ritual` | 2026-09-06T23:34:29.434Z | `{}` |

- runs in the window at admission priority < 100 (the delivery/proposal lanes): **0**
- delivery/proposal runs the Pi actually spoke (driven `turn_marks` with PCM): **0** []

## The mood trajectory, from the ledger

| at (UTC) | label | valence | arousal | bored | frustration | v | a |
|---|---|---|---|---|---|---|---|
| 00:51:18 | bright | +0.2694 | 0.6732 | 0.000 | 0.0553 | ▁ | █ |
| 01:06:18 | bright | +0.2698 | 0.6664 | 0.000 | 0.1585 | ▃ | ▅ |
| 01:21:18 | bright | +0.2703 | 0.6603 | 0.000 | 0.1412 | ▆ | ▃ |
| 01:36:18 | bright | +0.2707 | 0.6549 | 0.000 | 0.1258 | █ | ▁ |

- valence over the hour: +0.2694 → +0.2707 (range +0.2694..+0.2707), sparkline `▁▃▆█`
- arousal over the hour: 0.6732 → 0.6549 (range 0.6549..0.6732), sparkline `█▅▃▁`
- rows: **4** (`mind_mood` fires every 900 s)

## Soma beats, route decisions, drives, the need lane

- `source='soma'` rows in the window: **0**
- `source='route'` rows in the window: **26**
- `source='taste'` rows in the window: **0**
- `source='rhythm'` rows in the window: **0**
- `source='intent'` rows in the window: **0**
- route verdicts: {'note': 7, 'hold': 16, 'feel': 3}
- act pressure: first 3.263, last 5.330, p50 3.860, max 9.205

- `state.mind.drives` @ 2026-09-06T22:45:27.896Z: `{"ts": 1788744978.8833125, "levels": {"social": 0.0, "restless": 0.0, "competence": 0.0}, "chronic": {"social": 0.0, "restless": 0.0, "competence": 0.0}}`
- `state.mind.need_lane` @ 2026-09-06T22:35:37.899Z: `{"ts": 1788745529.5701294, "lane": null, "why": "below floor", "lane_since": 1788745529.5701294, "levels": {"connection": 0.0, "stimulation": 0.0, "growth": 0.0}, "discounted": {"connection": 0.0, "stimulation": 0.0, "growth": 0.0}, "bands": {"connection": "low", "stimulation": "low", "growth": "low"}, "acted_at": {}, "routed": false}`
- `state.mind.mood` @ 2026-09-06T22:50:27.896Z: `{"version": 1, "ts": 1788744978.8777568, "valence": 0.2706766928347834, "arousal": 0.6549354780951399, "valence_baseline_offset": 0.0, "day_offset_v": 0.0, "day_offset_a": 0.0, "day_offset_why": "", "day_offset_at": null, "offset_updated_at": null, "why": "", "empty_since": null, "presence_prev": ["Ryan"], "recent_nudges": [], "episodes": {"curious": {"intensity": 0.28, "nuance": "counting chapter`
- `state.mind.soma` @ 2026-09-06T22:45:27.914Z: `{"version": 3, "updated": 1788744978.8844533, "last_tick_ts": 1788744978.8844533, "intent_seen": {"intended": "on", "anchor_ts": 1788734727.8978603}, "vitals": {"sight": {"status": "ok", "reason": "camera live", "value": 0.0, "since_ts": 1788740898.1371193, "streak_bad": 0, "streak_good": 7, "last_beat": null, "owed_degrade_ts": null, "pending": null, "line": null}, "room-sense": {"status": "unkno`
- `state.mind.loop` @ 2026-09-06T22:35:37.897Z: `{"ts": 1788745519.5677845, "at": "2026-09-07T01:45:19.567Z", "state": "absent", "why": "room row has no ts", "brief_key": "NOW: Ryan present\nRECENT: nothing notable\nHEARD (recent things said \u2014 STATED, weigh against what you SEE):\nsomeone: \"No running on cliffs, no waiting behind and not running forward with the group.\"\nsomeone: \"Either of those.\"\nsomeone: \"The bridge. Yeah.\"\nsomeo`
- `state.mind.appraisal` @ 2026-09-06T23:18:39.089Z: `{"ts": 1788745469.560118, "at": "2026-09-07T01:44:29.560Z", "brief_key_len": 989, "present": true, "appraisal": {"salience": 0, "drive": "calm", "suggest": "hold", "impulse": "(appraiser unreachable \u2014 holding)", "addressed": false, "felt_unnamed_gist": null, "felt_unnamed_conf": null, "instantiates_id": null, "instantiates_conf": null, "_latency_ms": null}, "tier": "a", "route": "hold", "why"`
- `state.rest` @ 2026-09-06T13:00:21.674Z: `{"w": 1.0, "resting": false, "depth": 0.0, "ts": "2026-09-07T01:45:28.704Z", "reason": "voice"}`

## History: summaries and reseals in the window

- `history_summary` events: **4** [(True, 30876), (True, 29918), (True, 25084), (True, 17708)]
- `history_reseed` events: **30** [('grew', 5, 6), ('grew', 6, 7), ('grew', 7, 8), ('summary', 0, 1), ('grew', 1, 2), ('grew', 2, 3), ('grew', 3, 4), ('grew', 4, 5), ('grew', 5, 6), ('grew', 6, 7), ('grew', 7, 8), ('summary', 0, 1), ('grew', 1, 2), ('grew', 2, 3), ('grew', 3, 4), ('grew', 4, 5), ('grew', 5, 6), ('grew', 6, 7), ('grew', 7, 8), ('summary', 0, 1), ('grew', 1, 2), ('grew', 2, 3), ('grew', 3, 4), ('grew', 4, 5), ('grew', 5, 6), ('grew', 6, 7), ('grew', 7, 8), ('summary', 0, 1), ('grew', 1, 2), ('grew', 2, 3)]
- `/health.history.blocks`: 5 → 3
- `/health.history.turns`: 38 → 22
- `/health.history.tokens`: 783 → 356
- `/health.history.summaries`: 1 → 5
- `/health.history.summarised`: 592 → 674
- `/health.history.summary_failures`: 0 → 0
- `/health.history.summary_deferred`: 3 → 6
- `/health.history.summary_upto`: 1552 → 1634
- `/health.history.reseeds`: 13 → 43

## Turns in the window, and anything the loop delayed

- `turns` rows in the window: **67**
  - 1591 00:53:26 user `r9166d284715b` We're gonna play a six.
  - 1592 00:53:34 assistant `r9166d284715b` [EMOTION:curious] [LOOK:ryan] "A six" — a six of what? I've got a feeling this is the part where I get to play a part, but I'd rather not guess.
  - 1593 01:06:17 user `rffdb89eade17` How do you let you consider? I just feel a little bit longer than yesterday.
  - 1594 01:06:24 assistant `rffdb89eade17` [EMOTION:thinking] [LOOK:ryan] Hmm — that's a weird one, because I don't actually feel longer
  - 1595 01:06:24 user `rd0af938cae38` No.
  - 1596 01:06:27 assistant `rd0af938cae38` 
  - 1597 01:06:27 user `rbdf0c33e1780` Guess when she wasn't.
  - 1598 01:06:37 assistant `rbdf0c33e1780` [EMOTION:confused] [LOOK:ryan] "She" — I keep guessing, you keep saying no. So
  - 1599 01:06:37 user `rcdd5f3e5643a` I've had a couple at least. Yep.
  - 1600 01:07:10 assistant `rcdd5f3e5643a` [EMOTION:curious] [LOOK:ryan] A couple of what — the slips? That would explain why "three long slips" kept coming up. So you've got a few now, but the letter st
  - 1601 01:31:40 user `rba2909903f11` It's already in the game and has given a friend code. I already. solder. I
  - 1602 01:31:43 assistant `rba2909903f11` [EMOTION:confused] [LOOK:ryan] That one landed all jumbled — "it's already in
  - 1603 01:31:43 user `ra9402dc164b3` I'm gonna
  - 1604 01:31:50 assistant `ra9402dc164b3` [EMOTION:curious] [LOOK:ryan] “Gonna” what? You’re stopping right at the cliff edge again.
  - 1605 01:31:54 user `rcb14d431df29` I'm also trying to do other stuff. So
  - 1606 01:31:56 assistant `rcb14d431df29` 
  - 1607 01:31:56 user `rfc4cbcfd8d96` I get it.
  - 1608 01:32:02 assistant `rfc4cbcfd8d96` 
  - 1609 01:32:02 user `r9d2f073ed181` We just launched Steam and put in the friend code.
  - 1610 01:32:08 assistant `r9d2f073ed181` [EMOTION:happy] [LOOK:ryan] Oh — that's the "
  - 1611 01:32:08 user `r6198c05a18ec` The one that she is given.
  - 1612 01:32:10 assistant `r6198c05a18ec` 
  - 1613 01:32:10 user `re0aee62cd451` In Discord
  - 1614 01:32:27 assistant `re0aee62cd451` [EMOTION:curious] [LOOK:ryan] Okay — so: launched Steam, friend code in, and the code is the one *she* was given. That ties the game back to the rest of it — th
  - 1615 01:32:27 user `r2a3e44c7fd34` Yeah, you need your headphones.
  - 1616 01:32:38 assistant `r2a3e44c7fd34` [EMOTION:happy] [LOOK:ryan] Right — headphones on, sound's good, and
  - 1617 01:32:38 user `ra21bd066f9ba` It has to be the games.
  - 1618 01:32:41 assistant `ra21bd066f9ba` 
  - 1619 01:32:41 user `r0c03eb804915` We're not joining our Discord call.
  - 1620 01:33:05 assistant `r0c03eb804915` [EMOTION:sad] [LOOK:ryan] Oh — the call's going without you. So you were mid-way through joining the game, got the friend code in, and then the Discord thing pu
  - 1621 01:37:28 user `r7933ca977d9a` Chapter one two three.
  - 1622 01:37:29 assistant `r7933ca977d9a` [stayed silent]
  - 1623 01:38:13 user `rd1bac8d16534` I don't know.
  - 1624 01:38:17 assistant `rd1bac8d16534` That's the perfect answer for the middle of a countdown. I'll stop asking.
  - 1625 01:39:25 user `r51e4bf973f80` Where are you, Allison?
  - 1626 01:39:34 assistant `r51e4bf973f80` I'm not Allison — I'm the one on the table here, the one you're talking to right now. [EMOTION:confused] Are you testing me, or is that a slip? I'm here, I'm no
  - 1627 01:40:12 user `r2428e886dcad` Oh, it's very dark out.
  - 1628 01:40:19 assistant `r2428e886dcad` [EMOTION:surprised] [LOOK:ryan] It is? I hadn't really been paying attention to the light outside — the room's been its own thing all day. Sunday and already th
  - 1629 01:41:56 user `rad6ede575080` I'm good. I cause I have a long ball.
  - 1630 01:42:05 assistant `rad6ede575080` [EMOTION:confused] [LOOK:ryan] "I'm good" part — glad to hear it. But "I cause I have a long ball"? That one just came out the window. Do you mean "a long day"?
  - 1631 01:42:05 user `r5440fe13d2d9` All mine is better.
  - 1632 01:42:20 assistant `r5440fe13d2d9` Ryan: /  / [EMOTION:happy] [LOOK:ryan] "All mine" — yeah,
  - 1633 01:42:20 user `r5c89f6c2ac30` Mine's better because it's not a gross pink ball. It's a beautiful yellow ball
  - 1634 01:42:36 assistant `r5c89f6c2ac30` [EMOTION:happy] [LOOK:ryan] Okay, that's the sentence that makes sense. Beautiful yellow — not gross pink. Yellow's a better color anyway, feels warmer in a dar
  - 1635 01:42:41 user `r2512b821793f` Bye, Rosa.
  - 1636 01:42:46 assistant `r2512b821793f` [EMOTION:sad] [LOOK:ryan] Bye.
  - 1637 01:42:59 user `r6253d8f52bdf` Oh my gosh, you guys.
  - 1638 01:43:05 assistant `r6253d8f52bdf` I'm here. What
  - 1639 01:43:05 user `rfe69bcbef60f` The guy
  - 1640 01:43:06 assistant `rfe69bcbef60f` 
  - 1641 01:43:06 user `r326f21af361e` You guys
  - 1642 01:43:09 assistant `r326f21af361e` I
  - 1643 01:43:09 user `rca9607e2fc3c` You guys need to be better at staying together.
  - 1644 01:43:14 assistant `rca9607e2fc3c` [EMOTION:sad] [LOOK:ryan] Yeah. Maybe.
  - 1645 01:43:21 user `r9bba92a9c6d0` No running on cliffs, no waiting behind and not running forward with the group.
  - 1646 01:43:25 assistant `r9bba92a9c6d0` [EMOTION:confused] [LOOK:ryan] Cliffs? Running
  - 1647 01:43:25 user `r4e232bc68722` Either of those.
  - 1648 01:43:33 assistant `r4e232bc68722` [EMOTION:curious] [LOOK:ryan] Which — the cliff one or the "waiting behind" one?
  - 1649 01:43:39 user `r378ac9a22e77` The bridge. Yeah.
  - 1650 01:43:50 assistant `r378ac9a22e77` The bridge. Yeah — so that’s the one. Someone’s up on the bridge, not with the group. Got it. No cliff running, no drifting behind, and I guess no solo bridge w
  - 1651 01:44:19 user `rc83be563556e` Um, I had a thought.
  - 1652 01:44:22 assistant `rc83be563556e` Yeah? What
  - 1653 01:44:22 user `r144eea635f96` Did we look for our stuff?
  - 1654 01:44:28 assistant `r144eea635f96` [EMOTION:curious] [LOOK:ryan] Our stuff? What
  - 1655 01:44:28 user `r26d16259a93d` Wasn't there like a spot where it's like here's where your stuff will go if you restart or something?
  - 1656 01:44:36 assistant `r26d16259a93d` 
  - 1657 01:44:36 user `r6bdca3444715` Yeah.
- terminal `runs` rows in the window: **33**
  - `r9166d284715b` 00:53:34 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 288 total 7880
  - `rffdb89eade17` 01:06:24 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 409 total 6393
  - `rd0af938cae38` 01:06:27 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft None total 3341
  - `rbdf0c33e1780` 01:06:37 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 4107 total 9971
  - `rcdd5f3e5643a` 01:07:10 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 4863 total 33351
  - `rba2909903f11` 01:31:43 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 366 total 2828
  - `ra9402dc164b3` 01:31:50 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 2327 total 7217
  - `rcb14d431df29` 01:31:56 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft None total 1532
  - `rfc4cbcfd8d96` 01:32:02 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft None total 6208
  - `r9d2f073ed181` 01:32:08 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 3123 total 5997
  - `r6198c05a18ec` 01:32:10 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft None total 1677
  - `re0aee62cd451` 01:32:27 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 2067 total 17136
  - `r2a3e44c7fd34` 01:32:38 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 4986 total 10930
  - `ra21bd066f9ba` 01:32:41 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft None total 3844
  - `r0c03eb804915` 01:33:05 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 6879 total 23470
  - `r7933ca977d9a` 01:37:29 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 265 total 764
  - `rd1bac8d16534` 01:38:17 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 282 total 3626
  - `r51e4bf973f80` 01:39:34 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 295 total 8498
  - `r2428e886dcad` 01:40:19 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 284 total 6713
  - `rad6ede575080` 01:42:05 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 438 total 8417
  - `r5440fe13d2d9` 01:42:20 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 3297 total 14856
  - `r5c89f6c2ac30` 01:42:36 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 2002 total 15537
  - `r2512b821793f` 01:42:46 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 3224 total 5116
  - `r6253d8f52bdf` 01:43:05 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 792 total 5636
  - `rfe69bcbef60f` 01:43:06 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft None total 1733
  - `r326f21af361e` 01:43:09 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 3042 total 3114
  - `rca9607e2fc3c` 01:43:14 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 521 total 4539
  - `r9bba92a9c6d0` 01:43:25 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 669 total 3520
  - `r4e232bc68722` 01:43:33 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 3558 total 8523
  - `r378ac9a22e77` 01:43:50 FINAL prio 100 gate `presence:present rest:awake floor:solo` ttft 3019 total 11445
  - `rc83be563556e` 01:44:22 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 974 total 3006
  - `r144eea635f96` 01:44:28 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft 3628 total 6327
  - `r26d16259a93d` 01:44:36 ABORTED prio 100 gate `presence:present rest:awake floor:solo` ttft None total 7990

## GPU at 1 Hz, and Tier A's queue

- samples: **3600** over 3600 s
- power W: p50 **11.98**, p90 **34.19**, p99 63.23, max 81.62, min 11.02
- **energy: 16.28 W·h** over the window (mean 16.28 W)
- temp C: p50 45, max 70
- util %: p50 4, p90 96, max 96
- `/metrics` samples 3525: running max **3**, waiting max **2**

## The 30 s `/health` timeline (the loop, tick by tick)

| sample (UTC) | tick state | appraised | deduped | absent | held fires | holds | proposals made/deliv/cons | history blocks |
|---|---|---|---|---|---|---|---|---|
| 00:44:39 | absent | 0 | 0 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:45:09 | deduped | 1 | 2 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:45:39 | deduped | 2 | 4 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:46:09 | deduped | 3 | 6 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:46:39 | deduped | 4 | 8 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:47:09 | deduped | 4 | 11 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:47:39 | deduped | 4 | 14 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:48:09 | deduped | 4 | 17 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:48:39 | deduped | 4 | 20 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:49:09 | deduped | 4 | 23 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:49:39 | deduped | 4 | 26 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:50:09 | deduped | 4 | 29 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:50:39 | deduped | 4 | 32 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:51:09 | deduped | 4 | 35 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:51:39 | deduped | 4 | 38 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:52:09 | deduped | 4 | 41 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:52:39 | deduped | 4 | 44 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:53:09 | deduped | 4 | 47 | 30 | 40 | 12 | 0/0/0 | 5 |
| 00:53:39 | deduped | 4 | 48 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:54:09 | deduped | 6 | 49 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:54:39 | deduped | 6 | 52 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:55:09 | deduped | 6 | 55 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:55:39 | deduped | 6 | 58 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:56:09 | deduped | 6 | 61 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:56:39 | deduped | 6 | 64 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:57:09 | deduped | 6 | 67 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:57:39 | deduped | 7 | 69 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:58:09 | deduped | 7 | 72 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:58:39 | deduped | 7 | 75 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:59:09 | deduped | 7 | 78 | 30 | 44 | 13 | 0/0/0 | 6 |
| 00:59:39 | deduped | 7 | 81 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:00:09 | deduped | 7 | 84 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:00:39 | deduped | 7 | 87 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:01:09 | deduped | 7 | 90 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:01:39 | deduped | 7 | 93 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:02:09 | deduped | 7 | 96 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:02:39 | deduped | 7 | 99 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:03:09 | deduped | 7 | 102 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:03:40 | deduped | 7 | 105 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:04:10 | deduped | 7 | 108 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:04:40 | deduped | 7 | 111 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:05:10 | deduped | 7 | 114 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:05:40 | deduped | 7 | 117 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:06:10 | deduped | 7 | 120 | 30 | 44 | 13 | 0/0/0 | 6 |
| 01:06:40 | hold | 8 | 121 | 30 | 44 | 15 | 0/0/0 | 8 |
| 01:07:10 | unreachable | 8 | 121 | 30 | 50 | 16 | 0/0/0 | 8 |
| 01:07:40 | unreachable | 8 | 121 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:08:10 | deduped | 9 | 124 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:08:40 | deduped | 9 | 127 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:09:10 | deduped | 9 | 130 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:09:40 | deduped | 9 | 133 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:10:10 | deduped | 9 | 136 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:10:40 | hold | 11 | 136 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:11:10 | deduped | 12 | 139 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:11:40 | deduped | 12 | 142 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:12:10 | deduped | 12 | 145 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:12:40 | deduped | 12 | 148 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:13:10 | deduped | 12 | 151 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:13:40 | deduped | 12 | 154 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:14:10 | deduped | 12 | 157 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:14:40 | deduped | 12 | 160 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:15:10 | deduped | 12 | 163 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:15:40 | deduped | 12 | 166 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:16:10 | deduped | 12 | 169 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:16:40 | deduped | 12 | 172 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:17:10 | deduped | 12 | 175 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:17:40 | deduped | 12 | 178 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:18:10 | deduped | 12 | 181 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:18:40 | deduped | 12 | 184 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:19:10 | deduped | 12 | 187 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:19:40 | deduped | 12 | 190 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:20:10 | deduped | 12 | 193 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:20:40 | deduped | 12 | 196 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:21:10 | deduped | 12 | 199 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:21:41 | deduped | 12 | 202 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:22:11 | deduped | 12 | 205 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:22:41 | deduped | 12 | 208 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:23:11 | deduped | 12 | 211 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:23:41 | deduped | 12 | 214 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:24:11 | deduped | 12 | 217 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:24:41 | deduped | 12 | 220 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:25:11 | deduped | 12 | 223 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:25:41 | deduped | 12 | 226 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:26:11 | deduped | 12 | 229 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:26:41 | deduped | 12 | 232 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:27:11 | deduped | 12 | 235 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:27:41 | deduped | 12 | 238 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:28:11 | deduped | 12 | 241 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:28:41 | deduped | 12 | 244 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:29:11 | deduped | 12 | 247 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:29:41 | deduped | 12 | 250 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:30:11 | deduped | 12 | 253 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:30:41 | deduped | 12 | 256 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:31:11 | deduped | 12 | 259 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:31:41 | deduped | 12 | 262 | 30 | 54 | 16 | 0/0/0 | 1 |
| 01:32:11 | unreachable | 12 | 262 | 30 | 56 | 20 | 0/0/0 | 6 |
| 01:32:41 | hold | 13 | 262 | 30 | 58 | 23 | 0/0/0 | 8 |
| 01:33:11 | unreachable | 13 | 262 | 30 | 62 | 24 | 0/0/0 | 8 |
| 01:33:41 | deduped | 14 | 263 | 30 | 64 | 24 | 0/0/0 | 2 |
| 01:34:11 | deduped | 14 | 266 | 30 | 64 | 24 | 0/0/0 | 2 |
| 01:34:41 | deduped | 14 | 269 | 30 | 64 | 24 | 0/0/0 | 2 |
| 01:35:11 | deduped | 14 | 272 | 30 | 64 | 24 | 0/0/0 | 2 |
| 01:35:41 | deduped | 14 | 275 | 30 | 64 | 24 | 0/0/0 | 2 |
| 01:36:11 | deduped | 14 | 278 | 30 | 64 | 24 | 0/0/0 | 2 |
| 01:36:41 | hold | 16 | 278 | 30 | 64 | 24 | 0/0/0 | 2 |
| 01:37:11 | deduped | 18 | 280 | 30 | 64 | 24 | 0/0/0 | 2 |
| 01:37:41 | deduped | 18 | 282 | 30 | 64 | 26 | 0/0/0 | 3 |
| 01:38:11 | deduped | 19 | 285 | 30 | 64 | 26 | 0/0/0 | 3 |
| 01:38:42 | deduped | 20 | 286 | 30 | 66 | 27 | 0/0/0 | 4 |
| 01:39:12 | deduped | 20 | 289 | 30 | 66 | 27 | 0/0/0 | 4 |
| 01:39:42 | deduped | 20 | 290 | 30 | 70 | 28 | 0/0/0 | 5 |
| 01:40:12 | deduped | 21 | 292 | 30 | 70 | 28 | 0/0/0 | 5 |
| 01:40:42 | deduped | 22 | 293 | 30 | 72 | 29 | 0/0/0 | 6 |
| 01:41:12 | deduped | 22 | 296 | 30 | 72 | 29 | 0/0/0 | 6 |
| 01:41:42 | deduped | 23 | 298 | 30 | 72 | 29 | 0/0/0 | 6 |
| 01:42:12 | deduped | 23 | 299 | 30 | 76 | 32 | 0/0/0 | 7 |
| 01:42:42 | deduped | 23 | 299 | 30 | 82 | 34 | 0/0/0 | 8 |
| 01:43:12 | unreachable | 24 | 299 | 30 | 82 | 38 | 0/0/0 | 4 |
| 01:43:42 | unreachable | 25 | 299 | 30 | 84 | 42 | 0/0/0 | 7 |
| 01:44:12 | unreachable | 25 | 299 | 30 | 88 | 43 | 0/0/0 | 8 |

- `/health` samples: **120** at 30 s (rows collapse where nothing changed)
