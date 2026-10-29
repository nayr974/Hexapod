"""Bounded read of one Docker boot. No /metrics, docker exec, or model reads."""
from __future__ import annotations

import datetime
import json
import re
import subprocess
from typing import Any

TIMEOUT_S = 2.0  # each of three subprocesses; caller runs off the event loop

#: How far past `StartedAt` the boot's own lines are looked for. Unchanged by
#: 288; it is the window, and 288 changes only how the window is FETCHED.
BOOT_WINDOW_MIN = 30

#: ===================== TASK 288: WHY THERE IS A SECOND WAY TO GET THE WINDOW
#:
#: **DOCKER'S TIME-FILTERED LOG READ STOPS AT THE END OF A ROTATED FILE AND
#: REPORTS AN EMPTY WINDOW, WHICH READS EXACTLY LIKE AN ENGINE THAT NEVER
#: BOOTED.** Measured on gx10-1, 2026-10-29, container `qwen38-flash`:
#:
#:   docker logs --timestamps --since <StartedAt> --until <+30m>   0 lines
#:   docker logs --timestamps --tail 100000 | grep 'startup complete'
#:                                 2026-10-26T05:06:56.590556448Z   1 line
#:
#: The same boot, in the same container's log, invisible to one call and
#: present in the other. The discriminator is one instant,
#: 2026-10-24T10:00:33.376640517Z -- the last line written before the box lost
#: power at 10:00:00Z. `--since/--until` windows BEFORE it return lines (915
#: for 09:00-09:30Z); every window AFTER it returns zero, including the live
#: one. `--tail 132000` reaches back to 2026-10-24T18:37:08Z and runs to now;
#: `--tail 133000` collapses to 128 lines ending at that same instant. So the
#: log is rotated into at least two files, the older one's last entry is the
#: partial write the power cut left, and docker's FORWARD reader -- which is
#: what any time filter uses -- terminates there instead of continuing into
#: the newer file. (The partial-entry attribution is inferred: the json files
#: under `/var/lib/docker` need root and this box has none. The BEHAVIOUR
#: above is measured, and it is what the fix answers.)
#:
#: The cost of believing the empty window: 3,069 `engine_boot_verified` rows,
#: every one `unavailable`, from 2026-10-24T18:30:12Z to 2026-10-29T01:19:59Z,
#: `errors: 0` throughout, while the engine served -- five days of a counter
#: that could not fail. Results 288.
#:
#: **THE FALLBACK IS A BACKWARDS READ WITH THE TIME FILTER APPLIED HERE**, and
#: that is the whole trick: `--tail` alone is what the pre-288 comment on the
#: windowed read rightly refused, because docker applies `--tail` BEFORE
#: `--until` and can hand back a newer boot's lines for an older boot's
#: question. Filtering the tailed text by each line's own `--timestamps` stamp
#: keeps the window exact, so the parser still sees one boot and never a
#: mixture. The old call stays FIRST: it is one cheap read and it is correct
#: whenever docker's forward reader is healthy.
#:
#: The depths are a ladder and the first whose WINDOW PARSES wins. They are
#: sized from this engine's measured log rate -- about 35,000 lines a day
#: while serving (32,349 on 2026-10-23, 38,059 on 2026-10-22) -- so they reach
#: a boot roughly 3 hours, 1 day, 3.4 days and 5.7 days old. Beyond the last
#: one the boot is out of reach and the read says so in one word instead of
#: re-asking for ever: `BootProbes` has the bound.
#:
#: NOT MONOTONE, AND THAT IS WHY THE LADDER TAKES THE FIRST THAT PARSES RATHER
#: THAN THE FIRST THAT REACHES BACK FAR ENOUGH: a depth that seeks past the
#: stopping point hands back LESS log than a shallower one (133,000 -> 128
#: lines above), so "did this read cover the window" is not a function that
#: grows with the depth. Parsing is.
TAIL_DEPTHS: tuple[int, ...] = (5_000, 40_000, 120_000, 200_000)

#: 288. WHY THE STATUS WAS UNAVAILABLE, in our own closed vocabulary. The row
#: carried `type(exc).__name__ + ': boot identity unavailable'` and nothing
#: else, so `ValueError: boot identity unavailable` was the whole answer for
#: three different ValueErrors; 3,069 rows could not say which. These are
#: OUR words, never docker's output -- the no-credentials rule the reason
#: string already keeps.
UNAVAILABLE_NO_CONTAINER = "no_container_configured"
UNAVAILABLE_NOT_RUNNING = "engine_not_running"
UNAVAILABLE_IDENTITY_CHANGED = "engine_changed_during_read"
UNAVAILABLE_BOOT_NOT_IN_LOG = "boot_not_in_readable_log"
UNAVAILABLE_DOCKER = "docker_read_failed"

#: A `docker logs --timestamps` stamp, with docker's nanoseconds. Python's
#: `fromisoformat` takes at most 6 fractional digits, so the fraction is
#: TRIMMED rather than the stamp compared as text: a string compare is not a
#: time filter (CLAUDE.md), and two formats that differ by one digit compare
#: wrongly and silently.
_STAMP = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\.\d+)?(Z|[+-]\d{2}:?\d{2})")


def stamp_of(text: str) -> datetime.datetime | None:
    """The line's own stamp, or None when the line carries none.

    None is not a time and is never treated as one: a line without a stamp is
    a continuation of the line before it (the loader's progress bars write
    bare carriage returns, which is why `parse_boot` matches patterns and
    never line indices), so `window_lines` inherits the previous verdict for
    it rather than guessing a time.
    """
    m = _STAMP.match(text)
    if not m:
        return None
    frac = (m.group(2) or "")[:7]
    zone = m.group(3)
    zone = "+00:00" if zone == "Z" else (
        zone if ":" in zone else zone[:3] + ":" + zone[3:])
    try:
        return datetime.datetime.fromisoformat(m.group(1) + frac + zone)
    except ValueError:
        return None


def window_lines(text: str, begin: datetime.datetime,
                 until: datetime.datetime) -> str:
    """The lines of `text` stamped inside [begin, until]. The time filter that
    docker would have applied, applied here, so a tailed read answers the same
    question the windowed read asks."""
    keep: list[str] = []
    inside = False
    for line in text.split("\n"):
        at = stamp_of(line)
        if at is not None:
            inside = begin <= at <= until
        if inside:
            keep.append(line)
    return "\n".join(keep)


def parse_boot(text: str) -> dict[str, Any]:
    blocks = re.findall(r'Setting attention block size to (\d+) tokens', text)
    models = re.findall(r"model=['\"]([^'\"]*/models--([^/'\"]+)/snapshots/([^/'\"]+))", text)
    if not blocks or not models or 'Application startup complete' not in text:
        raise ValueError('boot log lacks SERVE, attention block, or resolved snapshot')
    _, repo, snapshot = models[-1]
    return dict(block=int(blocks[-1]), repo=repo.replace('--', '/'), snapshot=snapshot)


def read_window(command: Any, container: str, started: str,
                begin: datetime.datetime,
                until: datetime.datetime) -> tuple[dict[str, Any] | None, str]:
    """The boot's parsed identity and WHICH read answered, or `(None, 'none')`.

    TASK 288. Two routes, in this order, and the route is returned because a
    verdict whose provenance is not on it cannot be read afterwards: `since`
    is docker's own time filter, one cheap call, correct whenever its forward
    reader is healthy; `tail:<n>` is the backwards read with the SAME window
    applied by `window_lines`, for when it is not.
    """
    #: A READ THAT FAILS DOES NOT ABORT THE LADDER, measured rather than
    #: imagined: the windowed call takes 1.035 s on this container's log
    #: (about 646,000 lines: 514,327 to the stopping point plus the 132,000
    #: the tail reaches past it) and returns nothing, against a 2.0 s
    #: per-call ceiling. If it ever
    #: crosses that ceiling its `TimeoutExpired` would, before this, have
    #: propagated out and taken the fallback with it -- the primary read's
    #: failure silencing the route that exists FOR its failure. Each read is
    #: its own attempt; only a container whose log cannot be read at ALL
    #: raises, and that is a different verdict (`docker_read_failed`) from an
    #: unreadable boot (`boot_not_in_readable_log`).
    delivered = 0
    last_error: Exception | None = None
    try:
        text = command(['logs', '--timestamps', '--since', started,
                        '--until', until.isoformat(), container])
        delivered += 1
        try:
            return parse_boot(text), 'since'
        except ValueError:
            pass
    except Exception as exc:  # noqa: BLE001 - the ladder is the answer to this
        last_error = exc
    for depth in TAIL_DEPTHS:
        try:
            tailed = command(['logs', '--timestamps', '--tail', str(depth),
                              container])
            delivered += 1
        except Exception as exc:  # noqa: BLE001 - try the next depth
            last_error = exc
            continue
        try:
            return parse_boot(window_lines(tailed, begin, until)), f'tail:{depth}'
        except ValueError:
            continue
    if delivered == 0 and last_error is not None:
        raise last_error
    return None, 'none'


def read_boot(container: str | None, *, run: Any = subprocess.run) -> dict[str, Any]:
    out: dict[str, Any] = dict(status='unavailable', block=None, repo=None, snapshot=None,
                               reason_code=None, log_route=None)
    if not container:
        return {**out, 'reason': 'no engine container configured',
                'reason_code': UNAVAILABLE_NO_CONTAINER}
    def command(args: list[str]) -> str:
        r = run(['docker', *args], capture_output=True, text=True, timeout=TIMEOUT_S,
                check=True)
        return r.stdout + (r.stderr if args[0] == 'logs' else '')
    def identity() -> dict[str, Any]:
        # Read only identity, not Config.Env or argv (which may contain secrets).
        return json.loads(command(['inspect', '--format',
            '{"Id":{{json .Id}},"Image":{{json .Image}},"State":{{json .State}}}',
            container]))
    # 288: which of the five it was, set BEFORE the raise that means it. The
    # default is the docker call itself, the only one that is not ours to name.
    code = UNAVAILABLE_DOCKER
    try:
        first = identity()
        state = first['State']
        if not state['Running']:
            code = UNAVAILABLE_NOT_RUNNING
            raise ValueError('engine is not running')
        started = state['StartedAt']
        begin = stamp_of(started)
        if begin is None:
            raise ValueError('StartedAt carries no stamp this reader can parse')
        # Boot-only time window; do not use a BARE --tail: Docker applies tail
        # before time filtering, which can hide an old boot even when its log
        # exists. 288: the fallback tails and then applies this same window
        # itself (`window_lines`), which is why it is allowed to tail at all.
        until = begin + datetime.timedelta(minutes=BOOT_WINDOW_MIN)
        parsed, route = read_window(command, container, started, begin, until)
        if parsed is None:
            code = UNAVAILABLE_BOOT_NOT_IN_LOG
            raise ValueError('the boot window is empty in every log read available')
        last = identity()
        if ((first['Id'], started) != (last['Id'], last['State']['StartedAt'])
                or not last['State']['Running']):
            code = UNAVAILABLE_IDENTITY_CHANGED
            raise ValueError('engine changed while reading boot identity')
        out.update(parsed, status='verified', container_id=first['Id'],
                   image_id=first['Image'], started_at=started, reason=None,
                   reason_code=None, log_route=route)
    except Exception as exc:
        # Raw Docker output can contain credentials; retain type, not stderr.
        # 288: and `reason_code`, OUR word for which of the five it was --
        # `ValueError: boot identity unavailable` was three of them at once.
        out['reason'] = type(exc).__name__ + ': boot identity unavailable'
        out['reason_code'] = code
    return out


def compare_boot(boot: dict[str, Any], pin: int | None,
                 lock: dict[str, Any]) -> dict[str, Any]:
    result = dict(boot)
    result.update(block_agrees=None, lock_agrees=None, warnings=[])
    if boot['status'] != 'verified':
        result['warnings'].append('engine boot verification unavailable')
        return result
    result['block_agrees'] = pin is not None and pin == boot['block']
    if lock.get('error'):
        # TASK 111 D.5: a lock that could not be READ is not a lock that
        # DISAGREES. `lock_agrees` stays None -- the same contract the three
        # outcomes above keep, and the task-99 G.1 rule ("I could not find it"
        # and "it is not running" are different answers) in boolean form. It
        # used to be False here, which made an unreadable manifest and a wrong
        # one the same verdict.
        result['warnings'].append(
            f"the model lock could not be read ({lock['error']}); the engine "
            f"booted {boot['repo']}@{boot['snapshot']}")
    else:
        result['lock_agrees'] = (lock.get('repo') == boot['repo']
                                 and lock.get('snapshot') == boot['snapshot'])
    if not result['block_agrees']:
        result['warnings'].append(f"prefix block {pin} differs from engine boot {boot['block']}")
    if result['lock_agrees'] is False:
        # TASK 111 D.5: BOTH VALUES. This read "model lock differs from engine
        # boot repo/snapshot" and named neither, so the one warning in this
        # brain that has a real snapshot on both sides could not be acted on
        # without going back to the log it came from.
        result['warnings'].append(
            f"model lock differs from engine boot: the lock has "
            f"{lock.get('repo')}@{lock.get('snapshot')}, the engine booted "
            f"{boot['repo']}@{boot['snapshot']}")
    return result
