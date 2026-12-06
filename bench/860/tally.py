"""860: tally one strace log: connects, sends, sockets, execs, opens outside trees.

Usage: python3 tally.py <strace.log> <tree-prefix> [<tree-prefix> ...]
An "outside" open is a successful open/openat whose path starts with none of
the given prefixes (the library's own tree, the interpreter, the model, the
bench's /out). Failed opens (ENOENT etc.) are counted apart, by path.
For logs with /out/mark-<name> opens (venv arm), every event is labelled with
the last mark before it.
"""
import collections
import re
import sys

log, prefixes = sys.argv[1], tuple(sys.argv[2:])
path_re = re.compile(r'open(?:at)?\((?:AT_FDCWD[^,]*, )?"([^"]+)"')
mark = "start"
conn = collections.Counter()
sends = collections.Counter()
socks = collections.Counter()
execs = collections.Counter()
outside = collections.Counter()
failed = collections.Counter()
first: dict = {}
for line in open(log, errors="replace"):
    m = re.search(r'"/out/mark-([a-z_0-9]+)"', line)
    if m:
        mark = m.group(1)
        continue
    ts = line.split()[1] if len(line.split()) > 1 else ""
    if " connect(" in line or line.split(" ", 2)[-1].startswith("connect("):
        dest = re.search(r'sun_path=@?"([^"]+)"|sin6?_port=htons\((\d+)\)'
                         r'.*?inet_(?:addr|pton)\(?[^"]*"([^"]+)"', line)
        d = ((dest.group(1) or f"{dest.group(3)}:{dest.group(2)}") if dest
             else line.split("connect(", 1)[1][:80])
        res = line.rsplit("=", 1)[-1].strip()[:40]
        k = (mark, d, res)
        conn[k] += 1
        first.setdefault(k, ts)
    elif re.search(r"\b(sendto|sendmsg|sendmmsg)\(", line):
        k = (mark, line.split("(", 1)[1].split(",", 1)[0][:60])
        sends[k] += 1
    elif re.search(r"\bsocket\(", line):
        socks[(mark, line.split("socket(", 1)[1].split(",", 1)[0])] += 1
    elif "execve(" in line and "resumed" not in line:
        a = re.search(r'execve\("([^"]+)", \[([^\]]*)\]', line)
        if a:
            k = (mark, a.group(1), a.group(2)[:120], line.rsplit("=", 1)[-1].strip()[:30])
            execs[k] += 1
            first.setdefault(k, ts)
    else:
        p = path_re.search(line)
        if not p or "<unfinished" in line:
            # an <unfinished ...> open's result is on its "resumed" line; the
            # loader's search-path misses are the only ones seen split here
            continue
        path = p.group(1)
        if path.startswith(prefixes):
            continue
        if re.search(r"= -1 E", line):
            failed[(mark, path)] += 1
        else:
            outside[(mark, path)] += 1
print("## connect (mark, destination, result): count first")
for k, v in sorted(conn.items()):
    print(" ", k, v, first.get(k))
print("## send* (mark, fd):", dict(sends) or "none")
print("## socket (mark, family):", dict(socks) or "none")
print("## execve (mark, path, argv, result): count first")
for k, v in sorted(execs.items()):
    print(" ", k, v, first.get(k))
print("## opened outside the given trees (mark, path): count")
for k, v in sorted(outside.items()):
    print(" ", k, v)
print("## failed opens outside the trees: distinct paths", len(failed))
for k, v in sorted(failed.items(), key=lambda kv: -kv[1])[:25]:
    print(" ", k, v)
