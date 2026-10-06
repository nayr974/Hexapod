"""Task 136's simulated-hour bench, against the bands pre-registered at 637d47aa.

CPU ONLY, NO ENGINE, NO ROBOT. The gate is arithmetic over readings, so an hour of
it costs milliseconds; what the bench measures is the DECISION RATE the design's
starting values produce, which is the thing the HRI review asked to see before any
of this reaches Ryan.

**THE BANDS WERE WRITTEN FIRST** (results 136 section 3a, committed 637d47aa before
the gate existed), each with the test that puts a result in it and the power line
beside the n. This script reports against them and computes no band of its own: a
bench that chose its own bands afterwards would be describing its output rather
than testing a prediction.

INTERLEAVED idle/focused, never two blocks, with the SAME seed sequence per pair so
the two arms of a pair differ only in the condition under test.

THREE ARMS, and only the first is the pre-registered one:

* the HOUR arm, 40 hours per condition, which bands 1 to 5 are read from;
* the DAY arm, 30 days per condition, which band 6 is read from, because epsilon is
  a budget of one exploration per person per DAY and an arm that rebuilds the gate
  every hour hands out a fresh budget every hour -- it would measure the harness;
* an UNSATURATED hour arm, one episode per tick, written AFTER band 2's primary
  result and reported as post hoc: it says why the pyramid's first pair does not
  separate at the primary arm's offer rate, and replaces no reading.
"""

from __future__ import annotations

import json
import pathlib
import random
import statistics
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "brain" / "src"))
sys.path.insert(0, str(REPO / "mind" / "src"))
sys.path.insert(0, str(REPO / "perception" / "src"))

from brain.social import moment as moment_mod  # noqa: E402
from brain.social import rows  # noqa: E402
from brain.store import Store  # noqa: E402
from mind.candidates import Candidate  # noqa: E402

#: n = 40 hours per arm, 80 interleaved (the pre-registered n and its power line).
HOURS_PER_ARM = 40
#: One simulated hour at the gist's own cadence: a scene reading every 60 s.
TICKS_PER_HOUR = 60
TICK_S = 60.0
#: THE ONE PERSON IN THE SIMULATED ROOM, as a constant because task 141's seeding
#: hook has to name the same key this loop offers candidates for, and a key spelled
#: in two places is the `row_keys` pair with nothing holding it equal.
WHO = "id:Ryan"
#: The design's availability penalty: 1 idle, 3 in focus (section 7's starting
#: values). It MULTIPLIES THE COST, which is where design 3.6's formula puts it
#: (`intrude = cost(r) x availability_penalty(p) x (1 - welcome)`). The first
#: version of this bench discounted the candidate's VALUE by it instead; band 3
#: asks only about the direction and both placements give it, which is why only
#: reading the formula could tell them apart. On the cost side a rung 0 glance
#: stays free however busy the person is, and that is the behaviour the design
#: wants most.
PENALTY_IDLE = 1.0
PENALTY_FOCUS = 3.0
#: `value` in cost units: curiosity 0-8 (section 7). The candidates a simulated
#: hour offers are drawn from that range, so the rate this measures is the one the
#: starting values produce rather than one a chosen value forces.
VALUE_LOW, VALUE_HIGH = 0.0, 8.0
#: An episode per person per 10 minutes, which is the cadence an attentive episode
#: plausibly has; the one-draw rule is per (person, rung, episode), so this sets how
#: many draws an hour can hold at all.
EPISODE_S = 600.0
#: BAND 6 NEEDS ITS OWN ARM, in DAYS. Epsilon is a budget of one exploration per
#: person per DAY, and the hour arm builds a fresh gate per hour, so the hour arm
#: hands out 80 daily budgets across 3.3 simulated days and cannot measure a
#: per-day rate at all -- the instrument, not the rule. 30 days per arm, 60
#: person-days: at the design's 0.05 a true rate that explores shows at least one
#: bid with probability 1 - 0.95^60 = 0.954, so a zero refutes rather than being
#: the expected outcome of too small an n. At n = 20 a zero would have had
#: probability 0.36 and refuted nothing.
DAYS_PER_ARM = 30
TICKS_PER_DAY = 1440
#: An exact multiple of 86,400, so one simulated day is ONE day number and the
#: budget is neither doubled by a boundary mid-run nor straddled.
DAY_START_WALL = 1_759_968_000.0
HOUR_START_WALL = 1_760_000_000.0


class _Rest:
    def __init__(self, depth: float = 0.0) -> None:
        self.depth = depth


def simulate(*, focused: bool, seed: int, ticks: int, wall0: float,
             episode_s: float = EPISODE_S, seed_store=None) -> dict:
    """One simulated span. Returns the counts the bands are read from.

    `seed_store(store, who)` is ADDITIVE and defaults to None, added by task 141
    commit 2 so `bench/141/simulate_hour_learned.py` can run this same hour against
    a person the robot has already learned about. With it None every band reads
    exactly as it did before, which is asserted by the byte-identical summary in
    `bench/141/simulate_hour-after-141-commit2.json`; this harness's own bands are
    unchanged and no reading of them moves.
    """
    rng = random.Random(seed)
    with tempfile.TemporaryDirectory() as d:
        store = Store.open(pathlib.Path(d) / "hexapod.db")
        if seed_store is not None:
            seed_store(store, WHO)
        now = [1000.0]
        wall = [wall0]

        def clock() -> float:
            return now[0]

        def wall_clock() -> float:
            return wall[0]

        m = moment_mod.Moment(store, rest=_Rest(0.0), clock=clock, wall=wall_clock)
        gate = moment_mod.Gate(store, m, clock=clock, wall=wall_clock,
                               rng=random.Random(seed + 1))
        penalty = PENALTY_FOCUS if focused else PENALTY_IDLE
        who = WHO
        by_rung: dict[int, int] = {r: 0 for r in (0, 1, 2, 3)}
        epsilon = 0
        refractory_hits = 0
        #: KEYED (person, rung, episode), which is design 3.6's own wording ("ONE
        #: draw per (person, rung) per episode", line 363). The first version of
        #: this bench counted draws per EPISODE and read 478 of 480 episodes as
        #: violations, because it offers a random rung per tick and up to four
        #: draws per episode are therefore legitimate. The band is unchanged; the
        #: counter was measuring something the design never claimed.
        draws_by_key: dict[tuple[str, int, str], int] = {}

        for tick in range(ticks):
            now[0] += TICK_S
            wall[0] += TICK_S
            episode = f"ep{int((tick * TICK_S) // episode_s)}"
            #: One candidate per tick at a rung drawn from those that exist; the
            #: availability penalty goes to the gate, which applies it to the
            #: rung's COST.
            rung = rng.choice([rows.RUNG_GLANCE, rows.RUNG_EMOTION,
                               rows.RUNG_COMPOSED, rows.RUNG_VALENCE])
            value = rng.uniform(VALUE_LOW, VALUE_HIGH)
            key = (who, rung, episode)
            draws_by_key.setdefault(key, 0)
            decision = gate.decide(
                Candidate(source="curiosity", target=who, value=value,
                          lowest_rung=rung, why="q"),
                episode=episode, present=[who], availability_penalty=penalty)
            if decision["act"]:
                by_rung[decision["rung"]] += 1
                draws_by_key[key] += 1
                if decision["epsilon"]:
                    epsilon += 1
            elif decision["why"] == "refractory":
                refractory_hits += 1
        return {
            "focused": focused, "seed": seed, "ticks": ticks,
            "by_rung": by_rung,
            "rung_0_2": sum(by_rung[r] for r in (0, 1, 2)),
            "initiations_2_3": by_rung[2] + by_rung[3],
            "epsilon": epsilon,
            "refractory_hits": refractory_hits,
            "refused": dict(gate.refused),
            #: THE DRAW COUNTS PER (person, rung, episode), so band 4 is a counting
            #: invariant over the triples the rule is about, never a mean.
            "draws_per_key": sorted(draws_by_key.values()),
        }


def one_hour(*, focused: bool, seed: int, seed_store=None) -> dict:
    return simulate(focused=focused, seed=seed, ticks=TICKS_PER_HOUR,
                    wall0=HOUR_START_WALL, seed_store=seed_store)


def one_day(*, focused: bool, seed: int) -> dict:
    return simulate(focused=focused, seed=seed, ticks=TICKS_PER_DAY,
                    wall0=DAY_START_WALL)


def one_hour_unsaturated(*, focused: bool, seed: int) -> dict:
    """The SECONDARY arm for band 2's mechanism, with one episode per tick.

    **NOT A PRE-REGISTERED ARM. It was written after band 2's primary result and
    exists to say WHY, not to replace the reading.** The primary arm offers a
    candidate every tick with an episode every ten, so each (person, rung, episode)
    is offered about 2.5 times and the one-draw cap -- not the rung's cost -- is
    what limits the cheap rungs: rung 0 and rung 1 both saturate near the number of
    keys offered, which leaves the ladder nothing to separate them with. One
    episode per tick removes the cap entirely, so the cost ladder is the only thing
    deciding, and the pyramid is then the gate's own claim.
    """
    return simulate(focused=focused, seed=seed, ticks=TICKS_PER_HOUR,
                    wall0=HOUR_START_WALL, episode_s=TICK_S)


def poisson_interval(counts: list[int]) -> tuple[float, float]:
    """A 95 % interval on the MEAN of counts, normal approximation on the mean.

    Stated as an approximation rather than an exact Poisson interval because the
    band it is tested against ([10, 99]) is two orders wide and the approximation's
    error is nowhere near the edges -- and saying so is cheaper than a dependency.
    """
    if not counts:
        return (0.0, 0.0)
    mean = statistics.mean(counts)
    if len(counts) < 2:
        return (mean, mean)
    se = statistics.stdev(counts) / (len(counts) ** 0.5)
    return (mean - 1.96 * se, mean + 1.96 * se)


def sign_test_one_sided(pairs: list[tuple[float, float]]) -> dict:
    """P(at least this many successes) under p=0.5, one-sided. No SciPy.

    `success` is "the first of the pair is greater", which the caller orients.
    """
    wins = sum(1 for a, b in pairs if a > b)
    ties = sum(1 for a, b in pairs if a == b)
    n = len(pairs) - ties
    if n == 0:
        return {"wins": wins, "ties": ties, "n": 0, "p": 1.0}
    from math import comb
    p = sum(comb(n, k) for k in range(wins, n + 1)) / (2 ** n)
    return {"wins": wins, "ties": ties, "n": n, "p": p}


def _saturation(runs: list[dict]) -> dict[str, float]:
    """Acts as a share of the DRAWABLE triples, per rung: the cap's own instrument."""
    out: dict[str, float] = {}
    for r in (0, 1, 2, 3):
        acts = sum(h["by_rung"][r] for h in runs)
        #: The number of (person, rung, episode) triples offered at THIS rung is not
        #: carried per rung, so the ceiling is bounded by the episodes per run times
        #: the runs -- an upper bound, which makes the share a LOWER bound on how
        #: saturated the rung is.
        episodes = sum(h["ticks"] * TICK_S / EPISODE_S for h in runs)
        out[f"rung_{r}"] = round(acts / episodes, 3) if episodes else 0.0
    return out


def _refused_totals(runs: list[dict]) -> dict[str, int]:
    """Every refusal by name, so a rate that looks wrong is diagnosable."""
    out: dict[str, int] = {}
    for r in runs:
        for why, n in r["refused"].items():
            out[why] = out.get(why, 0) + n
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def main() -> int:
    idle: list[dict] = []
    focused: list[dict] = []
    #: INTERLEAVED, and the SAME seed for the two arms of a pair, so a pair differs
    #: only in the condition. Two blocks would let any drift between them land on
    #: the comparison (task 94 arm A).
    for i in range(HOURS_PER_ARM):
        seed = 10_000 + i
        idle.append(one_hour(focused=False, seed=seed))
        focused.append(one_hour(focused=True, seed=seed))

    rung_0_2 = [h["rung_0_2"] for h in idle + focused]
    low, high = poisson_interval(rung_0_2)
    band1 = {"mean": round(statistics.mean(rung_0_2), 2),
             "interval95": [round(low, 2), round(high, 2)],
             "band": [10, 99],
             "in_band": 10 <= low and high <= 99}

    totals = {r: sum(h["by_rung"][r] for h in idle + focused) for r in (0, 1, 2, 3)}
    band2 = {"totals": totals, "pairs": {}}
    for a, b in ((0, 1), (1, 2), (2, 3)):
        per_hour = [(h["by_rung"][a], h["by_rung"][b]) for h in idle + focused]
        band2["pairs"][f"{a}>={b}"] = sign_test_one_sided(per_hour)
    band2["non_increasing"] = all(totals[r] >= totals[r + 1] for r in (0, 1, 2))

    #: THE SECONDARY, POST HOC ARM for band 2's mechanism (see its docstring).
    un_idle = [one_hour_unsaturated(focused=False, seed=30_000 + i)
               for i in range(HOURS_PER_ARM)]
    un_focused = [one_hour_unsaturated(focused=True, seed=30_000 + i)
                  for i in range(HOURS_PER_ARM)]
    un_totals = {r: sum(h["by_rung"][r] for h in un_idle + un_focused)
                 for r in (0, 1, 2, 3)}
    band2["secondary_unsaturated_POST_HOC"] = {
        "note": "one episode per tick, so the one-draw cap cannot bind; "
                "written after the primary result and not a pre-registered test",
        "totals": un_totals,
        "non_increasing": all(un_totals[r] >= un_totals[r + 1] for r in (0, 1, 2)),
        "pairs": {f"{a}>={b}": sign_test_one_sided(
            [(h["by_rung"][a], h["by_rung"][b]) for h in un_idle + un_focused])
            for a, b in ((0, 1), (1, 2), (2, 3))},
        "draws_per_key_max": max(n for h in un_idle + un_focused
                                 for n in h["draws_per_key"]),
    }
    #: THE SATURATION ITSELF, measured rather than asserted: the share of offered
    #: (person, rung, episode) triples that drew at all, per rung, on the PRIMARY
    #: arm. A rung whose share is near 1.0 is capped, not priced.
    band2["primary_saturation"] = _saturation(idle + focused)

    paired = [(i["initiations_2_3"], f["initiations_2_3"])
              for i, f in zip(idle, focused, strict=True)]
    band3 = sign_test_one_sided(paired)
    band3.update(
        idle_mean=round(statistics.mean([p[0] for p in paired]), 2),
        focused_mean=round(statistics.mean([p[1] for p in paired]), 2),
        direction_holds=statistics.mean([p[0] for p in paired])
        > statistics.mean([p[1] for p in paired]))

    every_key = [n for h in idle + focused for n in h["draws_per_key"]]
    band4 = {"offered_person_rung_episodes": len(every_key),
             "draws_per_key_distinct": sorted(set(every_key)),
             "over_one": sum(1 for n in every_key if n > 1),
             "never_more_than_one": all(n <= 1 for n in every_key),
             "drew_at_least_once": sum(1 for n in every_key if n >= 1)}

    hits = sum(h["refractory_hits"] for h in idle + focused)
    band5 = {"refractory_hits": hits, "band": 0, "in_band": hits == 0}

    #: BAND 6 FROM THE DAY ARM, for the reason beside DAYS_PER_ARM: a per-day
    #: budget cannot be read off an arm that rebuilds the gate every hour.
    days: list[dict] = []
    for i in range(DAYS_PER_ARM):
        seed = 20_000 + i
        days.append(one_day(focused=False, seed=seed))
        days.append(one_day(focused=True, seed=seed))
    eps = sum(d["epsilon"] for d in days)
    person_days = len(days)
    per_person_day = eps / person_days
    band6 = {"epsilon_bids": eps, "person_days": person_days,
             "per_person_day": round(per_person_day, 4),
             "band": "greater than 0 and under 1",
             "in_band": 0 < per_person_day < 1.0,
             "p_zero_if_rate_is_0.05": round(0.95 ** person_days, 4),
             "hour_arm_epsilon_NOT_the_instrument":
                 sum(h["epsilon"] for h in idle + focused)}

    hours = len(idle) + len(focused)
    out = {
        "n_per_arm": HOURS_PER_ARM, "hours": hours,
        "ticks_per_hour": TICKS_PER_HOUR,
        "days_per_arm": DAYS_PER_ARM, "person_days": person_days,
        "band1_rung_0_2_per_hour": band1,
        "band2_pyramid": band2,
        "band3_idle_vs_focused": band3,
        "band4_one_draw_per_person_rung_episode": band4,
        "band5_refractory_hits": band5,
        "band6_epsilon": band6,
        "refused_totals": _refused_totals(idle + focused + days),
    }
    print(json.dumps(out, indent=1))
    path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if path is not None:
        path.write_text(json.dumps({"summary": out, "idle": idle,
                                    "focused": focused, "days": days}, indent=1))
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
