"""The thin body app's shell: task 37 Part B.2.

`body.frames` (Part A) is the protocol. This package is everything around it
that has to run on the CM4: the config, the journald writer, the clock, the
frame source, the camera, the local HTTP surface, the WebSocket client and
the link supervisor. `body.main` wires them together.

EVERY IMPORT AT MODULE SCOPE IN THIS PACKAGE IS THE STANDARD LIBRARY.

  Not a style preference. The wheel goes into `/venvs/apps_venv` with
  `pip install --force-reinstall --no-deps` (results 37 B.1.5: 1.3 G free,
  91 % full, 139 distributions already), so anything imported here that is
  not already in that venv is an ImportError on the robot and nowhere else.
  gx10-1 cannot check what apps_venv holds without touching the Pi, and this
  session may not touch the Pi -- so the only claim that can be MADE from
  here is "stdlib", and it is the claim this package keeps. The one thing
  even a stdlib-only app depends on is the interpreter: Python 3.12.12 in
  both venvs (results 37 B.1.4).

  Slice 2 adds ONE non-stdlib name to this sub-package, `gi`, in ONE module,
  `shell/camera.py`, inside ONE function, `load_gst()`. Task 38 window 5
  adds a second, `serial`, in `shell/eyes.py`, inside `open_serial()` and
  `find_eyes_port()`. Neither is a dependency and `body/pyproject.toml`
  still declares none: `gi` is already in apps_venv (GStreamer 1.26.2) and
  pyserial is too (3.5, measured 2026-09-15), and `--no-deps` would not
  install a declared one anyway. Because both imports are inside functions,
  a box without them -- which is gx10-1 and every box that is not the robot
  -- starts the shell, serves `/status` and `/healthz`, runs its brain link,
  reports `camera: unknown` and runs with `eyes.state` `disabled`.
  `tests/body/test_shell_packaging.py` states the rule in two halves, each
  seen to fail: module-scope imports are stdlib, and the non-stdlib names
  anywhere in the package are EXACTLY the three on `SEAMS`, each in its own
  module, inside a function, behind `except ImportError`.

WHAT IT DOES, AND WHAT IT USED NOT TO

  Slice 1 was a measurement window, not a switch (task 37 Part B.3), and
  slice 2 widened it by exactly one thing: the camera, behind `BODY_CAMERA`,
  off by default. That paragraph is history as of slice 4: task 40 B.1 makes
  `BODY_CAMERA`, `BODY_AUDIO` and `BODY_MOTION` default ON, because the shell
  is the robot's app between windows now and not a window's, so the shell
  opens the camera, the SDK client and ALSA unless a key says otherwise, and
  `shell/config.py` carries the argument for each. The daemon takes the robot
  lock before it spawns the app (`manager.py` `start_app`), so the lock is
  held either way. On a box that has none of that hardware -- gx10-1 and
  every developer machine -- the three seams are guarded imports inside
  functions, so the shell still starts, still serves `/status` and
  `/healthz`, and reports `unknown` for what it could not check.
"""

__all__ = []
