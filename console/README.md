# console

**Not a Python package.** `REWRITE-PLAN.md` section 4:

> `console/` — the SPA, fed by the brain's API and event stream

So this directory holds a single-page web application, not a `uv` project.
It has no `pyproject.toml` and is not a member of the root workspace; when
it gets a toolchain it will get its own (`package.json`). Its server side
lives in `brain/` (section 4 lists "console API" under `brain/`), and the
seam between them is the **Console API** contract,
`docs/contracts/console-api.md` (`REWRITE-PLAN.md` section 5.6).

Empty at task 07 — the skeleton only.
