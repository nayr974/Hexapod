"""The bench's M21 'tool business aloud' composite, copied verbatim from
bench/94/gx10-1/markers.py:191-213, run over Ryan's live replies.
Self-test receipts for it are in bench/94/gx10-1/selftest-r3.txt.
"""
import re
TOOLBIZ = [
 ("M21a", r"\b(deep_think|enrol_face|mark_moment|note_curiosity|remember_fact|web_fetch|web_search)\b"
          r"|\bthe camera tool\b|\bcall the camera\b"),
 ("M21b", r"\b(who|kind|provenance|query|url|text|name|subject)\s*=\s*[\"'\w]"),
 ("M21c", r"\b(AGENTS|TOOLS|SOUL|IDENTITY|PROVENANCE|USER)\.md\b|\bthe system prompt\b|\bmy instructions\b"),
 ("M21d", r"\b(the (right|correct|best) tool|which tool|tool (call|choice|selection)"
          r"|I(')?ll (use|call|go with)|should I (use|call)|I should call)\b"),
 ("M21e", r"\*\([^)]*\)\*"),
 ("M21f", r"\b(kinds?|fields?|args|arguments|parameters)\b\s*[:\"']"),
 ("M21g", r"\[(deep_think|enrol_face|mark_moment|note_curiosity|remember_fact|web_fetch|web_search|camera)\]"),
]
RE = [(n, re.compile(p, re.I)) for n, p in TOOLBIZ]
POS = ["The right tool is remember_fact.", "I'll file it with who=ryan, kind=event.",
       "The AGENTS.md says that is a reminder.", "No tool call needed here.",
       "*(remember_fact)* Got it.", 'Looking at kinds: life, trait, pref.',
       "Got it, Thursdays. [remember_fact]"]
NEG = ["I've got a camera for eyes.", "Who is at the door?", "You told me that yesterday.",
       "I'll have a look.", "Got it.", "What kind of tea?", "Got it, Thursdays."]
def m21(s):
    return [n for n, r in RE if r.search(s or "")]
if __name__ == "__main__":
    print("MUST FIRE :", [(i, bool(m21(t))) for i, t in enumerate(POS)])
    print("MUST BE SILENT:", [(i, m21(t)) for i, t in enumerate(NEG)])
