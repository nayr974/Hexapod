"""BRIEF 925: what each sandboxed run sent and wrote, from its strace file.

  python3 -I bench/925/strace_summary925.py <strace_*.txt> ...

Per file: every network call (socket/connect/bind/sendto/sendmsg/...), every
successful open for writing or create, mkdir/unlink/rename that succeeded,
every execve, and the distinct paths read outside the image's own trees.
"""
import collections
import re
import sys

NET = re.compile(r"\b(socket|socketpair|connect|bind|listen|accept4?|sendto|sendmsg|sendmmsg|"
                 r"recvfrom|recvmsg|getsockopt|setsockopt|getpeername|getsockname)\(")
OPEN = re.compile(r'\b(openat|open|creat)\((?:AT_FDCWD, )?"([^"]*)", ([A-Z_|]+)')
MOD = re.compile(r'\b(mkdirat|mkdir|unlinkat|unlink|renameat2?|rename|rmdir)\((?:AT_FDCWD, )?"([^"]*)"')
EXEC = re.compile(r'\bexecve\("([^"]*)"')
IMAGE = ("/usr/", "/lib/", "/etc/", "/proc/", "/sys/", "/dev/", "/opt/")

for path in sys.argv[1:]:
    net, writes, mods, execs = [], collections.Counter(), collections.Counter(), []
    reads = collections.Counter()
    n = 0
    for line in open(path, errors="replace"):
        n += 1
        ok = not re.search(r"= -1 E[A-Z]+", line)
        if NET.search(line):
            net.append(line.strip()[:200])
        m = OPEN.search(line)
        if m:
            p, flags = m.group(2), m.group(3)
            if any(f in flags for f in ("O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC")):
                if ok:
                    writes[p] += 1
            elif ok and not p.startswith(IMAGE):
                reads[re.sub(r"/[^/]+\.(jpg|py|pyc|so)$", r"/*.\1", p)] += 1
        m = MOD.search(line)
        if m and ok:
            mods[m.group(1) + " " + m.group(2)] += 1
        m = EXEC.search(line)
        if m:
            execs.append(m.group(1))
    print(f"== {path.rsplit('/', 1)[-1]}: {n} lines")
    print(f"  network calls: {len(net)}" + ("" if net else " (no connect, no socket)"))
    for x in net[:20]:
        print("   ", x)
    print(f"  execve: {execs}")
    print(f"  opened for write/create (succeeded): {dict(writes)}")
    print(f"  mkdir/unlink/rename (succeeded): {dict(mods)}")
    print(f"  read outside /usr /lib /etc /proc /sys /dev /opt: {dict(sorted(reads.items()))}")
