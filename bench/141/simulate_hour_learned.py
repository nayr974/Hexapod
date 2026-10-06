"""TASK 141 commit 2: the same simulated hour, for a person the robot has LEARNED about.

**WHY THIS ARM EXISTS.** `bench/136/simulate_hour.py` builds a fresh empty store per
hour, so every person in it resolves to no record and reads the shared prior. Re-run
after commit 2 it produced a BYTE-IDENTICAL summary
(`simulate_hour-after-141-commit2.json`), which is the right answer to "does the
posterior path change the arithmetic at the prior" -- it does not -- and **is blind to
the posterior path by construction**. An instrument that cannot see its subject is not
evidence about it (CLAUDE.md: a reading constant across arms in which the measured
thing demonstrably changed is a broken reader). So this arm seeds the store.

**IT REPORTS NO BAND AND REPLACES NO READING.** Task 136's bands were pre-registered
at 637d47aa before the gate existed; this is a post-hoc descriptive arm written to
answer one question for the results file -- how much less does the robot approach
somebody who has walked away from thirty of its initiations -- and it is reported as
post hoc, in its own section, with its n.

**INTERLEAVED, PAIRED, SAME SEED PER PAIR.** Each hour is run twice, once against an
empty store (the PRIOR arm) and once against a store seeded with that person's
history (the LEARNED arm), with the identical seed, so the two differ only in the
posterior. A block of one condition followed by a block of the other would be the
non-interleaved control CLAUDE.md records against task 94.

THE SEEDING IS THROUGH THE WRITER'S OWN FUNCTIONS: `people.new_record`, a real
`entities` row, and `receptivity.update`/`write_counts`. A hand-written record shaped
like the one `people` keeps would share this bench's invented spelling with the code
under test and agree with itself (task 112's eleven convincing wrong shapes).

CPU ONLY, NO ENGINE, NO ROBOT.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve()
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "brain" / "src"))
sys.path.insert(0, str(REPO / "mind" / "src"))
sys.path.insert(0, str(REPO / "perception" / "src"))

#: Imported from task 136's harness by PATH rather than copied, so the hour being
#: measured is the same hour and not a fork of it that can drift. The four copies of
#: the quiet gate inside bench harnesses are the precedent for why not to copy.
_spec = importlib.util.spec_from_file_location(
    "simulate_hour_136", REPO / "bench" / "136" / "simulate_hour.py")
assert _spec is not None and _spec.loader is not None
sim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sim)

from mind import people, receptivity  # noqa: E402

#: The same n as the pre-registered hour arm, so the pairs line up with its arms.
HOURS_PER_ARM = sim.HOURS_PER_ARM
#: Thirty: `receptivity.PER_PERSON_ROWS`, the threshold itself. One row fewer and the
#: arm would measure the prior twice.
SEEDED_ROWS = receptivity.PER_PERSON_ROWS


def seeder(losses: int, wins: int):
    """A `seed_store` hook: this person, with `losses` + `wins` INITIATED outcomes."""
    def seed(store, who: str) -> None:
        store.set("entities", who, {"kind": "person", "label": "Ryan"},
                  writer="bench141")
        state = people.empty_state()
        state["people"]["ryan"] = people.new_record("Ryan", date="2026-10-05")
        store.set("state", people.STATE, {"json": state}, writer=people.WRITER)
        counts = receptivity.empty()
        for _ in range(losses):
            receptivity.update(counts[receptivity.KIND_INITIATED],
                               verdict=receptivity.NEGATIVE)
        for _ in range(wins):
            receptivity.update(counts[receptivity.KIND_INITIATED],
                               verdict=receptivity.POSITIVE)
        assert receptivity.write_counts(store, who, counts), \
            "the seeding did not land -- the roster key did not resolve to a record"
        #: THE SEEDING IS READ BACK. A write_counts that silently refused would
        #: leave this arm measuring the prior under the LEARNED label, which is the
        #: shape where a wrong arm and a right one agree.
        alpha, beta = receptivity.posterior(store, who,
                                            receptivity.KIND_INITIATED)
        assert (alpha, beta) != (receptivity.PRIOR_ALPHA, receptivity.PRIOR_BETA), \
            f"the posterior still reads the prior: {(alpha, beta)}"
    return seed


def arms(*, focused: bool, losses: int, wins: int) -> dict:
    prior: list[dict] = []
    learned: list[dict] = []
    seed_hook = seeder(losses, wins)
    for i in range(HOURS_PER_ARM):
        seed = 9_000 + i
        prior.append(sim.one_hour(focused=focused, seed=seed))
        learned.append(sim.one_hour(focused=focused, seed=seed,
                                    seed_store=seed_hook))
    return {"prior": prior, "learned": learned}


def summarise(label: str, got: dict) -> dict:
    def rate(runs: list[dict], field: str) -> float:
        return statistics.fmean(r[field] for r in runs)

    pairs = list(zip(got["prior"], got["learned"], strict=True))
    out = {
        "arm": label,
        "n_hours_per_condition": HOURS_PER_ARM,
        "prior_rung_0_2_per_hour": round(rate(got["prior"], "rung_0_2"), 3),
        "learned_rung_0_2_per_hour": round(rate(got["learned"], "rung_0_2"), 3),
        "prior_initiations_2_3_per_hour": round(
            rate(got["prior"], "initiations_2_3"), 3),
        "learned_initiations_2_3_per_hour": round(
            rate(got["learned"], "initiations_2_3"), 3),
        #: A SIGN TEST OVER THE PAIRS, which is 136's own statistic for a paired
        #: comparison, rather than a difference of means with no test under it.
        "sign_test_learned_fewer_rung_0_2": sim.sign_test_one_sided(
            [(float(p["rung_0_2"]), float(q["rung_0_2"])) for p, q in pairs]),
        "hours_identical": sum(1 for p, q in pairs
                               if p["rung_0_2"] == q["rung_0_2"]),
    }
    before = out["prior_rung_0_2_per_hour"]
    after = out["learned_rung_0_2_per_hour"]
    out["ratio_learned_over_prior"] = (None if before == 0
                                       else round(after / before, 4))
    return out


def main() -> int:
    runs = {
        #: Thirty negatives: the person who walked away from every initiation.
        "cold_30_negative": summarise(
            "cold_30_negative", arms(focused=False, losses=SEEDED_ROWS, wins=0)),
        #: Thirty positives: the person who stayed. The arm the design predicts
        #: moves the OTHER way, and an arm that only looked at the cold case could
        #: not tell a posterior from a damper.
        "warm_30_positive": summarise(
            "warm_30_positive", arms(focused=False, losses=0, wins=SEEDED_ROWS)),
        #: Fifteen each: thirty rows whose posterior mean is 0.452, just below the
        #: prior's 0.5. The CONTROL: it crosses the threshold and should barely
        #: move, so a large shift here would mean the arm is measuring the seeding
        #: and not the evidence.
        "even_15_15": summarise(
            "even_15_15", arms(focused=False, losses=SEEDED_ROWS // 2,
                               wins=SEEDED_ROWS // 2)),
    }
    out = {"post_hoc": True, "reports_no_band": True,
           "seeded_rows": SEEDED_ROWS, "runs": runs}
    print(json.dumps(out, indent=1))
    if len(sys.argv) > 1:
        pathlib.Path(sys.argv[1]).write_text(json.dumps(out, indent=1))
        print(f"wrote {sys.argv[1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
