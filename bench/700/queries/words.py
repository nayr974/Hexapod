import re
STOP=set("""a an the and or but of to in on at for with from by is are was were be been being it its this that these those he she him his her i me my we you your they them their as so not no yes just now then than there here what which who whom when where why how all any some about into over after before up down out off again still very can could would should will shall do does did done have has had having get got one also too only own same such own while""".split())
def cw(s):
    return {w[:5] for w in re.findall(r"[a-z']+",(s or '').lower()) if len(w)>2 and w not in STOP}
def used(line, reply):
    a=cw(line); b=cw(reply)
    if not a: return False,0
    k=len(a&b); return (k>=2 or (k>=1 and len(a)<=2)), k
