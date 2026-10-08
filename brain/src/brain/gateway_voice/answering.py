"""THE ONE DEFINITION OF "THE VOICE BOX IS ANSWERING". Task 143 item 1.

WHAT IT IS FOR. Two places in this repo ask "is TTS up?" and until this module
existed they asked it in two different shapes:

  * `tools/quiet_gate.py`'s CLAUSE 4 -- one GET at the TTS base URL, where ANY
    HTTP status answers and only a connect failure, a timeout or a `000` does
    not. That rule is not a guess: it was written after the speech box wedged
    on 2026-09-24 with clauses 1-3 all reading OPEN through the whole outage,
    and both endpoints read **401** on 2026-09-26 11:57Z, which is a server
    answering.
  * `brain/social/submit.py`'s `tts_ok` probe -- which had NO definition at
    all, because `app.py` wired `tts_ok=None` and `submit._tts_ok` fails
    closed on a missing probe. Every rung-4 remark the robot ever decided to
    make was refused `tts_down`: 799 `social.l4` rows with `job=words,
    admitted=0, reason='tts_down'` between 2026-10-04T21:51:19.410Z and
    2026-10-05T16:05:55.162Z, and **not one admitted words row in the store**,
    while the box answered throughout.

So the definition lives HERE, once, and the probe below is the whole of it.

WHERE IT LIVES AND WHY IT IS NOT IMPORTED BY THE GATE. The obvious shape --
`tools/quiet_gate.py` imports this module -- is REFUSED BY THE GATE'S OWN
DOCSTRING, which says it in two places: "The gate deliberately imports nothing
from `brain/`: a half-applied refactor in the live tree is un-importable for as
long as it takes to finish ... a gate that cannot run in that minute is a gate
that is missing when it is most needed", and "Nothing under `brain/` may become
an import of this file." Both directions are therefore shut, and `tools/` is
not on the brain service's import path in any case (it is not a workspace
member -- `pyproject.toml`'s `members`). A THIRD HOME was considered and does
not exist: `base/` and `console/` are explicitly NOT workspace members either.

So the arrangement is the one the gate's own docstring prescribes for every
other name it copies, and which this repo already runs for `ALL_STATES`,
`TERMINAL_STATES` and `TURN_ROLES`: **the definition is here, the gate carries
a copy with the file it was copied from, and a TEST imports both and proves
they still agree.** "THE TESTS IMPORT THE WRITER; THE TOOL DOES NOT." The test
is `tests/rules/test_social_tts_probe.py::test_the_gate_and_the_brain_agree_
about_what_answering_means`, and it does not compare constants -- it drives
BOTH implementations over the same table of outcomes (200, 401, 404, 500, a
connect refusal, a timeout) and asserts the verdicts match, so a drift in the
RULE and not only in the URL is caught.

WHAT IT IS NOT. It is not `Qwen3TtsEngine.health()`, which is `GET /health` and
raises on anything but 200 (`tts.py`). That is a stricter question and it is
the right one for the engine wrapper's own callers; it is not the question
clause 4 asks, and widening clause 4 to it would tighten the RESTART GATE as a
side effect of a speech feature -- a gate that false-SHUTs costs Ryan restarts.
It is also not `console/health.py`'s `health_url` probe, which is a page's
on-demand reading of `/health`.

THE URL IS CONFIGURATION, NOT A CONSTANT HERE. The brain already has one:
`BRAIN_VOICE_TTS_URL`, on `config.voice.tts_url` (`gateway_voice/config.py`),
which is `http://10.0.0.45:8013` live (read from the brain child's own environ,
2026-10-08 03:4xZ; it was `http://192.168.200.2:8013` until Ryan unplugged the
200G fabric on 2026-10-07/08, task 147) and `http://127.0.0.1:8013` by code
default. No new knob (RYAN-DECISIONS 41): the probe reads the URL the brain
already speaks to TTS on, so it cannot probe one box and speak to another --
which is the same reason `tools/quiet_gate.py`'s clause 4 stopped carrying a
literal of its own on 2026-10-08 and now reads that key too.
"""

from __future__ import annotations

import logging
import re
import urllib.error
import urllib.request

log = logging.getLogger("brain.gateway_voice.answering")

#: THE PROBE'S BUDGET, and it is small on purpose. `submit.pre_checks` calls
#: the probe SYNCHRONOUSLY from the event loop and only when every other door
#: is already open -- not resting, not speaking, no run in flight -- so the
#: window in which this can stall anything is the window in which nothing is
#: happening. It is still a stall, so it is bounded at one second rather than
#: at the gate's own 5 s `--http-timeout`: a remark is worth at most a second
#: of the loop, and a voice box that needs longer than a second to return a
#: status line is not one to speak into.
TTS_PROBE_TIMEOUT_S = 1.0


def answering(url: str, timeout: float = TTS_PROBE_TIMEOUT_S) -> dict[str, object]:
    """One GET. Answered (ANY status) vs did not answer, and which.

    **This is `tools/quiet_gate.py`'s `probe()`, deliberately line for line**,
    including the `ws://`/`wss://` rewrite, so the two cannot differ in a case
    neither author thought about. The copy is checked by the test named in the
    module docstring, not by reading the two side by side.

    Returns the reading rather than a bool so a caller can say WHICH answer it
    got; `tts_answering` is the bool the pre-checks want.
    """
    target = re.sub(r"^ws://", "http://", re.sub(r"^wss://", "https://", str(url)))
    try:
        with urllib.request.urlopen(                       # noqa: S310 - fixed schemes
            urllib.request.Request(target, method="GET"), timeout=timeout
        ) as r:
            return {"url": url, "probed": target, "answered": True, "status": r.status}
    except urllib.error.HTTPError as exc:
        #: 401 AND 404 ARE A SERVER ANSWERING. Both endpoints read 401 on
        #: 2026-09-26 11:57Z with the box healthy, and the bare TTS base reads
        #: 401 today while `/health` reads 200.
        return {"url": url, "probed": target, "answered": True, "status": exc.code}
    except urllib.error.URLError as exc:
        reason = exc.reason
        name = type(reason).__name__ if isinstance(reason, BaseException) else str(reason)
        return {"url": url, "probed": target, "answered": False, "status": "000",
                "failure": name}
    except TimeoutError:
        return {"url": url, "probed": target, "answered": False, "status": "000",
                "failure": "timeout"}
    except Exception as exc:                               # noqa: BLE001 - a probe never raises
        return {"url": url, "probed": target, "answered": False, "status": "000",
                "failure": type(exc).__name__}


def tts_answering(url: str | None, timeout: float = TTS_PROBE_TIMEOUT_S) -> bool:
    """Is the voice box answering at `url`? The bool `submit.pre_checks` wants.

    **A MISSING URL IS NOT A PASS**, for the same reason `submit._tts_ok`
    refuses a missing probe: a remark the robot cannot say is worse than
    silence, and a process that does not know where TTS is has not checked it.
    """
    if not url:
        log.warning("tts probe: no TTS url configured; reading NOT answering")
        return False
    return bool(answering(url, timeout)["answered"])


__all__ = ["TTS_PROBE_TIMEOUT_S", "answering", "tts_answering"]
