#!/usr/bin/env python3
"""Future owner-operated supervised boot/policy actor. NOT run on a real engine here."""
import argparse
import ipaddress
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from live_plan import (
    RESTART_KEPT,
    RESTART_NO,
    Docker,
    behavior,
    compare_candidate,
    compare_successor,
    digest,
    need,
    recheck,
    recheck_successor,
)

WATCH_UNIT = 'hexapod-memwatch-qwen38-flash'


class Host:
    #: 395 stage (ii): the container, the port and the startup memory gate are
    #: the host's, so a successor under its own name and Tier A's live port is
    #: watched and probed exactly as the d9d10 engine is. The defaults are the
    #: d9d10 values, byte for byte, so every existing caller is unchanged.
    def __init__(self, container='qwen38-flash', port=18300, gate_gib=100):
        self.container = container
        self.port = int(port)
        self.gate_gib = gate_gib
        self.watch_unit = 'hexapod-memwatch-' + container

    def command(self, argv, check=True):
        result = subprocess.run(argv, capture_output=True, text=True, timeout=40)
        if check:
            need(result.returncode == 0, 'supervisor command failed (output withheld)')
        return result

    def active(self):
        r = self.command(
            ["systemctl", "--user", "show", self.watch_unit, "-p", "ActiveState", "--value"],
            False,
        )
        return r.returncode == 0 and r.stdout.strip() == 'active'

    def unit_active(self, unit):
        r = self.command(["systemctl", "--user", "show", unit, "-p", "ActiveState", "--value"],
                         False)
        return r.returncode == 0 and r.stdout.strip() == 'active'

    def start_watch(self, plan, log):
        self.command(['systemd-run', '--user', '--unit=' + self.watch_unit, '--collect',
                      '--service-type=exec', '--expand-environment=no',
                      '--setenv=PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
                      '--setenv=MEMWATCH_MIN_FREE_GIB=2', '--setenv=MEMWATCH_FREE_GATE_GIB=10',
                      '--setenv=MEMWATCH_GRACE=30', '--setenv=MEMWATCH_LOG=' + str(log),
                      '--setenv=MEMWATCH_ARCHIVE_DIR=' + str(Path(log).parent / 'archive'),
                      '--property=StandardOutput=append:' + str(log),
                      '--property=StandardError=append:' + str(log),
                      '/bin/bash', plan['memwatch'], self.container, '6', '5'])
        need(self.active(), 'memwatch failed its immediate active-state check')

    def stop_watch(self):
        self.command(['systemctl', '--user', 'stop', self.watch_unit], False)

    def models_ready(self):
        try:
            url = 'http://127.0.0.1:' + str(self.port) + '/v1/models'
            with urllib.request.urlopen(url, timeout=5) as response:
                return response.status == 200
        except OSError:
            return False

    def listeners(self):
        result = self.command(['ss', '-Hltn'])
        return {line.split()[3] for line in result.stdout.splitlines() if len(line.split()) >= 4}

    def memory_gate(self):
        fields = {
            line.split(":")[0]: int(line.split()[1])
            for line in Path("/proc/meminfo").read_text().splitlines()
        }
        print('MemAvailable_kB=' + str(fields['MemAvailable']), flush=True)
        print(Path('/proc/pressure/memory').read_text(), flush=True)
        need(fields['MemAvailable'] >= self.gate_gib * 1024**2,
             'below the ' + str(self.gate_gib) + 'GiB startup gate')

    def sleep(self, seconds):
        time.sleep(seconds)

    def clock(self):
        return time.monotonic()


def loopback(endpoint):
    try:
        host = endpoint.rsplit(':', 1)[0].strip('[]').split('%', 1)[0]
        address = ipaddress.ip_address(host)
        return address.is_loopback or (getattr(address, 'ipv4_mapped', None) is not None
                                      and address.ipv4_mapped.is_loopback)
    except ValueError:
        return False


SUCCESSOR_UNIT = 'hexapod-successor-policy.service'


def require_service(cgroup, invocation_id, rollback, unit=None):
    if unit is None:
        unit = 'hexapod-d9d10-rollback.service' if rollback else 'hexapod-d9d10-policy.service'
    components = {part for line in cgroup.splitlines()
                  for part in line.split(':', 2)[-1].split('/')}
    need(unit in components and invocation_id, 'run only under the documented systemd user SERVICE')


def boot(docker, host, plan, receipt, owner_host, log_dir, ceiling=1200, rollback=False):
    need(receipt['plan_sha256'] == digest(plan), 'plan changed after candidate creation')
    source = recheck(docker, plan, owner_host, allow_stopped_restart_no=rollback)
    candidate = docker.container(receipt['candidate_id'])
    need(not source['State']['Running'], 'baseline must be stopped inside the announced window')
    if rollback:
        need(source['Name'] == '/qwen38-flash' and candidate['Name'] != '/qwen38-flash'
             and not candidate['State']['Running'], 'rollback requires renamed stopped containers')
        cid = plan['source_id']
        role = 'restored baseline'
    else:
        compare_candidate(source, candidate, plan)
        need(source['Name'] != '/qwen38-flash' and candidate['Name'] == '/qwen38-flash',
             'owner must preserve/rename baseline and give verified candidate canonical name')
        cid = receipt['candidate_id']
        role = 'candidate'
    need(not host.active(), 'stop the prior memwatch through its unit before boot')
    host.memory_gate()
    listeners_before = host.listeners()
    need(not any(e.endswith(':18300') for e in listeners_before), 'API port already occupied')
    started = False
    try:
        started = True
        if rollback:
            # Rollback start and watchdog launch share this supervised actor.
            # Suppress crash loops until the original policy can be re-proved.
            docker.call('POST', '/containers/' + cid + '/update', {
                'RestartPolicy': {'Name': 'no', 'MaximumRetryCount': 0}})
        docker.call('POST', '/containers/' + cid + '/start')
        host.start_watch(
            plan, Path(log_dir) / ("rollback-memwatch.log" if rollback else "memwatch.log")
        )
        # A separate systemd SERVICE runs this entire actor; harness death
        # cannot discard the policy update. This is also its scheduled read.
        end = host.clock() + ceiling
        while host.clock() < end:
            current = docker.container(cid)
            need(current['State']['Running'] and current['Name'] == '/qwen38-flash',
                 role + ' stopped or identity/name changed')
            need(host.active(), 'memwatch stopped during qualification')
            if host.models_ready():
                added = host.listeners() - listeners_before
                need(all(loopback(e) for e in added), 'boot added a non-loopback TCP listener')
                # Never change restart policy on a substituted container.
                need(docker.container('qwen38-flash')['Id'] == cid, 'canonical container changed')
                docker.call('POST', '/containers/' + cid + '/update', {
                    'RestartPolicy': {'Name': 'unless-stopped', 'MaximumRetryCount': 0}})
                need(
                    docker.container(cid)["HostConfig"]["RestartPolicy"]
                    == {"Name": "unless-stopped", "MaximumRetryCount": 0},
                    "restart-policy readback failed",
                )
                need(host.active(), 'memwatch lost after policy update')
                print(
                    role
                    + ": SERVE observed /v1/models 200; loopback and "
                    "unless-stopped readback passed; "
                    "block/KV/quality and owner post-SERVE gate still require their own reads.",
                    flush=True,
                )
                return
            print('waiting: ' + role + ' running, memwatch active, restart=no', flush=True)
            host.sleep(5)
        raise ValueError('boot ceiling exceeded')
    except BaseException:
        # Fail closed for either target, including a lost start response.
        # Containers and immutable mount sources are retained.
        if started:
            try:
                host.stop_watch()
            finally:
                try:
                    docker.call('POST', '/containers/' + cid + '/update', {
                        'RestartPolicy': {'Name': 'no', 'MaximumRetryCount': 0}})
                finally:
                    if docker.container(cid)['State']['Running']:
                        docker.call('POST', '/containers/' + cid + '/stop?t=30')
            need(not docker.container(cid)['State']['Running'], 'failed to confirm target stopped')
            print(
                "FAILED: " + role + " stopped with restart=no; containers and mounts retained.",
                flush=True,
            )
        raise


def boot_successor(docker, host, plan, receipt, owner_host, log_dir, ceiling=1200,
                   baseline_watch='hexapod-memwatch-qwen38-flash'):
    """395 stage (ii): start a successor candidate UNDER ITS OWN NAME.

    Nothing is renamed: the baseline (`/qwen38-flash`) must be stopped inside
    the announced window and is left exactly as it is, the way back. The
    sequence is the d9d10 one -- start with restart `no`, memwatch in
    boot_actor's own form under the CANDIDATE's name, bounded readiness on the
    port the plan read from the baseline's argv, loopback listeners, then
    `unless-stopped` written and read back -- and a failure stops the
    candidate with restart `no` and leaves both containers in place.
    """
    need(plan.get('schema') == 2, 'not a successor plan')
    need(receipt['plan_sha256'] == digest(plan), 'plan changed after candidate creation')
    need(host.container == plan['candidate_name'] and host.port == plan['port'],
         'host adapter is not bound to the plan\'s candidate and port')
    source, image = recheck_successor(docker, plan, owner_host)
    need(not source['State']['Running'], 'baseline must be stopped inside the announced window')
    cid = receipt['candidate_id']
    candidate = docker.container(cid)
    compare_successor(candidate, plan, image)
    need(digest(behavior(candidate)) == receipt['candidate_behavior_sha256'],
         'candidate changed since create')
    need(not host.unit_active(baseline_watch), 'stop the baseline memwatch through its unit first')
    need(not host.active(), 'the candidate memwatch is already running')
    host.memory_gate()
    listeners_before = host.listeners()
    port = ':' + str(plan['port'])
    need(not any(e.endswith(port) for e in listeners_before), 'API port already occupied')
    started = False
    try:
        started = True
        docker.call('POST', '/containers/' + cid + '/start')
        host.start_watch(plan, Path(log_dir) / 'memwatch.log')
        end = host.clock() + ceiling
        while host.clock() < end:
            current = docker.container(cid)
            need(current['State']['Running'] and current['Name'] == '/' + plan['candidate_name'],
                 'successor stopped or identity/name changed')
            need(not docker.container(plan['source_id'])['State']['Running'],
                 'baseline started during the successor boot')
            need(host.active(), 'memwatch stopped during the successor boot')
            if host.models_ready():
                added = host.listeners() - listeners_before
                need(all(loopback(e) for e in added), 'boot added a non-loopback TCP listener')
                docker.call('POST', '/containers/' + cid + '/update',
                            {'RestartPolicy': dict(RESTART_KEPT)})
                after = docker.container(cid)
                compare_successor(after, plan, image, restart=RESTART_KEPT, running=True)
                need(host.active(), 'memwatch lost after policy update')
                print('successor ' + plan['candidate_name'] + ': SERVE observed /v1/models 200'
                      ' on ' + port + '; loopback and unless-stopped readback passed; '
                      'the start lines, the block and the KV pool still require their own '
                      'read before the brain is touched.', flush=True)
                return
            print('waiting: successor running, memwatch active, restart=no', flush=True)
            host.sleep(5)
        raise ValueError('boot ceiling exceeded')
    except BaseException:
        if started:
            try:
                host.stop_watch()
            finally:
                try:
                    docker.call('POST', '/containers/' + cid + '/update',
                                {'RestartPolicy': dict(RESTART_NO)})
                finally:
                    if docker.container(cid)['State']['Running']:
                        docker.call('POST', '/containers/' + cid + '/stop?t=30')
            need(not docker.container(cid)['State']['Running'], 'failed to confirm target stopped')
            print('FAILED: successor stopped with restart=no; both containers and mounts '
                  'retained; the baseline was not touched.', flush=True)
        raise


def main():
    def terminate(_signum, _frame):
        raise RuntimeError('supervised actor terminated')
    signal.signal(signal.SIGTERM, terminate)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True)
    parser.add_argument('--receipt', required=True)
    parser.add_argument('--log-dir', required=True)
    parser.add_argument(
        "--rollback",
        action="store_true",
        help="restore the retained baseline under its own service",
    )
    parser.add_argument(
        "--successor",
        action="store_true",
        help="start a schema-2 successor candidate under its own name (395 stage ii)",
    )
    args = parser.parse_args()
    # It must be a detached service, not an interactive shell/scope.
    cgroup = Path('/proc/self/cgroup').read_text()
    plan = json.loads(Path(args.plan).read_text())
    receipt = json.loads(Path(args.receipt).read_text())
    log_dir = Path(args.log_dir)
    need(log_dir.is_absolute() and log_dir.is_dir(), 'existing absolute log directory required')
    if args.successor:
        need(not args.rollback, '--successor has no rollback form; the way back is docker start')
        require_service(cgroup, os.environ.get('INVOCATION_ID'), False, unit=SUCCESSOR_UNIT)
        #: The gate is the candidate's own cap plus 4 GiB, the d9d10 rule
        #: (96 GiB cap + 4) applied to the successor's 48 GiB.
        gate = plan['payload']['HostConfig']['Memory'] // 1024**3 + 4
        host = Host(plan['candidate_name'], plan['port'], gate)
        boot_successor(Docker(), host, plan, receipt, socket.gethostname(), log_dir)
        return
    require_service(cgroup, os.environ.get('INVOCATION_ID'), args.rollback)
    boot(Docker(), Host(), plan, receipt, socket.gethostname(), log_dir, rollback=args.rollback)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(
            "D9/D10 boot refused: "
            + (str(error) if isinstance(error, ValueError) else type(error).__name__),
            file=sys.stderr,
        )
        sys.exit(2)
