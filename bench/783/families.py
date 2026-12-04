"""Brief 783 step 3: the brain's Tier B call families, read from the code at this
worktree's HEAD (system prompt + schema per family). Writes families.json.
Uncollected bench script; imports brain modules, sends nothing."""
import json, pathlib, sys
from brain.social import thread_note, l4
from brain.turn import afterthought, late_context
from brain.mind_loop import curiosity_answers, exchange_appraisal, subconscious, ask_worth
root = pathlib.Path(sys.argv[1])
fam = {
    "thread_note": (thread_note.SYSTEM, thread_note.schema()),
    "afterthought": (afterthought.SYSTEM, afterthought.schema()),
    "l4_interpret": (l4.INTERPRET_SYSTEM, l4.INTERPRET_SCHEMA),
    "curiosity_answer": (curiosity_answers.SYSTEM, curiosity_answers.schema(3)),
    "exchange_appraisal": (exchange_appraisal.SYSTEM, exchange_appraisal.schema()),
    "late_context": (late_context.SYSTEM, late_context.schema()),
    "late_context_partial": (late_context.SLIM_SYSTEM, late_context.slim_schema()),
    "subconscious": ((root / "prompts" / subconscious.PROMPT_FILE).read_text(encoding="utf-8"), subconscious.schema()),
    "ask_worth": (ask_worth.SYSTEM, ask_worth.SCHEMA),
}
out = {k: {"system": s, "schema": sc} for k, (s, sc) in fam.items()}
pathlib.Path(sys.argv[2]).write_text(json.dumps(out, indent=1))
for k, v in out.items(): print(k, len(v["system"]), "chars, schema keys", list(v["schema"].get("properties", {}))[:6])
