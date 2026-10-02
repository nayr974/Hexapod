"""Task 136 D2 part 2's mutation audit: the gate's refusals and its clamps.

`bench/135/mutate_135a.py`'s shape, including the UNIQUENESS PRE-CHECK that has
now earned itself twice (134's four-way anchor, and 135's two anchors that D3
made ambiguous): every anchor must match exactly once or the run exits 2 rather
than patching whichever came first.
"""
import os
import pathlib
import subprocess
import sys
import time

F = {"moment": pathlib.Path("brain/src/brain/social/moment.py"),
     "loop": pathlib.Path("brain/src/brain/mind_loop/loop.py"),
     "gate": pathlib.Path("mind/src/mind/gate.py")}
SNAP = pathlib.Path(sys.argv[1])
SNAP.mkdir(parents=True, exist_ok=True)
OK = {}
for k, f in F.items():
    OK[k] = f.read_text()
    (SNAP / f"{k}.d2").write_text(OK[k])

TG = "tests/rules/test_social_gate.py"
TL = "tests/rules/test_mind_loop.py"


def write(f: pathlib.Path, text: str) -> None:
    f.write_text(text)
    cache = f.parent / "__pycache__"
    if cache.is_dir():
        for pyc in cache.glob(f"{f.stem}.*.pyc"):
            pyc.unlink()
    stamp = time.time() + 2.0
    os.utime(f, (stamp, stamp))


def run(tf, test):
    return subprocess.run([".venv/bin/python", "-m", "pytest", f"{tf}::{test}",
                           "-p", "no:warnings", "-q"], capture_output=True, text=True)


M = [
 ("the max leaves the formula (the damper invariant's own mutant)", "gate",
  '    return max(0.0, float(bid_value) + float(pressure) - float(damper_total))',
  '    return float(bid_value) + float(pressure) - float(damper_total)',
  TG, "test_a_DOMINATING_DAMPER_zeroes_the_drive_AT_EVERY_GAIN"),
 ("the mute multiplier is dropped", "gate",
  '    return float(act_mult) * (1.0 + float(gains_total)) * max(0.0, float(drive))',
  '    return (1.0 + float(gains_total)) * max(0.0, float(drive))',
  TG, "test_the_MUTE_MULTIPLIER_zeroes_it_last_and_is_not_a_branch"),
 ("the draw is not remembered, so every tick redraws", "moment",
  '            self._drawn[(str(who), rung, episode)] = True',
  '            pass',
  TG, "test_a_rate_test_over_a_SIMULATED_HOUR_catches_a_redraw_per_tick"),
 ("the episode is not part of the draw's key", "moment",
  '        if isinstance(who, str) and self._drawn.get((who, rung, episode)):',
  '        if isinstance(who, str) and any(k[:2] == (who, rung) for k in self._drawn):',
  TG, "test_ONE_DRAW_per_person_rung_and_EPISODE"),
 ("the gain is not clamped at depth", "moment",
  '        gain = 0.0 if depth > 0.0 else self._gain(who, present)',
  '        gain = self._gain(who, present)',
  TG, "test_RESTING_refuses_at_every_rung_and_the_gain_is_clamped"),
 ("resting no longer refuses", "moment",
  '        if depth > 0.0:\n            return "resting"',
  '        if False:\n            return "resting"',
  TG, "test_RESTING_refuses_at_every_rung_and_the_gain_is_clamped"),
 ("MUTE BECOMES A VETO, which RYAN-DECISIONS 27 forbids", "moment",
  '            total += POST_UNMUTE_DAMPER\n            why = "muted"',
  '            total += 1e9\n            why = "muted"',
  TG, "test_MUTE_IS_NOT_A_VETO_at_rungs_0_to_3"),
 ("the post-unmute damper has no window", "moment",
  '        elif unmuted_at is not None and (now - unmuted_at) < POST_UNMUTE_DAMPER_S:',
  '        elif unmuted_at is not None:',
  TG, "test_the_POST_UNMUTE_damper_outlives_the_mute"),
 ("the refractory is ignored", "moment",
  '        if isinstance(who, str) and self._refractory_left(who, rung, now) > 0.0:',
  '        if False:',
  TG, "test_the_REFRACTORY_is_read_by_QUERY_over_the_act_rows"),
 ("an unreadable act stamp is treated as OLD rather than fresh", "moment",
  '            if age < 0 or _epoch(payload.get("ts")) == 0.0:\n                return window',
  '            if False:\n                return window',
  TG, "test_an_act_row_with_an_UNREADABLE_STAMP_refuses_rather_than_acts"),
 ("epsilon overrides every refusal, not just the posterior", "moment",
  '        if refusal == "posterior" and self._epsilon(who):',
  '        if refusal is not None and self._epsilon(who):',
  TG, "test_EPSILON_fires_where_the_POSTERIOR_refused_and_only_there"),
 ("epsilon is random without an injected rng", "moment",
  '        if not isinstance(who, str) or self._rng is None:\n            return False',
  '        if not isinstance(who, str):\n            return False',
  TG, "test_without_an_rng_epsilon_is_DETERMINISTICALLY_off"),
 ("a speech rung is accepted as if it existed", "moment",
  '        if rung not in rows.ACT_RUNGS + (rows.RUNG_COMPOSED, rows.RUNG_VALENCE):',
  '        if False:',
  TG, "test_a_rung_THAT_IS_NOT_BUILT_is_refused_with_a_reason"),
 ("the knob-off path withholds jobs anyway", "loop",
  '        if self.config.social_moment:\n            return frozenset({ROUTE_JOB, APPRAISE_JOB})',
  '        if True:\n            return frozenset({ROUTE_JOB, APPRAISE_JOB})',
  TL, "test_the_knob_OFF_registers_exactly_the_jobs_it_always_did"),
 ("the knob-on path takes the gate's own inputs too", "loop",
  '            return frozenset({ROUTE_JOB, APPRAISE_JOB})',
  '            return frozenset({ROUTE_JOB, APPRAISE_JOB, PRESENCE_JOB})',
  TL, "test_the_knob_ON_withholds_route_and_appraise_and_NOTHING_ELSE"),
 ("a withheld job is registered and merely unscheduled", "loop",
  '            if spec.name in superseded:',
  '            if False:',
  TL, "test_a_withheld_job_is_not_merely_unscheduled"),
]

bad = [(n, w, OK[w].count(a)) for n, w, a, _b, _tf, _t in M if OK[w].count(a) != 1]
if bad:
    for name, which, n in bad:
        print(f"ANCHOR  {name}: {n} matches in {which} (must be exactly 1)")
    sys.exit(2)

holes = 0
for name, which, a, b, tf, test in M:
    r0 = run(tf, test)
    if r0.returncode != 0:
        print(f"BASELINE RED for {test}\n" +
              "\n".join(ln for ln in r0.stdout.splitlines()
                        if ln.startswith(("FAILED ", "ERROR "))))
        sys.exit(2)
    write(F[which], OK[which].replace(a, b, 1))
    r = run(tf, test)
    write(F[which], OK[which])
    print(("HOLE    " if r.returncode == 0 else "caught  ") + name)
    holes += r.returncode == 0

for k, f in F.items():
    write(f, OK[k])
    assert f.read_text() == (SNAP / f"{k}.d2").read_text(), f"{k} not restored"
print(f"\n{len(M)} mutants, {holes} hole(s)")
sys.exit(1 if holes else 0)
