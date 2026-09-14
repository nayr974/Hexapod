# body

body: the thin Reachy CM4 app (REWRITE-PLAN.md section 4).

Two halves, one distribution:

* `src/body/frames.py` — body protocol v2's **body half** (task 37 Part A):
  the ten body-to-brain builders, `BodyState`, `apply`, the backoff rules.
  Pure: no socket, no hardware.
* `src/body/shell/` and `src/body/main.py` — the **shell** (task 37 Part
  B.2): config, a journald datagram writer, the monotonic clock, the frame
  source, the local HTTP surface, a stdlib WebSocket client and the link
  supervisor. `python -m body.main` is what the daemon runs.

## The one rule this package is built around

**Standard library only.** The wheel is installed into the robot's shared
`/venvs/apps_venv` with `pip install --force-reinstall --no-deps` (results 37
B.1.5: the SD card is 91 % full with 1.3 G free, and apps_venv already holds
139 distributions), so an import of anything else is an ImportError on the
robot — and an app that fails to start is not restarted by anything
(`monitor_process` marks ERROR and releases the robot lock; the unit's
`Restart=on-failure` covers the daemon). `tests/body/test_shell_packaging.py`
walks the AST of every file here and fails on a third-party import.

## The app name is `body`, and it is four names at once

The daemon starts an app by `entry_points(group="reachy_mini_apps")
.select(name=<app>)` and then runs `<apps_venv>/bin/python -u -m <that entry
point's module>`. Keeping the entry-point name equal to the distribution name
and to the package directory also keeps `_find_app_main_file` (which looks
for `site-packages/<app>/main.py`) and `uninstall_package` (which
pip-uninstalls by the app name) on their no-subprocess branches.

    POST /api/apps/start-app/body     # select it
    POST /api/apps/stop-current-app   # and the way back is stop, then
    POST /api/apps/start-app/rrrobot  # start by name (results 37 B.1.1)

## What it does not do

Nothing in this package imports `reachy_mini`, opens ALSA, a camera, or a
motor. Slice 1 is a measurement window, not a switch: while this app is the
current app the robot does not listen, speak, move or see.

## Building the wheel

    uv build --wheel --out-dir body/env/wheels body

(`make robot-build-wheel` builds **RRRobot's** wheel, not this one: it calls
`body/deploy/robot_deploy.py --build-only`, whose `RRROBOT_ROOT` is
`~/Repos/RRRobot/robot`.)
