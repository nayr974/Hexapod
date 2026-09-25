"""Task 111 B.3: each mutant is one plausible wrong body-side poller.

The three sequence tests passed on their first run, which by this repo's own
rule is not yet evidence of anything (CLAUDE.md: "a check is seen to fail
before it is trusted"). Every mutant below is a way this module could have been
written that looks right; the line names the test that must catch it.

A mutant that does not PARSE is reported BROKEN, not as a hole -- the fault the
110 B.5 harness made once and now refuses (results 110).
"""
import pathlib, re, subprocess, sys

SRC = pathlib.Path("body/src/body/motion/touch.py")
TEST = "tests/rules/test_body_touch_out.py"
orig = SRC.read_text()

MUTANTS = [
    # -- the split with the brain -----------------------------------------
    ("press only, no release (the far side's expiry branch starves)",
     "        self._release_if_due(now)\n        return False",
     "        return False"),
    ("the body suppresses at start-up, i.e. the body JUDGES",
     "        pose_spike = self._sample_pose(cmd_head, settled, now, dt)",
     "        if self.samples < 500:\n            return False\n"
     "        pose_spike = self._sample_pose(cmd_head, settled, now, dt)"),
    ("held_ms in seconds, not milliseconds",
     "held = max(0, int(round((now - self._pressed_at) * 1000.0)))",
     "held = max(0, int(round(now - self._pressed_at)))"),
    # -- the self-motion gate ---------------------------------------------
    ("no settle gate at all: the robot's own move is a tap",
     "        settled = (\n            self._last_fast_t is None\n"
     "            or (now - self._last_fast_t) >= self.settle_s\n        )",
     "        settled = True"),
    ("the jerk's previous sample survives the move (a stale prev)",
     "            self._jerk.reset()\n            return False",
     "            return False"),
    ("a body that has never moved reads as UNSETTLED",
     "            self._last_fast_t is None\n            or (now - self._last_fast_t)",
     "            self._last_fast_t is not None\n            and (now - self._last_fast_t)"),
    # -- the channels ------------------------------------------------------
    ("the accel baseline follows a spike upward",
     "        if hp < self.thresh_ms2:\n            alpha",
     "        if True:\n            alpha"),
    ("the accel channel ignores the settle gate",
     "        return self._accel.update(accel, now, dt) and settled",
     "        return self._accel.update(accel, now, dt)"),
    ("a level above threshold spikes every poll (no rising edge)",
     "        rising = hp >= self.thresh_ms2 and not self._above",
     "        rising = hp >= self.thresh_ms2"),
    ("the pose error drops its rotation leg",
     "    hit = rate_t > self.rate_trans_m_s or rate_r > self.rate_rot_rad_s",
     "    hit = rate_t > self.rate_trans_m_s"),
]

bad = 0
for name, old, new in MUTANTS:
    if orig.count(old) != 1:
        print(f"SKIP  {name}: anchor matched {orig.count(old)}x"); bad += 1; continue
    SRC.write_text(orig.replace(old, new, 1))
    try:
        proc = subprocess.run([".venv/bin/python", "-m", "pytest", TEST, "-p", "no:warnings",
                               "-q", "--tb=no"], capture_output=True, text=True, timeout=900)
    finally:
        SRC.write_text(orig)
    out = proc.stdout + proc.stderr
    if "errors during collection" in out or "SyntaxError" in out or "IndentationError" in out:
        print(f"BROKEN  {name}: the mutant does not parse"); bad += 1; continue
    caught = sorted(set(re.findall(r"^FAILED \S+::(\S+)", out, re.M))
                    | set(re.findall(r"^ERROR \S+::(\S+)", out, re.M)))
    if caught:
        print(f"caught  {name}\n          by {', '.join(caught)}")
    else:
        print(f"NOT CAUGHT  {name}  <-- a hole"); bad += 1
sys.exit(1 if bad else 0)
