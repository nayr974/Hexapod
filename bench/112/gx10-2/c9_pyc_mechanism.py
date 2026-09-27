"""Prove the same-second same-size `.pyc` reuse DETERMINISTICALLY, and prove the
shim removes it -- because the race does not reproduce on demand (the unfixed
C.6 harness caught all 15 mutants on a re-run), so a harness that happens to
pass proves nothing about the mechanism either way."""
import os, pathlib, subprocess, sys, tempfile

d = pathlib.Path(tempfile.mkdtemp()); mod = d / "subject.py"
READ = "import subject, sys; sys.stdout.write(subject.VALUE)"

def run(env_extra=None):
    env = dict(os.environ, PYTHONPATH=str(d))
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    env.update(env_extra or {})
    return subprocess.run([sys.executable, "-c", READ], capture_output=True,
                          text=True, env=env, cwd=str(d)).stdout

def write(text, stamp):
    mod.write_text(text)
    os.utime(mod, (stamp, stamp))

STAMP = 1_700_000_000.0        # a whole second, exactly
A = 'VALUE = "aaa"\n'
B = 'VALUE = "bbb"\n'          # byte-identical LENGTH to A
assert len(A) == len(B)

for label, extra in (("no shim", None), ("PYTHONDONTWRITEBYTECODE=1", {"PYTHONDONTWRITEBYTECODE": "1"})):
    for p in d.rglob("__pycache__"):
        subprocess.run(["rm", "-rf", str(p)])
    write(A, STAMP)
    first = run(extra)
    cached = list(d.rglob("subject.*.pyc"))
    write(B, STAMP)            # same size, same mtime second
    second = run(extra)
    print(f"{label:28} first={first!r} second={second!r} "
          f"pyc={'yes' if cached else 'no'} "
          f"-> {'STALE BYTECODE SERVED' if second == 'aaa' else 'source recompiled'}")
