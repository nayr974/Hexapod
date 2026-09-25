"""Task 104 read-2: how many of Ryan's turns before the post-block
confabulation read is answerable.  Fisher exact, one-sided, alpha 0.05,
against the pre-block baseline measured in live.py.
"""
from math import comb, lgamma, exp, log

def fisher_1s(a, b, cc, d):
    """P(table this extreme or more) for a/(a+b) >= c/(c+d), one-sided."""
    n = a + b + cc + d
    r1, c1 = a + b, a + cc
    def lch(n_, k_):
        return lgamma(n_+1) - lgamma(k_+1) - lgamma(n_-k_+1)
    ltot = lch(n, c1)
    p = 0.0
    for k in range(a, min(r1, c1) + 1):
        p += exp(lch(r1, k) + lch(n - r1, c1 - k) - ltot)
    return min(p, 1.0)

def power(p1, n, a0, b0, alpha=0.05):
    """P(reject) when the post window has n trials at true rate p1,
    tested against the fixed baseline a0 successes of a0+b0."""
    # smallest k whose Fisher p clears alpha
    kcrit = None
    for k in range(0, n + 1):
        if fisher_1s(k, n - k, a0, b0) < alpha:
            kcrit = k
            break
    if kcrit is None:
        return 0.0, None
    def lchoose(n_, k_):
        return lgamma(n_+1) - lgamma(k_+1) - lgamma(n_-k_+1)
    pw = 0.0
    for k in range(kcrit, n + 1):
        lp = lchoose(n, k) + k*log(p1) + (n-k)*log(1-p1) if 0 < p1 < 1 else 0.0
        pw += exp(lp)
    return min(pw, 1.0), kcrit

A0, B0 = 3, 339          # baseline CONFAB 3 of 342 no-call turns (W0)
print(f"baseline: {A0}/{A0+B0} = {A0/(A0+B0)*100:.2f} % of no-call turns\n")
print(f"{'true post rate':>16}{'x base':>8}{'n(no-call) for 80% power':>26}{'k needed':>10}")
for p1 in (0.0088*2, 0.0088*3, 0.05, 0.0088*10, 0.13, 0.25):
    found = None
    for n in list(range(5, 400, 1)) + list(range(400, 5001, 10)):
        pw, k = power(p1, n, A0, B0)
        if pw >= 0.80:
            found = (n, k, pw)
            break
    if found:
        print(f"{p1*100:>15.1f}%{p1/0.0088:>8.1f}{found[0]:>26}{found[1]:>10}")
    else:
        print(f"{p1*100:>15.1f}%{p1/0.0088:>8.1f}{'>5000':>26}")

print("\n-- the smallest n at which ANY outcome can clear alpha (the floor) --")
for n in range(1, 60):
    pw, k = power(0.99, n, A0, B0)
    if k is not None:
        print(f"   n = {n} no-call turns, k = {k} confabulations -> "
              f"Fisher one-sided p = {fisher_1s(k, n-k, A0, B0):.4f}")
        break
