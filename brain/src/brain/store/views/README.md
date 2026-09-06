# brain/store/views

`docs/contracts/store.md`: "`query` is read-only and never joins; a caller that
needs a join writes a view in SQL under `brain/store/views/` and reads it
through `query`."

Every `*.sql` file here is executed by `Store.open()` after the migrations, in
filename order, on every open. Write `CREATE VIEW IF NOT EXISTS <name> AS
SELECT ...` and nothing else: the files are re-run on each start, so a view
whose definition changes must be dropped and recreated by a numbered migration,
not edited here in place.

Reading a view is `store.query("<name>", where=..., order=..., limit=...)`; the
`where` keys are the view's own output columns.

Empty at task 08 Part A. The store has no joins yet -- recall, the console API
and the mind are the callers that will want them.
