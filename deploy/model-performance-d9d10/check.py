#!/usr/bin/env python3
"""Offline author checks; tmpfs copies only; Docker/systemd sentinels fail calls."""
import difflib
import hashlib
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = Path('/dev/shm/model-performance-d9d10')
OUT = ROOT / 'bench/model-performance-d9d10/gx10-2'
OUT.mkdir(parents=True, exist_ok=True)


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


maker = load('make_patch')
helper = load('argv')
original, expected = maker.patched()
replica = WORK / 'replica'
(replica / 'deploy/model-performance-d9d10').mkdir(parents=True, exist_ok=True)
launcher = replica / 'deploy/qwen38-mia-recreate.sh'
launcher.write_text(original)
shutil.copyfile(HERE / 'argv.py', replica / 'deploy/model-performance-d9d10/argv.py')
subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-i', str(HERE / 'launcher.patch')],
               cwd=replica, check=True, capture_output=True)
assert launcher.read_text() == expected
subprocess.run(['bash', '-n', str(launcher)], check=True)
# The actor/policy code is unchanged, not merely similarly named.
begin = '# MiaAI\'s watchdog, UNCHANGED, as a transient --user service'
end = 'if [ "$MTP_TOKENS" = 0 ]; then\n  echo "   D7 MTP 0: the block MAY MOVE'
assert (
    original[original.index(begin) : original.index(end)]
    == expected[expected.index(begin) : expected.index(end)]
)

bin_dir = WORK / 'sentinels'
bin_dir.mkdir(exist_ok=True)
sentinel_log = WORK / 'forbidden-calls.txt'
sentinel_log.write_text('')
for command in ('docker', 'systemctl', 'systemd-run'):
    p = bin_dir / command
    p.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$0" >> ' + shlex.quote(str(sentinel_log)) + "\nexit 97\n"
    )
    p.chmod(0o700)

recipe = Path('/home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/start.sh').read_text()
# Execute the exact pinned recipe's isolated arithmetic, not a copied formula.
generation_code = recipe[
    recipe.index("VLLM_ARGS=()") : recipe.index('\ninfo ""', recipe.index("VLLM_ARGS=()"))
]

stage_root = '/home/ryan/.cache/qwen38-mia-runtime/e74e7af934c1'
historical = ['docker'] + helper.parse(ROOT / 'bench/58/gx10-2/B-launch-command.sh')


def set_value(argv, flag, value):
    argv[argv.index(flag) + 1] = value


def fixture(mtp, seqs, batch):
    stage = stage_root + ('-mtp0' if mtp == 0 else '') + ('-d9d10' if seqs == 8 else '')
    # Start from the unchanged published env, apply D7's literal MTP edit,
    # then exercise the actual stage-env writer on owned tmpfs, with only
    # its persistent-path guard replaced. Never source the env as shell code.
    env_dir = WORK / f'env-generation-{mtp}-{seqs}'
    env_dir.mkdir(exist_ok=True)
    env_file = env_dir / '.env'
    env_text = (ROOT / 'bench/58/gx10-2/B-smoke-boot.env').read_text()
    if mtp == 0:
        assert env_text.count('MTP_NUM_SPECULATIVE_TOKENS=3\n') == 1
        env_text = env_text.replace(
            "MTP_NUM_SPECULATIVE_TOKENS=3\n", "MTP_NUM_SPECULATIVE_TOKENS=0\n"
        )
    env_file.write_text(env_text)
    with patch.dict(os.environ, MTP_TOKENS='0' if mtp == 0 else '',
                    MIA_MAX_NUM_SEQS=str(seqs), MIA_MAX_NUM_BATCHED_TOKENS=str(batch)):
        with patch.object(helper, 'stage_path', return_value=env_dir):
            helper.stage_env(str(env_file))
    parsed = {}
    for line in env_file.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        key, value = line.split('=', 1)
        fields = shlex.split(value, comments=True)
        assert len(fields) <= 1 or key == 'EXTRA_DOCKER_ARGS'
        parsed[key] = fields[0] if fields else ''
    # Derived values supplied as historical fixtures; budgets are not rerun.
    env = dict(PATH=str(bin_dir) + ':' + os.environ['PATH'],
               GPU_MEMORY_UTILIZATION='0.753', SERVED_MODEL_NAME='qwen3.8-flash-next',
               YARN_FACTOR='', KV_CACHE_MEMORY='', CUDAGRAPH_MODE='FULL_DECODE_ONLY',
               EXTRA_VLLM_ARGS='')
    env.update(parsed)
    result = subprocess.run(['bash', '-c', generation_code + '\nprintf "%s" "$VLLM_ARGS_STR"'],
                            env=env, capture_output=True, text=True, check=True)
    engine = shlex.split(result.stdout)
    image_index = historical.index('vllm/vllm-openai:qwen38-flash-next')
    argv = historical[:image_index + 2] + engine + ['--host', '127.0.0.1', '--port', '8899']
    for flag, value in (('--memory', '96g'), ('--memory-swap', '96g')):
        set_value(argv, flag, value)
    for i, token in enumerate(argv):
        if token.startswith('/home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/'):
            argv[i] = token.replace(
                "/home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark", stage, 1
            )
    return argv, stage


checks = []
successful = {}


def run_case(name, mtp=0, seqs=8, batch=8192, overrides=None, mutate=None, success=False):
    argv, stage = fixture(mtp, seqs, batch)
    if mutate:
        mutate(argv)
    source = WORK / (name + '.sh')
    source.write_text('#!/bin/bash\n' + shlex.join(argv) + '\n')
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("MIA_", "D9_", "D4_", "D5_", "D8_"))
        and k not in ("MTP_TOKENS", "STAGE_DIR", "STAGE_ONLY", "DRY_RUN")
    }
    env.update(PATH=str(bin_dir) + ':' + os.environ['PATH'], DRY_RUN='1',
               D9_D10_ARGV_ONLY='1', D9_D10_INPUT=str(source), STAGE_DIR=stage,
               MTP_TOKENS='0' if mtp == 0 else '', MIA_MAX_NUM_SEQS=str(seqs),
               MIA_MAX_NUM_BATCHED_TOKENS=str(batch), PYTHONDONTWRITEBYTECODE='1')
    env.update(overrides or {})
    result = subprocess.run(
        ["bash", str(launcher)], env=env, capture_output=True, text=True, timeout=20
    )
    assert (result.returncode == 0) == success, (
        name,
        result.returncode,
        result.stdout,
        result.stderr,
    )
    assert not sentinel_log.read_text(), 'Docker/systemd called'
    checks.append({'case': name, 'exit': result.returncode,
                   'expected': 'pass' if success else 'refuse', 'stderr': result.stderr.strip()})
    if success:
        (OUT / (name + '.txt')).write_text(result.stdout)
        final = json.loads(result.stdout.split('ARGV_JSON=', 1)[1])
        successful[name] = final
        assert final[final.index('--host') + 1] == '127.0.0.1'
        assert '0.0.0.0' not in final
        assert json.loads(final[final.index("--compilation-config") + 1])[
            "cudagraph_capture_sizes"
        ] == [(1 + mtp) * i for i in range(1, seqs + 1)]


run_case('default', mtp=3, seqs=4, batch=2048, success=True)
run_case('mtp0-baseline', seqs=4, batch=2048, success=True)
run_case('mtp0-d9d10', success=True)
# A verifier around a writer that does nothing must fail this same chain.
with patch.object(helper, 'stage_env', return_value=None):
    run_case('writer-no-op')
for name, overrides in (
    ('unpaired-seqs', {'MIA_MAX_NUM_BATCHED_TOKENS': '2048'}),
    ('unpaired-batch', {'MIA_MAX_NUM_SEQS': '4'}),
    ('unsupported-seqs', {'MIA_MAX_NUM_SEQS': '16'}),
    ('unsupported-mtp', {'MTP_TOKENS': '2'}),
    ('mtp-on-expanded', {'MTP_TOKENS': ''}),
    ('bad-number', {'MIA_MAX_NUM_SEQS': 'eight'}),
    ('drop-loopback', {'D8_LOOPBACK_INTERNAL': '0'}),
    ('drop-priority', {'D5_PRIORITY': '0'}),
    ('drop-logging', {'D4_LOG_REQUESTS': '0'}),
    ('tmpfs-stage', {'STAGE_DIR': '/dev/shm/not-persistent'}),
    ('baseline-stage', {'STAGE_DIR': stage_root + '-mtp0-review'}),
    ('third-party-stage', {'STAGE_DIR': '/home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark'}),
    ('offline-real', {'DRY_RUN': '0'}),
):
    run_case(name, overrides=overrides)
run_case(
    "wrong-captures",
    mutate=lambda a: set_value(
        a,
        "--compilation-config",
        '{"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY","cudagraph_capture_sizes":[1,2,3,4]}',
    ),
)
run_case('bad-host', mutate=lambda a: set_value(a, '--host', '::'))
run_case('publish-all', mutate=lambda a: a.insert(2, '-P'))
run_case('shell-substitution', mutate=lambda a: a.append('$(touch /dev/shm/D9-UNAUTHORIZED)'))
run_case('duplicate-seqs', mutate=lambda a: a.extend(['--max-num-seqs', '8']))
run_case(
    "code-mount-writeable",
    mutate=lambda a: a.__setitem__(
        next(i for i, t in enumerate(a) if "/dist-packages/vllm/" in t),
        next(t for t in a if "/dist-packages/vllm/" in t).removesuffix(":ro"),
    ),
)
run_case(
    "code-mount-escape",
    mutate=lambda a: a.__setitem__(
        next(i for i, t in enumerate(a) if "/dist-packages/vllm/" in t),
        "/tmp/code.py:" + next(t for t in a if "/dist-packages/vllm/" in t).split(":", 1)[1],
    ),
)
assert not Path('/dev/shm/D9-UNAUTHORIZED').exists()

# Drive the actual stage-env function on an owned tmpfs copy, replacing only
# its location guard; the production guard itself is covered above.
stage = WORK / 'env-fixture'
stage.mkdir(exist_ok=True)
env_path = stage / '.env'
env_text = (ROOT / 'bench/58/gx10-2/B-smoke-boot.env').read_text().replace(
    'MTP_NUM_SPECULATIVE_TOKENS=3', 'MTP_NUM_SPECULATIVE_TOKENS=0')
with patch.dict(
    os.environ, MTP_TOKENS="0", MIA_MAX_NUM_SEQS="8", MIA_MAX_NUM_BATCHED_TOKENS="8192"
):
    with patch.object(helper, 'stage_path', return_value=stage):
        env_path.write_text(env_text)
        helper.stage_env(str(env_path))
        assert env_path.read_text() == env_text.replace("MAX_NUM_SEQS=4", "MAX_NUM_SEQS=8").replace(
            "MAX_NUM_BATCHED_TOKENS=2048", "MAX_NUM_BATCHED_TOKENS=8192"
        )
        env_path.write_text(env_text + '\nMAX_NUM_SEQS=4\n')
        try:
            helper.stage_env(str(env_path))
        except ValueError:
            pass
        else:
            raise AssertionError('duplicate stage env accepted')

delta = "".join(
    difflib.unified_diff(
        [t + "\n" for t in successful["mtp0-baseline"]],
        [t + "\n" for t in successful["mtp0-d9d10"]],
        fromfile="MTP0 baseline assembled argv",
        tofile="D9D10 assembled argv",
    )
)
(OUT / 'delta.txt').write_text(delta)
summary = {
    "base_sha256": maker.BASE_SHA,
    "patched_sha256": hashlib.sha256(expected.encode()).hexdigest(),
    "cases": checks,
    "forbidden_calls": sentinel_log.read_text(),
    "other_checks": [
        "patch applies with fuzz=0 to exact hash",
        "bash -n",
        "watchdog/policy body unchanged",
        "published env -> actual stage-env writer -> exact pinned Build vLLM args segment",
        "stage-env exact two-line edit and duplicate refusal",
    ],
}
(OUT / 'checks.json').write_text(json.dumps(summary, indent=2) + '\n')
print(
    f'PASS {len(checks)} subprocess cases; query len(checks.json["cases"]); no Docker/systemd calls'
)
print(delta)
