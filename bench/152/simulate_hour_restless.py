"""TASK 152 item 2: the simulated hour with 142 Part 3's instrument LIVE, paired.

**THE BRIEF ASKS FOR THE HOUR "RE-RUN WITH PART 3'S INSTRUMENT LIVE, AGAINST
RESULTS 136'S BANDS".** Re-run as-is on this tree it is byte-identical to its
2026-10-05 baseline (`bench/141/simulate_hour-after-141-commit2.json`, 74 of 74
summary fields equal), so no band moved. That answer is worth nothing on its
own, for the reason task 141 commit 2 already wrote into this harness's sibling:
**an instrument that cannot see its subject is not evidence about it**, and 136's
harness builds a fresh empty store per hour, so `state.mind.drives` is absent in
every one of them and `Moment._restless_level()` returns its 0.5 default --
which is exactly the old `EXPLORE_PERIOD_S` constant Part 3 replaced.

So this arm SEEDS the drives row at the top of the restless range, through the
mind's own `levels()` and `write_state`, using the `seed_store` hook task 141
added. Two readings, and the second is the one with content:

  1. THE BANDS DO NOT MOVE, and the arm proves it is because the gate does not
     consult the cadence at all -- not because a fully restless robot decides
     like a settled one. Every counter 136's bands are read from is compared
     field by field between the pair.
  2. THE CADENCE DOES MOVE, measured directly at `render` on the same seeded
     store: (16.0, 40.0) s at the default against (6.4, 16.0) s at restless
     1.0, the published `period_s` either side. That is the quantity Part 3
     changed, and it is not one of 136's bands.

REPORTS NO BAND AND REPLACES NO READING. 136's bands were pre-registered at
637d47aa; this is a post-hoc arm answering one question for results 152.

PAIRED, INTERLEAVED, SAME SEED PER PAIR -- the settled hour and the restless
hour alternate with identical seeds, so a pair differs only in the drives row
(the non-interleaved control CLAUDE.md records against task 94).

CPU ONLY, NO ENGINE, NO ROBOT, NO LIVE STORE: every hour builds its own store
under `tempfile`, as 136's does.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve()
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "brain" / "src"))
sys.path.insert(0, str(REPO / "mind" / "src"))
sys.path.insert(0, str(REPO / "perception" / "src"))

_spec = importlib.util.spec_from_file_location(
    "simulate_hour_136", REPO / "bench" / "136" / "simulate_hour.py")
sim = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(sim)

from brain.mind_loop import residents  # noqa: E402
from brain.social import moment as moment_mod  # noqa: E402
from brain.social import rows  # noqa: E402
from mind.common import write_state  # noqa: E402

from mind import drives  # noqa: E402

#: A DAYTIME instant, because `restless_level` returns 0.0 inside quiet hours
#: whatever the ramp says -- and a silent 0.0 here would make the "restless"
#: arm a second copy of the settled one and the identical summary would then
#: prove nothing at all. Asserted, not assumed, at the top of `main`.
NOON_WALL = 1_760_025_600.0


def seed_restless(store, who: str) -> None:
    """A `seed_store` hook: `state.mind.drives` at the top of the ramp.

    The LEVEL comes from `mind.drives.levels`, the writer's own function, and
    the row's key set is the one `residents.drives_tick` writes; a hand-built
    `{"levels": {"restless": 1.0}}` would share this bench's invented spelling
    with the reader under test and agree with itself (task 112's eleven
    convincing wrong shapes).
    """
    levels = drives.levels(
        NOON_WALL, last_engaged_at=NOON_WALL - drives.RESTLESS_FULL_MIN * 60.0)
    if levels["restless"] != 1.0:
        raise AssertionError(f"the ramp did not reach 1.0: {levels}")
    write_state(store, residents.DRIVES_STATE,
                {"ts": NOON_WALL, "levels": levels, "chronic": {}},
                writer=drives.WRITER)


def paired_hours(n: int) -> tuple[list[dict], list[dict]]:
    settled: list[dict] = []
    restless: list[dict] = []
    for i in range(n):
        for focused in (False, True):
            seed = 9_000 + i * 2 + int(focused)
            settled.append(sim.one_hour(focused=focused, seed=seed))
            restless.append(sim.one_hour(focused=focused, seed=seed,
                                         seed_store=seed_restless))
    return settled, restless


def differing_fields(a: list[dict], b: list[dict]) -> dict[str, int]:
    """Per-field count of hours whose counter differs between the arms."""
    out: dict[str, int] = {}
    for left, right in zip(a, b, strict=True):
        for key in sorted(set(left) | set(right)):
            if isinstance(left.get(key), dict) or isinstance(right.get(key), dict):
                continue
            if left.get(key) != right.get(key):
                out[key] = out.get(key, 0) + 1
    return out


def main() -> int:
    if drives.quiet_hours(NOON_WALL):
        print("NOON_WALL is inside quiet hours: restless_level would be 0.0 "
              "and both arms would be the settled arm. Pick another instant.")
        return 2
    #: THE SEEDING IS READ BACK, because a `write_state` that silently
    #: declined would leave this arm measuring the default under the restless
    #: label (141 commit 2's own rule, and the `write_counts` that returned
    #: False and motivated it).
    import tempfile

    from brain.store import Store
    probe_dir = pathlib.Path(tempfile.mkdtemp())
    probe = Store.open(probe_dir / "probe.db")
    seed_restless(probe, sim.WHO)
    from mind.common import read_state
    back = (read_state(probe, residents.DRIVES_STATE) or {}).get("levels") or {}
    if back.get("restless") != 1.0:
        print(f"the drives row did not read back at 1.0: {back}")
        return 2

    settled, restless = paired_hours(sim.HOURS_PER_ARM // 2)
    diffs = differing_fields(settled, restless)

    #: READING 2: the quantity Part 3 actually changed, at `render` itself.
    default_band = moment_mod.explore_period_s(restless=0.5)
    restless_band = moment_mod.explore_period_s(restless=back["restless"])
    policy_default = moment_mod.render(
        openness=rows.OPENNESS_AVAILABLE, who=None, best_f=0.0,
        robot_speaking=False, rest_factor=1.0, restless=0.5)
    policy_restless = moment_mod.render(
        openness=rows.OPENNESS_AVAILABLE, who=None, best_f=0.0,
        robot_speaking=False, rest_factor=1.0, restless=back["restless"])

    out = {
        "hours_per_arm": len(settled),
        "arms": ["settled (no drives row, _restless_level -> 0.5 default)",
                 "restless (drives row at 1.0, through mind.drives.levels)"],
        "gate_counters_differing": diffs,
        "gate_blind_to_part_3": diffs == {},
        "cadence_default_s": list(default_band),
        "cadence_restless_s": list(restless_band),
        "render_default_period_s": list(policy_default.period_s),
        "render_restless_period_s": list(policy_restless.period_s),
        "cadence_ratio": round(default_band[0] / restless_band[0], 4),
        "bands_136": "unmoved; this arm reports none",
    }
    print(json.dumps(out, indent=1))
    if diffs:
        print("\nTHE GATE SAW THE DRIVES ROW: the fields above differ, so 136's "
              "bands must be re-read on the restless arm and results 152 item 2 "
              "rewritten -- this arm was built on the expectation that they "
              "cannot.")
    else:
        print("\nThe gate is BLIND to the restless level by construction: "
              f"{len(settled)} paired hours, every counter equal. What Part 3 "
              f"moves is the explore cadence, "
              f"{out['cadence_default_s']} -> {out['cadence_restless_s']} s "
              f"({out['cadence_ratio']}x sooner), which is not one of 136's "
              f"bands and is pinned in tests/rules/test_rearm_sequence.py.")
    path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if path is not None:
        path.write_text(json.dumps(out, indent=1))
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
