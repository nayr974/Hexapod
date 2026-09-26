"""Bounded read of one Docker boot. No /metrics, docker exec, or model reads."""
from __future__ import annotations

import datetime
import json
import re
import subprocess
from typing import Any

TIMEOUT_S = 2.0  # each of three subprocesses; caller runs off the event loop


def parse_boot(text: str) -> dict[str, Any]:
    blocks = re.findall(r'Setting attention block size to (\d+) tokens', text)
    models = re.findall(r"model=['\"]([^'\"]*/models--([^/'\"]+)/snapshots/([^/'\"]+))", text)
    if not blocks or not models or 'Application startup complete' not in text:
        raise ValueError('boot log lacks SERVE, attention block, or resolved snapshot')
    _, repo, snapshot = models[-1]
    return dict(block=int(blocks[-1]), repo=repo.replace('--', '/'), snapshot=snapshot)


def read_boot(container: str | None, *, run: Any = subprocess.run) -> dict[str, Any]:
    out: dict[str, Any] = dict(status='unavailable', block=None, repo=None, snapshot=None)
    if not container:
        return {**out, 'reason': 'no engine container configured'}
    def command(args: list[str]) -> str:
        r = run(['docker', *args], capture_output=True, text=True, timeout=TIMEOUT_S,
                check=True)
        return r.stdout + (r.stderr if args[0] == 'logs' else '')
    def identity() -> dict[str, Any]:
        # Read only identity, not Config.Env or argv (which may contain secrets).
        return json.loads(command(['inspect', '--format',
            '{"Id":{{json .Id}},"Image":{{json .Image}},"State":{{json .State}}}',
            container]))
    try:
        first = identity()
        state = first['State']
        if not state['Running']:
            raise ValueError('engine is not running')
        started = state['StartedAt']
        # Boot-only time window; do not use --tail: Docker applies tail before
        # time filtering, which can hide an old boot even when its log exists.
        until = datetime.datetime.fromisoformat(started.replace('Z', '+00:00'))
        until += datetime.timedelta(minutes=30)
        text = command(['logs', '--timestamps', '--since', started, '--until',
                        until.isoformat(), container])
        parsed = parse_boot(text)
        last = identity()
        if ((first['Id'], started) != (last['Id'], last['State']['StartedAt'])
                or not last['State']['Running']):
            raise ValueError('engine changed while reading boot identity')
        out.update(parsed, status='verified', container_id=first['Id'],
                   image_id=first['Image'], started_at=started, reason=None)
    except Exception as exc:
        # Raw Docker output can contain credentials; retain type, not stderr.
        out['reason'] = type(exc).__name__ + ': boot identity unavailable'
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
