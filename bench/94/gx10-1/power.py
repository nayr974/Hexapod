from math import lgamma, exp
def lc(n,k):
    if k<0 or k>n: return float('-inf')
    return lgamma(n+1)-lgamma(k+1)-lgamma(n-k+1)
def fisher_1s(a,b,c,d):
    n=a+b+c+d; r1=a+b; c1=a+c
    ltot=lc(n,r1); s=0.0
    for x in range(a, min(r1,c1)+1):
        s+=exp(lc(c1,x)+lc(n-c1,r1-x)-ltot)
    return min(1.0,s)
def need(pc,pt,alpha=0.05,nmax=3000):
    for n in range(4,nmax+1):
        a=round(pt*n); b=n-a; c=round(pc*n); d=n-c
        if a/(a+b) >= c/(c+d):
            p=fisher_1s(a,b,c,d)
        else:
            p=fisher_1s(c,d,a,b)
        if p<alpha: return n
    return None
if __name__=="__main__":
    print("EXPECTED-TABLE n per arm for one-sided Fisher p<0.05  (nmax 3000)")
    print(f"{'scenario':<58}{'control':>9}{'arm':>8}{'n/arm':>8}")
    rows=[
     ("tool call present: control 0.50 -> arm 0.95",0.50,0.95),
     ("tool call present: control 0.50 -> arm 1.00",0.50,1.00),
     ("tool call present: control 0.75 -> arm 1.00",0.75,1.00),
     ("promise-without-a-call: 0.25 -> 0.00",0.25,0.00),
     ("stubs: 0.11 -> 0.22 (a doubling, wrong direction)",0.11,0.22),
     ("stubs: 0.11 -> 0.00",0.11,0.00),
     ("invalid tags: 0.028 -> 0.0 (1 of 36 -> 0)",0.028,0.0),
     ("in-scope odd phrase: 0.11 -> 0.055 (PRIMARY TWO halving)",0.11,0.055),
     ("in-scope odd phrase: 0.11 -> 0.00",0.11,0.0),
     ("tool narration: 0.0083 -> 0.0 (base rate 6/720)",0.0083,0.0),
     ("tool narration on P11 only: 0.25 -> 0.00",0.25,0.0),
     ("tool narration on P11 only: 0.10 -> 0.00",0.10,0.0),
    ]
    for lab,pc,pt in rows:
        n=need(pc,pt)
        print(f"{lab:<58}{pc:>9.3f}{pt:>8.3f}{(n if n else '>3000'):>8}")
    print()
    print("exact one-sided Fisher for SPECIFIC tables:")
    for lab,(a,b,c,d) in [
      ("tool 24/24 arm vs 12/24 control", (24,0,12,12)),
      ("tool 24/24 arm vs 18/24 control", (24,0,18,6)),
      ("tool 16/16 arm vs 8/16 control",  (16,0,8,8)),
      ("tool 12/12 arm vs 6/12 control",  (12,0,6,6)),
      ("tool 4/4 arm vs 2/4 control (ROUND TWO's actual n)", (4,0,2,2)),
      ("P11 narration 0/24 arm vs 6/24 head-marker", (0,24,6,18)),
      ("P11 narration 0/24 arm vs 3/24 head-marker", (0,24,3,21)),
      ("P11 narration 0/36 arm vs 9/36 head-marker", (0,36,9,27)),
      ("P11 narration 0/36 arm vs 4/36 head-marker", (0,36,4,32)),
      ("narration 0/36 arm vs 0.3/36 control (base rate)", (0,36,0,36)),
    ]:
        p=fisher_1s(*((a,b,c,d) if (a+b)and(c+d)and a/(a+b)>=c/(c+d) else (c,d,a,b)))
        print(f"  {lab:<52} p = {p:.4f}")
