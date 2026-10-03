#!/usr/bin/env python3
"""Owner-local, fail-closed D9/D10 capture and STOPPED candidate creation.

No image pulls, extraction, stage writes, engine starts or service operations.
Uses only the local Docker Unix socket. Unknown env changes are refused,
never printed. Full Config.Env is neither serialized nor replayed.
"""
import argparse
import copy
import hashlib
import http.client
import json
import os
import socket
import stat
import sys
import time
from pathlib import Path

MODEL = 'local-inference-lab/Qwen3.8-Flash-Next-NVFP4'
MIA = 'e74e7af934c19799eca5a2c0dc9f97bc6decd784'
REV = '7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd'
MEMWATCH_SHA = '7c090fbc35575a4b49d79f17e91bbac6d058d7d7d46c1a57a0b7eda959a1fde7'
PKG = '/usr/local/lib/python3.12/dist-packages/vllm/'
# THE REVIEWED `--gpu-memory-utilization` BASELINES, DATED, newest first.
# A FROZEN ARGV IS REPLAYED UNDER THE BASELINE IT WAS FROZEN UNDER, never under
# the moving reviewed one. A single baseline constant made that impossible: when
# the reviewed value moved 0.753 -> 0.700 at the 2026-10-02 cutover, every frozen
# argv in the repo -- the 2026-09-22 qualification's 39 tokens among them -- began
# to be refused for 'baseline drift', not because the record was wrong but because
# it was being read against a baseline it predates. Replaying a record under
# today's baseline asks the record to have been captured in the future.
#   So the baseline is a PARAMETER with the current reviewed value as its default.
# `make_plan` records the one it used in the plan it returns, and
# `compare_candidate` reads it back from there, which is why a plan can be
# compared months later without anyone remembering what was reviewed when.
# Operational `capture`/`create-stopped`/`check-stopped` pass nothing and get
# GMU_REVIEWED; only a replay of a dated record names an older entry.
#   ADDING AN ENTRY IS THE REVIEW RECORD: date it, and never edit or delete an
# existing one, because a frozen argv somewhere is still replayed under it.
GMU_BASELINES = {
    # The cutover: stop 20:54:57Z, `/v1/models` 200 at 21:05:11Z, old container
    # kept by rename (qwen38-flash-rollback-ee687353b1c1), never removed.
    # docs/results/130-phase-a-arming.md s5.1 is the delta and its NVRM cause,
    # s5.3 the delta proved token by token read-only before the boot.
    '2026-10-02': '0.700',
    # The D9/D10 qualification, captured 2026-09-22T06:31:58Z: 39 tokens, before
    # `--mm-processor-cache-gb` existed. Its plan and receipts are frozen under
    # bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/.
    '2026-09-22': '0.753',
}
GMU_REVIEWED = GMU_BASELINES['2026-10-02']
ROOT = Path('/home/ryan/.cache/qwen38-mia-runtime')
ENV_ALLOW = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "VLLM_PLE_CPU_OFFLOAD": "1",
    "VLLM_PLE_OFFLOAD_STEP_TIMEOUT": "300",
    "VLLM_PLE_PACKED_TABLE_DIR": (
    "/root/.cache/vllm/ple_cache/"
    "local-inference-lab--Qwen3.8-Flash-Next-NVFP4"
    ),
    "VLLM_MTP_DRAFT_VOCAB": "/root/draft_vocab.txt",
    "HF_HOME": "/root/.cache/huggingface",
    "VLLM_USE_V2_MODEL_RUNNER": "1",
    "VLLM_HOST_IP": "127.0.0.1",
    "GLOO_SOCKET_IFNAME": "lo",
}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def env_map(entries):
    result = {}
    for entry in entries or []:
        key, sep, value = entry.partition('=')
        need(sep and key not in result, 'malformed/duplicate environment key; values withheld')
        result[key] = value
    return result


def behavior(inspect):
    # Container ID/name/state/network endpoint metadata are not create settings.
    # Every Config and HostConfig field is compared, including unknown fields.
    config = copy.deepcopy(inspect['Config'])
    config['Env'] = env_map(config.get('Env'))
    return {'image': inspect['Image'], 'config': config,
            'host': inspect['HostConfig'],
            'mounts': sorted(inspect['Mounts'], key=lambda m: m['Destination'])}


def flag(args, name):
    need(args.count(name) == 1 and not any(v.startswith(name + '=') for v in args),
         'missing/duplicate/alternate engine flag: ' + name)
    index = args.index(name)
    need(index + 1 < len(args), 'missing engine flag value')
    return index + 1


def proposed_args(args, gmu=GMU_REVIEWED):
    # The copy is NOT dead code now that nothing below mutates: `make_plan` assigns
    # this result into a payload that is then handed to Docker, and returning the
    # caller's own list would alias the live source container's `Config.Cmd`.
    args = args.copy()
    need(args[0] == MODEL, 'model mismatch')
    # `gmu` DEFAULTS TO THE CURRENT REVIEWED VALUE and is still a DRIFT TRIPWIRE, not
    # a knob: it must name a reviewed, dated entry, so a caller cannot invent a
    # utilisation by passing one. A tripwire has a direction -- while this value was
    # hard-coded at 0.753 it correctly refused a `capture` of the engine this very tool
    # had produced, and the repair for that is to move the reviewed value in the SAME
    # push as the argv (the tooling half of the argv-sweep rule), never to loosen the
    # check. What a dated TABLE adds is the other direction: a frozen record replayed
    # under its own baseline is not drift. See GMU_BASELINES.
    #   NEITHER s5.1 nor s5.3 of docs/results/130-phase-a-arming.md records this move of
    # the TOOLING baseline, nor the table: both postdate those sections, and the comments
    # here are their record.
    need(gmu in GMU_BASELINES.values(), 'unreviewed --gpu-memory-utilization baseline')
    fixed = {'--max-model-len': '262144', '--kv-cache-dtype': 'fp8',
             '--mamba-ssm-cache-dtype': 'bfloat16', '--max-num-seqs': '4',
             '--max-num-batched-tokens': '2048', '--scheduling-policy': 'priority',
             '--host': '127.0.0.1', '--port': '18300',
             '--served-model-name': 'qwen3.8-flash-next',
             '--gpu-memory-utilization': gmu}
    for name, value in fixed.items():
        need(args[flag(args, name)] == value, 'baseline drift at ' + name)
    need('--enable-log-requests' in args and '--enable-prompt-tokens-details' in args,
         'required logging flags absent')
    need(not any('speculative' in a for a in args), 'baseline must have MTP off')
    # Do not accidentally persist API credentials or unrelated unreviewed flags.
    # `--mm-processor-cache-gb` is the LIVE engine's own reviewed argument: the
    # 2026-09-23 boot added it through the recreate script's D9 transform
    # (deploy/qwen38-mia-recreate.sh) and the results that reviewed that boot
    # carry it. This allowlist exists to refuse UNREVIEWED arguments, so
    # refusing the engine's own is the allowlist failing its purpose rather
    # than serving it: before this line `proposed_args` raised on the live
    # argv at the walk, before any flag VALUE was compared, so no capture of
    # the running container could succeed at all (task 130, entry 37).
    # Its value is closed to '0' below. PRESENCE IS NOT REQUIRED and must not
    # be, which is why the name is here and not in `fixed` above: check_live.py
    # replays a reviewed historical MTP0 baseline of 39 tokens that PREDATES
    # this flag, and requiring presence would refuse it. check_live.py is
    # collected by no gate, so that breakage would have been silent.
    #   That reasoning still holds for PRESENCE. The companion problem -- the same
    # 39-token record being refused on 'baseline drift at --gpu-memory-utilization'
    # once the reviewed value moved past it -- is fixed by GMU_BASELINES above and not
    # by touching the record: check_live.py replays it under '2026-09-22', the baseline
    # it was frozen under, and a 41-token live shape under '2026-10-02'.
    value_flags = set(fixed) | {'--compilation-config', '--tensor-parallel-size',
        '--load-format', '--safetensors-load-strategy', '--reasoning-parser',
        '--tool-call-parser', '--distributed-executor-backend',
        '--mm-processor-cache-gb'}
    switches = {'--enable-log-requests', '--enable-prompt-tokens-details',
                '--enable-chunked-prefill', '--enable-auto-tool-choice'}
    i = 1
    while i < len(args):
        item = args[i]
        if item in value_flags:
            flag(args, item)
            i += 2
        elif item in switches:
            need(args.count(item) == 1, 'duplicate engine switch')
            i += 1
        else:
            raise ValueError('unreviewed engine argument; value withheld')
    ci = flag(args, '--compilation-config')
    comp = json.loads(args[ci])
    need(comp == {'mode': 0, 'cudagraph_mode': 'FULL_DECODE_ONLY',
                  'cudagraph_capture_sizes': [1, 2, 3, 4]}, 'baseline capture config drift')
    # Closed to '0' when present, and only when present: see the note on
    # `value_flags` above for why presence is not required.
    if '--mm-processor-cache-gb' in args:
        need(args[flag(args, '--mm-processor-cache-gb')] == '0',
             'baseline drift at --mm-processor-cache-gb')
    # THIS FUNCTION PROPOSES NOTHING. It returns its argument unchanged, and that is
    # the honest statement of what a `capture` taken today plans to change about the
    # engine: nothing. The single mutation it used to carry here,
    # `args[flag(args, '--gpu-memory-utilization')] = '0.700'`, became a NO-OP the
    # moment `fixed` above moved to 0.700, and a no-op delta left in place is a lie
    # about what the plan changes, so it is gone rather than kept as decoration.
    #   What remains is a pure VALIDATOR, and that is the whole of its contract: the
    # walk above raises ValueError('unreviewed engine argument; value withheld') for
    # any argument not reviewed, `fixed` and the `--compilation-config` and
    # `--mm-processor-cache-gb` checks refuse any drift from the reviewed baseline, and
    # `compare_candidate` below still compares this function's whole-object result
    # against the candidate -- an identity check now instead of a one-token diff, and
    # no weaker for it, because the equality it enforces is unchanged.
    #   A FUTURE DELTA GOES BACK HERE, below the walk, and `fixed` moves in the SAME
    # push. Proposing a delta from a baseline that still carries the superseded value
    # is the exact fault recorded above.
    #
    # `--memory` is not part of any of this and never was. It stays at 96g, asserted in
    # `make_plan` below as a HostConfig invariant: --memory caps the container's
    # host-RAM cgroup, while --gpu-memory-utilization is vLLM's share of the unified
    # device pool, so tightening the cgroup cap while freeing device headroom would be
    # an unrequested second change whose only effect is added OOM risk.
    # deploy/qwen38-mia-recreate.sh carries the served pair as GMU_SERVED (0.700, the
    # enforced gate and not the source of the argv) and MEM_SERVED (96g, kept as
    # PROVENANCE ONLY and explicitly no longer derived from GMU). GREP THOSE SYMBOLS,
    # never a line number: that file's lines moved three times in the two days around
    # this change. At d05ff05a they were :651 and :655.
    return args


def make_plan(source, image, expected_image, host, gmu=GMU_REVIEWED):
    need(source['Name'] == '/qwen38-flash' and source['State']['Running'],
         'capture requires the running named baseline')
    need(source['Image'] == image['Id'] == expected_image, 'image identity mismatch')
    config = source['Config']
    need(config['Entrypoint'] == ['vllm', 'serve'], 'entrypoint drift')
    need(source['Path'] == 'vllm' and source['Args'] == ['serve'] + config['Cmd'],
         'effective command differs from Config')
    live_env = env_map(config['Env'])
    base_env = env_map(image['Config'].get('Env'))
    need(not any(k.endswith(('TOKEN', 'API_KEY', 'SECRET')) for k in live_env),
         'credential environment unsupported; values withheld')
    need(set(base_env) <= set(live_env), 'image environment entries were removed')
    overrides = []
    for key, value in live_env.items():
        if key in ENV_ALLOW:
            need(value == ENV_ALLOW[key], 'allowlisted environment drift: ' + key)
        if key not in base_env or base_env[key] != value:
            need(key in ENV_ALLOW, 'unreviewed environment override; values withheld')
            overrides.append(key + '=' + value)
    for key, value in ENV_ALLOW.items():
        need(live_env.get(key) == value, 'required environment absent: ' + key)
    hc = source['HostConfig']
    need(hc['NetworkMode'] == 'host' and hc['IpcMode'] == 'host', 'network/IPC drift')
    need(not hc.get('Privileged') and not hc.get('AutoRemove'), 'unsafe container lifecycle')
    need(not hc.get('PortBindings') and not hc.get('PublishAllPorts'), 'port publishing drift')
    need(
        not hc.get("ContainerIDFile") and not hc.get("VolumesFrom"), "unreviewed host side effects"
    )
    need(not hc.get('LogConfig', {}).get('Config'), 'custom log options require separate review')
    need(hc['RestartPolicy'] == {'Name': 'unless-stopped', 'MaximumRetryCount': 0},
         'baseline restart policy must be qualified unless-stopped')
    need(hc['Memory'] == hc['MemorySwap'] == 96 * 1024**3, 'memory budget drift')
    mounts = source['Mounts']
    modules = [m for m in mounts if m['Destination'].startswith(PKG)]
    need(len(modules) == 9, 'expected nine module mounts')
    stage = None
    for mount in modules:
        p = Path(mount['Source'])
        need(mount['Type'] == 'bind' and mount['RW'] is False and p.suffix == '.py',
             'modules must be exact read-only file binds')
        need(p.is_relative_to(ROOT) and '..' not in p.parts and 'files' in p.parts,
             'module outside persistent stage')
        current = Path(*p.parts[:p.parts.index('files')])
        need(stage is None or stage == current, 'modules use multiple stages')
        stage = current
    allowed_destinations = {m['Destination'] for m in modules} | {
        '/root/draft_vocab.txt', '/root/.cache/huggingface', '/root/.cache/vllm'}
    need(len(mounts) == 12 and len({m['Destination'] for m in mounts}) == 12
         and all(m['Destination'] in allowed_destinations and m['Type'] == 'bind' for m in mounts),
         'unreviewed mount destinations/types')
    need(next(m for m in mounts if m['Destination'] == '/root/draft_vocab.txt')['RW'] is False,
         'draft vocabulary must be read-only')
    # Keep all host settings and mounts, without reconstructing a subset of CLI flags.
    payload = copy.deepcopy(config)
    payload['Image'] = expected_image
    payload['Env'] = overrides  # Docker inherits unchanged defaults from the pinned image.
    payload['Cmd'] = proposed_args(config['Cmd'], gmu)
    payload['HostConfig'] = copy.deepcopy(hc)
    payload['HostConfig']['RestartPolicy'] = {'Name': 'no', 'MaximumRetryCount': 0}
    # `gmu_baseline` is what makes this plan replayable later: `compare_candidate`
    # reads it back instead of assuming today's reviewed value, so a plan captured
    # before a cutover still compares against the engine it was captured from.
    return {'schema': 1, 'owner_host': host, 'source_id': source['Id'],
            'gmu_baseline': gmu,
            'source_behavior_sha256': digest(behavior(source)),
            'image_id': expected_image, 'image_config_sha256': digest(image['Config']),
            'stage': str(stage), 'memwatch': str(stage / 'files/memwatch.sh'),
            'candidate_name': 'qwen38-flash-d9d10-' + source['Id'][:12],
            'payload': payload, 'expected_block': 1600,
            'note': 'owner-local capture; no deployment/quality/performance claim'}


def compare_candidate(source, candidate, plan):
    # The baseline comes from the PLAN, never from today's reviewed value: this is
    # the half of the fix that `boot_actor.py` gets for free, since it calls this
    # with a plan it loaded from disk and cannot know what was reviewed when.
    # Fail-closed on a plan written before the key existed, rather than defaulting:
    # such a plan was captured at 0.753 and silently comparing it at 0.700 is the
    # exact confusion this key exists to prevent.
    need('gmu_baseline' in plan, 'plan predates the dated baseline table; recapture')
    expected = copy.deepcopy(behavior(source))
    expected['config']['Image'] = plan['image_id']
    expected['config']['Cmd'] = proposed_args(source['Config']['Cmd'], plan['gmu_baseline'])
    expected['host']['RestartPolicy'] = {'Name': 'no', 'MaximumRetryCount': 0}
    actual = copy.deepcopy(behavior(candidate))
    # Moby v28.3.3 daemon/daemon_unix.go:351-354 defaults nil to false.
    # Compare only this documented default; retain raw capture/recheck digests.
    for observed in (expected, actual):
        host = observed['host']
        need('OomKillDisable' in host and
             (host['OomKillDisable'] is None or host['OomKillDisable'] is False),
             'OomKillDisable must be explicit null or false')
        host['OomKillDisable'] = False
    need(actual == expected, 'stopped candidate differs from baseline outside the reviewed delta')
    need(candidate['Path'] == 'vllm' and candidate['Args'] == ['serve'] + expected['config']['Cmd'],
         'candidate effective command differs')
    need(not candidate['State']['Running'], 'candidate must still be stopped')


def file_receipts(plan, source):
    paths = [Path(m['Source']) for m in source['Mounts'] if m['Destination'].startswith(PKG)
             or m['Destination'] == '/root/draft_vocab.txt']
    paths += [Path(plan['memwatch']), Path(plan['stage']) / '.t58-stage']
    hf = Path(
        next(
            m["Source"] for m in source["Mounts"] if m["Destination"] == "/root/.cache/huggingface"
        )
    )
    hub = hf / 'hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4'
    ref = hub / 'refs/main'
    paths += [ref, hub / 'snapshots' / REV / 'config.json',
              hub / 'snapshots' / REV / 'chat_template.jinja',
              hub / 'snapshots' / REV / 'tokenizer_config.json']
    receipts = {}
    for p in paths:
        need(not any(x.is_symlink() for x in (p, *p.parents)), 'symlinked runtime file refused')
        st = p.stat()
        need(stat.S_ISREG(st.st_mode) and 0 < st.st_size <= 1_000_000,
             'runtime file must be small and regular (size checked before read)')
        data = p.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if str(p) == plan['memwatch']:
            need(sha == MEMWATCH_SHA, 'watchdog differs from pinned recipe')
        if p.name == '.t58-stage':
            need(('commit ' + MIA) in data.decode().splitlines(), 'stage commit mismatch')
        if p == ref:
            need(data == REV.encode(), 'checkpoint revision/ref mismatch')
        receipts[str(p)] = [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, sha]
    # The PLE table is stat-only: never read/hash a large model artifact here.
    cache = Path(
        next(m["Source"] for m in source["Mounts"] if m["Destination"] == "/root/.cache/vllm")
    )
    table = (
        cache
        / (
            "ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4"
            "/language_model.model.layers.1.ple.ple_embedding.ngram_embedding.packed_u8"
        )
    )
    st = table.stat()
    need(
        stat.S_ISREG(st.st_mode) and st.st_size == 28_800_138_240,
        "packed PLE table missing/size mismatch",
    )
    receipts[str(table)] = [
        st.st_dev,
        st.st_ino,
        st.st_size,
        st.st_mtime_ns,
        "STAT_ONLY_NOT_REHASHED",
    ]
    return receipts


class UnixHTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect('/var/run/docker.sock')


class Docker:
    def call(self, method, path, body=None):
        conn = UnixHTTP('localhost', timeout=30)
        data = None if body is None else json.dumps(body).encode()
        conn.request(method, path, data, {'Content-Type': 'application/json'})
        response = conn.getresponse()
        data = response.read()
        conn.close()
        need(
            200 <= response.status < 300,
            "local Docker API rejected operation, HTTP " + str(response.status),
        )
        return json.loads(data) if data else None

    def container(self, identity):
        need(identity.replace('-', '').isalnum(), 'invalid container identifier')
        return self.call('GET', '/containers/' + identity + '/json')

    def image(self, identity):
        need(identity.startswith('sha256:') and len(identity) == 71, 'expected image ID required')
        return self.call('GET', '/images/' + identity + '/json')


def capture(docker, expected_image, host):
    source = docker.container('qwen38-flash')
    image = docker.image(expected_image)
    plan = make_plan(source, image, expected_image, host)
    plan['files'] = file_receipts(plan, source)
    plan['captured_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    return plan


def recheck(docker, plan, host, allow_stopped_restart_no=False):
    need(plan['owner_host'] == host, 'plan belongs to another host')
    source = docker.container(plan['source_id'])
    observed = behavior(source)
    # A failed supervised rollback leaves the baseline stopped with policy no.
    # Only that exact, stopped state may be normalized for a rollback retry;
    # every other setting and every file receipt must still match capture.
    if (allow_stopped_restart_no and not source['State']['Running']
            and observed['host']['RestartPolicy'] == {'Name': 'no', 'MaximumRetryCount': 0}):
        observed = copy.deepcopy(observed)
        observed['host']['RestartPolicy'] = {'Name': 'unless-stopped', 'MaximumRetryCount': 0}
    need(
        digest(observed) == plan["source_behavior_sha256"], "baseline config changed since capture"
    )
    need(
        digest(docker.image(plan["image_id"])["Config"]) == plan["image_config_sha256"],
        "image metadata changed",
    )
    need(file_receipts(plan, source) == plan['files'], 'runtime file changed since capture')
    return source


def create_stopped(docker, plan, host):
    source = recheck(docker, plan, host)
    candidate_id = docker.call(
        "POST", "/containers/create?name=" + plan["candidate_name"], plan["payload"]
    )["Id"]
    try:
        candidate = docker.container(candidate_id)
        compare_candidate(source, candidate, plan)
        recheck(docker, plan, host)
    except Exception:
        # Only our newly-created, stopped candidate; never the rollback baseline.
        docker.call('DELETE', '/containers/' + candidate_id)
        raise
    return candidate_id


def write_private(path, data):
    # Never overwrite an existing capture/receipt.
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
        json.dump(data, stream, indent=2)
        stream.write('\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    cap = sub.add_parser('capture')
    cap.add_argument('--expected-image', required=True)
    cap.add_argument('--out', required=True)
    create = sub.add_parser('create-stopped')
    create.add_argument('--plan', required=True)
    create.add_argument('--receipt', required=True)
    check = sub.add_parser('check-stopped')
    check.add_argument('--plan', required=True)
    check.add_argument('--receipt', required=True)
    args = parser.parse_args()
    docker, host = Docker(), socket.gethostname()
    if args.action == 'capture':
        plan = capture(docker, args.expected_image, host)
        write_private(args.out, plan)
        print('Captured allowlisted plan; source ID ' + plan['source_id'] + '; no stage writes.')
    else:
        plan = json.loads(Path(args.plan).read_text())
        if args.action == 'create-stopped':
            need(not Path(args.receipt).exists(), 'receipt exists; refusing another candidate')
            cid = create_stopped(docker, plan, host)
            write_private(args.receipt, {'candidate_id': cid, 'plan_sha256': digest(plan)})
            print('Stopped candidate verified: ' + cid + '; no engine started.')
        else:
            receipt = json.loads(Path(args.receipt).read_text())
            need(receipt['plan_sha256'] == digest(plan), 'plan changed after create')
            source = recheck(docker, plan, host)
            compare_candidate(source, docker.container(receipt['candidate_id']), plan)
            print('Stopped candidate and unchanged mounted files verified.')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Do not render daemon response bodies, Config.Env, or arbitrary input.
        print(
            "D9/D10 refused: "
            + (str(error) if isinstance(error, ValueError) else type(error).__name__),
            file=sys.stderr,
        )
        sys.exit(2)
