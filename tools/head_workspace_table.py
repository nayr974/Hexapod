"""Measure the head's reachable workspace with the Pi's own IK (brief 629c).

`body/src/body/motion/workspace.py` carries the output as a constant; this is
how it was made, so the numbers have a source a reader can re-run. The body
does NOT import this and does not need the IK library at run time.

Run it OFF the robot, in a throwaway venv with the SDK's own IK and its data:

    python -m venv /tmp/ik && /tmp/ik/bin/pip install \\
        reachy_mini_rust_kinematics==1.0.3 numpy scipy
    # the Pi's file: /venvs/mini_daemon/lib/python3.12/site-packages/
    #                reachy_mini/assets/kinematics_data.json
    /tmp/ik/bin/python -I tools/head_workspace_table.py kinematics_data.json

It mirrors `reachy_mini/kinematics/analytical_kinematics.py` on the Pi:
the same branches from `kinematics_data.json`, `head_z_offset` added to z,
and `inverse_kinematics_safe(pose, body_yaw, max_relative_yaw=65 deg,
max_body_yaw=160 deg)`, whose NaN is the daemon's "head pose not achievable"
(`daemon/backend/abstract.py`, `update_target_head_joints_from_ik`). Poses are
built as `reachy_mini.utils.create_head_pose` builds them: extrinsic xyz
Euler, translation in metres.

For each head height (TZ_ROWS), |roll| (ROLL_COLS) and |head yaw relative to
the body| (YAW_BUCKETS, an upper edge) it prints the largest whole degree of
SENT pitch, chin up and chin down, that solves for EVERY corner: tx and ty in
{-10, 0, +10} mm (the limiter holds both inside 10 mm), both roll signs and
both yaw signs, at body yaw 0. -1 is no pitch at all. The search stops at
SEARCH_DEG, past the channel's limits.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys

import numpy as np
from reachy_mini_rust_kinematics import ReachyMiniRustKinematics
from scipy.spatial.transform import Rotation

TZ_ROWS = [round(-0.020 + 0.001 * i, 3) for i in range(51)]
ROLL_COLS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
YAW_BUCKETS = [0.4, 0.8, round(math.radians(65.0), 4)]
TXY = (-0.010, 0.0, 0.010)
SEARCH_DEG = 45


def main(path: str) -> None:
    raw = open(path, "rb").read()
    data = json.loads(raw)
    kin = ReachyMiniRustKinematics(data["motor_arm_length"], data["rod_length"])
    for m in data["motors"]:
        kin.add_branch(m["branch_position"],
                       np.linalg.inv(m["T_motor_world"]).tolist(),
                       1 if m["solution"] else -1)
    zoff = data["head_z_offset"]

    def solves(x, y, z, roll, pitch, yaw) -> bool:
        pose = np.eye(4)
        pose[:3, :3] = Rotation.from_euler("xyz", [roll, pitch, yaw]).as_matrix()
        pose[:3, 3] = [x, y, z + zoff]
        joints = kin.inverse_kinematics_safe(
            pose.tolist(), body_yaw=0.0, max_relative_yaw=math.radians(65.0),
            max_body_yaw=math.radians(160.0))
        return not np.any(np.isnan(np.array(joints, dtype=float)))

    def room(z, roll, yaw, sign) -> int:
        best = -1
        for d in range(SEARCH_DEG + 1):
            pitch = sign * math.radians(d)
            if all(solves(x, y, z, r, pitch, w)
                   for x in TXY for y in TXY for r in {roll, -roll} for w in {yaw, -yaw}):
                best = d
            else:
                break
        return best

    print(f"# kinematics_data.json sha256 {hashlib.sha256(raw).hexdigest()}")
    for name, sign in (("CHIN_UP_DEG", -1), ("CHIN_DOWN_DEG", 1)):
        print(f"{name} = (")
        for yaw in YAW_BUCKETS:
            print(f"    (  # |relative yaw| <= {yaw} rad")
            for z in TZ_ROWS:
                cells = ", ".join(f"{room(z, r, yaw, sign):2d}" for r in ROLL_COLS)
                print(f"        ({cells}),  # tz {z:+.3f}")
            print("    ),")
        print(")")


if __name__ == "__main__":
    main(sys.argv[1])
