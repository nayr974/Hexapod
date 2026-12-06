"""BRIEF 857: THE ONE WAY onnxruntime IS IMPORTED, with its telemetry off.

onnxruntime 1.29.0 (the wheel in both live venvs, sha256 A8Zm-5gp... for the
pybind .so) carries Microsoft's 1DS telemetry client. Measured in a
network-less bench (docs/results/857-onnxruntime-telemetry.md): at the first
session it reads /etc/machine-id, /etc/os-release, /proc/cpuinfo and
/proc/self/cmdline, runs `sh -c "echo `blkid; hostname`"`, keeps events in
~/.cache/Microsoft/DeveloperTools/.onnxruntime/onnxruntime.db, and within ten
seconds opens HTTPS to mobile.events.data.microsoft.com. Nothing leaves the two
boxes (844), so every process that runs onnxruntime imports it HERE.

WHAT STOPS IT IN THIS BUILD, measured (15 min each, strace): the variable
`ORT_DISABLE_TELEMETRY=1`, present when `onnxruntime` is IMPORTED (in the
process's environment from the start, or set in-process before the import):
no machine-id, no cmdline, no blkid, no connect. Set AFTER the import it does
nothing, and `onnxruntime.disable_telemetry_events()` alone does nothing
either (both still read machine-id and opened :443). So this sets the variable
first, imports, then also makes the API call (the library's own switch, kept in
case a later build honours it), and says so loudly if onnxruntime was already
imported without the variable.

The unit environments set the variable too (brain.env, perception.env, the TTS
container), so a process that reached onnxruntime some other way still starts
with it. A byte-identical copy lives in `brain` and in `perception` (neither
package depends on the other), held equal by
tests/rules/test_857_onnxruntime_telemetry_off.py, which also refuses an
`import onnxruntime` anywhere else in the product's source.
"""
from __future__ import annotations

import logging
import os
import sys
from types import ModuleType

log = logging.getLogger(__name__)

#: the variable this build reads at import (a string in the pybind .so)
TELEMETRY_ENV = "ORT_DISABLE_TELEMETRY"


def load_onnxruntime() -> ModuleType:
    """`onnxruntime`, imported with its telemetry switched off."""
    if "onnxruntime" in sys.modules and os.environ.get(TELEMETRY_ENV) != "1":
        #: the variable is read at import; too late for this process now
        log.warning("onnxruntime was imported before %s=1 was set: its telemetry "
                    "is ON in this process (set it in the unit's environment)",
                    TELEMETRY_ENV)
    os.environ[TELEMETRY_ENV] = "1"
    import onnxruntime

    onnxruntime.disable_telemetry_events()
    return onnxruntime
