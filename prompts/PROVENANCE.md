# prompts/ provenance

The static bootstrap files the brain reads at startup (`brain/src/brain/context/bootstrap.py`,
task 08 Part D). Two are carried verbatim from RRRobot; three are placeholders
that Ryan's real files replace.

## Copied verbatim

Source repo: `~/Repos/RRRobot` (the RRRobot working tree on this box), commit
`fae7481275763f2ffae539c102a673cd87da54fb` ("remove headpet", 2026-07-10
21:59:47 -0700). Copied 2026-09-06 on `gx10-1` with:

```
git -C ~/Repos/RRRobot show fae7481:workspace-engines/AGENTS.md > prompts/AGENTS.md
git -C ~/Repos/RRRobot show fae7481:workspace-engines/TOOLS.md > prompts/TOOLS.md
```

| file | source path (at fae7481) | bytes | sha256 | tokens |
|---|---|---|---|---|
| `AGENTS.md` | `workspace-engines/AGENTS.md` | 26,033 | `82f9aca3bacdc88aa9b97d6c2cec4a4ff6e6419aef97c0675d7000e35dab4d67` | 6,729 |
| `TOOLS.md` | `workspace-engines/TOOLS.md` | 8,854 | `f708edaf49c84f9b31e920080cabfaf9b2d5665e2198b1672879a39532dca94e` | 2,366 |

They are copies, not a port: the tool names, the `SAY:` grammar and the
`[EMOTION:*]` table in them describe the RRRobot stack. What they say is
re-derived with the tool registry and the voice path in later slices; what
they cost in prefix tokens is real now, and that is what task 08 needs.

### No longer verbatim (task 12 Part C, 2026-09-06)

**Both files have diverged from `fae7481` and the sha256s above are the
copies', not the files'.** Task 12 Part B found the cost of the copies: Tier A
runs `--enable-auto-tool-choice --tool-call-parser qwen3_coder` on *every*
request, and these two files advertise WebSearch, Bash, `Read`, skills and a
row of engine CLIs that this brain does not have -- so a turn ended
`finish_reason: "tool_calls"` with an invented `computer_use` call and no
spoken reply (`bench/12/partB/02-finish-reason-tool-calls-probe.txt`). Part C
rewrote `TOOLS.md` against the registry it registers and brought `AGENTS.md`'s
**tool passages only** into line with it: every passage that named a tool, a
CLI, a skill or a file-write path. The persona, the `SAY:` grammar, the eleven
`[EMOTION:*]` values and the behavioural prose are untouched.

| file | bytes | sha256 | tokens (prompt form) |
|---|---|---|---|
| `AGENTS.md` | 23,015 | `ade08194ba7534a5d74beb237ce1f34375db8717f62503ea6d05fa21f1b3529c` | 5,743 |
| `TOOLS.md` | 8,194 | `9e985d17b17d69a3c1b4cb89cc77a31fb7896248bd023171273937cc05659715` | 2,202 |

The five files now sum to 11,959 tokens in the prompt form (was 13,109), and
the stable prefix falls from nine 1,568-token blocks to eight. Measured with
the same `/tokenize` as the table above: `bench/12/partC/04-prefix-before.txt`
and `05-prefix-after.txt`, and `docs/results/12-brain-slice-3.md` Part C.

## Placeholders (Ryan's files replace them)

`SOUL.md`, `IDENTITY.md` and `USER.md` carry the robot's persona. They live in
Ryan's workspace on the Mac, `~/.local/share/reachyd/workspace/`, and are not
in this repository (task 08, "Ryan's parts"). The three files here are
**placeholders of about the right length** so the stable prefix has the right
shape; each opens with

```
<!-- PLACEHOLDER: Ryan's real file from ~/.local/share/reachyd/workspace/ replaces this; do not treat the content as the robot's persona -->
```

and every paragraph under the headings says that it is filler. No persona was
invented. The headings mirror the structure the real files use, taken from
RRRobot's `docs/personality-architecture.md` at the same commit (§3.11: the
dual-marker `SOUL.md`, a human-owned safety floor plus a robot-authored block
of four sections, with the fixed values preserved) and from `AGENTS.md` line 20
(`USER.md` = "slow-changing identity facts (name, pronouns, tz, durable
preferences)").

| file | target size | bytes | sha256 | tokens |
|---|---|---|---|---|
| `SOUL.md` | ~2,000 | 9,313 | `5fc6029959ea3d09f8c317662ceb3d61838e1e25dc27edf2ef3b526d3efd7a8f` | 2,042 |
| `IDENTITY.md` | ~1,000 | 4,525 | `bde20ef6c127257982afad8349cac62db6a10c56d2021e2a50705653ae053561` | 981 |
| `USER.md` | ~1,000 | 4,561 | `847480bd8011fa927ae6cd70b068e2eabdc0a5d25d813f18120f9a4e6e7917a0` | 991 |

**When the real files land**, drop them in over these three, re-run the
alignment (it happens at every start) and update this table: the prefix token
count changes and the aligner pads to a different filler length. The tests
assert the boundary, not the count, so they do not need editing.

## How the token counts were taken

Tier A's own tokenizer, 2026-09-06, `unsloth/Qwen3.8-27B-NVFP4` @
`57926baca9a82b4d6906b43f2750d55315f5b10f` on vLLM 0.28.0, served as `tier-a`
on `127.0.0.1:8000`:

```
curl -s http://127.0.0.1:8000/tokenize -H 'Content-Type: application/json' \
  -d '{"model":"tier-a","prompt":"<file text>","add_special_tokens":false}'   # -> .count
```

The **prompt** form is used for the per-file counts above: it counts the file's
own text. The **messages** form (`bench/03/loadgen.py:align_prefix`, and
`bench/03/logs/preconditions.md` step 4: "the two forms count different
things") is what the prefix aligner uses, because that is the form the turn is
sent in; it adds the chat template's role markers.

The five files sum to 13,109 tokens in the prompt form; assembled with their
`## NAME.md` headers and counted in the messages form the stable prefix is
**13,137** tokens, padded at startup to **14,400** (9 x 1,600). Task 11 Part F: the aligner now pads to the block the engine reports (1,568 on gx10-1), so this total moves; see `docs/results/11-brain-slice-2.md`, Part F, "Block-size alignment".
`bench/08/context-align.txt`.
