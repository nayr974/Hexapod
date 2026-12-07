"""875: from one strace log, every connect and every write-intent file call outside /work.

Usage: python3 -I tally_writes.py <strace.log> [<allowed-prefix> ...]   (default /work/)
Write intent: open/openat with O_WRONLY, O_RDWR, O_CREAT or O_TRUNC; creat;
rename*; unlink*; mkdir*; symlink*; link*; truncate; chmod*/chown*; utime*.
Each line keyed (mark, call, path, ok|errno), count and first time; marks
are the opens of /work/mark-<name> (bench/860/nvimgcodec_bench.py).
"""
import collections
import re
import sys

log = sys.argv[1]
allow = tuple(sys.argv[2:]) or ("/work/",)
allow_exact = {a.rstrip("/") for a in allow}
mark = "start"
conn, writes, socks = collections.Counter(), collections.Counter(), collections.Counter()
first: dict = {}
wcall = re.compile(r"\b(openat2?|open|creat|renameat2?|rename|unlinkat|unlink|mkdirat|mkdir|"
                   r"symlinkat|symlink|linkat|link|truncate|fchmodat2?|chmod|fchownat|chown|"
                   r"lchown|utimensat|utimes)\((.*)")
for line in open(log, errors="replace"):
    m = re.search(r'"/work/mark-([a-z_0-9]+)"', line)
    if m:
        mark = m.group(1)
        continue
    f = line.split()
    ts = f[1] if len(f) > 1 else ""
    res = "ok" if re.search(r"\) = [0-9]", line) else (
        (re.search(r"= -1 (E[A-Z]+)", line) or [None, "?"])[1])
    if re.search(r"\bconnect\(", line):
        d = re.search(r'sun_path=@?"([^"]+)"|inet_(?:addr|pton)\([^"]*"([^"]+)"', line)
        k = (mark, (d.group(1) or d.group(2)) if d else line.split("connect(", 1)[1][:80], res)
        conn[k] += 1
        first.setdefault(k, ts)
        continue
    s = re.search(r"\bsocket\((AF_[A-Z0-9]+)", line)
    if s:
        socks[(mark, s.group(1), res)] += 1
        continue
    w = wcall.search(line)
    if not w or "resumed>" in line:
        continue
    call, rest = w.group(1), w.group(2)
    paths = re.findall(r'"([^"]*)"', rest)
    if not paths:
        continue
    if call.startswith("open"):
        if not re.search(r"O_WRONLY|O_RDWR|O_CREAT|O_TRUNC", rest):
            continue
        tgt = paths[0]
    elif call.startswith("symlink"):
        tgt = paths[-1]          # target text first, link path last
    else:
        tgt = paths[-1] if call.startswith(("rename", "link")) else paths[0]
    if tgt.startswith(allow) or tgt in allow_exact:
        continue
    k = (mark, call, tgt, res)
    writes[k] += 1
    first.setdefault(k, ts)
print("## connect (mark, destination, result): count first")
for k, v in sorted(conn.items()):
    print(" ", k, v, first[k])
print("## socket (mark, family, result):", dict(socks) or "none")
print("## write-intent calls outside", allow, "(mark, call, path, result): count first")
for k, v in sorted(writes.items()):
    print(" ", k, v, first[k])
print("## succeeded write-intent outside, distinct paths:",
      sorted({k[2] for k in writes if k[3] == "ok"}))
