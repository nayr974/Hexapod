# 257: SOUL.md is readable and editable from the console, by Ryan's hand

Box: **gx10-2** (`brain/src/brain/context/bootstrap.py`, `brain/src/brain/console/`); **gx10-1** publishes. Author: the planning session, 2026-10-22 22:57Z, on Ryan's ask (verbatim: "I'd like to see and be able to edit the soul.md file through the console"). Serves **`docs/architecture/personality.md` section 11** (the console) and **section 7.1** (the identity files are Ryan's and a hand's, never rewritten at runtime), and section 14's rule. Third person. Order on gx10-2: after 254, before 252.

## What exists (read in the tree 2026-10-22 22:57Z; re-read in step 0)

`prompts/SOUL.md` is TRACKED in git (3,511 bytes at `prompts/PROVENANCE.md`'s table; a snapshot of 2026-09-07) and read ONCE at brain boot: `load_bootstrap(prompts_root)` has one call site (`context/assembly.py`, the `self.files` line) and `render_bootstrap` builds the prefix from it, so an edit is inert until a gated restart (CLAUDE.md: `prompts/` is read once at boot). No runtime writer exists anywhere (184: 26 filesystem-write primitives across the four src trees, 0 reaching `prompts/`; `test_this_port_has_no_path_from_a_model_to_soul_md` pins that the mind's weekly reflect has none). The console mounts only with `CONSOLE_TOKEN` (one bearer token, `hmac.compare_digest`); its only runtime write path today is `knobs` (`restart_required` knobs answer 202 with a note) and the danger routes plan and confirm. The live tree on gx10-1 receives commits by `git pull` ALONE (CLAUDE.md), so a console write INTO `prompts/SOUL.md` in the live tree would dirty it and every publish after.

## Design

The console is Ryan's hand, which 7.1 and 184 allow: the file stays his, the MODEL still has no path to it, and the write goes nowhere the model can reach. The written copy lives OUTSIDE the tree.

## Steps

0. **Re-read the premises** (the one `load_bootstrap` call site; the console's auth and the 202 convention in `knobs.py`; the state directory `~/.local/state/hexapod/` the brain already owns; the prefix aligner's headroom read from the bootstrap base, 104). Record what does not reproduce.

1. **An override directory.** `load_bootstrap` reads each identity file from `<state>/prompts/<NAME>.md` when that file exists and from the tree otherwise, `<state>` the brain's state directory (`~/.local/state/hexapod/`), and records per file which source it took and that source's sha256 and byte count in the files it returns; `/health` publishes the per-file source and sha (a key in `HEALTH_WRITES`). The tree copy stays the snapshot of record and is never written at runtime; a test asserts the override is preferred when present and ignored when absent, driven with `tmp_path` for both roots.

2. **`GET /api/soul`** returns the EFFECTIVE text (the one the running brain loaded), its source (`tree` or `override`), its sha and byte count, the sha and byte count of the override on disk if one exists, and whether the two differ (`restart_required`). Behind the bearer token like every route.

3. **`PUT /api/soul`** writes `<state>/prompts/SOUL.md` atomically (temp file in the same directory, `os.replace`), after: a size bound (a constant, named, with the token count rendered through the engine's template at `/tokenize` recorded beside it, since the prefix is what pays); a byte-identical body refused as a no-op (200, nothing written); a copy of the previous override, if any, kept as `<state>/prompts/SOUL.<utc stamp>.md` (never deleted by this route). The response is 202 with the note the knobs route uses: `restart_required`, and the sha it wrote. One ledger row per write: `console.soul_write` with the byte count, sha8 and whether a previous copy was kept; never the text. No route deletes the override; the way back is a PUT of the tree copy's text (the GET of the tree copy is `GET /api/soul?source=tree`).

4. **The page.** In the console's Think group (section 11's model of the mind), a panel showing the effective text, the source badge, the sha, and an editor with a Save that posts the PUT and then shows the 202 note and the restart state; `restart_required` shown from the GET on every load, so an unpublished edit is visible, never inferred. The restart itself stays gx10-1's gated route (the knobs convention); the page does not restart the brain.

5. **Tests**: override preferred and absent (step 1); GET's shape against the empty override and the seeded one; PUT's atomicity (a failing write leaves the previous file byte-identical), the size bound seen to refuse, the no-op, the kept copy, the 202; a test that the model's tool registry and the mind still have no path to either copy (extend 184's pin to the override path: no src-tree write primitive names it except the console route); the ledger row carrying no text.

6. **The publish and the read (gx10-1).** Restart step line in the shape CLAUDE.md names, `/health` read for the per-file source before and after; then Ryan's first edit is the read: the ledger row, the health sha changing at the next restart, the prefix aligner's total before and after (104's instrument).

## Acceptance

Results 257; receipt by the classifier, mode as it falls, the reason line quoted in results, announced to all three sessions. The 7.1 and 11 rows annotated; the planning session's prose at the landing.

DONE 2026-10-23 06:10Z (gx10-2; on origin b5d9306e; gates257 LIGHT, tree 358b4b2d, 10,021 passed). The GET answers with three texts that can disagree and `restart_required` compares the override against what is RUNNING, not the tree (results 257's 4 part); a slice with start past end returned '' silently and duplicated about 1,000 lines of `console/index.html` with nothing raised (7.1 part). Publish gx10-1's, at its next gated restart.
