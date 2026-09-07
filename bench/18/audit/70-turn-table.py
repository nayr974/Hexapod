#!/usr/bin/env python3
"""The joined per-turn rows behind the session tables, as TSV.  READ-ONLY."""
import importlib.util, pathlib, csv
REPO=pathlib.Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location("s30",REPO/"bench/18/audit/30-sessions.py")
s30=importlib.util.module_from_spec(spec); spec.loader.exec_module(s30)
EXTALL=[(a["lo"],a["hi"],"A") for a in s30.EXT["a"]]+[(a["lo"],a["hi"],"B") for a in s30.EXT["b"]]
TIERA={"warm","history_summary","appraiser"}
out=REPO/"bench/18/audit/71-turns.tsv"
with out.open("w",newline="") as f:
    w=csv.writer(f,delimiter="\t")
    w.writerow(["session","ts_utc","run_id","socket","state","eos_to_first_audio_ms",
                "audio_window_ms","pi_row","underruns","chunks","slow","behind_ms",
                "wall_s","behind_pct","max_gap_ms","ext_hits_overlapping",
                "ambient_tierA_straddles","partE_pull","text"])
    for i,s in enumerate(s30.sessions,1):
        for r in s:
            ext=sum(1 for l,h,_ in EXTALL if r["a0"] and r["a1"] and s30.ov(l,h,r["a0"],r["a1"]))
            amb=sum(1 for g in s30.gw if g["_c"] in TIERA and g.get("tier")=="a"
                    and r["a0"] and r["a1"] and r["a1"]>r["a0"]
                    and s30.ov(g["_start"],g["_end"],r["a0"],r["a1"]))
            pe=";".join(lab for lab,w0,w1,u in s30.PARTE
                        if r["a0"] and r["a1"] and s30.ov(w0,w1,r["a0"],r["a1"]))
            w.writerow([f"S{i}",r["ts"].isoformat(),r["run"],r["socket"],r["state"],
                        None if r["eos_audio"] is None else round(r["eos_audio"],1),
                        None if r["audio_total"] is None else round(r["audio_total"],1),
                        int(r["pi"]),r["underruns"],r["chunks"],r["slow"],r["behind"],
                        r["wall_s"],None if r["behind_pct"] is None else round(r["behind_pct"],1),
                        r["max_gap"],ext,amb,pe,(r["text"] or "").replace("\t"," ")[:80]])
print("wrote",out,out.stat().st_size,"bytes")
