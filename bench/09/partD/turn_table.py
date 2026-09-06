import datetime as dt
def T(s): return dt.datetime.strptime("2026-09-06 "+s,"%Y-%m-%d %H:%M:%S.%f")
# per turn: eos, final, pending, ttft_ms, firstdelta, streambegin, first_text(Pi), first POST, first_buf(Pi), gw sock close, pi end, underrun, behind, maxgap, slow, chunks, spoken, cot, total_ms
R=[
 dict(n=1,rid="r0941a4448c2e",tx="Hello Reggie, how are you doing?",eos="07:14:32.811",fin="07:14:33.208",pend="07:14:33.227",ttft=6594,fd="07:14:39.821",sb="07:14:39.833",ft="07:14:40.019",po="07:14:40.055",fb="07:14:40.262",gc="07:14:56.280",pe="07:14:56.280",ur=0,be=1946,mg=1097,sl=3,ch=114,sp=136,cot=38,tot=11710,posts=["07:14:40.055","07:14:45.189","07:14:50.082"],dec_end="07:14:44.938"),
 dict(n=2,rid="rb3456e21a3f8",tx="Testing one.",eos="07:14:45.417",fin="07:14:45.812",pend="07:14:45.825",ttft=None,fd=None,sb="07:14:45.853",ft="07:14:45.870",po="07:14:45.913",fb=None,gc="07:14:46.279",pe="07:14:56.285",ur=0,be=0,mg=0,sl=0,ch=0,sp=58,cot=None,tot=14,posts=["07:14:45.913"],dec_end="07:14:45.840"),
 dict(n=3,rid="r300ba2f51430",tx="Hey, how's it going?",eos="07:14:52.906",fin="07:14:53.311",pend="07:14:53.325",ttft=None,fd=None,sb="07:14:53.336",ft="07:14:53.358",po="07:14:53.386",fb=None,gc="07:14:58.711",pe="07:15:01.729",ur=0,be=1644,mg=64,sl=38,ch=272,sp=58,cot=None,tot=6,posts=["07:14:53.386","07:14:56.112"],dec_end="07:14:53.332"),
 dict(n=4,rid="r62452f0a90e9",tx="How's it going, Rich?",eos="07:15:04.557",fin="07:15:04.952",pend="07:15:04.961",ttft=244,fd="07:15:05.205",sb="07:15:05.217",ft="07:15:06.769",po="07:15:06.777",fb="07:15:09.335",gc="07:15:13.507",pe="07:15:15.682",ur=0,be=4179,mg=539,sl=9,ch=336,sp=99,cot=32,tot=3380,posts=["07:15:06.777","07:15:11.893"],dec_end="07:15:08.342"),
 dict(n=5,rid="r4162a735cd42",tx="What are you checking?",eos="07:15:19.596",fin="07:15:19.988",pend="07:15:19.997",ttft=248,fd="07:15:20.246",sb="07:15:20.251",ft="07:15:21.508",po="07:15:21.518",fb="07:15:22.871",gc="07:15:26.601",pe="07:15:28.418",ur=0,be=3844,mg=557,sl=9,ch=298,sp=93,cot=17,tot=1814,posts=["07:15:21.518","07:15:24.195"],dec_end="07:15:21.812"),
 dict(n=6,rid="rd74e8f322329",tx="You said you were going to check, ...",eos="07:15:33.737",fin="07:15:34.134",pend="07:15:34.143",ttft=242,fd="07:15:34.385",sb="07:15:34.396",ft="07:15:36.018",po="07:15:36.025",fb="07:15:39.918",gc="07:15:47.993",pe="07:15:49.985",ur=0,be=7966,mg=1138,sl=12,ch=404,sp=131,cot=71,tot=10632,posts=["07:15:36.025","07:15:45.787"],dec_end="07:15:44.776"),
 dict(n=7,rid="r018ef1cd6f16",tx="Did you figure it out?",eos="07:16:04.715",fin="07:16:05.108",pend="07:16:05.128",ttft=241,fd="07:16:05.370",sb="07:16:05.377",ft="07:16:06.252",po="07:16:06.266",fb="07:16:09.996",gc="07:16:17.560",pe="07:16:17.956",ur=2,be=3516,mg=1122,sl=4,ch=146,sp=54,cot=99,tot=12412,posts=["07:16:06.266"],dec_end="07:16:17.541"),
 dict(n=8,rid="r27ae5cc1c759",tx="Help me a poem",eos="07:16:26.356",fin="07:16:26.754",pend="07:16:26.770",ttft=246,fd="07:16:27.017",sb="07:16:27.023",ft="07:16:27.129",po="07:16:27.137",fb="07:16:31.053",gc="07:16:41.812",pe="07:16:44.769",ur=1,be=10114,mg=2068,sl=34,ch=630,sp=230,cot=45,tot=5729,posts=["07:16:27.137","07:16:31.120","07:16:37.196"],dec_end="07:16:32.500"),
 dict(n=9,rid="r217e445e60db",tx="I want you to write one from scratch.",eos="07:16:47.605",fin="07:16:47.997",pend="07:16:48.008",ttft=245,fd="07:16:48.253",sb="07:16:48.852",ft="07:16:50.540",po="07:16:50.546",fb="07:16:54.121",gc="07:17:30.259",pe="07:17:33.279",ur=4,be=30189,mg=3545,sl=271,ch=1618,sp=544,cot=127,tot=19165,posts=["07:16:50.546","07:16:57.156","07:17:08.751","07:17:16.169","07:17:17.597","07:17:22.957"],dec_end="07:17:07.173"),
]
def d(a,b): return (T(b)-T(a)).total_seconds() if a and b else None
def s(x): return f"{x:.3f}" if x is not None else "—"
print("n|rid|EOS->final|final->chat.send|TTFT(s)|TTFT->1st clause|1st clause->1st TTS req|EOS->1st TTS req|1st TTS req->1st audio played(<=)|EOS->1st audio played(<=)|EOS->last audio sent|tail lasttok->lastaudio")
A=[];B=[]
for r in R:
    a=d(r["eos"],r["fin"]); b=d(r["fin"],r["pend"]); c=r["ttft"]/1000 if r["ttft"] else None
    e=d(r["fd"],r["ft"]) if r["fd"] else None
    g=d(r["ft"],r["po"]); h=d(r["eos"],r["po"]); i=d(r["po"],r["fb"]); j=d(r["eos"],r["fb"])
    k=d(r["eos"],r["gc"]); l=d(r["dec_end"],r["gc"])
    if h is not None: A.append(h)
    if j is not None: B.append(j)
    print("|".join([str(r["n"]),r["rid"],s(a),s(b),s(c),s(e),s(g),s(h),s(i),s(j),s(k),s(l)]))
def pct(v,q):
    v=sorted(v);k=(len(v)-1)*q;lo=int(k);hi=min(lo+1,len(v)-1);return v[lo]+(v[hi]-v[lo])*(k-lo)
print()
print("EOS->first TTS request  n=%d p50=%.3f p95=%.3f min=%.3f max=%.3f"%(len(A),pct(A,.5),pct(A,.95),min(A),max(A)))
A2=[a for a,r in zip(A,R) if r["ttft"]]
print("  (7 non-error turns)   n=%d p50=%.3f p95=%.3f"%(len(A2),pct(A2,.5),pct(A2,.95)))
A3=[a for a,r in zip(A,R) if r["ttft"] and r["n"]!=1]
print("  (6 warm-cache turns)  n=%d p50=%.3f p95=%.3f"%(len(A3),pct(A3,.5),pct(A3,.95)))
print("EOS->first audio PLAYED n=%d p50=%.3f p95=%.3f min=%.3f max=%.3f  (upper bounds, 500 ms sampler)"%(len(B),pct(B,.5),pct(B,.95),min(B),max(B)))
B2=[b for b,r in zip(B,[x for x in R if x["fb"]]) ]
print()
print("clause synthesis wall (POST->POST, last->socket close), ms/char, TierA state")
for r in R:
    ps=r["posts"]+[r["gc"]]
    print(r["n"],r["rid"], [f"{(T(ps[i+1])-T(ps[i])).total_seconds():.2f}s" for i in range(len(ps)-1)], "decode_end",r["dec_end"])
print()
print("behind vs delivery window")
for r in R:
    w=d(r["po"],r["gc"])
    print(r["n"],r["rid"],"window %.2fs behind %.2fs = %.0f%%  underruns=%d maxgap=%dms slow=%d/%d spoken=%d"%(w,r["be"]/1000,100*r["be"]/1000/w,r["ur"],r["mg"],r["sl"],r["ch"],r["sp"]))
