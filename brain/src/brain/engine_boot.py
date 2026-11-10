"""Bounded read of one Docker boot. No /metrics, docker exec, or model reads."""
from __future__ import annotations

import datetime
import json
import os
import pathlib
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

#: The one `docker inspect` this module makes: identity only, never
#: `Config.Env` or argv (which may carry secrets). 365's key reader uses the
#: same format, so the key compared is the key that was kept.
IDENTITY_FORMAT = ('{"Id":{{json .Id}},"Image":{{json .Image}},'
                   '"State":{{json .State}}}')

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


#: 395 stage (ii): THE BLOCK LINE IS THE ENGINE'S, AND A HYBRID-ATTENTION
#: ENGINE AND A SLIDING-WINDOW ONE PRINT DIFFERENT ONES. The mamba hybrid
#: (Qwen3.8-Flash-Next) prints `Setting attention block size to 1600 tokens`;
#: Gemma 4 on stock vLLM 0.33.0 prints NO such line -- its KV groups are 16 and
#: 32 and the cache hits in their least common multiple, which it states as
#: `kv lcm block sizes 32` (`kv_cache_utils.py:866`, both stage (i) boots,
#: `bench/395/gx10-1/a1-none.engine.log:74`; every hit's `cached_tokens` a
#: multiple of 32, results 395 invariant 1). Without the second form the boot
#: of the new engine reads `unavailable` for ever and `block_agrees` -- the one
#: startup check of `BRAIN_PREFIX_BLOCK` against the engine -- never runs.
#: The attention line WINS when both are present: it is the one that has been
#: proved on the hybrid, where the lcm line is not the cache's granularity.
BLOCK_LINE_RES = (re.compile(r'Setting attention block size to (\d+) tokens'),
                  re.compile(r'kv lcm block sizes (\d+)\b'))


def parse_boot(text: str) -> dict[str, Any]:
    blocks: list[str] = []
    for pattern in BLOCK_LINE_RES:
        blocks = pattern.findall(text)
        if blocks:
            break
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


def read_boot(container: str | None, *, run: Any = subprocess.run,
              now: datetime.datetime | None = None) -> dict[str, Any]:
    """365: `now` is the clock seam for `boot_window_closed`, which is the one
    fact that tells a boot still loading from a boot whose lines are gone."""
    out: dict[str, Any] = dict(status='unavailable', block=None, repo=None, snapshot=None,
                               reason_code=None, log_route=None,
                               container_id=None, image_id=None, started_at=None,
                               boot_window_closed=None)
    if not container:
        return {**out, 'reason': 'no engine container configured',
                'reason_code': UNAVAILABLE_NO_CONTAINER}
    def command(args: list[str]) -> str:
        r = run(['docker', *args], capture_output=True, text=True, timeout=TIMEOUT_S,
                check=True)
        return r.stdout + (r.stderr if args[0] == 'logs' else '')
    def identity() -> dict[str, Any]:
        # Read only identity, not Config.Env or argv (which may contain secrets).
        return json.loads(command(['inspect', '--format', IDENTITY_FORMAT,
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
        # 365: THE KEY, kept on every verdict that got this far, verified or
        # not: `Id` and `StartedAt` from this same `docker inspect`, which a
        # real restart cannot keep (docker restarting the same container
        # changes `StartedAt`; a recreate changes `Id`). Neither is a secret.
        out.update(container_id=first['Id'], image_id=first['Image'],
                   started_at=started)
        begin = stamp_of(started)
        if begin is None:
            raise ValueError('StartedAt carries no stamp this reader can parse')
        # Boot-only time window; do not use a BARE --tail: Docker applies tail
        # before time filtering, which can hide an old boot even when its log
        # exists. 288: the fallback tails and then applies this same window
        # itself (`window_lines`), which is why it is allowed to tail at all.
        until = begin + datetime.timedelta(minutes=BOOT_WINDOW_MIN)
        # 365: closed BEFORE the read began means no later read can add the
        # boot's lines: they were all written, and none is readable. Open
        # means the engine may still be loading -- the cold load 288's
        # 30-attempt bound exists for -- so only a closed window may settle.
        at = now or datetime.datetime.now(datetime.UTC)
        out['boot_window_closed'] = at > until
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


#: ===================== TASK 365: THE IDENTITY IS KEPT WHEN FIRST READ
#:
#: The brain proves which engine it talks to from the engine's own boot lines,
#: so the proof expired with the lines while the engine had not changed: on
#: gx10-1, 2026-11-05, container `qwen38-flash` (StartedAt
#: 2026-10-29T12:29:24Z) read `boot_not_in_readable_log` after 7 days up. The
#: container's json-file log has NO rotation (`HostConfig.LogConfig.Config` is
#: `{}`, `bench/194/stage2/live_inspect.json`, same Id); the lines are gone
#: from every READ: docker's `--since` forward reader stops at 288's
#: power-cut entry, and the deepest tail (`TAIL_DEPTHS[-1]`, 200,000 lines,
#: ~5.7 days at ~35,000 lines a day) no longer reaches back to the boot. A
#: deeper tail only moves the expiry, at a read cost that grows with it; the
#: kept record does not expire while the engine does not change.
#:
#: THE KEY is `docker inspect`'s `Id` and `State.StartedAt`, read by
#: `read_boot` exactly as before (never `docker exec`). Docker restarting the
#: same container changes `StartedAt`, a recreate changes `Id`, so a kept
#: record can never vouch for a different boot: a mismatch is `unavailable`.
#: ONLY THE CONTAINER PATH: `read_boot` reads a docker container and nothing
#: else, so an engine served by `tier-a-vllm.service` is not verified at all
#: (`no_container_configured`) and has no key here either.
KEPT_FILENAME = "engine-boot-identity.json"
DEFAULT_KEPT_PATH = "~/.local/state/hexapod/" + KEPT_FILENAME
KEPT_VERSION = 1

SOURCE_LOG = "log"
SOURCE_KEPT = "kept"

#: What the kept record said, in a closed vocabulary, on every verdict that
#: consulted it.
KEPT_WRITTEN = "written"
KEPT_MATCH = "match"
KEPT_MISMATCH = "mismatch"
KEPT_ABSENT = "absent"
KEPT_CORRUPT = "corrupt"

_KEPT_FIELDS: dict[str, type] = {
    "container_id": str, "started_at": str, "image_id": str, "block": int,
    "repo": str, "snapshot": str, "verified_at": str,
}


def read_key(container: str | None, *,
             run: Any = subprocess.run) -> tuple[str, str] | None:
    """The running engine's `(Id, StartedAt)`, or None when it cannot be read.

    One `docker inspect` in `read_boot`'s own format and nothing else: no log
    read. `BootProbes` asks this while a settled `unavailable` stands, which
    is how a later engine restart is picked up without re-reading the log.
    """
    if not container:
        return None
    try:
        r = run(['docker', 'inspect', '--format', IDENTITY_FORMAT, container],
                capture_output=True, text=True, timeout=TIMEOUT_S, check=True)
        got = json.loads(r.stdout)
        if not got['State']['Running']:
            return None
        return str(got['Id']), str(got['State']['StartedAt'])
    except Exception:  # noqa: BLE001 - None is the answer "could not read"
        return None


def _iso(at: datetime.datetime) -> str:
    return at.astimezone(datetime.UTC).isoformat()


class KeptBoot:
    """The engine's boot identity, kept under the brain's state directory.

    Written atomically (a temp file in the same directory, then `os.replace`)
    on every verification FROM THE LOG, so a fresh boot always rewrites it;
    consulted only when the log no longer holds the boot. It holds the key,
    the parsed identity and when it was read: no secret, no docker output.
    """

    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        self.path = pathlib.Path(path or DEFAULT_KEPT_PATH).expanduser()
        #: A record that exists and cannot be used is treated as ABSENT, and
        #: counted here so "absent" and "unreadable" stay different numbers.
        self.corrupt = 0
        self.write_errors = 0

    def load(self) -> tuple[dict[str, Any] | None, str]:
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None, KEPT_ABSENT
        except OSError:
            self.corrupt += 1
            return None, KEPT_CORRUPT
        try:
            rec = json.loads(raw)
            ok = (isinstance(rec, dict) and rec.get("version") == KEPT_VERSION
                  and all(isinstance(rec.get(k), t) and not isinstance(rec.get(k), bool)
                          for k, t in _KEPT_FIELDS.items())
                  and stamp_of(rec["verified_at"]) is not None)
        except ValueError:
            ok = False
        if not ok:
            self.corrupt += 1
            return None, KEPT_CORRUPT
        return rec, KEPT_MATCH

    def write(self, boot: dict[str, Any], at: datetime.datetime) -> bool:
        rec = {"version": KEPT_VERSION,
               **{k: boot.get(k) for k in _KEPT_FIELDS if k != "verified_at"},
               "log_route": boot.get("log_route"), "verified_at": _iso(at)}
        tmp = self.path.with_name(self.path.name + f".tmp.{os.getpid()}")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(rec, sort_keys=True) + "\n", encoding="utf-8")
            os.replace(tmp, self.path)
            return True
        except OSError:
            self.write_errors += 1
            try:
                tmp.unlink()
            except OSError:
                pass
            return False

    def resolve(self, boot: dict[str, Any],
                now: datetime.datetime | None = None) -> dict[str, Any]:
        """`read_boot`'s verdict with its `source` named, in three states.

        verified from `log` (and the record rewritten); verified from `kept`
        (the log no longer holds the boot and the running key equals the kept
        one); or `unavailable` exactly as before -- with `retryable: False`
        when the boot window had closed before the read, because then no
        later read of this engine can succeed and the probe stops at once.
        """
        at = now or datetime.datetime.now(datetime.UTC)
        out = dict(boot, source=None, verified_at=None, kept_record=None,
                   kept_age_s=None)
        if boot.get("status") == "verified":
            wrote = self.write(boot, at)
            out.update(source=SOURCE_LOG, verified_at=_iso(at),
                       kept_record=KEPT_WRITTEN if wrote else None)
            return self._counted(out)
        if boot.get("reason_code") != UNAVAILABLE_BOOT_NOT_IN_LOG \
                or not boot.get("container_id"):
            return self._counted(out)
        rec, what = self.load()
        if rec is not None and (rec["container_id"], rec["started_at"]) != (
                boot["container_id"], boot["started_at"]):
            rec, what = None, KEPT_MISMATCH
        if rec is None:
            out.update(kept_record=what,
                       retryable=not boot.get("boot_window_closed"))
            return self._counted(out)
        first = stamp_of(rec["verified_at"])
        out.update(status="verified", block=rec["block"], repo=rec["repo"],
                   snapshot=rec["snapshot"], image_id=rec["image_id"],
                   reason=None, reason_code=None, log_route=None,
                   source=SOURCE_KEPT, verified_at=rec["verified_at"],
                   kept_record=KEPT_MATCH,
                   kept_age_s=round((at - first).total_seconds(), 3)
                   if first is not None else None)
        return self._counted(out)

    def _counted(self, out: dict[str, Any]) -> dict[str, Any]:
        out["kept_corrupt"] = self.corrupt
        out["kept_write_errors"] = self.write_errors
        return out


# ============ BRIEF 417: THE JINJA2 TRACEBACKS THE ENGINE LOGGED AT BRAIN BOOT
#
# The brain's boot renders used to send a message list with no user turn (the
# prefix count's first body), and this template answers each one 400 "No user
# query found in messages." with a ~25-line jinja2 traceback in the engine's
# log: two per boot at 18:12Z on 2026-11-09, about 26 on 11-08. The fix is in
# `context/tokenizer.py` and `context/align.refuse_without_user_turn`; this is
# the proof, read by the brain itself so the morning read has it on `/health`.
#
# THE SAME LOG, THE SAME DOCKER CALL, THE SAME ROUTE AS 288'S FALLBACK. No new
# mechanism: one `docker logs --timestamps --tail N <container>` (never
# `exec`), filtered here by each line's own stamp with `window_lines`. The
# time-filtered `--since/--until` read is NOT used, because 288 measured it
# returning an empty window past a rotated file's partial entry, and an empty
# window here would read as "0 tracebacks" -- a count that could not fail.
# A tail that does not reach back to the window's start is said, not counted.

#: The brain's "first minute", from its own start.
BOOT_TRACEBACK_WINDOW_S = 60

#: One read, about three hours of this engine's serving log (288's first
#: depth); the read happens a minute after the brain started.
BOOT_TRACEBACK_TAIL = 5_000

#: A traceback's LAST line, `jinja2.exceptions.TemplateError: No user query
#: found in messages.` (`bench/41/gx10-1/partD/engine-log-archive/`): one per
#: traceback. The `raise jinja2.exceptions.TemplateError(message)` frame line
#: above it carries `(`, not `:`, and is not matched.
JINJA2_TRACEBACK_RE = re.compile(r"\bjinja2\.exceptions\.[A-Za-z_]\w*: ")

#: Why a count is None, in our own words (never docker's output).
TRACEBACKS_NO_CONTAINER = UNAVAILABLE_NO_CONTAINER
TRACEBACKS_DOCKER = UNAVAILABLE_DOCKER
TRACEBACKS_NOT_COVERED = "window_not_in_tail"


def count_jinja2_tracebacks(text: str) -> int:
    """Tracebacks in `text`, one per terminal `jinja2.exceptions.*:` line."""
    return sum(1 for line in text.split("\n") if JINJA2_TRACEBACK_RE.search(line))


def read_boot_tracebacks(container: str | None, boot: datetime.datetime, *,
                         run: Any = subprocess.run,
                         window_s: float = BOOT_TRACEBACK_WINDOW_S,
                         tail: int = BOOT_TRACEBACK_TAIL) -> dict[str, Any]:
    """`boot_tracebacks`: jinja2 tracebacks the engine logged in
    [boot, boot + window_s], or None with `reason_code` saying why."""
    until = boot + datetime.timedelta(seconds=window_s)
    out: dict[str, Any] = dict(boot_tracebacks=None, window_from=_iso(boot),
                               window_until=_iso(until), log_route=None,
                               reason_code=None)
    if not container:
        return {**out, 'reason_code': TRACEBACKS_NO_CONTAINER}
    try:
        r = run(['docker', 'logs', '--timestamps', '--tail', str(tail), container],
                capture_output=True, text=True, timeout=TIMEOUT_S, check=True)
        text = (r.stdout or '') + (r.stderr or '')
    except Exception:  # noqa: BLE001 - raw docker output may carry credentials
        return {**out, 'reason_code': TRACEBACKS_DOCKER}
    # stdout and stderr arrive as two streams, so the oldest stamp is a min.
    first = min((at for at in map(stamp_of, text.split("\n")) if at is not None),
                default=None)
    if first is None or first > boot:
        return {**out, 'reason_code': TRACEBACKS_NOT_COVERED}
    return {**out, 'boot_tracebacks': count_jinja2_tracebacks(window_lines(text, boot, until)),
            'log_route': f'tail:{tail}'}
