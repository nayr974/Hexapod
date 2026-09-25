#!/usr/bin/env python3
"""Offline argv transform for the hash-pinned task-58 launcher review.

No Docker, subprocess, shell evaluation, model imports, or service operations.
The paired overrides are intentionally closed to the reviewed configurations.
"""
import json
import os
import shlex
import sys
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def settings():
    raw = tuple(os.environ.get(k, default) for k, default in (
        ('MTP_TOKENS', ''), ('MIA_MAX_NUM_SEQS', '4'),
        ('MIA_MAX_NUM_BATCHED_TOKENS', '2048')))
    require(raw in {('', '4', '2048'), ('0', '4', '2048'), ('0', '8', '8192')},
            'unsupported profile: allowed MTP/seqs/batch = 3/4/2048, 0/4/2048, 0/8/8192')
    return (int(raw[0] or '3'), int(raw[1]), int(raw[2]))


def stage_path():
    raw = os.environ['STAGE_DIR']
    stage = Path(raw)
    root = Path('/home/ryan/.cache/qwen38-mia-runtime')
    require(stage.is_absolute() and '..' not in stage.parts and stage != root,
            'stage must be an absolute child of the persistent runtime root')
    require(stage.is_relative_to(root) and stage.resolve().is_relative_to(root.resolve()),
            'stage must stay under /home/ryan/.cache/qwen38-mia-runtime')
    # Reject symlinks even if they currently resolve within the root.
    require(not any(p.is_symlink() for p in (stage, *stage.parents)),
            'symlinked stage is unsupported')
    require(not (stage / '.env').is_symlink(), 'symlinked stage env unsupported')
    require(not (stage / 'files').is_symlink(), 'symlinked stage files unsupported')
    if settings()[1] == 8:
        require(
            stage.name.endswith("-mtp0-d9d10"),
            "expanded profile needs a separate -mtp0-d9d10 stage",
        )
    return stage


def parse(path):
    text = Path(path).read_text()
    require(len(text) < 100_000, 'written command exceeds review limit')
    tokens = shlex.split(text.replace('\\\n', ''), comments=True)
    require(tokens[:2] == ['docker', 'run'], 'expected exactly one docker run command')
    # This is data, not a shell program. No substitutions, operators or secrets.
    require(not any(any(c in t for c in '$`;|&<>\n\r') for t in tokens),
            'shell syntax/substitution in written command is unsupported')
    require(
        not any(
            ("=" in t and t.split("=", 1)[0].upper().endswith(("TOKEN", "API_KEY", "SECRET")))
            or t.startswith("hf_")
            for t in tokens
        ),
        "possible credential in written command; contents withheld",
    )
    return tokens[1:]


def verify(argv):
    mtp, seqs, batch = settings()
    stage = stage_path()
    require(argv[:2] == ['docker', 'run'], 'expected assembled docker run argv')
    image = 'vllm/vllm-openai:qwen38-flash-next'
    require(argv.count(image) == 1, 'unexpected image identity')
    split = argv.index(image)
    engine = argv[split + 2:]
    require(argv[split + 1] == 'local-inference-lab/Qwen3.8-Flash-Next-NVFP4',
            'unexpected model identity')

    def index(flag):
        require(engine.count(flag) == 1 and not any(t.startswith(flag + '=') for t in engine),
                'missing/duplicate/alternate flag: ' + flag)
        i = engine.index(flag)
        require(i + 1 < len(engine), 'missing value: ' + flag)
        return i

    expected = {'--host': '127.0.0.1', '--port': '18300',
                '--max-model-len': '262144', '--kv-cache-dtype': 'fp8',
                '--mamba-ssm-cache-dtype': 'bfloat16',
                '--max-num-seqs': str(seqs), '--max-num-batched-tokens': str(batch),
                '--gpu-memory-utilization': '0.753'}
    for flag, value in expected.items():
        require(engine[index(flag) + 1] == value, 'base argv drift: ' + flag)
    if mtp == 0:
        require(not any('speculative' in t or '"method":"mtp"' in t for t in engine),
                'MTP-off argv contains speculative configuration')
    else:
        require(json.loads(engine[index('--speculative-config') + 1]) == {
            'method': 'mtp', 'num_speculative_tokens': 3, 'use_local_argmax_reduction': True},
            'unexpected base speculative config')
    comp = json.loads(engine[index('--compilation-config') + 1])
    require(comp == {'mode': 0, 'cudagraph_mode': 'FULL_DECODE_ONLY',
                     'cudagraph_capture_sizes': [(1 + mtp) * s for s in range(1, seqs + 1)]},
            'unexpected compilation config/capture sizes')
    require(not any('0.0.0.0' in t or '[::]' in t for t in argv), 'wildcard bind refused')
    docker = argv[:split]
    require(not any(t == '-P' or t.startswith(('-p', '--publish')) for t in docker),
            'published ports unsupported with host networking')
    for flag, value in (('--network', 'host'), ('--restart', 'no'),
                        ('--memory', '96g'), ('--memory-swap', '96g')):
        require(docker.count(flag) == 1 and docker[docker.index(flag)+1] == value,
                'base Docker flag drift: ' + flag)
    code_mounts = 0
    for i, token in enumerate(docker):
        if token == '-v':
            parts = docker[i + 1].split(':')
            require(len(parts) in (2, 3), 'ambiguous mount')
            src, dst = parts[:2]
            if dst.startswith('/usr/local/lib/python3.12/dist-packages/vllm/'):
                code_mounts += 1
                path = Path(src)
                require(len(parts) == 3 and parts[2] == 'ro' and path.suffix == '.py',
                        'code mounts must be exact read-only Python files')
                require(path.is_relative_to(stage / 'files') and
                        path.resolve().is_relative_to(stage.resolve() / 'files'),
                        'code mount outside persistent stage')
                require(not any(p.is_symlink() for p in (path, *path.parents)),
                        'symlinked code mount unsupported')
    require(code_mounts == 9, 'expected nine staged module mounts')
    require(engine[index('--scheduling-policy') + 1] == 'priority', 'priority required')
    require('--enable-log-requests' in engine and '--enable-prompt-tokens-details' in engine,
            'logging and prompt-token details required')
    for key, value in (('VLLM_HOST_IP', '127.0.0.1'), ('GLOO_SOCKET_IFNAME', 'lo')):
        existing = [i for i, t in enumerate(docker) if t.startswith(key + '=')]
        require(len(existing) == 1 and docker[existing[0]] == key + '=' + value
                and docker[existing[0] - 1] == '-e', 'loopback environment required')
    return argv


def stage_env(path):
    """Modify only the two named lines in the staged copy, after D7's edit."""
    _, seqs, batch = settings()
    p = Path(path)
    require(p == stage_path() / '.env' and not p.is_symlink(), 'not the staged env copy')
    text = p.read_text()
    for key, old, new in (('MAX_NUM_SEQS', '4', str(seqs)),
                          ('MAX_NUM_BATCHED_TOKENS', '2048', str(batch))):
        lines = text.splitlines(keepends=True)
        matches = [i for i, line in enumerate(lines) if line.startswith(key + '=')]
        require(len(matches) == 1 and lines[matches[0]].strip() == key + '=' + old,
                'unexpected stage env line: ' + key)
        lines[matches[0]] = key + '=' + new + '\n'
        text = ''.join(lines)
    p.write_text(text)


def main():
    action = sys.argv[1]
    if action == 'validate':
        settings()
        stage_path()
    elif action == 'parse':
        print(json.dumps(parse(sys.argv[2])))
    elif action == 'cg':
        _, seqs, _ = settings()
        print(
            json.dumps(
                {
                    "mode": 0,
                    "cudagraph_mode": "FULL_DECODE_ONLY",
                    "cudagraph_capture_sizes": list(range(1, seqs + 1)),
                },
                separators=(",", ":"),
            )
        )
    elif action == 'stage-env':
        stage_env(sys.argv[2])
    elif action == 'verify':
        argv = sys.stdin.buffer.read().decode().split('\0')
        require(argv[-1] == '', 'argv must be NUL terminated')
        verify(argv[:-1])
    elif action == 'nul':
        for token in json.load(sys.stdin):
            sys.stdout.buffer.write(token.encode() + b'\0')
    else:
        raise ValueError('unknown action')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, IndexError, OSError) as error:
        print('D9/D10 refused: ' + str(error), file=sys.stderr)
        sys.exit(2)
