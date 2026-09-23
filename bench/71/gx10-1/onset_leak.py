"""Task 71: the input built to fail the speech-onset guard.

The guard is
  tests/rules/test_sev_speech_onset.py::
    test_nothing_here_ever_published_the_runtime_directory_state_file

and what it forbids is THIS PROCESS publishing
`$XDG_RUNTIME_DIR/hexapod/speech-onset.json`. On gx10-1 that path is the live
robot's state file and must not be touched, so the demonstration pins
`XDG_RUNTIME_DIR` at an isolated root (`/dev/shm/hexapod-71` by default) in
`pytest_sessionstart` -- after the conftest's `pytest_configure` has set its
redirect, so the redirect is left exactly as the suite has it. Production's
resolvers then hand back `<root>/hexapod/speech-onset.json`, and nothing here
reaches `/run/user/1000`.

Three modes, chosen by `HEXAPOD_71_MODE`:

  clean   (default) pin the runtime directory and publish nothing.
  publish build the REAL `brain.speech_onset.OnsetWriter` on that path and
          `start()` it -- an actual suite publish, carrying this pytest
          process's own pid, which is exactly the leak the guard is for.
  inside  leave the file alone and point `BRAIN_SPEECH_ONSET_PATH` INSIDE the
          pinned runtime directory: a redirect that redirects nowhere.

Loaded with `-p onset_leak`; the suite never imports it.
"""

from __future__ import annotations

import os
import pathlib

ROOT = pathlib.Path(os.environ.get("HEXAPOD_71_ROOT", "/dev/shm/hexapod-71"))


def pytest_sessionstart(session) -> None:
    mode = os.environ.get("HEXAPOD_71_MODE", "clean")
    (ROOT / "hexapod").mkdir(parents=True, exist_ok=True)
    os.environ["XDG_RUNTIME_DIR"] = str(ROOT)
    target = ROOT / "hexapod" / "speech-onset.json"
    print(f"[leak] mode={mode} XDG_RUNTIME_DIR={ROOT} target={target} "
          f"pid={os.getpid()}")

    if mode == "publish":
        from brain.speech_onset import OnsetWriter
        OnsetWriter(str(target)).start()
        print(f"[leak] published {target}: {target.read_text()}")
    elif mode == "inside":
        os.environ["BRAIN_SPEECH_ONSET_PATH"] = str(ROOT / "hexapod" / "x.json")
        print(f"[leak] BRAIN_SPEECH_ONSET_PATH="
              f"{os.environ['BRAIN_SPEECH_ONSET_PATH']}")
