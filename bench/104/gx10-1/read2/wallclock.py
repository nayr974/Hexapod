import sys; sys.path.insert(0,'.')
from power import fisher_1s, power
import datetime
NOW = datetime.datetime(2026, 9, 25, 3, 22, 30, tzinfo=datetime.timezone.utc)
HAVE = 10                 # no-call turns already in the post-block window
SLOW = 1.80               # no-call turns/h, the 38.87 h window before the block
FAST = 6.80               # no-call turns/h, tonight's burst since 01:54:02Z
A0, B0 = 3, 339
print(f"{'effect (true post rate)':<26}{'n':>6}{'more':>6}{'h @1.80/h':>11}"
      f"{'answerable (slow)':>22}{'answerable (burst)':>22}")
for lab, p1 in (("13.0 % (the D arm's 3/23)", 0.130),
                (" 8.8 % (10x baseline)", 0.088),
                (" 5.0 % (5.7x)", 0.050),
                (" 2.6 % (3x)", 0.026),
                (" 1.8 % (2x)", 0.018)):
    n = None
    for cand in list(range(5, 400)) + list(range(400, 40001, 10)):
        pw, k = power(p1, cand, A0, B0)
        if pw >= 0.80:
            n = cand; break
    if n is None:
        print(f"{lab:<26}{'>40000':>6}{'--':>6}{'--':>11}{'not reachable':>22}{'':>22}")
        continue
    more = max(0, n - HAVE)
    hs, hf = more / SLOW, more / FAST
    ds = NOW + datetime.timedelta(hours=hs)
    df = NOW + datetime.timedelta(hours=hf)
    print(f"{lab:<26}{n:>6}{more:>6}{hs:>11.1f}"
          f"{ds.strftime('%Y-%m-%d %H:%MZ'):>22}{df.strftime('%Y-%m-%d %H:%MZ'):>22}")
