"""Brief 839: the store rows and the frames the arms send, from gx10-1 into
mode-700 dirs in the scratch (never into git, never viewed; removed after by
exact path with `fetch839.py clean`).

  BENCH839_SCRATCH=<dir> python -I bench/839/fetch839.py rows
  BENCH839_SCRATCH=<dir> python -I bench/839/fetch839.py frames
  BENCH839_SCRATCH=<dir> python -I bench/839/fetch839.py clean

`rows`: runs dump_rows_gx10_1.py on gx10-1 (`ssh ryan@192.168.88.1 python3 -I -`,
store `mode=ro`) into data/store_rows.json (mode 600) and prints the counts and
the label tallies (to compare with 787's).
`frames`: the 120 items' MIDDLE frames from ~/bench-archive/perception/yardstick/
<day>/ and, for G1, S2's frames.jsonl plus the six frames per hold that
`arms787.gestures` sends (computed by `arms787.holds()` on the copied
frames.jsonl), each streamed by `tar` over ssh (stdout only; nothing is written
on gx10-1). Prints counts and bytes, never a frame.
`clean`: lists exactly the files this script wrote, asserts the count equals
the manifest, removes them and their dirs.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
from collections import Counter

D = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(D))
import common839 as C  # noqa: E402

SCR = C.SCR
DATA = SCR / "data"
FR = SCR / "frames"
S2 = "g-20261205T222055Z"
GF = SCR / "gframes" / S2
MANIFEST = SCR / "fetched.json"
YARD = "bench-archive/perception/yardstick"
GEST = f"bench-archive/perception/gestures/2026-12-05/{S2}"
SSH = ["ssh", "ryan@192.168.88.1"]


def mk(p: pathlib.Path) -> None:
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(p, 0o700)


def rows() -> int:
    mk(SCR); mk(DATA)
    out = DATA / "store_rows.json"
    with open(D / "dump_rows_gx10_1.py", "rb") as src:
        r = subprocess.run(SSH + ["python3", "-I", "-"], stdin=src, capture_output=True, check=True)
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(r.stdout)
    d = json.loads(r.stdout)
    ids = d["sample"]["clip_ids"]
    lab = d["labels"]
    print("sample items", len(ids), "frozen_at", d["sample"].get("frozen_at"), "version",
          d["sample"].get("version"), "labelled", sum(c in lab for c in ids))
    for q in ("people", "doing", "interruptible"):
        print(q, dict(Counter(str(lab[c].get(q)) for c in ids if c in lab)))
    print("newest label row", max((lab[c]["row"] for c in ids if c in lab), default=None),
          "ts", max((lab[c]["ts"] for c in ids if c in lab), default=None))
    print("gesture rows", len(d["gestures"]), "ids", d["gestures"][0]["id"] if d["gestures"] else None,
          "-", d["gestures"][-1]["id"] if d["gestures"] else None)
    return 0


def tar_into(remote_dir: str, names: list[str], dest: pathlib.Path) -> None:
    mk(dest)
    cmd = SSH + ["cd ~/" + remote_dir + " && tar -cf - -- " + " ".join(names)]
    p1 = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    subprocess.run(["tar", "-xf", "-", "--no-same-owner", "-C", str(dest)], stdin=p1.stdout, check=True)
    p1.stdout.close()
    if p1.wait():
        raise SystemExit(f"remote tar failed for {remote_dir}")


def frames() -> int:
    import re
    d = json.loads((DATA / "store_rows.json").read_text())
    s = d["sample"]
    want: dict[str, list[str]] = {}
    for cid in s["clip_ids"]:
        held = s["clips"][cid]
        files = held["files"]
        name = pathlib.PurePath(files[len(files) // 2]).name
        assert re.fullmatch(r"[A-Za-z0-9_.-]{1,96}\.jpg", name) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", held["day"])
        want.setdefault(held["day"], []).append(name)
    written = []
    for day, names in sorted(want.items()):
        tar_into(f"{YARD}/{day}", sorted(set(names)), FR / day)
        written += [str(FR / day / n) for n in sorted(set(names))]
    tar_into(GEST, ["frames.jsonl"], GF)
    written.append(str(GF / "frames.jsonl"))
    os.environ["BENCH787_SCRATCH"] = str(SCR)
    sys.path.insert(0, str(C.REPO / "bench/787"))
    import arms787 as A
    need = set()
    for h in A.holds():
        idx = [round(i * (len(h["paths"]) - 1) / 5) for i in range(6)]
        need |= {pathlib.PurePath(h["paths"][i]).name for i in idx}
    for n in need:
        assert re.fullmatch(r"[A-Za-z0-9_.-]{1,96}\.jpg", n), n
    tar_into(GEST, sorted(need), GF)
    written += [str(GF / n) for n in sorted(need)]
    for p in written:
        os.chmod(p, 0o600)
    MANIFEST.write_text(json.dumps(sorted(written)))
    size = sum(os.path.getsize(p) for p in written)
    print("frames copied:", sum(len(set(v)) for v in want.values()), "yardstick middle frames,",
          len(need), "gesture frames, + frames.jsonl;", size, "bytes; dirs mode 700, files 600")
    return 0


def clean() -> int:
    listed = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else []
    extra = [str(DATA / "store_rows.json")]
    present = [p for p in listed + extra if os.path.exists(p)]
    print("will remove", len(present), "files (manifest", len(listed), "+ store_rows.json)")
    assert len(present) == len([p for p in listed + extra if os.path.lexists(p)])
    for p in present:
        os.remove(p)
    for dd in sorted({str(pathlib.Path(p).parent) for p in listed + extra}, key=len, reverse=True):
        try:
            os.rmdir(dd)
        except OSError as e:
            print("left", dd, e)
    for dd in (GF.parent, FR, SCR / "mux"):
        try:
            os.rmdir(dd)
        except OSError:
            pass
    MANIFEST.unlink(missing_ok=True)
    print("removed", len(present))
    return 0


if __name__ == "__main__":
    sys.exit({"rows": rows, "frames": frames, "clean": clean}[sys.argv[1]]())
