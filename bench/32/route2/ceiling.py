"""The `max_tokens` sweep: where schema-constrained output starts truncating."""
import sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from measure_extract import run, CASES

for mt in (512, 64, 24, 16, 12):
    bad, toks = 0, []
    for text, _wn, _wr in CASES:
        for _ in range(3):
            obj, _raw, fin, ct, _ms = run(text, mt)
            toks.append(ct)
            if obj is None or fin != "stop":
                bad += 1
    print(f"max_tokens {mt:3d}: unusable {bad}/{len(CASES)*3}, "
          f"completion tokens max {max(toks)}")
