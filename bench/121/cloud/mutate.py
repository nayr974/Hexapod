"""Task 121's mutation audit: task 119 Parts C, D and E.

Each mutant edits one file once, drops its bytecode, pushes its mtime forward
(CLAUDE.md: a same-length mutant in the same second otherwise runs the previous
compile), runs the affected suites, counts anchored FAILED/ERROR lines, and
restores the file; every file's sha256 is asserted identical at the end. The
unmutated run goes first and must be green.

    uv run --no-sync python bench/121/cloud/mutate.py
"""
import hashlib
import os
import pathlib
import re
import subprocess
import sys
import time

SUITES = ["tests/deploy/test_tts_voices_route.py", "tests/contract/test_console_api.py",
          "tests/contract/test_console_spa.py"]
VS = "deploy/tts-qwen3-vc/voice_store.py"
RS = "deploy/tts-qwen3-vc/run_server.py"
VO = "brain/src/brain/console/voice.py"
HE = "brain/src/brain/console/health.py"
UI = "console/index.html"

MUTANTS = [
    (VS, "the robot's own voice may be replaced",
     "    if ident in PROTECTED:\n", "    if False:\n"),
    (VS, "an existing voice is replaced without asking",
     "    if ident in existing and not replace:", "    if False:"),
    (VS, "the slug is not checked", "    if not ID_RE.match(ident):", "    if False:"),
    (VS, "a clip that is not WAVE is kept", "    if not is_wav(audio):", "    if False:"),
    (VS, "the clip is not removed when voices.json fails",
     "            if created:\n                wav.unlink(missing_ok=True)",
     "            if False:\n                wav.unlink(missing_ok=True)"),
    (VS, "a replace overwrites the running server's clip",
     "        stem = f\"{ident}-{hashlib.sha256(audio).hexdigest()[:8]}\"",
     "        stem = ident"),
    (VS, "the write does not take voice-seed's lock", "    with lock:\n        voices = read_voices(root)",
     "    if True:\n        voices = read_voices(root)"),
    (RS, "a keyless server accepts writes", "    if not _API_KEY:\n        return JSONResponse({'error': 'this server has no",
     "    if False:\n        return JSONResponse({'error': 'this server has no"),
    (RS, "any truthy replace replaces", "replace=data.get('replace') is True", "replace=bool(data.get('replace'))"),
    (VO, "the brain forwards without its key",
     '    headers = {"Authorization": f"Bearer {key}"} if key else {}', "    headers = {}"),
    (VO, "a far-side refusal reads as success", "    if status != 200:", "    if status >= 500:"),
    (VO, "a far side that is down raises a bare error",
     "    except Exception as exc:  # the far side did not answer: say where",
     "    except ZeroDivisionError as exc:  # the far side did not answer: say where"),
    (HE, "health omits the forwarder block", '            "voice_clone": self._voice_clone(),\n', ""),
    (UI, "the clone form is drawn on a brain without a forwarder",
     "  if (!vc || !vc.forwards_to) {", "  if (false) {"),
]


def run() -> int:
    argv = [sys.executable, "-m", "pytest", "-p", "no:randomly", "-rA", *SUITES]
    out = subprocess.run(argv, capture_output=True, text=True).stdout
    # A TEST verdict, `FAILED path::name` or `ERROR path::name`; never a bare
    # `^ERROR `, which also matches a captured log line (`ERROR    brain.app:`).
    return len(re.findall(r"^(FAILED|ERROR) \S+::", out, re.M))


def drop_pyc(path: pathlib.Path) -> None:
    cache = path.parent / "__pycache__"
    if cache.is_dir():
        for pyc in cache.glob(path.stem + ".*.pyc"):
            pyc.unlink()


def write(path: pathlib.Path, data: bytes) -> None:
    path.write_bytes(data)
    drop_pyc(path)
    t = time.time() + 2
    os.utime(path, (t, t))


files = {p: pathlib.Path(p).read_bytes() for p in {m[0] for m in MUTANTS}}
shas = {p: hashlib.sha256(b).hexdigest() for p, b in files.items()}
base = run()
print(f"unmutated: {base} failed")
assert base == 0, "the baseline is red; the audit proves nothing"
caught = 0
for path, name, a, b in MUTANTS:
    src = files[path].decode()
    assert src.count(a) == 1, (name, src.count(a))
    write(pathlib.Path(path), src.replace(a, b, 1).encode())
    n = run()
    caught += n > 0
    print(f"{'CAUGHT' if n else 'SURVIVED'} ({n} failed): {name}")
    write(pathlib.Path(path), files[path])
for p, b in files.items():
    assert hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest() == shas[p], p
print(f"{caught} of {len(MUTANTS)} caught; all {len(files)} files sha256-restored")
