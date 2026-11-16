# 499 step 0: each finding since 2026-11-16T01:33:33Z, read off gx10-1's store

Read-only (`sqlite3.connect("file:...hexapod.db?mode=ro", uri=True)`), box clock
2026-11-16T06:18:13Z. Commands: `scp bench/499/read_findings.py ryan@192.168.88.1:/tmp/x.py && ssh ryan@192.168.88.1 'python3 /tmp/x.py'`
(goals.lookup, agenda.*, interests.fed, social.act); `read_openings.py` the same way
(social.opening, social.initiate occasions, person.enter/leave key id:Ryan, his
turns source IN ('voice','web')), its JSON then `python3 bench/499/reconstruct.py out.json`.
Mute: `ledger` rows `robot_action` mute 04:23:33Z and 05:33:40Z (console), released
04:25:20Z (`body.mute_released`, on leave) and 05:55:06Z (`state.mute.updated_at`).

**The gate's per-candidate decision is not on the ledger** (`social.initiate` carries
counts per occasion only), so `want` and `floor` below are RECONSTRUCTED from the
live code's terms: value 6.0 (`VALUE_BY_ORIGIN["goal"]`, no motive gain row for
`goal`, no cooling), pressure (`candidates.press`: 0.02/s, gap cap 60 s, half-life
300 s, accrued on `cost` only), dampers (his turn 22 fading over 120 s; mute and
post-unmute 20 for 1800 s), floor = rung 4's 8.0 x 1 (untargeted) + `said` (the
one unprompted line, 01:51:10Z, W_SAID 6, half-life 1800 s) + `goal_raised` bar
(last_proactive_at 2026-11-12T07:29Z: ~0). `moment`: an occasion that drained 9+
agenda items was an attentive tick (the finding due); 3-4 was `any` (not due).

| finding (goal) | stored | agenda item | from his turn | spoken |
|---|---|---|---|---|
| A anti-static (investigate anti static solutions for mtg matte; closed 01:33:36Z) | 01:31:37Z (row 01:33:33Z) | a11934d4, value 6.0, attentive_episode, never raised | yes (t25760..) | no |
| B MTG anti-static comparison (engage with the unboxed star trek mtg starter se) | 04:42:22Z (row 04:43:52Z) | 44b0dc94, same | yes (t24392, t24396) | no |
| C VG web (verify if vg refers to the same person on 2026 1) | 05:01:07Z (row 05:02:57Z) | 579a6a12, same | no (interest i5) | no |
| D sleeve recall (identify the specific matte sleeve brand ryan pr) | 05:36:23Z (row 05:37:48Z) | a1d1b5d4, same | yes (t26030) | no |

`state.mind.agenda.raised` and `raised_at`: `{}`. No `agenda.raised` row of origin `goal`.
Summary: at his arrivals with nobody attending the moment was `any` and no finding
was due; at the attentive openings each was refused `cost` (6.0 + pressure against
8.0 + said), `no_drive` under his turn's damper and the mute/post-unmute damper
(04:22-04:55Z, 05:33Z on), or `resting`/`booting`/`asleep` by rule. One
reconstructed clear (A at 03:06:27Z, when he had left) coincides with that
occasion's 3 `posterior` refusals: the welcome draw.


## A anti-static (his turns): item created 01:31:37Z, value 6.0, best_moment attentive_episode
| opening (UTC) | kind | who | moment / offered | want (value+pressure) | dampers | floor (8 + said) | verdict (row's refusals) | Ryan (person.enter) |
|---|---|---|---|---|---|---|---|---|
| 01:33:36 | arrival | tr:e9a6ce | any: not due |  | 0.0 | 8.00 | not offered (moment any) ({'acted_this_episode': 15, 'cost': 2, 'posterior': 1}) | in |
| 01:34:49 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 0.0 | 8.00 | cost ({'cost': 28, 'posterior': 1}) | in |
| 01:34:49 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 0.0 | 8.00 | cost ({'cost': 28, 'posterior': 1}) | in |
| 01:51:06 | quiet_settled | id:Ryan | attentive: offered | 6.00 | 0.0 | 8.00 | cost ({'acted_this_episode': 26, 'cost': 1}) | in |
| 01:51:09 | attentive_episode | anon:450ed9 | attentive: offered | 7.19 | 0.0 | 8.00 | cost ({'acted_this_episode': 2, 'cost': 26}) | in |
| 01:51:10 | arrival | anon:450ed9 | attentive: offered | 7.25 | 0.0 | 8.00 | cost ({'acted_this_episode': 8, 'cost': 19}) | in |
| 01:55:06 | quiet_settled | id:Ryan | attentive: offered | 6.73 | 0.0 | 13.48 | cost ({'cost': 29}) | in |
| 01:55:45 | arrival | anon:474f14 | attentive: offered | 7.76 | 0.0 | 13.40 | cost ({'cost': 28}) | in |
| 01:56:04 | attentive_episode | anon:474f14 | attentive: offered | 8.43 | 0.0 | 13.36 | cost ({'acted_this_episode': 19, 'cost': 7, 'posterior': 1}) | in |
| 01:56:43 | arrival | anon:450ed9 | attentive: offered | 8.57 | 0.0 | 13.28 | cost ({'acted_this_episode': 2, 'cost': 26}) | in |
| 01:57:59 | attentive_episode | anon:474f14 | attentive: offered | 8.81 | 0.0 | 13.13 | cost ({'cost': 28}) | in |
| 01:58:33 | attentive_episode | anon:474f14 | attentive: offered | 9.71 | 0.0 | 13.06 | cost ({'acted_this_episode': 2, 'cost': 26}) | in |
| 02:03:46 | attentive_episode | anon:474f14 | any: not due |  | 0.0 | 12.49 | not offered (moment any) ({'resting': 19}) | left |
| 02:05:15 | arrival | anon:474f14 | any: not due |  | 0.0 | 12.33 | not offered (moment any) ({'resting': 25}) | left |
| 02:27:06 | arrival | anon:450ed9 | any: not due |  | 0.0 | 10.62 | not offered (moment any) ({'booting': 18}) | in |
| 02:27:10 | arrival | anon:450ed9 | any: not due |  | 0.0 | 10.61 | not offered (moment any) ({'booting': 18, 'cost': 1}) | in |
| 02:37:28 | arrival | anon:474f14 | any: not due |  | 0.0 | 10.06 | not offered (moment any) ({'cost': 8}) | left |
| 02:38:07 | attentive_episode | anon:474f14 | attentive: offered | 6.02 | 0.0 | 10.03 | cost ({'acted_this_episode': 18, 'cost': 11}) | left |
| 02:40:24 | attentive_episode | id:Ryan | attentive: offered | 6.89 | 0.0 | 9.92 | cost ({'cost': 35}) | left |
| 02:44:11 | attentive_episode | anon:474f14 | attentive: offered | 7.23 | 0.0 | 9.76 | cost ({'cost': 38}) | left |
| 02:44:16 | attentive_episode | anon:450ed9 | attentive: offered | 8.41 | 0.0 | 9.76 | cost ({'cost': 38}) | in |
| 02:44:16 | arrival | anon:450ed9 | attentive: offered | 8.50 | 0.0 | 9.76 | cost ({'cost': 38}) | in |
| 02:44:51 | attentive_episode | anon:474f14 | attentive: offered | 8.31 | 0.0 | 9.74 | cost ({'cost': 39}) | in |
| 02:45:11 | attentive_episode | anon:474f14 | attentive: offered | 8.87 | 0.0 | 9.72 | cost ({'cost': 39}) | in |
| 02:46:46 | attentive_episode | id:Ryan | attentive: offered | 8.63 | 0.0 | 9.66 | cost ({'cost': 40}) | in |
| 02:53:18 | attentive_episode | id:Ryan | attentive: offered | 7.55 | 0.0 | 9.43 | cost ({'cost': 42}) | in |
| 02:56:27 | attentive_episode | id:Ryan | attentive: offered | 7.78 | 0.0 | 9.33 | cost ({'cost': 45}) | in |
| 03:03:47 | attentive_episode | id:Ryan | attentive: offered | 7.08 | 0.0 | 9.12 | cost ({'acted_this_episode': 9, 'cost': 37}) | in |
| 03:04:53 | arrival | anon:450ed9 | attentive: offered | 7.96 | 0.0 | 9.09 | cost ({'cost': 46}) | in |
| 03:05:04 | attentive_episode | id:Ryan | attentive: offered | 9.07 | 0.0 | 9.09 | cost ({'cost': 46}) | in |
| 03:06:08 | activity_change | None | attentive: offered | 8.85 | 0.0 | 9.06 | cost ({'cost': 43}) | left |
| 03:06:27 | attentive_episode | anon:474f14 | attentive: offered | 9.88 | 0.0 | 9.05 | act/posterior by welcome ({'cost': 40, 'posterior': 3}) | left |
| 03:10:11 | arrival | anon:450ed9 | any: not due |  | 0.0 | 8.97 | not offered (moment any) ({'resting': 6}) | in |
| 03:13:02 | attentive_episode | id:Ryan | attentive: offered | 7.56 | 0.0 | 8.91 | resting (rule) ({'resting': 41}) | in |
| 04:22:21 | ? |  | attentive: offered | 6.00 | 20.0 | 8.18 | no_drive ({'no_drive': 42}) | in |
| 04:22:21 | arrival | anon:474f14 | attentive: offered | 6.00 | 19.9 | 8.18 | no_drive ({'no_drive': 42}) | in |
| 04:25:47 | arrival | anon:450ed9 | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.17 | no_drive ({'cost': 2, 'no_drive': 42}) | in |
| 04:25:56 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.17 | no_drive ({'cost': 2, 'no_drive': 42}) | in |
| 04:27:06 | activity_change | id:Ryan | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.16 | no_drive ({'cost': 1, 'no_drive': 10}) | in |
| 04:29:51 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.15 | no_drive ({'no_drive': 41}) | in |
| 04:31:05 | activity_change | id:Ryan | any: not due |  | 20.0 +post_unmute20 | 8.15 | not offered (moment any) ({'no_drive': 2}) | in |
| 04:32:22 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.14 | no_drive ({'no_drive': 42}) | in |
| 04:35:03 | arrival | anon:450ed9 | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.14 | no_drive ({'no_drive': 42}) | in |
| 04:35:27 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.13 | no_drive ({'no_drive': 42}) | in |
| 04:37:25 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.13 | no_drive ({'cost': 1, 'no_drive': 40}) | in |
| 04:39:06 | activity_change | id:Ryan | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.12 | no_drive ({'cost': 1, 'no_drive': 9}) | in |
| 04:41:06 | activity_change | id:Ryan | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.12 | no_drive ({'cost': 1, 'no_drive': 9}) | in |
| 04:45:43 | arrival | anon:450ed9 | any: not due |  | 20.0 +post_unmute20 | 8.11 | not offered (moment any) ({'cost': 1, 'no_drive': 32}) | in |
| 04:47:55 | arrival | tr:522915 | any: not due |  | 20.0 +post_unmute20 | 8.10 | not offered (moment any) ({'no_drive': 32}) | in |
| 04:49:00 | attentive_episode | anon:450ed9 | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.10 | no_drive ({'no_drive': 42}) | left |
| 04:49:00 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.10 | no_drive ({'no_drive': 42}) | left |
| 04:59:13 | arrival | anon:450ed9 | any: not due |  | 0.0 | 8.08 | not offered (moment any) ({'acted_this_episode': 29, 'cost': 1, 'posterior': 1}) | in |
| 05:00:46 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 0.0 | 8.08 | cost ({'acted_this_episode': 9, 'cost': 32}) | in |
| 05:03:07 | attentive_episode | id:Ryan | attentive: offered | 6.87 | 0.0 | 8.07 | cost ({'cost': 47}) | in |
| 05:05:34 | attentive_episode | id:Ryan | attentive: offered | 7.47 | 0.0 | 8.07 | cost ({'cost': 47}) | in |
| 05:33:31 | attentive_episode | id:Ryan | attentive: offered | 6.06 | 20.2 | 8.04 | no_drive ({'no_drive': 39}) | in |
| 05:39:10 | activity_change | id:Ryan | attentive: offered | 6.03 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 13}) | in |
| 05:43:59 | arrival | anon:450ed9 | attentive: offered | 6.01 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 40}) | in |
| 05:44:28 | attentive_episode | id:Ryan | attentive: offered | 6.01 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 41}) | in |
| 05:48:09 | activity_change | id:Ryan | attentive: offered | 6.01 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 13}) | in |

## B MTG engage (his turns): item created 04:42:22Z, value 6.0, best_moment attentive_episode
| opening (UTC) | kind | who | moment / offered | want (value+pressure) | dampers | floor (8 + said) | verdict (row's refusals) | Ryan (person.enter) |
|---|---|---|---|---|---|---|---|---|
| 04:45:43 | arrival | anon:450ed9 | any: not due |  | 20.0 +post_unmute20 | 8.11 | not offered (moment any) ({'cost': 1, 'no_drive': 32}) | in |
| 04:47:55 | arrival | tr:522915 | any: not due |  | 20.0 +post_unmute20 | 8.10 | not offered (moment any) ({'no_drive': 32}) | in |
| 04:49:00 | attentive_episode | anon:450ed9 | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.10 | no_drive ({'no_drive': 42}) | left |
| 04:49:00 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 20.0 +post_unmute20 | 8.10 | no_drive ({'no_drive': 42}) | left |
| 04:59:13 | arrival | anon:450ed9 | any: not due |  | 0.0 | 8.08 | not offered (moment any) ({'acted_this_episode': 29, 'cost': 1, 'posterior': 1}) | in |
| 05:00:46 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 0.0 | 8.08 | cost ({'acted_this_episode': 9, 'cost': 32}) | in |
| 05:03:07 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 0.0 | 8.07 | cost ({'cost': 47}) | in |
| 05:05:34 | attentive_episode | id:Ryan | attentive: offered | 6.85 | 0.0 | 8.07 | cost ({'cost': 47}) | in |
| 05:33:31 | attentive_episode | id:Ryan | attentive: offered | 6.04 | 20.2 | 8.04 | no_drive ({'no_drive': 39}) | in |
| 05:39:10 | activity_change | id:Ryan | attentive: offered | 6.02 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 13}) | in |
| 05:43:59 | arrival | anon:450ed9 | attentive: offered | 6.01 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 40}) | in |
| 05:44:28 | attentive_episode | id:Ryan | attentive: offered | 6.01 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 41}) | in |
| 05:48:09 | activity_change | id:Ryan | attentive: offered | 6.01 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 13}) | in |

## C VG verify (interest): item created 05:01:07Z, value 6.0, best_moment attentive_episode
| opening (UTC) | kind | who | moment / offered | want (value+pressure) | dampers | floor (8 + said) | verdict (row's refusals) | Ryan (person.enter) |
|---|---|---|---|---|---|---|---|---|
| 05:03:07 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 0.0 | 8.07 | cost ({'cost': 47}) | in |
| 05:05:34 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 0.0 | 8.07 | cost ({'cost': 47}) | in |
| 05:33:31 | attentive_episode | id:Ryan | attentive: offered | 6.02 | 20.2 | 8.04 | no_drive ({'no_drive': 39}) | in |
| 05:39:10 | activity_change | id:Ryan | attentive: offered | 6.01 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 13}) | in |
| 05:43:59 | arrival | anon:450ed9 | attentive: offered | 6.01 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 40}) | in |
| 05:44:28 | attentive_episode | id:Ryan | attentive: offered | 6.01 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 41}) | in |
| 05:48:09 | activity_change | id:Ryan | attentive: offered | 6.00 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 13}) | in |

## D matte brand (his turn): item created 05:36:23Z, value 6.0, best_moment attentive_episode
| opening (UTC) | kind | who | moment / offered | want (value+pressure) | dampers | floor (8 + said) | verdict (row's refusals) | Ryan (person.enter) |
|---|---|---|---|---|---|---|---|---|
| 05:39:10 | activity_change | id:Ryan | attentive: offered | 6.00 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 13}) | in |
| 05:43:59 | arrival | anon:450ed9 | attentive: offered | 6.00 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 40}) | in |
| 05:44:28 | attentive_episode | id:Ryan | attentive: offered | 6.00 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 41}) | in |
| 05:48:09 | activity_change | id:Ryan | attentive: offered | 6.00 | 20.0 +muted20 | 8.03 | no_drive ({'cost': 1, 'no_drive': 13}) | in |
