#!/bin/bash
# C.9: re-run the audits under the shim (no bytecode written, caches cleared), so
# the same-second same-size .pyc reuse cannot occur. Each harness's verdict and
# the tree's cleanliness after it are both recorded.
cd /home/ryan/repos/Hexapod
S=/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad
for f in mutate4 mutate5 mutate_b5 mutate_g2 mutate_g4; do
  echo "############ $f ############"
  mkdir -p "$S/snap-c9-$f"
  find . -name __pycache__ -type d -not -path "./.venv/*" -prune -exec rm -rf {} + 2>/dev/null
  PYTHONDONTWRITEBYTECODE=1 timeout 900 .venv/bin/python "$S/$f.py" "$S/snap-c9-$f" 2>&1 \
      | tail -25
  echo "---- tree dirty after $f: $(git status --porcelain | wc -l)"
done
