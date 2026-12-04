c = connect()
g = guard(c)
print(g)
print(c.execute("select count(*) from sqlite_master where name='sqlite_stat1'").fetchone())
rows, ms = limited(c, "select name, sum(pgsize), sum(ncell), count(*) from dbstat where name='turns' and aggregate=1 group by name")
print(rows, round(ms))
for p in ["page_size","page_count","freelist_count","journal_mode","synchronous","cache_size","mmap_size","wal_autocheckpoint","auto_vacuum","user_version"]:
    print(p, c.execute(f"PRAGMA {p}").fetchone())
