"""722 mutation run: each mutation applied to the worktree file, the 722 test
file run, the file restored byte for byte. A mutation the tests do not kill is
printed SURVIVED. Run from the worktree with the UV env vars set."""
import pathlib
import subprocess
import sys

T = "tests/rules/test_722_words_it_reaches_for_can_be_turned_down.py"
M = [
    ("expansion: bias the whole form, not its first token", "brain/src/brain/turn/word_bias.py",
     "turned = list(ids) if ban else list(ids[:1])", "turned = list(ids)"),
    ("shared check off", "brain/src/brain/turn/word_bias.py",
     "        shared = bool(also)\n", "        shared = False\n"),
    ("no warning before saving (409 gone)", "brain/src/brain/console/api.py",
     "        if unacked:\n", "        if False:\n"),
    ("thinking always gets the list", "brain/src/brain/turn/word_bias.py",
     'groups = [SPEAKING] + ([THINKING] if e.get("thinking") else [])', "groups = [SPEAKING, THINKING]"),
    ("judging/describing get the list", "brain/src/brain/turn/word_bias.py",
     "    if work not in (SPEAKING, THINKING):\n        return {}\n    g = ", "    g = (installed or {}).get(SPEAKING) or {} if work not in (SPEAKING, THINKING) else None\n    g = g if g is not None else "),
    ("body drops logit_bias", "brain/src/brain/gateway/gateway.py",
     '        body["logit_bias"] = dict(req.logit_bias)', '        pass'),
    ("body drops bad_words", "brain/src/brain/gateway/gateway.py",
     '        body["bad_words"] = list(req.bad_words)', '        pass'),
    ("turn_request row does not record the bias", "brain/src/brain/turn/engine.py",
     '                                 "logit_bias", "bad_words")', '                                 )'),
    ("no ledger row", "brain/src/brain/console/api.py",
     "api.ledger(request, wbmod.LEDGER_EVENT, {", "api.ledger(request, \"not_word_bias\", {"),
    ("four-word phrases accepted", "brain/src/brain/turn/word_bias.py",
     "(?: [A-Za-z][A-Za-z'-]*){0,2}$", "(?: [A-Za-z][A-Za-z'-]*){0,3}$"),
    ("tags counted as speech", "brain/src/brain/console/word_bias.py",
     'its.append({"ts": d["ts"], "text": strip_tags(d.get("text") or "")})',
     'its.append({"ts": d["ts"], "text": d.get("text") or ""})'),
    ("rate since counts from the window start", "brain/src/brain/console/word_bias.py",
     'since = [r["text"] for r in its if r["ts"] >= added]', 'since = [r["text"] for r in its if r["ts"] >= start]'),
    ("the entry's own possessive counts as another word", "brain/src/brain/turn/word_bias.py",
     'return word == phrase or word.split("\'", 1)[0] == phrase', "return word == phrase"),
    ("the bare lower-case form dropped", "brain/src/brain/turn/word_bias.py",
     "(SENTENCE_INITIAL, _cap(text)), (BARE, _low(text))):", "(SENTENCE_INITIAL, _cap(text))):"),
    ("the old scale (-1.5/-3/-6)", "brain/src/brain/turn/word_bias.py",
     '    "light": -2.0,\n    "medium": -5.0,\n    "strong": -15.0,',
     '    "light": -1.5,\n    "medium": -3.0,\n    "strong": -6.0,'),
    ("first-token ids not kept on the run (next reply only)", "brain/src/brain/turn/engine.py",
     "            if str(self.tier) == \"a\":\n", "            if str(self.tier) == \"b\":\n"),
]
killed = 0
for name, path, old, new in M:
    p = pathlib.Path(path)
    orig = p.read_bytes()
    text = orig.decode()
    assert text.count(old) == 1, (name, old)
    p.write_text(text.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", T],
                           capture_output=True, text=True)
    finally:
        p.write_bytes(orig)
    last = [ln for ln in r.stdout.splitlines() if ln.strip()][-1]
    dead = r.returncode != 0
    killed += dead
    print(("KILLED  " if dead else "SURVIVED") + f"  {name}: {last}")
print(f"{killed}/{len(M)} killed")
