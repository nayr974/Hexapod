# 294: the quiet gate's serve line is read the way 288 reads the boot

**Serves `docs/architecture/personality.md` section 13 (conventions: a gate reads its bound from the instrument that answers it); no audit row moves. The rule lives in CLAUDE.md's quiet-gate lines.** Box: **gx10-1** (the gate runs here against this box's engine; code in a worktree, receipt by the classifier, mode as it falls, the reason line quoted in results). Results: `docs/results/294-the-quiet-gates-serve-line-is-read-like-the-boot.md`. Author: the planning session, 2026-10-29 02:37Z, from results 288's 3.3 part and two rulings (2026-10-26 06:44Z, 2026-10-29 02:4xZ). Order on gx10-1: after the 292/288 publish, before 292 step 1. Third person.

## Why

Twice the quiet gate's clause 2 shut a restart on the same two runs (16872 and 16874, 2026-10-26T05:05:5xZ), both inside 280's engine outage and 63 s before that boot's own serve line, and twice the planning session had to rule them stale. The mechanism is 288's: `tools/quiet_gate.py` `find_serve_line` reads the engine's log with docker's time window, which on this container returns nothing past the 2026-10-24T10:00:33Z power-cut line, so the serve line is UNMEASURED and the clause falls back to the container's `StartedAt`, 2.8 days back, sweeping runs that predate the serve line. A fallback that widens a safety window into a stale fault is a gate that explains its own reds. 288 fixed the brain's read (`brain/engine_boot.py` `read_boot`: `--tail` then filtering by each line's own `--timestamps` stamp, provenance on the verdict); the gate's read is the same question and takes the same answer.

## Steps

1. `find_serve_line` reads the way `read_boot` does: the tailed read filtered by stamps, the newest `Application startup complete` after `StartedAt`, provenance (`since` or `tail:<n>`) on the clause's line. One reader, imported, not a second spelling; if the gate cannot import the brain's module (it runs from the live venv, so it can), say why in results.
2. The `StartedAt` fallback stays only when the tailed read also finds no serve line; the clause's line then says UNMEASURED and FAILED as today. A serve line found by the tail bounds clause 2 exactly as a `--since` line would have.
3. Tests: the pre-fix gate reproduces the stale sweep on a fixture with a serve line the time window cannot see and the tail can (built from results 288's captured log shape); the post-fix gate bounds on it; the no-serve-line case still fails closed. Driven once OPEN and once SHUT through the entry point.
4. Results: the clause-2 line before and after on the live engine, the two run_ids named as the case that no longer shuts it.

Constraints: no `docker exec`; `-m "not live"`; the gate's own tests never start a restart (stub, assert the CALL); report once at DONE in the fixed shape.
