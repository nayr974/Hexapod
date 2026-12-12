"""BRIEF 947b (design 3.2 Part B, with planning's restatement): HOW MUCH A
TASTE IS, FROM OCCASIONS ALONE.

An occasion's strength is NOT judged: every occasion enters with one fixed
`s` (0.6). So `K`, `R` and `L` move only on what is read from rows: that an
occasion happened, its sign against the stored sign, the days between
occasions, and the count. A taste is strong because it came up again, on
different days. These are 3.5's arithmetic cases restated on counts and
spacing; each is pure (`mind.taste_depth`), no store.
"""

from __future__ import annotations

from mind import taste_depth as td

DAY = 86400.0
WEEK = 7 * DAY
YEAR = 365 * DAY
T0 = 1_800_000_000.0


def _run(times, signs=None, start=None):
    depth = start or td.blank()
    for i, at in enumerate(times):
        sign = 1 if signs is None else signs[i]
        depth = td.occur(depth, sign, T0 + at)
    return depth


def _L(depth, at):
    return td.level(depth, T0 + at)


def test_ten_thousand_occasions_in_a_year_keep_L_at_most_one():
    times = [i * YEAR / 10_000 for i in range(10_000)]
    depth = td.blank()
    worst = 0.0
    for at in times:
        depth = td.occur(depth, 1, T0 + at)
        worst = max(worst, _L(depth, at))
    assert worst <= 1.0
    # fixed s: nothing goes past what one occasion asks for
    assert worst <= td.S + 1e-9


def test_one_occasion_gives_a_step_and_fades_under_five_percent_a_year_on():
    depth = _run([0.0])
    start = _L(depth, 0.0)
    assert abs(start - td.A * td.S) < 1e-9
    assert _L(depth, YEAR) < 0.05 * start


def test_two_a_week_apart_outweigh_two_in_one_hour():
    spaced = _run([0.0, WEEK])
    bunched = _run([0.0, 3600.0])
    assert _L(spaced, WEEK + YEAR) > 0.08
    assert _L(bunched, 3600.0 + YEAR) < 0.01
    assert _L(spaced, WEEK + YEAR) > 10 * _L(bunched, 3600.0 + YEAR)


def test_a_binge_in_one_day_is_a_phase_that_a_later_return_keeps():
    binge = [i * 3 * 3600.0 for i in range(6)]
    depth = _run(binge)
    assert _L(depth, binge[-1]) > 0.45            # felt at the time
    assert _L(depth, binge[-1] + YEAR) < 0.05     # but kept almost nothing
    back = td.occur(depth, 1, T0 + binge[-1] + YEAR)
    after = _L(back, binge[-1] + YEAR)
    assert after < 0.2                            # nothing banked unseen
    # the return keeps it: a year after the return it is all still there
    assert _L(back, binge[-1] + 2 * YEAR) > 0.95 * after
    assert _L(back, binge[-1] + 2 * YEAR) > 0.15


def test_ten_monthly_then_a_year_of_none_keeps_L_and_F_fades_and_returns():
    month = 30 * DAY
    times = [i * month for i in range(10)]
    depth = _run(times)
    end = _L(depth, times[-1])
    assert _L(depth, times[-1] + YEAR) >= 0.9 * end
    assert td.freshness(depth, T0 + times[-1] + YEAR) < 0.1
    back = td.occur(depth, 1, T0 + times[-1] + YEAR)
    assert td.freshness(back, T0 + times[-1] + YEAR) >= td.S - 1e-9


def test_weekly_for_three_years_holds_under_s_with_no_ratchet():
    times = [i * WEEK for i in range(3 * 52)]
    depth = td.blank()
    levels = []
    for at in times:
        depth = td.occur(depth, 1, T0 + at)
        levels.append(_L(depth, at))
    assert max(levels) <= td.S + 1e-9
    assert sum(levels) / len(levels) < 0.70
    # three years of coming back is kept: a year of none takes almost nothing
    assert _L(depth, times[-1] + YEAR) > 0.9 * levels[-1]


def test_a_contrary_occasion_pulls_by_the_same_step_one_gives():
    depth = _run([i * WEEK for i in range(10)])
    before = _L(depth, 9 * WEEK)
    after = _L(td.occur(depth, -1, T0 + 9 * WEEK), 9 * WEEK)
    assert abs((before - after) - td.B * td.S) < 1e-9
    # and at least what one agreeing occasion gave
    one = _L(_run([0.0]), 0.0)
    assert before - after >= one - 1e-9


def test_souring_is_a_count_of_contrary_occasions():
    liked = _run([i * WEEK for i in range(5)])
    at = 4 * WEEK
    level = _L(liked, at)
    turns = int(level // (td.B * td.S)) + 1
    depth = liked
    for i in range(turns - 1):
        depth = td.occur(depth, -1, T0 + at + i * 60.0)
    assert depth["sign"] == 1 and _L(depth, at + turns * 60.0) > 0.0
    depth = td.occur(depth, -1, T0 + at + turns * 60.0)
    assert depth["sign"] == -1
    assert td.felt(depth, T0 + at + turns * 60.0) < 0.0
    # however deep a liking is kept, the same count of contrary steps sours it
    assert turns <= 4


def test_pull_is_a_quarter_when_stale_and_whole_when_fresh():
    depth = _run([i * 30 * DAY for i in range(10)])
    fresh_at = T0 + 9 * 30 * DAY
    stale_at = fresh_at + 2 * YEAR
    felt_stale = td.felt(depth, stale_at)
    assert td.pull(depth, stale_at) < 0.3 * felt_stale
    assert td.pull(depth, stale_at) >= td.W * felt_stale - 1e-9
    # fresh from an occasion, F is the fixed s
    want = td.felt(depth, fresh_at) * (td.W + (1 - td.W) * td.S)
    assert abs(td.pull(depth, fresh_at) - want) < 1e-9


def test_replay_of_occasions_equals_their_running_sum_in_any_order():
    occ = [(T0 + at, 1) for at in (0.0, WEEK, 3 * WEEK, 3 * WEEK + 60.0)]
    shuffled = [occ[2], occ[0], occ[3], occ[1]]
    a, b = td.replay(occ), td.replay(shuffled)
    assert a == b
    assert a["n"] == 4
