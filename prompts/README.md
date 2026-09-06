# prompts

`REWRITE-PLAN.md` section 4:

> `prompts/` — AGENTS/SOUL/IDENTITY/USER/TOOLS/MEMORY + inner-voice prompt

Prompt text as data, versioned in the repo rather than embedded in code, so
a prompt change is a reviewable diff and a replay run can name the prompt
set it ran against. Files, not a package: nothing here is imported, it is
read. `mind/` (the personality engines) and `brain/` (the turn engine) are
the readers.

Empty at task 07 — the skeleton only. The prompt bodies are carried or
re-derived with the personality work, and the rules they encode are
extracted to `docs/rules/`.
