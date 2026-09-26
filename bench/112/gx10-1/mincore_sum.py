import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mincore import resident
tp = tn = 0
for p in sorted(sys.argv[1:]):
    pages, n, ps, size = resident(p)
    tp += pages; tn += n
    if n: print(f"    RESIDENT {os.path.basename(p)}: {n}/{pages} = {100.0*n/pages:.2f}%")
ps = os.sysconf("SC_PAGE_SIZE")
print(f"    files {len(sys.argv)-1}  pages {tp}  resident {tn}"
      f"  = {100.0*tn/tp:.4f}%  ({tn*ps/1073741824.0:.3f} GiB of {tp*ps/1073741824.0:.2f})")
