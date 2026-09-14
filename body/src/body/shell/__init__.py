"""The thin body app's shell: task 37 Part B.2.

`body.frames` (Part A) is the protocol. This package is everything around it
that has to run on the CM4: the config, the journald writer, the clock, the
frame source, the local HTTP surface, the WebSocket client and the link
supervisor. `body.main` wires them together.

EVERY IMPORT IN THIS PACKAGE IS THE STANDARD LIBRARY.

  Not a style preference. The wheel goes into `/venvs/apps_venv` with
  `pip install --force-reinstall --no-deps` (results 37 B.1.5: 1.3 G free,
  91 % full, 139 distributions already), so anything imported here that is
  not already in that venv is an ImportError on the robot and nowhere else.
  gx10-1 cannot check what apps_venv holds without touching the Pi, and this
  session may not touch the Pi -- so the only claim that can be MADE from
  here is "stdlib", and it is the claim this package keeps. The one thing
  even a stdlib-only app depends on is the interpreter: Python 3.12.12 in
  both venvs (results 37 B.1.4).

WHAT IT DOES NOT DO

  Slice 1 is a measurement window, not a switch (task 37 Part B.3). Nothing
  here opens the SDK client, the motors, ALSA or a camera. The daemon takes
  the robot lock before it spawns the app (`manager.py` `start_app`), so the
  lock is held whether or not this app touches hardware; it does not.
"""

__all__ = []
