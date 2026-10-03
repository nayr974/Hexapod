"""Task 139: the simulated hour, re-run THROUGH `MomentTask.tick`.

**136's bench drives `Gate.decide` DIRECTLY and so never exercised the junction.** It
drew a rung uniformly and a value uniformly from 0 to 8, which is the design's scale;
this one drives the task the robot runs, so the candidates are the faculties' OWN, with
the values they really pass. 136's harness is kept as the control and is not edited.

**The bands are 136's, pre-registered at `637d47aa` and NOT re-fitted.** The brief's
rule: a band that moves is a finding about the junction, not a reason to re-fit. What
moves and why is the result.

CPU only, no engine, nothing live: the gate is arithmetic and the performer is not
called (`tick` decides; `run()` performs, and this counts decisions).
"""

from __future__ import annotations

import json
import pathlib
import statistics
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[2]
for part in ("brain", "mind", "perception"):
    sys.path.insert(0, str(REPO / part / "src"))

from brain.social import moment as moment_mod  # noqa: E402
from brain.social import rows  # noqa: E402
from brain.social import scene as scene_mod  # noqa: E402
from brain.store import Store  # noqa: E402
from mind.common import iso, write_state  # noqa: E402

from mind import agenda, residents  # noqa: E402

HOURS_PER_ARM = 20
TICKS_PER_HOUR = 60
TICK_S = 60.0
#: One opening every ten minutes per present person, the cadence an attentive episode
#: plausibly has -- and the same figure 136's hour arm used for its episodes, so the two
#: benches offer the gate the same number of occasions.
OPENING_EVERY_S = 600.0
BASE_WALL = 1_791_000_000.0


class _Rest:
    def __init__(self, depth: float = 0.0) -> None:
        self.depth = depth


class _Answerer:
    """Answers nothing, so the initiate path is what is being measured.

    An answerer that answered would be measuring the ORDER rule (answering first) rather
    than the rate, and 139's own sequence tests cover that.
    """

    def __init__(self) -> None:
        self.initiated: list = []

    def answer(self, opening, *, speaking=False):
        return None

    def initiate(self, *, rung, who, why, valence=0.0, beeps=True, speaking=False):
        self.initiated.append(rung)
        return {"event": rows.ACT, "rung": rung}


def one_hour(*, focused: bool, seed: int) -> dict:
    """One simulated hour through `MomentTask.tick`. Returns the counts."""
    with tempfile.TemporaryDirectory() as tmp:
        store = Store.open(pathlib.Path(tmp) / "hexapod.db")
        now = [1000.0]
        wall = [BASE_WALL]

        moment = moment_mod.Moment(store, rest=_Rest(0.0), clock=lambda: now[0],
                                   wall=lambda: wall[0])
        gate = moment_mod.Gate(store, moment, clock=lambda: now[0],
                               wall=lambda: wall[0], rng=None)
        answerer = _Answerer()
        task = moment_mod.MomentTask(store, moment, answerer=answerer, gate=gate,
                                     clock=lambda: now[0])

        #: THE THREE SOURCES, each seeded through its own writer so the values are the
        #: faculties' real ones. This is the whole difference from 136's harness.
        residents.arm_curiosity(store, now=wall[0], faculty="loom", arm_id="loom-1",
                                question="a question", watch_terms=["k"],
                                refractory_s=10800.0)
        state = agenda.empty_state()
        for index, origin in enumerate(("intention", "loom", "reverie", "ritual")):
            agenda.add(state, agenda.Item(subject=f"s{index}", origin=origin,
                                          target="id:Ryan"), now=wall[0])
        agenda.save(store, state)
        write_state(store, "mind.rhythm_now",
                    {"ts": wall[0], "deviations": [
                        {"kind": "music_absent", "text": "prose", "first_seen": 0.0}]},
                    writer="mind.rhythm")

        by_rung: dict[int, int] = {r: 0 for r in rows.BUILT_RUNGS}
        by_origin: dict[str, int] = {}
        decisions = 0
        for tick in range(TICKS_PER_HOUR):
            now[0] += TICK_S
            wall[0] += TICK_S
            person = scene_mod.scene_person(
                who="id:Ryan", identity=rows.IDENTITY_NAMED, since_s=40.0 + tick,
                bearing_deg=-5.0, attentive=not focused, attentive_since_s=6.0,
                absence_before_s=None)
            conversation = scene_mod.conversation_block(
                runs_in_flight=0, speaking=False, onset_busy=False,
                since_last_turn_end_s=None, muted=False)
            store.set("state", rows.SCENE_STATE, {"json": scene_mod.scene_row(
                people=[person], conversation=conversation, ts=iso(wall[0]),
                activity="desk", interruptible=0.9)}, writer="brain.social.scene")
            if (tick * TICK_S) % OPENING_EVERY_S == 0:
                store.append("ledger", {"source": rows.SOURCE, "json": scene_mod.opening_row(
                    kind=rows.OPENING_ATTENTIVE, strength=0.8,
                    detector="attentive_hold", window_s=rows.ATTENTIVE_HELD_S,
                    who="id:Ryan", ts=iso(wall[0]))}, writer="brain.social.scene")
            out = task.tick() or {}
            for decision in out.get("decisions") or ():
                decisions += 1
                by_rung[int(decision["rung"])] = by_rung.get(int(decision["rung"]), 0) + 1
                origin = str(decision.get("source") or "?")
                by_origin[origin] = by_origin.get(origin, 0) + 1
        return {"focused": focused, "seed": seed, "decisions": decisions,
                "by_rung": by_rung, "by_origin": by_origin,
                "rung_0_2": sum(by_rung.get(r, 0) for r in (0, 1, 2)),
                "initiations_2_3": by_rung.get(2, 0) + by_rung.get(3, 0),
                "drained": dict(task.drained), "dropped": dict(task.dropped),
                "held": task.held, "decided": task.decided}


def main(argv: list[str]) -> int:
    idle = [one_hour(focused=False, seed=40_000 + i) for i in range(HOURS_PER_ARM)]
    focused = [one_hour(focused=True, seed=40_000 + i) for i in range(HOURS_PER_ARM)]
    every = idle + focused

    rung_0_2 = [h["rung_0_2"] for h in every]
    totals = {r: sum(h["by_rung"].get(r, 0) for h in every) for r in rows.BUILT_RUNGS}
    origins: dict[str, int] = {}
    dropped: dict[str, int] = {}
    drained: dict[str, int] = {}
    for h in every:
        for k, v in h["by_origin"].items():
            origins[k] = origins.get(k, 0) + v
        for k, v in h["dropped"].items():
            dropped[k] = dropped.get(k, 0) + v
        for k, v in h["drained"].items():
            drained[k] = drained.get(k, 0) + v

    out = {
        "n_per_arm": HOURS_PER_ARM, "hours": len(every),
        "band1_rung_0_2_per_hour": {
            "mean": round(statistics.mean(rung_0_2), 3),
            "band": [10, 99],
            "in_band": 10 <= statistics.mean(rung_0_2) <= 99,
        },
        "band2_pyramid": {"totals": totals,
                          "non_increasing": all(totals.get(r, 0) >= totals.get(r + 1, 0)
                                                for r in (0, 1, 2, 3, 4))},
        "band3_idle_vs_focused": {
            "idle_mean": round(statistics.mean([h["initiations_2_3"] for h in idle]), 3),
            "focused_mean": round(
                statistics.mean([h["initiations_2_3"] for h in focused]), 3)},
        "decisions_total": sum(h["decisions"] for h in every),
        "by_origin": dict(sorted(origins.items(), key=lambda kv: -kv[1])),
        "drained_by_origin": dict(sorted(drained.items())),
        "refusals_by_reason": dict(sorted(dropped.items(), key=lambda kv: -kv[1])),
        "held_total": sum(h["held"] for h in every),
        "decided_total": sum(h["decided"] for h in every),
    }
    print(json.dumps(out, indent=1))
    if argv:
        pathlib.Path(argv[0]).write_text(json.dumps(
            {"summary": out, "idle": idle, "focused": focused}, indent=1))
        print(f"wrote {argv[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
