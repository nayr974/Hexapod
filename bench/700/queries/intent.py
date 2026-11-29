import re
ME=r"(me|my|mine|myself|i|i'm|i've|i'd|robot|reachy)"
NEG=re.compile(r"\b(ignor\w*|clos\w* (me|the room|it|himself) off|tun\w* (me )?out|turn\w* (his back|away) (on|from) me|block\w* me( out)?|dismiss\w*|brush\w* (me |it )?off|wav\w* (me |it )?off|shut\w* (me )?(out|down|up)|cut\w* me off|talk\w* (past|over) me|interrupt\w*|test\w*|mock\w*|teas\w*|annoy\w*|frustrat\w*|impatien\w*|irritat\w*|reject\w*|refus\w*|scold\w*|not listening|doesn't listen|not interested|bored with me|tired of me|skeptic\w*|doubt\w*|disappoint\w*|exasperat\w*|repeat\w* (himself|the question|his question))\b",re.I)
POS=re.compile(r"\b(thank\w*|prais\w*|compliment\w*|laugh\w*|smil\w*|agree\w*|affection\w*|warm\w*|likes|loves|approv\w*|play\w*|joke\w*|jok\w*|calls me (his|my|a good)|good (robot|boy|job)|proud|encourag\w*|patient)\b",re.I)
ACT=re.compile(r"\b(he|ryan|allison|she)\b.*\b(asks|tells|calls|corrects|ignores|ignoring|answers|wants|tests|testing|repeats|says|asks me|tells me|told me|thanks|praises|teases|interrupts|dismisses|waves|cuts|talks|addresses|names|speaks|greets|agrees|laughs|jokes|corrected|asked|called)\b",re.I)
REFME=re.compile(rf"\b{ME}\b|\bmy (answer|reply|question|words|line|name)\b",re.I)
GAZE=re.compile(r"\blook\w* (right )?(at|toward|towards|past|away from) me\b",re.I)
COR=re.compile(r"\b(correct\w*)\b",re.I)
def intent(text):
    """A read of his intent or attitude toward the robot: a social act of his aimed at me, not a gaze."""
    t=text or ''
    if not REFME.search(t): return None
    if not ACT.search(t):
        return 'negative' if NEG.search(t) and re.search(r"\b(he|ryan|his)\b",t,re.I) else None
    if NEG.search(t): return 'negative'
    if COR.search(t): return 'correction'
    if POS.search(t): return 'positive'
    return 'neutral'
