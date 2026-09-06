# base

**Not a Python package.** `REWRITE-PLAN.md` section 4:

> ```
> base/
>   firmware/     Teensy 4.1 PlatformIO project
>   ros2_ws/      base_bridge, launch files, nav2 and slam params
>   sim/          MuJoCo model, Isaac Lab env, actuator ID scripts
> ```

Three toolchains that are not `uv` projects and must not be pulled into the
root workspace:

- `firmware/` — a PlatformIO project (C++ for the Teensy 4.1). Its
  environment is `platformio.ini`, not `pyproject.toml`. The wire format it
  speaks is the **Base protocol v1** contract,
  `docs/contracts/base-protocol-v1.md` (`REWRITE-PLAN.md` section 5.3).
- `ros2_ws/` — a colcon workspace: the `base_bridge` package, launch files,
  and the nav2 / slam parameter sets. ROS 2 packages are built by colcon
  against a ROS distribution, not by `uv`.
- `sim/` — the MuJoCo model, the Isaac Lab environment and the actuator
  identification scripts (`DESIGN-SUMMARY.md` 8.1). Simulator-pinned
  environments; the tests that read this live in `tests/sim/`.

Empty at task 07 — the skeleton only.
