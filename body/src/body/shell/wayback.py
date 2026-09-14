"""The way back: stop whatever app is running and start the old one.

results 37 B.1.1 measured how app selection actually works, and it is not
what the brief assumed:

  * "current app" lives in `AppManager.current_app`, in the daemon's memory,
    and nowhere else -- no name file, no config entry, no symlink.
  * `restart-current-app` reads the name off the process running RIGHT NOW,
    so it cannot select anything else, and it answers 400 on a fresh daemon
    or after an app has exited cleanly (state DONE).
  * Selection is `POST /api/apps/start-app/{name}`, one app at a time; a
    second `start_app` while one is up raises and answers 400.
  * The daemon API is UNAUTHENTICATED and reachable from the Pi itself and
    from gx10-1 on both addresses (B.1.1, verified, not inferred).

So the way back is two calls in order -- stop, then start by name -- and this
module is them, in the standard library, runnable both as a function (tested)
and as a detached process (used).

WHY DETACHED, AND WHY ITS OUTPUT GOES TO /dev/null

  The first call kills the caller: this app IS the current app. So the helper
  has to outlive its parent, which is `start_new_session=True`.

  Its stdout must NOT be inherited. `manager.py:239-263` reads the app's
  stdout and stderr with `async for line in process.stdout` and only reaches
  `await process.wait()` when both streams hit EOF. A surviving grandchild
  holding the write end of that pipe keeps them open for ever, so the daemon
  would never mark the app DONE and never release -- the app would be gone
  and the daemon would still think it was running. `DEVNULL` on both is what
  makes the way back safe to call.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import urllib.error
import urllib.request

log = logging.getLogger("body.wayback")

APPS_PREFIX = "/api/apps"


def _call(base: str, path: str, *, method: str = "GET", timeout: float = 10.0):
    url = f"{base.rstrip('/')}{path}"
    request = urllib.request.Request(url, method=method)  # noqa: S310 -- http to 127.0.0.1
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            body = response.read().decode("utf-8", "replace")
            try:
                return response.status, json.loads(body)
            except ValueError:
                return response.status, body
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001 -- a failed call is a result
        return None, f"{type(exc).__name__}: {exc}"


def current_app(base: str) -> tuple[int | None, object]:
    return _call(base, f"{APPS_PREFIX}/current-app-status")


def run_way_back(
    base: str,
    app: str,
    *,
    settle_s: float = 1.0,
    timeout_s: float = 60.0,
    sleep=time.sleep,
    call=_call,
) -> list[dict]:
    """stop-current-app, then start-app/<app>, with every answer recorded.

    Returns the step log so the caller can print it. It never raises: the way
    back is the thing you reach for when something has already gone wrong.
    """
    steps: list[dict] = []

    def step(name: str, path: str, method: str) -> tuple[int | None, object]:
        status, body = call(base, path, method=method)
        steps.append({"step": name, "status": status, "body": body})
        log.info("way back: %s -> %s", name, status)
        return status, body

    step("before", f"{APPS_PREFIX}/current-app-status", "GET")
    step("stop", f"{APPS_PREFIX}/stop-current-app", "POST")
    # The stop kills this process's parent. Give the daemon a moment to reap
    # it and release the robot lock before asking it to start another app;
    # `start_app` raises (400) while one is still up.
    deadline = time.monotonic() + timeout_s
    while True:
        sleep(settle_s)
        status, body = call(base, f"{APPS_PREFIX}/current-app-status", method="GET")
        state = body.get("state") if isinstance(body, dict) else None
        if state in (None, "done", "stopped", "error") or status != 200:
            break
        if time.monotonic() >= deadline:
            steps.append({"step": "settle", "status": status, "body": "timed out waiting"})
            break
    step("start", f"{APPS_PREFIX}/start-app/{app}", "POST")
    sleep(settle_s)
    step("after", f"{APPS_PREFIX}/current-app-status", "GET")
    return steps


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="body-wayback", description=__doc__)
    parser.add_argument("--base", required=True, help="the daemon API base url")
    parser.add_argument("--app", required=True, help="the app to start afterwards")
    parser.add_argument("--settle", type=float, default=1.0)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    steps = run_way_back(args.base, args.app, settle_s=args.settle)
    print(json.dumps(steps, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
