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

## The real files (2026-09-07)

Ryan pushed point-in-time copies of the three persona files to the RRRobot
repository under `prompts/` on 2026-09-07 (commit
`3d074cdec0ba3dac1ba9b6bd05651daf008dbacb`, "prompts/: snapshot SOUL.md,
IDENTITY.md, USER.md (2026-09-07)", 13:02:36 -0700). The planning session
copied them from its RRRobot working tree (`C:\Repos\RRRobot`) over the
three placeholders below, byte for byte, after reading them for anything
that must not be committed (none: no token, address or private URL). Their
source is the live workspace `~/.local/share/reachyd/workspace/`; the
RRRobot README says `SOUL.md`'s authored half is rewritten weekly by the
old robot's `reflect.py`, so these are a snapshot of who the robot had
become on that date, and a later re-copy is a deliberate act.

| file | bytes | sha256 | tokens |
|---|---|---|---|
| `SOUL.md` | 3,511 | `64b7f18da0c3881587f356eca4b17cc70bed0232a7820d7c2e9242957b6258fa` | 816 |
| `IDENTITY.md` | 567 | `cffeee35d78d1d70089536a92bae070cb0977721ecfd7b6dc377620c1267b7ca` | 143 |
| `USER.md` | 885 | `184b676e1274a639c786a4b7a4225220a486b188b54d579e8e71af47d5574fde` | 225 |

The three are far smaller than the placeholders (4,963 bytes against
18,399), so the stable prefix shrinks; the aligner re-pads at the next
start and the new count goes here.

Filled by gx10-1 at the restart of 2026-09-07T20:45:49Z (brain MainPID
3639241, tree b97931c; `bench/22/23-persona-tokens-post-swap.txt`). Tokens
are the prompt form on Tier A's `/tokenize`, counted on this box's checkout,
which git writes with LF line endings: 3,484 / 553 / 866 bytes with sha256
`ac4e9f90…`, `5d6b35fc…`, `057544f5…` on disk here; the bytes and sha256s in
the table are the committed (CRLF) blobs. The three sum to 1,184 tokens
(the placeholders cost 4,014). The sealed prefix with the 7 tool specs:
bootstrap 11,151 raw -> **12,544** (8 x 1,568); bootstrap+prelude ->
**14,112** (9 x 1,568), one block fewer than task 13's 15,680. The live
warm after the restart: prompt 15,899, cached 0 on the first turn (a new
prefix), 7,761 ms; the summary register now reads "I am Reachy"
(`BRAIN_HISTORY_ROBOT_LABEL=Reachy` set in the env, IDENTITY.md's name). `becoming.persona_note()` keyed on the
placeholder marker, which these files do not carry, so the digest's
`persona` field stops saying "placeholder" from the first night after the
restart.

## Placeholders (replaced 2026-09-07; kept for the record)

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

## `appraiser.md` (task 14 Part C, 2026-09-06)

**Not a bootstrap file.** `brain/context/bootstrap.py:ORDER` names the eight
files that make the stable prefix (`AGENTS, SOUL, TOOLS, IDENTITY, USER,
HEARTBEAT, BOOTSTRAP, MEMORY`) and the loader takes only those, so adding this
file to `prompts/` does not touch the prefix, the alignment or the token counts
above. It is read once at start by `brain.mind_loop.appraise.load_prompt` and
sent as the appraiser call's `system` message.

**It is two RRRobot files concatenated.** `inner_voice_model.py:170-179` loads
`inner_voice_prompt.txt` and appends `inner_voice_prompt_v3.txt` after two
newlines at every start, so the "prompt" that runs on that box is the join, not
either file. `docs/rules/mind-inner-voice.md` D1 gives the rewrite two options
-- "ship them as one file, or keep the concatenation rule" -- and this is the
first: the join is done once, here, and the two source hashes are below so it
can be checked.

Copied 2026-09-06 on `gx10-1` with:

```
python3 - <<'EOF'
import subprocess, pathlib
show = lambda p: subprocess.run(
    ["git", "-C", "/home/ryan/Repos/RRRobot", "show", f"fae7481:{p}"],
    capture_output=True, check=True).stdout
a = show("workspace-engines/scripts/inner_voice_prompt.txt")
b = show("workspace-engines/scripts/inner_voice_prompt_v3.txt")
pathlib.Path("prompts/appraiser.md").write_bytes(a + b"\n\n" + b)
EOF
```

| file | source path (at `fae7481`) | lines | bytes | sha256 |
|---|---|---|---|---|
| (source) | `workspace-engines/scripts/inner_voice_prompt.txt` | 115 | 15,052 | `b4fab35d8371ad0d1f4bc14785e9c86bf9cef889dd3b17d8df630b7088f430ff` |
| (source) | `workspace-engines/scripts/inner_voice_prompt_v3.txt` | 13 | 3,441 | `4efde92791d6510f77f3b3c6ba75d843ac9562bf9cb367578af9df59ef266f2f` |
| `appraiser.md` | the two, joined by `\n\n` | 130 | 18,495 | `c1dbd9c5391948f03c325f99152bbc8c9dd3d118cda9e14a043b482cdc864b45` |

**4,745 tokens** on `tier-a`, taken the same way as the table above
(`bench/14/partC/05-prompt-tokens.txt`). It is sent uncached-then-cached: the
system message is byte-identical on every appraisal, so Tier A's prefix cache
holds it after the first call (measured `cached_tokens` 4,704 of a 4,820-token
prompt, `bench/14/partC/02-schema-shape.txt`).

**It is verbatim, and it is stale in one known way.** `mind-inner-voice.md`,
"Found but unlisted": the prompt's section roster (`prompt.txt:6`) omits
eleven sections `build_brief` emits. It is carried unchanged anyway --
`docs/rules/mind-affect.md`'s rule is that constants carry verbatim including
the ones with no recorded reason, and a prompt whose eval scores are the bar to
beat (README:5, the 2026-06-05 merge prompt) is not edited in the same slice
that first measures it. Regenerating the roster from
`brain.mind_loop.brief.SECTIONS` is recorded in `docs/results/14-mind-slice-1.md`
Part C as a difference, not done.
