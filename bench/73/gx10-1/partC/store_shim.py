import json as _json, sqlite3 as _sq
class RoStore:
    path=DB
    def __init__(s,mx=None):
        s.c=_sq.connect(f"file:{DB}?mode=ro",uri=True); s.c.row_factory=_sq.Row; s.mx=mx
    def get(s,t,k):
        r=s.c.execute(f"select * from {t} where key=?",(k,)).fetchone()
        if r is None: return None
        d=dict(r)
        if isinstance(d.get("json"),str):
            j=_json.loads(d["json"])
            while isinstance(j,str): j=_json.loads(j)
            d["json"]=j
        return d
    def query(s,t,where=None,order=None,limit=None):
        if t=="turns":
            sql="select * from turns where session_id=? and id>?"; a=[where["session_id"],where["id"][">"]]
            if s.mx is not None: sql+=" and id<=?"; a.append(s.mx)
            sql+=" order by id asc"+(f" limit {int(limit)}" if limit else "")
            return [dict(r) for r in s.c.execute(sql,a)]
        rows=[dict(r) for r in s.c.execute(f"select * from {t}")]
        for r in rows:
            if isinstance(r.get("json"),str):
                j=_json.loads(r["json"])
                while isinstance(j,str): j=_json.loads(j)
                r["json"]=j
        return rows
    def current_session_id(s): return None
