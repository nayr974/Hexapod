#!/usr/bin/env python3
"""Short-output reader for the 303+300 publish: children, .pth set, .pyc vs source, knob.

  publish_read.py pth           # sha256 of EVERY .pth in site-packages + count
  publish_read.py children      # launcher MainPID -> real child, per unit
  publish_read.py pyc <paths..> # per module: pyc mtime, source mtime, verdict
  publish_read.py knob NAME     # read NAME from each unit's REAL CHILD environ
"""
import hashlib, os, subprocess, sys, time

VENV = "/home/ryan/Repos/Hexapod/.venv"
UNITS = ("brain.service", "perception.service")


def site_packages() -> str:
    import glob
    hits = glob.glob(os.path.join(VENV, "lib", "python3*", "site-packages"))
    if len(hits) != 1:
        sys.exit(f"site-packages resolved to {len(hits)}: {hits}")
    return hits[0]


def show(unit, prop):
    return subprocess.run(["systemctl", "--user", "show", unit, "-p", prop],
                          capture_output=True, text=True).stdout.strip().split("=", 1)[1]


def children():
    out = []
    for u in UNITS:
        mp = show(u, "MainPID")
        start = show(u, "ExecMainStartTimestamp")
        name = open(f"/proc/{mp}/comm").read().strip() if mp != "0" and os.path.exists(f"/proc/{mp}") else "ABSENT"
        kids = subprocess.run(["pgrep", "-P", mp], capture_output=True, text=True).stdout.split()
        kinfo = []
        for k in kids:
            try:
                c = open(f"/proc/{k}/comm").read().strip()
                nfd = len(os.listdir(f"/proc/{k}/fd"))
                thr = sum(1 for ln in open(f"/proc/{k}/status") if ln.startswith("Threads:"))
                thrn = [ln.split()[1] for ln in open(f"/proc/{k}/status") if ln.startswith("Threads:")][0]
                st = os.stat(f"/proc/{k}")
                kinfo.append((k, c, nfd, thrn))
            except Exception as e:
                kinfo.append((k, f"gone:{e.__class__.__name__}", -1, "-"))
        lmp_fd = len(os.listdir(f"/proc/{mp}/fd")) if mp != "0" and os.path.exists(f"/proc/{mp}/fd") else -1
        lmp_thr = ([ln.split()[1] for ln in open(f"/proc/{mp}/status") if ln.startswith("Threads:")][0]
                   if mp != "0" and os.path.exists(f"/proc/{mp}/status") else "-")
        out.append((u, mp, name, lmp_fd, lmp_thr, start, kinfo))
    for u, mp, name, fd, thr, start, kinfo in out:
        print(f"{u}: MainPID={mp} comm={name} fds={fd} threads={thr} ExecMainStart={start}")
        for k, c, nfd, t in kinfo:
            print(f"    child pid={k} comm={c} fds={nfd} threads={t}")
    return out


def unit_start_epoch(unit):
    v = show(unit, "ExecMainStartTimestampMonotonic")
    # use absolute instead
    ts = subprocess.run(["systemctl", "--user", "show", unit, "-p", "ExecMainStartTimestamp", "--value"],
                        capture_output=True, text=True).stdout.strip()
    ep = subprocess.run(["date", "-d", ts, "+%s"], capture_output=True, text=True).stdout.strip()
    return int(ep), ts


def pyc(paths):
    starts = {u: unit_start_epoch(u) for u in UNITS}
    for u, (ep, ts) in starts.items():
        print(f"{u} ExecMainStartTimestamp={ts} epoch={ep}")
    for p in paths:
        src = os.path.join("/home/ryan/Repos/Hexapod", p)
        d, f = os.path.split(src)
        base = f[:-3]
        import glob
        pycs = sorted(glob.glob(os.path.join(d, "__pycache__", base + ".*.pyc")))
        if not pycs:
            print(f"{p}: PYC ABSENT (no __pycache__ entry)")
            continue
        smt = os.stat(src).st_mtime
        for pc in pycs:
            pmt = os.stat(pc).st_mtime
            verdicts = []
            for u, (ep, ts) in starts.items():
                verdicts.append(f"{u.split('.')[0]}:{'pyc<child' if pmt < ep else 'pyc>=child'}")
            print(f"{p}: pyc_mtime={time.strftime('%H:%M:%S', time.gmtime(pmt))}Z "
                  f"src_mtime={time.strftime('%H:%M:%S', time.gmtime(smt))}Z "
                  f"pyc_newer_than_src={'YES' if pmt > smt else 'NO'} "
                  f"{' '.join(verdicts)} [{os.path.basename(pc)}]")


def pth():
    sp = site_packages()
    hits = sorted(f for f in os.listdir(sp) if f.endswith(".pth"))
    print(f"site-packages={sp}")
    for f in hits:
        b = open(os.path.join(sp, f), "rb").read()
        print(f"  {f} sha256={hashlib.sha256(b).hexdigest()[:16]} bytes={len(b)}")
    print(f"PTH COUNT={len(hits)}")


def knob(name):
    for u, mp, cname, fd, thr, start, kinfo in children():
        for k, c, nfd, t in kinfo:
            try:
                raw = open(f"/proc/{k}/environ", "rb").read().split(b"\0")
            except Exception as e:
                print(f"  {u} pid={k}: environ UNREADABLE {e.__class__.__name__}")
                continue
            found = [e.decode() for e in raw if e.split(b"=", 1)[0] == name.encode()]
            print(f"  {u} pid={k}: {found[0] if found else name + ' ABSENT from environ'}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "pth":
        pth()
    elif a[0] == "children":
        children()
    elif a[0] == "pyc":
        pyc(a[1:])
    elif a[0] == "knob":
        knob(a[1])
    else:
        sys.exit(f"unknown: {a[0]}")
