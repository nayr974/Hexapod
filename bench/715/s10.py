"""715 (6): what resolved the two wobble questions at 22:25:12Z. READ-ONLY."""
import sqlite3
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for r in c.execute("select id,ts,source,substr(json,1,700) from ledger where ts between '2026-11-30T22:25:05' and '2026-11-30T22:25:20' and source in ('memory','route','social','intent','people') order by id"):
    if 'wobble' in r[3] or 'resolv' in r[3] or 'told' in r[3] or 'answer' in r[3]:
        print(r); print()
for k in ('curiosity.still-haven-t-asked-whether-the-head-wo-6eb89e27','curiosity.do-your-head-wobbles-bother-you-or-are-2a68a1b7'):
    r=c.execute("select json from state where key=?",(k,)).fetchone()
    import json; j=json.loads(r[0]); print(k,{x:j.get(x) for x in ('status','resolve_via','resolved_source','answer','resolved_at','raised','last_raised')})
