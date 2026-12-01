import json,collections,random
from brain.context import sighting as S
r=json.load(open("bench/720/sev3d.json"))
e=[x for x in r if x["emitted"]]
k=collections.Counter(S.kind_of_sighting(x["text"]) for x in e); print("kinds",k)
sb=[x for x in e if S.stood_behind(x)]; print("stood_behind",len(sb))
ride=[x for x in sb if not S.passing(x["text"])]; print("ride",len(ride))
print("withheld",len(e)-len(ride),"of",len(e))
print("withheld by faint/unconfirmed",len(e)-len(sb),"by kind only (stood behind but passing)",len(sb)-len(ride))
nonpass=[x for x in e if not S.passing(x["text"])]
random.seed(1)
print("--- sample non-passing"); [print(" ",x["vl_score"],x["text"]) for x in random.sample(nonpass,40)]
print("--- sample passing"); [print(" ",x["vl_score"],x["text"]) for x in random.sample([x for x in e if S.passing(x["text"])],40)]
print("--- rides"); [print(" ",x["id"],x["vl_score"],x["confirmed"],x["text"]) for x in ride]
