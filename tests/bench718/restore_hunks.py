"""Planning's 718 ruling (2): an arm that is THIS tree's AGENTS.md and TOOLS.md
with chosen hunks of the cut put back (the old lines restored), for bisecting
which removed line held the robot from calling `rest` on an arrival.

A harness, not a test. The hunks are `difflib`'s line opcodes between
`--old-ref`'s file and this tree's, numbered in file order; `--list` prints
them (number, file, the first old line). `--restore 3,5,T1` writes DIR/AGENTS.md
and DIR/TOOLS.md with those hunks taken from the old file and every other
change kept (`A<n>` AGENTS hunk n, `T<n>` TOOLS hunk n).

Usage: restore_hunks.py --list | restore_hunks.py --restore A1,A2 --out DIR [--old-ref REF]
"""
import argparse
import difflib
import pathlib
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[2]


def hunks(name: str, ref: str):
    old = subprocess.run(["git", "-C", str(REPO), "show", f"{ref}:prompts/{name}"],
                         capture_output=True, text=True, check=True).stdout.splitlines(True)
    new = (REPO / "prompts" / name).read_text("utf-8").splitlines(True)
    ops = [op for op in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
           if op[0] != "equal"]
    return old, new, ops


def build(name: str, ref: str, restore: set[int]) -> str:
    old, new, ops = hunks(name, ref)
    out, at = [], 0
    for n, (_tag, i1, i2, j1, j2) in enumerate(ops, 1):
        out += new[at:j1]
        out += old[i1:i2] if n in restore else new[j1:j2]
        at = j2
    out += new[at:]
    return "".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--restore", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--old-ref", default="12c852fea")
    a = ap.parse_args()
    files = {"A": "AGENTS.md", "T": "TOOLS.md"}
    if a.list:
        for key, name in files.items():
            old, _new, ops = hunks(name, a.old_ref)
            for n, (_t, i1, i2, _j1, _j2) in enumerate(ops, 1):
                first = next((x.strip() for x in old[i1:i2] if x.strip()), "(insertion)")
                print(f"{key}{n} {name}:{i1 + 1} {first[:110]}")
        return
    picks = [p for p in a.restore.split(",") if p]
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for key, name in files.items():
        want = {int(p[1:]) for p in picks if p[0] == key}
        (out / name).write_text(build(name, a.old_ref, want), "utf-8")
    print("restored", picks or "nothing", "->", out)


if __name__ == "__main__":
    main()
